#pragma once

#include <stdint.h>
#include "board_config.h"
#include "dsp_effects.h"

namespace PedalState {

// 100% On-Board Standalone UI Modes (zero USB dependency!)
enum class UiMode : uint8_t {
    Play        = 0, // Active pedal + 4 rotary dial columns (or Tuner/Looper live view)
    BrowseCat   = 1, // MAIN knob Level 1: 12 Effect Categories w/ installed counts
    BrowsePedal = 2, // MAIN knob Level 2: Installed Pedals in selected Category
    Settings    = 3  // MAIN knob Long-Press: Standalone System Settings
};

// Standalone Settings Items adjustable directly with MAIN knob + P1..P4
enum class SettingItem : uint8_t {
    InputPad       = 0, // ES8388 headroom conversion range (0..4: Hot Active -> Vintage Single-Coil)
    TrailsEnable   = 1, // Global trails allow for Delay/Reverb (ON / OFF)
    LcdBrightness  = 2, // 20 kHz PWM Backlight (20%..100%)
    LedBrightness  = 3, // Global RGB brightness cap (20%..100%)
    ActivatedColor = 4, // Auto (Pedal/Category) or 7 curated stage colors
    ResetPedal     = 5, // Reset active pedal knobs to factory defaults
    Count          = 6
};

struct RuntimeSnapshot {
    int                    activeSlotIdx;   // Index into PedalLibrary (0..getInstalledCount()-1)
    bool                   bypassed;
    bool                   trailsActive;
    bool                   globalTrailsEnabled;
    UiMode                 uiMode;
    DspEffects::CategoryId browseCategory;
    int                    browseCatIndex;
    int                    browsePedalIndex;
    int                    settingsIndex;

    // Active virtual bank (0..2) for each of the 4 parameter knobs (P1..P4)
    uint8_t                knobBank[DspEffects::NUM_PARAM_KNOBS];
    // Last-touched knob highlight (0..3, or -1 if none) + timestamp
    int8_t                 highlightedKnob;
    uint32_t               highlightUntilMs;

    // Standalone brightness & Activated LED color mode (0 = Auto, 1..7 = stage colors)
    uint8_t                lcdBrightness;
    uint8_t                ledBrightness;
    uint8_t                ledColorPreset;

    // Toast notification banner
    char                   toastText[36];
    uint32_t               toastUntilMs;

    // Monotonic revision counters for dirty-rect LCD & RMT RGB updates
    uint32_t               uiRevision;
    uint32_t               rgbRevision;
};

// Centralized thread-safe state API
void initState();
void getSnapshot(RuntimeSnapshot& out);

// On-board actions invoked by Encoders & Footswitch (all 100% standalone!)
void loadSlot(int slotIdx, bool saveToNvs = true);
void setBypass(bool bypass, bool saveToNvs = true);
void toggleBypass();
void setParameterValue(int paramIndex, float normVal, bool markKnobHighlight = true);
void adjustParameterKnob(int knobIndex, int steps, float accelStep);
void cycleParameterKnobBank(int knobIndex);

// MAIN encoder (ENC0) standalone library selection & settings actions
void onMainEncoderTurn(int delta);
void onMainEncoderShortPress();
void onMainEncoderLongPress();

// Footswitch (GPIO19) standalone gestures
void onFootswitchShortPress();
void onFootswitchDoubleTap();
void onFootswitchLongPress();

// Settings helpers (restored from NVS on boot)
void setGlobalTrails(bool en, bool save = true);
void setLcdBrightness(uint8_t b, bool save = true);
void setLedBrightness(uint8_t b, bool save = true);
void setLedColorPreset(uint8_t preset, bool save = true);

// Notify state when USB-C installs or removes a model from PedalLibrary
void onLibraryChanged(int preferredSlotIdx = -1);

// Periodic housekeeping (menu auto-dismiss, toast expiry)
void tickHousekeeping();

// Show transient status toast on LCD bottom strip
void showToast(const char* msg, uint32_t durationMs = 1800);

// Compute current collar RGB color for a given param knob (0..3)
BoardConfig::RgbColor getKnobCollarColor(const RuntimeSnapshot& snap, int knobIndex);

// Compute current Activated LED color (strictly BLACK when bypassed!)
BoardConfig::RgbColor getActivatedLedColor(const RuntimeSnapshot& snap);

// Get active PedalModel* for current library slot
DspEffects::PedalModel* getActiveEngine();

} // namespace PedalState
