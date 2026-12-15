"""Track: the drafted animal-print relief that hangs below the galosh floor.

Frame: z=0 is the bottom of the shell floor, the track's ground face is at z = -P.relief.
The relief widens upward by P.draft_deg and runs OVERLAP mm past z=0 into the floor so the
union with the shell is clean. No carrier plate, no bolts.
"""
from __future__ import annotations

import math
import tempfile
from dataclasses import dataclass
from pathlib import Path

import cadquery as cq
import trimesh
from shapely.geometry import MultiPolygon, Polygon

from .outline import Side
from .params import P


@dataclass(frozen=True)
class TrackShape:
    name: str                 # "reversed", "raptor", "bear", "tiger", "barefoot"
    side: Side
    relief: MultiPolygon      # ground-contact face, before draft
    claws: MultiPolygon       # wedge marks, part of relief, may be empty
    may_overhang: float       # mm the relief may pass the sole outline (raptor 40, others 0)
    lug_depth: float = 0.0    # mm, tread lug height (reversed steps only)
    grooves: MultiPolygon = MultiPolygon()   # channels between lugs, inside relief; lugs = relief - grooves


STEP_MM = 1.0
MITRE = 10          # mitre limit for every draft offset (loft and stepped fallback)
OVERLAP = 0.5       # relief runs this far above z=0, into the shell floor


def _polys(geom) -> list[Polygon]:
    return [g for g in getattr(geom, "geoms", [geom]) if not g.is_empty and g.area > 0]


def _dedupe(coords, tol: float = 1e-6) -> list[tuple[float, float]]:
    """Ring points without consecutive repeats (shapely intersections leave 1e-14 mm edges that
    make OpenCascade fail with 'No geometry')."""
    pts = [tuple(c[:2]) for c in list(coords)[:-1]]
    out = [pts[0]]
    for q in pts[1:]:
        if math.hypot(q[0] - out[-1][0], q[1] - out[-1][1]) > tol:
            out.append(q)
    if len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= tol:
        out.pop()
    return out


def _prism(poly: Polygon, z0: float, z1: float) -> cq.Workplane:
    """Polygon (holes kept) extruded from z0 to z1."""
    wp = cq.Workplane("XY").workplane(offset=z0).polyline(_dedupe(poly.exterior.coords)).close()
    for ring in poly.interiors:
        wp = wp.polyline(_dedupe(ring.coords)).close()
    return wp.extrude(z1 - z0)


def _ring(coords, z: float) -> cq.Wire:
    return cq.Wire.makePolygon([cq.Vector(x, y, z) for x, y in list(coords)[:-1]], close=True)


def _loft(poly: Polygon, z0: float, height: float, grow: float) -> cq.Workplane | None:
    """Ruled loft from `poly` at z0 to its mitre offset by `grow` at z0 + height.
    None when the offset ring changes vertex count (concave corners that merge or vanish)."""
    top = poly.buffer(grow, join_style=2, mitre_limit=MITRE)
    if not isinstance(top, Polygon) or len(top.exterior.coords) != len(poly.exterior.coords):
        return None
    solid = cq.Workplane("XY").add(cq.Solid.makeLoft([_ring(poly.exterior.coords, z0),
                                                      _ring(top.exterior.coords, z0 + height)], True))
    for hole in poly.interiors:             # holes shrink as the outside grows
        inner = Polygon(hole).buffer(-grow, join_style=2, mitre_limit=MITRE)
        if not isinstance(inner, Polygon) or len(inner.exterior.coords) != len(hole.coords):
            return None
        plug = cq.Solid.makeLoft([_ring(hole.coords, z0), _ring(inner.exterior.coords, z0 + height)], True)
        solid = solid.cut(cq.Workplane("XY").add(plug))
    try:
        v = solid.val()
        return solid if v.isValid() and v.Volume() > poly.area * height * 1.001 else None
    except Exception:
        return None


def _drafted(poly: Polygon, z0: float, height: float) -> cq.Workplane:
    """Relief solid for one polygon: bottom face = poly at z0, widening upward by P.draft_deg.

    First choice is a ruled loft to the mitre-offset ring (planar drafted faces). If the
    offset ring changes shape, step 1 mm layers, each grown by tan(draft) mm, the bottom layer exact.
    """
    grow = math.tan(math.radians(P.draft_deg))
    lofted = _loft(poly, z0, height, grow * height)
    if lofted is not None:
        return lofted
    solid = None
    for i in range(int(math.ceil(height / STEP_MM))):
        layer = poly.buffer(grow * i * STEP_MM, join_style=2, mitre_limit=MITRE)
        s = _prism(layer, z0 + i * STEP_MM, min(z0 + (i + 1) * STEP_MM, z0 + height))
        solid = s if solid is None else solid.union(s)
    return solid


def build_track(shape: TrackShape, sole_outer: Polygon) -> trimesh.Trimesh:
    """Drafted relief from z = -P.relief (ground face) up to z = OVERLAP, as a watertight mesh.

    `sole_outer` is the galosh's outer footprint in the shape's own frame. Nothing of the
    relief passes it (plus shape.may_overhang). Grooves are cut shape.lug_depth up from the ground face.
    """
    from .rules import rule_report      # rules imports TrackShape from here
    problems = rule_report(shape, sole_outer)
    if problems:
        raise ValueError("track breaks design rules: " + "; ".join(problems))
    ground = -P.relief
    limit = sole_outer.buffer(shape.may_overhang) if shape.may_overhang > 0 else sole_outer
    clip = _prism(limit, ground, OVERLAP)
    body = None
    for poly in _polys(shape.relief.buffer(0)):
        part = _drafted(poly, ground, P.relief + OVERLAP).intersect(clip)
        body = part if body is None else body.union(part)
    if body is None:
        raise ValueError("track has no relief")
    if shape.lug_depth > 0 and not shape.grooves.is_empty:
        for g in _polys(shape.grooves.intersection(shape.relief.buffer(0))):
            body = body.cut(_prism(g, ground - 1.0, ground + shape.lug_depth))
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "track.stl"
        cq.exporters.export(body, str(path), tolerance=0.05, angularTolerance=0.2)
        mesh = trimesh.load(str(path), force="mesh")
    if not mesh.is_watertight:
        raise ValueError("track mesh is not watertight")
    return mesh
