"""Stamp shape: the 2D ground-contact design of one stamp. """
from __future__ import annotations

import math
from dataclasses import dataclass

import cadquery as cq
from shapely import affinity
from shapely.geometry import MultiPolygon, Point, Polygon
from shapely.ops import nearest_points, unary_union

from .base import bolt_lengths, floor_top_at
from .bolts import GROUND_Z, NUT_AF, NUT_DEPTH, NUT_Z, TIP_ABOVE_GROUND, bolt_pattern, holes_supported
from .outline import Side, mirror
from .params import P


@dataclass(frozen=True)
class StampShape:
    name: str                 # "reversed", "raptor", "bear", "tiger", "barefoot"
    side: Side
    relief: MultiPolygon      # ground-contact face, before draft
    claws: MultiPolygon       # wedge marks, part of relief, may be empty
    may_overhang: float       # mm the relief may pass the base outline (raptor 40, others 0)
    lug_depth: float = 0.0    # mm, tread lug height (reversed steps only)
    grooves: MultiPolygon = MultiPolygon()   # channels between lugs, inside relief; lugs = relief - grooves


# ---------------------------------------------------------------- builders

HOLE_D = 5.5
HOLE_PAST_TIP = 1.0     # the blind bolt hole runs this far past the bolt tip
STEP_MM = 1.0
MITRE = 10          # mitre limit for every draft offset (loft and stepped fallback)
OVERLAP = 0.5       # relief runs this far into the carrier, inside the carrier outline only


def _polys(geom) -> list[Polygon]:
    return [g for g in getattr(geom, "geoms", [geom]) if not g.is_empty and g.area > 0]


def _prism(poly: Polygon, z0: float, z1: float) -> cq.Workplane:
    """Polygon (holes kept) extruded from z0 to z1."""
    wp = cq.Workplane("XY").workplane(offset=z0).polyline(list(poly.exterior.coords)[:-1]).close()
    for ring in poly.interiors:
        wp = wp.polyline(list(ring.coords)[:-1]).close()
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


def carrier_outline(shape: StampShape, pocket: Polygon, holes):
    """Plate under the base: relief and the hull of the bolt discs, grown 6 mm, kept 2 mm
    inside the base outline. Relief that may overhang is added back whole."""
    outer = pocket.buffer(P.wall, join_style=1)
    discs = [Point(h).buffer(6.0) for h in holes]
    tie = unary_union(discs).convex_hull          # one rigid plate across all four bolts
    body = unary_union([shape.relief.buffer(0), tie]).buffer(6.0, join_style=1)
    plate = body.intersection(outer.buffer(-2.0))
    if shape.may_overhang > 0:
        plate = plate.union(shape.relief.buffer(0))
    return plate.buffer(0)      # a Polygon when connected; build_stamp refuses anything else


def _nut_trap(hole, carrier: Polygon) -> cq.Workplane:
    """Hex pocket plus a slot (as wide as the flats) out through the nearest carrier edge."""
    hx, hy = hole
    q = nearest_points(Point(hx, hy), carrier.exterior)[1]
    ang = math.degrees(math.atan2(q.y - hy, q.x - hx))
    reach = math.hypot(q.x - hx, q.y - hy) + 3.0
    hexa = Polygon([(NUT_AF / math.sqrt(3) * math.cos(math.radians(60 * k)),
                     NUT_AF / math.sqrt(3) * math.sin(math.radians(60 * k))) for k in range(6)])
    shape2d = unary_union([hexa, Polygon([(0, -NUT_AF / 2), (reach, -NUT_AF / 2),
                                          (reach, NUT_AF / 2), (0, NUT_AF / 2)])])
    shape2d = affinity.translate(affinity.rotate(shape2d, ang, origin=(0, 0)), hx, hy)
    return _prism(shape2d, NUT_Z - NUT_DEPTH / 2, NUT_Z + NUT_DEPTH / 2)


def hole_bottoms(pocket: Polygon, rocker=None) -> list[float]:
    """z of the bottom of each blind bolt hole: HOLE_PAST_TIP below that hole's bolt tip, never
    lower than TIP_ABOVE_GROUND above the ground face, so the ground face stays solid."""
    floor = GROUND_Z + TIP_ABOVE_GROUND
    return [max(floor_top_at(rocker, x) - L - HOLE_PAST_TIP, floor)
            for (x, _), L in zip(bolt_pattern(pocket), bolt_lengths(pocket, rocker))]


def build_stamp(shape: StampShape, pocket: Polygon, rocker=None) -> cq.Workplane:
    """Carrier (z -8..0) plus drafted relief (z -25..-8), with blind M5 holes and side-slot nut traps.

    `pocket` is the right-foot polygon passed to build_base (a left stamp is checked and clipped
    against its mirror, like the left base); shape.relief is already in shape.side's frame.
    `rocker` (pocket frame, as for build_base) sets each blind hole's depth from its bolt length;
    without it the floor is flat. The holes never reach the ground face.
    """
    from .rules import rule_report      # rules imports StampShape from here
    frame = mirror(pocket) if shape.side == "left" else pocket
    outer = frame.buffer(P.wall, join_style=1)
    problems = rule_report(shape, outer)
    if problems:
        raise ValueError("stamp breaks design rules: " + "; ".join(problems))
    holes = bolt_pattern(frame)
    carrier = carrier_outline(shape, frame, holes)
    bad = holes_supported(carrier, holes)
    if bad:
        raise ValueError(f"bolt holes {bad} are not supported by the carrier (6 mm edge needed)")
    if not isinstance(carrier, Polygon):
        raise ValueError(f"carrier splits into {len(_polys(carrier))} pieces: relief is too far from the bolts")

    body = _prism(carrier, -P.carrier, 0.0)
    # nothing of the relief may pass the base outline (plus the allowed overhang), and
    # nothing may sit above z=-8 outside the carrier outline
    limit = outer.buffer(shape.may_overhang) if shape.may_overhang > 0 else outer
    clip = _prism(limit, -P.stamp_total, -P.carrier).union(_prism(carrier, -P.carrier, -P.carrier + OVERLAP))
    for poly in _polys(shape.relief.buffer(0)):
        body = body.union(_drafted(poly, -P.stamp_total, P.relief + OVERLAP).intersect(clip))
    if shape.lug_depth > 0 and not shape.grooves.is_empty:
        for g in _polys(shape.grooves.intersection(shape.relief.buffer(0))):
            body = body.cut(_prism(g, -P.stamp_total - 1.0, -P.stamp_total + shape.lug_depth))
    for h in holes:
        body = body.cut(_nut_trap(h, carrier))
    for (x, y), z0 in zip(holes, hole_bottoms(frame, rocker)):       # blind: closed at z0, open at the carrier top
        body = body.cut(cq.Workplane("XY").workplane(offset=z0)
                        .center(x, y).circle(HOLE_D / 2).extrude(-z0 + 1.0))
    return body
