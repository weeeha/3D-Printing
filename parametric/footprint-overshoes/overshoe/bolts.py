"""Bolt pattern: 4 holes, heel pair and ball pair, shared by base and every stamp."""
from __future__ import annotations

from shapely.geometry import Point, Polygon

from .params import P

HEEL_STATION = 0.18   # fraction of pocket length from the heel end (-X)
BALL_STATION = 0.68


def bolt_pattern(pocket: Polygon) -> list[tuple[float, float]]:
    """Heel-left, heel-right, ball-left, ball-right (left = +Y), P.bolt_spacing_y apart."""
    minx, miny, maxx, maxy = pocket.bounds
    length = maxx - minx
    cy = (miny + maxy) / 2
    half = P.bolt_spacing_y / 2
    pts = []
    for station in (HEEL_STATION, BALL_STATION):
        x = minx + station * length
        pts += [(x, cy + half), (x, cy - half)]
    return pts


def holes_supported(region, holes, edge: float = 6.0) -> list[int]:
    """Indices of holes whose bolt disc grown by `edge` is not inside `region`."""
    return [i for i, (x, y) in enumerate(holes)
            if not region.contains(Point(x, y).buffer(P.bolt / 2 + edge))]
