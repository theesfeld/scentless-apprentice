#pragma once

#include <stddef.h>
#include <stdint.h>

// ============================================================================
// Scentless Apprentice — Master Hardware Pin & Configuration Contract
// 100% locked to docs/BLACKSTOMP_PIN_CONTRACT.md, docs/RGB_OPTICS_SPEC.md,
// and docs/ANALOG_POWER_ARCHITECTURE.md
// Target Module: AI-Thinker ESP32-A1S (v2.3, Everest ES8388 24-bit Codec)
// ============================================================================

namespace BoardConfig {

// --- Firmware Metadata ---
constexpr const char* FW_NAME    = "Scentless Apprentice";
constexpr const char* FW_VERSION = "2.0.0";

// --- Shared I2C Bus (ES8388 @ 0x10 + TCA9555PWR @ 0x20) ---
constexpr int      PIN_I2C_SDA       = 18;
constexpr int      PIN_I2C_SCL       = 23;
constexpr uint32_t I2C_CLOCK_HZ      = 100000; // 100 kHz, mutex-protected

// --- ESP32-A1S Batch Auto-Detect Fallback (3378 / B238 silicon batch) ---
constexpr int      PIN_I2C_ALT_SDA   = 33;
constexpr int      PIN_I2C_ALT_SCL   = 32;
constexpr int      PIN_I2S_BCK_ALT   = 27;

// --- Standard ESP32-A1S (2974 batch) Internal ES8388 I2S Pins ---
constexpr int      PIN_I2S_MCLK      = 0;   // CLK_OUT1 (33.8688 MHz)
constexpr int      PIN_I2S_BCK       = 5;   // HARD-RESERVED (NC externally)
constexpr int      PIN_I2S_WS        = 25;  // Internal LRCK
constexpr int      PIN_I2S_DO        = 26;  // Internal DSDIN (ESP32 -> DAC)
constexpr int      PIN_I2S_DI        = 35;  // Internal ASDOUT (ADC -> ESP32)

// --- I2C 7-Bit Device Addresses ---
constexpr uint8_t  I2C_ADDR_ES8388   = 0x10;
constexpr uint8_t  I2C_ADDR_EXPANDER = 0x20;

// --- I2C Encoder Expander Interrupt (Active-LOW, ext. 10k pull-up) ---
constexpr int      PIN_EXP_INT       = 34;  // Input-only, hardware FALLING ISR

// --- 5-Knob Encoder Layout ---
// ENC0 (MAIN):    Clicky 24-detent PEC11R-4220F-S0024 (left of 2.4" LCD, menu nav)
// ENC1..4 (P1-4): 4x Smooth PEC11R-4020F-S0024 (top row, live sound-shaping knobs)
constexpr int      NUM_ENCODERS      = 5;
constexpr int      NUM_PARAM_KNOBS   = 4;

// --- Locked TCA9555PWR (0x20) 16-Bit Input Map (bits 0..15) ---
// Port 0 (bits 0..7):  P0.0..P0.7 — ENC0 (Main), ENC1 (P1), ENC2 A/B (P2)
// Port 1 (bits 8..15): P1.0..P1.6 — ENC2 SW (P2), ENC3 (P3), ENC4 (P4); P1.7 spare (GND)
constexpr uint8_t  EXP_BIT_ENC0_A    = 0;   // P0.0 — Main Clicky Encoder A
constexpr uint8_t  EXP_BIT_ENC0_B    = 1;   // P0.1 — Main Clicky Encoder B
constexpr uint8_t  EXP_BIT_ENC0_SW   = 2;   // P0.2 — Main Encoder Push SW
constexpr uint8_t  EXP_BIT_ENC1_A    = 3;   // P0.3 — Param 1 Smooth Encoder A
constexpr uint8_t  EXP_BIT_ENC1_B    = 4;   // P0.4 — Param 1 Smooth Encoder B
constexpr uint8_t  EXP_BIT_ENC1_SW   = 5;   // P0.5 — Param 1 Push SW
constexpr uint8_t  EXP_BIT_ENC2_A    = 6;   // P0.6 — Param 2 Smooth Encoder A
constexpr uint8_t  EXP_BIT_ENC2_B    = 7;   // P0.7 — Param 2 Smooth Encoder B
constexpr uint8_t  EXP_BIT_ENC2_SW   = 8;   // P1.0 — Param 2 Push SW
constexpr uint8_t  EXP_BIT_ENC3_A    = 9;   // P1.1 — Param 3 Smooth Encoder A
constexpr uint8_t  EXP_BIT_ENC3_B    = 10;  // P1.2 — Param 3 Smooth Encoder B
constexpr uint8_t  EXP_BIT_ENC3_SW   = 11;  // P1.3 — Param 3 Push SW
constexpr uint8_t  EXP_BIT_ENC4_A    = 12;  // P1.4 — Param 4 Smooth Encoder A
constexpr uint8_t  EXP_BIT_ENC4_B    = 13;  // P1.5 — Param 4 Smooth Encoder B
constexpr uint8_t  EXP_BIT_ENC4_SW   = 14;  // P1.6 — Param 4 Push SW
constexpr uint8_t  EXP_BIT_SPARE     = 15;  // P1.7 — Unused spare (tied to GND)

// TCA9555PWR direction masks (1 = input): all 16 pins configured as high-Z inputs
// so P1.7 (tied directly to GND on PCB) has zero risk of output contention or floating /INT.
constexpr uint8_t  EXP_CONFIG_PORT0  = 0xFF;
constexpr uint8_t  EXP_CONFIG_PORT1  = 0xFF;
constexpr uint16_t EXP_ACTIVE_MASK   = 0x7FFF; // Bits 0..14 active, bit 15 spare

// --- 2.4" BuyDisplay ER-TFT024-3 ILI9341 (Native HSPI, 4-Wire SPI II, 320x240) ---
constexpr int      PIN_LCD_SCK       = 14;  // HSPI_CLK
constexpr int      PIN_LCD_MOSI      = 13;  // HSPI_MOSI
constexpr int      PIN_LCD_CS        = 15;  // HSPI_CS0 (ext. 10k pull-up)
constexpr int      PIN_LCD_DC        = 21;  // Data/Command
constexpr int      PIN_LCD_RST       = 22;  // Active-LOW Reset
constexpr int      PIN_LCD_BL        = 4;   // Backlight MOSFET Gate (LEDC PWM)
constexpr int      LCD_BL_LEDC_CH    = 0;
constexpr uint32_t LCD_BL_PWM_FREQ   = 20000; // 20 kHz (above audible band!)
constexpr uint8_t  LCD_BL_PWM_BITS   = 8;
constexpr uint8_t  LCD_BL_DEFAULT    = 220;
constexpr int      LCD_WIDTH         = 320;
constexpr int      LCD_HEIGHT        = 240;

// BuyDisplay ER-TFT024-3 landscape rotation (FPC tail exiting right / +Z):
//   1 -> ILI9341 MADCTL = 0x28 (MV | BGR) — standard landscape
//   3 -> ILI9341 MADCTL = 0xE8 (MX | MY | MV | BGR) — 180-deg flipped landscape
// Override via build flag -DLCD_ROTATION_LANDSCAPE=3 for an instant 180-deg flip.
#ifndef LCD_ROTATION_LANDSCAPE
#define LCD_ROTATION_LANDSCAPE 1
#endif

// --- Unified Addressable RGB Bus (GPIO2 -> SN74AHCT1G125 -> 21 GRB LEDs, 800 kbps) ---
constexpr int      PIN_RGB_DATA      = 2;   // Boot strap LOW w/ 10k pulldown
constexpr int      NUM_RGB_LEDS      = 21;  // 1x Activated + 5x 4-LED Knob Halo Rings
constexpr int      RGB_LED_COUNT     = NUM_RGB_LEDS;
constexpr int      RGB_IDX_ACTIVATED  = 0;  // LED[0]:      Activated LED (WS2812B-B-V6, Main PCB)
constexpr int      RGB_IDX_MAIN_START = 1;  // LED[1..4]:   ENC0 (MAIN) Halo Ring (4x SK6812-EC20)
constexpr int      RGB_IDX_P1_START   = 5;  // LED[5..8]:   ENC1 (PARAM 1) Halo Ring (4x SK6812-EC20)
constexpr int      RGB_IDX_P2_START   = 9;  // LED[9..12]:  ENC2 (PARAM 2) Halo Ring (4x SK6812-EC20)
constexpr int      RGB_IDX_P3_START   = 13; // LED[13..16]: ENC3 (PARAM 3) Halo Ring (4x SK6812-EC20)
constexpr int      RGB_IDX_P4_START   = 17; // LED[17..20]: ENC4 (PARAM 4) Halo Ring (4x SK6812-EC20)
constexpr int      RGB_LEDS_PER_COLLAR = 4;

// Brightness caps per docs/RGB_OPTICS_SPEC.md §7.3 (keeps resin <34 C, <250 mA)
constexpr uint8_t  RGB_ACTIVATED_MAX_BRIGHTNESS = 255; // 100% stage visibility
constexpr uint8_t  RGB_COLLAR_MAX_BRIGHTNESS    = 174; // ~68% max cap

// --- Momentary Footswitch (Active-LOW, ext. 10k pull-up + 100nF) ---
constexpr int      PIN_FOOTSWITCH    = 19;  // Matches Blackstomp D1_PIN_ES8388

// --- Spare Input-Only ADC1 Pins (for optional future battery / aux) ---
constexpr int      PIN_SPARE_VBAT    = 36;  // SENSOR_VP (ADC1_CH0)
constexpr int      PIN_SPARE_AUX     = 39;  // SENSOR_VN (ADC1_CH3)

// --- Audio & PSRAM Scratch Pool Parameters ---
constexpr int      AUDIO_SAMPLE_RATE = 44100;
constexpr int      AUDIO_FRAME_LEN   = 32;  // Samples per channel per DMA block
constexpr int      CROSSFADE_SAMPLES = 662; // ~15 ms click-free cosine swap
constexpr size_t   DSP_PSRAM_POOL_BYTES = 2 * 1024 * 1024; // 2 MB static pool

// --- FreeRTOS Task Pinning & Priorities ---
// Core 1: Real-time audio DSP ONLY (loop() stays empty!)
constexpr int      CORE_AUDIO        = 1;
constexpr int      PRIO_AUDIO_I2S    = 10;

// Core 0: Control, I2C, RGB, Display, CLI, NVS
constexpr int      CORE_UI           = 0;
constexpr int      PRIO_CONTROL_I2C  = 5;
constexpr int      PRIO_RGB_LED      = 4;
constexpr int      PRIO_DISPLAY_UI   = 3;
constexpr int      PRIO_SERIAL_CLI   = 2;
constexpr int      PRIO_NVS_STORAGE  = 1;

// --- UI & Encoder Timing Constants ---
constexpr uint32_t LONG_PRESS_MS        = 600;  // Main knob -> Category view
constexpr uint32_t FOOTSW_LONG_PRESS_MS = 700;  // Footswitch long hold -> Tap/Save
constexpr uint32_t MENU_TIMEOUT_MS      = 6000; // Auto-return to play screen
constexpr uint32_t NVS_SAVE_DEBOUNCE_MS = 2000; // 2s wear-leveled NVS write

// --- Virtual Knob Bank Colors (24-bit RGB888) ---
// Bank 0 = Cyan, Bank 1 = Amber, Bank 2 = Magenta, Toggle = Emerald/Gold
struct RgbColor {
    uint8_t r;
    uint8_t g;
    uint8_t b;
};

constexpr RgbColor COLOR_BLACK       = {  0,   0,   0};
constexpr RgbColor COLOR_WHITE       = {255, 255, 255};
constexpr RgbColor COLOR_BANK_0      = {  0, 229, 255}; // Cyan   (Bank 0)
constexpr RgbColor COLOR_BANK_1      = {255, 176,   0}; // Amber  (Bank 1)
constexpr RgbColor COLOR_BANK_2      = {255,   0, 200}; // Magenta (Bank 2)
constexpr RgbColor COLOR_TOGGLE_ON   = { 40, 255, 110}; // Bright Emerald
constexpr RgbColor COLOR_TOGGLE_OFF  = { 70,  90, 110}; // Cool Slate
constexpr RgbColor COLOR_UNUSED_SLOT = { 10,  12,  16}; // Subtle dim glow

// Convert RGB888 to RGB565 for ILI9341
constexpr uint16_t rgb888To565(uint8_t r, uint8_t g, uint8_t b) {
    return static_cast<uint16_t>(((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3));
}
constexpr uint16_t rgbTo565(RgbColor c) {
    return rgb888To565(c.r, c.g, c.b);
}

} // namespace BoardConfig
