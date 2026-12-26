#include "sim_mocks.h"

#include <atomic>
#include <math.h>
#include <stdio.h>
#include <string.h>

namespace {

constexpr int   kCrossfadeLen = BoardConfig::CROSSFADE_SAMPLES; // 662 samples (~15 ms @ 44.1 kHz)
constexpr float kPi           = 3.14159265358979323846f;

enum class SwapPhase : uint8_t {
    Idle    = 0,
    FadeOut = 1,
    FadeIn  = 2
};

struct SwapRequest {
    effectModule* mod        = nullptr;
    void (*onMidpoint)(void*) = nullptr;
    void*         ctx        = nullptr;
};

uint32_t s_simClockMs     = 0;
bool     s_codecReady     = false;
bool     s_altBatch       = false;
int      s_outVol         = 80;
int      s_inGain         = 0;
int      s_optimizedRange = 1;
float    s_cpuUsage       = 0.125f;
int      s_audioFps       = 1378; // 44100 / 32
float    s_inPeak         = 0.0f;
float    s_outPeak        = 0.0f;

effectModule*     s_activeModule = nullptr;
SwapRequest       s_pendingReq   = {};
std::atomic<bool> s_hasPendingSwap{false};
SwapPhase         s_swapPhase    = SwapPhase::Idle;
int               s_swapPos      = 0;
SwapRequest       s_staged       = {};

std::vector<SimMocks::HilTraceEvent> s_trace;
SimMocks::HilStats                   s_stats = {};

void recordEvent(SimMocks::TraceKind kind, bool bVal, int iVal, const std::string& detail)
{
    s_trace.push_back({ s_simClockMs, kind, bVal, iVal, detail });
}

} // namespace

// ============================================================================
// platform_compat.h host clock symbols
// ============================================================================
uint32_t simMillis()
{
    return s_simClockMs;
}

void simAdvanceMillis(uint32_t dtMs)
{
    s_simClockMs += dtMs;
}

// ============================================================================
// blackstomp.h host audio engine & ES8388 mock implementation
// ============================================================================
bool blackstompSetup(effectModule* initialModule)
{
    s_codecReady   = true;
    s_altBatch     = false;
    s_activeModule = initialModule;
    s_swapPhase    = SwapPhase::Idle;
    s_swapPos      = 0;
    s_staged       = {};
    s_pendingReq   = {};
    s_hasPendingSwap.store(false, std::memory_order_release);

    if (s_activeModule) {
        s_activeModule->init();
    }
    recordEvent(SimMocks::TraceKind::Setup, true, s_optimizedRange,
                (initialModule && initialModule->name) ? initialModule->name : "none");
    return true;
}

void blackstompSwapModule(effectModule* nextModule, void (*onMidpointSwap)(void*), void* ctx)
{
    if (!nextModule) return;
    s_pendingReq.mod        = nextModule;
    s_pendingReq.onMidpoint = onMidpointSwap;
    s_pendingReq.ctx        = ctx;
    s_hasPendingSwap.store(true, std::memory_order_release);

    s_stats.swapRequestCalls++;
    recordEvent(SimMocks::TraceKind::SwapRequested, true, s_stats.swapRequestCalls,
                nextModule->name ? nextModule->name : "unnamed");
}

void setOutVol(int vol)
{
    if (vol < 0) vol = 0;
    if (vol > 100) vol = 100;
    s_outVol = vol;
}

int getOutVol()
{
    return s_outVol;
}

void setInGain(int gain)
{
    if (gain < 0) gain = 0;
    if (gain > 8) gain = 8;
    s_inGain = gain;
}

int getInGain()
{
    return s_inGain;
}

void optimizeConversion(int range)
{
    if (range < 0) range = 0;
    if (range > 4) range = 4;
    s_optimizedRange = range;
    s_stats.optimizeConvCalls++;
    char buf[32];
    snprintf(buf, sizeof(buf), "range=%d", range);
    recordEvent(SimMocks::TraceKind::OptimizeConversion, true, range, buf);
}

int getOptimizedRange()
{
    return s_optimizedRange;
}

bool analogBypass(bool bypass, BYPASS_MODE bm)
{
    s_stats.analogBypassCalls++;
    if (bypass) s_stats.analogBypassOnCalls++;
    else        s_stats.analogBypassOffCalls++;
    s_stats.lastHardBypassState = bypass;
    s_stats.lastBypassWasSoft   = false;
    s_stats.lastBypassMode      = static_cast<int>(bm);

    char buf[48];
    snprintf(buf, sizeof(buf), "hard_bypass=%s mode=%d", bypass ? "ON" : "OFF", static_cast<int>(bm));
    recordEvent(SimMocks::TraceKind::AnalogBypass, bypass, static_cast<int>(bm), buf);
    return true;
}

bool analogSoftBypass(bool bypass, BYPASS_MODE bm)
{
    s_stats.analogSoftBypassCalls++;
    if (bypass) s_stats.analogSoftBypassOnCalls++;
    else        s_stats.analogSoftBypassOffCalls++;
    s_stats.lastSoftBypassState = bypass;
    s_stats.lastBypassWasSoft   = true;
    s_stats.lastBypassMode      = static_cast<int>(bm);

    char buf[48];
    snprintf(buf, sizeof(buf), "soft_trails_bypass=%s mode=%d", bypass ? "ON" : "OFF", static_cast<int>(bm));
    recordEvent(SimMocks::TraceKind::AnalogSoftBypass, bypass, static_cast<int>(bm), buf);
    return true;
}

int getTotalCpuTicks()
{
    return 174149; // 240 MHz / (44100/32)
}

int getUsedCpuTicks()
{
    return static_cast<int>(static_cast<float>(getTotalCpuTicks()) * (s_cpuUsage * 0.01f));
}

float getCpuUsage()
{
    return s_cpuUsage;
}

int getAudioFps()
{
    return s_audioFps;
}

float getInputPeak()
{
    return s_inPeak;
}

float getOutputPeak()
{
    return s_outPeak;
}

bool isCodecReady()
{
    return s_codecReady;
}

bool isAltEs8388Batch()
{
    return s_altBatch;
}

// ============================================================================
// SimMocks Control & Real 15 ms Cosine Crossfade Audio Engine
// ============================================================================
namespace SimMocks {

void resetClock(uint32_t startMs)
{
    s_simClockMs = startMs;
}

void setClockMs(uint32_t ms)
{
    s_simClockMs = ms;
}

void resetAll()
{
    s_simClockMs     = 0;
    s_codecReady     = false;
    s_altBatch       = false;
    s_outVol         = 80;
    s_inGain         = 0;
    s_optimizedRange = 1;
    s_cpuUsage       = 0.125f;
    s_audioFps       = 1378;
    s_inPeak         = 0.0f;
    s_outPeak        = 0.0f;
    s_activeModule   = nullptr;
    s_pendingReq     = {};
    s_hasPendingSwap.store(false, std::memory_order_release);
    s_swapPhase      = SwapPhase::Idle;
    s_swapPos        = 0;
    s_staged         = {};
    s_trace.clear();
    s_stats          = {};
}

void processAudioBlock(const float* inLeft, const float* inRight,
                       float* outLeft, float* outRight, int sampleCount)
{
    if (sampleCount <= 0) return;

    // 1. Latch pending crossfade swap identically to firmware/lib/blackstomp/src/blackstomp.cpp
    if (s_swapPhase == SwapPhase::Idle && s_hasPendingSwap.exchange(false, std::memory_order_acq_rel)) {
        s_staged = s_pendingReq;
        if (s_staged.mod != nullptr) {
            s_swapPhase = SwapPhase::FadeOut;
            s_swapPos   = 0;
        }
    }

    // Mutable copies (effectModule::process takes non-const float*)
    static constexpr int kMaxStack = 256;
    float stackInL[kMaxStack];
    float stackInR[kMaxStack];
    std::vector<float> heapInL, heapInR;
    float* pInL = stackInL;
    float* pInR = stackInR;
    if (sampleCount > kMaxStack) {
        heapInL.resize(static_cast<size_t>(sampleCount));
        heapInR.resize(static_cast<size_t>(sampleCount));
        pInL = heapInL.data();
        pInR = heapInR.data();
    }

    float blockInPeak = 0.0f;
    for (int k = 0; k < sampleCount; k++) {
        pInL[k] = inLeft ? inLeft[k] : 0.0f;
        pInR[k] = inRight ? inRight[k] : pInL[k];
        float aL = fabsf(pInL[k]);
        if (aL > blockInPeak) blockInPeak = aL;
    }

    // 2. Run active DSP effect module
    if (s_activeModule) {
        s_activeModule->process(pInL, pInR, outLeft, outRight, sampleCount);
    } else {
        for (int k = 0; k < sampleCount; k++) {
            outLeft[k]  = pInL[k];
            outRight[k] = pInR[k];
        }
    }

    // 3. Apply EXACT 15 ms cosine crossfade envelope + midpoint deInit/callback/init
    if (s_swapPhase != SwapPhase::Idle) {
        for (int k = 0; k < sampleCount; k++) {
            float gain = 1.0f;
            if (s_swapPhase == SwapPhase::FadeOut) {
                float t = static_cast<float>(s_swapPos) / static_cast<float>(kCrossfadeLen);
                gain = 0.5f * (1.0f + cosf(kPi * t));
                s_swapPos++;
                if (s_swapPos >= kCrossfadeLen) {
                    if (s_activeModule && s_activeModule != s_staged.mod) {
                        s_activeModule->deInit();
                    }
                    if (s_staged.onMidpoint) {
                        s_staged.onMidpoint(s_staged.ctx);
                    }
                    s_activeModule = s_staged.mod;
                    if (s_activeModule) {
                        s_activeModule->init();
                    }
                    s_stats.swapMidpointCalls++;
                    recordEvent(TraceKind::SwapMidpointExecuted, true, s_stats.swapMidpointCalls,
                                (s_activeModule && s_activeModule->name) ? s_activeModule->name : "none");
                    s_staged    = {};
                    s_swapPhase = SwapPhase::FadeIn;
                    s_swapPos   = 0;
                    // For any remaining samples in this block after midpoint, re-process with new module
                    // OR multiply current sample by 0 (gain is already ~0 at t=1) and next sample starts FadeIn at t=0 (gain=0)!
                    gain = 0.0f;
                }
            } else if (s_swapPhase == SwapPhase::FadeIn) {
                float t = static_cast<float>(s_swapPos) / static_cast<float>(kCrossfadeLen);
                gain = 0.5f * (1.0f - cosf(kPi * t));
                s_swapPos++;
                if (s_swapPos >= kCrossfadeLen) {
                    s_swapPhase = SwapPhase::Idle;
                    s_swapPos   = 0;
                    s_stats.swapCompleteCalls++;
                    recordEvent(TraceKind::SwapCompleted, true, s_stats.swapCompleteCalls,
                                (s_activeModule && s_activeModule->name) ? s_activeModule->name : "none");
                }
            }
            outLeft[k]  *= gain;
            outRight[k] *= gain;
        }
    }

    // 4. Update smoothed input/output peak meters identically to blackstomp.cpp
    float blockOutPeak = 0.0f;
    for (int k = 0; k < sampleCount; k++) {
        float aOut = fabsf(isfinite(outLeft[k]) ? outLeft[k] : 0.0f);
        if (aOut > blockOutPeak) blockOutPeak = aOut;
    }
    s_inPeak  = (blockInPeak  > s_inPeak)  ? blockInPeak  : (s_inPeak  * 0.94f);
    s_outPeak = (blockOutPeak > s_outPeak) ? blockOutPeak : (s_outPeak * 0.94f);
}

int completePendingSwapWithSilence(int maxBlocks)
{
    float zIn[BoardConfig::AUDIO_FRAME_LEN]  = {};
    float zOutL[BoardConfig::AUDIO_FRAME_LEN] = {};
    float zOutR[BoardConfig::AUDIO_FRAME_LEN] = {};
    int blocks = 0;
    while (blocks < maxBlocks && (s_swapPhase != SwapPhase::Idle || s_hasPendingSwap.load(std::memory_order_acquire))) {
        processAudioBlock(zIn, zIn, zOutL, zOutR, BoardConfig::AUDIO_FRAME_LEN);
        blocks++;
    }
    return blocks;
}

effectModule* getActiveModule()
{
    return s_activeModule;
}

bool isSwapInProgress()
{
    return (s_swapPhase != SwapPhase::Idle) || s_hasPendingSwap.load(std::memory_order_acquire);
}

void setSimulatedPeaks(float inPk, float outPk)
{
    s_inPeak  = inPk;
    s_outPeak = outPk;
}

void setSimulatedCpuUsage(float pct)
{
    s_cpuUsage = pct;
}

const std::vector<HilTraceEvent>& getTrace()
{
    return s_trace;
}

const HilStats& getStats()
{
    return s_stats;
}

void clearTrace()
{
    s_trace.clear();
    s_stats = {};
}

const char* traceKindName(TraceKind k)
{
    switch (k) {
        case TraceKind::Setup:                return "Setup";
        case TraceKind::AnalogBypass:         return "AnalogBypass";
        case TraceKind::AnalogSoftBypass:     return "AnalogSoftBypass";
        case TraceKind::OptimizeConversion:   return "OptimizeConversion";
        case TraceKind::SwapRequested:        return "SwapRequested";
        case TraceKind::SwapMidpointExecuted: return "SwapMidpointExecuted";
        case TraceKind::SwapCompleted:        return "SwapCompleted";
    }
    return "Unknown";
}

} // namespace SimMocks
