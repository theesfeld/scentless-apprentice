#pragma once

// ============================================================================
// Scentless Apprentice V3 — Dual-Target Platform Compatibility Shim
// Allows the exact same C++ DSP, Library, UI, RGB, Encoder, and CLI sources
// to compile identically on ESP32-A1S (Arduino/FreeRTOS) AND native x86_64
// host simulator (-DSIM_HOST=1).
// ============================================================================

#include <stdint.h>
#include <stddef.h>
#include <math.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>

#ifdef SIM_HOST
    #include <mutex>
    #include <string>

    #ifndef IRAM_ATTR
    #define IRAM_ATTR
    #endif

    #ifndef PROGMEM
    #define PROGMEM
    #endif

    #ifndef F
    #define F(s) (s)
    #endif

    // Host simulator clock & utility functions (implemented in sim/sim_mocks.cpp)
    uint32_t simMillis();
    void     simAdvanceMillis(uint32_t dtMs);
    inline uint32_t millis() { return simMillis(); }

    template <typename T>
    inline T saConstrain(T v, T lo, T hi) {
        return (v < lo) ? lo : ((v > hi) ? hi : v);
    }
    #ifndef constrain
    #define constrain(v, lo, hi) saConstrain((v), (lo), (hi))
    #endif

    inline void* saPsramAlloc(size_t bytes) { return malloc(bytes); }
    inline bool  saHasPsram() { return true; }
#else
    #include <Arduino.h>
    #include <esp_heap_caps.h>

    inline void* saPsramAlloc(size_t bytes) {
        if (psramFound()) {
            void* p = ps_malloc(bytes);
            if (p) return p;
        }
        return malloc(bytes);
    }
    inline bool saHasPsram() { return psramFound(); }
#endif

// Branchless fast denormal flush & finite guard (critical for ESP32 Xtensa FPU!)
static inline float saFlushDenormal(float x) {
    return (fabsf(x) < 1.0e-20f) ? 0.0f : x;
}

static inline float saSanitizeSample(float x) {
    if (!isfinite(x)) return 0.0f;
    if (fabsf(x) < 1.0e-20f) return 0.0f;
    if (x >  4.0f) return  4.0f;
    if (x < -4.0f) return -4.0f;
    return x;
}

static inline float saClampf(float v, float lo, float hi) {
    return (v < lo) ? lo : ((v > hi) ? hi : v);
}
