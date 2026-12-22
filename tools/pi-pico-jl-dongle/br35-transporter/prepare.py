"""Prepare the pinned FM-1 transporter source for the BG02 BR35 flash reader."""

import argparse
import hashlib
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
REVISION = "14fd4dfe08b5afb403693142b07fcb21a95092ba"
UPSTREAM = "https://github.com/kurogedelic/FM-1-transporter.git"
LOADER_SHA256 = "0bdb85ec0225bb3a6f57d10579fac9bca7ba5d351a169b2da5325acf3d0934ff"
LOADER_SIZE = 27648


def git(source, *args, check=True, capture=False):
    return subprocess.run(
        ["git", "-C", str(source), *args],
        check=check, capture_output=capture, text=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Override the prepared upstream checkout")
    parser.add_argument("--recovery", action="store_true",
                        help="Prepare the separate sector-write-capable recovery build")
    args = parser.parse_args()
    default_name = "FM-1-transporter-recovery" if args.recovery else "FM-1-transporter"
    source = (args.source or HERE / ".work" / default_name).resolve()

    loader = REPO / "tools" / "jl-uboot-tool" / "data" / "loaderblobs" / "usb" / "br35loader.bin"
    if not loader.is_file():
        parser.error("Initialize the tools/jl-uboot-tool submodule first.")
    data = loader.read_bytes()
    if len(data) != LOADER_SIZE or hashlib.sha256(data).hexdigest() != LOADER_SHA256:
        parser.error("The BR35 RAM loader does not match the validated loader.")

    if not source.exists():
        source.mkdir(parents=True)
        git(source, "init")
        git(source, "remote", "add", "origin", UPSTREAM)
        git(source, "fetch", "--depth", "1", "origin", REVISION)
        git(source, "checkout", "--detach", REVISION)

    revision = git(source, "rev-parse", "HEAD", capture=True).stdout.strip()
    if revision != REVISION:
        parser.error(f"Expected FM-1-transporter at {REVISION}, found {revision}.")

    git(source, "submodule", "update", "--init", "--depth", "1")
    patch = str(HERE / "fm1-br35.patch")
    recovery_patch = str(HERE / "fm1-br35-recovery.patch")
    recovery_applied = git(source, "apply", "--reverse", "--check", recovery_patch,
                           check=False, capture=True).returncode == 0
    if recovery_applied and not args.recovery:
        parser.error("Use a separate source checkout for the read-only build.")
    if not recovery_applied:
        if git(source, "apply", "--reverse", "--check", patch, check=False, capture=True).returncode != 0:
            git(source, "apply", "--check", patch)
            git(source, "apply", patch)
        if args.recovery:
            git(source, "apply", "--check", recovery_patch)
            git(source, "apply", recovery_patch)

    header = source / "src" / "br35loader.h"
    rows = (
        "    " + ", ".join(f"0x{byte:02x}" for byte in data[i:i + 16]) + ",\n"
        for i in range(0, len(data), 16)
    )
    header.write_text(
        "/* Pre-encrypted BR35 RAM loader from jl-uboot-tool. */\n"
        "static const uint8_t loader_buf[JL_LOADER_SIZE] = {\n"
        + "".join(rows) + "};\n",
        encoding="ascii",
    )
    print(f"Prepared {source}")
    print(f'cmake -S "{source}" -B "{source / "build-br35"}" -DPICO_BOARD=pico_w')
    print(f'cmake --build "{source / "build-br35"}" --target fm1_transporter')


if __name__ == "__main__":
    main()
