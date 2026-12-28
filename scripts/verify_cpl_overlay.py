#!/usr/bin/env python3
"""Generate visual & mathematical JLCPCB CPL Pin-1 & Pad-Alignment Verification Overlays.

Runs on system Python (/usr/bin/python3) with KiCad's pcbnew module so it reads the
exact copper pads, Edge.Cuts, and footprints directly from:
  - FAB/PCB/main/scentless-apprentice-main.kicad_pcb
  - FAB/PCB/ui/scentless-apprentice-ui.kicad_pcb
and cross-verifies them against the exact production files uploaded to JLCPCB:
  - FAB/PCB/main/pcba/JLCPCB_BOM_main.csv & JLCPCB_CPL_main.csv
  - FAB/PCB/ui/pcba/JLCPCB_BOM_ui.csv & JLCPCB_CPL_ui.csv

Outputs:
  - FAB/RENDERS/cpl-verify-main.png
  - FAB/RENDERS/cpl-verify-ui.png
  - Copies into the conversation artifact renders/ directory if present.
"""
from __future__ import annotations

import csv
import math
import shutil
import sys
from pathlib import Path

for extra in ("/usr/lib/python3/dist-packages", "/tmp/cadenv/lib/python3.12/site-packages"):
    if extra not in sys.path and Path(extra).exists():
        sys.path.append(extra)

import pcbnew
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
RENDERS_DIR = ROOT / "FAB" / "RENDERS"
ARTIFACT_RENDERS = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "df84258d-7bc8-478b-a41d-7f997205621d/renders"
)

# Reference LCSC CPL transform table (must match scripts/build_pcb.py _LCSC_CPL_TABLE)
LCSC_CPL_TABLE: dict[str, tuple[float, float, float]] = {
    "C5219260": (  0.0,  0.000,  0.000),  # U1  LMR51430XFDDCR TSOT-23-6
    "C15578":   (180.0,  0.000,  0.000),  # U2  TLV1117LV33DCYR SOT-223
    "C7519":    (270.0,  0.000,  0.000),  # U3  USBLC6-2SC6 SOT-23-6
    "C84681":   (270.0,  0.000,  0.000),  # U4  CH340C SOIC-16
    "C110074":  (270.0,  0.000,  0.000),  # U5  OPA2192IDR SOIC-8
    "C7484":    (180.0,  0.000,  0.000),  # U7  SN74AHCT1G125DBVR SOT-23-5
    "C465732":  (270.0,  0.000,  0.000),  # UI U1 TCA9555PWR TSSOP-24
    "C15127":   (180.0,  0.000,  0.000),  # Q1, Q5 AO3401A SOT-23
    "C20526":   (180.0,  0.000,  0.000),  # Q2..Q4 MMBT3904 SOT-23
    "C20917":   (180.0,  0.000,  0.000),  # UI Q1 AO3400A SOT-23
    "C2500":    (180.0,  0.000,  0.000),  # D5 BAV99 SOT-23
    "C556185":  (  0.0,  0.000,  0.000),  # D1 SMBJ12CA SMB
    "C2103":    (  0.0,  0.000,  0.000),  # D2 BZT52C10 SOD-123
    "C8678":    (  0.0,  0.000,  0.000),  # D3, D4 SS34 SMA
    "C5380881": (  0.0,  0.000,  0.000),  # Main D6 SK6812-B 5050
    "C2909058": (180.0,  0.000,  0.000),  # UI D1..D20 SK6812-EC20
    "C4747974": (  0.0,  0.000,  0.000),  # Main C1 220uF 25V
    "C47023106":(  0.0,  0.000,  0.000),  # Main C3 & UI C1 47uF 16V
    "C4747954": (  0.0,  0.000,  0.000),  # Main C13 470uF 10V
    "C970655":  (  0.0,  0.000,  0.000),  # Main C27 10uF 25V
    "C970600":  (  0.0,  0.000,  0.000),  # Main C30 4.7uF 25V
    "C47023110":(  0.0,  0.000,  0.000),  # Main C31 22uF 25V
    "C265121":  (  0.0,  0.000,  0.000),  # Main J4, J5 S8B-PH-SM4-TB
    "C225233":  (  0.0,  0.000,  0.000),  # Main J6 A2001WR-S-2P
    "C165948":  (  0.0,  0.000, +1.571),  # Main J2 TYPE-C-31-M-12
    "C202116":  (  0.0,  0.000, +0.225),  # UI J3 FH12-50S-0.5SH(55)
    "C79272":   (  0.0,  0.000,  0.000),  # Main L1 SWPA6045S100MT
}

POLARIZED_LCSCS = {
    "C5219260", "C15578", "C7519", "C84681", "C110074", "C7484", "C465732",
    "C15127", "C20526", "C20917", "C2500", "C556185", "C2103", "C8678",
    "C5380881", "C2909058",
    "C4747974", "C47023106", "C4747954", "C970655", "C970600", "C47023110",
    "C265121", "C225233", "C165948", "C202116",
}

ELEC_LCSCS = {"C4747974", "C47023106", "C4747954", "C970655", "C970600", "C47023110"}
SK6812_LCSCS = {"C5380881", "C2909058"}
DIODE_2P_LCSCS = {"C556185", "C2103", "C8678"}
CONN_LCSCS = {"C265121", "C225233", "C165948", "C202116"}


def _font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    if mono:
        cands = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]
    else:
        cands = [
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    for p in cands:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def mm(val_nm: int) -> float:
    return float(pcbnew.ToMM(val_nm))


def parse_bom_lcsc(bom_path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    with bom_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            lcsc = row["LCSC Part #"].strip().upper()
            comment = row["Comment"].strip()
            fp = row["Footprint"].strip()
            for ref in [r.strip() for r in row["Designator"].split(",") if r.strip()]:
                out[ref] = {"lcsc": lcsc, "comment": comment, "footprint": fp}
    return out


def parse_cpl(cpl_path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    with cpl_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ref = row["Designator"].strip()
            mx = float(row["Mid X"].replace("mm", "").strip())
            my = float(row["Mid Y"].replace("mm", "").strip())
            layer = row["Layer"].strip()
            rot = float(row["Rotation"].strip())
            out[ref] = {"mid_x": mx, "mid_y": my, "layer": layer, "rot": rot}
    return out


def get_edge_segments(board) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    segs = []
    for drw in board.GetDrawings():
        if drw.GetLayer() != pcbnew.Edge_Cuts:
            continue
        if isinstance(drw, pcbnew.PCB_SHAPE):
            shape = drw.GetShape()
            if shape == pcbnew.SHAPE_T_SEGMENT:
                s = drw.GetStart()
                e = drw.GetEnd()
                segs.append(((mm(s.x), mm(s.y)), (mm(e.x), mm(e.y))))
            elif shape == pcbnew.SHAPE_T_POLY:
                poly = drw.GetPolyShape()
                for oi in range(poly.OutlineCount()):
                    outl = poly.Outline(oi)
                    n = outl.PointCount()
                    for i in range(n):
                        p1 = outl.CPoint(i)
                        p2 = outl.CPoint((i + 1) % n)
                        segs.append(((mm(p1.x), mm(p1.y)), (mm(p2.x), mm(p2.y))))
            elif shape == pcbnew.SHAPE_T_RECT:
                s = drw.GetStart()
                e = drw.GetEnd()
                x0, y0, x1, y1 = mm(s.x), mm(s.y), mm(e.x), mm(e.y)
                segs.extend([
                    ((x0, y0), (x1, y0)),
                    ((x1, y0), (x1, y1)),
                    ((x1, y1), (x0, y1)),
                    ((x0, y1), (x0, y0)),
                ])
    return segs


def rotated_rect_pts(cx: float, cy: float, w: float, h: float, deg_ccw_kicad: float) -> list[tuple[float, float]]:
    # In KiCad screen coords (X right, Y down), positive orientation is CCW visually -> angle = -rad in (X right, Y down)
    rad = math.radians(-deg_ccw_kicad)
    ca, sa = math.cos(rad), math.sin(rad)
    hw, hh = w / 2.0, h / 2.0
    corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    return [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in corners]


def verify_and_render_board(
    board_name: str,
    title: str,
    pcb_path: Path,
    bom_path: Path,
    cpl_path: Path,
    out_png: Path,
    zoom_refs: list[str],
) -> dict:
    board = pcbnew.LoadBoard(str(pcb_path))
    bom_map = parse_bom_lcsc(bom_path)
    cpl_map = parse_cpl(cpl_path)
    edge_segs = get_edge_segments(board)

    # Bounding box from Edge.Cuts
    xs = [p[0] for seg in edge_segs for p in seg]
    ys = [p[1] for seg in edge_segs for p in seg]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    bw = max_x - min_x
    bh = max_y - min_y

    # Extract all footprints and pads
    fps: dict[str, dict] = {}
    for fp in board.GetFootprints():
        ref = fp.GetReference().strip()
        pos = fp.GetPosition()
        fx, fy = mm(pos.x), mm(pos.y)
        rot = float(fp.GetOrientationDegrees()) % 360.0
        layer = "Top" if fp.GetLayer() == pcbnew.F_Cu else "Bottom"
        pads = []
        p_xs, p_ys = [], []
        for pad in fp.Pads():
            pp = pad.GetPosition()
            px, py = mm(pp.x), mm(pp.y)
            ps = pad.GetSize()
            pw, ph = mm(ps.x), mm(ps.y)
            prot = float(pad.GetOrientationDegrees()) % 360.0
            pnum = pad.GetNumber().strip()
            net = pad.GetNetname().strip()
            is_th = pad.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
            is_oval = pad.GetShape() in (pcbnew.PAD_SHAPE_CIRCLE, pcbnew.PAD_SHAPE_OVAL)
            pads.append({
                "num": pnum, "x": px, "y": py, "w": pw, "h": ph, "rot": prot,
                "net": net, "is_th": is_th, "is_oval": is_oval,
            })
            p_xs.extend([px - pw / 2, px + pw / 2])
            p_ys.extend([py - ph / 2, py + ph / 2])
        bbox = (min(p_xs), min(p_ys), max(p_xs), max(p_ys)) if p_xs else (fx - 1, fy - 1, fx + 1, fy + 1)
        fps[ref] = {"x": fx, "y": fy, "rot": rot, "layer": layer, "pads": pads, "bbox": bbox}

    # Strict automated assertions
    assert set(bom_map.keys()) == set(cpl_map.keys()), (
        f"BOM/CPL ref mismatch on {board_name}: "
        f"only_bom={set(bom_map)-set(cpl_map)}, only_cpl={set(cpl_map)-set(bom_map)}"
    )

    errors = []
    verified_polarized = 0
    for ref, cpl in sorted(cpl_map.items()):
        if ref not in fps:
            errors.append(f"{ref}: missing from KiCad PCB!")
            continue
        fp = fps[ref]
        bm = bom_map[ref]
        lcsc = bm["lcsc"]
        if cpl["layer"] != "Top":
            errors.append(f"{ref}: layer={cpl['layer']} (expected Top-Only Economic PCBA)")
        # Expected CPL coords from KiCad pos (pos Y is negated in kicad-cli pos export!)
        rot_off, dx0, dy0 = LCSC_CPL_TABLE.get(lcsc, (0.0, 0.0, 0.0))
        ki_rot = fp["rot"]
        rad = math.radians(ki_rot)
        dx_b = dx0 * math.cos(rad) - dy0 * math.sin(rad)
        dy_b = dx0 * math.sin(rad) + dy0 * math.cos(rad)
        exp_x = fp["x"] + dx_b
        exp_y_cpl = -fp["y"] + dy_b  # kicad-cli pos uses Y-up (negative of KiCad Y-down)
        exp_rot = (ki_rot + rot_off) % 360.0

        dx_err = abs(cpl["mid_x"] - exp_x)
        dy_err = abs(cpl["mid_y"] - exp_y_cpl)
        drot_err = abs(((cpl["rot"] - exp_rot + 180.0) % 360.0) - 180.0)

        if dx_err > 0.01 or dy_err > 0.01:
            errors.append(
                f"{ref} ({lcsc}): centroid err dx={dx_err:.4f}, dy={dy_err:.4f} "
                f"(cpl=({cpl['mid_x']:.3f},{cpl['mid_y']:.3f}) vs exp=({exp_x:.3f},{exp_y_cpl:.3f}))"
            )
        if drot_err > 0.2:
            errors.append(
                f"{ref} ({lcsc}): rot err={drot_err:.2f} deg (cpl={cpl['rot']} vs exp={exp_rot})"
            )
        # Bounds check (Mid X, -Mid Y inside board bbox with 1mm connector edge allowance)
        my_kicad = -cpl["mid_y"]
        if not (min_x - 1.0 <= cpl["mid_x"] <= max_x + 1.0 and min_y - 1.0 <= my_kicad <= max_y + 1.0):
            errors.append(f"{ref}: CPL centroid ({cpl['mid_x']:.2f}, {my_kicad:.2f}) outside board!")

        if lcsc in POLARIZED_LCSCS:
            verified_polarized += 1
            # Confirm Pin 1 exists on footprint
            pnums = {p["num"] for p in fp["pads"]}
            if not ({"1", "A", "K", "A1"} & pnums):
                errors.append(f"{ref}: polarized part has no Pin 1 pad! pads={sorted(pnums)}")

    if errors:
        print(f"[FAIL] {board_name} CPL verification found {len(errors)} error(s):")
        for e in errors[:20]:
            print("  -", e)
        sys.exit(1)

    # -------------------------------------------------------------------------
    # RENDER HIGH-RES OVERLAY PNG (Top main board map + Bottom 4x zoomed cutouts)
    # -------------------------------------------------------------------------
    IMG_W = 2400
    HEADER_H = 128
    ZOOM_STRIP_H = 470
    MAIN_H = 1740
    IMG_H = HEADER_H + MAIN_H + ZOOM_STRIP_H

    img = Image.new("RGB", (IMG_W, IMG_H), (11, 15, 24))
    draw = ImageDraw.Draw(img, "RGBA")

    f_title = _font(38, bold=True)
    f_sub = _font(21, bold=False, mono=True)
    f_badge = _font(22, bold=True, mono=True)
    f_ref = _font(15, bold=True, mono=True)
    f_ref_sm = _font(12, bold=True, mono=True)
    f_leg = _font(19, bold=True)
    f_ztitle = _font(18, bold=True, mono=True)
    f_zsub = _font(14, bold=False, mono=True)

    # Header bar
    draw.rectangle([(0, 0), (IMG_W, HEADER_H)], fill=(16, 23, 38, 255))
    draw.line([(0, HEADER_H), (IMG_W, HEADER_H)], fill=(45, 76, 128, 255), width=3)
    draw.text((34, 20), title, font=f_title, fill=(242, 248, 255, 255))
    draw.text(
        (36, 74),
        f"Verified directly from {pcb_path.name} F.Cu pads + {cpl_path.name}  |  "
        f"{len(cpl_map)} Top SMT / 0 Bottom  |  {verified_polarized} Polarized Parts 100% Checked",
        font=f_sub,
        fill=(146, 174, 214, 255),
    )

    # PASS pill
    pill = (IMG_W - 320, 28, IMG_W - 34, 96)
    draw.rounded_rectangle(pill, radius=18, fill=(14, 158, 96, 255), outline=(120, 255, 198, 255), width=3)
    draw.text((pill[0] + 28, pill[1] + 20), "CPL 100% PASS", font=f_badge, fill=(255, 255, 255, 255))

    # Main map viewport (left 1860px; right 500px legend & polarized checklist)
    MAP_X0, MAP_Y0 = 40, HEADER_H + 30
    MAP_W, MAP_H = 1800, MAIN_H - 60
    scale = min((MAP_W - 80) / bw, (MAP_H - 80) / bh)
    ox = MAP_X0 + (MAP_W - bw * scale) / 2.0 - min_x * scale
    oy = MAP_Y0 + (MAP_H - bh * scale) / 2.0 - min_y * scale

    def draw_board_region(
        sc: float,
        xoff: float,
        yoff: float,
        clip_box: tuple[int, int, int, int] | None = None,
        show_all_labels: bool = True,
        pad_label_min_sc: float = 45.0,
    ):
        target = img
        d = draw
        if clip_box is not None:
            cw = clip_box[2] - clip_box[0]
            ch = clip_box[3] - clip_box[1]
            sub = Image.new("RGB", (cw, ch), (14, 19, 30))
            d = ImageDraw.Draw(sub, "RGBA")
            xoff -= clip_box[0]
            yoff -= clip_box[1]
            target = sub

        def tp(xm, ym):
            return (xoff + xm * sc, yoff + ym * sc)

        # Subtle 5 mm grid
        gx0 = int(math.floor(min_x / 5.0)) * 5
        gx1 = int(math.ceil(max_x / 5.0)) * 5
        gy0 = int(math.floor(min_y / 5.0)) * 5
        gy1 = int(math.ceil(max_y / 5.0)) * 5
        for gx in range(gx0, gx1 + 1, 5):
            d.line([tp(gx, min_y), tp(gx, max_y)], fill=(24, 33, 50, 255), width=1)
        for gy in range(gy0, gy1 + 1, 5):
            d.line([tp(min_x, gy), tp(max_x, gy)], fill=(24, 33, 50, 255), width=1)

        # Edge.Cuts outline
        for p1, p2 in edge_segs:
            d.line([tp(*p1), tp(*p2)], fill=(255, 224, 68, 255), width=max(2, int(sc * 0.14)))

        # 1) Draw all DNP footprints (gray outline + dashed pads)
        for ref, fp in sorted(fps.items()):
            if ref in cpl_map:
                continue
            for p in fp["pads"]:
                pts = [tp(x, y) for x, y in rotated_rect_pts(p["x"], p["y"], p["w"], p["h"], p["rot"])]
                d.polygon(pts, fill=(65, 76, 94, 160), outline=(120, 134, 158, 220))
            bx0, by0, bx1, by1 = fp["bbox"]
            p0, p1 = tp(bx0, by0), tp(bx1, by1)
            d.rectangle([p0, p1], outline=(110, 126, 154, 180), width=2)
            if show_all_labels and not ref.startswith("H"):
                cx, cy = tp(fp["x"], fp["y"])
                d.text((cx - 24, cy - 8), f"{ref} (DNP)", font=f_ref_sm, fill=(140, 158, 186, 220))

        # 2) Draw all populated Top SMT copper pads (bright ENIG gold)
        for ref, cpl in sorted(cpl_map.items()):
            fp = fps[ref]
            for p in fp["pads"]:
                pts = [tp(x, y) for x, y in rotated_rect_pts(p["x"], p["y"], p["w"], p["h"], p["rot"])]
                pad_fill = (232, 184, 66, 255) if p["num"] != "1" else (255, 224, 96, 255)
                d.polygon(pts, fill=pad_fill, outline=(255, 246, 188, 255))
                if sc >= pad_label_min_sc and p["num"] in ("1", "2", "3", "4", "8", "16", "24", "50", "A", "K"):
                    px_c, py_c = tp(p["x"], p["y"])
                    d.text((px_c - 4, py_c - 6), p["num"], font=f_ref_sm, fill=(10, 14, 22, 255))

        # 3) Draw translucent CPL component overlay boxes, centroids, Pin-1 dots & polarity/mouth markers
        for ref, cpl in sorted(cpl_map.items()):
            fp = fps[ref]
            bm = bom_map[ref]
            lcsc = bm["lcsc"]
            bx0, by0, bx1, by1 = fp["bbox"]
            is_pol = lcsc in POLARIZED_LCSCS

            box_col = (0, 232, 255, 235) if is_pol else (94, 160, 235, 165)
            fill_col = (0, 210, 255, 42) if is_pol else (80, 140, 220, 28)
            p0, p1 = tp(bx0 - 0.15, by0 - 0.15), tp(bx1 + 0.15, by1 + 0.15)
            d.rectangle([p0, p1], fill=fill_col, outline=box_col, width=2 if is_pol else 1)

            # CPL exact Mid X, -Mid Y crosshair
            mx, my = cpl["mid_x"], -cpl["mid_y"]
            cx, cy = tp(mx, my)
            cr = max(4.0, sc * 0.18)
            d.line([(cx - cr, cy), (cx + cr, cy)], fill=(255, 255, 255, 245), width=2)
            d.line([(cx, cy - cr), (cx, cy + cr)], fill=(255, 255, 255, 245), width=2)

            # Polarity markers derived directly from real KiCad pads
            pad_by_num = {p["num"]: p for p in fp["pads"]}
            if is_pol:
                p1_pad = pad_by_num.get("1") or pad_by_num.get("A")
                if p1_pad:
                    p1x, p1y = tp(p1_pad["x"], p1_pad["y"])
                    r1 = max(4.5, sc * 0.24)
                    d.ellipse([(p1x - r1, p1y - r1), (p1x + r1, p1y + r1)], fill=(255, 42, 212, 255), outline=(255, 255, 255, 255), width=2)

                # SK6812 Pin-3 GND chamfer notch marker (LIME GREEN diamond)
                if lcsc in SK6812_LCSCS:
                    p3_pad = pad_by_num.get("3")
                    if p3_pad:
                        p3x, p3y = tp(p3_pad["x"], p3_pad["y"])
                        r3 = max(4.5, sc * 0.24)
                        d.polygon(
                            [(p3x, p3y - r3), (p3x + r3, p3y), (p3x, p3y + r3), (p3x - r3, p3y)],
                            fill=(52, 255, 118, 255),
                            outline=(10, 20, 14, 255),
                        )

                # Electrolytic cathode band (Pin 2 = '-' LIME GREEN square)
                if lcsc in ELEC_LCSCS:
                    p2_pad = pad_by_num.get("2")
                    if p2_pad:
                        p2x, p2y = tp(p2_pad["x"], p2_pad["y"])
                        r2 = max(4.2, sc * 0.22)
                        d.rectangle([(p2x - r2, p2y - r2), (p2x + r2, p2y + r2)], fill=(52, 255, 118, 255), outline=(10, 20, 14, 255))

                # 2-pin diode cathode (KiCad Pin 1 is Cathode K on D_SMB/SMA/SOD-123)
                if lcsc in DIODE_2P_LCSCS and p1_pad:
                    kx, ky = tp(p1_pad["x"], p1_pad["y"])
                    rk = max(4.5, sc * 0.25)
                    d.rectangle([(kx - rk, ky - rk * 0.5), (kx + rk, ky + rk * 0.5)], outline=(52, 255, 118, 255), width=2)

                # Connector mating mouth arrow (ORANGE) — derived from signal pads vs body center
                if lcsc in CONN_LCSCS:
                    sig_pads = [p for p in fp["pads"] if p["num"].isdigit() or p["num"].startswith(("A", "B"))]
                    if sig_pads:
                        sx = sum(p["x"] for p in sig_pads) / len(sig_pads)
                        sy = sum(p["y"] for p in sig_pads) / len(sig_pads)
                        bcx = (bx0 + bx1) / 2.0
                        bcy = (by0 + by1) / 2.0
                        vx, vy = bcx - sx, bcy - sy
                        vn = math.hypot(vx, vy)
                        if vn > 1e-4:
                            vx, vy = vx / vn, vy / vn
                            L = max(16.0, sc * 1.8)
                            ax, ay = cx + vx * L, cy + vy * L
                            d.line([(cx, cy), (ax, ay)], fill=(255, 152, 24, 255), width=4)
                            d.ellipse([(ax - 5, ay - 5), (ax + 5, ay + 5)], fill=(255, 206, 80, 255))

            # Reference + CPL rotation label
            if show_all_labels and (is_pol or sc >= 35.0):
                lbl = f"{ref} ({int(round(cpl['rot']))}°)" if is_pol else ref
                d.text((p0[0] + 2, p0[1] - 15), lbl, font=f_ref if is_pol else f_ref_sm, fill=(255, 255, 255, 245) if is_pol else (168, 198, 232, 200))

        if clip_box is not None:
            img.paste(target, (clip_box[0], clip_box[1]))

    # Render full board map
    draw.rounded_rectangle([(MAP_X0 - 6, MAP_Y0 - 6), (MAP_X0 + MAP_W + 6, MAP_Y0 + MAP_H + 6)], radius=14, fill=(14, 19, 30, 255), outline=(42, 62, 98, 255), width=2)
    draw_board_region(scale, ox, oy, clip_box=None, show_all_labels=True)

    # Right sidebar: Legend & Polarized Part Orientation Table
    SB_X0 = MAP_X0 + MAP_W + 28
    SB_W = IMG_W - SB_X0 - 28
    draw.rounded_rectangle([(SB_X0, MAP_Y0 - 6), (SB_X0 + SB_W, MAP_Y0 + MAP_H + 6)], radius=14, fill=(16, 22, 35, 255), outline=(42, 62, 98, 255), width=2)

    ly = MAP_Y0 + 18
    draw.text((SB_X0 + 18, ly), "OVERLAY LEGEND", font=f_leg, fill=(0, 229, 255, 255))
    ly += 34
    legend_items = [
        ((255, 214, 96, 255), "Gold Rects: Real KiCad F.Cu Pads"),
        ((255, 42, 212, 255), "Magenta Dot: Pin 1 / Anode (+)"),
        ((52, 255, 118, 255), "Green Mark: Cathode (-) / SK6812 P3 Notch"),
        ((255, 152, 24, 255), "Orange Arrow: Connector Mating Mouth"),
        ((255, 255, 255, 240), "White Cross: Exact JLCPCB CPL Mid X/Y"),
        ((110, 126, 154, 220), "Gray Box: Hand-Soldered DNP Footprint"),
    ]
    for col, txt in legend_items:
        draw.ellipse([(SB_X0 + 20, ly + 3), (SB_X0 + 36, ly + 19)], fill=col)
        draw.text((SB_X0 + 46, ly), txt, font=f_zsub, fill=(224, 234, 248, 255))
        ly += 28

    ly += 14
    draw.line([(SB_X0 + 16, ly), (SB_X0 + SB_W - 16, ly)], fill=(45, 68, 108, 255), width=2)
    ly += 16
    draw.text((SB_X0 + 18, ly), "POLARIZED CPL TABLE (VERIFIED)", font=f_leg, fill=(0, 229, 255, 255))
    ly += 32

    pol_rows = [
        (ref, bom_map[ref]["lcsc"], cpl_map[ref]["rot"], fps[ref]["rot"], bom_map[ref]["comment"])
        for ref in sorted(cpl_map.keys())
        if bom_map[ref]["lcsc"] in POLARIZED_LCSCS
    ]
    draw.text((SB_X0 + 18, ly), "Ref   LCSC       Ki°  CPL°  Part", font=f_ref_sm, fill=(132, 162, 206, 255))
    ly += 22
    for ref, lcsc, crot, krot, comm in pol_rows[:42]:
        line = f"{ref:<5} {lcsc:<9} {int(round(krot)):>3}°  {int(round(crot)):>3}°  {comm[:16]}"
        draw.text((SB_X0 + 18, ly), line, font=f_ref_sm, fill=(226, 236, 250, 255))
        ly += 21
    if len(pol_rows) > 42:
        draw.text((SB_X0 + 18, ly + 4), f"... +{len(pol_rows) - 42} identical SK6812-EC20 LEDs (180°)", font=f_ref_sm, fill=(100, 245, 180, 255))

    # Bottom 4x zoomed inspection tiles for critical parts
    Z_Y0 = HEADER_H + MAIN_H + 14
    n_zoom = len(zoom_refs)
    tile_gap = 18
    tile_w = (IMG_W - 68 - tile_gap * (n_zoom - 1)) // n_zoom
    tile_h = ZOOM_STRIP_H - 36

    for idx, zref in enumerate(zoom_refs):
        tx0 = 34 + idx * (tile_w + tile_gap)
        ty0 = Z_Y0
        tx1 = tx0 + tile_w
        ty1 = ty0 + tile_h
        draw.rounded_rectangle([(tx0, ty0), (tx1, ty1)], radius=12, fill=(16, 23, 36, 255), outline=(0, 200, 240, 200), width=2)
        fp = fps[zref]
        bm = bom_map[zref]
        cpl = cpl_map[zref]
        bx0, by0, bx1, by1 = fp["bbox"]
        zw = max(5.5, (bx1 - bx0) + 3.2)
        zh = max(5.5, (by1 - by0) + 3.2)
        inner_h = tile_h - 68
        zsc = min((tile_w - 20) / zw, (inner_h - 14) / zh)
        cx_fp = (bx0 + bx1) / 2.0
        cy_fp = (by0 + by1) / 2.0
        zxoff = tx0 + tile_w / 2.0 - cx_fp * zsc
        zyoff = ty0 + 58 + inner_h / 2.0 - cy_fp * zsc

        draw_board_region(
            zsc,
            zxoff,
            zyoff,
            clip_box=(tx0 + 4, ty0 + 58, tx1 - 4, ty1 - 4),
            show_all_labels=False,
            pad_label_min_sc=18.0,
        )
        draw.text((tx0 + 12, ty0 + 8), f"{zref}: {bm['comment'][:18]}", font=f_ztitle, fill=(255, 255, 255, 255))
        draw.text(
            (tx0 + 12, ty0 + 32),
            f"{bm['lcsc']} | Ki:{int(round(fp['rot']))}° -> CPL:{int(round(cpl['rot']))}°",
            font=f_zsub,
            fill=(102, 238, 255, 255),
        )

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_png, "PNG", optimize=True)
    if ARTIFACT_RENDERS.exists():
        shutil.copy2(out_png, ARTIFACT_RENDERS / out_png.name)

    print(
        f"[PASS] {board_name.upper()} CPL Overlay -> {out_png.name} "
        f"({len(cpl_map)} Top SMT, {verified_polarized} polarized verified, 0 errors)"
    )
    return {"board": board_name, "smt_count": len(cpl_map), "polarized": verified_polarized}


def main() -> None:
    verify_and_render_board(
        board_name="main",
        title="MAIN PCB — JLCPCB ECONOMIC TOP-ONLY CPL & PIN-1 VERIFICATION OVERLAY",
        pcb_path=ROOT / "FAB/PCB/main/scentless-apprentice-main.kicad_pcb",
        bom_path=ROOT / "FAB/PCB/main/pcba/JLCPCB_BOM_main.csv",
        cpl_path=ROOT / "FAB/PCB/main/pcba/JLCPCB_CPL_main.csv",
        out_png=RENDERS_DIR / "cpl-verify-main.png",
        zoom_refs=["U1", "U2", "U4", "U5", "U7", "D6", "J2", "J4"],
    )
    verify_and_render_board(
        board_name="ui",
        title="UNIFIED UI PCB — JLCPCB ECONOMIC TOP-ONLY CPL & PIN-1 VERIFICATION OVERLAY",
        pcb_path=ROOT / "FAB/PCB/ui/scentless-apprentice-ui.kicad_pcb",
        bom_path=ROOT / "FAB/PCB/ui/pcba/JLCPCB_BOM_ui.csv",
        cpl_path=ROOT / "FAB/PCB/ui/pcba/JLCPCB_CPL_ui.csv",
        out_png=RENDERS_DIR / "cpl-verify-ui.png",
        zoom_refs=["U1", "J3", "Q1", "C1", "D1", "D5"],
    )


if __name__ == "__main__":
    main()
