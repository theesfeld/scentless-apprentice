#pragma once

#include <stdint.h>
#include <stddef.h>
#include <atomic>
#include "board_config.h"
#include "blackstomp.h"

namespace DspEffects {

constexpr int NUM_PARAM_KNOBS       = BoardConfig::NUM_PARAM_KNOBS; // 4 live param knobs (ENC1..ENC4)
constexpr int NUM_PARAM_BANKS       = 3;                            // Cyan (B1), Amber (B2), Magenta (B3)
constexpr int MAX_PARAMS_PER_EFFECT = NUM_PARAM_KNOBS * NUM_PARAM_BANKS; // 12 virtual slots (4x3)
constexpr int MAX_PARAMS_PER_PEDAL  = MAX_PARAMS_PER_EFFECT;

// Utility pedal (id=10) Input Headroom Pad parameter index (shared with main.cpp ES8388 sync)
constexpr int UTILITY_PEDAL_ID      = 10;
constexpr int UTILITY_PARAM_IN_PAD  = 5;

enum class CategoryId : uint8_t {
    Distortion = 0,
    Overdrive  = 1,
    Fuzz       = 2,
    Modulation = 3,
    Delay      = 4,
    Reverb     = 5,
    AmpSim     = 6,
    Utility    = 7,
    Count      = 8
};

struct CategoryInfo {
    CategoryId            id;
    const char*           name;
    const char*           shortName;
    BoardConfig::RgbColor color;
};

const CategoryInfo& getCategoryInfo(CategoryId id);
constexpr int getCategoryCount() { return static_cast<int>(CategoryId::Count); }

enum class ParamKind : uint8_t {
    Unused     = 0,
    Continuous = 1, // Smooth 0.0..1.0 normalized float
    Toggle     = 2, // Binary mode switch (0 = option[0], 1 = option[1])
    Enum3      = 3  // 3-way discrete mode selector (0, 1, 2)
};

struct ParamDef {
    const char* name;          // Short stage-readable label (<= 9 chars)
    const char* unit;          // "", "%", "ms", "Hz", "dB"
    ParamKind   kind;
    float       defaultValue;  // Normalized 0.0..1.0 (for Toggle: 0.0 or 1.0; Enum3: 0.0, 0.5, 1.0)
    float       displayMin;
    float       displayMax;
    const char* enumLabels[3]; // Used for Toggle (0..1) and Enum3 (0..2)
};

// Shared static 2 MB PSRAM DSP scratch pool (zero heap fragmentation across swaps!)
class ScratchPool {
public:
    bool   init(size_t bytes = BoardConfig::DSP_PSRAM_POOL_BYTES);
    float* allocFloats(size_t count);
    void   reset() { offsetFloats_ = 0; }
    size_t totalBytes() const { return capacityFloats_ * sizeof(float); }
    size_t usedBytes()  const { return offsetFloats_ * sizeof(float); }
    bool   isInPsram()  const { return inPsram_; }

private:
    float* base_           = nullptr;
    size_t capacityFloats_ = 0;
    size_t offsetFloats_   = 0;
    bool   inPsram_        = false;
};

ScratchPool& getScratchPool();

// Real-time tuner telemetry (populated when Utility pedal tuner is active)
struct TunerData {
    float freqHz;
    float cents;
    char  noteName[4]; // e.g., "E2", "A2", "D3", "---"
    bool  valid;
};

// Base class for all Scentless Apprentice DSP pedal models
class PedalModel : public effectModule {
public:
    PedalModel(int id, const char* slug, const char* displayName,
               CategoryId category, bool supportsTrails);
    ~PedalModel() override = default;

    int         id() const { return id_; }
    const char* slug() const { return slug_; }
    const char* displayName() const { return displayName_; }
    CategoryId  category() const { return category_; }
    bool        supportsTrails() const { return supportsTrails_; }

    const ParamDef& paramDef(int idx) const { return params_[idx]; }
    int             activeParamCount() const;
    bool            isParamUsed(int idx) const {
        return idx >= 0 && idx < MAX_PARAMS_PER_PEDAL && params_[idx].kind != ParamKind::Unused;
    }

    // Thread-safe parameter access (Core 0 writes atomic targets; Core 1 smooths per-sample)
    void  setParam(int idx, float normVal);
    float getParam(int idx) const;
    void  resetParamsToDefaults();

    // Optional tap-tempo hook (used by Delay / Tremolo / Chorus)
    virtual void onTapTempo(float intervalMs) { (void)intervalMs; }

    // Optional tuner readout (used by Utility pedal)
    virtual bool getTunerData(TunerData& out) const { (void)out; return false; }

    // Format parameter value for LCD / CLI display
    void formatParamValue(int idx, char* buf, size_t bufLen) const;

protected:
    void defineContinuous(int idx, const char* name, const char* unit,
                          float defNorm, float dispMin, float dispMax);
    void defineToggle(int idx, const char* name, bool defOn,
                      const char* offLabel = "OFF", const char* onLabel = "ON");
    void defineEnum3(int idx, const char* name, int defIdx,
                     const char* l0, const char* l1, const char* l2);

    // Core 1 smoothed parameter helper (zero zipper noise)
    float smoothParam(int idx, float coeff = 0.004f);
    int   getDiscreteParam(int idx) const;

    int         id_;
    const char* slug_;
    const char* displayName_;
    CategoryId  category_;
    bool        supportsTrails_;

    ParamDef           params_[MAX_PARAMS_PER_PEDAL];
    std::atomic<float> paramTargets_[MAX_PARAMS_PER_PEDAL];
    float              paramSmoothed_[MAX_PARAMS_PER_PEDAL];
};

// Global Pedal Model Registry (2-level hierarchy: Category -> Models)
void        initAllPedals();
int         getPedalCount();
PedalModel* getPedalById(int id);
PedalModel* getPedalBySlug(const char* slug);
int         getPedalsInCategory(CategoryId cat, int* outIds, int maxOut);

} // namespace DspEffects
