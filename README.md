# ESP32 Radar Tracker (HLK-LD2450)

[![CI](https://github.com/eric-rolph/esp32-radar-tracker/actions/workflows/ci.yml/badge.svg)](https://github.com/eric-rolph/esp32-radar-tracker/actions/workflows/ci.yml)
[![Live Web Serial Scope](https://img.shields.io/badge/Web%20Serial%20Scope-Live%20Demo-22e884?logo=googlechrome&logoColor=white)](https://eric-rolph.github.io/esp32-radar-tracker/)
[![Platform](https://img.shields.io/badge/ESP32--S3-Arduino%20%2B%20CircuitPython-38bdf8)](arduino/ESP32_Radar_Tracker.ino)
[![License: MIT](https://img.shields.io/badge/license-MIT-34d399)](LICENSE)

Track up to three moving targets with a small 24 GHz radar sensor and an ESP32-S3, and watch them on a tiny OLED screen or in your browser.

**[Try the live radar scope](https://eric-rolph.github.io/esp32-radar-tracker/).** It opens with a simulated demo, so you don't need any hardware. In Chrome or Edge it can also plot live data from your board.

[![The browser radar scope showing three simulated targets on a 6-metre fan, with distance, angle and speed for each](docs/radar_scope_preview.png)](https://eric-rolph.github.io/esp32-radar-tracker/)

*The browser scope in demo mode.*

There are two firmwares to choose from. Both show targets on the OLED and send them over USB to the browser scope.

- **CircuitPython 9.x:** the quickest to set up. Four display styles and an optional LED that changes color as targets get closer.
- **Arduino C++:** one circular radar display.

## Parts

- **ESP32-S3 board.** Both firmwares name the Unexpected Maker ProS3
- **HLK-LD2450** radar sensor
- **SSD1306 OLED,** 128×64, I2C
- A USB-C data cable and hookup wire

You can leave out the OLED and use only the browser scope. In CircuitPython, set `DISPLAY_MODE = "diagnostic"` if you do.

## Wiring

> [!WARNING]
> **The two firmwares use different radar pins.** Follow the column for the one you flash. On a ProS3, GPIO17 and GPIO18 control the on-board LED, so see [Arduino on a ProS3](#arduino-on-a-pros3) before you use the Arduino sketch there.

| Part and pin | CircuitPython | Arduino |
| --- | --- | --- |
| **Radar** `VCC` | 5V | 5V |
| **Radar** `GND` | GND | GND |
| **Radar** `TX` | GPIO44 | GPIO17 |
| **Radar** `RX` | GPIO43 | GPIO18 |
| **OLED** `VCC` | **3.3V** | **3.3V** |
| **OLED** `GND` | GND | GND |
| **OLED** `SDA` | GPIO8 | GPIO8 |
| **OLED** `SCL` | GPIO9 | GPIO9 |

The radar needs a regulated 5 V supply. Its serial link runs at **256000 baud**. The OLED can use address `0x3C` or `0x3D`, because the firmware tries both.

This diagram shows the **CircuitPython** pins:

![Wiring diagram for CircuitPython: radar TX to GPIO44, radar RX to GPIO43, OLED SDA to GPIO8, OLED SCL to GPIO9, radar on 5V and OLED on 3.3V](docs/wiring_diagram.svg)

## Flash it with CircuitPython

1. Install CircuitPython 9.x on the board.
2. Copy the `adafruit_ssd1306`, `adafruit_framebuf` and `adafruit_bus_device` libraries to `CIRCUITPY/lib/`. Add `neopixel` if you want the LED.
3. Copy [`font5x8.bin`](https://github.com/adafruit/Adafruit_CircuitPython_framebuf/blob/main/examples/font5x8.bin) to the top level of the `CIRCUITPY` drive. The OLED text needs it.
4. Copy [`circuitpython/code.py`](circuitpython/code.py) and [`circuitpython/ld2450.py`](circuitpython/ld2450.py) to the top level too.
5. Pick a display style with `DISPLAY_MODE` at the top of `code.py`.

| Style | What it shows |
| --- | --- |
| `"alien"` (default) | Sci-fi motion tracker with dotted range arcs |
| `"sweep"` | A rotating radar sweep |
| `"minimal"` | A plain list of targets with distance and speed |
| `"diagnostic"` | Nothing on the OLED. Data still goes over USB |

`code.py` uses the ProS3's pin names. On another ESP32-S3 board, check `UART_TX`, `UART_RX` and `board.STEMMA_I2C()`.

## Flash it with Arduino

**Arduino IDE**

1. Install the **Adafruit SSD1306** and **Adafruit GFX Library** libraries.
2. Make a folder called `ESP32_Radar_Tracker`. Copy `ESP32_Radar_Tracker.ino`, `HLK_LD2450.h` and `RadarDisplay.h` into it from [`arduino/`](arduino/). The IDE needs the folder and sketch names to match.
3. Open the sketch and select **ESP32-S3 Dev Module**.
4. Turn on **Tools > USB CDC On Boot**, so the board's own USB port carries the data.
5. Upload.

**PlatformIO:** the settings are in [`arduino/platformio.ini`](arduino/platformio.ini). PlatformIO looks for code in a `src` folder, so copy the same three files to `arduino/src/`, then run `pio run -t upload` in `arduino/`.

### Arduino on a ProS3

Change two lines near the top of the sketch, then wire the radar as in the CircuitPython column:

```cpp
#define RADAR_RX_PIN 44
#define RADAR_TX_PIN 43
```

Keep **USB CDC On Boot** on, because GPIO43 and GPIO44 are otherwise used for the serial console.

## See it in the browser

1. Close any other serial monitor. Only one program can use the port.
2. Open the [radar scope](https://eric-rolph.github.io/esp32-radar-tracker/) in Chrome or Edge.
3. Keep **115200 baud (ESP32 USB)**. Choose **256000 baud** only if the radar is connected straight to a USB-UART adapter.
4. Select **Connect ESP32 (Web Serial)** and pick your board.

## If something goes wrong

| What you see | What to try |
| --- | --- |
| No targets at all | Check that the radar has 5 V and ground. Then check that radar `TX` goes to the board's **RX** pin and `RX` to its **TX** pin |
| Still no targets, CircuitPython | Run [`test_radar_minimal.py`](circuitpython/diagnostics/test_radar_minimal.py) as `code.py`. It shows whether any data arrives. It needs the `neopixel` library |
| Blank OLED | Check 3.3 V, `SDA` and `SCL`. [`i2c_scan.py`](circuitpython/diagnostics/i2c_scan.py) lists the addresses it finds |
| `Could not find font file` | Copy `font5x8.bin` to the top level of `CIRCUITPY` |
| Browser won't connect | Close other serial monitors and use Chrome or Edge |
| Targets vanish | Normal when the radar goes quiet. They clear after half a second without data |

[`utils/`](utils/README.md) has a serial monitor and a script that uploads the CircuitPython files over the serial port. The script can't write to the board while its `CIRCUITPY` drive is mounted on your computer, so copy the files by hand if you can see the drive.

[`circuitpython/TROUBLESHOOTING.md`](circuitpython/TROUBLESHOOTING.md) has more wiring checks. It was written for an earlier firmware, so its screen text and LED colors differ.

## Radar sensor specs

| Parameter | Value |
| --- | --- |
| Frequency | 24 GHz FMCW mmWave |
| Range | 0 to 6 m |
| Field of view | ±60° side to side |
| Targets at once | 3 |
| Serial link | UART, **256000 baud**, 8N1 |
| Frame | 30 bytes, `AA FF 03 00` … `55 CC` |
| Refresh rate | About 10 Hz |

For each target you get X and Y position, speed in cm/s, distance and angle. The CircuitPython LED turns red under 1.2 m, amber under 2.8 m and green beyond that.

## Files

| Path | What it is |
| --- | --- |
| [`circuitpython/`](circuitpython/) | `code.py` is the tracker and `ld2450.py` is a radar parser you can reuse. `diagnostics/` has test tools, and `legacy/` has earlier display experiments |
| [`arduino/`](arduino/) | The sketch, `HLK_LD2450.h` (radar parser) and `RadarDisplay.h` (OLED drawing) |
| `docs/` | The browser scope (`index.html`) and the wiring diagram |
| `tests/` | Parser tests for both languages |
| `utils/` | Serial monitor and upload script |

## Run the tests

These check the radar parsers on a PC, without the hardware. GitHub Actions runs them too.

```bash
# Python parser
pytest tests/test_ld2450.py -v

# C++ parser
g++ -std=c++17 -I tests/mocks -I arduino tests/test_ld2450.cpp -o test_ld2450 && ./test_ld2450
```

## License

MIT License. See [LICENSE](LICENSE) and [NOTICE.md](NOTICE.md).
