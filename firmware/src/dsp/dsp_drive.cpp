// ============================================================================
// Scentless Apprentice V3 — White-Box Overdrive & Boost/Preamp Engines (0..11)
// All 12 factory engines modeled from authentic analog schematics using
// 2x oversampled ADAA1 circuit clippers, real pre/post EQ topologies, DC
// blocking, and zero heap allocation in process().
// ============================================================================

#include "dsp_engines_internal.h"
#include "dsp_primitives.h"
#include <math.h>

namespace DspEffects {

using namespace DspPrim;

namespace {

// Gentle protective output ceiling preventing harsh DAC wrap while preserving dynamics
static inline float softOutputLimit(float x) {
    if (!isfinite(x)) return 0.0f;
    // Linear up to ~0.75, smooth tanh knee toward +/-0.95
    if (fabsf(x) <= 0.72f) return saFlushDenormal(x);
    const float sgn = (x >= 0.0f) ? 1.0f : -1.0f;
    const float excess = fabsf(x) - 0.72f;
    return saFlushDenormal(sgn * (0.72f + 0.23f * tanhf(excess / 0.23f)));
}

// ============================================================================
// 0. Tube Screamer (Ibanez TS808 / TS9 / Boss SD-1 / Maxon OD808 / EQD Plumes)
// ============================================================================
class TubeScreamerEngine final : public PedalModel {
public:
    TubeScreamerEngine()
        : PedalModel(EngineId::TubeScreamer, "tube_screamer", "Tube Screamer",
                     CategoryId::Overdrive, false) {
        defineContinuous(0, "DRIVE",     "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(1, "TONE",      "%", 0.50f, 0.0f, 100.0f);
        defineContinuous(2, "LEVEL",     "%", 0.65f, 0.0f, 100.0f);
        defineEnum3     (3, "CLIP",      0, "SYM SI", "ASYM SD1", "LED");
        defineContinuous(4, "MID HUMP",  "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(5, "CLEAN MIX", "%", 0.00f, 0.0f, 100.0f);
        defineContinuous(6, "BASS CUT",  "%", 0.55f, 0.0f, 100.0f);
        defineToggle    (7, "HEADROOM",  false, "9V", "18V");
    }

    void init() override {
        preHpf_.reset();
        midHump_.reset();
        toneShelf_.reset();
        postLpf_.reset();
        clip_.reset();
        os_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float drive    = smoothParam(0, 0.06f);
        const float tone     = smoothParam(1, 0.06f);
        const float level    = smoothParam(2, 0.06f);
        const int   clipMode = getDiscreteParam(3);
        const float midHump  = smoothParam(4, 0.06f);
        const float cleanMix = smoothParam(5, 0.06f);
        const float bassCut  = smoothParam(6, 0.06f);
        const bool  hr18v    = (getDiscreteParam(7) != 0);

        // Authentic TS808 720 Hz non-inverting op-amp topology:
        // H(s) = 1 + Z_f / Z_i -> bass stays >= unity while >720 Hz gets boosted into diodes!
        const float hpFc = 220.0f + 780.0f * bassCut; // ~650-720 Hz at default
        preHpf_.setHighPass(hpFc, 0.52f);
        midHump_.setPeak(720.0f, 0.85f, 3.0f + midHump * 8.0f);

        // Active TS808 RC tone stage (723 Hz..4.6 kHz)
        const float toneFc = 1050.0f + 3600.0f * tone * tone;
        toneShelf_.setHighShelf(1600.0f, 0.70f, (tone - 0.5f) * 14.0f);
        postLpf_.setLowPass(toneFc + 1500.0f, 0.72f);

        const ClipTopology topo = (clipMode == 1) ? ClipTopology::AsymDiode
                                : (clipMode == 2) ? ClipTopology::LedHard
                                : ClipTopology::SiliconDiode;
        const float hr = hr18v ? 1.55f : 1.0f;
        const float preGain = (2.8f + 24.0f * drive * drive) / hr;
        const float outGain = (0.25f + 1.05f * level) * (hr18v ? 1.08f : 1.0f);

        for (int i = 0; i < sampleCount; ++i) {
            const float dry = inLeft[i];
            const float hp  = preHpf_.process(dry);
            // Non-inverting op-amp drives diodes with unity low-end + boosted >720 Hz mids
            float driveIn = midHump_.process(dry * 1.15f + hp * preGain);

            const float clipped = clip_.process2x(topo, driveIn, os_) * hr;
            float wet = clipped + 0.14f * dry;
            wet = toneShelf_.process(wet);
            wet = postLpf_.process(wet);

            float y = (1.0f - cleanMix) * wet + cleanMix * dry;
            y = dc_.process(softOutputLimit(y * outGain));
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      preHpf_, midHump_, toneShelf_, postLpf_;
    AdaaClipper clip_;
    HalfBand2x  os_;
    DcBlocker   dc_;
};

// ============================================================================
// 1. Klon Centaur (Klon Gold / EHX Soul Food / Wampler Tumnus)
// ============================================================================
class KlonCentaurEngine final : public PedalModel {
public:
    KlonCentaurEngine()
        : PedalModel(EngineId::KlonCentaur, "klon_centaur", "Klon Centaur",
                     CategoryId::Overdrive, false) {
        defineContinuous(0, "GAIN",      "%", 0.45f, 0.0f, 100.0f);
        defineContinuous(1, "TREBLE",    "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(2, "OUTPUT",    "%", 0.65f, 0.0f, 100.0f);
        defineEnum3     (3, "DIODE",     0, "1N34A GE", "SILICON", "LED");
        defineContinuous(4, "BASS",      "%", 0.50f, 0.0f, 100.0f);
        defineContinuous(5, "CLEAN BLD", "%", 0.50f, 0.0f, 100.0f);
        defineToggle    (6, "CHARGEPMP", true, "9V", "18V");
    }

    void init() override {
        odHpf_.reset();
        odMid_.reset();
        cleanWarm_.reset();
        trebleShelf_.reset();
        bassShelf_.reset();
        postLpf_.reset();
        clip_.reset();
        os_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float gain     = smoothParam(0, 0.06f);
        const float treble   = smoothParam(1, 0.06f);
        const float output   = smoothParam(2, 0.06f);
        const int   diodeIdx = getDiscreteParam(3);
        const float bass     = smoothParam(4, 0.06f);
        const float cleanBld = smoothParam(5, 0.06f);
        const bool  cp18v    = (getDiscreteParam(6) != 0);

        // Overdrive branch: gentle 260 Hz HPF + iconic ~1.05 kHz Klon upper-mid focus
        odHpf_.setHighPass(260.0f, 0.52f);
        odMid_.setPeak(1050.0f, 0.85f, 6.0f);
        cleanWarm_.setLowShelf(380.0f, 0.70f, 2.0f);

        // Active Klon 1.6 kHz shelving treble + Tumnus bass weight
        trebleShelf_.setHighShelf(1600.0f, 0.72f, (treble - 0.5f) * 20.0f);
        bassShelf_.setLowShelf(135.0f, 0.72f, (bass - 0.5f) * 14.0f);
        postLpf_.setLowPass(6200.0f, 0.7071f);

        const ClipTopology topo = (diodeIdx == 1) ? ClipTopology::SiliconDiode
                                : (diodeIdx == 2) ? ClipTopology::LedHard
                                : ClipTopology::GermaniumDiode;
        const float hr = cp18v ? 1.45f : 1.0f;

        // Authentic Klon dual-gang pot crossfades clean buffer out as overdrive path rises
        const float cleanLevel = (1.0f - 0.75f * gain) * (0.65f + 1.35f * cleanBld);
        const float odDrive    = (3.2f + 28.0f * gain * gain) / hr;
        const float odMix      = 0.45f + 1.05f * gain;
        const float outGain    = 0.28f + 1.15f * output;

        for (int i = 0; i < sampleCount; ++i) {
            const float x = inLeft[i];
            const float cleanPath = cleanWarm_.process(x) * cleanLevel;

            float od = odMid_.process(0.35f * x + odHpf_.process(x));
            od = clip_.process2x(topo, od * odDrive, os_) * hr * odMix;

            float sum = cleanPath + od;
            sum = bassShelf_.process(trebleShelf_.process(sum));
            sum = postLpf_.process(sum);

            const float y = dc_.process(softOutputLimit(sum * outGain));
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      odHpf_, odMid_, cleanWarm_, trebleShelf_, bassShelf_, postLpf_;
    AdaaClipper clip_;
    HalfBand2x  os_;
    DcBlocker   dc_;
};

// ============================================================================
// 2. Bluesbreaker (Marshall Bluesbreaker MkI / King of Tone / Morning Glory)
// ============================================================================
class BluesbreakerEngine final : public PedalModel {
public:
    BluesbreakerEngine()
        : PedalModel(EngineId::Bluesbreaker, "bluesbreaker", "Bluesbreaker",
                     CategoryId::Overdrive, false) {
        defineContinuous(0, "DRIVE",     "%", 0.45f, 0.0f, 100.0f);
        defineContinuous(1, "TONE",      "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(2, "VOLUME",    "%", 0.65f, 0.0f, 100.0f);
        defineEnum3     (3, "MODE",      0, "OD", "BOOST", "DIST");
        defineToggle    (4, "BRIGHT",    false, "OFF", "ON");
        defineContinuous(5, "PRESENCE",  "%", 0.50f, 0.0f, 100.0f);
        defineToggle    (6, "HIGH GAIN", false, "NORM", "HI-GAIN");
    }

    void init() override {
        inHpf_.reset();
        toneLpf_.reset();
        presShelf_.reset();
        clip_.reset();
        os_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float drive    = smoothParam(0, 0.06f);
        const float tone     = smoothParam(1, 0.06f);
        const float volume   = smoothParam(2, 0.06f);
        const int   mode     = getDiscreteParam(3);
        const bool  bright   = (getDiscreteParam(4) != 0);
        const float presence = smoothParam(5, 0.06f);
        const bool  hiGain   = (getDiscreteParam(6) != 0);

        inHpf_.setHighPass(65.0f, 0.7071f);
        const float toneFc = 1400.0f + 6200.0f * tone * tone;
        toneLpf_.setLowPass(toneFc, 0.70f);
        const float presDb = (presence - 0.5f) * 11.0f + (bright ? 3.8f : 0.0f);
        presShelf_.setHighShelf(2900.0f, 0.75f, presDb);

        const float hiMul = hiGain ? 2.15f : 1.0f;
        ClipTopology topo = ClipTopology::AsymDiode;
        float preGain = (1.5f + 12.5f * drive * drive) * hiMul;
        float hr = 1.15f;
        if (mode == 1) {
            // KoT Boost mode: high-headroom soft compression
            topo = ClipTopology::TanhSoft;
            preGain = (1.1f + 4.5f * drive) * hiMul;
            hr = 1.65f;
        } else if (mode == 2) {
            // KoT DIST mode: hard silicon diode clipping to ground
            topo = ClipTopology::SiliconDiode;
            preGain = (2.2f + 18.0f * drive * drive) * hiMul;
            hr = 0.95f;
        }

        const float outGain = 0.18f + 1.05f * volume;

        for (int i = 0; i < sampleCount; ++i) {
            float s = inHpf_.process(inLeft[i]);
            s = clip_.process2x(topo, (s * preGain) / hr, os_) * hr;
            s = presShelf_.process(toneLpf_.process(s));
            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      inHpf_, toneLpf_, presShelf_;
    AdaaClipper clip_;
    HalfBand2x  os_;
    DcBlocker   dc_;
};

// ============================================================================
// 3. Timmy OD (Paul Cochrane Timmy / Vemuram Jan Ray)
// ============================================================================
class TimmyOdEngine final : public PedalModel {
public:
    TimmyOdEngine()
        : PedalModel(EngineId::TimmyOd, "timmy_od", "Timmy OD",
                     CategoryId::Overdrive, false) {
        defineContinuous(0, "GAIN",   "%", 0.45f, 0.0f, 100.0f);
        defineContinuous(1, "BASS",   "%", 0.50f, 0.0f, 100.0f);
        defineContinuous(2, "TREBLE", "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(3, "VOLUME", "%", 0.65f, 0.0f, 100.0f);
        defineEnum3     (4, "CLIP",   0, "SYM", "ASYM", "COMP");
        defineContinuous(5, "SAT",    "%", 0.45f, 0.0f, 100.0f);
    }

    void init() override {
        subHpf_.reset();
        preBass_.reset();
        postTreble_.reset();
        postLpf_.reset();
        clip_.reset();
        os_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float gain     = smoothParam(0, 0.06f);
        const float bass     = smoothParam(1, 0.06f);
        const float treble   = smoothParam(2, 0.06f);
        const float volume   = smoothParam(3, 0.06f);
        const int   clipMode = getDiscreteParam(4);
        const float sat      = smoothParam(5, 0.06f);

        // Signature Timmy topology: BASS is strictly PRE-clipping!
        subHpf_.setHighPass(55.0f + (1.0f - bass) * 140.0f, 0.7071f);
        preBass_.setLowShelf(150.0f, 0.70f, (bass - 0.5f) * 15.0f);

        // TREBLE is strictly POST-clipping!
        postTreble_.setHighShelf(2200.0f, 0.72f, (treble - 0.5f) * 18.0f);
        postLpf_.setLowPass(6800.0f, 0.7071f);

        const ClipTopology topo = (clipMode == 1) ? ClipTopology::AsymDiode
                                : (clipMode == 2) ? ClipTopology::GermaniumDiode
                                : ClipTopology::SiliconDiode;
        const float preGain = (1.4f + 15.0f * gain * gain) * (0.75f + 0.95f * sat);
        const float outGain = 0.18f + 1.05f * volume;

        for (int i = 0; i < sampleCount; ++i) {
            float s = preBass_.process(subHpf_.process(inLeft[i]));
            s = clip_.process2x(topo, s * preGain, os_);
            s = postLpf_.process(postTreble_.process(s));
            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      subHpf_, preBass_, postTreble_, postLpf_;
    AdaaClipper clip_;
    HalfBand2x  os_;
    DcBlocker   dc_;
};

// ============================================================================
// 4. OCD MOSFET (Fulltone OCD v1.4 / v2)
// ============================================================================
class OcdMosfetEngine final : public PedalModel {
public:
    OcdMosfetEngine()
        : PedalModel(EngineId::OcdMosfet, "ocd_mosfet", "OCD MOSFET",
                     CategoryId::Overdrive, false) {
        defineContinuous(0, "DRIVE",  "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(1, "TONE",   "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(2, "VOLUME", "%", 0.60f, 0.0f, 100.0f);
        defineToggle    (3, "PEAK",   true, "LP", "HP");
        defineToggle    (4, "SUPPLY", false, "9V", "18V");
        defineContinuous(5, "MOSFET", "%", 0.65f, 0.0f, 100.0f);
    }

    void init() override {
        preHpf_.reset();
        peakEq_.reset();
        toneLpf_.reset();
        cabThump_.reset();
        clipMos_.reset();
        clipAsym_.reset();
        osMos_.reset();
        osAsym_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float drive  = smoothParam(0, 0.06f);
        const float tone   = smoothParam(1, 0.06f);
        const float volume = smoothParam(2, 0.06f);
        const bool  hpMode = (getDiscreteParam(3) != 0);
        const bool  v18    = (getDiscreteParam(4) != 0);
        const float mosfet = smoothParam(5, 0.06f);

        preHpf_.setHighPass(90.0f, 0.7071f);
        // HP = Marshall upper-mid roar (+5.5 dB @ 1.45 kHz); LP = transparent open voicing
        peakEq_.setPeak(1450.0f, 0.90f, hpMode ? 5.5f : 0.8f);
        cabThump_.setLowShelf(125.0f, 0.75f, hpMode ? 2.5f : 1.0f);
        toneLpf_.setLowPass(1500.0f + 5800.0f * tone * tone, 0.72f);

        const float hr      = v18 ? 1.55f : 1.0f;
        const float hpDrive = hpMode ? 1.35f : 1.0f;
        const float preGain = (1.8f + 22.0f * drive * drive) * hpDrive / hr;
        const float outGain = 0.18f + 1.05f * volume;

        for (int i = 0; i < sampleCount; ++i) {
            float s = peakEq_.process(preHpf_.process(inLeft[i]));
            const float inClip = s * preGain;
            // Dual 2N7000 MOSFET + 1N34A Ge asymmetric blend
            const float cMos  = clipMos_.process2x(ClipTopology::LedHard,   inClip, osMos_);
            const float cAsym = clipAsym_.process2x(ClipTopology::AsymDiode, inClip, osAsym_);
            float wet = ((1.0f - mosfet) * cMos + mosfet * cAsym) * hr;
            wet = cabThump_.process(toneLpf_.process(wet));
            const float y = softOutputLimit(dc_.process(wet) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      preHpf_, peakEq_, toneLpf_, cabThump_;
    AdaaClipper clipMos_, clipAsym_;
    HalfBand2x  osMos_, osAsym_;
    DcBlocker   dc_;
};

// ============================================================================
// 5. Blues Driver (Boss BD-2 / Keeley Phat Mod — Cascaded Discrete JFETs!)
// ============================================================================
class BluesDriverEngine final : public PedalModel {
public:
    BluesDriverEngine()
        : PedalModel(EngineId::BluesDriver, "blues_driver", "Blues Driver",
                     CategoryId::Overdrive, false) {
        defineContinuous(0, "GAIN",  "%", 0.50f, 0.0f, 100.0f);
        defineContinuous(1, "TONE",  "%", 0.50f, 0.0f, 100.0f);
        defineContinuous(2, "LEVEL", "%", 0.65f, 0.0f, 100.0f);
        defineToggle    (3, "PHAT",  false, "STOCK", "PHAT");
        defineContinuous(4, "BIAS",  "%", 0.50f, 0.0f, 100.0f);
    }

    void init() override {
        interHpf_.reset();
        phatLow_.reset();
        sparkle_.reset();
        toneLpf_.reset();
        jfet1_.reset();
        jfet2_.reset();
        os1_.reset();
        os2_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float gain  = smoothParam(0, 0.06f);
        const float tone  = smoothParam(1, 0.06f);
        const float level = smoothParam(2, 0.06f);
        const bool  phat  = (getDiscreteParam(3) != 0);
        const float bias  = smoothParam(4, 0.06f);

        // Keeley Phat mod lowers inter-stage coupling HPF & restores low-end body
        interHpf_.setHighPass(phat ? 68.0f : 165.0f, 0.7071f);
        phatLow_.setLowShelf(130.0f, 0.72f, phat ? 4.2f : 0.0f);
        sparkle_.setPeak(2700.0f, 0.90f, 3.0f);
        toneLpf_.setLowPass(1300.0f + 6200.0f * tone * tone, 0.72f);

        const float g1 = 1.5f + 7.0f * gain;
        const float g2 = 1.2f + 9.5f * gain * gain;
        const float biasOff = (bias - 0.5f) * 0.28f;
        const float outGain = 0.18f + 1.05f * level;

        for (int i = 0; i < sampleCount; ++i) {
            // Stage 1: discrete JFET pre-gain
            float s = jfet1_.process2x(ClipTopology::JfetCascade, inLeft[i] * g1 + biasOff, os1_);
            s = interHpf_.process(s);
            // Stage 2: discrete JFET breakup stage (cleans up glassily with guitar volume!)
            s = jfet2_.process2x(ClipTopology::JfetCascade, s * g2 - 0.5f * biasOff, os2_);
            s = toneLpf_.process(sparkle_.process(phatLow_.process(s)));

            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      interHpf_, phatLow_, sparkle_, toneLpf_;
    AdaaClipper jfet1_, jfet2_;
    HalfBand2x  os1_, os2_;
    DcBlocker   dc_;
};

// ============================================================================
// 6. Nobels ODR-1 (Nashville Natural Overdrive w/ Active Dual-Band SPECTRUM)
// ============================================================================
class NobelsOdrEngine final : public PedalModel {
public:
    NobelsOdrEngine()
        : PedalModel(EngineId::NobelsOdr, "nobels_odr", "Nobels ODR-1",
                     CategoryId::Overdrive, false) {
        defineContinuous(0, "DRIVE",    "%", 0.50f, 0.0f, 100.0f);
        defineContinuous(1, "SPECTRUM", "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(2, "LEVEL",    "%", 0.65f, 0.0f, 100.0f);
        defineToggle    (3, "BASS CUT", false, "FULL", "CUT");
        defineToggle    (4, "CLIP",     false, "SOFT", "HARD");
    }

    void init() override {
        inHpf_.reset();
        specLow_.reset();
        specHigh_.reset();
        postLpf_.reset();
        clip_.reset();
        os_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float drive    = smoothParam(0, 0.06f);
        const float spectrum = smoothParam(1, 0.06f);
        const float level    = smoothParam(2, 0.06f);
        const bool  bassCut  = (getDiscreteParam(3) != 0);
        const bool  hardClip = (getDiscreteParam(4) != 0);

        inHpf_.setHighPass(bassCut ? 160.0f : 48.0f, 0.7071f);
        // Signature Nobels SPECTRUM pot: sweeps BOTH bass (160 Hz) & treble (2.4 kHz) together!
        specLow_.setLowShelf(160.0f, 0.72f, (spectrum - 0.5f) * 11.0f);
        specHigh_.setHighShelf(2400.0f, 0.72f, (spectrum - 0.5f) * 18.0f);
        postLpf_.setLowPass(6400.0f, 0.7071f);

        const ClipTopology topo = hardClip ? ClipTopology::SiliconDiode : ClipTopology::TanhSoft;
        const float preGain = 1.6f + 16.0f * drive * drive;
        const float outGain = 0.18f + 1.05f * level;

        for (int i = 0; i < sampleCount; ++i) {
            float s = inHpf_.process(inLeft[i]);
            s = clip_.process2x(topo, s * preGain, os_);
            s = postLpf_.process(specHigh_.process(specLow_.process(s)));
            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      inHpf_, specLow_, specHigh_, postLpf_;
    AdaaClipper clip_;
    HalfBand2x  os_;
    DcBlocker   dc_;
};

// ============================================================================
// 7. Zen Dumble (Hermida Zendrive / Dumble Overdrive Special)
// ============================================================================
class ZenDumbleEngine final : public PedalModel {
public:
    ZenDumbleEngine()
        : PedalModel(EngineId::ZenDumble, "zen_dumble", "Zen Dumble",
                     CategoryId::Overdrive, false) {
        defineContinuous(0, "GAIN",      "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(1, "VOICE",     "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(2, "TONE",      "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(3, "VOLUME",    "%", 0.65f, 0.0f, 100.0f);
        defineToggle    (4, "JAZZ/ROCK", true, "JAZZ", "ROCK");
        defineToggle    (5, "DEEP",      false, "OFF", "ON");
    }

    void init() override {
        voiceHpf_.reset();
        voicePeak_.reset();
        deepShelf_.reset();
        toneLpf_.reset();
        clip1_.reset();
        clip2_.reset();
        os1_.reset();
        os2_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float gain   = smoothParam(0, 0.06f);
        const float voice  = smoothParam(1, 0.06f);
        const float tone   = smoothParam(2, 0.06f);
        const float volume = smoothParam(3, 0.06f);
        const bool  rock   = (getDiscreteParam(4) != 0);
        const bool  deep   = (getDiscreteParam(5) != 0);

        // Zendrive Voice control shifts pre-clip mid resonance & bass tightness simultaneously
        const float vHpfFc = 140.0f + 420.0f * voice;
        const float vMidFc = rock ? (580.0f + 420.0f * voice) : (420.0f + 220.0f * voice);
        voiceHpf_.setHighPass(vHpfFc, 0.7071f);
        voicePeak_.setPeak(vMidFc, 0.95f, (rock ? 4.5f : 1.5f) + 4.5f * voice);
        deepShelf_.setLowShelf(115.0f, 0.75f, deep ? 4.5f : 0.0f);
        toneLpf_.setLowPass(1400.0f + 5200.0f * tone * tone, 0.72f);

        const float preGain = (1.8f + 16.0f * gain * gain) * (0.75f + 0.65f * voice);
        const float outGain = 0.18f + 1.05f * volume;

        for (int i = 0; i < sampleCount; ++i) {
            float s = voicePeak_.process(voiceHpf_.process(inLeft[i]));
            // Asymmetric MOSFET + Schottky/Triode liquid Dumble sustain
            const float c1 = clip1_.process2x(ClipTopology::AsymDiode,  s * preGain, os1_);
            const float c2 = clip2_.process2x(ClipTopology::TubeTriode, c1 * 1.45f,  os2_);
            s = toneLpf_.process(deepShelf_.process(c2));

            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      voiceHpf_, voicePeak_, deepShelf_, toneLpf_;
    AdaaClipper clip1_, clip2_;
    HalfBand2x  os1_, os2_;
    DcBlocker   dc_;
};

// ============================================================================
// 8. Treble Booster (Dallas Rangemaster OC44)
// ============================================================================
class TrebleBoosterEngine final : public PedalModel {
public:
    TrebleBoosterEngine()
        : PedalModel(EngineId::TrebleBooster, "treble_booster", "Treble Booster",
                     CategoryId::BoostPreamp, false) {
        defineContinuous(0, "BOOST", "%", 0.65f, 0.0f, 100.0f);
        defineEnum3     (1, "RANGE", 0, "TREBLE", "MID", "FULL");
        defineContinuous(2, "TONE",  "%", 0.55f, 0.0f, 100.0f);
        defineToggle    (3, "TRANS", false, "OC44 GE", "SILICON");
        defineContinuous(4, "BIAS",  "%", 0.50f, 0.0f, 100.0f);
    }

    void init() override {
        rangeHpf_.reset();
        presence_.reset();
        toneLpf_.reset();
        clip_.reset();
        os_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float boost = smoothParam(0, 0.06f);
        const int   range = getDiscreteParam(1);
        const float tone  = smoothParam(2, 0.06f);
        const bool  isSi  = (getDiscreteParam(3) != 0);
        const float bias  = smoothParam(4, 0.06f);

        // Input coupling capacitor selector: 5nF (Treble), 10nF (Mid), 47nF (Full)
        // Real Rangemaster uses a 1st-order 6 dB/oct RC into +26 dB OC44 transistor gain!
        const float hpFc = (range == 0) ? 340.0f : (range == 1) ? 185.0f : 65.0f;
        rangeHpf_.setHighPass(hpFc, 0.50f);
        presence_.setPeak(1850.0f, 0.85f, (range == 0) ? 6.5f : (range == 1) ? 4.0f : 1.5f);
        toneLpf_.setLowPass(2600.0f + 6200.0f * tone, 0.7071f);

        const ClipTopology topo = isSi ? ClipTopology::JfetCascade : ClipTopology::GermaniumDiode;
        const float preGain = 2.6f + 16.0f * boost * boost;
        const float biasOff = (bias - 0.5f) * 0.25f;
        const float outGain = 0.45f + 0.85f * boost;

        for (int i = 0; i < sampleCount; ++i) {
            const float x = inLeft[i];
            float s = presence_.process(0.18f * x + rangeHpf_.process(x));
            s = clip_.process2x(topo, s * preGain + biasOff, os_);
            s = toneLpf_.process(s);
            const float y = dc_.process(softOutputLimit(s * outGain));
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      rangeHpf_, presence_, toneLpf_;
    AdaaClipper clip_;
    HalfBand2x  os_;
    DcBlocker   dc_;
};

// ============================================================================
// 9. EP-3 Preamp (Xotic EP Booster / Maestro Echoplex EP-3 / FA-1 / Benson)
// ============================================================================
class Ep3PreampEngine final : public PedalModel {
public:
    Ep3PreampEngine()
        : PedalModel(EngineId::Ep3Preamp, "ep3_preamp", "EP-3 Preamp",
                     CategoryId::BoostPreamp, false) {
        defineContinuous(0, "BOOST",   "%", 0.45f, 0.0f, 100.0f);
        defineContinuous(1, "BASS",    "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(2, "TREBLE",  "%", 0.55f, 0.0f, 100.0f);
        defineEnum3     (3, "MODE",    0, "VINT EP3", "BRIGHT", "FET PRE");
        defineToggle    (4, "VOLTAGE", false, "9V", "18V");
    }

    void init() override {
        inHpf_.reset();
        bassShelf_.reset();
        trebShelf_.reset();
        airLpf_.reset();
        clip_.reset();
        os_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float boost  = smoothParam(0, 0.06f);
        const float bass   = smoothParam(1, 0.06f);
        const float treble = smoothParam(2, 0.06f);
        const int   mode   = getDiscreteParam(3);
        const bool  v18    = (getDiscreteParam(4) != 0);

        inHpf_.setHighPass(42.0f, 0.7071f);
        const float bassBase = (mode == 0) ? 2.2f : 0.5f;
        const float trebBase = (mode == 1) ? 3.5f : (mode == 0) ? 1.0f : 0.0f;
        bassShelf_.setLowShelf(160.0f, 0.70f, bassBase + (bass - 0.5f) * 14.0f);
        trebShelf_.setHighShelf(2800.0f, 0.72f, trebBase + (treble - 0.5f) * 16.0f);
        airLpf_.setLowPass((mode == 0) ? 7200.0f : 9800.0f, 0.7071f);

        const float hr      = v18 ? 1.65f : 1.0f;
        const float modeDrv = (mode == 2) ? 2.2f : 1.0f; // FET PRE (Benson/FA-1) pushes into sweet JFET grit
        const float preGain = (1.15f + 5.5f * boost * boost) * modeDrv / hr;
        const float outGain = 0.45f + 0.70f * boost;

        for (int i = 0; i < sampleCount; ++i) {
            float s = inHpf_.process(inLeft[i]);
            s = clip_.process2x(ClipTopology::JfetCascade, s * preGain, os_) * hr;
            s = airLpf_.process(trebShelf_.process(bassShelf_.process(s)));
            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      inHpf_, bassShelf_, trebShelf_, airLpf_;
    AdaaClipper clip_;
    HalfBand2x  os_;
    DcBlocker   dc_;
};

// ============================================================================
// 10. Clean Boost (MXR Micro Amp / TC Spark Booster / Keeley Katana)
// ============================================================================
class CleanBoostEngine final : public PedalModel {
public:
    CleanBoostEngine()
        : PedalModel(EngineId::CleanBoost, "clean_boost", "Clean Boost",
                     CategoryId::BoostPreamp, false) {
        defineContinuous(0, "GAIN",   "%", 0.45f, 0.0f, 100.0f);
        defineContinuous(1, "BASS",   "%", 0.50f, 0.0f, 100.0f);
        defineContinuous(2, "TREBLE", "%", 0.50f, 0.0f, 100.0f);
        defineEnum3     (3, "VOICE",  0, "CLEAN", "FAT", "MID");
        defineContinuous(4, "LEVEL",  "%", 0.70f, 0.0f, 100.0f);
    }

    void init() override {
        bassShelf_.reset();
        trebShelf_.reset();
        voiceEq_.reset();
        clip_.reset();
        os_.reset();
        dc_.reset();
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float gain   = smoothParam(0, 0.06f);
        const float bass   = smoothParam(1, 0.06f);
        const float treble = smoothParam(2, 0.06f);
        const int   voice  = getDiscreteParam(3);
        const float level  = smoothParam(4, 0.06f);

        bassShelf_.setLowShelf(120.0f, 0.70f, (bass - 0.5f) * 16.0f);
        trebShelf_.setHighShelf(3000.0f, 0.70f, (treble - 0.5f) * 16.0f);
        if (voice == 1) {
            voiceEq_.setLowShelf(155.0f, 0.75f, 3.8f);  // FAT (Katana pull / Spark Fat)
        } else if (voice == 2) {
            voiceEq_.setPeak(880.0f, 0.90f, 5.0f);      // MID lead push
        } else {
            voiceEq_.setPeak(1000.0f, 0.70f, 0.0f);     // CLEAN transparent
        }

        // High headroom clean op-amp boost (up to +20 dB internal gain into soft ceiling)
        const float boostGain = powf(10.0f, (gain * 18.0f) / 20.0f) * (0.25f + 0.90f * level);
        const ClipTopology topo = (voice == 1) ? ClipTopology::JfetCascade : ClipTopology::TanhSoft;

        for (int i = 0; i < sampleCount; ++i) {
            float s = voiceEq_.process(trebShelf_.process(bassShelf_.process(inLeft[i])));
            // High headroom 1.85x rail before gentle saturation
            s = clip_.process2x(topo, (s * boostGain) / 1.85f, os_) * 1.85f;
            const float y = softOutputLimit(dc_.process(s));
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      bassShelf_, trebShelf_, voiceEq_;
    AdaaClipper clip_;
    HalfBand2x  os_;
    DcBlocker   dc_;
};

// ============================================================================
// 11. Tube Overdrive (BK Butler Real Tube Driver — Dual 12AX7 Triode!)
// ============================================================================
class TubeOverdriveEngine final : public PedalModel {
public:
    TubeOverdriveEngine()
        : PedalModel(EngineId::TubeOverdrive, "tube_overdrive", "Tube Overdrive",
                     CategoryId::BoostPreamp, false) {
        defineContinuous(0, "DRIVE",  "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(1, "LOW",    "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(2, "HIGH",   "%", 0.50f, 0.0f, 100.0f);
        defineContinuous(3, "OUTPUT", "%", 0.65f, 0.0f, 100.0f);
        defineContinuous(4, "BIAS",   "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(5, "SAG",    "%", 0.40f, 0.0f, 100.0f);
    }

    void init() override {
        inHpf_.reset();
        interHpf_.reset();
        lowShelf_.reset();
        highShelf_.reset();
        postLpf_.reset();
        triode1_.reset();
        triode2_.reset();
        os1_.reset();
        os2_.reset();
        dc_.reset();
        sagEnv_ = 0.0f;
    }

    void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) override {
        (void)inRight;
        const float drive  = smoothParam(0, 0.06f);
        const float low    = smoothParam(1, 0.06f);
        const float high   = smoothParam(2, 0.06f);
        const float output = smoothParam(3, 0.06f);
        const float bias   = smoothParam(4, 0.06f);
        const float sag    = smoothParam(5, 0.06f);

        inHpf_.setHighPass(55.0f, 0.7071f);
        interHpf_.setHighPass(110.0f, 0.7071f);
        lowShelf_.setLowShelf(115.0f, 0.72f, (low - 0.5f) * 18.0f);
        highShelf_.setHighShelf(2700.0f, 0.72f, (high - 0.5f) * 18.0f);
        postLpf_.setLowPass(5600.0f, 0.72f);

        const float g1 = 1.6f + 7.5f * drive;
        const float g2 = 1.3f + 8.5f * drive * drive;
        const float staticBias = (bias - 0.5f) * 0.35f;
        const float outGain = 0.16f + 1.02f * output;

        for (int i = 0; i < sampleCount; ++i) {
            float x = inHpf_.process(inLeft[i]);

            // Dynamic 12AX7 cathode-bias shift + power supply voltage sag
            const float ax = fabsf(x);
            const float c = (ax > sagEnv_) ? 0.004f : 0.00025f;
            sagEnv_ = saFlushDenormal(sagEnv_ + c * (ax - sagEnv_));
            const float supplyDroop = 1.0f / (1.0f + sag * 2.2f * sagEnv_);
            const float dynBias = staticBias - 0.28f * sag * sagEnv_;

            // V1A first 12AX7 triode half
            float s = triode1_.process2x(ClipTopology::TubeTriode, x * g1 * supplyDroop + dynBias, os1_);
            s = interHpf_.process(s);

            // V1B second 12AX7 triode half
            s = triode2_.process2x(ClipTopology::TubeTriode, s * g2 * supplyDroop - 0.5f * dynBias, os2_);
            s = postLpf_.process(highShelf_.process(lowShelf_.process(s)));

            const float y = softOutputLimit(dc_.process(s) * outGain);
            outLeft[i]  = y;
            outRight[i] = y;
        }
    }

private:
    Biquad      inHpf_, interHpf_, lowShelf_, highShelf_, postLpf_;
    AdaaClipper triode1_, triode2_;
    HalfBand2x  os1_, os2_;
    DcBlocker   dc_;
    float       sagEnv_ = 0.0f;
};

} // namespace

// ============================================================================
// Factory Functions (EngineId 0..11)
// ============================================================================

PedalModel* createEngine_TubeScreamer()  { return new TubeScreamerEngine(); }
PedalModel* createEngine_KlonCentaur()   { return new KlonCentaurEngine(); }
PedalModel* createEngine_Bluesbreaker()  { return new BluesbreakerEngine(); }
PedalModel* createEngine_TimmyOd()       { return new TimmyOdEngine(); }
PedalModel* createEngine_OcdMosfet()     { return new OcdMosfetEngine(); }
PedalModel* createEngine_BluesDriver()   { return new BluesDriverEngine(); }
PedalModel* createEngine_NobelsOdr()     { return new NobelsOdrEngine(); }
PedalModel* createEngine_ZenDumble()     { return new ZenDumbleEngine(); }
PedalModel* createEngine_TrebleBooster() { return new TrebleBoosterEngine(); }
PedalModel* createEngine_Ep3Preamp()     { return new Ep3PreampEngine(); }
PedalModel* createEngine_CleanBoost()    { return new CleanBoostEngine(); }
PedalModel* createEngine_TubeOverdrive() { return new TubeOverdriveEngine(); }

} // namespace DspEffects
