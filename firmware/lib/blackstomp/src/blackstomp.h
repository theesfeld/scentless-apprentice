/*!
 *  @file       blackstomp.h
 *  Project     Blackstomp Audio Engine (Adapted for Scentless Apprentice V3)
 *  @author     Hasan Murod (Original) / Scentless Apprentice Firmware Team
 *  @license    MIT
 *
 *  Key Adaptations vs Stock Blackstomp:
 *   - Stock ADC pot scanning (GPIO34/14/13/4) REMOVED
 *   - Stock _auxLed (GPIO15) & _mainLed (GPIO2) REMOVED (no HSPI CS / RGB conflict!)
 *   - Stock button_task (GPIO21/22) REMOVED (no LCD_DC/LCD_RST conflict!)
 *   - Stock EEPROM & BLE REMOVED (WiFi/BT strictly OFF during audio playback!)
 *   - Shared I2C mutex (100 kHz) + ES8388 batch auto-detect (2974 vs 3378/B238)
 *   - Click-free 15 ms cosine crossfade hot-swap with midpoint init()/deInit()
 *   - Denormal flush + NaN/Inf DAC safety guard on Core 1 audio output
 *   - Dual-target compatible with ESP32-A1S hardware AND SIM_HOST native simulator
 */

#ifndef BLACKSTOMP_H_
#define BLACKSTOMP_H_

#define SAMPLE_RATE (44100)

#include "bsdsp.h"
#include "effectmodule.h"

#ifdef SIM_HOST
typedef enum
{
    BM_LR,
    BM_L,
    BM_R
} BYPASS_MODE;
#else
#include "codec.h"
#endif

// Initialize shared I2C bus, auto-detect ES8388 batch, init codec, start Core 1 I2S DSP task
bool blackstompSetup(effectModule* initialModule);

// Request click-free 15 ms cosine crossfade swap to a new effect module (thread-safe from Core 0)
// Optional onMidpointSwap callback runs at the exact zero-gain midpoint before FadeIn.
void blackstompSwapModule(effectModule* nextModule, void (*onMidpointSwap)(void*) = nullptr, void* ctx = nullptr);

// Codec analog gain / conversion range controls (thread-safe via i2cMutex)
void setOutVol(int vol);
int  getOutVol();
void setInGain(int gain);
int  getInGain();
void optimizeConversion(int range = 1);
int  getOptimizedRange();

// ES8388 hardware analog bypass modes (thread-safe via i2cMutex)
// - analogBypass:     Hard buffered bypass (LOUT1/ROUT1 <- LIN2/RIN2, DAC disconnected)
// - analogSoftBypass: Trails spillover bypass (LOUT1/ROUT1 <- LIN2/RIN2 + decaying DAC)
bool analogBypass(bool bypass, BYPASS_MODE bm = BM_LR);
bool analogSoftBypass(bool bypass, BYPASS_MODE bm = BM_LR);

// Real-time DSP telemetry
int   getTotalCpuTicks();
int   getUsedCpuTicks();
float getCpuUsage();
int   getAudioFps();
float getInputPeak();
float getOutputPeak();
bool  isCodecReady();
bool  isAltEs8388Batch();

#endif
