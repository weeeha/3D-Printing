from pathlib import Path

import pytest
import trimesh
from shapely.affinity import translate
from shapely.geometry import box

from overshoe.outline import (PLACEHOLDERS, bed_fit, load_outline, load_rocker,
                              mirror, outline_from_mesh, placeholder_outline,
                              pocket_outline, turn_180)

HERE = Path(__file__).parent
FIXTURE_ASYM = HERE / "fixtures" / "asym_sole.json"
CHELSEA = HERE.parent / "inputs" / "vessi-chelsea-10.json"


def test_placeholder_size():
    p = placeholder_outline()
    minx, miny, maxx, maxy = p.bounds
    assert abs((maxx - minx) - 305) < 0.5 and abs((maxy - miny) - 112) < 0.5
    assert p in PLACEHOLDERS


def test_placeholder_toe_wider_than_heel():
    p = placeholder_outline()
    toe = p.intersection(box(100, -100, 200, 100)).bounds
    heel = p.intersection(box(-200, -100, -100, 100)).bounds
    assert (toe[3] - toe[1]) / (heel[3] - heel[1]) > 1.05


def test_pocket_contains_both_shoes_with_clearance():
    a, b = placeholder_outline(300, 108), placeholder_outline(296, 114)
    pk = pocket_outline([a, b])
    heel = min(a.bounds[0], b.bounds[0])  # the pocket is built with the heels aligned
    for s in (a, b):
        aligned = translate(s, heel - s.bounds[0], 0)
        assert pk.contains(aligned.buffer(2.9))  # 3 mm clearance, 0.1 tolerance


def test_mirror_and_turn():
    p = load_outline(FIXTURE_ASYM)
    assert mirror(mirror(p)).equals_exact(p, 1e-6)
    assert mirror(p).centroid.y == pytest.approx(-p.centroid.y, abs=1e-6)
    assert turn_180(p).centroid.distance(p.centroid) < 1e-6
    # toe (+X) becomes heel (-X)
    assert turn_180(p).bounds[0] == pytest.approx(-p.bounds[2], abs=0.5)


def test_bed_fit():
    assert bed_fit(placeholder_outline(230, 100), 256)[0] is True
    assert bed_fit(placeholder_outline(330, 130), 256)[0] is False
    assert bed_fit(placeholder_outline(330, 130), 400)[0] is True


def _flared_box_stl(tmp_path, extra=None):
    # 300x110x20 body with a 300x120x10 slab at z 20..30 (the flared upper)
    body = trimesh.creation.box(extents=(300, 110, 20))
    body.apply_translation((0, 0, 10))
    slab = trimesh.creation.box(extents=(300, 120, 10))
    slab.apply_translation((0, 0, 25))
    parts = [body, slab] + ([extra] if extra is not None else [])
    stl = tmp_path / "scan.stl"
    trimesh.util.concatenate(parts).export(stl)
    return stl


def test_outline_from_mesh_takes_widest_section(tmp_path):
    out = outline_from_mesh(_flared_box_stl(tmp_path))
    assert out.bounds[3] - out.bounds[1] == pytest.approx(120, abs=1)
    assert out.bounds[2] - out.bounds[0] == pytest.approx(300, abs=1)


def test_outline_from_mesh_rejects_islands(tmp_path):
    cube = trimesh.creation.box(extents=(15, 15, 15))  # 2.25 cm2, over the 1 cm2 limit
    cube.apply_translation((190, 0, 7.5))              # clear of the 300 mm body
    with pytest.raises(ValueError, match="island"):
        outline_from_mesh(_flared_box_stl(tmp_path, cube))


def test_outline_from_mesh_open_mesh(tmp_path):
    # a scan is not watertight: drop the top faces of the body and the trace must still work
    body = trimesh.creation.box(extents=(300, 110, 20))
    body.apply_translation((0, 0, 10))
    keep = body.triangles_center[:, 2] < 19.9
    open_mesh = trimesh.Trimesh(body.vertices, body.faces[keep], process=False)
    assert not open_mesh.is_watertight
    stl = tmp_path / "open.stl"
    open_mesh.export(stl)
    out = outline_from_mesh(stl)
    assert out.bounds[3] - out.bounds[1] == pytest.approx(110, abs=1)


def test_outline_from_mesh_puts_toe_at_plus_x(tmp_path):
    # the wide end is at -X in the mesh, so the traced outline must flip it to +X
    wide = trimesh.creation.box(extents=(100, 120, 20)); wide.apply_translation((-100, 0, 10))
    narrow = trimesh.creation.box(extents=(200, 90, 20)); narrow.apply_translation((50, 0, 10))
    stl = tmp_path / "s.stl"
    trimesh.util.concatenate([wide, narrow]).export(stl)
    out = outline_from_mesh(stl)
    assert out.intersection(box(100, -100, 150, 100)).bounds[3] - out.intersection(box(100, -100, 150, 100)).bounds[1] \
        > out.intersection(box(-150, -100, -100, 100)).bounds[3] - out.intersection(box(-150, -100, -100, 100)).bounds[1]


def test_load_chelsea_outline_and_rocker():
    p = load_outline(CHELSEA)
    minx, miny, maxx, maxy = p.bounds
    assert 280 < maxx - minx < 290 and 100 < maxy - miny < 106
    # toe at +X: the toe half is the wider one
    assert p.intersection(box(0, -100, 200, 100)).area > p.intersection(box(-200, -100, 0, 100)).area
    rocker = load_rocker(CHELSEA)
    assert rocker is not None and len(rocker) == 29 and rocker[0][1] == 9.3
    assert load_rocker(FIXTURE_ASYM) is None


def test_rocker_shares_outline_frame():
    p, rocker = load_outline(CHELSEA), load_rocker(CHELSEA)
    minx, _, maxx, _ = p.bounds
    xs = [x for x, _ in rocker]
    low_x = min(rocker, key=lambda r: r[1])[0]
    assert minx < low_x < maxx
    assert abs(xs[0] - minx) < 15 and abs(xs[-1] - maxx) < 15
