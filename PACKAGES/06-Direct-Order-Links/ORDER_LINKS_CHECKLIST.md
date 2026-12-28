# Scentless Apprentice V3.1 — Beginner Baby-Steps Direct Order Links Checklist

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
