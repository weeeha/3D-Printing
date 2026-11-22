import numpy as np
import pytest

from overshoe.base import SLOTS, build_base, build_toe_spacer, rocker_in_pocket
from overshoe.bolts import bolt_pattern
from overshoe.outline import (bed_fit, load_outline, load_rocker, mirror,
                              placeholder_outline, pocket_outline)
from overshoe.params import P
from tests.helpers import to_mesh

CHELSEA = "inputs/vessi-chelsea-10.json"
ROCKER = [(-140.0, 9.0), (-40.0, 0.0), (130.0, 27.0)]   # already in the pocket frame


@pytest.fixture(scope="module")
def pocket():
    return pocket_outline([placeholder_outline()])


@pytest.fixture(scope="module")
def flat(pocket):
    return to_mesh(build_base(pocket, "right"))


@pytest.fixture(scope="module")
def rocked(pocket):
    return to_mesh(build_base(pocket, "right", ROCKER))


def first_hit_z(mesh, x, y, z0=100.0):
    hits, _, _ = mesh.ray.intersects_location([(x, y, z0)], [(0, 0, -1)])
    return None if len(hits) == 0 else float(hits[:, 2].max())


def test_base_watertight_and_heights(flat):
    assert flat.is_watertight
    assert flat.bounds[1][2] == pytest.approx(P.floor + P.heel_cup, abs=0.2)


def test_base_spans_the_whole_footprint(pocket, flat):
    fx0, fy0, fx1, fy1 = pocket.buffer(P.wall).bounds
    (mx0, my0, _), (mx1, my1, _) = flat.bounds
    assert (mx0, mx1) == pytest.approx((fx0, fx1), abs=0.3)
    assert (my0, my1) == pytest.approx((fy0, fy1), abs=0.3)


def test_height_with_rocker_is_measured_from_footbed(rocked):
    assert rocked.is_watertight
    assert rocked.bounds[1][2] == pytest.approx(P.floor + 9.0 + P.heel_cup, abs=0.5)


def test_footbed_follows_rocker(rocked):
    for x, rz in [(-40.0, 0.0), (130.0, 27.0), (-140.0, 9.0)]:
        z = first_hit_z(rocked, x, 15.0)
        assert z == pytest.approx(P.floor + rz, abs=0.5), (x, z)


def test_floor_top_is_flat_over_bolt_heads(pocket, flat):
    for x, y in bolt_pattern(pocket):
        z = first_hit_z(flat, x, y + 4.0)   # inside head radius, outside shank
        assert z is not None and z <= P.floor - 0.5
        assert first_hit_z(flat, x, y + 7.0) == pytest.approx(P.floor, abs=0.05)


def test_countersink_follows_local_footbed(pocket, rocked):
    xs, zs = [r[0] for r in ROCKER], [r[1] for r in ROCKER]
    for x, y in bolt_pattern(pocket):
        local = P.floor + float(np.interp(x, xs, zs))
        assert first_hit_z(rocked, x, y + 4.0) <= local - 0.5   # recessed, never proud


def test_four_through_holes(pocket, flat):
    for x, y in bolt_pattern(pocket):
        hits, _, _ = flat.ray.intersects_location([(x, y, -1.0)], [(0, 0, 1)])
        assert len(hits) == 0, (x, y)
    x, y = bolt_pattern(pocket)[0]
    hits, _, _ = flat.ray.intersects_location([(x, y + 10, -1.0)], [(0, 0, 1)])
    assert len(hits) > 0 and hits[:, 2].min() == pytest.approx(0.0, abs=0.01)


def test_strap_slots_cut_both_walls(pocket, flat):
    assert set(SLOTS) == {"instep", "heel"}
    minx, _, maxx, _ = pocket.bounds
    for name, (frac, zc) in SLOTS.items():
        x = minx + frac * (maxx - minx)
        hits, _, _ = flat.ray.intersects_location([(x, -90.0, zc)], [(0, 1, 0)])
        assert len(hits) == 0, name                    # passes through both walls
        hits, _, _ = flat.ray.intersects_location([(x, -90.0, zc + 7.0)], [(0, 1, 0)])
        assert len(hits) >= 2, name                    # wall stands above the slot


def test_left_base_is_mirror_of_right(pocket, flat):
    left = to_mesh(build_base(pocket, "left"))
    assert left.is_watertight
    assert left.volume == pytest.approx(flat.volume, rel=0.01)
    for x, y in bolt_pattern(mirror(pocket)):
        assert first_hit_z(left, x, y + 4.0) <= P.floor - 0.5


def test_toe_spacer_leaves_at_most_clearance():
    big, small = placeholder_outline(305, 112), placeholder_outline(296, 108)
    pk = pocket_outline([big, small])
    spacer = build_toe_spacer(pk, small)
    assert spacer is not None
    m = to_mesh(spacer)
    assert m.is_watertight
    tip = pk.bounds[0] + P.clearance + (small.bounds[2] - small.bounds[0])   # heel-aligned small toe tip
    hits, _, _ = m.ray.intersects_location([(tip, 0.0, 5.0)], [(1, 0, 0)])
    assert len(hits) >= 1
    assert hits[:, 0].min() - tip <= P.clearance + 0.2
    assert m.bounds[1][0] == pytest.approx(pk.bounds[2], abs=0.3)
    assert build_toe_spacer(pk, big) is None


def test_rocker_in_pocket_puts_flat_zone_inside_pocket():
    shoe = load_outline(CHELSEA)
    rocker = load_rocker(CHELSEA)
    pk = pocket_outline([shoe])
    mapped = rocker_in_pocket(rocker, shoe, pk)
    minx, _, maxx, _ = pk.bounds
    zmin = min(z for _, z in mapped)
    flat_x = [x for x, z in mapped if z - zmin < 0.5]
    assert flat_x and min(flat_x) > minx and max(flat_x) < maxx
    assert mapped[0][0] == pytest.approx(rocker[0][0] - shoe.bounds[0] + minx + P.clearance)


def test_real_chelsea_right_base_with_rocker():
    shoe = load_outline(CHELSEA)
    pk = pocket_outline([shoe])
    rocker = rocker_in_pocket(load_rocker(CHELSEA), shoe, pk)
    m = to_mesh(build_base(pk, "right", rocker))
    assert m.is_watertight
    fits, angle = bed_fit(pk.buffer(P.wall), P.p1s_bed)
    print(f"Chelsea base on P1S: fits={fits} angle={angle:.1f}")
    assert fits, f"base does not fit the P1S at {angle:.1f} deg"
