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

// Synchronous render of the current UI state (used by UI task and SIM_HOST PNG capture)
void renderFrameNow(uint32_t nowMs = 0);
void drawBootSplashNow();

// Access the virtual 320x240 RGB565 framebuffer (non-null in SIM_HOST, nullptr on ESP32)
const uint16_t* getFramebuffer();

// Save virtual framebuffer as binary PPM (P6) in SIM_HOST (returns false on ESP32)
bool saveFramebufferPpm(const char* path);

} // namespace HwDisplay
