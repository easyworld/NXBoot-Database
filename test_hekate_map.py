"""Synthetic fixtures only. Run with python3 -m unittest discover."""
import unittest
from copy import deepcopy

from hekate_map import parse_map


BASE = [
    ['20180101', '1.0.0', '1.0.0'],
    ['20190201', '2.0.0', '2.1.0'],
    ['20200301', '2.2.0', '2.3.0'],
]


def ids(last='2.2.0+', extra='', field='NULL'):
    return f'''static const pkg1_id_t _pkg1_ids[] = {{
    {{ "20180101", 0, {field} }}, // 1.0.0 (Patched relocator).
    {{ "20190201", 1, {field} }}, // 2.0.0 - 2.1.0.
    {{ "20200301", 2, {field} }}, // {last}
    {extra}
}};'''


def fs(regular='2.3.0', exfat=None):
    return r'''static const kip1_id_t _kip_ids[] =
{
    { "FS", "\x00\x01\x02\x03\x04\x05\x06\x07", _fs_patches_230 }, // FS %s
    { "FS", "\x10\x11\x12\x13\x14\x15\x16\x17", _fs_patches_230_exfat }, // FS %s exFAT
};''' % (regular, exfat or regular)


class HekateMapTest(unittest.TestCase):
    def test_independent_tables_and_no_mutation(self):
        baseline = deepcopy(BASE)
        result = parse_map(ids(), ids(field='0x1000').replace('\n', '\r\n'),
                           fs('2.4.0'), '2.4.0', baseline)
        self.assertEqual(baseline, BASE)
        self.assertEqual(result, BASE[:-1] + [['20200301', '2.2.0', '2.4.0']])

    def test_seal_and_append(self):
        for upper in ['2.3.0', '2.4.0']:
            p = ids('2.2.0 - ' + upper, '{ "20210401", 3, NULL }, // 3.0.0+')
            rows = parse_map(p, p, fs('3.0.1'), '3.0.1', BASE)
            self.assertEqual(rows[-2][2], upper)
            self.assertEqual(rows[-1], ['20210401', '3.0.0', '3.0.1'])

    def test_do_not_guess_from_one_source(self):
        for other in [None, '', ids()+ '\n'+ids(), ids('2.2.0 - 2.3.0'),
                      '#if 0\n'+ids()+'\n#endif', '/*\n'+ids()+'\n*/']:
            with self.subTest(other=other), self.assertRaises(ValueError):
                parse_map(ids(), other, fs(), '2.3.0', BASE)
        for other in [None, '', fs('2.3.0', '2.2.0'), fs('2.4.0'), fs('2.2.0'),
                      fs().replace(' exFAT', ''), '// FS 2.3.0', fs()[:-2]]:
            with self.subTest(fs=other), self.assertRaises(ValueError):
                parse_map(ids(), ids(), other, '2.3.0', BASE)

    def test_history_and_bad_ranges(self):
        for p in [ids().replace('2.1.0', '2.0.8'), ids('2.2.0 - 2.2.1'),
                  ids('2.3.0+'), ids('2.2.0 - 2.1.0'),
                  ids().replace('2.0.0 - 2.1.0.', '2.0.0+'),
                  ids().replace('20190201', '20190202'),
                  ids('2.2.0+', '{ "20210401", 3 }, // 2.3.0'),
                  ids('2.2.0 - 2.3.0', '{ "20210401", 3 }, // 2.3.0'),
                  ids('2.2.0 + garbage'), ids('2.2.0+;system()'), ids('2.2.0+\x00')]:
            with self.subTest(source=p), self.assertRaises(ValueError):
                parse_map(p, p, fs(), '2.3.0', BASE)
        with self.assertRaises(ValueError):
            parse_map(ids(), ids(), fs('2.2.0'), '2.2.0', BASE)

    def test_invalid_new_dates(self):
        for stamp in ['20210229', '20211330', '99991231', '20200301', '20190301',
                      '2020031', '2020-01-01', '20210e01']:
            p = ids('2.2.0 - 2.3.0', '{ "'+stamp+'", 3 }, // 3.0.0+')
            with self.subTest(stamp=stamp), self.assertRaises(ValueError):
                parse_map(p, p, fs('3.0.0'), '3.0.0', BASE)

    def test_invalid_release_or_baseline(self):
        for cap in [None, '2.3', 'v2.3.0', '2.03.0', '2.256.0', '2.3.0+', '24.0.0']:
            with self.subTest(cap=cap), self.assertRaises(ValueError):
                parse_map(ids(), ids(), fs(cap), cap, BASE)
        for baseline in [None, [], [[]], BASE + [['20210401','3.0.0','3.1.0']]]:
            with self.subTest(baseline=baseline), self.assertRaises(ValueError):
                parse_map(ids(), ids(), fs(), '2.3.0', baseline)
