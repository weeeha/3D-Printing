import numpy as np
import pytest
from shapely.geometry import Polygon

from overshoe.base import SLOT_H, SLOT_LEN
from overshoe.params import P
from overshoe.straps import (BLOCK_L, FOLD, HOLE_D, KEEPER_IN, PAD_T, PEG_HEAD_D, PEG_HEAD_H,
                             PEG_SHANK_D, PEG_SHANK_H, SHOE_FACE, SLOT_MAX_T, SLOT_MAX_W,
                             STRAP_T, THREAD_END, LUMP_MARGIN, lump_thickness, BODY_PEG_X, FOLD_FACE, TIP_HOLE_X, build_coupon, build_keeper,
                             build_peg, build_strap, strap_lengths)
from tests.helpers import to_mesh

TPU_G_PER_CM3 = 1.21
PEG_TOTAL = STRAP_T + PEG_SHANK_H + PEG_HEAD_H        # 7.0, a peg standing on the strap
PADS = {"instep": (50.0, 150.0), "heel": (50.0, 120.0)}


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


def _check_anchor(mesh):
    """Tip is plain flat tape with a hole; the body peg stands FOLD away on the face the tip folds back onto.
    The pegged lump (two tape layers plus the head above the tip) must be thicker than the slot."""
    x0 = mesh.bounds[0][0]
    yc = (mesh.bounds[0][1] + mesh.bounds[1][1]) / 2
    head = mesh.vertices[(mesh.vertices[:, 2] > STRAP_T + PEG_SHANK_H + 0.5) & (mesh.vertices[:, 0] < x0 + THREAD_END)]
    assert head[:, 2].max() == pytest.approx(PEG_TOTAL, abs=1e-6)     # head stands on +Z
    assert np.ptp(head[:, 0]) == pytest.approx(PEG_HEAD_D, abs=0.15)
    peg_x = (head[:, 0].max() + head[:, 0].min()) / 2
    near = [h for h in _holes(mesh, STRAP_T / 2) if h.centroid.x < peg_x]
    assert len(near) == 1
    tip = near[0]
    assert peg_x - tip.centroid.x == pytest.approx(FOLD, abs=0.5)
    assert peg_x - tip.centroid.x == pytest.approx(2 * (P.wall + 3.0), abs=0.5)
    assert tip.centroid.x - x0 == pytest.approx(TIP_HOLE_X, abs=0.1) and peg_x - x0 == pytest.approx(BODY_PEG_X, abs=0.1)
    assert abs(tip.centroid.y - yc) < 0.1 and abs((head[:, 1].max() + head[:, 1].min()) / 2 - yc) < 0.1
    # threading envelope: tip to the start of the body peg's clearance, nothing taller than the slot allows
    env_end = peg_x - PEG_HEAD_D / 2 - 0.1
    assert env_end > TIP_HOLE_X + HOLE_D                           # the envelope covers the tip and its hole
    for x in np.linspace(x0 + 0.5, env_end, 15):                   # cross-sections, since flat faces have few vertices
        sec = mesh.section(plane_origin=[x, 0, 0], plane_normal=[1, 0, 0])
        zmax = sec.vertices[:, 2].max()
        assert zmax <= SLOT_H - 0.4 + 1e-6
        assert zmax == pytest.approx(STRAP_T, abs=1e-6)            # no feature taller than the tape
    assert np.ptp(mesh.vertices[:, 1]) <= SLOT_MAX_W
    # stopper geometry, all measured on the mesh: tape top from a plain cross-section, head top from the peg head
    tape_top = mesh.section(plane_origin=[x0 + 1.0, 0, 0], plane_normal=[1, 0, 0]).vertices[:, 2].max()
    lump = lump_thickness(tape_top, head[:, 2].max())
    assert lump >= SLOT_H + LUMP_MARGIN
    assert head[:, 2].max() - 2 * tape_top > 0.5                   # the head stands clear above the folded tip layer
    assert np.ptp(head[:, 0]) > PEG_SHANK_D + 1.0                  # and overhangs its shank enough to hold the tip hole (4.2)


def test_lengths():
    assert strap_lengths == {"instep": 260.0, "heel": 220.0}


@pytest.mark.parametrize("kind", ["instep", "heel"])
def test_strap_dimensions_and_flat(kind):
    m = to_mesh(build_strap(kind, strap_lengths[kind]), 0.05)
    size = m.bounds[1] - m.bounds[0]
    assert m.is_watertight
    assert abs(size[1] - P.strap_width) <= 0.2
    assert abs(size[0] - strap_lengths[kind]) <= 0.2
    assert m.bounds[0][2] == pytest.approx(0.0, abs=1e-6)
    assert size[2] == pytest.approx(PEG_TOTAL, abs=1e-6)           # tallest feature is the tip peg


def test_strap_holes_ten_with_end_margin(strap):
    length = strap.bounds[1][0] - strap.bounds[0][0]
    holes = [h for h in _holes(strap, STRAP_T / 2) if h.centroid.x > THREAD_END]
    assert len(holes) == 10
    xs = sorted(h.centroid.x for h in holes)
    assert xs[0] >= length - 82.0 and np.allclose(np.diff(xs), 8.0, atol=0.05)
    assert length - (xs[-1] + HOLE_D / 2) >= 6.0 - 0.05            # last hole's edge, from the free end
    for h in holes:
        assert h.bounds[2] - h.bounds[0] == pytest.approx(HOLE_D, abs=0.1)


@pytest.mark.parametrize("kind", ["instep", "heel"])
def test_strap_pad_full_width_on_shoe_face(kind):
    m = to_mesh(build_strap(kind, strap_lengths[kind]), 0.05)
    a, b = PADS[kind]
    mid = (a + b) / 2
    z_in_pad = STRAP_T + PAD_T / 2
    for y in (-14.5, 0.0, 14.5):                                    # whole width, both edges and centre
        assert m.contains([[mid, y, z_in_pad]])[0]
        assert not m.contains([[mid, y, STRAP_T + PAD_T + 0.3]])[0]   # nothing above the pad
    for x in (a - 5.0, b + 5.0):                                    # absent outside the span
        for y in (-14.5, 0.0, 14.5):
            assert not m.contains([[x, y, z_in_pad]])[0]
    pad_top = m.vertices[(m.vertices[:, 0] > a - 0.1) & (m.vertices[:, 0] < b + 0.1)]
    assert pad_top[:, 2].max() == pytest.approx(STRAP_T + PAD_T, abs=1e-6)
    assert np.ptp(pad_top[:, 1]) == pytest.approx(P.strap_width, abs=0.1)


def test_strap_anchor(strap):
    _check_anchor(strap)


def test_peg_tab_anchor_and_main_peg(peg):
    assert peg.is_watertight
    assert peg.bounds[0][2] == pytest.approx(0.0, abs=1e-6)
    assert peg.bounds[1][2] - peg.bounds[0][2] == pytest.approx(PEG_TOTAL, abs=1e-6)
    _check_anchor(peg)
    # main peg: head 5.2 over a 3.8 shank, both measured on the mesh, with a 4.2 strap hole between them
    shanks = [p for p in _loops(peg, STRAP_T + 1.0) if p.area < 30.0]
    assert len(shanks) == 2
    head = [p for p in _loops(peg, STRAP_T + PEG_SHANK_H + 0.5) if p.area < 30.0]
    assert len(head) == 2
    hole = [h for h in _holes(peg, STRAP_T / 2)][0]
    shank_w = shanks[0].bounds[2] - shanks[0].bounds[0]
    head_w = head[0].bounds[2] - head[0].bounds[0]
    hole_w = hole.bounds[2] - hole.bounds[0]
    assert shank_w == pytest.approx(3.8, abs=0.15) and head_w == pytest.approx(5.2, abs=0.15) and hole_w == pytest.approx(4.2, abs=0.1)
    assert shank_w < hole_w < head_w
    assert PEG_SHANK_H > STRAP_T                                     # shank is longer than the strap it passes


def test_keeper_opening_fits_strap_and_tail(keeper):
    assert keeper.is_watertight
    assert keeper.bounds[0][2] == pytest.approx(0.0, abs=1e-6)
    rings = _holes(keeper, keeper.bounds[1][2] / 2)
    assert len(rings) == 1
    b = rings[0].bounds
    assert b[2] - b[0] > P.strap_width and b[2] - b[0] == pytest.approx(P.strap_width + 0.6, abs=0.05)
    assert b[3] - b[1] > 2 * STRAP_T and b[3] - b[1] == pytest.approx(2 * STRAP_T + 0.6, abs=0.05)
    assert (b[2] - b[0], b[3] - b[1]) == pytest.approx(KEEPER_IN, abs=0.05)


def test_coupon(coupon):
    assert coupon.is_watertight
    assert coupon.bounds[0][2] == pytest.approx(0.0, abs=1e-6)
    size = coupon.bounds[1] - coupon.bounds[0]
    assert size[0] <= 120.0 and size[1] <= 120.0
    assert size[2] == pytest.approx(PEG_TOTAL, abs=1e-6)
    assert len(coupon.split(only_watertight=False)) == 3
    grams = coupon.volume / 1000.0 * TPU_G_PER_CM3
    print(f"coupon estimate {grams:.1f} g, volume {coupon.volume/1000:.2f} cm3")
    assert grams < 15.0


def test_coupon_contents(coupon):
    parts = coupon.split(only_watertight=False)
    piece = [p for p in parts if abs(np.ptp(p.vertices[:, 0]) - 60.0) < 0.2]
    assert len(piece) == 1
    assert len([h for h in _holes(piece[0], STRAP_T / 2) if h.centroid.x > THREAD_END - 15]) >= 3
    _check_anchor(piece[0])                                          # one fold-back anchor is printed and can be tried
    block = [p for p in parts if abs(np.ptp(p.vertices[:, 0]) - BLOCK_L) < 0.2]
    assert len(block) == 1
    assert np.ptp(block[0].vertices[:, 2]) == pytest.approx(P.wall, abs=1e-6)
    slots = _holes(block[0], P.wall / 2)
    assert len(slots) == 1
    b = slots[0].bounds
    assert (b[2] - b[0], b[3] - b[1]) == pytest.approx((SLOT_LEN, SLOT_H), abs=0.05)
    assert (b[2] - b[0]) - SLOT_MAX_W == pytest.approx(1.0, abs=0.05) and (b[3] - b[1]) - SLOT_MAX_T == pytest.approx(0.4, abs=0.05)
