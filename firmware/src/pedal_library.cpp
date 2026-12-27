#include "pedal_library.h"
#include "platform_compat.h"

#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef SIM_HOST
    #include <dirent.h>
    #include <errno.h>
    #include <sys/stat.h>
    #include <unistd.h>
    #include <algorithm>
    #include <string>
    #include <vector>
#else
    #include <Arduino.h>
    #include <FS.h>
    #include <LittleFS.h>
    #include <sys/stat.h>
#endif

namespace PedalLibrary {

static constexpr const char* kPedalsDir = "/pedals";

static LibrarySlot* s_slots = nullptr;
static char*        s_ioBuf = nullptr;
static constexpr size_t kIoBufBytes = 2048;
static int          s_count = 0;

static bool ensureAllocated()
{
    if (!s_slots) {
        size_t bytes = static_cast<size_t>(BoardConfig::MAX_LIBRARY_PEDALS) * sizeof(LibrarySlot);
        s_slots = static_cast<LibrarySlot*>(saPsramAlloc(bytes));
        if (!s_slots) return false;
        memset(s_slots, 0, bytes);
    }
    if (!s_ioBuf) {
        s_ioBuf = static_cast<char*>(saPsramAlloc(kIoBufBytes));
        if (!s_ioBuf) return false;
        s_ioBuf[0] = '\0';
    }
    return true;
}

#ifdef SIM_HOST
static std::string s_simDir;
static bool        s_simMemoryOnly = false;
static constexpr size_t kSimFsTotalBytes = 1536u * 1024u; // 1.5 MB LittleFS partition (0x180000)
#else
static bool        s_fsMounted = false;
#endif

// ============================================================================
// String / JSON Utility Helpers (Zero external library dependency)
// ============================================================================
static void setErr(char* errOut, size_t errLen, const char* msg)
{
    if (!errOut || errLen == 0) return;
    snprintf(errOut, errLen, "%s", msg ? msg : "error");
}

static bool isValidSlugChar(char c)
{
    return (c >= 'a' && c <= 'z') ||
           (c >= '0' && c <= '9') ||
           c == '-' || c == '_';
}

static bool sanitizeSlug(const char* in, char* out, size_t outLen)
{
    if (!in || !out || outLen < 2) return false;
    size_t len = 0;
    for (const char* p = in; *p != '\0'; p++) {
        char c = static_cast<char>(tolower(static_cast<unsigned char>(*p)));
        if (!isValidSlugChar(c)) return false;
        if (len + 1 >= outLen) return false;
        out[len++] = c;
    }
    out[len] = '\0';
    return len > 0;
}

static void copyStrTrunc(char* dst, size_t dstLen, const char* src)
{
    if (!dst || dstLen == 0) return;
    if (!src) {
        dst[0] = '\0';
        return;
    }
    size_t n = strlen(src);
    if (n >= dstLen) n = dstLen - 1;
    memcpy(dst, src, n);
    dst[n] = '\0';
}

static bool appendJsonEscaped(char* out, size_t outLen, size_t& pos, const char* s)
{
    if (pos + 2 >= outLen) return false;
    out[pos++] = '"';
    if (s) {
        for (const char* p = s; *p != '\0'; p++) {
            unsigned char c = static_cast<unsigned char>(*p);
            if (c == '"' || c == '\\') {
                if (pos + 3 >= outLen) return false;
                out[pos++] = '\\';
                out[pos++] = static_cast<char>(c);
            } else if (c == '\n') {
                if (pos + 3 >= outLen) return false;
                out[pos++] = '\\';
                out[pos++] = 'n';
            } else if (c == '\r') {
                if (pos + 3 >= outLen) return false;
                out[pos++] = '\\';
                out[pos++] = 'r';
            } else if (c == '\t') {
                if (pos + 3 >= outLen) return false;
                out[pos++] = '\\';
                out[pos++] = 't';
            } else if (c >= 0x20 && c < 0x7F) {
                if (pos + 2 >= outLen) return false;
                out[pos++] = static_cast<char>(c);
            }
        }
    }
    if (pos + 2 > outLen) return false;
    out[pos++] = '"';
    out[pos] = '\0';
    return true;
}

static bool appendRaw(char* out, size_t outLen, size_t& pos, const char* s)
{
    size_t n = strlen(s);
    if (pos + n >= outLen) return false;
    memcpy(out + pos, s, n);
    pos += n;
    out[pos] = '\0';
    return true;
}

static bool strCaseEqLoose(const char* a, const char* b)
{
    if (!a || !b) return false;
    while (*a && *b) {
        char ca = static_cast<char>(tolower(static_cast<unsigned char>(*a)));
        char cb = static_cast<char>(tolower(static_cast<unsigned char>(*b)));
        if (ca == '-' || ca == ' ' || ca == '&' || ca == '/') ca = '_';
        if (cb == '-' || cb == ' ' || cb == '&' || cb == '/') cb = '_';
        if (ca != cb) return false;
        a++;
        b++;
    }
    return *a == '\0' && *b == '\0';
}

static bool parseCategoryString(const char* s, DspEffects::CategoryId& outCat)
{
    if (!s || !s[0]) return false;
    // Match against CategoryInfo table first
    for (int i = 0; i < DspEffects::getCategoryCount(); i++) {
        DspEffects::CategoryId cid = static_cast<DspEffects::CategoryId>(i);
        const auto& info = DspEffects::getCategoryInfo(cid);
        if (strCaseEqLoose(s, info.name) || strCaseEqLoose(s, info.shortName)) {
            outCat = cid;
            return true;
        }
    }
    // Common snake_case aliases
    struct CatAlias { const char* alias; DspEffects::CategoryId id; };
    static const CatAlias kAliases[] = {
        { "overdrive",    DspEffects::CategoryId::Overdrive   },
        { "distortion",   DspEffects::CategoryId::Distortion  },
        { "fuzz",         DspEffects::CategoryId::Fuzz        },
        { "boost_preamp", DspEffects::CategoryId::BoostPreamp },
        { "boost",        DspEffects::CategoryId::BoostPreamp },
        { "preamp",       DspEffects::CategoryId::BoostPreamp },
        { "amp_cab_sim",  DspEffects::CategoryId::AmpCabSim   },
        { "amp_cab",      DspEffects::CategoryId::AmpCabSim   },
        { "amp",          DspEffects::CategoryId::AmpCabSim   },
        { "dynamics_eq",  DspEffects::CategoryId::DynamicsEq  },
        { "dynamics",     DspEffects::CategoryId::DynamicsEq  },
        { "eq",           DspEffects::CategoryId::DynamicsEq  },
        { "filter_wah",   DspEffects::CategoryId::FilterWah   },
        { "filter",       DspEffects::CategoryId::FilterWah   },
        { "wah",          DspEffects::CategoryId::FilterWah   },
        { "modulation",   DspEffects::CategoryId::Modulation  },
        { "mod",          DspEffects::CategoryId::Modulation  },
        { "delay_echo",   DspEffects::CategoryId::DelayEcho   },
        { "delay",        DspEffects::CategoryId::DelayEcho   },
        { "reverb",       DspEffects::CategoryId::Reverb      },
        { "pitch_synth",  DspEffects::CategoryId::PitchSynth  },
        { "pitch",        DspEffects::CategoryId::PitchSynth  },
        { "synth",        DspEffects::CategoryId::PitchSynth  },
        { "utility",      DspEffects::CategoryId::Utility     },
    };
    for (size_t i = 0; i < sizeof(kAliases) / sizeof(kAliases[0]); i++) {
        if (strCaseEqLoose(s, kAliases[i].alias)) {
            outCat = kAliases[i].id;
            return true;
        }
    }
    return false;
}

// ============================================================================
// Compact Recursive-Descent JSON Parser
// ============================================================================
namespace JsonParser {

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
                case 'b':  ch = '\b'; break;
                case 'f':  ch = '\f'; break;
                case 'n':  ch = '\n'; break;
                case 'r':  ch = '\r'; break;
                case 't':  ch = '\t'; break;
                case 'u': {
                    // Decode 4 hex digits; emit ASCII if < 0x80 else '?'
                    unsigned val = 0;
                    for (int h = 0; h < 4; h++) {
                        if (!isxdigit(static_cast<unsigned char>(*p))) return false;
                        char hc = *p++;
                        unsigned d = (hc >= '0' && hc <= '9') ? static_cast<unsigned>(hc - '0')
                                   : (hc >= 'a' && hc <= 'f') ? static_cast<unsigned>(hc - 'a' + 10)
                                                              : static_cast<unsigned>(hc - 'A' + 10);
                        val = (val << 4) | d;
                    }
                    ch = (val >= 0x20 && val < 0x7F) ? static_cast<char>(val) : '?';
                    break;
                }
                default:
                    ch = esc;
                    break;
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

} // namespace JsonParser

bool parseRecipeJson(const char* json, PedalRecipe& out, char* errOut, size_t errLen)
{
    if (!json || !json[0]) {
        setErr(errOut, errLen, "empty json");
        return false;
    }

    memset(&out, 0, sizeof(out));
    for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
        out.defaults[i] = 0.5f;
        out.paramLabels[i][0] = '\0';
    }

    bool hasSlug     = false;
    bool hasName     = false;
    bool hasCategory = false;
    bool hasEngine   = false;
    bool hasTrails   = false;
    bool hasDefaults[DspEffects::MAX_PARAMS_PER_PEDAL] = {};

    const char* p = json;
    JsonParser::skipWs(p);
    if (*p != '{') {
        setErr(errOut, errLen, "expected json object");
        return false;
    }
    p++;
    JsonParser::skipWs(p);

    if (*p == '}') {
        setErr(errOut, errLen, "empty recipe object");
        return false;
    }

    while (*p != '\0') {
        char key[32];
        if (!JsonParser::parseString(p, key, sizeof(key))) {
            setErr(errOut, errLen, "invalid json key");
            return false;
        }
        JsonParser::skipWs(p);
        if (*p != ':') {
            setErr(errOut, errLen, "expected ':' after key");
            return false;
        }
        p++;
        JsonParser::skipWs(p);

        if (strcmp(key, "slug") == 0) {
            char rawSlug[64];
            if (!JsonParser::parseString(p, rawSlug, sizeof(rawSlug))) {
                setErr(errOut, errLen, "invalid slug string");
                return false;
            }
            if (!sanitizeSlug(rawSlug, out.slug, sizeof(out.slug))) {
                setErr(errOut, errLen, "slug must be 1..31 chars [a-z0-9_-]");
                return false;
            }
            hasSlug = true;
        } else if (strcmp(key, "name") == 0) {
            if (!JsonParser::parseString(p, out.name, sizeof(out.name)) || out.name[0] == '\0') {
                setErr(errOut, errLen, "invalid name string");
                return false;
            }
            hasName = true;
        } else if (strcmp(key, "brand") == 0) {
            if (!JsonParser::parseString(p, out.brand, sizeof(out.brand))) {
                setErr(errOut, errLen, "invalid brand string");
                return false;
            }
        } else if (strcmp(key, "year") == 0) {
            double y = 0.0;
            if (!JsonParser::parseNumber(p, y)) {
                setErr(errOut, errLen, "invalid year number");
                return false;
            }
            if (y < 0.0) y = 0.0;
            if (y > 9999.0) y = 9999.0;
            out.year = static_cast<uint16_t>(y + 0.5);
        } else if (strcmp(key, "category") == 0) {
            if (*p == '"') {
                char catStr[32];
                if (!JsonParser::parseString(p, catStr, sizeof(catStr)) ||
                    !parseCategoryString(catStr, out.category)) {
                    setErr(errOut, errLen, "unknown category");
                    return false;
                }
                hasCategory = true;
            } else {
                double c = 0.0;
                if (!JsonParser::parseNumber(p, c)) {
                    setErr(errOut, errLen, "invalid category");
                    return false;
                }
                int ci = static_cast<int>(lround(c));
                if (ci < 0 || ci >= DspEffects::getCategoryCount()) {
                    setErr(errOut, errLen, "category out of range 0..11");
                    return false;
                }
                out.category = static_cast<DspEffects::CategoryId>(ci);
                hasCategory = true;
            }
        } else if (strcmp(key, "engine") == 0 || strcmp(key, "engine_id") == 0) {
            if (*p == '"') {
                char engStr[40];
                if (!JsonParser::parseString(p, engStr, sizeof(engStr))) {
                    setErr(errOut, errLen, "invalid engine string");
                    return false;
                }
                DspEffects::EngineId eid = DspEffects::parseEngineName(engStr);
                if (eid == DspEffects::EngineId::Count) {
                    setErr(errOut, errLen, "unknown engine slug");
                    return false;
                }
                out.engineId = eid;
                hasEngine = true;
            } else {
                double e = 0.0;
                if (!JsonParser::parseNumber(p, e)) {
                    setErr(errOut, errLen, "invalid engine id");
                    return false;
                }
                int ei = static_cast<int>(lround(e));
                if (ei < 0 || ei >= DspEffects::getEngineCount()) {
                    setErr(errOut, errLen, "engine id out of range 0..55");
                    return false;
                }
                out.engineId = static_cast<DspEffects::EngineId>(ei);
                hasEngine = true;
            }
        } else if (strcmp(key, "trails") == 0) {
            if (!JsonParser::parseBool(p, out.trails)) {
                setErr(errOut, errLen, "invalid trails bool");
                return false;
            }
            hasTrails = true;
        } else if (strcmp(key, "led") == 0 || strcmp(key, "led_color") == 0) {
            if (*p != '[') {
                setErr(errOut, errLen, "led must be [r,g,b]");
                return false;
            }
            p++;
            uint8_t rgb[3] = { 0, 0, 0 };
            int idx = 0;
            JsonParser::skipWs(p);
            if (*p != ']') {
                while (*p != '\0') {
                    double comp = 0.0;
                    if (!JsonParser::parseNumber(p, comp)) {
                        setErr(errOut, errLen, "invalid led rgb component");
                        return false;
                    }
                    if (idx < 3) {
                        int v = static_cast<int>(lround(comp));
                        if (v < 0) v = 0;
                        if (v > 255) v = 255;
                        rgb[idx] = static_cast<uint8_t>(v);
                    }
                    idx++;
                    JsonParser::skipWs(p);
                    if (*p == ',') { p++; continue; }
                    if (*p == ']') break;
                    setErr(errOut, errLen, "malformed led array");
                    return false;
                }
            }
            if (*p != ']') {
                setErr(errOut, errLen, "unterminated led array");
                return false;
            }
            p++;
            out.ledColor = { rgb[0], rgb[1], rgb[2] };
        } else if (strcmp(key, "defaults") == 0) {
            if (*p != '[') {
                setErr(errOut, errLen, "defaults must be array");
                return false;
            }
            p++;
            int idx = 0;
            JsonParser::skipWs(p);
            if (*p != ']') {
                while (*p != '\0') {
                    double dv = 0.0;
                    if (!JsonParser::parseNumber(p, dv)) {
                        setErr(errOut, errLen, "invalid default float");
                        return false;
                    }
                    if (idx < DspEffects::MAX_PARAMS_PER_PEDAL) {
                        out.defaults[idx] = saClampf(static_cast<float>(dv), 0.0f, 1.0f);
                        hasDefaults[idx] = true;
                    }
                    idx++;
                    JsonParser::skipWs(p);
                    if (*p == ',') { p++; continue; }
                    if (*p == ']') break;
                    setErr(errOut, errLen, "malformed defaults array");
                    return false;
                }
            }
            if (*p != ']') {
                setErr(errOut, errLen, "unterminated defaults array");
                return false;
            }
            p++;
        } else if (strcmp(key, "param_labels") == 0 || strcmp(key, "paramLabels") == 0) {
            if (*p != '[') {
                setErr(errOut, errLen, "param_labels must be array");
                return false;
            }
            p++;
            int idx = 0;
            JsonParser::skipWs(p);
            if (*p != ']') {
                while (*p != '\0') {
                    char lbl[24];
                    if (strncmp(p, "null", 4) == 0) {
                        p += 4;
                        lbl[0] = '\0';
                    } else if (!JsonParser::parseString(p, lbl, sizeof(lbl))) {
                        setErr(errOut, errLen, "invalid param_label string");
                        return false;
                    }
                    if (idx < DspEffects::MAX_PARAMS_PER_PEDAL) {
                        copyStrTrunc(out.paramLabels[idx], sizeof(out.paramLabels[idx]), lbl);
                    }
                    idx++;
                    JsonParser::skipWs(p);
                    if (*p == ',') { p++; continue; }
                    if (*p == ']') break;
                    setErr(errOut, errLen, "malformed param_labels array");
                    return false;
                }
            }
            if (*p != ']') {
                setErr(errOut, errLen, "unterminated param_labels array");
                return false;
            }
            p++;
        } else if (strcmp(key, "circuit_tag") == 0 ||
                   strcmp(key, "circuitTag") == 0 ||
                   strcmp(key, "circuit") == 0) {
            if (!JsonParser::parseString(p, out.circuitTag, sizeof(out.circuitTag))) {
                setErr(errOut, errLen, "invalid circuit_tag string");
                return false;
            }
        } else {
            // Gracefully skip unknown keys for forward compatibility
            if (!JsonParser::skipValue(p)) {
                setErr(errOut, errLen, "malformed json value");
                return false;
            }
        }

        JsonParser::skipWs(p);
        if (*p == ',') {
            p++;
            JsonParser::skipWs(p);
            continue;
        }
        if (*p == '}') {
            p++;
            break;
        }
        setErr(errOut, errLen, "expected ',' or '}'");
        return false;
    }

    if (!hasSlug) { setErr(errOut, errLen, "missing slug"); return false; }
    if (!hasName) { setErr(errOut, errLen, "missing name"); return false; }
    if (!hasEngine) { setErr(errOut, errLen, "missing engine"); return false; }

    DspEffects::PedalModel* eng = DspEffects::getEngine(out.engineId);
    if (!hasCategory) {
        out.category = eng ? eng->defaultCategory() : DspEffects::CategoryId::Overdrive;
    }
    if (!hasTrails) {
        out.trails = eng ? eng->supportsTrails() : false;
    }
    if (eng) {
        for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
            if (!hasDefaults[i]) {
                out.defaults[i] = eng->paramDef(i).defaultValue;
            }
        }
    }
    return true;
}

bool exportSlotJson(int slotIdx, char* outBuf, size_t outLen)
{
    if (!s_slots || !outBuf || outLen < 64 || slotIdx < 0 || slotIdx >= s_count || !s_slots[slotIdx].occupied) {
        return false;
    }
    const PedalRecipe& r = s_slots[slotIdx].recipe;
    size_t pos = 0;
    outBuf[0] = '\0';

    if (!appendRaw(outBuf, outLen, pos, "{\"slug\":")) return false;
    if (!appendJsonEscaped(outBuf, outLen, pos, r.slug)) return false;

    if (!appendRaw(outBuf, outLen, pos, ",\"name\":")) return false;
    if (!appendJsonEscaped(outBuf, outLen, pos, r.name)) return false;

    if (!appendRaw(outBuf, outLen, pos, ",\"brand\":")) return false;
    if (!appendJsonEscaped(outBuf, outLen, pos, r.brand)) return false;

    char numBuf[128];
    snprintf(numBuf, sizeof(numBuf), ",\"year\":%u,\"category\":%u,\"engine\":",
             static_cast<unsigned>(r.year),
             static_cast<unsigned>(r.category));
    if (!appendRaw(outBuf, outLen, pos, numBuf)) return false;
    if (!appendJsonEscaped(outBuf, outLen, pos, DspEffects::getEngineName(r.engineId))) return false;

    snprintf(numBuf, sizeof(numBuf), ",\"trails\":%s,\"led\":[%u,%u,%u],\"circuit_tag\":",
             r.trails ? "true" : "false",
             static_cast<unsigned>(r.ledColor.r),
             static_cast<unsigned>(r.ledColor.g),
             static_cast<unsigned>(r.ledColor.b));
    if (!appendRaw(outBuf, outLen, pos, numBuf)) return false;
    if (!appendJsonEscaped(outBuf, outLen, pos, r.circuitTag)) return false;

    if (!appendRaw(outBuf, outLen, pos, ",\"defaults\":[")) return false;
    for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
        snprintf(numBuf, sizeof(numBuf), "%s%.3f", (i > 0) ? "," : "", r.defaults[i]);
        if (!appendRaw(outBuf, outLen, pos, numBuf)) return false;
    }

    if (!appendRaw(outBuf, outLen, pos, "],\"param_labels\":[")) return false;
    for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
        if (i > 0 && !appendRaw(outBuf, outLen, pos, ",")) return false;
        if (!appendJsonEscaped(outBuf, outLen, pos, r.paramLabels[i])) return false;
    }

    if (!appendRaw(outBuf, outLen, pos, "]}")) return false;
    return true;
}

// ============================================================================
// Filesystem Persistence Layer (LittleFS on ESP32, POSIX Dir on SIM_HOST)
// ============================================================================
static constexpr const char* kPedalsJsonlPath = "/pedals.jsonl";
static constexpr const char* kPedalsJsonlTmp  = "/pedals.jsonl.tmp";
static constexpr const char* kLastParamsPath  = "/last_params.jsonl";
static constexpr const char* kLastParamsTmp   = "/last_params.jsonl.tmp";

#ifndef SIM_HOST
static bool saveAllRecipesJsonlToFs()
{
    if (!s_fsMounted || !ensureAllocated()) return false;
    File f = LittleFS.open(kPedalsJsonlTmp, "w");
    if (!f) return false;

    for (int i = 0; i < s_count; i++) {
        if (!s_slots[i].occupied) continue;
        if (!exportSlotJson(i, s_ioBuf, kIoBufBytes)) {
            f.close();
            LittleFS.remove(kPedalsJsonlTmp);
            return false;
        }
        size_t len = strlen(s_ioBuf);
        if (f.write(reinterpret_cast<const uint8_t*>(s_ioBuf), len) != len ||
            f.write(static_cast<uint8_t>('\n')) != 1) {
            f.close();
            LittleFS.remove(kPedalsJsonlTmp);
            return false;
        }
    }
    f.close();
    if (LittleFS.exists(kPedalsJsonlPath)) {
        LittleFS.remove(kPedalsJsonlPath);
    }
    return LittleFS.rename(kPedalsJsonlTmp, kPedalsJsonlPath);
}
#endif

static bool writeRecipeToFs(int slotIdx)
{
    if (!ensureAllocated() || slotIdx < 0 || slotIdx >= s_count || !s_slots[slotIdx].occupied) return false;

#ifdef SIM_HOST
    if (!exportSlotJson(slotIdx, s_ioBuf, kIoBufBytes)) return false;
    if (s_simMemoryOnly || s_simDir.empty()) return true;
    std::string path = s_simDir + "/" + s_slots[slotIdx].recipe.slug + ".json";
    FILE* fp = fopen(path.c_str(), "wb");
    if (!fp) return false;
    size_t len = strlen(s_ioBuf);
    bool ok = (fwrite(s_ioBuf, 1, len, fp) == len);
    fclose(fp);
    return ok;
#else
    return saveAllRecipesJsonlToFs();
#endif
}

static void deleteRecipeFromFs(const char* slug)
{
    if (!slug || !slug[0]) return;
#ifdef SIM_HOST
    if (s_simMemoryOnly || s_simDir.empty()) return;
    std::string path = s_simDir + "/" + slug + ".json";
    unlink(path.c_str());
#else
    saveAllRecipesJsonlToFs();
#endif
}

static void clearAllFsRecipes()
{
#ifdef SIM_HOST
    if (s_simMemoryOnly || s_simDir.empty()) return;
    DIR* dir = opendir(s_simDir.c_str());
    if (!dir) return;
    std::vector<std::string> toRemove;
    struct dirent* ent = nullptr;
    while ((ent = readdir(dir)) != nullptr) {
        std::string name(ent->d_name);
        if (name.size() > 5 && name.substr(name.size() - 5) == ".json") {
            toRemove.push_back(s_simDir + "/" + name);
        }
    }
    closedir(dir);
    for (const auto& p : toRemove) {
        unlink(p.c_str());
    }
    unlink((s_simDir + "/last_params.jsonl").c_str());
    unlink((s_simDir + "/last_params.jsonl.tmp").c_str());
#else
    if (!s_fsMounted) return;
    if (LittleFS.exists(kPedalsJsonlPath)) {
        LittleFS.remove(kPedalsJsonlPath);
    }
    if (LittleFS.exists(kPedalsJsonlTmp)) {
        LittleFS.remove(kPedalsJsonlTmp);
    }
    if (LittleFS.exists(kLastParamsPath)) {
        LittleFS.remove(kLastParamsPath);
    }
    if (LittleFS.exists(kLastParamsTmp)) {
        LittleFS.remove(kLastParamsTmp);
    }
#endif
}

static void sortSlotsByCategoryAndName()
{
    if (!s_slots) return;
    // Stable insertion sort (tiny N <= 160, zero heap allocation!)
    for (int i = 1; i < s_count; i++) {
        LibrarySlot key = s_slots[i];
        int j = i - 1;
        while (j >= 0) {
            uint8_t cA = static_cast<uint8_t>(s_slots[j].recipe.category);
            uint8_t cB = static_cast<uint8_t>(key.recipe.category);
            bool greater = (cA > cB) || (cA == cB && strcasecmp(s_slots[j].recipe.name, key.recipe.name) > 0);
            if (!greater) break;
            s_slots[j + 1] = s_slots[j];
            j--;
        }
        s_slots[j + 1] = key;
    }
}

// ============================================================================
// Built-in Fallback Factory Seed (19 Iconic Pedals Covering ALL 12 Categories)
// Used automatically if LittleFS has no /pedals/*.json yet or on FACTORY-RESET
// ============================================================================
static void addSeedPedal(const char* slug, const char* name, const char* brand, uint16_t year,
                         DspEffects::CategoryId cat, DspEffects::EngineId engId, bool trails,
                         BoardConfig::RgbColor led, const char* circuitTag,
                         const float* defs, int numDefs, bool persist)
{
    if (!s_slots || s_count >= BoardConfig::MAX_LIBRARY_PEDALS) return;
    LibrarySlot& sl = s_slots[s_count];
    memset(&sl, 0, sizeof(sl));
    copyStrTrunc(sl.recipe.slug, sizeof(sl.recipe.slug), slug);
    copyStrTrunc(sl.recipe.name, sizeof(sl.recipe.name), name);
    copyStrTrunc(sl.recipe.brand, sizeof(sl.recipe.brand), brand);
    sl.recipe.year     = year;
    sl.recipe.category = cat;
    sl.recipe.engineId = engId;
    sl.recipe.trails   = trails;
    sl.recipe.ledColor = led;
    copyStrTrunc(sl.recipe.circuitTag, sizeof(sl.recipe.circuitTag), circuitTag);

    DspEffects::PedalModel* eng = DspEffects::getEngine(engId);
    for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
        float d = eng ? eng->paramDef(i).defaultValue : 0.5f;
        if (defs && i < numDefs) d = saClampf(defs[i], 0.0f, 1.0f);
        sl.recipe.defaults[i] = d;
        sl.currentParams[i]   = d;
        sl.recipe.paramLabels[i][0] = '\0';
    }
    sl.occupied = true;
    int idx = s_count++;
#ifdef SIM_HOST
    if (persist) {
        writeRecipeToFs(idx);
    }
#else
    (void)idx;
    (void)persist;
#endif
}

static void seedBuiltInFactoryLibrary(bool persist)
{
    if (!ensureAllocated()) return;
    s_count = 0;
    memset(s_slots, 0, static_cast<size_t>(BoardConfig::MAX_LIBRARY_PEDALS) * sizeof(LibrarySlot));

    // Overdrive (2)
    {
        const float d[] = { 0.55f, 0.52f, 0.65f, 0.00f };
        addSeedPedal("ibanez-ts808", "Ibanez TS808 Tube Screamer", "Ibanez", 1979,
                     DspEffects::CategoryId::Overdrive, DspEffects::EngineId::TubeScreamer, false,
                     { 24, 220, 72 }, "Sym Si + 720Hz Mid", d, 4, persist);
    }
    {
        const float d[] = { 0.45f, 0.55f, 0.65f, 0.00f };
        addSeedPedal("klon-centaur", "Klon Centaur (Gold)", "Klon", 1994,
                     DspEffects::CategoryId::Overdrive, DspEffects::EngineId::KlonCentaur, false,
                     { 255, 196, 20 }, "Dual-Gang Ge Clean Blend", d, 4, persist);
    }

    // Distortion (2)
    {
        const float d[] = { 0.62f, 0.42f, 0.65f, 0.00f };
        addSeedPedal("proco-rat-2", "ProCo RAT 2", "ProCo", 1988,
                     DspEffects::CategoryId::Distortion, DspEffects::EngineId::ProCoRat, false,
                     { 255, 45, 35 }, "LM308 Slew + Hard Si", d, 4, persist);
    }
    {
        const float d[] = { 0.72f, 0.58f, 0.55f, 0.65f };
        addSeedPedal("boss-mt-2", "Boss MT-2 Metal Zone", "Boss", 1991,
                     DspEffects::CategoryId::Distortion, DspEffects::EngineId::MetalZone, false,
                     { 255, 80, 10 }, "Active 3-Band Gyrator", d, 4, persist);
    }

    // Fuzz (2)
    {
        const float d[] = { 0.72f, 0.52f, 0.65f, 0.333f };
        addSeedPedal("ehx-big-muff-rams-head", "EHX Big Muff Pi (Ram's Head)", "EHX", 1973,
                     DspEffects::CategoryId::Fuzz, DspEffects::EngineId::BigMuff, false,
                     { 190, 40, 255 }, "4-Stage Si + Mid Scoop", d, 4, persist);
    }
    {
        const float d[] = { 0.78f, 0.68f, 0.50f, 0.00f };
        addSeedPedal("fuzz-face-ge", "Dallas Arbiter Fuzz Face (Ge)", "Dallas Arbiter", 1966,
                     DspEffects::CategoryId::Fuzz, DspEffects::EngineId::FuzzFace, false,
                     { 255, 50, 90 }, "NKT275 Ge Cleanup Fuzz", d, 4, persist);
    }

    // Boost & Preamp (1)
    {
        const float d[] = { 0.68f, 0.00f, 0.55f, 0.00f };
        addSeedPedal("dallas-rangemaster", "Dallas Rangemaster Treble Booster", "Dallas", 1965,
                     DspEffects::CategoryId::BoostPreamp, DspEffects::EngineId::TrebleBooster, false,
                     { 255, 220, 60 }, "OC44 Ge Treble Boost", d, 4, persist);
    }

    // Amp & Cab Sim (2)
    {
        const float d[] = { 0.35f, 0.55f, 0.50f, 0.62f, 0.65f, 1.0f, 0.25f, 0.333f };
        addSeedPedal("fender-65-twin", "Fender '65 Twin Reverb", "Fender", 1965,
                     DspEffects::CategoryId::AmpCabSim, DspEffects::EngineId::FenderAmp, false,
                     { 60, 175, 255 }, "Blackface TMB + 1x12 IR", d, 8, persist);
    }
    {
        const float d[] = { 0.68f, 0.52f, 0.64f, 0.60f, 0.65f, 0.58f, 0.50f, 0.333f };
        addSeedPedal("marshall-jcm800", "Marshall JCM800 2203", "Marshall", 1981,
                     DspEffects::CategoryId::AmpCabSim, DspEffects::EngineId::MarshallAmp, false,
                     { 255, 165, 25 }, "2203 Cascaded + 4x12 IR", d, 8, persist);
    }

    // Dynamics & EQ (1)
    {
        const float d[] = { 0.55f, 0.60f, 0.85f, 0.35f };
        addSeedPedal("mxr-dyna-comp", "MXR Dyna Comp", "MXR", 1972,
                     DspEffects::CategoryId::DynamicsEq, DspEffects::EngineId::OtaCompressor, false,
                     { 240, 38, 38 }, "CA3080 Feedback OTA", d, 4, persist);
    }

    // Filter & Wah (1)
    {
        const float d[] = { 0.50f, 0.60f, 0.50f, 0.00f };
        addSeedPedal("dunlop-crybaby-gcb95", "Dunlop CryBaby GCB95", "Dunlop", 1966,
                     DspEffects::CategoryId::FilterWah, DspEffects::EngineId::InductorWah, false,
                     { 255, 110, 210 }, "Fasel Inductor ZDF SVF", d, 4, persist);
    }

    // Modulation (2)
    {
        const float d[] = { 0.42f, 0.58f, 0.45f, 0.50f, 0.00f };
        addSeedPedal("boss-ce-2", "Boss CE-2 Chorus", "Boss", 1979,
                     DspEffects::CategoryId::Modulation, DspEffects::EngineId::BbdChorus, false,
                     { 35, 175, 255 }, "MN3007 Stereo BBD Chorus", d, 5, persist);
    }
    {
        const float d[] = { 0.38f, 0.68f, 0.25f, 0.00f };
        addSeedPedal("mxr-phase-90-script", "MXR Phase 90 (Script)", "MXR", 1974,
                     DspEffects::CategoryId::Modulation, DspEffects::EngineId::OtaPhaser, false,
                     { 255, 118, 18 }, "4-Stage JFET All-Pass", d, 4, persist);
    }

    // Delay & Echo (2)
    {
        const float d[] = { 0.42f, 0.45f, 0.40f, 0.15f };
        addSeedPedal("boss-dm-2", "Boss DM-2 Delay", "Boss", 1981,
                     DspEffects::CategoryId::DelayEcho, DspEffects::EngineId::BbdDelay, true,
                     { 225, 38, 95 }, "MN3005 Companded BBD", d, 4, persist);
    }
    {
        const float d[] = { 0.48f, 0.50f, 0.42f, 0.333f };
        addSeedPedal("roland-re-201", "Roland RE-201 Space Echo", "Roland", 1974,
                     DspEffects::CategoryId::DelayEcho, DspEffects::EngineId::TapeEcho, true,
                     { 0, 210, 170 }, "3-Head Tape + Spring", d, 4, persist);
    }

    // Reverb (1)
    {
        const float d[] = { 0.55f, 0.42f, 0.55f, 0.60f };
        addSeedPedal("fender-6g15-spring", "Fender 6G15 Outboard Spring", "Fender", 1961,
                     DspEffects::CategoryId::Reverb, DspEffects::EngineId::SpringReverb, true,
                     { 120, 110, 255 }, "Dispersive Surf Drip Tank", d, 4, persist);
    }

    // Pitch & Synth (1)
    {
        const float d[] = { 0.85f, 0.55f, 0.50f, 0.00f };
        addSeedPedal("ehx-pog2", "EHX POG2 Polyphonic Octave", "EHX", 2009,
                     DspEffects::CategoryId::PitchSynth, DspEffects::EngineId::OctavePitch, false,
                     { 255, 40, 160 }, "Poly +/-2 Oct Pitch Gen", d, 4, persist);
    }

    // Utility (2)
    {
        const float d[] = { 1.00f, 0.50f, 0.50f, 0.00f };
        addSeedPedal("tc-polytune-3", "TC Electronic PolyTune 3", "TC Electronic", 2017,
                     DspEffects::CategoryId::Utility, DspEffects::EngineId::ChromaticTuner, false,
                     { 220, 235, 255 }, "YIN Sub-Cent Chromatic", d, 4, persist);
    }
    {
        const float d[] = { 0.80f, 1.00f, 0.00f, 0.00f };
        addSeedPedal("boss-rc-1-looper", "Boss RC-1 Loop Station", "Boss", 2014,
                     DspEffects::CategoryId::Utility, DspEffects::EngineId::StereoLooper, false,
                     { 255, 36, 48 }, "10s Stereo PSRAM Looper", d, 4, persist);
    }

    sortSlotsByCategoryAndName();
#ifndef SIM_HOST
    if (persist) {
        saveAllRecipesJsonlToFs();
    }
#endif
}

// ============================================================================
// Public PedalLibrary API
// ============================================================================
bool init(const char* simStorageDir)
{
    if (!ensureAllocated()) return false;
    s_count = 0;
    memset(s_slots, 0, static_cast<size_t>(BoardConfig::MAX_LIBRARY_PEDALS) * sizeof(LibrarySlot));

#ifdef SIM_HOST
    if (simStorageDir && strcmp(simStorageDir, ":memory:") == 0) {
        s_simMemoryOnly = true;
        s_simDir.clear();
    } else {
        s_simMemoryOnly = false;
        s_simDir = (simStorageDir && simStorageDir[0]) ? simStorageDir : "/tmp/sa_sim_pedals";
        mkdir(s_simDir.c_str(), 0755);

        DIR* dir = opendir(s_simDir.c_str());
        if (dir) {
            std::vector<std::string> files;
            struct dirent* ent = nullptr;
            while ((ent = readdir(dir)) != nullptr) {
                std::string name(ent->d_name);
                if (name.size() > 5 && name.substr(name.size() - 5) == ".json") {
                    files.push_back(s_simDir + "/" + name);
                }
            }
            closedir(dir);
            std::sort(files.begin(), files.end());

            for (const auto& fpath : files) {
                if (s_count >= BoardConfig::MAX_LIBRARY_PEDALS) break;
                FILE* fp = fopen(fpath.c_str(), "rb");
                if (!fp) continue;
                size_t n = fread(s_ioBuf, 1, kIoBufBytes - 1, fp);
                fclose(fp);
                s_ioBuf[n] = '\0';
                installFromJson(s_ioBuf, false);
            }
        }
    }
#else
    s_fsMounted = LittleFS.begin(true);
    if (s_fsMounted) {
        if (LittleFS.exists(kPedalsJsonlPath)) {
            // Fast O(N) sequential NDJSON stream (<40 ms for 137 pedals on ESP32!)
            File f = LittleFS.open(kPedalsJsonlPath, "r");
            if (f) {
                while (f.available() && s_count < BoardConfig::MAX_LIBRARY_PEDALS) {
                    size_t n = f.readBytesUntil('\n', s_ioBuf, kIoBufBytes - 1);
                    while (n > 0 && (s_ioBuf[n - 1] == '\r' || s_ioBuf[n - 1] == ' ')) {
                        n--;
                    }
                    s_ioBuf[n] = '\0';
                    if (n >= 2 && s_ioBuf[0] == '{') {
                        installFromJson(s_ioBuf, false);
                    }
                }
                f.close();
            }
        } else if (LittleFS.exists(kPedalsDir)) {
            // Backward-compatible legacy /pedals/*.json scan + migrate to /pedals.jsonl
            File dir = LittleFS.open(kPedalsDir);
            if (dir && dir.isDirectory()) {
                File f = dir.openNextFile();
                while (f && s_count < BoardConfig::MAX_LIBRARY_PEDALS) {
                    if (!f.isDirectory()) {
                        const char* nm = f.name();
                        if (nm && strstr(nm, ".json")) {
                            size_t sz = f.size();
                            if (sz > 0 && sz < kIoBufBytes - 1) {
                                size_t rd = f.readBytes(s_ioBuf, sz);
                                s_ioBuf[rd] = '\0';
                                installFromJson(s_ioBuf, false);
                            }
                        }
                    }
                    f = dir.openNextFile();
                }
                dir.close();
            }
            if (s_count > 0) {
                saveAllRecipesJsonlToFs();
            }
        }
    }
#endif

    if (s_count == 0) {
        seedBuiltInFactoryLibrary(true);
    } else {
        sortSlotsByCategoryAndName();
    }
    loadAllLastParamsFromFs();
    return s_count > 0;
}

int getInstalledCount()
{
    return s_count;
}

const LibrarySlot* getSlot(int idx)
{
    if (!s_slots || idx < 0 || idx >= s_count || !s_slots[idx].occupied) return nullptr;
    return &s_slots[idx];
}

int findSlotBySlug(const char* slug)
{
    if (!s_slots || !slug || !slug[0]) return -1;
    for (int i = 0; i < s_count; i++) {
        if (s_slots[i].occupied && strcasecmp(s_slots[i].recipe.slug, slug) == 0) {
            return i;
        }
    }
    return -1;
}

int getSlotsInCategory(DspEffects::CategoryId cat, int* outSlotIndices, int maxOut)
{
    if (!s_slots || !outSlotIndices || maxOut <= 0) return 0;
    int found = 0;
    for (int i = 0; i < s_count && found < maxOut; i++) {
        if (s_slots[i].occupied && s_slots[i].recipe.category == cat) {
            outSlotIndices[found++] = i;
        }
    }
    return found;
}

int getCategoryInstalledCount(DspEffects::CategoryId cat)
{
    if (!s_slots) return 0;
    int found = 0;
    for (int i = 0; i < s_count; i++) {
        if (s_slots[i].occupied && s_slots[i].recipe.category == cat) {
            found++;
        }
    }
    return found;
}

DspEffects::PedalModel* bindSlotToEngine(int slotIdx, bool useLastParams)
{
    if (!s_slots || slotIdx < 0 || slotIdx >= s_count || !s_slots[slotIdx].occupied) return nullptr;
    const LibrarySlot& sl = s_slots[slotIdx];
    DspEffects::PedalModel* eng = DspEffects::getEngine(sl.recipe.engineId);
    if (!eng) return nullptr;

    eng->setCustomParamLabels(sl.recipe.paramLabels);
    for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
        if (eng->isParamUsed(i)) {
            eng->setParam(i, useLastParams ? sl.currentParams[i] : sl.recipe.defaults[i]);
        }
    }
    return eng;
}

void updateSlotParam(int slotIdx, int paramIdx, float normVal)
{
    if (!s_slots || slotIdx < 0 || slotIdx >= s_count || !s_slots[slotIdx].occupied) return;
    if (paramIdx < 0 || paramIdx >= DspEffects::MAX_PARAMS_PER_PEDAL) return;
    s_slots[slotIdx].currentParams[paramIdx] = saClampf(normVal, 0.0f, 1.0f);
}

void resetSlotToDefaults(int slotIdx, bool persistLastParams)
{
    if (!s_slots || slotIdx < 0 || slotIdx >= s_count || !s_slots[slotIdx].occupied) return;
    LibrarySlot& sl = s_slots[slotIdx];
    for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
        sl.currentParams[i] = sl.recipe.defaults[i];
    }
    if (persistLastParams) {
        saveAllLastParamsToFs();
    }
}

bool setSlotLedColor(int slotIdx, BoardConfig::RgbColor color, bool persistRecipe)
{
    if (!s_slots || slotIdx < 0 || slotIdx >= s_count || !s_slots[slotIdx].occupied) return false;
    s_slots[slotIdx].recipe.ledColor = color;
    if (persistRecipe) {
        return writeRecipeToFs(slotIdx);
    }
    return true;
}

bool setSlotDefaults(int slotIdx, const float defaults[DspEffects::MAX_PARAMS_PER_PEDAL], bool persistRecipe)
{
    if (!s_slots || !defaults || slotIdx < 0 || slotIdx >= s_count || !s_slots[slotIdx].occupied) return false;
    LibrarySlot& sl = s_slots[slotIdx];
    for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
        sl.recipe.defaults[i] = saClampf(defaults[i], 0.0f, 1.0f);
    }
    if (persistRecipe) {
        return writeRecipeToFs(slotIdx);
    }
    return true;
}

bool setSlotParamLabels(int slotIdx, const char labels[DspEffects::MAX_PARAMS_PER_PEDAL][10], bool persistRecipe)
{
    if (!s_slots || !labels || slotIdx < 0 || slotIdx >= s_count || !s_slots[slotIdx].occupied) return false;
    LibrarySlot& sl = s_slots[slotIdx];
    for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
        copyStrTrunc(sl.recipe.paramLabels[i], sizeof(sl.recipe.paramLabels[i]), labels[i]);
    }
    if (persistRecipe) {
        return writeRecipeToFs(slotIdx);
    }
    return true;
}

bool saveCurrentAsDefault(int slotIdx)
{
    if (!s_slots || slotIdx < 0 || slotIdx >= s_count || !s_slots[slotIdx].occupied) return false;
    LibrarySlot& sl = s_slots[slotIdx];
    for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
        sl.recipe.defaults[i] = saClampf(sl.currentParams[i], 0.0f, 1.0f);
    }
    return writeRecipeToFs(slotIdx);
}

static size_t formatLastParamsLine(const LibrarySlot& sl, char* out, size_t outLen)
{
    size_t pos = 0;
    out[0] = '\0';
    if (!appendRaw(out, outLen, pos, "{\"s\":")) return 0;
    if (!appendJsonEscaped(out, outLen, pos, sl.recipe.slug)) return 0;
    if (!appendRaw(out, outLen, pos, ",\"p\":[")) return 0;
    char numBuf[24];
    for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
        snprintf(numBuf, sizeof(numBuf), "%s%.4f", (i > 0) ? "," : "", sl.currentParams[i]);
        if (!appendRaw(out, outLen, pos, numBuf)) return 0;
    }
    if (!appendRaw(out, outLen, pos, "]}\n")) return 0;
    return pos;
}

static bool parseLastParamsLine(const char* line)
{
    if (!line || !s_slots) return false;
    const char* p = line;
    JsonParser::skipWs(p);
    if (*p != '{') return false;
    p++;
    JsonParser::skipWs(p);
    if (*p == '}') return false;

    char slug[32] = {};
    float vals[DspEffects::MAX_PARAMS_PER_PEDAL] = {};
    bool hasSlug = false;
    int valCount = 0;

    while (*p != '\0') {
        char key[16];
        if (!JsonParser::parseString(p, key, sizeof(key))) return false;
        JsonParser::skipWs(p);
        if (*p != ':') return false;
        p++;
        JsonParser::skipWs(p);

        if (strcmp(key, "s") == 0 || strcmp(key, "slug") == 0) {
            if (!JsonParser::parseString(p, slug, sizeof(slug))) return false;
            hasSlug = (slug[0] != '\0');
        } else if (strcmp(key, "p") == 0 || strcmp(key, "params") == 0) {
            if (*p != '[') return false;
            p++;
            JsonParser::skipWs(p);
            if (*p != ']') {
                while (*p != '\0') {
                    double dv = 0.0;
                    if (!JsonParser::parseNumber(p, dv)) return false;
                    if (valCount < DspEffects::MAX_PARAMS_PER_PEDAL) {
                        vals[valCount++] = saClampf(static_cast<float>(dv), 0.0f, 1.0f);
                    }
                    JsonParser::skipWs(p);
                    if (*p == ',') { p++; continue; }
                    if (*p == ']') break;
                    return false;
                }
            }
            if (*p != ']') return false;
            p++;
        } else {
            if (!JsonParser::skipValue(p)) return false;
        }

        JsonParser::skipWs(p);
        if (*p == ',') { p++; JsonParser::skipWs(p); continue; }
        if (*p == '}') { p++; break; }
        return false;
    }

    if (!hasSlug || valCount <= 0) return false;
    int slotIdx = findSlotBySlug(slug);
    if (slotIdx < 0) return false;
    for (int i = 0; i < valCount; i++) {
        s_slots[slotIdx].currentParams[i] = vals[i];
    }
    return true;
}

static bool slotDiffersFromDefaults(const LibrarySlot& sl)
{
    for (int k = 0; k < DspEffects::MAX_PARAMS_PER_PEDAL; k++) {
        if (fabsf(sl.currentParams[k] - sl.recipe.defaults[k]) > 1.0e-4f) {
            return true;
        }
    }
    return false;
}

bool saveAllLastParamsToFs()
{
    if (!ensureAllocated()) return false;
    char lineBuf[256];

    int modifiedCount = 0;
    for (int i = 0; i < s_count; i++) {
        if (s_slots[i].occupied && slotDiffersFromDefaults(s_slots[i])) {
            modifiedCount++;
        }
    }

#ifdef SIM_HOST
    if (s_simMemoryOnly || s_simDir.empty()) return true;
    std::string tmpPath = s_simDir + "/last_params.jsonl.tmp";
    std::string dstPath = s_simDir + "/last_params.jsonl";
    if (modifiedCount == 0) {
        unlink(dstPath.c_str());
        return true;
    }
    FILE* fp = fopen(tmpPath.c_str(), "wb");
    if (!fp) return false;
    for (int i = 0; i < s_count; i++) {
        if (!s_slots[i].occupied || !slotDiffersFromDefaults(s_slots[i])) continue;
        size_t len = formatLastParamsLine(s_slots[i], lineBuf, sizeof(lineBuf));
        if (len == 0 || fwrite(lineBuf, 1, len, fp) != len) {
            fclose(fp);
            unlink(tmpPath.c_str());
            return false;
        }
    }
    fclose(fp);
    return (rename(tmpPath.c_str(), dstPath.c_str()) == 0);
#else
    if (!s_fsMounted) return false;
    struct stat st = {};
    bool existsNow = (stat("/littlefs/last_params.jsonl", &st) == 0);
    if (modifiedCount == 0) {
        if (existsNow) {
            LittleFS.remove(kLastParamsPath);
        }
        return true;
    }
    File f = LittleFS.open(kLastParamsTmp, "w");
    if (!f) return false;
    for (int i = 0; i < s_count; i++) {
        if (!s_slots[i].occupied || !slotDiffersFromDefaults(s_slots[i])) continue;
        size_t len = formatLastParamsLine(s_slots[i], lineBuf, sizeof(lineBuf));
        if (len == 0 || f.write(reinterpret_cast<const uint8_t*>(lineBuf), len) != len) {
            f.close();
            LittleFS.remove(kLastParamsTmp);
            return false;
        }
    }
    f.close();
    if (existsNow) {
        LittleFS.remove(kLastParamsPath);
    }
    return LittleFS.rename(kLastParamsTmp, kLastParamsPath);
#endif
}

bool loadAllLastParamsFromFs()
{
    if (!ensureAllocated()) return false;
    char lineBuf[256];
    int loaded = 0;

#ifdef SIM_HOST
    if (s_simMemoryOnly || s_simDir.empty()) return false;
    std::string path = s_simDir + "/last_params.jsonl";
    FILE* fp = fopen(path.c_str(), "rb");
    if (!fp) return false;
    while (fgets(lineBuf, sizeof(lineBuf), fp)) {
        if (parseLastParamsLine(lineBuf)) {
            loaded++;
        }
    }
    fclose(fp);
    return loaded > 0;
#else
    if (!s_fsMounted) return false;
    struct stat st = {};
    if (stat("/littlefs/last_params.jsonl", &st) != 0 || st.st_size <= 0) {
        return false;
    }
    File f = LittleFS.open(kLastParamsPath, "r");
    if (!f) return false;
    while (f.available()) {
        size_t n = f.readBytesUntil('\n', lineBuf, sizeof(lineBuf) - 1);
        while (n > 0 && (lineBuf[n - 1] == '\r' || lineBuf[n - 1] == ' ')) n--;
        lineBuf[n] = '\0';
        if (n >= 2 && lineBuf[0] == '{') {
            if (parseLastParamsLine(lineBuf)) {
                loaded++;
            }
        }
    }
    f.close();
    return loaded > 0;
#endif
}

int installFromJson(const char* jsonLine, bool persistToFs, char* errOut, size_t errLen)
{
    if (!ensureAllocated()) {
        setErr(errOut, errLen, "out of memory");
        return -1;
    }
    PedalRecipe rec;
    if (!parseRecipeJson(jsonLine, rec, errOut, errLen)) {
        return -1;
    }

    int idx = findSlotBySlug(rec.slug);
    if (idx < 0) {
        if (s_count >= BoardConfig::MAX_LIBRARY_PEDALS) {
            setErr(errOut, errLen, "library full (160 max)");
            return -1;
        }
        idx = s_count++;
    }

    s_slots[idx].recipe = rec;
    for (int i = 0; i < DspEffects::MAX_PARAMS_PER_PEDAL; i++) {
        s_slots[idx].currentParams[i] = rec.defaults[i];
    }
    s_slots[idx].occupied = true;

    if (persistToFs) {
        if (!writeRecipeToFs(idx)) {
            setErr(errOut, errLen, "filesystem write failed");
            return -1;
        }
    }
    return idx;
}

bool uninstallBySlug(const char* slug, char* errOut, size_t errLen)
{
    if (!s_slots || !slug || !slug[0]) {
        setErr(errOut, errLen, "missing slug");
        return false;
    }
    if (s_count <= 1) {
        setErr(errOut, errLen, "cannot remove last installed pedal");
        return false;
    }
    int idx = findSlotBySlug(slug);
    if (idx < 0) {
        setErr(errOut, errLen, "pedal not installed");
        return false;
    }

    char removedSlug[32];
    copyStrTrunc(removedSlug, sizeof(removedSlug), s_slots[idx].recipe.slug);

    for (int i = idx; i < s_count - 1; i++) {
        s_slots[i] = s_slots[i + 1];
    }
    s_count--;
    memset(&s_slots[s_count], 0, sizeof(LibrarySlot));

    deleteRecipeFromFs(removedSlug);
    return true;
}

bool factoryReset()
{
    if (!ensureAllocated()) return false;
    clearAllFsRecipes();
    seedBuiltInFactoryLibrary(true);
    return s_count > 0;
}

size_t getFsTotalBytes()
{
#ifdef SIM_HOST
    return kSimFsTotalBytes;
#else
    return s_fsMounted ? LittleFS.totalBytes() : 0;
#endif
}

size_t getFsUsedBytes()
{
#ifdef SIM_HOST
    if (s_simMemoryOnly || s_simDir.empty()) {
        // Estimate JSON footprint in memory (~650 bytes per pedal)
        return static_cast<size_t>(s_count) * 650u;
    }
    size_t total = 0;
    DIR* dir = opendir(s_simDir.c_str());
    if (!dir) return 0;
    struct dirent* ent = nullptr;
    while ((ent = readdir(dir)) != nullptr) {
        std::string name(ent->d_name);
        if (name.size() > 5 && name.substr(name.size() - 5) == ".json") {
            struct stat st;
            std::string p = s_simDir + "/" + name;
            if (stat(p.c_str(), &st) == 0 && st.st_size > 0) {
                total += static_cast<size_t>(st.st_size);
            }
        }
    }
    closedir(dir);
    return total;
#else
    return s_fsMounted ? LittleFS.usedBytes() : 0;
#endif
}

} // namespace PedalLibrary
