#pragma once

#include <Arduino.h>
#include <HardwareSerial.h>
#include "RadarCore.h"

// Compatibility adapter for sketches that use radar.update() and radar.targets.
#define NUM_TARGETS 3
#define STALE_TIMEOUT_MS 500UL

class HLK_LD2450 {
  HardwareSerial &port;
  radar_tracker::Decoder decoder{radar_tracker::Source::Tracking};

 public:
  Target (&targets)[NUM_TARGETS];

  explicit HLK_LD2450(HardwareSerial &serial)
      : port(serial), targets(decoder.reading.targets) {}

  void update() {
    decoder.expire(millis(), STALE_TIMEOUT_MS);
    while (port.available()) {
      int b = port.read();
      if (b < 0) break;
      decoder.feed(uint8_t(b), millis());
    }
  }
};
