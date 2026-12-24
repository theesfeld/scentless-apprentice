#pragma once

namespace SerialCli {

// Start USB-C Serial CLI task on Core 0 (115200 baud)
// Commands: HELP, LIST, LOAD <id|slug>, SET <p 0..11> <v>, BYPASS [0|1|TOGGLE],
//           LED <r> <g> <b> | AUTO, TEST-LED [CHASE|OFF|<idx> <r> <g> <b>],
//           GAIN <0..4>, STATUS, SAVE
void begin();

} // namespace SerialCli
