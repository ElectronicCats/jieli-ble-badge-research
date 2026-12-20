# scripts/

Loose helper scripts for building, packaging, and patching JieLi AC707N/BR35
firmware for E87, DG01 and BG02, plus a couple of environment-setup and mirroring utilities.

All scripts anchor themselves to the repo root via `$(dirname "$0")/..` (bash) or
`Path(__file__).parents[...]` (python), so they can be invoked from anywhere;
paths below are shown relative to the repo root.

## Building the badge firmware (start here)

| Script | What it does | Invocation |
|---|---|---|
| `setup-badge-build.sh` | One-shot, idempotent setup of everything the badge build needs: pi32v2 toolchain (delegates to `setup-jieli-toolchain.sh`), the vanilla JieLi SDK submodule (shallow anonymous clone), `patches/badge/badge-menu.patch` applied onto it, the 7 native Linux post-build tools (public `pkgman.jieliapp.com/s/linux-postbuild`, sha256-checked) into `SDK/tools/linux/`, and the chipkey into the SDK download dir. Re-runnable; skips whatever is already in place. | `scripts/setup-badge-build.sh [--chipkey <id>\|none] [--skip-toolchain] [--skip-postbuild]` |
| `build-badge-fw.sh` | Build and optionally package an E87 Qix or DG01/BG02 native RCSP image. BG02 requires a private V35922 backup and the native post-build tools for OTA. See [board comparison](../docs/build-badge-firmware.md#board-comparison). | `scripts/build-badge-fw.sh [--board e87\|dg01\|bg02] [--clean] [--chipkey <id>] [--ota [PATH]] [--stock-dump PATH] [--no-menu]` |

Full guide + troubleshooting: **[docs/build-badge-firmware.md](../docs/build-badge-firmware.md)**.

## Typical order (vanilla / M1 variants)

1. `setup-jieli-toolchain.sh` — install the pi32v2 LLVM toolchain (once).
2. `setup-jieli-lvgl-port.sh` — assemble `lv_port_pc_vscode/` from JieLi's public LVGL repos (once, only for the `ac707n_watch_lvgl` SDK).
3. `build-jieli-ac707n.sh` — compile the SDK → `sdk.elf`.
4. `build-jieli-ac707n-ufw.sh` — package `sdk.elf` → flashable `update.ufw`.
5. Optionally `inject_chipkey.py` / `patch_config_dat.py` to post-process the UFW, or `build-vector-a.sh` to wrap it with a Qix OTA header.

## Setup

| Script | What it does | Invocation |
|---|---|---|
| `setup-jieli-toolchain.sh` | Downloads (cache-aware, sha256-checked) and extracts the JieLi pi32v2 LLVM toolchain into `tools/jieli-toolchain/pi32v2/`, then creates the `/opt/jieli` symlink the SDK Makefile expects (needs `sudo` only for the symlink). Idempotent; writes `VERSION.txt`. | `scripts/setup-jieli-toolchain.sh` |
| `setup-jieli-lvgl-port.sh` | Clones JieLi's public `lvgl_portable_code` (wrapper) + `lvgl_core` (LVGL v8) into `ac707n_watch_lvgl/SDK/lv_port_pc_vscode/`, validating the exact paths the SDK Makefile needs. Idempotent. | `scripts/setup-jieli-lvgl-port.sh` |

## Build

| Script | What it does | Invocation |
|---|---|---|
| `build-jieli-ac707n.sh` | Compiles a JieLi SDK (`make clean && make`, with `ulimit -n` raised for LTO) and copies `sdk.elf`/`sdk.ufw` + sha256 + toolchain metadata into a timestamped `firmware-builds/<sdk>-vanilla-<rev>-<ts>/`. Tolerates the POST-BUILD `download.sh` failing as long as `sdk.elf` was linked. Requires `setup-jieli-toolchain.sh` first. | `scripts/build-jieli-ac707n.sh [--sdk-source ac707n_watch_lvgl\|e_badge_707_sdk_200]` (default `ac707n_watch_lvgl`) |
| `build-jieli-ac707n-ufw.sh` | Packages a vanilla `sdk.elf` end-to-end into a flashable `update.ufw`: objcopy of 23 ELF sections → `lz4_packet` → `app.bin` → `wine isd_download.exe` inside the `scottyhardy/docker-wine` container. Validates the UFW magic/size and reports byte 8 (vanilla `fd` vs ZRun OEM `fb`). Output to `firmware-builds/<sdk>-ufw-<rev>-<ts>/`. Needs Docker (via `sg docker`) + the wine image pulled. | `scripts/build-jieli-ac707n-ufw.sh [--sdk-source ac707n_watch_lvgl\|e_badge_707_sdk_200]` (default `ac707n_watch_lvgl`; `STAGE` env overrides the scratch dir) |
| `build-vector-a.sh` | "Vector A" end-to-end pipeline: builds the vanilla UFW (calls `build-jieli-ac707n-ufw.sh`), then wraps it with the 27-byte Qix OTA header via `tools/ufw-repack/wrap_qix.py`, producing a `.ufw` flashable over BLE with `UpdateManager.startUpdate`. Output: `firmware-builds/vector-a-<sdk>-<ts>.ufw`. | `scripts/build-vector-a.sh` (env vars: `SDK_SOURCE` default `ac707n_watch_lvgl`, `VERSION` default `99.99.99.99`) |

## Firmware patching / chipkey

| Script | What it does | Invocation |
|---|---|---|
| `gen_chipkey_keyfile.py` | Generates an `isd_download -key` chipkey file from a 16-bit chipkey value (community-reversed "chipkeyfile" format, AES-ECB + CRC32). Deterministic (fixed embedded AES key → git-stable output); self-checks by round-tripping. Imports `jltech.chipkeyfile` from the vendored `jl-misctools` (needs `pycryptodomex`, `crcmod`). | `python3 scripts/gen_chipkey_keyfile.py <chipkey> [-o <file>]` e.g. `... 0x9847 -o tools/chipkey/chipkey_9847.bin` (no `-o` → stdout) |
| `inject_chipkey.py` | Patches a self-built UFW in-place to swap the chipkey embedded in the nested JLFS `top/isd_config.ini` blob (bypassing `isd_download -key`), then recomputes all affected CRCs (JLFS entry, flash.bin entry, entry-list). Can copy an OEM blob verbatim or synthesize one deterministically; optionally also re-scrambles the app area. | `python3 scripts/inject_chipkey.py --ufw <in> --output <out> (--chipkey 0x9847 \| --source-isd-config <ini>) [--seed 0xC0DE] [--no-autodetect] [--verify-chipkey <k>] [--skip-app-rescramble]` |
| `add_reserved_member.py` | **DG01 only.** Adds a `FILE_TYPE_FW_RESERVED_ZONE_FILE` (type 0x32) member to a `.ufw`, which makes the RCSP loader erase the matching reserved area and download the member into it — the supported way to restore a reserved region over the air. The name must go in `szReserveZoneName` (entry byte 36), not the trailing `name[16]`, and the payload is scrambled with the chipkey anchored to its offset **in the container**. Proves its own output by re-applying the cipher and asserting the result equals the plaintext. | `python3 scripts/add_reserved_member.py <in.ufw> <AREA_NAME> <payload.bin> -o <out.ufw> [--chipkey 0xB165]` |
| `fix_area_table.py` | Grafts the DG01 or BG02 OEM's `EXT_RESERVED`/`RESFS` directory into a built `.ufw`'s app-area chain. `isd_download` enforces ascending address order, so a resource area before BTIF cannot be declared after it. The two 32-byte entries are copied verbatim from the OEM dump (their CRCs are position-independent). Container offsets, `imgsize` and CRCs are rebuilt as required. Pass the private BG02 factory dump with `--oem` for that board. | `python3 scripts/fix_area_table.py <in.ufw> [-o <out.ufw>] [--oem firmware/oem_DG01.bin] [--chipkey 0xB165]` |
| `check_dg01_geometry.py` | Checks the DG01 or BG02 factory area table, including the JLFS entry header CRCs, `app_dir_head`, and the RESFS preserve flag. A BG02 image needs the 2 MiB geometry. Deliberate resource restore images can pass `--allow-resfs-member`. | `python3 scripts/check_dg01_geometry.py <flash.bin\|*.ufw> [chipkey_hex] [--board dg01\|bg02] [--allow-resfs-member]` |
| `inspect_bg02_panels.py` | Recovers the two LCD registrations and initialization command tables from a private BG02 V35922 stock backup. Validates the application CRC before decoding. | `python3 scripts/inspect_bg02_panels.py /path/to/bg02-read1.bin` |
| `inspect_bg02_inputs.py` | Recovers the factory ADKEY divider configuration, hardware reset setting and two I²C controller configurations from the private BG02 V35922 stock backup. | `python3 scripts/inspect_bg02_inputs.py /path/to/bg02-read1.bin` |
| `bg02_image.py` | Shared offline checks for application and JLFS file integrity, the wired CODE tail and the factory trailer. | Imported by the BG02 tools. |
| `inspect_bg02_ota.py` | Compares a BG02 app-only UFW's BLE RCSP loader with the V35922 and custom staging windows offline. With `--app-bin`, checks the embedded application against the current build. See the [hardware trial](../docs/bg02-hardware.md#windows-ota-trial) for runtime results. | `python3 scripts/inspect_bg02_ota.py /path/to/bg02-read1.bin custom-bg02.ufw --app-bin app.bin` |
| `prepare_bg02_code.py` | Verifies the candidate UFW and factory area tables and CRCs, then prepares the 0xF9000-byte wired CODE image with the original factory trailer. | `python3 scripts/prepare_bg02_code.py custom-bg02.ufw /path/to/bg02-read1.bin code.bin` |
| `patch_config_dat.py` | Patches a JCRT `config.dat` in place (or writes `.patched.dat`), recomputing per-item, item-head, and self CRCs. Can set the `ver_info` VER field or replace a named item's full payload (same size only). | `python3 scripts/patch_config_dat.py <config.dat> [--ver-info-ver 0x9901] [--set-payload <name> <hex>] [--in-place] [--dry-run]` |

## Repack (legacy)

| Script | What it does | Invocation |
|---|---|---|
| `repack-jieli-ufw.sh` | **LEGACY.** Repacks a JieLi BR35 `.ufw` from a `fwunpack_newfw.py` unpack dir (+ per-file overrides) via `wine isd_download.exe` in Docker, with optional chipkey `-key` and Qix wrapper. **The canonical repack path is now `tools/ufw-repack/repack_ufw.py`** (pure Python, no wine/Docker); prefer it. Kept for reference. | `scripts/repack-jieli-ufw.sh <input-unpack-dir> <output-dir> [--override files/X=path ...] [--stage DIR] [--chipkey-bin FILE] [--qix-version X.Y.Z]` |

## Subdirectories

- `hw-vector-b/` — USB-capture scripts for probing the badge's MaskROM/USB-ISP behavior (`capture.sh`, `poll.sh`, `auto-dump.sh`). See `hw-vector-b/README.md`.
- `maskrom-analysis/` — binary-analysis scripts that cross-reference MaskROM stub addresses and the SCSI/USB-update hook against `app.bin` dumps (`maskrom_xref.py`, `check_scsi_hook.py`). See `maskrom-analysis/README.md`.
