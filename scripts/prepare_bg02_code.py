#!/usr/bin/env python3
"""Prepare a BG02 CODE-region image from a re-keyed, geometry-checked UFW."""

import argparse
import hashlib
from pathlib import Path
import struct

import check_dg01_geometry as geometry
from inspect_bg02_ota import check_reference


CODE_END = 0xF9000
APP_DIR = 0x1000
TRAILER = CODE_END - 32
CHIPKEY = 0xB165


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ufw", type=Path)
    parser.add_argument("stock_dump", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    stock = args.stock_dump.read_bytes()
    try:
        check_reference(stock)
    except (ValueError, struct.error) as exc:
        parser.error(str(exc))
    for path in (args.stock_dump, args.ufw):
        if geometry.main(str(path), CHIPKEY, "bg02"):
            parser.error(f"BG02 geometry verification failed for {path}")

    raw = geometry._flash_bin_from_ufw(args.ufw.read_bytes())
    if raw is None or len(raw) > CODE_END:
        parser.error("expected a BG02 UFW with a flash.bin CODE member")
    decoded = bytearray(raw)
    geometry.jl_sfc_cipher(decoded, APP_DIR, len(decoded) - APP_DIR, APP_DIR, CHIPKEY)

    app = geometry._entry(decoded, APP_DIR + 32)
    if app["name"] != "app.bin":
        parser.error("expected app.bin at the start of the app directory")
    start = APP_DIR + app["eoff"]
    end = start + app["esize"]
    if end > len(decoded) or geometry.jl_crc16(decoded[start:end]) != struct.unpack_from(
            "<H", decoded, APP_DIR + 34)[0]:
        parser.error("app.bin CRC mismatch")

    cur = APP_DIR
    while True:
        entry = geometry._entry(decoded, cur)
        end = cur + entry["esize"]
        if entry["esize"] < 32 or end > len(decoded) or end > TRAILER:
            parser.error("JLFS member exceeds the writable CODE payload")
        if entry["fl"] == 0x82:
            start = cur + entry["eoff"]
            expected_crc = struct.unpack_from("<H", decoded, cur + 2)[0]
            if not cur + 32 <= start <= end or geometry.jl_crc16(decoded[start:end]) != expected_crc:
                parser.error(f"{entry['name']} CRC mismatch")
        if entry["idx"]:
            break
        cur = end

    # The vendor-generated flash.bin is shorter than the factory CODE region.
    # Keep its complete JLFS chain, erase the unused tail, and retain the
    # original 32-byte factory trailer. No VM or resource data is included.
    code = bytes(raw[:end]) + b"\xff" * (TRAILER - end) + stock[TRAILER:CODE_END]
    with args.output.open("xb") as stream:
        stream.write(code)
    print(f"Wrote {len(code)} bytes, SHA-256 {hashlib.sha256(code).hexdigest()}")


if __name__ == "__main__":
    main()
