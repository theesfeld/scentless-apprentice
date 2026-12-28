#!/usr/bin/env python3
"""Photorealistic Blender 4.0.2 Cycles Renderer for Scentless Apprentice (Tayda 1590BB).

Imports the verified watertight CAD/FAB STLs at exact 1:1 mm scale (1 BU = 1 mm),
builds dimension-accurate internal & external hardware sub-assemblies directly from
CAD/layout.json and CAD/pcb_mechanical_interface.json, generates crisp PIL textures
for the 2.4" ILI9341 Stage UI & Tayda UV-printed enclosure graphics, renders 8 studio
Cycles PNGs into FAB/RENDERS/, and saves FAB/RENDERS/scentless-apprentice.blend.

Usage:
    /usr/bin/blender --background --python scripts/render_assembly.py
    /usr/bin/blender --background --python scripts/render_assembly.py -- --samples 48
    /usr/bin/blender --background --python scripts/render_assembly.py -- --only 01-hero-closed 04-knobs-rgb-closeup

Coordinate mapping (CAD right-handed Y-up mm -> Blender right-handed Z-up mm):
    Rx(+90 deg): (x_b, y_b, z_b) = (x_cad, -z_cad, y_cad)
      +X = Heel / Back wall (+59.75 mm, USB-C & 9V DC)
      -X = Toe / Footswitch (-59.75 mm)
      +Y = Left / Output wall (+47.00 mm, -Z_cad)
      -Y = Right / Input wall (-47.00 mm, +Z_cad)
      +Z = Up / Top face (Z = 0.00 mm outer coated top; Z = -34.00 mm bottom lid outer)
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
from pathlib import Path

# Allow importing Pillow from system/venv if needed
for extra_site in (
    "/usr/lib/python3/dist-packages",
    "/tmp/cadenv/lib/python3.12/site-packages",
):
    if extra_site not in sys.path and Path(extra_site).exists():
        sys.path.append(extra_site)

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.geometry import tessellate_polygon
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
CAD_DIR = ROOT / "CAD"
FAB3_DIR = ROOT / "FAB" / "3D"
RENDERS_DIR = ROOT / "FAB" / "RENDERS"
TEX_DIR = RENDERS_DIR / "_textures_tmp"


def cad_to_bl(x_cad: float, y_cad: float, z_cad: float) -> tuple[float, float, float]:
    """Convert right-handed CAD Y-up mm to Blender Z-up mm via Rx(+90 deg)."""
    return (float(x_cad), float(-z_cad), float(y_cad))


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Render Scentless Apprentice Cycles stills")
    parser.add_argument("--samples", type=int, default=48, help="Cycles samples (default: 48)")
    parser.add_argument("--width", type=int, default=1280, help="Render width (default: 1280)")
    parser.add_argument("--height", type=int, default=720, help="Render height (default: 720)")
    parser.add_argument("--only", nargs="*", default=None, help="Subset of view names to render")
    parser.add_argument("--no-save-blend", action="store_true", help="Skip saving .blend file")
    return parser.parse_args(argv)


# =============================================================================
# 1. PIL TEXTURE GENERATION (Stage LCD UI, Tayda Top/Back UV Art, 9V Battery)
# =============================================================================
def _load_font(bold: bool = False, mono: bool = False, size: int = 24) -> ImageFont.FreeTypeFont:
    candidates = []
    if mono:
        candidates += [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/noto/NotoMono-Regular.ttf",
            "/usr/share/fonts/truetype/freefont/FreeMonoBold.ttf" if bold else "/usr/share/fonts/truetype/freefont/FreeMono.ttf",
        ]
    else:
        candidates += [
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _draw_centered_text(draw: ImageDraw.ImageDraw, cx: float, cy: float, text: str, font, fill, tracking: float = 0.0):
    if tracking <= 0.0:
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        draw.text((cx - tw / 2.0 - bbox[0], cy - th / 2.0 - bbox[1]), text, font=font, fill=fill)
        return
    widths = [draw.textlength(ch, font=font) for ch in text]
    total_w = sum(widths) + tracking * max(0, len(text) - 1)
    bbox = draw.textbbox((0, 0), text, font=font)
    th = bbox[3] - bbox[1]
    x = cx - total_w / 2.0
    y = cy - th / 2.0 - bbox[1]
    for ch, w in zip(text, widths):
        draw.text((x, y), ch, font=font, fill=fill)
        x += w + tracking


def generate_lcd_texture(path: Path) -> Path:
    """Generate crisp 960x720 2.4" ER-TFT024-3 (ILI9341) V2 4-Column Stage UI PNG."""
    W, H = 960, 720
    img = Image.new("RGBA", (W, H), (7, 10, 18, 255))
    draw = ImageDraw.Draw(img)

    # Subtle dark stage micro-grid
    for y in range(0, H, 24):
        draw.line([(0, y), (W, y)], fill=(14, 20, 34, 255), width=1)
    for x in range(0, W, 24):
        draw.line([(x, 0), (x, H)], fill=(14, 20, 34, 255), width=1)

    # Top header bar
    draw.rectangle([(0, 0), (W, 114)], fill=(14, 20, 34, 255))
    draw.line([(0, 114), (W, 114)], fill=(45, 72, 118, 255), width=3)

    # Category accent bar on left (Warm Distortion Amber matching MAIN knob!)
    draw.rectangle([(0, 0), (14, 114)], fill=(255, 146, 18, 255))

    f_cat = _load_font(bold=True, mono=True, size=24)
    f_title = _load_font(bold=True, mono=False, size=44)
    f_pill = _load_font(bold=True, mono=True, size=26)
    f_val = _load_font(bold=True, mono=False, size=48)
    f_lbl = _load_font(bold=True, mono=False, size=28)
    f_sub = _load_font(bold=True, mono=True, size=20)
    f_foot = _load_font(bold=True, mono=True, size=21)

    draw.text((34, 14), "DISTORTION  //  P1-P4 LIVE", font=f_cat, fill=(255, 178, 66, 255))
    draw.text((34, 48), "RAT DISTORTION", font=f_title, fill=(246, 250, 255, 255))

    # ACTIVE glowing emerald pill
    pill_box = (W - 208, 26, W - 26, 86)
    draw.rounded_rectangle(pill_box, radius=28, fill=(16, 240, 152, 255), outline=(140, 255, 212, 255), width=3)
    _draw_centered_text(draw, (pill_box[0] + pill_box[2]) / 2, (pill_box[1] + pill_box[3]) / 2, "ACTIVE", f_pill, (6, 24, 16, 255), tracking=2.0)

    # 4 vertical live parameter gauge cards matching top-row P1, P2, P3, P4 knobs directly above!
    # P1/P2/P3 = Bank 1 Cyan; P4 = Bank 2 Amber (demonstrating independent per-knob virtual banks!)
    gauges = [
        ("DRIVE", 76, (0, 232, 255),  (0, 68, 90),  "P1 • B1", 132),
        ("TONE",  58, (0, 232, 255),  (0, 68, 90),  "P2 • B1", 364),
        ("LEVEL", 84, (0, 232, 255),  (0, 68, 90),  "P3 • B1", 596),
        ("MIX",   62, (255, 164, 22), (96, 52, 8),  "P4 • B2", 828),
    ]
    card_hw = 104
    cy = 344
    radius = 74
    stroke = 17

    for label, pct, col, dim_col, tag, cx in gauges:
        # Card backdrop
        draw.rounded_rectangle(
            [(cx - card_hw, 144), (cx + card_hw, 616)],
            radius=20,
            fill=(12, 18, 31, 255),
            outline=(32, 48, 76, 255),
            width=2,
        )
        # Top knob/bank tag pill
        draw.rounded_rectangle(
            [(cx - 64, 160), (cx + 64, 198)],
            radius=12,
            fill=(*dim_col, 255),
            outline=(*col, 255),
            width=2,
        )
        _draw_centered_text(draw, cx, 179, tag, f_sub, (*col, 255), tracking=1.0)

        # Circular arc gauge
        arc_bb = [cx - radius, cy - radius, cx + radius, cy + radius]
        draw.arc(arc_bb, start=135, end=405, fill=(30, 42, 62, 255), width=stroke)
        span = 270.0 * (pct / 100.0)
        glow_bb = [cx - radius - 3, cy - radius - 3, cx + radius + 3, cy + radius + 3]
        draw.arc(glow_bb, start=135, end=135 + span, fill=(*dim_col, 255), width=stroke + 5)
        draw.arc(arc_bb, start=135, end=135 + span, fill=(*col, 255), width=stroke)

        # Bright endpoint pip
        end_rad = math.radians(135 + span)
        ex = cx + (radius - stroke / 2.0) * math.cos(end_rad)
        ey = cy + (radius - stroke / 2.0) * math.sin(end_rad)
        draw.ellipse([ex - 9, ey - 9, ex + 9, ey + 9], fill=(255, 255, 255, 255), outline=(*col, 255), width=2)

        # Numeric readout
        _draw_centered_text(draw, cx, cy - 6, f"{pct}", f_val, (248, 252, 255, 255))
        _draw_centered_text(draw, cx, cy + 34, "%", f_sub, (*col, 255))

        # Horizontal meter strip inside card bottom
        bar_x0, bar_x1 = cx - 78, cx + 78
        bar_y0, bar_y1 = 468, 488
        draw.rounded_rectangle([(bar_x0, bar_y0), (bar_x1, bar_y1)], radius=8, fill=(24, 34, 52, 255))
        fill_x1 = bar_x0 + int((bar_x1 - bar_x0) * (pct / 100.0))
        draw.rounded_rectangle([(bar_x0, bar_y0), (max(bar_x0 + 16, fill_x1), bar_y1)], radius=8, fill=(*col, 255))

        # Parameter name
        _draw_centered_text(draw, cx, 558, label, f_lbl, (240, 246, 255, 255), tracking=1.5)

    # Bottom footer strip with left-pointing MAIN knob indicator & audio specs
    draw.rectangle([(0, H - 76), (W, H)], fill=(12, 18, 30, 255))
    draw.line([(0, H - 76), (W, H - 76)], fill=(36, 56, 92, 255), width=2)

    # Left amber badge pointing toward MAIN knob immediately left of screen!
    draw.rounded_rectangle([(24, H - 62), (274, H - 14)], radius=12, fill=(58, 32, 8, 255), outline=(255, 164, 22, 255), width=2)
    _draw_centered_text(draw, 149, H - 38, "< MAIN: FX MENU", f_foot, (255, 194, 82, 255), tracking=0.8)

    # 3 page dots
    dot_y = H - 38
    for i, dx in enumerate((-28, 0, 28)):
        r = 9 if i == 0 else 6
        dcol = (0, 232, 255, 255) if i == 0 else (58, 76, 106, 255)
        draw.ellipse([W / 2 + dx - r, dot_y - r, W / 2 + dx + r, dot_y + r], fill=dcol)

    draw.text((W - 246, H - 50), "48kHz  24-BIT", font=f_foot, fill=(140, 170, 212, 255))

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


def generate_top_uv_texture(path: Path, layout: dict) -> Path:
    """Generate high-res 1880x2390 RGBA Tayda Side A UV artwork matching CAD/1590BB-uv-SideA.pdf 100%."""
    S = 20.0  # pixels per mm
    W = int(round(94.0 * S))
    H = int(round(119.5 * S))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    def pt(tx: float, ty: float) -> tuple[float, float]:
        # Tayda Side A: tx = Z_cad (-47..+47), ty = X_cad (-59.75..+59.75)
        return ((47.0 + tx) * S, (59.75 - ty) * S)

    silver = (224, 232, 242, 255)
    cyan = (38, 216, 255, 255)
    amber = (255, 166, 28, 255)

    # 1) Perimeter minimalist pinstripe border (85.4 x 110.9 mm, r=3.0, lw=0.40 mm — exact SideA PDF!)
    bw, bh = 90.0 - 4.6, 115.5 - 4.6
    x0, y0 = pt(-bw / 2.0, +bh / 2.0)
    x1, y1 = pt(+bw / 2.0, -bh / 2.0)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=int(round(3.0 * S)), outline=silver, width=max(1, int(round(0.45 * S))))

    f_header = _load_font(bold=True, mono=False, size=int(round(2.9 * S)))
    f_enc = _load_font(bold=True, mono=False, size=int(round(2.7 * S)))
    f_io = _load_font(bold=True, mono=False, size=int(round(2.6 * S)))

    # 2) Crisp Boutique Pedal Wordmark along Top Header (ty = +53.00 mm — exact SideA PDF!)
    _draw_centered_text(draw, *pt(0.0, +53.00), "SCENTLESS APPRENTICE", f_header, silver, tracking=0.52 * S)

    # 3) Subtle radial index ticks around ALL 5 identical-size knob halos (upper 120 deg arc!)
    tick_angles = (30.0, 50.0, 70.0, 90.0, 110.0, 130.0, 150.0)
    for enc in layout["encoders"]:
        tcol = amber if enc["id"] == "ENC0" else silver
        cx_mm, cy_mm = float(enc["z"]), float(enc["x"])
        for deg in tick_angles:
            rad = math.radians(deg)
            ca, sa = math.cos(rad), math.sin(rad)
            r_in = 10.15
            r_out = 10.85 + (0.20 if abs(deg - 90.0) < 1e-3 else 0.0)
            p0 = pt(cx_mm + r_in * ca, cy_mm + r_in * sa)
            p1 = pt(cx_mm + r_out * ca, cy_mm + r_out * sa)
            draw.line([p0, p1], fill=tcol, width=max(1, int(round(0.36 * S))))

    # 4) Clean Encoder Labels BELOW each knob halo (exact SideA PDF coordinates!)
    for lbl, tx, ty, col in (
        ("P1",   -30.00, +27.30, cyan),
        ("P2",   -10.00, +27.30, cyan),
        ("P3",   +10.00, +27.30, cyan),
        ("P4",   +30.00, +27.30, cyan),
        ("MAIN", -31.00,  -9.50, amber),
    ):
        _draw_centered_text(draw, *pt(tx, ty), lbl, f_enc, col, tracking=0.22 * S)

    # 5) Thin Electric Cyan technical bezel frame around shifted 2.4" LCD Window W1 (+9.00, +3.50)
    lcd_w = layout["lcd"]["window_precoat_mm"]
    wx0, wy0 = pt(lcd_w["cz"] - (lcd_w["sz"] + 4.0) / 2.0, lcd_w["cx"] + (lcd_w["sx"] + 4.0) / 2.0)
    wx1, wy1 = pt(lcd_w["cz"] + (lcd_w["sz"] + 4.0) / 2.0, lcd_w["cx"] - (lcd_w["sx"] + 4.0) / 2.0)
    draw.rounded_rectangle([wx0, wy0, wx1, wy1], radius=int(round(3.0 * S)), outline=cyan, width=max(1, int(round(0.50 * S))))

    # 6) Activated LED Ring Marker (H2 at X=-24.0, Z=0.0)
    act = layout["activated_led"]
    ax, ay = pt(act["z"], act["x"])
    ar = 4.3 * S
    draw.ellipse([ax - ar, ay - ar, ax + ar, ay + ar], outline=amber, width=max(1, int(round(0.48 * S))))

    # 7) OUT (Left -Z) & IN (Right +Z) labels + signal-flow arrows (BOTH point right-to-left: OUT <--- & <--- IN!)
    jy = float(layout["jacks"]["input"]["x"])  # -38.00 mm
    _draw_centered_text(draw, *pt(-29.5, jy + 3.4), "OUT", f_io, silver, tracking=0.24 * S)
    _draw_centered_text(draw, *pt(+29.5, jy + 3.4), "IN",  f_io, silver, tracking=0.24 * S)
    # Left-pointing OUT arrow along exact jack centerline (jy = -38.00 mm)
    ls0, ls1 = pt(-37.0, jy + 0.24), pt(-20.0, jy - 0.24)
    draw.rectangle([ls0[0], ls0[1], ls1[0], ls1[1]], fill=cyan)
    draw.polygon([pt(-39.2, jy), pt(-37.0, jy + 1.25), pt(-37.0, jy - 1.25)], fill=cyan)
    # Left-pointing IN arrow along exact jack centerline (jy = -38.00 mm, <--- IN signal flow!)
    rs0, rs1 = pt(+22.2, jy + 0.24), pt(+39.2, jy - 0.24)
    draw.rectangle([rs0[0], rs0[1], rs1[0], rs1[1]], fill=cyan)
    draw.polygon([pt(+20.0, jy), pt(+22.2, jy + 1.25), pt(+22.2, jy - 1.25)], fill=cyan)

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


def generate_back_uv_texture(path: Path, layout: dict) -> Path:
    """Generate high-res 1880x600 RGBA Tayda Side B back-wall UV graphics."""
    S = 20.0
    W = int(round(94.0 * S))
    H = int(round(30.0 * S))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Looking at +X face from outside: left = +Z_cad (-y_b), right = -Z_cad (+y_b)
    # u = 0.5 + y_b / 94.0 = 0.5 - z_cad / 94.0
    # py = (-z_b / 30.0) * H
    def pt(z_cad: float, z_bl: float) -> tuple[float, float]:
        return ((47.0 - z_cad) * S, (-z_bl) * S)

    white = (242, 246, 252, 255)
    cyan = (96, 228, 255, 255)
    gold = (255, 212, 118, 255)

    f_main = _load_font(bold=True, mono=False, size=int(2.9 * S))
    f_sub = _load_font(bold=True, mono=True, size=int(2.0 * S))

    dc_z = layout["dc_jack"]["z"]
    usb_z = layout["usb_c"]["z"]

    _draw_centered_text(draw, *pt(dc_z, -4.7), "9V DC (-)", f_main, white, tracking=0.25 * S)
    _draw_centered_text(draw, *pt(dc_z, -7.9), "500mA MIN", f_sub, gold, tracking=0.2 * S)

    _draw_centered_text(draw, *pt(usb_z, -4.7), "USB-C", f_main, cyan, tracking=0.35 * S)
    _draw_centered_text(draw, *pt(usb_z, -7.9), "FLASH / CLI", f_sub, white, tracking=0.2 * S)

    # Subtle alignment ticks around USB-C oval
    ux, uy = pt(usb_z, layout["usb_c"]["y"])
    draw.rounded_rectangle(
        [ux - 7.5 * S, uy - 4.2 * S, ux + 7.5 * S, uy + 4.2 * S],
        radius=int(3.8 * S),
        outline=(96, 228, 255, 160),
        width=int(0.4 * S),
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


def generate_battery_texture(path: Path) -> Path:
    """Generate crisp 1024x512 9V Pro Audio Alkaline battery wrap texture."""
    W, H = 1024, 512
    img = Image.new("RGBA", (W, H), (18, 19, 23, 255))
    draw = ImageDraw.Draw(img)

    # Copper-gold top band (occupying ~30% of length at terminal end)
    draw.rectangle([(0, 0), (310, H)], fill=(198, 126, 46, 255))
    draw.rectangle([(295, 0), (312, H)], fill=(238, 178, 92, 255))
    draw.rectangle([(312, 0), (324, H)], fill=(12, 12, 14, 255))

    f_big = _load_font(bold=True, mono=False, size=74)
    f_med = _load_font(bold=True, mono=True, size=34)
    f_sm = _load_font(bold=False, mono=True, size=24)

    _draw_centered_text(draw, 155, H * 0.50, "9V", f_big, (22, 16, 10, 255))
    _draw_centered_text(draw, 645, H * 0.36, "PRO AUDIO", f_big, (242, 244, 248, 255), tracking=4.0)
    _draw_centered_text(draw, 645, H * 0.56, "ALKALINE  •  6LR61", f_med, (218, 158, 72, 255), tracking=3.0)
    _draw_centered_text(draw, 645, H * 0.72, "SCENTLESS POWER CELL  •  5s SWAP", f_sm, (148, 156, 170, 255))

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


# =============================================================================
# 2. BLENDER 4.0.2 SCENE & MATERIAL HELPERS
# =============================================================================
def clean_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 0.001  # 1 BU = 1 mm
    scene.unit_settings.length_unit = "MILLIMETERS"


def link_obj(obj: bpy.types.Object) -> bpy.types.Object:
    bpy.context.scene.collection.objects.link(obj)
    return obj


def set_bsdf(bsdf, name: str, value):
    if name in bsdf.inputs:
        bsdf.inputs[name].default_value = value


def assign_mat(obj: bpy.types.Object, mat: bpy.types.Material):
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def set_smooth_weighted(obj: bpy.types.Object, angle_deg: float = 35.0):
    mesh = obj.data
    if not isinstance(mesh, bpy.types.Mesh):
        return
    if hasattr(mesh, "polygons"):
        for poly in mesh.polygons:
            poly.use_smooth = True
    if hasattr(mesh, "use_auto_smooth"):
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = math.radians(angle_deg)


def make_pbr_mat(
    name: str,
    color: tuple[float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.4,
    emit_color: tuple[float, float, float] | None = None,
    emit_strength: float = 0.0,
    transmission: float = 0.0,
    ior: float = 1.45,
    coat: float = 0.0,
    bump_scale: float = 0.0,
    bump_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    set_bsdf(bsdf, "Base Color", (*color, 1.0))
    set_bsdf(bsdf, "Metallic", metallic)
    set_bsdf(bsdf, "Roughness", roughness)
    set_bsdf(bsdf, "IOR", ior)
    set_bsdf(bsdf, "Transmission Weight", transmission)
    set_bsdf(bsdf, "Coat Weight", coat)
    if emit_strength > 0.0:
        ec = emit_color if emit_color is not None else color
        set_bsdf(bsdf, "Emission Color", (*ec, 1.0))
        set_bsdf(bsdf, "Emission Strength", emit_strength)
    if bump_scale > 0.0 and bump_strength > 0.0:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = bump_scale
        noise.inputs["Detail"].default_value = 8.0
        noise.inputs["Roughness"].default_value = 0.65
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = 0.12
        nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_enclosure_material(top_uv_path: Path, back_uv_path: Path) -> bpy.types.Material:
    """Matte-Black Sand-Texture powder-coated 1590BB with object-projected Top & Back UV print."""
    mat = bpy.data.materials.new("Tayda_1590BB_MatteBlack_UV")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")

    # Base Matte-Black Sand-Texture powder coat (no clearcoat -> crisp matte sheen, zero glossy fireflies)
    base_col = (0.018, 0.019, 0.023, 1.0)
    set_bsdf(bsdf, "Metallic", 0.14)
    set_bsdf(bsdf, "Specular IOR Level", 0.48)
    set_bsdf(bsdf, "Coat Weight", 0.0)

    # Micro-grain powder-coat bump + roughness variation
    tc = nt.nodes.new("ShaderNodeTexCoord")
    geo = nt.nodes.new("ShaderNodeNewGeometry")

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.2  # ~0.3 mm sand-texture powder grain
    noise.inputs["Detail"].default_value = 10.0
    noise.inputs["Roughness"].default_value = 0.72
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = 0.08
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Roughness map (powder coat = 0.42..0.52, UV ink = 0.28)
    r_map = nt.nodes.new("ShaderNodeMapRange")
    r_map.inputs["From Min"].default_value = 0.2
    r_map.inputs["From Max"].default_value = 0.8
    r_map.inputs["To Min"].default_value = 0.40
    r_map.inputs["To Max"].default_value = 0.54
    nt.links.new(noise.outputs["Fac"], r_map.inputs["Value"])

    # --- Top Face UV Projection (Object X,Y -> u = 0.5 - y/94, v = 0.5 + x/119.5) ---
    sep_obj = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep_obj.inputs["Vector"])

    u_top = nt.nodes.new("ShaderNodeMath")
    u_top.operation = "MULTIPLY_ADD"
    u_top.inputs[1].default_value = -1.0 / 94.0
    u_top.inputs[2].default_value = 0.5
    nt.links.new(sep_obj.outputs["Y"], u_top.inputs[0])

    v_top = nt.nodes.new("ShaderNodeMath")
    v_top.operation = "MULTIPLY_ADD"
    v_top.inputs[1].default_value = 1.0 / 119.5
    v_top.inputs[2].default_value = 0.5
    nt.links.new(sep_obj.outputs["X"], v_top.inputs[0])

    comb_top = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(u_top.outputs["Value"], comb_top.inputs["X"])
    nt.links.new(v_top.outputs["Value"], comb_top.inputs["Y"])

    tex_top = nt.nodes.new("ShaderNodeTexImage")
    tex_top.image = bpy.data.images.load(str(top_uv_path))
    tex_top.extension = "CLIP"
    nt.links.new(comb_top.outputs["Vector"], tex_top.inputs["Vector"])

    # Mask: only top outer face (Object Normal Z > 0.90 AND Object Z > -0.35)
    sep_nrm = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Normal"], sep_nrm.inputs["Vector"])
    # Note: tc.outputs["Normal"] is in Object space! Let's verify using Geometry Normal or Object Normal.
    # Since box_o has identity rotation (baked via transform_apply), Object Normal == World Normal when unrotated!
    # Using tc.outputs["Normal"] works even if box_o is translated/rotated!
    nz_gt = nt.nodes.new("ShaderNodeMath")
    nz_gt.operation = "GREATER_THAN"
    nz_gt.inputs[1].default_value = 0.88
    nt.links.new(sep_nrm.outputs["Z"], nz_gt.inputs[0])

    z_gt = nt.nodes.new("ShaderNodeMath")
    z_gt.operation = "GREATER_THAN"
    z_gt.inputs[1].default_value = -0.35
    nt.links.new(sep_obj.outputs["Z"], z_gt.inputs[0])

    top_face_mask = nt.nodes.new("ShaderNodeMath")
    top_face_mask.operation = "MULTIPLY"
    nt.links.new(nz_gt.outputs["Value"], top_face_mask.inputs[0])
    nt.links.new(z_gt.outputs["Value"], top_face_mask.inputs[1])

    top_ink_fac = nt.nodes.new("ShaderNodeMath")
    top_ink_fac.operation = "MULTIPLY"
    nt.links.new(top_face_mask.outputs["Value"], top_ink_fac.inputs[0])
    nt.links.new(tex_top.outputs["Alpha"], top_ink_fac.inputs[1])

    # --- Back Wall (+X) UV Projection (u = 0.5 + y/94, v = 1.0 + z/30) ---
    u_back = nt.nodes.new("ShaderNodeMath")
    u_back.operation = "MULTIPLY_ADD"
    u_back.inputs[1].default_value = 1.0 / 94.0
    u_back.inputs[2].default_value = 0.5
    nt.links.new(sep_obj.outputs["Y"], u_back.inputs[0])

    v_back = nt.nodes.new("ShaderNodeMath")
    v_back.operation = "MULTIPLY_ADD"
    v_back.inputs[1].default_value = 1.0 / 30.0
    v_back.inputs[2].default_value = 1.0
    nt.links.new(sep_obj.outputs["Z"], v_back.inputs[0])

    comb_back = nt.nodes.new("ShaderNodeCombineXYZ")
    nt.links.new(u_back.outputs["Value"], comb_back.inputs["X"])
    nt.links.new(v_back.outputs["Value"], comb_back.inputs["Y"])

    tex_back = nt.nodes.new("ShaderNodeTexImage")
    tex_back.image = bpy.data.images.load(str(back_uv_path))
    tex_back.extension = "CLIP"
    nt.links.new(comb_back.outputs["Vector"], tex_back.inputs["Vector"])

    nx_gt = nt.nodes.new("ShaderNodeMath")
    nx_gt.operation = "GREATER_THAN"
    nx_gt.inputs[1].default_value = 0.85
    nt.links.new(sep_nrm.outputs["X"], nx_gt.inputs[0])

    x_gt = nt.nodes.new("ShaderNodeMath")
    x_gt.operation = "GREATER_THAN"
    x_gt.inputs[1].default_value = 56.0
    nt.links.new(sep_obj.outputs["X"], x_gt.inputs[0])

    back_face_mask = nt.nodes.new("ShaderNodeMath")
    back_face_mask.operation = "MULTIPLY"
    nt.links.new(nx_gt.outputs["Value"], back_face_mask.inputs[0])
    nt.links.new(x_gt.outputs["Value"], back_face_mask.inputs[1])

    back_ink_fac = nt.nodes.new("ShaderNodeMath")
    back_ink_fac.operation = "MULTIPLY"
    nt.links.new(back_face_mask.outputs["Value"], back_ink_fac.inputs[0])
    nt.links.new(tex_back.outputs["Alpha"], back_ink_fac.inputs[1])

    # Mix Base Coat -> Top UV Ink -> Back UV Ink
    mix1 = nt.nodes.new("ShaderNodeMix")
    mix1.data_type = "RGBA"
    mix1.inputs["A"].default_value = base_col
    nt.links.new(top_ink_fac.outputs["Value"], mix1.inputs["Factor"])
    nt.links.new(tex_top.outputs["Color"], mix1.inputs["B"])

    mix2 = nt.nodes.new("ShaderNodeMix")
    mix2.data_type = "RGBA"
    nt.links.new(back_ink_fac.outputs["Value"], mix2.inputs["Factor"])
    nt.links.new(mix1.outputs["Result"], mix2.inputs["A"])
    nt.links.new(tex_back.outputs["Color"], mix2.inputs["B"])
    nt.links.new(mix2.outputs["Result"], bsdf.inputs["Base Color"])

    # Combine ink mask to reduce roughness slightly on UV ink
    ink_any = nt.nodes.new("ShaderNodeMath")
    ink_any.operation = "MAXIMUM"
    nt.links.new(top_ink_fac.outputs["Value"], ink_any.inputs[0])
    nt.links.new(back_ink_fac.outputs["Value"], ink_any.inputs[1])

    r_mix = nt.nodes.new("ShaderNodeMix")
    r_mix.data_type = "FLOAT"
    r_mix.inputs["B"].default_value = 0.25
    nt.links.new(ink_any.outputs["Value"], r_mix.inputs["Factor"])
    nt.links.new(r_map.outputs["Result"], r_mix.inputs["A"])
    nt.links.new(r_mix.outputs["Result"], bsdf.inputs["Roughness"])

    return mat


def make_rgb_collector_material(name: str, rgb: tuple[float, float, float], emit_strength: float = 2.0) -> bpy.types.Material:
    """Glossy clear SLA 8001 TIR optical collector (sanded + clear oil spray) with internal light-pipe glow."""
    clear_tint = (min(1.0, rgb[0] * 0.35 + 0.65), min(1.0, rgb[1] * 0.35 + 0.65), min(1.0, rgb[2] * 0.35 + 0.65))
    return make_pbr_mat(
        name,
        clear_tint,
        metallic=0.0,
        roughness=0.07,
        emit_color=rgb,
        emit_strength=emit_strength,
        transmission=0.72,
        ior=1.52,
        coat=0.4,
    )


def make_rgb_halo_material(name: str, rgb: tuple[float, float, float], halo_strength: float = 8.2) -> bpy.types.Material:
    """Velvety frosted SLA 8001 V-prism 18.2 mm diffuser halo ring with rich uniform 360-degree glow."""
    pale = (min(1.0, rgb[0] * 0.65 + 0.35), min(1.0, rgb[1] * 0.65 + 0.35), min(1.0, rgb[2] * 0.65 + 0.35))
    return make_pbr_mat(
        name,
        pale,
        metallic=0.0,
        roughness=0.42,
        emit_color=rgb,
        emit_strength=halo_strength,
        transmission=0.0,
        ior=1.52,
    )


def make_image_emissive_mat(name: str, img_path: Path, emit_strength: float = 3.2, roughness: float = 0.08) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(img_path))
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if "Emission Color" in bsdf.inputs:
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    set_bsdf(bsdf, "Emission Strength", emit_strength)
    set_bsdf(bsdf, "Roughness", roughness)
    set_bsdf(bsdf, "Coat Weight", 0.7)
    set_bsdf(bsdf, "Coat Roughness", 0.04)
    return mat


def make_image_pbr_mat(name: str, img_path: Path, metallic: float = 0.2, roughness: float = 0.35) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(img_path))
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    set_bsdf(bsdf, "Metallic", metallic)
    set_bsdf(bsdf, "Roughness", roughness)
    return mat


# =============================================================================
# 3. GEOMETRY / STL IMPORT & PROCEDURAL HARDWARE BUILDERS
# =============================================================================
def import_stl(path: Path, name: str, y_up_to_z_up: bool = True) -> bpy.types.Object:
    bpy.ops.object.select_all(action="DESELECT")
    if hasattr(bpy.ops.wm, "stl_import"):
        bpy.ops.wm.stl_import(filepath=str(path), global_scale=1.0)
    else:
        bpy.ops.import_mesh.stl(filepath=str(path), global_scale=1.0)
    obj = bpy.context.active_object
    obj.name = name
    obj.data = obj.data.copy()
    obj.data.name = f"{name}_Mesh"
    if y_up_to_z_up:
        obj.data.transform(Matrix.Rotation(math.pi / 2.0, 4, "X"))
        obj.data.update()
    set_smooth_weighted(obj, 32.0)
    return obj


def print_bounds(obj: bpy.types.Object):
    world = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs = [v.x for v in world]
    ys = [v.y for v in world]
    zs = [v.z for v in world]
    print(
        f"  [STL] {obj.name:24s} verts={len(obj.data.vertices):5d}  "
        f"X={min(xs):6.2f}..{max(xs):6.2f} ({max(xs)-min(xs):6.2f})  "
        f"Y={min(ys):6.2f}..{max(ys):6.2f} ({max(ys)-min(ys):6.2f})  "
        f"Z={min(zs):6.2f}..{max(zs):6.2f} ({max(zs)-min(zs):6.2f})"
    )


def make_box(name: str, cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, bevel: float = 0.0) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((sx, sy, sz, 1.0)))
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = link_obj(bpy.data.objects.new(name, mesh))
    obj.location = (cx, cy, cz)
    set_smooth_weighted(obj, 35.0)
    return obj


def make_cyl(
    name: str,
    cx: float,
    cy: float,
    cz: float,
    radius: float,
    depth: float,
    axis: str = "Z",
    segs: int = 48,
    bevel: float = 0.0,
) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=radius,
        radius2=radius,
        depth=depth,
    )
    if bevel > 0.0:
        cap_edges = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-4]
        bmesh.ops.bevel(bm, geom=cap_edges, offset=bevel, segments=3, affect="EDGES", clamp_overlap=True)
    if axis == "X":
        bmesh.ops.rotate(bm, verts=bm.verts[:], matrix=Euler((0.0, math.pi / 2.0, 0.0)).to_matrix())
    elif axis == "Y":
        bmesh.ops.rotate(bm, verts=bm.verts[:], matrix=Euler((math.pi / 2.0, 0.0, 0.0)).to_matrix())
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = link_obj(bpy.data.objects.new(name, mesh))
    obj.location = (cx, cy, cz)
    set_smooth_weighted(obj, 35.0)
    return obj


def make_hex_nut(name: str, cx: float, cy: float, cz: float, af: float, height: float, axis: str = "Z") -> bpy.types.Object:
    r_outer = af / math.sqrt(3.0)
    return make_cyl(name, cx, cy, cz, r_outer, height, axis=axis, segs=6, bevel=0.25)


def make_extruded_polygon(
    name: str,
    outer_pts_xy: list[tuple[float, float]],
    z_bot: float,
    z_top: float,
    hole_rect_xy: tuple[float, float, float, float] | None = None,
) -> bpy.types.Object:
    """Create clean 2D-to-3D extruded PCB mesh with optional rectangular cutout."""
    bm = bmesh.new()
    if hole_rect_xy is None:
        verts_bot = [bm.verts.new((x, y, z_bot)) for x, y in outer_pts_xy]
        bm.verts.ensure_lookup_table()
        tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in outer_pts_xy]])
        for t in tris:
            try:
                bm.faces.new([verts_bot[i] for i in t])
            except ValueError:
                pass
    else:
        # Build 4-band PCB around rectangular battery cutout cleanly using Shapely-free exact CSG or Boolean!
        # First create solid outer board, then apply exact Blender Boolean difference with rounded cutout box.
        verts_bot = [bm.verts.new((x, y, z_bot)) for x, y in outer_pts_xy]
        bm.verts.ensure_lookup_table()
        tris = tessellate_polygon([[Vector((x, y, 0.0)) for x, y in outer_pts_xy]])
        for t in tris:
            try:
                bm.faces.new([verts_bot[i] for i in t])
            except ValueError:
                pass

    ret = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    extruded_verts = [e for e in ret["geom"] if isinstance(e, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=extruded_verts, vec=(0.0, 0.0, z_top - z_bot))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = link_obj(bpy.data.objects.new(name, mesh))

    if hole_rect_xy is not None:
        x0, x1, y0, y1 = hole_rect_xy
        cutter = make_box(f"{name}_cut", (x0 + x1) / 2, (y0 + y1) / 2, (z_bot + z_top) / 2, x1 - x0, y1 - y0, (z_top - z_bot) + 4.0)
        mod = obj.modifiers.new(name="Cutout", type="BOOLEAN")
        mod.operation = "DIFFERENCE"
        mod.solver = "EXACT"
        mod.object = cutter
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.data.objects.remove(cutter, do_unlink=True)

    return obj


def make_textured_quad(name: str, x0: float, x1: float, y0: float, y1: float, z: float) -> bpy.types.Object:
    """Create horizontal quad facing +Z with player-facing UV mapping (v=1 heel +X, u=0 left +Y)."""
    mesh = bpy.data.meshes.new(name)
    # V0: toe-left (u=0,v=0), V1: toe-right (u=1,v=0), V2: heel-right (u=1,v=1), V3: heel-left (u=0,v=1)
    verts = [(x0, y1, z), (x0, y0, z), (x1, y0, z), (x1, y1, z)]
    mesh.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv_layer = mesh.uv_layers.new(name="UVMap")
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for loop, uv in zip(mesh.loops, uvs):
        uv_layer.data[loop.index].uv = uv
    return link_obj(bpy.data.objects.new(name, mesh))


def make_machined_knob(name: str, cx: float, cy: float, z_bot: float, od: float, height: float, is_main: bool) -> bpy.types.Object:
    """Detailed sandblasted matte-black machined aluminum knob with subtle chamfer & skirt groove."""
    r = od / 2.0
    bm = bmesh.new()
    # Profile points (radius, z_local) spun around Z
    profile = [
        (r * 0.65, 0.0),
        (r - 0.35, 0.0),
        (r, 0.35),
        (r, height - 1.1),
        (r - 0.9, height),
        (r - 1.4, height),
        (0.001, height - (0.15 if is_main else 0.0)),
    ]
    verts_ring = [bm.verts.new((rad, 0.0, z)) for rad, z in profile]
    edges = [bm.edges.new((verts_ring[i], verts_ring[i + 1])) for i in range(len(verts_ring) - 1)]
    bmesh.ops.spin(
        bm,
        geom=verts_ring + edges,
        cent=(0.0, 0.0, 0.0),
        axis=(0.0, 0.0, 1.0),
        angle=math.tau,
        steps=64,
        use_merge=True,
    )
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.01)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = link_obj(bpy.data.objects.new(name, mesh))
    obj.location = (cx, cy, z_bot)
    set_smooth_weighted(obj, 35.0)
    return obj


def make_dome_led_pipe(name: str, cx: float, cy: float, z_top_panel: float, pipe_len: float) -> bpy.types.Object:
    """Crystal-clear Bivar PLP5-2-750 Ø5.0 mm domed polycarbonate light pipe."""
    bm = bmesh.new()
    # Profile from bottom of stem up to domed top flange (Ø5.0 mm lens proud +1.6 mm above panel)
    profile = [
        (0.001, -pipe_len),
        (1.95, -pipe_len),
        (1.95, 0.0),
        (2.50, 0.0),
        (2.50, 0.65),
        (2.25, 1.15),
        (1.65, 1.50),
        (0.85, 1.72),
        (0.001, 1.80),
    ]
    verts = [bm.verts.new((rad, 0.0, z)) for rad, z in profile]
    edges = [bm.edges.new((verts[i], verts[i + 1])) for i in range(len(verts) - 1)]
    bmesh.ops.spin(
        bm,
        geom=verts + edges,
        cent=(0.0, 0.0, 0.0),
        axis=(0.0, 0.0, 1.0),
        angle=math.tau,
        steps=48,
        use_merge=True,
    )
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.01)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = link_obj(bpy.data.objects.new(name, mesh))
    obj.location = (cx, cy, z_top_panel)
    set_smooth_weighted(obj, 45.0)
    return obj


def make_lehle_footswitch(cx: float, cy: float, mats: dict) -> tuple[list, list]:
    """Machined Lehle SWITCH BTN stainless/aluminum footswitch (top hardware & internal body)."""
    # Top machined cap + plunger + M12 nut + dress washer
    bm = bmesh.new()
    profile = [
        (5.0, 3.2),
        (5.0, 6.8),
        (7.8, 7.0),
        (8.1, 7.5),
        (8.1, 11.8),
        (7.2, 12.8),
        (5.2, 13.4),
        (2.5, 13.7),
        (0.001, 13.8),
    ]
    verts = [bm.verts.new((rad, 0.0, z)) for rad, z in profile]
    edges = [bm.edges.new((verts[i], verts[i + 1])) for i in range(len(verts) - 1)]
    bmesh.ops.spin(bm, geom=verts + edges, cent=(0, 0, 0), axis=(0, 0, 1), angle=math.tau, steps=64, use_merge=True)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.01)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    cap_mesh = bpy.data.meshes.new("Lehle_Cap")
    bm.to_mesh(cap_mesh)
    bm.free()
    cap = link_obj(bpy.data.objects.new("Lehle_Cap", cap_mesh))
    cap.location = (cx, cy, 0.0)
    set_smooth_weighted(cap, 40.0)
    assign_mat(cap, mats["brushed_steel"])

    washer = make_cyl("Lehle_Washer", cx, cy, 0.4, 8.2, 0.8, bevel=0.15)
    assign_mat(washer, mats["nickel"])
    nut = make_hex_nut("Lehle_Nut", cx, cy, 2.0, 14.0, 2.4)
    assign_mat(nut, mats["nickel"])
    bushing = make_cyl("Lehle_Bushing", cx, cy, 1.0, 6.0, 6.0)
    assign_mat(bushing, mats["nickel"])

    body = make_cyl("Lehle_Body", cx, cy, -9.8, 8.2, 14.0, bevel=0.5)
    assign_mat(body, mats["switch_blue"])
    lugs = [
        make_box(f"Lehle_Lug_{i}", cx + dx, cy, -18.2, 1.0, 2.4, 3.2)
        for i, dx in enumerate((-3.0, 3.0))
    ]
    for l in lugs:
        assign_mat(l, mats["gold"])

    return [cap, washer, nut], [bushing, body, *lugs]


def make_er_tft_fpc(layout: dict, mats: dict) -> list[bpy.types.Object]:
    """Build smooth 180-deg U-bend 50-pin orange polyimide FPC + Hirose FH12-50S-0.5SH(55) ZIF."""
    lcd = layout["lcd"]
    glass = lcd["glass_mm"]
    zif = lcd["fpc_zif"]
    x_center = float(zif["cx"])   # +3.50 mm
    fpc_w = 25.5                  # 50-pin 0.5 mm FPC width along X
    fpc_t = 0.28                  # orange Kapton polyimide thickness

    # Path in CAD (Z_cad, Y_cad) -> Blender (Y_bl = -Z_cad, Z_bl = Y_cad)
    # Exits glass +Z edge (Z_cad = 41.28) at Y_cad = -5.45, U-bends R=1.95 around +Z apex (43.23),
    # returns along Y_cad = -9.35 cleanly into Hirose ZIF mouth (Z_cad = 25.00 -> 23.00).
    z_glass_edge = float(glass["z_span"][1])  # +41.28
    y_top_run = float(lcd["y_glass_bot"]) + 0.08  # -5.42
    y_bot_run = float(layout["pcbs"]["ui_board"]["y_top_mm"]) + 1.05  # -9.35
    bend_cy = 0.5 * (y_top_run + y_bot_run)
    bend_r = 0.5 * (y_top_run - y_bot_run)    # ~1.965 mm (< 2.02 mm wall clearance!)
    z_zif_in = float(zif["cz"]) + 0.6         # +23.10 (seated cleanly inside ZIF!)

    # Build centerline points in (y_bl, z_bl) plane
    pts_yz: list[tuple[float, float]] = [
        (-(z_glass_edge - 2.0), y_top_run),
        (-z_glass_edge, y_top_run),
    ]
    n_arc = 16
    for i in range(1, n_arc):
        ang = math.pi * 0.5 - math.pi * (i / n_arc)  # +90 deg -> -90 deg
        zc = z_glass_edge + bend_r * math.cos(ang)
        yc = bend_cy + bend_r * math.sin(ang)
        pts_yz.append((-zc, yc))
    pts_yz.append((-z_glass_edge, y_bot_run))
    pts_yz.append((-z_zif_in, y_bot_run))

    # Offset centerline by +-fpc_t/2 along segment normals to create watertight ribbon cross-section
    outer_yz: list[tuple[float, float]] = []
    inner_yz: list[tuple[float, float]] = []
    half_t = fpc_t / 2.0
    for idx, (py, pz) in enumerate(pts_yz):
        if idx == 0:
            dy, dz = pts_yz[1][0] - py, pts_yz[1][1] - pz
        elif idx == len(pts_yz) - 1:
            dy, dz = py - pts_yz[-2][0], pz - pts_yz[-2][1]
        else:
            dy, dz = pts_yz[idx + 1][0] - pts_yz[idx - 1][0], pts_yz[idx + 1][1] - pts_yz[idx - 1][1]
        length = math.hypot(dy, dz) or 1.0
        ny, nz = -dz / length, dy / length
        outer_yz.append((py + ny * half_t, pz + nz * half_t))
        inner_yz.append((py - ny * half_t, pz - nz * half_t))

    bm = bmesh.new()
    x_lo = x_center - fpc_w / 2.0
    x_hi = x_center + fpc_w / 2.0
    n_pts = len(pts_yz)
    v_lo_out = [bm.verts.new((x_lo, y, z)) for y, z in outer_yz]
    v_lo_in = [bm.verts.new((x_lo, y, z)) for y, z in inner_yz]
    v_hi_out = [bm.verts.new((x_hi, y, z)) for y, z in outer_yz]
    v_hi_in = [bm.verts.new((x_hi, y, z)) for y, z in inner_yz]

    for i in range(n_pts - 1):
        bm.faces.new((v_lo_out[i], v_lo_out[i + 1], v_hi_out[i + 1], v_hi_out[i]))
        bm.faces.new((v_lo_in[i + 1], v_lo_in[i], v_hi_in[i], v_hi_in[i + 1]))
        bm.faces.new((v_lo_out[i + 1], v_lo_out[i], v_lo_in[i], v_lo_in[i + 1]))
        bm.faces.new((v_hi_out[i], v_hi_out[i + 1], v_hi_in[i + 1], v_hi_in[i]))
    bm.faces.new((v_lo_out[0], v_hi_out[0], v_hi_in[0], v_lo_in[0]))
    bm.faces.new((v_lo_out[-1], v_lo_in[-1], v_hi_in[-1], v_hi_out[-1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

    mesh = bpy.data.meshes.new("ER_TFT024_FPC_50Pin")
    bm.to_mesh(mesh)
    bm.free()
    fpc_obj = link_obj(bpy.data.objects.new("ER_TFT024_FPC_50Pin", mesh))
    set_smooth_weighted(fpc_obj, 42.0)
    assign_mat(fpc_obj, mats["fpc_kapton"])

    # Subtle gold contact/stiffener band on FPC near ZIF entry
    stiff = make_box("ER_TFT024_FPC_Stiffener", x_center, -(float(zif["cz"]) + 3.2), y_bot_run + 0.16, fpc_w - 0.4, 2.2, 0.12)
    assign_mat(stiff, mats["gold"])

    # Hirose FH12-50S-0.5SH(55) 50-pin ZIF Connector on Unified UI PCB F.Cu
    zx, zy, _ = cad_to_bl(zif["cx"], 0.0, zif["cz"])
    ui_top = float(layout["pcbs"]["ui_board"]["y_top_mm"])
    zif_body = make_box("UI_J_FPC_Hirose_Body", zx, zy, ui_top + zif["h"] / 2.0, zif["sx"], zif["sz"], zif["h"], bevel=0.18)
    zif_latch = make_box("UI_J_FPC_Hirose_Latch", zx, zy + 1.1, ui_top + zif["h"] - 0.25, zif["sx"] - 2.6, 2.1, 0.75, bevel=0.12)
    zif_pins = make_box("UI_J_FPC_Hirose_Pins", zx, zy + zif["sz"] / 2.0 + 0.35, ui_top + 0.18, 25.0, 0.8, 0.35)
    assign_mat(zif_body, mats["jst_white"])
    assign_mat(zif_latch, mats["zif_latch"])
    assign_mat(zif_pins, mats["gold"])

    return [fpc_obj, stiff, zif_body, zif_latch, zif_pins]


def make_battery_9v(layout: dict, bat_tex: Path, mats: dict) -> list[bpy.types.Object]:
    """Realistic 9V Alkaline Battery + Keystone 233 snap clip seated in shifted open-bottom cradle."""
    b = layout["battery_9v"]
    x0, x1 = b["x_span"]
    z0_bl, z1_bl = b["y_span"]  # CAD Y -> Blender Z (-31.0 .. -13.5)
    zc0, zc1 = b["z_span"]      # CAD Z (-25.5 .. +29.5); snap clip on -Z_cad (+Y_bl) end!
    cx = (x0 + x1) / 2.0
    cz = (z0_bl + z1_bl) / 2.0
    sx = x1 - x0 - 0.6          # 25.9 mm
    sz = z1_bl - z0_bl - 0.4    # 17.1 mm
    sy_body = 47.5
    # Seat battery body 0.8 mm inside +Z_cad end of pocket -> zc_body_hi = zc1 - 0.8 = +28.70
    zc_body_center = (zc1 - 0.8) - sy_body / 2.0  # +4.95 mm in CAD Z
    cy_body = -zc_body_center                      # -4.95 mm in Blender Y

    body = make_box("Battery_9V_Body", cx, cy_body, cz, sx, sy_body, sz, bevel=1.4)
    # UV map top and bottom (+Z / -Z) faces cleanly so battery label is un-mirrored from both above & open bottom!
    mesh = body.data
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        is_bottom = poly.normal.z < -0.5
        for loop_idx in poly.loop_indices:
            v = mesh.vertices[mesh.loops[loop_idx].vertex_index].co
            # Map local Y (+23.75 terminal end -> u=0 copper band; -23.75 bottom -> u=1 black body)
            u = max(0.0, min(1.0, (sy_body / 2.0 - v.y) / sy_body))
            v_coord = max(0.0, min(1.0, (v.x + sx / 2.0) / sx))
            if is_bottom:
                v_coord = 1.0 - v_coord
            uv_layer.data[loop_idx].uv = (u, v_coord)
    assign_mat(body, make_image_pbr_mat("Battery_9V_Wrap", bat_tex, metallic=0.25, roughness=0.32))

    # Snap terminals on +Y end (-Z_cad end) of battery body
    term_pos = make_cyl("Bat_Term_Pos", cx - 6.3, cy_body + sy_body / 2.0 + 1.0, cz, 2.8, 2.2, axis="Y")
    term_neg = make_cyl("Bat_Term_Neg", cx + 6.3, cy_body + sy_body / 2.0 + 1.0, cz, 3.6, 2.2, axis="Y", segs=8)
    assign_mat(term_pos, mats["nickel"])
    assign_mat(term_neg, mats["nickel"])

    # Keystone 233 matte black snap clip cap on +Y end (-Z_cad end)
    clip = make_box("Battery_Snap_Clip", cx, cy_body + sy_body / 2.0 + 3.2, cz, 24.5, 4.2, 13.5, bevel=0.8)
    assign_mat(clip, mats["rubber"])

    return [body, term_pos, term_neg, clip]


def make_audio_jack(name: str, cx: float, wall_y: float, cz: float, sign_out: float, mats: dict) -> list[bpy.types.Object]:
    """Lumberg KLBM 3 / KLB 3 1/4-inch jack (nickel sleeve/nut outside, insulated body inside)."""
    parts = []
    # Threaded sleeve & hex nut outside wall
    sleeve = make_cyl(f"{name}_Sleeve", cx, wall_y + sign_out * 1.6, cz, 4.8, 5.2, axis="Y", bevel=0.2)
    bore = make_cyl(f"{name}_Bore", cx, wall_y + sign_out * 3.8, cz, 3.2, 1.4, axis="Y")
    washer = make_cyl(f"{name}_Washer", cx, wall_y + sign_out * 0.4, cz, 6.8, 0.7, axis="Y")
    nut = make_hex_nut(f"{name}_Nut", cx, wall_y + sign_out * 1.9, cz, 12.0, 2.2, axis="Y")
    body = make_box(f"{name}_Body", cx, wall_y - sign_out * 9.5, cz, 15.5, 16.5, 13.5, bevel=0.7)
    assign_mat(sleeve, mats["nickel"])
    assign_mat(bore, mats["dark_cavity"])
    assign_mat(washer, mats["nickel"])
    assign_mat(nut, mats["nickel"])
    assign_mat(body, mats["black_plastic"])
    parts += [sleeve, bore, washer, nut, body]
    return parts


def make_dc_jack(layout: dict, mats: dict) -> list[bpy.types.Object]:
    """Same Sky PJ-011A 5.0 A isolated switched 9V DC barrel jack on back wall (+X)."""
    dc = layout["dc_jack"]
    cx, cy, cz = cad_to_bl(dc["x"], dc["y"], dc["z"])
    # 14.6 mm AF hex nut seated flush against outside wall (X = cx .. cx + 2.5)
    hex_nut = make_hex_nut("DC_PJ011A_Nut", cx + 1.25, cy, cz, 14.6, 2.5, axis="X")
    # Cylindrical PBT barrel bezel protruding cleanly past nut face (X = cx + 1.0 .. cx + 3.2)
    flange = make_cyl("DC_PJ011A_Bezel", cx + 2.1, cy, cz, 5.6, 2.2, axis="X", bevel=0.25)
    # Open 5.5 mm barrel cavity & 2.1 mm gold center pin clearly visible in front of nut!
    barrel_hole = make_cyl("DC_PJ011A_Bore", cx + 2.75, cy, cz, 2.85, 1.15, axis="X")
    pin = make_cyl("DC_PJ011A_CenterPin", cx + 2.15, cy, cz, 1.05, 2.5, axis="X")
    # Isolated PBT rectangular-cylindrical body extending inward to X = 44.0 mm
    body = make_box("DC_PJ011A_Body", cx - 7.8, cy, cz, 14.2, 12.2, 12.2, bevel=0.8)
    # 3 brass solder lugs (Center GND, NC BAT+, Sleeve +9V)
    lug1 = make_box("DC_PJ011A_Lug1_GND", cx - 15.8, cy, cz, 2.6, 2.2, 0.7)
    lug2 = make_box("DC_PJ011A_Lug2_BAT", cx - 12.5, cy + 5.8, cz - 3.6, 2.2, 1.8, 0.7)
    lug3 = make_box("DC_PJ011A_Lug3_9V", cx - 12.5, cy - 5.8, cz - 3.6, 2.2, 1.8, 0.7)
    assign_mat(flange, mats["black_plastic"])
    assign_mat(hex_nut, mats["black_plastic"])
    assign_mat(barrel_hole, mats["dark_cavity"])
    assign_mat(pin, mats["gold"])
    assign_mat(body, mats["black_plastic"])
    for lug in (lug1, lug2, lug3):
        assign_mat(lug, mats["gold"])
    return [flange, hex_nut, barrel_hole, pin, body, lug1, lug2, lug3]


def make_usbc_receptacle(iface: dict, mats: dict) -> list[bpy.types.Object]:
    """TYPE-C-31-M-12 brushed stainless USB-C shell peeking cleanly into CNC oval W_USB."""
    usb = iface["main_board"]["locked_components"]["J_USB"]
    cx_cad, cz_cad = usb["cad_xz_mm"]
    front_x = usb["front_mouth_cad_x"]  # 56.8 mm
    cy = -cz_cad  # +18.0 mm
    cz = usb["wall_cutout_center_y_cad"]  # -19.87 mm
    depth_x = 7.35
    mid_x = front_x - depth_x / 2.0

    # Stadium / rounded-rect stainless outer shell (8.94 mm wide Y x 3.26 mm tall Z)
    shell = make_box("USBC_Shell", mid_x, cy, cz, depth_x, 8.94, 3.26, bevel=1.15)
    cavity = make_box("USBC_Cavity", front_x - 0.8, cy, cz, 2.0, 7.9, 2.35, bevel=0.8)
    tongue = make_box("USBC_Tongue", front_x - 1.2, cy, cz, 4.2, 6.5, 0.72, bevel=0.1)
    assign_mat(shell, mats["brushed_steel"])
    assign_mat(cavity, mats["dark_cavity"])
    assign_mat(tongue, mats["black_plastic"])
    return [shell, cavity, tongue]


def make_pcb_components_3d(board_name: str, comps_list: list[dict], mats: dict) -> list[bpy.types.Object]:
    """Populate real 3D SMD & connector bodies directly from CAD/pcb_components_3d.json."""
    objs: list[bpy.types.Object] = []
    skip_kinds = {"mcu_esp32", "encoder", "usbc", "zif50", "led_act", "led_ring"}
    for c in comps_list:
        kind = c["kind"]
        if kind in skip_kinds:
            continue
        bx, by, bz = cad_to_bl(c["cx"], c["cy"], c["cz"])
        sx, sy, sz = float(c["sx"]), float(c["sz"]), float(c["sy"])
        ref = f"{board_name.upper()}_{c['ref']}"

        if kind == "elec_cap":
            r = 0.5 * min(sx, sy)
            base = make_box(f"{ref}_Base", bx, by, bz - sz / 2.0 + 0.4, sx + 0.3, sy + 0.3, 0.8, bevel=0.1)
            can = make_cyl(f"{ref}_Can", bx, by, bz + 0.3, r, sz - 0.6, axis="Z", bevel=0.25)
            band = make_box(f"{ref}_Cath", bx, by - r * 0.45, bz + sz / 2.0 - 0.05, r * 1.1, r * 0.75, 0.14)
            assign_mat(base, mats["black_plastic"])
            assign_mat(can, mats["brushed_steel"])
            assign_mat(band, mats["ic_black"])
            objs += [base, can, band]
        elif kind == "inductor":
            ind = make_box(ref, bx, by, bz, sx, sy, sz, bevel=0.35)
            assign_mat(ind, mats["ferrite"])
            objs.append(ind)
        elif kind in ("jst_ph8_smd", "jst_ph2_smd", "jst_ph8_ra", "jst_xh5_ra", "jst_xh3_ra", "jst_xh2_ra"):
            ho = make_box(ref, bx, by, bz, sx, sy, sz, bevel=0.22)
            assign_mat(ho, mats["jst_white"])
            objs.append(ho)
        elif kind in ("ic", "ic_reg", "ic_small", "sot23", "diode"):
            ic = make_box(ref, bx, by, bz, sx, sy, sz, bevel=0.10)
            assign_mat(ic, mats["ic_black"])
            objs.append(ic)
        elif kind == "fuse":
            fu = make_box(ref, bx, by, bz, sx, sy, sz, bevel=0.12)
            assign_mat(fu, mats["gold"])
            objs.append(fu)
        elif kind == "ferrite":
            fb = make_box(ref, bx, by, bz, sx, sy, sz, bevel=0.06)
            assign_mat(fb, mats["ferrite"])
            objs.append(fb)
        elif kind == "cap_smd":
            cm = make_box(ref, bx, by, bz, sx, sy, sz, bevel=0.05)
            assign_mat(cm, mats["mlcc_tan"])
            objs.append(cm)
        else:
            rm = make_box(ref, bx, by, bz, sx, sy, sz, bevel=0.04)
            assign_mat(rm, mats["ic_black"])
            objs.append(rm)
    return objs


def make_jst_kr_cables(mats: dict) -> list[bpy.types.Object]:
    """Model the two factory-assembled blue 8-pin JST A08KR08KR26E102A inter-board cables (0.000 mm^3 collision)!"""
    objs: list[bpy.types.Object] = []
    # Verified collision-free routing outside 9V battery AABB & PA12 cradle wall:
    cable_specs = [
        (
            "Cable_A08KR_UI_Bus",
            [
                (30.2, -19.1, -31.0),
                (28.5, -18.5, -24.5),
                (20.0, -16.8, -22.5),
                (17.5, -14.8, -22.0),
                (22.5, -14.4, -22.0),
            ],
            [(30.2, -19.1, -31.8, 18.0, 5.2, 4.8), (23.2, -14.4, -22.0, 5.2, 18.0, 4.8)],
        ),
        (
            "Cable_A08KR_LCD_Bus",
            [
                (2.6,  -19.1, -31.0),
                (17.5, -19.1, -30.5),
                (19.0, -16.8, -16.0),
                (18.0, -14.6,  -3.5),
                (22.5, -14.4,  -1.0),
            ],
            [(2.6, -19.1, -31.8, 18.0, 5.2, 4.8), (23.2, -14.4, -1.0, 5.2, 18.0, 4.8)],
        ),
    ]
    for name, pts_cad, plugs in cable_specs:
        # White 08KR-6S-P plug housings on both ends
        for pi, (px, py, pz, sx, sy, sz) in enumerate(plugs):
            bx, by, bz = cad_to_bl(px, py, pz)
            plug = make_box(f"{name}_Plug{pi}", bx, by, bz, sx, sy, sz, bevel=0.25)
            assign_mat(plug, mats["jst_white"])
            objs.append(plug)

        # 8-conductor blue UL1061 26 AWG ribbon cable curve
        curve_data = bpy.data.curves.new(name, type="CURVE")
        curve_data.dimensions = "3D"
        curve_data.bevel_depth = 0.65
        curve_data.bevel_resolution = 3
        curve_data.extrude = 5.2
        spline = curve_data.splines.new("BEZIER")
        spline.bezier_points.add(len(pts_cad) - 1)
        for i, p in enumerate(pts_cad):
            bp = spline.bezier_points[i]
            bp.co = Vector(cad_to_bl(*p))
            bp.handle_left_type = "AUTO"
            bp.handle_right_type = "AUTO"
        cobj = link_obj(bpy.data.objects.new(name, curve_data))
        assign_mat(cobj, mats["kr_blue"])
        objs.append(cobj)
    return objs


# =============================================================================
# 4. STUDIO ENVIRONMENT, LIGHTING & CAMERA RIG
# =============================================================================
def build_studio_floor(mats: dict) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Dark studio sweep for pedal renders & clean bright-neutral sweep for 3D bracket showcase."""
    # Curved backdrop sweep
    bm = bmesh.new()
    # Ground plane from x=-500..+500, y=-500..+500 at z = -37.55 (just touching bottom rubber feet!)
    bmesh.ops.create_grid(bm, x_segments=2, y_segments=2, size=600.0)
    bmesh.ops.translate(bm, verts=bm.verts[:], vec=(0.0, 0.0, -37.6))
    mesh = bpy.data.meshes.new("Studio_Floor_Dark")
    bm.to_mesh(mesh)
    bm.free()
    floor_dark = link_obj(bpy.data.objects.new("Studio_Floor_Dark", mesh))
    assign_mat(floor_dark, mats["floor_dark"])

    # Dedicated clean studio pedestal plane for shot 07 (brackets alone)
    bm2 = bmesh.new()
    bmesh.ops.create_grid(bm2, x_segments=2, y_segments=2, size=600.0)
    bmesh.ops.translate(bm2, verts=bm2.verts[:], vec=(0.0, 0.0, -31.1))
    mesh2 = bpy.data.meshes.new("Studio_Floor_Light")
    bm2.to_mesh(mesh2)
    bm2.free()
    floor_light = link_obj(bpy.data.objects.new("Studio_Floor_Light", mesh2))
    assign_mat(floor_light, mats["floor_light"])
    floor_light.hide_render = True
    floor_light.hide_viewport = True
    return floor_dark, floor_light


def aim_at(obj: bpy.types.Object, loc: tuple[float, float, float], target: tuple[float, float, float]):
    obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def setup_lights() -> dict[str, bpy.types.Object]:
    lights = {}

    def add_area(name, loc, target, energy, size, size_y=None, color=(1.0, 1.0, 1.0)):
        ldata = bpy.data.lights.new(name, "AREA")
        ldata.energy = energy
        ldata.color = color
        if size_y is not None:
            ldata.shape = "RECTANGLE"
            ldata.size = size
            ldata.size_y = size_y
        else:
            ldata.shape = "SQUARE"
            ldata.size = size
        lobj = link_obj(bpy.data.objects.new(name, ldata))
        aim_at(lobj, loc, target)
        lights[name] = lobj
        return lobj

    # Remember: 1 BU = 1 mm, Cycles treats 1 BU as 1 m for inverse-square falloff -> scale energies accordingly!
    # At distance ~220 BU, 1/d^2 = 2e-5; energy ~120,000 W produces crisp balanced ~2.5 W/m^2 softbox irradiance.
    add_area("Key_Warm",    (-170, -150, 190), (0, 0, -5),  135000, 160, 110, (1.00, 0.96, 0.92))
    add_area("Fill_Cool",   (160,   160, 130), (0, 0, -5),   58000, 180, 140, (0.86, 0.93, 1.00))
    add_area("Rim_Back",    (195,  -120, 115), (0, 0, -5),   95000, 150,  70, (0.94, 0.97, 1.00))
    add_area("Overhead",    (-15,    10, 240), (0, 0,  0),   42000, 220, 160, (0.98, 0.99, 1.00))
    add_area("Under_Fill",  (-120,  110, -160),(0, 0, -25),  65000, 180, 140, (0.95, 0.97, 1.00))
    return lights


def make_group_empty(name: str, objs: list[bpy.types.Object]) -> bpy.types.Object:
    empty = link_obj(bpy.data.objects.new(name, None))
    empty.location = (0.0, 0.0, 0.0)
    for o in objs:
        o.parent = empty
    return empty


def set_group_visible(objs: list[bpy.types.Object], visible: bool):
    for o in objs:
        o.hide_render = not visible
        o.hide_viewport = not visible


# =============================================================================
# 5. MAIN ASSEMBLY BUILDER & 8-SHOT STUDIO RENDER PIPELINE
# =============================================================================
def main():
    args = parse_args()
    layout = json.loads((CAD_DIR / "layout.json").read_text())
    iface = json.loads((CAD_DIR / "pcb_mechanical_interface.json").read_text())
    pcb3d = json.loads((CAD_DIR / "pcb_components_3d.json").read_text())

    clean_scene()
    RENDERS_DIR.mkdir(parents=True, exist_ok=True)
    TEX_DIR.mkdir(parents=True, exist_ok=True)

    # 1) Generate high-res PIL textures
    lcd_tex = generate_lcd_texture(TEX_DIR / "lcd_stage_ui.png")
    top_uv_tex = generate_top_uv_texture(TEX_DIR / "uv_top_artwork.png", layout)
    back_uv_tex = generate_back_uv_texture(TEX_DIR / "uv_back_artwork.png", layout)
    bat_tex = generate_battery_texture(TEX_DIR / "battery_label.png")

    # 2) Build physically-based Blender Cycles materials
    mats = {
        "enclosure": make_enclosure_material(top_uv_tex, back_uv_tex),
        "lid": make_pbr_mat("Tayda_Lid_MatteBlack", (0.016, 0.017, 0.020), metallic=0.18, roughness=0.46, bump_scale=3.2, bump_strength=0.22),
        "knob_black": make_pbr_mat("Knob_Anodized_Black", (0.020, 0.021, 0.024), metallic=0.82, roughness=0.34, bump_scale=8.0, bump_strength=0.06),
        "brushed_steel": make_pbr_mat("Brushed_Stainless", (0.76, 0.78, 0.80), metallic=1.0, roughness=0.22, bump_scale=6.0, bump_strength=0.04),
        "nickel": make_pbr_mat("Machined_Nickel", (0.70, 0.71, 0.69), metallic=1.0, roughness=0.26),
        "gold": make_pbr_mat("ENIG_Gold", (0.86, 0.66, 0.22), metallic=1.0, roughness=0.20),
        "pa12": make_pbr_mat("PA12_HP_Charcoal", (0.036, 0.038, 0.044), metallic=0.0, roughness=0.58, bump_scale=4.5, bump_strength=0.16),
        "pa12_clamp": make_pbr_mat("PA12_Clamp_Slate", (0.055, 0.062, 0.072), metallic=0.0, roughness=0.52, bump_scale=4.5, bump_strength=0.14),
        "pa12_showcase": make_pbr_mat("PA12_Showcase_Dark", (0.055, 0.060, 0.070), metallic=0.0, roughness=0.52, bump_scale=4.5, bump_strength=0.15),
        "clamp_showcase": make_pbr_mat("Clamp_Showcase_BlueGrey", (0.14, 0.19, 0.26), metallic=0.0, roughness=0.45, bump_scale=4.5, bump_strength=0.12),
        "sla_plate": make_pbr_mat("SLA_8001_ClearFrosted", (0.78, 0.90, 0.98), metallic=0.0, roughness=0.18, transmission=0.72, ior=1.52, coat=0.5),
        "pcb_main": make_pbr_mat("PCB_Main_MatteBlack", (0.015, 0.018, 0.022), metallic=0.06, roughness=0.42, coat=0.15),
        "pcb_ui": make_pbr_mat("PCB_UI_MatteBlack", (0.018, 0.020, 0.024), metallic=0.06, roughness=0.44),
        "fpc_kapton": make_pbr_mat("FPC_Polyimide_Kapton", (0.86, 0.32, 0.03), metallic=0.18, roughness=0.26, coat=0.45),
        "zif_latch": make_pbr_mat("Hirose_ZIF_Latch", (0.06, 0.036, 0.025), metallic=0.05, roughness=0.36),
        "lcd_metal": make_pbr_mat("LCD_Rear_Metal", (0.68, 0.71, 0.75), metallic=0.92, roughness=0.30),
        "ic_black": make_pbr_mat("IC_Epoxy_Black", (0.022, 0.022, 0.025), metallic=0.02, roughness=0.42),
        "mlcc_tan": make_pbr_mat("MLCC_Ceramic_Tan", (0.58, 0.38, 0.20), metallic=0.05, roughness=0.34),
        "kr_blue": make_pbr_mat("JST_KR_UL1061_Blue", (0.04, 0.32, 0.88), metallic=0.0, roughness=0.38, coat=0.25),
        "ferrite": make_pbr_mat("Inductor_Ferrite", (0.045, 0.045, 0.048), metallic=0.15, roughness=0.52),
        "jst_white": make_pbr_mat("JST_Nylon_White", (0.82, 0.81, 0.77), metallic=0.0, roughness=0.42),
        "switch_blue": make_pbr_mat("Encoder_Blue", (0.05, 0.22, 0.48), metallic=0.05, roughness=0.40),
        "black_plastic": make_pbr_mat("Black_Nylon", (0.022, 0.022, 0.026), metallic=0.0, roughness=0.48),
        "rubber": make_pbr_mat("Rubber_3M_Black", (0.014, 0.014, 0.016), metallic=0.0, roughness=0.78),
        "screw_black": make_pbr_mat("Screw_BlackOxide", (0.032, 0.034, 0.038), metallic=0.88, roughness=0.32),
        "dark_cavity": make_pbr_mat("Dark_Cavity", (0.004, 0.004, 0.005), metallic=0.0, roughness=0.9),
        "lcd_glass": make_pbr_mat("LCD_Bezel_Glass", (0.010, 0.012, 0.016), metallic=0.0, roughness=0.05, coat=0.9),
        "lcd_ui": make_image_emissive_mat("LCD_Stage_UI", lcd_tex, emit_strength=3.4, roughness=0.06),
        "act_led": make_pbr_mat(
            "Activated_LED_EmeraldCyan",
            (0.18, 1.0, 0.68),
            roughness=0.10,
            transmission=0.25,
            ior=1.586,
            emit_color=(0.02, 1.0, 0.56),
            emit_strength=16.5,
        ),
        "act_smd": make_pbr_mat("WS2812B_Act", (0.15, 1.0, 0.64), emit_color=(0.02, 1.0, 0.56), emit_strength=12.0),
        "floor_dark": make_pbr_mat("Studio_Floor_Dark", (0.018, 0.020, 0.026), metallic=0.05, roughness=0.42),
        "floor_light": make_pbr_mat("Studio_Floor_Light", (0.58, 0.60, 0.64), metallic=0.0, roughness=0.62),
    }

    # Vivid per-knob RGB Bank/Category materials (5x identical Ø19.5 mm frosted halos + clear TIR collectors)
    knob_rgb_specs = [
        ("ENC0", (1.00, 0.36, 0.01), 8.2, 2.0),   # MAIN: Warm Amber/Orange (Category color)
        ("ENC1", (0.00, 0.88, 1.00), 7.8, 1.8),   # P1: Bank 1 Cyan (DRIVE)
        ("ENC2", (0.00, 0.88, 1.00), 7.8, 1.8),   # P2: Bank 1 Cyan (TONE)
        ("ENC3", (0.00, 0.88, 1.00), 7.8, 1.8),   # P3: Bank 1 Cyan (LEVEL)
        ("ENC4", (1.00, 0.56, 0.04), 8.0, 1.9),   # P4: Bank 2 Warm Amber (MIX)
    ]
    halo_mats = {
        enc_id: make_rgb_halo_material(f"RGB_Halo_{enc_id}", rgb, h_str)
        for enc_id, rgb, h_str, _ in knob_rgb_specs
    }
    collector_mats = {
        enc_id: make_rgb_collector_material(f"RGB_Collector_{enc_id}", rgb, c_str)
        for enc_id, rgb, _, c_str in knob_rgb_specs
    }
    smd_led_mats = {
        enc_id: make_pbr_mat(f"SMD_LED_{enc_id}", rgb, emit_color=rgb, emit_strength=14.0)
        for enc_id, rgb, _, _ in knob_rgb_specs
    }

    # 3) Import ALL verified real STLs at 1:1 mm scale & verify bounding boxes
    print("Importing verified CAD/FAB STLs (1 BU = 1 mm):")
    box_o = import_stl(CAD_DIR / "tayda-1590bb-box.stl", "Tayda_1590BB_Box", y_up_to_z_up=True)
    lid_o = import_stl(CAD_DIR / "tayda-1590bb-lid.stl", "Tayda_1590BB_Lid", y_up_to_z_up=True)
    chassis_o = import_stl(FAB3_DIR / "chassis.stl", "PA12_Chassis", y_up_to_z_up=True)
    clamp_o = import_stl(FAB3_DIR / "lcd-clamp.stl", "PA12_LCD_Clamp", y_up_to_z_up=True)
    optics_plate_o = import_stl(FAB3_DIR / "rgb-optics-plate.stl", "SLA_RGB_Optics_Plate", y_up_to_z_up=False)

    assign_mat(box_o, mats["enclosure"])
    assign_mat(lid_o, mats["lid"])
    assign_mat(chassis_o, mats["pa12"])
    assign_mat(clamp_o, mats["pa12_clamp"])
    assign_mat(optics_plate_o, mats["sla_plate"])
    optics_plate_o.hide_render = True
    optics_plate_o.hide_viewport = True

    for o in (box_o, lid_o, chassis_o, clamp_o, optics_plate_o):
        print_bounds(o)

    assert abs(box_o.dimensions.x - 119.5) < 0.2, f"Unexpected box X: {box_o.dimensions.x}"
    assert abs(box_o.dimensions.y - 94.0) < 0.2, f"Unexpected box Y: {box_o.dimensions.y}"
    assert abs(box_o.dimensions.z - 30.0) < 0.2, f"Unexpected box Z: {box_o.dimensions.z}"

    # 4) Build Layer Groups (for clean closed, exploded, cutaway, stack-fit & open-bottom views)
    grp_knobs_top = []
    grp_rgb_collars = []
    grp_box_and_walls = [box_o]
    grp_ui_and_lcd = []
    grp_chassis = [chassis_o, clamp_o]
    grp_cables = []
    grp_main_pcb = []
    grp_battery = []
    grp_lid_bottom = [lid_o]

    # --- 4a. 5x Identical Encoders, Knobs (14.9 mm Pantherkill), Brass Sleeves, M7 Nuts & Split RGB Optics ---
    collector_stl = FAB3_DIR / "rgb-collector.stl"
    halo_stl = FAB3_DIR / "rgb-halo.stl"
    for enc in layout["encoders"]:
        enc_id = enc["id"]
        cx, cy, _ = cad_to_bl(enc["x"], 0.0, enc["z"])

        collector = import_stl(collector_stl, f"RGB_Collector_{enc_id}", y_up_to_z_up=True)
        collector.location = (cx, cy, 0.0)
        assign_mat(collector, collector_mats[enc_id])

        halo = import_stl(halo_stl, f"RGB_Halo_{enc_id}", y_up_to_z_up=True)
        halo.location = (cx, cy, 0.0)
        assign_mat(halo, halo_mats[enc_id])
        grp_rgb_collars += [collector, halo]

        knob = make_machined_knob(f"Knob_{enc_id}", cx, cy, 3.4, enc["knob_od"], enc["knob_h"], is_main=False)
        assign_mat(knob, mats["knob_black"])
        # Brass 6.0mm-knurled -> 1/4" potentiometer adapter sleeve inside knob skirt
        sleeve = make_cyl(f"Brass_Sleeve_{enc_id}", cx, cy, 5.2, 3.175, 8.0)
        m7_wash = make_cyl(f"M7_Washer_{enc_id}", cx, cy, 0.25, 6.0, 0.5)
        m7_nut = make_hex_nut(f"M7_Nut_{enc_id}", cx, cy, 1.5, 10.0, 2.0)
        shaft = make_cyl(f"Shaft_{enc_id}", cx, cy, 2.5, 3.0, 12.0)
        assign_mat(sleeve, mats["gold"])
        assign_mat(m7_wash, mats["nickel"])
        assign_mat(m7_nut, mats["nickel"])
        assign_mat(shaft, mats["nickel"])
        grp_knobs_top += [knob, sleeve, m7_wash, m7_nut, shaft]

        # PEC11R-4x20K-S0024 Encoder body on Unified Front-Panel UI PCB (Z = -10.4 .. -3.9)
        ebody = make_box(f"PEC11R_Body_{enc_id}", cx, cy, -7.15, 13.2, 12.5, 6.5, bevel=0.35)
        etop = make_box(f"PEC11R_Shield_{enc_id}", cx, cy, -3.7, 12.6, 12.0, 0.6)
        ebush = make_cyl(f"PEC11R_Bushing_{enc_id}", cx, cy, -1.0, 3.45, 6.5)
        assign_mat(ebody, mats["switch_blue"])
        assign_mat(etop, mats["nickel"])
        assign_mat(ebush, mats["nickel"])
        grp_ui_and_lcd += [ebody, etop, ebush]

    # --- 4b. Lehle Footswitch ---
    fs = layout["footswitch"]
    fx, fy, _ = cad_to_bl(fs["x"], 0.0, fs["z"])
    fs_top, fs_internal = make_lehle_footswitch(fx, fy, mats)
    grp_knobs_top += fs_top
    grp_box_and_walls += fs_internal

    # --- 4c. Super-Bright Crystal Activated LED Light Pipe (Bivar PLP5-2-750) ---
    act = layout["activated_led"]
    ax, ay, _ = cad_to_bl(act["x"], 0.0, act["z"])
    act_pipe = make_dome_led_pipe("Activated_LED_Pipe", ax, ay, 0.0, 19.05)
    assign_mat(act_pipe, mats["act_led"])
    grp_chassis.append(act_pipe)
    act_light_data = bpy.data.lights.new("Activated_LED_Glow", "POINT")
    act_light_data.energy = 135.0
    act_light_data.color = (0.04, 1.0, 0.64)
    act_light_data.shadow_soft_size = 2.8
    act_light = link_obj(bpy.data.objects.new("Activated_LED_Glow", act_light_data))
    act_light.location = (ax, ay, 3.2)
    grp_chassis.append(act_light)

    # --- 4d. Compact Bare-Glass 2.4" ER-TFT024-3 LCD + 180° Folded 50-pin Orange Polyimide FPC ---
    lcd = layout["lcd"]
    lw = lcd["window_precoat_mm"]
    lg = lcd["glass_mm"]
    lwx, lwy, _ = cad_to_bl(lw["cx"], 0.0, lw["cz"])
    lgx, lgy, _ = cad_to_bl(lg["cx"], 0.0, lg["cz"])
    y_g_top = float(lcd["y_glass_top"])  # -2.90
    y_g_bot = float(lcd["y_glass_bot"])  # -5.50

    lcd_glass = make_box("ER_TFT024_Glass", lgx, lgy, 0.5 * (y_g_top + y_g_bot), lg["sx"], lg["sz"], lg["t"], bevel=0.22)
    assign_mat(lcd_glass, mats["lcd_glass"])
    lcd_back = make_box("ER_TFT024_BacklightMetal", lgx, lgy, y_g_bot + 0.14, lg["sx"] - 1.2, lg["sz"] - 1.2, 0.28, bevel=0.08)
    assign_mat(lcd_back, mats["lcd_metal"])
    ui_sx = lw["sx"] - 2.6
    ui_sy = lw["sz"] - 1.4
    lcd_screen = make_textured_quad("LCD_Stage_Screen", lwx + 0.7 - ui_sx / 2.0, lwx + 0.7 + ui_sx / 2.0, lwy - ui_sy / 2.0, lwy + ui_sy / 2.0, y_g_top + 0.06)
    assign_mat(lcd_screen, mats["lcd_ui"])
    grp_ui_and_lcd += [lcd_glass, lcd_back, lcd_screen]
    grp_ui_and_lcd += make_er_tft_fpc(layout, mats)

    # --- 4e. Unified Front-Panel UI PCB (82.0 x 69.5 mm) + ALL 82 Real KiCad Parts + 4x Brass Inserts ---
    ui_spec = layout["pcbs"]["ui_board"]
    ui_pts = [(x_c, -z_c) for x_c, z_c in ui_spec["outer_polygon_xz"]]
    ui_pcb = make_extruded_polygon("Unified_UI_PCB", ui_pts, ui_spec["y_bot_mm"], ui_spec["y_top_mm"])
    assign_mat(ui_pcb, mats["pcb_ui"])
    grp_ui_and_lcd.append(ui_pcb)

    ui_top = float(ui_spec["y_top_mm"])  # -10.40
    ui_bot = float(ui_spec["y_bot_mm"])  # -12.00

    # 4x ENIG gold mounting pads + M2.5 screws on UI PCB + 4x gold TC-M2,5x4 brass heat-set inserts in chassis
    for uh in ui_spec["align_holes"]:
        ux, uy, _ = cad_to_bl(uh["x"], 0.0, uh["z"])
        upad = make_cyl(f"UI_Pad_{uh['id']}", ux, uy, ui_top + 0.05, 2.5, 0.12)
        uscr = make_cyl(f"UI_Screw_{uh['id']}", ux, uy, ui_bot - 0.65, 2.1, 1.3, bevel=0.18)
        uins = make_cyl(f"UI_Insert_{uh['id']}", ux, uy, ui_top + 2.0, 2.3, 4.0, bevel=0.12)
        assign_mat(upad, mats["gold"])
        assign_mat(uscr, mats["brushed_steel"])
        assign_mat(uins, mats["gold"])
        grp_ui_and_lcd += [upad, uscr]
        grp_chassis.append(uins)

    # 20 glowing SK6812-EC20 2020 SMD LEDs on Unified UI PCB
    for led in iface["ui_board"]["collar_rgb_leds"]:
        lx, ly, _ = cad_to_bl(led["cad_xz_mm"][0], 0.0, led["cad_xz_mm"][1])
        led_obj = make_box(f"LED_{led['ref_hint']}", lx, ly, ui_top + 0.45, 2.0, 2.0, 0.90)
        assign_mat(led_obj, smd_led_mats[led["encoder"]])
        grp_ui_and_lcd.append(led_obj)

    # All remaining real UI PCB components (U1 TCA9555PWR, Q1 AO3400A, C1 47uF, J1/J2 B.Cu R/A S8B-PH-K-S, 48 passives)
    grp_ui_and_lcd += make_pcb_components_3d("ui", pcb3d["ui"], mats)

    # --- 4f. 4-Layer Main PCB (81 x 82.5 mm w/ Battery Cutout) + ALL 106 Real KiCad Parts + 5x Brass Inserts ---
    mb = layout["pcbs"]["main_board"]
    mb_pts = [(x_c, -z_c) for x_c, z_c in mb["outer_polygon_xz"]]
    bc = mb["battery_cutout_xz"]
    hole_rect = (bc["x0"], bc["x1"], -bc["z1"], -bc["z0"])
    main_pcb = make_extruded_polygon("Main_PCB_4L", mb_pts, mb["y_bot_mm"], mb["y_top_mm"], hole_rect_xy=hole_rect)
    assign_mat(main_pcb, mats["pcb_main"])
    grp_main_pcb.append(main_pcb)

    mb_top = mb["y_top_mm"]  # -21.5
    mb_bot = mb["y_bot_mm"]  # -23.1
    for mh in mb["mount_holes"]:
        hx, hy, _ = cad_to_bl(mh["x"], 0.0, mh["z"])
        pad = make_cyl(f"Main_Pad_{mh['id']}", hx, hy, mb_top + 0.06, 2.8, 0.14)
        scr = make_cyl(f"Main_Screw_{mh['id']}", hx, hy, mb_top + 0.70, 2.2, 1.4, bevel=0.2)
        mins = make_cyl(f"Main_Insert_{mh['id']}", hx, hy, mb_bot - 2.0, 2.3, 4.0, bevel=0.12)
        assign_mat(pad, mats["gold"])
        assign_mat(scr, mats["brushed_steel"])
        assign_mat(mins, mats["gold"])
        grp_main_pcb += [pad, scr]
        grp_chassis.append(mins)

    # ESP32-A1S V2.3 Shielded Audio DSP Module
    mcu = iface["main_board"]["locked_components"]["U_MCU_ESP32_A1S"]
    mcx, mcy, _ = cad_to_bl(mcu["cad_xz_mm"][0], 0.0, mcu["cad_xz_mm"][1])
    mcu_pcb = make_box("ESP32_A1S_Substrate", mcx, mcy, mb_top + 0.45, 19.0, 31.5, 0.9)
    mcu_can = make_box("ESP32_A1S_RF_Can", mcx, mcy - 2.2, mb_top + 1.95, 16.5, 22.0, 2.3, bevel=0.3)
    assign_mat(mcu_pcb, mats["pcb_ui"])
    assign_mat(mcu_can, mats["brushed_steel"])
    grp_main_pcb += [mcu_pcb, mcu_can]

    # USB-C Receptacle TYPE-C-31-M-12
    grp_main_pcb += make_usbc_receptacle(iface, mats)

    # SK6812-B Activated LED SMD5050 (D6) on Main PCB toe bridge (-24.0, 0.0)
    led_act_smd = make_box("LED_ACT_SK6812B_D6", ax, ay, mb_top + 0.80, 5.0, 5.0, 1.60, bevel=0.15)
    assign_mat(led_act_smd, mats["act_smd"])
    grp_main_pcb.append(led_act_smd)

    # ALL remaining real Main PCB SMT & right-angle TH components from KiCad (U1-U5, U7, L1, 6x elec caps, J1/J3-J7, passives!)
    grp_main_pcb += make_pcb_components_3d("main", pcb3d["main"], mats)

    # --- 4f2. Factory-Assembled Blue 8-pin JST A08KR08KR26E102A Inter-Board Cables ---
    grp_cables += make_jst_kr_cables(mats)

    # --- 4g. 9V Battery + Keystone 233 Snap Clip ---
    grp_battery += make_battery_9v(layout, bat_tex, mats)

    # --- 4h. Side-Wall Jacks (Output Left +Y, Input Right -Y, Same Sky PJ-011A 9V DC Back +X) ---
    j_out = layout["jacks"]["output"]
    ox, oy, oz = cad_to_bl(j_out["x"], j_out["y"], j_out["z"])
    grp_box_and_walls += make_audio_jack("Jack_OUT", ox, oy, oz, +1.0, mats)

    j_in = layout["jacks"]["input"]
    ix, iy, iz = cad_to_bl(j_in["x"], j_in["y"], j_in["z"])
    grp_box_and_walls += make_audio_jack("Jack_IN", ix, iy, iz, -1.0, mats)

    grp_box_and_walls += make_dc_jack(layout, mats)

    # --- 4i. Bottom Lid Hardware: 4x Essentra RBS-1BK Rubber Feet + 4x 6-32 Black Screws ---
    for i, (fx_c, fz_c) in enumerate(((43.0, 31.0), (43.0, -31.0), (-43.0, 31.0), (-43.0, -31.0))):
        fx_b, fy_b, _ = cad_to_bl(fx_c, 0.0, fz_c)
        foot = make_cyl(f"Rubber_Foot_{i}", fx_b, fy_b, -35.75, 6.35, 3.5, bevel=0.9)
        assign_mat(foot, mats["rubber"])
        grp_lid_bottom.append(foot)

    for i, (bx_c, bz_c) in enumerate(layout["enclosure"]["corner_bosses_xz"]):
        bx_b, by_b, _ = cad_to_bl(bx_c, 0.0, bz_c)
        scr = make_cyl(f"Lid_Screw_632_{i}", bx_b, by_b, -34.2, 3.1, 1.0, bevel=0.25)
        assign_mat(scr, mats["screw_black"])
        grp_lid_bottom.append(scr)

    # Parent each assembly layer to a clean Empty rig for effortless closed/exploded/open poses
    rig_knobs = make_group_empty("Rig_01_KnobsTop", grp_knobs_top)
    rig_collars = make_group_empty("Rig_02_RGBCollars", grp_rgb_collars)
    rig_box = make_group_empty("Rig_03_BoxWalls", grp_box_and_walls)
    rig_ui = make_group_empty("Rig_04_UI_LCD", grp_ui_and_lcd)
    rig_chassis = make_group_empty("Rig_05_PA12_Chassis", grp_chassis)
    rig_cables = make_group_empty("Rig_05b_JST_KR_Cables", grp_cables)
    rig_main = make_group_empty("Rig_06_MainPCB", grp_main_pcb)
    rig_battery = make_group_empty("Rig_07_Battery9V", grp_battery)
    rig_lid = make_group_empty("Rig_08_BottomLid", grp_lid_bottom)

    all_rigs = [rig_knobs, rig_collars, rig_box, rig_ui, rig_chassis, rig_cables, rig_main, rig_battery, rig_lid]
    all_groups = [
        grp_knobs_top,
        grp_rgb_collars,
        grp_box_and_walls,
        grp_ui_and_lcd,
        grp_chassis,
        grp_cables,
        grp_main_pcb,
        grp_battery,
        grp_lid_bottom,
    ]

    # 5) Studio Environment, Cycles CPU + OpenImageDenoise + AgX
    floor_dark, floor_light = build_studio_floor(mats)
    lights = setup_lights()

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = args.samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    avail_denoisers = [i.identifier for i in scene.cycles.bl_rna.properties["denoiser"].enum_items]
    if "OPENIMAGEDENOISE" in avail_denoisers:
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    elif avail_denoisers:
        scene.cycles.use_denoising = True
    else:
        scene.cycles.use_denoising = False
    scene.cycles.sample_clamp_direct = 14.0
    scene.cycles.sample_clamp_indirect = 2.4
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.render.resolution_x = args.width
    scene.render.resolution_y = args.height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.15

    world = bpy.data.worlds.new("Dark_Studio_World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.022, 0.026, 0.036, 1.0)
    bg.inputs["Strength"].default_value = 0.35

    cam_data = bpy.data.cameras.new("Studio_Cam")
    cam_data.lens = 52.0
    cam_data.clip_start = 0.5
    cam_data.clip_end = 4000.0
    cam = link_obj(bpy.data.objects.new("Studio_Cam", cam_data))
    scene.camera = cam

    def reset_assembly():
        for r in all_rigs:
            r.location = (0.0, 0.0, 0.0)
            r.rotation_euler = (0.0, 0.0, 0.0)
        for g in all_groups:
            set_group_visible(g, True)
        chassis_o.location = (0.0, 0.0, 0.0)
        chassis_o.rotation_euler = (0.0, 0.0, 0.0)
        clamp_o.location = (0.0, 0.0, 0.0)
        clamp_o.rotation_euler = (0.0, 0.0, 0.0)
        assign_mat(chassis_o, mats["pa12"])
        assign_mat(clamp_o, mats["pa12_clamp"])
        optics_plate_o.hide_render = True
        optics_plate_o.hide_viewport = True
        optics_plate_o.location = (0.0, 0.0, 0.0)
        floor_dark.hide_render = False
        floor_dark.hide_viewport = False
        floor_light.hide_render = True
        floor_light.hide_viewport = True
        bg.inputs["Color"].default_value = (0.022, 0.026, 0.036, 1.0)
        bg.inputs["Strength"].default_value = 0.35
        scene.view_settings.exposure = 0.15
        lights["Under_Fill"].data.energy = 20000
        lights["Key_Warm"].data.energy = 135000
        lights["Fill_Cool"].data.energy = 58000
        lights["Rim_Back"].data.energy = 95000
        lights["Overhead"].data.energy = 42000

    # Pack textures & save closed-assembly .blend BEFORE view loop so default .blend opens clean
    bpy.ops.file.pack_all()
    if not args.no_save_blend:
        reset_assembly()
        aim_at(cam, (-205, -118, 150), (0, 2, -10))
        blend_path = RENDERS_DIR / "scentless-apprentice.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
        print(f"Saved Blender scene: {blend_path}")

    # 6) Define the 9 Studio Cycles Shots (V3.1 Production Set)
    def configure_shot(shot_name: str) -> tuple[tuple[float, float, float], tuple[float, float, float], float]:
        reset_assembly()

        if shot_name == "01-hero-closed":
            return ((-205, -118, 154), (2, 1, -9), 50.0)

        if shot_name == "02-exploded-assembly":
            rig_knobs.location.z   = +112.0
            rig_collars.location.z = +82.0
            rig_box.location.z     = +48.0
            rig_ui.location.z      = -8.0
            rig_chassis.location.z = -46.0
            rig_cables.location.z  = -64.0
            rig_main.location.z    = -84.0
            rig_battery.location.z = -110.0
            rig_lid.location.z     = -138.0
            floor_dark.hide_render = True
            bg.inputs["Color"].default_value = (0.025, 0.030, 0.042, 1.0)
            bg.inputs["Strength"].default_value = 0.50
            lights["Under_Fill"].data.energy = 115000
            return ((-455, -318, 142), (6, 0, -22), 35.0)

        if shot_name == "03-bottom-open-battery":
            for r in all_rigs:
                r.rotation_euler = (math.pi, 0.0, 0.0)
                r.location.z = -18.0
            rig_lid.location = (-8.0, -104.0, -18.0)
            rig_lid.rotation_euler = (math.radians(158.0), math.radians(-6.0), math.radians(12.0))
            floor_dark.hide_render = True
            bg.inputs["Color"].default_value = (0.026, 0.031, 0.042, 1.0)
            bg.inputs["Strength"].default_value = 0.52
            lights["Key_Warm"].data.energy = 160000
            lights["Overhead"].data.energy = 90000
            return ((-215, -172, 222), (-2, -34, -8), 44.0)

        if shot_name == "04-knobs-rgb-closeup":
            scene.view_settings.exposure = 0.08
            return ((-92, -74, 88), (24, 2, 3), 46.0)

        if shot_name == "05-stomp-led-screen":
            return ((-132, -56, 86), (-12, -1, 1), 54.0)

        if shot_name == "06-back-usbc-dc":
            lights["Rim_Back"].data.energy = 160000
            lights["Fill_Cool"].data.energy = 120000
            return ((168, 52, 34), (56, -2, -16), 62.0)

        if shot_name == "07-bracket-3d-parts":
            for g in all_groups:
                set_group_visible(g, False)
            chassis_o.hide_render = False
            chassis_o.hide_viewport = False
            clamp_o.hide_render = False
            clamp_o.hide_viewport = False
            optics_plate_o.hide_render = False
            optics_plate_o.hide_viewport = False

            assign_mat(chassis_o, mats["pa12_showcase"])
            assign_mat(clamp_o, mats["clamp_showcase"])

            chassis_o.location = (-20.0, 40.0, 0.0)
            clamp_o.location = (-20.0, 40.0, 18.0)
            optics_plate_o.location = (-48.0, -52.0, -31.0)

            floor_dark.hide_render = True
            floor_light.hide_render = False
            floor_light.hide_viewport = False
            bg.inputs["Color"].default_value = (0.48, 0.51, 0.56, 1.0)
            bg.inputs["Strength"].default_value = 0.72
            scene.view_settings.exposure = 0.25
            lights["Key_Warm"].data.energy = 165000
            lights["Fill_Cool"].data.energy = 90000
            lights["Overhead"].data.energy = 75000
            return ((-220, -186, 186), (0, -4, -15), 42.0)

        if shot_name == "08-inside-cutaway":
            box_o.hide_render = True
            box_o.hide_viewport = True
            set_group_visible(grp_knobs_top, False)
            lights["Overhead"].data.energy = 105000
            lights["Key_Warm"].data.energy = 152000
            return ((-128, -118, 148), (6, -4, -12), 48.0)

        if shot_name == "09-internal-stack-side":
            # Low side/3-quarter cutaway showing exact vertical Z-stack fit:
            # Main PCB + ESP32-A1S + Blue A08KR cables + UI B.Cu S8B-PH-K-S + UI PCB + ER-TFT024-3 + PJ-011A + 9V Battery!
            box_o.hide_render = True
            box_o.hide_viewport = True
            set_group_visible(grp_lid_bottom, False)
            set_group_visible(grp_knobs_top, False)
            floor_dark.hide_render = True
            bg.inputs["Color"].default_value = (0.025, 0.032, 0.045, 1.0)
            bg.inputs["Strength"].default_value = 0.55
            lights["Key_Warm"].data.energy = 155000
            lights["Fill_Cool"].data.energy = 95000
            lights["Under_Fill"].data.energy = 75000
            return ((-118, 152, 22), (10, -4, -15), 54.0)

        raise ValueError(f"Unknown shot: {shot_name}")

    all_shots = [
        "01-hero-closed",
        "02-exploded-assembly",
        "03-bottom-open-battery",
        "04-knobs-rgb-closeup",
        "05-stomp-led-screen",
        "06-back-usbc-dc",
        "07-bracket-3d-parts",
        "08-inside-cutaway",
        "09-internal-stack-side",
    ]
    shots = [s for s in all_shots if not args.only or s in args.only]

    artifact_renders = Path(
        "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
        "df84258d-7bc8-478b-a41d-7f997205621d/renders"
    )
    for shot in shots:
        cam_loc, cam_tgt, lens = configure_shot(shot)
        cam_data.lens = lens
        aim_at(cam, cam_loc, cam_tgt)
        out_path = RENDERS_DIR / f"{shot}.png"
        scene.render.filepath = str(out_path)
        bpy.ops.render.render(write_still=True)
        size_kb = out_path.stat().st_size / 1024.0
        print(f"Rendered {out_path.name:28s} ({size_kb:7.1f} KB)")
        if artifact_renders.exists():
            shutil.copy2(out_path, artifact_renders / out_path.name)

    # Clean up temporary unpacked texture directory & any Blender backup .blend1 files
    if TEX_DIR.exists():
        shutil.rmtree(TEX_DIR, ignore_errors=True)
    for b1 in RENDERS_DIR.glob("*.blend1"):
        b1.unlink(missing_ok=True)
    print("All requested Blender Cycles renders complete!")


if __name__ == "__main__":
    main()
