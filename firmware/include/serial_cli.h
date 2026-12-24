#pragma once

namespace SerialCli {

// Start USB-C Serial CLI task on Core 0 (115200 baud)
// Commands: HELP, LIST, LOAD <id|slug>, SET <p> <v>, BYPASS [0|1|TOGGLE],
//           LED <r> <g> <b> | AUTO, GAIN <0..4>, STATUS, SAVE
void begin();

} // namespace SerialCli
