"""Offline checks for the two RCSP update phases."""
import os
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from qix_ble.cli import build_parser
from qix_ble.rcsp_ota import RcspOtaUpdater


class TestRcspMode(TestCase):
    def updater(self, payload, status=0):
        updater = RcspOtaUpdater(Mock())
        updater._wait_response = Mock(return_value=SimpleNamespace(
            status=status, payload=bytes.fromhex(payload)))
        return updater

    def test_app(self):
        updater = self.updater("04 08 00 01 01 04 09 00 00 00")
        self.assertEqual(updater.mandatory_upgrade_flag(), 0)
        self.assertFalse(updater.looks_like_loader())

    def test_loader(self):
        self.assertTrue(self.updater("02 09 01").looks_like_loader())

    def test_unconfirmed(self):
        for payload in ("", "01 09", "04 09 01", "03 08 00 01", "02 09 02"):
            with self.subTest(payload=payload):
                updater = self.updater(payload)
                self.assertIsNone(updater.mandatory_upgrade_flag())
                self.assertFalse(updater.looks_like_loader())
        self.assertIsNone(self.updater("02 09 00", status=1).mandatory_upgrade_flag())

    @patch.dict(os.environ, QIX_NO_PAIR="1")
    @patch("qix_ble.cli.QixTransport")
    @patch("qix_ble.auth.AuthSession")
    @patch("qix_ble.rcsp_ota.RcspOtaUpdater")
    def test_check_app_stops_before_inquiry(self, updater_cls, auth_cls, transport_cls):
        updater = updater_cls.return_value
        for flags in ([], ["--probe-only"]):
            for mode in (None, 1):
                with self.subTest(flags=flags, mode=mode):
                    updater.mandatory_upgrade_flag.return_value = mode
                    args = build_parser().parse_args([
                        "rcsp-flash", "00:00:00:00:00:00", str(Path(__file__)),
                        "--check-app", *flags,
                    ])
                    self.assertEqual(args.func(args), 3)
        updater.probe.assert_not_called()
        updater.flash.assert_not_called()
        self.assertEqual(auth_cls.return_value.do_handshake.call_count, 4)
