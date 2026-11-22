"""Stamp design rules: feature size, pad size, gap and overhang, checked in 2D."""
from __future__ import annotations

from itertools import combinations

from shapely.geometry import Polygon

from .params import P
from .stamp import StampShape

KEEP = 0.99          # an opening must keep this share of the area
OVERHANG_TOL = 1.0   # mm2 of relief past the allowance that is ignored


def _polys(geom) -> list[Polygon]:
    return [g for g in getattr(geom, "geoms", [geom]) if not g.is_empty and g.area > 0]


def _survives(poly: Polygon, size: float) -> bool:
    # mitre joins: sharp square corners are not detail, only thin parts are
    opened = poly.buffer(-size / 2, join_style=2).buffer(size / 2, join_style=2)
    return opened.intersection(poly).area >= KEEP * poly.area


def rule_report(shape: StampShape, base: Polygon) -> list[str]:
    """Human-readable violations, empty when clean.

    A polygon that fails the feature rule is reported once, as a feature, not
    again as a pad. Claws are exempt from the pad and gap rules.
    """
    out: list[str] = []
    relief = shape.relief.buffer(0)
    for i, poly in enumerate(_polys(relief)):
        if not _survives(poly, P.min_feature):
            out.append(f"feature: part {i} has detail under {P.min_feature:g} mm "
                       f"(at {poly.centroid.x:.0f}, {poly.centroid.y:.0f})")

    pads = _polys(relief.difference(shape.claws.buffer(0)) if not shape.claws.is_empty else relief)
    for i, pad in enumerate(pads):
        if _survives(pad, P.min_feature) and not _survives(pad, P.min_pad):
            out.append(f"pad: part {i} is under {P.min_pad:g} mm across "
                       f"(at {pad.centroid.x:.0f}, {pad.centroid.y:.0f})")

    for (i, a), (j, b) in combinations(list(enumerate(pads)), 2):
        d = a.distance(b)
        if d < P.min_gap:
            out.append(f"gap: parts {i} and {j} are {d:.1f} mm apart, under {P.min_gap:g} mm")

    over = relief.difference(base.buffer(shape.may_overhang))
    if over.area > OVERHANG_TOL:
        out.append(f"overhang: relief passes the base outline by more than "
                   f"{shape.may_overhang:g} mm ({over.area:.0f} mm2)")
    return out
