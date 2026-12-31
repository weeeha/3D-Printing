"""Life-size installation render: the collapsed pile as real concrete blocks
lying on a gallery floor (Blender Cycles). Render only: the printed parts stay
plain grey.

    blender -b -P installation_render.py -- collapsed out.png [samples] [w] [h] [scale]

scale = real size / model size (default 20, so the biggest block is ~2.2 m long).
"""
import glob
import math
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
src = argv[0] if argv else "collapsed"
out = argv[1] if len(argv) > 1 else "installation.png"
samples = int(argv[2]) if len(argv) > 2 else 192
W = int(argv[3]) if len(argv) > 3 else 1600
H = int(argv[4]) if len(argv) > 4 else 1000
S = float(argv[5]) if len(argv) > 5 else 20.0

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene  # metres


def principled(name, rgb, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    return m, b


def concrete():
    """Cast concrete: mottled grey, faint formwork streaks, fine grit and
    small air holes as bump only."""
    m, b = principled("concrete", (0.5, 0.5, 0.48), 0.88)
    nt = m.node_tree
    N = nt.nodes.new
    L = nt.links.new
    tc0 = N("ShaderNodeTexCoord")
    # object space is the imported mesh's; scaled by the object's own scale
    # (set after import) so texture sizes are real-world metres
    tc = N("ShaderNodeVectorMath"); tc.operation = "SCALE"; tc.name = "to_metres"
    L(tc0.outputs["Object"], tc.inputs[0])
    mott = N("ShaderNodeTexNoise"); mott.inputs["Scale"].default_value = 2.2
    mott.inputs["Detail"].default_value = 6; mott.inputs["Roughness"].default_value = 0.6
    L(tc.outputs["Vector"], mott.inputs["Vector"])
    ramp = N("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.17, 0.17, 0.16, 1)
    ramp.color_ramp.elements[1].color = (0.42, 0.41, 0.39, 1)
    L(mott.outputs["Fac"], ramp.inputs["Fac"])
    L(ramp.outputs["Color"], b.inputs["Base Color"])
    grit = N("ShaderNodeTexNoise"); grit.inputs["Scale"].default_value = 180
    grit.inputs["Detail"].default_value = 3
    L(tc.outputs["Vector"], grit.inputs["Vector"])
    pits = N("ShaderNodeTexVoronoi"); pits.inputs["Scale"].default_value = 30
    pits.feature = "F1"
    L(tc.outputs["Vector"], pits.inputs["Vector"])
    pr = N("ShaderNodeMapRange")
    pr.inputs["From Min"].default_value = 0.0; pr.inputs["From Max"].default_value = 0.12
    pr.inputs["To Min"].default_value = -1.0; pr.inputs["To Max"].default_value = 0.0
    pr.clamp = True
    L(pits.outputs["Distance"], pr.inputs["Value"])
    add = N("ShaderNodeMath"); add.operation = "ADD"
    L(grit.outputs["Fac"], add.inputs[0]); L(pr.outputs["Result"], add.inputs[1])
    bump = N("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    bump.inputs["Distance"].default_value = 0.003; bump.name = "bump"
    L(add.outputs["Value"], bump.inputs["Height"])
    L(bump.outputs["Normal"], b.inputs["Normal"])
    return m


conc = concrete()
floor_m, fb = principled("floor", (0.24, 0.235, 0.225), 0.22)
wall_m, _ = principled("wall", (0.86, 0.86, 0.84), 0.9)
wood_m, _ = principled("bench", (0.32, 0.2, 0.12), 0.5)
plaque_m, _ = principled("plaque", (0.95, 0.95, 0.93), 0.6)
ink_m, _ = principled("ink", (0.03, 0.03, 0.03), 0.7)

objs = []
for f in sorted(glob.glob(os.path.join(src, "[0-9][0-9]_*.stl"))):
    if hasattr(bpy.ops.wm, "stl_import"):
        bpy.ops.wm.stl_import(filepath=f)
    else:
        bpy.ops.import_mesh.stl(filepath=f)
    o = bpy.context.selected_objects[0]
    k = S if o.dimensions.length < 1.0 else S * 0.001  # importer may give metres or mm
    o.scale = (k, k, k)
    o.data.materials.clear()
    o.data.materials.append(conc)
    for p in o.data.polygons:
        p.use_smooth = True
    if hasattr(o.data, "use_auto_smooth"):
        o.data.use_auto_smooth = True
        o.data.auto_smooth_angle = math.radians(35)
    objs.append(o)
bpy.context.view_layer.update()
conc.node_tree.nodes["to_metres"].inputs["Scale"].default_value = k
conc.node_tree.nodes["bump"].inputs["Distance"].default_value = 0.003 / k


def bounds():
    xs, ys, zs = [], [], []
    for o in objs:
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            xs.append(w.x); ys.append(w.y); zs.append(w.z)
    return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))


lo, hi = bounds()
c = (lo + hi) / 2
for o in objs:
    o.location += Vector((-c.x, -c.y, -lo.z))
lo, hi = bounds()
size = hi - lo
print("installation size m", tuple(round(v, 2) for v in size))


def box(name, dims, loc, m):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(m)
    return o


RW, RD, RH = 22.0, 16.0, 6.5
box("floor", (RW, RD, 0.1), (0, 0, -0.05), floor_m)
box("back_wall", (RW, 0.2, RH), (0, 6.5, RH / 2), wall_m)
box("left_wall", (0.2, RD, RH), (-8.0, 0, RH / 2), wall_m)
box("right_wall", (0.2, RD, RH), (11.0, 0, RH / 2), wall_m)
box("front_wall", (RW, 0.2, RH), (0, -8.0, RH / 2), wall_m)
box("ceiling", (RW, RD, 0.1), (0, 0, RH), wall_m)
# a gallery bench for scale
box("bench_top", (1.8, 0.45, 0.06), (3.9, -2.2, 0.44), wood_m)
for dx in (-0.75, 0.75):
    box("bench_leg", (0.06, 0.4, 0.41), (3.9 + dx, -2.2, 0.205), wood_m)
# wall label
box("label", (0.32, 0.01, 0.2), (3.2, 6.39, 1.45), plaque_m)
bpy.ops.object.text_add(location=(3.065, 6.383, 1.5), rotation=(math.radians(90), 0, 0))
t = bpy.context.object
t.data.body = "Dependency\nafter the post was removed\nCast concrete, 60 blocks, 2026"
t.data.size = 0.022
t.data.space_line = 1.3
t.data.extrude = 0.0005
t.data.materials.append(ink_m)


def light(kind, loc, energy, color=(1, 1, 1), size=None, aim=(0, 0, 0), spot=None):
    d = bpy.data.lights.new(kind, kind)
    d.energy = energy
    d.color = color
    if size is not None:
        if kind == "AREA":
            d.size = size
        else:
            d.shadow_soft_size = size
    if spot is not None:
        d.spot_size = math.radians(spot)
        d.spot_blend = 0.5
    o = bpy.data.objects.new(kind, d)
    o.location = loc
    sc.collection.objects.link(o)
    o.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


# big skylight panel plus two warm track spots on the pile
light("AREA", (0.5, 0.5, RH - 0.15), 300, (1.0, 0.98, 0.95), size=7.0, aim=(0.5, 0.5, 0))
light("SPOT", (-3.5, -3.0, RH - 0.3), 1300, (1.0, 0.9, 0.78), size=0.15, aim=(0, 0, 0.5), spot=40)
light("SPOT", (3.5, -2.0, RH - 0.3), 500, (1.0, 0.92, 0.82), size=0.15, aim=(0, 0.3, 0.4), spot=40)
light("AREA", (2.0, -7.0, 2.5), 120, (0.9, 0.95, 1.0), size=6.0, aim=(0, 0, 0.8))

world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.6, 0.62, 0.65, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.0
sc.world = world

cam_d = bpy.data.cameras.new("cam")
cam_d.lens = 30
cam_d.clip_end = 200
cam = bpy.data.objects.new("cam", cam_d)
sc.collection.objects.link(cam)
cam.location = (-4.3, -7.6, 1.65)          # standing visitor's eye height
aim = Vector((0.7, 0.6, 0.75))
cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
sc.camera = cam

sc.render.engine = "CYCLES"
sc.cycles.samples = samples
sc.cycles.use_denoising = False  # Ubuntu's Blender has no OpenImageDenoise
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.01
sc.cycles.max_bounces = 6
sc.cycles.filter_width = 1.8
sc.render.resolution_x = W
sc.render.resolution_y = H
vt = [v.identifier for v in type(sc.view_settings).bl_rna.properties["view_transform"].enum_items]
sc.view_settings.view_transform = "AgX" if "AgX" in vt else "Filmic"
try:
    sc.view_settings.look = ("AgX - " if "AgX" in vt else "Filmic - ") + "Medium High Contrast"
except TypeError:
    pass
sc.render.filepath = os.path.abspath(out)
bpy.ops.render.render(write_still=True)
print("wrote", out)
