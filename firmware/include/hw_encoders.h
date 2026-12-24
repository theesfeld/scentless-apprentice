#pragma once

#include <stdint.h>

namespace HwEncoders {

enum class ExpanderChip : uint8_t {
    None     = 0,
    TCA9555  = 1, // Primary locked chip (0x20, native active-low /INT)
    MCP23017 = 2  // Optional compatible fallback (0x20, GPA7/GPB7 unused)
};

// Initialize TCA9555/MCP23017 @ 0x20 on shared I2C bus (GPIO18/23),
// attach FALLING ISR on GPIO34 (EXP_INT), configure GPIO19 footswitch,
// and launch Core 0 i2c_control_task (Priority 5).
bool begin();

ExpanderChip getDetectedChip();
uint16_t     getLastPortState();
bool         isFootswitchPressed();

} // namespace HwEncoders
