#pragma once

#include <stdint.h>

namespace StorageNvs {

// Initialize NVS persistence task on Core 0 (Priority 1, 2-second debounced auto-save)
bool begin();

// Load saved last active pedal, bypass state, per-pedal parameters, and custom LED color
bool loadAll();

// Mark dirty for 2-second debounced auto-save (never stalls Core 1!)
void requestSave();

// Force immediate synchronous save (e.g., CLI SAVE command or long hold)
bool saveNow();

} // namespace StorageNvs
