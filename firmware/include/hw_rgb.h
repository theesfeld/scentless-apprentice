#pragma once

#include <stdint.h>
#include "board_config.h"

namespace HwRgb {

// Initialize ESP32 RMT hardware on GPIO2 (800 kHz GRB, 17 LEDs)
// and start Core 0 rgb_led_task (Priority 4).
// LED[0]      = Super-Bright Activated LED (WS2812B-B-V6)
// LED[1..4]   = Main Knob Collar (4x SK6812-EC20)
// LED[5..8]   = Param 1 Collar  (4x SK6812-EC20)
// LED[9..12]  = Param 2 Collar  (4x SK6812-EC20)
// LED[13..16] = Param 3 Collar  (4x SK6812-EC20)
bool begin();

// Force immediate synchronous black frame on LED[0] (or full strip) if needed
void forceRefreshNow();

// Adjust global scale cap (e.g. USB bench mode <= 90/255 vs 9V stage mode 255/255)
void setGlobalBrightnessCap(uint8_t maxScale);
uint8_t getGlobalBrightnessCap();

} // namespace HwRgb
