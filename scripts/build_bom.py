#!/usr/bin/env python3
"""
Scentless Apprentice — Master BOM & Distributor Cart Generator.

Reads locked electrical schematic BOM directly from FAB/PCB/schematics_bom.json
(106 Main PCB + 82 UI PCB = 188 total schematic instances; 177 Economic Top-Only SMT
[102 Main + 75 UI] + 11 hand-soldered DNP) and combines it with live-verified
off-board, enclosure, 3D-printed, cabling, and hardware specs to produce:
  1. BOM/scentless-apprentice-bom.csv   (unified master BOM, Sections A-E)
  2. BOM/scentless-apprentice-bom.xlsx  (styled 6-tab workbook w/ live formulas + cached values)
  3. BOM/digikey-upload.csv             (Digi-Key BOM Manager / Fast Add CSV)
  4. BOM/mouser-upload.csv              (Mouser BOM Tool / Order Import CSV)

Strict Data Integrity Rules:
  - Every distributor SKU, URL, and unit price is grounded in live-verified
    pages (2026-12-23 through 2026-12-27).
  - Any item without a live-verified unit price leaves Unit_Price_USD blank
    (never fabricated or estimated).
  - Rows with no verified Digi-Key/Mouser SKU stay in the human BOM and stay
    OUT of that distributor's upload CSV.
"""

from __future__ import annotations

import csv
import json
import re
import xml.etree.ElementTree as ET
import zipfile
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
# 100% Economic Top-Only PCBA eligible on BOTH Main (102 SMT) and UI (75 SMT).
# Only unit prices explicitly observed on live LCSC/JLCPCB pages are populated;
# all other passives leave price = None (blank in CSV/XLSX).
# ---------------------------------------------------------------------------
LCSC_META: dict[str, dict[str, Any]] = {
    "C5219260": {"mfr": "Texas Instruments", "desc": "Sync Buck Converter 4.5-36V 3A FPWM (9V -> 5V)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/dc-dc-converters_texas-instruments-lmr51430xfddcr_C5219260.html"},
    "C15578": {"mfr": "Texas Instruments", "desc": "Low-Dropout Linear Regulator 3.3V 1A (5V -> 3.3V)", "tier": "Extended", "price": 0.4037, "date": "2026-12-24", "url": "https://www.lcsc.com/product-detail/C15578.html"},
    "C7519": {"mfr": "STMicroelectronics", "desc": "USB 2.0 ESD Protection Array (D+/D-/VBUS)", "tier": "Extended", "price": 0.1628, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C7519.html"},
    "C84681": {"mfr": "WCH", "desc": "USB-to-UART Bridge IC (Built-in Clock, DTR/RTS Auto-Flash)", "tier": "Extended", "price": 0.5491, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C84681.html"},
    "C110074": {"mfr": "Texas Instruments", "desc": "Dual Low-Noise Precision CMOS Audio Op-Amp (5.5nV/rtHz, True RRI+RRO, 4.5-36V, 2mA Iq)", "tier": "Extended", "price": 1.0866, "date": "2026-12-27", "url": "https://www.lcsc.com/product-detail/C110074.html"},
    "C7484": {"mfr": "Texas Instruments", "desc": "Single Bus Buffer / 3.3V->5V RGB Data Level Shifter", "tier": "Extended", "price": 0.1269, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C7484.html"},
    "C465732": {"mfr": "Texas Instruments", "desc": "16-Bit I2C GPIO Expander (Addr 0x20, /INT, Internal Pull-Ups)", "tier": "Extended", "price": 0.7396, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C465732.html"},
    "C5380881": {"mfr": "OPSCO Optoelectronics", "desc": "Addressable RGB LED 5050 Black-Body SK6812-B (Activated Indicator LED [0], Economic PCBA OK)", "tier": "Extended", "price": 0.0893, "date": "2026-12-27", "url": "https://www.lcsc.com/product-detail/C5380881.html"},
    "C2909058": {"mfr": "OPSCO Optoelectronics", "desc": "Addressable RGB LED 2020 SK6812-EC20 (4x/Encoder Halo Ring, LEDs [1..20])", "tier": "Extended", "price": 0.1114, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C2909058.html"},
    "C202116": {"mfr": "Hirose Electric", "desc": "50-Pin 0.50mm Pitch Bottom-Contact FPC ZIF Connector (BuyDisplay ER-TFT024-3)", "tier": "Extended", "price": 0.7934, "date": "2026-12-24", "url": "https://www.lcsc.com/product-detail/C202116.html"},
    "C165948": {"mfr": "Korean Hroparts Elec", "desc": "USB Type-C 16-Pin SMD Right-Angle Receptacle (Programming/Debug)", "tier": "Extended", "price": 0.1737, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C165948.html"},
    "C265121": {"mfr": "JST", "desc": "JST-PH 8-Pin 2.0mm SMD Right-Angle Header (LCD J4 & UI Bus J5)", "tier": "Extended", "price": 0.4270, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C265121.html"},
    "C225233": {"mfr": "Changjiang Connectors (CJT)", "desc": "JST-PH 2-Pin 2.0mm SMD Right-Angle Header High-Temp LCP (Footswitch J6, A2001WR-S-2P)", "tier": "Extended", "price": 0.1306, "date": "2026-12-27", "url": "https://www.lcsc.com/product-detail/C225233.html"},
    "C15127": {"mfr": "Alpha & Omega Semiconductor", "desc": "P-Channel MOSFET -30V -4A (Reverse Polarity & LCD BL Switch)", "tier": "Basic", "price": 0.0795, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C15127.html"},
    "C20917": {"mfr": "Alpha & Omega Semiconductor", "desc": "N-Channel MOSFET 30V 5.8A SOT-23 (Low-Side LCD Backlight PWM Sink Q1)", "tier": "Basic", "price": 0.0788, "date": "2026-12-24", "url": "https://www.lcsc.com/product-detail/C20917.html"},
    "C20526": {"mfr": "JSCJ", "desc": "NPN Transistor 40V 200mA (ESP32 Auto-Flash & LCD BL Driver)", "tier": "Basic", "price": 0.0104, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C20526.html"},
    "C8678": {"mfr": "MDD", "desc": "Schottky Barrier Diode 40V 3A (5V Power-OR / USB Isolation)", "tier": "Basic", "price": 0.0347, "date": "2026-12-23", "url": "https://www.lcsc.com/product-detail/C8678.html"},
    "C556185": {"mfr": "Littelfuse / BrightKing", "desc": "Bidirectional TVS Diode 12V 600W (9V Input Surge Protection)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C556185.html"},
    "C2103": {"mfr": "JSCJ / Panjit", "desc": "Zener Diode 10V 500mW (Q1 Reverse-Polarity Gate Clamp)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C2103.html"},
    "C2500": {"mfr": "Nexperia", "desc": "Dual Series Fast Switching Diode 100V 215mA Low-Leakage (Audio Input ESD Clamp, post-C26 VREF node)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C2500.html"},
    "C78695": {"mfr": "Bourns", "desc": "PPTC Resettable Fuse 1.5A Hold / 24V (9V Input Protection)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C78695.html"},
    "C79272": {"mfr": "Sunlord", "desc": "Shielded SMD Power Inductor 10uH 3A (5V Buck L1)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C79272.html"},
    "C79382": {"mfr": "Murata Electronics", "desc": "Ferrite Bead 120R@100MHz 3A 0805 (5V Rail Filter)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C79382.html"},
    "C2661836": {"mfr": "Murata Electronics", "desc": "Ferrite Bead 600R@100MHz 1.5A 0805 (Analog/Codec Isolation)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C2661836.html"},
    # Capacitors (100% Economic PCBA OK)
    "C4747974": {"mfr": "ROQ / Yongming", "desc": "SMD Electrolytic Cap 220uF 25V 2000h@105C (9V Input Bulk, Economic PCBA OK)", "tier": "Extended", "price": 0.0432, "date": "2026-12-27", "url": "https://www.lcsc.com/product-detail/C4747974.html"},
    "C4747954": {"mfr": "ROQ / Yongming", "desc": "SMD Electrolytic Cap 470uF 10V (5V Rail Bulk, Economic PCBA OK)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C4747954.html"},
    "C47023106": {"mfr": "RVT / Yongming", "desc": "SMD Electrolytic Cap 47uF 16V 2000h@105C (5V Decoupling Bulk, Economic PCBA OK)", "tier": "Extended", "price": 0.0362, "date": "2026-12-27", "url": "https://www.lcsc.com/product-detail/C47023106.html"},
    "C47023110": {"mfr": "RVT / Yongming", "desc": "SMD Electrolytic Cap 22uF 25V (Audio Output Coupling, Economic PCBA OK)", "tier": "Extended", "price": 0.0362, "date": "2026-12-27", "url": "https://www.lcsc.com/product-detail/C47023110.html"},
    "C970655": {"mfr": "Lelon / AISHI", "desc": "SMD Electrolytic Cap 10uF 25V (Audio VREF Bypass, Economic PCBA OK)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C970655.html"},
    "C970600": {"mfr": "Lelon / AISHI", "desc": "SMD Electrolytic Cap 4.7uF 25V (Audio Coupling, Economic PCBA OK)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C970600.html"},
    "C602037": {"mfr": "Samsung Electro-Mechanics", "desc": "MLCC Cap 22uF 25V X5R 0805 (Buck Output / 3.3V Bulk)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C602037.html"},
    "C15850": {"mfr": "Samsung Electro-Mechanics", "desc": "MLCC Cap 10uF 25V X5R 0805 (Rail, Codec & LCD Decoupling)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C15850.html"},
    "C15849": {"mfr": "Samsung Electro-Mechanics", "desc": "MLCC Cap 1uF 16V X5R 0603 (Audio/Ref Decoupling)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C15849.html"},
    "C14663": {"mfr": "YAGEO", "desc": "MLCC Cap 100nF 50V X7R 0603 (IC, LED & LCD Decoupling)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C14663.html"},
    "C97946": {"mfr": "Murata Electronics", "desc": "MLCC Cap 100nF 50V C0G/NP0 ±5% 1206 (Low-Distortion Guitar Input)", "tier": "Extended", "price": 0.2069, "date": "2026-12-27", "url": "https://www.lcsc.com/product-detail/C97946.html"},
    "C57112": {"mfr": "FH (Guangdong Fenghua)", "desc": "MLCC Cap 10nF 50V X7R 0603 (Encoder Hardware RC Debounce, JLCPCB Basic)", "tier": "Basic", "price": 0.0046, "date": "2026-12-27", "url": "https://www.lcsc.com/product-detail/C57112.html"},
    "C85980": {"mfr": "Murata Electronics", "desc": "MLCC Cap 4.7nF 50V C0G/NP0 ±5% 0603 (Audio Anti-Aliasing LPF, fc=72kHz)", "tier": "Extended", "price": 0.0179, "date": "2026-12-27", "url": "https://www.lcsc.com/product-detail/C85980.html"},
    "C27694": {"mfr": "Samsung Electro-Mechanics", "desc": "MLCC Cap 470pF 50V C0G/NP0 0603 (RF Input Filter)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C27694.html"},
    "C14858": {"mfr": "Samsung Electro-Mechanics", "desc": "MLCC Cap 100pF 50V C0G/NP0 0603 (Op-Amp Compensation)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C14858.html"},
    "C1671": {"mfr": "Samsung Electro-Mechanics", "desc": "MLCC Cap 47pF 50V C0G/NP0 0603 (Buck Feedforward CFF)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C1671.html"},
    # Resistors
    "C25804": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 10k Ohm 1% 0603", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C25804.html"},
    "C25803": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 100k Ohm 1% 0603", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C25803.html"},
    "C23162": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 4.7k Ohm 1% 0603 (I2C Pull-Ups)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C23162.html"},
    "C23186": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 5.1k Ohm 1% 0603 (USB-C CC1/CC2 Pull-Downs)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C23186.html"},
    "C4190": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 2.2k Ohm 1% 0603", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C4190.html"},
    "C21190": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 1k Ohm 1% 0603 (Footswitch ESD Series)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C21190.html"},
    "C23179": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 470 Ohm 1% 0603 (MCLK Iso R16 & Audio Series)", "tier": "Basic", "price": 0.0018, "date": "2026-12-27", "url": "https://www.lcsc.com/product-detail/C23179.html"},
    "C23138": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 330 Ohm 1% 0603 (RGB Bus Series Termination)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C23138.html"},
    "C22962": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 220 Ohm 1% 0603 (UART Series Dampening)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C22962.html"},
    "C22775": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 100 Ohm 1% 0603 (4x LCD Backlight Cathode Ballast)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C22775.html"},
    "C17901": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 100 Ohm 1% 1206 (Analog 9V RC Filter)", "tier": "Basic", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C17901.html"},
    "C23352": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 24.0k Ohm 1% 0603 (5V Buck EN UVLO Bottom, Rise=6.35V / Fall=5.68V, Basic)", "tier": "Basic", "price": 0.0015, "date": "2026-12-27", "url": "https://www.lcsc.com/product-detail/C23352.html"},
    "C23109": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 78.7k Ohm 1% 0603 (5V Buck FB Top)", "tier": "Extended", "price": None, "date": "", "url": "https://www.lcsc.com/product-detail/C23109.html"},
    "C22935": {"mfr": "UNI-ROYAL", "desc": "Thick Film Resistor 1.0M Ohm 1% 0603 (Guitar Input Bias, Zin=909k, Basic)", "tier": "Basic", "price": 0.0016, "date": "2026-12-27", "url": "https://www.lcsc.com/product-detail/C22935.html"},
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
            "Description": "Custom CNC Drilling Service for 1590BB (32 features: 30 round holes + LCD rect W1 + USB-C oval W_USB)",
            "Primary_Vendor": "Tayda Electronics",
            "Vendor_SKU": "A-5164-CST-DR1",
            "Unit_Price_USD": 4.50,
            "Price_Date": "2026-12-23",
            "URL": "https://www.taydaelectronics.com/1590bb-custom-drill-enclosure-service.html",
            "Notes": "Base drill $4.50 (+~$3 cutout milling surcharge for W1 & W_USB; 32 features < 40-pt Tayda base cap). Coords in PACKAGES/03-Tayda-Enclosure-CNC-UV/TAYDA_DRILL_AND_UV_GUIDE.md. WARNING: Do NOT order A-5849 (Lawn Green 1590B)!",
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
            "Notes": "Optional spare/upgrade (Tayda A-5880 already includes 4 lid screws). 100-pack alt: DigiKey HM3730-ND ($35.43) / Mouser 546-1590MS100BK.",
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
            "Description": "PA12-HP Nylon MJF Dyed Black — 5x encoder light baffles w/ 1.4mm SMD reliefs, ER-TFT024-3 glass cradle (0.9mm step), LED chimney, 9V pocket w/ J4 bay, 9x Ø7.2mm M2.5 insert bosses",
            "Primary_Vendor": "JLCPCB 3D (JLC3DP)",
            "Vendor_SKU": "FAB/3D/chassis.stl",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlc3dp.com/",
            "Notes": "Combine with JLCPCB PCBA shipment. 100% opaque PA12-HP Dyed Black (or Black PETG FDM). Accepts 9x CNC Kitchen TC-M2,5x4 inserts in Ø4.00x5.50mm holes / Ø7.20mm bosses (4x UI UH1-UH4 + 5x Main MH1-MH5).",
        },
        {
            "Section": sec,
            "Item": "Precision Rear LCD Spacer Frame",
            "Designators": "MECH_LCD_CLAMP",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JLC3DP (Custom)",
            "MPN": "lcd-clamp.stl",
            "Description": "PA12-HP Nylon MJF Dyed Black — 4.4mm C-frame spacer seating BuyDisplay ER-TFT024-3 glass against Unified UI PCB F.Cu w/ open FPC/ZIF bay & UH2/UH4 reliefs",
            "Primary_Vendor": "JLCPCB 3D (JLC3DP)",
            "Vendor_SKU": "FAB/3D/lcd-clamp.stl",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlc3dp.com/",
            "Notes": "Order in PA12-HP Dyed Black alongside chassis.stl (live JLC3DP quote at upload). Sandwiched cleanly between ER-TFT024-3 glass back & UI PCB F.Cu.",
        },
        {
            "Section": sec,
            "Item": "Unified Encoder RGB Light Collectors (Glossy)",
            "Designators": "OPT_COL_M, OPT_COL_P1..P4",
            "Qty_Per_Pedal": 5,
            "Order_Qty": 5,
            "Manufacturer": "JLC3DP (Custom)",
            "MPN": "rgb-collector.stl",
            "Description": "8001 Transparent Resin SLA (Sanded + Clear Oil Spray) — Unified 4-leg high-TIR internal light collector w/ compact rectangular tie frame (±8.25x±7.60mm, Ø2.0/1.8mm posts) for all 5 knobs",
            "Primary_Vendor": "JLCPCB 3D (JLC3DP)",
            "Vendor_SKU": "FAB/3D/rgb-collector.stl",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlc3dp.com/",
            "Notes": "FINISH CRITICAL: Sanded + Clear Oil Spray for glossy TIR piping. Single unified size for all 5 knobs! (Combined 10-shell 1-plate shortcut: FAB/3D/rgb-optics-plate.stl).",
        },
        {
            "Section": sec,
            "Item": "Unified 360° RGB Halo Diffuser Rings (Matte Frost)",
            "Designators": "OPT_HALO_M, OPT_HALO_P1..P4",
            "Qty_Per_Pedal": 5,
            "Order_Qty": 5,
            "Manufacturer": "JLC3DP (Custom)",
            "MPN": "rgb-halo.stl",
            "Description": "8001 Transparent Resin SLA (Sanded Matte ONLY — NO Clear Oil!) — Unified Ø19.5x2.8mm (ID 12.2mm) top V-prism diffuser halo shared across all 5 knobs (>=0.805mm SLA walls)",
            "Primary_Vendor": "JLCPCB 3D (JLC3DP)",
            "Vendor_SKU": "FAB/3D/rgb-halo.stl",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlc3dp.com/",
            "Notes": "FINISH CRITICAL: Order Matte/Sanded ONLY — NO Clear Oil Spray! Single unified size for all 5 knobs! (Combined 10-shell 1-plate shortcut: FAB/3D/rgb-optics-plate.stl).",
        },
    ]


def build_pcb_sections(sch_bom: dict[str, list[dict[str, Any]]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate Section C (Main PCB JLCPCB PCBA) and Section D (Unified UI PCB JLCPCB PCBA)."""
    sec_c = "C. Pre-Populated Main PCB (4-Layer Economic Top-Only JLCPCB PCBA)"
    sec_d = "D. Pre-Populated Unified UI PCB (2-Layer Economic Top-Only JLCPCB PCBA)"

    main_rows: list[dict[str, Any]] = [
        {
            "Section": sec_c,
            "Item": "Main PCB Fabrication + Economic Single-Sided Top SMT Assembly",
            "Designators": "PCB_MAIN",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 5,
            "Manufacturer": "JLCPCB",
            "MPN": "scentless-apprentice-main",
            "Description": "4-Layer FR4 (JLC04161H-7628), 1.6mm, ENIG, Matte Black, 81.0x82.5mm w/ 9V battery cutout (5-board fab MOQ / 2-board Economic Top PCBA min)",
            "Primary_Vendor": "JLCPCB",
            "Vendor_SKU": "FAB/PCB/main",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlcpcb.com/",
            "Notes": "Upload scentless-apprentice-main-gerbers.zip + pcba/JLCPCB_BOM_main.csv + pcba/JLCPCB_CPL_main.csv (100% ECONOMIC Top-Side PCBA: 102 Top / 0 Bottom, 49 unique LCSC). U6 (ESP32-A1S V2.3) & J1/J3/J7 (right-angle XH headers) are DNP for hand-soldering.",
        }
    ]
    ui_rows: list[dict[str, Any]] = [
        {
            "Section": sec_d,
            "Item": "Unified UI PCB Fabrication + Economic Single-Sided Top SMT Assembly",
            "Designators": "PCB_UI",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 5,
            "Manufacturer": "JLCPCB",
            "MPN": "scentless-apprentice-ui",
            "Description": "2-Layer FR4, 1.6mm, Matte Black w/ White Silkscreen, 82.0x69.5mm (5-board fab MOQ / 2-board Economic Top-Only PCBA min)",
            "Primary_Vendor": "JLCPCB",
            "Vendor_SKU": "FAB/PCB/ui",
            "Unit_Price_USD": None,
            "Price_Date": "",
            "URL": "https://jlcpcb.com/",
            "Notes": "Upload scentless-apprentice-ui-gerbers.zip + pcba/JLCPCB_BOM_ui.csv + pcba/JLCPCB_CPL_ui.csv (100% ECONOMIC Top-Only PCBA: 75 Top / 0 Bottom, 11 unique LCSC incl. 20x SK6812-EC20, TCA9555PWR, Hirose FH12-50S-0.5SH ZIF, AO3400A). Hand-solder SW1-SW4 smooth + SW5 clicky (F.Cu) & J1/J2 S8B-PH-K-S R/A (B.Cu).",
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
                        "JLCPCB Economic SMT Basic ($0 feeder fee). Order_Qty reflects 2-board PCBA min."
                        if tier == "Basic"
                        else "JLCPCB Economic SMT Extended ($3.00 setup fee/batch; Economic OK). Order_Qty reflects 2-board PCBA min."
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
            "Item": "2.4\" SPI ILI9341 Bare-Glass TFT LCD (No Touch)",
            "Designators": "LCD1",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "BuyDisplay / EastRising",
            "MPN": "ER-TFT024-3",
            "Description": "BuyDisplay ER-TFT024-3 2.4\" 240x320 TFT LCD Bare Glass, ILI9341 4-Wire SPI, 50-Pin 0.5mm FPC, 42.72x59.26x2.60mm (SELECT: No Touch Panel)",
            "Primary_Vendor": "BuyDisplay",
            "Vendor_SKU": "ER-TFT024-3 (No Touch)",
            "Unit_Price_USD": 5.31,
            "Price_Date": "2026-12-24",
            "URL": "https://www.buydisplay.com/color-2-4-inch-tft-lcd-module-display-touch-panel-240x320-dot-serial-spi",
            "Notes": "CRITICAL: Select 'No Touch Panel' ($5.31)! 50-pin FPC folds gently 180° around +Z glass edge into UI PCB J3 (Hirose FH12-50S-0.5SH C202116) with conductors facing DOWN (Pin 1 at Heel-Top).",
        },
        {
            "Section": sec,
            "Item": "Main Rotary Encoder (Clicky 24-Detent, 18T Knurled + Push SW)",
            "Designators": "SW5 (UI DNP)",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Bourns Inc.",
            "MPN": "PEC11R-4220K-S0024",
            "Description": "Rotary Encoder 24 Detents / 24 PPR w/ SPST-NO Push Switch, 20mm 18T Knurled 6.0mm shaft, LB=7.0mm M7 bushing (Left of LCD = ENC0 MAIN)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "PEC11R-4220K-S0024-ND",
            "Unit_Price_USD": 3.08,
            "Price_Date": "2026-12-27",
            "URL": "https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4220K-S0024/6164059",
            "Notes": "18T knurled shaft — 100% compatible with LMS brass adapter sleeve + Pantherkill knob (replaces incompatible D-shaft 4220F!). Mouser alt: 652-PEC11R-4220K-S24. Hand-solder onto UI F.Cu (SW5) & flush-trim TH pins <=0.8mm.",
        },
        {
            "Section": sec,
            "Item": "Param Rotary Encoders (Smooth 0-Detent, 18T Knurled + Push SW)",
            "Designators": "SW1, SW2, SW3, SW4 (UI DNP)",
            "Qty_Per_Pedal": 4,
            "Order_Qty": 4,
            "Manufacturer": "Bourns Inc.",
            "MPN": "PEC11R-4020K-S0024",
            "Description": "Rotary Encoder 0 Detents (Smooth) / 24 PPR w/ SPST-NO Push Switch, 20mm 18T Knurled 6.0mm shaft, LB=7.0mm M7 bushing (Top Row = ENC1-4 P1-P4)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "PEC11R-4020K-S0024-ND",
            "Unit_Price_USD": 2.97,
            "Price_Date": "2026-12-27",
            "URL": "https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4020K-S0024/4499637",
            "Notes": "18T knurled shaft — 100% compatible with LMS brass adapter sleeve + Pantherkill knobs (replaces incompatible D-shaft 4020F!). Mouser alt: 652-PEC11R-4020K-S24. Hand-solder onto UI F.Cu (SW1-SW4) & flush-trim TH pins <=0.8mm.",
        },
        {
            "Section": sec,
            "Item": "Matching Knobs — \"The Pantherkill\" 15mm Matte Black (All 5)",
            "Designators": "KNOB_MAIN, KNOB_P1..P4",
            "Qty_Per_Pedal": 5,
            "Order_Qty": 5,
            "Manufacturer": "Love My Switches",
            "MPN": "The Pantherkill (15mm Matte Black)",
            "Description": "Solid Machined Sandblasted Matte Black Aluminum Knob, 14.9mm OD x 12.7mm H, 1/4\" smooth bore (5 matching knobs for MAIN + P1-P4)",
            "Primary_Vendor": "Love My Switches",
            "Vendor_SKU": "The Pantherkill 15mm Matte Black",
            "Unit_Price_USD": 2.35,
            "Price_Date": "2026-12-24",
            "URL": "https://lovemyswitches.com/sandblasted-black-aluminum-knob-the-pantherkill-1-4-smooth-shaft-15mm-od/",
            "Notes": "Live verified $2.35 ea (4,914 in stock). Unified across all 5 knobs; pairs with 5x Ø19.5mm frosted RGB halos + 1.5mm hex key set screws. Trim encoder shafts ~1.8mm if you prefer flush knob skirt height.",
        },
        {
            "Section": sec,
            "Item": "Brass Shaft Adapter Sleeves (6.0mm Knurled -> 1/4\")",
            "Designators": "SLV1..SLV5",
            "Qty_Per_Pedal": 5,
            "Order_Qty": 5,
            "Manufacturer": "Love My Switches",
            "MPN": "6.0mm-to-1/4in Brass Sleeve",
            "Description": "Split Brass Potentiometer Adapter Sleeve (6.0mm Knurled ID to 6.35mm / 1/4\" OD)",
            "Primary_Vendor": "Love My Switches",
            "Vendor_SKU": "6.0mm to 1/4in Brass Sleeve",
            "Unit_Price_USD": 0.54,
            "Price_Date": "2026-12-24",
            "URL": "https://lovemyswitches.com/potentiometer-adapter-sleeve-6-0mm-knurled-shaft-to-1-4-shaft-adapter/",
            "Notes": "MANDATORY for zero-wobble concentric mounting of all 5x 1/4\" Pantherkill knobs on 18T knurled 6.0mm Bourns PEC11R-4x20K-S0024 shafts.",
        },
        {
            "Section": sec,
            "Item": "Activated LED Rigid Light Pipe (19.05mm / 0.750\")",
            "Designators": "LP1",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Bivar Inc.",
            "MPN": "PLP5-2-750",
            "Description": "Clear Rigid Polycarbonate Press-Fit Panel Light Pipe, 5mm Round Lens, 0.750\" (19.05mm) Length, Ø3.90mm Target Hole (PCN-1081)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "492-1308-ND",
            "Unit_Price_USD": 1.33,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/bivar-inc/PLP5-2-750/2407218",
            "Notes": "Reaches Y=0.00 to -19.05mm (0.88mm above Main PCB D6 SK6812-B). Tayda H2 drilled Ø4.30mm pre-coat (~Ø3.90mm post-coat) matching Bivar PCN-1081 (3.86-3.94mm). Mouser alt: 749-PLP5-2-750.",
        },
        {
            "Section": sec,
            "Item": "Momentary Soft-Touch Footswitch (Pro Primary)",
            "Designators": "FS1",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Lehle",
            "MPN": "SWITCH BTN (Order 3000)",
            "Description": "Silent Momentary SPST-NO Footswitch w/ 103mm Wire Leads, 1M Cycles, 1000N, M12x0.75 (Ø12.5mm Hole H1)",
            "Primary_Vendor": "Thomann US / Amplified Parts",
            "Vendor_SKU": "3000 (EAN 4260142210408)",
            "Unit_Price_USD": 13.40,
            "Price_Date": "2026-12-23",
            "URL": "https://www.thomannmusic.com/lehle_switch_btn.htm",
            "Notes": "Budget drop-in alt ($2.70, exact same Ø12.5mm hole): Love My Switches SPST Momentary Soft-Touch NO (https://lovemyswitches.com/spst-momentary-foot-switch-normally-open-soft-touch/) or Pro-Grade $3.50.",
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
            "Item": "Isolated Switched 9V DC Barrel Jack (5.0A @ 24V, 2.1mm)",
            "Designators": "J_DC",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "Same Sky (Formerly CUI Devices)",
            "MPN": "PJ-011A",
            "Description": "5.0A @ 24VDC Isolated Black PBT 2.1x5.5mm Switched DC Jack (Boss Center-Neg, NC Battery Shunt, M13x1.0, Ø13.60mm Pre-Coat Drill Side B)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "CP-011A-ND",
            "Unit_Price_USD": 2.49,
            "Price_Date": "2026-12-27",
            "URL": "https://www.digikey.com/en/products/detail/same-sky-formerly-cui-devices/PJ-011A/305540",
            "Notes": "REPLACES 0.5A Lumberg NEB/J 21 C! 10x current headroom (5.0A vs ~505mA peak), 100% isolated PBT body, compact 8.9mm rear depth. Mouser alt: 490-PJ-011A ($2.49, 4,381 in stock). Pin 1=Center(-9V GND), Pin 2=NC(BAT+), Pin 3=Sleeve(+9V).",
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
            "Notes": "Mouser alt: 534-233. Black wire (BAT-) wires ONLY to J_IN TRS Ring via J1/J3! Insulate inline splices with 2-3mm heat-shrink.",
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
            "Notes": "Low-stock alert (~22 pcs at DK). High-stock backup (441k+ in stock): 3M SJ-5012 (BLACK), DigiKey SJ5012-0-ND ($0.14 ea / 56-sheet $7.67).",
        },
        {
            "Section": sec,
            "Item": "Brass Heat-Set Inserts M2.5 x 4.0mm Short",
            "Designators": "INS1..INS9",
            "Qty_Per_Pedal": 9,
            "Order_Qty": 100,
            "Manufacturer": "CNC Kitchen",
            "MPN": "TC-M2,5x4",
            "Description": "Lead-Free Double-Knurled Brass Heat-Set Inserts M2.5 x 4.0mm (100-pack; uses 5x Main PCB MH1-MH5 + 4x Unified UI PCB UH1-UH4 = 9/pedal)",
            "Primary_Vendor": "Printed Solid",
            "Vendor_SKU": "TC-M2,5x4 (100-Pack)",
            "Unit_Price_USD": 0.1299,
            "Price_Date": "2026-12-23",
            "URL": "https://www.printedsolid.com/products/cnc-kitchen-threaded-insert?variant=40670885675093",
            "Notes": "100-pack MOQ = $12.99 upfront ($1.17 amortized/pedal). Matches all 9 enlarged Ø4.00x5.50mm pilot holes / Ø7.20mm bosses in FAB/3D/chassis.stl (1.60mm wall).",
        },
        {
            "Section": sec,
            "Item": "Machine Screws M2.5 x 6mm Slotted Pan Head Steel",
            "Designators": "SCR_M25_1..10",
            "Qty_Per_Pedal": 9,
            "Order_Qty": 10,
            "Manufacturer": "Keystone Electronics",
            "MPN": "29301",
            "Description": "M2.5 x 0.45 Slotted Pan Head Machine Screw, 6.0mm Length Below Head, Ø4.8mm Head, Zinc-Plated Steel (5x Main + 4x UI PCB + 1 spare)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "36-29301-ND",
            "Unit_Price_USD": 0.232,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/keystone-electronics/29301/1532984",
            "Notes": "NOTE: Slotted head (bring a flathead screwdriver; Phillips SS alt: McMaster 92005A066). DigiKey qty-10 price = $0.232/ea ($2.32/10). 6mm protrudes 4.4mm past 1.6mm PCB into 5.5mm blind boss hole (+1.1mm margin).",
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
            "URL": "https://www.walmart.com/ip/Sponge-Tape-EVA-Single-Sided-Sealing-Foam-Tape-10M-Length-15mm-Width-1mm-Thick-Black/536546434",
            "Notes": "Fills exact 1.00mm gap between chassis bottom compression rails / 9V battery (Y=-31.0mm) and bottom lid (Y=-32.0mm).",
        },
        {
            "Section": sec,
            "Item": "JST-PH 8-Pin Right-Angle Headers (UI PCB J1 & J2 B.Cu)",
            "Designators": "J1, J2 (UI DNP)",
            "Qty_Per_Pedal": 2,
            "Order_Qty": 2,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "S8B-PH-K-S",
            "Description": "JST-PH 8-Pos 2.00mm Right-Angle Through-Hole Male Header, 4.80mm H (Hand-Soldered on UI PCB Bottom B.Cu for UI Bus J1 & LCD SPI J2)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "455-1725-ND",
            "Unit_Price_USD": 0.33,
            "Price_Date": "2026-12-27",
            "URL": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/S8B-PH-K-S/926632",
            "Notes": "REPLACES OOS/colliding vertical B8B-PH-K-S! 4.80mm mated height clears Main ESP32-A1S by +1.60mm. Solder BOTH on UI B.Cu with cable mouths facing toward toe (-X_cad / +Y_kb). Mouser alt: 306-S8B-PH-K-SLFSN ($0.33).",
        },
        {
            "Section": sec,
            "Item": "JST-XH 5-Pin Right-Angle Header (Main PCB J1 DNP)",
            "Designators": "J1 (Main DNP)",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "S5B-XH-A",
            "Description": "JST-XH 5-Pos 2.50mm Right-Angle Through-Hole Male Header, 6.10mm H (Hand-Soldered on Main PCB F.Cu for 9V DC & Battery Power)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "455-S5B-XH-A-ND",
            "Unit_Price_USD": 0.26,
            "Price_Date": "2026-12-27",
            "URL": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/S5B-XH-A/1651040",
            "Notes": "DNP on JLCPCB so Main PCB qualifies for cheap Economic SMT! Right-angle 6.10mm H clears UI PCB cleanly (vertical B5B-XH-A collided!). Mouth faces heel (+X_cad toward DC jack). Mouser alt: 306-S5B-XH-ALFSN.",
        },
        {
            "Section": sec,
            "Item": "JST-XH 3-Pin Right-Angle Header (Main PCB J3 DNP)",
            "Designators": "J3 (Main DNP)",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "S3B-XH-A-1",
            "Description": "JST-XH 3-Pos 2.50mm Right-Angle Through-Hole Male Header, 6.10mm H (Hand-Soldered on Main PCB F.Cu for Input TRS Jack)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "455-S3B-XH-A-1-ND",
            "Unit_Price_USD": 0.18,
            "Price_Date": "2026-12-27",
            "URL": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/S3B-XH-A-1/1556255",
            "Notes": "Flush-base variant of S3B-XH-A (4,381 in stock at DK; 14,504 at Mouser 306-S3BXHA1LFSN). DNP on JLCPCB for Economic SMT! Right-angle 6.10mm H clears UI PCB cleanly.",
        },
        {
            "Section": sec,
            "Item": "JST-XH 2-Pin Right-Angle Header (Main PCB J7 DNP)",
            "Designators": "J7 (Main DNP)",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "S2B-XH-A",
            "Description": "JST-XH 2-Pos 2.50mm Right-Angle Through-Hole Male Header, 6.10mm H (Hand-Soldered on Main PCB F.Cu for Output TS Jack)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "455-S2B-XH-A-ND",
            "Unit_Price_USD": 0.14,
            "Price_Date": "2026-12-27",
            "URL": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/S2B-XH-A/1651055",
            "Notes": "DNP on JLCPCB for Economic SMT! Right-angle 6.10mm H clears UI PCB & UH3 screw cleanly. Mouth faces toe (-X_cad toward output bay). Mouser alt: 306-S2B-XH-ALFSN.",
        },
        {
            "Section": sec,
            "Item": "JST-PH 8-Pin Genuine Cable Housings (Main J5<->UI J1 & J4<->UI J2)",
            "Designators": "CBL_UI_1..2, CBL_LCD_1..2",
            "Qty_Per_Pedal": 4,
            "Order_Qty": 4,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "PHR-8",
            "Description": "Genuine JST-PH 8-Pos 2.00mm Receptacle Housing (2x for UI Bus J5<->J1 + 2x for LCD SPI J4<->J2; REQUIRED on Mouser if DK 455-1189-ND is OOS)",
            "Primary_Vendor": "Mouser",
            "Vendor_SKU": "306-PHR-8",
            "Unit_Price_USD": 0.11,
            "Price_Date": "2026-12-27",
            "URL": "https://www.mouser.com/en/ProductDetail/JST-Commercial/PHR-8?qs=QpmGXVUTftFo25EHhNEN2w%3D%3D",
            "Notes": "31,972 in stock at Mouser! DigiKey 455-1189-ND is 0 in stock (restocking ~Dec 30). WARNING: NEVER substitute TE 1735447-8 (A100025-ND) — incompatible locking latch & crimp contacts will NOT mate!",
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
            "Notes": "Mates to Main PCB J6 (A2001WR-S-2P / JST-PH 2-pin).",
        },
        {
            "Section": sec,
            "Item": "JST-PH Pre-Crimped 24AWG Jumper Leads (4\" / 102mm)",
            "Designators": "W_PH1..W_PH18",
            "Qty_Per_Pedal": 17,
            "Order_Qty": 18,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "ASPHSPH24K102",
            "Description": "Double-Ended JST-PH Pre-Crimped 24AWG UL1007 Black Leads 4\" (8x J5<->UI J1 + 8x J4<->UI J2 + 1x cut for J6 FS + 1 spare = 36 contacts)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "455-3358-ND",
            "Unit_Price_USD": 0.40,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/ASPHSPH24K102/9918854",
            "Notes": "Zero crimping! Snap into genuine JST PHR-8 (306-PHR-8) STRAIGHT 1-to-1 (Pin 1->Pin 1 .. Pin 8->Pin 8; verify continuity before power-up!). Mouser alt: 306-ASPHSPH24K102 ($0.40).",
        },
        {
            "Section": sec,
            "Item": "JST-XH 5-Pin Cable Housing (Main J1 9V DC & Battery)",
            "Designators": "CBL_PWR",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "XHP-5",
            "Description": "JST-XH 5-Pos 2.50mm Receptacle Housing (Mates Main PCB J1 S5B-XH-A)",
            "Primary_Vendor": "DigiKey",
            "Vendor_SKU": "455-2268-ND",
            "Unit_Price_USD": 0.20,
            "Price_Date": "2026-12-24",
            "URL": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-5/1125486",
            "Notes": "Pinout per FAB/PCB/PINOUT.md: 1=VIN_RAW_IN (+9V sleeve PJ-011A Pin 3), 2=BAT_SW_POS (PJ-011A Pin 2 NC), 3=GND (PJ-011A Pin 1 center), 4=BAT_SW_POS (Bat Red +), 5=BAT_NEG (Bat Black - -> J3 Pin 2).",
        },
        {
            "Section": sec,
            "Item": "JST-XH 3-Pin Cable Housing (Main J3 Input TRS Jack)",
            "Designators": "CBL_IN",
            "Qty_Per_Pedal": 1,
            "Order_Qty": 1,
            "Manufacturer": "JST Sales America Inc.",
            "MPN": "XHP-3",
            "Description": "JST-XH 3-Pos 2.50mm Receptacle Housing (Mates Main PCB J3 S3B-XH-A-1)",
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
            "Description": "JST-XH 2-Pos 2.50mm Receptacle Housing (Mates Main PCB J7 S2B-XH-A)",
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
            "Notes": "Optional workshop supply (skip if you already have 22-24 AWG wire; pre-crimped PH/XH leads already wire J1, J3, J4, J5, J6, J7). Black spool: 2328-24UL1007STRBLA25-ND.",
        },
    ]


# ---------------------------------------------------------------------------
# Distributor Upload Carts (100% live-verified in-stock SKUs ONLY!)
# ---------------------------------------------------------------------------
DIGIKEY_CART: list[dict[str, Any]] = [
    {"dk_pn": "PEC11R-4220K-S0024-ND", "mpn": "PEC11R-4220K-S0024", "qty": 1, "ref": "UI_SW5_ENC0_MAIN_KNURLED", "desc": "Bourns 24-Detent Clicky Rotary Encoder + SW (20mm 18T knurled 6.0mm shaft, Left of LCD)", "price": 3.08, "url": "https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4220K-S0024/6164059"},
    {"dk_pn": "PEC11R-4020K-S0024-ND", "mpn": "PEC11R-4020K-S0024", "qty": 4, "ref": "UI_SW1-SW4_ENC1-4_PARAMS_KNURLED", "desc": "Bourns 0-Detent Smooth Rotary Encoder + SW (20mm 18T knurled 6.0mm shaft, Top Row P1-P4)", "price": 2.97, "url": "https://www.digikey.com/en/products/detail/bourns-inc/PEC11R-4020K-S0024/4499637"},
    {"dk_pn": "CP-011A-ND", "mpn": "PJ-011A", "qty": 1, "ref": "J_DC_SAME_SKY_5A_ISOLATED", "desc": "Same Sky 5.0A @ 24VDC Isolated Black PBT 2.1x5.5mm Switched DC Jack (NC battery switch, M13x1.0)", "price": 2.49, "url": "https://www.digikey.com/en/products/detail/same-sky-formerly-cui-devices/PJ-011A/305540"},
    {"dk_pn": "492-1308-ND", "mpn": "PLP5-2-750", "qty": 1, "ref": "LP1_ACT_LED_LIGHTPIPE_19MM", "desc": "Bivar Clear Rigid Light Pipe 19.05mm (0.750in), 5mm Lens", "price": 1.33, "url": "https://www.digikey.com/en/products/detail/bivar-inc/PLP5-2-750/2407218"},
    {"dk_pn": "36-233-ND", "mpn": "233", "qty": 1, "ref": "BAT_SNAP_9V_KEYSTONE_233", "desc": "Keystone 9V Battery Snap Strap w/ 6in Leads", "price": 0.69, "url": "https://www.digikey.com/en/products/detail/keystone-electronics/233/68726"},
    {"dk_pn": "N145-ND", "mpn": "EN22", "qty": 1, "ref": "BAT1_9V_ALKALINE_ENERGIZER", "desc": "Energizer Industrial 9V Alkaline Battery (optional if bought locally)", "price": 3.53, "url": "https://www.digikey.com/en/products/detail/energizer-battery-company/EN22/704825"},
    {"dk_pn": "455-1725-ND", "mpn": "S8B-PH-K-S", "qty": 2, "ref": "UI_J1_J2_PH8_RA_BCU_HEADERS", "desc": "JST-PH 8-Pin 2.0mm Right-Angle TH Header (UI PCB B.Cu: J1 UI Bus & J2 LCD SPI, 4.8mm H)", "price": 0.33, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/S8B-PH-K-S/926632"},
    {"dk_pn": "455-S5B-XH-A-ND", "mpn": "S5B-XH-A", "qty": 1, "ref": "MAIN_J1_PWR_XH5_RA_HEADER", "desc": "JST-XH 5-Pin 2.5mm Right-Angle TH Header (Main PCB J1 DNP, 6.1mm H clears UI PCB)", "price": 0.26, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/S5B-XH-A/1651040"},
    {"dk_pn": "455-S3B-XH-A-1-ND", "mpn": "S3B-XH-A-1", "qty": 1, "ref": "MAIN_J3_IN_TRS_XH3_RA_HEADER", "desc": "JST-XH 3-Pin 2.5mm Right-Angle TH Header Flush Base (Main PCB J3 DNP, 6.1mm H clears UI PCB)", "price": 0.18, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/S3B-XH-A-1/1556255"},
    {"dk_pn": "455-S2B-XH-A-ND", "mpn": "S2B-XH-A", "qty": 1, "ref": "MAIN_J7_OUT_TS_XH2_RA_HEADER", "desc": "JST-XH 2-Pin 2.5mm Right-Angle TH Header (Main PCB J7 DNP, 6.1mm H clears UI PCB)", "price": 0.14, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/S2B-XH-A/1651055"},
    {"dk_pn": "455-1165-ND", "mpn": "PHR-2", "qty": 1, "ref": "CBL_MAIN_J6_FOOTSWITCH_PH2_HSG", "desc": "JST-PH 2-Pin 2.0mm Receptacle Housing (Footswitch)", "price": 0.10, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/PHR-2/608607"},
    {"dk_pn": "455-3358-ND", "mpn": "ASPHSPH24K102", "qty": 18, "ref": "CBL_PH_PRECRIMP_4IN_16UILCD_1FS_1SPARE", "desc": "JST-PH Pre-Crimped 24AWG Double-Ended Leads 4in (8 UI + 8 LCD + 1 FS cut + 1 spare)", "price": 0.40, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/ASPHSPH24K102/9918854"},
    {"dk_pn": "455-2268-ND", "mpn": "XHP-5", "qty": 1, "ref": "CBL_MAIN_J1_PWR_XH5_HSG", "desc": "JST-XH 5-Pin 2.5mm Receptacle Housing (9V DC & Battery)", "price": 0.20, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-5/1125486"},
    {"dk_pn": "455-2219-ND", "mpn": "XHP-3", "qty": 1, "ref": "CBL_MAIN_J3_IN_TRS_XH3_HSG", "desc": "JST-XH 3-Pin 2.5mm Receptacle Housing (Input TRS Jack)", "price": 0.10, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-3/1651017"},
    {"dk_pn": "455-2266-ND", "mpn": "XHP-2", "qty": 1, "ref": "CBL_MAIN_J7_OUT_TS_XH2_HSG", "desc": "JST-XH 2-Pin 2.5mm Receptacle Housing (Output TS Jack)", "price": 0.10, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/XHP-2/555485"},
    {"dk_pn": "455-3240-ND", "mpn": "ASXHSXH22K152", "qty": 6, "ref": "CBL_XH_PRECRIMP_6IN_CUT_HALF_10LEADS_2SPARE", "desc": "JST-XH Pre-Crimped 22AWG Double-Ended Leads 6in (cut in half = 12 leads)", "price": 0.77, "url": "https://www.digikey.com/en/products/detail/jst-sales-america-inc/ASXHSXH22K152/6684931"},
    {"dk_pn": "36-29301-ND", "mpn": "29301", "qty": 10, "ref": "SCR_M25X6_SLOTTED_5MAIN_4UI_1SPARE", "desc": "Keystone M2.5 x 6mm Slotted Pan Head Steel Machine Screw (5 Main + 4 UI PCB + 1 spare)", "price": 0.232, "url": "https://www.digikey.com/en/products/detail/keystone-electronics/29301/1532984"},
    {"dk_pn": "RP968-ND", "mpn": "RBS-1BK", "qty": 4, "ref": "FEET1-4_RUBBER_BUMPER_0.5IN_MOQ1", "desc": "Essentra 0.50in Black Cylindrical Rubber Bumper Feet (MOQ 1; backup: 3M SJ5012-0-ND)", "price": 0.23, "url": "https://www.digikey.com/en/products/detail/essentra-components/RBS-1BK/1539581"},
]

MOUSER_CART: list[dict[str, Any]] = [
    {"mouser_pn": "306-PHR-8", "mpn": "PHR-8", "qty": 4, "ref": "REQUIRED_CBL_MAIN_J4J5_TO_UI_J1J2_PH8_HSG", "desc": "REQUIRED (if DK 455-1189-ND is OOS): Genuine JST-PH 8-Pin 2.0mm Receptacle Housing (31,972 in stock; 4x for 2 cables)", "price": 0.11, "url": "https://www.mouser.com/en/ProductDetail/JST-Commercial/PHR-8?qs=QpmGXVUTftFo25EHhNEN2w%3D%3D"},
    {"mouser_pn": "490-PJ-011A", "mpn": "PJ-011A", "qty": 1, "ref": "BACKUP_J_DC_SAME_SKY_5A_ISOLATED", "desc": "BACKUP: Same Sky 5.0A @ 24VDC Isolated PBT 2.1x5.5mm Switched DC Jack (4,381 in stock)", "price": 2.49, "url": "https://www.mouser.com/en/ProductDetail/Same-Sky/PJ-011A?qs=WyjlAZoYn51XHL%252BCmu%2FMcg%3D%3D"},
    {"mouser_pn": "306-S8B-PH-K-SLFSN", "mpn": "S8B-PH-K-S(LF)(SN)", "qty": 2, "ref": "BACKUP_UI_J1_J2_PH8_RA_BCU_HEADERS", "desc": "BACKUP: JST-PH 8-Pin 2.0mm Right-Angle TH Header (6,454 in stock)", "price": 0.33, "url": "https://www.mouser.com/ProductDetail/JST-Commercial/S8B-PH-K-SLFSN?qs=QpmGXVUTftFnYhnPf%252Bz1wg%3D%3D"},
    {"mouser_pn": "306-S5B-XH-ALFSN", "mpn": "S5B-XH-A(LF)(SN)", "qty": 1, "ref": "BACKUP_MAIN_J1_PWR_XH5_RA_HEADER", "desc": "BACKUP: JST-XH 5-Pin 2.5mm Right-Angle TH Header (Main J1)", "price": None, "url": "https://www.mouser.com/ProductDetail/JST-Commercial/S5B-XH-ALFSN?qs=QpmGXVUTftFJm7Okp%252B2lFg%3D%3D"},
    {"mouser_pn": "306-S3BXHA1LFSN", "mpn": "S3B-XH-A-1(LF)(SN)", "qty": 1, "ref": "BACKUP_MAIN_J3_IN_TRS_XH3_RA_HEADER", "desc": "BACKUP: JST-XH 3-Pin 2.5mm Right-Angle TH Header Flush Base (Main J3; 14,504 in stock)", "price": 0.18, "url": "https://www.mouser.com/ProductDetail/JST-Commercial/S3B-XH-A-1LFSN?qs=QpmGXVUTftECC8e9QmmPaQ%3D%3D"},
    {"mouser_pn": "306-S2B-XH-ALFSN", "mpn": "S2B-XH-A(LF)(SN)", "qty": 1, "ref": "BACKUP_MAIN_J7_OUT_TS_XH2_RA_HEADER", "desc": "BACKUP: JST-XH 2-Pin 2.5mm Right-Angle TH Header (Main J7)", "price": None, "url": "https://www.mouser.com/c/connectors/?m=JST&q=S2B-XH-A"},
    {"mouser_pn": "652-PEC11R-4220K-S24", "mpn": "PEC11R-4220K-S0024", "qty": 1, "ref": "BACKUP_UI_SW5_ENC0_MAIN_KNURLED", "desc": "BACKUP: Bourns 24-Detent Clicky Rotary Encoder + SW (20mm 18T knurled 6.0mm shaft)", "price": None, "url": "https://www.mouser.com/en/ProductDetail/Bourns/PEC11R-4220K-S0024?qs=Zq5ylnUbLm4cJP8MzrocUw%3D%3D"},
    {"mouser_pn": "652-PEC11R-4020K-S24", "mpn": "PEC11R-4020K-S0024", "qty": 4, "ref": "BACKUP_UI_SW1-SW4_ENC1-4_PARAMS_KNURLED", "desc": "BACKUP: Bourns 0-Detent Smooth Rotary Encoder + SW (20mm 18T knurled 6.0mm shaft)", "price": None, "url": "https://www.mouser.com/ProductDetail/Bourns/PEC11R-4020K-S0024?qs=Zq5ylnUbLm7F7TcQMKQAfQ%3D%3D"},
    {"mouser_pn": "749-PLP5-2-750", "mpn": "PLP5-2-750", "qty": 1, "ref": "BACKUP_LP1_ACT_LED_LIGHTPIPE_19MM", "desc": "BACKUP: Bivar Clear Rigid Light Pipe 19.05mm (0.750in), 5mm Lens", "price": None, "url": "https://www.mouser.com/ProductDetail/Bivar/PLP5-2-750?qs=6qR8IwHvvodJcjz2YNlc0A%3D%3D"},
    {"mouser_pn": "534-233", "mpn": "233", "qty": 1, "ref": "BACKUP_BAT_SNAP_9V_KEYSTONE_233", "desc": "BACKUP: Keystone 9V Battery Snap Strap w/ 6in Leads", "price": None, "url": "https://www.mouser.com/ProductDetail/Keystone-Electronics/233?qs=jLI%2FJnmL0oAUrX2AwUR7sw%3D%3D"},
    {"mouser_pn": "306-ASPHSPH24K102", "mpn": "ASPHSPH24K102", "qty": 18, "ref": "BACKUP_CBL_PH_PRECRIMP_4IN", "desc": "BACKUP: JST-PH Pre-Crimped 24AWG Double-Ended Leads 4in", "price": 0.40, "url": "https://www.mouser.com/ProductDetail/JST-Commercial/ASPHSPH24K102?qs=QpmGXVUTftEPACXqWOB9ig%3D%3D"},
    {"mouser_pn": "306-XHP-5", "mpn": "XHP-5", "qty": 1, "ref": "BACKUP_CBL_MAIN_J1_PWR_XH5_HSG", "desc": "BACKUP: JST-XH 5-Pin 2.5mm Receptacle Housing (9V DC & Battery)", "price": None, "url": "https://www.mouser.com/en/ProductDetail/JST-Commercial/XHP-5?qs=QpmGXVUTftFWFYWMIpK8uw%3D%3D"},
    {"mouser_pn": "306-XHP-3", "mpn": "XHP-3", "qty": 1, "ref": "BACKUP_CBL_MAIN_J3_IN_TRS_XH3_HSG", "desc": "BACKUP: JST-XH 3-Pin 2.5mm Receptacle Housing (Input TRS Jack)", "price": None, "url": "https://www.mouser.com/en/ProductDetail/JST-Commercial/XHP-3?qs=QpmGXVUTftE%252BdE9WcWZI0w%3D%3D"},
    {"mouser_pn": "306-XHP-2", "mpn": "XHP-2", "qty": 1, "ref": "BACKUP_CBL_MAIN_J7_OUT_TS_XH2_HSG", "desc": "BACKUP: JST-XH 2-Pin 2.5mm Receptacle Housing (Output TS Jack)", "price": None, "url": "https://www.mouser.com/en/ProductDetail/JST-Commercial/XHP-2?qs=QpmGXVUTftGT4osVcj8ZRw%3D%3D"},
    {"mouser_pn": "306-ASXHSXH22K152", "mpn": "ASXHSXH22K152", "qty": 6, "ref": "BACKUP_CBL_XH_PRECRIMP_6IN", "desc": "BACKUP: JST-XH Pre-Crimped 22AWG Double-Ended Leads 6in (cut in half = 12 leads)", "price": None, "url": "https://www.mouser.com/en/ProductDetail/JST-Commercial/ASXHSXH22K152?qs=ZcfC38r4PotCtS%2FBSUvSgA%3D%3D"},
    {"mouser_pn": "502-12B", "mpn": "12B", "qty": 1, "ref": "OPT_ALT_J_IN_SWITCHCRAFT_12B_TRS", "desc": "OPTIONAL ALT: Switchcraft 12B 1/4in Stereo TRS Input Jack (heavy-duty alt to Lumberg KLB 3)", "price": 4.80, "url": "https://www.mouser.com/en/c/connectors/?series=Littel-Jax"},
    {"mouser_pn": "502-11", "mpn": "11", "qty": 1, "ref": "OPT_ALT_J_OUT_SWITCHCRAFT_11_TS", "desc": "OPTIONAL ALT: Switchcraft 11 1/4in Mono TS Output Jack (heavy-duty alt to Lumberg KLBM 3)", "price": 4.10, "url": "https://www.mouser.com/en/c/connectors/?series=Littel-Jax"},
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
# Styled 6-Sheet Excel Workbook (Live Formulas + Cached OOXML Values!)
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


def populate_bom_sheet(
    ws,
    rows: list[dict[str, Any]],
    cached_cells: dict[str, int | float | str],
    include_section: bool = True,
) -> int:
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

    sum_qty1 = 0
    sum_qty_ord = 0
    sum_ext = 0.0

    for idx, r in enumerate(rows, start=1):
        rn = idx + 1
        sum_qty1 += r["Qty_Per_Pedal"]
        sum_qty_ord += r["Order_Qty"]
        uprice = r["Unit_Price_USD"]
        if uprice is not None:
            ext_val = round(r["Order_Qty"] * uprice, 6)
            sum_ext += ext_val
            cached_cells[f"{ext_let}{rn}"] = round(ext_val, 4)
        else:
            cached_cells[f"{ext_let}{rn}"] = ""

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
            uprice,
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
    cached_cells[f"{qty1_let}{tot_row}"] = sum_qty1
    cached_cells[f"{qty_ord_let}{tot_row}"] = sum_qty_ord
    cached_cells[f"{ext_let}{tot_row}"] = round(sum_ext, 4)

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


def inject_cached_formula_values(
    xlsx_path: Path,
    sheet_cached_map: dict[str, dict[str, int | float | str]],
    sheet_order: list[str],
) -> None:
    """Write OOXML cached <v> values alongside every <f> formula cell so data_only=True readers get exact numbers."""
    ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ET.register_namespace("", ns_main)
    tag_c = f"{{{ns_main}}}c"
    tag_f = f"{{{ns_main}}}f"
    tag_v = f"{{{ns_main}}}v"

    # Map sheet index (1-based) to sheet xml path
    sheet_file_to_cache = {
        f"xl/worksheets/sheet{idx}.xml": sheet_cached_map.get(name, {})
        for idx, name in enumerate(sheet_order, start=1)
    }

    tmp_path = xlsx_path.with_suffix(".xlsx.tmp")
    with zipfile.ZipFile(xlsx_path, "r") as zin, zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename in sheet_file_to_cache:
                cache = sheet_file_to_cache[item.filename]
                root = ET.fromstring(data)
                for c_el in root.iter(tag_c):
                    f_el = c_el.find(tag_f)
                    if f_el is None:
                        continue
                    coord = c_el.attrib.get("r", "")
                    if coord not in cache:
                        raise RuntimeError(f"Missing cached value for formula cell {item.filename}!{coord}")
                    val = cache[coord]
                    old_v = c_el.find(tag_v)
                    if old_v is not None:
                        c_el.remove(old_v)
                    v_el = ET.Element(tag_v)
                    if isinstance(val, str):
                        c_el.attrib["t"] = "str"
                        v_el.text = val
                    else:
                        c_el.attrib.pop("t", None)
                        v_el.text = str(val)
                    c_el.append(v_el)
                data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            zout.writestr(item, data)
    tmp_path.replace(xlsx_path)

    # Verify with openpyxl in BOTH formula mode and data_only mode (zero errors, zero uncached numeric formulas)
    wb_f = openpyxl.load_workbook(xlsx_path, data_only=False)
    wb_v = openpyxl.load_workbook(xlsx_path, data_only=True)
    bad_tokens = ("#REF!", "#VALUE!", "#NAME?", "#DIV/0!", "#N/A", "#NUM!")
    for sname in wb_f.sheetnames:
        ws_f = wb_f[sname]
        ws_v = wb_v[sname]
        for row in ws_f.iter_rows():
            for cf in row:
                cv = ws_v[cf.coordinate]
                if isinstance(cv.value, str) and any(tok in cv.value for tok in bad_tokens):
                    raise RuntimeError(f"Excel error {cv.value!r} in {sname}!{cf.coordinate}")
                if isinstance(cf.value, str) and cf.value.startswith("="):
                    expected = sheet_cached_map[sname][cf.coordinate]
                    if expected == "":
                        assert cv.value in (None, ""), f"Expected blank cached string at {sname}!{cf.coordinate}, got {cv.value!r}"
                    else:
                        assert isinstance(cv.value, (int, float)), (
                            f"Expected cached number at {sname}!{cf.coordinate}, got {cv.value!r}"
                        )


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

    sheet_order = [
        "Summary & Cost",
        "Full Master BOM",
        "Off-Board Order Sheet",
        "Main PCBA (LCSC)",
        "UI PCBA (LCSC)",
        "Vendor Split",
    ]
    sheet_cached: dict[str, dict[str, int | float | str]] = {name: {} for name in sheet_order}

    # Populate Full Master BOM, Off-Board, Main PCBA, UI PCBA
    last_m_row = populate_bom_sheet(ws_master, all_rows, sheet_cached["Full Master BOM"], include_section=True)
    autofit_columns(ws_master, {1: 38, 2: 34, 3: 26, 8: 46, 14: 34, 15: 48})

    populate_bom_sheet(ws_off, offboard_rows, sheet_cached["Off-Board Order Sheet"], include_section=True)
    autofit_columns(ws_off, {1: 38, 2: 34, 3: 22, 8: 48, 14: 34, 15: 50})

    populate_bom_sheet(ws_main, main_rows, sheet_cached["Main PCBA (LCSC)"], include_section=False)
    autofit_columns(ws_main, {1: 28, 2: 30, 7: 48, 13: 34, 14: 46})

    populate_bom_sheet(ws_ui, ui_rows, sheet_cached["UI PCBA (LCSC)"], include_section=False)
    autofit_columns(ws_ui, {1: 28, 2: 30, 7: 48, 13: 34, 14: 46})

    # ------------------------------------------------------------------
    # Sheet 6: Vendor Split (DigiKey Cart + Mouser Required/Backup Cart)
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

    v_cache = sheet_cached["Vendor Split"]
    rn = 1
    dk_qty_sum = 0
    dk_ext_sum = 0.0
    for item in DIGIKEY_CART:
        rn += 1
        dk_qty_sum += item["qty"]
        p = item["price"]
        if p is not None:
            ev = round(item["qty"] * p, 4)
            dk_ext_sum += ev
            v_cache[f"H{rn}"] = ev
        else:
            v_cache[f"H{rn}"] = ""
        ws_vsplit.append(
            [
                "DigiKey (Primary — digikey-upload.csv)",
                item["dk_pn"],
                item["mpn"],
                item["qty"],
                item["ref"],
                item["desc"],
                p,
                f'=IF(ISNUMBER(G{rn}), D{rn}*G{rn}, "")',
                item["url"],
            ]
        )
    dk_end = rn
    rn += 1
    ws_vsplit.append(["SUBTOTAL: DigiKey Primary Cart", "", "", f"=SUM(D2:D{dk_end})", "Upload BOM/digikey-upload.csv (18 SKUs)", "", "", f"=SUM(H2:H{dk_end})", ""])
    v_cache[f"D{rn}"] = dk_qty_sum
    v_cache[f"H{rn}"] = round(dk_ext_sum, 4)
    dk_sub_row = rn

    mou_start = rn + 1
    mou_qty_sum = 0
    mou_ext_sum = 0.0
    for item in MOUSER_CART:
        rn += 1
        mou_qty_sum += item["qty"]
        p = item["price"]
        if p is not None:
            ev = round(item["qty"] * p, 4)
            mou_ext_sum += ev
            v_cache[f"H{rn}"] = ev
        else:
            v_cache[f"H{rn}"] = ""
        ws_vsplit.append(
            [
                "Mouser (Line 1 REQUIRED PHR-8 + Backup — mouser-upload.csv)",
                item["mouser_pn"],
                item["mpn"],
                item["qty"],
                item["ref"],
                item["desc"],
                p,
                f'=IF(ISNUMBER(G{rn}), D{rn}*G{rn}, "")',
                item["url"],
            ]
        )
    mou_end = rn
    rn += 1
    ws_vsplit.append(["SUBTOTAL: Mouser Cart (Order Line 1 Only w/ DigiKey)", "", "", f"=SUM(D{mou_start}:D{mou_end})", "Line 1 (4x 306-PHR-8 = $0.44) REQUIRED if DK 455-1189-ND is OOS; rest backup", "", "", f"=SUM(H{mou_start}:H{mou_end})", ""])
    v_cache[f"D{rn}"] = mou_qty_sum
    v_cache[f"H{rn}"] = round(mou_ext_sum, 4)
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
    autofit_columns(ws_vsplit, {1: 42, 5: 40, 6: 54, 9: 42})

    # ------------------------------------------------------------------
    # Sheet 1: Summary & Cost (Dynamic SUMIF / COUNTIFS from Full Master BOM)
    # ------------------------------------------------------------------
    s_cache = sheet_cached["Summary & Cost"]
    ws_sum.merge_cells("A1:F1")
    tcell = ws_sum["A1"]
    tcell.value = "Scentless Apprentice V3.1 — Master BOM & Prototype #1 Cost Rollup"
    tcell.font = Font(name="Calibri", size=14, bold=True, color=WHITE)
    tcell.fill = PatternFill("solid", fgColor=NAVY)
    tcell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_sum.row_dimensions[1].height = 30

    ws_sum.merge_cells("A2:F2")
    scell = ws_sum["A2"]
    scell.value = (
        "Synced 1:1 with FAB/PCB/schematics_bom.json (106 Main + 82 UI = 188 PCB instances; 177 Economic Top-Only SMT "
        "[102 Main + 75 UI] + 11 hand-soldered DNP), FAB/3D/ (4 unified watertight STLs + 10-shell plate), and "
        "CAD/TAYDA_DRILL_AND_UV_GUIDE.md (32 CNC features). Live-verified prices (2026-12-27) with cached formula values."
    )
    scell.font = Font(name="Calibri", size=9.5, italic=True, color="334E68")
    scell.fill = PatternFill("solid", fgColor=ICE)
    scell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
    ws_sum.row_dimensions[2].height = 28

    ws_sum.append([])
    ws_sum.append(["BOM Section", "Lines", "Parts / Pedal", "Verified Order Outlay (USD)", "Order Qty (Incl. MOQ/Spares)", "Unpriced / Quote Lines"])
    style_header_row(ws_sum, 4, 6, SLATE)

    sections = [
        "A. Enclosure & CNC/UV Services (Tayda)",
        "B. 3D-Printed Brackets & Clear SLA RGB Optics (JLCPCB 3D)",
        "C. Pre-Populated Main PCB (4-Layer Economic Top-Only JLCPCB PCBA)",
        "D. Pre-Populated Unified UI PCB (2-Layer Economic Top-Only JLCPCB PCBA)",
        "E. Off-Board Hardware & External Modules (User Installs)",
    ]
    sec_tot_b = sec_tot_c = sec_tot_e = sec_tot_f = 0
    sec_tot_d = 0.0
    for i, sec in enumerate(sections, start=1):
        rn_s = 4 + i
        s_rows = [r for r in all_rows if r["Section"] == sec]
        cnt = len(s_rows)
        q1 = sum(r["Qty_Per_Pedal"] for r in s_rows)
        qo = sum(r["Order_Qty"] for r in s_rows)
        outlay = round(sum(r["Order_Qty"] * r["Unit_Price_USD"] for r in s_rows if r["Unit_Price_USD"] is not None), 4)
        unp = sum(1 for r in s_rows if r["Unit_Price_USD"] is None)
        sec_tot_b += cnt
        sec_tot_c += q1
        sec_tot_d += outlay
        sec_tot_e += qo
        sec_tot_f += unp

        s_cache[f"B{rn_s}"] = cnt
        s_cache[f"C{rn_s}"] = q1
        s_cache[f"D{rn_s}"] = outlay
        s_cache[f"E{rn_s}"] = qo
        s_cache[f"F{rn_s}"] = unp

        ws_sum.append(
            [
                sec,
                f"=COUNTIF('Full Master BOM'!$A$2:$A${last_m_row}, A{rn_s})",
                f"=SUMIF('Full Master BOM'!$A$2:$A${last_m_row}, A{rn_s}, 'Full Master BOM'!$D$2:$D${last_m_row})",
                f"=SUMIF('Full Master BOM'!$A$2:$A${last_m_row}, A{rn_s}, 'Full Master BOM'!$L$2:$L${last_m_row})",
                f"=SUMIF('Full Master BOM'!$A$2:$A${last_m_row}, A{rn_s}, 'Full Master BOM'!$E$2:$E${last_m_row})",
                f"=COUNTIFS('Full Master BOM'!$A$2:$A${last_m_row}, A{rn_s}, 'Full Master BOM'!$K$2:$K${last_m_row}, \"\")",
            ]
        )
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
    s_cache[f"B{tot_s_row}"] = sec_tot_b
    s_cache[f"C{tot_s_row}"] = sec_tot_c
    s_cache[f"D{tot_s_row}"] = round(sec_tot_d, 4)
    s_cache[f"E{tot_s_row}"] = sec_tot_e
    s_cache[f"F{tot_s_row}"] = sec_tot_f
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

    dk_sub = sum(i["price"] * i["qty"] for i in DIGIKEY_CART)
    vendor_rows = [
        ("DigiKey", f"Upload BOM/digikey-upload.csv (18 in-stock SKUs = ${dk_sub:.2f} core + optional $15.01 24AWG wire spool)"),
        ("Mouser", "REQUIRED 4x genuine JST 306-PHR-8 ($0.44 if DK 455-1189-ND is OOS) + optional $2.52 spare lid screws & backups"),
        ("Love My Switches", "5x 'The Pantherkill' knobs ($2.35 ea), 5x brass sleeves ($0.54 ea), Lumberg KLB 3 & KLBM 3 jacks (DC jack moved to DK!)"),
        ("Tayda Electronics", "Box Tool Dashboard (A-5880 + A-5164-CST-DR1 [32 features: J_DC Ø13.6, W_USB 13.4x7.9, H2 Ø4.3] + UV1; +~$3 cutout fee)"),
        ("BuyDisplay", "ER-TFT024-3 2.4in Bare-Glass SPI TFT LCD — SELECT: No Touch Panel ($5.31)"),
        ("Thomann US / Amplified Parts", "Lehle SWITCH BTN ($13.40) — or $2.70 LMS Soft-Touch drop-in"),
        ("Printed Solid", "CNC Kitchen TC-M2,5x4 100-pack ($12.99 upfront; uses 9/pedal in Ø4.0x5.5mm / Ø7.2mm bosses)"),
        ("JLCPCB / LCSC", "100% Economic Top-Only SMT parts (2-board min: 102 Main + 75 UI); passives & Extended fees quoted in JLCPCB cart"),
        ("JLCPCB", "4-Layer Main PCB + 2-Layer Unified UI PCB fab & Economic Single-Sided Top PCBA (live quote)"),
        ("JLCPCB 3D (JLC3DP)", "4 unified STLs (PA12-HP Black MJF + 5x 8001 Glossy Collectors + 5x Ø19.5mm Matte Halos; live quote)"),
        ("AliExpress / TinyTronics", "ESP32-A1S V2.3 ES8388 external (~$10-$15/ea; order 2)"),
        ("Walmart / Hardware", "1.0mm self-adhesive closed-cell EPDM anti-rattle foam strip"),
    ]
    for idx, (vn, vnote) in enumerate(vendor_rows, start=1):
        rr = v_hdr_r + idx
        v_rows = [r for r in all_rows if r["Primary_Vendor"] == vn]
        s_cache[f"B{rr}"] = len(v_rows)
        s_cache[f"C{rr}"] = sum(r["Order_Qty"] for r in v_rows)
        s_cache[f"D{rr}"] = round(sum(r["Order_Qty"] * r["Unit_Price_USD"] for r in v_rows if r["Unit_Price_USD"] is not None), 4)
        s_cache[f"E{rr}"] = sum(1 for r in v_rows if r["Unit_Price_USD"] is None)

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
        "1. BOTH PCBs Qualify for Cheap ECONOMIC Top-Only PCBA! Select 'Economic' + 'Assemble top side' for BOTH Main (102 Top / 0 Bottom; U6 & J1/J3/J7 DNP) & UI (75 Top / 0 Bottom; SW1-5 & J1/J2 DNP).",
        "2. Genuine JST PHR-8 (4x Mouser 306-PHR-8, $0.44): REQUIRED if DigiKey 455-1189-ND is still OOS. NEVER use TE 1735447-8 (A100025-ND) — incompatible latch & contacts!",
        "3. Knurled Encoders & 5A DC Jack: Uses 18T knurled Bourns PEC11R-4x20K-S0024 (compatible w/ LMS brass sleeves + Pantherkill) and Same Sky PJ-011A 5A isolated DC jack (DK CP-011A-ND, Ø13.60mm Tayda drill).",
        "4. ESP32-A1S (U6) & BuyDisplay LCD: Source ESP32-A1S V2.3 (ES8388 codec — NEVER AC101!) externally; order BuyDisplay ER-TFT024-3 with 'No Touch Panel' ($5.31).",
        "5. JLC3DP Clear SLA Finishes: Order rgb-collector.stl (Qty 5) with 'Sanded + Clear Oil Spray' (glossy TIR); order rgb-halo.stl (Qty 5, Ø19.5x2.8mm) with 'Sanded Matte ONLY (NO Oil!)'.",
    ]
    for offset, msg in enumerate(alerts):
        ar = alert_start + offset
        ws_sum.merge_cells(start_row=ar, start_column=1, end_row=ar, end_column=6)
        ac = ws_sum.cell(row=ar, column=1, value=msg)
        ac.fill = PatternFill("solid", fgColor=WARN_BG)
        ac.font = Font(name="Calibri", size=10, bold=(offset == 0), color=WARN_FG)
        ac.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
        ws_sum.row_dimensions[ar].height = 20

    autofit_columns(ws_sum, {1: 54, 2: 12, 3: 15, 4: 24, 5: 24, 6: 62})
    wb.save(path)
    inject_cached_formula_values(path, sheet_cached, sheet_order)


def main() -> None:
    BOM_DIR.mkdir(parents=True, exist_ok=True)
    sch_bom = json.loads(SCH_BOM_PATH.read_text(encoding="utf-8"))

    # Strict verification against locked schematics_bom.json
    assert len(sch_bom["main"]) == 106, f"Expected 106 Main PCB parts, got {len(sch_bom['main'])}"
    assert len(sch_bom["ui"]) == 82, f"Expected 82 UI PCB parts, got {len(sch_bom['ui'])}"

    sec_a = build_section_a_enclosure()
    sec_b = build_section_b_3d()
    sec_c, sec_d = build_pcb_sections(sch_bom)
    sec_e = build_section_e_offboard()

    # Check exact SMT instance totals (exclude fab line [0])
    assert sum(r["Qty_Per_Pedal"] for r in sec_c[1:]) == 102, f"Main PCB SMT count mismatch: {sum(r['Qty_Per_Pedal'] for r in sec_c[1:])}"
    assert sum(r["Qty_Per_Pedal"] for r in sec_d[1:]) == 75, f"UI PCB SMT count mismatch: {sum(r['Qty_Per_Pedal'] for r in sec_d[1:])}"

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
    outlay_core_verified = sum(
        (r["Unit_Price_USD"] or 0.0) * r["Order_Qty"]
        for r in all_rows
        if r["Unit_Price_USD"] is not None and r["Designators"] not in ("WIRE_24AWG", "SCR_LID_SPARE")
    )
    outlay_verified = sum((r["Unit_Price_USD"] or 0.0) * r["Order_Qty"] for r in all_rows if r["Unit_Price_USD"] is not None)
    dk_total = sum(i["price"] * i["qty"] for i in DIGIKEY_CART)
    dk_1pedal = sum(
        (r["Unit_Price_USD"] or 0.0) * r["Qty_Per_Pedal"]
        for r in all_rows
        if r["Primary_Vendor"] == "DigiKey" and r["Designators"] != "WIRE_24AWG"
    )
    mouser_req = sum(
        (r["Unit_Price_USD"] or 0.0) * r["Order_Qty"]
        for r in all_rows
        if r["Primary_Vendor"] == "Mouser" and r["Designators"] != "SCR_LID_SPARE"
    )
    lms_total = sum(r["Unit_Price_USD"] * r["Order_Qty"] for r in all_rows if r["Primary_Vendor"] == "Love My Switches")
    tayda_total = sum(r["Unit_Price_USD"] * r["Order_Qty"] for r in all_rows if r["Primary_Vendor"] == "Tayda Electronics")
    bd_total = sum(r["Unit_Price_USD"] * r["Order_Qty"] for r in all_rows if r["Primary_Vendor"] == "BuyDisplay")
    lcsc_1pedal = sum((r["Unit_Price_USD"] or 0.0) * r["Qty_Per_Pedal"] for r in all_rows if r["Primary_Vendor"] == "JLCPCB / LCSC")
    lcsc_2board = sum((r["Unit_Price_USD"] or 0.0) * r["Order_Qty"] for r in all_rows if r["Primary_Vendor"] == "JLCPCB / LCSC")
    lcsc_unpriced = sum(1 for r in all_rows if r["Primary_Vendor"] == "JLCPCB / LCSC" and r["Unit_Price_USD"] is None)
    print(f"Master BOM: {len(all_rows)} lines (A={len(sec_a)}, B={len(sec_b)}, C={len(sec_c)} [{len(sec_c)-1} LCSC / 102 SMT], D={len(sec_d)} [{len(sec_d)-1} LCSC / 75 SMT], E={len(sec_e)})")
    print(f"DigiKey upload CSV: {len(DIGIKEY_CART)} lines, 1-pedal = ${dk_1pedal:.2f}, order subtotal = ${dk_total:.2f}")
    print(f"Mouser upload CSV:  {len(MOUSER_CART)} lines (Line 1 REQUIRED 4x 306-PHR-8 = ${mouser_req:.2f} + 17 backup/optional lines)")
    print(f"Love My Switches:   ${lms_total:.2f} | Tayda Base: ${tayda_total:.2f} | BuyDisplay: ${bd_total:.2f}")
    print(f"JLCPCB/LCSC priced: ${lcsc_1pedal:.2f} (1-pedal) / ${lcsc_2board:.2f} (2-board min) | unpriced passive lines: {lcsc_unpriced}")
    print(f"Verified 1-pedal core cost (excl. optional wire/spare lid screws & quotes): ${per_pedal_verified:.2f}")
    print(f"Verified Proto #1 core outlay (excl. optional wire/spare lid screws & quotes): ${outlay_core_verified:.2f}")
    print(f"Verified total order outlay (incl. optional wire/spare lid screws; excl. quotes): ${outlay_verified:.2f}")


if __name__ == "__main__":
    main()
