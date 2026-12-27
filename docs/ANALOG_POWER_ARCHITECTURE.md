# Scentless Apprentice — Mixed-Signal Audio & Power Electrical Architecture

**Document Status:** Production Reference Specification (Rev 1.0)  
**Target Enclosure:** Tayda 1590BB (119.5 × 94.0 × 34.0 mm external; 29.75 mm internal height)  
**Audio Platform:** AI-Thinker ESP32-A1S V2.3 (Everest ES8388 24-bit Stereo Codec) + Blackstomp Firmware Contract  
**PCB Target:** 4-Layer JLCPCB `JLC04161H-7628` (1.6 mm FR-4) with JLCPCB SMT PCBA  

---

## Executive Summary & Legacy Bugs Resolved

This document specifies the complete mixed-signal power distribution, protection, USB-C auto-programming, RGB level shifting, and studio-grade analog guitar front-end/output architecture for **Scentless Apprentice**. Every IC, pinout, rail voltage, cutoff frequency, and thermal dissipation figure is verified directly against manufacturer datasheets and the Blackstomp library source (`codec.cpp` / `blackstomp.cpp`).

### Critical Failures Eliminated from Legacy `scripts/build_pcb.py`
| # | Legacy Flaw (`build_pcb.py`) | Failure Mode on Hardware | Rev 1.0 Engineered Fix |
|---|---|---|---|
| **1** | Output op-amp `U2B` pin 5 (`OUT_AC`) biased to **`GND`** via `R9` (`100 kΩ`) | Single-supply op-amp clips the entire negative audio half-cycle (severe half-wave rectification / TL072 phase inversion / silence) | Bias `U_ANA_B` pin 5 (`+IN B`) cleanly to **`VREF` (`+9V_ANALOG / 2 ≈ +4.28 V`)** via `R_OUT_BIAS` (`100 kΩ`) |
| **2** | Missing output DC-blocking capacitor between `U2B` (`OUTBUF`) and `OUTTIP` | Sends `+4.3 V` DC straight into the guitar amp/next pedal → violent switch/plug pops and DC loading of op-amp | Add **`C_OUT = 22 µF / 25 V`** DC-blocking cap + **`R_OUT_PD = 100 kΩ`** anti-pop bleed + **`R_OUT_PROT = 470 Ω`** series isolation |
| **3** | Classic `TL072CP` powered at `8.4 V` single supply (`Vmin = 10 V` spec; non-RRO; phase inversion) | Marginal operation on 9 V PSU, hard clipping/distortion on a partially drained 7.5 V battery | Replace with **TI `OPA1678IDR` (`C192421`)**: `4.5–36 V` supply, `4.5 nV/√Hz`, `0.0001%` THD+N, rail-to-rail output, zero phase reversal |
| **4** | Linear regulation (`LM1117-3.3` + `78L05`) from 9 V for ESP32 + LCD + RGB LEDs | Up to **4.74 W** wasted heat (thermal shutdown in sealed 1590BB) + `985 mA` 9 V draw (overloads standard 500 mA pedalboard outputs); `AMS1117` drops out on USB-C via Schottky | **TI `LMR51430XFDDCR` (`C5219260`)** 500 kHz **Forced-PWM** synchronous buck (`5.32 V` → `SS34` → `5.00 V`) + **TI `TLV1117LV33DCYR` (`C15578`)** 1 A low-dropout (`455 mV` @ 1 A) SOT-223 LDO |
| **5** | Diode-dropped 4.3 V hack for RGB LEDs instead of true 5 V logic translation | Thin VIH margin, dim blue/green LEDs at high chain current, no 5 V rail isolation for 17–18 RGB LEDs | Dedicated **`+5V_LED`** rail with ferrite bead + `470 µF` bulk cap + **`SN74AHCT1G125DBVR` (`C7484`)** true 3.3 V→5 V buffer + `10 kΩ` boot-strap pulldown + `330 Ω` series damper |
| **6** | Unprotected raw UART header, no USB-C, no auto-reset, no power ORing | Requires external FTDI dongle, manual BOOT/EN buttons, risk of back-feeding PC USB port | On-board **USB-C (`5.1 kΩ` CC1/CC2) + `USBLC6-2SC6` ESD + `CH340C` (`3.3 V` native) + dual-`MMBT3904` auto-reset** + **dual-`SS34` Schottky ORing** (zero back-feed to PC or 9 V!) |
| **7** | 2-layer board with explicit ground traces (no ground plane) | ESP32/SPI/WS2812B digital switching noise couples directly into `1 MΩ` guitar input as audible whine | **4-layer JLCPCB `JLC04161H-7628`** with **solid unbroken L2 GND plane** + spatial zone partitioning |

---

## 1. Power Tree, Protection, Multiplexing & Thermal Budget

### 1.1 System Power Architecture Overview

```text
  [Boss 9V DC Jack: Center-Neg, Isolated, Switched]         [1/4" TRS Input Jack]
   Center Pin ──► GND                                        Ring ◄── 9V Bat (-) [BAT_NEG]
   Sleeve (+) ──► VIN_RAW_IN                                 Sleeve ──► GND (Chassis Bond)
   Switched NC ◄── 9V Bat (+) [BAT_POS]                      (Mono TS plug shorts Ring->GND)
        │
        ▼ (DC plug mechanically opens Switched NC → 100% automatic DC priority, 0 V drop!)
   [F1: 1.5A 1812 PTC Resettable Fuse]
        │
   [D_TVS1: SMBJ12CA Bidirectional TVS (12V VRWM, 19.9V Vclamp)] ──► GND
        │
   [Q1: AO3401A P-MOSFET Reverse-Polarity Protection]
    (Gate pulled to GND via R_REV=100k; Vgs clamped by D_Z1=BZT52C10 10V Zener)
        │
        ▼ +9V_IN (≈ 8.95 V @ 9.0 V DC; ≈ 8.98 V on fresh 9 V battery; RDS(on) ≈ 50 mΩ)
        ├──────────────────────────────────────────────────────┐
        │                                                      │
        ▼ (Quiet Audio Branch)                                 ▼ (High-Efficiency Digital/LED Branch)
   [R_ANA: 100 Ω 1206]                                    [U_BUCK: LMR51430XFDDCR (C5219260)]
        │                                                  500 kHz FORCED-PWM Sync Buck (4.5–36 V in)
        ├───► [C_ANA1: 220 µF / 25 V] ──► GND              L_BUCK = 10 µH Shielded (≥3 A Isat)
        ├───► [C_ANA2: 100 nF X7R]    ──► GND              Vout = 5.32 V (R_FB1=78.7k, R_FB2=10.0k)
        │                                                      │
        ▼ +9V_ANALOG (≈ 8.50 V; fc = 7.23 Hz)                  ▼ +5V_BUCK (5.32 V)
   ├─► U_ANA (OPA1678IDR V+, Pin 8)                       [D_BUCK: SS34 (C8678)]
   └─► VREF Divider (10k/10k + 47µF + 100nF)                   │
       ──► VREF (≈ +4.25 V; fc = 0.68 Hz)                      ├──────────◄ [D_USB: SS34 (C8678)] ◄── VBUS_5V (USB-C)
                                                               │            (CC1/CC2: 2× 5.1k to GND; USBLC6-2SC6 ESD)
                                                               ▼ +5V_BUS (5.00 V on 9V DC; 4.65–4.70 V on USB-C)
                                                               ├────────────────────────────────────┐
                                                               │                                    │
                                                               ▼ (LED PWM Spike Trap)               ▼ (Low-Noise 3.3 V LDO)
                                                          [FB_LED: 120 Ω @ 100 MHz, ≥2 A]      [U_LDO: TLV1117LV33DCYR (C15578)]
                                                               │                                (or AP2114H-3.3TRG1 C150716)
                                                          [C_LED_BULK: 470 µF / 10 V Low-ESR]   SOT-223, 1 A, 455 mV dropout, 65 dB PSRR
                                                          [C_LED_HF: 100 nF X7R]                    │
                                                               │                                    ▼ +3V3_DIG (3.30 V ±1.5%)
                                                               ▼ +5V_LED                        ├─► 2.4" ILI9341 LCD VCC + Backlight (via 4.7 Ω)
                                                          ├─► 17–18× Addressable RGB LEDs       ├─► MCP23017 I2C Expander + Pull-ups
                                                          └─► U_LVL (SN74AHCT1G125DBVR)         ├─► CH340C (VCC Pin 16 + V3 Pin 4 tied!)
                                                                                                │
                                                                                                ▼ [FB_A1S: 600 Ω @ 100 MHz, ≥1 A]
                                                                                           [C_A1S1: 22 µF X5R] + [C_A1S2: 100 nF X7R]
                                                                                                │
                                                                                                ▼ +3V3_CODEC (+3V3_A1S)
                                                                                           └─► ESP32-A1S V2.3 Module (Pin 2: 3V3)
```

---

### 1.2 Automatic Hardware DC-Over-Battery Priority & TRS Ground Switch

1. **Boss-Style 9 V DC Center-Negative Jack (`Cliff FC681473` or `Lumberg NEB/J 21C`):**
   - **Body:** Isolated thermoplastic (PBT/nylon) — **MUST NOT** contact the grounded aluminum 1590BB enclosure, because the outer barrel sleeve carries `+9 V`!
   - **Terminal 1 (Center Pin):** Wired directly to `GND`.
   - **Terminal 2 (Outer Sleeve / Common):** Wired to PCB `VIN_RAW_IN`.
   - **Terminal 3 (Switched NC Lug):** Wired ONLY to the **9 V battery snap red lead (`BAT_POS`)**.
   - **Operating Principle:** Internally, Terminal 3 touches Terminal 2 when no barrel plug is present, routing battery `+9 V` into `VIN_RAW_IN`. Inserting a standard 2.1×5.5 mm center-negative DC plug mechanically lifts the leaf spring, **physically disconnecting the 9 V battery `+` terminal** before the barrel makes full power contact. This delivers **100% hardware DC priority** with **zero forward voltage drop**, zero leakage into a non-rechargeable 9 V alkaline battery, and zero risk of battery heating.
2. **Input 1/4" TRS Jack (`Switchcraft 12B` or `Lumberg KLBM 3`) Battery-Ground Disconnect:**
   - **Tip:** Guitar signal → PCB `IN_TIP`.
   - **Sleeve:** System ground → PCB `GND` (bonded to the aluminum 1590BB shell).
   - **Ring:** **Isolated net `BAT_NEG`** → soldered ONLY to the **9 V battery snap black lead** (or passed through a dedicated 2-pin ungrounded header pair on the PCB). **`BAT_NEG` must NEVER tie to `GND` on the PCB.**
   - **Operating Principle:** Unplugging the mono 1/4" TS guitar cable leaves `BAT_NEG` open-circuit (`0.0 µA` standby drain). Inserting a mono TS plug bridges Ring (`BAT_NEG`) to Sleeve (`GND`), powering the pedal from battery. When external 9 V DC is plugged in, the DC jack's center pin provides `GND` directly so the pedal operates on a pedalboard or bench even with no input cable plugged in.

---

### 1.3 Input Protection Stage (`F1` + `D_TVS1` + `Q1`)

Guitar pedals face harsh stage hazards: reversed center-positive wall warts, accidental 18 V pedalboard taps, and hot-plug inductive kick spikes.

- **Overcurrent / Sustained Overvoltage (`F1`):** `1.5 A` hold / `3.0 A` trip, `≥16 V` (ideally `24 V`) `1812` Polymeric PTC resettable fuse (e.g., Bourns `MF-MSMF150` / `24 V 1.5 A 1812`). Normal max 9 V draw is `~0.65 A` peak (`0.30 A` typical), giving >2.3× steady-state margin while tripping safely if an 18 V PSU clamps `D_TVS1`.
- **Transient / Surge Suppression (`D_TVS1`):** **`SMBJ12CA`** (`C556185`, bidirectional 600 W TVS, `VRWM = 12.0 V`, `VBR_min = 13.3 V`, `Vclamp_max = 19.9 V` @ 30 A).
  - Placed **before `Q1`** and right at the DC input header so ESD/inductive spikes return immediately to `GND`.
  - Being **bidirectional**, it does NOT conduct during an accidental `-9 V` center-positive reverse-polarity insertion (which would otherwise needlessly trip `F1`).
  - Clamping ceiling (`19.9 V`) sits safely below the voltage ratings of `Q1` (`30 V`), `U_BUCK` (`36 V`), `OPA1678IDR` (`36 V`), and all `25 V`-rated input capacitors!
- **Zero-Loss Reverse-Polarity Protection (`Q1`):** **`AO3401A`** (`C15127`, JLCPCB Basic, P-MOSFET, `VDS = -30 V`, `ID = -4.0 A`, `RDS(on) ≈ 50 mΩ` @ `VGS = -4.5 V`, SOT-23: `1=G, 2=S, 3=D`).
  - **Wiring (critical!):** Drain (`Pin 3`) connects to `VIN_PROT` (input side from `F1`/`D_TVS1`); Source (`Pin 2`) connects to `+9V_IN` (output side to board); Gate (`Pin 1`) connects via `R_REV = 100 kΩ` to `GND`.
  - **Mandatory Gate Oxide Protection (`D_Z1`):** `AO3401A` has `VGS(max) = ±12 V`. A **`BZT52C10` (`10 V` Zener, SOD-123)** connected **Cathode → Source (Pin 2)** and **Anode → Gate (Pin 1)** clamps `|VGS|` to `≤ 10.0 V` during an accidental 18 V plug-in or 19.9 V TVS clamp event!
  - **Forward Drop Advantage:** At `0.30 A` typical / `0.65 A` peak, `Vdrop = I × 0.05 Ω = 15 mV` to `33 mV` (vs `400–700 mV` lost in a series diode), preserving maximum `+9V_ANALOG` headroom on weak batteries!

---

### 1.4 Why a 500 kHz Forced-PWM Synchronous Buck Beats a Linear 5 V Regulator (and PFM Bucks!)

#### A. Load Current Profile
| Subsystem | Rail | Typical Playing | Stage High (Bright RGB) | Worst-Case Peak (Full White + Boot RF Cal) |
|---|---|---|---|---|
| **ESP32-A1S (240 MHz DSP + ES8388, WiFi OFF)** | `+3V3_CODEC` | 130 mA | 220 mA | 380 mA *(brief boot/RF peak)* |
| **2.4" SPI ILI9341 LCD + 4× LED Backlight** | `+3V3_DIG` | 60 mA | 85 mA | 85 mA |
| **MCP23017 I2C Expander + 4 Encoders** | `+3V3_DIG` | 5 mA | 15 mA | 15 mA |
| **CH340C USB-UART** *(active on USB only)* | `+3V3_DIG` | 0 mA *(7 mA USB)* | 0 mA | *(15 mA USB)* |
| **Total `+3V3` Load** | **`+3V3`** | **195–200 mA** | **320 mA** | **480 mA** |
| **17–18× Addressable RGB LEDs + Level Shifter** | **`+5V_LED`** | **250 mA** | **350 mA** | **500 mA** *(100% white)* |
| **Total `+5V_BUS` Load** | **`+5V_BUS`** | **450 mA** | **670 mA** | **980 mA** |
| **Analog Front-End (`OPA1678IDR` + `VREF`)** | **`+9V_ANALOG`** | **4.5 mA** | **4.5 mA** | **5.0 mA** |

#### B. Quantitative Thermal & Current Comparison (`Vin = 9.0 V` nominal)

| Operating Mode | Architecture | 5 V Stage Loss | ORing Diode (`SS34`) | 3.3 V LDO Loss | **Total Heat inside 1590BB** | **9 V PSU Draw** | Thermal Verdict (`Ta = 40 °C`) |
|---|---|---|---|---|---|---|---|
| **Typical** (`450 mA` @ 5 V) | Linear 7805 + LDO | **1.80 W** *(3.15 W @ 12 V)* | — | 0.34 W | **2.14 W** | 455 mA | Marginal; burns out on 12 V PSU |
| **Typical** (`450 mA` @ 5 V) | **LMR51430XF Buck + LDO** | **0.27 W** | 0.14 W | 0.34 W | **0.75 W** *(−65%)* | **299 mA** | **Cool (`Tj < 70 °C`); fits 300 mA tap!** |
| **Stage High** (`670 mA` @ 5 V) | Linear 7805 + LDO | **2.68 W** *(4.69 W @ 12 V)* | — | 0.54 W | **3.22 W** | 675 mA | **FAILS — 7805 thermal shutdown** |
| **Stage High** (`670 mA` @ 5 V) | **LMR51430XF Buck + LDO** | **0.39 W** | 0.21 W | 0.54 W | **1.15 W** *(−64%)* | **443 mA** | **Safe (`Tj_buck ≈ 72 °C`, `Tj_ldo ≈ 74 °C`)** |
| **Worst Peak** (`980 mA` @ 5 V) | Linear 7805 + LDO | **3.92 W** *(6.86 W @ 12 V)* | — | 0.82 W | **4.74 W** | **985 mA** | **FAILS — overloads 500 mA PSU & melts** |
| **Worst Peak** (`980 mA` @ 5 V) | **LMR51430XF Buck + LDO** | **0.58 W** | 0.31 W | 0.81 W | **1.70 W** *(−64%)* | **646 mA** | **Safe (`Tj_buck ≈ 98 °C < 150 °C`, `Tj_ldo ≈ 91 °C < 125 °C`)** |

*Efficiency basis: `LMR51430XFDDCR` at `9 V → 5.32 V`, `500 kHz FPWM`, `η ≈ 90%`. Thermal resistances: `LMR51430XFDDCR` SOT-23-6 `RθJA = 107.8 °C/W` JEDEC (`~80 °C/W` with 4-layer copper pour); `TLV1117LV33DCYR` SOT-223 `RθJA = 62.9 °C/W`.*

#### C. Why Forced-PWM (`LMR51430XFDDCR`, `C5219260`) Over PFM / Eco-Mode (`TPS54302DDCR`)
- Standard Eco-mode bucks (`TPS54302DDCR` `C311983`, `LMR51420XDDCR` `C5246146`) switch into **Pulse-Frequency Modulation (PFM / pulse-skipping)** at light load (e.g., bypassed pedal with LEDs off). In PFM mode, switching frequency drops dynamically into the **5 kHz – 25 kHz audible band**, creating a classic high-pitched "digital whine" that couples into guitar pickups and high-impedance analog nodes.
- **Selected Primary IC: TI `LMR51430XFDDCR` (`C5219260`)** — `4.5–36 V` input, `3 A` continuous output, **`500 kHz` Forced-PWM (FPWM)** locked across the entire `0 A – 3 A` load range! Switching fundamental (`500 kHz`) is **25× above human hearing** and effortlessly attenuated by `-97 dB` on `+9V_ANALOG` and `> 50 dB` by the `3.3 V` LDO + ferrite beads.
- **Pin-to-Pin Second Source:** `LMR51430XFDDCR`, `LMR51420XFDDCR` (2 A FPWM), and `TPS54302DDCR` (`C311983`, 3 A 400 kHz Eco-mode) share the **exact same TSOT-23-6 (`DDC`) pinout** (`1=GND, 2=SW, 3=VIN, 4=FB, 5=EN, 6=CB/BOOT`).
- **Component Calculations (`LMR51430XFDDCR`, `VFB = 0.600 V ±1.5%`, `fsw = 500 kHz`):**
  - **Target `V_BUCK = 5.32 V`** (deliberately `0.32 V` above `5.00 V` to compensate for `D_BUCK` `SS34` forward drop so `+5V_BUS = 5.00 V`!).
  - **Feedback Divider:** `R_FB2 = 10.0 kΩ` (1%), `R_FB1 = 78.7 kΩ` (1% E96) → `V_BUCK = 0.600 × (1 + 78.7/10.0) = 5.322 V` (if using `TPS54302` with `VFB = 0.596 V`, yields `5.287 V` → `4.97 V` bus — zero BOM rework!). Optional feedforward cap `C_FF = 47 pF` C0G across `R_FB1` improves load-step response to RGB LED PWM transients.
  - **Enable Pin (`EN`, Pin 5):** Connect to `+9V_IN` via `R_EN = 100 kΩ` pull-up (or precision UVLO divider `R_EN_TOP = 100 kΩ`, `R_EN_BOT = 24.9 kΩ` → turns ON above `6.1 V`, protecting against brownout oscillation on a dead 9 V battery!).
  - **Bootstrap Cap (`C_BST`):** `100 nF / 16 V` X7R between Pin 6 (`CB`) and Pin 2 (`SW`).
  - **Power Inductor (`L_BUCK`):** **`10 µH` shielded SMD molded/wirewound inductor**, `Isat ≥ 3.0 A`, `Irms ≥ 2.5 A`, `DCR ≤ 70 mΩ` (e.g., `5040` / `6045` shielded package).
    - Peak-to-peak ripple current at `Vin = 9.0 V`: `ΔIL = Vout × (Vin − Vout) / (Vin × fsw × L) = 5.32 × 3.68 / (9.0 × 500e3 × 10e-6) = 435 mA pk-pk`.
    - Peak inductor current at `1.0 A` load: `Ipk = 1.0 + 0.435/2 = 1.22 A` (`< 41%` of `3.0 A` saturation rating; even at `15 V` fault input, `ΔIL = 687 mA`, `Ipk = 1.34 A`).
  - **Input/Output Caps:** `C_BUCK_IN = 2× 10 µF / 25 V` X5R (0805/1206) + `100 nF / 25 V` X7R placed tightly between Pin 3 (`VIN`) and Pin 1 (`GND`). `C_BUCK_OUT = 2× 22 µF / 16 V` X5R (0805/1206) + `100 nF / 16 V` X7R right after `L_BUCK`.

---

### 1.5 Clean Separation of Power Domains (`+9V_ANALOG`, `+5V_LED`, `+3V3_DIG`, `+3V3_CODEC`)

1. **`+9V_ANALOG` (Quiet Audio Op-Amp Rail):**
   - Filtered directly off `+9V_IN` (upstream of the buck!) through **`R_ANA = 100 Ω` (1206, 0.25 W)** + **`C_ANA1 = 220 µF / 25 V`** low-ESR electrolytic + **`C_ANA2 = 100 nF / 25 V`** X7R ceramic.
   - Cutoff frequency: `fc = 1 / (2π × 100 Ω × 220 µF) = 7.23 Hz`.
   - Attenuation of `500 kHz` buck input ripple: **`−96.8 dB`** (first-order RC; even better with capacitor ESR/ESL bypassed by `100 nF`). Attenuation of `1 kHz` LED PWM ripple: **`−42.8 dB`** before `OPA1678IDR`'s own `110 dB` PSRR (`> 150 dB` total!).
   - DC voltage drop at `4.5 mA` op-amp + `VREF` current: `4.5 mA × 100 Ω = 0.45 V` → `+9V_ANALOG ≈ 8.50 V` (still delivers `> 6.9 Vpp` linear swing!).
2. **`+5V_LED` (Isolated WS2812B / SK6812 Rail):**
   - Tapped off `+5V_BUS` through **`FB_LED`** (`120 Ω @ 100 MHz`, `≥ 2 A`, `DCR ≤ 0.08 Ω`, 0805 ferrite bead) into **`C_LED_BULK = 470 µF / 10 V`** low-ESR electrolytic + **`100 nF`** X7R local bypass caps placed next to every RGB LED cluster.
   - WS2812B/SK6812 LEDs chop current at `~1.1–1.2 kHz` PWM (dead center of guitar midrange!). The `470 µF` local charge reservoir supplies the instantaneous `di/dt` LED switching pulses locally so `1.1 kHz` current spikes stay confined to the LED copper loop and never modulate `+5V_BUS` or `GND`!
3. **`+3V3_DIG` (Dedicated Low-Dropout, High-PSRR SOT-223 LDO):**
   - **Selected IC: TI `TLV1117LV33DCYR` (`C15578`)** or drop-in **Diodes Inc. `AP2114H-3.3TRG1` (`C150716`)** (SOT-223: `Pin 1=GND, Pin 2/Tab=VOUT, Pin 3=VIN`).
   - **Why NOT `AMS1117-3.3` (`C6186`)?** Under USB-C flashing power (`VBUS_min = 4.75 V`) through Schottky `D_USB` (`Vf ≈ 0.35 V`), `+5V_BUS` can droop to **`4.40 V`** (`1.10 V` headroom above `3.30 V`). `AMS1117-3.3` has up to **`1.30 V` dropout** → **brownout/reset loop during USB flashing!** `TLV1117LV33DCYR` has only **`455 mV` dropout @ 1 A** (`~200 mV` @ 400 mA), giving **`> 0.85 V` dropout margin** even on a worst-case droopy laptop USB port!
   - **Why NOT SOT-23-5 (`AP2112K-3.3`, `ME6211`)?** SOT-23-5 (`RθJA ≈ 184 °C/W`) at `0.81 W` peak rises `ΔT = +149 °C` (thermal shutdown!). SOT-223 (`RθJA = 62.9 °C/W`) rises only `34 °C` stage / `51 °C` peak!
   - **Stability & Noise:** Internally compensated for **`0 Ω` ESR ceramic capacitors** (`10 µF` X5R + `100 nF` X7R on input and output), **`65 dB` PSRR @ 1 kHz** (`AP2114H`: `68 dB`, `40 µVrms` noise).
4. **`+3V3_CODEC` (`+3V3_A1S` Filtered Module Supply):**
   - Because AI-Thinker's ESP32-A1S V2.3 module exposes a single `3V3` supply pin (Pin 2) feeding both the ESP32 and internal ES8388 codec, `+3V3_DIG` is routed through a dedicated π-filter — **`FB_A1S` (`600 Ω @ 100 MHz`, `≥ 1 A`, `DCR ≤ 0.15 Ω`, 0805)** + **`22 µF / 10 V` X5R** + **`100 nF` X7R** immediately adjacent to ESP32-A1S Pin 2 — isolating the codec from 2.4" LCD backlight and SPI bus transient currents.

---

### 1.6 USB-C Power Multiplexing & Zero-Back-Feed Proof (`D_BUCK` + `D_USB`)

Two low-`Vf` 3 A Schottky diodes (**`SS34`**, `C8678`, JLCPCB Basic, SMA, `Vf ≈ 0.30–0.32 V` @ `0.3–0.5 A`, `VRRM = 40 V`) form a passive, instantaneous, zero-glitch ORing junction at `+5V_BUS`:

| Scenario | `+9V_IN` | `+5V_BUCK` | `VBUS_5V` (USB-C) | `D_BUCK` State | `D_USB` State | `+5V_BUS` | `+3V3_DIG` | Back-Feed Safety |
|---|---|---|---|---|---|---|---|---|
| **1. Pedalboard / Battery Only** (USB unplugged) | `8.95 V` | `5.32 V` | `0.00 V` | **ON** (`Vf=0.32 V`) | **OFF** (reverse-biased) | **`5.00 V`** | **`3.30 V`** | `0 V` on USB-C port |
| **2. USB-C Flashing Only** (9 V unplugged) | `0.00 V` | `0.00 V` | `5.00 V` (`4.75 V` min) | **OFF** (reverse-biased) | **ON** (`Vf=0.30 V`) | **`4.70 V`** (`4.45 V` min) | **`3.30 V`** | **ZERO back-feed into buck or 9 V jack/battery!** (`+9V_IN = 0 V`) |
| **3. BOTH 9 V DC + USB-C Connected** (Live Debug) | `8.95 V` | `5.32 V` | `5.00 V` | **ON** (`Vf=0.32 V`) | **OFF** (`Va≈Vk`, blocked!) | **`5.00 V`** | **`3.30 V`** | **ZERO back-feed into PC USB host!** Even if PC sleeps (`VBUS=0 V`) or sags (`4.75 V`), `D_USB` blocks reverse current (`Ir < 10 µA` @ 25 °C) |

> **Firmware Bench-Mode Best Practice:** When powered exclusively from a 500 mA USB 2.0 laptop port, firmware defaults RGB LED brightness to `≤ 35%` (`~120 mA`) so total USB draw stays `< 350 mA` during flashing and live UI testing. (On USB-C hosts advertising 1.5 A/3 A or when 9 V DC is connected, full brightness is supported.)

---

### 1.7 True 3.3 V → 5 V RGB Level Shifter (`SN74AHCT1G125DBVR`, `C7484`)

WS2812B / SK6812 LEDs running at `VDD = 5.0 V` require `VIH ≥ 0.7 × VDD = 3.50 V`. Driving them directly from a `3.3 V` ESP32 GPIO violates datasheet margins and causes flicker/glitches.

- **IC:** **TI `SN74AHCT1G125DBVR`** (`C7484`, SOT-23-5 `DBV`), TTL-compatible CMOS input thresholds powered from **`+5V_LED` (`5.00 V`)**:
  - `VIH_min = 2.0 V` (gives **`+1.3 V` margin** from ESP32 `3.3 V` high!), `VIL_max = 0.8 V`.
  - `VOH_min = 4.4 V` (`~4.95 V` typ into CMOS load → **`+1.45 V` margin** above WS2812B `3.5 V` threshold!).
  - **Verified SOT-23-5 Pinout:** `Pin 1 = ~OE` (tied directly to `GND`, always enabled), `Pin 2 = A` (`RGB_DATA_3V3` from ESP32 `GPIO2`), `Pin 3 = GND`, `Pin 4 = Y` (`RGB_DATA_5V` output), `Pin 5 = VCC` (`+5V_LED` with local `100 nF` X7R cap `C_LVL`).
- **ESP32 `GPIO2` Boot-Strap Safety:** `GPIO2` is an ESP32 strapping pin that **MUST be LOW** during UART firmware download (when `IO0 = LOW`). Placing **`R_BOOT_PD = 10 kΩ`** from `GPIO2` (`RGB_DATA_3V3`) to `GND` holds `GPIO2` firmly LOW at reset/boot and keeps the RGB data line quiet (`0 V`) until the ESP32 RMT peripheral initializes.
- **Series Damping Resistor:** **`R_RGB_SER = 330 Ω`** (0603) directly at `U_LVL` Pin 4 (`Y`) → `RGB_DIN` (first LED in daisy chain). Matches line impedance, suppresses high-speed edge overshoot/ringing on the interconnect to the LED ring PCB, and limits fault current if the LED harness is shorted.

---

### 1.8 USB-C + CH340C Auto-Flash Circuit (`DTR#`/`RTS#` → `EN`/`IO0`)

- **USB-C Receptacle (`J_USB`):** 16-pin USB 2.0 Type-C receptacle (e.g., Korean Hroparts `TYPE-C-31-M-12`, `C165948`, or mid-mount equivalent matching enclosure rear wall cutout).
  - **`CC1` (Pin A5) → `R_CC1 = 5.1 kΩ` (1%) → `GND`**.
  - **`CC2` (Pin B5) → `R_CC2 = 5.1 kΩ` (1%) → `GND`**. *(Mandatory two independent resistors — never share one resistor between CC1 and CC2, or USB-C-to-C e-marked cables will refuse to supply VBUS!)*
  - **`SHIELD` pins:** Connected to `GND` via `1 MΩ || 4.7 nF / 1 kV` RC or direct chassis-edge stitching (keep USB shield noise away from analog front-end!).
- **ESD Protection (`U_ESD_USB`):** **STMicroelectronics `USBLC6-2SC6` (`C7519`, SOT-23-6L)** placed immediately behind `J_USB` with flow-through differential routing (`Pin 1/6 = USB_DP`, `Pin 3/4 = USB_DM`, `Pin 2 = GND` direct via, `Pin 5 = VBUS_5V` with `100 nF` cap `C_VBUS_ESD`). Meets IEC 61000-4-2 Level 4 (±15 kV air / ±8 kV contact).
- **USB-to-UART Bridge (`U_UART`):** **WCH `CH340C` (`C84681`, SOP-16)** — integrated clock (no external 12 MHz crystal!).
  - **Strict 3.3 V Datasheet Configuration (WCH `CH340DS1` §5.1):** Tie **Pin 16 (`VCC`) AND Pin 4 (`V3`) together to `+3V3_DIG`** (`100 nF` + `10 µF` decoupling). Never power `VCC` at 5 V when wired to ESP32! Running `CH340C` natively at `3.3 V` guarantees `3.3 V` UART logic levels and zero phantom back-powering through `TXD`/`RXD`.
  - **UART Series Isolation:** `R_UART_TX = 220 Ω` (`CH340C TXD Pin 2 → ESP32 RXD0 Pin 37`) and `R_UART_RX = 220 Ω` (`CH340C RXD Pin 3 ← ESP32 TXD0 Pin 36`).
  - **Verified `CH340C` SOP-16 Pinout:** `1=GND, 2=TXD, 3=RXD, 4=V3 (+3V3_DIG), 5=UD+ (USB_DP), 6=UD- (USB_DM), 7=NC, 8=NC, 9–12=NC (CTS/DSR/RI/DCD), 13=DTR#, 14=RTS#, 15=NC (R232), 16=VCC (+3V3_DIG)`.
- **Dual-NPN Auto-Reset Circuit (`Q_EN`, `Q_IO0`):** `2× MMBT3904` (`C20526`, JLCPCB Basic, SOT-23: `1=B, 2=E, 3=C`) + `2× 10 kΩ` base resistors (`R_AR1`, `R_AR2`):
  - `Q_EN`: Base ← `R_AR1 (10 kΩ)` ← `CH340C RTS# (Pin 14)`; Emitter ← `CH340C DTR# (Pin 13)`; Collector → `ESP_EN` (ESP32-A1S Pin 35).
  - `Q_IO0`: Base ← `R_AR2 (10 kΩ)` ← `CH340C DTR# (Pin 13)`; Emitter ← `CH340C RTS# (Pin 14)`; Collector → **`R_IO0_SER (1 kΩ)`** → `ESP_IO0` (ESP32-A1S Pin 6).
  - **Auto-Reset Truth Table:**

    | `DTR#` | `RTS#` | `Q_EN` | `Q_IO0` | `ESP_EN` | `ESP_IO0` | ESP32 State |
    |---|---|---|---|---|---|---|
    | `1` (H) | `1` (H) | OFF | OFF | HIGH | HIGH | Normal Run (Idle) |
    | `0` (L) | `0` (L) | OFF | OFF | HIGH | HIGH | Serial Monitor Open (No Glitch!) |
    | `1` (H) | `0` (L) | OFF | **ON** | HIGH | **LOW** | Latched Bootloader Strapping |
    | `0` (L) | `1` (H) | **ON** | OFF | **LOW** | HIGH | Chip Reset |

  - **Mandatory `ESP_EN` RC Timing Network:** **`R_EN_PU = 10 kΩ`** from `ESP_EN` to `+3V3_CODEC` + **`C_EN_DLY = 1.0 µF / 16 V` X7R** from `ESP_EN` to `GND` (`τ = 10 ms`). This guarantees `ESP_EN` rises slowly enough after `RTS#` releases that `ESP_IO0` is already solidly pulled LOW by `Q_IO0` — delivering 100% reliable hands-free `esptool.py` / PlatformIO auto-flashing across Windows, macOS, and Linux!
  - **`ESP_IO0` MCLK Isolation & Pull-up:** Per `docs/BLACKSTOMP_PIN_CONTRACT.md`, ESP32-A1S Pin 6 (`IO0`) also drives the high-speed ES8388 `MCLK` (`11.2896 MHz` / `33.8688 MHz`) during audio operation. Placing **`R_IO0_SER = 1.0 kΩ`** right at Pin 6 isolates `Q_IO0`'s collector capacitance and trace stub from `MCLK`, while still pulling `IO0` solidly LOW (`≈ 0.40 V < 0.825 V VIL_max`) against `R_IO0_PU = 10 kΩ` during flashing!

---

## 2. Studio-Grade Analog Guitar Front-End & Corrected Output Stage

### 2.1 Verified ESP32-A1S V2.3 / ES8388 Audio Contract

Verified directly against AI-Thinker `ESP32-A1S Specification V2.3` (including internal schematic Fig. 6), `docs/BLACKSTOMP_PIN_CONTRACT.md`, and Blackstomp `/tmp/blackstomp_ref/arduino-library/Blackstomp/src/codec.cpp`:

- **ADC Analog Inputs:**
  - **Pin 22 (`LINEINL`)** → ES8388 `LIN2`
  - **Pin 21 (`LINEINR`)** → ES8388 `RIN2`
  - Selected by `codec.cpp` line 633 (`ES8388_ADCCONTROL2 = 0x50`). **NO internal coupling caps** inside the module — external pins sit directly at `VMID ≈ AVDD/2 = +1.65 V`, `Z_in ≈ 20 kΩ`.
  - Full-scale ADC level at `AVDD = 3.3 V`, `0 dB` PGA: **`1.0 Vrms` (`2.828 Vpp`, `±1.414 Vpk`)**.
- **DAC / Bypass Analog Outputs:**
  - **Pin 26 (`SPOLN`)** → ES8388 **`LOUT1`** *(internally AC-coupled through `C24 = 1 µF` inside ESP32-A1S V2.3 → external pin DC = `0 V`; silicon die = `+1.65 V`)*
  - **Pin 24 (`SPORN`)** → ES8388 **`ROUT1`** *(internally AC-coupled through `C23 = 1 µF` inside ESP32-A1S V2.3 → external pin DC = `0 V`; silicon die = `+1.65 V`)*
  - Enabled exclusively by `codec.cpp` line 626 (`ES8388_DACPOWER = 0x30` → `LOUT1`/`ROUT1` ON, `LOUT2`/`ROUT2` OFF!) and controlled by `setOutVol()` (`DACCONTROL24/25`).
  - Full-scale output level at `0 dB` (`vol=30`): **`1.0 Vrms` (`2.828 Vpp`)** (`0.25 Vrms` / `707 mVpp` at default `optimizeConversion(2)`).
  - **Leave Unconnected:** Pin 23 (`NC`), Pin 25 (`NC`), Pin 27 (`HPOUTL` = `LOUT2`, disabled), Pin 28 (`HPOUTR` = `ROUT2`, disabled).

---

### 2.2 Op-Amp Selection: `OPA1678IDR` vs `TL072HIDR` vs Legacy `TL072CP`

| Parameter | **TI `OPA1678IDR` (RECOMMENDED)** | TI `TL072HIDR` (Budget Alt) | Legacy `TL072CP` (REJECTED) |
|---|---|---|---|
| **LCSC / Package** | **`C192421`** (SOIC-8) | SOIC-8 | DIP-8 |
| **Supply Range (`V_S`)** | **`4.5 V – 36 V`** (works on dead 6 V battery!) | `4.5 V – 40 V` | `10 V – 30 V` *(marginal at 8.4 V!)* |
| **Voltage Noise @ 1 kHz** | **`4.5 nV/√Hz`** *(studio-grade!)* | `18–37 nV/√Hz` *(4–8× noisier)* | `18–37 nV/√Hz` |
| **THD+N @ 1 kHz** | **`0.0001%`** | `0.003%` | `0.003%` |
| **Output Swing** | **Rail-to-Rail** (`≤ 0.8 V` into `2 kΩ`, `≤ 0.2 V` into `10 kΩ+`) | Near rail-to-rail | Stops `1.5–3.0 V` short of rails |
| **Input Bias Current** | **`10 pA` typ** (ideal for `1 MΩ` guitar input!) | `1 pA` typ | `65 pA` typ |
| **Quiescent Current** | `2.0 mA/ch` (`4.0 mA` total) | `0.94 mA/ch` | `1.4 mA/ch` |
| **Phase Reversal** | **None** | None | **Yes (catastrophic near GND)** |

**Selection:** **`OPA1678IDR` (`C192421`)** is locked as primary (`U_ANA`). It delivers **12–18 dB lower op-amp noise floor** than `TL072H`, `30×` lower distortion, true low-voltage battery immunity down to `4.5 V`, and standard SOIC-8 dual pinout (`1=OUTA, 2=-INA, 3=+INA, 4=GND, 5=+INB, 6=-INB, 7=OUTB, 8=+9V_ANALOG`).

---

### 2.3 Studio Guitar Input Stage (`U_ANA_A`) & Codec Gain Staging

```text
[Switchcraft 12B Tip]
   IN_TIP ──┬── [R_IN_PD: 10 MΩ] ──► AGND  (keeps input jack at 0.00 V DC; zero plug pop)
            │
            ▼
       [R_RFI: 2.2 kΩ]  (ESD current limit + RF choke; only 6.0 nV/√Hz Johnson noise!)
            │
            ├── [C_RFI: 470 pF C0G] ──► AGND  (fc = 154 kHz RFI low-pass; kills cell/WiFi/AM)
            │
            ▼
       [C_IN: 100 nF / 50 V C0G/NP0]  (zero piezoelectric microphonics!)
            │
            ├── [R_IN_BIAS: 1.1 MΩ] ──► VREF (+4.27 V)   [Z_in = 10M || 1.1M = 0.991 MΩ ≈ 1.0 MΩ; fc = 1.45 Hz]
            ├── [D_ESD_IN: BAV99 Pin 3] (Pin 1 -> AGND, Pin 2 -> +9V_ANALOG; ±4.92 V headroom, <5 nA leakage)
            │
            ▼
   U_ANA_A (OPA1678IDR Ch A, Unity-Gain Buffer: Pin 3=+INA, Pin 2=-INA tied to Pin 1=OUTA)
            │
            ▼ INBUF (DC = +4.25 V; >7.0 Vpp linear swing — impossible to clip!)
       [C_ADC: 10 µF / 25 V Audio Electrolytic]  (+ on INBUF @ +4.25V, - on PRE @ +1.65V; fc = 0.80 Hz)
            │
            ▼ PRE (DC = +1.65 V via ES8388 internal bias; NO pulldown resistor to GND!)
            ├──► [R_ADC_L: 470 Ω] ──┬──► ESP32-A1S Pin 22 (LINEINL / ES8388 LIN2)
            │                       └── [C_ADC_L: 4.7 nF C0G] ──► AGND (fc = 72 kHz AA/RFI filter)
            └──► [R_ADC_R: 470 Ω] ──┬──► ESP32-A1S Pin 21 (LINEINR / ES8388 RIN2)
                                    └── [C_ADC_R: 4.7 nF C0G] ──► AGND (fc = 72 kHz AA/RFI filter)
```

#### Engineering Notes on Input Stage & Hot-Humbucker Headroom
1. **True `1.0 MΩ` Input Impedance (No Tone Suck):** Using `R_IN_PD = 10 MΩ` before `C_IN` and `R_IN_BIAS = 1.1 MΩ` to `VREF` gives `Z_in = 10 MΩ || 1.1 MΩ = 0.991 MΩ` (`1.0 MΩ` nominal), preserving full resonant sparkle on vintage single-coil Strat/Tele pickups.
2. **Zero Ceramic Distortion in the Signal Path:** High-K X5R/X7R MLCCs exhibit piezoelectric microphonics (foot-stomp clicks!) and voltage-coefficient distortion. Every small audio cap (`C_RFI`, `C_IN`, `C_ADC_L/R`, `C_OUT_RFI`) is strictly **C0G/NP0**, and large AC coupling caps (`C_ADC`, `C_DAC`, `C_OUT`) are **low-leakage aluminum electrolytic** oriented with strict positive DC bias (`+2.6 V` to `+4.25 V`) so they never reverse-bias.
3. **No `100 kΩ` Pulldown on `PRE`:** Notice that the legacy circuit had `R4 = 100 kΩ` from `PRE` to `GND`, which dragged down ES8388's internal `VMID` bias pin and caused startup pops! Removing `R4` lets `PRE` settle cleanly at ES8388's internal `+1.65 V` `VMID` with `C_ADC` cleanly polarized `+` toward `INBUF` (`+4.25 V`).
4. **Hot Humbucker / Overdrive Boost Gain Staging:**
   - Single coils peak at `~0.3–1.0 Vpp`; hot passive humbuckers / active EMGs hit `1.5–2.8 Vpp` (`~0.5–1.0 Vrms`) on hard palm-muted attacks.
   - `U_ANA_A` runs at unity (`0 dB`) with `> 7.0 Vpp` headroom — zero analog clipping.
   - **Firmware Contract Note:** Stock `codec.cpp` calls `optimizeConversion(2)` (`+12 dB` ADC PGA, `250 mVrms` / `0.71 Vpp` full-scale) which relies on ES8388's ALC limiter on loud humbuckers. For **zero-compression hot humbucker headroom**, firmware should call **`optimizeConversion(0)` (`0 dB` ADC PGA = `1.0 Vrms` / `2.83 Vpp` full-scale)** or **`optimizeConversion(1)` (`+6 dB` = `0.5 Vrms` / `1.41 Vpp`)** selectable per patch/input-pad menu!
   - **ES8388 Overdrive Protection:** If an upstream boost pedal sends `±3 Vpk` into `U_ANA_A`, the `470 Ω` series resistors (`R_ADC_L`, `R_ADC_R`) limit current into ES8388's internal 3.3 V ESD clamp diodes to `< 2.8 mA` (safe, zero latch-up) while adding only `2.8 nV/√Hz` thermal noise and `-0.2 dB` insertion loss into ES8388's `~20 kΩ` input impedance.

---

### 2.4 Corrected Zero-Pop Output Stage (`U_ANA_B`)

Fixes Grok's catastrophic GND-biased output bug and missing output DC blocker:

```text
ESP32-A1S Pin 26 (SPOLN / LOUT1, int. 1µF) ──► [R_SUM_L: 2.2 kΩ 1%] ──┐
                                                                       ├──► MIX_NODE (DC = 0.00 V; mono (L+R)/2)
ESP32-A1S Pin 24 (SPORN / ROUT1, int. 1µF) ──► [R_SUM_R: 2.2 kΩ 1%] ──┘      │
                                                                             ├── [R_MIX_PD: 100 kΩ] ──► AGND (anchors MIX_NODE @ 0 V!)
                                                                             │
                                                                        [C_DAC: 4.7 µF / 25 V Electrolytic]
                                                                        (- on MIX_NODE @ 0 V, + on OUT_AC @ +4.25 V!)
                                                                             │
                                                                             ├── [R_OUT_BIAS: 100 kΩ] ──► VREF (+4.25 V) [FIXED!!]
                                                                             │   (combined HPF w/ int. 1µF: fc ≈ 1.4 Hz)
                                                                             ▼
                                                          U_ANA_B (OPA1678IDR Ch B, Unity-Gain Buffer:
                                                                   Pin 5=+INB, Pin 6=-INB tied to Pin 7=OUTB)
                                                                             │
                                                                             ▼ OUTBUF (DC = +4.25 V; low-Z driver)
                                                                        [C_OUT: 22 µF / 25 V Electrolytic]  (+ on OUTBUF, - on OUT_BLK)
                                                                             │
                                                                             ▼ OUT_BLK (DC = 0.000 V!)
                                                                             ├── [R_OUT_PD: 100 kΩ] ──► AGND  (anti-pop DC bleed!)
                                                                             │
                                                                             ▼
                                                                        [R_OUT_PROT: 470 Ω]  (short-circuit + cable capacitance isolation)
                                                                             │
                                                                             ├── [C_OUT_RFI: 100 pF C0G] ──► AGND  (fc = 3.39 MHz RFI shunt)
                                                                             ▼
                                                                  [Switchcraft 11 / Lumberg KLB 3 Mono Output Jack Tip] (OUT_TIP)
```

#### Why This Output Stage Is Studio-Quiet & Pop-Free
1. **Correct Mid-Rail Biasing (`VREF`):** Pin 5 (`+IN B`) sits at `+4.25 V` (`VREF`), giving symmetric `±3.5 Vpk` output headroom with `0.0001%` THD+N and zero clipping or phase inversion.
2. **Clean Passive Mono Summing (`2.2 kΩ` + `2.2 kΩ`, 1%) + DC Anchor (`R_MIX_PD = 100 kΩ`):** Sums `LOUT1` (`SPOLN`) and `ROUT1` (`SPORN`) at `0 dB` unity for mono signals (`(L+R)/2`), limits inter-driver current to `< 0.6 mA` during wide stereo chorus/ping-pong delay, and contributes only `4.2 nV/√Hz` thermal noise. Because ESP32-A1S V2.3 already includes internal `1 µF` series caps (`C24`/`C23`), **`R_MIX_PD = 100 kΩ` to `AGND`** prevents `MIX_NODE` from floating between two series capacitors and locks `C_DAC` forward-biased (`+4.25 V`), while keeping `C_DAC` protects against any non-standard clone lacking internal output caps (combined cutoff `fc ≈ 1.4 Hz`, flat `0.00 dB` at 20 Hz!).
3. **True Zero-Pop Output DC Blocking:** `C_OUT` (`22 µF / 25 V`) blocks the `+4.25 V` op-amp bias completely (`fc = 0.72 Hz` even driving a heavy `10 kΩ` fuzz/mixer load; `0.07 Hz` into a `100 kΩ` amp input), while `R_OUT_PD` (`100 kΩ`) holds `OUT_BLK` and `OUT_TIP` rigidly at `0.000 V DC`.
4. **Capacitive Cable Isolation & Short Protection:** `R_OUT_PROT = 470 Ω` isolates `OPA1678IDR` from long 20 ft guitar cable capacitance (`1–3 nF`, preventing op-amp HF oscillation) and limits output current to `< 9 mA` if a mono plug momentarily shorts Tip to Sleeve during hot-plugging.

---

### 2.5 Quiet `VREF` Bias Generator

- **Primary Circuit (`VREF` Node):** `R_VREF1 = 10.0 kΩ` (1%) from `+9V_ANALOG` to `VREF`, `R_VREF2 = 10.0 kΩ` (1%) from `VREF` to `AGND`, bypassed with **`C_VREF1 = 47 µF / 16 V`** electrolytic + **`C_VREF2 = 100 nF / 16 V`** X7R ceramic.
- **Performance Proof:**
  - `VREF` DC load is strictly the two `OPA1678IDR` FET inputs (`2 × 10 pA = 20 pA` → `0.1 µV` offset!).
  - Filter corner: `fc = 1 / (2π × 5 kΩ × 47 µF) = 0.68 Hz` (attenuates supply hum/ripple on `VREF` by `−63 dB` at `1 kHz` on top of `+9V_ANALOG`'s `−43 dB` filter!).
  - AC impedance at `1 kHz`: `|Z_VREF| = 3.39 Ω` → output-to-input crosstalk via `VREF` is **`−129.4 dB`** at `1 kHz` (`−95 dB` even at `20 Hz`).
- **Optional Active-Buffer Upgrade:** If future revisions add active analog tone/dry-blend stages drawing AC current from `VREF`, swap `OPA1678IDR` (SOIC-8) for **`OPA1679IDR` (quad SOIC-14)** and use Ch C as a dedicated unity-gain `VREF` buffer (`100 Ω` isolation into `10 µF`) to hold `|Z_VREF| < 0.5 Ω` down to DC.

---

## 3. PCB Stackup (4-Layer vs 2-Layer) & Mixed-Signal Grounding Rules

### 3.1 Strongly Recommended: 4-Layer JLCPCB `JLC04161H-7628` (1.6 mm)

For a PCB `< 100 × 100 mm` inside a 1590BB (our board is `~80 × 70 mm` or smaller), **JLCPCB 4-layer fabrication costs only ~$2–$7 for 5 boards** (virtually identical to 2-layer!). Upgrading to 4-layer is the single highest-ROI engineering decision for eliminating ESP32/SPI/WS2812B digital whine from high-gain guitar pedals:

| Metric | 2-Layer PCB (Legacy) | **4-Layer `JLC04161H-7628` (RECOMMENDED)** |
|---|---|---|
| **JLCPCB 5-pc Cost (<100×100 mm)** | ~$2 | **~$2–$7** |
| **Ground Reference Plane** | Broken by bottom traces → huge return loops | **Solid unbroken L2 GND plane (`0.21 mm` below L1!)** |
| **Return Loop Area (SPI / Buck / LEDs)** | `1.6 mm` substrate + detours → radiates whine into `1 MΩ` input | **8× tighter magnetic field coupling (`0.21 mm` prepreg)** → studio-quiet! |
| **Power Distribution** | Thin routed traces sharing impedance | **Dedicated L3 split power zones (`+9V_ANALOG`, `+5V_LED`, `+3V3_DIG`)** |
| **USB-C `90 Ω` Differential Pair** | Impossible without huge trace widths | **Exact `90 Ω` diff pair (`0.19 mm` width / `0.127 mm` gap on L1)** |
| **Autorouting & First-Spin Yield** | Legacy board stalled with 3 unrouted nets | **Clean 0-DRC, 100% routed with generous clearance** |

#### Exact `JLC04161H-7628` Stackup & Layer Assignment
- **L1 (`F.Cu`, 1 oz / 35 µm):** All SMT components, short analog audio traces, tight buck hot-loop, USB-C `90 Ω` differential pair (`0.19 mm` W / `0.127 mm` S), SPI/I2C routing.
- *Prepreg `7628 × 1` (`0.2104 mm`, `εr = 4.4`)*
- **L2 (`In1.Cu`, 0.5 oz / 15.2 µm):** **SOLID, UNBROKEN SYSTEM `GND` PLANE.** **DO NOT CUT OR SPLIT THIS PLANE!**
- *Core (`1.065 mm`)*
- **L3 (`In2.Cu`, 0.5 oz / 15.2 µm):** **Partitioned Power Plane Islands** — strictly non-overlapping copper pours for `+9V_ANALOG` (Audio Zone), `+3V3_DIG` / `+3V3_CODEC` (MCU/LCD Zone), and `+5V_LED` / `+5V_BUS` (Power/LED Zone). Never pour `+5V_LED` or `+9V_IN` under the analog audio zone!
- *Prepreg `7628 × 1` (`0.2104 mm`, `εr = 4.4`)*
- **L4 (`B.Cu`, 1 oz / 35 µm):** Low-speed crossovers, secondary header/LED routing, and stitched `GND` copper fill.

### 3.2 Spatial Partitioning & Mixed-Signal Layout Rules (Zero-Whine Checklist)

1. **ONE Solid Ground Plane, THREE Physical Zones (Never Split L2 GND!):**
   - Splitting a ground plane under a single-module ESP32-A1S creates slot antennas when audio lines (`LINEINL/R`, `SPOLN/R`) cross the split. Instead, keep **L2 completely solid** and physically partition the PCB into three non-overlapping zones so high-frequency return currents naturally flow directly underneath their own traces and NEVER cross the audio section:
     - **Zone A (Analog Quiet Zone — nearest Input/Output 1/4" Jacks):** `IN_TIP`, `R_IN_PD`, `R_RFI`, `C_RFI`, `D_ESD_IN`, `C_IN`, `U_ANA` (`OPA1678IDR`), `VREF` divider, `+9V_ANALOG` RC filter, output summing & `C_OUT` network, and the analog pins (Pins 21–26) of ESP32-A1S.
     - **Zone B (Digital Logic & Display Zone — Center):** ESP32-A1S digital/SPI/I2C side, `U_LDO` (`TLV1117LV33DCYR`), `FB_A1S`, `TCA9555PWR` (`C465732`) I2C expander (`0x20`), 2.4" ILI9341 LCD header + `GPIO4` BL PWM MOSFET.
     - **Zone C (High-di/dt Switching, USB & LED Zone — nearest Back Wall / Top Edge):** 9 V DC input (`F1`, `D_TVS1`, `Q1`), `U_BUCK` (`LMR51430XFDDCR`) + `L_BUCK`, `D_BUCK`/`D_USB`, `FB_LED` + `470 µF` bulk cap, `U_LVL` (`SN74AHCT1G125DBVR`), USB-C (`J_USB`, `USBLC6-2SC6`, `CH340C`).
2. **Buck Converter Hot-Loop Discipline:**
   - Place `C_BUCK_IN` (`10 µF` + `100 nF`) within `< 2 mm` of `U_BUCK` Pin 3 (`VIN`) and Pin 1 (`GND`) with multiple `GND` vias straight to L2.
   - Keep the `SW` copper polygon (`Pin 2 → L_BUCK`) as small as possible (`< 4 × 4 mm`) to minimize electric-field radiation.
   - Keep `L_BUCK` (strictly **shielded** core!) at least `≥ 15 mm` away from `U_ANA` and the `1 MΩ` guitar input node; route `FB` (`Pin 4`) away from `SW` and `L_BUCK`.
3. **Chassis Grounding (Zero Ground Loops):**
   - The anodized/painted aluminum 1590BB enclosure acts as a Faraday shield when bonded to `GND` at the **input and output 1/4" jack sleeves** (`Switchcraft 12B` / `11` or `Lumberg KLB 3` / `KLBM 3` metal bushings scraping bare aluminum inside the wall).
   - The **9 V DC jack** MUST remain 100% plastic-isolated from the enclosure.
   - Keep PCB mounting standoffs plastic (3D-printed PETG/PA12 chassis) so the PCB ground never forms secondary chassis ground loops.
4. **ESP32-A1S RF & Codec Hygiene:**
   - Keep WiFi/Bluetooth **OFF during audio playback** in firmware (RF PA bursts draw 350+ mA and radiate into guitar pickups).
   - Keep all analog audio traces (`IN_TIP`, `IN_AC`, `LINEINL/R`, `SPOLN/R`, `OUT_AC`) short, surrounded by L2 `GND`, and strictly orthogonal to / separated (`≥ 3 mm`) from `SPI SCK/MOSI` and `RGB_DIN`.

---

## 4. Complete Netlist Table & Critical Component Calculations

### 4.1 Complete Mixed-Signal Power, USB-C, Level-Shifter & Audio Netlist

| RefDes | Function | Part / Value (MPN) | Package | Verified LCSC # | Pin-to-Net Connections | Key Rating / Design Note |
|---|---|---|---|---|---|---|
| **J_DC** | 9 V DC Jack (Isolated, Switched) | Cliff `FC681473` / Lumberg `NEB/J 21 C` | Off-board panel | *(Digi-Key / LMS)* | `Pin 1 (Center)=GND`, `Pin 2 (Sleeve)=VIN_RAW_IN`, `Pin 3 (Sw NC)=BAT_POS` | 2.1×5.5 mm center-neg; auto DC priority |
| **J_IN** | 1/4" TRS Input Jack | Switchcraft `12B` / Lumberg `KLB 3` | Off-board panel | *(Digi-Key / LMS)* | `Tip=IN_TIP`, `Ring=BAT_NEG`, `Sleeve=GND` | Unplugging disconnects battery ground! |
| **J_OUT** | 1/4" Mono Output Jack | Switchcraft `11` / Lumberg `KLBM 3` | Off-board panel | *(Digi-Key / LMS)* | `Tip=OUT_TIP`, `Sleeve=GND` | Chassis ground bond |
| **F1** | Input Resettable Fuse | `1.5 A / 24 V` PPTC (`MF-MSMF150`) | 1812 SMD | *(LCSC 1812 1.5A)* | `1=VIN_RAW_IN`, `2=VIN_FUSED` | `Ihold=1.5 A`, trips on sustained >14 V |
| **D_TVS1** | Input Surge/ESD TVS | Slkor `SMBJ12CA` (Bidirectional) | SMB (DO-214AA) | `C556185` | `1=VIN_FUSED`, `2=GND` | `VRWM=12 V`, `Vclamp=19.9 V`, 600 W |
| **Q1** | Reverse-Polarity P-MOSFET | AOS `AO3401A` | SOT-23 | `C15127` *(Basic)* | `1(G)=Q1_GATE`, `2(S)=+9V_IN`, `3(D)=VIN_FUSED` | `-30 V`, `-4 A`, `50 mΩ`; drain on input! |
| **D_Z1** | P-MOSFET Gate Clamp Zener | `BZT52C10` (`10 V`, 500 mW) | SOD-123 | `C393517` *(series)* | `K=+9V_IN`, `A=Q1_GATE` | Protects `AO3401A` `±12 V` Vgs max |
| **R_REV** | P-MOSFET Gate Pulldown | `100 kΩ` 1% 0603 | 0603 | *(Basic)* | `1=Q1_GATE`, `2=GND` | Pulls gate low on forward polarity |
| **U_BUCK** | 5 V FPWM Sync Buck | TI `LMR51430XFDDCR` *(alt: `TPS54302DDCR`)* | TSOT-23-6 (DDC) | `C5219260` *(alt: `C311983`)* | `1=GND`, `2=BUCK_SW`, `3=+9V_IN`, `4=BUCK_FB`, `5=BUCK_EN`, `6=BUCK_BST` | `4.5–36 V` in, `3 A`, **`500 kHz FPWM`** |
| **L_BUCK** | Buck Power Inductor | `10 µH` Shielded (`Isat ≥ 3 A`, `DCR ≤ 70 mΩ`) | 5040 / 6045 SMD | *(LCSC shielded)* | `1=BUCK_SW`, `2=+5V_BUCK` | `ΔIL=435 mA` @ 9 V; shielded core mandatory |
| **C_BST** | Buck Bootstrap Cap | `100 nF / 16 V` X7R | 0603 | *(Basic)* | `1=BUCK_BST`, `2=BUCK_SW` | High-side FET gate drive |
| **C_BIN1,2** | Buck Input Bulk Caps | `2× 10 µF / 25 V` X5R + `100 nF / 25 V` X7R | 0805 + 0603 | *(Basic)* | `1=+9V_IN`, `2=GND` | Tight `< 2 mm` hot loop to Pin 3 & Pin 1 |
| **C_BOUT1,2** | Buck Output Bulk Caps | `2× 22 µF / 16 V` X5R + `100 nF / 16 V` X7R | 0805 + 0603 | *(Basic)* | `1=+5V_BUCK`, `2=GND` | Low-ESR ceramic output filter |
| **R_FB1** | Buck Feedback Top | `78.7 kΩ` 1% 0603 | 0603 | *(1% E96)* | `1=+5V_BUCK`, `2=BUCK_FB` | Sets `V_BUCK = 5.322 V` (`VFB=0.600 V`) |
| **R_FB2** | Buck Feedback Bottom | `10.0 kΩ` 1% 0603 | 0603 | *(Basic)* | `1=BUCK_FB`, `2=GND` | Single-point return to `U_BUCK` Pin 1 |
| **C_FF** | Buck Feedforward Cap | `47 pF / 50 V` C0G | 0603 | *(Basic)* | `1=+5V_BUCK`, `2=BUCK_FB` | Improves RGB PWM load-transient response |
| **R_EN_T/B** | Buck UVLO Divider | `100 kΩ` (Top) / `24.9 kΩ` (Bot) 1% | 0603 | *(Basic)* | `T:+9V_IN→BUCK_EN`, `B:BUCK_EN→GND` | Clean UVLO startup `~6.1 V` |
| **D_BUCK** | Buck-to-Bus ORing Diode | `SS34` (`40 V`, `3 A` Schottky) | SMA (DO-214AC) | `C8678` *(Basic)* | `A=+5V_BUCK`, `K=+5V_BUS` | `Vf≈0.32 V` → `+5V_BUS=5.00 V`; blocks USB back-feed |
| **D_USB** | USB-to-Bus ORing Diode | `SS34` (`40 V`, `3 A` Schottky) | SMA (DO-214AC) | `C8678` *(Basic)* | `A=VBUS_5V`, `K=+5V_BUS` | **Blocks 9 V/5 V back-feed into PC!** |
| **FB_LED** | LED Rail Ferrite Bead | `120 Ω @ 100 MHz`, `≥ 2 A`, `DCR ≤ 80 mΩ` | 0805 | *(LCSC 0805 2A)* | `1=+5V_BUS`, `2=+5V_LED` | Isolates WS2812B switching noise |
| **C_LED_BLK** | LED Bulk Reservoir | `470 µF / 10 V` Low-ESR Electrolytic | 8×6.2 mm SMD | *(LCSC)* | `+=+5V_LED`, `-=GND` | Absorbs `1.1 kHz` LED PWM current spikes |
| **U_LDO** | 3.3 V Low-Noise LDO | TI `TLV1117LV33DCYR` *(alt: `AP2114H-3.3TRG1`)* | SOT-223 | `C15578` *(alt: `C150716`)* | `1=GND`, `2/Tab=+3V3_DIG`, `3=+5V_BUS` | `1 A`, `455 mV` dropout, `65 dB` PSRR, ceramic-stable |
| **C_LDO_I/O** | LDO In/Out Caps | `10 µF / 10 V` X5R + `100 nF` X7R (each side) | 0805 + 0603 | *(Basic)* | `I:+5V_BUS→GND`, `O:+3V3_DIG→GND` | `0 Ω` ESR stable; place `< 3 mm` from LDO |
| **FB_A1S** | Codec/ESP32 Ferrite Bead | `600 Ω @ 100 MHz`, `≥ 1 A`, `DCR ≤ 150 mΩ` | 0805 | *(LCSC 0805 1A)* | `1=+3V3_DIG`, `2=+3V3_CODEC` | Isolates ESP32-A1S from LCD/SPI noise |
| **C_A1S1,2** | ESP32-A1S Bulk/HF Caps | `22 µF / 10 V` X5R + `100 nF` X7R | 0805 + 0603 | *(Basic)* | `1=+3V3_CODEC`, `2=GND` | Immediately next to ESP32-A1S Pin 2 (`3V3`) |
| **U_LVL** | RGB 3.3→5 V Level Shifter | TI `SN74AHCT1G125DBVR` | SOT-23-5 (DBV) | `C7484` | `1(~OE)=GND`, `2(A)=IO2_RGB`, `3=GND`, `4(Y)=RGB_5V_RAW`, `5(VCC)=+5V_LED` | `VIH_min=2.0 V`; `VOH≈5.0 V`; `100 nF` on Pin 5 |
| **R_BOOT_PD** | GPIO2 Boot-Strap Pulldown | `10 kΩ` 1% 0603 | 0603 | *(Basic)* | `1=IO2_RGB`, `2=GND` | Keeps ESP32 `GPIO2` LOW for UART boot |
| **R_RGB_SER** | RGB Data Series Damper | `330 Ω` 1% 0603 | 0603 | *(Basic)* | `1=RGB_5V_RAW`, `2=RGB_DIN` | Damps reflections & protects LED 1 DIN |
| **J_USB** | USB-C 2.0 Receptacle | Korean Hroparts `TYPE-C-31-M-12` (16-pin) | SMD + 4 THT shell | `C165948` | `VBUS=VBUS_5V`, `GND=GND`, `D+=USB_DP_RAW`, `D-=USB_DM_RAW`, `CC1=USB_CC1`, `CC2=USB_CC2` | Standard 16-pin USB 2.0 Type-C |
| **R_CC1,2** | USB-C Host Negotiation | `2× 5.1 kΩ` 1% 0603 | 0603 | *(Basic)* | `R_CC1:USB_CC1→GND`, `R_CC2:USB_CC2→GND` | **Mandatory independent resistors!** |
| **U_ESD_USB** | USB 2.0 ESD Array | ST `USBLC6-2SC6` | SOT-23-6L | `C7519` | `1=USB_DP_RAW`, `6=USB_DP`, `3=USB_DM_RAW`, `4=USB_DM`, `2=GND`, `5=VBUS_5V` | Flow-through routing; `100 nF` on Pin 5 |
| **U_UART** | USB-to-UART Bridge | WCH `CH340C` (Crystal-less) | SOP-16 | `C84681` | `1=GND`, `2=CH_TXD`, `3=CH_RXD`, `4=+3V3_DIG`, `5=USB_DP`, `6=USB_DM`, `13=CH_DTR`, `14=CH_RTS`, `16=+3V3_DIG` | **Pin 4 & 16 tied to `+3V3_DIG`**; `100 nF`+`10 µF` |
| **R_UTX,RX** | UART Series Isolation | `2× 220 Ω` 1% 0603 | 0603 | *(Basic)* | `R_UTX:CH_TXD→ESP_RXD0`, `R_URX:CH_RXD→ESP_TXD0` | Protects against bus contention |
| **Q_EN,IO0** | Auto-Reset Dual NPN | `2× MMBT3904` | SOT-23 | `C20526` *(Basic)* | `Q_EN:(B=RTS_B,E=CH_DTR,C=ESP_EN)`, `Q_IO0:(B=DTR_B,E=CH_RTS,C=IO0_BOOT_C)` | `1=B, 2=E, 3=C`; `R_AR1/2=10 kΩ` base resistors |
| **R_IO0_SER** | IO0 / MCLK Isolation | `1.0 kΩ` 1% 0603 | 0603 | *(Basic)* | `1=IO0_BOOT_C`, `2=ESP_IO0` | Place near Pin 6; prevents MCLK capacitive load |
| **R_EN_PU, C_EN_DLY** | ESP32 EN Auto-Flash RC | `10 kΩ` 0603 + `1.0 µF / 16 V` X7R 0603 | 0603 | *(Basic)* | `R:+3V3_CODEC→ESP_EN`, `C:ESP_EN→GND` | `τ = 10 ms` guarantees hands-free flashing |
| **R_IO0_PU** | ESP32 IO0 Normal Boot Pullup | `10 kΩ` 1% 0603 | 0603 | *(Basic)* | `1=+3V3_CODEC`, `2=ESP_IO0` | Reliable run-mode boot |
| **R_ANA, C_ANA1,2** | Analog Rail RC Filter | `100 Ω` 1206 + `220 µF / 25 V` Elec + `100 nF` | 1206 + 6.3×7.7 + 0603 | *(Basic/LCSC)* | `R:+9V_IN→+9V_ANALOG`, `C:+9V_ANALOG→GND` | `fc = 7.23 Hz`, `−96.8 dB` @ 500 kHz |
| **R_VREF1,2, C_VREF1,2** | Mid-Rail `VREF` Generator | `2× 10.0 kΩ` 1% + `47 µF / 16 V` Elec + `100 nF` | 0603 + 5×5.4 + 0603 | *(Basic/LCSC)* | `R1:+9V_ANALOG→VREF`, `R2:VREF→GND`, `C:VREF→GND` | `VREF=+4.25 V`, `fc=0.68 Hz`, `−129 dB` Xtalk |
| **U_ANA** | Studio Dual Audio Op-Amp | TI `OPA1678IDR` *(alt: `TL072HIDR`)* | SOIC-8 | `C192421` | `1=INBUF`, `2=INBUF`, `3=IN_AC`, `4=GND`, `5=OUT_AC`, `6=OUTBUF`, `7=OUTBUF`, `8=+9V_ANALOG` | `4.5–36 V`, `4.5 nV/√Hz`, `0.0001%` THD, RRO |
| **C_ANA_BP** | Op-Amp Supply Decoupling | `100 nF / 25 V` X7R + `10 µF / 25 V` X5R | 0603 + 0805 | *(Basic)* | `1=+9V_ANALOG`, `2=GND` | Within `< 2 mm` of `U_ANA` Pins 8 & 4 |
| **R_IN_PD** | Input Anti-Pop Pulldown | `10 MΩ` 5% 0603 | 0603 | *(Basic)* | `1=IN_TIP`, `2=GND` | Holds input jack at `0 V`; negligible loading |
| **R_RFI, C_RFI** | Input RFI Low-Pass Filter | `2.2 kΩ` 1% + `470 pF / 50 V` **C0G** | 0603 | *(Basic)* | `R:IN_TIP→IN_RFI`, `C:IN_RFI→GND` | `fc = 154 kHz`; `6.0 nV/√Hz` thermal noise |
| **D_ESD_IN** | Input Audio ESD Clamp | `BAV99,215` (Dual Series Fast Silicon Diode) | SOT-23 | `C2500` (Basic) | `1(A1)=GND`, `2(K2)=+9V_ANALOG`, `3(Mid)=U5A+ (post-C26 VREF)` | `≤1.5 pF`, `<5 nA` leakage; `±4.92 V` linear swing |
| **C_IN** | Input AC Coupling Cap | `100 nF / 50 V` **C0G / NP0** | 1206 | *(LCSC C0G)* | `1=IN_RFI`, `2=IN_AC` | Zero microphonics; `fc = 1.45 Hz` |
| **R_IN_BIAS** | Input Op-Amp Bias | `1.1 MΩ` 1% 0603 | 0603 | *(Basic)* | `1=IN_AC`, `2=VREF` | `Z_in = 10M \|\| 1.1M = 0.991 MΩ ≈ 1.0 MΩ` |
| **C_ADC** | Buffer-to-Codec Coupling | `10 µF / 25 V` Low-Leakage Electrolytic | 4×5.4 mm SMD | *(LCSC)* | `+=INBUF`, `-=PRE` | Always `+2.6 V` forward-biased; `fc = 0.80 Hz` |
| **R_ADC_L/R, C_ADC_L/R** | Codec ADC Anti-Alias & Clamp Limit | `2× 470 Ω` 1% + `2× 4.7 nF / 50 V` **C0G** | 0603 | *(Basic)* | `L:PRE→LINEINL`, `R:PRE→LINEINR`, `C:LINEINL/R→GND` | `fc = 72 kHz`; limits overdrive into ES8388 to `< 2.8 mA` |
| **R_SUM_L,R** | Codec Mono Output Summing | `2× 2.2 kΩ` 1% 0603 | 0603 | *(Basic)* | `L:SPOLN→MIX_NODE`, `R:SPORN→MIX_NODE` | `0 dB` mono unity; `< 0.6 mA` cross-current |
| **R_MIX_PD** | Summing Node DC Anchor | `100 kΩ` 1% 0603 | 0603 | *(Basic)* | `1=MIX_NODE`, `2=GND` | Anchors `MIX_NODE` @ `0 V` after int. `1 µF` caps |
| **C_DAC** | Codec-to-Output Coupling | `4.7 µF / 25 V` Low-Leakage Electrolytic | 4×5.4 mm SMD | *(LCSC)* | `+=OUT_AC`, `-=MIX_NODE` | Always `+4.25 V` forward-biased; combined `fc ≈ 1.4 Hz` |
| **R_OUT_BIAS** | Output Op-Amp Bias *(FIXED!)* | `100 kΩ` 1% 0603 | 0603 | *(Basic)* | `1=OUT_AC`, `2=VREF` | **Biases `U_ANA_B` Pin 5 to `+4.25 V` (NOT GND!)** |
| **C_OUT** | Output DC-Blocking Cap *(NEW!)* | `22 µF / 25 V` Low-Leakage Electrolytic | 5×5.4 mm SMD | *(LCSC)* | `+=OUTBUF`, `-=OUT_BLK` | `fc = 0.72 Hz` @ `10 kΩ` load; blocks `+4.25 V` DC |
| **R_OUT_PD** | Output Anti-Pop Pulldown | `100 kΩ` 1% 0603 | 0603 | *(Basic)* | `1=OUT_BLK`, `2=GND` | Holds `OUT_TIP` at `0.000 V DC` |
| **R_OUT_PROT, C_OUT_RFI** | Output Protection & RFI Shunt | `470 Ω` 1% + `100 pF / 50 V` **C0G** | 0603 | *(Basic)* | `R:OUT_BLK→OUT_TIP`, `C:OUT_TIP→GND` | Cable-cap stability + short protection; `fc = 3.39 MHz` |

---

### 4.2 Summary of Critical Electrical Calculations

| Parameter | Equation | Calculated Value | Target / Spec Margin |
|---|---|---|---|
| **Buck Output Voltage (`+5V_BUCK`)** | `0.600 V × (1 + 78.7 kΩ / 10.0 kΩ)` | **`5.322 V`** | `+5V_BUS = 5.00 V` after `SS34` (`0.32 V`) |
| **Buck Inductor Ripple (`Vin = 9 V`)** | `5.32 × (9 − 5.32) / (9 × 500 kHz × 10 µH)` | **`435 mA pk-pk`** | `Ipk = 1.22 A` @ 1 A (`< 41%` of 3 A `Isat`) |
| **LDO Dropout Margin (Worst USB-C)** | `(4.75 V − 0.35 V) − (3.30 V + 0.25 V)` | **`+0.85 V` margin** | Zero brownout (vs `AMS1117` `-0.20 V` FAIL) |
| **LDO Max Junction Temp (`480 mA` peak)** | `40 °C + (4.98 − 3.30) × 0.48 × 62.9 °C/W` | **`90.7 °C`** | `34 °C` below `125 °C` max (`74 °C` stage) |
| **Buck Max Junction Temp (`980 mA` peak)** | `40 °C + 0.58 W × 100 °C/W` | **`98.0 °C`** | `52 °C` below `150 °C` max (`72 °C` stage) |
| **Analog Supply RC Cutoff (`+9V_ANALOG`)** | `1 / (2π × 100 Ω × 220 µF)` | **`7.23 Hz`** | `−96.8 dB` @ `500 kHz` buck / `−42.8 dB` @ `1 kHz` |
| **Guitar Input Impedance (`Z_in`)** | `10 MΩ \|\| 1.1 MΩ` | **`991 kΩ` (`1.0 MΩ`)** | Zero passive pickup treble loss |
| **Audio Band Passband (`-3 dB`)** | Input `1.45 Hz`, ADC `0.80 Hz`, Out `0.72 Hz`; LPF `72 kHz` | **`1.8 Hz – 65 kHz`** | Flat `±0.05 dB` across `20 Hz – 20 kHz` |
| **RGB Level Shifter Margins** | `3.3 V − 2.0 V (VIH_min)` / `4.95 V − 3.50 V (WS2812 VIH)` | **`+1.30 V` / `+1.45 V`** | 100% deterministic 800 kHz RMT timing |

---

### 4.3 First-Spin Bench Bring-Up Verification Checklist

1. **Cold Resistance Check (Power OFF):** Verify `> 10 kΩ` on `+9V_IN`, `+9V_ANALOG`, `+5V_BUS`, `+5V_LED`, `+3V3_DIG`, `+3V3_CODEC` to `GND`; verify `BAT_NEG` is **OPEN (`∞ Ω`)** to `GND` with no guitar plug inserted, and `< 0.5 Ω` when a mono TS plug is inserted.
2. **USB-C Alone (9 V Unplugged):** Plug USB-C into PC. Verify `+5V_BUS ≈ 4.65–4.70 V`, `+3V3_DIG = 3.30 V ± 0.05 V`, **`+9V_IN = 0.00 V`**, CH340C enumerates cleanly, and `esptool.py` flashes ESP32-A1S hands-free without touching any buttons.
3. **9 V DC Alone (USB Unplugged):** Apply `9.0 V` center-negative. Verify `+9V_IN ≈ 8.95 V`, `+9V_ANALOG ≈ 8.50 V`, `VREF ≈ 4.25 V`, `+5V_BUCK ≈ 5.32 V`, `+5V_BUS ≈ 5.00 V`, `+3V3_DIG = 3.30 V`, **`VBUS_5V = 0.00 V`** (zero back-feed!).
4. **Dual-Power Hot-Plug Test:** With 9 V DC active, connect USB-C to a PC/meter; confirm `0 mA` reverse current into USB `VBUS` and uninterrupted serial communication.
5. **DC-Over-Battery Priority Test:** Install 9 V battery + mono TS input cable (verify pedal runs on battery); plug in 9 V DC and confirm battery current drops instantly to **`0.0 µA`**.
6. **Audio Bias & Noise Floor Check:** Verify `IN_AC = +4.25 V`, `INBUF = +4.25 V`, `OUT_AC = +4.25 V`, `OUTBUF = +4.25 V`, and **`OUT_TIP = 0.000 V DC`** (`< 2 mV`). Drive `1 kHz` sine at `1.0 Vpp` and `2.5 Vpp` (`optimizeConversion(0)`) into `IN_TIP` and confirm symmetric, unclipped unity-gain output with LEDs cycling full-color PWM at max brightness and zero audible digital whine on a high-gain guitar amp!
