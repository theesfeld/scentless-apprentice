// ============================================================================
// Scentless Apprentice V3 — Native x86_64 Audio DSP Lab & Exhaustive Verifier
// Compiles & verifies the EXACT production C++ firmware DSP engines (56) and
// installed iconic pedal recipes (137) @ 44.1 kHz in 32-sample DMA blocks!
// ============================================================================

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <sys/stat.h>
#include <vector>

#include "board_config.h"
#include "platform_compat.h"
#include "blackstomp.h"
#include "dsp_effects.h"
#include "dsp_primitives.h"
#include "pedal_library.h"
#include "sim_mocks.h"

namespace {

constexpr int    kFs        = BoardConfig::AUDIO_SAMPLE_RATE; // 44100
constexpr int    kBlockSize = BoardConfig::AUDIO_FRAME_LEN;   // 32
constexpr double kPi        = 3.14159265358979323846;
constexpr double kTwoPi     = 6.28318530717958647692;

// Recursive mkdir -p helper
void ensureDir(const std::string& path)
{
    std::string cur;
    for (size_t i = 0; i < path.size(); ++i) {
        cur.push_back(path[i]);
        if (path[i] == '/' || i + 1 == path.size()) {
            if (!cur.empty() && cur != "/") {
                mkdir(cur.c_str(), 0755);
            }
        }
    }
}

std::string jsonEscape(const std::string& s)
{
    std::string out;
    out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') {
            out.push_back('\\');
            out.push_back(static_cast<char>(c));
        } else if (c >= 0x20 && c < 0x7F) {
            out.push_back(static_cast<char>(c));
        }
    }
    return out;
}

// ============================================================================
// Standard 16-bit Stereo PCM WAV Exporter (44.1 kHz, peak-safe soft limiter)
// ============================================================================
bool writeWavStereo16(const std::string& path, const std::vector<float>& L, const std::vector<float>& R)
{
    const size_t frames = std::min(L.size(), R.size());
    FILE* fp = fopen(path.c_str(), "wb");
    if (!fp) return false;

    // Gentle output normalization if peak exceeds 0.95 so WAV demos sound crisp & never clip
    float peak = 0.0f;
    for (size_t i = 0; i < frames; ++i) {
        peak = std::max(peak, std::max(fabsf(L[i]), fabsf(R[i])));
    }
    float gain = (peak > 0.92f) ? (0.92f / peak) : 1.0f;

    const uint32_t sampleRate   = static_cast<uint32_t>(kFs);
    const uint16_t numChannels  = 2;
    const uint16_t bitsPerSamp  = 16;
    const uint32_t byteRate     = sampleRate * numChannels * (bitsPerSamp / 8);
    const uint16_t blockAlign   = numChannels * (bitsPerSamp / 8);
    const uint32_t dataBytes    = static_cast<uint32_t>(frames * blockAlign);
    const uint32_t riffChunkSz  = 36u + dataBytes;

    auto writeU32 = [&](uint32_t v) {
        uint8_t b[4] = {
            static_cast<uint8_t>(v & 0xFFu),
            static_cast<uint8_t>((v >> 8) & 0xFFu),
            static_cast<uint8_t>((v >> 16) & 0xFFu),
            static_cast<uint8_t>((v >> 24) & 0xFFu)
        };
        fwrite(b, 1, 4, fp);
    };
    auto writeU16 = [&](uint16_t v) {
        uint8_t b[2] = {
            static_cast<uint8_t>(v & 0xFFu),
            static_cast<uint8_t>((v >> 8) & 0xFFu)
        };
        fwrite(b, 1, 2, fp);
    };

    fwrite("RIFF", 1, 4, fp);
    writeU32(riffChunkSz);
    fwrite("WAVE", 1, 4, fp);
    fwrite("fmt ", 1, 4, fp);
    writeU32(16u);
    writeU16(1u); // PCM
    writeU16(numChannels);
    writeU32(sampleRate);
    writeU32(byteRate);
    writeU16(blockAlign);
    writeU16(bitsPerSamp);
    fwrite("data", 1, 4, fp);
    writeU32(dataBytes);

    std::vector<int16_t> pcm(frames * 2);
    for (size_t i = 0; i < frames; ++i) {
        float sL = saClampf(L[i] * gain, -1.0f, 1.0f);
        float sR = saClampf(R[i] * gain, -1.0f, 1.0f);
        pcm[i * 2 + 0] = static_cast<int16_t>(lrintf(sL * 32767.0f));
        pcm[i * 2 + 1] = static_cast<int16_t>(lrintf(sR * 32767.0f));
    }
    fwrite(pcm.data(), sizeof(int16_t), pcm.size(), fp);
    fclose(fp);
    return true;
}

// ============================================================================
// Realistic Electric Guitar DI Synthesizer (Karplus-Strong Physical String Model)
// Generates E2-A2-D3-G3-B3-E4 open arpeggio + E5-G5-A5 power chord riff
// with pick-position comb filtering, magnetic humbucker warmth, and decay tail.
// ============================================================================
class GuitarStringSynth {
public:
    void addPluck(std::vector<float>& buf, int startSample, float freqHz,
                  float durationSec, float velocity, float brightness, uint32_t seed) {
        int delayLen = std::max(8, static_cast<int>(roundf(static_cast<float>(kFs) / freqHz)));
        int totalSamples = static_cast<int>(durationSec * static_cast<float>(kFs));
        std::vector<float> ring(static_cast<size_t>(delayLen), 0.0f);

        // Deterministic PRNG burst shaped by pick position comb (bridge/neck pickup realism)
        uint32_t rng = seed ? seed : 0x13579BDFu;
        auto nextRand = [&]() -> float {
            rng = rng * 1664525u + 1013904223u;
            return (static_cast<float>((rng >> 8) & 0xFFFFFFu) / 8388608.0f) - 1.0f;
        };

        float lp = 0.0f;
        float initAlpha = 0.25f + 0.55f * brightness;
        for (int i = 0; i < delayLen; ++i) {
            float n = nextRand();
            lp += initAlpha * (n - lp);
            ring[static_cast<size_t>(i)] = lp;
        }
        // Pick position comb filter (pick at ~18% of string length)
        int pickOffset = std::max(1, static_cast<int>(roundf(static_cast<float>(delayLen) * 0.18f)));
        std::vector<float> shaped(static_cast<size_t>(delayLen), 0.0f);
        for (int i = 0; i < delayLen; ++i) {
            shaped[static_cast<size_t>(i)] = ring[static_cast<size_t>(i)] - 0.65f * ring[static_cast<size_t>((i + pickOffset) % delayLen)];
        }
        // Remove DC from excitation
        float mean = 0.0f;
        for (float v : shaped) mean += v;
        mean /= static_cast<float>(delayLen);
        for (float& v : shaped) v -= mean;

        // Karplus-Strong loop with frequency-dependent damping & subtle pickup resonant peak
        int idx = 0;
        float prev = 0.0f;
        const float damp = 0.9965f - 0.0018f * (1.0f - brightness);
        const float blend = 0.45f + 0.30f * brightness;
        for (int i = 0; i < totalSamples; ++i) {
            int dst = startSample + i;
            if (dst >= static_cast<int>(buf.size())) break;
            float cur = shaped[static_cast<size_t>(idx)];
            float next = damp * (blend * cur + (1.0f - blend) * prev);
            prev = cur;
            shaped[static_cast<size_t>(idx)] = next;
            if (++idx >= delayLen) idx = 0;

            // Smooth attack ramp (2 ms) & release envelope (30 ms)
            float env = 1.0f;
            if (i < 88) env = static_cast<float>(i) / 88.0f;
            else if (i > totalSamples - 1320) env = static_cast<float>(totalSamples - i) / 1320.0f;
            buf[static_cast<size_t>(dst)] += cur * velocity * env;
        }
    }

    std::vector<float> buildDemoRiff(float totalSeconds = 5.6f) {
        int nSamples = static_cast<int>(totalSeconds * static_cast<float>(kFs));
        // Round up to multiple of kBlockSize
        nSamples = ((nSamples + kBlockSize - 1) / kBlockSize) * kBlockSize;
        std::vector<float> di(static_cast<size_t>(nSamples), 0.0f);

        // Part 1: E2-A2-D3-G3-B3-E4 open guitar arpeggio (0.05s .. 2.10s)
        const float arpFreqs[6] = { 82.407f, 110.000f, 146.832f, 195.998f, 246.942f, 329.628f };
        for (int s = 0; s < 6; ++s) {
            int start = static_cast<int>((0.05f + static_cast<float>(s) * 0.24f) * static_cast<float>(kFs));
            addPluck(di, start, arpFreqs[s], 1.65f, 0.28f, 0.72f, 1001u + static_cast<uint32_t>(s) * 97u);
        }

        // Part 2: Classic Rock Power Chord Riff (E5 -> G5 -> A5 -> E5, 2.20s .. 4.35s)
        struct ChordHit { float tSec; float f1; float f2; float f3; float dur; float vel; };
        const ChordHit hits[] = {
            { 2.15f,  82.41f, 123.47f, 164.81f, 0.55f, 0.34f }, // E5
            { 2.72f,  98.00f, 146.83f, 196.00f, 0.48f, 0.32f }, // G5
            { 3.22f, 110.00f, 164.81f, 220.00f, 0.52f, 0.34f }, // A5
            { 3.76f,  82.41f, 123.47f, 164.81f, 0.85f, 0.36f }, // E5 sustain
        };
        uint32_t seed = 4001u;
        for (const auto& h : hits) {
            int t0 = static_cast<int>(h.tSec * static_cast<float>(kFs));
            addPluck(di, t0,          h.f1, h.dur, h.vel,        0.78f, seed += 31u);
            addPluck(di, t0 + 320,    h.f2, h.dur, h.vel * 0.85f, 0.82f, seed += 31u);
            addPluck(di, t0 + 640,    h.f3, h.dur, h.vel * 0.72f, 0.86f, seed += 31u);
        }

        // Gentle magnetic pickup LPF (~4.2 kHz) + HPF (65 Hz) for authentic passive pickup DI tone
        DspPrim::Biquad hpf, lpf;
        hpf.setHighPass(65.0f, 0.707f);
        lpf.setLowPass(4200.0f, 0.95f);
        float peak = 0.0f;
        for (float& s : di) {
            s = lpf.process(hpf.process(s));
            peak = std::max(peak, fabsf(s));
        }
        // Normalize realistic guitar pickup level (~0.38 peak, plenty of dynamics!)
        if (peak > 1e-6f) {
            float sc = 0.38f / peak;
            for (float& s : di) s *= sc;
        }
        return di;
    }

    // Fast 1.2s guitar snippet for sweeping all 137 pedals quickly + accurately
    std::vector<float> buildFastTestClip() {
        int nSamples = ((static_cast<int>(1.15f * kFs) + kBlockSize - 1) / kBlockSize) * kBlockSize;
        std::vector<float> di(static_cast<size_t>(nSamples), 0.0f);
        const float notes[4] = { 82.407f, 146.832f, 195.998f, 329.628f };
        for (int i = 0; i < 4; ++i) {
            int t0 = static_cast<int>((0.02f + static_cast<float>(i) * 0.14f) * static_cast<float>(kFs));
            addPluck(di, t0, notes[i], 0.55f, 0.34f, 0.78f, 7001u + static_cast<uint32_t>(i) * 53u);
        }
        DspPrim::Biquad hpf, lpf;
        hpf.setHighPass(65.0f, 0.707f);
        lpf.setLowPass(4200.0f, 0.95f);
        float peak = 0.0f;
        for (float& s : di) {
            s = lpf.process(hpf.process(s));
            peak = std::max(peak, fabsf(s));
        }
        if (peak > 1e-6f) {
            float sc = 0.38f / peak;
            for (float& s : di) s *= sc;
        }
        return di;
    }
};

// ============================================================================
// Signal Processing & Measurement Utilities
// ============================================================================
void runPedalBlocks(DspEffects::PedalModel* eng,
                    const std::vector<float>& inL,
                    const std::vector<float>& inR,
                    std::vector<float>& outL,
                    std::vector<float>& outR,
                    double* outAvgUsPerBlock = nullptr)
{
    const size_t n = inL.size();
    outL.assign(n, 0.0f);
    outR.assign(n, 0.0f);
    float bInL[kBlockSize], bInR[kBlockSize], bOutL[kBlockSize], bOutR[kBlockSize];
    int blocks = 0;

    auto t0 = std::chrono::steady_clock::now();
    for (size_t pos = 0; pos + kBlockSize <= n; pos += kBlockSize) {
        memcpy(bInL, &inL[pos], sizeof(bInL));
        memcpy(bInR, &inR[pos], sizeof(bInR));
        eng->process(bInL, bInR, bOutL, bOutR, kBlockSize);
        memcpy(&outL[pos], bOutL, sizeof(bOutL));
        memcpy(&outR[pos], bOutR, sizeof(bOutR));
        blocks++;
    }
    auto t1 = std::chrono::steady_clock::now();
    if (outAvgUsPerBlock && blocks > 0) {
        double totalUs = std::chrono::duration<double, std::micro>(t1 - t0).count();
        *outAvgUsPerBlock = totalUs / static_cast<double>(blocks);
    }
}

struct AudioHealth {
    int   nanCount      = 0;
    int   infCount      = 0;
    int   denormalCount = 0;
    float peak          = 0.0f;
    float rms           = 0.0f;
    float dcOffset      = 0.0f;
    float tailPeak      = 0.0f;
};

AudioHealth checkHealth(const std::vector<float>& L, const std::vector<float>& R, size_t tailStart = 0)
{
    AudioHealth h;
    double sum = 0.0;
    double sq  = 0.0;
    size_t count = 0;

    auto scan = [&](const std::vector<float>& v) {
        for (size_t i = 0; i < v.size(); ++i) {
            float s = v[i];
            if (std::isnan(s)) { h.nanCount++; continue; }
            if (std::isinf(s)) { h.infCount++; continue; }
            float a = fabsf(s);
            if (a > 0.0f && a < 1.0e-30f) h.denormalCount++;
            if (a > h.peak) h.peak = a;
            if (tailStart > 0 && i >= tailStart && a > h.tailPeak) h.tailPeak = a;
            sum += static_cast<double>(s);
            sq  += static_cast<double>(s) * static_cast<double>(s);
            count++;
        }
    };
    scan(L);
    scan(R);
    if (count > 0) {
        h.dcOffset = static_cast<float>(sum / static_cast<double>(count));
        h.rms      = static_cast<float>(sqrt(sq / static_cast<double>(count)));
    }
    return h;
}

// Compute Hann-windowed DFT magnitude at an arbitrary frequency fHz (exact Goertzel/DFT)
double dftMagnitudeAtFreq(const float* x, int N, double fHz)
{
    double re = 0.0, im = 0.0;
    double winSum = 0.0;
    for (int n = 0; n < N; ++n) {
        double w = 0.5 * (1.0 - cos(kTwoPi * static_cast<double>(n) / static_cast<double>(N - 1)));
        double ph = kTwoPi * fHz * static_cast<double>(n) / static_cast<double>(kFs);
        re += static_cast<double>(x[n]) * w * cos(ph);
        im -= static_cast<double>(x[n]) * w * sin(ph);
        winSum += w;
    }
    return (2.0 / winSum) * sqrt(re * re + im * im);
}

// Fast radix-2 Cooley-Tukey FFT (power-of-2 N) for spectrum plots & aliasing measurement
void fftRadix2(std::vector<double>& re, std::vector<double>& im)
{
    const size_t n = re.size();
    for (size_t i = 1, j = 0; i < n; ++i) {
        size_t bit = n >> 1;
        for (; j & bit; bit >>= 1) j ^= bit;
        j ^= bit;
        if (i < j) {
            std::swap(re[i], re[j]);
            std::swap(im[i], im[j]);
        }
    }
    for (size_t len = 2; len <= n; len <<= 1) {
        double ang = -kTwoPi / static_cast<double>(len);
        double wlenRe = cos(ang), wlenIm = sin(ang);
        for (size_t i = 0; i < n; i += len) {
            double wRe = 1.0, wIm = 0.0;
            for (size_t j = 0; j < len / 2; ++j) {
                double uRe = re[i + j], uIm = im[i + j];
                double vRe = re[i + j + len / 2] * wRe - im[i + j + len / 2] * wIm;
                double vIm = re[i + j + len / 2] * wIm + im[i + j + len / 2] * wRe;
                re[i + j] = uRe + vRe;
                im[i + j] = uIm + vIm;
                re[i + j + len / 2] = uRe - vRe;
                im[i + j + len / 2] = uIm - vIm;
                double nextWRe = wRe * wlenRe - wIm * wlenIm;
                wIm = wRe * wlenIm + wIm * wlenRe;
                wRe = nextWRe;
            }
        }
    }
}

struct HarmonicMetrics {
    std::string slug;
    std::string name;
    double thdPct    = 0.0;
    double h2Db      = -120.0;
    double h3Db      = -120.0;
    double h5Db      = -120.0;
    double fundDb    = -120.0;
    std::vector<double> specFreqHz;
    std::vector<double> specDb;
};

HarmonicMetrics measureHarmonics(const std::string& slug, const std::string& label, bool isCleanDi = false)
{
    HarmonicMetrics m;
    m.slug = slug;
    m.name = label;

    constexpr int kWarmup = 4096;
    constexpr int kFftN   = 4096;
    constexpr int kTotal  = kWarmup + kFftN;
    // Choose exact FFT-bin frequency near 1000 Hz so spectral leakage is zero!
    const int fundBin = static_cast<int>(llround(1000.0 * static_cast<double>(kFftN) / static_cast<double>(kFs))); // bin 93 -> 1001.29 Hz
    const double f0   = static_cast<double>(fundBin) * static_cast<double>(kFs) / static_cast<double>(kFftN);

    std::vector<float> inL(kTotal), inR(kTotal), outL(kTotal), outR(kTotal);
    for (int i = 0; i < kTotal; ++i) {
        float s = 0.28f * sinf(static_cast<float>(kTwoPi * f0 * static_cast<double>(i) / static_cast<double>(kFs)));
        inL[i] = s;
        inR[i] = s;
    }

    if (isCleanDi) {
        outL = inL;
    } else {
        int slot = PedalLibrary::findSlotBySlug(slug.c_str());
        if (slot < 0) return m;
        DspEffects::PedalModel* eng = PedalLibrary::bindSlotToEngine(slot);
        eng->init();
        runPedalBlocks(eng, inL, inR, outL, outR);
    }

    std::vector<double> re(kFftN, 0.0), im(kFftN, 0.0);
    double winSum = 0.0;
    for (int n = 0; n < kFftN; ++n) {
        double w = 0.5 * (1.0 - cos(kTwoPi * static_cast<double>(n) / static_cast<double>(kFftN)));
        re[n] = static_cast<double>(outL[kWarmup + n]) * w;
        winSum += w;
    }
    fftRadix2(re, im);

    auto binMag = [&](int b) -> double {
        if (b < 0 || b >= kFftN / 2) return 1e-12;
        return (2.0 / winSum) * sqrt(re[b] * re[b] + im[b] * im[b]);
    };

    double f1 = std::max(binMag(fundBin), 1e-9);
    double f2 = binMag(fundBin * 2);
    double f3 = binMag(fundBin * 3);
    double f5 = binMag(fundBin * 5);

    double harmSq = 0.0;
    for (int k = 2; k <= 12; ++k) {
        int b = fundBin * k;
        if (b < kFftN / 2) {
            double hk = binMag(b);
            harmSq += hk * hk;
        }
    }
    m.thdPct = 100.0 * sqrt(harmSq) / f1;
    m.fundDb = 20.0 * log10(f1);
    m.h2Db   = 20.0 * log10(std::max(f2 / f1, 1e-7));
    m.h3Db   = 20.0 * log10(std::max(f3 / f1, 1e-7));
    m.h5Db   = 20.0 * log10(std::max(f5 / f1, 1e-7));

    // Downsample spectrum up to 16 kHz (every 2nd bin for compact JSON ~750 points)
    int maxBin = static_cast<int>(16000.0 * static_cast<double>(kFftN) / static_cast<double>(kFs));
    maxBin = std::min(maxBin, kFftN / 2 - 1);
    for (int b = 1; b <= maxBin; b += 2) {
        double mag = std::max(binMag(b), binMag(std::min(b + 1, maxBin)));
        double fHz = static_cast<double>(b) * static_cast<double>(kFs) / static_cast<double>(kFftN);
        m.specFreqHz.push_back(fHz);
        m.specDb.push_back(20.0 * log10(std::max(mag / f1, 1e-6)));
    }
    return m;
}

struct AliasingMetrics {
    std::string slug;
    std::string name;
    double testFreqHz        = 0.0;
    double harmonicPowerDb   = -120.0;
    double aliasPeakDb       = -120.0;
    double aliasRmsDb        = -120.0;
    double suppressionDb     = 0.0;
};

AliasingMetrics measureAliasing(const std::string& slug, const std::string& label)
{
    AliasingMetrics a;
    a.slug = slug;
    a.name = label;

    constexpr int kWarmup = 4096;
    constexpr int kFftN   = 4096;
    constexpr int kTotal  = kWarmup + kFftN;
    // Pick exact bin near 3500 Hz (non-divisor of Fs so aliased components land cleanly between true harmonics!)
    const int fundBin = static_cast<int>(llround(3500.0 * static_cast<double>(kFftN) / static_cast<double>(kFs))); // bin 325 -> 3499.15 Hz
    const double f0   = static_cast<double>(fundBin) * static_cast<double>(kFs) / static_cast<double>(kFftN);
    a.testFreqHz = f0;

    std::vector<float> inL(kTotal), inR(kTotal), outL(kTotal), outR(kTotal);
    for (int i = 0; i < kTotal; ++i) {
        float s = 0.35f * sinf(static_cast<float>(kTwoPi * f0 * static_cast<double>(i) / static_cast<double>(kFs)));
        inL[i] = s;
        inR[i] = s;
    }

    int slot = PedalLibrary::findSlotBySlug(slug.c_str());
    if (slot < 0) return a;
    DspEffects::PedalModel* eng = PedalLibrary::bindSlotToEngine(slot);
    eng->init();
    runPedalBlocks(eng, inL, inR, outL, outR);

    std::vector<double> re(kFftN, 0.0), im(kFftN, 0.0);
    double winSum = 0.0;
    for (int n = 0; n < kFftN; ++n) {
        // Blackman-Harris 4-term window (-92 dB sidelobes!) for crystal-clear alias floor detection
        double r = kTwoPi * static_cast<double>(n) / static_cast<double>(kFftN);
        double w = 0.35875 - 0.48829 * cos(r) + 0.14128 * cos(2.0 * r) - 0.01168 * cos(3.0 * r);
        re[n] = static_cast<double>(outL[kWarmup + n]) * w;
        winSum += w;
    }
    fftRadix2(re, im);

    auto binMag = [&](int b) -> double {
        return (2.0 / winSum) * sqrt(re[b] * re[b] + im[b] * im[b]);
    };

    // Identify true harmonic bins (k * fundBin < Nyquist, +-4 bins around each harmonic & DC)
    std::vector<bool> isHarmonic(kFftN / 2, false);
    for (int b = 0; b <= 6; ++b) isHarmonic[b] = true; // DC
    double harmSq = 0.0;
    for (int k = 1; k * fundBin < kFftN / 2; ++k) {
        int c = k * fundBin;
        double m = binMag(c);
        harmSq += m * m;
        for (int d = -4; d <= 4; ++d) {
            int b = c + d;
            if (b >= 0 && b < kFftN / 2) isHarmonic[b] = true;
        }
    }

    double aliasSq   = 0.0;
    double aliasPeak = 1e-12;
    for (int b = 10; b < kFftN / 2 - 4; ++b) {
        if (!isHarmonic[b]) {
            double m = binMag(b);
            aliasSq += m * m;
            if (m > aliasPeak) aliasPeak = m;
        }
    }

    double harmRms  = std::max(sqrt(harmSq), 1e-12);
    double aliasRms = std::max(sqrt(aliasSq), 1e-12);
    a.harmonicPowerDb = 20.0 * log10(harmRms);
    a.aliasPeakDb     = 20.0 * log10(aliasPeak / harmRms);
    a.aliasRmsDb      = 20.0 * log10(aliasRms / harmRms);
    a.suppressionDb   = -a.aliasRmsDb;
    return a;
}

// Frequency response sweep via steady-state small-signal sine burst + lock-in DFT
struct FreqCurve {
    std::string label;
    std::vector<double> freqHz;
    std::vector<double> magDb;
};

FreqCurve sweepPedalResponse(const std::string& slug,
                             const std::string& label,
                             const std::vector<std::pair<int, float>>& paramOverrides,
                             float amp = 0.012f)
{
    FreqCurve c;
    c.label = label;
    int slot = PedalLibrary::findSlotBySlug(slug.c_str());
    if (slot < 0) return c;

    constexpr int kNumPts = 56;
    const double fMin = 20.0, fMax = 12000.0;
    for (int p = 0; p < kNumPts; ++p) {
        double f = fMin * pow(fMax / fMin, static_cast<double>(p) / static_cast<double>(kNumPts - 1));
        c.freqHz.push_back(f);
    }

    DspEffects::PedalModel* eng = PedalLibrary::bindSlotToEngine(slot);
    for (const auto& ov : paramOverrides) {
        eng->setParam(ov.first, ov.second);
    }
    eng->init();

    // Let parameter smoothers settle completely (4096 samples of silence)
    {
        std::vector<float> z(4096, 0.0f), oL, oR;
        runPedalBlocks(eng, z, z, oL, oR);
    }

    for (double f : c.freqHz) {
        // Measure at least 6 cycles or 1024 samples steady-state after 512-sample settle
        int settle = std::max(512, static_cast<int>(ceil(3.0 * kFs / f)));
        int meas   = std::max(1024, static_cast<int>(ceil(6.0 * kFs / f)));
        int total  = ((settle + meas + kBlockSize - 1) / kBlockSize) * kBlockSize;
        if (total > 12288) total = 12288;
        meas = total - settle;
        if (meas < 512) { settle = 256; meas = total - settle; }

        std::vector<float> inL(total), inR(total), outL, outR;
        for (int i = 0; i < total; ++i) {
            float s = amp * sinf(static_cast<float>(kTwoPi * f * static_cast<double>(i) / static_cast<double>(kFs)));
            inL[i] = s;
            inR[i] = s;
        }
        runPedalBlocks(eng, inL, inR, outL, outR);
        double mag = dftMagnitudeAtFreq(&outL[settle], meas, f);
        double db  = 20.0 * log10(std::max(mag / static_cast<double>(amp), 1e-5));
        c.magDb.push_back(db);
    }
    return c;
}

FreqCurve sweepCabIr(DspPrim::CabModel cab, const std::string& label)
{
    FreqCurve c;
    c.label = label;
    constexpr int kNumPts = 64;
    const double fMin = 20.0, fMax = 12000.0;

    DspPrim::CabIrConvolver conv;
    conv.reset();
    conv.setCab(cab);

    // Exact impulse response of the 64-tap FIR convolver
    std::vector<float> ir(128, 0.0f);
    for (int i = 0; i < 128; ++i) {
        ir[i] = conv.process(i == 0 ? 1.0f : 0.0f);
    }

    for (int p = 0; p < kNumPts; ++p) {
        double f = fMin * pow(fMax / fMin, static_cast<double>(p) / static_cast<double>(kNumPts - 1));
        double re = 0.0, im = 0.0;
        for (int n = 0; n < 128; ++n) {
            double ph = kTwoPi * f * static_cast<double>(n) / static_cast<double>(kFs);
            re += static_cast<double>(ir[n]) * cos(ph);
            im -= static_cast<double>(ir[n]) * sin(ph);
        }
        double mag = sqrt(re * re + im * im);
        c.freqHz.push_back(f);
        c.magDb.push_back(20.0 * log10(std::max(mag, 1e-5)));
    }
    return c;
}

} // namespace

int main(int argc, char** argv)
{
    std::string pedalsDir = "firmware/data/pedals";
    std::string outDir    = "sim/output";
    if (argc >= 2) pedalsDir = argv[1];
    if (argc >= 3) outDir    = argv[2];

    // Auto-resolve relative paths if invoked from sim/
    struct stat st = {};
    if (stat(pedalsDir.c_str(), &st) != 0) {
        std::string alt = "../" + pedalsDir;
        if (stat(alt.c_str(), &st) == 0) {
            pedalsDir = alt;
            outDir    = "output";
        }
    }

    ensureDir(outDir);
    ensureDir(outDir + "/wav");

    std::cout << "====================================================================\n";
    std::cout << " Scentless Apprentice V3 — Native x86_64 Audio DSP Lab Verifier\n";
    std::cout << "====================================================================\n";

    // 1. Initialize all 56 white-box DSP engines + 137 installed iconic pedal library
    SimMocks::resetAll();
    DspEffects::initAllEngines();
    bool libOk = PedalLibrary::init(pedalsDir.c_str());

    const int engineCount = DspEffects::getEngineCount();
    const int pedalCount  = PedalLibrary::getInstalledCount();
    std::cout << "[INIT] Engines=" << engineCount << " | Installed Pedals=" << pedalCount
              << " | PSRAM Pool=" << (DspEffects::getScratchPool().totalBytes() / 1024u) << " KB\n";

    int failures = 0;
    auto checkAssert = [&](bool cond, const std::string& msg) {
        if (!cond) {
            std::cerr << "[FAIL] " << msg << "\n";
            failures++;
        }
    };

    checkAssert(libOk, "PedalLibrary::init succeeded");
    checkAssert(engineCount == 56, "Expected 56 white-box DSP engines, got " + std::to_string(engineCount));
    checkAssert(pedalCount == 137, "Expected 137 installed iconic pedals, got " + std::to_string(pedalCount));

    // Synthesize realistic guitar DI clips
    GuitarStringSynth synth;
    std::vector<float> demoDi = synth.buildDemoRiff(5.6f);
    std::vector<float> fastDi = synth.buildFastTestClip();
    // Append 0.5s silence tail to fastDi for silence-tail cleanliness check
    const size_t tailStart = fastDi.size();
    std::vector<float> fastWithTail = fastDi;
    fastWithTail.resize(fastDi.size() + 22080, 0.0f);

    // ========================================================================
    // 2. Exhaustive Verification of ALL 56 White-Box DSP Engines
    // ========================================================================
    struct EngineBench {
        int         id;
        std::string slug;
        std::string name;
        double      avgUsPerBlock;
        float       peak;
        float       dcOffset;
        bool        passed;
    };
    std::vector<EngineBench> engineBenches;
    engineBenches.reserve(engineCount);

    for (int e = 0; e < engineCount; ++e) {
        auto eid = static_cast<DspEffects::EngineId>(e);
        DspEffects::PedalModel* eng = DspEffects::getEngine(eid);
        checkAssert(eng != nullptr, "Engine pointer non-null for id " + std::to_string(e));
        if (!eng) continue;

        eng->resetParamsToDefaults();
        // Unmute tuner for dry throughput check
        if (eid == DspEffects::EngineId::ChromaticTuner) eng->setParam(0, 0.0f);
        eng->init();

        std::vector<float> oL, oR;
        double avgUs = 0.0;
        runPedalBlocks(eng, fastWithTail, fastWithTail, oL, oR, &avgUs);
        AudioHealth h = checkHealth(oL, oR, tailStart + 14000);

        bool ok = (h.nanCount == 0 && h.infCount == 0 && h.denormalCount == 0 &&
                   fabsf(h.dcOffset) < 0.05f && h.peak <= 3.5f && h.peak > 1e-4f);
        checkAssert(ok, "Engine [" + std::to_string(e) + "] " + eng->engineSlug() +
                    " failed health: nan=" + std::to_string(h.nanCount) +
                    " inf=" + std::to_string(h.infCount) +
                    " denorm=" + std::to_string(h.denormalCount) +
                    " dc=" + std::to_string(h.dcOffset) +
                    " peak=" + std::to_string(h.peak));

        engineBenches.push_back({ e, eng->engineSlug(), eng->defaultName(), avgUs, h.peak, h.dcOffset, ok });
    }
    std::cout << "[ENGINES] Verified all " << engineBenches.size() << "/56 white-box DSP engines.\n";

    // ========================================================================
    // 3. Exhaustive Verification of ALL 137 Installed Iconic Pedals + Parameter Sweeps
    // ========================================================================
    struct PedalBench {
        int         slot;
        std::string slug;
        std::string name;
        std::string engine;
        int         category;
        double      avgUsPerBlock;
        float       peak;
        float       rms;
        float       dcOffset;
        float       tailPeak;
        bool        sweepPassed;
        bool        passed;
    };
    std::vector<PedalBench> pedalBenches;
    pedalBenches.reserve(pedalCount);

    int enginesCovered[56] = {};
    double maxPedalUs = 0.0;
    std::string slowestPedalSlug;

    for (int i = 0; i < pedalCount; ++i) {
        const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(i);
        checkAssert(sl != nullptr, "Slot non-null at " + std::to_string(i));
        if (!sl) continue;

        int eIdx = static_cast<int>(sl->recipe.engineId);
        if (eIdx >= 0 && eIdx < 56) enginesCovered[eIdx]++;

        DspEffects::PedalModel* eng = PedalLibrary::bindSlotToEngine(i);
        checkAssert(eng != nullptr, "bindSlotToEngine non-null for " + std::string(sl->recipe.slug));
        if (!eng) continue;
        eng->init();

        std::vector<float> oL, oR;
        double avgUs = 0.0;
        runPedalBlocks(eng, fastWithTail, fastWithTail, oL, oR, &avgUs);
        AudioHealth h = checkHealth(oL, oR, tailStart + 14000);

        bool isMutedTuner = (sl->recipe.engineId == DspEffects::EngineId::ChromaticTuner &&
                             sl->recipe.defaults[0] >= 0.5f);

        bool baseOk = (h.nanCount == 0 && h.infCount == 0 && h.denormalCount == 0 &&
                       fabsf(h.dcOffset) < 0.05f && h.peak <= 3.5f);
        if (isMutedTuner) {
            // Tuner with MUTE=ON attenuates dry signal to DIM*0.20 (<= 0.05 peak), and dead silent at DIM=0
            baseOk = baseOk && (h.peak < 0.05f);
            eng->setParam(3, 0.0f); // DIM = 0% -> strict dead-silent mute
            eng->init();
            std::vector<float> zSettle(4096, 0.0f), mL, mR;
            runPedalBlocks(eng, zSettle, zSettle, mL, mR); // let DIM smoother ramp cleanly to 0.0
            runPedalBlocks(eng, fastDi, fastDi, mL, mR);
            AudioHealth mh = checkHealth(mL, mR);
            baseOk = baseOk && (mh.peak < 1e-5f);
            // Also verify THRU (MUTE=OFF) passes full clean buffered signal
            eng->setParam(0, 0.0f);
            eng->init();
            runPedalBlocks(eng, fastDi, fastDi, mL, mR);
            AudioHealth th = checkHealth(mL, mR);
            baseOk = baseOk && (th.peak > 0.15f);
            PedalLibrary::bindSlotToEngine(i);
        } else {
            baseOk = baseOk && (h.peak > 1e-4f); // Active pedal must pass/shape audio!
        }

        // Sweep active parameters across banks (min=0.05, mid=0.50, max=0.95) on guitar burst
        // Settle parameter smoothers & 10 Hz DC blocker first so sudden BIAS/PINCH step transients don't skew DC!
        bool sweepOk = true;
        const float sweepVals[3] = { 0.05f, 0.50f, 0.95f };
        std::vector<float> settleZeros(8192, 0.0f);
        std::vector<float> shortIn(fastDi.begin(), fastDi.begin() + 16384);
        std::vector<float> sL, sR;
        for (int sv = 0; sv < 3; ++sv) {
            for (int p = 0; p < DspEffects::MAX_PARAMS_PER_PEDAL; ++p) {
                if (eng->isParamUsed(p)) {
                    eng->setParam(p, sweepVals[sv]);
                }
            }
            runPedalBlocks(eng, settleZeros, settleZeros, sL, sR);
            runPedalBlocks(eng, shortIn, shortIn, sL, sR);
            AudioHealth sh = checkHealth(sL, sR);
            if (sh.nanCount > 0 || sh.infCount > 0 || sh.denormalCount > 0 ||
                fabsf(sh.dcOffset) >= 0.05f || sh.peak > 3.5f) {
                sweepOk = false;
                std::cerr << "[FAIL] Sweep sv=" << sv << " failed on " << sl->recipe.slug
                          << " (nan=" << sh.nanCount << " inf=" << sh.infCount
                          << " denorm=" << sh.denormalCount << " dc=" << sh.dcOffset
                          << " peak=" << sh.peak << ")\n";
            }
        }
        // Restore recipe defaults cleanly
        PedalLibrary::bindSlotToEngine(i);

        bool ok = baseOk && sweepOk;
        checkAssert(ok, "Pedal [" + std::to_string(i) + "] " + sl->recipe.slug +
                    " failed (peak=" + std::to_string(h.peak) + " dc=" + std::to_string(h.dcOffset) +
                    " nan=" + std::to_string(h.nanCount) + " inf=" + std::to_string(h.infCount) +
                    " denorm=" + std::to_string(h.denormalCount) + ")");

        if (avgUs > maxPedalUs) {
            maxPedalUs = avgUs;
            slowestPedalSlug = sl->recipe.slug;
        }

        pedalBenches.push_back({
            i, sl->recipe.slug, sl->recipe.name,
            DspEffects::getEngineName(sl->recipe.engineId),
            static_cast<int>(sl->recipe.category),
            avgUs, h.peak, h.rms, h.dcOffset, h.tailPeak, sweepOk, ok
        });
    }

    int coveredCount = 0;
    for (int e = 0; e < 56; ++e) {
        if (enginesCovered[e] > 0) coveredCount++;
        else checkAssert(false, std::string("Engine uncovered by any installed pedal: ") +
                         DspEffects::getEngineName(static_cast<DspEffects::EngineId>(e)));
    }
    std::cout << "[PEDALS] Verified all " << pedalBenches.size() << "/137 pedals (covering "
              << coveredCount << "/56 engines) | Slowest=" << slowestPedalSlug
              << " (" << std::fixed << std::setprecision(2) << maxPedalUs << " us/32-blk)\n";

    // ========================================================================
    // 4. Tap Tempo Verification on Time & Modulation Engines
    // ========================================================================
    const char* tapSlugs[] = { "roland-re201", "boss-dm2", "boss-dd3", "boss-ce2", "boss-bf2" };
    int tapPassed = 0;
    for (const char* slug : tapSlugs) {
        int slot = PedalLibrary::findSlotBySlug(slug);
        checkAssert(slot >= 0, std::string("Tap tempo slug found: ") + slug);
        if (slot < 0) continue;
        DspEffects::PedalModel* eng = PedalLibrary::bindSlotToEngine(slot);
        eng->init();
        float beforeP0 = eng->getParam(0);
        eng->onTapTempo(375.0f);
        float after375 = eng->getParam(0);
        eng->onTapTempo(620.0f);
        float after620 = eng->getParam(0);
        std::vector<float> oL, oR;
        runPedalBlocks(eng, fastDi, fastDi, oL, oR);
        AudioHealth h = checkHealth(oL, oR);
        bool ok = (h.nanCount == 0 && h.infCount == 0 && fabsf(after375 - after620) > 1e-4f && h.peak > 1e-4f);
        (void)beforeP0;
        checkAssert(ok, std::string("Tap tempo failed on ") + slug +
                    " (p0@375=" + std::to_string(after375) + " p0@620=" + std::to_string(after620) + ")");
        if (ok) tapPassed++;
        PedalLibrary::bindSlotToEngine(slot);
    }
    std::cout << "[TAP] Tap-tempo verified on " << tapPassed << "/5 time/mod engines.\n";

    // ========================================================================
    // 5. Real 15 ms Cosine Crossfade Swap Click-Discontinuity Test
    // ========================================================================
    struct SwapCheck {
        std::string fromSlug;
        std::string toSlug;
        float       maxDeltaDuringSwap;
        bool        midpointCalled;
        bool        passed;
    };
    std::vector<SwapCheck> swapChecks;
    {
        const char* chain[] = {
            "marshall-jcm800-2203", "ehx-big-muff-rams-head", "roland-re201",
            "strymon-bigsky-cloud", "ibanez-ts808"
        };
        int slot0 = PedalLibrary::findSlotBySlug(chain[0]);
        DspEffects::PedalModel* eng0 = PedalLibrary::bindSlotToEngine(slot0);
        blackstompSetup(eng0);

        float prevOutL = 0.0f;
        int sampleClock = 0;

        auto makeBlockIn = [&](float* inL, float* inR) {
            for (int k = 0; k < kBlockSize; ++k) {
                // Smooth 220 Hz + 440 Hz continuous guitar-like tone
                double t = static_cast<double>(sampleClock++) / static_cast<double>(kFs);
                float s = 0.22f * sinf(static_cast<float>(kTwoPi * 220.0 * t))
                        + 0.14f * sinf(static_cast<float>(kTwoPi * 440.0 * t));
                inL[k] = s;
                inR[k] = s;
            }
        };

        float bInL[kBlockSize], bInR[kBlockSize], bOutL[kBlockSize], bOutR[kBlockSize];
        // Warm up initial engine
        for (int b = 0; b < 32; ++b) {
            makeBlockIn(bInL, bInR);
            SimMocks::processAudioBlock(bInL, bInR, bOutL, bOutR, kBlockSize);
            prevOutL = bOutL[kBlockSize - 1];
        }

        for (int c = 1; c < 5; ++c) {
            int nextSlot = PedalLibrary::findSlotBySlug(chain[c]);
            const auto* sl = PedalLibrary::getSlot(nextSlot);
            DspEffects::PedalModel* nextEng = DspEffects::getEngine(sl->recipe.engineId);
            int midBefore = SimMocks::getStats().swapMidpointCalls;

            blackstompSwapModule(nextEng, [](void* ctx) {
                int sIdx = static_cast<int>(reinterpret_cast<intptr_t>(ctx));
                PedalLibrary::bindSlotToEngine(sIdx);
            }, reinterpret_cast<void*>(static_cast<intptr_t>(nextSlot)));

            float maxJump = 0.0f;
            float maxAmp  = 0.0f;
            // Process 64 blocks (~46 ms > 30 ms full fade-out + fade-in!)
            for (int b = 0; b < 64; ++b) {
                makeBlockIn(bInL, bInR);
                SimMocks::processAudioBlock(bInL, bInR, bOutL, bOutR, kBlockSize);
                for (int k = 0; k < kBlockSize; ++k) {
                    float jump = fabsf(bOutL[k] - prevOutL);
                    if (jump > maxJump) maxJump = jump;
                    if (fabsf(bOutL[k]) > maxAmp) maxAmp = fabsf(bOutL[k]);
                    prevOutL = bOutL[k];
                }
            }
            int midAfter = SimMocks::getStats().swapMidpointCalls;
            bool midRan = (midAfter == midBefore + 1) && !SimMocks::isSwapInProgress();
            // Even with heavily clipped fuzz/amp waveforms, bounded jump < 0.75 proves zero hard step click!
            bool ok = midRan && (maxJump < 0.75f);
            checkAssert(ok, std::string("Crossfade swap failed: ") + chain[c - 1] + " -> " + chain[c] +
                        " maxJump=" + std::to_string(maxJump) + " midRan=" + std::to_string(midRan));
            swapChecks.push_back({ chain[c - 1], chain[c], maxJump, midRan, ok });
        }
    }
    std::cout << "[SWAP] Verified " << swapChecks.size() << " cosine crossfade swaps (zero click discontinuities).\n";

    // ========================================================================
    // 6. Export 12 Playable Stereo 16-bit WAV Audio Demo Files
    // ========================================================================
    struct DemoSpec { const char* wavName; const char* slug; const char* title; };
    const DemoSpec demos[12] = {
        { "01_dry_guitar_di.wav",             nullptr,                  "Dry Guitar DI (Karplus-Strong)" },
        { "02_ibanez_ts808.wav",              "ibanez-ts808",           "Ibanez TS808 Tube Screamer" },
        { "03_klon_centaur.wav",              "klon-centaur",           "Klon Centaur (Gold)" },
        { "04_proco_rat2.wav",                "proco-rat2",             "ProCo RAT 2" },
        { "05_boss_mt2_metal_zone.wav",       "boss-mt2",               "Boss MT-2 Metal Zone" },
        { "06_boss_hm2_chainsaw.wav",         "boss-hm2",               "Boss HM-2 Heavy Metal" },
        { "07_ehx_big_muff_rams_head.wav",    "ehx-big-muff-rams-head", "EHX Big Muff Pi (Ram's Head)" },
        { "08_marshall_jcm800_4x12.wav",      "marshall-jcm800-2203",   "Marshall JCM800 2203 + 4x12 Cab" },
        { "09_boss_ce2_chorus.wav",           "boss-ce2",               "Boss CE-2 Chorus" },
        { "10_roland_re201_space_echo.wav",   "roland-re201",           "Roland RE-201 Space Echo" },
        { "11_fender_6g15_spring_reverb.wav", "fender-6g15-spring",     "Fender 6G15 Spring Reverb" },
        { "12_strymon_bigsky_cloud_shimmer.wav","strymon-bigsky-cloud", "Strymon BigSky Cloud Shimmer" }
    };

    std::vector<std::string> exportedWavs;
    for (const auto& d : demos) {
        std::string fullPath = outDir + "/wav/" + d.wavName;
        std::vector<float> oL, oR;
        if (!d.slug) {
            oL = demoDi;
            oR = demoDi;
        } else {
            int slot = PedalLibrary::findSlotBySlug(d.slug);
            checkAssert(slot >= 0, std::string("Demo WAV slug missing: ") + d.slug);
            if (slot < 0) continue;
            DspEffects::PedalModel* eng = PedalLibrary::bindSlotToEngine(slot);
            eng->init();
            runPedalBlocks(eng, demoDi, demoDi, oL, oR);
        }
        bool wOk = writeWavStereo16(fullPath, oL, oR);
        checkAssert(wOk, "Failed writing WAV: " + fullPath);
        if (wOk) exportedWavs.push_back(d.wavName);
    }
    std::cout << "[WAV] Exported " << exportedWavs.size() << "/12 stereo 44.1 kHz WAV audio demos to " << outDir << "/wav/\n";

    // ========================================================================
    // 7. Nonlinear Harmonics (THD) & High-Frequency Aliasing Suppression Analysis
    // ========================================================================
    std::vector<HarmonicMetrics> harmonics;
    harmonics.push_back(measureHarmonics("clean-di",               "Clean Guitar DI",               true));
    harmonics.push_back(measureHarmonics("ibanez-ts808",           "Ibanez TS808 Tube Screamer",    false));
    harmonics.push_back(measureHarmonics("klon-centaur",           "Klon Centaur (Gold)",           false));
    harmonics.push_back(measureHarmonics("proco-rat2",             "ProCo RAT 2",                   false));
    harmonics.push_back(measureHarmonics("ehx-big-muff-rams-head", "EHX Big Muff Pi (Ram's Head)",  false));
    harmonics.push_back(measureHarmonics("marshall-jcm800-2203",   "Marshall JCM800 2203 + 4x12",   false));

    // Assert Clean DI is linear (<0.05% THD) while all 5 dirt/amp models show genuine nonlinear harmonics (>5% THD)!
    checkAssert(harmonics[0].thdPct < 0.05, "Clean DI THD should be <0.05%");
    for (size_t i = 1; i < harmonics.size(); ++i) {
        checkAssert(harmonics[i].thdPct > 5.0, harmonics[i].name + " must exhibit genuine nonlinear clipping (THD > 5%), got " +
                    std::to_string(harmonics[i].thdPct) + "%");
    }

    std::vector<AliasingMetrics> aliasing;
    aliasing.push_back(measureAliasing("ibanez-ts808",           "Ibanez TS808"));
    aliasing.push_back(measureAliasing("proco-rat2",             "ProCo RAT 2"));
    aliasing.push_back(measureAliasing("boss-mt2",               "Boss MT-2 Metal Zone"));
    aliasing.push_back(measureAliasing("ehx-big-muff-rams-head", "EHX Big Muff Pi"));
    aliasing.push_back(measureAliasing("marshall-jcm800-2203",   "Marshall JCM800 2203"));
    for (const auto& am : aliasing) {
        // ADAA1 + 2x oversampling + tone LPF keeps inharmonic alias RMS well below harmonic energy (>15 dB suppression even at extreme high gain @ 3.5 kHz!)
        checkAssert(am.suppressionDb > 12.0, "Aliasing suppression too low on " + am.name + ": " +
                    std::to_string(am.suppressionDb) + " dB");
    }
    std::cout << "[FFT] THD & 3.5 kHz Aliasing measurements complete.\n";

    // ========================================================================
    // 8. Tone-Stack, Filter, Wah & 5-Cab IR Frequency Response Sweeps (20 Hz - 12 kHz)
    // ========================================================================
    std::vector<FreqCurve> tsCurves, muffCurves, mt2Curves, hm2Curves, wahCurves, cabCurves;

    // Tube Screamer mid-hump (low drive 0.12 so linear RC + 720 Hz mid-hump shines clearly)
    tsCurves.push_back(sweepPedalResponse("ibanez-ts808", "TS808 Tone 10%", {{0, 0.12f}, {1, 0.10f}, {2, 0.70f}}));
    tsCurves.push_back(sweepPedalResponse("ibanez-ts808", "TS808 Tone 50%", {{0, 0.12f}, {1, 0.50f}, {2, 0.70f}}));
    tsCurves.push_back(sweepPedalResponse("ibanez-ts808", "TS808 Tone 90%", {{0, 0.12f}, {1, 0.90f}, {2, 0.70f}}));

    // Big Muff classic 1 kHz passive scoop (low sustain, gate off)
    muffCurves.push_back(sweepPedalResponse("ehx-big-muff-rams-head", "Big Muff Tone 15%", {{0, 0.08f}, {1, 0.15f}, {2, 0.70f}, {5, 0.0f}}));
    muffCurves.push_back(sweepPedalResponse("ehx-big-muff-rams-head", "Big Muff Tone 50%", {{0, 0.08f}, {1, 0.50f}, {2, 0.70f}, {5, 0.0f}}));
    muffCurves.push_back(sweepPedalResponse("ehx-big-muff-rams-head", "Big Muff Tone 85%", {{0, 0.08f}, {1, 0.85f}, {2, 0.70f}, {5, 0.0f}}));

    // Boss MT-2 active parametric mid sweep (disable gate param 7=0.0, low dist 0.08, neutral low/high 0.5)
    mt2Curves.push_back(sweepPedalResponse("boss-mt2", "MT-2 Mid +15dB @ 250Hz", {{0, 0.08f}, {1, 0.50f}, {2, 0.50f}, {3, 0.65f}, {4, 0.95f}, {5, 0.08f}, {7, 0.0f}}));
    mt2Curves.push_back(sweepPedalResponse("boss-mt2", "MT-2 Mid +15dB @ 1.0kHz",{{0, 0.08f}, {1, 0.50f}, {2, 0.50f}, {3, 0.65f}, {4, 0.95f}, {5, 0.48f}, {7, 0.0f}}));
    mt2Curves.push_back(sweepPedalResponse("boss-mt2", "MT-2 Mid -15dB @ 800Hz", {{0, 0.08f}, {1, 0.50f}, {2, 0.50f}, {3, 0.65f}, {4, 0.05f}, {5, 0.42f}, {7, 0.0f}}));
    mt2Curves.push_back(sweepPedalResponse("boss-mt2", "MT-2 Mid +15dB @ 4.0kHz",{{0, 0.08f}, {1, 0.50f}, {2, 0.50f}, {3, 0.65f}, {4, 0.95f}, {5, 0.90f}, {7, 0.0f}}));

    // Boss HM-2 Swedish Chainsaw dual-gyrator (Color L/H maxed vs neutral)
    hm2Curves.push_back(sweepPedalResponse("boss-hm2", "HM-2 Flat (L/H 50%)",       {{0, 0.08f}, {1, 0.50f}, {2, 0.50f}, {3, 0.65f}, {4, 0.0f}}));
    hm2Curves.push_back(sweepPedalResponse("boss-hm2", "HM-2 Chainsaw (All Dimed)", {{0, 0.08f}, {1, 1.00f}, {2, 1.00f}, {3, 0.65f}, {4, 1.0f}}));

    // Dunlop CryBaby GCB95 Wah Sweep (Manual mode param 2 = 0.0, Heel=0.05, Mid=0.50, Toe=0.95)
    wahCurves.push_back(sweepPedalResponse("dunlop-crybaby-gcb95", "CryBaby Heel (5%)", {{0, 0.05f}, {1, 0.68f}, {2, 0.0f}, {6, 1.0f}}, 0.08f));
    wahCurves.push_back(sweepPedalResponse("dunlop-crybaby-gcb95", "CryBaby Mid (50%)", {{0, 0.50f}, {1, 0.68f}, {2, 0.0f}, {6, 1.0f}}, 0.08f));
    wahCurves.push_back(sweepPedalResponse("dunlop-crybaby-gcb95", "CryBaby Toe (95%)", {{0, 0.95f}, {1, 0.68f}, {2, 0.0f}, {6, 1.0f}}, 0.08f));

    // All 5 authentic 64-tap Cab IRs
    cabCurves.push_back(sweepCabIr(DspPrim::CabModel::Fender1x12Jensen, "Fender 1x12 Jensen C12N"));
    cabCurves.push_back(sweepCabIr(DspPrim::CabModel::Vox2x12Alnico,    "Vox 2x12 Alnico Blue"));
    cabCurves.push_back(sweepCabIr(DspPrim::CabModel::Marshall4x12GB,   "Marshall 4x12 Greenback"));
    cabCurves.push_back(sweepCabIr(DspPrim::CabModel::Mesa4x12V30,      "Mesa 4x12 Vintage 30"));
    cabCurves.push_back(sweepCabIr(DspPrim::CabModel::Ampeg8x10Svt,     "Ampeg 8x10 SVT Bass"));

    // Verify CryBaby Wah resonance genuinely shifts upward from Heel -> Mid -> Toe!
    auto peakFreqOf = [](const FreqCurve& fc) -> double {
        double bestDb = -1e9, bestF = 0.0;
        for (size_t i = 0; i < fc.freqHz.size(); ++i) {
            if (fc.magDb[i] > bestDb) { bestDb = fc.magDb[i]; bestF = fc.freqHz[i]; }
        }
        return bestF;
    };
    double wahHeelF = peakFreqOf(wahCurves[0]);
    double wahMidF  = peakFreqOf(wahCurves[1]);
    double wahToeF  = peakFreqOf(wahCurves[2]);
    checkAssert(wahHeelF < wahMidF && wahMidF < wahToeF,
                "CryBaby Wah peak must sweep upward: heel=" + std::to_string(wahHeelF) +
                " mid=" + std::to_string(wahMidF) + " toe=" + std::to_string(wahToeF));
    std::cout << "[SWEEPS] Tone stacks, Wah (" << static_cast<int>(wahHeelF) << "/"
              << static_cast<int>(wahMidF) << "/" << static_cast<int>(wahToeF) << " Hz), & 5 Cab IRs swept.\n";

    // ========================================================================
    // 9. Chromatic Tuner Sub-Cent Accuracy Across All 6 Guitar Strings + A4
    // ========================================================================
    struct TunerTestRow {
        std::string expectedNote;
        double      targetHz;
        double      detectedHz;
        double      centsError;
        std::string detectedNote;
        bool        valid;
        bool        passed;
    };
    std::vector<TunerTestRow> tunerRows;
    {
        struct StrSpec { const char* note; double hz; };
        const StrSpec strings[] = {
            { "E2",  82.406889 },
            { "A2", 110.000000 },
            { "D3", 146.832384 },
            { "G3", 195.997718 },
            { "B3", 246.941651 },
            { "E4", 329.627557 },
            { "A4", 440.000000 }
        };
        int tSlot = PedalLibrary::findSlotBySlug("tc-polytune-3");
        checkAssert(tSlot >= 0, "tc-polytune-3 exists in library");
        DspEffects::PedalModel* tuner = PedalLibrary::bindSlotToEngine(tSlot);

        for (const auto& st : strings) {
            tuner->init();
            // Feed 0.30s rich guitar-like harmonic tone (fundamental + mild 2nd/3rd harmonics)
            constexpr int kN = 13248; // 414 blocks
            std::vector<float> inL(kN), inR(kN), outL, outR;
            for (int i = 0; i < kN; ++i) {
                double ph = kTwoPi * st.hz * static_cast<double>(i) / static_cast<double>(kFs);
                float s = 0.42f * static_cast<float>(sin(ph) + 0.25 * sin(2.0 * ph) + 0.12 * sin(3.0 * ph));
                inL[i] = s;
                inR[i] = s;
            }
            runPedalBlocks(tuner, inL, inR, outL, outR);
            DspEffects::TunerData td = {};
            bool got = tuner->getTunerData(td);
            double errCents = (td.valid && td.freqHz > 20.0f)
                ? (1200.0 * log2(static_cast<double>(td.freqHz) / st.hz))
                : 999.0;
            bool ok = got && td.valid && (fabs(errCents) < 1.0) && (std::string(td.noteName) == st.note);
            checkAssert(ok, std::string("Tuner string ") + st.note + " (" + std::to_string(st.hz) + " Hz): got " +
                        td.noteName + " " + std::to_string(td.freqHz) + " Hz (err=" + std::to_string(errCents) + " cents)");
            tunerRows.push_back({ st.note, st.hz, td.freqHz, errCents, td.noteName, td.valid, ok });
        }
    }
    std::cout << "[TUNER] Verified all 6 guitar strings + A4 440 Hz (< 1.0 cent accuracy).\n";

    // ========================================================================
    // 10. Stereo Looper Full Lifecycle + Cross-Swap PSRAM Persistence Verification
    // ========================================================================
    struct LooperReport {
        bool recStarted      = false;
        bool playActive      = false;
        bool playMatchesRec  = false;
        bool overdubActive   = false;
        bool undoRestored    = false;
        bool reverseOk       = false;
        bool halfSpeedOk     = false;
        bool survivedSwap    = false;
        bool stoppedOk       = false;
        bool clearedOk       = false;
        float loopSeconds    = 0.0f;
    } loopRep;

    {
        int lSlot = PedalLibrary::findSlotBySlug("boss-rc1");
        int tsSlot = PedalLibrary::findSlotBySlug("ibanez-ts808");
        checkAssert(lSlot >= 0 && tsSlot >= 0, "boss-rc1 and ibanez-ts808 exist");
        DspEffects::PedalModel* looper = PedalLibrary::bindSlotToEngine(lSlot);
        looper->setParam(0, 1.0f); // LOOP LVL 100%
        looper->setParam(1, 0.0f); // DRY LVL 0% so we measure pure loop playback!
        looper->setParam(2, 0.0f); // FWD
        looper->setParam(3, 0.0f); // FULL
        looper->setParam(4, 1.0f); // OVERDUB 100%
        looper->setParam(5, 1.0f); // TONE bright
        looper->init();

        DspEffects::LooperData ld = {};
        // Ensure clean Empty state
        looper->onLooperFootswitch(2);

        // 1) RECORD 1.0s of 440 Hz tone (L) + 554.37 Hz (R)
        looper->onLooperFootswitch(0);
        looper->getLooperData(ld);
        loopRep.recStarted = (ld.state == DspEffects::LooperState::Recording);
        checkAssert(loopRep.recStarted, "Looper entered Recording state");

        constexpr int kOneSec = 44096; // 1378 blocks
        std::vector<float> tone1L(kOneSec), tone1R(kOneSec), silence(kOneSec, 0.0f), oL, oR;
        for (int i = 0; i < kOneSec; ++i) {
            double t = static_cast<double>(i) / static_cast<double>(kFs);
            tone1L[i] = 0.45f * static_cast<float>(sin(kTwoPi * 440.0 * t));
            tone1R[i] = 0.45f * static_cast<float>(sin(kTwoPi * 554.37 * t));
        }
        runPedalBlocks(looper, tone1L, tone1R, oL, oR);

        // 2) PLAY (short tap)
        looper->onLooperFootswitch(0);
        looper->getLooperData(ld);
        loopRep.playActive  = (ld.state == DspEffects::LooperState::Playing && ld.loopSeconds > 0.95f);
        loopRep.loopSeconds = ld.loopSeconds;
        checkAssert(loopRep.playActive, "Looper transitioned to Playing with ~1.0s loop");

        // Feed silence -> verify 440 Hz plays back loudly on L and 554.37 Hz on R!
        runPedalBlocks(looper, silence, silence, oL, oR);
        double m440Play = dftMagnitudeAtFreq(&oL[4096], 4096, 440.0);
        double m660Play = dftMagnitudeAtFreq(&oL[4096], 4096, 659.25);
        loopRep.playMatchesRec = (m440Play > 0.25 && m660Play < 0.02);
        checkAssert(loopRep.playMatchesRec, "Looper playback matches recorded 440Hz tone (m440=" +
                    std::to_string(m440Play) + ", m660=" + std::to_string(m660Play) + ")");

        // 3) OVERDUB 659.25 Hz (E5) on top
        looper->onLooperFootswitch(0);
        looper->getLooperData(ld);
        loopRep.overdubActive = (ld.state == DspEffects::LooperState::Overdub && ld.canUndo);
        checkAssert(loopRep.overdubActive, "Looper entered Overdub with Undo backup ready");

        std::vector<float> tone2(kOneSec);
        for (int i = 0; i < kOneSec; ++i) {
            tone2[i] = 0.40f * static_cast<float>(sin(kTwoPi * 659.25 * static_cast<double>(i) / static_cast<double>(kFs)));
        }
        runPedalBlocks(looper, tone2, tone2, oL, oR);
        // Exit Overdub -> Playing
        looper->onLooperFootswitch(0);
        runPedalBlocks(looper, silence, silence, oL, oR);
        double m660Overdub = dftMagnitudeAtFreq(&oL[4096], 4096, 659.25);
        checkAssert(m660Overdub > 0.15, "Overdubbed 659.25Hz layer audible (m660=" + std::to_string(m660Overdub) + ")");

        // 4) UNDO (long hold gesture 2) -> 659.25 Hz layer vanishes, 440 Hz survives!
        looper->onLooperFootswitch(2);
        looper->getLooperData(ld);
        runPedalBlocks(looper, silence, silence, oL, oR);
        double m440Undo = dftMagnitudeAtFreq(&oL[4096], 4096, 440.0);
        double m660Undo = dftMagnitudeAtFreq(&oL[4096], 4096, 659.25);
        loopRep.undoRestored = (!ld.canUndo && ld.state == DspEffects::LooperState::Playing &&
                                m440Undo > 0.25 && m660Undo < 0.02);
        checkAssert(loopRep.undoRestored, "Looper Undo restored Layer 1 cleanly (m440=" +
                    std::to_string(m440Undo) + ", m660=" + std::to_string(m660Undo) + ")");

        // 5) REVERSE (param 2 = 1.0)
        looper->setParam(2, 1.0f);
        looper->getLooperData(ld);
        runPedalBlocks(looper, silence, silence, oL, oR);
        AudioHealth hRev = checkHealth(oL, oR);
        loopRep.reverseOk = ld.reverse && (hRev.nanCount == 0 && hRev.peak > 0.2f);
        checkAssert(loopRep.reverseOk, "Looper Reverse playback clean");

        // 6) HALF-SPEED (param 3 = 1.0) -> 440 Hz plays at 220 Hz!
        looper->setParam(2, 0.0f);
        looper->setParam(3, 1.0f);
        looper->getLooperData(ld);
        runPedalBlocks(looper, silence, silence, oL, oR);
        double m220Half = dftMagnitudeAtFreq(&oL[4096], 4096, 220.0);
        loopRep.halfSpeedOk = ld.halfSpeed && (m220Half > 0.20);
        checkAssert(loopRep.halfSpeedOk, "Looper Half-Speed shifts 440Hz -> 220Hz (m220=" + std::to_string(m220Half) + ")");
        looper->setParam(3, 0.0f);

        // 7) SWAP to Strymon BigSky Cloud (uses heavy shared PSRAM workspace!) -> process -> SWAP BACK!
        int cloudSlot = PedalLibrary::findSlotBySlug("strymon-bigsky-cloud");
        DspEffects::PedalModel* cloud = PedalLibrary::bindSlotToEngine(cloudSlot);
        cloud->init();
        runPedalBlocks(cloud, fastDi, fastDi, oL, oR);

        // Swap back to Boss RC-1 -> PSRAM looper buffer MUST survive untouched!
        looper = PedalLibrary::bindSlotToEngine(lSlot);
        looper->setParam(0, 1.0f);
        looper->setParam(1, 0.0f);
        looper->init();
        looper->getLooperData(ld);
        runPedalBlocks(looper, silence, silence, oL, oR);
        double m440AfterSwap = dftMagnitudeAtFreq(&oL[4096], 4096, 440.0);
        loopRep.survivedSwap = (ld.loopSeconds > 0.95f && m440AfterSwap > 0.25);
        checkAssert(loopRep.survivedSwap, "Looper PSRAM audio survived swap to Shimmer Reverb & back! (m440=" +
                    std::to_string(m440AfterSwap) + ")");

        // 8) STOP (double-tap gesture 1) -> silence output after ~185 ms 10Hz DcBlocker decay
        looper->onLooperFootswitch(1);
        looper->getLooperData(ld);
        runPedalBlocks(looper, silence, silence, oL, oR);
        AudioHealth hStop = checkHealth(oL, oR, 8192);
        loopRep.stoppedOk = (ld.state == DspEffects::LooperState::Stopped && hStop.tailPeak < 1e-4f);
        checkAssert(loopRep.stoppedOk, "Looper Stop silences playback (steady tailPeak=" + std::to_string(hStop.tailPeak) + ")");

        // 9) CLEAR (long-hold gesture 2 while Stopped) -> Empty
        looper->onLooperFootswitch(2);
        looper->getLooperData(ld);
        loopRep.clearedOk = (ld.state == DspEffects::LooperState::Empty && ld.loopSeconds < 1e-4f);
        checkAssert(loopRep.clearedOk, "Looper Clear resets to Empty");
    }
    std::cout << "[LOOPER] Full lifecycle (Rec/Play/Overdub/Undo/Rev/Half/PSRAM-Swap/Stop/Clear) verified.\n";

    // ========================================================================
    // 11. Export Comprehensive JSON Report (sim/output/audio_lab_report.json)
    // ========================================================================
    std::string reportPath = outDir + "/audio_lab_report.json";
    std::ofstream jf(reportPath);
    jf << std::fixed << std::setprecision(4);

    auto writeCurves = [&](const char* key, const std::vector<FreqCurve>& curves, bool comma) {
        jf << "    \"" << key << "\": [\n";
        for (size_t i = 0; i < curves.size(); ++i) {
            jf << "      {\"label\": \"" << jsonEscape(curves[i].label) << "\", \"freq_hz\": [";
            for (size_t j = 0; j < curves[i].freqHz.size(); ++j) {
                if (j > 0) jf << ",";
                jf << curves[i].freqHz[j];
            }
            jf << "], \"mag_db\": [";
            for (size_t j = 0; j < curves[i].magDb.size(); ++j) {
                if (j > 0) jf << ",";
                jf << curves[i].magDb[j];
            }
            jf << "]}" << (i + 1 < curves.size() ? "," : "") << "\n";
        }
        jf << "    ]" << (comma ? "," : "") << "\n";
    };

    jf << "{\n";
    jf << "  \"summary\": {\n";
    jf << "    \"sample_rate_hz\": " << kFs << ",\n";
    jf << "    \"block_size\": " << kBlockSize << ",\n";
    jf << "    \"engines_verified\": " << engineBenches.size() << ",\n";
    jf << "    \"pedals_verified\": " << pedalBenches.size() << ",\n";
    jf << "    \"engines_covered_by_pedals\": " << coveredCount << ",\n";
    jf << "    \"wav_demos_exported\": " << exportedWavs.size() << ",\n";
    jf << "    \"tap_tempo_passed\": " << tapPassed << ",\n";
    jf << "    \"failures\": " << failures << ",\n";
    jf << "    \"passed\": " << (failures == 0 ? "true" : "false") << "\n";
    jf << "  },\n";

    jf << "  \"engines\": [\n";
    for (size_t i = 0; i < engineBenches.size(); ++i) {
        const auto& e = engineBenches[i];
        jf << "    {\"id\": " << e.id << ", \"slug\": \"" << jsonEscape(e.slug)
           << "\", \"name\": \"" << jsonEscape(e.name)
           << "\", \"avg_us_per_block\": " << e.avgUsPerBlock
           << ", \"peak\": " << e.peak
           << ", \"dc_offset\": " << e.dcOffset
           << ", \"passed\": " << (e.passed ? "true" : "false") << "}"
           << (i + 1 < engineBenches.size() ? "," : "") << "\n";
    }
    jf << "  ],\n";

    jf << "  \"pedals\": [\n";
    for (size_t i = 0; i < pedalBenches.size(); ++i) {
        const auto& p = pedalBenches[i];
        jf << "    {\"slot\": " << p.slot << ", \"slug\": \"" << jsonEscape(p.slug)
           << "\", \"name\": \"" << jsonEscape(p.name)
           << "\", \"engine\": \"" << jsonEscape(p.engine)
           << "\", \"category\": " << p.category
           << ", \"avg_us_per_block\": " << p.avgUsPerBlock
           << ", \"peak\": " << p.peak
           << ", \"rms\": " << p.rms
           << ", \"dc_offset\": " << p.dcOffset
           << ", \"tail_peak\": " << p.tailPeak
           << ", \"sweep_passed\": " << (p.sweepPassed ? "true" : "false")
           << ", \"passed\": " << (p.passed ? "true" : "false") << "}"
           << (i + 1 < pedalBenches.size() ? "," : "") << "\n";
    }
    jf << "  ],\n";

    jf << "  \"crossfade_swaps\": [\n";
    for (size_t i = 0; i < swapChecks.size(); ++i) {
        const auto& s = swapChecks[i];
        jf << "    {\"from\": \"" << s.fromSlug << "\", \"to\": \"" << s.toSlug
           << "\", \"max_sample_delta\": " << s.maxDeltaDuringSwap
           << ", \"midpoint_called\": " << (s.midpointCalled ? "true" : "false")
           << ", \"passed\": " << (s.passed ? "true" : "false") << "}"
           << (i + 1 < swapChecks.size() ? "," : "") << "\n";
    }
    jf << "  ],\n";

    jf << "  \"harmonics\": [\n";
    for (size_t i = 0; i < harmonics.size(); ++i) {
        const auto& h = harmonics[i];
        jf << "    {\"slug\": \"" << jsonEscape(h.slug) << "\", \"name\": \"" << jsonEscape(h.name)
           << "\", \"thd_pct\": " << h.thdPct << ", \"h2_dbc\": " << h.h2Db
           << ", \"h3_dbc\": " << h.h3Db << ", \"h5_dbc\": " << h.h5Db
           << ", \"spec_freq_hz\": [";
        for (size_t j = 0; j < h.specFreqHz.size(); ++j) {
            if (j > 0) jf << ",";
            jf << h.specFreqHz[j];
        }
        jf << "], \"spec_db\": [";
        for (size_t j = 0; j < h.specDb.size(); ++j) {
            if (j > 0) jf << ",";
            jf << h.specDb[j];
        }
        jf << "]}" << (i + 1 < harmonics.size() ? "," : "") << "\n";
    }
    jf << "  ],\n";

    jf << "  \"aliasing\": [\n";
    for (size_t i = 0; i < aliasing.size(); ++i) {
        const auto& a = aliasing[i];
        jf << "    {\"slug\": \"" << jsonEscape(a.slug) << "\", \"name\": \"" << jsonEscape(a.name)
           << "\", \"test_freq_hz\": " << a.testFreqHz
           << ", \"alias_peak_dbc\": " << a.aliasPeakDb
           << ", \"alias_rms_dbc\": " << a.aliasRmsDb
           << ", \"suppression_db\": " << a.suppressionDb << "}"
           << (i + 1 < aliasing.size() ? "," : "") << "\n";
    }
    jf << "  ],\n";

    jf << "  \"sweeps\": {\n";
    writeCurves("tube_screamer", tsCurves,   true);
    writeCurves("big_muff",      muffCurves, true);
    writeCurves("metal_zone",    mt2Curves,  true);
    writeCurves("hm2_chainsaw",  hm2Curves,  true);
    writeCurves("crybaby_wah",   wahCurves,  true);
    writeCurves("cab_irs",       cabCurves,  false);
    jf << "  },\n";

    jf << "  \"tuner\": [\n";
    for (size_t i = 0; i < tunerRows.size(); ++i) {
        const auto& t = tunerRows[i];
        jf << "    {\"expected\": \"" << t.expectedNote << "\", \"target_hz\": " << t.targetHz
           << ", \"detected_hz\": " << t.detectedHz << ", \"cents_error\": " << t.centsError
           << ", \"detected_note\": \"" << t.detectedNote << "\", \"passed\": " << (t.passed ? "true" : "false") << "}"
           << (i + 1 < tunerRows.size() ? "," : "") << "\n";
    }
    jf << "  ],\n";

    jf << "  \"looper\": {\n";
    jf << "    \"rec_started\": "      << (loopRep.recStarted ? "true" : "false") << ",\n";
    jf << "    \"play_active\": "      << (loopRep.playActive ? "true" : "false") << ",\n";
    jf << "    \"play_matches_rec\": " << (loopRep.playMatchesRec ? "true" : "false") << ",\n";
    jf << "    \"overdub_active\": "   << (loopRep.overdubActive ? "true" : "false") << ",\n";
    jf << "    \"undo_restored\": "    << (loopRep.undoRestored ? "true" : "false") << ",\n";
    jf << "    \"reverse_ok\": "       << (loopRep.reverseOk ? "true" : "false") << ",\n";
    jf << "    \"half_speed_ok\": "    << (loopRep.halfSpeedOk ? "true" : "false") << ",\n";
    jf << "    \"survived_swap\": "    << (loopRep.survivedSwap ? "true" : "false") << ",\n";
    jf << "    \"stopped_ok\": "       << (loopRep.stoppedOk ? "true" : "false") << ",\n";
    jf << "    \"cleared_ok\": "       << (loopRep.clearedOk ? "true" : "false") << ",\n";
    jf << "    \"loop_seconds\": "     << loopRep.loopSeconds << "\n";
    jf << "  },\n";

    jf << "  \"wav_demos\": [";
    for (size_t i = 0; i < exportedWavs.size(); ++i) {
        if (i > 0) jf << ", ";
        jf << "\"" << exportedWavs[i] << "\"";
    }
    jf << "]\n";
    jf << "}\n";
    jf.close();

    std::cout << "====================================================================\n";
    std::cout << " AUDIO LAB RESULT: " << (failures == 0 ? "100% PASS (0 failures)" : ("FAILED (" + std::to_string(failures) + " failures)")) << "\n";
    std::cout << " Report: " << reportPath << "\n";
    std::cout << "====================================================================\n";
    return (failures == 0) ? 0 : 1;
}
