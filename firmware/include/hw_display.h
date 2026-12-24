#pragma once

#include <stdint.h>

namespace HwDisplay {

// Initialize 2.4" HSPI ILI9341 (320x240 landscape) + GPIO4 LEDC PWM backlight,
// draw boot splash, fade backlight up cleanly, and start Core 0 ui_display_task.
bool begin();

// Adjust backlight brightness (0..255) on GPIO4 LEDC PWM
void setBacklight(uint8_t level);
uint8_t getBacklight();

// Wake display task immediately for snappy UI updates
void requestRedraw();

} // namespace HwDisplay
