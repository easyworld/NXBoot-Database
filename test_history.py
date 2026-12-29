"""Regression checks for offline coverage and the online GUI asset contract."""
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from generate import database, repos, ver
from upstream import REPOS, latest


class HistoryTests(unittest.TestCase):
    def test_offline_rules_in_wire_format(self):
        rules = json.loads(Path(__file__).with_name('rules.json').read_text())
        # Exercise exactly what is serialized. No signing credentials in tests.
        with patch('generate.sign', side_effect=lambda b: b + bytes(64)):
            data = database(rules)
        magic, rev, builds, components = struct.unpack_from('<4sIII', data)
        self.assertEqual(magic, b'NXD1')
        self.assertGreaterEqual(rev, 2)
        self.assertEqual(len(data), 80 + 16 * (builds + components))
        self.assertLessEqual(len(data), 4096)
        self.assertLessEqual(len(data) + 968, 5120)
        rows = struct.iter_unpack('<IIII', data[16 + 16 * builds:-64])
        bounds = {(app, v): (lo, hi) for app, v, lo, hi in rows}
        self.assertEqual(len(bounds), components)
        for app, version, last in [
            (0, '1.7.1', '18.1.0'), (0, '1.9.5', '20.5.0'),
            (0, '1.10.2', '21.2.0'), (0, '1.11.2', '22.5.0'),
            (0, '1.12.1', '23.0.1'), (0, '1.12.2', '23.5.0'),
            (1, '6.2.2', '19.0.1'), (1, '6.3.1', '20.5.0'),
            (1, '6.4.2', '21.1.0'), (1, '6.5.1', '21.2.0'),
            (1, '6.5.4', '23.0.1'), (1, '6.5.5', '23.5.0')
        ]:
            with self.subTest(app=app, version=version):
                self.assertEqual(bounds[app, ver(version)], (ver('1.0.0'), ver(last)))

    def test_gui_asset_requires_canonical_repo(self):
        self.assertEqual(repos, REPOS)
        name = 'NXBoot-0.16.0-GUI.zip'
        url = 'https://github.com/easyworld/NXBoot/releases/download/v0.16.0/' + name
        gui = dict(name=name, browser_download_url=url, size=123456,
                   digest='sha256:' + 'a' * 64)
        assets = [dict(name='NXBoot.bin'), dict(name='NXBoot-0.16.0-SD.zip'), gui]
        release = dict(tag_name='v0.16.0', draft=False, prerelease=True, assets=assets)
        with patch('upstream.api', return_value=[release]) as api:
            item, _ = latest(2)
            api.assert_called_once_with('easyworld/NXBoot', 'releases?per_page=50')
            self.assertEqual(item['url'], url)
            self.assertEqual(item['digest'], gui['digest'])
            gui['browser_download_url'] = url.replace('/NXBoot/', '/other-repo/')
            with self.assertRaisesRegex(ValueError, 'invalid asset location'):
                latest(2)
            assets.remove(gui)
            with self.assertRaises(ValueError):
                latest(2)


    def test_hekate_translation_only(self):
        name='hekate_ctcaer_6.5.6_Nyx_1.9.5_sc.zip'
        def asset(n):
            return dict(name=n, size=1104176, digest='sha256:'+'1'*64,
                        browser_download_url='https://github.com/easyworld/hekate/releases/download/v6.5.6/'+n)
        assets=[asset(name.replace('_sc','_tc')),asset(name)]
        with patch('upstream.api',return_value=dict(tag_name='v6.5.6',draft=False,prerelease=False,assets=assets)) as api:
            item,_=latest(1,simplified=True)
            api.assert_called_once_with('easyworld/hekate','releases/latest')
            self.assertTrue(item['url'].endswith(name))
            assets.pop()
            with self.assertRaises(ValueError):
                latest(1,simplified=True)
