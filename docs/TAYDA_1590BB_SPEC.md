# Tayda 1590BB Enclosure — CNC Drilling & UV Printing Engineering Specification

> **Verification Date:** 2026-12-23 / 2026-12-24  
> **Primary Sources:** Official Tayda Custom Drill Service Guide (`taydaelectronics.com/hardware-tools/enclosures/enclosure-custom-drill-service.html`), Official Tayda UV Printing File Preparation Guide V2 (`April 22, 2026`), Official Hammond `1590BB.pdf` drawing, and `stompboxlayout.com` measured enclosure specs.  
> **Purpose:** Single source of truth for CAD engineers, PCB designers, and artwork generators targeting a **Tayda 1590BB** enclosure (`SKU: A-5164`) so CNC drill coordinates and UV print PDFs are copy-paste ready for `https://drill.taydakits.com/dashboard`.

---

## 1. Tayda 1590BB Enclosure SKUs & Mechanical Dimensions

### 1.1 Ordering SKUs (Tayda Electronics)
| Item | Tayda SKU | Unit Price (Qty 1) | Bulk / Notes | Direct URL |
| :--- | :--- | :---: | :--- | :--- |
| **1590BB Matte Black Sand Texture (Primary)** | **`A-5164`** | `$8.99` | Textured matte black powder coat, die-cast aluminum + lid + 4× 6-32 screws | https://www.taydaelectronics.com/1590bb-style-aluminum-diecast-enclosure-matte-black-sand-texture.html |
| 1590BB Matte Black Smooth Powder Coat | `A-1317` | `$7.99` | Smooth matte black alternative | https://www.taydaelectronics.com/1590bb-style-aluminum-diecast-enclosure-matte-black.html |
| 1590BB Raw / Unfinished Aluminum | `A-1007` | `$5.99` | No powder coat (`+0.0 mm` hole allowance) | https://www.taydaelectronics.com/1590bb-style-aluminum-diecast-enclosure.html |
| **1590BB Custom CNC Drill Service (Box)** | **`A-5164-CST-DR1`** | `$4.50` | `$3.50` @ 5+, `$3.00` @ 10+; up to 40 holes (order via Box Tool Dashboard!) | https://www.taydaelectronics.com/hardware-tools/enclosures/enclosure-custom-drill-service.html |
| 1590BB UV Printing Service (Side A / Face) | `A-5865` (or Box Tool) | `$4.99` / side | Side B SKU `A-5164-CST-UVB`; create order directly in Tayda Box Tool Dashboard | https://www.taydaelectronics.com/hardware-tools/enclosures/enclosure-uv-printing-service.html |
| Additional Holes (>40 holes) | `A-99999-CST-DR-H1` | `$0.10` / hole | Only needed if >40 drill/cutout points | — |

> **Ordering Workflow (2026 Tayda System):** Tayda now recommends creating the entire enclosure + powder coat + custom drill + UV print order directly inside the **Tayda Manufacturing Center / Box Tool Dashboard** (`https://drill.taydakits.com/dashboard`) rather than manually pairing cart SKUs.

### 1.2 Verified 1590BB Physical Dimensions (Right-Side-Up Box + Bottom Lid)

> **Important Orientation Note:** Unlike the legacy Hammond build that drilled the lid, **Tayda drills the cast box itself (`Side A–E`), NEVER the lid** (unless separately ordered via `A-5164-CST-DRL`). All hardware mounts **right-side up** into the solid cast top (`Side A`) and side walls (`Sides B–E`); the flat screw-on lid forms the **bottom plate** of the pedal.

| Dimension | Nominal Value (mm) | Notes & Tolerance |
| :--- | :---: | :--- |
| **External Footprint at Open Rim (L × W)** | **`119.50 × 94.00`** | Measured at the widest (lid/rim) end (`4.705" × 3.701"`) |
| **External Top Drilled Face (`Side A`, L × W)** | **`116.90 × 91.40`** | Smaller than rim due to die-casting draft taper (~`1.3 mm` per side total incl. fillet / ~`0.6–0.7 mm` wall draft) |
| **Assembled External Height (Box + Lid)** | **`34.00`** | Box body height `30.00 mm` + lid plate/skirt `4.00 mm` (`2.00 mm` flat lid plate) |
| **Box Body Height (Lid Removed)** | **`30.00`** | Reference height for Side B/C/D/E drill coordinates (measure with lid removed!) |
| **Nominal Cast Wall / Top Thickness** | **`2.25` (raw) / `2.35–2.55` (coated)** | Raw cast wall `~2.1–2.3 mm`; matte sand powder coat adds `~0.15–0.25 mm` |
| **Bottom Lid Plate Thickness** | **`2.00`** | Flat die-cast aluminum cover plate with 4 countersunk 6-32 holes |
| **Internal Cavity (at Top Face, L × W)** | **`~112.66 × 87.16`** | At top ceiling inside walls (widens slightly toward open bottom rim due to draft) |
| **Internal Cavity Usable Height** | **`29.75`** | Measured inside ceiling (`Side A` underside) to inside top of bottom lid (`34.00 - 2.25 top - 2.00 lid`) |
| **Usable Flat Top Area Inside Corner Bosses** | **`104.40 × 78.90`** | Clear rectangular zone inside the 4 corner screw bosses & walls |
| **Corner Screw Centers (4× `6-32 UNC × 1/2"`)** | **`109.50 × 84.00`** | Centered at `(±54.75, ±42.00)` from box center (`5.00 mm` inset from outer rim edges) |
| **Corner Screw Boss Keep-Out** | **`Ø10–11 mm` (reach `~4.0 mm` inward)** | Keep all top/side holes and PCB corners `≥1.5 mm` clear of corner bosses (stay inside `±47 mm` × `±35 mm` near corners!) |
| **External Corner Fillet Radius** | **`~4.7–5.0`** | Outer vertical corner radius |
| **Tayda vs. Hammond Casting Variance** | **`±0.50 mm` (L/W), `±0.3 mm` (wall)** | Tayda 1590BB is its own die-casting, not a relabeled Hammond. Keep `≥1.5 mm` radial margin between internal 3D-printed chassis/PCB and nominal interior walls! |

---

## 2. Tayda CNC Drill Tool Coordinate System & Face Naming

### 2.1 Canonical Face Layout (PORTRAIT Convention — Lid Removed)
Tayda's Box Tool **always defines the 1590BB in PORTRAIT orientation** (`94.0 mm` wide × `119.5 mm` tall) with the **lid removed** and the box unfolded flat as viewed from the **outside**:

```text
                        ┌─────────────────────┐
                        │    SIDE B · TOP     │
                        │    94.0 × 30.0 mm   │
                        │       (0, 0)        │
                        └─────────────────────┘
┌───────────────┐       ┌─────────────────────┐       ┌───────────────┐
│ SIDE C · LEFT │       │    SIDE A · FACE    │       │SIDE E · RIGHT │
│ 30.0 × 119.5  │       │   94.0 × 119.5 mm   │       │ 30.0 × 119.5  │
│    (0, 0)     │       │        +Y ↑         │       │    (0, 0)     │
│               │       │   -X ← (0,0) → +X   │       │               │
│               │       │        -Y ↓         │       │               │
└───────────────┘       └─────────────────────┘       └───────────────┘
                        ┌─────────────────────┐
                        │   SIDE D · BOTTOM   │
                        │    94.0 × 30.0 mm   │
                        │       (0, 0)        │
                        └─────────────────────┘
```

### 2.2 Mandatory Coordinate Rules (Official Tayda Specification)
1. **Independent Center Origin per Face:** Every face (`Side A` through `Side E`) has its **own `(0, 0)` origin at the geometric dead center of that face's FULL outer dimensions** (including rounded corners, with lid removed).
   - **WARNING:** **NEVER** use the smaller UV print artboard dimensions to locate drill origins — doing so shifts every hole!
2. **Axis Signs & Units:**
   - **Millimeters (`mm`) ONLY**, up to **2 decimal places (`0.01 mm`)**.
   - **`+X` = Right**, **`-X` = Left** (from face center).
   - **`+Y` = Up**, **`-Y` = Down** (from face center).
   - All `(X, Y)` coordinates point to the **center** of the hole or cutout, never its edge.
3. **Side-Wall Vertical (`Y`) Reference (Box Depth = `30.0 mm`, Lid Removed):**
   - For **`Side B` (Top) & `Side D` (Bottom)** (`94.0 mm` wide × `30.0 mm` tall):
     - `Y = 0` is `15.0 mm` down from the outer top face (`Side A`) and `15.0 mm` up from the open lid rim.
     - Keep jack/DC/USB-C centers near **`Y = 0` to `±2 mm`** (`13–17 mm` from outer top face) so nuts clear both the top inner fillet and the bottom lid lip (`2.0 mm` lid sits below the rim).
   - For **`Side C` (Left) & `Side E` (Right)** (`30.0 mm` × `119.5 mm`):
     - Verify in the Tayda Box Tool visual preview which axis runs along the `119.5 mm` length vs. the `30.0 mm` height when unfolded (`Side C`/`Side E` unfold outward from `Side A`, so the `30.0 mm` wall depth runs horizontally along `X` and the `119.5 mm` length runs vertically along `Y`; visually verify every hole in the Box Tool 2D preview before submitting!).
4. **Portrait vs. Landscape Pedal Mapping:**
   - **If Scentless Apprentice is built in PORTRAIT (`94 mm W × 119.5 mm H`):**
     - `Side A` = Top control face (heel/knobs toward `+Y`, toe/footswitch toward `-Y`), `Side B` = Back/Top wall (9 V DC + USB-C), `Side E` = Right wall (Guitar Input), `Side C` = Left wall (Audio Output), `Side D` = Front/Toe wall (undrilled). **1:1 match — zero coordinate rotation!**
   - **If Scentless Apprentice is built in LANDSCAPE (`119.5 mm W × 94 mm H`, player at bottom `-Y_land`, heel at top `+Y_land`, Input on right `+X_land`, Output on left `-X_land`):**
     - Rotate top-face coordinates 90° CCW into Tayda Portrait `Side A`: `X_tayda = -Y_land`, `Y_tayda = +X_land` (so Landscape Right/Input maps to `Side B`, Landscape Left/Output maps to `Side D`, Landscape Top/Back/DC/USB-C maps to `Side C`, Landscape Front/Toe maps to `Side E`). Always verify visually in Tayda Box Tool!

### 2.3 Hard CNC Machining Limits, Tolerances & Powder-Coat Allowance
| Parameter | Official Tayda Limit / Rule | Design Action for Scentless Apprentice |
| :--- | :--- | :--- |
| **Minimum Round Hole Diameter** | **`Ø3.0 mm`** (smaller is rejected) | Do not specify `< 3.0 mm` holes (use `≥3.2 mm` raw / `3.6 mm` coated if ever needed) |
| **Maximum Holes per Base Order** | **40 holes** (`$4.50` base) | Scentless Apprentice uses `< 15` holes/cutouts → well under limit |
| **Powder-Coat Oversize Rule** | **`+0.4 mm` to EVERY hole diameter** (mandatory for powder-coated `A-5164`, no exceptions!) | Tayda drills BEFORE powder coating! Apply `+0.4 mm` to all finished clearance diameters (see table below) |
| **CNC Position Tolerance** | **`±0.50 mm`** on `Side A` (top face); **`±1.00 mm`** on `Sides B–E` (side walls) | Never hard-mount rigid PCB-to-wall parts without `≥0.8–1.0 mm` radial clearance; keep USB-C slot oversized by `+1.0 mm` per side! |
| **Rectangular & Oval Cutouts** | Supported in Tayda Box Tool (LCD window + USB-C slot) with **extra milling surcharge**; milled with `Ø3.0 mm` end mill | **Internal corner radius MUST be `≥1.5 mm`** (specify **`R1.6–R2.0 mm`** for LCD window `W1`, and **`10.5 × 4.6 mm` with `R2.3 mm` stadium/oval ends** for the USB-C slot to absorb `±1.0 mm` side-wall tolerance + powder coat + overmold boot clearance!) |
| **Edge & Hole-to-Hole Clearance** | Keep `≥3.0 mm` solid aluminum web between adjacent holes and `≥5.0 mm` from outer edges (avoid corner bosses) | Verify every hole clears corner bosses (`±47 mm × ±35 mm` safe zone near corners) |

### 2.4 Recommended Tayda CNC Drill Diameters for Scentless Apprentice (`A-5164` Powder-Coated)
*(Formula: `Tayda Drill Spec = Finished Clearance Diameter + 0.4 mm Powder Coat Allowance`)*

| Feature | Component | Hardware Thread / Body | Raw Finished Hole | **Tayda `A-5164` Drill Entry** | Notes |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **Footswitch (`H1`)** | Lehle `SWITCH BTN` or LMS Soft-Touch | `M12 × 0.75` (`Ø12.0 mm`) | `Ø12.5 mm` | **`Ø12.9 mm` (or `13.0 mm`)** | Fits both Lehle & LMS identically |
| **4× Rotary Encoders (Standard)** | Bourns `PEC11R-4x20F-S0024` (if nut-mounted only) | `M7 × 0.75` (`Ø7.0 mm`) | `Ø7.2 mm` | **`Ø7.6 mm` (or `7.8 mm`)** | *If concentric RGB light-pipe collar passes through lid, use collar OD + `0.4 mm` per `docs/RGB_OPTICS_SPEC.md`!* |
| **Activated LED (`H2`)** | Bivar `PLP5-2-500` light pipe (or `SSH-LX5091` bezel) | `Ø5.0 mm` press-fit / `Ø6.35 mm` bezel | Per `RGB_OPTICS_SPEC.md` | **Target ID `+ 0.4 mm`** | Press-fit light pipes are sensitive — test `+0.4 mm` or ream gently |
| **2.4" LCD Window (`W1`)** | Waveshare `18366` / `ER-TFT024-3` (`36.72 × 48.96` AA) | Rectangular milled cutout | `47.0 × 35.0 mm` | **`47.4 × 35.4 mm`, `R2.0 mm`** | `~0.8 mm` bezel mask around active area; `R2.0 mm` clears 3 mm mill cleanly |
| **1/4" Audio Jacks (In & Out)** | Lumberg `KLB 3` / `KLBM 3` (or Switchcraft `12B`/`11`) | `3/8-32` (`Ø9.53 mm`) | `Ø9.6 mm` | **`Ø10.0 mm`** | Side wall (`±1.0 mm` pos. tolerance) |
| **9 V DC Jack** | Lumberg `NEB/J 21 C` (or Cliff `FC681473`) | `M12.7` (`1/2"`) isolated | `Ø12.7 mm` | **`Ø13.1 mm` (or `13.2 mm`)** | Side wall; isolated nylon body |
| **USB-C Port Slot** | Hroparts `TYPE-C-31-M-12` (`8.94 × 3.26 mm` tongue) | Oval / stadium slot | `10.0 × 4.2 mm` | **`10.6 × 4.8 mm` oval (`R2.4`)** | Absorbs `±1.0 mm` side-wall tolerance + `+0.4 mm` coat + USB-C plug housing |

---

## 3. Tayda UV Printing Service — Exact PDF & Layer Specification (V2 — April 2026)

### 3.1 Exact 1590BB UV Artboard Dimensions (Mandatory Portrait Orientation)
Tayda's UV print artboards are **strictly smaller than the outer box rim** (inset inside the rounded edges). **Do not resize or rotate the artboard** — Tayda rejects or misaligns PDFs with wrong page dimensions!

| 1590BB Side | Exact Artboard Size (`W × H`, mm) | Orientation | Notes |
| :--- | :---: | :---: | :--- |
| **`Side A` (Top Face)** | **`90.00 × 115.50`** | Portrait (`90` wide × `115.5` tall) | Primary control legend & graphic face (`±0.50 mm` print tolerance) |
| **`Side B` (Top End Wall)** | **`84.00 × 29.00`** | Horizontal (`84` wide × `29` tall) | Back/Top wall (`9V DC` / `USB-C` labels; `±1.00 mm` tolerance) |
| **`Side C` (Left Wall)** | **`29.00 × 110.00`** | Vertical (`29` wide × `110` tall) | Output label (`±1.00 mm` tolerance) |
| **`Side D` (Bottom End Wall)** | **`84.00 × 29.00`** | Horizontal (`84` wide × `29` tall) | Front/Toe wall (`±1.00 mm` tolerance) |
| **`Side E` (Right Wall)** | **`29.00 × 110.00`** | Vertical (`29` wide × `110` tall) | Input label (`±1.00 mm` tolerance) |
| **`Lid` (Bottom Cover Plate)** | **`90.00 × 115.50`** | Portrait (`90` wide × `115.5` tall) | Optional bottom specs/serial/copyleft |

> **Mapping Drill `(0, 0)` onto the UV Artboard:** Both the Drill Tool `(0, 0)` and the UV Print Artboard center `(45.00, 57.75)` on `Side A` share the **exact same geometric center of the enclosure face**! Therefore, any feature at drill coordinate `(dx, dy)` lands on the `90.00 × 115.50 mm` artboard at `(45.00 + dx, 57.75 - dy)` (for top-left-origin SVG/Illustrator) or `(45.00 + dx, 57.75 + dy)` (for bottom-left-origin PDF/ReportLab).

### 3.2 Mandatory PDF Layers, Spot Colors & Export Rules
Tayda prints files **as-is with zero manual pre-press edits**. Every submitted PDF MUST satisfy all 9 rules below:

1. **Color Mode:** **CMYK ONLY** (`CMYK/8`, 300 ppi raster effects if used). **ZERO RGB objects** anywhere in the file.
2. **Vector Only:** Convert **all text to outlines/curves** and expand all strokes before export. Keep all artwork strictly inside the artboard boundary (crop/delete any bleed extending past the edges).
3. **Layer Order & Exact Names (Bottom → Top, matching default `White → CMYK → Gloss` pass order):**
   - **Layer 1 (Bottom): `WHITE`** — Uses Roland VersaWorks spot color swatch **`RDG_WHITE`** (100% tint, Spot Color). **MANDATORY on matte black `A-5164`** under all white AND colored graphics/text! Without `RDG_WHITE`, CMYK ink is translucent and disappears into the black powder coat.
   - **Layer 2 (Middle): `CMYK`** (legacy guides also cite `COLOR`; Tayda's April 2026 V2 guide specifies **`CMYK`**) — All process-color artwork in CMYK. For pure white elements, put them on `WHITE` (`RDG_WHITE`) only (do not cover them with white CMYK fill).
   - **Layer 3 (Top, Optional): `GLOSS-V` (Glossy) or `GLOSS-M` (Matte Varnish)** — Uses Roland VersaWorks spot color swatch **`RDG_GLOSS`** (100% tint, Spot Color). Only include if ordering Gloss/Matte varnish service; omit layer otherwise.
4. **No Overlapping Shapes Within a Layer:** Flatten/merge overlapping colored vector objects (`Pathfinder → Merge` in Illustrator / `Geometry → Divide` in Affinity) so two CMYK objects never double-print ink on top of each other.
5. **Safe Margins & Clearance Around Holes/Cutouts:**
   - Keep all text and graphics **`≥2.0 mm`** inside the artboard perimeter (the artboard is already inset from the curved rim, so `≥2.0 mm` ensures crisp adhesion away from edge curvature).
   - Keep silkscreen/UV legends **`≥1.5–2.0 mm`** clear of every CNC hole/cutout edge (`±0.50 mm` drill tolerance + `±0.50 mm` UV print tolerance = **`±1.00 mm` worst-case combined alignment drift** on `Side A`!).
   - Account for physical hardware outer diameters (`20.0 mm` Main knob + `Ø24 mm` RGB collar; `15.0 mm` Param knobs + `Ø19 mm` RGB collars; `Ø15.5 mm` Lehle button + M12 nut; `Ø14 mm` jack washers) so labels sit cleanly outside shadows/washers.
6. **Hide Guide Layers:** Delete or hide all drill-hole markers, knob outlines, and dark-background preview layers before PDF export — **only `WHITE`, `CMYK`, and optional `GLOSS-V`/`GLOSS-M` may be visible/exported**.
7. **PDF Export Settings:** **PDF 1.7** (or PDF/X-4 preserving layers), **`Include Layers = ON`**, **`Honor Spot Colors = ON`**, **`CMYK Color Space`**, zero downsampling/flattening of spot channels.
8. **Mandatory Pre-Flight Check:** Upload the final PDF to **Tayda's Official PDF Analyzer Tool** (credentials published on Tayda's UV guide: username `pdfman` / password `pdfman`) before linking it to a paid order.
9. **Batch Expectations:** Order 1–2 prototype enclosures first; Tayda notes ~80% color-tone consistency across powder-coat/UV batches.
