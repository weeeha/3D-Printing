import math

import numpy as np
import pytest
from shapely.affinity import rotate, translate
from shapely.geometry import MultiPolygon, Point, Polygon, box
from shapely.ops import nearest_points, unary_union

from overshoe.bolts import bolt_pattern
from overshoe.outline import mirror, placeholder_outline, pocket_outline
from overshoe.params import P
from overshoe.stamp import StampShape, build_stamp, carrier_outline, hole_bottoms
from tests.helpers import to_mesh

POCKET = pocket_outline([placeholder_outline()])
CX, CY = POCKET.centroid.x, POCKET.centroid.y


def shape(*polys, name="t", side="right", overhang=0.0):
    return StampShape(name, side, MultiPolygon(list(polys)), MultiPolygon(), overhang)


SIMPLE_PAD = shape(box(CX - 60, CY - 40, CX + 60, CY + 40))
# a 40 mm toe tapering from 14 mm wide to a 3 mm wide tip, plus a pad it grows from
TIP = Polygon([(0, -7), (40, -1.5), (40, 1.5), (0, 7)])
_TOE = translate(TIP, CX - 20, CY)
THIN_TIP = StampShape("t", "right", MultiPolygon([unary_union([box(CX - 80, CY - 25, CX - 20, CY + 25), _TOE])]),
                      MultiPolygon([_TOE]), 0.0)     # the toe is a claw-like mark, exempt from the pad rule
TWO_PADS_6MM_APART = shape(box(CX - 80, CY - 30, CX - 3, CY + 30), box(CX + 3, CY - 30, CX + 80, CY + 30))
TOES_ONLY = shape(box(CX + 90, CY - 12, CX + 120, CY - 2), box(CX + 90, CY + 12, CX + 120, CY + 22))
NARROW_POCKET = Polygon([(-150, -20), (150, -20), (150, 20), (-150, 20)])


def section(m, z):
    path = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    planar, _ = path.to_2D(to_2D=np.eye(4))   # keep world XY
    return planar.polygons_full


@pytest.fixture(scope="module")
def pad_mesh():
    return to_mesh(build_stamp(SIMPLE_PAD, POCKET))


def test_stamp_height_is_25(pad_mesh):
    assert pad_mesh.extents[2] == pytest.approx(P.stamp_total, abs=0.2)
    assert pad_mesh.bounds[1][2] == pytest.approx(0.0, abs=0.05)
    assert pad_mesh.is_watertight


def test_relief_bottom_face_matches_outline(pad_mesh):
    z = -P.stamp_total + 0.1
    area = sum(p.area for p in section(pad_mesh, z))
    # the four bolt holes of the pad are inside it, so allow for them
    holes = sum(Point(h).buffer(2.75).intersection(SIMPLE_PAD.relief).area for h in bolt_pattern(POCKET))
    assert area == pytest.approx(SIMPLE_PAD.relief.area - holes, rel=0.02)


def test_thin_tip_keeps_ground_width():
    m = to_mesh(build_stamp(THIN_TIP, POCKET))
    assert m.is_watertight
    polys = section(m, -P.stamp_total + 0.1)
    tip = [p.intersection(box(CX + 15, -1e3, CX + 20, 1e3)) for p in polys]
    ys = [b for t in tip if not t.is_empty for b in (t.bounds[1], t.bounds[3])]
    assert max(ys) - min(ys) >= 2.9


def test_draft_widens_upward(pad_mesh):
    bottom = section(pad_mesh, -P.stamp_total + 0.1)
    top = section(pad_mesh, -P.carrier - 0.1)
    b = max(bottom, key=lambda p: p.area).bounds
    t = max(top, key=lambda p: p.area).bounds
    grow = ((t[2] - t[0]) - (b[2] - b[0])) / 2
    assert grow == pytest.approx(math.tan(math.radians(P.draft_deg)) * P.relief, abs=1.0)
    assert sum(p.area for p in top) > sum(p.area for p in bottom)


def test_build_stamp_refuses_bolt_outside_carrier():
    toes = shape(box(-30, -15, 0, 15), box(60, -15, 90, 15))
    with pytest.raises(ValueError, match="bolt"):
        build_stamp(toes, NARROW_POCKET)


def test_build_stamp_refuses_rule_violation():
    with pytest.raises(ValueError, match="gap"):
        build_stamp(TWO_PADS_6MM_APART, POCKET)


def test_carrier_supports_all_holes():
    holes = bolt_pattern(POCKET)
    c = carrier_outline(SIMPLE_PAD, POCKET, holes)
    assert POCKET.buffer(P.wall).buffer(-2).contains(c.buffer(-1e-6))
    for h in holes:
        assert c.contains(Point(h).buffer(P.bolt / 2 + 6))


def test_left_stamp_uses_mirrored_holes():
    left = StampShape("t", "left", SIMPLE_PAD.relief, MultiPolygon(), 0.0)
    holes = bolt_pattern(mirror(POCKET))
    m = to_mesh(build_stamp(left, POCKET))
    assert m.is_watertight
    for (x, y), z0 in zip(holes, hole_bottoms(mirror(POCKET))):
        # blind bolt hole: a ray down its centre meets only the hole's floor (or nothing, where z0 is below the carrier and no relief is under the hole)
        hits = m.ray.intersects_location([[x, y, 10.0]], [[0, 0, -1]])[0]
        assert len(hits) == 0 or hits[:, 2].max() == pytest.approx(z0, abs=0.05)


def test_flat_floor_bolt_holes_are_blind_and_16mm():
    from overshoe.base import bolt_lengths
    assert bolt_lengths(POCKET) == [16.0] * 4          # flat 8 mm floor: M5x16 as the plan first said
    assert hole_bottoms(POCKET) == pytest.approx([-9.0] * 4)   # tip at -8, hole 1 mm past it


def test_nut_traps_open_to_edge(pad_mesh):
    holes = bolt_pattern(POCKET)
    carrier = carrier_outline(SIMPLE_PAD, POCKET, holes)
    for hx, hy in holes:
        q = nearest_points(Point(hx, hy), carrier.exterior)[1]
        d = np.array([q.x - hx, q.y - hy])
        d /= np.linalg.norm(d)
        z = -4.0
        hits, _, _ = pad_mesh.ray.intersects_location([[hx, hy, z]], [[d[0], d[1], 0.0]])
        assert len(hits) == 0, f"trap at ({hx:.0f},{hy:.0f}) is walled in"
        # while the trap wall exists perpendicular to the slot (hex is ~8.2 wide)
        n = np.array([-d[1], d[0]])
        hits, _, _ = pad_mesh.ray.intersects_location([[hx, hy, z]], [[n[0], n[1], 0.0]])
        assert len(hits) > 0


L_SHAPE = Polygon([(0, 0), (60, 0), (60, 20), (20, 20), (20, 60), (0, 60)])


@pytest.mark.parametrize("force_steps", [False, True])
def test_concave_draft_is_watertight_with_matching_bottom(monkeypatch, force_steps):
    from overshoe import stamp as S
    if force_steps:
        monkeypatch.setattr(S, "_loft", lambda *a, **k: None)
    m = to_mesh(S._drafted(L_SHAPE, -P.stamp_total, P.relief))
    assert m.is_watertight
    bottom = sum(p.area for p in section(m, -P.stamp_total + 0.1))
    assert bottom == pytest.approx(L_SHAPE.area, rel=0.05)     # stepped layers sit 0.5 tan(draft) mm proud
    top = sum(p.area for p in section(m, -P.stamp_total + P.relief - 0.1))
    assert top > bottom * 1.3


def _footprint(m):
    return unary_union([p for z in (-P.stamp_total + 0.1, -P.carrier - 0.1, -P.carrier + 0.1)
                        for p in section(m, z)])


def test_stamp_fits_within_outer(pad_mesh):
    outer = POCKET.buffer(P.wall)
    assert outer.buffer(0.05).contains(_footprint(pad_mesh))


def _edge_pad(outer):
    # a pad whose edge lies 0.2 mm inside the base outline
    return shape(box(CX - 60, outer.bounds[1], CX + 60, outer.bounds[1] + 60).intersection(outer.buffer(-0.2)))


def test_relief_touching_outer_is_clipped_but_keeps_bottom():
    outer = POCKET.buffer(P.wall)
    edge_pad = _edge_pad(outer)
    # relief edge sits 0.2 mm inside outer; the drafted top would pass it by ~3.6 mm
    assert outer.buffer(0.05).contains(edge_pad.relief)
    m = to_mesh(build_stamp(edge_pad, POCKET))
    assert m.is_watertight
    assert outer.buffer(0.05).contains(_footprint(m))
    holes = sum(Point(h).buffer(2.75).intersection(edge_pad.relief).area for h in bolt_pattern(POCKET))
    bottom = sum(p.area for p in section(m, -P.stamp_total + 0.1))
    assert bottom == pytest.approx(edge_pad.relief.area - holes, rel=0.02)


def test_nothing_above_relief_outside_carrier():
    outer = POCKET.buffer(P.wall)
    edge_pad = _edge_pad(outer)
    carrier = carrier_outline(edge_pad, POCKET, bolt_pattern(POCKET))
    m = to_mesh(build_stamp(edge_pad, POCKET))
    assert carrier.buffer(0.1).contains(unary_union(section(m, -P.carrier + 0.1)))


def test_overhang_toe_reaches_past_outer():
    outer = POCKET.buffer(P.wall)
    x1 = outer.bounds[2]
    toe = box(x1 - 60, -20, x1 + 30, 20)           # 30 mm past the outer toe, relief spans the bolts' station
    sh = shape(unary_union([toe, box(CX - 40, -30, x1 - 60, 30)]), overhang=40.0)
    m = to_mesh(build_stamp(sh, POCKET))
    assert m.is_watertight
    ground = unary_union(section(m, -P.stamp_total + 0.1))
    assert ground.bounds[2] - x1 == pytest.approx(30.0, abs=1.0)


def test_nut_trap_dimensions(pad_mesh):
    holes = bolt_pattern(POCKET)
    carrier = carrier_outline(SIMPLE_PAD, POCKET, holes)
    for hx, hy in holes:
        q = nearest_points(Point(hx, hy), carrier.exterior)[1]
        d = np.array([q.x - hx, q.y - hy])
        d /= np.linalg.norm(d)
        n = np.array([-d[1], d[0]])
        o = [[hx, hy, -4.0]] * 2
        loc, ray, _ = pad_mesh.ray.intersects_location(o, [[*n, 0], [*-n, 0]])
        dist = {i: min(np.linalg.norm(l[:2] - [hx, hy]) for l, r in zip(loc, ray) if r == i) for i in (0, 1)}
        assert dist[0] + dist[1] == pytest.approx(8.2, abs=0.2)           # across flats
        # vertical rays from beside the hole (inside the trap, outside the O5.5 hole)
        p = np.array([hx, hy]) + 3.5 * n
        loc, _, _ = pad_mesh.ray.intersects_location([[*p, -4.0]] * 2, [[0, 0, 1], [0, 0, -1]])
        zs = sorted(l[2] for l in loc)
        up = min(z for z in zs if z > -4.0)
        down = max(z for z in zs if z < -4.0)
        assert up - down == pytest.approx(4.4, abs=0.2)
        assert (up + down) / 2 == pytest.approx(-4.0, abs=0.2)


def test_lug_grooves_cut_to_lug_depth():
    # one 10 x 60 groove through the middle of a pad, 4 mm deep
    groove = box(CX - 40, CY - 25, CX - 30, CY + 25)
    pad = box(CX - 60, CY - 40, CX + 60, CY + 40)
    sh = StampShape("t", "right", MultiPolygon([pad]), MultiPolygon(), 0.0, lug_depth=4.0,
                    grooves=MultiPolygon([groove]))
    m = to_mesh(build_stamp(sh, POCKET))
    assert m.is_watertight

    def first_hit_z(x, y):
        loc, _, _ = m.ray.intersects_location([[x, y, -30.0]], [[0, 0, 1]])
        return min(l[2] for l in loc)

    assert first_hit_z(CX - 35, CY) == pytest.approx(-P.stamp_total + 4.0, abs=0.2)   # groove floor
    assert first_hit_z(CX + 20, CY) == pytest.approx(-P.stamp_total, abs=0.2)         # lug top
