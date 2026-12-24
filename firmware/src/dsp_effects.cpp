#include "dsp_effects.h"
#include <Arduino.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

namespace DspEffects {

static constexpr float kPi    = 3.14159265358979323846f;
static constexpr float kTwoPi = 6.28318530717958647692f;
static constexpr float kSr    = static_cast<float>(SAMPLE_RATE);

// ============================================================================
// Category Metadata Table (8 Categories with Stage-Readable Signature Colors)
// ============================================================================
static const CategoryInfo kCategories[static_cast<int>(CategoryId::Count)] = {
    { CategoryId::Distortion, "DISTORTION", "DIST", { 255,  30,  45 } }, // Crimson Red
    { CategoryId::Overdrive,  "OVERDRIVE",  "OD",   { 255, 122,   0 } }, // Warm Orange
    { CategoryId::Fuzz,       "FUZZ",       "FUZZ", { 255,   0, 170 } }, // Hot Magenta
    { CategoryId::Modulation, "MODULATION", "MOD",  {   0, 153, 255 } }, // Electric Blue
    { CategoryId::Delay,      "DELAY",      "DLY",  {   0, 230, 118 } }, // Emerald Green
    { CategoryId::Reverb,     "REVERB",     "REV",  { 157,  78, 221 } }, // Deep Violet
    { CategoryId::AmpSim,     "AMP SIM",    "AMP",  { 255, 183,   3 } }, // Warm Gold
    { CategoryId::Utility,    "UTILITY",    "UTIL", {   0, 229, 255 } }, // Ice Cyan
};

const CategoryInfo& getCategoryInfo(CategoryId id)
{
    int idx = static_cast<int>(id);
    if (idx < 0 || idx >= static_cast<int>(CategoryId::Count)) idx = 0;
    return kCategories[idx];
}

// ============================================================================
// Static PSRAM Scratch Pool (Zero Fragmentation)
// ============================================================================
static ScratchPool gScratchPool;

ScratchPool& getScratchPool() { return gScratchPool; }

bool ScratchPool::init(size_t bytes)
{
    if (base_ != nullptr) return true;
    size_t floats = bytes / sizeof(float);

#if defined(BOARD_HAS_PSRAM)
    if (psramFound()) {
        base_ = static_cast<float*>(ps_malloc(floats * sizeof(float)));
        if (base_ != nullptr) {
            inPsram_ = true;
        }
    }
#endif
    // Fallback to smaller SRAM pool if PSRAM is absent on a test board
    if (base_ == nullptr) {
        floats = 32768; // 128 KB fallback
        base_ = static_cast<float*>(malloc(floats * sizeof(float)));
        inPsram_ = false;
    }

    if (base_ != nullptr) {
        capacityFloats_ = floats;
        offsetFloats_   = 0;
        memset(base_, 0, capacityFloats_ * sizeof(float));
        return true;
    }
    return false;
}

float* ScratchPool::allocFloats(size_t count)
{
    if (base_ == nullptr || offsetFloats_ + count > capacityFloats_) {
        return nullptr;
    }
    float* ptr = base_ + offsetFloats_;
    offsetFloats_ += count;
    memset(ptr, 0, count * sizeof(float));
    return ptr;
}

// ============================================================================
// Lightweight Audio DSP Building Blocks (Inline-Friendly, Denormal-Safe)
// ============================================================================
static inline float clampf(float x, float lo, float hi)
{
    return (x < lo) ? lo : ((x > hi) ? hi : x);
}

static inline float fastTanh(float x)
{
    // Pade-like smooth saturator, rock-solid for audio clipping
    if (x < -3.0f) return -1.0f;
    if (x >  3.0f) return  1.0f;
    float x2 = x * x;
    return x * (27.0f + x2) / (27.0f + 9.0f * x2);
}

// Direct-Form-II Transposed Biquad (RBJ Audio EQ Cookbook)
struct RbjBiquad {
    float b0 = 1.0f, b1 = 0.0f, b2 = 0.0f;
    float a1 = 0.0f, a2 = 0.0f;
    float z1 = 0.0f, z2 = 0.0f;

    void reset() { z1 = z2 = 0.0f; }

    inline float process(float x) {
        float y = b0 * x + z1;
        z1 = b1 * x - a1 * y + z2;
        z2 = b2 * x - a2 * y;
        // Flush tiny denormals
        if (fabsf(z1) < 1e-18f) z1 = 0.0f;
        if (fabsf(z2) < 1e-18f) z2 = 0.0f;
        return y;
    }

    void setLowPass(float freqHz, float q) {
        freqHz = clampf(freqHz, 20.0f, 18000.0f);
        float w0 = kTwoPi * freqHz / kSr;
        float cw = cosf(w0), sw = sinf(w0);
        float alpha = sw / (2.0f * q);
        float a0 = 1.0f + alpha;
        b0 = ((1.0f - cw) * 0.5f) / a0;
        b1 = (1.0f - cw) / a0;
        b2 = b0;
        a1 = (-2.0f * cw) / a0;
        a2 = (1.0f - alpha) / a0;
    }

    void setHighPass(float freqHz, float q) {
        freqHz = clampf(freqHz, 20.0f, 18000.0f);
        float w0 = kTwoPi * freqHz / kSr;
        float cw = cosf(w0), sw = sinf(w0);
        float alpha = sw / (2.0f * q);
        float a0 = 1.0f + alpha;
        b0 = ((1.0f + cw) * 0.5f) / a0;
        b1 = -(1.0f + cw) / a0;
        b2 = b0;
        a1 = (-2.0f * cw) / a0;
        a2 = (1.0f - alpha) / a0;
    }

    void setPeaking(float freqHz, float q, float gainDb) {
        freqHz = clampf(freqHz, 40.0f, 16000.0f);
        float A  = powf(10.0f, gainDb / 40.0f);
        float w0 = kTwoPi * freqHz / kSr;
        float cw = cosf(w0), sw = sinf(w0);
        float alpha = sw / (2.0f * q);
        float a0 = 1.0f + alpha / A;
        b0 = (1.0f + alpha * A) / a0;
        b1 = (-2.0f * cw) / a0;
        b2 = (1.0f - alpha * A) / a0;
        a1 = (-2.0f * cw) / a0;
        a2 = (1.0f - alpha / A) / a0;
    }

    void setLowShelf(float freqHz, float gainDb) {
        freqHz = clampf(freqHz, 30.0f, 4000.0f);
        float A  = powf(10.0f, gainDb / 40.0f);
        float w0 = kTwoPi * freqHz / kSr;
        float cw = cosf(w0), sw = sinf(w0);
        float alpha = sw * 0.70710678f;
        float twoSqrtAAlpha = 2.0f * sqrtf(A) * alpha;
        float a0 = (A + 1.0f) + (A - 1.0f) * cw + twoSqrtAAlpha;
        b0 = (A * ((A + 1.0f) - (A - 1.0f) * cw + twoSqrtAAlpha)) / a0;
        b1 = (2.0f * A * ((A - 1.0f) - (A + 1.0f) * cw)) / a0;
        b2 = (A * ((A + 1.0f) - (A - 1.0f) * cw - twoSqrtAAlpha)) / a0;
        a1 = (-2.0f * ((A - 1.0f) + (A + 1.0f) * cw)) / a0;
        a2 = ((A + 1.0f) + (A - 1.0f) * cw - twoSqrtAAlpha) / a0;
    }

    void setHighShelf(float freqHz, float gainDb) {
        freqHz = clampf(freqHz, 500.0f, 16000.0f);
        float A  = powf(10.0f, gainDb / 40.0f);
        float w0 = kTwoPi * freqHz / kSr;
        float cw = cosf(w0), sw = sinf(w0);
        float alpha = sw * 0.70710678f;
        float twoSqrtAAlpha = 2.0f * sqrtf(A) * alpha;
        float a0 = (A + 1.0f) - (A - 1.0f) * cw + twoSqrtAAlpha;
        b0 = (A * ((A + 1.0f) + (A - 1.0f) * cw + twoSqrtAAlpha)) / a0;
        b1 = (-2.0f * A * ((A - 1.0f) + (A + 1.0f) * cw)) / a0;
        b2 = (A * ((A + 1.0f) + (A - 1.0f) * cw - twoSqrtAAlpha)) / a0;
        a1 = (2.0f * ((A - 1.0f) - (A + 1.0f) * cw)) / a0;
        a2 = ((A + 1.0f) - (A - 1.0f) * cw - twoSqrtAAlpha) / a0;
    }
};

// Simple 1-pole low-pass & DC blocker
struct OnePoleLP {
    float z = 0.0f;
    inline float process(float x, float coeff) {
        z += coeff * (x - z);
        if (fabsf(z) < 1e-18f) z = 0.0f;
        return z;
    }
    void reset() { z = 0.0f; }
};

struct DcBlocker {
    float x1 = 0.0f, y1 = 0.0f;
    inline float process(float x) {
        float y = x - x1 + 0.9965f * y1;
        x1 = x;
        y1 = (fabsf(y) < 1e-18f) ? 0.0f : y;
        return y;
    }
    void reset() { x1 = y1 = 0.0f; }
};

// ============================================================================
// PedalModel Base Implementation
// ============================================================================
PedalModel::PedalModel(int id, const char* slug, const char* displayName,
                       CategoryId category, bool supportsTrails)
    : id_(id),
      slug_(slug),
      displayName_(displayName),
      category_(category),
      supportsTrails_(supportsTrails)
{
    name = displayName;
    inputMode = IM_LR;
    for (int i = 0; i < MAX_PARAMS_PER_PEDAL; i++) {
        params_[i] = { "", "", ParamKind::Unused, 0.0f, 0.0f, 100.0f, {"", "", ""} };
        paramTargets_[i].store(0.0f, std::memory_order_relaxed);
        paramSmoothed_[i] = 0.0f;
    }
}

void PedalModel::defineContinuous(int idx, const char* pname, const char* unit,
                                  float defNorm, float dispMin, float dispMax)
{
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) return;
    params_[idx].name         = pname;
    params_[idx].unit         = unit;
    params_[idx].kind         = ParamKind::Continuous;
    params_[idx].defaultValue = clampf(defNorm, 0.0f, 1.0f);
    params_[idx].displayMin   = dispMin;
    params_[idx].displayMax   = dispMax;
    paramTargets_[idx].store(params_[idx].defaultValue, std::memory_order_relaxed);
    paramSmoothed_[idx] = params_[idx].defaultValue;
}

void PedalModel::defineToggle(int idx, const char* pname, bool defOn,
                              const char* offLabel, const char* onLabel)
{
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) return;
    params_[idx].name          = pname;
    params_[idx].unit          = "";
    params_[idx].kind          = ParamKind::Toggle;
    params_[idx].defaultValue  = defOn ? 1.0f : 0.0f;
    params_[idx].displayMin    = 0.0f;
    params_[idx].displayMax    = 1.0f;
    params_[idx].enumLabels[0] = offLabel;
    params_[idx].enumLabels[1] = onLabel;
    params_[idx].enumLabels[2] = "";
    paramTargets_[idx].store(params_[idx].defaultValue, std::memory_order_relaxed);
    paramSmoothed_[idx] = params_[idx].defaultValue;
}

void PedalModel::defineEnum3(int idx, const char* pname, int defIdx,
                             const char* l0, const char* l1, const char* l2)
{
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) return;
    if (defIdx < 0) defIdx = 0;
    if (defIdx > 2) defIdx = 2;
    params_[idx].name          = pname;
    params_[idx].unit          = "";
    params_[idx].kind          = ParamKind::Enum3;
    params_[idx].defaultValue  = static_cast<float>(defIdx) * 0.5f;
    params_[idx].displayMin    = 0.0f;
    params_[idx].displayMax    = 2.0f;
    params_[idx].enumLabels[0] = l0;
    params_[idx].enumLabels[1] = l1;
    params_[idx].enumLabels[2] = l2;
    paramTargets_[idx].store(params_[idx].defaultValue, std::memory_order_relaxed);
    paramSmoothed_[idx] = params_[idx].defaultValue;
}

int PedalModel::activeParamCount() const
{
    int c = 0;
    for (int i = 0; i < MAX_PARAMS_PER_PEDAL; i++) {
        if (params_[i].kind != ParamKind::Unused) c++;
    }
    return c;
}

void PedalModel::setParam(int idx, float normVal)
{
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) return;
    normVal = clampf(normVal, 0.0f, 1.0f);
    if (params_[idx].kind == ParamKind::Toggle) {
        normVal = (normVal >= 0.5f) ? 1.0f : 0.0f;
    } else if (params_[idx].kind == ParamKind::Enum3) {
        if (normVal < 0.25f)      normVal = 0.0f;
        else if (normVal < 0.75f) normVal = 0.5f;
        else                      normVal = 1.0f;
    }
    paramTargets_[idx].store(normVal, std::memory_order_relaxed);
}

float PedalModel::getParam(int idx) const
{
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL) return 0.0f;
    return paramTargets_[idx].load(std::memory_order_relaxed);
}

void PedalModel::resetParamsToDefaults()
{
    for (int i = 0; i < MAX_PARAMS_PER_PEDAL; i++) {
        if (params_[i].kind != ParamKind::Unused) {
            paramTargets_[i].store(params_[i].defaultValue, std::memory_order_relaxed);
            paramSmoothed_[i] = params_[i].defaultValue;
        }
    }
}

float PedalModel::smoothParam(int idx, float coeff)
{
    float target = paramTargets_[idx].load(std::memory_order_relaxed);
    paramSmoothed_[idx] += coeff * (target - paramSmoothed_[idx]);
    return paramSmoothed_[idx];
}

int PedalModel::getDiscreteParam(int idx) const
{
    float v = paramTargets_[idx].load(std::memory_order_relaxed);
    if (params_[idx].kind == ParamKind::Toggle) {
        return (v >= 0.5f) ? 1 : 0;
    }
    if (params_[idx].kind == ParamKind::Enum3) {
        if (v < 0.25f) return 0;
        if (v < 0.75f) return 1;
        return 2;
    }
    return static_cast<int>(v + 0.5f);
}

void PedalModel::formatParamValue(int idx, char* buf, size_t bufLen) const
{
    if (idx < 0 || idx >= MAX_PARAMS_PER_PEDAL || params_[idx].kind == ParamKind::Unused) {
        snprintf(buf, bufLen, "---");
        return;
    }
    const ParamDef& d = params_[idx];
    float v = getParam(idx);
    if (d.kind == ParamKind::Toggle) {
        snprintf(buf, bufLen, "%s", (v >= 0.5f) ? d.enumLabels[1] : d.enumLabels[0]);
    } else if (d.kind == ParamKind::Enum3) {
        int e = (v < 0.25f) ? 0 : ((v < 0.75f) ? 1 : 2);
        snprintf(buf, bufLen, "%s", d.enumLabels[e]);
    } else {
        float scaled = d.displayMin + v * (d.displayMax - d.displayMin);
        if (fabsf(d.displayMax - d.displayMin) <= 20.0f && strcmp(d.unit, "%") != 0) {
            snprintf(buf, bufLen, "%.1f%s", scaled, d.unit);
        } else {
            snprintf(buf, bufLen, "%d%s", static_cast<int>(roundf(scaled)), d.unit);
        }
    }
}

// ============================================================================
// MODEL 0: [DISTORTION] Scentless Rat (Grunge / LM308 Rat-Style Distortion)
// ============================================================================
class ScentlessRatPedal : public PedalModel {
public:
    ScentlessRatPedal()
        : PedalModel(0, "rat", "Scentless Rat", CategoryId::Distortion, false)
    {
        // Bank 1 (Cyan):  P1=Drive, P2=Filter, P3=Scoop, P4=Level
        defineContinuous(0, "DRIVE",  "%",  0.65f, 0.0f, 100.0f);
        defineContinuous(1, "FILTER", "%",  0.42f, 0.0f, 100.0f);
        defineContinuous(2, "SCOOP",  "%",  0.30f, 0.0f, 100.0f);
        defineContinuous(3, "LEVEL",  "%",  0.60f, 0.0f, 100.0f);
        // Bank 2 (Amber): P1=Gate, P2=Blend, P3=Diode Mode, P4=Tight HPF
        defineContinuous(4, "GATE",   "%",  0.15f, 0.0f, 100.0f);
        defineContinuous(5, "BLEND",  "%",  0.00f, 0.0f, 100.0f);
        defineEnum3(6, "DIODE", 0, "SILICON", "TURBO", "ASYM");
        defineToggle(7, "TIGHT", false, "FULL", "TIGHT");
    }

    void init() override {
        dc_.reset();
        preHpf_.setHighPass(90.0f, 0.707f);
        slewLp_.reset();
        filterLp_.reset();
        midEq_.setPeaking(750.0f, 1.1f, -3.0f);
        gate_.reset();
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        (void)inR;
        int diodeMode = getDiscreteParam(6);
        bool tight    = (getDiscreteParam(7) == 1);

        // Update filter parameters once per 32-sample block
        float scoopVal = getParam(2);
        float gateVal  = getParam(4);
        gate_.setThreshold(gateVal * 0.75f);
        if (fabsf(scoopVal - lastScoop_) > 0.01f) {
            midEq_.setPeaking(800.0f, 1.2f, -10.0f * scoopVal);
            lastScoop_ = scoopVal;
        }
        if (tight != lastTight_) {
            preHpf_.setHighPass(tight ? 220.0f : 75.0f, 0.707f);
            lastTight_ = tight;
        }

        for (int i = 0; i < n; i++) {
            float drive  = smoothParam(0);
            float filter = smoothParam(1);
            float level  = smoothParam(3);
            float blend  = smoothParam(5);

            float dry = inL[i];
            float x   = preHpf_.process(dry);
            if (gateVal > 0.02f) {
                x = gate_.process(x);
            }

            // Exponential LM308 gain stage (1.5x to 48x)
            float gain = 1.5f * powf(32.0f, drive);
            x *= gain;

            // LM308 slew-limiting warmth (~5.5 kHz soft rolloff before clipping)
            x = slewLp_.process(x, 0.45f);

            // Diode clipping topology
            float clipped = 0.0f;
            if (diodeMode == 0) {
                // Classic 1N914 hard/soft silicon clip
                clipped = clampf(x, -0.55f, 0.55f) * 0.72f + fastTanh(x * 1.4f) * 0.28f;
            } else if (diodeMode == 1) {
                // Turbo RAT LED higher-headroom clipping
                clipped = fastTanh(x * 0.65f) * 1.15f;
            } else {
                // Asymmetric germanium/silicon grunge clipping (even harmonics!)
                float pos = fastTanh(x * 1.35f);
                float neg = fastTanh(x * 0.85f);
                clipped = (x >= 0.0f) ? (pos * 0.82f) : (neg * 1.05f);
            }

            // Classic Rat reverse-sweep Filter control (dark as filter rises, 1.1kHz..10kHz)
            float cutHz = 1100.0f + (1.0f - filter) * (1.0f - filter) * 8500.0f;
            float lpCoeff = clampf(kTwoPi * cutHz / (kSr + kTwoPi * cutHz), 0.02f, 0.85f);
            float y = filterLp_.process(clipped, lpCoeff);
            y = midEq_.process(y);
            y = dc_.process(y);

            float out = (y * (1.0f - blend) + dry * blend) * (level * 1.35f);
            out = fastTanh(out);
            outL[i] = out;
            outR[i] = out;
        }
    }

private:
    DcBlocker dc_;
    RbjBiquad preHpf_;
    RbjBiquad midEq_;
    OnePoleLP slewLp_;
    OnePoleLP filterLp_;
    noiseGate gate_;
    float     lastScoop_ = -1.0f;
    bool      lastTight_ = false;
};

// ============================================================================
// MODEL 1: [DISTORTION] High-Gain Stack (Modern Metal Distortion + 3-Band EQ)
// ============================================================================
class HighGainStackPedal : public PedalModel {
public:
    HighGainStackPedal()
        : PedalModel(1, "metal", "High-Gain Stack", CategoryId::Distortion, false)
    {
        // Bank 1 (Cyan):  P1=Gain, P2=Bass, P3=Mid, P4=Level
        defineContinuous(0, "GAIN",   "%",  0.75f, 0.0f, 100.0f);
        defineContinuous(1, "BASS",   "dB", 0.58f, -10.0f, 10.0f);
        defineContinuous(2, "MID",    "dB", 0.35f, -12.0f, 12.0f);
        defineContinuous(3, "LEVEL",  "%",  0.55f, 0.0f, 100.0f);
        // Bank 2 (Amber): P1=Treble, P2=Mid Freq, P3=Gate, P4=Tight
        defineContinuous(4, "TREBLE", "dB", 0.60f, -10.0f, 10.0f);
        defineContinuous(5, "MID FRQ","Hz", 0.45f, 300.0f, 2400.0f);
        defineContinuous(6, "GATE",   "%",  0.28f, 0.0f, 100.0f);
        defineToggle(7, "TIGHT", true, "LOOSE", "TIGHT");
    }

    void init() override {
        dc_.reset();
        preHpf_.setHighPass(140.0f, 0.707f);
        lowShelf_.setLowShelf(130.0f, 0.0f);
        midPeak_.setPeaking(850.0f, 1.4f, 0.0f);
        highShelf_.setHighShelf(3200.0f, 0.0f);
        cabLp_.setLowPass(5600.0f, 0.75f);
        gate_.reset();
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        (void)inR;
        float bVal = getParam(1), mVal = getParam(2), tVal = getParam(4), mfVal = getParam(5);
        float gVal = getParam(6);
        bool tight = (getDiscreteParam(7) == 1);

        gate_.setThreshold(gVal * 0.80f);
        if (fabsf(bVal - lb_) > 0.01f) { lowShelf_.setLowShelf(130.0f, (bVal - 0.5f) * 20.0f); lb_ = bVal; }
        if (fabsf(mVal - lm_) > 0.01f || fabsf(mfVal - lmf_) > 0.01f) {
            midPeak_.setPeaking(300.0f + mfVal * 2100.0f, 1.4f, (mVal - 0.5f) * 24.0f);
            lm_ = mVal; lmf_ = mfVal;
        }
        if (fabsf(tVal - lt_) > 0.01f) { highShelf_.setHighShelf(3200.0f, (tVal - 0.5f) * 20.0f); lt_ = tVal; }
        if (tight != ltight_) { preHpf_.setHighPass(tight ? 180.0f : 65.0f, 0.707f); ltight_ = tight; }

        for (int i = 0; i < n; i++) {
            float gain  = smoothParam(0);
            float level = smoothParam(3);

            float x = preHpf_.process(inL[i]);
            if (gVal > 0.02f) x = gate_.process(x);

            // Dual cascaded high-gain saturation stages
            float g1 = 3.0f * powf(16.0f, gain);
            x = fastTanh(x * g1);
            x = fastTanh((x + 0.08f) * (2.0f + 4.0f * gain));
            x = dc_.process(x);

            // 3-band active EQ + speaker fizz filter
            x = lowShelf_.process(x);
            x = midPeak_.process(x);
            x = highShelf_.process(x);
            x = cabLp_.process(x);

            float out = fastTanh(x * level * 1.25f);
            outL[i] = out;
            outR[i] = out;
        }
    }

private:
    DcBlocker dc_;
    RbjBiquad preHpf_, lowShelf_, midPeak_, highShelf_, cabLp_;
    noiseGate gate_;
    float lb_ = -1.f, lm_ = -1.f, lmf_ = -1.f, lt_ = -1.f;
    bool  ltight_ = true;
};

// ============================================================================
// MODEL 2: [OVERDRIVE] 808 Screamer (Classic Tube Overdrive)
// ============================================================================
class ScreamerOverdrivePedal : public PedalModel {
public:
    ScreamerOverdrivePedal()
        : PedalModel(2, "808", "808 Screamer", CategoryId::Overdrive, false)
    {
        // Bank 1 (Cyan):  P1=Drive, P2=Tone, P3=Clean, P4=Level
        defineContinuous(0, "DRIVE",   "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(1, "TONE",    "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(2, "CLEAN",   "%", 0.20f, 0.0f, 100.0f);
        defineContinuous(3, "LEVEL",   "%", 0.65f, 0.0f, 100.0f);
        // Bank 2 (Amber): P1=Mid Hump, P2=Clip, P3=Fat
        defineContinuous(4, "MID HUMP","%", 0.65f, 0.0f, 100.0f);
        defineToggle(5, "CLIP", false, "SYM", "ASYM");
        defineToggle(6, "FAT",  false, "STD", "FAT");
    }

    void init() override {
        dc_.reset();
        preHpf_.setHighPass(720.0f, 0.707f);
        midHump_.setPeaking(720.0f, 0.9f, 5.0f);
        toneLp_.reset();
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        (void)inR;
        float hump = getParam(4);
        bool asym  = (getDiscreteParam(5) == 1);
        bool fat   = (getDiscreteParam(6) == 1);

        if (fat != lastFat_) {
            preHpf_.setHighPass(fat ? 240.0f : 680.0f, 0.707f);
            lastFat_ = fat;
        }
        if (fabsf(hump - lastHump_) > 0.01f) {
            midHump_.setPeaking(720.0f, 0.95f, hump * 8.0f);
            lastHump_ = hump;
        }

        for (int i = 0; i < n; i++) {
            float drive = smoothParam(0);
            float tone  = smoothParam(1);
            float clean = smoothParam(2);
            float level = smoothParam(3);

            float dry = inL[i];
            float hp  = preHpf_.process(dry);
            float g   = 2.0f + 22.0f * drive * drive;

            float wet = hp * g;
            if (!asym) {
                wet = fastTanh(wet);
            } else {
                // SD-1 style 3-diode asymmetric soft clipping
                wet = (wet >= 0.0f) ? fastTanh(wet * 1.25f) : (fastTanh(wet * 0.78f) * 1.12f);
            }
            // Iconic TS808 architecture sums clean signal back into the op-amp feedback loop
            wet = dc_.process(wet * 0.72f + dry * (0.28f + clean * 0.55f));
            wet = midHump_.process(wet);

            float cutHz = 1200.0f + tone * tone * 6800.0f;
            float lpC = clampf(kTwoPi * cutHz / (kSr + kTwoPi * cutHz), 0.03f, 0.78f);
            float out = toneLp_.process(wet, lpC) * (0.5f + level * 1.15f);
            out = fastTanh(out);
            outL[i] = out;
            outR[i] = out;
        }
    }

private:
    DcBlocker dc_;
    RbjBiquad preHpf_, midHump_;
    OnePoleLP toneLp_;
    bool      lastFat_  = false;
    float     lastHump_ = -1.0f;
};

// ============================================================================
// MODEL 3: [OVERDRIVE] Blues Breaker (Transparent Low-Gain Overdrive)
// ============================================================================
class BluesBreakerPedal : public PedalModel {
public:
    BluesBreakerPedal()
        : PedalModel(3, "blues", "Blues Breaker", CategoryId::Overdrive, false)
    {
        // Bank 1 (Cyan):  P1=Gain, P2=Tone, P3=Presence, P4=Level
        defineContinuous(0, "GAIN",  "%",  0.48f, 0.0f, 100.0f);
        defineContinuous(1, "TONE",  "%",  0.58f, 0.0f, 100.0f);
        defineContinuous(2, "PRES",  "dB", 0.55f, -6.0f, 9.0f);
        defineContinuous(3, "LEVEL", "%",  0.65f, 0.0f, 100.0f);
        // Bank 2 (Amber): P1=Bass, P2=Boost
        defineContinuous(4, "BASS",  "dB", 0.52f, -8.0f, 8.0f);
        defineToggle(5, "BOOST", false, "LOW", "HIGH");
    }

    void init() override {
        dc_.reset();
        bassShelf_.setLowShelf(160.0f, 0.0f);
        presShelf_.setHighShelf(2800.0f, 0.0f);
        toneLp_.reset();
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        (void)inR;
        bool hiGain = (getDiscreteParam(5) == 1);
        float p = getParam(2), b = getParam(4);
        if (fabsf(b - lb_) > 0.01f) { bassShelf_.setLowShelf(160.0f, (b - 0.5f) * 16.0f); lb_ = b; }
        if (fabsf(p - lp_) > 0.01f) { presShelf_.setHighShelf(2800.0f, -6.0f + p * 15.0f); lp_ = p; }

        for (int i = 0; i < n; i++) {
            float gain  = smoothParam(0);
            float tone  = smoothParam(1);
            float level = smoothParam(3);

            float x = bassShelf_.process(inL[i]);
            float drive = (hiGain ? 2.4f : 1.0f) * (1.2f + 10.0f * gain * gain);
            x *= drive;

            // Gentle soft-knee saturation preserving pick dynamics
            float s = x / (1.0f + 0.65f * fabsf(x));
            s = dc_.process(s);
            s = presShelf_.process(s);

            float cutHz = 1800.0f + tone * 7500.0f;
            float lpC = clampf(kTwoPi * cutHz / (kSr + kTwoPi * cutHz), 0.05f, 0.85f);
            float out = fastTanh(toneLp_.process(s, lpC) * (0.55f + level * 1.1f));
            outL[i] = out;
            outR[i] = out;
        }
    }

private:
    DcBlocker dc_;
    RbjBiquad bassShelf_, presShelf_;
    OnePoleLP toneLp_;
    float lb_ = -1.f, lp_ = -1.f;
};

// ============================================================================
// MODEL 4: [FUZZ] Op-Amp Muff (Big Muff Pi + Octave-Up Mode)
// ============================================================================
class OpAmpMuffPedal : public PedalModel {
public:
    OpAmpMuffPedal()
        : PedalModel(4, "muff", "Op-Amp Muff", CategoryId::Fuzz, false)
    {
        // Bank 1 (Cyan):  P1=Sustain, P2=Tone, P3=Mid, P4=Level
        defineContinuous(0, "SUSTAIN", "%",  0.72f, 0.0f, 100.0f);
        defineContinuous(1, "TONE",    "%",  0.50f, 0.0f, 100.0f);
        defineContinuous(2, "MID",     "dB", 0.35f, -10.0f, 6.0f);
        defineContinuous(3, "LEVEL",   "%",  0.62f, 0.0f, 100.0f);
        // Bank 2 (Amber): P1=Sag/Gate, P2=Tone Bypass, P3=Octave
        defineContinuous(4, "SAG/GATE","%",  0.12f, 0.0f, 100.0f);
        defineToggle(5, "TONE BYP", false, "STACK", "BYPASS");
        defineToggle(6, "OCTAVE",   false, "OFF",   "OCT+");
    }

    void init() override {
        dc1_.reset();
        dc2_.reset();
        muffTone_.reset();
        midEq_.setPeaking(1000.0f, 1.0f, -4.0f);
        postLp_.reset();
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        (void)inR;
        bool toneByp = (getDiscreteParam(5) == 1);
        bool octave  = (getDiscreteParam(6) == 1);
        float midVal = getParam(2);
        if (fabsf(midVal - lastMid_) > 0.01f) {
            midEq_.setPeaking(1000.0f, 1.0f, -10.0f + midVal * 16.0f);
            lastMid_ = midVal;
        }

        for (int i = 0; i < n; i++) {
            float sust  = smoothParam(0);
            float tone  = smoothParam(1);
            float level = smoothParam(3);
            float sag   = smoothParam(4);

            float x = inL[i];
            // Optional dying-battery voltage sag / Velcro gate
            if (sag > 0.02f) {
                float thresh = sag * 0.035f;
                if (fabsf(x) < thresh) x = 0.0f;
            }

            // Stage 1: High-gain fuzz sustain
            float g1 = 4.0f * powf(24.0f, sust);
            x = fastTanh(x * g1);

            // Optional Octavia-style full-wave octave-up rectifier
            if (octave) {
                x = dc1_.process(fabsf(x) * 1.4f);
            }

            // Stage 2: Second Big Muff clipping stage
            x = fastTanh(x * 3.8f);
            x = dc2_.process(x);

            // Authentic Big Muff passive RC mid-scoop tone stack (Blackstomp simpleTone!)
            if (!toneByp) {
                muffTone_.setTone(tone);
                x = muffTone_.process(x) * 1.65f;
                x = midEq_.process(x);
            }

            x = postLp_.process(x, 0.55f);
            float out = fastTanh(x * (level * 1.25f));
            outL[i] = out;
            outR[i] = out;
        }
    }

private:
    DcBlocker  dc1_, dc2_;
    simpleTone muffTone_;
    RbjBiquad  midEq_;
    OnePoleLP  postLp_;
    float      lastMid_ = -1.0f;
};

// ============================================================================
// MODEL 5: [MODULATION] Analog Chorus (Dual-BBD Stereo Chorus / Vibrato)
// ============================================================================
class AnalogChorusPedal : public PedalModel {
public:
    AnalogChorusPedal()
        : PedalModel(5, "chorus", "Analog Chorus", CategoryId::Modulation, false)
    {
        // Bank 1 (Cyan):  P1=Rate, P2=Depth, P3=Tone, P4=Mix
        defineContinuous(0, "RATE",   "Hz", 0.30f, 0.15f, 6.5f);
        defineContinuous(1, "DEPTH",  "%",  0.55f, 0.0f,  100.0f);
        defineContinuous(2, "TONE",   "%",  0.68f, 0.0f,  100.0f);
        defineContinuous(3, "MIX",    "%",  0.50f, 0.0f,  100.0f);
        // Bank 2 (Amber): P1=Spread, P2=Mode, P3=Voice
        defineContinuous(4, "SPREAD", "%",  0.80f, 0.0f,  100.0f);
        defineToggle(5, "MODE",  false, "CHORUS", "VIB");
        defineToggle(6, "VOICE", true,  "SINGLE", "DUAL");
    }

    void init() override {
        // 40 ms stereo delay lines from PSRAM scratch pool (~1768 floats each)
        constexpr int kBufSamples = 2048;
        float* bufL = getScratchPool().allocFloats(kBufSamples);
        float* bufR = getScratchPool().allocFloats(kBufSamples);
        if (bufL) delayL_.initExternal(bufL, kBufSamples); else delayL_.init(40.0f);
        if (bufR) delayR_.initExternal(bufR, kBufSamples); else delayR_.init(40.0f);
        lfo_.setWaveTable(sin_table);
        lfo_.setFrequency(1.2f);
        bbdLpL_.reset();
        bbdLpR_.reset();
    }

    void onTapTempo(float intervalMs) override {
        if (intervalMs > 150.0f && intervalMs < 4000.0f) {
            float hz = 1000.0f / intervalMs;
            setParam(0, clampf((hz - 0.15f) / (6.5f - 0.15f), 0.0f, 1.0f));
        }
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        (void)inR;
        bool vibrato = (getDiscreteParam(5) == 1);
        bool dual    = (getDiscreteParam(6) == 1);

        for (int i = 0; i < n; i++) {
            float rate   = smoothParam(0);
            float depth  = smoothParam(1);
            float tone   = smoothParam(2);
            float mix    = smoothParam(3);
            float spread = smoothParam(4);

            float lfoHz = 0.15f + rate * rate * 6.35f;
            lfo_.setFrequency(lfoHz);
            lfo_.update();

            float dry = inL[i];
            delayL_.write(dry);
            delayR_.write(dry);

            float mod1 = lfo_.getOutput(0.0f);             // [-1, +1]
            float mod2 = lfo_.getOutput(64.0f + spread * 64.0f); // 90..180 deg quadrature

            float d1Ms = 9.0f + depth * 7.5f * mod1;
            float d2Ms = 11.5f + depth * 7.5f * mod2;

            float wetL = delayL_.read(d1Ms);
            float wetR = delayR_.read(d2Ms);
            if (dual) {
                float mod3 = lfo_.getOutput(170.0f);
                wetL = 0.65f * wetL + 0.35f * delayL_.read(16.0f + depth * 5.0f * mod3);
                wetR = 0.65f * wetR + 0.35f * delayR_.read(14.0f - depth * 5.0f * mod3);
            }

            // Warm BBD anti-aliasing low-pass filter
            float lpC = 0.12f + tone * 0.65f;
            wetL = bbdLpL_.process(wetL, lpC);
            wetR = bbdLpR_.process(wetR, lpC);

            if (vibrato) {
                outL[i] = wetL;
                outR[i] = wetR;
            } else {
                outL[i] = dry * (1.0f - mix * 0.5f) + wetL * mix;
                outR[i] = dry * (1.0f - mix * 0.5f) + wetR * mix;
            }
        }
    }

private:
    fractionalDelay delayL_, delayR_;
    oscillator      lfo_;
    OnePoleLP       bbdLpL_, bbdLpR_;
};

// ============================================================================
// MODEL 6: [MODULATION] Optical Tremolo (Amplitude & Harmonic Split-Band Trem)
// ============================================================================
class OpticalTremoloPedal : public PedalModel {
public:
    OpticalTremoloPedal()
        : PedalModel(6, "trem", "Optical Tremolo", CategoryId::Modulation, false)
    {
        // Bank 1 (Cyan):  P1=Rate, P2=Depth, P3=Bias, P4=Level
        defineContinuous(0, "RATE",  "Hz", 0.38f, 0.5f, 12.0f);
        defineContinuous(1, "DEPTH", "%",  0.70f, 0.0f, 100.0f);
        defineContinuous(2, "BIAS",  "%",  0.50f, 0.0f, 100.0f);
        defineContinuous(3, "LEVEL", "%",  0.60f, 0.0f, 100.0f);
        // Bank 2 (Amber): P1=Wave, P2=Mode
        defineEnum3(4, "WAVE", 0, "SINE", "TRI", "CHOP");
        defineToggle(5, "MODE", false, "OPTICAL", "HARMONIC");
    }

    void init() override {
        phase_ = 0.0f;
        lowBand_.setLowPass(550.0f, 0.707f);
        highBand_.setHighPass(550.0f, 0.707f);
    }

    void onTapTempo(float intervalMs) override {
        if (intervalMs > 85.0f && intervalMs < 2000.0f) {
            float hz = 1000.0f / intervalMs;
            setParam(0, clampf((hz - 0.5f) / (12.0f - 0.5f), 0.0f, 1.0f));
        }
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        (void)inR;
        int  wave = getDiscreteParam(4);
        bool harm = (getDiscreteParam(5) == 1);

        for (int i = 0; i < n; i++) {
            float rate  = smoothParam(0);
            float depth = smoothParam(1);
            float bias  = smoothParam(2);
            float level = smoothParam(3);

            float hz = 0.5f + rate * rate * 11.5f;
            phase_ += hz / kSr;
            if (phase_ >= 1.0f) phase_ -= 1.0f;

            // Compute unipolar [0..1] LFO
            float lfo = 0.0f;
            if (wave == 0) {
                lfo = 0.5f * (1.0f + sinf(kTwoPi * phase_));
            } else if (wave == 1) {
                lfo = (phase_ < 0.5f) ? (phase_ * 2.0f) : (2.0f - phase_ * 2.0f);
            } else {
                // Soft-edged helicopter chop
                float s = sinf(kTwoPi * phase_);
                lfo = 0.5f * (1.0f + fastTanh(s * 6.0f));
            }
            // Optical photocell bias curve
            lfo = powf(clampf(lfo, 0.0f, 1.0f), 0.5f + (1.0f - bias) * 1.4f);

            float x = inL[i];
            float y = 0.0f;
            if (!harm) {
                float modGain = (1.0f - depth) + depth * lfo;
                y = x * modGain;
            } else {
                // Classic Brownface Harmonic Tremolo: low & high bands modulated out-of-phase!
                float lo = lowBand_.process(x);
                float hi = highBand_.process(x);
                float gLo = (1.0f - depth) + depth * lfo;
                float gHi = (1.0f - depth) + depth * (1.0f - lfo);
                y = lo * gLo + hi * gHi;
            }

            float out = y * (0.65f + level * 0.85f);
            outL[i] = out;
            outR[i] = out;
        }
    }

private:
    float     phase_ = 0.0f;
    RbjBiquad lowBand_, highBand_;
};

// ============================================================================
// MODEL 7: [DELAY] Tape Echo (RE-201 Space Echo w/ PSRAM + Trails Soft-Bypass)
// ============================================================================
class TapeEchoPedal : public PedalModel {
public:
    TapeEchoPedal()
        : PedalModel(7, "tape", "Tape Echo", CategoryId::Delay, true) // Trails!
    {
        // Bank 1 (Cyan):  P1=Time, P2=Feedback, P3=Tape Age, P4=Mix
        defineContinuous(0, "TIME",  "ms", 0.32f, 40.0f, 1150.0f);
        defineContinuous(1, "FDBK",  "%",  0.48f, 0.0f,  95.0f);
        defineContinuous(2, "AGE",   "%",  0.45f, 0.0f,  100.0f);
        defineContinuous(3, "MIX",   "%",  0.42f, 0.0f,  100.0f);
        // Bank 2 (Amber): P1=Wow, P2=Stereo, P3=Tape Sat
        defineContinuous(4, "WOW",   "%",  0.25f, 0.0f,  100.0f);
        defineToggle(5, "STEREO", true,  "MONO",  "PINGPONG");
        defineToggle(6, "TAPE",   true,  "CLEAN", "WARM");
    }

    void init() override {
        // 1200 ms stereo delay buffers in PSRAM (~52,922 floats each -> ~423 KB total)
        constexpr int kDelaySamples = 53248;
        float* bufL = getScratchPool().allocFloats(kDelaySamples);
        float* bufR = getScratchPool().allocFloats(kDelaySamples);
        if (bufL) delayL_.initExternal(bufL, kDelaySamples); else delayL_.init(400.0f);
        if (bufR) delayR_.initExternal(bufR, kDelaySamples); else delayR_.init(400.0f);
        wowOsc_.setWaveTable(sin_table);
        wowOsc_.setFrequency(0.85f);
        lpL_.reset();
        lpR_.reset();
        hpL_.setCutOff(110.0f);
        hpR_.setCutOff(110.0f);
    }

    void onTapTempo(float intervalMs) override {
        float clamped = clampf(intervalMs, 40.0f, 1150.0f);
        setParam(0, (clamped - 40.0f) / (1150.0f - 40.0f));
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        (void)inR;
        bool pingPong = (getDiscreteParam(5) == 1);
        bool warmTape = (getDiscreteParam(6) == 1);

        for (int i = 0; i < n; i++) {
            // Very slow smoothing on delay time simulates authentic tape motor inertia!
            float timeN = smoothParam(0, 0.0005f);
            float fdbk  = smoothParam(1) * 0.92f;
            float age   = smoothParam(2);
            float mix   = smoothParam(3);
            float wow   = smoothParam(4);

            wowOsc_.update();
            float wowMs = wow * 2.8f * wowOsc_.getOutput();

            float baseMs = 40.0f + timeN * 1110.0f;
            float maxMs  = delayL_.getMaxDelayMs() - 6.0f;
            float tL = clampf(baseMs + wowMs, 10.0f, maxMs);
            float tR = clampf((pingPong ? baseMs * 0.75f : baseMs) - wowMs * 0.7f, 10.0f, maxMs);

            float tapL = delayL_.read(tL);
            float tapR = delayR_.read(tR);

            // Tape head frequency loss (low-pass + low-end rolloff per repeat)
            float lpCoeff = 0.55f - age * 0.43f;
            tapL = hpL_.process(lpL_.process(tapL, lpCoeff));
            tapR = hpR_.process(lpR_.process(tapR, lpCoeff));

            float dry = inL[i];
            float fbL = pingPong ? (dry + tapR * fdbk) : (dry + tapL * fdbk);
            float fbR = pingPong ? (tapL * fdbk)       : (dry + tapR * fdbk);

            if (warmTape) {
                fbL = fastTanh(fbL * 1.15f);
                fbR = fastTanh(fbR * 1.15f);
            } else {
                fbL = clampf(fbL, -1.0f, 1.0f);
                fbR = clampf(fbR, -1.0f, 1.0f);
            }

            delayL_.write(fbL);
            delayR_.write(fbR);

            outL[i] = dry * (1.0f - mix * 0.35f) + tapL * mix;
            outR[i] = dry * (1.0f - mix * 0.35f) + tapR * mix;
        }
    }

private:
    fractionalDelay delayL_, delayR_;
    oscillator      wowOsc_;
    OnePoleLP       lpL_, lpR_;
    rcHiPass        hpL_, hpR_;
};

// ============================================================================
// MODEL 8: [REVERB] Hall Reverb (4-Ch Hadamard FDN + All-Pass Diffusers, Trails)
// ============================================================================
class HallReverbPedal : public PedalModel {
public:
    HallReverbPedal()
        : PedalModel(8, "hall", "Hall Reverb", CategoryId::Reverb, true) // Trails!
    {
        // Bank 1 (Cyan):  P1=Decay, P2=Tone, P3=Size, P4=Mix
        defineContinuous(0, "DECAY",  "%",  0.65f, 0.0f, 100.0f);
        defineContinuous(1, "TONE",   "%",  0.58f, 0.0f, 100.0f);
        defineContinuous(2, "SIZE",   "%",  0.65f, 0.0f, 100.0f);
        defineContinuous(3, "MIX",    "%",  0.38f, 0.0f, 100.0f);
        // Bank 2 (Amber): P1=Pre-Delay, P2=Mod, P3=Bloom
        defineContinuous(4, "PREDLY", "ms", 0.18f, 0.0f, 120.0f);
        defineContinuous(5, "MOD",    "%",  0.30f, 0.0f, 100.0f);
        defineToggle(6, "BLOOM", false, "HALL", "CATHEDRAL");
    }

    void init() override {
        // Pre-delay (125 ms -> 5632 floats)
        float* preBuf = getScratchPool().allocFloats(5632);
        if (preBuf) preDelay_.initExternal(preBuf, 5632); else preDelay_.init(125.0f);

        // 2 input Schroeder all-pass diffusers
        static const int kApLens[2] = { 227, 563 };
        for (int a = 0; a < 2; a++) {
            apLen_[a] = kApLens[a];
            apBuf_[a] = getScratchPool().allocFloats(apLen_[a]);
            apIdx_[a] = 0;
        }

        // 4 mutually prime FDN tank delay lines (scaled by Size parameter)
        static const int kTankMax[4] = { 2903, 3499, 4127, 4789 };
        for (int c = 0; c < 4; c++) {
            float* buf = getScratchPool().allocFloats(kTankMax[c] + 32);
            if (buf) tank_[c].initExternal(buf, kTankMax[c] + 32);
            else     tank_[c].init(static_cast<float>(kTankMax[c]) / 44.1f + 2.0f);
            damp_[c].reset();
            baseLens_[c] = static_cast<float>(kTankMax[c] - 48);
        }
        modOsc_.setWaveTable(sin_table);
        modOsc_.setFrequency(0.65f);
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        (void)inR;
        bool cathedral = (getDiscreteParam(6) == 1);

        for (int i = 0; i < n; i++) {
            float decayN  = smoothParam(0);
            float tone    = smoothParam(1);
            float size    = 0.45f + smoothParam(2) * 0.55f;
            float mix     = smoothParam(3);
            float preMs   = smoothParam(4) * 115.0f;
            float modAmt  = smoothParam(5);

            modOsc_.update();

            float dry = inL[i];
            preDelay_.write(dry);
            float x = (preMs > 0.5f) ? preDelay_.read(preMs) : dry;

            // 2 cascaded all-pass diffusers for lush echo density
            for (int a = 0; a < 2; a++) {
                if (apBuf_[a] != nullptr) {
                    float bufOut = apBuf_[a][apIdx_[a]];
                    float g = 0.52f;
                    float y = -g * x + bufOut;
                    apBuf_[a][apIdx_[a]] = x + g * bufOut;
                    if (++apIdx_[a] >= apLen_[a]) apIdx_[a] = 0;
                    x = y;
                }
            }

            // Read 4 modulated FDN delay lines
            float d[4];
            static const float kPhaseOff[4] = { 0.0f, 64.0f, 128.0f, 192.0f };
            float lpC = 0.08f + tone * 0.58f;
            for (int c = 0; c < 4; c++) {
                float modSamps = modAmt * 14.0f * modOsc_.getOutput(kPhaseOff[c]);
                float readSamps = clampf(baseLens_[c] * size + modSamps, 64.0f, baseLens_[c]);
                d[c] = damp_[c].process(tank_[c].readSamples(readSamps), lpC);
            }

            // Orthogonal 4x4 Hadamard feedback mixing matrix (unitary: 0.5 * H4)
            float h0 = 0.5f * ( d[0] + d[1] + d[2] + d[3]);
            float h1 = 0.5f * ( d[0] - d[1] + d[2] - d[3]);
            float h2 = 0.5f * ( d[0] + d[1] - d[2] - d[3]);
            float h3 = 0.5f * ( d[0] - d[1] - d[2] + d[3]);

            float fb = cathedral ? (0.65f + decayN * 0.31f) : (0.35f + decayN * 0.56f);
            float inj = x * 0.35f;
            tank_[0].write(clampf(inj + h0 * fb, -1.5f, 1.5f));
            tank_[1].write(clampf(inj + h1 * fb, -1.5f, 1.5f));
            tank_[2].write(clampf(-inj + h2 * fb, -1.5f, 1.5f));
            tank_[3].write(clampf(-inj + h3 * fb, -1.5f, 1.5f));

            float wetL = 0.45f * (d[0] + d[2] - d[1] * 0.5f);
            float wetR = 0.45f * (d[1] + d[3] - d[0] * 0.5f);

            outL[i] = dry * (1.0f - mix * 0.45f) + wetL * mix;
            outR[i] = dry * (1.0f - mix * 0.45f) + wetR * mix;
        }
    }

private:
    fractionalDelay preDelay_;
    fractionalDelay tank_[4];
    OnePoleLP       damp_[4];
    float           baseLens_[4] = {2000.f, 2500.f, 3000.f, 3500.f};
    float*          apBuf_[2]    = {nullptr, nullptr};
    int             apLen_[2]    = {0, 0};
    int             apIdx_[2]    = {0, 0};
    oscillator      modOsc_;
};

// ============================================================================
// MODEL 9: [AMP SIM] Twin Amp + Cab (12AX7 Tube Preamp + TMB + 4x12 Cab Sim)
// ============================================================================
class TwinAmpSimPedal : public PedalModel {
public:
    TwinAmpSimPedal()
        : PedalModel(9, "amp", "Twin Amp + Cab", CategoryId::AmpSim, false)
    {
        // Bank 1 (Cyan):  P1=Gain, P2=Bass, P3=Mid, P4=Treble
        defineContinuous(0, "GAIN",   "%",  0.42f, 0.0f, 100.0f);
        defineContinuous(1, "BASS",   "dB", 0.55f, -10.0f, 10.0f);
        defineContinuous(2, "MID",    "dB", 0.45f, -10.0f, 10.0f);
        defineContinuous(3, "TREBLE", "dB", 0.60f, -10.0f, 10.0f);
        // Bank 2 (Amber): P1=Master, P2=Presence, P3=Cab Sim, P4=Bright
        defineContinuous(4, "MASTER", "%",  0.65f, 0.0f, 100.0f);
        defineContinuous(5, "PRES",   "dB", 0.55f, -6.0f, 9.0f);
        defineToggle(6, "CAB SIM", true,  "OFF", "4x12");
        defineToggle(7, "BRIGHT",  false, "NORM", "BRT");
    }

    void init() override {
        dc_.reset();
        bass_.setLowShelf(115.0f, 0.0f);
        mid_.setPeaking(580.0f, 0.85f, 0.0f);
        treble_.setHighShelf(2400.0f, 0.0f);
        bright_.setHighShelf(3600.0f, 5.5f);
        pres_.setHighShelf(4200.0f, 0.0f);

        // Multi-stage 4x12 guitar speaker cabinet voicing (85 Hz HPF + 115 Hz cab thump + 4.4 kHz speaker rolloff)
        cabHp_.setHighPass(82.0f, 0.85f);
        cabRes_.setPeaking(115.0f, 2.2f, 3.8f);
        cabScoop_.setPeaking(2100.0f, 1.5f, 2.2f);
        cabLp1_.setLowPass(4400.0f, 0.85f);
        cabLp2_.setLowPass(5200.0f, 0.707f);
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        (void)inR;
        bool cabOn  = (getDiscreteParam(6) == 1);
        bool bright = (getDiscreteParam(7) == 1);
        float b = getParam(1), m = getParam(2), t = getParam(3), p = getParam(5);

        if (fabsf(b - lb_) > 0.01f) { bass_.setLowShelf(115.0f, (b - 0.5f) * 20.0f); lb_ = b; }
        if (fabsf(m - lm_) > 0.01f) { mid_.setPeaking(580.0f, 0.85f, (m - 0.5f) * 20.0f); lm_ = m; }
        if (fabsf(t - lt_) > 0.01f) { treble_.setHighShelf(2400.0f, (t - 0.5f) * 20.0f); lt_ = t; }
        if (fabsf(p - lp_) > 0.01f) { pres_.setHighShelf(4200.0f, -6.0f + p * 15.0f); lp_ = p; }

        for (int i = 0; i < n; i++) {
            float gain   = smoothParam(0);
            float master = smoothParam(4);

            float x = inL[i];
            if (bright) x = bright_.process(x);

            // 12AX7 asymmetric tube preamp triode modeling
            float preGain = 1.2f * powf(14.0f, gain);
            float v = x * preGain + 0.12f; // Cathode bias shift -> warm 2nd harmonic
            v = fastTanh(v) - 0.119f;
            v = dc_.process(v);

            // TMB Tone Stack
            v = bass_.process(v);
            v = mid_.process(v);
            v = treble_.process(v);

            // 6L6 Power-amp soft saturation + Presence
            v = fastTanh(v * (0.8f + master * 1.4f));
            v = pres_.process(v);

            // 4x12 Cabinet Simulation
            if (cabOn) {
                v = cabHp_.process(v);
                v = cabRes_.process(v);
                v = cabScoop_.process(v);
                v = cabLp1_.process(v);
                v = cabLp2_.process(v);
            }

            float out = fastTanh(v * 0.95f);
            outL[i] = out;
            outR[i] = out;
        }
    }

private:
    DcBlocker dc_;
    RbjBiquad bass_, mid_, treble_, bright_, pres_;
    RbjBiquad cabHp_, cabRes_, cabScoop_, cabLp1_, cabLp2_;
    float lb_ = -1.f, lm_ = -1.f, lt_ = -1.f, lp_ = -1.f;
};

// ============================================================================
// MODEL 10: [UTILITY] Clean Boost + 3-Band EQ + Noise Gate + Pitch Tuner
// ============================================================================
class UtilityBoostTunerPedal : public PedalModel {
public:
    UtilityBoostTunerPedal()
        : PedalModel(UTILITY_PEDAL_ID, "utility", "Boost+Gate/Tune", CategoryId::Utility, false)
    {
        // Bank 1 (Cyan):  P1=Boost, P2=Bass, P3=Mid, P4=Treble
        defineContinuous(0, "BOOST", "dB", 0.50f, -12.0f, 18.0f);
        defineContinuous(1, "BASS",  "dB", 0.50f, -12.0f, 12.0f);
        defineContinuous(2, "MID",   "dB", 0.50f, -12.0f, 12.0f);
        defineContinuous(3, "TREBLE","dB", 0.50f, -12.0f, 12.0f);
        // Bank 2 (Amber): P1=Gate, P2=In Pad, P3=Tuner
        defineContinuous(4, "GATE",  "%",  0.10f, 0.0f,   100.0f);
        defineEnum3(UTILITY_PARAM_IN_PAD, "IN PAD", 1, "0dB HI", "+6dB", "+12dB");
        defineToggle(6, "TUNER", false, "OFF", "MUTE");
    }

    void init() override {
        bass_.setLowShelf(140.0f, 0.0f);
        mid_.setPeaking(900.0f, 1.0f, 0.0f);
        treble_.setHighShelf(3000.0f, 0.0f);
        tunerLp_.setLowPass(900.0f, 0.707f);
        gate_.reset();
        tunerPos_ = 0;
        tunerHz_.store(0.0f, std::memory_order_relaxed);
    }

    bool getTunerData(TunerData& out) const override {
        if (getDiscreteParam(6) == 0) {
            out.valid = false;
            return false;
        }
        float hz = tunerHz_.load(std::memory_order_relaxed);
        if (hz < 55.0f || hz > 1200.0f) {
            out.freqHz = 0.0f;
            out.cents  = 0.0f;
            strcpy(out.noteName, "---");
            out.valid = true;
            return true;
        }
        static const char* kNotes[12] = {
            "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"
        };
        float midi = 69.0f + 12.0f * log2f(hz / 440.0f);
        int nearest = static_cast<int>(roundf(midi));
        out.freqHz = hz;
        out.cents  = (midi - static_cast<float>(nearest)) * 100.0f;
        int noteIdx = ((nearest % 12) + 12) % 12;
        int octave  = (nearest / 12) - 1;
        if (octave < 0) octave = 0;
        if (octave > 9) octave = 9;
        snprintf(out.noteName, sizeof(out.noteName), "%s%d", kNotes[noteIdx], octave);
        out.valid = true;
        return true;
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        (void)inR;
        float b = getParam(1), m = getParam(2), t = getParam(3), g = getParam(4);
        bool tunerOn = (getDiscreteParam(6) == 1);

        gate_.setThreshold(g * 0.85f);
        if (fabsf(b - lb_) > 0.01f) { bass_.setLowShelf(140.0f, (b - 0.5f) * 24.0f); lb_ = b; }
        if (fabsf(m - lm_) > 0.01f) { mid_.setPeaking(900.0f, 1.0f, (m - 0.5f) * 24.0f); lm_ = m; }
        if (fabsf(t - lt_) > 0.01f) { treble_.setHighShelf(3000.0f, (t - 0.5f) * 24.0f); lt_ = t; }

        for (int i = 0; i < n; i++) {
            float boostN = smoothParam(0);
            float x = inL[i];

            // Zero-crossing + hysteresis pitch estimator when Tuner Mode is enabled (muted output)
            if (tunerOn) {
                float flt = tunerLp_.process(x);
                tunerRms_ = tunerRms_ * 0.995f + flt * flt * 0.005f;
                tunerSamplesSinceCross_++;
                if (!tunerHigh_ && flt > 0.008f) {
                    tunerHigh_ = true;
                    if (tunerSamplesSinceCross_ > 40 && tunerSamplesSinceCross_ < 800 && tunerRms_ > 0.00004f) {
                        float estHz = kSr / static_cast<float>(tunerSamplesSinceCross_);
                        float prev  = tunerHz_.load(std::memory_order_relaxed);
                        if (prev < 50.0f) prev = estHz;
                        tunerHz_.store(prev * 0.82f + estHz * 0.18f, std::memory_order_relaxed);
                    }
                    tunerSamplesSinceCross_ = 0;
                } else if (tunerHigh_ && flt < -0.008f) {
                    tunerHigh_ = false;
                }
                if (tunerRms_ < 0.00002f) {
                    tunerHz_.store(0.0f, std::memory_order_relaxed);
                }
                outL[i] = 0.0f;
                outR[i] = 0.0f;
                continue;
            }

            if (g > 0.02f) x = gate_.process(x);
            x = bass_.process(x);
            x = mid_.process(x);
            x = treble_.process(x);

            float boostDb = -12.0f + boostN * 30.0f;
            float linGain = powf(10.0f, boostDb / 20.0f);
            float out = fastTanh(x * linGain);
            outL[i] = out;
            outR[i] = out;
        }
    }

private:
    RbjBiquad bass_, mid_, treble_, tunerLp_;
    noiseGate gate_;
    float lb_ = -1.f, lm_ = -1.f, lt_ = -1.f;
    int   tunerPos_ = 0;
    int   tunerSamplesSinceCross_ = 0;
    bool  tunerHigh_ = false;
    float tunerRms_ = 0.0f;
    std::atomic<float> tunerHz_{0.0f};
};

// ============================================================================
// Static Pedal Model Instances & Registry
// ============================================================================
static ScentlessRatPedal      gPedalRat;
static HighGainStackPedal     gPedalMetal;
static ScreamerOverdrivePedal gPedal808;
static BluesBreakerPedal      gPedalBlues;
static OpAmpMuffPedal         gPedalMuff;
static AnalogChorusPedal      gPedalChorus;
static OpticalTremoloPedal    gPedalTrem;
static TapeEchoPedal          gPedalTape;
static HallReverbPedal        gPedalHall;
static TwinAmpSimPedal        gPedalAmp;
static UtilityBoostTunerPedal gPedalUtil;

static PedalModel* const kAllPedals[] = {
    &gPedalRat,
    &gPedalMetal,
    &gPedal808,
    &gPedalBlues,
    &gPedalMuff,
    &gPedalChorus,
    &gPedalTrem,
    &gPedalTape,
    &gPedalHall,
    &gPedalAmp,
    &gPedalUtil,
};

static constexpr int kPedalCount = sizeof(kAllPedals) / sizeof(kAllPedals[0]);

void initAllPedals()
{
    gScratchPool.init(BoardConfig::DSP_PSRAM_POOL_BYTES);
    for (int i = 0; i < kPedalCount; i++) {
        kAllPedals[i]->init();
    }
}

int getPedalCount()
{
    return kPedalCount;
}

PedalModel* getPedalById(int id)
{
    if (id < 0 || id >= kPedalCount) return nullptr;
    return kAllPedals[id];
}

PedalModel* getPedalBySlug(const char* slug)
{
    if (slug == nullptr) return nullptr;
    for (int i = 0; i < kPedalCount; i++) {
        if (strcasecmp(kAllPedals[i]->slug(), slug) == 0) {
            return kAllPedals[i];
        }
    }
    return nullptr;
}

int getPedalsInCategory(CategoryId cat, int* outIds, int maxOut)
{
    int count = 0;
    for (int i = 0; i < kPedalCount && count < maxOut; i++) {
        if (kAllPedals[i]->category() == cat) {
            outIds[count++] = kAllPedals[i]->id();
        }
    }
    return count;
}

} // namespace DspEffects
