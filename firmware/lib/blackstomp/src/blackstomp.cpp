/*!
 *  @file       blackstomp.cpp
 *  Project     Blackstomp Audio Engine (Adapted for Scentless Apprentice)
 *  @author     Hasan Murod (Original) / Scentless Apprentice Firmware Team
 *  @license    MIT
 */

#ifndef SIM_HOST
#include "blackstomp.h"
#include "driver/i2s.h"
#include "esp_task_wdt.h"
#include <math.h>
#include <atomic>

// ESP32-A1S v2.3 ES8388 I2S Pinout (locked to docs/BLACKSTOMP_PIN_CONTRACT.md)
#define SA_I2S_NUM          (I2S_NUM_0)
#define SA_I2S_BCK_2974     (GPIO_NUM_5)   // Standard 2974 batch
#define SA_I2S_BCK_3378     (GPIO_NUM_27)  // Alt 3378/B238 batch
#define SA_I2S_WS           (GPIO_NUM_25)
#define SA_I2S_DO           (GPIO_NUM_26)
#define SA_I2S_DI           (GPIO_NUM_35)

#define SA_I2C_SDA_PRIMARY  (18)
#define SA_I2C_SCL_PRIMARY  (23)
#define SA_I2C_SDA_ALT      (33)
#define SA_I2C_SCL_ALT      (32)
#define SA_I2C_CLOCK_HZ     (100000)
#define SA_ES8388_ADDR      (0x10)

// Audio frame geometry: 32 stereo frames (64 int32 words = 256 bytes, ~0.725 ms)
#define FRAMELENGTH         (64)
#define SAMPLECOUNT         (FRAMELENGTH / 2)
#define FRAMESIZE           (FRAMELENGTH * 4)
#define DMABUFFERLENGTH     (32)
#define DMABUFFERCOUNT      (2)
#define AUDIO_TASK_PRIO     (10)
#define CROSSFADE_LEN       (662) // ~15 ms cosine fade-out + 15 ms cosine fade-in

static ES8388Codec  _esCodec;
static codec*       _acodec          = &_esCodec;
static bool         _codecIsReady    = false;
static bool         _isAltBatch      = false;
static float        _outCorrectionGain = 1.05924f;
static int          _optimizedRange  = 1;

static volatile bool _muteLeftAdcIn  = false;
static volatile bool _muteRightAdcIn = false;

// Active & pending module pointers for lock-free crossfade swap
struct SwapRequest {
    effectModule* mod;
    void (*onMidpoint)(void*);
    void* ctx;
};
static effectModule* volatile _activeModule = nullptr;
static SwapRequest _pendingReq = { nullptr, nullptr, nullptr };
static std::atomic<bool> _hasPendingSwap{false};

enum class SwapPhase : uint8_t { Idle = 0, FadeOut, FadeIn };

// DMA & DSP working buffers (Core 1 only)
static int32_t inbuffer[FRAMELENGTH];
static int32_t outbuffer[FRAMELENGTH];
static float   inleft[SAMPLECOUNT];
static float   inright[SAMPLECOUNT];
static float   outleft[SAMPLECOUNT];
static float   outright[SAMPLECOUNT];

// Telemetry (read by Core 0 UI/CLI)
static volatile uint32_t _usedTicks       = 0;
static volatile uint32_t _availableTicks  = 1;
static volatile uint32_t _processedFrames = 0;
static volatile uint32_t _audioFps        = 0;
static volatile float    _inPeak          = 0.0f;
static volatile float    _outPeak         = 0.0f;

static void framecounter_task(void* arg)
{
    (void)arg;
    _processedFrames = 0;
    while (true) {
        _audioFps = _processedFrames;
        _processedFrames = 0;
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

static void i2s_task(void* arg)
{
    (void)arg;
    size_t bytesread = 0;
    size_t byteswritten = 0;

    for (int i = 0; i < FRAMELENGTH; i++) {
        outbuffer[i] = 0;
    }
    for (int i = 0; i < SAMPLECOUNT; i++) {
        outleft[i]  = 0.0f;
        outright[i] = 0.0f;
    }

    uint32_t availStart = xthal_get_ccount();
    uint32_t startupFrames = 0;
    const uint32_t startupMuteFrames = 1100; // ~800 ms power-on pop suppression

    SwapPhase swapPhase = SwapPhase::Idle;
    int       swapPos   = 0;
    SwapRequest staged  = { nullptr, nullptr, nullptr };

    float inPeakSmooth  = 0.0f;
    float outPeakSmooth = 0.0f;

    while (true) {
        uint32_t availEnd = xthal_get_ccount();
        uint32_t deltaAvail = availEnd - availStart;
        _availableTicks = (deltaAvail > 0) ? deltaAvail : 1;
        availStart = availEnd;

        i2s_read(SA_I2S_NUM, static_cast<void*>(inbuffer), FRAMESIZE, &bytesread, pdMS_TO_TICKS(20));

        uint32_t usedStart = xthal_get_ccount();

        // Check for pending click-free effect swap
        if (swapPhase == SwapPhase::Idle && _hasPendingSwap.exchange(false, std::memory_order_acq_rel)) {
            staged = _pendingReq;
            if (staged.mod != nullptr) {
                swapPhase = SwapPhase::FadeOut;
                swapPos   = 0;
            }
        }

        // Convert 24-bit left-justified I2S int32 -> normalized float [-1.0, +1.0]
        float blockInPeak = 0.0f;
        if (startupFrames < startupMuteFrames) {
            startupFrames++;
            for (int k = 0; k < SAMPLECOUNT; k++) {
                inleft[k]  = 0.0f;
                inright[k] = 0.0f;
            }
        } else {
            const float invScale = 1.0f / 8388608.0f;
            for (int i = 0, k = 0; k < SAMPLECOUNT; k++, i += 2) {
                if (!_muteLeftAdcIn) {
                    float sL = static_cast<float>(inbuffer[i] >> 8) * invScale;
                    inleft[k] = sL;
                    float aL = fabsf(sL);
                    if (aL > blockInPeak) blockInPeak = aL;
                } else {
                    inleft[k] = 0.0f;
                }

                if (!_muteRightAdcIn) {
                    inright[k] = static_cast<float>(inbuffer[i + 1] >> 8) * invScale;
                } else {
                    inright[k] = 0.0f;
                }
            }
        }

        // Run active DSP effect module
        effectModule* mod = _activeModule;
        if (mod != nullptr) {
            mod->process(inleft, inright, outleft, outright, SAMPLECOUNT);
        } else {
            for (int k = 0; k < SAMPLECOUNT; k++) {
                outleft[k]  = inleft[k];
                outright[k] = inright[k];
            }
        }

        // Apply 15 ms cosine crossfade envelope if swapping modules
        if (swapPhase != SwapPhase::Idle) {
            for (int k = 0; k < SAMPLECOUNT; k++) {
                float gain = 1.0f;
                if (swapPhase == SwapPhase::FadeOut) {
                    float t = static_cast<float>(swapPos) / static_cast<float>(CROSSFADE_LEN);
                    gain = 0.5f * (1.0f + cosf(3.14159265f * t));
                    swapPos++;
                    if (swapPos >= CROSSFADE_LEN) {
                        if (_activeModule && _activeModule != staged.mod) {
                            _activeModule->deInit();
                        }
                        if (staged.onMidpoint) {
                            staged.onMidpoint(staged.ctx);
                        }
                        _activeModule = staged.mod;
                        if (_activeModule) {
                            _activeModule->init();
                        }
                        staged = { nullptr, nullptr, nullptr };
                        swapPhase = SwapPhase::FadeIn;
                        swapPos   = 0;
                    }
                } else if (swapPhase == SwapPhase::FadeIn) {
                    float t = static_cast<float>(swapPos) / static_cast<float>(CROSSFADE_LEN);
                    gain = 0.5f * (1.0f - cosf(3.14159265f * t));
                    swapPos++;
                    if (swapPos >= CROSSFADE_LEN) {
                        swapPhase = SwapPhase::Idle;
                        swapPos   = 0;
                    }
                }
                outleft[k]  *= gain;
                outright[k] *= gain;
            }
        }

        // Convert float -> NaN-safe saturated 24-bit I2S int32 and update peak meters
        float blockOutPeak = 0.0f;
        const float outScale = _outCorrectionGain * 8388607.0f;
        for (int i = 0, k = 0; k < SAMPLECOUNT; k++, i += 2) {
            float ol = isfinite(outleft[k])  ? outleft[k]  : 0.0f;
            float orr = isfinite(outright[k]) ? outright[k] : 0.0f;
            float aOut = fabsf(ol);
            if (aOut > blockOutPeak) blockOutPeak = aOut;

            float sL = ol * outScale;
            if (sL >  8388607.0f) sL =  8388607.0f;
            if (sL < -8388607.0f) sL = -8388607.0f;

            float sR = orr * outScale;
            if (sR >  8388607.0f) sR =  8388607.0f;
            if (sR < -8388607.0f) sR = -8388607.0f;

            outbuffer[i]     = static_cast<int32_t>(sL) << 8;
            outbuffer[i + 1] = static_cast<int32_t>(sR) << 8;
        }

        // Smooth peak meters for Core 0 display
        inPeakSmooth  = (blockInPeak  > inPeakSmooth)  ? blockInPeak  : (inPeakSmooth  * 0.94f);
        outPeakSmooth = (blockOutPeak > outPeakSmooth) ? blockOutPeak : (outPeakSmooth * 0.94f);
        _inPeak  = inPeakSmooth;
        _outPeak = outPeakSmooth;

        _processedFrames++;

        uint32_t usedEnd = xthal_get_ccount();
        _usedTicks = usedEnd - usedStart;

        i2s_write(SA_I2S_NUM, static_cast<void*>(outbuffer), FRAMESIZE, &byteswritten, pdMS_TO_TICKS(20));
    }
}

static void i2s_setup(bool useAltBatch)
{
    i2s_config_t i2s_config = {};
    i2s_config.mode = static_cast<i2s_mode_t>(I2S_MODE_MASTER | I2S_MODE_TX | I2S_MODE_RX);
    i2s_config.sample_rate = SAMPLE_RATE;
    i2s_config.bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT;
    i2s_config.channel_format = I2S_CHANNEL_FMT_RIGHT_LEFT;
    i2s_config.communication_format = I2S_COMM_FORMAT_STAND_I2S;
    i2s_config.intr_alloc_flags = ESP_INTR_FLAG_LEVEL1;
    i2s_config.dma_buf_count = DMABUFFERCOUNT;
    i2s_config.dma_buf_len = DMABUFFERLENGTH;
    i2s_config.use_apll = true;
    i2s_config.tx_desc_auto_clear = true;
    i2s_config.fixed_mclk = 33868800; // Double-speed MCLK/LRCK = 384 @ 44.1 kHz

    // Route 33.8688 MHz MCLK to GPIO0 (CLK_OUT1) for ES8388 Pin 1
    PIN_FUNC_SELECT(PERIPHS_IO_MUX_GPIO0_U, FUNC_GPIO0_CLK_OUT1);
    WRITE_PERI_REG(PIN_CTRL, READ_PERI_REG(PIN_CTRL) & 0xFFFFFFF0);

    i2s_driver_install(SA_I2S_NUM, &i2s_config, 0, nullptr);

    i2s_pin_config_t pin_config = {};
    pin_config.mck_io_num   = I2S_PIN_NO_CHANGE;
    pin_config.bck_io_num   = useAltBatch ? SA_I2S_BCK_3378 : SA_I2S_BCK_2974;
    pin_config.ws_io_num    = SA_I2S_WS;
    pin_config.data_out_num = SA_I2S_DO;
    pin_config.data_in_num  = SA_I2S_DI;

    i2s_set_pin(SA_I2S_NUM, &pin_config);
    i2s_set_clk(SA_I2S_NUM, SAMPLE_RATE, I2S_BITS_PER_SAMPLE_32BIT, I2S_CHANNEL_STEREO);
}

bool blackstompSetup(effectModule* initialModule)
{
    _activeModule = initialModule;
    if (_activeModule) {
        _activeModule->init();
    }

    // 1. Initialize shared I2C bus (GPIO18 SDA, GPIO23 SCL @ 100 kHz) + FreeRTOS mutex
    codecBusInit(SA_I2C_SDA_PRIMARY, SA_I2C_SCL_PRIMARY, SA_I2C_CLOCK_HZ);

    // 2. Auto-detect ESP32-A1S silicon batch (2974 on 18/23 vs 3378/B238 on 33/32)
    bool foundCodec = codecDetectES8388Batch(
        SA_ES8388_ADDR, SA_I2C_SDA_ALT, SA_I2C_SCL_ALT, SA_I2C_CLOCK_HZ, &_isAltBatch
    );

    // 3. Configure I2S with auto-detected BCK pin (GPIO5 or GPIO27) + 33.8688 MHz MCLK on GPIO0
    i2s_setup(_isAltBatch);

    // 4. Initialize ES8388 codec registers over mutex-protected I2C
    _acodec->setInputMode(initialModule ? initialModule->inputMode : IM_LR);
    _acodec->muteLeftAdcIn  = &_muteLeftAdcIn;
    _acodec->muteRightAdcIn = &_muteRightAdcIn;

    bool initOk = false;
    if (foundCodec) {
        initOk = _acodec->init(SA_ES8388_ADDR);
        _outCorrectionGain = _acodec->outCorrectionGain;
        _acodec->optimizeConversion(_optimizedRange);
    }
    _codecIsReady = initOk;

    // 5. Start dedicated Core 1 Real-Time Audio DSP Task (Priority 10)
    xTaskCreatePinnedToCore(i2s_task, "i2s_audio_dsp", 8192, nullptr, AUDIO_TASK_PRIO, nullptr, 1);

    // 6. Lightweight Core 0 audio FPS telemetry counter
    xTaskCreatePinnedToCore(framecounter_task, "audio_fps", 2048, nullptr, 1, nullptr, 0);

    return _codecIsReady;
}

void blackstompSwapModule(effectModule* nextModule, void (*onMidpointSwap)(void*), void* ctx)
{
    if (nextModule == nullptr) return;
    _pendingReq = { nextModule, onMidpointSwap, ctx };
    _hasPendingSwap.store(true, std::memory_order_release);
}

bool analogBypass(bool bypass, BYPASS_MODE bm)
{
    if (!_codecIsReady) {
        if ((bm == BM_LR) || (bm == BM_L)) _muteLeftAdcIn  = bypass;
        if ((bm == BM_LR) || (bm == BM_R)) _muteRightAdcIn = bypass;
        return false;
    }
    return _acodec->analogBypass(bypass, bm);
}

bool analogSoftBypass(bool bypass, BYPASS_MODE bm)
{
    if (!_codecIsReady) {
        if ((bm == BM_LR) || (bm == BM_L)) _muteLeftAdcIn  = bypass;
        if ((bm == BM_LR) || (bm == BM_R)) _muteRightAdcIn = bypass;
        return false;
    }
    return _acodec->analogSoftBypass(bypass, bm);
}

void setOutVol(int vol)
{
    if (_codecIsReady) _acodec->setOutVol(vol);
}

int getOutVol()
{
    return _codecIsReady ? _acodec->getOutVol() : 0;
}

void setInGain(int gain)
{
    if (_codecIsReady) _acodec->setInGain(gain);
}

int getInGain()
{
    return _codecIsReady ? _acodec->getInGain() : 0;
}

void optimizeConversion(int range)
{
    if (range < 0) range = 0;
    if (range > 4) range = 4;
    _optimizedRange = range;
    if (_codecIsReady) {
        _acodec->optimizeConversion(range);
    }
}

int getOptimizedRange()
{
    return _optimizedRange;
}

int getTotalCpuTicks()
{
    return static_cast<int>(_availableTicks);
}

int getUsedCpuTicks()
{
    return static_cast<int>(_usedTicks);
}

float getCpuUsage()
{
    uint32_t avail = _availableTicks;
    if (avail == 0) return 0.0f;
    return static_cast<float>(_usedTicks) / static_cast<float>(avail);
}

int getAudioFps()
{
    return static_cast<int>(_audioFps);
}

float getInputPeak()
{
    return _inPeak;
}

float getOutputPeak()
{
    return _outPeak;
}

bool isCodecReady()
{
    return _codecIsReady;
}

bool isAltEs8388Batch()
{
    return _isAltBatch;
}
#endif // !SIM_HOST
