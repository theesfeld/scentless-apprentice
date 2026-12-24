#!/usr/bin/env python3
"""1590BB lid, walls, drop-in chassis, drill package, clearance.

Coordinate frame, millimetres, Y up:
  +X heel / 9V,  -X toe / player,  +Z player's right = input,  -Z output.
  Outside box: X ±59.75, Y -30..0, Z ±47. Lid plate Y 2..4.
  f = distance from the outside toe end = X+59.75
  l = distance from the outside output edge = Z+47
  h = distance from the outside bottom = Y+30
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import trimesh
from ezdxf import units
from ezdxf.enums import TextEntityAlignment
import ezdxf
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

ROOT = Path("/home/tj/Projects/pedalpower/MT2_ESP32_Pedal/1590BB")
CAD = ROOT / "CAD"
FAB3 = ROOT / "FAB" / "3D"
GLB = Path("/tmp/1590bb/1590BB.glb")

# Frozen from the Hammond mesh + the 1590BB drawing. Do not invent.
OUT_X = 59.75
OUT_Z = 47.0
OUT_Y0 = -30.0
LID_TOP = 4.0
LID_BOT = 2.0
FLOOR_TOP = -27.5
INNER_X = 55.5
INNER_Z = 43.2

# Glass, QD / Raystar 2.4" class, outline of the backlight metal, not the hobby PCB.
GLASS_X = 42.72
GLASS_Z = 60.26
GLASS_T = 2.30
GLASS_CX, GLASS_CZ = 6.0, 0.0
WIN_X, WIN_Z = 35.0, 47.0  # inside the 36.72 x 48.96 active area

STOMP = (-42.0, 0.0, 12.5)
LED = (-8.0, -37.5, 6.35)
KNOB_X = 38.0
KNOB_Z = (-30.0, -10.0, 10.0, 30.0)
KNOB_D = 7.2

JACK_X, JACK_Y, JACK_D = -38.0, -15.0, 9.5
# Z=36 puts the jack beside the PCB (PCB stops at Z=26) and on the flat of the back wall.
DC = (59.75, -16.0, 33.0, 12.7)  # x on the outer back face, y, z, dia
TOG = (-47.0, -16.0, 0.0, 6.0)  # output wall, mid-box, clear of the jack and the LCD towers
# Drawn Cliff stack: thread 9.00 through the wall, flange 2.50, terminal block 4.50.
# Inside keep-out is the 4.50 block plus 3.5 mm to dress the lugs. Not a measured sample.
DC_IN = 8.0
# L-board plus an input-side strip. The battery occupies X<28 and |Z|<16.
# Heel reaches Z=40 but stops at X=48 past Z=23 so the Cliff keep-out stays clear.
# Input strip is Z 17..31 at X 6..28, and Z 31..40 at X 6..17 (tower at X=22, Z=36).
PCB_X0, PCB_X1 = 6.0, 52.0
PCB_Z0, PCB_Z1 = -32.0, 40.0
# Matched to the KiCad mounting holes. Radius 3.2 keeps the plastic on the laminate.
POSTS = ((47.2, -16.8), (39.4, 36.8), (42.8, 12.0), (36.5, 29.5))


def f_of(x):
    return round(x + OUT_X, 2)

def l_of(z):
    return round(z + OUT_Z, 2)

def h_of(y):
    return round(y - OUT_Y0, 2)


def holes():
    rows = []
    def add(ref, face, fn, x, y, z, dia, process, part):
        rows.append({
            "ref": ref, "face": face, "function": fn,
            "f_mm": f_of(x), "l_mm": l_of(z), "h_mm": h_of(y),
            "x_mm": x, "y_mm": y, "z_mm": z,
            "diameter_mm": dia, "process": process, "part": part,
        })
    add("H1", "lid", "footswitch", STOMP[0], 3.0, STOMP[1], STOMP[2], "drill",
        "Lehle SWITCH BTN order 3000, M12x0.75, drawing hole 12.5")
    add("H2", "lid", "LED", LED[0], 3.0, LED[1], LED[2], "drill",
        "Lumex SSH-LX5091 holder, 5 mm LED")
    for i, z in enumerate(KNOB_Z, 1):
        add(f"H{2+i}", "lid", f"knob {i}", KNOB_X, 3.0, z, KNOB_D, "drill",
            "Bourns PDB181-E415K-103B, M7x0.75")
    add("H7", "output wall", "output jack", JACK_X, JACK_Y, -OUT_Z, JACK_D, "drill",
        "Switchcraft 11, 3/8-32")
    add("H8", "input wall", "input jack", JACK_X, JACK_Y, OUT_Z, JACK_D, "drill",
        "Switchcraft 12B, 3/8-32, ring is battery minus")
    add("H9", "back wall", "DC jack", DC[0], DC[1], DC[2], DC[3], "drill",
        "Cliff FC681473 isolated, thread M12.7, drill the thread major")
    add("H10", "output wall", "spare toggle", TOG[2], TOG[1], -OUT_Z, TOG[3], "drill",
        "subminiature SPDT solder-lug, 1/4 in bushing, confirm the bushing drawing before drilling")
    return rows


def window():
    return {
        "ref": "W1",
        "face": "lid",
        "cx": GLASS_CX, "cz": GLASS_CZ,
        "size_x": WIN_X, "size_z": WIN_Z,
        "f_center": f_of(GLASS_CX), "l_center": l_of(GLASS_CZ),
        "process": "mill, corners R1.5, or drill-and-file",
        "note": "Opening is inside the 36.72 x 48.96 active area so the bezel covers the border. Glass outline is 42.72 x 60.26 and is not a hole.",
    }


def load_mesh():
    scene = trimesh.load(GLB, force="scene")
    parts = []
    for name in scene.graph.nodes:
        try:
            T, geom = scene.graph.get(name)
        except Exception:
            continue
        if geom is None or geom not in scene.geometry:
            continue
        m = scene.geometry[geom].copy()
        m.apply_transform(T)
        m.apply_scale(1000.0)
        parts.append((name, m))
    return parts


def aabb_hit(a, b, gap=0.4):
    return not (
        a[1][0] < b[0][0] + gap or a[0][0] > b[1][0] - gap or
        a[1][1] < b[0][1] + gap or a[0][1] > b[1][1] - gap or
        a[1][2] < b[0][2] + gap or a[0][2] > b[1][2] - gap
    )


def cyl_aabb(x, y0, y1, z, r):
    return np.array([[x - r, min(y0, y1), z - r], [x + r, max(y0, y1), z + r]])


def box_aabb(x0, x1, y0, y1, z0, z1):
    return np.array([[min(x0, x1), min(y0, y1), min(z0, z1)],
                      [max(x0, x1), max(y0, y1), max(z0, z1)]])


def envelopes():
    """Solid envelopes inside the box. Conservative where a datasheet depth was not a single clean number."""
    env = []
    # Lehle: thread 15 mm, plate 2 mm, so about 13 mm of metal under the underside.
    env.append(("lehle-body", cyl_aabb(STOMP[0], LID_BOT - 13.0, LID_BOT, STOMP[1], 6.2)))
    env.append(("led-holder", cyl_aabb(LED[0], LID_BOT - 7.1, LID_BOT, LED[1], 4.0)))
    # Bourns body is Ø17. Stack below the lid is taken as 14 mm including lugs, which is conservative.
    for i, z in enumerate(KNOB_Z, 1):
        env.append((f"pot{i}", cyl_aabb(KNOB_X, LID_BOT - 14.0, LID_BOT, z, 8.5)))
    # Switchcraft body 0.75 in dia, about 18.8 mm behind the panel. Inner face ≈ outer 47 - 2.25 wall.
    inner_z = OUT_Z - 2.25
    env.append(("jack-out", cyl_aabb_x(JACK_X, JACK_Y, -inner_z, -inner_z + 18.8, 9.6)))
    env.append(("jack-in", cyl_aabb_x(JACK_X, JACK_Y, inner_z - 18.8, inner_z, 9.6)))
    inner_x = OUT_X - 2.25
    env.append(("dc-keepout", box_aabb(inner_x - DC_IN, inner_x, DC[1] - 8.0, DC[1] + 8.0, DC[2] - 8.0, DC[2] + 8.0)))
    env.append(("toggle", box_aabb(TOG[2] - 6, TOG[2] + 6, TOG[1] - 8, TOG[1] + 8, -inner_z, -inner_z + 12)))
    # Glass just under the lid. Gasket 0.4.
    gx0, gx1 = GLASS_CX - GLASS_X / 2, GLASS_CX + GLASS_X / 2
    gz0, gz1 = GLASS_CZ - GLASS_Z / 2, GLASS_CZ + GLASS_Z / 2
    glass_top = LID_BOT - 0.4
    env.append(("glass", box_aabb(gx0, gx1, glass_top - GLASS_T, glass_top, gz0, gz1)))
    # Battery on a 2.2 mm plate. IEC 6F22 envelope 48.5 x 26.5 x 17.5, long axis along X.
    plate_top = FLOOR_TOP + 2.2
    bat_x1 = 26.0
    bat_x0 = bat_x1 - 48.5
    env.append(("battery", box_aabb(bat_x0, bat_x1, plate_top, plate_top + 17.5, -13.3, 13.3)))
    # Battery occupies X<28 and |Z|<16, so that rectangle is not copper.
    # Past Z=23 the heel stops at X=48 (Cliff keep-out). Input strip avoids the tower.
    # 3 mm standoff. Board bottom -22.3, 8 mm parts top about -12.7, under the pot keep-out at -12.
    standoff = 3.0
    board_bot = plate_top + standoff
    top = board_bot + 1.6 + 8.0
    env.append(("pcb-wing", box_aabb(6.0, 52.0, board_bot, top, -32.0, -16.0)))
    env.append(("pcb-heel", box_aabb(28.0, 52.0, board_bot, top, -16.0, 23.0)))
    env.append(("pcb-heel-ext", box_aabb(28.0, 48.0, board_bot, top, 23.0, 40.0)))
    env.append(("pcb-input", box_aabb(6.0, 28.0, board_bot, top, 17.0, 31.0)))
    env.append(("pcb-input-far", box_aabb(6.0, 17.0, board_bot, top, 31.0, 40.0)))
    for x, z in ((-20.0, -37.2), (-20.0, 36.0), (22.0, -37.2), (22.0, 36.0)):
        env.append((f"tower-{x:.0f}-{z:.0f}", cyl_aabb(x, plate_top, plate_top + 22.4, z, 3.6)))
    return env


def cyl_aabb_x(x, y, z0, z1, r):
    return np.array([[x - r, y - r, min(z0, z1)], [x + r, y + r, max(z0, z1)]])


def clearance(parts):
    env = envelopes()
    screws = []
    for name, m in parts:
        if name.startswith("SC530"):
            screws.append((name, np.array(m.bounds)))
    lines = []
    hits = 0
    # parts vs parts
    for i in range(len(env)):
        for j in range(i + 1, len(env)):
            n1, a = env[i]
            n2, b = env[j]
            # glass vs pot is the pair that matters; battery vs pcb too
            if aabb_hit(a, b, 0.8):
                hits += 1
                lines.append(f"HIT  {n1}  vs  {n2}")
            else:
                # report the tight gaps worth knowing
                gap = aabb_gap(a, b)
                if gap < 6:
                    lines.append(f"GAP {gap:5.1f}  {n1}  vs  {n2}")
    # solid envelopes vs the four cover screws
    for name, a in env:
        for sn, sb in screws:
            if aabb_hit(a, sb, 0.6):
                hits += 1
                lines.append(f"HIT  {name} vs {sn}")
    # holes vs screws
    for h in holes():
        if h["face"] != "lid":
            continue
        r = h["diameter_mm"] / 2
        ha = cyl_aabb(h["x_mm"], 2, 4, h["z_mm"], r)
        for sn, sb in screws:
            if aabb_hit(ha, sb, 1.0):
                hits += 1
                lines.append(f"HIT  {h['ref']} hole vs {sn}")
    # window vs screws and vs other lid holes
    w = window()
    wa = box_aabb(w["cx"] - w["size_x"] / 2, w["cx"] + w["size_x"] / 2, 2, 4,
                  w["cz"] - w["size_z"] / 2, w["cz"] + w["size_z"] / 2)
    for sn, sb in screws:
        if aabb_hit(wa, sb, 1.0):
            hits += 1
            lines.append(f"HIT  window vs {sn}")
    for h in holes():
        if h["face"] != "lid":
            continue
        ha = cyl_aabb(h["x_mm"], 2, 4, h["z_mm"], h["diameter_mm"] / 2 + 1.5)
        if aabb_hit(wa, ha, 0.2):
            hits += 1
            lines.append(f"HIT  window vs {h['ref']}")
    # lid holes inside the plate, 7 mm from the mesh lid edge
    for h in holes():
        if h["face"] != "lid":
            continue
        r = h["diameter_mm"] / 2
        if abs(h["x_mm"]) + r > 58.0 or abs(h["z_mm"]) + r > 45.0:
            hits += 1
            lines.append(f"HIT  {h['ref']} leaves the lid plate")
    lines.append(f"HITS {hits}")
    return hits, lines


def aabb_gap(a, b):
    # positive gap, negative if overlapping, per axis, report the largest separating axis (true gap)
    gaps = []
    for k in range(3):
        gaps.append(max(a[0][k] - b[1][k], b[0][k] - a[1][k]))
    return float(max(gaps))


def write_csv(rows, win):
    CAD.mkdir(parents=True, exist_ok=True)
    path = CAD / "holes.csv"
    fields = ["ref", "face", "function", "f_mm", "l_mm", "h_mm", "x_mm", "y_mm", "z_mm",
              "diameter_mm", "process", "part"]
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows(rows)
        w.writerow({
            "ref": "W1", "face": "lid", "function": "LCD window",
            "f_mm": win["f_center"], "l_mm": win["l_center"], "h_mm": h_of(3),
            "x_mm": win["cx"], "y_mm": 3, "z_mm": win["cz"],
            "diameter_mm": "", "process": win["process"],
            "part": f"rectangle {win['size_x']} x {win['size_z']} mm, {win['note']}",
        })
    return path


def write_dxf(rows, win):
    doc = ezdxf.new("R2010", units=units.MM)
    msp = doc.modelspace()
    doc.layers.add("OUTLINE", color=7)
    doc.layers.add("DRILL", color=1)
    doc.layers.add("WINDOW", color=5)
    doc.layers.add("GLASS", color=3)
    doc.layers.add("NOTE", color=2)
    # outside and lid plate
    msp.add_lwpolyline([(-OUT_X, -OUT_Z), (OUT_X, -OUT_Z), (OUT_X, OUT_Z), (-OUT_X, OUT_Z)],
                       close=True, dxfattribs={"layer": "OUTLINE"})
    msp.add_lwpolyline([(-58.6, -45.9), (58.6, -45.9), (58.6, 45.9), (-58.6, 45.9)],
                       close=True, dxfattribs={"layer": "OUTLINE"})
    for h in rows:
        if h["face"] != "lid":
            continue
        msp.add_circle((h["x_mm"], h["z_mm"]), h["diameter_mm"] / 2, dxfattribs={"layer": "DRILL"})
        msp.add_text(h["ref"], height=2.2, dxfattribs={"layer": "NOTE"}).set_placement(
            (h["x_mm"] + 4, h["z_mm"] + 4), align=TextEntityAlignment.LEFT)
    x0, z0 = win["cx"] - win["size_x"] / 2, win["cz"] - win["size_z"] / 2
    x1, z1 = win["cx"] + win["size_x"] / 2, win["cz"] + win["size_z"] / 2
    msp.add_lwpolyline([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], close=True, dxfattribs={"layer": "WINDOW"})
    gx0, gz0 = GLASS_CX - GLASS_X / 2, GLASS_CZ - GLASS_Z / 2
    gx1, gz1 = GLASS_CX + GLASS_X / 2, GLASS_CZ + GLASS_Z / 2
    msp.add_lwpolyline([(gx0, gz0), (gx1, gz0), (gx1, gz1), (gx0, gz1)], close=True, dxfattribs={"layer": "GLASS"})
    # 100 mm scale bar
    msp.add_line((-50, -55), (50, -55), dxfattribs={"layer": "NOTE"})
    msp.add_text("100 mm  PRINT 1:1  MEASURE THIS BAR", height=2.5, dxfattribs={"layer": "NOTE"}).set_placement(
        (-50, -60), align=TextEntityAlignment.LEFT)
    msp.add_text("+X heel/9V    -X toe    +Z input/right    -Z output/left    view from above",
                 height=2.2, dxfattribs={"layer": "NOTE"}).set_placement((-50, 52), align=TextEntityAlignment.LEFT)
    path = CAD / "1590BB-lid.dxf"
    doc.saveas(path)
    # wall holes as a second dxf, developed, not a fake flat pattern of the whole box
    doc2 = ezdxf.new("R2010", units=units.MM)
    ms = doc2.modelspace()
    doc2.layers.add("DRILL", color=1)
    doc2.layers.add("NOTE", color=2)
    ms.add_text("WALL HOLES. f from toe, h from outside bottom. Not a wrap of the shell.", height=3,
                dxfattribs={"layer": "NOTE"}).set_placement((0, 40), align=TextEntityAlignment.LEFT)
    y = 20
    for h in rows:
        if h["face"] == "lid":
            continue
        ms.add_circle((h["f_mm"], h["h_mm"]), h["diameter_mm"] / 2, dxfattribs={"layer": "DRILL"})
        ms.add_text(f"{h['ref']} {h['face']} dia {h['diameter_mm']}", height=2.5,
                    dxfattribs={"layer": "NOTE"}).set_placement((h["f_mm"] + 8, h["h_mm"]), align=TextEntityAlignment.LEFT)
        y -= 8
    path2 = CAD / "1590BB-walls.dxf"
    doc2.saveas(path2)
    return path, path2


def write_pdf(rows, win):
    path = CAD / "1590BB-drill.pdf"
    c = canvas.Canvas(str(path), pagesize=landscape(A3))
    # 1:1. Origin on the page.
    ox, oy = 40 * mm, 30 * mm

    def P(x, z):
        return ox + (x + OUT_X) * mm, oy + (z + OUT_Z) * mm

    c.setTitle("1590BB drill 1:1")
    c.setFont("Times-Bold", 14)
    c.drawString(20 * mm, 285 * mm, "Scentless Apprentice 1590BB lid, viewed from above. Print at 100%. Measure the 100 mm bar.")
    c.setFont("Times-Roman", 9)
    c.drawString(20 * mm, 278 * mm, "+X is the heel (9V). -X is the toe. +Z is the input, your right. -Z is the output.")
    c.setStrokeColorRGB(0.2, 0.2, 0.2)
    c.setLineWidth(0.6)
    corners = [P(-OUT_X, -OUT_Z), P(OUT_X, -OUT_Z), P(OUT_X, OUT_Z), P(-OUT_X, OUT_Z)]
    c.line(corners[0][0], corners[0][1], corners[1][0], corners[1][1])
    c.line(corners[1][0], corners[1][1], corners[2][0], corners[2][1])
    c.line(corners[2][0], corners[2][1], corners[3][0], corners[3][1])
    c.line(corners[3][0], corners[3][1], corners[0][0], corners[0][1])
    # window
    x0, z0 = win["cx"] - win["size_x"] / 2, win["cz"] - win["size_z"] / 2
    x1, z1 = win["cx"] + win["size_x"] / 2, win["cz"] + win["size_z"] / 2
    p0, p1 = P(x0, z0), P(x1, z1)
    c.setStrokeColorRGB(0.1, 0.2, 0.6)
    c.rect(p0[0], p0[1], p1[0] - p0[0], p1[1] - p0[1], stroke=1, fill=0)
    c.setFillColorRGB(0.1, 0.2, 0.6)
    c.setFont("Times-Roman", 7)
    c.drawString(p0[0] + 2, (p0[1] + p1[1]) / 2, f"W1  {win['size_x']} x {win['size_z']}")
    c.setStrokeColorRGB(0.7, 0.1, 0.1)
    c.setFillColorRGB(0.7, 0.1, 0.1)
    for h in rows:
        if h["face"] != "lid":
            continue
        cx, cy = P(h["x_mm"], h["z_mm"])
        r = h["diameter_mm"] / 2 * mm
        c.circle(cx, cy, r, stroke=1, fill=0)
        c.setFont("Times-Bold", 6)
        c.drawString(cx + r + 1, cy, f"{h['ref']}  {h['diameter_mm']}")
    # scale bar 100 mm
    c.setStrokeColorRGB(0, 0, 0)
    c.setFillColorRGB(0, 0, 0)
    c.setLineWidth(1.2)
    bx, by = 30 * mm, 16 * mm
    c.line(bx, by, bx + 100 * mm, by)
    c.line(bx, by - 2 * mm, bx, by + 2 * mm)
    c.line(bx + 100 * mm, by - 2 * mm, bx + 100 * mm, by + 2 * mm)
    c.setFont("Times-Bold", 9)
    c.drawString(bx, by + 3 * mm, "100 mm. If this bar is not 100 mm, the page was scaled. Do not drill from it.")
    # table
    c.setFont("Times-Roman", 8)
    ty = 12 * mm
    c.drawString(160 * mm, 200 * mm, "Wall holes. f from the toe end, h from the outside bottom.")
    yy = 194 * mm
    for h in rows:
        if h["face"] == "lid":
            continue
        c.drawString(160 * mm, yy, f"{h['ref']}  {h['face']}  dia {h['diameter_mm']}  f {h['f_mm']}  h {h['h_mm']}  {h['part'][:64]}")
        yy -= 5 * mm
    c.showPage()
    # page 2, the numbers
    c.setFont("Times-Bold", 14)
    c.drawString(20 * mm, 280 * mm, "Hole table. Millimetres. f from the toe, l from the output edge, h from the outside bottom.")
    c.setFont("Times-Roman", 8)
    y = 270 * mm
    c.drawString(20 * mm, y, "ref   face          f      l      h      dia    part")
    y -= 6 * mm
    for h in rows:
        c.drawString(20 * mm, y, f"{h['ref']:4}  {h['face']:12}  {h['f_mm']:6}  {h['l_mm']:6}  {h['h_mm']:6}  {h['diameter_mm']:5}  {h['part'][:90]}")
        y -= 5 * mm
    y -= 4 * mm
    c.drawString(20 * mm, y, f"W1  lid window {win['size_x']} x {win['size_z']} centered f {win['f_center']}  l {win['l_center']}. {win['note']}")
    y -= 8 * mm
    c.setFont("Times-Roman", 9)
    notes = [
        "The Hammond drawing is the shell. This sheet is only the holes we add. Do not drill the four existing 6-32 cover screws.",
        "Lid plate is 2.00 mm, measured on the Hammond mesh (top face Y=4, underside Y=2). A clone can be 0.5 to 1 mm off. Measure the shell in your hand.",
        "Print page 1 at 100 percent. The 100 mm bar is the check. Hammond's own printed title block is not a locating reference.",
        "DC drill is 12.7 mm, the M12.7 thread major on Cliff FC681473 rev 5. The drawing's separate recommended-panel callout was not a single clean number.",
        "Toggle hole is 6.0 mm for a 1/4-40 subminiature bushing. Confirm the bushing on the switch you buy before this hole is cut.",
        "Pot stack under the lid is drawn as 14 mm, conservative. The Bourns sheet does not give one clean depth for the E415K lug style.",
    ]
    for n in notes:
        c.drawString(20 * mm, y, n[:140])
        y -= 5 * mm
    c.save()
    return path


def extrude_xz(poly: Polygon, y0, height):
    # shapely x = CAD X, shapely y = CAD Z. Extrude along mesh Z, then map to CAD Y.
    m = trimesh.creation.extrude_polygon(poly, height=height)
    v = m.vertices.copy()
    m.vertices = np.column_stack([v[:, 0], v[:, 2] + y0, v[:, 1]])
    return m


def write_stls():
    FAB3.mkdir(parents=True, exist_ok=True)
    # floor plate, clear of the four screw bosses
    plate = box(-54.0, -41.0, 54.0, 41.0)
    for sx, sz in ((54.75, 42.0), (54.75, -42.0), (-54.75, 42.0), (-54.75, -42.0)):
        plate = plate.difference(Point(sx, sz).buffer(8.0))
    # corner relief already, and a notch so the DC keep-out is not under plastic
    plate = plate.difference(box(46.0, 23.0, 54.0, 41.0))
    floor = extrude_xz(plate, FLOOR_TOP, 2.2)
    # battery cradle walls, 8 mm tall, open top, sitting on the plate
    bat = box(26.0 - 48.5 - 1.2, -13.3 - 1.2, 26.0 + 1.2, 13.3 + 1.2)
    bat_in = box(26.0 - 48.5 + 1.0, -13.3 + 1.0, 26.0 - 1.0, 13.3 - 1.0)
    walls = bat.difference(bat_in)
    cradle = extrude_xz(walls, FLOOR_TOP + 2.2, 8.0)
    # LCD towers
    towers = []
    for x, z in ((-20.0, -37.2), (-20.0, 36.0), (22.0, -37.2), (22.0, 36.0)):
        col = Point(x, z).buffer(3.6).difference(Point(x, z).buffer(1.3))
        towers.append(extrude_xz(col, FLOOR_TOP + 2.2, 22.4))
    # 3 mm standoff. Tails clear the plate. A 6 mm post lifts an 8 mm part into the pot keep-out.
    posts = []
    for x, z in POSTS:
        col = Point(x, z).buffer(3.2).difference(Point(x, z).buffer(1.6))
        posts.append(extrude_xz(col, FLOOR_TOP + 2.2, 3.0))
    chassis = trimesh.util.concatenate([floor, cradle, *towers, *posts])
    chassis_path = FAB3 / "chassis.stl"
    chassis.export(chassis_path)
    # clamp ring, captures the glass. Outer past the glass, inner is the window.
    outer = box(GLASS_CX - GLASS_X / 2 - 3.0, GLASS_CZ - GLASS_Z / 2 - 3.0,
                GLASS_CX + GLASS_X / 2 + 3.0, GLASS_CZ + GLASS_Z / 2 + 3.0)
    inner = box(GLASS_CX - WIN_X / 2, GLASS_CZ - WIN_Z / 2, GLASS_CX + WIN_X / 2, GLASS_CZ + WIN_Z / 2)
    ring = outer.difference(inner)
    # arms out to the towers so the ring actually lands on them
    for x, z in ((-20.0, -37.2), (-20.0, 36.0), (22.0, -37.2), (22.0, 36.0)):
        ring = unary_union([ring, Point(x, z).buffer(5.0)])
    clamp = extrude_xz(ring, LID_BOT - 0.4 - GLASS_T - 2.2, 2.2)
    clamp_path = FAB3 / "lcd-clamp.stl"
    clamp.export(clamp_path)
    return chassis_path, clamp_path, chassis, clamp


def write_clearance(hits, lines):
    path = ROOT / "CLEARANCE.txt"
    text = [
        "Clearance against /tmp/1590bb/1590BB.glb and the envelopes in build_mech.py.",
        "A HIT is a real overlap of the envelopes. A GAP line is a pair closer than 6 mm.",
        "The Cliff inward length and the Bourns lug depth are keep-outs, not a measured body.",
        "This is a mesh check. It is not a fit in a physical shell.",
        "",
        *lines,
        "",
    ]
    path.write_text("\n".join(text))
    return path


def write_layout_json():
    data = {
        "frame": "Y-up mm. +X heel/9V, -X toe, +Z input/right, -Z output/left.",
        "stomp": {"x": STOMP[0], "z": STOMP[1], "d": STOMP[2]},
        "led": {"x": LED[0], "z": LED[1], "d": LED[2]},
        "knobs": {"x": KNOB_X, "z": list(KNOB_Z), "d": KNOB_D},
        "glass": {"cx": GLASS_CX, "cz": GLASS_CZ, "sx": GLASS_X, "sz": GLASS_Z, "t": GLASS_T},
        "window": {"sx": WIN_X, "sz": WIN_Z},
        "jacks": {"x": JACK_X, "y": JACK_Y, "d": JACK_D},
        "dc": {"x": DC[0], "y": DC[1], "z": DC[2], "d": DC[3]},
        "toggle": {"x": TOG[2], "y": TOG[1], "z": -OUT_Z, "d": TOG[3]},
        "battery": {"x1": 26.0, "length": 48.5, "z": 13.3, "h": 17.5},
        "pcb": {
            "x0": PCB_X0, "x1": PCB_X1, "z0": PCB_Z0, "z1": PCB_Z1,
            "notch_battery": {"x0": 6.0, "x1": 28.0, "z0": -16.0, "z1": 16.0},
            "input_strip": {"x0": 6.0, "x1": 28.0, "z0": 17.0, "z1": 31.0},
            "input_far": {"x0": 6.0, "x1": 17.0, "z0": 31.0, "z1": 40.0},
            "dc_notch": {"x0": 48.0, "x1": 52.0, "z0": 23.0, "z1": 40.0},
            "posts": [list(p) for p in POSTS],
        },
        "dc_keep_in_mm": DC_IN,
        "lid_top": LID_TOP, "lid_bot": LID_BOT, "floor": FLOOR_TOP,
    }
    path = CAD / "layout.json"
    path.write_text(json.dumps(data, indent=2))
    return path


def main():
    rows = holes()
    win = window()
    parts = load_mesh()
    hits, lines = clearance(parts)
    write_csv(rows, win)
    write_dxf(rows, win)
    write_pdf(rows, win)
    write_stls()
    write_clearance(hits, lines)
    write_layout_json()
    print("\n".join(lines))
    print("wrote", ROOT)


if __name__ == "__main__":
    main()
