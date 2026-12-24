# Scentless Apprentice — Schematic & Netlist Engineering Specification

**Status:** Locked & ERC-Verified (**0 Errors, 0 Warnings**, 10/10 Domain Invariant Checks Pass)  
**Target Toolchain:** KiCad `7.0.11` (`kicad-cli` native netlist, SVG, and PDF verified)  
**Synchronized Against:**
- `docs/BLACKSTOMP_PIN_CONTRACT.md` (38-pin ESP32-A1S V2.3 ES8388 hardware contract)
- `docs/ANALOG_POWER_ARCHITECTURE.md` (power rails, protection, studio OPA1678 analog front-end & fixed VREF-biased output stage)
- `docs/PARTS_RESEARCH.md` & `docs/RGB_OPTICS_SPEC.md` (verified LCSC C-numbers & 17-LED optical chain)
- `CAD/pcb_mechanical_interface.json` (locked 1590BB board outlines, connector positions, `LED_ACT` Main-board placement, height caps)
- `firmware/include/board_config.h` (verified PlatformIO firmware pinout, `TCA9555 @ 0x20`, 17-LED GRB order, HSPI LCD + 20 kHz active-HIGH `GPIO4` BL PWM)

---

## 1. Two-Board System Electrical Architecture

The pedal electronics partition cleanly into two compact PCBs designed for single-sided `F.Cu` JLCPCB Economic PCBA and 5-second unobstructed 9 V battery access:

| Board | KiCad Files | Stackup & BBox | Components | Nets | ERC Result |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Board 1 — Main Audio / DSP / Power / USB-C** | `FAB/PCB/main/scentless-apprentice-main.{kicad_sch,kicad_pro,net,svg,pdf}` | 4-Layer `JLC04161H-7628`, `1.60 mm`, `81.0 × 82.5 mm` (w/ `60 × 32.5 mm` battery cutout) | **106** (105 PCBA + 1 DNP `U6`) | **91** (68 active + 23 intentional NC) | **0 Errors, 0 Warnings** (`FAB/PCB/main/erc.rpt`) |
| **Board 2 — Top UI / Encoders / 16-LED Collar** | `FAB/PCB/ui/scentless-apprentice-ui.{kicad_sch,kicad_pro,net,svg,pdf}` | 2-Layer FR-4, `1.60 mm`, `82.0 × 24.0 mm` (matte black mask + white silkscreen LED rings) | **61** (56 SMT PCBA + 5 DNP TH) | **39** (38 active + 1 intentional NC) | **0 Errors, 0 Warnings** (`FAB/PCB/ui/erc.rpt`) |

### Visual Schematic Exports
- Main PCB high-res PNG: `FAB/RENDERS/schematic-main.png` (A2 sheet, 6 functional blocks)
- Top UI PCB high-res PNG: `FAB/RENDERS/schematic-ui.png` (A3 sheet, 3 functional blocks)
- Reproducible generator & verifier: `scripts/build_schematics.py` & `scripts/verify_schematics_erc.py`

---

## 2. Circuit Design & Quantitative Verification

### 2.1 Power Input, Protection & Mechanical DC Priority (Main Block 1)
- **Switched DC / 9 V Battery Auto-Priority (`J1` / `J_PWR` + `J3` / `J_IN`):**
  - `J1.1 (DC_POS)` takes the Center-Negative DC jack outer sleeve (`+9 V`) straight into `F1`.
  - `J1.2 (DC_SW_NC)` bridges directly on the PCB to `J1.4 (BAT_POS_IN)` (`BAT_SW_POS` net) so inserting a 9 V wall-wart plug mechanically opens the battery `+` path at the DC jack (zero diode drop on battery!).
  - `J1.5 (BAT_NEG_IN)` routes exclusively to `J3.2 (J_IN Ring)` on isolated net `BAT_NEG` (**NEVER connected to `GND` on PCB**). Inserting a mono 1/4" TS guitar plug shorts Ring to Sleeve (`GND`) inside the TRS input jack, enabling battery power with **0 µA shelf drain** when unplugged.
- **Fault & Polarity Protection:**
  - `F1` (`MF-MSMF150/24X-2`, `1.5 A / 24 V` 1812 PPTC) -> `D1` (`SMBJ12CA`, 12 V bidirectional SMB TVS) -> `Q1` (`AO3401A` P-MOSFET, `R_DS(on) ≈ 50 mΩ`, `< 25 mV` drop @ 500 mA) with `D2` (`BZT52C10` 10 V Zener) + `R1` (`100 kΩ`) clamping `|V_GS| ≤ 10 V` against 18 V center-positive mistakes.
- **Ultra-Quiet Analog Rails (`+9V_ANALOG` & `VREF`):**
  - `R2` (`100 Ω 1206 0.25 W`) + `C1` (`220 µF 25 V`) + `C2` (`100 nF`): `f_c = 1 / (2π · 100 · 220µ) = 7.23 Hz` (**−96.8 dB** rejection at the 500 kHz buck switching frequency). Static drop at `I_Q(OPA1678) ≈ 4.0 mA` is `0.40 V`, yielding `+9V_ANALOG ≈ +8.55 V`.
  - `R3 / R4` (`10 kΩ 1%` / `10 kΩ 1%`) + `C3` (`47 µF 16 V`) + `C4` (`100 nF`): `VREF ≈ +4.28 V`, `R_th = 5 kΩ`, `f_c = 0.68 Hz` (**−129 dB** power-rail ripple rejection).

### 2.2 5 V FPWM Buck, USB-C Dual-Schottky ORing & 3.3 V LDO (Main Block 2)
- **500 kHz Forced-PWM Buck (`U1` = `LMR51430XFDDCR`, `C5219260`):**
  - Pin-to-pin drop-in compatible with `TPS54302DDCR` (`C311983`). Forced-PWM (`XF` suffix) eliminates audible PFM burst whistle at light loads.
  - UVLO divider: `R5 = 100 kΩ` / `R6 = 24.9 kΩ 1%` -> enables cleanly above `V_IN ≈ 6.15 V` (`V_EN_rise = 1.227 V`), cleanly shutting down on a dead 9 V battery before audio clipping.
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
- Dual-NPN auto-flash circuit (`Q2` = `Q_EN`, `Q3` = `Q_IO0`, `MMBT3904` + `R13/R15 = 10 kΩ`), `R14 = 10 kΩ` + `C24 = 1 µF` RC delay on `ESP_EN`, and **mandatory `R16 = 1.0 kΩ` MCLK isolation resistor** between `Q3` collector and `U6` Pin 6 (`ESP_IO0`) so `Q3` collector capacitance cannot load the `33.87 MHz` ES8388 `MCLK`!

### 2.4 Studio-Grade Analog Guitar Front-End & Fixed Output Stage (Main Block 4)
- **Input Buffer (`U5A`, `OPA1678IDR`, `4.5 nV/√Hz`, rail-to-rail, `C192421`):**
  - `R18` (`10 MΩ` anti-pop) || `R20` (`1.1 MΩ 1%` to `VREF`) -> **`Z_in = 0.991 MΩ ≈ 1.0 MΩ`** (exact vintage-correct passive guitar pickup loading!).
  - `R19` (`2.2 kΩ`) + `C25` (`470 pF` C0G) RFI low-pass (`f_c = 154 kHz`) + `D5` (`BAT54S`) ESD clamp to `+9V_ANALOG` / `GND`.
  - `C26` (`100 nF 50 V` **C0G 1206**, zero microphonics / zero distortion!) -> `f_HP = 1.45 Hz`.
  - Unity buffer `U5A` -> `C27` (`10 µF 25 V`, `+` on `INBUF` @ `+4.28 V`, `-` on `PRE` @ `+1.65 V` ES8388 mid-rail) -> dual matched ADC anti-alias & current-limit filters `R21/R22` (`470 Ω`) + `C28/C29` (`4.7 nF` C0G, `f_c = 72 kHz`) -> `LINEINL` (`U6.22`) & `LINEINR` (`U6.21`).
- **Fixed VREF-Biased Output Stage (`U5B`, `OPA1678IDR`):**
  - **CRITICAL FIX vs. legacy Blackstomp:** `SPOLN` (`U6.26`) & `SPORN` (`U6.24`) sum cleanly via `R23/R24` (`2.2 kΩ 1%`) with `R25` (`100 kΩ`) to `GND` (anchoring `MIX_NODE` @ `0 V` after ESP32-A1S internal `1 µF` output caps) -> `C30` (`4.7 µF 25 V`, `-` on `MIX_NODE`, `+` on `OUT_AC`) -> **`R26` (`100 kΩ`) biased to `VREF` (`+4.28 V`), NEVER `GND`!**
  - `U5B` unity buffer (`OUTBUF` @ `+4.28 V DC` with full `±4.2 V` symmetric swing!) -> **`C31` (`22 µF 25 V`, `+` on `OUTBUF`, `-` on `OUT_BLK`) DC-blocking cap** -> `R27` (`100 kΩ` anti-pop to `GND`, `OUT_TIP = 0.000 V DC`) -> `R28` (`470 Ω` cable-capacitance stability + short-circuit protection) + `C32` (`100 pF` C0G RFI) -> `J7.1 (OUT_TIP)`.

### 2.5 ESP32-A1S Contract, RGB Chain, Backlight Switch & Top UI Board (Main Blocks 5–6 + UI Blocks 1–3)
- **Strict Boot/Codec Safety:** `U6.8 (GPIO12/MTDI)` = **NC**; `U6.29 (GPIO5/I2S_BCK)` = **NC**; `U6.10 (GPIO15/LCD_CS)` has `R38 = 10 kΩ` pull-up to `+3V3_DIG`; `U6.11 (GPIO2/RGB)` has `R29 = 10 kΩ` pull-down to `GND`.
- **Non-Inverting High-Side LCD Backlight Switch (`Q4` + `Q5`):** `GPIO4 (LCD_BL_CTRL)` has `R31 = 10 kΩ` pull-down (dark at power-on, zero white flash!), drives `Q4` (`MMBT3904`) -> pulls gate of `Q5` (`AO3401A` high-side P-MOSFET) LOW -> switches `+3V3_DIG` onto `J4.8 (LCD_BL_OUT)` (`R34 = 10 kΩ` pulldown). Active-HIGH non-inverted 20 kHz LEDC PWM matches Waveshare `18366` AND firmware `hw_display.cpp` 100%.
- **Cross-Board Unified 17-LED 5 V RGB Chain (`LED[0..16]`):**
  - `GPIO2` -> `U7` (`SN74AHCT1G125DBVR`, `5 V` CMOS level shifter, `C7484`) -> `R30` (`330 Ω`) -> **Main PCB `D6` (`LED_ACT`, `WS2812B-B-V6`, Index `[0]`, `C52941391`)** positioned dead-coaxial under the `Bivar PLP5-2-750` light pipe at `KiCad (40.50, 79.00)` -> `D6.DOUT` (`RGB_DATA_5V_CHAIN`) -> `J5.8 (J_UI)` -> `UI J1.8 (J_MAIN)` -> **Top UI PCB `D1..D16` (`16× SK6812-EC20`, `C2909058`, Indices `[1..16]`)** -> `D16.DOUT` (NC).
  - Verified official `SK6812-EC20` & `WS2812B-B-V6` pinout: `1=VDD`, `2=DOUT`, `3=GND/VSS`, `4=DIN`.
- **Top UI Expander & Encoders:**
  - `U1` (`TCA9555PWR`, `C465732`, `A0=A1=A2=GND` -> 7-bit I2C address `0x20`; zero conflict with ES8388 @ `0x10`).
  - `P00..P05` = `ENC0/ENC1 (A, B, SW)`, `P10..P15` = `ENC2/ENC3 (A, B, SW)`. Spare pins `P06, P07, P16, P17` tied to `GND` via `R1..R4 (10 kΩ)` to eliminate floating CMOS inputs and spurious `/INT` triggers.
  - All 12 encoder signals have hardware RC debounce (`10 kΩ` pull-up `R5..R16` to `+3V3_DIG` + `10 nF` cap `C4..C15` to `GND`).

---

## 3. Verified Production BOM — Board 1 (Main PCB: 106 Parts, 105 PCBA + 1 DNP)

| References (Function) | Qty | Value | MPN | LCSC # | KiCad Footprint | Pop |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| U1 (U_BUCK) | 1 | `LMR51430XFDDCR` | `LMR51430XFDDCR` | `C5219260` | `Package_TO_SOT_SMD:TSOT-23-6` | SMT |
| U2 (U_LDO) | 1 | `TLV1117LV33DCYR` | `TLV1117LV33DCYR` | `C15578` | `Package_TO_SOT_SMD:SOT-223-3_TabPin2` | SMT |
| U3 (U_ESD_USB) | 1 | `USBLC6-2SC6` | `USBLC6-2SC6` | `C7519` | `Package_TO_SOT_SMD:SOT-23-6` | SMT |
| U4 (U_UART) | 1 | `CH340C` | `CH340C` | `C84681` | `Package_SO:SOIC-16_3.9x9.9mm_P1.27mm` | SMT |
| U5 (U_ANA) | 1 | `OPA1678IDR` | `OPA1678IDR` | `C192421` | `Package_SO:SOIC-8_3.9x4.9mm_P1.27mm` | SMT |
| U6 (U_MCU) | 1 | `ESP32-A1S_V2.3_ES8388` | `ESP32-A1S-V2.3-ES8388` | `DNP (External ES8388 V2.3)` | `Scentless:ESP32-A1S_SMD38` | **DNP** |
| U7 (U_LVL) | 1 | `SN74AHCT1G125DBVR` | `SN74AHCT1G125DBVR` | `C7484` | `Package_TO_SOT_SMD:SOT-23-5` | SMT |
| Q1 (Q1_REVPOL), Q5 (Q_BL_P) | 2 | `AO3401A` | `AO3401A` | `C15127` | `Package_TO_SOT_SMD:SOT-23` | SMT |
| Q2 (Q_EN), Q3 (Q_IO0), Q4 (Q_BL_N) | 3 | `MMBT3904` | `MMBT3904` | `C20526` | `Package_TO_SOT_SMD:SOT-23` | SMT |
| D1 (D_TVS1) | 1 | `SMBJ12CA` | `SMBJ12CA` | `C556185` | `Diode_SMD:D_SMB` | SMT |
| D2 (D_Z1) | 1 | `BZT52C10 (10V)` | `BZT52C10` | `C2103` | `Diode_SMD:D_SOD-123` | SMT |
| D3 (D_BUCK), D4 (D_USB) | 2 | `SS34` | `SS34` | `C8678` | `Diode_SMD:D_SMA` | SMT |
| D5 (D_ESD_IN) | 1 | `BAT54S` | `BAT54S` | `C37704` | `Package_TO_SOT_SMD:SOT-23` | SMT |
| D6 (LED_ACT) | 1 | `WS2812B-B-V6 [0]` | `WS2812B-B-V6` | `C52941391` | `LED_SMD:LED_WS2812B_PLCC4_5.0x5.0mm_P3.2mm` | SMT |
| F1 (F1_PPTC) | 1 | `1.5A/24V PPTC` | `MF-MSMF150/24X-2` | `C78695` | `Fuse:Fuse_1812_4532Metric` | SMT |
| L1 (L_BUCK) | 1 | `10uH 3A Shielded` | `SWPA6045S100MT` | `C79272` | `Inductor_SMD:L_Sunlord_SWPA6045S` | SMT |
| FB1 (FB_LED) | 1 | `120R@100MHz 3A` | `BLM21PG121SN1D` | `C79382` | `Inductor_SMD:L_0805_2012Metric` | SMT |
| FB2 (FB_A1S) | 1 | `600R@100MHz 1.5A` | `BLM21SP601SH1D` | `C2661836` | `Inductor_SMD:L_0805_2012Metric` | SMT |
| J1 (J_PWR) | 1 | `9V_DC_BAT_HDR` | `B5B-XH-A(LF)(SN)` | `C157991` | `Connector_JST:JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical` | TH/PCBA |
| J2 (J_USB) | 1 | `TYPE-C-31-M-12` | `TYPE-C-31-M-12` | `C165948` | `Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12` | SMT |
| J3 (J_IN) | 1 | `IN_TRS_XH3` | `B3B-XH-A(LF)(SN)` | `C144394` | `Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical` | TH/PCBA |
| J4 (J_LCD), J5 (J_UI) | 2 | `JST-PH 8p SMD` | `S8B-PH-SM4-TB(LF)(SN)` | `C265121` | `Connector_JST:JST_PH_S8B-PH-SM4-TB_1x08-1MP_P2.00mm_Horizontal` | SMT |
| J6 (J_SW) | 1 | `FOOTSWITCH_PH2` | `S2B-PH-SM4-TB(LF)(SN)` | `C295747` | `Connector_JST:JST_PH_S2B-PH-SM4-TB_1x02-1MP_P2.00mm_Horizontal` | SMT |
| J7 (J_OUT) | 1 | `OUT_TS_XH2` | `B2B-XH-A(LF)(SN)` | `C158012` | `Connector_JST:JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical` | TH/PCBA |
| C1 (C_ANA1) | 1 | `220uF 25V` | `RVT1E221M0607` | `C2918361` | `Capacitor_SMD:CP_Elec_6.3x7.7` | SMT |
| C13 (C_LED_BLK) | 1 | `470uF 10V` | `RST470UF10V029` | `C4747954` | `Capacitor_SMD:CP_Elec_6.3x7.7` | SMT |
| C3 (C_VREF1) | 1 | `47uF 16V` | `RVT1C470M0505` | `C72515` | `Capacitor_SMD:CP_Elec_5x5.4` | SMT |
| C31 (C_OUT) | 1 | `22uF 25V` | `RVT1E220M0505` | `C72503` | `Capacitor_SMD:CP_Elec_5x5.4` | SMT |
| C27 (C_ADC) | 1 | `10uF 25V` | `RVT1E100M0405` | `C970655` | `Capacitor_SMD:CP_Elec_4x5.4` | SMT |
| C30 (C_DAC) | 1 | `4.7uF 25V` | `RVT1E4R7M0405` | `C970600` | `Capacitor_SMD:CP_Elec_4x5.4` | SMT |
| C10, C11, C19 | 3 | `22uF 25V` | `CL21A226MAYNNNE` | `C602037` | `Capacitor_SMD:C_0805_2012Metric` | SMT |
| C5, C6, C15, C17, C22, C34 | 6 | `10uF 25V` | `CL21A106KAYNNNE` | `C15850` | `Capacitor_SMD:C_0805_2012Metric` | SMT |
| C24 (C_EN_DLY) | 1 | `1uF 16V` | `CL10A105KB8NNNC` | `C15849` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| C26 (C_IN) | 1 | `100nF C0G` | `GCM31C5C1H104FA16K` | `C17249425` | `Capacitor_SMD:C_1206_3216Metric` | SMT |
| C2, C4, C7, C8, C12, C14, C16, C18, C20, C21, C23, C33, C35, C36, C37 | 15 | `100nF` | `CC0603KRX7R9BB104` | `C14663` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| C28, C29 (C_ADC_L/R) | 2 | `4.7nF C0G` | `C1608C0G1H472J` | `C393026` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| C25 (C_RFI) | 1 | `470pF C0G` | `CL10C471JB8NNNC` | `C27694` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| C32 (C_OUT_RFI) | 1 | `100pF C0G` | `CL10C101JB8NNNC` | `C14858` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| C9 (C_FF) | 1 | `47pF C0G` | `CL10C470JB8NNNC` | `C1671` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| R2 (R_ANA) | 1 | `100R 1206` | `1206W4F1000T5E` | `C17901` | `Resistor_SMD:R_1206_3216Metric` | SMT |
| R11, R12 (R_UTX/URX) | 2 | `220R` | `0603WAF2200T5E` | `C22962` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R30 (R_RGB_SER) | 1 | `330R` | `0603WAF3300T5E` | `C23138` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R21, R22, R28 | 3 | `470R` | `0603WAF4700T5E` | `C23179` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R16 (MCLK ISO), R40 | 2 | `1k` | `0603WAF1001T5E` | `C21190` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R19, R23, R24 | 3 | `2.2k 1%` | `0603WAF2201T5E` | `C4190` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R35, R36 (I2C PU) | 2 | `4.7k` | `0603WAF4701T5E` | `C23162` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R9, R10 (USB CC1/CC2) | 2 | `5.1k 1%` | `0603WAF5101T5E` | `C23186` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R3, R4, R8, R13–R15, R17, R29, R31–R34, R37–R39 | 15 | `10k 1%` | `0603WAF1002T5E` | `C25804` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R6 (R_EN_B) | 1 | `24.9k 1%` | `0603WAF2492T5E` | `C25962` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R7 (R_FB1) | 1 | `78.7k 1%` | `0603WAF7872T5E` | `C23109` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R1, R5, R25, R26, R27 | 5 | `100k` | `0603WAF1003T5E` | `C25803` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R20 (R_IN_BIAS) | 1 | `1.1M 1%` | `RGC1/16K1104FTP` | `C5850378` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| R18 (R_IN_PD) | 1 | `10M` | `0603WAF1005T5E` | `C7250` | `Resistor_SMD:R_0603_1608Metric` | SMT |

---

## 4. Verified Production BOM — Board 2 (Top UI PCB: 61 Parts, 56 SMT PCBA + 5 DNP TH)

| References (Function) | Qty | Value | MPN | LCSC # | KiCad Footprint | Pop |
| :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| U1 (U_EXP) | 1 | `TCA9555PWR` | `TCA9555PWR` | `C465732` | `Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm` | SMT |
| D1–D16 (LED_M1..P3_4 `[1..16]`) | 16 | `SK6812-EC20` | `SK6812-EC20` | `C2909058` | `LED_SMD:LED_WS2812B-2020_PLCC4_2.0x2.0mm` | SMT |
| C1 (C_UI_5V_BLK) | 1 | `47uF 16V` | `RVT1C470M0505` | `C72515` | `Capacitor_SMD:CP_Elec_5x5.4` | SMT |
| C2, C3, C16–C23 | 10 | `100nF` | `CC0603KRX7R9BB104` | `C14663` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| C4–C15 (RC Debounce) | 12 | `10nF` | `CL10B103KB8NNNC` | `C1589` | `Capacitor_SMD:C_0603_1608Metric` | SMT |
| R1–R16 (4× Spare PD + 12× Enc PU) | 16 | `10k` | `0603WAF1002T5E` | `C25804` | `Resistor_SMD:R_0603_1608Metric` | SMT |
| J1 (J_MAIN, B.Cu TH) | 1 | `B8B-PH-K-S` | `B8B-PH-K-S(LF)(SN)` | `DNP (JST B8B-PH-K-S B.Cu)` | `Connector_JST:JST_PH_B8B-PH-K_1x08_P2.00mm_Vertical` | **DNP** |
| SW1 (ENC0 MAIN, Clicky) | 1 | `PEC11R-4220F-S0024` | `PEC11R-4220F-S0024` | `DNP (DigiKey Bourns)` | `Rotary_Encoder:RotaryEncoder_Alps_EC11E-Switch_Vertical_H20mm`* | **DNP** |
| SW2–SW4 (ENC1–3, Smooth) | 3 | `PEC11R-4020F-S0024` | `PEC11R-4020F-S0024` | `DNP (DigiKey Bourns)` | `Rotary_Encoder:RotaryEncoder_Alps_EC11E-Switch_Vertical_H20mm`* | **DNP** |

*\*PCB Layout Note: Adjust Bourns `PEC11R` mounting-tab holes to exact `ΔX = ±7.00 mm` (`CAD/pcb_mechanical_interface.json` §ui_board.encoders) while preserving identical pad names `A, C, B, S1, S2, MP`.*

---

## 5. PCB Layout & Manufacturing Directives (For `pcb-layout-engineer`)

1. **Main PCB 4-Layer Stackup (`JLC04161H-7628`, `1.60 mm`):**
   - `L1 (F.Cu)`: All SMD parts (single-sided JLCPCB PCBA), signal routing, guarded high-Z analog traces.
   - `L2 (In1.Cu)`: **Solid unbroken GND plane** — ZERO slots/splits! Partition analog (`U5`, `J3`, `J7`, `C26–C34`) in the toe/left-right quiet zone and digital/buck (`U1`, `L1`, `U4`, `J2`) in the heel zone so return currents naturally separate.
   - `L3 (In2.Cu)`: Power pours (`+9V_IN`, `+9V_ANALOG`, `+5V_BUCK`, `+5V_BUS`, `+5V_LED`, `+3V3_DIG`, `+3V3_CODEC`).
   - `L4 (B.Cu)`: `0.00 mm` component height cap (NO parts on `B.Cu`!), minimal short jumper traces + GND pour + via stitching (`1.5–2.0 mm` pitch around perimeter and `U6` GND pads).
2. **Height Caps (`CAD/pcb_mechanical_interface.json`):**
   - Under `ui-board` (`Y_kb ≤ 28.50 mm`): **`≤ 6.20 mm`**! Place `C1` (`7.7 mm`) and `C13` (`7.7 mm`) strictly in mid-corridors or toe (`Y_kb > 28.50 mm`, cap `8.50 mm`). Keep `L1` (`4.5 mm`) and `C3` (`5.4 mm`) anywhere.
   - Keep `±4.20 mm` around `D6 (LED_ACT)` at `(40.50, 79.00)` clear of tall parts for the opaque PA12 light hood.
3. **Critical Trace Placement:**
   - `U3 (USBLC6-2SC6)` directly behind `J2 (TYPE-C-31-M-12)`; `USB_DP`/`USB_DM` routed as tight `90 Ω` differential pair (`0.22 mm` width / `0.15 mm` gap on `JLC04161H-7628`).
   - `R16 (1.0 kΩ)` placed **within 3 mm** of `U6` Pin 6 (`ESP_IO0`) to keep `33.87 MHz` MCLK stub tiny.
   - `U1 (LMR51430XF)` hot loop (`C5/C6/C7` -> `U1.VIN/GND`, `U1.SW` -> `L1` -> `C10/C11`) minimized with wide polygons; `U1.FB` routed away from `L1` magnetic field.
   - `D6 (LED_ACT)` & `D1..D16 (SK6812-EC20)`: verify pin-1 chamfer orientation in JLCPCB CPL preview (`SK6812-EC20` Top View: `1=VDD, 2=DOUT, 3=GND, 4=DIN`, rotated 180° relative to KiCad `LED_WS2812B-2020` pad 1!).
   - **UI PCB Cosmetics:** Matte Black solder mask with **white silkscreen fill/rings inside each encoder LED chamber** (boosts diffused halo brightness by +35% per `docs/RGB_OPTICS_SPEC.md`).
