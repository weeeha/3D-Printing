from shapely.geometry import MultiPolygon, box
from shapely.ops import unary_union

from overshoe.rules import rule_report
from overshoe.track import TrackShape

BASE = box(-150, -60, 150, 60)


def shape(relief, claws=None, may_overhang=0.0):
    u = unary_union(relief)
    polys = u.geoms if hasattr(u, "geoms") else [u]
    return TrackShape("t", "right", MultiPolygon(list(polys)),
                      claws if claws is not None else MultiPolygon(), may_overhang)


def only(msgs, word):
    assert len(msgs) == 1, msgs
    assert word in msgs[0]


def test_clean_shape_has_no_messages():
    s = shape(MultiPolygon([box(-100, -20, -60, 20), box(-40, -20, 0, 20)]))
    assert rule_report(s, BASE) == []


def test_feature_under_min():
    s = shape(MultiPolygon([box(-100, -20, -60, 20), box(-100, 40, -40, 42)]))  # 2 mm sliver, 20 mm clear
    only(rule_report(s, BASE), "feature")


def test_pad_under_min():
    only(rule_report(shape(box(-100, -7, -85, 8)), BASE), "pad")   # 15 mm pad


def test_gap_under_min():
    s = shape(MultiPolygon([box(-100, -20, -60, 20), box(-54, -20, -14, 20)]))  # 6 mm apart
    only(rule_report(s, BASE), "gap")


def test_overhang_past_base():
    only(rule_report(shape(box(100, -20, 200, 20)), BASE), "overhang")   # 50 mm past x=150


def test_overhang_allowed_up_to_may_overhang():
    s = shape(box(100, -20, 185, 20), may_overhang=40)
    assert rule_report(s, BASE) == []
    only(rule_report(shape(box(100, -20, 195, 20), may_overhang=40), BASE), "overhang")


def test_claws_exempt_from_gap_and_may_touch_toe():
    toe = box(100, -20, 140, 20)
    claw = box(140, -3, 175, 3)        # 3 mm wedge stand-in touching the toe, past the base
    s = shape(MultiPolygon([toe, claw]), MultiPolygon([claw]), may_overhang=40)
    assert rule_report(s, BASE) == []
    far_claw = box(144, 12, 176, 16)   # 4 mm from the toe: would break gap if claws counted
    s2 = shape(MultiPolygon([toe, far_claw]), MultiPolygon([far_claw]), may_overhang=40)
    assert rule_report(s2, BASE) == []
