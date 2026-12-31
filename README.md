# ESP32 Radar Tracker

[![CI](https://github.com/eric-rolph/esp32-radar-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/eric-rolph/esp32-radar-tracker/actions/workflows/ci.yml)
[![Live Web Serial Scope](https://img.shields.io/badge/Web%20Serial%20Scope-Live%20Demo-22e884?logo=googlechrome&logoColor=white)](https://eric-rolph.github.io/esp32-radar-tracker/)
[![Platform](https://img.shields.io/badge/Multi--board-Arduino%20%2B%20CircuitPython-38bdf8)](arduino/ESP32_Radar_Tracker.ino)
[![License: MIT](https://img.shields.io/badge/license-MIT-34d399)](LICENSE)

Track up to three targets with an LD2450, measure distance with a presence radar, or monitor a simple digital motion output. Run it on a microcontroller with a screen, stream USB data to a browser, or use both.

**[Install firmware from your browser](https://eric-rolph.github.io/esp32-radar-tracker/install/)**. Choose a board, radar or display and check all three fields before wiring. The installer matches one of the 13 [v3.0.0 builds](https://github.com/eric-rolph/esp32-radar-tracker/releases/tag/v3.0.0) and shows its wiring, USB instructions and manual downloads.

Use desktop Chrome or Edge over HTTPS. Close serial monitors and back up the board first. ESP32 and Uno/Mega use Web Serial. Teensy 4.1 uses WebHID in programming mode. Pico, Feather and compatible Nucleo boot drives use a file copy when the browser allows directory access and the drive identifies the board. Otherwise use the included installation PDF and firmware files. Hardware verification is pending. See the [installer build and testing guide](utils/installer/README.md).

**[Open the Web Serial scope](https://eric-rolph.github.io/esp32-radar-tracker/)** or open [docs/index.html](docs/index.html) from this checkout. Try the tracking, distance and presence demos without a board. Use **Record CSV** to capture readings locally.

[![The browser radar scope showing three simulated targets on a 6-metre fan, with distance, angle and speed for each](docs/radar_scope_preview.png)](https://eric-rolph.github.io/esp32-radar-tracker/)

## Pick a setup

| What you have | Where to start |
| --- | --- |
| ESP32-S3 with LD2450 and SSD1306 | [Original wiring](#wiring) and either firmware below |
| ESP32, Pico, Feather, Nucleo, Teensy, Mega or Uno | [Board and pin table](HARDWARE.md#board-presets) and Arduino |
| LD2410, LD2410S, LD1125H, MR24HPC1 or a digital OUT pin | [Sensor modes](HARDWARE.md#sensor-modes) in Arduino or CircuitPython |
| A different OLED, SPI TFT or no screen | [Display choices](HARDWARE.md#displays) and [custom builds](HARDWARE.md#mix-and-match) |

**Arduino** has 13 PlatformIO presets for 11 boards, four OLED layouts, three SPI TFT drivers, a headless option and an optional alert pin. **CircuitPython** supports SSD1306 displays and USB-only operation. Both report proximity zone entries and distinguish an empty reading from stale data.

## Original ESP32-S3 build

### Parts

- **ESP32-S3 board.** DevKitC-1 or Unexpected Maker ProS3
- **HLK-LD2450** radar sensor
- **SSD1306 OLED,** 128×64, I2C
- A USB-C data cable and hookup wire

You can leave out the OLED and use only the browser scope. In CircuitPython, set `DISPLAY_MODE = "diagnostic"` if you do.

## Wiring

> [!WARNING]
> **This table is only for the LD2450 and SSD1306.** Use the ProS3 column for the Arduino `pros3` preset and CircuitPython on a ProS3. GPIO17 and GPIO18 control the ProS3 LED. Other modules can require different voltages and speeds.

| Part and pin | ProS3 | Arduino DevKitC-1 |
| --- | --- | --- |
| **Radar** `VCC` | 5V | 5V |
| **Radar** `GND` | GND | GND |
| **Radar** `TX` | GPIO44 | GPIO17 |
| **Radar** `RX` | Optional GPIO43 | Optional GPIO18 |
| **OLED** `VCC` | **3.3V** | **3.3V** |
| **OLED** `GND` | GND | GND |
| **OLED** `SDA` | GPIO8 | GPIO8 |
| **OLED** `SCL` | GPIO9 | GPIO9 |

The radar needs a regulated 5 V supply. Its serial link runs at **256000 baud**. The OLED can use address `0x3C` or `0x3D`, because the firmware tries both.

This diagram shows the **CircuitPython** pins:

![Wiring diagram for CircuitPython: radar TX to GPIO44, radar RX to GPIO43, OLED SDA to GPIO8, OLED SCL to GPIO9, radar on 5V and OLED on 3.3V](docs/wiring_diagram.svg)

## Flash it with CircuitPython

1. Install CircuitPython 9.x on the board.
2. For an OLED, copy the `adafruit_ssd1306`, `adafruit_framebuf` and `adafruit_bus_device` libraries to `CIRCUITPY/lib/`. Add `neopixel` if you want the LED.
3. For OLED text, copy [`font5x8.bin`](https://github.com/adafruit/Adafruit_CircuitPython_framebuf/blob/main/examples/font5x8.bin) to the top level of the `CIRCUITPY` drive.
4. Copy [`circuitpython/code.py`](circuitpython/code.py), [`ld2450.py`](circuitpython/ld2450.py) and [`presence.py`](circuitpython/presence.py) to the drive root.
5. Set `SENSOR`, the pins, `OLED_HEIGHT` (32 or 64) and `DISPLAY_MODE` in `code.py`. Set `SENSOR = "GPIO"` and choose `PRESENCE_PIN` for a digital sensor.

| Style | What it shows |
| --- | --- |
| `"alien"` (default) | Sci-fi motion tracker with dotted range arcs |
| `"sweep"` | A rotating radar sweep |
| `"minimal"` | A plain list of targets with distance and speed |
| `"diagnostic"` | USB only, no OLED libraries or font required |

The firmware tries IO43/IO44, then board TX/RX aliases. It uses STEMMA I²C when available, otherwise `board.I2C()`. On a Pico, set `UART_TX = board.GP0` and `UART_RX = board.GP1`. Check the board's I²C mapping too. Short OLEDs use compact text. The four styles above describe LD2450 operation on a 128×64 display.

## Flash it with Arduino

**PlatformIO** builds the sketch in place. From the repository root, run the commands below. Replace the example environment with a [preset](HARDWARE.md#board-presets) or [generate a custom configuration](HARDWARE.md#mix-and-match).

```sh
cd arduino
pio run -e esp32-s3-devkitc-1
pio device list
# After confirming board, USB port and wiring, substitute your port
pio run -e esp32-s3-devkitc-1 -t upload --upload-port COM5
```

**Arduino IDE** users can copy [the sketch](arduino/ESP32_Radar_Tracker.ino) and **all the .h files** directly under [arduino/](arduino/) into a folder named `ESP32_Radar_Tracker`. Leave out `src/` and `examples/`. Install the [display library](HARDWARE.md#displays) with its dependencies. Edit [TrackerConfig.h](arduino/TrackerConfig.h) before building. The defaults target ESP32-S3 Dev Module, LD2450 and SSD1306 128×64. Enable **USB CDC On Boot** for native S3 USB.

### Arduino on a ProS3

Use the `pros3` environment. In the IDE select the ProS3 board, enable USB CDC and confirm RX 44 and TX 43. The serial monitor must use native USB so those pins are available.

## See it in the browser

1. Close any other serial monitor. Only one program can use the port.
2. Open the [radar scope](https://eric-rolph.github.io/esp32-radar-tracker/) in Chrome or Edge.
3. Keep **115200 baud (Board USB)**. Choose **256000 baud** only if the radar is connected straight to a USB-UART adapter.
4. Select **Connect board (Web Serial)** and pick your board.

Range-only modes show a distance bar. GPIO and MR24HPC1 show presence without a bearing. The scope accepts **raw binary only from an LD2450**. All other sensors go through the firmware. Use **Record CSV**, **Stop** and **Save CSV** to export rows with timestamps. Starting a new recording clears the previous one. The browser stops automatically at about 30,000 rows.

## If something goes wrong

| What you see | What to try |
| --- | --- |
| No targets at all | Check the module supply, common ground and radar TX to board RX. Use the voltage and speed for the specific sensor |
| Still no targets, CircuitPython | Run [`test_radar_minimal.py`](circuitpython/diagnostics/test_radar_minimal.py) as `code.py`. It shows whether any data arrives. It needs the `neopixel` library |
| Blank OLED | Check 3.3 V, `SDA` and `SCL`. [`i2c_scan.py`](circuitpython/diagnostics/i2c_scan.py) lists the addresses it finds |
| `Could not find font file` | Copy `font5x8.bin` to the top level of `CIRCUITPY` |
| Browser won't connect | Close other serial monitors and use Chrome or Edge |
| Targets vanish | LD2450 times out after 0.5 s. Check [timeouts and counters](HARDWARE.md#alerts-and-telemetry) for other modules |

[`utils/`](utils/README.md) has a serial monitor and a script that uploads the CircuitPython files over the serial port. The script can't write to the board while its `CIRCUITPY` drive is mounted on your computer, so copy the files by hand if you can see the drive.

[`circuitpython/TROUBLESHOOTING.md`](circuitpython/TROUBLESHOOTING.md) has more wiring checks. It was written for an earlier firmware, so its screen text and LED colors differ.

## LD2450 sensor specs

| Parameter | Value |
| --- | --- |
| Frequency | 24 GHz FMCW mmWave |
| Range | 0 to 6 m |
| Field of view | ±60° side to side |
| Targets at once | 3 |
| Serial link | UART, **256000 baud**, 8N1 |
| Frame | 30 bytes, `AA FF 03 00` … `55 CC` |
| Refresh rate | About 10 Hz |

For each target you get X and Y position, speed in cm/s, distance and angle. The optional CircuitPython LED is red in the alert zone, amber for other detections under 2.8 m and green for more distant targets.

## Files

| Path | What it is |
| --- | --- |
| [`circuitpython/`](circuitpython/) | `code.py` is the tracker. `ld2450.py` and `presence.py` are reusable parsers. `diagnostics/` has test tools, and `legacy/` has earlier display experiments |
| [`arduino/`](arduino/) | Sketch, configuration, portable radar decoders, telemetry, display drivers and LD2450 compatibility adapter |
| `docs/` | The browser scope (`index.html`) and the wiring diagram |
| `tests/` | Parser tests for both languages |
| `utils/` | Configuration generator, serial monitor and upload script |

## Run the tests

GitHub Actions runs the host tests and builds the PlatformIO matrix. Host tests need Python with pytest, a C++ compiler and Node.js.

```sh
g++ -std=c++17 -I tests/mocks -I arduino tests/test_ld2450.cpp -o test_ld2450 && ./test_ld2450
g++ -std=c++11 -I arduino tests/test_radar.cpp -o test_radar && ./test_radar
RADAR_TEST_EXE=./test_radar python -m pytest -q
node tests/test_telemetry.js
```

The Python suite uses `RADAR_TEST_EXE` to compare both decoders on 1,000 reproducible noisy streams. On PowerShell, set `$env:RADAR_TEST_EXE = ".\test_radar.exe"` before running `python -m pytest -q`. Without the variable, only this comparison is skipped.

For a browser test with simulated Web Serial and CSV export, install Python Playwright and Chromium, then run `python tests/scope_smoke.py`.

## License

MIT License. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).
