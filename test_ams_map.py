"""Synthetic format tests. No secrets, network or upstream binaries needed."""
import io
import struct
import unittest
import zipfile

from ams_map import ams_ceiling


SOURCE = """/* version header */
#pragma once
#define ATMOSPHERE_RELEASE_VERSION_MAJOR 1
#define ATMOSPHERE_RELEASE_VERSION_MINOR 12
#define ATMOSPHERE_RELEASE_VERSION_MICRO 3
#define ATMOSPHERE_SUPPORTED_HOS_VERSION_MAJOR 23
#define ATMOSPHERE_SUPPORTED_HOS_VERSION_MINOR 6
#define ATMOSPHERE_SUPPORTED_HOS_VERSION_MICRO 0
"""
COMMIT = "5a18bc2f00f87a53d229c65d8060e29eeff40b17"


def fixture(path="atmosphere/package3", extra=None, size=8388608, change=None):
    pkg = bytearray(size)
    struct.pack_into("<4sI", pkg, 0, b"PK31", 32)
    struct.pack_into("<4s7I", pkg, 32, b"FSS0", 8388608, 0xCCCCCCCC, 64, 15,
                     0x17060000, 0x010C0300, 0x5A18BC2F)
    if change is not None:
        pkg[change] ^= 1
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("hbmenu.nro", bytes(65536))
        z.writestr(path, pkg, compress_type=zipfile.ZIP_DEFLATED)
        if extra:
            z.writestr(extra, b"x")
    return data.getvalue()


class AmsMapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = fixture()

    def test_authoritative_source_and_build(self):
        for notes in ("", "* Basic support was added for 23.5.0.",
                      "Support was added for 23.6.0.\nPrevious support was added for 20.0.0."):
            self.assertEqual(ams_ceiling(SOURCE, self.archive, "1.12.3", COMMIT, notes), "23.6.0")

    def test_conflicting_metadata(self):
        for args in ((SOURCE, "1.12.2", COMMIT, ""),
                     (SOURCE, "1.12.3", COMMIT[:8], ""),
                     (SOURCE, "1.12.3", "0" * 8 + COMMIT[8:], ""),
                     (SOURCE, "1.12.3", COMMIT, "Basic support was added for 24.0.0."),
                     (SOURCE + SOURCE, "1.12.3", COMMIT, ""),
                     (SOURCE.replace("MINOR 6", "MINOR 7"), "1.12.3", COMMIT, ""),
                     ("#if 0\n" + SOURCE + "#endif\n", "1.12.3", COMMIT, ""),
                     (SOURCE.replace("MICRO 0", "MICRO (0)"), "1.12.3", COMMIT, "")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                ams_ceiling(args[0], self.archive, *args[1:])

    def test_bad_zip_and_path(self):
        bad_crc = bytearray(self.archive)
        bad_crc[bad_crc.rindex(b"PK\x01\x02") + 16] ^= 1
        symlink = zipfile.ZipInfo("link")
        symlink.external_attr = 0o120777 << 16
        for archive in (self.archive[:-12], bytes(bad_crc), fixture(size=65536),
                        fixture(path="Atmosphere/package3"), fixture(extra="../outside"),
                        fixture(extra="ATMOSPHERE/PACKAGE3"), fixture(extra=symlink)):
            with self.assertRaises(ValueError):
                ams_ceiling(SOURCE, archive, "1.12.3", COMMIT, "")

    def test_header_changes(self):
        for offset in (0, 4, 32, 36, 44, 53, 56, 60):
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                ams_ceiling(SOURCE, fixture(change=offset), "1.12.3", COMMIT, "")


if __name__ == "__main__":
    unittest.main()
