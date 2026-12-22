#!/usr/bin/env python3
"""Prepare a BG02 CODE-region image from a re-keyed, geometry-checked UFW."""

import argparse
import hashlib
from pathlib import Path
import struct

import check_dg01_geometry as geometry
from bg02_image import CODE_END, TRAILER, check_code
from inspect_bg02_ota import check_reference, loader_size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ufw", type=Path)
    parser.add_argument("stock_dump", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        stock = args.stock_dump.read_bytes()
        check_reference(stock)
        ufw = args.ufw.read_bytes()
        loader_size(ufw)  # validates the app-only container, including flash.bin
        raw = geometry._flash_bin_from_ufw(ufw)
        end = check_code(raw)
    except (OSError, ValueError, RuntimeError, struct.error) as exc:
        parser.error(str(exc))

    # The vendor-generated flash.bin is shorter than the factory CODE region.
    # Keep its complete JLFS chain, erase the unused tail, and retain the
    # original 32-byte factory trailer. No VM or resource data is included.
    code = bytes(raw[:end]) + b"\xff" * (TRAILER - end) + stock[TRAILER:CODE_END]
    with args.output.open("xb") as stream:
        stream.write(code)
    print(f"Wrote {len(code)} bytes, SHA-256 {hashlib.sha256(code).hexdigest()}")


if __name__ == "__main__":
    main()
