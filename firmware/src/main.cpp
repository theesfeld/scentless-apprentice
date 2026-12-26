#include "board_config.h"
#include "platform_compat.h"
#include "blackstomp.h"
#include "dsp_effects.h"
#include "pedal_library.h"
#include "pedal_state.h"
#include "hw_encoders.h"
#include "hw_rgb.h"
#include "hw_display.h"
#include "storage_nvs.h"
#include "serial_cli.h"

#include <math.h>
#include <stdio.h>
#include <string.h>

#ifdef SIM_HOST
    #include <mutex>
#else
    #include <Arduino.h>
    #include <esp_bt.h>
    #include <freertos/FreeRTOS.h>
    #include <freertos/semphr.h>
    #include <freertos/task.h>
#endif

// ============================================================================
// PedalState Implementation — 100% Standalone On-Board Controller
// Zero USB dependency for browsing, loading, tweaking, settings, tuner & looper!
// ============================================================================
namespace PedalState {

#ifdef SIM_HOST
static std::mutex s_stateMutex;
static inline void lockState()   { s_stateMutex.lock(); }
static inline void unlockState() { s_stateMutex.unlock(); }
#else
static SemaphoreHandle_t s_stateMutex = nullptr;
static inline void lockState()   { if (s_stateMutex) xSemaphoreTake(s_stateMutex, portMAX_DELAY); }
static inline void unlockState() { if (s_stateMutex) xSemaphoreGive(s_stateMutex); }
#endif

static RuntimeSnapshot s_snap              = {};
static uint32_t        s_menuActiveMs      = 0;
static uint32_t        s_lastFootswTapMs   = 0;
static bool            s_preTapBypassState = false;
static int             s_preTunerSlotIdx   = -1;
static bool            s_preTunerBypassed  = false;
static bool            s_inQuickTuner      = false;

// Curated Activated LED Color Presets (0 = Auto, 1..7 = Stage Presets)
static constexpr uint8_t kLedPresetCount = 8;
static const BoardConfig::RgbColor kLedPresetColors[kLedPresetCount] = {
    {   0,   0,   0 }, // 0: Auto (Pedal LED / Category Color)
    {   0, 229, 255 }, // 1: Electric Cyan
    { 255,  28,  28 }, // 2: Crimson Red
    {  30, 255, 100 }, // 3: Stage Emerald
    { 255, 170,   0 }, // 4: Warm Amber
    { 255,   0, 200 }, // 5: Neon Magenta
    { 150,  50, 255 }, // 6: Royal Violet
    { 255, 255, 255 }  // 7: Pure White
};

// Runs on Core 1 at the exact silent zero-gain midpoint of the 15 ms cosine crossfade!
static void midpointBindSlotCallback(void* ctx)
{
    int slotIdx = static_cast<int>(reinterpret_cast<intptr_t>(ctx));
    PedalLibrary::bindSlotToEngine(slotIdx);
}

static void applyHardwareBypass(const RuntimeSnapshot& s)
{
    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(s.activeSlotIdx);
    bool useTrails = sl && sl->recipe.trails && s.globalTrailsEnabled;
    if (useTrails) {
        // Delay & Reverb use ES8388 analogSoftBypass so wet tails decay naturally over dry signal
        analogSoftBypass(s.bypassed, BM_LR);
    } else {
        // Drive, Fuzz, Modulation, Amp Sim, Utility use hard ES8388 analogBypass
        analogBypass(s.bypassed, BM_LR);
    }
}

void initState()
{
#ifndef SIM_HOST
    if (!s_stateMutex) {
        s_stateMutex = xSemaphoreCreateMutex();
    }
#endif
    lockState();
    memset(&s_snap, 0, sizeof(s_snap));
    s_snap.activeSlotIdx       = 0;
    s_snap.bypassed            = false;
    s_snap.trailsActive        = false;
    s_snap.globalTrailsEnabled = true;
    s_snap.uiMode              = UiMode::Play;
    s_snap.browseCategory      = DspEffects::CategoryId::Overdrive;
    s_snap.browseCatIndex      = 0;
    s_snap.browsePedalIndex    = 0;
    s_snap.settingsIndex       = 0;
    s_snap.highlightedKnob     = -1;
    s_snap.lcdBrightness       = BoardConfig::LCD_BL_DEFAULT;
    s_snap.ledBrightness       = 255;
    s_snap.ledColorPreset      = 0;
    s_snap.uiRevision          = 1;
    s_snap.rgbRevision         = 1;
    s_menuActiveMs             = 0;
    s_lastFootswTapMs          = 0;
    s_preTapBypassState        = false;
    s_preTunerSlotIdx          = -1;
    s_preTunerBypassed         = false;
    s_inQuickTuner             = false;
    unlockState();
}

void getSnapshot(RuntimeSnapshot& out)
{
    lockState();
    out = s_snap;
    unlockState();
}

DspEffects::PedalModel* getActiveEngine()
{
    int slotIdx = 0;
    lockState();
    slotIdx = s_snap.activeSlotIdx;
    unlockState();

    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(slotIdx);
    if (!sl) return nullptr;
    return DspEffects::getEngine(sl->recipe.engineId);
}

void showToast(const char* msg, uint32_t durationMs)
{
    lockState();
    snprintf(s_snap.toastText, sizeof(s_snap.toastText), "%s", msg ? msg : "");
    s_snap.toastUntilMs = millis() + durationMs;
    s_snap.uiRevision++;
    unlockState();
    HwDisplay::requestRedraw();
}

void loadSlot(int slotIdx, bool saveToNvs)
{
    int total = PedalLibrary::getInstalledCount();
    if (total <= 0) return;
    if (slotIdx < 0 || slotIdx >= total) slotIdx = 0;

    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(slotIdx);
    if (!sl) return;

    DspEffects::PedalModel* prevEng = getActiveEngine();
    DspEffects::PedalModel* nextEng = DspEffects::getEngine(sl->recipe.engineId);
    if (!nextEng) return;

    RuntimeSnapshot copy;
    lockState();
    s_snap.activeSlotIdx    = slotIdx;
    s_snap.trailsActive     = sl->recipe.trails && s_snap.globalTrailsEnabled;
    s_snap.uiMode           = UiMode::Play;
    s_snap.browseCategory   = sl->recipe.category;
    s_snap.browseCatIndex   = static_cast<int>(sl->recipe.category);
    for (int k = 0; k < DspEffects::NUM_PARAM_KNOBS; k++) {
        s_snap.knobBank[k] = 0; // Reset each knob cleanly to Bank 1 (Cyan) on pedal load
    }
    s_snap.highlightedKnob  = -1;
    s_snap.uiRevision++;
    s_snap.rgbRevision++;
    if (sl->recipe.engineId != DspEffects::EngineId::ChromaticTuner) {
        s_inQuickTuner = false;
    }
    copy = s_snap;
    unlockState();

    // If switching to a different engine instance (or codec isn't running audio ticks),
    // bind immediately so UI/SIM reads exact params without waiting, AND still bind cleanly at crossfade midpoint!
    if (nextEng != prevEng || !isCodecReady()) {
        PedalLibrary::bindSlotToEngine(slotIdx);
    }

    // 1. Trigger click-free 15 ms cosine crossfade swap on Core 1 audio engine with midpoint bindSlotToEngine!
    blackstompSwapModule(nextEng, midpointBindSlotCallback, reinterpret_cast<void*>(static_cast<intptr_t>(slotIdx)));

    // 2. Re-apply ES8388 hardware bypass mode (hard bypass vs trails soft-bypass)
    applyHardwareBypass(copy);

    // 3. Push immediate RGB + LCD updates & queue debounced NVS save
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
    s_snap.bypassed = bypass;
    s_snap.uiRevision++;
    s_snap.rgbRevision++;
    copy = s_snap;
    unlockState();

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
    nextByp = !s_snap.bypassed;
    unlockState();
    setBypass(nextByp, true);
}

void setParameterValue(int paramIndex, float normVal, bool markKnobHighlight)
{
    int slotIdx = 0;
    lockState();
    slotIdx = s_snap.activeSlotIdx;
    unlockState();

    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(slotIdx);
    if (!sl) return;
    DspEffects::PedalModel* eng = DspEffects::getEngine(sl->recipe.engineId);
    if (!eng || !eng->isParamUsed(paramIndex)) return;

    float clamped = saClampf(normVal, 0.0f, 1.0f);
    PedalLibrary::updateSlotParam(slotIdx, paramIndex, clamped);
    eng->setParam(paramIndex, clamped);

    int knobIdx = paramIndex % DspEffects::NUM_PARAM_KNOBS;
    int bankIdx = paramIndex / DspEffects::NUM_PARAM_KNOBS;

    lockState();
    if (markKnobHighlight) {
        s_snap.knobBank[knobIdx] = static_cast<uint8_t>(bankIdx);
        s_snap.highlightedKnob   = static_cast<int8_t>(knobIdx);
        s_snap.highlightUntilMs  = millis() + 1400u;
    }
    s_snap.uiRevision++;
    s_snap.rgbRevision++;
    unlockState();

    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();
    StorageNvs::requestSave();
}

static inline int clampInt(int v, int lo, int hi)
{
    return (v < lo) ? lo : ((v > hi) ? hi : v);
}

static void adjustSettingItem(int itemIdx, int dir, bool isPress)
{
    RuntimeSnapshot snap;
    getSnapshot(snap);

    switch (static_cast<SettingItem>(itemIdx)) {
        case SettingItem::InputPad: {
            int cur = getOptimizedRange();
            int nxt = isPress ? ((cur + 1) % 5) : clampInt(cur + dir, 0, 4);
            optimizeConversion(nxt);
            lockState();
            s_snap.uiRevision++;
            unlockState();
            HwDisplay::requestRedraw();
            StorageNvs::requestSave();
            break;
        }
        case SettingItem::TrailsEnable: {
            bool nxt = isPress ? !snap.globalTrailsEnabled : (dir > 0);
            setGlobalTrails(nxt, true);
            break;
        }
        case SettingItem::LcdBrightness: {
            int cur = static_cast<int>(snap.lcdBrightness);
            int nxt = isPress
                ? ((cur >= 240) ? 51 : (cur + 51)) // 20% -> 40% -> 60% -> 80% -> 100%
                : clampInt(cur + dir * 16, 51, 255);
            if (nxt > 255) nxt = 255;
            setLcdBrightness(static_cast<uint8_t>(nxt), true);
            break;
        }
        case SettingItem::LedBrightness: {
            int cur = static_cast<int>(snap.ledBrightness);
            int nxt = isPress
                ? ((cur >= 240) ? 51 : (cur + 51))
                : clampInt(cur + dir * 16, 51, 255);
            if (nxt > 255) nxt = 255;
            setLedBrightness(static_cast<uint8_t>(nxt), true);
            break;
        }
        case SettingItem::ActivatedColor: {
            int cur = static_cast<int>(snap.ledColorPreset);
            int nxt = isPress
                ? ((cur + 1) % kLedPresetCount)
                : ((cur + dir + kLedPresetCount) % kLedPresetCount);
            setLedColorPreset(static_cast<uint8_t>(nxt), true);
            break;
        }
        case SettingItem::ResetPedal: {
            if (isPress) {
                PedalLibrary::resetSlotToDefaults(snap.activeSlotIdx);
                PedalLibrary::bindSlotToEngine(snap.activeSlotIdx);
                lockState();
                s_snap.uiRevision++;
                s_snap.rgbRevision++;
                unlockState();
                HwRgb::forceRefreshNow();
                HwDisplay::requestRedraw();
                StorageNvs::requestSave();
                showToast("PEDAL RESET TO DEFAULTS", 1800);
            }
            break;
        }
        default:
            break;
    }
}

void adjustParameterKnob(int knobIndex, int steps, float accelStep)
{
    if (knobIndex < 0 || knobIndex >= DspEffects::NUM_PARAM_KNOBS || steps == 0) return;

    UiMode mode = UiMode::Play;
    int settingsIdx = 0;
    int slotIdx = 0;
    uint8_t bank = 0;

    lockState();
    mode = s_snap.uiMode;
    settingsIdx = s_snap.settingsIndex;
    if (mode == UiMode::Settings) {
        s_menuActiveMs = millis();
        unlockState();
        adjustSettingItem(settingsIdx, (steps > 0) ? +1 : -1, false);
        return;
    }
    slotIdx = s_snap.activeSlotIdx;
    bank    = s_snap.knobBank[knobIndex];
    // Turning a parameter knob exits browse overlay straight back to Play screen
    if (s_snap.uiMode != UiMode::Play) {
        s_snap.uiMode = UiMode::Play;
    }
    unlockState();

    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(slotIdx);
    if (!sl) return;
    DspEffects::PedalModel* eng = DspEffects::getEngine(sl->recipe.engineId);
    if (!eng) return;

    int paramIdx = static_cast<int>(bank) * DspEffects::NUM_PARAM_KNOBS + knobIndex;
    if (!eng->isParamUsed(paramIdx)) return;

    const auto& def = eng->paramDef(paramIdx);
    float cur  = eng->getParam(paramIdx);
    float next = cur;

    if (def.kind == DspEffects::ParamKind::Toggle) {
        next = (steps > 0) ? 1.0f : 0.0f;
    } else if (def.kind == DspEffects::ParamKind::Enum3) {
        int curE = (cur < 0.25f) ? 0 : ((cur < 0.75f) ? 1 : 2);
        int nxtE = clampInt(curE + ((steps > 0) ? 1 : -1), 0, 2);
        next = static_cast<float>(nxtE) * 0.5f;
    } else if (def.kind == DspEffects::ParamKind::Enum4) {
        int curE = clampInt(static_cast<int>(roundf(cur * 3.0f)), 0, 3);
        int nxtE = clampInt(curE + ((steps > 0) ? 1 : -1), 0, 3);
        next = static_cast<float>(nxtE) / 3.0f;
    } else {
        next = saClampf(cur + static_cast<float>(steps) * accelStep, 0.0f, 1.0f);
    }

    setParameterValue(paramIdx, next, true);
}

void cycleParameterKnobBank(int knobIndex)
{
    if (knobIndex < 0 || knobIndex >= DspEffects::NUM_PARAM_KNOBS) return;

    lockState();
    if (s_snap.uiMode == UiMode::Settings) {
        // Pressing any P1..P4 knob in Settings exits back to Play
        s_snap.uiMode = UiMode::Play;
        s_snap.uiRevision++;
        s_snap.rgbRevision++;
        unlockState();
        HwRgb::forceRefreshNow();
        HwDisplay::requestRedraw();
        return;
    }

    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(s_snap.activeSlotIdx);
    DspEffects::PedalModel* eng = sl ? DspEffects::getEngine(sl->recipe.engineId) : nullptr;
    if (eng) {
        if (s_snap.uiMode != UiMode::Play) {
            s_snap.uiMode = UiMode::Play;
        }
        uint8_t curBank = s_snap.knobBank[knobIndex];
        for (int offset = 1; offset <= DspEffects::NUM_PARAM_BANKS; offset++) {
            uint8_t cand = static_cast<uint8_t>((curBank + offset) % DspEffects::NUM_PARAM_BANKS);
            int pIdx = static_cast<int>(cand) * DspEffects::NUM_PARAM_KNOBS + knobIndex;
            if (eng->isParamUsed(pIdx)) {
                s_snap.knobBank[knobIndex] = cand;
                break;
            }
        }
        s_snap.highlightedKnob  = static_cast<int8_t>(knobIndex);
        s_snap.highlightUntilMs = millis() + 1600u;
        s_snap.uiRevision++;
        s_snap.rgbRevision++;
    }
    unlockState();

    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();
}

void onMainEncoderTurn(int delta)
{
    if (delta == 0) return;

    lockState();
    s_menuActiveMs = millis();

    if (s_snap.uiMode == UiMode::Play) {
        // Turn MAIN from Play -> opens BrowsePedal in active pedal's category immediately!
        const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(s_snap.activeSlotIdx);
        DspEffects::CategoryId cat = sl ? sl->recipe.category : DspEffects::CategoryId::Overdrive;
        s_snap.browseCategory = cat;
        s_snap.browseCatIndex = static_cast<int>(cat);

        int slots[BoardConfig::MAX_LIBRARY_PEDALS];
        int cnt = PedalLibrary::getSlotsInCategory(cat, slots, BoardConfig::MAX_LIBRARY_PEDALS);
        int curPos = 0;
        for (int i = 0; i < cnt; i++) {
            if (slots[i] == s_snap.activeSlotIdx) { curPos = i; break; }
        }
        if (cnt > 0) {
            int nxt = (curPos + delta) % cnt;
            if (nxt < 0) nxt += cnt;
            s_snap.browsePedalIndex = nxt;
        } else {
            s_snap.browsePedalIndex = 0;
        }
        s_snap.uiMode = UiMode::BrowsePedal;
    } else if (s_snap.uiMode == UiMode::BrowseCat) {
        int catCount = DspEffects::getCategoryCount();
        int nxt = (s_snap.browseCatIndex + delta) % catCount;
        if (nxt < 0) nxt += catCount;
        s_snap.browseCatIndex = nxt;
        s_snap.browseCategory = static_cast<DspEffects::CategoryId>(nxt);
    } else if (s_snap.uiMode == UiMode::BrowsePedal) {
        int slots[BoardConfig::MAX_LIBRARY_PEDALS];
        int cnt = PedalLibrary::getSlotsInCategory(s_snap.browseCategory, slots, BoardConfig::MAX_LIBRARY_PEDALS);
        if (cnt > 0) {
            int nxt = (s_snap.browsePedalIndex + delta) % cnt;
            if (nxt < 0) nxt += cnt;
            s_snap.browsePedalIndex = nxt;
        }
    } else if (s_snap.uiMode == UiMode::Settings) {
        int itemCount = static_cast<int>(SettingItem::Count);
        int nxt = (s_snap.settingsIndex + delta) % itemCount;
        if (nxt < 0) nxt += itemCount;
        s_snap.settingsIndex = nxt;
    }

    s_snap.uiRevision++;
    s_snap.rgbRevision++;
    unlockState();

    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();
}

void onMainEncoderShortPress()
{
    int slotToLoad       = -1;
    int settingToTrigger = -1;
    bool emptyCategory   = false;

    lockState();
    s_menuActiveMs = millis();

    if (s_snap.uiMode == UiMode::Play) {
        // Short-press MAIN from Play -> opens Level 1 BrowseCat (12 categories)
        const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(s_snap.activeSlotIdx);
        DspEffects::CategoryId cat = sl ? sl->recipe.category : DspEffects::CategoryId::Overdrive;
        s_snap.browseCategory = cat;
        s_snap.browseCatIndex = static_cast<int>(cat);
        s_snap.uiMode         = UiMode::BrowseCat;
        s_snap.uiRevision++;
        s_snap.rgbRevision++;
    } else if (s_snap.uiMode == UiMode::BrowseCat) {
        // Short-press MAIN in BrowseCat -> enters BrowsePedal for that category
        DspEffects::CategoryId chosen = static_cast<DspEffects::CategoryId>(s_snap.browseCatIndex);
        int slots[BoardConfig::MAX_LIBRARY_PEDALS];
        int cnt = PedalLibrary::getSlotsInCategory(chosen, slots, BoardConfig::MAX_LIBRARY_PEDALS);
        if (cnt == 0) {
            emptyCategory = true;
        } else {
            s_snap.browseCategory   = chosen;
            s_snap.browsePedalIndex = 0;
            for (int i = 0; i < cnt; i++) {
                if (slots[i] == s_snap.activeSlotIdx) {
                    s_snap.browsePedalIndex = i;
                    break;
                }
            }
            s_snap.uiMode = UiMode::BrowsePedal;
            s_snap.uiRevision++;
            s_snap.rgbRevision++;
        }
    } else if (s_snap.uiMode == UiMode::BrowsePedal) {
        // Short-press MAIN in BrowsePedal -> LOADS that pedal from memory!
        int slots[BoardConfig::MAX_LIBRARY_PEDALS];
        int cnt = PedalLibrary::getSlotsInCategory(s_snap.browseCategory, slots, BoardConfig::MAX_LIBRARY_PEDALS);
        if (cnt > 0 && s_snap.browsePedalIndex >= 0 && s_snap.browsePedalIndex < cnt) {
            slotToLoad = slots[s_snap.browsePedalIndex];
        } else {
            s_snap.uiMode = UiMode::Play;
            s_snap.uiRevision++;
        }
    } else if (s_snap.uiMode == UiMode::Settings) {
        settingToTrigger = s_snap.settingsIndex;
    }
    unlockState();

    if (emptyCategory) {
        showToast("NO PEDALS IN CATEGORY", 1400);
    } else if (slotToLoad >= 0) {
        loadSlot(slotToLoad, true);
        const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(slotToLoad);
        if (sl) {
            char msg[36];
            snprintf(msg, sizeof(msg), "LOADED: %.26s", sl->recipe.name);
            showToast(msg, 1500);
        }
    } else if (settingToTrigger >= 0) {
        adjustSettingItem(settingToTrigger, +1, true);
    } else {
        HwRgb::forceRefreshNow();
        HwDisplay::requestRedraw();
    }
}

void onMainEncoderLongPress()
{
    // Long-press MAIN toggles Standalone System Settings screen!
    lockState();
    s_menuActiveMs = millis();
    if (s_snap.uiMode == UiMode::Settings) {
        s_snap.uiMode = UiMode::Play;
    } else {
        s_snap.uiMode = UiMode::Settings;
    }
    s_snap.uiRevision++;
    s_snap.rgbRevision++;
    unlockState();

    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();
}

void onFootswitchShortPress()
{
    uint32_t nowMs = millis();
    RuntimeSnapshot snap;
    getSnapshot(snap);
    DspEffects::PedalModel* eng = getActiveEngine();

    // When Stereo Looper is active: Short press = Rec / Play / Overdub!
    if (eng && eng->engineId() == DspEffects::EngineId::StereoLooper) {
        if (snap.bypassed) {
            setBypass(false, false);
        }
        eng->onLooperFootswitch(0);
        lockState();
        s_snap.uiRevision++;
        s_snap.rgbRevision++;
        unlockState();
        HwRgb::forceRefreshNow();
        HwDisplay::requestRedraw();
        s_lastFootswTapMs = nowMs;
        return;
    }

    // Standard pedals: zero-latency bypass/engage toggle!
    s_preTapBypassState = snap.bypassed;
    s_lastFootswTapMs   = nowMs;
    toggleBypass();
}

void onFootswitchDoubleTap()
{
    uint32_t nowMs = millis();
    RuntimeSnapshot snap;
    getSnapshot(snap);
    DspEffects::PedalModel* eng = getActiveEngine();
    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(snap.activeSlotIdx);

    // 1. Stereo Looper: Double-tap = STOP!
    if (eng && eng->engineId() == DspEffects::EngineId::StereoLooper) {
        eng->onLooperFootswitch(1);
        lockState();
        s_snap.uiRevision++;
        s_snap.rgbRevision++;
        unlockState();
        HwRgb::forceRefreshNow();
        HwDisplay::requestRedraw();
        showToast("LOOPER STOPPED", 1200);
        return;
    }

    // 2. Delay & Modulation pedals: Double-tap = Tap Tempo (restore pre-tap-1 bypass so pedal stays ON!)
    if (eng && sl &&
        (sl->recipe.category == DspEffects::CategoryId::DelayEcho ||
         sl->recipe.category == DspEffects::CategoryId::Modulation)) {
        uint32_t dt = (nowMs > s_lastFootswTapMs) ? (nowMs - s_lastFootswTapMs) : 350u;
        if (dt < 80u)   dt = 80u;
        if (dt > 2000u) dt = 2000u;

        // Restore pre-tap-1 bypass state so double-tapping doesn't accidentally leave pedal bypassed
        if (snap.bypassed != s_preTapBypassState) {
            setBypass(s_preTapBypassState, false);
        }
        eng->onTapTempo(static_cast<float>(dt));
        char msg[36];
        snprintf(msg, sizeof(msg), "TAP: %u BPM (%ums)",
                 static_cast<unsigned>(60000u / dt), static_cast<unsigned>(dt));
        showToast(msg, 1600);
        StorageNvs::requestSave();
        return;
    }

    // 3. Other pedals: second tap simply toggles bypass cleanly
    toggleBypass();
}

void onFootswitchLongPress()
{
    RuntimeSnapshot snap;
    getSnapshot(snap);
    DspEffects::PedalModel* eng = getActiveEngine();

    // 1. Stereo Looper: Long hold = Undo / Clear!
    if (eng && eng->engineId() == DspEffects::EngineId::StereoLooper) {
        eng->onLooperFootswitch(2);
        lockState();
        s_snap.uiRevision++;
        s_snap.rgbRevision++;
        unlockState();
        HwRgb::forceRefreshNow();
        HwDisplay::requestRedraw();
        showToast("LOOPER UNDO / CLEAR", 1600);
        return;
    }

    // 2. If already in Quick Chromatic Tuner -> exit back to previous pedal!
    if (s_inQuickTuner && s_preTunerSlotIdx >= 0 && s_preTunerSlotIdx < PedalLibrary::getInstalledCount()) {
        int prevSlot = s_preTunerSlotIdx;
        bool prevByp = s_preTunerBypassed;
        s_inQuickTuner    = false;
        s_preTunerSlotIdx = -1;
        loadSlot(prevSlot, false);
        setBypass(prevByp, false);
        showToast("TUNER EXIT", 1200);
        return;
    }

    // 3. Otherwise enter Quick Chromatic Tuner if a tuner slot is installed!
    int tunerSlot = -1;
    int total = PedalLibrary::getInstalledCount();
    for (int i = 0; i < total; i++) {
        const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(i);
        if (sl && sl->recipe.engineId == DspEffects::EngineId::ChromaticTuner) {
            tunerSlot = i;
            break;
        }
    }

    if (tunerSlot >= 0 && tunerSlot != snap.activeSlotIdx) {
        s_preTunerSlotIdx  = snap.activeSlotIdx;
        s_preTunerBypassed = snap.bypassed;
        s_inQuickTuner     = true;
        loadSlot(tunerSlot, false);
        setBypass(false, false); // Engage tuner so audio feeds YIN tracker
        showToast("TUNER ACTIVE (HOLD: EXIT)", 1600);
        return;
    }

    // Fallback if no tuner installed: immediate NVS preset save
    bool ok = StorageNvs::saveNow();
    showToast(ok ? "PRESET SAVED TO NVS" : "SAVE FAILED", 1600);
}

void setGlobalTrails(bool en, bool save)
{
    RuntimeSnapshot copy;
    lockState();
    s_snap.globalTrailsEnabled = en;
    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(s_snap.activeSlotIdx);
    s_snap.trailsActive = sl && sl->recipe.trails && en;
    s_snap.uiRevision++;
    copy = s_snap;
    unlockState();

    applyHardwareBypass(copy);
    HwDisplay::requestRedraw();
    if (save) StorageNvs::requestSave();
}

void setLcdBrightness(uint8_t b, bool save)
{
    if (b < 25) b = 25;
    lockState();
    s_snap.lcdBrightness = b;
    s_snap.uiRevision++;
    unlockState();

    HwDisplay::setBacklight(b);
    HwDisplay::requestRedraw();
    if (save) StorageNvs::requestSave();
}

void setLedBrightness(uint8_t b, bool save)
{
    if (b < 25) b = 25;
    lockState();
    s_snap.ledBrightness = b;
    s_snap.uiRevision++;
    s_snap.rgbRevision++;
    unlockState();

    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();
    if (save) StorageNvs::requestSave();
}

void setLedColorPreset(uint8_t preset, bool save)
{
    if (preset >= kLedPresetCount) preset = 0;
    lockState();
    s_snap.ledColorPreset = preset;
    s_snap.uiRevision++;
    s_snap.rgbRevision++;
    unlockState();

    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();
    if (save) StorageNvs::requestSave();
}

void onLibraryChanged(int preferredSlotIdx)
{
    int total = PedalLibrary::getInstalledCount();
    if (total <= 0) return;

    if (preferredSlotIdx >= 0) {
        if (preferredSlotIdx >= total) preferredSlotIdx = 0;
        loadSlot(preferredSlotIdx, true);
        return;
    }

    bool needReload = false;
    int clampedSlot = 0;
    lockState();
    if (s_snap.activeSlotIdx < 0 || s_snap.activeSlotIdx >= total) {
        s_snap.activeSlotIdx = 0;
        needReload = true;
    }
    clampedSlot = s_snap.activeSlotIdx;
    s_snap.uiRevision++;
    s_snap.rgbRevision++;
    unlockState();

    if (needReload) {
        loadSlot(clampedSlot, true);
    } else {
        HwRgb::forceRefreshNow();
        HwDisplay::requestRedraw();
    }
}

void tickHousekeeping()
{
    uint32_t nowMs = millis();
    bool changed = false;

    lockState();
    if (s_snap.uiMode != UiMode::Play && (nowMs - s_menuActiveMs) >= BoardConfig::MENU_TIMEOUT_MS) {
        s_snap.uiMode = UiMode::Play;
        s_snap.uiRevision++;
        s_snap.rgbRevision++;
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
    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(snap.activeSlotIdx);
    DspEffects::PedalModel* eng = sl ? DspEffects::getEngine(sl->recipe.engineId) : nullptr;
    if (!eng) return BoardConfig::COLOR_UNUSED_SLOT;

    uint8_t bank = snap.knobBank[knobIndex];
    int pIdx = static_cast<int>(bank) * DspEffects::NUM_PARAM_KNOBS + knobIndex;
    if (!eng->isParamUsed(pIdx)) {
        return BoardConfig::COLOR_UNUSED_SLOT;
    }

    const auto& def = eng->paramDef(pIdx);
    if (def.kind == DspEffects::ParamKind::Toggle) {
        return (eng->getParam(pIdx) >= 0.5f) ? BoardConfig::COLOR_TOGGLE_ON : BoardConfig::COLOR_TOGGLE_OFF;
    }
    if (bank == 0) return BoardConfig::COLOR_BANK_0;
    if (bank == 1) return BoardConfig::COLOR_BANK_1;
    return BoardConfig::COLOR_BANK_2;
}

BoardConfig::RgbColor getActivatedLedColor(const RuntimeSnapshot& snap)
{
    // CRITICAL: Strictly BLACK (0,0,0) when bypassed!
    if (snap.bypassed) {
        return BoardConfig::COLOR_BLACK;
    }
    if (snap.ledColorPreset > 0 && snap.ledColorPreset < kLedPresetCount) {
        return kLedPresetColors[snap.ledColorPreset];
    }
    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(snap.activeSlotIdx);
    if (!sl) return BoardConfig::COLOR_WHITE;
    const auto& lc = sl->recipe.ledColor;
    if (lc.r != 0 || lc.g != 0 || lc.b != 0) {
        return lc;
    }
    return DspEffects::getCategoryInfo(sl->recipe.category).color;
}

} // namespace PedalState

// ============================================================================
// ESP32 Arduino Entry Points (guarded out cleanly in SIM_HOST builds!)
// ============================================================================
#ifndef SIM_HOST
void setup()
{
    // 1. Strictly keep Bluetooth & WiFi OFF during audio playback (zero RF noise!)
    btStop();
    esp_bt_controller_disable();

    // 2. USB-C Serial Library Loader @ 115200 baud
    Serial.begin(115200);
    delay(80);
    Serial.printf("\n[BOOT] %s v%s (ESP32-A1S v2.3 ES8388)\n",
                  BoardConfig::FW_NAME, BoardConfig::FW_VERSION);

    // 3. Initialize shared state, 5.5 MB PSRAM DSP pool, and all 56 white-box DSP engines
    PedalState::initState();
    DspEffects::initAllEngines();
    Serial.printf("[DSP]  Initialized %d white-box engines across %d categories | Pool=%u KB (%s)\n",
                  DspEffects::getEngineCount(),
                  DspEffects::getCategoryCount(),
                  static_cast<unsigned>(DspEffects::getScratchPool().totalBytes() / 1024u),
                  DspEffects::getScratchPool().isInPsram() ? "PSRAM" : "SRAM");

    // 4. Mount LittleFS & load standalone PedalLibrary (/pedals/*.json, auto-seeds if empty)
    PedalLibrary::init();
    PedalLibrary::bindSlotToEngine(0);
    Serial.printf("[LIB]  Loaded %d / %d pedals (LittleFS %u / %u KB)\n",
                  PedalLibrary::getInstalledCount(),
                  BoardConfig::MAX_LIBRARY_PEDALS,
                  static_cast<unsigned>(PedalLibrary::getFsUsedBytes() / 1024u),
                  static_cast<unsigned>(PedalLibrary::getFsTotalBytes() / 1024u));

    // 5. Boot Blackstomp ES8388 Audio Engine (Core 1 I2S DSP task)
    bool codecOk = blackstompSetup(PedalState::getActiveEngine());
    Serial.printf("[AUDIO] ES8388=%s | Batch=%s | I2C=100kHz mutex\n",
                  codecOk ? "READY" : "NOT_FOUND",
                  isAltEs8388Batch() ? "3378/B238 (Wire1 33/32, BCK=27)" : "2974 (Wire 18/23, BCK=5)");

    // 6. Boot RMT Addressable RGB Bus on GPIO2 (21 GRB LEDs)
    bool rgbOk = HwRgb::begin();
    Serial.printf("[RGB]  RMT GPIO%d (%d LEDs) = %s\n",
                  BoardConfig::PIN_RGB_DATA, BoardConfig::NUM_RGB_LEDS, rgbOk ? "OK" : "ERR");

    // 7. Boot 2.4" BuyDisplay ER-TFT024-3 HSPI ILI9341 Landscape UI + GPIO4 PWM Backlight
    HwDisplay::begin();
    Serial.printf("[LCD]  ER-TFT024-3 HSPI ILI9341 320x240 (rot=%d) + GPIO4 PWM Backlight READY\n",
                  LCD_ROTATION_LANDSCAPE);

    // 8. Restore last active pedal, settings & per-pedal tweaks from NVS, start debounced saver
    StorageNvs::loadAll();
    StorageNvs::begin();

    // 9. Boot Interrupt-Driven TCA9555PWR 5-Encoder Driver (0x20 + GPIO34) & GPIO19 Footswitch
    bool expOk = HwEncoders::begin();
    Serial.printf("[CTRL] Expander 0x%02X=%s (%d enc) | EXP_INT=GPIO%d | FOOTSW=GPIO%d\n",
                  BoardConfig::I2C_ADDR_EXPANDER,
                  expOk ? (HwEncoders::getDetectedChip() == HwEncoders::ExpanderChip::TCA9555 ? "TCA9555PWR" : "MCP23017")
                        : "NOT_FOUND",
                  BoardConfig::NUM_ENCODERS,
                  BoardConfig::PIN_EXP_INT,
                  BoardConfig::PIN_FOOTSWITCH);

    // 10. Start USB-C Serial Library Loader task on Core 0
    SerialCli::begin();
    Serial.println(F("[CLI]  USB-C Pedal Loader Ready @ 115200 baud (HELP/INFO/LIST/INSTALL/UNINSTALL/EXPORT/FACTORY-RESET)"));

    HwRgb::forceRefreshNow();
    HwDisplay::requestRedraw();
}

void loop()
{
    // Core 1 remains 100% dedicated to real-time 44.1 kHz I2S audio DSP
    vTaskDelay(portMAX_DELAY);
}
#endif // !SIM_HOST
