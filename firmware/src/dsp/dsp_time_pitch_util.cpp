// ============================================================================
// Scentless Apprentice V3 — White-Box Delay, Reverb, Pitch & Utility Engines
// Implements EngineId 44..55 (12 Studio DSP Engines)
// - Delay/Reverb/Pitch buffers allocated in init() from 2 MB PSRAM ScratchPool
// - StereoLooper uses DEDICATED 3.5 MB persistent PSRAM buffers (survives swaps!)
// - Zero heap allocation in process(); denormal & NaN safe throughout.
// ============================================================================

#include "dsp_effects.h"
#include "dsp_engines_internal.h"
#include "dsp_primitives.h"

#include <atomic>
#include <math.h>
#include <string.h>

namespace DspEffects {

using namespace DspPrim;

namespace {

static inline float subdivMultiplier(int subdivIdx) {
    // 0: 1/4 (1.0), 1: DOT8 (0.75), 2: 1/8 (0.5), 3: TRIP (0.3333)
    static constexpr float kMul[4] = { 1.0f, 0.75f, 0.5f, 0.3333333f };
    return kMul[subdivIdx & 3];
}

// Dual-window Hann-crossfaded granular pitch shifter (zero-alloc; uses external DelayLine)
struct GranularPitchVoice {
    float phA = 0.0f;
    float phB = 0.5f;

    void reset() {
        phA = 0.0f;
        phB = 0.5f;
    }

    // ratio: 0.5 = -1 oct, 0.25 = -2 oct, 1.4983 = +5th, 2.0 = +1 oct, 4.0 = +2 oct
    inline float read(const DelayLine& line, float ratio, float windowSamples = 1800.0f) {
        // Delay read offset rate = (1 - ratio) samples/sample
        float phInc = (1.0f - ratio) / windowSamples;
        phA += phInc;
        phB += phInc;
        if (phA >= 1.0f) phA -= 1.0f;
        if (phA <  0.0f) phA += 1.0f;
        if (phB >= 1.0f) phB -= 1.0f;
        if (phB <  0.0f) phB += 1.0f;

        // Raised-cosine (Hann) crossfade windows (180 deg apart -> constant unity sum!)
        float wA = 0.5f - 0.5f * cosf(kTwoPi * phA);
        float wB = 0.5f - 0.5f * cosf(kTwoPi * phB);

        float dA = 8.0f + phA * windowSamples;
        float dB = 8.0f + phB * windowSamples;
        return line.readLinear(dA) * wA + line.readLinear(dB) * wB;
    }
};

// ============================================================================
// 44. BBD DELAY (Boss DM-2 / EHX Deluxe Memory Man / MXR Carbon Copy)
// ============================================================================
class BbdDelayEngine : public PedalModel {
public:
    BbdDelayEngine()
        : PedalModel(EngineId::BbdDelay, "bbd_delay", "Analog BBD Delay",
                     CategoryId::DelayEcho, true) {
        defineContinuous(0, "TIME",      "ms", 0.45f, 20.0f, 650.0f);
        defineContinuous(1, "REPEATS",   "%",  0.48f, 0.0f,  100.0f);
        defineContinuous(2, "MIX",       "%",  0.42f, 0.0f,  100.0f);
        defineContinuous(3, "MOD DEPTH", "%",  0.22f, 0.0f,  100.0f);
        defineContinuous(4, "MOD RATE",  "Hz", 0.20f, 0.2f,  5.0f);
        defineContinuous(5, "TONE",      "%",  0.45f, 0.0f,  100.0f);
        defineContinuous(6, "GRIT",      "%",  0.35f, 0.0f,  100.0f);
        defineEnum4     (7, "SUBDIV",    0,    "1/4", "DOT8", "1/8", "TRIP");
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        constexpr int kCap = 32768; // ~743 ms per stereo channel
        bbdL_.init(pool.allocWorkspaceFloats(kCap), kCap);
        bbdR_.init(pool.allocWorkspaceFloats(kCap), kCap);
        fbHpfL_.reset(); fbHpfR_.reset();
        fbHpfL_.setHighPass(95.0f, 0.707f);
        fbHpfR_.setHighPass(95.0f, 0.707f);
        dcL_.reset(); dcR_.reset();
        fbL_ = fbR_ = 0.0f;
        modPhase_ = 0.0f;
        smoothDelaySmp_ = (20.0f + getParam(0) * 630.0f) * 0.001f * kFs;
    }

    void onTapTempo(float intervalMs) override {
        float clamped = saClampf(intervalMs, 20.0f, 650.0f);
        setParam(0, (clamped - 20.0f) / (650.0f - 20.0f));
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float timeN    = smoothParam(0, 0.05f);
        float repeats  = smoothParam(1, 0.08f);
        float mix      = smoothParam(2, 0.08f);
        float modDepth = smoothParam(3, 0.08f);
        float modRateN = smoothParam(4, 0.08f);
        float tone     = smoothParam(5, 0.08f);
        float grit     = smoothParam(6, 0.08f);
        const int subdiv = getDiscreteParam(7);

        const float targetMs  = saClampf((20.0f + timeN * 630.0f) * subdivMultiplier(subdiv), 18.0f, 680.0f);
        const float targetSmp = targetMs * 0.001f * kFs;
        // Allow runaway analog self-oscillation above 90%, tamed safely by soft clip!
        const float fbGain    = repeats * 1.06f;
        const float modHz     = 0.2f + modRateN * 4.8f;
        const float modInc    = modHz / kFs;
        // Longer BBD delay naturally drops clock frequency -> darker warm repeats!
        const float clockHz   = (1400.0f + tone * 4400.0f) * (1.15f - 0.35f * timeN);
        const float satAmt    = 0.20f + grit * 0.75f;

        for (int i = 0; i < n; ++i) {
            // Smooth analog delay-time slewing gives genuine BBD pitch-bend on knob turn
            smoothDelaySmp_ = saFlushDenormal(smoothDelaySmp_ + 0.0012f * (targetSmp - smoothDelaySmp_));

            modPhase_ += modInc;
            if (modPhase_ >= 1.0f) modPhase_ -= 1.0f;
            float lfoL = sinf(kTwoPi * modPhase_);
            float lfoR = sinf(kTwoPi * (modPhase_ + 0.25f));

            float modSmp = modDepth * 0.0045f * kFs; // up to ±4.5 ms DMM chorus/vibrato
            float dL = saClampf(smoothDelaySmp_ + lfoL * modSmp, 32.0f, 32000.0f);
            float dR = saClampf(smoothDelaySmp_ + lfoR * modSmp, 32.0f, 32000.0f);

            float xL = inL[i];
            float xR = inR[i];

            float feedL = xL + tanhf(fbHpfL_.process(fbL_) * (1.0f + grit * 0.8f)) * fbGain;
            float feedR = xR + tanhf(fbHpfR_.process(fbR_) * (1.0f + grit * 0.8f)) * fbGain;

            float wL = bbdL_.process(feedL, dL, clockHz, satAmt);
            float wR = bbdR_.process(feedR, dR, clockHz, satAmt);

            fbL_ = saFlushDenormal(wL);
            fbR_ = saFlushDenormal(wR);

            outL[i] = saSanitizeSample(dcL_.process(xL * (1.0f - 0.45f * mix) + wL * mix));
            outR[i] = saSanitizeSample(dcR_.process(xR * (1.0f - 0.45f * mix) + wR * mix));
        }
    }

private:
    BbdDelayStage bbdL_, bbdR_;
    Biquad        fbHpfL_, fbHpfR_;
    DcBlocker     dcL_, dcR_;
    float         fbL_ = 0.0f, fbR_ = 0.0f;
    float         modPhase_ = 0.0f;
    float         smoothDelaySmp_ = 13230.0f;
};

// ============================================================================
// 45. TAPE ECHO (Roland RE-201 Space Echo / EP-3 — 3-Head + Wow/Flutter + Spring)
// ============================================================================
class TapeEchoEngine : public PedalModel {
public:
    TapeEchoEngine()
        : PedalModel(EngineId::TapeEcho, "tape_echo", "RE-201 Tape Echo",
                     CategoryId::DelayEcho, true) {
        defineContinuous(0, "TIME",     "ms", 0.40f, 40.0f, 1000.0f);
        defineContinuous(1, "REPEATS",  "%",  0.52f, 0.0f,  100.0f);
        defineContinuous(2, "MIX",      "%",  0.45f, 0.0f,  100.0f);
        defineEnum4     (3, "HEADS",    1,    "HEAD1", "H1+H2", "H2+H3", "ALL3");
        defineContinuous(4, "WOW/FLUT", "%",  0.35f, 0.0f,  100.0f);
        defineContinuous(5, "TAPE AGE", "%",  0.40f, 0.0f,  100.0f);
        defineContinuous(6, "SPRING",   "%",  0.20f, 0.0f,  100.0f);
        defineEnum4     (7, "SUBDIV",   0,    "1/4", "DOT8", "1/8", "TRIP");
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        constexpr int kTapeCap = 65536; // ~1.48 s stereo tape loop
        tapeL_.init(pool.allocWorkspaceFloats(kTapeCap), kTapeCap);
        tapeR_.init(pool.allocWorkspaceFloats(kTapeCap), kTapeCap);
        spring_.init(pool.allocWorkspaceFloats(DispersiveSpring::kRequiredFloats));

        tapeLpfL_.reset(); tapeLpfR_.reset();
        tapeHpfL_.reset(); tapeHpfR_.reset();
        headBumpL_.reset(); headBumpR_.reset();
        tapeSatL_.reset(); tapeSatR_.reset();
        dcL_.reset(); dcR_.reset();

        tapeHpfL_.setHighPass(85.0f, 0.707f);
        tapeHpfR_.setHighPass(85.0f, 0.707f);
        headBumpL_.setPeak(115.0f, 0.9f, 2.5f);
        headBumpR_.setPeak(115.0f, 0.9f, 2.5f);

        fbL_ = fbR_ = 0.0f;
        wowPhase_ = 0.0f;
        flutPhase_ = 0.0f;
        lastAge_ = -1.0f;
        smoothDelaySmp_ = (40.0f + getParam(0) * 960.0f) * 0.001f * kFs;
    }

    void onTapTempo(float intervalMs) override {
        float clamped = saClampf(intervalMs, 40.0f, 1000.0f);
        setParam(0, (clamped - 40.0f) / (1000.0f - 40.0f));
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float timeN    = smoothParam(0, 0.05f);
        float repeats  = smoothParam(1, 0.08f);
        float mix      = smoothParam(2, 0.08f);
        float wowFlut  = smoothParam(4, 0.08f);
        float age      = smoothParam(5, 0.08f);
        float sprMix   = smoothParam(6, 0.08f);
        const int heads  = getDiscreteParam(3); // 0=H1, 1=H1+H2, 2=H2+H3, 3=ALL3
        const int subdiv = getDiscreteParam(7);

        if (fabsf(age - lastAge_) > 1e-3f) {
            float lpfHz = 6200.0f - age * 4300.0f; // 6.2 kHz fresh tape -> 1.9 kHz worn oxide
            tapeLpfL_.setLowPass(lpfHz, 0.707f);
            tapeLpfR_.setLowPass(lpfHz, 0.707f);
            lastAge_ = age;
        }

        const float targetMs  = saClampf((40.0f + timeN * 960.0f) * subdivMultiplier(subdiv), 35.0f, 1100.0f);
        const float targetSmp = targetMs * 0.001f * kFs;
        const float fbGain    = repeats * 1.04f;
        const float satDrv    = 1.05f + age * 1.95f;

        // Authentic RE-201 3-head tap weights (Head 1 = 0.38x, Head 2 = 0.68x, Head 3 = 1.00x)
        const float w1 = (heads == 0 || heads == 1 || heads == 3) ? 1.0f : 0.0f;
        const float w2 = (heads == 1 || heads == 2 || heads == 3) ? 1.0f : 0.0f;
        const float w3 = (heads == 2 || heads == 3) ? 1.0f : 0.0f;
        const float normHead = 1.0f / (w1 + w2 + w3);

        for (int i = 0; i < n; ++i) {
            // Motor capstan inertia slewing gives iconic Space Echo pitch sweep!
            smoothDelaySmp_ = saFlushDenormal(smoothDelaySmp_ + 0.0009f * (targetSmp - smoothDelaySmp_));

            wowPhase_  += 0.68f / kFs;
            flutPhase_ += 6.40f / kFs;
            if (wowPhase_  >= 1.0f) wowPhase_  -= 1.0f;
            if (flutPhase_ >= 1.0f) flutPhase_ -= 1.0f;

            float drift = (sinf(kTwoPi * wowPhase_) * 0.75f + sinf(kTwoPi * flutPhase_) * 0.25f) *
                          wowFlut * 0.0032f * kFs;

            float xL = inL[i];
            float xR = inR[i];

            // Record head: magnetic tape saturation + feedback injection
            float recL = tapeSatL_.process(ClipTopology::TanhSoft, (xL + fbL_ * fbGain) * satDrv) / (0.55f + 0.45f * satDrv);
            float recR = tapeSatR_.process(ClipTopology::TanhSoft, (xR + fbR_ * fbGain) * satDrv) / (0.55f + 0.45f * satDrv);

            tapeL_.write(recL);
            tapeR_.write(recR);

            float d3 = saClampf(smoothDelaySmp_ + drift, 48.0f, 64000.0f);
            float d2 = d3 * 0.68f;
            float d1 = d3 * 0.38f;

            float tapL = 0.0f, tapR = 0.0f;
            if (w1 > 0.0f) { tapL += tapeL_.readHermite(d1); tapR += tapeR_.readHermite(d1 * 1.008f); }
            if (w2 > 0.0f) { tapL += tapeL_.readHermite(d2); tapR += tapeR_.readHermite(d2 * 0.992f); }
            if (w3 > 0.0f) { tapL += tapeL_.readHermite(d3); tapR += tapeR_.readHermite(d3); }
            tapL *= normHead;
            tapR *= normHead;

            // Playback head EQ (head bump + worn tape HF rolloff)
            float wetL = headBumpL_.process(tapeLpfL_.process(tapeHpfL_.process(tapL)));
            float wetR = headBumpR_.process(tapeLpfR_.process(tapeHpfR_.process(tapR)));

            fbL_ = saFlushDenormal(wetL);
            fbR_ = saFlushDenormal(wetR);

            // RE-201 integrated spring reverb tank blend
            float spr = 0.0f;
            if (sprMix > 0.005f) {
                spr = spring_.process(0.5f * (xL + xR + wetL * 0.5f + wetR * 0.5f), 0.45f, 0.55f) * sprMix * 0.75f;
            }

            outL[i] = saSanitizeSample(dcL_.process(xL * (1.0f - 0.42f * mix) + wetL * mix + spr));
            outR[i] = saSanitizeSample(dcR_.process(xR * (1.0f - 0.42f * mix) + wetR * mix + spr));
        }
    }

private:
    DelayLine        tapeL_, tapeR_;
    DispersiveSpring spring_;
    Biquad           tapeLpfL_, tapeLpfR_, tapeHpfL_, tapeHpfR_, headBumpL_, headBumpR_;
    AdaaClipper      tapeSatL_, tapeSatR_;
    DcBlocker        dcL_, dcR_;
    float            fbL_ = 0.0f, fbR_ = 0.0f;
    float            wowPhase_ = 0.0f, flutPhase_ = 0.0f;
    float            lastAge_ = -1.0f;
    float            smoothDelaySmp_ = 17640.0f;
};

// ============================================================================
// 46. DIGITAL DELAY (TC 2290 Dynamic Ducking + Ping-Pong + Dual Subdivisions)
// ============================================================================
class DigitalDelayEngine : public PedalModel {
public:
    DigitalDelayEngine()
        : PedalModel(EngineId::DigitalDelay, "digital_delay", "TC 2290 Digital Delay",
                     CategoryId::DelayEcho, true) {
        defineContinuous(0, "TIME",     "ms", 0.28f, 10.0f,   1500.0f);
        defineContinuous(1, "FEEDBACK", "%",  0.45f, 0.0f,    100.0f);
        defineContinuous(2, "MIX",      "%",  0.40f, 0.0f,    100.0f);
        defineEnum3     (3, "MODE",     1,    "STEREO", "PINGPONG", "DUAL");
        defineContinuous(4, "DUCK",     "%",  0.25f, 0.0f,    100.0f);
        defineContinuous(5, "MOD",      "%",  0.18f, 0.0f,    100.0f);
        defineContinuous(6, "HI CUT",   "Hz", 0.75f, 1000.0f, 16000.0f);
        defineEnum4     (7, "SUBDIV",   0,    "1/4", "DOT8", "1/8", "TRIP");
        defineContinuous(8, "LO CUT",   "Hz", 0.15f, 20.0f,   600.0f);
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        constexpr int kCap = 70000; // >1.58 s per channel @ 44.1 kHz
        lineL_.init(pool.allocWorkspaceFloats(kCap), kCap);
        lineR_.init(pool.allocWorkspaceFloats(kCap), kCap);
        hiCutL_.reset(); hiCutR_.reset();
        loCutL_.reset(); loCutR_.reset();
        dcL_.reset(); dcR_.reset();
        fbL_ = fbR_ = 0.0f;
        duckEnv_ = 0.0f;
        modPhase_ = 0.0f;
        lastHi_ = lastLo_ = -1.0f;
        smoothSmp_ = (10.0f + getParam(0) * 1490.0f) * 0.001f * kFs;
    }

    void onTapTempo(float intervalMs) override {
        float clamped = saClampf(intervalMs, 10.0f, 1500.0f);
        setParam(0, (clamped - 10.0f) / (1500.0f - 10.0f));
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float timeN  = smoothParam(0, 0.06f);
        float fbN    = smoothParam(1, 0.08f);
        float mix    = smoothParam(2, 0.08f);
        float duck   = smoothParam(4, 0.08f);
        float mod    = smoothParam(5, 0.08f);
        float hiN    = smoothParam(6, 0.08f);
        float loN    = smoothParam(8, 0.08f);
        const int mode   = getDiscreteParam(3); // 0=STEREO, 1=PINGPONG, 2=DUAL
        const int subdiv = getDiscreteParam(7);

        if (fabsf(hiN - lastHi_) > 1e-3f) {
            float hz = 1000.0f * powf(16.0f, hiN);
            hiCutL_.setLowPass(hz, 0.707f);
            hiCutR_.setLowPass(hz, 0.707f);
            lastHi_ = hiN;
        }
        if (fabsf(loN - lastLo_) > 1e-3f) {
            float hz = 20.0f * powf(30.0f, loN);
            loCutL_.setHighPass(hz, 0.707f);
            loCutR_.setHighPass(hz, 0.707f);
            lastLo_ = loN;
        }

        const float targetMs  = saClampf((10.0f + timeN * 1490.0f) * subdivMultiplier(subdiv), 10.0f, 1520.0f);
        const float targetSmp = targetMs * 0.001f * kFs;
        const float fbGain    = fbN * 0.96f;

        for (int i = 0; i < n; ++i) {
            smoothSmp_ = saFlushDenormal(smoothSmp_ + 0.002f * (targetSmp - smoothSmp_));

            modPhase_ += 0.85f / kFs;
            if (modPhase_ >= 1.0f) modPhase_ -= 1.0f;
            float mL = sinf(kTwoPi * modPhase_) * mod * 0.0022f * kFs;
            float mR = sinf(kTwoPi * (modPhase_ + 0.25f)) * mod * 0.0022f * kFs;

            float xL = inL[i];
            float xR = inR[i];

            // TC 2290 dynamic ducking envelope
            float amp = fmaxf(fabsf(xL), fabsf(xR));
            float dcC = (amp > duckEnv_) ? 0.025f : 0.00018f;
            duckEnv_ = saFlushDenormal(duckEnv_ + dcC * (amp - duckEnv_));
            float duckGain = 1.0f / (1.0f + duck * 16.0f * duckEnv_);

            float dL = saClampf(smoothSmp_ + mL, 16.0f, 69000.0f);
            float dR = (mode == 2) ? saClampf(smoothSmp_ * 0.75f + mR, 16.0f, 69000.0f) // Dual: 1/4 + dot8!
                                   : saClampf(smoothSmp_ + mR, 16.0f, 69000.0f);

            float wL = lineL_.readHermite(dL);
            float wR = lineR_.readHermite(dR);

            float fL = loCutL_.process(hiCutL_.process(wL));
            float fR = loCutR_.process(hiCutR_.process(wR));

            if (mode == 1) { // True Stereo Ping-Pong: mono sum enters L, bounces L->R->L
                float mono = 0.5f * (xL + xR);
                lineL_.write(mono + fR * fbGain);
                lineR_.write(fL * fbGain);
            } else {
                lineL_.write(xL + fL * fbGain);
                lineR_.write(xR + fR * fbGain);
            }

            float wetOutL = wL * mix * duckGain;
            float wetOutR = wR * mix * duckGain;
            outL[i] = saSanitizeSample(dcL_.process(xL * (1.0f - 0.35f * mix) + wetOutL));
            outR[i] = saSanitizeSample(dcR_.process(xR * (1.0f - 0.35f * mix) + wetOutR));
        }
    }

private:
    DelayLine lineL_, lineR_;
    Biquad    hiCutL_, hiCutR_, loCutL_, loCutR_;
    DcBlocker dcL_, dcR_;
    float     fbL_ = 0.0f, fbR_ = 0.0f;
    float     duckEnv_ = 0.0f;
    float     modPhase_ = 0.0f;
    float     lastHi_ = -1.0f, lastLo_ = -1.0f;
    float     smoothSmp_ = 19000.0f;
};

// ============================================================================
// 47. REVERSE DELAY (Dual-Window Hann-Crossfaded Reverse + Octave/Half Reverse)
// ============================================================================
class ReverseDelayEngine : public PedalModel {
public:
    ReverseDelayEngine()
        : PedalModel(EngineId::ReverseDelay, "reverse_delay", "Reverse / Oct-Rev Delay",
                     CategoryId::DelayEcho, true) {
        defineContinuous(0, "TIME",     "ms", 0.45f, 80.0f, 1200.0f);
        defineContinuous(1, "FEEDBACK", "%",  0.40f, 0.0f,  95.0f);
        defineContinuous(2, "MIX",      "%",  0.55f, 0.0f,  100.0f);
        defineEnum3     (3, "MODE",     0,    "REVERSE", "OCT-REV", "HALF-REV");
        defineContinuous(4, "TONE",     "%",  0.65f, 0.0f,  100.0f);
        defineContinuous(5, "MOD",      "%",  0.15f, 0.0f,  100.0f);
        defineEnum4     (6, "SUBDIV",   0,    "1/4", "DOT8", "1/8", "TRIP");
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        constexpr int kCap = 65536;
        lineL_.init(pool.allocWorkspaceFloats(kCap), kCap);
        lineR_.init(pool.allocWorkspaceFloats(kCap), kCap);
        lpfL_.reset(); lpfR_.reset();
        dcL_.reset(); dcR_.reset();
        phA_ = 0.0f;
        phB_ = 0.5f;
        modPhase_ = 0.0f;
        fbL_ = fbR_ = 0.0f;
        lastTone_ = -1.0f;
    }

    void onTapTempo(float intervalMs) override {
        float clamped = saClampf(intervalMs, 80.0f, 1200.0f);
        setParam(0, (clamped - 80.0f) / (1200.0f - 80.0f));
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float timeN  = smoothParam(0, 0.06f);
        float fbN    = smoothParam(1, 0.08f);
        float mix    = smoothParam(2, 0.08f);
        float tone   = smoothParam(4, 0.08f);
        float mod    = smoothParam(5, 0.08f);
        const int mode   = getDiscreteParam(3); // 0=REV (-1x), 1=OCT-REV (-2x), 2=HALF-REV (-0.5x)
        const int subdiv = getDiscreteParam(6);

        if (fabsf(tone - lastTone_) > 1e-3f) {
            float fc = 1200.0f * powf(10.0f, tone);
            lpfL_.setLowPass(fc, 0.707f);
            lpfR_.setLowPass(fc, 0.707f);
            lastTone_ = tone;
        }

        const float winMs  = saClampf((80.0f + timeN * 1120.0f) * subdivMultiplier(subdiv), 60.0f, 1200.0f);
        const float winSmp = winMs * 0.001f * kFs;
        // Reverse playback reads backward at rate R relative to write head:
        // Delay grows by (1 + speed) samples per sample (2.0 for -1x, 3.0 for -2x, 1.5 for -0.5x)!
        const float revSpeed = (mode == 1) ? 2.0f : ((mode == 2) ? 0.5f : 1.0f);
        const float delaySpan = saClampf(winSmp, 1200.0f, 58000.0f);
        const float phInc     = (1.0f + revSpeed) / delaySpan;
        const float fbGain    = fbN * 0.88f;

        for (int i = 0; i < n; ++i) {
            phA_ += phInc;
            phB_ += phInc;
            if (phA_ >= 1.0f) phA_ -= 1.0f;
            if (phB_ >= 1.0f) phB_ -= 1.0f;

            modPhase_ += 0.75f / kFs;
            if (modPhase_ >= 1.0f) modPhase_ -= 1.0f;
            float mSmp = sinf(kTwoPi * modPhase_) * mod * 0.003f * kFs;

            float xL = inL[i];
            float xR = inR[i];
            lineL_.write(xL + fbL_ * fbGain);
            lineR_.write(xR + fbR_ * fbGain);

            // Hann-squared smooth overlap windows guarantee zero clicks at segment reset!
            float wA = 0.5f - 0.5f * cosf(kTwoPi * phA_);
            float wB = 0.5f - 0.5f * cosf(kTwoPi * phB_);

            float dA = saClampf(32.0f + phA_ * delaySpan + mSmp, 16.0f, 64000.0f);
            float dB = saClampf(32.0f + phB_ * delaySpan - mSmp, 16.0f, 64000.0f);

            float revL = lineL_.readLinear(dA) * wA + lineL_.readLinear(dB) * wB;
            float revR = lineR_.readLinear(dB) * wB + lineR_.readLinear(dA) * wA;

            revL = lpfL_.process(revL);
            revR = lpfR_.process(revR);
            fbL_ = saFlushDenormal(revL);
            fbR_ = saFlushDenormal(revR);

            outL[i] = saSanitizeSample(dcL_.process(xL * (1.0f - mix) + revL * mix));
            outR[i] = saSanitizeSample(dcR_.process(xR * (1.0f - mix) + revR * mix));
        }
    }

private:
    DelayLine lineL_, lineR_;
    Biquad    lpfL_, lpfR_;
    DcBlocker dcL_, dcR_;
    float     phA_ = 0.0f, phB_ = 0.5f;
    float     modPhase_ = 0.0f;
    float     fbL_ = 0.0f, fbR_ = 0.0f;
    float     lastTone_ = -1.0f;
};

// ============================================================================
// 48. SPRING REVERB (Fender 6G15 Outboard Spring Tank + Surf Drip!)
// ============================================================================
class SpringReverbEngine : public PedalModel {
public:
    SpringReverbEngine()
        : PedalModel(EngineId::SpringReverb, "spring_reverb", "6G15 Spring Reverb",
                     CategoryId::Reverb, true) {
        defineContinuous(0, "DWELL",    "%",  0.55f, 0.0f, 100.0f);
        defineContinuous(1, "MIX",      "%",  0.42f, 0.0f, 100.0f);
        defineContinuous(2, "TONE",     "%",  0.60f, 0.0f, 100.0f);
        defineContinuous(3, "DRIP",     "%",  0.60f, 0.0f, 100.0f);
        defineContinuous(4, "PRE-DLY",  "ms", 0.10f, 0.0f, 60.0f);
        defineContinuous(5, "TUBE DRV", "%",  0.30f, 0.0f, 100.0f);
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        springL_.init(pool.allocWorkspaceFloats(DispersiveSpring::kRequiredFloats));
        springR_.init(pool.allocWorkspaceFloats(DispersiveSpring::kRequiredFloats));
        preL_.init(pool.allocWorkspaceFloats(4096), 4096);
        preR_.init(pool.allocWorkspaceFloats(4096), 4096);
        dripPeakL_.reset(); dripPeakR_.reset();
        driverTube_.reset();
        dcL_.reset(); dcR_.reset();
        lastDrip_ = -1.0f;
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float dwell   = smoothParam(0, 0.08f);
        float mix     = smoothParam(1, 0.08f);
        float tone    = smoothParam(2, 0.08f);
        float drip    = smoothParam(3, 0.08f);
        float preN    = smoothParam(4, 0.08f);
        float tubeDrv = smoothParam(5, 0.08f);

        if (fabsf(drip - lastDrip_) > 1e-3f) {
            // 6G15 spring mechanical chirp resonance around 2.6 kHz
            dripPeakL_.setPeak(2550.0f, 2.2f, drip * 6.5f);
            dripPeakR_.setPeak(2720.0f, 2.2f, drip * 6.5f);
            lastDrip_ = drip;
        }

        const float preSmp = saClampf(preN * 0.060f * kFs, 1.0f, 3500.0f);
        const float drv    = 1.0f + tubeDrv * 3.8f;

        for (int i = 0; i < n; ++i) {
            float xL = inL[i];
            float xR = inR[i];

            // 6K6 tube driver feeds the spring transducer coil
            float mono   = 0.5f * (xL + xR);
            float driven = driverTube_.process(ClipTopology::TubeTriode, mono * drv) / (0.65f + 0.35f * drv);

            preL_.write(driven);
            preR_.write(driven * 0.96f + (xR - xL) * 0.15f);
            float pL = preL_.readLinear(preSmp);
            float pR = preR_.readLinear(preSmp + 47.0f); // slight stereo spring offset

            float wL = springL_.process(dripPeakL_.process(pL), dwell, tone);
            float wR = springR_.process(dripPeakR_.process(pR), dwell * 0.98f, tone);

            outL[i] = saSanitizeSample(dcL_.process(xL * (1.0f - 0.45f * mix) + wL * mix * 1.15f));
            outR[i] = saSanitizeSample(dcR_.process(xR * (1.0f - 0.45f * mix) + wR * mix * 1.15f));
        }
    }

private:
    DispersiveSpring springL_, springR_;
    DelayLine        preL_, preR_;
    Biquad           dripPeakL_, dripPeakR_;
    AdaaClipper      driverTube_;
    DcBlocker        dcL_, dcR_;
    float            lastDrip_ = -1.0f;
};

// ============================================================================
// 49. PLATE REVERB (EMT 140 Steel Plate — Diffused HadamardFdn8 + Damper Pad)
// ============================================================================
class PlateReverbEngine : public PedalModel {
public:
    PlateReverbEngine()
        : PedalModel(EngineId::PlateReverb, "plate_reverb", "EMT 140 Plate Reverb",
                     CategoryId::Reverb, true) {
        defineContinuous(0, "DECAY",   "%",  0.55f, 0.0f, 100.0f);
        defineContinuous(1, "MIX",     "%",  0.38f, 0.0f, 100.0f);
        defineContinuous(2, "DAMP",    "%",  0.35f, 0.0f, 100.0f);
        defineContinuous(3, "PRE-DLY", "ms", 0.12f, 0.0f, 120.0f);
        defineContinuous(4, "LO CUT",  "Hz", 0.25f, 20.0f, 500.0f);
        defineContinuous(5, "MOD",     "%",  0.22f, 0.0f, 100.0f);
        defineContinuous(6, "WIDTH",   "%",  0.85f, 0.0f, 100.0f);
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        fdn_.init(pool.allocWorkspaceFloats(HadamardFdn8::kRequiredFloats));
        preL_.init(pool.allocWorkspaceFloats(8192), 8192);
        preR_.init(pool.allocWorkspaceFloats(8192), 8192);
        for (int s = 0; s < 4; ++s) { diffL_[s].reset(); diffR_[s].reset(); }
        loCutL_.reset(); loCutR_.reset();
        plateAirL_.reset(); plateAirR_.reset();
        plateAirL_.setHighShelf(3800.0f, 0.707f, 2.5f);
        plateAirR_.setHighShelf(3800.0f, 0.707f, 2.5f);
        dcL_.reset(); dcR_.reset();
        lastLoCut_ = -1.0f;
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float decay = smoothParam(0, 0.08f);
        float mix   = smoothParam(1, 0.08f);
        float damp  = smoothParam(2, 0.08f);
        float preN  = smoothParam(3, 0.08f);
        float loN   = smoothParam(4, 0.08f);
        float mod   = smoothParam(5, 0.08f);
        float width = smoothParam(6, 0.08f);

        if (fabsf(loN - lastLoCut_) > 1e-3f) {
            float hz = 20.0f * powf(25.0f, loN);
            loCutL_.setHighPass(hz, 0.707f);
            loCutR_.setHighPass(hz, 0.707f);
            lastLoCut_ = loN;
        }

        const float preSmp = saClampf(preN * 0.120f * kFs, 1.0f, 7500.0f);
        static constexpr float kDiffA[4] = { 0.62f, -0.58f, 0.54f, -0.50f };

        for (int i = 0; i < n; ++i) {
            float xL = inL[i];
            float xR = inR[i];

            preL_.write(loCutL_.process(xL));
            preR_.write(loCutR_.process(xR));
            float dL = preL_.readLinear(preSmp);
            float dR = preR_.readLinear(preSmp);

            // Instant dense steel-plate diffusion cascade
            for (int s = 0; s < 4; ++s) {
                dL = diffL_[s].process(dL, kDiffA[s]);
                dR = diffR_[s].process(dR, kDiffA[s]);
            }

            float rL = 0.0f, rR = 0.0f;
            // Plate uses tighter size (0.42) for fast bright mechanical build-up!
            fdn_.processStereo(dL, dR, 0.25f + decay * 0.72f, damp, 0.42f, mod * 0.65f, rL, rR);

            rL = plateAirL_.process(rL);
            rR = plateAirR_.process(rR);

            // Stereo width M/S adjustment
            float mid  = 0.5f * (rL + rR);
            float side = 0.5f * (rL - rR) * (0.2f + width * 1.1f);
            float wL   = mid + side;
            float wR   = mid - side;

            outL[i] = saSanitizeSample(dcL_.process(xL * (1.0f - 0.5f * mix) + wL * mix * 1.1f));
            outR[i] = saSanitizeSample(dcR_.process(xR * (1.0f - 0.5f * mix) + wR * mix * 1.1f));
        }
    }

private:
    HadamardFdn8 fdn_;
    DelayLine    preL_, preR_;
    AllPass1     diffL_[4], diffR_[4];
    Biquad       loCutL_, loCutR_, plateAirL_, plateAirR_;
    DcBlocker    dcL_, dcR_;
    float        lastLoCut_ = -1.0f;
};

// ============================================================================
// 50. HALL REVERB (Lexicon 224 / BigSky Hall & Room — Modulated HadamardFdn8)
// ============================================================================
class HallReverbEngine : public PedalModel {
public:
    HallReverbEngine()
        : PedalModel(EngineId::HallReverb, "hall_reverb", "Lexicon 224 Hall Reverb",
                     CategoryId::Reverb, true) {
        defineContinuous(0, "DECAY",   "%",  0.65f, 0.0f, 100.0f);
        defineContinuous(1, "MIX",     "%",  0.40f, 0.0f, 100.0f);
        defineContinuous(2, "SIZE",    "%",  0.70f, 0.0f, 100.0f);
        defineContinuous(3, "DAMP",    "%",  0.42f, 0.0f, 100.0f);
        defineContinuous(4, "PRE-DLY", "ms", 0.18f, 0.0f, 150.0f);
        defineContinuous(5, "MOD",     "%",  0.45f, 0.0f, 100.0f);
        defineContinuous(6, "BASS",    "%",  0.55f, 0.0f, 100.0f);
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        fdn_.init(pool.allocWorkspaceFloats(HadamardFdn8::kRequiredFloats));
        preL_.init(pool.allocWorkspaceFloats(8192), 8192);
        preR_.init(pool.allocWorkspaceFloats(8192), 8192);
        bassL_.reset(); bassR_.reset();
        dcL_.reset(); dcR_.reset();
        lastBass_ = -1.0f;
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float decay = smoothParam(0, 0.08f);
        float mix   = smoothParam(1, 0.08f);
        float size  = smoothParam(2, 0.08f);
        float damp  = smoothParam(3, 0.08f);
        float preN  = smoothParam(4, 0.08f);
        float mod   = smoothParam(5, 0.08f);
        float bass  = smoothParam(6, 0.08f);

        if (fabsf(bass - lastBass_) > 1e-3f) {
            float db = (bass - 0.5f) * 10.0f;
            bassL_.setLowShelf(220.0f, 0.707f, db);
            bassR_.setLowShelf(220.0f, 0.707f, db);
            lastBass_ = bass;
        }

        const float preSmp = saClampf(preN * 0.150f * kFs, 1.0f, 7500.0f);

        for (int i = 0; i < n; ++i) {
            float xL = inL[i];
            float xR = inR[i];

            preL_.write(xL);
            preR_.write(xR);
            float pL = preL_.readLinear(preSmp);
            float pR = preR_.readLinear(preSmp);

            float rL = 0.0f, rR = 0.0f;
            fdn_.processStereo(pL, pR, 0.25f + decay * 0.73f, damp, 0.25f + size * 0.75f, mod, rL, rR);

            rL = bassL_.process(rL);
            rR = bassR_.process(rR);

            outL[i] = saSanitizeSample(dcL_.process(xL * (1.0f - 0.5f * mix) + rL * mix * 1.15f));
            outR[i] = saSanitizeSample(dcR_.process(xR * (1.0f - 0.5f * mix) + rR * mix * 1.15f));
        }
    }

private:
    HadamardFdn8 fdn_;
    DelayLine    preL_, preR_;
    Biquad       bassL_, bassR_;
    DcBlocker    dcL_, dcR_;
    float        lastBass_ = -1.0f;
};

// ============================================================================
// 51. SHIMMER REVERB (BigSky Cloud / Blackhole — HadamardFdn8 + Pitch Shimmer!)
// ============================================================================
class ShimmerReverbEngine : public PedalModel {
public:
    ShimmerReverbEngine()
        : PedalModel(EngineId::ShimmerReverb, "shimmer_reverb", "Cloud Shimmer Reverb",
                     CategoryId::Reverb, true) {
        defineContinuous(0, "DECAY",    "%",  0.75f, 0.0f, 100.0f);
        defineContinuous(1, "MIX",      "%",  0.48f, 0.0f, 100.0f);
        defineContinuous(2, "SHIMMER",  "%",  0.55f, 0.0f, 100.0f);
        defineEnum3     (3, "INTERVAL", 0,    "+1OCT", "+5TH", "OCT+5");
        defineContinuous(4, "DAMP",     "%",  0.40f, 0.0f, 100.0f);
        defineContinuous(5, "SIZE",     "%",  0.80f, 0.0f, 100.0f);
        defineContinuous(6, "MOD",      "%",  0.55f, 0.0f, 100.0f);
        defineContinuous(7, "PRE-DLY",  "ms", 0.20f, 0.0f, 150.0f);
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        fdn_.init(pool.allocWorkspaceFloats(HadamardFdn8::kRequiredFloats));
        preL_.init(pool.allocWorkspaceFloats(8192), 8192);
        preR_.init(pool.allocWorkspaceFloats(8192), 8192);
        shimBufL_.init(pool.allocWorkspaceFloats(4096), 4096);
        shimBufR_.init(pool.allocWorkspaceFloats(4096), 4096);
        octVoiceL_.reset(); octVoiceR_.reset();
        fifthVoiceL_.reset(); fifthVoiceR_.reset();
        shimLpfL_.reset(); shimLpfR_.reset();
        shimLpfL_.setLowPass(5500.0f, 0.707f);
        shimLpfR_.setLowPass(5500.0f, 0.707f);
        dcL_.reset(); dcR_.reset();
        shimFbL_ = shimFbR_ = 0.0f;
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float decay   = smoothParam(0, 0.08f);
        float mix     = smoothParam(1, 0.08f);
        float shimmer = smoothParam(2, 0.08f);
        float damp    = smoothParam(4, 0.08f);
        float size    = smoothParam(5, 0.08f);
        float mod     = smoothParam(6, 0.08f);
        float preN    = smoothParam(7, 0.08f);
        const int interval = getDiscreteParam(3); // 0=+1OCT, 1=+5TH, 2=OCT+5

        const float preSmp  = saClampf(preN * 0.150f * kFs, 1.0f, 7500.0f);
        const float shimAmt = shimmer * 0.55f;

        for (int i = 0; i < n; ++i) {
            float xL = inL[i];
            float xR = inR[i];

            preL_.write(xL);
            preR_.write(xR);
            float pL = preL_.readLinear(preSmp);
            float pR = preR_.readLinear(preSmp);

            // Inject pitch-shifted harmonic shimmer back into the FDN cloud!
            float fdnInL = pL + shimFbL_ * shimAmt;
            float fdnInR = pR + shimFbR_ * shimAmt;

            float rL = 0.0f, rR = 0.0f;
            fdn_.processStereo(fdnInL, fdnInR, 0.35f + decay * 0.63f, damp, 0.40f + size * 0.60f, mod, rL, rR);

            // Feed reverb tail into granular pitch-shifter
            shimBufL_.write(rL);
            shimBufR_.write(rR);

            float shL = 0.0f, shR = 0.0f;
            if (interval == 0) { // +1 Octave up (2.0x)
                shL = octVoiceL_.read(shimBufL_, 2.0f, 2200.0f);
                shR = octVoiceR_.read(shimBufR_, 2.0f, 2200.0f);
            } else if (interval == 1) { // +5th up (1.4983x)
                shL = fifthVoiceL_.read(shimBufL_, 1.498307f, 2200.0f);
                shR = fifthVoiceR_.read(shimBufR_, 1.498307f, 2200.0f);
            } else { // Dual angel choir (+1 Oct + +5th)
                shL = 0.55f * octVoiceL_.read(shimBufL_, 2.0f, 2200.0f) +
                      0.45f * fifthVoiceL_.read(shimBufL_, 1.498307f, 2000.0f);
                shR = 0.55f * octVoiceR_.read(shimBufR_, 2.0f, 2200.0f) +
                      0.45f * fifthVoiceR_.read(shimBufR_, 1.498307f, 2000.0f);
            }

            // Soft-limit & damp shimmer feedback so harmonics bloom cleanly forever
            shimFbL_ = saFlushDenormal(tanhf(shimLpfL_.process(shL)));
            shimFbR_ = saFlushDenormal(tanhf(shimLpfR_.process(shR)));

            float wL = rL + shimFbL_ * shimmer * 0.35f;
            float wR = rR + shimFbR_ * shimmer * 0.35f;

            outL[i] = saSanitizeSample(dcL_.process(xL * (1.0f - 0.55f * mix) + wL * mix * 1.1f));
            outR[i] = saSanitizeSample(dcR_.process(xR * (1.0f - 0.55f * mix) + wR * mix * 1.1f));
        }
    }

private:
    HadamardFdn8       fdn_;
    DelayLine          preL_, preR_, shimBufL_, shimBufR_;
    GranularPitchVoice octVoiceL_, octVoiceR_, fifthVoiceL_, fifthVoiceR_;
    Biquad             shimLpfL_, shimLpfR_;
    DcBlocker          dcL_, dcR_;
    float              shimFbL_ = 0.0f, shimFbR_ = 0.0f;
};

// ============================================================================
// 52. OCTAVE & PITCH SHIFTER (EHX POG2 / Boss OC-2 / Whammy / MicroPitch Detune)
// ============================================================================
class OctavePitchEngine : public PedalModel {
public:
    OctavePitchEngine()
        : PedalModel(EngineId::OctavePitch, "octave_pitch", "Poly Octave & Pitch",
                     CategoryId::PitchSynth, false) {
        defineContinuous(0, "DRY",    "%",  0.75f,  0.0f, 100.0f);
        defineContinuous(1, "SUB -1", "%",  0.55f,  0.0f, 100.0f);
        defineContinuous(2, "OCT +1", "%",  0.55f,  0.0f, 100.0f);
        defineEnum3     (3, "MODE",   0,    "POG", "WHAMMY", "DETUNE");
        defineContinuous(4, "SUB -2", "%",  0.00f,  0.0f, 100.0f);
        defineContinuous(5, "OCT +2", "%",  0.00f,  0.0f, 100.0f);
        defineContinuous(6, "SHIFT",  "st", 1.00f, -12.0f, 12.0f);
        defineContinuous(7, "LPF",    "%",  0.75f,  0.0f, 100.0f);
    }

    void init() override {
        auto& pool = getScratchPool();
        pool.resetWorkspace();
        constexpr int kCap = 4096;
        bufL_.init(pool.allocWorkspaceFloats(kCap), kCap);
        bufR_.init(pool.allocWorkspaceFloats(kCap), kCap);
        sub1_.reset(); sub2_.reset(); oct1_.reset(); oct2_.reset();
        whamL_.reset(); whamR_.reset();
        lpfL_.reset(); lpfR_.reset();
        dcL_.reset(); dcR_.reset();
        lastLpf_ = -1.0f;
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float dry   = smoothParam(0, 0.08f);
        float sub1  = smoothParam(1, 0.08f);
        float oct1  = smoothParam(2, 0.08f);
        float sub2  = smoothParam(4, 0.08f);
        float oct2  = smoothParam(5, 0.08f);
        float shift = smoothParam(6, 0.05f);
        float lpfN  = smoothParam(7, 0.08f);
        const int mode = getDiscreteParam(3); // 0=POG, 1=WHAMMY, 2=DETUNE

        if (fabsf(lpfN - lastLpf_) > 1e-3f) {
            float fc = 500.0f * powf(24.0f, lpfN);
            lpfL_.setLowPass(fc, 0.85f);
            lpfR_.setLowPass(fc, 0.85f);
            lastLpf_ = lpfN;
        }

        const float semitones = -12.0f + shift * 24.0f;
        const float whamRatio = powf(2.0f, semitones / 12.0f);
        // MicroPitch Detune: ±4 to ±30 cents stereo spread
        const float detCents  = 4.0f + fabsf(shift - 0.5f) * 52.0f;
        const float detUp     = powf(2.0f,  detCents / 1200.0f);
        const float detDn     = powf(2.0f, -detCents / 1200.0f);

        for (int i = 0; i < n; ++i) {
            float xL = inL[i];
            float xR = inR[i];
            float mono = 0.5f * (xL + xR);

            bufL_.write((mode == 0) ? mono : xL);
            bufR_.write((mode == 0) ? mono : xR);

            float wL = 0.0f, wR = 0.0f;
            if (mode == 0) { // EHX POG2 / OC-2 Polyphonic 4-Voice Organ Generator
                float sum = 0.0f;
                if (sub1 > 0.005f) sum += sub1_.read(bufL_, 0.50f, 2000.0f) * sub1;
                if (sub2 > 0.005f) sum += sub2_.read(bufL_, 0.25f, 2400.0f) * sub2;
                if (oct1 > 0.005f) sum += oct1_.read(bufL_, 2.00f, 1500.0f) * oct1;
                if (oct2 > 0.005f) sum += oct2_.read(bufL_, 4.00f, 1300.0f) * oct2;
                sum *= 0.85f;
                wL = lpfL_.process(sum);
                wR = lpfR_.process(sum);
            } else if (mode == 1) { // DigiTech Whammy Continuous Semitone Pitch Shifter
                float pL = whamL_.read(bufL_, whamRatio, 1700.0f);
                float pR = whamR_.read(bufR_, whamRatio, 1700.0f);
                wL = lpfL_.process(pL);
                wR = lpfR_.process(pR);
            } else { // Eventide MicroPitch Stereo Detune
                float pL = whamL_.read(bufL_, detUp, 1900.0f);
                float pR = whamR_.read(bufR_, detDn, 1900.0f);
                float wetLvl = 0.35f + 0.65f * fmaxf(oct1, sub1);
                wL = lpfL_.process(pL) * wetLvl;
                wR = lpfR_.process(pR) * wetLvl;
            }

            float yL = xL * dry + wL;
            float yR = xR * dry + wR;
            outL[i] = saSanitizeSample(dcL_.process(yL * 0.82f));
            outR[i] = saSanitizeSample(dcR_.process(yR * 0.82f));
        }
    }

private:
    DelayLine          bufL_, bufR_;
    GranularPitchVoice sub1_, sub2_, oct1_, oct2_, whamL_, whamR_;
    Biquad             lpfL_, lpfR_;
    DcBlocker          dcL_, dcR_;
    float              lastLpf_ = -1.0f;
};

// ============================================================================
// 53. RING MOD & BIT CRUSHER (Moogerfooger MF-102 + Meris Ottobit Jr + ZDF LPF)
// ============================================================================
class RingModCrushEngine : public PedalModel {
public:
    RingModCrushEngine()
        : PedalModel(EngineId::RingModCrush, "ring_mod_crush", "Ring Mod & Bit Crusher",
                     CategoryId::PitchSynth, false) {
        defineContinuous(0, "FREQ",     "Hz",  0.35f, 20.0f,  2500.0f);
        defineContinuous(1, "MIX",      "%",   0.65f, 0.0f,   100.0f);
        defineContinuous(2, "BITS",     "bit", 1.00f, 2.0f,   16.0f);
        defineContinuous(3, "SRATE",    "kHz", 1.00f, 1.0f,   44.1f);
        defineContinuous(4, "FILTER",   "Hz",  0.85f, 200.0f, 16000.0f);
        defineContinuous(5, "RESO",     "%",   0.25f, 0.0f,   100.0f);
        defineContinuous(6, "LFO RATE", "Hz",  0.15f, 0.1f,   12.0f);
        defineContinuous(7, "LFO AMT",  "%",   0.00f, 0.0f,   100.0f);
    }

    void init() override {
        svfL_.reset(); svfR_.reset();
        dcL_.reset(); dcR_.reset();
        carPhase_ = 0.0f;
        lfoPhase_ = 0.0f;
        srrAcc_   = 0.0f;
        holdL_ = holdR_ = 0.0f;
    }

    void onTapTempo(float intervalMs) override {
        if (intervalMs < 83.0f || intervalMs > 10000.0f) return;
        float hz = 1000.0f / intervalMs;
        setParam(6, saClampf((hz - 0.1f) / (12.0f - 0.1f), 0.0f, 1.0f));
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float freqN   = smoothParam(0, 0.06f);
        float mix     = smoothParam(1, 0.08f);
        float bitsN   = smoothParam(2, 0.08f);
        float srateN  = smoothParam(3, 0.08f);
        float filtN   = smoothParam(4, 0.08f);
        float reso    = smoothParam(5, 0.08f);
        float lfoRN   = smoothParam(6, 0.08f);
        float lfoAmt  = smoothParam(7, 0.08f);

        const float baseFreq = 20.0f * powf(2500.0f / 20.0f, freqN);
        const float lfoHz    = 0.1f + lfoRN * 11.9f;
        const float lfoInc   = lfoHz / kFs;
        const float bits     = 2.0f + bitsN * 14.0f;
        const float qSteps   = powf(2.0f, bits - 1.0f);
        const bool  doBitCr  = (bitsN < 0.98f);

        const float targetSr = 1000.0f * powf(44.1f, srateN);
        const float srrStep  = saClampf(targetSr / kFs, 0.02f, 1.0f);
        const bool  doSrr    = (srateN < 0.98f);

        const float fc = 200.0f * powf(16000.0f / 200.0f, filtN);
        const float q  = 0.707f + reso * reso * 9.5f;
        svfL_.setParams(fc, q);
        svfR_.setParams(fc, q);

        for (int i = 0; i < n; ++i) {
            lfoPhase_ += lfoInc;
            if (lfoPhase_ >= 1.0f) lfoPhase_ -= 1.0f;
            float fm = powf(2.0f, sinf(kTwoPi * lfoPhase_) * lfoAmt * 1.5f);

            carPhase_ += (baseFreq * fm) / kFs;
            if (carPhase_ >= 1.0f) carPhase_ -= 1.0f;
            float carrier = sinf(kTwoPi * carPhase_);

            float xL = inL[i];
            float xR = inR[i];

            // Ring modulation (MF-102 carrier multiplication)
            float wL = xL * carrier * 1.35f;
            float wR = xR * carrier * 1.35f;

            // Sample-rate decimator (zero-order hold)
            if (doSrr) {
                srrAcc_ += srrStep;
                if (srrAcc_ >= 1.0f) {
                    srrAcc_ -= 1.0f;
                    holdL_ = wL;
                    holdR_ = wR;
                }
                wL = holdL_;
                wR = holdR_;
            }

            // Bit-depth quantizer
            if (doBitCr) {
                wL = roundf(wL * qSteps) / qSteps;
                wR = roundf(wR * qSteps) / qSteps;
            }

            // Resonant Moog/Ottobit ZDF Low-Pass Filter
            wL = svfL_.processLP(wL);
            wR = svfR_.processLP(wR);

            outL[i] = saSanitizeSample(dcL_.process(xL * (1.0f - mix) + wL * mix));
            outR[i] = saSanitizeSample(dcR_.process(xR * (1.0f - mix) + wR * mix));
        }
    }

private:
    ZdfSvf    svfL_, svfR_;
    DcBlocker dcL_, dcR_;
    float     carPhase_ = 0.0f;
    float     lfoPhase_ = 0.0f;
    float     srrAcc_   = 0.0f;
    float     holdL_ = 0.0f, holdR_ = 0.0f;
};

// ============================================================================
// 54. CHROMATIC TUNER (YIN Sub-Cent Pitch Tracker + Silent Mute / Clean Buffer)
// ============================================================================
class ChromaticTunerEngine : public PedalModel {
public:
    ChromaticTunerEngine()
        : PedalModel(EngineId::ChromaticTuner, "chromatic_tuner", "Chromatic Strobe Tuner",
                     CategoryId::Utility, false) {
        defineToggle    (0, "MUTE",   true, "THRU", "MUTE");
        defineContinuous(1, "A4 REF", "Hz", 0.50f, 432.0f, 448.0f);
        defineContinuous(2, "BUFFER", "%",  0.50f, 0.0f,   100.0f);
        defineContinuous(3, "DIM",    "%",  0.00f, 0.0f,   100.0f);
    }

    void init() override {
        yin_.reset();
        dcL_.reset(); dcR_.reset();
        freqHz_.store(0.0f, std::memory_order_relaxed);
        cents_.store(0.0f, std::memory_order_relaxed);
        valid_.store(false, std::memory_order_relaxed);
        muted_.store(getDiscreteParam(0) == 1, std::memory_order_relaxed);
        packNote("---");
    }

    bool getTunerData(TunerData& out) const override {
        out.freqHz = freqHz_.load(std::memory_order_relaxed);
        out.cents  = cents_.load(std::memory_order_relaxed);
        out.valid  = valid_.load(std::memory_order_relaxed);
        out.muted  = muted_.load(std::memory_order_relaxed);
        uint32_t packed = packedNote_.load(std::memory_order_relaxed);
        out.noteName[0] = static_cast<char>((packed >>  0) & 0xFF);
        out.noteName[1] = static_cast<char>((packed >>  8) & 0xFF);
        out.noteName[2] = static_cast<char>((packed >> 16) & 0xFF);
        out.noteName[3] = '\0';
        return true;
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        const bool isMute = (getDiscreteParam(0) == 1);
        float refNorm = smoothParam(1, 0.10f);
        float bufNorm = smoothParam(2, 0.08f);
        float dimNorm = smoothParam(3, 0.08f);

        const float a4Hz = 432.0f + refNorm * 16.0f;
        // Clean studio buffer gain (~0.5..1.5x when THRU; dead silent or subtle dim when MUTE)
        const float outGain = isMute ? (dimNorm * 0.20f) : (0.50f + bufNorm * 1.0f);

        muted_.store(isMute, std::memory_order_relaxed);

        for (int i = 0; i < n; ++i) {
            float xL = inL[i];
            float xR = inR[i];
            float mono = 0.5f * (xL + xR);

            yin_.pushSample(mono, a4Hz);

            outL[i] = saSanitizeSample(dcL_.process(xL * outGain));
            outR[i] = saSanitizeSample(dcR_.process(xR * outGain));
        }

        // Publish thread-safe snapshot once per 32-sample block
        freqHz_.store(yin_.lastFreqHz, std::memory_order_relaxed);
        cents_.store(yin_.lastCents, std::memory_order_relaxed);
        valid_.store(yin_.lastValid, std::memory_order_relaxed);
        packNote(yin_.lastNote);
    }

private:
    void packNote(const char s[4]) {
        uint32_t p = (static_cast<uint32_t>(static_cast<uint8_t>(s[0])) << 0) |
                     (static_cast<uint32_t>(static_cast<uint8_t>(s[1])) << 8) |
                     (static_cast<uint32_t>(static_cast<uint8_t>(s[2])) << 16);
        packedNote_.store(p, std::memory_order_relaxed);
    }

    YinPitchTracker       yin_;
    DcBlocker             dcL_, dcR_;
    std::atomic<float>    freqHz_{0.0f};
    std::atomic<float>    cents_{0.0f};
    std::atomic<bool>     valid_{false};
    std::atomic<bool>     muted_{true};
    std::atomic<uint32_t> packedNote_{0x002D2D2Du}; // "---"
};

// ============================================================================
// 55. STEREO LOOPER (10s Persistent PSRAM Stereo Looper + Reverse + Half-Speed + Undo)
// ============================================================================
class StereoLooperEngine : public PedalModel {
public:
    StereoLooperEngine()
        : PedalModel(EngineId::StereoLooper, "stereo_looper", "10s Stereo Looper",
                     CategoryId::Utility, false) {
        defineContinuous(0, "LOOP LVL", "%", 0.80f, 0.0f, 100.0f);
        defineContinuous(1, "DRY LVL",  "%", 1.00f, 0.0f, 100.0f);
        defineToggle    (2, "REVERSE",  false, "FWD",  "REV");
        defineToggle    (3, "SPEED",    false, "FULL", "HALF");
        defineContinuous(4, "OVERDUB",  "%", 1.00f, 0.0f, 100.0f);
        defineContinuous(5, "TONE",     "%", 0.90f, 0.0f, 100.0f);
    }

    void init() override {
        // CRITICAL: NEVER wipe looperL_/looperR_ on init()!
        // The dedicated 3.5 MB PSRAM looper buffer persists across pedal swaps!
        auto& pool = getScratchPool();
        bufL_      = pool.looperBufferL();
        bufR_      = pool.looperBufferR();
        maxFrames_ = pool.looperMaxFrames();

        // Use shared 2 MB workspace strictly for Undo backup layer (up to ~5.9 s stereo!)
        pool.resetWorkspace();
        size_t wantUndo = (maxFrames_ > 66150u) ? 66150u : maxFrames_; // 1.5s stereo undo (~529 KB < 700 KB workspace)
        undoL_ = pool.allocWorkspaceFloats(wantUndo);
        undoR_ = pool.allocWorkspaceFloats(wantUndo);
        undoCapFrames_ = (undoL_ && undoR_) ? wantUndo : 0u;
        // Workspace was reset on swap, so prior undo backup is invalidated while main loop survives!
        canUndo_       = false;
        undoValidLen_  = 0u;

        toneLpfL_.reset(); toneLpfR_.reset();
        dcL_.reset(); dcR_.reset();
        lastTone_ = -1.0f;
    }

    bool getLooperData(LooperData& out) const override {
        lock();
        out.state       = state_;
        out.maxSeconds  = static_cast<float>(maxFrames_) / kFs;
        out.loopSeconds = static_cast<float>(loopLen_) / kFs;
        out.progress01  = (loopLen_ > 0u) ? saClampf(static_cast<float>(playPosHalf_) / static_cast<float>(loopLen_ * 2u), 0.0f, 1.0f)
                                          : ((state_ == LooperState::Recording && maxFrames_ > 0u)
                                                ? saClampf(static_cast<float>(recPos_) / static_cast<float>(maxFrames_), 0.0f, 1.0f)
                                                : 0.0f);
        out.canUndo     = canUndo_;
        out.reverse     = (getDiscreteParam(2) == 1);
        out.halfSpeed   = (getDiscreteParam(3) == 1);
        unlock();
        return true;
    }

    bool onLooperFootswitch(int gesture) override {
        lock();
        if (!bufL_ || !bufR_ || maxFrames_ == 0u) {
            unlock();
            return false;
        }

        if (gesture == 0) {
            // Short tap: Empty -> Rec -> Play -> Overdub -> Play; Stopped -> Play
            switch (state_) {
                case LooperState::Empty:
                    recPos_        = 0u;
                    loopLen_       = 0u;
                    playPosHalf_   = 0u;
                    canUndo_       = false;
                    undoValidLen_  = 0u;
                    state_         = LooperState::Recording;
                    break;
                case LooperState::Recording:
                    finishRecordingLocked();
                    state_ = (loopLen_ > 0u) ? LooperState::Playing : LooperState::Empty;
                    break;
                case LooperState::Playing:
                    beginOverdubLocked();
                    state_ = LooperState::Overdub;
                    break;
                case LooperState::Overdub:
                    if (undoValidLen_ > 0u) {
                        canUndo_ = true;
                    }
                    state_ = LooperState::Playing;
                    break;
                case LooperState::Stopped:
                    if (loopLen_ > 0u) {
                        playPosHalf_ = 0u;
                        state_       = LooperState::Playing;
                    } else {
                        recPos_  = 0u;
                        state_   = LooperState::Recording;
                    }
                    break;
            }
        } else if (gesture == 1) {
            // Double tap: Stop playback / overdub / recording
            if (state_ == LooperState::Recording) {
                finishRecordingLocked();
            } else if (state_ == LooperState::Overdub && undoValidLen_ > 0u) {
                canUndo_ = true;
            }
            playPosHalf_ = 0u;
            state_       = (loopLen_ > 0u) ? LooperState::Stopped : LooperState::Empty;
        } else if (gesture == 2) {
            // Long hold: Undo last overdub (if Playing/Overdub & canUndo), else Clear loop!
            if ((state_ == LooperState::Playing || state_ == LooperState::Overdub) &&
                canUndo_ && undoL_ && undoR_ && undoValidLen_ == loopLen_ && loopLen_ > 0u) {
                memcpy(bufL_, undoL_, loopLen_ * sizeof(float));
                memcpy(bufR_, undoR_, loopLen_ * sizeof(float));
                canUndo_      = false;
                undoValidLen_ = 0u;
                state_        = LooperState::Playing;
            } else {
                // Full Clear
                state_        = LooperState::Empty;
                loopLen_      = 0u;
                recPos_       = 0u;
                playPosHalf_  = 0u;
                canUndo_      = false;
                undoValidLen_ = 0u;
            }
        }

        unlock();
        return true;
    }

    void process(float* inL, float* inR, float* outL, float* outR, int n) override {
        float loopLvl  = smoothParam(0, 0.08f);
        float dryLvl   = smoothParam(1, 0.08f);
        float overdubF = smoothParam(4, 0.08f);
        float tone     = smoothParam(5, 0.08f);
        const bool rev  = (getDiscreteParam(2) == 1);
        const bool half = (getDiscreteParam(3) == 1);

        if (fabsf(tone - lastTone_) > 1e-3f) {
            float fc = 1200.0f * exp2f(3.90689f * tone); // 1.2 kHz .. 18 kHz
            toneLpfL_.setLowPass(fc, 0.707f);
            toneLpfR_.setLowPass(fc, 0.707f);
            lastTone_ = tone;
        }

        const int32_t stepHalf = (half ? 1 : 2) * (rev ? -1 : 1);
        const float fbKeep = 0.55f + overdubF * 0.45f;

        lock();
        if (!bufL_ || !bufR_ || maxFrames_ == 0u) {
            unlock();
            for (int i = 0; i < n; ++i) {
                outL[i] = saSanitizeSample(inL[i] * dryLvl);
                outR[i] = saSanitizeSample(inR[i] * dryLvl);
            }
            return;
        }

        const uint32_t maxHalf = static_cast<uint32_t>(loopLen_ * 2u);

        for (int i = 0; i < n; ++i) {
            float xL = inL[i];
            float xR = inR[i];
            float lpL = 0.0f, lpR = 0.0f;

            if (state_ == LooperState::Recording) {
                if (recPos_ < maxFrames_) {
                    bufL_[recPos_] = xL;
                    bufR_[recPos_] = xR;
                    ++recPos_;
                }
                if (recPos_ >= maxFrames_) {
                    finishRecordingLocked();
                    state_ = LooperState::Playing;
                }
            } else if ((state_ == LooperState::Playing || state_ == LooperState::Overdub) && maxHalf > 0u) {
                // Zero-double integer half-sample index (exact Full-Speed & Half-Speed, Forward & Reverse!)
                uint32_t ph = playPosHalf_;
                if (ph >= maxHalf) ph %= maxHalf;
                size_t idx0 = static_cast<size_t>(ph >> 1);
                if (ph & 1u) {
                    size_t idx1 = (idx0 + 1u < loopLen_) ? (idx0 + 1u) : 0u;
                    lpL = 0.5f * (bufL_[idx0] + bufL_[idx1]);
                    lpR = 0.5f * (bufR_[idx0] + bufR_[idx1]);
                } else {
                    lpL = bufL_[idx0];
                    lpR = bufR_[idx0];
                }

                if (state_ == LooperState::Overdub && ((ph & 1u) == 0u || !half)) {
                    float mL = bufL_[idx0] * fbKeep + xL;
                    float mR = bufR_[idx0] * fbKeep + xR;
                    bufL_[idx0] = mL / sqrtf(1.0f + mL * mL);
                    bufR_[idx0] = mR / sqrtf(1.0f + mR * mR);
                }

                int32_t nextPh = static_cast<int32_t>(ph) + stepHalf;
                if (nextPh < 0) nextPh += static_cast<int32_t>(maxHalf);
                if (nextPh >= static_cast<int32_t>(maxHalf)) nextPh -= static_cast<int32_t>(maxHalf);
                playPosHalf_ = static_cast<uint32_t>(nextPh);
            }

            if (tone < 0.96f) {
                lpL = toneLpfL_.process(lpL);
                lpR = toneLpfR_.process(lpR);
            }

            outL[i] = saSanitizeSample(dcL_.process(xL * dryLvl + lpL * loopLvl));
            outR[i] = saSanitizeSample(dcR_.process(xR * dryLvl + lpR * loopLvl));
        }

        unlock();
    }

private:
    void lock() const {
        while (spin_.test_and_set(std::memory_order_acquire)) {}
    }
    void unlock() const {
        spin_.clear(std::memory_order_release);
    }

    void finishRecordingLocked() {
        if (recPos_ < 256u) {
            loopLen_     = 0u;
            recPos_      = 0u;
            playPosHalf_ = 0u;
            return;
        }
        loopLen_     = recPos_;
        playPosHalf_ = 0u;
        // Apply 64-sample cosine seam de-click at loop start/end
        size_t fade = (loopLen_ > 128u) ? 64u : (loopLen_ / 2u);
        for (size_t k = 0; k < fade; ++k) {
            float g = 0.5f - 0.5f * cosf(kPi * static_cast<float>(k) / static_cast<float>(fade));
            bufL_[k] *= g;
            bufR_[k] *= g;
            size_t tail = loopLen_ - 1u - k;
            bufL_[tail] *= g;
            bufR_[tail] *= g;
        }
    }

    void beginOverdubLocked() {
        if (undoL_ && undoR_ && loopLen_ > 0u && loopLen_ <= undoCapFrames_) {
            memcpy(undoL_, bufL_, loopLen_ * sizeof(float));
            memcpy(undoR_, bufR_, loopLen_ * sizeof(float));
            undoValidLen_ = loopLen_;
            canUndo_      = true;
        } else {
            undoValidLen_ = 0u;
            canUndo_      = false;
        }
    }

    float*      bufL_          = nullptr;
    float*      bufR_          = nullptr;
    size_t      maxFrames_     = 0u;
    float*      undoL_         = nullptr;
    float*      undoR_         = nullptr;
    size_t      undoCapFrames_ = 0u;
    size_t      undoValidLen_  = 0u;
    bool        canUndo_       = false;

    LooperState state_         = LooperState::Empty;
    size_t      recPos_        = 0u;
    size_t      loopLen_       = 0u;
    uint32_t    playPosHalf_   = 0u;

    Biquad      toneLpfL_, toneLpfR_;
    DcBlocker   dcL_, dcR_;
    float       lastTone_      = -1.0f;

    mutable std::atomic_flag spin_ = ATOMIC_FLAG_INIT;
};

} // anonymous namespace

// ============================================================================
// Factory Functions (EngineId 44..55)
// ============================================================================
PedalModel* createEngine_BbdDelay()       { static BbdDelayEngine       e; return &e; }
PedalModel* createEngine_TapeEcho()       { static TapeEchoEngine       e; return &e; }
PedalModel* createEngine_DigitalDelay()   { static DigitalDelayEngine   e; return &e; }
PedalModel* createEngine_ReverseDelay()   { static ReverseDelayEngine   e; return &e; }
PedalModel* createEngine_SpringReverb()   { static SpringReverbEngine   e; return &e; }
PedalModel* createEngine_PlateReverb()    { static PlateReverbEngine    e; return &e; }
PedalModel* createEngine_HallReverb()     { static HallReverbEngine     e; return &e; }
PedalModel* createEngine_ShimmerReverb()  { static ShimmerReverbEngine  e; return &e; }
PedalModel* createEngine_OctavePitch()    { static OctavePitchEngine    e; return &e; }
PedalModel* createEngine_RingModCrush()   { static RingModCrushEngine   e; return &e; }
PedalModel* createEngine_ChromaticTuner() { static ChromaticTunerEngine e; return &e; }
PedalModel* createEngine_StereoLooper()   { static StereoLooperEngine   e; return &e; }

} // namespace DspEffects
