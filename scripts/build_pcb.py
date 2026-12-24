#!/usr/bin/env python3
"""Hand-solder board for the Scentless Apprentice pedal.

KiCad mm. kx = pedal Z + 32, ky = pedal X - 6.
Wing kx 0..16. Heel ky>=22, with a Cliff notch at kx>55 and ky>42.
Input strip kx 49..63 (all ky<22) and kx 63..72 (ky<11).
No module footprint. The ESP32-A1S is wired to J1.
System python3, because that is the interpreter with pcbnew.

Traces are 0.15 mm, clearance 0.127 mm (JLCPCB 5 mil class).
A 0.20 mm trace with 0.15 mm clearance leaves one lane between
1.7 mm header pads, and that lane is not enough for this netlist.
Two 0.15 mm traces fit in the 0.84 mm gap. Power uses the same
minimum so a necked segment still passes DRC. Via 0.6 / 0.3 mm.
Silk keeps each footprint outline and puts the reference outside it.
"""
from __future__ import annotations

import heapq
import math
import os
import sys
from pathlib import Path

import pcbnew

ROOT = Path("/home/tj/Projects/pedalpower/MT2_ESP32_Pedal/1590BB")
OUT = ROOT / "FAB" / "PCB"
BOARD_PATH = OUT / "scentless-apprentice.kicad_pcb"
FP = "/usr/share/kicad/footprints"

R_FP = "R_Axial_DIN0207_L6.3mm_D2.5mm_P2.54mm_Vertical"
C_DISC = "C_Disc_D5.0mm_W2.5mm_P2.50mm"
C_RAD = "C_Radial_D5.0mm_H5.0mm_P2.00mm"
D_FP = "D_DO-201AD_P15.24mm_Horizontal"
L_FP = "L_Axial_L11.0mm_D4.5mm_P15.24mm_Horizontal_Fastron_MECC"
DIP = "DIP-8_W7.62mm"
REG = "TO-220-3_Horizontal_TabDown"
HOLE = "MountingHole_3.2mm_M3"

CELL = 0.25
SIG_W = 0.15
PWR_W = 0.15
CLEAR = 0.127

# Outline matches build_mech.py. Area 2419 mm^2. Validated with shapely.
POLY = [
    (0, 0), (16, 0), (16, 22), (49, 22), (49, 0), (72, 0),
    (72, 11), (63, 11), (63, 22), (72, 22), (72, 42),
    (55, 42), (55, 46), (0, 46),
]

POWER = {"GND", "VMOD", "VCC", "VIN_RAW", "VIN_DC", "BAT_POS"}
NETS: dict[str, pcbnew.NETINFO_ITEM] = {}


def MM(x, y=None):
    if y is None:
        return pcbnew.FromMM(x)
    return pcbnew.VECTOR2I(int(round(x * 1_000_000)), int(round(y * 1_000_000)))


def inside(x, y, margin=0.0):
    # Same region as POLY, shrunk by margin. margin is a conservative inset,
    # not a true polygon offset, and it is only used on the straight edges.
    if x < margin or y < margin or y > 46.0 - margin or x > 72.0 - margin:
        return False
    if x <= 16.0 - margin:
        return True
    if y >= 22.0 + margin:
        if x > 55.0 - margin and y > 42.0 - margin:
            return False
        return True
    if 49.0 + margin <= x <= 63.0 - margin and y <= 22.0 - margin:
        return True
    if x >= 63.0 + margin and y <= 11.0 - margin:
        return True
    return False


def load_fp(lib, name):
    fp = pcbnew.FootprintLoad(str(Path(FP) / lib), name)
    if fp is None:
        raise RuntimeError(f"missing footprint {lib}:{name}")
    return fp


def net(board, name):
    if name not in NETS:
        item = pcbnew.NETINFO_ITEM(board, name)
        board.Add(item)
        NETS[name] = item
    return NETS[name]


def add_fp(board, ref, value, lib, fname, x, y, rot, pads):
    fp = load_fp(lib, fname)
    fp.SetReference(ref)
    fp.SetValue(value)
    fp.SetPosition(MM(x, y))
    if rot:
        fp.SetOrientation(pcbnew.EDA_ANGLE(rot, pcbnew.DEGREES_T))
    p1 = None
    for p in fp.Pads():
        if p.GetNumber() == "1":
            p1 = p
            break
    if p1 is not None:
        pos = p1.GetPosition()
        dx = MM(x, y).x - pos.x
        dy = MM(x, y).y - pos.y
        if dx or dy:
            fp.Move(pcbnew.VECTOR2I(dx, dy))
    for p in fp.Pads():
        num = p.GetNumber()
        if num in pads:
            p.SetNet(net(board, pads[num]))
    ref_t = fp.Reference()
    ref_t.SetTextSize(MM(0.6, 0.6))
    ref_t.SetTextThickness(MM(0.1))
    try:
        fp.Value().SetVisible(False)
    except Exception:
        pass
    board.Add(fp)
    return fp


def outline(board):
    for i, a in enumerate(POLY):
        b = POLY[(i + 1) % len(POLY)]
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(MM(*a))
        seg.SetEnd(MM(*b))
        seg.SetLayer(pcbnew.Edge_Cuts)
        seg.SetWidth(MM(0.05))
        board.Add(seg)


def silk(board, text, x, y, w=0.8, layer=None):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(MM(x, y))
    t.SetLayer(pcbnew.F_SilkS if layer is None else layer)
    t.SetTextSize(MM(w, w))
    t.SetTextThickness(MM(0.15))
    board.Add(t)
    return t


def _mm_box(item):
    b = item.GetBoundingBox()
    return (
        pcbnew.ToMM(b.GetLeft()),
        pcbnew.ToMM(b.GetTop()),
        pcbnew.ToMM(b.GetRight()),
        pcbnew.ToMM(b.GetBottom()),
    )


def _overlap(a, b, gap=0.0):
    return a[0] < b[2] + gap and a[2] > b[0] - gap and a[1] < b[3] + gap and a[3] > b[1] - gap


def _rect_on_board(rect, margin=0.35):
    x0, y0, x1, y1 = rect
    for x, y in (
        (x0, y0), (x1, y0), (x0, y1), (x1, y1),
        ((x0 + x1) / 2, (y0 + y1) / 2),
    ):
        if not inside(x, y, margin):
            return False
    return True


def _text_box(text, h):
    # Measured from KiCad's stroke font bounding box at 1.0 mm, then scaled.
    return ((len(text) * 0.90 + 0.40) * h, 1.70 * h)


def copyleft_mark(board, cx, cy, r=1.55, layer=None):
    """Reversed C in a circle. Drawn, because the stroke font has no copyleft glyph."""
    layer = pcbnew.F_SilkS if layer is None else layer
    ring = pcbnew.PCB_SHAPE(board)
    ring.SetShape(pcbnew.SHAPE_T_CIRCLE)
    ring.SetCenter(MM(cx, cy))
    ring.SetEnd(MM(cx + r, cy))
    ring.SetLayer(layer)
    ring.SetWidth(MM(0.15))
    board.Add(ring)
    # Gap faces -X (the left). The arc runs around the right side.
    arc_r = r * 0.62

    def at(deg):
        a = math.radians(deg)
        return MM(cx + arc_r * math.cos(a), cy + arc_r * math.sin(a))

    arc = pcbnew.PCB_SHAPE(board)
    arc.SetShape(pcbnew.SHAPE_T_ARC)
    arc.SetArcGeometry(at(125), at(0), at(235))
    arc.SetLayer(layer)
    arc.SetWidth(MM(0.18))
    board.Add(arc)


def label_board(board):
    """Reference outside each footprint's own silk outline. No date."""
    obstacles = []
    pad_obs = []

    def pad_box(x, y, r):
        return (x - r, y - r, x + r, y + r)

    for fp in board.GetFootprints():
        for p in fp.Pads():
            pos = p.GetPosition()
            x, y = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
            r = max(pcbnew.ToMM(p.GetSize().x), pcbnew.ToMM(p.GetSize().y)) / 2
            box = pad_box(x, y, r + 0.10)
            obstacles.append(box)
            pad_obs.append(box)
        xs, ys = [], []
        for g in fp.GraphicalItems():
            if g.GetLayer() != pcbnew.F_SilkS:
                continue
            box = _mm_box(g)
            xs += [box[0], box[2]]
            ys += [box[1], box[3]]
        if xs:
            obstacles.append((min(xs), min(ys), max(xs), max(ys)))

    def blocked(rect, silk=True):
        if not _rect_on_board(rect):
            return True
        pool = obstacles if silk else pad_obs
        return any(_overlap(rect, obs, 0.04) for obs in pool)

    # Name and copyleft go on first, so part labels leave that patch alone.
    # Front copper is full, except the input-strip edge under the diodes.
    # The mark is a drawn reversed C. There is no date on the board.
    # Diode pads reach down to about y=2.2. The line sits under them, on the top silk.
    title = "SCENTLESS APPRENTICE"
    h, logo = 0.90, 1.55
    tw, th = (len(title) * 0.90 + 0.40) * h, 1.70 * h
    legend = (50.6, 0.52, 50.6 + tw + 0.45 + logo, 0.52 + th)
    if blocked(legend):
        print("legend pocket blocked", tuple(round(v, 2) for v in legend))
        silk(board, title, 36.0, 18.0, 1.0, layer=pcbnew.B_SilkS)
        copyleft_mark(board, 36.0 + tw / 2 + 2.0, 18.0, 1.5, layer=pcbnew.B_SilkS)
        print("legend on back silk")
    else:
        silk(board, title, legend[0] + tw / 2, (legend[1] + legend[3]) / 2, h)
        copyleft_mark(
            board,
            legend[0] + tw + 0.45 + logo / 2,
            (legend[1] + legend[3]) / 2,
            logo / 2 - 0.08,
        )
        obstacles.append(legend)
        print(f"legend {h:.2f} at ({legend[0]:.1f},{legend[1]:.2f})")

    radial = {"C1", "C3", "C5", "C7", "C10", "C13"}
    for fp in board.GetFootprints():
        if fp.GetReference() not in radial:
            continue
        p1 = p2 = None
        for p in fp.Pads():
            if p.GetNumber() == "1":
                p1 = p
            elif p.GetNumber() == "2":
                p2 = p
        if p1 is None or p2 is None:
            continue
        x1, y1 = pcbnew.ToMM(p1.GetPosition().x), pcbnew.ToMM(p1.GetPosition().y)
        x2, y2 = pcbnew.ToMM(p2.GetPosition().x), pcbnew.ToMM(p2.GetPosition().y)
        dx, dy = x1 - x2, y1 - y2
        dist = math.hypot(dx, dy) or 1.0
        mark = (x1 + dx / dist * 1.8 - 0.45, y1 + dy / dist * 1.8 - 0.45,
                x1 + dx / dist * 1.8 + 0.45, y1 + dy / dist * 1.8 + 0.45)
        if not blocked(mark):
            silk(board, "+", (mark[0] + mark[2]) / 2, (mark[1] + mark[3]) / 2, 0.9)
            obstacles.append(mark)

    for fp in board.GetFootprints():
        ref = fp.Reference()
        name = fp.GetReference()
        ref.SetLayer(pcbnew.F_SilkS)
        ref.SetVisible(True)
        ref.SetKeepUpright(False)
        ref.SetTextAngle(pcbnew.EDA_ANGLE(0, pcbnew.DEGREES_T))
        try:
            fp.Value().SetVisible(False)
        except Exception:
            pass
        xs, ys = [], []
        for g in fp.GraphicalItems():
            if g.GetLayer() != pcbnew.F_SilkS:
                continue
            box = _mm_box(g)
            xs += [box[0], box[2]]
            ys += [box[1], box[3]]
        if not xs:
            pos = fp.GetPosition()
            cx, cy = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
            # Mounting holes have no silk of their own. A ring is the mark.
            ring = pcbnew.PCB_SHAPE(board)
            ring.SetShape(pcbnew.SHAPE_T_CIRCLE)
            ring.SetCenter(MM(cx, cy))
            ring.SetEnd(MM(cx + 2.15, cy))
            ring.SetLayer(pcbnew.F_SilkS)
            ring.SetWidth(MM(0.12))
            board.Add(ring)
            xs = [cx - 2.2, cx + 2.2]
            ys = [cy - 2.2, cy + 2.2]
            obstacles.append((xs[0], ys[0], xs[1], ys[1]))
        l, rgt = min(xs), max(xs)
        t, b = min(ys), max(ys)
        cx, cy = (l + rgt) / 2, (t + b) / 2
        p1 = next((p for p in fp.Pads() if p.GetNumber() == "1"), None)
        if p1 is not None:
            ax = pcbnew.ToMM(p1.GetPosition().x)
            ay = pcbnew.ToMM(p1.GetPosition().y)
        else:
            pos = fp.GetPosition()
            ax, ay = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
        # The heel resistor rows have one open lane, under J1. Two text lines share it.
        # Wing resistors have a gap above each body. Everything else spirals outward.
        preset = None
        if name in {f"R{i}" for i in range(1, 8)}:
            # Between the two resistor rows, clear of both pad edges.
            preset = (ax, 37.05, 0.60)
        elif name in {f"R{i}" for i in range(8, 15)}:
            # Above the upper row, under the J1 silk.
            preset = (ax, 42.62, 0.58)
        elif name in ("J2", "J3", "J4"):
            # In the open channel between header rows. Pads do not reach this Y.
            preset = (ax + 1.3, ay + 1.85, 0.70)
        elif name in {f"R{i}" for i in range(15, 23)}:
            preset = (ax, ay + 2.30, 0.60)
        placed = False
        sizes = (1.0, 0.85, 0.75)
        if preset:
            sizes = (preset[2],) + sizes
        for h in sizes:
            if placed:
                break
            tw, th = _text_box(name, h)
            cands = []
            if preset and abs(h - preset[2]) < 1e-6:
                cands.append((preset[0] - tw / 2, preset[1] - th / 2,
                              preset[0] + tw / 2, preset[1] + th / 2))
            cands += [
                (cx - tw / 2, b + 0.15, cx + tw / 2, b + 0.15 + th),
                (cx - tw / 2, t - 0.15 - th, cx + tw / 2, t - 0.15),
                (rgt + 0.15, cy - th / 2, rgt + 0.15 + tw, cy + th / 2),
                (l - 0.15 - tw, cy - th / 2, l - 0.15, cy + th / 2),
                (ax - tw / 2, ay + 2.2, ax + tw / 2, ay + 2.2 + th),
                (ax - tw - 0.4, ay - th / 2, ax - 0.4, ay + th / 2),
            ]
            # Spiral out from the body. Closest free site wins.
            for rad in (1.6, 2.4, 3.2, 4.2, 5.5):
                for k in range(16):
                    ang = k * math.tau / 16
                    px = cx + rad * math.cos(ang)
                    py = cy + rad * math.sin(ang)
                    cands.append((px - tw / 2, py - th / 2, px + tw / 2, py + th / 2))
            for rect in cands:
                if blocked(rect):
                    continue
                ref.SetTextSize(MM(h, h))
                ref.SetTextThickness(MM(0.15))
                ref.SetPosition(MM((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2))
                obstacles.append(rect)
                pad_obs.append(rect)
                placed = True
                break
        if not placed:
            # Solder-side, off the pad. The top still has the footprint outline.
            # Try the same spot the front wanted, then a spiral. Pads only.
            h = preset[2] if preset else 0.75
            tw, th = _text_box(name, h)
            ref.SetTextSize(MM(h, h))
            ref.SetTextThickness(MM(0.15))
            ref.SetLayer(pcbnew.B_SilkS)
            found_off = None
            if preset:
                rect = (preset[0] - tw / 2, preset[1] - th / 2,
                        preset[0] + tw / 2, preset[1] + th / 2)
                if not blocked(rect, silk=False):
                    found_off = (preset[0] - ax, preset[1] - ay, rect)
            for rad_10 in range(16, 120, 4):
                if found_off:
                    break
                rad = rad_10 / 10
                for k in range(24):
                    ang = k * math.tau / 24
                    dx, dy = rad * math.cos(ang), rad * math.sin(ang)
                    rect = (ax + dx - tw / 2, ay + dy - th / 2, ax + dx + tw / 2, ay + dy + th / 2)
                    if blocked(rect, silk=False):
                        continue
                    found_off = (dx, dy, rect)
                    break
                if found_off:
                    break
            if found_off:
                dx, dy, rect = found_off
                ref.SetPosition(MM(ax + dx, ay + dy))
                obstacles.append(rect)
                pad_obs.append(rect)
                placed = True
                print("back label", name)
            if not placed:
                ref.SetPosition(MM(ax, ay))
                print("unplaced label", name)


def build():
    board = pcbnew.BOARD()
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)
    try:
        ds.SetBoardThickness(MM(1.6))
    except Exception as exc:
        print("thickness", exc)
    try:
        nc = ds.m_NetSettings.GetDefaultNetclass()
        nc.SetClearance(MM(CLEAR))
        nc.SetTrackWidth(MM(SIG_W))
        nc.SetViaDiameter(MM(0.6))
        nc.SetViaDrill(MM(0.3))
        power = pcbnew.NETCLASS("Power")
        power.SetClearance(MM(CLEAR))
        power.SetTrackWidth(MM(PWR_W))
        power.SetViaDiameter(MM(0.6))
        power.SetViaDrill(MM(0.3))
        ds.m_NetSettings.SetNetclass("Power", power)
        for name in sorted(POWER):
            ds.m_NetSettings.SetNetclassPatternAssignment(name, "Power")
    except Exception as exc:
        print("netclass", exc)
    outline(board)

    # Posts sit off the capacitor columns. No net.
    holes = ((15.2, 41.2), (68.8, 33.4), (44.0, 36.8), (61.5, 30.5))
    for i, (x, y) in enumerate(holes, 1):
        add_fp(board, f"H{i}", "M3", "MountingHole.pretty", HOLE, x, y, 0, {})

    # LM1117: pin 1 GND, pin 2 VOUT (tab is VOUT, hole stays un-netted), pin 3 VIN.
    # rot 270 sends the tab toward +X and the leads toward +Y.
    add_fp(board, "U1", "LM1117-3.3", "Package_TO_SOT_THT.pretty", REG,
           53.2, 25.6, 270, {"1": "GND", "2": "VCC", "3": "VIN_RAW"})
    add_fp(board, "U2", "TL072", "Package_DIP.pretty", DIP,
           42.8, 26.8, 0, {
               "1": "INBUF", "2": "INBUF", "3": "IN_AC", "4": "GND",
               "5": "OUT_AC", "6": "OUTBUF", "7": "OUTBUF", "8": "VIN_RAW",
           })
    # Pad 1 is the cathode. rot 90 runs the body toward -Y, into the input strip.
    add_fp(board, "D1", "1N5822", "Diode_THT.pretty", D_FP,
           51.6, 19.5, 90, {"1": "VIN_RAW", "2": "VIN_DC"})
    add_fp(board, "D2", "1N5822", "Diode_THT.pretty", D_FP,
           58.4, 19.5, 90, {"1": "VIN_RAW", "2": "BAT_POS"})
    add_fp(board, "L1", "ferrite", "Inductor_THT.pretty", L_FP,
           55.2, 36.4, 0, {"1": "VCC", "2": "VMOD"})

    res = "Resistor_THT.pretty", R_FP
    disc = "Capacitor_THT.pretty", C_DISC
    rad = "Capacitor_THT.pretty", C_RAD

    def R(ref, value, x, y, a, b, rot=0):
        add_fp(board, ref, value, *res, x, y, rot, {"1": a, "2": b})

    # Resistors stand up. Two blocks, both clear of the wing (that wing is capacitors).
    column = [
        ("R1", "1M", "IN_AC", "VREF"),
        ("R2", "10k", "VIN_RAW", "VREF"),
        ("R3", "10k", "VREF", "GND"),
        ("R4", "100k", "PRE", "GND"),
        ("R5", "10", "PRE", "LINL"),
        ("R6", "10", "PRE", "LINR"),
        ("R7", "1k", "SPOLN", "MIX"),
        ("R8", "1k", "SPORN", "MIX"),
        ("R9", "100k", "OUT_AC", "GND"),
        ("R10", "470", "OUTBUF", "OUTTIP"),
        ("R11", "100k", "OUTTIP", "GND"),
        ("R12", "1k", "P1", "IO39"),
        ("R13", "1k", "P2", "IO36"),
        ("R14", "1k", "P3", "IO34"),
        ("R15", "1k", "P4", "IO14"),
        ("R16", "10k", "VMOD", "IO13"),
        ("R17", "10k", "VMOD", "IO4"),
        ("R18", "10k", "IO4", "GND"),
        ("R19", "10k", "VMOD", "IO19"),
        ("R20", "10k", "VMOD", "IO15"),
        ("R21", "10k", "VMOD", "RST"),
        ("R22", "470", "IO2", "LEDA"),
        ("R23", "4.7", "VMOD", "BL"),
    ]
    # rot 90: pads run toward -Y. Row pitch clears a 1.6 mm pad plus 0.2 mm.
    for i, (ref, val, a, b) in enumerate(column[:14]):
        # 5.65 mm puts the second row high enough for a label between the rows.
        R(ref, val, 18.3 + (i % 7) * 2.90, 35.5 + (i // 7) * 5.65, a, b, rot=90)
    for i, (ref, val, a, b) in enumerate(column[14:22]):
        R(ref, val, 14.55, 6.4 + i * 4.55, a, b, rot=90)
    R(*column[22][:2], 38.4, 31.2, column[22][2], column[22][3], rot=90)

    jmod = ["GND", "VMOD", "IO39", "IO36", "IO34", "IO14", "IO13", "IO4",
            "IO19", "IO2", "IO15", "IO21", "IO22", "GND"]
    add_fp(board, "J1", "MODULE", "Connector_PinHeader_2.54mm.pretty",
           "PinHeader_1x14_P2.54mm_Vertical",
           20.6, 44.65, 90, {str(i + 1): n for i, n in enumerate(jmod)})
    jpanel = ["P1", "P2", "P3", "P4", "VMOD", "GND", "INTIP", "BATN",
              "BATN", "GND", "OUTTIP", "GND", "VIN_DC", "GND", "BAT_POS", "GND"]
    add_fp(board, "J2", "PANEL", "Connector_PinHeader_2.54mm.pretty",
           "PinHeader_1x16_P2.54mm_Vertical",
           17.0, 23.25, 90, {str(i + 1): n for i, n in enumerate(jpanel)})
    jui = ["VMOD", "GND", "IO21", "IO22", "IO15", "RST", "BL", "LEDA", "IO19", "IO13"]
    add_fp(board, "J3", "LCD-LED-SW", "Connector_PinHeader_2.54mm.pretty",
           "PinHeader_1x10_P2.54mm_Vertical",
           17.0, 26.85, 90, {str(i + 1): n for i, n in enumerate(jui)})
    jcod = ["LINL", "LINR", "SPOLN", "SPORN", "TX", "RX", "EN", "GND"]
    add_fp(board, "J4", "CODEC-UART", "Connector_PinHeader_2.54mm.pretty",
           "PinHeader_1x08_P2.54mm_Vertical",
           17.0, 30.45, 90, {str(i + 1): n for i, n in enumerate(jcod)})

    # 5 mm cans on the wing, two columns, eight rows. Three more off the wing.
    # Pad 1 is left of the can center by half the footprint pitch.
    cap_specs = [
        ("C1", "10u", "VIN_RAW", "GND", "rad"),
        ("C2", "100n", "VIN_RAW", "GND", "disc"),
        ("C3", "22u", "VCC", "GND", "rad"),
        ("C4", "100n", "VCC", "GND", "disc"),
        ("C5", "10u", "VMOD", "GND", "rad"),
        ("C6", "100n", "VMOD", "GND", "disc"),
        ("C7", "10u", "VREF", "GND", "rad"),
        ("C8", "100n", "VREF", "GND", "disc"),
        ("C9", "100n", "INTIP", "IN_AC", "disc"),
        ("C10", "4.7u", "INBUF", "PRE", "rad"),
        ("C11", "1n", "LINL", "GND", "disc"),
        ("C12", "1n", "LINR", "GND", "disc"),
        ("C13", "4.7u", "MIX", "OUT_AC", "rad"),
        ("C14", "100n", "IO39", "GND", "disc"),
        ("C15", "100n", "IO36", "GND", "disc"),
        ("C16", "100n", "IO34", "GND", "disc"),
        ("C17", "100n", "IO14", "GND", "disc"),
        ("C18", "100n", "IO19", "GND", "disc"),
        ("C19", "100n", "RST", "GND", "disc"),
    ]
    centers = []
    for col, cx in enumerate((4.0, 10.2)):
        for row, cy in enumerate((4.2, 9.8, 15.4, 21.0, 26.6, 32.2, 37.8, 43.2)):
            centers.append((cx, cy))
    centers.extend([(65.8, 5.6), (47.6, 40.2), (52.8, 40.2)])
    for (ref, value, a, b, kind), (cx, cy) in zip(cap_specs, centers):
        pitch = 2.0 if kind == "rad" else 2.5
        fpname = C_RAD if kind == "rad" else C_DISC
        add_fp(board, ref, value, "Capacitor_THT.pretty", fpname,
               cx - pitch / 2, cy, 0, {"1": a, "2": b})

    labels = {
        "J1": jmod,
        "J2": ["P1", "P2", "P3", "P4", "+3V", "GND", "IN-T", "BAT-",
               "BAT-", "IN-S", "OUT-T", "OUT-S", "DC+", "DC-", "BAT+", "GND"],
        "J3": ["+3V", "GND", "MOSI", "SCK", "DC", "RST", "BL", "LED", "FS", "SW"],
        "J4": ["LINL", "LINR", "SPOLN", "SPORN", "TX", "RX", "EN", "GND"],
    }
    label_board(board)
    return board, labels


def circ_hits_rect(cx, cy, r, rect):
    x0, y0, x1, y1 = rect
    nx = min(max(cx, x0), x1)
    ny = min(max(cy, y0), y1)
    return (cx - nx) ** 2 + (cy - ny) ** 2 < r * r


def body_inside(cx, cy, r):
    # 5 mm can, plus a little, must sit on the laminate.
    for k in range(8):
        a = k * math.tau / 8
        if not inside(cx + r * math.cos(a), cy + r * math.sin(a), 0.3):
            return False
    return inside(cx, cy, 0.3)


def pack_caps(board, caps, bodies):
    obstacles = []
    for fp in board.GetFootprints():
        for p in fp.Pads():
            pos = p.GetPosition()
            r = max(pcbnew.ToMM(p.GetSize().x), pcbnew.ToMM(p.GetSize().y)) / 2
            obstacles.append((pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y), r + 0.45))
    placed = []
    bodies_r = 2.65
    for ref, value, a, b, tx, ty, kind in caps:
        pitch = 2.0 if kind == "rad" else 2.5
        found = None
        best = 1e9
        # Search a coarse grid. Prefer the requested neighborhood.
        for iy in range(3, 86):
            for ix in range(3, 140):
                x = ix * 0.5
                y = iy * 0.5
                cx, cy = x + pitch / 2, y
                if not body_inside(cx, cy, bodies_r):
                    continue
                bad = False
                for ox, oy, rad in obstacles:
                    if (cx - ox) ** 2 + (cy - oy) ** 2 < (bodies_r + rad) ** 2:
                        bad = True
                        break
                if bad:
                    continue
                for rect in bodies:
                    if circ_hits_rect(cx, cy, bodies_r, rect):
                        bad = True
                        break
                if bad:
                    continue
                for px, py, _pr in placed:
                    if (cx - px) ** 2 + (cy - py) ** 2 < (bodies_r * 2 + 0.5) ** 2:
                        bad = True
                        break
                if bad:
                    continue
                # Also keep the two pads on the board.
                if not inside(x, y, 0.9) or not inside(x + pitch, y, 0.9):
                    continue
                score = (cx - tx) ** 2 + (cy - ty) ** 2
                if score < best:
                    best = score
                    found = (x, y, cx, cy)
        if found is None:
            raise RuntimeError(f"no site for {ref}")
        x, y, cx, cy = found
        placed.append((cx, cy, bodies_r))
        obstacles.append((x, y, 0.9))
        obstacles.append((x + pitch, y, 0.9))
        print(f"cap {ref} pad1 ({x:.2f},{y:.2f})")
    return [
        (caps[i][0], caps[i][1], placed[i][0] - (2.0 if caps[i][6] == "rad" else 2.5) / 2,
         placed[i][1], caps[i][2], caps[i][3], caps[i][6])
        for i in range(len(caps))
    ]


def pad_issues(board):
    pads = []
    issues = []
    for fp in board.GetFootprints():
        for p in fp.Pads():
            pos = p.GetPosition()
            x, y = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
            r = max(pcbnew.ToMM(p.GetSize().x), pcbnew.ToMM(p.GetSize().y)) / 2
            name = p.GetNetname()
            pads.append((fp.GetReference(), p.GetNumber(), x, y, r, name))
            if r > 0 and not inside(x, y, r + 0.12):
                issues.append(f"OFF {fp.GetReference()} pad {p.GetNumber()} ({x:.2f},{y:.2f}) r {r:.2f}")
    for i in range(len(pads)):
        r1, n1, x1, y1, rad1, net1 = pads[i]
        for j in range(i + 1, len(pads)):
            r2, n2, x2, y2, rad2, net2 = pads[j]
            if r1 == r2 and n1 == n2:
                continue
            need = rad1 + rad2 + 0.20
            d = math.hypot(x1 - x2, y1 - y2)
            if d < need and net1 != net2:
                issues.append(
                    f"GAP {d - rad1 - rad2:.2f} {r1}.{n1}/{net1} vs {r2}.{n2}/{net2}"
                )
            elif d < need and not net1 and not net2:
                issues.append(f"GAP {d - rad1 - rad2:.2f} {r1}.{n1} vs {r2}.{n2}")
    return issues


# Grid index. ix/iy are in cells; the board is about 288 by 184.
OX = OY = 20
GW, GH = 400, 280


def gidx(ix, iy):
    x = ix + OX
    y = iy + OY
    if x < 0 or y < 0 or x >= GW or y >= GH:
        return -1
    return x + y * GW


def cells_in(x, y, rad):
    out = []
    n = int(rad / CELL) + 1
    ix0, iy0 = round(x / CELL), round(y / CELL)
    r2 = rad * rad
    for dx in range(-n, n + 1):
        for dy in range(-n, n + 1):
            cx, cy = (ix0 + dx) * CELL, (iy0 + dy) * CELL
            if (cx - x) ** 2 + (cy - y) ** 2 <= r2:
                out.append((ix0 + dx, iy0 + dy))
    if not out:
        out.append((ix0, iy0))
    return out


def route(board):
    """Grid router. Pad clearance is a mask. Traces and vias stamp a halo
    so two nets stay at least 0.15 mm apart on the 0.25 mm grid."""
    import time

    ncells = GW * GH
    ban_trace = bytearray(ncells)  # 0 empty, 1..254 net, 255 wall
    ban_via = bytearray(ncells)
    occ = [bytearray(ncells), bytearray(ncells)]
    copper = [bytearray(ncells), bytearray(ncells)]

    pads_by_net: dict[str, list] = {}
    net_id: dict[str, int] = {}

    def nid_of(name):
        if name not in net_id:
            net_id[name] = len(net_id) + 1
        return net_id[name]

    def raster(x, y, rad, nid, grid):
        for ix, iy in cells_in(x, y, rad):
            j = gidx(ix, iy)
            if j < 0:
                continue
            cur = grid[j]
            if cur == 0:
                grid[j] = nid
            elif cur != nid:
                grid[j] = 255

    trace_extra = CLEAR + PWR_W / 2
    via_extra = CLEAR + 0.30  # via copper radius

    for fp in board.GetFootprints():
        for p in fp.Pads():
            pos = p.GetPosition()
            x, y = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
            r = max(pcbnew.ToMM(p.GetSize().x), pcbnew.ToMM(p.GetSize().y)) / 2
            name = p.GetNetname()
            if not name:
                raster(x, y, r + 0.45, 255, ban_trace)
                raster(x, y, r + 0.55, 255, ban_via)
                continue
            pads_by_net.setdefault(name, []).append((x, y, r))
            nid = nid_of(name)
            raster(x, y, r + trace_extra, nid, ban_trace)
            raster(x, y, r + via_extra, nid, ban_via)

    for ix in range(-2, int(74 / CELL) + 3):
        for iy in range(-2, int(48 / CELL) + 3):
            if inside(ix * CELL, iy * CELL, 0.50):
                continue
            j = gidx(ix, iy)
            if j >= 0:
                ban_trace[j] = 255
                ban_via[j] = 255

    def paint_pad(x, y, r):
        for ix, iy in cells_in(x, y, max(r * 0.88, CELL)):
            j = gidx(ix, iy)
            if j < 0:
                continue
            copper[0][j] = 1
            copper[1][j] = 1

    def stamp_trace(ix, iy, layer, nid):
        # Nearest foreign trace center stays two cells away (0.50 mm).
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                if dx * dx + dy * dy > 2:
                    continue
                j = gidx(ix + dx, iy + dy)
                if j < 0:
                    continue
                cur = occ[layer][j]
                if cur in (0, nid):
                    occ[layer][j] = nid

    def stamp_via_halo(ix, iy, nid):
        # Via copper needs 0.575 mm to a 0.25 mm power trace. Block through (2,1).
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                if dx * dx + dy * dy > 5:
                    continue
                j = gidx(ix + dx, iy + dy)
                if j < 0:
                    continue
                for layer in (0, 1):
                    cur = occ[layer][j]
                    if cur in (0, nid):
                        occ[layer][j] = nid
        j = gidx(ix, iy)
        if j >= 0:
            copper[0][j] = 1
            copper[1][j] = 1

    def via_ok(ix, iy, nid):
        j = gidx(ix, iy)
        if j < 0 or ban_via[j] not in (0, nid):
            return False
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                if dx * dx + dy * dy > 5:
                    continue
                k = gidx(ix + dx, iy + dy)
                if k < 0 or ban_via[k] not in (0, nid):
                    return False
                if occ[0][k] not in (0, nid) or occ[1][k] not in (0, nid):
                    return False
        return True

    def bfs(x, y, r, nid):
        starts = []
        for ix, iy in cells_in(x, y, max(r * 0.7, CELL)):
            j = gidx(ix, iy)
            if j < 0 or ban_trace[j] not in (0, nid):
                continue
            starts.append((ix, iy))
        if not starts:
            return None
        sx, sy = starts[0]
        if any(copper[layer][gidx(ix, iy)] for ix, iy in starts for layer in (0, 1)):
            return []  # already on the copper of this net
        heap = []
        prev = {}
        best = {}
        done = set()
        for ix, iy in starts[:12]:
            for layer in (0, 1):
                state = (ix, iy, layer)
                best[state] = 0
                prev[state] = None
                heapq.heappush(heap, (0, ix, iy, layer))
        found = None
        expands = 0
        while heap:
            cost, ix, iy, layer = heapq.heappop(heap)
            state = (ix, iy, layer)
            if state in done or best.get(state, 0) != cost:
                continue
            done.add(state)
            expands += 1
            if expands > 250000:
                return None
            j = gidx(ix, iy)
            if j < 0:
                continue
            if copper[layer][j] and (ix, iy) != (sx, sy):
                found = (ix, iy, layer)
                break

            def offer(nx, ny, nlayer, ncost, src):
                nstate = (nx, ny, nlayer)
                old = best.get(nstate)
                if old is not None and old <= ncost:
                    return
                best[nstate] = ncost
                prev[nstate] = src
                heapq.heappush(heap, (ncost, nx, ny, nlayer))

            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = ix + dx, iy + dy
                k = gidx(nx, ny)
                if k < 0:
                    continue
                if ban_trace[k] not in (0, nid):
                    continue
                if occ[layer][k] not in (0, nid):
                    continue
                # Own copper is a landing, so it stays walkable under a halo.
                step = 0 if copper[layer][k] else 1
                offer(nx, ny, layer, cost + step, state)
            if via_ok(ix, iy, nid):
                offer(ix, iy, 1 - layer, cost + 8, state)
        if found is None:
            return None
        path = []
        cur = found
        seen = 0
        while cur is not None and seen < 8000:
            path.append(cur)
            cur = prev[cur]
            seen += 1
        path.reverse()
        return path

    def width(name):
        return PWR_W if name in POWER else SIG_W

    # Local nets first. Power last, so the wide nets fill what is left.
    order = sorted(pads_by_net, key=lambda n: (1 if n in POWER else 0, len(pads_by_net[n])))
    failed = []
    for name in order:
        pads = pads_by_net[name]
        if len(pads) < 2:
            continue
        nid = nid_of(name)
        w = width(name)
        t0 = time.time()
        paint_pad(*pads[0])
        anchored = [pads[0]]
        remaining = list(pads[1:])
        print(f"route {name} {len(pads)}", flush=True)
        while remaining:
            best_i, best_d = 0, 1e18
            for i, (x, y, _r) in enumerate(remaining):
                d = min((x - ax) ** 2 + (y - ay) ** 2 for ax, ay, _ar in anchored)
                if d < best_d:
                    best_d, best_i = d, i
            x, y, r = remaining.pop(best_i)
            anchored.append((x, y, r))
            path = bfs(x, y, r, nid)
            if path is None:
                failed.append(name)
                print(f"fail {name} at {x:.2f},{y:.2f} left {len(remaining)+1}", flush=True)
                break
            if path:
                lay_path(board, name, path, w, pads)
                for ix, iy, layer in path:
                    j = gidx(ix, iy)
                    if j >= 0:
                        copper[layer][j] = 1
                    stamp_trace(ix, iy, layer, nid)
                for a, b in zip(path, path[1:]):
                    if a[2] != b[2]:
                        stamp_via_halo(a[0], a[1], nid)
            paint_pad(x, y, r)
        print(f"  {name} {time.time()-t0:.1f}s", flush=True)
    return failed


def lay_path(board, name, path, width, pads):
    item = NETS[name]

    def nearest_pad(x, y):
        best, bd = None, 1.2
        for px, py, r in pads:
            d = math.hypot(px - x, py - y)
            if d < bd and d <= r + 0.35:
                best, bd = (px, py), d
        return best

    pts_layer = []
    for ix, iy, layer in path:
        pts_layer.append((ix * CELL, iy * CELL, layer))
    if pts_layer:
        snap = nearest_pad(pts_layer[0][0], pts_layer[0][1])
        if snap:
            pts_layer[0] = (snap[0], snap[1], pts_layer[0][2])
        snap = nearest_pad(pts_layer[-1][0], pts_layer[-1][1])
        if snap:
            pts_layer[-1] = (snap[0], snap[1], pts_layer[-1][2])

    def emit(x1, y1, x2, y2, layer):
        if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6:
            return
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(MM(x1, y1))
        t.SetEnd(MM(x2, y2))
        t.SetWidth(MM(width))
        t.SetLayer(pcbnew.F_Cu if layer == 0 else pcbnew.B_Cu)
        t.SetNet(item)
        board.Add(t)

    run = [pts_layer[0]]
    for a, b in zip(pts_layer, pts_layer[1:]):
        if a[2] != b[2]:
            flush(emit, run)
            via = pcbnew.PCB_VIA(board)
            via.SetPosition(MM(a[0], a[1]))
            via.SetWidth(MM(0.6))
            via.SetDrill(MM(0.3))
            via.SetNet(item)
            board.Add(via)
            run = [b]
        else:
            run.append(b)
    flush(emit, run)


def flush(emit, run):
    if len(run) < 2:
        return
    pts = [(run[0][0], run[0][1])]
    layer = run[0][2]
    for cur in run[1:]:
        if len(pts) >= 2:
            x1, y1 = pts[-2]
            x2, y2 = pts[-1]
            x3, y3 = cur[0], cur[1]
            if abs((x2 - x1) * (y3 - y2) - (y2 - y1) * (x3 - x2)) < 1e-6:
                pts[-1] = (x3, y3)
                continue
        pts.append((cur[0], cur[1]))
    for a, b in zip(pts, pts[1:]):
        emit(a[0], a[1], b[0], b[1], layer)


def write_pinout(labels, board):
    lines = [
        "# Header pinout",
        "",
        "Pin 1 is the square pad. Confirm it against the module in your hand.",
        "CS of the display is not a GPIO. Solder it to a GND pin on J3.",
        "GPIO19 is the Lehle, active low. GPIO13 is the spare switch.",
        "GPIO4 is parked at midscale by R17 and R18. It is not a knob.",
        "",
    ]
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        if ref not in labels:
            continue
        lines.append(f"## {ref} {fp.GetValue()}")
        lines.append("")
        pins = sorted(fp.Pads(), key=lambda p: int(p.GetNumber() or 0))
        for p, label in zip(pins, labels[ref]):
            pos = p.GetPosition()
            lines.append(
                f"- {p.GetNumber()}: {label} ({pcbnew.ToMM(pos.x):.2f}, {pcbnew.ToMM(pos.y):.2f}) mm"
            )
        lines.append("")
    path = OUT / "PINOUT.md"
    path.write_text("\n".join(lines) + "\n")
    return path


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    board, labels = build()
    issues = pad_issues(board)
    if os.environ.get("PLACE_ONLY"):
        print(f"PLACEMENT {len(issues)}")
        print("\n".join(issues[:80]))
        sys.exit(0 if not issues else 2)
    if issues:
        print(f"PLACEMENT {len(issues)}")
        print("\n".join(issues[:60]))
        pcbnew.SaveBoard(str(BOARD_PATH), board)
        sys.exit(2)
    print("placement clean")
    write_pinout(labels, board)
    if os.environ.get("EXPORT_DSN"):
        dsn = OUT / "scentless-apprentice.dsn"
        pcbnew.SaveBoard(str(BOARD_PATH), board)
        ok = pcbnew.ExportSpecctraDSN(board, str(dsn))
        print("dsn", ok, dsn)
        return
    failed = route(board)
    pcbnew.SaveBoard(str(BOARD_PATH), board)
    print("failed nets", failed)
    print("wrote", BOARD_PATH)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
