# Hardware guide

Choose a board for its available pins, UART speed and memory. Choose a sensor for the measurements you need. The screen and USB scope show only the measurements that input can provide.

## Board presets

Run `pio run -e NAME` inside [arduino/](arduino/) to compile. Each row describes a build configuration. Physical wiring and operation still need bench checks. The Arduino IDE requires the same board, driver libraries and settings as [platformio.ini](arduino/platformio.ini).

| Environment | Board | Board RX / TX or input | Sensor | Display |
| --- | --- | --- | --- | --- |
| `esp32-s3-devkitc-1` | ESP32-S3 DevKitC-1 N8 | 17 / 18 | LD2450 | SSD1306 128×64, SDA 8, SCL 9 |
| `pros3` | Unexpected Maker ProS3 | 44 / 43 | LD2450 | SSD1306 128×64, SDA 8, SCL 9 |
| `esp32dev` | Classic ESP32 Dev Module | 26 / 27 | LD2450 | SH1106G, SDA 21, SCL 22 |
| `esp32-c3` | ESP32-C3-DevKitM-1 | 4 / 5 | LD2410 | USB only |
| `pico` | Raspberry Pi Pico, Arduino Mbed | GP1 / GP0 | LD2450 | SSD1306 128×32, SDA GP4, SCL GP5 |
| `feather-m0` | Adafruit Feather M0 | RX / TX | LD1125H | ST7735, CS 10, DC 9, RST 6 |
| `nucleo-f411re` | ST Nucleo F411RE | PA10 / PA9 (D2 / D8) | LD2450 | ILI9341, CS D10, DC D9, RST D7 |
| `teensy41` | Teensy 4.1 | 0 / 1 | LD2450 | ST7789, CS 10, DC 9, RST 8 |
| `mega2560` | Arduino Mega 2560 | 19 / 18 | LD2410S | USB only |
| `mega-seeed` | Arduino Mega 2560 | 19 / 18 | MR24HPC1 | USB only |
| `uno` | Arduino Uno R3 | D2 digital input | Digital OUT | USB only |
| `feather-nrf52840` | Feather nRF52840 Express | RX / TX | LD2410S | SH1107, board SDA / SCL |
| `demo` | ESP32-S3 DevKitC-1 | None | Two simulated targets | USB only |

### Before connecting power

- Connect grounds. Verify supply, UART levels and I²C pull-ups for the exact module and breakout. The LD2450 wiring diagram in the README applies to that module only. The [LD2410S protocol and pin table](https://catalog.tinytronics.nl/product_files/006002_HLK-LD2410S%20serial%20communication%20protocol-V1.00.pdf) specify 3.3 V nominal supply and logic.
- Connect **module TX to board RX**. Leave board TX unwired on receive-only Hi-Link builds. MR24HPC1 needs **both directions** for polling. Use appropriate level translation between voltage domains, especially from a 5 V Mega TX to a 3.3 V RX. Never feed a 5 V signal into a 3.3 V-only input.
- Digital OUT mode needs a driven logic signal, a common ground and a defined idle level. A floating input can produce false alarms. Use `PRESENCE_LEVEL=LOW` or CircuitPython `PRESENCE_ACTIVE_HIGH = False` for active-low modules.
- USB telemetry uses `Serial`. Keep the radar on a separate hardware UART. Use the native USB connector on S3 boards. The Nucleo uses USART1 for radar, leaving USART2 for ST-Link. The Uno R3 has no spare hardware UART in this setup.
- Check reserved pins on the selected board. For example, avoid boot straps and the serial console shown in the [C3 pin table](https://docs.espressif.com/projects/arduino-esp32/en/latest/boards/ESP32-C3-DevKitM-1.html). Check flash and PSRAM assignments before selecting SPI pins. ProS3 GPIO17/18 operate its RGB LED.

### ESP32-C3 compiler troubleshooting

If PlatformIO reports `idf_tools.py installation failed` followed by a missing `riscv32-esp-elf-g++`, the RISC-V toolchain is incomplete. Repair that package first. On Windows with Arduino ESP32 3.3.3 already installed, this session-only fallback worked with the local pioarduino 54.3.21 platform and GCC 14.2. Run from `arduino/` in PowerShell.

```powershell
$compiler = "$env:LOCALAPPDATA/Arduino15/packages/esp32/tools/esp-rv32/2507/bin"
if (Test-Path "$compiler/riscv32-esp-elf-g++.exe") {
    $env:Path = "$compiler;$env:Path"
    pio run -e esp32-c3
}
```

## Sensor modes

Use these names for `RADAR_KIND` in Arduino and the quoted name for `SENSOR` in CircuitPython. Both firmwares use 8N1 for UART inputs. Check the module's configured baud rate. Changing a firmware setting does not reprogram the module.

| Mode | Default baud | Reports decoded | What appears |
| --- | ---: | --- | --- |
| `LD2450` | 256000 | 30-byte target reports | Up to three XY positions, signed speed, nearest distance |
| [`LD2410`](https://www.sudo.is/docs/esphome/components/ld2410/HLK-LD2410_Serial_Communication_Protocol_v1.02.pdf) | 256000 | Normal and engineering reports with 13, 33 or 35 payload bytes | Moving, still, both or clear. Detection distance, falling back to nearest active channel |
| [`LD2410S`](https://catalog.tinytronics.nl/product_files/006002_HLK-LD2410S%20serial%20communication%20protocol-V1.00.pdf) | 115200 | Five-byte minimal and 80-byte standard reports | Presence and distance |
| [`LD1125H`](https://zorruno.com/wp-content/uploads/2024/05/HLK-LD1125H-24GApplication-Manual.pdf) | 115200 | Normal `mov, dis=1.23` and `occ,dis=1.23` lines | Moving or still with distance. Silence expires to unknown |
| [`MR24HPC1`](https://files.seeedstudio.com/wiki/mmWave-radar/MR24HPC1_User_Manual-V1.5.pdf) | 9600 | Checksummed presence and motion reports plus motion query every second | Present, moving, still or clear |
| `DIGITAL_OUT` (CircuitPython `GPIO`) | — | High or low on one pin | Presence only. A motion-only module means motion, not continuous occupancy |
| `SIMULATED` (Arduino only) | — | Internal test pattern | Two synthetic targets labelled DEMO |

Only LD2450 provides bearing. Presence channels do not count people. The last valid reading expires after 500 ms for LD2450 and LD2410, or 3 s for the slower UART modes. Set `RADAR_TIMEOUT_MS` or `STALE_TIMEOUT_S` above the actual report interval on low-power modules. The LD1125H can be silent in an empty room. In that case the firmware cannot distinguish an empty room from a lost link.

**UART caveat.** The Adafruit nRF52 Arduino core used here rounds a request for 256000 to 460800. The generator rejects that combination. Use a compatible speed on both ends. A 16 MHz AVR also cannot produce exactly 256000. Prefer the supplied slower AVR profiles and check that the actual UART clock and buffering suit your sensor.

## Displays

All Arduino screens use Adafruit GFX. PlatformIO pulls the selected driver and dependencies. In the Arduino IDE install the library below and accept its dependencies. When a configured OLED fails its initial probe the sketch keeps streaming USB data.

| `SCREEN` | Driver and geometry | Interface |
| --- | --- | --- |
| `NO_SCREEN` | No graphics library required | USB only |
| `OLED_64`, `OLED_32` | Adafruit SSD1306 at 128×64 or 128×32 | I²C, 0x3C or 0x3D |
| `OLED_SH1106` | Adafruit SH110X, SH1106G 128×64 | I²C, 0x3C or 0x3D |
| `OLED_SH1107` | Adafruit SH110X, SH1107 64×128 rotated to landscape | I²C, 0x3C or 0x3D |
| `TFT_ST7735` | Adafruit ST7735 and ST7789 Library, 128×160 black tab | Hardware SPI |
| `TFT_ST7789` | Same library, 240×240 by default | Hardware SPI |
| `TFT_ILI9341` | Adafruit ILI9341, 240×320 | Hardware SPI |

For Nucleo with ILI9341, use PlatformIO. The preset adds a [compatibility header](arduino/compat/stm32/wiring_private.h) for Adafruit ILI9341 1.7.1 on STM32duino 3.

Use the board's Wire pins for I²C. ESP32 users can set both `OLED_SDA` and `OLED_SCL`. SPI needs hardware SCK and MOSI, plus CS, DC and RST. Check the panel's backlight requirements. Set `SCREEN_ROTATION` from 0 through 3, and `TFT_WIDTH` and `TFT_HEIGHT` for ST7789 variants supported by the library. Use landscape for 128×32. The compact layout shows text. Larger panels plot targets out to 6 m. The scope range selector only changes the browser view.

## Mix and match

[utils/configure.py](utils/configure.py) runs on desktop Python 3 without extra packages. Omit `--save` to preview. Adding it replaces the local ignored file `arduino/custom.ini` and leaves all presets intact.

```sh
# Run at the repository root
python utils/configure.py --help
python utils/configure.py pico LD2410S TFT_ST7789 --tft 10 9 8 --alert 7 --zone 200 --save
cd arduino
pio run -c custom.ini
```

This example uses GP1 for radar RX, GP18 for SCK, GP19 for MOSI, GP10/9/8 for CS/DC/RST and GP7 for alert. Confirm the pinout before wiring. Other examples from the repository root follow.

```sh
python utils/configure.py esp32dev LD1125H OLED_SH1106
python utils/configure.py teensy41 DIGITAL_OUT NO_SCREEN --presence 2 --alert 3
python utils/configure.py feather-m0 SIMULATED OLED_64
```

The tool checks required arguments and common conflicts. It cannot validate every physical pin, expansion board, voltage or timer. For a new board, copy a similar environment, check its Arduino `Serial1`, Wire and SPI assignments and set `RADAR_PORT` if needed. ESP32 builds require explicit RX/TX pins outside the S3 defaults. Headless builds are a good first test.

## Alerts and telemetry

The default zone activates at 120 cm or closer. It releases beyond 140 cm, so small fluctuations near the threshold do not increment the counter repeatedly. Set `ZONE_CM` and `HYSTERESIS_CM` to tune it. Digital and MR24HPC1 modes use their presence state. Unknown or clear readings release the alert. The next activation counts as another entry. Counts reset at boot and are not unique visitors. Arduino's optional active-high `ALERT_PIN` is a logic output, disabled by default.

USB sends one JSON object per line at about 10 Hz. A typical range report looks like this.

```json
{"sensor":"LD2410","state":"moving","range_cm":94,"zone":true,"entries":3,"frames":127,"rejected":1}
```

- `range_cm` is null when unavailable. `unknown` means the firmware lacks a fresh report. `clear` means the sensor reported an empty scene.
- `frames` counts accepted reports or digital/demo samples. `rejected` counts malformed candidates, not every byte of noise. CircuitPython omits these counters in LD2450 and GPIO modes. A rising rejection count suggests a baud, level or framing problem.
- Tracking reports retain `"ld2450":[[x_mm,y_mm,speed_cm_s,distance_m],...]`. Target order follows each report. Trails are visual aids and do not guarantee persistent identities.
- The browser accepts legacy LD2450 JSON too. If the USB stream stops for 800 ms the browser clears the reading independently of firmware timeouts.

### Bench checklist

1. Start with USB only and check for meaningful state transitions or increasing frame counts. Check the firmware baud against the module and verify common ground.
2. Move a target through the zone twice. Check the counter, hysteresis and optional output. Test a still subject only with a module designed to detect still presence.
3. With power off, disconnect the sensor data lead. After restarting, confirm the UART mode reports unknown until valid data arrives. Check timeout behavior with a controlled pause in the stream.
4. Add the display and repeat. Check for clipped text, panel offsets, missed reports and resets. Try CSV export and inspect the recorded units.
