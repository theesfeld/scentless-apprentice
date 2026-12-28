# Scentless Apprentice — Verified Production Parts Research & Sourcing Guide

> **Verification Date:** 2026-12-23 / 2026-12-24  
> **Scope:** Complete, live-verified mechanical, optical, electromechanical, and JLCPCB PCBA component specification for the next-generation **Scentless Apprentice** digital multi-effects pedal (Tayda 1590BB CNC-drilled & UV-printed enclosure, 4× push-button rotary encoders with 360° RGB light-pipe collars, 2.4" SPI ILI9341 TFT LCD, USB-C auto-flash, Boss 9 V DC + automatic 9 V battery fallback, and ESP32-A1S ES8388 audio engine).  
> **Data Integrity Rule:** Every part number, stock count, dimension, and price below was verified directly on live manufacturer or distributor product pages. Unverified prices are explicitly marked `TBD`.

---

## Executive Summary & Key Engineering Decisions

| Subsystem | Recommended Part | Vendor / SKU | Unit Price (Qty 1–5) | Stock Verified | Why This Part |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **Enclosure** | Tayda 1590BB Matte Black Sand Texture | Tayda `A-5880` | `$8.99` | In Stock | Matches Tayda CNC Drill (`A-5164-CST-DR1`, `$4.50`) & UV Print (`A-5164-CST-UV1`, `$4.99`) via Box Tool Dashboard *(bare unfinished 1590BB is `A-5164`)* |
| **Main Encoder (Clicky)** | Bourns `PEC11R-4220K-S0024` (18T knurled, 24 detent + SW) | DigiKey `PEC11R-4220K-S0024-ND` | `$3.08` | 4,962 | 18T knurled 6.0 mm shaft (compatible w/ LMS brass sleeve + Pantherkill); `LB = 7.0 mm` M7 bushing |
| **4× Param Encoders (Smooth)** | Bourns `PEC11R-4020K-S0024` (18T knurled, 0 detent + SW) | DigiKey `PEC11R-4020K-S0024-ND` | `$2.97` | 590 | Identical 18T knurled footprint/shaft/bushing to Main; buttery detentless feel |
| **5× Matching Knobs (15 mm)** | LMS "The Pantherkill" Matte Black Aluminum | Love My Switches | `$2.35` | 4,914 | Unified sandblasted matte-black aluminum across all 5 knobs (`MAIN` + `P1–P4`) |
| **5× Shaft Adapter Sleeves** | LMS Brass 6.0 mm Knurled → 1/4" Adapter Sleeve | Love My Switches | `$0.54` | In Stock | Mandatory for zero-wobble concentric fit of 1/4" knobs on 18T knurled 6.0 mm Bourns shafts |
| **2.4" SPI LCD (Ultra-Slim Prod)** | BuyDisplay `ER-TFT024-3` (Bare Glass, No Touch, 50p FPC) | BuyDisplay `ER-TFT024-3` | `$5.31` | In Stock | Ultra-slim `42.72 × 59.26 × 2.60 mm`; mates to Hirose `FH12-50S-0.5SH(55)` (`C202116`) |
| **Footswitch (Primary)** | Lehle `SWITCH BTN` (Order `3000`, wire leads) | Thomann US / Amplified Parts | `$13.40` (EU) / `~$19.95` (US) | Active | 1,000,000 cycles, 1,000 N, silent momentary, `Ø12.5 mm` hole |
| **Footswitch (Budget Drop-In)** | LMS SPST Momentary Soft-Touch (NO) | Love My Switches | `$2.70` | In Stock | Exact same `Ø12.5 mm` hole & momentary NO wiring as Lehle |
| **Audio Jacks (Input / Output)** | Lumberg `KLB 3` (TRS) + `KLBM 3` (TS) | Love My Switches / DigiKey | `$2.05` / `$2.22` | 1,155+ | Compact `29.5 mm` total length saves precious 1590BB cavity space |
| **9 V DC Jack (5.0 A Switched)** | Same Sky `PJ-011A` (5.0 A @ 24 V, isolated PBT) | DigiKey `CP-011A-ND` | `$2.49` | 10,154 | 5.0 A rating (replaces 0.5 A Lumberg!), 100% isolated PBT (`Ø13.60 mm` Tayda drill), NC battery switch |
| **ESP32-A1S (ES8388)** | Ai-Thinker `ESP32-A1S` V2.3 (ES8388 codec) | AliExpress / TinyTronics | `~$10–$15` | External* | **OUT OF STOCK on LCSC (`C277945`)** — must be sourced & hand-reflowed |
| **5 V Buck Converter** | TI `LMR51430XFDDCR` (4.5–36 V in, 3 A, 500 kHz FPWM) | LCSC `C5219260` | Live Quote | In Stock | Forced-PWM 500 kHz eliminates PFM whistle, cool thermal budget |
| **3.3 V LDO** | TI `TLV1117LV33DCYR` (1 A SOT-223) | LCSC `C15578` | `$0.4037` | In Stock | Low dropout (`0.95 V` USB margin), isolated via `FB2` to codec |
| **Audio Dual Op-Amp** | TI `OPA2192IDR` (4.5–36 V, 5.5 nV/√Hz, True RRI+RRO) | LCSC `C110074` | `$1.0866` | 8,150 | Economic PCBA OK (replaces OOS `OPA1678IDR`); true RRI+RRO even on weak 7 V battery |
| **I2C GPIO Expander (16-bit)** | TI `TCA9555PWR` (TSSOP-24, `/INT`, pull-ups) | LCSC `C465732` | `$0.7396` | 18,656 | Cheaper & 5× more stock than `MCP23017`; no GPA7/GPB7 input errata |
| **RGB Collar LEDs (20×)** | OPSCO `SK6812-EC20` (2020 top, 4× per knob) | LCSC `C2909058` | `$0.1114` | 32k+ | Tiny 2×2 mm (`EC20`), Economic Top-Only PCBA |
| **Activated LED + Optical Pipe** | OPSCO `SK6812-B` + Bivar `PLP5-2-750` (`19.05 mm`) | LCSC `C5380881` + DK `492-1308-ND` | `$0.0893` + `$1.33` | 3.6k / 35k | Economic PCBA OK (`SK6812-B`); crystal-clear 5 mm rigid press-fit light pipe |

> **Critical Supply-Chain Alerts Caught During Live Audit:**
> 1. **`ESP32-A1S` (`C277945`) is "Not available now" on LCSC.** JLCPCB cannot turnkey-populate it today. Design the PCB with a verified SMD-38 castellated landing for post-PCBA hot-air/hand soldering, and **explicitly verify the vendor ships the ES8388 (V2.3) variant**, not legacy AC101 stock.
> 2. **Economic PCBA Migration (2026-12-27):** Production Main PCB uses **`SK6812-B` (`C5380881`)** instead of Standard-only `WS2812B-B-V6` (`C52941391`) and **`OPA2192IDR` (`C110074`)** instead of OOS `OPA1678IDR` (`C192421`), making BOTH boards 100% Economic Top-Only PCBA eligible! See `BOM/scentless-apprentice-bom.csv` for the authoritative production BOM.

---

## 1. Enclosure & Tayda Custom Drilling / UV Printing

### 1.1 Primary Enclosure: Tayda 1590BB Die-Cast Aluminum
| Finish | Tayda SKU | Unit Price | Stock | Direct Product URL |
| :--- | :--- | :---: | :---: | :--- |
| **Matte Black Sand Texture (Recommended)** | **`A-5880`** | `$8.99` | In Stock | https://www.taydaelectronics.com/matte-black-sand-texture-1590bb-style-aluminum-diecast-enclosure.html |
| Matte Black Powder Coat | `A-1317` | `$7.99` | In Stock | https://www.taydaelectronics.com/1590bb-style-aluminum-diecast-enclosure-matte-black.html |
| Unfinished / Raw Aluminum (Base SKU) | `A-5164` / `A-1007` | `$5.99` | In Stock | https://www.taydaelectronics.com/1590bb-style-aluminum-diecast-enclosure.html |
| *Alternative: Genuine Hammond* | `1590BBBK` (Mouser `546-1590BB-BK`) | `$16.71` | 469 (2026-12-23) | https://www.hammfg.com/files/parts/pdf/1590BB.pdf |

### 1.2 Mechanical Dimensions & Hammond vs. Tayda Tolerance Comparison
- **Hammond 1590BB Official Drawing (`1590BB.pdf`):**
  - External (at open rim): **`119.50 × 94.00 mm`**, assembled height with lid **`34.00 mm`** (box height `30.00 mm` + lid `4.00 mm` lip / `2.00 mm` lid plate thickness).
  - Wall thickness: **`2.25 mm`** nominal (casting draft taper `~0.6–0.7 mm` per side from top face to rim).
  - Interior cavity: **`112.66 mm` (L) × `87.16 mm` (W) × `29.75 mm` (H)**; usable flat area inside corner screw bosses **`~104.4 × 78.9 mm`**.
  - Cover screw centers (4× `6-32 × 1/2"`): **`109.50 × 84.00 mm`** (`5.0 mm` inset from outer edges; spare black screws: Hammond `1590MS100BK`).
- **Tayda 1590BB Casting Notes:**
  - External nominal: **`119.5 × 94.0 × 34.0 mm`**, wall thickness **`~2.1–2.3 mm`** (`2.3–2.5 mm` with matte sand powder coat!).
  - **Tolerance Rule:** Tayda 1590BB is its own die-casting, not a relabeled Hammond; external and internal faces can vary by **`±0.5 mm`** relative to Hammond STEP models. Keep **≥1.5 mm radial margin** from interior walls/bosses on the 3D-printed chassis and PCB outline.

### 1.3 Tayda CNC Custom Drilling & UV Printing Services
| Service | Tayda SKU | Base Price | Direct URL & Key Design Constraints |
| :--- | :--- | :---: | :--- |
| **1590BB Custom Drill Service (Box)** | **`A-5164-CST-DR1`** | **`$4.50`** (`$3.50` @5+) | https://www.taydaelectronics.com/1590bb-custom-drill-enclosure-service.html |
| **1590BB UV Printing Service (Side A)** | **`A-5164-CST-UV1`** | **`$4.99`** / side | https://www.taydaelectronics.com/1590bb-uv-printing-service.html *(NEVER order `A-5865` 125B!)* |

**Mandatory Tayda CNC Drill Tool & UV Rules (Full Spec in `docs/TAYDA_1590BB_SPEC.md`):**
1. **Round Holes & Powder-Coat Allowance:** Min drill `Ø3.0 mm`, max 40 holes per base service. **Mandatory `+0.4 mm` diameter oversize** on EVERY hole for powder-coated `A-5880` (drilled before coating!). CNC tolerance: **`±0.5 mm`** on Side A (face), **`±1.0 mm`** on Sides B–E (walls).
2. **Rectangular / Slot Cutouts (LCD Window `W1` & Side USB-C Slot `W_USB`):** Supported with extra milling surcharge; milled with `Ø3.0 mm` end mill → **minimum internal corner radius `≥1.5 mm`** (use `R2.0 mm` on `W1`, and `13.4 × 7.9 mm` oval `R3.7 mm` on `W_USB` to clear standard USB-C plug overmolds).
3. **UV Printing Rules (`V2 — April 22, 2026`):** Exact portrait artboards (`Side A: 90.00 × 115.50 mm`, `Side B/D: 84 × 29 mm`, `Side C/E: 29 × 110 mm`), CMYK-only vectorized PDF 1.7 with layers `WHITE` (`RDG_WHITE` spot underbase mandatory on matte black `A-5880`), `CMYK` (merged non-overlapping shapes), and optional `GLOSS-V`/`GLOSS-M` (`RDG_GLOSS`).
4. **Ordering Workflow:** Create the combined enclosure + drill + UV order directly in the **Tayda Box Tool Dashboard** (`https://drill.taydakits.com/dashboard`).

---

## 2. Rotary Encoders (1× Main Menu Clicky + 3× Smooth Parameter)

### 2.1 Recommended Matched Pair: Bourns `PEC11R` 20 mm Shaft (`LB = 7.0 mm` Bushing)
Using the **`20 mm` shaft (`LB = 7.0 mm` M7×0.75 bushing)** is **strongly recommended** over the `15 mm` shaft (`LB = 5.0 mm` bushing) because a Tayda powder-coated 1590BB top wall is `2.3–2.5 mm` thick:
- With `LB = 7.0 mm`: `7.0 mm` thread − `2.4 mm` lid wall − `0.5 mm` washer − `2.0 mm` M7 hex nut = **`2.1 mm` spare thread** (comfortably accepts a recessed RGB light-pipe collar ring or PCB-to-panel gap!), plus **`13.0 mm` of shaft above the bushing** (matches `12.5–12.7 mm` knob bore depth!).
- With `LB = 5.0 mm` (`PEC11R-4x15F-S0024`): only `2.6 mm` of thread protrudes above a `2.4 mm` lid — barely catches an M7 nut with ZERO room for a light-pipe collar lip.

| Role | Qty | MPN | DigiKey PN | Price (Qty 1 / 5+) | Stock (Live) | Detents | PPR | Push SW | Shaft & Bushing | Direct URL |
| :--- | :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| **Main Menu (Clicky)** | 1 | `PEC11R-4220F-S0024` | `PEC11R-4220F-S0024-ND` | **`$2.69` / `$2.312`** | **6,979** | **24** | 24 | Yes (SPST-NO) | `Ø6.0 mm` D-flat, `L=20 mm`, `LB=7.0 mm` M7×0.75 | https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4220F-S0024/4499660 |
| **Param Knobs (Smooth)** | 3 | `PEC11R-4020F-S0024` | `PEC11R-4020F-S0024-ND` | **`$2.64` / `$2.262`** | **2,393** | **0 (Smooth)** | 24 | Yes (SPST-NO) | `Ø6.0 mm` D-flat, `L=20 mm`, `LB=7.0 mm` M7×0.75 | https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4020F-S0024/4499667 |
| *Alt Short (Clicky)* | *1* | `PEC11R-4215F-S0024` | `PEC11R-4215F-S0024-ND` | `$2.95` / `$2.536` | 20,766 | 24 | 24 | Yes | `Ø6.0 mm` D-flat, `L=15 mm`, `LB=5.0 mm` | https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4215F-S0024/4499665 |
| *Alt Short (Smooth)* | *3* | `PEC11R-4015F-S0024` | `PEC11R-4015F-S0024-ND` | `$2.68` / `$2.304` | 7,521 | 0 (Smooth) | 24 | Yes | `Ø6.0 mm` D-flat, `L=15 mm`, `LB=5.0 mm` | https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4015F-S0024/4499661 |

### 2.2 Bourns `PEC11R` Mechanical & Footprint Specifications (From Official Datasheet)
- **Body Size:** `11.7 mm (W) × 12.5 mm (L) × 6.5 mm (H)` below mounting shoulder (`+ 3.5 mm` vertical PCB pins = `~10.0 mm` total depth behind lid if panel-mounted, or `~6.5 mm` component height on a top-facing Control PCB).
- **Bushing:** `M7 × 0.75` threaded metal bushing (`Ø7.0 mm` OD; standard panel hole `Ø7.2 mm`, or oversized concentric hole for translucent light-pipe collar ring). Includes 1× M7 hex nut and 1× flat washer per encoder.
- **Shaft (`F` flatted):** `Ø6.0 mm` with `4.5 mm` flat width; flat length `F = 10.0 mm` on 20 mm shaft (`7.0 mm` on 15 mm shaft).
- **Electrical / Life:** Quadrature 2-bit gray code, `10 mA @ 5 VDC` contact rating, **30,000 rotational cycles** min, **20,000 push-switch cycles** (`0.5 mm` switch travel, `610 ± 200 gf` actuation force).
- **PCB Pinout:**
  - Encoder side (3 pins, `2.5 mm` pitch): Pin A (`-2.5 mm`), Pin C / Common (`0 mm`), Pin B (`+2.5 mm`), row at `y = -7.5 mm` from shaft center.
  - Switch side (2 pins, `5.0 mm` pitch): SW1 (`-2.5 mm`), SW2 (`+2.5 mm`), row at `y = +7.0 mm` from shaft center.
  - Mechanical anchor clips: 2× slotted PTH tabs at `x = ±6.3 mm` (`12.6 mm` span), `y = 0 mm`.
- **RC Hardware Debounce Recommendation:** Bourns datasheet recommends `10 kΩ` pull-ups + `10 kΩ` series + `10 nF` to GND on A/B channels (eliminates contact bounce cleanly before the `TCA9555` interrupt triggers!).

---

## 3. Heavy Solid Machined Aluminum Knobs (Encoder-Matched)

### 3.1 Shaft Adapter Requirement (CRITICAL!)
Bourns `PEC11R` has a **`6.0 mm` D-flat shaft**. Love My Switches solid machined aluminum knobs have a **`1/4"` (`6.35 mm`) smooth bore** with a hex set-screw.
- **Always use 1× Brass Adapter Sleeve per encoder** (`$0.54` each) so the `1/4"` knob centers concentrically on the `6.0 mm` shaft with zero wobble and locks rock-solid under the hex set-screw.
- **UX Advantage for Rotary Encoders:** Because rotary encoders spin continuously (360° endless rotation with no mechanical 0–10 stop), an **indicator-less knob** ("The Void") avoids a misleading pointer line on the Main Menu knob!

### 3.2 Recommended Knob Pairing (Matching Sandblasted Matte Black Aluminum)
| Role | Qty | Product Name | Vendor | Bore | Dimensions (OD × H) | Finish & Indicator | Unit Price | Stock | Direct URL |
| :--- | :---: | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| **Main Menu Knob** | 1 | **No Indicator Aluminum Knob — "The Void"** | Love My Switches | 1/4" smooth (1/16" hex) | **`20.0 mm OD × 12.5 mm H`** | Sandblasted matte black, **NO indicator** | **`$2.65`** | **1,700** | https://lovemyswitches.com/no-indicator-aluminum-knob-the-void-1-4-smooth-shaft-20mm/ |
| **3× Param Knobs** | 3 | **Sandblasted Black Aluminum — "The Pantherkill"** | Love My Switches | 1/4" smooth (1.5 mm hex) | **`14.9 mm OD × 12.7 mm H`** | Sandblasted matte black (white line) | **`$2.35`** | **4,914** | https://lovemyswitches.com/sandblasted-black-aluminum-knob-the-pantherkill-1-4-smooth-shaft-15mm-od/ |
| **4× Shaft Sleeves** | 4 | **Brass Potentiometer Adapter Sleeve (6.0 mm → 1/4")** | Love My Switches | 6.0 mm ID → 6.35 mm OD | Standard sleeve | Solid brass split sleeve | **`$0.54`** | In Stock | https://lovemyswitches.com/potentiometer-adapter-sleeve-6-0mm-knurled-shaft-to-1-4-shaft-adapter/ |
| *Alt Main (Colors)* | *1* | Anodized Aluminum — "The Hi-Fi" | Love My Switches | 1/4" smooth (2 mm hex) | `20.0 mm OD × 12.5 mm H` | 10 anodized colors, painted line | `$2.57` | In Stock | https://lovemyswitches.com/anodized-aluminum-knob-the-hi-fi-1-4-smooth-shaft-20mm-od/ |
| *Alt Param (Fluted)* | *3* | Solid Aluminum — "The Mid-Fi" | Love My Switches | 1/4" smooth (2 mm hex) | `15.0 mm OD × 13.0 mm H` | Vertical textured grip, 10 colors | `$2.05` | In Stock | https://lovemyswitches.com/solid-aluminum-knob-the-mid-fi-1-4-smooth-shaft-15mm-od/ |

**RGB Collar Sizing Guidance for `@rgb-optics-expert`:**
- Main knob skirt OD = **`20.0 mm`** → target visible RGB halo outer ring **`Ø23–25 mm`** (glows `1.5–2.5 mm` cleanly beyond the skirt).
- Parameter knob skirt OD = **`14.9–15.0 mm`** → target visible RGB halo outer ring **`Ø18–20 mm`** (glows `1.5–2.5 mm` beyond the skirt).
- Minimum recommended center-to-center spacing for 3× parameter encoders in a row: **`≥24–26 mm`** (gives `≥5–7 mm` dark aluminum space between glowing halos and comfortable finger clearance).

---

## 4. 2.4" SPI ILI9341 Color TFT LCD Display (Mechanical & Supply Comparison)

All options below share the exact same **ILI9341** driver IC, **240×320** resolution (landscape `320×240`), **4-wire SPI** bus, and **`36.72 × 48.96 mm`** active display area (Tayda CNC top window `W1`: **`47.0 × 35.0 mm`** with `R1.6 mm` corners keeps a clean `~1.0 mm` black bezel mask on all 4 sides!).

| Option | Model / Vendor | Overall Outline (mm) | Thickness | Interface / Mating PCB Part | Voltage | Price | Stock | Verdict |
| :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: | :--- |
| **A (Recommended — Modular / Proto #1)** | **Waveshare `18366`** ("2.4inch LCD Module") | **`70.50 × 43.30`** | `~6.5 mm` (PCB+glass) | **8-pin JST-PH 2.0 mm** cable included! Mates to LCSC **`C265121`** (`S8B-PH-SM4-TB`, `$0.427`) | 3.3 V / 5 V | **`$10.99`** (`$10.59` @10+) | In Stock | **BEST for clean assembly & serviceability.** Plug-and-play cable, 4 corner M2.5 holes, NO rear SD card bulk, fits easily in `104.4 × 78.9 mm` 1590BB interior. |
| **B (Recommended — Ultra-Slim / Production)** | **BuyDisplay `ER-TFT024-3`** (Bare Glass, No Touch) | **`59.26 × 42.72`** | **`2.60 mm`** | **50-pin 0.5 mm FPC**; mates to LCSC **`C2856838`** (`FPC-05FB-50PH20`, `$0.326`) | 3.3 V only | **`$5.31`** | In Stock | **BEST for lowest BOM cost & thinnest Z-stack.** Needs 3D-printed glass cradle/clamp & verified 50-pin FPC pinout (IM[3:0] SPI straps + backlight resistor). |
| **C (Avoid)** | Generic `MSP2401` / `MSP2402` (Red SPI PCB) | `77.18 × 42.72` | `~8–9 mm` | 14-pin 2.54 mm straight header (protrudes!) | 3.3 V / 5 V | `~$6–$10` | Varies | Unreliable clone mounting-hole tolerances, bulky rear SD slot, awkward 14-pin header. |
| **D (Avoid)** | BuyDisplay `ER-TFTM024-3` (Breakout PCB) | `72.70 × 56.00` | `~7.5 mm` | Pin header | 3.3 V / 5 V | `$9.95` | In Stock | **`56.0 mm` height eats 71% of 1590BB usable Y-axis (`78.9 mm`)**, leaving almost no room for encoders & footswitch! |

- **Waveshare `18366` Links:** Product: https://www.waveshare.com/2.4inch-lcd-module.htm | Wiki & Drawings: https://www.waveshare.com/wiki/2.4inch_LCD_Module
  - **8-pin PH2.0 Pinout:** `1 VCC (3.3V)`, `2 GND`, `3 DIN (MOSI)`, `4 CLK (SCK)`, `5 CS`, `6 DC`, `7 RST`, `8 BL` (PWM-dimmable backlight!).
- **BuyDisplay `ER-TFT024-3` Link:** Product & Datasheet: https://www.buydisplay.com/2-4-inch-lcd-tft-display-240x320-ili9341-mcu-spi-rgb-interface (Visual area `38.72 × 50.96 mm`, Active area `36.72 × 48.96 mm`, 4 white LED backlight `~60–80 mA @ ~3.0–3.2 V`).

---

## 5. Momentary Footswitch (Soft-Touch / Silent — GPIO Logic Only)

Because bypass is handled silently inside the ES8388 (`analogBypass`), the footswitch is a **momentary normally-open (SPST-NO) logic input** wired to a 2-pin JST-XH header (`C158012`) on the PCB.

| Tier | Model | Vendor / SKU | Price | Stock | Life Rating | Panel Hole | Dimensions & Depth | Direct URL |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| **Primary (Pro / Boutique)** | **Lehle `SWITCH BTN`** (Order Code `3000`, wire-lead, EAN `4260142210408`) | Thomann US / Amplified Parts | **`$13.40`** (Thomann US) / `~$19.95` (US boutique) | Active | **1,000,000 cycles**, 1,000 N | **`Ø12.5 mm`** (`M12×0.75`) | Overall `22.3 mm`, thread `15.0 mm` (`~12.6 mm` below 2.4 mm lid), button `Ø15.5 mm`, `2.0 mm` travel, `103 mm` leads, max `50 mA / 30 V` | https://www.thomannmusic.com/lehle.html |
| **Budget / Fast-US Drop-In** | **LMS SPST Momentary Soft-Touch (NO, Solder Lug)** | Love My Switches | **`$2.25`** | **14,199** | 30,000 cycles | **`Ø12.5 mm`** (`Ø12 mm` / `15/32"`) | Silent soft-touch, body `12.5 mm` below bushing (`~17 mm` incl. lugs), `2A / 250VAC` | https://lovemyswitches.com/spst-momentary-foot-switch-normally-open-soft-touch-solder-lug/ |

- **Mechanical Interchangeability Win:** Drilling **`Ø12.5 mm`** at the footswitch location (`H1`) accepts **both** the Lehle `SWITCH BTN` and the `$2.25` LMS Soft-Touch switch with zero enclosure changes.

---

## 6. 1/4" Audio Jacks & Boss-Style 9 V DC Jack (with Auto Battery Disconnect)

### 6.1 1/4" Audio Jacks (Input = Stereo TRS for Battery Ground Switch; Output = Mono TS)
| Option | Role | MPN | Vendor / SKU | Price | Stock | Panel Hole | Behind-Panel Envelope | Direct URL |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :--- | :--- |
| **A (Compact — Recommended)** | **Input (Stereo TRS)** | **Lumberg `KLB 3`** | Love My Switches / DigiKey | **`$2.05`** (LMS) | **1,155** (LMS) / 794 (DK) | **`Ø9.5 mm`** (`3/8"`) | Total length **`29.5 mm`** (`~22 mm` inside box), compact insulated PC frame, ≥5,000 cycles | https://lovemyswitches.com/1-4-stereo-jack-lumberg-klb-3/ |
| **A (Compact — Recommended)** | **Output (Mono TS)** | **Lumberg `KLBM 3`** | Love My Switches / DigiKey | **`$2.22`** (LMS) | In Stock (LMS) / 3,094 (DK) | **`Ø9.5 mm`** (`3/8"`) | Same ultra-compact open-frame footprint, Cu-alloy nickel contacts | https://www.lumberg.com/en/products/product/KLBM+3 |
| **B (Classic US Heavy-Duty)** | Input (Stereo TRS) | **Switchcraft `12B`** | DigiKey `SC1094-ND` / LMS | `$3.26` (LMS) | In Stock | `Ø9.5 mm` (`3/8-32`) | `Ø19.1 mm` radial clearance, `~18.8 mm` inward depth; exposed metal lugs | https://www.switchcraft.com/1-4-in-6-35mm-open-frame-jacks-and-shielded-jacks/ |
| **B (Classic US Heavy-Duty)** | Output (Mono TS) | **Switchcraft `11`** | DigiKey `SC1085-ND` | `$5.76` (DK) | In Stock | `Ø9.5 mm` (`3/8-32`) | `Ø19.1 mm` radial clearance, `~18.8 mm` inward depth | https://www.switchcraft.com/1-4-in-6-35mm-open-frame-jacks-and-shielded-jacks/ |

- **Battery Disconnect Wiring (Input TRS Ring):** Solder the 9 V battery snap black wire (`BAT-`) **only** to the Input TRS jack **Ring** lug (never hard-ground `BAT-` on the PCB!). When a mono TS guitar cable is plugged into the input jack, the plug barrel shorts **Ring → Sleeve (GND)**, connecting battery ground cleanly. Unplugging the guitar cable disconnects the battery completely!

### 6.2 Boss-Style 9 V DC Jack (2.1 × 5.5 mm, Center-Negative, Isolated, Switched Battery Disconnect)
| Option | MPN | Vendor / SKU | Price | Stock | Panel Hole | Key Electrical & Mechanical Specs | Direct URL |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | :--- |
| **A (Recommended)** | **Lumberg `NEB/J 21 C`** (Switched DC Jack 2.1 mm) | Love My Switches | **`$1.49`** | In Stock | **`Ø12.7 mm`** (`1/2"`) | **Isolated nylon body** (prevents +9 V sleeve from shorting to grounded aluminum box!), external nut, **3 solder lugs**: Center Pin = `GND`, Outer Sleeve = `+9 V DC`, Switched Shunt Lug = `+9 V Battery` (mechanically opens battery `+` when DC plug is inserted!) | https://lovemyswitches.com/lumberg-switched-dc-power-jack-2-1mm/ |
| **B (Alt)** | **Cliff `FC681473`** | DigiKey `4654-FC681473-ND` | `TBD` | Active | **`Ø12.7 mm`** (`M12.7`) | Isolated PBT body, `2.1 × 5.5 mm`, 1 internal disconnect switch, `12 V / 1 A`. **Never use `FC681474`** (`2.5 mm` pin!). | DigiKey `4654-FC681473-ND` |

---

## 7. JLCPCB PCBA Stocked Active & SMD Components (Live LCSC Audit)

> **JLCPCB Cost Optimization Note:** Parts marked **SMT Basic** incur **$0.00 feeder setup fee**; **SMT Extended** parts incur **$3.00 per unique part number** across the entire PCB batch (shared across all 5 boards!). Passives (0603/0805 resistors, MLCC capacitors, ferrite beads) should strictly use JLCPCB Basic parts.

### 7.1 Core Compute & Audio Module (External Sourcing Required)
| Component | MPN | LCSC Status | Size & Footprint | Sourcing & Warning |
| :--- | :--- | :--- | :--- | :--- |
| **ESP32-A1S (V2.3 — ES8388)** | Ai-Thinker `ESP32-A1S` | **`C277945` — OUT OF STOCK ("Not available now")** | `31.5 × 19.0 × 3.1 mm`, **SMD-38** castellated (`1.27 mm` pitch) | Source externally (`~$10–$15` on AliExpress / TinyTronics / ElectroPeak) and hand-solder/hot-air reflow after JLCPCB PCBA. **CRITICAL: Confirm seller specifies `ES8388` codec (V2.3), NOT legacy `AC101`!** Power supply requires `3.3 V`, `>500 mA` peak, ripple `<30 mV`. Official V2.3 datasheet: https://catalog.tinytronics.nl/product_files/003625_ESP32-A1S-datasheet.pdf |

### 7.2 Verified JLCPCB / LCSC Stocked SMD Parts (All Live-Checked 2026-12-23/24)

| Subsystem | Function | MPN | LCSC # | JLCPCB Tier | Package | Live Stock | Unit Price (Low Qty) | Key Electrical Specs | LCSC Link |
| :--- | :--- | :--- | :---: | :---: | :--- | :---: | :---: | :--- | :--- |
| **Power** | 9 V → 5 V Sync Buck (3 A) | TI `TPS54302DDCR` | **`C311983`** | Extended | TSOT-23-6 | **38,030** | `$0.2507` (5+) | `4.5–28 V` in, `3 A` out, **`400 kHz` + spread spectrum** (zero audible whine!), 45 µA Iq | https://www.lcsc.com/product-detail/C311983.html |
| **Power** | *Alt Buck (2 A)* | TI `LMR51420XDDCR` | `C5246146` | Extended | SOT-23-6 | Active | — | `4.5–36 V` in, `2 A` out, TI Simple Switcher | https://www.lcsc.com/product-detail/C5246146.html |
| **Power** | 5 V → 3.3 V Digital LDO | AMS `AMS1117-3.3` | **`C6186`** | **SMT Basic** | SOT-223 | **98,240** | `$0.2032` (5+) | `1 A`, `1.0–1.3 V` dropout (clean from 5.0 V buck!), tab = `VOUT` (NOT GND!) | https://www.lcsc.com/product-detail/C6186.html |
| **Power** | 5 V → 3.3 V Low-Noise LDO (Codec/Ref) | Richtek `RT9013-33GB` | **`C47773`** | Extended | SOT-23-5 | Active | `~$0.15` | `500 mA`, **75 dB PSRR @ 1 kHz**, MLCC-stable, ultra-low dropout | https://www.lcsc.com/product-detail/C47773.html |
| **Power** | Reverse Polarity / Power-OR P-FET | AOS `AO3401A` | **`C15127`** | **SMT Basic** | SOT-23 | **1,163,175** | `$0.0795` (5+) | `-30 V`, `-4 A`, `47 mΩ @ 10 V`, `60 mΩ @ 4.5 V` | https://www.lcsc.com/product-detail/C15127.html |
| **Power** | 40 V 3 A Schottky Diode | MDD `SS34` | **`C8678`** | **SMT Basic** | SMA | **2,799,260** | `$0.0347` (20+) | `40 V`, `3 A`, `Vf = 0.55 V @ 3 A` (power-OR / USB isolation) | https://www.lcsc.com/product-detail/C8678.html |
| **Power** | 40 V 1 A Schottky Diode | JSCJ `B5819W SL` | **`C8598`** | **SMT Basic** | SOD-123 | **1,152,200** | `$0.0239` (20+) | `40 V`, `1 A`, `Vf = 0.60 V @ 1 A` (compact USB VBUS ORing) | https://www.lcsc.com/product-detail/C8598.html |
| **USB-C** | 16-Pin USB-C Receptacle (R/A) | Hroparts `TYPE-C-31-M-12` | **`C165948`** | Extended | SMD R/A | **181,590** | `$0.1737` (5+) | USB 2.0 + `5 A / 20 V`, `7.35 mm` depth; add 2× `5.1 kΩ` on CC1/CC2! | https://www.lcsc.com/product-detail/C165948.html |
| **USB-C** | USB ESD Protection | ST `USBLC6-2SC6` | **`C7519`** | Extended | SOT-23-6L | **36,280** | `$0.1628` (5+) | Protects D+/D- + VBUS, `3.5 pF` max, `15 kV` air / `8 kV` contact | https://www.lcsc.com/product-detail/C7519.html |
| **USB-C** | USB-to-UART Bridge | WCH `CH340C` | **`C84681`** | Extended | SOP-16 | **53,854** | `$0.5491` (1+) | **Built-in clock (no crystal!)**, 3.3 V/5 V, 2 Mbps, DTR/RTS auto-flash | https://www.lcsc.com/product-detail/C84681.html |
| **USB-C** | Auto-Flash Dual NPN (`EN`/`IO0`) | JSCJ `MMBT3904` | **`C20526`** | **SMT Basic** | SOT-23 | **2,827,200** | `$0.0104` (50+) | 2× needed with 2× `10 kΩ` base resistors for classic ESP32 auto-reset | https://www.lcsc.com/product-detail/C20526.html |
| **Audio** | Low-Noise Dual Audio Op-Amp | TI `OPA1678IDR` | **`C192421`** | Extended | SOIC-8 | **918** | `$0.9911` (1+) | **`4.5 nV/√Hz`**, `0.0001%` THD, **`4.5–36 V` single supply**, R2R out, `10 pA` bias | https://www.lcsc.com/product-detail/C192421.html |
| **I/O Exp** | **16-Bit I2C Expander (Primary)** | TI `TCA9555PWR` | **`C465732`** | Extended | TSSOP-24 | **18,656** | `$0.7396` (1+) | `1.65–5.5 V`, 400 kHz I2C, **internal pull-ups**, `/INT`, 7-bit addr `0x20–0x27` (ES8388 is `0x10` — no conflict!), all 16 pins bidirectional | https://www.lcsc.com/product-detail/C465732.html |
| **I/O Exp** | *Alt 16-Bit I2C Expander* | Microchip `MCP23017-E/SO` | `C47023` | Extended | SOIC-28 | 3,874 | `$1.7445` (1+) | `1.8–5.5 V`, INTA/INTB. **Errata warning:** `GPA7` & `GPB7` are output-only on current silicon! | https://www.lcsc.com/product-detail/C47023.html |
| **RGB Bus** | 3.3 V → 5 V Level Shifter | TI `SN74AHCT1G125DBVR` | **`C7484`** | Extended | SOT-23-5 | **9,255** | `$0.1269` (5+) | TTL `VIH = 2.0 V` accepts 3.3 V GPIO2 cleanly → outputs full 5 V to RGB bus | https://www.lcsc.com/product-detail/C7484.html |
| **RGB LED** | Collar Ring LED (Ultra-Small 2020) | OPSCO `SK6812-EC20` | **`C2909058`** | Extended | SMD 2020 (`2×2×0.65 mm`) | **32,635** | `$0.1114` (5+) | Top-emitting, 160° angle, 800 kbps GRB, 1 kHz PWM; fits 4× tightly around M7 shaft | https://www.lcsc.com/product-detail/C2909058.html |
| **RGB LED** | Collar Ring LED (Reverse-Mount 3228) | OPSCO `SK6812MINI-E` | **`C5149201`** | Extended | SMD 3228 (`3.2×2.8×1.78 mm`) | **207,230** | `$0.0814` (5+) | **Reverse-mount** (shines through PCB cutout from bottom-side PCBA!), up to 1,275 mcd green | https://www.lcsc.com/product-detail/C5149201.html |
| **RGB LED** | Activated LED (Bright 5050 Top) | Worldsemi `WS2812B-B-V6` | **`C52941391`** | Extended | SMD 5050 (`5×5×1.57 mm`) | **61,685** | `$0.0948` (5+) | **Active V6 silicon** (replaces OOS `C2874885` & NRND `C114586`); 310/780/215 mcd, 2 kHz PWM, reverse-polarity safe | https://www.lcsc.com/product-detail/C52941391.html |
| **RGB LED** | *Alt Bright 5050 Top* | Worldsemi `WS2812E-V5` | `C2920042` | Extended | SMD 5050 | **275,050** | `$0.0656` (5+) | High-volume active alternative | https://www.lcsc.com/product-detail/C2920042.html |
| **Headers** | LCD 8-Pin JST-PH 2.0 mm (Waveshare) | JST `S8B-PH-SM4-TB(LF)(SN)` | **`C265121`** | Extended | SMD R/A 2.0 mm | **12,380** | `$0.427` (5+) | Mates directly with Waveshare `18366` included 8-pin cable | https://www.lcsc.com/product-detail/C265121.html |
| **Headers** | LCD 50-Pin 0.5 mm FPC (BuyDisplay) | XUNPU `FPC-05FB-50PH20` | **`C2856838`** | Extended | SMD R/A 0.5 mm | **23,710** | `$0.326` (5+) | Flip-top dual-contact ZIF for `ER-TFT024-3` bare glass | https://www.lcsc.com/product-detail/C2856838.html |
| **Headers** | Off-Board Wire Headers (JST-XH 2.5 mm) | JST `B2B-XH-A` / `B3B-XH-A` / `B4B-XH-A` / `S4B-XH-SM4-TB` | `C158012` / `C144394` / `C144395` / `C161861` | Extended | TH or SMD R/A | **302k / 2.5k+** | `$0.038–$0.46` | 3 A 250 V; keyed plug-in harnesses for footswitch, jacks, DC, battery | https://www.lcsc.com/product-detail/C158012.html |

---

## 8. Activated LED Optical Hardware (Super-Bright Full-Color Stage Indicator)

### Option A — Bracketed PCB-Mounted SMD LED + Rigid Press-Fit Light Pipe (Recommended)
Zero flying wires to the lid! Place `1×` (or `2×` tightly paired) **`WS2812B-B-V6` (`C52941391`)** on the PCB directly beneath hole `H2`, coupled to a crystal-clear polycarbonate rigid panel light pipe:
- **Bivar `PLP5-2-500`** — DigiKey **`492-1305-ND`**, **`$0.69` qty 1** (`$0.481` @10+), **34,078 in stock** (live verified: https://www.digikey.com/en/products/detail/bivar-inc/PLP5-2-500/2407214).
  - Specs: Clear rigid polycarbonate, **5.0 mm domed top lens**, front press-fit panel mount, `0.500"` (`12.7 mm`) length.
  - Same-family length options (all DigiKey stocked, `$0.69–$1.41`): `PLP5-2-125` (`3.2 mm`), `PLP5-2-250` (`6.35 mm`), `PLP5-2-375` (`9.53 mm`), `PLP5-2-500` (`12.7 mm`), `PLP5-2-625` (`15.88 mm`), `PLP5-2-750` (`19.05 mm`) — pick exact length once PCB-to-lid gap is frozen!
  - Alternative: Custom **JLCPCB 3D-printed Clear SLA Resin (`8001` / `UTR-8100` Transparent Resin)** light pipe integrated with the 4× knob collar rings in a single print batch!

### Option B — Through-Hole 5 mm Clear Addressable RGB LED (Direct Panel Mount)
- **SparkFun `12999` (`COM-12999`)** — DigiKey **`1568-12999-ND`**, **`$4.75` per 5-pack** (`$0.95`/LED), **140 packs in stock** (live verified: https://www.digikey.com/en/products/detail/sparkfun-electronics/12999/5673800). 5 mm clear lens PTH WS2812.
- **Panel Holder:** **Lumex `SSH-LX5091`** — DigiKey **`67-1332-ND`**, **`$0.17` qty 1**, black nylon 5 mm bezel (`Ø6.35 mm` panel hole).

---

## 9. Mechanical Hardware: 9 V Battery, Heat-Set Inserts, Feet & Cabling

| Item | Qty / Pedal | MPN / Spec | Vendor / SKU | Price | Stock | Mechanical Specs & Notes | Direct URL |
| :--- | :---: | :--- | :--- | :---: | :---: | :--- | :--- |
| **9 V Battery Snap** | 1 | **Keystone `233`** | DigiKey `36-233-ND` | **`$0.69`** | **38,403** | 6" (`152.4 mm`) wire leads, vinyl-insulated snap (IEC 6F22: `48.5 × 26.5 × 17.5 mm` cradle) | https://www.digikey.com/en/products/detail/keystone-electronics/233/68726 |
| **Rubber Feet** | 4 | **3M `SJ-5012 (BLACK)`** | DigiKey `SJ5012-0-ND` | `$0.137` (**MOQ 56 = `$7.67`**) | **441,392** | `Ø12.70 × 3.50 mm` tapered polyurethane adhesive bumper; no enclosure holes needed | https://www.digikey.com/en/products/detail/3m/SJ-5012-BLACK/30809 |
| **Brass Heat-Set Inserts (M2.5)** | 4–8 | **CNC Kitchen `TC-M2,5x4`** (`M2.5 × 4.0 mm`) | Printed Solid | **`$12.99`** / 100 pcs | In Stock | Lead-free brass, double-knurled; ideal for mounting PCB & LCD clamp to 3D-printed PETG/PA12 chassis (`Ø4.0 mm` boss hole) | https://www.printedsolid.com/products/cnc-kitchen-threaded-insert |
| **Brass Heat-Set Inserts (M3)** | 4 | **CNC Kitchen / Ruthex `M3 × 5.7 mm`** (or `M3 × 3.0 mm` short) | Printed Solid | **`$11.00`** / 100 pcs | In Stock | Heavy-duty chassis anchors if M3 bosses fit (`Ø4.0 mm` pilot hole) | https://www.printedsolid.com/products/cnc-kitchen-threaded-insert |
| **Pre-Crimped JST-XH Leads** | 1 set | JST `XHP-2`/`XHP-3`/`XHP-4` + `ASXHSXH22K152` (6", 22 AWG) | DigiKey `455-3240-ND` / LCSC `C144401` | `$0.02–$1.10` | In Stock | Zero crimping required for prototype #1; solder free end to panel jacks/switch | https://www.digikey.com/en/products/detail/jst-sales-america-inc/ASXHSXH22K152/6684931 |
| **3D-Printed Chassis & Collars** | 1 set | Opaque Black **PETG / PA12-MJF** (chassis + light baffles) + **Clear/Frosted SLA Resin** (4× RGB collars) | JLCPCB 3D Printing / In-house | `~$8–$18` | On-Demand | PETG/PA12 resists stage heat & soldering iron heat-set inserts; SLA resin (`8001` / `UTR-8100`) gives optical clarity for 360° RGB halos | — |

---

## 10. Estimated Prototype #1 Unit BOM Cost (1 Pedal — See `BOM/scentless-apprentice-bom.xlsx` for Live Totals)

| Category | Verified 1-Pedal Core | Notes |
| :--- | :---: | :--- |
| Tayda 1590BB (`A-5880`) + CNC Drill (`A-5164-CST-DR1`, 32 feat) + UV Print (`A-5164-CST-UV1`) | `$18.48` *(+~$3 cutouts)* | Order together via Tayda Box Tool Dashboard (`drill.taydakits.com/dashboard`) |
| Digi-Key (`BOM/digikey-upload.csv` — 18 in-stock SKUs: `5×` 18T knurled `PEC11R-4x20K`, `PJ-011A` 5A DC, `PLP5-2-750`, R/A headers, factory JST KR cables, XH leads, screws, feet) | `$35.33` (`$36.33` order) | Live-verified 2026-12-27 |
| Mouser (`BOM/mouser-upload.csv` — 100% OPTIONAL backup only) | `$0.00` | **ELIMINATED!** All required cables (`455-3480-ND`, `455-3444-ND`) are in stock at Digi-Key |
| Love My Switches (`5×` Pantherkill + `5×` brass sleeves + Lumberg `KLB 3` / `KLBM 3`) | `$18.72` | DC jack moved to Digi-Key `CP-011A-ND` |
| 2.4" SPI ILI9341 Bare-Glass LCD (BuyDisplay `ER-TFT024-3`, **No Touch Panel**) | `$5.31` | Direct 50-pin FPC to UI `J3` (`C202116`) |
| Footswitch (`Lehle SWITCH BTN` / LMS Soft-Touch) | `$13.40` (or `$2.70`) | Same `Ø12.5 mm` hole `H1` |
| Heat-Set Inserts (`CNC Kitchen TC-M2,5x4`, 9/pedal amortized) | `$1.17` (`$12.99` 100-pk) | `Ø4.00 × 5.50 mm` holes / `Ø7.20 mm` bosses in `chassis.stl` |
| JLCPCB / LCSC Economic Top-Only SMT (priced actives/LEDs/connectors) | `$8.15` (`$16.30` 2-board) | **BOTH Main (102 SMT) & UI (75 SMT) are 100% Economic Top-Only PCBA!** |
| External `ESP32-A1S` V2.3 (`ES8388`) + EPDM Foam + JLCPCB Fab / JLC3DP Prints | *Live Quote / External* | `~$10–$15`/module + live JLCPCB/JLC3DP quote |
| **Verified Priced Core Subtotal (Excl. Quotes, ESP32-A1S, Foam & Shipping)** | **`$100.56`** | Prototype #1 core outlay incl. MOQ/spares = **`$121.53`** (see `BOM/other-vendors-cart.md`) |
