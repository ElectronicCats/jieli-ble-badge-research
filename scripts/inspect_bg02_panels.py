#!/usr/bin/env python3
"""Inspect the two LCD registrations in the BG02 V35922 stock flash dump."""

import argparse
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "ufw-repack"))
from jltech.cipher import jl_sfc_cipher
from jltech.crc import jl_crc16

APP_BASE = 0x0C000100
DATA_BASE = 0x10F160
# Recovered from V35922. The LZ4 data stream references the last 64 KiB
# of the app's code dictionary, ending at app offset 0xBE400.
DICTIONARY_END = 0xBE400
DATA_STREAM = 0xEEFE0


def decode_prefix(blob, start, dictionary, size):
    """Decode an LZ4 block prefix with a preloaded dictionary."""
    output = bytearray(dictionary)
    target = len(dictionary) + size
    pos = start

    def length(initial):
        nonlocal pos
        if initial == 15:
            while True:
                extra = blob[pos]
                pos += 1
                initial += extra
                if extra != 255:
                    break
        return initial

    while len(output) < target:
        token = blob[pos]
        pos += 1
        literal_count = length(token >> 4)
        if pos + literal_count > len(blob):
            raise ValueError("truncated LZ4 literals")
        output.extend(blob[pos:pos + literal_count])
        pos += literal_count
        if len(output) >= target:
            break
        distance = struct.unpack_from("<H", blob, pos)[0]
        pos += 2
        if not 0 < distance <= len(output):
            raise ValueError("invalid LZ4 match distance")
        match_count = length(token & 15) + 4
        for _ in range(min(match_count, target - len(output))):
            output.append(output[-distance])
    return bytes(output[len(dictionary):target])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path)
    args = parser.parse_args()
    flash = bytearray(args.dump.read_bytes())
    if len(flash) != 0x200000:
        parser.error("expected a 2 MiB raw BG02 flash image")
    jl_sfc_cipher(flash, 0x1000, 0xF9000 - 0x1000, 0x1000, 0xB165)
    header = flash[0x1020:0x1040]
    hcrc, dcrc, offset, size, _, _, _, name, _ = struct.unpack("<HHIIBBH12s4s", header)
    app = bytes(flash[0x1000 + offset:0x1000 + offset + size])
    if (name.split(b"\0", 1)[0] != b"app.bin" or jl_crc16(header[2:]) != hcrc
            or len(app) != size or jl_crc16(app) != dcrc or b"V35922\0" not in app):
        parser.error("the V35922 app.bin or its checksum did not match")

    data = decode_prefix(app, DATA_STREAM, app[DICTIONARY_END - 65536:DICTIONARY_END], 0x500)
    for name, expected_id in (("st7789p3", 0x8181B3), ("xl9853", 0x985300)):
        logo_addr = APP_BASE + app.index(name.encode() + b"\0")
        registration = data.index(struct.pack("<I", logo_addr))
        fields = struct.unpack_from("<14I", data, registration)
        _, align, commands, count, _, _, param, *_, panel_id = fields
        if panel_id != expected_id or align != 0x101:
            raise ValueError(f"{name}: panel ID or alignment mismatch")
        words = struct.unpack_from("<26I", data, param - DATA_BASE)
        print(f"{name}: ID=0x{panel_id:06x}, {words[4]}x{words[5]}, "
              f"offset=({words[0]},{words[1]}), fps={words[15]}")
        print(f"  SPI mode=0x{words[16]:02x}, pixel type=0x{words[17]:02x}, "
              f"format={words[18]}, read select={words[24]}")
        print(f"  Init commands at app offset 0x{commands - APP_BASE:x}, {count} bytes:")
        table = app[commands - APP_BASE:commands - APP_BASE + count]
        pos = 0
        while pos < len(table):
            if table[pos:pos + 4] != bytes.fromhex("12 34 56 78"):
                raise ValueError("unexpected LCD command delimiter")
            end = table.index(bytes.fromhex("87 65 43 21"), pos + 4)
            command = table[pos + 4:end]
            if command.startswith(bytes.fromhex("ff 5a a5 ff")):
                print(f"    delay {command[4]} ms")
            else:
                print(f"    {command.hex(' ')}")
            pos = end + 4


if __name__ == "__main__":
    main()
