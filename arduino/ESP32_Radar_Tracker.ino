// See TrackerConfig.h for standalone Arduino IDE settings.
#include <Arduino.h>
#include "TrackerConfig.h"
#include "RadarCore.h"
#include "Telemetry.h"
#include "RadarDisplay.h"

#if RADAR_KIND == LD2450
radar_tracker::Decoder sensor(radar_tracker::Source::Tracking);
#elif RADAR_KIND == LD2410
radar_tracker::Decoder sensor(radar_tracker::Source::Presence);
#elif RADAR_KIND == LD2410S
radar_tracker::Decoder sensor(radar_tracker::Source::LowPower);
#elif RADAR_KIND == LD1125H
radar_tracker::Decoder sensor(radar_tracker::Source::Text);
#elif RADAR_KIND == MR24HPC1
radar_tracker::Decoder sensor(radar_tracker::Source::Seeed);
#elif RADAR_KIND == DIGITAL_OUT
radar_tracker::Decoder sensor(radar_tracker::Source::Digital);
#else
radar_tracker::Decoder sensor(radar_tracker::Source::Demo);
#endif

#if RADAR_KIND <= MR24HPC1
#ifndef RADAR_PORT
#define RADAR_PORT Serial1
#endif
auto &radarPort = RADAR_PORT;
#endif

radar_tracker::Proximity zone;
uint32_t lastSerial = 0, lastDisplay = 0;
bool screenReady = false;

void setup() {
  Serial.begin(115200);
#if ALERT_PIN >= 0
  pinMode(ALERT_PIN, OUTPUT);
  digitalWrite(ALERT_PIN, LOW);
#endif
  screenReady = beginScreen();
#if RADAR_KIND == DIGITAL_OUT
  pinMode(PRESENCE_PIN, INPUT);
#elif RADAR_KIND <= MR24HPC1
#ifdef ARDUINO_ARCH_ESP32
  radarPort.setRxBufferSize(1024);
  radarPort.begin(RADAR_BAUD, SERIAL_8N1, RADAR_RX_PIN, RADAR_TX_PIN);
#else
  radarPort.begin(RADAR_BAUD);
#endif
#endif
}

void readSensor(uint32_t now) {
  sensor.expire(now, RADAR_TIMEOUT_MS);
#if RADAR_KIND <= MR24HPC1
#if RADAR_KIND == MR24HPC1
  static uint32_t lastQuery = 0;
  if (uint32_t(now - lastQuery) >= 1000) {
    lastQuery = now;
    radarPort.write(radar_tracker::motionQuery, sizeof radar_tracker::motionQuery);
  }
#endif
  // Bound work even on a noisy or continuously busy UART.
  for (int i = 0; i < 256 && radarPort.available(); ++i) {
    int b = radarPort.read();
    if (b < 0) break;
    sensor.feed(uint8_t(b), now);
  }
#else
  static uint32_t sampled = 0;
  if (uint32_t(now - sampled) < 50) return;
  sampled = now;
  radar_tracker::Reading next = {};
#if RADAR_KIND == DIGITAL_OUT
  if (digitalRead(PRESENCE_PIN) == PRESENCE_LEVEL) next.state = radar_tracker::State::Present;
#else
  float phase = (now % 10000UL) * 0.00062831853f;
  next.add(0, 900 * sinf(phase), 1800 + 1000 * cosf(phase), -63 * sinf(phase), 0);
  next.add(1, -1500, 3600 + 500 * sinf(phase), 31 * cosf(phase), 0);
#endif
  sensor.publish(next, now);
#endif
}

void loop() {
  uint32_t now = millis();
  readSensor(now);
  zone.update(sensor, ZONE_CM, HYSTERESIS_CM);
#if ALERT_PIN >= 0
  digitalWrite(ALERT_PIN, zone.active ? HIGH : LOW);
#endif
  if (uint32_t(now - lastSerial) >= 100) {
    lastSerial = now;
    if (Serial) radar_tracker::telemetry(Serial, sensor, zone);
  }
  if (screenReady && uint32_t(now - lastDisplay) >= 125) {
    lastDisplay = now;
    drawScreen(sensor, zone);
  }
  delay(1);
}
