#pragma once
#include "TrackerConfig.h"
#include "Telemetry.h"

#if SCREEN == NO_SCREEN
inline bool beginScreen() { return false; }
inline void drawScreen(const radar_tracker::Decoder &, const radar_tracker::Proximity &) {}
#else
#include <Adafruit_GFX.h>
#if SCREEN < TFT_ST7735
#include <Wire.h>
#if SCREEN == OLED_64 || SCREEN == OLED_32
#include <Adafruit_SSD1306.h>
Adafruit_SSD1306 panel(128, SCREEN == OLED_32 ? 32 : 64, &Wire, -1);
#else
#include <Adafruit_SH110X.h>
#if SCREEN == OLED_SH1106
Adafruit_SH1106G panel(128, 64, &Wire, -1);
#else
Adafruit_SH1107 panel(64, 128, &Wire, -1);
#endif
#endif
#else
#include <SPI.h>
#if SCREEN == TFT_ILI9341
#include <Adafruit_ILI9341.h>
Adafruit_ILI9341 panel(TFT_CS, TFT_DC, TFT_RST);
#elif SCREEN == TFT_ST7789
#include <Adafruit_ST7789.h>
Adafruit_ST7789 panel(TFT_CS, TFT_DC, TFT_RST);
#else
#include <Adafruit_ST7735.h>
Adafruit_ST7735 panel(TFT_CS, TFT_DC, TFT_RST);
#endif
#endif

inline bool beginScreen() {
#if SCREEN < TFT_ST7735
#if defined(ARDUINO_ARCH_ESP32) && defined(OLED_SDA)
  Wire.setPins(OLED_SDA, OLED_SCL);
#endif
  Wire.begin();
  uint8_t address = 0x3c;
  for (; address <= 0x3d; ++address) {
    Wire.beginTransmission(address);
    if (Wire.endTransmission() == 0) break;
  }
  if (address > 0x3d) return false;
#if SCREEN == OLED_64 || SCREEN == OLED_32
  if (!panel.begin(SSD1306_SWITCHCAPVCC, address, true, false)) return false;
#else
  if (!panel.begin(address, true)) return false;
#endif
#elif SCREEN == TFT_ST7735
  panel.initR(INITR_BLACKTAB);
#elif SCREEN == TFT_ST7789
  panel.init(TFT_WIDTH, TFT_HEIGHT);
#else
  panel.begin();
#endif
  panel.setRotation(SCREEN_ROTATION);
  panel.setTextWrap(false);
  panel.fillScreen(0);
  return true;
}

// On SPI displays erase only the previous markers and caption, not the entire screen.
inline void drawScreen(const radar_tracker::Decoder &sensor, const radar_tracker::Proximity &zone) {
  const auto &r = sensor.reading;
  const int w = panel.width(), h = panel.height();
  const int scale = w >= 200 ? 2 : 1;
  const int caption = 10 * scale;
  const int cx = w / 2, cy = h - caption - 5;
  const int radius = (cy < cx ? cy : cx) - 5;
  const bool xy = sensor.source == radar_tracker::Source::Tracking || sensor.source == radar_tracker::Source::Demo;
#if SCREEN < TFT_ST7735
  const uint16_t grid = 1, ink = 1, accent = 1;
  panel.clearDisplay();
#else
  const uint16_t grid = 0x032d, ink = 0xffff, accent = zone.active ? 0xfce0 : 0x37f1;
  static int oldX[3] = {}, oldY[3] = {};
  for (int i = 0; i < 3; ++i)
    if (oldX[i]) panel.fillCircle(oldX[i], oldY[i], 4, 0);
  panel.fillRect(0, h - caption, w, caption, 0);
#endif
  panel.setTextSize(scale);
  panel.setTextColor(ink);
  if (xy && h >= 56) {
    for (int ring = 1; ring <= 3; ++ring) {
      for (int angle = -60; angle <= 60; angle += 3) {
        float rad = angle * 0.017453293f;
        panel.drawPixel(cx + int(radius * ring / 3 * sinf(rad)),
                        cy - int(radius * ring / 3 * cosf(rad)), grid);
      }
    }
    panel.drawFastVLine(cx, cy - radius, radius, grid);
    panel.fillCircle(cx, cy, 1, ink);
    for (int i = 0; i < 3; ++i) {
      const Target &t = r.targets[i];
      if (!t.valid || t.y_mm < 0 || t.distance_m > 6) continue;
      int x = cx + int(float(t.x_mm) * radius / 6000);
      int y = cy - int(float(t.y_mm) * radius / 6000);
      panel.fillCircle(x, y, scale * 2, accent);
#if SCREEN >= TFT_ST7735
      oldX[i] = x;
      oldY[i] = y;
#endif
    }
  } else {
    panel.setCursor(0, 0);
    panel.print(radar_tracker::sourceName(sensor.source));
    panel.fillRect(0, h / 2 - 4 * scale, w, 8 * scale, 0);
    panel.setCursor(0, h / 2 - 4 * scale);
    panel.setTextColor(accent);
    panel.print(radar_tracker::stateName(sensor));
  }
  panel.setCursor(0, h - caption);
  panel.setTextColor(accent);
  if (xy) {
    panel.print(r.count);
    panel.print(F("x "));
  }
  if (r.cm) {
    panel.print(r.cm);
    panel.print(F("cm"));
  } else {
    panel.print(radar_tracker::stateName(sensor));
  }
  if (zone.active) panel.print(F(" !"));
#if SCREEN < TFT_ST7735
  panel.display();
#endif
}
#endif
