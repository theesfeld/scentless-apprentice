#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== [1/4] Building Native x86_64 Simulators (Exact Production C++ Firmware, -DSIM_HOST=1 -O2 -Wall -Wextra) ==="
make clean
make all

echo ""
echo "=== [2/4] Running Exhaustive Audio DSP Lab (56 Engines + 137 Pedals + THD/Aliasing/Sweeps/Tuner/Looper + 12 WAVs) ==="
./build/sa_audio_lab ../firmware/data/pedals output

echo ""
echo "=== [3/4] Running Full Virtual Pedal HIL Verifier (TCA9555 + Footswitch + 21-LED RGB + 320x240 LCD + NVS + CLI) ==="
./build/sa_hil_pedal ../firmware/data/pedals output

echo ""
echo "=== [4/4] Generating Crisp LCD Screenshots, Virtual Pedal Showcase & DSP Analysis Plots ==="
/tmp/cadenv/bin/python3 analyze_audio.py output

echo ""
echo "=== ALL NATIVE AUDIO DSP, HIL, CLI, RGB, LCD & VISUALIZATION GATES PASSED 100%! ==="
