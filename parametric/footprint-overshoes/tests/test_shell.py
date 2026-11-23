"""The shell from the distance field (Task 3)."""
import numpy as np
import pytest
from scipy import ndimage
from scipy.spatial import cKDTree

from overshoe.mesh_ops import difference, grams, is_printable, outer_outline, union
from overshoe.params import P
from overshoe.shell import RAMP_LEN, build_shell, cut_height, footbed_z, shell_volume, toe_cap_overhang_area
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


def _ray_down(mesh, x, y=0.0, z0=300.0):
    hits, _, _ = mesh.ray.intersects_location([[x, y, z0]], [[0, 0, -1]], multiple_hits=True)
    return np.sort(hits[:, 2])[::-1]


def test_cut_height_values():
    L, x0 = 300.0, 0.0
    h = cut_height(np.array([0.1, 0.25, 0.325, 0.40, 0.5, P.toe_cap_f]) * L + x0, L, x0)
    assert np.allclose(h, [45, 45, 37.5, 30, 30, 30])
    xa = P.toe_cap_f * L
    ramp = cut_height(np.array([xa + 3.0, xa + RAMP_LEN]), L, x0)
    assert np.allclose(ramp, [30 + 3 * np.tan(np.radians(60)), 30 + RAMP_LEN * np.tan(np.radians(60))])
    assert np.isinf(cut_height(np.array([xa + RAMP_LEN + 0.5, 1.0 * L]), L, x0)).all()


def test_shell_is_printable(pair2, shell2):
    assert is_printable(shell2)
    assert shell2.volume > 0


@pytest.mark.slow
def test_wall_thickness(shell1, chelsea1):
    # rays along +Y through the right-hand wall, 20 stations between the heel cup and the toe cap
    from overshoe.shoe import union_occupancy
    occ, o = union_occupancy([chelsea1])
    xs_occ = np.nonzero(occ.any(axis=(1, 2)))[0]
    x_heel, length = o[0] + xs_occ.min(), len(xs_occ)
    fb = footbed_z(np.linspace(0, 1, 2), lower_envelope_rocker([chelsea1]))  # shape check only
    assert len(fb) == 2
    env = lower_envelope_rocker([chelsea1])
    runs = []
    for f in np.linspace(0.20, 0.58, 20):
        x = x_heel + f * length
        z = float(footbed_z(x, env)) + 15.0
        if abs(f - P.cord_f) < 0.03:
            continue
        hits, _, _ = shell1.ray.intersects_location([[x, -100.0, z]], [[0, 1, 0]], multiple_hits=True)
        ys = np.sort(hits[:, 1])
        assert len(ys) >= 2, f"no wall at f={f:.2f}"
        runs.append(ys[1] - ys[0])
    assert len(runs) >= 18
    assert all(abs(r - P.wall_g) <= 0.6 for r in runs), runs


def test_heights_follow_cut_line(shell2, pair2):
    v = shell_volume(pair2, "right", pitch=2.0)
    env = lower_envelope_rocker(pair2)
    verts = shell2.vertices

    def top_above_footbed(f):
        x = v.x_heel + f * v.length
        sel = np.abs(verts[:, 0] - x) <= 3.0
        return verts[sel, 2].max() - float(footbed_z(x, env))

    assert abs(top_above_footbed(0.10) - 45) <= 2
    assert abs(top_above_footbed(0.50) - 30) <= 2
    # toe cap closed over the toe box: a ray down at f=0.85 hits the shell above the shoe top
    x = v.x_heel + 0.85 * v.length
    i = int(round((x - v.origin[0]) / v.pitch))
    shoe_top = (np.nonzero(v.shoe[i, int(round(-v.origin[1] / v.pitch))])[0].max()) * v.pitch
    hits = _ray_down(shell2, x)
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


def test_clearance_and_no_shoe_intersection(pair2):
    v = shell_volume(pair2, "right", pitch=2.0)
    zs = v.origin[2] + np.arange(v.shell.shape[2]) * v.pitch
    inter = v.shell & v.shoe
    # intersection only inside the lip band below the cut
    zi = np.nonzero(inter)
    cut = v.cut_z[zi[0]]
    assert np.all(zs[zi[2]] > cut - P.lip_band - 1e-6)
    # elsewhere the gap is at least 1.5 mm: shell voxels above the floor and below the lip band
    d = ndimage.distance_transform_edt(~v.shoe, sampling=v.pitch)
    above = zs[None, None, :] > v.footbed[:, None, None] + v.pitch
    band = zs[None, None, :] > v.cut_z[:, None, None] - P.lip_band
    free = v.shell & above & ~band
    assert free.any()
    assert d[free].min() >= 1.5


@pytest.mark.slow
def test_lip_interference(vol1, shell1):
    v = vol1
    p = v.pitch
    # mesh vertices sampled in the signed distance field (negative sd is inside the shoe)
    idx = (shell1.vertices - v.origin - np.array([0, 0, p / 2])) / p
    sd = ndimage.map_coordinates(v.sd, idx.T, order=1, mode="nearest")
    interference = -float(sd.min())
    assert 0.5 <= interference <= 1.2, interference


def _opening_vs_shaft(shoe, v):
    """(opening end - heel, shaft run): the shaft proper is the occupancy at z >= 75."""
    top = shoe.origin[2] + shoe.occ.shape[2] * shoe.pitch
    heel = section(shoe, 0.5, 35.0).bounds[0]
    shaft_front = section(shoe, 75.0, top).bounds[2]
    return P.toe_cap_f * v.length, shaft_front - heel


@pytest.mark.slow
def test_opening_length(vol1, chelsea1):
    opening, run = _opening_vs_shaft(chelsea1, vol1)
    assert opening >= run + 10.0, (opening, run)


def test_opening_length_pitch2(chelsea2):
    v = shell_volume([chelsea2], "right", pitch=2.0)
    opening, run = _opening_vs_shaft(chelsea2, v)
    assert opening >= run + 10.0, (opening, run)


def test_toe_cap_overhang_area_is_reported(shell2):
    a = toe_cap_overhang_area(shell2)
    assert a > 0
    print("toe cap overhang mm2:", a)


@pytest.mark.slow
def test_cord_holes_open(shell1, vol1, chelsea1):
    env = lower_envelope_rocker([chelsea1])
    x = vol1.x_heel + P.cord_f * vol1.length
    z = float(footbed_z(x, env)) + P.cord_z
    for dz in (0.0, 0.5, -0.5):
        hits, _, _ = shell1.ray.intersects_location([[x, -100.0, z + dz]], [[0, 1, 0]], multiple_hits=True)
        assert len(hits) == 0, f"hole blocked at dz={dz}"
    hits, _, _ = shell1.ray.intersects_location([[x, -100.0, z + 8.0]], [[0, 1, 0]], multiple_hits=True)
    assert len(hits) >= 2    # the wall above the hole is there


def test_left_shell_is_mirror_of_right(shell2, chelsea2):
    left = build_shell([chelsea2, placeholder_shoe(pitch=2.0)], "left", pitch=2.0)
    mirrored = shell2.vertices * np.array([1, -1, 1])
    a, b = cKDTree(mirrored), cKDTree(left.vertices)
    hd = max(a.query(left.vertices)[0].max(), b.query(mirrored)[0].max())
    assert hd < 1.0


def test_mesh_ops_and_outline(shell2):
    poly = outer_outline(shell2)
    assert poly.area > 20000 and poly.is_valid
    g = grams(shell2)
    assert 100 < g < 1500
    assert union(shell2, shell2).volume == pytest.approx(shell2.volume, rel=1e-3)
    import trimesh
    cutter = trimesh.creation.box(extents=[20, 400, 400], transform=trimesh.transformations.translation_matrix([-100, 0, 0]))
    assert difference(shell2, cutter).volume < shell2.volume
