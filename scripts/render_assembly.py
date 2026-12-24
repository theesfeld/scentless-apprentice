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
    """Generate crisp 960x720 2.4" ILI9341 Scentless Apprentice Stage UI PNG."""
    W, H = 960, 720
    img = Image.new("RGBA", (W, H), (7, 10, 18, 255))
    draw = ImageDraw.Draw(img)

    # Subtle dark stage gradient & micro-grid
    for y in range(0, H, 24):
        draw.line([(0, y), (W, y)], fill=(14, 20, 34, 255), width=1)
    for x in range(0, W, 24):
        draw.line([(x, 0), (x, H)], fill=(14, 20, 34, 255), width=1)

    # Top header bar
    draw.rectangle([(0, 0), (W, 118)], fill=(15, 22, 38, 255))
    draw.line([(0, 118), (W, 118)], fill=(45, 72, 118, 255), width=3)

    # Category accent bar on left (Electric Violet matching Main Knob)
    draw.rectangle([(0, 0), (14, 118)], fill=(155, 92, 255, 255))

    f_cat = _load_font(bold=True, mono=True, size=24)
    f_title = _load_font(bold=True, mono=False, size=46)
    f_pill = _load_font(bold=True, mono=True, size=26)
    f_val = _load_font(bold=True, mono=False, size=56)
    f_lbl = _load_font(bold=True, mono=False, size=30)
    f_sub = _load_font(bold=True, mono=True, size=20)
    f_foot = _load_font(bold=False, mono=True, size=22)

    draw.text((34, 14), "DISTORTION  //  BANK 1", font=f_cat, fill=(182, 140, 255, 255))
    draw.text((34, 48), "SCENTLESS RAT", font=f_title, fill=(246, 250, 255, 255))

    # ACTIVE glowing green pill
    pill_box = (W - 210, 28, W - 30, 88)
    draw.rounded_rectangle(pill_box, radius=28, fill=(16, 240, 152, 255), outline=(140, 255, 212, 255), width=3)
    _draw_centered_text(draw, (pill_box[0] + pill_box[2]) / 2, (pill_box[1] + pill_box[3]) / 2, "ACTIVE", f_pill, (6, 24, 16, 255), tracking=2.0)

    # 3 color-coded circular dial gauges matching P1 (Cyan), P2 (Amber), P3 (Magenta)
    gauges = [
        ("GAIN",   74, (0, 232, 255),   (0, 72, 92),   "P1 • B1", 175),
        ("FILTER", 58, (255, 164, 18),  (95, 52, 8),   "P2 • B1", 480),
        ("LEVEL",  82, (255, 42, 158),  (95, 14, 58),  "P3 • B1", 785),
    ]
    cy = 375
    radius = 118
    stroke = 22

    for label, pct, col, dim_col, tag, cx in gauges:
        # Subtle card backdrop
        draw.rounded_rectangle(
            [(cx - 138, 158), (cx + 138, 598)],
            radius=22,
            fill=(13, 19, 32, 255),
            outline=(30, 44, 68, 255),
            width=2,
        )
        # Top bank pill tag
        draw.rounded_rectangle(
            [(cx - 62, 174), (cx + 62, 210)],
            radius=12,
            fill=(*dim_col, 255),
            outline=(*col, 255),
            width=2,
        )
        _draw_centered_text(draw, cx, 192, tag, f_sub, (*col, 255), tracking=1.0)

        # Arc track (135 deg to 405 deg in PIL angles: 0=right, 90=down, 135=bottom-left, 45=bottom-right)
        arc_bb = [cx - radius, cy - radius, cx + radius, cy + radius]
        draw.arc(arc_bb, start=135, end=405, fill=(32, 44, 64, 255), width=stroke)
        # Outer faint glow halo
        span = 270.0 * (pct / 100.0)
        glow_bb = [cx - radius - 3, cy - radius - 3, cx + radius + 3, cy + radius + 3]
        draw.arc(glow_bb, start=135, end=135 + span, fill=(*dim_col, 255), width=stroke + 6)
        # Primary bright arc
        draw.arc(arc_bb, start=135, end=135 + span, fill=(*col, 255), width=stroke)

        # Endpoint bright dot
        end_rad = math.radians(135 + span)
        ex = cx + (radius - stroke / 2.0) * math.cos(end_rad)
        ey = cy + (radius - stroke / 2.0) * math.sin(end_rad)
        draw.ellipse([ex - 11, ey - 11, ex + 11, ey + 11], fill=(255, 255, 255, 255), outline=(*col, 255), width=3)

        # Value & label
        _draw_centered_text(draw, cx, cy - 6, f"{pct}", f_val, (248, 252, 255, 255))
        _draw_centered_text(draw, cx, cy + 44, "%", f_sub, (*col, 255))
        _draw_centered_text(draw, cx, 550, label, f_lbl, (238, 245, 255, 255), tracking=2.0)

    # Bottom footer strip with page dots & signal info
    draw.rectangle([(0, H - 82), (W, H)], fill=(12, 18, 30, 255))
    draw.line([(0, H - 82), (W, H - 82)], fill=(36, 56, 92, 255), width=2)
    draw.text((34, H - 56), "DSP 48kHz 24-BIT", font=f_foot, fill=(135, 165, 205, 255))
    draw.text((W - 220, H - 56), "MAIN: FX MENU", font=f_foot, fill=(182, 140, 255, 255))

    # 3 page dots
    dot_y = H - 41
    for i, dx in enumerate((-32, 0, 32)):
        r = 10 if i == 0 else 7
        col = (0, 232, 255, 255) if i == 0 else (58, 76, 106, 255)
        draw.ellipse([W / 2 + dx - r, dot_y - r, W / 2 + dx + r, dot_y + r], fill=col)

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


def generate_top_uv_texture(path: Path, layout: dict) -> Path:
    """Generate high-res 1880x2390 RGBA Tayda Side A UV-printed top artwork."""
    S = 20.0  # pixels per mm
    W = int(round(94.0 * S))
    H = int(round(119.5 * S))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    def pt(tx: float, ty: float) -> tuple[float, float]:
        # Tayda Side A: tx = Z_cad (-47..+47), ty = X_cad (-59.75..+59.75)
        return ((47.0 + tx) * S, (59.75 - ty) * S)

    white = (242, 245, 250, 255)
    silver = (210, 222, 238, 255)
    cyan = (96, 228, 255, 255)
    gold = (255, 212, 118, 255)

    # Outer crisp hairline border (86 x 111 mm)
    x0, y0 = pt(-43.0, +55.5)
    x1, y1 = pt(+43.0, -55.5)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=int(4.5 * S), outline=(170, 185, 205, 190), width=int(0.45 * S))

    f_badge = _load_font(bold=True, mono=True, size=int(2.15 * S))
    f_enc = _load_font(bold=True, mono=False, size=int(3.0 * S))
    f_io = _load_font(bold=True, mono=True, size=int(2.6 * S))
    f_eng = _load_font(bold=True, mono=True, size=int(2.3 * S))
    f_title = _load_font(bold=True, mono=False, size=int(4.1 * S))

    # Encoder labels
    for lbl, tx, ty, col in (
        ("MAIN", -29.50, +25.20, gold),
        ("P1",    -7.00, +27.20, cyan),
        ("P2",   +12.50, +27.20, cyan),
        ("P3",   +32.00, +27.20, cyan),
    ):
        _draw_centered_text(draw, *pt(tx, ty), lbl, f_enc, col, tracking=0.25 * S)

    # LCD technical bezel frame around W1
    lcd_w = layout["lcd"]["window_precoat_mm"]
    wx0, wy0 = pt(lcd_w["cz"] - (lcd_w["sz"] + 4.8) / 2, lcd_w["cx"] + (lcd_w["sx"] + 4.8) / 2)
    wx1, wy1 = pt(lcd_w["cz"] + (lcd_w["sz"] + 4.8) / 2, lcd_w["cx"] - (lcd_w["sx"] + 4.8) / 2)
    draw.rounded_rectangle([wx0, wy0, wx1, wy1], radius=int(3.2 * S), outline=cyan, width=int(0.55 * S))

    # Activated LED bezel ring (clean amber ring, zero perspective overlap)
    act = layout["activated_led"]
    ax, ay = pt(act["z"], act["x"])
    ar = 4.3 * S
    draw.ellipse([ax - ar, ay - ar, ax + ar, ay + ar], outline=gold, width=int(0.55 * S))

    # OUT (Left -Z) & IN (Right +Z) labels + outward arrows DIRECTLY OVER J_OUT & J_IN (JACK_X = -38.0 mm!)
    jy = float(layout["jacks"]["input"]["x"])  # -38.0 mm
    _draw_centered_text(draw, *pt(-29.5, jy + 3.4), "OUT", f_io, white, tracking=0.30 * S)
    _draw_centered_text(draw, *pt(+29.5, jy + 3.4), "IN",  f_io, white, tracking=0.30 * S)
    # Left-pointing OUT arrow along exact jack centerline (jy = -38.0 mm)
    ls0, ls1 = pt(-37.0, jy + 0.28), pt(-20.0, jy - 0.28)
    draw.rectangle([ls0[0], ls0[1], ls1[0], ls1[1]], fill=cyan)
    draw.polygon([pt(-39.2, jy), pt(-37.0, jy + 1.35), pt(-37.0, jy - 1.35)], fill=cyan)
    # Right-pointing IN arrow along exact jack centerline (jy = -38.0 mm)
    rs0, rs1 = pt(+20.0, jy + 0.28), pt(+37.0, jy - 0.28)
    draw.rectangle([rs0[0], rs0[1], rs1[0], rs1[1]], fill=cyan)
    draw.polygon([pt(+39.2, jy), pt(+37.0, jy + 1.35), pt(+37.0, jy - 1.35)], fill=cyan)

    # Primary nameplate at toe
    _draw_centered_text(draw, *pt(0.0, -50.8), "SCENTLESS APPRENTICE", f_title, white, tracking=0.55 * S)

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

    _draw_centered_text(draw, *pt(dc_z, -6.4), "9V DC (-)", f_main, white, tracking=0.25 * S)
    _draw_centered_text(draw, *pt(dc_z, -10.0), "300mA MIN", f_sub, gold, tracking=0.2 * S)

    _draw_centered_text(draw, *pt(usb_z, -7.2), "USB-C", f_main, cyan, tracking=0.35 * S)
    _draw_centered_text(draw, *pt(usb_z, -10.8), "FLASH / CLI", f_sub, white, tracking=0.2 * S)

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


def make_rgb_collar_material(name: str, rgb: tuple[float, float, float], halo_strength: float = 16.0) -> bpy.types.Material:
    """Two-zone optical SLA shader: glossy clear TIR collector below Z=0, vivid frosted glowing halo above Z=0."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

    # Smooth ramp across Z = -0.2 .. +0.3 mm (0 = clear internal collector, 1 = frosted external halo)
    z_ramp = nt.nodes.new("ShaderNodeMapRange")
    z_ramp.clamp = True
    z_ramp.inputs["From Min"].default_value = -0.2
    z_ramp.inputs["From Max"].default_value = 0.35
    z_ramp.inputs["To Min"].default_value = 0.0
    z_ramp.inputs["To Max"].default_value = 1.0
    nt.links.new(sep.outputs["Z"], z_ramp.inputs["Value"])

    # Slightly pale tinted base so translucent edges look like real frosted polycarbonate/SLA
    pale = (min(1.0, rgb[0] * 0.65 + 0.35), min(1.0, rgb[1] * 0.65 + 0.35), min(1.0, rgb[2] * 0.65 + 0.35), 1.0)
    clear_tint = (min(1.0, rgb[0] * 0.4 + 0.6), min(1.0, rgb[1] * 0.4 + 0.6), min(1.0, rgb[2] * 0.4 + 0.6), 1.0)

    col_mix = nt.nodes.new("ShaderNodeMix")
    col_mix.data_type = "RGBA"
    col_mix.inputs["A"].default_value = clear_tint
    col_mix.inputs["B"].default_value = pale
    nt.links.new(z_ramp.outputs["Result"], col_mix.inputs["Factor"])
    nt.links.new(col_mix.outputs["Result"], bsdf.inputs["Base Color"])

    # Roughness: glossy 0.08 on internal collector legs, velvety frosted 0.42 on external halo
    r_mix = nt.nodes.new("ShaderNodeMix")
    r_mix.data_type = "FLOAT"
    r_mix.inputs["A"].default_value = 0.08
    r_mix.inputs["B"].default_value = 0.42
    nt.links.new(z_ramp.outputs["Result"], r_mix.inputs["Factor"])
    nt.links.new(r_mix.outputs["Result"], bsdf.inputs["Roughness"])

    # Transmission: clear on internal legs, opaque frosted emissive diffuser on external halo
    t_mix = nt.nodes.new("ShaderNodeMix")
    t_mix.data_type = "FLOAT"
    t_mix.inputs["A"].default_value = 0.65
    t_mix.inputs["B"].default_value = 0.0
    nt.links.new(z_ramp.outputs["Result"], t_mix.inputs["Factor"])
    nt.links.new(t_mix.outputs["Result"], bsdf.inputs["Transmission Weight"])

    # Emission: soft internal light-pipe glow below Z=0, vivid saturated neon halo above Z=0
    set_bsdf(bsdf, "Emission Color", (*rgb, 1.0))
    e_mix = nt.nodes.new("ShaderNodeMix")
    e_mix.data_type = "FLOAT"
    e_mix.inputs["A"].default_value = halo_strength * 0.25
    e_mix.inputs["B"].default_value = halo_strength
    nt.links.new(z_ramp.outputs["Result"], e_mix.inputs["Factor"])
    nt.links.new(e_mix.outputs["Result"], bsdf.inputs["Emission Strength"])

    set_bsdf(bsdf, "IOR", 1.52)
    return mat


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


def make_battery_9v(layout: dict, bat_tex: Path, mats: dict) -> list[bpy.types.Object]:
    """Realistic 9V Alkaline Battery + Keystone 233 snap clip seated in open-bottom cradle."""
    b = layout["battery_9v"]
    x0, x1 = b["x_span"]
    z0, z1 = b["y_span"]  # CAD Y -> Blender Z (-31.0 .. -13.5)
    # CAD Z span (-27.5 .. +27.5) -> Blender Y (-27.5 .. +27.5). Snap clip on -Z_cad = +Y_b end!
    cx = (x0 + x1) / 2.0
    cz = (z0 + z1) / 2.0
    sx = x1 - x0 - 0.6  # 25.9 mm
    sz = z1 - z0 - 0.4  # 17.1 mm
    # Battery body sits y_b = -26.5 .. +21.0 (47.5 mm); snap clip on y_b = +21.0 .. +26.8
    cy_body = -2.75
    sy_body = 47.5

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

    # Snap terminals on +Y end of battery body
    term_pos = make_cyl("Bat_Term_Pos", cx - 6.3, cy_body + sy_body / 2.0 + 1.0, cz, 2.8, 2.2, axis="Y")
    term_neg = make_cyl("Bat_Term_Neg", cx + 6.3, cy_body + sy_body / 2.0 + 1.0, cz, 3.6, 2.2, axis="Y", segs=8)
    assign_mat(term_pos, mats["nickel"])
    assign_mat(term_neg, mats["nickel"])

    # Keystone 233 matte black snap clip cap on +Y end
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
    """Isolated switched 9V DC barrel jack on back wall (+X)."""
    dc = layout["dc_jack"]
    cx, cy, cz = cad_to_bl(dc["x"], dc["y"], dc["z"])
    flange = make_cyl("DC_Flange", cx + 0.6, cy, cz, 6.8, 2.2, axis="X", bevel=0.3)
    barrel_hole = make_cyl("DC_Bore", cx + 1.4, cy, cz, 3.1, 1.2, axis="X")
    pin = make_cyl("DC_CenterPin", cx + 0.5, cy, cz, 1.05, 3.0, axis="X")
    body = make_cyl("DC_Body", cx - 8.2, cy, cz, 6.0, 14.5, axis="X", bevel=0.4)
    assign_mat(flange, mats["black_plastic"])
    assign_mat(barrel_hole, mats["dark_cavity"])
    assign_mat(pin, mats["gold"])
    assign_mat(body, mats["black_plastic"])
    return [flange, barrel_hole, pin, body]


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

    clean_scene()
    RENDERS_DIR.mkdir(parents=True, exist_ok=True)
    TEX_DIR.mkdir(parents=True, exist_ok=True)

    # 1) Generate high-res PIL textures
    lcd_tex = generate_lcd_texture(TEX_DIR / "lcd_stage_ui.png")
    top_uv_tex = generate_top_uv_texture(TEX_DIR / "uv_top_artwork.png", layout)
    back_uv_tex = generate_back_uv_texture(TEX_DIR / "uv_back_artwork.png", layout)
    bat_tex = generate_battery_texture(TEX_DIR / "battery_label.png")

    # 2) Build physically-based Blender 4.0.2 materials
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
        "pcb_main": make_pbr_mat("PCB_Main_DarkEmerald", (0.012, 0.085, 0.042), metallic=0.08, roughness=0.38, coat=0.25),
        "pcb_ui": make_pbr_mat("PCB_UI_MatteBlack", (0.018, 0.020, 0.024), metallic=0.05, roughness=0.46),
        "pcb_lcd": make_pbr_mat("PCB_Waveshare_Blue", (0.016, 0.095, 0.26), metallic=0.08, roughness=0.36, coat=0.2),
        "ic_black": make_pbr_mat("IC_Epoxy_Black", (0.022, 0.022, 0.025), metallic=0.02, roughness=0.42),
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
            emit_strength=16.0,
        ),
        "act_smd": make_pbr_mat("WS2812B_Act", (0.15, 1.0, 0.64), emit_color=(0.02, 1.0, 0.56), emit_strength=12.0),
        "floor_dark": make_pbr_mat("Studio_Floor_Dark", (0.018, 0.020, 0.026), metallic=0.05, roughness=0.42),
        "floor_light": make_pbr_mat("Studio_Floor_Light", (0.58, 0.60, 0.64), metallic=0.0, roughness=0.62),
    }

    # Distinct vivid RGB collar materials (Main = Electric Violet/White, P1 = Cyan, P2 = Amber, P3 = Magenta)
    knob_rgb_specs = [
        ("ENC0", (0.52, 0.22, 1.00), 8.2),   # Electric Violet / Ice White
        ("ENC1", (0.00, 0.88, 1.00), 7.8),   # Vivid Cyan
        ("ENC2", (1.00, 0.44, 0.00), 7.8),   # Warm Amber
        ("ENC3", (1.00, 0.04, 0.56), 7.8),   # Hot Magenta
    ]
    collar_mats = {
        enc_id: make_rgb_collar_material(f"RGB_Collar_{enc_id}", rgb, strength)
        for enc_id, rgb, strength in knob_rgb_specs
    }
    smd_led_mats = {
        enc_id: make_pbr_mat(f"SMD_LED_{enc_id}", rgb, emit_color=rgb, emit_strength=14.0)
        for enc_id, rgb, _ in knob_rgb_specs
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

    # Sanity-check exact 119.5 x 94.0 x 30.0 mm enclosure box bounds
    assert abs(box_o.dimensions.x - 119.5) < 0.2, f"Unexpected box X: {box_o.dimensions.x}"
    assert abs(box_o.dimensions.y - 94.0) < 0.2, f"Unexpected box Y: {box_o.dimensions.y}"
    assert abs(box_o.dimensions.z - 30.0) < 0.2, f"Unexpected box Z: {box_o.dimensions.z}"

    # 4) Build Layer Groups (for clean closed, exploded, cutaway & open-bottom views)
    grp_knobs_top = []
    grp_rgb_collars = []
    grp_box_and_walls = [box_o]
    grp_ui_and_lcd = []
    grp_chassis = [chassis_o, clamp_o]
    grp_main_pcb = []
    grp_battery = []
    grp_lid_bottom = [lid_o]

    # --- 4a. Encoders, Knobs, M7 Nuts & Real RGB Collar STLs ---
    for enc in layout["encoders"]:
        enc_id = enc["id"]
        cx, cy, _ = cad_to_bl(enc["x"], 0.0, enc["z"])
        is_main = (enc_id == "ENC0")

        # Real STL RGB collar placed at encoder center (X, Y, Z=0)
        stl_path = FAB3_DIR / ("rgb-collar-main.stl" if is_main else "rgb-collar-param.stl")
        collar = import_stl(stl_path, f"RGB_Collar_{enc_id}", y_up_to_z_up=True)
        collar.location = (cx, cy, 0.0)
        assign_mat(collar, collar_mats[enc_id])
        grp_rgb_collars.append(collar)

        # Machined Matte-Black Aluminum Knob ("The Void" Ø20 mm or "The Pantherkill" Ø14.9 mm)
        knob = make_machined_knob(f"Knob_{enc_id}", cx, cy, 3.4, enc["knob_od"], enc["knob_h"], is_main)
        assign_mat(knob, mats["knob_black"])
        # M7 washer + hex nut seated metal-to-metal inside halo bore
        m7_wash = make_cyl(f"M7_Washer_{enc_id}", cx, cy, 0.25, 6.0, 0.5)
        m7_nut = make_hex_nut(f"M7_Nut_{enc_id}", cx, cy, 1.5, 10.0, 2.0)
        shaft = make_cyl(f"Shaft_{enc_id}", cx, cy, 2.5, 3.0, 12.0)
        assign_mat(m7_wash, mats["nickel"])
        assign_mat(m7_nut, mats["nickel"])
        assign_mat(shaft, mats["nickel"])
        grp_knobs_top += [knob, m7_wash, m7_nut, shaft]

        # PEC11R Encoder body on Top UI PCB (Z = -10.4 .. -3.9)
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
    # Subtle localized emerald-cyan point glow right above the Bivar dome for real surface bounce
    act_light_data = bpy.data.lights.new("Activated_LED_Glow", "POINT")
    act_light_data.energy = 120.0
    act_light_data.color = (0.04, 1.0, 0.64)
    act_light_data.shadow_soft_size = 2.8
    act_light = link_obj(bpy.data.objects.new("Activated_LED_Glow", act_light_data))
    act_light.location = (ax, ay, 3.2)
    grp_chassis.append(act_light)

    # --- 4d. 2.4" ILI9341 Waveshare 18366 Color LCD ---
    lcd = layout["lcd"]
    lw = lcd["window_precoat_mm"]
    lp = lcd["pcb_mm"]
    lwx, lwy, _ = cad_to_bl(lw["cx"], 0.0, lw["cz"])
    lpx, lpy, _ = cad_to_bl(lp["cx"], 0.0, lp["cz"])

    # Dark glass bezel + LCD metallic frame behind W1 (Z = -5.4 .. -2.9)
    lcd_glass = make_box("LCD_Glass_Bezel", lwx, lwy, -4.15, 42.6, 59.8, 2.5, bevel=0.3)
    assign_mat(lcd_glass, mats["lcd_glass"])
    # Active glowing Stage UI surface just under outer bezel glass (Z = -2.84)
    # Active display size inset cleanly inside the 35.4 x 47.4 mm cutout (0.6 mm dark bezel reveal)
    ui_sx = lw["sx"] - 1.2
    ui_sy = lw["sz"] - 1.2
    lcd_screen = make_textured_quad("LCD_Stage_Screen", lwx - ui_sx / 2, lwx + ui_sx / 2, lwy - ui_sy / 2, lwy + ui_sy / 2, -2.82)
    assign_mat(lcd_screen, mats["lcd_ui"])
    # Waveshare 18366 blue carrier PCB (Z = -7.0 .. -5.4)
    lcd_pcb = make_box("LCD_Waveshare_PCB", lpx, lpy, -6.2, lp["sx"], lp["sz"], 1.6, bevel=0.2)
    assign_mat(lcd_pcb, mats["pcb_lcd"])
    # 8-pin PH2.0 header on -Z_cad (+Y_b) edge of Waveshare PCB
    lcd_hdr = make_box("LCD_PH2_Header", lpx, lpy + lp["sz"] / 2.0 - 4.5, -8.3, 18.0, 5.5, 3.2, bevel=0.2)
    assign_mat(lcd_hdr, mats["jst_white"])
    grp_ui_and_lcd += [lcd_glass, lcd_screen, lcd_pcb, lcd_hdr]

    # 4x M2.5 stainless screws on lcd-clamp
    for i, (mx_c, mz_c) in enumerate(lcd["mount_holes_xz"]):
        mx, my, _ = cad_to_bl(mx_c, 0.0, mz_c)
        scr = make_cyl(f"LCD_Clamp_Screw_{i}", mx, my, -9.8, 2.2, 1.4, bevel=0.2)
        assign_mat(scr, mats["brushed_steel"])
        grp_chassis.append(scr)

    # --- 4e. Top UI PCB (82 x 24 mm) + 16x SK6812-EC20 SMD LEDs + J_MAIN ---
    ui_spec = layout["pcbs"]["ui_board"]
    ui_pts = [(x_c, -z_c) for x_c, z_c in ui_spec["outer_polygon_xz"]]
    ui_pcb = make_extruded_polygon("Top_UI_PCB", ui_pts, ui_spec["y_bot_mm"], ui_spec["y_top_mm"])
    assign_mat(ui_pcb, mats["pcb_ui"])
    grp_ui_and_lcd.append(ui_pcb)

    # 16 glowing 2020 SMD LEDs on Top UI PCB
    for led in iface["ui_board"]["collar_rgb_leds"]:
        lx, ly, _ = cad_to_bl(led["cad_xz_mm"][0], 0.0, led["cad_xz_mm"][1])
        led_obj = make_box(f"LED_{led['ref_hint']}", lx, ly, ui_spec["y_top_mm"] + 0.35, 2.0, 2.0, 0.7)
        assign_mat(led_obj, smd_led_mats[led["encoder"]])
        grp_ui_and_lcd.append(led_obj)

    # J_MAIN downward header on B.Cu of UI PCB
    jmain = iface["ui_board"]["inter_board_connector"]["cad_xz_mm"]
    jmx, jmy, _ = cad_to_bl(jmain[0], 0.0, jmain[1])
    jmain_obj = make_box("UI_J_MAIN", jmx, jmy, ui_spec["y_bot_mm"] - 2.4, 5.0, 18.0, 4.8, bevel=0.2)
    assign_mat(jmain_obj, mats["jst_white"])
    grp_ui_and_lcd.append(jmain_obj)

    # --- 4f. 4-Layer Main PCB (81 x 82.5 mm w/ Battery Cutout) + Components ---
    mb = layout["pcbs"]["main_board"]
    mb_pts = [(x_c, -z_c) for x_c, z_c in mb["outer_polygon_xz"]]
    bc = mb["battery_cutout_xz"]
    # CAD z0..z1 -> Blender -z1..-z0
    hole_rect = (bc["x0"], bc["x1"], -bc["z1"], -bc["z0"])
    main_pcb = make_extruded_polygon("Main_PCB_4L", mb_pts, mb["y_bot_mm"], mb["y_top_mm"], hole_rect_xy=hole_rect)
    assign_mat(main_pcb, mats["pcb_main"])
    grp_main_pcb.append(main_pcb)

    mb_top = mb["y_top_mm"]  # -21.5
    # 5x ENIG gold mounting pads + M2.5 screws on Main PCB
    for mh in mb["mount_holes"]:
        hx, hy, _ = cad_to_bl(mh["x"], 0.0, mh["z"])
        pad = make_cyl(f"Main_Pad_{mh['id']}", hx, hy, mb_top + 0.06, 2.8, 0.14)
        scr = make_cyl(f"Main_Screw_{mh['id']}", hx, hy, mb["y_bot_mm"] - 0.8, 2.2, 1.6, bevel=0.2)
        assign_mat(pad, mats["gold"])
        assign_mat(scr, mats["brushed_steel"])
        grp_main_pcb += [pad, scr]

    # ESP32-A1S Shielded Audio DSP Module
    mcu = iface["main_board"]["locked_components"]["U_MCU_ESP32_A1S"]
    mcx, mcy, _ = cad_to_bl(mcu["cad_xz_mm"][0], 0.0, mcu["cad_xz_mm"][1])
    mcu_pcb = make_box("ESP32_A1S_Substrate", mcx, mcy, mb_top + 0.45, 19.0, 31.5, 0.9)
    mcu_can = make_box("ESP32_A1S_RF_Can", mcx, mcy - 2.2, mb_top + 1.95, 16.5, 22.0, 2.3, bevel=0.3)
    assign_mat(mcu_pcb, mats["pcb_ui"])
    assign_mat(mcu_can, mats["brushed_steel"])
    grp_main_pcb += [mcu_pcb, mcu_can]

    # USB-C Receptacle TYPE-C-31-M-12
    grp_main_pcb += make_usbc_receptacle(iface, mats)

    # Buck Inductor (TPS54302 power stage) + electrolytic caps + CH340C + TL072 op-amp
    ind = make_box("Buck_Inductor_L1", 46.5, -2.5, mb_top + 1.6, 5.2, 5.2, 3.2, bevel=0.3)
    assign_mat(ind, mats["ferrite"])
    ecap1 = make_cyl("Bulk_Cap_C1", 39.5, -27.0, mb_top + 2.8, 3.2, 5.6, bevel=0.3)
    ecap2 = make_cyl("Bulk_Cap_C2", 31.5, -33.0, mb_top + 2.6, 2.6, 5.2, bevel=0.3)
    assign_mat(ecap1, mats["brushed_steel"])
    assign_mat(ecap2, mats["brushed_steel"])
    ic_ch340 = make_box("IC_CH340C", 45.5, 18.0, mb_top + 0.85, 6.0, 10.0, 1.6, bevel=0.15)
    ic_opamp = make_box("IC_TL072_Analog", -21.5, -18.5, mb_top + 0.85, 5.0, 6.0, 1.5, bevel=0.15)
    ic_codec_reg = make_box("IC_LDO_Reg", 18.5, 34.5, mb_top + 0.85, 4.5, 5.0, 1.4, bevel=0.15)
    for ic in (ic_ch340, ic_opamp, ic_codec_reg):
        assign_mat(ic, mats["ic_black"])
    grp_main_pcb += [ind, ecap1, ecap2, ic_ch340, ic_opamp, ic_codec_reg]

    # WS2812B-B-V6 Activated LED SMD5050 on Main PCB toe bridge (-24.0, 0.0)
    led_act_smd = make_box("LED_ACT_WS2812B", ax, ay, mb_top + 0.78, 5.0, 5.0, 1.56, bevel=0.15)
    assign_mat(led_act_smd, mats["act_smd"])
    grp_main_pcb.append(led_act_smd)

    # White JST connectors on Main PCB
    for ref, dims in (
        ("J_UI",  (5.0, 18.0, 4.8)),
        ("J_LCD", (18.0, 5.0, 4.8)),
        ("J_PWR", (5.8, 12.5, 5.2)),
        ("J_IN",  (10.0, 5.8, 5.2)),
        ("J_OUT", (7.5, 5.8, 5.2)),
        ("J_SW",  (5.0, 6.5, 4.6)),
    ):
        jc = iface["main_board"]["locked_components"][ref]["cad_xz_mm"]
        jx, jy, _ = cad_to_bl(jc[0], 0.0, jc[1])
        jo = make_box(f"Main_{ref}", jx, jy, mb_top + dims[2] / 2.0, dims[0], dims[1], dims[2], bevel=0.2)
        assign_mat(jo, mats["jst_white"])
        grp_main_pcb.append(jo)

    # --- 4g. 9V Battery + Snap Clip ---
    grp_battery += make_battery_9v(layout, bat_tex, mats)

    # --- 4h. Side-Wall Jacks (Output Left +Y, Input Right -Y, 9V DC Back +X) ---
    j_out = layout["jacks"]["output"]
    ox, oy, oz = cad_to_bl(j_out["x"], j_out["y"], j_out["z"])
    grp_box_and_walls += make_audio_jack("Jack_OUT", ox, oy, oz, +1.0, mats)

    j_in = layout["jacks"]["input"]
    ix, iy, iz = cad_to_bl(j_in["x"], j_in["y"], j_in["z"])
    grp_box_and_walls += make_audio_jack("Jack_IN", ix, iy, iz, -1.0, mats)

    grp_box_and_walls += make_dc_jack(layout, mats)

    # --- 4i. Bottom Lid Hardware: 4x 3M SJ-5012 Rubber Feet + 4x 6-32 Black Screws ---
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
    rig_main = make_group_empty("Rig_06_MainPCB", grp_main_pcb)
    rig_battery = make_group_empty("Rig_07_Battery9V", grp_battery)
    rig_lid = make_group_empty("Rig_08_BottomLid", grp_lid_bottom)

    all_rigs = [rig_knobs, rig_collars, rig_box, rig_ui, rig_chassis, rig_main, rig_battery, rig_lid]
    all_groups = [
        grp_knobs_top,
        grp_rgb_collars,
        grp_box_and_walls,
        grp_ui_and_lcd,
        grp_chassis,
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

    # 6) Define the 8 Studio Cycles Shots
    def configure_shot(shot_name: str) -> tuple[tuple[float, float, float], tuple[float, float, float], float]:
        reset_assembly()

        if shot_name == "01-hero-closed":
            # Classic 3/4 hero angle from player's toe-right showing full matte-black shell,
            # glowing Violet/Cyan/Amber/Magenta RGB collars, Emerald Activated LED, 2.4" LCD, & Lehle stomp!
            return ((-205, -118, 150), (0, 2, -10), 50.0)

        if shot_name == "02-exploded-assembly":
            # Full vertical exploded stack: every layer cleanly separated & 100% in frame
            rig_knobs.location.z   = +92.0
            rig_collars.location.z = +64.0
            rig_box.location.z     = +34.0
            rig_ui.location.z      = -12.0
            rig_chassis.location.z = -42.0
            rig_main.location.z    = -74.0
            rig_battery.location.z = -100.0
            rig_lid.location.z     = -128.0
            floor_dark.hide_render = True
            bg.inputs["Color"].default_value = (0.025, 0.030, 0.042, 1.0)
            bg.inputs["Strength"].default_value = 0.50
            lights["Under_Fill"].data.energy = 105000
            return ((-425, -295, 130), (6, 0, -24), 36.0)

        if shot_name == "03-bottom-open-battery":
            # Flip entire pedal upside-down (180 deg around X) & rest blank 4-screw bottom lid beside it
            for r in all_rigs:
                r.rotation_euler = (math.pi, 0.0, 0.0)
                r.location.z = -18.0
            # Blank 4-screw bottom lid lifted & angled beside pedal showing zero lid wires
            rig_lid.location = (-8.0, -104.0, -18.0)
            rig_lid.rotation_euler = (math.radians(158.0), math.radians(-6.0), math.radians(12.0))
            floor_dark.hide_render = True
            bg.inputs["Color"].default_value = (0.026, 0.031, 0.042, 1.0)
            bg.inputs["Strength"].default_value = 0.52
            lights["Key_Warm"].data.energy = 160000
            lights["Overhead"].data.energy = 90000
            return ((-215, -172, 222), (-2, -34, -8), 44.0)

        if shot_name == "04-knobs-rgb-closeup":
            # Dramatic macro close-up capturing ALL FOUR knobs (MAIN Ø20 + P1/P2/P3 Ø14.9) & glowing 360° halos
            scene.view_settings.exposure = 0.08
            return ((-66, -70, 74), (38, -2, 5), 54.0)

        if shot_name == "05-stomp-led-screen":
            # Close-up of machined Lehle footswitch, blinding Emerald/Cyan Activated LED & 2.4" LCD UI
            return ((-118, -52, 76), (-14, 0, 1), 60.0)

        if shot_name == "06-back-usbc-dc":
            # Rear heel wall (+X) 3/4 view showing silver USB-C shell in CNC oval + isolated 9V DC jack
            lights["Rim_Back"].data.energy = 160000
            lights["Fill_Cool"].data.energy = 120000
            return ((168, 52, 34), (56, -2, -16), 62.0)

        if shot_name == "07-bracket-3d-parts":
            # Dedicated high-contrast showcase of 3D-printed brackets ALONE:
            # PA12-HP chassis.stl + lifted lcd-clamp.stl + full clear/frosted SLA rgb-optics-plate.stl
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

            chassis_o.location = (-16.0, 32.0, 0.0)
            clamp_o.location = (-16.0, 32.0, 18.0)
            optics_plate_o.location = (-34.0, -64.0, -31.0)

            floor_dark.hide_render = True
            floor_light.hide_render = False
            floor_light.hide_viewport = False
            bg.inputs["Color"].default_value = (0.48, 0.51, 0.56, 1.0)
            bg.inputs["Strength"].default_value = 0.72
            scene.view_settings.exposure = 0.25
            lights["Key_Warm"].data.energy = 165000
            lights["Fill_Cool"].data.energy = 90000
            lights["Overhead"].data.energy = 75000
            return ((-205, -182, 178), (2, -12, -16), 44.0)

        if shot_name == "08-inside-cutaway":
            # Top-down / isometric interior view with Tayda 1590BB shell hidden so full internal stack shines!
            box_o.hide_render = True
            box_o.hide_viewport = True
            # Also hide external knobs so interior encoders + 16 glowing LEDs + LCD + PA12 chassis + Main PCB + ESP32 + battery are 100% clear!
            set_group_visible(grp_knobs_top, False)
            lights["Overhead"].data.energy = 95000
            lights["Key_Warm"].data.energy = 145000
            return ((-132, -108, 152), (8, 0, -14), 50.0)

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
    ]
    shots = [s for s in all_shots if not args.only or s in args.only]

    for shot in shots:
        cam_loc, cam_tgt, lens = configure_shot(shot)
        cam_data.lens = lens
        aim_at(cam, cam_loc, cam_tgt)
        out_path = RENDERS_DIR / f"{shot}.png"
        scene.render.filepath = str(out_path)
        bpy.ops.render.render(write_still=True)
        size_kb = out_path.stat().st_size / 1024.0
        print(f"Rendered {out_path.name:28s} ({size_kb:7.1f} KB)")

    # Clean up temporary unpacked texture directory (textures are already packed into .blend!)
    if TEX_DIR.exists():
        shutil.rmtree(TEX_DIR, ignore_errors=True)
    print("All requested Blender Cycles renders complete!")


if __name__ == "__main__":
    main()
