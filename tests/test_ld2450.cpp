#include <cassert>
#include <cmath>
#include <iostream>
#include "Arduino.h"
#include "HardwareSerial.h"
#include "HLK_LD2450.h"

unsigned long g_mock_millis = 1000;

static void push_sm16(HardwareSerial &s, int16_t v) {
  uint16_t raw = (v >= 0) ? (0x8000U | static_cast<uint16_t>(v)) : static_cast<uint16_t>(-v);
  s.push(static_cast<uint8_t>(raw & 0xFF));
  s.push(static_cast<uint8_t>((raw >> 8) & 0xFF));
}

static void push_multi_frame(HardwareSerial &s,
                             int16_t x1, int16_t y1, int16_t spd1,
                             int16_t x2, int16_t y2, int16_t spd2,
                             int16_t x3, int16_t y3, int16_t spd3) {
  const uint8_t hdr[4] = {0xAA, 0xFF, 0x03, 0x00};
  for (uint8_t b : hdr) s.push(b);
  push_sm16(s, x1); push_sm16(s, y1); push_sm16(s, spd1); s.push(0x68); s.push(0x01);
  push_sm16(s, x2); push_sm16(s, y2); push_sm16(s, spd2); s.push(0x68); s.push(0x01);
  push_sm16(s, x3); push_sm16(s, y3); push_sm16(s, spd3); s.push(0x68); s.push(0x01);
  s.push(0x55); s.push(0xCC);
}

static void push_frame(HardwareSerial &s, int16_t x1, int16_t y1, int16_t spd1) {
  push_multi_frame(s, x1, y1, spd1, 0, 0, 0, 0, 0, 0);
}

// Keep the global declaration from the original sketch source-compatible.
HardwareSerial ser;
HLK_LD2450 radar(ser);

int main() {

  // Leading garbage bytes + valid negative-X, positive-Y target (-1500mm, +2000mm -> 2.50m)
  ser.push(0xFF);
  ser.push(0x00);
  push_frame(ser, -1500, 2000, -40);
  radar.update();

  assert(radar.targets[0].valid);
  assert(radar.targets[0].x_mm == -1500);
  assert(radar.targets[0].y_mm == 2000);
  assert(radar.targets[0].speed_cm_s == -40);
  assert(std::fabs(radar.targets[0].distance_m - 2.5f) < 0.01f);
  assert(radar.targets[0].angle_deg < 0.0f);
  assert(!radar.targets[1].valid);

  // Advance clock past STALE_TIMEOUT_MS -> targets cleared automatically
  g_mock_millis += STALE_TIMEOUT_MS + 50;
  radar.update();
  assert(!radar.targets[0].valid);

  // False header followed by 6 garbage bytes, then a real frame starting inside the 30-byte window
  const uint8_t hdr[4] = {0xAA, 0xFF, 0x03, 0x00};
  for (uint8_t b : hdr) ser.push(b);
  for (uint8_t b : {0x11, 0x22, 0x33, 0x44, 0x55, 0x66}) ser.push(b);
  push_frame(ser, 600, 800, 25);
  radar.update();
  assert(radar.targets[0].valid);
  assert(radar.targets[0].x_mm == 600);
  assert(radar.targets[0].y_mm == 800);
  assert(radar.targets[0].speed_cm_s == 25);
  assert(std::fabs(radar.targets[0].distance_m - 1.0f) < 0.01f);

  // False header + 23 garbage bytes + partial header AA FF 03 at bytes 27..29 (failing tail),
  // immediately followed by 0x00 and the remaining 26 bytes of a real 3-target frame
  for (uint8_t b : hdr) ser.push(b);
  for (int i = 0; i < 23; ++i) ser.push(0x77);
  ser.push(0xAA); ser.push(0xFF); ser.push(0x03);
  ser.push(0x00); // 4th header byte!
  push_sm16(ser, 300); push_sm16(ser, 400); push_sm16(ser, 10); ser.push(0x68); ser.push(0x01);
  push_sm16(ser, -900); push_sm16(ser, 1200); push_sm16(ser, -15); ser.push(0x68); ser.push(0x01);
  push_sm16(ser, 0); push_sm16(ser, 3000); push_sm16(ser, 0); ser.push(0x68); ser.push(0x01);
  ser.push(0x55); ser.push(0xCC);
  radar.update();
  assert(radar.targets[0].valid);
  assert(radar.targets[0].x_mm == 300);
  assert(radar.targets[0].y_mm == 400);
  assert(radar.targets[1].valid);
  assert(radar.targets[1].x_mm == -900);
  assert(radar.targets[1].y_mm == 1200);
  assert(radar.targets[2].valid);
  assert(radar.targets[2].y_mm == 3000);

  // Empty frame clears previously valid targets immediately
  push_multi_frame(ser, 0, 0, 0, 0, 0, 0, 0, 0, 0);
  radar.update();
  assert(!radar.targets[0].valid);
  assert(!radar.targets[1].valid);
  assert(!radar.targets[2].valid);

  std::cout << "C++ HLK_LD2450 tests passed!\n";
  return 0;
}
