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
static constexpr uint8_t     kNvsSchemaVersion = 3; // v3: Slug-keyed loadable library + standalone settings

static volatile bool     s_dirty     = false;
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

    if (s_simStore.schemaVer == kNvsSchemaVersion) {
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

    optimizeConversion(saConstrain(s_simStore.convRange, 0, 4));
    PedalState::setGlobalTrails(s_simStore.trailsEn, false);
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

    s_dirty = false;
    return saveSimStoreToFile();
}

bool begin()
{
    return true;
}

#else // ESP32 NVS Preferences

static TaskHandle_t s_nvsTask = nullptr;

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

    uint8_t savedSchema = prefs.getUChar("schema_ver", 0);
    String  savedSlug   = prefs.getString("active_slug", "");
    bool    savedByp    = prefs.getBool("bypass", false);
    int     savedRange  = prefs.getInt("conv_rng", 1);
    bool    savedTrails = prefs.getBool("trails_en", true);
    uint8_t savedLcdBl  = prefs.getUChar("lcd_bl", BoardConfig::LCD_BL_DEFAULT);
    uint8_t savedLedBr  = prefs.getUChar("led_br", 255);
    uint8_t savedLedPre = prefs.getUChar("led_pre", 0);

    const int count = PedalLibrary::getInstalledCount();
    if (savedSchema == kNvsSchemaVersion) {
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
    }
    prefs.end();

    optimizeConversion(constrain(savedRange, 0, 4));
    PedalState::setGlobalTrails(savedTrails, false);
    PedalState::setLcdBrightness(savedLcdBl, false);
    PedalState::setLedBrightness(savedLedBr, false);
    PedalState::setLedColorPreset(savedLedPre, false);

    int slotIdx = (savedSlug.length() > 0) ? PedalLibrary::findSlotBySlug(savedSlug.c_str()) : 0;
    if (slotIdx < 0) slotIdx = 0;
    PedalState::loadSlot(slotIdx, false);
    PedalState::setBypass(savedByp, false);
    return true;
}

bool saveNow()
{
    PedalState::RuntimeSnapshot snap;
    PedalState::getSnapshot(snap);

    Preferences prefs;
    if (!prefs.begin(kNvsNamespace, false)) {
        return false;
    }

    prefs.putUChar("schema_ver", kNvsSchemaVersion);
    prefs.putBool("bypass", snap.bypassed);
    prefs.putInt("conv_rng", getOptimizedRange());
    prefs.putBool("trails_en", snap.globalTrailsEnabled);
    prefs.putUChar("lcd_bl", snap.lcdBrightness);
    prefs.putUChar("led_br", snap.ledBrightness);
    prefs.putUChar("led_pre", snap.ledColorPreset);

    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(snap.activeSlotIdx);
    if (sl) {
        prefs.putString("active_slug", sl->recipe.slug);
        char key[16];
        makeSlugParamKey(sl->recipe.slug, key, sizeof(key));
        prefs.putBytes(key, sl->currentParams, sizeof(sl->currentParams));
    }

    prefs.end();
    s_dirty = false;
    return true;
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
        4096,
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

void tickDebouncedSave(uint32_t nowMs)
{
    if (s_dirty && (nowMs - s_dirtyAtMs) >= BoardConfig::NVS_SAVE_DEBOUNCE_MS) {
        saveNow();
    }
}

} // namespace StorageNvs
