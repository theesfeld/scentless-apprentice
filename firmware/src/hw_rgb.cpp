#include "hw_rgb.h"
#include "pedal_library.h"
#include "pedal_state.h"
#include "dsp_effects.h"
#include "platform_compat.h"

#include <math.h>
#include <string.h>

#ifndef SIM_HOST
    #include <Arduino.h>
    #include <driver/rmt.h>
    #include <freertos/FreeRTOS.h>
    #include <freertos/task.h>
#endif

namespace HwRgb {

static BoardConfig::RgbColor s_pixels[BoardConfig::RGB_LED_COUNT];
static volatile uint8_t      s_globalCap = 255;

// Non-blocking bench diagnostic test state
enum class TestMode : uint8_t {
    None      = 0,
    Chase     = 1,
    SingleLed = 2
};
static volatile TestMode      s_testMode    = TestMode::None;
static volatile uint32_t      s_testStartMs = 0;
static volatile uint32_t      s_testEndMs   = 0;
static volatile int           s_testLedIdx  = 0;
static BoardConfig::RgbColor  s_testColor   = BoardConfig::COLOR_WHITE;

static inline BoardConfig::RgbColor scaleColor(BoardConfig::RgbColor c, uint8_t scale)
{
    uint16_t s = static_cast<uint16_t>(scale) + 1u;
    return {
        static_cast<uint8_t>((static_cast<uint16_t>(c.r) * s) >> 8),
        static_cast<uint8_t>((static_cast<uint16_t>(c.g) * s) >> 8),
        static_cast<uint8_t>((static_cast<uint16_t>(c.b) * s) >> 8)
    };
}

static inline BoardConfig::RgbColor clampCollarColor(BoardConfig::RgbColor c)
{
    const uint8_t cap = BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS;
    return {
        (c.r > cap) ? cap : c.r,
        (c.g > cap) ? cap : c.g,
        (c.b > cap) ? cap : c.b
    };
}

static void fillCollar(int startIdx, BoardConfig::RgbColor color)
{
    BoardConfig::RgbColor safe = clampCollarColor(color);
    for (int i = 0; i < BoardConfig::RGB_LEDS_PER_COLLAR; i++) {
        int idx = startIdx + i;
        if (idx >= 1 && idx < BoardConfig::RGB_LED_COUNT) {
            s_pixels[idx] = safe;
        }
    }
}

#ifndef SIM_HOST
// ESP32 RMT hardware timing for 800 kHz mixed WS2812B-B-V6 + SK6812-EC20 (GRB order)
// APB clock = 80 MHz, clk_div = 2 -> 40 MHz = 25 ns per RMT tick:
//   T0H = 12 ticks (300 ns), T0L = 38 ticks (950 ns) -> 1250 ns (+50..80 ns margin on both!)
//   T1H = 26 ticks (650 ns), T1L = 26 ticks (650 ns) -> 1300 ns (+50..70 ns margin on both!)
static constexpr rmt_channel_t kRmtChannel = RMT_CHANNEL_0;
static constexpr uint8_t       kRmtClkDiv  = 2;
static constexpr uint16_t      kT0H        = 12;
static constexpr uint16_t      kT0L        = 38;
static constexpr uint16_t      kT1H        = 26;
static constexpr uint16_t      kT1L        = 26;

static constexpr int kTotalBits = BoardConfig::RGB_LED_COUNT * 24;
static rmt_item32_t  s_rmtItems[kTotalBits];
static TaskHandle_t  s_rgbTaskHandle = nullptr;
static bool          s_rmtReady      = false;

static void encodeAndTransmit()
{
    if (!s_rmtReady) return;

    rmt_item32_t bit0 = {{{ kT0H, 1, kT0L, 0 }}};
    rmt_item32_t bit1 = {{{ kT1H, 1, kT1L, 0 }}};

    int idx = 0;
    for (int i = 0; i < BoardConfig::RGB_LED_COUNT; i++) {
        uint32_t grb = (static_cast<uint32_t>(s_pixels[i].g) << 16) |
                       (static_cast<uint32_t>(s_pixels[i].r) << 8)  |
                       (static_cast<uint32_t>(s_pixels[i].b));
        for (int b = 23; b >= 0; b--) {
            s_rmtItems[idx++] = ((grb >> b) & 1u) ? bit1 : bit0;
        }
    }

    rmt_write_items(kRmtChannel, s_rmtItems, kTotalBits, false);
    rmt_wait_tx_done(kRmtChannel, pdMS_TO_TICKS(10));
    ets_delay_us(320);
}
#else
static void encodeAndTransmit()
{
    // Virtual RGB buffer in SIM_HOST; read via getLastPixels()
}
#endif

static void renderTestPattern(uint32_t nowMs)
{
    uint8_t gCap = s_globalCap;
    uint8_t actCap    = static_cast<uint8_t>((static_cast<uint16_t>(BoardConfig::RGB_ACTIVATED_MAX_BRIGHTNESS) * gCap) / 255u);
    uint8_t collarCap = static_cast<uint8_t>((static_cast<uint16_t>(BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS) * gCap) / 255u);

    for (int i = 0; i < BoardConfig::RGB_LED_COUNT; i++) {
        s_pixels[i] = BoardConfig::COLOR_BLACK;
    }

    TestMode mode = s_testMode;
    if (mode == TestMode::Chase) {
        uint32_t elapsed = nowMs - s_testStartMs;
        int step = static_cast<int>(elapsed / 100u);
        if (step >= BoardConfig::RGB_LED_COUNT) {
            s_testMode = TestMode::None;
            return;
        }
        BoardConfig::RgbColor c = BoardConfig::COLOR_WHITE;
        uint8_t cap = collarCap;
        if (step == BoardConfig::RGB_IDX_ACTIVATED) {
            c = BoardConfig::COLOR_WHITE;
            cap = actCap;
        } else if (step < BoardConfig::RGB_IDX_P1_START) {
            c = { 255, 40, 40 };
        } else if (step < BoardConfig::RGB_IDX_P2_START) {
            c = BoardConfig::COLOR_BANK_0;
        } else if (step < BoardConfig::RGB_IDX_P3_START) {
            c = BoardConfig::COLOR_BANK_1;
        } else if (step < BoardConfig::RGB_IDX_P4_START) {
            c = BoardConfig::COLOR_BANK_2;
        } else {
            c = BoardConfig::COLOR_TOGGLE_ON;
        }
        BoardConfig::RgbColor px = scaleColor(c, cap);
        s_pixels[step] = (step == BoardConfig::RGB_IDX_ACTIVATED) ? px : clampCollarColor(px);
    } else if (mode == TestMode::SingleLed) {
        if (static_cast<int32_t>(nowMs - s_testEndMs) >= 0) {
            s_testMode = TestMode::None;
            return;
        }
        int idx = s_testLedIdx;
        if (idx >= 0 && idx < BoardConfig::RGB_LED_COUNT) {
            uint8_t cap = (idx == BoardConfig::RGB_IDX_ACTIVATED) ? actCap : collarCap;
            BoardConfig::RgbColor px = scaleColor(s_testColor, cap);
            s_pixels[idx] = (idx == BoardConfig::RGB_IDX_ACTIVATED) ? px : clampCollarColor(px);
        }
    }

    encodeAndTransmit();
}

void renderFrame(uint32_t nowMs)
{
    if (s_testMode != TestMode::None) {
        renderTestPattern(nowMs);
        if (s_testMode != TestMode::None) return;
    }

    PedalState::RuntimeSnapshot snap;
    PedalState::getSnapshot(snap);

    // Combine global thermal/USB cap with standalone user LED Brightness setting
    uint16_t effCap = (static_cast<uint16_t>(s_globalCap) * static_cast<uint16_t>(snap.ledBrightness)) / 255u;
    uint8_t actCap    = static_cast<uint8_t>((static_cast<uint16_t>(BoardConfig::RGB_ACTIVATED_MAX_BRIGHTNESS) * effCap) / 255u);
    uint8_t collarCap = static_cast<uint8_t>((static_cast<uint16_t>(BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS) * effCap) / 255u);
    if (collarCap > BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS) {
        collarCap = BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS;
    }

    DspEffects::PedalModel* pedal = PedalState::getActiveEngine();

    // 1. LED[0]: Super-Bright Activated Status LED (WS2812B-B-V6 on Main PCB)
    //    CRITICAL INVARIANT: Strictly (0, 0, 0) black immediately when bypassed (and not tuning)!
    if (snap.bypassed && !snap.quickTunerActive) {
        s_pixels[BoardConfig::RGB_IDX_ACTIVATED] = BoardConfig::COLOR_BLACK;
    } else {
        BoardConfig::RgbColor actColor = PedalState::getActivatedLedColor(snap);
        DspEffects::TunerData td = {};
        DspEffects::LooperData ld = {};
        if (pedal && pedal->getTunerData(td)) {
            if (td.valid && td.freqHz > 40.0f) {
                if (fabsf(td.cents) < 5.0f) {
                    actColor = { 0, 255, 70 };    // In tune: Bright Green
                } else if (td.cents < 0.0f) {
                    actColor = { 255, 160, 0 };   // Flat: Amber
                } else {
                    actColor = { 255, 30, 30 };   // Sharp: Red
                }
            } else if (snap.quickTunerActive) {
                actColor = BoardConfig::COLOR_BANK_0; // Ready/listening cyan while tuning
            }
        } else if (!snap.quickTunerActive && pedal && pedal->getLooperData(ld)) {
            switch (ld.state) {
                case DspEffects::LooperState::Recording: actColor = { 255,  24,  24 }; break;
                case DspEffects::LooperState::Playing:   actColor = {  24, 255,  80 }; break;
                case DspEffects::LooperState::Overdub:   actColor = { 255, 170,   0 }; break;
                case DspEffects::LooperState::Stopped:   actColor = {  40, 120, 255 }; break;
                default: break;
            }
        }
        s_pixels[BoardConfig::RGB_IDX_ACTIVATED] = scaleColor(actColor, actCap);
    }

    // 2. LED[1..4]: ENC0 (MAIN) Halo Ring
    //    Tracks active Category color in Play, Cyan in Quick Tuner, breathes in Browse, pulses white-cyan in Settings
    BoardConfig::RgbColor mainCol;
    if (snap.uiMode == PedalState::UiMode::Settings) {
        mainCol = { 180, 240, 255 };
    } else if (snap.quickTunerActive) {
        mainCol = BoardConfig::COLOR_BANK_0;
    } else {
        DspEffects::CategoryId mainCat = snap.browseCategory;
        if (snap.uiMode == PedalState::UiMode::Play) {
            const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(snap.activeSlotIdx);
            mainCat = sl ? sl->recipe.category : DspEffects::CategoryId::Overdrive;
        }
        mainCol = DspEffects::getCategoryInfo(mainCat).color;
    }

    uint8_t mainScale = (snap.bypassed && !snap.quickTunerActive) ? static_cast<uint8_t>(collarCap / 3u) : collarCap;
    if (snap.uiMode != PedalState::UiMode::Play) {
        float pulse = 0.55f + 0.45f * sinf(static_cast<float>(nowMs) * 0.008f);
        mainScale = static_cast<uint8_t>(static_cast<float>(collarCap) * pulse);
    }
    if (mainScale > BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS) {
        mainScale = BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS;
    }
    fillCollar(BoardConfig::RGB_IDX_MAIN_START, scaleColor(mainCol, mainScale));

    // 3. LED[5..20]: ENC1..ENC4 (PARAM 1..4) Halo Rings
    //    Each collar tracks its active bank color (Cyan B1 / Amber B2 / Magenta B3) strictly <= 174!
    static const int kCollarStarts[DspEffects::NUM_PARAM_KNOBS] = {
        BoardConfig::RGB_IDX_P1_START,
        BoardConfig::RGB_IDX_P2_START,
        BoardConfig::RGB_IDX_P3_START,
        BoardConfig::RGB_IDX_P4_START
    };

    for (int k = 0; k < DspEffects::NUM_PARAM_KNOBS; k++) {
        BoardConfig::RgbColor kc = PedalState::getKnobCollarColor(snap, k);
        uint8_t kScale = static_cast<uint8_t>((static_cast<uint16_t>(collarCap) * 82u) / 100u);
        if (snap.bypassed) {
            kScale = static_cast<uint8_t>(collarCap / 4u);
        } else if (snap.highlightedKnob == k && nowMs < snap.highlightUntilMs) {
            // Boost to full collarCap (strictly <= RGB_COLLAR_MAX_BRIGHTNESS = 174!)
            kScale = collarCap;
        }
        if (kScale > BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS) {
            kScale = BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS;
        }
        fillCollar(kCollarStarts[k], scaleColor(kc, kScale));
    }

    encodeAndTransmit();
}

void getLastPixels(BoardConfig::RgbColor out[BoardConfig::RGB_LED_COUNT])
{
    if (!out) return;
    memcpy(out, s_pixels, sizeof(s_pixels));
}

#ifndef SIM_HOST
static void rgb_led_task(void* arg)
{
    (void)arg;
    uint32_t lastRev             = 0xFFFFFFFFu;
    bool     lastHighlightActive = false;
    bool     wasTesting          = false;

    while (true) {
        PedalState::RuntimeSnapshot snap;
        PedalState::getSnapshot(snap);
        uint32_t nowMs = millis();

        if (s_testMode != TestMode::None) {
            wasTesting = true;
            renderFrame(nowMs);
            if (s_testMode == TestMode::None) {
                lastRev = 0xFFFFFFFFu;
                renderFrame(nowMs);
                wasTesting = false;
            }
            ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(33));
            continue;
        }

        bool animating       = (snap.uiMode != PedalState::UiMode::Play);
        bool highlightActive = (snap.highlightedKnob >= 0 && nowMs < snap.highlightUntilMs);

        DspEffects::PedalModel* pedal = PedalState::getActiveEngine();
        DspEffects::TunerData td = {};
        DspEffects::LooperData ld = {};
        bool liveTelemetry = snap.quickTunerActive ||
                             (!snap.bypassed && pedal &&
                              ((pedal->getTunerData(td) && td.valid) || pedal->getLooperData(ld)));

        if (wasTesting || snap.rgbRevision != lastRev || animating || liveTelemetry || (highlightActive != lastHighlightActive)) {
            wasTesting          = false;
            lastRev             = snap.rgbRevision;
            lastHighlightActive = highlightActive;
            renderFrame(nowMs);
        }

        ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS((animating || liveTelemetry) ? 33 : 60));
    }
}

bool begin()
{
    rmt_config_t config = RMT_DEFAULT_CONFIG_TX(static_cast<gpio_num_t>(BoardConfig::PIN_RGB_DATA), kRmtChannel);
    config.clk_div       = kRmtClkDiv;
    config.mem_block_num = 2;

    if (rmt_config(&config) != ESP_OK) return false;
    if (rmt_driver_install(config.channel, 0, 0) != ESP_OK) return false;
    s_rmtReady = true;

    for (int i = 0; i < BoardConfig::RGB_LED_COUNT; i++) {
        s_pixels[i] = BoardConfig::COLOR_BLACK;
    }
    encodeAndTransmit();

    xTaskCreatePinnedToCore(
        rgb_led_task,
        "rgb_rmt",
        3072,
        nullptr,
        BoardConfig::PRIO_RGB_LED,
        &s_rgbTaskHandle,
        BoardConfig::CORE_UI
    );
    return true;
}

void forceRefreshNow()
{
    if (s_rgbTaskHandle != nullptr) {
        xTaskNotifyGive(s_rgbTaskHandle);
    }
}
#else
bool begin()
{
    for (int i = 0; i < BoardConfig::RGB_LED_COUNT; i++) {
        s_pixels[i] = BoardConfig::COLOR_BLACK;
    }
    return true;
}

void forceRefreshNow()
{
    renderFrame(millis());
}
#endif

void setGlobalBrightnessCap(uint8_t maxScale)
{
    s_globalCap = maxScale;
    forceRefreshNow();
}

uint8_t getGlobalBrightnessCap()
{
    return s_globalCap;
}

void startTestChase()
{
    s_testStartMs = millis();
    s_testMode    = TestMode::Chase;
    forceRefreshNow();
}

void startTestSingleLed(int ledIndex, BoardConfig::RgbColor color, uint32_t durationMs)
{
    if (ledIndex < 0 || ledIndex >= BoardConfig::RGB_LED_COUNT) return;
    s_testLedIdx  = ledIndex;
    s_testColor   = color;
    s_testStartMs = millis();
    s_testEndMs   = s_testStartMs + durationMs;
    s_testMode    = TestMode::SingleLed;
    forceRefreshNow();
}

void stopTestMode()
{
    s_testMode = TestMode::None;
    forceRefreshNow();
}

bool isTestModeActive()
{
    return s_testMode != TestMode::None;
}

} // namespace HwRgb
