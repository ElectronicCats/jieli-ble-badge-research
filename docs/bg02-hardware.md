# BG02 / LJ733_MB_V1.5 hardware research

Experimental support for one 240 × 240 round AliExpress badge with factory
firmware **V35922**, a **2 MiB** flash and an **ST7789P3** display. Check the PCB
revision and flash layout before using this target. A BLE name of `BG02` alone
does not establish compatibility. The E87 and DG01 images use 4 MiB layouts.

1. [Identify the hardware](#identified-hardware) and make [two verified backups](#physical-access-and-firmware-acquisition) with a Pico W. Keep them private and retain a wired recovery path.
2. [Build and check the app-only package](#build-and-packaging). Packaging requires the original factory dump for the resource directory and staging checks.
3. Review the [Windows OTA trial](#windows-ota-trial) before flashing. Once the custom updater is installed, open **Settings → Update** for [subsequent updates](#custom-to-custom-updates).

**Risk of data loss.** The OTA loader writes into the resource area. Even a
successful application update can change settings and user data. Never restore
a full dump from another unit. The two flash windows below were empty on the
tested badge. Recheck the layout if resources have changed since acquisition.

## Hardware validation

| Test | Result on this LJ733_MB_V1.5 |
|---|---|
| Wired backup and restore | Two identical 2 MiB reads. Factory restore matched every byte and stock touch worked. |
| Display and controls | LCD ID `0x8181B3`, two distinct keys, touch ID `0xC1`. Swipe, Settings and Back worked with the charger removed. |
| First wireless install | Restored V35922 → V9. The linked application matched the wired readback after a retry. |
| Repeat wireless installs | Wired V10, then V10 → V11 → V12 → V13 over BLE. V13 powered off and woke twice. |
| Still unverified | Direct V35922 → V13, XL9853 hardware, other PCB revisions, individual tools such as Scanner, and off-state current. |

V4 through V13 are historical test labels. V13 (`BG02 OTA 4`) was the
last build tested on hardware. The revised code displays `BG02 UPDATE`.
It locks Back and the long-press gesture when the native RCSP inquiry
is accepted and releases the lock on a failed download or aborted connection.
The revised controls still need a physical test, including failure and retry.

To display the `BG02 INPUT` overlay with heartbeat, LCD ID, ADC values and
touch counters, add `BG02_INPUT_DEBUG=1` to a clean SDK menu build.

## Identified hardware

| Item | Observed value |
|---|---|
| Name in About and BLE | BG02 |
| Manufacturer / model string | LJ733 |
| PCB revision | LJ733_MB_V1.5 |
| PCB date code | 20251203 |
| SoC package marking | AC7076A6, JL logo |
| Bootloader and flash header | BR35 UBOOT1.00, AC707N |
| Main oscillator | 24.000 MHz |
| Internal SPI NOR | 2 MiB, ID `0x856015`, LoaderV2 device type 3 |
| Chip key read from the unit | `0xB165` |
| LCD | 240 × 240 round module, confirmed through stock BLE dial dimensions |
| LCD firmware registrations | `st7789p3` (ID `0x8181B3`), `xl9853` (ID `0x985300`) |
| Touch driver in stock firmware | `tp_cst816d`, live chip ID `0xC1` |
| Factory About firmware | V35922 |
| RCSP firmware version | 1.16.2.28 |
| RCSP project code | `jl_sdk_ac697_publish` |
| RCSP VID/PID | `0x0002 / 0x008c` |

The BG02 shares the DG01's SoC family, chip key, and RCSP transport. Its 2 MiB
flash, 240 × 240 display, and newer PCB require their own board configuration.
The photos show LCD back markings `BL 0150011 1` and `PS26.09.18`. The live
V4 diagnostic screen identified this individual panel as ST7789P3
(`0x8181B3`). The factory application also supports XL9853.

## Controls and power

Swipe to open **BADGE TOOL**. Button 2 opens the menu and moves the focus.
Button 1 selects. A two-second hold of button 1 returns to the lock screen
on release. The same gesture on the lock screen suspends the display and
touch while the CPU continues to poll the buttons.

With the charger unplugged, open **Settings → Power off**. After about
one second select **Confirm off**. The confirmation expires after four
seconds. Press and release the first (select) button for about one second
to turn the badge back on. A continuous eight-second hold is still a
hardware reset.

The UI handles the request after the LVGL input callback returns. It
checks for released buttons, no charger and no active update, turns off
BLE and flushes buffered settings when enabled. It then suspends the
display and touch, powers down the DAC, enables PB7 wake and calls the
SDK's `power_set_soft_poweroff()`. The optional CPU sleep mode remains
unchanged. See `SDK/apps/common/ui/lvgl_v8/lvgl_main.c`.

The SDK returns `VM_RAM_FLUSH_NONE` (−242) for an empty settings queue.
Accepting that status as well as `VM_ERR_NONE` fixed V12's spurious
`Settings save failed` message. The confirmation timed out on V12. With
V13 the display stayed dark for ten seconds until a short select press.
On a second cycle brightness returned from 3/6 to the startup default
of 6/6 and touch worked. This is consistent with a fresh boot.

## Physical access and firmware acquisition

The circular front display assembly is adhesive-mounted. Gently lift the front
assembly from the case, keeping the display's flex attached and avoiding
tension on its connector. The PCB is held with two screws. The board has a
battery, speaker, display/touch flex connectors, a 24 MHz oscillator and two
small round USB data pads near that oscillator. Their D+/D− identity was
confirmed with a multimeter. The unpopulated connector footprint immediately
below those pads provided ground.

The following arrangement succeeded on a Raspberry Pi Pico W (RP2040),
using the existing battery to power the badge.

| Pico W header | BG02 |
|---|---|
| Pin 1 / GP0 | D+ through 150 Ω |
| Pin 2 / GP1 | D− through 150 Ω |
| Pin 3 / GND | Ground on the unpopulated connector footprint |

Follow the [Pico W reader and recovery guide](../tools/pi-pico-jl-dongle/br35-transporter/README.md)
for build instructions, the two-read comparison and recovery commands.
During wireless tests the Pico remained wired in BOOTSEL mode. Opening
its console CDC port at 1200 baud after badge boot released both data
pins. Reinstall the recovery UF2 on `RPI-RP2` to use it again.

Power the Pico from the host PC. Connect only the three signals above to the
badge. Verify polarity and continuity before powering it.

The tested Pico firmware is an adaptation of
[FM-1-transporter](https://github.com/kurogedelic/FM-1-transporter) at commit
`14fd4dfe08b5afb403693142b07fcb21a95092ba` (MIT). It emits USB_KEY `0x16EF`,
MSB first at approximately 50 kHz with alternating D+/D− clock/data assignments,
then hands the pins to Pico-PIO-USB. The badge was switched fully off, the Pico
was plugged into the PC, and the badge was switched on while the key was running.

The Pico reported the following sequence.

- D+ pull-up detected following the key, followed by a 20 ms calibration-pulse
  phase and handoff to the USB host.
- Full-speed USB device `4c4a:2942` enumerated. The SCSI inquiry identified
  BR35 UBOOT1.00.
- Uploaded the 27,648-byte pre-encrypted BR35 loader supplied by
  `tools/jl-uboot-tool/data/loaderblobs/usb/br35loader.bin` into RAM at
  `0x102600`, then jumped with argument `0x0081`. The loader reported a
  32 KiB USB buffer; the Pico used 4 KiB reads.
- Queried the chip key and flash ID, then independently read all of
  `[0x000000, 0x200000)` twice. Both CRC32-checked transfers succeeded.
- The two 2,097,152-byte raw images compared byte-for-byte. The stock
  application was restarted and BG02 advertisements were observed again.

## Factory flash geometry

The following ranges were read from the actual factory JLFS directory.
Every entry's header CRC16 was verified after decoding the top-level entries
with `0xFFFF` and SFC-descrambling the app area with chip key `0xB165`.

| Region | Start | Size | End (exclusive) | Factory attribute / reserve |
|---|---:|---:|---:|---|
| PRCT | `0x000000` | `0x0F9000` | `0x0F9000` | `0x92 / 0x82` |
| VM | `0x0F9000` | `0x00B000` | `0x104000` | `0x12 / 0x81` |
| MODE | `0x104000` | `0x089000` | `0x18D000` | `0x92 / 0x81` |
| RESFS (EXT_RESERVED child) | `0x18D000` | `0x06E000` | `0x1FB000` | `0x92 / 0x81` |
| EXIF | `0x1FD000` | `0x001000` | `0x1FE000` | `0x92 / 0x81` |
| BTIF | `0x1FE000` | `0x001000` | `0x1FF000` | `0x92 / 0x81` |
| key_mac (top-level) | `0x1FF000` | `0x001000` | `0x200000` | `0x12 / 0x01` |

The top-level `app_dir_head` is at `0x1000`. Its first child, `app.bin`, begins
at `0x1100` and is 987,919 bytes. Its decoded data CRC16 is `0x5FDC`, matching
the directory. The separate EXT_RESERVED directory has the RESFS child with
reserve option 1 (preserve on code download). The free space between RESFS
and EXIF is only 8 KiB. The stock RESFS header declares a `0x16000`-byte
volume. Every sector in `[0x1A4000, 0x1FB000)` was erased in both backups.

| Use within RESFS | Range (end exclusive) | Size |
|---|---|---:|
| Custom data partition | `[0x1A4000, 0x1B4000)` | 64 KiB |
| Custom RCSP loader staging | `[0x1DD000, 0x1FB000)` | 120 KiB |

## Build and packaging

Install all native post-build tools, including `isd_download`. The Linux wrapper accepts the following command after
[SDK setup](build-badge-firmware.md). The hardware tests used the manual
Windows workflow below. Linux compilation for BG02 remains unverified.

```sh
scripts/build-badge-fw.sh --board bg02 --ota ../custom-bg02.ufw --stock-dump /path/to/private/bg02-read1.bin
```

Keep using the original factory backup for subsequent builds. The offline
check verifies the factory application and three V35922 update routines,
both area tables, the empty data and staging ranges, the UFW directory,
flash and OTA member CRCs and the loader size against both staging limits.
The wrapper also compares the packaged application with the current `app.bin`.
Passing `--app-bin` to the standalone inspector performs the same comparison.
It cannot check the current contents of a live badge.

The Windows V13 application was 984,352 bytes. Its packed flash member
was `0xF6000` bytes with a declared `0xF9000`-byte PRCT region.

### Windows build

The pinned SDK commit is `d0167685d032d745d88fe50233302edd46941622`.
The [vendor Windows toolchain 2.5.3](https://jl-update.oss-cn-shenzhen.aliyuncs.com/2.5.3.exe)
was extracted into a workspace directory. The following PowerShell commands
apply the patch and use the SDK's own GNU Make, the extracted compiler and Git for Windows' shell. Substitute
absolute paths without spaces for the local SDK, compiler and Git installation.
Start in the repository root with a clean SDK checkout to avoid reusing
objects from another board.

```powershell
$root = 'tools/community-re/jieli-sdks/e_badge_707_sdk_200'
git submodule update --init $root
if ($LASTEXITCODE) { throw 'SDK checkout failed' }
git -C $root apply (Resolve-Path 'patches/badge/badge-menu.patch').Path
if ($LASTEXITCODE) { throw 'Unable to apply the SDK patch' }
$sdk = (Resolve-Path "$root/SDK").Path.Replace('\','/')
$tc = 'C:/tools/jl-pi32'
$git = 'C:/Git'
$env:Path = "$sdk/tools/utils;$tc/bin;$git/usr/bin;$git/bin;" + $env:Path
Push-Location $sdk
try {
    & "$sdk/tools/utils/make.exe" -j8 MENU=1 BOARD=bg02 `
        "TOOL_DIR=$tc/bin" "SYS_LIB_DIR=$tc/pi32v2-lib/r3-large" `
        "SYS_INC_DIR=$tc/pi32v2-include" "SHELL=$git/bin/bash.exe" `
        'MKDIR=mkdir -p' 'FIXBAT=echo' 'RUN_POST_SCRIPT=echo'
    if ($LASTEXITCODE) { throw 'Build failed' }
} finally {
    Pop-Location
}
```

This links `cpu/br35/tools/sdk.elf` with the automatic download step disabled.
In the same PowerShell session, extract the sections in packer order and copy
the supporting files into a new working directory outside the repository.
Use a fresh directory for each build so an older package cannot mask a failure.

```powershell
$src = "$sdk/cpu/br35/tools"
$work = (New-Item -ItemType Directory -Path '../bg02-package').FullName
$sections = @('.text', '.data', '.data_code', '.overlay_aec', '.overlay_aac',
              '.ps_ram_data_code', '.dcache_ram_data', '.icache_ram_data_code')
$app = [IO.File]::Open("$work/app.bin", [IO.FileMode]::CreateNew)
try {
    foreach ($section in $sections) {
        $file = "$work/$($section.Substring(1)).bin"
        & "$tc/bin/llvm-objcopy.exe" -O binary -j $section "$src/sdk.elf" $file
        if ($LASTEXITCODE) { throw "objcopy failed for $section" }
        $bytes = [IO.File]::ReadAllBytes($file)
        $app.Write($bytes, 0, $bytes.Length)
    }
} finally {
    $app.Dispose()
}
foreach ($name in 'isd_download.exe', 'uboot.boot', 'ota.bin', 'br35loader.bin',
         'cfg_tool.bin', 'p11_code.bin', 'stream.bin', 'flash_params_v3.bin',
         'script.ver', 'isd_config.ini') {
    Copy-Item -LiteralPath "$src/$name" -Destination $work
}
Copy-Item -LiteralPath "$src/download/watch/config.dat" -Destination $work
```

Disconnect the badge from any native USB download interface before running
the vendor packer offline.

```powershell
Push-Location $work
try {
    & .\isd_download.exe -tonorflash -dev br35 -boot 0x102600 -div8 -wait 300 `
        -uboot uboot.boot -app app.bin -res cfg_tool.bin p11_code.bin stream.bin config.dat `
        -flash-params flash_params_v3.bin -output-fw jl_isd.fw -output-ufw update.ufw
} finally {
    Pop-Location
}
```

The expected USB status is `Device Offline`. The packer still generates
`update.ufw`. The offline image can be prepared for the factory geometry
using the existing repository scripts. From the repository root, substitute
the private original backup path and keep all artifacts outside the repository.

```sh
python tools/ufw-repack/make_app_only_ufw.py ../bg02-package/update.ufw ../bg02-package/app-only.ufw
python scripts/inject_chipkey.py --ufw ../bg02-package/app-only.ufw --output ../bg02-package/rekeyed.ufw --chipkey 0xB165
python scripts/fix_area_table.py ../bg02-package/rekeyed.ufw -o ../bg02-package/custom-bg02.ufw --oem /path/to/private/bg02-read1.bin --chipkey 0xB165
python scripts/inspect_bg02_ota.py /path/to/private/bg02-read1.bin ../bg02-package/custom-bg02.ufw --app-bin ../bg02-package/app.bin
```

The packer's VM warning applies to the default staging path. See the
[wireless trial](#windows-ota-trial) for the alternative used by V35922.
The wired test uses the CODE region with the original final
32-byte factory trailer preserved at the end of PRCT and the original
data regions outside PRCT retained.

After removing the secondary flash member, re-keying and grafting the OEM
area table, the wired CODE image can be composed and checked locally:

```sh
python scripts/prepare_bg02_code.py ../bg02-package/custom-bg02.ufw /path/to/private/bg02-read1.bin ../bg02-package/code.bin
```

The script verifies both area tables and the candidate's app and file CRCs
before creating the 0xF9000-byte CODE image. It refuses to overwrite an existing output.

## BLE OTA

The factory VM region is 44 KiB. The SDK's native single-bank BLE RCSP
loader occupies `0x10C6A` bytes. The packer checks for `0x11000` bytes
(68 KiB) in VM. The factory application has an additional staging path.
JieLi's
[single-backup OTA documentation](https://doc.zh-jieli.com/Apps/Android/ota/en-us/master/other/qa.html)
describes downloading the loader into flash, rebooting into it, and
reconnecting to transfer the application. This avoids needing a second
full-size application bank.

### Windows OTA trial

Use a charged badge, disconnect its charger and close any other BLE
client. Compare the About and RCSP identifiers above before considering a
different unit. Keep the original backup private. The UFW packaging step
uses its resource directory. Never restore an entire flash dump from
another badge. A matching BLE name alone cannot establish flash geometry.

Use the local `qix-ble` client. Set `$badge` to the intended device's BLE
address and `$image` to the exact UFW that passed the offline checks.

```powershell
$env:PYTHONUTF8 = '1'
$badge = Read-Host 'Badge BLE address'
$image = (Resolve-Path '../bg02-package/custom-bg02.ufw').Path
qix sysinfo $badge --kind target
```

`--check-app` confirms normal application mode only. It cannot identify
the PCB, inspect the flash layout or tell whether a package belongs to
this badge. Keep authentication enabled. Avoid using `--probe-only` as
a passive check. The client stops after E2, but the single-bank SDK
can already begin preparing the loader when it accepts that inquiry.

After reviewing the target and recovery plan, the following command
starts the update. On Linux the client can refresh the host bond.

```powershell
qix -v rcsp-flash $badge $image --check-app --timeout 10 --relink-delay 7
```

The test used a private instrumented runner around the same
`RcspOtaUpdater` calls. The `--check-app` option reproduces the initial
GetTargetInfo check. Keep authentication enabled. On this unit E1
requested zero bytes and E2 accepted the inquiry. This gives no assurance
that the particular package will fit. The first transfer disconnected
before an E6 result. The badge later advertised as the factory application
again. The successful retry checked attribute 9 on the same connection
before starting the transfer. The cause of the first disconnect is unknown.

| Stage | Observed result |
|---|---|
| App connection | Attribute 9 byte 0 was 0, negotiated MTU 517 |
| Loader transfer | E8 announced 68,714 bytes, all requested, E6 returned `0x80` |
| Reconnect | Switch command returned 1, last address byte incremented by one, attribute 9 byte 0 was 1, MTU 247 |
| Application | E8 announced 1,003,520 bytes, all requested, E6 returned `0x00`, E7 acknowledged |
| Boot | Dragon lock image, swipe into BADGE TOOL and Settings confirmed |

The successful run took about 79 seconds. The host progress display
tracks the highest requested file offset and can jump forward immediately.
Check the E8 sizes, both E6 results and the new boot. If interrupted,
confirm the current mode before retrying. A loader requires the second
pass, without a fresh E1/E2 sequence. Do not assume a timeout means the
factory application is running.

The Pico W was parked in BOOTSEL throughout BLE transfer. Subsequent
wired readback matched all 983,104 bytes of the linked V9 application.
MODE and the device identity checked by recovery were unchanged. Relative
to the original backup, 18 sectors in `[0x1DD000, 0x1EF000)` changed,
consistent with loader staging. The first two RESFS sectors, some VM
sectors, EXIF and BTIF also changed. Preservation of every setting and
user resource has not been established. The whole CODE region differs
from the prepared wired image at the header and tail. For a later wired
write, take the expected CODE from the live readback.

### Custom-to-custom updates

V9 itself shows a wired-only Update notice. V10 and later builds
use a bounded SDK loader area in `[0x1DD000, 0x1FB000)` and require the
Settings > Update screen for RCSP eligibility. This reservation assumes
the tested resource layout. Qix raw flash writes remain disabled.

The custom charging screen parks the radio. Charge before testing and
disconnect the badge charger before opening Settings > Update. On battery
the menu blocks BLE below 3,770 mV. Both the stock and V10 `cfg_tool.bin`
curves map 3,740 mV to 20%, 3,770 mV to 30% and 3,820 mV to 50%.
The displayed percentage is filtered. Use the Update screen to confirm
readiness. The warning appeared at displayed levels of 9% and 22%.

For the repeat-update trial the Pico installed V10 with a full 2 MiB
readback check, then returned to BOOTSEL. Opening Settings > Update
showed `BG02 OTA 1` and advertised `EC-BADGE` at the original address.
The following command used the local Windows CLI and V11 app-only UFW.
Keep the Update screen open and let the CLI handle both connections.

```powershell
$env:PYTHONUTF8 = '1'
$badge = Read-Host 'Badge BLE address'
$image = (Resolve-Path '../bg02-package/custom-bg02.ufw').Path
qix -v rcsp-flash $badge $image --check-app --timeout 10 --relink-delay 7
```

V10 reported normal application mode. E8 announced 68,714 loader bytes,
E6 returned `0x80` and the badge reappeared one address higher. After a
second authenticated connection, the loader reported attribute 9 byte 0
equal to 1, announced 991,232 bytes, returned E6 `0x00` and received a
reboot request. The two passes took about 85 seconds. After reboot the
operator confirmed the new `BG02 OTA 2` label in Settings > Update and
returned using Back. This was a visible boot check, with no subsequent
wired V11 readback. A percentage near 82% can persist for most of the
second pass while blocks are requested in descending order.

The tests covered V35922 → V9 and V10 → V11 → V12 → V13 on the same
physical badge. The final two transfers each announced 68,714 bytes
for the loader and 1,003,520 bytes for the second pass. Both returned
E6 `0x80` followed by `0x00`. Direct V35922 → V13 installation on
any unit remains untested.

### V35922 staging calculation

**Tested on one LJ733_MB_V1.5 running restored V35922.** The factory
application installed the V9 menu over native BLE RCSP without a partition
change. Both original dumps had the candidate staging window erased.
Static analysis gives an upper bound of 124 KiB in RESFS.

The following addresses use the factory application load base `0x0C000100`.

- The update module installs the state callback at `0x0C0202DE` from
  `0x0C0BA608`. Compare `SDK/apps/common/update/update.c` and
  `SDK/interface/update/update.h` in the pinned SDK.
- State 6 (`EX_UPDATE_CH_UPDATE_START`) branches to `0x0C02037C`.
  The successful path fills the start, usable size, read, write and erase
  fields of `loader_area_t`. The corresponding I/O wrappers start at
  `0x0C01E28E`, `0x0C01E2AC` and `0x0C01E2CA`.
- The allocation routine at `0x0C00FF08` references
  `storage/res_fs_dev/C/`. It starts with `[0x1DB000, 0x1FB000)`,
  adjusts for existing allocations, rounds the start up to a 4 KiB
  boundary and reserves one sector. With no overlap, the loader gets
  `[0x1DC000, 0x1FB000)`, leaving 56 KiB after the rounded loader.
  Content on another badge can reduce this space.

## Panel selection from the stock application

The BG02 driver uses configuration values and initialization commands
recovered from a private V35922 dump. The inspection scripts reproduce the
panel and input findings locally. No stock firmware image is required in Git.

The two panel registrations were recovered from the initialized data in the
V35922 application's LZ4 stream. The linked app base is `0x0C000100` and
the compressed data begins at app offset `0xEEFE0`. The compressor uses
the final 64 KiB of a dictionary ending at app offset `0xBE400`.
Decoding with this dictionary yields two consecutive `lcd_drive` structures
at decoded data offsets `0x120` and `0x158`. Their parameter pointers resolve
to two matching 240 × 240 DBI/SPI configurations.

| Registration | ST7789P3 | XL9853 |
|---|---:|---:|
| Panel ID | `0x8181B3` | `0x985300` |
| Init table (app offset) | `0xE2D4C`, 324 B | `0xE2E90`, 470 B |
| Screen origin | (0, 0) | (0, 40) |
| Screen and input dimensions | 240 × 240 | 240 × 240 |
| SPI mode / pixel type / output format | `1 / 0x27 / 1` | `1 / 0x27 / 1` |
| Frame rate | 60 | 60 |
| Buffers | 2 × 9600 B | 2 × 9600 B |

The SPI parameters correspond to the SDK's `SPI_4WIRE_RGB565_1T8B` mode:
CS on PA7, DC on PA9 and read data on PA8. Both ID callbacks read registers
`0xDA`, `0xDB`, and `0xDC` and combine their bytes into a 24-bit ID.
The ST7789P3 reset routine directly drives PC3, consistent with the existing
SDK LCD reset pin. The port can select the panel by its ID using the SDK
driver-selection mechanism.

Run this command to inspect the registration parameters and command lists.

```sh
python scripts/inspect_bg02_panels.py /path/to/private/bg02-read1.bin
```

## Factory input configuration

The board has two physical buttons. `cfg_tool.bin`, recovered from the factory
JLFS chain and checked against its data CRC, contains config ID 523 (`0x020B`,
`CFG_ADKEY_ID`) at offset `0x35`. Its 20-byte payload at `0x38` matches the SDK's
`struct adkey_info` and two packed `_cfg_adkey` records.

| Field | Factory value |
|---|---|
| GPIO UUID | `0x4F49` (PB7 in `gpio_file_parse.c`) |
| Pull-up type / value | `0 / 1000` (internal pull-up, value in SDK config units) |
| Maximum ADC value | 4096 |
| Hardware long-press reset | enabled, 8 seconds |
| Button 1 UUID / resistance | `0xD191 / 100` |
| Button 2 UUID / resistance | `0xD192 / 330` |
| SDK ADC decision thresholds | 694, 2556 |

Live V5 diagnostic measurements showed idle near 4015, the first physical
button at 0, and the second at 373. Both pressed values fell in the lower
factory decision window. The BG02 port therefore uses the measured
midpoints 186 and 2194 for this board revision to discriminate the two
buttons. `KEY_AD_NUM0` is 10 and `KEY_AD_NUM1` is 11 in the pinned SDK.

The long-press reset and the wake input share PB7. The first four fields
of the factory P33 wake descriptors at application offsets `0xE6200`
(battery charger), `0xE6214` (LDO input) and `0xE6228` (PB7) match the
linked V11 descriptors. PB7 uses a 10 kΩ pull-up and a falling edge.
See `SDK/cpu/br35/power/key_wakeup.c` and `power_port.c`. The latter
protects the ADKEY input during soft power-off. The hardware reset is
configured separately as `PB07_08_0`.

### Touch controller

The V35922 touch-task initialization at linked address `0x0C004AD4` selects
hardware I²C controller 0. Its configuration at app offset `0xE20DC` specifies
PA6 (SCL), PA5 (SDA), 100 kHz, and the 10 kΩ pull-up input mode. Calls around
`0x0C004C3A` read register `0xA7` at address `0x15` and explicitly accept
chip IDs `0xB6` and `0xC1`. The reset routine at `0x0C003748` toggles bit 3 of
the PC GPIO registers (`0xFD3208` register window). The interrupt setup at
`0x0C004D04` configures PB8. The task reads seven bytes from register 0 at
`0x0C004DBA`, with the finger count in byte 2, X in bytes 3–4 and Y in bytes
5–6. PC3 is shared with the LCD reset. In the port, LCD initialization owns
PC3 and the touch task starts after panel initialization. The port polls hardware I²C0 about
every 20 ms. The optional diagnostic counts samples where PB8 is low.
The falling-edge interrupt configuration above belongs to the stock firmware.

The V8 diagnostic screen reported `TP C1`, 4,930 successful reads and
last coordinates (100, 211). Tapping Settings and Back confirmed that
the unrotated coordinates match the visible targets.

The factory button configuration and both I²C controller configurations can
be read from the stock dump with the following command.

```sh
python scripts/inspect_bg02_inputs.py /path/to/private/bg02-read1.bin
```
