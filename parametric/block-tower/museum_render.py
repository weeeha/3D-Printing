"""Museum-style render of the collapsed pile (Blender Cycles).

    blender -b -P museum_render.py -- collapsed out.png [samples] [width] [height]

Loads every resting block from the collapse folder, puts the pile on a white
plinth in a quiet grey gallery with a warm overhead spot, and renders it.
"""
import glob
import math
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
src = argv[0] if argv else "collapsed"
out = argv[1] if len(argv) > 1 else "museum.png"
samples = int(argv[2]) if len(argv) > 2 else 128
W = int(argv[3]) if len(argv) > 3 else 1600
H = int(argv[4]) if len(argv) > 4 else 1100

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.scale_length = 0.001  # work in mm


def mat(name, rgb, rough=0.6, spec=0.3):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    if "Specular IOR Level" in b.inputs:
        b.inputs["Specular IOR Level"].default_value = spec
    return m


grey_pla = mat("pla", (0.42, 0.42, 0.41), rough=0.48, spec=0.35)
plinth_m = mat("plinth", (0.85, 0.85, 0.83), rough=0.75)
wall_m = mat("wall", (0.62, 0.61, 0.59), rough=0.9)
floor_m = mat("floor", (0.22, 0.21, 0.20), rough=0.3, spec=0.5)
plaque_m = mat("plaque", (0.92, 0.91, 0.88), rough=0.6)
ink_m = mat("ink", (0.03, 0.03, 0.03), rough=0.7)

# pile
files = sorted(f for f in glob.glob(os.path.join(src, "[0-9][0-9]_*.stl")))
objs = []
for f in files:
    if hasattr(bpy.ops.wm, "stl_import"):
        bpy.ops.wm.stl_import(filepath=f)
    else:
        bpy.ops.import_mesh.stl(filepath=f)
    o = bpy.context.selected_objects[0]
    if o.dimensions.length < 1.0:  # importer converted mm to metres
        o.scale = (1000, 1000, 1000)
        bpy.context.view_layer.update()
    o.data.materials.clear()
    o.data.materials.append(grey_pla)
    for p in o.data.polygons:
        p.use_smooth = True
    mod = o.modifiers.new("ws", "WEIGHTED_NORMAL")
    o.data.use_auto_smooth = True if hasattr(o.data, "use_auto_smooth") else None
    objs.append(o)

lo = Vector((min(min((o.matrix_world @ Vector(c)).x for c in o.bound_box) for o in objs),
             min(min((o.matrix_world @ Vector(c)).y for c in o.bound_box) for o in objs), 0))
hi = Vector((max(max((o.matrix_world @ Vector(c)).x for c in o.bound_box) for o in objs),
             max(max((o.matrix_world @ Vector(c)).y for c in o.bound_box) for o in objs),
             max(max((o.matrix_world @ Vector(c)).z for c in o.bound_box) for o in objs)))
centre = (lo + hi) / 2
size = hi - lo
print("pile size mm", tuple(round(v) for v in size))

PLINTH_H = 900.0
pw, pd = size.x + 140, size.y + 140
for o in objs:  # pile sits on the plinth, centred
    o.location += Vector((-centre.x, -centre.y, PLINTH_H))


def box(name, dims, loc, m):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(m)
    bev = o.modifiers.new("bev", "BEVEL")
    bev.width = 2.0
    bev.segments = 3
    return o


box("plinth", (pw, pd, PLINTH_H), (0, 0, PLINTH_H / 2), plinth_m)
box("floor", (8000, 8000, 10), (0, 0, -5), floor_m)
box("wall", (8000, 20, 5000), (0, pd / 2 + 900, 2500), wall_m)

# small label on the plinth front, museum style
box("label", (170, 3, 70), (pw / 2 - 125, -pd / 2 - 1.5, PLINTH_H - 110), plaque_m)
bpy.ops.object.text_add(location=(pw / 2 - 200, -pd / 2 - 3.4, PLINTH_H - 95), rotation=(math.radians(90), 0, 0))
t = bpy.context.object
t.data.body = "Dependency\nafter the post was removed\nPLA, 60 parts, 2026"
t.data.size = 11
t.data.space_line = 1.25
t.data.extrude = 0.15
t.data.materials.append(ink_m)

# lights: warm gallery spot from above-front, soft fill, faint rim
def light(kind, loc, energy, color=(1, 1, 1), size=None, aim=None, spot=None):
    d = bpy.data.lights.new(kind + "L", kind)
    d.energy = energy
    d.color = color
    if size is not None:
        if kind == "AREA":
            d.size = size
        else:
            d.shadow_soft_size = size
    if spot is not None:
        d.spot_size = math.radians(spot)
        d.spot_blend = 0.35
    o = bpy.data.objects.new(kind, d)
    o.location = loc
    sc.collection.objects.link(o)
    if aim is not None:
        direction = Vector(aim) - Vector(loc)
        o.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return o


target = (0, 0, PLINTH_H + size.z * 0.4)
light("SPOT", (-500, -900, 2900), 5.5e7, (1.0, 0.93, 0.82), size=60, aim=target, spot=34)
light("AREA", (1400, -1600, 1500), 5.0e6, (0.85, 0.9, 1.0), size=1200, aim=target)
light("SPOT", (300, 1400, 2400), 6e6, (1.0, 0.95, 0.9), size=80, aim=target, spot=40)

world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.02, 0.02, 0.022, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0
sc.world = world

# camera: three-quarter view, eye a little above the plinth top
cam_d = bpy.data.cameras.new("cam")
cam_d.lens = 50
cam_d.clip_end = 30000
cam_d.dof.use_dof = True
cam_d.dof.aperture_fstop = 5.6
cam = bpy.data.objects.new("cam", cam_d)
sc.collection.objects.link(cam)
cam.location = (-470, -790, 1140)
aim = Vector((30, 20, PLINTH_H - 45))
cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
cam_d.dof.focus_distance = (Vector((0, 0, PLINTH_H + 30)) - cam.location).length
sc.camera = cam

sc.render.engine = "CYCLES"
sc.cycles.samples = samples
# Ubuntu's Blender has no OpenImageDenoise: use more samples instead
sc.cycles.use_denoising = False
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.01
sc.cycles.filter_width = 1.8
sc.cycles.max_bounces = 6
sc.render.resolution_x = W
sc.render.resolution_y = H
sc.render.film_transparent = False
sc.view_settings.view_transform = "AgX" if "AgX" in [v.identifier for v in
    type(sc.view_settings).bl_rna.properties["view_transform"].enum_items] else "Filmic"
sc.view_settings.look = "None"
sc.render.filepath = os.path.abspath(out)
bpy.ops.render.render(write_still=True)
print("wrote", out)
