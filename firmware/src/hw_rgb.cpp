#include "hw_rgb.h"
#include "pedal_state.h"
#include "dsp_effects.h"

#include <Arduino.h>
#include <driver/rmt.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <math.h>

namespace HwRgb {

// ESP32 RMT hardware timing for 800 kHz WS2812B-B-V6 + SK6812-EC20 (GRB order)
// APB clock = 80 MHz, clk_div = 2 -> 40 MHz = 25 ns per RMT tick:
//   T0H = 14 ticks (350 ns), T0L = 36 ticks (900 ns) -> 1250 ns
//   T1H = 30 ticks (750 ns), T1L = 20 ticks (500 ns) -> 1250 ns
static constexpr rmt_channel_t kRmtChannel = RMT_CHANNEL_0;
static constexpr uint8_t       kRmtClkDiv  = 2;
static constexpr uint16_t      kT0H        = 14;
static constexpr uint16_t      kT0L        = 36;
static constexpr uint16_t      kT1H        = 30;
static constexpr uint16_t      kT1L        = 20;

static constexpr int kTotalBits = BoardConfig::RGB_LED_COUNT * 24;
static rmt_item32_t  _rmtItems[kTotalBits];
static BoardConfig::RgbColor _pixels[BoardConfig::RGB_LED_COUNT];

static TaskHandle_t      _rgbTaskHandle = nullptr;
static volatile uint8_t  _globalCap     = 255;
static bool              _rmtReady      = false;

// Non-blocking bench diagnostic test state (CLI: TEST-LED)
enum class TestMode : uint8_t {
    None      = 0,
    Chase     = 1,
    SingleLed = 2
};
static volatile TestMode _testMode       = TestMode::None;
static volatile uint32_t _testStartMs    = 0;
static volatile uint32_t _testEndMs      = 0;
static volatile int      _testLedIdx     = 0;
static BoardConfig::RgbColor _testColor  = BoardConfig::COLOR_WHITE;

static inline BoardConfig::RgbColor scaleColor(BoardConfig::RgbColor c, uint8_t scale)
{
    uint16_t s = static_cast<uint16_t>(scale) + 1;
    return {
        static_cast<uint8_t>((static_cast<uint16_t>(c.r) * s) >> 8),
        static_cast<uint8_t>((static_cast<uint16_t>(c.g) * s) >> 8),
        static_cast<uint8_t>((static_cast<uint16_t>(c.b) * s) >> 8)
    };
}

static void encodeAndTransmit()
{
    if (!_rmtReady) return;

    rmt_item32_t bit0 = {{{ kT0H, 1, kT0L, 0 }}};
    rmt_item32_t bit1 = {{{ kT1H, 1, kT1L, 0 }}};

    int idx = 0;
    for (int i = 0; i < BoardConfig::RGB_LED_COUNT; i++) {
        // WS2812B-B-V6 and SK6812-EC20 both use strict 800 kHz GRB byte order
        uint32_t grb = (static_cast<uint32_t>(_pixels[i].g) << 16) |
                       (static_cast<uint32_t>(_pixels[i].r) << 8)  |
                       (static_cast<uint32_t>(_pixels[i].b));
        for (int b = 23; b >= 0; b--) {
            _rmtItems[idx++] = ((grb >> b) & 1u) ? bit1 : bit0;
        }
    }

    // Hardware RMT transmit (zero interrupt disable -> zero Core 1 audio glitches!)
    rmt_write_items(kRmtChannel, _rmtItems, kTotalBits, true);
    // Latch reset pulse >= 300 us (idle LOW)
    ets_delay_us(320);
}

static void fillCollar(int startIdx, BoardConfig::RgbColor color)
{
    for (int i = 0; i < BoardConfig::RGB_LEDS_PER_COLLAR; i++) {
        int idx = startIdx + i;
        if (idx >= 0 && idx < BoardConfig::RGB_LED_COUNT) {
            _pixels[idx] = color;
        }
    }
}

static void renderTestPattern(uint32_t nowMs)
{
    uint8_t gCap = _globalCap;
    uint8_t actCap    = static_cast<uint8_t>((static_cast<uint16_t>(BoardConfig::RGB_ACTIVATED_MAX_BRIGHTNESS) * gCap) / 255);
    uint8_t collarCap = static_cast<uint8_t>((static_cast<uint16_t>(BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS) * gCap) / 255);

    for (int i = 0; i < BoardConfig::RGB_LED_COUNT; i++) {
        _pixels[i] = BoardConfig::COLOR_BLACK;
    }

    TestMode mode = _testMode;
    if (mode == TestMode::Chase) {
        uint32_t elapsed = nowMs - _testStartMs;
        int step = static_cast<int>(elapsed / 100);
        if (step >= BoardConfig::RGB_LED_COUNT) {
            _testMode = TestMode::None;
            return;
        }
        // Color-code chase by physical ring: White=LED[0], Red=MAIN, Cyan=P1, Amber=P2, Magenta=P3, Emerald=P4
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
        _pixels[step] = scaleColor(c, cap);
    } else if (mode == TestMode::SingleLed) {
        if (static_cast<int32_t>(nowMs - _testEndMs) >= 0) {
            _testMode = TestMode::None;
            return;
        }
        int idx = _testLedIdx;
        if (idx >= 0 && idx < BoardConfig::RGB_LED_COUNT) {
            uint8_t cap = (idx == BoardConfig::RGB_IDX_ACTIVATED) ? actCap : collarCap;
            _pixels[idx] = scaleColor(_testColor, cap);
        }
    }

    encodeAndTransmit();
}

static void renderFromState(const PedalState::RuntimeSnapshot& snap, uint32_t nowMs)
{
    uint8_t gCap = _globalCap;
    uint8_t actCap    = static_cast<uint8_t>((static_cast<uint16_t>(BoardConfig::RGB_ACTIVATED_MAX_BRIGHTNESS) * gCap) / 255);
    uint8_t collarCap = static_cast<uint8_t>((static_cast<uint16_t>(BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS) * gCap) / 255);

    // 1. LED[0]: Super-Bright Activated Status LED (WS2812B-B-V6 on Main PCB)
    //    CRITICAL: Strictly forces (0, 0, 0) black frame immediately on bypass!
    BoardConfig::RgbColor actColor = PedalState::getActivatedLedColor(snap);
    if (snap.bypassed) {
        _pixels[BoardConfig::RGB_IDX_ACTIVATED] = BoardConfig::COLOR_BLACK;
    } else {
        // If Utility Tuner is active, tint LED[0] green when in tune (< ±5 cents)
        DspEffects::PedalModel* pedal = DspEffects::getPedalById(snap.activePedalId);
        DspEffects::TunerData td = {};
        if (pedal && pedal->getTunerData(td) && td.valid && td.freqHz > 55.0f) {
            if (fabsf(td.cents) < 5.0f) {
                actColor = { 0, 255, 70 };    // In tune: Bright Green
            } else if (td.cents < 0.0f) {
                actColor = { 255, 160, 0 };   // Flat: Amber
            } else {
                actColor = { 255, 30, 30 };   // Sharp: Red
            }
        }
        _pixels[BoardConfig::RGB_IDX_ACTIVATED] = scaleColor(actColor, actCap);
    }

    // 2. LED[1..4]: ENC0 (MAIN) Halo Ring (tracks active Category color; breathes gently in Browse mode)
    DspEffects::CategoryId mainCat = (snap.uiMode != PedalState::UiMode::Play)
        ? snap.browseCategory
        : (DspEffects::getPedalById(snap.activePedalId)
              ? DspEffects::getPedalById(snap.activePedalId)->category()
              : DspEffects::CategoryId::Distortion);
    BoardConfig::RgbColor mainCol = DspEffects::getCategoryInfo(mainCat).color;
    uint8_t mainScale = snap.bypassed ? static_cast<uint8_t>(collarCap / 3) : collarCap;
    if (snap.uiMode != PedalState::UiMode::Play) {
        float pulse = 0.55f + 0.45f * sinf(static_cast<float>(nowMs) * 0.008f);
        mainScale = static_cast<uint8_t>(static_cast<float>(collarCap) * pulse);
    }
    fillCollar(BoardConfig::RGB_IDX_MAIN_START, scaleColor(mainCol, mainScale));

    // 3. LED[5..8], LED[9..12], LED[13..16], LED[17..20]: ENC1..ENC4 (PARAM 1..4) Halo Rings
    //    Each collar matches that knob's active virtual bank color (Cyan / Amber / Magenta)!
    static const int kCollarStarts[DspEffects::NUM_PARAM_KNOBS] = {
        BoardConfig::RGB_IDX_P1_START,
        BoardConfig::RGB_IDX_P2_START,
        BoardConfig::RGB_IDX_P3_START,
        BoardConfig::RGB_IDX_P4_START
    };

    for (int k = 0; k < DspEffects::NUM_PARAM_KNOBS; k++) {
        BoardConfig::RgbColor kc = PedalState::getKnobCollarColor(snap, k);
        uint8_t kScale = collarCap;
        if (snap.bypassed) {
            // Dim collars gracefully in bypass while keeping bank colors readable on dark stages
            kScale = static_cast<uint8_t>(collarCap / 4);
        } else if (snap.highlightedKnob == k && nowMs < snap.highlightUntilMs) {
            // Crisp highlight boost when knob was just pressed/turned
            kScale = static_cast<uint8_t>((static_cast<uint16_t>(collarCap) * 120) / 100);
            if (kScale > 220) kScale = 220;
        }
        fillCollar(kCollarStarts[k], scaleColor(kc, kScale));
    }

    encodeAndTransmit();
}

static void rgb_led_task(void* arg)
{
    (void)arg;
    uint32_t lastRev = 0xFFFFFFFF;
    bool     lastHighlightActive = false;
    bool     wasTesting = false;

    while (true) {
        PedalState::RuntimeSnapshot snap;
        PedalState::getSnapshot(snap);
        uint32_t nowMs = millis();

        if (_testMode != TestMode::None) {
            wasTesting = true;
            renderTestPattern(nowMs);
            if (_testMode == TestMode::None) {
                // Test just finished -> restore live pedal LED state immediately
                lastRev = 0xFFFFFFFF;
                renderFromState(snap, nowMs);
                wasTesting = false;
            }
            ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(33));
            continue;
        }

        bool animating = (snap.uiMode != PedalState::UiMode::Play);
        bool highlightActive = (snap.highlightedKnob >= 0 && nowMs < snap.highlightUntilMs);

        // Check if Utility tuner is live (updates LED[0] pitch feedback smoothly)
        DspEffects::PedalModel* pedal = DspEffects::getPedalById(snap.activePedalId);
        DspEffects::TunerData td = {};
        bool tunerLive = (!snap.bypassed && pedal && pedal->getTunerData(td) && td.valid);

        if (wasTesting || snap.rgbRevision != lastRev || animating || tunerLive || (highlightActive != lastHighlightActive)) {
            wasTesting = false;
            lastRev = snap.rgbRevision;
            lastHighlightActive = highlightActive;
            renderFromState(snap, nowMs);
        }

        // Wait for direct wakeup or ~33 ms frame tick during animations
        ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(animating || tunerLive ? 33 : 60));
    }
}

bool begin()
{
    rmt_config_t config = RMT_DEFAULT_CONFIG_TX(static_cast<gpio_num_t>(BoardConfig::PIN_RGB_DATA), kRmtChannel);
    config.clk_div = kRmtClkDiv;
    config.mem_block_num = 2; // 128 items HW buffer, seamlessly refilled by RMT ISR

    if (rmt_config(&config) != ESP_OK) return false;
    if (rmt_driver_install(config.channel, 0, 0) != ESP_OK) return false;
    _rmtReady = true;

    // Immediately transmit all-black reset frame across all 21 LEDs at boot so no stale LED latches!
    for (int i = 0; i < BoardConfig::RGB_LED_COUNT; i++) {
        _pixels[i] = BoardConfig::COLOR_BLACK;
    }
    encodeAndTransmit();

    xTaskCreatePinnedToCore(
        rgb_led_task,
        "rgb_rmt",
        3072,
        nullptr,
        BoardConfig::PRIO_RGB_LED,
        &_rgbTaskHandle,
        BoardConfig::CORE_UI
    );
    return true;
}

void forceRefreshNow()
{
    if (_rgbTaskHandle != nullptr) {
        xTaskNotifyGive(_rgbTaskHandle);
    }
}

void setGlobalBrightnessCap(uint8_t maxScale)
{
    _globalCap = maxScale;
    forceRefreshNow();
}

uint8_t getGlobalBrightnessCap()
{
    return _globalCap;
}

void startTestChase()
{
    _testStartMs = millis();
    _testMode    = TestMode::Chase;
    forceRefreshNow();
}

void startTestSingleLed(int ledIndex, BoardConfig::RgbColor color, uint32_t durationMs)
{
    if (ledIndex < 0 || ledIndex >= BoardConfig::RGB_LED_COUNT) return;
    _testLedIdx  = ledIndex;
    _testColor   = color;
    _testStartMs = millis();
    _testEndMs   = _testStartMs + durationMs;
    _testMode    = TestMode::SingleLed;
    forceRefreshNow();
}

void stopTestMode()
{
    _testMode = TestMode::None;
    forceRefreshNow();
}

bool isTestModeActive()
{
    return _testMode != TestMode::None;
}

} // namespace HwRgb
