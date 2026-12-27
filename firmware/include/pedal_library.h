#pragma once

// ============================================================================
// Scentless Apprentice V3.1 — On-Board Loadable Pedal Library (RAM + LittleFS)
// Holds up to 160 exact-named iconic guitar & bass pedal recipes in memory,
// persisted in LittleFS (/pedals.jsonl + /last_params.jsonl).
// Supports per-pedal Last Settings memory, custom LED colors, and custom
// defaults both on-device and via the graphical USB-C Pedal Manager.
// ============================================================================

#include <stdint.h>
#include <stddef.h>
#include "board_config.h"
#include "dsp_effects.h"

namespace PedalLibrary {

struct PedalRecipe {
    char                   slug[32];     // Unique filesystem-safe ID, e.g. "ibanez-ts808"
    char                   name[36];     // Exact iconic pedal name, e.g. "Ibanez TS808 Tube Screamer"
    char                   brand[20];    // e.g. "Ibanez", "Boss", "Klon", "ProCo", "EHX"
    uint16_t               year;         // Iconic release year (e.g. 1979)
    DspEffects::CategoryId category;     // 0..11
    DspEffects::EngineId   engineId;     // 0..55 underlying white-box DSP engine
    bool                   trails;       // Supports ES8388 analogSoftBypass trails
    BoardConfig::RgbColor  ledColor;     // Per-pedal Activated LED color (0,0,0 -> category default)
    float                  defaults[DspEffects::MAX_PARAMS_PER_PEDAL];
    char                   paramLabels[DspEffects::MAX_PARAMS_PER_PEDAL][10]; // Optional label overrides
    char                   circuitTag[28]; // Short topology note, e.g. "Sym Si + 720Hz Mid"
};

struct LibrarySlot {
    PedalRecipe recipe;
    float       currentParams[DspEffects::MAX_PARAMS_PER_PEDAL]; // Per-pedal "last settings" memory!
    bool        occupied;
};

// Initialize LittleFS (or host directory in SIM_HOST), load /pedals.jsonl + /last_params.jsonl into RAM.
bool init(const char* simStorageDir = nullptr);

// Query installed library in RAM (100% standalone, used by MAIN knob & LCD)
int                getInstalledCount();
const LibrarySlot* getSlot(int idx);
int                findSlotBySlug(const char* slug);
int                getSlotsInCategory(DspEffects::CategoryId cat, int* outSlotIndices, int maxOut);
int                getCategoryInstalledCount(DspEffects::CategoryId cat);

// Bind a library slot to its underlying C++ DSP Engine (applies currentParams or defaults + label overrides)
DspEffects::PedalModel* bindSlotToEngine(int slotIdx, bool useLastParams = true);

// Update live parameter ("last settings"), custom LED color, or defaults for a slot
void updateSlotParam(int slotIdx, int paramIdx, float normVal);
void resetSlotToDefaults(int slotIdx, bool persistLastParams = false);
bool setSlotLedColor(int slotIdx, BoardConfig::RgbColor color, bool persistRecipe = true);
bool setSlotDefaults(int slotIdx, const float defaults[DspEffects::MAX_PARAMS_PER_PEDAL], bool persistRecipe = true);
bool setSlotParamLabels(int slotIdx, const char labels[DspEffects::MAX_PARAMS_PER_PEDAL][10], bool persistRecipe = true);
bool saveCurrentAsDefault(int slotIdx);

// Persist & load ALL installed pedals' "last settings" atomically in LittleFS (/last_params.jsonl)
bool saveAllLastParamsToFs();
bool loadAllLastParamsFromFs();

// USB-C Library Upload / Remove / Export operations (immediately updates RAM + LittleFS!)
int  installFromJson(const char* jsonLine, bool persistToFs, char* errOut = nullptr, size_t errLen = 0);
bool uninstallBySlug(const char* slug, char* errOut = nullptr, size_t errLen = 0);
bool exportSlotJson(int slotIdx, char* outBuf, size_t outLen);
bool factoryReset();

// Filesystem usage telemetry
size_t getFsTotalBytes();
size_t getFsUsedBytes();

// Built-in compact JSON parser helper
bool parseRecipeJson(const char* json, PedalRecipe& out, char* errOut = nullptr, size_t errLen = 0);

} // namespace PedalLibrary
