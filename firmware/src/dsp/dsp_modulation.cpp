// ============================================================================
// Scentless Apprentice V3 — White-Box Modulation DSP Engines (EngineId 36..43)
// All delay/BBD buffers allocated from shared 2 MB PSRAM ScratchPool in init().
// Zero heap allocation in process(); denormal & NaN safe; tap-tempo enabled.
// ============================================================================

#include "dsp_effects.h"
#include "dsp_engines_internal.h"
#include "dsp_primitives.h"

#include <math.h>

namespace DspEffects {

using namespace DspPrim;

namespace {

static inline float triWave(float phase01) {
    float p = phase01 - floorf(phase01);
    return (p < 0.5f) ? (4.0f * p - 1.0f) : (3.0f - 4.0f * p);
}

static inline float sinWave(float phase01) {
    return sinf(kTwoPi * phase01);
}

static inline float allpassCoeffFromHz(float fcHz, float fs = kFs) {
    fcHz = saClampf(fcHz, 30.0f, fs * 0.42f);
    float t = tanf(kPi * fcHz / fs);
    return (t - 1.0f) / (t + 1.0f);
}

// ============================================================================
// 36. BBD CHORUS (Boss CE-1 / CE-2 / EHX Small Clone / Walrus Julia)
// ============================================================================
class BbdChorusEngine : public PedalModel {
public:
    BbdChorusEngine()
        : PedalModel(EngineId::BbdChorus, "bbd_chorus", "Analog BBD Chorus",
                     CategoryId::Modulation, false) {
        defineContinuous(0, "RATE",   "Hz", 0.18f, 0.08f, 6.0f);
        defineContinuous(1, "DEPTH",  "%",  0.55f, 0.0f,  100.0f);
        defineContinuous(2, "LAG",    "%",  0.35f, 0.0f,  100.0f);
        defineContinuous(3, "MIX",    "%",  0.50f, 0.0f,  100.0f);
        defineEnum3     (4, "VOICE",  0,    "CE-2", "CE-1", "CLONE");
        defineContinuous(5, "TONE",   "%",  0.60f, 0.0f,  100.0f);
        defineToggle    (6, "WAVE",   false, "TRI", "SINE");
        defineContinuous(7, "STEREO", "%",  0.80f, 0.0f,  100.0f);
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        constexpr int kCap = 2048; // ~46 ms per stereo BBD voice
        bbdL_.init(pool.allocWorkspaceFloats(kCap), kCap);
        bbdR_.init(pool.allocWorkspaceFloats(kCap), kCap);
        preampL_.reset();
        preampR_.reset();
        dcL_.reset();
        dcR_.reset();
        phase_ = 0.0f;
    }

    void onTapTempo(float intervalMs) override {
        if (intervalMs < 160.0f || intervalMs > 12500.0f) return;
        float hz = 1000.0f / intervalMs;
        setParam(0, saClampf((hz - 0.08f) / (6.0f - 0.08f), 0.0f, 1.0f));
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float rateN  = smoothParam(0, 0.08f);
        float depth  = smoothParam(1, 0.08f);
        float lag    = smoothParam(2, 0.08f);
        float mix    = smoothParam(3, 0.08f);
        float tone   = smoothParam(5, 0.08f);
        float stereo = smoothParam(7, 0.08f);
        const int  voice    = getDiscreteParam(4); // 0=CE-2, 1=CE-1, 2=CLONE
        const bool sineMode = (getDiscreteParam(6) == 1);

        // Exponential rate taper feels natural like a real CE-2 pot
        const float rateHz = 0.08f * powf(6.0f / 0.08f, rateN);
        const float inc    = rateHz / kFs;

        // Voice-specific BBD delay center, sweep width & warmth
        float baseMs  = 4.5f + lag * 11.0f;
        float sweepMs = 3.2f;
        float satAmt  = 0.25f;
        if (voice == 1) { // Boss CE-1: lush preamp + wider MN3002 sweep
            baseMs  = 5.5f + lag * 13.0f;
            sweepMs = 4.6f;
            satAmt  = 0.42f;
        } else if (voice == 2) { // EHX Small Clone: deep watery sweep
            baseMs  = 3.0f + lag * 10.5f;
            sweepMs = 5.4f;
            satAmt  = 0.30f;
        }

        const float clockHz = 2800.0f + tone * 7500.0f;
        const float stereoOffset = stereo * 0.25f; // 0..90 deg quadrature stereo spread

        for (int i = 0; i < n; ++i) {
            phase_ += inc;
            if (phase_ >= 1.0f) phase_ -= 1.0f;

            float lfoL = sineMode ? sinWave(phase_) : triWave(phase_);
            float lfoR = sineMode ? sinWave(phase_ + stereoOffset) : triWave(phase_ + stereoOffset);

            float dMsL = saClampf(baseMs + lfoL * sweepMs * depth, 1.2f, 38.0f);
            float dMsR = saClampf(baseMs + lfoR * sweepMs * depth, 1.2f, 38.0f);

            float xL = inL[i];
            float xR = inR[i];
            if (voice == 1) { // Subtle CE-1 input preamp character
                xL = preampL_.process(ClipTopology::JfetCascade, xL * 1.15f) * 0.92f;
                xR = preampR_.process(ClipTopology::JfetCascade, xR * 1.15f) * 0.92f;
            }

            float wL = bbdL_.process(xL, dMsL * 0.001f * kFs, clockHz, satAmt);
            float wR = bbdR_.process(xR, dMsR * 0.001f * kFs, clockHz, satAmt);

            // Mix 0..0.5 -> Chorus blend; 0.5..1.0 -> morphs smoothly into 100% pitch vibrato!
            float dryGain = (mix <= 0.5f) ? 1.0f : (1.0f - (mix - 0.5f) * 2.0f);
            float wetGain = (mix <= 0.5f) ? (mix * 2.0f) : 1.0f;
            float norm    = 1.0f / (0.65f + 0.35f * (dryGain + wetGain));

            outL[i] = saSanitizeSample(dcL_.process((xL * dryGain + wL * wetGain) * norm));
            outR[i] = saSanitizeSample(dcR_.process((xR * dryGain + wR * wetGain) * norm));
        }
    }

private:
    BbdDelayStage bbdL_, bbdR_;
    AdaaClipper   preampL_, preampR_;
    DcBlocker     dcL_, dcR_;
    float         phase_ = 0.0f;
};

// ============================================================================
// 37. DIMENSION CHORUS (Boss DC-2 Dimension C — 4-Mode Cross-Coupled Stereo)
// ============================================================================
class DimensionChorusEngine : public PedalModel {
public:
    DimensionChorusEngine()
        : PedalModel(EngineId::DimensionChorus, "dimension_chorus", "Dimension C Chorus",
                     CategoryId::Modulation, false) {
        defineEnum4     (0, "MODE",  1,    "I", "II", "III", "IV");
        defineContinuous(1, "DEPTH", "%",  0.70f, 0.0f, 100.0f);
        defineContinuous(2, "WIDTH", "%",  0.80f, 0.0f, 100.0f);
        defineContinuous(3, "MIX",   "%",  0.55f, 0.0f, 100.0f);
        defineContinuous(4, "TONE",  "%",  0.65f, 0.0f, 100.0f);
        defineContinuous(5, "RATE",  "Hz", 0.30f, 0.1f, 2.0f);
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        constexpr int kCap = 2048;
        bbdA_.init(pool.allocWorkspaceFloats(kCap), kCap);
        bbdB_.init(pool.allocWorkspaceFloats(kCap), kCap);
        dcL_.reset();
        dcR_.reset();
        phase_ = 0.0f;
    }

    void onTapTempo(float intervalMs) override {
        if (intervalMs < 500.0f || intervalMs > 10000.0f) return;
        float hz = 1000.0f / intervalMs;
        setParam(5, saClampf((hz - 0.1f) / (2.0f - 0.1f), 0.0f, 1.0f));
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        const int mode = getDiscreteParam(0); // 0=I, 1=II, 2=III, 3=IV
        float depthTrim = smoothParam(1, 0.08f);
        float width     = smoothParam(2, 0.08f);
        float mix       = smoothParam(3, 0.08f);
        float tone      = smoothParam(4, 0.08f);
        float rateTrim  = smoothParam(5, 0.08f);

        // Authentic Boss DC-2 4-mode presets (anti-phase twin BBD lines!)
        static constexpr float kModeRate[4]  = { 0.36f, 0.52f, 0.78f, 1.12f };
        static constexpr float kModeBase[4]  = { 5.2f,  6.4f,  7.8f,  9.2f  };
        static constexpr float kModeSweep[4] = { 1.6f,  2.4f,  3.6f,  4.9f  };

        const float rateHz  = kModeRate[mode & 3] * (0.45f + rateTrim * 1.45f);
        const float baseMs  = kModeBase[mode & 3];
        const float sweepMs = kModeSweep[mode & 3] * (0.35f + depthTrim * 0.95f);
        const float inc     = rateHz / kFs;
        const float clockHz = 3600.0f + tone * 7000.0f;

        for (int i = 0; i < n; ++i) {
            phase_ += inc;
            if (phase_ >= 1.0f) phase_ -= 1.0f;

            // Strictly anti-phase triangle modulation cancels pitch warble!
            float tri = triWave(phase_);
            float dA  = saClampf(baseMs + tri * sweepMs, 1.5f, 35.0f) * 0.001f * kFs;
            float dB  = saClampf(baseMs - tri * sweepMs, 1.5f, 35.0f) * 0.001f * kFs;

            float xL = inL[i];
            float xR = inR[i];
            float mono = 0.5f * (xL + xR);

            float wA = bbdA_.process(mono, dA, clockHz, 0.22f);
            float wB = bbdB_.process(mono, dB, clockHz, 0.22f);

            // Cross-coupled Boss DC-2 / SDD-320 Dimension stereo matrix
            float cross = 0.28f + width * 0.42f;
            float dimL  = (wA - cross * wB) * 0.85f;
            float dimR  = (wB - cross * wA) * 0.85f;

            float yL = xL * (1.0f - 0.35f * mix) + dimL * mix;
            float yR = xR * (1.0f - 0.35f * mix) + dimR * mix;

            outL[i] = saSanitizeSample(dcL_.process(yL));
            outR[i] = saSanitizeSample(dcR_.process(yR));
        }
    }

private:
    BbdDelayStage bbdA_, bbdB_;
    DcBlocker     dcL_, dcR_;
    float         phase_ = 0.0f;
};

// ============================================================================
// 38. ANALOG FLANGER (Electric Mistress / Boss BF-2 / True Through-Zero TZF)
// ============================================================================
class AnalogFlangerEngine : public PedalModel {
public:
    AnalogFlangerEngine()
        : PedalModel(EngineId::AnalogFlanger, "analog_flanger", "Analog & TZF Flanger",
                     CategoryId::Modulation, false) {
        defineContinuous(0, "RATE",   "Hz", 0.16f, 0.05f, 5.0f);
        defineContinuous(1, "DEPTH",  "%",  0.65f, 0.0f,  100.0f);
        defineContinuous(2, "MANUAL", "%",  0.40f, 0.0f,  100.0f);
        defineContinuous(3, "REGEN",  "%",  0.75f, -95.0f, 95.0f);
        defineEnum3     (4, "MODE",   0,    "MISTRESS", "BF-2", "TZF");
        defineContinuous(5, "MIX",    "%",  0.55f, 0.0f,  100.0f);
        defineToggle    (6, "MATRIX", false, "LFO", "FILTER");
        defineContinuous(7, "WIDTH",  "%",  0.50f, 0.0f,  100.0f);
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        constexpr int kCap = 2048;
        wetLineL_.init(pool.allocWorkspaceFloats(kCap), kCap);
        wetLineR_.init(pool.allocWorkspaceFloats(kCap), kCap);
        dryRefL_.init(pool.allocWorkspaceFloats(512), 512);
        dryRefR_.init(pool.allocWorkspaceFloats(512), 512);
        fbLpfL_.reset(); fbLpfR_.reset();
        fbLpfL_.setLowPass(5800.0f, 0.707f);
        fbLpfR_.setLowPass(5800.0f, 0.707f);
        dcL_.reset(); dcR_.reset();
        fbL_ = fbR_ = 0.0f;
        phase_ = 0.0f;
    }

    void onTapTempo(float intervalMs) override {
        if (intervalMs < 200.0f || intervalMs > 20000.0f) return;
        float hz = 1000.0f / intervalMs;
        setParam(0, saClampf((hz - 0.05f) / (5.0f - 0.05f), 0.0f, 1.0f));
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float rateN  = smoothParam(0, 0.08f);
        float depth  = smoothParam(1, 0.08f);
        float manual = smoothParam(2, 0.08f);
        float regenN = smoothParam(3, 0.08f);
        float mix    = smoothParam(5, 0.08f);
        float width  = smoothParam(7, 0.08f);
        const int  mode       = getDiscreteParam(4); // 0=MISTRESS, 1=BF-2, 2=TZF
        const bool filterMat  = (getDiscreteParam(6) == 1);

        const float rateHz = 0.05f * powf(5.0f / 0.05f, rateN);
        const float inc    = rateHz / kFs;
        const float fb     = (regenN - 0.5f) * 1.82f; // -0.91 .. +0.91 bipolar feedback
        const float stOff  = width * 0.25f;

        // TZF puts dry signal at 4.0 ms so modulated line crosses cleanly through 0.0 ms delta!
        constexpr float kTzfDrySamples = 0.0040f * kFs; // 176.4 samples

        for (int i = 0; i < n; ++i) {
            if (!filterMat) {
                phase_ += inc;
                if (phase_ >= 1.0f) phase_ -= 1.0f;
            }

            float mL = filterMat ? 0.0f : (0.5f + 0.5f * triWave(phase_));
            float mR = filterMat ? 0.0f : (0.5f + 0.5f * triWave(phase_ + stOff));

            float dMsL, dMsR;
            if (mode == 2) { // True Through-Zero Flanger: sweeps 0.35 ms -> 7.65 ms across 4.0 ms dry!
                float center = 2.0f + manual * 4.0f;
                float span   = 3.6f * depth;
                dMsL = saClampf(center + (mL - 0.5f) * 2.0f * span, 0.35f, 12.0f);
                dMsR = saClampf(center + (mR - 0.5f) * 2.0f * span, 0.35f, 12.0f);
            } else if (mode == 1) { // Boss BF-2: aggressive metallic exponential sweep
                float base = 0.7f + manual * 5.0f;
                float top  = base + depth * 9.5f;
                dMsL = base * powf(top / base, mL);
                dMsR = base * powf(top / base, mR);
            } else { // Electric Mistress: silky smooth exponential sweep
                float base = 0.45f + manual * 3.8f;
                float top  = base + depth * 6.8f;
                dMsL = base * powf(top / base, mL);
                dMsR = base * powf(top / base, mR);
            }

            float xL = inL[i];
            float xR = inR[i];

            // Soft-saturated feedback injection into BBD/tape delay line
            float inWetL = xL + tanhf(fbLpfL_.process(fbL_) * 1.1f) * fb;
            float inWetR = xR + tanhf(fbLpfR_.process(fbR_) * 1.1f) * fb;
            wetLineL_.write(inWetL);
            wetLineR_.write(inWetR);

            float wL = wetLineL_.readHermite(dMsL * 0.001f * kFs);
            float wR = wetLineR_.readHermite(dMsR * 0.001f * kFs);
            fbL_ = saFlushDenormal(wL);
            fbR_ = saFlushDenormal(wR);

            float dL = xL;
            float dR = xR;
            float wetPol = 1.0f;
            if (mode == 2) {
                dryRefL_.write(xL);
                dryRefR_.write(xR);
                dL = dryRefL_.readLinear(kTzfDrySamples);
                dR = dryRefR_.readLinear(kTzfDrySamples);
                wetPol = -1.0f; // Invert wet at zero crossing for authentic deep TZF null!
            }

            float yL = dL * (1.0f - 0.45f * mix) + wetPol * wL * mix * 0.85f;
            float yR = dR * (1.0f - 0.45f * mix) + wetPol * wR * mix * 0.85f;

            outL[i] = saSanitizeSample(dcL_.process(yL));
            outR[i] = saSanitizeSample(dcR_.process(yR));
        }
    }

private:
    DelayLine wetLineL_, wetLineR_, dryRefL_, dryRefR_;
    Biquad    fbLpfL_, fbLpfR_;
    DcBlocker dcL_, dcR_;
    float     fbL_ = 0.0f, fbR_ = 0.0f;
    float     phase_ = 0.0f;
};

// ============================================================================
// 39. OTA PHASER (MXR Phase 90 / EHX Small Stone / Bi-Phase — 4/6/8/12 Stages)
// ============================================================================
class OtaPhaserEngine : public PedalModel {
public:
    OtaPhaserEngine()
        : PedalModel(EngineId::OtaPhaser, "ota_phaser", "Analog OTA Phaser",
                     CategoryId::Modulation, false) {
        defineContinuous(0, "RATE",     "Hz", 0.18f, 0.05f,  7.0f);
        defineContinuous(1, "DEPTH",    "%",  0.75f, 0.0f,   100.0f);
        defineContinuous(2, "FEEDBACK", "%",  0.45f, 0.0f,   95.0f);
        defineEnum4     (3, "STAGES",   0,    "4-STG", "6-STG", "8-STG", "12-STG");
        defineContinuous(4, "CENTER",   "Hz", 0.38f, 150.0f, 2400.0f);
        defineContinuous(5, "MIX",      "%",  0.50f, 0.0f,   100.0f);
        defineToggle    (6, "VOICING",  false, "SCRIPT", "BLOCK");
        defineContinuous(7, "STEREO",   "%",  0.50f, 0.0f,   100.0f);
    }

    void init() override {
        for (int s = 0; s < 12; ++s) {
            apL_[s].reset();
            apR_[s].reset();
        }
        satL_.reset(); satR_.reset();
        dcL_.reset(); dcR_.reset();
        fbL_ = fbR_ = 0.0f;
        phase_ = 0.0f;
    }

    void onTapTempo(float intervalMs) override {
        if (intervalMs < 140.0f || intervalMs > 20000.0f) return;
        float hz = 1000.0f / intervalMs;
        setParam(0, saClampf((hz - 0.05f) / (7.0f - 0.05f), 0.0f, 1.0f));
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float rateN   = smoothParam(0, 0.08f);
        float depth   = smoothParam(1, 0.08f);
        float fbN     = smoothParam(2, 0.08f);
        float centerN = smoothParam(4, 0.08f);
        float mix     = smoothParam(5, 0.08f);
        float stereo  = smoothParam(7, 0.08f);
        const int  stgIdx    = getDiscreteParam(3);
        const bool blockMode = (getDiscreteParam(6) == 1);

        static constexpr int kStages[4] = { 4, 6, 8, 12 };
        const int numStages = kStages[stgIdx & 3];

        const float rateHz   = 0.05f * powf(7.0f / 0.05f, rateN);
        const float inc      = rateHz / kFs;
        const float centerHz = 150.0f * powf(2400.0f / 150.0f, centerN);
        const float octSpan  = 0.35f + depth * 2.65f;
        const float fbGain   = (blockMode ? 0.15f : 0.0f) + fbN * (blockMode ? 0.75f : 0.78f);
        const float stOff    = stereo * 0.25f;

        for (int i = 0; i < n; ++i) {
            phase_ += inc;
            if (phase_ >= 1.0f) phase_ -= 1.0f;

            float lfoL = triWave(phase_);
            float lfoR = triWave(phase_ + stOff);

            float fcL = centerHz * powf(2.0f, lfoL * octSpan);
            float fcR = centerHz * powf(2.0f, lfoR * octSpan);
            float aL  = allpassCoeffFromHz(fcL);
            float aR  = allpassCoeffFromHz(fcR);

            float xL = inL[i];
            float xR = inR[i];
            if (blockMode) {
                xL = satL_.process(ClipTopology::JfetCascade, xL * 1.25f) * 0.85f;
                xR = satR_.process(ClipTopology::JfetCascade, xR * 1.25f) * 0.85f;
            }

            float sL = xL + tanhf(fbL_) * fbGain;
            float sR = xR + tanhf(fbR_) * fbGain;

            for (int s = 0; s < numStages; ++s) {
                sL = apL_[s].process(sL, aL);
                sR = apR_[s].process(sR, aR);
            }
            fbL_ = saFlushDenormal(sL);
            fbR_ = saFlushDenormal(sR);

            float yL = xL * (1.0f - mix) + sL * mix;
            float yR = xR * (1.0f - mix) + sR * mix;

            outL[i] = saSanitizeSample(dcL_.process(yL));
            outR[i] = saSanitizeSample(dcR_.process(yR));
        }
    }

private:
    AllPass1    apL_[12];
    AllPass1    apR_[12];
    AdaaClipper satL_, satR_;
    DcBlocker   dcL_, dcR_;
    float       fbL_ = 0.0f, fbR_ = 0.0f;
    float       phase_ = 0.0f;
};

// ============================================================================
// 40. SHIN-EI UNI-VIBE (4-Stage Staggered Optical LDR + Incandescent Throb!)
// ============================================================================
class UniVibeEngine : public PedalModel {
public:
    UniVibeEngine()
        : PedalModel(EngineId::UniVibe, "uni_vibe", "Shin-Ei Uni-Vibe",
                     CategoryId::Modulation, false) {
        defineContinuous(0, "SPEED",     "Hz", 0.30f, 0.3f, 9.0f);
        defineContinuous(1, "INTENSITY", "%",  0.70f, 0.0f, 100.0f);
        defineToggle    (2, "MODE",      false, "CHORUS", "VIBRATO");
        defineContinuous(3, "VOLUME",    "%",  0.65f, 0.0f, 100.0f);
        defineContinuous(4, "THROB",     "%",  0.65f, 0.0f, 100.0f);
        defineContinuous(5, "OFFSET",    "%",  0.50f, 0.0f, 100.0f);
        defineContinuous(6, "PREAMP",    "%",  0.40f, 0.0f, 100.0f);
    }

    void init() override {
        for (int s = 0; s < 4; ++s) {
            apL_[s].reset();
            apR_[s].reset();
        }
        ldr_.reset();
        preL_.reset(); preR_.reset();
        throbBumpL_.reset(); throbBumpR_.reset();
        throbBumpL_.setPeak(135.0f, 1.0f, 2.5f);
        throbBumpR_.setPeak(135.0f, 1.0f, 2.5f);
        dcL_.reset(); dcR_.reset();
        phase_ = 0.0f;
    }

    void onTapTempo(float intervalMs) override {
        if (intervalMs < 110.0f || intervalMs > 3333.0f) return;
        float hz = 1000.0f / intervalMs;
        setParam(0, saClampf((hz - 0.3f) / (9.0f - 0.3f), 0.0f, 1.0f));
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float speedN    = smoothParam(0, 0.08f);
        float intensity = smoothParam(1, 0.08f);
        float volume    = smoothParam(3, 0.08f);
        float throb     = smoothParam(4, 0.08f);
        float offset    = smoothParam(5, 0.08f);
        float preamp    = smoothParam(6, 0.08f);
        const bool vibMode = (getDiscreteParam(2) == 1);

        const float rateHz  = 0.3f * powf(9.0f / 0.3f, speedN);
        const float inc     = rateHz / kFs;
        const float outGain = 0.35f + volume * 1.15f;
        const float preDrv  = 1.0f + preamp * 2.4f;

        // Real Shin-Ei Uni-Vibe staggered capacitor ratios (0.015uF, 0.22uF, 0.0047uF, 0.0015uF)!
        static constexpr float kStaggerMul[4] = { 1.0f, 0.26f, 2.85f, 7.60f };

        for (int i = 0; i < n; ++i) {
            phase_ += inc;
            if (phase_ >= 1.0f) phase_ -= 1.0f;

            // Asymmetric incandescent lamp drive (lingers bright, dips fast -> signature heartbeat!)
            float rawSin = 0.5f + 0.5f * sinf(kTwoPi * phase_);
            float shaped = powf(rawSin, 1.0f + throb * 1.6f);
            // CdS photo-cell asymmetric response (faster brighten, slower dark recovery)
            float lamp   = ldr_.process(shaped, 0.0025f, 0.00055f);

            // Lamp resistance controls all 4 staggered all-pass break frequencies together
            float baseFc = (160.0f + offset * 280.0f) * powf(10.5f, lamp * intensity);

            float xL = preL_.process(ClipTopology::JfetCascade, inL[i] * preDrv) * (1.0f / (0.65f + 0.35f * preDrv));
            float xR = preR_.process(ClipTopology::JfetCascade, inR[i] * preDrv) * (1.0f / (0.65f + 0.35f * preDrv));

            float wL = xL;
            float wR = xR;
            for (int s = 0; s < 4; ++s) {
                float a = allpassCoeffFromHz(baseFc * kStaggerMul[s]);
                wL = apL_[s].process(wL, a);
                wR = apR_[s].process(wR, a);
            }

            // Subtle supply-rail low-end pulse ("Uni-Vibe throb")
            float throbGain = 1.0f + (lamp - 0.5f) * throb * 0.22f;
            float yL = vibMode ? wL : (0.55f * xL + 0.55f * wL);
            float yR = vibMode ? wR : (0.55f * xR + 0.55f * wR);

            yL = throbBumpL_.process(yL) * throbGain;
            yR = throbBumpR_.process(yR) * throbGain;

            outL[i] = saSanitizeSample(dcL_.process(yL * outGain));
            outR[i] = saSanitizeSample(dcR_.process(yR * outGain));
        }
    }

private:
    AllPass1        apL_[4], apR_[4];
    VactrolSmoother ldr_;
    AdaaClipper     preL_, preR_;
    Biquad          throbBumpL_, throbBumpR_;
    DcBlocker       dcL_, dcR_;
    float           phase_ = 0.0f;
};

// ============================================================================
// 41. ROTARY SPEAKER (Leslie 122 — Horn/Drum Crossover + Doppler FM/AM + Inertia)
// ============================================================================
class RotarySpeakerEngine : public PedalModel {
public:
    RotarySpeakerEngine()
        : PedalModel(EngineId::RotarySpeaker, "rotary_speaker", "Leslie 122 Rotary",
                     CategoryId::Modulation, false) {
        defineToggle    (0, "SPEED",    true, "SLOW", "FAST");
        defineContinuous(1, "DRIVE",    "%",  0.30f, 0.0f, 100.0f);
        defineContinuous(2, "BALANCE",  "%",  0.55f, 0.0f, 100.0f);
        defineContinuous(3, "DISTANCE", "%",  0.50f, 0.0f, 100.0f);
        defineContinuous(4, "FAST SPD", "Hz", 0.60f, 4.0f, 8.5f);
        defineContinuous(5, "SLOW SPD", "Hz", 0.30f, 0.4f, 1.8f);
        defineContinuous(6, "ACCEL",    "%",  0.50f, 0.0f, 100.0f);
        defineToggle    (7, "BRAKE",    false, "RUN", "STOP");
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        constexpr int kCap = 512;
        hornLineL_.init(pool.allocWorkspaceFloats(kCap), kCap);
        hornLineR_.init(pool.allocWorkspaceFloats(kCap), kCap);
        drumLineL_.init(pool.allocWorkspaceFloats(kCap), kCap);
        drumLineR_.init(pool.allocWorkspaceFloats(kCap), kCap);

        // 800 Hz Leslie 122 crossover (2nd order LP + HP)
        xoverLp_.reset(); xoverHp_.reset();
        xoverLp_.setLowPass(800.0f, 0.707f);
        xoverHp_.setHighPass(800.0f, 0.707f);
        cabLpf_.reset();
        cabLpf_.setLowPass(4800.0f, 0.707f);

        tube_.reset();
        os_.reset();
        dcL_.reset(); dcR_.reset();
        hornPhase_ = 0.0f;
        drumPhase_ = 0.25f;
        hornFreq_  = 6.2f;
        drumFreq_  = 5.4f;
        dirLpL_ = dirLpR_ = 0.0f;
    }

    void onTapTempo(float intervalMs) override {
        if (intervalMs < 115.0f || intervalMs > 2500.0f) return;
        float hz = 1000.0f / intervalMs;
        if (hz >= 3.0f) {
            setParam(0, 1.0f); // Switch to FAST
            setParam(4, saClampf((hz - 4.0f) / (8.5f - 4.0f), 0.0f, 1.0f));
        } else {
            setParam(0, 0.0f); // Switch to SLOW
            setParam(5, saClampf((hz - 0.4f) / (1.8f - 0.4f), 0.0f, 1.0f));
        }
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        const bool fastMode = (getDiscreteParam(0) == 1);
        const bool braked   = (getDiscreteParam(7) == 1);

        float drive   = smoothParam(1, 0.08f);
        float balance = smoothParam(2, 0.08f);
        float dist    = smoothParam(3, 0.08f);
        float fastN   = smoothParam(4, 0.08f);
        float slowN   = smoothParam(5, 0.08f);
        float accelN  = smoothParam(6, 0.08f);

        const float fastHornHz = 4.0f + fastN * 4.5f;
        const float slowHornHz = 0.4f + slowN * 1.4f;
        // Authentic Leslie ratio: bass drum spins ~12% slower than treble horn
        const float targetHorn = braked ? 0.0f : (fastMode ? fastHornHz : slowHornHz);
        const float targetDrum = targetHorn * 0.87f;

        // Real mechanical inertia: light treble horn accelerates 3x faster than heavy bass rotor!
        const float accelScale = 0.45f + accelN * 1.45f;
        const float hornTau    = (targetHorn > hornFreq_) ? (0.85f / accelScale) : (1.35f / accelScale);
        const float drumTau    = (targetDrum > drumFreq_) ? (2.60f / accelScale) : (4.20f / accelScale);
        const float hornCoeff  = 1.0f - expf(-1.0f / (hornTau * kFs));
        const float drumCoeff  = 1.0f - expf(-1.0f / (drumTau * kFs));

        const float tubeDrive  = 0.9f + drive * drive * 9.5f;
        const float hornGain   = 0.35f + balance * 1.15f;
        const float drumGain   = 1.35f - balance * 0.75f;
        const float dopplerAmt = 1.0f - 0.45f * dist; // Closer mics = stronger Doppler FM/AM

        for (int i = 0; i < n; ++i) {
            hornFreq_ = saFlushDenormal(hornFreq_ + hornCoeff * (targetHorn - hornFreq_));
            drumFreq_ = saFlushDenormal(drumFreq_ + drumCoeff * (targetDrum - drumFreq_));

            hornPhase_ += hornFreq_ / kFs;
            drumPhase_ += drumFreq_ / kFs;
            if (hornPhase_ >= 1.0f) hornPhase_ -= 1.0f;
            if (drumPhase_ >= 1.0f) drumPhase_ -= 1.0f;

            // Leslie 122 6550 tube amplifier preamp stage
            float mono = 0.5f * (inL[i] + inR[i]);
            float drv  = tube_.process2x(ClipTopology::TubeTriode, mono * tubeDrive, os_);
            drv *= 1.0f / (0.6f + 0.4f * sqrtf(tubeDrive));
            drv = cabLpf_.process(drv);

            // 800 Hz Dual-Band Crossover
            float lo = xoverLp_.process(drv);
            float hi = xoverHp_.process(drv);

            // Horn Doppler FM (0.35..1.85 ms) + stereo 90 deg mic angle
            float hSinL = sinf(kTwoPi * hornPhase_);
            float hCosL = cosf(kTwoPi * hornPhase_);
            float hSinR = sinf(kTwoPi * (hornPhase_ + 0.25f));
            float hCosR = cosf(kTwoPi * (hornPhase_ + 0.25f));

            hornLineL_.write(hi);
            hornLineR_.write(hi);
            float dHornL = (1.15f + hSinL * 0.72f * dopplerAmt) * 0.001f * kFs;
            float dHornR = (1.15f + hSinR * 0.72f * dopplerAmt) * 0.001f * kFs;
            float hiL = hornLineL_.readHermite(dHornL);
            float hiR = hornLineR_.readHermite(dHornR);

            // Directional horn HF shadowing + AM (brighter & louder when horn points at mic)
            float brightL = 0.22f + 0.65f * (0.5f + 0.5f * hCosL);
            float brightR = 0.22f + 0.65f * (0.5f + 0.5f * hCosR);
            dirLpL_ = saFlushDenormal(dirLpL_ + brightL * (hiL - dirLpL_));
            dirLpR_ = saFlushDenormal(dirLpR_ + brightR * (hiR - dirLpR_));
            float amHornL = 0.55f + 0.45f * dopplerAmt * (0.5f + 0.5f * hCosL);
            float amHornR = 0.55f + 0.45f * dopplerAmt * (0.5f + 0.5f * hCosR);
            hiL = dirLpL_ * amHornL * hornGain;
            hiR = dirLpR_ * amHornR * hornGain;

            // Bass drum Doppler FM (subtle) + warm AM
            float dSinL = sinf(kTwoPi * drumPhase_);
            float dCosL = cosf(kTwoPi * drumPhase_);
            float dSinR = sinf(kTwoPi * (drumPhase_ + 0.30f));
            float dCosR = cosf(kTwoPi * (drumPhase_ + 0.30f));

            drumLineL_.write(lo);
            drumLineR_.write(lo);
            float loL = drumLineL_.readLinear((1.4f + dSinL * 0.35f * dopplerAmt) * 0.001f * kFs);
            float loR = drumLineR_.readLinear((1.4f + dSinR * 0.35f * dopplerAmt) * 0.001f * kFs);
            loL *= (0.72f + 0.28f * dopplerAmt * (0.5f + 0.5f * dCosL)) * drumGain;
            loR *= (0.72f + 0.28f * dopplerAmt * (0.5f + 0.5f * dCosR)) * drumGain;

            outL[i] = saSanitizeSample(dcL_.process((loL + hiL) * 0.80f));
            outR[i] = saSanitizeSample(dcR_.process((loR + hiR) * 0.80f));
        }
    }

private:
    DelayLine   hornLineL_, hornLineR_, drumLineL_, drumLineR_;
    Biquad      xoverLp_, xoverHp_, cabLpf_;
    AdaaClipper tube_;
    HalfBand2x  os_;
    DcBlocker   dcL_, dcR_;
    float       hornPhase_ = 0.0f, drumPhase_ = 0.0f;
    float       hornFreq_  = 6.0f, drumFreq_  = 5.2f;
    float       dirLpL_    = 0.0f, dirLpR_    = 0.0f;
};

// ============================================================================
// 42. TREMOLO (Optical LDR / Tube Bias / Brownface Split-Phase Harmonic Trem!)
// ============================================================================
class TremoloEngine : public PedalModel {
public:
    TremoloEngine()
        : PedalModel(EngineId::Tremolo, "tremolo", "Vintage & Harmonic Trem",
                     CategoryId::Modulation, false) {
        defineContinuous(0, "RATE",   "Hz", 0.28f, 0.5f, 14.0f);
        defineContinuous(1, "DEPTH",  "%",  0.65f, 0.0f, 100.0f);
        defineEnum3     (2, "MODE",   0,    "OPTO", "BIAS", "HARMONIC");
        defineContinuous(3, "WAVE",   "%",  0.20f, 0.0f, 100.0f);
        defineContinuous(4, "SYM",    "%",  0.50f, 0.0f, 100.0f);
        defineContinuous(5, "LEVEL",  "%",  0.60f, 0.0f, 100.0f);
        defineContinuous(6, "STEREO", "%",  0.00f, 0.0f, 100.0f);
    }

    void init() override {
        optoL_.reset(); optoR_.reset();
        loL_.reset(); hiL_.reset();
        loR_.reset(); hiR_.reset();
        // 1961 Fender Brownface 6G12 Harmonic Tremolo ~450 Hz split-phase crossover
        loL_.setLowPass(450.0f, 0.707f);  hiL_.setHighPass(450.0f, 0.707f);
        loR_.setLowPass(450.0f, 0.707f);  hiR_.setHighPass(450.0f, 0.707f);
        biasTubeL_.reset(); biasTubeR_.reset();
        dcL_.reset(); dcR_.reset();
        phase_ = 0.0f;
    }

    void onTapTempo(float intervalMs) override {
        if (intervalMs < 70.0f || intervalMs > 2000.0f) return;
        float hz = 1000.0f / intervalMs;
        setParam(0, saClampf((hz - 0.5f) / (14.0f - 0.5f), 0.0f, 1.0f));
    }

    static inline float evalWave(float p, float waveMorph, float sym) {
        p = p - floorf(p);
        float duty = 0.15f + sym * 0.70f;
        float warped = (p < duty) ? (0.5f * p / duty) : (0.5f + 0.5f * (p - duty) / (1.0f - duty));
        float sine = 0.5f + 0.5f * sinf(kTwoPi * warped);
        float tri  = 0.5f + 0.5f * triWave(warped);
        float sq   = (warped < 0.5f) ? 1.0f : 0.0f;
        if (waveMorph <= 0.5f) {
            float t = waveMorph * 2.0f;
            return sine * (1.0f - t) + tri * t;
        }
        float t = (waveMorph - 0.5f) * 2.0f;
        return tri * (1.0f - t) + sq * t;
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float rateN  = smoothParam(0, 0.08f);
        float depth  = smoothParam(1, 0.08f);
        float wave   = smoothParam(3, 0.08f);
        float sym    = smoothParam(4, 0.08f);
        float level  = smoothParam(5, 0.08f);
        float stereo = smoothParam(6, 0.08f);
        const int mode = getDiscreteParam(2); // 0=OPTO, 1=BIAS, 2=HARMONIC

        const float rateHz = 0.5f * powf(14.0f / 0.5f, rateN);
        const float inc    = rateHz / kFs;
        const float makeup = (0.45f + level * 1.15f) * (1.0f + depth * 0.25f);
        const float stOff  = stereo * 0.5f; // 0..180 deg stereo pan

        for (int i = 0; i < n; ++i) {
            phase_ += inc;
            if (phase_ >= 1.0f) phase_ -= 1.0f;

            float wL = evalWave(phase_, wave, sym);
            float wR = evalWave(phase_ + stOff, wave, sym);

            float xL = inL[i];
            float xR = inR[i];
            float yL = xL;
            float yR = xR;

            if (mode == 0) { // Blackface Optical LDR Tremolo
                float mL = optoL_.process(wL, 0.0045f, 0.0014f);
                float mR = optoR_.process(wR, 0.0045f, 0.0014f);
                yL = xL * (1.0f - depth * (1.0f - mL));
                yR = xR * (1.0f - depth * (1.0f - mR));
            } else if (mode == 1) { // Tube Bias-Wiggle Tremolo
                float gL = 1.0f - depth * 0.85f * (1.0f - wL);
                float gR = 1.0f - depth * 0.85f * (1.0f - wR);
                float bL = (1.0f - wL) * depth * 0.14f;
                float bR = (1.0f - wR) * depth * 0.14f;
                yL = biasTubeL_.process(ClipTopology::TubeTriode, xL * (0.9f + 0.5f * gL) + bL) * gL;
                yR = biasTubeR_.process(ClipTopology::TubeTriode, xR * (0.9f + 0.5f * gR) + bR) * gR;
            } else { // Brownface Dual-Band Split-Phase Harmonic Tremolo!
                float lowL  = loL_.process(xL);
                float highL = hiL_.process(xL);
                float lowR  = loR_.process(xR);
                float highR = hiR_.process(xR);

                float gLoL = 1.0f - depth * (1.0f - wL);
                float gHiL = 1.0f - depth * wL;
                float gLoR = 1.0f - depth * (1.0f - wR);
                float gHiR = 1.0f - depth * wR;

                yL = (lowL * gLoL + highL * gHiL) * 1.15f;
                yR = (lowR * gLoR + highR * gHiR) * 1.15f;
            }

            outL[i] = saSanitizeSample(dcL_.process(yL * makeup));
            outR[i] = saSanitizeSample(dcR_.process(yR * makeup));
        }
    }

private:
    VactrolSmoother optoL_, optoR_;
    Biquad          loL_, hiL_, loR_, hiR_;
    AdaaClipper     biasTubeL_, biasTubeR_;
    DcBlocker       dcL_, dcR_;
    float           phase_ = 0.0f;
};

// ============================================================================
// 43. PITCH VIBRATO (Boss VB-2 / Diamond Vibrato w/ Authentic Rise Time Ramp!)
// ============================================================================
class PitchVibratoEngine : public PedalModel {
public:
    PitchVibratoEngine()
        : PedalModel(EngineId::PitchVibrato, "pitch_vibrato", "VB-2 Pitch Vibrato",
                     CategoryId::Modulation, false) {
        defineContinuous(0, "RATE",  "Hz", 0.35f, 0.5f, 12.0f);
        defineContinuous(1, "DEPTH", "%",  0.55f, 0.0f, 100.0f);
        defineContinuous(2, "RISE",  "ms", 0.35f, 0.0f, 2000.0f);
        defineToggle    (3, "MODE",  false, "LATCH", "RISE");
        defineContinuous(4, "TONE",  "%",  0.60f, 0.0f, 100.0f);
        defineContinuous(5, "MIX",   "%",  1.00f, 0.0f, 100.0f);
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        constexpr int kCap = 2048;
        bbdL_.init(pool.allocWorkspaceFloats(kCap), kCap);
        bbdR_.init(pool.allocWorkspaceFloats(kCap), kCap);
        dcL_.reset(); dcR_.reset();
        phase_     = 0.0f;
        riseEnv_   = 1.0f;
        sigEnv_    = 0.0f;
        prevTrig_  = 0.0f;
    }

    void onTapTempo(float intervalMs) override {
        if (intervalMs < 83.0f || intervalMs > 2000.0f) return;
        float hz = 1000.0f / intervalMs;
        setParam(0, saClampf((hz - 0.5f) / (12.0f - 0.5f), 0.0f, 1.0f));
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float rateN = smoothParam(0, 0.08f);
        float depth = smoothParam(1, 0.08f);
        float riseN = smoothParam(2, 0.08f);
        float tone  = smoothParam(4, 0.08f);
        float mix   = smoothParam(5, 0.08f);
        const bool riseMode = (getDiscreteParam(3) == 1);

        const float rateHz  = 0.5f * powf(12.0f / 0.5f, rateN);
        const float inc     = rateHz / kFs;
        const float riseMs  = 25.0f + riseN * 1975.0f;
        const float riseInc = 1.0f / (riseMs * 0.001f * kFs);
        const float clockHz = 3000.0f + tone * 7200.0f;

        for (int i = 0; i < n; ++i) {
            phase_ += inc;
            if (phase_ >= 1.0f) phase_ -= 1.0f;

            float xL = inL[i];
            float xR = inR[i];

            if (riseMode) {
                // Note-attack transient resets rise ramp to 0, then blooms smoothly over Rise Time!
                float amp = fmaxf(fabsf(xL), fabsf(xR));
                sigEnv_ = saFlushDenormal(sigEnv_ + ((amp > sigEnv_) ? 0.02f : 0.0003f) * (amp - sigEnv_));
                if (amp > 0.06f && amp > prevTrig_ * 2.2f && riseEnv_ > 0.25f) {
                    riseEnv_ = 0.0f;
                }
                prevTrig_ = saFlushDenormal(prevTrig_ + 0.002f * (amp - prevTrig_));
                if (sigEnv_ > 0.008f) {
                    riseEnv_ = saClampf(riseEnv_ + riseInc, 0.0f, 1.0f);
                } else {
                    riseEnv_ = saClampf(riseEnv_ - 0.0005f, 0.0f, 1.0f);
                }
            } else {
                riseEnv_ = 1.0f;
            }

            float effDepth = depth * riseEnv_;
            // Scale modulation excursion gently with rate so high rates stay musical (~±45..±120 cents)
            float maxMs = 4.2f / (0.65f + 0.35f * (rateHz / 4.0f));
            float lfo   = sinf(kTwoPi * phase_);
            float dSamp = saClampf(5.5f + lfo * maxMs * effDepth, 0.8f, 25.0f) * 0.001f * kFs;

            float wL = bbdL_.process(xL, dSamp, clockHz, 0.28f);
            float wR = bbdR_.process(xR, dSamp, clockHz, 0.28f);

            outL[i] = saSanitizeSample(dcL_.process(xL * (1.0f - mix) + wL * mix));
            outR[i] = saSanitizeSample(dcR_.process(xR * (1.0f - mix) + wR * mix));
        }
    }

private:
    BbdDelayStage bbdL_, bbdR_;
    DcBlocker     dcL_, dcR_;
    float         phase_    = 0.0f;
    float         riseEnv_  = 1.0f;
    float         sigEnv_   = 0.0f;
    float         prevTrig_ = 0.0f;
};

} // anonymous namespace

// ============================================================================
// Factory Functions (EngineId 36..43)
// ============================================================================
PedalModel* createEngine_BbdChorus()       { static BbdChorusEngine       e; return &e; }
PedalModel* createEngine_DimensionChorus() { static DimensionChorusEngine e; return &e; }
PedalModel* createEngine_AnalogFlanger()   { static AnalogFlangerEngine   e; return &e; }
PedalModel* createEngine_OtaPhaser()       { static OtaPhaserEngine       e; return &e; }
PedalModel* createEngine_UniVibe()         { static UniVibeEngine         e; return &e; }
PedalModel* createEngine_RotarySpeaker()   { static RotarySpeakerEngine   e; return &e; }
PedalModel* createEngine_Tremolo()         { static TremoloEngine         e; return &e; }
PedalModel* createEngine_PitchVibrato()    { static PitchVibratoEngine    e; return &e; }

} // namespace DspEffects
