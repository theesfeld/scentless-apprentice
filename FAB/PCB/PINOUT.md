# Scentless Apprentice — Connector Pinouts, Wire Harnesses & IC Maps

Quick-reference bench guide for PCB layout, cable crimping, enclosure wiring, and firmware debugging. Every pin matches `FAB/PCB/main/scentless-apprentice-main.net`, `FAB/PCB/ui/scentless-apprentice-ui.net`, `CAD/pcb_mechanical_interface.json`, and `firmware/include/board_config.h` **100%**.

---

## 1. Main PCB Off-Board & Inter-Board Headers

### `J1` (`J_PWR`) — 9 V DC Jack & Battery Harness (`JST B5B-XH-A`, 2.50 mm, `C157991`)
*Main PCB locked location: `KiCad (64.50, 19.50) mm` (Heel-Right beside DC jack notch).*

| Pin | Net Name | Harness Destination | Notes |
| :-: | :--- | :--- | :--- |
| **1** | `VIN_RAW_IN` | DC Jack **Outer Sleeve (`+9 V` common)** | Feeds `F1` (`1.5 A` PPTC) -> `D1` TVS -> `Q1` reverse-polarity P-MOSFET |
| **2** | `BAT_SW_POS` | DC Jack **Switched NC lug** | Internally bridged on PCB to Pin 4 (`BAT_POS_IN`); opens when DC plug inserted |
| **3** | `GND` | DC Jack **Center Pin (`0 V`)** | Standard Boss center-negative ground |
| **4** | `BAT_SW_POS` | 9 V Battery Snap **Red (`+`)** | Mechanical DC-priority switch (0 V diode drop on battery!) |
| **5** | `BAT_NEG` | 9 V Battery Snap **Black (`-`)** | **ISOLATED FROM PCB GND!** Routed on PCB solely to `J3` Pin 2 (`IN_RING`) |

### `J3` (`J_IN`) — 1/4" TRS Input Jack (`JST B3B-XH-A`, 2.50 mm, `C144394`)
*Main PCB locked location: `KiCad (76.00, 73.50) mm` (Toe-Right beside Input TRS jack).*

| Pin | Net Name | Jack Lug | Notes |
| :-: | :--- | :--- | :--- |
| **1** | `IN_TIP` | Input TRS **Tip** | Guitar signal (`Z_in = 0.991 MΩ` via `10 MΩ \|\| 1.1 MΩ`, RFI + `BAT54S` ESD) |
| **2** | `BAT_NEG` | Input TRS **Ring** | Connects to `J1` Pin 5; TS guitar plug shorts Ring->Sleeve (`GND`) to turn on battery |
| **3** | `GND` | Input TRS **Sleeve** | Chassis & analog ground reference |

### `J7` (`J_OUT`) — 1/4" TS Output Jack (`JST B2B-XH-A`, 2.50 mm, `C158012`)
*Main PCB locked location: `KiCad (5.00, 73.50) mm` (Toe-Left beside Output TS jack).*

| Pin | Net Name | Jack Lug | Notes |
| :-: | :--- | :--- | :--- |
| **1** | `OUT_TIP` | Output TS **Tip** | `0.000 V DC` (`C31 = 22 µF` DC blocker + `100 kΩ` anti-pop + `470 Ω` protection) |
| **2** | `GND` | Output TS **Sleeve** | Output ground return |

### `J6` (`J_SW`) — Momentary Footswitch (`JST S2B-PH-SM4-TB`, 2.00 mm, `C295747`)
*Main PCB locked location: `KiCad (27.50, 79.00) mm` (Toe-Left, 18 mm from Lehle/LMS switch).*

| Pin | Net Name | Destination | Notes |
| :-: | :--- | :--- | :--- |
| **1** | `Net-(J6-Pin_1)` | Footswitch Lug 1 | `1 kΩ` series (`R40`) -> `FS_SW` (`GPIO19` w/ `10 kΩ` PU + `100 nF` debounce) |
| **2** | `GND` | Footswitch Lug 2 | Active-LOW momentary press (`MP` tabs also tied to `GND`) |

### `J4` (`J_LCD`) — Waveshare 2.4" ILI9341 LCD (`JST S8B-PH-SM4-TB`, 2.00 mm, `C265121`)
*Main PCB locked location: `KiCad (5.25, 51.50) mm` (directly beneath Waveshare `18366` PH2.0 cable exit — **exact 1:1 pinout**, plug Waveshare's included 8-pin PH2.0 cable straight in!).*

| Pin | Waveshare `18366` Pin | Main Net | ESP32-A1S GPIO / Pin | Notes |
| :-: | :--- | :--- | :--- | :--- |
| **1** | `VCC` | `+3V3_DIG` | — | 3.3 V logic & LCD power |
| **2** | `GND` | `GND` | — | Ground (`MP` tabs also `GND`) |
| **3** | `DIN` (MOSI) | `LCD_MOSI` | `GPIO13` (Pin 9) | HSPI MOSI (`40 MHz`) |
| **4** | `CLK` (SCK) | `LCD_SCK` | `GPIO14` (Pin 7) | HSPI SCK |
| **5** | `CS` | `LCD_CS` | `GPIO15` (Pin 10) | `10 kΩ` PU (`R38`) keeps `MTDO` HIGH at boot |
| **6** | `DC` | `LCD_DC` | `GPIO21` (Pin 34) | Data/Command select |
| **7** | `RST` | `LCD_RST` | `GPIO22` (Pin 33) | Hardware LCD reset |
| **8** | `BL` | `LCD_BL_OUT` | `GPIO4` (Pin 12) via `Q4/Q5` | Active-HIGH 20 kHz PWM; `10 kΩ` PD (`R31`) = dark at boot |

### `J5` (`J_UI`, Main) ↔ `J1` (`J_MAIN`, Top UI) — Inter-Board 8-Pin JST-PH Cable
*Straight 1:1 8-pin PH2.0 jumper (~15–25 mm): Main `S8B-PH-SM4-TB` (`KiCad (6.50, 21.00)` on `F.Cu`) ↔ UI `B8B-PH-K-S` (`KiCad (7.00, 21.50)` hand-soldered on `B.Cu` facing down).*

| Pin | Main `J5` Net | UI `J1` Net | Direction | Function |
| :-: | :--- | :--- | :---: | :--- |
| **1** | `+5V_LED` | `+5V_LED` | Main → UI | Filtered 5 V RGB power (behind `FB1` + `470 µF`; `47 µF` local on UI) |
| **2** | `+3V3_DIG` | `+3V3_DIG` | Main → UI | 3.3 V digital power for `TCA9555PWR` & encoder pull-ups |
| **3** | `GND` | `GND` | Shared | Power/LED ground return (1 of 2) |
| **4** | `GND` | `GND` | Shared | Signal/I2C ground return (2 of 2) |
| **5** | `I2C_SDA` | `I2C_SDA` | Bidir | Shared I2C Data (`GPIO18`, `4.7 kΩ` PU `R35` on Main) |
| **6** | `I2C_SCL` | `I2C_SCL` | Main → UI | Shared I2C Clock (`GPIO23`, `4.7 kΩ` PU `R36` on Main) |
| **7** | `EXP_INT` | `EXP_INT` | UI → Main | Active-LOW open-drain interrupt (`GPIO34`, `10 kΩ` PU `R37` on Main) |
| **8** | `RGB_DATA_5V_CHAIN` | `RGB_DATA_5V_CHAIN` | Main → UI | **5 V `DOUT` from Main `D6 (LED_ACT [0])`** → UI `D1 (LED_M1 [1]) DIN` |

### `J2` (`J_USB`) — USB-C Port (`HRO TYPE-C-31-M-12`, `C165948`)
*Main PCB locked location: `KiCad (22.50, 1.88) mm` (`1.80 mm` mouth overhang at Heel back wall).*
- `A4/B4/A9/B9` = `VBUS_5V` (OR'd via `D4` `SS34` into `+5V_BUS`)
- `A5 (CC1)` -> `R9 (5.1 kΩ 1%)` -> `GND`; `B5 (CC2)` -> `R10 (5.1 kΩ 1%)` -> `GND` (independent!)
- `A6+B6 (D+)` & `A7+B7 (D-)` -> `U3 (USBLC6-2SC6)` -> `U4 (CH340C)` (`3.3 V` mode, `V3+VCC = +3V3_DIG`) -> `220 Ω` (`R11/R12`) -> `ESP_RXD0`/`ESP_TXD0` + auto-flash `Q2/Q3` (`R16 = 1 kΩ` MCLK isolator on `IO0`).

---

## 2. ESP32-A1S (V2.3 ES8388) 38-Pin Summary (`U6`, DNP)

| Pin | Name | Net | Pin | Name | Net |
| :-: | :--- | :--- | :-: | :--- | :--- |
| **1** | `GND` | `GND` | **38** | `GND` | `GND` |
| **2** | `3V3` | `+3V3_CODEC` | **37** | `RXD0` | `ESP_RXD0` |
| **3** | `IO39/VN` | NC | **36** | `TXD0` | `ESP_TXD0` |
| **4** | `IO36/VP` | NC | **35** | `EN` | `ESP_EN` |
| **5** | `IO34` | `EXP_INT` | **34** | `IO21` | `LCD_DC` |
| **6** | `IO0` | `ESP_IO0` (`1 kΩ` MCLK iso) | **33** | `IO22` | `LCD_RST` |
| **7** | `IO14` | `LCD_SCK` | **32** | `IO19` | `FS_SW` |
| **8** | `IO12` | **STRICTLY NC** (`MTDI`) | **31** | `IO23` | `I2C_SCL` (`ES8388 + TCA9555`) |
| **9** | `IO13` | `LCD_MOSI` | **30** | `IO18` | `I2C_SDA` (`ES8388 + TCA9555`) |
| **10** | `IO15` | `LCD_CS` (`10 kΩ` PU) | **29** | `IO5` | **STRICTLY NC** (`I2S_BCK`) |
| **11** | `IO2` | `IO2_RGB` (`10 kΩ` PD) | **28** | `HPOUTR` | NC |
| **12** | `IO4` | `LCD_BL_CTRL` (`10 kΩ` PD) | **27** | `HPOUTL` | NC |
| **13–18** | `HBIAS/MIC*` | NC | **26** | `SPOLN` | `SPOLN` (LOUT1 → `R23`) |
| **19** | `GND` | `GND` | **25** | `NC` | NC |
| — | — | — | **24** | `SPORN` | `SPORN` (ROUT1 → `R24`) |
| — | — | — | **23** | `NC` | NC |
| — | — | — | **22** | `LINEINL` | `LINEINL` (LIN2 ← `R21/C28`) |
| — | — | — | **21** | `LINEINR` | `LINEINR` (RIN2 ← `R22/C29`) |
| — | — | — | **20** | `GND` | `GND` |

---

## 3. Top UI `TCA9555PWR` (`U1`, 7-Bit I2C `0x20`) Bit Map

| Port / Bit | Pin | Signal | Hardware Control | Port / Bit | Pin | Signal | Hardware Control |
| :--- | :-: | :--- | :--- | :--- | :-: | :--- | :--- |
| `P0.0` | 4 | `ENC0_A` | `SW1` (Main Clicky) Quad A | `P1.0` | 13 | `ENC2_A` | `SW3` (Param 2 Smooth) Quad A |
| `P0.1` | 5 | `ENC0_B` | `SW1` (Main Clicky) Quad B | `P1.1` | 14 | `ENC2_B` | `SW3` (Param 2 Smooth) Quad B |
| `P0.2` | 6 | `ENC0_SW` | `SW1` (Main Clicky) Push SW | `P1.2` | 15 | `ENC2_SW` | `SW3` (Param 2 Smooth) Push SW |
| `P0.3` | 7 | `ENC1_A` | `SW2` (Param 1 Smooth) Quad A | `P1.3` | 16 | `ENC3_A` | `SW4` (Param 3 Smooth) Quad A |
| `P0.4` | 8 | `ENC1_B` | `SW2` (Param 1 Smooth) Quad B | `P1.4` | 17 | `ENC3_B` | `SW4` (Param 3 Smooth) Quad B |
| `P0.5` | 9 | `ENC1_SW` | `SW2` (Param 1 Smooth) Push SW | `P1.5` | 18 | `ENC3_SW` | `SW4` (Param 3 Smooth) Push SW |
| `P0.6` | 10 | `R1 (10k)` | Tied to `GND` (spare) | `P1.6` | 19 | `R3 (10k)` | Tied to `GND` (spare) |
| `P0.7` | 11 | `R2 (10k)` | Tied to `GND` (spare) | `P1.7` | 20 | `R4 (10k)` | Tied to `GND` (spare) |

---

## 4. Unified 17-LED Addressable RGB Index Map (`GPIO2`, 800 kbps GRB)

| Firmware Index | PCB & Ref | Functional Name | Part (LCSC) | Optical Role |
| :---: | :--- | :--- | :--- | :--- |
| **`0`** | Main `D6` | `LED_ACT` | `WS2812B-B-V6` (`C52941391`) | Super-bright Activated Status under `Bivar PLP5-2-750` pipe (toe center) |
| **`1..4`** | UI `D1..D4` | `LED_M1..M4` | `SK6812-EC20` (`C2909058`) | `SW1` (`ENC0` Main Selector) Halo Ring — tracks **Effect Category Color** |
| **`5..8`** | UI `D5..D8` | `LED_P1_1..4` | `SK6812-EC20` (`C2909058`) | `SW2` (`ENC1` Param 1) Halo Ring — tracks **Active Knob Bank Color** |
| **`9..12`** | UI `D9..D12` | `LED_P2_1..4` | `SK6812-EC20` (`C2909058`) | `SW3` (`ENC2` Param 2) Halo Ring — tracks **Active Knob Bank Color** |
| **`13..16`** | UI `D13..D16` | `LED_P3_1..4` | `SK6812-EC20` (`C2909058`) | `SW4` (`ENC3` Param 3) Halo Ring — tracks **Active Knob Bank Color** (`D16.DOUT = NC`) |
