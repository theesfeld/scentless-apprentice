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
| **Core 0** | `i2c_control` | 5 | Woken by `GPIO34` (`EXP_INT`) hardware `FALLING` ISR. Reads 16-bit `TCA9555PWR` (`0x20`) over mutex-protected `100 kHz` I2C, decodes **5× Gray-code encoders** (`ENC0` Main + `ENC1–ENC4` Param 1–4 with velocity acceleration), and debounces `GPIO19` footswitch. **Zero I2C traffic when idle.** |
| **Core 0** | `rgb_rmt` | 4 | Drives all **21 GRB addressable LEDs** on `GPIO2` via ESP32 hardware **RMT** (`800 kbps`, zero interrupt disable). Immediately forces `(0, 0, 0)` on `LED[0]` on bypass. Caps collar brightness to `~68%` (`174/255`) per `RGB_OPTICS_SPEC.md`. |
| **Core 0** | `ui_display` | 3 | Drives 2.4" `BuyDisplay ER-TFT024-3` (`320 × 240` ILI9341, 4-wire SPI II) over native **HSPI (`40 MHz`)** + `20 kHz` LEDC PWM backlight on `GPIO4`. Renders **4× 80 px rotary gauge columns** aligned to `P1–P4` with per-knob Bank badges, live I/O meter, tuner overlay, and 2-level Category → Pedal browser. |
| **Core 0** | `serial_cli` | 2 | `115200 baud` USB-C JSON command interface for remote preset loading, parameter control (`0..11`), LED testing (`TEST-LED`), and telemetry. |
| **Core 0** | `nvs_storage` | 1 | Wear-leveled ESP32 `Preferences` (NVS, schema v2 for 12-param 4×3 layout) with 2-second debounced auto-save. |

**RF Noise Policy:** Bluetooth and WiFi are strictly disabled at boot (`btStop()`, `esp_bt_controller_disable()`, WiFi never started) to eliminate RF current spikes and audio whine.

---

## 3. Hardware Pin Contract Summary

| Subsystem | Pins / Addresses | Notes |
|---|---|---|
| **Shared I2C Bus** | `SDA=18`, `SCL=23` @ `100 kHz` | FreeRTOS `i2cMutex` protects ES8388 (`0x10`) + `TCA9555PWR` (`0x20`). Auto-detects `3378`/`B238` ES8388 batch fallback on `Wire1 (33, 32)` + `I2S_BCK=27` automatically at boot! |
| **ES8388 Audio I2S** | `MCLK=0`, `BCK=5` (or `27`), `WS=25`, `DO=26`, `DI=35` | `LOUT1`/`ROUT1` (`SPOLN`/`SPORN`) enabled; `LIN2`/`RIN2` (`LINEINL`/`LINEINR`) selected. Supports `analogBypass()` (hard) and `analogSoftBypass()` (trails). |
| **Encoders (`0x20`)** | `TCA9555PWR` bits `0..14`, `EXP_INT=34` | `P0.0–0.2`=`ENC0` (Main), `P0.3–0.5`=`ENC1` (P1), `P0.6–0.7`+`P1.0`=`ENC2` (P2), `P1.1–1.3`=`ENC3` (P3), `P1.4–1.6`=`ENC4` (P4), `P1.7` (bit 15)=spare tied to GND. |
| **HSPI ILI9341 LCD** | `SCK=14`, `MOSI=13`, `CS=15`, `DC=21`, `RST=22`, `BL=4` | `BuyDisplay ER-TFT024-3` (4-wire SPI II, FPC exiting `+Z`). `LCD_ROTATION_LANDSCAPE=1` (`MADCTL=0x28`); override `-DLCD_ROTATION_LANDSCAPE=3` (`MADCTL=0xE8`) for 180° flip. |
| **RGB LED Bus** | `RGB_DATA=2` (ESP32 RMT, **21 GRB LEDs**, `800 kbps`) | `LED[0]` = Activated `WS2812B-B-V6`, `LED[1..4]` = `ENC0` Main, `LED[5..8]` = `ENC1` P1, `LED[9..12]` = `ENC2` P2, `LED[13..16]` = `ENC3` P3, `LED[17..20]` = `ENC4` P4. |
| **Footswitch** | `FOOTSW=19` (Active-LOW) | Short press = bypass toggle; Long press (`≥ 700 ms`) = Tap Tempo (Delay/Mod) or NVS Save. |

---

## 4. Controls & Built-In Pedal Models

### 5-Encoder UX (1 Main Left + 4 Live Param Knobs Across Top Row)
- **Main Encoder (`ENC0`, Clicky 24-Detent `PEC11R-4220F-S0024` Left of LCD):**
  - **Turn:** Opens **Level 2** Pedal Model browser within the active Category.
  - **Short Press (Play):** Opens **Level 1** 8-Category browser → **Short Press** enters Category → **Short Press** loads selected pedal (15 ms click-free crossfade + NVS auto-save).
  - **Long Press (`≥ 600 ms`):** Jumps back up to **Level 1** Categories (or exits to Play screen).
- **4 Smooth Parameter Encoders (`ENC1–ENC4` / `P1–P4`, `PEC11R-4020F-S0024` Across Top Row):**
  - **Turn:** Velocity-sensitive acceleration (`1.0%` fine slow turn → `6.0%` fast sweep) for continuous controls; crisp switching for binary Mode Toggles & 3-way selectors.
  - **Press Knob `k`:** Cycles knob `k` through its assigned virtual parameter banks (**Bank 1 = Cyan**, **Bank 2 = Amber**, **Bank 3 = Magenta**, **Toggle = Emerald/Slate**), immediately updating that knob's 4-LED RGB halo ring and highlighting its `80 px` LCD gauge column.

### 11 DSP Pedal Models (4-Column Bank 1 / Bank 2 Architecture)
All 11 models place their 4 primary live sound-shaping controls on **Bank 1 (Cyan)** and remaining secondary/mode controls on **Bank 2 (Amber)**, with **Bank 3 (Magenta)** reserved for up to 12 parameters (`MAX_PARAMS_PER_EFFECT = 12`).

| ID | Slug | Category | Pedal Model | Bypass Mode | Bank 1 (`P1–P4`) | Bank 2 (`P1–P4`) |
|---:|---|---|---|---|---|---|
| `0` | `rat` | **DISTORTION** | Scentless Rat | Hard Analog | Drive, Filter, Scoop, Level | Gate, Blend, Diode (3-way), Tight |
| `1` | `metal` | **DISTORTION** | High-Gain Stack | Hard Analog | Gain, Bass, Mid, Level | Treble, Mid Freq, Gate, Tight |
| `2` | `808` | **OVERDRIVE** | 808 Screamer | Hard Analog | Drive, Tone, Clean, Level | Mid Hump, Clip, Fat |
| `3` | `blues` | **OVERDRIVE** | Blues Breaker | Hard Analog | Gain, Tone, Pres, Level | Bass, Boost |
| `4` | `muff` | **FUZZ** | Op-Amp Muff | Hard Analog | Sustain, Tone, Mid, Level | Sag/Gate, Tone Byp, Octave |
| `5` | `chorus` | **MODULATION** | Analog Chorus | Hard Analog | Rate, Depth, Tone, Mix | Spread, Mode, Voice |
| `6` | `trem` | **MODULATION** | Optical Tremolo | Hard Analog | Rate, Depth, Bias, Level | Wave (3-way), Mode |
| `7` | `tape` | **DELAY** | Tape Echo | **Trails Soft** | Time, Fdbk, Age, Mix | Wow, Stereo, Tape |
| `8` | `hall` | **REVERB** | Hall Reverb | **Trails Soft** | Decay, Tone, Size, Mix | Pre-Delay, Mod, Bloom |
| `9` | `amp` | **AMP SIM** | Twin Amp + Cab | Hard Analog | Gain, Bass, Mid, Treble | Master, Pres, Cab Sim, Bright |
| `10` | `utility` | **UTILITY** | Boost+Gate/Tune | Hard Analog | Boost, Bass, Mid, Treble | Gate, In Pad (3-way), Tuner |

---

## 5. USB-C Serial CLI (`115200 baud`)

Send newline-terminated ASCII commands over USB-C; responses are compact JSON:

| Command | Description | Example |
|---|---|---|
| `LIST` | List all pedal models with IDs, slugs, categories, and param counts | `LIST` |
| `LOAD <id\|slug>` | Hot-swap active pedal with 15 ms crossfade & auto-save | `LOAD tape` or `LOAD 4` |
| `SET <p> <v>` | Set virtual parameter `p` (`0..11`) to `v` (`0..100` or `0.0..1.0`) | `SET 0 75` |
| `BYPASS [0\|1\|TOGGLE]` | Engage/bypass effect (switches ES8388 analog bypass & forces `LED[0]=(0,0,0)`) | `BYPASS 1` |
| `LED <r> <g> <b>` | Override Activated `LED[0]` RGB color (`LED AUTO` restores category color) | `LED 0 255 180` |
| `TEST-LED [CHASE\|OFF\|<idx> <r> <g> <b>]` | Run 21-LED bring-up chase or test a single LED (`0..20`) | `TEST-LED CHASE` or `TEST-LED 17 0 255 128` |
| `GAIN <0..4>` | Set ES8388 `optimizeConversion` input headroom (`0`=1Vrms hot humbuckers, `2`=0.25Vrms) | `GAIN 0` |
| `STATUS` | JSON telemetry (active pedal, 4 knob banks, params, `TCA9555PWR` port hex, CPU %, FPS, heap/PSRAM) | `STATUS` |
| `SAVE` | Force immediate NVS preset commit | `SAVE` |
| `HELP` | Print available commands | `HELP` |

---

## 6. Project Structure

```text
firmware/
├── platformio.ini              # ESP32-A1S env, PSRAM flags, locked HSPI ILI9341 pins
├── README.md                   # Build, flashing, architecture & CLI guide
├── include/
│   ├── board_config.h          # Locked pinout, 16-bit TCA9555PWR map, 21-LED indices, ER-TFT024-3 rot
│   ├── dsp_effects.h           # 8 categories, 4x3 (12-param) PedalModel base, PSRAM ScratchPool
│   ├── pedal_state.h           # Core 0 state snapshot & action API (4 param knob banks)
│   ├── hw_encoders.h           # TCA9555PWR 5-encoder + EXP_INT + Footswitch driver API
│   ├── hw_rgb.h                # ESP32 RMT 21-LED GRB driver + TEST-LED API
│   ├── hw_display.h            # ER-TFT024-3 HSPI ILI9341 320x240 4-column UI API
│   ├── storage_nvs.h           # Debounced ESP32 NVS persistence API (schema v2)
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
    ├── dsp_effects.cpp         # 11 distinct DSP pedal models (4-column Bank 1/2) + chromatic tuner
    ├── hw_encoders.cpp         # Interrupt-driven 5-encoder TCA9555PWR + velocity accel + footswitch
    ├── hw_rgb.cpp              # Hardware RMT 21-LED GRB TX + strict black frame on bypass + TEST-LED
    ├── hw_display.cpp          # Stage UI: 4x 80px gauge columns, Bank badges, 2-level overlay menu
    ├── storage_nvs.cpp         # Preferences NVS auto-save task (v2 12-param schema)
    └── serial_cli.cpp          # USB-C JSON CLI parser (SET 0..11, STATUS, TEST-LED)
```
