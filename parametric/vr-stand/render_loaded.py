"""Render the stand with the real Quest 3 model on it: on the Droid body and on our own base.

Step 1 (CadQuery venv): place the cradle (cradle.py) and base in world space, export to render/. The headset is
         Nick's meta_quest_3.glb (CC-BY-4.0, see quest3.py), imported with its own materials by
         Blender and moved by the same offset that puts the cradle's socket on the post.
         The Droid body comes from Nick's own download (MakerWorld Exclusive licence: it is
         read from ~/Downloads at render time and never committed).
Step 2 (Blender, Cycles): render_blender.py renders each shot.
Step 3: join the shots into loaded_all.png with labels.
"""
import json
import re
import subprocess
import zipfile
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont

import cadquery as cq
import cradle as cr
import quest3
import vr_stand as vs

HERE = Path(__file__).parent
WORK = HERE / "render"
BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
DROID_3MF = Path.home() / "Downloads/Droid+VR+Headset+Stand+-Locked+Head-+Quest+3.3mf"
DROID_BODY_OBJECT = "object_29.model"   # "2 locked head - body.stl"
W, H = 1200, 1000


def export(shape, name):
    path = WORK / f"{name}.stl"
    cq.exporters.export(shape, str(path), tolerance=0.05, angularTolerance=0.2)
    return str(path)


def droid_body():
    """Droid body mesh from the user's 3MF, moved so the desk is Z = 0."""
    with zipfile.ZipFile(DROID_3MF) as z:
        xml = z.read(f"3D/Objects/{DROID_BODY_OBJECT}").decode()
    v = np.array(re.findall(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"', xml), float)
    f = np.array(re.findall(r'<triangle v1="(\d+)" v2="(\d+)" v3="(\d+)"', xml), int)
    m = trimesh.Trimesh(v, f)
    m.apply_translation([0, 0, -m.bounds[0][2]])
    path = WORK / "droid_body.stl"
    m.export(path)
    return str(path)


def main():
    WORK.mkdir(exist_ok=True)
    head, T = cr.build()                      # cradle in world axes; T moves the headset onto it
    head.export(WORK / "head_world.stl")
    import base as bs
    bs.build().export(WORK / "base_world.stl")    # our base with the real thread
    off = T[:3, 3].tolist()                   # same move for the headset, mm

    mesh = {
        "head": str(WORK / "head_world.stl"),
        "base": str(WORK / "base_world.stl"),
        "droid": droid_body() if DROID_3MF.exists() else None,
    }
    quest = {"glb": str(quest3.GLB), "keep": ["Object_7", "Object_9"], "offset": off}
    tgt_full = (0, 0.0, 0.18)
    tgt_head = (0, -0.03, 0.22)
    shots = []
    if mesh["droid"]:
        shots += [dict(name="droid_quest", objs=[("droid", "droid"), ("head", "ours")], glb=quest,
                       target=tgt_full, dist=1.0, azim=-60, elev=18)]
    shots += [
        dict(name="base_quest", objs=[("base", "ours"), ("head", "ours")], glb=quest, target=tgt_full, dist=1.0, azim=-60, elev=18),
        dict(name="side_fit", objs=[("base", "ours"), ("head", "ours")], glb=quest, target=tgt_head, dist=0.7, azim=0, elev=10),
        dict(name="cradle_bare", objs=[("base", "ours"), ("head", "ours")], glb=None, target=tgt_head, dist=0.55, azim=-60, elev=35),
    ]
    spec = {
        "size": [W, H],
        "shots": [
            {"out": str(WORK / f"{s['name']}.png"), "target": s["target"], "dist": s["dist"],
             "azim": s["azim"], "elev": s["elev"], "glb": s["glb"],
             "objs": [{"stl": mesh[k], "mat": m} for k, m in s["objs"]]}
            for s in shots
        ],
    }
    (WORK / "scene.json").write_text(json.dumps(spec, indent=1))
    subprocess.run([BLENDER, "-b", "--factory-startup", "-P", str(HERE / "render_blender.py"),
                    "--", str(WORK / "scene.json")], check=True, capture_output=True)

    labels = {
        "droid_quest": "Quest 3 on the cradle, your Droid body",
        "base_quest": "Quest 3 on the cradle, our own base",
        "side_fit": "Side: sits upright, strap hangs back",
        "cradle_bare": "Cradle alone: follows the bottom, tongue for the nose gap",
    }
    ims = [(labels[s["name"]], Image.open(WORK / f"{s['name']}.png").convert("RGB")) for s in shots]
    cols = 2
    rows = (len(ims) + 1) // 2
    sheet = Image.new("RGB", (W * cols, H * rows), (240, 238, 233))
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 40)
    for i, (label, im) in enumerate(ims):
        x, y = (i % cols) * W, (i // cols) * H
        sheet.paste(im, (x, y))
        ImageDraw.Draw(sheet).text((x + 36, y + 30), label, fill=(30, 30, 32), font=font)
    sheet.save(HERE / "loaded_all.png")
    print("wrote", HERE / "loaded_all.png")


if __name__ == "__main__":
    main()
