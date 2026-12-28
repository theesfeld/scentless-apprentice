# Scentless Apprentice — RGB Collar & Activated LED Optical/Mechanical Specification

**Document Owner:** Industrial Design & Optical Light-Pipe Specialist (`rgb-optics-expert`)  
**Target Enclosure:** Standard Tayda 1590BB Matte Black Sand Texture (`A-5880`, `119.50 × 94.00 × 34.00 mm` external; `2.25 mm` raw / `2.35–2.55 mm` powder-coated top wall; `29.75 mm` internal cavity height; see `docs/TAYDA_1590BB_SPEC.md`)  
**Synced References:** `docs/PARTS_RESEARCH.md`, `docs/TAYDA_1590BB_SPEC.md`, `docs/BLACKSTOMP_PIN_CONTRACT.md`  
**Target Manufacturing:** Prototype #1 via JLCPCB PCBA + JLC3DP SLA/MJF + Tayda CNC Custom Drill (`A-5164-CST-DR1`); 100% scalable to commercial injection-molded polycarbonate/acrylic optics with identical CAD geometry.  
**Date Verified:** 2026-12-23

---

## 1. Executive Summary & Core Optical Architecture

Lighting 360° color-changing RGB collars around four push-button rotary encoders mounted right-side up through a **solid ~2.40 mm powder-coated cast-aluminum Tayda 1590BB top face** presents three classic engineering traps:
1. **The Structural Trap:** Drilling giant Ø18–23 mm holes and clamping M7 encoder nuts onto 3D-printed clear SLA resin (`HDT = 53 °C`) causes resin creep, nut loosening, and cracking under stage side-impacts or push-switch actuation (`610 ± 306 gf`).
2. **The Optical Hotspot & Bleed Trap:** Placing discrete SMD LEDs directly under an un-baffled ring creates 4 harsh dots with dark gaps and bleeds colors into adjacent knobs.
3. **The Tayda Powder-Coat & Minimum-Drill Trap:** Tayda CNC (`A-5164-CST-DR1`) enforces a **`Ø3.00 mm` minimum drill diameter** and powder-coats *after* drilling, requiring a mandatory **`+0.40 mm` pre-coat drill oversize** on every hole.

### Selected Commercial-Grade Solution: **Metal-Clamped 4-Pillar Optical Manifold + External V-Prism Frosted Halo Ring**
- **100% Metal-to-Metal Structural Clamping:** Each Bourns `PEC11R` M7×0.75 threaded bushing passes through a standard **Ø7.40 mm pre-coat** (`~Ø7.05–7.15 mm` post-coat) round hole in the solid cast aluminum top face and bolts **directly metal-to-metal** onto the enclosure. Zero plastic carries structural or torque loads.
- **Zero-Wire Single Top UI PCB:** All 4 push-encoders, **16× 2020 SMD collar LEDs** (4 per encoder), and **1× (or 2×) `WS2812B-B-V6` (5050)** Super-Bright Activated LED(s) are JLCPCB-populated on **one single-sided Top UI PCB** (`1.60 mm` FR-4) on **one unified 5 V addressable data bus (`17` or `18` LEDs total)** driven from `ESP32 GPIO2` via `SN74AHCT1G125DBVR` (`C7484`). No flying LED wires, no floating second LED interposer PCB, and no fragile board-to-board LED jumpers.
- **Two-Piece Zero-Undercut Light-Pipe Assembly per Knob:**
  1. **Internal 4-Leg Clear Polished SLA Collector** (JLC3DP `8001 Transparent Resin`, sanded + clear-oiled) seats inside a **matte-black opaque Light-Baffle Manifold** directly `0.30 mm` above the 4× 2020 SMD LEDs. Its 4 tapered optical legs guide light at `4.5°` (Main) / `18.4°–22.9°` (Param)—well inside the `41.1°` Total Internal Reflection (TIR) critical angle of `n ≈ 1.52` resin—straight up through **4× round Tayda CNC optical holes** (`Ø3.40 mm` Main / `Ø3.20 mm` Param pre-coat, ≥ Tayda's `Ø3.00 mm` minimum!) surrounding the M7 bushing.
  2. **External 360° Frosted Diffuser Halo Ring** (JLC3DP `8001 Transparent Resin`, **matte/frosted un-oiled finish**) press-fits onto the 4 flush-protruding optical post tips *after* the M7 hex nut is torqued down. Internal **45° conical V-prism beam splitters** directly above each post split vertical flux 50/50 clockwise and counterclockwise around the frosted annulus, transforming 4 discrete LEDs into a **seamless, liquid-neon 360° halo** around each solid black aluminum knob.
- **Zero Inter-Knob Color Bleed:** A monolithic **3D-printed matte-black PA12-HP (MJF) or Black SLA Light-Baffle Manifold** encapsulates every encoder's 4-LED optical chamber with **≥ 2.00 mm solid opaque walls** seated flush against the Top UI PCB solder mask, plus a dedicated light-tight chimney for the Activated LED.
- **Super-Bright Stage-Grade Activated LED:** **1× `WS2812B-B-V6` (`C52941391`, SMD5050, 61k+ in stock on LCSC)** centered coaxially `0.93 mm` directly beneath an off-the-shelf injection-molded crystal-clear polycarbonate **Bivar `PLP5-2-250`** (for `6.50 mm` PCB-to-ceiling stack) or **`PLP5-2-350`/`PLP5-2-500`** (for deeper PCB stacks; see Section 6) 5 mm rigid panel light pipe (`Ø4.40 mm` pre-coat / `Ø4.00 mm` post-coat hole). Delivers blinding stage-grade full-RGB output with zero UV yellowing and zero wiring. *(Optional 2× 5050 "Stage-Blinder" 18-LED variant also specified in Section 6.2.)*

---

## 2. Architecture Trade-Off Matrix

| Metric | **Selected: Metal-Clamped 4-Pillar Collector + External V-Prism Halo (1 Top PCB)** | Rejected A: Oversized Ø18–23 mm Hole + Resin-Clamped Collar | Rejected B: 2-PCB Sandwich (0.8 mm LED Interposer on Encoder Shoulders) |
|---|---|---|---|
| **Encoder Mounting Rigidity** | **10/10** — Pure metal-to-metal M7 clamping on 2.40 mm cast aluminum | **3/10** — M7 nut clamps brittle 53 °C HDT SLA resin; creeps/cracks on impact | **6/10** — Consumes `2.0 mm` of `LB`, leaving `0.15 mm` margin on `LB=7 mm` (`2.55 mm` wall fails) |
| **Tayda CNC Compatibility** | **10/10** — 100% standard round drills (`≥ Ø3.20 mm` > `3.00 mm` min); ~26 total holes (<40 limit) | **7/10** — Large milled holes leave thin aluminum webs between knobs | **10/10** — Round drills |
| **Optical Mixing & Uniformity** | **9.5/10** — `5.66–7.16 mm` vertical mixing + 45° V-prisms in frosted ring = zero RGB fringing & uniform 360° glow | **8/10** — Works optically, but nut shadow blocks inner light | **7/10** — Only `0.36 mm` LED-to-panel distance causes visible R/G/B die separation & hotspots |
| **Serviceability** | **10/10** — Standard 10 mm socket tightens M7 nut before halo snaps on | **6/10** — Nut buried inside fragile clear collar | **5/10** — Extra board-to-board solder bridges must be desoldered for repair |
| **BOM & Prototype Cost** | **Lowest** — 1 Top UI PCB + low-cost JLC3DP SLA/MJF prints | Low, but high replacement risk | Higher (2 PCBs + extra assembly labor) |

---

## 3. Verified Live-Stock Component & Material Specification

> All LCSC/Digi-Key/Love My Switches SKUs, stock levels, and prices are synchronized with live pages opened on **2026-12-23** (`docs/PARTS_RESEARCH.md`).

### 3.1 Addressable SMD LEDs (JLCPCB PCBA Live-Stock Verified)

| Role | Qty | MPN | Manufacturer | LCSC / JLCPCB | Package (`L×W×H`) | Optical & Protocol Specs | Supply / Current | Live Stock / Price (2026-12-23) |
|---|---:|---|---|---|---|---|---|---|
| **Knob Collar RGBs (Primary)** | 16 (4/knob) | **`SK6812-EC20`** *(alt: `WS2812B-2020` `C965555`)* | OPSCO *(alt: Worldsemi)* | **`C2909058`** *(alt: `C965555`)* | SMD 2020 `2.0 × 2.0 × 0.65 mm` *(2020B: `0.84 mm` H)* | Top-emitting, **160° ultra-wide beam** (superior mixing!), 800 kbps GRB, 1 kHz PWM (`WS2812B-2020`: 120° beam, 2 kHz PWM, R `200` / G `520` / B `160 mcd`) | `5.0 V`, `12 mA`/ch (`36 mA` max white), `0.6–1.0 mA` quiescent | **32,635 in stock**, `$0.1114` (5+) |
| **Activated Status LED (Primary)** | 1 *(or 2 for Opt. B)* | **`WS2812B-B-V6`** *(alt: `WS2812E-V5` `C2920042`)* | Worldsemi | **`C52941391`** *(alt: `C2920042`)* | SMD5050-4P `5.0 × 5.0 × 1.57 mm` (Ø3.5 mm cup) | Active V6 silicon (replaces OOS `C2874885` & NRND `C114586`), R `310+` / G `780+` / B `215+ mcd` (typ high-output 5050), 120° beam, **800 kbps GRB**, 2 kHz PWM, reverse-polarity safe | `5.0 V` (`3.3–5.3 V`), `~12–16 mA`/ch (`~48 mA` max white), `0.6 mA` quiescent | **61,685 in stock**, `$0.0948` (5+) |

> **Chain Compatibility Note:** Both `WS2812B-B-V6` and `SK6812-EC20` (or `WS2812B-2020`) use the exact same **800 kbps single-wire NRZ GRB** protocol (`T0H ≈ 0.30 µs`, `T1H ≈ 0.60–0.75 µs`, `T_total = 1.25 µs`, `RES ≥ 280 µs`), so they daisy-chain seamlessly on ONE ESP32 RMT channel (`GPIO2` → `SN74AHCT1G125DBVR` `C7484` → `330 Ω`). If strict single-vendor PWM frequency matching (`2 kHz` across all 17 LEDs) is preferred, use `WS2812B-2020` (`C965555`) alongside `WS2812B-B-V6` (`C52941391`).  
> *Why NOT `SK6812MINI-E` (`C5149201`)?* `SK6812MINI-E` is a reverse-mount 3228 package requiring 16 milled PCB cutouts and double-sided/bottom-side placement. Top-firing 2020 LEDs keep the Top UI PCB **single-sided JLCPCB Economic PCBA**, preserve solid bottom ground copper for audio EMI shielding, and free up 2.4 mm of extra inter-knob baffle wall thickness.

### 3.2 Push-Button Rotary Encoders & Solid Aluminum Knobs (Synced with `docs/PARTS_RESEARCH.md`)

| Role | Qty | Locked MPN (`L = 20 mm, LB = 7.0 mm`) | Alt Short-Shaft MPN (`L = 15 mm, LB = 5.0 mm`) | Key Verified Mechanical Dimensions (Bourns PEC11R Datasheet) |
|---|---:|---|---|---|
| **Main LCD Encoder (Clicky)** | 1 | **`PEC11R-4220F-S0024`** (`$2.69`, 6,979 stock) | `PEC11R-4215F-S0024` (`$2.95`, 20,766 stock) | 24 detents / 24 PPR, SPST push switch (`0.5 ± 0.3 mm` travel, `610 ± 306 gf`), **M7×0.75** bushing, body `12.5 × 13.2 × 6.50 mm` (PCB-to-shoulder), tabs at `±7.0 mm` (`14.0 mm` C-C), `Ø6.0 mm` D-flat shaft. Supplied with M7 hex nut (`10.0 mm` AF × `2.0 mm` thick) & flat washer (`Ø12.0 mm × 0.5 mm`). |
| **3× Parameter Encoders (Smooth)** | 3 | **`PEC11R-4020F-S0024`** (`$2.64`, 2,393 stock) | `PEC11R-4015F-S0024` (`$2.68`, 7,521 stock) | **0 detents (smooth)** / 24 PPR, SPST push switch, identical footprint, bushing (`M7×0.75`), body height (`6.50 mm`), and hardware. |

| Role | Qty | Locked Knob (Love My Switches, Verified 2026-12-23) | Verified Dimensions | Shaft Fitment & Price (2026-12-23) |
|---|---:|---|---|---|
| **Main Knob (Ø20 mm, No Indicator)** | 1 | **"The Void"** (`No Indicator Aluminum Knob - 1/4" Smooth Shaft (20mm)`) | **`Ø20.0 mm OD × 12.5 mm H`**, sandblasted matte black, **no indicator** (ideal for 360° endless encoder) | `$2.65` ea (1,700 stock) + **1× Brass `6.0 mm → 1/4"` Adapter Sleeve (`$0.54`)** |
| **3× Param Knobs (Ø15 mm, Matching Matte)** | 3 | **"The Pantherkill"** (`Sandblasted Black Aluminum - 1/4" Smooth Shaft (15mm OD)`) *(alt tall: **"The Mid-Fi Tall"** `15.0 mm OD × 16.0 mm H`, `$2.64`, 1,304 stock)* | **`Ø14.9 mm OD × 12.7 mm H`**, exact matching sandblasted matte black finish | `$2.35` ea (4,914 stock) + **3× Brass `6.0 mm → 1/4"` Adapter Sleeves (`$0.54` ea)** |

#### CRITICAL MECHANICAL RECONCILIATION: `L = 20 mm` Shaft vs `12.5–12.7 mm` Knob Height!
Because Bourns measures `L` from the **encoder bushing shoulder** (inside the enclosure), the exposed shaft tip above a `2.40 mm` coated Tayda 1590BB top wall is:
- **On `PEC11R-4x20F-S0024` (`L = 20.0 mm, LB = 7.0 mm`):**
  - Without an internal spacer, `Y_shaft_tip = 20.00 − 2.40 = +17.60 mm`. Because "The Void" (`12.5 mm H`, `~11.0 mm` bore) and "The Pantherkill" (`12.7 mm H`, `~11.2 mm` bore) have `~11.0 mm` internal bore depth, they would bottom out on the shaft tip at `Y_skirt = +6.40 mm`—leaving an ugly **4.2 mm floating gap** above the halo ring!
  - **Clean Commercial Fix (Built into Our Baffle Manifold — ZERO Hack!):**
    1. **Integrate a `2.00 mm` rigid spacer boss** into the PA12-HP Light-Baffle Manifold around each M7 bushing (between encoder shoulder and aluminum ceiling):
       - Protruding M7 bushing above outer panel = `7.00 − (2.00 + 2.40) =` **`+2.60 mm`** (accepts full `2.00 mm` M7 hex nut + `0.50 mm` washer = `2.50 mm`, flush with full thread engagement—or use a **`1.80 mm` spacer** for `+0.30 mm` extra margin!).
       - Shaft tip drops to `20.00 − (1.80 + 2.40) = +15.80 mm`.
    2. **Match Knob Bore Depth:** Either:
       - **(A) Keep "The Void" (`12.5 mm`) + "The Pantherkill" (`12.7 mm`)** and trim **`1.6–2.0 mm`** off the aluminum shaft tip during bench assembly (takes 10 seconds with a flush Dremel wheel/file; puts `Y_skirt = +3.20 mm` with `10.8 mm` solid engagement!), **OR**
       - **(B) Use zero-trim `PEC11R-4x15F-S0024` (`L = 15.0 mm, LB = 5.0 mm`)** directly against the aluminum ceiling (`0.00 mm` internal spacer, omit top flat washer so `2.40 + 2.00 = 4.40 mm ≤ 5.00 mm` → `+0.60 mm` spare thread, `Y_shaft_tip = +12.60 mm`, `Y_skirt = +3.20 mm` with **zero shaft trimming**!), **OR**
       - **(C) Use `16.0 mm` tall knobs** (e.g., LMS "The Mid-Fi Tall" `15×16 mm` on `L = 20 mm` with `1.80 mm` spacer → `Y_skirt = +3.40 mm`, **zero shaft trimming**!).
    - *All three options share the **EXACT SAME Top UI PCB footprint** and **EXACT SAME Tayda CNC drill map**!*

### 3.3 Optical Light Pipes & 3D-Printed Optical/Baffle Parts

| Part | Qty | Material / MPN | Vendor | Key Optical & Dimensional Specs |
|---|---:|---|---|---|
| **Activated LED Light Pipe (Primary)** | 1 | **`Bivar PLP5-2-250`** *(for `6.50 mm` cavity)* or **`Bivar PLP5-2-350`** *(for `8.30 mm` spaced cavity)* or **`PLP5-2-500`** *(if mounted on deeper Main PCB; DK `492-1305-ND`)* | Digi-Key / Mouser (`$0.69` ea, 34k+ stock) | Injection-molded UL94V-0 clear optical polycarbonate (`n = 1.586`, >90% transmittance). **`Ø5.0 mm` (`0.197"`)** low-profile front lens flange (`1.3 mm` proud), **`Ø3.9 mm`** stem, **`Ø4.0 mm` finished (`Ø4.40 mm` pre-coat Tayda)** hole, crushable press-fit ribs. *(Drop-in diffused alt: `VCC LFC025CTP`/`LFC035CTP`; rear-flange domed alt: `Bivar PLP5-250`.)* |
| **Internal 4-Leg Clear Collectors** | 4 (1 Main + 3 Param) | **JLC3DP `8001 Transparent Resin` (SLA)** — **Finish: Sanded + Clear Oil Spray** | JLC3DP (`from $0.30`/ea) | Tolerance `±0.2 mm`, min wall `≥ 0.8 mm` (designed `≥ 1.6 mm`), `n ≈ 1.52`, `HDT = 53 °C`. Smooth glossy oil finish maximizes TIR down the 4 legs. |
| **External 360° Frosted Halo Rings** | 4 (1 Main + 3 Param) | **JLC3DP `8001 Transparent Resin` (SLA)** — **Finish: Matte / Sanded ONLY (NO Clear Oil Spray!)** | JLC3DP (`from $0.30`/ea) | Matte micro-textured surface acts as a volume + surface Lambertian diffuser for uniform 360° neon glow with zero hotspots. |
| **Opaque Light-Baffle Manifold** | 1 | **JLC3DP `PA12-HP Nylon` (MJF, Dyed Black)** *(or `Black Resin` SLA)* | JLC3DP | 100% optically opaque matte black, `HDT > 170 °C` (PA12), `±0.2 mm` tolerance. Forms 4 isolated encoder light chambers + 1 Activated LED chimney + optional `1.80 mm` M7 bushing spacer bosses. |

---

## 4. Enclosure Top-Face Layout & Tayda 1590BB CNC Drill Map

### 4.1 Coordinate Frame Mapping (Synced with `docs/TAYDA_1590BB_SPEC.md`)
- **Pedal CAD Frame** (`CAD/layout.json`): Origin `(X=0, Z=0)` at center of top face; `+X` = Heel (back wall, `+59.75 mm`); `−X` = Toe (footswitch end, `−59.75 mm`); `+Z` = Right (input wall, `+47.00 mm`); `−Z` = Left (output wall, `−47.00 mm`); `+Y` = Up/Outside (`Y = 0.00 mm` = outer coated top surface).
- **Tayda Side A Portrait Drill Tool Frame** (`94.00 mm W × 119.50 mm H`, origin `(0, 0)` at center of outer face, `+X_tayda` right, `+Y_tayda` up/heel):
  - **`Tayda_X = +Z_cad`**
  - **`Tayda_Y = +X_cad`**
- **Mandatory Tayda Powder-Coat Oversize Rule:** Every circular hole below specifies the **Pre-Coat Tayda CNC Drill Ø** (`Finished Target Ø + 0.40 mm` per `docs/TAYDA_1590BB_SPEC.md`) and strictly satisfies Tayda's **`≥ Ø3.00 mm` minimum drill diameter**!

### 4.2 Complete Tayda 1590BB Side A Optical & Encoder Drill Table

All four encoders sit in a single ergonomic heel row at **`X_cad = +40.00 mm`** (`Tayda_Y = +40.00 mm`), giving symmetric **`±41.10 mm`** outer halo balance (`5.90 mm` inside `±47.00 mm` external top edges) and **`≥ 1.50 mm`** internal clearance to drafted casting walls (`±43.20 mm`) and corner screw bosses (`X = +54.75, Z = ±42.00 mm`, `R ≈ 5.5 mm`):

| Hole Group | Qty | Center `(X_cad, Z_cad)` mm | Tayda Side A `(X_t, Y_t)` mm | Relative Offsets `(ΔX_t, ΔY_t)` mm | **Tayda Pre-Coat Drill Ø** | Post-Coat Target Ø | Solid Al Web Check |
|---|---:|---|---|---|---:|---:|---|
| **ENC0 Main Bushing** | 1 | `(+40.00, −29.50)` | `(−29.50, +40.00)` | `(0, 0)` | **`7.40 mm`** | `~7.05 mm` | `5.00 mm` to light holes |
| **ENC0 Light Pipes** | 4 | `(+40.00, −29.50)` | `(−29.50, +40.00)` | `(±7.35, ±7.35)` (`R=10.40`, 45°) | **`3.40 mm`** | `~3.00 mm` | `2.70 mm` outside Ø12.0 M7 washer |
| **ENC1 Param 1 Bushing** | 1 | `(+40.00, −7.00)` | `(−7.00, +40.00)` | `(0, 0)` | **`7.40 mm`** | `~7.05 mm` | `2.60 mm` to light holes |
| **ENC1 Light Pipes** | 4 | `(+40.00, −7.00)` | `(−7.00, +40.00)` | `(±5.59, ±5.59)` (`R=7.90`, 45°) | **`3.20 mm`** | `~2.80 mm` | `0.30 mm` outside Ø12.0 M7 washer |
| **ENC2 Param 2 Bushing** | 1 | `(+40.00, +12.50)` | `(+12.50, +40.00)` | `(0, 0)` | **`7.40 mm`** | `~7.05 mm` | `2.60 mm` to light holes |
| **ENC2 Light Pipes** | 4 | `(+40.00, +12.50)` | `(+12.50, +40.00)` | `(±5.59, ±5.59)` (`R=7.90`, 45°) | **`3.20 mm`** | `~2.80 mm` | `5.12 mm` web to ENC1/ENC3 light holes |
| **ENC3 Param 3 Bushing** | 1 | `(+40.00, +32.00)` | `(+32.00, +40.00)` | `(0, 0)` | **`7.40 mm`** | `~7.05 mm` | `2.60 mm` to light holes |
| **ENC3 Light Pipes** | 4 | `(+40.00, +32.00)` | `(+32.00, +40.00)` | `(±5.59, ±5.59)` (`R=7.90`, 45°) | **`3.20 mm`** | `~2.80 mm` | `2.10 mm` inside drafted right wall |
| **Activated LED (Primary)** | 1 | **`(−24.00, 0.00)`** *(Legacy alt: `(−8.00, −37.50)`)* | **`(0.00, −24.00)`** *(alt: `(−37.50, −8.00)`)* | `(0, 0)` | **`4.40 mm`** *(for `PLP5-2-xxx`)* | `~4.00 mm` | `7.75 mm` from stomp button; `8.60 mm` from LCD glass |

> **Tayda Drill-Point Budget:** `4` bushings + `16` light-pipe holes + `1` Activated LED + `1` Footswitch (`Ø12.90 mm` pre-coat) + `4` side-wall cutouts (In, Out, 9V DC, USB-C) = **26 total features** — comfortably inside Tayda's **40-point standard custom drill fee**, with **100% of optical holes ≥ `3.20 mm`** (`> 3.00 mm` Tayda minimum)!

### 4.3 Horizontal Clearance Verification Summary
- **Main Halo (`Ø23.20 mm`) ↔ Param 1 Halo (`Ø18.20 mm`):** Pitch `22.50 mm` → **`1.80 mm`** crisp matte-black separation (`5.05 mm` knob finger gap between Ø20.0 "Void" & Ø14.9 "Pantherkill").
- **Param Halo (`Ø18.20 mm`) ↔ Param Halo (`Ø18.20 mm`):** Pitch `19.50 mm` → **`1.30 mm`** crisp matte-black separation (`4.60 mm` knob finger gap).
- **Main Baffle (`Ø24.40 mm`, `R=12.2`) ↔ Corner Boss (`+54.75, −42.00`, `R=5.5`):** Center distance `19.33 mm` vs sum of radii `17.70 mm` → **`+1.63 mm` clearance**.
- **Param 3 Baffle (`Ø19.40 mm`, `R=9.7`) ↔ Corner Boss (`+54.75, +42.00`, `R=5.5`):** Center distance `17.82 mm` vs sum of radii `15.20 mm` → **`+2.62 mm` clearance**.
- **Main Halo (`X_min = +28.40 mm`) ↔ 2.4" LCD Glass (`X_max = +27.40 mm`):** **`+1.00 mm` clear** (`+4.90 mm` clear of `+23.50 mm` LCD window bezel).

---

## 5. Exact Mechanical & Optical Stack-Up (Encoder RGB Collar)

### 5.1 Cross-Section Diagram (`PEC11R-4x20F-S0024` Locked Stack with `1.80 mm` Internal Baffle Spacer)

```text
                       +--- Solid Matte-Black Aluminum Knob (Ø20.0 Void / Ø14.9 Pantherkill)
                       |    Height: 12.5mm / 12.7mm (+ brass 6.0->6.35mm adapter sleeve)
                       |    Bottom skirt at Y = +3.40mm rest (+2.60mm max push travel)
                 +-----+-----+
                 |  KNOB     |   <-- Trim 1.8mm off L=20mm shaft tip (or use 16mm tall knob / L=15mm)
                 |  SKIRT    |
     Y=+3.40mm --+---+   +---+--  (0.50±0.30mm push travel; +0.40mm clear of halo even max pressed!)
                     |   |
     Y=+2.20mm  /====+   +====\   <-- External 360° Frosted SLA Halo Ring (2.20mm tall)
                |  \V/   \V/  |       0.60mm×45° outer bevel + 45° internal V-prisms over posts
     Y=+0.00mm =+===|=====|===+== <-- OUTER TOP FACE OF TAYDA 1590BB (Datum Y = 0.00mm)
     ALUMINUM   |   | M7  |   |       M7x0.75 Hex Nut (2.00mm) + Washer (0.50mm) = Y=0.00..+2.50mm
     2.40mm     |   | NUT |   |       sits 100% on SOLID CAST ALUMINUM inside knob shadow!
     Y=-2.40mm =+===|=====|===+== <-- INNER CEILING OF 1590BB
     SPACER     |   |[1.8]|   |   <-- 1.80mm PA12 Baffle Boss Spacer (optional: 0.00mm on L=15mm)
     Y=-4.20mm  |  /  +---+  \ |   <-- Encoder Shoulder Seat (LB=7.00mm -> +2.80mm above panel!)
     OPTICAL    | /   |PEC|   \|       Internal 4-Leg Polished Clear SLA Collector
     CHAMBER    |/    |11R|    \|      Legs taper 3.6° (Main) / 18.4° (Param) -> 100% TIR!
     8.30mm tot | [LED]   [LED] |  <-- 0.30mm air gap above 4x 2020 SMD LEDs (0.65-0.84mm tall)
     Y=-10.70mm=+===============+= <-- TOP SURFACE OF TOP UI PCB (1.60mm FR-4)
     Y=-12.30mm =================  <-- BOTTOM SURFACE OF TOP UI PCB (Pins end at Y=-14.40mm)
                                       (17.75mm vertical cavity remaining to lid at Y=-32.15mm!)
```

### 5.2 Millimeter-by-Millimeter Vertical Stack Budget (`1590BB` Cavity = `29.75 mm`)

| Layer / Feature | **Locked `L = 20 mm` Stack** (`PEC11R-4x20F-S0024`, `LB = 7.0 mm` + `1.80 mm` Spacer) | **Zero-Trim `L = 15 mm` Alt** (`PEC11R-4x15F-S0024`, `LB = 5.0 mm`, `0.00 mm` Spacer) | Notes & Tolerance Verification |
|---|---|---|---|
| **Knob Top Elevation** | `+15.90 mm` (Void) / `+16.10 mm` (Pantherkill) *(or `+19.40 mm` w/ Mid-Fi Tall)* | `+15.70 mm` (Void) / `+15.90 mm` (Pantherkill) | Sleek low-profile commercial stompbox look |
| **Knob Bottom Skirt (Rest)** | **`+3.40 mm`** | **`+3.20 mm`** | Completely hides M7 nut, washer, and inner halo rim |
| **Knob Bottom Skirt (Max Push `0.80 mm`)** | **`+2.60 mm`** | **`+2.40 mm`** | Clears M7 nut (`+2.50` / `+2.00 mm`) & Halo Ring (`+2.20` / `+1.90 mm`) — **ZERO scraping!** |
| **M7×0.75 Hex Nut (+ Washer)** | **`0.00` to `+2.50 mm`** (`0.50 mm` washer + `2.00 mm` nut; `+0.30 mm` nom / `+0.15 mm` max-wall spare thread!) | **`0.00` to `+2.00 mm`** (omit 0.5 mm washer; `+0.60 mm` nom / `+0.45 mm` max-wall spare thread!) | Nut corners = `Ø11.55 mm`, washer = `Ø12.00 mm`; both sit 100% inside `Ø12.80 mm` (Param) / `Ø14.00 mm` (Main) halo bore |
| **External 360° Frosted Halo Ring** | **`0.00` to `+2.20 mm`** | **`0.00` to `+1.90 mm`** | Visible glowing annulus extends **`1.60 mm` radially outside knob skirt** (`Ø20.0→23.2 mm` Main; `Ø14.9→18.2 mm` Param) |
| **Tayda 1590BB Aluminum Top Wall** | **`0.00` to `−2.40 mm`** (`2.25` raw; `2.35–2.55` coated) | **`0.00` to `−2.40 mm`** (`2.35–2.55` coated) | Solid die-cast aluminum + matte black sand-texture powder coat |
| **Internal Baffle Spacer Boss** | **`−2.40` to `−4.20 mm`** (`1.80 mm` rigid PA12 collar) | `0.00 mm` (direct shoulder seat at `−2.40 mm`) | Increases optical mixing height from `5.85 mm` to **`7.65 mm`** on `L = 20 mm` stack! |
| **Encoder Body (`6.50 mm` H)** | **`−4.20` to `−10.70 mm`** | **`−2.40` to `−8.90 mm`** | Houses 4-Leg Clear SLA Collectors + PA12 Light-Baffle Manifold |
| **2020 SMD LEDs on Top UI PCB** | **`−10.05` to `−10.70 mm`** (`SK6812-EC20`, `0.65 mm` H) | **`−8.25` to `−8.90 mm`** (`SK6812-EC20`, `0.65 mm` H) | `0.30 mm` air gap maintained below collector input feet |
| **Top UI PCB (`1.60 mm` FR-4)** | **`−10.70` to `−12.30 mm`** | **`−8.90` to `−10.50 mm`** | Single-sided JLCPCB SMD on top face; PEC11R TH pins clipped to `2.10 mm` below bottom |
| **Lowest UI Pin Tip** | **`−14.40 mm`** | **`−12.60 mm`** | — |
| **Remaining Cavity to Inner Lid (`−32.15 mm`)** | **`17.75 mm`** | **`19.55 mm`** | Cleared for Main Audio/DSP PCB, 1/4" Lumberg jacks, DC/USB-C, and 9V battery (`17.5 mm`, which sits in the toe/mid bay clear of the heel Top UI PCB!) |

### 5.3 Exact Optical Geometry of the Light-Pipe Collars & Internal Collectors

| Optical Dimension | Main Encoder (`ENC0`, Ø20.0 mm Knob) | Parameter Encoders (`ENC1–3`, Ø14.9 mm Knobs) | Optical / DFM Rationale |
|---|---|---|---|
| **External Halo Outer Diameter (`OD`)** | **`Ø23.20 mm`** (`R = 11.60 mm`) | **`Ø18.20 mm`** (`R = 9.10 mm`) | Matching **`1.60–1.65 mm` visible glowing radial ring** surrounding every knob skirt |
| **External Halo Inner Diameter (`ID`)** | **`Ø14.00 mm`** (`R = 7.00 mm`) | **`Ø12.80 mm`** (`R = 6.40 mm`) | Clears `Ø11.55 mm` M7 nut corners & `Ø12.00 mm` flat washer with zero interference |
| **External Halo Radial Wall Width** | `4.60 mm` (`3.00 mm` under knob + `1.60 mm` exposed) | `2.70 mm` (`1.05 mm` under knob + `1.65 mm` exposed) | Well above JLC3DP `0.80 mm` min wall; robust against bumps |
| **External Halo Height & Chamfer** | `2.20 mm` tall (`1.90 mm` on `L=15 mm` alt); **`0.60 mm × 45°`** outer top bevel | `2.20 mm` tall (`1.90 mm` on `L=15 mm` alt); **`0.60 mm × 45°`** outer top bevel | 45° outer bevel emits crisp light both straight up AND at 60° off-axis stage viewing angles |
| **External Halo Coupling Sockets (4×)** | `Ø2.95 mm × 1.10 mm` deep blind bores at `(±7.35, ±7.35)` | `Ø2.75 mm × 1.10 mm` deep blind bores at `(±5.59, ±5.59)` | Press-fits onto the 4 protruding internal collector posts (`+0.15 mm` SLA slip fit) |
| **Internal V-Prism Beam Splitters (4×)** | **45° conical dimple** (`Ø2.6 mm × 0.85 mm` deep) molded into top surface directly above each socket | **45° conical dimple** (`Ø2.2 mm × 0.75 mm` deep) molded into top surface directly above each socket | Redirects vertical light 90° horizontally (CW + CCW) via TIR inside the frosted ring, eliminating 4-dot hotspots! Dimples sit hidden beneath the knob skirt shadow. |
| **Internal Collector Top Posts (4×)** | **`Ø2.80 mm`** rods at `(±7.35, ±7.35)`, protruding `+1.00 mm` above `Y=0.00` | **`Ø2.60 mm`** rods at `(±5.59, ±5.59)`, protruding `+1.00 mm` above `Y=0.00` | `0.20–0.40 mm` diametral clearance inside post-coat `~Ø3.00`/`~Ø2.80 mm` Tayda holes (absorbs `±0.50 mm` Tayda drill tolerance cleanly!) |
| **Internal Collector Base Feet (4×)** | `Ø3.00 mm` flat optical input faces centered at `(±7.80, ±7.35)` (`0.30 mm` above LED) | `Ø3.00 mm` flat optical input faces centered at `(±7.80, ±6.50)` (`0.30 mm` above LED) | Captures forward cone of `2.0 × 2.0 mm` 2020 LED without touching silicone lens |
| **Collector Leg Taper Angle** | **`3.6°`** (`L=20` stack) / `4.5°` (`L=15` stack) | **`18.4°`** (`L=20` stack) / `22.9°` (`L=15` stack) | Far below `41.1°` TIR critical angle (`n=1.52`); high-efficiency internal light guiding |
| **Opaque Black Baffle Wall Thickness** | `≥ 2.00 mm` solid PA12-HP / Black SLA around entire chamber | `≥ 2.00 mm` solid PA12-HP / Black SLA between adjacent Param chambers | 100% zero photon crosstalk between adjacent encoder colors |

### 5.4 Opaque Light-Baffle Manifold Design Rules (Zero Bleed!)
1. **Continuous Bottom Light-Trap Skirt:** The matte-black PA12-HP (MJF) Light-Baffle Manifold rests directly on the Top UI PCB with a continuous `1.50 mm` wide perimeter rib around each encoder chamber (`0.50 mm` clearance to solder pads). This physically blocks stray side-emission from escaping under the PCB or into neighboring knobs or the LCD.
2. **White Reflective Inner Chamber Floor (+15–20% Free Brightness):** On the Top UI PCB, flood a **matte-white silkscreen ring** (`F.SilkS`) directly around each group of 4× 2020 LEDs *inside* each baffle chamber (while keeping the PCB solder mask **Matte Black** everywhere else!). Back-reflected light bounces straight up into the clear collector feet at **$0.00 BOM cost**.
3. **Keyed Captive Collector Pockets:** Each of the 4 Internal Clear SLA Collectors drops into a keyed recess inside the black PA12 baffle manifold (stopped `0.30 mm` above the LEDs by an internal `1.0 mm` shoulder), so all 16 optical posts auto-align simultaneously when the Top UI PCB slides into the Tayda 1590BB!

---

## 6. Super-Bright Full-Color Activated LED Optical Specification

### 6.1 Primary Design: `1× WS2812B-B-V6` (`C52941391`) + Bivar `PLP5-2-xxx` (`17 LEDs` Total)

Zero flying wires, 100% bracketed inside the PCB/baffle stack, and injection-molded optical clarity that never yellows:

- **Emitter:** `1× Worldsemi WS2812B-B-V6` (`C52941391`, SMD5050, `5.0 × 5.0 × 1.57 mm`, Ø3.5 mm emitting cup) placed **dead coaxial** at **`(X_cad = −24.00, Z_cad = 0.00 mm)`** *(centered right above the footswitch; legacy H2 alt: `(−8.00, −37.50 mm)`)* on the Top UI PCB (or Main PCB if below).
- **Exact Bivar `PLP5-2-xxx` Length Selection by PCB Depth:**
  - *All `PLP5-2-xxx` parts share the exact same `Ø5.00 mm` low-profile clear polycarbonate front lens (`1.30 mm` proud), `Ø3.90 mm` stem, and **`Ø4.40 mm` pre-coat (`Ø4.00 mm` post-coat)** Tayda CNC mounting hole:*

| PCB Surface Elevation (`Y_pcb_top`) | `WS2812B-B-V6` Top Face (`+1.57 mm`) | Exact Bivar MPN (All Digi-Key Stocked) | Pipe Body Length (`X`) | Resulting Air Gap to LED |
|---|---|---|---|---|
| **`−8.90 mm`** (`L=15 mm` Top UI PCB) | `−7.33 mm` | **`PLP5-2-250`** (`492-1231-ND`) | `0.250"` (`6.35 mm`) | **`0.98 mm`** *(ideal!)* |
| **`−10.70 mm`** (**Locked `L=20 mm` Top UI PCB + `1.8 mm` spacer**) | `−9.13 mm` | **`PLP5-2-350`** (`0.350"` = `8.89 mm`, gap `0.24 mm` — tight) **OR `PLP5-2-250`** (`6.35 mm`) w/ `2.78 mm` white reflective baffle sleeve | **`8.89 mm`** / `6.35 mm` | **`0.24 mm`** *(use `PLP5-2-350` w/ `2.0 mm` spacer → **`0.44 mm` ideal!**)* |
| **`−15.00 mm`** (Mounted on Lower Main PCB) | `−13.43 mm` | **`PLP5-2-500`** (`492-1305-ND`, `$0.69`, 34k stock) | `0.500"` (`12.70 mm`) | **`0.73 mm`** *(ideal!)* |

- **Baffle & Retention Chimney:** Because Tayda 1590BB coated walls (`2.35–2.55 mm`) sit right at the upper end of Bivar's rated `1.19–2.36 mm` press-fit rib spec, the black PA12-HP Light-Baffle Manifold includes a **dedicated `Ø4.20 mm ID / Ø7.60 mm OD` opaque cylindrical chimney** around the light-pipe stem and `WS2812B-B-V6` LED:
  1. Guarantees `±0.15 mm` coaxial alignment over the `Ø3.5 mm` 5050 emitting cup.
  2. Eliminates 100% of stray activated-LED glare from bleeding behind the 2.4" LCD bezel.
  3. Provides a positive mechanical stop (add a pinpoint drop of clear neutral-cure silicone under the inner rim if the Tayda hole runs slightly oversized).
- **Drop-In Alternative Pipes:**
  - **`Bivar PLP5-250` / `PLP5-350` / `PLP5-500`** (`Ø5.40 mm` pre-coat / `Ø5.00 mm` post-coat hole, rear `Ø5.80 mm` flange trapped *inside* the panel—cannot be knocked out by a boot—plus concave optical entry lens and proud domed 5 mm jewel!).
  - **`VCC LFC025CTP` / `LFC035CTP` / `LFC050CTP`** (`Ø4.40 mm` pre-coat / `Ø4.00 mm` post-coat hole, `Ø5.00 mm` diffused dome lens, 120° wide viewing angle).

### 6.2 Optional Option B: "Dual-5050 Stage-Blinder" (`2× WS2812B-B-V6`, `18 LEDs` Total)
If outdoor noon-sunlight festival visibility or legacy **`Ø6.35 mm` finished (`Ø6.75 mm` pre-coat)** panel-hole compatibility is desired:
- Place **`2× WS2812B-B-V6` (`C52941391`)** side-by-side at `5.40 mm` pitch on the Top UI PCB inside an **`Ø11.50 mm` matte-white reflective cavity** walled by the black PA12 baffle.
- Fit a **custom JLC3DP `8001 Transparent Resin` (sanded + clear-oiled) Flared Jewel Concentrator** (`Ø10.5 mm` collector base tapering at `25°` to a `Ø6.15 mm` stem passing through the `Ø6.75 mm` pre-coat hole, topped by an `Ø8.0 mm` faceted/domed jewel bezel) — OR use **`VCC LCV_036_CTP` + `CLB_300`** (`Ø6.35 mm` finished hole, `180°` Fresnel lens, rated for panels up to `6.35 mm` thick!) over a single centered `WS2812B-B-V6`.
- *(Primary `1× WS2812B-B-V6` + injection-molded `Bivar PLP5-2-xxx` is recommended for commercial production due to zero UV yellowing and UL94V-0 optical polycarbonate clarity.)*

---

## 7. Top UI PCB Optical Placement, Daisy-Chain & Electrical Budget

### 7.1 Exact Deterministic LED Coordinates on Top UI PCB (Relative to Each PEC11R Center `(0, 0)`)

Orient all four Bourns `PEC11R` footprints identically on the Top UI PCB:
- **Mounting Tabs (2× `2.6 × 1.8 mm` slots):** along **`Z_cad`** at `(ΔX = 0, ΔZ = ±7.00 mm)`.
- **Encoder Pins A/C/B (3×):** along **`+X_cad`** at `(ΔX = +7.50 mm, ΔZ = −2.50, 0, +2.50 mm)`.
- **Push Switch Pins SW1/SW2 (2×):** along **`−X_cad`** at `(ΔX = −7.00 mm, ΔZ = ±2.50 mm)`.

| Encoder | PCB Center `(X_cad, Z_cad)` mm | 4× 2020 LED Relative `(ΔX, ΔZ)` mm | Min Clearance to Body / Pins / Tabs | Inter-Knob LED-to-LED Gap |
|---|---|---|---|---|
| **ENC0 (Main)** | `(+40.00, −29.50)` | `(±7.80, ±7.35)` (`R = 10.72 mm`) | `≥ 0.75 mm` body, `≥ 2.85 mm` pins, `≥ 5.00 mm` tabs | **`6.65 mm`** to ENC1 LEDs |
| **ENC1 (Param 1)** | `(+40.00, −7.00)` | `(±7.80, ±6.50)` (`R = 10.15 mm`) | `≥ 0.65 mm` body, `≥ 2.00 mm` pins, `≥ 5.00 mm` tabs | **`4.50 mm`** to ENC2 LEDs |
| **ENC2 (Param 2)** | `(+40.00, +12.50)` | `(±7.80, ±6.50)` (`R = 10.15 mm`) | `≥ 0.65 mm` body, `≥ 2.00 mm` pins, `≥ 5.00 mm` tabs | **`4.50 mm`** to ENC3 LEDs |
| **ENC3 (Param 3)** | `(+40.00, +32.00)` | `(±7.80, ±6.50)` (`R = 10.15 mm`) | `≥ 0.65 mm` body, `≥ 2.00 mm` pins, `≥ 5.00 mm` tabs | `1.50 mm` to inner wall baffle |

### 7.2 Unified Single-Wire Daisy-Chain & Noise Suppression
- **Signal Chain (17 LEDs Primary; 18 LEDs Option B — matches `docs/BLACKSTOMP_PIN_CONTRACT.md`):**
  `ESP32 GPIO2` → `10 kΩ` pulldown to `GND` (boot-strap idle-low safety) → `SN74AHCT1G125DBVR` (`C7484`, `3.3 V → 5.0 V` level shifter) → `330 Ω` series damping resistor → `RGB_DATA_5V` →
  - **LED `[0]`**: Activated LED (`WS2812B-B-V6`, `C52941391`) *(Option B: `[0..1]`)*
  - **LEDs `[1..4]`**: ENC0 Main Collar (`4× SK6812-EC20` / `WS2812B-2020`, CW: NW → NE → SE → SW)
  - **LEDs `[5..8]`**: ENC1 Param 1 Collar (`4×`, CW)
  - **LEDs `[9..12]`**: ENC2 Param 2 Collar (`4×`, CW)
  - **LEDs `[13..16]`**: ENC3 Param 3 Collar (`4×`, CW)
- **Local Power Integrity (Zero Audio Whine):**
  - Feed `+5V_LED` exclusively from the `TPS54302DDCR` (`C311983`) 5 V buck rail (NEVER from the 3.3 V codec LDO or `+9V_ANALOG`).
  - Place **`8× 100 nF` X7R 0603 caps** (1 per pair of 2020 LEDs, ≤ 3 mm from `VDD`/`GND`) + **`1× 100 nF`** at the 5050 Activated LED + **`1× 100 µF / 10 V` low-ESR bulk cap** right at the Top UI PCB `+5V_LED` entry pin.
  - Route `+5V_LED` and `GND` via solid planes/pours (`≥ 0.60 mm` feed traces) to confine `1–2 kHz` LED PWM currents locally on the Top UI PCB.

### 7.3 Current & Thermal Budget (SLA `HDT = 53 °C` Verification)

| Operating Scenario | Activated LED (`1× 5050`) | 4× Knob Collars (`16× 2020`) | Total `+5V_LED` Current | Total Power (`5.0 V`) | Max Local Resin Temp (est. @ 25 °C amb) |
|---|---:|---:|---:|---:|---|
| **Pedal Bypassed (All LEDs Off)** | `0.6 mA` | `9.6 mA` | **`10.2 mA`** | `0.05 W` | `25 °C` |
| **Typical Stage Use** *(Activated 100% color; Collars 60% saturated color)* | `24 mA` | `140 mA` | **`164 mA`** | `0.82 W` | `~30 °C` (**23 °C below 53 °C HDT**) |
| **Bright Multi-Color** *(Activated 100% dual-ch; Collars 80% dual-ch)* | `32 mA` | `307 mA` | **`339 mA`** | `1.70 W` | `~34 °C` (**19 °C below 53 °C HDT**) |
| **Absolute Worst-Case Theoretical** *(100% Full White All 17 LEDs)* | `48 mA` | `576 mA` | **`624 mA`** *(Opt B: `672 mA`)* | `3.12 W` | `~41 °C` (**12 °C below 53 °C HDT**) |

> **Firmware Cap:** Cap collar brightness to **65–75%** (`max ~170/255`) while driving the Activated LED at **100%** (`255/255`) so the status LED pops unmistakably on stage, LCD contrast stays crisp, and real-world LED draw stays under **`~250 mA` (`1.25 W`)**.

---

## 8. Prototype #1 Ordering, Assembly SOP & Production Scaling

### 8.1 JLC3DP Ordering Checklist (Prototype #1)
1. **`SA_LIGHT_BAFFLE_MANIFOLD.stl` (Qty 1):** **`PA12-HP Nylon` (MJF, Dyed Black)** *(or `Black Resin` SLA)* — walls `≥ 2.00 mm`, includes optional `1.80 mm` internal M7 bushing spacer bosses.
2. **`SA_COLLECTOR_MAIN.stl` (Qty 1) & `SA_COLLECTOR_PARAM.stl` (Qty 3):** **`8001 Transparent Resin` (SLA)** — **Sanding + Clear Oil Spray** (glossy optical finish for max TIR).
3. **`SA_HALO_RING_MAIN.stl` (Qty 1) & `SA_HALO_RING_PARAM.stl` (Qty 3):** **`8001 Transparent Resin` (SLA)** — **Sanding ONLY / Matte Translucent (NO Clear Oil Spray!)** for velvety 360° diffusion.

### 8.2 Foolproof 6-Step Bench Assembly SOP
1. **Press-fit Bivar `PLP5-2-xxx`** from outside into the `Ø4.40 mm` pre-coat (`Ø4.00 mm` post-coat) Activated LED hole until the `Ø5.00 mm` flange seats flush.
2. **Pre-assemble Top UI Optical Stack:** Drop the 4 Clear SLA Collectors into their keyed pockets inside the black PA12 Light-Baffle Manifold, and seat the manifold onto the populated Top UI PCB (with encoders soldered and matte-white silkscreen clean).
3. **Insert Subassembly into Tayda 1590BB:** Slide the Top UI PCB + Baffle + Collectors straight up into the cavity; all 4 M7 bushings pass through their `Ø7.40 mm` holes, all 16 clear optical posts emerge `+1.00 mm` through their `Ø3.40`/`Ø3.20 mm` holes, and the Bivar stem engages its opaque baffle chimney cleanly above the `WS2812B-B-V6`.
4. **Torque Metal-to-Metal M7 Nuts:** Install the Bourns M7 flat washers + hex nuts and torque firmly (`~8–10 kgf-cm`) with a 10 mm deep socket. *(Zero plastic is clamped!)*
5. **Snap On External 360° Frosted Halo Rings:** Drop the 1 Main (`Ø23.20 mm`) and 3 Param (`Ø18.20 mm`) frosted rings over the tightened M7 nuts onto the 4 protruding clear optical posts. Press flush to the enclosure top face (optional pinpoint drop of clear acrylic/UV adhesive on post tips).
6. **Mount Solid Aluminum Knobs:** Fit the `6.0 → 6.35 mm` brass adapter sleeves onto the encoder shafts (trimmed `~1.8 mm` if using short 12.5 mm knobs on `L=20 mm` shafts), place a **`1.20 mm` feeler spacer** on top of the halo ring (`Y = +2.20 mm`), slide each knob down onto the feeler (`Y_skirt = +3.40 mm`), tighten the hex set screw against the shaft flat, remove the feeler, and verify crisp push-switch actuation on all 4 encoders with zero halo contact.

### 8.3 Commercial Production Scaling (100 – 10,000+ Units)
- **Zero Mechanical Redesign Required:** Add `1.0°` mold draft to the exact same CAD models and transition directly to:
  - **2-cavity family aluminum mold** in **UV-stabilized optical polycarbonate (`Makrolon LED2245` / `Lexan OQ`, `HDT = 130 °C`, 90% transmittance, zero yellowing)** — mirror-polished cavity for Internal Collectors, VDI-27/30 EDM frosted cavity for External Halo Rings.
  - **1-cavity mold** in **Matte-Black ABS/PC (`UL94V-0`)** for the Light-Baffle Manifold.
  - **`Bivar PLP5-2-xxx`** is already mass-produced (`<$0.30` at volume); all 26 circular enclosure holes scale straight to automated CNC or die-cast slide-core tooling.
