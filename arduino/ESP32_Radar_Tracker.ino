/*
 * ESP32-S3 HLK-LD2450 Radar Tracker with OLED Display
 * 
 * A radar motion tracker inspired by the Alien Motion Tracker
 * Features circular radar display with up to 3 target tracking
 * 
 * Hardware:
 * - ESP32-S3 ProS3 (UnexpectedMaker)
 * - HLK-LD2450 24GHz Radar Sensor
 * - Adafruit 128x64 Monochrome OLED (SSD1306)
 * 
 * Connections:
 * Radar: TX->GPIO17, RX->GPIO18, VCC->5V, GND->GND
 * OLED:  SDA->GPIO8, SCL->GPIO9, VCC->3.3V, GND->GND
 */

#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "HLK_LD2450.h"
#include "RadarDisplay.h"

// OLED Display settings
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_RESET -1
#define OLED_ADDR_PRIMARY 0x3C
#define OLED_ADDR_SECONDARY 0x3D

// UART pins for HLK-LD2450
#define RADAR_RX_PIN 17
#define RADAR_TX_PIN 18

// I2C pins for OLED
#define I2C_SDA 8
#define I2C_SCL 9

// Create objects
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
HLK_LD2450 radar(Serial1);
RadarDisplay radarDisplay(&display);

bool oledAvailable = false;
unsigned long lastUpdate = 0;
unsigned long lastSerial = 0;
const unsigned long UPDATE_INTERVAL = 50;  // Update display every 50ms (20 FPS)
const unsigned long SERIAL_INTERVAL = 100; // Stream JSON telemetry at ~10 Hz

void setup() {
  // Initialize USB Serial for debugging and Web Serial telemetry
  Serial.begin(115200);
  delay(1000);
  Serial.println("ESP32-S3 Radar Tracker Starting...");
  
  // Initialize I2C and probe OLED addresses without halting if OLED is absent
  Wire.begin(I2C_SDA, I2C_SCL);
  const uint8_t oledAddresses[2] = {OLED_ADDR_PRIMARY, OLED_ADDR_SECONDARY};
  for (int i = 0; i < 2; i++) {
    uint8_t addr = oledAddresses[i];
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0 && display.begin(SSD1306_SWITCHCAPVCC, addr)) {
      oledAvailable = true;
      Serial.printf("OLED initialized at 0x%02X\n", addr);
      break;
    }
  }

  if (oledAvailable) {
    display.clearDisplay();
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    display.setCursor(10, 20);
    display.println(F("Radar Tracker"));
    display.setCursor(10, 35);
    display.println(F("Initializing..."));
    display.display();
    delay(1000);
    radarDisplay.begin();
  } else {
    Serial.println(F("Warning: OLED not found at 0x3C/0x3D; continuing in serial-only mode."));
  }
  
  // Size RX ring buffer before Serial1.begin() for bursty 256000-baud frames
  Serial1.setRxBufferSize(1024);
  Serial1.begin(256000, SERIAL_8N1, RADAR_RX_PIN, RADAR_TX_PIN);
  Serial.println("UART initialized at 256000 baud (RX buffer 1024 bytes)");
  
  Serial.println("Setup complete!");
  delay(500);
}

void loop() {
  unsigned long currentMillis = millis();
  
  // Read radar data
  radar.update();
  
  // Update display at regular intervals when OLED is present
  if (oledAvailable && (currentMillis - lastUpdate >= UPDATE_INTERVAL)) {
    lastUpdate = currentMillis;
    
    display.clearDisplay();
    radarDisplay.drawRadarScreen();
    
    int targetCount = 0;
    for (int i = 0; i < NUM_TARGETS; i++) {
      if (RadarDisplay::isTargetInRange(radar.targets[i])) {
        radarDisplay.plotTarget(radar.targets[i].distance_m, radar.targets[i].angle_deg, i);
        targetCount++;
      }
    }
    
    radarDisplay.drawTargetInfo(radar.targets, targetCount);
    display.display();
  }
  
  // Stream JSON telemetry compatible with docs/index.html Web Serial viewer
  if (currentMillis - lastSerial >= SERIAL_INTERVAL) {
    lastSerial = currentMillis;
    Serial.print(F("{\"ld2450\":["));
    bool first = true;
    for (int i = 0; i < NUM_TARGETS; i++) {
      if (RadarDisplay::isTargetInRange(radar.targets[i])) {
        if (!first) {
          Serial.print(',');
        }
        Serial.printf("[%d,%d,%d,%.2f]",
                      radar.targets[i].x_mm,
                      radar.targets[i].y_mm,
                      radar.targets[i].speed_cm_s,
                      radar.targets[i].distance_m);
        first = false;
      }
    }
    Serial.println(F("]}"));
  }
  
  // Small delay to prevent overwhelming the CPU
  delay(5);
}
