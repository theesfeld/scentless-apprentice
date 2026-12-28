# Scentless Apprentice — Schematic & Netlist Engineering Specification

**Status:** Locked & ERC-Verified (**0 Errors, 0 Warnings**, 11/11 Domain Invariant Checks Pass)  
**Target Toolchain:** KiCad `7.0.11` (`kicad-cli` native netlist, SVG, and PDF verified)  
**Synchronized Against:**
- `docs/BLACKSTOMP_PIN_CONTRACT.md` (38-pin ESP32-A1S V2.3 ES8388 hardware contract)
- `docs/ANALOG_POWER_ARCHITECTURE.md` (power rails, protection, studio `OPA2192IDR` analog front-end & fixed VREF-biased output stage)
- `docs/PARTS_RESEARCH.md` & `docs/RGB_OPTICS_SPEC.md` (verified LCSC C-numbers & 21-LED optical chain)
- `CAD/pcb_mechanical_interface.json` (locked 1590BB board outlines, 5-encoder / 20-LED / `ER-TFT024-3` `J_FPC` positions, `LED_ACT` Main-board placement, height caps)
- `firmware/include/board_config.h` (PlatformIO firmware pinout, `TCA9555 @ 0x20` 15 active bits, 21-LED GRB order, HSPI `ER-TFT024-3` LCD + **2 kHz** active-HIGH `GPIO4` BL PWM)

---

## 1. Two-Board System Electrical Architecture

The pedal electronics partition cleanly into two compact PCBs designed for **100% single-sided `F.Cu` JLCPCB Economic PCBA** on BOTH boards and 5-second unobstructed 9 V battery access:

| Board | KiCad Files | Stackup & BBox | Components | Nets | ERC Result |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Board 1 — Main Audio / DSP / Power / USB-C** | `FAB/PCB/main/scentless-apprentice-main.{kicad_sch,kicad_pro,net,svg,pdf}` | 4-Layer `JLC04161H-7628`, `1.60 mm`, `81.0 × 82.5 mm` (w/ `60 × 32.5 mm` battery cutout) | **106** (**102** Economic Top PCBA + **4** DNP: `U6, J1, J3, J7`) | **91** (68 active + 23 intentional NC) | **0 Errors, 0 Warnings** (`FAB/PCB/main/erc.rpt`) |
| **Board 2 — Unified Front-Panel UI / 5-Enc / 20-LED / LCD FPC** | `FAB/PCB/ui/scentless-apprentice-ui.{kicad_sch,kicad_pro,net,svg,pdf}` | 2-Layer FR-4, `1.60 mm`, `82.0 × 69.5 mm` (matte black mask + white silkscreen LED rings, 100% single-sided `F.Cu` SMT!) | **82** (**75** Economic Top SMT PCBA + **7** DNP TH) | **60** (53 active + 7 intentional NC) | **0 Errors, 0 Warnings** (`FAB/PCB/ui/erc.rpt`) |

### Visual Schematic Exports
- Main PCB high-res PNG: `FAB/RENDERS/schematic-main.png` (A2 sheet, 6 functional blocks)
- Unified UI PCB high-res PNG: `FAB/RENDERS/schematic-ui.png` (A2 sheet, 4 functional blocks)
- Reproducible generator & verifier: `scripts/build_schematics.py` & `scripts/verify_schematics_erc.py`

---

## 2. Circuit Design & Quantitative Verification

### 2.1 Power Input, Protection & Mechanical DC Priority (Main Block 1)
- **Switched DC / 9 V Battery Auto-Priority (`J1` / `J_PWR` + `J3` / `J_IN`):**
  - `J1.1 (DC_POS)` takes the Center-Negative DC jack outer sleeve (`+9 V`, `Same Sky PJ-011A` Pin 3) straight into `F1`.
  - `J1.2 (DC_SW_NC)` bridges directly on the PCB to `J1.4 (BAT_POS_IN)` (`BAT_SW_POS` net) so inserting a 9 V wall-wart plug mechanically opens the battery `+` path at the DC jack (zero diode drop on battery!).
  - `J1.5 (BAT_NEG_IN)` routes exclusively to `J3.2 (J_IN Ring)` on isolated net `BAT_NEG` (**NEVER connected to `GND` on PCB**). Inserting a mono 1/4" TS guitar plug shorts Ring to Sleeve (`GND`) inside the TRS input jack, enabling battery power with **0 µA shelf drain** when unplugged.
- **Fault & Polarity Protection:**
  - `F1` (`MF-MSMF150/24X-2`, `1.5 A / 24 V` 1812 PPTC) -> `D1` (`SMBJ12CA`, 12 V bidirectional SMB TVS) -> `Q1` (`AO3401A` P-MOSFET, `R_DS(on) ≈ 50 mΩ`, `< 25 mV` drop @ 500 mA) with `D2` (`BZT52C10` 10 V Zener) + `R1` (`100 kΩ`) clamping `|V_GS| ≤ 10 V` against 18 V center-positive mistakes.
- **Ultra-Quiet Analog Rails (`+9V_ANALOG` & `VREF`):**
  - `R2` (`100 Ω 1206 0.25 W`) + `C1` (`220 µF 25 V`, `C4747974`) + `C2` (`100 nF`): `f_c = 1 / (2π · 100 · 220µ) = 7.23 Hz` (**−96.8 dB** rejection at the 500 kHz buck switching frequency). Static drop at `I_Q(OPA2192) ≈ 2.0 mA` is `~0.25 V`, yielding `+9V_ANALOG ≈ +8.7 V`.
  - `R3 / R4` (`10 kΩ 1%` / `10 kΩ 1%`) + `C3` (`47 µF 16 V`, `C47023106`) + `C4` (`100 nF`): `VREF ≈ +4.35 V`, `R_th = 5 kΩ`, `f_c = 0.68 Hz` (**−129 dB** power-rail ripple rejection).

### 2.2 5 V FPWM Buck, USB-C Dual-Schottky ORing & 3.3 V LDO (Main Block 2)
- **500 kHz Forced-PWM Buck (`U1` = `LMR51430XFDDCR`, `C5219260`):**
  - Pin-to-pin drop-in compatible with `TPS54302DDCR` (`C311983`). Forced-PWM (`XF` suffix) eliminates audible PFM burst whistle at light loads.
  - UVLO divider: `R5 = 100 kΩ` / `R6 = 24.0 kΩ 1%` (`C23352` Basic) -> enables cleanly above `V_IN ≈ 6.35 V` (`UVLO_FALL = 5.68 V`), cleanly shutting down on a dead 9 V battery above buck dropout.
  - Feedback divider: `R7 = 78.7 kΩ 1%` / `R8 = 10 kΩ 1%` (`C9 = 47 pF` C0G feed-forward) -> `V_OUT = 0.6 V × (1 + 78.7/10) = 5.32 V` (delivers `~4.98 V` on `+5V_BUS` after `D3` SS34 drop!).
  - Shielded inductor `L1 = 10 µH` (`SWPA6045S100MT`, `C79272`, `I_sat = 3.0 A`), `C8 = 100 nF` bootstrap, `2× 10 µF 25 V` input + `2× 22 µF 25 V` output MLCCs.
- **Safe USB-C / 9 V ORing:** `D3` (`SS34` from `+5V_BUCK`) + `D4` (`SS34` from `VBUS_5V`) OR into `+5V_BUS`. Zero back-feeding into either a laptop USB port or the 9 V rail.
- **LED Power Isolation (`+5V_LED`):** `FB1` (`BLM21PG121SN1D`, `120 Ω @ 100 MHz`, `3 A`) + `C13` (`470 µF 10 V`, `6.3×7.7 mm`) + `C14` (`100 nF`).
- **3.3 V Digital & Codec Rails (`+3V3_DIG` & `+3V3_CODEC`):**
  - `U2` (`TLV1117LV33DCYR`, `1 A` SOT-223, `C15578`) -> `+3V3_DIG` (`10 µF + 100 nF` input & output).
  - `FB2` (`BLM21SP601SH1D`, `600 Ω @ 100 MHz`, `1.5 A`) + `C19` (`22 µF`) + `C20` (`100 nF`) -> isolated `+3V3_CODEC` feeding `U6` (`ESP32-A1S` Pin 2) and `EN`/`IO0` pull-ups.

### 2.3 USB-C Programming, ESD & Auto-Flash Reset (Main Block 3)
- `J2` (`TYPE-C-31-M-12`, `C165948`) with **two strictly independent** `5.1 kΩ 1%` pulldowns (`R9` on `CC1`, `R10` on `CC2`) — works with all USB-C-to-C PD cables.
- `U3` (`USBLC6-2SC6`, `C7519`) low-capacitance ESD protection right behind `J2` (`D+`, `D-`, `VBUS_5V`).
- `U4` (`CH340C`, `C84681`, internal crystal) operated in **3.3 V external supply mode** per WCH CH340DS1 §5.1: Pin 4 (`V3`) and Pin 16 (`VCC`) tie directly together to `+3V3_DIG` (zero 5 V leakage into ESP32 UART!).
- `R11`, `R12` (`220 Ω`) series isolation on `TXD`/`RXD`.
- Dual-NPN auto-flash circuit (`Q2` = `Q_EN`, `Q3` = `Q_IO0`, `MMBT3904` + `R13/R15 = 10 kΩ`), `R14 = 10 kΩ` + `C24 = 1 µF` RC delay on `ESP_EN`, and **mandatory `R16 = 470 Ω` (`C23179` Basic) MCLK isolation resistor** between `Q3` collector and `U6` Pin 6 (`ESP_IO0`) so `Q3` collector capacitance cannot load the `33.87 MHz` ES8388 `MCLK` while doubling auto-flash `V_IL` margin!

### 2.4 Studio-Grade Analog Guitar Front-End & Fixed Output Stage (Main Block 4)
- **Input Buffer (`U5A`, `OPA2192IDR`, `5.5 nV/√Hz`, true RRI+RRO, `C110074`):**
  - `R18` (`10 MΩ` anti-pop) || `R20` (`1.0 MΩ 1%` Basic `C22935` to `VREF`) -> **`Z_in = 909 kΩ`** (vintage-correct passive guitar pickup loading!).
  - `R19` (`2.2 kΩ`) + `C25` (`470 pF` C0G) RFI low-pass (`f_c = 154 kHz`) -> `C26` (`100 nF 50 V` **C0G 1206** `C97946`, zero microphonics / zero distortion, `f_HP = 1.59 Hz`).
  - `D5` (`BAV99`, Nexperia `BAV99,215`, LCSC `C2500` JLCPCB Basic, `I_R < 5 nA`, `C_j ≤ 1.5 pF`) ESD clamp **after `C26`** on the `VREF`-biased `U5A+` node (`Pin 1 A -> GND`, `Pin 2 K -> +9V_ANALOG`, `Pin 3 COM -> U5.3/R20.1/C26.2`), providing **`±4.92 V` (`9.84 Vpp`) linear headroom** with zero negative-swing clipping (`0.00084%` THD, `116.3 dB` E2E SNR in ngspice).
  - Unity buffer `U5A` -> `C27` (`10 µF 25 V`, `+` on `INBUF`, `-` on `PRE` @ `+1.65 V` ES8388 mid-rail) -> dual matched ADC anti-alias & current-limit filters `R21/R22` (`470 Ω`) + `C28/C29` (`4.7 nF` C0G `C85980`, `f_c = 72.05 kHz`) -> `LINEINL` (`U6.22`) & `LINEINR` (`U6.21`).
- **Fixed VREF-Biased Output Stage (`U5B`, `OPA2192IDR`):**
  - **CRITICAL FIX vs. legacy Blackstomp:** `SPOLN` (`U6.26`) & `SPORN` (`U6.24`) sum cleanly via `R23/R24` (`2.2 kΩ 1%`) with `R25` (`100 kΩ`) to `GND` (anchoring `MIX_NODE` @ `0 V` after ESP32-A1S internal `1 µF` output caps) -> `C30` (`4.7 µF 25 V`, `-` on `MIX_NODE`, `+` on `OUT_AC`) -> **`R26` (`100 kΩ`) biased to `VREF`, NEVER `GND`!**
  - `U5B` unity buffer (`OUTBUF` @ `VREF` DC with full `±4.2 V` symmetric swing!) -> **`C31` (`22 µF 25 V` `C47023110`, `+` on `OUTBUF`, `-` on `OUT_BLK`) DC-blocking cap** -> `R27` (`100 kΩ` anti-pop to `GND`, `OUT_TIP = 0.000 V DC`) -> `R28` (`470 Ω` cable-capacitance stability + short-circuit protection) + `C32` (`100 pF` C0G RFI) -> `J7.1 (OUT_TIP)`.

### 2.5 ESP32-A1S Contract, 21-LED RGB Chain, `ER-TFT024-3` FPC & Unified UI Board (Main Blocks 5–6 + UI Blocks 1–4)
- **Strict Boot/Codec Safety:** `U6.8 (GPIO12/MTDI)` = **NC**; `U6.29 (GPIO5/I2S_BCK)` = **NC**; `U6.10 (GPIO15/LCD_CS)` has `R38 = 10 kΩ` pull-up to `+3V3_DIG`; `U6.11 (GPIO2/RGB)` has `R29 = 10 kΩ` pull-down to `GND`.
- **Two-Stage LCD Backlight Control (`Main Q4/Q5` -> `UI Q1` `AO3400A`):**
  - On Main PCB: `GPIO4 (LCD_BL_CTRL)` has `R31 = 10 kΩ` pull-down (dark at boot, zero white flash!), driving `Q4` (`MMBT3904`) + `Q5` (`AO3401A`) with fast **`R33/R34 = 2.2 kΩ` (`C4190`)** gate pull-up / output pull-down to output crisp non-inverted `0–3.3 V` **`2 kHz`** PWM (`board_config.h`, clean edges with high MOSFET linearity) on `J4.8 (LCD_BL_OUT)` -> `UI J2.8`.
  - On Unified UI PCB: `LCD_BL_OUT` (with `R21 = 100 kΩ` pulldown) drives `Q1` (`AO3400A`, `C20917` low-side N-MOSFET) sinking all four `ER-TFT024-3` backlight cathode strings (`J3` Pins 2–5) through individual `100 Ω` 0603 ballast resistors (`R17..R20`, `C22775`) from `J3` Pin 1 (`LEDA = +5V_LED`): `(5.0 - 3.2) / 100 = 18 mA/ch` (`72 mA` total, `32.4 mW` per resistor).
- **Direct 50-Pin `ER-TFT024-3` 4-Wire SPI Mode II ZIF (`UI J3` / `J_FPC`, `Hirose FH12-50S-0.5SH(55)`, `C202116`):**
  - `IM0 (Pin 6) = GND`; `IM1..IM3 (Pins 7–9) = +3V3_DIG`; `RD (Pin 35) = +3V3_DIG`; `VSYNC..DE (Pins 11–14)` & `DB17..DB0 (Pins 15–32) = GND`; `SDO (Pin 33)`, `TE (Pin 39)`, `XR/YD/XL/YU (Pins 44–47)` = `NC`; `SDI (34) = LCD_MOSI`, `WR/DC (36) = LCD_DC`, `SCL (37) = LCD_SCK`, `CSX (38) = LCD_CS`, `RESET (10) = LCD_RST`; `VDDI/VCI (40–42) = +3V3_DIG` with local `C29 (10 µF 0805)` + `C30, C31 (2× 100 nF 0603)`.
  - Mounted on `F.Cu` at `rot = +90°` (cable mouth facing `+X_kb` / `+Z_cad` RIGHT toward the `+41.28 mm` glass edge) with `ER-TFT024-3` Pin 1 (`LEDA`) at `Y_kb = 35.75 mm` (Heel-Top) and Pin 50 (`GND`) at `Y_kb = 60.25 mm` (Toe-Bottom) for the 180°-folded FPC.
- **Cross-Board Unified 21-LED 5 V RGB Chain (`LED[0..20]`):**
  - `GPIO2` -> `U7` (`SN74AHCT1G125DBVR`, `5 V` CMOS level shifter, `C7484`) -> `R30` (`330 Ω`) -> **Main PCB `D6` (`LED_ACT`, `SK6812-B`, Index `[0]`, `C5380881`, Economic OK)** dead-coaxial under the `Bivar PLP5-2-750` light pipe at `KiCad (40.50, 79.00)` -> `D6.DOUT` (`RGB_DATA_5V_CHAIN`) -> `J5.8 (J_UI)` -> `UI J1.8 (J_MAIN)` -> **Unified UI PCB `D1..D4` (`SW5` MAIN `[1..4]`) -> `D5..D8` (`SW1` P1 `[5..8]`) -> `D9..D12` (`SW2` P2 `[9..12]`) -> `D13..D16` (`SW3` P3 `[13..16]`) -> `D17..D20` (`SW4` P4 `[17..20]`, `D20.DOUT = NC`)**.
  - Verified official `SK6812-EC20` & `SK6812-B` pinout: `1=VDD`, `2=DOUT`, `3=GND/VSS (corner notch!)`, `4=DIN`.
- **Unified UI Expander & 5 Push-Encoders:**
  - `U1` (`TCA9555PWR`, `C465732`, `A0=A1=A2=GND` -> 7-bit I2C address `0x20`; zero conflict with ES8388 @ `0x10`).
  - Exact 15 active encoder bits locked to firmware (`NUM_ENCODERS = 5`): `P0.0..P0.2` = `ENC0` (`SW5` MAIN), `P0.3..P0.5` = `ENC1` (`SW1` P1), `P0.6..P0.7, P1.0` = `ENC2` (`SW2` P2), `P1.1..P1.3` = `ENC3` (`SW3` P3), `P1.4..P1.6` = `ENC4` (`SW4` P4); spare `P1.7` (Pin 20) tied to `GND` via `R1 (10 kΩ)`.
  - All 15 active encoder signals have hardware RC debounce (`10 kΩ` pull-up `R2..R16` to `+3V3_DIG` + `10 nF` cap `C4..C18` `C57112` Basic to `GND`).

---

## 3. Verified Production BOM — Board 1 (Main PCB: 106 Parts, 102 Economic Top PCBA + 4 DNP)

| References (Function) | Qty | Value | MPN | LCSC # | KiCad Footprint | Pop |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| U1 (U_BUCK) | 1 | `LMR51430XFDDCR` | `LMR51430XFDDCR` | `C5219260` | `Package_TO_SOT_SMD:TSOT-23-6` | SMT |
| U2 (U_LDO) | 1 | `TLV1117LV33DCYR` | `TLV1117LV33DCYR` | `C15578` | `Package_TO_SOT_SMD:SOT-223-3_TabPin2` | SMT |
| U3 (U_ESD_USB) | 1 | `USBLC6-2SC6` | `USBLC6-2SC6` | `C7519` | `Package_TO_SOT_SMD:SOT-23-6` | SMT |
| U4 (U_UART) | 1 | `CH340C` | `CH340C` | `C84681` | `Package_SO:SOIC-16_3.9x9.9mm_P1.27mm` | SMT |
| U5 (U_ANA) | 1 | `OPA2192IDR` | `OPA2192IDR` | `C110074` | `Package_SO:SOIC-8_3.9x4.9mm_P1.27mm` | SMT |
| U6 (U_MCU) | 1 | `ESP32-A1S_V2.3_ES8388` | `ESP32-A1S-V2.3-ES8388` | `DNP (External ES8388 V2.3)` | `Scentless:ESP32-A1S_SMD38` | **DNP** |
| U7 (U_LVL) | 1 | `SN74AHCT1G125DBVR` | `SN74AHCT1G125DBVR` | `C7484` | `Package_TO_SOT_SMD:SOT-23-5` | SMT |
| Q1 (Q1_REVPOL), Q5 (Q_BL_P) | 2 | `AO3401A` | `AO3401A` | `C15127` | `Package_TO_SOT_SMD:SOT-23` | SMT |
| Q2 (Q_EN), Q3 (Q_IO0), Q4 (Q_BL_N) | 3 | `MMBT3904` | `MMBT3904` | `C20526` | `Package_TO_SOT_SMD:SOT-23` | SMT |
| D1 (D_TVS1) | 1 | `SMBJ12CA` | `SMBJ12CA` | `C556185` | `Diode_SMD:D_SMB` | SMT |
| D2 (D_Z1) | 1 | `BZT52C10 (10V)` | `BZT52C10` | `C2103` | `Diode_SMD:D_SOD-123` | SMT |
| D3 (D_BUCK), D4 (D_USB) | 2 | `SS34` | `SS34` | `C8678` | `Diode_SMD:D_SMA` | SMT |
| D5 (D_ESD_IN) | 1 | `BAV99` | `BAV99,215` | `C2500` | `Package_TO_SOT_SMD:SOT-23` | SMT |
| D6 (LED_ACT) | 1 | `SK6812-B [0]` | `SK6812-B` | `C5380881` | `LED_SMD:LED_WS2812B_PLCC4_5.0x5.0mm_P3.2mm` | SMT |
| F1 (F1_PPTC) | 1 | `1.5A/24V PPTC` | `MF-MSMF150/24X-2` | `C78695` | `Fuse:Fuse_1812_4532Metric` | SMT |
| L1 (L_BUCK) | 1 | `10uH 3A Shielded` | `SWPA6045S100MT` | `C79272` | `Inductor_SMD:L_Sunlord_SWPA6045S` | SMT |
| FB1 (FB_LED) | 1 | `120R@100MHz 3A` | `BLM21PG121SN1D` | `C79382` | `Inductor_SMD:L_0805_2012Metric` | SMT |
| FB2 (FB_A1S) | 1 | `600R@100MHz 1.5A` | `BLM21SP601SH1D` | `C2661836` | `Inductor_SMD:L_0805_2012Metric` | SMT |
| J1 (J_PWR) | 1 | `9V_DC_BAT_HDR` | `S5B-XH-A` | `DNP (DK 455-S5B-XH-A-ND)` | `Connector_JST:JST_XH_S5B-XH-A_1x05_P2.50mm_Horizontal` | **DNP** |
| J2 (J_USB) | 1 | `TYPE-C-31-M-12` | `TYPE-C-31-M-12` | `C165948` | `Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12` | SMT |
| J3 (J_IN) | 1 | `IN_TRS_XH3` | `S3B-XH-A-1` | `DNP (DK 455-S3B-XH-A-1-ND)` | `Connector_JST:JST_XH_S3B-XH-A_1x03_P2.50mm_Horizontal` | **DNP** |
| J4 (J_LCD -> UI J2), J5 (J_UI -> UI J1) | 2 | `JST-PH 8p SMD` | `S8B-PH-SM4-TB(LF)(SN)` | `C265121` | `Connector_JST:JST_PH_S8B-PH-SM4-TB_1x08-1MP_P2.00mm_Horizontal` | SMT |
| J6 (J_SW) | 1 | `FOOTSWITCH_PH2` | `A2001WR-S-2P` | `C225233` | `Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal` | SMT |
| J7 (J_OUT) | 1 | `OUT_TS_XH2` | `S2B-XH-A` | `DNP (DK 455-S2B-XH-A-ND)` | `Connector_JST:JST_XH_S2B-XH-A_1x02_P2.50mm_Horizontal` | **DNP** |
| C1 (C_ANA1) | 1 | `220uF 25V` | `RST220UF25V019` | `C4747974` | `Capacitor_SMD:CP_Elec_6.3x7.7` | SMT |
| C13 (C_LED_BLK) | 1 | `470uF 10V` | `RST470UF10V029` | `C4747954` | `Capacitor_SMD:CP_Elec_6.3x7.7` | SMT |
| C3 (C_VREF1) | 1 | `47uF 16V` | `RVT16V47M5X5` | `C47023106` | `Capacitor_SMD:CP_Elec_5x5.4` | SMT |
| C31 (C_OUT) | 1 | `22uF 25V` | `RVT25V22M5X5` | `C47023110` | `Capacitor_SMD:CP_Elec_5x5.4` | SMT |
| C27 (C_ADC) | 1 | `10uF 25V` | `RVT1E100M0405` | `C970655` | `Capacitor_SMD:CP_Elec_4x5.4` | SMT |
| C30 (C_DAC) | 1 | `4.7uF 25V` | `RVT1E4R7M0405` | `C970600` | `Capacitor_SMD:CP_Elec_4x5.4` | SMT |
| C10, C11, C19 | 3 | `22uF 25V` | `CL21A226MAYNNNE` | `C602037` | `Capacitor_SMD:C_0805_2012Metric` | SMT |
| C5, C6, C15, C17, C22, C34 | 6 | `10uF 25V` | `CL21A106KAYNNNE` | `C15850` | `Capacitor_SMD:C_0805_2012Metric` | SMT |
| C24 (C_EN_DLY) | 1 | `1uF 16V` | `CL10A105KB8NNNC` | `C15849` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| C26 (C_IN) | 1 | `100nF C0G` | `GRM31C5C1H104JA01L` | `C97946` | `Capacitor_SMD:C_1206_3216Metric` | SMT |
| C2, C4, C7, C8, C12, C14, C16, C18, C20, C21, C23, C33, C35, C36, C37 | 15 | `100nF` | `CC0603KRX7R9BB104` | `C14663` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| C28, C29 (C_ADC_L/R) | 2 | `4.7nF C0G` | `GRM1885C1H472JA01D` | `C85980` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| C25 (C_RFI) | 1 | `470pF C0G` | `CL10C471JB8NNNC` | `C27694` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| C32 (C_OUT_RFI) | 1 | `100pF C0G` | `CL10C101JB8NNNC` | `C14858` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| C9 (C_FF) | 1 | `47pF C0G` | `CL10C470JB8NNNC` | `C1671` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| R2 (R_ANA) | 1 | `100R 1206` | `1206W4F1000T5E` | `C17901` | `Resistor_SMD:R_1206_3216Metric` | SMT |
| R11, R12 (R_UTX/URX) | 2 | `220R` | `0603WAF2200T5E` | `C22962` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R30 (R_RGB_SER) | 1 | `330R` | `0603WAF3300T5E` | `C23138` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R16 (MCLK ISO), R21, R22, R28 | 4 | `470R` | `0603WAF4700T5E` | `C23179` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R40 (FS ESD) | 1 | `1k` | `0603WAF1001T5E` | `C21190` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R19, R23, R24, R33, R34 | 5 | `2.2k 1%` | `0603WAF2201T5E` | `C4190` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R35, R36 (I2C PU) | 2 | `4.7k` | `0603WAF4701T5E` | `C23162` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R9, R10 (USB CC1/CC2) | 2 | `5.1k 1%` | `0603WAF5101T5E` | `C23186` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R3, R4, R8, R13–R15, R17, R29, R31–R32, R37–R39 | 13 | `10k 1%` | `0603WAF1002T5E` | `C25804` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R6 (R_EN_B) | 1 | `24.0k 1%` | `0603WAF2402T5E` | `C23352` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R7 (R_FB1) | 1 | `78.7k 1%` | `0603WAF7872T5E` | `C23109` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R1, R5, R25, R26, R27 | 5 | `100k` | `0603WAF1003T5E` | `C25803` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R20 (R_IN_BIAS) | 1 | `1.0M 1%` | `0603WAF1004T5E` | `C22935` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R18 (R_IN_PD) | 1 | `10M` | `0603WAF1005T5E` | `C7250` | `Resistor_SMD:R_0603_1608Metric` | SMT |

---

## 4. Verified Production BOM — Board 2 (Unified UI PCB: 82 Parts, 75 Economic Top SMT PCBA + 7 DNP TH)

| References (Function) | Qty | Value | MPN | LCSC # | KiCad Footprint | Pop |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| U1 (U_EXP) | 1 | `TCA9555PWR` | `TCA9555PWR` | `C465732` | `Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm` | Top SMT |
| Q1 (Q_LCD_BL) | 1 | `AO3400A` | `AO3400A` | `C20917` | `Package_TO_SOT_SMD:SOT-23` | Top SMT |
| J3 (J_FPC, ER-TFT024-3 ZIF) | 1 | `FH12-50S-0.5SH(55)` | `FH12-50S-0.5SH(55)` | `C202116` | `Connector_FFC-FPC:Hirose_FH12-50S-0.5SH_1x50-1MP_P0.50mm_Horizontal` | Top SMT |
| D1–D20 (LED_M1..P4_4 `[1..20]`) | 20 | `SK6812-EC20` | `SK6812-EC20` | `C2909058` | `Scentless:LED_SK6812-EC20_2.0x2.0mm` | Top SMT |
| C1 (C_UI_5V_BLK) | 1 | `47uF 16V` | `RVT16V47M5X5` | `C47023106` | `Capacitor_SMD:CP_Elec_5x5.4` | Top SMT |
| C29 (C_LCD_BLK) | 1 | `10uF 25V` | `CL21A106KAYNNNE` | `C15850` | `Capacitor_SMD:C_0805_2012Metric` | Top SMT |
| C2, C3, C19–C28, C30, C31 | 14 | `100nF` | `CC0603KRX7R9BB104` | `C14663` | `Capacitor_SMD:C_0603_1608Metric` | Top SMT |
| C4–C18 (15× Enc RC Debounce) | 15 | `10nF` | `0603B103K500NT` | `C57112` | `Capacitor_SMD:C_0603_1608Metric` | Top SMT |
| R1–R16 (1× Spare PD + 15× Enc PU) | 16 | `10k` | `0603WAF1002T5E` | `C25804` | `Resistor_SMD:R_0603_1608Metric` | Top SMT |
| R17–R20 (4× LCD BL Cathode Ballast) | 4 | `100R` | `0603WAF1000T5E` | `C22775` | `Resistor_SMD:R_0603_1608Metric` | Top SMT |
| R21 (LCD BL Gate PD) | 1 | `100k` | `0603WAF1003T5E` | `C25803` | `Resistor_SMD:R_0603_1608Metric` | Top SMT |
| J1 (J_MAIN), J2 (J_LCD) [B.Cu TH] | 2 | `S8B-PH-K-S` | `S8B-PH-K-S` | `DNP (DK 455-1725-ND B.Cu)` | `Connector_JST:JST_PH_S8B-PH-K_1x08_P2.00mm_Horizontal` | **DNP** |
| SW1–SW4 (ENC1–4, Smooth) | 4 | `PEC11R-4020K-S0024` | `PEC11R-4020K-S0024` | `DNP (DK Bourns 18T Knurled)` | `Scentless:Bourns_PEC11R_20mm` | **DNP** |
| SW5 (ENC0 MAIN, Clicky) | 1 | `PEC11R-4220K-S0024` | `PEC11R-4220K-S0024` | `DNP (DK Bourns 18T Knurled)` | `Scentless:Bourns_PEC11R_20mm` | **DNP** |

*\*PCB Layout Note: Bourns `PEC11R` mounting-tab routed slots are widened to `2.10 × 2.70 mm` at `ΔX = ±7.00 mm` for effortless hand insertion.*

---

## 5. PCB Layout & Manufacturing Directives

1. **Main PCB 4-Layer Stackup (`JLC04161H-7628`, `1.60 mm`, Economic Single-Sided Top PCBA):**
   - `L1 (F.Cu)`: All **102** populated SMT parts on Top (zero `B.Cu` components), signal routing, guarded high-Z analog traces. `U6` + right-angle `J1/J3/J7` are DNP so the board qualifies for cheap Economic PCBA.
   - `L2 (In1.Cu)`: **Solid unbroken GND plane** — ZERO slots/splits!
   - `L3 (In2.Cu)`: Partitioned power pours (`+9V_ANALOG`, `+5V_BUS`, `+5V_LED`, `+3V3_DIG`, `+3V3_CODEC`) with floating copper islands pruned (`0` isolated copper).
   - `L4 (B.Cu)`: `0.00 mm` component height cap (NO parts on `B.Cu`!), minimal short jumper traces + GND pour.
2. **Unified UI PCB 2-Layer Stackup (`1.60 mm` Matte Black + White Silkscreen, 100% Economic Single-Sided Top PCBA):**
   - **75 Top SMT placements, 0 Bottom SMT placements** (`U1` and `C1` sit inside the open left ceiling bay; `J3`, `Q1`, `R17..R21`, and `C29..C31` sit inside the central open bay of `lcd-clamp.stl`).
   - White reflective silkscreen rings (`r = 8.4, 8.8, 9.2 mm`) inside all **5** encoder optical chambers (`SW1..SW5`) boost diffused halo brightness by +35%.
   - `J3` (`Hirose FH12-50S-0.5SH(55)`, `C202116`) placed at `rot = +90°` (`0.0°` EasyEDA CPL offset, `Mid X = 61.6750 mm`), body centered at `(63.50, 48.00)` with cable mouth facing `+X_kb` / `+Z_cad` RIGHT and `ER-TFT024-3` Pin 1 (`LEDA`) at `Y_kb = 35.75 mm` (Heel-Top) < Pin 50 (`GND`) at `Y_kb = 60.25 mm` (Toe-Bottom).
   - `D1..D20` (`SK6812-EC20`, `C2909058`) CPL rotation offset = `+180.0°` (corner chamfer = Pin 3 `GND`, opposite Pin 1 `VDD` dot).
