# Scentless Apprentice — Connector Pinouts, Wire Harnesses & IC Maps (V3.1)

Quick-reference bench guide for PCB layout, cable assembly, enclosure wiring, and firmware debugging. Every pin matches `FAB/PCB/main/scentless-apprentice-main.net`, `FAB/PCB/ui/scentless-apprentice-ui.net`, `CAD/pcb_mechanical_interface.json`, and `firmware/include/board_config.h` **100%**.

---

## 1. Main PCB Off-Board & Inter-Board Headers

### `J1` (`J_PWR`) — 9 V DC Jack & Battery Harness (`JST S5B-XH-A`, 2.50 mm Right-Angle TH, **Main DNP** — DigiKey `455-S5B-XH-A-ND`)
*Main PCB locked location: `KiCad pads X=58.5..68.5, Y=23.40 mm`, `rot=180°` (mouth facing `-Y_kb` / `+X_cad` toward `PJ-011A` DC jack).*

| Pin | Net Name | Harness Destination (`Same Sky PJ-011A`) | Notes |
| :-: | :--- | :--- | :--- |
| **1** | `VIN_RAW_IN` | `PJ-011A` **Pin 3 Outer Sleeve (`+9 V` common)** | Feeds `F1` (`1.5 A` PPTC) -> `D1` TVS -> `Q1` reverse-polarity P-MOSFET |
| **2** | `BAT_SW_POS` | `PJ-011A` **Pin 2 Switched NC lug** | Internally bridged on PCB to Pin 4 (`BAT_POS_IN`); opens when DC plug inserted |
| **3** | `GND` | `PJ-011A` **Pin 1 Center Pin (`0 V`)** | Standard Boss center-negative ground |
| **4** | `BAT_SW_POS` | 9 V Battery Snap **Red (`+`)** | Mechanical DC-priority switch (0 V diode drop on battery!) |
| **5** | `BAT_NEG` | 9 V Battery Snap **Black (`-`)** | **ISOLATED FROM PCB GND!** Routed on PCB solely to `J3` Pin 2 (`IN_RING`) |

### `J3` (`J_IN`) — 1/4" TRS Input Jack (`JST S3B-XH-A-1`, 2.50 mm Right-Angle TH, **Main DNP** — DigiKey `455-S3B-XH-A-1-ND`)
*Main PCB locked location: `KiCad pads X=73.25..78.25, Y=67.40 mm`, `rot=180°` (mouth facing `-Y_kb` / `+X_cad` up right corridor).*

| Pin | Net Name | Jack Lug | Notes |
| :-: | :--- | :--- | :--- |
| **1** | `IN_TIP` | Input TRS **Tip** | Guitar signal (`Z_in = 909 kΩ` via `10 MΩ \|\| 1.0 MΩ`, RFI + `BAV99,215 (C2500)` post-`C26` ESD) |
| **2** | `BAT_NEG` | Input TRS **Ring** | Connects to `J1` Pin 5; TS guitar plug shorts Ring->Sleeve (`GND`) to turn on battery |
| **3** | `GND` | Input TRS **Sleeve** | Chassis & analog ground reference |

### `J7` (`J_OUT`) — 1/4" TS Output Jack (`JST S2B-XH-A`, 2.50 mm Right-Angle TH, **Main DNP** — DigiKey `455-S2B-XH-A-ND`)
*Main PCB locked location: `KiCad pads (21.30, 73.00) & (23.80, 73.00) mm`, `rot=0°` (mouth facing `+Y_kb` / `-X_cad` into open toe bay).*

| Pin | Net Name | Jack Lug | Notes |
| :-: | :--- | :--- | :--- |
| **1** | `OUT_TIP` | Output TS **Tip** | `0.000 V DC` (`C31 = 22 µF` DC blocker + `100 kΩ` anti-pop + `470 Ω` protection) |
| **2** | `GND` | Output TS **Sleeve** | Output ground return |

### `J6` (`J_SW`) — Momentary Footswitch (`CJT A2001WR-S-2P`, 2.00 mm SMD R/A JST-PH, `C225233`)
*Main PCB locked location: `KiCad (31.55, 77.50) mm`, `rot=0°` (mouth facing `+Y_kb` / `-X_cad` toward Lehle/LMS footswitch). Cut factory `A02KR02KR26E102A` (`455-3444-ND`, 4") in half to make two 2" pre-terminated pigtails (1× build + 1× spare), solder-splice + heat-shrink to Lehle `SWITCH BTN` leads.*

| Pin | Net Name | Destination | Notes |
| :-: | :--- | :--- | :--- |
| **1** | `Net-(J6-Pin_1)` | Footswitch Lug 1 | `1 kΩ` series (`R40`) -> `FS_SW` (`GPIO19` w/ `10 kΩ` PU + `100 nF` debounce) |
| **2** | `GND` | Footswitch Lug 2 | Active-LOW momentary press (`MP` tabs also tied to `GND`) |

### `J4` (`J_LCD`, Main) ↔ `J2` (`J_LCD`, Unified UI) — Inter-Board 8-Pin LCD SPI & Backlight Cable
*Factory-assembled straight **1:1** 8-pin JST-KR/PH jumper (**`A08KR08KR26E102A`**, DigiKey `455-3480-ND`, 4" / 101.6 mm, Pin 1→1 per JST Drawing GAM-525): Main `S8B-PH-SM4-TB` (`KiCad (4.95, 52.40)`, `rot=90°` on `F.Cu`, `C265121`) ↔ UI `S8B-PH-K-S` right-angle (`KiCad (40.00, 24.00)`, `rot=180°` hand-soldered on `B.Cu`, mouth facing toe `-X_cad`). Plug-and-play!*

| Pin | Main `J4` Net | UI `J2` Net | ESP32-A1S GPIO / Pin | Notes |
| :-: | :--- | :--- | :--- | :--- |
| **1** | `+3V3_DIG` | `+3V3_DIG` | — | 3.3 V logic & LCD `VDDI/VCI` (`J3` Pins 7–9, 35, 40–42) |
| **2** | `GND` | `GND` | — | Ground (`MP` tabs on `J4` also `GND`) |
| **3** | `LCD_MOSI` | `LCD_MOSI` | `GPIO13` (Pin 9) | HSPI MOSI (`20 MHz`, `-DSPI_FREQUENCY=20000000`) -> `J3` Pin 34 (`SDI`) |
| **4** | `LCD_SCK` | `LCD_SCK` | `GPIO14` (Pin 7) | HSPI SCK -> `J3` Pin 37 (`D/C(SCL)`) |
| **5** | `LCD_CS` | `LCD_CS` | `GPIO15` (Pin 10) | `10 kΩ` PU (`R38`) keeps `MTDO` HIGH at boot -> `J3` Pin 38 (`CSX`) |
| **6** | `LCD_DC` | `LCD_DC` | `GPIO21` (Pin 34) | Data/Command select -> `J3` Pin 36 (`WR(D/C)`) |
| **7** | `LCD_RST` | `LCD_RST` | `GPIO22` (Pin 33) | Hardware LCD reset -> `J3` Pin 10 (`RESET`) |
| **8** | `LCD_BL_OUT` | `LCD_BL_OUT` | `GPIO4` (Pin 12) via `Q4/Q5` | Active-HIGH **2 kHz** PWM (`0–3.3 V`, `board_config.h`) -> UI `Q1` (`AO3400A`) gate (`R21 = 100 kΩ` PD) |

### `J5` (`J_UI`, Main) ↔ `J1` (`J_MAIN`, Unified UI) — Inter-Board 8-Pin UI Bus Cable
*Factory-assembled straight **1:1** 8-pin JST-KR/PH jumper (**`A08KR08KR26E102A`**, DigiKey `455-3480-ND`, 4" / 101.6 mm, Pin 1→1 per JST Drawing GAM-525): Main `S8B-PH-SM4-TB` (`KiCad (4.95, 24.80)`, `rot=90°` on `F.Cu`, `C265121`) ↔ UI `S8B-PH-K-S` right-angle (`KiCad (19.00, 24.00)`, `rot=180°` hand-soldered on `B.Cu`, mouth facing toe `-X_cad`). Plug-and-play!*

| Pin | Main `J5` Net | UI `J1` Net | Direction | Function |
| :-: | :--- | :--- | :---: | :--- |
| **1** | `+5V_LED` | `+5V_LED` | Main → UI | Filtered 5 V RGB + LCD Backlight Anode power (`47 µF` `C1` `C47023106` local on UI `F.Cu`) |
| **2** | `+3V3_DIG` | `+3V3_DIG` | Main → UI | 3.3 V digital power for `TCA9555PWR` & 15× encoder pull-ups |
| **3** | `GND` | `GND` | Shared | Power/LED ground return (1 of 2) |
| **4** | `GND` | `GND` | Shared | Signal/I2C ground return (2 of 2) |
| **5** | `I2C_SDA` | `I2C_SDA` | Bidir | Shared I2C Data (`GPIO18`, `4.7 kΩ` PU `R35` on Main) |
| **6** | `I2C_SCL` | `I2C_SCL` | Main → UI | Shared I2C Clock (`GPIO23`, `4.7 kΩ` PU `R36` on Main) |
| **7** | `EXP_INT` | `EXP_INT` | UI → Main | Active-LOW open-drain interrupt (`GPIO34`, `10 kΩ` PU `R37` on Main) |
| **8** | `RGB_DATA_5V_CHAIN` | `RGB_DATA_5V_CHAIN` | Main → UI | **5 V `DOUT` from Main `D6 (LED_ACT [0])`** → UI `D1 (LED_M1 [1]) DIN` |

### `J2` (`J_USB`) — USB-C Port (`HRO TYPE-C-31-M-12`, `C165948`)
*Main PCB locked location: `KiCad (22.50, 2.20) mm` (Heel back wall; JLCPCB CPL `Mid Y = -3.7710 mm`).*
- `A4/B4/A9/B9` = `VBUS_5V` (OR'd via `D4` `SS34` into `+5V_BUS`)
- `A5 (CC1)` -> `R9 (5.1 kΩ 1%)` -> `GND`; `B5 (CC2)` -> `R10 (5.1 kΩ 1%)` -> `GND` (independent!)
- `A6+B6 (D+)` & `A7+B7 (D-)` -> `U3 (USBLC6-2SC6)` -> `U4 (CH340C)` (`3.3 V` mode, `V3+VCC = +3V3_DIG`) -> `220 Ω` (`R11/R12`) -> `ESP_RXD0`/`ESP_TXD0` + auto-flash `Q2/Q3` (`R16 = 470 Ω` `C23179` MCLK isolator on `IO0`).

---

## 2. Unified UI PCB — `J3` (`J_FPC`) 50-Pin `ER-TFT024-3` FPC ZIF Contract

**Part:** `Hirose FH12-50S-0.5SH(55)` (LCSC `C202116`, `0.50 mm` pitch bottom-contact ZIF, `F.Cu` SMT).  
**Location & Orientation:** Body centered at `UI KiCad (63.50, 48.00) mm` (`rot = +90.0°`, JLCPCB CPL `Mid X = 61.6750 mm`), cable mouth facing **`+X_kb` / `+Z_cad` RIGHT** (`MP.x = 63.30 > Pad1.x = 60.05`) to accept the 180°-folded `ER-TFT024-3` FPC coming under the `+41.28 mm` glass edge (gold conductors facing down onto `F.Cu` bottom contacts).  
**Verified Pin-1 Mapping (`ER-TFT024-3` Page 6):** Pin 1 (`LEDA`) lands at **`Y_kb = 35.75 mm`** (Heel-Top, `+X_cad = +15.75 mm`) and Pin 50 (`GND`) lands at **`Y_kb = 60.25 mm`** (Toe-Bottom, `-X_cad = -8.75 mm`).

| `J3` Pin(s) | `ER-TFT024-3` Name | UI PCB Net | Function / Notes (4-Wire 8-Bit SPI Mode II) |
| :---: | :--- | :--- | :--- |
| **1** | `LEDA` | `+5V_LED` | Backlight common anode (`+5 V`, 4 parallel LEDs, `V_f = 3.2 V`) |
| **2, 3, 4, 5** | `LED1K..LED4K` | `LCD_LED1K..4K` | Each via `100 Ω` 0603 (`R17..R20`, `C22775`, `18 mA/ch = 72 mA` total) -> `LCD_BL_K` (`Q1` `AO3400A` `C20917` Drain; Source=`GND`; Gate=`LCD_BL_OUT` w/ `R21 = 100 kΩ` PD) |
| **6** | `IM0` | `GND` | Interface Mode bit 0 = LOW |
| **7, 8, 9** | `IM1, IM2, IM3` | `+3V3_DIG` | Interface Mode bits 1–3 = HIGH (`IM[3:0] = 1110` -> 4-Wire 8-Bit SPI II) |
| **10** | `RESET` | `LCD_RST` | Active-LOW hardware reset from `J2.Pin7` (`GPIO22`) |
| **11–14** | `VSYNC, HSYNC, DOTCLK, DE` | `GND` | Unused RGB interface pins tied to `GND` |
| **15–32** | `DB17..DB0` | `GND` | Unused 18-bit parallel bus tied to `GND` |
| **33** | `SDO` | **NC** | Write-only SPI; no-connect flag |
| **34** | `SDI` | `LCD_MOSI` | HSPI MOSI from `J2.Pin3` (`GPIO13`) |
| **35** | `RD` | `+3V3_DIG` | **MUST be tied HIGH** in 4-wire SPI mode |
| **36** | `WR(D/C)` | `LCD_DC` | Data/Command select from `J2.Pin6` (`GPIO21`) |
| **37** | `D/C(SCL)` | `LCD_SCK` | HSPI Clock from `J2.Pin4` (`GPIO14`) |
| **38** | `CSX` | `LCD_CS` | Active-LOW Chip Select from `J2.Pin5` (`GPIO15`) |
| **39** | `TE` | **NC** | Tearing effect unused |
| **40, 41, 42** | `VDDI, VDDI, VCI` | `+3V3_DIG` | Logic/analog 3.3 V supply + local `C29 (10 µF 0805)` + `C30, C31 (2× 100 nF 0603)` |
| **43, 48–50, MP** | `GND`, `MP` | `GND` | Ground & mechanical retention tabs |
| **44–47** | `XR, YD, XL, YU` | **NC** | Resistive touch unused (no-touch panel) |

---

## 3. ESP32-A1S (V2.3 ES8388) 38-Pin Summary (`U6`, Main PCB DNP)

| Pin | Name | Net | Pin | Name | Net |
| :-: | :--- | :--- | :-: | :--- | :--- |
| **1** | `GND` | `GND` | **38** | `GND` | `GND` |
| **2** | `3V3` | `+3V3_CODEC` | **37** | `RXD0` | `ESP_RXD0` |
| **3** | `IO39/VN` | NC | **36** | `TXD0` | `ESP_TXD0` |
| **4** | `IO36/VP` | NC | **35** | `EN` | `ESP_EN` |
| **5** | `IO34` | `EXP_INT` | **34** | `IO21` | `LCD_DC` |
| **6** | `IO0` | `ESP_IO0` (`470 Ω` MCLK iso) | **33** | `IO22` | `LCD_RST` |
| **7** | `IO14` | `LCD_SCK` | **32** | `IO19` | `FS_SW` |
| **8** | `IO12` | **STRICTLY NC** (`MTDI`) | **31** | `IO23` | `I2C_SCL` (`ES8388 + TCA9555`) |
| **9** | `IO13` | `LCD_MOSI` | **30** | `IO18` | `I2C_SDA` (`ES8388 + TCA9555`) |
| **10** | `IO15` | `LCD_CS` (`10 kΩ` PU) | **29** | `IO5` | **STRICTLY NC** (`I2S_BCK`) |
| **11** | `IO2` | `IO2_RGB` (`10 kΩ` PD) | **28** | `HPOUTR/ROUT2` | NC |
| **12** | `IO4` | `LCD_BL_CTRL` (`10 kΩ` PD) | **27** | `HPOUTL/LOUT2` | NC |
| **13–18** | `HBIAS/MIC*` | NC | **26** | `SPOLN` | `SPOLN` (LOUT1 → `R23`) |
| **19** | `GND` | `GND` | **25** | `NC` | NC |
| — | — | — | **24** | `SPORN` | `SPORN` (ROUT1 → `R24`) |
| — | — | — | **23** | `NC` | NC |
| — | — | — | **22** | `LINEINL` | `LINEINL` (LIN2 ← `R21/C28`) |
| — | — | — | **21** | `LINEINR` | `LINEINR` (RIN2 ← `R22/C29`) |
| — | — | — | **20** | `GND` | `GND` |

---

## 4. Unified UI `TCA9555PWR` (`U1`, `C465732`, 7-Bit I2C `0x20`) 16-Bit Map

*Locked bit-for-bit to `firmware/include/board_config.h` (`NUM_ENCODERS = 5`). All 15 active lines have `10 kΩ` PU (`R2..R16`, `C25804`) to `+3V3_DIG` + `10 nF` debounce (`C4..C18`, Basic `C57112`) to `GND`.*

| Port / Bit | Pin | Signal | Hardware Control | Port / Bit | Pin | Signal | Hardware Control |
| :--- | :-: | :--- | :--- | :--- | :-: | :--- | :--- |
| `P0.0` (Bit 0) | 4 | `ENC0_A` | `SW5` (MAIN Clicky, left of LCD) Quad A | `P1.0` (Bit 8) | 13 | `ENC2_SW` | `SW2` (Param 2 Smooth) Push SW |
| `P0.1` (Bit 1) | 5 | `ENC0_B` | `SW5` (MAIN Clicky, left of LCD) Quad B | `P1.1` (Bit 9) | 14 | `ENC3_A` | `SW3` (Param 3 Smooth) Quad A |
| `P0.2` (Bit 2) | 6 | `ENC0_SW` | `SW5` (MAIN Clicky, left of LCD) Push SW | `P1.2` (Bit 10) | 15 | `ENC3_B` | `SW3` (Param 3 Smooth) Quad B |
| `P0.3` (Bit 3) | 7 | `ENC1_A` | `SW1` (Param 1 Smooth) Quad A | `P1.3` (Bit 11) | 16 | `ENC3_SW` | `SW3` (Param 3 Smooth) Push SW |
| `P0.4` (Bit 4) | 8 | `ENC1_B` | `SW1` (Param 1 Smooth) Quad B | `P1.4` (Bit 12) | 17 | `ENC4_A` | `SW4` (Param 4 Smooth) Quad A |
| `P0.5` (Bit 5) | 9 | `ENC1_SW` | `SW1` (Param 1 Smooth) Push SW | `P1.5` (Bit 13) | 18 | `ENC4_B` | `SW4` (Param 4 Smooth) Quad B |
| `P0.6` (Bit 6) | 10 | `ENC2_A` | `SW2` (Param 2 Smooth) Quad A | `P1.6` (Bit 14) | 19 | `ENC4_SW` | `SW4` (Param 4 Smooth) Push SW |
| `P0.7` (Bit 7) | 11 | `ENC2_B` | `SW2` (Param 2 Smooth) Quad B | `P1.7` (Bit 15) | 20 | `R1 (10k)` | Spare tied to `GND` via `R1` |

---

## 5. Unified 21-LED Addressable RGB Index Map (`GPIO2`, 800 kbps GRB)

*Pinout note for BOTH `SK6812-B` and `SK6812-EC20`: `1=VDD`, `2=DOUT`, `3=GND (corner chamfer/notch — diagonally OPPOSITE Pin 1 dot!)`, `4=DIN`.*

| Firmware Index | PCB & Ref | Functional Name | Part (LCSC) | Optical Role |
| :---: | :--- | :--- | :--- | :--- |
| **`0`** | Main `D6` | `LED_ACT` | `SK6812-B` (`C5380881`, Econ OK) | Super-bright Activated Status under `Bivar PLP5-2-750` pipe (toe center) |
| **`1..4`** | UI `D1..D4` | `LED_M1..M4` | `SK6812-EC20` (`C2909058`) | `SW5` (`ENC0` MAIN, left of LCD) Halo Ring — tracks **Effect Category Color** |
| **`5..8`** | UI `D5..D8` | `LED_P1_1..4` | `SK6812-EC20` (`C2909058`) | `SW1` (`ENC1` Param 1) Halo Ring — tracks **Active Knob Bank Color** |
| **`9..12`** | UI `D9..D12` | `LED_P2_1..4` | `SK6812-EC20` (`C2909058`) | `SW2` (`ENC2` Param 2) Halo Ring — tracks **Active Knob Bank Color** |
| **`13..16`** | UI `D13..D16` | `LED_P3_1..4` | `SK6812-EC20` (`C2909058`) | `SW3` (`ENC3` Param 3) Halo Ring — tracks **Active Knob Bank Color** |
| **`17..20`** | UI `D17..D20` | `LED_P4_1..4` | `SK6812-EC20` (`C2909058`) | `SW4` (`ENC4` Param 4) Halo Ring — tracks **Active Knob Bank Color** (`D20.DOUT = NC`) |
