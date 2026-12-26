#pragma once

// ============================================================================
// Scentless Apprentice V3 — Native x86_64 Host Simulator Mocks & HIL Tracer
// Implements platform_compat.h clock + blackstomp.h audio engine (with exact
// 15 ms cosine crossfade + midpoint deInit/callback/init execution) and logs
// every ES8388 hardware bypass, conversion range, and module swap transition.
// ============================================================================

#include <stdint.h>
#include <stddef.h>
#include <string>
#include <vector>

#include "board_config.h"
#include "platform_compat.h"
#include "blackstomp.h"

namespace SimMocks {

enum class TraceKind : uint8_t {
    Setup = 0,
    AnalogBypass,
    AnalogSoftBypass,
    OptimizeConversion,
    SwapRequested,
    SwapMidpointExecuted,
    SwapCompleted
};

struct HilTraceEvent {
    uint32_t    timestampMs;
    TraceKind   kind;
    bool        boolVal;
    int         intVal;
    std::string detail;
};

struct HilStats {
    int  analogBypassCalls       = 0;
    int  analogBypassOnCalls     = 0;
    int  analogBypassOffCalls    = 0;
    int  analogSoftBypassCalls   = 0;
    int  analogSoftBypassOnCalls = 0;
    int  analogSoftBypassOffCalls= 0;
    int  optimizeConvCalls       = 0;
    int  swapRequestCalls        = 0;
    int  swapMidpointCalls       = 0;
    int  swapCompleteCalls       = 0;
    bool lastHardBypassState     = false;
    bool lastSoftBypassState     = false;
    bool lastBypassWasSoft       = false;
    int  lastBypassMode          = BM_LR;
};

// Clock control
void     resetClock(uint32_t startMs = 0);
void     setClockMs(uint32_t ms);

// Reset entire mock audio/HIL state
void     resetAll();

// Audio engine tick: runs active effectModule::process() with EXACT 15 ms (662-sample)
// cosine crossfade state machine + midpoint deInit()/callback/init() + peak meters!
void     processAudioBlock(const float* inLeft, const float* inRight,
                           float* outLeft, float* outRight, int sampleCount);

// Run silence frames until any active or pending crossfade swap finishes cleanly
int      completePendingSwapWithSilence(int maxBlocks = 64);

// Query active audio engine state
effectModule* getActiveModule();
bool          isSwapInProgress();
void          setSimulatedPeaks(float inPk, float outPk);
void          setSimulatedCpuUsage(float pct);

// HIL trace inspection
const std::vector<HilTraceEvent>& getTrace();
const HilStats&                   getStats();
void                              clearTrace();
const char*                       traceKindName(TraceKind k);

} // namespace SimMocks
