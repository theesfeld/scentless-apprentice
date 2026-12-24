# Scentless Apprentice V2 — Independent Final QA & Release Gate Verification Report

**Audit Date:** 2026-12-24  
**Auditor:** Independent QA & Release Gate Auditor (`qa-auditor-v2`)  
**Repository:** `/home/antigravity/theesfeld/scentless-apprentice`  
**Architecture Baseline:** V2 — 5 Identical `Ø15.0 mm` Knobs (`4×` Live Smooth Param Knobs across top + `1×` Clicky Master Knob left of right-shifted 2.4" BuyDisplay `ER-TFT024-3` bare-glass SPI display), Unified 2-Layer Single-Sided Top-Only Front-Panel UI PCB, 4-Layer Top-Only Main PCB, 32-Feature Tayda 1590BB (`A-5880`) CNC + UV Enclosure.  
**Overall Verdict:** **PASS (8/8 Release Gates Passed; Minor `logs/` Cleanup & `BOM/other-vendors-cart.md` Polish Applied)**

---

## Executive Summary — 8-Gate Pass/Fail Matrix

Every deliverable was independently verified by executing live validation commands directly against the repository artifacts (zero reliance on prior reports).

| # | Release Gate | Status | Key Live-Verified Evidence |
|---|---|---|---|
| **1** | **Cleanliness, Zero Stale V1 Leaks & Zero Legacy Contamination** | **PASS** | `0` `*.blend1`, `_textures_tmp`, tracked `.pio`, stale `rgb-collector-main/param.stl`, `rgb-halo-main/param.stl`, or `BothSidesPCBA` folders. Removed stray untracked `logs/freerouting.log` and cleaned V1 phrasing in `BOM/other-vendors-cart.md`. **0 matches** for legacy (`Metal Zone`/`MT2`/`MT-2`) and stale V1 terms (`Waveshare`/`18366`/`The Void`/`17 LED`/`27 feature`/`Both-Sides`/`BothSides`/`rgb-collector-main`/`rgb-halo-main`) across `README.md`, `PACKAGES/`, `BOM/`, `CAD/`, `FAB/PCB/`, `firmware/`, all PDFs, `.xlsx`, and `interactive-3d-preview.html`. Enclosure SKU is `A-5880` everywhere (`A-5164` appears only in Tayda's `A-5164-CST-*` service SKUs and explicit bare-aluminum notes). |
| **2** | **KiCad 7 Schematics, ERC & Pin-Map Verification** | **PASS** | `scripts/verify_schematics_erc.py` exited `0`: Main (`106` parts, `91` nets, `388` wires, `23` NCs) = **0 errors, 0 warnings**; Unified UI (`82` parts, `60` nets, `350` wires, `7` NCs) = **0 errors, 0 warnings**; **11/11** domain electrical invariants **PASS**. Verified `J3` (`ER-TFT024-3` 50-pin FPC) 4-wire SPI II nets + `R17–R20` (`100 Ω`) → `Q1` (`AO3400A`) backlight sink + `U1` (`TCA9555PWR`, `C465732`) 16-bit map matches `firmware/include/board_config.h` bit-for-bit. |
| **3** | **Routed PCBs, Live DRC, Gerbers & Single-Sided PCBA CPL** | **PASS** | Saved `drc.rpt` (timestamps `>= .kicad_pcb`) **and** live `pcbnew.WriteDRCReport()` confirm **0 DRC errors, 0 unconnected pads, 0 footprint errors** on both Main (4L, `81.05×82.55 mm`) and UI (2L, `82.05×69.55 mm`). Both CPLs are **100% Top-only** (`105` Top / `0` Bottom Main; `75` Top / `0` Bottom UI). `J3` (`C202116`) verified at `Rotation = 90.0°` with Pad 1 Heel-Top `Y=35.75 < Pad 50 Y=60.25` and `MP.x=63.30 > 60.05`. Both Gerber ZIPs complete (`13` + `11` files, PTH + NPTH drills, **NO `B_Paste.gbp`**). |
| **4** | **Mechanical CAD, `CLEARANCE.txt` & Watertight STLs** | **PASS** | `CLEARANCE.txt` ends with **`HITS 0`**, `0` HIT lines, and **33/33 `manifold3d` `0.000 mm³` overlap** checks. All **8/8** `.stl` files in `CAD/` (`2`) and `FAB/3D/` (`6`) verified via `trimesh`: `is_watertight == True`, `volume > 0`, mm-scale extents (`18.20–119.50 mm`). |
| **5** | **Tayda CNC Drill (32 Features) & Tayda UV Print V2 PDFs** | **PASS** | `CAD/holes.csv` has **32 features** (`< 40` Tayda base cap), min circular pre-coat drill `Ø3.20 mm`, `H3..H7 = Ø7.60 mm`, `J_OUT/J_IN = Ø10.00 mm`, `W1` at `(+9.00, +3.50)` (`47.4×35.4 mm`, `R2.0`). All 5 UV PDFs (`SideA` `90.00×115.50 mm`, `SideB` `84.00×29.00 mm`, `SideC/E` `29.00×110.00 mm`, `1590BB-uv-artwork.pdf` `4` pages) verified via `pdfinfo`/`pdffonts`/stream scan: **PDF 1.7, `0` live fonts, `RDG_WHITE` spot + `WHITE`/`CMYK` OCGs present, `0` `DeviceRGB`/`rg`/`RG`**. |
| **6** | **Firmware Clean Build (`PlatformIO` `esp32-a1s`)** | **PASS** | Full clean rebuild (`pio run -e esp32-a1s -t clean && pio run -e esp32-a1s`) exited `0` (`[SUCCESS]` in `8.52 s`) with **0 errors, 0 compiler warnings**. RAM `12.0%` (`39,484 / 327,680 B`), Flash `45.5%` (`596,177 / 1,310,720 B`); `firmware.bin` (`596,784 B`), `bootloader.bin` (`17,568 B`), `partitions.bin` (`3,072 B`) present. |
| **7** | **`PACKAGES/` Integrity & BOM Sync** | **PASS** | `scripts/build_packages.py` exited `0` with **100% `[PASS]`** across all 6 stops (`23` SHA-256 verified fabrication/BOM copies + `7` guides/checklists). `BOM/scentless-apprentice-bom.csv` (`99` rows), 6-tab `.xlsx` (`0` formula errors, `0` stale hits), `BOM/digikey-upload.csv` (`15` rows, `0` blanks, `0` unmatched), and `BOM/mouser-upload.csv` (`11` rows, `0` blanks, `0` unmatched) are 100% synchronized. |
| **8** | **Visual Sanity, 16-PNG Parity & Three.js 3D Preview** | **PASS** | All **16/16** PNGs in `FAB/RENDERS/` pass `PIL.Image.verify()` and are **byte-identical (SHA-256 16/16 MATCH)** to the artifact `renders/` directory. `scentless-apprentice.blend` (`7,925,960 B`, `BLENDER-v400`) valid. `FAB/RENDERS/interactive-3d-preview.html` (`484,690 B`) passes `node --check` (exit `0`) on all embedded JS and is **byte-identical** (`sha256: 69993d0fd9575954...`) to the mirrored artifact copy. |

---

## Detailed Gate-by-Gate Evidence

### Gate 1 — Cleanliness, Zero Stale V1 Leaks & Zero Legacy Contamination

#### 1.1 Working Tree & Artifact Hygiene
- **Confirmed Absent:** `*.blend1`, `_textures_tmp`, tracked `.pio/` files, `rgb-collector-main.stl`, `rgb-collector-param.stl`, `rgb-halo-main.stl`, `rgb-halo-param.stl`, `UI-PCB-2Layer-TopAndBottom-PCBA`, `01B-UI-Board-2Layer-BothSidesPCBA`.
- **Cleaned During V2 QA Audit:**
  - Deleted stray untracked Freerouting log directory `logs/freerouting.log`.
  - Cleaned a historical V1 comparison sentence (`"Replaces the V1 Waveshare module..."`) and duplicated `pdfman` text in `BOM/other-vendors-cart.md` (Lines 16 & 39).

#### 1.2 Legacy & Stale V1 Grep Sweep
- **Production Tree (`README.md`, `PACKAGES/`, `BOM/`, `CAD/`, `FAB/PCB/`, `firmware/`):**
  - Legacy patterns (`Metal Zone`, `\bMT2\b`, `MT-2`): **0 matches**.
  - Stale V1 patterns (`Waveshare`, `18366`, `The Void`, `17 LED`, `17-LED`, `27 feature`, `27-feature`, `Both-Sides`, `BothSides`, `rgb-collector-main`, `rgb-halo-main`, `rgb-collector-param`, `rgb-halo-param`): **0 matches**.
  - Enclosure SKU check (`A-5164`): Every matte-black enclosure line specifies **`A-5880`** (`$8.99`); `A-5164` appears strictly in Tayda's official `A-5164-CST-DR1` / `A-5164-CST-UV1` / `UVB` / `UVC` / `UVE` service SKUs and explicit clarification notes that `A-5164` is the bare unfinished aluminum base shell.
- **Binary / Packaged Files Independently Inspected:**
  - `BOM/scentless-apprentice-bom.xlsx` (all 6 sheets, every cell via `openpyxl`): **0 matches**.
  - All 8 PDFs (`CAD/1590BB-drill.pdf`, `CAD/1590BB-uv-Side{A,B,C,E}.pdf`, `CAD/1590BB-uv-artwork.pdf`, `FAB/PCB/{main,ui}/scentless-apprentice-{main,ui}.pdf` via `pdftotext`): **0 matches**.
  - `FAB/RENDERS/interactive-3d-preview.html`: **0 matches**.
- *Note on Historical Research Docs (`docs/`):* Earlier V1 trade-study notes in `docs/PARTS_RESEARCH.md` and `docs/RGB_OPTICS_SPEC.md` retain historical V1 option comparisons; all production files (`README.md`, `PACKAGES/`, `BOM/`, `CAD/`, `FAB/`, `firmware/`) are 100% V2-clean.

---

### Gate 2 — KiCad 7 Schematics, ERC & Electrical Netlist Verification

**Command:** `/tmp/cadenv/bin/python3 scripts/verify_schematics_erc.py` (Exit Code `0`)  
*(Note: KiCad 7.0.11 `kicad-cli sch` exposes `export` only; `kicad-cli sch erc` was introduced in KiCad 8, so `scripts/verify_schematics_erc.py` executes native `kicad-cli sch export netlist` + full KiCad ERC matrix + footprint pad audit + domain electrical invariants.)*

```text
Schematic: FAB/PCB/main/scentless-apprentice-main.kicad_sch
Netlist:   FAB/PCB/main/scentless-apprentice-main.net
Components: 106 | Nets: 91 | Wires: 388 | NoConnects: 23
** ERC messages: 0  Errors 0  Warnings 0

Schematic: FAB/PCB/ui/scentless-apprentice-ui.kicad_sch
Netlist:   FAB/PCB/ui/scentless-apprentice-ui.net
Components: 82 | Nets: 60 | Wires: 350 | NoConnects: 7
** ERC messages: 0  Errors 0  Warnings 0

Domain Electrical Invariant Checks: PASS (11/11)
```

#### 2.1 `ER-TFT024-3` 4-Wire SPI II Net Audit (`J3`, `Hirose FH12-50S-0.5SH(55)`, `C202116`)
Independently parsed from `FAB/PCB/ui/scentless-apprentice-ui.net`:
- **Backlight Anode & Cathode Sink:** `J3.1 = +5V_LED`; `J3.2..J3.5 = /LCD_LED1K../LCD_LED4K` → `R17..R20` (`100 Ω` `0603`, `C22775`) → `/LCD_BL_K` → `Q1.3` (`AO3400A` Drain, `C20917`), `Q1.1 = /LCD_BL_OUT` (with `R21 = 100 kΩ` pull-down to `GND`), `Q1.2 = GND`.
- **Power & Mode Straps:** `J3.6, 11..32, 43, 48, 49, 50, MP = GND`; `J3.7, 8, 9, 35, 40, 41, 42 = +3V3_DIG` (`IM[3:0] = 4-wire SPI II`).
- **SPI Signals:** `J3.10 = /LCD_RST`, `J3.34 = /LCD_MOSI`, `J3.36 = /LCD_DC`, `J3.37 = /LCD_SCK`, `J3.38 = /LCD_CS`.
- **Unused / No-Connect Pins:** `J3.33, 39, 44..47` cleanly isolated.

#### 2.2 `TCA9555PWR` (`U1`, `C465732`) ↔ `firmware/include/board_config.h` Bit-for-Bit Parity

| `U1` Pin | Port Bit | UI Netlist (`scentless-apprentice-ui.net`) | `firmware/include/board_config.h` | Status |
|---|---|---|---|---|
| `1` | `/INT` | `/EXP_INT` | `PIN_EXP_INT = 34` | **MATCH** |
| `2, 3, 21` | `A1, A2, A0` | `GND, GND, GND` (`0x20`) | `TCA9555PWR @ 0x20` | **MATCH** |
| `4, 5, 6` | `P0.0..P0.2` | `/ENC0_A`, `/ENC0_B`, `/ENC0_SW` | `EXP_BIT_ENC0_{A,B,SW} = 0, 1, 2` | **MATCH** |
| `7, 8, 9` | `P0.3..P0.5` | `/ENC1_A`, `/ENC1_B`, `/ENC1_SW` | `EXP_BIT_ENC1_{A,B,SW} = 3, 4, 5` | **MATCH** |
| `10, 11, 13` | `P0.6, P0.7, P1.0` | `/ENC2_A`, `/ENC2_B`, `/ENC2_SW` | `EXP_BIT_ENC2_{A,B,SW} = 6, 7, 8` | **MATCH** |
| `14, 15, 16` | `P1.1..P1.3` | `/ENC3_A`, `/ENC3_B`, `/ENC3_SW` | `EXP_BIT_ENC3_{A,B,SW} = 9, 10, 11` | **MATCH** |
| `17, 18, 19` | `P1.4..P1.6` | `/ENC4_A`, `/ENC4_B`, `/ENC4_SW` | `EXP_BIT_ENC4_{A,B,SW} = 12, 13, 14` | **MATCH** |
| `20` | `P1.7` | `Net-(U1-P17)` → `R1` (`10 kΩ`, `C25804`) → `GND` | `EXP_BIT_SPARE = 15` (`EXP_CONFIG_PORT1 = 0xFF`) | **MATCH** |
| `22, 23, 24, 12` | `SCL, SDA, VCC, GND` | `/I2C_SCL`, `/I2C_SDA`, `+3V3_DIG`, `GND` | `PIN_I2C_SCL=23`, `PIN_I2C_SDA=18` | **MATCH** |

---

### Gate 3 — KiCad 7 Routed PCBs, Live DRC, Gerbers & Single-Sided PCBA CPL

#### 3.1 Board Geometry & Independent Live DRC (`pcbnew.WriteDRCReport()`)
Both saved `drc.rpt` files are newer than their `.kicad_pcb` files (`rpt >= pcb: True`), and fresh live `pcbnew.WriteDRCReport()` runs match identically:

| Board | Layers & `Edge.Cuts` Size | Footprints / Tracks+Vias / Zones | Live DRC Errors / Unconnected / FP Errors | Non-Blocking Warnings |
|---|---|---|---|---|
| **Main** (`FAB/PCB/main/scentless-apprentice-main.kicad_pcb`) | 4L, `81.05×82.55 mm` | `111` / `1,114` / `9` | **0 / 0 / 0** | `237` (`lib_footprint_issues`: 111, `silk_overlap`: 60, `silk_over_copper`: 48, `silk_edge_clearance`: 10, `isolated_copper`: 8) |
| **UI** (`FAB/PCB/ui/scentless-apprentice-ui.kicad_pcb`) | 2L, `82.05×69.55 mm` | `86` / `1,092` / `2` | **0 / 0 / 0** | `324` (`silk_overlap`: 199, `lib_footprint_issues`: 86, `silk_over_copper`: 31, `silk_edge_clearance`: 8) |

#### 3.2 100% Single-Sided Top-Only PCBA CPL & `J3` Orientation Verification
- **Main CPL (`FAB/PCB/main/pcba/JLCPCB_CPL_main.csv`):** `105` rows = **`105` Top / `0` Bottom** (`U6` DNP). BOM↔CPL diff = `0`, BOM↔`schematics_bom.json` diff = `0`, `0` invalid LCSC `#`s.
- **UI CPL (`FAB/PCB/ui/pcba/JLCPCB_CPL_ui.csv`):** `75` rows = **`75` Top / `0` Bottom** (`J1`, `J2`, `SW1–SW5` DNP). BOM↔CPL diff = `0`, BOM↔`schematics_bom.json` diff = `0`, `0` invalid LCSC `#`s.
- **`J3` (`Hirose FH12-50S-0.5SH(55)`, `C202116`) Live Footprint & CPL Geometry Check:**
  - Layer: `F.Cu` (`Top`), Center: `(61.900, 48.000) mm`, CPL: `Mid X = 61.9000mm`, `Mid Y = -48.0000mm`, **`Rotation = 90.0°`**.
  - Pad 1 (Heel-Top): `(60.05, 35.75)` < Pad 50: `(60.05, 60.25)` (`Y_1 < Y_50` verified!).
  - Mounting Pads `MP`: `(63.30, 33.85)` and `(63.30, 62.15)` (`MP.x = 63.30 > 60.05` — entry faces `+Z` toward glass edge for 180° FPC return!).

#### 3.3 Gerber Archive Completeness & No `B_Paste.gbp`
- **`FAB/PCB/main/scentless-apprentice-main-gerbers.zip`:** `13` non-empty files (`F_Cu`, `In1_Cu`, `In2_Cu`, `B_Cu`, `F_Mask`, `B_Mask`, `F_Paste`, `F_Silkscreen`, `B_Silkscreen`, `Edge_Cuts`, `PTH.drl`, `NPTH.drl`, `job.gbrjob`), **`has B_Paste = False`**.
- **`FAB/PCB/ui/scentless-apprentice-ui-gerbers.zip`:** `11` non-empty files (`F_Cu`, `B_Cu`, `F_Mask`, `B_Mask`, `F_Paste`, `F_Silkscreen`, `B_Silkscreen`, `Edge_Cuts`, `PTH.drl`, `NPTH.drl`, `job.gbrjob`), **`has B_Paste = False`**.
- **Silkscreen Verification:** Main carries `SCENTLESS APPRENTICE` (`F`/`B`), `J1 PWR`..`J7 OUT`, `U6 ESP32-A1S`, `LED0 ACT`; UI carries `SCENTLESS APPRENTICE UI V2`, `MAIN`, `P1`..`P4`, `J1 UI P1`, `J2 LCD P1`, `J3 FPC 50P (P1 TOP)`.

---

### Gate 4 — Mechanical CAD, `CLEARANCE.txt` & Watertight STLs

- **`CLEARANCE.txt`:** Final line = **`HITS 0`**, `0` `HIT` lines, **33/33 `manifold3d` exact boolean volume checks = `0.000 mm^3 overlap`**.
- **Independent `trimesh` Watertightness & Bounds Audit (8/8 STLs PASS):**

| STL File | Watertight | Volume (`mm³`) | Extents (`mm`) | Shells | Faces | Status |
|---|---|---|---|---|---|---|
| `CAD/tayda-1590bb-box.stl` | `True` | `52,124.05` | `119.50 × 30.00 × 94.00` | `1` | `5,202` | **PASS** |
| `CAD/tayda-1590bb-lid.stl` | `True` | `24,223.19` | `119.50 × 4.00 × 94.00` | `1` | `972` | **PASS** |
| `FAB/3D/chassis.stl` | `True` | `28,112.10` | `81.50 × 28.60 × 85.70` | `1` | `6,234` | **PASS** |
| `FAB/3D/lcd-clamp.stl` | `True` | `3,488.27` | `42.00 × 4.80 × 58.30` | `1` | `220` | **PASS** |
| `FAB/3D/rgb-collar.stl` | `True` | `680.17` | `22.61 × 11.65 × 22.61` | `2` | `3,616` | **PASS** |
| `FAB/3D/rgb-collector.stl` | `True` | `430.89` | `22.61 × 10.45 × 22.61` | `1` | `2,128` | **PASS** |
| `FAB/3D/rgb-halo.stl` | `True` | `249.28` | `18.20 × 2.20 × 18.20` | `1` | `1,488` | **PASS** |
| `FAB/3D/rgb-optics-plate.stl` | `True` | `3,400.86` | `118.61 × 46.40 × 10.45` | `10` | `18,080` | **PASS** |

---

### Gate 5 — Tayda CNC Drill (32 Features) & Tayda UV Print V2 PDFs

- **`CAD/holes.csv`:** **32 features** (`< 40` base cap), minimum circular pre-coat drill **`Ø3.20 mm`**:
  - Encoders `H3..H7`: all **`Ø7.60 mm`** (`H3=(-30.0, 40.0)`, `H4=(-10.0, 40.0)`, `H5=(10.0, 40.0)`, `H6=(30.0, 40.0)`, `H7=(-31.0, 3.5)`).
  - Audio Jacks: `J_OUT` (Side C, `(-1.5, -38.0)`) = **`Ø10.00 mm`**, `J_IN` (Side E, `(1.5, -38.0)`) = **`Ø10.00 mm`**.
  - LCD Window `W1` (Side A): **`(+9.00, +3.50)`**, `47.4 × 35.4 mm`, `R2.0 mm`.
- **Supporting CAD Files:** `CAD/1590BB-top.dxf` (`AC1024`, `46` entities), `CAD/1590BB-walls.dxf` (`AC1024`, `20` entities), `CAD/1590BB-drill.pdf` (PDF 1.3, `1` page A3 `1190.55×841.89 pts`).
- **Tayda UV Print V2 PDFs (`pdfinfo`, `pdffonts`, decompressed stream inspection):**

| PDF File | PDF Ver | Pages | Dimensions (`mm`) | Live Fonts | `RDG_WHITE` Spot | `WHITE`/`CMYK` OCGs | `DeviceRGB` / `rg`/`RG` | Status |
|---|---|---|---|---|---|---|---|---|
| `CAD/1590BB-uv-SideA.pdf` | `1.7` | `1` | `90.00 × 115.50` | `0` | `True` | `True / True` | `False / 0` | **PASS** |
| `CAD/1590BB-uv-SideB.pdf` | `1.7` | `1` | `84.00 × 29.00` | `0` | `True` | `True / True` | `False / 0` | **PASS** |
| `CAD/1590BB-uv-SideC.pdf` | `1.7` | `1` | `29.00 × 110.00` | `0` | `True` | `True / True` | `False / 0` | **PASS** |
| `CAD/1590BB-uv-SideE.pdf` | `1.7` | `1` | `29.00 × 110.00` | `0` | `True` | `True / True` | `False / 0` | **PASS** |
| `CAD/1590BB-uv-artwork.pdf` | `1.7` | `4` | `90.00 × 115.50` (p1) | `0` | `True` | `True / True` | `False / 0` | **PASS** |

---

### Gate 6 — Firmware Clean Compile (`PlatformIO` `esp32-a1s`)

**Command:** `/tmp/cadenv/bin/pio run -e esp32-a1s -t clean && /tmp/cadenv/bin/pio run -e esp32-a1s` (in `firmware/`)  
**Result:** `[SUCCESS]` (`8.52 s`, Exit Code `0`), **0 compiler errors, 0 compiler warnings**.
- **Dependencies:** `espressif32@6.9.0`, `framework-arduinoespressif32@3.20017.241212`, `TFT_eSPI@2.5.43`, `blackstomp@3.9.1-scentless`, `Wire@2.0.0`, `Preferences@2.0.0`.
- **Memory Usage:** RAM `12.0%` (`39,484 / 327,680 B`), Flash `45.5%` (`596,177 / 1,310,720 B`).
- **Binaries Verified:** `firmware.bin` (`596,784 B`), `bootloader.bin` (`17,568 B`), `partitions.bin` (`3,072 B`).

---

### Gate 7 — `PACKAGES/` Integrity & BOM Sync

- **`scripts/build_packages.py` Live Run:** **11/11 automated stop checks `[PASS]`** (`23` SHA-256 verified fabrication/BOM copies + `7` guides/checklists across Stops 1A, 1B, 2, 3, 4, 5, 6).
- **Master BOM (`BOM/scentless-apprentice-bom.csv`):** `99` lines across Sections A–E; synced 1:1 with `FAB/PCB/schematics_bom.json` (`106` Main + `82` Unified UI = `188` schematic instances; `180` Top-Only SMT).
- **Excel Workbook (`BOM/scentless-apprentice-bom.xlsx`):** Loads cleanly in `openpyxl` with all `6` tabs (`Summary & Cost` `32×6`, `Full Master BOM` `101×15`, `Off-Board Order Sheet` `36×15`, `Main PCBA (LCSC)` `55×14`, `UI PCBA (LCSC)` `14×14`, `Vendor Split` `29×9`), **0 formula error literals**.
- **Distributor Upload CSVs:**
  - `BOM/digikey-upload.csv`: `15` rows, exact headers (`Digi-Key Part Number`, `Manufacturer Part Number`, `Quantity`, `Customer Reference`), **`0` blank cells**, **`0` unmatched rows** vs. Master BOM.
  - `BOM/mouser-upload.csv`: `11` rows, exact headers (`Mouser Part Number`, `Manufacturer Part Number`, `Quantity`, `Customer Part Number`), **`0` blank cells**, **`0` unmatched rows** vs. Master BOM.

---

### Gate 8 — Visual Sanity, 16-PNG Parity & Three.js 3D Preview

- **16/16 PNG Verification (`PIL.Image.verify()` + SHA-256 Parity vs. Artifact `renders/`):** **16/16 PASS, 0 mismatches** (`01-hero-closed.png`..`08-inside-cutaway.png` `1280×720 RGBA`, `cad-drill-template.png` `2977×2105`, `cad-uv-artwork.png` `851×1092`, `pcb-main-{front,back}.png` `2200×2294`, `pcb-ui-{front,back}.png` `2200×1876`, `schematic-main.png` `2400×1697`, `schematic-ui.png` `2400×1697`).
- **Blender Scene:** `FAB/RENDERS/scentless-apprentice.blend` (`7,925,960 B`, valid `BLENDER-v400` header).
- **Interactive 3D Viewer:** `FAB/RENDERS/interactive-3d-preview.html` (`484,690 B`) passes `node --check` (exit `0`, clean) on all embedded JS and is **byte-identical** (`sha256: 69993d0fd9575954...`) to the mirrored artifact copy `scentless_apprentice_3d_preview.html`.

---

## Non-Blocking Advisory Notes & Pre-Prototype Bench Scope

1. **Non-Error PCB DRC Warnings:** Both PCBs have **0 DRC errors, 0 unconnected pads, and 0 footprint errors**. Remaining warnings are strictly cosmetic/library metadata (`silk_overlap`, `silk_over_copper`, `silk_edge_clearance`, `lib_footprint_issues` on custom-generated footprints, and `8` tiny `isolated_copper` pour islands on Main). JLCPCB automatically clips silkscreen over solder-mask openings, and none affect electrical connectivity.
2. **Scope of Digital QA (Bench Verification Required Before Box-Up):** Digital verification proves ERC, DRC, Gerber/CPL parity, watertight STL geometry, `0.000 mm³` boolean clearance, Tayda CNC/UV PDF compliance, and firmware compilation. Always caliper-verify the physical Tayda `A-5880` casting, confirm `ES8388` chip marking on the external `ESP32-A1S V2.3` module, dry-fit the 180° `ER-TFT024-3` FPC into `J3` (gold contacts DOWN, Pin 1 at Heel-Top), and bench-flash/audio-test both boards outside the enclosure prior to final drop-in assembly.
