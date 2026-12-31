#pragma once

// Select one input and one screen here or via -D flags in platformio.ini.
#define LD2450      1
#define LD2410      2
#define LD2410S     3
#define LD1125H     4
#define MR24HPC1    5
#define DIGITAL_OUT 6
#define SIMULATED   7

#define NO_SCREEN   1
#define OLED_64     2
#define OLED_32     3
#define OLED_SH1106 4
#define OLED_SH1107 5
#define TFT_ST7735  6
#define TFT_ST7789  7
#define TFT_ILI9341 8

#ifndef RADAR_KIND
#define RADAR_KIND LD2450
#endif
#ifndef SCREEN
#define SCREEN OLED_64
#endif
#if RADAR_KIND < LD2450 || RADAR_KIND > SIMULATED || SCREEN < NO_SCREEN || SCREEN > TFT_ILI9341
#error "Unknown RADAR_KIND or SCREEN. Use the names in TrackerConfig.h."
#endif

#ifndef RADAR_BAUD
#if RADAR_KIND == LD2450 || RADAR_KIND == LD2410
#define RADAR_BAUD 256000UL
#elif RADAR_KIND == MR24HPC1
#define RADAR_BAUD 9600UL
#else
#define RADAR_BAUD 115200UL
#endif
#endif
#ifndef RADAR_TIMEOUT_MS
#if RADAR_KIND == LD1125H || RADAR_KIND == LD2410S || RADAR_KIND == MR24HPC1
#define RADAR_TIMEOUT_MS 3000UL
#else
#define RADAR_TIMEOUT_MS 500UL
#endif
#endif
#ifndef ZONE_CM
#define ZONE_CM 120
#endif
#ifndef HYSTERESIS_CM
#define HYSTERESIS_CM 20
#endif
#ifndef ALERT_PIN
#define ALERT_PIN -1
#endif
#ifndef PRESENCE_LEVEL
#define PRESENCE_LEVEL HIGH
#endif
#if RADAR_KIND == DIGITAL_OUT && !defined(PRESENCE_PIN)
#error "Define PRESENCE_PIN for the module's digital output."
#endif
#ifndef SCREEN_ROTATION
#if SCREEN == OLED_SH1107
#define SCREEN_ROTATION 1
#else
#define SCREEN_ROTATION 0
#endif
#endif
#if SCREEN >= TFT_ST7735 && (!defined(TFT_CS) || !defined(TFT_DC) || !defined(TFT_RST))
#error "Define TFT_CS, TFT_DC and TFT_RST for the SPI screen."
#endif
#ifndef TFT_WIDTH
#define TFT_WIDTH 240
#endif
#ifndef TFT_HEIGHT
#define TFT_HEIGHT 240
#endif

#if defined(ARDUINO_ARCH_ESP32) && RADAR_KIND <= MR24HPC1
#if defined(ARDUINO_PROS3)
#ifndef RADAR_RX_PIN
#define RADAR_RX_PIN 44
#endif
#ifndef RADAR_TX_PIN
#define RADAR_TX_PIN 43
#endif
#elif defined(CONFIG_IDF_TARGET_ESP32S3)
#ifndef RADAR_RX_PIN
#define RADAR_RX_PIN 17
#endif
#ifndef RADAR_TX_PIN
#define RADAR_TX_PIN 18
#endif
#endif
#if !defined(RADAR_RX_PIN) || !defined(RADAR_TX_PIN)
#error "Set RADAR_RX_PIN and RADAR_TX_PIN for your ESP32 variant."
#endif
static_assert(RADAR_RX_PIN != RADAR_TX_PIN, "Radar RX/TX must be distinct");
#endif
#if defined(OLED_SDA) != defined(OLED_SCL)
#error "Supply both OLED_SDA and OLED_SCL or use the board Wire defaults."
#endif
