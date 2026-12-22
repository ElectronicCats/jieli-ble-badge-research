"""Exercise recovery checks without a serial device or OEM image."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call

from recover import FLASH_SIZE, MAC_START, SECTOR, check_identity, program_sectors, verified_backup


class RecoveryTests(unittest.TestCase):
    def test_backup_requires_two_complete_identical_reads(self):
        with TemporaryDirectory() as tmp:
            first = Path(tmp) / "bg02-read1.bin"
            second = Path(tmp) / "bg02-read2.bin"
            for size in (SECTOR, FLASH_SIZE):
                first.write_bytes(bytes(size))
                second.write_bytes(bytes(SECTOR))
                with self.assertRaises(RuntimeError):
                    verified_backup(Path(tmp))
            second.write_bytes(bytes(FLASH_SIZE))
            self.assertEqual(verified_backup(Path(tmp)), bytes(FLASH_SIZE))

    def test_short_read_cannot_trigger_writes(self):
        write = Mock()
        for lengths in ((FLASH_SIZE, SECTOR), (SECTOR, FLASH_SIZE)):
            with self.assertRaises(ValueError):
                program_sectors(None, bytes(lengths[0]), bytes(lengths[1]), write, Mock())
        write.assert_not_called()

    def test_only_changed_sectors_and_header_last(self):
        current = bytearray(FLASH_SIZE)
        current[0] = current[2 * SECTOR] = 1
        write = Mock(return_value="OK")
        program_sectors(None, current, bytes(FLASH_SIZE), write, Mock())
        self.assertEqual(write.call_args_list, [
            call(None, 2 * SECTOR, bytes(SECTOR)),
            call(None, 0, bytes(SECTOR)),
        ])

    def test_lost_ack_reads_back_before_retry(self):
        current = bytearray(FLASH_SIZE)
        current[SECTOR] = 1
        write = Mock(return_value="timeout")
        read = Mock(return_value=bytes(SECTOR))
        program_sectors(None, current, bytes(FLASH_SIZE), write, read)
        write.assert_called_once()
        read.assert_called_once_with(None, SECTOR, SECTOR, progress=False)

    def test_identity_requires_complete_read_and_real_address(self):
        original = bytearray(FLASH_SIZE)
        for value in (0, 255):
            original[MAC_START:MAC_START + 6] = bytes([value]) * 6
            with self.assertRaises(RuntimeError):
                check_identity(original, original)
        original[MAC_START:MAC_START + 6] = b"sample"
        check_identity(original, original)
        with self.assertRaises(RuntimeError):
            check_identity(original[:-1], original)
        with self.assertRaises(RuntimeError):
            check_identity(bytes(FLASH_SIZE), original)

    def test_failed_write_stops_before_header(self):
        current = bytearray(FLASH_SIZE)
        current[0] = current[SECTOR] = 1
        write = Mock(return_value="ERR write")
        read = Mock(return_value=current[SECTOR:2 * SECTOR])
        with self.assertRaisesRegex(RuntimeError, "Sector write failed"):
            program_sectors(None, current, bytes(FLASH_SIZE), write, read)
        self.assertEqual(write.call_args_list, [call(None, SECTOR, bytes(SECTOR))] * 2)
