#ifndef CODEC_H_
#define CODEC_H_

#include <inttypes.h>
#include <Wire.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>

typedef enum
{
    DT_ESP32_A1S_AC101,
    DT_ESP32_A1S_ES8388,
    DT_WROVER_WM8776
} DEVICE_TYPE;

typedef enum
{
    BM_LR,  // bypass both L and R channels (default)
    BM_L,   // bypass L channel only
    BM_R    // bypass R channel only
} BYPASS_MODE;

// Initialize primary shared I2C bus (SDA=18, SCL=23 @ 100 kHz) and create i2cMutex
bool codecBusInit(int sdaPin, int sclPin, uint32_t frequency);

// Probe ES8388 @ 0x10 on primary bus (18, 23); if absent, probe alt batch (33, 32) on Wire1.
// Returns true if an ES8388 responded on either bus.
bool codecDetectES8388Batch(uint8_t esAddr, int altSdaPin, int altSclPin, uint32_t frequency, bool* outIsAltBatch);

// Shared FreeRTOS mutex protecting I2C bus transactions (ES8388 + TCA9555/MCP23017)
SemaphoreHandle_t codecGetI2cMutex();

// Primary I2C bus (GPIO18/23) where TCA9555/MCP23017 (0x20) always resides
TwoWire* codecGetExpanderWire();

// Active I2C bus where ES8388 (0x10) responded (Wire on 2974 batch, Wire1 on 3378/B238 batch)
TwoWire* codecGetCodecWire();

// Base codec interface
class codec
{
  protected:
    int i2cAddress;
    virtual bool writeReg(uint8_t reg, uint16_t val) { return false; }
    virtual uint16_t readReg(uint8_t reg) { return 0; }

  private:
    int inmode;

  public:
    float outCorrectionGain;
    volatile bool* muteLeftAdcIn;
    volatile bool* muteRightAdcIn;

    codec() : i2cAddress(0), inmode(0), outCorrectionGain(1.0f),
              muteLeftAdcIn(nullptr), muteRightAdcIn(nullptr) {}
    virtual ~codec() {}

    virtual bool init(int address) { return false; }

    // mode 0: L+R (LIN2/RIN2), mode 1: L+MIC
    bool setInputMode(int mode) { inmode = mode; return true; }
    int  getInputMode() const { return inmode; }

    // vol = 0..30 for ES8388
    virtual bool setOutVol(int vol) { return false; }
    virtual int  getOutVol() { return 0; }

    // gain = 0..8 (0..24 dB in 3 dB steps)
    virtual bool setInGain(int gain) { return false; }
    virtual int  getInGain() { return 0; }

    virtual uint8_t getMicGain() { return 0; }
    virtual bool    setMicGain(uint8_t gain) { return false; }

    virtual int  getMicNoiseGate() { return 0; }
    virtual bool setMicNoiseGate(int gate) { return false; }

    // range: 0..4 (1Vrms, 0.5Vrms, 0.25Vrms, 0.125Vrms, 0.0625Vrms)
    virtual void optimizeConversion(int range = 2) {}

    // Hard analog bypass: routes LIN2/RIN2 -> LOUT1/ROUT1, mutes DAC & DSP ADC input
    virtual bool analogBypass(bool bypass, BYPASS_MODE bm = BM_LR) { return false; }

    // Soft analog bypass (trails): routes LIN2/RIN2 + DAC wet tails -> LOUT1/ROUT1, mutes DSP ADC input
    virtual bool analogSoftBypass(bool bypass, BYPASS_MODE bm = BM_LR) { return false; }
};

// Everest ES8388 Stereo 24-bit Codec (ESP32-A1S v2.3)
class ES8388Codec : public codec
{
  private:
    bool writeReg(uint8_t reg, uint16_t val) override;
    uint16_t readReg(uint8_t reg) override;

  public:
    bool init(int address) override;

    bool setOutVol(int vol) override;
    int  getOutVol() override;

    bool setInGain(int gain) override;
    int  getInGain() override;

    void optimizeConversion(int range) override;

    uint8_t getMicGain() override;
    bool    setMicGain(uint8_t gain) override;

    int  getMicNoiseGate() override;
    bool setMicNoiseGate(int gate) override;

    bool analogBypass(bool bypass, BYPASS_MODE bm = BM_LR) override;
    bool analogSoftBypass(bool bypass, BYPASS_MODE bm = BM_LR) override;
};

#endif
