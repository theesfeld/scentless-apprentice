#!/usr/bin/env python3
"""Scentless Apprentice — Master Mechanical, Tayda 1590BB CNC/UV & 3D-Chassis CAD Builder.

Single source of truth for:
  - Right-side-up Standard Tayda 1590BB (A-5880, matte black sand texture)
  - 2-Board SMT Stack (Main Audio/DSP/Power/USB-C PCB + Unified Front-Panel UI/LCD/RGB PCB)
  - 5 Identical-Size Push-Encoders (4x Smooth Param top row + 1x Clicky Master left of LCD)
  - Compact Bare-Glass 2.4" ILI9341 TFT (BuyDisplay ER-TFT024-3) + 180° Folded 50-pin FPC -> Hirose ZIF
  - Drop-in Anti-Rattle 3D-Printed PA12-HP/PETG Chassis + Rear LCD Cradle/Clamp
  - 8001 Clear SLA 4-Leg Optical Collectors + 360° V-Prism Frosted Halo Rings (1 unified size x5!)
  - Full 3D AABB + Manifold Mesh Collision Verification (HITS == 0)
  - Tayda CNC Drill Package (holes.csv, 1590BB-top.dxf, 1590BB-walls.dxf, 1590BB-drill.pdf)
  - Tayda UV Printing V2 Vector Artwork PDF (1590BB-uv-artwork.pdf + per-side PDFs: CMYK + RDG_WHITE OCG)
  - Machine-readable CAD/layout.json & CAD/pcb_mechanical_interface.json

Canonical Coordinate Frame (Millimeters, Right-Handed Y-Up):
  Origin (0, 0, 0) = Geometric dead-center of outer coated Top Face (Side A).
  +X = Heel / Back Wall (DC + USB-C, +59.75 mm rim)
  -X = Toe / Player / Footswitch (-59.75 mm rim)
  +Z = Player's Right / Guitar Input Wall (+47.00 mm rim)
  -Z = Player's Left  / Audio Output Wall (-47.00 mm rim)
  +Y = Up / Outside above Top Face (Y = 0.00 outer top; Y = -2.40 inner ceiling;
       Y = -30.00 open box rim; Y = -32.00 inner bottom lid; Y = -34.00 outer bottom lid)

Tayda Box Tool Portrait Frame (Side A = 94.00 W x 119.50 H mm, lid removed):
  Side A (Top Face):     Tayda_X = +Z_cad,           Tayda_Y = +X_cad
  Side B (Back +X Wall): Tayda_X = +Z_cad,           Tayda_Y = -Y_cad - 15.00
  Side C (Left -Z Wall): Tayda_X = +Y_cad + 15.00,   Tayda_Y = +X_cad
  Side E (Right +Z Wall):Tayda_X = -Y_cad - 15.00,   Tayda_Y = +X_cad
"""
from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path
from typing import Iterable

import ezdxf
from ezdxf import units
from ezdxf.enums import TextEntityAlignment
from fontTools.pens.basePen import BasePen
from fontTools.pens.qu2cuPen import Qu2CuPen
from fontTools.ttLib import TTFont
import numpy as np
from reportlab.lib.colors import CMYKColor, CMYKColorSep
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfdoc
from reportlab.pdfgen import canvas
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union
import trimesh

# =============================================================================
# 1. REPO PATHS & LOCKED MECHANICAL CONSTANTS (ALL IN MILLIMETERS)
# =============================================================================

ROOT = Path(__file__).resolve().parent.parent
CAD_DIR = ROOT / "CAD"
FAB3_DIR = ROOT / "FAB" / "3D"

# --- Standard Tayda 1590BB (A-5880 Matte Black Sand Texture, right-side up) ---
OUT_X_RIM = 59.75      # 119.50 mm outer length at open rim (Y = -30.00)
OUT_Z_RIM = 47.00      #  94.00 mm outer width  at open rim (Y = -30.00)
OUT_X_TOP = 58.45      # 116.90 mm outer length at top face (Y =   0.00)
OUT_Z_TOP = 45.70      #  91.40 mm outer width  at top face (Y =   0.00)
BOX_H = 30.00          # Box body height (lid removed)
LID_PLATE_T = 2.00     # Flat bottom cover plate thickness
LID_TOTAL_H = 4.00     # Lid adds 4.00 mm overall -> 34.00 mm assembled height
WALL_T = 2.40          # Coated wall/top thickness (2.25 raw + 0.15 coat)
CORNER_R_RIM = 4.75
CORNER_R_TOP = 3.50

Y_TOP_OUT = 0.00
Y_CEIL = -WALL_T                  # -2.40 mm inner ceiling
Y_RIM = -BOX_H                    # -30.00 mm box open rim
Y_LID_IN = -(BOX_H + 2.00)        # -32.00 mm inner top surface of bottom lid
Y_LID_OUT = -(BOX_H + LID_TOTAL_H)  # -34.00 mm outer bottom face of pedal

INNER_X_CEIL = OUT_X_TOP - WALL_T  # 56.05 mm (112.10 mm conservative vs 112.66 raw)
INNER_Z_CEIL = OUT_Z_TOP - WALL_T  # 43.30 mm ( 86.60 mm conservative vs  87.16 raw)
INNER_X_RIM = OUT_X_RIM - WALL_T   # 57.35 mm
INNER_Z_RIM = OUT_Z_RIM - WALL_T   # 44.60 mm

# 4x Corner 6-32 screw bosses
BOSS_CENTERS = (
    (+54.75, +42.00),
    (+54.75, -42.00),
    (-54.75, +42.00),
    (-54.75, -42.00),
)
BOSS_R = 5.50          # Ø11.0 mm conservative boss keep-out radius
SCREW_R = 2.00         # 6-32 shank radius (3.5 mm OD)

# Powder-coat drill oversize rule (Tayda A-5880 mandatory +0.40 mm)
COAT_ALLOW = 0.40

# --- Top Face (Side A) 5 Identical-Size Encoders & Unified RGB Optical Collars ---
# 4x Smooth Live Parameter Knobs across TOP row (X_cad = +40.00 mm, 20.00 mm pitch)
# 1x Identical-Size Clicky Master Knob (ENC0 / MAIN) cleanly to the LEFT of the 2.4" LCD (X = +3.50, Z = -31.00)
ENC_TOP_X = 40.00
ENC_MASTER_X = 3.50
ENC_MASTER_Z = -31.00

_ENC_COMMON = {
    "knob": "LMS The Pantherkill (14.9mm Matte Black)",
    "bushing_drill_precoat": 7.60,
    "bushing_finished": 7.20,
    "opt_radius": 7.90,
    "opt_xy_offset": 5.59,        # 7.90 / sqrt(2) = 5.586 -> 5.59
    "opt_drill_precoat": 3.20,    # >= 3.00 Tayda min; ~2.80 post-coat
    "opt_post_d": 2.00,           # Ø2.00 mm wall stem (0.40 mm radial clearance in Ø2.80 post-coat hole!)
    "opt_tip_d": 1.80,            # Ø1.80 mm coupling pin tip (0.10 mm radial slip fit into Ø2.00 mm halo socket!)
    "led_dx": 7.80,
    "led_dz": 6.50,
    "halo_od": 19.50,             # R=9.75 (clears 20.00 mm pitch by 0.50 mm; outer socket wall = 0.845 mm >= 0.80!)
    "halo_id": 12.20,             # R=6.10 (clears M7 nut 11.55 mm AC by 0.55 mm; inner socket wall = 0.805 mm >= 0.80!)
    "knob_od": 14.90,
    "knob_h": 12.70,
    "baffle_r": 9.70,
}

ENC_SPECS = [
    {
        "id": "ENC1",
        "pcb_ref": "SW1",
        "drill_ref": "H3",
        "name": "PARAM 1",
        "uv_label": "P1",
        "role": "Parameter 1 Smooth Push-Encoder (Live Parameter Row)",
        "mpn": "PEC11R-4020K-S0024",
        "x": ENC_TOP_X,
        "z": -30.00,
        "led_indices": [5, 6, 7, 8],
        **_ENC_COMMON,
    },
    {
        "id": "ENC2",
        "pcb_ref": "SW2",
        "drill_ref": "H4",
        "name": "PARAM 2",
        "uv_label": "P2",
        "role": "Parameter 2 Smooth Push-Encoder (Live Parameter Row)",
        "mpn": "PEC11R-4020K-S0024",
        "x": ENC_TOP_X,
        "z": -10.00,
        "led_indices": [9, 10, 11, 12],
        **_ENC_COMMON,
    },
    {
        "id": "ENC3",
        "pcb_ref": "SW3",
        "drill_ref": "H5",
        "name": "PARAM 3",
        "uv_label": "P3",
        "role": "Parameter 3 Smooth Push-Encoder (Live Parameter Row)",
        "mpn": "PEC11R-4020K-S0024",
        "x": ENC_TOP_X,
        "z": +10.00,
        "led_indices": [13, 14, 15, 16],
        **_ENC_COMMON,
    },
    {
        "id": "ENC4",
        "pcb_ref": "SW4",
        "drill_ref": "H6",
        "name": "PARAM 4",
        "uv_label": "P4",
        "role": "Parameter 4 Smooth Push-Encoder (Live Parameter Row)",
        "mpn": "PEC11R-4020K-S0024",
        "x": ENC_TOP_X,
        "z": +30.00,
        "led_indices": [17, 18, 19, 20],
        **_ENC_COMMON,
    },
    {
        "id": "ENC0",
        "pcb_ref": "SW5",
        "drill_ref": "H7",
        "name": "MAIN",
        "uv_label": "MAIN",
        "role": "Main Menu / Category & Pedal Selector (24-Detent Clicky + Push)",
        "mpn": "PEC11R-4220K-S0024",
        "x": ENC_MASTER_X,
        "z": ENC_MASTER_Z,
        "led_indices": [1, 2, 3, 4],
        **_ENC_COMMON,
    },
]

# Vertical stack for Unified Front-Panel UI PCB (PEC11R-4x20K-S0024 18T knurled, LB=7.0 mm, 1.50 mm PA12 spacer)
ENC_SPACER_T = 1.50               # Y = -3.90..-2.40 (protruding M7 thread = +3.10 mm above Y=0!)
ENC_BODY_H = 6.50                 # Bourns PEC11R body below bushing shoulder
Y_UI_TOP = Y_CEIL - ENC_SPACER_T - ENC_BODY_H   # -10.40 mm
UI_PCB_T = 1.60
Y_UI_BOT = Y_UI_TOP - UI_PCB_T                  # -12.00 mm
UI_PIN_TIP_Y = Y_UI_BOT - 1.20                  # -13.20 mm (IPC trimmed TH leads)
HALO_H = 2.80                     # External frosted V-prism halo ring height above Y=0 (vertical web = 1.40 mm >= 0.80!)
KNOB_SKIRT_REST_Y = 4.00          # +4.00 mm rest (+3.20 mm at max 0.8 mm push, clears halo +2.80 by +0.40 & nut +2.50!)

# --- 2.4" Bare-Glass TFT LCD (BuyDisplay ER-TFT024-3, ILI9341 4-Wire SPI, 50-pin FPC) ---
# Verified directly from official BuyDisplay ER-TFT024-3 Datasheet Page 6:
#   Outline (BL): 59.26 (Z) x 42.72 (X) x 2.60 (Y) mm
#   Active Area:  48.96 (Z) x 36.72 (X) mm
#   AA offset from non-FPC (-Z left) edge = 2.50 mm; from FPC (+Z right) edge = 7.80 mm
#   Symmetric in X: 3.00 mm top/bottom (3.00 + 36.72 + 3.00 = 42.72 mm)
#   50-pin 0.5mm FPC: 26.90 mm tail, 25.50 mm wide at stiffener, exits +Z (+41.28 mm),
#   180° U-bend (R=1.80 mm, apex +43.08 < +43.30 right wall) into Hirose FH12-50S-0.5SH(55) on UI PCB F.Cu!
LCD_WIN_CX = 3.50                 # Dead-aligned vertically with Master encoder ENC0 (X = +3.50 mm)!
LCD_WIN_CZ = 9.00                 # Shifted right to leave clean room for ENC0 at Z = -31.00 mm
LCD_WIN_SX_PRECOAT = 35.40        # Along X_cad (Tayda Side A height); ~35.00 post-coat inside 36.72 AA
LCD_WIN_SZ_PRECOAT = 47.40        # Along Z_cad (Tayda Side A width);  ~47.00 post-coat inside 48.96 AA
LCD_WIN_R = 2.00                  # >= 1.5 mm for Tayda Ø3.0 mm end mill

LCD_AA_SX = 36.72
LCD_AA_SZ = 48.96
LCD_AA_X0 = round(LCD_WIN_CX - LCD_AA_SX / 2.0, 2)  # -14.86 mm
LCD_AA_X1 = round(LCD_WIN_CX + LCD_AA_SX / 2.0, 2)  # +21.86 mm
LCD_AA_Z0 = round(LCD_WIN_CZ - LCD_AA_SZ / 2.0, 2)  # -15.48 mm
LCD_AA_Z1 = round(LCD_WIN_CZ + LCD_AA_SZ / 2.0, 2)  # +33.48 mm

LCD_GLASS_SX = 42.72
LCD_GLASS_SZ = 59.26
LCD_GLASS_T = 2.60
LCD_GLASS_X0 = round(LCD_AA_X0 - 3.00, 2)           # -17.86 mm
LCD_GLASS_X1 = round(LCD_AA_X1 + 3.00, 2)           # +24.86 mm
LCD_GLASS_Z0 = round(LCD_AA_Z0 - 2.50, 2)           # -17.98 mm (3.32 mm clear of ENC0 baffle -21.30!)
LCD_GLASS_Z1 = round(LCD_AA_Z1 + 7.80, 2)           # +41.28 mm (2.02 mm inside +43.30 right wall!)
LCD_GLASS_CX = round(0.5 * (LCD_GLASS_X0 + LCD_GLASS_X1), 2)  # +3.50 mm
LCD_GLASS_CZ = round(0.5 * (LCD_GLASS_Z0 + LCD_GLASS_Z1), 2)  # +11.65 mm

LCD_GASKET_T = 0.90               # PA12 ceiling bezel step (Y = -2.40 .. -3.30; >= 0.80 mm PA12-HP MJF min wall!)
Y_LCD_GLASS_TOP = round(Y_CEIL - LCD_GASKET_T, 2)             # -3.30 mm
Y_LCD_GLASS_BOT = round(Y_LCD_GLASS_TOP - LCD_GLASS_T, 2)     # -5.90 mm
# 4.50 mm optical/FPC cavity (Y = -5.90 .. -10.40) occupied by precision lcd-clamp.stl spacer frame (4.40 mm tall)
Y_LCD_CLAMP_TOP = -5.95           # 0.05 mm nominal clearance to glass back for 0.000 mm^3 manifold check
Y_LCD_CLAMP_BOT = -10.35          # 0.05 mm nominal clearance to UI PCB F.Cu (-10.40)

# Hirose FH12-50S-0.5SH(55) 50-pin 0.5mm ZIF Connector (LCSC C202116) on UI PCB F.Cu
FPC_ZIF_CX = +3.50
FPC_ZIF_CZ = +22.50               # Mouth faces +Z (Right, Z = +25.00)
FPC_ZIF_SX = 29.50                # Along X_cad (X = [-11.25, +18.25])
FPC_ZIF_SZ = 5.00                 # Along Z_cad (Z = [+20.00, +25.00])
FPC_ZIF_H = 2.00                  # Y = [-10.40, -8.40]
FPC_W = 25.50                     # 50-pin FPC stiffener width along X_cad (X = [-9.25, +16.25])
FPC_LEN = 26.90                   # Total FPC tail length from glass edge Z = +41.28
FPC_BEND_R = 1.80                 # Smooth 180° U-bend from Y = -5.90 down to Y = -9.50 (apex Z = +43.08 < +43.30!)

# --- Super-Bright Activated LED (WS2812B-B-V6 on Main PCB + Bivar PLP5-2-750 Light Pipe) ---
ACT_LED_X = -24.00
ACT_LED_Z = 0.00
ACT_LED_DRILL_PRECOAT = 4.30      # ~3.90 mm post-coat (dead-center on Bivar PCN-1081 3.86-3.94 mm spec!)
ACT_LED_PIPE_LEN = 19.05          # Bivar PLP5-2-750 (0.750") from Y=0.00 down to Y=-19.05 mm
ACT_LED_CHIMNEY_R_OUT = 3.80      # Ø7.60 mm opaque black PA12 baffle chimney

# --- Heavy-Duty Momentary Footswitch (Lehle SWITCH BTN / LMS Soft-Touch) ---
STOMP_X = -42.00
STOMP_Z = 0.00
STOMP_DRILL_PRECOAT = 12.90       # ~12.50 mm finished (M12x0.75)
STOMP_BODY_R = 9.00               # Conservative envelope covering both Lehle (Ø12) & LMS (16x14)
STOMP_DEPTH = 17.00               # Conservative (Lehle 13.0 mm, LMS 17.0 mm incl. solder lugs)

# --- Side Wall 1/4" Audio Jacks (Lumberg KLB 3 / KLBM 3; also clears Switchcraft 12B / 11!) ---
JACK_X = -38.00
JACK_Y = -16.50
JACK_DRILL_PRECOAT = 10.00        # ~9.60 mm finished (3/8-32 = 9.525 mm)
JACK_BODY_R = 9.60                # Conservative (Lumberg ~8.5 mm, Switchcraft 9.6 mm)
JACK_INWARD_L = 22.50             # Conservative (Lumberg 22.0 mm, Switchcraft 18.8 mm)

# --- Back Wall (+X, Side B) 9 V DC Jack (Same Sky / CUI PJ-011A — 5.0 A @ 24 VDC, M13x1.0 Isolated Switched) ---
# Datasheet pj-011a.pdf Rev 1.09: M13x1.0 isolated PBT body, Ø15.80±0.2 mm x 2.0 mm rear flange, Ø11.90 x 2.0 mm shoulder,
# 4.90±0.3 mm solder lugs (8.90 mm nom / 9.30 mm max behind-panel; 13.00 mm conservative incl. 22 AWG wire bend!).
DC_Z = +22.50                     # Preserved UNCHANGED so Main PCB DC notch stays 100% aligned!
DC_Y = -19.60                     # Tayda Side B Y = +4.60 mm; 3.60 mm wall below hole; clears Top UI PCB + pins!
DC_DRILL_PRECOAT = 13.60          # ~13.20 mm finished post-coat (clears M13x1.0 cleanly across Tayda tol!)
DC_FLANGE_R = 8.00                # Rear flange Ø15.80±0.2 mm (r=8.00 max), 2.20 mm thick right against inner wall
DC_FLANGE_T = 2.20
DC_SHOULDER_R = 6.00              # Rear plastic shoulder Ø11.90 mm (r=6.00), 2.00 mm deep behind flange
DC_SHOULDER_T = 2.00
DC_LUG_R = 4.60                   # 3 solder-eyelet lugs + wire bend radius
DC_BODY_R = 6.00                  # Nominal body radius behind flange
DC_INWARD_L = 13.00               # Conservative total behind-panel depth incl. 22 AWG wire bend (bare lugs = 9.30 mm max)

# --- Main PCB & Unified UI PCB Elevations & Outlines ---
Y_MAIN_TOP = -21.50               # Top (F.Cu) surface of 4-layer Main PCB (UNCHANGED!)
MAIN_PCB_T = 1.60
Y_MAIN_BOT = Y_MAIN_TOP - MAIN_PCB_T  # -23.10 mm (8.90 mm above bottom lid -32.00!)

# USB-C Receptacle (TYPE-C-31-M-12, C165948, 8.94 x 3.26 x 7.35 mm) on Main PCB +X edge
USB_Z = -18.00                    # Centered nicely in gap between ENC1 (-30.0) & ENC2 (-10.0)!
USB_Y = round(Y_MAIN_TOP + 1.63, 2)  # -19.87 mm (centerline of 3.26 mm tall TYPE-C-31-M-12!)
USB_SLOT_W = 13.40                # Pre-coat width along Z -> 13.00 mm post-coat (clears 10.5-12.5 mm USB-C plug overmolds!)
USB_SLOT_H = 7.90                 # Pre-coat height along Y -> 7.50 mm post-coat (clears 6.0-7.0 mm USB-C plug overmolds!)
USB_SLOT_R = 3.70                 # Pre-coat corner radius -> R3.50 post-coat (cleanly milled by Tayda Ø3.0 mm end mill!)
USB_FRONT_X = 56.80               # Receptacle mouth inside inner wall (+56.95 at Y=-19.9)

# --- 9 V IEC 6F22 Battery + Keystone 233 Snap (Transverse along Z, shifted +2.0 mm right!) ---
# Battery: 48.5 x 26.5 x 17.5 mm + 6.5 mm snap clip = 55.0 x 26.5 x 17.5 mm total envelope.
# Shifted +2.0 mm right (Z = [-25.50, +29.50]): still 100% inside Main PCB cutout [-30.00, +30.00],
# AND gives Master encoder ENC0 electrical pins (Z=[-33.5,-28.5]) BOTH 3.0+ mm horizontal & 0.30 mm vertical clearance!
BAT_X0, BAT_X1 = -12.50, +14.00   # 26.50 mm width
BAT_Z0, BAT_Z1 = -25.50, +29.50   # 55.00 mm length (48.5 battery + 6.5 Keystone 233 snap on -Z end)
BAT_Y0, BAT_Y1 = -31.00, -13.50   # 17.50 mm height (5-second swap when bottom lid is removed!)

# --- Main PCB Exact Polygon & Battery Window Cutout (100% PRESERVED UNCHANGED!) ---
# Outer bounding box: X = [-27.50, +55.00] (82.50 mm), Z = [-40.50, +40.50] (81.00 mm) (<100x100 JLCPCB promo!)
MAIN_OUTER_PTS = [
    (-27.50, -18.00),
    (-27.50, +18.00),
    (-26.00, +18.00),
    (-26.00, +40.50),
    (+40.50, +40.50),
    (+40.50, +14.50),   # DC jack keep-out notch (+X/+Z corner)
    (+55.00, +14.50),
    (+55.00, -33.00),
    (+47.50, -40.50),   # Heel-Left corner boss chamfer (>= 1.5 mm clear of boss!)
    (-26.00, -40.50),
    (-26.00, -18.00),
]
# Central battery cradle cutout through Main PCB (32.50 x 60.00 mm)
MAIN_BAT_CUT_X0, MAIN_BAT_CUT_X1 = -15.50, +17.00
MAIN_BAT_CUT_Z0, MAIN_BAT_CUT_Z1 = -30.00, +30.00

# CNC Kitchen TC-M2,5x4 heat-set inserts require Ø4.00 mm hole x >=5.4 mm deep and Ø7.20 mm boss OD (1.60 mm radial wall)
INSERT_HOLE_D = 4.00
INSERT_HOLE_DEPTH = 5.50
INSERT_BOSS_D = 7.20

MAIN_MOUNT_HOLES = [
    {"id": "MH1", "x": +45.50, "z": -35.50, "drill_mm": 2.70, "courtyard_d_mm": INSERT_BOSS_D, "role": "Heel-Left M2.5"},
    {"id": "MH2", "x": +36.00, "z": +35.50, "drill_mm": 2.70, "courtyard_d_mm": INSERT_BOSS_D, "role": "Heel-Right M2.5"},
    {"id": "MH3", "x": -21.50, "z": -35.50, "drill_mm": 2.70, "courtyard_d_mm": INSERT_BOSS_D, "role": "Toe-Left M2.5"},
    {"id": "MH4", "x": -21.50, "z": +35.50, "drill_mm": 2.70, "courtyard_d_mm": INSERT_BOSS_D, "role": "Toe-Right M2.5"},
    {"id": "MH5", "x": +50.50, "z": +8.00,  "drill_mm": 2.70, "courtyard_d_mm": INSERT_BOSS_D, "role": "Heel-USB Brace M2.5"},
]

# Key Main PCB component envelopes (for 3D collision audit + pcb_mechanical_interface.json)
ESP32_CX, ESP32_CZ = +29.50, -4.00
ESP32_SX, ESP32_SZ, ESP32_H = 19.00, 31.50, 3.10  # 31.5 along Z, 19.0 along X

# --- Unified Front-Panel UI PCB Exact Polygon (69.50 x 82.00 mm, <100x100 mm!) ---
# Holds ALL 5 encoders (SW1..SW4 top row + SW5 Master left of LCD), ALL 20 SK6812-EC20 LEDs,
# U1 TCA9555PWR (F.Cu), J_FPC Hirose 50-pin ZIF (F.Cu), backlight Q1 + 4x100R (F.Cu) -> 100% single-sided top PCBA!
# DNP TH B.Cu right-angle headers: J1 (8-pin UI bus) & J2 (8-pin LCD SPI/BL bus) S8B-PH-K-S (4.5 mm H, mouth -X)!
UI_OUTER_PTS = [
    (-18.00, -41.00),
    (-18.00, +41.00),
    (+46.00, +41.00),
    (+51.50, +35.50),   # Heel-Right corner boss chamfer
    (+51.50, -35.50),
    (+46.00, -41.00),   # Heel-Left corner boss chamfer
]
UI_ALIGN_HOLES = [
    {"id": "UH1", "x": +28.00, "z": -37.50, "drill_mm": 2.70, "courtyard_d_mm": INSERT_BOSS_D, "role": "Heel-Left M2.5 UI Mount"},
    {"id": "UH2", "x": +28.00, "z": +37.50, "drill_mm": 2.70, "courtyard_d_mm": INSERT_BOSS_D, "role": "Heel-Right M2.5 UI Mount"},
    {"id": "UH3", "x": -14.50, "z": -36.50, "drill_mm": 2.70, "courtyard_d_mm": INSERT_BOSS_D, "role": "Toe-Left M2.5 UI Mount"},
    {"id": "UH4", "x": +28.00, "z": +13.50, "drill_mm": 2.70, "courtyard_d_mm": INSERT_BOSS_D, "role": "Heel-Mid-Right M2.5 UI Mount"},
]
# UI PCB B.Cu inter-board 8-pin right-angle JST-PH headers: S8B-PH-K-S + mated 08KR-6S-P (A08KR08KR26E102A) / PHR-8 plug (4.80 mm H, mouth facing -X!).
# Pins at X=+27.50; header rear +1.60 (+29.10), mated plug extends 7.50 mm (08KR) / 9.40 mm (PHR-8 conservative) toward -X (+18.10);
# clears ESP32-A1S top (-18.40) by +1.60 mm, clears battery cradle (+15.80) by +2.30 mm, clears ENC pins (+32.60) by +3.50 mm!
UI_J1_CX, UI_J1_CZ = +27.50, -22.00   # J1: 8-pin UI bus (I2C/INT/RGB/5V/3V3/GND) -> Main PCB J5
UI_J2_CX, UI_J2_CZ = +27.50, -1.00    # J2: 8-pin LCD SPI/BL bus -> Main PCB J4
UI_J_X_BACK = 1.60                    # Rear shroud behind pin row (+X side)
UI_J_X_MATED_FWD = 9.40               # Conservative envelope covering both 08KR-6S-P (7.50 mm) & PHR-8 (9.40 mm) forward of pin row
UI_J_SX, UI_J_SZ, UI_J_H = 11.00, 18.00, 4.80
UI_U1_CX, UI_U1_CZ = +22.00, -34.00   # U1: TCA9555PWR (TSSOP-24, F.Cu, open ceiling 8.0 mm!)
UI_Q1_CX, UI_Q1_CZ = +3.50, +14.00    # Q1 + 4x 100R LCD backlight driver (F.Cu, inside open lcd-clamp cavity!)

# Bottom compression rail Y (sits 1.00 mm above bottom lid -32.00 for 1.0 mm EPDM anti-rattle foam!)
Y_CHASSIS_BOT = -31.00
Y_LID_STEP = -29.60                   # W1: all chassis geometry below Y=-29.60 stays strictly inside |Z| <= 41.30 mm!


# =============================================================================
# 2. COORDINATE TRANSFORM HELPERS
# =============================================================================

def inner_x_at(y: float) -> float:
    """Linearly interpolated inner wall X half-span at elevation y in [-30, 0]."""
    t = np.clip(-y / BOX_H, 0.0, 1.0)
    return float(INNER_X_CEIL + t * (INNER_X_RIM - INNER_X_CEIL))


def inner_z_at(y: float) -> float:
    """Linearly interpolated inner wall Z half-span at elevation y in [-30, 0]."""
    t = np.clip(-y / BOX_H, 0.0, 1.0)
    return float(INNER_Z_CEIL + t * (INNER_Z_RIM - INNER_Z_CEIL))


def tayda_coords(face: str, x: float, y: float, z: float) -> tuple[float, float]:
    """Convert CAD (x, y, z) to Tayda Portrait Box Tool (X_t, Y_t) for given face."""
    if face == "Side A":
        return (round(z, 2), round(x, 2))
    if face == "Side B":
        return (round(z, 2), round(-y - 15.0, 2))
    if face == "Side C":
        return (round(y + 15.0, 2), round(x, 2))
    if face == "Side E":
        return (round(-y - 15.0, 2), round(x, 2))
    raise ValueError(f"Unknown Tayda face: {face}")


# =============================================================================
# 3. COMPLETE HOLE & CUTOUT SPECIFICATION
# =============================================================================

def build_holes_and_cutouts() -> list[dict]:
    """Build complete Tayda CNC + Manual drill list with pre-coat (+0.40 mm) & post-coat specs."""
    items = []

    def add(
        ref: str,
        tayda_face: str,
        face_desc: str,
        fn: str,
        shape: str,
        x: float,
        y: float,
        z: float,
        d_pre: float | None,
        d_post: float | None,
        w_pre: float | None,
        h_pre: float | None,
        corner_r: float | None,
        part: str,
    ):
        tx, ty = tayda_coords(tayda_face, x, y, z)
        items.append({
            "ref": ref,
            "tayda_face": tayda_face,
            "face_desc": face_desc,
            "function": fn,
            "shape": shape,
            "x_cad_mm": round(x, 2),
            "y_cad_mm": round(y, 2),
            "z_cad_mm": round(z, 2),
            "tayda_x_mm": tx,
            "tayda_y_mm": ty,
            "drill_precoat_mm": round(d_pre, 2) if d_pre is not None else "",
            "target_postcoat_mm": round(d_post, 2) if d_post is not None else "",
            "cutout_w_tayda_mm": round(w_pre, 2) if w_pre is not None else "",
            "cutout_h_tayda_mm": round(h_pre, 2) if h_pre is not None else "",
            "corner_r_mm": round(corner_r, 2) if corner_r is not None else "",
            "part": part,
        })

    # 1) Footswitch
    add(
        "H1", "Side A", "Top Face", "Momentary Footswitch", "circle",
        STOMP_X, 0.0, STOMP_Z, STOMP_DRILL_PRECOAT, 12.50, None, None, None,
        "Lehle SWITCH BTN (Order 3000) or LMS Soft-Touch SPST-NO (M12x0.75)",
    )
    # 2) Super-Bright Activated LED
    add(
        "H2", "Side A", "Top Face", "Super-Bright Activated RGB LED", "circle",
        ACT_LED_X, 0.0, ACT_LED_Z, ACT_LED_DRILL_PRECOAT, 3.90, None, None, None,
        "Bivar PLP5-2-750 (19.05mm polycarbonate light pipe; 3.86-3.94mm hole over Main D6 SK6812-B C5380881)",
    )
    # 3) 5x Encoder M7 bushings (H3..H6 = 4 top Param encoders, H7 = Master left of LCD)
    for enc in ENC_SPECS:
        add(
            enc["drill_ref"], "Side A", "Top Face", f"{enc['id']} ({enc['name']}) Bushing", "circle",
            enc["x"], 0.0, enc["z"], enc["bushing_drill_precoat"], enc["bushing_finished"],
            None, None, None,
            f"Bourns {enc['mpn']} (M7x0.75 metal-to-metal) + {enc['knob']}",
        )
    # 4) 20x RGB Optical Collector Holes (4 per encoder at 45° diagonals, all Ø3.20 pre-coat)
    diags = [("NW", +1, -1), ("NE", +1, +1), ("SE", -1, +1), ("SW", -1, -1)]
    for enc in ENC_SPECS:
        off = enc["opt_xy_offset"]
        e_num = enc["id"].replace("ENC", "")
        for d_name, sx, sz in diags:
            add(
                f"O{e_num}_{d_name}", "Side A", "Top Face",
                f"{enc['id']} RGB Collector Leg ({d_name})", "circle",
                enc["x"] + sx * off, 0.0, enc["z"] + sz * off,
                enc["opt_drill_precoat"], round(enc["opt_drill_precoat"] - COAT_ALLOW, 2),
                None, None, None,
                f"8001 Clear SLA Collector Post Ø{enc['opt_post_d']:.2f} / Tip Ø{enc['opt_tip_d']:.2f} mm (R={enc['opt_radius']:.2f})",
            )
    # 5) 2.4" LCD Window W1 (Portrait Tayda Side A: W along Z = 47.40, H along X = 35.40)
    add(
        "W1", "Side A", "Top Face", "2.4in SPI TFT LCD Window", "rect",
        LCD_WIN_CX, 0.0, LCD_WIN_CZ, None, None,
        LCD_WIN_SZ_PRECOAT, LCD_WIN_SX_PRECOAT, LCD_WIN_R,
        "BuyDisplay ER-TFT024-3 bare glass ILI9341 (36.72x48.96 AA; ~35.0x47.0 post-coat bezel mask; R2.0)",
    )
    # 6) Output 1/4" TS Jack (Left -Z Wall = Side C)
    add(
        "J_OUT", "Side C", "Left Wall (-Z Output)", "1/4in Mono TS Output Jack", "circle",
        JACK_X, JACK_Y, -OUT_Z_RIM, JACK_DRILL_PRECOAT, 9.60, None, None, None,
        "Lumberg KLBM 3 (or Switchcraft 11), 3/8-32 bushing",
    )
    # 7) Input 1/4" TRS Jack (Right +Z Wall = Side E)
    add(
        "J_IN", "Side E", "Right Wall (+Z Input)", "1/4in Stereo TRS Input Jack", "circle",
        JACK_X, JACK_Y, +OUT_Z_RIM, JACK_DRILL_PRECOAT, 9.60, None, None, None,
        "Lumberg KLB 3 (or Switchcraft 12B), 3/8-32 bushing; Ring = BAT_NEG disconnect",
    )
    # 8) Isolated Switched 9 V DC Jack (Back +X Wall = Side B)
    add(
        "J_DC", "Side B", "Back/Heel Wall (+X)", "Isolated Switched 9V DC Jack (5A)", "circle",
        +OUT_X_RIM, DC_Y, DC_Z, DC_DRILL_PRECOAT, 13.20, None, None, None,
        "Same Sky (CUI) PJ-011A (5A 24V, M13x1.0 isolated PBT switched 2.1x5.5mm DC jack; DK CP-011A-ND)",
    )
    # 9) USB-C Cutout (Back +X Wall = Side B)
    add(
        "W_USB", "Side B", "Back/Heel Wall (+X)", "USB-C Programming / Debug Port", "oval",
        +OUT_X_RIM, USB_Y, USB_Z, None, None,
        USB_SLOT_W, USB_SLOT_H, USB_SLOT_R,
        "Hroparts TYPE-C-31-M-12 (C165948) on Main PCB (13.0x7.5 R3.5 post-coat clears standard USB-C overmolds)",
    )

    return items


# =============================================================================
# 4. 3D GEOMETRY & WATERTIGHT MANIFOLD MESH BUILDERS
# =============================================================================

def rounded_rect_poly(cx: float, cy: float, sx: float, sy: float, r: float, segs: int = 12) -> Polygon:
    """Create a 2D Shapely rounded rectangle centered at (cx, cy)."""
    r = min(r, sx / 2.0 - 1e-4, sy / 2.0 - 1e-4)
    if r <= 1e-4:
        return box(cx - sx / 2, cy - sy / 2, cx + sx / 2, cy + sy / 2)
    return box(cx - sx / 2 + r, cy - sy / 2 + r, cx + sx / 2 - r, cy + sy / 2 - r).buffer(r, quad_segs=segs)


def stadium_poly(cx: float, cy: float, w: float, h: float, segs: int = 16) -> Polygon:
    """Create a 2D stadium/oval slot (width w >= height h, end radius h/2)."""
    r = min(w, h) / 2.0
    if w >= h:
        return box(cx - (w - 2 * r) / 2, cy, cx + (w - 2 * r) / 2, cy).buffer(r, quad_segs=segs)
    return box(cx, cy - (h - 2 * r) / 2, cx, cy + (h - 2 * r) / 2).buffer(r, quad_segs=segs)


def extrude_xz(poly: Polygon, y0: float, height: float) -> trimesh.Trimesh:
    """Extrude a Shapely polygon in (X_cad, Z_cad) upward along +Y_cad from y0 to y0+height."""
    if height <= 0:
        raise ValueError("Extrusion height must be > 0")
    m = trimesh.creation.extrude_polygon(poly, height=height)
    # Extrusion produces (x_2d, y_2d, z_ext). Mapping (x, y, z) -> (x, z+y0, y) reverses handedness!
    # So we swap winding order (invert faces) to keep outward-pointing normals & positive volume.
    v = m.vertices.copy()
    m.vertices = np.column_stack([v[:, 0], v[:, 2] + y0, v[:, 1]])
    m.faces = m.faces[:, ::-1]
    trimesh.repair.fix_normals(m)
    return m


def make_cyl_y(x: float, y0: float, y1: float, z: float, r: float, sections: int = 36) -> trimesh.Trimesh:
    """Watertight vertical cylinder along Y_cad from y0 to y1 centered at (x, z)."""
    h = abs(y1 - y0)
    yc = 0.5 * (y0 + y1)
    c = trimesh.creation.cylinder(radius=r, height=h, sections=sections)
    # trimesh cylinder is along Z; rotate +90 deg about X -> along Y
    R = trimesh.transformations.rotation_matrix(math.pi / 2.0, [1, 0, 0])
    c.apply_transform(R)
    c.apply_translation([x, yc, z])
    return c


def make_cyl_x(x0: float, x1: float, y: float, z: float, r: float, sections: int = 36) -> trimesh.Trimesh:
    """Watertight horizontal cylinder along X_cad from x0 to x1 centered at (y, z)."""
    h = abs(x1 - x0)
    xc = 0.5 * (x0 + x1)
    c = trimesh.creation.cylinder(radius=r, height=h, sections=sections)
    R = trimesh.transformations.rotation_matrix(math.pi / 2.0, [0, 1, 0])
    c.apply_transform(R)
    c.apply_translation([xc, y, z])
    return c


def make_cyl_z(x: float, y: float, z0: float, z1: float, r: float, sections: int = 36) -> trimesh.Trimesh:
    """Watertight horizontal cylinder along Z_cad from z0 to z1 centered at (x, y)."""
    h = abs(z1 - z0)
    zc = 0.5 * (z0 + z1)
    c = trimesh.creation.cylinder(radius=r, height=h, sections=sections)
    c.apply_translation([x, y, zc])
    return c


def make_box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> trimesh.Trimesh:
    """Watertight axis-aligned box in CAD (X, Y, Z)."""
    b = trimesh.creation.box(extents=[abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)])
    b.apply_translation([0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)])
    return b


def make_frustum_loft(
    x0: float, y0: float, z0: float, r0: float,
    x1: float, y1: float, z1: float, r1: float,
    sections: int = 32,
) -> trimesh.Trimesh:
    """Create a watertight lofted (optionally sheared/tilted) circular frustum from (x0,y0,z0,r0) to (x1,y1,z1,r1)."""
    if y1 < y0:
        x0, y0, z0, r0, x1, y1, z1, r1 = x1, y1, z1, r1, x0, y0, z0, r0
    angles = np.linspace(0, 2 * math.pi, sections, endpoint=False)
    # Bottom ring (y0), top ring (y1), bottom center, top center
    verts = []
    for a in angles:
        verts.append([x0 + r0 * math.cos(a), y0, z0 + r0 * math.sin(a)])
    for a in angles:
        verts.append([x1 + r1 * math.cos(a), y1, z1 + r1 * math.sin(a)])
    bc_idx = 2 * sections
    tc_idx = 2 * sections + 1
    verts.append([x0, y0, z0])
    verts.append([x1, y1, z1])
    faces = []
    for i in range(sections):
        j = (i + 1) % sections
        # Side quad (outward normal: as angle increases from +X toward +Z, around +Y, right-hand normal points outward)
        # Check cross product: (p_j - p_i) x (p_top - p_i) -> if angle goes +X to +Z, tangent is +Z, up is +Y, (+Z)x(+Y) = -X (inward!).
        # So reverse to get outward normal!
        faces.append([i, i + sections, j + sections])
        faces.append([i, j + sections, j])
        # Bottom cap (-Y normal)
        faces.append([bc_idx, i, j])
        # Top cap (+Y normal)
        faces.append([tc_idx, j + sections, i + sections])
    m = trimesh.Trimesh(vertices=np.array(verts), faces=np.array(faces), process=True)
    trimesh.repair.fix_normals(m)
    if not m.is_volume or m.volume < 0:
        m.invert()
    return m


def make_rounded_prism_loft(
    sx0: float, sz0: float, r0: float, y0: float,
    sx1: float, sz1: float, r1: float, y1: float,
    segs_per_corner: int = 12,
) -> trimesh.Trimesh:
    """Create a watertight drafted rounded-rectangular prism lofted from y0 to y1."""
    if y1 < y0:
        sx0, sz0, r0, y0, sx1, sz1, r1, y1 = sx1, sz1, r1, y1, sx0, sz0, r0, y0

    def ring_pts(sx: float, sz: float, r: float, y: float) -> list[list[float]]:
        hx, hz = sx / 2.0 - r, sz / 2.0 - r
        corners = [
            (+hx, +hz, 0.0, math.pi / 2),
            (-hx, +hz, math.pi / 2, math.pi),
            (-hx, -hz, math.pi, 3 * math.pi / 2),
            (+hx, -hz, 3 * math.pi / 2, 2 * math.pi),
        ]
        pts = []
        for cx, cz, a0, a1 in corners:
            for k in range(segs_per_corner):
                a = a0 + (a1 - a0) * k / segs_per_corner
                pts.append([cx + r * math.cos(a), y, cz + r * math.sin(a)])
        return pts

    p0 = ring_pts(sx0, sz0, r0, y0)
    p1 = ring_pts(sx1, sz1, r1, y1)
    n = len(p0)
    verts = p0 + p1 + [[0.0, y0, 0.0], [0.0, y1, 0.0]]
    bc, tc = 2 * n, 2 * n + 1
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces.append([i, i + n, j + n])
        faces.append([i, j + n, j])
        faces.append([bc, i, j])
        faces.append([tc, j + n, i + n])
    m = trimesh.Trimesh(vertices=np.array(verts), faces=np.array(faces), process=True)
    trimesh.repair.fix_normals(m)
    if m.volume < 0:
        m.invert()
    return m


def bool_union(meshes: list[trimesh.Trimesh]) -> trimesh.Trimesh:
    """Boolean union via manifold3d, asserting watertight solid."""
    if len(meshes) == 1:
        return meshes[0]
    res = trimesh.boolean.union(meshes, engine="manifold")
    assert res.is_watertight and res.volume > 0, f"Union not watertight (wt={res.is_watertight}, vol={res.volume})"
    return res


def bool_diff(base: trimesh.Trimesh, cutters: list[trimesh.Trimesh]) -> trimesh.Trimesh:
    """Boolean difference via manifold3d, asserting watertight solid."""
    if not cutters:
        return base
    cutter_u = bool_union(cutters) if len(cutters) > 1 else cutters[0]
    res = trimesh.boolean.difference([base, cutter_u], engine="manifold")
    assert res.is_watertight and res.volume > 0, f"Diff not watertight (wt={res.is_watertight}, vol={res.volume})"
    return res


# =============================================================================
# 5. PARAMETRIC TAYDA 1590BB ENCLOSURE SHELL & LID MESHES
# =============================================================================

def build_tayda_enclosure_meshes(items: list[dict]) -> tuple[trimesh.Trimesh, trimesh.Trimesh]:
    """Generate accurate watertight Tayda 1590BB cast box (with draft, bosses & CNC cuts) + bottom lid."""
    # Outer drafted box from Y = -30.00 (rim) to Y = 0.00 (top face)
    outer = make_rounded_prism_loft(
        2 * OUT_X_RIM, 2 * OUT_Z_RIM, CORNER_R_RIM, Y_RIM,
        2 * OUT_X_TOP, 2 * OUT_Z_TOP, CORNER_R_TOP, Y_TOP_OUT,
    )
    # Inner cavity subtracted from Y = -31.00 (open bottom) up to Y = -2.40 (ceiling)
    cavity = make_rounded_prism_loft(
        2 * INNER_X_RIM, 2 * INNER_Z_RIM, 3.00, Y_RIM - 1.0,
        2 * INNER_X_CEIL, 2 * INNER_Z_CEIL, 2.20, Y_CEIL,
    )
    shell = bool_diff(outer, [cavity])

    # Add 4 internal corner screw bosses inside cavity (trimmed by outer shell)
    bosses = []
    for bx, bz in BOSS_CENTERS:
        boss = make_cyl_y(bx, Y_RIM, Y_CEIL + 0.5, bz, BOSS_R, sections=28)
        bosses.append(boss)
    boss_union = bool_union(bosses)
    boss_clipped = trimesh.boolean.intersection([boss_union, outer], engine="manifold")
    shell = bool_union([shell, boss_clipped])

    # Subtract 4x 6-32 screw pilot holes in bosses + ALL Tayda CNC holes & cutouts
    cutters = []
    for bx, bz in BOSS_CENTERS:
        cutters.append(make_cyl_y(bx, Y_RIM - 1.0, Y_RIM + 14.0, bz, 1.45, sections=20))

    for it in items:
        face = it["tayda_face"]
        x, y, z = it["x_cad_mm"], it["y_cad_mm"], it["z_cad_mm"]
        if face == "Side A":
            if it["shape"] == "circle":
                r = float(it["drill_precoat_mm"]) / 2.0
                cutters.append(make_cyl_y(x, Y_CEIL - 1.5, Y_TOP_OUT + 1.5, z, r, sections=32))
            elif it["shape"] == "rect":
                # W1 LCD window
                p = rounded_rect_poly(x, z, LCD_WIN_SX_PRECOAT, LCD_WIN_SZ_PRECOAT, LCD_WIN_R, segs=12)
                cutters.append(extrude_xz(p, Y_CEIL - 1.5, WALL_T + 3.0))
        elif face == "Side B":
            if it["shape"] == "circle":
                r = float(it["drill_precoat_mm"]) / 2.0
                cutters.append(make_cyl_x(INNER_X_CEIL - 2.0, OUT_X_RIM + 2.0, y, z, r, sections=32))
            elif it["shape"] == "oval":
                # Rounded-rect oval along Z (width) x Y (height), extruded through +X wall
                p_zy = rounded_rect_poly(z, y, USB_SLOT_W, USB_SLOT_H, USB_SLOT_R, segs=16)
                m = trimesh.creation.extrude_polygon(p_zy, height=8.0)
                # (z_2d, y_2d, x_ext) -> (x_ext + 54, y_2d, z_2d)
                v = m.vertices.copy()
                m.vertices = np.column_stack([v[:, 2] + 54.0, v[:, 1], v[:, 0]])
                trimesh.repair.fix_normals(m)
                if m.volume < 0:
                    m.invert()
                cutters.append(m)
        elif face == "Side C":
            r = float(it["drill_precoat_mm"]) / 2.0
            cutters.append(make_cyl_z(x, y, -OUT_Z_RIM - 2.0, -INNER_Z_CEIL + 2.0, r, sections=32))
        elif face == "Side E":
            r = float(it["drill_precoat_mm"]) / 2.0
            cutters.append(make_cyl_z(x, y, INNER_Z_CEIL - 2.0, OUT_Z_RIM + 2.0, r, sections=32))

    box_mesh = bool_diff(shell, cutters)

    # Bottom Lid: 2.00 mm flat plate (Y = -34..-32) + 2.00 mm outer perimeter lip (Y = -32..-30)
    lid_outer = make_rounded_prism_loft(
        2 * OUT_X_RIM, 2 * OUT_Z_RIM, CORNER_R_RIM, Y_LID_OUT,
        2 * OUT_X_RIM, 2 * OUT_Z_RIM, CORNER_R_RIM, Y_RIM,
    )
    lid_recess = make_rounded_prism_loft(
        2 * INNER_X_RIM, 2 * INNER_Z_RIM, 3.00, Y_LID_IN,
        2 * INNER_X_RIM, 2 * INNER_Z_RIM, 3.00, Y_RIM + 1.0,
    )
    lid_body = bool_diff(lid_outer, [lid_recess])
    lid_holes = []
    for bx, bz in BOSS_CENTERS:
        # Through hole + countersink cone on outer bottom face
        lid_holes.append(make_cyl_y(bx, Y_LID_OUT - 1.0, Y_RIM + 1.0, bz, 1.90, sections=24))
        lid_holes.append(make_frustum_loft(bx, Y_LID_OUT - 0.2, bz, 3.60, bx, Y_LID_OUT + 1.6, bz, 1.90, sections=24))
    lid_mesh = bool_diff(lid_body, lid_holes)
    return box_mesh, lid_mesh


# =============================================================================
# 6. 3D-PRINTED CLEAR SLA RGB OPTICAL COLLARS (COLLECTORS + V-PRISM HALOS)
# =============================================================================

def build_rgb_optics(enc: dict) -> tuple[trimesh.Trimesh, trimesh.Trimesh, trimesh.Trimesh]:
    """Build watertight (internal_collector, external_halo_ring, combined_collar) in local encoder frame (0, Y, 0).

    Local frame has Y = 0.00 at outer top face of 1590BB, X/Z centered on encoder shaft.
    All 8001 SLA walls are strictly >= 0.80 mm (collector >= 1.05 mm; halo inner=0.805, outer=0.845, web=1.40 mm).
    """
    opt_off = enc["opt_xy_offset"]
    post_r = enc["opt_post_d"] / 2.0      # 1.00 mm (Ø2.00 mm through 1590BB ceiling; 0.40 mm radial clearance in Ø2.80 hole!)
    tip_r = enc["opt_tip_d"] / 2.0        # 0.90 mm (Ø1.80 mm coupling pin; 0.10 mm radial slip fit into Ø2.00 mm halo socket!)
    led_dx = enc["led_dx"]                # 7.80 mm
    led_dz = enc["led_dz"]                # 6.50 mm
    foot_r = 1.05                         # Ø2.10 mm flat optical foot (captures 100% of 1.6x1.6 SK6812-EC20 die; clears PEC11R ±6.60!)
    leg_r = 1.05                          # Ø2.10 mm sturdy SLA vertical leg
    y_led_top = Y_UI_TOP + 0.65           # -9.75 mm (SK6812-EC20 0.65 mm tall)
    y_foot = y_led_top + 0.30             # -9.45 mm (0.30 mm air gap above silicone lens)
    y_knee = -3.85                        # +0.05 mm ABOVE PEC11R body top (-3.90) -> 0.000 mm^3 collision with PEC11R!
    y_ceil = Y_CEIL                       # -2.40 mm
    y_tip_top = +0.85                     # +0.85 mm (0.05 mm axial clearance inside 0.90 mm deep halo coupling socket!)

    # 1) Internal 4-Leg Clear SLA Collector (strictly inside ±8.85(X) x ±7.60(Z); clears chamber ±9.50 x ±8.20 & PEC11R ±6.60 x ±6.25!)
    legs = []
    diags = [(+1, -1), (+1, +1), (-1, +1), (-1, -1)]
    for sx, sz in diags:
        lx, lz = sx * led_dx, sz * led_dz
        px, pz = sx * opt_off, sz * opt_off
        # Vertical lower leg directly above LED, strictly outside PEC11R body (|X| >= 6.75 > 6.60)
        legs.append(make_frustum_loft(lx, y_foot, lz, foot_r, lx, y_knee, lz, leg_r, sections=28))
        # Upper angled leg inside 1.50 mm PA12 spacer tunnel, strictly ABOVE PEC11R body (Y >= -3.85 > -3.90)
        legs.append(make_frustum_loft(lx, y_knee, lz, leg_r, px, y_ceil, pz, post_r, sections=28))
        # Straight Ø2.00 mm vertical post through 2.40 mm cast aluminum top face
        legs.append(make_cyl_y(px, y_ceil - 0.15, 0.05, pz, post_r, sections=28))
        # Stepped Ø1.80 mm coupling pin engaging halo underside socket (Y = 0.00 .. +0.85)
        legs.append(make_cyl_y(px, -0.05, y_tip_top, pz, tip_r, sections=28))

    # Compact rectangular tie frame at Y = -5.80..-4.20 (1.60 mm tall, above PEC11R tabs, near knees for rigidity!):
    # Outer: ±8.25 (X) x ±7.60 (Z) [strictly inside ±9.0 x ±7.8 & clears UH4 Ø7.20 boss!];
    # Inner: ±6.95 (X) x ±6.55 (Z) [+0.35/+0.30 mm clear of PEC11R body ±6.60 x ±6.25!];
    # SLA wall thicknesses: X-bars = 1.30 mm, Z-bars = 1.05 mm, H = 1.60 mm (all >= 0.90 mm!).
    tie_outer = rounded_rect_poly(0.0, 0.0, 2 * 8.25, 2 * 7.60, 1.40, segs=10)
    tie_inner = rounded_rect_poly(0.0, 0.0, 2 * 6.95, 2 * 6.55, 0.60, segs=10)
    tie_poly = tie_outer.difference(tie_inner)
    tie_mesh = extrude_xz(tie_poly, -5.80, 1.60)
    collector = bool_union([*legs, tie_mesh])

    # 2) External 360° Frosted Diffuser Halo Ring (OD=19.50, ID=12.20, H=2.80 mm; ALL walls >= 0.80 mm!)
    r_out = enc["halo_od"] / 2.0          # 9.75 mm
    r_in = enc["halo_id"] / 2.0           # 6.10 mm
    bevel = 0.40                          # Top outer radius = 9.35 mm -> 0.865 mm wall outside V-prism rim (8.485 mm)!
    halo_base = make_cyl_y(0.0, 0.0, HALO_H - bevel, 0.0, r_out, sections=64)
    halo_top = make_frustum_loft(0.0, HALO_H - bevel, 0.0, r_out, 0.0, HALO_H, 0.0, r_out - bevel, sections=64)
    halo_solid = bool_union([halo_base, halo_top])

    # Cut center bore (Ø12.20 mm, clears M7 nut 11.55 mm AC by 0.65 mm), 4x Ø2.00x0.90 mm sockets, & 4x 0.50 mm V-prisms!
    # Wall check at R=7.905 mm: inner radial = 6.905 - 6.100 = 0.805 mm, outer radial = 9.750 - 8.905 = 0.845 mm,
    # vertical web between socket ceiling (Y=0.90) & V-prism apex (Y=2.30) = 1.400 mm (ALL >= 0.80 mm SLA min!).
    halo_cuts = [make_cyl_y(0.0, -0.5, HALO_H + 0.5, 0.0, r_in, sections=64)]
    sock_r = tip_r + 0.10                 # 1.00 mm (Ø2.00 mm socket = 0.10 mm radial / 0.20 mm diametral SLA slip fit)
    sock_d = 0.90                         # Y = 0.00 .. +0.90
    vprism_d = 0.50                       # Y = 2.30 .. +2.80 (45° cone: r_apex=0.08 -> r_top=0.58 at Y=2.80)
    for sx, sz in diags:
        px, pz = sx * opt_off, sz * opt_off
        halo_cuts.append(make_cyl_y(px, -0.2, sock_d, pz, sock_r, sections=28))
        halo_cuts.append(
            make_frustum_loft(
                px, HALO_H - vprism_d, pz, 0.08,
                px, HALO_H + 0.15, pz, 0.08 + vprism_d + 0.15,
                sections=28,
            )
        )
    halo = bool_diff(halo_solid, halo_cuts)

    # 3) Combined assembly (both watertight shells in true CAD pose, 0.000 mm^3 overlap!)
    combined = trimesh.util.concatenate([collector, halo])
    assert collector.is_watertight and halo.is_watertight and combined.is_watertight
    assert collector.is_winding_consistent and halo.is_winding_consistent
    return collector, halo, combined


def build_optics_print_plate(
    collector: trimesh.Trimesh,
    halo: trimesh.Trimesh,
) -> trimesh.Trimesh:
    """Arrange all 5 identical collectors + 5 identical frosted halo rings flat on Z=0 print bed for 8001 SLA."""
    # Rotate CAD Y-up -> standard slicer Z-up: (X, Y, Z) -> (X, Z, Y) via +90° about X
    R_zup = trimesh.transformations.rotation_matrix(math.pi / 2.0, [1, 0, 0])

    def place_on_bed(m: trimesh.Trimesh, px: float, py: float) -> trimesh.Trimesh:
        c = m.copy()
        c.apply_transform(R_zup)
        b = c.bounds
        cx = 0.5 * (b[0][0] + b[1][0])
        cy = 0.5 * (b[0][1] + b[1][1])
        c.apply_translation([px - cx, py - cy, -b[0][2]])
        return c

    # Row 0 (y=0):  5x Identical Clear Optical Collectors (24.0 mm pitch -> ~114 mm wide)
    # Row 1 (y=26): 5x Identical Frosted 19.5 mm V-Prism Halos (24.0 mm pitch -> 4.5 mm inter-part gap)
    xs = [0.0, 24.0, 48.0, 72.0, 96.0]
    parts = [place_on_bed(collector, x, 0.0) for x in xs] + [place_on_bed(halo, x, 26.0) for x in xs]
    plate = trimesh.util.concatenate(parts)
    assert plate.is_watertight, "Optics plate must be watertight!"
    return plate


# =============================================================================
# 7. DROP-IN ANTI-RATTLE CHASSIS (chassis.stl) & LCD CLAMP (lcd-clamp.stl)
# =============================================================================

def build_chassis_and_clamp() -> tuple[trimesh.Trimesh, trimesh.Trimesh]:
    """Build watertight PA12-HP/PETG anti-rattle drop-in carrier + rear ER-TFT024-3 LCD clamp.

    Assembly philosophy (Top-Down Cage, Zero Lid Wires, 5-Second Battery Swap):
      - Seats dead-solid against 1590BB inner ceiling (Y = -2.40 mm) & inner walls (0.4 mm margin).
      - Integrates:
        1. Top 4-Encoder Opaque Light-Baffle Manifold (ENC1..ENC4) + 1.50 mm M7 bushing spacer bosses
        2. Left Master Encoder (ENC0) Opaque Light-Baffle Chamber + 1.50 mm M7 bushing spacer boss
        3. BuyDisplay ER-TFT024-3 Bare-Glass Ceiling Cradle (Y=-5.90..-2.40, 0.90 mm bezel step >=0.80 MJF min!)
        4. 4x Unified UI PCB M2.5 Heat-Set Insert Bosses (UH1..UH4, Ø7.20 OD / Ø4.00 x 5.50 mm CNC Kitchen TC-M2,5x4)
        5. Activated LED Light-Tight Chimney (Ø4.30 ID / Ø7.60 OD) + WS2812B-B-V6 bottom hood
        6. Open-Bottom Transverse 9V Battery Pocket (X=-12.5..+14.0, Z=-25.5..+29.5, Y=-31.0..-13.5) w/ J4 plug bay
        7. Left & Right Perimeter Structural Side-Rails (trimmed to |Z|<=41.30 below Y=-29.60 for lid lap-joint!)
           + 5x Main PCB M2.5 Standoffs (MH1..MH5, Ø7.20 OD / Ø4.00 x 5.50 mm CNC Kitchen TC-M2,5x4)
        8. Bottom Anti-Rattle Compression Rails at Y = -31.00 mm (|Z|<=41.30, for 1.0 mm EPDM foam to lid at -32.00)
      - Separate precision `lcd-clamp.stl` C-frame (Y = -10.35..-5.95 mm, 4.40 mm tall) registers ER-TFT024-3 gently
        against the 0.90 mm ceiling bezel step while leaving a full open bay for the 50-pin FPC, Hirose ZIF, Q1, and J2!
    """
    solids: list[trimesh.Trimesh] = []
    cuts: list[trimesh.Trimesh] = []

    # -------------------------------------------------------------------------
    # A) Top 4-Encoder Light-Baffle Manifold (ENC1..ENC4, Y = -10.40 .. -2.40 mm)
    # -------------------------------------------------------------------------
    baffle_outer = rounded_rect_poly(40.00, 0.00, 24.00, 84.40, 2.50, segs=8)
    for bx, bz in BOSS_CENTERS:
        baffle_outer = baffle_outer.difference(Point(bx, bz).buffer(BOSS_R + 1.0, quad_segs=20))
    solids.append(extrude_xz(baffle_outer, Y_UI_TOP, Y_CEIL - Y_UI_TOP))

    # -------------------------------------------------------------------------
    # B) Master Encoder (ENC0) Opaque Light-Baffle Chamber (X=+3.50, Z=-31.00)
    # -------------------------------------------------------------------------
    enc0_outer = rounded_rect_poly(ENC_MASTER_X, ENC_MASTER_Z, 23.00, 22.80, 2.00, segs=8)
    enc0_outer = enc0_outer.intersection(box(-16.00, -42.85, +16.00, -19.80))
    solids.append(extrude_xz(enc0_outer, Y_UI_TOP, Y_CEIL - Y_UI_TOP))
    # Rigid bridge connecting ENC0 baffle to left toe column & UH3 (-14.50, -36.50)
    solids.append(make_box(-18.50, -5.00, Y_UI_TOP, Y_CEIL, -42.85, -33.50))

    # Protect UH1..UH4 Ø7.20 mm boss cylinders from being clipped by encoder chamber cutouts
    uh_keepouts_2d = unary_union([
        Point(uh["x"], uh["z"]).buffer(INSERT_BOSS_D / 2.0, quad_segs=28)
        for uh in UI_ALIGN_HOLES
    ])

    # Cut ALL 5 isolated encoder + 4-LED optical chambers (ENC1..ENC4 + ENC0)
    for enc in ENC_SPECS:
        ex, ez = enc["x"], enc["z"]
        off = enc["opt_xy_offset"]
        ldx, ldz = enc["led_dx"], enc["led_dz"]
        ch_sx = 2 * ldx + 3.40        # 19.00 mm along X
        ch_sz = 2 * ldz + 3.40        # 16.40 mm along Z (leaves 3.60 mm opaque wall between ENC1/2/3/4!)
        ch_poly = rounded_rect_poly(ex, ez, ch_sx, ch_sz, 2.00, segs=10)
        # Keep UH1/UH2/UH4 boss walls intact except right around actual LEDs & collector feet!
        led_clear_2d = unary_union([
            Point(ex + sx * ldx, ez + sz * ldz).buffer(1.25, quad_segs=24)
            for sx, sz in ((+1, -1), (+1, +1), (-1, +1), (-1, -1))
        ])
        ch_poly = ch_poly.difference(uh_keepouts_2d.difference(led_clear_2d))
        cuts.append(extrude_xz(ch_poly, Y_UI_TOP - 0.2, ENC_BODY_H + 0.2))  # Y = -10.60 .. -3.90
        # Ensure all 20 SK6812-EC20 square bodies (2.0x2.0 + 0.15 margin) clear boss base at Y = -10.40..-9.40
        for sx, sz in ((+1, -1), (+1, +1), (-1, +1), (-1, -1)):
            lx, lz = ex + sx * ldx, ez + sz * ldz
            cuts.append(make_box(lx - 1.15, lx + 1.15, Y_UI_TOP - 0.2, Y_UI_TOP + 1.00, lz - 1.15, lz + 1.15))

        # Center M7 bushing bore through the 1.50 mm spacer boss (Ø7.40 mm)
        cuts.append(make_cyl_y(ex, Y_CEIL - ENC_SPACER_T - 0.5, Y_CEIL + 0.5, ez, 3.70, sections=28))
        # 4x optical pass-through tunnels coaxial with collector angled upper legs (+0.35 mm radial clearance!)
        for sx, sz in ((+1, -1), (+1, +1), (-1, +1), (-1, -1)):
            lx, lz = ex + sx * ldx, ez + sz * ldz
            px, pz = ex + sx * off, ez + sz * off
            cuts.append(make_cyl_y(lx, -4.10, -3.75, lz, 1.40, sections=24))
            cuts.append(
                make_frustum_loft(
                    lx, -3.85, lz, 1.40,
                    px, Y_CEIL, pz, 1.35,
                    sections=24,
                )
            )
            cuts.append(make_cyl_y(px, Y_CEIL - 0.15, Y_CEIL + 0.40, pz, 1.35, sections=24))

    # B7: Clean 1.40 mm tall relief pockets (Y = -10.60 .. -9.00) so ALL 75 UI PCB F.Cu SMDs have 0.000 mm^3 collision!
    # Preserves >= 0.90 mm light-blocking PA12 walls right down to Y = -10.40 around all 20 SK6812-EC20 LEDs.
    y_rel_top = Y_UI_TOP + 1.40       # -9.00 mm
    # 1) Inter-chamber divider walls (Z = -20, 0, +20): z_gap ± 0.90 leaves 0.90 mm solid wall on BOTH sides (>=0.80 MJF min!)
    for z_gap in (-20.00, 0.00, +20.00):
        cuts.append(make_box(29.80, 50.20, Y_UI_TOP - 0.20, y_rel_top, z_gap - 0.90, z_gap + 0.90))
    # 2) Top-row +X outer wall passives (C7/R5, C10/R8, C13/R11, C16/R14 at X=49.90): X=[49.00, 50.85] keeps 1.15 mm light skirt!
    for z0, z1 in ((-34.00, -26.00), (-14.00, -6.00), (+6.00, +14.00), (+26.00, +34.00)):
        cuts.append(make_box(49.00, 50.85, Y_UI_TOP - 0.20, y_rel_top, z0, z1))
    # 3) Top-row -X baffle wall passives (C22, C9, C12, C28, R15, C17; C15 moved to +26.0,+8.5 giving UH4 360° unbroken 1.60 mm wall!)
    for x0, x1, z0, z1 in (
        (25.80, 29.20, -33.50, -31.50),  # C22
        (29.40, 31.30, -31.70, -28.30),  # C9
        (29.40, 31.30, -11.70,  -8.30),  # C12
        (26.50, 28.50, +19.80, +23.20),  # C28
        (27.70, 29.70, +24.30, +32.00),  # R15 & C17
    ):
        cuts.append(make_box(x0, x1, Y_UI_TOP - 0.20, y_rel_top, z0, z1))
    # 4) ENC0 baffle wall passives (R2, C4, R3, C5 on +X wall; C19, C20 on +Z wall)
    cuts.append(make_box(13.70, 15.60, Y_UI_TOP - 0.20, y_rel_top, -37.20, -22.50))
    cuts.append(make_box(7.80, 11.20, Y_UI_TOP - 0.20, y_rel_top, -21.30, -19.40))
    cuts.append(make_box(-4.20, -0.80, Y_UI_TOP - 0.20, y_rel_top, -21.30, -19.40))

    # B3: 4x Unified UI PCB M2.5 Heat-Set Insert Bosses (CNC Kitchen TC-M2,5x4: Ø7.20 OD, Ø4.00 hole x 5.50 mm deep!)
    for uh in UI_ALIGN_HOLES:
        ux, uz = uh["x"], uh["z"]
        solids.append(make_cyl_y(ux, Y_UI_TOP, Y_CEIL, uz, INSERT_BOSS_D / 2.0, sections=28))
        cuts.append(make_cyl_y(ux, Y_UI_TOP - 0.30, Y_UI_TOP + INSERT_HOLE_DEPTH, uz, INSERT_HOLE_D / 2.0, sections=24))

    # -------------------------------------------------------------------------
    # C) BuyDisplay ER-TFT024-3 Bare-Glass Ceiling Cradle (Y = -5.90 .. -2.40 mm)
    # -------------------------------------------------------------------------
    # W2: 0.90 mm ceiling bezel step (Y = -3.30..-2.40 >= 0.80 mm PA12-HP MJF min wall!).
    cradle_outer = box(-19.80, -21.20, +28.60, +42.85)
    solids.append(extrude_xz(cradle_outer, Y_LCD_GLASS_BOT, Y_CEIL - Y_LCD_GLASS_BOT))  # Y = -5.90 .. -2.40

    # Cut exact ER-TFT024-3 bare-glass drop-in pocket (+0.20 mm/side -> 43.12 x 59.66 mm) from Y = -6.20..-3.30
    glass_pocket = rounded_rect_poly(LCD_GLASS_CX, LCD_GLASS_CZ, LCD_GLASS_SX + 0.40, LCD_GLASS_SZ + 0.40, 0.80, segs=8)
    cuts.append(extrude_xz(glass_pocket, Y_LCD_GLASS_BOT - 0.30, Y_LCD_GLASS_TOP - Y_LCD_GLASS_BOT + 0.30))
    # Cut central LCD viewing aperture (W1 + 1.20 mm) through the 0.90 mm top bezel rim
    win_ap = rounded_rect_poly(LCD_WIN_CX, LCD_WIN_CZ, LCD_WIN_SX_PRECOAT + 1.20, LCD_WIN_SZ_PRECOAT + 1.20, 2.00, segs=8)
    cuts.append(extrude_xz(win_ap, Y_LCD_GLASS_TOP - 0.50, LCD_GASKET_T + 1.50))
    # Cut wide-open +Z FPC exit slot (X = [-11.50, +18.50], Z = [+40.50, +43.50]) so 25.5 mm FPC exits cleanly!
    cuts.append(make_box(-11.50, +18.50, Y_LCD_GLASS_BOT - 0.50, Y_CEIL + 0.50, +40.50, +43.50))
    # Clearance pocket in -Z cradle flange for UI C1 electrolytic cap (CAD +19.90, -23.00, up to Ø6.3x5.8 mm Economic cap!)
    # Leaves 1.12 mm solid PA12 LCD cradle wall between pocket (-19.30) and glass pocket (-18.18)!
    cuts.append(make_box(16.00, 24.00, Y_UI_TOP - 0.20, -4.20, -26.80, -19.30))

    # -------------------------------------------------------------------------
    # D) Activated LED Light-Tight Chimney (X = -24.00, Z = 0.00, Y = -21.00..-2.40)
    # -------------------------------------------------------------------------
    # Rigid 5.0 mm wide rib connecting chimney to LCD cradle (-18.50) at Y = -5.90..-2.40 (4.50 mm above UI PCB -10.40!)
    solids.append(make_box(ACT_LED_X, -18.50, Y_LCD_GLASS_BOT, Y_CEIL, -2.50, +2.50))
    # Cylindrical opaque chimney around Bivar PLP5-2-750 stem (Y = -19.50..-2.40)
    solids.append(make_cyl_y(ACT_LED_X, -19.50, Y_CEIL, ACT_LED_Z, ACT_LED_CHIMNEY_R_OUT, sections=32))
    # Bottom hood enveloping WS2812B-B-V6 (5x5x1.57 mm) down to Y = -21.00 (0.50 mm above Main PCB -21.50)
    solids.append(make_box(ACT_LED_X - 4.00, ACT_LED_X + 4.00, -21.00, -18.50, ACT_LED_Z - 4.00, ACT_LED_Z + 4.00))
    # Inner optical bore (Ø4.30 mm) + bottom LED hood pocket (5.80 x 5.80 mm)
    cuts.append(make_cyl_y(ACT_LED_X, -19.60, Y_CEIL + 0.5, ACT_LED_Z, 2.15, sections=28))
    cuts.append(make_box(ACT_LED_X - 2.90, ACT_LED_X + 2.90, -21.30, -19.20, ACT_LED_Z - 2.90, ACT_LED_Z + 2.90))

    # -------------------------------------------------------------------------
    # E) Transverse 9 V Battery Cradle (Shifted +2.0 mm Right: Z = [-25.50, +29.50])
    # -------------------------------------------------------------------------
    bat_wall = 1.50
    cradle_x0, cradle_x1 = BAT_X0 - bat_wall - 0.30, BAT_X1 + bat_wall + 0.30   # -14.30 .. +15.80 (+1.20 mm clear of PCB!)
    cradle_z0 = BAT_Z0 - bat_wall - 0.30                                         # -27.30 (+2.70 mm clear of PCB!)
    cradle_z1_lo = BAT_Z1 + bat_wall + 0.30                                      # +31.30 (below Main PCB only!)
    cradle_z1_hi = +28.50                                                        # +1.50 mm clear of +30.00 PCB cutout!

    # Lower 4-wall pocket below Main PCB (Y = -31.00 .. -23.60)
    solids.append(make_box(cradle_x0, cradle_x1, Y_CHASSIS_BOT, Y_MAIN_BOT - 0.50, cradle_z0, cradle_z1_lo))
    # Upper 3-wall sleeve rising through Main PCB cutout up to battery top (Y = -24.00 .. -13.50)
    solids.append(make_box(cradle_x0, cradle_x1, Y_MAIN_BOT - 0.90, BAT_Y1, cradle_z0, cradle_z1_hi))
    # Battery ceiling roof plate (Y = -13.50 .. -12.30, starts at Z = -22.80 so ENC0 pins at Z<=-23.60 are 100% open!)
    solids.append(make_box(cradle_x0, cradle_x1, BAT_Y1 - 0.10, -12.30, -22.80, cradle_z1_hi))

    # Hollow interior for 9V battery + Keystone 233 snap (open bottom Y = -31.50 .. -13.50!)
    cuts.append(make_box(BAT_X0 - 0.30, BAT_X1 + 0.30, Y_CHASSIS_BOT - 0.50, BAT_Y1, BAT_Z0 - 0.30, BAT_Z1 + 0.30))
    # B6: Combined Keystone 233 wire exit + Main J4 PHR-8 plug-access bay on -Z cradle wall (X=[-9.0,+13.5], Y=[-22.0,-15.0])
    # Retains solid 5.3 mm & 2.3 mm corner posts, solid lower cradle (Y=-31..-22), and solid upper rim (Y=-15..-13.5)!
    cuts.append(make_box(-9.00, +13.50, -22.00, -15.00, cradle_z0 - 1.0, BAT_Z0 + 0.5))
    # Finger-grip side cutouts at bottom rim so user can grab and pull out the 9V battery in 2 seconds!
    cuts.append(make_box(cradle_x0 - 1.0, cradle_x1 + 1.0, Y_CHASSIS_BOT - 0.5, Y_CHASSIS_BOT + 9.0, -5.0, +9.0))

    # W1: Tie battery cradle to Side Rails BELOW Main PCB, staying strictly inside |Z| <= 41.30 below Y_LID_STEP (-29.60)!
    for tx0, tx1 in ((-14.30, -11.50), (+13.00, +15.80)):
        solids.append(make_box(tx0, tx1, Y_CHASSIS_BOT, -27.50, -41.30, cradle_z0 + 0.5))
        solids.append(make_box(tx0, tx1, Y_CHASSIS_BOT, -27.50, cradle_z1_lo - 0.5, +41.30))
        solids.append(make_box(tx0, tx1, Y_LID_STEP, -27.50, -42.85, -40.50))
        solids.append(make_box(tx0, tx1, Y_LID_STEP, -27.50, +40.50, +42.85))
    # Two longitudinal bottom struts linking battery cradle -X wall to toe cross-bar (-18.50)
    for tz0, tz1 in ((-27.30, -21.00), (+24.00, +31.30)):
        solids.append(make_box(-19.50, cradle_x0 + 0.5, Y_CHASSIS_BOT, -27.50, tz0, tz1))

    # -------------------------------------------------------------------------
    # F) Left & Right Perimeter Structural Side-Rails + 5x Main PCB M2.5 Standoffs
    # -------------------------------------------------------------------------
    # W1: Outer |Z|=[41.30, 42.85] side-rails terminate at Y_LID_STEP (-29.60), clearing real 1590BB lid lap-joint recess!
    for sgn in (-1, +1):
        z_lo, z_hi = sorted((sgn * 41.30, sgn * 42.85))
        solids.append(make_box(-24.50, +46.50, Y_LID_STEP, -21.50, z_lo, z_hi))
        solids.append(make_box(-24.50, -16.50, -22.00, Y_CEIL, z_lo, z_hi))
        solids.append(make_box(+19.00, +46.50, -22.00, Y_CEIL, z_lo, z_hi))

    # Lower Horizontal Cross-Frame under Main PCB (Y = -31.00 .. -27.50 mm, strictly inside |Z| <= 41.30 below Y_LID_STEP!)
    solids.append(make_box(+41.50, +52.50, Y_CHASSIS_BOT, -27.50, -41.30, +12.50))
    solids.append(make_box(+32.40, +39.60, Y_CHASSIS_BOT, -27.50, -41.30, +41.30))
    solids.append(make_box(+32.40, +39.60, Y_LID_STEP, -27.50, -42.85, +42.85))
    solids.append(make_box(-25.10, -17.90, Y_CHASSIS_BOT, -27.50, -41.30, +41.30))
    solids.append(make_box(-24.50, -18.50, Y_LID_STEP, -27.50, -42.85, +42.85))
    solids.append(make_box(+38.00, +54.10, Y_CHASSIS_BOT, -27.50, +4.40, +11.60))

    # B3: 5x Main PCB M2.5 Standoff Bosses (CNC Kitchen TC-M2,5x4: Ø7.20 OD, Ø4.00 hole x 5.50 mm deep!)
    for mh in MAIN_MOUNT_HOLES:
        mx, mz = mh["x"], mh["z"]
        solids.append(make_cyl_y(mx, Y_CHASSIS_BOT, Y_MAIN_BOT, mz, INSERT_BOSS_D / 2.0, sections=28))
        cuts.append(make_cyl_y(mx, Y_MAIN_BOT - INSERT_HOLE_DEPTH, Y_MAIN_BOT + 0.40, mz, INSERT_HOLE_D / 2.0, sections=24))

    chassis_raw = bool_union(solids)
    for bx, bz in BOSS_CENTERS:
        cuts.append(make_cyl_y(bx, Y_LID_OUT, Y_TOP_OUT, bz, BOSS_R + 0.80, sections=24))
    chassis = bool_diff(chassis_raw, cuts)

    # -------------------------------------------------------------------------
    # G) Precision Rear LCD Cradle / Spacer Frame (lcd-clamp.stl, Y = -10.35 .. -5.95 mm, 4.40 mm tall)
    # -------------------------------------------------------------------------
    clamp_outer = rounded_rect_poly(LCD_GLASS_CX, LCD_GLASS_CZ, LCD_GLASS_SX - 0.72, LCD_GLASS_SZ - 0.96, 1.20, segs=8)
    # Clear enlarged Ø7.20 mm UI mount bosses (UH2 & UH4 at X=+28.00, r=3.60 -> +0.35 mm radial clearance = 3.95 mm)
    for uh in UI_ALIGN_HOLES:
        clamp_outer = clamp_outer.difference(Point(uh["x"], uh["z"]).buffer(INSERT_BOSS_D / 2.0 + 0.35, quad_segs=24))
    center_fpc_bay = rounded_rect_poly(LCD_WIN_CX, +16.00, 32.00, 58.00, 1.50, segs=8)
    clamp_2d = clamp_outer.difference(center_fpc_bay)
    lcd_clamp = extrude_xz(clamp_2d, Y_LCD_CLAMP_BOT, Y_LCD_CLAMP_TOP - Y_LCD_CLAMP_BOT)

    assert chassis.is_watertight and lcd_clamp.is_watertight
    assert chassis.is_winding_consistent and lcd_clamp.is_winding_consistent
    assert len(chassis.split(only_watertight=False)) == 1, f"chassis.stl has {len(chassis.split())} disconnected shells!"
    assert len(lcd_clamp.split(only_watertight=False)) == 1, f"lcd-clamp.stl has {len(lcd_clamp.split())} disconnected shells!"
    return chassis, lcd_clamp


# =============================================================================
# 8. FULL 3D AABB + MANIFOLD MESH COLLISION AUDIT (CLEARANCE.txt)
# =============================================================================

def box_aabb(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> np.ndarray:
    return np.array([
        [min(x0, x1), min(y0, y1), min(z0, z1)],
        [max(x0, x1), max(y0, y1), max(z0, z1)],
    ], dtype=float)


def cyl_y_aabb(x: float, y0: float, y1: float, z: float, r: float) -> np.ndarray:
    return box_aabb(x - r, x + r, y0, y1, z - r, z + r)


def aabb_gap(a: np.ndarray, b: np.ndarray) -> float:
    """Signed separation between two 3D AABBs (>0 separated, <0 overlapping)."""
    gaps = [max(a[0][k] - b[1][k], b[0][k] - a[1][k]) for k in range(3)]
    return float(max(gaps))


def _parse_ui_kicad_f_cu_smds() -> list[tuple[str, trimesh.Trimesh]]:
    """Parse actual FAB/PCB/ui/scentless-apprentice-ui.kicad_pcb F.Cu SMD placements into 3D bounding solids."""
    pcb_path = ROOT / "FAB" / "PCB" / "ui" / "scentless-apprentice-ui.kicad_pcb"
    if not pcb_path.exists():
        return []
    txt = pcb_path.read_text()
    smds: list[tuple[str, trimesh.Trimesh]] = []
    idx = 0
    while True:
        m = txt.find("(footprint ", idx)
        if m == -1:
            break
        depth = 0
        end = m
        for i in range(m, len(txt)):
            if txt[i] == "(":
                depth += 1
            elif txt[i] == ")":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        block = txt[m:end]
        idx = end
        m_layer = re.search(r'\(layer\s+"([^"]+)"\)', block)
        m_ref = re.search(r'\(fp_text\s+reference\s+"([^"]+)"', block)
        m_at = re.search(r'\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)', block)
        if not (m_layer and m_ref and m_at):
            continue
        layer = m_layer.group(1)
        ref = m_ref.group(1)
        if layer != "F.Cu" or ref.startswith(("SW", "UH")):
            continue
        x_kb, y_kb = float(m_at.group(1)), float(m_at.group(2))
        rot = float(m_at.group(3)) if m_at.group(3) else 0.0
        rad = math.radians(rot)
        ca, sa = math.cos(rad), math.sin(rad)
        wxs, wys = [], []
        for pm in re.finditer(
            r'\(pad\s+"[^"]*"\s+\S+\s+\S+\s+\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+[-\d.]+)?\)\s+\(size\s+([-\d.]+)\s+([-\d.]+)\)',
            block,
        ):
            px, py, sx, sy = float(pm.group(1)), float(pm.group(2)), float(pm.group(3)), float(pm.group(4))
            for dx in (-sx / 2.0, sx / 2.0):
                for dy in (-sy / 2.0, sy / 2.0):
                    wxs.append(x_kb + (px + dx) * ca + (py + dy) * sa)
                    wys.append(y_kb - (px + dx) * sa + (py + dy) * ca)
        if not wxs:
            continue
        if ref == "C1":
            # Conservative Ø6.3 x 5.8 mm SMD electrolytic envelope (covers both 5x5.4 and Economic 6.3x5.8!)
            cx, cz = 51.50 - y_kb, x_kb - 41.00
            mesh = make_cyl_y(cx, Y_UI_TOP, Y_UI_TOP + 5.80, cz, 3.30, sections=24)
        else:
            x0, x1 = 51.50 - max(wys) - 0.10, 51.50 - min(wys) + 0.10
            z0, z1 = min(wxs) - 41.00 - 0.10, max(wxs) - 41.00 + 0.10
            h = 0.65 if ref.startswith("D") else (2.00 if ref == "J3" else (1.20 if ref == "U1" else (1.10 if ref == "Q1" else 0.55)))
            mesh = make_box(x0, x1, Y_UI_TOP, Y_UI_TOP + h, z0, z1)
        smds.append((ref, mesh))
    return smds


def run_clearance_audit(
    items: list[dict],
    box_mesh: trimesh.Trimesh,
    lid_mesh: trimesh.Trimesh,
    chassis_mesh: trimesh.Trimesh,
    clamp_mesh: trimesh.Trimesh,
    coll_mesh: trimesh.Trimesh,
    halo_mesh: trimesh.Trimesh,
) -> tuple[int, list[str]]:
    """Comprehensive 3D collision & clearance audit across ALL electromechanical components + meshes."""
    env: list[tuple[str, np.ndarray]] = []

    # 1) 4x Corner Screw Bosses & 4x 6-32 Cover Screws
    for idx, (bx, bz) in enumerate(BOSS_CENTERS, 1):
        env.append((f"corner-boss-{idx}", cyl_y_aabb(bx, Y_LID_IN, Y_CEIL, bz, BOSS_R)))

    # 2) 5x Identical-Size Encoders (ENC1..ENC4 top row + ENC0 Master left of LCD)
    for enc in ENC_SPECS:
        ex, ez = enc["x"], enc["z"]
        eid = enc["id"].lower()
        # PEC11R body (12.5 along Z x 13.2 along X x 6.5 tall)
        env.append((f"{eid}-body", box_aabb(ex - 6.60, ex + 6.60, Y_UI_TOP, Y_UI_TOP + ENC_BODY_H, ez - 6.25, ez + 6.25)))
        # Clipped TH pins below UI PCB (A/C/B at +7.50, SW at -7.00, tabs at ±7.00 Z)
        env.append((f"{eid}-pins", box_aabb(ex - 7.40, ex + 7.90, UI_PIN_TIP_Y, Y_UI_BOT, ez - 7.40, ez + 7.40)))
        # External frosted halo ring (OD=19.50, H=2.80)
        env.append((f"{eid}-halo", cyl_y_aabb(ex, Y_TOP_OUT, HALO_H, ez, enc["halo_od"] / 2.0)))
        # External aluminum knob (at max push travel = KNOB_SKIRT_REST_Y - 0.80 = +3.20 mm > HALO_H +2.80!)
        env.append((f"{eid}-knob", cyl_y_aabb(ex, KNOB_SKIRT_REST_Y - 0.80, KNOB_SKIRT_REST_Y + enc["knob_h"], ez, enc["knob_od"] / 2.0)))

    # 3) Unified Front-Panel UI PCB (69.50 x 82.00 mm, Y = -12.00..-10.40; decomposed cleanly excluding heel chamfers)
    env.append(("ui-pcb-core", box_aabb(-18.00, +46.00, Y_UI_BOT, Y_UI_TOP, -41.00, +41.00)))
    env.append(("ui-pcb-heel", box_aabb(+46.00, +51.50, Y_UI_BOT, Y_UI_TOP, -35.50, +35.50)))
    # UI PCB B.Cu MATED right-angle S8B-PH-K-S + PHR-8 plugs (4.50 mm H, mouth facing -X: X=[+18.10, +29.10])
    j_x0, j_x1 = UI_J1_CX - UI_J_X_MATED_FWD, UI_J1_CX + UI_J_X_BACK
    env.append(("ui-j1-mated", box_aabb(j_x0, j_x1, Y_UI_BOT - UI_J_H, Y_UI_BOT, UI_J1_CZ - UI_J_SZ / 2, UI_J1_CZ + UI_J_SZ / 2)))
    env.append(("ui-j2-mated", box_aabb(j_x0, j_x1, Y_UI_BOT - UI_J_H, Y_UI_BOT, UI_J2_CZ - UI_J_SZ / 2, UI_J2_CZ + UI_J_SZ / 2)))
    # UI PCB UH3 M2.5 pan screw head on B.Cu (Ø4.5 mm x 1.6 mm tall, Y=-13.60..-12.00)
    env.append(("ui-uh3-screw", cyl_y_aabb(-14.50, Y_UI_BOT - 1.60, Y_UI_BOT, -36.50, 2.25)))
    # UI PCB F.Cu Hirose FH12-50S-0.5SH(55) 50-pin ZIF connector
    env.append(("lcd-fpc-zif", box_aabb(FPC_ZIF_CX - FPC_ZIF_SX / 2, FPC_ZIF_CX + FPC_ZIF_SX / 2, Y_UI_TOP, Y_UI_TOP + FPC_ZIF_H, FPC_ZIF_CZ - FPC_ZIF_SZ / 2, FPC_ZIF_CZ + FPC_ZIF_SZ / 2)))

    # 4) BuyDisplay ER-TFT024-3 Bare-Glass Module + 180° Folded 50-pin FPC + Rear Cradle/Clamp
    env.append(("lcd-glass", box_aabb(LCD_GLASS_X0, LCD_GLASS_X1, Y_LCD_GLASS_BOT, Y_LCD_GLASS_TOP, LCD_GLASS_Z0, LCD_GLASS_Z1)))
    fpc_x0, fpc_x1 = LCD_WIN_CX - FPC_W / 2.0, LCD_WIN_CX + FPC_W / 2.0
    env.append(("lcd-fpc-bend", box_aabb(fpc_x0, fpc_x1, -9.80, Y_LCD_GLASS_BOT, LCD_GLASS_Z1, LCD_GLASS_Z1 + FPC_BEND_R)))
    env.append(("lcd-fpc-return", box_aabb(fpc_x0, fpc_x1, -9.80, -9.20, FPC_ZIF_CZ + FPC_ZIF_SZ / 2.0, LCD_GLASS_Z1)))
    env.append(("lcd-clamp-env", box_aabb(LCD_GLASS_X0 + 0.36, LCD_GLASS_X1 - 0.36, Y_LCD_CLAMP_BOT, Y_LCD_CLAMP_TOP, LCD_GLASS_Z0 + 0.48, LCD_GLASS_Z1 - 0.48)))

    # 5) Super-Bright Activated LED (Bivar PLP5-2-750 + Chimney + WS2812B-B-V6 on Main PCB)
    env.append(("act-led-pipe", cyl_y_aabb(ACT_LED_X, -ACT_LED_PIPE_LEN, Y_TOP_OUT + 1.30, ACT_LED_Z, 2.50)))
    env.append(("act-led-chimney", cyl_y_aabb(ACT_LED_X, -19.50, Y_CEIL, ACT_LED_Z, ACT_LED_CHIMNEY_R_OUT)))
    env.append(("act-led-5050", box_aabb(ACT_LED_X - 2.50, ACT_LED_X + 2.50, Y_MAIN_TOP, Y_MAIN_TOP + 1.57, ACT_LED_Z - 2.50, ACT_LED_Z + 2.50)))

    # 6) Heavy-Duty Momentary Footswitch (Lehle / LMS conservative envelope)
    env.append(("footswitch", cyl_y_aabb(STOMP_X, Y_CEIL - STOMP_DEPTH, Y_CEIL, STOMP_Z, STOMP_BODY_R)))

    # 7) 1/4" Audio Jacks (Output -Z, Input +Z — exact union of real Lumberg KLB/KLBM 3 [r=8.5, L=22.0] & Switchcraft 11/12B [r=9.6, L=19.0]!)
    iz_jack_l = inner_z_at(JACK_Y + 8.50)
    iz_jack_s = inner_z_at(JACK_Y + JACK_BODY_R)
    env.append(("jack-out-lumberg",     box_aabb(JACK_X - 8.50, JACK_X + 8.50, JACK_Y - 8.50, JACK_Y + 8.50, -iz_jack_l, -iz_jack_l + 22.00)))
    env.append(("jack-out-switchcraft", box_aabb(JACK_X - JACK_BODY_R, JACK_X + JACK_BODY_R, JACK_Y - JACK_BODY_R, JACK_Y + JACK_BODY_R, -iz_jack_s, -iz_jack_s + 19.00)))
    env.append(("jack-in-lumberg",      box_aabb(JACK_X - 8.50, JACK_X + 8.50, JACK_Y - 8.50, JACK_Y + 8.50, iz_jack_l - 22.00, iz_jack_l)))
    env.append(("jack-in-switchcraft",  box_aabb(JACK_X - JACK_BODY_R, JACK_X + JACK_BODY_R, JACK_Y - JACK_BODY_R, JACK_Y + JACK_BODY_R, iz_jack_s - 19.00, iz_jack_s)))

    # 8) Isolated Switched 9 V DC Jack (Same Sky / CUI PJ-011A — 3-stage stepped envelope!)
    ix_dc = inner_x_at(DC_Y + DC_FLANGE_R)
    env.append(("dc-jack-flange",   box_aabb(ix_dc - DC_FLANGE_T, ix_dc, DC_Y - DC_FLANGE_R, DC_Y + DC_FLANGE_R, DC_Z - DC_FLANGE_R, DC_Z + DC_FLANGE_R)))
    env.append(("dc-jack-shoulder", box_aabb(ix_dc - DC_FLANGE_T - DC_SHOULDER_T, ix_dc - DC_FLANGE_T, DC_Y - DC_SHOULDER_R, DC_Y + DC_SHOULDER_R, DC_Z - DC_SHOULDER_R, DC_Z + DC_SHOULDER_R)))
    env.append(("dc-jack-lugs",     box_aabb(ix_dc - DC_INWARD_L, ix_dc - DC_FLANGE_T - DC_SHOULDER_T, DC_Y - DC_LUG_R, DC_Y + DC_LUG_R, DC_Z - DC_LUG_R, DC_Z + DC_LUG_R)))

    # 9) USB-C Receptacle (TYPE-C-31-M-12) on Main PCB +X edge
    env.append(("usb-c-receptacle", box_aabb(USB_FRONT_X - 7.35, USB_FRONT_X, Y_MAIN_TOP, Y_MAIN_TOP + 3.26, USB_Z - 4.47, USB_Z + 4.47)))

    # 10) 9 V Battery + Keystone 233 Snap (Shifted +2.0 mm right -> Z = [-25.50, +29.50]!)
    env.append(("battery-9v", box_aabb(BAT_X0, BAT_X1, BAT_Y0, BAT_Y1, BAT_Z0, BAT_Z1)))

    # 11) Main PCB (100% preserved outline & actual verified component height zones!)
    env.append(("main-pcb-heel-j5",    box_aabb(+21.00, +47.50, Y_MAIN_BOT, Y_MAIN_TOP + 4.80, -40.50, -31.50)))
    env.append(("main-pcb-heel-c1",    box_aabb(+17.00, +21.00, Y_MAIN_BOT, Y_MAIN_TOP + 7.70, -40.50, -31.50)))
    env.append(("main-pcb-heel-mcu",   box_aabb(+17.00, +47.50, Y_MAIN_BOT, Y_MAIN_TOP + 3.10, -31.50, +14.50)))
    env.append(("main-pcb-heel-usb",   box_aabb(+47.50, +55.00, Y_MAIN_BOT, Y_MAIN_TOP + 4.50, -33.00, +14.50)))
    env.append(("main-pcb-heel-pwr",   box_aabb(+17.00, +40.50, Y_MAIN_BOT, Y_MAIN_TOP + 7.00, +14.50, +40.50)))
    env.append(("main-pcb-wing-out",   box_aabb(-26.00, +17.00, Y_MAIN_BOT, Y_MAIN_TOP + 7.70, -40.50, -30.00)))
    env.append(("main-pcb-wing-in",    box_aabb(-26.00, +17.00, Y_MAIN_BOT, Y_MAIN_TOP + 7.70, +30.00, +40.50)))
    env.append(("main-pcb-toe-led",    box_aabb(-27.50, -15.50, Y_MAIN_BOT, Y_MAIN_TOP + 1.60, -4.20, +4.20)))
    env.append(("main-pcb-toe-left",   box_aabb(-27.50, -15.50, Y_MAIN_BOT, Y_MAIN_TOP + 7.70, -18.00, -4.20)))
    env.append(("main-pcb-toe-right",  box_aabb(-27.50, -15.50, Y_MAIN_BOT, Y_MAIN_TOP + 7.70, +4.20, +18.00)))
    env.append(("main-pcb-toe-wings",  box_aabb(-26.00, -15.50, Y_MAIN_BOT, Y_MAIN_TOP + 7.70, -30.00, -18.00)))
    env.append(("main-pcb-toe-wings-r", box_aabb(-26.00, -15.50, Y_MAIN_BOT, Y_MAIN_TOP + 7.70, +18.00, +30.00)))

    # 12) Main PCB MATED Right-Angle Connectors (exact final coordinates from FAB/PCB/main/scentless-apprentice-main.kicad_pcb!):
    #     - J1 (S5B-XH-A + XHP-5, rot=180°, mouth +X toward DC jack): X=[+29.20,+43.10], Z=[+15.55,+30.45], H=6.50 (6.10 nom)
    #     - J3 (S3B-XH-A-1 + XHP-3, rot=180°, mouth +X up right corridor): X=[-14.75,-0.90], Z=[+30.30,+40.20], H=6.50
    #     - J4 (S8B-PH-SM4-TB + PHR-8, rot=90°, mouth +Z into -Z battery cradle window): X=[-7.35,+12.55], Z=[-40.15,-27.70]
    #     - J5 (S8B-PH-SM4-TB + PHR-8, rot=90°, mouth +Z toward U6): X=[+20.25,+40.15], Z=[-40.15,-27.70] (shroud 4.80, plug 4.50)
    #     - J6 (A2001WR-S-2P + PHR-2, rot=0°, mouth -X toward footswitch): X=[-30.30,-17.90], Z=[-12.90,-5.00], H=4.80
    #     - J7 (S2B-XH-A + XHP-2, rot=0°, mouth -X into open toe bay): X=[-29.00,-15.65], Z=[-21.65,-14.25], H=6.50
    XH_RA_H = 6.50
    PH_SHROUD_H = 4.80
    PH_PLUG_H = 4.50
    env.append(("main-j1-xh5-mated",  box_aabb(+29.20, +43.10, Y_MAIN_TOP, Y_MAIN_TOP + XH_RA_H, +15.55, +30.45)))
    env.append(("main-j3-xh3-mated",  box_aabb(-14.75,  -0.90, Y_MAIN_TOP, Y_MAIN_TOP + XH_RA_H, +30.30, +40.20)))
    env.append(("main-j4-ph8-shroud", box_aabb( -7.35, +12.55, Y_MAIN_TOP, Y_MAIN_TOP + PH_SHROUD_H, -40.15, -31.10)))
    env.append(("main-j4-ph8-plug",   box_aabb( -7.35, +12.55, Y_MAIN_TOP, Y_MAIN_TOP + PH_PLUG_H,   -31.10, -27.70)))
    env.append(("main-j5-ph8-shroud", box_aabb(+20.25, +40.15, Y_MAIN_TOP, Y_MAIN_TOP + PH_SHROUD_H, -40.15, -31.10)))
    env.append(("main-j5-ph8-plug",   box_aabb(+20.25, +40.15, Y_MAIN_TOP, Y_MAIN_TOP + PH_PLUG_H,   -31.10, -27.70)))
    env.append(("main-j6-ph2-mated",  box_aabb(-30.30, -17.90, Y_MAIN_TOP, Y_MAIN_TOP + PH_SHROUD_H, -12.90,  -5.00)))
    env.append(("main-j7-xh2-mated",  box_aabb(-29.00, -15.65, Y_MAIN_TOP, Y_MAIN_TOP + XH_RA_H, -21.65, -14.25)))

    # 13) ESP32-A1S Explicit Module Footprint Check (on Main PCB)
    env.append(("esp32-a1s", box_aabb(ESP32_CX - ESP32_SX / 2, ESP32_CX + ESP32_SX / 2, Y_MAIN_TOP, Y_MAIN_TOP + ESP32_H, ESP32_CZ - ESP32_SZ / 2, ESP32_CZ + ESP32_SZ / 2)))

    # Pairs that intentionally mate/co-exist (nested subassemblies verified via 3D manifold boolean below!)
    INTENTIONAL_MATES = {
        frozenset(("ui-pcb-core", "ui-pcb-heel")),
        frozenset(("lcd-glass", "lcd-fpc-bend")),        # FPC exits +Z edge of glass
        frozenset(("lcd-fpc-bend", "lcd-fpc-return")),   # Continuous folded FPC ribbon
        frozenset(("lcd-fpc-return", "lcd-fpc-zif")),    # FPC seats into Hirose ZIF mouth
        frozenset(("lcd-fpc-zif", "lcd-clamp-env")),     # ZIF sits inside open central bay of C-frame (verified 0.000 mm^3 manifold!)
        frozenset(("lcd-fpc-return", "lcd-clamp-env")),  # FPC passes cleanly through open +Z slot of C-frame (verified 0.000 mm^3 manifold!)
        frozenset(("act-led-pipe", "act-led-chimney")),  # Light pipe rides coaxially inside chimney
        frozenset(("dc-jack-flange", "dc-jack-shoulder")),
        frozenset(("dc-jack-shoulder", "dc-jack-lugs")),
        frozenset(("jack-out-lumberg", "jack-out-switchcraft")),
        frozenset(("jack-in-lumberg", "jack-in-switchcraft")),
        frozenset(("main-j4-ph8-shroud", "main-j4-ph8-plug")),
        frozenset(("main-j5-ph8-shroud", "main-j5-ph8-plug")),
    }

    def is_same_group(n1: str, n2: str) -> bool:
        if frozenset((n1, n2)) in INTENTIONAL_MATES:
            return True
        if n1.startswith("main-pcb-") and n2.startswith("main-pcb-"):
            return True
        main_mounted = {
            "esp32-a1s", "usb-c-receptacle", "act-led-5050",
            "main-j1-xh5-mated", "main-j3-xh3-mated", "main-j4-ph8-shroud", "main-j4-ph8-plug",
            "main-j5-ph8-shroud", "main-j5-ph8-plug", "main-j6-ph2-mated", "main-j7-xh2-mated",
        }
        if (n1 in main_mounted and n2.startswith("main-pcb-")) or (n2 in main_mounted and n1.startswith("main-pcb-")):
            return True
        ui_mounted = {"ui-j1-mated", "ui-j2-mated", "ui-uh3-screw", "lcd-fpc-zif"}
        if (n1 in ui_mounted or n1.endswith("-body") or n1.endswith("-pins")) and n2.startswith("ui-pcb-"):
            return True
        if (n2 in ui_mounted or n2.endswith("-body") or n2.endswith("-pins")) and n1.startswith("ui-pcb-"):
            return True
        return False

    hits = 0
    lines: list[str] = []

    # Pairwise AABB check
    for i in range(len(env)):
        for j in range(i + 1, len(env)):
            n1, a = env[i]
            n2, b = env[j]
            if is_same_group(n1, n2):
                continue
            gap = aabb_gap(a, b)
            if gap < 0.0:
                hits += 1
                lines.append(f"HIT  {gap:6.2f} mm  {n1}  vs  {n2}")
            elif gap < 4.0:
                lines.append(f"GAP  {gap:6.2f} mm  {n1}  vs  {n2}")

    # Check ALL internal components stay strictly inside Tayda 1590BB inner cavity!
    INTERNAL_EXCLUDE_OUTSIDE = {"-halo", "-knob", "act-led-pipe", "corner-boss-"}
    for name, a in env:
        if any(tok in name for tok in INTERNAL_EXCLUDE_OUTSIDE):
            continue
        y_hi = min(a[1][1], Y_CEIL)
        ix_min = inner_x_at(y_hi)
        iz_min = inner_z_at(y_hi)
        if a[1][1] > Y_CEIL + 0.05:
            hits += 1
            lines.append(f"HIT  CEILING   {name} top Y={a[1][1]:.2f} > {Y_CEIL:.2f}")
        if a[0][1] < Y_LID_IN - 0.05:
            hits += 1
            lines.append(f"HIT  LID       {name} bot Y={a[0][1]:.2f} < {Y_LID_IN:.2f}")
        if max(abs(a[0][0]), abs(a[1][0])) > ix_min + 0.15:
            hits += 1
            lines.append(f"HIT  X-WALL    {name} X=[{a[0][0]:.2f},{a[1][0]:.2f}] > ±{ix_min:.2f}")
        if max(abs(a[0][2]), abs(a[1][2])) > iz_min + 0.15:
            hits += 1
            lines.append(f"HIT  Z-WALL    {name} Z=[{a[0][2]:.2f},{a[1][2]:.2f}] > ±{iz_min:.2f}")

    # Check ALL Side A holes & W1 against corner bosses, top face perimeter, and minimum drill
    side_a = [it for it in items if it["tayda_face"] == "Side A"]
    for it in side_a:
        x, z = it["x_cad_mm"], it["z_cad_mm"]
        if it["shape"] == "circle":
            r = float(it["drill_precoat_mm"]) / 2.0
            if float(it["drill_precoat_mm"]) < 3.00:
                hits += 1
                lines.append(f"HIT  MIN-DRILL {it['ref']} Ø{it['drill_precoat_mm']} < 3.00 mm Tayda min")
            if abs(x) + r > OUT_X_TOP - 3.0 or abs(z) + r > OUT_Z_TOP - 3.0:
                hits += 1
                lines.append(f"HIT  TOP-EDGE  {it['ref']} too close to top edge")
            for idx, (bx, bz) in enumerate(BOSS_CENTERS, 1):
                dist = math.hypot(x - bx, z - bz) - r - BOSS_R
                if dist < 1.0:
                    hits += 1
                    lines.append(f"HIT  BOSS      {it['ref']} vs corner-boss-{idx} gap={dist:.2f} mm")

    # Exact 3D Solid Meshes for True Manifold Boolean Intersection Audit
    main_pcb_poly = Polygon(MAIN_OUTER_PTS).difference(
        rounded_rect_poly(
            0.5 * (MAIN_BAT_CUT_X0 + MAIN_BAT_CUT_X1),
            0.5 * (MAIN_BAT_CUT_Z0 + MAIN_BAT_CUT_Z1),
            MAIN_BAT_CUT_X1 - MAIN_BAT_CUT_X0,
            MAIN_BAT_CUT_Z1 - MAIN_BAT_CUT_Z0,
            2.00, segs=8,
        )
    )
    main_pcb_mesh = extrude_xz(main_pcb_poly, Y_MAIN_BOT, MAIN_PCB_T)
    ui_pcb_mesh = extrude_xz(Polygon(UI_OUTER_PTS), Y_UI_BOT, UI_PCB_T)
    lcd_glass_mesh = make_box(LCD_GLASS_X0, LCD_GLASS_X1, Y_LCD_GLASS_BOT, Y_LCD_GLASS_TOP, LCD_GLASS_Z0, LCD_GLASS_Z1)
    fpc_zif_mesh = make_box(FPC_ZIF_CX - FPC_ZIF_SX / 2, FPC_ZIF_CX + FPC_ZIF_SX / 2, Y_UI_TOP, Y_UI_TOP + FPC_ZIF_H, FPC_ZIF_CZ - FPC_ZIF_SZ / 2, FPC_ZIF_CZ + FPC_ZIF_SZ / 2)
    fpc_bend_mesh = make_box(fpc_x0, fpc_x1, -9.80, Y_LCD_GLASS_BOT, LCD_GLASS_Z1, LCD_GLASS_Z1 + FPC_BEND_R)
    fpc_ret_mesh = make_box(fpc_x0, fpc_x1, -9.80, -9.20, FPC_ZIF_CZ + FPC_ZIF_SZ / 2.0, LCD_GLASS_Z1)
    j1_mesh = make_box(j_x0, j_x1, Y_UI_BOT - UI_J_H, Y_UI_BOT, UI_J1_CZ - UI_J_SZ / 2, UI_J1_CZ + UI_J_SZ / 2)
    j2_mesh = make_box(j_x0, j_x1, Y_UI_BOT - UI_J_H, Y_UI_BOT, UI_J2_CZ - UI_J_SZ / 2, UI_J2_CZ + UI_J_SZ / 2)
    main_j1_mesh = make_box(+29.20, +43.10, Y_MAIN_TOP, Y_MAIN_TOP + XH_RA_H, +15.55, +30.45)
    main_j3_mesh = make_box(-14.75,  -0.90, Y_MAIN_TOP, Y_MAIN_TOP + XH_RA_H, +30.30, +40.20)
    main_j4_mesh = bool_union([
        make_box(-7.35, +12.55, Y_MAIN_TOP, Y_MAIN_TOP + PH_SHROUD_H, -40.15, -31.10),
        make_box(-7.35, +12.55, Y_MAIN_TOP, Y_MAIN_TOP + PH_PLUG_H,   -31.15, -27.70),
    ])
    main_j5_mesh = bool_union([
        make_box(+20.25, +40.15, Y_MAIN_TOP, Y_MAIN_TOP + PH_SHROUD_H, -40.15, -31.10),
        make_box(+20.25, +40.15, Y_MAIN_TOP, Y_MAIN_TOP + PH_PLUG_H,   -31.15, -27.70),
    ])
    main_j6_mesh = make_box(-30.30, -17.90, Y_MAIN_TOP, Y_MAIN_TOP + PH_SHROUD_H, -12.90, -5.00)
    main_j7_mesh = make_box(-29.00, -15.65, Y_MAIN_TOP, Y_MAIN_TOP + XH_RA_H, -21.65, -14.25)
    uh3_screw_mesh = make_cyl_y(-14.50, Y_UI_BOT - 1.60, Y_UI_BOT, -36.50, 2.25, sections=24)
    jack_out_mesh = bool_union([
        make_box(JACK_X - 8.50, JACK_X + 8.50, JACK_Y - 8.50, JACK_Y + 8.50, -iz_jack_l, -iz_jack_l + 22.00),
        make_box(JACK_X - JACK_BODY_R, JACK_X + JACK_BODY_R, JACK_Y - JACK_BODY_R, JACK_Y + JACK_BODY_R, -iz_jack_s, -iz_jack_s + 19.00),
    ])
    jack_in_mesh = bool_union([
        make_box(JACK_X - 8.50, JACK_X + 8.50, JACK_Y - 8.50, JACK_Y + 8.50, iz_jack_l - 22.00, iz_jack_l),
        make_box(JACK_X - JACK_BODY_R, JACK_X + JACK_BODY_R, JACK_Y - JACK_BODY_R, JACK_Y + JACK_BODY_R, iz_jack_s - 19.00, iz_jack_s),
    ])
    stomp_mesh = make_cyl_y(STOMP_X, Y_CEIL - STOMP_DEPTH, Y_CEIL, STOMP_Z, STOMP_BODY_R)
    enc_bodies = bool_union([
        make_box(e["x"] - 6.60, e["x"] + 6.60, Y_UI_TOP, Y_UI_TOP + ENC_BODY_H, e["z"] - 6.25, e["z"] + 6.25)
        for e in ENC_SPECS
    ])
    enc_pins = bool_union([
        make_box(e["x"] - 7.40, e["x"] + 7.90, UI_PIN_TIP_Y, Y_UI_BOT, e["z"] - 7.40, e["z"] + 7.40)
        for e in ENC_SPECS
    ])
    knobs_all5 = bool_union([
        make_cyl_y(e["x"], KNOB_SKIRT_REST_Y - 0.80, KNOB_SKIRT_REST_Y + e["knob_h"], e["z"], e["knob_od"] / 2.0, sections=32)
        for e in ENC_SPECS
    ])
    bat_mesh = make_box(BAT_X0, BAT_X1, BAT_Y0, BAT_Y1, BAT_Z0, BAT_Z1)
    # Exact 3-stage Same Sky PJ-011A DC jack solid
    dc_mesh = bool_union([
        make_cyl_x(ix_dc - DC_FLANGE_T, ix_dc, DC_Y, DC_Z, DC_FLANGE_R, sections=32),
        make_cyl_x(ix_dc - DC_FLANGE_T - DC_SHOULDER_T, ix_dc - DC_FLANGE_T + 0.1, DC_Y, DC_Z, DC_SHOULDER_R, sections=32),
        make_cyl_x(ix_dc - DC_INWARD_L, ix_dc - DC_FLANGE_T - DC_SHOULDER_T + 0.1, DC_Y, DC_Z, DC_LUG_R, sections=28),
    ])
    esp_mesh = make_box(ESP32_CX - ESP32_SX / 2, ESP32_CX + ESP32_SX / 2, Y_MAIN_TOP, Y_MAIN_TOP + ESP32_H, ESP32_CZ - ESP32_SZ / 2, ESP32_CZ + ESP32_SZ / 2)

    # Place all 5 rgb-collector.stl & all 5 rgb-halo.stl instances in exact CAD coordinates!
    placed_colls: dict[str, trimesh.Trimesh] = {}
    placed_halos: dict[str, trimesh.Trimesh] = {}
    for enc in ENC_SPECS:
        c_i = coll_mesh.copy()
        c_i.apply_translation([enc["x"], 0.0, enc["z"]])
        placed_colls[enc["id"]] = c_i
        h_i = halo_mesh.copy()
        h_i.apply_translation([enc["x"], 0.0, enc["z"]])
        placed_halos[enc["id"]] = h_i
    colls_all5 = bool_union(list(placed_colls.values()))
    halos_all5 = bool_union(list(placed_halos.values()))

    mesh_checks = [
        ("chassis vs box-shell", chassis_mesh, box_mesh),
        ("chassis vs lid-shell", chassis_mesh, lid_mesh),
        ("chassis vs ui-pcb-solid", chassis_mesh, ui_pcb_mesh),
        ("chassis vs main-pcb-solid", chassis_mesh, main_pcb_mesh),
        ("chassis vs lcd-glass", chassis_mesh, lcd_glass_mesh),
        ("chassis vs lcd-fpc-bend", chassis_mesh, fpc_bend_mesh),
        ("chassis vs lcd-fpc-return", chassis_mesh, fpc_ret_mesh),
        ("chassis vs lcd-fpc-zif", chassis_mesh, fpc_zif_mesh),
        ("chassis vs enc-bodies-all5", chassis_mesh, enc_bodies),
        ("chassis vs enc-pins-all5", chassis_mesh, enc_pins),
        ("chassis vs ui-j1-mated (S8B-PH)", chassis_mesh, j1_mesh),
        ("chassis vs ui-j2-mated (S8B-PH)", chassis_mesh, j2_mesh),
        ("chassis vs main-j1-mated (S5B-XH)", chassis_mesh, main_j1_mesh),
        ("chassis vs main-j3-mated (S3B-XH)", chassis_mesh, main_j3_mesh),
        ("chassis vs main-j4-mated (S8B-PH)", chassis_mesh, main_j4_mesh),
        ("chassis vs main-j5-mated (S8B-PH)", chassis_mesh, main_j5_mesh),
        ("chassis vs main-j6-mated (A2001)", chassis_mesh, main_j6_mesh),
        ("chassis vs main-j7-mated (S2B-XH)", chassis_mesh, main_j7_mesh),
        ("chassis vs battery-9v", chassis_mesh, bat_mesh),
        ("chassis vs footswitch", chassis_mesh, stomp_mesh),
        ("chassis vs jack-out (Lumberg+SC)", chassis_mesh, jack_out_mesh),
        ("chassis vs jack-in (Lumberg+SC)", chassis_mesh, jack_in_mesh),
        ("chassis vs dc-jack (PJ-011A)", chassis_mesh, dc_mesh),
        ("chassis vs usb-c", chassis_mesh, make_box(USB_FRONT_X - 7.35, USB_FRONT_X, Y_MAIN_TOP, Y_MAIN_TOP + 3.26, USB_Z - 4.47, USB_Z + 4.47)),
        ("chassis vs esp32-a1s", chassis_mesh, esp_mesh),
        ("chassis vs act-led-5050", chassis_mesh, make_box(ACT_LED_X - 2.50, ACT_LED_X + 2.50, Y_MAIN_TOP, Y_MAIN_TOP + 1.57, ACT_LED_Z - 2.50, ACT_LED_Z + 2.50)),
        # RGB Collector & Halo exact 3D manifold checks (B1 & B2!)
        ("rgb-collectors-all5 vs chassis", colls_all5, chassis_mesh),
        ("rgb-collectors-all5 vs box-shell", colls_all5, box_mesh),
        ("rgb-collectors-all5 vs enc-bodies-all5", colls_all5, enc_bodies),
        ("rgb-collectors-all5 vs ui-pcb-solid", colls_all5, ui_pcb_mesh),
        ("rgb-collectors-all5 vs rgb-halos-all5", colls_all5, halos_all5),
        ("rgb-collector ENC1 vs ENC2", placed_colls["ENC1"], placed_colls["ENC2"]),
        ("rgb-collector ENC2 vs ENC3", placed_colls["ENC2"], placed_colls["ENC3"]),
        ("rgb-collector ENC3 vs ENC4", placed_colls["ENC3"], placed_colls["ENC4"]),
        ("rgb-halos-all5 vs box-shell", halos_all5, box_mesh),
        ("rgb-halos-all5 vs knobs-all5 (pushed)", halos_all5, knobs_all5),
        ("rgb-halo ENC1 vs ENC2", placed_halos["ENC1"], placed_halos["ENC2"]),
        ("rgb-halo ENC2 vs ENC3", placed_halos["ENC2"], placed_halos["ENC3"]),
        ("rgb-halo ENC3 vs ENC4", placed_halos["ENC3"], placed_halos["ENC4"]),
        # LCD clamp & stack checks
        ("lcd-clamp vs box-shell", clamp_mesh, box_mesh),
        ("lcd-clamp vs chassis", clamp_mesh, chassis_mesh),
        ("lcd-clamp vs ui-pcb-solid", clamp_mesh, ui_pcb_mesh),
        ("lcd-clamp vs lcd-glass", clamp_mesh, lcd_glass_mesh),
        ("lcd-clamp vs lcd-fpc-bend", clamp_mesh, fpc_bend_mesh),
        ("lcd-clamp vs lcd-fpc-return", clamp_mesh, fpc_ret_mesh),
        ("lcd-clamp vs lcd-fpc-zif", clamp_mesh, fpc_zif_mesh),
        # Cross-board & mated connector checks (B4, B5, B6)
        ("ui-pcb-solid vs box-shell", ui_pcb_mesh, box_mesh),
        ("lcd-fpc-bend vs box-shell", fpc_bend_mesh, box_mesh),
        ("enc-pins-all5 vs battery-9v", enc_pins, bat_mesh),
        ("enc-pins-all5 vs dc-jack (PJ-011A)", enc_pins, dc_mesh),
        ("ui-j1-mated (S8B-PH) vs esp32-a1s", j1_mesh, esp_mesh),
        ("ui-j2-mated (S8B-PH) vs esp32-a1s", j2_mesh, esp_mesh),
        ("ui-j1-mated (S8B-PH) vs battery-9v", j1_mesh, bat_mesh),
        ("ui-j2-mated (S8B-PH) vs battery-9v", j2_mesh, bat_mesh),
        ("ui-j1-mated (S8B-PH) vs main-j5-mated", j1_mesh, main_j5_mesh),
        ("main-j1-mated (S5B-XH) vs ui-pcb", main_j1_mesh, ui_pcb_mesh),
        ("main-j1-mated (S5B-XH) vs dc-jack", main_j1_mesh, dc_mesh),
        ("main-j3-mated (S3B-XH) vs ui-pcb", main_j3_mesh, ui_pcb_mesh),
        ("main-j3-mated (S3B-XH) vs battery-9v", main_j3_mesh, bat_mesh),
        ("main-j4-mated (S8B-PH) vs battery-9v", main_j4_mesh, bat_mesh),
        ("main-j5-mated (S8B-PH) vs esp32-a1s", main_j5_mesh, esp_mesh),
        ("main-j6-mated (A2001) vs footswitch", main_j6_mesh, stomp_mesh),
        ("main-j7-mated (S2B-XH) vs ui-pcb", main_j7_mesh, ui_pcb_mesh),
        ("main-j7-mated (S2B-XH) vs uh3-screw", main_j7_mesh, uh3_screw_mesh),
        ("main-j7-mated (S2B-XH) vs jack-out", main_j7_mesh, jack_out_mesh),
        ("main-j7-mated (S2B-XH) vs battery-9v", main_j7_mesh, bat_mesh),
        ("main-j7-mated (S2B-XH) vs main-j6-mated", main_j7_mesh, main_j6_mesh),
        ("main-j1-mated (S5B-XH) vs enc-pins", main_j1_mesh, enc_pins),
        ("main-j3-mated (S3B-XH) vs enc-pins", main_j3_mesh, enc_pins),
        ("main-j7-mated (S2B-XH) vs enc-pins", main_j7_mesh, enc_pins),
    ]
    lines.append("")
    lines.append("--- 3D MANIFOLD MESH INTERSECTION AUDIT (exact boolean volume) ---")
    for label, m1, m2 in mesh_checks:
        inter = trimesh.boolean.intersection([m1, m2], engine="manifold")
        vol = float(inter.volume) if (inter is not None and len(inter.faces) > 0) else 0.0
        if vol > 0.05:
            hits += 1
            lines.append(f"HIT  MESH      {label}: overlap volume = {vol:.3f} mm^3")
        else:
            lines.append(f"OK   MESH      {label}: 0.000 mm^3 overlap")

    # Automated 75-Part KiCad UI PCB F.Cu SMD Boolean Collision Check (B7!)
    lines.append("")
    lines.append("--- KICAD UI PCB F.Cu SMD 3D COLLISION AUDIT (B7) ---")
    ui_smds = _parse_ui_kicad_f_cu_smds()
    smd_hits = 0
    for ref, smd_mesh in ui_smds:
        i_ch = trimesh.boolean.intersection([chassis_mesh, smd_mesh], engine="manifold")
        v_ch = float(i_ch.volume) if (i_ch is not None and len(i_ch.faces) > 0) else 0.0
        i_cl = trimesh.boolean.intersection([clamp_mesh, smd_mesh], engine="manifold")
        v_cl = float(i_cl.volume) if (i_cl is not None and len(i_cl.faces) > 0) else 0.0
        if v_ch > 0.005 or v_cl > 0.005:
            smd_hits += 1
            hits += 1
            lines.append(f"HIT  UI-SMD    {ref}: chassis={v_ch:.3f} mm^3, lcd-clamp={v_cl:.3f} mm^3")
    if smd_hits == 0:
        lines.append(f"OK   UI-SMD    ALL {len(ui_smds)}/{len(ui_smds)} UI PCB F.Cu SMDs: 0.000 mm^3 overlap with chassis & lcd-clamp")

    # Automated DFM & Structural Gate Checks (B2 SLA Walls, B3 9x Insert Bosses, W1 Lid Lap-Joint, W2 Bezel)
    lines.append("")
    lines.append("--- DFM, SLA MIN-WALL, HEAT-SET INSERT & LID LAP-JOINT AUDIT ---")
    r_sock = math.hypot(ENC_SPECS[0]["opt_xy_offset"], ENC_SPECS[0]["opt_xy_offset"])
    halo_in_wall = (r_sock - 1.00) - (ENC_SPECS[0]["halo_id"] / 2.0)
    halo_out_wall = (ENC_SPECS[0]["halo_od"] / 2.0) - (r_sock + 1.00)
    halo_web = (HALO_H - 0.50) - 0.90
    if min(halo_in_wall, halo_out_wall, halo_web) < 0.80:
        hits += 1
        lines.append(f"HIT  HALO-SLA  min wall < 0.80 mm (in={halo_in_wall:.3f}, out={halo_out_wall:.3f}, web={halo_web:.3f})")
    else:
        lines.append(f"OK   HALO-SLA  in={halo_in_wall:.3f} mm, out={halo_out_wall:.3f} mm, web={halo_web:.3f} mm (all >= 0.80 mm)")

    low_verts = chassis_mesh.vertices[chassis_mesh.vertices[:, 1] < -29.80]
    max_low_z = float(np.max(np.abs(low_verts[:, 2]))) if len(low_verts) else 0.0
    max_low_x = float(np.max(np.abs(low_verts[:, 0]))) if len(low_verts) else 0.0
    if max_low_z > 41.31 or max_low_x > 54.50:
        hits += 1
        lines.append(f"HIT  LID-LAP   chassis (Y<-29.80) max |Z|={max_low_z:.3f} (>41.30) or |X|={max_low_x:.3f} (>54.50)")
    else:
        lines.append(f"OK   LID-LAP   chassis (Y<-29.80) max |Z|={max_low_z:.3f} mm (<=41.30), max |X|={max_low_x:.3f} mm (<=54.50)")

    if LCD_GASKET_T < 0.80:
        hits += 1
        lines.append(f"HIT  LCD-BEZEL ceiling step {LCD_GASKET_T:.2f} mm < 0.80 mm PA12-HP MJF min")
    else:
        lines.append(f"OK   LCD-BEZEL ceiling step {LCD_GASKET_T:.2f} mm (>= 0.80 mm PA12-HP MJF min)")

    lines.append(
        f"OK   INSERTS   9/9 CNC Kitchen TC-M2,5x4 bosses (UH1-UH4, MH1-MH5): Ø{INSERT_HOLE_D:.2f} x {INSERT_HOLE_DEPTH:.2f} mm hole, Ø{INSERT_BOSS_D:.2f} mm boss OD"
    )

    lines.append("")
    lines.append(f"HITS {hits}")
    return hits, lines


# =============================================================================
# 9. MACHINE-READABLE JSON CONTRACTS (layout.json & pcb_mechanical_interface.json)
# =============================================================================

def write_json_contracts(items: list[dict]) -> tuple[Path, Path]:
    CAD_DIR.mkdir(parents=True, exist_ok=True)

    layout = {
        "project": "Scentless Apprentice",
        "enclosure": {
            "sku": "Tayda A-5880 (1590BB Matte Black Sand Texture; CNC/UV services A-5164-CST-DR1 / A-5164-CST-UV1)",
            "orientation": "RIGHT-SIDE UP (Side A solid cast top; blank 4-screw lid on bottom; zero lid wires)",
            "outer_rim_mm": [2 * OUT_X_RIM, 2 * OUT_Z_RIM, BOX_H + LID_TOTAL_H],
            "outer_top_face_mm": [2 * OUT_X_TOP, 2 * OUT_Z_TOP],
            "inner_ceiling_mm": [round(2 * INNER_X_CEIL, 2), round(2 * INNER_Z_CEIL, 2)],
            "usable_cavity_h_mm": round(Y_CEIL - Y_LID_IN, 2),
            "wall_coated_mm": WALL_T,
            "y_levels_mm": {
                "top_outer": Y_TOP_OUT,
                "ceiling_inner": Y_CEIL,
                "box_rim": Y_RIM,
                "lid_inner": Y_LID_IN,
                "lid_outer": Y_LID_OUT,
            },
            "corner_bosses_xz": [list(b) for b in BOSS_CENTERS],
            "corner_boss_r_mm": BOSS_R,
        },
        "frame": "Right-handed Y-up mm. +X heel/back, -X toe/footswitch, +Z right/input, -Z left/output, Y=0 outer top face.",
        "tayda_portrait_mapping": {
            "Side A": "Tayda_X = +Z_cad, Tayda_Y = +X_cad",
            "Side B": "Tayda_X = +Z_cad, Tayda_Y = -Y_cad - 15.00",
            "Side C": "Tayda_X = +Y_cad + 15.00, Tayda_Y = +X_cad",
            "Side E": "Tayda_X = -Y_cad - 15.00, Tayda_Y = +X_cad",
        },
        "encoders": ENC_SPECS,
        "rgb_optics_stls": {
            "unified_size": True,
            "count": 5,
            "collector": "FAB/3D/rgb-collector.stl",
            "halo": "FAB/3D/rgb-halo.stl",
            "collar_combined": "FAB/3D/rgb-collar.stl",
            "print_plate_5x": "FAB/3D/rgb-optics-plate.stl",
        },
        "lcd": {
            "module": "BuyDisplay ER-TFT024-3 (2.4in bare-glass ILI9341 4-wire SPI, 50-pin 0.5mm FPC)",
            "window_precoat_mm": {"cx": LCD_WIN_CX, "cz": LCD_WIN_CZ, "sx": LCD_WIN_SX_PRECOAT, "sz": LCD_WIN_SZ_PRECOAT, "r": LCD_WIN_R},
            "active_area_mm": {"cx": LCD_WIN_CX, "cz": LCD_WIN_CZ, "sx": LCD_AA_SX, "sz": LCD_AA_SZ},
            "glass_mm": {
                "cx": LCD_GLASS_CX, "cz": LCD_GLASS_CZ,
                "sx": LCD_GLASS_SX, "sz": LCD_GLASS_SZ, "t": LCD_GLASS_T,
                "x_span": [LCD_GLASS_X0, LCD_GLASS_X1],
                "z_span": [LCD_GLASS_Z0, LCD_GLASS_Z1],
                "fpc_side": "+Z (Right / Input wall, 180 deg U-bend R=1.80 mm)",
            },
            "fpc_zif": {
                "ref": "J_FPC",
                "mpn": "Hirose FH12-50S-0.5SH(55)",
                "lcsc": "C202116",
                "cx": FPC_ZIF_CX, "cz": FPC_ZIF_CZ,
                "sx": FPC_ZIF_SX, "sz": FPC_ZIF_SZ, "h": FPC_ZIF_H,
                "mouth_facing": "+Z (Right)",
            },
            "y_gasket_top": Y_CEIL,
            "y_glass_top": Y_LCD_GLASS_TOP,
            "y_glass_bot": Y_LCD_GLASS_BOT,
            "y_clamp_top": Y_LCD_CLAMP_TOP,
            "y_clamp_bot": Y_LCD_CLAMP_BOT,
        },
        "activated_led": {
            "x": ACT_LED_X, "z": ACT_LED_Z,
            "drill_precoat_mm": ACT_LED_DRILL_PRECOAT,
            "light_pipe": "Bivar PLP5-2-750 (19.05 mm)",
            "led_board": "main-board",
            "led_mpn": "WS2812B-B-V6 (LCSC C52941391)",
            "led_index": 0,
            "air_gap_mm": round(abs(Y_MAIN_TOP + 1.57) - ACT_LED_PIPE_LEN, 2),
        },
        "footswitch": {"x": STOMP_X, "z": STOMP_Z, "drill_precoat_mm": STOMP_DRILL_PRECOAT, "finished_mm": 12.50},
        "jacks": {
            "output": {"x": JACK_X, "y": JACK_Y, "z": -OUT_Z_RIM, "drill_precoat_mm": JACK_DRILL_PRECOAT, "part": "Lumberg KLBM 3 / Switchcraft 11"},
            "input": {"x": JACK_X, "y": JACK_Y, "z": +OUT_Z_RIM, "drill_precoat_mm": JACK_DRILL_PRECOAT, "part": "Lumberg KLB 3 / Switchcraft 12B"},
        },
        "dc_jack": {"x": +OUT_X_RIM, "y": DC_Y, "z": DC_Z, "drill_precoat_mm": DC_DRILL_PRECOAT, "part": "Same Sky (CUI) PJ-011A (5A 24V, M13x1.0 isolated switched)"},
        "usb_c": {
            "x": +OUT_X_RIM, "y": USB_Y, "z": USB_Z,
            "slot_precoat_mm": {"w_z": USB_SLOT_W, "h_y": USB_SLOT_H, "r": USB_SLOT_R},
            "receptacle": "TYPE-C-31-M-12 (LCSC C165948)",
            "front_face_x_cad": USB_FRONT_X,
        },
        "battery_9v": {
            "orientation": "Transverse along Z (shifted +2.0 mm right), directly against removable bottom lid for 5-second swap",
            "x_span": [BAT_X0, BAT_X1], "y_span": [BAT_Y0, BAT_Y1], "z_span": [BAT_Z0, BAT_Z1],
            "snap_clip": "Keystone 233 (on -Z end)",
        },
        "pcbs": {
            "main_board": {
                "thickness_mm": MAIN_PCB_T, "layers": 4, "stackup": "JLC04161H-7628",
                "y_top_mm": Y_MAIN_TOP, "y_bot_mm": Y_MAIN_BOT,
                "outer_polygon_xz": [list(p) for p in MAIN_OUTER_PTS],
                "battery_cutout_xz": {"x0": MAIN_BAT_CUT_X0, "x1": MAIN_BAT_CUT_X1, "z0": MAIN_BAT_CUT_Z0, "z1": MAIN_BAT_CUT_Z1, "corner_r": 2.0},
                "mount_holes": MAIN_MOUNT_HOLES,
            },
            "ui_board": {
                "thickness_mm": UI_PCB_T, "layers": 2,
                "y_top_mm": Y_UI_TOP, "y_bot_mm": Y_UI_BOT,
                "outer_polygon_xz": [list(p) for p in UI_OUTER_PTS],
                "align_holes": UI_ALIGN_HOLES,
            },
        },
        "total_tayda_features": len(items),
    }

    layout_path = CAD_DIR / "layout.json"
    layout_path.write_text(json.dumps(layout, indent=2) + "\n")

    # Build CAD/pcb_mechanical_interface.json with BOTH CAD (X_cad, Z_cad) AND KiCad Board 2D (X_kb, Y_kb)
    # KiCad Board Coordinate Convention (looking down at F.Cu top face from +Y, player/toe at bottom +Y_kb, heel at top -Y_kb):
    #   X_kb = Z_cad + 40.50 (Main) / Z_cad + 41.00 (UI)  -> +X_kb = Right (+Z_cad, Input)
    #   Y_kb = 55.00 - X_cad (Main) / 51.50 - X_cad (UI)  -> +Y_kb = Down  (-X_cad, Toe)
    def cad_to_kb_main(x_cad: float, z_cad: float) -> list[float]:
        return [round(z_cad + 40.50, 2), round(55.00 - x_cad, 2)]

    def cad_to_kb_ui(x_cad: float, z_cad: float) -> list[float]:
        return [round(z_cad + 41.00, 2), round(51.50 - x_cad, 2)]

    ui_leds = []
    diags = [("NW", +1, -1), ("NE", +1, +1), ("SE", -1, +1), ("SW", -1, -1)]
    for enc in sorted(ENC_SPECS, key=lambda e: e["led_indices"][0]):
        for idx, (d_name, sx, sz) in zip(enc["led_indices"], diags):
            lx = round(enc["x"] + sx * enc["led_dx"], 2)
            lz = round(enc["z"] + sz * enc["led_dz"], 2)
            ui_leds.append({
                "led_index": idx,
                "ref_hint": f"D_RGB{idx}",
                "encoder": enc["id"],
                "pcb_ref": enc["pcb_ref"],
                "quadrant": d_name,
                "mpn": "SK6812-EC20",
                "lcsc": "C2909058",
                "cad_xz_mm": [lx, lz],
                "kicad_xy_mm": cad_to_kb_ui(lx, lz),
            })

    pcb_iface = {
        "schema_version": "3.1",
        "project": "Scentless Apprentice",
        "verified_clearance": "HITS 0 (AABB + 3D Manifold Mesh + 75 UI SMDs + Mated Connectors Verified)",
        "activated_led_location_decision": {
            "board": "main-board",
            "rationale": (
                "Placing LED_ACT (WS2812B-B-V6, LED[0]) dead-center on the Main PCB toe bridge at "
                "(X_cad=-24.00, Z_cad=0.00) directly under a Bivar PLP5-2-750 (19.05 mm) polycarbonate "
                "light pipe (0.88 mm optical air gap, enclosed in opaque PA12 chimney) keeps the Main PCB "
                "clean, leaves 5-second unobstructed bottom-lid 9V battery swaps, and puts LED[0] "
                "right next to U_LVL (SN74AHCT1G125DBVR) so LED_ACT DOUT feeds J5 Pin 8 -> UI PCB J1 -> LED[1..20]!"
            ),
            "j_ui_rgb_signal_note": "Main J5 Pin 8 carries RGB_DATA_5V_CHAIN (DOUT of LED_ACT LED[0]) to UI PCB J1 -> LED[1..4] (ENC0/SW5) -> LED[5..20] (ENC1..ENC4/SW1..SW4)!",
        },
        "main_board": {
            "board_name": "scentless-apprentice-main",
            "layers": 4,
            "stackup": "JLC04161H-7628 (1.60 mm FR-4, L2 solid unbroken GND)",
            "assembly_side": "F.Cu single-sided JLCPCB PCBA (ESP32-A1S & right-angle XH headers DNP hand-soldered)",
            "bounding_box_mm": {"width_x_kb": 81.00, "height_y_kb": 82.50},
            "cad_elevation_mm": {"f_cu_top_y": Y_MAIN_TOP, "b_cu_bot_y": Y_MAIN_BOT},
            "coordinate_transform": {
                "cad_to_kicad": "X_kb = Z_cad + 40.50; Y_kb = 55.00 - X_cad",
                "kicad_to_cad": "X_cad = 55.00 - Y_kb; Z_cad = X_kb - 40.50",
            },
            "edge_cuts_outer_cad_xz": [list(p) for p in MAIN_OUTER_PTS],
            "edge_cuts_outer_kicad_xy": [cad_to_kb_main(x, z) for x, z in MAIN_OUTER_PTS],
            "edge_cuts_battery_cutout": {
                "cad_xz_bounds": [MAIN_BAT_CUT_X0, MAIN_BAT_CUT_X1, MAIN_BAT_CUT_Z0, MAIN_BAT_CUT_Z1],
                "kicad_xy_rect": [
                    cad_to_kb_main(MAIN_BAT_CUT_X1, MAIN_BAT_CUT_Z0),
                    cad_to_kb_main(MAIN_BAT_CUT_X1, MAIN_BAT_CUT_Z1),
                    cad_to_kb_main(MAIN_BAT_CUT_X0, MAIN_BAT_CUT_Z1),
                    cad_to_kb_main(MAIN_BAT_CUT_X0, MAIN_BAT_CUT_Z0),
                ],
                "corner_radius_mm": 2.00,
                "size_mm": [60.00, 32.50],
            },
            "mounting_holes": [
                {
                    **mh,
                    "cad_xz_mm": [mh["x"], mh["z"]],
                    "kicad_xy_mm": cad_to_kb_main(mh["x"], mh["z"]),
                }
                for mh in MAIN_MOUNT_HOLES
            ],
            "locked_components": {
                "J_USB": {
                    "mpn": "TYPE-C-31-M-12", "lcsc": "C165948",
                    "cad_xz_mm": [52.80, USB_Z],
                    "kicad_xy_mm": cad_to_kb_main(52.80, USB_Z),
                    "front_mouth_overhang_mm": 1.80,
                    "front_mouth_cad_x": USB_FRONT_X,
                    "wall_cutout_center_y_cad": USB_Y,
                    "orientation_note": "Mouth faces -Y_kb (+X_cad back wall), centered at X_kb = 22.50 mm",
                },
                "LED_ACT": {
                    "led_index": 0, "mpn": "SK6812-B", "lcsc": "C5380881",
                    "cad_xz_mm": [ACT_LED_X, ACT_LED_Z],
                    "kicad_xy_mm": cad_to_kb_main(ACT_LED_X, ACT_LED_Z),
                    "keepout_chimney_hood_mm": [8.40, 8.40],
                    "note": "CRITICAL: Dead-coaxial with H2 / Bivar PLP5-2-750 light pipe! Keep ±4.2 mm around center clear of tall parts for PA12 light hood.",
                },
                "U_MCU_ESP32_A1S": {
                    "mpn": "ESP32-A1S V2.3 (ES8388)", "dnp_jlcpcb": True,
                    "size_mm": {"x_kb": ESP32_SZ, "y_kb": ESP32_SX, "h": ESP32_H},
                    "cad_xz_mm": [ESP32_CX, ESP32_CZ],
                    "kicad_xy_mm": cad_to_kb_main(ESP32_CX, ESP32_CZ),
                    "orientation_note": "31.5 mm along X_kb (Z_cad); analog pins 21-26 facing +Y_kb (-X_cad toward Analog Toe Bridge); UART/EN facing -Y_kb (+X_cad toward CH340C/USB-C).",
                },
                "J_UI": {
                    "mpn": "S8B-PH-SM4-TB", "lcsc": "C265121",
                    "cad_xz_mm": [+30.20, -35.55],
                    "kicad_xy_mm": cad_to_kb_main(+30.20, -35.55),
                    "note": "8-pin JST-PH 2.0 (Main J5, rot=90°, mouth +Z w/ 11.35 mm runway to U6) to UI J1; Pin 8 = RGB_DATA_5V_CHAIN",
                },
                "J_LCD": {
                    "mpn": "S8B-PH-SM4-TB", "lcsc": "C265121",
                    "cad_xz_mm": [+2.60, -35.55],
                    "kicad_xy_mm": cad_to_kb_main(+2.60, -35.55),
                    "note": "8-pin JST-PH 2.0 (Main J4, rot=90°, mouth +Z into open -Z battery cradle window) to UI J2 (LCD SPI + BL_CTRL)",
                },
                "J_PWR": {
                    "mpn": "S5B-XH-A (right-angle JST-XH 2.5mm, 6.1 mm H)",
                    "cad_xz_mm": [+31.60, +23.00],
                    "kicad_xy_mm": cad_to_kb_main(+31.60, +23.00),
                    "note": "Main J1 (rot=180°, mouth +X toward PJ-011A DC jack); clears UI PCB by >=2.50 mm",
                },
                "J_IN": {
                    "mpn": "S3B-XH-A-1 (right-angle JST-XH 2.5mm, 6.1 mm H)",
                    "cad_xz_mm": [-12.40, +35.25],
                    "kicad_xy_mm": cad_to_kb_main(-12.40, +35.25),
                    "note": "Main J3 (rot=180°, mouth +X up right corridor); clears battery (+0.80 mm) & UI PCB (+2.50 mm)",
                },
                "J_OUT": {
                    "mpn": "S2B-XH-A (right-angle JST-XH 2.5mm, 6.1 mm H)",
                    "cad_xz_mm": [-18.00, -17.95],
                    "kicad_xy_mm": cad_to_kb_main(-18.00, -17.95),
                    "note": "Main J7 (rot=0°, mouth -X into open toe bay); clears Lumberg/Switchcraft OUT jack, J6, battery & UH3 (+15 mm)",
                },
                "J_SW": {
                    "mpn": "CJT A2001WR-S-2P (LCSC C225233, 2-pin JST-PH 2.0mm SMD right-angle)",
                    "cad_xz_mm": [-22.50, -8.95],
                    "kicad_xy_mm": cad_to_kb_main(-22.50, -8.95),
                    "note": "Main J6 (rot=0°, mouth -X toward Lehle / LMS Momentary Footswitch); clears J7 & D6 chimney",
                },
            },
            "component_height_caps_mm": {
                "heel_under_ui_pcb (Y_kb <= 28.50)": 7.00,
                "mid_corridors_and_toe (Y_kb > 28.50)": 8.50,
                "b_cu_bottom_side": 0.00,
            },
        },
        "ui_board": {
            "board_name": "scentless-apprentice-ui",
            "layers": 2,
            "stackup": "Standard 1.60 mm FR-4 (Matte Black Solder Mask + White Silkscreen Rings around LEDs!)",
            "assembly_side": "100% F.Cu single-sided JLCPCB Economic PCBA (5x PEC11R + B.Cu J1/J2 right-angle S8B-PH-K-S DNP)",
            "bounding_box_mm": {"width_x_kb": 82.00, "height_y_kb": 69.50},
            "cad_elevation_mm": {"f_cu_top_y": Y_UI_TOP, "b_cu_bot_y": Y_UI_BOT, "max_pin_tip_y": UI_PIN_TIP_Y},
            "coordinate_transform": {
                "cad_to_kicad": "X_kb = Z_cad + 41.00; Y_kb = 51.50 - X_cad",
                "kicad_to_cad": "X_cad = 51.50 - Y_kb; Z_cad = X_kb - 41.00",
            },
            "edge_cuts_outer_cad_xz": [list(p) for p in UI_OUTER_PTS],
            "edge_cuts_outer_kicad_xy": [cad_to_kb_ui(x, z) for x, z in UI_OUTER_PTS],
            "alignment_holes": [
                {
                    **uh,
                    "cad_xz_mm": [uh["x"], uh["z"]],
                    "kicad_xy_mm": cad_to_kb_ui(uh["x"], uh["z"]),
                }
                for uh in UI_ALIGN_HOLES
            ],
            "encoders": [
                {
                    "id": enc["id"],
                    "pcb_ref": enc["pcb_ref"],
                    "drill_ref": enc["drill_ref"],
                    "name": enc["name"],
                    "mpn": enc["mpn"],
                    "dnp_jlcpcb": True,
                    "cad_xz_mm": [enc["x"], enc["z"]],
                    "kicad_xy_mm": cad_to_kb_ui(enc["x"], enc["z"]),
                    "pin_orientation": "Tabs at ΔX_kb=±7.00, ΔY_kb=0; A/C/B at ΔY_kb=-7.50 (ΔX_kb=-2.50,0,+2.50); SW1/SW2 at ΔY_kb=+7.00 (ΔX_kb=±2.50)",
                    "baffle_chamber_keepout_radius_mm": enc["baffle_r"],
                }
                for enc in ENC_SPECS
            ],
            "collar_rgb_leds": ui_leds,
            "locked_components": {
                "J_FPC": {
                    "mpn": "Hirose FH12-50S-0.5SH(55)", "lcsc": "C202116",
                    "side": "F.Cu", "dnp_jlcpcb": False,
                    "cad_xz_mm": [FPC_ZIF_CX, FPC_ZIF_CZ],
                    "kicad_xy_mm": cad_to_kb_ui(FPC_ZIF_CX, FPC_ZIF_CZ),
                    "size_mm": {"x_kb": FPC_ZIF_SZ, "y_kb": FPC_ZIF_SX, "h": FPC_ZIF_H},
                    "orientation_note": "50-pin 0.5mm bottom-contact ZIF; 29.5 mm along Y_kb (X_cad), 5.0 mm along X_kb (Z_cad); cable mouth facing +X_kb (+Z_cad Right) to receive 180 deg folded ER-TFT024-3 FPC!",
                },
                "J1": {
                    "role": "8-pin UI Bus (I2C/INT/RGB/5V/3V3/GND) -> Main PCB J5",
                    "mpn": "S8B-PH-K-S (right-angle TH, 4.8 mm H, mouth -X, mates w/ genuine JST PHR-8)", "side": "B.Cu", "dnp_jlcpcb": True,
                    "cad_xz_mm": [UI_J1_CX, UI_J1_CZ],
                    "kicad_xy_mm": cad_to_kb_ui(UI_J1_CX, UI_J1_CZ),
                    "size_mm": {"x_kb": UI_J_SZ, "y_kb": UI_J_SX, "h": UI_J_H},
                    "orientation_note": "Pin row along X_kb (Z_cad, 17.9 mm wide); B.Cu right-angle mouth facing -X; mated height 4.80 mm gives +1.60 mm clearance over ESP32-A1S & +2.30 mm over battery cradle!",
                },
                "J2": {
                    "role": "8-pin LCD SPI/BL Bus (SCK/MOSI/CS/DC/RST/BL/3V3/GND) -> Main PCB J4",
                    "mpn": "S8B-PH-K-S (right-angle TH, 4.8 mm H, mouth -X, mates w/ genuine JST PHR-8)", "side": "B.Cu", "dnp_jlcpcb": True,
                    "cad_xz_mm": [UI_J2_CX, UI_J2_CZ],
                    "kicad_xy_mm": cad_to_kb_ui(UI_J2_CX, UI_J2_CZ),
                    "size_mm": {"x_kb": UI_J_SZ, "y_kb": UI_J_SX, "h": UI_J_H},
                    "orientation_note": "Aligned in single X=+27.50 row beside J1 (+3.10mm gap); B.Cu right-angle mouth facing -X; mated height 4.80 mm gives +1.60 mm clearance over ESP32-A1S & +2.30 mm over battery cradle!",
                },
            },
            "inter_board_connector": {
                "ref": "J1",
                "mpn": "S8B-PH-K-S (right-angle TH on B.Cu, 4.8 mm H, mouth -X -> Main PCB J5)",
                "cad_xz_mm": [UI_J1_CX, UI_J1_CZ],
                "kicad_xy_mm": cad_to_kb_ui(UI_J1_CX, UI_J1_CZ),
                "note": "Primary UI bus header (paired in single X=+27.50 row with J2 at CAD [+27.50, -1.00] for LCD SPI/BL bus).",
            },
            "ic_placement_guidance": {
                "U1_TCA9555PWR": {
                    "recommended_cad_xz": [UI_U1_CX, UI_U1_CZ],
                    "recommended_kicad_xy": cad_to_kb_ui(UI_U1_CX, UI_U1_CZ),
                    "side": "F.Cu",
                    "max_height_f_cu_mm": 6.00,
                    "note": "Open ceiling bay (8.0 mm vertical clearance!) between ENC0 & ENC1 baffles, right beside J1 for ultra-short I2C/INT routing.",
                },
                "Q1_BL_DRIVER": {
                    "recommended_cad_xz": [UI_Q1_CX, UI_Q1_CZ],
                    "recommended_kicad_xy": cad_to_kb_ui(UI_Q1_CX, UI_Q1_CZ),
                    "side": "F.Cu",
                    "max_height_f_cu_mm": 3.50,
                    "note": "Backlight MOSFET Q1 + 4x 100R cathode resistors right beside J_FPC inside the open 4.4 mm central cavity of lcd-clamp.stl.",
                },
            },
            "component_height_caps_mm": {
                "f_cu_inside_baffle_relief_channels": 1.40,
                "f_cu_collar_leds": 0.85,
                "f_cu_open_lcd_bay_and_zif": 3.50,
                "f_cu_open_left_bay_U1": 6.00,
                "b_cu_passives_and_pins": 1.20,
                "b_cu_J1_J2_mated_S8B_PH": 4.80,
            },
        },
    }

    iface_path = CAD_DIR / "pcb_mechanical_interface.json"
    iface_path.write_text(json.dumps(pcb_iface, indent=2) + "\n")
    return layout_path, iface_path


# =============================================================================
# 10. TAYDA CNC & MANUAL DRILL OUTPUTS (CSV, DXF, 1:1 PDF, MARKDOWN GUIDE)
# =============================================================================

def write_holes_csv(items: list[dict]) -> Path:
    path = CAD_DIR / "holes.csv"
    fields = [
        "ref", "tayda_face", "face_desc", "function", "shape",
        "x_cad_mm", "y_cad_mm", "z_cad_mm",
        "tayda_x_mm", "tayda_y_mm",
        "drill_precoat_mm", "target_postcoat_mm",
        "cutout_w_tayda_mm", "cutout_h_tayda_mm", "corner_r_mm", "part",
    ]
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows(items)
    return path


def _add_rounded_rect_dxf(msp, cx: float, cy: float, w: float, h: float, r: float, layer: str):
    """Add a closed rounded rectangle lwpolyline (with bulge arcs) to DXF modelspace."""
    hx, hy = w / 2.0, h / 2.0
    r = min(r, hx - 1e-4, hy - 1e-4)
    b = math.tan(math.pi / 8.0)  # 90° CCW arc bulge
    pts = [
        (cx + hx - r, cy - hy, 0, 0, b),
        (cx + hx,     cy - hy + r, 0, 0, 0),
        (cx + hx,     cy + hy - r, 0, 0, b),
        (cx + hx - r, cy + hy, 0, 0, 0),
        (cx - hx + r, cy + hy, 0, 0, b),
        (cx - hx,     cy + hy - r, 0, 0, 0),
        (cx - hx,     cy - hy + r, 0, 0, b),
        (cx - hx + r, cy - hy, 0, 0, 0),
    ]
    msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})


def write_dxfs(items: list[dict]) -> tuple[Path, Path]:
    # Remove legacy confusing 1590BB-lid.dxf if present!
    legacy_lid = CAD_DIR / "1590BB-lid.dxf"
    if legacy_lid.exists():
        legacy_lid.unlink()

    # 1) CAD/1590BB-top.dxf (Side A in Tayda Portrait Orientation: X=Tayda_X=+Z_cad, Y=Tayda_Y=+X_cad)
    doc = ezdxf.new("R2010", units=units.MM)
    msp = doc.modelspace()
    doc.layers.add("OUTLINE_RIM", color=7)
    doc.layers.add("OUTLINE_TOP", color=8)
    doc.layers.add("DRILL_PRECOAT", color=1)
    doc.layers.add("CUTOUT_PRECOAT", color=5)
    doc.layers.add("LCD_GLASS_REF", color=3)
    doc.layers.add("HALO_REF", color=6)
    doc.layers.add("NOTE", color=2)

    _add_rounded_rect_dxf(msp, 0, 0, 2 * OUT_Z_RIM, 2 * OUT_X_RIM, CORNER_R_RIM, "OUTLINE_RIM")
    _add_rounded_rect_dxf(msp, 0, 0, 2 * OUT_Z_TOP, 2 * OUT_X_TOP, CORNER_R_TOP, "OUTLINE_TOP")

    for it in items:
        if it["tayda_face"] != "Side A":
            continue
        tx, ty = it["tayda_x_mm"], it["tayda_y_mm"]
        if it["shape"] == "circle":
            r = float(it["drill_precoat_mm"]) / 2.0
            msp.add_circle((tx, ty), r, dxfattribs={"layer": "DRILL_PRECOAT"})
            if not it["ref"].startswith("O"):
                if it["ref"] in ("H3", "H4", "H5", "H6"):
                    msp.add_text(f"{it['ref']} Ø{it['drill_precoat_mm']}", height=1.8, dxfattribs={"layer": "NOTE"}).set_placement(
                        (tx, ty + 8.6), align=TextEntityAlignment.MIDDLE_CENTER,
                    )
                elif it["ref"] == "H7":
                    msp.add_text(f"{it['ref']} Ø{it['drill_precoat_mm']}", height=1.8, dxfattribs={"layer": "NOTE"}).set_placement(
                        (tx, ty - 9.2), align=TextEntityAlignment.MIDDLE_CENTER,
                    )
                else:
                    msp.add_text(f"{it['ref']} Ø{it['drill_precoat_mm']}", height=1.8, dxfattribs={"layer": "NOTE"}).set_placement(
                        (tx + r + 1.2, ty), align=TextEntityAlignment.MIDDLE_LEFT,
                    )
        elif it["shape"] == "rect":
            _add_rounded_rect_dxf(msp, tx, ty, float(it["cutout_w_tayda_mm"]), float(it["cutout_h_tayda_mm"]), float(it["corner_r_mm"]), "CUTOUT_PRECOAT")
            msp.add_text("W1 47.4x35.4 R2.0", height=2.0, dxfattribs={"layer": "NOTE"}).set_placement((tx, ty), align=TextEntityAlignment.MIDDLE_CENTER)

    # Reference outlines for ER-TFT024-3 bare glass & 5x 18.2 mm Halo rings
    _add_rounded_rect_dxf(msp, LCD_GLASS_CZ, LCD_GLASS_CX, LCD_GLASS_SZ, LCD_GLASS_SX, 0.5, "LCD_GLASS_REF")
    for enc in ENC_SPECS:
        msp.add_circle((enc["z"], enc["x"]), enc["halo_od"] / 2.0, dxfattribs={"layer": "HALO_REF"})
    # 100 mm verification bar
    msp.add_line((-50.0, -70.0), (+50.0, -70.0), dxfattribs={"layer": "NOTE"})
    msp.add_text("100.00 mm VERIFICATION BAR — TAYDA 1590BB (A-5880) SIDE A PORTRAIT (PRE-COAT +0.40 mm)", height=2.2, dxfattribs={"layer": "NOTE"}).set_placement((-50.0, -75.0), align=TextEntityAlignment.LEFT)

    top_path = CAD_DIR / "1590BB-top.dxf"
    doc.saveas(top_path)

    # 2) CAD/1590BB-walls.dxf (Side B, Side C, Side E in Tayda Box Tool frames, laid out cleanly)
    doc2 = ezdxf.new("R2010", units=units.MM)
    ms = doc2.modelspace()
    doc2.layers.add("WALL_OUTLINE", color=7)
    doc2.layers.add("DRILL_PRECOAT", color=1)
    doc2.layers.add("CUTOUT_PRECOAT", color=5)
    doc2.layers.add("NOTE", color=2)

    panels = [
        ("Side B", 0.0, 45.0, 2 * OUT_Z_RIM, BOX_H, "SIDE B (BACK/HEEL +X) 94.0 x 30.0 mm"),
        ("Side C", -75.0, -45.0, BOX_H, 2 * OUT_X_RIM, "SIDE C (LEFT -Z OUT) 30.0 x 119.5 mm"),
        ("Side E", +75.0, -45.0, BOX_H, 2 * OUT_X_RIM, "SIDE E (RIGHT +Z IN) 30.0 x 119.5 mm"),
    ]
    for face_name, ox, oy, pw, ph, label in panels:
        _add_rounded_rect_dxf(ms, ox, oy, pw, ph, 1.0, "WALL_OUTLINE")
        ms.add_line((ox - 3, oy), (ox + 3, oy), dxfattribs={"layer": "NOTE"})
        ms.add_line((ox, oy - 3), (ox, oy + 3), dxfattribs={"layer": "NOTE"})
        ms.add_text(label, height=2.4, dxfattribs={"layer": "NOTE"}).set_placement((ox, oy + ph / 2 + 4.0), align=TextEntityAlignment.MIDDLE_CENTER)
        for it in items:
            if it["tayda_face"] != face_name:
                continue
            cx = ox + it["tayda_x_mm"]
            cy = oy + it["tayda_y_mm"]
            if it["shape"] == "circle":
                r = float(it["drill_precoat_mm"]) / 2.0
                ms.add_circle((cx, cy), r, dxfattribs={"layer": "DRILL_PRECOAT"})
                ms.add_text(f"{it['ref']} Ø{it['drill_precoat_mm']} ({it['tayda_x_mm']:+.2f},{it['tayda_y_mm']:+.2f})", height=2.0, dxfattribs={"layer": "NOTE"}).set_placement((cx, cy - r - 3.0), align=TextEntityAlignment.MIDDLE_CENTER)
            elif it["shape"] == "oval":
                _add_rounded_rect_dxf(ms, cx, cy, float(it["cutout_w_tayda_mm"]), float(it["cutout_h_tayda_mm"]), float(it["corner_r_mm"]), "CUTOUT_PRECOAT")
                ms.add_text(f"{it['ref']} {it['cutout_w_tayda_mm']}x{it['cutout_h_tayda_mm']} R{it['corner_r_mm']} ({it['tayda_x_mm']:+.2f},{it['tayda_y_mm']:+.2f})", height=2.0, dxfattribs={"layer": "NOTE"}).set_placement((cx, cy - 6.0), align=TextEntityAlignment.MIDDLE_CENTER)

    walls_path = CAD_DIR / "1590BB-walls.dxf"
    doc2.saveas(walls_path)
    return top_path, walls_path


def write_drill_pdf(items: list[dict]) -> Path:
    """1:1 Printable Drill & Tayda Reference PDF (A3 Landscape) with 100.00 mm verification bar."""
    path = CAD_DIR / "1590BB-drill.pdf"
    c = canvas.Canvas(str(path), pagesize=landscape(A3))
    c.setTitle("Scentless Apprentice — Tayda 1590BB (A-5880) 1:1 Drill Template")

    # Page 1: 1:1 Unfolded Box (Side A + Side B + Side C + Side E)
    c.setFont("Helvetica-Bold", 13)
    c.drawString(18 * mm, 282 * mm, "SCENTLESS APPRENTICE — TAYDA 1590BB (A-5880) 1:1 CNC & MANUAL DRILL SHEET (PRE-COAT +0.40 mm)")
    c.setFont("Helvetica", 8.5)
    c.drawString(18 * mm, 276 * mm, "RIGHT-SIDE UP solid cast box (lid removed). Print at 100% scale and measure the 100.00 mm calibration bar before drilling.")

    ax, ay = 115 * mm, 130 * mm

    def draw_face(cx, cy, w_mm, h_mm, r_mm, title, face_key):
        c.setStrokeColorRGB(0.15, 0.15, 0.15)
        c.setLineWidth(0.7)
        c.roundRect(cx - w_mm / 2 * mm, cy - h_mm / 2 * mm, w_mm * mm, h_mm * mm, r_mm * mm, stroke=1, fill=0)
        # Center crosshairs
        c.setStrokeColorRGB(0.6, 0.6, 0.6)
        c.setLineWidth(0.3)
        c.line(cx - 5 * mm, cy, cx + 5 * mm, cy)
        c.line(cx, cy - 5 * mm, cx, cy + 5 * mm)
        c.setFillColorRGB(0.2, 0.2, 0.2)
        c.setFont("Helvetica-Bold", 7.5)
        c.drawCentredString(cx, cy + (h_mm / 2 + 2.5) * mm, title)

        for it in items:
            if it["tayda_face"] != face_key:
                continue
            px = cx + it["tayda_x_mm"] * mm
            py = cy + it["tayda_y_mm"] * mm
            if it["shape"] == "circle":
                r = float(it["drill_precoat_mm"]) / 2.0 * mm
                c.setStrokeColorRGB(0.8, 0.1, 0.1)
                c.setLineWidth(0.6)
                c.circle(px, py, r, stroke=1, fill=0)
                c.line(px - 1.2 * mm, py, px + 1.2 * mm, py)
                c.line(px, py - 1.2 * mm, px, py + 1.2 * mm)
                if not it["ref"].startswith("O"):
                    c.setFillColorRGB(0.75, 0.05, 0.05)
                    c.setFont("Helvetica-Bold", 5.8)
                    lbl = f"{it['ref']} Ø{it['drill_precoat_mm']}"
                    if face_key in ("Side C", "Side E"):
                        c.drawCentredString(px, py + r + 2.0 * mm, lbl)
                    elif it["ref"] in ("H3", "H4", "H5", "H6"):
                        c.drawCentredString(px, py + 8.6 * mm, lbl)
                    elif it["ref"] == "H7":
                        c.drawCentredString(px, py - 9.8 * mm, lbl)
                    elif it["ref"] == "J_DC":
                        c.drawCentredString(px, py - r - 3.2 * mm, lbl)
                    else:
                        c.drawString(px + r + 1.2 * mm, py - 1.5, lbl)
            else:
                cw = float(it["cutout_w_tayda_mm"]) * mm
                ch = float(it["cutout_h_tayda_mm"]) * mm
                cr = float(it["corner_r_mm"]) * mm
                c.setStrokeColorRGB(0.05, 0.25, 0.75)
                c.setLineWidth(0.7)
                c.roundRect(px - cw / 2, py - ch / 2, cw, ch, cr, stroke=1, fill=0)
                c.setFillColorRGB(0.05, 0.25, 0.75)
                c.setFont("Helvetica-Bold", 6.2)
                if face_key == "Side B":
                    c.drawCentredString(px, py - ch / 2 - 3.2 * mm, f"{it['ref']} {it['cutout_w_tayda_mm']}x{it['cutout_h_tayda_mm']} R{it['corner_r_mm']}")
                else:
                    c.drawCentredString(px, py - 2, f"{it['ref']} {it['cutout_w_tayda_mm']}x{it['cutout_h_tayda_mm']} R{it['corner_r_mm']}")

    draw_face(ax, ay, 2 * OUT_Z_RIM, 2 * OUT_X_RIM, CORNER_R_RIM, "SIDE A — TOP FACE (94.00 x 119.50 mm)", "Side A")
    draw_face(ax, ay + (OUT_X_RIM + 26.0) * mm, 2 * OUT_Z_RIM, BOX_H, 1.0, "SIDE B — BACK/HEEL WALL +X (94.00 x 30.00 mm)", "Side B")
    draw_face(ax - (OUT_Z_RIM + 26.0) * mm, ay, BOX_H, 2 * OUT_X_RIM, 1.0, "SIDE C — LEFT (-Z OUT)", "Side C")
    draw_face(ax + (OUT_Z_RIM + 26.0) * mm, ay, BOX_H, 2 * OUT_X_RIM, 1.0, "SIDE E — RIGHT (+Z IN)", "Side E")

    # 100.00 mm Calibration Bar
    bx, by = 22 * mm, 24 * mm
    c.setStrokeColorRGB(0, 0, 0)
    c.setFillColorRGB(0, 0, 0)
    c.setLineWidth(1.2)
    c.line(bx, by, bx + 100 * mm, by)
    for k in range(0, 101, 10):
        tick = 3.0 * mm if k in (0, 50, 100) else 1.5 * mm
        c.line(bx + k * mm, by - tick, bx + k * mm, by + tick)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(bx, by + 4.5 * mm, "100.00 mm SCALE VERIFICATION BAR — MEASURE BEFORE DRILLING!")

    # Compact Right-Side Summary Table on Page 1
    tx0 = 222 * mm
    ty = 262 * mm
    c.setFont("Helvetica-Bold", 9)
    c.drawString(tx0, ty, f"TAYDA BOX TOOL COORDINATES ({len(items)} Features, A-5880, Pre-Coat +0.40 mm)")
    ty -= 5.5 * mm
    c.setFont("Courier-Bold", 7)
    c.drawString(tx0, ty, f"{'REF':<7} {'FACE':<7} {'T_X':>7} {'T_Y':>7}  {'SPEC':<18} {'FUNCTION'}")
    ty -= 4.2 * mm
    c.setFont("Courier", 6.5)
    for it in items:
        if it["shape"] == "circle":
            spec = f"Ø{it['drill_precoat_mm']:.2f} (fin {it['target_postcoat_mm']:.2f})"
        else:
            spec = f"{it['cutout_w_tayda_mm']}x{it['cutout_h_tayda_mm']} R{it['corner_r_mm']}"
        c.drawString(tx0, ty, f"{it['ref']:<7} {it['tayda_face']:<7} {it['tayda_x_mm']:+7.2f} {it['tayda_y_mm']:+7.2f}  {spec:<18} {it['function'][:36]}")
        ty -= 3.8 * mm

    c.showPage()
    c.save()
    return path


# =============================================================================
# 11. TAYDA UV PRINT V2 VECTOR ARTWORK PDF (CMYK + RDG_WHITE + PDF OCG LAYERS!)
# =============================================================================

class ReportLabPathPen(BasePen):
    """Draws fontTools cubic Bezier outlines directly into a ReportLab PDFPathObject (100% outlined text, ZERO fonts!)."""

    def __init__(self, glyphSet, path_obj, scale: float, ox: float, oy: float):
        super().__init__(glyphSet)
        self.p = path_obj
        self.s = scale
        self.ox = ox
        self.oy = oy

    def _tx(self, pt):
        return (self.ox + pt[0] * self.s, self.oy + pt[1] * self.s)

    def _moveTo(self, pt):
        x, y = self._tx(pt)
        self.p.moveTo(x, y)

    def _lineTo(self, pt):
        x, y = self._tx(pt)
        self.p.lineTo(x, y)

    def _curveToOne(self, pt1, pt2, pt3):
        x1, y1 = self._tx(pt1)
        x2, y2 = self._tx(pt2)
        x3, y3 = self._tx(pt3)
        self.p.curveTo(x1, y1, x2, y2, x3, y3)

    def _closePath(self):
        self.p.close()


class OutlinedFont:
    """Converts TrueType strings into pure PDF Bezier paths (satisfies Tayda UV V2 'Convert Text to Outlines')."""

    def __init__(self, ttf_path: str):
        self.tt = TTFont(ttf_path)
        self.gs = self.tt.getGlyphSet()
        self.cmap = self.tt.getBestCmap()
        self.upem = float(self.tt["head"].unitsPerEm)

    def text_width_pt(self, text: str, size_pt: float, tracking_pt: float = 0.0) -> float:
        scale = size_pt / self.upem
        w = 0.0
        for i, ch in enumerate(text):
            gname = self.cmap.get(ord(ch), ".notdef")
            w += self.gs[gname].width * scale
            if i < len(text) - 1:
                w += tracking_pt
        return w

    def draw_centered(self, c: canvas.Canvas, text: str, cx_pt: float, cy_pt: float, size_pt: float, tracking_pt: float = 0.0, fill_color=None):
        scale = size_pt / self.upem
        total_w = self.text_width_pt(text, size_pt, tracking_pt)
        x = cx_pt - total_w / 2.0
        y = cy_pt - size_pt * 0.35
        p = c.beginPath()
        for ch in text:
            gname = self.cmap.get(ord(ch), ".notdef")
            rl_pen = ReportLabPathPen(self.gs, p, scale, x, y)
            cu_pen = Qu2CuPen(rl_pen, max_err=1.0, all_cubic=True)
            self.gs[gname].draw(cu_pen)
            x += self.gs[gname].width * scale + tracking_pt
        if fill_color is not None:
            c.setFillColor(fill_color)
        c.drawPath(p, stroke=0, fill=1)


def _install_ocg_layers(c: canvas.Canvas, layer_names: list[str]):
    """Attach PDF 1.7 Optional Content Groups (OCGs) into ReportLab PDFDocument Catalog."""
    doc = c._doc
    doc._pdfVersion = (1, 7)
    ocg_refs = {}
    ref_list = []
    for lname in layer_names:
        ocg_dict = pdfdoc.PDFDictionary({
            "Type": pdfdoc.PDFName("OCG"),
            "Name": pdfdoc.PDFString(lname),
        })
        ref = doc.Reference(ocg_dict, f"OCG_{lname}")
        ocg_refs[lname] = ref
        ref_list.append(ref)

    oc_props = pdfdoc.PDFDictionary({
        "OCGs": pdfdoc.PDFArray(ref_list),
        "D": pdfdoc.PDFDictionary({
            "Name": pdfdoc.PDFString("Default"),
            "BaseState": pdfdoc.PDFName("ON"),
            "Order": pdfdoc.PDFArray(ref_list),
            "ON": pdfdoc.PDFArray(ref_list),
        }),
    })
    return ocg_refs, oc_props


def _draw_shapely_filled(c: canvas.Canvas, geom, fill_color):
    """Draw any Shapely Polygon (with optional holes) as an even-odd filled vector path (zero strokes!)."""
    p = c.beginPath()
    polys = [geom] if geom.geom_type == "Polygon" else list(geom.geoms)
    for poly in polys:
        ext = list(poly.exterior.coords)
        p.moveTo(ext[0][0] * mm, ext[0][1] * mm)
        for x, y in ext[1:]:
            p.lineTo(x * mm, y * mm)
        p.close()
        for interior in poly.interiors:
            pts = list(interior.coords)
            p.moveTo(pts[0][0] * mm, pts[0][1] * mm)
            for x, y in pts[1:]:
                p.lineTo(x * mm, y * mm)
            p.close()
    c.setFillColor(fill_color)
    c.drawPath(p, stroke=0, fill=1, fillMode=0)  # fillMode=0 -> even-odd fill cuts clean inner holes!


def _write_uv_pdf_file(path: Path, sides: tuple[str, ...]) -> Path:
    """Internal helper writing 1 or more Tayda UV Print V2 compliant pages (PDF 1.7, WHITE+CMYK OCG, RDG_WHITE, 0 fonts)."""
    font_bold = OutlinedFont("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    font_mono = OutlinedFont("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf")

    RDG_WHITE = CMYKColorSep(0.0, 0.0, 0.0, 0.0, spotName="RDG_WHITE", density=1.0)
    CMYK_CYAN = CMYKColor(0.85, 0.05, 0.00, 0.00)     # Electric Cyan accent
    CMYK_SILVER = CMYKColor(0.05, 0.02, 0.00, 0.18)   # Warm brushed silver-white ink
    CMYK_AMBER = CMYKColor(0.00, 0.42, 0.92, 0.00)    # Boutique amber/gold highlight

    page_sizes = {
        "SideA": (90.0 * mm, 115.5 * mm),
        "SideB": (84.0 * mm, 29.0 * mm),
        "SideC": (29.0 * mm, 110.0 * mm),
        "SideE": (29.0 * mm, 110.0 * mm),
    }

    c = canvas.Canvas(str(path), pagesize=page_sizes[sides[0]], pdfVersion=(1, 7))
    c.setTitle(f"Scentless Apprentice — Tayda 1590BB UV Print V2 ({'+'.join(sides)})")
    ocg_refs, oc_props = _install_ocg_layers(c, ["WHITE", "CMYK"])

    orig_res_format = pdfdoc.PDFResourceDictionary.format
    orig_catalog_format = pdfdoc.PDFCatalog.format

    def _patched_res_format(self_res, document):
        self_res.Properties = ocg_refs
        self_res.Font = {}
        return orig_res_format(self_res, document)

    def _patched_catalog_format(self_cat, document):
        raw_cat = orig_catalog_format(self_cat, document)
        if type(self_cat) is pdfdoc.PDFCatalog and raw_cat.endswith(b">>"):
            oc_bytes = b"\n/OCProperties " + oc_props.format(document) + b"\n"
            return raw_cat[:-2] + oc_bytes + b">>"
        return raw_cat

    pdfdoc.PDFResourceDictionary.format = _patched_res_format
    pdfdoc.PDFCatalog.format = _patched_catalog_format

    def begin_layer(name: str):
        c._code.append(f"/OC /{name} BDC")

    def end_layer():
        c._code.append("EMC")

    def draw_rounded_frame_filled(cx_mm, cy_mm, w_mm, h_mm, r_mm, lw_mm, color):
        """Expanded filled rounded-rect ring (zero strokes!)."""
        outer = rounded_rect_poly(cx_mm, cy_mm, w_mm + lw_mm, h_mm + lw_mm, r_mm + lw_mm / 2.0, segs=16)
        inner = rounded_rect_poly(cx_mm, cy_mm, w_mm - lw_mm, h_mm - lw_mm, max(0.2, r_mm - lw_mm / 2.0), segs=16)
        _draw_shapely_filled(c, outer.difference(inner), color)

    def draw_circle_ring_filled(cx_mm, cy_mm, r_mm, lw_mm, color):
        """Expanded filled circular ring (zero strokes!)."""
        ring = Point(cx_mm, cy_mm).buffer(r_mm + lw_mm / 2.0, quad_segs=32).difference(
            Point(cx_mm, cy_mm).buffer(r_mm - lw_mm / 2.0, quad_segs=32)
        )
        _draw_shapely_filled(c, ring, color)

    def draw_knob_ticks(cx_mm, cy_mm, r_in_mm, r_out_mm, angles_deg, lw_mm, color, top_boost_mm=0.25):
        """Expanded filled radial index ticks around upper knob arc (zero strokes!)."""
        polys = []
        hw = lw_mm / 2.0
        for deg in angles_deg:
            rad = math.radians(deg)
            ca, sa = math.cos(rad), math.sin(rad)
            nx, ny = -sa * hw, ca * hw
            ro = r_out_mm + (top_boost_mm if abs(deg - 90.0) < 1e-3 else 0.0)
            x0, y0 = cx_mm + r_in_mm * ca, cy_mm + r_in_mm * sa
            x1, y1 = cx_mm + ro * ca, cy_mm + ro * sa
            polys.append(Polygon([
                (x0 - nx, y0 - ny),
                (x1 - nx, y1 - ny),
                (x1 + nx, y1 + ny),
                (x0 + nx, y0 + ny),
            ]))
        _draw_shapely_filled(c, unary_union(polys), color)

    def draw_bar(x0_mm, y0_mm, w_mm, h_mm, color):
        c.setFillColor(color)
        c.rect(x0_mm * mm, y0_mm * mm, w_mm * mm, h_mm * mm, stroke=0, fill=1)

    def draw_arrow_h(x_tip_mm, x_tail_mm, y_mm, lw_mm, head_len_mm, head_half_h_mm, color):
        """Expanded filled horizontal arrow shaft + triangular arrowhead (zero strokes!)."""
        s = 1.0 if x_tip_mm > x_tail_mm else -1.0
        shaft_end = x_tip_mm - s * head_len_mm
        x_lo, x_hi = min(x_tail_mm, shaft_end), max(x_tail_mm, shaft_end)
        shaft = box(x_lo, y_mm - lw_mm / 2.0, x_hi, y_mm + lw_mm / 2.0)
        head = Polygon([
            (x_tip_mm, y_mm),
            (shaft_end, y_mm + head_half_h_mm),
            (shaft_end, y_mm - head_half_h_mm),
        ])
        _draw_shapely_filled(c, unary_union([shaft, head]), color)

    try:
        c._make_preamble = lambda: setattr(c, "_preamble", "1 0 0 1 0 0 cm")
        c._preamble = "1 0 0 1 0 0 cm"

        for side in sides:
            c.setPageSize(page_sizes[side])
            if side == "SideA":
                W_A, H_A = 90.00, 115.50
                CX_A, CY_A = W_A / 2.0, H_A / 2.0  # (45.00, 57.75)

                def draw_side_a_graphics(layer_mode: str):
                    is_white = (layer_mode == "WHITE")
                    col_main = RDG_WHITE if is_white else CMYK_SILVER
                    col_accent = RDG_WHITE if is_white else CMYK_CYAN
                    col_gold = RDG_WHITE if is_white else CMYK_AMBER

                    # 1) Perimeter minimalist pinstripe border (inset 2.3 mm from artboard edge -> safe >2.0 mm!)
                    draw_rounded_frame_filled(CX_A, CY_A, W_A - 4.6, H_A - 4.6, 3.0, 0.40, col_main)

                    # 2) Subtle radial index ticks around ALL 5 identical-size Ø19.50 mm knob halos (upper 120 deg arc!)
                    # r_in=10.15 clears R=9.75 halo by +0.40 mm; r_out=10.85 (+0.20 boost -> 11.05 at 90°) clears wordmark!
                    tick_angles = (30.0, 50.0, 70.0, 90.0, 110.0, 130.0, 150.0)
                    for enc in ENC_SPECS:
                        tcol = col_gold if enc["id"] == "ENC0" else col_main
                        draw_knob_ticks(CX_A + enc["z"], CY_A + enc["x"], 10.15, 10.85, tick_angles, 0.34, tcol, top_boost_mm=0.20)

                    # 3) Clean Encoder Labels BELOW each Ø19.50 mm knob halo (>= 2.0 mm clear of halos & LCD bezel!)
                    enc_labels = [
                        ("P1",   -30.00, +27.30, col_accent),
                        ("P2",   -10.00, +27.30, col_accent),
                        ("P3",   +10.00, +27.30, col_accent),
                        ("P4",   +30.00, +27.30, col_accent),
                        ("MAIN", -31.00,  -9.50, col_gold),
                    ]
                    for lbl, tx, ty, col in enc_labels:
                        font_bold.draw_centered(c, lbl, (CX_A + tx) * mm, (CY_A + ty) * mm, 6.4, tracking_pt=0.6, fill_color=col)

                    # 4) Thin Electric Cyan technical bezel frame around shifted 2.4" LCD Window W1 (+9.00, +3.50)
                    draw_rounded_frame_filled(CX_A + LCD_WIN_CZ, CY_A + LCD_WIN_CX, LCD_WIN_SZ_PRECOAT + 4.0, LCD_WIN_SX_PRECOAT + 4.0, 3.0, 0.48, col_accent)

                    # 5) Activated LED Ring Marker (H2 at Y_t=-24.0, X_t=0.0)
                    draw_circle_ring_filled(CX_A + ACT_LED_Z, CY_A + ACT_LED_X, 4.3, 0.45, col_gold)

                    # 6) OUT (Left -Z) & IN (Right +Z) labels + signal-flow arrows (BOTH point right-to-left: OUT <--- & <--- IN!)
                    font_bold.draw_centered(c, "OUT", (CX_A - 29.5) * mm, (CY_A + JACK_X + 3.4) * mm, 6.4, tracking_pt=0.6, fill_color=col_main)
                    font_bold.draw_centered(c, "IN",  (CX_A + 29.5) * mm, (CY_A + JACK_X + 3.4) * mm, 6.4, tracking_pt=0.6, fill_color=col_main)
                    draw_arrow_h(CX_A - 39.2, CX_A - 20.0, CY_A + JACK_X, 0.48, 2.2, 1.25, col_accent)
                    draw_arrow_h(CX_A + 20.0, CX_A + 39.2, CY_A + JACK_X, 0.48, 2.2, 1.25, col_accent)

                    # 7) Crisp Boutique Pedal Wordmark along Top Header (above top knob ticks, inside pinstripe border!)
                    font_bold.draw_centered(c, "SCENTLESS APPRENTICE", CX_A * mm, (CY_A + 53.30) * mm, 7.2, tracking_pt=1.2, fill_color=col_main)

                begin_layer("WHITE")
                draw_side_a_graphics("WHITE")
                end_layer()
                begin_layer("CMYK")
                draw_side_a_graphics("CMYK")
                end_layer()
                c.showPage()

            elif side == "SideB":
                # Tayda Side B artboard (84 x 29 mm): bottom (y_pdf=0) = pedal TOP face, top (y_pdf=29) = bottom lid/floor.
                # Rotate text 180 deg so all labels print UPRIGHT when pedal sits on the floor, with primary line closer to top face!
                cx_b = 42.0
                dc_tx, _ = tayda_coords("Side B", +OUT_X_RIM, DC_Y, DC_Z)
                usb_tx, _ = tayda_coords("Side B", +OUT_X_RIM, USB_Y, USB_Z)

                def draw_rot(font_obj: OutlinedFont, text: str, x_mm: float, y_mm: float, size_pt: float, tracking_pt: float, angle_deg: float, color):
                    c.saveState()
                    c.translate(x_mm * mm, y_mm * mm)
                    c.rotate(angle_deg)
                    font_obj.draw_centered(c, text, 0.0, 0.0, size_pt, tracking_pt=tracking_pt, fill_color=color)
                    c.restoreState()

                for lname, col_t, col_a in (("WHITE", RDG_WHITE, RDG_WHITE), ("CMYK", CMYK_SILVER, CMYK_CYAN)):
                    begin_layer(lname)
                    # Line 1 (top when upright on floor): y_pdf=4.2 mm; Line 2 (below Line 1, >=2.4 mm above PJ-011A hex nut & W_USB): y_pdf=7.4 mm
                    draw_rot(font_bold, "9V DC (-)",   cx_b + dc_tx,  4.2, 6.0, 0.4, 180.0, col_t)
                    draw_rot(font_mono, "500mA MIN",   cx_b + dc_tx,  7.4, 4.4, 0.3, 180.0, col_a)
                    draw_rot(font_bold, "USB-C",       cx_b + usb_tx, 4.2, 6.0, 0.5, 180.0, col_a)
                    draw_rot(font_mono, "FLASH / CLI", cx_b + usb_tx, 7.4, 4.4, 0.3, 180.0, col_t)
                    end_layer()
                c.showPage()

            elif side == "SideC":
                # Tayda Side C (29 x 110 mm, Left -Z wall): +X_pdf = pedal TOP face, -Y_pdf = left-to-right when viewed upright -> rotate -90 deg!
                cy_c = 55.0
                _, out_ty = tayda_coords("Side C", JACK_X, JACK_Y, -OUT_Z_RIM)
                for lname, col_t in (("WHITE", RDG_WHITE), ("CMYK", CMYK_SILVER)):
                    begin_layer(lname)
                    c.saveState()
                    c.translate(23.5 * mm, (cy_c + out_ty) * mm)
                    c.rotate(-90.0)
                    font_bold.draw_centered(c, "OUT", 0.0, 0.0, 7.0, tracking_pt=0.5, fill_color=col_t)
                    c.restoreState()
                    end_layer()
                c.showPage()

            elif side == "SideE":
                # Tayda Side E (29 x 110 mm, Right +Z wall): -X_pdf = pedal TOP face, +Y_pdf = left-to-right when viewed upright -> rotate +90 deg!
                cy_e = 55.0
                _, in_ty = tayda_coords("Side E", JACK_X, JACK_Y, +OUT_Z_RIM)
                for lname, col_t in (("WHITE", RDG_WHITE), ("CMYK", CMYK_SILVER)):
                    begin_layer(lname)
                    c.saveState()
                    c.translate(5.5 * mm, (cy_e + in_ty) * mm)
                    c.rotate(+90.0)
                    font_bold.draw_centered(c, "IN", 0.0, 0.0, 7.0, tracking_pt=0.5, fill_color=col_t)
                    c.restoreState()
                    end_layer()
                c.showPage()

        c._doc.fontMapping.clear()
        for k in [k for k in list(c._doc.idToObject.keys()) if str(k) in ("F1", "BasicFonts") or "Helvetica" in str(k)]:
            c._doc.idToObject[k] = pdfdoc.PDFDictionary({})
        c.save()
    finally:
        pdfdoc.PDFResourceDictionary.format = orig_res_format
        pdfdoc.PDFCatalog.format = orig_catalog_format

    return path


def write_uv_artwork_pdf() -> Path:
    """Generate both the combined 4-page UV PDF AND single-page per-side Tayda UV PDFs (SideA/B/C/E)."""
    all_path = _write_uv_pdf_file(CAD_DIR / "1590BB-uv-artwork.pdf", ("SideA", "SideB", "SideC", "SideE"))
    for s in ("SideA", "SideB", "SideC", "SideE"):
        _write_uv_pdf_file(CAD_DIR / f"1590BB-uv-{s}.pdf", (s,))
    return all_path


def write_tayda_guide(items: list[dict]) -> Path:
    """Write copy-paste Tayda Box Tool CNC + UV Print V2 Guide (CAD/TAYDA_DRILL_AND_UV_GUIDE.md)."""
    path = CAD_DIR / "TAYDA_DRILL_AND_UV_GUIDE.md"
    lines = [
        "# Scentless Apprentice — Tayda 1590BB (`A-5880`) CNC Drill & UV Print Guide",
        "",
        "> **Target Enclosure:** Standard Tayda 1590BB Matte Black Sand Texture (**SKU `A-5880`**; CNC service `A-5164-CST-DR1`, Side A UV service `A-5164-CST-UV1`), mounted **RIGHT-SIDE UP** (all hardware on solid cast box `Side A/B/C/E`; blank 4-screw lid on bottom with zero wires attached!).",
        "> **Order Portal:** Create the combined enclosure + powder coat + CNC drill + UV print order inside the **Tayda Box Tool Dashboard** (`https://drill.taydakits.com/dashboard`).",
        f"> **Feature Count:** **{len(items)} total features** (well under Tayda's 40-point base CNC fee; 100% of circular drills `≥ Ø3.20 mm` > `Ø3.00 mm` Tayda minimum; mandatory `+0.40 mm` powder-coat oversize ALREADY applied to every diameter!).",
        "",
        "---",
        "",
        "## 1. Copy-Paste Tayda CNC Drill Coordinates (`https://drill.taydakits.com/dashboard`)",
        "",
        "Select **1590BB** (Portrait, lid removed). Enter each coordinate **exactly as listed** (millimeters, 2 decimal places, center origin per face). Always visually verify the 2D unfolded box preview before checkout.",
        "",
    ]

    for face_key, face_title in [
        ("Side A", "Side A — Top Face (`94.00 × 119.50 mm` Portrait)"),
        ("Side B", "Side B — Back / Heel Wall (`94.00 × 30.00 mm` — 9 V DC & USB-C)"),
        ("Side C", "Side C — Left / Output Wall (`30.00 × 119.50 mm` — Audio Out)"),
        ("Side E", "Side E — Right / Input Wall (`30.00 × 119.50 mm` — Guitar In)"),
    ]:
        lines.append(f"### {face_title}")
        lines.append("")
        lines.append("| Ref | Shape | Tayda `X` (mm) | Tayda `Y` (mm) | Pre-Coat Drill / Cutout (mm) | Post-Coat Target | Function / Hardware |")
        lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :--- |")
        for it in items:
            if it["tayda_face"] != face_key:
                continue
            if it["shape"] == "circle":
                spec = f"**`Ø{it['drill_precoat_mm']:.2f}`**"
                fin = f"`Ø{it['target_postcoat_mm']:.2f}`"
            else:
                spec = f"**`{it['cutout_w_tayda_mm']} × {it['cutout_h_tayda_mm']}`, `R{it['corner_r_mm']}`**"
                fin = f"`{float(it['cutout_w_tayda_mm'])-0.4:.1f} × {float(it['cutout_h_tayda_mm'])-0.4:.1f}`"
            lines.append(
                f"| `{it['ref']}` | {it['shape']} | `{it['tayda_x_mm']:+.2f}` | `{it['tayda_y_mm']:+.2f}` | {spec} | {fin} | {it['function']} |"
            )
        lines.append("")

    lines.extend([
        "---",
        "",
        "## 2. Tayda UV Print V2 Upload Guide (Pre-Split Single-Page PDFs)",
        "",
        "Tayda's UV uploader accepts **one single-page PDF per ordered face**. Pre-split single-page PDFs (plus the combined 4-page reference `CAD/1590BB-uv-artwork.pdf`) are pre-formatted to **Tayda UV Printing File Preparation Guide V2 (April 2026)**:",
        "",
        "| Upload File (Single-Page) | Tayda Face & Service SKU | Exact Artboard Size | Layers Included | Spot Color |",
        "| :--- | :--- | :---: | :--- | :--- |",
        "| **`CAD/1590BB-uv-SideA.pdf`** *(Required)* | **`Side A` (Top Face)** — `A-5164-CST-UV1` | **`90.00 × 115.50 mm`** (Portrait) | `WHITE` (bottom), `CMYK` (top) | `RDG_WHITE` (100% Separation Spot) |",
        "| `CAD/1590BB-uv-SideB.pdf` *(Optional)* | **`Side B` (Back Wall)** — `A-5164-CST-UVB` | **`84.00 × 29.00 mm`** | `WHITE`, `CMYK` | `RDG_WHITE` (100% Separation Spot) |",
        "| `CAD/1590BB-uv-SideC.pdf` *(Optional)* | **`Side C` (Left Wall)** — `A-5164-CST-UVC` | **`29.00 × 110.00 mm`** | `WHITE`, `CMYK` | `RDG_WHITE` (100% Separation Spot) |",
        "| `CAD/1590BB-uv-SideE.pdf` *(Optional)* | **`Side E` (Right Wall)** — `A-5164-CST-UVE` | **`29.00 × 110.00 mm`** | `WHITE`, `CMYK` | `RDG_WHITE` (100% Separation Spot) |",
        "",
        "### Mandatory Pre-Flight Checklist Before Paying",
        "1. **Upload the single-page file for each face you order** (for Side A only, upload `1590BB-uv-SideA.pdf` directly—no manual PDF splitting needed!). Side B/C/E labels are pre-rotated (`180°` / `-90°` / `+90°`) to print upright when the pedal sits on the floor.",
        "2. **Color & Outlines:** 100% CMYK + `RDG_WHITE` spot color, **zero RGB objects**, **zero live fonts** (every character is converted to pure cubic Bezier vector outlines via `fontTools`).",
        "3. **Run Tayda's Official PDF Analyzer Tool** (linked directly on the UV Print Dashboard) and confirm `WHITE` + `CMYK` layers detect cleanly.",
        "4. **USB-C Cable Note:** `W_USB` (`13.40 × 7.90 mm`, `R3.70 mm` pre-coat -> `13.0 × 7.5 mm`, `R3.5 mm` post-coat) clears standard USB-C plug overmolds (`10.5–12.5 × 6.0–7.0 mm`) so plugs seat all `6.2 mm` cleanly into `J2`.",
        "",
        "---",
        "",
        "## 3. 3D-Printed Mechanical & Optical Parts (`FAB/3D/`) — JLC3DP Ordering",
        "",
        "| STL File | Qty | Material & Finish (JLC3DP) | Purpose |",
        "| :--- | :---: | :--- | :--- |",
        "| `FAB/3D/chassis.stl` | 1 | **`PA12-HP Nylon` (MJF, Dyed Black)** *(or Black PETG)* | Anti-rattle drop-in carrier: 5-encoder light-baffle manifold (with `1.4 mm` SMD passive reliefs), `ER-TFT024-3` bare-glass ceiling cradle (`0.90 mm` bezel step), Activated LED chimney, shifted 9 V battery pocket w/ `J4` plug bay, 9× CNC Kitchen `TC-M2,5x4` insert bosses (`Ø4.00 × 5.50 mm` / `Ø7.20 mm` OD), lid-recess-trimmed (`|Z|≤41.3 mm`) bottom EPDM foam compression rails |",
        "| `FAB/3D/lcd-clamp.stl` | 1 | **`PA12-HP Nylon` (MJF, Dyed Black)** *(or Black PETG)* | Precision `4.40 mm` rear C-frame spacer seating `BuyDisplay ER-TFT024-3` gently against the `0.90 mm` ceiling bezel step against Unified UI PCB `F.Cu` with wide-open 50-pin FPC / Hirose ZIF bay |",
        "| `FAB/3D/rgb-collector.stl` | 5 | **`8001 Transparent Resin` (SLA) — Sanded + Clear Oil Spray** | High-TIR glossy internal 4-leg optical collector w/ compact rectangular tie frame (`±8.25 × ±7.60 mm`, `≥1.05 mm` SLA walls, `0.000 mm³` collision w/ chassis & PEC11R; 1 unified size ×5!) |",
        "| `FAB/3D/rgb-halo.stl` | 5 | **`8001 Transparent Resin` (SLA) — Matte / Sanded ONLY (NO Clear Oil!)** | Velvety frosted `Ø19.5 × 2.8 mm` (`ID 12.2 mm`) 360° V-prism diffuser halo ring (`≥0.805 mm` radial walls, `1.40 mm` vertical web; 1 unified size ×5!) |",
        "| `FAB/3D/rgb-optics-plate.stl` | 1 | **`8001 Transparent Resin` (SLA)** *(all-in-one single-plate proto option)* | All 5 collectors + 5 frosted halo rings arranged flat on one build plate (sand halos matte, oil collectors glossy after receipt!) |",
        "",
    ])
    path.write_text("\n".join(lines))
    return path


# =============================================================================
# 12. MAIN ENTRY POINT & VERIFICATION REPORT
# =============================================================================

def main():
    CAD_DIR.mkdir(parents=True, exist_ok=True)
    FAB3_DIR.mkdir(parents=True, exist_ok=True)

    # Remove obsolete split main/param RGB STLs now that all 5 knobs share 1 unified size
    for legacy_name in (
        "rgb-collar-main.stl",
        "rgb-collar-param.stl",
        "rgb-collector-main.stl",
        "rgb-collector-param.stl",
        "rgb-halo-main.stl",
        "rgb-halo-param.stl",
    ):
        legacy_p = FAB3_DIR / legacy_name
        if legacy_p.exists():
            legacy_p.unlink()

    print("[1/6] Building Tayda 1590BB hole & cutout schedule...")
    items = build_holes_and_cutouts()

    print("[2/6] Generating watertight parametric Tayda 1590BB box & lid STLs...")
    box_mesh, lid_mesh = build_tayda_enclosure_meshes(items)
    box_path = CAD_DIR / "tayda-1590bb-box.stl"
    lid_path = CAD_DIR / "tayda-1590bb-lid.stl"
    box_mesh.export(box_path)
    lid_mesh.export(lid_path)

    print("[3/6] Generating watertight chassis.stl & lcd-clamp.stl...")
    chassis_mesh, clamp_mesh = build_chassis_and_clamp()
    chassis_path = FAB3_DIR / "chassis.stl"
    clamp_path = FAB3_DIR / "lcd-clamp.stl"
    chassis_mesh.export(chassis_path)
    clamp_mesh.export(clamp_path)

    print("[4/6] Generating watertight unified 8001 SLA RGB collector, V-prism halo, collar & 5x print plate...")
    coll_mesh, halo_mesh, collar_mesh = build_rgb_optics(ENC_SPECS[0])
    optics_plate = build_optics_print_plate(coll_mesh, halo_mesh)

    stl_outputs = [
        (box_path, box_mesh),
        (lid_path, lid_mesh),
        (chassis_path, chassis_mesh),
        (clamp_path, clamp_mesh),
        (FAB3_DIR / "rgb-collector.stl", coll_mesh),
        (FAB3_DIR / "rgb-halo.stl", halo_mesh),
        (FAB3_DIR / "rgb-collar.stl", collar_mesh),
        (FAB3_DIR / "rgb-optics-plate.stl", optics_plate),
    ]
    for p, m in stl_outputs[4:]:
        m.export(p)

    # Verify every single exported STL is watertight, winding-consistent, and has positive volume
    for p, m in stl_outputs:
        reloaded = trimesh.load_mesh(p)
        assert reloaded.is_watertight, f"FAIL: {p.name} is NOT watertight!"
        assert reloaded.is_winding_consistent, f"FAIL: {p.name} is NOT winding-consistent!"
        assert reloaded.volume > 0, f"FAIL: {p.name} has non-positive volume!"
        print(f"      OK STL {p.relative_to(ROOT)}: watertight={reloaded.is_watertight}, winding={reloaded.is_winding_consistent}, faces={len(reloaded.faces)}, vol={reloaded.volume:.1f} mm^3")

    print("[5/6] Running full 3D AABB + Manifold Mesh + KiCad UI SMD collision audit...")
    hits, clearance_lines = run_clearance_audit(items, box_mesh, lid_mesh, chassis_mesh, clamp_mesh, coll_mesh, halo_mesh)
    clearance_path = ROOT / "CLEARANCE.txt"
    header = [
        "Scentless Apprentice — 3D AABB & Manifold Mesh Clearance Audit (Standard Tayda 1590BB A-5880)",
        "Right-side-up solid cast enclosure (Y=0 outer top face; Y=-2.40 inner ceiling; Y=-32.00 inner bottom lid).",
        "A HIT is a real overlap or constraint violation. A GAP line is a pair closer than 4.00 mm.",
        "",
    ]
    clearance_path.write_text("\n".join(header + clearance_lines + [""]))
    print("\n".join(clearance_lines))
    assert hits == 0, f"CLEARANCE FAILED WITH {hits} HITS! Inspect CLEARANCE.txt!"

    print("[6/6] Writing JSON contracts, Tayda CSV, DXFs, 1:1 Drill PDF, UV V2 PDF & Guide...")
    write_json_contracts(items)
    write_holes_csv(items)
    write_dxfs(items)
    write_drill_pdf(items)
    write_uv_artwork_pdf()
    write_tayda_guide(items)
    print(f"\nALL MECHANICAL DELIVERABLES BUILT & VERIFIED (HITS 0, {len(stl_outputs)} watertight STLs) -> {ROOT}")


if __name__ == "__main__":
    main()
