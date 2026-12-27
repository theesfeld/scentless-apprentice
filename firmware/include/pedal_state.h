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
    Settings    = 3  // MAIN knob Long-Press: Comprehensive Standalone System Settings
};

// Configurable Footswitch Trigger for Built-In Muted Chromatic Tuner (Option 3!)
enum class TunerTriggerMode : uint8_t {
    Hold      = 0, // Hold footswitch (holdMs) -> Enter Muted Tuner; Single Tap -> Exit (Default!)
    DoubleTap = 1, // Quick Double-Tap -> Enter Muted Tuner; Single Tap -> Exit
    Off       = 2  // Disabled (footswitch never jumps to quick tuner)
};

// Comprehensive 14-Item Scrollable On-Device System Settings Menu
enum class SettingItem : uint8_t {
    InputPad       = 0,  // ES8388 headroom conversion range (0..4)
    TrailsEnable   = 1,  // Global Delay/Reverb analogSoftBypass trails (ON/OFF)
    TunerTrigger   = 2,  // Quick Tuner trigger (HOLD / 2xTAP / OFF)
    HoldMs         = 3,  // Long-hold trigger time (500 / 650 / 850 ms)
    DoubleTapMs    = 4,  // Double-tap window (300 / 400 / 500 ms)
    TunerMute      = 5,  // Quick Tuner audio output (MUTE / THRU)
    TunerRefHz     = 6,  // Tuner A4 concert pitch reference (432..448 Hz)
    TapTempoEnable = 7,  // Footswitch double-tap Tap Tempo on Delay/Mod (ON/OFF)
    RememberLast   = 8,  // Store & restore each pedal's last knob settings (ON/OFF)
    LcdBrightness  = 9,  // 2 kHz PWM LCD Backlight (20%..100%)
    LedBrightness  = 10, // Global RGB brightness cap (20%..100%, collar <=174 enforced)
    PedalLedColor  = 11, // Active pedal custom Activated LED color (cycles stage colors)
    GlobalLedOvr   = 12, // Global Activated LED override (AUTO=Per-Pedal, or fixed stage color)
    SaveAsDefault  = 13, // Save active pedal's current knobs as its new default
    ResetPedal     = 14, // Reset active pedal's knobs back to defaults
    Count          = 15
};

struct RuntimeSnapshot {
    int                    activeSlotIdx;   // Index into PedalLibrary (0..getInstalledCount()-1)
    bool                   bypassed;
    bool                   trailsActive;
    bool                   quickTunerActive; // Built-in muted Quick Chromatic Tuner active!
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

    // Comprehensive Persistent Global Settings (configurable on-device AND via USB-C GUI!)
    bool                   globalTrailsEnabled;
    TunerTriggerMode       tunerTrigger;
    uint16_t               holdTimeMs;        // 500 / 650 / 850 ms
    uint16_t               doubleTapWindowMs; // 300 / 400 / 500 ms
    bool                   tunerMuteOutput;   // true = MUTE (cancels sound output while tuning!)
    uint16_t               tunerRefHz;        // 432..448 Hz (default 440)
    bool                   tapTempoEnabled;   // true = double-tap sets tempo on Delay/Mod
    bool                   rememberLastParams;// true = per-pedal last-settings memory ON!
    uint8_t                lcdBrightness;
    uint8_t                ledBrightness;
    uint8_t                ledColorPreset;    // 0 = Auto (Pedal/Category), 1..7 = global override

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

// Built-in Always-Available Quick Chromatic Tuner (independent of installed tuner recipes!)
void enterQuickTuner();
void exitQuickTuner();
bool isQuickTunerActive();

// MAIN encoder (ENC0) standalone library selection & settings actions
void onMainEncoderTurn(int delta);
void onMainEncoderShortPress();
void onMainEncoderLongPress();

// Footswitch (GPIO19) standalone gestures
void onFootswitchShortPress();
void onFootswitchDoubleTap();
void onFootswitchLongPress();

// Dynamic trigger timing getters (read by hw_encoders.cpp)
uint32_t getHoldTimeMs();
uint32_t getDoubleTapWindowMs();

// Global Settings setters (called from on-device Settings menu, NVS load, or USB-C GUI)
void setGlobalTrails(bool en, bool save = true);
void setTunerTrigger(TunerTriggerMode mode, bool save = true);
void setHoldTimeMs(uint16_t ms, bool save = true);
void setDoubleTapWindowMs(uint16_t ms, bool save = true);
void setTunerMuteOutput(bool mute, bool save = true);
void setTunerRefHz(uint16_t hz, bool save = true);
void setTapTempoEnabled(bool en, bool save = true);
void setRememberLastParams(bool en, bool save = true);
void setLcdBrightness(uint8_t b, bool save = true);
void setLedBrightness(uint8_t b, bool save = true);
void setLedColorPreset(uint8_t preset, bool save = true);

// Notify state when USB-C installs, edits, or removes a model from PedalLibrary
void onLibraryChanged(int preferredSlotIdx = -1);

// Periodic housekeeping (menu auto-dismiss, toast expiry)
void tickHousekeeping();

// Show transient status toast on LCD bottom strip
void showToast(const char* msg, uint32_t durationMs = 1800);

// Compute current collar RGB color for a given param knob (0..3)
BoardConfig::RgbColor getKnobCollarColor(const RuntimeSnapshot& snap, int knobIndex);

// Compute current Activated LED color (strictly BLACK when bypassed!)
BoardConfig::RgbColor getActivatedLedColor(const RuntimeSnapshot& snap);

// Get active PedalModel* (returns built-in ChromaticTuner when quickTunerActive!)
DspEffects::PedalModel* getActiveEngine();

} // namespace PedalState
