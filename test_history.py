"""Regression checks for offline coverage and the online GUI asset contract."""
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from generate import database, ver
from upstream import NX, latest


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

    def test_gui_asset_independent_of_sd_loader_name(self):
        name = 'NXBoot-0.13.0-GUI.zip'
        url = 'https://github.com/' + NX + '/releases/download/v0.13.0/' + name
        gui = dict(name=name, browser_download_url=url, size=123456,
                   digest='sha256:' + 'a' * 64)
        for loader in ['NXBoot.bin', 'WiFiDownloader.bin']:
            assets = [dict(name=loader), dict(name='NXBoot-0.13.0-SD.zip'), gui]
            release = dict(tag_name='v0.13.0', draft=False, prerelease=True, assets=assets)
            with self.subTest(loader=loader), patch('upstream.api', return_value=[release]):
                item, _ = latest(2)
                self.assertEqual(item['url'], url)
                self.assertEqual(item['digest'], gui['digest'])
                assets.remove(gui)
                with self.assertRaises(ValueError):
                    latest(2)

