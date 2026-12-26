#pragma once

#include <stdint.h>
#include <stddef.h>
#include <atomic>
#include "board_config.h"
#include "platform_compat.h"
#include "blackstomp.h"

namespace DspEffects {

constexpr int NUM_PARAM_KNOBS       = BoardConfig::NUM_PARAM_KNOBS; // 4 live param knobs (ENC1..ENC4)
constexpr int NUM_PARAM_BANKS       = 3;                            // Cyan (B1), Amber (B2), Magenta (B3)
constexpr int MAX_PARAMS_PER_EFFECT = NUM_PARAM_KNOBS * NUM_PARAM_BANKS; // 12 virtual slots (4x3)
constexpr int MAX_PARAMS_PER_PEDAL  = MAX_PARAMS_PER_EFFECT;

// 12 Full Guitar & Bass Effect Categories
enum class CategoryId : uint8_t {
    Overdrive    = 0,
    Distortion   = 1,
    Fuzz         = 2,
    BoostPreamp  = 3,
    AmpCabSim    = 4,
    DynamicsEq   = 5,
    FilterWah    = 6,
    Modulation   = 7,
    DelayEcho    = 8,
    Reverb       = 9,
    PitchSynth   = 10,
    Utility      = 11,
    Count        = 12
};

struct CategoryInfo {
    CategoryId            id;
    const char*           name;
    const char*           shortName;
    BoardConfig::RgbColor color;
};

const CategoryInfo& getCategoryInfo(CategoryId id);
constexpr int getCategoryCount() { return static_cast<int>(CategoryId::Count); }

// 56 Distinct White-Box Circuit-Modeled DSP Engines
enum class EngineId : uint8_t {
    // --- Overdrive (8) ---
    TubeScreamer   = 0,  // TS808 / TS9 / SD-1 / Plumes
    KlonCentaur    = 1,  // Klon Centaur / Soul Food / Tumnus
    Bluesbreaker   = 2,  // Marshall Bluesbreaker / King of Tone / Morning Glory
    TimmyOd        = 3,  // Paul Cochrane Timmy / Jan Ray
    OcdMosfet      = 4,  // Fulltone OCD v1.4/v2
    BluesDriver    = 5,  // Boss BD-2 / Keeley Phat
    NobelsOdr      = 6,  // Nobels ODR-1 Spectrum
    ZenDumble      = 7,  // Hermida Zendrive / Dumble ODS

    // --- Boost & Preamp (4) ---
    TrebleBooster  = 8,  // Dallas Rangemaster
    Ep3Preamp      = 9,  // Xotic EP Booster / Echoplex Preamp
    CleanBoost     = 10, // MXR Micro Amp / TC Spark
    TubeOverdrive  = 11, // BK Butler Tube Driver 12AX7

    // --- Distortion (6) ---
    ProCoRat       = 12, // ProCo RAT 2 / Turbo RAT / Dirty RAT (LM308 slew!)
    BossDs1        = 13, // Boss DS-1 / Keeley Ultra
    MetalZone      = 14, // Boss MT-2 (active 3-band gyrator + sweepable mid!)
    Hm2Chainsaw    = 15, // Boss HM-2 Swedish Chainsaw dual-gyrator
    MarshallDist   = 16, // Marshall Guv'nor / Crunch Box / Friedman BE-OD
    ModernMetal    = 17, // Revv G3 / Precision Drive / Tight Metal

    // --- Fuzz (6) ---
    BigMuff        = 18, // EHX Big Muff Pi (Triangle/Ram's/Russian/Op-Amp)
    FuzzFace       = 19, // Dallas Arbiter Fuzz Face (Ge & Si w/ cleanup)
    ToneBender     = 20, // Sola Sound Tone Bender MkII / MkIII
    OctaveFuzz     = 21, // Tycobrahe Octavia / Univox SuperFuzz / Foxx
    FuzzFactory    = 22, // Z.Vex Fuzz Factory (Gate/Comp/Stab oscillation)
    WoollyBassFuzz = 23, // Z.Vex Woolly Mammoth / Bass Big Muff

    // --- Amp & Cab Sim (5) ---
    FenderAmp      = 24, // Fender '65 Twin / '59 Bassman + Cab IR
    VoxAmp         = 25, // Vox AC30 Top Boost + Cab IR
    MarshallAmp    = 26, // Marshall 1959 Plexi / JCM800 + Cab IR
    HighGainAmp    = 27, // Mesa Dual Rectifier / Peavey 5150 + Cab IR
    SansAmpBass    = 28, // Tech 21 SansAmp Bass Driver / Darkglass B7K + Cab IR

    // --- Dynamics & EQ (5) ---
    OtaCompressor  = 29, // MXR Dyna Comp / Ross / Keeley 4-Knob
    OpticalComp    = 30, // Teletronix LA-2A / Diamond CPR-1
    FetLimiter     = 31, // Urei 1176 / Origin Cali76
    NoiseGate      = 32, // ISP Decimator / Boss NS-2
    GraphicParaEq  = 33, // Boss GE-7 / MXR 10-Band / Para EQ

    // --- Filter & Wah (2) ---
    InductorWah    = 34, // Dunlop CryBaby GCB95 / Vox V847 / Auto-Wah
    EnvelopeFilter = 35, // Mu-Tron III / EHX Q-Tron

    // --- Modulation (8) ---
    BbdChorus      = 36, // Boss CE-1 / CE-2 / Small Clone / Walrus Julia
    DimensionChorus= 37, // Boss DC-2 Dimension C (4-mode static stereo)
    AnalogFlanger  = 38, // EHX Electric Mistress / Boss BF-2 / MXR M117R / TZF
    OtaPhaser      = 39, // MXR Phase 90 / EHX Small Stone / Bi-Phase (4/6/8/12)
    UniVibe        = 40, // Shin-Ei Uni-Vibe optical LDR
    RotarySpeaker  = 41, // Leslie 122 / Neo Ventilator
    Tremolo        = 42, // Fender Opto / Bias / Brownface Harmonic Tremolo
    PitchVibrato   = 43, // Boss VB-2 / Diamond Vibrato

    // --- Delay & Echo (4) ---
    BbdDelay       = 44, // Boss DM-2 / EHX Deluxe Memory Man / Carbon Copy
    TapeEcho       = 45, // Roland RE-201 Space Echo / Echoplex EP-3 / El Capistan
    DigitalDelay   = 46, // TC 2290 / Boss DD-3 / Strymon Timeline
    ReverseDelay   = 47, // Danelectro Back Talk / Boss DD-7 Reverse / Count to 5

    // --- Reverb (4) ---
    SpringReverb   = 48, // Fender 6G15 Outboard Spring / SurfyBear
    PlateReverb    = 49, // EMT 140 / UA Golden Plate
    HallReverb     = 50, // Lexicon 224 / Strymon BigSky Hall & Room
    ShimmerReverb  = 51, // Strymon BigSky Cloud / Eventide Blackhole Shimmer

    // --- Pitch & Synth (2) ---
    OctavePitch    = 52, // EHX POG2 / Boss OC-2 / DigiTech Whammy
    RingModCrush   = 53, // Moogerfooger MF-102 / Meris Ottobit Jr

    // --- Utility (2) ---
    ChromaticTuner = 54, // TC PolyTune / Boss TU-3 + Clean Preamp
    StereoLooper   = 55, // Boss RC-1 / TC Ditto+ 10s Stereo PSRAM Looper

    Count          = 56
};

constexpr int getEngineCount() { return static_cast<int>(EngineId::Count); }
const char*   getEngineName(EngineId id);
EngineId      parseEngineName(const char* name);

enum class ParamKind : uint8_t {
    Unused     = 0,
    Continuous = 1, // Smooth 0.0..1.0 normalized float
    Toggle     = 2, // Binary mode switch (0 = option[0], 1 = option[1])
    Enum3      = 3, // 3-way discrete mode selector (0.0, 0.5, 1.0)
    Enum4      = 4  // 4-way discrete mode selector (0.0, 0.333, 0.667, 1.0)
};

struct ParamDef {
    const char* name;          // Default short stage-readable label (<= 9 chars)
    const char* unit;          // "", "%", "ms", "Hz", "dB", "st"
    ParamKind   kind;
    float       defaultValue;  // Normalized 0.0..1.0
    float       displayMin;
    float       displayMax;
    const char* enumLabels[4]; // Used for Toggle (0..1), Enum3 (0..2), Enum4 (0..3)
};

// Shared static 5.5 MB PSRAM DSP scratch pool (zero heap fragmentation!)
// Layout:
//   - General active-effect workspace (~2.0 MB): reused cleanly on module init()
//   - Dedicated Stereo Looper buffer (~3.5 MB): preserves loop audio across swaps!
class ScratchPool {
public:
    bool   init(size_t bytes = BoardConfig::DSP_PSRAM_POOL_BYTES);
    float* allocWorkspaceFloats(size_t count);
    void   resetWorkspace() { wsOffsetFloats_ = 0; }

    float* looperBufferL() const { return looperL_; }
    float* looperBufferR() const { return looperR_; }
    size_t looperMaxFrames() const { return looperFrames_; }

    size_t totalBytes() const { return totalFloats_ * sizeof(float); }
    size_t usedWorkspaceBytes() const { return wsOffsetFloats_ * sizeof(float); }
    size_t looperBytes() const { return looperFrames_ * 2 * sizeof(float); }
    bool   isInPsram() const { return inPsram_; }

private:
    float* base_           = nullptr;
    size_t totalFloats_    = 0;
    float* wsBase_         = nullptr;
    size_t wsCapFloats_    = 0;
    size_t wsOffsetFloats_ = 0;
    float* looperL_        = nullptr;
    float* looperR_        = nullptr;
    size_t looperFrames_   = 0;
    bool   inPsram_        = false;
};

ScratchPool& getScratchPool();

// Real-time tuner telemetry (populated when Chromatic Tuner is active)
struct TunerData {
    float freqHz;
    float cents;
    char  noteName[4]; // e.g., "E2", "A2", "D3", "---"
    bool  valid;
    bool  muted;
};

// Real-time stereo looper telemetry (populated when Stereo Looper is active)
enum class LooperState : uint8_t {
    Empty    = 0,
    Recording= 1,
    Playing  = 2,
    Overdub  = 3,
    Stopped  = 4
};

struct LooperData {
    LooperState state;
    float       progress01;   // Playhead 0..1
    float       loopSeconds;  // Current recorded loop length in seconds
    float       maxSeconds;   // Max available loop length
    bool        canUndo;
    bool        reverse;
    bool        halfSpeed;
};

// Base class for all 56 white-box DSP Engines
class PedalModel : public effectModule {
public:
    PedalModel(EngineId engineId, const char* engineSlug, const char* defaultName,
               CategoryId defaultCategory, bool supportsTrails);
    ~PedalModel() override = default;

    EngineId    engineId() const { return engineId_; }
    const char* engineSlug() const { return engineSlug_; }
    const char* defaultName() const { return defaultName_; }
    CategoryId  defaultCategory() const { return defaultCategory_; }
    bool        supportsTrails() const { return supportsTrails_; }

    const ParamDef& paramDef(int idx) const { return params_[idx]; }
    const char*     effectiveParamName(int idx) const;
    int             activeParamCount() const;
    bool            isParamUsed(int idx) const {
        return idx >= 0 && idx < MAX_PARAMS_PER_PEDAL && params_[idx].kind != ParamKind::Unused;
    }

    // Apply recipe custom parameter label overrides (empty string keeps default)
    void setCustomParamLabels(const char labels[MAX_PARAMS_PER_PEDAL][10]);
    void clearCustomParamLabels();

    // Thread-safe parameter access (Core 0 writes atomic targets; Core 1 smooths per-sample)
    void  setParam(int idx, float normVal);
    float getParam(int idx) const;
    void  resetParamsToDefaults();

    // Optional hooks
    virtual void onTapTempo(float intervalMs) { (void)intervalMs; }
    virtual bool getTunerData(TunerData& out) const { (void)out; return false; }
    virtual bool getLooperData(LooperData& out) const { (void)out; return false; }
    // Looper footswitch gesture: 0=short tap (Rec/Play/Overdub), 1=double tap (Stop), 2=long hold (Undo/Clear)
    virtual bool onLooperFootswitch(int gesture) { (void)gesture; return false; }

    // Format parameter value for LCD display
    void formatParamValue(int idx, char* buf, size_t bufLen) const;

protected:
    void defineContinuous(int idx, const char* name, const char* unit,
                          float defNorm, float dispMin, float dispMax);
    void defineToggle(int idx, const char* name, bool defOn,
                      const char* offLabel = "OFF", const char* onLabel = "ON");
    void defineEnum3(int idx, const char* name, int defIdx,
                     const char* l0, const char* l1, const char* l2);
    void defineEnum4(int idx, const char* name, int defIdx,
                     const char* l0, const char* l1, const char* l2, const char* l3);

    // Core 1 smoothed parameter helper (zero zipper noise)
    float smoothParam(int idx, float coeff = 0.004f);
    int   getDiscreteParam(int idx) const;

    EngineId    engineId_;
    const char* engineSlug_;
    const char* defaultName_;
    CategoryId  defaultCategory_;
    bool        supportsTrails_;

    ParamDef           params_[MAX_PARAMS_PER_PEDAL];
    char               customLabels_[MAX_PARAMS_PER_PEDAL][10];
    std::atomic<float> paramTargets_[MAX_PARAMS_PER_PEDAL];
    float              paramSmoothed_[MAX_PARAMS_PER_PEDAL];
};

// Master Engine Registry (56 white-box DSP engines)
void        initAllEngines();
PedalModel* getEngine(EngineId id);
PedalModel* getEngineByIndex(int idx);

} // namespace DspEffects
