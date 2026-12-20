"""Offline BG02 packaging checks using synthetic flash contents."""

import struct
import unittest

import inspect_bg02_ota as ota


class StagingTests(unittest.TestCase):
    def test_loader_uses_whole_sectors(self):
        self.assertEqual(ota.check_capacity(68714), 68 * 1024)
        self.assertEqual(ota.check_capacity(120 * 1024), 120 * 1024)

    def test_reject_empty_or_factory_only_loader(self):
        for size in (0, 120 * 1024 + 1, 124 * 1024):
            with self.subTest(size=size), self.assertRaises(ValueError):
                ota.check_capacity(size)

    def test_occupied_ranges(self):
        stock = bytearray(b"\xff" * 0x200000)
        for offset in (0x1A4000, 0x1B3FFF, 0x1DB000, 0x1FAFFF):
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                stock[offset] = 0
                ota.check_free_space(stock)
            stock[offset] = 0xFF
        for offset in (0x1A3FFF, 0x1B4000, 0x1DAFFF, 0x1FB000):
            stock[offset] = 0
        ota.check_free_space(stock)

    def test_reserved_zone_is_independent_of_filename(self):
        # The zone field, not the filename, selects the area to overwrite.
        member = bytearray(80)
        member[0] = 0x32
        member[36:41] = b"RESFS"
        member[64:73] = b"other.bin"
        directory = ota.decode_header(member)
        header = bytearray(64)
        struct.pack_into("<HIH", header, 2, ota.jl_crc16(directory), 144, 1)
        struct.pack_into("<H", header, 0, ota.jl_crc16(header[2:]))
        ufw = ota.decode_header(header) + directory
        with self.assertRaisesRegex(RuntimeError, "RESFS payload"):
            ota.geometry._flash_bin_from_ufw(ufw)
        with self.assertRaisesRegex(ValueError, "reserved-zone"):
            ota.loader_size(ufw)

    def test_reject_truncated_backup(self):
        with self.assertRaises(ValueError):
            ota.check_reference(bytes(0x1FFFFF))
