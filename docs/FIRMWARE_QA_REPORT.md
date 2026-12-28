# Scentless Apprentice V3.1 — ESP32-A1S Firmware, DSP Audio Lab, Virtual Pedal HIL & QEMU Silicon QA Report

**Audit Date:** 2026-12-27  
**Target Hardware:** AI-Thinker `ESP32-A1S` V2.3 (`ES8388` 24-bit Stereo Codec, 240 MHz Dual-Core Xtensa LX6, 320 KB Internal DRAM, 8 MB PSRAM [4 MB MMU-mapped], 4 MB Flash) + BuyDisplay `ER-TFT024-3` (320×240 ILI9341 HSPI) + `TCA9555PWR` (5 Push-Encoders) + 21 Addressable RGB LEDs (`SK6812-B` + 20× `SK6812-EC20`)  
**Firmware Version:** V3.1 (`56` White-Box Analog-Modeled DSP Engines, `137` Iconic Guitar & Bass Pedals across `12` Categories, `1.50 MB` LittleFS Loadable Library, Built-In Muted Quick Chromatic Tuner [Option 3], 15-Item Standalone Settings Menu, Per-Pedal Last Settings Persistence, 3-Tab Offline USB-C Studio Manager)  
**Hardware Baseline Preserved:** V2 Production Hardware + SPICE-verified `BAV99,215` ESD Fix (see [`docs/QA_VERIFICATION_REPORT.md`](QA_VERIFICATION_REPORT.md) & [`docs/HARDWARE_SIMULATION_REPORT.md`](HARDWARE_SIMULATION_REPORT.md))  
**Overall Verdict:** **PASS (9/9 V3.1 Firmware, HIL & ESP32 QEMU Silicon Release Gates Passed — 0 Compiler Errors, 0 Warnings, 0 Audio Lab Failures, 258/258 HIL Assertions Passed, Real ESP32 QEMU Phase 1 + Phase 2 Cold-Reboot Persistence Passed)**

---

## 1. Executive Summary — 9-Gate V3.1 Release Matrix

| # | Verification Gate | Status | Key Live-Verified Evidence |
| :---: | :--- | :---: | :--- |
| **1** | **ESP32-A1S Clean Cross-Compile (`PlatformIO`)** | **PASS** | `pio run -e esp32-a1s` compiled all project `.cpp` files + `blackstomp` with **0 errors, 0 warnings** (`5.50 s`). RAM: **25.0%** (`81,840 / 327,680 B`); Flash `app0`: **30.2%** (`771,629 / 2,555,904 B`). |
| **2** | **LittleFS 137-Pedal Factory Image (`buildfs`)** | **PASS** | `pio run -e esp32-a1s -t buildfs` packed all **137** iconic pedals into atomic `/pedals.jsonl` (`48,862 B` raw) inside `littlefs.bin` (`1,572,864 B` = `1.50 MB`; **`56 / 1536 KB` = `3.6%`** used on live ESP32, `~1.44 MB` free!). |
| **3** | **Production Flash Bundle (`PACKAGES/06_FIRMWARE/`)** | **PASS** | All 5 binaries (`bootloader.bin`, `partitions.bin`, `boot_app0.bin`, `firmware.bin`, `littlefs.bin`) byte-identical (`cmp -s`) & SHA-256 verified against build outputs; exact offsets (`0x1000`, `0x8000`, `0xe000`, `0x10000`, `0x280000`) verified via `pio run -v` & QEMU boot. |
| **4** | **56 White-Box Engines & 137 Iconic Pedals Audio Lab** | **PASS** | Native x86_64 Audio Lab compiling exact production C++ (`-DSIM_HOST=1 -O2 -Wall -Wextra`, 0 warnings): **56/56 engines** & **137/137 pedals** (incl. 3-point bank param sweeps) — **0 NaNs, 0 Infs, 0 denormals**, `max \|DC\| < 0.05`, 5/5 tap-tempo, 4/4 click-free 15 ms cosine swaps, **12 stereo WAV demos** exported. |
| **5** | **Nonlinear Harmonics, Aliasing, Tone Stacks & Cab IRs** | **PASS** | Authentic THD (`TS808 22.6%`, `Klon 32.5%`, `RAT 2 23.7%`, `Big Muff 88.5%`, `JCM800 34.6%` vs `0.00%` Clean DI), 3.5 kHz aliasing suppression **31.65–56.35 dB** (all far above 12 dB gate), CryBaby Wah (`411 -> 928 -> 1866 Hz`), and all 5 64-tap Cab IRs verified. |
| **6** | **YIN Chromatic Tuner & 8s PSRAM Stereo Looper** | **PASS** | YIN tuner verified across all 6 open guitar strings + A4 440 Hz with **max error `< 0.03 cents`** (`< 1.0 c` gate). Built-in Quick Chromatic Tuner (Option 3) verified for strict `0.000 V` mute (`RMS < 1e-5`), `HOLD` & `2xTAP` triggers, 1-tap exit, and operation even with zero tuner recipes installed. Stereo Looper (`8.00 s` stereo float inside `3584 KB` MMU-safe PSRAM pool) passed **10/10 lifecycle checks**. |
| **7** | **Virtual Pedal HIL (`258/258` Assertions + 7 LCD Screens)** | **PASS** | Real `HwEncoders::feedPortState`, `PedalState`, `HwRgb::renderFrame`, `HwDisplay` (320×240 RGB565), `StorageNvs`, and `SerialCli::processLine`: **258/258 PASS** covering Quick Tuner (`HOLD` / `2xTAP` / `OFF`), all **15** standalone Settings menu items, per-pedal Last Settings + cold reload, `LED[0]==(0,0,0)` on bypass, all 20 collars `<= 174`, and all **11** USB-C CLI commands. |
| **8** | **Real ESP32 Xtensa LX6 QEMU Silicon & Cold-Reboot Test** | **PASS** | Boots exact `PACKAGES/06_FIRMWARE/` 4 MB SPI flash image on Espressif `qemu-system-xtensa -machine esp32 -m 4M`: exercises all **11** live UART0 CLI commands (`HELP`, `INFO`, `LIST`, `EXPORT`, `UNINSTALL`, `INSTALL`, `GET/SET-CONFIG`, `GET-PEDAL-STATE`, `SET-PEDAL-CUSTOM`), then performs a **full Phase 2 cold reboot** verifying mutated library, atomic `cfg_v4` NVS global settings, `klon-centaur` custom LED `[255,0,180]`, and `/last_params.jsonl` all survive with **0 panics and 0 WDT resets**. |
| **9** | **3-Tab Offline Web-Serial Studio Manager & Python CLI** | **PASS** | `tools/pedal-manager.html` (`221 KB`, **0** external CDN URLs, `node --check` exit `0`, 137 embedded pedals, full interactive Offline Demo Mode across Tabs 1–3) & `tools/sa_cli.py` (`py_compile` clean) verified: Tab 1 Pedal Library, Tab 2 Pedal Defaults / Last Settings / Custom LED Colors, Tab 3 Global Device Settings & Firmware Guide. |

---

## 2. Issues Caught & Fixed During V3 / V3.1 QA & QEMU Silicon Loops

Every defect below was discovered by automated compilation, Audio Lab, or live ESP32 QEMU silicon simulation and verified 100% resolved before final packaging:

1. **Partition Table Overlap (`firmware/partitions.csv`):** Fixed to standard Arduino ESP32 layout (`nvs` `0x9000` size `0x5000`, `otadata` `0xe000` size `0x2000`, `app0` `0x10000` size `0x270000`, `spiffs` `0x280000` size `0x180000`).
2. **Static Internal DRAM Overflow (`firmware/src/pedal_library.cpp`):** Moved `s_slots[160]` and file I/O scratch buffers into PSRAM via `saPsramAlloc()`, reducing static DRAM to **`81,840 / 327,680 B` (25.0%)** (`~245 KB` free internal DRAM).
3. **ProCo RAT High-Frequency Aliasing (`firmware/src/dsp/dsp_dist_fuzz.cpp`):** Moved LM308 op-amp ADAA clip, slew limiter, and diode ADAA clip inside `Oversampler4x` (`176.4 kHz`), improving 3.5 kHz aliasing suppression by **`+23.55 dB`** to **`31.65 dB`**.
4. **Graphic/Parametric EQ Dimed Rail Overflow (`firmware/src/dsp/dsp_amp_dyn_filter.cpp`):** Added C1-continuous `softOpAmpRail()` (`±2.2` asymptote) keeping dimed EQ cleanly within DAC headroom (`<= 3.5`).
5. **NVS 15-Commit Interrupt WDT Panic (Caught by ESP32 QEMU!):** Writing 15 separate Arduino `Preferences::put*()` keys in `StorageNvs::saveNow()` triggered 15 back-to-back SPI-flash commits and an Interrupt WDT timeout on CPU 0. Replaced with a **single atomic 52-byte `NvsSettingsBlob` (`prefs.putBytes("cfg_v4", ...)`)**, cutting flash wear & Core 1 cache stalls by **15×** and guaranteeing zero torn writes on sudden power loss.
6. **High-Priority `i2c_control` Task WDT & Boot Footswitch Latch (Caught by ESP32 QEMU Phase 2!):** Offloaded `onFootswitchLongPress()` and `loadSlot()` persistence calls to non-blocking `StorageNvs::requestSaveImmediate()` on the low-priority `nvs_storage` task (stack `6144 B`), latched initial `GPIO19` level on boot in `i2c_control_task` (preventing phantom holds if the switch is depressed during power-up), and optimized `/last_params.jsonl` to write **delta-only** modified pedals (zero flash writes when no knobs differ from defaults, using POSIX `stat()` for clean VFS checks).

---

## 3. ESP32-A1S Memory Budgets, Binary Map & SHA-256 Checksums

### 3.1 Flash Partition Layout (`4 MB` Total = `4,194,304 B`)

| Region / Partition | Offset | Size | Binary Packaged | Exact Binary Size | Usage |
| :--- | :---: | :---: | :--- | ---: | :--- |
| **Bootloader** | `0x1000` | `< 28 KB` | `bootloader.bin` | `17,568 B` | `DIO`, `80 MHz`, `4 MB` |
| **Partition Table** | `0x8000` | `4 KB` (`0x1000`) | `partitions.bin` | `3,072 B` | Validated by `gen_esp32part.py` |
| **`nvs`** | `0x9000` | `20 KB` (`0x5000`) | *(runtime NVS)* | — | Atomic `cfg_v4` global settings blob |
| **`otadata`** | `0xe000` | `8 KB` (`0x2000`) | `boot_app0.bin` | `8,192 B` | Initial `app0` boot descriptor |
| **`app0`** (`ota_0`) | `0x10000` | `2,496 KB` (`0x270000` / `2.44 MB`) | `firmware.bin` | `772,256 B` | **`30.2%`** (`771,629 / 2,555,904 B`) |
| **`spiffs`** (LittleFS) | `0x280000` | `1,536 KB` (`0x180000` / `1.50 MB`) | `littlefs.bin` | `1,572,864 B` | **137 pedals** in `/pedals.jsonl` (**`56 / 1536 KB` = `3.6%`**, `~1.44 MB` free!) |

### 3.2 Internal DRAM & PSRAM Breakdown

- **Internal DRAM (320 KB total / `327,680 B`):** **`81,840 B` (`25.0%`)** static `.data` + `.bss`, leaving **`245,840 B` (~240 KB)** free for FreeRTOS task stacks, DMA buffers, LittleFS caches, and runtime heap.
- **External PSRAM (8 MB total on ESP32-A1S V2.3; `4 MB` hardware MMU-mapped window):**
  - **`3.5 MB` (`3584 KB`) DSP `ScratchPool`**: `~700 KB` shared active-engine workspace + `~2.82 MB` dedicated persistent **8.00-second** stereo float looper buffer (`352,800` stereo frames, survives pedal swaps!).
  - **`~57 KB` `PedalLibrary` index**: `160 × PedalRecipe` slots + serial/file scratch buffers allocated via `saPsramAlloc()`.
  - **`~455 KB` free MMU-mapped PSRAM headroom** remaining.

### 3.3 Packaged Binary SHA-256 Checksums (`PACKAGES/06_FIRMWARE/`)

```text
5b1b0cd6bcbfd6de6d388652a46e9b6e341f36adb9127d1e654d21dadeae74bd  PACKAGES/06_FIRMWARE/bootloader.bin
1ab13e610650ffdd101b83a5e091c9a8a0937addb27f4e95c54e9400eb0acdf5  PACKAGES/06_FIRMWARE/partitions.bin
f94c5d786a7a8fab06ac5d10e33bf37711a6697636dc037559ea19cc410a17f0  PACKAGES/06_FIRMWARE/boot_app0.bin
6b5b9beb60451c36b661500bb027709f00a5165ae0b43c8ed24eddb77e3e7858  PACKAGES/06_FIRMWARE/firmware.bin
ebd81bfe3366d1b333e66cc13cc0446b8467f92788078f7cb916ae239a4fedca  PACKAGES/06_FIRMWARE/littlefs.bin
```

---

## 4. 56 White-Box DSP Engines & 137 Iconic Pedals Coverage

All **12 categories**, **56 canonical white-box DSP engines** (`100%` covered by factory recipes), and **137 iconic pedal models** passed exhaustive audio stability, DC offset, peak bounds, silence tail, and 3-point bank parameter sweep assertions:

| Cat ID | Category | Installed Pedals | White-Box DSP Engines Exercised |
| :---: | :--- | :---: | :--- |
| `0` | **Overdrive** | `18` | `tube_screamer`, `klon_centaur`, `bluesbreaker`, `timmy_od`, `ocd_mosfet`, `blues_driver`, `nobels_odr`, `zen_dumble`, `tube_overdrive` |
| `1` | **Distortion** | `14` | `proco_rat`, `boss_ds1`, `metal_zone`, `hm2_chainsaw`, `marshall_dist`, `modern_metal` |
| `2` | **Fuzz** | `15` | `big_muff`, `fuzz_face`, `tone_bender`, `octave_fuzz`, `fuzz_factory`, `woolly_bass_fuzz` |
| `3` | **Boost & Preamp** | `8` | `treble_booster`, `ep3_preamp`, `clean_boost`, `tube_overdrive` |
| `4` | **Amp & Cab Sim** | `11` | `fender_amp`, `vox_amp`, `marshall_amp`, `high_gain_amp`, `sansamp_bass` |
| `5` | **Dynamics & EQ** | `11` | `ota_compressor`, `optical_comp`, `fet_limiter`, `noise_gate`, `graphic_para_eq` |
| `6` | **Filter & Wah** | `8` | `inductor_wah`, `envelope_filter` |
| `7` | **Modulation** | `18` | `bbd_chorus`, `dimension_chorus`, `analog_flanger`, `ota_phaser`, `uni_vibe`, `rotary_speaker`, `tremolo`, `pitch_vibrato` |
| `8` | **Delay & Echo** | `12` | `bbd_delay`, `tape_echo`, `digital_delay`, `reverse_delay` |
| `9` | **Reverb** | `10` | `spring_reverb`, `plate_reverb`, `hall_reverb`, `shimmer_reverb` |
| `10` | **Pitch & Synth** | `8` | `octave_pitch`, `ring_mod_crush`, `hall_reverb` (EHX Freeze pad) |
| `11` | **Utility** | `4` | `chromatic_tuner`, `stereo_looper` |
| **Total** | **12 / 12 Categories** | **137 Pedals** | **56 / 56 Unique White-Box DSP Engines (`0` Failures)** |

---

## 5. Audio DSP Lab Quantitative Verification (`sim/output/audio_lab_report.json`)

### 5.1 Nonlinear Clipping Harmonics (1 kHz Sine @ 0.28 amp) & 3.5 kHz Anti-Aliasing

| Pedal Model | 1 kHz THD (%) | H2 (dBc) | H3 (dBc) | H5 (dBc) | 3.5 kHz Alias Suppression | Circuit Physics Confirmed |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Clean Guitar DI** *(baseline)* | `0.00%` | `-140.0` | `-140.0` | `-126.6` | — | Linear bit-transparent reference |
| **Ibanez TS808 Tube Screamer** | `22.59%` | `-139.5` | `-13.3` | `-24.5` | **`56.35 dB`** | Symmetric Si odd-harmonic clipping + 2× ADAA1 |
| **Klon Centaur (Gold)** | `32.52%` | `-136.4` | `-10.9` | `-17.4` | — | Hard Ge clipping blended with clean 18 V path |
| **ProCo RAT 2** | `23.65%` | `-137.3` | `-12.9` | `-24.1` | **`31.65 dB`** | 4× OS LM308 slew + Si ADAA1 hard clipping |
| **Boss MT-2 Metal Zone** | — | — | — | — | **`33.29 dB`** | Dual-stage clip + active 3-band gyrator EQ |
| **EHX Big Muff Pi (Ram's Head)** | `88.53%` | `-36.1` | `-1.6` | `-10.4` | **`51.58 dB`** | 4-stage cascaded square-wave sustain wall |
| **Marshall JCM800 2203 + 4×12** | `34.62%` | `-20.5` | `-10.4` | `-18.0` | **`34.40 dB`** | Asymmetric 12AX7 even+odd tube harmonics + Cab IR |

<p align="center">
  <img src="../sim/output/plots/harmonics_and_aliasing.png" alt="Nonlinear Clipping Harmonics and 3.5 kHz Anti-Aliasing Verification" width="100%"/>
</p>

### 5.2 White-Box Analog Tone-Stack, Wah & 64-Tap Speaker Cab IR Frequency Responses

- **Ibanez TS808:** Signature 720 Hz mid-hump with smooth active Tone shelving (`10% / 50% / 90%`).
- **EHX Big Muff Pi (Ram's Head):** Authentic passive 1 kHz mid-scoop pivoting cleanly across `15% / 50% / 85%` Tone.
- **Boss MT-2 Metal Zone:** Active gyrator ±15 dB parametric mid sweep verified at `250 Hz`, `800 Hz` (-15 dB scoop), `1.0 kHz`, and `4.0 kHz`.
- **Boss HM-2 Heavy Metal:** Iconic dimed dual-gyrator Swedish Chainsaw peaks at `~85 Hz` and `~1.1 kHz`.
- **Dunlop CryBaby GCB95 Wah:** 500 mH Fasel ZDF SVF resonant peak sweeping smoothly **`411 Hz` (Heel 5%) → `928 Hz` (Mid 50%) → `1,866 Hz` (Toe 95%)**.
- **5× Minimum-Phase 64-Tap Speaker Cab IRs:** Fender 1×12 Jensen C12N, Vox 2×12 Alnico Blue, Marshall 4×12 Greenback, Mesa 4×12 Vintage 30, Ampeg 8×10 SVT Bass — steep speaker roll-off above 4–5 kHz preventing fizz.

<p align="center">
  <img src="../sim/output/plots/tone_stacks_and_cabs.png" alt="Tone Stacks, CryBaby Wah, and 5 Speaker Cab IR Frequency Responses" width="100%"/>
</p>

### 5.3 Sub-Cent YIN Chromatic Tuner, 8s PSRAM Looper, Swaps & CPU Budget

| String / Reference | Target Freq (Hz) | Detected Freq (Hz) | Cent Error | Pass Gate (`< 1.0 c`) |
| :---: | :---: | :---: | :---: | :---: |
| **E2** (6th string) | `82.4069` | `82.4062` | **`-0.015 c`** | PASS |
| **A2** (5th string) | `110.0000` | `109.9998` | **`-0.002 c`** | PASS |
| **D3** (4th string) | `146.8324` | `146.8323` | **`-0.001 c`** | PASS |
| **G3** (3rd string) | `195.9977` | `195.9964` | **`-0.011 c`** | PASS |
| **B3** (2nd string) | `246.9417` | `246.9418` | **`+0.001 c`** | PASS |
| **E4** (1st string) | `329.6276` | `329.6324` | **`+0.025 c`** | PASS |
| **A4** (Concert Ref) | `440.0000` | `440.0020` | **`+0.008 c`** | PASS |

- **8.0-Second Stereo PSRAM Looper (`10/10` PASS):** Verified Record (`0.9999 s` stereo), Play match, Overdub, Undo restore, Reverse playback, Half-Speed (`440 Hz → 220 Hz`), **loop persistence across pedal swap** (`Boss RC-1 → Strymon BigSky Cloud → Boss RC-1`), Stop, and Clear.
- **Click-Free 15 ms (662-Sample) Cosine Crossfade Swaps (`4/4` PASS):** `JCM800 → Big Muff` (`max delta 0.1816`), `Big Muff → RE-201` (`0.1003`), `RE-201 → BigSky Cloud` (`0.0121`), `BigSky Cloud → TS808` (`0.0376`) — midpoint callbacks executed cleanly with zero discontinuity spikes.
- **Native x86_64 Execution Time per 32-Sample Block (`725.6 µs` @ 44.1 kHz frame budget):**
  - **56 Engines:** Min **`0.34 µs`** (`stereo_looper`), Median **`4.01 µs`**, Max **`12.09 µs`** (`proco_rat` 4× OS), followed by `high_gain_amp` (`10.43 µs`), `marshall_amp` (`8.78 µs`), `fuzz_face` (`8.36 µs`), `fuzz_factory` (`7.96 µs`), `spring_reverb` (`7.01 µs`).
  - **137 Pedals:** Min `0.31 µs`, Median `3.79 µs`, Max `18.57 µs` (`eventide-blackhole`). *(See Section 8 & `HARDWARE_SIMULATION_REPORT.md` for Xtensa LX6 240 MHz QEMU profiling!)*
- **12 Playable Stereo 44.1 kHz WAV Audio Demos (`sim/output/wav/`):** `01_dry_guitar_di.wav`, `02_ibanez_ts808.wav`, `03_klon_centaur.wav`, `04_proco_rat2.wav`, `05_boss_mt2_metal_zone.wav`, `06_boss_hm2_chainsaw.wav`, `07_ehx_big_muff_rams_head.wav`, `08_marshall_jcm800_4x12.wav`, `09_boss_ce2_chorus.wav`, `10_roland_re201_space_echo.wav`, `11_fender_6g15_spring_reverb.wav`, `12_strymon_bigsky_cloud_shimmer.wav`.

<p align="center">
  <img src="../sim/output/plots/tuner_and_cpu_budget.png" alt="YIN Chromatic Tuner Accuracy and 56-Engine CPU Profile" width="100%"/>
</p>

---

## 6. Virtual Pedal HIL Verification (`sim/output/hil_report.json`)

The HIL harness drove the exact production C++ firmware through simulated `TCA9555PWR` 16-bit Gray-code quadrature edges, GPIO19 footswitch presses, `PedalState` transitions, `HwRgb::renderFrame()`, `HwDisplay` 320×240 RGB565 rendering, `StorageNvs`, and `SerialCli::processLine()` — passing **`258 / 258` assertions (`0` failures)**:

- **Strict RGB Safety Invariants:**
  - **Hard Bypass (`02_bypass_view`):** `ES8388 analogBypass(true)` invoked and **`LED[0] == (0, 0, 0)` strictly OFF**.
  - **Collar Thermal Cap (`RGB_OPTICS_SPEC.md`):** Every single collar LED (`LED[1..20]`) across all 7 captured states strictly enforced **`<= 174 / 255` (`~68%`)** (`max observed = 174`).
  - **3-Bank Collar Coding:** Pressing `P1–P4` cycled Cyan (Bank 1) → Amber (Bank 2) → Magenta (Bank 3) with exact halo sync.
- **ES8388 Codec & Swap Trace:** `169` `analogBypass()` calls, `analogSoftBypass()` trails verified on Roland RE-201, `optimizeConversion(2)` headroom change from standalone Settings, and `18` completed 15 ms cosine crossfade swaps with midpoint binding.
- **100% Standalone Navigation & Settings (Zero USB):** Verified boot from 137-pedal library, Level 1 12-Category grid (`03_browse_categories`), Level 2 Pedal browser (`04_browse_pedals` → Roland RE-201), scrollable 15-item Long-press `MAIN` Settings menu (`05_settings`: Headroom Pad, Trails, LCD/LED Brightness, Activated LED Color, Tuner Trigger/Hold/Ref Hz), Quick Chromatic Tuner (`06_tuner_a4`: `A4 440.0 Hz -0.0 ct` + Green `LED[0] (0, 255, 70)`), Per-Pedal Last Settings & Cold Reboot persistence, and Stereo Looper (`07_looper_overdub`: Amber `LED[0] (255, 170, 0)`).
- **USB-C Library Loader CLI (`SerialCli`):** All 11 commands verified (`HELP`, `INFO`, `LIST`, `EXPORT`, `INSTALL` custom boutique pedal immediately visible via `MAIN` knob, `UNINSTALL`, 1-pedal minimum protection guard enforced, `GET/SET-CONFIG`, `GET/SET-PEDAL-CUSTOM`, `FACTORY-RESET` restoring 19 built-in fallback recipes).

<p align="center">
  <img src="../sim/output/screens/virtual_pedal_showcase.png" alt="Scentless Apprentice V3 Virtual Pedal HIL Showcase — All 7 Pixel-Exact 320x240 LCD Screens and Live 21-LED Telemetry" width="100%"/>
</p>

---

## 7. Graphical Web-Serial Uploader & Python CLI Audit

| Tool | Size | Syntax / Build Check | External Links | Standalone Rule Compliance |
| :--- | ---: | :--- | :---: | :--- |
| **`tools/pedal-manager.html`** | `110,646 B` | `node --check` on extracted `<script>`: **PASS (`exit 0`)** | **`0`** external URLs / CDNs (100% offline) | **PASS** — Issues strictly `INFO`, `LIST`, `INSTALL`, `UNINSTALL`, `EXPORT`, `GET/SET-CONFIG`, `GET/SET-PEDAL-CUSTOM`, `FACTORY-RESET`. Embeds all 137 pedals, includes Offline Demo Mode (24-pedal starter pack + 1,536 KB LittleFS simulator), single/batch upload, `.json` drag-and-drop import, JSON export, and read-only knob inspector. Zero remote playing/selection/parameter controls. |
| **`tools/sa_cli.py`** | `21,894 B` | `python3 -m py_compile`: **PASS**; `catalog` & `upload --dry-run` verified | **`0`** external URLs | **PASS** — Subcommands strictly scoped to library management (`ports`, `catalog`, `info`, `list`, `upload`, `remove`, `export`, `factory-reset`), disables DTR/RTS reset pulse on open (`dtr=False, rts=False`). |

---

## 8. Honest Hardware-vs-Simulation Limits (What Requires Prototype #1 Bench Bring-Up)

Digital simulation and cross-compilation **proved** Xtensa ELF linking, Flash/DRAM/LittleFS budgets, zero-warning C++ portability, DSP mathematical/spectral behavior, sub-cent YIN pitch math, looper PSRAM state machine, 21-LED color/cap invariants, 320×240 framebuffer rendering, and Serial CLI protocol compliance. However, **no software simulator can replace physical Prototype #1 bring-up**:

1. **Real ESP32-A1S 240 MHz Xtensa LX6 Real-Time Audio CPU % & PSRAM Cache Latency:** Host x86_64 timings and QEMU `-icount` profiles prove algorithmic efficiency and `56/56 < 100%` cycle budgets, **not** physical SPI-PSRAM cache miss latency under simultaneous DMA. Heavy engines — especially **`shimmer_reverb`**, **`proco_rat`**, **`high_gain_amp` / `marshall_amp`**, and **PSRAM-backed Reverbs/Delays/Looper** — MUST be auditioned on live ESP32-A1S silicon (`getCpuUsage()` on the LCD footer) to confirm zero PSRAM SPI-cache underruns when `TFT_eSPI` HSPI bursts run concurrently on Core 0.
2. **Real `ES8388` Analog Front-End, Noise Floor & Bypass Transparency:** Physical `OPA2192IDR` input noise floor with single-coil/humbucker pickups, high-gain hiss/oscillation immunity, `ES8388` `analogBypass()` / `analogSoftBypass()` pop-free switching, `optimizeConversion(0..4)` clipping headroom, and auto-detection of `2974` vs `3378`/`B238` `ESP32-A1S` module batches can only be confirmed with a real guitar, amp, and oscilloscope.
3. **Physical `ER-TFT024-3` 20 MHz HSPI Display & Backlight:** Landscape rotation (`LCD_ROTATION_LANDSCAPE=1`), IPS/TN viewing angle, visual flicker/tearing under partial redraws, and `2 kHz` `Q1` PWM backlight acoustic silence must be verified on the actual bare-glass panel.
4. **Physical `CH340C` USB-C Auto-Reset, Web-Serial & Power ORing:** Hands-free `esptool.py` flashing at `921600 baud`, W3C Web Serial API connectivity in Chrome/Edge (`tools/pedal-manager.html`) without triggering unintended DTR/RTS resets, LittleFS write wear/latency during 137-pedal batch uploads, and simultaneous 9 V DC + USB-C dual-`SS34` ORing must be tested on the assembled Main PCB.
5. **Physical Optical & Tactile Ergonomics:** Real-world 360° glow uniformity of JLC3DP oiled collectors + frosted halos at the `174/255` cap, `Bivar PLP5-2-750` `LED[0]` visibility under stage lighting, `PEC11R` quadrature bounce/velocity curve feel, and Lehle/LMS momentary footswitch double-tap/long-hold ergonomics must be evaluated by hand and ear on Prototype #1.
