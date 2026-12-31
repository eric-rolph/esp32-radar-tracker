"""Compose an independent PlatformIO project configuration from a board preset."""
import argparse
import configparser
from pathlib import Path

ARDUINO = Path(__file__).resolve().parents[1] / "arduino"
SENSORS = ("LD2450", "LD2410", "LD2410S", "LD1125H", "MR24HPC1", "DIGITAL_OUT", "SIMULATED")
DRIVERS = {
    "NO_SCREEN": None, "OLED_64": "ssd", "OLED_32": "ssd",
    "OLED_SH1106": "sh", "OLED_SH1107": "sh",
    "TFT_ST7735": "st", "TFT_ST7789": "st", "TFT_ILI9341": "ili",
}


def load_profiles():
    config = configparser.ConfigParser(interpolation=None)
    config.read(ARDUINO / "platformio.ini")
    return config


def compose(config, board, sensor, screen, *, tft=None, presence=None,
            alert=None, zone=120, hysteresis=20, rotation=None, baud=None):
    base = config["env:" + board]
    flags = {}
    for flag in base.get("build_flags", "").split():
        if not flag.startswith("-D"):
            continue
        key, _, value = flag[2:].partition("=")
        if key not in ("SCREEN", "RADAR_KIND", "PRESENCE_PIN", "TFT_CS", "TFT_DC", "TFT_RST"):
            flags[key] = value
    flags.update(RADAR_KIND=sensor, SCREEN=screen)
    uart = sensor not in ("DIGITAL_OUT", "SIMULATED")
    if board == "uno" and (uart or screen != "NO_SCREEN"):
        raise ValueError("The Uno preset reserves its only UART for USB and supports headless GPIO/demo.")
    if board == "feather-nrf52840" and uart:
        speed = baud or (256000 if sensor in ("LD2410", "LD2450") else 115200)
        if speed not in (1200, 2400, 4800, 9600, 14400, 19200, 28800, 31250, 38400, 56000,
                         57600, 76800, 115200, 230400, 250000, 460800, 921600, 1000000):
            raise ValueError("The nRF52 UART rounds this baud rate. Set the module and --baud to a supported speed.")
    if not 1 <= zone <= 65535 or not 0 <= hysteresis <= 65535 - zone:
        raise ValueError("Zone must be positive and exit distance must fit in 65535 cm.")
    flags.update(ZONE_CM=zone, HYSTERESIS_CM=hysteresis)
    if baud is not None:
        if not uart or not 1200 <= baud <= 1000000:
            raise ValueError("Use --baud only with UART inputs, from 1200 to 1000000.")
        flags["RADAR_BAUD"] = baud
    if rotation is not None:
        if screen == "NO_SCREEN" or rotation not in range(4):
            raise ValueError("Choose a display and a rotation from 0 to 3.")
        flags["SCREEN_ROTATION"] = rotation

    pins = {}
    if uart:
        # Reserve the selected UART even if only RX is wired.
        rx_tx = {"esp32-s3-devkitc-1": (17, 18), "mega2560": (19, 18),
                 "nucleo-f411re": (2, 8), "pico": (1, 0)}
        rx, tx = rx_tx.get(board, (0, 1))
        pins["RX"] = int(flags.get("RADAR_RX_PIN", rx))
        pins["TX"] = int(flags.get("RADAR_TX_PIN", tx))
    if screen.startswith("OLED_"):
        if board == "esp32-c3":
            flags.update(OLED_SDA=6, OLED_SCL=7)
        bus = {"esp32-s3-devkitc-1": (8, 9), "pros3": (8, 9), "esp32dev": (21, 22),
               "esp32-c3": (6, 7), "pico": (4, 5), "nucleo-f411re": (14, 15),
               "mega2560": (20, 21), "feather-m0": (20, 21), "feather-nrf52840": (22, 23),
               "teensy41": (18, 19)}
        pins["SDA"], pins["SCL"] = bus[board]
    if sensor == "DIGITAL_OUT":
        if presence is None:
            raise ValueError("Supply the module output pin with --presence.")
        pins["PRESENCE_PIN"] = flags["PRESENCE_PIN"] = presence
    elif presence is not None:
        raise ValueError("--presence requires DIGITAL_OUT.")
    if alert is not None:
        pins["ALERT_PIN"] = flags["ALERT_PIN"] = alert
    if screen.startswith("TFT_"):
        if board == "esp32-c3" and uart:
            raise ValueError("C3 default SPI conflicts with the radar UART. Use an OLED or remap UART manually.")
        if tft is None or len(tft) != 3:
            raise ValueError("Supply three SPI control pins with --tft CS DC RST.")
        for key, value in zip(("TFT_CS", "TFT_DC", "TFT_RST"), tft):
            pins[key] = flags[key] = value
    elif tft is not None:
        raise ValueError("--tft requires a TFT screen.")
    if any(pin < 0 for pin in pins.values()) or len(set(pins.values())) != len(pins):
        raise ValueError(f"Choose distinct, nonnegative pins. Check {pins}")

    parts = ["[platformio]", "default_envs = custom", "", "[env:custom]",
             "platform = " + base["platform"], "board = " + base["board"]]
    parts.extend(f"{k} = {v}" for k, v in config["env"].items())
    if DRIVERS[screen]:
        parts.append("lib_deps = " + config["drivers"][DRIVERS[screen]])
    parts.append("build_flags =")
    if board == "nucleo-f411re" and screen == "TFT_ILI9341":
        parts.append("    -Icompat/stm32")
    parts.extend(f"    -D{k}" + (f"={v}" if v != "" else "") for k, v in flags.items())
    return "\n".join(parts) + "\n"


def main():
    config = load_profiles()
    boards = [s[4:] for s in config if s.startswith("env:") and s not in ("env:demo", "env:mega-seeed")]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", choices=boards)
    parser.add_argument("sensor", choices=SENSORS)
    parser.add_argument("screen", choices=DRIVERS)
    parser.add_argument("--presence", type=int, help="GPIO input")
    parser.add_argument("--alert", type=int, help="active-high output")
    parser.add_argument("--tft", type=int, nargs=3, metavar=("CS", "DC", "RST"))
    parser.add_argument("--rotation", type=int)
    parser.add_argument("--zone", type=int, default=120, help="entry distance in cm")
    parser.add_argument("--hysteresis", type=int, default=20, help="extra cm before releasing alert")
    parser.add_argument("--baud", type=int, help="override the radar UART speed")
    parser.add_argument("--save", action="store_true", help="write arduino/custom.ini instead of printing")
    args = vars(parser.parse_args())
    save = args.pop("save")
    try:
        text = compose(config, **args)
    except ValueError as exc:
        parser.error(str(exc))
    if save:
        path = ARDUINO / "custom.ini"
        path.write_text(text, encoding="utf-8")
        print("Saved", path)
        print("Check bus and reserved pins before wiring. In arduino/ run pio run -c custom.ini")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
