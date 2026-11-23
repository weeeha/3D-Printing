"""The real Chelsea outline and rocker, both feet: the case the Y-symmetric placeholder cannot catch.

One module fixture builds the base and the reversed stamp for each side (about 80 s).
"""
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from overshoe.base import bolt_lengths, build_base, floor_top_at, rocker_in_pocket
from overshoe.bolts import (BOLT_LENGTHS, GROUND_Z, NUT_FAR_FACE, TIP_ABOVE_GROUND, TIP_PAST_NUT,
                            bolt_pattern)
from overshoe.outline import load_outline, load_rocker, mirror, pocket_outline
from overshoe.params import P
from overshoe.rules import rule_report
from overshoe.shapes.reversed import reversed_stamp
from overshoe.stamp import HOLE_D, HOLE_PAST_TIP, build_stamp, hole_bottoms
from tests.helpers import to_mesh

CHELSEA = Path(__file__).resolve().parent.parent / "inputs" / "vessi-chelsea-10.json"


@pytest.fixture(scope="module")
def real():
    shoe = load_outline(CHELSEA)
    pocket = pocket_outline([shoe])                 # the real Chelsea alone, no placeholder
    rocker = rocker_in_pocket(load_rocker(CHELSEA), shoe, pocket)
    parts = {}
    for side in ("right", "left"):
        frame = mirror(pocket) if side == "left" else pocket
        shape = reversed_stamp(shoe, side, pocket=frame)
        parts[side] = dict(frame=frame, shape=shape,
                           stamp=to_mesh(build_stamp(shape, pocket, rocker)),
                           base=to_mesh(build_base(pocket, side, rocker)))
    return pocket, rocker, parts


def _section(m, z):
    path = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    planar, _ = path.to_2D(to_2D=np.eye(4))
    return planar.polygons_full


@pytest.mark.parametrize("side", ["right", "left"])
def test_stamp_follows_its_own_foots_outline(real, side):
    """The left stamp was once checked and clipped against the right base outline."""
    pocket, rocker, parts = real
    p = parts[side]
    assert rule_report(p["shape"], p["frame"].buffer(P.wall)) == []
    outer = p["frame"].buffer(P.wall, join_style=1).buffer(0.05)
    for z in (-P.stamp_total + 0.1, -P.carrier - 0.1, -P.carrier + 0.1):
        assert outer.contains(unary_union(_section(p["stamp"], z))), f"{side} stamp passes its base outline at z={z}"


def test_left_footprint_is_the_mirror_of_the_right(real):
    _, _, parts = real
    r = unary_union(_section(parts["right"]["stamp"], -P.carrier + 0.1))
    l = unary_union(_section(parts["left"]["stamp"], -P.carrier + 0.1))
    assert mirror(r).symmetric_difference(l).area < 0.02 * l.area


@pytest.mark.parametrize("side", ["right", "left"])
def test_holes_of_base_and_stamp_line_up(real, side):
    """Looking down each hole centre: nothing in the base (the bolt passes), and the stamp's bore is open to its bottom."""
    pocket, rocker, parts = real
    p = parts[side]
    holes = bolt_pattern(p["frame"])
    assert len(holes) == 4
    for (x, y), z0 in zip(holes, hole_bottoms(p["frame"], rocker)):
        assert len(p["base"].ray.intersects_location([[x, y, 80.0]], [[0, 0, -1]])[0]) == 0, (x, y)
        hits = p["stamp"].ray.intersects_location([[x, y, 80.0]], [[0, 0, -1]])[0]
        assert hits[:, 2].max() == pytest.approx(z0, abs=0.05), (x, y)         # first thing down the bore is its floor
    # and the holes sit on the pocket midline either way: the pairs are 50 mm apart
    assert abs(holes[0][1] - holes[1][1]) == pytest.approx(P.bolt_spacing_y)


@pytest.mark.parametrize("side", ["right", "left"])
def test_chosen_bolts_pass_the_nut_and_stay_inside_the_stamp(real, side):
    pocket, rocker, parts = real
    frame = parts[side]["frame"]
    lengths = bolt_lengths(frame, rocker)
    assert len(lengths) == 4 and all(L in BOLT_LENGTHS for L in lengths)
    for (x, _), L in zip(bolt_pattern(frame), lengths):
        tip = floor_top_at(rocker, x) - L
        assert tip <= NUT_FAR_FACE - TIP_PAST_NUT + 1e-9        # past the nut by at least 1 mm
        assert tip >= GROUND_Z + TIP_ABOVE_GROUND               # at least 3 mm inside the stamp
        shorter = [s for s in BOLT_LENGTHS if s < L]
        if shorter:                                             # and it is the shortest that does
            assert floor_top_at(rocker, x) - max(shorter) > NUT_FAR_FACE - TIP_PAST_NUT
    print(side, "bolt lengths", lengths)


def test_floor_at_the_holes_is_thicker_than_flat(real):
    pocket, rocker, _ = real
    tops = [floor_top_at(rocker, x) for x, _ in bolt_pattern(pocket)]
    assert tops[0] > P.floor + 1 and tops[2] > tops[0]          # heel about 9.3, ball about 12.5


@pytest.mark.parametrize("side", ["right", "left"])
def test_ground_face_is_solid_under_every_hole(real, side):
    """Blind holes: a ray up from below meets the ground face (lug top at -25, or a groove floor 4 mm up), never the bore."""
    pocket, rocker, parts = real
    p = parts[side]
    for (x, y), z0 in zip(bolt_pattern(p["frame"]), hole_bottoms(p["frame"], rocker)):
        hits = p["stamp"].ray.intersects_location([[x, y, -30.0]], [[0, 0, 1]])[0]
        first = hits[:, 2].min()
        assert first <= -P.stamp_total + p["shape"].lug_depth + 0.05      # solid at the ground face
        assert first < z0 - 5.0                                           # with real material below the bore
        assert z0 >= GROUND_Z + TIP_ABOVE_GROUND - 1e-9                   # bore never lower than 3 mm above ground


@pytest.mark.parametrize("side", ["right", "left"])
def test_bores_are_open_to_the_bolt_tip_plus_1(real, side):
    pocket, rocker, parts = real
    frame = parts[side]["frame"]
    for (x, _), L, z0 in zip(bolt_pattern(frame), bolt_lengths(frame, rocker), hole_bottoms(frame, rocker)):
        tip = floor_top_at(rocker, x) - L
        assert z0 <= tip - HOLE_PAST_TIP + 1e-9


@pytest.mark.parametrize("side", ["right", "left"])
def test_wall_around_each_bore_in_the_relief_is_at_least_3mm(real, side):
    pocket, rocker, parts = real
    p = parts[side]
    worst = 1e9
    for (x, y), z0 in zip(bolt_pattern(p["frame"]), hole_bottoms(p["frame"], rocker)):
        c = Point(x, y)
        for z in np.arange(-P.carrier - 0.3, z0 + 0.05, -0.5):         # the part of the bore that is inside the relief
            for poly in _section(p["stamp"], z):
                ring = [Polygon(r) for r in poly.interiors if Polygon(r).contains(c)]
                if not ring:
                    continue
                others = [poly.exterior] + [r for r in poly.interiors if not Polygon(r).contains(c)]
                worst = min(worst, min(r.distance(c) for r in others) - HOLE_D / 2)
    print(side, f"thinnest wall round a bore inside the relief: {worst:.2f} mm")
    assert worst >= 3.0
