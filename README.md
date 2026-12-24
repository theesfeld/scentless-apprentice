# Scentless Apprentice

<p align="center">
  <img src="https://img.shields.io/badge/Enclosure-Tayda%201590BB%20(Right--Side%20Up)-111827?style=for-the-badge" alt="Tayda 1590BB"/>
  <img src="https://img.shields.io/badge/MCU%20%26%20Audio-ESP32--A1S%20ES8388-0ea5e9?style=for-the-badge" alt="ESP32-A1S ES8388"/>
  <img src="https://img.shields.io/badge/KiCad%20ERC-0%20Errors%20%7C%200%20Warnings-16a34a?style=for-the-badge" alt="ERC 0 Errors"/>
  <img src="https://img.shields.io/badge/KiCad%20DRC-0%20Errors%20%7C%200%20Unrouted-16a34a?style=for-the-badge" alt="DRC 0 Errors"/>
  <img src="https://img.shields.io/badge/3D%20Clearance-0%20Hits%20(0.000%20mm%C2%B3)-16a34a?style=for-the-badge" alt="3D Clearance 0 Hits"/>
  <img src="https://img.shields.io/badge/Firmware-PlatformIO%20Pass%20(11%20Models)-7c3aed?style=for-the-badge" alt="PlatformIO Pass"/>
  <img src="https://img.shields.io/badge/PCBA-JLCPCB%204L%20%2B%202L-f59e0b?style=for-the-badge" alt="JLCPCB PCBA"/>
  <img src="https://img.shields.io/badge/USB--C-Flash%20%26%20Serial%20CLI-ec4899?style=for-the-badge" alt="USB-C"/>
</p>

> **Studio-Grade Multi-Effect Digital Guitar Pedal in a Standard 1590BB Enclosure**  
> **Core Engine:** AI-Thinker `ESP32-A1S` V2.3 (`ES8388` 24-bit Stereo Codec + 8 MB PSRAM) running dual-core FreeRTOS DSP (adapted from Blackstomp) with **11 pedal models across 8 categories**  
> **UI & Optics:** 2.4" `320 × 240` SPI IPS/TFT LCD + **4 push-button rotary encoders** (1 larger clicky Main browser + 3 smooth weighted Parameter knobs) surrounded by seamless **360° color-changing RGB light-pipe halos** + **super-bright multi-color Activated LED** + silent momentary footswitch  
> **Enclosure & Power:** Right-side-up Tayda 1590BB (`A-5880` Matte Black Sand Texture), tool-free 4-screw blank bottom lid for **5-second 9 V battery swaps**, automatic Boss 9 V DC priority over battery, and rear **USB-C** single-cable flashing & pedal management

<p align="center">
  <img src="FAB/RENDERS/01-hero-closed.png" alt="Scentless Apprentice — Closed Studio Hero Render" width="100%"/>
</p>

---

## Plain-English Quick Start (How Everything Fits Together)

Never ordered a custom PCB or 3D-printed chassis before? Here is the whole build in plain English:

1. **You do NOT hand-solder tiny surface-mount parts.** JLCPCB builds **both PCBs pre-populated** (161 surface-mount parts already soldered by machine!). You only solder the `ESP32-A1S` module onto the Main PCB, the 4 encoders + 1 pin header onto the Top UI PCB, and attach short pre-crimped plug-in wires to the jacks, 9 V socket, and footswitch.
2. **One 3D-printed drop-in bracket holds everything rock-solid (zero rattle).** The 2.4" screen, super-bright Activated LED light pipe, RGB knob light baffles, both PCBs, and the 9 V battery cradle all lock into a single black PA12-HP nylon carrier (`FAB/3D/chassis.stl`). Closing the blank 4-screw bottom plate gently compresses 1 mm foam strips to hold the entire stack tight — and **zero wires attach to the bottom plate**, so swapping a 9 V battery takes 5 seconds.
3. **How the 4 push-knobs & glowing RGB collars work on stage:**
   - **Left larger clicky knob (`MAIN`):** Turn to scroll **Effect Types** (`DISTORTION`, `OVERDRIVE`, `FUZZ`, `MODULATION`, `DELAY`, `REVERB`, `AMP SIM`, `UTILITY`) → press to enter → turn & press to load any pedal model.
   - **Right 3 smooth weighted knobs (`P1`, `P2`, `P3`):** Control the active pedal's parameters. **Press any knob to cycle its virtual knob bank or mode switch** (so 3 physical knobs can control up to 9 knobs/toggles!) — its **glowing 360° RGB collar immediately changes color** (`Cyan` → `Amber` → `Magenta` → `Emerald`) to match the gauges on the 2.4" LCD so you always know which knob it currently is.
   - **Super-bright Activated LED:** Lights up in the active effect's signature color when engaged and goes **completely dark `(0, 0, 0)`** on bypass.
4. **Update or load/unload pedals over USB-C without opening the box:** Plug any USB-C cable into the rear port to flash firmware (`pio run -t upload`) or control presets over the 115200-baud Serial CLI — safe even if a 9 V Boss power supply is plugged in at the same time.

---

## Table of Contents

1. [Visual Preview & Review Gallery](#1-visual-preview--review-gallery)
2. [Baby-Steps Ordering Guide ("Send-Out Map" — 6 Simple Stops)](#2-baby-steps-ordering-guide-send-out-map--6-simple-stops)
   - [Before You Order: Critical Alerts & Prototype #1 Cost Rollup](#before-you-order-critical-alerts--prototype-1-cost-rollup)
   - [Stop 1 — JLCPCB: Pre-Populated PCBs (2 Boards)](#stop-1--jlcpcb-jlcpcbcom--pre-populated-pcbs-2-boards)
   - [Stop 2 — JLC3DP: 3D-Printed Chassis & Clear SLA RGB Optics (Combine with Stop 1!)](#stop-2--jlc3dp-jlc3dpcom--3d-printed-chassis--clear-sla-rgb-optics-combine-with-stop-1)
   - [Stop 3 — Tayda Electronics: 1590BB Enclosure, CNC Drilling & UV Print](#stop-3--tayda-electronics-taydaelectronicscom--drilltaydakitscom)
   - [Stop 4 — Digi-Key: Encoders, Light Pipe, Zero-Crimp Harnesses & Screws](#stop-4--digi-key-digikeycom-bom-upload)
   - [Stop 5 — Love My Switches: Matte Black Knobs, Sleeves & Compact Jacks](#stop-5--love-my-switches-lovemyswitchescom)
   - [Stop 6 — Specialty Modules, Brass Inserts & EPDM Foam](#stop-6--specialty-modules-brass-inserts--epdm-foam)
3. [Step-by-Step Build, Bench Test & USB-C Flashing Guide](#3-step-by-step-build-bench-test--usb-c-flashing-guide)
   - [Phase 1: Receiving & Pre-Flight Inspection](#phase-1-receiving--pre-flight-inspection)
   - [Phase 2: Hand-Soldering & Brass Heat-Set Inserts](#phase-2-hand-soldering--brass-heat-set-inserts)
   - [Phase 3: Open-Bench Power Bring-Up & USB-C Flashing (Before Boxing!)](#phase-3-open-bench-power-bring-up--usb-c-flashing-before-boxing)
   - [Phase 4: Exact Off-Board Wiring Table](#phase-4-exact-off-board-wiring-table)
   - [Phase 5: Mechanical Drop-In Assembly & 5-Second Battery Swap](#phase-5-mechanical-drop-in-assembly--5-second-battery-swap)
4. [Key Electrical & Mechanical Engineering Notes](#4-key-electrical--mechanical-engineering-notes)
5. [Scaling Prototype #1 to Commercial Production](#5-scaling-prototype-1-to-commercial-production)
6. [Honest Verification Summary (What Is Proved vs. What Requires Prototype #1)](#6-honest-verification-summary-what-is-proved-vs-what-requires-prototype-1)
7. [Repository File Map](#7-repository-file-map)

---

## 1. Visual Preview & Review Gallery

### Interactive 3D Assembly & Bracket Viewer (Three.js)
- **[`FAB/RENDERS/interactive-3d-preview.html`](FAB/RENDERS/interactive-3d-preview.html)** — Download and open directly in any web browser (zero server needed!) to orbit, zoom, drag the **0–100% Exploded View** slider, toggle **X-Ray Shell** and 10 part layers, and click live **Pedal Mode / Press P1–P3** buttons to preview the glowing RGB collars and 2.4" LCD UI.

### Blender Cycles 3D Renders ([`FAB/RENDERS/scentless-apprentice.blend`](FAB/RENDERS/scentless-apprentice.blend))

<table>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/02-exploded-assembly.png" alt="Exploded Assembly"/><br/>
      <b>02 — 8-Layer Exploded Assembly</b>
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/07-bracket-3d-parts.png" alt="3D-Printed Bracket and Clear SLA RGB Optics"/><br/>
      <b>07 — Drop-In PA12 Bracket, LCD Clamp &amp; Clear SLA RGB Optics</b>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/04-knobs-rgb-closeup.png" alt="Knobs and RGB Halos Close-Up"/><br/>
      <b>04 — Clicky Main Knob + 3 Weighted Knobs &amp; 360° RGB Halos</b>
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/05-stomp-led-screen.png" alt="Stomp, Activated LED, and 2.4 inch LCD"/><br/>
      <b>05 — Lehle Stomp, Crystal Activated LED &amp; 2.4" Stage UI</b>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/03-bottom-open-battery.png" alt="Bottom Open Battery Swap"/><br/>
      <b>03 — Blank Bottom Cover Off (5-Second 9 V Battery Swap)</b>
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/06-back-usbc-dc.png" alt="Back Wall USB-C and 9V DC"/><br/>
      <b>06 — Rear Heel Wall (USB-C Flash/CLI &amp; Isolated 9 V DC)</b>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/08-inside-cutaway.png" alt="Internal Cutaway"/><br/>
      <b>08 — Shell-Hidden Interior Packaging Cutaway</b>
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/pcb-main-front.png" alt="Main 4-Layer PCB Front"/><br/>
      <b>Main 4-Layer PCB (0 DRC Errors, Solid L2 GND Plane)</b>
    </td>
  </tr>
</table>

### KiCad 7 Schematics & Routed PCB Plots

<table>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/schematic-main.png" alt="Main PCB Schematic"/><br/>
      <b><a href="FAB/RENDERS/schematic-main.png">Main PCB Schematic</a></b> (0 ERC Errors, 106 parts)
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/schematic-ui.png" alt="Top UI PCB Schematic"/><br/>
      <b><a href="FAB/RENDERS/schematic-ui.png">Top UI PCB Schematic</a></b> (0 ERC Errors, 61 parts)
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/pcb-ui-front.png" alt="Top UI PCB Front"/><br/>
      <b><a href="FAB/RENDERS/pcb-ui-front.png">Top UI PCB Front</a></b> (4× Encoders + 16× RGB LEDs)
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/pcb-ui-back.png" alt="Top UI PCB Back"/><br/>
      <b><a href="FAB/RENDERS/pcb-ui-back.png">Top UI PCB Back</a></b> (<code>U1</code> TCA9555PWR + <code>C1</code> + <code>J1</code>)
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/pcb-main-back.png" alt="Main PCB Back"/><br/>
      <b><a href="FAB/RENDERS/pcb-main-back.png">Main PCB Back</a></b> (0 Components on B.Cu — Single-Sided Top PCBA)
    </td>
    <td align="center" width="50%">
      <img src="FAB/RENDERS/cad-uv-artwork.png" alt="Tayda UV Print V2 Artwork"/><br/>
      <b><a href="CAD/1590BB-uv-artwork.pdf">Tayda UV Print V2 Artwork</a></b> (<code>RDG_WHITE</code> + CMYK)
    </td>
  </tr>
</table>

### Enclosure CNC & 1:1 Manual Drill Blueprint

<p align="center">
  <img src="FAB/RENDERS/cad-drill-template.png" alt="Tayda 1590BB 1:1 CNC and Manual Drill Sheet" width="100%"/><br/>
  <b><a href="CAD/1590BB-drill.pdf">CAD/1590BB-drill.pdf</a></b> — All 27 Tayda CNC coordinates (with mandatory <code>+0.40 mm</code> pre-coat oversize) + 100 mm calibration bar
</p>

---

## 2. Baby-Steps Ordering Guide ("Send-Out Map" — 6 Simple Stops)

Everything needed to build Prototype #1 comes from **6 simple vendor stops** — and every single file you need to upload is pre-bundled by vendor inside **[`PACKAGES/`](PACKAGES/)**:

| Ready-to-Upload Folder | Vendor Website | What's Inside |
| :--- | :--- | :--- |
| **[`PACKAGES/01-JLCPCB-PCBs/`](PACKAGES/01-JLCPCB-PCBs/)** | [jlcpcb.com](https://jlcpcb.com/) | `01A-Main-Board-4Layer-TopPCBA/` & `01B-UI-Board-2Layer-BothSidesPCBA/` (Gerber ZIPs + BOM + CPL + exact click settings) |
| **[`PACKAGES/02-JLC3DP-3D-Prints/`](PACKAGES/02-JLC3DP-3D-Prints/)** | [jlc3dp.com](https://jlc3dp.com/) | Pre-sorted by exact surface finish (`PA12-HP-Black-MJF/`, `8001-SLA-Glossy-Oiled/`, `8001-SLA-Matte-Frosted-NO-Oil/`, `Shortcut-Single-Plate/`) |
| **[`PACKAGES/03-Tayda-Enclosure-CNC-UV/`](PACKAGES/03-Tayda-Enclosure-CNC-UV/)** | [drill.taydakits.com/dashboard](https://drill.taydakits.com/dashboard) | Single-page **`1590BB-uv-SideA.pdf`** (+ optional Side B/C/E PDFs), copy-paste CNC table, `holes.csv`, 1:1 drill PDF, DXFs |
| **[`PACKAGES/04-DigiKey-Upload/`](PACKAGES/04-DigiKey-Upload/)** | [digikey.com/en/mylists](https://www.digikey.com/en/mylists) | `digikey-upload.csv` (15 live-verified `-ND` SKUs, 1-click upload) |
| **[`PACKAGES/05-Mouser-Backup-Upload/`](PACKAGES/05-Mouser-Backup-Upload/)** | [mouser.com/en/bomtool](https://www.mouser.com/en/bomtool/) | `mouser-upload.csv` (11 live-verified Mouser backup/alt SKUs) |
| **[`PACKAGES/06-Direct-Order-Links/`](PACKAGES/06-Direct-Order-Links/)** | Direct vendor checkouts | [`ORDER_LINKS_CHECKLIST.md`](PACKAGES/06-Direct-Order-Links/ORDER_LINKS_CHECKLIST.md) — every direct HTTP 200 clickable product URL |

> **Pro Tip — Order in Lead-Time Order:** Place **Stop 3 (Tayda CNC/UV, ~10–15 business days)** and the **`ESP32-A1S` V2.3 (`ES8388`) module in Stop 6 (~7–14 days)** first, then **Stops 1 + 2 together in one JLCPCB cart (~5–8 business days)** to save `~$15–$20` on shipping, and finally **Stops 4, 5, and remaining Stop 6 items (~2–5 business days)**.

### Complete BOM Package Files (`BOM/`)
- **[`BOM/scentless-apprentice-bom.xlsx`](BOM/scentless-apprentice-bom.xlsx)** — 6-tab Excel master workbook (`Summary & Cost`, `Full Master BOM`, `Off-Board Order Sheet`, `Main PCBA (LCSC)`, `UI PCBA (LCSC)`, `Vendor Split`)
- **[`BOM/scentless-apprentice-bom.csv`](BOM/scentless-apprentice-bom.csv)** — Unified master BOM (Sections A–E, 97 lines)
- **[`BOM/other-vendors-cart.md`](BOM/other-vendors-cart.md)** — Printable checkout checklist with live-verified direct product links
- **[`BOM/digikey-upload.csv`](BOM/digikey-upload.csv)** & **[`BOM/mouser-upload.csv`](BOM/mouser-upload.csv)** — Direct BOM-uploader CSVs

### Before You Order: Critical Alerts & Prototype #1 Cost Rollup

1. **`ESP32-A1S` (`U6`) MUST be V2.3 (`ES8388` codec):** LCSC `C277945` is out of stock, so `U6` is **DNP** on the Main PCB. Order **2 pcs** (1 build + 1 spare) externally and confirm the vendor explicitly ships **`ES8388` (V2.3)** — **NEVER** legacy `AC101` (V1.3)!
2. **UI PCB Is Double-Sided PCBA:** `U1` (`TCA9555PWR`) and `C1` (`47 µF`) sit on the **Bottom** (`B.Cu`) while `16× SK6812-EC20` + passives sit on the **Top** (`F.Cu`). Select **Both Sides (Top + Bottom)** on JLCPCB for the UI board!
3. **Two Different Clear SLA Finishes at JLC3DP (Do NOT Mix!):** Order the **4 Collectors** with **Sanded + Clear Oil Spray** (glossy high-TIR light piping) and the **4 Halo Rings** with **Matte / Sanded ONLY — NO Clear Oil!** (frosted 360° diffuse glow).
4. **Exact Tayda SKUs:** Enclosure = **`A-5880`** (Matte Black Sand Texture 1590BB; note `A-5164` is bare unfinished aluminum, while Tayda's 1590BB service SKUs use the `A-5164-CST-DR1` / `A-5164-CST-UV1` prefix). **NEVER** add `A-5849` (Lawn Green 1590B) or `A-5865` (125B Matte Dark Gray).
5. **Fastener Length (`M2.5 × 6 mm` Everywhere):** Use `M2.5 × 6 mm` screws for all 9 heat-set inserts (`5×` Main PCB + `4×` LCD clamp). **Never** install `12 mm` screws in `lcd-clamp.stl` — they will bottom out into the enclosure ceiling!

| Stop | Vendor | Verified 1-Pedal Core | Proto #1 Outlay (Incl. MOQ) | Lead Time / Quote Notes |
| :---: | :--- | :---: | :---: | :--- |
| **1** | **JLCPCB** (2 PCBs + PCBA) | `$6.51` *(verified actives)* | `$13.02` *(2-board PCBA min)* | + Live PCB fab quote (5-board MOQ), 41 passive lines & Extended feeder fees |
| **2** | **JLC3DP** (PA12 + 8001 SLA) | *Live Quote* | *Live Quote* | **Ship in same cart as Stop 1** (~5–8 business days combined) |
| **3** | **Tayda** (`A-5880` + CNC + UV) | `$18.48` | `$18.48` | + `~$3` cutout milling surcharge (`W1` + `W_USB`); ~10–15 business days |
| **4** | **Digi-Key** (`digikey-upload.csv`) | `$27.76` | `$29.15` | 15 live-verified SKUs (incl. spare screw & JST leads); 2–3 business days |
| **5** | **Love My Switches** | `$17.62` | `$17.62` | +`$2.70` (or `$3.50` Pro) if choosing optional budget soft-touch footswitch; 3–5 days |
| **6** | **Waveshare + Lehle + Inserts + A1S + Foam** | `$25.56` *(priced)* | `$37.38` *(priced)* | Waveshare `$10.99`, Lehle `$13.40`, CNC Kitchen 100-pk `$12.99` (`$1.17`/pedal) + external `ESP32-A1S` (`~$10–$15` ea ×2) + EPDM foam (`~$5–$8`) |
| — | **Verified Priced Core Subtotal** | **`$95.93`** | **`$115.65`** | *Excludes live JLCPCB/JLC3DP quotes, external ESP32-A1S, EPDM foam & shipping* |

---

### Stop 1 — JLCPCB (`jlcpcb.com`) — Pre-Populated PCBs (2 Boards)

Go to **[jlcpcb.com](https://jlcpcb.com/)** and add **both boards** from **`PACKAGES/01-JLCPCB-PCBs/`** to your cart (do **not** check out until you add Stop 2's 3D prints to the same cart!).

#### Board 1: Main Audio / DSP / Power PCB (`81.0 × 82.5 mm` with 9 V battery cutout)
1. Click **Add Gerber File** and upload:
   - **`PACKAGES/01-JLCPCB-PCBs/01A-Main-Board-4Layer-TopPCBA/scentless-apprentice-main-gerbers.zip`**
2. Select these exact fabrication settings:
   - **Layers:** `4`
   - **Layer Stackup:** **`JLC04161H-7628`** *(mandatory for solid L2 GND plane and USB-C 90 Ω impedance)*
   - **PCB Thickness:** `1.6 mm`
   - **PCB Qty:** `5` *(standard MOQ)*
   - **PCB Color:** `Matte Black` *(or `Black`)*
   - **Surface Finish:** **`ENIG-RoHS`** *(recommended for flat hand-reflow of the castellated `ESP32-A1S`)* or `LeadFree HASL`
3. Toggle **PCB Assembly** → **ON**:
   - **Assembly Side:** **`Assemble top side`** *(Single-Sided Top PCBA — 100% of populated parts are on `F.Cu`)*
   - **PCBA Qty:** `2` *(minimum; gives you 1 build + 1 spare)*
   - **Confirm Parts Placement:** Check **Yes**
4. Click **Next** and upload:
   - **BOM File:** **`PACKAGES/01-JLCPCB-PCBs/01A-Main-Board-4Layer-TopPCBA/JLCPCB_BOM_main.csv`** *(52 unique LCSC parts, 105 placements)*
   - **CPL File:** **`PACKAGES/01-JLCPCB-PCBs/01A-Main-Board-4Layer-TopPCBA/JLCPCB_CPL_main.csv`**
5. Verify in JLCPCB's 3D DFM viewer:
   - **`U6` (`ESP32-A1S`) is intentionally DNP** (empty castellated pads — you will reflow it yourself in Phase 2!).
   - Verify pin-1 dot orientations on `U1` (`LMR51430XFDDCR`), `U2` (`TLV1117LV33DCYR`), `U3` (`USBLC6-2SC6`), `U4` (`CH340C`), `U5` (`OPA1678IDR`), `U7` (`SN74AHCT1G125DBVR`), electrolytic caps, and the pin-1 corner notch on **`D6` (`WS2812B-B-V6`)**.
6. Click **Save to Cart**.

#### Board 2: Top UI / RGB Collar PCB (`82.0 × 24.0 mm`)
1. Start a new PCB quote, click **Add Gerber File**, and upload:
   - **`PACKAGES/01-JLCPCB-PCBs/01B-UI-Board-2Layer-BothSidesPCBA/scentless-apprentice-ui-gerbers.zip`**
2. Select these exact fabrication settings:
   - **Layers:** `2`
   - **PCB Thickness:** `1.6 mm`
   - **PCB Qty:** `5`
   - **PCB Color:** **`Matte Black`** *(critical: absorbs stray light outside the baffle chambers)*
   - **Silkscreen:** **`White`** *(critical: white reflective silkscreen rings inside the 4 LED chambers bounce +15–20% extra light up into the clear collectors!)*
   - **Surface Finish:** `LeadFree HASL` or `ENIG-RoHS`
3. Toggle **PCB Assembly** → **ON**:
   - **Assembly Side:** **`Assemble both sides (Top + Bottom)`** *(CRITICAL! `U1` `TCA9555PWR` & `C1` `47 µF` are on the **Bottom**, while `16× SK6812-EC20` & passives are on the **Top**!)*
   - **PCBA Qty:** `2`
   - **Confirm Parts Placement:** Check **Yes**
4. Click **Next** and upload:
   - **BOM File:** **`PACKAGES/01-JLCPCB-PCBs/01B-UI-Board-2Layer-BothSidesPCBA/JLCPCB_BOM_ui.csv`** *(6 unique LCSC parts, 56 placements)*
   - **CPL File:** **`PACKAGES/01-JLCPCB-PCBs/01B-UI-Board-2Layer-BothSidesPCBA/JLCPCB_CPL_ui.csv`**
5. Verify in JLCPCB's 3D DFM viewer:
   - **Bottom side:** `U1` (`TCA9555PWR`) and `C1` (`47 µF / 16 V`) are placed cleanly.
   - **Top side:** All **16× `SK6812-EC20`** (`D1–D16`) corner notches align with the footprint pin-1 markers, plus `16× 10 kΩ`, `10× 100 nF`, and `12× 10 nF`.
   - **`SW1–SW4` (Bourns encoders) and `J1` (`B8B-PH-K-S`) are intentionally DNP** — you will hand-solder them in Phase 2!
6. Click **Save to Cart** — then go straight to **Stop 2** before paying!

---

### Stop 2 — JLC3DP (`jlc3dp.com`) — 3D-Printed Chassis & Clear SLA RGB Optics (Combine with Stop 1!)

Log into **[jlc3dp.com](https://jlc3dp.com/)** with the **same JLCPCB account** so these ship in the exact same box as your PCBs. All files are pre-sorted by finish inside **`PACKAGES/02-JLC3DP-3D-Prints/`**:

#### Part A: Opaque Black Mechanical Carrier & LCD Clamp (`PA12-HP-Black-MJF/`)
Upload both files and select **`MJF` → `PA12-HP Nylon` → `Dyed Black`** *(matte black, 100% light-tight, `> 170 °C` HDT; Black PETG FDM is an acceptable budget fallback)*:

| Upload File | Qty | Material & Finish | Role |
| :--- | :---: | :--- | :--- |
| **`PACKAGES/02-JLC3DP-3D-Prints/PA12-HP-Black-MJF/chassis.stl`** | **1** | **`PA12-HP Nylon` (MJF, Dyed Black)** | Anti-rattle drop-in carrier: 4 light-baffle chambers, Waveshare LCD cradle, Activated LED chimney, 9 V battery bay, 5× Main PCB standoffs, bottom EPDM rails |
| **`PACKAGES/02-JLC3DP-3D-Prints/PA12-HP-Black-MJF/lcd-clamp.stl`** | **1** | **`PA12-HP Nylon` (MJF, Dyed Black)** | 2.2 mm rear retention clamp locking the Waveshare `18366` LCD via 4× `M2.5 × 6 mm` screws |

#### Part B: Clear SLA RGB Light Pipes & 360° Halos (`8001 Transparent Resin`)

Choose **Option A (Recommended for Maximum 360° Uniformity)** or **Option B (1-Plate Prototype Shortcut)**:

- **Option A — Individual Parts with Exact Factory Finishes (Recommended!):**

| Upload File | Qty | Material | Surface Finish (**DO NOT MIX!**) | Role |
| :--- | :---: | :--- | :--- | :--- |
| **`PACKAGES/02-JLC3DP-3D-Prints/8001-SLA-Glossy-Oiled/rgb-collector-main.stl`** | **1** | **`8001 Transparent Resin` (SLA)** | **`Sanded + Clear Oil Spray`** *(glossy!)* | High-TIR 4-leg internal light collector for Main `ENC0` |
| **`PACKAGES/02-JLC3DP-3D-Prints/8001-SLA-Glossy-Oiled/rgb-collector-param.stl`** | **3** | **`8001 Transparent Resin` (SLA)** | **`Sanded + Clear Oil Spray`** *(glossy!)* | High-TIR 4-leg internal light collectors for `ENC1–ENC3` |
| **`PACKAGES/02-JLC3DP-3D-Prints/8001-SLA-Matte-Frosted-NO-Oil/rgb-halo-main.stl`** | **1** | **`8001 Transparent Resin` (SLA)** | **`Sanded / Matte ONLY — NO Clear Oil!`** | Velvety frosted Ø23.2 mm 360° V-prism halo ring for Main `ENC0` |
| **`PACKAGES/02-JLC3DP-3D-Prints/8001-SLA-Matte-Frosted-NO-Oil/rgb-halo-param.stl`** | **3** | **`8001 Transparent Resin` (SLA)** | **`Sanded / Matte ONLY — NO Clear Oil!`** | Velvety frosted Ø18.2 mm 360° V-prism halo rings for `ENC1–ENC3` |

- **Option B — Single-Plate Prototype Shortcut:**
  - Upload **`PACKAGES/02-JLC3DP-3D-Prints/Shortcut-Single-Plate/rgb-optics-plate.stl`** (`Qty: 1`) in **`8001 Transparent Resin` (SLA) — Sanded / Matte ONLY**.
  - After it arrives, snap the 8 pieces off the sprue and brush **clear gloss acrylic lacquer ONLY onto the 4 internal collectors**, leaving the 4 external halo rings matte frosted.

Now **check out Stops 1 + 2 together** in your combined JLCPCB cart!

---

### Stop 3 — Tayda Electronics (`taydaelectronics.com` + `drill.taydakits.com`)

Order the enclosure, CNC drilling, and UV artwork together in one job using **`PACKAGES/03-Tayda-Enclosure-CNC-UV/`**:

1. Open the **Tayda Box Tool Dashboard**: **[drill.taydakits.com/dashboard](https://drill.taydakits.com/dashboard)**
2. Start a new **1590BB** custom enclosure order (Portrait orientation, right-side up, lid on bottom):
   - **Enclosure (`1×`):** **`A-5880`** — [1590BB Matte Black Sand Texture](https://www.taydaelectronics.com/matte-black-sand-texture-1590bb-style-aluminum-diecast-enclosure.html) (**`$8.99`**, includes blank bottom lid & 4× `#6-32` screws). *(Note: `A-5164` is the bare unfinished aluminum version, while Tayda's CNC/UV service SKUs use the `A-5164-CST-*` prefix.)*
   - **CNC Drilling Service (`1×`):** **`A-5164-CST-DR1`** — [1590BB Custom Drill Service](https://www.taydaelectronics.com/1590bb-custom-drill-enclosure-service.html) (**`$4.50`** base + `~$3` cutout milling surcharge for `W1` LCD rect & `W_USB` oval).
     - Copy-paste all **27 features** verbatim from **[`PACKAGES/03-Tayda-Enclosure-CNC-UV/TAYDA_DRILL_AND_UV_GUIDE.md`](PACKAGES/03-Tayda-Enclosure-CNC-UV/TAYDA_DRILL_AND_UV_GUIDE.md)** (also in **[`CAD/holes.csv`](CAD/holes.csv)**).
     - **Important:** Every diameter ALREADY includes Tayda's mandatory **`+0.40 mm` pre-coat powder-coat oversize** (`Ø7.60 mm` M7 encoders, `Ø10.00 mm` 3/8-32 jacks, `Ø12.90 mm` footswitch, `Ø13.10 mm` DC jack, `Ø4.40 mm` Bivar pipe, `Ø3.40/3.20 mm` optical holes). **Do NOT add another `+0.40 mm`!**
   - **UV Printing Service (`1×`):** **`A-5164-CST-UV1`** — [1590BB Side A UV Printing Service](https://www.taydaelectronics.com/1590bb-uv-printing-service.html) (**`$4.99`**).
     - Upload the ready-to-go **single-page** **`PACKAGES/03-Tayda-Enclosure-CNC-UV/1590BB-uv-SideA.pdf`** (`90.00 × 115.50 mm` Portrait, `WHITE` `RDG_WHITE` spot underbase + `CMYK`, 100% vector outlines, zero live fonts, with `← OUT` and `IN →` arrows aligned directly over the side jacks!).
     - *(Optional wall labels: individual single-page PDFs `1590BB-uv-SideB.pdf`, `1590BB-uv-SideC.pdf`, and `1590BB-uv-SideE.pdf` are also ready in the same folder if you add Side B/C/E UV printing.)*
     - Pre-flight the PDF in Tayda's PDF Analyzer tool (`pdfman` / `pdfman`) and verify the 2D unfolded box preview before paying.
   - **SKU Warning:** **NEVER** add `A-5849` (Lawn Green 1590B) or `A-5865` (125B Matte Dark Gray) to your cart!

> **Drilling by Hand or Using a Local CNC Shop Instead?**  
> Use **[`PACKAGES/03-Tayda-Enclosure-CNC-UV/1590BB-drill.pdf`](PACKAGES/03-Tayda-Enclosure-CNC-UV/1590BB-drill.pdf)** (1:1 printable drill template with a `100 mm` calibration ruler bar), **[`1590BB-top.dxf`](PACKAGES/03-Tayda-Enclosure-CNC-UV/1590BB-top.dxf)**, **[`1590BB-walls.dxf`](PACKAGES/03-Tayda-Enclosure-CNC-UV/1590BB-walls.dxf)**, and **[`holes.csv`](PACKAGES/03-Tayda-Enclosure-CNC-UV/holes.csv)**.

---

### Stop 4 — Digi-Key (`digikey.com` BOM Upload)

1. Go to **[Digi-Key BOM Manager](https://www.digikey.com/en/mylists)** (or **Fast Add**).
2. Upload **`PACKAGES/04-DigiKey-Upload/digikey-upload.csv`** — **15 live-verified `-ND` SKUs (`$29.15` core subtotal)**, zero overlap with Love My Switches:

| Qty | Digi-Key SKU | MPN | What It Is |
| :---: | :--- | :--- | :--- |
| **1** | `PEC11R-4220F-S0024-ND` | `PEC11R-4220F-S0024` | **Clicky** 24-detent + push Main Encoder (`SW1` / `ENC0`) |
| **3** | `PEC11R-4020F-S0024-ND` | `PEC11R-4020F-S0024` | **Smooth** 0-detent + push Param Encoders (`SW2–SW4` / `ENC1–ENC3`) |
| **1** | `492-1308-ND` | `PLP5-2-750` | **Bivar `PLP5-2-750`** `19.05 mm` (`0.750"`) rigid polycarbonate Activated LED light pipe (`LP1`) |
| **1** | `36-233-ND` | `233` | Keystone 9 V battery snap with 6" leads |
| **1** | `N145-ND` | `EN22` | Energizer Industrial 9 V alkaline battery *(skip if buying locally)* |
| **1** | `455-1710-ND` | `B8B-PH-K-S` | JST-PH 8-pin vertical TH header (hand-solder on **UI PCB Bottom `B.Cu`** at `J1`) |
| **2** | `A100025-ND` | `1735447-8` | 8-pin 2.0 mm PH receptacle housings (`Main J5 ↔ UI J1`; in-stock TE direct sub for backordered `PHR-8`) |
| **1** | `455-1165-ND` | `PHR-2` | JST-PH 2-pin housing (`Main J6` footswitch) |
| **10** | `455-3358-ND` | `ASPHSPH24K102` | Pre-crimped 4" 24 AWG JST-PH jumper leads (**zero crimping!** 8× UI bus + 1× cut for FS + 1 spare) |
| **1** | `455-2268-ND` | `XHP-5` | JST-XH 5-pin housing (`Main J1` 9 V DC & battery) |
| **1** | `455-2219-ND` | `XHP-3` | JST-XH 3-pin housing (`Main J3` input TRS jack) |
| **1** | `455-2266-ND` | `XHP-2` | JST-XH 2-pin housing (`Main J7` output TS jack) |
| **6** | `455-3240-ND` | `ASXHSXH22K152` | Pre-crimped 6" 22 AWG JST-XH leads (**zero crimping!** Cut in half → 12 single leads for `J1/J3/J7` + 2 spares) |
| **10** | `36-29301-ND` | `29301` | Keystone **`M2.5 × 6 mm`** pan-head steel screws (`5×` Main PCB + `4×` LCD clamp + 1 spare) |
| **4** | `RP968-ND` | `RBS-1BK` | Essentra Ø12.7 mm black rubber feet (MOQ 1 drop-in match to **3M `SJ-5012`**; for multi-pedal runs add 56-sheet 3M `SJ-5012` SKU **`SJ5012-0-ND`**, `$7.67`) |

> **Mouser Backup / Alternate Cart (`PACKAGES/05-Mouser-Backup-Upload/mouser-upload.csv`):** If you prefer Mouser (or want genuine JST `306-PHR-8` housings, shorter 2" `306-ASPHSPH24K51` PH leads, Switchcraft `502-12B`/`502-11` jacks, or 4× spare black stainless `#6-32` lid screws `546-1590WMS100BK-EA`), upload `mouser-upload.csv` to **[Mouser BOM Tool](https://www.mouser.com/en/bomtool/)**.

---

### Stop 5 — Love My Switches (`lovemyswitches.com`)

Add these exact live-verified items at **[lovemyswitches.com](https://lovemyswitches.com/)** (**`$17.62` core subtotal**, or **`$20.32`** with the optional budget footswitch):

- [ ] **`1×`** [No Indicator Aluminum Knob — **"The Void"** (`20 mm` OD, Sandblasted Matte Black, `1/4"` Smooth)](https://lovemyswitches.com/no-indicator-aluminum-knob-the-void-1-4-smooth-shaft-20mm/) — **`$2.65`** *(Main `ENC0`)*
- [ ] **`3×`** [Sandblasted Black Aluminum Knob — **"The Pantherkill"** (`14.9 mm` OD, `1/4"` Smooth)](https://lovemyswitches.com/sandblasted-black-aluminum-knob-the-pantherkill-1-4-smooth-shaft-15mm-od/) — **`$2.35` ea (`$7.05`)** *(`ENC1–ENC3`)*
- [ ] **`4×`** [Brass Potentiometer Adapter Sleeve (`6.0 mm → 1/4"`)](https://lovemyswitches.com/potentiometer-adapter-sleeve-6-0mm-knurled-shaft-to-1-4-shaft-adapter/) — **`$0.54` ea (`$2.16`)** — **MANDATORY!** *(prevents wobble on Bourns `6.0 mm` shafts)*
- [ ] **`1×`** [Lumberg **`KLB 3`** 1/4" Stereo TRS Input Jack](https://lovemyswitches.com/1-4-stereo-jack-lumberg-klb-3/) — **`$2.05`** *(compact insulated body; Ring switches 9 V battery GND)*
- [ ] **`1×`** [Lumberg **`KLBM 3`** 1/4" Mono TS Output Jack](https://lovemyswitches.com/1-4-mono-jack-lumberg-klbm-3/) — **`$2.22`**
- [ ] **`1×`** [Lumberg **`NEB/J 21 C`** Isolated Switched 2.1 mm 9 V DC Jack](https://lovemyswitches.com/lumberg-switched-dc-power-jack-2-1mm/) — **`$1.49`** *(isolated nylon body — prevents `+9 V` outer sleeve from shorting to enclosure!)*
- [ ] *(Optional Budget Footswitch — exact same `Ø12.5 mm` hole `H1`)* **`1×`** [SPST Momentary Soft-Touch Foot Switch (NO)](https://lovemyswitches.com/spst-momentary-foot-switch-normally-open-soft-touch/) — **`$2.70`** *(or [Pro-Grade Solder-Lug Soft-Touch](https://lovemyswitches.com/pro-grade-spst-momentary-foot-switch-normally-open-soft-touch-solder-lug/) — **`$3.50`**)*

---

### Stop 6 — Specialty Modules, Brass Inserts & EPDM Foam

Full verified links & backup vendors are also collected in **[`PACKAGES/06-Direct-Order-Links/ORDER_LINKS_CHECKLIST.md`](PACKAGES/06-Direct-Order-Links/ORDER_LINKS_CHECKLIST.md)**:

| Item | Qty | Exact Spec / SKU | Direct Verified Link | Est. Price | Critical Note |
| :--- | :---: | :--- | :--- | :---: | :--- |
| **2.4" SPI TFT LCD** | **1** | **Waveshare `18366`** (`240 × 320` ILI9341, 4-wire SPI) | [Waveshare `18366`](https://www.waveshare.com/2.4inch-lcd-module.htm) | `$10.99` | **Includes the exact 8-pin PH2.0 cable** that plugs straight 1:1 into Main PCB `J4`! |
| **Pro Momentary Footswitch** | **1** | **Lehle `SWITCH BTN`** (Order **`3000`**, EAN `4260142210408`) | [Thomann US](https://www.thomannmusic.com/lehle_switch_btn.htm) / [Lehle](https://www.lehle.com/lehle-switch-btn) | `$13.40` *(Thomann)* | Silent 1M-cycle momentary switch w/ wire leads. *(Skip if using `$2.70` LMS alt in Stop 5.)* |
| **ESP32-A1S Audio Module** | **2** *(1+spare)* | Ai-Thinker **`ESP32-A1S` V2.3 (`ES8388`)** bare SMD-38 | [AliExpress Primary](https://www.aliexpress.com/item/1005001593671860.html) / [AliExpress V2.3 Alt](https://www.aliexpress.com/item/4000130915903.html) | `~$10–$15` ea | **CRITICAL:** Verify **`ES8388` chip / V2.3** marking — **NEVER `AC101` (V1.3)!** Buy bare module, not full dev board. |
| **Brass Heat-Set Inserts** | **1 pk** *(uses 9)* | **`CNC Kitchen TC-M2,5x4`** (`M2.5 × 4.0 mm` short, 100-pk) | [Printed Solid (M2.5×4 Pre-Selected)](https://www.printedsolid.com/products/cnc-kitchen-threaded-insert?variant=40670885675093) | `$12.99` (`$1.17`/pedal) | Matches all 9× `Ø3.6 mm` pilot bosses in `FAB/3D/chassis.stl`. |
| **Anti-Rattle Foam Tape** | **1 roll** | **1.0 mm thick × 15 mm wide** adhesive closed-cell black foam | [Walmart 1 mm × 15 mm Roll](https://www.walmart.com/ip/Uxcell-15mm-Width-1mm-Thick-Black-Single-Sided-Adhesive-Foam-Seal-Tape-2-Meter-Long-2Pcs/191843235) | `~$5–$8` | Fills the exact `1.00 mm` bottom-lid compression gap (`Y = -32.0 .. -31.0 mm`) & cushions the 9 V battery. |

---

## 3. Step-by-Step Build, Bench Test & USB-C Flashing Guide

> **Golden Rule:** Reflow, hand-solder, power-test, **flash over USB-C**, and play guitar through the boards **OPEN ON THE BENCH** before screwing anything into the aluminum enclosure!

### Phase 1: Receiving & Pre-Flight Inspection

1. **Measure Your Real Tayda 1590BB Shell (`A-5880`):** Use digital calipers to measure actual top-wall thickness (target `~2.35–2.55 mm` coated), internal cavity depth (target `~29.75 mm`), and verify all 27 CNC holes against `CAD/TAYDA_DRILL_AND_UV_GUIDE.md`. Test-fit `Bivar PLP5-2-750` (`19.05 mm` length) in `H2` and verify one M7 encoder bushing clears `H3–H6` cleanly.
2. **Inspect the `ESP32-A1S` Module (`U6`):** Confirm **V2.3 / `ES8388`** before reflowing! Locate **Pin 1 (`GND`)** on the castellated edge and verify it aligns with the **Pin 1** silkscreen mark on Main PCB `U6` (Pin 1–19 on one side, Pin 20–38 on the opposite side; analog pins `21–26` face the toe/audio bridge, UART/EN pins `35–37` face the heel/`CH340C`).
3. **Inspect JLC3DP Optics:** Verify the **4× collectors** are **glossy clear (oiled)** and the **4× halo rings** are **matte frosted (NO clear oil)**.

### Phase 2: Hand-Soldering & Brass Heat-Set Inserts

1. **Reflow `U6` (`ESP32-A1S` V2.3) onto Main PCB (`F.Cu`):**
   - Tack two opposite corner castellated pads first, verify all 38 pads align squarely, then solder each castellated pad cleanly with flux + fine chisel tip (or hot air). Inspect under magnification for zero bridges on `IO12` (Pin 8) and `IO5` (Pin 29).
2. **Hand-Solder Top UI PCB DNP Parts:**
   - **Top Side (`F.Cu`):** Solder **`SW1`** (`PEC11R-4220F` **clicky** 24-detent) into **`ENC0` (Main, leftmost)**, and **`SW2–SW4`** (`PEC11R-4020F` **smooth** 0-detent) into **`ENC1–ENC3`**. Ensure every encoder body sits 100% flat against the PCB, then clip the bottom leads cleanly to **`≤ 2.1 mm`** below `B.Cu`.
   - **Bottom Side (`B.Cu`):** Solder **`J1` (`B8B-PH-K-S`)** onto the **BOTTOM (`B.Cu`)** of the UI PCB so the shrouded header pins point **downward** toward Main PCB `J5`!
3. **Install 9× Brass Heat-Set Inserts in `FAB/3D/chassis.stl`:**
   - Using a soldering iron set to `~210–230 °C` (for PA12-HP Nylon), press **9× `CNC Kitchen TC-M2,5x4`** inserts straight and flush into the 9 pilot bosses:
     - **5× Main PCB standoffs** (`MH1–MH5`)
     - **4× LCD clamp bosses** (`lcd-clamp.stl`)
   - Verify an **`M2.5 × 6 mm`** screw (`36-29301-ND`) threads smoothly into every insert.
   - **WARNING:** Use **`M2.5 × 6 mm` screws ONLY** for all 9 positions. **NEVER** use `12 mm` screws in `lcd-clamp.stl` — they will punch through and bottom out against the enclosure ceiling!

### Phase 3: Open-Bench Power Bring-Up & USB-C Flashing (Before Boxing!)

1. **Multimeter Short Check (Unpowered):** Check resistance to `GND` on `+9V_IN`, `+5V_BUS`, `+5V_LED`, `+3V3_DIG`, and `+3V3_CODEC`. Confirm no dead shorts (`> 1 kΩ` after caps charge).
2. **USB-C Power Bring-Up:** Plug a USB-C data cable from your computer into Main PCB `J2` (**no 9 V DC yet**).
   - Measure rails: `+5V_BUS ≈ 4.65–4.70 V`, `+3V3_DIG = 3.30 V ±0.05 V`, `+3V3_CODEC = 3.30 V ±0.05 V`, `+9V_IN = 0.00 V` *(zero back-feed!)*.
   - Confirm a `CH340C` USB serial port enumerates on your PC (`/dev/ttyUSB0`, `/dev/cu.wchusbserial*`, or `COMx`).
3. **Compile & Flash Firmware Over USB-C:**
   - The onboard `CH340C` + dual-`MMBT3904` auto-reset circuit (`DTR#`/`RTS#` → `EN`/`IO0`) flashes hands-free with zero buttons:
   ```bash
   cd firmware

   # Option A — PlatformIO (Recommended): build, auto-flash & open 115200-baud CLI
   pio run -e esp32-a1s -t upload
   pio device monitor -b 115200
   ```
   - Or flash the compiled `.bin` files directly with standalone **`esptool.py`** (replace `/dev/ttyUSB0` with your port):
   ```bash
   esptool.py --chip esp32 --port /dev/ttyUSB0 --baud 921600 \
     --before default_reset --after hard_reset write_flash -z \
     --flash_mode dio --flash_freq 80m --flash_size 4MB \
     0x1000  .pio/build/esp32-a1s/bootloader.bin \
     0x8000  .pio/build/esp32-a1s/partitions.bin \
     0x10000 .pio/build/esp32-a1s/firmware.bin
   ```
4. **Bench Subsystems & Audio Verification:**
   - Unplug USB-C, plug in the **Waveshare `18366` LCD** (`J4` using its included 8-pin PH2.0 cable), the **Top UI PCB** (`J5 ↔ UI J1` straight 1:1 8-pin PH2.0 harness), and the **footswitch** (`J6`), then reconnect USB-C.
   - Type `STATUS` in the 115200-baud Serial Monitor (see [`firmware/README.md`](firmware/README.md) for all JSON CLI commands: `LIST`, `LOAD <slug>`, `SET <p> <v>`, `BYPASS`, `LED`, `GAIN`, `STATUS`, `SAVE`).
   - Verify:
     - `ES8388` (`0x10`) and `TCA9555` (`0x20`) both detect cleanly at boot.
     - 2.4" LCD displays the active pedal UI with smooth `20 kHz` PWM backlight.
     - Turning/pressing `ENC0` browses the 8 categories & 11 models; pressing `ENC1–ENC3` cycles virtual knob banks and changes their 4-LED RGB halos (`Cyan` / `Amber` / `Magenta` / `Emerald`).
     - Pressing the footswitch toggles bypass and **immediately turns `D6` (`LED[0]`) completely OFF `(0, 0, 0)`** when bypassed!
   - Plug in a **9 V center-negative guitar PSU** (you can leave USB-C connected simultaneously — dual `SS34` ORing guarantees zero back-feed to your PC!):
     - Verify `+5V_BUS = 5.00 V`, `+9V_ANALOG ≈ 8.50 V`, `VREF ≈ 4.25 V`, and **`OUT_TIP = 0.000 V DC`**!
     - Connect guitar + amp via `J3`/`J7` harness and audition analog bypass (`BYPASS 1`) and all 11 DSP models (`rat`, `metal`, `808`, `blues`, `muff`, `chorus`, `trem`, `tape`, `hall`, `amp`, `utility`).

### Phase 4: Exact Off-Board Wiring Table

Build all harnesses by snapping the pre-crimped Digi-Key JST-XH (`455-3240-ND`, cut in half) and JST-PH (`455-3358-ND`) leads directly into their housings (**zero crimping required!**). Full pinout details and IC maps live in **[`FAB/PCB/PINOUT.md`](FAB/PCB/PINOUT.md)**.

| Main PCB Header | Connector Type | Pin | Net Name | Exact Off-Board Destination | Critical Wiring Rule |
| :--- | :--- | :-: | :--- | :--- | :--- |
| **`J1`** (`J_PWR`) | JST-XH 5-Pin (`XHP-5`) | **1** | `VIN_RAW_IN` | `J_DC` (`NEB/J 21 C`) **Outer Sleeve (`+9 V` common)** | Feeds `F1` PPTC → `D1` TVS → `Q1` reverse-polarity P-MOSFET |
| | | **2** | `BAT_SW_POS` | `J_DC` (`NEB/J 21 C`) **Switched NC lug** | Opens mechanically when DC plug is inserted (**auto DC priority, 0 V drop!**) |
| | | **3** | `GND` | `J_DC` (`NEB/J 21 C`) **Center Pin (`0 V`)** | Standard Boss center-negative ground |
| | | **4** | `BAT_SW_POS` | 9 V Battery Snap **Red (`+`)** | Internally bridged on PCB to `J1` Pin 2 (`BAT_SW_POS`) |
| | | **5** | `BAT_NEG` | 9 V Battery Snap **Black (`-`)** | **ISOLATED FROM `GND`!** Routed on PCB *only* to `J3` Pin 2 (`IN_RING`)! |
| **`J3`** (`J_IN`) | JST-XH 3-Pin (`XHP-3`) | **1** | `IN_TIP` | `J_IN` (`KLB 3` TRS) **Tip** | Guitar input (`0.991 MΩ` Z_in) |
| | | **2** | `BAT_NEG` | `J_IN` (`KLB 3` TRS) **Ring** | **NEVER short to `GND`!** Inserting a mono TS guitar plug bridges Ring→Sleeve to turn on battery |
| | | **3** | `GND` | `J_IN` (`KLB 3` TRS) **Sleeve** | Analog & chassis ground bond |
| **`J7`** (`J_OUT`) | JST-XH 2-Pin (`XHP-2`) | **1** | `OUT_TIP` | `J_OUT` (`KLBM 3` TS) **Tip** | `0.000 V DC` blocked, anti-pop output |
| | | **2** | `GND` | `J_OUT` (`KLBM 3` TS) **Sleeve** | Output ground return & chassis bond |
| **`J6`** (`J_SW`) | JST-PH 2-Pin (`PHR-2`) | **1** | `FS_SW` *(via 1k)* | `FS1` (Lehle / LMS Momentary) **Lug 1** | Active-LOW momentary input (`GPIO19`) |
| | | **2** | `GND` | `FS1` (Lehle / LMS Momentary) **Lug 2** | Switch ground return |
| **`J4`** (`J_LCD`) | JST-PH 8-Pin | **1–8** | `VCC..BL` | Waveshare `18366` 2.4" LCD | **Exact 1:1 pinout** — plug Waveshare's included 8-pin PH2.0 cable straight in! |
| **`J5`** (`J_UI`) | JST-PH 8-Pin (`A100025-ND`) | **1–8** | `+5V_LED`..`RGB` | Top UI PCB **`J1`** (`B8B-PH-K-S` on `B.Cu`) | **Straight 1:1** (`1:+5V_LED, 2:+3V3_DIG, 3:GND, 4:GND, 5:SDA, 6:SCL, 7:EXP_INT, 8:RGB_DATA_5V_CHAIN`) |

> **Why Boss 9 V DC Priority & TRS Ground Switching Matter:**  
> - **Auto DC Priority (`J_DC` `NEB/J 21 C`):** Inserting a 9 V Boss barrel plug physically lifts the jack's switched NC leaf spring, disconnecting `BAT_POS` (`J1` Pin 2/4) with **zero diode voltage drop** and **zero risk of back-charging** a 9 V alkaline battery.  
> - **Zero Standby Battery Drain (`J_IN` `KLB 3` TRS):** `BAT_NEG` (battery black wire) travels `J1` Pin 5 → isolated PCB trace → `J3` Pin 2 → `J_IN` **Ring**. Unplugging the guitar cable opens `BAT_NEG` completely (`0.0 µA` drain). When external 9 V DC is plugged in, `J_DC`'s center pin provides `GND` directly so the pedal works on a pedalboard even with no input cable plugged in.

### Phase 5: Mechanical Drop-In Assembly & 5-Second Battery Swap

1. **Press-Fit the Activated LED Light Pipe:** Push **`Bivar PLP5-2-750`** from outside the top face (`Side A`) into hole `H2` until the `Ø5.0 mm` clear lens flange seats flush.
2. **Install Panel Jacks & Footswitch:** Mount `J_IN` (`KLB 3`, Side E), `J_OUT` (`KLBM 3`, Side C), **`J_DC` (`NEB/J 21 C`, Side B — isolated nylon body!)**, and `FS1` (Lehle / LMS momentary switch, `H1` toe) with their pre-soldered JST harnesses attached.
3. **Mount LCD into the PA12 Carrier:** Apply thin 1 mm EPDM cushion strips around the LCD bezel window if desired, seat the **Waveshare `18366` LCD** into the `FAB/3D/chassis.stl` cradle (PH2.0 cable exiting toward `-Z` / output side), place **`FAB/3D/lcd-clamp.stl`** behind it, and tighten **`4× M2.5 × 6 mm`** screws into the 4 heat-set inserts.
4. **Load Optics & Top UI PCB into the Carrier:** Drop the **4× glossy oiled Clear SLA collectors** (`1×` Main + `3×` Param) into their keyed pockets inside the black PA12 light-baffle chambers of `chassis.stl`, then seat the **Top UI PCB** onto the two alignment pins (`UH1`/`UH2`).
5. **Drop Carrier Subassembly into the Right-Side-Up 1590BB:** Slide the entire `chassis.stl` + LCD + collectors + Top UI PCB straight down into the inverted cast box. All **4 M7 encoder bushings** pass through `H3–H6`, all **16 clear collector posts** protrude `+1.0 mm` through their `Ø3.40/3.20 mm` optical holes, and the Bivar light pipe seats cleanly inside its opaque PA12 chimney.
6. **Torque Metal-to-Metal M7 Nuts & Snap On Frosted Halos:**
   - Install Bourns M7 washers + hex nuts directly onto the solid aluminum top face and torque firmly with a 10 mm deep socket (**zero plastic carries mechanical load!**).
   - Press the **4× matte frosted external 360° halo rings** (`1×` Main `Ø23.2 mm` + `3×` Param `Ø18.2 mm`) straight over the tightened M7 nuts onto the 4 protruding collector posts until flush with the top face.
7. **Fit Brass Sleeves & Matte Black Aluminum Knobs:**
   - Slide the **4× brass `6.0 mm → 1/4"` sleeves** onto the Bourns `PEC11R` shafts.
   - **Shaft Length Tip (`L = 20 mm`):** Because "The Void" (`12.5 mm H`) and "The Pantherkill" (`12.7 mm H`) have `~11 mm` bore depth, trim **`~1.8 mm`** off the aluminum encoder shaft tips with a flush cutter/Dremel so the knob skirt sits sleekly at `Y = +3.4 mm` (`1.2 mm` above the halo ring — place a `1.2 mm` spacer card on the halo while tightening each set screw so push-clicks never rub the halo!).
8. **Bolt Main PCB & Plug In All 6 Harnesses:**
   - Align the Main PCB USB-C receptacle (`J2`) gently into the `W_USB` rear cutout, lower onto the **5× `chassis.stl` standoffs (`MH1–MH5`)**, and secure with **`5× M2.5 × 6 mm`** screws.
   - Plug in all 6 keyed JST connectors: **`J1`** (DC/Bat), **`J3`** (In TRS), **`J4`** (Waveshare LCD), **`J5`** (UI bus → `UI J1`), **`J6`** (Footswitch), and **`J7`** (Out TS).
9. **Apply Bottom-Lid EPDM Compression Rails & Close the Pedal:**
   - Stick **1.0 mm self-adhesive black EPDM foam strips** onto the inside of the **blank bottom lid** along the `chassis.stl` compression rails (`Y = -32.0 .. -31.0 mm`) and across the 9 V battery bay.
   - Snap a 9 V battery onto `BAT_SNAP`, drop it into the open-bottom transverse cradle, and fasten the 4× `#6-32` lid screws.
   - **Zero-Rattle Lock + 5-Second Battery Swap:** Compressing the 1.0 mm EPDM foam against the carrier locks the chassis, LCD, UI stack, and 9 V battery rock-solid with zero rattle — and because **zero wires attach to the bottom lid**, swapping a dead 9 V battery on stage takes 4 screws and 5 seconds!

---

## 4. Key Electrical & Mechanical Engineering Notes

Deep-dive specifications are documented in [`docs/ANALOG_POWER_ARCHITECTURE.md`](docs/ANALOG_POWER_ARCHITECTURE.md), [`docs/RGB_OPTICS_SPEC.md`](docs/RGB_OPTICS_SPEC.md), [`docs/BLACKSTOMP_PIN_CONTRACT.md`](docs/BLACKSTOMP_PIN_CONTRACT.md), and [`FAB/PCB/PINOUT.md`](FAB/PCB/PINOUT.md). Key design decisions locked into Rev 1:

- **Silent Momentary Footswitch (NOT a Latching 3PDT):** Uses a silent **Lehle `SWITCH BTN`** (or `$2.25` LMS soft-touch) wired active-LOW to `GPIO19` (`1 kΩ` series `R40` + `10 kΩ` pull-up + `100 nF` hardware debounce). Short press toggles bypass; long press (`≥ 700 ms`) triggers **Tap Tempo** (Delay/Mod) or **NVS Preset Save**.
- **ES8388 Codec Internal Analog Bypass (No Mechanical Relay):** Zero relay coil draw and zero mechanical click. Drive/Fuzz/Mod/Amp/Utility models use ES8388 hardware **`analogBypass()`** (routing dry guitar straight through the codec's internal analog mixer path); Delay (`tape`) and Reverb (`hall`) use **`analogSoftBypass()`** so echoes and reverb tails ring out naturally after stepping off.
- **WiFi & Bluetooth Strictly OFF During Audio Playback:** `main.cpp` immediately shuts down Bluetooth (`btStop()`, `esp_bt_controller_disable()`) and never starts WiFi — completely eliminating `350+ mA` RF transmit current spikes and audible RF whine in high-gain distortion patches.
- **ESP32-A1S Strapping Safety & `IO0` MCLK Isolation:**
  - `GPIO15` (`LCD_CS`, Pin 10) has a `10 kΩ` pull-up (`R38`) keeping `MTDO` HIGH at boot.
  - `GPIO2` (`RGB_DATA`, Pin 11) has a `10 kΩ` pull-down (`R29`) holding the strapping pin LOW during UART flashing and keeping the RGB bus idle until RMT starts.
  - `GPIO0` (`IO0`, Pin 6) doubles as the high-speed ES8388 **`MCLK`** (`11.2896 MHz`): **`R16 = 1 kΩ`** placed right at Pin 6 isolates the `Q3` auto-flash transistor's collector capacitance and stub from `MCLK` while still pulling `IO0` solidly LOW during USB-C flashing.
  - `GPIO12` (`MTDI`, Pin 8) and `GPIO5` (`I2S_BCK`, Pin 29) are kept **strictly NC** externally.
- **`OPA1678IDR` Studio Audio Front-End & Properly `VREF`-Biased DC-Blocked Output:**
  - TI **`OPA1678IDR`** (`4.5 nV/√Hz`, `0.0001%` THD+N, rail-to-rail output, zero phase reversal, `4.5–36 V` supply — stays completely clean even on a half-dead 6 V battery!) powered from a quiet RC-filtered **`+9V_ANALOG`** rail (`100 Ω` + `220 µF`, `fc = 7.23 Hz`, `−96.8 dB` rejection at `500 kHz`).
  - True **`0.991 MΩ`** guitar input impedance (`10 MΩ || 1.1 MΩ`), `BAT54S` ESD clamp, and strictly **C0G/NP0** small signal capacitors (zero piezoelectric foot-stomp microphonics).
  - Output buffer `U5B` is cleanly biased to **`VREF ≈ +4.25 V`** (`10 kΩ/10 kΩ` + `47 µF`), passively sums `LOUT1`/`ROUT1` (`SPOLN`/`SPORN`) via `2.2 kΩ` 1% resistors, and drives **`OUT_TIP`** through **`C31 = 22 µF / 25 V`** DC blocker + **`100 kΩ`** anti-pop bleed + **`470 Ω`** short/cable-capacitance isolation (`0.000 V DC` at the output jack!).
- **`LMR51430XFDDCR` 500 kHz Forced-PWM Buck + `TLV1117LV33DCYR` LDO Thermal Budget:**
  - TI **`LMR51430XFDDCR`** (`C5219260`) runs in **500 kHz Forced-PWM (FPWM)** across the full `0–3 A` load range — unlike Eco-mode/PFM bucks, it never drops into the `5–25 kHz` audible band at light load! Cuts total enclosed pedal heat by **~65%** (`0.75 W` typical / `1.15 W` stage / `1.70 W` worst-case peak) and drops typical 9 V PSU draw to **`299 mA`** (runs comfortably on a standard 300 mA isolated pedalboard output!).
  - Buck outputs `5.32 V` through `SS34` ORing diode → **`5.00 V`** `+5V_BUS`, cleanly OR'd with USB-C `VBUS` via a second `SS34` (zero back-feed in either direction).
  - TI **`TLV1117LV33DCYR`** (`C15578`, SOT-223, `1 A`, `455 mV` dropout, `65 dB` PSRR) prevents the USB-C flashing brownouts common with `AMS1117-3.3`, followed by a dedicated `600 Ω` ferrite π-filter (`FB2`) feeding `+3V3_CODEC`.
- **True 5 V RGB Level Shifter (`SN74AHCT1G125DBVR`) + Unified 17-LED Chain + `Bivar PLP5-2-750`:**
  - TI **`SN74AHCT1G125DBVR`** (`C7484`, TTL `VIH_min = 2.0 V`) translates `3.3 V` ESP32 RMT (`GPIO2`) to full `5.0 V` CMOS logic through a `330 Ω` series damper (`R30`), powered from a ferrite-isolated `+5V_LED` rail (`FB1` + `470 µF` local charge reservoir trapping `1.1 kHz` LED PWM spikes).
  - **LED `[0]`:** Main PCB `D6` (`WS2812B-B-V6`, dead-coaxial `0.88 mm` under the `19.05 mm` **`Bivar PLP5-2-750`** polycarbonate pipe inside an opaque PA12 chimney; firmware forces `(0, 0, 0)` OFF immediately on bypass!).
  - **LEDs `[1..16]`:** `D6.DOUT` routes straight through `J5` Pin 8 → `UI J1` Pin 8 → `16× SK6812-EC20` (`4/knob`, capped at `~68%` brightness in firmware for stage clarity and low thermal rise — `~30–34 °C` vs `53 °C` SLA HDT).

---

## 5. Scaling Prototype #1 to Commercial Production

Once Prototype #1 is physically validated, this architecture scales cleanly to **100 – 10,000+ units** with zero mechanical redesign:

1. **Injection-Molded Optical Polycarbonate (`Makrolon LED2245` / `Lexan OQ`, `HDT = 130 °C`, Zero UV Yellowing):** Add `1.0°` mold draft to the exact same collector/halo CAD models in a 2-cavity family aluminum mold (mirror-polished cavity for collectors, VDI-27/30 EDM frosted cavity for halos).
2. **Injection-Molded Chassis & LCD Clamp:** Move `chassis.stl` and `lcd-clamp.stl` to matte-black `UL94V-0` ABS/PC with molded-in brass threaded bosses (eliminating manual heat-set insertion).
3. **Turnkey Single-Stop PCBA:** Consign reels of verified `ESP32-A1S` V2.3 (`ES8388`) modules directly to your contract manufacturer's parts library so `U6` is pick-and-placed on the reflow line, and switch `SW1–SW4` + `J1` to wave/selective solder.
4. **Enclosures & Bulk Consumables:** Transition from Tayda Box Tool to batch CNC-drilled/powder-coated/screen-printed 1590BB lots (all 27 features are CNC-friendly) and bulk packs of `Bivar PLP5-2-750` (`< $0.30` at volume) and 3M `SJ-5012` feet (`SJ5012-0-ND`).

---

## 6. Honest Verification Summary (What Is Proved vs. What Requires Prototype #1)

### What Automated CAD, EDA & Firmware Checks PROVED
- **KiCad Schematics ERC:** **0 Errors, 0 Warnings** on both [`FAB/PCB/main/erc.rpt`](FAB/PCB/main/erc.rpt) (106 components, 91 nets, 388 wires) and [`FAB/PCB/ui/erc.rpt`](FAB/PCB/ui/erc.rpt) (61 components, 39 nets, 205 wires).
- **KiCad Routed PCBs DRC:** **0 Errors, 0 Unconnected Pads, 0 Footprint Errors** on both [`FAB/PCB/main/drc.rpt`](FAB/PCB/main/drc.rpt) (4-layer `JLC04161H-7628`) and [`FAB/PCB/ui/drc.rpt`](FAB/PCB/ui/drc.rpt) (2-layer). Remaining DRC entries are strictly non-blocking `warning`-level silkscreen clearances (including intentional white reflective LED chamber circles on UI), local footprint library-table references, and minor copper-fill/stub warnings.
- **3D Mechanical Fit & Interference (`CLEARANCE.txt`):** **AABB `HITS 0`** and exact **`manifold3d` boolean intersection volume `0.000 mm³` overlap** across all 16 tested solid mesh pairs (`chassis`, `lcd-clamp`, `box-shell`, `lid-shell`, `main-pcb-solid`, `battery-9v`, `footswitch`, `jack-in`, `jack-out`, `dc-jack`, `usb-c`, `esp32-a1s`, `lcd-ph2-socket`, `lcd-ph2-cable`, `act-led-5050`).
- **3D Print Fabrication Meshes:** All production STLs in `FAB/3D/` verified closed/watertight manifold geometry ready for JLC3DP MJF & SLA slicing.
- **Firmware Compilation:** PlatformIO (`pio run -e esp32-a1s`) compiles cleanly with zero errors into flashable `bootloader.bin`, `partitions.bin`, and `firmware.bin` (`~595 KB`) with 8 MB PSRAM, HSPI `TFT_eSPI`, mutex-protected I2C (`ES8388` + `TCA9555`), hardware RMT 17-LED RGB driver, and all 11 DSP pedal models.

### What Software & CAD Verification CANNOT Prove (Verify Physically on Prototype #1!)
- **No Physical Enclosure Fit Test Yet:** Real die-cast Tayda 1590BB shells have casting draft variance, corner boss fillet tolerance, powder-coat thickness variation, and `±0.5 mm` CNC drill tolerance. **Measure your physical shell with calipers** and dry-fit the carrier before final assembly.
- **No Electrical Lab Bring-Up Yet:** Power-rail sequencing, `LMR51430` switching ripple under real 17-LED PWM load, steady-state thermal rise of `U1`/`U2` inside a sealed 1590BB, USB-C `CH340C` auto-reset reliability across your OS/cable, and real 9 V alkaline battery runtime must be measured on the physical prototype.
- **No Listening or Noise-Floor Test Yet:** Real-world guitar pickup noise floor, high-gain hiss/whine audit, `ES8388` input headroom with hot humbuckers (`GAIN 0..4`), `analogBypass()` tone transparency, and zero-pop footswitch/plug switching can only be confirmed with a real guitar and amplifier.
- **No Physical Optical or Ergonomic Test Yet:** Real-world 360° glow uniformity of JLC3DP's oiled collectors + frosted halos, `PLP5-2-750` stage brightness vs. LCD glare, `PEC11R` push-click feel, and shaft trim clearance must be inspected visually and by hand on Prototype #1.

---

## 7. Repository File Map

```text
scentless-apprentice/
├── README.md                          # You are here — complete ordering, build & verification guide
├── CLEARANCE.txt                      # Automated AABB + manifold3d 0.000 mm³ clearance report
├── PACKAGES/                          # Ready-to-upload vendor bundles (01..06) + ORDER_LINKS_CHECKLIST.md
├── BOM/
│   ├── scentless-apprentice-bom.xlsx  # 6-tab master Excel BOM & cost workbook
│   ├── scentless-apprentice-bom.csv   # Unified master CSV BOM (97 lines)
│   ├── other-vendors-cart.md          # Direct-link vendor checkout checklist
│   ├── digikey-upload.csv             # Ready-to-upload Digi-Key BOM (15 SKUs, $29.15)
│   └── mouser-upload.csv              # Ready-to-upload Mouser backup/alt BOM (11 SKUs)
├── CAD/
│   ├── TAYDA_DRILL_AND_UV_GUIDE.md    # Exact copy-paste 27-feature Tayda CNC & UV guide
│   ├── 1590BB-uv-SideA.pdf (+B/C/E)   # Single-page Tayda UV V2 upload PDFs (RDG_WHITE + CMYK)
│   ├── 1590BB-uv-artwork.pdf          # Combined 4-page Tayda UV V2 reference PDF
│   ├── 1590BB-drill.pdf               # 1:1 printable drill template w/ 100 mm calibration bar
│   ├── 1590BB-top.dxf / walls.dxf     # 2D CAD drill drawings for local CNC shops
│   ├── holes.csv                      # Machine-readable drill table (pre-coat & post-coat)
│   ├── layout.json                    # Master mechanical layout coordinate specification
│   └── pcb_mechanical_interface.json  # Locked mechanical <-> PCB interface contract
├── FAB/
│   ├── 3D/                            # JLC3DP STLs (chassis, lcd-clamp, collectors, halos, optics-plate)
│   ├── PCB/
│   │   ├── PINOUT.md                  # Complete connector pinouts, wire harnesses & IC maps
│   │   ├── main/                      # 4-layer Main PCB Gerbers ZIP, JLCPCB BOM/CPL, KiCad files, ERC/DRC
│   │   └── ui/                        # 2-layer Top UI PCB Gerbers ZIP, JLCPCB BOM/CPL, KiCad files, ERC/DRC
│   └── RENDERS/                       # Three.js interactive 3D HTML, 8 Blender Cycles PNGs, .blend, PCB/Sch PNGs
├── firmware/                          # PlatformIO ESP32-A1S (ES8388) dual-core DSP firmware & README
├── docs/                              # Architecture specs (Power/Analog, RGB Optics, Pin Contract, Parts, 1590BB)
└── scripts/                           # Parametric CAD, PCB, schematic, BOM, render & verification generators
```
