# Scentless Apprentice — Step-by-Step Vendor Ordering & Cart Checklist

> **BOM Package Version:** Production Rev 1 (2026-12-24)  
> **Synced 1:1 With:** `FAB/PCB/schematics_bom.json` (106 Main + 61 UI = 167 PCB instances), `FAB/PCB/PINOUT.md`, `FAB/3D/` (6 production STLs + combined plate), and `CAD/TAYDA_DRILL_AND_UV_GUIDE.md` (27 CNC features).  
> **Package Files in `BOM/`:**
> - [`scentless-apprentice-bom.xlsx`](scentless-apprentice-bom.xlsx) — 6-tab Excel workbook (`Summary & Cost`, `Full Master BOM`, `Off-Board Order Sheet`, `Main PCBA (LCSC)`, `UI PCBA (LCSC)`, `Vendor Split`)
> - [`scentless-apprentice-bom.csv`](scentless-apprentice-bom.csv) — Unified master BOM (Sections A–E, 97 lines)
> - [`digikey-upload.csv`](digikey-upload.csv) — Ready-to-upload Digi-Key BOM Manager / Fast Add CSV (15 verified lines, `$29.15`)
> - [`mouser-upload.csv`](mouser-upload.csv) — Alternate / backup Mouser BOM Tool CSV (11 verified lines)

---

## Critical Alerts Before Ordering

1. **`ESP32-A1S` (`U6`) MUST Be Sourced Externally as V2.3 (`ES8388`):** LCSC `C277945` is **out of stock**; JLCPCB cannot populate `U6`. Order externally and confirm the vendor explicitly ships the **`ES8388` codec (V2.3)** — **never** legacy `AC101` (V1.3)! Order **2 pcs** (1× build + 1× spare).
2. **Activated LED Light Pipe (`LP1`) is `19.05 mm` (`Bivar PLP5-2-750`):** Updated from earlier `12.7 mm` `PLP5-2-500` because `D6` (`WS2812B-B-V6`) sits on `main-board` (`Y = -21.50 mm`). Order **`PLP5-2-750`** (Digi-Key `492-1308-ND`, `$1.33` / Mouser `749-PLP5-2-750`).
3. **Tayda Enclosure Service SKUs (`A-5164-CST-DR1` & `A-5164-CST-UV1`):** Order enclosure + CNC drill + UV print together inside the **Tayda Box Tool Dashboard** (`https://drill.taydakits.com/dashboard`). **DO NOT add `A-5849`** (that SKU is a Lawn Green 1590B enclosure!) **or `A-5865`** (that SKU is a 125B Matte Dark Gray enclosure!) to your cart!
4. **Two Different JLC3DP Clear SLA Finishes (DO NOT MIX!):**
   - `rgb-collector-main.stl` (×1) + `rgb-collector-param.stl` (×3) → **`8001 Transparent Resin` — Sanded + Clear Oil Spray** (glossy high-TIR light piping).
   - `rgb-halo-main.stl` (×1) + `rgb-halo-param.stl` (×3) → **`8001 Transparent Resin` — Sanded Matte ONLY (NO Clear Oil!)** (velvety 360° diffuse halo).
5. **Fastener Length (`M2.5 × 6 mm` Everywhere):** `FAB/3D/chassis.stl` has **9×** `M2.5 × 4 mm` heat-set insert bosses (`5×` Main PCB `MH1..MH5` + `4×` LCD clamp). Use **`M2.5 × 6 mm`** screws for all 9 positions — **do NOT** put `12 mm` screws in `lcd-clamp.stl` (they will bottom out into the enclosure ceiling!).
6. **UI PCB `J1` Mounting Side:** Hand-solder `B8B-PH-K-S` (`455-1710-ND`) from the **BOTTOM side (`B.Cu`)** of `ui-board` so the shrouded pins point downward toward Main PCB `J5`.

---

## 1. Tayda Electronics *(Order First — Longest Lead Time: ~10–15 Business Days)*

1. Open the **Tayda Box Tool Dashboard**: https://drill.taydakits.com/dashboard
2. Create a new **1590BB** custom enclosure job and select:
   - **Enclosure:** `1×` **`A-5880`** — 1590BB Matte Black Sand Texture (**`$8.99`**, includes lid & 4× `#6-32` screws; base unfinished 1590BB is `A-5164`, which is why all 1590BB custom service SKUs use the `A-5164-CST-*` prefix)  
     https://www.taydaelectronics.com/matte-black-sand-texture-1590bb-style-aluminum-diecast-enclosure.html
   - **CNC Drilling Service:** `1×` **`A-5164-CST-DR1`** — 1590BB Custom Drill Service (**`$4.50`** base + `~$3` cutout milling surcharge for `W1` LCD rect & `W_USB` oval)  
     https://www.taydaelectronics.com/1590bb-custom-drill-enclosure-service.html  
     Copy-paste all **27 coordinates & diameters** verbatim from `CAD/TAYDA_DRILL_AND_UV_GUIDE.md` §1 (all `+0.40 mm` powder-coat oversizes are already applied!).
   - **UV Printing Service:** `1×` **`A-5164-CST-UV1`** — 1590BB Side A Top Face UV Print (**`$4.99`**)  
     https://www.taydaelectronics.com/1590bb-uv-printing-service.html  
     Upload single-page **`CAD/1590BB-uv-SideA.pdf`** (`90.00 × 115.50 mm`, `WHITE` `RDG_WHITE` spot underbase + `CMYK`, 100% outlined vectors, 0 live fonts). Optional Side B/C/E UV: upload `CAD/1590BB-uv-SideB.pdf` (`A-5164-CST-UVB`), `CAD/1590BB-uv-SideC.pdf` (`A-5164-CST-UVC`), `CAD/1590BB-uv-SideE.pdf` (`A-5164-CST-UVE`). Pre-flight in Tayda's PDF checker (`pdfman` / `pdfman`) before checkout.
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

### 3A. PCB Fabrication & SMT Assembly — https://jlcpcb.com/
| Board | Upload Folder | Spec | Qty (MOQ) | SMT Count | DNP (Hand-Solder Later) |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **Main PCB** | `FAB/PCB/main` (`scentless-apprentice-main-gerbers.zip` + `pcba/JLCPCB_{BOM,CPL}_main.csv`) | **4-Layer** (`JLC04161H-7628`), 1.6 mm FR4, **ENIG**, Matte Black (`81.0 × 82.5 mm` w/ 9 V cutout), **Top-Side PCBA** | 5 fab / 2 PCBA min | **52 unique LCSC parts (105 Top placements)** | `U6` (`ESP32-A1S` V2.3 ES8388) |
| **UI PCB** | `FAB/PCB/ui` (`scentless-apprentice-ui-gerbers.zip` + `pcba/JLCPCB_{BOM,CPL}_ui.csv`) | **2-Layer**, 1.6 mm FR4, HASL/ENIG, **Matte Black w/ White Silkscreen** (`82.0 × 24.0 mm`), **Both-Sides (Top + Bottom) PCBA** | 5 fab / 2 PCBA min | **6 unique LCSC parts (56 placements: 54 Top + 2 Bottom `U1`/`C1`)** | `SW1`–`SW4` (Bourns encoders on `F.Cu`), `J1` (`B8B-PH-K-S` on `B.Cu`) |

- Verify all IC pin-1 dots and LED notches (`D6` `WS2812B-B-V6`, UI `D1`–`D16` `SK6812-EC20`) in JLCPCB's 3D DFM viewer before checkout.

### 3B. 3D-Printed Mechanical Chassis & Clear SLA RGB Optics — https://jlc3dp.com/
Add all **6 STL files** to the **same JLCPCB cart** before paying:

| STL File | Qty | Material & Process | Surface Finish (CRITICAL!) |
| :--- | :---: | :--- | :--- |
| `FAB/3D/chassis.stl` | 1 | **`PA12-HP Nylon` (MJF)** *(or Black PETG)* | **Dyed Black** (100% opaque light baffles) |
| `FAB/3D/lcd-clamp.stl` | 1 | **`PA12-HP Nylon` (MJF)** *(or Black PETG)* | **Dyed Black** |
| `FAB/3D/rgb-collector-main.stl` | 1 | **`8001 Transparent Resin` (SLA)** | **Sanded + Clear Oil Spray** *(glossy high-TIR!)* |
| `FAB/3D/rgb-collector-param.stl` | 3 | **`8001 Transparent Resin` (SLA)** | **Sanded + Clear Oil Spray** *(glossy high-TIR!)* |
| `FAB/3D/rgb-halo-main.stl` | 1 | **`8001 Transparent Resin` (SLA)** | **Sanded Matte ONLY — NO Clear Oil!** |
| `FAB/3D/rgb-halo-param.stl` | 3 | **`8001 Transparent Resin` (SLA)** | **Sanded Matte ONLY — NO Clear Oil!** |

*(Single-plate prototype shortcut: `FAB/3D/rgb-optics-plate.stl` holds all 8 optical pieces flat on one plate — if ordered as 1 plate, select Matte/Sanded and manually brush clear gloss acrylic lacquer ONLY onto the 4 collectors after receipt, leaving the 4 halos matte!)*

---

## 4. Love My Switches *(US Fast Ship: 3–5 Business Days)*

Add these exact items at https://lovemyswitches.com/:
- [ ] `1×` **No Indicator Aluminum Knob — "The Void" (20 mm OD, Sandblasted Matte Black, 1/4" Smooth)** — **`$2.65`**  
  https://lovemyswitches.com/no-indicator-aluminum-knob-the-void-1-4-smooth-shaft-20mm/
- [ ] `3×` **Sandblasted Black Aluminum Knob — "The Pantherkill" (14.9 mm OD, 1/4" Smooth)** — **`$2.35`** ea (`$7.05`)  
  https://lovemyswitches.com/sandblasted-black-aluminum-knob-the-pantherkill-1-4-smooth-shaft-15mm-od/
- [ ] `4×` **Brass Potentiometer Adapter Sleeve (6.0 mm → 1/4")** — **`$0.54`** ea (`$2.16`) — **MANDATORY!**  
  https://lovemyswitches.com/potentiometer-adapter-sleeve-6-0mm-knurled-shaft-to-1-4-shaft-adapter/
- [ ] `1×` **Lumberg `KLB 3`** 1/4" Stereo TRS Input Jack — **`$2.05`**  
  https://lovemyswitches.com/1-4-stereo-jack-lumberg-klb-3/
- [ ] `1×` **Lumberg `KLBM 3`** 1/4" Mono TS Output Jack — **`$2.22`**  
  https://lovemyswitches.com/1-4-mono-jack-lumberg-klbm-3/
- [ ] `1×` **Lumberg `NEB/J 21 C`** Isolated Switched 2.1 mm DC Power Jack — **`$1.49`**  
  https://lovemyswitches.com/lumberg-switched-dc-power-jack-2-1mm/
- [ ] *(Optional Budget Footswitch — saves `$10.70` vs Lehle, exact same `Ø12.5 mm` hole!)* `1×` **SPST Momentary Soft-Touch Foot Switch (NO)** — **`$2.70`** (or Pro-Grade Solder Lug **`$3.50`**)  
  - Standard (`$2.70`): https://lovemyswitches.com/spst-momentary-foot-switch-normally-open-soft-touch/
  - Pro-Grade (`$3.50`): https://lovemyswitches.com/pro-grade-spst-momentary-foot-switch-normally-open-soft-touch-solder-lug/
- **Verified LMS Subtotal:** **`$17.62`** (`$20.32` with optional `$2.70` budget footswitch)

---

## 5. Digi-Key *(Upload `BOM/digikey-upload.csv` — 2–3 Business Days)*

1. Open **Digi-Key BOM Manager** (`https://www.digikey.com/en/mylists`) or **Fast Add**.
2. Upload **`BOM/digikey-upload.csv`** (15 live-verified `-ND` SKUs, zero overlap with Love My Switches):
   - Encoders: `1×` `PEC11R-4220F-S0024-ND` (`$2.69`) + `3×` `PEC11R-4020F-S0024-ND` (`$2.64` ea)
   - Light Pipe: `1×` `492-1308-ND` (**Bivar `PLP5-2-750`**, `19.05 mm`, `$1.33`)
   - Power: `1×` `36-233-ND` (Keystone `233` 9V snap, `$0.69`) + `1×` `N145-ND` (Energizer `EN22` 9V battery, `$3.53`)
   - UI `J1` Header & Zero-Crimp Cable Harnesses (`J1`, `J3`, `J5`, `J6`, `J7`): `455-1710-ND` (`$0.35`), `2×` `A100025-ND` (`$0.14` ea, in-stock TE sub for backordered `PHR-8`), `455-1165-ND` (`$0.10`), `10×` `455-3358-ND` (`$0.40` ea), `455-2268-ND` (`$0.20`), `455-2219-ND` (`$0.10`), `455-2266-ND` (`$0.10`), `6×` `455-3240-ND` (`$0.77` ea)
   - Fasteners & Feet: `10×` `36-29301-ND` (Keystone `29301` `M2.5 × 6 mm` pan-head steel screws, `$0.232` @10 = `$2.32`) + `4×` `RP968-ND` (Essentra `RBS-1BK` Ø12.7 mm black rubber feet, MOQ 1, `$0.23` ea)
- **Verified Digi-Key Core Subtotal:** **`$29.15`**
- *Optional Add-Ons (only if needed):* 25 ft 24 AWG stranded wire spool `2328-24UL1007STRRED25-ND` (`$15.01`); 56-sheet 3M `SJ-5012` feet `SJ5012-0-ND` (`$7.67`); Digi-Key backup jacks `5405-KLB3-ND` (`$3.02`), `5405-KLBM3-ND` (`$2.74`), `4654-FC681473-ND` (`$2.72`).

---

## 6. Waveshare 2.4" SPI LCD, Pro Footswitch & Hardware Consumables

- **Waveshare:** `1×` **Waveshare `18366`** ("2.4inch LCD Module", 240×320 ILI9341, SPI, **includes 8-pin PH2.0 cable**) — **`$10.99`**  
  https://www.waveshare.com/2.4inch-lcd-module.htm
- **Thomann US / Lehle Direct *(Skip if using `$2.70` LMS Soft-Touch)*:** `1×` **Lehle `SWITCH BTN`** (Order Code `3000`, EAN `4260142210408`, wire leads) — **`$13.40`** (Thomann US)  
  - Thomann US (Direct Product Page): https://www.thomannmusic.com/lehle_switch_btn.htm
  - Lehle Official Store / Specs: https://www.lehle.com/lehle-switch-btn
  - Musikding EU Alt (`€14.50`): https://www.musikding.de/LEHLE-Switch-BTN_1
- **Printed Solid:** `1 pack` **CNC Kitchen `TC-M2,5x4`** (`M2.5 × 4.0 mm` short brass heat-set inserts, 100-pack, SKU `8307`) — **`$12.99`** *(uses **9 inserts per pedal** = `$1.17` amortized)*  
  https://www.printedsolid.com/products/cnc-kitchen-threaded-insert?variant=40670885675093
- **1.0 mm Self-Adhesive Closed-Cell Black Foam Tape** (`1 roll`, `~$6–$10`) for bottom lid anti-rattle compression rails (`Y = -32.0 .. -31.0 mm`) & 9 V battery pad:
  - Walmart US (`1 mm × 15 mm × 10 m` Black Closed-Cell Foam Tape): https://www.walmart.com/ip/Sponge-Tape-EVA-Single-Sided-Sealing-Foam-Tape-10M-Length-15mm-Width-1mm-Thick-Black/536546434
  - Walmart US (`1 mm × 25 mm × 10 m` Black Closed-Cell Foam Tape): https://www.walmart.com/ip/Sponge-Tape-EVA-Single-Sided-Sealing-Foam-Tape-10M-Length-25mm-Width-1mm-Thick-Black/673324681
  - Lowe's US (`1/16" / ~1–1.5 mm × 1"` Black Closed-Cell Foam Tape): https://www.lowes.com/pd/PATIKIL-33-Ft-Weather-Stripping-Door-Seal-Strip-Adhesive-Foam-Seal-Tape-1Inch-Wide-x-1-16Inch-1mm-Thick-Soundproof-Foam-Insulation-Tape-for-Door-Window-Insulation-Black/7946527
  - Flashback Tape UK/EU (`1.0 mm` True Closed-Cell Black EPDM Sponge Tape): https://www.flashbacktape.co.uk/products/epdm-sponge-rubber-foam-tape-1mm
- **Mouser (Optional Backup Cart — `BOM/mouser-upload.csv`):** Upload at **Mouser FORTE BOM Tool** (`https://www.mouser.com/en/bomtool/`) only if substituting Mouser for Digi-Key, or ordering genuine JST **`306-PHR-8`** (`$0.11`, 31k+ stock), 2" **`306-ASPHSPH24K51`** (`$0.54`), Switchcraft **`502-12B`/`502-11`**, or `4×` spare black stainless `#6-32 × 1/2"` cover screws **`546-1590WMS100BK-EA`** (`$0.63` ea = `$2.52`).

---

## Prototype #1 Cost Rollup (Verified Prices vs. Dynamic Quotes)

| Vendor / Category | Verified 1-Pedal Core | Prototype #1 Outlay (Incl. MOQ) | Unpriced / Live-Quoted Items |
| :--- | :---: | :---: | :--- |
| **Tayda Electronics** (`A-5880` + `A-5164-CST-DR1` + `UV1`) | `$18.48` | `$18.48` | Plus `~$3` cutout milling surcharge (`W1` + `W_USB`) |
| **Digi-Key** (`BOM/digikey-upload.csv`) | `$27.76` | `$29.15` | Incl. 1 spare `M2.5` screw & 1 spare PH + 2 spare XH leads |
| **Love My Switches** (Knobs, sleeves, jacks, DC jack) | `$17.62` | `$17.62` | Optional `+$2.70` std (or `+$3.50` pro) LMS soft-touch footswitch |
| **Waveshare** (`18366` 2.4" SPI LCD w/ cable) | `$10.99` | `$10.99` | — |
| **Thomann US** (`Lehle SWITCH BTN`, pro primary) | `$13.40` | `$13.40` | Drop to `$2.70` w/ LMS Soft-Touch (saves `$10.70`) |
| **Printed Solid** (`CNC Kitchen TC-M2,5x4`) | `$1.17` | `$12.99` | 100-pack MOQ (91 spare inserts left over!) |
| **JLCPCB / LCSC SMT Parts** (Verified Active/LED/Conn) | `$6.51` | `$13.02` | 2-board PCBA min; plus 41 passive lines + Extended feeder fees (`$3`/part) |
| **JLCPCB Fab + JLC3DP 3D Prints** | *Live Quote* | *Live Quote* | 4L Main + 2L UI (5-board MOQ) + 6 STLs (`PA12-HP` + `8001` SLA) |
| **External `ESP32-A1S` V2.3 (`ES8388`) + EPDM Foam** | *External* | *External* | Typical `~$10–$15`/module (order 2) + `~$5–$8` EPDM foam roll |
| **Verified Priced Core Subtotal** | **`$95.93`** | **`$115.65`** | *(Excl. optional `$15.01` wire spool, `$2.52` spare lid screws, PCB/3D quotes, ESP32-A1S, foam & shipping)* |

---

## Pre-Assembly Receiving Checklist

- [ ] **ESP32-A1S (`U6`):** Confirm **V2.3 / `ES8388`** codec before reflowing onto Main PCB.
- [ ] **Bivar `PLP5-2-750` (`LP1`):** Measure `19.05 mm` (`0.750"`) length and test-fit in Tayda hole `H2`.
- [ ] **JLC3DP Optics:** Verify 4× collectors are **glossy clear (oiled)** and 4× halo rings are **matte frosted (NO oil)**.
- [ ] **Heat-Set Inserts:** Press all **9×** `TC-M2,5x4` inserts flush into `chassis.stl` and verify `M2.5 × 6 mm` screws thread smoothly.
- [ ] **UI PCB Hand-Solder:** Solder `SW1` (`4220F` clicky) at `ENC0` and `SW2`–`SW4` (`4020F` smooth) at `ENC1`–`ENC3` on **`F.Cu`**; solder `J1` (`B8B-PH-K-S`) on **`B.Cu`** pointing downward.
- [ ] **Pinout Check (`FAB/PCB/PINOUT.md`):** Confirm straight 1:1 `J5`↔`UI J1`, and verify `BAT-` (black snap wire) connects **only** to `J_IN` TRS **Ring** (never shorted directly to `GND`!).
