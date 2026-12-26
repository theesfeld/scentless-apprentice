/*!
 *  @file       bsdsp.cpp
 *  Project     Blackstomp Arduino Library (Adapted for Scentless Apprentice)
 *  @author     Hasan Murod (Original) / Scentless Apprentice Firmware Team
 *  @license    MIT
 */

#include "bsdsp.h"
#include "blackstomp.h"
#ifndef SIM_HOST
#include <Arduino.h>
#endif
#include <math.h>
#include <stdlib.h>
#include <string.h>

//######################################################################
// LOOKUPLINEAR
float lookupLinear(float x, const float* table)
{
    if (x < 0.0f) x = 0.0f;
    if (x >= 255.0f) return table[255];
    int index = static_cast<int>(x);
    float frac = x - static_cast<float>(index);
    return table[index] + frac * (table[index + 1] - table[index]);
}

//######################################################################
// SINE OSCILLATOR
#define MAXPHASE 255.0f
oscillator::oscillator()
{
    phase = 0.0f;
    phaseincrement = 0.0f;
    setFrequency(2.0f);
    waveTable = sin_table;
}

void oscillator::setWaveTable(const float* wtable)
{
    waveTable = (wtable == nullptr) ? sin_table : wtable;
}

void oscillator::update()
{
    phase += phaseincrement;
    if (phase >= MAXPHASE) {
        phase -= MAXPHASE;
    }
}

void oscillator::setPhase(float p)
{
    while (p < 0.0f) p += MAXPHASE;
    while (p >= MAXPHASE) p -= MAXPHASE;
    phase = p;
}

void oscillator::setFrequency(float freq)
{
    phaseincrement = freq * MAXPHASE / static_cast<float>(SAMPLE_RATE);
}

float oscillator::getOutput(float phaseOffset) const
{
    float p = phase + phaseOffset;
    while (p >= MAXPHASE) p -= MAXPHASE;
    while (p < 0.0f) p += MAXPHASE;
    return lookupLinear(p, waveTable);
}

float oscillator::getOutput() const
{
    return lookupLinear(phase, waveTable);
}

//######################################################################
// BIQUAD FILTER (Direct-Form-II)
struct biquadState
{
    float coef[5]; // b0, b1, b2, a1, a2
    float w[2];
};

biquadFilter::biquadFilter(int stageCount)
{
    stages = stageCount;
    biquadState* s = new biquadState[stages];
    states = static_cast<void*>(s);
    for (int i = 0; i < stages; i++) {
        s[i].coef[0] = 1.0f;
        s[i].coef[1] = 0.0f;
        s[i].coef[2] = 0.0f;
        s[i].coef[3] = 0.0f;
        s[i].coef[4] = 0.0f;
        s[i].w[0] = 0.0f;
        s[i].w[1] = 0.0f;
    }
}

biquadFilter::~biquadFilter()
{
    biquadState* sp = static_cast<biquadState*>(states);
    delete[] sp;
}

void biquadFilter::setCoef(const float* coef)
{
    biquadState* sp = static_cast<biquadState*>(states);
    for (int i = 0; i < stages; i++) {
        for (int n = 0; n < 5; n++) {
            sp[i].coef[n] = coef[(5 * i) + n];
        }
    }
}

void biquadFilter::reset()
{
    biquadState* sp = static_cast<biquadState*>(states);
    for (int i = 0; i < stages; i++) {
        sp[i].w[0] = 0.0f;
        sp[i].w[1] = 0.0f;
    }
}

void biquadFilter::process(const float* in, float* out, int sampleCount)
{
    biquadState* sp = static_cast<biquadState*>(states);
    for (int i = 0; i < sampleCount; i++) {
        float input = in[i];
        for (int s = 0; s < stages; s++) {
            float temp = input + sp[s].coef[3] * sp[s].w[0] + sp[s].coef[4] * sp[s].w[1];
            input = temp * sp[s].coef[0] + sp[s].coef[1] * sp[s].w[0] + sp[s].coef[2] * sp[s].w[1];
            sp[s].w[1] = sp[s].w[0];
            sp[s].w[0] = temp;
        }
        out[i] = input;
    }
}

float biquadFilter::process(float in)
{
    biquadState* sp = static_cast<biquadState*>(states);
    float input = in;
    for (int s = 0; s < stages; s++) {
        float temp = input + sp[s].coef[3] * sp[s].w[0] + sp[s].coef[4] * sp[s].w[1];
        input = temp * sp[s].coef[0] + sp[s].coef[1] * sp[s].w[0] + sp[s].coef[2] * sp[s].w[1];
        sp[s].w[1] = sp[s].w[0];
        sp[s].w[0] = temp;
    }
    return input;
}

//######################################################################
// FRACTIONAL DELAY (with PSRAM / External Scratch Pool support)
fractionalDelay::fractionalDelay()
{
    bufflength = 0;
    writeIndex = 0;
    buffer = nullptr;
    ownsBuffer = false;
    sampleCountPerMs = static_cast<float>(SAMPLE_RATE) / 1000.0f;
    maxdelay = 0.0f;
}

bool fractionalDelay::init(float maxDelayInMs)
{
    if (buffer != nullptr) {
        return false;
    }

    maxdelay = maxDelayInMs;
    sampleCountPerMs = static_cast<float>(SAMPLE_RATE) / 1000.0f;
    bufflength = static_cast<int>(ceilf(maxDelayInMs * sampleCountPerMs)) + 2;

#if defined(BOARD_HAS_PSRAM) && !defined(SIM_HOST)
    if (psramFound()) {
        buffer = static_cast<float*>(ps_malloc(static_cast<size_t>(bufflength) * sizeof(float)));
    }
#endif
    if (buffer == nullptr) {
        buffer = static_cast<float*>(malloc(static_cast<size_t>(bufflength) * sizeof(float)));
    }

    if (buffer != nullptr) {
        ownsBuffer = true;
        clear();
        return true;
    }
    bufflength = 0;
    return false;
}

bool fractionalDelay::initExternal(float* extBuf, int extBufSamples)
{
    if (extBuf == nullptr || extBufSamples < 4) {
        return false;
    }
    if (ownsBuffer && buffer != nullptr) {
        free(buffer);
    }
    buffer = extBuf;
    ownsBuffer = false;
    bufflength = extBufSamples;
    sampleCountPerMs = static_cast<float>(SAMPLE_RATE) / 1000.0f;
    maxdelay = static_cast<float>(bufflength - 2) / sampleCountPerMs;
    writeIndex = 0;
    clear();
    return true;
}

void fractionalDelay::clear()
{
    if (buffer != nullptr && bufflength > 0) {
        memset(buffer, 0, static_cast<size_t>(bufflength) * sizeof(float));
    }
    writeIndex = 0;
}

fractionalDelay::~fractionalDelay()
{
    if (ownsBuffer && buffer != nullptr) {
        free(buffer);
    }
    buffer = nullptr;
}

void fractionalDelay::write(float sample)
{
    if (buffer == nullptr || bufflength <= 0) return;
    writeIndex++;
    if (writeIndex >= bufflength) {
        writeIndex = 0;
    }
    buffer[writeIndex] = sample;
}

float fractionalDelay::read(float delayInMs) const
{
    return readSamples(sampleCountPerMs * delayInMs);
}

float fractionalDelay::readSamples(float delaySamples) const
{
    if (buffer == nullptr || bufflength <= 2) return 0.0f;
    if (delaySamples < 0.0f) delaySamples = 0.0f;
    if (delaySamples > static_cast<float>(bufflength - 2)) {
        delaySamples = static_cast<float>(bufflength - 2);
    }

    float indexpos = static_cast<float>(writeIndex) - delaySamples;
    if (indexpos < 0.0f) {
        indexpos += static_cast<float>(bufflength);
    }

    int index0 = static_cast<int>(indexpos);
    if (index0 >= bufflength) index0 -= bufflength;
    float frac = indexpos - static_cast<float>(index0);
    int index1 = index0 + 1;
    if (index1 >= bufflength) index1 = 0;

    return buffer[index0] + frac * (buffer[index1] - buffer[index0]);
}

//######################################################################
// WAVESHAPER
waveShaper::waveShaper()
{
    for (int i = 0; i < 256; i++) {
        float x = (static_cast<float>(i) - 127.5f) / 127.5f;
        transferFunctionTable[i] = 2.0f / (1.0f + expf(-6.0f * x)) - 1.0f;
    }
}

float waveShaper::process(float in)
{
    float val = (in + 1.0f) * 127.5f;
    if (val < 0.0f) val = 0.0f;
    if (val > 255.0f) val = 255.0f;
    return lookupLinear(val, transferFunctionTable);
}

void waveShaper::process(float* in, float* out, int sampleCount)
{
    for (int i = 0; i < sampleCount; i++) {
        out[i] = process(in[i]);
    }
}

//######################################################################
// RC HIGH-PASS FILTER
rcHiPass::rcHiPass()
{
    vc = 0.0f;
    setCutOff(20.0f);
}

void rcHiPass::setTimeConstant(float val)
{
    tc = (val > 1e-6f) ? val : 1e-6f;
}

void rcHiPass::setCutOff(float val)
{
    if (val < 1.0f) val = 1.0f;
    if (val > 18000.0f) val = 18000.0f;
    tc = 1.0f / (6.2831853f * val);
}

float rcHiPass::process(float in)
{
    float alpha = 1.0f / (1.0f + tc * static_cast<float>(SAMPLE_RATE));
    vc += (in - vc) * alpha;
    return in - vc;
}

void rcHiPass::process(float* in, float* out, int sampleCount)
{
    float alpha = 1.0f / (1.0f + tc * static_cast<float>(SAMPLE_RATE));
    for (int i = 0; i < sampleCount; i++) {
        vc += (in[i] - vc) * alpha;
        out[i] = in[i] - vc;
    }
}

//######################################################################
// RC LOW-PASS FILTER
rcLoPass::rcLoPass()
{
    vc = 0.0f;
    setCutOff(1000.0f);
}

void rcLoPass::setTimeConstant(float val)
{
    tc = (val > 1e-6f) ? val : 1e-6f;
}

void rcLoPass::setCutOff(float val)
{
    if (val < 1.0f) val = 1.0f;
    if (val > 18000.0f) val = 18000.0f;
    tc = 1.0f / (6.2831853f * val);
}

float rcLoPass::process(float in)
{
    float alpha = 1.0f / (1.0f + tc * static_cast<float>(SAMPLE_RATE));
    vc += (in - vc) * alpha;
    return vc;
}

void rcLoPass::process(float* in, float* out, int sampleCount)
{
    float alpha = 1.0f / (1.0f + tc * static_cast<float>(SAMPLE_RATE));
    for (int i = 0; i < sampleCount; i++) {
        vc += (in[i] - vc) * alpha;
        out[i] = vc;
    }
}

//######################################################################
// SIMPLE TONE (Big Muff passive RC tilt stack)
simpleTone::simpleTone()
{
    tone = 0.5f;
    hiPass.setTimeConstant(0.0001078f); // R=22k, C=4.9nF
    loPass.setTimeConstant(0.0003900f); // R=39k, C=10nF
}

void simpleTone::setTone(float val)
{
    tone = val;
}

float simpleTone::process(float in)
{
    return tone * hiPass.process(in) + (1.0f - tone) * loPass.process(in);
}

void simpleTone::process(float* in, float* out, int sampleCount)
{
    for (int i = 0; i < sampleCount; i++) {
        out[i] = tone * hiPass.process(in[i]) + (1.0f - tone) * loPass.process(in[i]);
    }
}

//######################################################################
// NOISE GATE
noiseGate::noiseGate()
{
    envelope = 0.0f;
    setThreshold(0.0f);
    lpf = new biquadFilter(2);

    // 4th order 20 Hz LPF @ 44.1 kHz
    const float co[] = {
        0.000002152381733479521f, 0.000004304763466959042f, 0.000002152381733479521f,
        1.9947405124091158f, -0.9947486108316238f,
        0.0000019073486328125f, 0.000003814697265625f, 0.0000019073486328125f,
        1.997813341671618f, -0.9978214525694677f
    };
    lpf->setCoef(co);
}

noiseGate::~noiseGate()
{
    delete lpf;
    lpf = nullptr;
}

void noiseGate::reset()
{
    envelope = 0.0f;
    if (lpf) lpf->reset();
}

float noiseGate::process(float in)
{
    envelope = 1.41421356f * lpf->process(fabsf(in));
    if (envelope < lowerTh) {
        return 0.0f;
    } else if (envelope < upperTh) {
        return in * (envelope - lowerTh) / (upperTh - lowerTh);
    }
    return in;
}

void noiseGate::process(float* in, float* out, int sampleCount)
{
    for (int i = 0; i < sampleCount; i++) {
        out[i] = process(in[i]);
    }
}

// 0 = -70 dB, 1 = -10 dB
void noiseGate::setThreshold(float val)
{
    if (val < 0.0f) val = 0.0f;
    if (val > 1.0f) val = 1.0f;
    float dB = -70.0f + 60.0f * val;
    upperTh = powf(10.0f, dB / 20.0f);
    lowerTh = powf(10.0f, (dB - 12.0f) / 20.0f);
}
