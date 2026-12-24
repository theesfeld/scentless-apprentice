#include "serial_cli.h"
#include "board_config.h"
#include "pedal_state.h"
#include "dsp_effects.h"
#include "hw_encoders.h"
#include "hw_rgb.h"
#include "storage_nvs.h"
#include "blackstomp.h"

#include <Arduino.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

namespace SerialCli {

static void printHelp()
{
    Serial.println(F("{\"ok\":true,\"commands\":["
                     "\"LIST\","
                     "\"LOAD <id|slug>\","
                     "\"SET <param 0..11> <val 0..100 or 0.0..1.0>\","
                     "\"BYPASS [0|1|TOGGLE]\","
                     "\"LED <r> <g> <b> | AUTO\","
                     "\"TEST-LED [CHASE | OFF | <idx 0..20> <r> <g> <b>]\","
                     "\"GAIN <0..4>\","
                     "\"STATUS\","
                     "\"SAVE\","
                     "\"HELP\"]}"));
}

static void cmdList()
{
    Serial.print(F("{\"ok\":true,\"pedals\":["));
    int count = DspEffects::getPedalCount();
    for (int i = 0; i < count; i++) {
        DspEffects::PedalModel* p = DspEffects::getPedalById(i);
        if (!p) continue;
        const auto& cat = DspEffects::getCategoryInfo(p->category());
        if (i > 0) Serial.print(',');
        Serial.printf("{\"id\":%d,\"slug\":\"%s\",\"name\":\"%s\",\"category\":\"%s\",\"trails\":%s,\"params\":%d}",
                      p->id(), p->slug(), p->displayName(), cat.name,
                      p->supportsTrails() ? "true" : "false", p->activeParamCount());
    }
    Serial.println(F("]}"));
}

static void cmdStatus()
{
    PedalState::RuntimeSnapshot snap;
    PedalState::getSnapshot(snap);
    DspEffects::PedalModel* p = DspEffects::getPedalById(snap.activePedalId);
    const auto& cat = p ? DspEffects::getCategoryInfo(p->category())
                        : DspEffects::getCategoryInfo(DspEffects::CategoryId::Distortion);
    BoardConfig::RgbColor ledCol = PedalState::getActivatedLedColor(snap);

    const char* expName = "NONE";
    if (HwEncoders::getDetectedChip() == HwEncoders::ExpanderChip::TCA9555) expName = "TCA9555";
    else if (HwEncoders::getDetectedChip() == HwEncoders::ExpanderChip::MCP23017) expName = "MCP23017";

    Serial.printf("{\"ok\":true,\"fw\":\"%s\",\"num_encoders\":%d,\"num_param_knobs\":%d,\"num_rgb_leds\":%d,"
                  "\"pedal_id\":%d,\"slug\":\"%s\",\"name\":\"%s\","
                  "\"category\":\"%s\",\"bypass\":%s,\"trails\":%s,"
                  "\"knob_banks\":[%u,%u,%u,%u],"
                  "\"led\":[%u,%u,%u],\"led_override\":%s,\"led_test\":%s,"
                  "\"conv_range\":%d,\"codec_ready\":%s,\"es8388_batch\":\"%s\","
                  "\"expander\":\"%s\",\"expander_port\":\"0x%04X\",\"cpu_pct\":%.1f,\"audio_fps\":%d,"
                  "\"heap_free\":%u,\"psram_free\":%u,\"params\":[",
                  BoardConfig::FW_VERSION,
                  BoardConfig::NUM_ENCODERS,
                  DspEffects::NUM_PARAM_KNOBS,
                  BoardConfig::NUM_RGB_LEDS,
                  snap.activePedalId,
                  p ? p->slug() : "",
                  p ? p->displayName() : "",
                  cat.name,
                  snap.bypassed ? "true" : "false",
                  snap.trailsActive ? "true" : "false",
                  static_cast<unsigned>(snap.knobBank[0] + 1),
                  static_cast<unsigned>(snap.knobBank[1] + 1),
                  static_cast<unsigned>(snap.knobBank[2] + 1),
                  static_cast<unsigned>(snap.knobBank[3] + 1),
                  ledCol.r, ledCol.g, ledCol.b,
                  snap.customLedOverride ? "true" : "false",
                  HwRgb::isTestModeActive() ? "true" : "false",
                  getOptimizedRange(),
                  isCodecReady() ? "true" : "false",
                  isAltEs8388Batch() ? "3378/B238" : "2974",
                  expName,
                  static_cast<unsigned>(HwEncoders::getLastPortState()),
                  getCpuUsage() * 100.0f,
                  getAudioFps(),
                  static_cast<unsigned>(ESP.getFreeHeap()),
                  static_cast<unsigned>(ESP.getFreePsram()));

    bool first = true;
    if (p) {
        for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
            if (!p->isParamUsed(i)) continue;
            char valBuf[16];
            p->formatParamValue(i, valBuf, sizeof(valBuf));
            if (!first) Serial.print(',');
            first = false;
            int knobNum = (i % DspEffects::NUM_PARAM_KNOBS) + 1;
            int bankNum = (i / DspEffects::NUM_PARAM_KNOBS) + 1;
            Serial.printf("{\"idx\":%d,\"knob\":%d,\"bank\":%d,\"name\":\"%s\",\"norm\":%.3f,\"display\":\"%s\"}",
                          i, knobNum, bankNum, p->paramDef(i).name, p->getParam(i), valBuf);
        }
    }
    Serial.println(F("]}"));
}

static void handleLine(char* line)
{
    // Strip leading/trailing whitespace
    while (*line && isspace(static_cast<unsigned char>(*line))) line++;
    size_t len = strlen(line);
    while (len > 0 && isspace(static_cast<unsigned char>(line[len - 1]))) {
        line[--len] = '\0';
    }
    if (len == 0) return;

    char* cmd = strtok(line, " \t");
    if (!cmd) return;

    if (strcasecmp(cmd, "HELP") == 0 || strcmp(cmd, "?") == 0) {
        printHelp();
    } else if (strcasecmp(cmd, "LIST") == 0) {
        cmdList();
    } else if (strcasecmp(cmd, "STATUS") == 0) {
        cmdStatus();
    } else if (strcasecmp(cmd, "LOAD") == 0) {
        char* arg = strtok(nullptr, " \t");
        if (!arg) {
            Serial.println(F("{\"ok\":false,\"err\":\"usage: LOAD <id|slug>\"}"));
            return;
        }
        DspEffects::PedalModel* target = nullptr;
        if (isdigit(static_cast<unsigned char>(arg[0]))) {
            target = DspEffects::getPedalById(atoi(arg));
        } else {
            target = DspEffects::getPedalBySlug(arg);
        }
        if (!target) {
            Serial.println(F("{\"ok\":false,\"err\":\"unknown pedal\"}"));
            return;
        }
        PedalState::loadPedal(target->id(), true);
        Serial.printf("{\"ok\":true,\"loaded_id\":%d,\"name\":\"%s\"}\n", target->id(), target->displayName());
    } else if (strcasecmp(cmd, "SET") == 0) {
        char* pStr = strtok(nullptr, " \t");
        char* vStr = strtok(nullptr, " \t");
        if (!pStr || !vStr) {
            Serial.println(F("{\"ok\":false,\"err\":\"usage: SET <p 0..11> <v>\"}"));
            return;
        }
        int pIdx = atoi(pStr);
        float v  = strtof(vStr, nullptr);
        // Accept both normalized 0.0..1.0 and percentage 0..100 cleanly
        if (v > 1.0f) v /= 100.0f;
        if (v < 0.0f) v = 0.0f;
        if (v > 1.0f) v = 1.0f;
        if (pIdx < 0 || pIdx >= DspEffects::MAX_PARAMS_PER_PEDAL) {
            Serial.println(F("{\"ok\":false,\"err\":\"param index out of range 0..11\"}"));
            return;
        }
        PedalState::setParameterValue(pIdx, v, true);
        Serial.printf("{\"ok\":true,\"param\":%d,\"knob\":%d,\"bank\":%d,\"norm\":%.3f}\n",
                      pIdx, (pIdx % DspEffects::NUM_PARAM_KNOBS) + 1,
                      (pIdx / DspEffects::NUM_PARAM_KNOBS) + 1, v);
    } else if (strcasecmp(cmd, "BYPASS") == 0) {
        char* arg = strtok(nullptr, " \t");
        if (!arg || strcasecmp(arg, "TOGGLE") == 0) {
            PedalState::toggleBypass();
        } else if (strcmp(arg, "1") == 0 || strcasecmp(arg, "ON") == 0 || strcasecmp(arg, "TRUE") == 0) {
            PedalState::setBypass(true, true);
        } else {
            PedalState::setBypass(false, true);
        }
        PedalState::RuntimeSnapshot snap;
        PedalState::getSnapshot(snap);
        Serial.printf("{\"ok\":true,\"bypass\":%s}\n", snap.bypassed ? "true" : "false");
    } else if (strcasecmp(cmd, "LED") == 0) {
        char* a1 = strtok(nullptr, " \t");
        if (!a1) {
            Serial.println(F("{\"ok\":false,\"err\":\"usage: LED <r> <g> <b> | AUTO\"}"));
            return;
        }
        if (strcasecmp(a1, "AUTO") == 0) {
            PedalState::clearCustomLedColor();
            Serial.println(F("{\"ok\":true,\"led_override\":false}"));
            return;
        }
        char* a2 = strtok(nullptr, " \t");
        char* a3 = strtok(nullptr, " \t");
        if (!a2 || !a3) {
            Serial.println(F("{\"ok\":false,\"err\":\"usage: LED <r> <g> <b>\"}"));
            return;
        }
        int r = constrain(atoi(a1), 0, 255);
        int g = constrain(atoi(a2), 0, 255);
        int b = constrain(atoi(a3), 0, 255);
        PedalState::setCustomLedColor(static_cast<uint8_t>(r), static_cast<uint8_t>(g), static_cast<uint8_t>(b));
        Serial.printf("{\"ok\":true,\"led\":[%d,%d,%d],\"led_override\":true}\n", r, g, b);
    } else if (strcasecmp(cmd, "TEST-LED") == 0 || strcasecmp(cmd, "TESTLED") == 0) {
        char* a1 = strtok(nullptr, " \t");
        if (!a1 || strcasecmp(a1, "CHASE") == 0) {
            HwRgb::startTestChase();
            Serial.printf("{\"ok\":true,\"test_led\":\"chase\",\"count\":%d}\n", BoardConfig::NUM_RGB_LEDS);
            return;
        }
        if (strcasecmp(a1, "OFF") == 0 || strcasecmp(a1, "STOP") == 0) {
            HwRgb::stopTestMode();
            Serial.println(F("{\"ok\":true,\"test_led\":\"off\"}"));
            return;
        }
        int idx = atoi(a1);
        if (idx < 0 || idx >= BoardConfig::NUM_RGB_LEDS) {
            Serial.println(F("{\"ok\":false,\"err\":\"led index out of range 0..20\"}"));
            return;
        }
        char* a2 = strtok(nullptr, " \t");
        char* a3 = strtok(nullptr, " \t");
        char* a4 = strtok(nullptr, " \t");
        int r = a2 ? constrain(atoi(a2), 0, 255) : 255;
        int g = a3 ? constrain(atoi(a3), 0, 255) : 255;
        int b = a4 ? constrain(atoi(a4), 0, 255) : 255;
        HwRgb::startTestSingleLed(idx, { static_cast<uint8_t>(r), static_cast<uint8_t>(g), static_cast<uint8_t>(b) });
        Serial.printf("{\"ok\":true,\"test_led\":\"single\",\"idx\":%d,\"rgb\":[%d,%d,%d]}\n", idx, r, g, b);
    } else if (strcasecmp(cmd, "GAIN") == 0) {
        char* arg = strtok(nullptr, " \t");
        if (!arg) {
            Serial.printf("{\"ok\":true,\"conv_range\":%d}\n", getOptimizedRange());
            return;
        }
        int rng = constrain(atoi(arg), 0, 4);
        optimizeConversion(rng);
        StorageNvs::requestSave();
        Serial.printf("{\"ok\":true,\"conv_range\":%d}\n", rng);
    } else if (strcasecmp(cmd, "SAVE") == 0) {
        bool ok = StorageNvs::saveNow();
        PedalState::showToast(ok ? "PRESET SAVED" : "NVS SAVE ERR");
        Serial.printf("{\"ok\":%s}\n", ok ? "true" : "false");
    } else {
        Serial.println(F("{\"ok\":false,\"err\":\"unknown command; type HELP\"}"));
    }
}

static void serial_cli_task(void* arg)
{
    (void)arg;
    char buf[128];
    size_t pos = 0;

    while (true) {
        while (Serial.available() > 0) {
            char c = static_cast<char>(Serial.read());
            if (c == '\r' || c == '\n') {
                if (pos > 0) {
                    buf[pos] = '\0';
                    handleLine(buf);
                    pos = 0;
                }
            } else if (pos < sizeof(buf) - 1) {
                buf[pos++] = c;
            }
        }
        vTaskDelay(pdMS_TO_TICKS(15));
    }
}

void begin()
{
    xTaskCreatePinnedToCore(
        serial_cli_task,
        "serial_cli",
        4096,
        nullptr,
        BoardConfig::PRIO_SERIAL_CLI,
        nullptr,
        BoardConfig::CORE_UI
    );
}

} // namespace SerialCli
