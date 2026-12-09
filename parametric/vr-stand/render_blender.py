"""Blender side of render_loaded.py. Run: Blender -b --factory-startup -P render_blender.py -- scene.json

Same lighting and material setup as parametric/marker-holder/render_blender.py.
Meshes come in as millimetres and are scaled to metres.
"""
import json
import math
import sys

import bpy
from mathutils import Vector

spec = json.load(open(sys.argv[sys.argv.index("--") + 1]))
MM = 0.001

MATS = {   # sRGB colour, roughness, coat, sheen
    "ours": ((0.22, 0.47, 0.86), 0.5, 0.0, 0.0),    # printed parts: the blue from Nick's sketch
    "droid": ((0.88, 0.88, 0.86), 0.55, 0.0, 0.0),  # Droid body, plain PLA
    "quest": ((0.93, 0.93, 0.92), 0.35, 0.3, 0.0),  # headset shell
    "foam": ((0.10, 0.10, 0.11), 0.9, 0.0, 0.6),
    "strap": ((0.16, 0.16, 0.17), 0.85, 0.0, 0.4),
    "desk": ((0.36, 0.27, 0.20), 0.45, 0.0, 0.0),
}


def lin(c):
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


def mat(name):
    rgb, rough, coat, sheen = MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*lin(rgb), 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Sheen Weight"].default_value = sheen
    return m


def import_stl(path, name):
    bpy.ops.wm.stl_import(filepath=path, global_scale=MM)
    ob = bpy.context.selected_objects[0]
    ob.name = name
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.shade_auto_smooth(angle=math.radians(35))
    return ob


def import_glb(g):
    """Real headset with its own materials. Blender's glTF import already turns Y-up into Z-up."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=g["glb"])
    new = [o for o in bpy.data.objects if o not in before]
    for o in [o for o in new if o.type == "MESH" and o.name.split(".")[0] not in g["keep"]]:
        bpy.data.objects.remove(o, do_unlink=True)
    rig = bpy.data.objects.new("QuestRig", None)
    bpy.context.collection.objects.link(rig)
    for o in bpy.data.objects:
        if o in before or o is rig or o.name not in bpy.data.objects:
            continue
        if o.parent is None:
            o.parent = rig
    rig.location = [v * MM for v in g["offset"]]


def setup_render():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        sc.cycles.device = "GPU"
    except Exception:
        sc.cycles.device = "CPU"
    sc.cycles.samples = 96
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = spec["size"]
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Punchy"
    world = bpy.data.worlds.new("World")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (*lin((0.93, 0.93, 0.95)), 1)
    bg.inputs["Strength"].default_value = 0.3


def area_light(name, loc, target, power, size):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.size = power, size
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def camera(target, dist, azim, elev, lens=50):
    data = bpy.data.cameras.new("Cam")
    data.lens = lens
    ob = bpy.data.objects.new("Cam", data)
    bpy.context.collection.objects.link(ob)
    a, e = math.radians(azim), math.radians(elev)
    # azim 0 = camera on the +X side; -90 = in front of the headset (-Y)
    ob.location = Vector(target) + dist * Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)))
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = ob


def shot(s):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    setup_render()
    bpy.ops.mesh.primitive_plane_add(size=4)
    bpy.context.active_object.data.materials.append(mat("desk"))
    mats = {}
    for i, o in enumerate(s["objs"]):
        ob = import_stl(o["stl"], f"obj{i}")
        if o["mat"] not in mats:
            mats[o["mat"]] = mat(o["mat"])
        ob.data.materials.append(mats[o["mat"]])
    if s.get("glb"):
        import_glb(s["glb"])
    t = s["target"]
    area_light("Key", (t[0] + 0.55, t[1] - 0.7, t[2] + 0.9), t, 90, 0.9)
    area_light("Fill", (t[0] - 0.9, t[1] - 0.4, t[2] + 0.3), t, 25, 1.0)
    area_light("Rim", (t[0] + 0.2, t[1] + 0.9, t[2] + 0.6), t, 45, 0.7)
    camera(t, s["dist"], s["azim"], s["elev"])
    bpy.context.scene.render.filepath = s["out"]
    bpy.ops.render.render(write_still=True)


for s in spec["shots"]:
    shot(s)
