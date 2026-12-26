#include "serial_cli.h"
#include "board_config.h"
#include "dsp_effects.h"
#include "pedal_library.h"
#include "pedal_state.h"
#include "platform_compat.h"

#include <ctype.h>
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
              "\"FACTORY-RESET\"]}");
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
    } else {
        emitError(writeOut, "unknown command; USB-C supports HELP, INFO, LIST, INSTALL, UNINSTALL, EXPORT, FACTORY-RESET");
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
        6144,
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
