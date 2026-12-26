#pragma once

// ============================================================================
// Scentless Apprentice V3 — On-Board Loadable Pedal Library (RAM + LittleFS)
// Holds up to 160 exact-named iconic guitar & bass pedal recipes in memory,
// persisted in LittleFS (/pedals/*.json). Completely standalone for on-board
// selection via the MAIN knob; USB-C is used strictly to install/remove models.
// ============================================================================

#include <stdint.h>
#include <stddef.h>
#include "board_config.h"
#include "dsp_effects.h"

namespace PedalLibrary {

struct PedalRecipe {
    char                  slug[32];     // Unique filesystem-safe ID, e.g. "ibanez-ts808"
    char                  name[36];     // Exact iconic pedal name, e.g. "Ibanez TS808 Tube Screamer"
    char                  brand[20];    // e.g. "Ibanez", "Boss", "Klon", "ProCo", "EHX"
    uint16_t              year;         // Iconic release year (e.g. 1979)
    DspEffects::CategoryId category;    // 0..11
    DspEffects::EngineId   engineId;    // 0..55 underlying white-box DSP engine
    bool                  trails;       // Supports ES8388 analogSoftBypass trails
    BoardConfig::RgbColor ledColor;     // Activated LED color (0,0,0 -> use category default)
    float                 defaults[DspEffects::MAX_PARAMS_PER_PEDAL];
    char                  paramLabels[DspEffects::MAX_PARAMS_PER_PEDAL][10]; // Optional label overrides
    char                  circuitTag[28]; // Short topology note for browser, e.g. "Sym Si + 720Hz Mid"
};

struct LibrarySlot {
    PedalRecipe recipe;
    float       currentParams[DspEffects::MAX_PARAMS_PER_PEDAL];
    bool        occupied;
};

// Initialize LittleFS (or host directory in SIM_HOST) and load all installed pedals into RAM.
// If LittleFS is empty or unformatted, automatically seeds the built-in factory library!
bool init(const char* simStorageDir = nullptr);

// Query installed library in RAM (100% standalone, used by MAIN knob & LCD)
int                getInstalledCount();
const LibrarySlot* getSlot(int idx);
int                findSlotBySlug(const char* slug);
int                getSlotsInCategory(DspEffects::CategoryId cat, int* outSlotIndices, int maxOut);
int                getCategoryInstalledCount(DspEffects::CategoryId cat);

// Bind a library slot to its underlying C++ DSP Engine (applies currentParams + label overrides)
// Returns the ready PedalModel* for blackstompSwapModule().
DspEffects::PedalModel* bindSlotToEngine(int slotIdx);

// Update live parameter value in RAM for the active slot (persisted via NVS/LittleFS)
void updateSlotParam(int slotIdx, int paramIdx, float normVal);
void resetSlotToDefaults(int slotIdx);

// USB-C Library Upload / Remove operations (immediately updates RAM + LittleFS!)
// Returns slot index >= 0 on success, or -1 on error (with errOut populated).
int  installFromJson(const char* jsonLine, bool persistToFs, char* errOut = nullptr, size_t errLen = 0);
bool uninstallBySlug(const char* slug, char* errOut = nullptr, size_t errLen = 0);
bool exportSlotJson(int slotIdx, char* outBuf, size_t outLen);
bool factoryReset();

// Filesystem usage telemetry (for INFO / Settings screen)
size_t getFsTotalBytes();
size_t getFsUsedBytes();

// Built-in compact JSON parser helper (zero external JSON library dependency!)
bool parseRecipeJson(const char* json, PedalRecipe& out, char* errOut = nullptr, size_t errLen = 0);

} // namespace PedalLibrary
