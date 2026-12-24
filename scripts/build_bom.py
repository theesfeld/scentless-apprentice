#!/usr/bin/env python3
"""
Scentless Apprentice — Master BOM & Distributor Cart Generator.

Reads locked electrical schematic BOM directly from FAB/PCB/schematics_bom.json
(106 Main PCB + 61 UI PCB = 167 total schematic instances) and combines it with
live-verified off-board, enclosure, 3D-printed, cabling, and hardware specs to
produce:
  1. BOM/scentless-apprentice-bom.csv   (unified master BOM, Sections A-E)
  2. BOM/scentless-apprentice-bom.xlsx  (styled 6-tab workbook w/ live formulas)
  3. BOM/digikey-upload.csv             (Digi-Key BOM Manager / Fast Add CSV)
  4. BOM/mouser-upload.csv              (Mouser BOM Tool / Order Import CSV)

Strict Data Integrity Rules:
  - Every distributor SKU, URL, and unit price is grounded in live-verified
    pages from docs/PARTS_RESEARCH.md (2026-12-23) or live verification on
    2026-12-24.
  - Any item without a live-verified unit price leaves Unit_Price_USD blank
    (never fabricated or estimated).
  - Rows with no verified Digi-Key/Mouser SKU stay in the human BOM and stay
    OUT of that distributor's upload CSV.
"""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
SCH_BOM_PATH = ROOT / "FAB" / "PCB" / "schematics_bom.json"
BOM_DIR = ROOT / "BOM"


def natural_ref_key(ref: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z_]+)(\d+)(.*)$", ref)
    if m:
        return (m.group(1), int(m.group(2)), m.group(3))
    return (ref, 0, "")


CSV_HEADERS = [
    "Section",
    "Item",
    "Designators",
    "Qty_Per_Pedal",
    "Order_Qty",
    "Manufacturer",
    "MPN",
    "Description",
    "Primary_Vendor",
    "Vendor_SKU",
    "Unit_Price_USD",
    "Ext_Price_USD",
    "Price_Date",
    "URL",
    "Notes",
]

# ---------------------------------------------------------------------------
# LCSC Metadata (Manufacturer, Description, JLCPCB Basic/Extended, Live Price)
# Only unit prices explicitly observed on live LCSC pages are populated;
# all other passives leave price = None (blank in CSV/XLSX).
# ---------------------------------------------------------------------------
LCSC_META: dict[str, dict[str, Any]] = {
    "C5219260": {"mfr": "Texas Instruments", "desc": "Sync Buck Converter 4.5-36V 3A FPWM (9V -> 5V)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/dc-dc-converters_texas-instruments-lmr51430xfddcr_C5219260.html"},
    "C15578": {"mfr": "Texas Instruments", "desc": "Low-Dropout Linear Regulator 3.3V 1A (5V -> 3.3V)", "tier": "Extended", "price": 0.4037, "date": "2026-12-24", "url": "https://www.lcsc.com/product-detail/C15578.html"},
    "C7519": {"mfr": "STMicroelectronics", "desc": "USB 2.0 ESD Protection Array (D+/D-/VBUS)", "tier": "Extended", "price": 0.1628, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C7519.html"},
    "C84681": {"mfr": "WCH", "desc": "USB-to-UART Bridge IC (Built-in Clock, DTR/RTS Auto-Flash)", "tier": "Extended", "price": 0.5491, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C84681.html"},
    "C192421": {"mfr": "Texas Instruments", "desc": "Dual Low-Noise Audio Op-Amp (4.5nV/rtHz, R2R, 4.5-36V)", "tier": "Extended", "price": 0.9911, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C192421.html"},
    "C7484": {"mfr": "Texas Instruments", "desc": "Single Bus Buffer / 3.3V->5V RGB Data Level Shifter", "tier": "Extended", "price": 0.1269, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C7484.html"},
    "C465732": {"mfr": "Texas Instruments", "desc": "16-Bit I2C GPIO Expander (Addr 0x20, /INT, Internal Pull-Ups)", "tier": "Extended", "price": 0.7396, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C465732.html"},
    "C52941391": {"mfr": "Worldsemi", "desc": "Addressable RGB LED 5050 (Activated Indicator LED [0])", "tier": "Extended", "price": 0.0948, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C52941391.html"},
    "C2909058": {"mfr": "OPSCO Optoelectronics", "desc": "Addressable RGB LED 2020 (4x/Encoder Halo Ring, LEDs [1..16])", "tier": "Extended", "price": 0.1114, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C2909058.html"},
    "C165948": {"mfr": "Korean Hroparts Elec", "desc": "USB Type-C 16-Pin SMD Right-Angle Receptacle (Programming/Debug)", "tier": "Extended", "price": 0.1737, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C165948.html"},
    "C265121": {"mfr": "JST", "desc": "JST-PH 8-Pin 2.0mm SMD Right-Angle Header (LCD J4 & UI Bus J5)", "tier": "Extended", "price": 0.4270, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C265121.html"},
    "C295747": {"mfr": "JST", "desc": "JST-PH 2-Pin 2.0mm SMD Right-Angle Header (Footswitch J6)", "tier": "Extended", "price": 0.2055, "date": "2026-12-24", "url": "https://www.lcsc.com/product-detail/C295747.html"},
    "C157991": {"mfr": "JST", "desc": "JST-XH 5-Pin 2.5mm Vertical TH Header (9V DC & Battery J1)", "tier": "Extended", "price": 0.0906, "date": "2026-12-24", "url": "https://www.lcsc.com/product-detail/C157991.html"},
    "C144394": {"mfr": "JST", "desc": "JST-XH 3-Pin 2.5mm Vertical TH Header (Input TRS Jack J3)", "tier": "Extended", "price": 0.0484, "date": "2026-12-24", "url": "https://www.lcsc.com/product-detail/C144394.html"},
    "C158012": {"mfr": "JST", "desc": "JST-XH 2-Pin 2.5mm Vertical TH Header (Output TS Jack J7)", "tier": "Extended", "price": 0.0380, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C158012.html"},
    "C15127": {"mfr": "Alpha & Omega Semiconductor", "desc": "P-Channel MOSFET -30V -4A (Reverse Polarity & LCD BL Switch)", "tier": "Basic", "price": 0.0795, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C15127.html"},
    "C20526": {"mfr": "JSCJ", "desc": "NPN Transistor 40V 200mA (ESP32 Auto-Flash & LCD BL Driver)", "tier": "Basic", "price": 0.0104, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C20526.html"},
    "C8678": {"mfr": "MDD", "desc": "Schottky Barrier Diode 40V 3A (5V Power-OR / USB Isolation)", "tier": "Basic", "price": 0.0347, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C8678.html"},
    "C556185": {"mfr": "Littelfuse / BrightKing", "desc": "Bidirectional TVS Diode 12V 600W (9V Input Surge Protection)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C556185.html"},
    "C2103": {"mfr": "JSCJ / Panjit", "desc": "Zener Diode 10V 500mW (Q1 Reverse-Polarity Gate Clamp)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C2103.html"},
    "C37704": {"mfr": "JSCJ / Nexperia", "desc": "Dual Series Schottky Clamp Diode 30V (Audio Input ESD Clamp)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C37704.html"},
    "C78695": {"mfr": "Bourns", "desc": "PPTC Resettable Fuse 1.5A Hold / 24V (9V Input Protection)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C78695.html"},
    "C79272": {"mfr": "Sunlord", "desc": "Shielded SMD Power Inductor 10uH 3A (5V Buck L1)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C79272.html"},
    "C79382": {"mfr": "Murata Electronics", "desc": "Ferrite Bead 120R@100MHz 3A 0805 (5V Rail Filter)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C79382.html"},
    "C2661836": {"mfr": "Murata Electronics", "desc": "Ferrite Bead 600R@100MHz 1.5A 0805 (Analog/Codec Isolation)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C2661836.html"},
    # Capacitors
    "C2918361": {"mfr": "Lelon / AISHI", "desc": "SMD Electrolytic Cap 220uF 25V (9V Input Bulk)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C2918361.html"},
    "C4747954": {"mfr": "Lelon / AISHI", "desc": "SMD Electrolytic Cap 470uF 10V (5V Rail Bulk)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C4747954.html"},
    "C72515": {"mfr": "Lelon / AISHI", "desc": "SMD Electrolytic Cap 47uF 16V (5V Decoupling Bulk)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C72515.html"},
    "C72503": {"mfr": "Lelon / AISHI", "desc": "SMD Electrolytic Cap 22uF 25V (Audio Output Coupling)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C72503.html"},
    "C970655": {"mfr": "Lelon / AISHI", "desc": "SMD Electrolytic Cap 10uF 25V (Audio VREF Bypass)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C970655.html"},
    "C970600": {"mfr": "Lelon / AISHI", "desc": "SMD Electrolytic Cap 4.7uF 25V (Audio Coupling)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C970600.html"},
    "C602037": {"mfr": "Samsung Electro-Mechanics", "desc": "MLCC Cap 22uF 25V X5R 0805 (Buck Output / 3.3V Bulk)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C602037.html"},
    "C15850": {"mfr": "Samsung Electro-Mechanics", "desc": "MLCC Cap 10uF 25V X5R 0805 (Rail & Codec Decoupling)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C15850.html"},
    "C15849": {"mfr": "Samsung Electro-Mechanics", "desc": "MLCC Cap 1uF 16V X5R 0603 (Audio/Ref Decoupling)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C15849.html"},
    "C14663": {"mfr": "YAGEO", "desc": "MLCC Cap 100nF 50V X7R 0603 (IC & LED Decoupling)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C14663.html"},
    "C17249425": {"mfr": "Murata Electronics", "desc": "MLCC Cap 100nF 50V C0G/NP0 1206 (Low-Distortion Guitar Input)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C17249425.html"},
    "C1589": {"mfr": "Samsung Electro-Mechanics", "desc": "MLCC Cap 10nF 50V X7R 0603 (Encoder Hardware RC Debounce)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C1589.html"},
    "C393026": {"mfr": "TDK", "desc": "MLCC Cap 4.7nF 50V C0G/NP0 0603 (Audio Anti-Aliasing LPF)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C393026.html"},
    "C27694": {"mfr": "Samsung Electro-Mechanics", "desc": "MLCC Cap 470pF 50V C0G/NP0 0603 (RF Input Filter)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C27694.html"},
    "C14858": {"mfr": "Samsung Electro-Mechanics", "desc": "MLCC Cap 100pF 50V C0G/NP0 0603 (Op-Amp Compensation)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C14858.html"},
    "C1671": {"mfr": "Samsung Electro-Mechanics", "desc": "MLCC Cap 47pF 50V C0G/NP0 0603 (Buck Feedforward CFF)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C1671.html"},
    # Resistors
    "C25804": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 10k Ohm 1% 0603", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C25804.html"},
    "C25803": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 100k Ohm 1% 0603", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C25803.html"},
    "C23162": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 4.7k Ohm 1% 0603 (I2C Pull-Ups)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C23162.html"},
    "C23186": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 5.1k Ohm 1% 0603 (USB-C CC1/CC2 Pull-Downs)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C23186.html"},
    "C4190": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 2.2k Ohm 1% 0603", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C4190.html"},
    "C21190": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 1k Ohm 1% 0603 (MCLK Iso & Footswitch)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C21190.html"},
    "C23179": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 470 Ohm 1% 0603", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C23179.html"},
    "C23138": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 330 Ohm 1% 0603 (RGB Bus Series Termination)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C23138.html"},
    "C22962": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 220 Ohm 1% 0603 (UART Series Dampening)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C22962.html"},
    "C17901": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 100 Ohm 1% 1206 (Analog 9V RC Filter)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C17901.html"},
    "C25962": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 24.9k Ohm 1% 0603 (5V Buck FB Bottom)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C25962.html"},
    "C23109": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 78.7k Ohm 1% 0603 (5V Buck FB Top)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C23109.html"},
    "C5850378": {"mfr": "RALEC", "desc": "Thick Film Resistor 1.1M Ohm 1% 0603 (1M Guitar Input Bias)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C5850378.html"},
    "C7250": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 10M Ohm 1% 0603 (Anti-Pop Pulldown)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C7250.html"},
}


def build_section_a_enclosure() -> list[dict[str, Any]]:
    sec = "A. Enclosure & CNC/UV Services (Tayda)"
    return [
        {
            "Section": sec,
            "Item": "1590BB Enclosure (Matte Black Sand)",
            "Designators": "ENC_BOX",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Tayda Electronics",
            "MPN": "A-5880",
            "Description": "1590BB Die-Cast Aluminum Enclosure — Matte Black Sand Texture (119.5x94x34mm, incl. lid & 4x 6-32 screws)",
            "Primary_Vendor": "Tayda Electronics",
            "Vendor_SKU": "A-5880",
            "Unit_Price_USD": 8.99,
            "Price_Date": "2026-12-23",
            "URL": "https://www.taydaelectronics.com/matte-black-sand-texture-1590bb-style-aluminum-diecast-enclosure.html",
            "Notes": "Order via Tayda Box Tool Dashboard (https://drill.taydakits.com/dashboard). Note: A-5164 is bare unfinished 1590BB; A-5880 is Matte Black Sand Texture. Alt un-drilled: Hammond 1590BBBK (Mouser 546-1590BB-BK, $16.71).",
        },
        {
            "Section": sec,
            "Item": "Tayda 1590BB CNC Drilling Service",
            "Designators": "ENC_DRILL",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Tayda Electronics",
            "MPN": "A-5164-CST-DR1",
            "Description": "Custom CNC Drilling Service for 1590BB (27 features: 25 round holes + LCD rect W1 + USB-C oval W_USB)",
            "Primary_Vendor": "Tayda Electronics",
            "Vendor_SKU": "A-5164-CST-DR1",
            "Unit_Price_USD": 4.50,
            "Price_Date": "2026-12-23",
            "URL": "https://www.taydaelectronics.com/1590bb-custom-drill-enclosure-service.html",
            "Notes": "Base drill $4.50 (+~$3 cutout milling surcharge for W1 & W_USB). Coords in PACKAGES/03-Tayda-Enclosure-CNC-UV/TAYDA_DRILL_AND_UV_GUIDE.md. WARNING: Do NOT order A-5849 (Lawn Green 1590B)!",
        },
        {
            "Section": sec,
            "Item": "Tayda 1590BB Face UV Printing Service",
            "Designators": "ENC_UV",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Tayda Electronics",
            "MPN": "A-5164-CST-UV1",
            "Description": "Custom UV Printing Service — Side A Top Face (90x115.5mm; RDG_WHITE underbase + CMYK)",
            "Primary_Vendor": "Tayda Electronics",
            "Vendor_SKU": "A-5164-CST-UV1",
            "Unit_Price_USD": 4.99,
            "Price_Date": "2026-12-23",
            "URL": "https://www.taydaelectronics.com/1590bb-uv-printing-service.html",
            "Notes": "Upload single-page PACKAGES/03-Tayda-Enclosure-CNC-UV/1590BB-uv-SideA.pdf in Box Tool Dashboard (optional Side B/C/E single-page PDFs also included). WARNING: Do NOT order A-5865 (125B Dark Gray)!",
        },
        {
            "Section": sec,
            "Item": "Spare #6-32 x 1/2\" Black Cover Screws (Optional)",
            "Designators": "SCR_LID_SPARE",
            "Qty_Per_Pedal": 4,
            "Order_Qty": 4,
            "Manufacturer": "Hammond Manufacturing",
            "MPN": "1590WMS100BK-EA",
            "Description": "Spare #6-32 x 1/2\" Phillips Flat-Head Black Stainless Cover Screws w/ O-Ring (sold each)",
            "Primary_Vendor": "Mouser",
            "Vendor_SKU": "546-1590WMS100BK-EA",
            "Unit_Price_USD": 0.63,
            "Price_Date": "2026-12-24",
            "URL": "https://www.mouser.com/en/ProductDetail/Hammond-Manufacturing/1590WMS100BK-EA?qs=sGAEpiMZZMug9GoBKXZ755hPkQV4%252BCR7Iq8mRp2xs4m17BYQbRjuiA%3D%3D",
            "Notes": "Optional spare/upgrade (Tayda A-5164 already includes 4 lid screws). 100-pack alt: DigiKey HM3730-ND ($35.43) / Mouser 546-1590MS100BK.",
        },
    ]


def build_section_b_3d() -> list[dict[str, Any]]:
    sec = "B. 3D-Printed Brackets & Clear SLA RGB Optics (JLCPCB 3D)"
    return [
        {
            "Section": sec,
            "Item": "Drop-In Anti-Rattle Carrier Chassis",
            "Designators": "MECH_CHASSIS",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JLC3DP (Custom)",
            "MPN": "chassis.stl",
            "Description": "PA12-HP Nylon MJF Dyed Black — 4x light baffles, Waveshare 18366 cradle, LED chimney, 9V cradle, 5x PCB standoffs",
            "Primary_Vendor": "JLCPCB 3D (JLC3DP)",
            "Vendor_SKU": "FAB/3D/chassis.stl",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlc3dp.com/",
            "Notes": "Combine with JLCPCB PCBA shipment. 100% opaque PA12-HP Dyed Black (or Black PETG FDM). Accepts 9x CNC Kitchen M2.5x4 heat-set inserts.",
        },
        {
            "Section": sec,
            "Item": "Rear LCD Retention Clamp Plate",
            "Designators": "MECH_LCD_CLAMP",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JLC3DP (Custom)",
            "MPN": "lcd-clamp.stl",
            "Description": "PA12-HP Nylon MJF Dyed Black — 2.2mm rear clamp securing Waveshare 18366 via 4x M2.5x6 screws",
            "Primary_Vendor": "JLCPCB 3D (JLC3DP)",
            "Vendor_SKU": "FAB/3D/lcd-clamp.stl",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlc3dp.com/",
            "Notes": "Order in PA12-HP Dyed Black alongside chassis.stl (live JLC3DP quote at upload).",
        },
        {
            "Section": sec,
            "Item": "Main Encoder RGB Light Collector (Glossy)",
            "Designators": "OPT_COL_MAIN",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JLC3DP (Custom)",
            "MPN": "rgb-collector-main.stl",
            "Description": "8001 Transparent Resin SLA (Sanded + Clear Oil Spray) — 4-leg high-TIR internal light collector for ENC0",
            "Primary_Vendor": "JLCPCB 3D (JLC3DP)",
            "Vendor_SKU": "FAB/3D/rgb-collector-main.stl",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlc3dp.com/",
            "Notes": "FINISH CRITICAL: Sanded + Clear Oil Spray for clear TIR piping. (Combined 1-plate proto alt: FAB/3D/rgb-optics-plate.stl).",
        },
        {
            "Section": sec,
            "Item": "Param Encoder RGB Light Collectors (Glossy)",
            "Designators": "OPT_COL_P1..P3",
            "Qty_Per_Pedal": 3,
            "Order_Qty": 3,
            "Manufacturer": "JLC3DP (Custom)",
            "MPN": "rgb-collector-param.stl",
            "Description": "8001 Transparent Resin SLA (Sanded + Clear Oil Spray) — 4-leg high-TIR internal light collectors for ENC1-3",
            "Primary_Vendor": "JLCPCB 3D (JLC3DP)",
            "Vendor_SKU": "FAB/3D/rgb-collector-param.stl",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlc3dp.com/",
            "Notes": "FINISH CRITICAL: Sanded + Clear Oil Spray for clear TIR piping.",
        },
        {
            "Section": sec,
            "Item": "Main Encoder 360° RGB Halo Ring (Matte Frost)",
            "Designators": "OPT_HALO_MAIN",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JLC3DP (Custom)",
            "MPN": "rgb-halo-main.stl",
            "Description": "8001 Transparent Resin SLA (Sanded Matte ONLY — NO Clear Oil!) — Ø25mm top V-prism diffuser halo for ENC0",
            "Primary_Vendor": "JLCPCB 3D (JLC3DP)",
            "Vendor_SKU": "FAB/3D/rgb-halo-main.stl",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlc3dp.com/",
            "Notes": "FINISH CRITICAL: Order Matte/Sanded ONLY — NO Clear Oil Spray! Frosted matte surface gives seamless 360° diffuse glow.",
        },
        {
            "Section": sec,
            "Item": "Param Encoder 360° RGB Halo Rings (Matte Frost)",
            "Designators": "OPT_HALO_P1..P3",
            "Qty_Per_Pedal": 3,
            "Order_Qty": 3,
            "Manufacturer": "JLC3DP (Custom)",
            "MPN": "rgb-halo-param.stl",
            "Description": "8001 Transparent Resin SLA (Sanded Matte ONLY — NO Clear Oil!) — Ø18mm top V-prism diffuser halos for ENC1-3",
            "Primary_Vendor": "JLCPCB 3D (JLC3DP)",
            "Vendor_SKU": "FAB/3D/rgb-halo-param.stl",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlc3dp.com/",
            "Notes": "FINISH CRITICAL: Order Matte/Sanded ONLY — NO Clear Oil Spray! Prototype 1-plate shortcut: FAB/3D/rgb-optics-plate.stl.",
        },
    ]


def build_pcb_sections(sch_bom: dict[str, list[dict[str, Any]]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate Section C (Main PCB JLCPCB PCBA) and Section D (UI PCB JLCPCB PCBA)."""
    sec_c = "C. Pre-Populated Main PCB (4-Layer JLCPCB PCBA)"
    sec_d = "D. Pre-Populated Top UI PCB (2-Layer JLCPCB PCBA)"

    main_rows: list[dict[str, Any]] = [
        {
            "Section": sec_c,
            "Item": "Main PCB Fabrication + Top SMT Assembly",
            "Designators": "PCB_MAIN",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 5,
            "Manufacturer": "JLCPCB",
            "MPN": "scentless-apprentice-main",
            "Description": "4-Layer FR4 (JLC04161H-7628), 1.6mm, ENIG, Matte Black, 81.0x82.5mm w/ 9V battery cutout (5-board fab MOQ / 2-board Top PCBA min)",
            "Primary_Vendor": "JLCPCB",
            "Vendor_SKU": "FAB/PCB/main",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlcpcb.com/",
            "Notes": "Upload scentless-apprentice-main-gerbers.zip + pcba/JLCPCB_BOM_main.csv + pcba/JLCPCB_CPL_main.csv (Top-side PCBA). U6 (ESP32-A1S V2.3) is DNP and hand-reflowed after receipt.",
        }
    ]
    ui_rows: list[dict[str, Any]] = [
        {
            "Section": sec_d,
            "Item": "UI PCB Fabrication + Both-Sides SMT Assembly",
            "Designators": "PCB_UI",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 5,
            "Manufacturer": "JLCPCB",
            "MPN": "scentless-apprentice-ui",
            "Description": "2-Layer FR4, 1.6mm, Matte Black w/ White Silkscreen, 82.0x24.0mm (5-board fab MOQ / 2-board Both-Sides PCBA min)",
            "Primary_Vendor": "JLCPCB",
            "Vendor_SKU": "FAB/PCB/ui",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlcpcb.com/",
            "Notes": "Upload scentless-apprentice-ui-gerbers.zip + pcba/JLCPCB_BOM_ui.csv + pcba/JLCPCB_CPL_ui.csv (Both-Sides PCBA: 54 Top + 2 Bottom U1/C1). Hand-solder SW1-SW4 (F.Cu) & J1 B8B-PH-K-S (B.Cu facing down) after receipt.",
        }
    ]

    for board_key, section_name, target in (("main", sec_c, main_rows), ("ui", sec_d, ui_rows)):
        groups: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
        for item in sch_bom[board_key]:
            if item.get("dnp"):
                continue
            groups[(item["lcsc"], item["mpn"], item["footprint"])].append(item)

        for (lcsc, mpn, fp), items in sorted(
            groups.items(), key=lambda kv: natural_ref_key(sorted((i["ref"] for i in kv[1]), key=natural_ref_key)[0])
        ):
            refs = sorted((i["ref"] for i in items), key=natural_ref_key)
            vals = sorted(set(i["value"] for i in items))
            meta = LCSC_META[lcsc]
            qty = len(refs)
            tier = meta["tier"]
            target.append(
                {
                    "Section": section_name,
                    "Item": " / ".join(vals),
                    "Designators": ", ".join(refs),
                    "Qty_Per_Pedal": qty,
                    "Order_Qty": qty * 2,  # 2-board JLCPCB PCBA minimum
                    "Manufacturer": meta["mfr"],
                    "MPN": mpn,
                    "Description": f"{meta['desc']} [{fp.split(':')[-1]}]",
                    "Primary_Vendor": "JLCPCB / LCSC",
                    "Vendor_SKU": lcsc,
                    "Unit_Price_USD": meta["price"],
                    "Price_Date": meta["date"],
                    "URL": meta["url"],
                    "Notes": (
                        "JLCPCB SMT Basic ($0 feeder fee). Order_Qty reflects 2-board PCBA min."
                        if tier == "Basic"
                        else "JLCPCB SMT Extended ($3.00 setup fee/batch). Order_Qty reflects 2-board PCBA min."
                    ),
                }
            )
    return main_rows, ui_rows


def build_section_e_offboard() -> list[dict[str, Any]]:
    sec = "E. Off-Board Hardware & External Modules (User Installs)"
    return [
        {
            "Section": sec,
            "Item": "ESP32-A1S Audio Module (V2.3 — ES8388 Codec)",
            "Designators": "U6 (Main DNP)",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 2,
            "Manufacturer": "Ai-Thinker",
            "MPN": "ESP32-A1S-V2.3-ES8388",
            "Description": "ESP32-A1S SMD-38 Castellated Audio Module with ES8388 Codec (31.5x19.0x3.1mm, 4MB Flash + 8MB PSRAM)",
            "Primary_Vendor": "AliExpress / TinyTronics",
            "Vendor_SKU": "ESP32-A1S V2.3 (ES8388)",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://www.aliexpress.com/item/1005001593671860.html",
            "Notes": "CRITICAL: LCSC C277945 is OUT OF STOCK. Confirm vendor ships ES8388 (V2.3), NEVER AC101 (V1.3)! Street ~$10-$15; order 2 (1 + 1 spare). Hand/hot-air reflow onto Main U6.",
        },
        {
            "Section": sec,
            "Item": "2.4\" SPI ILI9341 TFT LCD Module (w/ PH2.0 Cable)",
            "Designators": "LCD1",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Waveshare",
            "MPN": "18366",
            "Description": "Waveshare 2.4inch LCD Display Module, 240x320 RGB, 4-Wire SPI (ILI9341), 70.5x43.3mm, incl. 8-pin PH2.0 cable",
            "Primary_Vendor": "Waveshare",
            "Vendor_SKU": "18366",
            "Unit_Price_USD": 10.99,
            "Price_Date": "2026-12-24",
            "URL": "https://www.waveshare.com/2.4inch-lcd-module.htm",
            "Notes": "Included 8-pin PH2.0 cable plugs directly into Main PCB J4 (S8B-PH-SM4-TB). Mounts in chassis.stl cradle behind lcd-clamp.stl.",
        },
        {
            "Section": sec,
            "Item": "Main Rotary Encoder (Clicky 24-Detent + Push SW)",
            "Designators": "SW1 (UI DNP)",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Bourns Inc.",
            "MPN": "PEC11R-4220F-S0024",
            "Description": "Rotary Encoder 24 Detents / 24 PPR w/ SPST-NO Push Switch, 20mm D-flat 6mm shaft, LB=7.0mm M7 bushing",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "PEC11R-4220F-S0024-ND",
            "Unit_Price_USD": 2.69,
            "Price_Date": "2026-12-23",
            "URL": "https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4220F-S0024/4499660",
            "Notes": "Mouser alt: 652-PEC11R-4220F-S24. Hand-solder onto UI PCB F.Cu (SW1). LB=7.0mm clears 2.4mm lid + halo ring.",
        },
        {
            "Section": sec,
            "Item": "Param Rotary Encoders (Smooth 0-Detent + Push SW)",
            "Designators": "SW2, SW3, SW4 (UI DNP)",
            "Qty_Per_Pedal": 3,
            "Order_Qty": 3,
            "Manufacturer": "Bourns Inc.",
            "MPN": "PEC11R-4020F-S0024",
            "Description": "Rotary Encoder 0 Detents (Smooth) / 24 PPR w/ SPST-NO Push Switch, 20mm D-flat 6mm shaft, LB=7.0mm M7 bushing",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "PEC11R-4020F-S0024-ND",
            "Unit_Price_USD": 2.64,
            "Price_Date": "2026-12-23",
            "URL": "https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4020F-S0024/4499667",
            "Notes": "Mouser alt: 652-PEC11R-4020F-S24 ($2.28 live 2026-12-24). Hand-solder onto UI PCB F.Cu (SW2-SW4).",
        },
        {
            "Section": sec,
            "Item": "Main Knob — \"The Void\" 20mm Matte Black Aluminum",
            "Designators": "KNOB_MAIN",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Love My Switches",
            "MPN": "The Void (20mm Matte Black)",
            "Description": "Solid Machined Sandblasted Matte Black Aluminum Knob, 20.0mm OD x 12.5mm H, 1/4\" smooth bore, NO indicator",
            "Primary_Vendor": "Love My Switches",
            "Vendor_SKU": "The Void 20mm Matte Black",
            "Unit_Price_USD": 2.65,
            "Price_Date": "2026-12-23",
            "URL": "https://lovemyswitches.com/no-indicator-aluminum-knob-the-void-1-4-smooth-shaft-20mm/",
            "Notes": "Indicator-less for endless 360° MAIN encoder; pairs with Ø25mm RGB halo.",
        },
        {
            "Section": sec,
            "Item": "Param Knobs — \"The Pantherkill\" 15mm Matte Black",
            "Designators": "KNOB_P1, KNOB_P2, KNOB_P3",
            "Qty_Per_Pedal": 3,
            "Order_Qty": 3,
            "Manufacturer": "Love My Switches",
            "MPN": "The Pantherkill (15mm Matte Black)",
            "Description": "Solid Machined Sandblasted Matte Black Aluminum Knob, 14.9mm OD x 12.7mm H, 1/4\" smooth bore",
            "Primary_Vendor": "Love My Switches",
            "Vendor_SKU": "The Pantherkill 15mm Matte Black",
            "Unit_Price_USD": 2.35,
            "Price_Date": "2026-12-23",
            "URL": "https://lovemyswitches.com/sandblasted-black-aluminum-knob-the-pantherkill-1-4-smooth-shaft-15mm-od/",
            "Notes": "Matches sandblasted matte black finish of 'The Void'; pairs with Ø18mm RGB halos.",
        },
        {
            "Section": sec,
            "Item": "Brass Shaft Adapter Sleeves (6.0mm -> 1/4\")",
            "Designators": "SLV1..SLV4",
            "Qty_Per_Pedal": 4,
            "Order_Qty": 4,
            "Manufacturer": "Love My Switches",
            "MPN": "6.0mm-to-1/4in Brass Sleeve",
            "Description": "Split Brass Potentiometer Adapter Sleeve (6.0mm ID to 6.35mm / 1/4\" OD)",
            "Primary_Vendor": "Love My Switches",
            "Vendor_SKU": "6.0mm to 1/4in Brass Sleeve",
            "Unit_Price_USD": 0.54,
            "Price_Date": "2026-12-23",
            "URL": "https://lovemyswitches.com/potentiometer-adapter-sleeve-6-0mm-knurled-shaft-to-1-4-shaft-adapter/",
            "Notes": "MANDATORY for wobble-free concentric mounting of 1/4\" LMS knobs on 6.0mm Bourns PEC11R shafts.",
        },
        {
            "Section": sec,
            "Item": "Activated LED Rigid Light Pipe (19.05mm / 0.750\")",
            "Designators": "LP1",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Bivar Inc.",
            "MPN": "PLP5-2-750",
            "Description": "Clear Rigid Polycarbonate Press-Fit Panel Light Pipe, 5mm Round Lens, 0.750\" (19.05mm) Length, Ø4.0mm Hole",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "492-1308-ND",
            "Unit_Price_USD": 1.33,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/bivar-inc/PLP5-2-750/2407218",
            "Notes": "UPDATED from PLP5-2-500 per CAD #17! Reaches Y=0.00 to -19.05mm (0.88mm above Main PCB D6 WS2812B-B-V6). Mouser alt: 749-PLP5-2-750.",
        },
        {
            "Section": sec,
            "Item": "Momentary Soft-Touch Footswitch (Pro Primary)",
            "Designators": "FS1",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Lehle",
            "MPN": "SWITCH BTN (Order 3000)",
            "Description": "Silent Momentary SPST-NO Footswitch w/ Wire Leads, 1M Cycles, 1000N, M12x0.75 (Ø12.5mm Hole H1)",
            "Primary_Vendor": "Thomann US / Amplified Parts",
            "Vendor_SKU": "3000 (EAN 4260142210408)",
            "Unit_Price_USD": 13.40,
            "Price_Date": "2026-12-23",
            "URL": "https://www.thomannmusic.com/lehle_switch_btn.htm",
            "Notes": "Budget drop-in alt ($2.70, exact same Ø12.5mm hole): Love My Switches SPST Momentary Soft-Touch NO (https://lovemyswitches.com/spst-momentary-foot-switch-normally-open-soft-touch/) or Pro-Grade $3.50 (https://lovemyswitches.com/pro-grade-spst-momentary-foot-switch-normally-open-soft-touch-solder-lug/).",
        },
        {
            "Section": sec,
            "Item": "1/4\" Stereo TRS Input Jack (Compact)",
            "Designators": "J_IN",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Lumberg",
            "MPN": "KLB 3",
            "Description": "1/4\" (6.35mm) Stereo TRS Panel Jack, Compact 29.5mm Insulated Frame (Ø9.6mm Hole, Side E)",
            "Primary_Vendor": "Love My Switches",
            "Vendor_SKU": "KLB 3",
            "Unit_Price_USD": 2.05,
            "Price_Date": "2026-12-23",
            "URL": "https://lovemyswitches.com/1-4-stereo-jack-lumberg-klb-3/",
            "Notes": "Ring switches 9V Battery GND (BAT-). Alts: DigiKey 5405-KLB3-ND ($3.02), Switchcraft 12B (DK SC1094-ND / Mouser 502-12B $4.80).",
        },
        {
            "Section": sec,
            "Item": "1/4\" Mono TS Output Jack (Compact)",
            "Designators": "J_OUT",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Lumberg",
            "MPN": "KLBM 3",
            "Description": "1/4\" (6.35mm) Mono TS Panel Jack, Compact 29.5mm Insulated Frame (Ø9.6mm Hole, Side C)",
            "Primary_Vendor": "Love My Switches",
            "Vendor_SKU": "KLBM 3",
            "Unit_Price_USD": 2.22,
            "Price_Date": "2026-12-23",
            "URL": "https://lovemyswitches.com/1-4-mono-jack-lumberg-klbm-3/",
            "Notes": "Alts: DigiKey 5405-KLBM3-ND ($2.74), Switchcraft 11 (DK SC1085-ND / Mouser 502-11 $4.10).",
        },
        {
            "Section": sec,
            "Item": "Isolated Switched 9V DC Barrel Jack (2.1mm)",
            "Designators": "J_DC",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Lumberg",
            "MPN": "NEB/J 21 C",
            "Description": "Isolated Nylon 2.1x5.5mm Switched DC Jack (Boss Center-Neg, Auto Battery Disconnect Shunt, Ø12.7mm Hole Side B)",
            "Primary_Vendor": "Love My Switches",
            "Vendor_SKU": "NEB/J 21 C",
            "Unit_Price_USD": 1.49,
            "Price_Date": "2026-12-23",
            "URL": "https://lovemyswitches.com/lumberg-switched-dc-power-jack-2-1mm/",
            "Notes": "Isolated body prevents +9V sleeve shorting to enclosure! DigiKey alt: Cliff FC681473 (4654-FC681473-ND, $2.72).",
        },
        {
            "Section": sec,
            "Item": "9V Battery Snap Connector (6\" Leads)",
            "Designators": "BAT_SNAP",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Keystone Electronics",
            "MPN": "233",
            "Description": "9V Battery Snap Strap, I-Style Vinyl Insulated w/ 6\" (152mm) Red/Black Leads",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "36-233-ND",
            "Unit_Price_USD": 0.69,
            "Price_Date": "2026-12-23",
            "URL": "https://www.digikey.com/en/products/detail/keystone-electronics/233/68726",
            "Notes": "Mouser alt: 534-233 (or 534-233-M $1.04). Black wire (BAT-) wires ONLY to J_IN TRS Ring via J1/J3!",
        },
        {
            "Section": sec,
            "Item": "9V Alkaline Battery (IEC 6LR61)",
            "Designators": "BAT1",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Energizer Battery Company",
            "MPN": "EN22",
            "Description": "Energizer Industrial 9V Alkaline Primary Battery (48.5 x 26.5 x 17.5 mm)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "N145-ND",
            "Unit_Price_USD": 3.53,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/energizer-battery-company/EN22/704825",
            "Notes": "Drops into open-bottom transverse chassis cradle (accessible on lid removal). Optional if sourced locally.",
        },
        {
            "Section": sec,
            "Item": "Rubber Bumper Feet (Ø12.7mm Black, MOQ 1)",
            "Designators": "FEET1..FEET4",
            "Qty_Per_Pedal": 4,
            "Order_Qty": 4,
            "Manufacturer": "Essentra Components",
            "MPN": "RBS-1BK",
            "Description": "Self-Adhesive Black Polyurethane Tapered Cylindrical Bumper Foot, Ø0.500\" (12.70mm), MOQ 1",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "RP968-ND",
            "Unit_Price_USD": 0.23,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/essentra-components/RBS-1BK/1539581",
            "Notes": "Low-MOQ (1 pc) drop-in match to 3M SJ-5012. Multi-pedal alt: 3M SJ-5012 (BLACK), DigiKey SJ5012-0-ND (MOQ 56 = $7.67 / $0.137 ea).",
        },
        {
            "Section": sec,
            "Item": "Brass Heat-Set Inserts M2.5 x 4.0mm Short",
            "Designators": "INS1..INS9",
            "Qty_Per_Pedal": 9,
            "Order_Qty": 100,
            "Manufacturer": "CNC Kitchen",
            "MPN": "TC-M2,5x4",
            "Description": "Lead-Free Double-Knurled Brass Heat-Set Inserts M2.5 x 4.0mm (100-pack; uses 5x Main PCB + 4x LCD Clamp = 9/pedal)",
            "Primary_Vendor": "Printed Solid",
            "Vendor_SKU": "TC-M2,5x4 (100-Pack)",
            "Unit_Price_USD": 0.1299,
            "Price_Date": "2026-12-23",
            "URL": "https://www.printedsolid.com/products/cnc-kitchen-threaded-insert?variant=40670885675093",
            "Notes": "100-pack MOQ = $12.99 upfront ($1.17 amortized/pedal). Matches exact 9 Ø3.6mm pilot holes in FAB/3D/chassis.stl.",
        },
        {
            "Section": sec,
            "Item": "Machine Screws M2.5 x 6mm Pan Head Steel",
            "Designators": "SCR_M25_1..10",
            "Qty_Per_Pedal": 9,
            "Order_Qty": 10,
            "Manufacturer": "Keystone Electronics",
            "MPN": "29301",
            "Description": "M2.5 x 0.45 Pan Head Machine Screw, 6.0mm Length Below Head, Ø4.8mm Head, Zinc-Plated Steel (5x Main + 4x LCD + 1 spare)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "36-29301-ND",
            "Unit_Price_USD": 0.232,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/keystone-electronics/29301/1532984",
            "Notes": "DigiKey qty-10 price = $0.232/ea ($2.32/10; qty 1 = $0.31). 6mm is exact for BOTH Main PCB (1.6+4mm) & lcd-clamp.stl (2.2+4mm) — DO NOT use 12mm screws (bottoms out on ceiling!). SS alt: McMaster 92005A066.",
        },
        {
            "Section": sec,
            "Item": "1.0mm Adhesive EPDM Anti-Rattle Foam Strip",
            "Designators": "FOAM_EPDM",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Generic",
            "MPN": "1mm Adhesive EPDM Foam Strip",
            "Description": "1.0mm Thick x 15-25mm Wide Self-Adhesive Closed-Cell Black EPDM Foam Strip (Lid Pads, 9V Pad & LCD Cushion)",
            "Primary_Vendor": "Walmart / Hardware",
            "Vendor_SKU": "1mm EPDM Foam Tape",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://www.walmart.com/ip/Uxcell-15mm-Width-1mm-Thick-Black-Single-Sided-Adhesive-Foam-Seal-Tape-2-Meter-Long-2Pcs/191843235",
            "Notes": "Fills exact 1.00mm gap between chassis bottom compression rails / 9V battery (Y=-31.0mm) and bottom lid (Y=-32.0mm).",
        },
        {
            "Section": sec,
            "Item": "JST-PH 8-Pin Vertical Header (UI PCB J1 B.Cu)",
            "Designators": "J1 (UI DNP)",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "B8B-PH-K-S(LF)(SN)",
            "Description": "JST-PH 8-Pos 2.00mm Vertical Through-Hole Male Header (Hand-Soldered on UI PCB Bottom Side B.Cu)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "455-1710-ND",
            "Unit_Price_USD": 0.35,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/B8B-PH-K-S/926617",
            "Notes": "CRITICAL: Solder on BOTTOM side (B.Cu) of UI PCB pointing downward to mate straight 1:1 with Main PCB J5!",
        },
        {
            "Section": sec,
            "Item": "JST-PH 8-Pin Cable Housings (Main J5 <-> UI J1)",
            "Designators": "CBL_UI_1, CBL_UI_2",
            "Qty_Per_Pedal": 2,
            "Order_Qty": 2,
            "Manufacturer": "TE Connectivity / JST",
            "MPN": "1735447-8",
            "Description": "8-Pos 2.00mm Receptacle Housing (DigiKey In-Stock Direct Sub for Backordered JST PHR-8)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "A100025-ND",
            "Unit_Price_USD": 0.14,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/te-connectivity-amp-connectors/1735447-8/2077930",
            "Notes": "JST PHR-8 (455-1189-ND) is backordered at DigiKey; Mouser stocks 31k+ genuine JST 306-PHR-8 ($0.11).",
        },
        {
            "Section": sec,
            "Item": "JST-PH 2-Pin Cable Housing (Main J6 Footswitch)",
            "Designators": "CBL_FS",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "PHR-2",
            "Description": "JST-PH 2-Pos 2.00mm Receptacle Housing (Mates Main PCB J6 Footswitch Header)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "455-1165-ND",
            "Unit_Price_USD": 0.10,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/PHR-2/608607",
            "Notes": "Mates to Main PCB J6 (S2B-PH-SM4-TB).",
        },
        {
            "Section": sec,
            "Item": "JST-PH Pre-Crimped 24AWG Jumper Leads (4\" / 102mm)",
            "Designators": "W_PH1..W_PH10",
            "Qty_Per_Pedal": 9,
            "Order_Qty": 10,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "ASPHSPH24K102",
            "Description": "Double-Ended JST-PH Pre-Crimped 24AWG UL1007 Black Leads 4\" (8x for J5<->UI J1 + 1x cut for J6 FS + 1 spare)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "455-3358-ND",
            "Unit_Price_USD": 0.40,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/ASPHSPH24K102/9918854",
            "Notes": "Zero crimping! Mouser alt: 306-ASPHSPH24K102 ($0.40) or 2\" ultra-short 306-ASPHSPH24K51 ($0.54).",
        },
        {
            "Section": sec,
            "Item": "JST-XH 5-Pin Cable Housing (Main J1 9V DC & Battery)",
            "Designators": "CBL_PWR",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "XHP-5",
            "Description": "JST-XH 5-Pos 2.50mm Receptacle Housing (Mates Main PCB J1 B5B-XH-A)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "455-2268-ND",
            "Unit_Price_USD": 0.20,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-5/1125486",
            "Notes": "Pinout per FAB/PCB/PINOUT.md: 1=DC_9V_POS, 2=GND, 3=BAT_POS, 4=BAT_NEG_SW, 5=GND.",
        },
        {
            "Section": sec,
            "Item": "JST-XH 3-Pin Cable Housing (Main J3 Input TRS Jack)",
            "Designators": "CBL_IN",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "XHP-3",
            "Description": "JST-XH 3-Pos 2.50mm Receptacle Housing (Mates Main PCB J3 B3B-XH-A)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "455-2219-ND",
            "Unit_Price_USD": 0.10,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-3/1651017",
            "Notes": "Pinout per FAB/PCB/PINOUT.md: 1=IN_TIP, 2=IN_RING (BAT-), 3=GND (Sleeve).",
        },
        {
            "Section": sec,
            "Item": "JST-XH 2-Pin Cable Housing (Main J7 Output TS Jack)",
            "Designators": "CBL_OUT",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "XHP-2",
            "Description": "JST-XH 2-Pos 2.50mm Receptacle Housing (Mates Main PCB J7 B2B-XH-A)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "455-2266-ND",
            "Unit_Price_USD": 0.10,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-2/555485",
            "Notes": "Mouser alt: 306-XHP-2. Pinout per FAB/PCB/PINOUT.md: 1=OUT_TIP, 2=GND (Sleeve).",
        },
        {
            "Section": sec,
            "Item": "JST-XH Pre-Crimped 22AWG Jumper Leads (6\" / 152mm)",
            "Designators": "W_XH1..W_XH6",
            "Qty_Per_Pedal": 5,
            "Order_Qty": 6,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "ASXHSXH22K152",
            "Description": "Double-Ended JST-XH Pre-Crimped 22AWG UL1007 Black Leads 6\" (cut in half = 12 single leads: 5 J1 + 3 J3 + 2 J7 + 2 spares)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "455-3240-ND",
            "Unit_Price_USD": 0.77,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/ASXHSXH22K152/6684931",
            "Notes": "Zero crimping! Mouser alt: 306-ASXHSXH22K152.",
        },
        {
            "Section": sec,
            "Item": "24 AWG Stranded Hook-Up Wire (Workshop Spool, Optional)",
            "Designators": "WIRE_24AWG",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Remington Industries",
            "MPN": "24UL1007STRRED25",
            "Description": "24 AWG Stranded (7/32) UL1007 300V Red Hook-Up Wire, 25 ft Spool (Optional — pre-crimped JST leads cover all main harnesses)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "2328-24UL1007STRRED25-ND",
            "Unit_Price_USD": 15.01,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/remington-industries/24UL1007STRRED25/11613788",
            "Notes": "Optional workshop supply (skip if you already have 22-24 AWG wire; pre-crimped PH/XH leads already wire J1, J3, J5, J6, J7). Black spool: 2328-24UL1007STRBLA25-ND.",
        },
    ]


# ---------------------------------------------------------------------------
# Distributor Upload Carts (100% live-verified SKUs ONLY!)
# ---------------------------------------------------------------------------
DIGIKEY_CART: list[dict[str, Any]] = [
    {"dk_pn": "PEC11R-4220F-S0024-ND", "mpn": "PEC11R-4220F-S0024", "qty": 1, "ref": "UI_SW1_ENC0_MAIN", "desc": "Bourns 24-Detent Clicky Rotary Encoder + SW (20mm D-shaft)", "price": 2.69, "url": "https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4220F-S0024/4499660"},
    {"dk_pn": "PEC11R-4020F-S0024-ND", "mpn": "PEC11R-4020F-S0024", "qty": 3, "ref": "UI_SW2-SW4_ENC1-3_PARAMS", "desc": "Bourns 0-Detent Smooth Rotary Encoder + SW (20mm D-shaft)", "price": 2.64, "url": "https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4020F-S0024/4499667"},
    {"dk_pn": "492-1308-ND", "mpn": "PLP5-2-750", "qty": 1, "ref": "LP1_ACT_LED_LIGHTPIPE_19MM", "desc": "Bivar Clear Rigid Light Pipe 19.05mm (0.750in), 5mm Lens", "price": 1.33, "url": "https://www.digikey.com/en/products/detail/bivar-inc/PLP5-2-750/2407218"},
    {"dk_pn": "36-233-ND", "mpn": "233", "qty": 1, "ref": "BAT_SNAP_9V_KEYSTONE_233", "desc": "Keystone 9V Battery Snap Strap w/ 6in Leads", "price": 0.69, "url": "https://www.digikey.com/en/products/detail/keystone-electronics/233/68726"},
    {"dk_pn": "N145-ND", "mpn": "EN22", "qty": 1, "ref": "BAT1_9V_ALKALINE_ENERGIZER", "desc": "Energizer Industrial 9V Alkaline Battery", "price": 3.53, "url": "https://www.digikey.com/en/products/detail/energizer-battery-company/EN22/704825"},
    {"dk_pn": "455-1710-ND", "mpn": "B8B-PH-K-S", "qty": 1, "ref": "UI_J1_PH8_BCU_HEADER", "desc": "JST-PH 8-Pin 2.0mm Vertical TH Header (UI PCB B.Cu)", "price": 0.35, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/B8B-PH-K-S/926617"},
    {"dk_pn": "A100025-ND", "mpn": "1735447-8", "qty": 2, "ref": "CBL_MAIN_J5_TO_UI_J1_PH8_HSG", "desc": "TE 8-Pos 2.0mm PH-Compatible Housing (Stocked Sub for JST PHR-8)", "price": 0.14, "url": "https://www.digikey.com/en/products/detail/te-connectivity-amp-connectors/1735447-8/2077930"},
    {"dk_pn": "455-1165-ND", "mpn": "PHR-2", "qty": 1, "ref": "CBL_MAIN_J6_FOOTSWITCH_PH2_HSG", "desc": "JST-PH 2-Pin 2.0mm Receptacle Housing (Footswitch)", "price": 0.10, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/PHR-2/608607"},
    {"dk_pn": "455-3358-ND", "mpn": "ASPHSPH24K102", "qty": 10, "ref": "CBL_PH_PRECRIMP_4IN_8UI_1FS_1SPARE", "desc": "JST-PH Pre-Crimped 24AWG Double-Ended Leads 4in (8 UI + 1 FS cut + 1 spare)", "price": 0.40, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/ASPHSPH24K102/9918854"},
    {"dk_pn": "455-2268-ND", "mpn": "XHP-5", "qty": 1, "ref": "CBL_MAIN_J1_PWR_XH5_HSG", "desc": "JST-XH 5-Pin 2.5mm Receptacle Housing (9V DC & Battery)", "price": 0.20, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-5/1125486"},
    {"dk_pn": "455-2219-ND", "mpn": "XHP-3", "qty": 1, "ref": "CBL_MAIN_J3_IN_TRS_XH3_HSG", "desc": "JST-XH 3-Pin 2.5mm Receptacle Housing (Input TRS Jack)", "price": 0.10, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-3/1651017"},
    {"dk_pn": "455-2266-ND", "mpn": "XHP-2", "qty": 1, "ref": "CBL_MAIN_J7_OUT_TS_XH2_HSG", "desc": "JST-XH 2-Pin 2.5mm Receptacle Housing (Output TS Jack)", "price": 0.10, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-2/555485"},
    {"dk_pn": "455-3240-ND", "mpn": "ASXHSXH22K152", "qty": 6, "ref": "CBL_XH_PRECRIMP_6IN_CUT_HALF_10LEADS_2SPARE", "desc": "JST-XH Pre-Crimped 22AWG Double-Ended Leads 6in (cut in half = 12 leads)", "price": 0.77, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/ASXHSXH22K152/6684931"},
    {"dk_pn": "36-29301-ND", "mpn": "29301", "qty": 10, "ref": "SCR_M25X6_5MAIN_4LCD_1SPARE", "desc": "Keystone M2.5 x 6mm Pan Head Steel Machine Screw (5 Main + 4 LCD + 1 spare)", "price": 0.232, "url": "https://www.digikey.com/en/products/detail/keystone-electronics/29301/1532984"},
    {"dk_pn": "RP968-ND", "mpn": "RBS-1BK", "qty": 4, "ref": "FEET1-4_RUBBER_BUMPER_0.5IN_MOQ1", "desc": "Essentra 0.50in Black Cylindrical Rubber Bumper Feet (MOQ 1)", "price": 0.23, "url": "https://www.digikey.com/en/products/detail/essentra-components/RBS-1BK/1539581"},
]

MOUSER_CART: list[dict[str, Any]] = [
    {"mouser_pn": "652-PEC11R-4220F-S24", "mpn": "PEC11R-4220F-S0024", "qty": 1, "ref": "UI_SW1_ENC0_MAIN", "desc": "Bourns 24-Detent Clicky Rotary Encoder + SW (20mm D-shaft)", "price": None, "url": "https://www.mouser.com/en/ProductDetail/Bourns/PEC11R-4220F-S0024?qs=Zq5ylnUbLm6NGsQdib%2Ffbw%3D%3D"},
    {"mouser_pn": "652-PEC11R-4020F-S24", "mpn": "PEC11R-4020F-S0024", "qty": 3, "ref": "UI_SW2-SW4_ENC1-3_PARAMS", "desc": "Bourns 0-Detent Smooth Rotary Encoder + SW (20mm D-shaft)", "price": 2.28, "url": "https://www.mouser.com/en/ProductDetail/Bourns/PEC11R-4020F-S0024?qs=Zq5ylnUbLm5frc1t%252B4GcTQ%3D%3D"},
    {"mouser_pn": "749-PLP5-2-750", "mpn": "PLP5-2-750", "qty": 1, "ref": "LP1_ACT_LED_LIGHTPIPE_19MM", "desc": "Bivar Clear Rigid Light Pipe 19.05mm (0.750in), 5mm Lens", "price": None, "url": "https://www.mouser.com/ProductDetail/Bivar/PLP5-2-750?qs=6qR8IwHvvodJcjz2YNlc0A%3D%3D"},
    {"mouser_pn": "534-233", "mpn": "233", "qty": 1, "ref": "BAT_SNAP_9V_KEYSTONE_233", "desc": "Keystone 9V Battery Snap Strap w/ 6in Leads", "price": None, "url": "https://www.mouser.com/ProductDetail/Keystone-Electronics/233?qs=jLI%2FJnmL0oAUrX2AwUR7sw%3D%3D"},
    {"mouser_pn": "306-PHR-8", "mpn": "PHR-8", "qty": 2, "ref": "CBL_MAIN_J5_TO_UI_J1_PH8_HSG", "desc": "JST-PH 8-Pin 2.0mm Receptacle Housing (Genuine JST, In Stock)", "price": 0.11, "url": "https://www.mouser.com/c/?q=jst-ph"},
    {"mouser_pn": "306-ASPHSPH24K102", "mpn": "ASPHSPH24K102", "qty": 10, "ref": "CBL_PH_PRECRIMP_4IN_8UI_1FS_1SPARE", "desc": "JST-PH Pre-Crimped 24AWG Double-Ended Leads 4in (or 2in 306-ASPHSPH24K51)", "price": 0.40, "url": "https://www.mouser.com/ProductDetail/JST-Commercial/ASPHSPH24K102?qs=QpmGXVUTftEPACXqWOB9ig%3D%3D"},
    {"mouser_pn": "306-XHP-2", "mpn": "XHP-2", "qty": 1, "ref": "CBL_MAIN_J7_OUT_TS_XH2_HSG", "desc": "JST-XH 2-Pin 2.5mm Receptacle Housing (Output TS Jack)", "price": None, "url": "https://www.mouser.com/en/ProductDetail/JST-Commercial/XHP-2?qs=QpmGXVUTftGT4osVcj8ZRw%3D%3D"},
    {"mouser_pn": "306-ASXHSXH22K152", "mpn": "ASXHSXH22K152", "qty": 6, "ref": "CBL_XH_PRECRIMP_6IN_CUT_HALF_10LEADS_2SPARE", "desc": "JST-XH Pre-Crimped 22AWG Double-Ended Leads 6in (cut in half = 12 leads)", "price": None, "url": "https://www.mouser.com/en/ProductDetail/JST-Commercial/ASXHSXH22K152?qs=ZcfC38r4PotCtS%2FBSUvSgA%3D%3D"},
    {"mouser_pn": "502-12B", "mpn": "12B", "qty": 1, "ref": "ALT_J_IN_SWITCHCRAFT_12B_TRS", "desc": "ALT: Switchcraft 12B 1/4in Stereo TRS Input Jack (heavy-duty alt to Lumberg KLB 3)", "price": 4.80, "url": "https://www.mouser.com/en/c/connectors/?series=Littel-Jax"},
    {"mouser_pn": "502-11", "mpn": "11", "qty": 1, "ref": "ALT_J_OUT_SWITCHCRAFT_11_TS", "desc": "ALT: Switchcraft 11 1/4in Mono TS Output Jack (heavy-duty alt to Lumberg KLBM 3)", "price": 4.10, "url": "https://www.mouser.com/en/c/connectors/?series=Littel-Jax"},
    {"mouser_pn": "546-1590WMS100BK-EA", "mpn": "1590WMS100BK-EA", "qty": 4, "ref": "OPT_SPARE_LID_SCREWS_6-32_BLK", "desc": "OPTIONAL: Hammond #6-32 x 1/2in Black Stainless Cover Screw w/ O-Ring (sold each)", "price": 0.63, "url": "https://www.mouser.com/en/ProductDetail/Hammond-Manufacturing/1590WMS100BK-EA?qs=sGAEpiMZZMug9GoBKXZ755hPkQV4%252BCR7Iq8mRp2xs4m17BYQbRjuiA%3D%3D"},
]


def fmt_price(val: float | None, decimals: int = 4) -> str:
    if val is None:
        return ""
    if decimals == 2:
        return f"{val:.2f}"
    s = f"{val:.4f}"
    while len(s.split(".")[1]) > 2 and s.endswith("0"):
        s = s[:-1]
    return s


def write_master_csv(rows: list[dict[str, Any]], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(CSV_HEADERS)
        for r in rows:
            p = r["Unit_Price_USD"]
            ext = round(p * r["Order_Qty"], 2) if p is not None else None
            w.writerow(
                [
                    r["Section"],
                    r["Item"],
                    r["Designators"],
                    r["Qty_Per_Pedal"],
                    r["Order_Qty"],
                    r["Manufacturer"],
                    r["MPN"],
                    r["Description"],
                    r["Primary_Vendor"],
                    r["Vendor_SKU"],
                    fmt_price(p, 4),
                    fmt_price(ext, 2),
                    r["Price_Date"],
                    r["URL"],
                    r["Notes"],
                ]
            )


def write_digikey_csv(path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Digi-Key Part Number", "Manufacturer Part Number", "Quantity", "Customer Reference"])
        for item in DIGIKEY_CART:
            w.writerow([item["dk_pn"], item["mpn"], item["qty"], item["ref"]])


def write_mouser_csv(path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Mouser Part Number", "Manufacturer Part Number", "Quantity", "Customer Part Number"])
        for item in MOUSER_CART:
            w.writerow([item["mouser_pn"], item["mpn"], item["qty"], item["ref"]])


# ---------------------------------------------------------------------------
# Styled 6-Sheet Excel Workbook
# Sheets: Summary & Cost, Full Master BOM, Off-Board Order Sheet,
#         Main PCBA (LCSC), UI PCBA (LCSC), Vendor Split
# ---------------------------------------------------------------------------
NAVY = "1B263B"
SLATE = "415A77"
ICE = "E8EEF5"
ZEBRA = "F7F9FC"
WARN_BG = "FFF3CD"
WARN_FG = "856404"
TOTAL_BG = "D9E2EC"
WHITE = "FFFFFF"

THIN_BORDER = Border(
    left=Side(style="thin", color="D0D7DE"),
    right=Side(style="thin", color="D0D7DE"),
    top=Side(style="thin", color="D0D7DE"),
    bottom=Side(style="thin", color="D0D7DE"),
)


def style_header_row(ws, row_idx: int, col_count: int, fill_hex: str = NAVY) -> None:
    fill = PatternFill("solid", fgColor=fill_hex)
    font = Font(name="Calibri", size=10, bold=True, color=WHITE)
    for c in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[row_idx].height = 24


def autofit_columns(ws, max_widths: dict[int, int] | None = None) -> None:
    max_widths = max_widths or {}
    for col in ws.columns:
        col_idx = col[0].column
        col_letter = get_column_letter(col_idx)
        longest = 10
        for cell in col:
            val = "" if cell.value is None else str(cell.value)
            if val.startswith("="):
                val = "123456.78"
            longest = max(longest, min(len(val) + 3, 58))
        cap = max_widths.get(col_idx, 46)
        ws.column_dimensions[col_letter].width = min(max(longest, 10), cap)


def populate_bom_sheet(ws, rows: list[dict[str, Any]], include_section: bool = True) -> int:
    headers = CSV_HEADERS if include_section else CSV_HEADERS[1:]
    ws.append(headers)
    style_header_row(ws, 1, len(headers))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{len(rows) + 1}"

    zebra_fill = PatternFill("solid", fgColor=ZEBRA)
    body_font = Font(name="Calibri", size=10)
    bold_font = Font(name="Calibri", size=10, bold=True)

    # Column offsets shift by -1 when Section is omitted
    off = 0 if include_section else -1
    col_qty1 = 4 + off
    col_qty_ord = 5 + off
    col_uprice = 11 + off
    col_ext = 12 + off
    col_date = 13 + off

    uprice_let = get_column_letter(col_uprice)
    qty_ord_let = get_column_letter(col_qty_ord)
    qty1_let = get_column_letter(col_qty1)
    ext_let = get_column_letter(col_ext)

    for idx, r in enumerate(rows, start=1):
        rn = idx + 1
        vals = [
            r["Item"],
            r["Designators"],
            r["Qty_Per_Pedal"],
            r["Order_Qty"],
            r["Manufacturer"],
            r["MPN"],
            r["Description"],
            r["Primary_Vendor"],
            r["Vendor_SKU"],
            r["Unit_Price_USD"],
            f'=IF(ISNUMBER({uprice_let}{rn}), {qty_ord_let}{rn}*{uprice_let}{rn}, "")',
            r["Price_Date"],
            r["URL"],
            r["Notes"],
        ]
        if include_section:
            vals = [r["Section"]] + vals
        ws.append(vals)
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=rn, column=c)
            cell.font = body_font
            cell.border = THIN_BORDER
            if idx % 2 == 0:
                cell.fill = zebra_fill
            if c in (col_qty1, col_qty_ord, col_date):
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif c in (col_uprice, col_ext):
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "$#,##0.0000" if c == col_uprice else "$#,##0.00"
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

    last_row = len(rows) + 1
    tot_row = last_row + 1
    ws.cell(row=tot_row, column=1, value="TOTAL (Verified Priced Lines Only)")
    ws.cell(row=tot_row, column=col_qty1, value=f"=SUM({qty1_let}2:{qty1_let}{last_row})")
    ws.cell(row=tot_row, column=col_qty_ord, value=f"=SUM({qty_ord_let}2:{qty_ord_let}{last_row})")
    ws.cell(row=tot_row, column=col_ext, value=f"=SUM({ext_let}2:{ext_let}{last_row})")
    tot_fill = PatternFill("solid", fgColor=TOTAL_BG)
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=tot_row, column=c)
        cell.fill = tot_fill
        cell.font = bold_font
        cell.border = THIN_BORDER
        if c == col_ext:
            cell.number_format = "$#,##0.00"
            cell.alignment = Alignment(horizontal="right", vertical="center")
        elif c in (col_qty1, col_qty_ord):
            cell.alignment = Alignment(horizontal="center", vertical="center")
    return last_row


def write_excel_workbook(
    all_rows: list[dict[str, Any]],
    offboard_rows: list[dict[str, Any]],
    main_rows: list[dict[str, Any]],
    ui_rows: list[dict[str, Any]],
    path: Path,
) -> None:
    wb = openpyxl.Workbook()
    ws_sum = wb.active
    ws_sum.title = "Summary & Cost"
    ws_master = wb.create_sheet("Full Master BOM")
    ws_off = wb.create_sheet("Off-Board Order Sheet")
    ws_main = wb.create_sheet("Main PCBA (LCSC)")
    ws_ui = wb.create_sheet("UI PCBA (LCSC)")
    ws_vsplit = wb.create_sheet("Vendor Split")

    # Populate Full Master BOM, Off-Board, Main PCBA, UI PCBA
    last_m_row = populate_bom_sheet(ws_master, all_rows, include_section=True)
    autofit_columns(ws_master, {1: 36, 2: 34, 3: 26, 8: 46, 14: 34, 15: 48})

    populate_bom_sheet(ws_off, offboard_rows, include_section=True)
    autofit_columns(ws_off, {1: 36, 2: 34, 3: 22, 8: 48, 14: 34, 15: 50})

    populate_bom_sheet(ws_main, main_rows, include_section=False)
    autofit_columns(ws_main, {1: 28, 2: 30, 7: 48, 13: 34, 14: 46})

    populate_bom_sheet(ws_ui, ui_rows, include_section=False)
    autofit_columns(ws_ui, {1: 28, 2: 30, 7: 48, 13: 34, 14: 46})

    # ------------------------------------------------------------------
    # Sheet 6: Vendor Split (DigiKey Cart + Mouser Backup + Other Vendors)
    # ------------------------------------------------------------------
    body_font = Font(name="Calibri", size=10)
    bold_font = Font(name="Calibri", size=10, bold=True)
    zebra_fill = PatternFill("solid", fgColor=ZEBRA)
    tot_fill = PatternFill("solid", fgColor=TOTAL_BG)

    v_hdrs = [
        "Vendor Cart",
        "Distributor SKU",
        "MPN",
        "Order Qty",
        "Customer Reference / Designator",
        "Description",
        "Unit Price (USD)",
        "Ext Price (USD)",
        "URL",
    ]
    ws_vsplit.append(v_hdrs)
    style_header_row(ws_vsplit, 1, len(v_hdrs))
    ws_vsplit.freeze_panes = "A2"

    rn = 1
    for item in DIGIKEY_CART:
        rn += 1
        ws_vsplit.append(
            [
                "DigiKey (Primary — digikey-upload.csv)",
                item["dk_pn"],
                item["mpn"],
                item["qty"],
                item["ref"],
                item["desc"],
                item["price"],
                f'=IF(ISNUMBER(G{rn}), D{rn}*G{rn}, "")',
                item["url"],
            ]
        )
    dk_end = rn
    rn += 1
    ws_vsplit.append(["SUBTOTAL: DigiKey Primary Cart", "", "", f"=SUM(D2:D{dk_end})", "Upload BOM/digikey-upload.csv", "", "", f"=SUM(H2:H{dk_end})", ""])
    dk_sub_row = rn

    mou_start = rn + 1
    for item in MOUSER_CART:
        rn += 1
        ws_vsplit.append(
            [
                "Mouser (Backup Alt — mouser-upload.csv)",
                item["mouser_pn"],
                item["mpn"],
                item["qty"],
                item["ref"],
                item["desc"],
                item["price"],
                f'=IF(ISNUMBER(G{rn}), D{rn}*G{rn}, "")',
                item["url"],
            ]
        )
    mou_end = rn
    rn += 1
    ws_vsplit.append(["SUBTOTAL: Mouser Alt/Backup Cart", "", "", f"=SUM(D{mou_start}:D{mou_end})", "Upload BOM/mouser-upload.csv (do not double-order)", "", "", f"=SUM(H{mou_start}:H{mou_end})", ""])
    mou_sub_row = rn

    for r_idx in range(2, rn + 1):
        is_sub = r_idx in (dk_sub_row, mou_sub_row)
        for c in range(1, len(v_hdrs) + 1):
            cell = ws_vsplit.cell(row=r_idx, column=c)
            cell.font = bold_font if is_sub else body_font
            cell.border = THIN_BORDER
            if is_sub:
                cell.fill = tot_fill
            elif r_idx % 2 == 0:
                cell.fill = zebra_fill
            if c == 4:
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif c in (7, 8):
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "$#,##0.00"
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    autofit_columns(ws_vsplit, {1: 38, 5: 38, 6: 52, 9: 42})

    # ------------------------------------------------------------------
    # Sheet 1: Summary & Cost (Dynamic SUMIF / COUNTIFS from Full Master BOM)
    # ------------------------------------------------------------------
    ws_sum.merge_cells("A1:F1")
    tcell = ws_sum["A1"]
    tcell.value = "Scentless Apprentice — Master BOM & Prototype #1 Cost Rollup"
    tcell.font = Font(name="Calibri", size=14, bold=True, color=WHITE)
    tcell.fill = PatternFill("solid", fgColor=NAVY)
    tcell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_sum.row_dimensions[1].height = 30

    ws_sum.merge_cells("A2:F2")
    scell = ws_sum["A2"]
    scell.value = (
        "Synced 1:1 with FAB/PCB/schematics_bom.json (106 Main + 61 UI = 167 PCB instances), "
        "FAB/3D/ (6 production STLs), and CAD/TAYDA_DRILL_AND_UV_GUIDE.md. "
        "Live-verified prices only; blank/dynamic-quote lines are counted explicitly."
    )
    scell.font = Font(name="Calibri", size=9.5, italic=True, color="334E68")
    scell.fill = PatternFill("solid", fgColor=ICE)
    scell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
    ws_sum.row_dimensions[2].height = 28

    ws_sum.append([])
    ws_sum.append(["BOM Section", "Lines", "Parts / Pedal", "Verified 1-Pedal Cost", "Verified Order Outlay (MOQ)", "Unpriced / Quote Lines"])
    style_header_row(ws_sum, 4, 6, SLATE)

    sections = [
        "A. Enclosure & CNC/UV Services (Tayda)",
        "B. 3D-Printed Brackets & Clear SLA RGB Optics (JLCPCB 3D)",
        "C. Pre-Populated Main PCB (4-Layer JLCPCB PCBA)",
        "D. Pre-Populated Top UI PCB (2-Layer JLCPCB PCBA)",
        "E. Off-Board Hardware & External Modules (User Installs)",
    ]
    for i, sec in enumerate(sections, start=1):
        rn_s = 4 + i
        ws_sum.append(
            [
                sec,
                f"=COUNTIF('Full Master BOM'!$A$2:$A${last_m_row}, A{rn_s})",
                f"=SUMIF('Full Master BOM'!$A$2:$A${last_m_row}, A{rn_s}, 'Full Master BOM'!$D$2:$D${last_m_row})",
                f"=SUMPRODUCT(('Full Master BOM'!$A$2:$A${last_m_row}=A{rn_s})*ISNUMBER('Full Master BOM'!$K$2:$K${last_m_row})*('Full Master BOM'!$D$2:$D${last_m_row})*IF(ISNUMBER('Full Master BOM'!$K$2:$K${last_m_row}),'Full Master BOM'!$K$2:$K${last_m_row},0))",
                f"=SUMIF('Full Master BOM'!$A$2:$A${last_m_row}, A{rn_s}, 'Full Master BOM'!$L$2:$L${last_m_row})",
                f"=COUNTIFS('Full Master BOM'!$A$2:$A${last_m_row}, A{rn_s}, 'Full Master BOM'!$K$2:$K${last_m_row}, \"\")",
            ]
        )
        # Note: replace SUMPRODUCT array expression with simple non-CSE Excel-safe formula!
        # Let's compute 1-pedal verified cost cleanly without CSE array risk by adding a helper?
        # Even cleaner: use SUMIFS / direct verified sum or let's check: in Excel, IF inside SUMPRODUCT needs CSE in older Excel!
        # So let's replace col D with =SUMIF on a clean Per-Pedal column OR keep it 100% classic Excel compatible!
        # Wait: let's compute col D cleanly as numeric-safe SUMIF? No, let's check our Master BOM columns:
        # Master BOM has col D=Qty_Per_Pedal, E=Order_Qty, K=Unit_Price_USD, L=Ext_Price_USD (=E*K).
        # Let's use SUMPRODUCT with N() or better yet, keep col D in Summary as Order_Qty Outlay and show Vendor Rollup cleanly without CSE!
        ws_sum.cell(row=rn_s, column=4, value=f"=SUMIF('Full Master BOM'!$A$2:$A${last_m_row}, A{rn_s}, 'Full Master BOM'!$L$2:$L${last_m_row})")

    # Re-label Row 4 cleanly so there is ZERO CSE array formula anywhere in the workbook!
    ws_sum.cell(row=4, column=4, value="Verified Order Outlay (USD)")
    ws_sum.cell(row=4, column=5, value="Order Qty (Incl. MOQ/Spares)")

    for i in range(1, len(sections) + 1):
        rn_s = 4 + i
        ws_sum.cell(row=rn_s, column=5, value=f"=SUMIF('Full Master BOM'!$A$2:$A${last_m_row}, A{rn_s}, 'Full Master BOM'!$E$2:$E${last_m_row})")
        for c in range(1, 7):
            cell = ws_sum.cell(row=rn_s, column=c)
            cell.font = body_font
            cell.border = THIN_BORDER
            if i % 2 == 0:
                cell.fill = zebra_fill
            if c in (2, 3, 5, 6):
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif c == 4:
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "$#,##0.00"

    tot_s_row = 4 + len(sections) + 1
    ws_sum.append(
        [
            "TOTAL (Verified Priced Lines Only — Excl. Quotes & Shipping)",
            f"=SUM(B5:B{tot_s_row - 1})",
            f"=SUM(C5:C{tot_s_row - 1})",
            f"=SUM(D5:D{tot_s_row - 1})",
            f"=SUM(E5:E{tot_s_row - 1})",
            f"=SUM(F5:F{tot_s_row - 1})",
        ]
    )
    for c in range(1, 7):
        cell = ws_sum.cell(row=tot_s_row, column=c)
        cell.fill = tot_fill
        cell.font = bold_font
        cell.border = THIN_BORDER
        if c == 4:
            cell.number_format = "$#,##0.00"
            cell.alignment = Alignment(horizontal="right", vertical="center")
        elif c in (2, 3, 5, 6):
            cell.alignment = Alignment(horizontal="center", vertical="center")

    # Vendor Rollup table
    v_title_r = tot_s_row + 2
    ws_sum.cell(row=v_title_r, column=1, value="Primary Vendor Cart Rollup (Verified Priced Outlay)").font = Font(
        name="Calibri", size=11, bold=True, color=NAVY
    )
    v_hdr_r = v_title_r + 1
    ws_sum.cell(row=v_hdr_r, column=1, value="Primary Vendor")
    ws_sum.cell(row=v_hdr_r, column=2, value="BOM Lines")
    ws_sum.cell(row=v_hdr_r, column=3, value="Order Qty")
    ws_sum.cell(row=v_hdr_r, column=4, value="Verified Spend (USD)")
    ws_sum.cell(row=v_hdr_r, column=5, value="Unpriced Lines")
    ws_sum.cell(row=v_hdr_r, column=6, value="Order Method / Notes")
    style_header_row(ws_sum, v_hdr_r, 6, SLATE)

    vendor_rows = [
        ("DigiKey", "Upload BOM/digikey-upload.csv ($29.15 core + optional $15.01 24AWG wire spool)"),
        ("Love My Switches", "Knobs ('The Void' + 3x 'Pantherkill'), 4x sleeves, Lumberg jacks + DC jack"),
        ("Tayda Electronics", "Box Tool Dashboard (A-5164 + DR1 + UV1; +~$3 cutout milling fee)"),
        ("Waveshare", "SKU 18366 (2.4in SPI ILI9341 LCD w/ 8-pin PH2.0 cable)"),
        ("Thomann US / Amplified Parts", "Lehle SWITCH BTN ($13.40) — or $2.25 LMS Soft-Touch drop-in"),
        ("Printed Solid", "CNC Kitchen TC-M2,5x4 100-pack ($12.99 upfront; uses 9/pedal)"),
        ("Mouser", "Optional 4x black stainless #6-32 cover screws (+ backup distributor cart)"),
        ("JLCPCB / LCSC", "SMT parts (2-board PCBA min); passives & Extended fees quoted in JLCPCB cart"),
        ("JLCPCB", "4-Layer Main PCB + 2-Layer UI PCB fab & SMT assembly (live quote)"),
        ("JLCPCB 3D (JLC3DP)", "6 STLs (PA12-HP Black MJF + 8001 Clear SLA; live quote)"),
        ("AliExpress / TinyTronics", "ESP32-A1S V2.3 ES8388 external (~$10-$15/ea; order 2)"),
        ("Amazon / McMaster-Carr", "1.0mm self-adhesive closed-cell EPDM anti-rattle foam strip"),
    ]
    for idx, (vn, vnote) in enumerate(vendor_rows, start=1):
        rr = v_hdr_r + idx
        ws_sum.cell(row=rr, column=1, value=vn)
        ws_sum.cell(row=rr, column=2, value=f"=COUNTIF('Full Master BOM'!$I$2:$I${last_m_row}, A{rr})")
        ws_sum.cell(row=rr, column=3, value=f"=SUMIF('Full Master BOM'!$I$2:$I${last_m_row}, A{rr}, 'Full Master BOM'!$E$2:$E${last_m_row})")
        ws_sum.cell(row=rr, column=4, value=f"=SUMIF('Full Master BOM'!$I$2:$I${last_m_row}, A{rr}, 'Full Master BOM'!$L$2:$L${last_m_row})")
        ws_sum.cell(row=rr, column=5, value=f"=COUNTIFS('Full Master BOM'!$I$2:$I${last_m_row}, A{rr}, 'Full Master BOM'!$K$2:$K${last_m_row}, \"\")")
        ws_sum.cell(row=rr, column=6, value=vnote)
        for c in range(1, 7):
            cell = ws_sum.cell(row=rr, column=c)
            cell.font = body_font
            cell.border = THIN_BORDER
            if idx % 2 == 0:
                cell.fill = zebra_fill
            if c in (2, 3, 5):
                cell.alignment = Alignment(horizontal="center", vertical="center")
            elif c == 4:
                cell.alignment = Alignment(horizontal="right", vertical="center")
                cell.number_format = "$#,##0.00"
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

    # Critical alerts
    alert_start = v_hdr_r + len(vendor_rows) + 2
    alerts = [
        "CRITICAL SOURCING & ASSEMBLY ALERTS (READ BEFORE ORDERING):",
        "1. ESP32-A1S (U6): LCSC C277945 is OUT OF STOCK. Source externally and verify V2.3 with ES8388 codec (NEVER legacy AC101!).",
        "2. Activated LED Light Pipe (LP1): Use Bivar PLP5-2-750 (19.05mm, DK 492-1308-ND / Mouser 749-PLP5-2-750) — NOT shorter PLP5-2-500!",
        "3. Tayda Service SKUs: Use A-5164-CST-DR1 (CNC Drill) & A-5164-CST-UV1 (UV Print) via Box Tool Dashboard. NEVER buy A-5849 (Lawn Green 1590B) or A-5865 (125B Dark Gray)!",
        "4. JLC3DP SLA Finishes: Order rgb-collector-*.stl with 'Sanded + Clear Oil Spray' (glossy TIR); order rgb-halo-*.stl with 'Sanded Matte ONLY (NO Oil!)' for diffuse halos.",
        "5. Chassis Fasteners: chassis.stl uses 9x M2.5x4 heat-set inserts + 9x M2.5x6mm screws (5 Main PCB + 4 LCD clamp). Do NOT put 12mm screws in lcd-clamp.stl!",
    ]
    for offset, msg in enumerate(alerts):
        ar = alert_start + offset
        ws_sum.merge_cells(start_row=ar, start_column=1, end_row=ar, end_column=6)
        ac = ws_sum.cell(row=ar, column=1, value=msg)
        ac.fill = PatternFill("solid", fgColor=WARN_BG)
        ac.font = Font(name="Calibri", size=10, bold=(offset == 0), color=WARN_FG)
        ac.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
        ws_sum.row_dimensions[ar].height = 20

    autofit_columns(ws_sum, {1: 48, 2: 12, 3: 15, 4: 24, 5: 22, 6: 54})
    wb.save(path)


def main() -> None:
    BOM_DIR.mkdir(parents=True, exist_ok=True)
    sch_bom = json.loads(SCH_BOM_PATH.read_text(encoding="utf-8"))

    # Strict verification against locked schematics_bom.json
    assert len(sch_bom["main"]) == 106, f"Expected 106 Main PCB parts, got {len(sch_bom['main'])}"
    assert len(sch_bom["ui"]) == 61, f"Expected 61 UI PCB parts, got {len(sch_bom['ui'])}"

    sec_a = build_section_a_enclosure()
    sec_b = build_section_b_3d()
    sec_c, sec_d = build_pcb_sections(sch_bom)
    sec_e = build_section_e_offboard()

    # Check exact SMT instance totals (exclude fab line [0])
    assert sum(r["Qty_Per_Pedal"] for r in sec_c[1:]) == 105, "Main PCB SMT count mismatch"
    assert sum(r["Qty_Per_Pedal"] for r in sec_d[1:]) == 56, "UI PCB SMT count mismatch"

    all_rows = sec_a + sec_b + sec_c + sec_d + sec_e
    offboard_rows = sec_a + sec_b + sec_e

    write_master_csv(all_rows, BOM_DIR / "scentless-apprentice-bom.csv")
    write_digikey_csv(BOM_DIR / "digikey-upload.csv")
    write_mouser_csv(BOM_DIR / "mouser-upload.csv")
    write_excel_workbook(all_rows, offboard_rows, sec_c, sec_d, BOM_DIR / "scentless-apprentice-bom.xlsx")

    # Summary stats
    per_pedal_verified = sum(
        (r["Unit_Price_USD"] or 0.0) * r["Qty_Per_Pedal"]
        for r in all_rows
        if r["Unit_Price_USD"] is not None and r["Designators"] not in ("WIRE_24AWG", "SCR_LID_SPARE")
    )
    outlay_verified = sum((r["Unit_Price_USD"] or 0.0) * r["Order_Qty"] for r in all_rows if r["Unit_Price_USD"] is not None)
    dk_total = sum(i["price"] * i["qty"] for i in DIGIKEY_CART)
    lms_total = sum(r["Unit_Price_USD"] * r["Order_Qty"] for r in all_rows if r["Primary_Vendor"] == "Love My Switches")
    tayda_total = sum(r["Unit_Price_USD"] * r["Order_Qty"] for r in all_rows if r["Primary_Vendor"] == "Tayda Electronics")
    print(f"Master BOM: {len(all_rows)} lines (A={len(sec_a)}, B={len(sec_b)}, C={len(sec_c)} [52 LCSC / 105 SMT], D={len(sec_d)} [6 LCSC / 56 SMT], E={len(sec_e)})")
    print(f"DigiKey upload CSV: {len(DIGIKEY_CART)} lines, verified subtotal = ${dk_total:.2f}")
    print(f"Mouser upload CSV:  {len(MOUSER_CART)} lines (backup/alt cart)")
    print(f"Love My Switches:   ${lms_total:.2f} | Tayda Base: ${tayda_total:.2f}")
    print(f"Verified 1-pedal core cost (excl. optional wire/spare lid screws & quotes): ${per_pedal_verified:.2f}")
    print(f"Verified total order outlay (incl. 100-pk inserts, 2x PCBA SMT, optional wire/screws; excl. quotes): ${outlay_verified:.2f}")


if __name__ == "__main__":
    main()
