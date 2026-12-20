"""Verified wired programming and stock restoration for a BG02."""

import argparse
import hashlib
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
FLASH_SIZE = 0x200000
CODE_END = 0xF9000
SECTOR = 0x1000
MAC_START = 0x1FE004
MAC_END = MAC_START + 6


def verified_backup(folder):
    first = (folder / "bg02-read1.bin").read_bytes()
    second = (folder / "bg02-read2.bin").read_bytes()
    if len(first) != FLASH_SIZE or first != second:
        raise RuntimeError("The two original backups must be complete and identical.")
    manifest = folder / "manifest.json"
    if manifest.exists():
        digest = json.loads(manifest.read_text())["acquisition"]["sha256"]
        if hashlib.sha256(first).hexdigest() != digest:
            raise RuntimeError("Original backup checksum does not match the manifest.")
    return first


def program_sectors(connection, current, wanted, write_sector, read_flash):
    if len(current) != FLASH_SIZE or len(wanted) != FLASH_SIZE:
        raise ValueError("Sector programming requires two complete flash images.")
    changes = [addr for addr in range(0, FLASH_SIZE, SECTOR)
               if current[addr:addr + SECTOR] != wanted[addr:addr + SECTOR]]
    # The first sector contains the boot header. Program it after the app.
    changes.sort(key=lambda addr: (addr == 0, addr))
    print(f"{len(changes)} differing sectors", flush=True)
    for number, addr in enumerate(changes, 1):
        data = wanted[addr:addr + SECTOR]
        reply = write_sector(connection, addr, data)
        if reply != "OK" and read_flash(connection, addr, SECTOR, progress=False) != data:
            reply = write_sector(connection, addr, data)
            if reply != "OK":
                raise RuntimeError(f"Sector write failed at 0x{addr:06X}: {reply}")
        if number % 8 == 0 or number == len(changes):
            print(f"{number}/{len(changes)} sectors verified", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=HERE / ".work" / "FM-1-transporter-recovery")
    parser.add_argument("--port", required=True)
    parser.add_argument("--backup", type=Path, required=True,
                        help="Private directory containing the two original dumps")
    parser.add_argument("--code", type=Path, help="Image from scripts/prepare_bg02_code.py")
    parser.add_argument("--previous-code", type=Path,
                        help="Previously verified custom CODE currently on the badge")
    parser.add_argument("--snapshot", type=Path, help="New pre-write full-flash snapshot path")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("operation", choices=("verify", "program", "restore"))
    args = parser.parse_args()
    if args.operation == "program" and (args.code is None or (args.execute and args.snapshot is None)):
        parser.error("Programming requires --code, and --execute requires a new --snapshot path.")

    sys.path.insert(0, str(args.source / "tools"))
    sys.path.insert(0, str(REPO / "scripts"))
    try:
        from fm1t import find_port, read_flash, request, write_sector
    except ImportError:
        parser.error("Run prepare.py --recovery first, or provide the prepared --source directory.")
    import check_dg01_geometry as geometry

    original = verified_backup(args.backup)
    if geometry.main(str(args.backup / "bg02-read1.bin"), 0xB165, "bg02"):
        parser.error("Original backup geometry did not match the BG02.")
    code = None
    if args.operation == "program":
        code = args.code.read_bytes()
        if len(code) != CODE_END or geometry.main(str(args.code), 0xB165, "bg02"):
            parser.error("CODE image did not match the BG02 geometry.")

    with find_port(args.port) as connection:
        info = request(connection, "info")
        print(info, flush=True)
        if info != "OK key=B165 type=3 id=856015":
            raise RuntimeError("Badge flash identity does not match this recovery build.")
        current = read_flash(connection, 0, FLASH_SIZE, progress=False)
        if len(current) != FLASH_SIZE or current[MAC_START:MAC_END] != original[MAC_START:MAC_END]:
            raise RuntimeError("The live badge MAC does not match the original backup.")
        print(f"Live image SHA-256: {hashlib.sha256(current).hexdigest()}", flush=True)
        if args.operation == "verify":
            print("The live CODE region matches stock:", current[:CODE_END] == original[:CODE_END])
            return

        if args.operation == "program":
            previous = original[:CODE_END] if args.previous_code is None else args.previous_code.read_bytes()
            if len(previous) != CODE_END or current[:CODE_END] != previous:
                raise RuntimeError("Live CODE differs from the expected pre-write image.")
            wanted = code + current[CODE_END:]
        else:
            wanted = original

        if not args.execute:
            print("Dry run. Differing sectors:", sum(
                current[i:i + SECTOR] != wanted[i:i + SECTOR]
                for i in range(0, FLASH_SIZE, SECTOR)))
            return

        if args.operation == "program":
            with args.snapshot.open("xb") as snapshot:
                snapshot.write(current)
            try:
                program_sectors(connection, current, wanted, write_sector, read_flash)
                if read_flash(connection, 0, FLASH_SIZE, progress=False) != wanted:
                    raise RuntimeError("Final full-flash read differed from the expected image.")
            except (Exception, SystemExit) as error:
                print(f"Programming failed: {error}. Attempting to restore pre-write image.", flush=True)
                live = read_flash(connection, 0, FLASH_SIZE, progress=False)
                program_sectors(connection, live, current, write_sector, read_flash)
                if read_flash(connection, 0, FLASH_SIZE, progress=False) != current:
                    raise RuntimeError("Recovery verification failed. Re-enter UBOOT and restore.")
                raise RuntimeError("Pre-write image restored and verified.") from error
        else:
            program_sectors(connection, current, wanted, write_sector, read_flash)
            if read_flash(connection, 0, FLASH_SIZE, progress=False) != wanted:
                raise RuntimeError("Recovery verification failed. Re-enter UBOOT and retry restore.")
        print("Full-flash readback matches expected image.", flush=True)
        print(f"Verified SHA-256: {hashlib.sha256(wanted).hexdigest()}", flush=True)


if __name__ == "__main__":
    main()
