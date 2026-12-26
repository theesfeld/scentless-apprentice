#pragma once

#include <stdint.h>

namespace HwEncoders {

enum class ExpanderChip : uint8_t {
    None     = 0,
    TCA9555  = 1, // Locked BOM chip (0x20, 16-bit full bidirectional I/O, active-low /INT)
    MCP23017 = 2  // Legacy fallback only (note: post-2022 MCP23017 GPA7 is output-only)
};

// Initialize TCA9555PWR @ 0x20 on shared I2C bus (GPIO18/23) for 5 encoders (ENC0..ENC4),
// attach FALLING ISR on GPIO34 (EXP_INT), configure GPIO19 footswitch,
// and launch Core 0 i2c_control_task (Priority 5).
bool begin();

ExpanderChip getDetectedChip();
uint16_t     getLastPortState();
bool         isFootswitchPressed();

// Reset quadrature/debounce state (used at boot and in SIM_HOST test fixtures)
void resetState(uint16_t initialPort = 0xFFFF);

// Shared Gray-code quadrature + velocity accel + debounce + double-tap/long-press processor
// Used identically by ESP32 I2C control task AND SIM_HOST hardware-in-the-loop tests!
void feedPortState(uint16_t port, bool footswLow, uint32_t nowMs);

} // namespace HwEncoders
