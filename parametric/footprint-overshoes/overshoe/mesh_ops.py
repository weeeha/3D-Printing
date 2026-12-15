"""Mesh helpers: manifold3d booleans, printability check, gram estimate, shell footprint."""
from __future__ import annotations

import numpy as np
import trimesh
from shapely.geometry import Polygon
from shapely.ops import unary_union

# grams: TPU 95A is 1.21 g/cm3. The print is 4 walls of 0.42 mm lines over the whole surface,
# plus 5 solid layers of 0.2 mm under the top and over the bottom, plus 25% gyroid in whatever
# volume is left. shell + top/bottom is capped at the part's volume (v1 build.py grams_est).
DENSITY = 1.21e-3        # g per mm3
LINE_W = 0.42            # mm
WALLS = 4
LAYER_H = 0.2            # mm
SOLID_LAYERS = 5         # top and bottom each
INFILL = 0.25


def union(a: trimesh.Trimesh, b: trimesh.Trimesh) -> trimesh.Trimesh:
    return trimesh.boolean.union([a, b], engine="manifold")


def difference(a: trimesh.Trimesh, b: trimesh.Trimesh) -> trimesh.Trimesh:
    return trimesh.boolean.difference([a, b], engine="manifold")


def is_printable(m: trimesh.Trimesh) -> bool:
    """Watertight, positive volume, one connected component."""
    return bool(m.is_watertight and m.volume > 0 and len(m.split(only_watertight=False)) == 1)


def grams(m: trimesh.Trimesh) -> float:
    vol = abs(float(m.volume))
    shell = WALLS * LINE_W * float(m.area)
    projected = float(np.sum(np.abs(m.face_normals[:, 2]) * m.area_faces)) / 2  # XY footprint, top counted once
    top_bottom = 2 * SOLID_LAYERS * LAYER_H * projected
    solid = min(shell + top_bottom, vol)
    return (solid + INFILL * (vol - solid)) * DENSITY


def outer_outline(mesh: trimesh.Trimesh, z: float = 1.0) -> Polygon:
    """XY footprint of the mesh: its section at z (default 1 mm, inside the floor slab)."""
    sec = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if sec is None:
        raise ValueError(f"mesh has nothing at z={z}")
    planar, _ = sec.to_2D(to_2D=np.eye(4)) if hasattr(sec, "to_2D") else sec.to_planar(to_2D=np.eye(4))
    polys = list(planar.polygons_full)
    poly = unary_union(polys)
    if poly.geom_type != "Polygon":
        poly = max(poly.geoms, key=lambda g: g.area)
    return Polygon(poly.exterior)
