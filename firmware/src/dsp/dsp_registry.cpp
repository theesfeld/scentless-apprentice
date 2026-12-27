// ============================================================================
// Scentless Apprentice V3 — Master DSP Engine Registry, ScratchPool & Base Class
// ============================================================================

#include "dsp_effects.h"
#include "dsp_engines_internal.h"

#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

namespace DspEffects {

// ----------------------------------------------------------------------------
// 1. 12 Stage-Curated Effect Categories (vibrant 24-bit RGB888 palette)
// ----------------------------------------------------------------------------
static const CategoryInfo kCategories[static_cast<int>(CategoryId::Count)] = {
    { CategoryId::Overdrive,   "Overdrive",      "OD",    {  40, 235,  85 } },
    { CategoryId::Distortion,  "Distortion",     "DIST",  { 255, 115,  20 } },
    { CategoryId::Fuzz,        "Fuzz",           "FUZZ",  { 255,  35,  95 } },
    { CategoryId::BoostPreamp, "Boost & Preamp", "BOOST", { 255, 210,  30 } },
    { CategoryId::AmpCabSim,   "Amp & Cab Sim",  "AMP",   { 255,  65,  35 } },
    { CategoryId::DynamicsEq,  "Dynamics & EQ",  "DYN",   {  45, 220, 255 } },
    { CategoryId::FilterWah,   "Filter & Wah",   "WAH",   { 195, 255,  35 } },
    { CategoryId::Modulation,  "Modulation",     "MOD",   {  55, 130, 255 } },
    { CategoryId::DelayEcho,   "Delay & Echo",   "DELAY", { 155,  75, 255 } },
    { CategoryId::Reverb,      "Reverb",         "VERB",  {  30, 240, 195 } },
    { CategoryId::PitchSynth,  "Pitch & Synth",  "PITCH", { 255,  50, 225 } },
    { CategoryId::Utility,     "Utility",        "UTIL",  { 220, 235, 255 } },
};

const CategoryInfo& getCategoryInfo(CategoryId id) {
    int idx = static_cast<int>(id);
    if (idx < 0 || idx >= static_cast<int>(CategoryId::Count)) {
        idx = 0;
    }
    return kCategories[idx];
}

// ----------------------------------------------------------------------------
// 2. Canonical 56 Engine Slugs & Parser
// ----------------------------------------------------------------------------
static const char* const kEngineSlugs[static_cast<int>(EngineId::Count)] = {
    // Overdrive (0..7)
    "tube_screamer",
    "klon_centaur",
    "bluesbreaker",
    "timmy_od",
    "ocd_mosfet",
    "blues_driver",
    "nobels_odr",
    "zen_dumble",
    // Boost & Preamp (8..11)
    "treble_booster",
    "ep3_preamp",
    "clean_boost",
    "tube_overdrive",
    // Distortion (12..17)
    "proco_rat",
    "boss_ds1",
    "metal_zone",
    "hm2_chainsaw",
    "marshall_dist",
    "modern_metal",
    // Fuzz (18..23)
    "big_muff",
    "fuzz_face",
    "tone_bender",
    "octave_fuzz",
    "fuzz_factory",
    "woolly_bass_fuzz",
    // Amp & Cab Sim (24..28)
    "fender_amp",
    "vox_amp",
    "marshall_amp",
    "high_gain_amp",
    "sansamp_bass",
    // Dynamics & EQ (29..33)
    "ota_compressor",
    "optical_comp",
    "fet_limiter",
    "noise_gate",
    "graphic_para_eq",
    // Filter & Wah (34..35)
    "inductor_wah",
    "envelope_filter",
    // Modulation (36..43)
    "bbd_chorus",
    "dimension_chorus",
    "analog_flanger",
    "ota_phaser",
    "uni_vibe",
    "rotary_speaker",
    "tremolo",
    "pitch_vibrato",
    // Delay & Echo (44..47)
    "bbd_delay",
    "tape_echo",
    "digital_delay",
    "reverse_delay",
    // Reverb (48..51)
    "spring_reverb",
    "plate_reverb",
    "hall_reverb",
    "shimmer_reverb",
    // Pitch & Synth (52..53)
    "octave_pitch",
    "ring_mod_crush",
    // Utility (54..55)
    "chromatic_tuner",
    "stereo_looper",
};

const char* getEngineName(EngineId id) {
    int idx = static_cast<int>(id);
    if (idx < 0 || idx >= static_cast<int>(EngineId::Count)) {
        return "unknown";
    }
    return kEngineSlugs[idx];
}

static bool slugMatchesNormalized(const char* a, const char* b) {
    if (!a || !b) return false;
    while (*a && *b) {
        char ca = static_cast<char>(tolower(static_cast<unsigned char>(*a)));
        char cb = static_cast<char>(tolower(static_cast<unsigned char>(*b)));
        if (ca == '-' || ca == ' ') ca = '_';
        if (cb == '-' || cb == ' ') cb = '_';
        if (ca != cb) return false;
        ++a;
        ++b;
    }
    return (*a == '\0' && *b == '\0');
}

EngineId parseEngineName(const char* name) {
    if (!name || name[0] == '\0') {
        return EngineId::Count;
    }
    for (int i = 0; i < static_cast<int>(EngineId::Count); ++i) {
        if (slugMatchesNormalized(name, kEngineSlugs[i])) {
            return static_cast<EngineId>(i);
        }
    }
    // Common alternate spellings
    if (slugMatchesNormalized(name, "pro_co_rat"))     return EngineId::ProCoRat;
    if (slugMatchesNormalized(name, "sans_amp_bass"))  return EngineId::SansAmpBass;
    if (slugMatchesNormalized(name, "hm_2_chainsaw"))  return EngineId::Hm2Chainsaw;
    if (slugMatchesNormalized(name, "boss_ds_1"))      return EngineId::BossDs1;
    return EngineId::Count;
}

// ----------------------------------------------------------------------------
// 3. Shared Static 3.5 MB PSRAM DSP ScratchPool (fits ESP32 4 MB SPIRAM MMU window!)
//    - ~700 KB Active-Effect Workspace (>560 KB DigitalDelay; reset on silent swap)
//    - ~2.82 MB Dedicated Persistent Stereo Looper (8 s @ 44.1 kHz stereo float)
// ----------------------------------------------------------------------------
bool ScratchPool::init(size_t bytes) {
    if (base_ != nullptr) {
        return true;
    }
    if (bytes < 64 * 1024) {
        bytes = 64 * 1024;
    }

    // Tiered PSRAM allocation respects ESP32's 4 MB SPIRAM MMU single-block limit cleanly
    const size_t tiers[] = {
        bytes,
        3072u * 1024u,
        2048u * 1024u,
        1024u * 1024u,
        64u * 1024u
    };

    void* mem = nullptr;
    size_t allocBytes = 0;
    bool gotPsram = false;
    for (size_t t : tiers) {
        if (t > bytes) continue;
        if (saHasPsram() && t >= 1024u * 1024u) {
            mem = saPsramAlloc(t);
            if (mem) {
                allocBytes = t;
                gotPsram = true;
                break;
            }
        }
    }
    if (!mem) {
        // Fallback for PSRAM-less bench boards: fit cleanly inside largest contiguous SRAM block
        const size_t sramTiers[] = { 96u * 1024u, 64u * 1024u, 32u * 1024u };
        for (size_t t : sramTiers) {
            mem = malloc(t);
            if (mem) {
                allocBytes = t;
                gotPsram = false;
                break;
            }
        }
    }
    if (!mem) {
        return false;
    }

    inPsram_     = gotPsram;
    base_        = static_cast<float*>(mem);
    totalFloats_ = allocBytes / sizeof(float);
    memset(base_, 0, totalFloats_ * sizeof(float));

    // Target 8 s stereo persistent looper (352,800 frames * 2 ch = 705,600 floats = 2.822 MB)
    // and >= 640 KB active DSP workspace (160k floats > DigitalDelay's 140k floats!)
    const size_t desiredLooperFrames =
        BoardConfig::LOOPER_MAX_SECONDS * static_cast<size_t>(BoardConfig::AUDIO_SAMPLE_RATE);
    const size_t desiredLooperFloats = desiredLooperFrames * 2;
    const size_t minWorkspaceFloats  = 160u * 1024u; // 640 KB workspace minimum

    if (totalFloats_ >= desiredLooperFloats + minWorkspaceFloats) {
        looperFrames_ = desiredLooperFrames;
        wsCapFloats_  = totalFloats_ - desiredLooperFloats;
    } else if (totalFloats_ > minWorkspaceFloats) {
        wsCapFloats_  = minWorkspaceFloats;
        looperFrames_ = (totalFloats_ - wsCapFloats_) / 2;
    } else {
        wsCapFloats_  = (totalFloats_ * 3) / 4;
        looperFrames_ = (totalFloats_ - wsCapFloats_) / 2;
    }

    wsBase_         = base_;
    wsOffsetFloats_ = 0;
    looperL_        = base_ + wsCapFloats_;
    looperR_        = looperL_ + looperFrames_;
    return true;
}

float* ScratchPool::allocWorkspaceFloats(size_t count) {
    if (count == 0) {
        return nullptr;
    }
    if (!wsBase_) {
        if (!init()) {
            return nullptr;
        }
    }
    // 16-byte (4-float) alignment
    size_t aligned = (wsOffsetFloats_ + 3u) & ~static_cast<size_t>(3u);
    if (aligned + count > wsCapFloats_) {
        return nullptr;
    }
    float* ptr = wsBase_ + aligned;
    memset(ptr, 0, count * sizeof(float));
    wsOffsetFloats_ = aligned + count;
    return ptr;
}

ScratchPool& getScratchPool() {
    static ScratchPool sPool;
    return sPool;
}

// ----------------------------------------------------------------------------
// 4. PedalModel Base Class Implementation
// ----------------------------------------------------------------------------
PedalModel::PedalModel(EngineId engineId, const char* engineSlug, const char* defaultName,
                       CategoryId defaultCategory, bool supportsTrails)
    : effectModule(),
      engineId_(engineId),
      engineSlug_(engineSlug),
      defaultName_(defaultName),
      defaultCategory_(defaultCategory),
      supportsTrails_(supportsTrails) {
    this->name      = defaultName;
    this->inputMode = IM_LR;

    for (int i = 0; i < MAX_PARAMS_PER_PEDAL; ++i) {
        params_[i].name          = "";
        params_[i].unit          = "";
        params_[i].kind          = ParamKind::Unused;
        params_[i].defaultValue  = 0.0f;
        params_[i].displayMin    = 0.0f;
        params_[i].displayMax    = 100.0f;
        params_[i].enumLabels[0] = "";
        params_[i].enumLabels[1] = "";
        params_[i].enumLabels[2] = "";
        params_[i].enumLabels[3] = "";

        customLabels_[i][0] = '\0';
        paramTargets_[i].store(0.0f, std::memory_order_relaxed);
        paramSmoothed_[i] = 0.0f;
    }
}

int PedalModel::activeParamCount() const {
    int count = 0;
    for (int i = 0; i < MAX_PARAMS_PER_PEDAL; ++i) {
        if (params_[i].kind != ParamKind::Unused) {
            ++count;
        }
    }
    return count;
}

void PedalModel::setCustomParamLabels(const char labels[MAX_PARAMS_PER_PEDAL][10]) {
    if (!labels) {
        clearCustomParamLabels();
        return;
    }
    for (int i = 0; i < MAX_PARAMS_PER_PEDAL; ++i) {
        strncpy(customLabels_[i], labels[i], 9);
        customLabels_[i][9] = '\0';
    }
}

void PedalModel::clearCustomParamLabels() {
    for (int i = 0; i < MAX_PARAMS_PER_PEDAL; ++i) {
        customLabels_[i][0] = '\0';
    }
}

const char* PedalModel::effectiveParamName(int idx) const {
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) {
        return "";
    }
    if (customLabels_[idx][0] != '\0') {
        return customLabels_[idx];
    }
    return params_[idx].name ? params_[idx].name : "";
}

void PedalModel::setParam(int idx, float normVal) {
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) {
        return;
    }
    if (!isfinite(normVal)) {
        normVal = params_[idx].defaultValue;
    }
    normVal = saClampf(normVal, 0.0f, 1.0f);
    paramTargets_[idx].store(normVal, std::memory_order_relaxed);
}

float PedalModel::getParam(int idx) const {
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) {
        return 0.0f;
    }
    return paramTargets_[idx].load(std::memory_order_relaxed);
}

void PedalModel::resetParamsToDefaults() {
    for (int i = 0; i < MAX_PARAMS_PER_PEDAL; ++i) {
        float d = saClampf(params_[i].defaultValue, 0.0f, 1.0f);
        paramTargets_[i].store(d, std::memory_order_relaxed);
        paramSmoothed_[i] = d;
    }
}

void PedalModel::defineContinuous(int idx, const char* paramName, const char* unit,
                                  float defNorm, float dispMin, float dispMax) {
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) return;
    defNorm = saClampf(defNorm, 0.0f, 1.0f);
    params_[idx].name         = paramName ? paramName : "";
    params_[idx].unit         = unit ? unit : "";
    params_[idx].kind         = ParamKind::Continuous;
    params_[idx].defaultValue = defNorm;
    params_[idx].displayMin   = dispMin;
    params_[idx].displayMax   = dispMax;
    paramTargets_[idx].store(defNorm, std::memory_order_relaxed);
    paramSmoothed_[idx] = defNorm;
}

void PedalModel::defineToggle(int idx, const char* paramName, bool defOn,
                              const char* offLabel, const char* onLabel) {
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) return;
    float defNorm = defOn ? 1.0f : 0.0f;
    params_[idx].name          = paramName ? paramName : "";
    params_[idx].unit          = "";
    params_[idx].kind          = ParamKind::Toggle;
    params_[idx].defaultValue  = defNorm;
    params_[idx].displayMin    = 0.0f;
    params_[idx].displayMax    = 1.0f;
    params_[idx].enumLabels[0] = offLabel ? offLabel : "OFF";
    params_[idx].enumLabels[1] = onLabel ? onLabel : "ON";
    paramTargets_[idx].store(defNorm, std::memory_order_relaxed);
    paramSmoothed_[idx] = defNorm;
}

void PedalModel::defineEnum3(int idx, const char* paramName, int defIdx,
                             const char* l0, const char* l1, const char* l2) {
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) return;
    if (defIdx < 0) defIdx = 0;
    if (defIdx > 2) defIdx = 2;
    float defNorm = static_cast<float>(defIdx) * 0.5f;
    params_[idx].name          = paramName ? paramName : "";
    params_[idx].unit          = "";
    params_[idx].kind          = ParamKind::Enum3;
    params_[idx].defaultValue  = defNorm;
    params_[idx].displayMin    = 0.0f;
    params_[idx].displayMax    = 2.0f;
    params_[idx].enumLabels[0] = l0 ? l0 : "0";
    params_[idx].enumLabels[1] = l1 ? l1 : "1";
    params_[idx].enumLabels[2] = l2 ? l2 : "2";
    paramTargets_[idx].store(defNorm, std::memory_order_relaxed);
    paramSmoothed_[idx] = defNorm;
}

void PedalModel::defineEnum4(int idx, const char* paramName, int defIdx,
                             const char* l0, const char* l1, const char* l2, const char* l3) {
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) return;
    if (defIdx < 0) defIdx = 0;
    if (defIdx > 3) defIdx = 3;
    float defNorm = static_cast<float>(defIdx) / 3.0f;
    params_[idx].name          = paramName ? paramName : "";
    params_[idx].unit          = "";
    params_[idx].kind          = ParamKind::Enum4;
    params_[idx].defaultValue  = defNorm;
    params_[idx].displayMin    = 0.0f;
    params_[idx].displayMax    = 3.0f;
    params_[idx].enumLabels[0] = l0 ? l0 : "0";
    params_[idx].enumLabels[1] = l1 ? l1 : "1";
    params_[idx].enumLabels[2] = l2 ? l2 : "2";
    params_[idx].enumLabels[3] = l3 ? l3 : "3";
    paramTargets_[idx].store(defNorm, std::memory_order_relaxed);
    paramSmoothed_[idx] = defNorm;
}

float PedalModel::smoothParam(int idx, float coeff) {
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) return 0.0f;
    float target = paramTargets_[idx].load(std::memory_order_relaxed);
    float s      = paramSmoothed_[idx] + coeff * (target - paramSmoothed_[idx]);
    paramSmoothed_[idx] = saFlushDenormal(s);
    return paramSmoothed_[idx];
}

int PedalModel::getDiscreteParam(int idx) const {
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) return 0;
    float v = getParam(idx);
    switch (params_[idx].kind) {
        case ParamKind::Toggle:
            return (v >= 0.5f) ? 1 : 0;
        case ParamKind::Enum3:
            if (v < 0.25f) return 0;
            if (v < 0.75f) return 1;
            return 2;
        case ParamKind::Enum4:
            if (v < 0.167f) return 0;
            if (v < 0.500f) return 1;
            if (v < 0.833f) return 2;
            return 3;
        default:
            return static_cast<int>(lroundf(v));
    }
}

void PedalModel::formatParamValue(int idx, char* buf, size_t bufLen) const {
    if (!buf || bufLen == 0) return;
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL || params_[idx].kind == ParamKind::Unused) {
        snprintf(buf, bufLen, "---");
        return;
    }

    const ParamDef& pd = params_[idx];
    if (pd.kind == ParamKind::Toggle || pd.kind == ParamKind::Enum3 || pd.kind == ParamKind::Enum4) {
        int d = getDiscreteParam(idx);
        if (d < 0) d = 0;
        if (d > 3) d = 3;
        snprintf(buf, bufLen, "%s", pd.enumLabels[d] ? pd.enumLabels[d] : "");
        return;
    }

    float norm = getParam(idx);
    float val  = pd.displayMin + norm * (pd.displayMax - pd.displayMin);
    const char* unit = pd.unit ? pd.unit : "";

    if (strcmp(unit, "%") == 0) {
        snprintf(buf, bufLen, "%.0f%%", val);
    } else if (strcmp(unit, "dB") == 0) {
        if (pd.displayMin < 0.0f && pd.displayMax > 0.0f) {
            snprintf(buf, bufLen, "%+.1fdB", val);
        } else {
            snprintf(buf, bufLen, "%.0fdB", val);
        }
    } else if (strcmp(unit, "st") == 0) {
        snprintf(buf, bufLen, "%+.0fst", val);
    } else if (strcmp(unit, "Hz") == 0) {
        if (val >= 1000.0f) {
            snprintf(buf, bufLen, "%.1fkHz", val * 0.001f);
        } else if (pd.displayMax <= 20.0f) {
            snprintf(buf, bufLen, "%.2fHz", val);
        } else {
            snprintf(buf, bufLen, "%.0fHz", val);
        }
    } else if (strcmp(unit, "kHz") == 0) {
        snprintf(buf, bufLen, "%.1fkHz", val);
    } else if (strcmp(unit, "ms") == 0) {
        if (pd.displayMax <= 5.0f) {
            snprintf(buf, bufLen, "%.2fms", val);
        } else if (val < 10.0f) {
            snprintf(buf, bufLen, "%.1fms", val);
        } else {
            snprintf(buf, bufLen, "%.0fms", val);
        }
    } else if (strcmp(unit, "bit") == 0) {
        snprintf(buf, bufLen, "%.0fb", val);
    } else {
        float span = fabsf(pd.displayMax - pd.displayMin);
        if (span <= 20.0f) {
            snprintf(buf, bufLen, "%.1f%s", val, unit);
        } else {
            snprintf(buf, bufLen, "%.0f%s", val, unit);
        }
    }
}

// ----------------------------------------------------------------------------
// 5. Master 56-Engine Registry
// ----------------------------------------------------------------------------
static PedalModel* gEngines[static_cast<int>(EngineId::Count)] = {};
static bool        gRegistryReady = false;

void initAllEngines() {
    if (gRegistryReady) {
        return;
    }

    getScratchPool().init();

    // Overdrive + Boost/Preamp (0..11)
    gEngines[static_cast<int>(EngineId::TubeScreamer)]    = createEngine_TubeScreamer();
    gEngines[static_cast<int>(EngineId::KlonCentaur)]     = createEngine_KlonCentaur();
    gEngines[static_cast<int>(EngineId::Bluesbreaker)]    = createEngine_Bluesbreaker();
    gEngines[static_cast<int>(EngineId::TimmyOd)]         = createEngine_TimmyOd();
    gEngines[static_cast<int>(EngineId::OcdMosfet)]       = createEngine_OcdMosfet();
    gEngines[static_cast<int>(EngineId::BluesDriver)]     = createEngine_BluesDriver();
    gEngines[static_cast<int>(EngineId::NobelsOdr)]       = createEngine_NobelsOdr();
    gEngines[static_cast<int>(EngineId::ZenDumble)]       = createEngine_ZenDumble();
    gEngines[static_cast<int>(EngineId::TrebleBooster)]   = createEngine_TrebleBooster();
    gEngines[static_cast<int>(EngineId::Ep3Preamp)]       = createEngine_Ep3Preamp();
    gEngines[static_cast<int>(EngineId::CleanBoost)]      = createEngine_CleanBoost();
    gEngines[static_cast<int>(EngineId::TubeOverdrive)]   = createEngine_TubeOverdrive();

    // Distortion + Fuzz (12..23)
    gEngines[static_cast<int>(EngineId::ProCoRat)]        = createEngine_ProCoRat();
    gEngines[static_cast<int>(EngineId::BossDs1)]         = createEngine_BossDs1();
    gEngines[static_cast<int>(EngineId::MetalZone)]       = createEngine_MetalZone();
    gEngines[static_cast<int>(EngineId::Hm2Chainsaw)]     = createEngine_Hm2Chainsaw();
    gEngines[static_cast<int>(EngineId::MarshallDist)]    = createEngine_MarshallDist();
    gEngines[static_cast<int>(EngineId::ModernMetal)]     = createEngine_ModernMetal();
    gEngines[static_cast<int>(EngineId::BigMuff)]         = createEngine_BigMuff();
    gEngines[static_cast<int>(EngineId::FuzzFace)]        = createEngine_FuzzFace();
    gEngines[static_cast<int>(EngineId::ToneBender)]      = createEngine_ToneBender();
    gEngines[static_cast<int>(EngineId::OctaveFuzz)]      = createEngine_OctaveFuzz();
    gEngines[static_cast<int>(EngineId::FuzzFactory)]     = createEngine_FuzzFactory();
    gEngines[static_cast<int>(EngineId::WoollyBassFuzz)]  = createEngine_WoollyBassFuzz();

    // Amp+Cab, Dynamics/EQ, Filter/Wah (24..35)
    gEngines[static_cast<int>(EngineId::FenderAmp)]       = createEngine_FenderAmp();
    gEngines[static_cast<int>(EngineId::VoxAmp)]          = createEngine_VoxAmp();
    gEngines[static_cast<int>(EngineId::MarshallAmp)]     = createEngine_MarshallAmp();
    gEngines[static_cast<int>(EngineId::HighGainAmp)]     = createEngine_HighGainAmp();
    gEngines[static_cast<int>(EngineId::SansAmpBass)]     = createEngine_SansAmpBass();
    gEngines[static_cast<int>(EngineId::OtaCompressor)]   = createEngine_OtaCompressor();
    gEngines[static_cast<int>(EngineId::OpticalComp)]     = createEngine_OpticalComp();
    gEngines[static_cast<int>(EngineId::FetLimiter)]      = createEngine_FetLimiter();
    gEngines[static_cast<int>(EngineId::NoiseGate)]       = createEngine_NoiseGate();
    gEngines[static_cast<int>(EngineId::GraphicParaEq)]   = createEngine_GraphicParaEq();
    gEngines[static_cast<int>(EngineId::InductorWah)]     = createEngine_InductorWah();
    gEngines[static_cast<int>(EngineId::EnvelopeFilter)]  = createEngine_EnvelopeFilter();

    // Modulation (36..43)
    gEngines[static_cast<int>(EngineId::BbdChorus)]       = createEngine_BbdChorus();
    gEngines[static_cast<int>(EngineId::DimensionChorus)] = createEngine_DimensionChorus();
    gEngines[static_cast<int>(EngineId::AnalogFlanger)]   = createEngine_AnalogFlanger();
    gEngines[static_cast<int>(EngineId::OtaPhaser)]       = createEngine_OtaPhaser();
    gEngines[static_cast<int>(EngineId::UniVibe)]         = createEngine_UniVibe();
    gEngines[static_cast<int>(EngineId::RotarySpeaker)]   = createEngine_RotarySpeaker();
    gEngines[static_cast<int>(EngineId::Tremolo)]         = createEngine_Tremolo();
    gEngines[static_cast<int>(EngineId::PitchVibrato)]    = createEngine_PitchVibrato();

    // Delay, Reverb, Pitch/Synth, Utility (44..55)
    gEngines[static_cast<int>(EngineId::BbdDelay)]        = createEngine_BbdDelay();
    gEngines[static_cast<int>(EngineId::TapeEcho)]        = createEngine_TapeEcho();
    gEngines[static_cast<int>(EngineId::DigitalDelay)]    = createEngine_DigitalDelay();
    gEngines[static_cast<int>(EngineId::ReverseDelay)]    = createEngine_ReverseDelay();
    gEngines[static_cast<int>(EngineId::SpringReverb)]    = createEngine_SpringReverb();
    gEngines[static_cast<int>(EngineId::PlateReverb)]     = createEngine_PlateReverb();
    gEngines[static_cast<int>(EngineId::HallReverb)]      = createEngine_HallReverb();
    gEngines[static_cast<int>(EngineId::ShimmerReverb)]   = createEngine_ShimmerReverb();
    gEngines[static_cast<int>(EngineId::OctavePitch)]     = createEngine_OctavePitch();
    gEngines[static_cast<int>(EngineId::RingModCrush)]    = createEngine_RingModCrush();
    gEngines[static_cast<int>(EngineId::ChromaticTuner)]  = createEngine_ChromaticTuner();
    gEngines[static_cast<int>(EngineId::StereoLooper)]    = createEngine_StereoLooper();

    gRegistryReady = true;
}

PedalModel* getEngine(EngineId id) {
    if (!gRegistryReady) {
        initAllEngines();
    }
    int idx = static_cast<int>(id);
    if (idx < 0 || idx >= static_cast<int>(EngineId::Count)) {
        return gEngines[0];
    }
    return gEngines[idx];
}

PedalModel* getEngineByIndex(int idx) {
    if (!gRegistryReady) {
        initAllEngines();
    }
    if (idx < 0 || idx >= static_cast<int>(EngineId::Count)) {
        return nullptr;
    }
    return gEngines[idx];
}

} // namespace DspEffects
