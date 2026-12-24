#include <Arduino.h>
#include <esp_bt.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <freertos/task.h>
#include <stdio.h>
#include <string.h>

#include "board_config.h"
#include "blackstomp.h"
#include "dsp_effects.h"
#include "pedal_state.h"
#include "hw_encoders.h"
#include "hw_rgb.h"
#include "hw_display.h"
#include "storage_nvs.h"
#include "serial_cli.h"

// ============================================================================
// PedalState Implementation (Core 0 State Controller + Lock-Free Core 1 Handoff)
// ============================================================================
namespace PedalState {

static SemaphoreHandle_t _stateMutex    = nullptr;
static RuntimeSnapshot   _snap          = {};
static uint32_t          _menuActiveMs  = 0;
static uint32_t          _lastTapMs     = 0;
static int               _lastUtilityPad = -1;

static inline void lockState() {
    if (_stateMutex) xSemaphoreTake(_stateMutex, portMAX_DELAY);
}
static inline void unlockState() {
    if (_stateMutex) xSemaphoreGive(_stateMutex);
}

static void applyHardwareBypass(const RuntimeSnapshot& s)
{
    DspEffects::PedalModel* p = DspEffects::getPedalById(s.activePedalId);
    if (p && p->supportsTrails()) {
        // Delay & Reverb use ES8388 analogSoftBypass so wet tails decay naturally over dry signal!
        analogSoftBypass(s.bypassed, BM_LR);
    } else {
        // Drive, Fuzz, Modulation, Amp Sim, Utility use hard ES8388 analogBypass (zero DSP noise!)
        analogBypass(s.bypassed, BM_LR);
    }
}

static void syncUtilityInputPadIfNeeded()
{
    // Pedal 10 (Utility) Input Headroom Pad (0=0dB, 1=+6dB, 2=+12dB -> optimizeConversion 0..2)
    DspEffects::PedalModel* p = DspEffects::getPedalById(_snap.activePedalId);
    if (!p || p->id() != DspEffects::UTILITY_PEDAL_ID) return;
    float v = p->getParam(DspEffects::UTILITY_PARAM_IN_PAD);
    int padIdx = (v < 0.25f) ? 0 : ((v < 0.75f) ? 1 : 2);
    if (padIdx != _lastUtilityPad) {
        _lastUtilityPad = padIdx;
        optimizeConversion(padIdx);
    }
}

void initState()
{
    _stateMutex = xSemaphoreCreateMutex();
    memset(&_snap, 0, sizeof(_snap));
    _snap.activePedalId     = 0;
    _snap.bypassed          = false;
    _snap.trailsActive      = false;
    _snap.uiMode            = UiMode::Play;
    _snap.browseCategory    = DspEffects::CategoryId::Distortion;
    _snap.browseCatIndex    = 0;
    _snap.browsePedalIndex  = 0;
    _snap.highlightedKnob   = -1;
    _snap.customLedOverride = false;
    _snap.customLedColor    = BoardConfig::COLOR_WHITE;
    _snap.uiRevision        = 1;
    _snap.rgbRevision       = 1;
}

void getSnapshot(RuntimeSnapshot& out)
{
    lockState();
    out = _snap;
    unlockState();
}

void showToast(const char* msg, uint32_t durationMs)
{
    lockState();
    strncpy(_snap.toastText, msg ? msg : "", sizeof(_snap.toastText) - 1);
    _snap.toastText[sizeof(_snap.toastText) - 1] = '\0';
    _snap.toastUntilMs = millis() + durationMs;
    _snap.uiRevision++;
    unlockState();
    HwDisplay::requestRedraw();
}

void loadPedal(int pedalId, bool saveToNvs)
{
    DspEffects::PedalModel* p = DspEffects::getPedalById(pedalId);
    if (!p) return;

    RuntimeSnapshot copy;
    lockState();
    _snap.activePedalId  = p->id();
    _snap.trailsActive   = p->supportsTrails();
    _snap.uiMode         = UiMode::Play;
    _snap.browseCategory = p->category();
    _snap.browseCatIndex = static_cast<int>(p->category());
    for (int k = 0; k < DspEffects::NUM_PARAM_KNOBS; k++) {
        _snap.knobBank[k] = 0; // Reset each knob cleanly to Bank 0 (Cyan) on pedal load
    }
    _snap.highlightedKnob = -1;
    _snap.uiRevision++;
    _snap.rgbRevision++;
    copy = _snap;
    unlockState();

    // 1. Trigger click-free 15 ms cosine crossfade swap on Core 1 audio engine
    blackstompSwapModule(p);

    // 2. Re-apply ES8388 hardware bypass mode (hard vs trails soft-bypass)
    applyHardwareBypass(copy);

    // 3. Push immediate LCD + RGB updates and queue debounced NVS save
    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();
    if (saveToNvs) {
        StorageNvs::requestSave();
    }
}

void setBypass(bool bypass, bool saveToNvs)
{
    RuntimeSnapshot copy;
    lockState();
    _snap.bypassed = bypass;
    _snap.uiRevision++;
    _snap.rgbRevision++;
    copy = _snap;
    unlockState();

    // Immediately switch ES8388 hardware analog bypass & transmit RGB frame (0,0,0 on bypass!)
    applyHardwareBypass(copy);
    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();

    if (saveToNvs) {
        StorageNvs::requestSave();
    }
}

void toggleBypass()
{
    bool nextByp = false;
    lockState();
    nextByp = !_snap.bypassed;
    unlockState();
    setBypass(nextByp, true);
}

void setParameterValue(int paramIndex, float normVal, bool markKnobHighlight)
{
    int activeId = 0;
    lockState();
    activeId = _snap.activePedalId;
    unlockState();

    DspEffects::PedalModel* p = DspEffects::getPedalById(activeId);
    if (!p || !p->isParamUsed(paramIndex)) return;

    p->setParam(paramIndex, normVal);

    int knobIdx = paramIndex % DspEffects::NUM_PARAM_KNOBS;
    int bankIdx = paramIndex / DspEffects::NUM_PARAM_KNOBS;

    lockState();
    if (markKnobHighlight) {
        _snap.knobBank[knobIdx] = static_cast<uint8_t>(bankIdx);
        _snap.highlightedKnob   = static_cast<int8_t>(knobIdx);
        _snap.highlightUntilMs  = millis() + 1400;
    }
    _snap.uiRevision++;
    _snap.rgbRevision++;
    unlockState();

    syncUtilityInputPadIfNeeded();
    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();
    StorageNvs::requestSave();
}

void adjustParameterKnob(int knobIndex, int steps, float accelStep)
{
    if (knobIndex < 0 || knobIndex >= DspEffects::NUM_PARAM_KNOBS || steps == 0) return;

    int activeId = 0;
    uint8_t bank = 0;
    lockState();
    activeId = _snap.activePedalId;
    bank     = _snap.knobBank[knobIndex];
    // Turning a parameter knob exits browse overlay straight back to Play screen
    if (_snap.uiMode != UiMode::Play) {
        _snap.uiMode = UiMode::Play;
    }
    unlockState();

    DspEffects::PedalModel* p = DspEffects::getPedalById(activeId);
    if (!p) return;

    int paramIdx = static_cast<int>(bank) * DspEffects::NUM_PARAM_KNOBS + knobIndex;
    if (!p->isParamUsed(paramIdx)) return;

    const auto& def = p->paramDef(paramIdx);
    float cur = p->getParam(paramIdx);
    float next = cur;

    if (def.kind == DspEffects::ParamKind::Toggle) {
        next = (steps > 0) ? 1.0f : 0.0f;
    } else if (def.kind == DspEffects::ParamKind::Enum3) {
        int curE = (cur < 0.25f) ? 0 : ((cur < 0.75f) ? 1 : 2);
        int nxtE = curE + ((steps > 0) ? 1 : -1);
        if (nxtE < 0) nxtE = 0;
        if (nxtE > 2) nxtE = 2;
        next = static_cast<float>(nxtE) * 0.5f;
    } else {
        next = cur + static_cast<float>(steps) * accelStep;
        if (next < 0.0f) next = 0.0f;
        if (next > 1.0f) next = 1.0f;
    }

    setParameterValue(paramIdx, next, true);
}

void cycleParameterKnobBank(int knobIndex)
{
    if (knobIndex < 0 || knobIndex >= DspEffects::NUM_PARAM_KNOBS) return;

    lockState();
    DspEffects::PedalModel* p = DspEffects::getPedalById(_snap.activePedalId);
    if (p) {
        if (_snap.uiMode != UiMode::Play) {
            _snap.uiMode = UiMode::Play;
        }
        uint8_t curBank = _snap.knobBank[knobIndex];
        for (int offset = 1; offset <= DspEffects::NUM_PARAM_BANKS; offset++) {
            uint8_t cand = static_cast<uint8_t>((curBank + offset) % DspEffects::NUM_PARAM_BANKS);
            int pIdx = static_cast<int>(cand) * DspEffects::NUM_PARAM_KNOBS + knobIndex;
            if (p->isParamUsed(pIdx)) {
                _snap.knobBank[knobIndex] = cand;
                break;
            }
        }
        _snap.highlightedKnob  = static_cast<int8_t>(knobIndex);
        _snap.highlightUntilMs = millis() + 1600;
        _snap.uiRevision++;
        _snap.rgbRevision++;
    }
    unlockState();

    // Immediately update that knob's 4-LED RGB collar color & LCD highlight!
    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();
}

void onMainEncoderTurn(int delta)
{
    if (delta == 0) return;

    lockState();
    _menuActiveMs = millis();

    if (_snap.uiMode == UiMode::Play) {
        // First turn enters Level 2 (Pedal Models inside current Category) immediately!
        DspEffects::PedalModel* cur = DspEffects::getPedalById(_snap.activePedalId);
        DspEffects::CategoryId cat = cur ? cur->category() : DspEffects::CategoryId::Distortion;
        _snap.browseCategory = cat;
        _snap.browseCatIndex = static_cast<int>(cat);
        int ids[16];
        int cnt = DspEffects::getPedalsInCategory(cat, ids, 16);
        int curPos = 0;
        for (int i = 0; i < cnt; i++) {
            if (ids[i] == _snap.activePedalId) { curPos = i; break; }
        }
        if (cnt > 0) {
            _snap.browsePedalIndex = (curPos + delta + cnt) % cnt;
        } else {
            _snap.browsePedalIndex = 0;
        }
        _snap.uiMode = UiMode::BrowsePedal;
    } else if (_snap.uiMode == UiMode::BrowseCat) {
        // Level 1: Scroll through all 8 Effect Categories
        int catCount = DspEffects::getCategoryCount();
        _snap.browseCatIndex = (_snap.browseCatIndex + delta + catCount) % catCount;
        _snap.browseCategory = static_cast<DspEffects::CategoryId>(_snap.browseCatIndex);
    } else if (_snap.uiMode == UiMode::BrowsePedal) {
        // Level 2: Scroll through Pedal Models inside selected Category
        int ids[16];
        int cnt = DspEffects::getPedalsInCategory(_snap.browseCategory, ids, 16);
        if (cnt > 0) {
            _snap.browsePedalIndex = (_snap.browsePedalIndex + delta + cnt) % cnt;
        }
    }

    _snap.uiRevision++;
    _snap.rgbRevision++;
    unlockState();

    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();
}

void onMainEncoderShortPress()
{
    int pedalToLoad = -1;

    lockState();
    _menuActiveMs = millis();

    if (_snap.uiMode == UiMode::Play) {
        // Pressing Main Knob from Play screen opens Level 1 Category Browser!
        DspEffects::PedalModel* cur = DspEffects::getPedalById(_snap.activePedalId);
        DspEffects::CategoryId cat = cur ? cur->category() : DspEffects::CategoryId::Distortion;
        _snap.browseCategory = cat;
        _snap.browseCatIndex = static_cast<int>(cat);
        _snap.uiMode         = UiMode::BrowseCat;
        _snap.uiRevision++;
        _snap.rgbRevision++;
    } else if (_snap.uiMode == UiMode::BrowseCat) {
        // Enter Level 2 Pedal Model list for chosen Category
        _snap.browseCategory   = static_cast<DspEffects::CategoryId>(_snap.browseCatIndex);
        _snap.browsePedalIndex = 0;
        _snap.uiMode           = UiMode::BrowsePedal;
        _snap.uiRevision++;
        _snap.rgbRevision++;
    } else if (_snap.uiMode == UiMode::BrowsePedal) {
        // Select & load highlighted Pedal Model!
        int ids[16];
        int cnt = DspEffects::getPedalsInCategory(_snap.browseCategory, ids, 16);
        if (cnt > 0 && _snap.browsePedalIndex >= 0 && _snap.browsePedalIndex < cnt) {
            pedalToLoad = ids[_snap.browsePedalIndex];
        } else {
            _snap.uiMode = UiMode::Play;
            _snap.uiRevision++;
        }
    }
    unlockState();

    if (pedalToLoad >= 0) {
        loadPedal(pedalToLoad, true);
        DspEffects::PedalModel* p = DspEffects::getPedalById(pedalToLoad);
        if (p) {
            char msg[32];
            snprintf(msg, sizeof(msg), "LOADED: %s", p->displayName());
            showToast(msg, 1500);
        }
    } else {
        HwRgb::forceRefreshNow();
        HwDisplay::requestRedraw();
    }
}

void onMainEncoderLongPress()
{
    // Long-press returns up to Level 1 Category list (or exits to Play if already in Level 1)
    lockState();
    _menuActiveMs = millis();
    if (_snap.uiMode == UiMode::BrowseCat) {
        _snap.uiMode = UiMode::Play;
    } else {
        _snap.browseCatIndex = static_cast<int>(_snap.browseCategory);
        _snap.uiMode = UiMode::BrowseCat;
    }
    _snap.uiRevision++;
    _snap.rgbRevision++;
    unlockState();

    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();
}

void onFootswitchShortPress()
{
    uint32_t nowMs = millis();

    // Check if active pedal is a time-based pedal and user tapped twice rapidly (< 1.5s) -> Tap Tempo?
    // Primary behavior: crisp, zero-latency bypass toggle on every short tap!
    toggleBypass();
    _lastTapMs = nowMs;
}

void onFootswitchLongPress()
{
    // Long-hold footswitch (>= 700 ms): Force NVS Preset Save (or Tap Tempo sync for Delay/Mod)
    RuntimeSnapshot s;
    getSnapshot(s);
    DspEffects::PedalModel* p = DspEffects::getPedalById(s.activePedalId);
    if (p && (p->category() == DspEffects::CategoryId::Delay ||
              p->category() == DspEffects::CategoryId::Modulation)) {
        uint32_t nowMs = millis();
        uint32_t dt = nowMs - _lastTapMs;
        _lastTapMs = nowMs;
        if (dt >= 120 && dt <= 1400) {
            p->onTapTempo(static_cast<float>(dt));
            char msg[32];
            snprintf(msg, sizeof(msg), "TAP: %u BPM (%ums)", static_cast<unsigned>(60000 / dt), static_cast<unsigned>(dt));
            showToast(msg, 1800);
            StorageNvs::requestSave();
            return;
        }
    }
    bool ok = StorageNvs::saveNow();
    showToast(ok ? "PRESET SAVED TO NVS" : "SAVE FAILED", 1800);
}

void setCustomLedColor(uint8_t r, uint8_t g, uint8_t b)
{
    lockState();
    _snap.customLedOverride = true;
    _snap.customLedColor    = { r, g, b };
    _snap.rgbRevision++;
    unlockState();
    HwRgb::forceRefreshNow();
    StorageNvs::requestSave();
}

void clearCustomLedColor()
{
    lockState();
    _snap.customLedOverride = false;
    _snap.rgbRevision++;
    unlockState();
    HwRgb::forceRefreshNow();
    StorageNvs::requestSave();
}

void tickHousekeeping()
{
    uint32_t nowMs = millis();
    bool changed = false;

    lockState();
    if (_snap.uiMode != UiMode::Play && (nowMs - _menuActiveMs) >= BoardConfig::MENU_TIMEOUT_MS) {
        _snap.uiMode = UiMode::Play;
        _snap.uiRevision++;
        _snap.rgbRevision++;
        changed = true;
    }
    unlockState();

    if (changed) {
        HwRgb::forceRefreshNow();
        HwDisplay::requestRedraw();
    }
}

BoardConfig::RgbColor getKnobCollarColor(const RuntimeSnapshot& snap, int knobIndex)
{
    if (knobIndex < 0 || knobIndex >= DspEffects::NUM_PARAM_KNOBS) {
        return BoardConfig::COLOR_UNUSED_SLOT;
    }
    DspEffects::PedalModel* p = DspEffects::getPedalById(snap.activePedalId);
    if (!p) return BoardConfig::COLOR_UNUSED_SLOT;

    uint8_t bank = snap.knobBank[knobIndex];
    int pIdx = static_cast<int>(bank) * DspEffects::NUM_PARAM_KNOBS + knobIndex;
    if (!p->isParamUsed(pIdx)) {
        return BoardConfig::COLOR_UNUSED_SLOT;
    }

    // Bank 0 = Cyan, Bank 1 = Amber, Bank 2 = Magenta
    // Binary Mode Toggles show Emerald/Slate when on Bank 2 if toggled, or clear bank identity
    const auto& def = p->paramDef(pIdx);
    if (def.kind == DspEffects::ParamKind::Toggle) {
        return (p->getParam(pIdx) >= 0.5f) ? BoardConfig::COLOR_TOGGLE_ON : BoardConfig::COLOR_TOGGLE_OFF;
    }
    if (bank == 0) return BoardConfig::COLOR_BANK_0;
    if (bank == 1) return BoardConfig::COLOR_BANK_1;
    return BoardConfig::COLOR_BANK_2;
}

BoardConfig::RgbColor getActivatedLedColor(const RuntimeSnapshot& snap)
{
    if (snap.bypassed) {
        return BoardConfig::COLOR_BLACK;
    }
    if (snap.customLedOverride) {
        return snap.customLedColor;
    }
    DspEffects::PedalModel* p = DspEffects::getPedalById(snap.activePedalId);
    if (!p) return BoardConfig::COLOR_WHITE;
    return DspEffects::getCategoryInfo(p->category()).color;
}

} // namespace PedalState

// ============================================================================
// Arduino Entry Points (setup() boots all subsystems; loop() stays idle on Core 1)
// ============================================================================
void setup()
{
    // 1. Strictly keep Bluetooth & WiFi OFF during audio playback (zero RF noise!)
    btStop();
    esp_bt_controller_disable();

    // 2. USB-C Serial CLI @ 115200 baud
    Serial.begin(115200);
    delay(80);
    Serial.printf("\n[BOOT] %s v%s (ESP32-A1S v2.3 ES8388)\n",
                  BoardConfig::FW_NAME, BoardConfig::FW_VERSION);

    // 3. Initialize shared state & pre-allocate 2 MB static PSRAM DSP scratch pool
    PedalState::initState();
    DspEffects::initAllPedals();
    Serial.printf("[DSP]  Initialized %d pedal models across %d categories | ScratchPool=%u KB (%s)\n",
                  DspEffects::getPedalCount(),
                  DspEffects::getCategoryCount(),
                  static_cast<unsigned>(DspEffects::getScratchPool().usedBytes() / 1024),
                  DspEffects::getScratchPool().isInPsram() ? "PSRAM" : "SRAM");

    // 4. Boot Blackstomp ES8388 Audio Engine (I2C 100kHz mutex + batch auto-detect + Core 1 I2S DSP)
    bool codecOk = blackstompSetup(DspEffects::getPedalById(0));
    Serial.printf("[AUDIO] ES8388=%s | Batch=%s | I2C=100kHz mutex\n",
                  codecOk ? "READY" : "NOT_FOUND",
                  isAltEs8388Batch() ? "3378/B238 (Wire1 33/32, BCK=27)" : "2974 (Wire 18/23, BCK=5)");

    // 5. Boot RMT Addressable RGB Bus on GPIO2 (21 GRB LEDs, immediate black reset frame)
    bool rgbOk = HwRgb::begin();
    Serial.printf("[RGB]  RMT GPIO%d (%d LEDs) = %s\n",
                  BoardConfig::PIN_RGB_DATA, BoardConfig::NUM_RGB_LEDS, rgbOk ? "OK" : "ERR");

    // 6. Boot 2.4" BuyDisplay ER-TFT024-3 HSPI ILI9341 Landscape UI + GPIO4 PWM Backlight
    HwDisplay::begin();
    Serial.printf("[LCD]  ER-TFT024-3 HSPI ILI9341 320x240 (rot=%d) + GPIO4 PWM Backlight READY\n",
                  LCD_ROTATION_LANDSCAPE);

    // 7. Restore last saved preset & per-pedal parameters from NVS, start 2s debounced saver
    StorageNvs::loadAll();
    StorageNvs::begin();

    // 8. Boot Interrupt-Driven TCA9555PWR 5-Encoder Driver (0x20 + GPIO34) & GPIO19 Footswitch
    bool expOk = HwEncoders::begin();
    Serial.printf("[CTRL] Expander 0x%02X=%s (%d enc) | EXP_INT=GPIO%d | FOOTSW=GPIO%d\n",
                  BoardConfig::I2C_ADDR_EXPANDER,
                  expOk ? (HwEncoders::getDetectedChip() == HwEncoders::ExpanderChip::TCA9555 ? "TCA9555PWR" : "MCP23017")
                        : "NOT_FOUND",
                  BoardConfig::NUM_ENCODERS,
                  BoardConfig::PIN_EXP_INT,
                  BoardConfig::PIN_FOOTSWITCH);

    // 9. Start USB-C Serial CLI on Core 0
    SerialCli::begin();
    Serial.println(F("[CLI]  Ready @ 115200 baud (type HELP for commands)"));

    // Push initial state to RGB LEDs & Display
    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();
}

void loop()
{
    // Core 1 MUST remain 100% dedicated to real-time 44.1 kHz I2S audio DSP!
    // Sleeping loopTask indefinitely guarantees zero interference with i2s_task.
    vTaskDelay(portMAX_DELAY);
}
