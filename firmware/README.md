# Scentless Apprentice — ESP32-A1S (ES8388) Firmware

Production-structured PlatformIO firmware adapting [`hamuro80/blackstomp`](https://github.com/hamuro80/blackstomp) for the **Scentless Apprentice** multi-effect digital guitar pedal (**AI-Thinker ESP32-A1S v2.3**, Everest **ES8388** 24-bit stereo codec, **8 MB PSRAM**).

All GPIO assignments, I2C addresses, optical LED indices, and analog bypass contracts are 100% locked to:
- `../docs/BLACKSTOMP_PIN_CONTRACT.md`
- `../docs/RGB_OPTICS_SPEC.md`
- `../docs/ANALOG_POWER_ARCHITECTURE.md`

---

## 1. Quick Start: Build & Flash over USB-C

The carrier PCB integrates a **USB-C receptacle + `CH340C` USB-UART bridge + dual-NPN (`MMBT3904`) auto-reset circuit** (`DTR#`/`RTS#` → `EN`/`IO0` with `1 kΩ` MCLK isolation), enabling hands-free one-command flashing.

### Option A — PlatformIO (Recommended)
```bash
cd firmware

# 1. Compile firmware binary (.pio/build/esp32-a1s/firmware.bin)
pio run -e esp32-a1s

# 2. Flash over USB-C (auto-detects CH340C port)
pio run -e esp32-a1s -t upload

# 3. Open 115200 baud USB-C Serial CLI monitor
pio device monitor -b 115200
```

### Option B — Standalone `esptool.py` Flash
Replace `/dev/ttyUSB0` (Linux), `/dev/cu.wchusbserial*` (macOS), or `COM3` (Windows) with your CH340C serial port:
```bash
esptool.py --chip esp32 --port /dev/ttyUSB0 --baud 921600 \
  --before default_reset --after hard_reset write_flash -z \
  --flash_mode dio --flash_freq 80m --flash_size 4MB \
  0x1000  .pio/build/esp32-a1s/bootloader.bin \
  0x8000  .pio/build/esp32-a1s/partitions.bin \
  0x10000 .pio/build/esp32-a1s/firmware.bin
```

---

## 2. Dual-Core FreeRTOS Architecture

| Core | Task | Prio | Responsibility |
|---:|---|---:|---|
| **Core 1** | `i2s_audio_dsp` | 10 | **Dedicated real-time 44.1 kHz / 24-bit I2S audio DSP** (`32`-sample frames, `DMA=2`, `~2 ms` latency). Executes active pedal `process()`, 15 ms cosine crossfade on model swaps, per-sample parameter smoothing, and peak metering. **Zero I2C, SPI, RMT, Serial, NVS, or `malloc/free` calls.** `loop()` sleeps permanently. |
| **Core 0** | `i2c_control` | 5 | Woken by `GPIO34` (`EXP_INT`) hardware `FALLING` ISR. Reads 16-bit `TCA9555` (`0x20`, MCP23017-compatible) over mutex-protected `100 kHz` I2C, decodes 4× Gray-code encoders (with velocity acceleration on `P1–P3`), and debounces `GPIO19` footswitch. **Zero I2C traffic when idle.** |
| **Core 0** | `rgb_rmt` | 4 | Drives all **17 GRB addressable LEDs** on `GPIO2` via ESP32 hardware **RMT** (`800 kHz`, zero interrupt disable). Immediately transmits `(0, 0, 0)` to `LED[0]` on bypass. Caps collar brightness to `~68%` (`174/255`) per `RGB_OPTICS_SPEC.md`. |
| **Core 0** | `ui_display` | 3 | Drives 2.4" `320 × 240` ILI9341 over native **HSPI (`40 MHz`)** + `20 kHz` LEDC PWM backlight on `GPIO4`. Renders stage-readable rotary dial arcs, bank page dots, live I/O meter, tuner overlay, and 2-level Category → Pedal browser. |
| **Core 0** | `serial_cli` | 2 | `115200 baud` USB-C JSON command interface for remote preset loading, parameter control, LED customization, and telemetry. |
| **Core 0** | `nvs_storage` | 1 | Wear-leveled ESP32 `Preferences` (NVS) persistence with 2-second debounced auto-save. |

**RF Noise Policy:** Bluetooth and WiFi are strictly disabled at boot (`btStop()`, `esp_bt_controller_disable()`, WiFi never started) to eliminate RF current spikes and audio whine.

---

## 3. Hardware Pin Contract Summary

| Subsystem | Pins / Addresses | Notes |
|---|---|---|
| **Shared I2C Bus** | `SDA=18`, `SCL=23` @ `100 kHz` | FreeRTOS `i2cMutex` protects ES8388 (`0x10`) + `TCA9555` (`0x20`). Auto-detects `3378`/`B238` ES8388 batch fallback on `Wire1 (33, 32)` + `I2S_BCK=27` automatically at boot! |
| **ES8388 Audio I2S** | `MCLK=0`, `BCK=5` (or `27`), `WS=25`, `DO=26`, `DI=35` | `LOUT1`/`ROUT1` (`SPOLN`/`SPORN`) enabled; `LIN2`/`RIN2` (`LINEINL`/`LINEINR`) selected. Supports `analogBypass()` (hard) and `analogSoftBypass()` (trails). |
| **Encoders (`0x20`)** | `P00–P05` (`ENC0/1`), `P10–P15` (`ENC2/3`), `EXP_INT=34` | `P07`/`P17` strictly unused (safe on both `TCA9555` and post-2022 `MCP23017`). |
| **HSPI ILI9341 LCD** | `SCK=14`, `MOSI=13`, `CS=15`, `DC=21`, `RST=22`, `BL=4` | Stock Blackstomp ADC scanning (`control.cpp`) and `_auxLed` (`GPIO15`) completely removed. |
| **RGB LED Bus** | `RGB_DATA=2` (ESP32 RMT, 17 GRB LEDs) | `LED[0]` = Activated 5050, `LED[1..4]` = Main Collar, `LED[5..8]` = P1, `LED[9..12]` = P2, `LED[13..16]` = P3. |
| **Footswitch** | `FOOTSW=19` (Active-LOW) | Short press = bypass toggle; Long press (`≥ 700 ms`) = Tap Tempo (Delay/Mod) or NVS Save. |

---

## 4. Controls & Built-In Pedal Models

### 4-Encoder UX
- **Main Encoder (`ENC0`, Clicky 24-Detent + Push):**
  - **Turn:** Opens **Level 2** Pedal Model browser within the active Category.
  - **Short Press (Play):** Opens **Level 1** 8-Category browser → **Short Press** enters Category → **Short Press** loads selected pedal (15 ms click-free crossfade + NVS auto-save).
  - **Long Press (`≥ 600 ms`):** Jumps back up to **Level 1** Categories (or exits to Play screen).
- **3 Smooth Weighted Parameter Encoders (`P1`, `P2`, `P3`):**
  - **Turn:** Velocity-sensitive acceleration (`1.0%` fine slow turn → `6.0%` fast sweep) for continuous controls; crisp switching for binary Mode Toggles & 3-way selectors.
  - **Press Knob `k`:** Cycles knob `k` through its assigned virtual parameter banks (**Bank 0 = Cyan**, **Bank 1 = Amber**, **Bank 2 = Magenta**, **Toggle = Emerald/Slate**), immediately updating that knob's 4-LED RGB collar and highlighting the knob card on the LCD.

### 11 DSP Pedal Models (Across All 8 Categories)
| ID | Slug | Category | Pedal Model | Bypass Mode | Highlights |
|---:|---|---|---|---|---|
| `0` | `rat` | **DISTORTION** | Scentless Rat | Hard Analog | LM308 slew-limiting, Silicon/Turbo/Asym diode selector, reverse Filter, Tight HPF, Gate |
| `1` | `metal` | **DISTORTION** | High-Gain Stack | Hard Analog | Cascaded high-gain stages, 3-band EQ w/ sweepable Mid Freq, Noise Gate, Tight switch |
| `2` | `808` | **OVERDRIVE** | 808 Screamer | Hard Analog | 720 Hz pre-clip cut, Sym/Asym diode toggle, Clean Blend, Mid Hump, Fat switch |
| `3` | `blues` | **OVERDRIVE** | Blues Breaker | Hard Analog | Transparent soft-knee overdrive, Bass/Presence shelves, Low/High Boost toggle |
| `4` | `muff` | **FUZZ** | Op-Amp Muff | Hard Analog | Dual-stage fuzz, Big Muff passive RC tone stack (`simpleTone`) w/ Bypass, Sag gate, Octave-Up |
| `5` | `chorus` | **MODULATION** | Analog Chorus | Hard Analog | Dual-voice quadrature BBD chorus/vibrato in PSRAM, Tap Tempo, Stereo Spread |
| `6` | `trem` | **MODULATION** | Optical Tremolo | Hard Analog | Sine/Tri/Chop waveforms, Optical vs Brownface Harmonic split-band mode, Tap Tempo |
| `7` | `tape` | **DELAY** | Tape Echo | **Trails Soft** | 1.15 s stereo PSRAM delay, Tape Age/Wow/Flutter, Ping-Pong toggle, Warm Saturation, Tap Tempo |
| `8` | `hall` | **REVERB** | Hall Reverb | **Trails Soft** | 4-ch Hadamard FDN + 2 Schroeder all-pass diffusers in PSRAM, Pre-Delay, Hall/Cathedral toggle |
| `9` | `amp` | **AMP SIM** | Twin Amp + Cab | Hard Analog | 12AX7 asymmetric preamp, TMB tone stack, 6L6 power saturation, 4×12 biquad Cab Sim toggle |
| `10` | `utility` | **UTILITY** | Boost+Gate/Tune | Hard Analog | `-12..+18 dB` Boost, 3-band EQ, 4th-order Noise Gate, ES8388 Input Pad (`0/+6/+12 dB`), Chromatic Tuner |

---

## 5. USB-C Serial CLI (`115200 baud`)

Send newline-terminated ASCII commands over USB-C; responses are compact JSON:

| Command | Description | Example |
|---|---|---|
| `LIST` | List all pedal models with IDs, slugs, categories, and param counts | `LIST` |
| `LOAD <id\|slug>` | Hot-swap active pedal with 15 ms crossfade & auto-save | `LOAD tape` or `LOAD 4` |
| `SET <p> <v>` | Set virtual parameter `p` (`0..8`) to `v` (`0..100` or `0.0..1.0`) | `SET 0 75` |
| `BYPASS [0\|1\|TOGGLE]` | Engage/bypass effect (switches ES8388 analog bypass & `LED[0]`) | `BYPASS 1` |
| `LED <r> <g> <b>` | Override Activated `LED[0]` RGB color (`LED AUTO` restores category color) | `LED 0 255 180` |
| `GAIN <0..4>` | Set ES8388 `optimizeConversion` input headroom (`0`=1Vrms hot humbuckers, `2`=0.25Vrms) | `GAIN 0` |
| `STATUS` | JSON telemetry (active pedal, params, bypass, CPU %, FPS, heap/PSRAM, ES8388 batch) | `STATUS` |
| `SAVE` | Force immediate NVS preset commit | `SAVE` |
| `HELP` | Print available commands | `HELP` |

---

## 6. Project Structure

```text
firmware/
├── platformio.ini              # ESP32-A1S env, PSRAM flags, locked HSPI ILI9341 pins
├── README.md                   # Build, flashing, architecture & CLI guide
├── include/
│   ├── board_config.h          # Locked pinout, I2C map, 17-LED indices, RGB palette
│   ├── dsp_effects.h           # 8 categories, 9-param PedalModel base, PSRAM ScratchPool
│   ├── pedal_state.h           # Core 0 state snapshot & action API
│   ├── hw_encoders.h           # TCA9555/MCP23017 + EXP_INT + Footswitch driver API
│   ├── hw_rgb.h                # ESP32 RMT 17-LED GRB driver API
│   ├── hw_display.h            # HSPI ILI9341 320x240 landscape UI API
│   ├── storage_nvs.h           # Debounced ESP32 NVS persistence API
│   └── serial_cli.h            # 115200 baud USB-C JSON CLI API
├── lib/blackstomp/             # Adapted hamuro80/blackstomp ES8388 DSP audio engine
│   ├── library.json
│   └── src/
│       ├── blackstomp.h/.cpp   # Core 1 I2S DSP, 15ms crossfade swap, zero GPIO conflicts
│       ├── codec.h/.cpp        # Mutex-protected 100kHz ES8388 + 2974/3378 auto-detect
│       ├── bsdsp.h/.cpp        # Blackstomp DSP primitives w/ PSRAM delay support
│       ├── dsptable.h          # Wavetable lookup arrays
│       └── effectmodule.h/.cpp # Clean effectModule base class
└── src/
    ├── main.cpp                # Boot sequence (WiFi/BT OFF), PedalState, empty loop()
    ├── dsp_effects.cpp         # 11 distinct DSP pedal models + chromatic tuner
    ├── hw_encoders.cpp         # Interrupt-driven TCA9555 + velocity accel + footswitch
    ├── hw_rgb.cpp              # Hardware RMT GRB TX + immediate black frame on bypass
    ├── hw_display.cpp          # Stage UI: rotary arcs, page dots, 2-level overlay menu
    ├── storage_nvs.cpp         # Preferences NVS auto-save task
    └── serial_cli.cpp          # USB-C JSON CLI parser
```
