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
    def test_baseline_requires_the_canonical_repository_and_matching_slot(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)
            catalog=read_baseline(ROOT)
            raw=bytearray((ROOT/'catalog.bin').read_bytes())
            catalog['another/repo']=catalog.pop(NX)
            (path/'catalog.json').write_text(json.dumps(catalog))
            with self.assertRaisesRegex(ValueError,'repositories'):
                read_baseline(path)
            (path/'catalog.json').write_bytes((ROOT/'catalog.json').read_bytes())
            raw[648]^=1
            (path/'catalog.bin').write_bytes(raw)
            with self.assertRaisesRegex(ValueError,'release baseline'):
                read_baseline(path)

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
            sc=dict(entries[REPOS[1]])
            sc['url']=sc['url'].replace('CTCaer/','easyworld/').replace('.zip','_sc.zip')
            (path/'plan.json').write_text(json.dumps(dict(rules=updated,entries=entries,sc=sc)))
            def sign():
                subprocess.run([sys.executable,'-I',ROOT/'generate.py'],cwd=tmp,
                               env={**os.environ,'CATALOG_KEY':key.decode()},check=True,stdout=subprocess.PIPE)
            sign()
            sc_data=(path/'catalog-sc.bin').read_bytes()
            self.assertEqual(sc_data[352:608].rstrip(b'\0'),sc['url'].encode())
            self.assertEqual(json.loads((path/'catalog-sc.json').read_text())['easyworld/hekate'],sc)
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
            self.assertEqual((path/'catalog-sc.bin').read_bytes(),sc_data)
