from pathlib import Path

import pytest
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from overshoe.outline import load_outline, mirror, pocket_outline, turn_180
from overshoe.params import P
from overshoe.rules import rule_report
from overshoe.shapes.reversed import reversed_stamp
from overshoe.stamp import build_stamp
from overshoe.bolts import bolt_pattern, holes_supported
from overshoe.stamp import carrier_outline
from tests.helpers import arch_side, to_mesh, toe_direction

BIG = box(-500, -500, 500, 500)        # a pocket that clips nothing
HERE = Path(__file__).parent
ROOT = HERE.parent


def _asym_right():
    """The x-symmetric fixture with its toe end widened 15%: toe at +X, arch notch on +Y."""
    base = load_outline(HERE / "fixtures" / "asym_sole.json")
    taper = lambda x, y: (x, y * (1 + 0.15 * x / 100.0))
    return Polygon([taper(x, y) for x, y in base.exterior.coords])


ASYM_RIGHT = _asym_right()
CHELSEA = load_outline(ROOT / "inputs" / "vessi-chelsea-10.json")


def test_helpers_read_the_inputs():
    for sole in (ASYM_RIGHT, CHELSEA):
        assert toe_direction(sole) == +1
        assert arch_side(sole) == +1
        assert toe_direction(mirror(sole)) == +1 and arch_side(mirror(sole)) == -1


@pytest.mark.parametrize("sole", [ASYM_RIGHT, CHELSEA], ids=["fixture", "chelsea"])
def test_reversed_right_carries_left_sole_turned(sole):
    s = reversed_stamp(sole, "right", pocket=BIG)
    assert toe_direction(s.relief) == -1
    assert arch_side(s.relief) == +1
    # it IS the left sole turned: same shape as turn_180(mirror(sole)) inset 2 mm
    expect = turn_180(mirror(sole)).buffer(-2)
    got = unary_union(s.relief)
    assert got.area == pytest.approx(expect.area, rel=0.01)
    # same shape up to the recentring translation: compare after moving centroids together
    from shapely import affinity
    moved = affinity.translate(expect, got.centroid.x - expect.centroid.x, got.centroid.y - expect.centroid.y)
    assert got.symmetric_difference(moved).area < 0.01 * expect.area


@pytest.mark.parametrize("sole", [ASYM_RIGHT, CHELSEA], ids=["fixture", "chelsea"])
def test_reversed_left_is_turned_right_sole(sole):
    s = reversed_stamp(sole, "left", pocket=BIG)
    assert toe_direction(s.relief) == -1
    assert arch_side(s.relief) == -1


@pytest.mark.parametrize("sole", [ASYM_RIGHT, CHELSEA], ids=["fixture", "chelsea"])
def test_reversed_left_is_mirror_of_right(sole):
    r, l = reversed_stamp(sole, "right", pocket=BIG), reversed_stamp(sole, "left", pocket=BIG)
    assert mirror(unary_union(r.relief)).symmetric_difference(unary_union(l.relief)).area < 1.0


def test_stamp_fields():
    s = reversed_stamp(ASYM_RIGHT, "right", pocket=BIG)
    assert s.name == "reversed" and s.side == "right"
    assert s.may_overhang == 0 and s.lug_depth == 4.0
    assert s.claws.is_empty and not s.grooves.is_empty


@pytest.mark.parametrize("sole", [ASYM_RIGHT, CHELSEA], ids=["fixture", "chelsea"])
def test_lugs_meet_min_size(sole):
    pocket = pocket_outline([sole])
    s = reversed_stamp(sole, "right", pocket=pocket)
    assert rule_report(s, pocket.buffer(P.wall)) == []
    lugs = unary_union(s.relief).difference(unary_union(s.grooves))
    grooves = unary_union(s.grooves)
    for g in (lugs, grooves):
        opened = g.buffer(-1.95, join_style=2).buffer(1.95, join_style=2)
        assert opened.intersection(g).area >= 0.99 * g.area
    # the generated grid is a real tread, not an empty cut
    assert grooves.area > 0.1 * unary_union(s.relief).area
    # a solid 4 mm rim all round
    assert grooves.difference(unary_union(s.relief).buffer(-3.99)).area < 0.5


def test_grooves_chevron_points_to_toe():
    from shapely.geometry import LineString
    s = reversed_stamp(ASYM_RIGHT, "right", pocket=BIG)           # toe at -X
    g = unary_union(s.grooves)
    b = unary_union(s.relief).bounds
    cy = (b[1] + b[3]) / 2          # the chevron apex line

    def centres(y):
        hit = g.intersection(LineString([(-1e3, y), (1e3, y)]))
        return [h.centroid.x for h in getattr(hit, "geoms", [hit]) if not h.is_empty and abs(h.centroid.x) < 40]

    dx = 8.0 * (1 + 0.6 ** 2) ** 0.5            # groove spacing along X
    c0 = centres(cy)
    for y in (cy + 20, cy - 20):
        # 20 mm off the centre line each groove has slid 12 mm toward the heel (+X), none toward the toe
        shift = [(c - c0[0] - 12.0) % dx for c in centres(y)]
        assert all(min(r, dx - r) < 1.0 for r in shift)
        assert all(min((c - c0[0] + 12.0) % dx, dx - (c - c0[0] + 12.0) % dx) > 1.0 for c in centres(y))


def test_given_lugs_are_used():
    from shapely.geometry import box
    s = reversed_stamp(ASYM_RIGHT, "right", pocket=BIG, lugs=[box(-30, -10, 30, 10)])
    lug = unary_union(s.relief).difference(unary_union(s.grooves))
    assert box(-30, -10, 30, 10).symmetric_difference(lug).area < 1.0


@pytest.fixture(scope="module")
def chelsea_stamp():
    import time
    t = time.time()
    pocket = pocket_outline([CHELSEA])
    shape = reversed_stamp(CHELSEA, "right", pocket=pocket)
    solid = build_stamp(shape, pocket)
    m = to_mesh(solid)
    print(f"chelsea reversed stamp built in {time.time() - t:.1f} s")
    return shape, pocket, m


def test_chelsea_stamp_builds_watertight_with_supported_bolts(chelsea_stamp):
    shape, pocket, m = chelsea_stamp
    assert m.is_watertight
    assert m.extents[2] == pytest.approx(P.stamp_total, abs=0.2)
    holes = bolt_pattern(pocket)
    assert holes_supported(carrier_outline(shape, pocket, holes), holes) == []
    assert len(holes) == 4


def test_chelsea_lug_tops_and_groove_floors(chelsea_stamp):
    shape, pocket, m = chelsea_stamp
    g = unary_union(shape.grooves)
    lugs = unary_union(shape.relief).difference(g).buffer(-1.0)
    gp = max(getattr(g, "geoms", [g]), key=lambda p: p.area).buffer(-1.0).representative_point()
    lp = lugs.representative_point()
    for pt, z in ((gp, -P.stamp_total + 4.0), (lp, -P.stamp_total)):
        loc, _, _ = m.ray.intersects_location([[pt.x, pt.y, -30.0]], [[0, 0, 1]])
        assert min(l[2] for l in loc) == pytest.approx(z, abs=0.2)
