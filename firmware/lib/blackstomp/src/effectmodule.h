/*!
 *  @file       effectmodule.h
 *  Project     Blackstomp Arduino Library (Adapted for Scentless Apprentice)
 *  @author     Hasan Murod (Original) / Scentless Apprentice Firmware Team
 *  @license    MIT
 */

#ifndef EFFECTMODULE_H_
#define EFFECTMODULE_H_

#include <Arduino.h>

typedef enum
{
    IM_LR,    // Line-in L, Line-in R (ES8388 LIN2/RIN2)
    IM_LMIC   // Line-in L, Microphone
} INPUT_MODE;

class effectModule
{
  public:
    String name;
    INPUT_MODE inputMode;

    effectModule();
    virtual ~effectModule();

    virtual void init() {}
    virtual void deInit() {}

    // Real-time audio callback on Core 1 (44.1 kHz, 32-sample frames)
    // MUST NOT call I2C, SPI, RMT, Serial, NVS, or malloc/free!
    virtual void process(float* inLeft, float* inRight, float* outLeft, float* outRight, int sampleCount) = 0;
};

#endif
