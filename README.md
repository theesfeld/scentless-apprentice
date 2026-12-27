# Scentless Apprentice (V2 Hardware · V3 Studio DSP & Firmware)

<p align="center">
  <img src="https://img.shields.io/badge/Controls-5%20Push--Encoders%20(4%20Param%20%2B%20Side%20Master)-0ea5e9?style=for-the-badge" alt="5 Push-Encoders"/>
  <img src="https://img.shields.io/badge/RGB%20Optics-21%20LEDs%20(5%20Unified%20Halos%20%2B%20Act)-ec4899?style=for-the-badge" alt="21 RGB LEDs"/>
  <img src="https://img.shields.io/badge/PCBA-Single--Side%20Top%20PCBA%20%C3%972-f59e0b?style=for-the-badge" alt="Single-Side Top PCBA x2"/>
  <img src="https://img.shields.io/badge/Tayda%201590BB-32%20CNC%20Features%20%2B%20UV-111827?style=for-the-badge" alt="32 Tayda CNC Features"/>
  <img src="https://img.shields.io/badge/3D%20Clearance-HITS%200%20%7C%2033%2F33%200.000%20mm%C2%B3-16a34a?style=for-the-badge" alt="3D Clearance 0 Hits"/>
  <img src="https://img.shields.io/badge/KiCad%20ERC-0%20Errors%20%7C%200%20Warnings-16a34a?style=for-the-badge" alt="ERC 0 Errors"/>
  <img src="https://img.shields.io/badge/KiCad%20DRC-0%20Errors%20%7C%200%20Unrouted-16a34a?style=for-the-badge" alt="DRC 0 Errors"/>
  <img src="https://img.shields.io/badge/V3%20Firmware-56%20White--Box%20Engines%20%7C%20137%20Pedals-7c3aed?style=for-the-badge" alt="V3 Firmware 56 Engines 137 Pedals"/>
  <img src="https://img.shields.io/badge/Audio%20Lab%20%26%20HIL-100%25%20PASS%20(217%2F217)-16a34a?style=for-the-badge" alt="Audio Lab and HIL 100% Pass"/>
</p>

> **Studio-Grade Multi-Effect Digital Guitar Pedal in a Standard 1590BB Enclosure (V2 Production Hardware · V3 White-Box DSP Firmware)**  
> **Core Engine (V3):** AI-Thinker `ESP32-A1S` V2.3 (`ES8388` 24-bit Stereo Codec + 8 MB PSRAM) running dual-core FreeRTOS DSP (adapted from Blackstomp) with **56 white-box analog-modeled DSP engines** (`ADAA1`, 2×/4× polyphase oversampling, KCL TMB tone stacks, ZDF SVF, 8×8 Hadamard FDN, 5× 64-tap Cab IRs, sub-cent YIN Tuner, 10 s persistent PSRAM Stereo Looper) and **137 iconic guitar & bass pedals across 12 categories** stored in a `1.50 MB` LittleFS library (`160`-model capacity)  
> **UI & Optics:** Bare-glass 2.4" `BuyDisplay ER-TFT024-3` (`320 × 240` ILI9341 4-wire SPI LCD, 50-pin FPC direct into Unified UI PCB) + **5 push-button rotary encoders** (**4 smooth live Parameter knobs `P1–P4`** across the top row directly above `4× 80 px` LCD gauge columns + **1 clicky 24-detent `MAIN` selector** to the left of the LCD) — all 5 wearing matching **`14.9 mm` matte black knurled aluminum knobs** surrounded by **5 unified seamless 360° color-changing RGB light-pipe halos (`20× SK6812-EC20`)** + **super-bright multi-color Activated LED (`LED[0]`, `21` RGB LEDs total)** + silent momentary footswitch  
> **Enclosure & Power:** Right-side-up Tayda 1590BB (`A-5880` Matte Black Sand Texture, **32 CNC features**), **100% Single-Sided Top-Only PCBA on BOTH boards**, tool-free 4-screw blank bottom lid for **5-second 9 V battery swaps**, automatic Boss 9 V DC priority over battery, and rear **USB-C** single-cable flashing & offline graphical pedal model uploader

<p align="center">
  <img src="FAB/RENDERS/01-hero-closed.png" alt="Scentless Apprentice V2 — Closed Studio Hero Render" width="100%"/>
</p>

---

## Plain-English Quick Start (How Everything Fits Together)

Never ordered a custom PCB or 3D-printed chassis before? Here is the entire build in plain English:

1. **You do NOT hand-solder tiny surface-mount parts — and BOTH boards are single-sided Top-Only PCBA.** JLCPCB builds **both PCBs pre-populated on the Top side only** (**180** machine-soldered SMT components total: `105` Top on the 4-layer Main PCB + `75` Top / `0` Bottom on the 2-layer Unified UI PCB, including the 50-pin Hirose LCD FPC ZIF socket!). You only reflow the `ESP32-A1S` module onto the Main PCB, hand-solder the 5 encoders (`F.Cu`) + 2 pin headers (`B.Cu`) onto the Unified UI PCB, fold the bare-glass LCD ribbon gently into its ZIF latch, and plug in zero-crimp harnesses.
2. **One 3D-printed drop-in bracket holds everything rock-solid (zero rattle).** The 2.4" `ER-TFT024-3` bare-glass screen, precision rear C-frame LCD spacer (`lcd-clamp.stl`), super-bright Activated LED light pipe, all 5 RGB knob light baffles, both PCBs, and the 9 V battery cradle all lock into a single black PA12-HP nylon carrier (`FAB/3D/chassis.stl`). Closing the blank 4-screw bottom plate gently compresses 1 mm foam strips to lock the stack tight — and **zero wires attach to the bottom plate**, so swapping a 9 V battery takes 5 seconds.
3. **100% Standalone On-Stage Operation (Zero USB Required to Play, Browse, or Configure):**
   - **Left clicky Master knob (`MAIN` / `ENC0`):** Turn to browse pedals in the active category; short-press to open the **12-Category Library Grid** (`Overdrive`, `Distortion`, `Fuzz`, `Boost & Preamp`, `Amp & Cab Sim`, `Dynamics & EQ`, `Filter & Wah`, `Modulation`, `Delay & Echo`, `Reverb`, `Pitch & Synth`, `Utility` — **137 iconic pedals pre-installed**, up to 160 slots!) → turn & press to hot-swap with a **15 ms click-free cosine crossfade**. **Long-press `MAIN`** to open the standalone **System Settings** screen (Input Headroom Pad, Delay/Reverb Trails, LCD/LED Brightness, Activated LED Stage Color, Reset Active Pedal).
   - **Top-row 4 smooth live Parameter knobs (`P1–P4` / `ENC1–ENC4`):** Aligned directly above the **4× `80 px` rotary gauge columns** on the 2.4" LCD for immediate hands-on tweaking. **Press any knob to cycle its virtual bank or mode switch** (up to **12 parameters** across 3 banks per pedal!) — its **glowing 360° RGB collar immediately changes color** (`Cyan` Bank 1 → `Amber` Bank 2 → `Magenta` Bank 3 → `Emerald/Slate` Toggle) to match the active column on screen.
   - **Silent Footswitch & Super-bright Activated LED (`LED[0]`):** Short-press toggles bypass (forcing `LED[0]` **completely dark `(0, 0, 0)`** on hard bypass, or engaging ES8388 soft-bypass Trails on Delay/Reverb); double-tap sets **Tap Tempo**; long-hold jumps straight into the **Sub-Cent Chromatic Tuner** (and controls Record/Play/Overdub/Stop/Undo/Clear when on the **10-Second Stereo Looper**).
4. **USB-C Strictly for Firmware Flashing & Graphical Pedal Model Uploading/Removing:** Plug a USB-C cable into the rear port to run the one-command flasher in **[`PACKAGES/06_FIRMWARE/`](PACKAGES/06_FIRMWARE/)** or open the 100% offline **Graphical Web-Serial Pedal Library Manager** (**[`tools/pedal-manager.html`](tools/pedal-manager.html)**) in Chrome/Edge to upload new iconic/custom `.json` pedal models or remove models from on-board LittleFS memory — safe even while a 9 V Boss PSU is connected.

---

## Table of Contents

1. [Visual Preview & Review Gallery](#1-visual-preview--review-gallery)
   - [V3 Studio DSP Firmware, 137 Iconic Pedals, Graphical USB-C Uploader & Audio Lab Proof](#v3-studio-dsp-firmware-137-iconic-pedals-graphical-usb-c-uploader--audio-lab-proof)
2. [Baby-Steps Ordering Guide ("Send-Out Map" — 6 Simple Stops)](#2-baby-steps-ordering-guide-send-out-map--6-simple-stops)
   - [Before You Order: Critical Alerts & Prototype #1 Cost Rollup](#before-you-order-critical-alerts--prototype-1-cost-rollup)
   - [Stop 1 — JLCPCB: Pre-Populated Single-Sided Top-Only PCBs (2 Boards)](#stop-1--jlcpcb-jlcpcbcom--pre-populated-single-sided-top-only-pcbs-2-boards)
   - [Stop 2 — JLC3DP: 3D-Printed Chassis & Unified Clear SLA RGB Optics (Combine with Stop 1!)](#stop-2--jlc3dp-jlc3dpcom--3d-printed-chassis--unified-clear-sla-rgb-optics-combine-with-stop-1)
   - [Stop 3 — Tayda Electronics: 1590BB Enclosure, 32-Feature CNC Drilling & UV Print](#stop-3--tayda-electronics-taydaelectronicscom--drilltaydakitscom)
   - [Stop 4 — Digi-Key: 5 Encoders, Light Pipe, Zero-Crimp Harnesses & Screws](#stop-4--digi-key-digikeycom-bom-upload)
   - [Stop 5 — Love My Switches: 5 Matching Matte Black Knobs, Sleeves & Compact Jacks](#stop-5--love-my-switches-lovemyswitchescom)
   - [Stop 6 — BuyDisplay Bare-Glass LCD, Pro Footswitch, ESP32-A1S, Inserts & Foam](#stop-6--buydisplay-bare-glass-lcd-pro-footswitch-esp32-a1s-inserts--foam)
3. [Step-by-Step Build, Bench Test & USB-C Flashing Guide](#3-step-by-step-build-bench-test--usb-c-flashing-guide)
   - [Phase 1: Receiving & Pre-Flight Inspection](#phase-1-receiving--pre-flight-inspection)
   - [Phase 2: Hand-Soldering, 50-Pin FPC Seating & Brass Heat-Set Inserts](#phase-2-hand-soldering-50-pin-fpc-seating--brass-heat-set-inserts)
   - [Phase 3: Open-Bench Power Bring-Up, V3 USB-C Flashing & Pedal Library Manager](#phase-3-open-bench-power-bring-up-v3-usb-c-flashing--pedal-library-manager)
   - [Phase 4: Exact Off-Board & Inter-Board Wiring Table](#phase-4-exact-off-board--inter-board-wiring-table)
   - [Phase 5: Mechanical Drop-In Assembly & 5-Second Battery Swap](#phase-5-mechanical-drop-in-assembly--5-second-battery-swap)
4. [Key Electrical & Mechanical Engineering Notes](#4-key-electrical--mechanical-engineering-notes)
5. [Scaling Prototype #1 to Commercial Production](#5-scaling-prototype-1-to-commercial-production)
6. [Honest Verification Summary (What Is Proved vs. What Requires Prototype #1)](#6-honest-verification-summary-what-is-proved-vs-what-requires-prototype-1)
7. [Repository File Map](#7-repository-file-map)

---

## 1. Visual Preview & Review Gallery

### Interactive 3D Assembly & Bracket Viewer (Three.js)
- **[`FAB/RENDERS/interactive-3d-preview.html`](FAB/RENDERS/interactive-3d-preview.html)** — Download and open directly in any web browser (zero server needed!) to orbit, zoom, drag the **0–100% Exploded View** slider, toggle **X-Ray Shell** and part layers, and click live **Pedal Mode / Press P1–P4** controls to preview all 5 glowing RGB collars and the 4-column 2.4" LCD stage UI.

### Blender Cycles 3D Renders ([`FAB/RENDERS/scentless-apprentice.blend`](FAB/RENDERS/scentless-apprentice.blend))

<table>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/02-exploded-assembly.png" alt="Exploded Assembly"/><br/>
      <b>02 — Multi-Layer Exploded Assembly (V2 Unified UI Stack)</b>
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/07-bracket-3d-parts.png" alt="3D-Printed Bracket and Clear SLA RGB Optics"/><br/>
      <b>07 — Drop-In PA12 Carrier, LCD Spacer Frame &amp; 5× Unified SLA RGB Optics</b>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/04-knobs-rgb-closeup.png" alt="5 Knobs and RGB Halos Close-Up"/><br/>
      <b>04 — 4 Live Param Knobs (Top) + Side Clicky Master &amp; 360° RGB Halos</b>
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/05-stomp-led-screen.png" alt="Stomp, Activated LED, and 2.4 inch 4-Column LCD"/><br/>
      <b>05 — Lehle Stomp, Crystal Activated LED &amp; 4-Column 2.4" Stage UI</b>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/03-bottom-open-battery.png" alt="Bottom Open Battery Swap"/><br/>
      <b>03 — Blank Bottom Cover Off (5-Second 9 V Battery Swap)</b>
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/06-back-usbc-dc.png" alt="Back Wall USB-C and 9V DC"/><br/>
      <b>06 — Rear Heel Wall (USB-C Flash/CLI &amp; Isolated 9 V DC)</b>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/08-inside-cutaway.png" alt="Internal Cutaway"/><br/>
      <b>08 — Shell-Hidden Interior Packaging Cutaway (ER-TFT024-3 + 180° FPC)</b>
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/pcb-main-front.png" alt="Main 4-Layer PCB Front"/><br/>
      <b>Main 4-Layer PCB (0 DRC Errors, 105 Top SMT, Solid L2 GND Plane)</b>
    </td>
  </tr>
</table>

### KiCad 7 Schematics & Routed PCB Plots

<table>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/schematic-main.png" alt="Main PCB Schematic"/><br/>
      <b><a href="FAB/RENDERS/schematic-main.png">Main PCB Schematic</a></b> (0 ERC Errors, 106 components)
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/schematic-ui.png" alt="Unified UI PCB Schematic"/><br/>
      <b><a href="FAB/RENDERS/schematic-ui.png">Unified UI PCB Schematic</a></b> (0 ERC Errors, 82 components)
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/pcb-ui-front.png" alt="Unified UI PCB Front"/><br/>
      <b><a href="FAB/RENDERS/pcb-ui-front.png">Unified UI PCB Front</a></b> (75 Top SMT: 20× LEDs, <code>U1</code>, 50-pin <code>J3</code> ZIF, <code>Q1</code> + 5× Encoders)
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/pcb-ui-back.png" alt="Unified UI PCB Back"/><br/>
      <b><a href="FAB/RENDERS/pcb-ui-back.png">Unified UI PCB Back</a></b> (0 SMT on B.Cu — Single-Sided Top PCBA! Hand-solder <code>J1</code> &amp; <code>J2</code> TH)
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/pcb-main-back.png" alt="Main PCB Back"/><br/>
      <b><a href="FAB/RENDERS/pcb-main-back.png">Main PCB Back</a></b> (0 Components on B.Cu — Single-Sided Top PCBA)
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/cad-uv-artwork.png" alt="Tayda UV Print V2 Artwork"/><br/>
      <b><a href="CAD/1590BB-uv-artwork.pdf">Tayda UV Print V2 Artwork</a></b> (<code>RDG_WHITE</code> + CMYK, P1–P4 + MAIN)
    </td>
  </tr>
</table>

### Enclosure CNC & 1:1 Manual Drill Blueprint

<p align="center">
  <img src="FAB/RENDERS/cad-drill-template.png" alt="Tayda 1590BB 1:1 CNC and Manual Drill Sheet" width="100%"/><br/>
  <b><a href="CAD/1590BB-drill.pdf">CAD/1590BB-drill.pdf</a></b> — All 32 Tayda CNC coordinates (<code>H1–H7</code>, 20× optical holes, <code>W1</code> at <code>+9.00, +3.50</code>, with mandatory <code>+0.40 mm</code> pre-coat oversize) + 100 mm calibration bar
</p>

### V3.1 Studio DSP Firmware, 137 Iconic Pedals, Built-In Muted Quick Tuner, Comprehensive Settings & 3-Tab USB-C Studio Manager

V3.1 upgrades the firmware on the exact same V2 hardware to a **56-engine white-box analog-modeled DSP suite** pre-loaded with **137 iconic guitar & bass pedals across 12 categories** (`1.50 MB` LittleFS library in atomic `/pedals.jsonl` using only `56 / 1536 KB = 3.6%`, up to `160` models on board):

- **Pre-Compiled Production Flash Bundle:** **[`PACKAGES/06_FIRMWARE/`](PACKAGES/06_FIRMWARE/)** — one-command USB-C flashers ([`flash.sh`](PACKAGES/06_FIRMWARE/flash.sh) for macOS/Linux, [`flash.bat`](PACKAGES/06_FIRMWARE/flash.bat) for Windows) + verified `bootloader.bin`, `partitions.bin`, `boot_app0.bin`, `firmware.bin` (`30.2%` Flash, `25.0%` RAM), and `littlefs.bin` (`137` pedals pre-packed) + baby-step [`README.md`](PACKAGES/06_FIRMWARE/README.md).
- **Always-On Built-In Muted Quick Chromatic Tuner (Option 3):** Selectable trigger (`HOLD` default / `2xTAP` / `OFF`), customizable Hold time (`500/650/850 ms`) & Double-Tap window (`300/400/500 ms`), A4 reference (`432–448 Hz`), strict `0.000 V` muted output (`MUTE` or `THRU`), works even with zero tuner models installed, and **single quick footswitch tap exits** restoring your exact previous pedal & bypass state.
- **15-Item On-Device System Settings & Per-Pedal Last Settings:** Long-press `MAIN` knob for a 100% standalone scrollable Settings menu (input pad, trails, tuner trigger/timings/mute/A4 ref, tap tempo, `Remember Last Settings: ON/OFF`, LCD/LED brightness, Global LED override, per-pedal custom Activated LED color, `Save As Default`, `Reset Active Pedal`). Every tweaked pedal's last knob positions automatically persist across swaps & power cycles in atomic LittleFS `/last_params.jsonl`, and global settings commit atomically in one `cfg_v4` NVS blob.
- **100% Offline 3-Tab Graphical USB-C Studio Manager:** **[`tools/pedal-manager.html`](tools/pedal-manager.html)** (`221 KB`, zero external CDN dependencies) — open in Chrome/Edge to connect over Web-Serial (`115200 baud`) or explore immediately in **Offline Demo Mode**:
  1. **Tab 1 — Pedal Library:** Search all 137 iconic pedals, upload/remove models, batch-load a Starter Pack, or drag-and-drop custom `.json` recipes.
  2. **Tab 2 — Pedal Defaults, Last Settings & Custom LED Colors:** Inspect live knob ranges/labels, pick a custom per-pedal Activated LED color, edit factory defaults or last-used knob positions, and save/reset per pedal.
  3. **Tab 3 — Global Device Settings & Firmware Guide:** Configure footswitch tuner triggers, hold/double-tap timings, A4 ref, trails, input pad, LCD/LED brightness, and follow the step-by-step flashing guide (plus Python CLI **[`tools/sa_cli.py`](tools/sa_cli.py)**). *All playing, browsing, settings, colors, and tuning remain 100% standalone on the pedal without USB!*
- **Full Quantitative Firmware, SPICE & ESP32 QEMU Verification Reports:** **[`docs/FIRMWARE_QA_REPORT.md`](docs/FIRMWARE_QA_REPORT.md)** & **[`docs/HARDWARE_SIMULATION_REPORT.md`](docs/HARDWARE_SIMULATION_REPORT.md)** — **9/9 V3.1 QA gates PASS**, **258/258 Virtual Pedal HIL assertions**, **56/56 engines & 137/137 pedals** verified (`0` NaNs/Infs), **real ESP32 Xtensa LX6 QEMU Phase 1 + Phase 2 cold-reboot persistence PASS (`0` panics, `0` WDT)**, **`ngspice-42` `18/18` PASS**, plus **12 playable stereo 44.1 kHz WAV audio demos** in **[`sim/output/wav/`](sim/output/wav/)**.

| Category (`12`) | Count | Iconic Pedals Included in Factory LittleFS Library (`137` Total) |
| :--- | :---: | :--- |
| **Overdrive** | `18` | Ibanez TS808 / TS9, Boss SD-1, Maxon OD808, EQD Plumes, Klon Centaur (Gold), EHX Soul Food, Wampler Tumnus, Marshall Bluesbreaker, AnalogMan King of Tone, JHS Morning Glory, Paul Cochrane Timmy, Vemuram Jan Ray, Fulltone OCD v1.4, Boss BD-2, Nobels ODR-1, Hermida Zendrive, BK Butler Tube Driver |
| **Distortion** | `14` | ProCo RAT 2 / Turbo / Dirty / Whiteface, Boss DS-1 / Keeley Ultra, Boss MT-2 Metal Zone, Boss HM-2 Heavy Metal, Marshall Guv'nor, MI Audio Crunch Box, Friedman BE-OD, Revv G3, Horizon Precision Drive, MXR Distortion+ |
| **Fuzz** | `15` | EHX Big Muff Pi (Triangle, Ram's Head, Green Russian, Op-Amp, Civil War, Bass), Fuzz Face (Ge & Si), Tone Bender MkII / MkIII, Tycobrahe Octavia, Univox SuperFuzz, Foxx Tone Machine, Z.Vex Fuzz Factory & Woolly Mammoth |
| **Boost & Preamp** | `8` | Dallas Rangemaster, Xotic EP Booster, Maestro EP-3 Preamp, MXR Micro Amp, TC Spark Booster, Keeley Katana, Benson Preamp, Boss FA-1 FET |
| **Amp & Cab Sim** | `11` | Fender '65 Twin / '59 Bassman / '65 Deluxe, Vox AC30 Top Boost, Marshall 1959 Plexi / JCM800 2203, Mesa Dual Rectifier, Peavey 5150, Soldano SLO-100, Tech 21 SansAmp Bass DI, Darkglass Microtubes B7K *(5× 64-tap Cab IRs)* |
| **Dynamics & EQ** | `11` | MXR Dyna Comp, Ross Comp, Keeley Comp+, Teletronix LA-2A, Diamond CPR-1, Urei 1176, Origin Cali76, ISP Decimator II, Boss NS-2, Boss GE-7, MXR 10-Band EQ |
| **Filter & Wah** | `8` | Dunlop CryBaby GCB95, Vox V847, Fulltone Clyde Deluxe, Dunlop Auto-Q, Mu-Tron III, EHX Q-Tron+, Boss AW-3, DOD FX25B |
| **Modulation** | `18` | Boss CE-1 / CE-2 / DC-2 / BF-2 / VB-2, EHX Small Clone / Electric Mistress / Small Stone, Walrus Julia, MXR M117R / Phase 90 (Script & Block), Strymon Deco TZF, Mu-Tron Bi-Phase, Shin-Ei Uni-Vibe, Leslie 122 Rotary, Fender Blackface Opto & Brownface Harmonic Tremolo |
| **Delay & Echo** | `12` | Boss DM-2 / DD-3 / DD-7 Reverse, EHX Deluxe Memory Man, MXR Carbon Copy, Roland RE-201 Space Echo, Maestro EP-3 Tape, Strymon El Capistan / TimeLine, TC 2290, Danelectro Back Talk, Montreal Assembly Count to 5 |
| **Reverb** | `10` | Fender 6G15 Spring, SurfyBear Metal Spring, EMT 140 Plate, UA Golden Plate, Lexicon 224 Hall, Strymon BigSky Hall & Cloud, Boss RV-6 Room, Eventide Blackhole, Neunaber Immerse Shimmer |
| **Pitch & Synth** | `8` | EHX POG2 / Freeze, Boss OC-2 / SYB-5, DigiTech Whammy IV, Eventide MicroPitch, Moogerfooger MF-102 Ring Mod, Meris Ottobit Jr. |
| **Utility** | `4` | TC Electronic PolyTune 3 & Boss TU-3 (`< 0.03 c` YIN Tuner + Always-On Quick Tuner), Boss RC-1 & TC Ditto+ (`8.0 s` persistent PSRAM Stereo Looper) |

<p align="center">
  <img src="sim/output/screens/virtual_pedal_showcase.png" alt="Scentless Apprentice V3.1 Virtual Pedal HIL Showcase — 7 Pixel-Exact 320x240 LCD Screens and 21-LED Telemetry" width="100%"/><br/>
  <b>Pixel-Exact 320×240 ILI9341 LCD Framebuffers &amp; Live 21-LED Telemetry (Virtual Pedal HIL — 258/258 PASS + Real ESP32 QEMU Cold-Reboot Verified)</b>
</p>

<table>
  <tr>
    <td align="center" width="50%">
      <img src="sim/output/plots/harmonics_and_aliasing.png" alt="Nonlinear Clipping Harmonics and 3.5 kHz Anti-Aliasing"/><br/>
      <b><a href="sim/output/plots/harmonics_and_aliasing.png">1 kHz Clipping Harmonics (THD) &amp; 3.5 kHz Aliasing Suppression (31.6–56.4 dB)</a></b>
    </td>
    <td align="center" width="50%">
      <img src="sim/output/plots/tone_stacks_and_cabs.png" alt="White-Box Tone Stacks, Wah and 5 Speaker Cab IRs"/><br/>
      <b><a href="sim/output/plots/tone_stacks_and_cabs.png">White-Box Tone Stacks, CryBaby Wah (411→1866 Hz) &amp; 5× 64-Tap Cab IRs</a></b>
    </td>
  </tr>
  <tr>
    <td align="center" colspan="2">
      <img src="sim/output/plots/tuner_and_cpu_budget.png" alt="YIN Sub-Cent Chromatic Tuner and 56-Engine CPU Budget" width="82%"/><br/>
      <b><a href="sim/output/plots/tuner_and_cpu_budget.png">YIN 6-String Chromatic Tuner (&lt; 0.03 cents error) &amp; 56-Engine Native Host CPU Profile</a></b>
    </td>
  </tr>
</table>

---

## 2. Baby-Steps Ordering Guide ("Send-Out Map" — 6 Simple Stops)

Everything needed to build Prototype #1 comes from **6 simple vendor stops** — and every single file you need to upload is pre-bundled by vendor inside **[`PACKAGES/`](PACKAGES/)**:

| Ready-to-Upload Folder | Vendor Website | What's Inside |
| :--- | :--- | :--- |
| **[`PACKAGES/01-JLCPCB-PCBs/`](PACKAGES/01-JLCPCB-PCBs/)** | [jlcpcb.com](https://jlcpcb.com/) | `01A-Main-Board-4Layer-TopPCBA/` & **`01B-UI-PCB-2Layer-Top-PCBA/`** (Gerber ZIPs + BOM + CPL + exact Top-Only settings) |
| **[`PACKAGES/02-JLC3DP-3D-Prints/`](PACKAGES/02-JLC3DP-3D-Prints/)** | [jlc3dp.com](https://jlc3dp.com/) | Pre-sorted by exact surface finish (`PA12-HP-Black-MJF/`, `8001-SLA-Glossy-Oiled/` ×5, `8001-SLA-Matte-Frosted-NO-Oil/` ×5, `Shortcut-Single-Plate/` 10 shells) |
| **[`PACKAGES/03-Tayda-Enclosure-CNC-UV/`](PACKAGES/03-Tayda-Enclosure-CNC-UV/)** | [drill.taydakits.com/dashboard](https://drill.taydakits.com/dashboard) | Single-page **`1590BB-uv-SideA.pdf`** (+ optional Side B/C/E PDFs), 32-feature copy-paste CNC table, `holes.csv`, 1:1 drill PDF, DXFs |
| **[`PACKAGES/04-DigiKey-Upload/`](PACKAGES/04-DigiKey-Upload/)** | [digikey.com/en/mylists](https://www.digikey.com/en/mylists) | `digikey-upload.csv` (15 live-verified `-ND` SKUs, `$35.62` core, 1-click upload) |
| **[`PACKAGES/05-Mouser-Backup-Upload/`](PACKAGES/05-Mouser-Backup-Upload/)** | [mouser.com/en/bomtool](https://www.mouser.com/en/bomtool/) | `mouser-upload.csv` (11 live-verified Mouser backup/alt SKUs) |
| **[`PACKAGES/06-Direct-Order-Links/`](PACKAGES/06-Direct-Order-Links/)** | Direct vendor checkouts | [`ORDER_LINKS_CHECKLIST.md`](PACKAGES/06-Direct-Order-Links/ORDER_LINKS_CHECKLIST.md) — every live-verified direct product URL |
| **[`PACKAGES/06_FIRMWARE/`](PACKAGES/06_FIRMWARE/)** | *(Pre-Compiled V3 Binaries)* | One-command [`flash.sh`](PACKAGES/06_FIRMWARE/flash.sh) / [`flash.bat`](PACKAGES/06_FIRMWARE/flash.bat) + `bootloader.bin`, `partitions.bin`, `boot_app0.bin`, `firmware.bin` & `littlefs.bin` (137 pedals!) |

> **Pro Tip — Order in Lead-Time Order:** Place **Stop 3 (Tayda CNC/UV, ~10–15 business days)**, **BuyDisplay `ER-TFT024-3` (~7–14 days)**, and **`ESP32-A1S` V2.3 (`ES8388`) in Stop 6 (~7–14 days)** first, then **Stops 1 + 2 together in one JLCPCB cart (~5–8 business days)** to save `~$15–$20` on shipping, and finally **Stops 4, 5, and remaining Stop 6 items (~2–5 business days)**.

### Complete BOM Package Files (`BOM/`)
- **[`BOM/scentless-apprentice-bom.xlsx`](BOM/scentless-apprentice-bom.xlsx)** — 6-tab Excel master workbook (`Summary & Cost`, `Full Master BOM`, `Off-Board Order Sheet`, `Main PCBA (LCSC)`, `UI PCBA (LCSC)`, `Vendor Split`)
- **[`BOM/scentless-apprentice-bom.csv`](BOM/scentless-apprentice-bom.csv)** — Unified master BOM (Sections A–E, 99 lines)
- **[`BOM/other-vendors-cart.md`](BOM/other-vendors-cart.md)** — Printable checkout checklist with live-verified direct product links
- **[`BOM/digikey-upload.csv`](BOM/digikey-upload.csv)** & **[`BOM/mouser-upload.csv`](BOM/mouser-upload.csv)** — Direct BOM-uploader CSVs

### Before You Order: Critical Alerts & Prototype #1 Cost Rollup

1. **`ESP32-A1S` (`U6`) MUST be V2.3 (`ES8388` codec):** LCSC `C277945` is out of stock, so `U6` is **DNP** on the Main PCB. Order **2 pcs** (1 build + 1 spare) externally and confirm the vendor explicitly ships **`ES8388` (V2.3)** — **NEVER** legacy `AC101` (V1.3)!
2. **BuyDisplay `ER-TFT024-3` — Select "No Touch Panel" (`$5.31`):** V2 uses a bare-glass 2.4" ILI9341 TFT whose 50-pin `0.50 mm` FPC folds gently 180° directly into the pre-soldered Hirose `FH12-50S-0.5SH(55)` ZIF (`J3`) on the Unified UI PCB!
3. **BOTH PCBs Are 100% Single-Sided Top-Only PCBA:** Select **`Assemble top side`** on JLCPCB for **both** the 4-layer Main PCB (`105` Top / `0` Bottom) AND the 2-layer Unified UI PCB (`75` Top / `0` Bottom)! Zero double-sided assembly fees!
4. **Two Different Clear SLA Finishes at JLC3DP (Unified Size for All 5 Knobs — Do NOT Mix!):** Order **`rgb-collector.stl` (Qty 5)** with **Sanded + Clear Oil Spray** (glossy high-TIR light piping) and **`rgb-halo.stl` (Qty 5)** with **Matte / Sanded ONLY — NO Clear Oil!** (velvety Ø18.2 mm 360° diffuse glow).
5. **Exact Tayda SKUs:** Enclosure = **`A-5880`** (Matte Black Sand Texture 1590BB; note `A-5164` is bare unfinished aluminum, while Tayda's 1590BB service SKUs use the `A-5164-CST-DR1` / `A-5164-CST-UV1` prefix). **NEVER** add `A-5849` (Lawn Green 1590B) or `A-5865` (125B Matte Dark Gray).
6. **Fastener Length (`M2.5 × 6 mm` Everywhere):** Use `M2.5 × 6 mm` screws for all **9×** heat-set inserts (**`4×` Unified UI PCB `UH1–UH4`** + **`5×` Main PCB `MH1–MH5`**). Never use longer screws!

| Stop | Vendor | Verified 1-Pedal Core | Proto #1 Outlay (Incl. MOQ) | Lead Time / Quote Notes |
| :---: | :--- | :---: | :---: | :--- |
| **1** | **JLCPCB** (2 Top-Only PCBs + PCBA) | `$7.84` *(verified actives/ZIF)* | `$15.68` *(2-board PCBA min)* | + Live PCB fab quote (5-board MOQ), 44 passive lines & Extended feeder fees |
| **2** | **JLC3DP** (PA12 + 5×/5× 8001 SLA) | *Live Quote* | *Live Quote* | **Ship in same cart as Stop 1** (~5–8 business days combined) |
| **3** | **Tayda** (`A-5880` + 32-feat CNC + UV) | `$18.48` | `$18.48` | + `~$3` cutout milling surcharge (`W1` + `W_USB`); ~10–15 business days |
| **4** | **Digi-Key** (`digikey-upload.csv`) | `$34.22` | `$35.62` | 15 live-verified SKUs (5 encoders, 2× PH8 cables, screws, feet); 2–3 business days |
| **5** | **Love My Switches** | `$20.21` | `$20.21` | `5×` Pantherkill + `5×` sleeves + Lumberg jacks/DC (+`$2.70` opt budget FS); 3–5 days |
| **6** | **BuyDisplay + Lehle + Inserts + A1S + Foam** | `$19.88` *(priced)* | `$31.70` *(priced)* | BuyDisplay `$5.31`, Lehle `$13.40`, CNC Kitchen 100-pk `$12.99` (`$1.17`/pedal) + external `ESP32-A1S` (`~$10–$15` ea ×2) + EPDM foam (`~$6–$10`) |
| — | **Verified Priced Core Subtotal** | **`$100.63`** | **`$121.69`** | *Excludes live JLCPCB/JLC3DP quotes, external ESP32-A1S, EPDM foam, optional wire/lid screws & shipping* |

---

### Stop 1 — JLCPCB (`jlcpcb.com`) — Pre-Populated Single-Sided Top-Only PCBs (2 Boards)

Go to **[jlcpcb.com](https://jlcpcb.com/)** and add **both boards** from **`PACKAGES/01-JLCPCB-PCBs/`** to your cart (do **not** check out until you add Stop 2's 3D prints to the same cart!).

#### Board 1: Main Audio / DSP / Power PCB (`81.0 × 82.5 mm` with 9 V battery cutout)
1. Click **Add Gerber File** and upload:
   - **`PACKAGES/01-JLCPCB-PCBs/01A-Main-Board-4Layer-TopPCBA/scentless-apprentice-main-gerbers.zip`**
2. Select these exact fabrication settings:
   - **Layers:** `4`
   - **Layer Stackup:** **`JLC04161H-7628`** *(mandatory for solid L2 GND plane and USB-C 90 Ω impedance)*
   - **PCB Thickness:** `1.6 mm`
   - **PCB Qty:** `5` *(standard MOQ)*
   - **PCB Color:** `Matte Black` *(or `Black`)*
   - **Surface Finish:** **`ENIG-RoHS`** *(recommended for flat hand-reflow of the castellated `ESP32-A1S`)* or `LeadFree HASL`
3. Toggle **PCB Assembly** → **ON**:
   - **Assembly Side:** **`Assemble top side`** *(100% Single-Sided Top PCBA — `105` Top / `0` Bottom)*
   - **PCBA Qty:** `2` *(minimum; gives you 1 build + 1 spare)*
   - **Confirm Parts Placement:** Check **Yes**
4. Click **Next** and upload:
   - **BOM File:** **`PACKAGES/01-JLCPCB-PCBs/01A-Main-Board-4Layer-TopPCBA/JLCPCB_BOM_main.csv`** *(52 unique LCSC parts, 105 Top placements)*
   - **CPL File:** **`PACKAGES/01-JLCPCB-PCBs/01A-Main-Board-4Layer-TopPCBA/JLCPCB_CPL_main.csv`**
5. Verify in JLCPCB's 3D DFM viewer:
   - **`U6` (`ESP32-A1S`) is intentionally DNP** (empty castellated pads — you will reflow it yourself in Phase 2!).
   - Verify pin-1 dot orientations on `U1` (`LMR51430XFDDCR`), `U2` (`TLV1117LV33DCYR`), `U3` (`USBLC6-2SC6`), `U4` (`CH340C`), `U5` (`OPA1678IDR`), `U7` (`SN74AHCT1G125DBVR`), electrolytic caps, and the pin-1 corner notch on **`D6` (`WS2812B-B-V6`)**.
6. Click **Save to Cart**.

#### Board 2: Unified UI / RGB / LCD-FPC PCB (`82.0 × 69.5 mm`)
1. Start a new PCB quote, click **Add Gerber File**, and upload:
   - **`PACKAGES/01-JLCPCB-PCBs/01B-UI-PCB-2Layer-Top-PCBA/scentless-apprentice-ui-gerbers.zip`**
2. Select these exact fabrication settings:
   - **Layers:** `2`
   - **PCB Thickness:** `1.6 mm`
   - **PCB Qty:** `5`
   - **PCB Color:** **`Matte Black`** *(critical: absorbs stray light outside the 5 baffle chambers)*
   - **Silkscreen:** **`White`** *(critical: white reflective silkscreen rings inside all 5 LED chambers boost halo brightness!)*
   - **Surface Finish:** **`ENIG-RoHS`** *(recommended for the fine `0.50 mm`-pitch `J3` Hirose FPC ZIF)* or `LeadFree HASL`
3. Toggle **PCB Assembly** → **ON**:
   - **Assembly Side:** **`Assemble top side`** *(100% SINGLE-SIDED TOP PCBA! All `75` SMT parts sit on `F.Cu` and `0` on `B.Cu` — saving double-sided assembly cost!)*
   - **PCBA Qty:** `2`
   - **Confirm Parts Placement:** Check **Yes**
4. Click **Next** and upload:
   - **BOM File:** **`PACKAGES/01-JLCPCB-PCBs/01B-UI-PCB-2Layer-Top-PCBA/JLCPCB_BOM_ui.csv`** *(11 unique LCSC parts, 75 Top placements)*
   - **CPL File:** **`PACKAGES/01-JLCPCB-PCBs/01B-UI-PCB-2Layer-Top-PCBA/JLCPCB_CPL_ui.csv`**
5. Verify in JLCPCB's 3D DFM viewer:
   - **Top side (`75` parts):** `20× SK6812-EC20` (`D1–D20`, corner notches matching pin-1 markers), `U1` (`TCA9555PWR`), `C1` (`47 µF / 16 V`), **`J3` (`Hirose FH12-50S-0.5SH(55)` `C202116`, mouth facing RIGHT `+X_kb`, Pin 1 at Heel-Top)**, `Q1` (`AO3400A`), `4× 100 Ω` (`R17–R20`), `16× 10 kΩ` (`R1–R16`), `1× 100 kΩ` (`R21`), `15× 10 nF`, `14× 100 nF`, and `1× 10 µF`.
   - **Bottom side (`0` SMT parts):** Completely clear of SMT!
   - **7 Through-Hole parts are intentionally DNP** for hand-soldering in Phase 2: `SW1–SW4` smooth + `SW5` clicky encoders (`F.Cu`) and **`J1` & `J2`** (`B8B-PH-K-S` on `B.Cu`).
6. Click **Save to Cart** — then go straight to **Stop 2** before paying!

---

### Stop 2 — JLC3DP (`jlc3dp.com`) — 3D-Printed Chassis & Unified Clear SLA RGB Optics (Combine with Stop 1!)

Log into **[jlc3dp.com](https://jlc3dp.com/)** with the **same JLCPCB account** so these ship in the exact same box as your PCBs. All files are pre-sorted by finish inside **`PACKAGES/02-JLC3DP-3D-Prints/`**:

#### Part A: Opaque Black Mechanical Carrier & LCD Spacer (`PA12-HP-Black-MJF/`)
Upload both files and select **`MJF` → `PA12-HP Nylon` → `Dyed Black`** *(matte black, 100% light-tight, `> 170 °C` HDT; Black PETG FDM is an acceptable budget fallback)*:

| Upload File | Qty | Material & Finish | Role |
| :--- | :---: | :--- | :--- |
| **`PACKAGES/02-JLC3DP-3D-Prints/PA12-HP-Black-MJF/chassis.stl`** | **1** | **`PA12-HP Nylon` (MJF, Dyed Black)** | Anti-rattle drop-in carrier (`81.50 × 28.60 × 85.70 mm`): 5 light-baffle chambers (`ENC0` + `ENC1–ENC4`), `ER-TFT024-3` bare-glass ceiling cradle, Activated LED chimney, shifted 9 V battery pocket, 4× UI + 5× Main M2.5 bosses, bottom EPDM rails |
| **`PACKAGES/02-JLC3DP-3D-Prints/PA12-HP-Black-MJF/lcd-clamp.stl`** | **1** | **`PA12-HP Nylon` (MJF, Dyed Black)** | `4.8 mm` rear C-frame spacer (`42.00 × 4.80 × 58.30 mm`) seating `ER-TFT024-3` gently against the 0.50 mm ceiling gasket against Unified UI PCB `F.Cu` with wide-open FPC/ZIF bay |

#### Part B: Unified Clear SLA RGB Light Pipes & 360° Halos (`8001 Transparent Resin`)

All **5 encoders** (`MAIN` + `P1–P4`) share **one unified optical geometry**! Choose **Option A (Recommended)** or **Option B (1-Plate Prototype Shortcut)**:

- **Option A — Individual Unified Parts with Exact Factory Finishes (Recommended!):**

| Upload File | Qty | Material | Surface Finish (**DO NOT MIX!**) | Role |
| :--- | :---: | :--- | :--- | :--- |
| **`PACKAGES/02-JLC3DP-3D-Prints/8001-SLA-Glossy-Oiled/rgb-collector.stl`** | **5** | **`8001 Transparent Resin` (SLA)** | **`Sanded + Clear Oil Spray`** *(glossy!)* | Unified high-TIR 4-leg internal light collectors for **all 5 knobs** (`MAIN` + `P1–P4`) |
| **`PACKAGES/02-JLC3DP-3D-Prints/8001-SLA-Matte-Frosted-NO-Oil/rgb-halo.stl`** | **5** | **`8001 Transparent Resin` (SLA)** | **`Sanded / Matte ONLY — NO Clear Oil!`** | Unified velvety frosted `Ø18.2 mm` 360° V-prism halo rings for **all 5 knobs** (`MAIN` + `P1–P4`) |

- **Option B — Single-Plate Prototype Shortcut:**
  - Upload **`PACKAGES/02-JLC3DP-3D-Prints/Shortcut-Single-Plate/rgb-optics-plate.stl`** (`Qty: 1`, `10` optical bodies = 5 collectors + 5 halos) in **`8001 Transparent Resin` (SLA) — Sanded / Matte ONLY**.
  - After it arrives, separate the 10 pieces and brush **clear gloss acrylic lacquer ONLY onto the 5 internal collectors**, leaving the 5 external halo rings matte frosted.

Now **check out Stops 1 + 2 together** in your combined JLCPCB cart!

---

### Stop 3 — Tayda Electronics (`taydaelectronics.com` + `drill.taydakits.com`)

Order the enclosure, **32-feature** CNC drilling, and UV artwork together in one job using **`PACKAGES/03-Tayda-Enclosure-CNC-UV/`**:

1. Open the **Tayda Box Tool Dashboard**: **[drill.taydakits.com/dashboard](https://drill.taydakits.com/dashboard)**
2. Start a new **1590BB** custom enclosure order (Portrait orientation, right-side up, blank lid on bottom):
   - **Enclosure (`1×`):** **`A-5880`** — [1590BB Matte Black Sand Texture](https://www.taydaelectronics.com/matte-black-sand-texture-1590bb-style-aluminum-diecast-enclosure.html) (**`$8.99`**, includes blank bottom lid & 4× `#6-32` screws). *(Note: `A-5164` is the bare unfinished aluminum version, while Tayda's CNC/UV service SKUs use the `A-5164-CST-*` prefix.)*
   - **CNC Drilling Service (`1×`):** **`A-5164-CST-DR1`** — [1590BB Custom Drill Service](https://www.taydaelectronics.com/1590bb-custom-drill-enclosure-service.html) (**`$4.50`** base + `~$3` cutout milling surcharge for `W1` LCD rect & `W_USB` oval; 32 features is well under Tayda's 40-point base cap!).
     - Copy-paste all **32 features** (`H1..H7`, `20×` optical holes `O0..O4`, `W1` `ER-TFT024-3` at `(+9.00, +3.50)`, `J_DC`, `W_USB`, `J_OUT`, `J_IN`) verbatim from **[`PACKAGES/03-Tayda-Enclosure-CNC-UV/TAYDA_DRILL_AND_UV_GUIDE.md`](PACKAGES/03-Tayda-Enclosure-CNC-UV/TAYDA_DRILL_AND_UV_GUIDE.md)** (also in **[`CAD/holes.csv`](CAD/holes.csv)**).
     - **Important:** Every diameter ALREADY includes Tayda's mandatory **`+0.40 mm` pre-coat powder-coat oversize** (`Ø7.60 mm` M7 encoders, `Ø10.00 mm` 3/8-32 jacks, `Ø12.90 mm` footswitch, `Ø13.10 mm` DC jack, `Ø4.40 mm` Bivar pipe, `Ø3.20 mm` optical holes). **Do NOT add another `+0.40 mm`!**
   - **UV Printing Service (`1×`):** **`A-5164-CST-UV1`** — [1590BB Side A UV Printing Service](https://www.taydaelectronics.com/1590bb-uv-printing-service.html) (**`$4.99`**).
     - Upload the ready-to-go **single-page** **`PACKAGES/03-Tayda-Enclosure-CNC-UV/1590BB-uv-SideA.pdf`** (`90.00 × 115.50 mm` Portrait, `WHITE` `RDG_WHITE` spot underbase + `CMYK`, 100% vector outlines, zero live fonts, `P1–P4` + `MAIN` labels + `← OUT` / `IN →` arrows).
     - *(Optional wall labels: individual single-page PDFs `1590BB-uv-SideB.pdf`, `1590BB-uv-SideC.pdf`, and `1590BB-uv-SideE.pdf` are also ready in the same folder if you add Side B/C/E UV printing.)*
     - Pre-flight the PDF in Tayda's PDF Analyzer tool (`pdfman` / `pdfman`) and verify the 2D unfolded box preview before paying.
   - **SKU Warning:** **NEVER** add `A-5849` (Lawn Green 1590B) or `A-5865` (125B Matte Dark Gray) to your cart!

> **Drilling by Hand or Using a Local CNC Shop Instead?**  
> Use **[`PACKAGES/03-Tayda-Enclosure-CNC-UV/1590BB-drill.pdf`](PACKAGES/03-Tayda-Enclosure-CNC-UV/1590BB-drill.pdf)** (1:1 printable drill template with a `100 mm` calibration ruler bar), **[`1590BB-top.dxf`](PACKAGES/03-Tayda-Enclosure-CNC-UV/1590BB-top.dxf)**, **[`1590BB-walls.dxf`](PACKAGES/03-Tayda-Enclosure-CNC-UV/1590BB-walls.dxf)**, and **[`holes.csv`](PACKAGES/03-Tayda-Enclosure-CNC-UV/holes.csv)**.

---

### Stop 4 — Digi-Key (`digikey.com` BOM Upload)

1. Go to **[Digi-Key BOM Manager](https://www.digikey.com/en/mylists)** (or **Fast Add**).
2. Upload **`PACKAGES/04-DigiKey-Upload/digikey-upload.csv`** — **15 live-verified `-ND` SKUs (`$35.62` core subtotal)**, zero overlap with Love My Switches:

| Qty | Digi-Key SKU | MPN | What It Is |
| :---: | :--- | :--- | :--- |
| **1** | `PEC11R-4220F-S0024-ND` | `PEC11R-4220F-S0024` | **Clicky** 24-detent + push Master Encoder (`SW5` / `ENC0`, left of LCD) |
| **4** | `PEC11R-4020F-S0024-ND` | `PEC11R-4020F-S0024` | **Smooth** 0-detent + push Param Encoders (`SW1–SW4` / `ENC1–ENC4`, top row `P1–P4`) |
| **1** | `492-1308-ND` | `PLP5-2-750` | **Bivar `PLP5-2-750`** `19.05 mm` (`0.750"`) rigid polycarbonate Activated LED light pipe (`LP1`) |
| **1** | `36-233-ND` | `233` | Keystone 9 V battery snap with 6" leads |
| **1** | `N145-ND` | `EN22` | Energizer Industrial 9 V alkaline battery *(skip if buying locally)* |
| **2** | `455-1710-ND` | `B8B-PH-K-S` | JST-PH 8-pin vertical TH headers (hand-solder **BOTH `J1` & `J2`** on **UI PCB Bottom `B.Cu`**!) |
| **4** | `A100025-ND` | `1735447-8` | 8-pin 2.0 mm PH receptacle housings (`2×` for `Main J5 ↔ UI J1` + `2×` for `Main J4 ↔ UI J2`; in-stock TE sub for `PHR-8`) |
| **1** | `455-1165-ND` | `PHR-2` | JST-PH 2-pin housing (`Main J6` footswitch) |
| **18** | `455-3358-ND` | `ASPHSPH24K102` | Pre-crimped 4" 24 AWG double-ended JST-PH leads (**zero crimping!** `8×` UI bus + `8×` LCD SPI + `1×` cut for FS + `1` spare = 36 contacts) |
| **1** | `455-2268-ND` | `XHP-5` | JST-XH 5-pin housing (`Main J1` 9 V DC & battery) |
| **1** | `455-2219-ND` | `XHP-3` | JST-XH 3-pin housing (`Main J3` input TRS jack) |
| **1** | `455-2266-ND` | `XHP-2` | JST-XH 2-pin housing (`Main J7` output TS jack) |
| **6** | `455-3240-ND` | `ASXHSXH22K152` | Pre-crimped 6" 22 AWG JST-XH leads (**zero crimping!** Cut in half → 12 single leads for `J1/J3/J7` + 2 spares) |
| **10** | `36-29301-ND` | `29301` | Keystone **`M2.5 × 6 mm`** pan-head steel screws (`4×` Unified UI PCB + `5×` Main PCB + `1` spare) |
| **4** | `RP968-ND` | `RBS-1BK` | Essentra Ø12.7 mm black rubber feet (MOQ 1 drop-in match to **3M `SJ-5012`**; for multi-pedal runs add 56-sheet 3M `SJ-5012` SKU **`SJ5012-0-ND`**, `$7.67`) |

> **Mouser Backup / Alternate Cart (`PACKAGES/05-Mouser-Backup-Upload/mouser-upload.csv`):** If you prefer Mouser (or want `4×` genuine JST `306-PHR-8` housings, shorter 2" `306-ASPHSPH24K51` PH leads, Switchcraft `502-12B`/`502-11` jacks, or 4× spare black stainless `#6-32` lid screws `546-1590WMS100BK-EA`), upload `mouser-upload.csv` to **[Mouser BOM Tool](https://www.mouser.com/en/bomtool/)**.

---

### Stop 5 — Love My Switches (`lovemyswitches.com`)

Add these exact live-verified items (all HTTP 200) at **[lovemyswitches.com](https://lovemyswitches.com/)** (**`$20.21` core subtotal**, or **`$22.91`** with the optional budget footswitch):

- [ ] **`5×`** [Sandblasted Black Aluminum Knob — **"The Pantherkill"** (`14.9 mm` OD, `1/4"` Smooth)](https://lovemyswitches.com/sandblasted-black-aluminum-knob-the-pantherkill-1-4-smooth-shaft-15mm-od/) — **`$2.35` ea (`$11.75`)** *(5 matching knobs for `MAIN` + `P1–P4`!)*
- [ ] **`5×`** [Brass Potentiometer Adapter Sleeve (`6.0 mm → 1/4"`)](https://lovemyswitches.com/potentiometer-adapter-sleeve-6-0mm-knurled-shaft-to-1-4-shaft-adapter/) — **`$0.54` ea (`$2.70`)** — **MANDATORY!** *(prevents wobble on all 5 Bourns `6.0 mm` shafts)*
- [ ] **`1×`** [Lumberg **`KLB 3`** 1/4" Stereo TRS Input Jack](https://lovemyswitches.com/1-4-stereo-jack-lumberg-klb-3/) — **`$2.05`** *(compact insulated body; Ring switches 9 V battery GND)*
- [ ] **`1×`** [Lumberg **`KLBM 3`** 1/4" Mono TS Output Jack](https://lovemyswitches.com/1-4-mono-jack-lumberg-klbm-3/) — **`$2.22`**
- [ ] **`1×`** [Lumberg **`NEB/J 21 C`** Isolated Switched 2.1 mm 9 V DC Jack](https://lovemyswitches.com/lumberg-switched-dc-power-jack-2-1mm/) — **`$1.49`** *(isolated nylon body — prevents `+9 V` outer sleeve from shorting to enclosure!)*
- [ ] *(Optional Budget Footswitch — exact same `Ø12.5 mm` hole `H1`)* **`1×`** [SPST Momentary Soft-Touch Foot Switch (NO)](https://lovemyswitches.com/spst-momentary-foot-switch-normally-open-soft-touch/) — **`$2.70`** *(or [Pro-Grade Solder-Lug Soft-Touch](https://lovemyswitches.com/pro-grade-spst-momentary-foot-switch-normally-open-soft-touch-solder-lug/) — **`$3.50`**)*

---

### Stop 6 — BuyDisplay Bare-Glass LCD, Pro Footswitch, ESP32-A1S, Inserts & Foam

Full verified links & backup vendors are also collected in **[`PACKAGES/06-Direct-Order-Links/ORDER_LINKS_CHECKLIST.md`](PACKAGES/06-Direct-Order-Links/ORDER_LINKS_CHECKLIST.md)**:

| Item | Qty | Exact Spec / SKU | Direct Verified Link | Est. Price | Critical Note |
| :--- | :---: | :--- | :--- | :---: | :--- |
| **2.4" Bare-Glass SPI TFT LCD** | **1** | **BuyDisplay `ER-TFT024-3`** (`240 × 320` ILI9341, 4-wire SPI, 50-pin FPC) | [BuyDisplay `ER-TFT024-3`](https://www.buydisplay.com/color-2-4-inch-tft-lcd-module-display-touch-panel-240x320-dot-serial-spi) | **`$5.31`** | **SELECT: `No Touch Panel`!** 50-pin FPC folds 180° straight into Unified UI PCB `J3` (`Hirose FH12-50S-0.5SH`). |
| **Pro Momentary Footswitch** | **1** | **Lehle `SWITCH BTN`** (Order **`3000`**, EAN `4260142210408`) | [Thomann US](https://www.thomannmusic.com/lehle_switch_btn.htm) / [Lehle](https://www.lehle.com/lehle-switch-btn) | `$13.40` *(Thomann)* | Silent 1M-cycle momentary switch w/ wire leads. *(Skip if using `$2.70` LMS alt in Stop 5.)* |
| **ESP32-A1S Audio Module** | **2** *(1+spare)* | Ai-Thinker **`ESP32-A1S` V2.3 (`ES8388`)** bare SMD-38 | [AliExpress Primary](https://www.aliexpress.com/item/1005001593671860.html) / [AliExpress V2.3 Alt](https://www.aliexpress.com/item/4000130915903.html) | `~$10–$15` ea | **CRITICAL:** Verify **`ES8388` chip / V2.3** marking — **NEVER `AC101` (V1.3)!** Buy bare module, not full dev board. |
| **Brass Heat-Set Inserts** | **1 pk** *(uses 9)* | **`CNC Kitchen TC-M2,5x4`** (`M2.5 × 4.0 mm` short, 100-pk) | [Printed Solid (M2.5×4 Pre-Selected)](https://www.printedsolid.com/products/cnc-kitchen-threaded-insert?variant=40670885675093) | `$12.99` (`$1.17`/pedal) | Matches all **9×** `Ø3.6 mm` pilot bosses in `FAB/3D/chassis.stl` (`4×` UI PCB + `5×` Main PCB). |
| **Anti-Rattle Foam Tape** | **1 roll** | **1.0 mm thick × 15 mm wide** adhesive closed-cell black foam | [Walmart 1 mm × 15 mm Roll](https://www.walmart.com/ip/Sponge-Tape-EVA-Single-Sided-Sealing-Foam-Tape-10M-Length-15mm-Width-1mm-Thick-Black/536546434) | `~$6–$10` | Fills the exact `1.00 mm` bottom-lid compression gap (`Y = -32.0 .. -31.0 mm`) & cushions the 9 V battery. |

---

## 3. Step-by-Step Build, Bench Test & USB-C Flashing Guide

> **Golden Rule:** Reflow, hand-solder, seat the 50-pin LCD FPC, power-test, **flash over USB-C**, and play guitar through the boards **OPEN ON THE BENCH** before bolting anything into the aluminum enclosure!

### Phase 1: Receiving & Pre-Flight Inspection

1. **Measure Your Real Tayda 1590BB Shell (`A-5880`):** Use digital calipers to measure actual top-wall thickness (target `~2.35–2.55 mm` coated), internal cavity depth (target `~29.60–29.75 mm`), and verify all **32 CNC holes** (`H1–H7`, `20×` optical holes, `W1` at `(+9.00, +3.50)`, side jacks, DC, USB-C) against `CAD/TAYDA_DRILL_AND_UV_GUIDE.md`. Test-fit `Bivar PLP5-2-750` (`19.05 mm` length) in `H2` and verify an M7 encoder bushing clears `H3–H7` cleanly.
2. **Inspect the `ESP32-A1S` Module (`U6`):** Confirm **V2.3 / `ES8388`** before reflowing! Locate **Pin 1 (`GND`)** on the castellated edge and verify it aligns with the **Pin 1** silkscreen mark on Main PCB `U6` (Pin 1–19 on one side, Pin 20–38 on the opposite side; analog pins `21–26` face the toe/audio bridge, UART/EN pins `35–37` face the heel/`CH340C`).
3. **Inspect `BuyDisplay ER-TFT024-3` (`LCD1`) & JLC3DP Optics:** Confirm bare-glass **No Touch Panel** (`42.72 × 59.26 × 2.60 mm`) with undamaged 50-pin `0.50 mm` FPC. Confirm all **5× unified collectors** are **glossy clear (oiled)** and all **5× unified halo rings (`Ø18.2 mm`)** are **matte frosted (NO clear oil)**.

### Phase 2: Hand-Soldering, 50-Pin FPC Seating & Brass Heat-Set Inserts

1. **Reflow `U6` (`ESP32-A1S` V2.3) onto Main PCB (`F.Cu`):**
   - Tack two opposite corner castellated pads first, verify all 38 pads align squarely, then solder each castellated pad cleanly with flux + fine chisel tip (or hot air). Inspect under magnification for zero bridges on `IO12` (Pin 8) and `IO5` (Pin 29).
2. **Hand-Solder Unified UI PCB DNP Parts (7 Through-Hole Parts):**
   - **Top Side (`F.Cu`):** Solder **`SW1–SW4`** (`PEC11R-4020F` **smooth** 0-detent) across the top row (`ENC1–ENC4` / `P1–P4`), and **`SW5`** (`PEC11R-4220F` **clicky** 24-detent) at `ENC0` (`MAIN`, left of LCD). Ensure every encoder body sits 100% flat against the PCB, then clip the bottom leads cleanly to **`≤ 1.2 mm`** below `B.Cu` (so they clear the 9 V battery and DC jack!).
   - **Bottom Side (`B.Cu`):** Solder **BOTH `J1` (UI Bus) & `J2` (LCD SPI)** (`2× B8B-PH-K-S`) onto the **BOTTOM (`B.Cu`)** of the Unified UI PCB so both shrouded 8-pin headers point **downward** toward Main PCB `J5` & `J4`!
3. **Install 9× Brass Heat-Set Inserts in `FAB/3D/chassis.stl`:**
   - Using a soldering iron set to `~210–230 °C` (for PA12-HP Nylon), press **9× `CNC Kitchen TC-M2,5x4`** inserts straight and flush into all 9 pilot bosses:
     - **4× Unified UI PCB bosses** (`UH1–UH4`)
     - **5× Main PCB standoffs** (`MH1–MH5`)
   - Verify an **`M2.5 × 6 mm`** screw (`36-29301-ND`) threads smoothly into every insert.
   - **WARNING:** Use **`M2.5 × 6 mm` screws ONLY** for all 9 positions (`1.6 mm` PCB + `4.4 mm` engagement). Never use longer screws!
4. **Seat the `ER-TFT024-3` 50-Pin FPC into UI PCB `J3` (`Hirose FH12-50S-0.5SH(55)`):**
   - Flip open the black locking actuator on **`J3`** gently with a plastic spudger.
   - Fold the `ER-TFT024-3` 50-pin FPC **gently 180°** around the `+Z` glass edge (**never crease sharply** — keep a smooth `~2.0 mm` radius loop!).
   - Slide the stiffened FPC end straight into `J3` from the RIGHT (`+X_kb`) with the **gold conductors facing DOWN** onto the bottom-contact `F.Cu` ZIF fingers and **Pin 1 (`LEDA`) at Heel-Top (`Y_kb = 35.75 mm`)** (Pin 50 `GND` at Toe-Bottom `Y_kb = 60.25 mm`).
   - Close the Hirose flip-lock actuator firmly until flat and visually verify the FPC edge is 100% square and parallel to the connector body.

### Phase 3: Open-Bench Power Bring-Up, V3 USB-C Flashing & Pedal Library Manager

1. **Multimeter Short Check (Unpowered):** Check resistance to `GND` on `+9V_IN`, `+5V_BUS`, `+5V_LED`, `+3V3_DIG`, and `+3V3_CODEC`. Confirm no dead shorts (`> 1 kΩ` after caps charge).
2. **USB-C Power Bring-Up:** Plug a USB-C data cable from your computer into Main PCB `J2` (**no 9 V DC yet**).
   - Measure rails: `+5V_BUS ≈ 4.65–4.70 V`, `+3V3_DIG = 3.30 V ±0.05 V`, `+3V3_CODEC = 3.30 V ±0.05 V`, `+9V_IN = 0.00 V` *(zero back-feed!)*.
   - Confirm a `CH340C` USB serial port enumerates on your PC (`/dev/ttyUSB0`, `/dev/cu.wchusbserial*`, or `COMx`).
3. **Flash V3 Firmware + 137-Pedal LittleFS Factory Image Over USB-C:**
   - The onboard `CH340C` + dual-`MMBT3904` auto-reset circuit (`DTR#`/`RTS#` → `EN`/`IO0`) flashes hands-free with zero buttons.
   - **Option A — One-Command Pre-Compiled Production Flasher (Easiest! Zero IDE needed):** See **[`PACKAGES/06_FIRMWARE/README.md`](PACKAGES/06_FIRMWARE/README.md)**:
   ```bash
   # Install esptool once: pip install esptool
   cd PACKAGES/06_FIRMWARE

   # macOS / Linux (flashes bootloader + partitions + boot_app0 + V3 firmware + 137-pedal LittleFS):
   ./flash.sh
   # Windows:
   flash.bat
   ```
   - **Option B — Build & Flash From Source via PlatformIO:**
   ```bash
   cd firmware
   pio run -e esp32-a1s -t upload      # Compiles & flashes V3 firmware (0x10000)
   pio run -e esp32-a1s -t uploadfs    # Packs & flashes 137-pedal LittleFS image (0x280000)
   ```
4. **Bench Subsystems & Standalone Audio Verification:**
   - Unplug USB-C, connect **BOTH** straight 1:1 8-pin PH2.0 cables (**`Main J5 ↔ UI J1`** UI Bus AND **`Main J4 ↔ UI J2`** LCD SPI/Backlight) and the **footswitch** (`J6`), verify the `ER-TFT024-3` FPC is locked in `UI J3`, then reconnect USB-C (or 9 V DC).
   - Verify **100% standalone on-pedal operation** (no USB needed!):
     - `ES8388` (`0x10`) and `TCA9555PWR` (`0x20`) both detect cleanly at boot; 2.4" `ER-TFT024-3` displays the **4-column stage UI** (`4× 80 px` gauges) with smooth `20 kHz` PWM backlight (`Q1` `AO3400A`).
     - Turning/pressing `SW5` (`MAIN`) browses all **12 categories & 137 iconic pedals** and hot-swaps with a 15 ms cosine crossfade; **long-pressing `MAIN`** opens standalone **System Settings** (Input Headroom Pad, Delay/Reverb Trails, LCD/LED Brightness, Activated LED Stage Color).
     - Turning/pressing **`SW1–SW4` (`P1–P4`)** adjusts live parameters and cycles virtual knob banks (`Cyan` B1 / `Amber` B2 / `Magenta` B3 / `Emerald` Toggle) on both the 4 LCD columns and their 4-LED RGB halos (`<= 174/255` thermal cap).
     - Pressing the footswitch toggles bypass and **immediately turns `D6` (`LED[0]`) completely OFF `(0, 0, 0)`** on hard bypass; double-tap sets Tap Tempo; long-hold jumps to the **Sub-Cent Chromatic Tuner**.
   - **Manage On-Board Pedal Models Over USB-C (Optional):** Open **[`tools/pedal-manager.html`](tools/pedal-manager.html)** in Chrome/Edge (100% offline — or run `python3 tools/sa_cli.py info` / `list` / `upload` / `remove`) to view LittleFS storage, upload custom `.json` recipes, or remove models you don't use.
   - Plug in a **9 V center-negative guitar PSU** (you can leave USB-C connected simultaneously — dual `SS34` ORing guarantees zero back-feed to your PC!):
     - Verify `+5V_BUS = 5.00 V`, `+9V_ANALOG ≈ 8.50 V`, `VREF ≈ 4.25 V`, and **`OUT_TIP = 0.000 V DC`**!
     - Connect guitar + amp via `J3`/`J7` harness and audition ES8388 hardware analog bypass, soft-bypass Delay/Reverb trails, and the 137 iconic pedal models.

### Phase 4: Exact Off-Board & Inter-Board Wiring Table

Build all harnesses by snapping the pre-crimped Digi-Key JST-XH (`455-3240-ND`, cut in half) and JST-PH (`455-3358-ND`) leads directly into their housings (**zero crimping required!**). Full pinout details, `J3` 50-pin FPC table, and IC maps live in **[`FAB/PCB/PINOUT.md`](FAB/PCB/PINOUT.md)**.

| Main PCB Header | Connector Type | Pin | Net Name | Exact Destination | Critical Wiring Rule |
| :--- | :--- | :-: | :--- | :--- | :--- |
| **`J1`** (`J_PWR`) | JST-XH 5-Pin (`XHP-5`) | **1** | `VIN_RAW_IN` | `J_DC` (`NEB/J 21 C`) **Outer Sleeve (`+9 V` common)** | Feeds `F1` PPTC → `D1` TVS → `Q1` reverse-polarity P-MOSFET |
| | | **2** | `BAT_SW_POS` | `J_DC` (`NEB/J 21 C`) **Switched NC lug** | Opens mechanically when DC plug is inserted (**auto DC priority, 0 V drop!**) |
| | | **3** | `GND` | `J_DC` (`NEB/J 21 C`) **Center Pin (`0 V`)** | Standard Boss center-negative ground |
| | | **4** | `BAT_SW_POS` | 9 V Battery Snap **Red (`+`)** | Internally bridged on PCB to `J1` Pin 2 (`BAT_SW_POS`) |
| | | **5** | `BAT_NEG` | 9 V Battery Snap **Black (`-`)** | **ISOLATED FROM `GND`!** Routed on PCB *only* to `J3` Pin 2 (`IN_RING`)! |
| **`J3`** (`J_IN`) | JST-XH 3-Pin (`XHP-3`) | **1** | `IN_TIP` | `J_IN` (`KLB 3` TRS) **Tip** | Guitar input (`0.991 MΩ` Z_in) |
| | | **2** | `BAT_NEG` | `J_IN` (`KLB 3` TRS) **Ring** | **NEVER short to `GND`!** Inserting a mono TS guitar plug bridges Ring→Sleeve to turn on battery |
| | | **3** | `GND` | `J_IN` (`KLB 3` TRS) **Sleeve** | Analog & chassis ground bond |
| **`J7`** (`J_OUT`) | JST-XH 2-Pin (`XHP-2`) | **1** | `OUT_TIP` | `J_OUT` (`KLBM 3` TS) **Tip** | `0.000 V DC` blocked, anti-pop output |
| | | **2** | `GND` | `J_OUT` (`KLBM 3` TS) **Sleeve** | Output ground return & chassis bond |
| **`J6`** (`J_SW`) | JST-PH 2-Pin (`PHR-2`) | **1** | `FS_SW` *(via 1k)* | `FS1` (Lehle / LMS Momentary) **Lug 1** | Active-LOW momentary input (`GPIO19`) |
| | | **2** | `GND` | `FS1` (Lehle / LMS Momentary) **Lug 2** | Switch ground return |
| **`J4`** (`J_LCD`) | JST-PH 8-Pin (`A100025-ND`) | **1–8** | `+3V3`..`BL` | Unified UI PCB **`J2`** (`B8B-PH-K-S` on `B.Cu`) | **Straight 1:1** (`1:+3V3_DIG, 2:GND, 3:LCD_MOSI, 4:LCD_SCK, 5:LCD_CS, 6:LCD_DC, 7:LCD_RST, 8:LCD_BL_OUT`) |
| **`J5`** (`J_UI`) | JST-PH 8-Pin (`A100025-ND`) | **1–8** | `+5V_LED`..`RGB` | Unified UI PCB **`J1`** (`B8B-PH-K-S` on `B.Cu`) | **Straight 1:1** (`1:+5V_LED, 2:+3V3_DIG, 3:GND, 4:GND, 5:I2C_SDA, 6:I2C_SCL, 7:EXP_INT, 8:RGB_DATA_5V_CHAIN`) |

> **Why Boss 9 V DC Priority & TRS Ground Switching Matter:**  
> - **Auto DC Priority (`J_DC` `NEB/J 21 C`):** Inserting a 9 V Boss barrel plug physically lifts the jack's switched NC leaf spring, disconnecting `BAT_POS` (`J1` Pin 2/4) with **zero diode voltage drop** and **zero risk of back-charging** a 9 V alkaline battery.  
> - **Zero Standby Battery Drain (`J_IN` `KLB 3` TRS):** `BAT_NEG` (battery black wire) travels `J1` Pin 5 → isolated PCB trace → `J3` Pin 2 → `J_IN` **Ring**. Unplugging the guitar cable opens `BAT_NEG` completely (`0.0 µA` drain). When external 9 V DC is plugged in, `J_DC`'s center pin provides `GND` directly so the pedal works on a pedalboard even with no input cable plugged in.

### Phase 5: Mechanical Drop-In Assembly & 5-Second Battery Swap

1. **Press-Fit the Activated LED Light Pipe:** Push **`Bivar PLP5-2-750`** from outside the top face (`Side A`) into hole `H2` until the `Ø5.0 mm` clear lens flange seats flush.
2. **Install Panel Jacks & Footswitch:** Mount `J_IN` (`KLB 3`, Side E), `J_OUT` (`KLBM 3`, Side C), **`J_DC` (`NEB/J 21 C`, Side B — isolated nylon body!)**, and `FS1` (Lehle / LMS momentary switch, `H1` toe) with their pre-soldered JST harnesses attached.
3. **Seat Bare-Glass LCD, C-Frame Spacer & 5× Collectors into the PA12 Carrier:**
   - Apply thin `0.5 mm` black foam/tape light-seal gasket around the ceiling LCD aperture if desired, then seat **`BuyDisplay ER-TFT024-3`** face-down in the `FAB/3D/chassis.stl` glass pocket with its 50-pin FPC exiting cleanly through the open `+Z` slot.
   - Drop **`FAB/3D/lcd-clamp.stl`** (4.8 mm C-frame spacer) onto the back perimeter of the LCD glass (its open central & `+Z` bay clears the FPC, Hirose ZIF `J3`, and `Q1`/`R17–R21` completely!).
   - Drop all **5× glossy oiled Clear SLA collectors** (`rgb-collector.stl`) into their 5 keyed pockets inside the black PA12 light-baffle chambers of `chassis.stl`.
4. **Fold 50-Pin FPC & Bolt Unified UI PCB onto the Carrier:**
   - Loop the `ER-TFT024-3` 50-pin FPC gently 180° into Unified UI PCB `J3` (conductors **DOWN**, Pin 1 at Heel-Top) and lock the Hirose flip-latch.
   - Lower the **Unified UI PCB** onto the 4× `chassis.stl` UI bosses (`UH1–UH4`) so `SW1–SW5` drop into their 5 baffle chambers and `lcd-clamp.stl` sandwiches gently against the LCD back. Secure with **`4× M2.5 × 6 mm`** screws (`36-29301-ND`).
5. **Drop Carrier Subassembly into the Right-Side-Up 1590BB:**
   - Slide the entire `chassis.stl` + LCD + spacer + 5 collectors + Unified UI PCB straight down into the inverted cast box. All **5 M7 encoder bushings** pass through `H3–H7`, all **20 clear collector posts** protrude `+1.0 mm` through their `Ø3.20 mm` optical holes, and the Bivar light pipe seats cleanly inside its opaque PA12 chimney.
6. **Torque Metal-to-Metal M7 Nuts & Snap On 5× Frosted Halos:**
   - Install Bourns M7 washers + hex nuts directly onto the solid aluminum top face and torque firmly with a 10 mm deep socket (**zero plastic carries mechanical load!**).
   - Press all **5× matte frosted external 360° halo rings** (`rgb-halo.stl`, `Ø18.2 mm`) straight over the tightened M7 nuts onto the 4 protruding collector posts per knob until flush with the top face.
7. **Fit 5× Brass Sleeves & 5× Matching Matte Black Aluminum Knobs:**
   - Slide the **5× brass `6.0 mm → 1/4"` sleeves** onto the Bourns `PEC11R` shafts.
   - **Shaft Length Tip (`L = 20 mm`):** Because "The Pantherkill" (`12.7 mm H`) has `~11.2 mm` bore depth, trim **`~1.8 mm`** off the aluminum encoder shaft tips with a flush cutter/Dremel so the knob skirt sits sleekly `~1.2 mm` above the halo ring (place a `1.2 mm` spacer card on the halo while tightening each set screw so push-clicks never rub the halo!).
8. **Bolt Main PCB & Plug In All 6 Harnesses:**
   - Plug **BOTH** straight 1:1 8-pin PH2.0 cables onto Unified UI PCB **`J1`** (UI Bus) & **`J2`** (LCD SPI) before lowering the Main PCB (much easier access!).
   - Align the Main PCB USB-C receptacle (`J2`) gently into the `W_USB` rear cutout, lower onto the **5× `chassis.stl` standoffs (`MH1–MH5`)**, and secure with **`5× M2.5 × 6 mm`** screws.
   - Plug all 6 keyed JST connectors into the Main PCB: **`J1`** (DC/Bat), **`J3`** (In TRS), **`J4`** (LCD SPI → `UI J2`), **`J5`** (UI Bus → `UI J1`), **`J6`** (Footswitch), and **`J7`** (Out TS).
9. **Apply Bottom-Lid EPDM Compression Rails & Close the Pedal:**
   - Stick **1.0 mm self-adhesive black EPDM foam strips** onto the inside of the **blank bottom lid** along the `chassis.stl` compression rails (`Y = -32.0 .. -31.0 mm`) and across the 9 V battery bay.
   - Snap a 9 V battery onto `BAT_SNAP`, drop it into the open-bottom transverse cradle, and fasten the 4× `#6-32` lid screws.
   - **Zero-Rattle Lock + 5-Second Battery Swap:** Compressing the 1.0 mm EPDM foam against the carrier locks the chassis, LCD, UI stack, and 9 V battery rock-solid with zero rattle — and because **zero wires attach to the bottom lid**, swapping a dead 9 V battery on stage takes 4 screws and 5 seconds!

---

## 4. Key Electrical & Mechanical Engineering Notes

Deep-dive specifications are documented in [`docs/ANALOG_POWER_ARCHITECTURE.md`](docs/ANALOG_POWER_ARCHITECTURE.md), [`docs/RGB_OPTICS_SPEC.md`](docs/RGB_OPTICS_SPEC.md), [`docs/BLACKSTOMP_PIN_CONTRACT.md`](docs/BLACKSTOMP_PIN_CONTRACT.md), [`docs/SCHEMATIC_NETLIST_SPEC.md`](docs/SCHEMATIC_NETLIST_SPEC.md), and [`FAB/PCB/PINOUT.md`](FAB/PCB/PINOUT.md). Key design decisions locked into V2:

- **Silent Momentary Footswitch (NOT a Latching 3PDT):** Uses a silent **Lehle `SWITCH BTN`** (or `$2.70` LMS soft-touch) wired active-LOW to `GPIO19` (`1 kΩ` series `R40` + `10 kΩ` pull-up + `100 nF` hardware debounce). Short press toggles bypass; long press (`≥ 700 ms`) triggers **Tap Tempo** (Delay/Mod) or **NVS Preset Save**.
- **ES8388 Codec Internal Analog Bypass (No Mechanical Relay):** Zero relay coil draw and zero mechanical click. Drive/Fuzz/Mod/Amp/Utility models use ES8388 hardware **`analogBypass()`** (routing dry guitar straight through the codec's internal analog mixer path); Delay (`tape`) and Reverb (`hall`) use **`analogSoftBypass()`** so echoes and reverb tails ring out naturally after stepping off.
- **Direct Bare-Glass `ER-TFT024-3` FPC Integration + Dedicated Low-Side PWM Backlight:** By eliminating a bulky breakout PCB, the `2.60 mm`-thick bare glass sits flush inside `chassis.stl` while its 50-pin FPC loops 180° into `Hirose FH12-50S-0.5SH(55)` (`C202116`) on the Unified UI PCB (`IM[3:0] = 1110`, `RD = +3V3` for 4-wire 8-bit SPI Mode II). Four individual `100 Ω` 0603 ballast resistors (`R17–R20`, `18 mA/ch = 72 mA` total) feed low-side `Q1` (`AO3400A`, `C20917`) driven by `20 kHz` active-HIGH PWM from `GPIO4` (zero audible whine!).
- **WiFi & Bluetooth Strictly OFF During Audio Playback:** `main.cpp` immediately shuts down Bluetooth (`btStop()`, `esp_bt_controller_disable()`) and never starts WiFi — completely eliminating `350+ mA` RF transmit current spikes and audible RF whine in high-gain distortion patches.
- **ESP32-A1S Strapping Safety & `IO0` MCLK Isolation:**
  - `GPIO15` (`LCD_CS`, Pin 10) has a `10 kΩ` pull-up (`R38`) keeping `MTDO` HIGH at boot.
  - `GPIO2` (`RGB_DATA`, Pin 11) has a `10 kΩ` pull-down (`R29`) holding the strapping pin LOW during UART flashing and keeping the RGB bus idle until RMT starts.
  - `GPIO0` (`IO0`, Pin 6) doubles as the high-speed ES8388 **`MCLK`** (`11.2896 MHz`): **`R16 = 1 kΩ`** placed right at Pin 6 isolates the `Q3` auto-flash transistor's collector capacitance and stub from `MCLK` while still pulling `IO0` solidly LOW during USB-C flashing.
  - `GPIO12` (`MTDI`, Pin 8) and `GPIO5` (`I2S_BCK`, Pin 29) are kept **strictly NC** externally.
- **`OPA1678IDR` Studio Audio Front-End & Properly `VREF`-Biased DC-Blocked Output:**
  - TI **`OPA1678IDR`** (`4.5 nV/√Hz`, `0.0001%` THD+N, rail-to-rail output, zero phase reversal, `4.5–36 V` supply — stays completely clean even on a half-dead 6 V battery!) powered from a quiet RC-filtered **`+9V_ANALOG`** rail (`100 Ω` + `220 µF`, `fc = 7.23 Hz`, `−96.8 dB` rejection at `500 kHz`).
  - True **`0.991 MΩ`** guitar input impedance (`10 MΩ || 1.1 MΩ`), `BAT54S` ESD clamp, and strictly **C0G/NP0** small signal capacitors (zero piezoelectric foot-stomp microphonics).
  - Output buffer `U5B` is cleanly biased to **`VREF ≈ +4.25 V`** (`10 kΩ/10 kΩ` + `47 µF`), passively sums `LOUT1`/`ROUT1` (`SPOLN`/`SPORN`) via `2.2 kΩ` 1% resistors, and drives **`OUT_TIP`** through **`C31 = 22 µF / 25 V`** DC blocker + **`100 kΩ`** anti-pop bleed + **`470 Ω`** short/cable-capacitance isolation (`0.000 V DC` at the output jack!).
- **`LMR51430XFDDCR` 500 kHz Forced-PWM Buck + `TLV1117LV33DCYR` LDO Thermal Budget:**
  - TI **`LMR51430XFDDCR`** (`C5219260`) runs in **500 kHz Forced-PWM (FPWM)** across the full `0–3 A` load range — never dropping into the audible band at light load! Buck outputs `5.32 V` through `SS34` ORing diode → **`5.00 V`** `+5V_BUS`, cleanly OR'd with USB-C `VBUS` via a second `SS34` (zero back-feed in either direction).
  - TI **`TLV1117LV33DCYR`** (`C15578`, SOT-223, `1 A`, `455 mV` dropout, `65 dB` PSRR) prevents USB-C flashing brownouts, followed by a dedicated `600 Ω` ferrite π-filter (`FB2`) feeding `+3V3_CODEC`.
- **True 5 V RGB Level Shifter (`SN74AHCT1G125DBVR`) + Unified 21-LED Chain + `Bivar PLP5-2-750`:**
  - TI **`SN74AHCT1G125DBVR`** (`C7484`, TTL `VIH_min = 2.0 V`) translates `3.3 V` ESP32 RMT (`GPIO2`) to full `5.0 V` CMOS logic through a `330 Ω` series damper (`R30`), powered from a ferrite-isolated `+5V_LED` rail (`FB1` + `470 µF` local charge reservoir).
  - **LED `[0]`:** Main PCB `D6` (`WS2812B-B-V6`, dead-coaxial `0.88 mm` under the `19.05 mm` **`Bivar PLP5-2-750`** polycarbonate pipe inside an opaque PA12 chimney; firmware forces `(0, 0, 0)` OFF immediately on bypass!).
  - **LEDs `[1..20]`:** `D6.DOUT` routes straight through `Main J5` Pin 8 → `UI J1` Pin 8 → **`20× SK6812-EC20`** (`4/knob` across all 5 knobs: `LED[1..4]` `SW5` MAIN, `LED[5..20]` `SW1–SW4` `P1–P4`; capped at `~68%` brightness in firmware for stage clarity and low thermal rise).

---

## 5. Scaling Prototype #1 to Commercial Production

Once Prototype #1 is physically validated, this V2 architecture scales cleanly to **100 – 10,000+ units** with zero mechanical redesign:

1. **Single-Family Optical Tooling (Huge V2 Advantage!):** Because all 5 knobs share **one unified collector** and **one unified halo**, injection molding into optical polycarbonate (`Makrolon LED2245` / `Lexan OQ`, `HDT = 130 °C`, zero UV yellowing) only needs **one 2-cavity family mold** (mirror-polished cavity for `rgb-collector`, VDI-27/30 EDM frosted cavity for `rgb-halo`).
2. **Injection-Molded Chassis & LCD Spacer:** Move `chassis.stl` and `lcd-clamp.stl` to matte-black `UL94V-0` ABS/PC with molded-in brass threaded bosses (eliminating manual heat-set insertion).
3. **100% Single-Sided Turnkey PCBA:** Both PCBs are already 100% single-sided Top SMT! Consign reels of verified `ESP32-A1S` V2.3 (`ES8388`) modules directly to your contract manufacturer so `U6` is pick-and-placed on the reflow line, and wave/selective-solder `SW1–SW5` + `J1/J2`.
4. **Enclosures & Bare-Glass Display Volume Pricing:** Transition from Tayda Box Tool to batch CNC-drilled/powder-coated/screen-printed 1590BB lots (all 32 features are CNC-friendly) and volume reels of `ER-TFT024-3`, `Bivar PLP5-2-750`, and 3M `SJ-5012` feet (`SJ5012-0-ND`).

---

## 6. Honest Verification Summary (What Is Proved vs. What Requires Prototype #1)

### What Automated CAD, EDA, Packaging, Firmware & Simulation Checks PROVED
- **KiCad Schematics ERC:** **0 Errors, 0 Warnings** on both [`FAB/PCB/main/erc.rpt`](FAB/PCB/main/erc.rpt) (`106` components, `91` nets, `388` wires) and [`FAB/PCB/ui/erc.rpt`](FAB/PCB/ui/erc.rpt) (`82` components, `60` nets, `350` wires).
- **KiCad Routed PCBs DRC:** **0 Errors, 0 Unconnected Pads, 0 Footprint Errors** on both [`FAB/PCB/main/drc.rpt`](FAB/PCB/main/drc.rpt) (4-layer `JLC04161H-7628`, `105` Top SMT) and [`FAB/PCB/ui/drc.rpt`](FAB/PCB/ui/drc.rpt) (2-layer, `75` Top SMT / `0` Bottom). Remaining DRC entries are strictly non-blocking `warning`-level silkscreen clearances (including intentional white reflective LED chamber circles on UI) and minor copper-fill warnings.
- **3D Mechanical Fit & Interference (`CLEARANCE.txt`):** **AABB `HITS 0`** and exact **`manifold3d` boolean intersection volume `0.000 mm³` overlap** across all **33/33** tested solid mesh pairs (`chassis`, `lcd-clamp`, `box-shell`, `lid-shell`, `ui-pcb-solid`, `main-pcb-solid`, `lcd-glass`, `lcd-fpc-bend`, `lcd-fpc-return`, `lcd-fpc-zif`, `enc-bodies-all5`, `enc-pins-all5`, `ui-j1-hdr`, `ui-j2-hdr`, `battery-9v`, `footswitch`, `jack-in`, `jack-out`, `dc-jack`, `usb-c`, `esp32-a1s`, `act-led-5050`).
- **3D Print Fabrication Meshes & Vendor Packages (`scripts/build_packages.py`):** All production STLs in `FAB/3D/` verified closed/watertight manifold geometry (`1` shell each for `chassis`, `lcd-clamp`, `rgb-collector`, `rgb-halo`; `10` shells for `rgb-optics-plate`). All 23 SHA-256 package copies, Gerber ZIPs (verified zero `B.Paste` on UI), BOM/CPL parity, 32-feature `holes.csv`, and Tayda UV V2 PDFs (`RDG_WHITE`, 0 live fonts, 0 RGB) pass automated checks (see [`docs/QA_VERIFICATION_REPORT.md`](docs/QA_VERIFICATION_REPORT.md)).
- **V3 ESP32-A1S Firmware, Audio DSP Lab & Virtual Pedal HIL ([`docs/FIRMWARE_QA_REPORT.md`](docs/FIRMWARE_QA_REPORT.md)):**
  - **PlatformIO Cross-Compile (`esp32-a1s` + `buildfs`):** **0 errors, 0 warnings** across all 14 project `.cpp` files; static internal DRAM **`22.5%`** (`73,592 / 327,680 B`), Flash `app0` **`29.7%`** (`760,341 / 2,555,904 B`), `littlefs.bin` (`1.50 MB`, **137 iconic pedals** packed = `38.0%` used). Packaged with verified offsets & SHA-256 checksums in **[`PACKAGES/06_FIRMWARE/`](PACKAGES/06_FIRMWARE/)**.
  - **Native Audio DSP Lab (`sim/sim_audio_lab.cpp`):** All **56/56 white-box DSP engines** & **137/137 iconic pedals** verified with **0 NaNs/Infs/denormals**, genuine nonlinear THD (`22.6–88.5%`), `31.65–56.35 dB` 3.5 kHz aliasing suppression, verified tone-stack/Wah/Cab-IR sweeps, **`< 0.03 cents`** 6-string YIN tuner error, **10/10** persistent PSRAM Stereo Looper lifecycle checks, **4/4** click-free 15 ms cosine crossfade swaps, and **12 playable stereo WAV demos** in `sim/output/wav/`.
  - **Virtual Pedal HIL (`sim/sim_hil_pedal.cpp`):** **217/217 assertions PASS** driving real `TCA9555` Gray-code quadrature, GPIO19 footswitch, `HwRgb` (`LED[0]==(0,0,0)` on bypass, all 20 collars `<= 174`), `HwDisplay` 320×240 RGB565 framebuffers (7 captured screens), `StorageNvs`, `ES8388` bypass/trails/headroom traces, and `SerialCli` (`HELP`/`INFO`/`LIST`/`EXPORT`/`INSTALL`/`UNINSTALL`/`FACTORY-RESET`).
  - **Offline Web-Serial Uploader & Python CLI:** [`tools/pedal-manager.html`](tools/pedal-manager.html) (`0` external URLs, `node --check` PASS, 137 embedded pedals + Offline Demo Mode) & [`tools/sa_cli.py`](tools/sa_cli.py) (`py_compile` PASS) strictly scoped to USB-C model uploading/removal with zero dependency on USB for live playing or configuration.

### What Software & CAD Verification CANNOT Prove (Verify Physically on Prototype #1!)
- **No Physical Enclosure Fit Test Yet:** Real die-cast Tayda 1590BB shells have casting draft variance, corner boss fillet tolerance, powder-coat thickness variation, and `±0.5 mm` CNC drill tolerance. **Measure your physical shell with calipers** and dry-fit the carrier before final assembly.
- **No Physical `ER-TFT024-3` FPC Loop & ZIF Seating Test Yet:** Real-world 180° bend stiffness of the BuyDisplay 50-pin FPC, `Hirose FH12-50S-0.5SH(55)` contact alignment (Pin 1 Heel-Top, conductors DOWN), `LCD_ROTATION_LANDSCAPE` orientation (`1` vs `3`), and `lcd-clamp.stl` cushion pressure must be verified physically on the bench.
- **No Real-Silicon Xtensa LX6 CPU / PSRAM Cache Profiling Yet:** Native x86_64 timings prove relative efficiency across all 56 engines, not live 240 MHz Xtensa LX6 cycle counts or PSRAM SPI-cache contention during concurrent HSPI LCD updates. Profile heavy engines (`proco_rat` 4× OS, `high_gain_amp`, `marshall_amp`, PSRAM Reverbs/Looper) on live ESP32-A1S hardware.
- **No Electrical Lab Bring-Up Yet:** Power-rail sequencing, `LMR51430` switching ripple under real 21-LED + 72 mA LCD backlight PWM load, steady-state thermal rise of `U1`/`U2`/`Q1` inside a sealed 1590BB, USB-C `CH340C` auto-reset & Web-Serial reliability across your OS/cable, and real 9 V alkaline battery runtime must be measured on Prototype #1.
- **No Listening or Noise-Floor Test Yet:** Real-world guitar pickup noise floor, high-gain hiss/whine audit, `ES8388` input headroom with hot humbuckers (via standalone Settings Input Headroom Pad), `analogBypass()` / `analogSoftBypass()` transparency, and zero-pop footswitch/plug switching can only be confirmed with a real guitar and amplifier.
- **No Physical Optical or Ergonomic Test Yet:** Real-world 360° glow uniformity of JLC3DP's 5× oiled collectors + 5× frosted halos, `PLP5-2-750` stage brightness vs. LCD glare, `PEC11R` push-click feel, and shaft trim clearance must be inspected visually and by hand on Prototype #1.

---

## 7. Repository File Map

```text
scentless-apprentice/
├── README.md                          # You are here — V2 hardware ordering/build + V3 DSP/firmware guide
├── CLEARANCE.txt                      # Automated AABB + manifold3d 0.000 mm³ clearance report (33/33 pairs)
├── PACKAGES/                          # Ready-to-upload vendor bundles (01..06) + 06_FIRMWARE/ flash bundle
│   └── 06_FIRMWARE/                   # Pre-compiled ESP32-A1S V3 .bins (137-pedal littlefs.bin), flash.sh/.bat, README
├── BOM/
│   ├── scentless-apprentice-bom.xlsx  # 6-tab master Excel BOM & cost workbook
│   ├── scentless-apprentice-bom.csv   # Unified master CSV BOM (99 lines)
│   ├── other-vendors-cart.md          # Direct-link vendor checkout checklist
│   ├── digikey-upload.csv             # Ready-to-upload Digi-Key BOM (15 SKUs, $35.62)
│   └── mouser-upload.csv              # Ready-to-upload Mouser backup/alt BOM (11 SKUs)
├── CAD/
│   ├── TAYDA_DRILL_AND_UV_GUIDE.md    # Exact copy-paste 32-feature Tayda CNC & UV guide
│   ├── 1590BB-uv-SideA.pdf (+B/C/E)   # Single-page Tayda UV V2 upload PDFs (RDG_WHITE + CMYK)
│   ├── 1590BB-uv-artwork.pdf          # Combined 4-page Tayda UV V2 reference PDF
│   ├── 1590BB-drill.pdf               # 1:1 printable drill template w/ 100 mm calibration bar
│   ├── 1590BB-top.dxf / walls.dxf     # 2D CAD drill drawings for local CNC shops
│   ├── holes.csv                      # Machine-readable 32-feature drill table (pre-coat & post-coat)
│   ├── layout.json                    # Master mechanical layout coordinate specification (V2)
│   └── pcb_mechanical_interface.json  # Locked mechanical <-> PCB interface contract (v3.0)
├── FAB/
│   ├── 3D/                            # JLC3DP STLs (chassis, lcd-clamp, rgb-collector, rgb-halo, optics-plate)
│   ├── PCB/
│   │   ├── PINOUT.md                  # Complete V2 connector pinouts, 50-pin FPC map, harnesses & IC maps
│   │   ├── main/                      # 4-layer Main PCB Gerbers ZIP, JLCPCB BOM/CPL, KiCad files, ERC/DRC
│   │   └── ui/                        # 2-layer Unified UI PCB Gerbers ZIP, JLCPCB BOM/CPL (Top-Only!), ERC/DRC
│   └── RENDERS/                       # Three.js interactive 3D HTML, 8 Blender Cycles PNGs, .blend, PCB/Sch PNGs
├── firmware/                          # PlatformIO ESP32-A1S V3 firmware (56 white-box DSP engines + LittleFS data/)
├── library/                           # Single-source generator + 137 iconic pedal JSON recipes (catalog.json + pedals/)
├── tools/
│   ├── pedal-manager.html             # 100% offline Graphical USB-C Web-Serial Pedal Library Manager (137 models + Demo)
│   └── sa_cli.py                      # Python USB-C Pedal Library CLI uploader/remover (info/list/upload/remove/export)
├── sim/                               # Native x86_64 Audio DSP Lab & Virtual Pedal HIL simulator (exact firmware C++)
│   └── output/                        # 12 stereo WAV demos, 7 LCD screen PNGs + showcase, 3 DSP plots, JSON reports
├── docs/                              # Architecture specs, V2 Hardware QA & V3 FIRMWARE_QA_REPORT.md
└── scripts/                           # Parametric CAD, PCB, schematic, BOM, package, render & verification scripts
```
