"""Real Meta Quest 3 model, moved into the stand's axes.

Source: "Meta Quest 3" by Roberto Domínguez (https://sketchfab.com/vmmaniac),
https://sketchfab.com/3d-models/meta-quest-3-f9d76a024b45478fab40a2434867f8c9, CC-BY-4.0.
Nick's copy: ~/Downloads/meta_quest_3.glb (not committed: 10 MB, read at run time).

The GLB is Y-up, metres, visor facing +Z. Here: millimetres, Z up, visor facing -Y,
origin where the model has it (roughly the middle of the strap ring at eye level).
Checked 2026-12-08: visor front y = -127, foam face edge y ~ -75, strap ring sides
|x| ~ 93, back pad y ~ +127, top strap peak z ~ +80; 194 mm wide with strap arms.
"""
from pathlib import Path

import numpy as np
import trimesh

GLB = Path.home() / "Downloads/meta_quest_3.glb"
HEADSET_NODES = ("Object_7", "Object_9")   # shell + strap, front sensor pills
TO_STAND = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float)


def load_parts():
    """{'shell': mesh, 'pills': mesh} in stand axes, mm."""
    scene = trimesh.load(GLB)
    out = {}
    for node, key in zip(HEADSET_NODES, ("shell", "pills")):
        T, geom = scene.graph[node]
        m = scene.geometry[geom].copy()
        m.apply_transform(T)
        m.apply_scale(1000.0)
        m.apply_transform(TO_STAND)
        out[key] = m
    return out


def load_headset():
    return trimesh.util.concatenate(list(load_parts().values()))
