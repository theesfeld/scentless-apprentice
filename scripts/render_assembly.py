#!/usr/bin/env python3
"""Boolean chassis, drilled shell, and Cycles stills of the 1590BB pedal.

Blender frame, millimetres: X = CAD X, Y = CAD Z, Z = CAD Y (up).
The Hammond GLB is the shell. Hole centers are holes.csv.
Chassis posts are 3 mm. This file replaces the concatenated trimesh STL.
Knob-body depth and the DC stack in the picture are the keep-outs, not a
measured sample of the part in hand.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path("/home/tj/Projects/pedalpower/MT2_ESP32_Pedal/1590BB")
GLB = Path("/tmp/1590bb/1590BB.glb")
FAB3 = ROOT / "FAB" / "3D"
RENDERS = ROOT / "FAB" / "RENDERS"
STL_ONLY = "--stl-only" in sys.argv

# CAD Y of the plate and the board.
FLOOR_TOP = -27.5
PLATE_H = 2.2
PLATE_TOP = FLOOR_TOP + PLATE_H  # -25.3
POST_H = 3.0
BOARD_BOT = PLATE_TOP + POST_H  # -22.3
BOARD_T = 1.6
GLASS_T = 2.30
LID_BOT = 2.0
CLAMP_Y0 = LID_BOT - 0.4 - GLASS_T - 2.2  # -2.9


def clean_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 0.001  # 1 blender unit = 1 mm
    scene.unit_settings.length_unit = "MILLIMETERS"


def link(obj):
    bpy.context.scene.collection.objects.link(obj)
    return obj


def mesh_obj(name, mesh):
    obj = bpy.data.objects.new(name, mesh)
    return link(obj)


def apply_xform(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)


def primitive(kind, name, loc, scale, rot=(0, 0, 0)):
    if kind == "cube":
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    else:
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=48, radius=1, depth=1, location=loc, rotation=rot
        )
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    apply_xform(obj)
    return obj


def box(name, x0, x1, y0, y1, z0, z1):
    # CAD box to a Blender cube. y here is CAD Z, z is CAD Y.
    cx, cy, cz = (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2
    return primitive(
        "cube", name, (cx, cy, cz), (abs(x1 - x0), abs(y1 - y0), abs(z1 - z0))
    )


def cyl(name, radius, depth, loc, axis="Z"):
    rot = {"Z": (0, 0, 0), "Y": (math.pi / 2, 0, 0), "X": (0, math.pi / 2, 0)}[axis]
    return primitive("cyl", name, loc, (radius, radius, depth), rot)


def boolean(host, tool, operation):
    mod = host.modifiers.new(name="BOOL", type="BOOLEAN")
    mod.operation = operation
    mod.object = tool
    mod.solver = "EXACT"
    bpy.context.view_layer.objects.active = host
    host.select_set(True)
    try:
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except Exception as exc:
        print("boolean failed", host.name, operation, exc)
        host.modifiers.remove(mod)
    bpy.data.objects.remove(tool, do_unlink=True)
    host.select_set(False)
    return host


def material(name, color, metallic=0.0, rough=0.45, emit=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = rough
    # Blender 4/5 renamed the emission socket. Either name is accepted.
    for key, val in (("Emission Color", (*color, 1)), ("Emission", (*color, 1))):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = val
            break
    if "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Strength"].default_value = emit
    return mat


def assign(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def import_shell():
    bpy.ops.import_scene.gltf(filepath=str(GLB))
    # Scene unit is 1 mm. glTF is in metres, and Blender converts on import,
    # so the shell is already in millimetres. Do not scale it again.
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    box_o = lid_o = None
    screws = []
    for obj in meshes:
        name = obj.name.upper()
        if "BOX" in name:
            box_o = obj
        elif "LID" in name:
            lid_o = obj
        elif "SCREW" in name or "SC530" in name:
            screws.append(obj)
        world = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        xs = [v.x for v in world]
        ys = [v.y for v in world]
        zs = [v.z for v in world]
        print(
            f"mesh {obj.name} n={len(obj.data.vertices)} "
            f"X {min(xs):.1f}..{max(xs):.1f} "
            f"Y {min(ys):.1f}..{max(ys):.1f} "
            f"Z {min(zs):.1f}..{max(zs):.1f}"
        )
    if box_o is None or lid_o is None:
        raise RuntimeError("Hammond box or lid mesh was not in the GLB")
    return box_o, lid_o, screws


def drill(box_o, lid_o):
    # Lid holes. Axis is Blender Z. Cutter is longer than the plate plus the skirt.
    lid_holes = [
        ("stomp", 6.25, (-42.0, 0.0, 1.0)),
        ("led", 3.175, (-8.0, -37.5, 1.0)),
    ]
    for z in (-30.0, -10.0, 10.0, 30.0):
        lid_holes.append((f"knob{z}", 3.6, (38.0, z, 1.0)))
    for name, radius, loc in lid_holes:
        boolean(lid_o, cyl(name, radius, 14.0, loc, "Z"), "DIFFERENCE")
    # Window 35 x 47, long side along CAD Z (Blender Y). Corners are R1.5 on the DXF.
    boolean(lid_o, box("window", 6 - 17.5, 6 + 17.5, -23.5, 23.5, -4, 8), "DIFFERENCE")
    # Output wall, axis Blender Y. Jack and the spare toggle.
    boolean(box_o, cyl("jack-out", 4.75, 20.0, (-38.0, -47.0, -15.0), "Y"), "DIFFERENCE")
    boolean(box_o, cyl("toggle", 3.0, 20.0, (0.0, -47.0, -16.0), "Y"), "DIFFERENCE")
    # Input wall.
    boolean(box_o, cyl("jack-in", 4.75, 20.0, (-38.0, 47.0, -15.0), "Y"), "DIFFERENCE")
    # Back wall. The cutter is long because the drafted face sits inboard of X=59.75.
    boolean(box_o, cyl("dc", 6.35, 24.0, (59.75, 33.0, -16.0), "X"), "DIFFERENCE")
    # A ray through a real hole misses the plate. A miss here means the cutter did not open it.
    for name, origin, direction in (
        ("stomp", (-42.0, 0.0, 12.0), (0, 0, -1)),
        ("window", (6.0, 0.0, 12.0), (0, 0, -1)),
        ("jack-out", (-38.0, -60.0, -15.0), (0, 1, 0)),
        ("dc", (70.0, 33.0, -16.0), (-1, 0, 0)),
    ):
        host = lid_o if name in ("stomp", "window") else box_o
        hit, loc, _n, _i = host.ray_cast(origin, direction)
        print(f"hole {name} hit {hit} at {tuple(round(v, 1) for v in loc) if hit else '-'}")


def build_chassis():
    plate = box("plate", -54, 54, -41, 41, FLOOR_TOP, PLATE_TOP)
    for sx, sz in ((54.75, 42.0), (54.75, -42.0), (-54.75, 42.0), (-54.75, -42.0)):
        boolean(plate, cyl(f"boss{sx}{sz}", 8.0, 6.0, (sx, sz, -26.4), "Z"), "DIFFERENCE")
    boolean(plate, box("dc-notch", 46, 54, 23, 41, FLOOR_TOP - 1, PLATE_TOP + 1), "DIFFERENCE")
    cradle = box("cradle-out", -23.7, 27.2, -14.5, 14.5, PLATE_TOP, PLATE_TOP + 8.0)
    boolean(
        cradle,
        box("cradle-in", -21.5, 25.0, -12.3, 12.3, PLATE_TOP - 1, PLATE_TOP + 9),
        "DIFFERENCE",
    )
    boolean(plate, cradle, "UNION")
    towers = ((-20.0, -37.2), (-20.0, 36.0), (22.0, -37.2), (22.0, 36.0))
    for i, (x, z) in enumerate(towers):
        col = cyl(f"tower{i}", 3.6, 22.4, (x, z, PLATE_TOP + 11.2), "Z")
        boolean(col, cyl(f"tower-hole{i}", 1.3, 24.0, (x, z, PLATE_TOP + 11.2), "Z"), "DIFFERENCE")
        boolean(plate, col, "UNION")
    posts = ((47.2, -16.8), (39.4, 36.8), (42.8, 12.0), (36.5, 29.5))
    for i, (x, z) in enumerate(posts):
        col = cyl(f"post{i}", 3.2, POST_H, (x, z, PLATE_TOP + POST_H / 2), "Z")
        boolean(col, cyl(f"post-hole{i}", 1.6, POST_H + 1, (x, z, PLATE_TOP + POST_H / 2), "Z"), "DIFFERENCE")
        boolean(plate, col, "UNION")
    plate.name = "chassis"
    return plate


def build_clamp():
    ring = box("clamp-out", 6 - 24.36, 6 + 24.36, -33.13, 33.13, CLAMP_Y0, CLAMP_Y0 + 2.2)
    boolean(ring, box("clamp-in", 6 - 17.5, 6 + 17.5, -23.5, 23.5, CLAMP_Y0 - 1, CLAMP_Y0 + 3.2), "DIFFERENCE")
    for i, (x, z) in enumerate(((-20.0, -37.2), (-20.0, 36.0), (22.0, -37.2), (22.0, 36.0))):
        disk = cyl(f"arm{i}", 5.0, 2.2, (x, z, CLAMP_Y0 + 1.1), "Z")
        boolean(ring, disk, "UNION")
    ring.name = "lcd-clamp"
    return ring


def board_mesh():
    # KiCad polygon (kx, ky). pedal X = ky+6, pedal Z = kx-32.
    poly = [
        (0, 0), (16, 0), (16, 22), (49, 22), (49, 0), (72, 0),
        (72, 11), (63, 11), (63, 22), (72, 22), (72, 42),
        (55, 42), (55, 46), (0, 46),
    ]
    pts = [(ky + 6.0, kx - 32.0) for kx, ky in poly]
    from mathutils.geometry import tessellate_polygon

    faces = tessellate_polygon([pts])
    mesh = bpy.data.meshes.new("pcb")
    verts = [(x, z, BOARD_BOT) for x, z in pts]
    mesh.from_pydata(verts, [], [tuple(f) for f in faces])
    obj = mesh_obj("pcb", mesh)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 0, BOARD_T)})
    bpy.ops.object.mode_set(mode="OBJECT")
    obj.select_set(False)
    return obj


def export_stl(obj, path):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    path.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(bpy.ops.wm, "stl_export"):
        bpy.ops.wm.stl_export(
            filepath=str(path),
            export_selected_objects=True,
            global_scale=1.0,
            ascii_format=False,
        )
    else:
        bpy.ops.export_mesh.stl(filepath=str(path), use_selection=True, global_scale=1.0)
    print("stl", path, "verts", len(obj.data.vertices))


def hardware(mats):
    parts = []
    # Pots. Body depth below the lid is the 14 mm keep-out, drawn shorter so the
    # picture does not claim a measured E415K stack. Shaft and knob are to scale
    # on the diameter we do have: shaft 6 mm, body 17 mm, knob about 16 mm.
    for i, z in enumerate((-30.0, -10.0, 10.0, 30.0), 1):
        body = cyl(f"pot{i}", 8.5, 8.0, (38.0, z, LID_BOT - 4.0), "Z")
        shaft = cyl(f"shaft{i}", 3.0, 12.0, (38.0, z, LID_BOT + 4.0), "Z")
        knob = cyl(f"knob{i}", 8.0, 12.0, (38.0, z, LID_BOT + 12.0), "Z")
        assign(body, mats["black"])
        assign(shaft, mats["nickel"])
        assign(knob, mats["black"])
        parts += [body, shaft, knob]
    cap = cyl("lehle-cap", 7.75, 6.0, (-42.0, 0.0, LID_BOT + 5.0), "Z")
    thread = cyl("lehle-thread", 6.0, 8.0, (-42.0, 0.0, LID_BOT - 1.0), "Z")
    assign(cap, mats["aluminum"])
    assign(thread, mats["nickel"])
    parts += [cap, thread]
    led = cyl("led", 2.5, 8.0, (-8.0, -37.5, LID_BOT + 5.0), "Z")
    assign(led, mats["led"])
    parts.append(led)
    glass = box("glass", 6 - 21.36, 6 + 21.36, -30.13, 30.13, -0.7, -0.7 + GLASS_T)
    ui = box("ui", 6 - 16.0, 6 + 16.0, -22.0, 22.0, 1.55, 1.75)
    assign(glass, mats["glass"])
    assign(ui, mats["ui"])
    parts += [glass, ui]
    # Jacks. Body r=9.6, 18.8 mm in from the inner face. Nickel.
    for name, y in (("out", -44.75), ("in", 44.75)):
        jack = cyl(name + "-body", 9.6, 18.8, (-38.0, y + (9.4 if name == "out" else -9.4), -15.0), "Y")
        bush = cyl(name + "-bush", 5.5, 8.0, (-38.0, -47 if name == "out" else 47, -15.0), "Y")
        assign(jack, mats["nickel"])
        assign(bush, mats["nickel"])
        parts += [jack, bush]
    dc = cyl("dc-body", 7.0, 14.0, (54.0, 33.0, -16.0), "X")
    assign(dc, mats["black"])
    parts.append(dc)
    bat = box("battery", -22.5, 26.0, -13.3, 13.3, PLATE_TOP, PLATE_TOP + 17.5)
    assign(bat, mats["black"])
    parts.append(bat)
    for sx, sz in ((44.75, 32.0), (44.75, -32.0), (-44.75, 32.0), (-44.75, -32.0)):
        foot = cyl(f"foot{sx}{sz}", 6.35, 3.5, (sx, sz, -30.0 - 1.75), "Z")
        assign(foot, mats["black"])
        parts.append(foot)
    return parts


def parent_to(children, rig):
    for obj in children:
        obj.parent = rig
        obj.matrix_parent_inverse = rig.matrix_world.inverted()


def look(cam, loc, target):
    cam.location = loc
    direction = Vector(target) - Vector(loc)
    cam.rotation_euler = direction.to_track_quat("-Z", "Z").to_euler()


def render_views(lid_rig, lid_objs):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 48
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.image_settings.file_format = "PNG"
    world = bpy.data.worlds.new("studio")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.02, 0.02, 0.025, 1)
    bg.inputs["Strength"].default_value = 0.4
    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens = 50
    cam_data.clip_end = 2000
    cam = bpy.data.objects.new("cam", cam_data)
    link(cam)
    scene.camera = cam
    key = bpy.data.lights.new("key", "AREA")
    key.energy = 4000
    key.size = 80
    key_o = bpy.data.objects.new("key", key)
    key_o.location = (-40, -80, 90)
    link(key_o)
    fill = bpy.data.lights.new("fill", "AREA")
    fill.energy = 1500
    fill.size = 60
    fill_o = bpy.data.objects.new("fill", fill)
    fill_o.location = (80, 40, 40)
    link(fill_o)
    rim = bpy.data.lights.new("rim", "AREA")
    rim.energy = 2000
    rim.size = 40
    rim_o = bpy.data.objects.new("rim", rim)
    rim_o.location = (20, 90, 50)
    link(rim_o)

    views = [
        ("closed-toe", (-150, 80, 70), (0, 0, -8), False, 0),
        ("lid-off", (-130, 70, 80), (0, 0, -15), True, 0),
        ("exploded", (-150, 90, 90), (0, 5, 0), False, 40),
        ("stomp", (-90, 25, 40), (-42, 0, 8), False, 0),
        ("knobs", (110, 15, 45), (38, 0, 10), False, 0),
        ("screen", (6, -90, 55), (6, 0, 2), False, 0),
        ("inside", (0, -20, 120), (10, 0, -18), True, 0),
    ]
    RENDERS.mkdir(parents=True, exist_ok=True)
    for name, loc, target, hide_lid, lift in views:
        lid_rig.location.z = lift
        for obj in lid_objs:
            obj.hide_render = hide_lid
        look(cam, loc, target)
        scene.render.filepath = str(RENDERS / f"{name}.png")
        bpy.ops.render.render(write_still=True)
        print("render", name)
    lid_rig.location.z = 0
    for obj in lid_objs:
        obj.hide_render = False


def main():
    clean_scene()
    box_o, lid_o, screws = import_shell()
    drill(box_o, lid_o)
    chassis = build_chassis()
    clamp = build_clamp()
    pcb = board_mesh()
    mats = {
        "shell": material("shell", (0.012, 0.012, 0.014), metallic=0.85, rough=0.28),
        "black": material("black", (0.01, 0.01, 0.012), metallic=0.05, rough=0.55),
        "aluminum": material("aluminum", (0.72, 0.73, 0.75), metallic=1.0, rough=0.25),
        "nickel": material("nickel", (0.66, 0.67, 0.64), metallic=1.0, rough=0.3),
        "pcb": material("pcb", (0.02, 0.18, 0.07), metallic=0.1, rough=0.45),
        "plastic": material("plastic", (0.02, 0.02, 0.02), rough=0.5),
        "glass": material("glass", (0.01, 0.02, 0.03), metallic=0.0, rough=0.05),
        "ui": material("ui", (0.1, 0.55, 0.35), emit=4.0),
        "led": material("led", (0.8, 0.02, 0.01), emit=8.0),
        "screw": material("screw", (0.6, 0.6, 0.58), metallic=1.0, rough=0.35),
    }
    assign(box_o, mats["shell"])
    assign(lid_o, mats["shell"])
    assign(chassis, mats["plastic"])
    assign(clamp, mats["plastic"])
    assign(pcb, mats["pcb"])
    for s in screws:
        assign(s, mats["screw"])
    parts = hardware(mats)
    rig = bpy.data.objects.new("lid-rig", None)
    link(rig)
    lid_objs = [lid_o, clamp, *screws]
    # Knobs, Lehle, LED, glass and the UI ride on the lid. Jacks stay in the box.
    for obj in parts:
        if obj.name.startswith(("pot", "shaft", "knob", "lehle", "led", "glass", "ui")):
            lid_objs.append(obj)
    parent_to(lid_objs, rig)
    export_stl(chassis, FAB3 / "chassis.stl")
    export_stl(clamp, FAB3 / "lcd-clamp.stl")
    blend = RENDERS / "scentless-apprentice.blend"
    blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    print("blend", blend)
    if not STL_ONLY:
        render_views(rig, lid_objs)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend))


if __name__ == "__main__":
    main()
