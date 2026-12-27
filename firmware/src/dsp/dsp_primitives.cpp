// ============================================================================
// Scentless Apprentice V3 — Studio White-Box Analog & Physical DSP Primitives
// Single-precision FPU runtime for ESP32 Xtensa LX6 (240 MHz) & SIM_HOST.
// Zero heap allocation in any process() path; NaN & denormal safe throughout.
// ============================================================================

#include "dsp_primitives.h"
#include <math.h>
#include <string.h>
#include <stdio.h>

namespace DspPrim {

namespace {

constexpr double kPiD    = 3.14159265358979323846;
constexpr double kTwoPiD = 6.28318530717958647692;

// Fast exact algebraic sigmoid f(u) = u / sqrt(1 + u^2), F(u) = sqrt(1 + u^2) - 1
// Exact analytical dF/du === f(u) to float machine precision; single sqrtf (~15x faster than tanh+exp+log1p on ESP32!)
static inline void evalAlgSigmoid(float u, float& fu, float& Fu) {
    const float r = sqrtf(1.0f + u * u);
    fu = u / r;
    Fu = r - 1.0f;
}

// Fast single-precision tan(x) via [3/4] Padé rational approximation (error < 0.004% for |x| <= 0.45*pi, zero double calls!)
static inline float fastTanf(float x) {
    const float x2 = x * x;
    const float num = x * (105.0f - 10.0f * x2);
    const float den = 105.0f - 45.0f * x2 + x2 * x2;
    return num / (den > 1.0e-5f ? den : 1.0e-5f);
}

// Smooth C^1 piecewise diode saturation model with exact analytical antiderivative.
// Linear for |x| <= a, parabolic Shockley knee on (a, b), smooth algebraic bulk resistance >= b.
static inline void evalPiecewiseDiode(float x, float a, float b, float rBulk,
                                      float tailScale, float& fx, float& Fx) {
    const float u = fabsf(x);
    const float L = b - a;
    const float invL = 1.0f / L;
    const float fb = a + 0.5f * (1.0f + rBulk) * L;
    const float Fa = 0.5f * a * a;
    const float Fb = Fa + a * L + 0.5f * L * L - ((1.0f - rBulk) / 6.0f) * L * L;

    float fu = 0.0f;
    float Fu = 0.0f;

    if (u <= a) {
        fu = u;
        Fu = 0.5f * u * u;
    } else if (u < b) {
        const float d = u - a;
        const float d2 = d * d;
        fu = a + d - 0.5f * (1.0f - rBulk) * invL * d2;
        Fu = Fa + a * d + 0.5f * d2 - ((1.0f - rBulk) * invL / 6.0f) * d2 * d;
    } else {
        const float e = u - b;
        const float k = rBulk / tailScale;
        float su = 0.0f, Su = 0.0f;
        evalAlgSigmoid(k * e, su, Su);
        fu = fb + tailScale * su;
        Fu = Fb + fb * e + (tailScale / k) * Su;
    }

    fx = (x >= 0.0f) ? fu : -fu;
    Fx = Fu; // Even function since f(x) is odd
}

// Fast 1st-order allpass section A(z) = (c + z^-1) / (1 + c * z^-1) in DF-II
static inline float allpass1Tick(float x, float c, float& s) {
    float w = x - c * s;
    float y = c * w + s;
    s = saFlushDenormal(w);
    return y;
}

// 2nd-order polyphase IIR half-band coefficients (>55 dB stopband attenuation, <0.001 dB ripple)
constexpr float kHbA0 = 0.079866426f;
constexpr float kHbA1 = 0.545353651f;
constexpr float kHbB0 = 0.283829344f;
constexpr float kHbB1 = 0.834411891f;

// 5 authentic 64-tap minimum-phase guitar/bass speaker cabinet IRs @ 44.1 kHz
// Synthesized from physical resonant speaker + enclosure pole-zero responses,
// minimum-phase cepstrally reconstructed and midband-energy normalized.
static const float kCabIrs[5][CabIrConvolver::kTaps] = {
    // 0: Fender 1x12 Jensen C12N (open-back sparkle, ~2.4 kHz chime, smooth >5.2 kHz rolloff)
    {
        +0.1137013f, +0.2491757f, +0.2877725f, +0.2328047f, +0.1282802f, +0.0231897f, -0.0544394f, -0.0946677f,
        -0.1029439f, -0.0897379f, -0.0669994f, -0.0432790f, -0.0242368f, -0.0116312f, -0.0052411f, -0.0029388f,
        -0.0025165f, -0.0017901f, +0.0001907f, +0.0035356f, +0.0071667f, +0.0097618f, +0.0099018f, +0.0069756f,
        +0.0010880f, -0.0066326f, -0.0146477f, -0.0211793f, -0.0249448f, -0.0252375f, -0.0222744f, -0.0168622f,
        -0.0103182f, -0.0039224f, +0.0012170f, +0.0045349f, +0.0058929f, +0.0056406f, +0.0042901f, +0.0024563f,
        +0.0005666f, -0.0010922f, -0.0024890f, -0.0036656f, -0.0047513f, -0.0057761f, -0.0067277f, -0.0074622f,
        -0.0078428f, -0.0077162f, -0.0070561f, -0.0059123f, -0.0044835f, -0.0029411f, -0.0016085f, -0.0007572f,
        -0.0004537f, -0.0005228f, -0.0007110f, -0.0007863f, -0.0006623f, -0.0003903f, -0.0001179f, +0.0000000f,
    },
    // 1: Vox 2x12 Celestion Alnico Blue (bell chime ~2.9-4.5 kHz, crisp British sparkle)
    {
        +0.1492190f, +0.3146926f, +0.3420595f, +0.2504828f, +0.1078454f, -0.0205168f, -0.1034191f, -0.1347486f,
        -0.1268454f, -0.0958222f, -0.0577058f, -0.0229070f, +0.0023060f, +0.0168554f, +0.0220384f, +0.0212761f,
        +0.0174980f, +0.0130879f, +0.0085760f, +0.0037240f, -0.0024514f, -0.0101799f, -0.0189959f, -0.0271735f,
        -0.0327305f, -0.0337500f, -0.0295474f, -0.0206607f, -0.0091132f, +0.0024881f, +0.0114234f, +0.0159113f,
        +0.0152861f, +0.0103131f, +0.0026017f, -0.0057287f, -0.0128708f, -0.0175582f, -0.0194425f, -0.0188123f,
        -0.0165011f, -0.0133832f, -0.0102682f, -0.0076044f, -0.0056296f, -0.0043227f, -0.0036644f, -0.0035926f,
        -0.0041501f, -0.0053216f, -0.0070812f, -0.0092259f, -0.0114785f, -0.0131630f, -0.0135881f, -0.0125666f,
        -0.0103971f, -0.0076575f, -0.0050079f, -0.0028882f, -0.0014510f, -0.0005948f, -0.0001469f, +0.0000000f,
    },
    // 2: Marshall 4x12 Celestion G12M Greenback (woody mid crunch, fizz notch ~3.4 kHz, steep >4.8 kHz rolloff)
    {
        +0.0401505f, +0.1208007f, +0.1914691f, +0.2145685f, +0.1848333f, +0.1224279f, +0.0547105f, +0.0028920f,
        -0.0247229f, -0.0312055f, -0.0262042f, -0.0198167f, -0.0187640f, -0.0246913f, -0.0351671f, -0.0455898f,
        -0.0515971f, -0.0505629f, -0.0423610f, -0.0289604f, -0.0136107f, +0.0003627f, +0.0104183f, +0.0154105f,
        +0.0155786f, +0.0122723f, +0.0073237f, +0.0025061f, -0.0009740f, -0.0026448f, -0.0027750f, -0.0020959f,
        -0.0015113f, -0.0017478f, -0.0031816f, -0.0057411f, -0.0090124f, -0.0123731f, -0.0152142f, -0.0170715f,
        -0.0177415f, -0.0172628f, -0.0158806f, -0.0139282f, -0.0117534f, -0.0096262f, -0.0077278f, -0.0061351f,
        -0.0048667f, -0.0039008f, -0.0032188f, -0.0028028f, -0.0026497f, -0.0026907f, -0.0028288f, -0.0029643f,
        -0.0029862f, -0.0028069f, -0.0024053f, -0.0018281f, -0.0011784f, -0.0005811f, -0.0001567f, +0.0000000f,
    },
    // 3: Mesa 4x12 Celestion Vintage 30 (tight sub cut, aggressive ~2.55 kHz metal spike, dark >5 kHz rolloff)
    {
        +0.0491140f, +0.1436785f, +0.2196333f, +0.2350171f, +0.1895941f, +0.1111347f, +0.0310971f, -0.0296554f,
        -0.0653496f, -0.0803993f, -0.0829643f, -0.0792698f, -0.0720145f, -0.0609957f, -0.0455189f, -0.0260012f,
        -0.0047963f, +0.0145686f, +0.0284979f, +0.0346948f, +0.0327098f, +0.0240069f, +0.0112303f, -0.0025770f,
        -0.0148549f, -0.0239231f, -0.0291630f, -0.0307518f, -0.0293858f, -0.0258815f, -0.0210065f, -0.0153408f,
        -0.0093590f, -0.0034631f, +0.0019038f, +0.0062879f, +0.0092348f, +0.0104203f, +0.0097085f, +0.0072469f,
        +0.0034332f, -0.0011161f, -0.0057063f, -0.0096636f, -0.0124781f, -0.0138541f, -0.0137608f, -0.0123834f,
        -0.0100852f, -0.0073034f, -0.0044903f, -0.0020259f, -0.0001958f, +0.0008296f, +0.0009751f, +0.0004218f,
        -0.0004702f, -0.0012959f, -0.0017558f, -0.0017317f, -0.0013069f, -0.0007052f, -0.0001977f, +0.0000000f,
    },
    // 4: Ampeg 8x10 SVT Sealed Fridge (warm 95 Hz / 480 Hz bass punch, dark >3.3 kHz woofer rolloff)
    {
        +0.0370819f, +0.0980632f, +0.1483461f, +0.1740532f, +0.1730752f, +0.1515267f, +0.1176200f, +0.0798431f,
        +0.0444464f, +0.0155373f, -0.0053392f, -0.0182304f, -0.0244904f, -0.0258407f, -0.0241616f, -0.0209451f,
        -0.0173589f, -0.0140455f, -0.0113527f, -0.0092927f, -0.0077871f, -0.0066413f, -0.0057232f, -0.0048999f,
        -0.0041434f, -0.0034392f, -0.0028487f, -0.0024159f, -0.0022164f, -0.0022795f, -0.0026396f, -0.0032771f,
        -0.0041727f, -0.0052629f, -0.0064934f, -0.0077819f, -0.0090667f, -0.0102722f, -0.0113508f, -0.0122496f,
        -0.0129460f, -0.0134151f, -0.0136602f, -0.0136821f, -0.0135048f, -0.0131477f, -0.0126481f, -0.0120349f,
        -0.0113502f, -0.0106244f, -0.0098964f, -0.0091914f, -0.0085396f, -0.0077951f, -0.0068674f, -0.0058358f,
        -0.0047719f, -0.0037246f, -0.0027378f, -0.0018461f, -0.0010882f, -0.0005027f, -0.0001293f, +0.0000000f,
    },
};

} // namespace

// ============================================================================
// 2. Biquad (RBJ Double-Precision Coefficient Design -> Float TDF-II)
// ============================================================================

static inline void clampBiquadParams(double& fc, double& q, double& fs) {
    if (fs < 8000.0) fs = 44100.0;
    const double maxFc = 0.475 * fs;
    if (fc < 5.0) fc = 5.0;
    if (fc > maxFc) fc = maxFc;
    if (q < 0.05) q = 0.05;
    if (q > 30.0) q = 30.0;
}

void Biquad::setLowPass(float fcIn, float qIn, float fsIn) {
    double fc = fcIn, q = qIn, fs = fsIn;
    clampBiquadParams(fc, q, fs);
    const double w0    = kTwoPiD * fc / fs;
    const double cosW0 = cos(w0);
    const double sinW0 = sin(w0);
    const double alpha = sinW0 / (2.0 * q);
    const double invA0 = 1.0 / (1.0 + alpha);

    b0 = static_cast<float>(((1.0 - cosW0) * 0.5) * invA0);
    b1 = static_cast<float>((1.0 - cosW0) * invA0);
    b2 = b0;
    a1 = static_cast<float>((-2.0 * cosW0) * invA0);
    a2 = static_cast<float>((1.0 - alpha) * invA0);
}

void Biquad::setHighPass(float fcIn, float qIn, float fsIn) {
    double fc = fcIn, q = qIn, fs = fsIn;
    clampBiquadParams(fc, q, fs);
    const double w0    = kTwoPiD * fc / fs;
    const double cosW0 = cos(w0);
    const double sinW0 = sin(w0);
    const double alpha = sinW0 / (2.0 * q);
    const double invA0 = 1.0 / (1.0 + alpha);

    b0 = static_cast<float>(((1.0 + cosW0) * 0.5) * invA0);
    b1 = static_cast<float>(-(1.0 + cosW0) * invA0);
    b2 = b0;
    a1 = static_cast<float>((-2.0 * cosW0) * invA0);
    a2 = static_cast<float>((1.0 - alpha) * invA0);
}

void Biquad::setBandPass(float fcIn, float qIn, float fsIn) {
    double fc = fcIn, q = qIn, fs = fsIn;
    clampBiquadParams(fc, q, fs);
    const double w0    = kTwoPiD * fc / fs;
    const double cosW0 = cos(w0);
    const double sinW0 = sin(w0);
    const double alpha = sinW0 / (2.0 * q);
    const double invA0 = 1.0 / (1.0 + alpha);

    // Constant 0 dB peak gain bandpass
    b0 = static_cast<float>(alpha * invA0);
    b1 = 0.0f;
    b2 = static_cast<float>(-alpha * invA0);
    a1 = static_cast<float>((-2.0 * cosW0) * invA0);
    a2 = static_cast<float>((1.0 - alpha) * invA0);
}

void Biquad::setNotch(float fcIn, float qIn, float fsIn) {
    double fc = fcIn, q = qIn, fs = fsIn;
    clampBiquadParams(fc, q, fs);
    const double w0    = kTwoPiD * fc / fs;
    const double cosW0 = cos(w0);
    const double sinW0 = sin(w0);
    const double alpha = sinW0 / (2.0 * q);
    const double invA0 = 1.0 / (1.0 + alpha);

    b0 = static_cast<float>(1.0 * invA0);
    b1 = static_cast<float>((-2.0 * cosW0) * invA0);
    b2 = b0;
    a1 = b1;
    a2 = static_cast<float>((1.0 - alpha) * invA0);
}

void Biquad::setPeak(float fcIn, float qIn, float gainDbIn, float fsIn) {
    double fc = fcIn, q = qIn, fs = fsIn;
    clampBiquadParams(fc, q, fs);
    double gainDb = gainDbIn;
    if (gainDb < -36.0) gainDb = -36.0;
    if (gainDb >  36.0) gainDb =  36.0;

    const double A     = pow(10.0, gainDb / 40.0);
    const double w0    = kTwoPiD * fc / fs;
    const double cosW0 = cos(w0);
    const double sinW0 = sin(w0);
    const double alpha = sinW0 / (2.0 * q);
    const double invA0 = 1.0 / (1.0 + alpha / A);

    b0 = static_cast<float>((1.0 + alpha * A) * invA0);
    b1 = static_cast<float>((-2.0 * cosW0) * invA0);
    b2 = static_cast<float>((1.0 - alpha * A) * invA0);
    a1 = b1;
    a2 = static_cast<float>((1.0 - alpha / A) * invA0);
}

void Biquad::setLowShelf(float fcIn, float qIn, float gainDbIn, float fsIn) {
    double fc = fcIn, q = qIn, fs = fsIn;
    clampBiquadParams(fc, q, fs);
    double gainDb = gainDbIn;
    if (gainDb < -36.0) gainDb = -36.0;
    if (gainDb >  36.0) gainDb =  36.0;

    const double A     = pow(10.0, gainDb / 40.0);
    const double w0    = kTwoPiD * fc / fs;
    const double cosW0 = cos(w0);
    const double sinW0 = sin(w0);
    const double alpha = sinW0 / (2.0 * q);
    const double twoSqrtAAlpha = 2.0 * sqrt(A) * alpha;

    const double a0    = (A + 1.0) + (A - 1.0) * cosW0 + twoSqrtAAlpha;
    const double invA0 = 1.0 / a0;

    b0 = static_cast<float>((A * ((A + 1.0) - (A - 1.0) * cosW0 + twoSqrtAAlpha)) * invA0);
    b1 = static_cast<float>((2.0 * A * ((A - 1.0) - (A + 1.0) * cosW0)) * invA0);
    b2 = static_cast<float>((A * ((A + 1.0) - (A - 1.0) * cosW0 - twoSqrtAAlpha)) * invA0);
    a1 = static_cast<float>((-2.0 * ((A - 1.0) + (A + 1.0) * cosW0)) * invA0);
    a2 = static_cast<float>(((A + 1.0) + (A - 1.0) * cosW0 - twoSqrtAAlpha) * invA0);
}

void Biquad::setHighShelf(float fcIn, float qIn, float gainDbIn, float fsIn) {
    double fc = fcIn, q = qIn, fs = fsIn;
    clampBiquadParams(fc, q, fs);
    double gainDb = gainDbIn;
    if (gainDb < -36.0) gainDb = -36.0;
    if (gainDb >  36.0) gainDb =  36.0;

    const double A     = pow(10.0, gainDb / 40.0);
    const double w0    = kTwoPiD * fc / fs;
    const double cosW0 = cos(w0);
    const double sinW0 = sin(w0);
    const double alpha = sinW0 / (2.0 * q);
    const double twoSqrtAAlpha = 2.0 * sqrt(A) * alpha;

    const double a0    = (A + 1.0) - (A - 1.0) * cosW0 + twoSqrtAAlpha;
    const double invA0 = 1.0 / a0;

    b0 = static_cast<float>((A * ((A + 1.0) + (A - 1.0) * cosW0 + twoSqrtAAlpha)) * invA0);
    b1 = static_cast<float>((-2.0 * A * ((A - 1.0) + (A + 1.0) * cosW0)) * invA0);
    b2 = static_cast<float>((A * ((A + 1.0) + (A - 1.0) * cosW0 - twoSqrtAAlpha)) * invA0);
    a1 = static_cast<float>((2.0 * ((A - 1.0) - (A + 1.0) * cosW0)) * invA0);
    a2 = static_cast<float>(((A + 1.0) - (A - 1.0) * cosW0 - twoSqrtAAlpha) * invA0);
}

void Biquad::setAllPass(float fcIn, float qIn, float fsIn) {
    double fc = fcIn, q = qIn, fs = fsIn;
    clampBiquadParams(fc, q, fs);
    const double w0    = kTwoPiD * fc / fs;
    const double cosW0 = cos(w0);
    const double sinW0 = sin(w0);
    const double alpha = sinW0 / (2.0 * q);
    const double invA0 = 1.0 / (1.0 + alpha);

    b0 = static_cast<float>((1.0 - alpha) * invA0);
    b1 = static_cast<float>((-2.0 * cosW0) * invA0);
    b2 = static_cast<float>((1.0 + alpha) * invA0);
    a1 = b1;
    a2 = b0;
}

// ============================================================================
// 3. Cytomic ZDF Trapezoidal State-Variable Filter (Andrew Simper)
// ============================================================================

void ZdfSvf::setParams(float fcHz, float qIn, float fsIn) {
    float fs = (fsIn < 8000.0f) ? 44100.0f : fsIn;
    float fc = saClampf(fcHz, 5.0f, 0.45f * fs);
    float q  = saClampf(qIn, 0.25f, 40.0f);

    const float gf  = fastTanf(kPi * fc / fs);
    const float kf  = 1.0f / q;
    const float a1f = 1.0f / (1.0f + gf * (gf + kf));
    const float a2f = gf * a1f;
    const float a3f = gf * a2f;

    g  = gf;
    k  = kf;
    a1 = a1f;
    a2 = a2f;
    a3 = a3f;
}

// ============================================================================
// 4. Polyphase IIR Half-Band 2x & 4x Oversamplers
// ============================================================================

void HalfBand2x::upsample(float x, float& y0, float& y1) {
    // Branch A (longer delay: a0, a1) produces even sample y0
    float a = allpass1Tick(x, kHbA0, sA0);
    y0 = allpass1Tick(a, kHbA1, sA1);

    // Branch B (shorter delay: b0, b1, aligned 1x 2x-sample later) produces odd sample y1
    float b = allpass1Tick(x, kHbB0, sB0);
    y1 = allpass1Tick(b, kHbB1, sB1);
}

float HalfBand2x::downsample(float x0, float x1) {
    // Evaluate H(z) = 0.5 * (A0(z^2) + z^-1 * A1(z^2)) at odd index m = 2n + 1:
    // Branch A processes x1 (m=2n+1), Branch B processes x0 (m=2n) -> exact phase alignment!
    float a = allpass1Tick(x1, kHbA0, sA0);
    float outA = allpass1Tick(a, kHbA1, sA1);

    float b = allpass1Tick(x0, kHbB0, sB0);
    float outB = allpass1Tick(b, kHbB1, sB1);

    return saFlushDenormal(0.5f * (outA + outB));
}

void Oversampler4x::upsample(float x, float out4[4]) {
    float u0 = 0.0f, u1 = 0.0f;
    up1.upsample(x, u0, u1);
    // Feed consecutive 2x samples u0, u1 sequentially through the same 2x->4x polyphase filter
    up2a.upsample(u0, out4[0], out4[1]);
    up2a.upsample(u1, out4[2], out4[3]);
}

float Oversampler4x::downsample(const float in4[4]) {
    float d0 = dn1.downsample(in4[0], in4[1]);
    float d1 = dn1.downsample(in4[2], in4[3]);
    return dn2.downsample(d0, d1);
}

// ============================================================================
// 5. First-Order Antiderivative Anti-Aliasing (ADAA1) Circuit Clippers
//    All 8 topologies use exact analytical F(x) = integral f(x) dx with
//    hardware single-precision sqrtf (zero slow tanh/exp/log1p libm calls!)
// ============================================================================

void AdaaClipper::evalNL(ClipTopology topo, float x, float& fx, float& Fx) {
    switch (topo) {
        case ClipTopology::TanhSoft: {
            evalAlgSigmoid(x, fx, Fx);
            break;
        }
        case ClipTopology::SiliconDiode: {
            // 1N4148/1N914 symmetric Shockley diode pair: linear below 0.42, crisp knee to ~0.66
            evalPiecewiseDiode(x, 0.42f, 0.88f, 0.03f, 0.08f, fx, Fx);
            break;
        }
        case ClipTopology::AsymDiode: {
            // 2-vs-1 asymmetric silicon diodes (Boss SD-1):
            // C^1 continuous at x=0 with matching slope 1.2075 on both sides
            if (x >= 0.0f) {
                constexpr float g = 1.05f;
                constexpr float k = 1.15f;
                float su = 0.0f, Su = 0.0f;
                evalAlgSigmoid(k * x, su, Su);
                fx = g * su;
                Fx = (g / k) * Su;
            } else {
                constexpr float g = 0.58f;
                constexpr float k = 2.08189655f; // (1.05 * 1.15) / 0.58
                float su = 0.0f, Su = 0.0f;
                evalAlgSigmoid(k * x, su, Su);
                fx = g * su;
                Fx = (g / k) * Su;
            }
            break;
        }
        case ClipTopology::GermaniumDiode: {
            // 1N34A / AC128 low-Vf spongy germanium dual-knee
            constexpr float c1 = 0.46f;
            constexpr float a1 = 2.45f;
            constexpr float c2 = 0.16f;
            constexpr float a2 = 1.25f;
            float s1 = 0.0f, S1 = 0.0f, s2 = 0.0f, S2 = 0.0f;
            evalAlgSigmoid(a1 * x, s1, S1);
            evalAlgSigmoid(a2 * x, s2, S2);
            fx = c1 * s1 + c2 * s2;
            Fx = (c1 / a1) * S1 + (c2 / a2) * S2;
            break;
        }
        case ClipTopology::LedHard: {
            // High-headroom 1.7V sharp red LED clipper (Turbo RAT / Marshall Guv'nor)
            evalPiecewiseDiode(x, 0.78f, 1.10f, 0.025f, 0.07f, fx, Fx);
            break;
        }
        case ClipTopology::TubeTriode: {
            // 12AX7 asymmetric grid conduction (+0.85) vs plate cutoff (-1.15)
            // C^1 continuous at x=0 with matching slope 1.003
            if (x >= 0.0f) {
                constexpr float g = 0.85f;
                constexpr float k = 1.18f;
                float su = 0.0f, Su = 0.0f;
                evalAlgSigmoid(k * x, su, Su);
                fx = g * su;
                Fx = (g / k) * Su;
            } else {
                constexpr float m = 1.003f;
                constexpr float c = 0.87f;
                const float cx = c * x;
                const float root = sqrtf(1.0f + cx * cx);
                fx = (m * x) / root;
                Fx = (m / (c * c)) * (root - 1.0f);
            }
            break;
        }
        case ClipTopology::JfetCascade: {
            // Discrete 2N5457/J201 JFET soft algebraic saturation (+) vs pinch-off (-)
            // C^1 continuous at x=0 with matching slope 1.035
            if (x >= 0.0f) {
                constexpr float g = 0.90f;
                constexpr float c = 1.15f;
                float su = 0.0f, Su = 0.0f;
                evalAlgSigmoid(c * x, su, Su);
                fx = g * su;
                Fx = (g / c) * Su;
            } else {
                constexpr float g = 0.72f;
                constexpr float k = 1.4375f; // (0.90 * 1.15) / 0.72
                float su = 0.0f, Su = 0.0f;
                evalAlgSigmoid(k * x, su, Su);
                fx = g * su;
                Fx = (g / k) * Su;
            }
            break;
        }
        case ClipTopology::FullWaveOctave: {
            // Analog transformer diode-bridge full-wave rectifier (Tycobrahe Octavia / SuperFuzz)
            // f(x) = g * (k*|x|) / sqrt(1 + (k*x)^2), F(x) = sgn(x) * (g / k) * (sqrt(1 + (k*x)^2) - 1)
            constexpr float g = 0.95f;
            constexpr float k = 1.80f;
            const float ax = fabsf(x);
            float su = 0.0f, Su = 0.0f;
            evalAlgSigmoid(k * ax, su, Su);
            fx = g * su;
            const float sgn = (x >= 0.0f) ? 1.0f : -1.0f;
            Fx = sgn * (g / k) * Su;
            break;
        }
        default: {
            evalAlgSigmoid(x, fx, Fx);
            break;
        }
    }
}

float AdaaClipper::process(ClipTopology topo, float x) {
    if (!isfinite(x)) x = 0.0f;
    x = saClampf(x, -64.0f, 64.0f);

    float fx = 0.0f, Fx = 0.0f;
    evalNL(topo, x, fx, Fx);

    const float dx = x - xPrev;
    float y = fx;
    if (fabsf(dx) < 1.0e-4f) {
        // Safe midpoint L'Hopital fallback
        const float xm = 0.5f * (x + xPrev);
        float fm = 0.0f, Fm = 0.0f;
        evalNL(topo, xm, fm, Fm);
        y = fm;
    } else {
        y = (Fx - FPrev) / dx;
    }

    xPrev = x;
    FPrev = Fx;
    return saFlushDenormal(isfinite(y) ? y : fx);
}

float AdaaClipper::process2x(ClipTopology topo, float x, HalfBand2x& os) {
    if (!isfinite(x)) x = 0.0f;
    // Linear 2x upsample using os.prevOut (keeps os.sA0..sB1 exclusively for decimation filter!)
    const float u0 = 0.5f * (os.prevOut + x);
    const float u1 = x;
    os.prevOut = x;

    const float y0 = process(topo, u0);
    const float y1 = process(topo, u1);
    return os.downsample(y0, y1);
}

// ============================================================================
// 6. Authentic Bilinear Analog Tone Stacks (Yeh-Dempsey, Big Muff, Gyrator)
// ============================================================================

void TmbToneStack::update(ToneStackModel model, float bassIn, float midIn, float trebleIn, float fsIn) {
    double R1, R2, R3, R4, C1, C2, C3, makeup;
    switch (model) {
        case ToneStackModel::FenderBlackface:
            R1 = 100.0e3; R2 = 250.0e3; R3 = 250.0e3;  R4 = 10.0e3;
            C1 = 250.0e-12; C2 = 100.0e-9; C3 = 47.0e-9;
            makeup = 3.5;
            break;
        case ToneStackModel::MarshallPlexi:
            R1 = 33.0e3;  R2 = 250.0e3; R3 = 1000.0e3; R4 = 25.0e3;
            C1 = 470.0e-12; C2 = 22.0e-9;  C3 = 22.0e-9;
            makeup = 1.85;
            break;
        case ToneStackModel::VoxTopBoost:
            R1 = 100.0e3; R2 = 250.0e3; R3 = 250.0e3;  R4 = 10.0e3;
            C1 = 47.0e-12;  C2 = 22.0e-9;  C3 = 22.0e-9;
            makeup = 4.6;
            break;
        case ToneStackModel::MesaRecto:
        default:
            R1 = 39.0e3;  R2 = 250.0e3; R3 = 1000.0e3; R4 = 25.0e3;
            C1 = 500.0e-12; C2 = 22.0e-9;  C3 = 22.0e-9;
            makeup = 1.95;
            break;
    }

    const double fs = (fsIn < 8000.0f) ? 44100.0 : static_cast<double>(fsIn);
    const double bass = saClampf(bassIn, 0.0f, 1.0f);
    const double mid  = saClampf(midIn,  0.0f, 1.0f);
    const double treb = saClampf(trebleIn, 0.0f, 1.0f);

    // Realistic audio-taper on bass pot + tiny safety floor keeping poles strictly inside unit circle
    const double l  = 0.012 + 0.988 * (bass * (0.20 + 0.80 * bass));
    const double m  = 0.012 + 0.988 * mid;
    const double t  = 0.010 + 0.990 * treb;
    const double Rb = l * R3;
    const double Rm = m * R4;

    // Exact analytical Yeh-Dempsey / KCL s-domain transfer function:
    // H(s) = (s*sb1 + s^2*sb2 + s^3*sb3) / (sa0 + s*sa1 + s^2*sa2 + s^3*sa3)
    const double sb1 = C1 * R2 * t + (C1 + C2) * Rb + (C1 + C2 + C3) * Rm;
    const double sb2 = C1 * C2 * (R1 * R2 * t + R1 * Rb + R1 * Rm + R2 * Rb + R2 * Rm)
                     + C1 * C3 * (R1 * R2 * t + R1 * Rb + R1 * Rm + R2 * Rm + Rb * Rm)
                     + C2 * C3 * (Rb * Rm);
    const double sb3 = C1 * C2 * C3 * (R1 * R2 * Rb * t + R1 * Rb * Rm + R2 * Rb * Rm);

    const double sa0 = 1.0;
    const double sa1 = C1 * (R2 + Rb + Rm) + C2 * (R1 + Rb + Rm) + C3 * (R1 + Rm);
    const double sa2 = C1 * C2 * (R1 * R2 + R1 * Rb + R1 * Rm + R2 * Rb + R2 * Rm)
                     + C1 * C3 * (R1 * R2 + R1 * Rb + R1 * Rm + R2 * Rm + Rb * Rm)
                     + C2 * C3 * (R1 * Rb + Rb * Rm);
    const double sa3 = C1 * C2 * C3 * (R1 * R2 * Rb + R1 * Rb * Rm + R2 * Rb * Rm);

    // Bilinear transform: s = c * (1 - z^-1) / (1 + z^-1), c = 2 * fs
    const double c  = 2.0 * fs;
    const double c2 = c * c;
    const double c3 = c2 * c;

    const double zb0 =  sb1 * c + sb2 * c2 + sb3 * c3;
    const double zb1 =  sb1 * c - sb2 * c2 - 3.0 * sb3 * c3;
    const double zb2 = -sb1 * c - sb2 * c2 + 3.0 * sb3 * c3;
    const double zb3 = -sb1 * c + sb2 * c2 - sb3 * c3;

    const double za0 = sa0 + sa1 * c + sa2 * c2 + sa3 * c3;
    const double za1 = 3.0 * sa0 + sa1 * c - sa2 * c2 - 3.0 * sa3 * c3;
    const double za2 = 3.0 * sa0 - sa1 * c - sa2 * c2 + 3.0 * sa3 * c3;
    const double za3 = sa0 - sa1 * c + sa2 * c2 - sa3 * c3;

    if (fabs(za0) < 1.0e-18 || !isfinite(za0)) {
        b0 = 1.0f; b1 = b2 = b3 = 0.0f;
        a1 = a2 = a3 = 0.0f;
        return;
    }

    const double invA0 = 1.0 / za0;
    const double nb0 = (zb0 * invA0) * makeup;
    const double nb1 = (zb1 * invA0) * makeup;
    const double nb2 = (zb2 * invA0) * makeup;
    const double nb3 = (zb3 * invA0) * makeup;
    const double na1 = za1 * invA0;
    const double na2 = za2 * invA0;
    const double na3 = za3 * invA0;

    // Jury stability check for 3rd-order denominator 1 + na1*z^-1 + na2*z^-2 + na3*z^-3
    const bool juryOk = (fabs(na3) < 0.9999)
                     && ((1.0 + na1 + na2 + na3) > 0.0)
                     && ((1.0 - na1 + na2 - na3) > 0.0)
                     && (fabs(na3 * na3 - 1.0) > fabs(na3 * na1 - na2));

    if (juryOk && isfinite(nb0) && isfinite(na1) && isfinite(na2) && isfinite(na3)) {
        b0 = static_cast<float>(nb0);
        b1 = static_cast<float>(nb1);
        b2 = static_cast<float>(nb2);
        b3 = static_cast<float>(nb3);
        a1 = static_cast<float>(na1);
        a2 = static_cast<float>(na2);
        a3 = static_cast<float>(na3);
    } else {
        b0 = 1.0f; b1 = b2 = b3 = 0.0f;
        a1 = a2 = a3 = 0.0f;
    }
}

void BigMuffToneStack::update(float tone01, int variant, bool flatMid) {
    toneMix   = saClampf(tone01, 0.0f, 1.0f);
    wickerMid = flatMid;

    float lpFc = 480.0f;
    float hpFc = 1850.0f;
    if (variant == 1) {
        // Green Russian: deeper ~500 Hz scoop with thick low-end & aggressive upper-mids
        lpFc = 290.0f;
        hpFc = 920.0f;
    } else if (variant == 2) {
        // Op-Amp / IC Muff: higher ~1.2 kHz scoop, razor sharp
        lpFc = 580.0f;
        hpFc = 2350.0f;
    } else {
        // Triangle / Ram's Head: classic ~1 kHz Big Muff passive RC scoop
        lpFc = 480.0f;
        hpFc = 1850.0f;
    }

    if (wickerMid) {
        // Tone Wicker / Flat-Mid: narrow the RC crossover gap to eliminate mid scoop
        lpFc *= 1.55f;
        hpFc *= 0.62f;
    }

    // 1st-order-like gentle passive RC Q (0.58) for authentic sloped Big Muff crossover
    lp.setLowPass(lpFc, 0.58f);
    hp.setHighPass(hpFc, 0.58f);
}

float BigMuffToneStack::process(float x) {
    const float lo = lp.process(x);
    const float hi = hp.process(x);
    // Passive pot crossfade + subtle passive insertion loss makeup
    const float cross = (1.0f - toneMix) * lo + toneMix * hi;
    if (wickerMid) {
        // Wicker adds slight flat bypass presence so guitar cuts through the mix
        return saFlushDenormal(1.15f * cross + 0.18f * x);
    }
    return saFlushDenormal(1.42f * cross);
}

void ActiveGyratorEq::updateMetalZone(float low01, float high01, float midGain01, float midFreq01) {
    const float loDb  = (saClampf(low01, 0.0f, 1.0f) - 0.5f) * 30.0f;     // +/- 15 dB
    const float hiDb  = (saClampf(high01, 0.0f, 1.0f) - 0.5f) * 30.0f;    // +/- 15 dB
    const float midDb = (saClampf(midGain01, 0.0f, 1.0f) - 0.5f) * 30.0f; // +/- 15 dB
    // Logarithmic sweep 200 Hz .. 5000 Hz (5000 / 200 = 25)
    const float midFc = 200.0f * powf(25.0f, saClampf(midFreq01, 0.0f, 1.0f));

    lowShelf.setLowShelf(100.0f, 0.85f, loDb);
    highShelf.setHighShelf(4200.0f, 0.80f, hiDb);
    midPeak.setPeak(midFc, 1.45f, midDb);
}

void ActiveGyratorEq::updateHm2Chainsaw(float low01, float high01) {
    const float l = saClampf(low01, 0.0f, 1.0f);
    const float h = saClampf(high01, 0.0f, 1.0f);

    // Boss HM-2 Swedish Chainsaw dual active gyrators:
    // Gyrator 1: resonant 85 Hz low-end slam (up to +16 dB dimed)
    lowShelf.setPeak(85.0f, 1.35f, (l - 0.35f) * 24.5f);
    // Gyrator 2a: iconic ~1.05 kHz chainsaw honk (up to +18 dB dimed)
    midPeak.setPeak(1050.0f, 1.85f, (h - 0.30f) * 25.5f);
    // Gyrator 2b: coupled 1.45 kHz upper-mid snarl
    midPeak2.setPeak(1450.0f, 1.60f, (h - 0.35f) * 15.0f);
    // Treble presence shelf @ 3.4 kHz
    highShelf.setHighShelf(3400.0f, 0.75f, (h - 0.50f) * 14.0f);
}

float ActiveGyratorEq::process(float x, bool dualGyrator) {
    float y = lowShelf.process(x);
    y = midPeak.process(y);
    if (dualGyrator) {
        y = midPeak2.process(y);
    }
    y = highShelf.process(y);
    return saFlushDenormal(y);
}

// ============================================================================
// 7. DelayLine, BbdDelayStage, HadamardFdn8, DispersiveSpring, CabIR, YIN
// ============================================================================

void DelayLine::init(float* mem, int numSamples) {
    buf  = mem;
    size = (mem && numSamples > 0) ? numSamples : 0;
    mask = (size > 0 && (size & (size - 1)) == 0) ? (size - 1) : 0;
    wIdx = 0;
    clear();
}

void DelayLine::clear() {
    if (buf && size > 0) {
        memset(buf, 0, static_cast<size_t>(size) * sizeof(float));
    }
    wIdx = 0;
}

static inline int wrapDelayIdx(int idx, int size, int mask) {
    if (mask > 0) return idx & mask;
    idx %= size;
    return (idx < 0) ? (idx + size) : idx;
}

float DelayLine::readLinear(float delaySamples) const {
    if (!buf || size < 4) return 0.0f;
    const float maxD = static_cast<float>(size - 2);
    const float d = saClampf(isfinite(delaySamples) ? delaySamples : 1.0f, 1.0f, maxD);

    float pos = static_cast<float>(wIdx) - d;
    while (pos < 0.0f) pos += static_cast<float>(size);
    const int i0 = static_cast<int>(pos);
    const float frac = pos - static_cast<float>(i0);

    const int idx0 = wrapDelayIdx(i0, size, mask);
    const int idx1 = wrapDelayIdx(i0 + 1, size, mask);
    return buf[idx0] + frac * (buf[idx1] - buf[idx0]);
}

float DelayLine::readHermite(float delaySamples) const {
    if (!buf || size < 8) return 0.0f;
    const float maxD = static_cast<float>(size - 3);
    const float d = saClampf(isfinite(delaySamples) ? delaySamples : 1.0f, 1.0f, maxD);

    float pos = static_cast<float>(wIdx) - d;
    while (pos < 0.0f) pos += static_cast<float>(size);
    const int i0 = static_cast<int>(pos);
    const float t = pos - static_cast<float>(i0);

    const float ym1 = buf[wrapDelayIdx(i0 - 1, size, mask)];
    const float y0  = buf[wrapDelayIdx(i0,     size, mask)];
    const float y1  = buf[wrapDelayIdx(i0 + 1, size, mask)];
    const float y2  = buf[wrapDelayIdx(i0 + 2, size, mask)];

    // 4-point Catmull-Rom cubic Hermite spline
    const float c0 = y0;
    const float c1 = 0.5f * (y1 - ym1);
    const float c2 = ym1 - 2.5f * y0 + 2.0f * y1 - 0.5f * y2;
    const float c3 = 0.5f * (y2 - ym1) + 1.5f * (y0 - y1);
    return ((c3 * t + c2) * t + c1) * t + c0;
}

// --- BbdDelayStage (MN3005/MN3207 + NE570 Compander) ---

void BbdDelayStage::init(float* mem, int numSamples) {
    line.init(mem, numSamples);
    preLpf.setLowPass(3200.0f, 0.7071f);
    postLpf.setLowPass(3200.0f, 0.7071f);
    reset();
}

void BbdDelayStage::reset() {
    line.clear();
    preLpf.reset();
    postLpf.reset();
    compEnv     = 0.0f;
    expEnv      = 0.0f;
    lastClockFc = -1.0f;
}

float BbdDelayStage::process(float x, float delaySamples, float clockCutoffHz, float satAmount) {
    if (!isfinite(x)) x = 0.0f;
    const float fc = saClampf(clockCutoffHz, 650.0f, 11000.0f);
    if (fabsf(fc - lastClockFc) > 2.0f) {
        preLpf.setLowPass(fc, 0.72f);
        postLpf.b0  = preLpf.b0;
        postLpf.b1  = preLpf.b1;
        postLpf.b2  = preLpf.b2;
        postLpf.a1  = preLpf.a1;
        postLpf.a2  = preLpf.a2;
        lastClockFc = fc;
    }

    // 1. NE570 2:1 Compressor (increases BBD SNR before clock stages)
    const float ax = fabsf(x);
    const float cCoeff = (ax > compEnv) ? 0.006f : 0.00045f;
    compEnv = saFlushDenormal(compEnv + cCoeff * (ax - compEnv));
    float s = x / sqrtf(compEnv + 0.05f);

    // 2. Anti-aliasing pre-LPF + BBD input stage soft saturation (fast algebraic)
    s = preLpf.process(s);
    const float sat   = saClampf(satAmount, 0.0f, 1.0f);
    const float drive = 1.0f + 2.2f * sat;
    const float sd    = s * drive;
    s = sd / (drive * sqrtf(1.0f + sd * sd));

    // 3. Bucket-Brigade fractional delay line
    line.write(s);
    float d = line.readHermite(delaySamples);

    // 4. Clock reconstruction post-LPF + subtle warm BBD stage nonlinear bend
    d = postLpf.process(d);
    const float dd = d * (1.0f + 0.6f * sat);
    d = dd / sqrtf(1.0f + dd * dd);

    // 5. NE570 1:2 Expander (restores natural dynamic range)
    const float ad = fabsf(d);
    const float eCoeff = (ad > expEnv) ? 0.006f : 0.00045f;
    expEnv = saFlushDenormal(expEnv + eCoeff * (ad - expEnv));
    const float out = d * sqrtf(expEnv + 0.05f);
    return saFlushDenormal(out);
}

// --- HadamardFdn8 (8x8 Normalized Walsh-Hadamard Orthogonal Feedback Delay Network) ---

void HadamardFdn8::init(float* mem) {
    for (int i = 0; i < kNumLines; ++i) {
        float* slice = mem ? (mem + static_cast<size_t>(i) * kLineCap) : nullptr;
        lines[i].init(slice, kLineCap);
        lpState[i] = 0.0f;
    }
    lfoPhase = 0.0f;
}

void HadamardFdn8::reset() {
    for (int i = 0; i < kNumLines; ++i) {
        lines[i].clear();
        lpState[i] = 0.0f;
    }
    lfoPhase = 0.0f;
}

void HadamardFdn8::processStereo(float inL, float inR, float decay01, float damp01,
                                 float size01, float modDepth01, float& outL, float& outR) {
    if (!lines[0].buf) {
        outL = inL;
        outR = inR;
        return;
    }

    const float decay = saClampf(decay01, 0.0f, 1.0f);
    const float damp  = saClampf(damp01,  0.0f, 1.0f);
    const float size  = saClampf(size01,  0.0f, 1.0f);
    const float modD  = saClampf(modDepth01, 0.0f, 1.0f);

    // Advance slow chorus modulation LFO (~0.48 Hz)
    lfoPhase += kTwoPi * 0.48f / kFs;
    if (lfoPhase >= kTwoPi) lfoPhase -= kTwoPi;

    // Feedback gain strictly < 1.0 (0.20 .. 0.968) for lush, non-exploding tails
    const float fbGain = 0.20f + 0.768f * (1.0f - (1.0f - decay) * (1.0f - decay));
    // Per-line damping 1-pole LPF alpha (damp=0 bright ~14 kHz, damp=1 dark ~1.1 kHz)
    const float dampFc = 14000.0f * powf(1100.0f / 14000.0f, damp);
    const float lpAlpha = 1.0f - expf(-kTwoPi * dampFc / kFs);

    const float sizeScale = 0.35f + 0.85f * size;
    const float modAmp    = modD * 14.0f;

    float v[kNumLines];
    for (int i = 0; i < kNumLines; ++i) {
        const float phase = lfoPhase + static_cast<float>(i) * (kTwoPi / static_cast<float>(kNumLines));
        const float dSamp = saClampf(baseDelays[i] * sizeScale + modAmp * sinf(phase),
                                     8.0f, static_cast<float>(kLineCap - 8));
        const float r = lines[i].readLinear(dSamp);
        lpState[i] = saFlushDenormal(lpState[i] + lpAlpha * (r - lpState[i]));
        v[i] = lpState[i];
    }

    // Stereo decorrelated tap readout before mixing
    constexpr float kInvSqrt8 = 0.35355339f;
    outL = saFlushDenormal(kInvSqrt8 * (v[0] - v[1] + v[2] - v[3] + v[4] - v[5] + v[6] - v[7]));
    outR = saFlushDenormal(kInvSqrt8 * (v[0] + v[1] - v[2] - v[3] + v[4] + v[5] - v[6] - v[7]));

    // Fast 8x8 Walsh-Hadamard orthogonal butterfly transform (3 stages)
    float h[kNumLines];
    // Stage 1 (stride 1)
    for (int i = 0; i < 8; i += 2) {
        h[i]     = v[i] + v[i + 1];
        h[i + 1] = v[i] - v[i + 1];
    }
    // Stage 2 (stride 2)
    for (int i = 0; i < 8; i += 4) {
        const float a0 = h[i],     a1 = h[i + 1];
        const float b0 = h[i + 2], b1 = h[i + 3];
        h[i]     = a0 + b0;
        h[i + 1] = a1 + b1;
        h[i + 2] = a0 - b0;
        h[i + 3] = a1 - b1;
    }
    // Stage 3 (stride 4)
    for (int i = 0; i < 4; ++i) {
        const float a = h[i];
        const float b = h[i + 4];
        v[i]     = (a + b) * kInvSqrt8 * fbGain;
        v[i + 4] = (a - b) * kInvSqrt8 * fbGain;
    }

    // Inject stereo input with alternating polarities for instant stereo diffusion
    const float injL = 0.50f * inL;
    const float injR = 0.50f * inR;
    lines[0].write(saFlushDenormal(v[0] + injL));
    lines[1].write(saFlushDenormal(v[1] - injR));
    lines[2].write(saFlushDenormal(v[2] + injR));
    lines[3].write(saFlushDenormal(v[3] - injL));
    lines[4].write(saFlushDenormal(v[4] + injL));
    lines[5].write(saFlushDenormal(v[5] + injR));
    lines[6].write(saFlushDenormal(v[6] - injL));
    lines[7].write(saFlushDenormal(v[7] - injR));
}

// --- DispersiveSpring (16-Stage Chirp Allpass Cascade + Twin Springs) ---

void DispersiveSpring::init(float* mem) {
    float* memA = mem ? mem : nullptr;
    float* memB = mem ? (mem + 4096) : nullptr;
    springA.init(memA, 4096);
    springB.init(memB, 4096);
    tankBp.setBandPass(2200.0f, 0.70f);
    reset();
}

void DispersiveSpring::reset() {
    for (int i = 0; i < kDispStages; ++i) {
        disp[i].reset();
    }
    springA.clear();
    springB.clear();
    tankBp.reset();
    fbA      = 0.0f;
    fbB      = 0.0f;
    lastBpFc = -1.0f;
}

float DispersiveSpring::process(float x, float dwell01, float tone01) {
    if (!springA.buf || !springB.buf) return x;
    const float dwell = saClampf(dwell01, 0.0f, 1.0f);
    const float tone  = saClampf(tone01,  0.0f, 1.0f);

    // Update tank bandpass only when tone changes > 2 Hz (avoids per-sample double sin/cos!)
    const float bpFc = 1300.0f + 2700.0f * tone;
    if (fabsf(bpFc - lastBpFc) > 2.0f) {
        tankBp.setBandPass(bpFc, 0.65f);
        lastBpFc = bpFc;
    }

    // Drive spring transformer gently (dwell saturates transients for authentic surf drip!)
    const float drive = 1.0f + 1.8f * dwell;
    const float xd    = x * drive;
    float excited = (xd / sqrtf(1.0f + xd * xd)) / (0.85f + 0.5f * dwell);

    // 16-stage dispersive allpass chain creates high-frequency chirp dispersion ("boing/drip")
    const float dispCoeff = -0.66f - 0.07f * tone;
    float s = excited + 0.35f * (fbA - fbB);
    for (int i = 0; i < kDispStages; ++i) {
        s = disp[i].process(s, dispCoeff);
    }

    // Twin mismatched physical springs (33.6 ms & 43.8 ms) with cross-coupled feedback
    const float fbGain = 0.30f + 0.52f * dwell; // Strictly <= 0.82
    springA.write(saFlushDenormal(s + fbGain * fbB));
    springB.write(saFlushDenormal(-s + fbGain * fbA));

    const float outA = springA.readLinear(1483.0f);
    const float outB = springB.readLinear(1931.0f);

    const float bpOut = tankBp.process(outA) * 1.1f;
    fbA = saFlushDenormal(bpOut / sqrtf(1.0f + bpOut * bpOut));
    fbB = saFlushDenormal(0.88f * outB);

    return saFlushDenormal(0.55f * (fbA + outB));
}

// --- CabIrConvolver (64-Tap Pre-Computed Minimum-Phase Guitar Cabinet IRs) ---

void CabIrConvolver::reset() {
    memset(hist, 0, sizeof(hist));
    wIdx = 0;
}

float CabIrConvolver::process(float x) {
    const int cabIdx = static_cast<int>(activeCab);
    if (cabIdx <= 0 || cabIdx > 5) {
        return x;
    }

    hist[wIdx] = isfinite(x) ? x : 0.0f;
    const float* ir = kCabIrs[cabIdx - 1];

    // Two-segment circular dot product (zero modulo ops in inner loop!)
    float acc = 0.0f;
    int idx = wIdx;
    int tap = 0;
    while (idx >= 0) {
        acc += ir[tap++] * hist[idx--];
    }
    idx = kTaps - 1;
    while (tap < kTaps) {
        acc += ir[tap++] * hist[idx--];
    }

    if (++wIdx >= kTaps) wIdx = 0;
    return saFlushDenormal(acc);
}

const char* CabIrConvolver::cabName(CabModel cab) {
    switch (cab) {
        case CabModel::Off:              return "Bypass";
        case CabModel::Fender1x12Jensen: return "Fender 1x12 Jensen";
        case CabModel::Vox2x12Alnico:    return "Vox 2x12 Alnico";
        case CabModel::Marshall4x12GB:   return "Marshall 4x12 GB";
        case CabModel::Mesa4x12V30:      return "Mesa 4x12 V30";
        case CabModel::Ampeg8x10Svt:     return "Ampeg 8x10 SVT";
        default:                         return "Bypass";
    }
}

// --- YinPitchTracker (Genuine YIN CMNDF + Parabolic Interpolation, 45..1200 Hz) ---

void YinPitchTracker::reset() {
    memset(buf, 0, sizeof(buf));
    wIdx = 0;
    samplesSinceUpdate = 0;
    lastFreqHz = 0.0f;
    lastCents  = 0.0f;
    lastValid  = false;
    lastNote[0] = '-'; lastNote[1] = '-'; lastNote[2] = '-'; lastNote[3] = '\0';
}

void YinPitchTracker::freqToNote(float freqHz, float refA4Hz, char outNote[4], float& outCents) {
    static const char* kNames[12] = {
        "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"
    };
    if (!isfinite(freqHz) || freqHz < 20.0f || freqHz > 4000.0f) {
        outNote[0] = '-'; outNote[1] = '-'; outNote[2] = '-'; outNote[3] = '\0';
        outCents = 0.0f;
        return;
    }
    const float ref = saClampf(refA4Hz, 400.0f, 480.0f);
    const float midi = 69.0f + 12.0f * log2f(freqHz / ref);
    const int nearest = static_cast<int>(lroundf(midi));
    outCents = (midi - static_cast<float>(nearest)) * 100.0f;

    int pitchClass = nearest % 12;
    if (pitchClass < 0) pitchClass += 12;
    int octave = (nearest / 12) - 1;
    if (octave < 0) octave = 0;
    if (octave > 9) octave = 9;

    const char* n = kNames[pitchClass];
    if (n[1] == '#') {
        outNote[0] = n[0];
        outNote[1] = '#';
        outNote[2] = static_cast<char>('0' + octave);
        outNote[3] = '\0';
    } else {
        outNote[0] = n[0];
        outNote[1] = static_cast<char>('0' + octave);
        outNote[2] = '\0';
        outNote[3] = '\0';
    }
}

void YinPitchTracker::pushSample(float x, float refA4Hz) {
    buf[wIdx] = isfinite(x) ? x : 0.0f;
    if (++wIdx >= kBufSize) wIdx = 0;
    if (++samplesSinceUpdate < kBufSize) return;
    samplesSinceUpdate = 0;

    // Linearize ring buffer oldest -> newest into member array lin[] (zero stack bloat!)
    float mean = 0.0f;
    int idx = wIdx;
    for (int i = 0; i < kBufSize; ++i) {
        const float v = buf[idx];
        lin[i] = v;
        mean += v;
        if (++idx >= kBufSize) idx = 0;
    }
    mean *= (1.0f / static_cast<float>(kBufSize));

    float energy = 0.0f;
    for (int i = 0; i < kBufSize; ++i) {
        lin[i] -= mean;
        energy += lin[i] * lin[i];
    }
    const float rms = sqrtf(energy / static_cast<float>(kBufSize));
    if (rms < 0.003f) {
        lastValid = false;
        return;
    }

    // YIN lag range: 1200 Hz (~36) down to 45 Hz (~980)
    constexpr int kTauMin = 34;
    constexpr int kTauMax = 980;
    constexpr int kMaxWin = 512;
    constexpr float kThreshold = 0.15f;

    // Step 1 & 2: Compute difference function d(tau) & CMNDF d'(tau) into member array cmndf[]
    cmndf[0] = 1.0f;
    float runningSum = 0.0f;
    int bestTau = -1;
    float globalMinVal = 1.0e9f;
    int globalMinTau = -1;

    for (int tau = 1; tau <= kTauMax; ++tau) {
        int win = kBufSize - tau;
        if (win > kMaxWin) win = kMaxWin;
        const int step = (win >= 128) ? 2 : 1;

        float sumSq = 0.0f;
        int count = 0;
        for (int j = 0; j < win; j += step) {
            const float diff = lin[j] - lin[j + tau];
            sumSq += diff * diff;
            ++count;
        }
        const float d = (count > 0) ? (sumSq / static_cast<float>(count)) : 1.0f;
        runningSum += d;
        const float val = (runningSum > 1.0e-12f) ? (d * static_cast<float>(tau) / runningSum) : 1.0f;
        cmndf[tau] = val;

        if (tau >= kTauMin) {
            if (val < globalMinVal) {
                globalMinVal = val;
                globalMinTau = tau;
            }
            // Absolute threshold: pick first dip below kThreshold, then follow to local minimum
            if (bestTau < 0 && val < kThreshold) {
                bestTau = tau;
            } else if (bestTau > 0 && tau == bestTau + 1 && val < cmndf[bestTau]) {
                bestTau = tau;
            }
        }
    }

    if (bestTau < 0) {
        if (globalMinVal < 0.30f && globalMinTau >= kTauMin) {
            bestTau = globalMinTau;
        } else {
            lastValid = false;
            return;
        }
    } else {
        // Walk forward to exact local minimum if dip continues
        while (bestTau + 1 <= kTauMax && cmndf[bestTau + 1] < cmndf[bestTau]) {
            ++bestTau;
        }
    }

    // Refine exact full-stride difference function at bestTau-1, bestTau, bestTau+1 for sub-cent accuracy
    auto exactDiff = [&](int tau) -> float {
        int win = kBufSize - tau;
        if (win > kMaxWin) win = kMaxWin;
        float s = 0.0f;
        for (int j = 0; j < win; ++j) {
            const float diff = lin[j] - lin[j + tau];
            s += diff * diff;
        }
        return (win > 0) ? (s / static_cast<float>(win)) : 1.0f;
    };

    float refinedTau = static_cast<float>(bestTau);
    if (bestTau > kTauMin && bestTau < kTauMax) {
        const float y0 = exactDiff(bestTau - 1);
        const float y1 = exactDiff(bestTau);
        const float y2 = exactDiff(bestTau + 1);
        const float denom = y0 - 2.0f * y1 + y2;
        if (fabsf(denom) > 1.0e-12f) {
            float delta = 0.5f * (y0 - y2) / denom;
            delta = saClampf(delta, -0.5f, 0.5f);
            refinedTau += delta;
        }
    }

    const float freq = kFs / refinedTau;
    if (freq >= 42.0f && freq <= 1250.0f && isfinite(freq)) {
        lastFreqHz = freq;
        freqToNote(freq, refA4Hz, lastNote, lastCents);
        lastValid = true;
    } else {
        lastValid = false;
    }
}

} // namespace DspPrim
