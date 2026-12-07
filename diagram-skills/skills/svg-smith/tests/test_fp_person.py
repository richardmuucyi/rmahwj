import xml.etree.ElementTree as ET

import pytest

from _fp_core import Palette, Scene
from _fp_person import HAIR, HEADWEAR, JOINT_LIMITS, JOINTS, POSES, VIEWS, Person

GROUND = 600.0


def _draw(person, x=500.0, accent="#177b49"):
    s = Scene(1000, 700, Palette(accent))
    placed = person.draw(s, x, GROUND)
    return s, placed


@pytest.mark.parametrize("facing", ["right", "left"])
@pytest.mark.parametrize("pose", POSES)
def test_every_pose_both_facings_builds(pose, facing):
    s, placed = _draw(Person(pose=pose, facing=facing, height=300))
    x0, y0, x1, y1 = placed.bbox
    h = y1 - y0
    if pose == "sit":
        assert 0.55 * 300 <= h <= 0.80 * 300, h
    elif pose in ("reach", "wave"):
        assert 0.85 * 300 <= h <= 1.30 * 300, h      # a raised hand may rise above the head
    else:
        assert 0.85 * 300 <= h <= 1.15 * 300, h
    ET.fromstring(s.to_svg("t"))


@pytest.mark.parametrize("pose", POSES)
def test_feet_on_ground(pose):
    _, placed = _draw(Person(pose=pose))
    assert placed.anchors["feet"][1] == pytest.approx(GROUND, abs=2)
    assert placed.bbox[3] == pytest.approx(GROUND, abs=2)


def test_facing_mirrors():
    _, r = _draw(Person(pose="hold", facing="right"))
    _, l = _draw(Person(pose="hold", facing="left"))
    assert r.anchors["right_hand"][0] == pytest.approx(1000 - l.anchors["left_hand"][0], abs=1)
    assert r.anchors["right_hand"][1] == pytest.approx(l.anchors["left_hand"][1], abs=1)


def test_held_hands_in_front():
    _, r = _draw(Person(pose="hold", facing="right"))
    assert r.anchors["right_hand"][0] > 500        # facing right, the held item is to the right of the body
    _, l = _draw(Person(pose="hold", facing="left"))
    assert l.anchors["left_hand"][0] < 500


def test_joints_clamped():
    p = Person(joints={"r_elbow": 270})
    assert set(p.angles()) == set(JOINTS)
    assert p.angles()["r_elbow"] == JOINT_LIMITS["r_elbow"][1]
    _draw(p)


def test_unknown_values_rejected():
    for kw in ({"pose": "dance"}, {"hair": "mohawk"}, {"facing": "up"}, {"joints": {"tail": 3}}):
        with pytest.raises(ValueError):
            Person(**kw)


@pytest.mark.parametrize("hair", HAIR)
def test_hijab_hides_hair(hair):
    s, _ = _draw(Person(hair=hair, headwear="hijab", colours={"hair": "#123456"}))
    assert "#123456" not in s.to_svg("t")
    s, _ = _draw(Person(hair=hair, colours={"hair": "#123456"}))
    assert "#123456" in s.to_svg("t")


def test_no_face():
    s, _ = _draw(Person())
    root = ET.fromstring(s.to_svg("t"))
    assert not [e for e in root.iter() if any(k in (e.get("id") or "") for k in ("eye", "mouth"))]


def test_sit_has_seat_anchor():
    _, placed = _draw(Person(pose="sit"))
    assert "seat" in placed.anchors
    assert placed.anchors["seat"][1] < GROUND


def test_headwear_options():
    assert HEADWEAR == (None, "hijab")


def test_build_widens_not_heightens():
    _, slim = _draw(Person(pose="stand", build=1.0))
    _, broad = _draw(Person(pose="stand", build=1.3))
    w = lambda b: b.bbox[2] - b.bbox[0]
    h = lambda b: b.bbox[3] - b.bbox[1]
    assert w(broad) > 1.12 * w(slim)
    assert h(broad) == pytest.approx(h(slim), rel=0.03)


def test_build_range():
    for bad in (0.5, 1.8):
        with pytest.raises(ValueError):
            Person(build=bad)


def test_neck_tilts_head_forward():
    _, level = _draw(Person(pose="sit", facing="right"))
    _, down = _draw(Person(pose="sit", facing="right", joints={"neck": 30}))
    assert down.anchors["head_top"][0] > level.anchors["head_top"][0] + 3      # the crown moves toward the facing side
    _, down_l = _draw(Person(pose="sit", facing="left", joints={"neck": 30}))
    assert down_l.anchors["head_top"][0] == pytest.approx(1000 - down.anchors["head_top"][0], abs=1)


def test_neck_limit():
    assert Person(joints={"neck": 90}).angles()["neck"] == JOINT_LIMITS["neck"][1]


def test_spine_leans_forward_and_back():
    _, up = _draw(Person("stand"))
    _, fwd = _draw(Person("stand", joints={"spine": 20}))
    _, back = _draw(Person("stand", joints={"spine": -15}))
    assert fwd.anchors["head_top"][0] > up.anchors["head_top"][0] + 10
    assert back.anchors["head_top"][0] < up.anchors["head_top"][0] - 8
    assert fwd.anchors["feet"] == up.anchors["feet"]                      # the legs stay where they were
    _, fwd_l = _draw(Person("stand", facing="left", joints={"spine": 20}))
    assert fwd_l.anchors["head_top"][0] == pytest.approx(1000 - fwd.anchors["head_top"][0], abs=1)


def test_spine_carries_the_arms():
    _, up = _draw(Person("hold"))
    _, fwd = _draw(Person("hold", joints={"spine": 20}))
    assert fwd.anchors["right_hand"][0] > up.anchors["right_hand"][0] + 10


def test_spine_limit():
    assert Person(joints={"spine": 90}).angles()["spine"] == JOINT_LIMITS["spine"][1]


def test_views():
    assert VIEWS == ("front", "three_quarter")
    with pytest.raises(ValueError):
        Person(view="back")


def test_three_quarter_is_narrower():
    _, front = _draw(Person("stand"))
    _, tq = _draw(Person("stand", view="three_quarter"))
    w = lambda b: b.bbox[2] - b.bbox[0]
    h = lambda b: b.bbox[3] - b.bbox[1]
    assert w(tq) < 0.92 * w(front)
    assert h(tq) == pytest.approx(h(front), rel=0.03)


@pytest.mark.parametrize("facing", ["right", "left"])
@pytest.mark.parametrize("pose", POSES)
def test_three_quarter_every_pose(pose, facing):
    s, placed = _draw(Person(pose=pose, facing=facing, view="three_quarter"))
    assert placed.bbox[3] == pytest.approx(GROUND, abs=2)
    ET.fromstring(s.to_svg("t"))


@pytest.mark.parametrize("facing", ["right", "left"])
def test_crossed_legs_lift_the_near_foot(facing):
    u = 300 / 7.5
    _, p = _draw(Person("sit", facing=facing, legs="crossed"))
    near, far = ("right", "left") if facing == "right" else ("left", "right")
    assert p.anchors[f"{far}_foot"][1] == pytest.approx(GROUND, abs=2)
    assert p.anchors[f"{near}_foot"][1] < GROUND - 0.3 * u
    assert p.bbox[3] == pytest.approx(GROUND, abs=2)


def test_crossed_legs_only_when_sitting():
    with pytest.raises(ValueError):
        Person("stand", legs="crossed")
    with pytest.raises(ValueError):
        Person("sit", legs="tangled")


def test_bent_spine_keeps_the_waist_covered():
    """Leaning must not lift the back of the top off the trousers (a notch at the waist)."""
    import re
    top = "#a1b2c3"
    s0, _ = _draw(Person("stand", colours={"top": top}))
    s1, _ = _draw(Person("stand", colours={"top": top}, joints={"spine": 20}))
    n = lambda s: len(re.findall(f'fill="{top}"', s.to_svg("t")))
    assert n(s1) == n(s0) + 1                               # one extra, unrotated waist piece in the top's colour


def test_three_quarter_shades_the_far_side():
    """A turned chest reads by its far side in a darker plane; the front view has none."""
    from _fp_core import flat_shade
    top = "#a1b2c3"
    side = flat_shade(top, .1)
    s_f, _ = _draw(Person(colours={"top": top}))
    s_t, _ = _draw(Person(view="three_quarter", colours={"top": top}))
    assert side not in s_f.to_svg("t")
    assert side in s_t.to_svg("t")


def test_head_anchor_is_the_head_centre():
    u = 300 / 7.5
    _, p = _draw(Person("stand"))
    cx, cy = p.anchors["head"]
    assert p.anchors["head_top"][1] + 0.4 * u < cy < p.anchors["head_top"][1] + 0.9 * u
    _, down = _draw(Person("stand", joints={"spine": 20}))
    assert down.anchors["head"][0] > cx + 10                 # the head anchor follows the lean
