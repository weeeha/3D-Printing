"""Reversed-steps track: the print of a shoe walking the other way.

The right foot carries the LEFT sole turned 180 degrees (toe at -X, arch on +Y);
the left foot carries the RIGHT sole turned 180 degrees (toe at -X, arch on -Y).
"""
from __future__ import annotations

import math

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.ops import unary_union

from ..outline import Side, mirror, turn_180
from ..track import TrackShape

INSET = 2.0        # mm, relief is the sole body inset by this
LUG = 4.0          # mm, lug width and depth
PITCH = 8.0        # mm between groove centres, measured across the grooves
RIM = 4.0          # mm, solid edge all round (a real outsole has one)
SLOPE = 0.6        # chevron: groove runs this far along X per mm of Y, back from the apex
SIMPLIFY = 0.3     # mm, outline simplification before drafting
OPEN = LUG / 2 - 0.05   # grooves narrower than LUG are dropped


def _multi(geom) -> MultiPolygon:
    parts = [g for g in getattr(geom, "geoms", [geom]) if isinstance(g, Polygon) and g.area > 0]
    return MultiPolygon(parts)


def _toe_sign(poly: Polygon) -> int:
    """+1 when the wider half of the outline is at +X."""
    minx, miny, maxx, maxy = poly.bounds
    mid = (minx + maxx) / 2
    from shapely.geometry import box
    plus = poly.intersection(box(mid, miny - 1, maxx + 1, maxy + 1)).area
    minus = poly.intersection(box(minx - 1, miny - 1, mid, maxy + 1)).area
    return 1 if plus >= minus else -1


def _chevron_grooves(body: Polygon) -> MultiPolygon:
    """4 mm grooves at 8 mm pitch in chevrons whose apex points toward the body's toe."""
    sign = _toe_sign(body)
    minx, miny, maxx, maxy = body.bounds
    y0 = (miny + maxy) / 2
    half_y = (maxy - miny) / 2 + 2
    # groove spacing along X so the spacing ACROSS the grooves is PITCH
    dx = PITCH * math.sqrt(1 + SLOPE ** 2)
    reach = (maxx - minx) + SLOPE * half_y + 2 * dx
    xc = (minx + maxx) / 2
    n = int(reach / dx) + 1
    strips = []
    for k in range(-n, n + 1):
        u = k * dx
        pts = [(xc + sign * (u - SLOPE * abs(dy)), y0 + dy) for dy in (-half_y, 0.0, half_y)]
        strips.append(LineString(pts).buffer(LUG / 2, cap_style=2, join_style=2, mitre_limit=10))
    grooves = unary_union(strips).intersection(body.buffer(-RIM, join_style=2))
    grooves = grooves.buffer(-OPEN, join_style=2).buffer(OPEN, join_style=2)   # drop slivers
    grooves = grooves.intersection(body.buffer(-RIM, join_style=2))            # mitre regrowth must not eat the rim
    return _multi(grooves)


def reversed_track(sole_right: Polygon, side: Side, lugs: list[Polygon] | None = None, *,
                   sole_outer: Polygon) -> TrackShape:
    """Relief = the sole inset 2 mm; tread = generated chevron grooves, or `lugs` when given.

    `lugs` are ground-contact polygons already in the track's own frame (turned sole, toe at -X);
    the grooves are everything else in the body.
    `sole_outer` (keyword-only, in this track's own frame: the galosh outer footprint, mirrored for
    a left galosh) clips the body: a turned sole puts its wide toe over the narrow heel end,
    so about 1.5% of a Chelsea sole would otherwise pass the outline.
    """
    sole = turn_180(mirror(sole_right)) if side == "right" else turn_180(sole_right)
    minx, miny, maxx, maxy = sole.bounds
    sole = affinity.translate(sole, -(minx + maxx) / 2, -(miny + maxy) / 2)   # bbox-centred like every outline
    body = sole.buffer(-INSET, join_style=1)
    limit = sole_outer.buffer(-0.01)
    if not limit.contains(body):          # leave the outline's vertices alone when nothing needs clipping
        body = body.intersection(limit)
    if not isinstance(body, Polygon):
        body = max(body.geoms, key=lambda g: g.area)
    # the scan trace has ~2400 vertices after the inset; CadQuery needs minutes to draft that.
    # 0.3 mm tolerance leaves ~180 vertices and moves the area by 0.2%.
    body = body.simplify(SIMPLIFY)
    if lugs is None:
        grooves = _chevron_grooves(body)
    else:
        grooves = _multi(body.difference(unary_union(lugs)))
    return TrackShape("reversed", side, MultiPolygon([body]), MultiPolygon(), 0.0,
                      lug_depth=4.0, grooves=grooves)


def reversed_stamp(sole_right, side, lugs=None, *, pocket):    # v1 alias, removed in Task 5
    return reversed_track(sole_right, side, lugs, sole_outer=pocket.buffer(4.0, join_style=1))
