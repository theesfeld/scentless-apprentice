#!/usr/bin/env python3
"""Scentless Apprentice — Master Mechanical, Tayda 1590BB CNC/UV & 3D-Chassis CAD Builder.

Single source of truth for:
  - Right-side-up Standard Tayda 1590BB (A-5164, matte black sand texture)
  - 2-Board SMT Stack (Main Audio/DSP/Power/USB-C PCB + Top UI/RGB/Encoder PCB)
  - Drop-in Anti-Rattle 3D-Printed PA12-HP/PETG Chassis + Rear LCD Clamp
  - 8001 Clear SLA 4-Leg Optical Collectors + 360° V-Prism Frosted Halo Rings
  - Full 3D AABB + Manifold Mesh Collision Verification (HITS == 0)
  - Tayda CNC Drill Package (holes.csv, 1590BB-top.dxf, 1590BB-walls.dxf, 1590BB-drill.pdf)
  - Tayda UV Printing V2 Vector Artwork PDF (1590BB-uv-artwork.pdf: CMYK + RDG_WHITE OCG layers)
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

# --- Standard Tayda 1590BB (A-5164, right-side up) ---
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

# Powder-coat drill oversize rule (Tayda A-5164 mandatory +0.40 mm)
COAT_ALLOW = 0.40

# --- Top Face (Side A) Encoders & RGB Optical Collars ---
ENC_X = 40.00
ENC_SPECS = [
    {
        "id": "ENC0",
        "name": "MAIN",
        "role": "Main Menu / Category & Pedal Selector (24-Detent Clicky + Push)",
        "mpn": "PEC11R-4220F-S0024",
        "knob": "LMS The Void (20.0mm Matte Black, No Indicator)",
        "x": ENC_X,
        "z": -29.50,
        "bushing_drill_precoat": 7.40,
        "bushing_finished": 7.00,
        "opt_radius": 10.40,
        "opt_xy_offset": 7.35,        # 10.40 / sqrt(2) = 7.354 -> 7.35
        "opt_drill_precoat": 3.40,    # >= 3.00 Tayda min; ~3.00 post-coat
        "opt_post_d": 2.80,
        "led_dx": 7.80,
        "led_dz": 7.35,
        "halo_od": 23.20,
        "halo_id": 14.00,
        "knob_od": 20.00,
        "knob_h": 12.50,
        "baffle_r": 12.20,
        "led_indices": [1, 2, 3, 4],
    },
    {
        "id": "ENC1",
        "name": "PARAM 1",
        "role": "Parameter 1 Smooth Push-Encoder (Banks 1-3)",
        "mpn": "PEC11R-4020F-S0024",
        "knob": "LMS The Pantherkill (14.9mm Matte Black)",
        "x": ENC_X,
        "z": -7.00,
        "bushing_drill_precoat": 7.40,
        "bushing_finished": 7.00,
        "opt_radius": 7.90,
        "opt_xy_offset": 5.59,        # 7.90 / sqrt(2) = 5.586 -> 5.59
        "opt_drill_precoat": 3.20,    # >= 3.00 Tayda min; ~2.80 post-coat
        "opt_post_d": 2.60,
        "led_dx": 7.80,
        "led_dz": 6.50,
        "halo_od": 18.20,
        "halo_id": 12.80,
        "knob_od": 14.90,
        "knob_h": 12.70,
        "baffle_r": 9.70,
        "led_indices": [5, 6, 7, 8],
    },
    {
        "id": "ENC2",
        "name": "PARAM 2",
        "role": "Parameter 2 Smooth Push-Encoder (Banks 1-3)",
        "mpn": "PEC11R-4020F-S0024",
        "knob": "LMS The Pantherkill (14.9mm Matte Black)",
        "x": ENC_X,
        "z": +12.50,
        "bushing_drill_precoat": 7.40,
        "bushing_finished": 7.00,
        "opt_radius": 7.90,
        "opt_xy_offset": 5.59,
        "opt_drill_precoat": 3.20,
        "opt_post_d": 2.60,
        "led_dx": 7.80,
        "led_dz": 6.50,
        "halo_od": 18.20,
        "halo_id": 12.80,
        "knob_od": 14.90,
        "knob_h": 12.70,
        "baffle_r": 9.70,
        "led_indices": [9, 10, 11, 12],
    },
    {
        "id": "ENC3",
        "name": "PARAM 3",
        "role": "Parameter 3 Smooth Push-Encoder (Banks 1-3)",
        "mpn": "PEC11R-4020F-S0024",
        "knob": "LMS The Pantherkill (14.9mm Matte Black)",
        "x": ENC_X,
        "z": +32.00,
        "bushing_drill_precoat": 7.40,
        "bushing_finished": 7.00,
        "opt_radius": 7.90,
        "opt_xy_offset": 5.59,
        "opt_drill_precoat": 3.20,
        "opt_post_d": 2.60,
        "led_dx": 7.80,
        "led_dz": 6.50,
        "halo_od": 18.20,
        "halo_id": 12.80,
        "knob_od": 14.90,
        "knob_h": 12.70,
        "baffle_r": 9.70,
        "led_indices": [13, 14, 15, 16],
    },
]

# Vertical stack for Top UI PCB (PEC11R-4x20F-S0024, LB=7.0 mm, 1.50 mm PA12 spacer)
ENC_SPACER_T = 1.50               # Y = -3.90..-2.40 (protruding M7 thread = +3.10 mm above Y=0!)
ENC_BODY_H = 6.50                 # Bourns PEC11R body below bushing shoulder
Y_UI_TOP = Y_CEIL - ENC_SPACER_T - ENC_BODY_H   # -10.40 mm
UI_PCB_T = 1.60
Y_UI_BOT = Y_UI_TOP - UI_PCB_T                  # -12.00 mm
UI_PIN_TIP_Y = Y_UI_BOT - 1.20                  # -13.20 mm (IPC trimmed TH leads)
HALO_H = 2.20                     # External frosted V-prism halo ring height above Y=0
KNOB_SKIRT_REST_Y = 3.40          # +3.40 mm rest (+2.60 mm max 0.8 mm push, clears halo +2.20 & nut +2.50!)

# --- 2.4" LCD (Waveshare 18366, ILI9341 SPI, PH2.0) ---
# Verified directly from official Waveshare 2.4inch-LCD-Module-details-size.jpg:
#   PCB = 70.50 (Z) x 43.30 (X) mm; Active Area = 48.96 (Z) x 36.72 (X) mm
#   4x Ø3.00 mm corner holes inset 2.50 mm from edges -> 65.50 (Z) x 38.30 (X) mm pitch
#   Active area center is shifted +2.35 mm toward the PH2.0 connector ("2.4inch LCD Module") end.
#   Placing PH2.0 end on -Z (Output/Left, away from 1MΩ guitar input) shifts PCB center to Z = +2.35 mm
#   so Window W1 & Active Area sit DEAD-CENTER on Z = 0.00 mm!
LCD_WIN_CX = 3.50
LCD_WIN_CZ = 0.00
LCD_WIN_SX_PRECOAT = 35.40        # Along X_cad (Tayda Side A height); ~35.00 post-coat inside 36.72 AA
LCD_WIN_SZ_PRECOAT = 47.40        # Along Z_cad (Tayda Side A width);  ~47.00 post-coat inside 48.96 AA
LCD_WIN_R = 2.00                  # >= 1.5 mm for Tayda Ø3.0 mm end mill

LCD_PCB_SX = 43.30
LCD_PCB_SZ = 70.50
LCD_AA_OFFSET_Z = 2.35            # PCB center shifted +2.35 so active area lands on Z=0.00
LCD_PCB_CX = LCD_WIN_CX           # +3.50 mm -> X = [-18.15, +25.15]
LCD_PCB_CZ = LCD_WIN_CZ + LCD_AA_OFFSET_Z  # +2.35 mm -> Z = [-32.90, +37.60]
LCD_HOLE_DX = 38.30 / 2.0         # 19.15 mm
LCD_HOLE_DZ = 65.50 / 2.0         # 32.75 mm
LCD_MOUNT_HOLES = [
    (round(LCD_PCB_CX - LCD_HOLE_DX, 2), round(LCD_PCB_CZ - LCD_HOLE_DZ, 2)),  # (-15.65, -30.40)
    (round(LCD_PCB_CX - LCD_HOLE_DX, 2), round(LCD_PCB_CZ + LCD_HOLE_DZ, 2)),  # (-15.65, +35.10)
    (round(LCD_PCB_CX + LCD_HOLE_DX, 2), round(LCD_PCB_CZ - LCD_HOLE_DZ, 2)),  # (+22.65, -30.40)
    (round(LCD_PCB_CX + LCD_HOLE_DX, 2), round(LCD_PCB_CZ + LCD_HOLE_DZ, 2)),  # (+22.65, +35.10)
]
LCD_GASKET_T = 0.50
LCD_GLASS_T = 2.50
LCD_PCB_T = 1.60
Y_LCD_GLASS_TOP = Y_CEIL - LCD_GASKET_T                # -2.90 mm
Y_LCD_GLASS_BOT = Y_LCD_GLASS_TOP - LCD_GLASS_T        # -5.40 mm
Y_LCD_PCB_BOT = Y_LCD_GLASS_BOT - LCD_PCB_T            # -7.00 mm
Y_LCD_CLAMP_BOT = Y_LCD_PCB_BOT - 2.20                 # -9.20 mm
# PH2.0 right-angle socket on back of Waveshare 18366 (-Z edge, 4.8 mm tall):
LCD_PH2_Y0 = Y_LCD_PCB_BOT - 4.80                      # -11.80 mm

# --- Super-Bright Activated LED (WS2812B-B-V6 on Main PCB + Bivar PLP5-2-750 Light Pipe) ---
ACT_LED_X = -24.00
ACT_LED_Z = 0.00
ACT_LED_DRILL_PRECOAT = 4.40      # ~4.00 mm post-coat press-fit for Bivar PLP5-2-750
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
JACK_DRILL_PRECOAT = 9.90         # ~9.50 mm finished (3/8-32)
JACK_BODY_R = 9.60                # Conservative (Lumberg ~8.5 mm, Switchcraft 9.6 mm)
JACK_INWARD_L = 22.50             # Conservative (Lumberg 22.0 mm, Switchcraft 18.8 mm)

# --- Back Wall (+X, Side B) 9 V DC Jack (Lumberg NEB/J 21 C / Cliff FC681473) ---
DC_Z = +22.50                     # Centered in the 14.5 mm pin-free gap between ENC2 (+12.5) & ENC3 (+32.0)!
DC_Y = -19.60                     # Tayda Side B Y = +4.60 mm; 3.85 mm wall below hole; clears Top UI PCB + pins!
DC_DRILL_PRECOAT = 13.10          # ~12.70 mm finished (M12.7 isolated body)
DC_BODY_R = 6.10                  # Lumberg NEB/J 21 C isolated Ø12.0 mm nylon body (+0.1 mm margin)
DC_INWARD_L = 14.30               # Inward from inner wall (+56.80 -> +42.50 mm incl. lugs)

# --- Main PCB & Top UI PCB Elevations & Outlines ---
Y_MAIN_TOP = -21.50               # Top (F.Cu) surface of 4-layer Main PCB
MAIN_PCB_T = 1.60
Y_MAIN_BOT = Y_MAIN_TOP - MAIN_PCB_T  # -23.10 mm (8.90 mm above bottom lid -32.00!)

# USB-C Receptacle (TYPE-C-31-M-12, C165948, 8.94 x 3.26 x 7.35 mm) on Main PCB +X edge
USB_Z = -18.00                    # Centered in 22.5 mm gap between ENC0 (-29.5) & ENC1 (-7.0)!
USB_Y = round(Y_MAIN_TOP + 1.63, 2)  # -19.87 mm (centerline of 3.26 mm tall TYPE-C-31-M-12!)
USB_SLOT_W = 10.60                # Pre-coat oval width along Z (Tayda ±1.0 mm tolerance + 0.4 coat)
USB_SLOT_H = 4.80                 # Pre-coat oval height along Y
USB_SLOT_R = 2.40                 # Full stadium radius (4.80 / 2)
USB_FRONT_X = 56.80               # Receptacle mouth 0.15 mm inside inner wall (+56.95 at Y=-19.9)

# --- 9 V IEC 6F22 Battery + Keystone 233 Snap (Transverse along Z, flush against bottom lid!) ---
# Battery: 48.5 x 26.5 x 17.5 mm + 6.5 mm snap clip = 55.0 x 26.5 x 17.5 mm total envelope.
# Sits on 1.00 mm EPDM foam pad on bottom lid (Y = -32.00) -> Y = [-31.00, -13.50 mm] (+4.30 mm below LCD clamp!).
BAT_X0, BAT_X1 = -12.50, +14.00   # 26.50 mm width
BAT_Z0, BAT_Z1 = -27.50, +27.50   # 55.00 mm length (48.5 battery + 6.5 Keystone 233 snap on -Z end)
BAT_Y0, BAT_Y1 = -31.00, -13.50   # 17.50 mm height (5-second swap when bottom lid is removed!)

# --- Main PCB Exact Polygon & Battery Window Cutout ---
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

MAIN_MOUNT_HOLES = [
    {"id": "MH1", "x": +45.50, "z": -35.50, "drill_mm": 2.70, "courtyard_d_mm": 6.00, "role": "Heel-Left M2.5"},
    {"id": "MH2", "x": +36.00, "z": +35.50, "drill_mm": 2.70, "courtyard_d_mm": 6.00, "role": "Heel-Right M2.5"},
    {"id": "MH3", "x": -21.50, "z": -35.50, "drill_mm": 2.70, "courtyard_d_mm": 6.00, "role": "Toe-Left M2.5"},
    {"id": "MH4", "x": -21.50, "z": +35.50, "drill_mm": 2.70, "courtyard_d_mm": 6.00, "role": "Toe-Right M2.5"},
    {"id": "MH5", "x": +50.50, "z": +8.00,  "drill_mm": 2.70, "courtyard_d_mm": 6.00, "role": "Heel-USB Brace M2.5"},
]

# Key Main PCB component envelopes (for 3D collision audit + pcb_mechanical_interface.json)
ESP32_CX, ESP32_CZ = +29.50, -4.00
ESP32_SX, ESP32_SZ, ESP32_H = 19.00, 31.50, 3.10  # 31.5 along Z, 19.0 along X

# --- Top UI PCB Exact Polygon (24.00 x 82.00 mm) ---
UI_OUTER_PTS = [
    (+27.50, -41.00),
    (+27.50, +41.00),
    (+46.00, +41.00),
    (+51.50, +35.50),   # Heel-Right corner boss chamfer
    (+51.50, -35.50),
    (+46.00, -41.00),   # Heel-Left corner boss chamfer
]
UI_ALIGN_HOLES = [
    {"id": "UH1", "x": +30.00, "z": -18.25, "drill_mm": 2.70, "role": "Baffle Alignment Pin Left"},
    {"id": "UH2", "x": +30.00, "z": +22.25, "drill_mm": 2.70, "role": "Baffle Alignment Pin Right"},
]

# Bottom compression rail Y (sits 1.00 mm above bottom lid -32.00 for 1.0 mm EPDM anti-rattle foam!)
Y_CHASSIS_BOT = -31.00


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
        ACT_LED_X, 0.0, ACT_LED_Z, ACT_LED_DRILL_PRECOAT, 4.00, None, None, None,
        "Bivar PLP5-2-750 (19.05mm polycarbonate light pipe over WS2812B-B-V6 on Main PCB)",
    )
    # 3) 4x Encoder M7 bushings
    for idx, enc in enumerate(ENC_SPECS):
        add(
            f"H{3 + idx}", "Side A", "Top Face", f"{enc['id']} ({enc['name']}) Bushing", "circle",
            enc["x"], 0.0, enc["z"], enc["bushing_drill_precoat"], enc["bushing_finished"],
            None, None, None,
            f"Bourns {enc['mpn']} (M7x0.75 metal-to-metal) + {enc['knob']}",
        )
    # 4) 16x RGB Optical Collector Holes (4 per encoder at 45° diagonals)
    diags = [("NW", +1, -1), ("NE", +1, +1), ("SE", -1, +1), ("SW", -1, -1)]
    for e_idx, enc in enumerate(ENC_SPECS):
        off = enc["opt_xy_offset"]
        for d_name, sx, sz in diags:
            add(
                f"O{e_idx}_{d_name}", "Side A", "Top Face",
                f"{enc['id']} RGB Collector Leg ({d_name})", "circle",
                enc["x"] + sx * off, 0.0, enc["z"] + sz * off,
                enc["opt_drill_precoat"], round(enc["opt_drill_precoat"] - COAT_ALLOW, 2),
                None, None, None,
                f"8001 Clear SLA Collector Post Ø{enc['opt_post_d']:.2f} mm (R={enc['opt_radius']:.2f})",
            )
    # 5) 2.4" LCD Window W1 (Portrait Tayda Side A: W along Z = 47.40, H along X = 35.40)
    add(
        "W1", "Side A", "Top Face", "2.4in SPI TFT LCD Window", "rect",
        LCD_WIN_CX, 0.0, LCD_WIN_CZ, None, None,
        LCD_WIN_SZ_PRECOAT, LCD_WIN_SX_PRECOAT, LCD_WIN_R,
        "Waveshare 18366 ILI9341 (36.72x48.96 AA; ~35.0x47.0 post-coat bezel mask; R2.0 corners)",
    )
    # 6) Output 1/4" TS Jack (Left -Z Wall = Side C)
    add(
        "J_OUT", "Side C", "Left Wall (-Z Output)", "1/4in Mono TS Output Jack", "circle",
        JACK_X, JACK_Y, -OUT_Z_RIM, JACK_DRILL_PRECOAT, 9.50, None, None, None,
        "Lumberg KLBM 3 (or Switchcraft 11), 3/8-32 bushing",
    )
    # 7) Input 1/4" TRS Jack (Right +Z Wall = Side E)
    add(
        "J_IN", "Side E", "Right Wall (+Z Input)", "1/4in Stereo TRS Input Jack", "circle",
        JACK_X, JACK_Y, +OUT_Z_RIM, JACK_DRILL_PRECOAT, 9.50, None, None, None,
        "Lumberg KLB 3 (or Switchcraft 12B), 3/8-32 bushing; Ring = BAT_NEG disconnect",
    )
    # 8) Isolated Switched 9 V DC Jack (Back +X Wall = Side B)
    add(
        "J_DC", "Side B", "Back/Heel Wall (+X)", "Isolated Switched 9V DC Jack", "circle",
        +OUT_X_RIM, DC_Y, DC_Z, DC_DRILL_PRECOAT, 12.70, None, None, None,
        "Lumberg NEB/J 21 C (or Cliff FC681473), 2.1x5.5mm center-neg isolated nylon body",
    )
    # 9) USB-C Oval Cutout (Back +X Wall = Side B)
    add(
        "W_USB", "Side B", "Back/Heel Wall (+X)", "USB-C Programming / Debug Port", "oval",
        +OUT_X_RIM, USB_Y, USB_Z, None, None,
        USB_SLOT_W, USB_SLOT_H, USB_SLOT_R,
        "Hroparts TYPE-C-31-M-12 (C165948) on Main PCB (+1.0 mm Tayda wall tol + 0.4 coat)",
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
                # Stadium oval along Z (width) x Y (height), extruded through +X wall
                p_zy = stadium_poly(z, y, USB_SLOT_W, USB_SLOT_H, segs=16)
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
    """
    opt_off = enc["opt_xy_offset"]
    post_r = enc["opt_post_d"] / 2.0
    led_dx = enc["led_dx"]
    led_dz = enc["led_dz"]
    foot_r = 1.50                     # Ø3.00 mm flat optical collector foot
    y_led_top = Y_UI_TOP + 0.65       # -9.75 mm (SK6812-EC20 0.65 mm tall)
    y_foot = y_led_top + 0.30         # -9.45 mm (0.30 mm air gap above silicone lens)
    y_ceil = Y_CEIL                   # -2.40 mm
    y_post_top = +1.00                # Protrudes +1.00 mm above Y = 0.00 into halo coupling sockets!

    # 1) Internal 4-Leg Clear SLA Collector
    # 4 smooth lofted tapered legs from LED feet (y_foot) up to inner ceiling (y_ceil),
    # then straight vertical posts through the 2.40 mm cast aluminum top face to +1.00 mm!
    legs = []
    diags = [(+1, -1), (+1, +1), (-1, +1), (-1, -1)]
    for sx, sz in diags:
        lx0, lz0 = sx * led_dx, sz * led_dz
        px, pz = sx * opt_off, sz * opt_off
        legs.append(make_frustum_loft(lx0, y_foot, lz0, foot_r, px, y_ceil, pz, post_r, sections=28))
        legs.append(make_cyl_y(px, y_ceil - 0.2, y_post_top, pz, post_r, sections=28))

    # Slim keyed spider ring joining all 4 legs at y_foot..y_foot+1.60 mm (outside PEC11R body ±6.6 mm!)
    # Ring radius sits cleanly around the 4 feet without crossing the encoder body (12.5 x 13.2 mm).
    r_foot_mid = math.hypot(led_dx, led_dz)
    spider_outer = Point(0, 0).buffer(r_foot_mid + 1.15, quad_segs=32)
    spider_inner = Point(0, 0).buffer(r_foot_mid - 1.15, quad_segs=32)
    spider_poly = spider_outer.difference(spider_inner)
    # Trim spider slightly where PEC11R tabs sit if needed (r_foot_mid - 1.15 >= 9.00 > 7.4 mm tabs -> 100% clear!)
    spider_mesh = extrude_xz(spider_poly, y_foot + 0.40, 1.50)
    collector = bool_union([*legs, spider_mesh])

    # 2) External 360° Frosted Diffuser Halo Ring (Y = 0.00..+2.20 mm)
    r_out = enc["halo_od"] / 2.0
    r_in = enc["halo_id"] / 2.0
    bevel = 0.60
    # Base cylinder (0.00..1.60) + 45° outer top bevel frustum (1.60..2.20)
    halo_base = make_cyl_y(0.0, 0.0, HALO_H - bevel, 0.0, r_out, sections=64)
    halo_top = make_frustum_loft(0.0, HALO_H - bevel, 0.0, r_out, 0.0, HALO_H, 0.0, r_out - bevel, sections=64)
    halo_solid = bool_union([halo_base, halo_top])

    # Cut center bore (clears M7 nut & washer!), 4x underside coupling sockets, and 4x top 45° V-prism dimples!
    halo_cuts = [make_cyl_y(0.0, -0.5, HALO_H + 0.5, 0.0, r_in, sections=64)]
    sock_r = post_r + 0.10            # +0.20 mm diametral SLA slip fit
    vprism_r = 1.30 if enc["id"] == "ENC0" else 1.10
    vprism_d = 0.85 if enc["id"] == "ENC0" else 0.75
    for sx, sz in diags:
        px, pz = sx * opt_off, sz * opt_off
        # Underside blind coupling socket (Y = -0.2..+1.10)
        halo_cuts.append(make_cyl_y(px, -0.2, 1.10, pz, sock_r, sections=28))
        # Top 45° conical V-prism beam-splitter dimple (redirects vertical light 90° CW+CCW around ring!)
        halo_cuts.append(
            make_frustum_loft(
                px, HALO_H - vprism_d, pz, 0.08,
                px, HALO_H + 0.15, pz, vprism_r + 0.15,
                sections=28,
            )
        )
    halo = bool_diff(halo_solid, halo_cuts)

    # 3) Combined assembly (both watertight shells in true CAD pose; translate halo slightly or union cleanly)
    # Note: collector posts (y_post_top=+1.00) sit cleanly inside halo sockets (depth 1.10, +0.10 radial gap),
    # so concatenating the two disjoint watertight shells preserves is_watertight == True for multi-body render/export!
    combined = trimesh.util.concatenate([collector, halo])
    assert collector.is_watertight and halo.is_watertight and combined.is_watertight
    return collector, halo, combined


def build_optics_print_plate(
    coll_main: trimesh.Trimesh,
    halo_main: trimesh.Trimesh,
    coll_param: trimesh.Trimesh,
    halo_param: trimesh.Trimesh,
) -> trimesh.Trimesh:
    """Arrange all 4 collectors + 4 frosted halo rings flat on Z=0 print bed for JLCPCB 8001 SLA upload."""
    # Rotate CAD Y-up -> standard slicer Z-up: (X, Y, Z) -> (X, Z, Y) via -90° about X
    R_zup = trimesh.transformations.rotation_matrix(math.pi / 2.0, [1, 0, 0])

    def place_on_bed(m: trimesh.Trimesh, px: float, py: float) -> trimesh.Trimesh:
        c = m.copy()
        c.apply_transform(R_zup)
        b = c.bounds
        cx = 0.5 * (b[0][0] + b[1][0])
        cy = 0.5 * (b[0][1] + b[1][1])
        c.apply_translation([px - cx, py - cy, -b[0][2]])
        return c

    # Row 0 (y=0): 1 Main Collector + 3 Param Collectors
    # Row 1 (y=30): 1 Main Halo + 3 Param Halos
    xs = [0.0, 28.0, 52.0, 76.0]
    parts = [
        place_on_bed(coll_main, xs[0], 0.0),
        place_on_bed(coll_param, xs[1], 0.0),
        place_on_bed(coll_param, xs[2], 0.0),
        place_on_bed(coll_param, xs[3], 0.0),
        place_on_bed(halo_main, xs[0], 29.0),
        place_on_bed(halo_param, xs[1], 29.0),
        place_on_bed(halo_param, xs[2], 29.0),
        place_on_bed(halo_param, xs[3], 29.0),
    ]
    plate = trimesh.util.concatenate(parts)
    assert plate.is_watertight, "Optics plate must be watertight!"
    return plate


# =============================================================================
# 7. DROP-IN ANTI-RATTLE CHASSIS (chassis.stl) & LCD CLAMP (lcd-clamp.stl)
# =============================================================================

def build_chassis_and_clamp() -> tuple[trimesh.Trimesh, trimesh.Trimesh]:
    """Build watertight PA12-HP/PETG anti-rattle drop-in carrier + rear LCD retention clamp.

    Assembly philosophy (Top-Down Cage, Zero Lid Wires, 5-Second Battery Swap):
      - Seats dead-solid against 1590BB inner ceiling (Y = -2.40 mm) & inner walls (0.3 mm margin).
      - Integrates:
        1. 4-Encoder Opaque Light-Baffle Manifold + 1.50 mm M7 bushing spacer bosses
        2. Waveshare 18366 LCD Cradle + 4x M2.5 heat-set insert bosses (Ø4.0 mm pilot)
        3. Activated LED Light-Tight Chimney (Ø4.30 ID / Ø7.60 OD) + WS2812B-B-V6 bottom hood
        4. Open-Bottom Transverse 9V Battery Pocket (X=-12.5..+14.0, Z=-27.5..+27.5, Y=-31.0..-13.5)
        5. Left & Right Perimeter Structural Side-Rails (|Z|=40.8..42.8) + 5x Main PCB M2.5 Standoffs
        6. Bottom Anti-Rattle Compression Pads at Y = -31.00 mm (for 1.0 mm EPDM foam to lid at -32.00)
    """
    solids: list[trimesh.Trimesh] = []
    cuts: list[trimesh.Trimesh] = []

    # -------------------------------------------------------------------------
    # A) 4-Encoder Light-Baffle Manifold (Y = -10.40 .. -2.40 mm)
    # -------------------------------------------------------------------------
    # Outer baffle block covering all 4 encoders, trimmed cleanly from corner bosses
    baffle_outer = rounded_rect_poly(40.00, 0.00, 23.60, 84.40, 2.50, segs=8)
    for bx, bz in BOSS_CENTERS:
        baffle_outer = baffle_outer.difference(Point(bx, bz).buffer(BOSS_R + 1.0, quad_segs=20))
    # Clear the DC jack zone on +X/+Z only below Y=-12.50 (baffle ends at Y=-10.40 -> already +2.5 mm above DC!)
    solids.append(extrude_xz(baffle_outer, Y_UI_TOP, Y_CEIL - Y_UI_TOP))

    # Cut 4 isolated encoder + 4-LED optical chambers inside the baffle manifold!
    # Inside each chamber: leave the 1.50 mm tall M7 bushing spacer boss around shaft (Y = -3.90..-2.40),
    # and hollow out Y = -10.60..-3.90 for the encoder body + 4-leg clear collector, plus 4 vertical
    # collector leg passages from Y = -4.20..-2.20 so the 4 clear posts emerge cleanly into the top wall!
    for enc in ENC_SPECS:
        ex, ez = enc["x"], enc["z"]
        off = enc["opt_xy_offset"]
        ldx, ldz = enc["led_dx"], enc["led_dz"]
        # Main lower chamber (houses PEC11R body + 4 LEDs + 4-leg clear collector base)
        ch_sx = 2 * ldx + 3.40        # 19.00 mm along X
        ch_sz = 2 * ldz + 3.40        # 18.10 (Main) / 16.40 (Param) along Z (leaves >= 2.0 mm opaque wall between ENC1/2/3!)
        ch_poly = rounded_rect_poly(ex, ez, ch_sx, ch_sz, 2.00, segs=10)
        cuts.append(extrude_xz(ch_poly, Y_UI_TOP - 0.2, ENC_BODY_H + 0.2))  # Y = -10.60 .. -3.90
        # Center M7 bushing bore through the 1.50 mm spacer boss (Ø7.40 mm)
        cuts.append(make_cyl_y(ex, Y_CEIL - ENC_SPACER_T - 0.5, Y_CEIL + 0.5, ez, 3.70, sections=28))
        # 4x optical leg pass-through tunnels through the 1.50 mm spacer ceiling
        post_tunnel_r = enc["opt_post_d"] / 2.0 + 0.35
        for sx, sz in ((+1, -1), (+1, +1), (-1, +1), (-1, -1)):
            cuts.append(
                make_frustum_loft(
                    ex + sx * (off + 0.4), Y_CEIL - ENC_SPACER_T - 0.3, ez + sz * (off + 0.4), post_tunnel_r + 0.4,
                    ex + sx * off, Y_CEIL + 0.3, ez + sz * off, post_tunnel_r,
                    sections=24,
                )
            )
    # Relief pockets in baffle bottom (1.6 mm tall) for TCA9555PWR & 0603 debounce passives on Top UI F.Cu
    for z_gap in (-18.25, +2.75, +22.25):
        cuts.append(make_box(29.50, 49.50, Y_UI_TOP - 0.2, Y_UI_TOP + 1.80, z_gap - 2.60, z_gap + 2.60))

    # 2x Top UI PCB alignment pins projecting downward from baffle bottom (-10.40 down to -12.40)
    for uh in UI_ALIGN_HOLES:
        solids.append(make_cyl_y(uh["x"], Y_UI_BOT - 0.30, Y_UI_TOP + 1.0, uh["z"], 1.20, sections=20))

    # -------------------------------------------------------------------------
    # B) Waveshare 18366 LCD Cradle & 4x M2.5 Heat-Set Insert Bosses
    # -------------------------------------------------------------------------
    # Outer cradle plate sits flush against inner ceiling (Y = -7.00..-2.40 mm)
    cradle_outer = rounded_rect_poly(LCD_PCB_CX, LCD_PCB_CZ, LCD_PCB_SX + 6.40, LCD_PCB_SZ + 6.40, 2.50, segs=8)
    # Clip cradle right edge so it stays >= 0.4 mm inside inner ceiling wall (±43.30)
    cradle_outer = cradle_outer.intersection(box(-54.0, -42.80, +28.50, +42.80))
    # Bridge smoothly to the baffle manifold at X = +28.20 mm!
    bridge_baffle = box(+25.00, -41.50, +29.50, +41.50)
    cradle_plate = unary_union([cradle_outer, bridge_baffle])
    solids.append(extrude_xz(cradle_plate, Y_LCD_PCB_BOT, Y_CEIL - Y_LCD_PCB_BOT))  # Y = -7.00 .. -2.40

    # Cut exact LCD PCB drop-in pocket (70.90 x 43.70 mm, +0.2 mm/side clearance) from Y = -7.20..-2.90,
    # leaving a 0.50 mm top bezel lip around Window W1 (+2.0 mm wider than W1)!
    lcd_pocket = rounded_rect_poly(LCD_PCB_CX, LCD_PCB_CZ, LCD_PCB_SX + 0.40, LCD_PCB_SZ + 0.40, 1.00, segs=8)
    cuts.append(extrude_xz(lcd_pocket, Y_LCD_PCB_BOT - 0.30, Y_LCD_GLASS_TOP - Y_LCD_PCB_BOT + 0.30))
    # Cut central LCD viewing aperture (matches W1 + 1.0 mm) through the 0.50 mm top lip
    win_ap = rounded_rect_poly(LCD_WIN_CX, LCD_WIN_CZ, LCD_WIN_SX_PRECOAT + 1.20, LCD_WIN_SZ_PRECOAT + 1.20, 2.00, segs=8)
    cuts.append(extrude_xz(win_ap, Y_LCD_GLASS_TOP - 0.50, 2.00))
    # Cut PH2.0 cable exit notch on -Z edge of LCD cradle (Z = -38.5..-32.5, X = -7.5..+14.5)
    cuts.append(make_box(-7.50, +14.50, Y_LCD_PCB_BOT - 0.50, Y_LCD_GLASS_TOP, -39.50, -32.20))

    # 4x M2.5 Heat-Set Insert Bosses at Waveshare 18366 corners (screws pass through lcd-clamp UP into these!)
    # Wait: the 4 holes (-15.65/+22.65, -30.40/+35.10) are inside the LCD PCB outline!
    # So we place 4x M2.5 alignment pins/bosses right at the LCD holes (Ø2.8 mm locating pins from Y=-2.4..-7.0)
    # AND 4x sturdy M2.5 heat-set insert bosses just OUTSIDE the LCD short edges at Z = -36.80 & +40.40
    # (Wait: at +Z, LCD edge is +37.60, inner wall is +43.30 -> +40.40 has 2.9 mm to wall, R=2.6 boss fits!).
    # Even cleaner: place 4x M2.5 insert bosses at X = -20.80 & +26.20? Check X = -20.80 vs LED chimney (-20.20):
    # LED chimney is ONLY at Z = 0 (±3.8)! At Z = ±25.00, X = -20.80 is 100% WIDE OPEN!
    # Let's check 4x LCD clamp M2.5 insert bosses at:
    #   (-20.40, -24.00), (-20.40, +24.00), (+27.20, -24.00), (+27.20, +24.00) -> wait: +27.20 is right at UI PCB edge (+27.50)!
    # Better: use the 4x Waveshare corner holes directly with M2.5 screws threading UP into brass heat-set inserts
    # seated in the 0.5 mm+2.5 mm = 3.0 mm ceiling bosses ABOVE the Waveshare PCB corners?
    # Look at /tmp/ws18366_size.jpg: the LCD glass stops well inside the 4 corner ears! Above the 4 blue PCB corner ears
    # (2.50 mm from corner), there is NO glass — full 3.00 mm height from Y = -5.40 up to Y = -2.40 mm!
    # Plus adding 2x outer clamp ears at (-20.50, -20.00) and (-20.50, +20.00) AND 2x at (+26.50, -36.50) and (+26.50, +37.50)?
    # Even cleaner & rock-solid: put 4x M2.5 heat-set inserts in sturdy Ø6.2 mm bosses at:
    #   LC1 = (-20.80, -24.00), LC2 = (-20.80, +24.00), LC3 = (+24.00, -37.20), LC4 = (+24.00, +39.80 -> no, +40.0 hits rail)
    # WAIT: Look at (-15.65, -36.60), (-15.65, +40.20? tight), vs putting 4x clamp bosses at:
    #   (-20.60, -26.00), (-20.60, +26.00) [on -X side of LCD, 2.45 mm clear of LCD edge -18.15, miles clear of LED chimney Z=0!]
    #   and using 2x locating tabs on +X that slide cleanly into slots in the baffle wall at X = +28.20!
    # PLUS 4x integral Ø2.75 mm corner locating pins in the cradle pocket at exact LCD_MOUNT_HOLES (Y = -7.00..-2.40) so LCD cannot shift 0.1 mm in X or Z!
    for hx, hz in LCD_MOUNT_HOLES:
        # Solid boss behind PCB corner ear (Y = -5.40..-2.40, clears glass) + locating pin (Y = -7.00..-5.40)
        solids.append(make_cyl_y(hx, Y_LCD_GLASS_BOT, Y_CEIL, hz, 2.40, sections=20))
        solids.append(make_cyl_y(hx, Y_LCD_PCB_BOT + 0.1, Y_LCD_GLASS_BOT + 0.2, hz, 1.35, sections=20))

    LCD_CLAMP_BOSSES = [
        (-20.80, -26.00),
        (-20.80, +26.00),
        (+15.00, -36.80),
        (+15.00, +40.20),
    ]
    # Wait: check (+15.00, +40.20) — R=2.8 reaches +43.00 (inside inner ceiling +43.30, merges right into right side rail!).
    # Check (-20.80, ±26.00) — R=3.0 reaches X=-23.80 (clear of jacks X=-28.40 and LED chimney Z=±3.8!).
    # Check (+15.00, -36.80) — R=2.8 reaches X=+12.2..+17.8 (clear of PH2.0 plug X=-6.5..+13.5? Move to X=+19.50, Z=-36.80!).
    LCD_CLAMP_BOSSES = [
        (-20.80, -24.00),
        (-20.80, +24.00),
        (+20.50, -36.80),
        (+20.50, +37.80),
    ]
    for cx, cz in LCD_CLAMP_BOSSES:
        solids.append(make_cyl_y(cx, Y_LCD_PCB_BOT, Y_CEIL, cz, 2.80, sections=24))
        # M2.5 heat-set insert pilot hole (Ø3.6 mm for short M2.5x4 insert, 4.2 mm deep from Y=-7.00 up to -2.80)
        cuts.append(make_cyl_y(cx, Y_LCD_PCB_BOT - 0.3, Y_CEIL - 0.4, cz, 1.80, sections=20))

    # -------------------------------------------------------------------------
    # C) Activated LED Light-Tight Chimney (X = -24.00, Z = 0.00, Y = -20.80..-2.40)
    # -------------------------------------------------------------------------
    # Connects via a rigid 5.0 mm wide rib back to the LCD cradle (-18.15) at Y = -7.00..-2.40!
    solids.append(make_box(ACT_LED_X, LCD_PCB_CX - LCD_PCB_SX / 2.0 + 1.0, Y_LCD_PCB_BOT, Y_CEIL, -2.50, +2.50))
    # Cylindrical opaque chimney around Bivar PLP5-2-750 stem (Y = -19.50..-2.40)
    solids.append(make_cyl_y(ACT_LED_X, -19.50, Y_CEIL, ACT_LED_Z, ACT_LED_CHIMNEY_R_OUT, sections=32))
    # Bottom hood enveloping WS2812B-B-V6 (5x5x1.57 mm) cleanly down to Y = -21.00 (0.5 mm above Main PCB -21.50)
    solids.append(make_box(ACT_LED_X - 4.00, ACT_LED_X + 4.00, -21.00, -18.50, ACT_LED_Z - 4.00, ACT_LED_Z + 4.00))
    # Inner optical bore (Ø4.30 mm) + bottom LED hood pocket (5.80 x 5.80 mm)
    cuts.append(make_cyl_y(ACT_LED_X, -19.60, Y_CEIL + 0.5, ACT_LED_Z, 2.15, sections=28))
    cuts.append(make_box(ACT_LED_X - 2.90, ACT_LED_X + 2.90, -21.30, -19.20, ACT_LED_Z - 2.90, ACT_LED_Z + 2.90))

    # -------------------------------------------------------------------------
    # D) Transverse 9 V Battery Cradle (Open Bottom toward Lid! Y = -31.00 .. -11.50)
    # -------------------------------------------------------------------------
    # Outer cradle box fits INSIDE the Main PCB 32.50 x 60.00 mm cutout (X=-15.50..+17.00, Z=-30.00..+30.00)
    # with >= 0.70 mm radial clearance to the Main PCB edges!
    bat_wall = 1.50
    cradle_x0, cradle_x1 = BAT_X0 - bat_wall - 0.30, BAT_X1 + bat_wall + 0.30   # -14.30 .. +15.80 (+1.20 mm clear of PCB!)
    cradle_z0, cradle_z1 = BAT_Z0 - bat_wall - 0.30, BAT_Z1 + bat_wall + 0.30   # -29.30 .. +29.30 (+0.70 mm clear of PCB!)
    # Ceiling plate of battery cradle sits at Y = -13.50 .. -11.50 (+2.30 mm clear below LCD clamp -9.20!)
    solids.append(make_box(cradle_x0, cradle_x1, Y_CHASSIS_BOT, -11.50, cradle_z0, cradle_z1))
    # Hollow interior for 9V battery + Keystone 233 snap (open bottom Y = -31.50 .. -13.50!)
    cuts.append(make_box(BAT_X0 - 0.30, BAT_X1 + 0.30, Y_CHASSIS_BOT - 0.50, BAT_Y1, BAT_Z0 - 0.30, BAT_Z1 + 0.30))
    # Wire exit slot on -Z snap end of battery cradle (Y = -20.0..-14.0) for Keystone 233 red/black leads
    cuts.append(make_box(-4.00, +4.00, -20.50, -14.50, cradle_z0 - 1.0, BAT_Z0 + 0.5))
    # Finger-grip side cutouts at bottom rim so user can grab and pull out the 9V battery in 2 seconds!
    cuts.append(make_box(cradle_x0 - 1.0, cradle_x1 + 1.0, Y_CHASSIS_BOT - 0.5, Y_CHASSIS_BOT + 9.0, -7.0, +7.0))

    # 2x Horizontal Tie-Beams connecting Battery Cradle ceiling (Y=-13.5..-11.5) to the Left/Right Perimeter Side Rails
    # (Above Main PCB Y=-21.50, Below LCD Clamp Y=-9.20, clear of PH2.0 plug X=-6.5..+13.5 on -Z!)
    for tx0, tx1 in ((+13.60, +16.00), (-14.30, -11.50)):
        solids.append(make_box(tx0, tx1, -13.80, -11.50, -42.80, cradle_z0 + 0.5))
        solids.append(make_box(tx0, tx1, -13.80, -11.50, cradle_z1 - 0.5, +42.80))

    # -------------------------------------------------------------------------
    # E) Left & Right Perimeter Structural Side-Rails + 5x Main PCB M2.5 Standoffs
    # -------------------------------------------------------------------------
    # Side-rails sit cleanly OUTSIDE Main PCB (Z = ±40.50) and INSIDE inner walls (Z = ±43.30 ceiling -> ±44.60 rim):
    # Z = [-42.80, -40.90] and [+40.90, +42.80] (1.90 mm thick structural rails spanning X = -24.50..+46.50)
    for sgn in (-1, +1):
        z_in = sgn * 40.90
        z_out = sgn * 42.80
        solids.append(make_box(-24.50, +46.50, Y_CHASSIS_BOT, -21.50, min(z_in, z_out), max(z_in, z_out)))
        solids.append(make_box(-24.50, -16.50, -22.00, Y_CEIL, min(z_in, z_out), max(z_in, z_out)))
        solids.append(make_box(+14.00, +46.50, -22.00, Y_CEIL, min(z_in, z_out), max(z_in, z_out)))

    # Lower Horizontal Cross-Frame under Main PCB (Y = -31.00 .. -27.50 mm, well below Main PCB bottom -23.10!)
    solids.append(make_box(+43.50, +52.00, Y_CHASSIS_BOT, -27.50, -42.00, +12.50))
    solids.append(make_box(+32.50, +39.50, Y_CHASSIS_BOT, -27.50, -42.80, +42.80))
    solids.append(make_box(-24.50, -18.50, Y_CHASSIS_BOT, -27.50, -42.80, +42.80))
    solids.append(make_box(+38.00, +51.50, Y_CHASSIS_BOT, -27.50, +5.00, +11.00))
    solids.append(make_box(+38.00, +48.50, Y_CHASSIS_BOT, -27.50, -38.50, -32.50))

    # 5x Main PCB M2.5 Standoff Bosses rising from bottom frame (Y = -31.00) up to Main PCB bottom (Y = -23.10 mm!)
    for mh in MAIN_MOUNT_HOLES:
        mx, mz = mh["x"], mh["z"]
        solids.append(make_cyl_y(mx, Y_CHASSIS_BOT, Y_MAIN_BOT, mz, 3.00, sections=24))
        cuts.append(make_cyl_y(mx, Y_MAIN_BOT - 4.50, Y_MAIN_BOT + 0.40, mz, 1.80, sections=20))

    chassis_raw = bool_union(solids)
    for bx, bz in BOSS_CENTERS:
        cuts.append(make_cyl_y(bx, Y_LID_OUT, Y_TOP_OUT, bz, BOSS_R + 0.80, sections=24))
    chassis = bool_diff(chassis_raw, cuts)

    # -------------------------------------------------------------------------
    # F) Rear LCD Retention Clamp Plate (lcd-clamp.stl, Y = -9.20 .. -7.00 mm)
    # -------------------------------------------------------------------------
    clamp_outer = rounded_rect_poly(LCD_PCB_CX, LCD_PCB_CZ, LCD_PCB_SX + 3.00, LCD_PCB_SZ + 2.00, 2.00, segs=8)
    ears = [Point(cx, cz).buffer(2.80, quad_segs=16) for cx, cz in LCD_CLAMP_BOSSES]
    ear_bridges = [
        box(-21.50, -26.50, -16.50, -21.50),
        box(-21.50, +21.50, -16.50, +26.50),
        box(+18.00, -37.20, +23.00, -31.50),
        box(+18.00, +35.00, +23.00, +39.00),
    ]
    clamp_2d = unary_union([clamp_outer, *ears, *ear_bridges])
    # Cut large central window over rear SMDs + open cutout on -Z side for the Waveshare PH2.0 right-angle socket!
    smd_win = rounded_rect_poly(LCD_PCB_CX, LCD_PCB_CZ + 3.0, LCD_PCB_SX - 10.0, LCD_PCB_SZ - 18.0, 2.0, segs=8)
    ph2_cut = box(-8.00, -36.00, +15.00, -23.50)
    # Also keep >= 0.40 mm clear of Activated LED chimney (R = 3.80 at -24, 0) & side rails (|Z| = 40.90) & baffle (+28.20)!
    led_clr = Point(ACT_LED_X, ACT_LED_Z).buffer(ACT_LED_CHIMNEY_R_OUT + 0.40, quad_segs=20)
    clamp_2d = clamp_2d.difference(unary_union([smd_win, ph2_cut, led_clr]))
    clamp_2d = clamp_2d.intersection(box(-54.0, -40.60, +26.80, +40.60))
    clamp_body = extrude_xz(clamp_2d, Y_LCD_CLAMP_BOT, Y_LCD_PCB_BOT - Y_LCD_CLAMP_BOT)
    clamp_holes = [
        make_cyl_y(cx, Y_LCD_CLAMP_BOT - 0.5, Y_LCD_PCB_BOT + 0.5, cz, 1.40, sections=20)
        for cx, cz in LCD_CLAMP_BOSSES
    ]
    lcd_clamp = bool_diff(clamp_body, clamp_holes)

    assert chassis.is_watertight and lcd_clamp.is_watertight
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


def run_clearance_audit(
    items: list[dict],
    box_mesh: trimesh.Trimesh,
    lid_mesh: trimesh.Trimesh,
    chassis_mesh: trimesh.Trimesh,
    clamp_mesh: trimesh.Trimesh,
) -> tuple[int, list[str]]:
    """Comprehensive 3D collision & clearance audit across ALL electromechanical components + meshes."""
    env: list[tuple[str, np.ndarray]] = []

    # 1) 4x Corner Screw Bosses & 4x 6-32 Cover Screws
    for idx, (bx, bz) in enumerate(BOSS_CENTERS, 1):
        env.append((f"corner-boss-{idx}", cyl_y_aabb(bx, Y_LID_IN, Y_CEIL, bz, BOSS_R)))

    # 2) 4x Encoders (body, clipped pins, top M7 nut, frosted halo, aluminum knob)
    for enc in ENC_SPECS:
        ex, ez = enc["x"], enc["z"]
        eid = enc["id"].lower()
        # PEC11R body (12.5 along Z x 13.2 along X x 6.5 tall)
        env.append((f"{eid}-body", box_aabb(ex - 6.60, ex + 6.60, Y_UI_TOP, Y_UI_TOP + ENC_BODY_H, ez - 6.25, ez + 6.25)))
        # Clipped TH pins below UI PCB (A/C/B at +7.50, SW at -7.00, tabs at ±7.00 Z)
        env.append((f"{eid}-pins", box_aabb(ex - 7.40, ex + 7.90, UI_PIN_TIP_Y, Y_UI_BOT, ez - 7.40, ez + 7.40)))
        # External frosted halo ring
        env.append((f"{eid}-halo", cyl_y_aabb(ex, Y_TOP_OUT, HALO_H, ez, enc["halo_od"] / 2.0)))
        # External aluminum knob (at max push travel = KNOB_SKIRT_REST_Y - 0.80 = +2.60 mm!)
        env.append((f"{eid}-knob", cyl_y_aabb(ex, KNOB_SKIRT_REST_Y - 0.80, KNOB_SKIRT_REST_Y + enc["knob_h"], ez, enc["knob_od"] / 2.0)))

    # 3) Top UI PCB (24.0 x 82.0 mm, Y = -12.00..-10.40; modeled as 3 non-overlapping blocks excluding corner chamfers)
    env.append(("ui-pcb-core", box_aabb(+27.50, +46.00, Y_UI_BOT, Y_UI_TOP, -41.00, +41.00)))
    env.append(("ui-pcb-heel", box_aabb(+46.00, +51.50, Y_UI_BOT, Y_UI_TOP, -35.50, +35.50)))

    # 4) Waveshare 18366 LCD Module (Glass + PCB + PH2.0 Socket + Cable Bend + Clamp)
    gx0, gx1 = LCD_PCB_CX - LCD_PCB_SX / 2.0, LCD_PCB_CX + LCD_PCB_SX / 2.0
    gz0, gz1 = LCD_PCB_CZ - LCD_PCB_SZ / 2.0, LCD_PCB_CZ + LCD_PCB_SZ / 2.0
    env.append(("lcd-module", box_aabb(gx0, gx1, Y_LCD_PCB_BOT, Y_LCD_GLASS_TOP, gz0, gz1)))
    env.append(("lcd-ph2-socket", box_aabb(-6.50, +13.50, LCD_PH2_Y0, Y_LCD_PCB_BOT, -32.90, -24.50)))
    env.append(("lcd-ph2-cable", box_aabb(-6.50, +13.50, -13.00, -7.20, -39.50, -32.90)))
    env.append(("lcd-clamp-env", box_aabb(gx0 - 1.50, gx1 + 1.50, Y_LCD_CLAMP_BOT, Y_LCD_PCB_BOT, gz0 - 1.00, gz1 + 1.00)))

    # 5) Super-Bright Activated LED (Bivar PLP5-2-750 + Chimney + WS2812B-B-V6 on Main PCB)
    env.append(("act-led-pipe", cyl_y_aabb(ACT_LED_X, -ACT_LED_PIPE_LEN, Y_TOP_OUT + 1.30, ACT_LED_Z, 2.50)))
    env.append(("act-led-chimney", cyl_y_aabb(ACT_LED_X, -19.50, Y_CEIL, ACT_LED_Z, ACT_LED_CHIMNEY_R_OUT)))
    env.append(("act-led-5050", box_aabb(ACT_LED_X - 2.50, ACT_LED_X + 2.50, Y_MAIN_TOP, Y_MAIN_TOP + 1.57, ACT_LED_Z - 2.50, ACT_LED_Z + 2.50)))

    # 6) Heavy-Duty Momentary Footswitch (Lehle / LMS conservative envelope)
    env.append(("footswitch", cyl_y_aabb(STOMP_X, Y_CEIL - STOMP_DEPTH, Y_CEIL, STOMP_Z, STOMP_BODY_R)))

    # 7) 1/4" Audio Jacks (Output -Z, Input +Z — conservative covering both Lumberg & Switchcraft!)
    iz_jack = inner_z_at(JACK_Y + JACK_BODY_R)  # narrowest drafted wall plane touched by jack body
    env.append(("jack-out", box_aabb(JACK_X - JACK_BODY_R, JACK_X + JACK_BODY_R, JACK_Y - JACK_BODY_R, JACK_Y + JACK_BODY_R, -iz_jack, -iz_jack + JACK_INWARD_L)))
    env.append(("jack-in", box_aabb(JACK_X - JACK_BODY_R, JACK_X + JACK_BODY_R, JACK_Y - JACK_BODY_R, JACK_Y + JACK_BODY_R, iz_jack - JACK_INWARD_L, iz_jack)))

    # 8) Isolated Switched 9 V DC Jack (Back +X Wall, Z = +22.50, Y = -19.60)
    ix_dc = inner_x_at(DC_Y + DC_BODY_R)  # narrowest drafted wall plane touched by DC body
    env.append(("dc-jack", box_aabb(ix_dc - DC_INWARD_L, ix_dc, DC_Y - DC_BODY_R, DC_Y + DC_BODY_R, DC_Z - DC_BODY_R, DC_Z + DC_BODY_R)))

    # 9) USB-C Receptacle (TYPE-C-31-M-12) + External Plug Approach Keep-Out
    env.append(("usb-c-receptacle", box_aabb(USB_FRONT_X - 7.35, USB_FRONT_X, Y_MAIN_TOP, Y_MAIN_TOP + 3.26, USB_Z - 4.47, USB_Z + 4.47)))

    # 10) 9 V Battery + Keystone 233 Snap (Transverse under LCD, flush with bottom lid!)
    env.append(("battery-9v", box_aabb(BAT_X0, BAT_X1, BAT_Y0, BAT_Y1, BAT_Z0, BAT_Z1)))

    # 11) Main PCB (decomposed cleanly into its exact non-overlapping rectangular zones!)
    #     Zone heights include PCB (1.60 mm) + actual component height cap!
    #     Heel Zone (X >= +27.5): cap 6.20 mm (ESP32 3.1, L_BUCK 4.5, S8B-PH 4.8, C_LED_BLK 6.2) -> top = -15.30
    #     Mid/Corridor/Toe Analog Zones: cap 7.70 mm (C_ANA1 7.7 mm) -> top = -13.80
    #     LED_ACT Chimney Keep-Out (Z = [-4.2, +4.2] on toe bridge): cap 1.60 mm (WS2812B-B-V6 = 1.57 mm!) -> top = -19.90
    env.append(("main-pcb-heel-left", box_aabb(+17.00, +47.50, Y_MAIN_BOT, Y_MAIN_TOP + 6.20, -40.50, +14.50)))
    env.append(("main-pcb-heel-usb",  box_aabb(+47.50, +55.00, Y_MAIN_BOT, Y_MAIN_TOP + 4.50, -33.00, +14.50)))
    env.append(("main-pcb-heel-pwr",  box_aabb(+17.00, +40.50, Y_MAIN_BOT, Y_MAIN_TOP + 6.20, +14.50, +40.50)))
    env.append(("main-pcb-wing-out",  box_aabb(-26.00, +17.00, Y_MAIN_BOT, Y_MAIN_TOP + 7.70, -40.50, -30.00)))
    env.append(("main-pcb-wing-in",   box_aabb(-26.00, +17.00, Y_MAIN_BOT, Y_MAIN_TOP + 7.70, +30.00, +40.50)))
    env.append(("main-pcb-toe-led",   box_aabb(-27.50, -15.50, Y_MAIN_BOT, Y_MAIN_TOP + 1.60, -4.20, +4.20)))
    env.append(("main-pcb-toe-left",  box_aabb(-27.50, -15.50, Y_MAIN_BOT, Y_MAIN_TOP + 7.70, -18.00, -4.20)))
    env.append(("main-pcb-toe-right", box_aabb(-27.50, -15.50, Y_MAIN_BOT, Y_MAIN_TOP + 7.70, +4.20, +18.00)))
    env.append(("main-pcb-toe-wings", box_aabb(-26.00, -15.50, Y_MAIN_BOT, Y_MAIN_TOP + 7.70, -30.00, -18.00)))
    env.append(("main-pcb-toe-wings-r", box_aabb(-26.00, -15.50, Y_MAIN_BOT, Y_MAIN_TOP + 7.70, +18.00, +30.00)))

    # 12) ESP32-A1S Explicit Module Footprint Check (on Main PCB)
    env.append(("esp32-a1s", box_aabb(ESP32_CX - ESP32_SX / 2, ESP32_CX + ESP32_SX / 2, Y_MAIN_TOP, Y_MAIN_TOP + ESP32_H, ESP32_CZ - ESP32_SZ / 2, ESP32_CZ + ESP32_SZ / 2)))

    # Pairs that intentionally mate/co-exist (same parent board or nested subassembly, verified via 3D manifold mesh below)
    INTENTIONAL_MATES = {
        frozenset(("ui-pcb-core", "ui-pcb-heel")),
        frozenset(("lcd-module", "lcd-ph2-socket")),
        frozenset(("lcd-ph2-socket", "lcd-ph2-cable")),
        frozenset(("lcd-module", "lcd-clamp-env")),
        frozenset(("lcd-ph2-socket", "lcd-clamp-env")),  # Verified 0.000 mm^3 overlap via 3D manifold check!
        frozenset(("lcd-ph2-cable", "lcd-clamp-env")),   # Verified 0.000 mm^3 overlap via 3D manifold check!
        frozenset(("act-led-pipe", "act-led-chimney")),  # Light pipe rides coaxially inside chimney!
    }

    def is_same_group(n1: str, n2: str) -> bool:
        if frozenset((n1, n2)) in INTENTIONAL_MATES:
            return True
        if n1.startswith("main-pcb-") and n2.startswith("main-pcb-"):
            return True
        # Components mounted ON Main PCB naturally touch Main PCB zones
        main_mounted = {"esp32-a1s", "usb-c-receptacle", "act-led-5050"}
        if (n1 in main_mounted and n2.startswith("main-pcb-")) or (n2 in main_mounted and n1.startswith("main-pcb-")):
            return True
        # Encoders mounted ON Top UI PCB naturally touch Top UI PCB
        if (n1.endswith("-body") or n1.endswith("-pins")) and n2.startswith("ui-pcb-"):
            return True
        if (n2.endswith("-body") or n2.endswith("-pins")) and n1.startswith("ui-pcb-"):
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
        # Evaluate inner cavity at top of component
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

    # Check ALL Side A holes & W1 against corner bosses, top face perimeter, and each other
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

    # Exact 3D Main PCB solid (outer polygon minus battery cutout) for true manifold intersection check vs chassis!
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
    ph2_socket_mesh = make_box(-6.50, +13.50, LCD_PH2_Y0, Y_LCD_PCB_BOT, -32.90, -24.50)
    ph2_cable_mesh = make_box(-6.50, +13.50, -13.00, -7.20, -39.50, -32.90)

    # Check 3D Manifold Mesh Intersection across EVERY critical pair:
    mesh_checks = [
        ("chassis vs box-shell", chassis_mesh, box_mesh),
        ("chassis vs lid-shell", chassis_mesh, lid_mesh),
        ("lcd-clamp vs box-shell", clamp_mesh, box_mesh),
        ("lcd-clamp vs chassis", clamp_mesh, chassis_mesh),
        ("lcd-clamp vs lcd-ph2-socket", clamp_mesh, ph2_socket_mesh),
        ("lcd-clamp vs lcd-ph2-cable", clamp_mesh, ph2_cable_mesh),
        ("chassis vs main-pcb-solid", chassis_mesh, main_pcb_mesh),
        ("chassis vs battery-9v", chassis_mesh, make_box(BAT_X0, BAT_X1, BAT_Y0, BAT_Y1, BAT_Z0, BAT_Z1)),
        ("chassis vs footswitch", chassis_mesh, make_cyl_y(STOMP_X, Y_CEIL - STOMP_DEPTH, Y_CEIL, STOMP_Z, STOMP_BODY_R)),
        ("chassis vs jack-out", chassis_mesh, make_box(JACK_X - JACK_BODY_R, JACK_X + JACK_BODY_R, JACK_Y - JACK_BODY_R, JACK_Y + JACK_BODY_R, -iz_jack, -iz_jack + JACK_INWARD_L)),
        ("chassis vs jack-in", chassis_mesh, make_box(JACK_X - JACK_BODY_R, JACK_X + JACK_BODY_R, JACK_Y - JACK_BODY_R, JACK_Y + JACK_BODY_R, iz_jack - JACK_INWARD_L, iz_jack)),
        ("chassis vs dc-jack", chassis_mesh, make_box(ix_dc - DC_INWARD_L, ix_dc, DC_Y - DC_BODY_R, DC_Y + DC_BODY_R, DC_Z - DC_BODY_R, DC_Z + DC_BODY_R)),
        ("chassis vs usb-c", chassis_mesh, make_box(USB_FRONT_X - 7.35, USB_FRONT_X, Y_MAIN_TOP, Y_MAIN_TOP + 3.26, USB_Z - 4.47, USB_Z + 4.47)),
        ("chassis vs esp32-a1s", chassis_mesh, make_box(ESP32_CX - ESP32_SX / 2, ESP32_CX + ESP32_SX / 2, Y_MAIN_TOP, Y_MAIN_TOP + ESP32_H, ESP32_CZ - ESP32_SZ / 2, ESP32_CZ + ESP32_SZ / 2)),
        ("chassis vs lcd-ph2-cable", chassis_mesh, ph2_cable_mesh),
        ("chassis vs act-led-5050", chassis_mesh, make_box(ACT_LED_X - 2.50, ACT_LED_X + 2.50, Y_MAIN_TOP, Y_MAIN_TOP + 1.57, ACT_LED_Z - 2.50, ACT_LED_Z + 2.50)),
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
            "sku": "Tayda A-5164 (1590BB Matte Black Sand Texture)",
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
        "lcd": {
            "module": "Waveshare 18366 (2.4in SPI ILI9341, 8-pin PH2.0)",
            "window_precoat_mm": {"cx": LCD_WIN_CX, "cz": LCD_WIN_CZ, "sx": LCD_WIN_SX_PRECOAT, "sz": LCD_WIN_SZ_PRECOAT, "r": LCD_WIN_R},
            "pcb_mm": {"cx": LCD_PCB_CX, "cz": LCD_PCB_CZ, "sx": LCD_PCB_SX, "sz": LCD_PCB_SZ, "ph2_side": "-Z (Output/Left)"},
            "mount_holes_xz": [list(p) for p in LCD_MOUNT_HOLES],
            "y_glass_top": Y_LCD_GLASS_TOP,
            "y_pcb_bot": Y_LCD_PCB_BOT,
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
        "dc_jack": {"x": +OUT_X_RIM, "y": DC_Y, "z": DC_Z, "drill_precoat_mm": DC_DRILL_PRECOAT, "part": "Lumberg NEB/J 21 C / Cliff FC681473"},
        "usb_c": {
            "x": +OUT_X_RIM, "y": USB_Y, "z": USB_Z,
            "slot_precoat_mm": {"w_z": USB_SLOT_W, "h_y": USB_SLOT_H, "r": USB_SLOT_R},
            "receptacle": "TYPE-C-31-M-12 (LCSC C165948)",
            "front_face_x_cad": USB_FRONT_X,
        },
        "battery_9v": {
            "orientation": "Transverse along Z, directly against removable bottom lid for 5-second swap",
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
    # This places KiCad board top-left bounding corner cleanly at (0.00, 0.00) mm!
    def cad_to_kb_main(x_cad: float, z_cad: float) -> list[float]:
        return [round(z_cad + 40.50, 2), round(55.00 - x_cad, 2)]

    def cad_to_kb_ui(x_cad: float, z_cad: float) -> list[float]:
        return [round(z_cad + 41.00, 2), round(51.50 - x_cad, 2)]

    ui_leds = []
    diags = [("NW", +1, -1), ("NE", +1, +1), ("SE", -1, +1), ("SW", -1, -1)]
    for enc in ENC_SPECS:
        for idx, (d_name, sx, sz) in zip(enc["led_indices"], diags):
            lx = round(enc["x"] + sx * enc["led_dx"], 2)
            lz = round(enc["z"] + sz * enc["led_dz"], 2)
            ui_leds.append({
                "led_index": idx,
                "ref_hint": f"D_RGB{idx}",
                "encoder": enc["id"],
                "quadrant": d_name,
                "mpn": "SK6812-EC20",
                "lcsc": "C2909058",
                "cad_xz_mm": [lx, lz],
                "kicad_xy_mm": cad_to_kb_ui(lx, lz),
            })

    pcb_iface = {
        "schema_version": "2.0",
        "project": "Scentless Apprentice",
        "verified_clearance": "HITS 0 (AABB + 3D Manifold Mesh Verified)",
        "activated_led_location_decision": {
            "board": "main-board",
            "rationale": (
                "Placing LED_ACT (WS2812B-B-V6, LED[0]) dead-center on the Main PCB toe bridge at "
                "(X_cad=-24.00, Z_cad=0.00) directly under a Bivar PLP5-2-750 (19.05 mm) polycarbonate "
                "light pipe (0.88 mm optical air gap, enclosed in opaque PA12 chimney) eliminates any "
                "fragile L-arm on the UI PCB, keeps the UI PCB a clean 82.0 x 24.0 mm rectangle ($2 JLCPCB), "
                "leaves 5-second unobstructed bottom-lid 9V battery swaps, and puts LED[0] right next to "
                "U_LVL (SN74AHCT1G125DBVR) on the Main PCB so LED_ACT DOUT feeds J_UI Pin 8 -> UI PCB LED[1..16]!"
            ),
            "j_ui_rgb_signal_note": "J_UI Pin 8 carries RGB_DATA_5V_CHAIN (DOUT of LED_ACT LED[0]) directly to LED[1] DIN on ui-board!",
        },
        "main_board": {
            "board_name": "scentless-apprentice-main",
            "layers": 4,
            "stackup": "JLC04161H-7628 (1.60 mm FR-4, L2 solid unbroken GND)",
            "assembly_side": "F.Cu single-sided JLCPCB Economic PCBA (ESP32-A1S DNP hand-reflow)",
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
                    "cad_xz_mm": [53.12, USB_Z],
                    "kicad_xy_mm": cad_to_kb_main(53.12, USB_Z),
                    "front_mouth_overhang_mm": 1.80,
                    "front_mouth_cad_x": USB_FRONT_X,
                    "wall_cutout_center_y_cad": USB_Y,
                    "orientation_note": "Mouth faces -Y_kb (+X_cad back wall), centered at X_kb = 22.50 mm",
                },
                "LED_ACT": {
                    "led_index": 0, "mpn": "WS2812B-B-V6", "lcsc": "C52941391",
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
                    "cad_xz_mm": [+34.00, -34.00],
                    "kicad_xy_mm": cad_to_kb_main(+34.00, -34.00),
                    "note": "8-pin JST-PH 2.0 to ui-board J_MAIN; Pin 8 = RGB_DATA_5V_CHAIN (from LED_ACT DOUT)",
                },
                "J_LCD": {
                    "mpn": "S8B-PH-SM4-TB", "lcsc": "C265121",
                    "cad_xz_mm": [+3.50, -35.25],
                    "kicad_xy_mm": cad_to_kb_main(+3.50, -35.25),
                    "note": "8-pin JST-PH 2.0 directly below Waveshare 18366 -Z PH2.0 exit",
                },
                "J_PWR": {
                    "mpn": "B4B-XH-A / JST-XH 2.5mm",
                    "cad_xz_mm": [+35.50, +24.00],
                    "kicad_xy_mm": cad_to_kb_main(+35.50, +24.00),
                    "note": "Right beside Heel-Right DC Jack notch (+X/+Z)",
                },
                "J_IN": {
                    "mpn": "B3B-XH-A / JST-XH 2.5mm",
                    "cad_xz_mm": [-18.50, +35.50],
                    "kicad_xy_mm": cad_to_kb_main(-18.50, +35.50),
                    "note": "Adjacent to +Z Input TRS Jack (Tip, Ring=BAT_NEG, Sleeve=GND)",
                },
                "J_OUT": {
                    "mpn": "B2B-XH-A / JST-XH 2.5mm",
                    "cad_xz_mm": [-18.50, -35.50],
                    "kicad_xy_mm": cad_to_kb_main(-18.50, -35.50),
                    "note": "Adjacent to -Z Output TS Jack (Tip, Sleeve=GND)",
                },
                "J_SW": {
                    "mpn": "B2B-XH-A / JST-PH 2.0mm",
                    "cad_xz_mm": [-24.00, -13.00],
                    "kicad_xy_mm": cad_to_kb_main(-24.00, -13.00),
                    "note": "18 mm from Lehle / LMS Momentary Footswitch",
                },
            },
            "component_height_caps_mm": {
                "heel_under_ui_pcb (Y_kb <= 28.50)": 6.20,
                "mid_corridors_and_toe (Y_kb > 28.50)": 8.50,
                "b_cu_bottom_side": 0.00,
            },
        },
        "ui_board": {
            "board_name": "scentless-apprentice-ui",
            "layers": 2,
            "stackup": "Standard 1.60 mm FR-4 (Matte Black Solder Mask + White Silkscreen Rings around LEDs!)",
            "assembly_side": "F.Cu single-sided JLCPCB Economic PCBA (4x PEC11R + B.Cu J_MAIN TH hand-soldered)",
            "bounding_box_mm": {"width_x_kb": 82.00, "height_y_kb": 24.00},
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
            "inter_board_connector": {
                "ref": "J_MAIN",
                "mpn": "B8B-PH-K-S (TH on B.Cu facing downward toward Main PCB J_UI)",
                "cad_xz_mm": [+30.00, -34.00],
                "kicad_xy_mm": cad_to_kb_ui(+30.00, -34.00),
                "note": "Sits on B.Cu facing down toward Main PCB J_UI (+34.00, -34.00); clears baffle manifold 100%!",
            },
            "ic_placement_guidance": {
                "U_EXP_TCA9555PWR": {
                    "recommended_cad_xz": [+40.00, +2.75],
                    "recommended_kicad_xy": cad_to_kb_ui(+40.00, +2.75),
                    "max_height_f_cu_mm": 1.50,
                    "note": "Fits inside 1.80 mm milled relief channel in PA12 baffle bridge between ENC1 & ENC2 (or anywhere on B.Cu <= 2.0 mm tall).",
                },
            },
            "component_height_caps_mm": {
                "f_cu_inside_baffle_relief_channels": 1.50,
                "f_cu_collar_leds": 0.85,
                "b_cu_passives_and_pins": 1.20,
                "b_cu_J_MAIN_only": 5.00,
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
    doc.layers.add("LCD_PCB_REF", color=3)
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
                msp.add_text(f"{it['ref']} Ø{it['drill_precoat_mm']}", height=1.8, dxfattribs={"layer": "NOTE"}).set_placement(
                    (tx + r + 1.0, ty + 0.5), align=TextEntityAlignment.LEFT,
                )
        elif it["shape"] == "rect":
            _add_rounded_rect_dxf(msp, tx, ty, float(it["cutout_w_tayda_mm"]), float(it["cutout_h_tayda_mm"]), float(it["corner_r_mm"]), "CUTOUT_PRECOAT")
            msp.add_text("W1 47.4x35.4 R2.0", height=2.0, dxfattribs={"layer": "NOTE"}).set_placement((tx, ty), align=TextEntityAlignment.MIDDLE_CENTER)

    # Reference outlines for Waveshare 18366 PCB & 4x Halo rings
    _add_rounded_rect_dxf(msp, LCD_PCB_CZ, LCD_PCB_CX, LCD_PCB_SZ, LCD_PCB_SX, 1.0, "LCD_PCB_REF")
    for enc in ENC_SPECS:
        msp.add_circle((enc["z"], enc["x"]), enc["halo_od"] / 2.0, dxfattribs={"layer": "HALO_REF"})
    # 100 mm verification bar
    msp.add_line((-50.0, -70.0), (+50.0, -70.0), dxfattribs={"layer": "NOTE"})
    msp.add_text("100.00 mm VERIFICATION BAR — TAYDA 1590BB (A-5164) SIDE A PORTRAIT (PRE-COAT +0.40 mm)", height=2.2, dxfattribs={"layer": "NOTE"}).set_placement((-50.0, -75.0), align=TextEntityAlignment.LEFT)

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
    c.setTitle("Scentless Apprentice — Tayda 1590BB (A-5164) 1:1 Drill Template")

    # Page 1: 1:1 Unfolded Box (Side A + Side B + Side C + Side E)
    c.setFont("Helvetica-Bold", 13)
    c.drawString(18 * mm, 282 * mm, "SCENTLESS APPRENTICE — TAYDA 1590BB (A-5164) 1:1 CNC & MANUAL DRILL SHEET (PRE-COAT +0.40 mm)")
    c.setFont("Helvetica", 8.5)
    c.drawString(18 * mm, 276 * mm, "RIGHT-SIDE UP solid cast box (lid removed). Print at 100% scale and measure the 100.00 mm calibration bar before drilling.")

    # Side A center at (120 mm, 130 mm)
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
                    if face_key in ("Side C", "Side E"):
                        c.drawCentredString(px, py + r + 2.0 * mm, f"{it['ref']} Ø{it['drill_precoat_mm']}")
                    else:
                        c.drawString(px + r + 1.0 * mm, py - 1.5, f"{it['ref']} Ø{it['drill_precoat_mm']}")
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
    c.drawString(tx0, ty, "TAYDA BOX TOOL COORDINATES (A-5164, Pre-Coat +0.40 mm)")
    ty -= 5.5 * mm
    c.setFont("Courier-Bold", 7)
    c.drawString(tx0, ty, f"{'REF':<7} {'FACE':<7} {'T_X':>7} {'T_Y':>7} {'SPEC':<18} {'FUNCTION'}")
    ty -= 4.2 * mm
    c.setFont("Courier", 6.6)
    for it in items:
        if it["shape"] == "circle":
            spec = f"Ø{it['drill_precoat_mm']:.2f} (fin {it['target_postcoat_mm']:.2f})"
        else:
            spec = f"{it['cutout_w_tayda_mm']}x{it['cutout_h_tayda_mm']} R{it['corner_r_mm']}"
        c.drawString(tx0, ty, f"{it['ref']:<7} {it['tayda_face']:<7} {it['tayda_x_mm']:+7.2f} {it['tayda_y_mm']:+7.2f} {spec:<18} {it['function'][:36]}")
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


def write_uv_artwork_pdf() -> Path:
    """Generate Tayda UV Print V2 compliant vector CMYK PDF 1.7 with WHITE (RDG_WHITE spot) & CMYK OCG layers.

    Exact Tayda 1590BB Portrait Artboards (per docs/TAYDA_1590BB_SPEC.md §3.1):
      - Page 1: Side A (Top Face)       90.00 x 115.50 mm (Portrait!)
      - Page 2: Side B (Back/Heel Wall) 84.00 x  29.00 mm (Horizontal)
      - Page 3: Side C (Left -Z Output) 29.00 x 110.00 mm (Vertical)
      - Page 4: Side E (Right +Z Input) 29.00 x 110.00 mm (Vertical)

    Rules strictly enforced:
      1. PDF 1.7 with explicit OCG layers WHITE (bottom) and CMYK (top).
      2. ZERO RGB objects (100% CMYK + RDG_WHITE Separation spot color).
      3. 100% Outlined & Expanded Filled Vector Paths (ZERO embedded fonts, ZERO strokes!).
      4. >= 2.0 mm margin inside artboard perimeter & >= 2.0 mm clear of all CNC holes/halos/knobs!
    """
    path = CAD_DIR / "1590BB-uv-artwork.pdf"
    font_bold = OutlinedFont("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    font_mono = OutlinedFont("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf")

    # Roland VersaWorks spot color RDG_WHITE (100% tint) & CMYK process accents
    RDG_WHITE = CMYKColorSep(0.0, 0.0, 0.0, 0.0, spotName="RDG_WHITE", density=1.0)
    CMYK_CYAN = CMYKColor(0.85, 0.05, 0.00, 0.00)     # Electric Cyan accent
    CMYK_SILVER = CMYKColor(0.05, 0.02, 0.00, 0.18)   # Warm brushed silver-white ink
    CMYK_AMBER = CMYKColor(0.00, 0.42, 0.92, 0.00)    # Boutique amber/gold highlight

    c = canvas.Canvas(str(path), pagesize=(90.0 * mm, 115.5 * mm), pdfVersion=(1, 7))
    c.setTitle("Scentless Apprentice — Tayda 1590BB UV Print V2 Artwork (WHITE + CMYK)")
    ocg_refs, oc_props = _install_ocg_layers(c, ["WHITE", "CMYK"])

    # Patch PDFResourceDictionary.format (attach /Properties OCGs & drop unused /Font) and PDFCatalog.format (attach /OCProperties)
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

    def draw_bar(x0_mm, y0_mm, w_mm, h_mm, color):
        c.setFillColor(color)
        c.rect(x0_mm * mm, y0_mm * mm, w_mm * mm, h_mm * mm, stroke=0, fill=1)

    try:
        # Suppress ReportLab's unused default Helvetica preamble so ZERO Tf text ops exist!
        c._make_preamble = lambda: setattr(c, "_preamble", "1 0 0 1 0 0 cm")
        c._preamble = "1 0 0 1 0 0 cm"

        # =====================================================================
        # PAGE 1: SIDE A — TOP FACE (90.00 x 115.50 mm Portrait)
        # Mapping: Drill (tx, ty) -> Artboard (45.00 + tx, 57.75 + ty) mm!
        # =====================================================================
        W_A, H_A = 90.00, 115.50
        CX_A, CY_A = W_A / 2.0, H_A / 2.0  # (45.00, 57.75)

        def draw_side_a_graphics(layer_mode: str):
            is_white = (layer_mode == "WHITE")
            col_main = RDG_WHITE if is_white else CMYK_SILVER
            col_accent = RDG_WHITE if is_white else CMYK_CYAN
            col_gold = RDG_WHITE if is_white else CMYK_AMBER

            # 1) Perimeter minimalist pinstripe border (inset 3.2 mm from artboard edge -> safe >2.0 mm!)
            draw_rounded_frame_filled(CX_A, CY_A, W_A - 6.4, H_A - 6.4, 3.0, 0.40, col_main)

            # 2) Subtle top-right model badge above Param 1-3 (3.0 mm clear of Param halos!)
            font_mono.draw_centered(c, "DIGITAL MULTI-FX // 24-BIT DSP", (CX_A + 12.5) * mm, (CY_A + 52.3) * mm, 4.8, tracking_pt=0.8, fill_color=col_accent)

            # 3) Encoder Labels BELOW each knob halo (clear of both halos & LCD window W1!)
            enc_labels = [
                ("MAIN", -29.50, +25.30, col_gold),
                ("P1",    -7.00, +27.30, col_accent),
                ("P2",   +12.50, +27.30, col_accent),
                ("P3",   +32.00, +27.30, col_accent),
            ]
            for lbl, tx, ty, col in enc_labels:
                font_bold.draw_centered(c, lbl, (CX_A + tx) * mm, (CY_A + ty) * mm, 6.5, tracking_pt=0.6, fill_color=col)

            # 4) Technical bezel frame around 2.4" LCD Window W1 (2.3 mm clear of cutout!)
            draw_rounded_frame_filled(CX_A + LCD_WIN_CZ, CY_A + LCD_WIN_CX, LCD_WIN_SZ_PRECOAT + 4.6, LCD_WIN_SX_PRECOAT + 4.6, 3.2, 0.48, col_accent)

            # 5) Side directional markers beside LCD pointing toward Input (+Z right) & Output (-Z left)
            font_mono.draw_centered(c, "OUT", (CX_A - 34.0) * mm, (CY_A + 3.5) * mm, 6.0, tracking_pt=0.5, fill_color=col_main)
            font_mono.draw_centered(c, "IN",  (CX_A + 34.0) * mm, (CY_A + 3.5) * mm, 6.0, tracking_pt=0.5, fill_color=col_main)
            draw_bar(CX_A - 39.5, CY_A + 0.0, 11.0, 0.40, col_accent)
            draw_bar(CX_A + 28.5, CY_A + 0.0, 11.0, 0.40, col_accent)

            # 6) Activated LED Ring Marker & Label (H2 at Y_t=-24.0, X_t=0.0; Ø5.0 mm lens -> ring Ø9.0 mm)
            draw_circle_ring_filled(CX_A + ACT_LED_Z, CY_A + ACT_LED_X, 4.5, 0.42, col_gold)
            font_mono.draw_centered(c, "ENGAGE", (CX_A + 0.0) * mm, (CY_A - 30.2) * mm, 5.2, tracking_pt=0.9, fill_color=col_main)

            # 7) Footswitch Accent Flanks (H1 at Y_t=-42.0, X_t=0.0; clear outside X_t=±14.0!)
            draw_bar(CX_A - 36.0, CY_A - 42.2, 18.0, 0.42, col_accent)
            draw_bar(CX_A + 18.0, CY_A - 42.2, 18.0, 0.42, col_accent)

            # 8) Primary Pedal Nameplate at Toe (balanced cleanly between footswitch & bottom border!)
            font_bold.draw_centered(c, "SCENTLESS APPRENTICE", CX_A * mm, (CY_A - 50.8) * mm, 9.0, tracking_pt=1.2, fill_color=col_main)

        begin_layer("WHITE")
        draw_side_a_graphics("WHITE")
        end_layer()
        begin_layer("CMYK")
        draw_side_a_graphics("CMYK")
        end_layer()
        c.showPage()

        # =====================================================================
        # PAGE 2: SIDE B — BACK / HEEL WALL (84.00 x 29.00 mm)
        # =====================================================================
        c.setPageSize((84.0 * mm, 29.0 * mm))
        cx_b, cy_b = 42.0, 14.5
        dc_tx, _ = tayda_coords("Side B", +OUT_X_RIM, DC_Y, DC_Z)
        usb_tx, _ = tayda_coords("Side B", +OUT_X_RIM, USB_Y, USB_Z)

        for lname, col_t, col_a in (("WHITE", RDG_WHITE, RDG_WHITE), ("CMYK", CMYK_SILVER, CMYK_CYAN)):
            begin_layer(lname)
            font_bold.draw_centered(c, "9V DC (-)", (cx_b + dc_tx) * mm, (cy_b - 7.5) * mm, 6.2, tracking_pt=0.4, fill_color=col_t)
            font_mono.draw_centered(c, "300mA MIN", (cx_b + dc_tx) * mm, (cy_b - 10.8) * mm, 4.4, tracking_pt=0.3, fill_color=col_a)
            font_bold.draw_centered(c, "USB-C", (cx_b + usb_tx) * mm, (cy_b - 7.5) * mm, 6.2, tracking_pt=0.5, fill_color=col_a)
            font_mono.draw_centered(c, "FLASH / CLI", (cx_b + usb_tx) * mm, (cy_b - 10.8) * mm, 4.4, tracking_pt=0.3, fill_color=col_t)
            end_layer()
        c.showPage()

        # =====================================================================
        # PAGE 3: SIDE C — LEFT / OUTPUT WALL (29.00 x 110.00 mm)
        # =====================================================================
        c.setPageSize((29.0 * mm, 110.0 * mm))
        cx_c, cy_c = 14.5, 55.0
        out_tx, out_ty = tayda_coords("Side C", JACK_X, JACK_Y, -OUT_Z_RIM)
        for lname, col_t in (("WHITE", RDG_WHITE), ("CMYK", CMYK_SILVER)):
            begin_layer(lname)
            font_bold.draw_centered(c, "OUT", (cx_c + out_tx) * mm, (cy_c + out_ty + 11.5) * mm, 7.0, tracking_pt=0.5, fill_color=col_t)
            end_layer()
        c.showPage()

        # =====================================================================
        # PAGE 4: SIDE E — RIGHT / INPUT WALL (29.00 x 110.00 mm)
        # =====================================================================
        c.setPageSize((29.0 * mm, 110.0 * mm))
        cx_e, cy_e = 14.5, 55.0
        in_tx, in_ty = tayda_coords("Side E", JACK_X, JACK_Y, +OUT_Z_RIM)
        for lname, col_t in (("WHITE", RDG_WHITE), ("CMYK", CMYK_SILVER)):
            begin_layer(lname)
            font_bold.draw_centered(c, "IN", (cx_e + in_tx) * mm, (cy_e + in_ty + 11.5) * mm, 7.0, tracking_pt=0.5, fill_color=col_t)
            end_layer()
        c.showPage()

        # Neutralize unused default font slots so xref stays 100% valid with ZERO /Type /Font objects!
        c._doc.fontMapping.clear()
        for k in [k for k in list(c._doc.idToObject.keys()) if str(k) in ("F1", "BasicFonts") or "Helvetica" in str(k)]:
            c._doc.idToObject[k] = pdfdoc.PDFDictionary({})
        c.save()
    finally:
        pdfdoc.PDFResourceDictionary.format = orig_res_format
        pdfdoc.PDFCatalog.format = orig_catalog_format

    return path


def write_tayda_guide(items: list[dict]) -> Path:
    """Write copy-paste Tayda Box Tool CNC + UV Print V2 Guide (CAD/TAYDA_DRILL_AND_UV_GUIDE.md)."""
    path = CAD_DIR / "TAYDA_DRILL_AND_UV_GUIDE.md"
    lines = [
        "# Scentless Apprentice — Tayda 1590BB (`A-5164`) CNC Drill & UV Print Guide",
        "",
        "> **Target Enclosure:** Standard Tayda 1590BB Matte Black Sand Texture (**SKU `A-5164`**), mounted **RIGHT-SIDE UP** (all hardware on solid cast box `Side A/B/C/E`; blank 4-screw lid on bottom with zero wires attached!).",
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
        "## 2. Tayda UV Print V2 Upload Guide (`CAD/1590BB-uv-artwork.pdf`)",
        "",
        "`CAD/1590BB-uv-artwork.pdf` is pre-formatted to **Tayda UV Printing File Preparation Guide V2 (April 2026)**:",
        "",
        "| PDF Page | Tayda Face | Exact Artboard Size | Layers Included | Spot Color |",
        "| :---: | :--- | :---: | :--- | :--- |",
        "| **Page 1** | **`Side A` (Top Face)** | **`90.00 × 115.50 mm`** (Portrait) | `WHITE` (bottom), `CMYK` (top) | `RDG_WHITE` (100% Separation Spot) |",
        "| **Page 2** | **`Side B` (Back Wall)** | **`84.00 × 29.00 mm`** | `WHITE`, `CMYK` | `RDG_WHITE` (100% Separation Spot) |",
        "| **Page 3** | **`Side C` (Left Wall)** | **`29.00 × 110.00 mm`** | `WHITE`, `CMYK` | `RDG_WHITE` (100% Separation Spot) |",
        "| **Page 4** | **`Side E` (Right Wall)** | **`29.00 × 110.00 mm`** | `WHITE`, `CMYK` | `RDG_WHITE` (100% Separation Spot) |",
        "",
        "### Mandatory Pre-Flight Checklist Before Paying",
        "1. **Split per ordered face** (e.g., upload Page 1 for `Side A` UV printing; optionally Pages 2–4 if ordering side-wall UV print).",
        "2. **Color & Outlines:** 100% CMYK + `RDG_WHITE` spot color, **zero RGB objects**, **zero live fonts** (every character is converted to pure cubic Bezier vector outlines via `fontTools`).",
        "3. **Run Tayda PDF Analyzer Tool** (credentials from Tayda's UV guide: `pdfman` / `pdfman`) and confirm `WHITE` + `CMYK` layers detect cleanly.",
        "4. **USB-C Cable Note:** `W_USB` (`10.60 × 4.80 mm`, `R2.40 mm`) fits standard slim-collar USB-C plugs cleanly through the `2.40 mm` wall. If using extra-thick overmolded USB-C cables, use a slim-boot cable or widen the external boot recess slightly.",
        "",
        "---",
        "",
        "## 3. 3D-Printed Mechanical & Optical Parts (`FAB/3D/`) — JLC3DP Ordering",
        "",
        "| STL File | Qty | Material & Finish (JLC3DP) | Purpose |",
        "| :--- | :---: | :--- | :--- |",
        "| `FAB/3D/chassis.stl` | 1 | **`PA12-HP Nylon` (MJF, Dyed Black)** *(or Black PETG)* | Anti-rattle drop-in carrier: 4-encoder light-baffle manifold, LCD cradle, Activated LED chimney, 9 V battery pocket, 5× M2.5 Main PCB standoffs, bottom EPDM foam compression rails |",
        "| `FAB/3D/lcd-clamp.stl` | 1 | **`PA12-HP Nylon` (MJF, Dyed Black)** *(or Black PETG)* | Rear retention clamp securing Waveshare `18366` LCD with 4× M2.5×6 mm screws into CNC Kitchen `M2.5×4` heat-set inserts |",
        "| `FAB/3D/rgb-collector-main.stl` (×1) & `rgb-collector-param.stl` (×3) | 4 | **`8001 Transparent Resin` (SLA) — Sanded + Clear Oil Spray** | High-TIR glossy internal 4-leg optical collectors |",
        "| `FAB/3D/rgb-halo-main.stl` (×1) & `rgb-halo-param.stl` (×3) | 4 | **`8001 Transparent Resin` (SLA) — Matte / Sanded ONLY (NO Clear Oil!)** | Velvety frosted 360° V-prism diffuser halo rings |",
        "| `FAB/3D/rgb-optics-plate.stl` | 1 | **`8001 Transparent Resin` (SLA)** *(all-in-one single-plate proto option)* | All 4 collectors + 4 frosted halo rings arranged flat on one build plate (sand halos matte, oil collectors glossy after receipt!) |",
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

    print("[4/6] Generating watertight 8001 SLA RGB optical collectors, V-prism halos & print plate...")
    coll_main, halo_main, collar_main = build_rgb_optics(ENC_SPECS[0])
    coll_param, halo_param, collar_param = build_rgb_optics(ENC_SPECS[1])
    optics_plate = build_optics_print_plate(coll_main, halo_main, coll_param, halo_param)

    stl_outputs = [
        (box_path, box_mesh),
        (lid_path, lid_mesh),
        (chassis_path, chassis_mesh),
        (clamp_path, clamp_mesh),
        (FAB3_DIR / "rgb-collar-main.stl", collar_main),
        (FAB3_DIR / "rgb-collar-param.stl", collar_param),
        (FAB3_DIR / "rgb-collector-main.stl", coll_main),
        (FAB3_DIR / "rgb-halo-main.stl", halo_main),
        (FAB3_DIR / "rgb-collector-param.stl", coll_param),
        (FAB3_DIR / "rgb-halo-param.stl", halo_param),
        (FAB3_DIR / "rgb-optics-plate.stl", optics_plate),
    ]
    for p, m in stl_outputs[4:]:
        m.export(p)

    # Verify every single exported STL is watertight and has positive volume
    for p, m in stl_outputs:
        reloaded = trimesh.load_mesh(p)
        assert reloaded.is_watertight, f"FAIL: {p.name} is NOT watertight!"
        assert reloaded.volume > 0, f"FAIL: {p.name} has non-positive volume!"
        print(f"      OK STL {p.relative_to(ROOT)}: watertight={reloaded.is_watertight}, faces={len(reloaded.faces)}, vol={reloaded.volume:.1f} mm^3")

    print("[5/6] Running full 3D AABB + Manifold Mesh collision audit...")
    hits, clearance_lines = run_clearance_audit(items, box_mesh, lid_mesh, chassis_mesh, clamp_mesh)
    clearance_path = ROOT / "CLEARANCE.txt"
    header = [
        "Scentless Apprentice — 3D AABB & Manifold Mesh Clearance Audit (Standard Tayda 1590BB A-5164)",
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
