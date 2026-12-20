#!/usr/bin/env python3
"""Check the BG02 factory reference, application and both loader windows offline."""

import argparse
from pathlib import Path
import struct
import zlib

import check_dg01_geometry as geometry
from bg02_image import check_code
from jltech.cipher import jl_enc_cipher, jl_sfc_cipher
from jltech.crc import jl_crc16


SECTOR = 4096
FDB_START = 0x1A4000
FDB_END = 0x1B4000
WINDOW = 0x1DB000
CUSTOM_START = 0x1DD000
END = 0x1FB000
APP_BASE = 0x0C000100
# CRC32 of the three reviewed code ranges, excluding all device-specific data.
# A different implementation requires a fresh review of its address calculation.
ROUTINES = (
    (0x0C00FF08, 0x0C01009A, 0x139629C3),  # resource window selection
    (0x0C01E28E, 0x0C01E2E8, 0x1B6619C2),  # write, read and erase callbacks
    (0x0C0202DE, 0x0C0203CA, 0xAAE9C986),  # common update state callback
)


def check_reference(stock):
    if len(stock) != 0x200000:
        raise ValueError("expected a 2 MiB factory backup")
    if geometry.check_image(stock, 0xB165, "bg02"):
        raise ValueError("unexpected BG02 factory geometry")
    code = bytearray(stock[:0xF9000])
    jl_sfc_cipher(code, 0x1000, len(code) - 0x1000, 0x1000, 0xB165)
    entry = geometry._entry(code, 0x1020)
    start = 0x1000 + entry["eoff"]
    app = code[start:start + entry["esize"]]
    if (entry["name"] != "app.bin" or len(app) != entry["esize"]
            or b"V35922\0" not in app
            or jl_crc16(app) != struct.unpack_from("<H", code, 0x1022)[0]):
        raise ValueError("expected a verified V35922 factory application")
    for lo, hi, crc in ROUTINES:
        if zlib.crc32(app[lo - APP_BASE:hi - APP_BASE]) != crc:
            raise ValueError(f"unrecognized V35922 update code at {lo:#x}")
    check_free_space(stock)


def check_free_space(stock):
    if stock[FDB_START:FDB_END] != b"\xff" * (FDB_END - FDB_START):
        raise ValueError("custom data partition overlaps existing factory data")
    if stock[WINDOW:END] != b"\xff" * (END - WINDOW):
        raise ValueError("resource window contains data, capacity is unknown")


def check_capacity(size):
    required = (size + SECTOR - 1) // SECTOR * SECTOR
    if not 0 < required <= min(END - WINDOW - SECTOR, END - CUSTOM_START):
        raise ValueError("loader must fit both the V35922 and custom staging windows")
    return required


def decode_header(data):
    buf = bytearray(data)
    jl_enc_cipher(buf, 0, len(buf), 0xFFFF)
    return buf


def loader_size(raw):
    hdr = decode_header(raw[:64])
    crc, list_crc, total, count = struct.unpack_from("<HHIH", hdr)
    end = 64 + 80 * count
    if (crc != jl_crc16(hdr[2:]) or total != len(raw) or end > total
            or list_crc != jl_crc16(raw[64:end])):
        raise ValueError("invalid UFW header or directory")
    members = {}
    for pos in range(64, end, 80):
        entry = decode_header(raw[pos:pos + 80])
        if struct.unpack_from("<H", entry)[0] == 0x32:
            raise ValueError("app-only UFW cannot contain reserved-zone payloads")
        crc, off, size = struct.unpack_from("<H2xII", entry, 4)
        name = bytes(entry[64:]).split(b"\0", 1)[0]
        if name in members or off < end or off + size > total:
            raise ValueError(f"invalid UFW member {name!r}")
        members[name] = raw[off:off + size]
        # Other member types use vendor-specific encodings for their CRC.
        if name in (b"flash.bin", b"ota.bin") and jl_crc16(members[name]) != crc:
            raise ValueError(f"CRC mismatch in {name!r}")
    if b"flash.bin" not in members or {b"flash2.bin", b"RESFS"} & members.keys():
        raise ValueError("expected an app-only UFW without a RESFS payload")
    ota = members.get(b"ota.bin", b"")
    if len(ota) < 32:
        raise ValueError("missing OTA loader directory")
    # The first member starts immediately after the fixed-size directory entries.
    first = struct.unpack_from("<I", ota, 4)[0]
    if not 32 <= first <= len(ota) or first % 32:
        raise ValueError("invalid OTA directory size")
    sizes = []
    for pos in range(0, first, 32):
        hc, dc, off, size, name = struct.unpack_from("<HHII4x16s", ota, pos)
        if (hc != jl_crc16(ota[pos + 2:pos + 32]) or off < first
                or off + size > len(ota) or jl_crc16(ota[off:off + size]) != dc):
            raise ValueError("invalid OTA member bounds or CRC")
        if name.rstrip(b"\0") == b"ble_app_ota.bin":
            sizes.append(size)
    if len(sizes) != 1 or not sizes[0]:
        raise ValueError("expected exactly one BLE RCSP application loader")
    return sizes[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("ufw", type=Path)
    parser.add_argument("--app-bin", type=Path, help="require exact match with this build")
    args = parser.parse_args()
    try:
        check_reference(args.stock.read_bytes())
        ufw = args.ufw.read_bytes()
        size = loader_size(ufw)
        required = check_capacity(size)
        check_code(geometry._flash_bin_from_ufw(ufw),
                   args.app_bin.read_bytes() if args.app_bin else None)
    except (OSError, ValueError, RuntimeError, struct.error) as exc:
        parser.error(str(exc))

    capacity = END - WINDOW - SECTOR
    print(f"ble_app_ota.bin {size} bytes, rounded to {required // 1024} KiB")
    print(f"Factory VM {geometry.BG02_EXPECT['VM'][1] // 1024} KiB")
    print(f"V35922 RESFS upper bound {capacity // 1024} KiB after one reserved sector")
    print(f"Custom staging window {(END - CUSTOM_START) // 1024} KiB")
    print("Loader fits both windows offline. Check the target before updating.")


if __name__ == "__main__":
    main()
