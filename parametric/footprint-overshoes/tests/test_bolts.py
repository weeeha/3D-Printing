import pytest
from shapely.geometry import MultiPolygon, Point, box

from overshoe.bolts import bolt_pattern, holes_supported
from overshoe.outline import load_outline, placeholder_outline, pocket_outline
from overshoe.params import P

CHELSEA = "inputs/vessi-chelsea-10.json"


def test_bolt_pattern_shape():
    h = bolt_pattern(placeholder_outline())
    assert len(h) == 4
    assert abs(h[0][1] - h[1][1]) == pytest.approx(50)   # heel pair
    assert h[0][0] < h[2][0]                              # heel behind ball


def test_bolt_pattern_order_and_stations():
    pocket = placeholder_outline()
    minx, _, maxx, _ = pocket.bounds
    length = maxx - minx
    hl, hr, bl, br = bolt_pattern(pocket)
    assert hl[1] > hr[1] and bl[1] > br[1]               # left = +Y first
    assert hl[0] == pytest.approx(minx + 0.18 * length) == pytest.approx(hr[0])
    assert bl[0] == pytest.approx(minx + 0.68 * length) == pytest.approx(br[0])
    assert hl[1] == pytest.approx(P.bolt_spacing_y / 2)
    assert hr[1] == pytest.approx(-P.bolt_spacing_y / 2)


def test_holes_supported_flags_hole_in_gap():
    two_toes = MultiPolygon([box(0, 0, 30, 30), box(0, 45, 30, 75)])   # 15 mm gap at y 30..45
    assert holes_supported(two_toes.buffer(0), [(15, 37.5)]) == [0]


def test_holes_supported_passes_hole_in_pad_and_flags_near_edge():
    region = box(0, 0, 60, 60)
    assert holes_supported(region, [(30, 30)]) == []
    assert holes_supported(region, [(30, 30), (4, 30)]) == [1]   # 4 mm from edge < 6


def test_chelsea_bolts_inside_pocket_with_edge_margin():
    pocket = pocket_outline([load_outline(CHELSEA)])
    holes = bolt_pattern(pocket)
    assert len(holes) == 4
    for x, y in holes:
        assert pocket.contains(Point(x, y))
        assert pocket.exterior.distance(Point(x, y)) >= 10
    assert holes_supported(pocket, holes) == []


def test_bolt_pairs_follow_local_midline_on_asymmetric_pocket():
    from shapely import affinity
    from shapely.geometry import LineString
    base = placeholder_outline()
    minx, _, maxx, _ = base.bounds
    rear = base.intersection(box(minx - 1, -999, minx + 0.3 * (maxx - minx), 999))
    front = base.intersection(box(minx + 0.3 * (maxx - minx), -999, maxx + 1, 999))
    shifted = affinity.translate(rear, 0, 15).union(front).buffer(2).buffer(-2)
    x = shifted.bounds[0] + 0.18 * (shifted.bounds[2] - shifted.bounds[0])
    chord = shifted.intersection(LineString([(x, -999), (x, 999)])).bounds
    mid = (chord[1] + chord[3]) / 2
    assert abs(mid) > 5  # the shift really moved the midline
    hl, hr = bolt_pattern(shifted)[:2]
    assert (hl[1] + hr[1]) / 2 == pytest.approx(mid, abs=0.5)
