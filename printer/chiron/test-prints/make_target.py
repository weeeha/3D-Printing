"""Whole-bed first-layer test for the Chiron's 400 x 400 bed: three rings, a cross and four corner rings.

One layer (0.2 mm), centred on the origin; the slicer places it at X200 Y200.
Run: uv run --with trimesh --with shapely --with mapbox-earcut python3 make_target.py
"""
from shapely.geometry import Point, LineString
from shapely.ops import unary_union
import trimesh

W = 6.0        # band width, mm
H = 0.2        # one first layer
RINGS = (55, 115, 172)   # centre-line radii, mm
CORNER = 162   # corner ring centres at +/-CORNER (38 mm in from each bed edge)
CORNER_R = 16


def ring(cx, cy, r):
    return Point(cx, cy).buffer(r + W / 2, 128).difference(Point(cx, cy).buffer(r - W / 2, 128))


parts = [ring(0, 0, r) for r in RINGS]
outer = RINGS[-1]
parts += [LineString([(-outer, 0), (outer, 0)]).buffer(W / 2, cap_style=2),
          LineString([(0, -outer), (0, outer)]).buffer(W / 2, cap_style=2)]
parts += [ring(sx * CORNER, sy * CORNER, CORNER_R) for sx in (-1, 1) for sy in (-1, 1)]

shape = unary_union(parts)
meshes = [trimesh.creation.extrude_polygon(p, H) for p in getattr(shape, "geoms", [shape])]
mesh = trimesh.util.concatenate(meshes)
mesh.export("bed-target-test.stl")
print("bounds", mesh.bounds.round(1).tolist(), "parts", len(meshes), "watertight", mesh.is_watertight)
