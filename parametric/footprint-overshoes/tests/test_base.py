import numpy as np
import pytest
from shapely.geometry import LineString

from overshoe.base import (HEEL_ZONE, SLOTS, TOE_ZONE, bolt_lengths, build_base, build_toe_spacer,
                           floor_top_at, rocker_in_pocket)
from overshoe.bolts import BOLT_LENGTHS, bolt_pattern
from overshoe.outline import (bed_fit, load_outline, load_rocker, mirror,
                              placeholder_outline, pocket_outline)
from overshoe.params import P
from tests.helpers import to_mesh

CHELSEA = "inputs/vessi-chelsea-10.json"
ROCKER = [(-140.0, 9.0), (-40.0, 0.0), (60.0, 0.0), (130.0, 27.0)]   # pocket frame; flat under the ball like the real scan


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
        assert first_hit_z(rocked, x, y + 7.0) == pytest.approx(local, abs=0.3)   # rim = local footbed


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
    for name, (frac, above) in SLOTS.items():
        x = minx + frac * (maxx - minx)
        zc = P.floor + above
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
    hits, _, _ = m.ray.intersects_location([(tip, 0.0, P.floor + 5.0)], [(1, 0, 0)])
    assert len(hits) >= 1
    assert hits[:, 0].min() - tip <= P.clearance + 0.2
    assert m.bounds[1][0] == pytest.approx(pk.bounds[2], abs=0.3)
    assert m.bounds[0][2] == pytest.approx(P.floor, abs=0.01)                       # sits on the footbed
    assert m.bounds[1][2] == pytest.approx(P.floor + P.toe_bumper, abs=0.01)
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
    assert fits, f"base does not fit the P1S at {angle:.1f} deg"


def _spacer_pair():
    big, small = placeholder_outline(305, 112), placeholder_outline(296, 108)
    return pocket_outline([big, small]), small


def test_wall_top_above_local_footbed(pocket, flat):
    minx, _, maxx, _ = pocket.bounds
    L = maxx - minx
    def top_at(f):
        x = minx + f * L
        chord = pocket.buffer(P.wall).intersection(LineString([(x, -90), (x, 90)]))
        y = chord.bounds[1] + 1.5
        return first_hit_z(flat, x, y) - P.floor
    assert top_at(0.002) == pytest.approx(P.heel_cup, abs=0.5)
    assert top_at(0.5) == pytest.approx(26.1, abs=1.0)
    assert top_at(0.99) == pytest.approx(P.toe_bumper, abs=0.5)


def _wall_h(f):
    return float(np.interp(f, [HEEL_ZONE, 1 - TOE_ZONE], [P.heel_cup, P.toe_bumper]))


def test_slots_midway_between_footbed_and_wall_top():
    for frac, above in SLOTS.values():
        assert 6.0 <= above <= _wall_h(frac) - 6.0
        assert abs(above - _wall_h(frac) / 2) <= 2.5


STEEP = [(-145.0, 20.0), (-85.0, 0.0), (-25.0, 0.0), (0.0, 0.0), (40.0, 0.0), (145.0, 35.0)]   # heel 20, flat 60+, toe 35


def test_steep_rocker_builds_with_slots_in_the_wall(pocket):
    m = to_mesh(build_base(pocket, "right", STEEP))
    assert m.is_watertight
    minx, _, maxx, _ = pocket.bounds
    xs, zs = [r[0] for r in STEEP], [r[1] for r in STEEP]
    for name, (frac, above) in SLOTS.items():
        x = minx + frac * (maxx - minx)
        zc = P.floor + float(np.interp(x, xs, zs)) + above
        hits, _, _ = m.ray.intersects_location([(x, -90.0, zc)], [(0, 1, 0)])
        assert len(hits) == 0, name                                   # slot open through both walls
        hits, _, _ = m.ray.intersects_location([(x, -90.0, zc + 5.0)], [(0, 1, 0)])
        assert len(hits) >= 2, name                                   # wall above the slot
        hits, _, _ = m.ray.intersects_location([(x, -90.0, zc - 5.0)], [(0, 1, 0)])
        assert len(hits) >= 2, name                                   # and below it


def test_toe_spacer_follows_footbed_with_rocker():
    shoe = load_outline(CHELSEA)
    small = placeholder_outline(270, 100)   # shorter than the Chelsea, so a spacer is needed
    pk = pocket_outline([shoe])
    r = rocker_in_pocket(load_rocker(CHELSEA), shoe, pk)
    sp = build_toe_spacer(pk, small, r)
    assert sp is not None
    m = to_mesh(sp)
    assert m.is_watertight
    xs = [p[0] for p in r]; zs = [p[1] for p in r]
    x0, x1 = m.bounds[0][0], m.bounds[1][0]
    for x in np.linspace(x0 + 3, x1 - 3, 3):
        hits, _, _ = m.ray.intersects_location([(x, 0.0, -50.0)], [(0, 0, 1)])
        want = P.floor + float(np.interp(x, xs, zs) - min(zs))
        assert hits[:, 2].min() == pytest.approx(want, abs=0.5), x
        assert hits[:, 2].max() - hits[:, 2].min() == pytest.approx(P.toe_bumper, abs=0.5)


def test_bolt_lengths_rocker_thickens_the_floor_so_longer_bolts(pocket):
    flat = bolt_lengths(pocket)
    assert flat == [16.0] * 4
    steep = bolt_lengths(pocket, [(-140.0, 9.0), (-40.0, 0.0), (60.0, 0.0), (130.0, 27.0)])
    assert all(L in BOLT_LENGTHS for L in steep) and max(steep) >= max(flat)
    xs = [x for x, _ in bolt_pattern(pocket)]
    for x, L in zip(xs, steep):
        tip = floor_top_at([(-140.0, 9.0), (-40.0, 0.0), (60.0, 0.0), (130.0, 27.0)], x) - L
        assert -22.0 <= tip <= -7.2


def test_bolt_lengths_refuses_a_floor_too_thick_for_any_bolt(pocket):
    with pytest.raises(ValueError, match="no standard M5 length"):
        bolt_lengths(pocket, [(-300.0, 40.0), (300.0, 0.0)])
