#pragma once

#include <stdint.h>
#include "board_config.h"
#include "dsp_effects.h"

namespace PedalState {

enum class UiMode : uint8_t {
    Play         = 0, // Main stage screen (active pedal + 3 rotary dial arcs)
    BrowseCat    = 1, // Level 1 Hierarchical Overlay: Effect Categories
    BrowsePedal  = 2  // Level 2 Hierarchical Overlay: Pedal Models in Category
};

struct RuntimeSnapshot {
    int                   activePedalId;
    bool                  bypassed;
    bool                  trailsActive;
    UiMode                uiMode;
    DspEffects::CategoryId browseCategory;
    int                   browseCatIndex;
    int                   browsePedalIndex;

    // Active virtual bank (0..2) for each of the 3 parameter knobs (P1, P2, P3)
    uint8_t               knobBank[DspEffects::NUM_PARAM_KNOBS];
    // Last-touched knob highlight (0..2, or -1 if none) + timestamp
    int8_t                highlightedKnob;
    uint32_t              highlightUntilMs;

    // Activated LED color (either active category color or custom CLI override)
    bool                  customLedOverride;
    BoardConfig::RgbColor customLedColor;

    // Toast notification banner (e.g., "PRESET SAVED", "TAP: 120 BPM")
    char                  toastText[32];
    uint32_t              toastUntilMs;

    // Monotonic revision counters for dirty-rect LCD & RMT RGB updates
    uint32_t              uiRevision;
    uint32_t              rgbRevision;
};

// Centralized thread-safe state API (implemented in main.cpp)
void initState();
void getSnapshot(RuntimeSnapshot& out);

// Actions invoked by Encoders, Footswitch, or USB-C Serial CLI (all Core 0 safe)
void loadPedal(int pedalId, bool saveToNvs = true);
void setBypass(bool bypass, bool saveToNvs = true);
void toggleBypass();
void setParameterValue(int paramIndex, float normVal, bool markKnobHighlight = true);
void adjustParameterKnob(int knobIndex, int steps, float accelStep);
void cycleParameterKnobBank(int knobIndex);

// Main encoder 2-level hierarchical browser actions
void onMainEncoderTurn(int delta);
void onMainEncoderShortPress();
void onMainEncoderLongPress();

// Footswitch actions
void onFootswitchShortPress();
void onFootswitchLongPress();

// Custom Activated LED override (CLI: LED <r> <g> <b> | LED AUTO)
void setCustomLedColor(uint8_t r, uint8_t g, uint8_t b);
void clearCustomLedColor();

// Periodic housekeeping (menu auto-dismiss timeout, toast expiry, utility In-Pad sync)
void tickHousekeeping();

// Show transient status toast on LCD bottom strip
void showToast(const char* msg, uint32_t durationMs = 1800);

// Compute current collar RGB color for a given param knob (0..2)
BoardConfig::RgbColor getKnobCollarColor(const RuntimeSnapshot& snap, int knobIndex);

// Compute current Activated LED color (returns BLACK when bypassed!)
BoardConfig::RgbColor getActivatedLedColor(const RuntimeSnapshot& snap);

} // namespace PedalState
