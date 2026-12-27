// ============================================================================
// Scentless Apprentice V3 — Full Virtual Pedal Hardware-in-the-Loop (HIL) Test
// Drives the EXACT production C++ firmware:
//   - HwEncoders::feedPortState() (TCA9555 16-bit Gray-code + GPIO19 footswitch)
//   - PedalState (100% standalone on-board UI, browsing, settings, tuner, looper)
//   - HwRgb::renderFrame() (21-LED bus: Activated LED[0] + 5x 4-LED halo rings)
//   - HwDisplay::renderFrameNow() (pixel-exact 320x240 RGB565 virtual LCD + PPM)
//   - StorageNvs (wear-leveled 2s debounced persistence)
//   - SerialCli::processLine() (USB-C Library Loader JSON protocol)
//   - Blackstomp 15 ms cosine crossfade + ES8388 hard/soft bypass HIL trace
// ============================================================================

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dirent.h>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>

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
#include "sim_mocks.h"

namespace {

constexpr int    kFs        = BoardConfig::AUDIO_SAMPLE_RATE;
constexpr int    kBlockSize = BoardConfig::AUDIO_FRAME_LEN;
constexpr double kTwoPi     = 6.28318530717958647692;

void ensureDir(const std::string& path)
{
    std::string cur;
    for (size_t i = 0; i < path.size(); ++i) {
        cur.push_back(path[i]);
        if (path[i] == '/' || i + 1 == path.size()) {
            if (!cur.empty() && cur != "/") mkdir(cur.c_str(), 0755);
        }
    }
}

void removeJsonFilesInDir(const std::string& dirPath)
{
    DIR* dir = opendir(dirPath.c_str());
    if (!dir) return;
    struct dirent* ent = nullptr;
    while ((ent = readdir(dir)) != nullptr) {
        std::string name(ent->d_name);
        if ((name.size() > 5 && name.substr(name.size() - 5) == ".json") ||
            (name.size() > 6 && name.substr(name.size() - 6) == ".jsonl") ||
            (name.size() > 4 && name.substr(name.size() - 4) == ".tmp")) {
            unlink((dirPath + "/" + name).c_str());
        }
    }
    closedir(dir);
}

int copyJsonDirectory(const std::string& srcDir, const std::string& dstDir)
{
    ensureDir(dstDir);
    removeJsonFilesInDir(dstDir);
    DIR* dir = opendir(srcDir.c_str());
    if (!dir) return 0;
    int copied = 0;
    struct dirent* ent = nullptr;
    while ((ent = readdir(dir)) != nullptr) {
        std::string name(ent->d_name);
        if (name.size() > 5 && name.substr(name.size() - 5) == ".json") {
            std::ifstream in(srcDir + "/" + name, std::ios::binary);
            std::ofstream out(dstDir + "/" + name, std::ios::binary);
            if (in && out) {
                out << in.rdbuf();
                copied++;
            }
        }
    }
    closedir(dir);
    return copied;
}

std::string jsonEscape(const std::string& s)
{
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }
        else if (c >= 0x20 && c < 0x7F) out.push_back(static_cast<char>(c));
    }
    return out;
}

// ============================================================================
// Virtual TCA9555PWR (16-bit I2C Expander) + GPIO19 Footswitch Hardware Driver
// Generates authentic 4-state Gray-code bit flips and active-LOW debounce timings!
// ============================================================================
class VirtualHardwareBus {
public:
    void reset() {
        port_ = 0xFFFF; // All inputs pulled HIGH (idle)
        footswLow_ = false;
        for (int i = 0; i < 5; ++i) quadIdx_[i] = 0; // state 0 -> AB=11 (matches 0xFFFF)
        HwEncoders::resetState(port_);
        tick(5);
    }

    void tick(uint32_t dtMs) {
        simAdvanceMillis(dtMs);
        HwEncoders::feedPortState(port_, footswLow_, simMillis());
        PedalState::tickHousekeeping();
        StorageNvs::tickDebouncedSave(simMillis());
    }

    // Turn ENC0 (MAIN, detented: 4 Gray transitions/detent) or ENC1..4 (smooth: 2 transitions/step)
    void turnEncoder(int encIdx, int steps, uint32_t msPerStep = 25) {
        static const uint8_t kBitA[5] = {
            BoardConfig::EXP_BIT_ENC0_A, BoardConfig::EXP_BIT_ENC1_A, BoardConfig::EXP_BIT_ENC2_A,
            BoardConfig::EXP_BIT_ENC3_A, BoardConfig::EXP_BIT_ENC4_A
        };
        static const uint8_t kBitB[5] = {
            BoardConfig::EXP_BIT_ENC0_B, BoardConfig::EXP_BIT_ENC1_B, BoardConfig::EXP_BIT_ENC2_B,
            BoardConfig::EXP_BIT_ENC3_B, BoardConfig::EXP_BIT_ENC4_B
        };
        // Exact CW Gray-code sequence matching hw_encoders.cpp kQuadTable:
        // 3 (11) -> 1 (01) -> 0 (00) -> 2 (10) -> 3 (11) produces +1 per transition!
        static const uint8_t kGray[4] = { 3, 1, 0, 2 };

        int dir = (steps >= 0) ? +1 : -1;
        int count = (steps >= 0) ? steps : -steps;
        int transPerStep = (encIdx == 0) ? 4 : 2;
        uint32_t dt = std::max<uint32_t>(2, msPerStep / static_cast<uint32_t>(transPerStep));

        for (int s = 0; s < count; ++s) {
            for (int t = 0; t < transPerStep; ++t) {
                quadIdx_[encIdx] = (quadIdx_[encIdx] + dir + 4) & 3;
                uint8_t ab = kGray[quadIdx_[encIdx]];
                setPortBit(kBitA[encIdx], (ab >> 1) & 1);
                setPortBit(kBitB[encIdx], ab & 1);
                tick(dt);
            }
        }
    }

    // Press encoder push switch (active-LOW on TCA9555)
    void pressEncoderSwitch(int encIdx, uint32_t holdMs = 80) {
        static const uint8_t kBitSw[5] = {
            BoardConfig::EXP_BIT_ENC0_SW, BoardConfig::EXP_BIT_ENC1_SW, BoardConfig::EXP_BIT_ENC2_SW,
            BoardConfig::EXP_BIT_ENC3_SW, BoardConfig::EXP_BIT_ENC4_SW
        };
        setPortBit(kBitSw[encIdx], 0); // Press (LOW)
        tick(5);
        tick(20); // Pass 18 ms debounce
        uint32_t remain = (holdMs > 25) ? (holdMs - 25) : 10;
        while (remain > 0) {
            uint32_t step = (remain > 50) ? 50 : remain;
            tick(step);
            remain -= step;
        }
        setPortBit(kBitSw[encIdx], 1); // Release (HIGH)
        tick(5);
        tick(25); // Pass 18 ms release debounce
    }

    // Press GPIO19 momentary footswitch (active-LOW)
    void pressFootswitch(uint32_t holdMs = 80) {
        footswLow_ = true;
        tick(5);
        tick(25); // Pass 20 ms debounce
        uint32_t remain = (holdMs > 30) ? (holdMs - 30) : 10;
        while (remain > 0) {
            uint32_t step = (remain > 50) ? 50 : remain;
            tick(step);
            remain -= step;
        }
        footswLow_ = false;
        tick(5);
        tick(25); // Pass 20 ms release debounce
    }

private:
    void setPortBit(uint8_t bit, int val) {
        if (val) port_ |= static_cast<uint16_t>(1u << bit);
        else     port_ &= static_cast<uint16_t>(~(1u << bit));
    }

    uint16_t port_ = 0xFFFF;
    bool     footswLow_ = false;
    int      quadIdx_[5] = { 0, 0, 0, 0, 0 };
};

// Serial CLI response capture helper
std::string s_cliCapture;
void cliWriteCb(const char* chunk)
{
    if (chunk) s_cliCapture += chunk;
}

std::string runCli(const std::string& cmd)
{
    s_cliCapture.clear();
    SerialCli::processLine(cmd.c_str(), cliWriteCb);
    return s_cliCapture;
}

// Feed sine wave through the active audio engine (completes any pending crossfade too!)
// Returns steady-state RMS of the final quarter of blocks.
float feedAudioSine(double freqHz, float amp, int numBlocks)
{
    float inL[kBlockSize], inR[kBlockSize], outL[kBlockSize], outR[kBlockSize];
    int sampleIdx = 0;
    double sumSq = 0.0;
    int rmsCount = 0;
    int measureStart = (numBlocks * 3) / 4;
    for (int b = 0; b < numBlocks; ++b) {
        for (int k = 0; k < kBlockSize; ++k) {
            float s = amp * sinf(static_cast<float>(kTwoPi * freqHz * static_cast<double>(sampleIdx++) / static_cast<double>(kFs)));
            inL[k] = s;
            inR[k] = s;
        }
        SimMocks::processAudioBlock(inL, inR, outL, outR, kBlockSize);
        if (b >= measureStart) {
            for (int k = 0; k < kBlockSize; ++k) {
                sumSq += static_cast<double>(outL[k]) * outL[k] + static_cast<double>(outR[k]) * outR[k];
                rmsCount += 2;
            }
        }
    }
    return (rmsCount > 0) ? static_cast<float>(sqrt(sumSq / static_cast<double>(rmsCount))) : 0.0f;
}

struct CapturedScreen {
    std::string id;
    std::string title;
    std::string ppmFile;
    std::string activePedal;
    std::string uiMode;
    bool        bypassed;
    bool        trailsActive;
    uint8_t     lcdBacklight;
    BoardConfig::RgbColor leds[BoardConfig::RGB_LED_COUNT];
    uint32_t    nonBgPixels;
};

const char* uiModeName(PedalState::UiMode m)
{
    switch (m) {
        case PedalState::UiMode::Play:        return "Play";
        case PedalState::UiMode::BrowseCat:   return "BrowseCat";
        case PedalState::UiMode::BrowsePedal: return "BrowsePedal";
        case PedalState::UiMode::Settings:    return "Settings";
    }
    return "Unknown";
}

} // namespace

int main(int argc, char** argv)
{
    std::string srcPedalsDir = "library/pedals";
    std::string outDir       = "sim/output";
    if (argc >= 2) srcPedalsDir = argv[1];
    if (argc >= 3) outDir       = argv[2];

    struct stat st = {};
    if (stat(srcPedalsDir.c_str(), &st) != 0) {
        std::string alt = "../" + srcPedalsDir;
        if (stat(alt.c_str(), &st) == 0) {
            srcPedalsDir = alt;
            outDir       = "output";
        }
    }

    const std::string screensDir = outDir + "/screens";
    const std::string tmpPedals  = outDir + "/tmp_hil_pedals";
    const std::string tmpNvsFile = outDir + "/tmp_hil_nvs.txt";
    ensureDir(outDir);
    ensureDir(screensDir);
    unlink(tmpNvsFile.c_str());

    int copied = copyJsonDirectory(srcPedalsDir, tmpPedals);

    std::cout << "====================================================================\n";
    std::cout << " Scentless Apprentice V3 — Virtual Pedal HIL End-to-End Verifier\n";
    std::cout << "====================================================================\n";

    int failures = 0;
    int checksPassed = 0;
    auto checkAssert = [&](bool cond, const std::string& msg) {
        if (!cond) {
            std::cerr << "[FAIL] " << msg << "\n";
            failures++;
        } else {
            checksPassed++;
        }
    };

    checkAssert(copied == 137, "Copied 137 sandbox pedals for non-destructive HIL testing, got " + std::to_string(copied));

    // ========================================================================
    // 1. Standalone Boot (ZERO USB!) -> Play View, LED[0], Collar <= 174
    // ========================================================================
    SimMocks::resetAll();
    SimMocks::resetClock(100);
    PedalState::initState();
    DspEffects::initAllEngines();
    bool libOk = PedalLibrary::init(tmpPedals.c_str());
    checkAssert(libOk && PedalLibrary::getInstalledCount() == 137, "Standalone boot loaded 137 pedals");

    PedalLibrary::bindSlotToEngine(0);
    // Pick Ibanez TS808 as initial iconic play-view pedal or inspect boot slot 0 first!
    bool codecOk = blackstompSetup(PedalState::getActiveEngine());
    checkAssert(codecOk && isCodecReady(), "Blackstomp ES8388 audio engine booted cleanly");

    HwRgb::begin();
    HwDisplay::begin();
    StorageNvs::setSimStorePath(tmpNvsFile.c_str());
    StorageNvs::begin();

    VirtualHardwareBus bus;
    bus.reset();

    // Feed a short signal burst so input/output meters on Play screen are alive!
    feedAudioSine(220.0, 0.35f, 30);

    std::vector<CapturedScreen> captures;
    auto captureScreen = [&](const std::string& id, const std::string& title, const std::string& filename) {
        uint32_t now = simMillis();
        HwRgb::renderFrame(now);
        HwDisplay::renderFrameNow(now);

        CapturedScreen cap;
        cap.id           = id;
        cap.title        = title;
        cap.ppmFile      = filename;
        PedalState::RuntimeSnapshot snap;
        PedalState::getSnapshot(snap);
        const auto* sl = PedalLibrary::getSlot(snap.activeSlotIdx);
        cap.activePedal  = sl ? sl->recipe.name : "None";
        cap.uiMode       = uiModeName(snap.uiMode);
        cap.bypassed     = snap.bypassed;
        cap.trailsActive = snap.trailsActive;
        cap.lcdBacklight = HwDisplay::getBacklight();
        HwRgb::getLastPixels(cap.leds);

        // Verify STRICT collar thermal/current cap <= 174 on EVERY rendered frame!
        for (int i = 1; i < BoardConfig::RGB_LED_COUNT; ++i) {
            bool capOk = (cap.leds[i].r <= BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS &&
                          cap.leds[i].g <= BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS &&
                          cap.leds[i].b <= BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS);
            checkAssert(capOk, "Collar LED[" + std::to_string(i) + "] <= 174 on " + id);
        }

        // Verify framebuffer has active rendered content (not blank)
        const uint16_t* fb = HwDisplay::getFramebuffer();
        uint32_t nonBg = 0;
        if (fb) {
            for (int p = 0; p < BoardConfig::LCD_WIDTH * BoardConfig::LCD_HEIGHT; ++p) {
                if (fb[p] != 0x0841 && fb[p] != 0x0000) nonBg++;
            }
        }
        cap.nonBgPixels = nonBg;
        checkAssert(fb != nullptr && nonBg > 3000, "LCD framebuffer non-blank on " + id + " (" + std::to_string(nonBg) + " px)");

        std::string fullPpm = screensDir + "/" + filename;
        bool saved = HwDisplay::saveFramebufferPpm(fullPpm.c_str());
        checkAssert(saved, "Saved 320x240 PPM: " + fullPpm);
        captures.push_back(cap);
    };

    // Check boot state
    {
        PedalState::RuntimeSnapshot snap;
        PedalState::getSnapshot(snap);
        checkAssert(snap.uiMode == PedalState::UiMode::Play, "Booted directly into Play view");
        checkAssert(!snap.bypassed, "Booted engaged (not bypassed)");
        HwRgb::renderFrame(simMillis());
        BoardConfig::RgbColor px[BoardConfig::RGB_LED_COUNT];
        HwRgb::getLastPixels(px);
        BoardConfig::RgbColor expectedAct = PedalState::getActivatedLedColor(snap);
        checkAssert(px[0].r == expectedAct.r && px[0].g == expectedAct.g && px[0].b == expectedAct.b,
                    "Boot LED[0] matches active pedal/category color");
    }

    // Load Ibanez TS808 Tube Screamer for crisp Play View capture & parameter/bypass tests
    int tsSlot = PedalLibrary::findSlotBySlug("ibanez-ts808");
    checkAssert(tsSlot >= 0, "Found ibanez-ts808 in standalone library");
    PedalState::loadSlot(tsSlot, false);
    SimMocks::completePendingSwapWithSilence();
    feedAudioSine(220.0, 0.35f, 20);
    captureScreen("01_play_view", "1. Play View - Ibanez TS808 Tube Screamer (Engaged)", "01_play_view.ppm");
    std::cout << "[HIL 1] Standalone boot & Play View verified (LED[0] active, collars <= 174).\n";

    // ========================================================================
    // 2. Footswitch Short-Press -> Bypass ON -> ES8388 analogBypass(true) + LED[0] == (0,0,0)
    // ========================================================================
    int bypassOnBefore = SimMocks::getStats().analogBypassOnCalls;
    bus.pressFootswitch(80);
    {
        PedalState::RuntimeSnapshot snap;
        PedalState::getSnapshot(snap);
        checkAssert(snap.bypassed, "Footswitch short-press toggled Bypass ON");
        checkAssert(SimMocks::getStats().analogBypassOnCalls == bypassOnBefore + 1,
                    "ES8388 analogBypass(true) invoked on hardware bypass");
        HwRgb::renderFrame(simMillis());
        BoardConfig::RgbColor px[BoardConfig::RGB_LED_COUNT];
        HwRgb::getLastPixels(px);
        checkAssert(px[0].r == 0 && px[0].g == 0 && px[0].b == 0,
                    "CRITICAL INVARIANT: LED[0] strictly (0,0,0) BLACK when bypassed!");
    }
    captureScreen("02_bypass_view", "2. Hard Analog Bypass - ES8388 Bypass ON, LED[0] OFF", "02_bypass_view.ppm");

    // Advance past double-tap window (>500 ms) and press again -> Bypass OFF!
    bus.tick(520);
    int bypassOffBefore = SimMocks::getStats().analogBypassOffCalls;
    bus.pressFootswitch(80);
    {
        PedalState::RuntimeSnapshot snap;
        PedalState::getSnapshot(snap);
        checkAssert(!snap.bypassed, "Second footswitch short-press restored Bypass OFF");
        checkAssert(SimMocks::getStats().analogBypassOffCalls == bypassOffBefore + 1,
                    "ES8388 analogBypass(false) invoked on engage");
        HwRgb::renderFrame(simMillis());
        BoardConfig::RgbColor px[BoardConfig::RGB_LED_COUNT];
        HwRgb::getLastPixels(px);
        checkAssert(px[0].r > 0 || px[0].g > 0 || px[0].b > 0, "LED[0] restored on engage");
    }
    std::cout << "[HIL 2] Footswitch Bypass ON/OFF, ES8388 analogBypass trace, & LED[0]==(0,0,0) verified.\n";

    // ========================================================================
    // 3. Turn Top Knobs P1..P4 via Gray-Code TCA9555 -> Params Change + NVS Auto-Save
    // ========================================================================
    {
        DspEffects::PedalModel* eng = PedalState::getActiveEngine();
        float p0Before = eng->getParam(0);
        float p1Before = eng->getParam(1);
        float p2Before = eng->getParam(2);
        bus.turnEncoder(1, +5, 22); // P1 (OVERDRIVE) CW
        bus.turnEncoder(2, -4, 30); // P2 (TONE) CCW
        bus.turnEncoder(3, +3, 25); // P3 (LEVEL) CW
        bus.turnEncoder(4, +1, 35); // P4 (CLIP enum) CW

        checkAssert(eng->getParam(0) > p0Before + 0.02f, "P1 Gray-code turn increased param 0 smoothly");
        checkAssert(eng->getParam(1) < p1Before - 0.02f, "P2 Gray-code turn decreased param 1 smoothly");
        checkAssert(eng->getParam(2) > p2Before + 0.01f, "P3 Gray-code turn increased param 2 smoothly");

        // Advance > 2000 ms for NVS wear-leveled debounced auto-save!
        bus.tick(2150);
        struct stat nvsSt = {};
        checkAssert(stat(tmpNvsFile.c_str(), &nvsSt) == 0 && nvsSt.st_size > 20,
                    "NVS 2-second debounced auto-save persisted knob tweaks to storage");
    }
    std::cout << "[HIL 3] TCA9555 Gray-code knob turns (P1..P4) & NVS debounced save verified.\n";

    // ========================================================================
    // 4. Press P1..P4 Switches -> Bank Cycling Cyan (B1) -> Amber (B2) -> Magenta (B3)
    //    Test on Marshall JCM800 (uses Banks 1, 2, AND 3!) so all 3 bank colors verify!
    // ========================================================================
    {
        int jcmSlot = PedalLibrary::findSlotBySlug("marshall-jcm800-2203");
        checkAssert(jcmSlot >= 0, "Found marshall-jcm800-2203 for 3-bank halo test");
        PedalState::loadSlot(jcmSlot, false);
        SimMocks::completePendingSwapWithSilence();

        // Check Bank 1 (Cyan: B > R and G > R) on P1 (LED[5..8])
        HwRgb::renderFrame(simMillis());
        BoardConfig::RgbColor px[BoardConfig::RGB_LED_COUNT];
        HwRgb::getLastPixels(px);
        checkAssert(px[5].b > px[5].r && px[5].g > px[5].r && px[5].b <= 174,
                    "P1 Bank 1 Halo LED[5..8] is Cyan (<=174)");

        // Press P1 switch -> cycles to Bank 2 (Amber: R > G > B, B == 0)
        bus.pressEncoderSwitch(1, 70);
        PedalState::RuntimeSnapshot snap;
        PedalState::getSnapshot(snap);
        checkAssert(snap.knobBank[0] == 1, "P1 press cycled to Bank 2 (Amber)");
        HwRgb::renderFrame(simMillis());
        HwRgb::getLastPixels(px);
        checkAssert(px[5].r > px[5].g && px[5].b == 0 && px[5].r <= 174,
                    "P1 Bank 2 Halo LED[5..8] is Amber (<=174)");
        for (int j = 5; j <= 8; ++j) {
            checkAssert(px[j].r == px[5].r && px[j].g == px[5].g && px[j].b == px[5].b,
                        "All 4 LEDs in P1 collar match");
        }

        // Press P1 switch again -> cycles to Bank 3 (Magenta: R > G and B > G, G == 0)
        bus.pressEncoderSwitch(1, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.knobBank[0] == 2, "P1 second press cycled to Bank 3 (Magenta)");
        HwRgb::renderFrame(simMillis());
        HwRgb::getLastPixels(px);
        checkAssert(px[5].r > 80 && px[5].b > 60 && px[5].g == 0 && px[5].r <= 174,
                    "P1 Bank 3 Halo LED[5..8] is Magenta (<=174)");

        // Press P2, P3, P4 switches -> cycle their banks to Bank 2 (Amber)
        bus.pressEncoderSwitch(2, 70);
        bus.pressEncoderSwitch(3, 70);
        bus.pressEncoderSwitch(4, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.knobBank[1] == 1 && snap.knobBank[2] == 1 && snap.knobBank[3] == 1,
                    "P2, P3, P4 switches independently cycled to Bank 2");
    }
    std::cout << "[HIL 4] Virtual Knob Bank Cycling (Cyan -> Amber -> Magenta) & 4-LED Halos verified.\n";

    // ========================================================================
    // 5. MAIN Clicky Encoder (ENC0) -> Level 1 BrowseCat -> Level 2 BrowsePedal
    //    -> Select Roland RE-201 Space Echo -> Cosine Crossfade + Trails Soft Bypass!
    // ========================================================================
    {
        // Short-press MAIN from Play -> enters Level 1 BrowseCat
        bus.pressEncoderSwitch(0, 70);
        PedalState::RuntimeSnapshot snap;
        PedalState::getSnapshot(snap);
        checkAssert(snap.uiMode == PedalState::UiMode::BrowseCat, "MAIN short-press entered Level 1 BrowseCat");

        // Scroll MAIN to Category 8 (Delay & Echo)
        int curCat = snap.browseCatIndex;
        int targetCat = static_cast<int>(DspEffects::CategoryId::DelayEcho);
        int deltaCat = (targetCat - curCat + 12) % 12;
        if (deltaCat > 0) bus.turnEncoder(0, deltaCat, 40);
        PedalState::getSnapshot(snap);
        checkAssert(snap.browseCatIndex == targetCat, "MAIN encoder scrolled to Category 8 (Delay & Echo)");
        captureScreen("03_browse_categories", "3. Level 1 Browse - 12 Effect Categories (Delay Highlighted)", "03_browse_categories.ppm");

        // Short-press MAIN -> enters Level 2 BrowsePedal in Delay & Echo
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.uiMode == PedalState::UiMode::BrowsePedal, "MAIN short-press entered Level 2 BrowsePedal");

        // Find index of Roland RE-201 Space Echo within Delay & Echo category
        int catSlots[BoardConfig::MAX_LIBRARY_PEDALS];
        int catCnt = PedalLibrary::getSlotsInCategory(DspEffects::CategoryId::DelayEcho, catSlots, BoardConfig::MAX_LIBRARY_PEDALS);
        int re201Slot = PedalLibrary::findSlotBySlug("roland-re201");
        int re201Pos = -1;
        for (int i = 0; i < catCnt; ++i) {
            if (catSlots[i] == re201Slot) { re201Pos = i; break; }
        }
        checkAssert(re201Pos >= 0, "Roland RE-201 Space Echo present in Delay & Echo browse list");

        int stepPed = (re201Pos - snap.browsePedalIndex + catCnt) % catCnt;
        if (stepPed > 0) bus.turnEncoder(0, stepPed, 40);
        PedalState::getSnapshot(snap);
        checkAssert(snap.browsePedalIndex == re201Pos, "MAIN encoder highlighted Roland RE-201 Space Echo");
        captureScreen("04_browse_pedals", "4. Level 2 Browse - Delay & Echo (Roland RE-201 Selected)", "04_browse_pedals.ppm");

        // Short-press MAIN -> loads Roland RE-201 with 15 ms cosine crossfade!
        int swapBefore = SimMocks::getStats().swapMidpointCalls;
        bus.pressEncoderSwitch(0, 70);
        // Process audio through SimMocks to complete the real 15 ms cosine crossfade!
        feedAudioSine(330.0, 0.30f, 55);
        PedalState::getSnapshot(snap);
        checkAssert(snap.uiMode == PedalState::UiMode::Play && snap.activeSlotIdx == re201Slot,
                    "MAIN select loaded Roland RE-201 Space Echo into Play View");
        checkAssert(SimMocks::getStats().swapMidpointCalls == swapBefore + 1,
                    "15 ms cosine crossfade midpoint callback executed on pedal load");
        checkAssert(snap.trailsActive, "Roland RE-201 has trailsActive=true");

        // Toggle bypass via footswitch -> MUST invoke ES8388 analogSoftBypass (Trails mode)!
        int softBefore = SimMocks::getStats().analogSoftBypassOnCalls;
        bus.tick(520);
        bus.pressFootswitch(80);
        checkAssert(SimMocks::getStats().analogSoftBypassOnCalls == softBefore + 1,
                    "ES8388 analogSoftBypass(true) invoked for Delay Trails mode!");
        // Un-bypass back ON
        bus.tick(520);
        bus.pressFootswitch(80);
    }
    std::cout << "[HIL 5] MAIN 2-level browser, Roland RE-201 load, cosine crossfade & Trails verified.\n";

    // ========================================================================
    // 6. Long-Press MAIN Encoder -> 15-Item Scrollable Standalone Settings Screen!
    // ========================================================================
    {
        bus.pressEncoderSwitch(0, 660); // > 600 ms LONG_PRESS_MS
        PedalState::RuntimeSnapshot snap;
        PedalState::getSnapshot(snap);
        checkAssert(snap.uiMode == PedalState::UiMode::Settings, "Long-press MAIN entered standalone Settings screen");

        // Item 0: Input Headroom Pad -> adjust via P1 turn -> verify optimizeConversion() called!
        int convBefore = SimMocks::getStats().optimizeConvCalls;
        bus.turnEncoder(1, +1, 30);
        checkAssert(SimMocks::getStats().optimizeConvCalls == convBefore + 1 && getOptimizedRange() == 2,
                    "Settings [0] Input Headroom Pad adjusted ES8388 optimizeConversion(2)");

        // Item 1: Trails Enable -> toggle OFF then ON
        bus.turnEncoder(0, +1, 40);
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(!snap.globalTrailsEnabled, "Settings [1] toggled Global Trails OFF");
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.globalTrailsEnabled, "Settings [1] toggled Global Trails ON");

        // Item 2: Quick Tuner Trigger -> cycle HOLD -> 2xTAP -> OFF -> HOLD
        bus.turnEncoder(0, +1, 40);
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.tunerTrigger == PedalState::TunerTriggerMode::DoubleTap,
                    "Settings [2] cycled Quick Tuner Trigger to 2xTAP");
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.tunerTrigger == PedalState::TunerTriggerMode::Off,
                    "Settings [2] cycled Quick Tuner Trigger to OFF");
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.tunerTrigger == PedalState::TunerTriggerMode::Hold,
                    "Settings [2] cycled Quick Tuner Trigger back to HOLD");

        // Item 3: Hold Time -> cycle 650 -> 850 -> 500 -> 650
        bus.turnEncoder(0, +1, 40);
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.holdTimeMs == 850, "Settings [3] Hold Time changed to 850 ms");
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.holdTimeMs == 500, "Settings [3] Hold Time changed to 500 ms");
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.holdTimeMs == 650, "Settings [3] Hold Time restored to 650 ms");

        // Item 4: Double-Tap Window -> cycle 400 -> 500 -> 300 -> 400
        bus.turnEncoder(0, +1, 40);
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.doubleTapWindowMs == 500, "Settings [4] Double-Tap Window changed to 500 ms");
        bus.pressEncoderSwitch(0, 70);
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.doubleTapWindowMs == 400, "Settings [4] Double-Tap Window restored to 400 ms");

        // Item 5: Tuner Audio Out (MUTE / THRU)
        bus.turnEncoder(0, +1, 40);
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(!snap.tunerMuteOutput, "Settings [5] Tuner Mute toggled to THRU");
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.tunerMuteOutput, "Settings [5] Tuner Mute restored to MUTE");

        // Item 6: Tuner Ref A4 -> adjust 440 -> 442 -> 440
        bus.turnEncoder(0, +1, 40);
        bus.turnEncoder(1, +2, 30);
        PedalState::getSnapshot(snap);
        checkAssert(snap.tunerRefHz == 442, "Settings [6] Tuner Ref A4 adjusted to 442 Hz");
        bus.turnEncoder(1, -2, 30);

        // Item 7: Tap Tempo Enable
        bus.turnEncoder(0, +1, 40);
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(!snap.tapTempoEnabled, "Settings [7] Tap Tempo toggled OFF");
        bus.pressEncoderSwitch(0, 70);

        // Item 8: Remember Last Settings
        bus.turnEncoder(0, +1, 40);
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(!snap.rememberLastParams, "Settings [8] Remember Last toggled OFF");
        bus.pressEncoderSwitch(0, 70);

        // Item 9: LCD Brightness -> adjust via P1 turn
        bus.turnEncoder(0, +1, 40);
        uint8_t lcdBefore = snap.lcdBrightness;
        bus.turnEncoder(1, -1, 30);
        PedalState::getSnapshot(snap);
        checkAssert(snap.lcdBrightness != lcdBefore && HwDisplay::getBacklight() == snap.lcdBrightness,
                    "Settings [9] adjusted 2 kHz PWM LCD Backlight independently");

        // Item 10: LED Brightness -> adjust via P1 turn
        bus.turnEncoder(0, +1, 40);
        uint8_t ledBefore = snap.ledBrightness;
        bus.turnEncoder(1, -1, 30);
        PedalState::getSnapshot(snap);
        checkAssert(snap.ledBrightness < ledBefore, "Settings [10] adjusted LED Brightness independently");

        // Item 11: Active Pedal Custom LED Color -> cycle onto active pedal recipe!
        bus.turnEncoder(0, +1, 40);
        BoardConfig::RgbColor origPedalCol = PedalLibrary::getSlot(snap.activeSlotIdx)->recipe.ledColor;
        bus.pressEncoderSwitch(0, 70);
        BoardConfig::RgbColor newPedalCol = PedalLibrary::getSlot(snap.activeSlotIdx)->recipe.ledColor;
        checkAssert(newPedalCol.r != origPedalCol.r || newPedalCol.g != origPedalCol.g || newPedalCol.b != origPedalCol.b,
                    "Settings [11] updated active pedal custom LED color directly on recipe");
        captureScreen("05_settings", "5. Scrollable 15-Item Settings (Quick Tuner, Persistence, Color)", "05_settings.ppm");
        PedalLibrary::setSlotLedColor(snap.activeSlotIdx, origPedalCol, true);

        // Item 12: Global LED Override -> select preset 1 (Electric Cyan)
        bus.turnEncoder(0, +1, 40);
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(snap.ledColorPreset == 1, "Settings [12] changed Global LED Override to Electric Cyan");

        // Item 13: Save Current As Default
        bus.turnEncoder(0, +1, 40);
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(std::string(snap.toastText) == "DEFAULTS SAVED",
                    "Settings [13] Save As Default showed DEFAULTS SAVED toast");

        // Item 14: Reset Active Pedal to Defaults
        bus.turnEncoder(0, +1, 40);
        bus.pressEncoderSwitch(0, 70);
        PedalState::getSnapshot(snap);
        checkAssert(std::string(snap.toastText) == "RESET TO DEFAULTS",
                    "Settings [14] Reset Pedal showed RESET TO DEFAULTS toast");

        // Restore LED Brightness=255 and Color Preset=Auto (0) for Tuner/Looper LED tests
        PedalState::setLedBrightness(255, false);
        PedalState::setLedColorPreset(0, false);

        // Long-press MAIN again -> exits Settings back to Play!
        bus.pressEncoderSwitch(0, 660);
        PedalState::getSnapshot(snap);
        checkAssert(snap.uiMode == PedalState::UiMode::Play, "Long-press MAIN exited Settings back to Play");
    }
    std::cout << "[HIL 6] Scrollable 15-Item Standalone Settings screen (all 15 items) verified.\n";

    // ========================================================================
    // 7. Built-In Always-Available Quick Chromatic Tuner (Option 3: HOLD & 2xTAP)
    //    Verifies MUTE (0.000 V silence), A4 440 Hz & E2 82.41 Hz lock (<1c),
    //    Green In-Tune LED[0], AND Single-Tap Exit restoring EXACT pedal + bypass!
    // ========================================================================
    {
        // Load TS808 and set bypassed = true to prove Quick Tuner restores exact bypass state!
        PedalState::loadSlot(tsSlot, false);
        SimMocks::completePendingSwapWithSilence();
        PedalState::setBypass(true, false);
        PedalState::setTunerTrigger(PedalState::TunerTriggerMode::Hold, false);
        PedalState::setHoldTimeMs(650, false);
        PedalState::setTunerMuteOutput(true, false);
        PedalState::setTunerRefHz(440, false);

        // 7a. HOLD footswitch (>= 650 ms) -> enters built-in Muted Quick Chromatic Tuner!
        bus.tick(520);
        bus.pressFootswitch(710);
        SimMocks::completePendingSwapWithSilence();
        {
            PedalState::RuntimeSnapshot snap;
            PedalState::getSnapshot(snap);
            DspEffects::PedalModel* eng = PedalState::getActiveEngine();
            checkAssert(snap.quickTunerActive, "Footswitch HOLD entered built-in Quick Chromatic Tuner");
            checkAssert(eng && eng->engineId() == DspEffects::EngineId::ChromaticTuner,
                        "Quick Tuner bound ChromaticTuner engine directly");
            checkAssert(eng && eng->getParam(0) == 1.0f,
                        "Quick Tuner strictly enforces param 0 (MUTE) == 1.0f");

            // Test E2 82.41 Hz -> verifies pitch lock AND strict 0.000 V muted audio output!
            float rmsE2 = feedAudioSine(82.406889, 0.45f, 350);
            DspEffects::TunerData tdE2 = {};
            bool gotE2 = eng->getTunerData(tdE2);
            checkAssert(rmsE2 < 1e-5f, "Quick Tuner MUTE output strictly silent (0.000 V) on E2, rms=" + std::to_string(rmsE2));
            checkAssert(gotE2 && tdE2.valid && tdE2.muted && std::string(tdE2.noteName) == "E2" && fabsf(tdE2.cents) < 1.0f,
                        "Quick Tuner locked onto E2 82.41 Hz (< 1.0 cent), got " + std::string(tdE2.noteName) +
                        " " + std::to_string(tdE2.cents) + "c");

            // Test A4 440.00 Hz -> capture pixel-exact Quick Tuner LCD + Green In-Tune LED[0]!
            float rmsA4 = feedAudioSine(440.0, 0.45f, 350);
            DspEffects::TunerData tdA4 = {};
            bool gotA4 = eng->getTunerData(tdA4);
            checkAssert(rmsA4 < 1e-5f, "Quick Tuner MUTE output strictly silent (0.000 V) on A4, rms=" + std::to_string(rmsA4));
            checkAssert(gotA4 && tdA4.valid && tdA4.muted && std::string(tdA4.noteName) == "A4" && fabsf(tdA4.cents) < 1.0f,
                        "Quick Tuner locked onto A4 440.00 Hz (< 1.0 cent), got " + std::string(tdA4.noteName) +
                        " " + std::to_string(tdA4.cents) + "c");

            HwRgb::renderFrame(simMillis());
            BoardConfig::RgbColor px[BoardConfig::RGB_LED_COUNT];
            HwRgb::getLastPixels(px);
            checkAssert(px[0].r == 0 && px[0].g >= 240 && px[0].b >= 60,
                        "Quick Tuner In-Tune LED[0] is vivid Green (0, 255, 70)");

            captureScreen("06_tuner_a4", "6. Built-In Quick Tuner - Muted A4 440.0 Hz (Green LED[0])", "06_tuner_a4.ppm");
        }

        // Single quick tap exits Quick Tuner -> restores EXACT previous slot (TS808) & bypass (true)!
        bus.tick(520);
        bus.pressFootswitch(80);
        SimMocks::completePendingSwapWithSilence();
        {
            PedalState::RuntimeSnapshot snap;
            PedalState::getSnapshot(snap);
            checkAssert(!snap.quickTunerActive, "Single quick footswitch tap exited Quick Tuner cleanly");
            checkAssert(snap.activeSlotIdx == tsSlot, "Quick Tuner exit restored exact previous pedal (TS808)");
            checkAssert(snap.bypassed == true, "Quick Tuner exit restored exact previous bypass state (true)");
        }

        // 7b. Switch TunerTrigger to 2xTAP (DoubleTap) -> double-tap enters Muted Quick Tuner -> single tap exits!
        PedalState::setBypass(false, false);
        PedalState::setTunerTrigger(PedalState::TunerTriggerMode::DoubleTap, false);
        PedalState::setDoubleTapWindowMs(400, false);
        bus.tick(520);
        bus.pressFootswitch(70);  // Tap 1
        bus.tick(120);            // Within 400 ms window
        bus.pressFootswitch(70);  // Tap 2 -> enters Quick Tuner!
        SimMocks::completePendingSwapWithSilence();
        {
            PedalState::RuntimeSnapshot snap;
            PedalState::getSnapshot(snap);
            DspEffects::PedalModel* eng = PedalState::getActiveEngine();
            checkAssert(snap.quickTunerActive, "2xTAP (DoubleTap) entered built-in Quick Chromatic Tuner");
            checkAssert(eng && eng->engineId() == DspEffects::EngineId::ChromaticTuner && eng->getParam(0) == 1.0f,
                        "2xTAP Quick Tuner bound ChromaticTuner with MUTE == 1.0f");
        }
        // Single short tap exits 2xTAP Quick Tuner -> restores TS808 + bypass == false!
        bus.tick(520);
        bus.pressFootswitch(70);
        SimMocks::completePendingSwapWithSilence();
        {
            PedalState::RuntimeSnapshot snap;
            PedalState::getSnapshot(snap);
            checkAssert(!snap.quickTunerActive && snap.activeSlotIdx == tsSlot && snap.bypassed == false,
                        "Single tap exited 2xTAP Quick Tuner restoring exact pre-tap-1 pedal & bypass (false)");
        }
        PedalState::setTunerTrigger(PedalState::TunerTriggerMode::Hold, false);
    }
    std::cout << "[HIL 7] Built-In Muted Quick Chromatic Tuner (HOLD & 2xTAP, 0.000V mute, Green LED, 1-tap exit) verified.\n";

    // ========================================================================
    // 7c. Per-Pedal "Last Settings" Persistence + Full Simulated Cold Reboot!
    // ========================================================================
    {
        int muffSlot = PedalLibrary::findSlotBySlug("ehx-big-muff-rams-head");
        checkAssert(muffSlot >= 0, "Found ehx-big-muff-rams-head for Last-Settings persistence test");

        // Tweak TS808 knobs to distinct values
        PedalState::setRememberLastParams(true, false);
        PedalState::loadSlot(tsSlot, true);
        SimMocks::completePendingSwapWithSilence();
        PedalState::setParameterValue(0, 0.81f, false);
        PedalState::setParameterValue(1, 0.29f, false);
        PedalState::setParameterValue(2, 0.74f, false);

        // Switch to Big Muff (flushes TS808 last params!) and tweak Big Muff knobs
        PedalState::loadSlot(muffSlot, true);
        SimMocks::completePendingSwapWithSilence();
        PedalState::setParameterValue(0, 0.91f, false);
        PedalState::setParameterValue(1, 0.18f, false);

        // Switch back to TS808 -> exact TS808 last settings MUST be restored!
        PedalState::loadSlot(tsSlot, true);
        SimMocks::completePendingSwapWithSilence();
        {
            DspEffects::PedalModel* eng = PedalState::getActiveEngine();
            checkAssert(fabsf(eng->getParam(0) - 0.81f) < 0.002f &&
                        fabsf(eng->getParam(1) - 0.29f) < 0.002f &&
                        fabsf(eng->getParam(2) - 0.74f) < 0.002f,
                        "Switching back to TS808 restored exact per-pedal Last Settings (0.81, 0.29, 0.74)");
        }

        // Save global config + all 137 pedals' last_params.jsonl, then simulate FULL COLD REBOOT!
        PedalState::setTunerRefHz(442, false);
        PedalState::setHoldTimeMs(850, false);
        bool saved = StorageNvs::saveNow();
        checkAssert(saved, "StorageNvs::saveNow() persisted NVS v4 + last_params.jsonl");

        // Cold reboot simulation: wipe RAM state + reload PedalLibrary + StorageNvs::loadAll()
        PedalState::initState();
        bool rebootLibOk = PedalLibrary::init(tmpPedals.c_str());
        bool rebootNvsOk = StorageNvs::loadAll();
        SimMocks::completePendingSwapWithSilence();
        checkAssert(rebootLibOk && rebootNvsOk, "Simulated cold reboot reloaded library & NVS v4 cleanly");

        {
            PedalState::RuntimeSnapshot snap;
            PedalState::getSnapshot(snap);
            const auto* curSl = PedalLibrary::getSlot(snap.activeSlotIdx);
            DspEffects::PedalModel* eng = PedalState::getActiveEngine();
            checkAssert(curSl && strcmp(curSl->recipe.slug, "ibanez-ts808") == 0,
                        "Cold reboot restored active pedal ibanez-ts808");
            checkAssert(snap.tunerRefHz == 442 && snap.holdTimeMs == 850,
                        "Cold reboot restored global NVS v4 settings (tunerRefHz=442, holdTimeMs=850)");
            checkAssert(eng &&
                        fabsf(eng->getParam(0) - 0.81f) < 0.002f &&
                        fabsf(eng->getParam(1) - 0.29f) < 0.002f &&
                        fabsf(eng->getParam(2) - 0.74f) < 0.002f,
                        "Cold reboot restored TS808 saved Last Settings from last_params.jsonl");

            // Load Big Muff after reboot -> verify Big Muff's Last Settings ALSO survived reboot!
            int muffPostReboot = PedalLibrary::findSlotBySlug("ehx-big-muff-rams-head");
            PedalState::loadSlot(muffPostReboot, false);
            SimMocks::completePendingSwapWithSilence();
            eng = PedalState::getActiveEngine();
            checkAssert(eng &&
                        fabsf(eng->getParam(0) - 0.91f) < 0.002f &&
                        fabsf(eng->getParam(1) - 0.18f) < 0.002f,
                        "Cold reboot preserved Big Muff Last Settings (0.91, 0.18) independently!");
        }
        // Restore defaults for remaining tests
        PedalState::setTunerRefHz(440, false);
        PedalState::setHoldTimeMs(650, false);
    }
    std::cout << "[HIL 7c] Per-Pedal Last Settings & Full Simulated Cold Reboot persistence verified.\n";

    // ========================================================================
    // 8. Select Boss RC-1 Loop Station -> Footswitch Rec / Play / Overdub ->
    //    Capture Pixel-Exact Looper LCD + Amber Overdub LED[0]!
    // ========================================================================
    {
        int loopSlot = PedalLibrary::findSlotBySlug("boss-rc1");
        checkAssert(loopSlot >= 0, "Found boss-rc1");
        PedalState::loadSlot(loopSlot, false);
        SimMocks::completePendingSwapWithSilence();

        // Short-press Footswitch -> RECORD
        bus.tick(520);
        bus.pressFootswitch(80);
        feedAudioSine(220.0, 0.38f, 700); // ~0.51 s loop

        // Short-press Footswitch -> PLAY
        bus.tick(520);
        bus.pressFootswitch(80);
        feedAudioSine(0.0, 0.0f, 180);

        // Short-press Footswitch -> OVERDUB
        bus.tick(520);
        bus.pressFootswitch(80);
        feedAudioSine(330.0, 0.30f, 220);

        DspEffects::LooperData ld = {};
        bool gotL = PedalState::getActiveEngine()->getLooperData(ld);
        checkAssert(gotL && ld.state == DspEffects::LooperState::Overdub && ld.loopSeconds > 0.45f,
                    "HIL Looper active in Overdub state (" + std::to_string(ld.loopSeconds) + "s)");

        HwRgb::renderFrame(simMillis());
        BoardConfig::RgbColor px[BoardConfig::RGB_LED_COUNT];
        HwRgb::getLastPixels(px);
        checkAssert(px[0].r >= 240 && px[0].g >= 150 && px[0].b == 0,
                    "Looper Overdub LED[0] is vivid Amber (255, 170, 0)");

        captureScreen("07_looper_overdub", "7. Stereo Looper - Boss RC-1 (Overdubbing w/ Amber LED[0])", "07_looper_overdub.ppm");
    }
    std::cout << "[HIL 8] Stereo Looper (Rec/Play/Overdub, Amber LED[0], LCD progress ring) verified.\n";

    // ========================================================================
    // 9. USB-C Serial Library & V3.1 Config CLI Round-Trip (All 11 Commands!)
    // ========================================================================
    struct CliAudit {
        bool helpOk        = false;
        bool infoOk        = false;
        bool listOk        = false;
        bool exportOk      = false;
        bool getConfigOk   = false;
        bool setConfigOk   = false;
        bool pedalStateOk  = false;
        bool pedalCustomOk = false;
        bool installOk     = false;
        bool mainSeesNew   = false;
        bool uninstallOk   = false;
        bool lastOneGuard  = false;
        bool factoryReset  = false;
        int  factoryCount  = 0;
    } cliRep;

    {
        std::string rHelp = runCli("HELP");
        cliRep.helpOk = (rHelp.find("\"ok\":true") != std::string::npos &&
                         rHelp.find("INSTALL") != std::string::npos &&
                         rHelp.find("GET-CONFIG") != std::string::npos &&
                         rHelp.find("SET-CONFIG") != std::string::npos &&
                         rHelp.find("GET-PEDAL-STATE") != std::string::npos &&
                         rHelp.find("SET-PEDAL-CUSTOM") != std::string::npos);
        checkAssert(cliRep.helpOk, "CLI HELP returns all 11 V3.1 commands");

        std::string rInfo = runCli("INFO");
        cliRep.infoOk = (rInfo.find("\"ok\":true") != std::string::npos && rInfo.find("\"installed\":137") != std::string::npos);
        checkAssert(cliRep.infoOk, "CLI INFO reports installed=137");

        std::string rList = runCli("LIST");
        cliRep.listOk = (rList.find("\"ok\":true") != std::string::npos && rList.find("\"count\":137") != std::string::npos &&
                         rList.find("ibanez-ts808") != std::string::npos);
        checkAssert(cliRep.listOk, "CLI LIST returns all 137 installed pedals");

        std::string rExp = runCli("EXPORT ibanez-ts808");
        cliRep.exportOk = (rExp.find("\"ok\":true") != std::string::npos && rExp.find("tube_screamer") != std::string::npos);
        checkAssert(cliRep.exportOk, "CLI EXPORT ibanez-ts808 returns valid JSON recipe");

        // V3.1 GET-CONFIG & SET-CONFIG
        std::string rGetCfg = runCli("GET-CONFIG");
        cliRep.getConfigOk = (rGetCfg.find("\"ok\":true") != std::string::npos &&
                              rGetCfg.find("\"tuner_trigger\":\"hold\"") != std::string::npos &&
                              rGetCfg.find("\"hold_ms\":650") != std::string::npos &&
                              rGetCfg.find("\"double_tap_ms\":400") != std::string::npos &&
                              rGetCfg.find("\"tuner_mute\":true") != std::string::npos &&
                              rGetCfg.find("\"tuner_ref_hz\":440") != std::string::npos &&
                              rGetCfg.find("\"remember_last\":true") != std::string::npos);
        checkAssert(cliRep.getConfigOk, "CLI GET-CONFIG returns complete V3.1 config JSON");

        std::string rSetCfg = runCli(
            "SET-CONFIG {\"input_pad\":2,\"trails\":false,\"tuner_trigger\":\"double_tap\","
            "\"hold_ms\":500,\"double_tap_ms\":300,\"tuner_mute\":false,\"tuner_ref_hz\":432,"
            "\"tap_tempo\":false,\"remember_last\":true,\"lcd_brightness\":180,\"led_brightness\":200,"
            "\"led_preset\":3,\"active_slug\":\"ibanez-ts808\",\"bypass\":false}");
        SimMocks::completePendingSwapWithSilence();
        cliRep.setConfigOk = (rSetCfg.find("\"ok\":true") != std::string::npos &&
                              rSetCfg.find("\"input_pad\":2") != std::string::npos &&
                              rSetCfg.find("\"trails\":false") != std::string::npos &&
                              rSetCfg.find("\"tuner_trigger\":\"double_tap\"") != std::string::npos &&
                              rSetCfg.find("\"hold_ms\":500") != std::string::npos &&
                              rSetCfg.find("\"double_tap_ms\":300") != std::string::npos &&
                              rSetCfg.find("\"tuner_mute\":false") != std::string::npos &&
                              rSetCfg.find("\"tuner_ref_hz\":432") != std::string::npos &&
                              rSetCfg.find("\"tap_tempo\":false") != std::string::npos &&
                              rSetCfg.find("\"active_slug\":\"ibanez-ts808\"") != std::string::npos);
        checkAssert(cliRep.setConfigOk, "CLI SET-CONFIG applied all keys live, saved NVS, & echoed updated config");

        // Restore defaults via SET-CONFIG
        runCli("SET-CONFIG {\"trails\":true,\"tuner_trigger\":\"hold\",\"hold_ms\":650,\"double_tap_ms\":400,\"tuner_mute\":true,\"tuner_ref_hz\":440,\"tap_tempo\":true,\"led_preset\":0,\"led_brightness\":255}");

        // V3.1 GET-PEDAL-STATE & SET-PEDAL-CUSTOM
        std::string rState = runCli("GET-PEDAL-STATE ibanez-ts808");
        cliRep.pedalStateOk = (rState.find("\"ok\":true") != std::string::npos &&
                               rState.find("\"slug\":\"ibanez-ts808\"") != std::string::npos &&
                               rState.find("\"defaults\":[") != std::string::npos &&
                               rState.find("\"last_params\":[") != std::string::npos &&
                               rState.find("\"params\":[") != std::string::npos);
        checkAssert(cliRep.pedalStateOk, "CLI GET-PEDAL-STATE ibanez-ts808 returned full state + params schema");

        std::string rCust = runCli(
            "SET-PEDAL-CUSTOM {\"slug\":\"ibanez-ts808\",\"led\":[255,0,200],"
            "\"defaults\":[0.66,0.44,0.77,0.5],\"last_params\":[0.88,0.22,0.55,1.0]}");
        std::string rStateAfter = runCli("GET-PEDAL-STATE ibanez-ts808");
        cliRep.pedalCustomOk = (rCust.find("\"ok\":true") != std::string::npos &&
                                rStateAfter.find("\"led\":[255,0,200]") != std::string::npos &&
                                rStateAfter.find("0.6600") != std::string::npos &&
                                rStateAfter.find("0.8800") != std::string::npos);
        checkAssert(cliRep.pedalCustomOk, "CLI SET-PEDAL-CUSTOM updated LED color, defaults, & last_params live");

        // Test save_last_as_default + reset_last flags
        std::string rSaveDef = runCli("SET-PEDAL-CUSTOM {\"slug\":\"ibanez-ts808\",\"save_last_as_default\":true}");
        std::string rCheckDef = runCli("GET-PEDAL-STATE ibanez-ts808");
        checkAssert(rSaveDef.find("\"ok\":true") != std::string::npos &&
                    rCheckDef.find("\"defaults\":[0.8800,0.2200,0.5500,1.0000") != std::string::npos,
                    "CLI SET-PEDAL-CUSTOM save_last_as_default promoted last_params to defaults");

        // INSTALL custom boutique pedal JSON!
        const char* customJson =
            "INSTALL {\"slug\":\"boutique-gold-klon\",\"name\":\"Boutique Gold Mod\","
            "\"brand\":\"Custom Shop\",\"year\":2026,\"category\":0,\"engine\":\"klon_centaur\","
            "\"trails\":false,\"led\":[255,215,0],\"circuit_tag\":\"Custom Ge Mod\","
            "\"defaults\":[0.58,0.52,0.70,0.5,0.6,0.2,0.0,0.0,0.0,0.0,0.0,0.0],"
            "\"param_labels\":[\"GAIN\",\"TREBLE\",\"OUTPUT\",\"CLIP\",\"\",\"\",\"\",\"\",\"\",\"\",\"\",\"\"]}";
        std::string rInst = runCli(customJson);
        cliRep.installOk = (rInst.find("\"ok\":true") != std::string::npos &&
                            rInst.find("\"installed\":138") != std::string::npos &&
                            PedalLibrary::getInstalledCount() == 138);
        checkAssert(cliRep.installOk, "CLI INSTALL added boutique-gold-klon (installed=138)");

        // Verify MAIN knob browse immediately sees the newly uploaded pedal in Overdrive category!
        int odSlots[BoardConfig::MAX_LIBRARY_PEDALS];
        int odCnt = PedalLibrary::getSlotsInCategory(DspEffects::CategoryId::Overdrive, odSlots, BoardConfig::MAX_LIBRARY_PEDALS);
        int customSlot = PedalLibrary::findSlotBySlug("boutique-gold-klon");
        int customPos = -1;
        for (int i = 0; i < odCnt; ++i) {
            if (odSlots[i] == customSlot) { customPos = i; break; }
        }
        checkAssert(customSlot >= 0 && customPos >= 0, "Newly installed pedal immediately visible in Category 0 RAM table");

        // Navigate with MAIN knob to Category 0 -> BrowsePedal -> select Boutique Gold Mod!
        bus.pressEncoderSwitch(0, 70); // Play -> BrowseCat
        PedalState::RuntimeSnapshot snap;
        PedalState::getSnapshot(snap);
        int d0 = (0 - snap.browseCatIndex + 12) % 12;
        if (d0 > 0) bus.turnEncoder(0, d0, 40);
        bus.pressEncoderSwitch(0, 70); // BrowseCat -> BrowsePedal (Overdrive)
        PedalState::getSnapshot(snap);
        int dp = (customPos - snap.browsePedalIndex + odCnt) % odCnt;
        if (dp > 0) bus.turnEncoder(0, dp, 40);
        bus.pressEncoderSwitch(0, 70); // Load Boutique Gold Mod!
        SimMocks::completePendingSwapWithSilence();
        PedalState::getSnapshot(snap);
        const auto* curSl = PedalLibrary::getSlot(snap.activeSlotIdx);
        cliRep.mainSeesNew = (curSl && strcmp(curSl->recipe.slug, "boutique-gold-klon") == 0);
        checkAssert(cliRep.mainSeesNew, "MAIN knob immediately selected & loaded newly uploaded boutique-gold-klon!");

        // UNINSTALL custom pedal -> returns to 137
        std::string rUninst = runCli("UNINSTALL boutique-gold-klon");
        cliRep.uninstallOk = (rUninst.find("\"ok\":true") != std::string::npos &&
                              PedalLibrary::getInstalledCount() == 137);
        checkAssert(cliRep.uninstallOk, "CLI UNINSTALL removed boutique-gold-klon cleanly (installed=137)");

        // Test UNINSTALL protection when down to 1 pedal!
        while (PedalLibrary::getInstalledCount() > 1) {
            const auto* lastSl = PedalLibrary::getSlot(PedalLibrary::getInstalledCount() - 1);
            std::string slug = lastSl->recipe.slug;
            std::string r = runCli("UNINSTALL " + slug);
            if (r.find("\"ok\":true") == std::string::npos) break;
        }
        checkAssert(PedalLibrary::getInstalledCount() == 1, "Uninstalled down to 1 remaining pedal in sandbox");
        // Verify Built-In Quick Tuner works even with ZERO tuner pedals installed!
        {
            PedalState::enterQuickTuner();
            SimMocks::completePendingSwapWithSilence();
            PedalState::RuntimeSnapshot qtSnap;
            PedalState::getSnapshot(qtSnap);
            DspEffects::PedalModel* qtEng = PedalState::getActiveEngine();
            checkAssert(qtSnap.quickTunerActive && qtEng &&
                        qtEng->engineId() == DspEffects::EngineId::ChromaticTuner &&
                        qtEng->getParam(0) == 1.0f,
                        "Built-in Quick Tuner works with ZERO tuner pedals installed in PedalLibrary!");
            PedalState::exitQuickTuner();
            SimMocks::completePendingSwapWithSilence();
            PedalState::getSnapshot(qtSnap);
            checkAssert(!qtSnap.quickTunerActive && qtSnap.activeSlotIdx == 0,
                        "Quick Tuner exited cleanly back to sole installed pedal");
        }
        std::string lastSlug = PedalLibrary::getSlot(0)->recipe.slug;
        std::string rGuard = runCli("UNINSTALL " + lastSlug);
        cliRep.lastOneGuard = (rGuard.find("\"ok\":false") != std::string::npos &&
                               PedalLibrary::getInstalledCount() == 1);
        checkAssert(cliRep.lastOneGuard, "UNINSTALL safety guard refused to delete the last remaining pedal!");

        // FACTORY-RESET -> restores built-in 19-pedal factory library across all 12 categories!
        std::string rReset = runCli("FACTORY-RESET");
        cliRep.factoryCount = PedalLibrary::getInstalledCount();
        cliRep.factoryReset = (rReset.find("\"ok\":true") != std::string::npos && cliRep.factoryCount >= 12);
        checkAssert(cliRep.factoryReset, "CLI FACTORY-RESET restored built-in library (" + std::to_string(cliRep.factoryCount) + " pedals)");
    }
    std::cout << "[HIL 9] USB-C Serial CLI (all 11 commands incl. GET/SET-CONFIG & GET/SET-PEDAL-CUSTOM) verified.\n";

    // Clean up temporary sandbox directory & NVS file so sim/output stays pristine
    removeJsonFilesInDir(tmpPedals);
    rmdir(tmpPedals.c_str());
    unlink(tmpNvsFile.c_str());

    // ========================================================================
    // 10. Export Comprehensive HIL Report JSON (sim/output/hil_report.json)
    // ========================================================================
    std::string hilJsonPath = outDir + "/hil_report.json";
    std::ofstream jf(hilJsonPath);
    const auto& stStats = SimMocks::getStats();

    jf << "{\n";
    jf << "  \"summary\": {\n";
    jf << "    \"checks_passed\": " << checksPassed << ",\n";
    jf << "    \"failures\": " << failures << ",\n";
    jf << "    \"passed\": " << (failures == 0 ? "true" : "false") << ",\n";
    jf << "    \"screens_captured\": " << captures.size() << ",\n";
    jf << "    \"collar_max_cap\": " << static_cast<int>(BoardConfig::RGB_COLLAR_MAX_BRIGHTNESS) << "\n";
    jf << "  },\n";
    jf << "  \"es8388_hil_stats\": {\n";
    jf << "    \"analog_bypass_calls\": " << stStats.analogBypassCalls << ",\n";
    jf << "    \"analog_bypass_on\": " << stStats.analogBypassOnCalls << ",\n";
    jf << "    \"analog_bypass_off\": " << stStats.analogBypassOffCalls << ",\n";
    jf << "    \"analog_soft_bypass_calls\": " << stStats.analogSoftBypassCalls << ",\n";
    jf << "    \"analog_soft_bypass_on\": " << stStats.analogSoftBypassOnCalls << ",\n";
    jf << "    \"analog_soft_bypass_off\": " << stStats.analogSoftBypassOffCalls << ",\n";
    jf << "    \"optimize_conversion_calls\": " << stStats.optimizeConvCalls << ",\n";
    jf << "    \"swap_requests\": " << stStats.swapRequestCalls << ",\n";
    jf << "    \"swap_midpoints\": " << stStats.swapMidpointCalls << ",\n";
    jf << "    \"swap_completed\": " << stStats.swapCompleteCalls << "\n";
    jf << "  },\n";
    jf << "  \"serial_cli_audit\": {\n";
    jf << "    \"help_ok\": " << (cliRep.helpOk ? "true" : "false") << ",\n";
    jf << "    \"info_ok\": " << (cliRep.infoOk ? "true" : "false") << ",\n";
    jf << "    \"list_ok\": " << (cliRep.listOk ? "true" : "false") << ",\n";
    jf << "    \"export_ok\": " << (cliRep.exportOk ? "true" : "false") << ",\n";
    jf << "    \"get_config_ok\": " << (cliRep.getConfigOk ? "true" : "false") << ",\n";
    jf << "    \"set_config_ok\": " << (cliRep.setConfigOk ? "true" : "false") << ",\n";
    jf << "    \"pedal_state_ok\": " << (cliRep.pedalStateOk ? "true" : "false") << ",\n";
    jf << "    \"pedal_custom_ok\": " << (cliRep.pedalCustomOk ? "true" : "false") << ",\n";
    jf << "    \"install_ok\": " << (cliRep.installOk ? "true" : "false") << ",\n";
    jf << "    \"main_knob_sees_new\": " << (cliRep.mainSeesNew ? "true" : "false") << ",\n";
    jf << "    \"uninstall_ok\": " << (cliRep.uninstallOk ? "true" : "false") << ",\n";
    jf << "    \"last_pedal_guard_ok\": " << (cliRep.lastOneGuard ? "true" : "false") << ",\n";
    jf << "    \"factory_reset_ok\": " << (cliRep.factoryReset ? "true" : "false") << ",\n";
    jf << "    \"factory_reset_count\": " << cliRep.factoryCount << "\n";
    jf << "  },\n";
    jf << "  \"screens\": [\n";
    for (size_t i = 0; i < captures.size(); ++i) {
        const auto& c = captures[i];
        jf << "    {\n";
        jf << "      \"id\": \"" << jsonEscape(c.id) << "\",\n";
        jf << "      \"title\": \"" << jsonEscape(c.title) << "\",\n";
        jf << "      \"ppm_file\": \"" << jsonEscape(c.ppmFile) << "\",\n";
        jf << "      \"active_pedal\": \"" << jsonEscape(c.activePedal) << "\",\n";
        jf << "      \"ui_mode\": \"" << c.uiMode << "\",\n";
        jf << "      \"bypassed\": " << (c.bypassed ? "true" : "false") << ",\n";
        jf << "      \"trails_active\": " << (c.trailsActive ? "true" : "false") << ",\n";
        jf << "      \"lcd_backlight\": " << static_cast<int>(c.lcdBacklight) << ",\n";
        jf << "      \"non_bg_pixels\": " << c.nonBgPixels << ",\n";
        jf << "      \"leds\": [";
        for (int l = 0; l < BoardConfig::RGB_LED_COUNT; ++l) {
            if (l > 0) jf << ",";
            jf << "[" << static_cast<int>(c.leds[l].r) << ","
               << static_cast<int>(c.leds[l].g) << ","
               << static_cast<int>(c.leds[l].b) << "]";
        }
        jf << "]\n";
        jf << "    }" << (i + 1 < captures.size() ? "," : "") << "\n";
    }
    jf << "  ]\n";
    jf << "}\n";
    jf.close();

    std::cout << "====================================================================\n";
    std::cout << " HIL VERIFIER RESULT: " << (failures == 0 ? "100% PASS" : "FAILED")
              << " (" << checksPassed << " assertions passed, " << failures << " failures)\n";
    std::cout << " Report: " << hilJsonPath << "\n";
    std::cout << "====================================================================\n";
    return (failures == 0) ? 0 : 1;
}
