# Scentless Apprentice V3.1 — Step-by-Step Vendor Ordering & Cart Checklist

> **BOM Package Version:** Production V3.1 (Verified 2026-12-27)  
> **Synced 1:1 With:** `FAB/PCB/schematics_bom.json` (`106` Main + `82` Unified UI = `188` PCB instances; **`177` Economic Top-Only SMT** [`102` Main + `75` UI] + `11` hand-soldered DNP), `FAB/PCB/PINOUT.md`, `FAB/3D/` (4 unified watertight STLs + 10-shell plate), and `CAD/TAYDA_DRILL_AND_UV_GUIDE.md` (**32 CNC features**).  
> **Package Files in `BOM/`:**
> - [`scentless-apprentice-bom.xlsx`](scentless-apprentice-bom.xlsx) — 6-tab Excel workbook (`Summary & Cost`, `Full Master BOM`, `Off-Board Order Sheet`, `Main PCBA (LCSC)`, `UI PCBA (LCSC)`, `Vendor Split`) with live formulas **and** cached numeric values
> - [`scentless-apprentice-bom.csv`](scentless-apprentice-bom.csv) — Unified master BOM (Sections A–E, 98 lines)
> - [`digikey-upload.csv`](digikey-upload.csv) — Ready-to-upload Digi-Key BOM Manager / Fast Add CSV (**18 live in-stock SKUs**, **`$36.33`** — includes factory-assembled 1:1 JST KR cables!)
> - [`mouser-upload.csv`](mouser-upload.csv) — **100% OPTIONAL** Mouser backup BOM CSV (`$0.00` required! 18 backup/optional SKUs only)

---

## Critical Alerts Before Ordering

1. **BOTH PCBs Now Qualify for Cheap `Economic` Single-Sided Top-Only PCBA!** Select **`Economic`** + **`Assemble top side`** on JLCPCB for **both** the 4-layer Main PCB (`102` Top / `0` Bottom; `U6` and right-angle `J1/J3/J7` are DNP) AND the 2-layer Unified UI PCB (`75` Top / `0` Bottom; `SW1–SW5` and right-angle `J1/J2` are DNP). Every single SMT part on both boards is live in-stock Economic-eligible!
2. **ZERO DIY 8-Pin Cable Assembly & Mouser Eliminated! (`A08KR08KR26E102A` / DigiKey `455-3480-ND`):** Both inter-board 8-pin buses (`Main J5 ↔ UI J1` and `Main J4 ↔ UI J2`) now use genuine **JST factory-assembled straight `1:1` KR cables** (`2× 455-3480-ND`, `$1.41` ea, 3,884 in stock) + **`1× A02KR02KR26E102A`** (`455-3444-ND`, `$1.01`, cut in half = 2× footswitch pigtails for `J6`). Per JST Drawing **`GAM-525`** & **`eKR-F`**, the **`A`** suffix is strictly **Pin 1→1 straight** (NEVER order `B` suffix!), mates directly with all `JST PH` headers (`S8B-PH-SM4-TB` & `S8B-PH-K-S`), is **1.6–1.9 mm shorter** than `PHR-8`, and completely eliminates Mouser (`$0.00` required)!
3. **18T Knurled Encoders + 5.0 A Isolated DC Jack:** Encoders are now Bourns **18T knurled** `PEC11R-4220K-S0024` (clicky MAIN) and `PEC11R-4020K-S0024` (smooth P1–P4) — 100% compatible with Love My Switches brass adapter sleeves + Pantherkill knobs! The 9 V DC jack is now Same Sky **`PJ-011A`** (`CP-011A-ND`, **5.0 A @ 24 V**, isolated PBT, NC battery switch — **removed from Love My Switches cart**; Tayda `J_DC` is `Ø13.60 mm` pre-coat).
4. **Right-Angle Inter-Board & Off-Board Headers (Zero Z-Stack Collisions!):** Hand-solder **`2× S8B-PH-K-S`** (`455-1725-ND`) on UI **`B.Cu`** (4.80 mm height clears `ESP32-A1S` by `+1.60 mm`!) and **`S5B-XH-A` / `S3B-XH-A-1` / `S2B-XH-A`** on Main **`F.Cu`** (`J1/J3/J7`, 6.10 mm height clears UI PCB cleanly!).
5. **`ESP32-A1S` (`U6`) MUST Be Sourced Externally as V2.3 (`ES8388`):** LCSC `C277945` is out of stock; JLCPCB cannot populate `U6`. Order **2 pcs** (1× build + 1× spare) and confirm **`ES8388` (V2.3)** — **never** legacy `AC101` (V1.3)!
6. **BuyDisplay `ER-TFT024-3` — Select "No Touch Panel" (`$5.31`):** Fold its 50-pin `0.50 mm` FPC gently 180° around the `+Z` glass edge into Unified UI PCB `J3` (`Hirose FH12-50S-0.5SH(55)`, `C202116`) with gold conductors facing **DOWN** and Pin 1 (`LEDA`) at Heel-Top.
7. **Two Different JLC3DP Clear SLA Finishes (DO NOT MIX!):**
   - `rgb-collector.stl` (**Qty 5**) → **`8001 Transparent Resin` — Sanded + Clear Oil Spray** (glossy high-TIR light piping).
   - `rgb-halo.stl` (**Qty 5**) → **`8001 Transparent Resin` — Sanded Matte ONLY (NO Clear Oil!)** (velvety `Ø19.5 × 2.8 mm` 360° diffuse halo).
8. **Tayda Box Tool Dashboard & Enlarged Heat-Set Bosses:** Order `A-5880` + `A-5164-CST-DR1` (**32 features**, including `J_DC = Ø13.60 mm`, `W_USB = 13.40 × 7.90 mm R3.70`, `H2 = Ø4.30 mm`) + `A-5164-CST-UV1` together at `https://drill.taydakits.com/dashboard`. **DO NOT add `A-5849` or `A-5865`!** `chassis.stl` has 9 enlarged **`Ø4.00 × 5.50 mm` holes / `Ø7.20 mm` bosses** (`1.60 mm` wall) matching `CNC Kitchen TC-M2,5x4` inserts + `M2.5 × 6 mm` screws.

---

## 1. Tayda Electronics *(Order First — Longest Lead Time: ~10–15 Business Days)*

1. Open the **Tayda Box Tool Dashboard**: https://drill.taydakits.com/dashboard
2. Create a new **1590BB** custom enclosure job and select:
   - **Enclosure:** `1×` **`A-5880`** — 1590BB Matte Black Sand Texture (**`$8.99`**, includes blank bottom lid & 4× `#6-32` screws; base unfinished 1590BB is `A-5164`, which is why all 1590BB custom service SKUs use the `A-5164-CST-*` prefix)  
     https://www.taydaelectronics.com/matte-black-sand-texture-1590bb-style-aluminum-diecast-enclosure.html
   - **CNC Drilling Service:** `1×` **`A-5164-CST-DR1`** — 1590BB Custom Drill Service (**`$4.50`** base + `~$3` cutout milling surcharge for `W1` LCD rect at `(+9.00, +3.50)` & `W_USB` oval `13.40 × 7.90 mm R3.70`)  
     https://www.taydaelectronics.com/1590bb-custom-drill-enclosure-service.html  
     Copy-paste all **32 coordinates & diameters** verbatim from `CAD/TAYDA_DRILL_AND_UV_GUIDE.md` §1 (well under Tayda's 40-point base cap; all `+0.40 mm` powder-coat oversizes are already applied!).
   - **UV Printing Service:** `1×` **`A-5164-CST-UV1`** — 1590BB Side A Top Face UV Print (**`$4.99`**)  
     https://www.taydaelectronics.com/1590bb-uv-printing-service.html  
     Upload single-page **`CAD/1590BB-uv-SideA.pdf`** (`90.00 × 115.50 mm`, `WHITE` `RDG_WHITE` spot underbase + `CMYK`, 100% outlined vectors, 0 live fonts). Optional Side B/C/E UV PDFs (`1590BB-uv-SideB/C/E.pdf`) are pre-rotated to print upright on the floor! Pre-flight in Tayda's official PDF Analyzer (linked on the UV Print Dashboard) before checkout.
- **Verified Base Subtotal:** **`$18.48`** *(plus `~$3` cutout milling surcharge & shipping)*

---

## 2. External `ESP32-A1S` V2.3 (`ES8388`) Module *(Order Early — ~7–14 Days)*

- **Item:** Ai-Thinker **`ESP32-A1S` V2.3 (`ES8388` codec)** bare SMD-38 castellated module (`31.5 × 19.0 × 3.1 mm`)
- **Qty to Order:** **`2 pcs`** (1× build + 1× spare; typical street price `~$10–$15` ea)
- **Where to Buy:**
  - **AliExpress (Primary — explicitly documents V1.3 AC101 → V2.3 ES8388):** https://www.aliexpress.com/item/1005001593671860.html *(select bare **ESP32-A1S V2.3 ES8388** module, NOT the full red Audio-Kit dev board unless desoldering)*
  - **AliExpress (Backup — explicit ES8388 V2.3 listing):** https://www.aliexpress.com/item/4000130915903.html *(select bare module variant)*
  - **TinyTronics EU (Dev Board Only — requires hot-air desoldering of bare module):** https://www.tinytronics.nl/en/development-boards/microcontroller-boards/with-wi-fi/ai-thinker-esp32-audio-kit-with-wi-fi-and-bluetooth
- **Mandatory Check Before Reflow:** Confirm the seller/datasheet specifies **`ES8388` (V2.3)** (I²C addr `0x10`), **NOT** legacy `AC101` (V1.3)!

---

## 3. JLCPCB + JLC3DP *(Combined Shipment Saves ~$15–$20 Freight — ~5–8 Business Days)*

### 3A. PCB Fabrication & Economic Single-Sided Top-Only SMT Assembly — https://jlcpcb.com/
| Board | Upload Folder | Spec | Qty (MOQ) | SMT Count | DNP (Hand-Solder Later) |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **Main PCB** | `PACKAGES/01-JLCPCB-PCBs/01A-Main-Board-4Layer-TopPCBA/` | **4-Layer** (`JLC04161H-7628`), 1.6 mm FR4, **ENIG**, Matte Black (`81.0 × 82.5 mm` w/ 9 V cutout), **`Economic` Top-Side PCBA ONLY** | 5 fab / 2 PCBA min | **49 unique LCSC parts (`53` BOM rows / `102` Top / `0` Bottom)** | `U6` (`ESP32-A1S` V2.3), `J1` (`S5B-XH-A`), `J3` (`S3B-XH-A-1`), `J7` (`S2B-XH-A`) |
| **Unified UI PCB** | `PACKAGES/01-JLCPCB-PCBs/01B-UI-PCB-2Layer-Top-PCBA/` | **2-Layer**, 1.6 mm FR4, ENIG/HASL, **Matte Black w/ White Silkscreen** (`82.0 × 69.5 mm`), **`Economic` Top-Side PCBA ONLY** | 5 fab / 2 PCBA min | **11 unique LCSC parts (`11` BOM rows / `75` Top / `0` Bottom)** (`20× SK6812-EC20`, `TCA9555PWR`, `Hirose FH12-50S-0.5SH`, `AO3400A`, passives) | `SW1–SW4` smooth + `SW5` clicky (`PEC11R-4x20K` on `F.Cu`), `J1` & `J2` (`S8B-PH-K-S` on `B.Cu`) |

- **3D PCBA Preview Check (CRITICAL!):** On `SK6812-B` (Main `D6`) and `SK6812-EC20` (UI `D1–D20`), the **corner chamfer/notch is Pin 3 (`GND`), diagonally OPPOSITE the Pin 1 (`VDD`) silkscreen dot**! Also verify dark cathode band on all 7 electrolytics faces `-`/GND, USB-C mouth faces board edge, 50-pin ZIF mouth faces right edge, and `U1/U2/U3/U4/U5/U7` pin-1 dots match PCB silkscreen dots.

### 3B. 3D-Printed Mechanical Chassis & Unified Clear SLA RGB Optics — https://jlc3dp.com/
Add these **4 unified watertight STL files** to the **same JLCPCB cart** before paying:

| STL File | Qty | Measured Size (mm) | Material & Process | Surface Finish (CRITICAL!) |
| :--- | :---: | :---: | :--- | :--- |
| `FAB/3D/chassis.stl` | **1** | `82.10 × 28.60 × 85.70` | **`PA12-HP Nylon` (MJF)** *(or Black PETG)* | **Dyed Black** (100% opaque 5-knob baffles, 9× `Ø7.2` bosses, LED chimney) |
| `FAB/3D/lcd-clamp.stl` | **1** | `42.00 × 4.40 × 58.30` | **`PA12-HP Nylon` (MJF)** *(or Black PETG)* | **Dyed Black** (`4.4 mm` rear C-frame spacer for `ER-TFT024-3`) |
| `FAB/3D/rgb-collector.stl` | **5** | `17.70 × 10.30 × 15.20` | **`8001 Transparent Resin` (SLA)** | **Sanded + Clear Oil Spray** *(glossy high-TIR — unified for all 5 knobs!)* |
| `FAB/3D/rgb-halo.stl` | **5** | `19.50 × 2.80 × 19.50` | **`8001 Transparent Resin` (SLA)** | **Sanded Matte ONLY — NO Clear Oil!** *(frosted `Ø19.5 mm` — all 5 knobs!)* |

*(Single-plate prototype shortcut: `FAB/3D/rgb-optics-plate.stl` [`115.50 × 43.35 × 10.30 mm`] holds all 10 optical shells flat on one plate — if ordered as 1 plate, select Matte/Sanded and manually brush clear gloss acrylic lacquer ONLY onto the 5 collectors after receipt!)*

---

## 4. Digi-Key *(Upload `BOM/digikey-upload.csv` — 18 In-Stock SKUs, `$36.33` — 2–3 Business Days)*

1. Open **Digi-Key myLists / BOM Manager** (`https://www.digikey.com/en/mylists`) and click **"Upload a File"**.
2. Upload **`BOM/digikey-upload.csv`** (18 live-verified in-stock `-ND` SKUs, zero overlap with Love My Switches; **completely eliminates Mouser!**):
   - **5× 18T Knurled Encoders:** `1×` `PEC11R-4220K-S0024-ND` (`$3.08`, `SW5` Clicky MAIN left of LCD) + **`4×`** `PEC11R-4020K-S0024-ND` (`$2.97` ea = `$11.88`, `SW1–SW4` Smooth P1–P4 top row)
   - **5.0 A Isolated Switched DC Jack:** `1×` **`CP-011A-ND`** (Same Sky **`PJ-011A`**, 5.0 A @ 24 V, isolated PBT, NC battery switch, `$2.49`)
   - **Light Pipe:** `1×` `492-1308-ND` (**Bivar `PLP5-2-750`**, `19.05 mm`, `$1.33`)
   - **9 V Battery & Snap:** `1×` `36-233-ND` (Keystone `233` 9 V snap, `$0.69`) + `1×` `N145-ND` (Energizer `EN22` 9 V battery, `$3.53` — remove if buying locally)
   - **Right-Angle PCB Headers (Hand-Soldered DNP):**
     - `2×` **`455-1725-ND`** (`JST S8B-PH-K-S`, UI `J1` & `J2` on `B.Cu`, `$0.33` ea = `$0.66`)
     - `1×` **`455-S5B-XH-A-ND`** (`JST S5B-XH-A`, Main `J1` Power on `F.Cu`, `$0.26`)
     - `1×` **`455-S3B-XH-A-1-ND`** (`JST S3B-XH-A-1`, Main `J3` Input TRS on `F.Cu`, `$0.18`)
     - `1×` **`455-S2B-XH-A-ND`** (`JST S2B-XH-A`, Main `J7` Output TS on `F.Cu`, `$0.14`)
   - **Plug-and-Play Factory JST KR Cables + Zero-Crimp XH Off-Board Harnesses:**
     - **`2×`** **`455-3480-ND`** (**JST `A08KR08KR26E102A`**, 4" / 101.6 mm factory-assembled straight **1:1** 8-pin JST KR/PH cable, `$1.41` ea = `$2.82`, 3,884 in stock — plug-and-play `Main J5 ↔ UI J1` and `Main J4 ↔ UI J2`!)
     - **`1×`** **`455-3444-ND`** (**JST `A02KR02KR26E102A`**, 4" / 101.6 mm factory-assembled 2-pin JST KR/PH cable, `$1.01`, 355 in stock — cut in half for two 2" footswitch pigtails!)
     - `1×` `455-2268-ND` (`XHP-5`, `$0.20`) + `1×` `455-2219-ND` (`XHP-3`, `$0.10`) + `1×` `455-2266-ND` (`XHP-2`, `$0.10`) + `6×` `455-3240-ND` (`ASXHSXH22K152` 6" XH leads, `$0.77` ea = `$4.62`)
   - **Fasteners & Feet:** `10×` `36-29301-ND` (Keystone `29301` `M2.5 × 6 mm` **slotted** pan-head screws, `$0.232` @10 = `$2.32`) + `4×` `RP968-ND` (Essentra `RBS-1BK` rubber feet, `$0.23` ea = `$0.92`; if `RP968-ND` sells out, use 3M **`SJ5012-0-ND`**, 441k+ in stock)
- **Verified Digi-Key Core Subtotal:** **`$36.33`** *(optional: `2328-24UL1007STRRED25-ND` 25 ft 24 AWG spool `$15.01`)*

---

## 5. Mouser *(100% OPTIONAL BACKUP ONLY — `$0.00` Required!)*

- **You do NOT need to place a Mouser order!** Because both 8-pin inter-board cables (`455-3480-ND`) and the 2-pin footswitch cable (`455-3444-ND`) are in stock at Digi-Key, Mouser is **100% optional**.
- **Portal (Only if you want backups/optional upgrades):** https://www.mouser.com/en/bomtool/ (`BOM/mouser-upload.csv`, 18 optional lines):
  - Full Mouser backup equivalents for `490-PJ-011A`, `306-S8B-PH-K-SLFSN`, `306-S5B-XH-ALFSN`, `306-S3BXHA1LFSN`, `306-S2B-XH-ALFSN`, `652-PEC11R-4220K-S24`, `652-PEC11R-4020K-S24`, `749-PLP5-2-750`, `534-233`, `306-PHR-8`, `306-ASPHSPH24K102`, `306-XHP-5/3/2`, `306-ASXHSXH22K152`.
  - Optional upgrades: Switchcraft `502-12B` (`$4.80`) / `502-11` (`$4.10`) jacks, and `4×` spare black stainless `#6-32 × 1/2"` cover screws `546-1590WMS100BK-EA` (`$0.63` ea = `$2.52`).

---

## 6. Love My Switches *(Knobs, Brass Sleeves & 1/4" Audio Jacks — `$18.72` Core)*

Add these exact items at https://lovemyswitches.com/ *(note: DC jack is now Same Sky `PJ-011A` on Digi-Key — do NOT buy the 0.5 A Lumberg DC jack!)*:
- [ ] **`5×`** **Sandblasted Black Aluminum Knob — "The Pantherkill" (`14.9 mm` OD, `1/4"` Smooth)** — **`$2.35`** ea (`$11.75`)  
  https://lovemyswitches.com/sandblasted-black-aluminum-knob-the-pantherkill-1-4-smooth-shaft-15mm-od/
- [ ] **`5×`** **Brass Potentiometer Adapter Sleeve (`6.0 mm Knurled → 1/4"`) — MANDATORY!** — **`$0.54`** ea (`$2.70`)  
  https://lovemyswitches.com/potentiometer-adapter-sleeve-6-0mm-knurled-shaft-to-1-4-shaft-adapter/
- [ ] **`1×`** **Lumberg `KLB 3`** 1/4" Stereo TRS Input Jack — **`$2.05`**  
  https://lovemyswitches.com/1-4-stereo-jack-lumberg-klb-3/
- [ ] **`1×`** **Lumberg `KLBM 3`** 1/4" Mono TS Output Jack — **`$2.22`**  
  https://lovemyswitches.com/1-4-mono-jack-lumberg-klbm-3/
- [ ] *(Optional Budget Footswitch — saves `$10.70` vs Lehle, exact same `Ø12.5 mm` hole `H1`!)* `1×` **SPST Momentary Soft-Touch Foot Switch (NO)** — **`$2.70`** (or Pro-Grade Solder Lug **`$3.50`**)  
  - Standard (`$2.70`): https://lovemyswitches.com/spst-momentary-foot-switch-normally-open-soft-touch/
  - Pro-Grade (`$3.50`): https://lovemyswitches.com/pro-grade-spst-momentary-foot-switch-normally-open-soft-touch-solder-lug/
- **Verified LMS Subtotal:** **`$18.72`** (`$21.42` with optional `$2.70` budget footswitch)

---

## 7. BuyDisplay Bare-Glass LCD, Pro Footswitch, Brass Inserts & Foam

- **BuyDisplay *(Verified HTTP 200)*:** `1×` **BuyDisplay `ER-TFT024-3`** (`2.4"` `240 × 320` ILI9341 4-wire SPI Bare Glass, 50-pin `0.50 mm` FPC — **SELECT: `No Touch Panel`**) — **`$5.31`**  
  https://www.buydisplay.com/color-2-4-inch-tft-lcd-module-display-touch-panel-240x320-dot-serial-spi
- **Thomann US / Lehle Direct *(Skip if using `$2.70` LMS Soft-Touch)*:** `1×` **Lehle `SWITCH BTN`** (Order Code `3000`, EAN `4260142210408`, 103 mm wire leads) — **`$13.40`** (Thomann US)  
  - Thomann US: https://www.thomannmusic.com/lehle_switch_btn.htm
  - Lehle Official Store / Specs: https://www.lehle.com/lehle-switch-btn
  - Musikding EU Alt (`€14.50`): https://www.musikding.de/LEHLE-Switch-BTN_1
- **Printed Solid *(Verified HTTP 200)*:** `1 pack` **CNC Kitchen `TC-M2,5x4`** (`M2.5 × 4.0 mm` short brass heat-set inserts, 100-pack) — **`$12.99`** *(uses **9 inserts per pedal** = `$1.17` amortized: `4×` UI PCB + `5×` Main PCB)*  
  https://www.printedsolid.com/products/cnc-kitchen-threaded-insert?variant=40670885675093
- **1.0 mm Self-Adhesive Closed-Cell Black Foam Tape** (`1 roll`, `~$6–$10`) for bottom lid anti-rattle compression rails (`Y = -32.0 .. -31.0 mm`) & 9 V battery pad:
  - Walmart US (`1 mm × 15 mm × 10 m`): https://www.walmart.com/ip/Sponge-Tape-EVA-Single-Sided-Sealing-Foam-Tape-10M-Length-15mm-Width-1mm-Thick-Black/536546434
  - Walmart US (`1 mm × 25 mm × 10 m`): https://www.walmart.com/ip/Sponge-Tape-EVA-Single-Sided-Sealing-Foam-Tape-10M-Length-25mm-Width-1mm-Thick-Black/673324681
  - Lowe's US (`1/16" × 1"`): https://www.lowes.com/pd/PATIKIL-33-Ft-Weather-Stripping-Door-Seal-Strip-Adhesive-Foam-Seal-Tape-1Inch-Wide-x-1-16Inch-1mm-Thick-Soundproof-Foam-Insulation-Tape-for-Door-Window-Insulation-Black/7946527
  - Flashback Tape UK/EU (`1.0 mm` EPDM): https://www.flashbacktape.co.uk/products/epdm-sponge-rubber-foam-tape-1mm

---

## Tools & Bench Consumables Checklist (Not in Electronic BOM)

Have these on your bench before assembly day:
- [ ] **9 V DC Center-Negative Guitar Pedal Power Supply (`1 A` recommended / `500 mA` min)** — e.g., Truetone 1 SPOT (`1.7 A`) or Cioks (`660 mA`) for full headroom above the `~505 mA` all-white peak; a `500 mA` Boss PSA-120S works fine for typical `325–394 mA` playing modes *(never use a 200 mA wall wart!)*
- [ ] **`2–3 mm` Heat-Shrink Tubing** — required to insulate the inline solder splices from Keystone `233` 9 V snap → `J1` XH leads and Lehle footswitch → `J6` KR pigtail leads
- [ ] **`1.5 mm` Hex Allen Key** — tightens the set screws inside all 5 Love My Switches Pantherkill aluminum knobs
- [ ] **Flush Wire Cutters** — neatly flush-cut the single right-side mounting tab on **`SW5`** (which sits `1.50 mm` above the insulated plastic 9 V battery snap; `SW1–SW4` have `3.1–9.5 mm` of empty air underneath — standard normal flush trimming is plenty!)
- [ ] **Kapton (Polyimide) Insulating Tape** — place a strip over the rear lugs of `PJ-011A` and top of the 9 V battery as secondary insulation
- [ ] **Temperature-Controlled Soldering Iron + M2.5 Heat-Set Insert Tip + Rosin Solder + Flux** — for pressing all 9 `TC-M2,5x4` brass inserts, reflowing `U6` (`ESP32-A1S`), and soldering `J1/J3/J7` (Main) + `SW1–5`/`J1/J2` (UI)
- [ ] **Digital Multimeter (Continuity Beep Mode)** — quick sanity check on `VIN_RAW`/`+5V`/`+3V3` to `GND` (not shorted!) and `PJ-011A` lug wiring before power-up!
- [ ] **Flathead Screwdriver + `10 mm` Socket/Wrench + `14–15 mm` Wrench** — for slotted `M2.5 × 6 mm` PCB screws (`Keystone 29301`), `M7` encoder nuts (tighten BEFORE dropping halos on!), and `PJ-011A` `14.6 mm` AF front nut
- [ ] **USB-C Data Cable** — for flashing firmware (`PACKAGES/06_FIRMWARE/`) and serial CLI (`115200` baud)
- [ ] *(Optional Cosmetic)* **Rotary Cutter / Dremel + Cutoff Wheel** — if you want to trim `~1.8 mm` off the tips of the `20 mm` encoder shafts so the Pantherkill knob skirts sit closer to the frosted halos

---

## Prototype #1 Cost Rollup (Verified 2026-12-27 Prices vs. Dynamic Quotes)

| Vendor / Category | Verified 1-Pedal Core | Prototype #1 Outlay (Incl. MOQ) | Unpriced / Live-Quoted Items |
| :--- | :---: | :---: | :--- |
| **Tayda Electronics** (`A-5880` + `A-5164-CST-DR1` [32 feat] + `UV1`) | `$18.48` | `$18.48` | Plus `~$3` cutout milling surcharge (`W1` + `W_USB`) |
| **Digi-Key** (`BOM/digikey-upload.csv`, 18 in-stock SKUs) | `$35.33` | `$36.33` | Incl. 5A `PJ-011A`, knurled encoders, R/A headers, factory JST KR cables, spare screw |
| **Mouser** (`BOM/mouser-upload.csv` — 100% OPTIONAL backup) | `$0.00` | `$0.00` | **ELIMINATED!** All required cables are in stock at Digi-Key |
| **Love My Switches** (`5×` Pantherkill, `5×` sleeves, Lumberg `KLB 3`/`KLBM 3`) | `$18.72` | `$18.72` | DC jack moved to Digi-Key; opt. `+$2.70` budget LMS footswitch |
| **BuyDisplay** (`ER-TFT024-3` 2.4" Bare-Glass SPI LCD — No Touch) | `$5.31` | `$5.31` | Select **No Touch Panel** |
| **Thomann US** (`Lehle SWITCH BTN`, pro primary) | `$13.40` | `$13.40` | Drop to `$2.70` w/ LMS Soft-Touch (saves `$10.70`) |
| **Printed Solid** (`CNC Kitchen TC-M2,5x4`) | `$1.17` | `$12.99` | 100-pack MOQ (91 spare inserts left over!) |
| **JLCPCB / LCSC Economic SMT Parts** (`26` priced of `60` LCSC lines) | `$8.15` | `$16.30` | 2-board **Economic** Top-Only PCBA min; plus `34` passive lines + Extended fees |
| **JLCPCB Fab + JLC3DP 3D Prints** | *Live Quote* | *Live Quote* | 4L Main + 2L UI (5-board MOQ, **Economic Top-Only!**) + 4 unified STLs |
| **External `ESP32-A1S` V2.3 (`ES8388`) + EPDM Foam** | *External* | *External* | Typical `~$10–$15`/module (order 2) + `~$6–$10` EPDM foam roll |
| **Verified Priced Core Subtotal** | **`$100.56`** | **`$121.53`** | *(Excl. opt. `$15.01` wire spool, `$2.52` spare lid screws, PCB/3D quotes, ESP32-A1S, foam & shipping)* |

---

## Pre-Assembly Receiving Checklist

- [ ] **ESP32-A1S (`U6`):** Confirm **V2.3 / `ES8388`** codec before reflowing onto Main PCB.
- [ ] **BuyDisplay `ER-TFT024-3` (`LCD1`):** Confirm **No Touch Panel** bare glass (`42.72 × 59.26 × 2.60 mm`) with intact 50-pin `0.50 mm` FPC.
- [ ] **Bivar `PLP5-2-750` (`LP1`):** Measure `19.05 mm` (`0.750"`) length and test-fit in Tayda hole `H2` (`Ø4.30 mm` pre-coat / `~Ø3.90 mm` post-coat).
- [ ] **JLC3DP Optics:** Verify **5×** unified collectors (`17.70 × 10.30 × 15.20 mm`) are **glossy clear (oiled)** and **5×** unified halo rings (`Ø19.5 × 2.8 mm`) are **matte frosted (NO oil)**.
- [ ] **Heat-Set Inserts:** Press all **9×** `TC-M2,5x4` inserts flush into `chassis.stl`'s `Ø4.00 × 5.50 mm` holes (`4×` UI `UH1–UH4` + `5×` Main `MH1–MH5`) and verify `M2.5 × 6 mm` screws thread smoothly.
- [ ] **Hand-Soldered PCB Parts:**
  - **Main PCB `F.Cu`:** Reflow `U6` (`ESP32-A1S` V2.3); solder right-angle **`J1` (`S5B-XH-A`)**, **`J3` (`S3B-XH-A-1`)**, and **`J7` (`S2B-XH-A`)**.
  - **Unified UI PCB:** Solder **`SW1–SW4`** (`PEC11R-4020K` smooth) across top row and **`SW5`** (`PEC11R-4220K` clicky) left of LCD on **`F.Cu`** (normal flush-cut on `SW5`'s single right-side mounting tab above the insulated 9 V snap); solder **BOTH `J1` & `J2`** (`S8B-PH-K-S` right-angle) on **`B.Cu`** with cable mouths facing toward toe (`-X_cad`).
- [ ] **Factory Inter-Board Cables (`A08KR08KR26E102A`, `455-3480-ND`):** Click the two factory straight `1:1` 8-pin blue JST KR cables directly into `Main J5 ↔ UI J1` and `Main J4 ↔ UI J2` (keyed; zero loose pins to snap in!). Quick continuity check on `VIN_RAW`/`+5V`/`+3V3` to `GND` (not shorted) before first power-up!
- [ ] **Audio / Power / FPC Check (`FAB/PCB/PINOUT.md`):** Seat `ER-TFT024-3` 50-pin FPC folded 180° into UI `J3` with gold conductors facing **DOWN** (Pin 1 at Heel-Top); verify `PJ-011A` lugs (`Pin 1 Center = GND`, `Pin 2 NC = BAT+`, `Pin 3 Sleeve = +9V`); confirm `BAT-` (black snap wire) connects **only** to `J_IN` TRS **Ring** (never directly to `GND`!).
