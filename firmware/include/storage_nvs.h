#pragma once

#include <stdint.h>

namespace StorageNvs {

// Initialize NVS persistence task on Core 0 (Priority 1, 2-second debounced auto-save)
bool begin();

// Load saved last active pedal, bypass state, per-pedal parameters, and custom LED color
bool loadAll();

// Mark dirty for 2-second debounced auto-save (never stalls Core 1!)
void requestSave();

// Request immediate save on the low-priority NVS task (synchronous in SIM_HOST)
void requestSaveImmediate();

// Force immediate synchronous save
bool saveNow();

// Advance debounced save timer (called by NVS task on ESP32 or manually in SIM_HOST)
void tickDebouncedSave(uint32_t nowMs);

// Optional host persistence file path in SIM_HOST (no-op on ESP32)
void setSimStorePath(const char* path);

} // namespace StorageNvs
