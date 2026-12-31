# Browser installer

The [installer](https://eric-rolph.github.io/esp32-radar-tracker/install/) serves the v3.0.0 release from GitHub Pages. Each row of [boards.json](../../docs/install/boards.json) represents one compiled preset. A selector can change the board to keep the combination valid. The confirmation dialog lists the complete selection before requesting device access.

| Hardware | Browser path | Checks and limits |
| --- | --- | --- |
| ESP32, S3, C3 | Web Serial with [Espressif esptool-js](https://github.com/espressif/esptool-js) | Exact chip and flash size, protection checks, merged image at 0x0, automatic flash digest verification |
| Uno R3 and Mega 2560 | Web Serial with [Optiboot and STK500v2](https://github.com/arduino/ArduinoCore-avr/tree/master/bootloaders) | Chip signature required. Writes application pages and reads them back. Only stock bootloaders at 115200 baud |
| Teensy 4.1 | WebHID with [HalfKay](https://github.com/PaulStoffregen/teensy_loader_cli) | Unlocked 4.1 only. Checks the HalfKay model usage. No read-back |
| Pico, Feather M0 and nRF52840 | Browser folder picker on the UF2 boot drive | Checks INFO_UF2.TXT. The [nRF52840 bootloader](https://github.com/adafruit/Adafruit_nRF52_Bootloader) must report S140 6.1.1. RPI-RP2 identifies the RP2040 family, so confirm the physical Pico model |
| Nucleo F411RE | Browser folder picker on ST-LINK mass storage | Requires board prefix 0740 in MBED.HTM or DETAILS.TXT. Use STM32CubeProgrammer if the drive is absent or unidentified |

A browser may block access to a drive root. Virtual drives can also restart during a copy. Use the manual files if needed. Verify operation with real telemetry after reboot. No hardware testing is implied by a successful CI run.

## Local preview

Use Node.js 22.12+ and Python 3.10+. From the repository root run the following commands.

```sh
npm ci --prefix utils/installer --ignore-scripts --no-audit --no-fund
npm run build --prefix utils/installer
python utils/installer/prepare.py
node --test tests/installer.test.mjs
python -m http.server 8080 --bind 127.0.0.1 --directory docs
```

Visit [the local installer](http://127.0.0.1:8080/install/). For browser tests, install Playwright for Python and Google Chrome, then run `python tests/installer_smoke.py`. The test uses a mock port picker and never requests a physical device.

## Release updates

The Pages workflow bundles the locked Espressif dependency, downloads the combined release archive, checks its pinned SHA-256, and stages the allowlisted files in ignored `docs/install/assets/`. An optional ZIP path passed to `prepare.py` avoids the download. The browser checks the selected image against the staged digest before writing. HEX conversion only accepts the contiguous address layouts of this release.

When changing releases, verify the new archive digest independently, update the release links, version checks, wiring data and loader assumptions, then rerun both test suites. Always review voltage levels, board revisions, memory maps and bootloader requirements before testing on hardware.
