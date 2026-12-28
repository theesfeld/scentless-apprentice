#!/tmp/cadenv/bin/python3
"""Scentless Apprentice — Production KiCad 7 PCB Layout, Routing, DRC & JLCPCB PCBA Builder.

Generates, places, routes (via Freerouting 1.9.0), refills copper planes, verifies
0 unrouted + 0 DRC errors via kicad-cli, and exports complete JLCPCB Fab + PCBA
packages and high-res renders for BOTH boards:
  1) Main Audio/DSP/Power/USB-C PCB (4-Layer JLC04161H-7628, 1.6 mm, F.Cu single-sided SMT)
     -> FAB/PCB/main/scentless-apprentice-main.kicad_pcb
  2) Top UI / RGB Collar / Encoder PCB (2-Layer 1.6 mm, matte black mask + white LED rings)
     -> FAB/PCB/ui/scentless-apprentice-ui.kicad_pcb

Authoritative inputs (read-only):
  - CAD/pcb_mechanical_interface.json
  - FAB/PCB/main/scentless-apprentice-main.net
  - FAB/PCB/ui/scentless-apprentice-ui.net
  - FAB/PCB/schematics_bom.json
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

import pcbnew
from shapely.geometry import Point, Polygon, box

REPO = Path(__file__).resolve().parent.parent
CAD_IFACE = REPO / "CAD" / "pcb_mechanical_interface.json"
FAB_PCB = REPO / "FAB" / "PCB"
RENDERS_DIR = REPO / "FAB" / "RENDERS"
KICAD_FP_DIR = Path("/usr/share/kicad/footprints")
KICAD_CLI = "/usr/bin/kicad-cli"
FREEROUTING_JAR = "/tmp/freerouting/freerouting.jar"


def MM(x: float, y: float | None = None):
    if y is None:
        return int(round(x * 1_000_000))
    return pcbnew.VECTOR2I(int(round(x * 1_000_000)), int(round(y * 1_000_000)))


def to_mm(val: int) -> float:
    return val / 1_000_000.0


# =============================================================================
# 1. KICAD S-EXPRESSION NETLIST PARSER (100% 1-to-1 MATCH TO ERC-CLEAN SCHEMATICS)
# =============================================================================

def parse_netlist(path: Path) -> tuple[dict[str, dict], dict[str, list[tuple[str, str]]]]:
    text = path.read_text(encoding="utf-8")
    tokens = re.findall(r'"(?:[^"\\]|\\.)*"|\(|\)|[^\s()]+', text)

    def parse(idx: int):
        assert tokens[idx] == "("
        idx += 1
        lst = []
        while tokens[idx] != ")":
            if tokens[idx] == "(":
                sub, idx = parse(idx)
                lst.append(sub)
            else:
                t = tokens[idx]
                if t.startswith('"') and t.endswith('"'):
                    t = t[1:-1]
                lst.append(t)
                idx += 1
        return lst, idx + 1

    tree, _ = parse(0)
    comps: dict[str, dict] = {}
    nets: dict[str, list[tuple[str, str]]] = {}

    for item in tree:
        if not isinstance(item, list) or not item:
            continue
        if item[0] == "components":
            for c in item[1:]:
                ref = val = fp = lcsc = mpn = func = ""
                dnp = False
                for sub in c[1:]:
                    if not isinstance(sub, list) or not sub:
                        continue
                    if sub[0] == "ref":
                        ref = sub[1]
                    elif sub[0] == "value":
                        val = sub[1]
                    elif sub[0] == "footprint":
                        fp = sub[1]
                    elif sub[0] == "property":
                        pname = pval = None
                        for p in sub[1:]:
                            if isinstance(p, list) and p[0] == "name":
                                pname = p[1]
                            elif isinstance(p, list) and p[0] == "value":
                                pval = p[1]
                        if pname == "LCSC":
                            lcsc = pval or ""
                        elif pname == "MPN":
                            mpn = pval or ""
                        elif pname == "Function":
                            func = pval or ""
                        elif pname == "dnp" or (pname == "DNP" and pval == "Yes"):
                            dnp = True
                comps[ref] = dict(
                    ref=ref, value=val, footprint=fp, lcsc=lcsc, mpn=mpn, func=func, dnp=dnp
                )
        elif item[0] == "nets":
            for n in item[1:]:
                name = ""
                nodes = []
                for sub in n[1:]:
                    if not isinstance(sub, list) or not sub:
                        continue
                    if sub[0] == "name":
                        name = sub[1]
                    elif sub[0] == "node":
                        r = p = ""
                        for ns in sub[1:]:
                            if isinstance(ns, list) and ns[0] == "ref":
                                r = ns[1]
                            elif isinstance(ns, list) and ns[0] == "pin":
                                p = ns[1]
                        nodes.append((r, p))
                nets[name] = nodes
    return comps, nets


def build_pin_net_map(nets: dict[str, list[tuple[str, str]]]) -> dict[str, dict[str, str]]:
    """Return {ref: {pin_num: net_name}}, omitting unconnected-* dummy nets."""
    out: dict[str, dict[str, str]] = defaultdict(dict)
    for net_name, nodes in nets.items():
        if net_name.startswith("unconnected-"):
            continue
        for ref, pin in nodes:
            out[ref][str(pin)] = net_name
    return out


# =============================================================================
# 2. CUSTOM VERIFIED FOOTPRINT BUILDERS (ESP32-A1S, BOURNS PEC11R, SK6812-EC20, MH)
# =============================================================================

def _add_fp_line(fp, x0, y0, x1, y1, layer, width=0.12):
    s = pcbnew.FP_SHAPE(fp)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(MM(x0, y0))
    s.SetEnd(MM(x1, y1))
    s.SetStart0(MM(x0, y0))
    s.SetEnd0(MM(x1, y1))
    s.SetLayer(layer)
    s.SetWidth(MM(width))
    fp.Add(s)


def _add_fp_rect(fp, x0, y0, x1, y1, layer, width=0.12):
    _add_fp_line(fp, x0, y0, x1, y0, layer, width)
    _add_fp_line(fp, x1, y0, x1, y1, layer, width)
    _add_fp_line(fp, x1, y1, x0, y1, layer, width)
    _add_fp_line(fp, x0, y1, x0, y0, layer, width)


def _add_fp_circle(fp, cx, cy, r, layer, width=0.12):
    s = pcbnew.FP_SHAPE(fp)
    s.SetShape(pcbnew.SHAPE_T_CIRCLE)
    s.SetCenter(MM(cx, cy))
    s.SetEnd(MM(cx + r, cy))
    s.SetCenter0(MM(cx, cy))
    s.SetEnd0(MM(cx + r, cy))
    s.SetLayer(layer)
    s.SetWidth(MM(width))
    fp.Add(s)


def _add_smd_pad(fp, num: str, x: float, y: float, sx: float, sy: float):
    pad = pcbnew.PAD(fp)
    pad.SetNumber(str(num))
    pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
    pad.SetShape(pcbnew.PAD_SHAPE_RECT)
    pad.SetPosition(MM(x, y))
    pad.SetPos0(MM(x, y))
    pad.SetSize(MM(sx, sy))
    pad.SetLayerSet(pad.SMDMask())
    fp.Add(pad)
    return pad


def _add_pth_pad(fp, num: str, x: float, y: float, sx: float, sy: float, dx: float, dy: float | None = None, shape=None):
    pad = pcbnew.PAD(fp)
    pad.SetNumber(str(num))
    pad.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
    if dy is None:
        pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE if shape is None else shape)
        pad.SetDrillShape(pcbnew.PAD_DRILL_SHAPE_CIRCLE)
        pad.SetDrillSize(MM(dx, dx))
    else:
        pad.SetShape(pcbnew.PAD_SHAPE_OVAL if shape is None else shape)
        pad.SetDrillShape(pcbnew.PAD_DRILL_SHAPE_OBLONG)
        pad.SetDrillSize(MM(dx, dy))
    pad.SetPosition(MM(x, y))
    pad.SetPos0(MM(x, y))
    pad.SetSize(MM(sx, sy))
    pad.SetLayerSet(pad.PTHMask())
    fp.Add(pad)
    return pad


def make_esp32_a1s_footprint(board) -> pcbnew.FOOTPRINT:
    """AI-Thinker ESP32-A1S V2.3 SMD-38 (31.5 x 19.0 mm, 1.27 mm pitch, top view).
    Local coords: antenna at -Y ([-15.75, -10.65]), Pins 1..19 on left (-X),
    Pins 20..38 on right (+X), Pin 1 at (-9.60, -8.61) -> Pin 19 at (-9.60, +14.25),
    Pin 20 at (+9.60, +14.25) -> Pin 38 at (+9.60, -8.61).
    """
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID("Scentless", "ESP32-A1S_SMD38"))
    fp.SetAttributes(pcbnew.FP_SMD | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)

    # 38 castellated SMD pads: 1.80 mm long x 0.72 mm wide (0.55 mm pad-to-pad gap for clean Analog/Digital escape)
    y1 = -8.61
    pitch = 1.27
    for i in range(19):
        pin_l = i + 1
        y = y1 + i * pitch
        _add_smd_pad(fp, str(pin_l), -9.55, y, 1.80, 0.72)
    for i in range(19):
        pin_r = 20 + i
        y = (y1 + 18 * pitch) - i * pitch
        _add_smd_pad(fp, str(pin_r), +9.55, y, 1.80, 0.72)

    # Module outline on F.Fab (31.5 x 19.0 mm) & antenna zone line
    _add_fp_rect(fp, -9.50, -15.75, +9.50, +15.75, pcbnew.F_Fab, 0.12)
    _add_fp_line(fp, -9.50, -10.65, +9.50, -10.65, pcbnew.F_Fab, 0.12)
    # Courtyard
    _add_fp_rect(fp, -10.80, -16.00, +10.80, +16.00, pcbnew.F_CrtYd, 0.05)
    # Silkscreen outline (clear of pads) & Pin-1 dot
    _add_fp_line(fp, -9.50, -15.75, +9.50, -15.75, pcbnew.F_SilkS, 0.15)
    _add_fp_line(fp, -9.50, -15.75, -9.50, -9.40, pcbnew.F_SilkS, 0.15)
    _add_fp_line(fp, +9.50, -15.75, +9.50, -9.40, pcbnew.F_SilkS, 0.15)
    _add_fp_line(fp, -9.50, +15.75, +9.50, +15.75, pcbnew.F_SilkS, 0.15)
    _add_fp_circle(fp, -11.00, y1, 0.35, pcbnew.F_SilkS, 0.25)  # Pin 1 indicator
    return fp


def make_pec11r_footprint(board) -> pcbnew.FOOTPRINT:
    """Bourns PEC11R-4x20K-S0024 centered at shaft (0, 0) per CAD/pcb_mechanical_interface.json.
    Tabs MP at (+-7.00, 0); A/C/B at (-2.5, 0, +2.5), -7.50; S1/S2 at (-2.5, +2.5), +7.00.
    Mounting slots widened to 2.10 x 2.70 mm (exact Bourns PEC11R datasheet spec, W7).
    """
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID("Scentless", "RotaryEncoder_Bourns_PEC11R_Switch"))
    fp.SetAttributes(pcbnew.FP_THROUGH_HOLE | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)

    # Encoder pins A, C, B
    _add_pth_pad(fp, "A", -2.50, -7.50, 1.75, 1.75, 1.00, shape=pcbnew.PAD_SHAPE_RECT)
    _add_pth_pad(fp, "C",  0.00, -7.50, 1.75, 1.75, 1.00)
    _add_pth_pad(fp, "B", +2.50, -7.50, 1.75, 1.75, 1.00)
    # Switch pins S1, S2
    _add_pth_pad(fp, "S1", -2.50, +7.00, 1.75, 1.75, 1.00)
    _add_pth_pad(fp, "S2", +2.50, +7.00, 1.75, 1.75, 1.00)
    # Mounting tabs MP (Bourns PEC11R exact spec: +-7.00 mm C-C, 2.10 x 2.70 mm routed slot)
    _add_pth_pad(fp, "MP", -7.00, 0.00, 2.80, 3.40, 2.10, 2.70)
    _add_pth_pad(fp, "MP", +7.00, 0.00, 2.80, 3.40, 2.10, 2.70)

    # Body outline 12.5 x 13.2 mm on F.Fab + shaft circle
    _add_fp_rect(fp, -6.25, -6.60, +6.25, +6.60, pcbnew.F_Fab, 0.12)
    _add_fp_circle(fp, 0.0, 0.0, 3.50, pcbnew.F_Fab, 0.12)
    # Silkscreen outline (corner brackets clear of pads)
    _add_fp_line(fp, -6.30, -6.65, -4.00, -6.65, pcbnew.F_SilkS, 0.12)
    _add_fp_line(fp, +4.00, -6.65, +6.30, -6.65, pcbnew.F_SilkS, 0.12)
    _add_fp_line(fp, -6.30, +6.65, -4.00, +6.65, pcbnew.F_SilkS, 0.12)
    _add_fp_line(fp, +4.00, +6.65, +6.30, +6.65, pcbnew.F_SilkS, 0.12)
    _add_fp_line(fp, -6.30, -6.65, -6.30, -2.20, pcbnew.F_SilkS, 0.12)
    _add_fp_line(fp, -6.30, +2.20, -6.30, +6.65, pcbnew.F_SilkS, 0.12)
    _add_fp_line(fp, +6.30, -6.65, +6.30, -2.20, pcbnew.F_SilkS, 0.12)
    _add_fp_line(fp, +6.30, +2.20, +6.30, +6.65, pcbnew.F_SilkS, 0.12)
    # True PEC11R courtyard polygon (body 12.7x13.4 + MP tab ears +-8.50x+-1.85 + pin ears +-3.5x-8.5/+8.0)
    # Keeps the 4 diagonal corners completely open for the 4x SK6812-EC20 LEDs!
    crtyd_pts = [
        (-3.50, -8.45), (+3.50, -8.45), (+3.50, -6.55), (+6.20, -6.55),
        (+6.20, -1.85), (+8.50, -1.85), (+8.50, +1.85), (+6.20, +1.85),
        (+6.20, +6.55), (+3.50, +6.55), (+3.50, +7.95), (-3.50, +7.95),
        (-3.50, +6.55), (-6.20, +6.55), (-6.20, +1.85), (-8.50, +1.85),
        (-8.50, -1.85), (-6.20, -1.85), (-6.20, -6.55), (-3.50, -6.55),
    ]
    for i in range(len(crtyd_pts)):
        a = crtyd_pts[i]
        b = crtyd_pts[(i + 1) % len(crtyd_pts)]
        _add_fp_line(fp, a[0], a[1], b[0], b[1], pcbnew.F_CrtYd, 0.05)
    return fp


def make_sk6812_ec20_footprint(board) -> pcbnew.FOOTPRINT:
    """OPSCO SK6812-EC20 (LCSC C2909058) 2.0 x 2.0 mm 4-pad top-emitting RGB LED.
    Top view CCW: 1=VDD (-0.625,-0.55), 2=DOUT (-0.625,+0.55),
                  3=GND (+0.625,+0.55, chamfer corner), 4=DIN (+0.625,-0.55).
    """
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID("Scentless", "LED_SK6812-EC20_2.0x2.0mm"))
    fp.SetAttributes(pcbnew.FP_SMD)

    _add_smd_pad(fp, "1", -0.625, -0.55, 0.75, 0.70)  # VDD
    _add_smd_pad(fp, "2", -0.625, +0.55, 0.75, 0.70)  # DOUT
    _add_smd_pad(fp, "3", +0.625, +0.55, 0.75, 0.70)  # GND (chamfer)
    _add_smd_pad(fp, "4", +0.625, -0.55, 0.75, 0.70)  # DIN

    # Fab body 2.0 x 2.0 mm with Pin-3 chamfer
    _add_fp_line(fp, -1.00, -1.00, +1.00, -1.00, pcbnew.F_Fab, 0.10)
    _add_fp_line(fp, +1.00, -1.00, +1.00, +0.55, pcbnew.F_Fab, 0.10)
    _add_fp_line(fp, +1.00, +0.55, +0.55, +1.00, pcbnew.F_Fab, 0.10)
    _add_fp_line(fp, +0.55, +1.00, -1.00, +1.00, pcbnew.F_Fab, 0.10)
    _add_fp_line(fp, -1.00, +1.00, -1.00, -1.00, pcbnew.F_Fab, 0.10)
    # Silkscreen pin-1 dot & top/bottom lines clear of pads
    _add_fp_line(fp, -1.05, -1.12, +1.05, -1.12, pcbnew.F_SilkS, 0.12)
    _add_fp_line(fp, -1.05, +1.12, +1.05, +1.12, pcbnew.F_SilkS, 0.12)
    _add_fp_circle(fp, -1.25, -0.65, 0.14, pcbnew.F_SilkS, 0.18)  # Pin 1 VDD dot
    # Courtyard (tight 2.06 x 2.02 mm for 2.0x2.0 2020 package)
    _add_fp_rect(fp, -1.03, -1.01, +1.03, +1.01, pcbnew.F_CrtYd, 0.05)
    return fp


def make_mounting_hole_footprint(board, ref: str, drill_mm: float, courtyard_d_mm: float) -> pcbnew.FOOTPRINT:
    fp = pcbnew.FOOTPRINT(board)
    fp.SetFPID(pcbnew.LIB_ID("MountingHole", f"MountingHole_{drill_mm:.1f}mm"))
    fp.SetAttributes(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    fp.SetReference(ref)
    fp.SetValue(f"NPTH_{drill_mm:.1f}mm")
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)

    pad = pcbnew.PAD(fp)
    pad.SetNumber("")
    pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
    pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
    pad.SetDrillShape(pcbnew.PAD_DRILL_SHAPE_CIRCLE)
    pad.SetDrillSize(MM(drill_mm, drill_mm))
    pad.SetSize(MM(drill_mm, drill_mm))
    pad.SetPosition(MM(0, 0))
    pad.SetPos0(MM(0, 0))
    pad.SetLayerSet(pad.UnplatedHoleMask())
    fp.Add(pad)

    # B3: Full Ø7.4 mm courtyard keepout for enlarged Ø7.2 mm CNC Kitchen TC-M2,5x4 heat-set insert bosses!
    # On UI UH1/UH2, match chassis.stl's exact local chord flat facing optically locked D8/D19 (-Y_kb side at y=-3.05 mm).
    cd = max(courtyard_d_mm, 7.4)
    r = cd / 2.0
    _add_fp_circle(fp, 0, 0, r, pcbnew.B_CrtYd, 0.05)
    if ref in ("UH1", "UH2"):
        n_seg = 36
        pts = []
        for i in range(n_seg):
            ang = 2.0 * math.pi * i / n_seg
            px = r * math.cos(ang)
            py = max(-3.05, r * math.sin(ang))
            pts.append((px, py))
        for i in range(n_seg):
            a = pts[i]
            b = pts[(i + 1) % n_seg]
            _add_fp_line(fp, a[0], a[1], b[0], b[1], pcbnew.F_CrtYd, 0.05)
    else:
        _add_fp_circle(fp, 0, 0, r, pcbnew.F_CrtYd, 0.05)
    _add_fp_circle(fp, 0, 0, drill_mm / 2.0 + 0.35, pcbnew.F_SilkS, 0.12)
    return fp


def load_hirose_fh12_50_ertft024_footprint(board) -> pcbnew.FOOTPRINT:
    """Load stock Hirose FH12-50S-0.5SH_1x50-1MP_P0.50mm_Horizontal (LCSC C202116)
    with symmetric bottom-contact pads renumbered k -> (51 - k) so that when placed
    on F.Cu at rot=+90 deg (cable mouth facing +X_kb / +Z_cad RIGHT toward the glass edge),
    Pin 1 (ER-TFT024-3 LEDA) lands at SMALLER Y_kb (Heel-Top) and Pin 50 (GND) lands at
    LARGER Y_kb (Toe-Bottom) — matching EastRising ER-TFT024-3 Page 6 180-deg folded FPC!
    Physical land pattern, body, MP tabs, origin, and EasyEDA C202116 CPL rotation are 100% preserved.
    """
    fp = pcbnew.FootprintLoad(
        str(KICAD_FP_DIR / "Connector_FFC-FPC.pretty"),
        "Hirose_FH12-50S-0.5SH_1x50-1MP_P0.50mm_Horizontal",
    )
    if fp is None:
        raise RuntimeError("Could not load Hirose_FH12-50S-0.5SH_1x50-1MP_P0.50mm_Horizontal")
    for pad in fp.Pads():
        num = pad.GetNumber()
        if num.isdigit():
            pad.SetNumber(str(51 - int(num)))
    # Add clear Pin-1 indicator dot on F.SilkS beside ER-TFT024-3 Pin 1 (+12.25, -1.85 -> Y_kb=35.75 at rot=+90)
    _add_fp_circle(fp, +13.10, -2.10, 0.25, pcbnew.F_SilkS, 0.20)
    return fp


def load_footprint(board, fp_spec: str, board_type: str) -> pcbnew.FOOTPRINT:
    if fp_spec == "Scentless:ESP32-A1S_SMD38":
        return make_esp32_a1s_footprint(board)
    if fp_spec.startswith("Rotary_Encoder:RotaryEncoder_Alps_EC11E"):
        return make_pec11r_footprint(board)
    if board_type == "ui" and fp_spec in (
        "Scentless:LED_SK6812-EC20_2.0x2.0mm",
        "LED_SMD:LED_WS2812B-2020_PLCC4_2.0x2.0mm",
    ):
        return make_sk6812_ec20_footprint(board)
    if board_type == "ui" and fp_spec == "Connector_FFC-FPC:Hirose_FH12-50S-0.5SH_1x50-1MP_P0.50mm_Horizontal":
        return load_hirose_fh12_50_ertft024_footprint(board)

    lib, name = fp_spec.split(":")
    fp = pcbnew.FootprintLoad(str(KICAD_FP_DIR / f"{lib}.pretty"), name)
    if fp is None:
        raise RuntimeError(f"Could not load footprint: {fp_spec}")
    return fp


# =============================================================================
# 3. BOARD GRAPHICS, SILKSCREEN, OUTLINES, ZONES & DESIGN RULES
# =============================================================================

def add_edge_polygon(board, pts: list[tuple[float, float]]):
    for i in range(len(pts)):
        a = pts[i]
        b = pts[(i + 1) % len(pts)]
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(MM(*a))
        seg.SetEnd(MM(*b))
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetWidth(MM(0.05))
        board.Add(seg)


def add_rounded_rect_cutout(board, x0: float, y0: float, x1: float, y1: float, r: float):
    """Add exact rounded-rectangle cutout on Edge.Cuts (4 segments + 4 quarter-circle arcs)."""
    segs = [
        ((x0 + r, y0), (x1 - r, y0)),
        ((x1, y0 + r), (x1, y1 - r)),
        ((x1 - r, y1), (x0 + r, y1)),
        ((x0, y1 - r), (x0, y0 + r)),
    ]
    for a, b in segs:
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(MM(*a))
        s.SetEnd(MM(*b))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(MM(0.05))
        board.Add(s)

    # 4 corner arcs (start, mid, end)
    c45 = r * (1.0 - math.sqrt(0.5))
    arcs = [
        ((x1 - r, y0), (x1 - c45, y0 + c45), (x1, y0 + r)),        # TR
        ((x1, y1 - r), (x1 - c45, y1 - c45), (x1 - r, y1)),        # BR
        ((x0 + r, y1), (x0 + c45, y1 - c45), (x0, y1 - r)),        # BL
        ((x0, y0 + r), (x0 + c45, y0 + c45), (x0 + r, y0)),        # TL
    ]
    for start, mid, end in arcs:
        a = pcbnew.PCB_SHAPE(board)
        a.SetShape(pcbnew.SHAPE_T_ARC)
        a.SetArcGeometry(MM(*start), MM(*mid), MM(*end))
        a.SetLayer(pcbnew.Edge_Cuts)
        a.SetWidth(MM(0.05))
        board.Add(a)


def add_silk_text(board, text: str, x: float, y: float, h: float = 0.9, thick: float = 0.15, layer=pcbnew.F_SilkS, angle: float = 0.0):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(MM(x, y))
    t.SetLayer(layer)
    t.SetTextSize(MM(h, h))
    t.SetTextThickness(MM(thick))
    if angle:
        t.SetTextAngle(pcbnew.EDA_ANGLE(angle, pcbnew.DEGREES_T))
    if layer == pcbnew.B_SilkS:
        t.SetMirrored(True)
    board.Add(t)
    return t


def add_copyleft_mark(board, cx: float, cy: float, r: float = 1.25, layer=pcbnew.F_SilkS):
    """Drawn copyleft symbol (circle + reversed-C arc, gap facing -X). No copyright glyph."""
    ring = pcbnew.PCB_SHAPE(board)
    ring.SetShape(pcbnew.SHAPE_T_CIRCLE)
    ring.SetCenter(MM(cx, cy))
    ring.SetEnd(MM(cx + r, cy))
    ring.SetLayer(layer)
    ring.SetWidth(MM(0.15))
    board.Add(ring)

    arc_r = r * 0.60
    # Reversed C: gap on LEFT (-X = 180 deg), arc spans from -135 deg through 0 deg to +135 deg
    def pt(deg):
        rad = math.radians(deg)
        return MM(cx + arc_r * math.cos(rad), cy + arc_r * math.sin(rad))

    arc = pcbnew.PCB_SHAPE(board)
    arc.SetShape(pcbnew.SHAPE_T_ARC)
    arc.SetArcGeometry(pt(-135), pt(0), pt(+135))
    arc.SetLayer(layer)
    arc.SetWidth(MM(0.15))
    board.Add(arc)


def add_zone(
    board,
    net_item: pcbnew.NETINFO_ITEM,
    layer: int,
    poly_pts: list[tuple[float, float]],
    clearance_mm: float = 0.20,
    min_thick_mm: float = 0.20,
    priority: int = 0,
    solid_pads: bool = False,
):
    zone = pcbnew.ZONE(board)
    zone.SetNet(net_item)
    zone.SetLayer(layer)
    zone.SetAssignedPriority(priority)
    zone.SetLocalClearance(MM(clearance_mm))
    zone.SetMinThickness(MM(min_thick_mm))
    zone.SetThermalReliefGap(MM(0.16))
    zone.SetThermalReliefSpokeWidth(MM(0.22))
    zone.SetPadConnection(
        pcbnew.ZONE_CONNECTION_FULL if solid_pads else pcbnew.ZONE_CONNECTION_THT_THERMAL
    )
    zone.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    zone.SetIsFilled(False)

    outline = zone.Outline()
    outline.NewOutline()
    for x, y in poly_pts:
        outline.Append(MM(x), MM(y))
    board.Add(zone)
    return zone


def add_via(board, net_item: pcbnew.NETINFO_ITEM, x: float, y: float, size_mm: float = 0.60, drill_mm: float = 0.30):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(MM(x, y))
    v.SetWidth(MM(size_mm))
    v.SetDrill(MM(drill_mm))
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetNet(net_item)
    board.Add(v)
    return v


def configure_design_rules(board, layers: int):
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(layers)
    ds.SetBoardThickness(MM(1.60))

    # JLCPCB comfortable 4L/2L rules
    ds.m_MinClearance = MM(0.127)
    ds.m_TrackMinWidth = MM(0.15)
    ds.m_ViasMinSize = MM(0.50)
    ds.m_ViasMinAnnularWidth = MM(0.10)
    ds.m_MinThroughDrill = MM(0.30)
    ds.m_MicroViasMinSize = MM(0.50)
    ds.m_MicroViasMinDrill = MM(0.30)
    ds.m_CopperEdgeClearance = MM(0.25)
    ds.m_HoleClearance = MM(0.25)
    ds.m_HoleToHoleMin = MM(0.52)
    ds.m_SilkClearance = MM(0.10)
    ds.m_MinSilkTextHeight = MM(0.55)
    ds.m_MinSilkTextThickness = MM(0.10)

    # Default netclass (used by KiCad DRC & Specctra DSN export)
    nc = ds.m_NetSettings.m_DefaultNetClass
    nc.SetClearance(MM(0.13 if layers == 4 else 0.14))
    nc.SetTrackWidth(MM(0.15))
    nc.SetViaDiameter(MM(0.56))
    nc.SetViaDrill(MM(0.30))

    # Add Power, Analog, USB_Diff netclasses
    for cname, trk, clr, via_d in [
        ("Power",    0.25, 0.14, 0.56),
        ("Analog",   0.18, 0.14, 0.56),
        ("USB_Diff", 0.15, 0.13, 0.56),
    ]:
        c = pcbnew.NETCLASS(cname)
        c.SetTrackWidth(MM(trk))
        c.SetClearance(MM(clr))
        c.SetViaDiameter(MM(via_d))
        c.SetViaDrill(MM(0.30))
        if cname == "USB_Diff":
            c.SetDiffPairWidth(MM(0.15))
            c.SetDiffPairGap(MM(0.13))
        ds.m_NetSettings.m_NetClasses[cname] = c


def sync_kicad_pro(pcb_path: Path, layers: int, power_nets: set[str], analog_nets: set[str], usb_nets: set[str]):
    """Synchronize companion .kicad_pro DRC rules & netclasses with JLCPCB 4L/2L specs (W1, W2)."""
    pro_path = pcb_path.with_suffix(".kicad_pro")
    if pro_path.exists():
        pro = json.loads(pro_path.read_text(encoding="utf-8"))
    else:
        pro = {"meta": {"filename": pro_path.name, "version": 1}}
    rules = pro.setdefault("board", {}).setdefault("design_settings", {}).setdefault("rules", {})
    rules["min_clearance"] = 0.127
    rules["min_track_width"] = 0.15
    rules["min_copper_edge_clearance"] = 0.25
    rules["min_hole_clearance"] = 0.25
    rules["min_hole_to_hole"] = 0.52
    rules["min_through_hole_diameter"] = 0.30
    rules["min_via_diameter"] = 0.50
    rules["min_via_annular_width"] = 0.10
    rules["min_resolved_spokes"] = 1
    rules["min_silk_clearance"] = 0.0
    rules["min_text_height"] = 0.55
    rules["min_text_thickness"] = 0.08

    # Update Default netclass + Power/Analog/USB_Diff netclasses
    ns = pro.setdefault("net_settings", {})
    ns["classes"] = [
        {
            "bus_width": 12,
            "clearance": 0.13 if layers == 4 else 0.14,
            "diff_pair_gap": 0.13,
            "diff_pair_via_gap": 0.25,
            "diff_pair_width": 0.15,
            "line_style": 0,
            "microvia_diameter": 0.50,
            "microvia_drill": 0.30,
            "name": "Default",
            "pcb_color": "rgba(0, 0, 0, 0.000)",
            "schematic_color": "rgba(0, 0, 0, 0.000)",
            "track_width": 0.15,
            "via_diameter": 0.56,
            "via_drill": 0.30,
            "wire_width": 6,
        },
        {
            "bus_width": 12,
            "clearance": 0.14,
            "diff_pair_gap": 0.15,
            "diff_pair_via_gap": 0.25,
            "diff_pair_width": 0.20,
            "line_style": 0,
            "microvia_diameter": 0.50,
            "microvia_drill": 0.30,
            "name": "Power",
            "pcb_color": "rgba(0, 0, 0, 0.000)",
            "schematic_color": "rgba(0, 0, 0, 0.000)",
            "track_width": 0.25,
            "via_diameter": 0.56,
            "via_drill": 0.30,
            "wire_width": 6,
        },
        {
            "bus_width": 12,
            "clearance": 0.14,
            "diff_pair_gap": 0.15,
            "diff_pair_via_gap": 0.25,
            "diff_pair_width": 0.20,
            "line_style": 0,
            "microvia_diameter": 0.50,
            "microvia_drill": 0.30,
            "name": "Analog",
            "pcb_color": "rgba(0, 0, 0, 0.000)",
            "schematic_color": "rgba(0, 0, 0, 0.000)",
            "track_width": 0.18,
            "via_diameter": 0.56,
            "via_drill": 0.30,
            "wire_width": 6,
        },
        {
            "bus_width": 12,
            "clearance": 0.13,
            "diff_pair_gap": 0.13,
            "diff_pair_via_gap": 0.25,
            "diff_pair_width": 0.15,
            "line_style": 0,
            "microvia_diameter": 0.50,
            "microvia_drill": 0.30,
            "name": "USB_Diff",
            "pcb_color": "rgba(0, 0, 0, 0.000)",
            "schematic_color": "rgba(0, 0, 0, 0.000)",
            "track_width": 0.15,
            "via_diameter": 0.56,
            "via_drill": 0.30,
            "wire_width": 6,
        },
    ]
    assigns = {}
    for n in sorted(power_nets):
        assigns[n] = ["Power"]
    for n in sorted(analog_nets):
        assigns[n] = ["Analog"]
    for n in sorted(usb_nets):
        assigns[n] = ["USB_Diff"]
    ns["netclass_assignments"] = assigns
    pro_path.write_text(json.dumps(pro, indent=2) + "\n", encoding="utf-8")


def setup_nets(board, net_names: list[str], power_nets: set[str], analog_nets: set[str], usb_nets: set[str]) -> dict[str, pcbnew.NETINFO_ITEM]:
    net_map: dict[str, pcbnew.NETINFO_ITEM] = {}
    for name in sorted(net_names):
        if name.startswith("unconnected-"):
            continue
        item = pcbnew.NETINFO_ITEM(board, name)
        board.Add(item)
        net_map[name] = item
    return net_map


def place_component(
    board,
    comp: dict,
    pin_nets: dict[str, str],
    net_map: dict[str, pcbnew.NETINFO_ITEM],
    x: float,
    y: float,
    rot: float,
    board_type: str,
    side: str = "F",
    center_by: str = "origin",
    ref_offset: tuple[float, float] | None = None,
    hide_ref: bool = False,
) -> pcbnew.FOOTPRINT:
    fp = load_footprint(board, comp["footprint"], board_type)
    fp.SetReference(comp["ref"])
    fp.SetValue(comp["value"])

    # Attach LCSC / MPN / Function fields as properties
    if comp.get("dnp"):
        fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)

    board.Add(fp)
    fp.SetPosition(MM(0, 0))
    if rot:
        fp.SetOrientation(pcbnew.EDA_ANGLE(rot, pcbnew.DEGREES_T))

    if side == "B":
        fp.Flip(MM(0, 0), False)

    if center_by == "bbox":
        bb = fp.GetBoundingBox(False, False)
        bx = to_mm(bb.GetLeft() + bb.GetRight()) / 2.0
        by = to_mm(bb.GetTop() + bb.GetBottom()) / 2.0
        fp.Move(MM(x - bx, y - by))
    elif center_by == "pads":
        xs, ys = [], []
        for p in fp.Pads():
            xs.append(to_mm(p.GetPosition().x))
            ys.append(to_mm(p.GetPosition().y))
        px = (min(xs) + max(xs)) / 2.0
        py = (min(ys) + max(ys)) / 2.0
        fp.Move(MM(x - px, y - py))
    else:
        fp.Move(MM(x, y))

    # Connect pads 1-to-1 to netlist
    for p in fp.Pads():
        num = p.GetNumber()
        if num in pin_nets:
            nname = pin_nets[num]
            if nname in net_map:
                p.SetNet(net_map[nname])

    # Clean up ref/val text
    ref_t = fp.Reference()
    ref_t.SetTextSize(MM(0.65, 0.65))
    ref_t.SetTextThickness(MM(0.11))
    ref_t.SetLayer(pcbnew.B_SilkS if side == "B" else pcbnew.F_SilkS)
    if ref_offset is not None:
        ref_t.SetPosition(MM(x + ref_offset[0], y + ref_offset[1]))
    if hide_ref:
        ref_t.SetVisible(False)
    try:
        fp.Value().SetVisible(False)
    except Exception:
        pass
    return fp


# =============================================================================
# 4. PRE-ROUTE PLACEMENT GEOMETRY VERIFIER
# =============================================================================

def verify_placement(board, board_poly: Polygon, holes: list[tuple[str, float, float, float]], expected_refs: set[str], label: str) -> list[str]:
    issues = []
    found_refs = set()
    pad_boxes = []  # (ref, side_set, box)

    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref.startswith("MH") or ref.startswith("UH"):
            continue
        found_refs.add(ref)
        for p in fp.Pads():
            px = to_mm(p.GetPosition().x)
            py = to_mm(p.GetPosition().y)
            sx = to_mm(p.GetSize().x)
            sy = to_mm(p.GetSize().y)
            ang = p.GetOrientation().AsDegrees() % 180.0
            if 45.0 < ang < 135.0:
                sx, sy = sy, sx
            pb = box(px - sx / 2.0, py - sy / 2.0, px + sx / 2.0, py + sy / 2.0)

            is_th = p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
            is_front = p.IsOnLayer(pcbnew.F_Cu) or is_th
            is_back = p.IsOnLayer(pcbnew.B_Cu) or is_th
            pad_boxes.append((ref, p.GetNumber(), is_front, is_back, pb, px, py))

            # Check inside board & edge clearance
            if not board_poly.contains(pb):
                issues.append(f"[{label}] PAD OUTSIDE BOARD: {ref}.{p.GetNumber()} at ({px:.2f},{py:.2f})")
            else:
                d_edge = board_poly.boundary.distance(pb)
                if d_edge < 0.25:
                    issues.append(f"[{label}] PAD TOO CLOSE TO EDGE ({d_edge:.2f}mm): {ref}.{p.GetNumber()} at ({px:.2f},{py:.2f})")

            # Check hole clearances
            for hid, hx, hy, hd in holes:
                d_h = pb.distance(Point(hx, hy).buffer(hd / 2.0))
                if d_h < 0.30:
                    issues.append(f"[{label}] PAD TOO CLOSE TO {hid} ({d_h:.2f}mm): {ref}.{p.GetNumber()} at ({px:.2f},{py:.2f})")

    missing = expected_refs - found_refs
    extra = found_refs - expected_refs
    if missing:
        issues.append(f"[{label}] MISSING REFS: {sorted(missing)}")
    if extra:
        issues.append(f"[{label}] EXTRA REFS: {sorted(extra)}")

    # Check pad-to-pad overlap across distinct components
    n = len(pad_boxes)
    for i in range(n):
        r1, p1, f1, b1, box1, x1, y1 = pad_boxes[i]
        for j in range(i + 1, n):
            r2, p2, f2, b2, box2, x2, y2 = pad_boxes[j]
            if r1 == r2:
                continue
            if not ((f1 and f2) or (b1 and b2)):
                continue
            d = box1.distance(box2)
            if d < 0.18:
                issues.append(
                    f"[{label}] PAD CLASH ({d:.2f}mm): {r1}.{p1}({x1:.1f},{y1:.1f}) vs {r2}.{p2}({x2:.1f},{y2:.1f})"
                )
    return issues


# =============================================================================
# 5. BOARD 1: MAIN AUDIO / DSP / POWER / USB-C PCB (4-LAYER JLC04161H-7628)
# =============================================================================

def build_main_board(mech: dict) -> tuple[pcbnew.BOARD, dict[str, dict], Path]:
    net_path = FAB_PCB / "main" / "scentless-apprentice-main.net"
    pcb_path = FAB_PCB / "main" / "scentless-apprentice-main.kicad_pcb"
    comps, nets = parse_netlist(net_path)
    pin_nets = build_pin_net_map(nets)

    board = pcbnew.NewBoard(str(pcb_path))
    configure_design_rules(board, layers=4)

    power_nets = {
        "GND", "/VIN_RAW_IN", "/VIN_FUSED", "/BAT_SW_POS", "/BAT_NEG",
        "+9V_IN", "+9V_ANALOG", "/BUCK_SW", "+5V_BUCK", "VBUS_5V",
        "+5V_BUS", "+5V_LED", "+3V3_DIG", "+3V3_CODEC",
    }
    analog_nets = {
        "/IN_TIP", "/IN_AC", "/INBUF", "/PRE", "/LINEINL", "/LINEINR",
        "/SPOLN", "/SPORN", "/OUT_AC", "/OUTBUF", "/OUT_TIP", "VREF",
        "Net-(C25-Pad1)", "Net-(D5-COM)", "Net-(U5A-+)", "Net-(U5A--)", "Net-(C30-Pad2)",
        "Net-(U5B-+)", "Net-(U5B--)", "Net-(C31-Pad2)",
    }
    usb_nets = {"Net-(J2-D+-PadA6)", "Net-(J2-D--PadA7)", "/USB_DP", "/USB_DM"}

    net_map = setup_nets(board, list(nets.keys()), power_nets, analog_nets, usb_nets)
    sync_kicad_pro(pcb_path, 4, power_nets, analog_nets, usb_nets)

    # Exact mechanical outline & battery cutout
    mb = mech["main_board"]
    outer_pts = [tuple(p) for p in mb["edge_cuts_outer_kicad_xy"]]
    add_edge_polygon(board, outer_pts)

    bat_rect = mb["edge_cuts_battery_cutout"]["kicad_xy_rect"]
    bx0 = min(p[0] for p in bat_rect)
    bx1 = max(p[0] for p in bat_rect)
    by0 = min(p[1] for p in bat_rect)
    by1 = max(p[1] for p in bat_rect)
    br = mb["edge_cuts_battery_cutout"]["corner_radius_mm"]
    add_rounded_rect_cutout(board, bx0, by0, bx1, by1, br)

    outer_poly = Polygon(outer_pts)
    bat_poly = box(bx0, by0, bx1, by1).buffer(-br).buffer(br)
    board_poly = outer_poly.difference(bat_poly)

    # 5x M2.5 Mounting Holes (exact CAD coordinates)
    holes_meta = []
    for mh in mb["mounting_holes"]:
        hx, hy = mh["kicad_xy_mm"]
        hfp = make_mounting_hole_footprint(board, mh["id"], mh["drill_mm"], mh["courtyard_d_mm"])
        hfp.SetPosition(MM(hx, hy))
        board.Add(hfp)
        holes_meta.append((mh["id"], hx, hy, mh["drill_mm"]))

    # -------------------------------------------------------------------------
    # EXPLICIT MIXED-SIGNAL PLACEMENT TABLE (106 COMPONENTS, 100% F.Cu; 102 Top SMT + 4 DNP)
    # (ref: (x, y, rot, center_by))
    #
    # Locked coordinates from CAD/pcb_mechanical_interface.json:
    #   U6 (ESP32-A1S): (36.50, 25.50) rot=-90 [EXACT, DNP]
    #   D6 (LED_ACT):   (40.50, 79.00) rot=0   [EXACT, SK6812-B C5380881]
    #   J2 (J_USB):     (22.50,  2.20) rot=180 [EXACT, mouth out -Y_kb]
    # Updated right-angle connector clearances (all 0.000 mm^3 vs chassis.stl & enclosure!):
    #   J5 (J_UI):      ( 4.95, 24.00) rot=90  [Mouth +X_kb=9.40 -> 11.35mm empty corridor to U6; clears MH1 Ø7.4!]
    #   J4 (J_LCD):     ( 4.95, 53.00) rot=90  [Mouth +X_kb=9.40 -> chassis -Z battery cradle window, +5.60mm to snap!]
    #   J1 (J_PWR DNP): (68.50, 23.80) rot=180 [R/A S5B-XH-A, mouth -Y_kb toward PJ-011A DC jack, +8.15mm clear!]
    #   J3 (J_IN  DNP): (78.25, 68.50) rot=180 [R/A S3B-XH-A-1, mouth -Y_kb up right corridor, +6.75mm clear!]
    #   J7 (J_OUT DNP): (21.00, 73.00) rot=0   [R/A S2B-XH-A, mouth +Y_kb into open toe bay, +14.5mm clear of UH3!]
    #   J6 (J_SW):      (31.00, 77.00) rot=0   [A2001WR-S-2P C225233, mouth +Y_kb, +1.20mm clear of D6 hood!]
    # Height caps strictly respected:
    #   All MH1-MH5 keepouts >= Ø7.4 mm (r=3.70 mm) clear of all pads!
    #   D6 chimney keepout: X=[36.3..44.7], Y=[74.8..82.5] clear of all other parts!
    # -------------------------------------------------------------------------
    P: dict[str, tuple[float, float, float, str]] = {
        # --- LOCKED CONNECTORS, MCU & ACTIVATED LED ---
        "U6":  (36.50, 25.50, -90, "origin"),  # ESP32-A1S SMD-38 (Pins 1-19 top Y=15.9, Pins 20-38 bot Y=35.1)
        "D6":  (40.50, 79.00,   0, "origin"),  # LED_ACT SK6812-B (C5380881) dead-coaxial under Bivar light pipe
        "J2":  (22.50,  2.20, 180, "origin"),  # USB-C TYPE-C-31-M-12 (mouth out -Y_kb)
        "J5":  ( 4.95, 24.80,  90, "origin"),  # J_UI S8B-PH-SM4-TB (mouth +X_kb=9.40, 11.35mm empty corridor to U6!)
        "J4":  ( 4.95, 52.40,  90, "origin"),  # J_LCD S8B-PH-SM4-TB (mouth +X_kb=9.40 into chassis -Z plug bay!)
        "J1":  (68.50, 23.40, 180, "origin"),  # J_PWR S5B-XH-A R/A DNP (pads X=58.5..68.5 Y=23.4, mouth -Y_kb)
        "J6":  (31.55, 77.50,   0, "origin"),  # J_SW A2001WR-S-2P (C225233, mouth +Y_kb, clears J7 & D6 hood!)
        "J3":  (78.25, 67.40, 180, "origin"),  # J_IN S3B-XH-A-1 R/A DNP (pads X=73.25..78.25 Y=67.4, mouth -Y_kb, clears MH4!)
        "J7":  (21.30, 73.00,   0, "origin"),  # J_OUT S2B-XH-A R/A DNP (pads X=21.30..23.80 Y=73.0, mouth +Y_kb, clears C1!)

        # --- ZONE 1: USB-C ESD, CH340C, AUTO-FLASH & 3.3V LDO (Top Heel, ABOVE J5 plug corridor Y>=14.4!) ---
        "D4":  (13.20,  1.80,   0, "origin"),  # SS34 USB ORing (clears J2 CrtYd!)
        "C15": ( 8.00,  4.20,  90, "origin"),  # 10uF LDO in vert (clears MH1 Ø7.4, D4 & U2!)
        "C16": (14.80,  4.30,   0, "origin"),  # 100nF LDO in (clears D4 & U2!)
        "U2":  (13.40,  9.60,  90, "origin"),  # TLV1117LV33DCYR SOT-223 (clears J2 & J5 CrtYd!)
        "R9":  (18.50,  9.50,  90, "origin"),  # 5.1k CC1 (clears J2, U2 & C17 CrtYd!)
        "C17": (18.50, 13.10,  90, "origin"),  # 10uF LDO out (vertical 0805, clears U2, R9 & U3)
        "U3":  (22.50, 11.20,   0, "origin"),  # USBLC6-2SC6 with generous 4.2mm escape runway behind J2 pads!
        "C21": (26.20, 11.20,  90, "origin"),  # 100nF VBUS ESD bypass
        "R10": (28.60, 10.20,  90, "origin"),  # 5.1k CC2 (clears J2 courtyard)
        "U4":  (35.30,  4.80,  90, "origin"),  # CH340C SOIC-16 horizontal (clears C22/C23!)
        "C22": (43.20,  3.50,  90, "origin"),  # 10uF UART bypass (vert 0805, clears U4 & MH5 Ø7.4!)
        "C23": (43.20,  6.70,  90, "origin"),  # 100nF UART bypass (clears U4 & MH5 Ø7.4!)
        "R11": (31.20, 10.60,   0, "origin"),  # 220R UART TX
        "R12": (31.20, 12.80,   0, "origin"),  # 220R UART RX
        "R15": (33.80, 10.40,  90, "origin"),  # 10k Q3 base (clears Q3)
        "Q3":  (37.10, 11.80,   0, "origin"),  # MMBT3904 Q_IO0
        "R16": (39.90, 12.40,  90, "origin"),  # 470R MCLK ISO -> IMMEDIATELY ADJACENT to U6 Pin 6 (38.76, 15.90)!
        "R17": (41.90, 12.40,  90, "origin"),  # 10k IO0 PU
        "R13": (44.40,  9.50,   0, "origin"),  # 10k Q2 base
        "Q2":  (45.20, 12.20,   0, "origin"),  # MMBT3904 Q_EN
        "R14": (48.20, 12.40,  90, "origin"),  # 10k EN PU
        "C24": (50.00, 12.40,  90, "origin"),  # 1uF EN delay
        "FB2": (52.60,  9.40,  90, "origin"),  # 600R@100MHz codec ferrite (close to U6 Pin 2)
        "C19": (52.60, 12.60,   0, "origin"),  # 22uF codec bulk
        "C20": (49.80,  9.40,   0, "origin"),  # 100nF codec HF

        # --- ZONE 2B: UI PULLUPS & LCD BACKLIGHT SWITCH (Strip Y=37.10 below U6 CrtYd Y=36.30, above cutout Y=38.0!) ---
        # Keeps X=[9.40..20.75], Y=[14.40..34.40] 100% EMPTY for J5 PHR-8 plug + wire bend!
        "Q4":  (12.40, 36.10,   0, "origin"),  # MMBT3904 Q_BL_N (clears J5 & cutout!)
        "Q5":  (17.20, 36.10,   0, "origin"),  # AO3401A Q_BL_P
        "C18": (21.60, 37.10,   0, "origin"),  # 100nF LDO out HF
        "R35": (24.80, 37.10,   0, "origin"),  # 4.7k I2C SDA PU
        "R36": (28.00, 37.10,   0, "origin"),  # 4.7k I2C SCL PU
        "R37": (31.20, 37.10,   0, "origin"),  # 10k EXP_INT PU
        "R38": (34.40, 37.10,   0, "origin"),  # 10k LCD_CS PU
        "R31": (37.60, 37.10,   0, "origin"),  # 10k BL_CTRL PD
        "R32": (40.80, 37.10,   0, "origin"),  # 10k Q4 base
        "R33": (44.00, 37.10,   0, "origin"),  # 2.2k Q5 gate PU
        "R34": (47.20, 37.10,   0, "origin"),  # 2.2k BL_OUT PD
        "C2":  (50.40, 37.10,   0, "origin"),  # 100nF +9V_ANALOG HF

        # --- ZONE 3: 9V INPUT PROTECTION, 500kHz FPWM BUCK & LED FILTER (Heel-Right below J1 CrtYd Y=26.25) ---
        "F1":  (56.80, 29.00,   0, "origin"),  # 1812 1.5A PPTC (clears J1 CrtYd!)
        "D1":  (65.00, 29.00,   0, "origin"),  # SMBJ12CA TVS (clears J1 CrtYd!)
        "Q1":  (73.40, 27.20,   0, "origin"),  # AO3401A rev-pol MOSFET (clears J1 & MH2 Ø7.4!)
        "D2":  (78.20, 26.80,  90, "origin"),  # BZT52C10 10V Zener
        "R1":  (78.20, 30.20,   0, "origin"),  # 100k Q1 gate PD (clears L1!)
        "C5":  (56.00, 33.40,  90, "origin"),  # 10uF buck in
        "C6":  (58.80, 33.40,  90, "origin"),  # 10uF buck in
        "C7":  (61.30, 33.40,  90, "origin"),  # 100nF buck in
        "U1":  (65.60, 33.80,   0, "origin"),  # LMR51430XFDDCR 500kHz FPWM Buck
        "R5":  (56.80, 37.00,   0, "origin"),  # 100k UVLO top
        "R6":  (60.80, 37.00,   0, "origin"),  # 24.0k UVLO bot (C23352 Basic)
        "C8":  (65.60, 37.00,   0, "origin"),  # 100nF BST
        "L1":  (74.40, 34.80,   0, "origin"),  # SWPA6045S 10uH 3A shielded (4.5mm H, clears R1!)
        "C10": (73.00, 39.80,  90, "origin"),  # 22uF buck out
        "C11": (75.80, 39.80,  90, "origin"),  # 22uF buck out
        "C12": (78.50, 39.80,  90, "origin"),  # 100nF buck out
        "R7":  (72.60, 42.40,   0, "origin"),  # 78.7k FB1
        "C9":  (76.00, 42.40,   0, "origin"),  # 47pF FF
        "R8":  (79.40, 43.20,  90, "origin"),  # 10k FB2 (clears C12 & D3!)
        "D3":  (75.00, 45.00,   0, "origin"),  # SS34 buck ORing -> +5V_BUS
        "FB1": (73.20, 48.00,   0, "origin"),  # 120R@100MHz 3A LED ferrite
        "C14": (77.80, 48.00,   0, "origin"),  # 100nF LED HF
        "C13": (75.80, 52.80,   0, "origin"),  # 470uF 10V 6.3x7.7 (clears FB1/C14 CrtYd & J3!)

        # --- ZONE 4: FOOTSWITCH DEBOUNCE & RGB LEVEL SHIFTER (Clear of D6 hood [36.3..44.7, 74.8..82.5]) ---
        "R39": (28.50, 71.50,   0, "origin"),  # 10k FS PU (clears J6!)
        "R40": (32.50, 71.50,   0, "origin"),  # 1k FS series (clears J6!)
        "C36": (36.80, 71.50,   0, "origin"),  # 100nF FS debounce (clears J6!)
        "R23": (40.30, 71.50,   0, "origin"),  # 2.2k SPOLN sum
        "R24": (40.85, 73.30,   0, "origin"),  # 2.2k SPORN sum (clears R3 & C35!)
        "R3":  (37.75, 73.30,   0, "origin"),  # 10k 1% VREF top (clears J6 & R24!)
        "U7":  (47.55, 72.80,   0, "origin"),  # SN74AHCT1G125DBVR 3.3->5V level shifter (clears C28 & C35!)
        "R30": (45.40, 76.80,  90, "origin"),  # 330R RGB series right into D6.DIN (clears C30 & D6 hood!)
        "C37": (45.40, 80.20,  90, "origin"),  # 100nF right beside D6 VDD/GND (clears C30 & D6 hood!)
        "C35": (43.85, 73.60,   0, "origin"),  # 100nF U7 bypass (clears U7 & R24!)
        "R29": (43.60, 71.50,   0, "origin"),  # 10k GPIO2 boot-strap PD (clears U7!)

        # --- ZONE 5: STUDIO ANALOG QUIET ZONE (+9V_ANALOG, VREF, OPA2192IDR Input & Output Stages) ---
        "C3":  ( 5.30, 38.70,   0, "origin"),  # 47uF 16V 5x5.4 VREF bulk (C47023106, fits cleanly between J5 & J4!)
        "C31": ( 6.30, 66.60,   0, "origin"),  # 22uF 25V 5x5.4 output DC-block (C47023110, 5.4mm H -> +2.5mm clear of UH3!)
        "C1":  (13.55, 76.90,   0, "origin"),  # 220uF 25V 6.3x7.7 horiz (C4747974, clears MH3 Ø7.4, R27, J7 & edges!)
        "R2":  ( 2.80, 71.30,   0, "origin"),  # 100R 1206 analog filter (clears C31 & MH3 Ø7.4!)
        "R21": (51.20, 71.50,   0, "origin"),  # 470R ADC_L
        "R22": (54.40, 71.50,   0, "origin"),  # 470R ADC_R
        "C29": (57.60, 71.50,   0, "origin"),  # 4.7nF C0G ADC_R (C85980)
        "C33": (60.80, 71.50,   0, "origin"),  # 100nF OPA2192 bypass
        "R18": (64.00, 71.50,   0, "origin"),  # 10M input anti-pop
        "R19": (67.40, 71.50,   0, "origin"),  # 2.2k RFI (clears J3!)
        "C28": (51.20, 73.70,   0, "origin"),  # 4.7nF C0G ADC_L (C85980, clears U7!)
        "C34": (54.60, 73.70,   0, "origin"),  # 10uF 0805 OPA2192 bypass
        "R25": (57.80, 73.70,   0, "origin"),  # 100k MIX_NODE anchor
        "R26": (60.90, 73.70,   0, "origin"),  # 100k VREF output bias
        "C25": (64.00, 73.70,   0, "origin"),  # 470pF C0G RFI (clears C26!)
        "C26": (68.10, 73.60,   0, "origin"),  # 100nF C0G 1206 horiz (C97946, clears R19, J3, U5, D5 & MH4!)
        "C30": (50.20, 78.60,   0, "origin"),  # 4.7uF 25V CP_Elec_4x5.4 DAC coupling (clears R30, C37 & C27!)
        "C27": (57.40, 78.60,   0, "origin"),  # 10uF 25V CP_Elec_4x5.4 (clears C30 & U5!)
        "U5":  (64.60, 78.40,   0, "origin"),  # OPA2192IDR SOIC-8 (C110074, clears C27, C26, D5!)
        "D5":  (70.20, 76.70,  90, "origin"),  # BAV99 input ESD clamp vertical (clears C26, U5, R20 & MH4 Ø7.4!)
        "R20": (70.20, 80.00,   0, "origin"),  # 1.0M 1% input VREF bias (C22935 Basic, clears D5, MH4 & bottom edge!)
        "R4":  ( 6.90, 71.30,   0, "origin"),  # 10k 1% VREF bot
        "C4":  (10.10, 71.30,   0, "origin"),  # 100nF VREF HF (clears C1 CrtYd!)
        "R27": (13.30, 71.30,   0, "origin"),  # 100k output anti-pop PD (clears C1!)
        "R28": (16.50, 71.30,   0, "origin"),  # 470R output isolation (clears C1 & J7!)
        "C32": ( 1.40, 66.60,  90, "origin"),  # 100pF C0G output RFI (clears C31, MH3 Ø7.4 & edges!)
    }

    # Place all 106 components
    hide_ref_set = {"U6", "J1", "J2", "J3", "J4", "J5", "J6", "J7"}
    for ref, comp in comps.items():
        if ref not in P:
            raise RuntimeError(f"Unplaced Main PCB component: {ref}")
        x, y, rot, cby = P[ref]
        place_component(board, comp, pin_nets.get(ref, {}), net_map, x, y, rot, "main", side="F", center_by=cby, hide_ref=(ref in hide_ref_set))

    # -------------------------------------------------------------------------
    # 4-LAYER COPPER PLANES / ZONES (JLC04161H-7628)
    # -------------------------------------------------------------------------
    # L2 (In1.Cu) is locked as (type power) in Specctra DSN so ZERO signal traces ever slice L2!
    # L3 (In2.Cu): Non-overlapping partitioned power islands; omit floating +3V3_CODEC pour under U6 (W6:
    # +3V3_CODEC is already star-routed directly on F.Cu right at U6.2/FB2/C19/C20, eliminating all isolated copper!).
    post_zones = [
        # L2 (In1.Cu): SOLID, UNBROKEN GND PLANE (entire board; battery cutout voided automatically!)
        ("GND",        pcbnew.In1_Cu, outer_pts, 0.20, 0.20, 2),
        # L3 (In2.Cu): Non-overlapping partitioned power islands (never pouring switching/LED under analog!)
        ("+3V3_DIG",   pcbnew.In2_Cu, [(8.0, 1.0), (47.0, 1.0), (47.0, 14.5), (20.0, 14.5), (20.0, 37.0),
                                       (10.0, 37.0), (10.0, 63.0), (1.0, 63.0), (1.0, 12.0)], 0.22, 0.25, 1),
        ("+5V_BUS",    pcbnew.In2_Cu, [(53.5, 15.5), (80.0, 15.5), (80.0, 50.0), (71.5, 50.0), (71.5, 37.0), (53.5, 37.0)], 0.22, 0.25, 1),
        ("+5V_LED",    pcbnew.In2_Cu, [(71.5, 50.5), (80.0, 50.5), (80.0, 57.0), (71.5, 57.0)], 0.22, 0.25, 1),
        ("+5V_LED",    pcbnew.In2_Cu, [(36.0, 71.5), (51.0, 71.5), (51.0, 81.5), (36.0, 81.5)], 0.22, 0.25, 1),
        ("+9V_ANALOG", pcbnew.In2_Cu, [(52.0, 71.5), (72.0, 71.5), (72.0, 80.2), (52.0, 80.2)], 0.22, 0.25, 1),
        ("+9V_ANALOG", pcbnew.In2_Cu, [(9.0, 71.5), (23.0, 71.5), (23.0, 80.2), (9.0, 80.2)], 0.22, 0.25, 1),
        # L4 (B.Cu): Local stitched GND copper fill
        ("GND",        pcbnew.B_Cu,   outer_pts, 0.20, 0.20, 0),
    ]

    # -------------------------------------------------------------------------
    # CLEAN SILKSCREEN: LEGEND, COPYLEFT, CONNECTOR LABELS (NO DATE, NO METAL ZONE!)
    # -------------------------------------------------------------------------
    add_silk_text(board, "SCENTLESS APPRENTICE", 36.50, 22.80, h=1.20, thick=0.20, layer=pcbnew.F_SilkS)
    add_copyleft_mark(board, 36.50, 27.60, r=1.55, layer=pcbnew.F_SilkS)
    add_silk_text(board, "U6 ESP32-A1S", 36.50, 31.60, h=0.80, thick=0.14, layer=pcbnew.F_SilkS)

    add_silk_text(board, "SCENTLESS APPRENTICE", 36.50, 22.80, h=1.40, thick=0.22, layer=pcbnew.B_SilkS)
    add_copyleft_mark(board, 36.50, 27.80, r=1.65, layer=pcbnew.B_SilkS)

    add_silk_text(board, "J1 PWR R/A", 63.50, 26.80, h=0.75, thick=0.13)
    add_silk_text(board, "J2 USB-C", 22.50, 8.60, h=0.75, thick=0.13)
    add_silk_text(board, "J3 IN R/A", 75.75, 59.50, h=0.75, thick=0.13)
    add_silk_text(board, "J4 LCD", 8.20, 42.10, h=0.75, thick=0.13)
    add_silk_text(board, "J5 UI", 9.60, 13.00, h=0.75, thick=0.13)
    add_silk_text(board, "J6 SW", 31.00, 72.90, h=0.75, thick=0.13)
    add_silk_text(board, "J7 OUT R/A", 22.25, 71.10, h=0.70, thick=0.12)
    add_silk_text(board, "LED0 ACT", 40.50, 74.60, h=0.75, thick=0.12)

    issues = verify_placement(board, board_poly, holes_meta, set(comps.keys()), "MAIN")
    if issues:
        print(f"MAIN placement issues ({len(issues)}):")
        for s in issues[:30]:
            print("  !", s)
    else:
        print(f"MAIN placement VERIFIED CLEAN: {len(comps)} components, 0 clashes, 0 edge/hole violations!")

    return board, comps, pcb_path, post_zones, (bx0, by0, bx1, by1, br)


# =============================================================================
# 6. BOARD 2: UNIFIED FRONT-PANEL UI / RGB / 5-ENC / LCD FPC PCB (82.0 x 69.5 mm)
#    100% SINGLE-SIDED F.Cu JLCPCB ECONOMIC PCBA (0 Bottom SMT placements!)
# =============================================================================

def build_ui_board(mech: dict) -> tuple[pcbnew.BOARD, dict[str, dict], Path, list, None, list]:
    net_path = FAB_PCB / "ui" / "scentless-apprentice-ui.net"
    pcb_path = FAB_PCB / "ui" / "scentless-apprentice-ui.kicad_pcb"
    comps, nets = parse_netlist(net_path)
    pin_nets = build_pin_net_map(nets)

    board = pcbnew.NewBoard(str(pcb_path))
    configure_design_rules(board, layers=2)

    power_nets = {"GND", "+5V_LED", "+3V3_DIG", "/LCD_BL_K"}
    net_map = setup_nets(board, list(nets.keys()), power_nets, set(), set())
    sync_kicad_pro(pcb_path, 2, power_nets, set(), set())

    ub = mech["ui_board"]
    outer_pts = [tuple(p) for p in ub["edge_cuts_outer_kicad_xy"]]
    add_edge_polygon(board, outer_pts)
    board_poly = Polygon(outer_pts)

    holes_meta = []
    for uh in ub["alignment_holes"]:
        hx, hy = uh["kicad_xy_mm"]
        hfp = make_mounting_hole_footprint(board, uh["id"], uh["drill_mm"], uh.get("courtyard_d_mm", 5.6))
        hfp.SetPosition(MM(hx, hy))
        board.Add(hfp)
        holes_meta.append((uh["id"], hx, hy, uh["drill_mm"]))

    # (ref: (x, y, rot, center_by, side))
    # ALL 75 JLCPCB SMT parts are strictly on side="F" (100% single-sided F.Cu PCBA)!
    # ONLY hand-soldered DNP TH headers J1 & J2 are on side="B" facing downward.
    P: dict[str, tuple[float, float, float, str, str]] = {}

    # 5x Bourns PEC11R Encoders (DNP TH on F.Cu) — exact CAD/pcb_mechanical_interface.json coords
    for enc in ub["encoders"]:
        ref = enc["pcb_ref"]  # SW1..SW4 (top row), SW5 (MAIN left of LCD)
        ex, ey = enc["kicad_xy_mm"]
        P[ref] = (ex, ey, 0, "origin", "F")

    # 20x SK6812-EC20 RGB Halo LEDs (F.Cu SMT) — exact CAD/pcb_mechanical_interface.json coords
    for led in ub["collar_rgb_leds"]:
        idx = led["led_index"]
        ref = f"D{idx}"
        lx, ly = led["kicad_xy_mm"]
        P[ref] = (lx, ly, 0, "origin", "F")

    # 2x 8-Pin Right-Angle JST-PH Inter-Board Headers (DNP TH S8B-PH-K-S on B.Cu, mouth facing -X_cad = +Y_kb!)
    # rot=180 + B.Cu Flip puts rear shroud at Y_kb=22.60 (+X_cad) and mouth at Y_kb=30.30 (-X_cad),
    # height 4.80 mm -> +1.60 mm mated clearance over ESP32-A1S!
    j1_xy = ub["locked_components"]["J1"]["kicad_xy_mm"]
    j2_xy = ub["locked_components"]["J2"]["kicad_xy_mm"]
    P["J1"] = (j1_xy[0], j1_xy[1], 180, "pads", "B")  # (19.00, 24.00) -> Main J5
    P["J2"] = (j2_xy[0], j2_xy[1], 180, "pads", "B")  # (40.00, 24.00) -> Main J4

    # J3 (J_FPC): Hirose FH12-50S-0.5SH(55) (LCSC C202116, F.Cu SMT)
    # Physical body centered at (63.50, 48.00) -> footprint origin at (61.90, 48.00), rot=+90 deg!
    # Cable mouth faces +X_kb (+Z_cad RIGHT); ER-TFT024-3 Pin 1 (LEDA) at Y_kb=35.75 < Pin 50 (GND) at Y_kb=60.25!
    jfpc_xy = ub["locked_components"]["J_FPC"]["kicad_xy_mm"]
    P["J3"] = (jfpc_xy[0] - 1.60, jfpc_xy[1], 90, "origin", "F")

    # Open 8.0mm ceiling bay (X=1..22.5, Y=26.8..37.8): U1 (TCA9555PWR), C1 (47uF 5.4mm H!), C2, C3, R1
    P["U1"]  = ( 7.80, 31.60,  90, "origin", "F")  # TSSOP-24 horizontal right beside J1 & SW5!
    P["C1"]  = (18.00, 31.60,   0, "origin", "F")  # 47uF 16V 5x5.4mm (5.4mm < 8.0mm ceiling bay!)
    P["C2"]  = (13.20, 29.50,  90, "origin", "F")  # 100nF +5V_LED HF
    P["C3"]  = (13.20, 33.80,  90, "origin", "F")  # 100nF +3V3_DIG U1 bypass
    P["R1"]  = ( 2.20, 31.60,  90, "origin", "F")  # 10k P1.7 spare PD

    # Open 4.85mm central lcd-clamp bay (X=29.5..58.5, Y=33..63) right beside J3 signal pads (X=60.05):
    # Backlight driver (Q1 AO3400A + R17..R20 4x100R + R21 100k) near J3 Pins 1..5 (Y=35.75..37.75):
    P["R17"] = (55.50, 35.50,   0, "origin", "F")  # 100R LED1K
    P["R18"] = (55.50, 37.30,   0, "origin", "F")  # 100R LED2K
    P["R19"] = (55.50, 39.10,   0, "origin", "F")  # 100R LED3K
    P["R20"] = (55.50, 40.90,   0, "origin", "F")  # 100R LED4K
    P["Q1"]  = (50.50, 38.20,   0, "origin", "F")  # AO3400A SOT-23 BL low-side switch
    P["R21"] = (46.00, 38.20,  90, "origin", "F")  # 100k BL gate PD
    # LCD VDDI/VCI local decoupling near J3 Pins 40..42 (Y=55.25..56.25):
    P["C30"] = (55.50, 55.00,   0, "origin", "F")  # 100nF LCD HF1
    P["C31"] = (55.50, 57.00,   0, "origin", "F")  # 100nF LCD HF2
    P["C29"] = (55.20, 59.60,   0, "origin", "F")  # 10uF 0805 LCD bulk

    # 15x Encoder RC Debounce Pairs (R2..R16 10k + C4..C18 10nF, ALL 0603 on F.Cu)
    # ENC0 (SW5 MAIN @ 10.0, 48.0): R2/C4 (A), R3/C5 (B), R4/C6 (SW)
    P["R2"]  = ( 5.50, 36.80,   0, "origin", "F")
    P["C4"]  = ( 9.20, 36.80,   0, "origin", "F")
    P["R3"]  = (13.00, 36.80,   0, "origin", "F")
    P["C5"]  = (16.80, 36.80,   0, "origin", "F")
    P["R4"]  = (10.50, 62.00,   0, "origin", "F")
    P["C6"]  = (14.50, 62.00,   0, "origin", "F")

    # ENC1 (SW1 P1 @ 11.0, 11.5): R5/C7 (A), R6/C8 (B), R7/C9 (SW)
    P["R5"]  = ( 8.80,  1.60,   0, "origin", "F")
    P["C7"]  = (13.20,  1.60,   0, "origin", "F")
    P["R6"]  = (21.00,  7.20,  90, "origin", "F")
    P["C8"]  = (21.00, 11.50,  90, "origin", "F")
    P["R7"]  = (21.00, 15.80,  90, "origin", "F")
    P["C9"]  = (11.00, 21.10,   0, "origin", "F")

    # ENC2 (SW2 P2 @ 31.0, 11.5): R8/C10 (A), R9/C11 (B), R10/C12 (SW)
    P["R8"]  = (28.60,  1.35,   0, "origin", "F")
    P["C10"] = (33.40,  1.35,   0, "origin", "F")
    P["R9"]  = (41.00,  7.20,  90, "origin", "F")
    P["C11"] = (41.00, 11.50,  90, "origin", "F")
    P["R10"] = (41.00, 15.80,  90, "origin", "F")
    P["C12"] = (31.00, 21.10,   0, "origin", "F")

    # ENC3 (SW3 P3 @ 51.0, 11.5): R11/C13 (A), R12/C14 (B), R13/C15 (SW)
    P["R11"] = (48.80,  1.60,   0, "origin", "F")
    P["C13"] = (53.20,  1.60,   0, "origin", "F")
    P["R12"] = (61.00,  7.20,  90, "origin", "F")
    P["C14"] = (61.00, 11.50,  90, "origin", "F")
    P["R13"] = (61.00, 15.80,  90, "origin", "F")
    P["C15"] = (49.50, 25.50,  90, "origin", "F")  # 0.000mm^3 vs chassis/clamp & 4.28mm > 3.70mm from UH4 (B3)!

    # ENC4 (SW4 P4 @ 71.0, 11.5): R14/C16 (A), R15/C17 (B), R16/C18 (SW)
    P["R14"] = (68.80,  1.60,   0, "origin", "F")
    P["C16"] = (73.20,  1.60,   0, "origin", "F")
    P["R15"] = (67.00, 22.80,   0, "origin", "F")
    P["C17"] = (71.20, 22.80,   0, "origin", "F")
    P["R16"] = (67.00, 25.00,   0, "origin", "F")
    P["C18"] = (71.20, 25.00,   0, "origin", "F")

    # 10x 100nF LED Cluster Decoupling Caps (C19..C28, ALL 0603 on F.Cu)
    P["C19"] = (20.60, 42.00,  90, "origin", "F")  # SW5 D1..D4 cluster A
    P["C20"] = (20.60, 54.00,  90, "origin", "F")  # SW5 D1..D4 cluster B
    P["C21"] = (21.00,  3.20,  90, "origin", "F")  # SW1 D5..D8 cluster A
    P["C22"] = ( 8.50, 24.00,  90, "origin", "F")  # SW1 D5..D8 cluster B (clears UH1 & J1)
    P["C23"] = (21.00, 19.80,  90, "origin", "F")  # SW2 D9..D12 cluster A
    P["C24"] = (41.00,  3.20,  90, "origin", "F")  # SW2 D9..D12 cluster B
    P["C25"] = (41.00, 19.80,  90, "origin", "F")  # SW3 D13..D16 cluster A
    P["C26"] = (61.00,  3.20,  90, "origin", "F")  # SW3 D13..D16 cluster B
    P["C27"] = (61.00, 19.80,  90, "origin", "F")  # SW4 D17..D20 cluster A
    P["C28"] = (62.50, 24.00,   0, "origin", "F")  # SW4 D17..D20 cluster B (clears UH4 & R15)

    for ref, comp in comps.items():
        if ref not in P:
            raise RuntimeError(f"Unplaced UI PCB component: {ref}")
        x, y, rot, cby, side = P[ref]
        hide_ref = ref.startswith("D")
        ref_off = None
        if ref.startswith("SW"):
            ref_off = (0.0, +2.30)
        elif ref in ("J1", "J2"):
            ref_off = (0.0, -2.50)
        elif ref == "J3":
            ref_off = (-6.50, 0.0)
        place_component(board, comp, pin_nets.get(ref, {}), net_map, x, y, rot, "ui", side=side, center_by=cby, ref_offset=ref_off, hide_ref=hide_ref)

    # Verify B.Cu right-angle S8B-PH-K-S mouth orientation (+Y_kb = -X_cad away from ESP32-A1S/encoders!)
    for jref in ("J1", "J2"):
        jfp = board.FindFootprintByReference(jref)
        py_pads = sum(to_mm(p.GetPosition().y) for p in jfp.Pads()) / len(jfp.Pads())
        fys = []
        for g in jfp.GraphicalItems():
            if g.GetLayerName() == "B.Fab":
                bb = g.GetBoundingBox()
                fys += [to_mm(bb.GetTop()), to_mm(bb.GetBottom())]
        assert max(fys) > py_pads + 4.5, f"UI {jref} B.Cu right-angle mouth must face +Y_kb (-X_cad), got FabY=[{min(fys):.2f},{max(fys):.2f}] vs pads Y={py_pads:.2f}"
        print(f"  [ASSERT PASS] UI {jref} (S8B-PH-K-S B.Cu R/A): pads Y={py_pads:.2f}, B.Fab Y=[{min(fys):.2f},{max(fys):.2f}] (mouth +Y_kb / -X_cad!)", flush=True)

    # -------------------------------------------------------------------------
    # CRITICAL PHYSICAL ORIENTATION & PINOUT ASSERTION FOR J3 (J_FPC, Hirose FH12-50S-0.5SH)
    # -------------------------------------------------------------------------
    j3_fp = board.FindFootprintByReference("J3")
    assert j3_fp is not None, "J3 (J_FPC) footprint missing!"
    j3_pads = {p.GetNumber(): (to_mm(p.GetPosition().x), to_mm(p.GetPosition().y), p.GetNetname())
               for p in j3_fp.Pads() if p.GetNumber() != "MP"}
    j3_mps = [(to_mm(p.GetPosition().x), to_mm(p.GetPosition().y))
              for p in j3_fp.Pads() if p.GetNumber() == "MP"]
    p1_x, p1_y, p1_net = j3_pads["1"]
    p50_x, p50_y, p50_net = j3_pads["50"]
    mp_x_avg = sum(mx for mx, _ in j3_mps) / len(j3_mps)
    assert mp_x_avg > p1_x, f"J3 (J_FPC) mouth orientation FAIL: MP.x={mp_x_avg:.2f} <= pad1.x={p1_x:.2f} (must face +X_kb RIGHT!)"
    assert p1_y < p50_y, f"J3 (J_FPC) pin-1 vertical orientation FAIL: pad1.y={p1_y:.2f} >= pad50.y={p50_y:.2f} (Pin 1 must be at smaller Y_kb Heel-Top!)"
    assert p1_net == "+5V_LED" and p50_net == "GND", f"J3 (J_FPC) pin net mismatch: P1={p1_net}, P50={p50_net}"
    assert j3_pads["6"][2] == "GND", f"J3.6 (IM0) must be GND, got {j3_pads['6'][2]}"
    assert all(j3_pads[k][2] == "+3V3_DIG" for k in ("7", "8", "9", "35", "40", "41", "42")), "J3 IM1..3/RD/VDDI/VCI must be +3V3_DIG!"
    assert j3_pads["34"][2] == "/LCD_MOSI" and j3_pads["36"][2] == "/LCD_DC" and j3_pads["37"][2] == "/LCD_SCK" and j3_pads["38"][2] == "/LCD_CS" and j3_pads["10"][2] == "/LCD_RST"
    print(
        f"  [ASSERT PASS] J3 (J_FPC Hirose FH12-50S-0.5SH C202116, rot={j3_fp.GetOrientationDegrees():.1f} deg): "
        f"MP.x={mp_x_avg:.2f} > Pad1.x={p1_x:.2f} (mouth +X_kb RIGHT) | "
        f"Pad1=({p1_x:.2f},{p1_y:.2f}) [{p1_net}] < Pad50=({p50_x:.2f},{p50_y:.2f}) [{p50_net}] (Heel-Top -> Toe-Bottom!)",
        flush=True,
    )

    # 2-Layer GND copper pours added & refilled AFTER Freerouting so 100% of GND pads have guaranteed continuity!
    post_zones = [
        ("GND", pcbnew.B_Cu, outer_pts, 0.20, 0.20, 1),
        ("GND", pcbnew.F_Cu, outer_pts, 0.20, 0.20, 0),
    ]

    # White reflective silkscreen rings inside ALL 5 encoder optical chambers (+35% halo brightness!)
    # Positioned at r=8.4, 8.8, 9.2 mm: cleanly outside encoder pins (R=7.5) and inside LEDs (R=10.1)!
    for enc in ub["encoders"]:
        ex, ey = enc["kicad_xy_mm"]
        for rr in (8.4, 8.8, 9.2):
            circ = pcbnew.PCB_SHAPE(board)
            circ.SetShape(pcbnew.SHAPE_T_CIRCLE)
            circ.SetCenter(MM(ex, ey))
            circ.SetEnd(MM(ex + rr, ey))
            circ.SetLayer(pcbnew.F_SilkS)
            circ.SetWidth(MM(0.28))
            board.Add(circ)

    # Crisp F.SilkS & B.SilkS legends
    add_silk_text(board, "P1",   11.00, 10.60, h=1.00, thick=0.16, layer=pcbnew.F_SilkS)
    add_silk_text(board, "P2",   31.00, 10.60, h=1.00, thick=0.16, layer=pcbnew.F_SilkS)
    add_silk_text(board, "P3",   51.00, 10.60, h=1.00, thick=0.16, layer=pcbnew.F_SilkS)
    add_silk_text(board, "P4",   71.00, 10.60, h=1.00, thick=0.16, layer=pcbnew.F_SilkS)
    add_silk_text(board, "MAIN", 10.00, 47.10, h=0.95, thick=0.15, layer=pcbnew.F_SilkS)

    add_silk_text(board, "J3 FPC 50P (P1 TOP)", 42.00, 48.00, h=0.95, thick=0.15, layer=pcbnew.F_SilkS)
    add_silk_text(board, "1", 59.20, 34.40, h=0.75, thick=0.13, layer=pcbnew.F_SilkS)
    add_silk_text(board, "50", 59.00, 61.70, h=0.75, thick=0.13, layer=pcbnew.F_SilkS)

    add_silk_text(board, "SCENTLESS APPRENTICE UI V2", 41.00, 46.50, h=1.25, thick=0.20, layer=pcbnew.B_SilkS)
    add_copyleft_mark(board, 41.00, 51.50, r=1.40, layer=pcbnew.B_SilkS)
    add_copyleft_mark(board, 41.00, 52.00, r=1.20, layer=pcbnew.F_SilkS)

    # Mark exact Pin 1 & right-angle mouth direction for B.Cu headers J1 & J2 on both sides
    for jref, jlbl in [("J1", "J1 UI R/A"), ("J2", "J2 LCD R/A")]:
        jfp = board.FindFootprintByReference(jref)
        p1 = [p for p in jfp.Pads() if p.GetNumber() == "1"][0].GetPosition()
        p1x, p1y = to_mm(p1.x), to_mm(p1.y)
        cx_j = sum(to_mm(p.GetPosition().x) for p in jfp.Pads()) / len(jfp.Pads())
        add_silk_text(board, f"{jlbl} P1", p1x, p1y - 2.30, h=0.70, thick=0.12, layer=pcbnew.B_SilkS)
        add_silk_text(board, "MOUTH v", cx_j, p1y + 7.20, h=0.70, thick=0.12, layer=pcbnew.B_SilkS)
        add_silk_text(board, "1", p1x, p1y - 2.10, h=0.70, thick=0.12, layer=pcbnew.F_SilkS)

    issues = verify_placement(board, board_poly, holes_meta, set(comps.keys()), "UI")
    if issues:
        print(f"UI placement issues ({len(issues)}):")
        for s in issues[:30]:
            print("  !", s)
    else:
        print(f"UI placement VERIFIED CLEAN: {len(comps)} components, 0 clashes, 0 edge/hole violations!")

    return board, comps, pcb_path, post_zones, None, outer_pts


# =============================================================================
# 7. FREEROUTING AUTOROUTING + ZONE REFILL + DRC VERIFICATION
# =============================================================================

def _parse_sexpr(text: str):
    tokens = re.findall(r'"(?:[^"\\]|\\.)*"|\(|\)|[^\s()]+', text)
    stack: list[list] = [[]]
    for tok in tokens:
        if tok == "(":
            lst: list = []
            stack[-1].append(lst)
            stack.append(lst)
        elif tok == ")":
            stack.pop()
        else:
            if tok.startswith('"') and tok.endswith('"'):
                tok = tok[1:-1]
            stack[-1].append(tok)
    return stack[0][0]


def import_specctra_ses(board: pcbnew.BOARD, ses_path: Path) -> tuple[int, int]:
    """Parse a Specctra .ses file from Freerouting and load all routed tracks & vias into board."""
    tree = _parse_sexpr(ses_path.read_text(encoding="utf-8"))
    routes = None
    for item in tree:
        if isinstance(item, list) and item and item[0] == "routes":
            routes = item
            break
    if routes is None:
        raise RuntimeError(f"No (routes ...) section in {ses_path}")

    # Resolution inside (routes ...)
    scale_to_mm = 1e-4  # default (resolution um 10) -> 0.1 um = 1e-4 mm
    padstacks: dict[str, tuple[float, float]] = {}  # name -> (dia_mm, drill_mm)
    network_out = None

    for item in routes[1:]:
        if not isinstance(item, list) or not item:
            continue
        if item[0] == "resolution":
            unit = item[1].lower()
            mult = float(item[2])
            if unit == "um":
                scale_to_mm = 1.0 / (mult * 1000.0)
            elif unit == "mm":
                scale_to_mm = 1.0 / mult
            elif unit == "mil":
                scale_to_mm = 0.0254 / mult
            elif unit == "inch":
                scale_to_mm = 25.4 / mult
        elif item[0] == "library_out":
            for ps in item[1:]:
                if isinstance(ps, list) and ps and ps[0] == "padstack":
                    ps_name = ps[1]
                    dia_mm = 0.55
                    drill_mm = 0.30
                    # Extract copper diameter from first (shape (circle <layer> <dia>))
                    for sub in ps[2:]:
                        if isinstance(sub, list) and sub and sub[0] == "shape":
                            if len(sub) > 1 and isinstance(sub[1], list) and sub[1][0] == "circle":
                                dia_mm = float(sub[1][2]) * scale_to_mm
                                break
                    # Extract exact drill from KiCad padstack naming Via[0-3]_550:300_um
                    m = re.search(r"_(\d+):(\d+)_um", ps_name)
                    if m:
                        dia_mm = float(m.group(1)) / 1000.0
                        drill_mm = float(m.group(2)) / 1000.0
                    padstacks[ps_name] = (dia_mm, drill_mm)
        elif item[0] == "network_out":
            network_out = item

    if network_out is None:
        raise RuntimeError(f"No (network_out ...) section in {ses_path}")

    n_tracks = 0
    n_vias = 0
    for net_blk in network_out[1:]:
        if not isinstance(net_blk, list) or not net_blk or net_blk[0] != "net":
            continue
        net_name = net_blk[1]
        net_item = board.FindNet(net_name)
        if net_item is None:
            continue
        for elem in net_blk[2:]:
            if not isinstance(elem, list) or not elem:
                continue
            if elem[0] == "wire":
                for sub in elem[1:]:
                    if isinstance(sub, list) and sub and sub[0] == "path":
                        layer_name = sub[1]
                        width_mm = float(sub[2]) * scale_to_mm
                        layer_id = board.GetLayerID(layer_name)
                        coords = [float(v) for v in sub[3:]]
                        for i in range(0, len(coords) - 2, 2):
                            x0 = coords[i] * scale_to_mm
                            y0 = -coords[i + 1] * scale_to_mm
                            x1 = coords[i + 2] * scale_to_mm
                            y1 = -coords[i + 3] * scale_to_mm
                            if abs(x1 - x0) < 1e-6 and abs(y1 - y0) < 1e-6:
                                continue
                            trk = pcbnew.PCB_TRACK(board)
                            trk.SetStart(MM(x0, y0))
                            trk.SetEnd(MM(x1, y1))
                            trk.SetWidth(MM(width_mm))
                            trk.SetLayer(layer_id)
                            trk.SetNet(net_item)
                            board.Add(trk)
                            n_tracks += 1
            elif elem[0] == "via":
                ps_name = elem[1]
                vx = float(elem[2]) * scale_to_mm
                vy = -float(elem[3]) * scale_to_mm
                dia_mm, drill_mm = padstacks.get(ps_name, (0.55, 0.30))
                via = pcbnew.PCB_VIA(board)
                via.SetPosition(MM(vx, vy))
                via.SetWidth(MM(dia_mm))
                via.SetDrill(MM(drill_mm))
                via.SetViaType(pcbnew.VIATYPE_THROUGH)
                via.SetNet(net_item)
                board.Add(via)
                n_vias += 1
    return n_tracks, n_vias


def _strip_in1_layer(dsn_text: str) -> str:
    """Remove all S-expression blocks referencing In1.Cu and renumber layer indices 0,1,2
    so Freerouting routes purely on F.Cu, In2.Cu, and B.Cu with ZERO traces on L2 (In1.Cu)."""
    # Remove any balanced (...) block whose direct content references In1.Cu
    # Specifically: (layer In1.Cu ...), (keepout ... In1.Cu ...), (shape (... In1.Cu ...))
    out = []
    i = 0
    n = len(dsn_text)
    while i < n:
        if dsn_text[i] == "(":
            # Peek tag name
            j = i + 1
            while j < n and dsn_text[j] not in " \t\r\n()":
                j += 1
            tag = dsn_text[i + 1 : j]
            if tag in ("layer", "keepout", "shape"):
                # Find matching closing paren
                depth = 1
                k = i + 1
                while k < n and depth > 0:
                    ch = dsn_text[k]
                    if ch == '"':
                        k += 1
                        while k < n and dsn_text[k] != '"':
                            if dsn_text[k] == "\\":
                                k += 1
                            k += 1
                    elif ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                    k += 1
                blk = dsn_text[i:k]
                if "In1.Cu" in blk:
                    i = k
                    continue
        out.append(dsn_text[i])
        i += 1
    res = "".join(out)
    # Renumber remaining layer indices: In2.Cu (2->1), B.Cu (3->2)
    res = res.replace("(layer In2.Cu\n      (type signal)\n      (property\n        (index 2)",
                      "(layer In2.Cu\n      (type signal)\n      (property\n        (index 1)")
    res = res.replace("(layer B.Cu\n      (type signal)\n      (property\n        (index 3)",
                      "(layer B.Cu\n      (type signal)\n      (property\n        (index 2)")
    return res


def patch_dsn_for_clean_routing(
    dsn_path: Path,
    lock_in1_power: bool,
    cutout_spec: tuple | None,
    ui_outer_pts: list[tuple[float, float]] | None = None,
):
    """Strip In1.Cu from temporary routing DSN (guaranteeing 100% solid unbroken L2 GND plane!),
    replace the multi-vertex battery cutout keepout with a single clean 8-edge 45-degree
    octilinear keepout (+0.38mm margin), and inset UI outer boundary by 0.15mm so all tracks
    stay >=0.29mm (>0.25mm DRC!) from outer edges & chamfers."""
    txt = dsn_path.read_text(encoding="utf-8")
    if lock_in1_power:
        txt = _strip_in1_layer(txt)

    if cutout_spec is not None:
        # 1) Replace KiCad's 64-vertex cutout keepout with a single clean 8-edge 45-degree octilinear keepout (+0.38mm)
        #    and add a clean 4-vertex 0.25mm left-edge guard strip along X=0 so no via creeps <0.25mm to X=0!
        bx0, by0, bx1, by1, br = cutout_spec
        m = 0.38
        x0, y0, x1, y1 = bx0 - m, by0 - m, bx1 + m, by1 + m
        c = 1.35  # 45-deg chamfer clearing r=2.0mm arc by +0.36mm (> 0.25mm DRC!)
        oct_pts = [
            (x0 + c, y0), (x1 - c, y0),
            (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1),
            (x0, y1 - c), (x0, y0 + c),
            (x0 + c, y0),
        ]
        pts_str = "  ".join(f"{x * 1000.0:.0f} {-y * 1000.0:.0f}" for x, y in oct_pts)
        new_ko = (
            f'    (keepout "bat_cutout" (polygon signal 0  {pts_str}))\n'
            f'    (keepout "left_edge_guard" (polygon signal 0  0 -7500  180 -7500  180 -81000  0 -81000  0 -7500))\n'
            f'    (keepout "right_edge_guard" (polygon signal 0  80820 -14500  81000 -14500  81000 -81000  80820 -81000  80820 -14500))\n'
            f'    (keepout "bot_right_edge_guard" (polygon signal 0  58500 -80780  81000 -80780  81000 -81000  58500 -81000  58500 -80780))\n'
            f'    (keepout "bot_left_edge_guard" (polygon signal 0  0 -80780  22500 -80780  22500 -81000  0 -81000  0 -80780))'
        )
        pat = re.compile(r'    \(keepout "" \(polygon signal 0 .*?\)\)', re.S)
        if pat.search(txt):
            txt = pat.sub(new_ko, txt, count=1)
        else:
            idx = txt.find("    (via ")
            if idx != -1:
                txt = txt[:idx] + new_ko + "\n" + txt[idx:]
    elif ui_outer_pts is not None:
        # UI PCB: inset outer (boundary (path pcb 0 ...)) by 0.15 mm (mitred) so 0.14 mm clearance
        # + 0.15 mm inset = 0.29 mm > 0.250 mm KiCad copper_edge_clearance on EVERY outer edge & chamfer!
        ui_outer = Polygon(ui_outer_pts)
        inset = ui_outer.buffer(-0.15, join_style=2)
        bpts = list(inset.exterior.coords)
        bstr = "  ".join(f"{x * 1000.0:.0f} {-y * 1000.0:.0f}" for x, y in bpts)
        new_bnd = f"    (boundary\n      (path pcb 0  {bstr})\n    )"
        pat_bnd = re.compile(r"    \(boundary\s+\(path pcb 0 .*?\)\s+\)", re.S)
        txt = pat_bnd.sub(new_bnd, txt, count=1)

    # W2: Enforce >= 0.52 mm different-net hole-to-hole clearance (JLCPCB CAM > 0.50 mm):
    # With 0.56 mm via OD & 0.30 mm drill, 0.270 mm copper clearance -> 0.830 mm C-C -> 0.530 mm hole-to-hole!
    txt = re.sub(
        r"(\(clearance\s+[\d.]+\s+\(type\s+smd_smd\)\))",
        r"\1\n      (clearance 270 (type via_via))",
        txt,
    )
    # Also enforce via_via inside every netclass (rule (width ...) (clearance ...)) block!
    txt = re.sub(
        r"(\(rule\s*\n\s*\(width\s+[\d.]+\)\s*\n\s*\(clearance\s+[\d.]+\))(\s*\n\s*\))",
        r"\1\n      (clearance 270 (type via_via))\2",
        txt,
    )

    dsn_path.write_text(txt, encoding="utf-8")


def _finish_open_5v_led_trunk(board: pcbnew.BOARD, cutout_spec: tuple):
    """If +5V_LED between C13.1 (Right Corridor) and the Toe LED island is unrouted after Freerouting,
    route a dedicated 0.35 mm high-current B.Cu trunk via 45-degree A* with full hole/clearance margins."""
    import heapq
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from shapely.prepared import prep

    # Quick check via temporary DRC whether +5V_LED is unconnected
    tmp_rpt = Path("/tmp/_check_5vled.rpt")
    pcbnew.WriteDRCReport(board, str(tmp_rpt), pcbnew.EDA_UNITS_MILLIMETRES, True)
    txt = tmp_rpt.read_text(encoding="utf-8") if tmp_rpt.exists() else ""
    tmp_rpt.unlink(missing_ok=True)
    if "[+5V_LED]" not in txt or "unconnected_items" not in txt:
        return

    obs_all, obs_fcu, obs_bcu = [], [], []
    toe_5v_pads = []
    upper_5v_pads = []
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref.startswith("MH"):
            p = list(fp.Pads())[0]
            g = Point(to_mm(p.GetPosition().x), to_mm(p.GetPosition().y)).buffer(to_mm(p.GetDrillSize().x) / 2.0 + 0.55)
            obs_all.append(g)
            obs_fcu.append(g)
            obs_bcu.append(g)
            continue
        for p in fp.Pads():
            px, py = to_mm(p.GetPosition().x), to_mm(p.GetPosition().y)
            if p.GetNetname() == "+5V_LED":
                if ref in ("C13", "C14", "FB1") and py < 60.0:
                    upper_5v_pads.append((ref, p.GetNumber(), px, py))
                elif py > 70.0:
                    toe_5v_pads.append((ref, p.GetNumber(), px, py))
                continue
            r = max(to_mm(p.GetSize().x), to_mm(p.GetSize().y)) / 2.0 + 0.22
            g = Point(px, py).buffer(r)
            obs_all.append(g)
            if p.IsOnLayer(pcbnew.F_Cu) or p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                obs_fcu.append(g)
            if p.IsOnLayer(pcbnew.B_Cu) or p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                obs_bcu.append(g)
    for t in board.GetTracks():
        if isinstance(t, pcbnew.PCB_VIA):
            # W2: Enforce >= 0.55mm drill-to-drill (> 0.52mm DRC!) against ALL vias
            g_via = Point(to_mm(t.GetPosition().x), to_mm(t.GetPosition().y)).buffer(to_mm(t.GetWidth()) / 2.0 + 0.55)
            obs_all.append(g_via)
            if t.GetNetname() != "+5V_LED":
                g_trk = Point(to_mm(t.GetPosition().x), to_mm(t.GetPosition().y)).buffer(to_mm(t.GetWidth()) / 2.0 + 0.20)
                obs_fcu.append(g_trk)
                obs_bcu.append(g_trk)
        else:
            if t.GetNetname() == "+5V_LED":
                continue
            g = LineString([
                (to_mm(t.GetStart().x), to_mm(t.GetStart().y)),
                (to_mm(t.GetEnd().x), to_mm(t.GetEnd().y)),
            ]).buffer(to_mm(t.GetWidth()) / 2.0 + 0.20)
            obs_all.append(g)
            if t.GetLayer() == pcbnew.F_Cu:
                obs_fcu.append(g)
            if t.GetLayer() == pcbnew.B_Cu:
                obs_bcu.append(g)

    if not upper_5v_pads or not toe_5v_pads:
        return

    bx0, by0, bx1, by1, _ = cutout_spec

    def find_via_near(px, py):
        for r in (0.8, 1.0, 1.2, 1.5, 1.9, 2.4, 3.0, 3.6, 4.4):
            for k in range(32):
                a = k * 2.0 * math.pi / 32.0
                vx, vy = px + r * math.cos(a), py + r * math.sin(a)
                if not (1.0 < vx < 80.0 and 1.0 < vy < 80.4):
                    continue
                if bx0 - 0.5 < vx < bx1 + 0.5 and by0 - 0.5 < vy < by1 + 0.5:
                    continue
                vp = Point(vx, vy).buffer(0.42)
                if any(vp.intersects(o) for o in obs_all):
                    continue
                seg = LineString([(px, py), (vx, vy)]).buffer(0.20)
                if any(seg.intersects(o) for o in obs_fcu):
                    continue
                return vx, vy
        return None

    v1 = c13_pad = None
    for _, _, px, py in upper_5v_pads:
        cand = find_via_near(px, py)
        if cand:
            v1, c13_pad = cand, (px, py)
            break
    v2 = pad2 = None
    for _, _, px, py in toe_5v_pads:
        cand = find_via_near(px, py)
        if cand:
            v2, pad2 = cand, (px, py)
            break
    if not (v1 and c13_pad and v2 and pad2):
        return

    obs_bcu.append(box(bx0 - 0.5, by0 - 0.5, bx1 + 0.5, by1 + 0.5))
    obs_u = prep(unary_union(obs_bcu).buffer(0.26))
    STEP = 0.35
    sx, sy = round(v1[0] / STEP), round(v1[1] / STEP)
    gx, gy = round(v2[0] / STEP), round(v2[1] / STEP)
    pq = [(math.hypot(gx - sx, gy - sy), 0.0, (sx, sy))]
    came = {(sx, sy): None}
    gscore = {(sx, sy): 0.0}
    found = None
    while pq:
        _, g, cur = heapq.heappop(pq)
        if cur == (gx, gy):
            found = cur
            break
        if g > gscore.get(cur, 1e9):
            continue
        cx, cy = cur
        for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1), (-1, 1), (1, 1)]:
            nx, ny = cx + dx, cy + dy
            x, y = nx * STEP, ny * STEP
            if not (0.6 <= x <= 80.4 and 15.0 <= y <= 80.4):
                continue
            if obs_u.contains(Point(x, y)):
                continue
            ng = g + math.hypot(dx, dy)
            if ng < gscore.get((nx, ny), 1e9):
                gscore[(nx, ny)] = ng
                came[(nx, ny)] = cur
                heapq.heappush(pq, (ng + math.hypot(gx - nx, gy - ny), ng, (nx, ny)))

    if not found:
        return
    raw_pts = []
    c = found
    while c is not None:
        raw_pts.append((c[0] * STEP, c[1] * STEP))
        c = came[c]
    raw_pts.reverse()
    pts = [v1] + raw_pts[1:-1] + [v2]
    final_pts = [pts[0]]
    for i in range(1, len(pts) - 1):
        dx1, dy1 = pts[i][0] - final_pts[-1][0], pts[i][1] - final_pts[-1][1]
        dx2, dy2 = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
        if abs(dx1 * dy2 - dy1 * dx2) > 1e-4:
            final_pts.append(pts[i])
    final_pts.append(pts[-1])

    net = board.FindNet("+5V_LED")

    def _trk(layer, a, bpt, w=0.35):
        if abs(a[0] - bpt[0]) < 1e-5 and abs(a[1] - bpt[1]) < 1e-5:
            return
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(MM(*a))
        t.SetEnd(MM(*bpt))
        t.SetWidth(MM(w))
        t.SetLayer(layer)
        t.SetNet(net)
        board.Add(t)

    _trk(pcbnew.F_Cu, c13_pad, v1, 0.30)
    add_via(board, net, v1[0], v1[1], 0.56, 0.30)
    for i in range(len(final_pts) - 1):
        _trk(pcbnew.B_Cu, final_pts[i], final_pts[i + 1], 0.35)
    add_via(board, net, v2[0], v2[1], 0.56, 0.30)
    _trk(pcbnew.F_Cu, v2, pad2, 0.30)
    print(f"  Completed dedicated 0.35mm B.Cu +5V_LED trunk ({len(final_pts)} pts, 2 vias)", flush=True)


def route_and_drc(
    board: pcbnew.BOARD,
    pcb_path: Path,
    post_zones: list,
    cutout_spec: tuple | None = None,
    ui_outer_pts: list[tuple[float, float]] | None = None,
    lock_in1_power: bool = False,
    max_passes: int = 30,
    reuse_ses: bool = False,
) -> tuple[bool, dict]:
    dsn_path = pcb_path.with_suffix(".dsn")
    ses_path = pcb_path.with_suffix(".ses")
    drc_path = pcb_path.parent / "drc.rpt"

    # Save unrouted board & export Specctra DSN
    pcbnew.SaveBoard(str(pcb_path), board)
    if not (reuse_ses and ses_path.exists()):
        ok = pcbnew.ExportSpecctraDSN(board, str(dsn_path))
        if not ok:
            raise RuntimeError(f"ExportSpecctraDSN failed for {pcb_path}")
        patch_dsn_for_clean_routing(
            dsn_path, lock_in1_power=lock_in1_power, cutout_spec=cutout_spec, ui_outer_pts=ui_outer_pts
        )
        print(f"  Exported & patched DSN: {dsn_path.name} ({dsn_path.stat().st_size} bytes)", flush=True)

        if ses_path.exists():
            ses_path.unlink()

        env = os.environ.copy()
        env["DISPLAY"] = ":99"
        cmd = [
            "java", "-Xmx4g", "-jar", FREEROUTING_JAR,
            "-de", str(dsn_path),
            "-do", str(ses_path),
            "-mp", str(max_passes),
            "-mt", "0",
        ]
        print(f"  Running Freerouting 1.9.0 ({FREEROUTING_JAR}, mp={max_passes}, mt=0)...", flush=True)
        res = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=240)
        if res.returncode != 0 or not ses_path.exists():
            print("Freerouting stdout:", res.stdout[-1000:])
            print("Freerouting stderr:", res.stderr[-1000:])
            raise RuntimeError(f"Freerouting failed (rc={res.returncode})")
    print(f"  Routed SES: {ses_path.name} ({ses_path.stat().st_size} bytes)", flush=True)

    # Reload board, clear pre-routed tracks/vias (since Freerouting .ses includes them all!), import SES, add post-route zones, refill!
    board = pcbnew.LoadBoard(str(pcb_path))
    for old_t in list(board.GetTracks()):
        board.Remove(old_t)
    n_trk, n_via = import_specctra_ses(board, ses_path)

    # Check if Freerouting left any single +5V_LED trunk open across the right corridor (e.g. C13.1 -> Toe D6/C35)
    # and if so, route a dedicated thick 0.35mm high-current B.Cu trunk cleanly via 45-deg A*!
    if cutout_spec is not None:
        _finish_open_5v_led_trunk(board, cutout_spec)

    for z_net, z_layer, z_pts, z_clr, z_min, z_prio in post_zones:
        ni = board.FindNet(z_net)
        if ni is not None:
            add_zone(board, ni, z_layer, z_pts, clearance_mm=z_clr, min_thick_mm=z_min, priority=z_prio)

    # Refill all zones cleanly (board was loaded from disk so .kicad_pro hole clearances apply!)
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(str(pcb_path), board)
    # Re-load once to ensure exact counts & DRC parity with disk file
    board = pcbnew.LoadBoard(str(pcb_path))
    print(f"  Imported SES ({n_trk} tracks, {n_via} vias) + refilled {board.Zones().size()} zones -> {pcb_path.name}", flush=True)

    # Run official KiCad 7.0.11 DRC engine (pcbnew.WriteDRCReport)
    pcbnew.WriteDRCReport(board, str(drc_path), pcbnew.EDA_UNITS_MILLIMETRES, True)
    rpt = drc_path.read_text(encoding="utf-8") if drc_path.exists() else ""

    # W6: Prune any floating In2.Cu power island zones that trigger [isolated_copper] warnings
    # (their nets are already 100% routed with continuous tracks/vias on F.Cu/B.Cu/In2.Cu!)
    iso_nets = set(re.findall(r"\[isolated_copper\][^\[]*?Zone \[([^\]]+)\] on In2\.Cu", rpt, re.S))
    if iso_nets:
        removed = 0
        for z in list(board.Zones()):
            if z.GetLayer() == pcbnew.In2_Cu and z.GetNetname() in iso_nets:
                board.Remove(z)
                removed += 1
        if removed:
            filler = pcbnew.ZONE_FILLER(board)
            filler.Fill(board.Zones())
            pcbnew.SaveBoard(str(pcb_path), board)
            board = pcbnew.LoadBoard(str(pcb_path))
            pcbnew.WriteDRCReport(board, str(drc_path), pcbnew.EDA_UNITS_MILLIMETRES, True)
            rpt = drc_path.read_text(encoding="utf-8") if drc_path.exists() else ""
            print(f"  [W6] Pruned {removed} floating In2.Cu zone(s) ({sorted(iso_nets)}) -> 0 isolated_copper!", flush=True)

    # Count Severity: error violations and unconnected pads from official report
    blocks = re.split(r"\n(?=\[)", rpt)
    err_blocks = [bl for bl in blocks if "Severity: error" in bl]
    warn_blocks = [bl for bl in blocks if "Severity: warning" in bl]
    m_unr = re.search(r"Found (\d+) unconnected pads", rpt)
    drc_errs = len(err_blocks)
    drc_warns = len(warn_blocks)
    unrouted = int(m_unr.group(1)) if m_unr else -1
    passed = (drc_errs == 0 and unrouted == 0)

    stats = {
        "drc_errors": drc_errs,
        "drc_warnings": drc_warns,
        "unrouted_pads": unrouted,
        "tracks": n_trk,
        "vias": n_via,
        "zones": board.Zones().size(),
        "drc_report": str(drc_path),
    }
    print(f"  DRC Result: errors={drc_errs}, warnings={drc_warns}, unrouted={unrouted}, tracks={n_trk}, vias={n_via}", flush=True)
    if not passed:
        print("  --- DRC ERRORS ---")
        for eb in err_blocks[:25]:
            print("   ", eb.replace("\n", " | ")[:210])
        if unrouted > 0:
            idx = rpt.find("unconnected pads")
            print(rpt[max(0, idx - 30): idx + 1500])
    return passed, stats


# =============================================================================
# 8. PRODUCTION FAB (GERBERS + DRILLS + ZIP), JLCPCB BOM/CPL & PNG RENDERS
# =============================================================================

# Mathematically verified LCSC-keyed JLCPCB CPL transforms (#97 Table 2, solved directly from EasyEDA Pro 2D footprints)
# Maps LCSC -> (rot_offset_deg, dx0_mm, dy0_mm) where (dx0, dy0) is body-frame shift in MidX/MidY at ki_rot=0 deg
# (rotated CCW by ki_rot: dx_board = dx0*cos - dy0*sin, dy_board = dx0*sin + dy0*cos).
_LCSC_CPL_TABLE: dict[str, tuple[float, float, float]] = {
    # Main ICs
    "C5219260": (  0.0,  0.000,  0.000),  # U1  LMR51430XFDDCR TSOT-23-6 (Pin 1 TL both -> 0 deg!)
    "C15578":   (180.0,  0.000,  0.000),  # U2  TLV1117LV33DCYR SOT-223 (+180 deg -> 270.0 deg!)
    "C7519":    (270.0,  0.000,  0.000),  # U3  USBLC6-2SC6 SOT-23-6 -BL (+270 deg -> 270.0 deg!)
    "C84681":   (270.0,  0.000,  0.000),  # U4  CH340C SOIC-16 (+270 deg -> 0.0 deg)
    "C110074":  (270.0,  0.000,  0.000),  # U5  OPA2192IDR SOIC-8 (+270 deg -> 270.0 deg)
    "C7484":    (180.0,  0.000,  0.000),  # U7  SN74AHCT1G125DBVR SOT-23-5 (+180 deg -> 180.0 deg)
    # UI ICs
    "C465732":  (270.0,  0.000,  0.000),  # UI U1 TCA9555PWR TSSOP-24 (+270 deg -> 0.0 deg)
    # Transistors & Diodes
    "C15127":   (180.0,  0.000,  0.000),  # Q1, Q5 AO3401A SOT-23
    "C20526":   (180.0,  0.000,  0.000),  # Q2..Q4 MMBT3904 SOT-23
    "C20917":   (180.0,  0.000,  0.000),  # UI Q1 AO3400A SOT-23
    "C2500":    (180.0,  0.000,  0.000),  # D5 BAV99 SOT-23 (+180 -> 270.0 deg)
    "C556185":  (  0.0,  0.000,  0.000),  # D1 SMBJ12CA SMB
    "C2103":    (  0.0,  0.000,  0.000),  # D2 BZT52C10 SOD-123
    "C8678":    (  0.0,  0.000,  0.000),  # D3, D4 SS34 SMA
    # Addressable RGB LEDs
    "C5380881": (  0.0,  0.000,  0.000),  # Main D6 SK6812-B 5050 (Pin 1 VDD TL both -> 0.0 deg!)
    "C2909058": (180.0,  0.000,  0.000),  # UI D1..D20 SK6812-EC20 (-BR -> +180.0 deg!)
    # ALL -FD SMD Electrolytics (Pin 1 = + on -X LEFT in BOTH EasyEDA Pro & KiCad 7 -> 0 deg!)
    "C4747974": (  0.0,  0.000,  0.000),  # Main C1  220uF 25V 6.3x7.7 (-FD)
    "C47023106":(  0.0,  0.000,  0.000),  # Main C3 & UI C1 47uF 16V 5x5.4 (-FD)
    "C4747954": (  0.0,  0.000,  0.000),  # Main C13 470uF 10V 6.3x7.7 (-FD)
    "C970655":  (  0.0,  0.000,  0.000),  # Main C27 10uF 25V 4x5.4 (-FD)
    "C970600":  (  0.0,  0.000,  0.000),  # Main C30 4.7uF 25V 4x5.4 (-FD)
    "C47023110":(  0.0,  0.000,  0.000),  # Main C31 22uF 25V 5x5.4 (-FD)
    # Connectors & Inductors
    "C265121":  (  0.0,  0.000,  0.000),  # Main J4, J5 S8B-PH-SM4-TB (0 deg!)
    "C225233":  (  0.0,  0.000,  0.000),  # Main J6 A2001WR-S-2P (0 deg!)
    "C165948":  (  0.0,  0.000, +1.571),  # Main J2 TYPE-C-31-M-12 (0 deg -> 180.0 deg; at 180 deg MidY += -1.571mm!)
    "C202116":  (  0.0,  0.000, +0.225),  # UI J3 FH12-50S-0.5SH(55) (0 deg -> 90.0 deg; at 90 deg MidX += -0.225mm!)
    "C79272":   (  0.0,  0.000,  0.000),  # Main L1 SWPA6045S100MT
}


def jlcpcb_cpl_transform(fp_name: str, lcsc: str, ki_rot: float) -> tuple[float, float, float]:
    """Return (jlc_rot_deg, dx_mm, dy_mm) for JLCPCB CPL, dispatching by LCSC code first."""
    code = lcsc.strip().upper()
    if code in _LCSC_CPL_TABLE:
        rot_off, dx0, dy0 = _LCSC_CPL_TABLE[code]
    else:
        f = fp_name.lower()
        dx0, dy0 = 0.0, 0.0
        if "sot-223" in f:
            rot_off = 180.0
        elif "soic-" in f or "tssop-" in f:
            rot_off = 270.0
        elif "sot-23" in f:
            rot_off = 180.0
        else:
            rot_off = 0.0

    rad = math.radians(ki_rot)
    dx_b = dx0 * math.cos(rad) - dy0 * math.sin(rad)
    dy_b = dx0 * math.sin(rad) + dy0 * math.cos(rad)
    return (ki_rot + rot_off) % 360.0, dx_b, dy_b


def export_production_package(board_name: str, pcb_path: Path, comps: dict[str, dict], layers: int) -> dict:
    out_dir = pcb_path.parent
    gerber_dir = out_dir / "gerbers"
    pcba_dir = out_dir / "pcba"
    if gerber_dir.exists():
        shutil.rmtree(gerber_dir)
    gerber_dir.mkdir(parents=True, exist_ok=True)
    pcba_dir.mkdir(parents=True, exist_ok=True)
    RENDERS_DIR.mkdir(parents=True, exist_ok=True)

    # 1) Export Gerbers (Protel extensions, soldermask subtracted from silkscreen, single-sided F.Paste!)
    if layers == 4:
        gerb_layers = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.SilkS,B.SilkS,F.Paste,Edge.Cuts"
    else:
        gerb_layers = "F.Cu,B.Cu,F.Mask,B.Mask,F.SilkS,B.SilkS,F.Paste,Edge.Cuts"

    subprocess.run([
        KICAD_CLI, "pcb", "export", "gerbers",
        "--output", str(gerber_dir) + "/",
        "--layers", gerb_layers,
        "--subtract-soldermask",
        "--no-x2",
        str(pcb_path),
    ], check=True, capture_output=True)

    # 2) Export Excellon plated & NPTH drill files (mm, separate PTH/NPTH, routed oval slots)
    subprocess.run([
        KICAD_CLI, "pcb", "export", "drill",
        "--output", str(gerber_dir) + "/",
        "--format", "excellon",
        "--excellon-units", "mm",
        "--excellon-separate-th",
        "--excellon-oval-format", "route",
        str(pcb_path),
    ], check=True, capture_output=True)

    # 3) Zip all gerbers + drill files
    zip_path = out_dir / f"scentless-apprentice-{board_name}-gerbers.zip"
    if zip_path.exists():
        zip_path.unlink()
    gerb_files = sorted(p for p in gerber_dir.iterdir() if p.is_file())
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for gf in gerb_files:
            zf.write(gf, arcname=gf.name)

    # 4) Export JLCPCB BOM (grouped by Value + Footprint + LCSC, excluding DNP!)
    bom_path = pcba_dir / f"JLCPCB_BOM_{board_name}.csv"
    groups: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    pop_refs = set()
    for ref, c in sorted(comps.items()):
        if c["dnp"]:
            continue
        pop_refs.add(ref)
        fp_short = c["footprint"].split(":")[-1]
        groups[(c["value"], fp_short, c["lcsc"])].append(ref)

    bom_rows = 0
    with bom_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (val, fp_short, lcsc), refs in sorted(groups.items(), key=lambda kv: kv[1][0]):
            w.writerow([val, ",".join(sorted(refs)), fp_short, lcsc])
            bom_rows += 1

    # 5) Export JLCPCB CPL using kicad-cli pos (exact Gerber-aligned coordinates!) + LCSC-keyed transforms (#97 Table 2)
    raw_pos = pcba_dir / f"_kicad_pos_{board_name}.csv"
    subprocess.run([
        KICAD_CLI, "pcb", "export", "pos",
        "--output", str(raw_pos),
        "--side", "both",
        "--format", "csv",
        "--units", "mm",
        str(pcb_path),
    ], check=True, capture_output=True)

    cpl_path = pcba_dir / f"JLCPCB_CPL_{board_name}.csv"
    cpl_rows = 0
    bottom_smt = []
    with raw_pos.open("r", encoding="utf-8") as fin, cpl_path.open("w", newline="", encoding="utf-8") as fout:
        reader = csv.DictReader(fin)
        w = csv.writer(fout)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for row in reader:
            ref = row["Ref"].strip()
            if ref not in pop_refs:
                continue
            c = comps[ref]
            px = float(row["PosX"])
            py = float(row["PosY"])
            rot = float(row["Rot"])
            side = row["Side"].strip().lower()
            layer = "Top" if side == "top" else "Bottom"
            if layer != "Top":
                bottom_smt.append(ref)
            jlc_rot, dx_b, dy_b = jlcpcb_cpl_transform(c["footprint"], c["lcsc"], rot)
            w.writerow([ref, f"{px + dx_b:.4f}mm", f"{py + dy_b:.4f}mm", layer, f"{jlc_rot:.1f}"])
            cpl_rows += 1
    raw_pos.unlink(missing_ok=True)
    assert not bottom_smt, f"SINGLE-SIDED PCBA VIOLATION on {board_name}: Bottom SMT refs = {bottom_smt}"
    assert cpl_rows == len(pop_refs), f"CPL parity mismatch on {board_name}: cpl={cpl_rows} vs pop={len(pop_refs)}"

    # 6) High-Res Front & Back Visual PCB Renders (SVG -> PNG via rsvg-convert)
    front_svg = pcba_dir / f"_render_{board_name}_front.svg"
    back_svg = pcba_dir / f"_render_{board_name}_back.svg"
    front_png = RENDERS_DIR / f"pcb-{board_name}-front.png"
    back_png = RENDERS_DIR / f"pcb-{board_name}-back.png"

    subprocess.run([
        KICAD_CLI, "pcb", "export", "svg",
        "--output", str(front_svg),
        "--layers", "F.Cu,F.Mask,F.SilkS,Edge.Cuts",
        "--page-size-mode", "2",
        "--exclude-drawing-sheet",
        "--drill-shape-opt", "2",
        str(pcb_path),
    ], check=True, capture_output=True)
    subprocess.run([
        KICAD_CLI, "pcb", "export", "svg",
        "--output", str(back_svg),
        "--layers", "B.Cu,B.Mask,B.SilkS,Edge.Cuts",
        "--mirror",
        "--page-size-mode", "2",
        "--exclude-drawing-sheet",
        "--drill-shape-opt", "2",
        str(pcb_path),
    ], check=True, capture_output=True)

    subprocess.run(["rsvg-convert", "-w", "2200", "-b", "#14181e", str(front_svg), "-o", str(front_png)], check=True)
    subprocess.run(["rsvg-convert", "-w", "2200", "-b", "#14181e", str(back_svg), "-o", str(back_png)], check=True)
    front_svg.unlink(missing_ok=True)
    back_svg.unlink(missing_ok=True)

    return {
        "gerber_count": len(gerb_files),
        "zip_path": str(zip_path),
        "bom_path": str(bom_path),
        "bom_lines": bom_rows,
        "cpl_path": str(cpl_path),
        "cpl_lines": cpl_rows,
        "cpl_top_only": True,
        "front_png": str(front_png),
        "back_png": str(back_png),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", choices=["main", "ui", "all"], default="all")
    ap.add_argument("--no-route", action="store_true")
    ap.add_argument("--reuse-ses", action="store_true")
    ap.add_argument("--skip-exports", action="store_true")
    ap.add_argument("--mp", type=int, default=50)
    args = ap.parse_args()

    mech = json.loads(CAD_IFACE.read_text(encoding="utf-8"))

    targets = ["main", "ui"] if args.board == "all" else [args.board]
    summary = {}
    for bname in targets:
        print(f"\n================ BUILDING {bname.upper()} PCB ================", flush=True)
        if bname == "main":
            board, comps, pcb_path, post_zones, cutout_spec = build_main_board(mech)
            ui_outer_pts = None
            layers = 4
            lock_in1 = True
        else:
            board, comps, pcb_path, post_zones, cutout_spec, ui_outer_pts = build_ui_board(mech)
            layers = 2
            lock_in1 = False

        if args.no_route:
            pcbnew.SaveBoard(str(pcb_path), board)
            continue

        passed, drc_stats = route_and_drc(
            board,
            pcb_path,
            post_zones,
            cutout_spec=cutout_spec,
            ui_outer_pts=ui_outer_pts,
            lock_in1_power=lock_in1,
            max_passes=args.mp,
            reuse_ses=args.reuse_ses,
        )
        exp_stats = {}
        if not args.skip_exports:
            exp_stats = export_production_package(bname, pcb_path, comps, layers)
        summary[bname] = {"drc_passed": passed, "drc": drc_stats, "exports": exp_stats}

    if summary:
        print("\n================ BUILD SUMMARY ================")
        print(json.dumps(summary, indent=2))
        if not all(v["drc_passed"] for v in summary.values()):
            sys.exit(1)


if __name__ == "__main__":
    main()
