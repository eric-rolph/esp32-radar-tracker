#pragma once
// Adafruit ILI9341 1.7.1 includes the old Wiring header unconditionally
// on Nucleo. STM32duino 3 exposes the required declarations via Arduino.h.
// Only add this directory to the include path on STM32.
#include <Arduino.h>
