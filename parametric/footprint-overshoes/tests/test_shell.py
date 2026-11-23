"""The shell from the distance field (Task 3)."""
import numpy as np
import pytest
import trimesh
from scipy import ndimage
from scipy.spatial import cKDTree

from overshoe.mesh_ops import difference, grams, is_printable, outer_outline, union
from overshoe.outline import mirror
from overshoe.params import P
from overshoe.shell import (RAMP_LEN, build_shell, cut_height, footbed_z, shell_volume,
                            toe_cap_overhang_area)
from overshoe.shoe import load_shoe, lower_envelope_rocker, placeholder_shoe, section


@pytest.fixture(scope="module")
def chelsea2():
    return load_shoe("vessi-chelsea-10", pitch=2.0)


@pytest.fixture(scope="module")
def chelsea1():
    return load_shoe("vessi-chelsea-10", pitch=1.0)


@pytest.fixture(scope="module")
def pair2(chelsea2):
    return [chelsea2, placeholder_shoe(pitch=2.0)]


@pytest.fixture(scope="module")
def shell2(pair2):
    return build_shell(pair2, "right", pitch=2.0)


@pytest.fixture(scope="module")
def shell1(chelsea1):
    return build_shell([chelsea1], "right", pitch=1.0)


@pytest.fixture(scope="module")
def vol1(chelsea1):
    return shell_volume([chelsea1], "right", pitch=1.0)


@pytest.fixture(scope="module")
def shell1_left(chelsea1):
    return build_shell([chelsea1], "left", pitch=1.0)


def _ray_down(mesh, x, y=0.0, z0=300.0):
    hits, _, _ = mesh.ray.intersects_location([[x, y, z0]], [[0, 0, -1]], multiple_hits=True)
    return np.sort(hits[:, 2])[::-1]


def _ray_y(mesh, x, z):
    hits, _, _ = mesh.ray.intersects_location([[x, -100.0, z]], [[0, 1, 0]], multiple_hits=True)
    return np.sort(np.asarray(hits).reshape(-1, 3)[:, 1])


def test_cut_height_values():
    L, x0 = 300.0, 0.0
    h = cut_height(np.array([0.1, 0.25, 0.325, 0.40, 0.5, P.toe_cap_f]) * L + x0, L, x0)
    assert np.allclose(h, [45, 45, 37.5, 30, 30, 30])
    xa = P.toe_cap_f * L
    ramp = cut_height(np.array([xa + 3.0, xa + RAMP_LEN]), L, x0)
    assert np.allclose(ramp, [30 + 3 * np.tan(np.radians(60)), 30 + RAMP_LEN * np.tan(np.radians(60))])
    assert np.isinf(cut_height(np.array([xa + RAMP_LEN + 0.5, 1.0 * L]), L, x0)).all()


def test_shell_is_printable(shell2):
    assert is_printable(shell2)
    assert shell2.volume > 0


@pytest.mark.slow
def test_wall_thickness(shell1, vol1, chelsea1):
    # rays along +Y through the right-hand wall, 20 stations between the heel cup and the toe cap
    env = lower_envelope_rocker([chelsea1])
    runs = []
    for f in np.linspace(0.20, 0.58, 20):
        if abs(f - P.cord_f) < 0.03:
            continue
        x = vol1.x_heel + f * vol1.length
        ys = _ray_y(shell1, x, float(footbed_z(x, env)) + 15.0)
        assert len(ys) >= 2, f"no wall at f={f:.2f}"
        runs.append(ys[1] - ys[0])
    assert len(runs) >= 18
    assert all(abs(r - P.wall_g) <= 0.6 for r in runs), runs


def test_heights_follow_cut_line(chelsea2):
    shell = build_shell([chelsea2], "right", pitch=2.0)
    v = shell_volume([chelsea2], "right", pitch=2.0)
    env = lower_envelope_rocker([chelsea2])
    verts = shell.vertices

    def top_above_footbed(f):
        x = v.x_heel + f * v.length
        sel = np.abs(verts[:, 0] - x) <= 3.0
        return verts[sel, 2].max() - float(footbed_z(x, env))

    assert abs(top_above_footbed(0.10) - 45) <= 2
    assert abs(top_above_footbed(0.50) - 30) <= 2
    # toe cap closed over the toe box: a ray down at f=0.85 hits the shell above the shoe top
    x = v.x_heel + 0.85 * v.length
    i, j, _ = (int(round(c[0])) for c in v.index_of([[x, 0.0, 0.0]]))
    shoe_top = (np.nonzero(v.shoe[i, j])[0].max() + 1) * v.pitch
    hits = _ray_down(shell, x)
    assert len(hits) >= 2
    assert hits[0] >= shoe_top, (hits, shoe_top)


def test_footbed_follows_lower_envelope(chelsea2):
    # the placeholder has no rocker (flat sole), so the envelope is checked on the scanned boot
    shell = build_shell([chelsea2], "right", pitch=2.0)
    v = shell_volume([chelsea2], "right", pitch=2.0)
    env = lower_envelope_rocker([chelsea2])
    for f in (0.10, 0.30, 0.50):
        x = v.x_heel + f * v.length
        hits = _ray_down(shell, x)
        assert abs(hits[0] - float(footbed_z(x, env))) <= 1.0, (f, hits)


@pytest.mark.slow
def test_shoe_rests_on_footbed(shell1, vol1):
    # lowest occupied shoe face per x column vs the floor top the mesh gives at that column
    v = vol1
    p = v.pitch
    for f in (0.20, 0.30, 0.40, 0.50, 0.58):       # 0.30-0.40 is the flat ball zone (the heel and toe
        # curves are steeper than the 10 mm rocker samples, so they are checked by the footbed test)
        x = v.x_heel + f * v.length
        i = int(round(v.index_of([[x, 0.0, 0.0]])[0, 0]))
        col = v.shoe[i]                              # (ny, nz)
        lowest = float((np.nonzero(col.any(axis=0))[0].min()) * p)   # face of the lowest voxel
        j = int(np.nonzero(col[:, int(lowest / p)])[0][0])
        y = v.origin[1] + j * p
        hits = _ray_down(shell1, x, y=y)
        floor_top = hits[hits < lowest + 1.0].max()
        assert abs(floor_top - lowest) <= 0.6, (f, floor_top, lowest)


def test_clearance_and_no_shoe_intersection(pair2):
    v = shell_volume(pair2, "right", pitch=2.0)
    assert not (v.shell & v.shoe).any()               # no lip at pitch 2
    d = ndimage.distance_transform_edt(~v.shoe, sampling=v.pitch)
    above = v.z_centres[None, None, :] > v.footbed[:, None, None] + v.pitch
    free = v.shell & above
    assert free.any()
    assert d[free].min() >= 1.5


@pytest.mark.slow
def test_lip_only_inside_lip_regions(vol1):
    v = vol1
    inter = np.nonzero(v.shell & v.shoe)
    assert len(inter[0])
    zc = v.z_centres[inter[2]]
    x = v.origin[0] + inter[0] * v.pitch
    x_top = v.x_cap
    in_band = zc > v.cut_z[inter[0]] - P.lip_band - 1e-6
    in_cap_edge = (x >= x_top - 1e-6) & (x <= x_top + P.lip_band + 1e-6)
    assert np.all(in_band | in_cap_edge)


@pytest.mark.slow
def test_lip_along_the_whole_edge(shell1, vol1, chelsea1):
    v = vol1
    verts = shell1.vertices
    sd = v.sd_at(verts)
    x_top = v.x_cap
    cut_mesh = v.cut_z[np.clip(np.rint((verts[:, 0] - v.origin[0]) / v.pitch).astype(int), 0, len(v.cut_z) - 1)]
    near_rim = np.isfinite(cut_mesh) & (np.abs(verts[:, 2] - cut_mesh) <= 4.0)

    def interference(sel):
        assert sel.sum() > 20, "no vertices at this edge point"
        return -float(sd[sel].min())

    x = verts[:, 0]
    mid = v.x_heel + 0.5 * v.length
    points = {
        "heel": interference(near_rim & (x > v.x_heel + 12) & (x < v.x_heel + 30)),
        "side +y (f=0.5)": interference(near_rim & (np.abs(x - mid) < 8) & (verts[:, 1] > 0)),
        "side -y (f=0.5)": interference(near_rim & (np.abs(x - mid) < 8) & (verts[:, 1] < 0)),
        "ramp": interference(near_rim & (x > x_top - RAMP_LEN) & (x < x_top - 0.5)),
        "cap rear edge, top centre": interference((x > x_top - 1.0) & (x < x_top + P.lip_band)
                                                  & (np.abs(verts[:, 1]) < 12) & (verts[:, 2] > 60)),
    }
    for name, val in points.items():
        assert 0.5 <= val <= 1.3, (name, points)


@pytest.mark.slow
def test_opening_length(vol1, chelsea1):
    opening, run = _opening_vs_shaft(chelsea1, vol1)
    assert opening >= run + 10.0, (opening, run)


def _opening_vs_shaft(shoe, v):
    """(opening end - heel, shaft run): the shaft proper is the occupancy at z >= 75."""
    top = shoe.origin[2] + shoe.occ.shape[2] * shoe.pitch
    heel = section(shoe, 0.5, 35.0).bounds[0]
    shaft_front = section(shoe, 75.0, top).bounds[2]
    return P.toe_cap_f * v.length, shaft_front - heel


def test_opening_length_pitch2(chelsea2):
    v = shell_volume([chelsea2], "right", pitch=2.0)
    opening, run = _opening_vs_shaft(chelsea2, v)
    assert opening >= run + 10.0, (opening, run)


def test_toe_cap_overhang_area_is_reported(shell2, record_property):
    a = toe_cap_overhang_area(shell2)
    assert a > 0
    record_property("toe_cap_overhang_mm2", round(a))


@pytest.mark.slow
@pytest.mark.parametrize("which", ["right", "left"])
def test_cord_holes_open(which, shell1, shell1_left, vol1, chelsea1):
    mesh = shell1 if which == "right" else shell1_left
    env = lower_envelope_rocker([chelsea1])
    x = vol1.x_heel + P.cord_f * vol1.length
    z = float(footbed_z(x, env)) + P.cord_z
    r = P.cord_d / 2
    for dz in (0.0, r - 0.5, -(r - 0.5)):             # inside the 4 mm hole: ray passes both walls
        assert len(_ray_y(mesh, x, z + dz)) == 0, f"hole blocked at dz={dz}"
    for dz in (r + 0.5, -(r + 0.5)):                   # outside it: the walls are there
        assert len(_ray_y(mesh, x, z + dz)) >= 2, f"no wall at dz={dz}"


def test_left_shell_is_mirror_of_right(shell2, chelsea2):
    left = build_shell([chelsea2, placeholder_shoe(pitch=2.0)], "left", pitch=2.0)
    mirrored = shell2.vertices * np.array([1, -1, 1])
    a, b = cKDTree(mirrored), cKDTree(left.vertices)
    hd = max(a.query(left.vertices)[0].max(), b.query(mirrored)[0].max())
    assert hd < 1.0


@pytest.mark.slow
@pytest.mark.parametrize("which", ["right", "left"])
def test_outer_outline_matches_shoe_outline(which, shell1, shell1_left, chelsea1):
    mesh = shell1 if which == "right" else shell1_left
    sole = chelsea1.outline if which == "right" else mirror(chelsea1.outline)
    expected = sole.buffer(P.clearance_g + P.wall_g)
    ratio = outer_outline(mesh).area / expected.area
    assert 0.97 <= ratio <= 1.08, ratio


def test_mesh_ops_and_outline(shell2):
    poly = outer_outline(shell2)
    assert poly.area > 20000 and poly.is_valid
    g = grams(shell2)
    assert 100 < g < 1500
    assert union(shell2, shell2).volume == pytest.approx(shell2.volume, rel=1e-3)
    cutter = trimesh.creation.box(extents=[20, 400, 400],
                                  transform=trimesh.transformations.translation_matrix([-100, 0, 0]))
    assert difference(shell2, cutter).volume < shell2.volume
