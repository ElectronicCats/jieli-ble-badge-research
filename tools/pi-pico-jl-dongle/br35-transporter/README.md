# Pico W BR35 flash acquisition and recovery

The BG02 (LJ733_MB_V1.5) has been successfully dumped using this read-only
adaptation of [FM-1-transporter](https://github.com/kurogedelic/FM-1-transporter).
The [upstream copyright and MIT license](LICENSE.fm1) accompany the patches.
The source revision is `14fd4dfe08b5afb403693142b07fcb21a95092ba`. The patch and preparation script reproduce the firmware tested
on the BG02, including the USB_KEY handshake, PIO USB host, and BR35 RAM loader.
See [BG02 hardware research](../../../docs/bg02-hardware.md) for the acquisition
record and the actual flash geometry.

## Build

Prerequisites: Python 3, Git, Pico SDK 2.2.0 (including its submodules), an ARM
GCC toolchain, CMake, Ninja or Make, GNU `patch`, and the initialized
`tools/jl-uboot-tool` submodule. Use the normal Raspberry Pi Pico SDK environment.
On Windows, the official Pico SDK tools and Git for Windows provide the required
compiler, CMake, Ninja and patch.

From the repository root:

```sh
git submodule update --init tools/jl-uboot-tool
cd tools/pi-pico-jl-dongle/br35-transporter
python prepare.py
cmake -S .work/FM-1-transporter -B .work/FM-1-transporter/build-br35 -DPICO_BOARD=pico_w
cmake --build .work/FM-1-transporter/build-br35 --target fm1_transporter
python -m pip install pyserial
```

`prepare.py` downloads the exact upstream commit, applies the tested patch,
and generates the flash reader's header from the checked BR35 RAM loader in
the UBOOT tool submodule. The generated loader header and the SDK build stay
in the ignored work directory. Copy the resulting
`.work/FM-1-transporter/build-br35/fm1_transporter.uf2` onto the Pico's BOOTSEL
volume (`RPI-RP2`).

## Wire and dump

Turn both devices off before wiring. Supply the badge from its own battery
and the Pico W from PC USB.

| Pico W | Badge |
|---|---|
| GP0, physical pin 1 | D+ through 150 Ω |
| GP1, physical pin 2 | D− through 150 Ω |
| GND, physical pin 3 | GND |

Leave VBUS, VSYS, and 3V3 disconnected. The tested badge has two USB data pads
near its 24 MHz crystal. Check pad identity by continuity before soldering.

Plug in the Pico while the badge is fully off. There are two CDC serial ports:
the first interface carries logs, the second the data protocol. The following
examples use Windows COM port names; substitute your actual port names on
Windows or Linux.

```sh
python dump.py ports
python dump.py --port COM8 logs --seconds 60
```

Power the badge on with the log monitor running. The console should report
`UBOOT READY` and `JL: loader running`. In a second terminal:

```sh
python dump.py --port COM9 ping
python dump.py --port COM9 info
python dump.py --port COM9 dump /path/to/private/backup
python dump.py --port COM9 runapp
```

If the BG02 is already powered on and its application has D+ pulled up,
`python dump.py --port COM9 rekey` makes the Pico wait for the badge to
reset. Wait for `REKEY: waiting for D+ to drop` on the log port, then hold a
badge button until its screen blanks (about eight seconds) and release.
The extended wait was tested on a BG02 running the first custom image.

The dump command requires a recognized 2 MiB SPI NOR flash. It reads the whole
flash twice, checks both transport CRCs, saves separate images and compares them.
Keep them outside the repository because they contain factory firmware and
per-unit identity data. The command `runapp` exits the temporary loader; unplug
the Pico and disconnect the badge before using the badge normally.

This firmware has been bench-tested on the BG02 and is configured for its
2 MiB flash. Other board variants need separate validation and a capacity-
appropriate build.

## Wired recovery and CODE-region programming

The optional recovery build adds the sector erase/write/readback protocol
tested on the BG02 with chip key `0xB165`, device type 3 and flash ID
`0x856015`. It is prepared in its own checkout:

```sh
python prepare.py --recovery
cmake -S .work/FM-1-transporter-recovery -B .work/FM-1-transporter-recovery/build-br35 -DPICO_BOARD=pico_w
cmake --build .work/FM-1-transporter-recovery/build-br35 --target fm1_transporter
```

Install that checkout's UF2 on the Pico. Run the recovery commands from
this directory. These commands also use the repository's geometry checker
under `scripts/` and its `tools/ufw-repack` dependencies. Keep the two complete identical
factory backups and use the factory-matched CODE image created by
`scripts/prepare_bg02_code.py`. Enter UBOOT, then preview the operation:

```sh
python recover.py --port COM9 --backup /path/to/private/backup --code code.bin program
```

Before opening the serial port, the tool verifies the V35922 reference,
the geometry, application and file CRCs, erased tail and original factory
trailer on the bytes it will use. It then checks the unit's flash identity,
live MAC and expected CODE bytes. CRCs detect accidental corruption and
cannot authenticate the source of a package.

**Recovery limit.** Both operations require a matching live MAC and two
complete, identical original V35922 dumps. A blank, damaged or mismatched
identity sector prevents automatic recovery. Keep the original backups
and pre-write snapshot. Never substitute data from another badge.
A wired CODE image captured after OTA can differ from the prepared
image. Use an exact live readback for `--previous-code` in that case.
To actually write the CODE region and fully verify the result, save a new
pre-write snapshot and request execution:

```sh
python recover.py --port COM9 --backup /path/to/private/backup --code code.bin --snapshot /path/to/private/pre-custom.bin --execute program
```

Subsequent test builds may pass `--previous-code` with the exact verified
CODE image currently installed. Only changed sectors are written, with
the boot header sector last. The factory data regions outside CODE are
retained. The tool verifies the saved snapshot before writing. On a reported
failure during programming it attempts to recover the pre-write
snapshot and verifies the result if the loader remains available.

Restoring rewrites every changed sector, including settings and resources.
It has no automatic rollback. Preview the restoration first and then add
`--execute` when ready:

```sh
python recover.py --port COM9 --backup /path/to/private/backup restore
```

After verification, use `dump.py --source .work/FM-1-transporter-recovery
--port COM9 runapp` to boot the installed application.
