"""Simulate a future release in a temporary repository with a throwaway key."""
import copy
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from refresh import read_baseline, refresh
from upstream import NX, REPOS

ROOT=Path(__file__).resolve().parent


class PublishTests(unittest.TestCase):
    def test_rename_does_not_reuse_another_repository_or_same_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            (path/'catalog.json').write_text(json.dumps({'serial':10,'another/repo':{'url':'untrusted'}}))
            raw=bytearray(904+64)
            struct.pack_into('<4sIII',raw,0,b'NXC1',10,0,3)
            struct.pack_into('<I',raw,608,0x000f0000)
            (path/'catalog.bin').write_bytes(raw)
            old=read_baseline(path)
            self.assertEqual(old[NX],{'version':'0.15.0'})
            old.update({repo:None for repo in REPOS[:2]})
            with patch('refresh.latest',return_value=(dict(version='0.15.0',url='new',size=123456,digest='new'),'')):
                with self.assertRaisesRegex(ValueError,'higher NX Boot release'):
                    refresh({},old)
            with patch('refresh.latest',side_effect=OSError):
                with self.assertRaisesRegex(ValueError,'higher NX Boot release'):
                    refresh({},old)

    def test_future_release_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            key=subprocess.check_output(['openssl','genpkey','-algorithm','ED25519'])
            subprocess.run(['openssl','pkey','-pubout','-out',path/'publisher.pem'],input=key,check=True)
            rules=json.loads((ROOT/'rules.json').read_text())
            catalog=read_baseline(ROOT)
            data=(ROOT/'catalog.bin').read_bytes()
            (path/'catalog.bin').write_bytes(data)
            (path/'catalog.json').write_bytes((ROOT/'catalog.json').read_bytes())
            v='250.1.2'
            gui_url=f'https://github.com/easyworld/NXBoot/releases/download/v{v}/NXBoot-{v}-GUI.zip'
            row=rules['builds'][-1]
            major=int(row[2].split('.')[0])+1
            high=f'{major}.0.0'
            extension=['20991231',high,high]
            def fixture(i):
                if i==2:
                    return dict(version=v,size=200000,digest='sha256:'+'4'*64,url=gui_url),''
                if i!=1:
                    return {k:catalog[REPOS[i]][k] for k in ('version','url','digest','size')},''
                return dict(version=v,size=200000,digest='sha256:'+'3'*64,
                            url=f'https://github.com/CTCaer/hekate/releases/download/v{v}/hekate_ctcaer_{v}_Nyx_1.0.0.zip'),''
            with patch('refresh.latest',side_effect=fixture),patch('refresh.evidence',return_value=(rules['builds']+[extension], high,'2'*40)):
                updated,entries,errors=refresh(copy.deepcopy(rules),catalog)
            self.assertEqual(errors,[])
            self.assertEqual(updated['revision'],rules['revision']+1)
            self.assertEqual(updated['builds'][-1],extension)
            (path/'plan.json').write_text(json.dumps(dict(rules=updated,entries=entries)))
            def sign():
                subprocess.run([sys.executable,'-I',ROOT/'generate.py'],cwd=tmp,
                               env={**os.environ,'CATALOG_KEY':key.decode()},check=True,stdout=subprocess.PIPE)
            sign()
            new=(path/'catalog.bin').read_bytes()
            db=(path/'compat.db').read_bytes()
            self.assertEqual(new[904:-64],db)
            self.assertEqual(new[648:904].rstrip(b'\0'),gui_url.encode())
            view=json.loads((path/'catalog.json').read_text())
            self.assertEqual(set(view),{'serial','revision',*REPOS})
            self.assertEqual(view[NX]['url'],gui_url)
            self.assertEqual(struct.unpack_from('<I',new,4)[0],catalog['serial']+1)
            self.assertEqual(struct.unpack_from('<I',db,4)[0],updated['revision'])
            self.assertIn(b'20991231',db)
            sign()
            self.assertEqual((path/'catalog.bin').read_bytes(),new)
