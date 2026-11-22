"""Base (the platform the shoe straps into) and the toe spacer, as CadQuery solids.

Frame: the pocket's own frame (+X toward the toe, +Y toward the wearer's left, Z up).
The footbed (floor top) follows the shoe's rocker: z(x) = floor + rocker(x), constant
across Y. Walls are measured from the footbed at their end of the base.
"""
from __future__ import annotations

import cadquery as cq
import numpy as np
from shapely.geometry import Polygon, box as sbox
from shapely import affinity

from .bolts import bolt_pattern
from .outline import Side, mirror
from .params import P

# slot name -> (x as a fraction of pocket length from the heel, z of the slot centre)
SLOTS: dict[str, tuple[float, float]] = {"instep": (0.55, 22.0), "heel": (0.12, 24.0)}
SLOT_LEN, SLOT_H = P.strap_width + 2.0, 4.0
TOE_ZONE, HEEL_ZONE = 0.25, 0.30       # fractions of length at full toe / heel height
SHANK, HEAD = 5.5, 10.4                # M5 clearance hole, countersink head diameter
STEP = 5.0                             # mm between profile samples
TALL = 200.0


def rocker_in_pocket(rocker, shoe: Polygon, pocket: Polygon, clearance: float = P.clearance):
    """Map a rocker's x (shoe outline frame) into the pocket frame by aligning heel ends."""
    dx = -shoe.bounds[0] + pocket.bounds[0] + clearance
    return [(x + dx, z) for x, z in rocker]


def _prism(poly: Polygon, z0: float, z1: float) -> cq.Workplane:
    wp = cq.Workplane("XY").workplane(offset=z0).polyline(list(poly.exterior.coords)[:-1]).close()
    return wp.extrude(z1 - z0)


def _side_prism(pts: list[tuple[float, float]]) -> cq.Workplane:
    """XZ polygon extruded across all of Y."""
    return cq.Workplane("XZ").polyline(pts).close().extrude(TALL, both=True)


def _footbed(rocker, xs: np.ndarray) -> np.ndarray:
    """Rocker height above its own minimum at each x (clamped flat beyond the ends)."""
    if not rocker:
        return np.zeros_like(xs)
    rx, rz = np.array(rocker, float).T
    order = np.argsort(rx)
    return np.interp(xs, rx[order], rz[order] - rz.min())


def build_base(pocket: Polygon, side: Side, rocker=None) -> cq.Workplane:
    """Base for `side`; the left base is the right base built on the mirrored pocket."""
    if side == "left":
        pocket = mirror(pocket)
    minx, _, maxx, _ = pocket.bounds
    length = maxx - minx
    x0, x1 = minx - P.wall - 1, maxx + P.wall + 1   # profiles must cover the whole footprint
    xs = np.unique(np.append(np.arange(x0, x1, STEP), x1))
    bed = P.floor + _footbed(rocker, xs)
    foot_pts = [(float(x), float(z)) for x, z in zip(xs, bed)]
    floor_solid = _side_prism([(xs[0], -1.0)] + foot_pts + [(xs[-1], -1.0)])

    # wall top: heel height over the rear zone, toe height over the front zone, ramp between
    heel_top = P.floor + float(_footbed(rocker, np.array([minx]))[0]) + P.heel_cup
    toe_top = P.floor + float(_footbed(rocker, np.array([maxx]))[0]) + P.toe_bumper
    t = np.clip((xs - (minx + HEEL_ZONE * length)) / ((1 - TOE_ZONE - HEEL_ZONE) * length), 0, 1)
    top = np.maximum(heel_top + t * (toe_top - heel_top), bed + P.toe_bumper)
    top_pts = [(float(x), float(z)) for x, z in zip(xs, top)]
    wall_solid = _side_prism([(xs[0], -1.0)] + top_pts + [(xs[-1], -1.0)])

    footprint = pocket.buffer(P.wall, join_style=1).simplify(0.1)
    cavity = _prism(pocket.simplify(0.05), -1.0, TALL).cut(floor_solid)
    body = _prism(footprint, 0.0, TALL).intersect(wall_solid).cut(cavity)

    # strap slots through both side walls
    for frac, zc in SLOTS.values():
        x = minx + frac * length
        zlo = float(_footbed(rocker, np.array([x - SLOT_LEN / 2, x + SLOT_LEN / 2])).max()) + P.floor
        if zc - SLOT_H / 2 <= zlo:
            raise ValueError(f"strap slot at {frac:.0%} sits in the footbed (needs z > {zlo:.1f})")
        slot = cq.Workplane("XY").box(SLOT_LEN, 400.0, SLOT_H).translate((x, 0, zc))
        body = body.cut(slot)

    # countersunk M5 holes, head flush with the local footbed
    for x, y in bolt_pattern(pocket):
        zt = P.floor + float(_footbed(rocker, np.array([x]))[0])
        r0, depth = SHANK / 2, (HEAD - SHANK) / 2          # 90 degree cone
        up = 2.0
        cone = cq.Solid.makeCone(r0, r0 + depth + up, depth + up, cq.Vector(x, y, zt - depth), cq.Vector(0, 0, 1))
        shank = cq.Solid.makeCylinder(r0, zt + 2.0, cq.Vector(x, y, -1.0), cq.Vector(0, 0, 1))
        body = body.cut(cq.Workplane("XY").add(cone)).cut(cq.Workplane("XY").add(shank))
    return body


def build_toe_spacer(pocket: Polygon, shoe: Polygon) -> cq.Workplane | None:
    """TPU plug between the shoe's toe (heel-aligned) and the pocket toe wall, leaving
    P.clearance of play. None when the gap is already at most P.clearance."""
    aligned = affinity.translate(shoe, pocket.bounds[0] + P.clearance - shoe.bounds[0], 0)
    tip = aligned.bounds[2]
    if pocket.bounds[2] - tip <= P.clearance + 0.1:
        return None
    region = pocket.intersection(sbox(tip - 0.0, -1e3, 1e3, 1e3)).difference(aligned.buffer(P.clearance))
    region = region.buffer(-0.5).buffer(0.5)               # drop sliver edges
    parts = [g for g in getattr(region, "geoms", [region]) if g.area > 20.0]
    if not parts:
        return None
    solid = None
    for g in parts:
        s = _prism(Polygon(g.exterior), 0.0, P.toe_bumper)
        solid = s if solid is None else solid.union(s)
    return solid
