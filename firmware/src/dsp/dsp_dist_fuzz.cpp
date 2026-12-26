// ============================================================================
// Scentless Apprentice V3 — White-Box Distortion & Fuzz Engines (12..23)
// All 12 factory engines modeled from authentic analog schematics:
// LM308 slew-limiting, dual-gyrator EQ, Yeh-Dempsey TMB, Big Muff passive
// RC stack, FullWaveOctave rectifier, voltage-starved self-oscillation,
// 2x ADAA1 clipping, DC blocking, and zero heap allocation in process().
// ============================================================================

#include "dsp_engines_internal.h"
#include "dsp_primitives.h"
#include <math.h>

namespace DspEffects {

using namespace DspPrim;

namespace {

static inline float softOutputLimit(float x) {
    if (!isfinite(x)) return 0.0f;
    if (fabsf(x) <= 0.72f) return saFlushDenormal(x);
    const float sgn = (x >= 0.0f) ? 1.0f : -1.0f;
    const float excess = fabsf(x) - 0.72f;
    return saFlushDenormal(sgn * (0.72f + 0.23f * tanhf(excess / 0.23f)));
}

// Fast hysteresis noise gate helper used inside high-gain distortion engines
struct InlineGate {
    float env  = 0.0f;
    float gain = 1.0f;
    bool  open = false;

    void reset() { env = 0.0f; gain = 1.0f; open = false; }

    inline float process(float x, float gateAmount01) {
        if (gateAmount01 <= 0.02f) return x;
        const float ax = fabsf(x);
        const float ec = (ax > env) ? 0.06f : 0.0012f;
        env = saFlushDenormal(env + ec * (ax - env));

        const float openThresh  = 0.002f + 0.065f * gateAmount01 * gateAmount01;
        const float closeThresh = openThresh * 0.55f;
        if (!open && env > openThresh)  open = true;
        if (open  && env < closeThresh) open = false;

        const float target = open ? 1.0f : 0.0f;
        const float gc = open ? 0.045f : 0.0018f;
        gain = saFlushDenormal(gain + gc * (target - gain));
        return x * gain;
    }
};

// ============================================================================
// 12. ProCo RAT (RAT 2 / Turbo RAT / You Dirty RAT / Whiteface / Dist+)
// ============================================================================
class ProCoRatEngine final : public PedalModel {
public:
    ProCoRatEngine()
        : PedalModel(EngineId::ProCoRat, "proco_rat", "ProCo RAT",
                     CategoryId::Distortion, false) {
        defineContinuous(0, "DIST",      "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(1, "FILTER",    "%", 0.45f, 0.0f, 100.0f);
        defineContinuous(2, "VOLUME",    "%", 0.60f, 0.0f, 100.0f);
        defineEnum3     (3, "DIODE",     0, "SI RAT2", "LED TURBO", "GE DIRTY");
        defineContinuous(4, "LM308 SLW", "%", 0.65f, 0.0f, 100.0f);
        defineContinuous(5, "RUETZ",     "%", 0.00f, 0.0f, 100.0f);
    }

    void init() override {
        inHpf_.reset();
        midPre_.reset();
        revFilter_.reset();
        slew_.reset();
        opClip_.reset();
        clip_.reset();
        os4_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float dist     = smoothParam(0, 0.06f);
        const float filter   = smoothParam(1, 0.06f);
        const float volume   = smoothParam(2, 0.06f);
        const int   diodeIdx = getDiscreteParam(3);
        const float slewAmt  = smoothParam(4, 0.06f);
        const float ruetz    = smoothParam(5, 0.06f);

        // Ruetz mod lowers feedback high-pass corner from ~850 Hz down toward ~200 Hz
        const float hpFc = 62.0f + (1.0f - ruetz) * 160.0f;
        inHpf_.setHighPass(hpFc, 0.7071f);
        midPre_.setPeak(1150.0f, 0.85f, (1.0f - 0.65f * ruetz) * 6.0f);

        // Authentic ProCo RAT REVERSE Filter: turning FILTER UP rolls off highs (11 kHz -> 850 Hz!)
        const float filterFc = 11000.0f * powf(850.0f / 11000.0f, filter);
        revFilter_.setLowPass(filterFc, 0.70f);

        const ClipTopology topo = (diodeIdx == 1) ? ClipTopology::LedHard
                                : (diodeIdx == 2) ? ClipTopology::GermaniumDiode
                                : ClipTopology::SiliconDiode;
        const float gainScale = 1.0f - 0.35f * ruetz;
        const float preGain   = (2.2f + 42.0f * dist * dist) * gainScale;
        // LM308 op-amp slew rate limiter at 4x rate (0.25x delta per 4x sample = exact physical dV/dt!)
        const float maxDelta4x = (0.065f + (1.0f - slewAmt) * 0.95f) * 0.25f;
        const float diodeComp  = (diodeIdx == 1) ? 1.15f : (diodeIdx == 2) ? 1.25f : 1.0f;
        const float outGain    = (0.16f + 0.95f * volume) * diodeComp;

        for (int i = 0; i < sampleCount; ++i) {
            const float pre = midPre_.process(inHpf_.process(inLeft[i]));

            // Run entire LM308 op-amp + BJT diff-pair slew limiter + hard diode clipper at 4x (176.4 kHz)!
            float buf4[4];
            os4_.upsample(pre, buf4);
            for (int k = 0; k < 4; ++k) {
                float u = opClip_.process(ClipTopology::TanhSoft, buf4[k] * preGain * 0.28f) * 3.5f;
                // Authentic LM308 differential-pair tail-current slew (eliminates discrete corner jitter)
                const float diff = u - slew_.y;
                const float step = maxDelta4x * tanhf(diff / (2.5f * maxDelta4x));
                u = slew_.process(slew_.y + step, maxDelta4x);
                buf4[k] = clip_.process(topo, u * 1.35f);
            }
            float s = os4_.downsample(buf4);

            s = revFilter_.process(s);
            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad        inHpf_, midPre_, revFilter_;
    SlewLimiter   slew_;
    AdaaClipper   opClip_, clip_;
    Oversampler4x os4_;
    DcBlocker     dc_;
};

// ============================================================================
// 13. Boss DS-1 (Stock / Keeley Seeing Eye / Keeley Ultra)
// ============================================================================
class BossDs1Engine final : public PedalModel {
public:
    BossDs1Engine()
        : PedalModel(EngineId::BossDs1, "boss_ds1", "Boss DS-1",
                     CategoryId::Distortion, false) {
        defineContinuous(0, "DIST",    "%", 0.60f, 0.0f, 100.0f);
        defineContinuous(1, "TONE",    "%", 0.45f, 0.0f, 100.0f);
        defineContinuous(2, "LEVEL",   "%", 0.65f, 0.0f, 100.0f);
        defineEnum3     (3, "MOD",     0, "STOCK", "SEEING", "ULTRA");
        defineContinuous(4, "LOW END", "%", 0.45f, 0.0f, 100.0f);
    }

    void init() override {
        preHpf_.reset();
        lowShelf_.reset();
        toneLp_.reset();
        toneHp_.reset();
        postLpf_.reset();
        clip_.reset();
        os_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float dist   = smoothParam(0, 0.06f);
        const float tone   = smoothParam(1, 0.06f);
        const float level  = smoothParam(2, 0.06f);
        const int   mod    = getDiscreteParam(3);
        const float lowEnd = smoothParam(4, 0.06f);

        // DS-1 transistor booster + op-amp stage
        const float hpFc = (mod == 2) ? 70.0f : (mod == 1) ? 110.0f : 185.0f;
        preHpf_.setHighPass(hpFc, 0.7071f);
        lowShelf_.setLowShelf(130.0f, 0.72f, (lowEnd - 0.45f) * 12.0f + ((mod == 2) ? 3.0f : 0.0f));

        // Authentic Boss DS-1 passive scooped RC tone network (~250 Hz LPF / ~1.1 kHz HPF)
        toneLp_.setLowPass(280.0f, 0.58f);
        toneHp_.setHighPass(1150.0f, 0.58f);
        postLpf_.setLowPass(5800.0f, 0.7071f);

        const ClipTopology topo = (mod == 1) ? ClipTopology::AsymDiode
                                : (mod == 2) ? ClipTopology::LedHard
                                : ClipTopology::SiliconDiode;
        const float preGain = 2.5f + 36.0f * dist * dist;
        const float outGain = 0.20f + 1.05f * level;

        for (int i = 0; i < sampleCount; ++i) {
            float s = preHpf_.process(inLeft[i]);
            s = clip_.process2x(topo, s * preGain, os_);

            // Classic DS-1 scooped passive tone crossfade
            const float lo = toneLp_.process(s);
            const float hi = toneHp_.process(s);
            s = 1.45f * ((1.0f - tone) * lo + tone * hi);
            s = postLpf_.process(lowShelf_.process(s));

            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      preHpf_, lowShelf_, toneLp_, toneHp_, postLpf_;
    AdaaClipper clip_;
    HalfBand2x  os_;
    DcBlocker   dc_;
};

// ============================================================================
// 14. Metal Zone (Boss MT-2 / MT-2W — Active 3-Band Sweepable Gyrator EQ!)
// ============================================================================
class MetalZoneEngine final : public PedalModel {
public:
    MetalZoneEngine()
        : PedalModel(EngineId::MetalZone, "metal_zone", "Metal Zone",
                     CategoryId::Distortion, false) {
        defineContinuous(0, "DIST",     "%", 0.70f, 0.0f, 100.0f);
        defineContinuous(1, "LOW",      "%", 0.60f, 0.0f, 100.0f);
        defineContinuous(2, "HIGH",     "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(3, "LEVEL",    "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(4, "MID GAIN", "%", 0.35f, 0.0f, 100.0f);
        defineContinuous(5, "MID FREQ", "%", 0.42f, 0.0f, 100.0f);
        defineToggle    (6, "VOICE",    false, "STD", "CUSTOM");
        defineContinuous(7, "GATE",     "%", 0.25f, 0.0f, 100.0f);
    }

    void init() override {
        preHpf_.reset();
        preMid_.reset();
        interBp_.reset();
        gyrator_.reset();
        cabLpf_.reset();
        clip1_.reset();
        clip2_.reset();
        os1_.reset();
        os2_.reset();
        gate_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float dist    = smoothParam(0, 0.06f);
        const float low     = smoothParam(1, 0.06f);
        const float high    = smoothParam(2, 0.06f);
        const float level   = smoothParam(3, 0.06f);
        const float midGain = smoothParam(4, 0.06f);
        const float midFreq = smoothParam(5, 0.06f);
        const bool  custom  = (getDiscreteParam(6) != 0);
        const float gateAmt = smoothParam(7, 0.06f);

        // Pre-gain tight bass cut & iconic MT-2 pre-clipping mid peak
        preHpf_.setHighPass(custom ? 130.0f : 185.0f, 0.7071f);
        preMid_.setPeak(custom ? 780.0f : 1120.0f, 1.15f, custom ? 3.5f : 5.5f);
        interBp_.setHighPass(140.0f, 0.7071f);

        // Authentic Boss MT-2 active 3-band gyrator EQ (+/-15 dB Low/High + 200Hz..5kHz Mid!)
        gyrator_.updateMetalZone(low, high, midGain, midFreq);
        cabLpf_.setLowPass(custom ? 5800.0f : 5100.0f, 0.78f);

        const float g1 = 3.0f + 18.0f * dist;
        const float g2 = 2.0f + 16.0f * dist * dist;
        const float outGain = 0.14f + 0.80f * level;

        for (int i = 0; i < sampleCount; ++i) {
            float s = gate_.process(inLeft[i], gateAmt);
            s = preMid_.process(preHpf_.process(s));
            // Dual cascaded high-gain clipping stages
            s = clip1_.process2x(ClipTopology::AsymDiode,    s * g1, os1_);
            s = interBp_.process(s);
            s = clip2_.process2x(ClipTopology::SiliconDiode, s * g2, os2_);
            // Active 3-band gyrator EQ + fizz control
            s = gyrator_.process(s, false);
            s = cabLpf_.process(s);

            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad          preHpf_, preMid_, interBp_, cabLpf_;
    ActiveGyratorEq gyrator_;
    AdaaClipper     clip1_, clip2_;
    HalfBand2x      os1_, os2_;
    InlineGate      gate_;
    DcBlocker       dc_;
};

// ============================================================================
// 15. HM-2 Chainsaw (Boss HM-2 Heavy Metal Swedish Chainsaw Dual-Gyrator!)
// ============================================================================
class Hm2ChainsawEngine final : public PedalModel {
public:
    Hm2ChainsawEngine()
        : PedalModel(EngineId::Hm2Chainsaw, "hm2_chainsaw", "HM-2 Chainsaw",
                     CategoryId::Distortion, false) {
        defineContinuous(0, "DIST",     "%", 0.90f, 0.0f, 100.0f);
        defineContinuous(1, "LOW",      "%", 0.95f, 0.0f, 100.0f);
        defineContinuous(2, "HIGH",     "%", 0.95f, 0.0f, 100.0f);
        defineContinuous(3, "LEVEL",    "%", 0.55f, 0.0f, 100.0f);
        defineToggle    (4, "CHAINSAW", true, "STD", "DIMED");
        defineContinuous(5, "BLEND",    "%", 0.00f, 0.0f, 100.0f);
    }

    void init() override {
        preHpf_.reset();
        gyrator_.reset();
        extraSaw_.reset();
        postLpf_.reset();
        clip1_.reset();
        clip2_.reset();
        os1_.reset();
        os2_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float dist     = smoothParam(0, 0.06f);
        const float low      = smoothParam(1, 0.06f);
        const float high     = smoothParam(2, 0.06f);
        const float level    = smoothParam(3, 0.06f);
        const bool  dimed    = (getDiscreteParam(4) != 0);
        const float dryBlend = smoothParam(5, 0.06f);

        preHpf_.setHighPass(95.0f, 0.7071f);
        // Authentic Boss HM-2 dual-gyrator Swedish Chainsaw EQ (85 Hz + 1.05 kHz + 1.45 kHz)
        gyrator_.updateHm2Chainsaw(low, high);
        extraSaw_.setPeak(1120.0f, 2.0f, dimed ? 4.5f : 0.0f);
        postLpf_.setLowPass(5500.0f, 0.78f);

        const float g1 = 3.5f + 22.0f * dist;
        const float g2 = 2.5f + 20.0f * dist * dist;
        const float outGain = 0.04f + 0.24f * level;

        for (int i = 0; i < sampleCount; ++i) {
            const float dry = inLeft[i];
            float s = preHpf_.process(dry);
            s = clip1_.process2x(ClipTopology::AsymDiode,    s * g1, os1_);
            s = clip2_.process2x(ClipTopology::SiliconDiode, s * g2, os2_);
            s = gyrator_.process(s, true);
            s = postLpf_.process(extraSaw_.process(s));

            float y = (1.0f - dryBlend) * (dc_.process(s) * outGain) + dryBlend * dry;
            y = softOutputLimit(y);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad          preHpf_, extraSaw_, postLpf_;
    ActiveGyratorEq gyrator_;
    AdaaClipper     clip1_, clip2_;
    HalfBand2x      os1_, os2_;
    DcBlocker       dc_;
};

// ============================================================================
// 16. Marshall Dist (Marshall Guv'nor / MI Audio Crunch Box / Friedman BE-OD)
// ============================================================================
class MarshallDistEngine final : public PedalModel {
public:
    MarshallDistEngine()
        : PedalModel(EngineId::MarshallDist, "marshall_dist", "Marshall Dist",
                     CategoryId::Distortion, false) {
        defineContinuous(0, "GAIN",     "%", 0.65f, 0.0f, 100.0f);
        defineContinuous(1, "BASS",     "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(2, "MID",      "%", 0.60f, 0.0f, 100.0f);
        defineContinuous(3, "TREBLE",   "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(4, "LEVEL",    "%", 0.60f, 0.0f, 100.0f);
        defineContinuous(5, "PRESENCE", "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(6, "TIGHT",    "%", 0.40f, 0.0f, 100.0f);
        defineEnum3     (7, "CLIP",     0, "LED GUV", "SI CRUNCH", "BE-OD");
    }

    void init() override {
        tightHpf_.reset();
        interHpf_.reset();
        tmb_.reset();
        presShelf_.reset();
        cabLpf_.reset();
        clip1_.reset();
        clip2_.reset();
        os1_.reset();
        os2_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float gain     = smoothParam(0, 0.06f);
        const float bass     = smoothParam(1, 0.06f);
        const float mid      = smoothParam(2, 0.06f);
        const float treble   = smoothParam(3, 0.06f);
        const float level    = smoothParam(4, 0.06f);
        const float presence = smoothParam(5, 0.06f);
        const float tight    = smoothParam(6, 0.06f);
        const int   clipMode = getDiscreteParam(7);

        // BE-OD / Guv'nor pre-gain Tight HPF
        tightHpf_.setHighPass(55.0f + 260.0f * tight, 0.7071f);
        interHpf_.setHighPass(120.0f, 0.7071f);

        // Authentic bilinear Yeh-Dempsey Marshall Plexi TMB tone stack!
        tmb_.update(ToneStackModel::MarshallPlexi, bass, mid, treble);
        presShelf_.setHighShelf(3100.0f, 0.75f, (presence - 0.5f) * 14.0f);
        cabLpf_.setLowPass(5600.0f, 0.75f);

        const ClipTopology topo2 = (clipMode == 1) ? ClipTopology::SiliconDiode : ClipTopology::LedHard;
        const float modeBoost = (clipMode == 2) ? 1.65f : (clipMode == 1) ? 1.25f : 1.0f;
        const float g1 = (2.0f + 12.0f * gain) * modeBoost;
        const float g2 = (1.6f + 14.0f * gain * gain) * modeBoost;
        const float outGain = 0.14f + 0.65f * level;

        for (int i = 0; i < sampleCount; ++i) {
            float s = tightHpf_.process(inLeft[i]);
            s = clip1_.process2x(ClipTopology::TubeTriode, s * g1, os1_);
            s = interHpf_.process(s);
            s = clip2_.process2x(topo2, s * g2, os2_);
            s = tmb_.process(s);
            s = cabLpf_.process(presShelf_.process(s));

            const float y = dc_.process(softOutputLimit(s * outGain));
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad       tightHpf_, interHpf_, presShelf_, cabLpf_;
    TmbToneStack tmb_;
    AdaaClipper  clip1_, clip2_;
    HalfBand2x   os1_, os2_;
    DcBlocker    dc_;
};

// ============================================================================
// 17. Modern Metal (Revv G3 / Horizon Precision Drive / Tight Metal)
// ============================================================================
class ModernMetalEngine final : public PedalModel {
public:
    ModernMetalEngine()
        : PedalModel(EngineId::ModernMetal, "modern_metal", "Modern Metal",
                     CategoryId::Distortion, false) {
        defineContinuous(0, "GAIN",   "%", 0.72f, 0.0f, 100.0f);
        defineContinuous(1, "BASS",   "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(2, "MID",    "%", 0.50f, 0.0f, 100.0f);
        defineContinuous(3, "TREBLE", "%", 0.60f, 0.0f, 100.0f);
        defineContinuous(4, "VOLUME", "%", 0.58f, 0.0f, 100.0f);
        defineContinuous(5, "TIGHT",  "%", 0.60f, 0.0f, 100.0f);
        defineContinuous(6, "GATE",   "%", 0.45f, 0.0f, 100.0f);
        defineEnum3     (7, "AGGR",   1, "BLUE", "RED", "ATTACK");
    }

    void init() override {
        tightHpf_.reset();
        aggrPeak_.reset();
        interHpf_.reset();
        tmb_.reset();
        cabLpf_.reset();
        stage1_.reset();
        stage2_.reset();
        stage3_.reset();
        os1_.reset();
        os2_.reset();
        os3_.reset();
        gate_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float gain   = smoothParam(0, 0.06f);
        const float bass   = smoothParam(1, 0.06f);
        const float mid    = smoothParam(2, 0.06f);
        const float treble = smoothParam(3, 0.06f);
        const float volume = smoothParam(4, 0.06f);
        const float tight  = smoothParam(5, 0.06f);
        const float gate   = smoothParam(6, 0.06f);
        const int   aggr   = getDiscreteParam(7);

        // Razor-tight pre-gain HPF (65..430 Hz) keeps palm-mutes surgical
        tightHpf_.setHighPass(65.0f + 365.0f * tight, 0.72f);
        const float aggrFc = (aggr == 2) ? 2200.0f : (aggr == 1) ? 1550.0f : 1100.0f;
        const float aggrDb = (aggr == 2) ? 6.5f    : (aggr == 1) ? 5.0f    : 2.5f;
        aggrPeak_.setPeak(aggrFc, 1.05f, aggrDb);
        interHpf_.setHighPass(145.0f, 0.7071f);

        // Authentic bilinear Yeh-Dempsey Mesa Rectifier TMB tone stack!
        tmb_.update(ToneStackModel::MesaRecto, bass, mid, treble);
        cabLpf_.setLowPass(5400.0f, 0.80f);

        const float aggrMul = (aggr == 1) ? 1.45f : (aggr == 2) ? 1.25f : 1.0f;
        const float g1 = (2.5f + 12.0f * gain) * aggrMul;
        const float g2 = (1.8f + 11.0f * gain) * aggrMul;
        const float g3 = 1.6f + 6.0f * gain * gain;
        const float outGain = 0.16f + 0.88f * volume;

        for (int i = 0; i < sampleCount; ++i) {
            float s = gate_.process(inLeft[i], gate);
            s = aggrPeak_.process(tightHpf_.process(s));
            // Cascaded JFET -> TubeTriode -> SiliconDiode modern metal gain architecture
            s = stage1_.process2x(ClipTopology::JfetCascade,  s * g1, os1_);
            s = interHpf_.process(s);
            s = stage2_.process2x(ClipTopology::TubeTriode,   s * g2, os2_);
            s = stage3_.process2x(ClipTopology::SiliconDiode, s * g3, os3_);
            s = cabLpf_.process(tmb_.process(s));

            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad       tightHpf_, aggrPeak_, interHpf_, cabLpf_;
    TmbToneStack tmb_;
    AdaaClipper  stage1_, stage2_, stage3_;
    HalfBand2x   os1_, os2_, os3_;
    InlineGate   gate_;
    DcBlocker    dc_;
};

// ============================================================================
// 18. Big Muff Pi (Triangle / Ram's Head / Green Russian / Op-Amp + Wicker)
// ============================================================================
class BigMuffEngine final : public PedalModel {
public:
    BigMuffEngine()
        : PedalModel(EngineId::BigMuff, "big_muff", "Big Muff Pi",
                     CategoryId::Fuzz, false) {
        defineContinuous(0, "SUSTAIN", "%", 0.70f, 0.0f, 100.0f);
        defineContinuous(1, "TONE",    "%", 0.50f, 0.0f, 100.0f);
        defineContinuous(2, "VOLUME",  "%", 0.60f, 0.0f, 100.0f);
        defineEnum4     (3, "ERA",     0, "TRIANGLE", "RAMS HD", "RUSSIAN", "OP-AMP");
        defineToggle    (4, "WICKER",  false, "SCOOP", "FLAT MID");
        defineContinuous(5, "GATE",    "%", 0.00f, 0.0f, 100.0f);
    }

    void init() override {
        inHpf_.reset();
        stage1Lpf_.reset();
        stage2Lpf_.reset();
        muffTone_.reset();
        postLpf_.reset();
        clip1_.reset();
        clip2_.reset();
        os1_.reset();
        os2_.reset();
        gate_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float sustain = smoothParam(0, 0.06f);
        const float tone    = smoothParam(1, 0.06f);
        const float volume  = smoothParam(2, 0.06f);
        const int   era     = getDiscreteParam(3);
        const bool  wicker  = (getDiscreteParam(4) != 0);
        const float gateAmt = smoothParam(5, 0.06f);

        // Era-specific coupling caps & feedback capacitor rolloff
        // 0=Triangle, 1=Ram's Head, 2=Green Russian, 3=Op-Amp
        const float hpFc = (era == 2) ? 42.0f : (era == 3) ? 95.0f : (era == 1) ? 80.0f : 65.0f;
        const float fbFc = (era == 2) ? 3600.0f : (era == 3) ? 5200.0f : (era == 1) ? 4400.0f : 4100.0f;
        inHpf_.setHighPass(hpFc, 0.7071f);
        stage1Lpf_.setLowPass(fbFc, 0.7071f);
        stage2Lpf_.setLowPass(fbFc * 0.92f, 0.7071f);
        postLpf_.setLowPass(6200.0f, 0.7071f);

        // Map era to BigMuffToneStack variant (0=Triangle/Ram's, 1=Russian, 2=Op-Amp)
        const int toneVariant = (era == 2) ? 1 : (era == 3) ? 2 : 0;
        muffTone_.update(tone, toneVariant, wicker);

        const ClipTopology topo1 = (era == 3) ? ClipTopology::LedHard : ClipTopology::SiliconDiode;
        const ClipTopology topo2 = (era == 1) ? ClipTopology::AsymDiode : ClipTopology::SiliconDiode;
        const float g1 = 2.8f + 20.0f * sustain;
        const float g2 = 2.5f + 22.0f * sustain * sustain;
        const float outGain = 0.16f + 0.88f * volume;

        for (int i = 0; i < sampleCount; ++i) {
            float s = gate_.process(inLeft[i], gateAmt);
            s = inHpf_.process(s);
            // Stage 2: First diode-feedback transistor clipping amplifier + violin LPF
            s = clip1_.process2x(topo1, s * g1, os1_);
            s = stage1Lpf_.process(s);
            // Stage 3: Second cascaded clipping amplifier -> massive sustaining wall of fuzz
            s = clip2_.process2x(topo2, s * g2, os2_);
            s = stage2Lpf_.process(s);
            // Stage 4: Authentic Big Muff passive RC HPF/LPF tone stack + recovery stage
            s = postLpf_.process(muffTone_.process(s));

            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad           inHpf_, stage1Lpf_, stage2Lpf_, postLpf_;
    BigMuffToneStack muffTone_;
    AdaaClipper      clip1_, clip2_;
    HalfBand2x       os1_, os2_;
    InlineGate       gate_;
    DcBlocker        dc_;
};

// ============================================================================
// 19. Fuzz Face (Dallas Arbiter NKT275 Germanium & BC108 Silicon w/ Cleanup)
// ============================================================================
class FuzzFaceEngine final : public PedalModel {
public:
    FuzzFaceEngine()
        : PedalModel(EngineId::FuzzFace, "fuzz_face", "Fuzz Face",
                     CategoryId::Fuzz, false) {
        defineContinuous(0, "FUZZ",    "%", 0.80f, 0.0f, 100.0f);
        defineContinuous(1, "VOLUME",  "%", 0.65f, 0.0f, 100.0f);
        defineContinuous(2, "BIAS",    "%", 0.50f, 0.0f, 100.0f);
        defineToggle    (3, "TRANS",   false, "NKT275 GE", "BC108 SI");
        defineContinuous(4, "CLEANUP", "%", 0.00f, 0.0f, 100.0f);
        defineContinuous(5, "TONE",    "%", 0.55f, 0.0f, 100.0f);
    }

    void init() override {
        cleanupSparkle_.reset();
        warmLpf_.reset();
        toneLpf_.reset();
        q1_.reset();
        q2_.reset();
        os1_.reset();
        os2_.reset();
        dc_.reset();
        sagEnv_ = 0.0f;
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float fuzz    = smoothParam(0, 0.06f);
        const float volume  = smoothParam(1, 0.06f);
        const float bias    = smoothParam(2, 0.06f);
        const bool  isSi    = (getDiscreteParam(3) != 0);
        const float cleanup = smoothParam(4, 0.06f);
        const float tone    = smoothParam(5, 0.06f);

        // Simulated guitar volume-knob rollback: drops input gain while restoring chime!
        const float inAtten = 1.0f - 0.82f * cleanup;
        cleanupSparkle_.setHighShelf(2400.0f, 0.72f, cleanup * 6.5f);

        // NKT275 Germanium rolls off sweeter & darker than bright BC108 Silicon
        warmLpf_.setLowPass(isSi ? 5600.0f : 3800.0f, 0.70f);
        toneLpf_.setLowPass(1400.0f + 5600.0f * tone * tone, 0.7071f);

        const ClipTopology topo1 = isSi ? ClipTopology::JfetCascade : ClipTopology::GermaniumDiode;
        const ClipTopology topo2 = isSi ? ClipTopology::AsymDiode   : ClipTopology::GermaniumDiode;
        const float g1 = (isSi ? 3.5f : 2.6f) * (0.45f + 2.8f * fuzz);
        const float g2 = (isSi ? 4.2f : 3.2f) * (0.50f + 4.0f * fuzz * fuzz);
        // Bias < 0.5 starves Q2 collector (spitting dying-battery velcro!)
        const float biasOffset = (0.5f - bias) * 0.75f;
        const float outGain    = 0.18f + 1.05f * volume;

        for (int i = 0; i < sampleCount; ++i) {
            float x = cleanupSparkle_.process(inLeft[i] * inAtten);

            // Dynamic collector sag / bias shift
            const float ax = fabsf(x);
            const float c = (ax > sagEnv_) ? 0.008f : 0.0004f;
            sagEnv_ = saFlushDenormal(sagEnv_ + c * (ax - sagEnv_));
            const float dynShift = biasOffset - 0.35f * sagEnv_;

            float s = q1_.process2x(topo1, x * g1 + 0.3f * dynShift, os1_);
            s = q2_.process2x(topo2, s * g2 + dynShift, os2_);
            // Starved bias subtly gates tiny signals like an under-biased Ge transistor
            if (bias < 0.35f) {
                const float starve = (0.35f - bias) * 0.16f;
                const float mag = fabsf(s);
                s = (mag > starve) ? (s - ((s >= 0.0f) ? starve : -starve)) : 0.0f;
            }
            s = toneLpf_.process(warmLpf_.process(s));

            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      cleanupSparkle_, warmLpf_, toneLpf_;
    AdaaClipper q1_, q2_;
    HalfBand2x  os1_, os2_;
    DcBlocker   dc_;
    float       sagEnv_ = 0.0f;
};

// ============================================================================
// 20. Tone Bender (Sola Sound Tone Bender MkII 3-Ge / MkIII)
// ============================================================================
class ToneBenderEngine final : public PedalModel {
public:
    ToneBenderEngine()
        : PedalModel(EngineId::ToneBender, "tone_bender", "Tone Bender",
                     CategoryId::Fuzz, false) {
        defineContinuous(0, "ATTACK",  "%", 0.75f, 0.0f, 100.0f);
        defineContinuous(1, "LEVEL",   "%", 0.65f, 0.0f, 100.0f);
        defineContinuous(2, "TONE",    "%", 0.55f, 0.0f, 100.0f);
        defineToggle    (3, "CIRCUIT", false, "MKII 3-GE", "MKIII");
        defineContinuous(4, "BIAS",    "%", 0.50f, 0.0f, 100.0f);
    }

    void init() override {
        inHpf_.reset();
        snarlPeak_.reset();
        tiltLow_.reset();
        tiltHigh_.reset();
        postLpf_.reset();
        q1_.reset();
        q2_.reset();
        os1_.reset();
        os2_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float attack = smoothParam(0, 0.06f);
        const float level  = smoothParam(1, 0.06f);
        const float tone   = smoothParam(2, 0.06f);
        const bool  isMk3  = (getDiscreteParam(3) != 0);
        const float bias   = smoothParam(4, 0.06f);

        // MkII has raw 1.3 kHz British upper-mid snarl; MkIII has wider passive tilt tone
        inHpf_.setHighPass(isMk3 ? 85.0f : 120.0f, 0.7071f);
        snarlPeak_.setPeak(1320.0f, 1.05f, isMk3 ? 2.5f : 5.5f);
        const float tiltRange = isMk3 ? 14.0f : 7.5f;
        tiltLow_.setLowShelf(320.0f, 0.70f, (0.5f - tone) * tiltRange);
        tiltHigh_.setHighShelf(2200.0f, 0.70f, (tone - 0.5f) * tiltRange);
        postLpf_.setLowPass(5000.0f, 0.72f);

        const float g1 = 3.2f + 16.0f * attack;
        const float g2 = 2.8f + 18.0f * attack * attack;
        const float biasOff = (bias - 0.5f) * 0.45f;
        const float outGain = 0.18f + 1.00f * level;

        for (int i = 0; i < sampleCount; ++i) {
            float s = snarlPeak_.process(inHpf_.process(inLeft[i]));
            // 3-transistor cascaded OC75 Ge -> asymmetric sputter decay
            s = q1_.process2x(ClipTopology::GermaniumDiode, s * g1 + biasOff, os1_);
            s = q2_.process2x(isMk3 ? ClipTopology::SiliconDiode : ClipTopology::AsymDiode,
                              s * g2 - 0.4f * biasOff, os2_);
            s = postLpf_.process(tiltHigh_.process(tiltLow_.process(s)));

            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      inHpf_, snarlPeak_, tiltLow_, tiltHigh_, postLpf_;
    AdaaClipper q1_, q2_;
    HalfBand2x  os1_, os2_;
    DcBlocker   dc_;
};

// ============================================================================
// 21. Octave Fuzz (Tycobrahe Octavia / Univox SuperFuzz / Foxx Tone Machine)
// ============================================================================
class OctaveFuzzEngine final : public PedalModel {
public:
    OctaveFuzzEngine()
        : PedalModel(EngineId::OctaveFuzz, "octave_fuzz", "Octave Fuzz",
                     CategoryId::Fuzz, false) {
        defineContinuous(0, "FUZZ",      "%", 0.75f, 0.0f, 100.0f);
        defineContinuous(1, "OCTAVE",    "%", 0.80f, 0.0f, 100.0f);
        defineContinuous(2, "TONE",      "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(3, "LEVEL",     "%", 0.62f, 0.0f, 100.0f);
        defineEnum3     (4, "VOICE",     0, "OCTAVIA", "SUPERFUZZ", "FOXX");
        defineToggle    (5, "MID SCOOP", false, "FLAT", "SCOOP");
    }

    void init() override {
        rectBp_.reset();
        midScoop_.reset();
        toneLpf_.reset();
        fuzzClip_.reset();
        octRect_.reset();
        osFuzz_.reset();
        osOct_.reset();
        octDc_.reset();
        outDc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float fuzz   = smoothParam(0, 0.06f);
        const float octave = smoothParam(1, 0.06f);
        const float tone   = smoothParam(2, 0.06f);
        const float level  = smoothParam(3, 0.06f);
        const int   voice  = getDiscreteParam(4);
        const bool  scoop  = (getDiscreteParam(5) != 0);

        // Pre-rectifier voicing focuses fundamental for singing upper-octave bloom
        rectBp_.setBandPass((voice == 1) ? 950.0f : 720.0f, 0.55f);
        // Univox SuperFuzz iconic 1 kHz mid-scoop switch (-13 dB)
        const float scoopDb = scoop ? -13.0f : ((voice == 1) ? -5.0f : 0.0f);
        midScoop_.setPeak(1000.0f, 1.20f, scoopDb);
        toneLpf_.setLowPass(1400.0f + 5600.0f * tone * tone, 0.72f);

        const ClipTopology fuzzTopo = (voice == 1) ? ClipTopology::SiliconDiode
                                    : (voice == 2) ? ClipTopology::GermaniumDiode
                                    : ClipTopology::AsymDiode;
        const float preGain = 2.5f + 28.0f * fuzz * fuzz;
        const float outGain = 0.14f + 0.62f * level;

        for (int i = 0; i < sampleCount; ++i) {
            const float x = inLeft[i];
            // Parallel raw fuzz + analog transformer FullWaveOctave rectifier!
            const float fz = fuzzClip_.process2x(fuzzTopo, x * preGain, osFuzz_);

            const float rectIn = (voice == 0) ? (0.45f * x + 0.90f * rectBp_.process(x)) : x;
            // FullWaveOctave outputs rectified 2f harmonics -> immediately DC-blocked!
            float oct = octRect_.process2x(ClipTopology::FullWaveOctave, rectIn * (2.0f + 16.0f * fuzz), osOct_);
            oct = octDc_.process(oct) * 1.35f;

            float mix = (1.0f - 0.55f * octave) * fz + octave * oct;
            mix = toneLpf_.process(midScoop_.process(mix));

            const float y = outDc_.process(softOutputLimit(mix * outGain));
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      rectBp_, midScoop_, toneLpf_;
    AdaaClipper fuzzClip_, octRect_;
    HalfBand2x  osFuzz_, osOct_;
    DcBlocker   octDc_, outDc_;
};

// ============================================================================
// 22. Fuzz Factory (Z.Vex Fuzz Factory — Gate/Comp/Drive/Stab Self-Oscillation!)
// ============================================================================
class FuzzFactoryEngine final : public PedalModel {
public:
    FuzzFactoryEngine()
        : PedalModel(EngineId::FuzzFactory, "fuzz_factory", "Fuzz Factory",
                     CategoryId::Fuzz, false) {
        defineContinuous(0, "DRIVE",  "%", 0.75f, 0.0f, 100.0f);
        defineContinuous(1, "GATE",   "%", 0.35f, 0.0f, 100.0f);
        defineContinuous(2, "COMP",   "%", 0.45f, 0.0f, 100.0f);
        defineContinuous(3, "STAB",   "%", 0.85f, 0.0f, 100.0f);
        defineContinuous(4, "VOLUME", "%", 0.55f, 0.0f, 100.0f);
        defineEnum3     (5, "SUB",    1, "FAT 1", "NORM", "SUB 2");
    }

    void init() override {
        inHpf_.reset();
        outLpf_.reset();
        clip1_.reset();
        clip2_.reset();
        os1_.reset();
        os2_.reset();
        dc_.reset();
        env_      = 0.0f;
        oscPhase_ = 0.0f;
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float drive  = smoothParam(0, 0.06f);
        const float gate   = smoothParam(1, 0.06f);
        const float comp   = smoothParam(2, 0.06f);
        const float stab   = smoothParam(3, 0.06f);
        const float volume = smoothParam(4, 0.06f);
        const int   subMod = getDiscreteParam(5);

        // Fat Fuzz Factory sub-switch shifts coupling cap & oscillation octave
        const float hpFc = (subMod == 0) ? 45.0f : (subMod == 2) ? 30.0f : 95.0f;
        const float oscOctMul = (subMod == 0) ? 0.5f : (subMod == 2) ? 0.25f : 1.0f;
        inHpf_.setHighPass(hpFc, 0.7071f);
        outLpf_.setLowPass(5400.0f, 0.72f);

        const float preGain = 3.0f + 34.0f * drive * drive;
        // Self-oscillation kicks in authentically when STAB < 0.72 (voltage-starved feedback loop!)
        const float unstab  = (stab < 0.72f) ? ((0.72f - stab) / 0.72f) : 0.0f;
        // Oscillation pitch swept by STAB, COMP, and GATE just like the real 5-knob interaction
        const float oscFreq = (190.0f + 1650.0f * stab + 520.0f * (1.0f - comp) + 340.0f * gate) * oscOctMul;
        const float oscInc  = kTwoPi * saClampf(oscFreq, 45.0f, 3600.0f) / kFs;
        const float outGain = 0.14f + 0.82f * volume;

        for (int i = 0; i < sampleCount; ++i) {
            const float x = inHpf_.process(inLeft[i]);

            // Envelope tracks guitar input for Comp squash, Velcro Gate, and Oscillation ducking
            const float ax = fabsf(x);
            const float ec = (ax > env_) ? 0.035f : 0.0009f;
            env_ = saFlushDenormal(env_ + ec * (ax - env_));

            // Advance self-oscillation phase (slightly frequency-pulled by guitar signal!)
            oscPhase_ += oscInc * (1.0f + 0.45f * x);
            if (oscPhase_ >= kTwoPi) oscPhase_ -= kTwoPi;
            if (oscPhase_ < 0.0f)    oscPhase_ += kTwoPi;

            // Oscillation blooms when guitar stops (gated slightly if GATE is dimed)
            const float oscDuck = 1.0f / (1.0f + 14.0f * env_);
            const float oscGate = 1.0f - 0.75f * gate;
            const float selfOsc = unstab * oscDuck * oscGate * 0.22f * sinf(oscPhase_);

            // COMP knob dynamically pinches/squashes transistor gain & bias
            const float compSquash = 1.0f / (1.0f + comp * 14.0f * env_);
            const float biasPinch  = (comp * 0.45f + unstab * 0.25f) * (1.0f - 0.6f * compSquash);

            float s = (x * preGain * (0.45f + 0.85f * compSquash)) + selfOsc * 6.0f;
            s = clip1_.process2x(ClipTopology::GermaniumDiode, s + biasPinch, os1_);

            // Hard Velcro Gate chokes low-amplitude decay into sputtering rips
            const float gateThresh = gate * gate * 0.14f;
            if (gateThresh > 0.001f) {
                const float mag = fabsf(s);
                s = (mag > gateThresh) ? (s - ((s >= 0.0f) ? gateThresh : -gateThresh)) : 0.0f;
            }

            s = clip2_.process2x(ClipTopology::AsymDiode, s * (2.2f + 3.0f * drive), os2_);
            s = outLpf_.process(s);

            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      inHpf_, outLpf_;
    AdaaClipper clip1_, clip2_;
    HalfBand2x  os1_, os2_;
    DcBlocker   dc_;
    float       env_      = 0.0f;
    float       oscPhase_ = 0.0f;
};

// ============================================================================
// 23. Woolly Bass Fuzz (Z.Vex Woolly Mammoth / EHX Bass Big Muff)
// ============================================================================
class WoollyBassFuzzEngine final : public PedalModel {
public:
    WoollyBassFuzzEngine()
        : PedalModel(EngineId::WoollyBassFuzz, "woolly_bass_fuzz", "Woolly Bass Fuzz",
                     CategoryId::Fuzz, false) {
        defineContinuous(0, "WOOL",      "%", 0.75f, 0.0f, 100.0f);
        defineContinuous(1, "PINCH",     "%", 0.50f, 0.0f, 100.0f);
        defineContinuous(2, "EQ",        "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(3, "OUTPUT",    "%", 0.65f, 0.0f, 100.0f);
        defineContinuous(4, "DRY BLEND", "%", 0.30f, 0.0f, 100.0f);
        defineToggle    (5, "SUB BOOST", true, "OFF", "BASS BST");
    }

    void init() override {
        subLpf_.reset();
        subBoost_.reset();
        fuzzEq_.reset();
        clip1_.reset();
        clip2_.reset();
        os1_.reset();
        os2_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float wool     = smoothParam(0, 0.06f);
        const float pinch    = smoothParam(1, 0.06f);
        const float eq       = smoothParam(2, 0.06f);
        const float output   = smoothParam(3, 0.06f);
        const float dryBlend = smoothParam(4, 0.06f);
        const bool  subBoost = (getDiscreteParam(5) != 0);

        // Sub-preserving low-pass & Bass Big Muff sub boost
        subLpf_.setLowPass(170.0f, 0.7071f);
        subBoost_.setLowShelf(85.0f, 0.75f, subBoost ? 6.5f : 0.0f);
        // EQ sweeps from thick woolly synth-sub (650 Hz) to snarling bass grind (4.8 kHz)
        fuzzEq_.setLowPass(650.0f + 4200.0f * eq * eq, 0.75f);

        const float preGain  = 3.0f + 32.0f * wool * wool;
        // PINCH adds asymmetric pulse-width bias shift before hard clipping -> iconic Mammoth synth-wool!
        const float pwBias   = pinch * 0.85f;
        const float pinchGate = pinch * 0.045f;
        const float outGain  = 0.18f + 0.98f * output;

        for (int i = 0; i < sampleCount; ++i) {
            const float dry = inLeft[i];
            const float cleanSub = subLpf_.process(dry);

            float s = clip1_.process2x(ClipTopology::JfetCascade,  dry * preGain + pwBias, os1_);
            // Subtle wool gate when Pinch is cranked
            if (pinchGate > 0.002f) {
                const float mag = fabsf(s);
                s = (mag > pinchGate) ? (s - ((s >= 0.0f) ? pinchGate : -pinchGate)) : 0.0f;
            }
            s = clip2_.process2x(ClipTopology::SiliconDiode, s * (2.0f + 6.0f * wool), os2_);
            s = fuzzEq_.process(s);

            // Preserve sub fundamentals + blend parallel clean bass signal!
            float wet = subBoost_.process(s + (subBoost ? 0.32f * cleanSub : 0.12f * cleanSub));
            float mix = (1.0f - dryBlend) * wet + dryBlend * dry;

            const float y = softOutputLimit(dc_.process(mix) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      subLpf_, subBoost_, fuzzEq_;
    AdaaClipper clip1_, clip2_;
    HalfBand2x  os1_, os2_;
    DcBlocker   dc_;
};

} // namespace

// ============================================================================
// Factory Functions (EngineId 12..23)
// ============================================================================

PedalModel* createEngine_ProCoRat()       { return new ProCoRatEngine(); }
PedalModel* createEngine_BossDs1()        { return new BossDs1Engine(); }
PedalModel* createEngine_MetalZone()      { return new MetalZoneEngine(); }
PedalModel* createEngine_Hm2Chainsaw()    { return new Hm2ChainsawEngine(); }
PedalModel* createEngine_MarshallDist()   { return new MarshallDistEngine(); }
PedalModel* createEngine_ModernMetal()    { return new ModernMetalEngine(); }
PedalModel* createEngine_BigMuff()        { return new BigMuffEngine(); }
PedalModel* createEngine_FuzzFace()       { return new FuzzFaceEngine(); }
PedalModel* createEngine_ToneBender()     { return new ToneBenderEngine(); }
PedalModel* createEngine_OctaveFuzz()     { return new OctaveFuzzEngine(); }
PedalModel* createEngine_FuzzFactory()    { return new FuzzFactoryEngine(); }
PedalModel* createEngine_WoollyBassFuzz() { return new WoollyBassFuzzEngine(); }

} // namespace DspEffects
