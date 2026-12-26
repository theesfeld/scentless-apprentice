#pragma once

namespace SerialCli {

// Start USB-C Serial Library Loader task on Core 0 (115200 baud, newline JSON protocol)
// USB-C is strictly for managing installed pedal models in PedalLibrary:
//   HELP, INFO, LIST, INSTALL <json>, UNINSTALL <slug>, EXPORT <slug>, FACTORY-RESET
void begin();

// Shared line processor executed identically by ESP32 UART task AND SIM_HOST test harness
void processLine(const char* line, void (*writeOut)(const char*));

} // namespace SerialCli
