#include "codec.h"
#include <Arduino.h>

// ES8388 Register Map (Everest Semiconductor ES8388 Rev 5.0)
#define ES8388_CONTROL1         0x00
#define ES8388_CONTROL2         0x01
#define ES8388_CHIPPOWER        0x02
#define ES8388_ADCPOWER         0x03
#define ES8388_DACPOWER         0x04
#define ES8388_CHIPLOPOW1       0x05
#define ES8388_CHIPLOPOW2       0x06
#define ES8388_ANAVOLMANAG      0x07
#define ES8388_MASTERMODE       0x08

// ADC Registers
#define ES8388_ADCCONTROL1      0x09
#define ES8388_ADCCONTROL2      0x0a
#define ES8388_ADCCONTROL3      0x0b
#define ES8388_ADCCONTROL4      0x0c
#define ES8388_ADCCONTROL5      0x0d
#define ES8388_ADCCONTROL6      0x0e
#define ES8388_ADCCONTROL7      0x0f
#define ES8388_ADCCONTROL8      0x10
#define ES8388_ADCCONTROL9      0x11
#define ES8388_ADCCONTROL10     0x12
#define ES8388_ADCCONTROL11     0x13
#define ES8388_ADCCONTROL12     0x14
#define ES8388_ADCCONTROL13     0x15
#define ES8388_ADCCONTROL14     0x16

// DAC Registers
#define ES8388_DACCONTROL1      0x17
#define ES8388_DACCONTROL2      0x18
#define ES8388_DACCONTROL3      0x19
#define ES8388_DACCONTROL4      0x1a
#define ES8388_DACCONTROL5      0x1b
#define ES8388_DACCONTROL6      0x1c
#define ES8388_DACCONTROL7      0x1d
#define ES8388_DACCONTROL8      0x1e
#define ES8388_DACCONTROL9      0x1f
#define ES8388_DACCONTROL10     0x20
#define ES8388_DACCONTROL11     0x21
#define ES8388_DACCONTROL12     0x22
#define ES8388_DACCONTROL13     0x23
#define ES8388_DACCONTROL14     0x24
#define ES8388_DACCONTROL15     0x25
#define ES8388_DACCONTROL16     0x26
#define ES8388_DACCONTROL17     0x27
#define ES8388_DACCONTROL18     0x28
#define ES8388_DACCONTROL19     0x29
#define ES8388_DACCONTROL20     0x2a
#define ES8388_DACCONTROL21     0x2b
#define ES8388_DACCONTROL22     0x2c
#define ES8388_DACCONTROL23     0x2d
#define ES8388_DACCONTROL24     0x2e
#define ES8388_DACCONTROL25     0x2f
#define ES8388_DACCONTROL26     0x30
#define ES8388_DACCONTROL27     0x31
#define ES8388_DACCONTROL28     0x32
#define ES8388_DACCONTROL29     0x33
#define ES8388_DACCONTROL30     0x34

static TwoWire*          _expanderWire = nullptr;
static TwoWire*          _codecWire    = nullptr;
static SemaphoreHandle_t _i2cMutex     = nullptr;

static inline bool lockI2c(TickType_t timeoutTicks = pdMS_TO_TICKS(50))
{
    if (_i2cMutex == nullptr) return true;
    return (xSemaphoreTake(_i2cMutex, timeoutTicks) == pdTRUE);
}

static inline void unlockI2c()
{
    if (_i2cMutex != nullptr) {
        xSemaphoreGive(_i2cMutex);
    }
}

static bool probeI2cAddress(TwoWire* wire, uint8_t addr)
{
    if (wire == nullptr) return false;
    wire->beginTransmission(addr);
    return (wire->endTransmission(true) == 0);
}

SemaphoreHandle_t codecGetI2cMutex()
{
    return _i2cMutex;
}

TwoWire* codecGetExpanderWire()
{
    return _expanderWire;
}

TwoWire* codecGetCodecWire()
{
    return _codecWire;
}

bool codecBusInit(int sdaPin, int sclPin, uint32_t frequency)
{
    if (_i2cMutex == nullptr) {
        _i2cMutex = xSemaphoreCreateMutex();
    }
    _expanderWire = &Wire;
    _codecWire    = &Wire;

    if (!lockI2c()) return false;
    bool ok = _expanderWire->begin(sdaPin, sclPin, frequency);
    _expanderWire->setTimeOut(20);
    unlockI2c();
    return ok;
}

bool codecDetectES8388Batch(uint8_t esAddr, int altSdaPin, int altSclPin, uint32_t frequency, bool* outIsAltBatch)
{
    if (outIsAltBatch != nullptr) *outIsAltBatch = false;
    if (_expanderWire == nullptr) return false;

    if (!lockI2c()) return false;

    // 1. Probe standard ESP32-A1S (2974) shared bus (GPIO18/23)
    if (probeI2cAddress(_expanderWire, esAddr)) {
        _codecWire = _expanderWire;
        unlockI2c();
        return true;
    }

    // 2. Fallback: probe later ESP32-A1S (3378/B238) internal bus (GPIO33/32) on Wire1
    // Note: Wire(0) on (18, 23) stays dedicated to the TCA9555 encoder expander!
    if (Wire1.begin(altSdaPin, altSclPin, frequency)) {
        Wire1.setTimeOut(20);
        if (probeI2cAddress(&Wire1, esAddr)) {
            _codecWire = &Wire1;
            if (outIsAltBatch != nullptr) *outIsAltBatch = true;
            unlockI2c();
            return true;
        }
    }

    // Default back to primary bus so subsequent attempts remain safe
    _codecWire = _expanderWire;
    unlockI2c();
    return false;
}

// ============================================================================
// ES8388 Codec Implementation (100% Mutex-Protected)
// ============================================================================

bool ES8388Codec::writeReg(uint8_t reg, uint16_t val)
{
    if (_codecWire == nullptr) return false;
    if (!lockI2c()) return false;

    _codecWire->beginTransmission(static_cast<uint8_t>(i2cAddress));
    _codecWire->write(reg);
    _codecWire->write(static_cast<uint8_t>(val & 0xFF));
    bool ok = (0 == _codecWire->endTransmission(true));

    unlockI2c();
    return ok;
}

uint16_t ES8388Codec::readReg(uint8_t reg)
{
    if (_codecWire == nullptr) return 0;
    if (!lockI2c()) return 0;

    _codecWire->beginTransmission(static_cast<uint8_t>(i2cAddress));
    _codecWire->write(reg);
    _codecWire->endTransmission(false);

    uint16_t val = 0u;
    if (1 == _codecWire->requestFrom(static_cast<uint8_t>(i2cAddress), static_cast<uint8_t>(1), static_cast<uint8_t>(true))) {
        val = static_cast<uint16_t>(_codecWire->read());
    }

    unlockI2c();
    return val;
}

bool ES8388Codec::init(int address)
{
    outCorrectionGain = 1.05924f; // Compensate -0.5 dB ceiling of always-on ALC
    i2cAddress = address;
    bool res = true;

    // Step-by-step ES8388 init (verified against Blackstomp codec.cpp & ES8388 Rev 5.0)
    res &= writeReg(ES8388_MASTERMODE, 0x00); // Slave mode
    delay(10);

    res &= writeReg(ES8388_CHIPPOWER, 0xF3);  // Power down DEM and STM
    delay(10);

    res &= writeReg(ES8388_DACCONTROL21, 0x80); // Same LRCK for ADC & DAC
    delay(10);

    res &= writeReg(ES8388_CONTROL1, 0x05);   // Play & Record mode
    delay(10);

    res &= writeReg(ES8388_CONTROL2, 0x40);   // Power up analog & Ibias
    delay(10);

    res &= writeReg(ES8388_ADCPOWER, 0x00);   // Power up ADC & analog inputs

    // Enable ONLY LOUT1/ROUT1 (ESP32-A1S Pin 26 SPOLN & Pin 24 SPORN)
    // HPOUTL/HPOUTR (LOUT2/ROUT2) remain powered off per BLACKSTOMP_PIN_CONTRACT.md
    res &= writeReg(ES8388_DACPOWER, 0x30);

    // ADC Input Selection & Anti-Clipping ALC Setup
    if (getInputMode() == 0) { // IM_LR -> LIN2 (LINEINL Pin 22) & RIN2 (LINEINR Pin 21)
        res &= writeReg(ES8388_ADCCONTROL2, 0x50);  // LINSEL=LIN2, RINSEL=RIN2
        res &= writeReg(ES8388_ADCCONTROL3, 0x02);  // Stereo, ASDOUT normal
        res &= writeReg(ES8388_ADCCONTROL10, 0xC8); // ALC L+R, MAXGAIN=-0.5dB, MINGAIN=-12dB
        res &= writeReg(ES8388_ADCCONTROL11, 0xA0); // Target=-1.5dB, hold=0
        res &= writeReg(ES8388_ADCCONTROL12, 0x12); // Ramp up 182us, ramp down 90.8us
        res &= writeReg(ES8388_ADCCONTROL13, 0x06); // ALC mode, peak window 96 samples
        res &= writeReg(ES8388_ADCCONTROL14, 0x00); // Hardware noise gate off
    } else { // IM_LMIC
        res &= writeReg(ES8388_ADCCONTROL2, 0x74);
        res &= writeReg(ES8388_ADCCONTROL3, 0x02);
        res &= writeReg(ES8388_ADCCONTROL10, 0x58);
        res &= writeReg(ES8388_ADCCONTROL11, 0xA0);
        res &= writeReg(ES8388_ADCCONTROL12, 0x12);
        res &= writeReg(ES8388_ADCCONTROL13, 0x06);
        res &= writeReg(ES8388_ADCCONTROL14, 0x01);
    }

    res &= writeReg(ES8388_ADCCONTROL1, 0x00); // 0 dB PGA initial
    res &= writeReg(ES8388_ADCCONTROL4, 0x20); // I2S 24-bit, LR inverted
    res &= writeReg(ES8388_ADCCONTROL5, 0x23); // MCLK/LRCK = 384, double speed
    res &= writeReg(ES8388_ADCCONTROL8, 0x00); // ADC Digital Vol L = 0 dB
    res &= writeReg(ES8388_ADCCONTROL9, 0x00); // ADC Digital Vol R = 0 dB

    // DAC Setup
    res &= writeReg(ES8388_DACCONTROL1, 0x40); // I2S 24-bit, LR inverted
    res &= writeReg(ES8388_DACCONTROL2, 0x23); // MCLK/LRCK = 384, double speed
    res &= writeReg(ES8388_DACCONTROL4, 0x00); // DAC Digital Vol L = 0 dB
    res &= writeReg(ES8388_DACCONTROL5, 0x00); // DAC Digital Vol R = 0 dB

    // Output Mixer Setup (Post-PGA analog input available for bypass; initially WET DAC only)
    res &= writeReg(ES8388_DACCONTROL16, 0x1B); // LMIXSEL=LIN post-PGA, RMIXSEL=RIN post-PGA
    res &= writeReg(ES8388_DACCONTROL17, 0x90); // LD2LO=1, LI2LO=0, 0 dB
    res &= writeReg(ES8388_DACCONTROL20, 0x90); // RD2RO=1, RI2RO=0, 0 dB

    // Output Volume Defaults (0 dB before optimizeConversion)
    res &= writeReg(ES8388_DACCONTROL24, 0x1E); // LOUT1VOL
    res &= writeReg(ES8388_DACCONTROL25, 0x1E); // ROUT1VOL
    res &= writeReg(ES8388_DACCONTROL26, 0x00); // LOUT2VOL muted
    res &= writeReg(ES8388_DACCONTROL27, 0x00); // ROUT2VOL muted

    // Default hot-humbucker-friendly conversion range (range=1: +6 dB PGA / -6 dB Out = 1.41 Vpp FS)
    // User can adjust 0..4 via Utility pedal or CLI GAIN command
    optimizeConversion(1);

    // Power up DEM and STM
    res &= writeReg(ES8388_CHIPPOWER, 0x00);
    return res;
}

bool ES8388Codec::setOutVol(int vol)
{
    if (vol < 0)  vol = 0;
    if (vol > 30) vol = 30;
    bool res = true;
    res &= writeReg(ES8388_DACCONTROL24, static_cast<uint16_t>(vol)); // LOUT1VOL (SPOLN)
    res &= writeReg(ES8388_DACCONTROL25, static_cast<uint16_t>(vol)); // ROUT1VOL (SPORN)
    return res;
}

int ES8388Codec::getOutVol()
{
    return static_cast<int>(readReg(ES8388_DACCONTROL24));
}

bool ES8388Codec::setInGain(int gain)
{
    if (gain < 0) gain = 0;
    if (gain > 8) gain = 8;
    uint8_t temp = static_cast<uint8_t>(readReg(ES8388_ADCCONTROL1));

    if (getInputMode() == 0) {
        temp = static_cast<uint8_t>((gain << 4) | gain);
    } else {
        temp = static_cast<uint8_t>((temp & 0x0F) | (gain << 4));
    }
    return writeReg(ES8388_ADCCONTROL1, temp);
}

int ES8388Codec::getInGain()
{
    uint8_t temp = static_cast<uint8_t>(readReg(ES8388_ADCCONTROL1));
    return static_cast<int>((temp & 0xF0) >> 4);
}

void ES8388Codec::optimizeConversion(int range)
{
    static const int ingain[5] = { 0,  2,  4,  6,  8 }; // 0, +6, +12, +18, +24 dB
    static const int outvol[5] = { 30, 26, 22, 18, 14 }; // 0, -6, -12, -18, -24 dB
    if (range < 0) range = 0;
    if (range > 4) range = 4;
    setOutVol(outvol[range]);
    setInGain(ingain[range]);
}

uint8_t ES8388Codec::getMicGain()
{
    if (getInputMode() == 1) {
        return static_cast<uint8_t>(0x0F & readReg(ES8388_ADCCONTROL1));
    }
    return 0;
}

bool ES8388Codec::setMicGain(uint8_t gain)
{
    if (getInputMode() == 1) {
        if (gain > 8) gain = 8;
        uint8_t temp = static_cast<uint8_t>(readReg(ES8388_ADCCONTROL1));
        temp = static_cast<uint8_t>((temp & 0xF0) | gain);
        return writeReg(ES8388_ADCCONTROL1, temp);
    }
    return false;
}

int ES8388Codec::getMicNoiseGate()
{
    if (getInputMode() == 1) {
        uint8_t temp = static_cast<uint8_t>(readReg(ES8388_ADCCONTROL14));
        return static_cast<int>(temp >> 3);
    }
    return 0;
}

bool ES8388Codec::setMicNoiseGate(int gate)
{
    if (getInputMode() == 1) {
        if (gate < 0)  gate = 0;
        if (gate > 32) gate = 32;
        if (gate > 0) {
            uint8_t temp = static_cast<uint8_t>(((gate - 1) << 3) | 1);
            return writeReg(ES8388_ADCCONTROL14, temp);
        }
        return writeReg(ES8388_ADCCONTROL14, 0);
    }
    return false;
}

bool ES8388Codec::analogBypass(bool bypass, BYPASS_MODE bm)
{
    bool res = true;
    if (bypass) {
        if (muteLeftAdcIn  && ((bm == BM_LR) || (bm == BM_L))) *muteLeftAdcIn  = true;
        if (muteRightAdcIn && ((bm == BM_LR) || (bm == BM_R))) *muteRightAdcIn = true;

        if ((bm == BM_LR) || (bm == BM_L)) {
            res &= writeReg(ES8388_DACCONTROL17, 0x50); // LD2LO=0, LI2LO=1 (0 dB analog bypass)
        }
        if ((bm == BM_LR) || (bm == BM_R)) {
            res &= writeReg(ES8388_DACCONTROL20, 0x50); // RD2RO=0, RI2RO=1 (0 dB analog bypass)
        }
    } else {
        if (muteLeftAdcIn  && ((bm == BM_LR) || (bm == BM_L))) *muteLeftAdcIn  = false;
        if (muteRightAdcIn && ((bm == BM_LR) || (bm == BM_R))) *muteRightAdcIn = false;

        if ((bm == BM_LR) || (bm == BM_L)) {
            res &= writeReg(ES8388_DACCONTROL17, 0x90); // LD2LO=1, LI2LO=0 (0 dB wet DAC)
        }
        if ((bm == BM_LR) || (bm == BM_R)) {
            res &= writeReg(ES8388_DACCONTROL20, 0x90); // RD2RO=1, RI2RO=0 (0 dB wet DAC)
        }
    }
    return res;
}

bool ES8388Codec::analogSoftBypass(bool bypass, BYPASS_MODE bm)
{
    bool res = true;
    if (bypass) {
        if (muteLeftAdcIn  && ((bm == BM_LR) || (bm == BM_L))) *muteLeftAdcIn  = true;
        if (muteRightAdcIn && ((bm == BM_LR) || (bm == BM_R))) *muteRightAdcIn = true;

        if ((bm == BM_LR) || (bm == BM_L)) {
            res &= writeReg(ES8388_DACCONTROL17, 0xD0); // LD2LO=1, LI2LO=1 (dry + decaying wet trails)
        }
        if ((bm == BM_LR) || (bm == BM_R)) {
            res &= writeReg(ES8388_DACCONTROL20, 0xD0); // RD2RO=1, RI2RO=1 (dry + decaying wet trails)
        }
    } else {
        if (muteLeftAdcIn  && ((bm == BM_LR) || (bm == BM_L))) *muteLeftAdcIn  = false;
        if (muteRightAdcIn && ((bm == BM_LR) || (bm == BM_R))) *muteRightAdcIn = false;

        if ((bm == BM_LR) || (bm == BM_L)) {
            res &= writeReg(ES8388_DACCONTROL17, 0x90); // LD2LO=1, LI2LO=0 (wet DAC)
        }
        if ((bm == BM_LR) || (bm == BM_R)) {
            res &= writeReg(ES8388_DACCONTROL20, 0x90); // RD2RO=1, RI2RO=0 (wet DAC)
        }
    }
    return res;
}
