// ============================================================================
// Scentless Apprentice V3 — White-Box Amp+Cab Sim, Dynamics/EQ & Filter/Wah
// Implements EngineId 24..35 (12 Studio Circuit-Modeled DSP Engines)
// Zero heap allocation in process(); denormal & NaN safe throughout.
// ============================================================================

#include "dsp_effects.h"
#include "dsp_engines_internal.h"
#include "dsp_primitives.h"

#include <math.h>

namespace DspEffects {

using namespace DspPrim;

namespace {

static inline float dbToLin(float db) {
    return powf(10.0f, db * 0.05f);
}

static inline float linToDb(float lin) {
    float a = fabsf(lin);
    if (a < 1.0e-6f) return -120.0f;
    return 20.0f * log10f(a);
}

static inline float timeMsToCoeff(float ms, float fs = kFs) {
    if (ms < 0.01f) ms = 0.01f;
    return 1.0f - expf(-1.0f / (ms * 0.001f * fs));
}

// Transparent unity gain up to ±1.2, smooth C1-continuous op-amp rail ceiling at ±2.2
static inline float softOpAmpRail(float x) {
    constexpr float kKnee = 1.2f;
    constexpr float kSpan = 1.0f;
    float a = fabsf(x);
    if (a <= kKnee) return x;
    float shaped = kKnee + kSpan * tanhf((a - kKnee) / kSpan);
    return (x >= 0.0f) ? shaped : -shaped;
}

// ============================================================================
// 24. FENDER AMP ('65 Twin Reverb / '59 Bassman / '65 Deluxe + Cab IR)
// ============================================================================
class FenderAmpEngine : public PedalModel {
public:
    FenderAmpEngine()
        : PedalModel(EngineId::FenderAmp, "fender_amp", "Fender '65 Twin Amp",
                     CategoryId::AmpCabSim, false) {
        defineContinuous(0, "GAIN",     "%",  0.38f, 0.0f, 100.0f);
        defineContinuous(1, "BASS",     "%",  0.55f, 0.0f, 100.0f);
        defineContinuous(2, "MID",      "%",  0.50f, 0.0f, 100.0f);
        defineContinuous(3, "TREBLE",   "%",  0.62f, 0.0f, 100.0f);
        defineContinuous(4, "VOLUME",   "%",  0.65f, 0.0f, 100.0f);
        defineToggle    (5, "BRIGHT",   true, "OFF", "ON");
        defineContinuous(6, "SAG",      "%",  0.35f, 0.0f, 100.0f);
        defineEnum4     (7, "CAB",      1,    "OFF", "1x12", "2x12", "4x12");
        defineEnum3     (8, "VOICE",    0,    "TWIN", "BASSM", "DLX");
        defineContinuous(9, "PRESENCE", "%",  0.50f, 0.0f, 100.0f);
    }

    void init() override {
        inHpf_.reset();
        brightShelf_.reset();
        presenceShelf_.reset();
        millerLpf_.reset();
        toneStack_.reset();
        os1_.reset();
        v1a_.reset();
        v1b_.reset();
        pwr_.reset();
        cab_.reset();
        dc_.reset();
        sagEnv_ = 0.0f;
        lastBass_ = lastMid_ = lastTreb_ = -1.0f;
        lastBright_ = -1;
        lastPres_ = -1.0f;
        lastVoice_ = -1;
        inHpf_.setHighPass(55.0f, 0.707f);
        millerLpf_.setLowPass(6200.0f, 0.707f);
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        const int voice  = getDiscreteParam(8);
        const int bright = getDiscreteParam(5);
        const int cabSel = getDiscreteParam(7);

        float gain   = smoothParam(0, 0.08f);
        float bass   = smoothParam(1, 0.08f);
        float mid    = smoothParam(2, 0.08f);
        float treble = smoothParam(3, 0.08f);
        float vol    = smoothParam(4, 0.08f);
        float sagAmt = smoothParam(6, 0.08f);
        float pres   = smoothParam(9, 0.08f);

        if (fabsf(bass - lastBass_) > 1e-3f || fabsf(mid - lastMid_) > 1e-3f ||
            fabsf(treble - lastTreb_) > 1e-3f || voice != lastVoice_) {
            // Bassman has warmer Tweed tone stack behavior (MarshallPlexi topology is 5F6-A!)
            ToneStackModel tsModel = (voice == 1) ? ToneStackModel::MarshallPlexi
                                                  : ToneStackModel::FenderBlackface;
            toneStack_.update(tsModel, bass, mid, treble);
            lastBass_ = bass; lastMid_ = mid; lastTreb_ = treble;
        }

        if (bright != lastBright_ || fabsf(gain - lastGainForBright_) > 0.02f) {
            // Bright cap across volume pot gives more sparkle at lower gain settings
            float brightDb = bright ? (5.5f * (1.0f - 0.65f * gain)) : 0.0f;
            brightShelf_.setHighShelf(2600.0f, 0.707f, brightDb);
            lastBright_ = bright;
            lastGainForBright_ = gain;
        }

        if (fabsf(pres - lastPres_) > 1e-3f || voice != lastVoice_) {
            float presDb = (pres - 0.5f) * 9.0f;
            presenceShelf_.setHighShelf(3100.0f, 0.707f, presDb);
            inHpf_.setHighPass((voice == 1) ? 45.0f : 60.0f, 0.707f);
            lastPres_ = pres;
            lastVoice_ = voice;
        }

        static constexpr CabModel kCabs[4] = {
            CabModel::Off, CabModel::Fender1x12Jensen, CabModel::Vox2x12Alnico, CabModel::Marshall4x12GB
        };
        cab_.setCab(kCabs[cabSel & 3]);

        // Voice-specific gain staging (Twin=cleanest, Bassman=tweed push, Deluxe=sweet 6V6 crunch)
        const float voiceDrive = (voice == 0) ? 1.0f : ((voice == 1) ? 1.55f : 1.35f);
        const float preDrive   = (0.85f + gain * gain * 11.5f) * voiceDrive;
        const float pwrDrive   = (voice == 0) ? (0.75f + gain * 1.1f) : (0.95f + gain * 2.1f);
        const float outGain    = (0.20f + vol * 1.05f) * ((cabSel == 0) ? 0.55f : 0.85f);

        for (int i = 0; i < n; ++i) {
            float x = 0.5f * (inL[i] + inR[i]);
            x = inHpf_.process(x);
            x = brightShelf_.process(x);

            // Stage 1: V1A 12AX7 triode (2x oversampled ADAA1)
            float s1 = v1a_.process2x(ClipTopology::TubeTriode, x * preDrive, os1_);

            // Passive Fender TMB tone stack (placed right after V1A just like real Blackface!)
            float ts = toneStack_.process(s1) * 1.95f;

            // Stage 2: V1B recovery triode
            float s2 = v1b_.process(ClipTopology::TubeTriode, ts * (0.8f + gain * 1.4f));
            s2 = millerLpf_.process(s2);

            // 5U4GB Rectifier supply sag envelope
            float absS = fabsf(s2);
            float coeff = (absS > sagEnv_) ? 0.0025f : 0.00018f;
            sagEnv_ = saFlushDenormal(sagEnv_ + coeff * (absS - sagEnv_));
            float railDrop = 1.0f / (1.0f + sagAmt * 1.8f * sagEnv_);

            // Push-pull 6L6/6V6 power amp stage with supply compression
            float pwrIn = s2 * pwrDrive * railDrop;
            float pwrOut = pwr_.process(ClipTopology::TanhSoft, pwrIn) * (1.0f / (0.65f + 0.35f * railDrop));
            pwrOut = presenceShelf_.process(pwrOut);

            // Speaker cabinet IR + output DC block
            float y = cab_.process(pwrOut);
            y = saSanitizeSample(dc_.process(y * outGain));
            outL[i] = y;
            outR[i] = y;
        }
    }

private:
    Biquad          inHpf_, brightShelf_, presenceShelf_, millerLpf_;
    TmbToneStack    toneStack_;
    HalfBand2x      os1_;
    AdaaClipper     v1a_, v1b_, pwr_;
    CabIrConvolver  cab_;
    DcBlocker       dc_;
    float           sagEnv_ = 0.0f;
    float           lastBass_ = -1.0f, lastMid_ = -1.0f, lastTreb_ = -1.0f;
    float           lastGainForBright_ = -1.0f, lastPres_ = -1.0f;
    int             lastBright_ = -1, lastVoice_ = -1;
};

// ============================================================================
// 25. VOX AC30 TOP BOOST AMP (Class-A EL84 + Tone Cut + 2x12 Alnico Blue IR)
// ============================================================================
class VoxAmpEngine : public PedalModel {
public:
    VoxAmpEngine()
        : PedalModel(EngineId::VoxAmp, "vox_amp", "Vox AC30 Top Boost",
                     CategoryId::AmpCabSim, false) {
        defineContinuous(0, "GAIN",     "%", 0.45f, 0.0f, 100.0f);
        defineContinuous(1, "BASS",     "%", 0.50f, 0.0f, 100.0f);
        defineContinuous(2, "TREBLE",   "%", 0.65f, 0.0f, 100.0f);
        defineContinuous(3, "TONE CUT", "%", 0.30f, 0.0f, 100.0f);
        defineContinuous(4, "VOLUME",   "%", 0.65f, 0.0f, 100.0f);
        defineToggle    (5, "CHANNEL",  true, "NORM", "TOPBST");
        defineContinuous(6, "SAG",      "%", 0.45f, 0.0f, 100.0f);
        defineEnum4     (7, "CAB",      1,    "OFF", "2x12", "1x12", "4x12");
        defineContinuous(8, "CHIME",    "%", 0.55f, 0.0f, 100.0f);
    }

    void init() override {
        inHpf_.reset();
        toneCutLpf_.reset();
        chimePeak_.reset();
        toneStack_.reset();
        os1_.reset();
        v1_.reset();
        el84_.reset();
        cab_.reset();
        dc_.reset();
        sagEnv_ = 0.0f;
        lastBass_ = lastTreb_ = lastCut_ = lastChime_ = -1.0f;
        inHpf_.setHighPass(70.0f, 0.707f);
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        const bool topBoost = (getDiscreteParam(5) == 1);
        const int  cabSel   = getDiscreteParam(7);

        float gain    = smoothParam(0, 0.08f);
        float bass    = smoothParam(1, 0.08f);
        float treble  = smoothParam(2, 0.08f);
        float toneCut = smoothParam(3, 0.08f);
        float vol     = smoothParam(4, 0.08f);
        float sagAmt  = smoothParam(6, 0.08f);
        float chime   = smoothParam(8, 0.08f);

        if (fabsf(bass - lastBass_) > 1e-3f || fabsf(treble - lastTreb_) > 1e-3f) {
            toneStack_.update(ToneStackModel::VoxTopBoost, bass, 0.55f, treble);
            lastBass_ = bass; lastTreb_ = treble;
        }
        if (fabsf(toneCut - lastCut_) > 1e-3f) {
            // Authentic AC30 Tone Cut: higher value cuts treble from 12 kHz down to 1.6 kHz
            float fc = 12000.0f * powf(1600.0f / 12000.0f, toneCut);
            toneCutLpf_.setLowPass(fc, 0.707f);
            lastCut_ = toneCut;
        }
        if (fabsf(chime - lastChime_) > 1e-3f) {
            chimePeak_.setPeak(2900.0f, 1.1f, (chime - 0.35f) * 7.0f);
            lastChime_ = chime;
        }

        static constexpr CabModel kCabs[4] = {
            CabModel::Off, CabModel::Vox2x12Alnico, CabModel::Fender1x12Jensen, CabModel::Marshall4x12GB
        };
        cab_.setCab(kCabs[cabSel & 3]);

        const float preDrive = 1.0f + gain * gain * (topBoost ? 14.0f : 9.0f);
        const float el84Drv  = 1.1f + gain * 2.8f;
        const float outGain  = (0.20f + vol * 1.0f) * ((cabSel == 0) ? 0.55f : 0.88f);

        for (int i = 0; i < n; ++i) {
            float x = inHpf_.process(0.5f * (inL[i] + inR[i]));
            float s1 = v1_.process2x(ClipTopology::TubeTriode, x * preDrive, os1_);

            float shaped = topBoost ? (toneStack_.process(s1) * 1.85f) : (s1 * 1.15f);
            shaped = chimePeak_.process(shaped);

            // GZ34 + Cathode-bias EL84 sag
            float a = fabsf(shaped);
            float c = (a > sagEnv_) ? 0.003f : 0.00022f;
            sagEnv_ = saFlushDenormal(sagEnv_ + c * (a - sagEnv_));
            float sagScale = 1.0f / (1.0f + sagAmt * 2.0f * sagEnv_);

            // No-NFB Class-A EL84 compression (asymmetric harmonic chime)
            float pwr = el84_.process(ClipTopology::AsymDiode, shaped * el84Drv * sagScale);
            pwr = toneCutLpf_.process(pwr);

            float y = cab_.process(pwr);
            y = saSanitizeSample(dc_.process(y * outGain));
            outL[i] = y;
            outR[i] = y;
        }
    }

private:
    Biquad         inHpf_, toneCutLpf_, chimePeak_;
    TmbToneStack   toneStack_;
    HalfBand2x     os1_;
    AdaaClipper    v1_, el84_;
    CabIrConvolver cab_;
    DcBlocker      dc_;
    float          sagEnv_ = 0.0f;
    float          lastBass_ = -1.0f, lastTreb_ = -1.0f, lastCut_ = -1.0f, lastChime_ = -1.0f;
};

// ============================================================================
// 26. MARSHALL AMP (1959 Plexi / JCM800 2203 / Hot-Rodded + 4x12 Greenback IR)
// ============================================================================
class MarshallAmpEngine : public PedalModel {
public:
    MarshallAmpEngine()
        : PedalModel(EngineId::MarshallAmp, "marshall_amp", "Marshall JCM800 / Plexi",
                     CategoryId::AmpCabSim, false) {
        defineContinuous(0, "GAIN",     "%", 0.58f, 0.0f, 100.0f);
        defineContinuous(1, "BASS",     "%", 0.50f, 0.0f, 100.0f);
        defineContinuous(2, "MID",      "%", 0.65f, 0.0f, 100.0f);
        defineContinuous(3, "TREBLE",   "%", 0.60f, 0.0f, 100.0f);
        defineContinuous(4, "VOLUME",   "%", 0.65f, 0.0f, 100.0f);
        defineContinuous(5, "PRESENCE", "%", 0.55f, 0.0f, 100.0f);
        defineEnum3     (6, "VOICING",  1,   "PLEXI", "JCM800", "HOTROD");
        defineEnum4     (7, "CAB",      1,   "OFF", "4x12GB", "4x12V30", "2x12");
        defineContinuous(8, "SAG",      "%", 0.40f, 0.0f, 100.0f);
        defineToggle    (9, "BRIGHT",   true, "OFF", "ON");
    }

    void init() override {
        inHpf_.reset();
        interHpf_.reset();
        millerLpf_.reset();
        brightShelf_.reset();
        presShelf_.reset();
        toneStack_.reset();
        os1_.reset();
        os2_.reset();
        v1_.reset();
        v2_.reset();
        el34_.reset();
        cab_.reset();
        dc_.reset();
        sagEnv_ = 0.0f;
        lastBass_ = lastMid_ = lastTreb_ = lastPres_ = -1.0f;
        lastVoice_ = lastBright_ = -1;
        inHpf_.setHighPass(75.0f, 0.707f);
        interHpf_.setHighPass(140.0f, 0.707f);
        millerLpf_.setLowPass(5400.0f, 0.707f);
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        const int voice  = getDiscreteParam(6);
        const int cabSel = getDiscreteParam(7);
        const int bright = getDiscreteParam(9);

        float gain   = smoothParam(0, 0.08f);
        float bass   = smoothParam(1, 0.08f);
        float mid    = smoothParam(2, 0.08f);
        float treble = smoothParam(3, 0.08f);
        float vol    = smoothParam(4, 0.08f);
        float pres   = smoothParam(5, 0.08f);
        float sagAmt = smoothParam(8, 0.08f);

        if (fabsf(bass - lastBass_) > 1e-3f || fabsf(mid - lastMid_) > 1e-3f ||
            fabsf(treble - lastTreb_) > 1e-3f) {
            toneStack_.update(ToneStackModel::MarshallPlexi, bass, mid, treble);
            lastBass_ = bass; lastMid_ = mid; lastTreb_ = treble;
        }
        if (fabsf(pres - lastPres_) > 1e-3f) {
            presShelf_.setHighShelf(2700.0f, 0.707f, (pres - 0.5f) * 10.0f);
            lastPres_ = pres;
        }
        if (voice != lastVoice_ || bright != lastBright_) {
            inHpf_.setHighPass((voice == 2) ? 115.0f : ((voice == 1) ? 85.0f : 65.0f), 0.707f);
            brightShelf_.setHighShelf(2200.0f, 0.707f, bright ? 4.0f : 0.0f);
            lastVoice_ = voice;
            lastBright_ = bright;
        }

        static constexpr CabModel kCabs[4] = {
            CabModel::Off, CabModel::Marshall4x12GB, CabModel::Mesa4x12V30, CabModel::Vox2x12Alnico
        };
        cab_.setCab(kCabs[cabSel & 3]);

        const float g1 = 1.4f + gain * gain * ((voice == 0) ? 10.0f : ((voice == 1) ? 18.0f : 28.0f));
        const float g2 = (voice == 0) ? (1.1f + gain * 1.4f) : ((voice == 1) ? (1.8f + gain * 3.5f) : (2.6f + gain * 5.0f));
        const float outGain = (0.18f + vol * 0.92f) * ((cabSel == 0) ? 0.50f : 0.85f);

        for (int i = 0; i < n; ++i) {
            float x = brightShelf_.process(inHpf_.process(0.5f * (inL[i] + inR[i])));

            // V1A bright channel triode
            float s1 = v1_.process2x(ClipTopology::TubeTriode, x * g1, os1_);

            // JCM800 cold-clipper stage (10k cathode resistor asymmetric bias offset!)
            float s2In = interHpf_.process(s1) * g2 + ((voice >= 1) ? 0.14f : 0.0f);
            float s2   = v2_.process2x(ClipTopology::TubeTriode, s2In, os2_);
            s2 = millerLpf_.process(s2);

            // Cathode-follower driven Marshall TMB tone stack
            float ts = toneStack_.process(s2) * 1.9f;

            // EL34 power-amp sag & push-pull saturation
            float a = fabsf(ts);
            float c = (a > sagEnv_) ? 0.0028f : 0.00020f;
            sagEnv_ = saFlushDenormal(sagEnv_ + c * (a - sagEnv_));
            float rail = 1.0f / (1.0f + sagAmt * 1.6f * sagEnv_);

            float pwr = el34_.process(ClipTopology::TanhSoft, ts * (1.25f + gain * 1.6f) * rail);
            pwr = presShelf_.process(pwr);

            float y = cab_.process(pwr);
            y = saSanitizeSample(dc_.process(y * outGain));
            outL[i] = y;
            outR[i] = y;
        }
    }

private:
    Biquad         inHpf_, interHpf_, millerLpf_, brightShelf_, presShelf_;
    TmbToneStack   toneStack_;
    HalfBand2x     os1_, os2_;
    AdaaClipper    v1_, v2_, el34_;
    CabIrConvolver cab_;
    DcBlocker      dc_;
    float          sagEnv_ = 0.0f;
    float          lastBass_ = -1.0f, lastMid_ = -1.0f, lastTreb_ = -1.0f, lastPres_ = -1.0f;
    int            lastVoice_ = -1, lastBright_ = -1;
};

// ============================================================================
// 27. HIGH-GAIN AMP (Mesa Dual Rectifier / Peavey 5150 / SLO-100 + 4x12 V30)
// ============================================================================
class HighGainAmpEngine : public PedalModel {
public:
    HighGainAmpEngine()
        : PedalModel(EngineId::HighGainAmp, "high_gain_amp", "Mesa Recto / 5150 Amp",
                     CategoryId::AmpCabSim, false) {
        defineContinuous(0, "GAIN",     "%", 0.70f, 0.0f, 100.0f);
        defineContinuous(1, "BASS",     "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(2, "MID",      "%", 0.42f, 0.0f, 100.0f);
        defineContinuous(3, "TREBLE",   "%", 0.65f, 0.0f, 100.0f);
        defineContinuous(4, "VOLUME",   "%", 0.60f, 0.0f, 100.0f);
        defineContinuous(5, "PRESENCE", "%", 0.60f, 0.0f, 100.0f);
        defineEnum3     (6, "MODEL",    0,   "RECTO", "5150", "SLO100");
        defineEnum4     (7, "CAB",      1,   "OFF", "4x12V30", "4x12GB", "1x12");
        defineContinuous(8, "TIGHT",    "%", 0.55f, 0.0f, 100.0f);
        defineContinuous(9, "GATE",     "%", 0.25f, 0.0f, 100.0f);
    }

    void init() override {
        tightHpf_.reset();
        interHpf_.reset();
        fizzLpf_.reset();
        midGrind_.reset();
        presShelf_.reset();
        depthShelf_.reset();
        toneStack_.reset();
        os1_.reset();
        os2_.reset();
        v1_.reset();
        v2_.reset();
        v3_.reset();
        pwr_.reset();
        cab_.reset();
        dc_.reset();
        gateEnv_ = 0.0f;
        gateGain_ = 1.0f;
        lastBass_ = lastMid_ = lastTreb_ = lastPres_ = lastTight_ = -1.0f;
        lastModel_ = -1;
        interHpf_.setHighPass(180.0f, 0.707f);
        fizzLpf_.setLowPass(5000.0f, 0.707f);
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        const int model  = getDiscreteParam(6);
        const int cabSel = getDiscreteParam(7);

        float gain   = smoothParam(0, 0.08f);
        float bass   = smoothParam(1, 0.08f);
        float mid    = smoothParam(2, 0.08f);
        float treble = smoothParam(3, 0.08f);
        float vol    = smoothParam(4, 0.08f);
        float pres   = smoothParam(5, 0.08f);
        float tight  = smoothParam(8, 0.08f);
        float gate   = smoothParam(9, 0.08f);

        if (fabsf(bass - lastBass_) > 1e-3f || fabsf(mid - lastMid_) > 1e-3f ||
            fabsf(treble - lastTreb_) > 1e-3f || model != lastModel_) {
            ToneStackModel tsm = (model == 2) ? ToneStackModel::MarshallPlexi
                                              : ToneStackModel::MesaRecto;
            toneStack_.update(tsm, bass, mid, treble);
            lastBass_ = bass; lastMid_ = mid; lastTreb_ = treble;
        }
        if (fabsf(tight - lastTight_) > 1e-3f || model != lastModel_) {
            float fc = 65.0f + tight * 220.0f;
            tightHpf_.setHighPass(fc, 0.707f);
            // 5150 upper-mid bark vs Recto deep 6L6 resonance vs SLO liquid midrange
            if (model == 0) {
                midGrind_.setPeak(1350.0f, 1.0f, 1.5f);
                depthShelf_.setLowShelf(100.0f, 0.707f, 2.5f);
            } else if (model == 1) {
                midGrind_.setPeak(1750.0f, 1.3f, 3.5f);
                depthShelf_.setLowShelf(110.0f, 0.707f, 1.5f);
            } else {
                midGrind_.setPeak(950.0f, 0.9f, 2.5f);
                depthShelf_.setLowShelf(100.0f, 0.707f, 1.0f);
            }
            lastTight_ = tight;
            lastModel_ = model;
        }
        if (fabsf(pres - lastPres_) > 1e-3f) {
            presShelf_.setHighShelf(3200.0f, 0.707f, (pres - 0.5f) * 11.0f);
            lastPres_ = pres;
        }

        static constexpr CabModel kCabs[4] = {
            CabModel::Off, CabModel::Mesa4x12V30, CabModel::Marshall4x12GB, CabModel::Fender1x12Jensen
        };
        cab_.setCab(kCabs[cabSel & 3]);

        const float gateThresh = (gate < 0.02f) ? 0.0f : (0.0005f + gate * gate * 0.045f);
        const float g1 = 3.0f + gain * gain * 26.0f;
        const float g2 = 2.2f + gain * 5.2f;
        const float g3 = 1.6f + gain * 2.8f;
        const float outGain = (0.16f + vol * 0.86f) * ((cabSel == 0) ? 0.48f : 0.84f);

        for (int i = 0; i < n; ++i) {
            float x = 0.5f * (inL[i] + inR[i]);

            // Built-in input noise gate (essential for modern metal palm-mutes)
            if (gateThresh > 0.0f) {
                float ax = fabsf(x);
                float c = (ax > gateEnv_) ? 0.08f : 0.0007f;
                gateEnv_ = saFlushDenormal(gateEnv_ + c * (ax - gateEnv_));
                float targetG = (gateEnv_ >= gateThresh) ? 1.0f : (gateEnv_ / gateThresh);
                targetG *= targetG;
                gateGain_ = saFlushDenormal(gateGain_ + ((targetG > gateGain_) ? 0.04f : 0.0015f) * (targetG - gateGain_));
                x *= gateGain_;
            }

            x = tightHpf_.process(x);

            // 4-stage cascaded 12AX7 modern high-gain preamp
            float s1 = v1_.process2x(ClipTopology::TubeTriode, x * g1, os1_);
            float s2 = v2_.process2x(ClipTopology::TubeTriode, interHpf_.process(s1) * g2 + 0.16f, os2_);
            float s3 = v3_.process(ClipTopology::AsymDiode, fizzLpf_.process(s2) * g3);

            float ts = toneStack_.process(s3) * 2.1f;
            ts = midGrind_.process(ts);

            // 6L6GC power stage + resonance/presence
            float pwr = pwr_.process(ClipTopology::TanhSoft, ts * 1.55f);
            pwr = presShelf_.process(depthShelf_.process(pwr));

            float y = cab_.process(pwr);
            y = saSanitizeSample(dc_.process(y * outGain));
            outL[i] = y;
            outR[i] = y;
        }
    }

private:
    Biquad         tightHpf_, interHpf_, fizzLpf_, midGrind_, presShelf_, depthShelf_;
    TmbToneStack   toneStack_;
    HalfBand2x     os1_, os2_;
    AdaaClipper    v1_, v2_, v3_, pwr_;
    CabIrConvolver cab_;
    DcBlocker      dc_;
    float          gateEnv_ = 0.0f, gateGain_ = 1.0f;
    float          lastBass_ = -1.0f, lastMid_ = -1.0f, lastTreb_ = -1.0f, lastPres_ = -1.0f, lastTight_ = -1.0f;
    int            lastModel_ = -1;
};

// ============================================================================
// 28. SANSAMP BASS DRIVER / DARKGLASS B7K (Parallel Blend + 8x10 SVT Cab IR)
// ============================================================================
class SansAmpBassEngine : public PedalModel {
public:
    SansAmpBassEngine()
        : PedalModel(EngineId::SansAmpBass, "sansamp_bass", "SansAmp Bass Driver",
                     CategoryId::AmpCabSim, false) {
        defineContinuous(0, "DRIVE",    "%",  0.48f, 0.0f, 100.0f);
        defineContinuous(1, "BLEND",    "%",  0.70f, 0.0f, 100.0f);
        defineContinuous(2, "BASS",     "dB", 0.55f, -12.0f, 12.0f);
        defineContinuous(3, "TREBLE",   "dB", 0.55f, -12.0f, 12.0f);
        defineContinuous(4, "LEVEL",    "%",  0.65f, 0.0f, 100.0f);
        defineContinuous(5, "MID",      "dB", 0.48f, -12.0f, 12.0f);
        defineContinuous(6, "PRESENCE", "%",  0.55f, 0.0f, 100.0f);
        defineEnum4     (7, "CAB",      1,    "OFF", "8x10", "4x12", "1x12");
        defineEnum3     (8, "MODE",     0,    "VT-BASS", "B7K", "CLASSIC");
        defineEnum3     (9, "MID FREQ", 1,    "250Hz", "500Hz", "1kHz");
    }

    void init() override {
        subHpf_.reset();
        driveHpf_.reset();
        presShelf_.reset();
        bassShelf_.reset();
        midPeak_.reset();
        trebShelf_.reset();
        os_.reset();
        drv1_.reset();
        drv2_.reset();
        cab_.reset();
        dc_.reset();
        lastBass_ = lastMid_ = lastTreb_ = lastPres_ = -1.0f;
        lastMode_ = lastMidFreq_ = -1;
        subHpf_.setHighPass(30.0f, 0.707f);
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        const int cabSel  = getDiscreteParam(7);
        const int mode    = getDiscreteParam(8);
        const int midFIdx = getDiscreteParam(9);

        float drive  = smoothParam(0, 0.08f);
        float blend  = smoothParam(1, 0.08f);
        float bass   = smoothParam(2, 0.08f);
        float treble = smoothParam(3, 0.08f);
        float level  = smoothParam(4, 0.08f);
        float mid    = smoothParam(5, 0.08f);
        float pres   = smoothParam(6, 0.08f);

        if (fabsf(bass - lastBass_) > 1e-3f) {
            bassShelf_.setLowShelf(80.0f, 0.707f, (bass - 0.5f) * 24.0f);
            lastBass_ = bass;
        }
        if (fabsf(treble - lastTreb_) > 1e-3f) {
            trebShelf_.setHighShelf(3200.0f, 0.707f, (treble - 0.5f) * 24.0f);
            lastTreb_ = treble;
        }
        if (fabsf(mid - lastMid_) > 1e-3f || midFIdx != lastMidFreq_) {
            static constexpr float kMidHz[3] = { 250.0f, 500.0f, 1000.0f };
            midPeak_.setPeak(kMidHz[midFIdx % 3], 1.1f, (mid - 0.5f) * 24.0f);
            lastMid_ = mid;
            lastMidFreq_ = midFIdx;
        }
        if (fabsf(pres - lastPres_) > 1e-3f || mode != lastMode_) {
            // B7K splits higher (220 Hz) for modern clank while preserving clean sub
            driveHpf_.setHighPass((mode == 1) ? 220.0f : ((mode == 0) ? 95.0f : 70.0f), 0.707f);
            presShelf_.setPeak((mode == 1) ? 2800.0f : 2000.0f, 0.9f, (pres - 0.25f) * 10.0f);
            lastPres_ = pres;
            lastMode_ = mode;
        }

        static constexpr CabModel kCabs[4] = {
            CabModel::Off, CabModel::Ampeg8x10Svt, CabModel::Marshall4x12GB, CabModel::Fender1x12Jensen
        };
        cab_.setCab(kCabs[cabSel & 3]);

        const float preGain = 1.4f + drive * drive * ((mode == 1) ? 22.0f : 14.0f);
        const float outGain = (0.20f + level * 0.95f) * ((cabSel == 0) ? 0.60f : 0.85f);

        for (int i = 0; i < n; ++i) {
            float clean = subHpf_.process(0.5f * (inL[i] + inR[i]));

            // Tube/CMOS bass drive channel
            float dIn = presShelf_.process(driveHpf_.process(clean));
            ClipTopology topo = (mode == 1) ? ClipTopology::AsymDiode : ClipTopology::JfetCascade;
            float d1 = drv1_.process2x(topo, dIn * preGain, os_);
            float d2 = drv2_.process(ClipTopology::TubeTriode, d1 * (1.1f + drive * 1.5f));

            // Parallel Clean DI / Tube Drive blend
            float mixed = clean * (1.0f - blend) + d2 * blend * 0.75f;

            // Active 3-band bass tone shaping + Ampeg 8x10 IR
            float eqd = trebShelf_.process(midPeak_.process(bassShelf_.process(mixed)));
            float y   = cab_.process(eqd);
            y = saSanitizeSample(dc_.process(y * outGain));
            outL[i] = y;
            outR[i] = y;
        }
    }

private:
    Biquad         subHpf_, driveHpf_, presShelf_, bassShelf_, midPeak_, trebShelf_;
    HalfBand2x     os_;
    AdaaClipper    drv1_, drv2_;
    CabIrConvolver cab_;
    DcBlocker      dc_;
    float          lastBass_ = -1.0f, lastMid_ = -1.0f, lastTreb_ = -1.0f, lastPres_ = -1.0f;
    int            lastMode_ = -1, lastMidFreq_ = -1;
};

// ============================================================================
// 29. OTA COMPRESSOR (MXR Dyna Comp / Ross / Keeley 4-Knob CA3080 Feedback OTA)
// ============================================================================
class OtaCompressorEngine : public PedalModel {
public:
    OtaCompressorEngine()
        : PedalModel(EngineId::OtaCompressor, "ota_compressor", "Dyna Comp / Ross OTA",
                     CategoryId::DynamicsEq, false) {
        defineContinuous(0, "SUSTAIN",  "%",  0.55f, 0.0f, 100.0f);
        defineContinuous(1, "LEVEL",    "%",  0.60f, 0.0f, 100.0f);
        defineContinuous(2, "BLEND",    "%",  0.85f, 0.0f, 100.0f);
        defineContinuous(3, "ATTACK",   "ms", 0.20f, 1.0f, 50.0f);
        defineContinuous(4, "TONE",     "%",  0.55f, 0.0f, 100.0f);
        defineToggle    (5, "CLIPPING", true, "CLEAN", "WARM");
        defineContinuous(6, "RELEASE",  "ms", 0.30f, 40.0f, 600.0f);
    }

    void init() override {
        toneShelfL_.reset();
        toneShelfR_.reset();
        otaClipL_.reset();
        otaClipR_.reset();
        dcL_.reset();
        dcR_.reset();
        env_ = 0.0f;
        fbGain_ = 1.0f;
        lastTone_ = -1.0f;
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float sustain = smoothParam(0, 0.08f);
        float level   = smoothParam(1, 0.08f);
        float blend   = smoothParam(2, 0.08f);
        float atkNorm = smoothParam(3, 0.08f);
        float tone    = smoothParam(4, 0.08f);
        float relNorm = smoothParam(6, 0.08f);
        const bool warmClip = (getDiscreteParam(5) == 1);

        if (fabsf(tone - lastTone_) > 1e-3f) {
            float db = (tone - 0.5f) * 8.0f;
            toneShelfL_.setHighShelf(2400.0f, 0.707f, db);
            toneShelfR_.setHighShelf(2400.0f, 0.707f, db);
            lastTone_ = tone;
        }

        const float atkCoeff  = timeMsToCoeff(1.0f + atkNorm * 49.0f);
        const float relCoeff  = timeMsToCoeff(40.0f + relNorm * 560.0f);
        // Feedback OTA sensitivity: higher sustain drives sidechain harder
        const float thresh    = 0.03f + (1.0f - sustain) * 0.28f;
        const float ratio     = 2.5f + sustain * 7.5f;
        const float makeup    = (0.35f + level * 1.45f) * (1.0f + sustain * 1.35f);

        for (int i = 0; i < n; ++i) {
            float xL = inL[i];
            float xR = inR[i];

            // Feedback topology: detector observes gain-reduced signal (classic CA3080 squash)
            float det = 0.5f * (fabsf(xL) + fabsf(xR)) * fbGain_;
            float c   = (det > env_) ? atkCoeff : relCoeff;
            env_ = saFlushDenormal(env_ + c * (det - env_));

            float targetGain = 1.0f;
            if (env_ > thresh) {
                float overDb = linToDb(env_ / thresh);
                float grDb   = overDb * (1.0f - 1.0f / ratio);
                targetGain   = dbToLin(-grDb);
            }
            fbGain_ = saFlushDenormal(fbGain_ + 0.02f * (targetGain - fbGain_));

            float wL = xL * fbGain_ * makeup;
            float wR = xR * fbGain_ * makeup;

            if (warmClip) {
                wL = otaClipL_.process(ClipTopology::TanhSoft, wL * 1.15f) * 0.90f;
                wR = otaClipR_.process(ClipTopology::TanhSoft, wR * 1.15f) * 0.90f;
            }
            wL = toneShelfL_.process(wL);
            wR = toneShelfR_.process(wR);

            outL[i] = saSanitizeSample(dcL_.process(xL * (1.0f - blend) + wL * blend));
            outR[i] = saSanitizeSample(dcR_.process(xR * (1.0f - blend) + wR * blend));
        }
    }

private:
    Biquad      toneShelfL_, toneShelfR_;
    AdaaClipper otaClipL_, otaClipR_;
    DcBlocker   dcL_, dcR_;
    float       env_ = 0.0f;
    float       fbGain_ = 1.0f;
    float       lastTone_ = -1.0f;
};

// ============================================================================
// 30. OPTICAL COMPRESSOR (Teletronix LA-2A / Diamond CPR-1 Vactrol + Tilt EQ)
// ============================================================================
class OpticalCompEngine : public PedalModel {
public:
    OpticalCompEngine()
        : PedalModel(EngineId::OpticalComp, "optical_comp", "LA-2A / Diamond Opto",
                     CategoryId::DynamicsEq, false) {
        defineContinuous(0, "COMP",    "%",  0.50f, 0.0f, 100.0f);
        defineContinuous(1, "GAIN",    "%",  0.55f, 0.0f, 100.0f);
        defineContinuous(2, "EQ TILT", "dB", 0.50f, -6.0f, 6.0f);
        defineContinuous(3, "BLEND",   "%",  0.90f, 0.0f, 100.0f);
        defineToggle    (4, "MODE",    false, "COMP", "LIMIT");
        defineContinuous(5, "SPEED",   "%",  0.50f, 0.0f, 100.0f);
    }

    void init() override {
        vactrolFast_.reset();
        vactrolSlow_.reset();
        tiltLoL_.reset(); tiltHiL_.reset();
        tiltLoR_.reset(); tiltHiR_.reset();
        tubeL_.reset(); tubeR_.reset();
        dcL_.reset(); dcR_.reset();
        lastTilt_ = -1.0f;
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float comp  = smoothParam(0, 0.08f);
        float gain  = smoothParam(1, 0.08f);
        float tilt  = smoothParam(2, 0.08f);
        float blend = smoothParam(3, 0.08f);
        float speed = smoothParam(5, 0.08f);
        const bool limitMode = (getDiscreteParam(4) == 1);

        if (fabsf(tilt - lastTilt_) > 1e-3f) {
            float tiltDb = (tilt - 0.5f) * 12.0f; // -6..+6 dB complementary tilt around 900 Hz
            tiltLoL_.setLowShelf (900.0f, 0.65f, -tiltDb);
            tiltHiL_.setHighShelf(900.0f, 0.65f,  tiltDb);
            tiltLoR_.setLowShelf (900.0f, 0.65f, -tiltDb);
            tiltHiR_.setHighShelf(900.0f, 0.65f,  tiltDb);
            lastTilt_ = tilt;
        }

        // Authentic T4B vactrol dual-stage photo-cell timing (fast initial + long memory tail)
        const float atkCoeff  = timeMsToCoeff(14.0f - speed * 8.0f);
        const float relFast   = timeMsToCoeff(90.0f - speed * 50.0f);
        const float relSlow   = timeMsToCoeff(480.0f - speed * 260.0f);
        const float threshDb  = -8.0f - comp * 28.0f;
        const float slope     = limitMode ? 0.90f : 0.67f; // 10:1 vs 3:1
        const float makeup    = (0.35f + gain * 1.45f) * dbToLin(comp * 8.5f);

        for (int i = 0; i < n; ++i) {
            float xL = inL[i];
            float xR = inR[i];

            float peak = fmaxf(fabsf(xL), fabsf(xR));
            float vf = vactrolFast_.process(peak, atkCoeff, relFast);
            float vs = vactrolSlow_.process(vf,   atkCoeff * 0.5f, relSlow);
            float optoEnv = 0.65f * vf + 0.35f * vs;

            float envDb = linToDb(optoEnv);
            float grDb  = 0.0f;
            if (envDb > threshDb) {
                // Soft optical knee (6 dB width)
                float over = envDb - threshDb;
                float knee = (over < 6.0f) ? (over * over / 12.0f) : (over - 3.0f);
                grDb = knee * slope;
            }
            float gr = dbToLin(-grDb);

            // Subtle LA-2A 12AX7 makeup amplifier warmth + Diamond Tilt EQ
            float wL = tubeL_.process(ClipTopology::TubeTriode, xL * gr * makeup * 0.95f) * 1.05f;
            float wR = tubeR_.process(ClipTopology::TubeTriode, xR * gr * makeup * 0.95f) * 1.05f;

            wL = tiltHiL_.process(tiltLoL_.process(wL));
            wR = tiltHiR_.process(tiltLoR_.process(wR));

            outL[i] = saSanitizeSample(dcL_.process(xL * (1.0f - blend) + wL * blend));
            outR[i] = saSanitizeSample(dcR_.process(xR * (1.0f - blend) + wR * blend));
        }
    }

private:
    VactrolSmoother vactrolFast_, vactrolSlow_;
    Biquad          tiltLoL_, tiltHiL_, tiltLoR_, tiltHiR_;
    AdaaClipper     tubeL_, tubeR_;
    DcBlocker       dcL_, dcR_;
    float           lastTilt_ = -1.0f;
};

// ============================================================================
// 31. FET LIMITER (Urei 1176 / Origin Effects Cali76 — 4/8/12/20:1 + Blend)
// ============================================================================
class FetLimiterEngine : public PedalModel {
public:
    FetLimiterEngine()
        : PedalModel(EngineId::FetLimiter, "fet_limiter", "1176 / Cali76 FET Limiter",
                     CategoryId::DynamicsEq, false) {
        defineContinuous(0, "INPUT",   "%",  0.55f, 0.0f, 100.0f);
        defineContinuous(1, "OUTPUT",  "%",  0.55f, 0.0f, 100.0f);
        defineContinuous(2, "ATTACK",  "ms", 0.25f, 0.02f, 2.0f);
        defineContinuous(3, "RELEASE", "ms", 0.25f, 50.0f, 1100.0f);
        defineEnum4     (4, "RATIO",   0,    "4:1", "8:1", "12:1", "20:1");
        defineContinuous(5, "BLEND",   "%",  0.85f, 0.0f, 100.0f);
        defineContinuous(6, "HPF SC",  "Hz", 0.20f, 20.0f, 250.0f);
    }

    void init() override {
        scHpf_.reset();
        fetL_.reset();
        fetR_.reset();
        dcL_.reset();
        dcR_.reset();
        env_ = 0.0f;
        lastScHz_ = -1.0f;
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float inp     = smoothParam(0, 0.08f);
        float outp    = smoothParam(1, 0.08f);
        float atkNorm = smoothParam(2, 0.08f);
        float relNorm = smoothParam(3, 0.08f);
        float blend   = smoothParam(5, 0.08f);
        float scNorm  = smoothParam(6, 0.08f);
        const int ratioIdx = getDiscreteParam(4);

        float scHz = 20.0f + scNorm * 230.0f;
        if (fabsf(scHz - lastScHz_) > 1.0f) {
            scHpf_.setHighPass(scHz, 0.707f);
            lastScHz_ = scHz;
        }

        static constexpr float kRatios[4] = { 4.0f, 8.0f, 12.0f, 20.0f };
        const float ratio   = kRatios[ratioIdx & 3];
        const float slope   = 1.0f - (1.0f / ratio);
        const float atkMs   = 0.02f * powf(100.0f, atkNorm); // 0.02 ms .. 2.0 ms
        const float relMs   = 50.0f + relNorm * 1050.0f;
        const float atkC    = timeMsToCoeff(atkMs);
        const float relC    = timeMsToCoeff(relMs);
        const float inGain  = dbToLin(-3.0f + inp * 24.0f);
        const float outGain = dbToLin(-12.0f + outp * 24.0f);
        constexpr float kThreshDb = -16.0f;

        for (int i = 0; i < n; ++i) {
            float dryL = inL[i];
            float dryR = inR[i];
            float dL   = dryL * inGain;
            float dR   = dryR * inGain;

            float sc = fabsf(scHpf_.process(0.5f * (dL + dR)));
            float c  = (sc > env_) ? atkC : relC;
            env_ = saFlushDenormal(env_ + c * (sc - env_));

            float envDb = linToDb(env_);
            float grDb  = (envDb > kThreshDb) ? ((envDb - kThreshDb) * slope) : 0.0f;
            float gr    = dbToLin(-grDb);

            // Subtle FET drain-source harmonic richness
            float wL = fetL_.process(ClipTopology::JfetCascade, dL * gr) * outGain;
            float wR = fetR_.process(ClipTopology::JfetCascade, dR * gr) * outGain;

            outL[i] = saSanitizeSample(dcL_.process(dryL * (1.0f - blend) + wL * blend));
            outR[i] = saSanitizeSample(dcR_.process(dryR * (1.0f - blend) + wR * blend));
        }
    }

private:
    Biquad      scHpf_;
    AdaaClipper fetL_, fetR_;
    DcBlocker   dcL_, dcR_;
    float       env_ = 0.0f;
    float       lastScHz_ = -1.0f;
};

// ============================================================================
// 32. NOISE GATE (ISP Decimator / Boss NS-2 Hysteresis Keyed Gate)
// ============================================================================
class NoiseGateEngine : public PedalModel {
public:
    NoiseGateEngine()
        : PedalModel(EngineId::NoiseGate, "noise_gate", "Decimator Noise Gate",
                     CategoryId::DynamicsEq, false) {
        defineContinuous(0, "THRESH", "dB", 0.45f, -75.0f, -15.0f);
        defineContinuous(1, "DECAY",  "ms", 0.25f, 10.0f, 500.0f);
        defineContinuous(2, "HOLD",   "ms", 0.20f, 0.0f, 200.0f);
        defineContinuous(3, "RANGE",  "dB", 0.95f, 0.0f, 80.0f);
        defineContinuous(4, "HYST",   "dB", 0.40f, 1.0f, 12.0f);
        defineToggle    (5, "MODE",   false, "GATE", "MUTE");
    }

    void init() override {
        keyHpf_.reset();
        keyHpf_.setHighPass(65.0f, 0.707f);
        fastEnv_ = 0.0f;
        slowEnv_ = 0.0f;
        gain_    = 0.0f;
        holdCnt_ = 0;
        isOpen_  = false;
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float threshNorm = smoothParam(0, 0.08f);
        float decayNorm  = smoothParam(1, 0.08f);
        float holdNorm   = smoothParam(2, 0.08f);
        float rangeNorm  = smoothParam(3, 0.08f);
        float hystNorm   = smoothParam(4, 0.08f);
        const bool muteMode = (getDiscreteParam(5) == 1);

        const float openDb   = -75.0f + threshNorm * 60.0f;
        const float hystDb   = 1.0f + hystNorm * 11.0f;
        const float closeDb  = openDb - hystDb;
        const int   holdSmp  = static_cast<int>(holdNorm * 0.200f * kFs);
        const float minGain  = (rangeNorm > 0.96f || muteMode) ? 0.0f : dbToLin(-rangeNorm * 80.0f);
        const float atkC     = timeMsToCoeff(0.4f);
        const float baseRelMs = 10.0f + decayNorm * 490.0f;

        for (int i = 0; i < n; ++i) {
            float xL = inL[i];
            float xR = inR[i];

            // High-passed key signal prevents 50/60 Hz mains hum from false-opening gate
            float key = fabsf(keyHpf_.process(0.5f * (xL + xR)));
            fastEnv_ = saFlushDenormal(fastEnv_ + ((key > fastEnv_) ? 0.12f : 0.004f) * (key - fastEnv_));
            slowEnv_ = saFlushDenormal(slowEnv_ + ((key > slowEnv_) ? 0.02f : 0.0005f) * (key - slowEnv_));

            float envDb = linToDb(fmaxf(fastEnv_, slowEnv_ * 0.85f));

            if (isOpen_) {
                if (envDb < closeDb) {
                    if (holdCnt_ > 0) {
                        --holdCnt_;
                    } else {
                        isOpen_ = false;
                    }
                } else {
                    holdCnt_ = holdSmp;
                }
            } else {
                if (envDb >= openDb) {
                    isOpen_  = true;
                    holdCnt_ = holdSmp;
                }
            }

            // ISP Decimator adaptive release: slower when signal was sustained, faster on staccato
            float relMs = baseRelMs * (muteMode ? 0.6f : (0.7f + 0.8f * saClampf(slowEnv_ * 4.0f, 0.0f, 1.0f)));
            float relC  = timeMsToCoeff(relMs);

            float target = isOpen_ ? 1.0f : minGain;
            float c      = (target > gain_) ? atkC : relC;
            gain_ = saFlushDenormal(gain_ + c * (target - gain_));

            outL[i] = saSanitizeSample(xL * gain_);
            outR[i] = saSanitizeSample(xR * gain_);
        }
    }

private:
    Biquad keyHpf_;
    float  fastEnv_ = 0.0f;
    float  slowEnv_ = 0.0f;
    float  gain_    = 0.0f;
    int    holdCnt_ = 0;
    bool   isOpen_  = false;
};

// ============================================================================
// 33. GRAPHIC + PARAMETRIC EQ (7-Band GE-7 + Sweepable Parametric Mid, Stereo)
// ============================================================================
class GraphicParaEqEngine : public PedalModel {
public:
    GraphicParaEqEngine()
        : PedalModel(EngineId::GraphicParaEq, "graphic_para_eq", "7-Band + Para EQ",
                     CategoryId::DynamicsEq, false) {
        // Bank 1 (Cyan): Core Guitar/Bass Graphic Bands
        defineContinuous(0, "100Hz",    "dB", 0.50f, -15.0f, 15.0f);
        defineContinuous(1, "400Hz",    "dB", 0.50f, -15.0f, 15.0f);
        defineContinuous(2, "800Hz",    "dB", 0.50f, -15.0f, 15.0f);
        defineContinuous(3, "3.2kHz",   "dB", 0.50f, -15.0f, 15.0f);
        // Bank 2 (Amber): Remaining Graphic Bands + Master Level
        defineContinuous(4, "200Hz",    "dB", 0.50f, -15.0f, 15.0f);
        defineContinuous(5, "1.6kHz",   "dB", 0.50f, -15.0f, 15.0f);
        defineContinuous(6, "6.4kHz",   "dB", 0.50f, -15.0f, 15.0f);
        defineContinuous(7, "LEVEL",    "dB", 0.50f, -15.0f, 15.0f);
        // Bank 3 (Magenta): Sweepable Studio Parametric Mid
        defineContinuous(8, "PARA FRQ", "Hz", 0.35f, 120.0f, 4000.0f);
        defineContinuous(9, "PARA GN",  "dB", 0.50f, -15.0f, 15.0f);
        defineContinuous(10,"PARA Q",   "",   0.30f, 0.5f,   6.0f);
    }

    void init() override {
        for (int b = 0; b < 8; ++b) {
            eqL_[b].reset();
            eqR_[b].reset();
            lastVals_[b] = -10.0f;
        }
        lastParaFreq_ = lastParaGain_ = lastParaQ_ = -10.0f;
        dcL_.reset();
        dcR_.reset();
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        static constexpr int   kBandSlot[7] = { 0, 4, 1, 2, 5, 3, 6 };
        static constexpr float kBandHz[7]   = { 100.0f, 200.0f, 400.0f, 800.0f, 1600.0f, 3200.0f, 6400.0f };

        for (int b = 0; b < 7; ++b) {
            float v = smoothParam(kBandSlot[b], 0.12f);
            if (fabsf(v - lastVals_[b]) > 1e-3f) {
                float db = (v - 0.5f) * 30.0f;
                if (b == 0) {
                    eqL_[b].setLowShelf(kBandHz[b], 0.85f, db);
                    eqR_[b].setLowShelf(kBandHz[b], 0.85f, db);
                } else if (b == 6) {
                    eqL_[b].setHighShelf(kBandHz[b], 0.85f, db);
                    eqR_[b].setHighShelf(kBandHz[b], 0.85f, db);
                } else {
                    eqL_[b].setPeak(kBandHz[b], 1.41f, db);
                    eqR_[b].setPeak(kBandHz[b], 1.41f, db);
                }
                lastVals_[b] = v;
            }
        }

        float pFreqNorm = smoothParam(8, 0.12f);
        float pGainNorm = smoothParam(9, 0.12f);
        float pQNorm    = smoothParam(10, 0.12f);
        if (fabsf(pFreqNorm - lastParaFreq_) > 1e-3f ||
            fabsf(pGainNorm - lastParaGain_) > 1e-3f ||
            fabsf(pQNorm - lastParaQ_) > 1e-3f) {
            float hz = 120.0f * powf(4000.0f / 120.0f, pFreqNorm);
            float db = (pGainNorm - 0.5f) * 30.0f;
            float q  = 0.5f + pQNorm * 5.5f;
            eqL_[7].setPeak(hz, q, db);
            eqR_[7].setPeak(hz, q, db);
            lastParaFreq_ = pFreqNorm;
            lastParaGain_ = pGainNorm;
            lastParaQ_    = pQNorm;
        }

        float lvlDb = (smoothParam(7, 0.08f) - 0.5f) * 30.0f;
        float gain  = dbToLin(lvlDb);

        for (int i = 0; i < n; ++i) {
            float yL = inL[i];
            float yR = inR[i];
            for (int b = 0; b < 8; ++b) {
                yL = eqL_[b].process(yL);
                yR = eqR_[b].process(yR);
            }
            outL[i] = saSanitizeSample(softOpAmpRail(dcL_.process(yL * gain)));
            outR[i] = saSanitizeSample(softOpAmpRail(dcR_.process(yR * gain)));
        }
    }

private:
    Biquad    eqL_[8];
    Biquad    eqR_[8];
    DcBlocker dcL_, dcR_;
    float     lastVals_[8] = {};
    float     lastParaFreq_ = -10.0f, lastParaGain_ = -10.0f, lastParaQ_ = -10.0f;
};

// ============================================================================
// 34. INDUCTOR WAH (CryBaby GCB95 / Vox V847 / Clyde Deluxe + Auto/Env Wah)
// ============================================================================
class InductorWahEngine : public PedalModel {
public:
    InductorWahEngine()
        : PedalModel(EngineId::InductorWah, "inductor_wah", "Fasel Inductor Wah",
                     CategoryId::FilterWah, false) {
        defineContinuous(0, "SWEEP",   "%",  0.50f, 0.0f, 100.0f);
        defineContinuous(1, "Q PEAK",  "%",  0.55f, 0.0f, 100.0f);
        defineEnum3     (2, "MODE",    0,    "PEDAL", "AUTO", "ENV");
        defineEnum3     (3, "VOICING", 0,    "CRYBABY", "VOX", "CLYDE");
        defineContinuous(4, "RATE",    "Hz", 0.25f, 0.2f, 8.0f);
        defineContinuous(5, "DEPTH",   "%",  0.75f, 0.0f, 100.0f);
        defineContinuous(6, "MIX",     "%",  1.00f, 0.0f, 100.0f);
        defineContinuous(7, "LEVEL",   "%",  0.60f, 0.0f, 100.0f);
    }

    void init() override {
        svfL_.reset();
        svfR_.reset();
        transL_.reset();
        transR_.reset();
        dcL_.reset();
        dcR_.reset();
        lfoPhase_ = 0.0f;
        env_ = 0.0f;
        smoothSweep_ = getParam(0);
    }

    void onTapTempo(float intervalMs) override {
        if (intervalMs < 125.0f || intervalMs > 5000.0f) return;
        float hz = 1000.0f / intervalMs;
        float norm = saClampf((hz - 0.2f) / (8.0f - 0.2f), 0.0f, 1.0f);
        setParam(4, norm);
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        const int mode    = getDiscreteParam(2); // 0=PEDAL, 1=AUTO, 2=ENV
        const int voicing = getDiscreteParam(3); // 0=CRYBABY, 1=VOX, 2=CLYDE

        float sweepKnob = smoothParam(0, 0.06f);
        float qKnob     = smoothParam(1, 0.08f);
        float rateKnob  = smoothParam(4, 0.08f);
        float depth     = smoothParam(5, 0.08f);
        float mix       = smoothParam(6, 0.08f);
        float level     = smoothParam(7, 0.08f);

        // Authentic Fasel inductor sweep ranges per voicing
        float fMin = 380.0f, fMax = 2150.0f, baseQ = 3.6f;
        if (voicing == 1) { // Vox V847: brighter, vocal open chime
            fMin = 420.0f; fMax = 2450.0f; baseQ = 3.1f;
        } else if (voicing == 2) { // Clyde Deluxe: deep throaty growl
            fMin = 310.0f; fMax = 1950.0f; baseQ = 4.2f;
        }
        const float q       = baseQ * (0.45f + qKnob * 1.45f);
        const float lfoHz   = 0.2f + rateKnob * 7.8f;
        const float lfoInc  = lfoHz / kFs;
        const float outGain = 0.35f + level * 1.15f;

        for (int i = 0; i < n; ++i) {
            float xL = inL[i];
            float xR = inR[i];

            float pos = sweepKnob;
            if (mode == 1) { // Auto-LFO Wah
                lfoPhase_ += lfoInc;
                if (lfoPhase_ >= 1.0f) lfoPhase_ -= 1.0f;
                float lfo = 0.5f - 0.5f * cosf(kTwoPi * lfoPhase_);
                pos = saClampf(sweepKnob * (1.0f - depth * 0.7f) + lfo * depth, 0.0f, 1.0f);
            } else if (mode == 2) { // Envelope Auto-Wah
                float det = fmaxf(fabsf(xL), fabsf(xR));
                float c   = (det > env_) ? 0.015f : 0.00045f;
                env_ = saFlushDenormal(env_ + c * (det - env_));
                float envPos = saClampf(env_ * (3.0f + depth * 12.0f), 0.0f, 1.0f);
                pos = saClampf(sweepKnob * 0.35f + envPos * (0.3f + 0.7f * depth), 0.0f, 1.0f);
            }

            // Smooth treadle taper (audio log curve like ICAR wah pot!)
            smoothSweep_ = saFlushDenormal(smoothSweep_ + 0.01f * (pos - smoothSweep_));
            if ((i & 3) == 0) {
                float fc = fMin * exp2f(log2f(fMax / fMin) * smoothSweep_);
                svfL_.setParams(fc, q);
                svfR_.g  = svfL_.g;
                svfR_.k  = svfL_.k;
                svfR_.a1 = svfL_.a1;
                svfR_.a2 = svfL_.a2;
                svfR_.a3 = svfL_.a3;
            }

            // Subtle BC109B transistor warmth into resonant inductor filter
            float dL = transL_.process(ClipTopology::TanhSoft, xL * 1.15f);
            float dR = transR_.process(ClipTopology::TanhSoft, xR * 1.15f);

            ZdfSvf::Out oL = svfL_.processAll(dL);
            ZdfSvf::Out oR = svfR_.processAll(dR);

            // Real wah topology sums resonant BP peak + subtle LP body so heel-down stays musical
            float wL = (oL.bp * (1.15f + 0.25f * qKnob) + oL.lp * 0.28f) * 0.72f;
            float wR = (oR.bp * (1.15f + 0.25f * qKnob) + oR.lp * 0.28f) * 0.72f;

            outL[i] = saSanitizeSample(dcL_.process((xL * (1.0f - mix) + wL * mix) * outGain));
            outR[i] = saSanitizeSample(dcR_.process((xR * (1.0f - mix) + wR * mix) * outGain));
        }
    }

private:
    ZdfSvf      svfL_, svfR_;
    AdaaClipper transL_, transR_;
    DcBlocker   dcL_, dcR_;
    float       lfoPhase_ = 0.0f;
    float       env_ = 0.0f;
    float       smoothSweep_ = 0.5f;
};

// ============================================================================
// 35. ENVELOPE FILTER (Mu-Tron III / EHX Q-Tron Optical Vactrol Filter)
// ============================================================================
class EnvelopeFilterEngine : public PedalModel {
public:
    EnvelopeFilterEngine()
        : PedalModel(EngineId::EnvelopeFilter, "envelope_filter", "Mu-Tron III Env Filter",
                     CategoryId::FilterWah, false) {
        defineContinuous(0, "SENS",   "%",  0.55f, 0.0f, 100.0f);
        defineContinuous(1, "PEAK",   "%",  0.65f, 0.0f, 100.0f);
        defineEnum3     (2, "FILTER", 0,    "LP", "BP", "HP");
        defineToggle    (3, "DRIVE",  false, "UP", "DOWN");
        defineToggle    (4, "RANGE",  false, "LOW", "HIGH");
        defineContinuous(5, "DECAY",  "ms", 0.35f, 20.0f, 400.0f);
        defineContinuous(6, "BLEND",  "%",  0.90f, 0.0f, 100.0f);
        defineContinuous(7, "LEVEL",  "%",  0.60f, 0.0f, 100.0f);
    }

    void init() override {
        svfL_.reset();
        svfR_.reset();
        vactrol_.reset();
        satL_.reset();
        satR_.reset();
        dcL_.reset();
        dcR_.reset();
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        const int  fMode   = getDiscreteParam(2); // 0=LP, 1=BP, 2=HP
        const bool sweepDn = (getDiscreteParam(3) == 1);
        const bool hiRange = (getDiscreteParam(4) == 1);

        float sens    = smoothParam(0, 0.08f);
        float peak    = smoothParam(1, 0.08f);
        float decay   = smoothParam(5, 0.08f);
        float blend   = smoothParam(6, 0.08f);
        float level   = smoothParam(7, 0.08f);

        const float atkC    = timeMsToCoeff(5.0f);
        const float relC    = timeMsToCoeff(20.0f + decay * 380.0f);
        const float fMin    = hiRange ? 320.0f  : 110.0f;
        const float fMax    = hiRange ? 4400.0f : 2100.0f;
        const float logSpan = log2f(fMax / fMin);
        const float q       = 1.2f + peak * peak * 11.0f;
        const float outGain = 0.35f + level * 1.15f;

        for (int i = 0; i < n; ++i) {
            float xL = inL[i];
            float xR = inR[i];

            float det = fmaxf(fabsf(xL), fabsf(xR));
            float env = vactrol_.process(det, atkC, relC);

            if ((i & 3) == 0) {
                float mod = saClampf(env * (1.8f + sens * sens * 26.0f), 0.0f, 1.0f);
                float pos = sweepDn ? (1.0f - mod) : mod;
                float fc  = fMin * exp2f(logSpan * pos);
                svfL_.setParams(fc, q);
                svfR_.g  = svfL_.g;
                svfR_.k  = svfL_.k;
                svfR_.a1 = svfL_.a1;
                svfR_.a2 = svfL_.a2;
                svfR_.a3 = svfL_.a3;
            }

            ZdfSvf::Out oL = svfL_.processAll(xL);
            ZdfSvf::Out oR = svfR_.processAll(xR);

            float wL = (fMode == 0) ? oL.lp : ((fMode == 1) ? oL.bp : oL.hp);
            float wR = (fMode == 0) ? oR.lp : ((fMode == 1) ? oR.bp : oR.hp);

            // Soft op-amp output headroom prevents resonant peaks from clipping harshly
            wL = satL_.process(ClipTopology::TanhSoft, wL * 0.85f);
            wR = satR_.process(ClipTopology::TanhSoft, wR * 0.85f);

            outL[i] = saSanitizeSample(dcL_.process((xL * (1.0f - blend) + wL * blend) * outGain));
            outR[i] = saSanitizeSample(dcR_.process((xR * (1.0f - blend) + wR * blend) * outGain));
        }
    }

private:
    ZdfSvf          svfL_, svfR_;
    VactrolSmoother vactrol_;
    AdaaClipper     satL_, satR_;
    DcBlocker       dcL_, dcR_;
};

} // anonymous namespace

// ============================================================================
// Factory Functions (EngineId 24..35)
// ============================================================================
PedalModel* createEngine_FenderAmp()      { static FenderAmpEngine      e; return &e; }
PedalModel* createEngine_VoxAmp()         { static VoxAmpEngine         e; return &e; }
PedalModel* createEngine_MarshallAmp()    { static MarshallAmpEngine    e; return &e; }
PedalModel* createEngine_HighGainAmp()    { static HighGainAmpEngine    e; return &e; }
PedalModel* createEngine_SansAmpBass()    { static SansAmpBassEngine    e; return &e; }
PedalModel* createEngine_OtaCompressor()  { static OtaCompressorEngine  e; return &e; }
PedalModel* createEngine_OpticalComp()    { static OpticalCompEngine    e; return &e; }
PedalModel* createEngine_FetLimiter()     { static FetLimiterEngine     e; return &e; }
PedalModel* createEngine_NoiseGate()      { static NoiseGateEngine      e; return &e; }
PedalModel* createEngine_GraphicParaEq()  { static GraphicParaEqEngine  e; return &e; }
PedalModel* createEngine_InductorWah()    { static InductorWahEngine    e; return &e; }
PedalModel* createEngine_EnvelopeFilter() { static EnvelopeFilterEngine e; return &e; }

} // namespace DspEffects
