"""Read BG02 flash through the read-only Pico W BR35 transporter."""

import argparse
import hashlib
from pathlib import Path
import sys
import time

import serial
from serial.tools import list_ports

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=HERE / ".work" / "FM-1-transporter",
                        help="Prepared FM-1-transporter source directory")
    parser.add_argument("--port", help="Pico data or console serial port")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("ports")
    logs = sub.add_parser("logs")
    logs.add_argument("--seconds", type=float, default=30)
    for command in ("ping", "status", "rekey", "info", "runapp"):
        sub.add_parser(command)
    dump = sub.add_parser("dump")
    dump.add_argument("directory", type=Path)
    args = parser.parse_args()

    if args.command == "ports":
        for port in list_ports.comports():
            if (port.vid, port.pid) == (0x2E8A, 0x000A):
                print(port.device, port.description, port.hwid)
        return

    if not args.port:
        parser.error("--port is required for this command")
    if args.command == "logs":
        with serial.Serial(args.port, 115200, timeout=0.5) as connection:
            deadline = time.monotonic() + args.seconds
            while time.monotonic() < deadline:
                line = connection.readline()
                if line:
                    print(line.decode(errors="replace").rstrip(), flush=True)
        return

    sys.path.insert(0, str(args.source / "tools"))
    try:
        from fm1t import find_port, read_flash, request
    except ImportError:
        parser.error("Run prepare.py first, or provide the prepared --source directory.")

    with find_port(args.port) as connection:
        if args.command == "ping":
            print("PONG")
            return
        if args.command != "dump":
            print(request(connection, args.command, timeout=10))
            return

        response = request(connection, "info")
        print(response)
        if not response.startswith("OK "):
            sys.exit("Unable to identify flash.")
        info = dict(item.split("=") for item in response.split()[1:])
        if int(info["type"]) != 3 or int(info["id"], 16) & 0xFF != 0x15:
            sys.exit("Expected a 2 MiB SPI NOR flash. Check the reported device.")

        args.directory.mkdir(parents=True, exist_ok=True)
        paths = [args.directory / name for name in ("bg02-read1.bin", "bg02-read2.bin")]
        if any(path.exists() for path in paths):
            sys.exit("Backup filename already exists. Use a new directory.")

        # fm1t.read_flash checks CRC32 for each received data stream.
        for path in paths:
            data = read_flash(connection, 0, 2 * 1024 * 1024)
            if len(data) != 2 * 1024 * 1024:
                sys.exit("Incomplete flash read.")
            with path.open("xb") as output:
                output.write(data)
            print(f"{path}: SHA-256 {hashlib.sha256(data).hexdigest()}")

        if paths[0].read_bytes() != paths[1].read_bytes():
            sys.exit("The two flash backups differ.")
        print("Both 2 MiB flash backups match.")


if __name__ == "__main__":
    main()
