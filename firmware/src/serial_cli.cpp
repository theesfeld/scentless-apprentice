#include "serial_cli.h"
#include "board_config.h"
#include "blackstomp.h"
#include "dsp_effects.h"
#include "pedal_library.h"
#include "pedal_state.h"
#include "storage_nvs.h"
#include "platform_compat.h"

#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef SIM_HOST
    #include <Arduino.h>
    #include <freertos/FreeRTOS.h>
    #include <freertos/task.h>
#endif

namespace SerialCli {

// Small dynamic-free chunked emitter so even a 160-pedal LIST never blows the stack!
struct JsonEmitter {
    void (*writeOut)(const char*);
    char   buf[512];
    size_t pos;

    explicit JsonEmitter(void (*fn)(const char*)) : writeOut(fn), pos(0) {
        buf[0] = '\0';
    }

    void flush() {
        if (pos > 0 && writeOut) {
            buf[pos] = '\0';
            writeOut(buf);
        }
        pos = 0;
        buf[0] = '\0';
    }

    void putChar(char c) {
        if (pos + 1 >= sizeof(buf)) flush();
        buf[pos++] = c;
    }

    void putRaw(const char* s) {
        if (!s) return;
        while (*s) {
            putChar(*s++);
        }
    }

    void putJsonStr(const char* s) {
        putChar('"');
        if (s) {
            for (const char* p = s; *p != '\0'; p++) {
                unsigned char c = static_cast<unsigned char>(*p);
                if (c == '"' || c == '\\') {
                    putChar('\\');
                    putChar(static_cast<char>(c));
                } else if (c == '\n') {
                    putRaw("\\n");
                } else if (c == '\r') {
                    putRaw("\\r");
                } else if (c == '\t') {
                    putRaw("\\t");
                } else if (c >= 0x20 && c < 0x7F) {
                    putChar(static_cast<char>(c));
                }
            }
        }
        putChar('"');
    }

    void endLine() {
        putChar('\n');
        flush();
    }
};

// Lightweight zero-heap JSON parser helpers for SET-CONFIG & SET-PEDAL-CUSTOM
namespace CliJson {

static void skipWs(const char*& p)
{
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') p++;
}

static bool parseString(const char*& p, char* out, size_t outLen)
{
    skipWs(p);
    if (*p != '"') return false;
    p++;
    size_t len = 0;
    while (*p != '\0' && *p != '"') {
        char ch = *p++;
        if (ch == '\\') {
            if (*p == '\0') return false;
            char esc = *p++;
            switch (esc) {
                case '"':  ch = '"';  break;
                case '\\': ch = '\\'; break;
                case '/':  ch = '/';  break;
                case 'n':  ch = '\n'; break;
                case 'r':  ch = '\r'; break;
                case 't':  ch = '\t'; break;
                default:   ch = esc;  break;
            }
        }
        if (out && outLen > 1 && len + 1 < outLen) {
            out[len++] = ch;
        }
    }
    if (*p != '"') return false;
    p++;
    if (out && outLen > 0) out[len] = '\0';
    return true;
}

static bool parseNumber(const char*& p, double& outVal)
{
    skipWs(p);
    const char* start = p;
    if (*p == '-') p++;
    if (!isdigit(static_cast<unsigned char>(*p))) {
        p = start;
        return false;
    }
    char* endPtr = nullptr;
    outVal = strtod(start, &endPtr);
    if (!endPtr || endPtr == start) {
        p = start;
        return false;
    }
    p = endPtr;
    return true;
}

static bool parseBool(const char*& p, bool& outVal)
{
    skipWs(p);
    if (strncmp(p, "true", 4) == 0) {
        p += 4;
        outVal = true;
        return true;
    }
    if (strncmp(p, "false", 5) == 0) {
        p += 5;
        outVal = false;
        return true;
    }
    return false;
}

static bool skipValue(const char*& p, int depth = 0)
{
    if (depth > 8) return false;
    skipWs(p);
    if (*p == '"') {
        return parseString(p, nullptr, 0);
    } else if (*p == '{') {
        p++;
        skipWs(p);
        if (*p == '}') { p++; return true; }
        while (*p != '\0') {
            if (!parseString(p, nullptr, 0)) return false;
            skipWs(p);
            if (*p != ':') return false;
            p++;
            if (!skipValue(p, depth + 1)) return false;
            skipWs(p);
            if (*p == ',') { p++; continue; }
            if (*p == '}') { p++; return true; }
            return false;
        }
        return false;
    } else if (*p == '[') {
        p++;
        skipWs(p);
        if (*p == ']') { p++; return true; }
        while (*p != '\0') {
            if (!skipValue(p, depth + 1)) return false;
            skipWs(p);
            if (*p == ',') { p++; continue; }
            if (*p == ']') { p++; return true; }
            return false;
        }
        return false;
    } else if (strncmp(p, "true", 4) == 0) {
        p += 4;
        return true;
    } else if (strncmp(p, "false", 5) == 0) {
        p += 5;
        return true;
    } else if (strncmp(p, "null", 4) == 0) {
        p += 4;
        return true;
    } else {
        double dummy = 0.0;
        return parseNumber(p, dummy);
    }
}

} // namespace CliJson

static void emitError(void (*writeOut)(const char*), const char* errMsg)
{
    JsonEmitter em(writeOut);
    em.putRaw("{\"ok\":false,\"err\":");
    em.putJsonStr(errMsg ? errMsg : "error");
    em.putRaw("}");
    em.endLine();
}

static void cmdHelp(void (*writeOut)(const char*))
{
    JsonEmitter em(writeOut);
    em.putRaw("{\"ok\":true,\"commands\":["
              "\"HELP\","
              "\"INFO\","
              "\"LIST\","
              "\"INSTALL <json>\","
              "\"UNINSTALL <slug>\","
              "\"EXPORT <slug>\","
              "\"FACTORY-RESET\","
              "\"GET-CONFIG\","
              "\"SET-CONFIG <json>\","
              "\"GET-PEDAL-STATE <slug>\","
              "\"SET-PEDAL-CUSTOM <json>\"]}");
    em.endLine();
}

static void cmdInfo(void (*writeOut)(const char*))
{
    PedalState::RuntimeSnapshot snap;
    PedalState::getSnapshot(snap);
    const PedalLibrary::LibrarySlot* activeSl = PedalLibrary::getSlot(snap.activeSlotIdx);

    JsonEmitter em(writeOut);
    char numBuf[192];

    em.putRaw("{\"ok\":true,\"fw\":");
    em.putJsonStr(BoardConfig::FW_VERSION);
    em.putRaw(",\"name\":");
    em.putJsonStr(BoardConfig::FW_NAME);

    snprintf(numBuf, sizeof(numBuf),
             ",\"installed\":%d,\"max_capacity\":%d,\"fs_used_bytes\":%u,\"fs_total_bytes\":%u,\"active_slot\":%d,\"active_slug\":",
             PedalLibrary::getInstalledCount(),
             BoardConfig::MAX_LIBRARY_PEDALS,
             static_cast<unsigned>(PedalLibrary::getFsUsedBytes()),
             static_cast<unsigned>(PedalLibrary::getFsTotalBytes()),
             snap.activeSlotIdx);
    em.putRaw(numBuf);
    em.putJsonStr(activeSl ? activeSl->recipe.slug : "");

    // Categories with installed counts
    em.putRaw(",\"categories\":[");
    for (int c = 0; c < DspEffects::getCategoryCount(); c++) {
        DspEffects::CategoryId cid = static_cast<DspEffects::CategoryId>(c);
        const auto& info = DspEffects::getCategoryInfo(cid);
        if (c > 0) em.putChar(',');
        snprintf(numBuf, sizeof(numBuf), "{\"id\":%d,\"name\":", c);
        em.putRaw(numBuf);
        em.putJsonStr(info.name);
        em.putRaw(",\"short\":");
        em.putJsonStr(info.shortName);
        snprintf(numBuf, sizeof(numBuf), ",\"color\":[%u,%u,%u],\"installed\":%d}",
                 static_cast<unsigned>(info.color.r),
                 static_cast<unsigned>(info.color.g),
                 static_cast<unsigned>(info.color.b),
                 PedalLibrary::getCategoryInstalledCount(cid));
        em.putRaw(numBuf);
    }

    // All 56 canonical white-box DSP engine slugs
    em.putRaw("],\"engines\":[");
    for (int e = 0; e < DspEffects::getEngineCount(); e++) {
        if (e > 0) em.putChar(',');
        em.putJsonStr(DspEffects::getEngineName(static_cast<DspEffects::EngineId>(e)));
    }
    em.putRaw("]}");
    em.endLine();
}

static void cmdList(void (*writeOut)(const char*))
{
    PedalState::RuntimeSnapshot snap;
    PedalState::getSnapshot(snap);

    int count = PedalLibrary::getInstalledCount();
    JsonEmitter em(writeOut);
    char numBuf[128];

    snprintf(numBuf, sizeof(numBuf), "{\"ok\":true,\"count\":%d,\"max\":%d,\"active_slot\":%d,\"pedals\":[",
             count, BoardConfig::MAX_LIBRARY_PEDALS, snap.activeSlotIdx);
    em.putRaw(numBuf);

    for (int i = 0; i < count; i++) {
        const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(i);
        if (!sl) continue;
        const PedalLibrary::PedalRecipe& r = sl->recipe;
        const auto& catInfo = DspEffects::getCategoryInfo(r.category);

        if (i > 0) em.putChar(',');
        snprintf(numBuf, sizeof(numBuf), "{\"slot\":%d,\"slug\":", i);
        em.putRaw(numBuf);
        em.putJsonStr(r.slug);
        em.putRaw(",\"name\":");
        em.putJsonStr(r.name);
        em.putRaw(",\"brand\":");
        em.putJsonStr(r.brand);
        snprintf(numBuf, sizeof(numBuf), ",\"year\":%u,\"category\":%u,\"category_name\":",
                 static_cast<unsigned>(r.year),
                 static_cast<unsigned>(r.category));
        em.putRaw(numBuf);
        em.putJsonStr(catInfo.name);
        em.putRaw(",\"engine\":");
        em.putJsonStr(DspEffects::getEngineName(r.engineId));
        snprintf(numBuf, sizeof(numBuf), ",\"trails\":%s,\"led\":[%u,%u,%u],\"circuit_tag\":",
                 r.trails ? "true" : "false",
                 static_cast<unsigned>(r.ledColor.r),
                 static_cast<unsigned>(r.ledColor.g),
                 static_cast<unsigned>(r.ledColor.b));
        em.putRaw(numBuf);
        em.putJsonStr(r.circuitTag);
        em.putChar('}');
    }

    em.putRaw("]}");
    em.endLine();
}

static void cmdInstall(const char* jsonArg, void (*writeOut)(const char*))
{
    if (!jsonArg || !jsonArg[0]) {
        emitError(writeOut, "usage: INSTALL <single-line JSON recipe>");
        return;
    }

    PedalState::RuntimeSnapshot snap;
    PedalState::getSnapshot(snap);
    int prevCount = PedalLibrary::getInstalledCount();

    char err[96] = {};
    int slotIdx = PedalLibrary::installFromJson(jsonArg, true, err, sizeof(err));
    if (slotIdx < 0) {
        emitError(writeOut, err[0] ? err : "install failed");
        return;
    }

    bool updated = (PedalLibrary::getInstalledCount() == prevCount);
    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(slotIdx);

    // If the currently active pedal was updated in-place, rebind immediately; otherwise refresh UI counts
    if (slotIdx == snap.activeSlotIdx) {
        PedalState::onLibraryChanged(slotIdx);
    } else {
        PedalState::onLibraryChanged(-1);
    }

    if (sl) {
        char toast[36];
        snprintf(toast, sizeof(toast), "%s: %.23s", updated ? "UPDATED" : "ADDED", sl->recipe.name);
        PedalState::showToast(toast, 1800);
    }

    JsonEmitter em(writeOut);
    char numBuf[128];
    snprintf(numBuf, sizeof(numBuf), "{\"ok\":true,\"slot\":%d,\"slug\":", slotIdx);
    em.putRaw(numBuf);
    em.putJsonStr(sl ? sl->recipe.slug : "");
    em.putRaw(",\"name\":");
    em.putJsonStr(sl ? sl->recipe.name : "");
    snprintf(numBuf, sizeof(numBuf), ",\"updated\":%s,\"installed\":%d}",
             updated ? "true" : "false",
             PedalLibrary::getInstalledCount());
    em.putRaw(numBuf);
    em.endLine();
}

static void cmdUninstall(const char* slugArg, void (*writeOut)(const char*))
{
    if (!slugArg || !slugArg[0]) {
        emitError(writeOut, "usage: UNINSTALL <slug>");
        return;
    }

    // Preserve active pedal identity if a different pedal is removed
    PedalState::RuntimeSnapshot snap;
    PedalState::getSnapshot(snap);
    char prevActiveSlug[32] = {};
    const PedalLibrary::LibrarySlot* prevSl = PedalLibrary::getSlot(snap.activeSlotIdx);
    if (prevSl) {
        snprintf(prevActiveSlug, sizeof(prevActiveSlug), "%s", prevSl->recipe.slug);
    }
    bool removingActive = (prevActiveSlug[0] != '\0' && strcasecmp(prevActiveSlug, slugArg) == 0);

    char err[96] = {};
    if (!PedalLibrary::uninstallBySlug(slugArg, err, sizeof(err))) {
        emitError(writeOut, err[0] ? err : "uninstall failed");
        return;
    }

    int nextActive = 0;
    if (!removingActive && prevActiveSlug[0] != '\0') {
        int found = PedalLibrary::findSlotBySlug(prevActiveSlug);
        nextActive = (found >= 0) ? found : 0;
    } else {
        nextActive = (snap.activeSlotIdx < PedalLibrary::getInstalledCount()) ? snap.activeSlotIdx : 0;
    }

    PedalState::onLibraryChanged(nextActive);
    char toast[36];
    snprintf(toast, sizeof(toast), "REMOVED: %.25s", slugArg);
    PedalState::showToast(toast, 1600);

    PedalState::getSnapshot(snap);
    JsonEmitter em(writeOut);
    char numBuf[128];
    em.putRaw("{\"ok\":true,\"slug\":");
    em.putJsonStr(slugArg);
    snprintf(numBuf, sizeof(numBuf), ",\"installed\":%d,\"active_slot\":%d}",
             PedalLibrary::getInstalledCount(), snap.activeSlotIdx);
    em.putRaw(numBuf);
    em.endLine();
}

static void cmdExport(const char* slugArg, void (*writeOut)(const char*))
{
    if (!slugArg || !slugArg[0]) {
        emitError(writeOut, "usage: EXPORT <slug>");
        return;
    }
    int slotIdx = PedalLibrary::findSlotBySlug(slugArg);
    if (slotIdx < 0) {
        emitError(writeOut, "pedal not found");
        return;
    }
    static char s_exportBuf[1536];
    if (!PedalLibrary::exportSlotJson(slotIdx, s_exportBuf, sizeof(s_exportBuf))) {
        emitError(writeOut, "export buffer overflow");
        return;
    }
    JsonEmitter em(writeOut);
    em.putRaw("{\"ok\":true,\"recipe\":");
    em.putRaw(s_exportBuf);
    em.putChar('}');
    em.endLine();
}

static void cmdFactoryReset(void (*writeOut)(const char*))
{
    if (!PedalLibrary::factoryReset()) {
        emitError(writeOut, "factory reset failed");
        return;
    }
    PedalState::onLibraryChanged(0);
    PedalState::showToast("FACTORY LIBRARY RESET", 2000);

    JsonEmitter em(writeOut);
    char numBuf[96];
    snprintf(numBuf, sizeof(numBuf), "{\"ok\":true,\"installed\":%d,\"active_slot\":0}",
             PedalLibrary::getInstalledCount());
    em.putRaw(numBuf);
    em.endLine();
}

static const char* tunerTriggerToStr(PedalState::TunerTriggerMode m)
{
    switch (m) {
        case PedalState::TunerTriggerMode::Hold:      return "hold";
        case PedalState::TunerTriggerMode::DoubleTap: return "double_tap";
        case PedalState::TunerTriggerMode::Off:       return "off";
    }
    return "hold";
}

static bool parseTunerTriggerStr(const char* s, PedalState::TunerTriggerMode& out)
{
    if (!s || !s[0]) return false;
    if (strcasecmp(s, "hold") == 0) {
        out = PedalState::TunerTriggerMode::Hold;
        return true;
    }
    if (strcasecmp(s, "double_tap") == 0 ||
        strcasecmp(s, "double-tap") == 0 ||
        strcasecmp(s, "doubletap") == 0 ||
        strcasecmp(s, "2xtap") == 0) {
        out = PedalState::TunerTriggerMode::DoubleTap;
        return true;
    }
    if (strcasecmp(s, "off") == 0 || strcasecmp(s, "none") == 0) {
        out = PedalState::TunerTriggerMode::Off;
        return true;
    }
    return false;
}

static const char* paramKindToStr(DspEffects::ParamKind k)
{
    switch (k) {
        case DspEffects::ParamKind::Continuous: return "continuous";
        case DspEffects::ParamKind::Toggle:     return "toggle";
        case DspEffects::ParamKind::Enum3:      return "enum3";
        case DspEffects::ParamKind::Enum4:      return "enum4";
        default:                                return "unused";
    }
}

static void cmdGetConfig(void (*writeOut)(const char*))
{
    PedalState::RuntimeSnapshot snap;
    PedalState::getSnapshot(snap);
    const PedalLibrary::LibrarySlot* activeSl = PedalLibrary::getSlot(snap.activeSlotIdx);

    JsonEmitter em(writeOut);
    char numBuf[384];
    snprintf(numBuf, sizeof(numBuf),
             "{\"ok\":true,\"input_pad\":%d,\"trails\":%s,\"tuner_trigger\":\"%s\","
             "\"hold_ms\":%u,\"double_tap_ms\":%u,\"tuner_mute\":%s,\"tuner_ref_hz\":%u,"
             "\"tap_tempo\":%s,\"remember_last\":%s,\"lcd_brightness\":%u,"
             "\"led_brightness\":%u,\"led_preset\":%u,\"active_slug\":",
             getOptimizedRange(),
             snap.globalTrailsEnabled ? "true" : "false",
             tunerTriggerToStr(snap.tunerTrigger),
             static_cast<unsigned>(snap.holdTimeMs),
             static_cast<unsigned>(snap.doubleTapWindowMs),
             snap.tunerMuteOutput ? "true" : "false",
             static_cast<unsigned>(snap.tunerRefHz),
             snap.tapTempoEnabled ? "true" : "false",
             snap.rememberLastParams ? "true" : "false",
             static_cast<unsigned>(snap.lcdBrightness),
             static_cast<unsigned>(snap.ledBrightness),
             static_cast<unsigned>(snap.ledColorPreset));
    em.putRaw(numBuf);
    em.putJsonStr(activeSl ? activeSl->recipe.slug : "");
    snprintf(numBuf, sizeof(numBuf), ",\"bypass\":%s}", snap.bypassed ? "true" : "false");
    em.putRaw(numBuf);
    em.endLine();
}

static void cmdSetConfig(const char* jsonArg, void (*writeOut)(const char*))
{
    if (!jsonArg || !jsonArg[0]) {
        emitError(writeOut, "usage: SET-CONFIG <json>");
        return;
    }

    const char* p = jsonArg;
    CliJson::skipWs(p);
    if (*p != '{') {
        emitError(writeOut, "expected json object");
        return;
    }
    p++;
    CliJson::skipWs(p);

    bool hasInputPad = false; int inputPadVal = 1;
    bool hasTrails = false; bool trailsVal = true;
    bool hasTunerTrig = false; PedalState::TunerTriggerMode tunerTrigVal = PedalState::TunerTriggerMode::Hold;
    bool hasHoldMs = false; uint16_t holdMsVal = 650;
    bool hasDtapMs = false; uint16_t dtapMsVal = 400;
    bool hasTunerMute = false; bool tunerMuteVal = true;
    bool hasTunerRef = false; uint16_t tunerRefVal = 440;
    bool hasTapTempo = false; bool tapTempoVal = true;
    bool hasRememberLast = false; bool rememberLastVal = true;
    bool hasLcdBright = false; uint8_t lcdBrightVal = BoardConfig::LCD_BL_DEFAULT;
    bool hasLedBright = false; uint8_t ledBrightVal = 255;
    bool hasLedPreset = false; uint8_t ledPresetVal = 0;
    bool hasActiveSlug = false; char activeSlugVal[32] = {};
    bool hasBypass = false; bool bypassVal = false;

    if (*p != '}') {
        while (*p != '\0') {
            char key[32];
            if (!CliJson::parseString(p, key, sizeof(key))) {
                emitError(writeOut, "invalid json key");
                return;
            }
            CliJson::skipWs(p);
            if (*p != ':') {
                emitError(writeOut, "expected ':'");
                return;
            }
            p++;
            CliJson::skipWs(p);

            if (strcmp(key, "input_pad") == 0) {
                double v = 0.0;
                if (!CliJson::parseNumber(p, v)) { emitError(writeOut, "invalid input_pad"); return; }
                int iv = static_cast<int>(lround(v));
                if (iv < 0) iv = 0;
                if (iv > 4) iv = 4;
                inputPadVal = iv;
                hasInputPad = true;
            } else if (strcmp(key, "trails") == 0) {
                if (!CliJson::parseBool(p, trailsVal)) { emitError(writeOut, "invalid trails"); return; }
                hasTrails = true;
            } else if (strcmp(key, "tuner_trigger") == 0) {
                if (*p == '"') {
                    char s[24];
                    if (!CliJson::parseString(p, s, sizeof(s)) || !parseTunerTriggerStr(s, tunerTrigVal)) {
                        emitError(writeOut, "invalid tuner_trigger (hold|double_tap|off)");
                        return;
                    }
                    hasTunerTrig = true;
                } else {
                    double v = 0.0;
                    if (!CliJson::parseNumber(p, v)) { emitError(writeOut, "invalid tuner_trigger"); return; }
                    int iv = static_cast<int>(lround(v));
                    if (iv < 0 || iv > 2) { emitError(writeOut, "tuner_trigger out of range 0..2"); return; }
                    tunerTrigVal = static_cast<PedalState::TunerTriggerMode>(iv);
                    hasTunerTrig = true;
                }
            } else if (strcmp(key, "hold_ms") == 0) {
                double v = 0.0;
                if (!CliJson::parseNumber(p, v)) { emitError(writeOut, "invalid hold_ms"); return; }
                int iv = static_cast<int>(lround(v));
                if (iv < 300) iv = 300;
                if (iv > 1500) iv = 1500;
                holdMsVal = static_cast<uint16_t>(iv);
                hasHoldMs = true;
            } else if (strcmp(key, "double_tap_ms") == 0) {
                double v = 0.0;
                if (!CliJson::parseNumber(p, v)) { emitError(writeOut, "invalid double_tap_ms"); return; }
                int iv = static_cast<int>(lround(v));
                if (iv < 150) iv = 150;
                if (iv > 800) iv = 800;
                dtapMsVal = static_cast<uint16_t>(iv);
                hasDtapMs = true;
            } else if (strcmp(key, "tuner_mute") == 0) {
                if (!CliJson::parseBool(p, tunerMuteVal)) { emitError(writeOut, "invalid tuner_mute"); return; }
                hasTunerMute = true;
            } else if (strcmp(key, "tuner_ref_hz") == 0) {
                double v = 0.0;
                if (!CliJson::parseNumber(p, v)) { emitError(writeOut, "invalid tuner_ref_hz"); return; }
                int iv = static_cast<int>(lround(v));
                if (iv < 432) iv = 432;
                if (iv > 448) iv = 448;
                tunerRefVal = static_cast<uint16_t>(iv);
                hasTunerRef = true;
            } else if (strcmp(key, "tap_tempo") == 0) {
                if (!CliJson::parseBool(p, tapTempoVal)) { emitError(writeOut, "invalid tap_tempo"); return; }
                hasTapTempo = true;
            } else if (strcmp(key, "remember_last") == 0) {
                if (!CliJson::parseBool(p, rememberLastVal)) { emitError(writeOut, "invalid remember_last"); return; }
                hasRememberLast = true;
            } else if (strcmp(key, "lcd_brightness") == 0) {
                double v = 0.0;
                if (!CliJson::parseNumber(p, v)) { emitError(writeOut, "invalid lcd_brightness"); return; }
                int iv = static_cast<int>(lround(v));
                if (iv < 25) iv = 25;
                if (iv > 255) iv = 255;
                lcdBrightVal = static_cast<uint8_t>(iv);
                hasLcdBright = true;
            } else if (strcmp(key, "led_brightness") == 0) {
                double v = 0.0;
                if (!CliJson::parseNumber(p, v)) { emitError(writeOut, "invalid led_brightness"); return; }
                int iv = static_cast<int>(lround(v));
                if (iv < 25) iv = 25;
                if (iv > 255) iv = 255;
                ledBrightVal = static_cast<uint8_t>(iv);
                hasLedBright = true;
            } else if (strcmp(key, "led_preset") == 0) {
                double v = 0.0;
                if (!CliJson::parseNumber(p, v)) { emitError(writeOut, "invalid led_preset"); return; }
                int iv = static_cast<int>(lround(v));
                if (iv < 0) iv = 0;
                if (iv > 7) iv = 7;
                ledPresetVal = static_cast<uint8_t>(iv);
                hasLedPreset = true;
            } else if (strcmp(key, "active_slug") == 0) {
                if (!CliJson::parseString(p, activeSlugVal, sizeof(activeSlugVal))) {
                    emitError(writeOut, "invalid active_slug");
                    return;
                }
                hasActiveSlug = (activeSlugVal[0] != '\0');
            } else if (strcmp(key, "bypass") == 0) {
                if (!CliJson::parseBool(p, bypassVal)) { emitError(writeOut, "invalid bypass"); return; }
                hasBypass = true;
            } else {
                if (!CliJson::skipValue(p)) { emitError(writeOut, "malformed json value"); return; }
            }

            CliJson::skipWs(p);
            if (*p == ',') { p++; CliJson::skipWs(p); continue; }
            if (*p == '}') { p++; break; }
            emitError(writeOut, "expected ',' or '}'");
            return;
        }
    }

    int activeSlotTarget = -1;
    if (hasActiveSlug) {
        activeSlotTarget = PedalLibrary::findSlotBySlug(activeSlugVal);
        if (activeSlotTarget < 0) {
            emitError(writeOut, "active_slug not found");
            return;
        }
    }

    if (hasInputPad)     optimizeConversion(inputPadVal);
    if (hasTrails)       PedalState::setGlobalTrails(trailsVal, false);
    if (hasTunerTrig)    PedalState::setTunerTrigger(tunerTrigVal, false);
    if (hasHoldMs)       PedalState::setHoldTimeMs(holdMsVal, false);
    if (hasDtapMs)       PedalState::setDoubleTapWindowMs(dtapMsVal, false);
    if (hasTunerMute)    PedalState::setTunerMuteOutput(tunerMuteVal, false);
    if (hasTunerRef)     PedalState::setTunerRefHz(tunerRefVal, false);
    if (hasTapTempo)     PedalState::setTapTempoEnabled(tapTempoVal, false);
    if (hasRememberLast) PedalState::setRememberLastParams(rememberLastVal, false);
    if (hasLcdBright)    PedalState::setLcdBrightness(lcdBrightVal, false);
    if (hasLedBright)    PedalState::setLedBrightness(ledBrightVal, false);
    if (hasLedPreset)    PedalState::setLedColorPreset(ledPresetVal, false);
    if (activeSlotTarget >= 0) PedalState::loadSlot(activeSlotTarget, false);
    if (hasBypass)       PedalState::setBypass(bypassVal, false);

    StorageNvs::saveNow();
    cmdGetConfig(writeOut);
}

static void cmdGetPedalState(const char* slugArg, void (*writeOut)(const char*))
{
    if (!slugArg || !slugArg[0]) {
        emitError(writeOut, "usage: GET-PEDAL-STATE <slug>");
        return;
    }
    int slotIdx = PedalLibrary::findSlotBySlug(slugArg);
    if (slotIdx < 0) {
        emitError(writeOut, "pedal not found");
        return;
    }
    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(slotIdx);
    if (!sl) {
        emitError(writeOut, "pedal slot invalid");
        return;
    }

    const PedalLibrary::PedalRecipe& r = sl->recipe;
    DspEffects::PedalModel* eng = DspEffects::getEngine(r.engineId);

    JsonEmitter em(writeOut);
    char numBuf[192];

    em.putRaw("{\"ok\":true,\"slug\":");
    em.putJsonStr(r.slug);
    em.putRaw(",\"name\":");
    em.putJsonStr(r.name);
    em.putRaw(",\"brand\":");
    em.putJsonStr(r.brand);
    snprintf(numBuf, sizeof(numBuf), ",\"year\":%u,\"category\":%u,\"engine\":",
             static_cast<unsigned>(r.year), static_cast<unsigned>(r.category));
    em.putRaw(numBuf);
    em.putJsonStr(DspEffects::getEngineName(r.engineId));
    snprintf(numBuf, sizeof(numBuf), ",\"trails\":%s,\"circuit_tag\":", r.trails ? "true" : "false");
    em.putRaw(numBuf);
    em.putJsonStr(r.circuitTag);
    snprintf(numBuf, sizeof(numBuf), ",\"led\":[%u,%u,%u],\"defaults\":[",
             static_cast<unsigned>(r.ledColor.r),
             static_cast<unsigned>(r.ledColor.g),
             static_cast<unsigned>(r.ledColor.b));
    em.putRaw(numBuf);
    for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
        snprintf(numBuf, sizeof(numBuf), "%s%.4f", (i > 0) ? "," : "", r.defaults[i]);
        em.putRaw(numBuf);
    }
    em.putRaw("],\"last_params\":[");
    for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
        snprintf(numBuf, sizeof(numBuf), "%s%.4f", (i > 0) ? "," : "", sl->currentParams[i]);
        em.putRaw(numBuf);
    }
    em.putRaw("],\"params\":[");

    bool firstParam = true;
    if (eng) {
        for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
            if (!eng->isParamUsed(i)) continue;
            const auto& def = eng->paramDef(i);
            const char* pName = (r.paramLabels[i][0] != '\0') ? r.paramLabels[i] : (def.name ? def.name : "");

            if (!firstParam) em.putChar(',');
            firstParam = false;

            snprintf(numBuf, sizeof(numBuf), "{\"idx\":%d,\"name\":", i);
            em.putRaw(numBuf);
            em.putJsonStr(pName);
            em.putRaw(",\"unit\":");
            em.putJsonStr(def.unit ? def.unit : "");
            em.putRaw(",\"kind\":");
            em.putJsonStr(paramKindToStr(def.kind));
            snprintf(numBuf, sizeof(numBuf), ",\"min\":%.4g,\"max\":%.4g,\"labels\":[",
                     static_cast<double>(def.displayMin), static_cast<double>(def.displayMax));
            em.putRaw(numBuf);

            int nLbl = 0;
            if (def.kind == DspEffects::ParamKind::Toggle) nLbl = 2;
            else if (def.kind == DspEffects::ParamKind::Enum3) nLbl = 3;
            else if (def.kind == DspEffects::ParamKind::Enum4) nLbl = 4;
            for (int l = 0; l < nLbl; l++) {
                if (l > 0) em.putChar(',');
                em.putJsonStr(def.enumLabels[l] ? def.enumLabels[l] : "");
            }
            em.putRaw("]}");
        }
    }

    em.putRaw("]}");
    em.endLine();
}

static void cmdSetPedalCustom(const char* jsonArg, void (*writeOut)(const char*))
{
    if (!jsonArg || !jsonArg[0]) {
        emitError(writeOut, "usage: SET-PEDAL-CUSTOM <json>");
        return;
    }

    const char* p = jsonArg;
    CliJson::skipWs(p);
    if (*p != '{') {
        emitError(writeOut, "expected json object");
        return;
    }
    p++;
    CliJson::skipWs(p);

    char slug[32] = {};
    bool hasSlug = false;

    bool hasLed = false;
    BoardConfig::RgbColor ledVal = { 0, 0, 0 };

    bool hasDefaults = false;
    float defsVal[DspEffects::MAX_PARAMS_PER_PEDAL] = {};
    bool defsSet[DspEffects::MAX_PARAMS_PER_PEDAL] = {};

    bool hasLastParams = false;
    float lastVal[DspEffects::MAX_PARAMS_PER_PEDAL] = {};
    bool lastSet[DspEffects::MAX_PARAMS_PER_PEDAL] = {};

    bool hasLabels = false;
    char labelsVal[DspEffects::MAX_PARAMS_PER_PEDAL][10] = {};
    bool labelsSet[DspEffects::MAX_PARAMS_PER_PEDAL] = {};

    bool resetLast = false;
    bool saveLastAsDefault = false;

    if (*p != '}') {
        while (*p != '\0') {
            char key[32];
            if (!CliJson::parseString(p, key, sizeof(key))) {
                emitError(writeOut, "invalid json key");
                return;
            }
            CliJson::skipWs(p);
            if (*p != ':') {
                emitError(writeOut, "expected ':'");
                return;
            }
            p++;
            CliJson::skipWs(p);

            if (strcmp(key, "slug") == 0) {
                if (!CliJson::parseString(p, slug, sizeof(slug)) || slug[0] == '\0') {
                    emitError(writeOut, "invalid slug");
                    return;
                }
                hasSlug = true;
            } else if (strcmp(key, "led") == 0 || strcmp(key, "led_color") == 0) {
                if (*p != '[') { emitError(writeOut, "led must be [r,g,b]"); return; }
                p++;
                uint8_t rgb[3] = { 0, 0, 0 };
                int idx = 0;
                CliJson::skipWs(p);
                if (*p != ']') {
                    while (*p != '\0') {
                        double c = 0.0;
                        if (!CliJson::parseNumber(p, c)) { emitError(writeOut, "invalid led component"); return; }
                        if (idx < 3) {
                            int v = static_cast<int>(lround(c));
                            if (v < 0) v = 0;
                            if (v > 255) v = 255;
                            rgb[idx] = static_cast<uint8_t>(v);
                        }
                        idx++;
                        CliJson::skipWs(p);
                        if (*p == ',') { p++; continue; }
                        if (*p == ']') break;
                        emitError(writeOut, "malformed led array");
                        return;
                    }
                }
                if (*p != ']') { emitError(writeOut, "unterminated led array"); return; }
                p++;
                ledVal = { rgb[0], rgb[1], rgb[2] };
                hasLed = true;
            } else if (strcmp(key, "defaults") == 0) {
                if (*p != '[') { emitError(writeOut, "defaults must be array"); return; }
                p++;
                int idx = 0;
                CliJson::skipWs(p);
                if (*p != ']') {
                    while (*p != '\0') {
                        double dv = 0.0;
                        if (!CliJson::parseNumber(p, dv)) { emitError(writeOut, "invalid default value"); return; }
                        if (idx < DspEffects::MAX_PARAMS_PER_PEDAL) {
                            defsVal[idx] = saClampf(static_cast<float>(dv), 0.0f, 1.0f);
                            defsSet[idx] = true;
                        }
                        idx++;
                        CliJson::skipWs(p);
                        if (*p == ',') { p++; continue; }
                        if (*p == ']') break;
                        emitError(writeOut, "malformed defaults array");
                        return;
                    }
                }
                if (*p != ']') { emitError(writeOut, "unterminated defaults array"); return; }
                p++;
                hasDefaults = true;
            } else if (strcmp(key, "last_params") == 0) {
                if (*p != '[') { emitError(writeOut, "last_params must be array"); return; }
                p++;
                int idx = 0;
                CliJson::skipWs(p);
                if (*p != ']') {
                    while (*p != '\0') {
                        double dv = 0.0;
                        if (!CliJson::parseNumber(p, dv)) { emitError(writeOut, "invalid last_params value"); return; }
                        if (idx < DspEffects::MAX_PARAMS_PER_PEDAL) {
                            lastVal[idx] = saClampf(static_cast<float>(dv), 0.0f, 1.0f);
                            lastSet[idx] = true;
                        }
                        idx++;
                        CliJson::skipWs(p);
                        if (*p == ',') { p++; continue; }
                        if (*p == ']') break;
                        emitError(writeOut, "malformed last_params array");
                        return;
                    }
                }
                if (*p != ']') { emitError(writeOut, "unterminated last_params array"); return; }
                p++;
                hasLastParams = true;
            } else if (strcmp(key, "param_labels") == 0 || strcmp(key, "paramLabels") == 0) {
                if (*p != '[') { emitError(writeOut, "param_labels must be array"); return; }
                p++;
                int idx = 0;
                CliJson::skipWs(p);
                if (*p != ']') {
                    while (*p != '\0') {
                        char lbl[24] = {};
                        if (strncmp(p, "null", 4) == 0) {
                            p += 4;
                            lbl[0] = '\0';
                        } else if (!CliJson::parseString(p, lbl, sizeof(lbl))) {
                            emitError(writeOut, "invalid param_labels string");
                            return;
                        }
                        if (idx < DspEffects::MAX_PARAMS_PER_PEDAL) {
                            snprintf(labelsVal[idx], sizeof(labelsVal[idx]), "%.9s", lbl);
                            labelsSet[idx] = true;
                        }
                        idx++;
                        CliJson::skipWs(p);
                        if (*p == ',') { p++; continue; }
                        if (*p == ']') break;
                        emitError(writeOut, "malformed param_labels array");
                        return;
                    }
                }
                if (*p != ']') { emitError(writeOut, "unterminated param_labels array"); return; }
                p++;
                hasLabels = true;
            } else if (strcmp(key, "reset_last") == 0) {
                if (!CliJson::parseBool(p, resetLast)) { emitError(writeOut, "invalid reset_last"); return; }
            } else if (strcmp(key, "save_last_as_default") == 0) {
                if (!CliJson::parseBool(p, saveLastAsDefault)) { emitError(writeOut, "invalid save_last_as_default"); return; }
            } else {
                if (!CliJson::skipValue(p)) { emitError(writeOut, "malformed json value"); return; }
            }

            CliJson::skipWs(p);
            if (*p == ',') { p++; CliJson::skipWs(p); continue; }
            if (*p == '}') { p++; break; }
            emitError(writeOut, "expected ',' or '}'");
            return;
        }
    }

    if (!hasSlug) {
        emitError(writeOut, "missing slug");
        return;
    }

    int slotIdx = PedalLibrary::findSlotBySlug(slug);
    if (slotIdx < 0) {
        emitError(writeOut, "pedal not found");
        return;
    }
    const PedalLibrary::LibrarySlot* sl = PedalLibrary::getSlot(slotIdx);
    if (!sl) {
        emitError(writeOut, "pedal slot invalid");
        return;
    }

    bool recipeDirty = false;
    bool lastDirty   = false;

    if (hasDefaults) {
        float merged[DspEffects::MAX_PARAMS_PER_PEDAL];
        for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
            merged[i] = defsSet[i] ? defsVal[i] : sl->recipe.defaults[i];
        }
        PedalLibrary::setSlotDefaults(slotIdx, merged, false);
        recipeDirty = true;
    }
    if (hasLabels) {
        char mergedLbl[DspEffects::MAX_PARAMS_PER_PEDAL][10];
        for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
            snprintf(mergedLbl[i], sizeof(mergedLbl[i]), "%.9s",
                     labelsSet[i] ? labelsVal[i] : sl->recipe.paramLabels[i]);
        }
        PedalLibrary::setSlotParamLabels(slotIdx, mergedLbl, false);
        recipeDirty = true;
    }
    if (hasLed) {
        PedalLibrary::setSlotLedColor(slotIdx, ledVal, false);
        recipeDirty = true;
    }

    if (hasLastParams) {
        for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
            if (lastSet[i]) {
                PedalLibrary::updateSlotParam(slotIdx, i, lastVal[i]);
            }
        }
        lastDirty = true;
    }

    if (saveLastAsDefault) {
        PedalLibrary::saveCurrentAsDefault(slotIdx);
        recipeDirty = false; // saveCurrentAsDefault already persisted the recipe!
    } else if (recipeDirty) {
        // Persist updated recipe (led/defaults/param_labels) to FS once cleanly
        const PedalLibrary::LibrarySlot* cur = PedalLibrary::getSlot(slotIdx);
        if (cur) {
            PedalLibrary::setSlotLedColor(slotIdx, cur->recipe.ledColor, true);
        }
    }

    if (resetLast) {
        PedalLibrary::resetSlotToDefaults(slotIdx, false);
        lastDirty = true;
    }

    if (lastDirty) {
        PedalLibrary::saveAllLastParamsToFs();
    }

    PedalState::RuntimeSnapshot snap;
    PedalState::getSnapshot(snap);
    if (slotIdx == snap.activeSlotIdx && !snap.quickTunerActive) {
        bool useLast = (hasLastParams || resetLast) ? true : snap.rememberLastParams;
        PedalLibrary::bindSlotToEngine(slotIdx, useLast);
        PedalState::onLibraryChanged(-1);
    }

    const PedalLibrary::LibrarySlot* updatedSl = PedalLibrary::getSlot(slotIdx);
    JsonEmitter em(writeOut);
    em.putRaw("{\"ok\":true,\"slug\":");
    em.putJsonStr(updatedSl ? updatedSl->recipe.slug : slug);
    em.putRaw("}");
    em.endLine();
}

void processLine(const char* line, void (*writeOut)(const char*))
{
    if (!line || !writeOut) return;

    // Trim leading whitespace
    while (*line && isspace(static_cast<unsigned char>(*line))) line++;
    if (*line == '\0') return;

    // Extract command verb (up to first whitespace)
    char cmd[32];
    size_t cmdLen = 0;
    const char* p = line;
    while (*p && !isspace(static_cast<unsigned char>(*p))) {
        if (cmdLen + 1 < sizeof(cmd)) {
            cmd[cmdLen++] = *p;
        }
        p++;
    }
    cmd[cmdLen] = '\0';

    // Trim leading whitespace before argument
    while (*p && isspace(static_cast<unsigned char>(*p))) p++;

    // Copy argument with trailing whitespace stripped
    static char s_argBuf[2048];
    size_t argLen = strlen(p);
    while (argLen > 0 && isspace(static_cast<unsigned char>(p[argLen - 1]))) {
        argLen--;
    }
    if (argLen >= sizeof(s_argBuf)) argLen = sizeof(s_argBuf) - 1;
    memcpy(s_argBuf, p, argLen);
    s_argBuf[argLen] = '\0';

    if (strcasecmp(cmd, "HELP") == 0 || strcmp(cmd, "?") == 0) {
        cmdHelp(writeOut);
    } else if (strcasecmp(cmd, "INFO") == 0) {
        cmdInfo(writeOut);
    } else if (strcasecmp(cmd, "LIST") == 0) {
        cmdList(writeOut);
    } else if (strcasecmp(cmd, "INSTALL") == 0) {
        cmdInstall(s_argBuf, writeOut);
    } else if (strcasecmp(cmd, "UNINSTALL") == 0) {
        cmdUninstall(s_argBuf, writeOut);
    } else if (strcasecmp(cmd, "EXPORT") == 0) {
        cmdExport(s_argBuf, writeOut);
    } else if (strcasecmp(cmd, "FACTORY-RESET") == 0 || strcasecmp(cmd, "FACTORY_RESET") == 0) {
        cmdFactoryReset(writeOut);
    } else if (strcasecmp(cmd, "GET-CONFIG") == 0 || strcasecmp(cmd, "GET_CONFIG") == 0) {
        cmdGetConfig(writeOut);
    } else if (strcasecmp(cmd, "SET-CONFIG") == 0 || strcasecmp(cmd, "SET_CONFIG") == 0) {
        cmdSetConfig(s_argBuf, writeOut);
    } else if (strcasecmp(cmd, "GET-PEDAL-STATE") == 0 || strcasecmp(cmd, "GET_PEDAL_STATE") == 0) {
        cmdGetPedalState(s_argBuf, writeOut);
    } else if (strcasecmp(cmd, "SET-PEDAL-CUSTOM") == 0 || strcasecmp(cmd, "SET_PEDAL_CUSTOM") == 0) {
        cmdSetPedalCustom(s_argBuf, writeOut);
    } else {
        emitError(writeOut, "unknown command; USB-C supports HELP, INFO, LIST, INSTALL, UNINSTALL, EXPORT, FACTORY-RESET, GET-CONFIG, SET-CONFIG, GET-PEDAL-STATE, SET-PEDAL-CUSTOM");
    }
}

#ifndef SIM_HOST
static char s_rxBuf[2048];

static void uartWriteOut(const char* chunk)
{
    if (chunk) Serial.print(chunk);
}

static void serial_cli_task(void* arg)
{
    (void)arg;
    size_t pos = 0;

    while (true) {
        while (Serial.available() > 0) {
            char c = static_cast<char>(Serial.read());
            if (c == '\r' || c == '\n') {
                if (pos > 0) {
                    s_rxBuf[pos] = '\0';
                    processLine(s_rxBuf, uartWriteOut);
                    pos = 0;
                }
            } else if (pos < sizeof(s_rxBuf) - 1) {
                s_rxBuf[pos++] = c;
            }
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}

void begin()
{
    xTaskCreatePinnedToCore(
        serial_cli_task,
        "serial_cli",
        8192,
        nullptr,
        BoardConfig::PRIO_SERIAL_CLI,
        nullptr,
        BoardConfig::CORE_UI
    );
}
#else
void begin()
{
    // In SIM_HOST, callers invoke SerialCli::processLine() directly
}
#endif

} // namespace SerialCli
