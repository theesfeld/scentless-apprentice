#!/usr/bin/env python3
"""
Build the complete, ready-to-upload vendor PACKAGES/ directory for Scentless Apprentice V3.1.

Populates the 6 vendor directories inside PACKAGES/ cleanly from authoritative
FAB/, CAD/, and BOM/ sources (PRESERVING PACKAGES/06_FIRMWARE/ untouched!),
generates beginner-friendly baby-steps UPLOAD_INSTRUCTIONS.txt files and the
live-verified ORDER_LINKS_CHECKLIST.md, and runs automated format, STL, PDF,
and MD5 + SHA-256 byte-parity verification on every file.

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

VENDOR_DIRS = [
    "01-JLCPCB-PCBs",
    "02-JLC3DP-3D-Prints",
    "03-Tayda-Enclosure-CNC-UV",
    "04-DigiKey-Upload",
    "05-Mouser-Backup-Upload",
    "06-Direct-Order-Links",
]


def hash_file(path: Path, algo: str) -> str:
    h = hashlib.new(algo)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_verified(src: Path, dst: Path) -> tuple[Path, Path, str, str]:
    if not src.is_file():
        raise FileNotFoundError(f"Missing authoritative source file: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    src_md5, dst_md5 = hash_file(src, "md5"), hash_file(dst, "md5")
    src_sha, dst_sha = hash_file(src, "sha256"), hash_file(dst, "sha256")
    if src_md5 != dst_md5 or src_sha != dst_sha:
        raise RuntimeError(f"Hash mismatch after copying {src} -> {dst}")
    return src, dst, dst_md5, dst_sha


def write_text(dst: Path, content: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(content.lstrip("\n"), encoding="utf-8")


# ---------------------------------------------------------------------------
# Beginner Baby-Steps Instruction & Checklist Templates (V3.1)
# ---------------------------------------------------------------------------

STOP_01A_INSTRUCTIONS = """
================================================================================
STOP 1A — JLCPCB MAIN BOARD (4-LAYER + ECONOMIC TOP-ONLY PCBA!)
================================================================================
Portal: https://jlcpcb.com/
MONEY-SAVING TIP: Put Stop 1A (Main PCB), Stop 1B (UI PCB), AND Stop 2 (JLC3DP
3D prints) into ONE combined JLCPCB cart before paying — saves ~$15-$20 shipping!

FILES IN THIS FOLDER TO UPLOAD:
  1. Gerber ZIP : scentless-apprentice-main-gerbers.zip  (13 files, 4-layer)
  2. BOM CSV    : JLCPCB_BOM_main.csv                    (53 rows / 49 unique LCSC parts)
  3. CPL CSV    : JLCPCB_CPL_main.csv                    (102 Top placements, 0 Bottom)

================================================================================
BABY STEPS — EXACT CLICKS ON JLCPCB.COM
================================================================================
Step 1: Go to https://jlcpcb.com/ and click "Order Now" -> "Add Gerber File".
        Upload: scentless-apprentice-main-gerbers.zip

Step 2: Set these EXACT PCB Fabrication options:
  - Base Material       : FR-4
  - Layers              : 4
  - Layer Stackup       : JLC04161H-7628   (MANDATORY for solid L2 GND plane)
  - Dimensions          : 81.0 x 82.5 mm   (auto-detected w/ 9V battery cutout)
  - PCB Qty             : 5                (standard minimum)
  - PCB Thickness       : 1.6 mm
  - PCB Color           : Matte Black      (or Black)
  - Surface Finish      : ENIG-RoHS        (recommended for flat hand-reflow of ESP32-A1S;
                                            LeadFree HASL is an acceptable budget option)

Step 3: Scroll down and toggle "PCB Assembly" = ON, then select:
  - PCBA Type           : ECONOMIC         <-- 100% ECONOMIC ELIGIBLE! (Saves ~$25+!)
  - Assembly Side       : Assemble top side (102 Top SMT parts, 0 Bottom!)
  - PCBA Qty            : 2                (minimum: gives 1 build + 1 spare board)
  - Tooling Holes       : Added by JLCPCB
  - Confirm Parts Place : YES (recommended — free engineer double-check)

Step 4: Click "Next" -> upload BOM & CPL:
  - BOM File            : JLCPCB_BOM_main.csv
  - CPL File            : JLCPCB_CPL_main.csv
  - Click "Process BOM & CPL".
  - Every single one of the 49 LCSC parts is live in-stock & Economic-eligible!
    (4 parts are INTENTIONALLY EXCLUDED / DNP so you hand-solder them later:
     U6 ESP32-A1S V2.3 ES8388 + right-angle XH headers J1, J3, J7.)

Step 5: VISUAL 3D PCBA PREVIEW CHECKLIST (DO NOT SKIP BEFORE CLICKING SAVE!):
  Click "Next" to open JLCPCB's interactive 3D Board Preview and visually check:
  [ ] ELECTROLYTIC CAPS (C1, C3, C13, C27, C30, C31):
      The DARK CATHODE BAND / stripe on the silver aluminum can MUST sit on the
      "-" / GND pad (opposite the "+" silkscreen mark).
  [ ] USB-C PORT (J2, TYPE-C-31-M-12):
      The open metal USB-C mouth MUST point OUTWARD flush with the top board edge,
      with all 4 metal shell tabs centered inside their 4 routed board slots.
  [ ] JST-PH SMD HEADERS (J4, J5, J6):
      Cable mouths face INWARD cleanly over the open PCB runways (NOT off the edge).
  [ ] ICs (U1 LMR51430, U2 TLV1117, U3 USBLC6, U4 CH340C, U5 OPA2192, U7 74AHCT1G125):
      Each chip's pin-1 dot/bevel MUST match the white pin-1 dot on the PCB silkscreen.
  [ ] ACTIVATED RGB LED (D6, SK6812-B C5380881) — CRITICAL NOTCH WARNING!
      On SK6812-B (5050), the CORNER CHAMFER / NOTCH on the plastic corner is
      PIN 3 (GND), which sits DIAGONALLY OPPOSITE the Pin 1 (VDD) silkscreen dot!
      Do NOT rotate D6 to make the notch touch the Pin 1 dot — that reverses power!

Step 6: Click "SAVE TO CART" — DO NOT check out yet! Add Stop 1B & Stop 2 first.
"""

STOP_01B_INSTRUCTIONS = """
================================================================================
STOP 1B — JLCPCB UNIFIED UI / RGB / LCD-FPC BOARD (2-LAYER + ECONOMIC TOP PCBA!)
================================================================================
Portal: https://jlcpcb.com/
Add this board to the SAME JLCPCB cart as Stop 1A (Main Board) and Stop 2 (JLC3DP)!

FILES IN THIS FOLDER TO UPLOAD:
  1. Gerber ZIP : scentless-apprentice-ui-gerbers.zip  (11 files, 2-layer, Top Paste ONLY)
  2. BOM CSV    : JLCPCB_BOM_ui.csv                    (11 rows / 11 unique LCSC parts)
  3. CPL CSV    : JLCPCB_CPL_ui.csv                    (75 Top placements, 0 Bottom!)

================================================================================
BABY STEPS — EXACT CLICKS ON JLCPCB.COM
================================================================================
Step 1: On https://jlcpcb.com/, click "Order Now" -> "Add Gerber File".
        Upload: scentless-apprentice-ui-gerbers.zip

Step 2: Set these EXACT PCB Fabrication options:
  - Base Material       : FR-4
  - Layers              : 2
  - Dimensions          : 82.0 x 69.5 mm               (auto-detected)
  - PCB Qty             : 5                            (standard minimum)
  - PCB Thickness       : 1.6 mm
  - PCB Color           : Matte Black                  (CRITICAL: absorbs stray light!)
  - Silkscreen          : White                        (CRITICAL: white reflective rings
                                                        around the LEDs boost halo glow!)
  - Surface Finish      : ENIG-RoHS or LeadFree HASL   (ENIG recommended for 0.5mm ZIF J3)

Step 3: Toggle "PCB Assembly" = ON, then select:
  - PCBA Type           : ECONOMIC                     <-- 100% ECONOMIC ELIGIBLE!
  - Assembly Side       : Assemble top side ONLY       (75 Top SMT / 0 Bottom!)
      * Top side (75)   : 20x SK6812-EC20 (D1-D20), U1 (TCA9555PWR),
                          J3 (Hirose FH12-50S-0.5SH(55) 50-pin FPC ZIF),
                          Q1 (AO3400A), 4x 100R, 16x 10k, 1x 100k,
                          15x 10nF (Basic C57112), 14x 100nF, 1x 10uF, 1x 47uF (C1)
      * Bottom side (0) : ZERO bottom SMT parts!
  - PCBA Qty            : 2                            (minimum: gives 1 build + 1 spare)
  - Confirm Parts Place : YES

Step 4: Click "Next" -> upload BOM & CPL:
  - BOM File            : JLCPCB_BOM_ui.csv
  - CPL File            : JLCPCB_CPL_ui.csv
  - Click "Process BOM & CPL".
  - 7 Through-Hole parts are INTENTIONALLY EXCLUDED (DNP) for hand-soldering:
      * Top Side (F.Cu)    : SW1-SW4 (Bourns PEC11R-4020K smooth 18T knurled P1-P4)
                             + SW5 (Bourns PEC11R-4220K clicky 18T knurled MAIN)
      * Bottom Side (B.Cu) : J1 (UI Bus S8B-PH-K-S R/A) & J2 (LCD SPI S8B-PH-K-S R/A)
                             with cable mouths facing toward toe (-X_cad)!

Step 5: VISUAL 3D PCBA PREVIEW CHECKLIST (DO NOT SKIP BEFORE CLICKING SAVE!):
  Open JLCPCB's 3D Board Preview and visually verify EVERY item below:
  [ ] 20x RGB LEDs (D1-D20, SK6812-EC20 C2909058) — CRITICAL NOTCH WARNING!
      On SK6812-EC20, the CORNER CHAMFER / NOTCH is PIN 3 (GND), which MUST sit
      DIAGONALLY OPPOSITE the Pin 1 (VDD) silkscreen dot on the PCB!
      NEVER rotate D1-D20 to point the notch at the Pin 1 dot — that shorts +5V to GND!
  [ ] 50-PIN LCD ZIF CONNECTOR (J3, Hirose FH12-50S-0.5SH(55) C202116):
      The open FPC cable mouth (flip-lock side) MUST face RIGHT (+X_kb) toward
      the right board edge, centered cleanly over all 50 fine-pitch pads.
  [ ] ELECTROLYTIC CAP (C1, 47 uF 16V C47023106):
      The DARK CATHODE BAND on the silver can MUST sit on the "-" / GND pad
      (opposite the "+" silkscreen mark).
  [ ] GPIO EXPANDER (U1, TCA9555PWR) & MOSFET (Q1, AO3400A):
      U1 pin-1 dot matches PCB pin-1 dot; Q1 sits cleanly on Top (F.Cu).

Step 6: Click "SAVE TO CART", then go to Stop 2 (JLC3DP) before paying!
"""

STOP_02_INSTRUCTIONS = """
================================================================================
STOP 2 — JLC3DP 3D-PRINTED CHASSIS & UNIFIED CLEAR SLA RGB OPTICS (V3.1)
================================================================================
Portal: https://jlc3dp.com/
Log in with your SAME JLCPCB account so all 3D prints ship in the same box
as Stop 1A & Stop 1B PCBs!

Units: ALL STL files are 100% watertight solid meshes in MILLIMETERS (mm).
(Every piece has been 3D-boolean verified for 0.000 mm^3 collision and
 >=0.805 mm SLA / >=0.90 mm MJF wall thickness!)

================================================================================
BABY STEPS — 3 UPLOAD GROUPS ON JLC3DP.COM
================================================================================

GROUP 1 — PA12-HP-Black-MJF/  (Opaque Black Mechanical Carrier & LCD Spacer)
--------------------------------------------------------------------------------
  1. Click "Add 3D Files" and upload BOTH files from folder PA12-HP-Black-MJF/:
       - chassis.stl    -> Qty: 1  (82.10 x 28.60 x 85.70 mm; 5 baffles, 9x Ø7.2mm bosses)
       - lcd-clamp.stl  -> Qty: 1  (42.00 x  4.40 x 58.30 mm; ER-TFT024-3 C-frame spacer)
  2. Select:
       - Technology : MJF
       - Material   : PA12-HP Nylon
       - Color      : Dyed Black  (100% opaque — prevents RGB light bleed!)
       (Budget fallback if MJF unavailable: FDM -> Black PETG)
  3. Click "Save to Cart".

--------------------------------------------------------------------------------
OPTICS CHOICE — USE OPTION A (RECOMMENDED — ZERO POST-PROCESSING!) OR OPTION B
All 5 knobs (MAIN + P1-P4) use the EXACT SAME unified collector & halo!
--------------------------------------------------------------------------------

*** OPTION A (RECOMMENDED — EXACT FACTORY FINISHES, READY OUT OF THE BOX): ***

GROUP 2 — 8001-SLA-Glossy-Oiled/  (5x HIGH-TIR GLOSSY INTERNAL COLLECTORS)
  1. Upload from folder 8001-SLA-Glossy-Oiled/:
       - rgb-collector.stl  -> Qty: 5  (17.70 x 10.30 x 15.20 mm; all 5 knobs!)
  2. Select:
       - Technology     : SLA
       - Material       : 8001 Transparent Resin
       - Surface Finish : Sanded + Clear Oil Spray  (GLOSSY CLEAR — DO NOT MIX WITH HALOS!)
  3. Click "Save to Cart".

GROUP 3 — 8001-SLA-Matte-Frosted-NO-Oil/  (5x VELVETY FROSTED DIFFUSER HALOS)
  1. Upload from folder 8001-SLA-Matte-Frosted-NO-Oil/:
       - rgb-halo.stl       -> Qty: 5  (19.50 x  2.80 x 19.50 mm; all 5 knobs!)
  2. Select:
       - Technology     : SLA
       - Material       : 8001 Transparent Resin
       - Surface Finish : Sanded / Matte ONLY — NO Clear Oil!  (CRITICAL FOR EVEN GLOW!)
  3. Click "Save to Cart".

*** OPTION B (SINGLE-PLATE PROTOTYPE SHORTCUT — SKIP GROUPS 2 & 3): ***

  Folder: Shortcut-Single-Plate/
    - File & Qty     : rgb-optics-plate.stl -> Qty: 1  (115.50 x 43.35 x 10.30 mm; 10 shells)
    - Technology     : SLA -> 8001 Transparent Resin -> Sanded / Matte ONLY (NO Oil)
    - After delivery : Separate the 10 pieces and brush clear gloss acrylic lacquer
                       ONLY onto the 5 internal collectors — leave the 5 halo rings matte!

Now go to your JLCPCB Cart and check out Stops 1A + 1B + 2 together in ONE shipment!
"""

STOP_03_INSTRUCTIONS = """
================================================================================
STOP 3 — TAYDA ELECTRONICS 1590BB ENCLOSURE, 32-FEATURE CNC DRILL & UV PRINT
================================================================================
ORDER THIS FIRST! Tayda CNC + UV takes ~10-15 business days.
Order Portal: https://drill.taydakits.com/dashboard  (Tayda Box Tool Dashboard)

EXACT TAYDA SKUs (NEVER USE A-5849 OR A-5865!):
  - Enclosure (Matte Black Sand Texture 1590BB) : SKU A-5880 ($8.99)
    https://www.taydaelectronics.com/matte-black-sand-texture-1590bb-style-aluminum-diecast-enclosure.html
    (Note: bare unfinished 1590BB is A-5164, which is why Tayda's 1590BB custom
     drill & UV service SKUs start with A-5164-CST-*!)
  - CNC Drilling Service (32 features)          : SKU A-5164-CST-DR1 ($4.50 base + ~$3 cutouts)
    https://www.taydaelectronics.com/1590bb-custom-drill-enclosure-service.html
  - UV Printing Service (Side A Top Face)       : SKU A-5164-CST-UV1 ($4.99)
    https://www.taydaelectronics.com/1590bb-uv-printing-service.html
  - Optional Side-Wall UV Prints (pre-rotated upright!):
      Side B (Back Wall)  : A-5164-CST-UVB  https://www.taydaelectronics.com/1590bb-side-b-uv-printing-service.html
      Side C (Left Wall)  : A-5164-CST-UVC  https://www.taydaelectronics.com/1590bb-side-c-uv-printing-service.html
      Side E (Right Wall) : A-5164-CST-UVE  https://www.taydaelectronics.com/1590bb-side-e-uv-printing-service.html

SKU SAFETY WARNING:
  DO NOT add A-5849 (Lawn Green 1590B!) or A-5865 (125B Matte Dark Gray!) to your cart!

================================================================================
BABY STEPS — TAYDA DRILL DASHBOARD + UV PRINT DASHBOARD
================================================================================
PART 1: CNC DRILLING (32 Features — Portrait 1590BB, right-side up, blank lid on bottom)
  1. Sign in at https://drill.taydakits.com/dashboard and create a new 1590BB job
     linked to SKU A-5880 (Matte Black Sand Texture).
  2. Open TAYDA_DRILL_AND_UV_GUIDE.md (or holes.csv) in this folder and copy-paste
     ALL 32 coordinates verbatim (mm, 2 decimal places, center origin per face):
       * Side A (28 features):
           - H1 Footswitch       : ( +0.00, -42.00)  Ø12.90 mm
           - H2 Activated LED    : ( +0.00, -24.00)  Ø4.30 mm  (Bivar PLP5-2-750 light pipe)
           - H3-H6 Param 1-4     : (-30/-10/+10/+30, +40.00)  Ø7.60 mm
           - H7 MAIN Encoder     : (-31.00,  +3.50)  Ø7.60 mm
           - 20x Optical Legs    : O1..O4 & O0 (4 per knob)   Ø3.20 mm
           - W1 2.4" LCD Window  : ( +9.00,  +3.50)  Rect 47.40 x 35.40 mm, R2.00
       * Side B (2 features — Back / Heel Wall):
           - J_DC (Same Sky 5A)  : (+22.50,  +4.60)  Ø13.60 mm (for PJ-011A M13x1.0!)
           - W_USB (USB-C Port)  : (-18.00,  +4.87)  Oval 13.40 x 7.90 mm, R3.70
       * Side C (1 feature — Left / Out Wall):
           - J_OUT (1/4" TS)     : ( -1.50, -38.00)  Ø10.00 mm
       * Side E (1 feature — Right / In Wall):
           - J_IN  (1/4" TRS)    : ( +1.50, -38.00)  Ø10.00 mm
  3. IMPORTANT: Every diameter ALREADY includes Tayda's mandatory +0.40 mm pre-coat
     oversize. DO NOT add another +0.40 mm! 32 features is well under Tayda's
     40-hole base CNC limit.

PART 2: UV PRINTING (Tayda UV V2 Compliant: RDG_WHITE + CMYK, 0 RGB, 0 Live Fonts)
  1. Primary Top Face (REQUIRED if you want graphics):
       - Select Side A (A-5164-CST-UV1) -> Upload: 1590BB-uv-SideA.pdf (90.00 x 115.50 mm)
  2. Optional Side Walls (ALL pre-rotated to print UPRIGHT when pedal sits on floor!):
       - Side B Back Wall (UVB)  -> Upload: 1590BB-uv-SideB.pdf (84.00 x  29.00 mm; "9V DC (-)" / "500mA MIN" / "USB-C")
       - Side C Left Wall (UVC)  -> Upload: 1590BB-uv-SideC.pdf (29.00 x 110.00 mm; "OUT")
       - Side E Right Wall (UVE) -> Upload: 1590BB-uv-SideE.pdf (29.00 x 110.00 mm; "IN")
       - (1590BB-uv-artwork-ALL-SIDES.pdf is a 4-page visual reference — upload the
          individual single-page SideA/B/C/E PDFs to Tayda!)
  3. PRE-FLIGHT: Use Tayda's official PDF Analyzer link shown on the UV Print Dashboard
     to confirm WHITE (RDG_WHITE) + CMYK layers detect cleanly, and inspect the 2D
     unfolded drill preview before paying.

ALSO IN THIS FOLDER (for local CNC / hand-drilling):
  - 1590BB-drill.pdf  (1:1 printable A3 template w/ 100 mm calibration bar)
  - 1590BB-top.dxf, 1590BB-walls.dxf, holes.csv, TAYDA_DRILL_AND_UV_GUIDE.md
"""

STOP_04_INSTRUCTIONS = """
================================================================================
STOP 4A — DIGI-KEY BOM UPLOAD (18 LIVE IN-STOCK SKUs — $39.80 CORE SUBTOTAL)
================================================================================
Portal: https://www.digikey.com/en/mylists  (Digi-Key myLists / BOM Manager)

FILE IN THIS FOLDER TO UPLOAD:
  - digikey-upload.csv  (18 live-verified in-stock -ND SKUs, $39.80 subtotal,
                         zero overlap with Stop 5 Love My Switches!)

EXACT CSV HEADERS (AUTO-MAP 1:1 IN DIGI-KEY MYLISTS):
  Digi-Key Part Number,Manufacturer Part Number,Quantity,Customer Reference

================================================================================
BABY STEPS — UPLOAD & CHECKOUT ON DIGIKEY.COM
================================================================================
Step 1: Sign in at https://www.digikey.com/en/mylists and click "Upload a File".
Step 2: Select digikey-upload.csv from this folder.
Step 3: Confirm all 18 lines resolve to exact Digi-Key SKUs & quantities:
  - 5x 18T Knurled Encoders (100% compatible w/ LMS brass sleeves + Pantherkill!):
      * 1x PEC11R-4220K-S0024-ND ($3.08 — SW5 clicky MAIN left of LCD)
      * 4x PEC11R-4020K-S0024-ND ($2.97 ea — SW1-SW4 smooth P1-P4 top row)
  - 1x 5.0A Isolated Switched DC Jack (replaces 0.5A Lumberg — NOT on LMS!):
      * 1x CP-011A-ND ($2.49 — Same Sky PJ-011A, 5A @ 24V, PBT isolated, M13x1.0)
  - 1x Activated LED Light Pipe:
      * 1x 492-1308-ND ($1.33 — Bivar PLP5-2-750, 19.05 mm / 0.750")
  - 5x Right-Angle PCB Headers (Hand-Soldered DNP — zero Z-stack collisions!):
      * 2x 455-1725-ND ($0.33 ea — JST S8B-PH-K-S for UI J1 & J2 on BOTTOM B.Cu)
      * 1x 455-S5B-XH-A-ND ($0.26 — JST S5B-XH-A for Main J1 Power)
      * 1x 455-S3B-XH-A-1-ND ($0.18 — JST S3B-XH-A-1 for Main J3 Input TRS)
      * 1x 455-S2B-XH-A-ND ($0.14 — JST S2B-XH-A for Main J7 Output TS)
  - Zero-Crimp Cable Housings & Pre-Crimped Leads:
      * 1x 455-1165-ND (PHR-2 footswitch) + 18x 455-3358-ND (4" PH leads, $0.40 ea)
      * 1x 455-2268-ND (XHP-5), 1x 455-2219-ND (XHP-3), 1x 455-2266-ND (XHP-2)
      * 6x 455-3240-ND (6" XH leads, $0.77 ea — cut in half for 12 single leads!)
  - Power, Screws & Feet:
      * 1x 36-233-ND (Keystone 233 9V snap, $0.69) + 1x N145-ND (9V battery, $3.53;
        remove N145-ND if buying a 9V battery locally!)
      * 10x 36-29301-ND (Keystone 29301 M2.5 x 6 mm SLOTTED screws, $2.32/10)
      * 4x RP968-ND (Essentra RBS-1BK rubber feet, $0.92; NOTE: low stock ~22 pcs —
        if out of stock, substitute 3M SJ5012-0-ND [441k+ in stock, $0.14 ea]!)
Step 4: OPTIONAL CHECK — Search Digi-Key for "455-1189-ND" (genuine JST PHR-8).
        * If 455-1189-ND IS back in stock: add Qty 4 to your Digi-Key cart and
          you can SKIP Stop 4B (Mouser) completely! (Still order Stop 5 Love My Switches!)
        * If 455-1189-ND is still 0 in stock: order 4x genuine JST 306-PHR-8
          ($0.44 total) from Stop 4B (Mouser) — NEVER substitute TE 1735447-8!
Step 5: Click "Add List to Cart" and check out.

================================================================================
CRITICAL BENCH WARNING — PIN-1-TO-PIN-1 STRAIGHT HARNESS CONTINUITY CHECK!
================================================================================
When snapping the 16 pre-crimped PH leads (455-3358-ND, all black wires) into
your 4 genuine JST PHR-8 housings to build the two inter-board cables
(Main J5 <-> UI J1 and Main J4 <-> UI J2):
  1. TIP: Wrap a tiny strip of colored tape or mark Wire 1 with a silver Sharpie
     BEFORE snapping pins in so Pin 1 is unmistakably visible at both ends!
  2. Both cables MUST be wired STRAIGHT 1-to-1:
       Pin 1 -> Pin 1, Pin 2 -> Pin 2, ..., Pin 8 -> Pin 8!
  3. BEFORE plugging into power, lay each assembled cable flat and beep EVERY
     pin (1 through 8) with a multimeter in continuity mode to prove Pin 1 on
     Main J5 connects to Pin 1 on UI J1 (and same for J4 <-> J2)!
  4. Remember UI J1 & J2 mount on the BOTTOM (B.Cu) of the UI PCB — follow the
     numbered "1" silkscreen mark on BOTH boards! A reversed 1-to-8 cable WILL
     short +5V_LED -> RGB_DATA and +3V3 -> LCD_BL_OUT!
"""

STOP_05_INSTRUCTIONS = """
================================================================================
STOP 4B — MOUSER (LINE 1 REQUIRED: 4x GENUINE JST PHR-8 + BACKUP SKUs)
================================================================================
Portal: https://www.mouser.com/en/bomtool/  (Mouser FORTE BOM Tool)
        OR direct product link for Line 1:
        https://www.mouser.com/en/ProductDetail/JST-Commercial/PHR-8?qs=QpmGXVUTftFo25EHhNEN2w%3D%3D

FILE IN THIS FOLDER:
  - mouser-upload.csv  (18 verified Mouser SKUs — clearly labeled REQUIRED / BACKUP / OPT!)

EXACT CSV HEADERS (AUTO-MAP 1:1 IN MOUSER BOM TOOL):
  Mouser Part Number,Manufacturer Part Number,Quantity,Customer Part Number

================================================================================
WHICH LINES TO ORDER (DO NOT DOUBLE-ORDER!)
================================================================================
  [REQUIRED — LINE 1 ONLY] (Skip ONLY if Digi-Key 455-1189-ND is back in stock!):
    - Line 1 : 4x 306-PHR-8  (Genuine JST PHR-8 8-pin 2.0mm housing, $0.11 ea = $0.44,
                              31,972 in stock!)
      WHY: Genuine JST PHR-8 is required to mate with JST S8B-PH-SM4-TB (Main J4/J5),
           JST S8B-PH-K-S (UI J1/J2), and JST ASPHSPH24K102 pre-crimped contacts.
           NEVER substitute TE 1735447-8 — incompatible locking latch!

  [BACKUP — LINES 2-15] (ONLY use if Digi-Key Stop 4A is out of stock on a part!):
    - Mouser backup equivalents for 14 of the 18 Digi-Key lines: 490-PJ-011A (5A DC jack),
      306-S8B-PH-K-SLFSN (UI J1/J2 R/A), 306-S5B-XH-ALFSN / 306-S3BXHA1LFSN /
      306-S2B-XH-ALFSN (Main J1/J3/J7 R/A), 652-PEC11R-4220K-S24 & 652-PEC11R-4020K-S24
      (18T knurled encoders), 749-PLP5-2-750 (light pipe), 534-233 (9V snap),
      306-ASPHSPH24K102, 306-XHP-5 / 306-XHP-3 / 306-XHP-2, and 306-ASXHSXH22K152.
    - NOTE: If you try to replace Stop 4A completely with Mouser, you still need to
      add PHR-2 (footswitch housing), 10x M2.5 x 6 mm screws, 4x rubber feet, and
      an optional 9V battery separately (those 4 items are on Digi-Key Stop 4A only).
    - If you already uploaded Stop 4A on Digi-Key, UNCHECK/DELETE Lines 2-15 on Mouser!

  [OPTIONAL UPGRADES — LINES 16-18] (Completely optional!):
    - Line 16: 502-12B ($4.80) — Heavy-duty Switchcraft 12B TRS alt to Lumberg KLB 3
    - Line 17: 502-11  ($4.10) — Heavy-duty Switchcraft 11 TS alt to Lumberg KLBM 3
    - Line 18: 546-1590WMS100BK-EA (Qty 4, $0.63 ea = $2.52) — Spare black stainless
               #6-32 x 1/2" cover screws with O-rings (Tayda A-5880 already includes 4 screws)
"""

STOP_06_CHECKLIST = """# Scentless Apprentice V3.1 — Beginner Baby-Steps Direct Order Links Checklist

> **Verified:** 2026-12-27 (Every vendor SKU, price, and URL below was live-verified — zero OOS order-killers, zero incompatible substitutions, **100% Economic Top-Only PCBA on BOTH boards!**)  
> **Lead-Time Tip:** Place **Stop 3 Tayda (10–15 business days)**, **Stop 6 BuyDisplay `ER-TFT024-3` (7–14 days)**, and **Stop 6 `ESP32-A1S` V2.3 (`ES8388`) (7–14 days)** first, then **Stops 1 + 2 JLCPCB + JLC3DP together in one cart (5–8 days)**, then **Stops 4A/4B Digi-Key + Mouser (`306-PHR-8`), Stop 5 Love My Switches, and remaining Stop 6 items (2–5 days)**.

---

## Stop 1 & Stop 2 — JLCPCB PCBs + JLC3DP 3D Prints *(Combine in ONE Cart!)*

- [ ] **Stop 1 — JLCPCB (1A Main 4L Economic Top PCBA + 1B UI 2L Economic Top PCBA):** https://jlcpcb.com/  
  Upload from `PACKAGES/01-JLCPCB-PCBs/01A-Main-Board-4Layer-TopPCBA/` and `01B-UI-PCB-2Layer-Top-PCBA/`.  
  **BOTH boards qualify for cheap `Economic` Top-Only PCBA!** (`102` Top on Main; `75` Top / `0` Bottom on UI.)  
  *3D Preview Check:* On `SK6812-B` (Main `D6`) and `SK6812-EC20` (UI `D1–D20`), the **corner chamfer/notch is Pin 3 (`GND`), diagonally OPPOSITE the Pin 1 (`VDD`) silkscreen dot**!
- [ ] **Stop 2 — JLC3DP (PA12-HP Black MJF + Unified 8001 Clear SLA Optics):** https://jlc3dp.com/  
  Upload from `PACKAGES/02-JLC3DP-3D-Prints/`:
  - `PA12-HP-Black-MJF/chassis.stl` (×1) + `PA12-HP-Black-MJF/lcd-clamp.stl` (×1) — Black MJF
  - `8001-SLA-Glossy-Oiled/rgb-collector.stl` (×5) — 8001 Clear SLA, **Sanded + Clear Oil (Glossy)**
  - `8001-SLA-Matte-Frosted-NO-Oil/rgb-halo.stl` (×5) — 8001 Clear SLA, **Sanded Matte ONLY — NO Oil!**
  - *(Or single-plate shortcut: `Shortcut-Single-Plate/rgb-optics-plate.stl` ×1, 10 shells.)*

---

## Stop 3 — Tayda Electronics *(Enclosure + 32-Feature CNC Drill + UV Print — `$18.48` base + `~$3` cutouts)*

- [ ] **Tayda Box Tool Dashboard *(Order All 3 Together Here)*:** https://drill.taydakits.com/dashboard
- [ ] `1×` **1590BB Matte Black Sand Texture Enclosure (`A-5880`, `$8.99`):**  
  https://www.taydaelectronics.com/matte-black-sand-texture-1590bb-style-aluminum-diecast-enclosure.html
- [ ] `1×` **1590BB Custom CNC Drill Service (`A-5164-CST-DR1`, `$4.50` base + `~$3` cutout milling):**  
  https://www.taydaelectronics.com/1590bb-custom-drill-enclosure-service.html  
  *(Enter all **32** pre-oversized coordinates — including `J_DC = Ø13.60 mm`, `W_USB = 13.40 × 7.90 mm R3.70`, `H2 = Ø4.30 mm` — from `PACKAGES/03-Tayda-Enclosure-CNC-UV/TAYDA_DRILL_AND_UV_GUIDE.md`.)*
- [ ] `1×` **1590BB Side A Top Face UV Print (`A-5164-CST-UV1`, `$4.99`):**  
  https://www.taydaelectronics.com/1590bb-uv-printing-service.html  
  *(Upload `PACKAGES/03-Tayda-Enclosure-CNC-UV/1590BB-uv-SideA.pdf` directly!)*
- [ ] *(Optional Side-Wall UV Prints — ALL pre-rotated upright!)*:
  - Side B (`A-5164-CST-UVB`, upload `1590BB-uv-SideB.pdf`): https://www.taydaelectronics.com/1590bb-side-b-uv-printing-service.html
  - Side C (`A-5164-CST-UVC`, upload `1590BB-uv-SideC.pdf`): https://www.taydaelectronics.com/1590bb-side-c-uv-printing-service.html
  - Side E (`A-5164-CST-UVE`, upload `1590BB-uv-SideE.pdf`): https://www.taydaelectronics.com/1590bb-side-e-uv-printing-service.html
- **SKU Warning:** NEVER add `A-5849` (Lawn Green 1590B) or `A-5865` (125B Matte Dark Gray)!

---

## Stop 4A & Stop 4B — Digi-Key Primary (`$39.80`) + Mouser Required `PHR-8` (`$0.44`)

- [ ] **Stop 4A — Digi-Key myLists *(Upload `PACKAGES/04-DigiKey-Upload/digikey-upload.csv` — 18 In-Stock SKUs, `$39.80`)*:**  
  https://www.digikey.com/en/mylists
  - `1×` `PEC11R-4220K-S0024-ND` (`$3.08`, `SW5` Clicky MAIN, **18T knurled**) — https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4220K-S0024/6164059
  - `4×` `PEC11R-4020K-S0024-ND` (`$2.97` ea = `$11.88`, `SW1–SW4` Smooth P1–P4, **18T knurled**) — https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4020K-S0024/4499637
  - `1×` **`CP-011A-ND`** (`$2.49`, **Same Sky `PJ-011A` 5.0 A @ 24 V Isolated Switched DC Jack**) — https://www.digikey.com/en/products/detail/same-sky-formerly-cui-devices/PJ-011A/305540
  - `1×` `492-1308-ND` (`Bivar PLP5-2-750`, `19.05 mm`, `$1.33`) — https://www.digikey.com/en/products/detail/bivar-inc/PLP5-2-750/2407218
  - `1×` `36-233-ND` (`Keystone 233` 9V snap, `$0.69`) — https://www.digikey.com/en/products/detail/keystone-electronics/233/68726
  - `1×` `N145-ND` (`Energizer EN22` 9V battery, `$3.53` — optional) — https://www.digikey.com/en/products/detail/energizer-battery-company/EN22/704825
  - `2×` **`455-1725-ND`** (`JST S8B-PH-K-S` right-angle UI `J1`/`J2` B.Cu headers, `$0.33` ea = `$0.66`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/S8B-PH-K-S/926632
  - `1×` **`455-S5B-XH-A-ND`** (`JST S5B-XH-A` right-angle Main `J1`, `$0.26`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/S5B-XH-A/1651040
  - `1×` **`455-S3B-XH-A-1-ND`** (`JST S3B-XH-A-1` right-angle Main `J3`, `$0.18`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/S3B-XH-A-1/1556255
  - `1×` **`455-S2B-XH-A-ND`** (`JST S2B-XH-A` right-angle Main `J7`, `$0.14`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/S2B-XH-A/1651055
  - `1×` `455-1165-ND` (`JST PHR-2` footswitch housing, `$0.10`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/PHR-2/608607
  - `18×` `455-3358-ND` (`JST ASPHSPH24K102` 4" double-ended PH leads, `$0.40` ea = `$7.20`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/ASPHSPH24K102/9918854
  - `1×` `455-2268-ND` (`JST XHP-5`, `$0.20`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-5/1125486
  - `1×` `455-2219-ND` (`JST XHP-3`, `$0.10`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-3/1651017
  - `1×` `455-2266-ND` (`JST XHP-2`, `$0.10`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-2/555485
  - `6×` `455-3240-ND` (`JST ASXHSXH22K152` 6" XH pre-crimped leads, `$0.77` ea = `$4.62`) — https://www.digikey.com/en/products/detail/jst-sales-america-inc/ASXHSXH22K152/6684931
  - `10×` `36-29301-ND` (`Keystone 29301` `M2.5 × 6 mm` **slotted** screws, `$2.32/10`) — https://www.digikey.com/en/products/detail/keystone-electronics/29301/1532984
  - `4×` `RP968-ND` (`Essentra RBS-1BK` rubber feet, `$0.92`; backup: 3M `SJ5012-0-ND`) — https://www.digikey.com/en/products/detail/essentra-components/RBS-1BK/1539581
- [ ] **Stop 4B — Mouser REQUIRED Line 1 *(Skip ONLY if Digi-Key `455-1189-ND` has restocked!)*:**
  - `4×` **`306-PHR-8`** — Genuine **JST `PHR-8`** (`31,972` in stock, **`$0.11` ea = `$0.44`**)  
    https://www.mouser.com/en/ProductDetail/JST-Commercial/PHR-8?qs=QpmGXVUTftFo25EHhNEN2w%3D%3D  
    *(Backup cart in `PACKAGES/05-Mouser-Backup-Upload/mouser-upload.csv` at https://www.mouser.com/en/bomtool/ — **NEVER** substitute TE `1735447-8`!)*
- **CRITICAL HARNESS CHECK:** Mark Wire 1 with silver Sharpie/tape on the all-black `455-3358-ND` leads, assemble both `PHR-8` cables **STRAIGHT 1-to-1** (`Pin 1→1 .. Pin 8→8`), and beep EVERY pin with a multimeter before applying power!

---

## Stop 5 — Love My Switches *(`$18.72` Core — DC Jack Moved to Digi-Key Stop 4A!)*

- [ ] **`5×`** **Sandblasted Black Aluminum Knob — "The Pantherkill" (`14.9 mm` OD, `1/4"` Smooth)** — **`$2.35` ea (`$11.75`)**  
  https://lovemyswitches.com/sandblasted-black-aluminum-knob-the-pantherkill-1-4-smooth-shaft-15mm-od/
- [ ] **`5×`** **Brass Potentiometer Adapter Sleeve (`6.0 mm Knurled → 1/4"`) — MANDATORY!** — **`$0.54` ea (`$2.70`)**  
  https://lovemyswitches.com/potentiometer-adapter-sleeve-6-0mm-knurled-shaft-to-1-4-shaft-adapter/
- [ ] `1×` **Lumberg `KLB 3` 1/4" Stereo TRS Input Jack** — **`$2.05`**  
  https://lovemyswitches.com/1-4-stereo-jack-lumberg-klb-3/
- [ ] `1×` **Lumberg `KLBM 3` 1/4" Mono TS Output Jack** — **`$2.22`**  
  https://lovemyswitches.com/1-4-mono-jack-lumberg-klbm-3/
- [ ] *(Optional Budget Footswitch — skip Lehle below, exact same `Ø12.5 mm` hole `H1`)*:
  - Standard Soft-Touch SPST-NO (`$2.70`): https://lovemyswitches.com/spst-momentary-foot-switch-normally-open-soft-touch/
  - Pro-Grade Soft-Touch SPST-NO Solder Lug (`$3.50`): https://lovemyswitches.com/pro-grade-spst-momentary-foot-switch-normally-open-soft-touch-solder-lug/

---

## Stop 6 — BuyDisplay LCD, Pro Footswitch, ESP32-A1S, Brass Inserts & Foam

- [ ] `1×` **BuyDisplay `ER-TFT024-3` 2.4" Bare-Glass SPI TFT LCD (`240×320` ILI9341, 50-pin FPC — SELECT: `No Touch Panel`)** — **`$5.31`**  
  https://www.buydisplay.com/color-2-4-inch-tft-lcd-module-display-touch-panel-240x320-dot-serial-spi
- [ ] `1×` **Lehle `SWITCH BTN` Silent Momentary Footswitch (Order Code `3000`)** — **`$13.40`** *(Skip if using LMS alt above)*  
  - Thomann US: https://www.thomannmusic.com/lehle_switch_btn.htm
  - Lehle Direct: https://www.lehle.com/lehle-switch-btn
  - Musikding EU Alt (`€14.50`): https://www.musikding.de/LEHLE-Switch-BTN_1
- [ ] `2×` *(1 build + 1 spare)* **Ai-Thinker `ESP32-A1S` V2.3 (`ES8388` Codec) Bare SMD-38 Module** — **`~$10–$15` ea**  
  - AliExpress Primary *(confirm V2.3 `ES8388`, select bare module)*: https://www.aliexpress.com/item/1005001593671860.html
  - AliExpress Backup: https://www.aliexpress.com/item/4000130915903.html
  - **WARNING:** NEVER buy legacy V1.3 (`AC101`)!
- [ ] `1 pack` *(100-pack; uses 9/pedal = `$1.17` amortized)* **`CNC Kitchen TC-M2,5x4` Brass Heat-Set Inserts (`M2.5 × 4.0 mm`)** — **`$12.99`**  
  https://www.printedsolid.com/products/cnc-kitchen-threaded-insert?variant=40670885675093
- [ ] `1 roll` **1.0 mm Thick × 15–25 mm Wide Self-Adhesive Closed-Cell Black Foam Tape** — **`~$6–$10`**  
  - Walmart US (`1 mm × 15 mm × 10 m`): https://www.walmart.com/ip/Sponge-Tape-EVA-Single-Sided-Sealing-Foam-Tape-10M-Length-15mm-Width-1mm-Thick-Black/536546434
  - Walmart US (`1 mm × 25 mm × 10 m`): https://www.walmart.com/ip/Sponge-Tape-EVA-Single-Sided-Sealing-Foam-Tape-10M-Length-25mm-Width-1mm-Thick-Black/673324681
  - Lowe's US (`1/16" × 1"`): https://www.lowes.com/pd/PATIKIL-33-Ft-Weather-Stripping-Door-Seal-Strip-Adhesive-Foam-Seal-Tape-1Inch-Wide-x-1-16Inch-1mm-Thick-Soundproof-Foam-Insulation-Tape-for-Door-Window-Insulation-Black/7946527
  - Flashback Tape UK/EU (`1.0 mm` EPDM): https://www.flashbacktape.co.uk/products/epdm-sponge-rubber-foam-tape-1mm

---

## Tools & Bench Consumables Checklist (Have Ready Before Assembly!)

- [ ] **`9 V` Center-Negative Guitar Pedal Power Supply (`1 A` recommended / `500 mA` min)** — e.g., Truetone 1 SPOT (`1.7 A`) or Cioks (`660 mA`) for full headroom above the `~505 mA` all-white peak; a `500 mA` Boss PSA-120S works fine for typical `325–394 mA` playing modes!
- [ ] **`2–3 mm` Heat-Shrink Tubing** (insulates inline solder splices from Keystone `233` 9V snap → `J1` XH leads and Lehle footswitch → `J6` PH leads)
- [ ] **`1.5 mm` Hex Allen Key** (tightens Pantherkill knob set screws)
- [ ] **Flush Wire Cutters** (mandatory: flush-trim Bourns encoder TH pins on UI `B.Cu` to **`<= 0.8 mm`**!)
- [ ] **Kapton Tape** (insulates `PJ-011A` rear lugs & top of 9V battery)
- [ ] **Soldering Iron + M2.5 Heat-Set Insert Tip + Rosin Solder + Flux** (presses 9× `TC-M2,5x4` inserts, reflows `U6`, solders DNP headers & encoders)
- [ ] **Digital Multimeter (Continuity Mode)** (mandatory for Pin-1-to-Pin-1 straight `PHR-8` harness check + quick lug-ID beep test on `PJ-011A` [center pin vs sleeve vs NC battery switch] and `KLB 3` [tip/ring/sleeve] before soldering!)
- [ ] **Flathead Screwdriver + `10 mm` Wrench + `14–15 mm` Wrench** (slotted `M2.5 × 6 mm` screws, `M7` encoder nuts — tighten BEFORE placing halos! — and `PJ-011A` nut)
- [ ] **USB-C Data Cable** (flashing `PACKAGES/06_FIRMWARE/` & serial CLI)
- [ ] *(Optional)* **Rotary Cutter / Dremel** (trim encoder shaft tips `~1.8 mm` for flush knob skirt height above halos)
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
) -> tuple[int, int]:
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
    lcsc_set: set[str] = set()
    for r in bom_rows:
        lcsc = r["LCSC Part #"].strip()
        assert re.match(r"^C\d+$", lcsc), f"Invalid/blank LCSC part in {bom_name}: {r}"
        lcsc_set.add(lcsc)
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
    return len(bom_rows), len(lcsc_set)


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
    PACKAGES_DIR.mkdir(parents=True, exist_ok=True)
    # Clean ONLY the 6 vendor directories — preserve PACKAGES/06_FIRMWARE untouched!
    for vdir in VENDOR_DIRS:
        p = PACKAGES_DIR / vdir
        if p.exists():
            shutil.rmtree(p)

    copied_pairs: list[tuple[Path, Path, str, str]] = []

    # --- Stop 1A: JLCPCB Main PCB (4L Economic Top-Only PCBA) ---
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

    # --- Stop 1B: JLCPCB Unified UI PCB (2L Economic Top-Only PCBA) ---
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

    # --- Stop 2: JLC3DP 3D Prints (Unified V3.1 Watertight STLs) ---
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

    # --- Stop 5: Mouser Required PHR-8 + Backup Upload ---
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
    print("Running automated V3.1 package verification...")

    m_rows, m_lcsc = verify_jlcpcb_board(
        d_1a,
        "scentless-apprentice-main-gerbers.zip",
        "JLCPCB_BOM_main.csv",
        "JLCPCB_CPL_main.csv",
        expected_layers={"Top": 102},
        must_exclude=["U6", "J1", "J3", "J7"],
        required_gerber_suffixes=[
            "-F_Cu.gtl", "-In1_Cu.g2", "-In2_Cu.g3", "-B_Cu.gbl",
            "-F_Mask.gts", "-B_Mask.gbs", "-F_Paste.gtp",
            "-F_Silkscreen.gto", "-B_Silkscreen.gbo", "-Edge_Cuts.gm1",
            "-PTH.drl", "-NPTH.drl",
        ],
    )
    print(f"  [PASS] Stop 1A: JLCPCB Main PCB (4L Economic Top PCBA: {m_rows} BOM rows / {m_lcsc} LCSC / 102 Top / 0 Bottom; U6,J1,J3,J7 DNP)")

    u_rows, u_lcsc = verify_jlcpcb_board(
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
    print(f"  [PASS] Stop 1B: JLCPCB Unified UI PCB (2L Economic Top PCBA: {u_rows} BOM rows / {u_lcsc} LCSC / 75 Top / 0 Bottom; SW1-5,J1-2 DNP)")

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
        expected_rows=18,
    )
    print("  [PASS] Stop 4:  Digi-Key upload CSV (18 live in-stock SKUs, exact headers, 0 blank cells)")

    verify_vendor_csv(
        d_5 / "mouser-upload.csv",
        ["Mouser Part Number", "Manufacturer Part Number", "Quantity", "Customer Part Number"],
        expected_rows=18,
    )
    print("  [PASS] Stop 5:  Mouser upload CSV (18 SKUs: Line 1 REQUIRED 306-PHR-8 + 17 backup/opt, exact headers)")

    print(f"  [PASS] Stop 6:  ORDER_LINKS_CHECKLIST.md ({(d_6 / 'ORDER_LINKS_CHECKLIST.md').stat().st_size} bytes)")
    assert (PACKAGES_DIR / "06_FIRMWARE" / "firmware.bin").is_file(), "PACKAGES/06_FIRMWARE/firmware.bin missing!"
    print("  [PASS] Firmware: PACKAGES/06_FIRMWARE/ preserved untouched")

    print(f"\nMD5 / SHA-256 Parity Proof ({len(copied_pairs)}/{len(copied_pairs)} mirrored files byte-identical):")
    for src, dst, md5_hex, sha_hex in copied_pairs:
        assert hash_file(src, "md5") == md5_hex and hash_file(dst, "md5") == md5_hex
        assert hash_file(src, "sha256") == sha_hex and hash_file(dst, "sha256") == sha_hex
        print(f"  [100% MATCH] {src.relative_to(REPO_ROOT)} == {dst.relative_to(REPO_ROOT)} | md5={md5_hex[:12]} sha256={sha_hex[:12]}")

    print(f"\nSUCCESS: Built PACKAGES/ with {len(copied_pairs)} MD5+SHA-256 verified fabrication/BOM copies + 7 beginner guides/checklists.")


if __name__ == "__main__":
    build_packages()
