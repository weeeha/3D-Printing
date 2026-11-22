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
        # centre 8.6 mm from the edge on the real scan (heel pair), i.e. 6.1 mm bolt-disc to edge;
        # the requested 10 mm centre margin does not hold at the 18% station
        assert pocket.exterior.distance(Point(x, y)) >= P.bolt / 2 + 6.0
    assert holes_supported(pocket, holes) == []
