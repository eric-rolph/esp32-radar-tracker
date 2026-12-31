"""Generated PlatformIO projects should inherit board settings and only one driver."""
import configparser

import pytest

from utils.configure import compose, load_profiles


def test_pico_custom():
    text = compose(load_profiles(), "pico", "LD2410S", "TFT_ST7789",
                   tft=(10, 9, 8), alert=7, zone=200, hysteresis=15)
    config = configparser.ConfigParser()
    config.read_string(text)
    env = config["env:custom"]
    assert env["board"] == "pico"
    assert "ST7789" in env["lib_deps"]
    assert "SSD1306" not in text
    assert "-DZONE_CM=200" in text and "-DALERT_PIN=7" in text
    assert "-DTFT_RST=8" in text and text.count("-DSCREEN=") == 1


def test_keep_board_and_replace_peripherals():
    config = load_profiles()
    text = compose(config, "nucleo-f411re", "LD2450", "NO_SCREEN")
    assert "-DENABLE_HWSERIAL1" in text and "-DPIN_SERIAL1_RX=PA10" in text
    assert "lib_deps" not in text and "TFT" not in text and "compat" not in text
    text = compose(config, "nucleo-f411re", "LD2450", "TFT_ILI9341", tft=(10, 9, 7))
    assert "-Icompat/stm32" in text and "-Dcompat" not in text
    text = compose(config, "pros3", "LD2410", "OLED_64", baud=115200)
    assert "RADAR_RX_PIN=44" in text and "RADAR_BAUD=115200" in text
    assert "SSD1306" in text


@pytest.mark.parametrize("board,sensor,screen,kw", [
    ("feather-nrf52840", "LD2450", "OLED_64", {}),
    ("pico", "LD2450", "OLED_32", {"alert": 4}),
    ("esp32-c3", "LD2450", "TFT_ST7735", {"tft": (3, 6, 7)}),
    ("uno", "LD2450", "NO_SCREEN", {}),
    ("pico", "DIGITAL_OUT", "NO_SCREEN", {}),
    ("esp32dev", "LD2450", "TFT_ILI9341", {}),
    ("esp32dev", "LD2450", "TFT_ILI9341", {"tft": (4, 26, 8)}),
    ("pros3", "LD2450", "OLED_64", {"alert": 44}),
    ("mega2560", "LD2410S", "NO_SCREEN", {"zone": 0}),
    ("pico", "SIMULATED", "OLED_32", {"baud": 115200}),
])
def test_invalid_settings(board, sensor, screen, kw):
    with pytest.raises(ValueError):
        compose(load_profiles(), board, sensor, screen, **kw)
