# Scentless Apprentice — Tayda 1590BB (`A-5880`) CNC Drill & UV Print Guide

> **Target Enclosure:** Standard Tayda 1590BB Matte Black Sand Texture (**SKU `A-5880`**; CNC service `A-5164-CST-DR1`, Side A UV service `A-5164-CST-UV1`), mounted **RIGHT-SIDE UP** (all hardware on solid cast box `Side A/B/C/E`; blank 4-screw lid on bottom with zero wires attached!).
> **Order Portal:** Create the combined enclosure + powder coat + CNC drill + UV print order inside the **Tayda Box Tool Dashboard** (`https://drill.taydakits.com/dashboard`).
> **Feature Count:** **32 total features** (well under Tayda's 40-point base CNC fee; 100% of circular drills `≥ Ø3.20 mm` > `Ø3.00 mm` Tayda minimum; mandatory `+0.40 mm` powder-coat oversize ALREADY applied to every diameter!).

---

## 1. Copy-Paste Tayda CNC Drill Coordinates (`https://drill.taydakits.com/dashboard`)

Select **1590BB** (Portrait, lid removed). Enter each coordinate **exactly as listed** (millimeters, 2 decimal places, center origin per face). Always visually verify the 2D unfolded box preview before checkout.

### Side A — Top Face (`94.00 × 119.50 mm` Portrait)

| Ref | Shape | Tayda `X` (mm) | Tayda `Y` (mm) | Pre-Coat Drill / Cutout (mm) | Post-Coat Target | Function / Hardware |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `H1` | circle | `+0.00` | `-42.00` | **`Ø12.90`** | `Ø12.50` | Momentary Footswitch |
| `H2` | circle | `+0.00` | `-24.00` | **`Ø4.30`** | `Ø3.90` | Super-Bright Activated RGB LED |
| `H3` | circle | `-30.00` | `+40.00` | **`Ø7.60`** | `Ø7.20` | ENC1 (PARAM 1) Bushing |
| `H4` | circle | `-10.00` | `+40.00` | **`Ø7.60`** | `Ø7.20` | ENC2 (PARAM 2) Bushing |
| `H5` | circle | `+10.00` | `+40.00` | **`Ø7.60`** | `Ø7.20` | ENC3 (PARAM 3) Bushing |
| `H6` | circle | `+30.00` | `+40.00` | **`Ø7.60`** | `Ø7.20` | ENC4 (PARAM 4) Bushing |
| `H7` | circle | `-31.00` | `+3.50` | **`Ø7.60`** | `Ø7.20` | ENC0 (MAIN) Bushing |
| `O1_NW` | circle | `-35.59` | `+45.59` | **`Ø3.20`** | `Ø2.80` | ENC1 RGB Collector Leg (NW) |
| `O1_NE` | circle | `-24.41` | `+45.59` | **`Ø3.20`** | `Ø2.80` | ENC1 RGB Collector Leg (NE) |
| `O1_SE` | circle | `-24.41` | `+34.41` | **`Ø3.20`** | `Ø2.80` | ENC1 RGB Collector Leg (SE) |
| `O1_SW` | circle | `-35.59` | `+34.41` | **`Ø3.20`** | `Ø2.80` | ENC1 RGB Collector Leg (SW) |
| `O2_NW` | circle | `-15.59` | `+45.59` | **`Ø3.20`** | `Ø2.80` | ENC2 RGB Collector Leg (NW) |
| `O2_NE` | circle | `-4.41` | `+45.59` | **`Ø3.20`** | `Ø2.80` | ENC2 RGB Collector Leg (NE) |
| `O2_SE` | circle | `-4.41` | `+34.41` | **`Ø3.20`** | `Ø2.80` | ENC2 RGB Collector Leg (SE) |
| `O2_SW` | circle | `-15.59` | `+34.41` | **`Ø3.20`** | `Ø2.80` | ENC2 RGB Collector Leg (SW) |
| `O3_NW` | circle | `+4.41` | `+45.59` | **`Ø3.20`** | `Ø2.80` | ENC3 RGB Collector Leg (NW) |
| `O3_NE` | circle | `+15.59` | `+45.59` | **`Ø3.20`** | `Ø2.80` | ENC3 RGB Collector Leg (NE) |
| `O3_SE` | circle | `+15.59` | `+34.41` | **`Ø3.20`** | `Ø2.80` | ENC3 RGB Collector Leg (SE) |
| `O3_SW` | circle | `+4.41` | `+34.41` | **`Ø3.20`** | `Ø2.80` | ENC3 RGB Collector Leg (SW) |
| `O4_NW` | circle | `+24.41` | `+45.59` | **`Ø3.20`** | `Ø2.80` | ENC4 RGB Collector Leg (NW) |
| `O4_NE` | circle | `+35.59` | `+45.59` | **`Ø3.20`** | `Ø2.80` | ENC4 RGB Collector Leg (NE) |
| `O4_SE` | circle | `+35.59` | `+34.41` | **`Ø3.20`** | `Ø2.80` | ENC4 RGB Collector Leg (SE) |
| `O4_SW` | circle | `+24.41` | `+34.41` | **`Ø3.20`** | `Ø2.80` | ENC4 RGB Collector Leg (SW) |
| `O0_NW` | circle | `-36.59` | `+9.09` | **`Ø3.20`** | `Ø2.80` | ENC0 RGB Collector Leg (NW) |
| `O0_NE` | circle | `-25.41` | `+9.09` | **`Ø3.20`** | `Ø2.80` | ENC0 RGB Collector Leg (NE) |
| `O0_SE` | circle | `-25.41` | `-2.09` | **`Ø3.20`** | `Ø2.80` | ENC0 RGB Collector Leg (SE) |
| `O0_SW` | circle | `-36.59` | `-2.09` | **`Ø3.20`** | `Ø2.80` | ENC0 RGB Collector Leg (SW) |
| `W1` | rect | `+9.00` | `+3.50` | **`47.4 × 35.4`, `R2.0`** | `47.0 × 35.0` | 2.4in SPI TFT LCD Window |

### Side B — Back / Heel Wall (`94.00 × 30.00 mm` — 9 V DC & USB-C)

| Ref | Shape | Tayda `X` (mm) | Tayda `Y` (mm) | Pre-Coat Drill / Cutout (mm) | Post-Coat Target | Function / Hardware |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `J_DC` | circle | `+22.50` | `+4.60` | **`Ø13.60`** | `Ø13.20` | Isolated Switched 9V DC Jack (5A) |
| `W_USB` | oval | `-18.00` | `+4.87` | **`13.4 × 7.9`, `R3.7`** | `13.0 × 7.5` | USB-C Programming / Debug Port |

### Side C — Left / Output Wall (`30.00 × 119.50 mm` — Audio Out)

| Ref | Shape | Tayda `X` (mm) | Tayda `Y` (mm) | Pre-Coat Drill / Cutout (mm) | Post-Coat Target | Function / Hardware |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `J_OUT` | circle | `-1.50` | `-38.00` | **`Ø10.00`** | `Ø9.60` | 1/4in Mono TS Output Jack |

### Side E — Right / Input Wall (`30.00 × 119.50 mm` — Guitar In)

| Ref | Shape | Tayda `X` (mm) | Tayda `Y` (mm) | Pre-Coat Drill / Cutout (mm) | Post-Coat Target | Function / Hardware |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `J_IN` | circle | `+1.50` | `-38.00` | **`Ø10.00`** | `Ø9.60` | 1/4in Stereo TRS Input Jack |

---

## 2. Tayda UV Print V2 Upload Guide (Pre-Split Single-Page PDFs)

Tayda's UV uploader accepts **one single-page PDF per ordered face**. Pre-split single-page PDFs (plus the combined 4-page reference `CAD/1590BB-uv-artwork.pdf`) are pre-formatted to **Tayda UV Printing File Preparation Guide V2 (April 2026)**:

| Upload File (Single-Page) | Tayda Face & Service SKU | Exact Artboard Size | Layers Included | Spot Color |
| :--- | :--- | :---: | :--- | :--- |
| **`CAD/1590BB-uv-SideA.pdf`** *(Required)* | **`Side A` (Top Face)** — `A-5164-CST-UV1` | **`90.00 × 115.50 mm`** (Portrait) | `WHITE` (bottom), `CMYK` (top) | `RDG_WHITE` (100% Separation Spot) |
| `CAD/1590BB-uv-SideB.pdf` *(Optional)* | **`Side B` (Back Wall)** — `A-5164-CST-UVB` | **`84.00 × 29.00 mm`** | `WHITE`, `CMYK` | `RDG_WHITE` (100% Separation Spot) |
| `CAD/1590BB-uv-SideC.pdf` *(Optional)* | **`Side C` (Left Wall)** — `A-5164-CST-UVC` | **`29.00 × 110.00 mm`** | `WHITE`, `CMYK` | `RDG_WHITE` (100% Separation Spot) |
| `CAD/1590BB-uv-SideE.pdf` *(Optional)* | **`Side E` (Right Wall)** — `A-5164-CST-UVE` | **`29.00 × 110.00 mm`** | `WHITE`, `CMYK` | `RDG_WHITE` (100% Separation Spot) |

### Mandatory Pre-Flight Checklist Before Paying
1. **Upload the single-page file for each face you order** (for Side A only, upload `1590BB-uv-SideA.pdf` directly—no manual PDF splitting needed!). Side B/C/E labels are pre-rotated (`180°` / `-90°` / `+90°`) to print upright when the pedal sits on the floor.
2. **Color & Outlines:** 100% CMYK + `RDG_WHITE` spot color, **zero RGB objects**, **zero live fonts** (every character is converted to pure cubic Bezier vector outlines via `fontTools`).
3. **Run Tayda's Official PDF Analyzer Tool** (linked directly on the UV Print Dashboard) and confirm `WHITE` + `CMYK` layers detect cleanly.
4. **USB-C Cable Note:** `W_USB` (`13.40 × 7.90 mm`, `R3.70 mm` pre-coat -> `13.0 × 7.5 mm`, `R3.5 mm` post-coat) clears standard USB-C plug overmolds (`10.5–12.5 × 6.0–7.0 mm`) so plugs seat all `6.2 mm` cleanly into `J2`.

---

## 3. 3D-Printed Mechanical & Optical Parts (`FAB/3D/`) — JLC3DP Ordering

| STL File | Qty | Material & Finish (JLC3DP) | Purpose |
| :--- | :---: | :--- | :--- |
| `FAB/3D/chassis.stl` | 1 | **`PA12-HP Nylon` (MJF, Dyed Black)** *(or Black PETG)* | Anti-rattle drop-in carrier: 5-encoder light-baffle manifold (with `1.4 mm` SMD passive reliefs), `ER-TFT024-3` bare-glass ceiling cradle (`0.90 mm` bezel step), Activated LED chimney, shifted 9 V battery pocket w/ `J4` plug bay, 9× CNC Kitchen `TC-M2,5x4` insert bosses (`Ø4.00 × 5.50 mm` / `Ø7.20 mm` OD), lid-recess-trimmed (`|Z|≤41.3 mm`) bottom EPDM foam compression rails |
| `FAB/3D/lcd-clamp.stl` | 1 | **`PA12-HP Nylon` (MJF, Dyed Black)** *(or Black PETG)* | Precision `4.40 mm` rear C-frame spacer seating `BuyDisplay ER-TFT024-3` gently against the `0.90 mm` ceiling bezel step against Unified UI PCB `F.Cu` with wide-open 50-pin FPC / Hirose ZIF bay |
| `FAB/3D/rgb-collector.stl` | 5 | **`8001 Transparent Resin` (SLA) — Sanded + Clear Oil Spray** | High-TIR glossy internal 4-leg optical collector w/ compact rectangular tie frame (`±8.25 × ±7.60 mm`, `≥1.05 mm` SLA walls, `0.000 mm³` collision w/ chassis & PEC11R; 1 unified size ×5!) |
| `FAB/3D/rgb-halo.stl` | 5 | **`8001 Transparent Resin` (SLA) — Matte / Sanded ONLY (NO Clear Oil!)** | Velvety frosted `Ø19.5 × 2.8 mm` (`ID 12.2 mm`) 360° V-prism diffuser halo ring (`≥0.805 mm` radial walls, `1.40 mm` vertical web; 1 unified size ×5!) |
| `FAB/3D/rgb-optics-plate.stl` | 1 | **`8001 Transparent Resin` (SLA)** *(all-in-one single-plate proto option)* | All 5 collectors + 5 frosted halo rings arranged flat on one build plate (sand halos matte, oil collectors glossy after receipt!) |
