"""The assembled galosh, toe insert and test corner (Task 4)."""
import numpy as np
import pytest
import trimesh
from shapely.geometry import Point

from overshoe.galosh import (build_galosh, build_test_corner, build_toe_insert, toe_gap, toe_key, toe_probe,
                             toe_slot)
from overshoe.mesh_ops import grams, is_printable, outer_outline
from overshoe.params import P
from overshoe.shell import RAMP_LEN, build_shell, shell_volume
from overshoe.shoe import heel_shift, load_shoe, lower_envelope_rocker, placeholder_shoe

pytestmark = pytest.mark.filterwarnings("ignore:.*:DeprecationWarning")


@pytest.fixture(scope="module")
def chelsea1():
    return load_shoe("vessi-chelsea-10", pitch=1.0)


@pytest.fixture(scope="module")
def chelsea2():
    return load_shoe("vessi-chelsea-10", pitch=2.0)


@pytest.fixture(scope="module")
def right(chelsea1):
    return build_galosh([chelsea1], "right", pitch=1.0)


@pytest.fixture(scope="module")
def left(chelsea1):
    return build_galosh([chelsea1], "left", pitch=1.0)


@pytest.fixture(scope="module")
def pair1(chelsea1):
    return [chelsea1, placeholder_shoe(pitch=1.0)]


def _ray(mesh, origin, direction):
    hits, _, _ = mesh.ray.intersects_location([origin], [direction], multiple_hits=True)
    return np.asarray(hits).reshape(-1, 3)


@pytest.mark.slow
def test_galosh_is_watertight_and_printable(right, record_property):
    assert is_printable(right)
    assert right.is_watertight and right.volume > 0
    record_property("grams_right", round(grams(right), 1))


@pytest.mark.slow
def test_track_under_sole(right):
    c = outer_outline(build_shell([load_shoe("vessi-chelsea-10", pitch=1.0)], "right", pitch=1.0)).centroid
    zs = np.sort(_ray(right, [c.x, c.y, -20.0], [0, 0, 1])[:, 2])
    assert len(zs) >= 2
    assert min(abs(zs[0] + P.relief), abs(zs[0] + P.relief + 4.0)) <= 0.3, zs[:4]


@pytest.mark.slow
def test_total_lift(right):
    assert right.bounds[0][2] == pytest.approx(-P.relief, abs=0.2)
    # the floor underside is at z=0: between the lugs the section at z=-0.3 is track only, at +0.3 shell
    area0 = outer_outline(right, z=0.6).area
    area_track = outer_outline(right, z=-5.0).area
    assert area0 > area_track > 0
    assert right.bounds[1][2] > 40


@pytest.mark.slow
@pytest.mark.parametrize("which", ["right", "left"])
def test_track_ground_face_inside_own_footprint(which, right, left):
    g = right if which == "right" else left
    foot = outer_outline(g, z=1.0)
    ground = g.vertices[g.vertices[:, 2] < -P.relief + 0.05]
    assert len(ground) > 50
    outside = [p for p in ground[:, :2] if not foot.buffer(0.3).contains(Point(p))]
    assert not outside, outside[:3]


@pytest.mark.slow
def test_left_galosh_mirrors_right(right, left):
    # vertex to surface, both ways, on 20000 random vertices each: the cadquery track tessellation
    # has long triangles, so vertex-to-vertex distance (3.3 mm here) says nothing about shape
    m = right.copy()
    m.vertices = m.vertices * np.array([1, -1, 1])
    m.invert()
    rng = np.random.default_rng(0)
    hd = 0.0
    for a, b in ((left, m), (m, left)):
        pts = a.vertices[rng.choice(len(a.vertices), 20000, replace=False)]
        hd = max(hd, trimesh.proximity.closest_point(b, pts)[1].max())
    assert hd <= 1.5, hd


def test_toe_insert_none_for_chelsea_alone(chelsea2):
    assert toe_gap([chelsea2], "right", chelsea2, 2.0) <= P.clearance_g + 1
    assert build_toe_insert([chelsea2], "right", chelsea2, pitch=2.0) is None
    assert toe_slot([chelsea2], "right", 2.0) is None


@pytest.mark.slow
def test_toe_insert_for_shorter_shoe(pair1, chelsea1, record_property):
    shoes = pair1
    gap = toe_gap(shoes, "right", chelsea1, 1.0)
    assert gap > P.clearance_g + 1
    # the longer shoe needs nothing
    assert toe_gap(shoes, "right", shoes[1], 1.0) <= P.clearance_g + 1
    assert build_toe_insert(shoes, "right", shoes[1], pitch=1.0) is None

    ins = build_toe_insert(shoes, "right", chelsea1, pitch=1.0)
    assert ins is not None and ins.is_watertight and ins.volume > 0
    assert len(ins.split(only_watertight=False)) == 1
    pr = toe_probe(shoes, "right", chelsea1, 1.0)
    tip, yt, zmid = pr.tip_x, pr.y, pr.z_mid
    assert pr.gap == pytest.approx(gap)
    hits = _ray(ins, [tip - 3.0, yt, zmid], [1, 0, 0])
    first = hits[np.argmin(hits[:, 0]), 0] - tip
    assert 0 <= first <= P.clearance_g + 1, first
    record_property("toe_gap_mm", round(gap, 1))
    record_property("insert_grams", round(grams(ins), 1))

    # key versus slot
    key, slot = toe_key(shoes, "right", chelsea1, 1.0), toe_slot(shoes, "right", 1.0)
    assert key.is_watertight and slot.is_watertight
    pts, fi = key.sample(4000, return_index=True)
    n = key.face_normals[fi]
    keep = (n[:, 2] < 0.9) & (n[:, 0] > -0.9)     # sides, bottom, front: not the top face, and not the rear
    # face (the slot runs on rearward of it so the key can slide in)
    d = trimesh.proximity.closest_point(slot, pts[keep])[1]
    assert d.max() <= 0.5, d.max()
    assert d.min() >= 0.2
    # slot never cuts through the floor underside: 3 mm of floor remain
    assert slot.bounds[0][2] >= 3.0
    # dovetail: 10 mm neck, 4 mm deep
    assert key.bounds[1][0] - key.bounds[0][0] >= 8.0
    assert (key.bounds[1][2] - key.bounds[0][2]) == pytest.approx(4.0, abs=0.01)


@pytest.mark.slow
def test_galosh_with_slot_is_printable(pair1):
    g = build_galosh(pair1, "right", pitch=1.0)
    assert is_printable(g)
    slot = toe_slot(pair1, "right", 1.0)
    c = slot.centroid
    # the slot is a void: a ray down through its centre line meets nothing between its walls
    hits = _ray(g, [c[0], c[1], 40.0], [0, 0, -1])
    z_slot_bottom = slot.bounds[0][2]
    assert all(h[2] < z_slot_bottom + 0.5 or h[2] > slot.bounds[1][2] for h in hits)


@pytest.fixture(scope="module")
def corner(right):
    return build_test_corner(right)


@pytest.mark.slow
def test_test_corner_contents(corner, right, chelsea1, record_property):
    assert is_printable(corner)
    ext = corner.bounds[1] - corner.bounds[0]
    assert ext[0] <= 120 and ext[1] <= 120
    # cord hole: a ray along y through its centre passes both walls, beside it it hits both
    v = shell_volume([chelsea1], "right", 1.0)
    x = v.x_heel + P.cord_f * v.length
    assert corner.bounds[0][0] < x < corner.bounds[1][0] - P.cord_d
    z = float(P.floor + np.interp(x, *np.array(lower_envelope_rocker([chelsea1])).T)) + P.cord_z
    assert len(_ray(corner, [x, -100.0, z], [0, 1, 0])) == 0
    assert len(_ray(corner, [x, -100.0, z + P.cord_d], [0, 1, 0])) >= 2
    # sole down with the track patch on the bed: lowest plane is the ground face
    assert corner.bounds[0][2] == pytest.approx(-P.relief, abs=0.2)
    flat = corner.area_faces[(corner.face_normals[:, 2] < -0.99) & (corner.triangles_center[:, 2] < -P.relief + 0.2)]
    assert flat.sum() > 1000
    # the heel cup and the track patch are both there
    assert corner.bounds[1][2] > 40
    record_property("corner_grams", round(grams(corner), 1))
    record_property("corner_mm", [round(float(e), 1) for e in ext])


@pytest.mark.slow
def test_test_corner_weight(corner):
    assert grams(corner) <= 130       # ruling: the real heel cup, lip, cord hole and track patch weigh about 125 g


def _overlap(a, b) -> float:
    try:
        r = trimesh.boolean.intersection([a, b], engine="manifold")
    except Exception:
        return 0.0
    return 0.0 if r is None or len(r.faces) == 0 else abs(float(r.volume))


@pytest.fixture(scope="module")
def slide_setup(pair1, chelsea1):
    g = build_galosh(pair1, "right", pitch=1.0)
    ins = build_toe_insert(pair1, "right", chelsea1, pitch=1.0)
    x_cap = shell_volume(pair1, "right", 1.0).x_cap
    box = trimesh.creation.box(extents=[400.0, 400.0, 300.0])
    box.apply_translation([x_cap - 15.0 + 200.0, 0, 100.0])       # the part of the galosh near the path
    near = trimesh.boolean.intersection([g, box], engine="manifold")
    return near, ins, x_cap


def _final_shift(ins, x_cap):
    """Slide until the rear face is 10 mm behind x_cap and the front face is 1 mm behind the cap ramp."""
    return max(ins.bounds[0][0] - (x_cap - 10.0), ins.bounds[1][0] - (x_cap - RAMP_LEN - 1.0))


@pytest.mark.slow
def test_toe_insert_slides_in(slide_setup, record_property):
    near, ins, x_cap = slide_setup
    total = _final_shift(ins, x_cap)
    assert total > 0
    steps = np.append(np.arange(0.0, total, 2.0), total)
    worst = 0.0
    for d in steps:
        m = ins.copy()
        m.apply_translation([-d, 0, 0])
        worst = max(worst, _overlap(near, m))
    # planted positive: the same check must see the insert pushed 5 mm into the floor
    sunk = ins.copy()
    sunk.apply_translation([0, 0, -5.0])
    assert _overlap(near, sunk) > 100
    record_property("slide_total_mm", round(float(total), 1))
    record_property("worst_overlap_mm3", round(worst, 2))
    assert worst < 1.0, worst


@pytest.mark.slow
def test_toe_insert_lifts_out_at_the_end(slide_setup, record_property):
    near, ins, x_cap = slide_setup
    end = ins.copy()
    end.apply_translation([-_final_shift(ins, x_cap), 0, 0])
    worst = 0.0
    for dz in np.arange(0.0, 60.1, 5.0):            # swept, not just the end position: the roof is in the way
        m = end.copy()
        m.apply_translation([0, 0, dz])
        worst = max(worst, _overlap(near, m))
    # planted positive: stopped only 10 mm behind the cap (front still under it), a 20 mm lift hits the roof
    half = ins.copy()
    half.apply_translation([-(ins.bounds[0][0] - (x_cap - 10.0)), 0, 20.0])
    assert _overlap(near, half) > 1.0
    record_property("lift_worst_overlap_mm3", round(worst, 2))
    assert worst < 1.0, worst
