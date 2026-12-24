# Scentless Apprentice V2 — Live-Verified Direct Order Links Checklist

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
