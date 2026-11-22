import numpy as np
import pytest
import trimesh
from shapely.geometry import Polygon

from overshoe.base import SLOT_H, SLOT_LEN
from overshoe.params import P
from overshoe.straps import (HOLE_D, PEG_HEAD_D, PEG_SHANK_D, SLOT_MAX_T, SLOT_MAX_W,
                             STRAP_T, PAD_T, build_coupon, build_keeper, build_peg,
                             build_strap, strap_lengths)
from tests.helpers import to_mesh

TPU_G_PER_CM3 = 1.21


@pytest.fixture(scope="module")
def strap():
    return to_mesh(build_strap("instep", 260.0), 0.05)


@pytest.fixture(scope="module")
def peg():
    return to_mesh(build_peg(), 0.05)


@pytest.fixture(scope="module")
def keeper():
    return to_mesh(build_keeper(), 0.05)


@pytest.fixture(scope="module")
def coupon():
    return to_mesh(build_coupon(), 0.05)


def _loops(mesh, z):
    sec = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    return [Polygon(l[:, :2]) for l in sec.discrete]


def _holes(mesh, z):
    """Closed loops of the cross-section at height z that lie inside another loop."""
    loops = _loops(mesh, z)
    return [a for a in loops if any(b is not a and b.area > a.area and b.contains(a) for b in loops)]


def test_lengths():
    assert strap_lengths == {"instep": 260.0, "heel": 220.0}


def test_slot_clearance_constants():
    assert SLOT_MAX_T <= SLOT_H - 0.4 + 1e-9 and SLOT_MAX_W <= SLOT_LEN - 1.0 + 1e-9
    assert (SLOT_LEN, SLOT_H) == (32.0, 4.0)


@pytest.mark.parametrize("kind", ["instep", "heel"])
def test_strap_dimensions_and_flat(kind):
    m = to_mesh(build_strap(kind, strap_lengths[kind]), 0.05)
    size = m.bounds[1] - m.bounds[0]
    assert m.is_watertight
    assert abs(size[1] - P.strap_width) <= 0.2
    assert abs(size[0] - strap_lengths[kind]) <= 0.2
    assert m.bounds[0][2] == pytest.approx(0.0, abs=1e-6)
    assert size[2] == pytest.approx(STRAP_T + PAD_T, abs=1e-6)


def test_strap_holes_ten_over_last_80(strap):
    holes = _holes(strap, STRAP_T / 2)
    assert len(holes) == 10
    xs = sorted(h.centroid.x for h in holes)
    length = strap.bounds[1][0] - strap.bounds[0][0]
    assert xs[0] >= strap.bounds[0][0] + length - 80.0
    assert np.allclose(np.diff(xs), 8.0, atol=0.05)
    for h in holes:
        assert h.bounds[2] - h.bounds[0] == pytest.approx(HOLE_D, abs=0.1)


def test_strap_pad_is_6_wide_and_1p2_thick(strap):
    thick = strap.vertices[strap.vertices[:, 2] > STRAP_T + 1e-6]
    assert thick[:, 2].max() == pytest.approx(STRAP_T + PAD_T, abs=1e-6)
    assert thick[:, 1].max() - thick[:, 1].min() == pytest.approx(6.0, abs=0.05)


def test_strap_threading_end_fits_slot(strap):
    end = strap.vertices[strap.vertices[:, 0] < strap.bounds[0][0] + 40.0]
    assert end[:, 2].max() <= SLOT_MAX_T
    assert end[:, 1].max() - end[:, 1].min() <= SLOT_MAX_W


def test_peg_head_hole_shank(peg):
    assert peg.is_watertight
    assert PEG_HEAD_D == 5.2 and PEG_SHANK_D == 3.8 and HOLE_D == 4.2
    assert PEG_SHANK_D < HOLE_D < PEG_HEAD_D
    # measured on the mesh: widest peg section above the tab is the head
    top = peg.vertices[peg.vertices[:, 2] > peg.bounds[1][2] - 0.5]
    assert np.ptp(top[:, 1]) == pytest.approx(PEG_HEAD_D, abs=0.15)
    small = [p for p in _loops(peg, STRAP_T + 1.0) if p.area < 30.0]
    assert len(small) == 1
    assert small[0].bounds[2] - small[0].bounds[0] == pytest.approx(PEG_SHANK_D, abs=0.15)


def test_peg_flat_and_tab_threads_slot(peg):
    assert peg.bounds[0][2] == pytest.approx(0.0, abs=1e-6)
    tab = peg.vertices[peg.vertices[:, 0] < peg.bounds[0][0] + 40.0]
    assert tab[:, 2].max() <= SLOT_MAX_T
    assert np.ptp(tab[:, 1]) <= SLOT_MAX_W
    assert np.ptp(peg.vertices[:, 1]) <= SLOT_MAX_W


def test_keeper_inner_opening(keeper):
    assert keeper.is_watertight
    assert keeper.bounds[0][2] == pytest.approx(0.0, abs=1e-6)
    rings = _holes(keeper, keeper.bounds[1][2] / 2)
    assert len(rings) == 1
    b = rings[0].bounds
    assert b[2] - b[0] == pytest.approx(30.6, abs=0.05)
    assert b[3] - b[1] == pytest.approx(3.0, abs=0.05)
    assert 30.0 < 30.6 and 2.4 < 3.0


def test_coupon(coupon):
    assert coupon.is_watertight
    assert coupon.bounds[0][2] == pytest.approx(0.0, abs=1e-6)
    size = coupon.bounds[1] - coupon.bounds[0]
    assert size[0] <= 120.0 and size[1] <= 120.0
    parts = coupon.split(only_watertight=False)
    assert len(parts) == 3
    grams = coupon.volume / 1000.0 * TPU_G_PER_CM3
    print(f"coupon estimate {grams:.1f} g, volume {coupon.volume/1000:.2f} cm3")
    assert grams < 15.0


def test_coupon_contents(coupon):
    strap_piece = max(coupon.split(only_watertight=False), key=lambda p: np.ptp(p.vertices[:, 0]) * np.ptp(p.vertices[:, 1]) if abs(np.ptp(p.vertices[:, 0]) - 60) < 0.2 else 0)
    assert np.ptp(strap_piece.vertices[:, 0]) == pytest.approx(60.0, abs=0.2)
    assert len(_holes(strap_piece, STRAP_T / 2)) >= 3
    # slot test block: exactly the base's slot, 4 mm thick
    block = [p for p in coupon.split(only_watertight=False)
             if abs(np.ptp(p.vertices[:, 0]) - 40.0) < 0.2]
    assert len(block) == 1
    assert np.ptp(block[0].vertices[:, 2]) == pytest.approx(P.wall, abs=1e-6)
    slots = _holes(block[0], P.wall / 2)
    assert len(slots) == 1
    b = slots[0].bounds
    assert (b[2] - b[0], b[3] - b[1]) == pytest.approx((SLOT_LEN, SLOT_H), abs=0.05)
