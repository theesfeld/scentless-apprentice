#include "storage_nvs.h"
#include "board_config.h"
#include "pedal_state.h"
#include "dsp_effects.h"
#include "blackstomp.h"

#include <Arduino.h>
#include <Preferences.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <stdio.h>

namespace StorageNvs {

static constexpr const char* kNvsNamespace     = "scentless";
static constexpr uint8_t     kNvsSchemaVersion = 2; // v2: 4-column x 3-bank (12-param) layout

static volatile bool     _dirty       = false;
static volatile uint32_t _dirtyAtMs   = 0;
static TaskHandle_t      _nvsTask     = nullptr;

bool loadAll()
{
    Preferences prefs;
    if (!prefs.begin(kNvsNamespace, true)) {
        return false;
    }

    uint8_t savedSchema = prefs.getUChar("schema_ver", 1);
    int  savedPedal = prefs.getInt("pedal_id", 0);
    bool savedByp   = prefs.getBool("bypass", false);
    int  savedRange = prefs.getInt("conv_rng", 1);

    // Restore per-pedal parameter arrays only when NVS schema & byte length match current 4x3 layout
    const int count = DspEffects::getPedalCount();
    if (savedSchema == kNvsSchemaVersion) {
        for (int id = 0; id < count; id++) {
            DspEffects::PedalModel* p = DspEffects::getPedalById(id);
            if (!p) continue;
            char key[16];
            snprintf(key, sizeof(key), "p_%d", id);
            float vals[DspEffects::MAX_PARAMS_PER_PEDAL];
            if (prefs.getBytesLength(key) == sizeof(vals)) {
                prefs.getBytes(key, vals, sizeof(vals));
                for (int k = 0; k < DspEffects::MAX_PARAMS_PER_PEDAL; k++) {
                    if (p->isParamUsed(k)) {
                        p->setParam(k, vals[k]);
                    }
                }
            }
        }
    }

    // Restore optional custom LED override
    bool ledOverride = prefs.getBool("led_ovr", false);
    uint32_t ledRgb  = prefs.getUInt("led_rgb", 0);
    prefs.end();

    optimizeConversion(savedRange);
    if (savedPedal < 0 || savedPedal >= count) savedPedal = 0;
    PedalState::loadPedal(savedPedal, false);
    PedalState::setBypass(savedByp, false);
    if (ledOverride) {
        PedalState::setCustomLedColor(
            static_cast<uint8_t>((ledRgb >> 16) & 0xFF),
            static_cast<uint8_t>((ledRgb >> 8) & 0xFF),
            static_cast<uint8_t>(ledRgb & 0xFF)
        );
    }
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
    prefs.putInt("pedal_id", snap.activePedalId);
    prefs.putBool("bypass",  snap.bypassed);
    prefs.putInt("conv_rng", getOptimizedRange());
    prefs.putBool("led_ovr", snap.customLedOverride);
    uint32_t packedRgb = (static_cast<uint32_t>(snap.customLedColor.r) << 16) |
                         (static_cast<uint32_t>(snap.customLedColor.g) << 8)  |
                         static_cast<uint32_t>(snap.customLedColor.b);
    prefs.putUInt("led_rgb", packedRgb);

    // Persist active pedal's parameter values (12 floats = 4 knobs x 3 banks)
    DspEffects::PedalModel* p = DspEffects::getPedalById(snap.activePedalId);
    if (p) {
        char key[16];
        snprintf(key, sizeof(key), "p_%d", p->id());
        float vals[DspEffects::MAX_PARAMS_PER_PEDAL];
        for (int k = 0; k < DspEffects::MAX_PARAMS_PER_PEDAL; k++) {
            vals[k] = p->getParam(k);
        }
        prefs.putBytes(key, vals, sizeof(vals));
    }

    prefs.end();
    _dirty = false;
    return true;
}

static void nvs_storage_task(void* arg)
{
    (void)arg;
    while (true) {
        if (_dirty && (millis() - _dirtyAtMs) >= BoardConfig::NVS_SAVE_DEBOUNCE_MS) {
            saveNow();
        }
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
        &_nvsTask,
        BoardConfig::CORE_UI
    );
    return true;
}

void requestSave()
{
    _dirtyAtMs = millis();
    _dirty     = true;
}

} // namespace StorageNvs
