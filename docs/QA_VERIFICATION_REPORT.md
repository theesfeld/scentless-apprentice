# Scentless Apprentice — Independent Final QA & Manufacturing Verification Report

**Audit Date:** 2026-12-24  
**Auditor:** Independent Final QA & Manufacturing Verification Auditor (`qa-auditor`)  
**Repository:** `/home/antigravity/theesfeld/scentless-apprentice`  
**Overall Verdict:** **PASS (7/7 Verification Gates Passed; 3 Legacy Root PCB Files Cleaned Up; 2 Non-Blocking Advisory Notes Logged)**

---

## Executive Summary — Gate Pass/Fail Matrix

Every deliverable was programmatically verified by executing independent validation commands directly against the repository artifacts (zero assumptions from prior reports).

| # | Verification Gate | Status | Key Quantitative Evidence |
|---|---|---|---|
| **1** | **Cleanliness & Zero Legacy Contamination** | **PASS** *(after cleanup)* | Removed 3 leftover unrouted KiCad 10 root PCB files (`FAB/PCB/scentless-apprentice.{kicad_pcb,dsn,ses}`). Confirmed `CAD/1590BB-lid.dxf`, `*.blend1`, and `FAB/RENDERS/_textures_tmp/` absent. **0 matches** for `Metal Zone` / `MT2` across `FAB/PCB/`, `CAD/`, `BOM/`, `firmware/`, all 4 PDFs, `.xlsx`, and `interactive-3d-preview.html`. |
| **2** | **Schematics, ERC & Visual Exports** | **PASS** | `scripts/verify_schematics_erc.py` exited `0`: Main (`106` parts, `91` nets, `388` wires) = **0 errors, 0 warnings**; UI (`61` parts, `39` nets, `205` wires) = **0 errors, 0 warnings**; **10/10** domain electrical invariants **PASS**. Both schematic PNGs valid via `PIL.Image.verify()`. |
| **3** | **PCBs, Live DRC, Gerbers & JLCPCB PCBA** | **PASS** | Saved `drc.rpt` **and** fresh live `pcbnew.WriteDRCReport()` both confirm **0 DRC errors, 0 unconnected pads, 0 footprint errors** on Main (4L, `81.0×82.5 mm`) and UI (2L, `82.0×24.0 mm`). Both Gerber ZIPs complete & non-empty (`13` + `12` files). `SCENTLESS APPRENTICE` verified on silkscreen. BOM↔CPL↔`schematics_bom.json` 100% matched (`105` Top Main, `56` UI = `54` Top + `2` Bottom), all LCSC `C\d+` valid. All 4 PCB PNGs valid. |
| **4** | **Mechanical CAD, STLs & 3D Clearance** | **PASS** | **11/11** STLs (`FAB/3D/` + `CAD/`) verified via `trimesh`: `is_watertight == True`, mm-scale bounding boxes, positive volumes (`249.28–52,329.19 mm³`). `CLEARANCE.txt` ends with `HITS 0`, `0` HIT lines, **16/16** `manifold3d` `0.000 mm³` boolean checks. All Tayda CSV/MD/DXF/PDF deliverables validated (`1590BB-uv-artwork.pdf`: PDF 1.7, `4` pages, `0` fonts, `RDG_WHITE` spot present). |
| **5** | **Firmware Compilation (`esp32-a1s`)** | **PASS** | `/tmp/cadenv/bin/pio run -e esp32-a1s` succeeded in `1.97 s` with **0 errors**: RAM `11.5%` (`37,588 / 327,680 B`), Flash `45.3%` (`593,917 / 1,310,720 B`); `firmware.bin` (`594,528 B`), `bootloader.bin` (`17,568 B`), `partitions.bin` (`3,072 B`) present. |
| **6** | **Master BOMs & Distributor Upload CSVs** | **PASS** | `scentless-apprentice-bom.csv` (`97` rows, Sections A–E synced to `105` Main + `56` UI designators); `scentless-apprentice-bom.xlsx` loads cleanly in `openpyxl` (`6` tabs, `0` error literals); `digikey-upload.csv` (`15/15` valid `-ND` SKUs); `mouser-upload.csv` (`11/11` valid Mouser SKUs); `other-vendors-cart.md` (`148` lines). *(See Advisory Note A2 below.)* |
| **7** | **Blender Cycles Renders & Three.js 3D Preview** | **PASS** | **8/8** Cycles PNGs (`01-hero-closed.png`..`08-inside-cutaway.png`, `1280×720 RGBA`, `974–1,825 KB`) valid; `scentless-apprentice.blend` (`7,038,624 B`, `BLENDER-v400` header); `interactive-3d-preview.html` (`469,718 B`, JS passes `node --check` exit `0`) **byte-identical** (SHA-256 `9b8aab591f0f3376...`) to mirrored artifact copy. |

---

## Detailed Gate-by-Gate Evidence

### Gate 1 — Cleanliness & Zero Legacy Contamination

#### 1.1 Leftover / Scratch File Audit & Cleanup
- **Found & Removed during QA:**
  - `FAB/PCB/scentless-apprentice.kicad_pcb` (`203,034 B`, legacy KiCad 10.0 2-layer unrouted board) — **DELETED**
  - `FAB/PCB/scentless-apprentice.dsn` (`30,081 B`) — **DELETED**
  - `FAB/PCB/scentless-apprentice.ses` (`37,201 B`) — **DELETED**
- **Confirmed Absent:**
  - `CAD/1590BB-lid.dxf` — absent
  - `FAB/RENDERS/scentless-apprentice.blend1` — absent
  - `FAB/RENDERS/_textures_tmp/` — absent
  - Global scan `find . -maxdepth 4 \( -name '*.blend1' -o -name '*_textures_tmp*' -o -name '*.bak' -o -name '*-backups' -o -name '*~' \)` — **0 matches**

#### 1.2 Legacy Contamination Grep (`Metal Zone` / `MT2`)
```text
rg -i "metal\s*zone|mt2" FAB/PCB CAD BOM firmware
-> ZERO SUBSTRING MATCHES in FAB/PCB, CAD, BOM, firmware
```
- **Binary / Packaged Production Artifacts Checked Independently:**
  - `BOM/scentless-apprentice-bom.xlsx` (all 6 sheets, every cell via `openpyxl`): **0 matches**
  - `CAD/1590BB-drill.pdf`, `CAD/1590BB-uv-artwork.pdf`, `FAB/PCB/main/scentless-apprentice-main.pdf`, `FAB/PCB/ui/scentless-apprentice-ui.pdf` (via `pdftotext`): **0 matches**
  - `FAB/RENDERS/interactive-3d-preview.html`: **0 matches**
- *Informational note (non-production internal architecture doc):* `docs/BLACKSTOMP_PIN_CONTRACT.md` contains one generic pedagogical phrase comparing 6-knob page layouts (`"e.g., for a 6-knob distortion like Metal Zone / Big Muff Deluxe"`). Zero production, manufacturing, firmware, BOM, or UI artifacts contain any legacy reference.

---

### Gate 2 — Schematics, ERC & Visual Renders

**Command:** `/tmp/cadenv/bin/python3 scripts/verify_schematics_erc.py`  
**Exit Code:** `0`

```text
Schematic: FAB/PCB/main/scentless-apprentice-main.kicad_sch
Netlist:   FAB/PCB/main/scentless-apprentice-main.net
Components: 106 | Nets: 91 | Wires: 388 | NoConnects: 23
** ERC messages: 0  Errors 0  Warnings 0

Schematic: FAB/PCB/ui/scentless-apprentice-ui.kicad_sch
Netlist:   FAB/PCB/ui/scentless-apprentice-ui.net
Components: 61 | Nets: 39 | Wires: 205 | NoConnects: 1
** ERC messages: 0  Errors 0  Warnings 0

Domain Electrical Invariant Checks: PASS (10/10)
```

| Schematic Render PNG | Format & Resolution | Size | `PIL.Image.verify()` |
|---|---|---|---|
| `FAB/RENDERS/schematic-main.png` | PNG `3200×2263` `RGB` | `699,721 B` | **PASS** |
| `FAB/RENDERS/schematic-ui.png` | PNG `2800×1981` `RGB` | `528,466 B` | **PASS** |

---

### Gate 3 — PCBs, Live DRC, Gerbers & JLCPCB PCBA

#### 3.1 Board Geometry & Independent Live DRC Verification
Note: KiCad 7.0.11 `kicad-cli pcb` only exposes the `export` subcommand (CLI `pcb drc` was introduced in KiCad 8), so independent live DRC was executed directly via KiCad 7's native `pcbnew.WriteDRCReport()` API against both `.kicad_pcb` files in addition to parsing the saved `drc.rpt` files.

| Board | Layers & `Edge.Cuts` Size | Footprints / Tracks+Vias / Zones | Saved `drc.rpt` Errors / Unconnected / FP Errors | Live `pcbnew.WriteDRCReport` Errors / Unconnected / FP Errors | Non-Blocking Warnings |
|---|---|---|---|---|---|
| **Main** (`FAB/PCB/main/scentless-apprentice-main.kicad_pcb`) | 4L, `81.0×82.5 mm` (`81.05×82.55` w/ stroke) | `111` / `1,114` / `9` | **0 / 0 / 0** | **0 / 0 / 0** | `244` (`lib_footprint_issues`: 111, `silk_overlap`: 67, `silk_over_copper`: 48, `silk_edge_clearance`: 10, `isolated_copper`: 8) |
| **UI** (`FAB/PCB/ui/scentless-apprentice-ui.kicad_pcb`) | 2L, `82.0×24.0 mm` (`82.05×24.05` w/ stroke) | `63` / `780` / `2` | **0 / 0 / 0** | **0 / 0 / 0** | `303` saved / `297` live (`silk_overlap`: 199, `lib_footprint_issues`: 63, `silk_over_copper`: 20, `silk_edge_clearance`: 18, `track_dangling`: 3) |

#### 3.2 Gerber Archive & Silkscreen Audit
- **`FAB/PCB/main/scentless-apprentice-main-gerbers.zip`** (`159,456 B`, `13` files, **0 empty**, **0 missing layers**):
  - Copper: `F_Cu.gtl` (`71,734 B`), `In1_Cu.g2` (`127,226 B`), `In2_Cu.g3` (`81,215 B`), `B_Cu.gbl` (`155,983 B`)
  - Soldermask: `F_Mask.gts` (`16,490 B`), `B_Mask.gbs` (`2,398 B`)
  - Silkscreen: `F_Silkscreen.gto` (`215,154 B`, `4,138` vector `D01` strokes), `B_Silkscreen.gbo` (`9,880 B`, `153` strokes)
  - Paste & Outline: `F_Paste.gtp` (`15,178 B`), `Edge_Cuts.gm1` (`1,518 B`)
  - Drills & Job: `PTH.drl` (`2,082 B`), `NPTH.drl` (`512 B`), `job.gbrjob` (`3,532 B`)
  - Silkscreen text in `.kicad_pcb`: `SCENTLESS APPRENTICE` (Front & Back), `J1 PWR`, `J2 USB-C`, `J3 IN`, `J4 LCD`, `J5 UI`, `J6 SW`, `J7 OUT`, `U6 ESP32-A1S`, `LED0 ACT`.
- **`FAB/PCB/ui/scentless-apprentice-ui-gerbers.zip`** (`124,917 B`, `12` files, **0 empty**, **0 missing layers**):
  - Copper: `F_Cu.gtl` (`252,069 B`), `B_Cu.gbl` (`122,232 B`)
  - Soldermask: `F_Mask.gts` (`8,278 B`), `B_Mask.gbs` (`3,400 B`)
  - Silkscreen: `F_Silkscreen.gto` (`82,255 B`, `1,544` strokes), `B_Silkscreen.gbo` (`17,883 B`, `301` strokes)
  - Paste (Both Sides) & Outline: `F_Paste.gtp` (`6,838 B`), `B_Paste.gbp` (`1,965 B`), `Edge_Cuts.gm1` (`788 B`)
  - Drills & Job: `PTH.drl` (`1,800 B`), `NPTH.drl` (`394 B`), `job.gbrjob` (`2,730 B`)
  - Silkscreen text in `.kicad_pcb`: `SCENTLESS APPRENTICE UI`, `MAIN`, `P1`, `P2`, `P3`, `J1 P1`.

#### 3.3 JLCPCB PCBA BOM ↔ CPL ↔ Schematic Netlist Synchronization

| Board | BOM Lines | BOM Designators | CPL Rows | Top / Bottom Split | Excluded DNP Parts Verified Absent | Invalid LCSC #s | BOM↔CPL Diff | `schematics_bom.json` Diff |
|---|---|---|---|---|---|---|---|---|
| **Main** | `56` | `105` (`0` dups) | `105` (`0` dups) | `105` Top / `0` Bottom | `U6` (absent) | **0** (all `C\d+`) | **0** | **0** (`106` total = `105` PCBA + `U6`) |
| **UI** | `6` | `56` (`0` dups) | `56` (`0` dups) | `54` Top / `2` Bottom (`U1`, `C1`) | `SW1, SW2, SW3, SW4, J1` (absent) | **0** (all `C\d+`) | **0** | **0** (`61` total = `56` PCBA + 5 DNP) |

#### 3.4 PCB Visual Plot PNGs

| File | Format & Resolution | Size | `PIL.Image.verify()` |
|---|---|---|---|
| `FAB/RENDERS/pcb-main-front.png` | PNG `2200×2294` `RGB` | `457,430 B` | **PASS** |
| `FAB/RENDERS/pcb-main-back.png` | PNG `2200×2294` `RGB` | `192,814 B` | **PASS** |
| `FAB/RENDERS/pcb-ui-front.png` | PNG `2200×655` `RGB` | `462,319 B` | **PASS** |
| `FAB/RENDERS/pcb-ui-back.png` | PNG `2200×655` `RGB` | `188,695 B` | **PASS** |

---

### Gate 4 — Mechanical CAD, STLs & 3D Clearance

#### 4.1 Watertight Millimeter STL Verification (`trimesh`)

| STL File | Watertight | Volume (`mm³`) | Extents (`mm`) | Faces | Status |
|---|---|---|---|---|---|
| `CAD/tayda-1590bb-box.stl` | `True` | `52,329.19` | `119.50 × 30.00 × 94.00` | `4,542` | **PASS** |
| `CAD/tayda-1590bb-lid.stl` | `True` | `24,223.19` | `119.50 × 4.00 × 94.00` | `972` | **PASS** |
| `FAB/3D/chassis.stl` | `True` | `29,712.16` | `81.50 × 28.60 × 85.60` | `5,652` | **PASS** |
| `FAB/3D/lcd-clamp.stl` | `True` | `3,118.15` | `50.25 × 2.20 × 80.20` | `1,280` | **PASS** |
| `FAB/3D/rgb-collar-main.stl` | `True` | `1,006.86` | `23.73 × 11.65 × 23.73` | `3,528` | **PASS** |
| `FAB/3D/rgb-collar-param.stl` | `True` | `680.17` | `22.61 × 11.65 × 22.61` | `3,616` | **PASS** |
| `FAB/3D/rgb-collector-main.stl` | `True` | `463.87` | `23.73 × 10.45 × 23.73` | `2,040` | **PASS** |
| `FAB/3D/rgb-collector-param.stl` | `True` | `430.89` | `22.61 × 10.45 × 22.61` | `2,128` | **PASS** |
| `FAB/3D/rgb-halo-main.stl` | `True` | `542.98` | `23.20 × 2.20 × 23.20` | `1,488` | **PASS** |
| `FAB/3D/rgb-halo-param.stl` | `True` | `249.28` | `18.20 × 2.20 × 18.20` | `1,488` | **PASS** |
| `FAB/3D/rgb-optics-plate.stl` | `True` | `3,047.37` | `99.17 × 52.47 × 10.45` | `14,376` | **PASS** |

#### 4.2 Clearance & Tayda CNC / UV Deliverables
- **`CLEARANCE.txt`:** Final line = `HITS 0`; `0` `HIT` lines; **16/16** `OK   MESH ... 0.000 mm^3 overlap` exact 3D `manifold3d` boolean intersection checks verified.
- **`CAD/holes.csv`:** `4,490 B`, `27` feature rows (`< 40` Tayda CNC feature limit), full coordinate + pre-coat/post-coat drill schema.
- **`CAD/TAYDA_DRILL_AND_UV_GUIDE.md`:** `7,546 B`, present and complete.
- **`CAD/1590BB-top.dxf`:** `21,794 B`, parsed cleanly via `ezdxf` (`AC1024`, `39` modelspace entities).
- **`CAD/1590BB-walls.dxf`:** `19,635 B`, parsed cleanly via `ezdxf` (`AC1024`, `20` modelspace entities).
- **`CAD/1590BB-drill.pdf`:** `7,575 B`, `%PDF-1.3`, `1` page (`1190.55 × 841.89 pts` A3 1:1 template).
- **`CAD/1590BB-uv-artwork.pdf`:** `37,003 B`, `%PDF-1.7`, `4` pages (`255.118 × 327.402 pts`), **`0` fonts** (100% outlined vectors), **`RDG_WHITE` Separation color confirmed present**.

---

### Gate 5 — Firmware Compilation (`esp32-a1s`)

**Command:** `/tmp/cadenv/bin/pio run -e esp32-a1s` (in `firmware/`)  
**Result:** `========================= [SUCCESS] Took 1.97 seconds =========================` (Exit Code `0`, **0 errors**)

- **Toolchain / Dependencies:** `espressif32@6.9.0`, `framework-arduinoespressif32@3.20017.241212`, `TFT_eSPI@2.5.43`, `blackstomp@3.9.1-scentless`, `Wire@2.0.0`, `Preferences@2.0.0`.
- **Memory Usage:** RAM `11.5%` (`37,588 / 327,680 B`), Flash `45.3%` (`593,917 / 1,310,720 B`).
- **Build Artifacts Confirmed:**
  - `firmware/.pio/build/esp32-a1s/firmware.bin` (`594,528 B`)
  - `firmware/.pio/build/esp32-a1s/bootloader.bin` (`17,568 B`)
  - `firmware/.pio/build/esp32-a1s/partitions.bin` (`3,072 B`)

---

### Gate 6 — BOMs & Distributor Upload CSVs

- **`BOM/scentless-apprentice-bom.csv`:** `97` rows across 5 sections (`A`: 4, `B`: 6, `C`: 53 covering `105` unique Main SMT designators + PCB fab, `D`: 7 covering `56` unique UI SMT designators + PCB fab, `E`: 27 off-board parts).
- **`BOM/scentless-apprentice-bom.xlsx`:** Loads cleanly via `openpyxl` with all `6` tabs (`Summary & Cost` `32×6`, `Full Master BOM` `99×15`, `Off-Board Order Sheet` `39×15`, `Main PCBA (LCSC)` `55×14`, `UI PCBA (LCSC)` `9×14`, `Vendor Split` `29×9`); **0** formula error literals (`#REF!`, `#NAME?`, `#DIV/0!`, `#VALUE!`).
- **`BOM/digikey-upload.csv`:** **15/15** rows contain valid non-empty `-ND` Digi-Key SKUs (`PEC11R-4220F-S0024-ND`, `PEC11R-4020F-S0024-ND`, `492-1308-ND`, `36-233-ND`, `N145-ND`, `455-1710-ND`, `A100025-ND`, `455-1165-ND`, `455-3358-ND`, `455-2268-ND`, `455-2219-ND`, `455-2266-ND`, `455-3240-ND`, `36-29301-ND`, `RP968-ND`).
- **`BOM/mouser-upload.csv`:** **11/11** rows contain valid non-empty Mouser SKUs (`652-PEC11R-4220F-S24`, `652-PEC11R-4020F-S24`, `749-PLP5-2-750`, `534-233`, `306-PHR-8`, `306-ASPHSPH24K102`, `306-XHP-2`, `306-ASXHSXH22K152`, `502-12B`, `502-11`, `546-1590WMS100BK-EA`).
- **`BOM/other-vendors-cart.md`:** `13,767 B` (`148` lines), present and complete.

---

### Gate 7 — Blender Cycles Renders & Interactive Three.js 3D Preview

| Render / Preview Deliverable | Verification Result | Size |
|---|---|---|
| `FAB/RENDERS/01-hero-closed.png` | PNG `1280×720 RGBA` — `PIL.Image.verify()` **PASS** | `1,425,415 B` |
| `FAB/RENDERS/02-exploded-assembly.png` | PNG `1280×720 RGBA` — `PIL.Image.verify()` **PASS** | `974,413 B` |
| `FAB/RENDERS/03-bottom-open-battery.png` | PNG `1280×720 RGBA` — `PIL.Image.verify()` **PASS** | `1,098,998 B` |
| `FAB/RENDERS/04-knobs-rgb-closeup.png` | PNG `1280×720 RGBA` — `PIL.Image.verify()` **PASS** | `1,641,481 B` |
| `FAB/RENDERS/05-stomp-led-screen.png` | PNG `1280×720 RGBA` — `PIL.Image.verify()` **PASS** | `1,825,170 B` |
| `FAB/RENDERS/06-back-usbc-dc.png` | PNG `1280×720 RGBA` — `PIL.Image.verify()` **PASS** | `1,330,635 B` |
| `FAB/RENDERS/07-bracket-3d-parts.png` | PNG `1280×720 RGBA` — `PIL.Image.verify()` **PASS** | `1,287,357 B` |
| `FAB/RENDERS/08-inside-cutaway.png` | PNG `1280×720 RGBA` — `PIL.Image.verify()` **PASS** | `1,632,820 B` |
| `FAB/RENDERS/scentless-apprentice.blend` | Valid Blender 4.0 file (`BLENDER-v400` header) — **PASS** | `7,038,624 B` |
| `FAB/RENDERS/interactive-3d-preview.html` | Non-empty HTML, embedded JS passes `node --check` (exit `0`) — **PASS** | `469,718 B` |
| Mirrored Artifact Copy (`/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/df84258d-7bc8-478b-a41d-7f997205621d/scentless_apprentice_3d_preview.html`) | Exists, **byte-identical** (`sha256: 9b8aab591f0f3376...`) — **PASS** | `469,718 B` |

---

## Non-Blocking Advisory Notes for Manufacturing Handoff

1. **Advisory Note A1 — Non-Error PCB DRC Warnings:** Both PCBs have **0 DRC errors, 0 unconnected pads, and 0 footprint errors**. The remaining warnings are cosmetic/informational (`silk_overlap`, `silk_over_copper`, `silk_edge_clearance`, `lib_footprint_issues` on custom-generated footprints, `8` small `isolated_copper` pour islands on Main, and `3` short `0.55–2.65 mm` `track_dangling` Freerouting stubs on UI). JLCPCB automatically clips silkscreen over solder-mask openings, and none of these affect electrical connectivity (`unconnected = 0`).
2. **Advisory Note A2 — UI PCB Assembly Side & Outline Text in `BOM/scentless-apprentice-bom.csv` (Row 65) & `BOM/other-vendors-cart.md` (Line 57):** Those two descriptive BOM lines were authored prior to final UI PCB layout and still display `"Top SMT Assembly"` and `"80×23 mm"`. The actual locked production files (`FAB/PCB/ui/scentless-apprentice-ui-gerbers.zip`, `JLCPCB_CPL_ui.csv`, and `README.md`) are authoritative: **`82.0 × 24.0 mm`**, **Both-Sides (Top + Bottom) JLCPCB PCBA** (`54` Top placements + `2` Bottom placements: `U1` `TCA9555PWR` and `C1` `47 µF` electrolytic, with `B_Paste.gbp` included in the Gerber ZIP). When ordering on JLCPCB, always follow `JLCPCB_CPL_ui.csv` and select **Both Sides** SMT assembly for the UI board.

---

## Scope & Limits of Digital QA (Pre-Prototype Bench Gate)

This audit proves digital manufacturing readiness across ERC, DRC, Gerber completeness, BOM/CPL parity, watertight CAD geometry, 3D boolean clearance, and firmware compilation. Automated verification **cannot** prove physical enclosure casting tolerances, live thermal dissipation under 9 V / 18 V supply, analog audio noise floor / bypass switching click performance, or RGB diffuser brightness uniformity. Always caliper-verify the physical Tayda `A-5164` shell, confirm `ES8388` chip marking on the `ESP32-A1S V2.3` module, and bench-flash/audio-test both boards outside the enclosure before final drop-in assembly.
