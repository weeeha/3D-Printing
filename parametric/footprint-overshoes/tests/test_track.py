import math

import numpy as np
import pytest
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union

from overshoe.outline import placeholder_outline, pocket_outline
from overshoe.params import P
from overshoe.track import TrackShape, build_track
from tests.helpers import to_mesh

OUTER = pocket_outline([placeholder_outline()]).buffer(P.wall)
CX, CY = OUTER.centroid.x, OUTER.centroid.y
GROUND = -P.relief


def shape(*polys, overhang=0.0, **kw):
    return TrackShape("t", "right", MultiPolygon(list(polys)), MultiPolygon(), overhang, **kw)


def section(m, z):
    path = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    planar, _ = path.to_2D(to_2D=np.eye(4))
    return planar.polygons_full


SIMPLE_PAD = shape(box(CX - 60, CY - 40, CX + 60, CY + 40))
TIP = Polygon([(0, -7), (40, -1.5), (40, 1.5), (0, 7)])
THIN_TIP = TrackShape("t", "right", MultiPolygon([unary_union([
    box(CX - 80, CY - 25, CX - 20, CY + 25),
    Polygon([(CX - 20 + x, CY + y) for x, y in TIP.exterior.coords])])]),
    MultiPolygon([Polygon([(CX - 20 + x, CY + y) for x, y in TIP.exterior.coords])]), 0.0)
TWO_PADS_6MM_APART = shape(box(CX - 80, CY - 30, CX - 3, CY + 30), box(CX + 3, CY - 30, CX + 80, CY + 30))


@pytest.fixture(scope="module")
def pad_mesh():
    return to_mesh_track(SIMPLE_PAD)


def to_mesh_track(s):
    return build_track(s, OUTER)


def test_track_is_a_watertight_trimesh(pad_mesh):
    import trimesh
    assert isinstance(pad_mesh, trimesh.Trimesh)
    assert pad_mesh.is_watertight and pad_mesh.volume > 0


def test_ground_face_matches_relief(pad_mesh):
    area = sum(p.area for p in section(pad_mesh, GROUND + 0.1))
    assert area == pytest.approx(SIMPLE_PAD.relief.area, rel=0.02)
    assert pad_mesh.bounds[0][2] == pytest.approx(GROUND, abs=0.05)


def test_track_top_is_at_floor_bottom(pad_mesh):
    assert pad_mesh.bounds[1][2] == pytest.approx(0.5, abs=0.05)


def test_thin_tip_keeps_ground_width():
    m = build_track(THIN_TIP, OUTER)
    assert m.is_watertight
    polys = section(m, GROUND + 0.1)
    tip = [p.intersection(box(CX + 15 - 20, -1e3, CX + 20 - 20, 1e3)) for p in polys]
    ys = [b for t in tip if not t.is_empty for b in (t.bounds[1], t.bounds[3])]
    assert max(ys) - min(ys) >= 2.9


def test_draft_widens_upward(pad_mesh):
    bottom = section(pad_mesh, GROUND + 0.1)
    top = section(pad_mesh, -0.1)
    b = max(bottom, key=lambda p: p.area).bounds
    t = max(top, key=lambda p: p.area).bounds
    grow = ((t[2] - t[0]) - (b[2] - b[0])) / 2
    assert grow == pytest.approx(math.tan(math.radians(P.draft_deg)) * P.relief, abs=1.0)


def test_build_track_refuses_rule_violation():
    with pytest.raises(ValueError, match="gap"):
        build_track(TWO_PADS_6MM_APART, OUTER)


def test_footprint_inside_sole_outer(pad_mesh):
    fp = unary_union([p for z in (GROUND + 0.1, -0.1, 0.4) for p in section(pad_mesh, z)])
    assert OUTER.buffer(0.05).contains(fp)


def test_relief_touching_outer_is_clipped_but_keeps_bottom():
    pad = box(CX - 60, OUTER.bounds[1], CX + 60, OUTER.bounds[1] + 60).intersection(OUTER.buffer(-0.2))
    m = build_track(shape(pad), OUTER)
    assert m.is_watertight
    fp = unary_union([p for z in (GROUND + 0.1, -0.1, 0.4) for p in section(m, z)])
    assert OUTER.buffer(0.05).contains(fp)
    assert sum(p.area for p in section(m, GROUND + 0.1)) == pytest.approx(pad.area, rel=0.02)


def test_overhang_toe_reaches_past_outer():
    x1 = OUTER.bounds[2]
    toe = box(x1 - 60, -20, x1 + 30, 20)
    sh = shape(unary_union([toe, box(CX - 40, -30, x1 - 60, 30)]), overhang=40.0)
    m = build_track(sh, OUTER)
    assert m.is_watertight
    ground = unary_union(section(m, GROUND + 0.1))
    assert ground.bounds[2] - x1 == pytest.approx(30.0, abs=1.0)


def test_lug_grooves_cut_to_lug_depth():
    groove = box(CX - 40, CY - 25, CX - 30, CY + 25)
    pad = box(CX - 60, CY - 40, CX + 60, CY + 40)
    sh = TrackShape("t", "right", MultiPolygon([pad]), MultiPolygon(), 0.0, lug_depth=4.0,
                    grooves=MultiPolygon([groove]))
    m = build_track(sh, OUTER)
    assert m.is_watertight

    def first_hit_z(x, y):
        loc, _, _ = m.ray.intersects_location([[x, y, -30.0]], [[0, 0, 1]])
        return min(l[2] for l in loc)

    assert first_hit_z(CX - 35, CY) == pytest.approx(-13.0, abs=0.2)   # groove floor
    assert first_hit_z(CX + 20, CY) == pytest.approx(-17.0, abs=0.2)   # lug top


L_SHAPE = Polygon([(0, 0), (60, 0), (60, 20), (20, 20), (20, 60), (0, 60)])


@pytest.mark.parametrize("force_steps", [False, True])
def test_concave_draft_is_watertight_with_matching_bottom(monkeypatch, force_steps):
    from overshoe import track as T
    if force_steps:
        monkeypatch.setattr(T, "_loft", lambda *a, **k: None)
    m = to_mesh(T._drafted(L_SHAPE, -P.relief, P.relief))
    assert m.is_watertight
    bottom = sum(p.area for p in section(m, -P.relief + 0.1))
    assert bottom == pytest.approx(L_SHAPE.area, rel=0.05)
    top = sum(p.area for p in section(m, -0.1))
    assert top > bottom * 1.3


def test_prism_ignores_repeated_vertices():
    from shapely.geometry import Polygon
    from overshoe.track import _prism
    poly = Polygon([(0, 0), (10, 0), (10, 1e-14), (10, 10), (0, 10)])    # a 1e-14 mm edge
    assert _prism(poly, 0.0, 2.0).val().Volume() == pytest.approx(200.0, rel=1e-6)
