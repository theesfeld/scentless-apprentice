#pragma once

// ============================================================================
// Scentless Apprentice V3 — Studio White-Box Analog & Physical DSP Primitives
// Single-precision FPU-optimized for 240 MHz ESP32 Xtensa LX6 & x86_64 host.
// Zero heap allocation in any process() path; denormal & NaN safe throughout.
// ============================================================================

#include <stdint.h>
#include <stddef.h>
#include <math.h>
#include "platform_compat.h"

namespace DspPrim {

constexpr float kPi    = 3.14159265358979323846f;
constexpr float kTwoPi = 6.28318530717958647692f;
constexpr float kFs    = 44100.0f;

// ----------------------------------------------------------------------------
// 1. DC Blocker (high-pass @ ~7 Hz, prevents asymmetric clipping DC drift)
// ----------------------------------------------------------------------------
struct DcBlocker {
    float x1 = 0.0f;
    float y1 = 0.0f;
    float r  = 0.9990f; // ~7 Hz @ 44.1 kHz

    void reset() { x1 = 0.0f; y1 = 0.0f; }
    void setCutoff(float fcHz, float fs = kFs) {
        r = 1.0f - (kTwoPi * fcHz / fs);
        if (r < 0.90f) r = 0.90f;
        if (r > 0.9998f) r = 0.9998f;
    }
    inline float process(float x) {
        float y = x - x1 + r * y1;
        x1 = x;
        y1 = saFlushDenormal(y);
        return y1;
    }
};

// ----------------------------------------------------------------------------
// 2. Transposed Direct Form II Biquad (double-precision design, float runtime)
// ----------------------------------------------------------------------------
struct Biquad {
    float b0 = 1.0f, b1 = 0.0f, b2 = 0.0f;
    float a1 = 0.0f, a2 = 0.0f;
    float z1 = 0.0f, z2 = 0.0f;

    void reset() { z1 = 0.0f; z2 = 0.0f; }
    void setLowPass(float fc, float q, float fs = kFs);
    void setHighPass(float fc, float q, float fs = kFs);
    void setBandPass(float fc, float q, float fs = kFs);
    void setNotch(float fc, float q, float fs = kFs);
    void setPeak(float fc, float q, float gainDb, float fs = kFs);
    void setLowShelf(float fc, float q, float gainDb, float fs = kFs);
    void setHighShelf(float fc, float q, float gainDb, float fs = kFs);
    void setAllPass(float fc, float q, float fs = kFs);

    inline float process(float x) {
        float y = b0 * x + z1;
        z1 = saFlushDenormal(b1 * x - a1 * y + z2);
        z2 = saFlushDenormal(b2 * x - a2 * y);
        return y;
    }
};

// ----------------------------------------------------------------------------
// 3. Cytomic Zero-Delay-Feedback Trapezoidal State-Variable Filter (ZDF SVF)
//    Unconditionally stable under fast Wah / Envelope / LFO modulation!
// ----------------------------------------------------------------------------
struct ZdfSvf {
    float ic1eq = 0.0f;
    float ic2eq = 0.0f;
    float g = 0.1f, k = 1.0f;
    float a1 = 0.0f, a2 = 0.0f, a3 = 0.0f;

    void reset() { ic1eq = 0.0f; ic2eq = 0.0f; }
    void setParams(float fcHz, float q, float fs = kFs);

    struct Out { float lp, bp, hp, notch; };
    inline Out processAll(float v0) {
        float v3 = v0 - ic2eq;
        float v1 = a1 * ic1eq + a2 * v3;
        float v2 = ic2eq + a2 * ic1eq + a3 * v3;
        ic1eq = saFlushDenormal(2.0f * v1 - ic1eq);
        ic2eq = saFlushDenormal(2.0f * v2 - ic2eq);
        float hp = v0 - k * v1 - v2;
        return { v2, v1, hp, v0 - k * v1 };
    }
    inline float processLP(float x) { return processAll(x).lp; }
    inline float processBP(float x) { return processAll(x).bp; }
    inline float processHP(float x) { return processAll(x).hp; }
};

// ----------------------------------------------------------------------------
// 4. Polyphase Half-Band 2x & 4x Oversampler (Zero-phase-ripple IIR all-pass
//    polyphase pair — ultra-fast on ESP32 FPU, >55 dB image rejection!)
// ----------------------------------------------------------------------------
struct HalfBand2x {
    // 2nd-order polyphase allpass coefficients (a0, a1)
    float sA0 = 0.0f, sA1 = 0.0f;
    float sB0 = 0.0f, sB1 = 0.0f;
    float prevOut = 0.0f;

    void reset() { sA0 = sA1 = sB0 = sB1 = prevOut = 0.0f; }
    void upsample(float x, float& y0, float& y1);
    float downsample(float x0, float x1);
};

struct Oversampler4x {
    HalfBand2x up1, up2a, up2b;
    HalfBand2x dn1, dn2;

    void reset() { up1.reset(); up2a.reset(); up2b.reset(); dn1.reset(); dn2.reset(); }
    void upsample(float x, float out4[4]);
    float downsample(const float in4[4]);
};

// ----------------------------------------------------------------------------
// 5. First-Order Antiderivative Anti-Aliasing (ADAA1) Circuit Clippers
//    Eliminates digital foldover harshness without needing 16x CPU overhead!
// ----------------------------------------------------------------------------
enum class ClipTopology : uint8_t {
    TanhSoft       = 0, // Smooth symmetric op-amp / MOSFET saturation
    SiliconDiode   = 1, // 1N4148/1N914 symmetric Shockley diode pair (TS808 / DS-1)
    AsymDiode      = 2, // 2-vs-1 asymmetric diodes (Boss SD-1 / tube even harmonics)
    GermaniumDiode = 3, // Low-Vf soft germanium knee (Klon / Fuzz Face / Dirty RAT)
    LedHard        = 4, // High-headroom 1.7V sharp red LED clip (Turbo RAT / Guv'nor)
    TubeTriode     = 5, // 12AX7 asymmetric grid conduction + cathode bias shift
    JfetCascade    = 6, // Discrete JFET soft quadratic saturation (BD-2 / EP-3)
    FullWaveOctave = 7  // Analog transformer full-wave rectifier (Octavia / SuperFuzz)
};

struct AdaaClipper {
    float xPrev = 0.0f;
    float FPrev = 0.0f;
    float bias  = 0.0f; // Dynamic cathode/supply sag bias state

    void reset() { xPrev = 0.0f; FPrev = 0.0f; bias = 0.0f; }

    // Evaluate continuous nonlinear function f(x) and its antiderivative F(x)
    static void evalNL(ClipTopology topo, float x, float& fx, float& Fx);

    // Process one sample with ADAA1 anti-aliasing (automatically handles small |x - xPrev|)
    float process(ClipTopology topo, float x);

    // Process with 2x oversampling + ADAA1 (~4x-8x equivalent aliasing suppression!)
    float process2x(ClipTopology topo, float x, HalfBand2x& os);
};

// ----------------------------------------------------------------------------
// 6. Authentic Bilinear Analog Tone Stacks (Real Circuit Component Equations!)
// ----------------------------------------------------------------------------
enum class ToneStackModel : uint8_t {
    FenderBlackface = 0, // 250pF / 100nF / 47nF / 100k slope (classic scooped sparkle)
    MarshallPlexi   = 1, // 470pF / 22nF / 22nF / 33k slope (upper-mid roar)
    VoxTopBoost     = 2, // 47pF / 22nF / 22nF / 100k slope (British chime)
    MesaRecto       = 3  // 500pF / 22nF / 22nF / 39k slope (tight modern scoop)
};

// Analytical Yeh-Dempsey 3rd-order passive TMB tone stack (bilinear transform!)
struct TmbToneStack {
    float b0 = 1.0f, b1 = 0.0f, b2 = 0.0f, b3 = 0.0f;
    float a1 = 0.0f, a2 = 0.0f, a3 = 0.0f;
    float z1 = 0.0f, z2 = 0.0f, z3 = 0.0f;

    void reset() { z1 = z2 = z3 = 0.0f; }
    void update(ToneStackModel model, float bass, float mid, float treble, float fs = kFs);
    inline float process(float x) {
        float y = b0 * x + z1;
        z1 = saFlushDenormal(b1 * x - a1 * y + z2);
        z2 = saFlushDenormal(b2 * x - a2 * y + z3);
        z3 = saFlushDenormal(b3 * x - a3 * y);
        return y;
    }
};

// Electro-Harmonix Big Muff passive RC HPF/LPF crossfade tone stack (exact 1 kHz scoop!)
struct BigMuffToneStack {
    Biquad lp, hp;
    float  toneMix = 0.5f;
    bool   wickerMid = false;

    void reset() { lp.reset(); hp.reset(); }
    // variant: 0=Triangle/Ram's Head (~1 kHz scoop), 1=Green Russian (~500 Hz), 2=Op-Amp (~1.2 kHz)
    void update(float tone01, int variant = 0, bool flatMid = false);
    float process(float x);
};

// Boss MT-2 / HM-2 Active Dual-Gyrator Parametric EQ (real ±15 dB sweepable mids!)
struct ActiveGyratorEq {
    Biquad lowShelf;
    Biquad highShelf;
    Biquad midPeak;
    Biquad midPeak2; // Used for HM-2 dual-gyrator (85 Hz + 1.1 kHz chainsaw resonance)

    void reset() { lowShelf.reset(); highShelf.reset(); midPeak.reset(); midPeak2.reset(); }
    void updateMetalZone(float low01, float high01, float midGain01, float midFreq01);
    void updateHm2Chainsaw(float low01, float high01);
    float process(float x, bool dualGyrator = false);
};

// LM308 Op-Amp Slew-Rate Limiter (gives ProCo RAT its unmistakable singing compression!)
struct SlewLimiter {
    float y = 0.0f;
    void reset() { y = 0.0f; }
    inline float process(float x, float maxDeltaPerSample) {
        float d = x - y;
        if (d >  maxDeltaPerSample) d =  maxDeltaPerSample;
        if (d < -maxDeltaPerSample) d = -maxDeltaPerSample;
        y = saFlushDenormal(y + d);
        return y;
    }
};

// ----------------------------------------------------------------------------
// 7. Physical Time / Modulation / Space / Cabinet / Pitch Primitives
// ----------------------------------------------------------------------------

// Hermite cubic-interpolated circular delay line (zero heap alloc; external PSRAM buffer)
struct DelayLine {
    float* buf  = nullptr;
    int    mask = 0;      // Always power-of-2 length minus 1, OR generic size
    int    size = 0;
    int    wIdx = 0;

    void init(float* mem, int numSamples);
    void clear();
    inline void write(float x) {
        if (!buf || size <= 0) return;
        buf[wIdx] = x;
        if (++wIdx >= size) wIdx = 0;
    }
    float readLinear(float delaySamples) const;
    float readHermite(float delaySamples) const;
};

// Bucket-Brigade Device (MN3005/MN3207) Delay w/ NE570 Compander + Clock LPF + Soft Clip
struct BbdDelayStage {
    DelayLine line;
    Biquad    preLpf;
    Biquad    postLpf;
    float     compEnv     = 0.0f;
    float     expEnv      = 0.0f;
    float     lastClockFc = -1.0f;

    void init(float* mem, int numSamples);
    void reset();
    float process(float x, float delaySamples, float clockCutoffHz, float satAmount);
};

// Asymmetric Optical Vactrol (LDR + incandescent bulb / LED) Envelope Smoother
struct VactrolSmoother {
    float state = 0.0f;
    void reset() { state = 0.0f; }
    // Attack is faster (e.g. 5-25 ms), release has slow logarithmic photo-cell tail (40-300 ms)
    inline float process(float target, float attackCoeff, float releaseCoeff) {
        float c = (target > state) ? attackCoeff : releaseCoeff;
        state = saFlushDenormal(state + c * (target - state));
        return state;
    }
};

// First-order ZDF All-Pass Stage (for 4/6/8/12-stage OTA Phasers & Uni-Vibe)
struct AllPass1 {
    float z1 = 0.0f;
    void reset() { z1 = 0.0f; }
    inline float process(float x, float a) {
        float y = -a * x + z1;
        z1 = saFlushDenormal(x + a * y);
        return y;
    }
};

// 8x8 Modulated Hadamard Feedback Delay Network (EMT Plate / Lexicon Hall / Cloud / Shimmer)
struct HadamardFdn8 {
    static constexpr int kNumLines = 8;
    DelayLine lines[kNumLines];
    float     lpState[kNumLines] = {};
    float     lfoPhase = 0.0f;
    float     baseDelays[kNumLines] = { 1087.0f, 1283.0f, 1543.0f, 1777.0f, 2011.0f, 2287.0f, 2593.0f, 2909.0f };

    // Needs 8 * 4096 = 32768 floats (~128 KB) from ScratchPool
    static constexpr int kLineCap = 4096;
    static constexpr int kRequiredFloats = kNumLines * kLineCap;

    void init(float* mem);
    void reset();
    void processStereo(float inL, float inR, float decay01, float damp01,
                       float size01, float modDepth01, float& outL, float& outR);
};

// Dispersive Spring Reverb Tank (16-stage chirp allpass cascade + twin springs!)
struct DispersiveSpring {
    static constexpr int kDispStages = 16;
    AllPass1  disp[kDispStages];
    DelayLine springA;
    DelayLine springB;
    Biquad    tankBp;
    float     fbA      = 0.0f;
    float     fbB      = 0.0f;
    float     lastBpFc = -1.0f;

    static constexpr int kRequiredFloats = 4096 * 2;
    void init(float* mem);
    void reset();
    float process(float x, float dwell01, float tone01);
};

// 64-Tap Guitar Speaker Cabinet Impulse Response Convolver (real cabinet curves!)
enum class CabModel : uint8_t {
    Off              = 0,
    Fender1x12Jensen = 1, // Open-back 1x12 chime
    Vox2x12Alnico    = 2, // British 2x12 Alnico Blue sparkle
    Marshall4x12GB   = 3, // Closed 4x12 Celestion Greenback crunch
    Mesa4x12V30      = 4, // Closed 4x12 Vintage 30 tight metal
    Ampeg8x10Svt     = 5  // Classic 8x10 Bass refrigerator punch
};

struct CabIrConvolver {
    static constexpr int kTaps = 64;
    float hist[kTaps] = {};
    int   wIdx        = 0;
    CabModel activeCab = CabModel::Off;

    void reset();
    void setCab(CabModel cab) { activeCab = cab; }
    float process(float x);
    static const char* cabName(CabModel cab);
};

// High-Accuracy YIN Pitch Detector (sub-cent Chromatic Tuner, 45 Hz..1200 Hz)
// Scratch arrays live in struct (never on Core 1 8 KB stack!)
struct YinPitchTracker {
    static constexpr int kBufSize = 1024;
    float buf[kBufSize]   = {};
    float lin[kBufSize]   = {};
    float cmndf[kBufSize] = {};
    int   wIdx            = 0;
    int   samplesSinceUpdate = 0;
    float lastFreqHz      = 0.0f;
    float lastCents       = 0.0f;
    bool  lastValid       = false;
    char  lastNote[4]     = "---";

    void reset();
    void pushSample(float x, float refA4Hz = 440.0f);
    static void freqToNote(float freqHz, float refA4Hz, char outNote[4], float& outCents);
};

} // namespace DspPrim
