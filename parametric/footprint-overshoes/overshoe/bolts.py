"""Bolt pattern: 4 holes, heel pair and ball pair, shared by base and every stamp."""
from __future__ import annotations

from shapely.geometry import LineString, Point, Polygon

from .params import P

# nut trap in the stamp carrier (z = 0 is the carrier top / base bottom): the nut spans
# NUT_Z -+ NUT_DEPTH/2 = -6.2 .. -1.8
NUT_AF, NUT_DEPTH, NUT_Z = 8.2, 4.4, -4.0
NUT_FAR_FACE = NUT_Z - NUT_DEPTH / 2          # the face of the nut away from the bolt head
BOLT_LENGTHS = (12.0, 16.0, 20.0, 25.0, 30.0)  # standard M5 countersunk lengths
TIP_PAST_NUT = 1.0                             # the tip must stand this far past the nut's far face
TIP_ABOVE_GROUND = 3.0                         # and stay this far above the stamp's ground face
GROUND_Z = -25.0                               # stamp ground face (P.stamp_total below the base bottom)

HEEL_STATION = 0.18   # fraction of pocket length from the heel end (-X)
BALL_STATION = 0.68


def bolt_pattern(pocket: Polygon) -> list[tuple[float, float]]:
    """Heel-left, heel-right, ball-left, ball-right (left = +Y), P.bolt_spacing_y apart.

    Each pair is centred on the pocket's local midline: the midpoint of the chord
    where the vertical line at its station crosses the pocket.
    """
    minx, miny, maxx, maxy = pocket.bounds
    length = maxx - minx
    half = P.bolt_spacing_y / 2
    pts = []
    for station in (HEEL_STATION, BALL_STATION):
        x = minx + station * length
        chord = pocket.intersection(LineString([(x, miny - 1), (x, maxy + 1)]))
        _, cmin, _, cmax = chord.bounds
        cy = (cmin + cmax) / 2
        pts += [(x, cy + half), (x, cy - half)]
    return pts


def holes_supported(region, holes, edge: float = 6.0) -> list[int]:
    """Indices of holes whose bolt disc grown by `edge` is not inside `region`."""
    return [i for i, (x, y) in enumerate(holes)
            if not region.contains(Point(x, y).buffer(P.bolt / 2 + edge))]
