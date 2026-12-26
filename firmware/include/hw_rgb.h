#pragma once

#include <stdint.h>
#include "board_config.h"

namespace HwRgb {

// Initialize ESP32 RMT hardware on GPIO2 (800 kHz GRB, 21 LEDs)
// and start Core 0 rgb_led_task (Priority 4).
// LED[0]      = Activated Status LED (WS2812B-B-V6 on Main PCB; forces 0,0,0 on bypass)
// LED[1..4]   = ENC0 (MAIN)    Halo Ring (4x SK6812-EC20) — tracks Category Color
// LED[5..8]   = ENC1 (PARAM 1) Halo Ring (4x SK6812-EC20)
// LED[9..12]  = ENC2 (PARAM 2) Halo Ring (4x SK6812-EC20)
// LED[13..16] = ENC3 (PARAM 3) Halo Ring (4x SK6812-EC20)
// LED[17..20] = ENC4 (PARAM 4) Halo Ring (4x SK6812-EC20)
bool begin();

// Force immediate synchronous refresh on Core 0 RMT task
void forceRefreshNow();

// Compute all 21 LEDs identically on ESP32 & SIM_HOST (and transmit RMT on ESP32)
void renderFrame(uint32_t nowMs);

// Copy the last rendered 21-LED pixel array for HIL verification
void getLastPixels(BoardConfig::RgbColor out[BoardConfig::RGB_LED_COUNT]);

// Adjust global scale cap (e.g. USB bench mode <= 90/255 vs 9V stage mode 255/255)
void setGlobalBrightnessCap(uint8_t maxScale);
uint8_t getGlobalBrightnessCap();

// Bench bring-up diagnostics
void startTestChase();
void startTestSingleLed(int ledIndex, BoardConfig::RgbColor color, uint32_t durationMs = 4000);
void stopTestMode();
bool isTestModeActive();

} // namespace HwRgb
