#include "storage_nvs.h"
#include "board_config.h"
#include "pedal_library.h"
#include "pedal_state.h"
#include "dsp_effects.h"
#include "blackstomp.h"
#include "platform_compat.h"

#include <stdio.h>
#include <string.h>

#ifdef SIM_HOST
    #include <map>
    #include <string>
    #include <vector>
#else
    #include <Arduino.h>
    #include <Preferences.h>
    #include <freertos/FreeRTOS.h>
    #include <freertos/task.h>
#endif

namespace StorageNvs {

static constexpr const char* kNvsNamespace     = "scentless";
static constexpr uint8_t     kNvsSchemaVersion = 4; // v4: Full V3.1 global settings + LittleFS last_params.jsonl

static volatile bool     s_dirty     = false;
static volatile bool     s_immediate = false;
static volatile uint32_t s_dirtyAtMs = 0;

// Deterministic FNV-1a 32-bit slug hash -> compact 10-char NVS key ("p_1234abcd", fits <= 15-char NVS limit)
static void makeSlugParamKey(const char* slug, char* keyOut, size_t keyLen)
{
    uint32_t h = 2166136261u;
    if (slug) {
        for (const char* p = slug; *p != '\0'; p++) {
            h ^= static_cast<uint8_t>(*p);
            h *= 16777619u;
        }
    }
    snprintf(keyOut, keyLen, "p_%08x", static_cast<unsigned>(h));
}

#ifdef SIM_HOST

struct SimNvsRecord {
    bool     initialized = false;
    uint8_t  schemaVer   = kNvsSchemaVersion;
    char     activeSlug[32] = {};
    bool     bypass      = false;
    int      convRange   = 1;
    bool     trailsEn    = true;
    uint8_t  tunerTrig   = 0;   // 0=Hold, 1=DoubleTap, 2=Off
    uint16_t holdMs      = 650;
    uint16_t dtapMs      = 400;
    bool     tunerMute   = true;
    uint16_t tunerRef    = 440;
    bool     tapEn       = true;
    bool     remLast     = true;
    uint8_t  lcdBright   = BoardConfig::LCD_BL_DEFAULT;
    uint8_t  ledBright   = 255;
    uint8_t  ledPreset   = 0;
    std::map<std::string, std::vector<float>> slotParams;
};

static SimNvsRecord s_simStore;
static std::string  s_simFilePath;

void setSimStorePath(const char* path)
{
    s_simFilePath = (path && path[0]) ? path : "";
}

static bool loadSimStoreFromFile()
{
    if (s_simFilePath.empty()) return s_simStore.initialized;
    FILE* fp = fopen(s_simFilePath.c_str(), "rb");
    if (!fp) return false;
    s_simStore = SimNvsRecord{};
    char line[512];
    while (fgets(line, sizeof(line), fp)) {
        size_t len = strlen(line);
        while (len > 0 && (line[len - 1] == '\n' || line[len - 1] == '\r')) line[--len] = '\0';
        char* eq = strchr(line, '=');
        if (!eq) continue;
        *eq = '\0';
        const char* k = line;
        const char* v = eq + 1;
        if (strcmp(k, "schema_ver") == 0) {
            s_simStore.schemaVer = static_cast<uint8_t>(atoi(v));
        } else if (strcmp(k, "active_slug") == 0) {
            snprintf(s_simStore.activeSlug, sizeof(s_simStore.activeSlug), "%s", v);
        } else if (strcmp(k, "bypass") == 0) {
            s_simStore.bypass = (atoi(v) != 0);
        } else if (strcmp(k, "conv_rng") == 0) {
            s_simStore.convRange = atoi(v);
        } else if (strcmp(k, "trails_en") == 0) {
            s_simStore.trailsEn = (atoi(v) != 0);
        } else if (strcmp(k, "tuner_trig") == 0) {
            s_simStore.tunerTrig = static_cast<uint8_t>(atoi(v));
        } else if (strcmp(k, "hold_ms") == 0) {
            s_simStore.holdMs = static_cast<uint16_t>(atoi(v));
        } else if (strcmp(k, "dtap_ms") == 0) {
            s_simStore.dtapMs = static_cast<uint16_t>(atoi(v));
        } else if (strcmp(k, "tuner_mute") == 0) {
            s_simStore.tunerMute = (atoi(v) != 0);
        } else if (strcmp(k, "tuner_ref") == 0) {
            s_simStore.tunerRef = static_cast<uint16_t>(atoi(v));
        } else if (strcmp(k, "tap_en") == 0) {
            s_simStore.tapEn = (atoi(v) != 0);
        } else if (strcmp(k, "rem_last") == 0) {
            s_simStore.remLast = (atoi(v) != 0);
        } else if (strcmp(k, "lcd_bl") == 0) {
            s_simStore.lcdBright = static_cast<uint8_t>(atoi(v));
        } else if (strcmp(k, "led_br") == 0) {
            s_simStore.ledBright = static_cast<uint8_t>(atoi(v));
        } else if (strcmp(k, "led_pre") == 0) {
            s_simStore.ledPreset = static_cast<uint8_t>(atoi(v));
        } else if (strncmp(k, "p_", 2) == 0) {
            std::vector<float> vals(DspEffects::MAX_PARAMS_PER_PEDAL, 0.5f);
            const char* p = v;
            for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL && *p; i++) {
                char* endp = nullptr;
                vals[static_cast<size_t>(i)] = strtof(p, &endp);
                if (!endp || endp == p) break;
                p = (*endp == ',') ? (endp + 1) : endp;
            }
            s_simStore.slotParams[k] = vals;
        }
    }
    fclose(fp);
    s_simStore.initialized = true;
    return true;
}

static bool saveSimStoreToFile()
{
    if (s_simFilePath.empty()) return true;
    FILE* fp = fopen(s_simFilePath.c_str(), "wb");
    if (!fp) return false;
    fprintf(fp, "schema_ver=%u\n", static_cast<unsigned>(s_simStore.schemaVer));
    fprintf(fp, "active_slug=%s\n", s_simStore.activeSlug);
    fprintf(fp, "bypass=%d\n", s_simStore.bypass ? 1 : 0);
    fprintf(fp, "conv_rng=%d\n", s_simStore.convRange);
    fprintf(fp, "trails_en=%d\n", s_simStore.trailsEn ? 1 : 0);
    fprintf(fp, "tuner_trig=%u\n", static_cast<unsigned>(s_simStore.tunerTrig));
    fprintf(fp, "hold_ms=%u\n", static_cast<unsigned>(s_simStore.holdMs));
    fprintf(fp, "dtap_ms=%u\n", static_cast<unsigned>(s_simStore.dtapMs));
    fprintf(fp, "tuner_mute=%d\n", s_simStore.tunerMute ? 1 : 0);
    fprintf(fp, "tuner_ref=%u\n", static_cast<unsigned>(s_simStore.tunerRef));
    fprintf(fp, "tap_en=%d\n", s_simStore.tapEn ? 1 : 0);
    fprintf(fp, "rem_last=%d\n", s_simStore.remLast ? 1 : 0);
    fprintf(fp, "lcd_bl=%u\n", static_cast<unsigned>(s_simStore.lcdBright));
    fprintf(fp, "led_br=%u\n", static_cast<unsigned>(s_simStore.ledBright));
    fprintf(fp, "led_pre=%u\n", static_cast<unsigned>(s_simStore.ledPreset));
    for (const auto& kv : s_simStore.slotParams) {
        fprintf(fp, "%s=", kv.first.c_str());
        for (size_t i = 0; i < kv.second.size(); i++) {
            fprintf(fp, "%s%.4f", (i > 0) ? "," : "", kv.second[i]);
        }
        fprintf(fp, "\n");
    }
    fclose(fp);
    return true;
}

bool loadAll()
{
    if (!loadSimStoreFromFile()) {
        return false;
    }

    if (s_simStore.schemaVer >= 3) {
        int count = PedalLibrary::getInstalledCount();
        for (int i = 0; i < count; i++) {
            const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(i);
            if (!sl) continue;
            char key[16];
            makeSlugParamKey(sl->recipe.slug, key, sizeof(key));
            auto it = s_simStore.slotParams.find(key);
            if (it != s_simStore.slotParams.end() &&
                it->second.size() == DspEffects::MAX_PARAMS_PER_PEDAL) {
                for (int k = 0; k < DspEffects::MAX_PARAMS_PER_PEDAL; k++) {
                    PedalLibrary::updateSlotParam(i, k, it->second[static_cast<size_t>(k)]);
                }
            }
        }
    }
    // Load comprehensive per-pedal last settings from last_params.jsonl (overlays legacy NVS slots)
    PedalLibrary::loadAllLastParamsFromFs();

    optimizeConversion(saConstrain(s_simStore.convRange, 0, 4));
    PedalState::setGlobalTrails(s_simStore.trailsEn, false);
    PedalState::setTunerTrigger(
        static_cast<PedalState::TunerTriggerMode>((s_simStore.tunerTrig <= 2) ? s_simStore.tunerTrig : 0),
        false);
    PedalState::setHoldTimeMs(s_simStore.holdMs, false);
    PedalState::setDoubleTapWindowMs(s_simStore.dtapMs, false);
    PedalState::setTunerMuteOutput(s_simStore.tunerMute, false);
    PedalState::setTunerRefHz(s_simStore.tunerRef, false);
    PedalState::setTapTempoEnabled(s_simStore.tapEn, false);
    PedalState::setRememberLastParams(s_simStore.remLast, false);
    PedalState::setLcdBrightness(s_simStore.lcdBright, false);
    PedalState::setLedBrightness(s_simStore.ledBright, false);
    PedalState::setLedColorPreset(s_simStore.ledPreset, false);

    int slotIdx = PedalLibrary::findSlotBySlug(s_simStore.activeSlug);
    if (slotIdx < 0) slotIdx = 0;
    PedalState::loadSlot(slotIdx, false);
    PedalState::setBypass(s_simStore.bypass, false);
    return true;
}

bool saveNow()
{
    PedalState::RuntimeSnapshot snap;
    PedalState::getSnapshot(snap);

    s_simStore.initialized = true;
    s_simStore.schemaVer   = kNvsSchemaVersion;
    s_simStore.bypass      = snap.bypassed;
    s_simStore.convRange   = getOptimizedRange();
    s_simStore.trailsEn    = snap.globalTrailsEnabled;
    s_simStore.tunerTrig   = static_cast<uint8_t>(snap.tunerTrigger);
    s_simStore.holdMs      = snap.holdTimeMs;
    s_simStore.dtapMs      = snap.doubleTapWindowMs;
    s_simStore.tunerMute   = snap.tunerMuteOutput;
    s_simStore.tunerRef    = snap.tunerRefHz;
    s_simStore.tapEn       = snap.tapTempoEnabled;
    s_simStore.remLast     = snap.rememberLastParams;
    s_simStore.lcdBright   = snap.lcdBrightness;
    s_simStore.ledBright   = snap.ledBrightness;
    s_simStore.ledPreset   = snap.ledColorPreset;

    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(snap.activeSlotIdx);
    if (sl) {
        snprintf(s_simStore.activeSlug, sizeof(s_simStore.activeSlug), "%s", sl->recipe.slug);
        char key[16];
        makeSlugParamKey(sl->recipe.slug, key, sizeof(key));
        std::vector<float> vals(DspEffects::MAX_PARAMS_PER_PEDAL);
        for (int k = 0; k < DspEffects::MAX_PARAMS_PER_PEDAL; k++) {
            vals[static_cast<size_t>(k)] = sl->currentParams[k];
        }
        s_simStore.slotParams[key] = vals;
    }

    PedalLibrary::saveAllLastParamsToFs();
    s_dirty     = false;
    s_immediate = false;
    return saveSimStoreToFile();
}

bool begin()
{
    return true;
}

#else // ESP32 NVS Preferences

static TaskHandle_t s_nvsTask = nullptr;

// Single atomic POD blob for ALL V3.1 global settings (~52 bytes -> 1 single NVS flash commit!)
// Eliminates 15 back-to-back NVS commits that cause SPI-flash cache stalls & WDT timeouts.
struct __attribute__((packed)) NvsSettingsBlob {
    uint32_t magic;         // 0x53413331 ('SA31')
    uint8_t  schemaVer;     // kNvsSchemaVersion (4)
    uint8_t  bypass;        // 0/1
    int8_t   convRange;     // 0..4
    uint8_t  trailsEn;      // 0/1
    uint8_t  tunerTrig;     // 0=Hold, 1=DoubleTap, 2=Off
    uint8_t  tunerMute;     // 0/1
    uint8_t  tapEn;         // 0/1
    uint8_t  remLast;       // 0/1
    uint16_t holdMs;        // 300..1500
    uint16_t dtapMs;        // 150..800
    uint16_t tunerRef;      // 432..448
    uint8_t  lcdBright;     // 25..255
    uint8_t  ledBright;     // 25..255
    uint8_t  ledPreset;     // 0..7
    uint8_t  reserved;      // 0
    char     activeSlug[32];
};
static constexpr uint32_t kNvsBlobMagic = 0x53413331u;

void setSimStorePath(const char* path)
{
    (void)path;
}

bool loadAll()
{
    Preferences prefs;
    if (!prefs.begin(kNvsNamespace, true)) {
        return false;
    }

    NvsSettingsBlob blob = {};
    bool loadedBlob = false;
    if (prefs.getBytesLength("cfg_v4") == sizeof(NvsSettingsBlob)) {
        if (prefs.getBytes("cfg_v4", &blob, sizeof(NvsSettingsBlob)) == sizeof(NvsSettingsBlob) &&
            blob.magic == kNvsBlobMagic && blob.schemaVer == kNvsSchemaVersion) {
            blob.activeSlug[sizeof(blob.activeSlug) - 1] = '\0';
            loadedBlob = true;
        }
    }

    char     savedSlug[32] = {};
    bool     savedByp      = false;
    int      savedRange    = 1;
    bool     savedTrails   = true;
    uint8_t  savedTrig     = 0;
    uint16_t savedHold     = 650;
    uint16_t savedDtap     = 400;
    bool     savedMute     = true;
    uint16_t savedRef      = 440;
    bool     savedTapEn    = true;
    bool     savedRemLst   = true;
    uint8_t  savedLcdBl    = BoardConfig::LCD_BL_DEFAULT;
    uint8_t  savedLedBr    = 255;
    uint8_t  savedLedPre   = 0;

    if (loadedBlob) {
        snprintf(savedSlug, sizeof(savedSlug), "%s", blob.activeSlug);
        savedByp    = (blob.bypass != 0);
        savedRange  = static_cast<int>(blob.convRange);
        savedTrails = (blob.trailsEn != 0);
        savedTrig   = blob.tunerTrig;
        savedHold   = blob.holdMs;
        savedDtap   = blob.dtapMs;
        savedMute   = (blob.tunerMute != 0);
        savedRef    = blob.tunerRef;
        savedTapEn  = (blob.tapEn != 0);
        savedRemLst = (blob.remLast != 0);
        savedLcdBl  = blob.lcdBright;
        savedLedBr  = blob.ledBright;
        savedLedPre = blob.ledPreset;
    } else {
        // Backward-compatible migration path for legacy v3 NVS namespaces
        uint8_t savedSchema = prefs.getUChar("schema_ver", 0);
        if (savedSchema == 3) {
            String s = prefs.getString("active_slug", "");
            snprintf(savedSlug, sizeof(savedSlug), "%s", s.c_str());
            savedByp    = prefs.getBool("bypass", false);
            savedRange  = prefs.getInt("conv_rng", 1);
            savedTrails = prefs.getBool("trails_en", true);
            savedLcdBl  = prefs.getUChar("lcd_bl", BoardConfig::LCD_BL_DEFAULT);
            savedLedPre = prefs.getUChar("led_pre", 0);
            const int count = PedalLibrary::getInstalledCount();
            for (int i = 0; i < count; i++) {
                const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(i);
                if (!sl) continue;
                char key[16];
                makeSlugParamKey(sl->recipe.slug, key, sizeof(key));
                float vals[DspEffects::MAX_PARAMS_PER_PEDAL];
                if (prefs.getBytesLength(key) == sizeof(vals)) {
                    prefs.getBytes(key, vals, sizeof(vals));
                    for (int k = 0; k < DspEffects::MAX_PARAMS_PER_PEDAL; k++) {
                        PedalLibrary::updateSlotParam(i, k, vals[k]);
                    }
                }
            }
        } else {
            prefs.end();
            PedalLibrary::loadAllLastParamsFromFs();
            return false;
        }
    }
    prefs.end();

    // Load modified pedals' saved last settings from LittleFS /last_params.jsonl
    PedalLibrary::loadAllLastParamsFromFs();

    optimizeConversion(constrain(savedRange, 0, 4));
    PedalState::setGlobalTrails(savedTrails, false);
    PedalState::setTunerTrigger(
        static_cast<PedalState::TunerTriggerMode>((savedTrig <= 2) ? savedTrig : 0),
        false);
    PedalState::setHoldTimeMs(savedHold, false);
    PedalState::setDoubleTapWindowMs(savedDtap, false);
    PedalState::setTunerMuteOutput(savedMute, false);
    PedalState::setTunerRefHz(savedRef, false);
    PedalState::setTapTempoEnabled(savedTapEn, false);
    PedalState::setRememberLastParams(savedRemLst, false);
    PedalState::setLcdBrightness(savedLcdBl, false);
    PedalState::setLedBrightness(savedLedBr, false);
    PedalState::setLedColorPreset(savedLedPre, false);

    int slotIdx = (savedSlug[0] != '\0') ? PedalLibrary::findSlotBySlug(savedSlug) : 0;
    if (slotIdx < 0) slotIdx = 0;
    PedalState::loadSlot(slotIdx, false);
    PedalState::setBypass(savedByp, false);
    return true;
}

bool saveNow()
{
    PedalState::RuntimeSnapshot snap;
    PedalState::getSnapshot(snap);

    NvsSettingsBlob blob = {};
    blob.magic     = kNvsBlobMagic;
    blob.schemaVer = kNvsSchemaVersion;
    blob.bypass    = snap.bypassed ? 1 : 0;
    blob.convRange = static_cast<int8_t>(constrain(getOptimizedRange(), 0, 4));
    blob.trailsEn  = snap.globalTrailsEnabled ? 1 : 0;
    blob.tunerTrig = static_cast<uint8_t>(snap.tunerTrigger);
    blob.tunerMute = snap.tunerMuteOutput ? 1 : 0;
    blob.tapEn     = snap.tapTempoEnabled ? 1 : 0;
    blob.remLast   = snap.rememberLastParams ? 1 : 0;
    blob.holdMs    = snap.holdTimeMs;
    blob.dtapMs    = snap.doubleTapWindowMs;
    blob.tunerRef  = snap.tunerRefHz;
    blob.lcdBright = snap.lcdBrightness;
    blob.ledBright = snap.ledBrightness;
    blob.ledPreset = snap.ledColorPreset;
    blob.reserved  = 0;

    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(snap.activeSlotIdx);
    if (sl) {
        snprintf(blob.activeSlug, sizeof(blob.activeSlug), "%s", sl->recipe.slug);
    }

    Preferences prefs;
    if (!prefs.begin(kNvsNamespace, false)) {
        return false;
    }
    size_t written = prefs.putBytes("cfg_v4", &blob, sizeof(blob));
    prefs.end();

    // Persist any modified pedals' last knob settings atomically to LittleFS /last_params.jsonl
    PedalLibrary::saveAllLastParamsToFs();
    s_dirty     = false;
    s_immediate = false;
    return (written == sizeof(blob));
}

static void nvs_storage_task(void* arg)
{
    (void)arg;
    while (true) {
        tickDebouncedSave(millis());
        vTaskDelay(pdMS_TO_TICKS(250));
    }
}

bool begin()
{
    xTaskCreatePinnedToCore(
        nvs_storage_task,
        "nvs_storage",
        6144,
        nullptr,
        BoardConfig::PRIO_NVS_STORAGE,
        &s_nvsTask,
        BoardConfig::CORE_UI
    );
    return true;
}

#endif // SIM_HOST

void requestSave()
{
    s_dirtyAtMs = millis();
    s_dirty     = true;
}

void requestSaveImmediate()
{
#ifdef SIM_HOST
    saveNow();
#else
    s_dirty     = true;
    s_immediate = true;
#endif
}

void tickDebouncedSave(uint32_t nowMs)
{
    if (s_dirty && (s_immediate || (nowMs - s_dirtyAtMs) >= BoardConfig::NVS_SAVE_DEBOUNCE_MS)) {
        saveNow();
    }
}

} // namespace StorageNvs
