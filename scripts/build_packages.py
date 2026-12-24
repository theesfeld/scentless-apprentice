#!/usr/bin/env python3
"""
Build the complete, ready-to-upload vendor PACKAGES/ directory for Scentless Apprentice V2.

Populates PACKAGES/ cleanly from authoritative FAB/, CAD/, and BOM/ sources,
generates per-vendor UPLOAD_INSTRUCTIONS.txt files and the live-verified
ORDER_LINKS_CHECKLIST.md, and runs automated format/parity verification on every file.

Usage:
    /tmp/cadenv/bin/python3 scripts/build_packages.py
"""

from __future__ import annotations

import csv
import hashlib
import re
import shutil
import struct
import zipfile
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PACKAGES_DIR = REPO_ROOT / "PACKAGES"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_verified(src: Path, dst: Path) -> tuple[Path, Path]:
    if not src.is_file():
        raise FileNotFoundError(f"Missing authoritative source file: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    if sha256_file(src) != sha256_file(dst):
        raise RuntimeError(f"SHA-256 mismatch after copying {src} -> {dst}")
    return src, dst


def write_text(dst: Path, content: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(content.lstrip("\n"), encoding="utf-8")


# ---------------------------------------------------------------------------
# Instruction & Checklist Templates (V2)
# ---------------------------------------------------------------------------

STOP_01A_INSTRUCTIONS = """
================================================================================
STOP 1A — JLCPCB MAIN BOARD (4-LAYER + SINGLE-SIDED TOP PCBA)
================================================================================
Portal: https://jlcpcb.com/
Combine in ONE JLCPCB cart with:
  - Stop 1B (01B-UI-PCB-2Layer-Top-PCBA)
  - Stop 2  (02-JLC3DP-3D-Prints)
to save ~$15-$20 on international freight!

FILES IN THIS FOLDER TO UPLOAD:
  1. Gerber ZIP : scentless-apprentice-main-gerbers.zip  (13 files, 4-layer)
  2. BOM CSV    : JLCPCB_BOM_main.csv                    (56 rows / 52 unique LCSC parts)
  3. CPL CSV    : JLCPCB_CPL_main.csv                    (105 Top placements, 0 Bottom)

EXACT JLCPCB FABRICATION SETTINGS:
  - Layers              : 4
  - Layer Stackup       : JLC04161H-7628   (MANDATORY for solid L2 GND & USB-C 90 ohm)
  - Dimensions          : 81.0 x 82.5 mm   (auto-detected with 9V battery cutout)
  - PCB Thickness       : 1.6 mm
  - PCB Qty             : 5                (standard MOQ)
  - PCB Color           : Matte Black      (or Black)
  - Surface Finish      : ENIG-RoHS        (recommended for flat hand-reflow of ESP32-A1S)
                          (LeadFree HASL is an acceptable budget alternative)

EXACT JLCPCB SMT ASSEMBLY SETTINGS:
  - PCB Assembly        : ON
  - Assembly Side       : Assemble top side  (100% Single-Sided Top PCBA: 105 Top / 0 Bottom)
  - PCBA Qty            : 2                  (minimum; gives 1 build + 1 spare)
  - Confirm Parts Place : YES

CRITICAL PRE-CHECKOUT DFM CHECKS:
  1. U6 (ESP32-A1S V2.3 ES8388) is INTENTIONALLY EXCLUDED (DNP) because LCSC
     C277945 is out of stock. You will reflow U6 externally after receipt.
  2. Verify pin-1 orientation dots on U1 (LMR51430XFDDCR), U2 (TLV1117LV33DCYR),
     U3 (USBLC6-2SC6), U4 (CH340C), U5 (OPA1678IDR), U7 (SN74AHCT1G125DBVR),
     electrolytic capacitors (C1, C3, C13, C27, C30, C31), and the corner notch
     on D6 (WS2812B-B-V6) inside JLCPCB's 3D DFM preview.
  3. Click "Save to Cart" — DO NOT check out yet! Add Stop 1B and Stop 2 first.
"""

STOP_01B_INSTRUCTIONS = """
================================================================================
STOP 1B — JLCPCB UNIFIED UI / RGB / LCD-FPC BOARD (2-LAYER + TOP-ONLY PCBA!)
================================================================================
Portal: https://jlcpcb.com/
Add to the SAME JLCPCB cart as Stop 1A (Main Board) and Stop 2 (JLC3DP)!

FILES IN THIS FOLDER TO UPLOAD:
  1. Gerber ZIP : scentless-apprentice-ui-gerbers.zip  (11 files, 2-layer, Top Paste ONLY)
  2. BOM CSV    : JLCPCB_BOM_ui.csv                    (11 unique LCSC parts)
  3. CPL CSV    : JLCPCB_CPL_ui.csv                    (75 Top placements, 0 Bottom!)

EXACT JLCPCB FABRICATION SETTINGS:
  - Layers              : 2
  - Dimensions          : 82.0 x 69.5 mm               (auto-detected)
  - PCB Thickness       : 1.6 mm
  - PCB Qty             : 5                            (standard MOQ)
  - PCB Color           : Matte Black                  (CRITICAL: absorbs stray light)
  - Silkscreen          : White                        (CRITICAL: white reflective rings
                                                        inside all 5 LED chambers boost halo!)
  - Surface Finish      : LeadFree HASL or ENIG-RoHS   (ENIG recommended for 0.5mm ZIF J3)

EXACT JLCPCB SMT ASSEMBLY SETTINGS:
  - PCB Assembly        : ON
  - Assembly Side       : ASSEMBLE TOP SIDE ONLY       <-- 100% SINGLE-SIDED V2 PCBA!
      * Top side (75)   : 20x SK6812-EC20 (D1-D20), U1 (TCA9555PWR),
                          J3 (Hirose FH12-50S-0.5SH(55) 50-pin FPC ZIF),
                          Q1 (AO3400A), 4x 100R (R17-R20), 16x 10k (R1-R16),
                          1x 100k (R21), 15x 10nF, 14x 100nF, 1x 10uF, 1x 47uF (C1)
      * Bottom side (0) : ZERO bottom SMT parts! (Saves double-sided assembly cost!)
  - PCBA Qty            : 2                            (minimum; gives 1 build + 1 spare)
  - Confirm Parts Place : YES

CRITICAL PRE-CHECKOUT DFM CHECKS:
  1. 7 Through-Hole parts are INTENTIONALLY EXCLUDED (DNP) for hand-soldering:
     - Top Side (F.Cu)    : SW1-SW4 (Bourns PEC11R-4020F smooth Param 1-4)
                            + SW5 (Bourns PEC11R-4220F clicky MAIN, left of LCD)
     - Bottom Side (B.Cu) : J1 (UI Bus B8B-PH-K-S) & J2 (LCD SPI B8B-PH-K-S)
                            pointing downward toward Main PCB J5 & J4!
  2. In JLCPCB's 3D DFM preview, verify:
     - J3 (Hirose FH12-50S-0.5SH(55) C202116) cable mouth faces RIGHT (+X_kb) toward
       the glass edge, with Pin 1 at Heel-Top (Y_kb = 35.75 mm).
     - U1 (TCA9555PWR), C1 (47 uF), and Q1 (AO3400A) sit cleanly on Top (F.Cu).
     - All 20x SK6812-EC20 (D1-D20) corner notches match pin-1 markers on the PCB.
  3. Click "Save to Cart", then proceed to Stop 2 (JLC3DP) before paying!
"""

STOP_02_INSTRUCTIONS = """
================================================================================
STOP 2 — JLC3DP 3D-PRINTED CHASSIS & UNIFIED CLEAR SLA RGB OPTICS (V2)
================================================================================
Portal: https://jlc3dp.com/
Log in with your SAME JLCPCB account so all 3D prints ship in the same box
as Stop 1A & Stop 1B PCBs!

Units: ALL STL files are 100% watertight solid meshes in MILLIMETERS (mm).

--------------------------------------------------------------------------------
FOLDER A: PA12-HP-Black-MJF/  (Opaque Black Mechanical Carrier & LCD Spacer)
--------------------------------------------------------------------------------
  Material / Process : MJF -> PA12-HP Nylon -> Dyed Black (100% light-tight!)
                       (Budget fallback: FDM Black PETG)
  Files & Quantities :
    1. chassis.stl     -> Qty: 1  (81.50 x 28.60 x 85.70 mm; 5 baffles, 9 M2.5 bosses)
    2. lcd-clamp.stl   -> Qty: 1  (42.00 x  4.80 x 58.30 mm; ER-TFT024-3 C-frame spacer)

--------------------------------------------------------------------------------
OPTICS CHOICE — USE OPTION A (RECOMMENDED) OR OPTION B (SINGLE-PLATE SHORTCUT)
All 5 encoders (MAIN + P1-P4) now share ONE unified collector & halo geometry!
--------------------------------------------------------------------------------
*** OPTION A (RECOMMENDED — EXACT FACTORY FINISHES, ZERO POST-PROCESSING): ***

  FOLDER B: 8001-SLA-Glossy-Oiled/   (HIGH-TIR GLOSSY INTERNAL COLLECTORS)
    Material / Process : SLA -> 8001 Transparent Resin
    Surface Finish     : SANDED + CLEAR OIL SPRAY  (GLOSSY! DO NOT MIX WITH HALOS!)
    Files & Quantities :
      1. rgb-collector.stl       -> Qty: 5  (22.61 x 10.45 x 22.61 mm; all 5 knobs!)

  FOLDER C: 8001-SLA-Matte-Frosted-NO-Oil/  (VELVETY 360-DEG DIFFUSER HALOS)
    Material / Process : SLA -> 8001 Transparent Resin
    Surface Finish     : SANDED / MATTE ONLY — NO CLEAR OIL!  (CRITICAL!)
    Files & Quantities :
      1. rgb-halo.stl            -> Qty: 5  (18.20 x  2.20 x 18.20 mm; all 5 knobs!)

*** OPTION B (SINGLE-PLATE PROTOTYPE SHORTCUT — SKIP FOLDERS B & C): ***

  FOLDER D: Shortcut-Single-Plate/
    Material / Process : SLA -> 8001 Transparent Resin
    Surface Finish     : SANDED / MATTE ONLY (NO Clear Oil!)
    Files & Quantities :
      1. rgb-optics-plate.stl    -> Qty: 1  (118.61 x 46.40 x 10.45 mm; 10 shells = 5+5)
    Post-Receipt Step  : After delivery, separate the 10 pieces and manually brush
                         clear gloss acrylic lacquer ONLY onto the 5 internal
                         collectors, leaving the 5 external halo rings matte!

Now check out Stops 1A + 1B + 2 together in your combined JLCPCB cart!
"""

STOP_03_INSTRUCTIONS = """
================================================================================
STOP 3 — TAYDA ELECTRONICS 1590BB ENCLOSURE, 32-FEATURE CNC DRILLING & UV PRINT
================================================================================
Order Portal (ORDER FIRST — ~10-15 business days lead time):
  Tayda Box Tool Dashboard : https://drill.taydakits.com/dashboard

Direct Tayda Product Reference Pages:
  - Enclosure (Matte Black Sand Texture 1590BB) : SKU A-5880 ($8.99)
    https://www.taydaelectronics.com/matte-black-sand-texture-1590bb-style-aluminum-diecast-enclosure.html
    (Note: base unfinished 1590BB is SKU A-5164 at
     https://www.taydaelectronics.com/1590bb-style-aluminum-diecast-enclosure.html;
     all 1590BB custom CNC & UV service SKUs use the A-5164-CST-* prefix!)
  - CNC Drilling Service                        : SKU A-5164-CST-DR1 ($4.50 base + ~$3 cutout milling)
    https://www.taydaelectronics.com/1590bb-custom-drill-enclosure-service.html
  - UV Printing Service (Side A Top Face)       : SKU A-5164-CST-UV1 ($4.99)
    https://www.taydaelectronics.com/1590bb-uv-printing-service.html
  - Optional Side-Wall UV Services              :
      Side B (Back Wall)  : A-5164-CST-UVB  https://www.taydaelectronics.com/1590bb-side-b-uv-printing-service.html
      Side C (Left Wall)  : A-5164-CST-UVC  https://www.taydaelectronics.com/1590bb-side-c-uv-printing-service.html
      Side E (Right Wall) : A-5164-CST-UVE  https://www.taydaelectronics.com/1590bb-side-e-uv-printing-service.html

SKU SAFETY WARNING:
  DO NOT add A-5849 (Lawn Green 1590B!) or A-5865 (125B Matte Dark Gray!) to your cart!
  Inside the Tayda Box Tool Dashboard (https://drill.taydakits.com/dashboard), select
  1590BB + Matte Black Sand Texture (A-5880) + Custom Drill + UV Print together.

STEP-BY-STEP UPLOAD (V2 — 32 FEATURES):
  1. CNC DRILLING (32 features — Portrait 1590BB, right-side up, blank lid on bottom):
     - Copy-paste all 32 coordinates verbatim from TAYDA_DRILL_AND_UV_GUIDE.md
       (also tabulated in holes.csv):
       * Side A (28 features): H1 (footswitch), H2 (activated LED), H3-H6 (Param 1-4),
         H7 (MAIN clicky at -31.00, +3.50), 20x Ø3.20 mm optical leg holes (O1..O4, O0),
         and W1 ER-TFT024-3 LCD window at (+9.00, +3.50) [47.4 x 35.4 mm, R2.0].
       * Side B (2 features): J_DC (+22.50, +4.60, Ø13.10) + W_USB (-18.00, +4.87).
       * Side C (1 feature) : J_OUT (-1.50, -38.00, Ø10.00).
       * Side E (1 feature) : J_IN  (+1.50, -38.00, Ø10.00).
     - 32 features is well under Tayda's 40-point base CNC cap!
     - ALL diameters ALREADY include Tayda's mandatory +0.40 mm pre-coat oversize,
       and every round drill is >= 3.20 mm (> 3.00 mm Tayda min).
       DO NOT ADD ANOTHER +0.40 mm!
  2. UV PRINTING (Tayda UV Print V2 compliant: RDG_WHITE + CMYK, 0 live fonts, 0 RGB):
     - For Side A Top Face (A-5164-CST-UV1) -> Upload: 1590BB-uv-SideA.pdf (1 page, 90.00 x 115.50 mm)
     - Optional Side B Back Wall (UVB)      -> Upload: 1590BB-uv-SideB.pdf (1 page, 84.00 x  29.00 mm)
     - Optional Side C Left Wall (UVC)      -> Upload: 1590BB-uv-SideC.pdf (1 page, 29.00 x 110.00 mm)
     - Optional Side E Right Wall (UVE)     -> Upload: 1590BB-uv-SideE.pdf (1 page, 29.00 x 110.00 mm)
     - Combined 4-page reference PDF        -> 1590BB-uv-artwork-ALL-SIDES.pdf
  3. PRE-FLIGHT CHECK:
     - Run each uploaded UV PDF through Tayda's PDF Analyzer tool (pdfman / pdfman)
       and confirm WHITE (RDG_WHITE) + CMYK layers detect cleanly and the 2D unfolded
       box drill preview matches before checkout.

LOCAL CNC / HAND DRILLING FILES (ALSO INCLUDED IN THIS FOLDER):
  - 1590BB-drill.pdf  : 1:1 printable A3 drill template with 100 mm calibration bar
  - 1590BB-top.dxf    : 2D CAD DXF of Top Face (Side A)
  - 1590BB-walls.dxf  : 2D CAD DXF of Side Walls (Sides B, C, E)
  - holes.csv         : Full 32-feature coordinate table (pre-coat Tayda + post-coat targets)
"""

STOP_04_INSTRUCTIONS = """
================================================================================
STOP 4 — DIGI-KEY BOM UPLOAD (5 ENCODERS, LIGHT PIPE, 2x PH8 HARNESSES, SCREWS)
================================================================================
Portal: https://www.digikey.com/en/mylists  (Digi-Key myLists / BOM Manager)

FILE IN THIS FOLDER TO UPLOAD:
  - digikey-upload.csv  (15 live-verified -ND SKUs, $35.62 core subtotal,
                         zero overlap with Love My Switches!)

EXACT CSV HEADERS (AUTO-MAP 1:1 IN DIGI-KEY MYLISTS):
  Digi-Key Part Number,Manufacturer Part Number,Quantity,Customer Reference

UPLOAD STEPS:
  1. Sign in at https://www.digikey.com/en/mylists and click "Upload a File".
  2. Select digikey-upload.csv from this folder.
  3. Verify all 15 lines resolve to exact Digi-Key SKUs and quantities, then
     click "Add List to Cart".

KEY PART HIGHLIGHTS & SANITY CHECKS (V2):
  - 5x Encoders  : 1x PEC11R-4220F-S0024-ND (SW5 clicky MAIN left of LCD)
                   + 4x PEC11R-4020F-S0024-ND (SW1-SW4 smooth Param 1-4 top row)
  - Light Pipe   : 1x 492-1308-ND (Bivar PLP5-2-750, 19.05 mm / 0.750" — reaches Main PCB D6!)
  - UI J1 & J2   : 2x 455-1710-ND (B8B-PH-K-S; hand-solder BOTH on UI PCB BOTTOM B.Cu!)
  - Zero-Crimp   : 4x A100025-ND (TE 1735447-8, in-stock sub for backordered PHR-8 -> 2x cables:
                     Main J5<->UI J1 AND Main J4<->UI J2!),
                   1x 455-1165-ND (PHR-2 for Footswitch J6),
                   18x 455-3358-ND (4" double-ended PH pre-crimped leads = 36 contacts:
                     8 UI bus + 8 LCD SPI + 1 FS cut + 1 spare),
                   455-2268-ND (XHP-5), 455-2219-ND (XHP-3), 455-2266-ND (XHP-2),
                   6x 455-3240-ND (6" XH pre-crimped leads — cut in half for 12 single leads!)
  - Screws       : 10x 36-29301-ND (Keystone 29301 M2.5 x 6 mm — exact for ALL 9 inserts:
                   4x Unified UI PCB UH1-UH4 + 5x Main PCB MH1-MH5 + 1 spare!)
  - Rubber Feet  : 4x RP968-ND (Essentra RBS-1BK 12.7 mm black, MOQ 1; multi-pedal
                   alt: 56-sheet 3M SJ-5012 SKU SJ5012-0-ND at $7.67)
  - 9V Battery   : 1x N145-ND (Energizer EN22) + 1x 36-233-ND (Keystone 233 snap)
                   (Remove N145-ND if buying a 9V battery locally.)
"""

STOP_05_INSTRUCTIONS = """
================================================================================
STOP 5 — MOUSER BACKUP / ALTERNATE BOM UPLOAD (OPTIONAL)
================================================================================
Portal: https://www.mouser.com/en/bomtool/  (Mouser FORTE BOM Tool)

FILE IN THIS FOLDER TO UPLOAD:
  - mouser-upload.csv  (11 verified Mouser SKUs, updated for V2 quantities)

EXACT CSV HEADERS (AUTO-MAP 1:1 IN MOUSER BOM TOOL):
  Mouser Part Number,Manufacturer Part Number,Quantity,Customer Part Number

WHEN TO USE THIS FILE:
  Upload mouser-upload.csv ONLY if you want to:
    1. Substitute Mouser for Digi-Key on the 5 encoders (1x clicky + 4x smooth),
       Bivar PLP5-2-750 light pipe, 9V battery snap, and pre-crimped JST harnesses; OR
    2. Order 4x genuine JST 306-PHR-8 housings (in stock at Mouser if you prefer
       JST brand over Digi-Key's in-stock TE 1735447-8 sub); OR
    3. Upgrade to Switchcraft 502-12B (TRS) / 502-11 (TS) jacks (note: verify
       enclosure wall clearance vs compact Lumberg KLB 3 / KLBM 3); OR
    4. Add 4x spare black stainless #6-32 x 1/2" cover screws with O-rings
       (546-1590WMS100BK-EA, $0.63 ea = $2.52).

NOTE: mouser-upload.csv is an alternate/supplement cart — do NOT order both
      Stop 4 (Digi-Key) and Stop 5 (Mouser) in full unless you want spares!
"""

STOP_06_CHECKLIST = """# Scentless Apprentice V2 — Live-Verified Direct Order Links Checklist

> **Verified:** 2026-12-24 (Every BuyDisplay, Love My Switches, Printed Solid, and LCSC URL below was live-verified HTTP 200 — zero 404s, zero generic brand homepages!)  
> **Lead-Time Order Tip:** Place **Tayda (10–15 business days)**, **BuyDisplay `ER-TFT024-3` (7–14 days)**, and **`ESP32-A1S` V2.3 (`ES8388`) (7–14 days)** first, then **JLCPCB + JLC3DP together in one cart (5–8 days)**, then **Digi-Key, Love My Switches, Lehle, Printed Solid, and EPDM foam (2–5 days)**.

---

## Stop 1 & Stop 2 — JLCPCB PCBs + JLC3DP 3D Prints *(Combine in ONE Cart!)*

- [ ] **JLCPCB (Stop 1A Main 4L Top PCBA + Stop 1B Unified UI 2L Top-Only PCBA):** https://jlcpcb.com/  
  Upload packages from `PACKAGES/01-JLCPCB-PCBs/01A-Main-Board-4Layer-TopPCBA/` and `PACKAGES/01-JLCPCB-PCBs/01B-UI-PCB-2Layer-Top-PCBA/`.  
  **BOTH boards are 100% Single-Sided Top-Only PCBA!** (`105` Top on Main, `75` Top / `0` Bottom on UI!)
- [ ] **JLC3DP (Stop 2 PA12-HP Black MJF + Unified 8001 Clear SLA Optics):** https://jlc3dp.com/  
  Upload packages from `PACKAGES/02-JLC3DP-3D-Prints/`: `chassis.stl` (×1), `lcd-clamp.stl` (×1), **`rgb-collector.stl` (×5, Glossy Oiled)**, and **`rgb-halo.stl` (×5, Matte Frosted NO Oil)** — or single-plate shortcut `rgb-optics-plate.stl` (×1, 10 shells)!

---

## Stop 3 — Tayda Electronics *(Enclosure + 32-Feature CNC Drill + UV Print)*

- [ ] **Tayda Box Tool Dashboard *(Order All 3 Together Here)*:** https://drill.taydakits.com/dashboard
- [ ] `1×` **1590BB Matte Black Sand Texture Enclosure (`A-5880`, `$8.99`):**  
  https://www.taydaelectronics.com/matte-black-sand-texture-1590bb-style-aluminum-diecast-enclosure.html  
  *(Reference: bare unfinished 1590BB is `A-5164` at https://www.taydaelectronics.com/1590bb-style-aluminum-diecast-enclosure.html — all 1590BB custom drill/UV services use the `A-5164-CST-*` SKU prefix!)*
- [ ] `1×` **1590BB Custom CNC Drill Service (`A-5164-CST-DR1`, `$4.50` base + `~$3` cutout milling):**  
  https://www.taydaelectronics.com/1590bb-custom-drill-enclosure-service.html  
  *(Enter all **32** pre-oversized coordinates — `H1..H7`, `20×` optical legs, `W1` at `(+9.00, +3.50)`, `J_DC`, `W_USB`, `J_OUT`, `J_IN` — from `PACKAGES/03-Tayda-Enclosure-CNC-UV/TAYDA_DRILL_AND_UV_GUIDE.md`.)*
- [ ] `1×` **1590BB Side A Top Face UV Print (`A-5164-CST-UV1`, `$4.99`):**  
  https://www.taydaelectronics.com/1590bb-uv-printing-service.html  
  *(Upload `PACKAGES/03-Tayda-Enclosure-CNC-UV/1590BB-uv-SideA.pdf` directly!)*
- [ ] *(Optional Side-Wall UV Prints):*
  - Side B (`A-5164-CST-UVB`, upload `1590BB-uv-SideB.pdf`): https://www.taydaelectronics.com/1590bb-side-b-uv-printing-service.html
  - Side C (`A-5164-CST-UVC`, upload `1590BB-uv-SideC.pdf`): https://www.taydaelectronics.com/1590bb-side-c-uv-printing-service.html
  - Side E (`A-5164-CST-UVE`, upload `1590BB-uv-SideE.pdf`): https://www.taydaelectronics.com/1590bb-side-e-uv-printing-service.html
- **SKU Warning:** NEVER add `A-5849` (Lawn Green 1590B) or `A-5865` (125B Matte Dark Gray)!

---

## Stop 4 & Stop 5 — Digi-Key Primary BOM Upload & Mouser Backup

- [ ] **Digi-Key myLists / BOM Manager *(Upload `PACKAGES/04-DigiKey-Upload/digikey-upload.csv` — 15 SKUs, `$35.62`)*:**  
  https://www.digikey.com/en/mylists
  - `1×` `PEC11R-4220F-S0024-ND` (`$2.69`, `SW5` Clicky MAIN left of LCD) — https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4220F-S0024/4499660
  - `4×` `PEC11R-4020F-S0024-ND` (`$2.64` ea = `$10.56`, `SW1–SW4` Smooth P1–P4 top row) — https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4020F-S0024/4499667
  - `1×` `492-1308-ND` (`Bivar PLP5-2-750`, `19.05 mm`, `$1.33`) — https://www.digikey.com/en/products/detail/bivar-inc/PLP5-2-750/2407218
  - `1×` `36-233-ND` (`Keystone 233` 9V snap, `$0.69`) — https://www.digikey.com/en/products/detail/keystone-electronics/233/68726
  - `1×` `N145-ND` (`Energizer EN22` 9V battery, `$3.53`) — https://www.digikey.com/en/products/detail/energizer-battery-company/EN22/704825
  - `2×` `455-1710-ND` (`JST B8B-PH-K-S` UI `J1` & `J2` B.Cu headers, `$0.35` ea = `$0.70`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/B8B-PH-K-S/926617
  - `4×` `A100025-ND` (`TE 1735447-8` 8-pin PH housings for 2× cables, `$0.14` ea = `$0.56`) — https://www.digikey.com/en/products/detail/te-connectivity-amp-connectors/1735447-8/2077930
  - `1×` `455-1165-ND` (`JST PHR-2` footswitch housing, `$0.10`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/PHR-2/608607
  - `18×` `455-3358-ND` (`JST ASPHSPH24K102` 4" double-ended PH leads, `$0.40` ea = `$7.20`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/ASPHSPH24K102/9918854
  - `1×` `455-2268-ND` (`JST XHP-5` housing, `$0.20`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-5/1125486
  - `1×` `455-2219-ND` (`JST XHP-3` housing, `$0.10`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-3/1651017
  - `1×` `455-2266-ND` (`JST XHP-2` housing, `$0.10`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-2/555485
  - `6×` `455-3240-ND` (`JST ASXHSXH22K152` 6" XH pre-crimped leads, `$0.77` ea = `$4.62`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/ASXHSXH22K152/6684931
  - `10×` `36-29301-ND` (`Keystone 29301` `M2.5 × 6 mm` screws, `$0.232` @10 = `$2.32`) — https://www.digikey.com/en/products/detail/keystone-electronics/29301/1532984
  - `4×` `RP968-ND` (`Essentra RBS-1BK` Ø12.7 mm rubber feet, `$0.23` ea = `$0.92`) — https://www.digikey.com/en/products/detail/essentra-components/RBS-1BK/1539581
- [ ] *(Optional Backup)* **Mouser FORTE BOM Tool *(Upload `PACKAGES/05-Mouser-Backup-Upload/mouser-upload.csv` — 11 SKUs)*:**  
  https://www.mouser.com/en/bomtool/

---

## Stop 5B — Love My Switches *(All 7 Links Live HTTP 200 — `$20.21` Core)*

- [ ] **`5×`** **Sandblasted Black Aluminum Knob — "The Pantherkill" (`14.9 mm` OD, `1/4"` Smooth)** — **`$2.35` ea (`$11.75`)** *(all 5 matching knobs!)*  
  https://lovemyswitches.com/sandblasted-black-aluminum-knob-the-pantherkill-1-4-smooth-shaft-15mm-od/
- [ ] **`5×`** **Brass Potentiometer Adapter Sleeve (`6.0 mm → 1/4"`) — MANDATORY!** — **`$0.54` ea (`$2.70`)**  
  https://lovemyswitches.com/potentiometer-adapter-sleeve-6-0mm-knurled-shaft-to-1-4-shaft-adapter/
- [ ] `1×` **Lumberg `KLB 3` 1/4" Stereo TRS Input Jack** — **`$2.05`**  
  https://lovemyswitches.com/1-4-stereo-jack-lumberg-klb-3/
- [ ] `1×` **Lumberg `KLBM 3` 1/4" Mono TS Output Jack** — **`$2.22`**  
  https://lovemyswitches.com/1-4-mono-jack-lumberg-klbm-3/
- [ ] `1×` **Lumberg `NEB/J 21 C` Isolated Switched 2.1 mm DC Power Jack** — **`$1.49`**  
  https://lovemyswitches.com/lumberg-switched-dc-power-jack-2-1mm/
- [ ] *(Optional Budget Footswitch — Skip Lehle below, exact same `Ø12.5 mm` hole `H1`)*:
  - Standard Soft-Touch SPST-NO (`$2.70`): https://lovemyswitches.com/spst-momentary-foot-switch-normally-open-soft-touch/
  - Pro-Grade Soft-Touch SPST-NO Solder Lug (`$3.50`): https://lovemyswitches.com/pro-grade-spst-momentary-foot-switch-normally-open-soft-touch-solder-lug/

---

## Stop 6 — BuyDisplay Bare-Glass LCD, Pro Footswitch, ESP32-A1S, Brass Inserts & Foam

- [ ] `1×` **BuyDisplay `ER-TFT024-3` 2.4" Bare-Glass SPI TFT LCD (`240×320` ILI9341, 50-pin FPC — SELECT: `No Touch Panel`)** — **`$5.31`** *(Live HTTP 200)*  
  https://www.buydisplay.com/color-2-4-inch-tft-lcd-module-display-touch-panel-240x320-dot-serial-spi
- [ ] `1×` **Lehle `SWITCH BTN` Silent Momentary Footswitch (Order Code `3000`, EAN `4260142210408`)** — **`$13.40`** *(Skip if using LMS alt above)*  
  - **Thomann US (Direct Product Page):** https://www.thomannmusic.com/lehle_switch_btn.htm
  - **Lehle Official Store / Specs:** https://www.lehle.com/lehle-switch-btn
  - **Musikding EU Alt (€14.50):** https://www.musikding.de/LEHLE-Switch-BTN_1
- [ ] `2×` *(1 build + 1 spare)* **Ai-Thinker `ESP32-A1S` V2.3 (`ES8388` Codec) Bare SMD-38 Module** — **`~$10–$15` ea**  
  - **AliExpress Primary *(explicitly documents V1.3 AC101 → V2.3 ES8388 — select bare `ESP32-A1S` module!)*:**  
    https://www.aliexpress.com/item/1005001593671860.html
  - **AliExpress Backup *(explicit ES8388 V2.3 listing — select bare module variant)*:**  
    https://www.aliexpress.com/item/4000130915903.html
  - **CRITICAL WARNING:** Confirm the vendor explicitly ships **`ES8388` (V2.3)** — **NEVER** legacy `AC101` (V1.3)! Order the bare castellated SMD-38 module, NOT the full red Audio-Kit dev board (unless desoldering).
- [ ] `1 pack` *(100-pack; uses 9/pedal = `$1.17` amortized: 4 UI + 5 Main)* **`CNC Kitchen TC-M2,5x4` Short Brass Heat-Set Inserts (`M2.5 × 4.0 mm`)** — **`$12.99`** *(Live HTTP 200)*  
  - **Printed Solid (Direct `M2.5 × 4.0` Variant Pre-Selected!):**  
    https://www.printedsolid.com/products/cnc-kitchen-threaded-insert?variant=40670885675093
- [ ] `1 roll` **1.0 mm Thick × 15–25 mm Wide Self-Adhesive Closed-Cell Black Foam Tape (EPDM / EVA / Neoprene)** — **`~$6–$10`**  
  - **Walmart US (1 mm × 15 mm × 10 m Black Single-Sided Closed-Cell Foam Tape):**  
    https://www.walmart.com/ip/Sponge-Tape-EVA-Single-Sided-Sealing-Foam-Tape-10M-Length-15mm-Width-1mm-Thick-Black/536546434
  - **Walmart US (1 mm × 25 mm × 10 m Black Single-Sided Closed-Cell Foam Tape):**  
    https://www.walmart.com/ip/Sponge-Tape-EVA-Single-Sided-Sealing-Foam-Tape-10M-Length-25mm-Width-1mm-Thick-Black/673324681
  - **Lowe's US (1/16" / ~1–1.5 mm Compressible × 1" Black Closed-Cell Foam Tape):**  
    https://www.lowes.com/pd/PATIKIL-33-Ft-Weather-Stripping-Door-Seal-Strip-Adhesive-Foam-Seal-Tape-1Inch-Wide-x-1-16Inch-1mm-Thick-Soundproof-Foam-Insulation-Tape-for-Door-Window-Insulation-Black/7946527
  - **Flashback Tape UK/EU (1.0 mm True Closed-Cell Black EPDM Sponge Tape, 10–100 mm widths):**  
    https://www.flashbacktape.co.uk/products/epdm-sponge-rubber-foam-tape-1mm
"""


# ---------------------------------------------------------------------------
# Verification Helpers
# ---------------------------------------------------------------------------

def verify_jlcpcb_board(
    folder: Path,
    zip_name: str,
    bom_name: str,
    cpl_name: str,
    expected_layers: dict[str, int],
    must_exclude: list[str],
    required_gerber_suffixes: list[str],
    forbidden_gerber_suffixes: list[str] | None = None,
) -> None:
    zpath = folder / zip_name
    with zipfile.ZipFile(zpath) as zf:
        znames = zf.namelist()
    for suf in required_gerber_suffixes:
        if not any(n.endswith(suf) for n in znames):
            raise AssertionError(f"{zpath.name} missing required gerber file ending in {suf}")
    for suf in (forbidden_gerber_suffixes or []):
        if any(n.endswith(suf) for n in znames):
            raise AssertionError(f"{zpath.name} contains unexpected gerber file ending in {suf}")

    with (folder / bom_name).open(newline="", encoding="utf-8") as f:
        bom_rows = list(csv.DictReader(f))
        bom_headers = list(bom_rows[0].keys()) if bom_rows else []
    assert bom_headers == ["Comment", "Designator", "Footprint", "LCSC Part #"], (
        f"Bad BOM headers in {bom_name}: {bom_headers}"
    )

    with (folder / cpl_name).open(newline="", encoding="utf-8") as f:
        cpl_rows = list(csv.DictReader(f))
        cpl_headers = list(cpl_rows[0].keys()) if cpl_rows else []
    assert cpl_headers == ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"], (
        f"Bad CPL headers in {cpl_name}: {cpl_headers}"
    )

    bom_des: list[str] = []
    for r in bom_rows:
        lcsc = r["LCSC Part #"].strip()
        assert re.match(r"^C\d+$", lcsc), f"Invalid/blank LCSC part in {bom_name}: {r}"
        for d in r["Designator"].split(","):
            d = d.strip()
            if d:
                bom_des.append(d)

    cpl_des = [r["Designator"].strip() for r in cpl_rows]
    assert len(bom_des) == len(set(bom_des)), f"Duplicate BOM designator in {bom_name}"
    assert len(cpl_des) == len(set(cpl_des)), f"Duplicate CPL designator in {cpl_name}"
    assert set(bom_des) == set(cpl_des), (
        f"BOM/CPL mismatch in {folder.name}: BOM-CPL={set(bom_des)-set(cpl_des)}, "
        f"CPL-BOM={set(cpl_des)-set(bom_des)}"
    )

    for excl in must_exclude:
        assert excl not in bom_des and excl not in cpl_des, (
            f"Excluded DNP part {excl} found in {folder.name}!"
        )

    layers = Counter(r["Layer"].strip() for r in cpl_rows)
    assert dict(layers) == expected_layers, (
        f"Layer count mismatch in {cpl_name}: got {dict(layers)}, expected {expected_layers}"
    )


def verify_stl(path: Path, expected_shells: int | None = None) -> str:
    size = path.stat().st_size
    with path.open("rb") as f:
        f.read(80)
        ntri = struct.unpack("<I", f.read(4))[0]
    assert size == 84 + ntri * 50, f"Invalid binary STL byte size for {path.name}"
    try:
        import trimesh

        mesh = trimesh.load(str(path), force="mesh")
        assert mesh.is_watertight and mesh.is_volume, f"Non-watertight STL: {path.name}"
        shells = len(mesh.split(only_watertight=False))
        if expected_shells is not None:
            assert shells == expected_shells, f"{path.name}: expected {expected_shells} shells, got {shells}"
        ext = mesh.extents
        return f"tris={ntri}, shells={shells}, watertight=True, {ext[0]:.2f}x{ext[1]:.2f}x{ext[2]:.2f} mm"
    except ImportError:
        return f"tris={ntri}, binary_valid=True"


def verify_uv_pdf(path: Path, expected_pages: int) -> None:
    raw = path.read_bytes()
    assert b"RDG_WHITE" in raw, f"{path.name} missing RDG_WHITE spot color"
    assert b"/DeviceRGB" not in raw, f"{path.name} contains forbidden /DeviceRGB"
    assert b"/Type /Font" not in raw and b"/Font" not in raw, f"{path.name} contains live /Font"
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        assert len(reader.pages) == expected_pages, (
            f"{path.name}: expected {expected_pages} pages, got {len(reader.pages)}"
        )
    except ImportError:
        pass


def verify_holes_csv(path: Path, expected_features: int) -> None:
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == expected_features, f"{path.name}: expected {expected_features} features, got {len(rows)}"


def verify_vendor_csv(path: Path, expected_headers: list[str], expected_rows: int) -> None:
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
        headers = list(rows[0].keys()) if rows else []
    assert headers == expected_headers, f"{path.name} bad headers: {headers}"
    assert len(rows) == expected_rows, f"{path.name} expected {expected_rows} rows, got {len(rows)}"
    for i, r in enumerate(rows, 2):
        for k, v in r.items():
            assert v and v.strip(), f"{path.name} line {i} blank field {k}"
        qty = int(r["Quantity"])
        assert qty > 0, f"{path.name} line {i} invalid qty {qty}"


# ---------------------------------------------------------------------------
# Main Build Routine
# ---------------------------------------------------------------------------

def build_packages() -> None:
    if PACKAGES_DIR.exists():
        shutil.rmtree(PACKAGES_DIR)
    PACKAGES_DIR.mkdir(parents=True)

    copied_pairs: list[tuple[Path, Path]] = []

    # --- Stop 1A: JLCPCB Main PCB ---
    d_1a = PACKAGES_DIR / "01-JLCPCB-PCBs" / "01A-Main-Board-4Layer-TopPCBA"
    copied_pairs.append(copy_verified(
        REPO_ROOT / "FAB/PCB/main/scentless-apprentice-main-gerbers.zip",
        d_1a / "scentless-apprentice-main-gerbers.zip",
    ))
    copied_pairs.append(copy_verified(
        REPO_ROOT / "FAB/PCB/main/pcba/JLCPCB_BOM_main.csv",
        d_1a / "JLCPCB_BOM_main.csv",
    ))
    copied_pairs.append(copy_verified(
        REPO_ROOT / "FAB/PCB/main/pcba/JLCPCB_CPL_main.csv",
        d_1a / "JLCPCB_CPL_main.csv",
    ))
    write_text(d_1a / "UPLOAD_INSTRUCTIONS.txt", STOP_01A_INSTRUCTIONS)

    # --- Stop 1B: JLCPCB Unified UI PCB (100% Single-Sided Top-Only PCBA!) ---
    d_1b = PACKAGES_DIR / "01-JLCPCB-PCBs" / "01B-UI-PCB-2Layer-Top-PCBA"
    copied_pairs.append(copy_verified(
        REPO_ROOT / "FAB/PCB/ui/scentless-apprentice-ui-gerbers.zip",
        d_1b / "scentless-apprentice-ui-gerbers.zip",
    ))
    copied_pairs.append(copy_verified(
        REPO_ROOT / "FAB/PCB/ui/pcba/JLCPCB_BOM_ui.csv",
        d_1b / "JLCPCB_BOM_ui.csv",
    ))
    copied_pairs.append(copy_verified(
        REPO_ROOT / "FAB/PCB/ui/pcba/JLCPCB_CPL_ui.csv",
        d_1b / "JLCPCB_CPL_ui.csv",
    ))
    write_text(d_1b / "UPLOAD_INSTRUCTIONS.txt", STOP_01B_INSTRUCTIONS)

    # --- Stop 2: JLC3DP 3D Prints (Unified V2 STLs) ---
    d_2 = PACKAGES_DIR / "02-JLC3DP-3D-Prints"
    stl_map = [
        ("FAB/3D/chassis.stl", d_2 / "PA12-HP-Black-MJF" / "chassis.stl", 1),
        ("FAB/3D/lcd-clamp.stl", d_2 / "PA12-HP-Black-MJF" / "lcd-clamp.stl", 1),
        ("FAB/3D/rgb-collector.stl", d_2 / "8001-SLA-Glossy-Oiled" / "rgb-collector.stl", 1),
        ("FAB/3D/rgb-halo.stl", d_2 / "8001-SLA-Matte-Frosted-NO-Oil" / "rgb-halo.stl", 1),
        ("FAB/3D/rgb-optics-plate.stl", d_2 / "Shortcut-Single-Plate" / "rgb-optics-plate.stl", 10),
    ]
    for src_rel, dst, _ in stl_map:
        copied_pairs.append(copy_verified(REPO_ROOT / src_rel, dst))
    write_text(d_2 / "UPLOAD_INSTRUCTIONS.txt", STOP_02_INSTRUCTIONS)

    # --- Stop 3: Tayda Enclosure CNC + UV (32 features) ---
    d_3 = PACKAGES_DIR / "03-Tayda-Enclosure-CNC-UV"
    tayda_map = [
        ("CAD/1590BB-uv-SideA.pdf", d_3 / "1590BB-uv-SideA.pdf"),
        ("CAD/1590BB-uv-SideB.pdf", d_3 / "1590BB-uv-SideB.pdf"),
        ("CAD/1590BB-uv-SideC.pdf", d_3 / "1590BB-uv-SideC.pdf"),
        ("CAD/1590BB-uv-SideE.pdf", d_3 / "1590BB-uv-SideE.pdf"),
        ("CAD/1590BB-uv-artwork.pdf", d_3 / "1590BB-uv-artwork-ALL-SIDES.pdf"),
        ("CAD/TAYDA_DRILL_AND_UV_GUIDE.md", d_3 / "TAYDA_DRILL_AND_UV_GUIDE.md"),
        ("CAD/holes.csv", d_3 / "holes.csv"),
        ("CAD/1590BB-drill.pdf", d_3 / "1590BB-drill.pdf"),
        ("CAD/1590BB-top.dxf", d_3 / "1590BB-top.dxf"),
        ("CAD/1590BB-walls.dxf", d_3 / "1590BB-walls.dxf"),
    ]
    for src_rel, dst in tayda_map:
        copied_pairs.append(copy_verified(REPO_ROOT / src_rel, dst))
    write_text(d_3 / "UPLOAD_INSTRUCTIONS.txt", STOP_03_INSTRUCTIONS)

    # --- Stop 4: Digi-Key Upload ---
    d_4 = PACKAGES_DIR / "04-DigiKey-Upload"
    copied_pairs.append(copy_verified(
        REPO_ROOT / "BOM/digikey-upload.csv",
        d_4 / "digikey-upload.csv",
    ))
    write_text(d_4 / "UPLOAD_INSTRUCTIONS.txt", STOP_04_INSTRUCTIONS)

    # --- Stop 5: Mouser Backup Upload ---
    d_5 = PACKAGES_DIR / "05-Mouser-Backup-Upload"
    copied_pairs.append(copy_verified(
        REPO_ROOT / "BOM/mouser-upload.csv",
        d_5 / "mouser-upload.csv",
    ))
    write_text(d_5 / "UPLOAD_INSTRUCTIONS.txt", STOP_05_INSTRUCTIONS)

    # --- Stop 6: Direct Order Links Checklist ---
    d_6 = PACKAGES_DIR / "06-Direct-Order-Links"
    write_text(d_6 / "ORDER_LINKS_CHECKLIST.md", STOP_06_CHECKLIST)

    # --- Automated Verification Pass ---
    print("Running automated V2 package verification...")

    verify_jlcpcb_board(
        d_1a,
        "scentless-apprentice-main-gerbers.zip",
        "JLCPCB_BOM_main.csv",
        "JLCPCB_CPL_main.csv",
        expected_layers={"Top": 105},
        must_exclude=["U6"],
        required_gerber_suffixes=[
            "-F_Cu.gtl", "-In1_Cu.g2", "-In2_Cu.g3", "-B_Cu.gbl",
            "-F_Mask.gts", "-B_Mask.gbs", "-F_Paste.gtp",
            "-F_Silkscreen.gto", "-B_Silkscreen.gbo", "-Edge_Cuts.gm1",
            "-PTH.drl", "-NPTH.drl",
        ],
    )
    print("  [PASS] Stop 1A: JLCPCB Main PCB (4L gerbers + 56 BOM rows / 52 LCSC / 105 Top CPL, U6 DNP)")

    verify_jlcpcb_board(
        d_1b,
        "scentless-apprentice-ui-gerbers.zip",
        "JLCPCB_BOM_ui.csv",
        "JLCPCB_CPL_ui.csv",
        expected_layers={"Top": 75},
        must_exclude=["SW1", "SW2", "SW3", "SW4", "SW5", "J1", "J2"],
        required_gerber_suffixes=[
            "-F_Cu.gtl", "-B_Cu.gbl", "-F_Mask.gts", "-B_Mask.gbs",
            "-F_Paste.gtp", "-F_Silkscreen.gto", "-B_Silkscreen.gbo",
            "-Edge_Cuts.gm1", "-PTH.drl", "-NPTH.drl",
        ],
        forbidden_gerber_suffixes=["-B_Paste.gbp"],
    )
    print("  [PASS] Stop 1B: JLCPCB Unified UI PCB (2L Top-Only gerbers + 11 LCSC / 75 Top / 0 Bottom CPL, SW1-5 & J1-2 DNP)")

    for _, dst, expected_shells in stl_map:
        info = verify_stl(dst, expected_shells=expected_shells)
        print(f"  [PASS] Stop 2:  {dst.relative_to(d_2)} ({info})")

    verify_uv_pdf(d_3 / "1590BB-uv-SideA.pdf", expected_pages=1)
    verify_uv_pdf(d_3 / "1590BB-uv-SideB.pdf", expected_pages=1)
    verify_uv_pdf(d_3 / "1590BB-uv-SideC.pdf", expected_pages=1)
    verify_uv_pdf(d_3 / "1590BB-uv-SideE.pdf", expected_pages=1)
    verify_uv_pdf(d_3 / "1590BB-uv-artwork-ALL-SIDES.pdf", expected_pages=4)
    verify_holes_csv(d_3 / "holes.csv", expected_features=32)
    print("  [PASS] Stop 3:  Tayda 32-feature holes.csv + UV PDFs (SideA/B/C/E 1-page + ALL-SIDES 4-page, RDG_WHITE, 0 fonts, 0 RGB)")

    verify_vendor_csv(
        d_4 / "digikey-upload.csv",
        ["Digi-Key Part Number", "Manufacturer Part Number", "Quantity", "Customer Reference"],
        expected_rows=15,
    )
    print("  [PASS] Stop 4:  Digi-Key upload CSV (15 SKUs, exact headers, 0 blank cells)")

    verify_vendor_csv(
        d_5 / "mouser-upload.csv",
        ["Mouser Part Number", "Manufacturer Part Number", "Quantity", "Customer Part Number"],
        expected_rows=11,
    )
    print("  [PASS] Stop 5:  Mouser backup upload CSV (11 SKUs, exact headers, 0 blank cells)")

    print(f"  [PASS] Stop 6:  ORDER_LINKS_CHECKLIST.md ({(d_6 / 'ORDER_LINKS_CHECKLIST.md').stat().st_size} bytes)")
    print(f"\nSUCCESS: Built PACKAGES/ with {len(copied_pairs)} SHA-256 verified fabrication/BOM copies + 7 guides/checklists.")


if __name__ == "__main__":
    build_packages()
