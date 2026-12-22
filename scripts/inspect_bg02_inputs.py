#!/usr/bin/env python3
"""Inspect the factory V35922 BG02 button and I2C configuration."""

import argparse
from pathlib import Path
import struct

from check_dg01_geometry import _entry, jl_sfc_cipher, jl_crc16


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path)
    args = parser.parse_args()
    flash = bytearray(args.dump.read_bytes())
    if len(flash) != 0x200000:
        parser.error("expected a 2 MiB raw BG02 flash image")
    jl_sfc_cipher(flash, 0x1000, 0xF9000 - 0x1000, 0x1000, 0xB165)

    app_entry = _entry(flash, 0x1020)
    app_start = 0x1000 + app_entry["eoff"]
    app = flash[app_start:app_start + app_entry["esize"]]
    config_entry = _entry(flash, 0xF3A08)
    config_start = 0xF3A08 + config_entry["eoff"]
    config = flash[config_start:0xF3A08 + config_entry["esize"]]
    if (app_entry["name"] != "app.bin" or b"V35922\0" not in app
            or jl_crc16(app) != struct.unpack_from("<H", flash, 0x1022)[0]
            or config_entry["name"] != "cfg_tool.bin"
            or jl_crc16(config) != struct.unpack_from("<H", flash, 0xF3A0A)[0]):
        parser.error("factory application or cfg_tool.bin failed verification")

    # The three-byte configuration header encodes 12-bit ID and length.
    descriptor = int.from_bytes(config[0x35:0x38], "little")
    config_id, length = descriptor & 0xFFF, descriptor >> 12
    if (config_id, length) != (523, 20):
        parser.error("unexpected factory ADKEY configuration")
    uuid, pull_type, pull_value, adc_max, reset, seconds = struct.unpack_from(
        "<HHHHBB", config, 0x38)
    if uuid != 0x4F49 or pull_value == 0:
        parser.error("unexpected factory ADKEY GPIO or pull-up value")
    print(f"ADKEY GPIO UUID 0x{uuid:04X} (PB7), pull-up type {pull_type}, "
          f"pull-up value {pull_value}, ADC maximum {adc_max}")
    print(f"Long-press reset: {'enabled' if reset else 'disabled'}, {seconds} s")
    buttons = [struct.unpack_from("<BHH", config, offset)
               for offset in (0x42, 0x47)]
    buttons.sort(key=lambda button: button[2])
    levels = [adc_max * resistance // (resistance + pull_value)
              for _, _, resistance in buttons] + [adc_max]
    for i, (record_length, key, resistance) in enumerate(buttons):
        if record_length != 4:
            parser.error("unexpected ADKEY record length")
        threshold = (levels[i] + levels[i + 1]) // 2
        print(f"Button UUID 0x{key:04X}, resistance {resistance}, "
              f"ADC threshold {threshold}")

    for i, offset in enumerate((0xE20DC, 0xE20F8)):
        role, scl, sda, mode, drive, hz = struct.unpack_from("<6I", app, offset)
        print(f"I2C{i}: role {role}, SCL GPIO {scl}, SDA GPIO {sda}, "
              f"mode {mode}, drive {drive}, {hz} Hz")


if __name__ == "__main__":
    main()
