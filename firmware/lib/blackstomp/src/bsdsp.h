/*!
 *  @file       bsdsp.h
 *  Project     Blackstomp Arduino Library (Adapted for Scentless Apprentice)
 *  @author     Hasan Murod (Original) / Scentless Apprentice Firmware Team
 *  @license    MIT
 */

#ifndef BSDSP_H_
#define BSDSP_H_

#include <stddef.h>
#include "dsptable.h"

// x = ranges from 0.0 to 255.0; table size is 256 (table[0] to table[255])
float lookupLinear(float x, const float* table);

class biquadFilter
{
  private:
    int stages;
    void* states;
  public:
    float process(float in);
    void process(const float* in, float* out, int sampleCount);
    void setCoef(const float* coef); // {b0,b1,b2,a1,a2, ...}
    void reset();

    explicit biquadFilter(int stageCount);
    ~biquadFilter();
};

class fractionalDelay
{
  private:
    int bufflength;
    int writeIndex;
    float* buffer;
    bool ownsBuffer;
    float sampleCountPerMs;
    float maxdelay;

  public:
    fractionalDelay();
    ~fractionalDelay();
    // Dynamically allocates delay buffer (uses PSRAM when available)
    bool init(float maxDelayInMs);
    // Uses a caller-provided static PSRAM/SRAM buffer (zero fragmentation!)
    bool initExternal(float* extBuf, int extBufSamples);
    void clear();
    void write(float sample);
    float read(float delayInMs) const;
    float readSamples(float delaySamples) const;
    float getMaxDelayMs() const { return maxdelay; }
    int   getLength() const { return bufflength; }
};

class oscillator
{
  private:
    float phaseincrement;
    float phase;
    const float* waveTable;

  public:
    oscillator();
    void setFrequency(float freq);
    void setPhase(float p);  // (0.00 <= p <= 255.0)
    void setWaveTable(const float* wtable);
    void update();
    float getOutput(float phaseOffset) const;
    float getOutput() const;
};

class waveShaper
{
  public:
    waveShaper();
    float transferFunctionTable[256];
    void process(float* in, float* out, int sampleCount);
    float process(float in);
};

class rcHiPass
{
  private:
    float vc;
    float tc;
  public:
    rcHiPass();
    void reset() { vc = 0.0f; }
    void setCutOff(float val);
    void setTimeConstant(float val);
    float process(float in);
    void process(float* in, float* out, int sampleCount);
};

class rcLoPass
{
  private:
    float vc;
    float tc;
  public:
    rcLoPass();
    void reset() { vc = 0.0f; }
    void setCutOff(float val);
    void setTimeConstant(float val);
    float process(float in);
    void process(float* in, float* out, int sampleCount);
};

class simpleTone
{
  private:
    float tone;
  public:
    simpleTone();
    rcLoPass loPass;
    rcHiPass hiPass;
    void reset() { loPass.reset(); hiPass.reset(); }
    float process(float in);
    void process(float* in, float* out, int sampleCount);
    void setTone(float val); // 0.0 - 1.0
};

class noiseGate
{
  private:
    biquadFilter* lpf;
    float upperTh;
    float lowerTh;
    float envelope;

  public:
    noiseGate();
    ~noiseGate();
    void reset();
    float process(float in);
    void process(float* in, float* out, int sampleCount);
    void setThreshold(float val); // 0 = -70dB, 1 = -10dB
    float getEnvelope() const { return envelope; }
};

#endif
