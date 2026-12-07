import re
import xml.etree.ElementTree as ET

import pytest

from _fp_core import Palette, Scene
from _fp_person import Person
from _fp_props import EXTRA_PROPS, PROPS

NAMES = {"laptop", "screen", "phone", "card", "chart", "plant", "chair", "desk", "megaphone", "magnifier",
         "envelope", "bubble", "check_badge", "trophy", "blob", "ground", "dots", "cloud"}
FLOOR = 600.0


def _call(name, scene, **opts):
    if name == "ground":
        return PROPS[name](scene, 100, 900, FLOOR)
    return PROPS[name](scene, 500, FLOOR - 100, **opts)


def test_registry_complete():
    assert set(PROPS) == NAMES


@pytest.mark.parametrize("name", sorted(NAMES))
def test_props_use_palette_only(name):
    pal = Palette("#177b49")
    s = Scene(1000, 700, pal)
    placed = _call(name, s)
    svg = s.to_svg("t")
    ET.fromstring(svg)
    fills = set(re.findall(r'fill="(#[0-9a-fA-F]{3,6})"', svg))
    assert fills, name
    assert fills <= set(pal.all_colours()) | {"#ffffff"}, (name, fills - set(pal.all_colours()))
    x0, y0, x1, y1 = placed.bbox
    assert x1 > x0 and y1 > y0


@pytest.mark.parametrize("opts", [{"view": "front"}, {"view": "side"}])
def test_laptop_views(opts):
    s = Scene(1000, 700, Palette())
    assert "screen_centre" in _call("laptop", s, **opts).anchors


@pytest.mark.parametrize("kind", ["bar", "line", "pie"])
def test_chart_kinds(kind):
    _call("chart", Scene(1000, 700, Palette()), kind=kind)


def test_unknown_option_value_rejected():
    with pytest.raises(ValueError):
        _call("chart", Scene(1000, 700, Palette()), kind="radar")


@pytest.mark.parametrize("facing", ["right", "left"])
def test_held_prop_follows_hand(facing):
    s = Scene(1000, 700, Palette())
    person = Person("hold", facing=facing).draw(s, 500, FLOOR)
    hand = person.anchors["right_hand" if facing == "right" else "left_hand"]     # the near hand
    phone = PROPS["phone"](s, *hand)
    x0, y0, x1, y1 = phone.bbox
    assert x0 <= hand[0] <= x1 and y0 <= hand[1] <= y1


@pytest.mark.parametrize("facing", ["right", "left"])
def test_sit_on_chair(facing):
    s = Scene(1000, 700, Palette())
    person = Person("sit", facing=facing).draw(s, 500, FLOOR)
    seat = person.anchors["seat"]
    chair = PROPS["chair"](s, seat[0], FLOOR, seat_y=seat[1], facing=facing, z=-1)
    assert chair.anchors["seat"][0] == pytest.approx(seat[0], abs=3)
    assert chair.anchors["seat"][1] == pytest.approx(seat[1], abs=3)
    assert person.anchors["feet"][1] == pytest.approx(FLOOR, abs=3)
    assert chair.bbox[3] == pytest.approx(FLOOR, abs=3)


def test_desk_top_height():
    s = Scene(1000, 700, Palette())
    desk = PROPS["desk"](s, 500, FLOOR, top_y=430)
    assert desk.anchors["top_left"][1] == pytest.approx(430, abs=2)
    assert desk.anchors["top_right"][0] > desk.anchors["top_left"][0]


def test_one_accent_spot_per_prop():
    pal = Palette("#177b49")
    for name in NAMES - {"blob", "check_badge", "trophy", "plant"}:
        s = Scene(1000, 700, pal)
        _call(name, s)
        assert s.to_svg("t").count(f'fill="{pal.family["accent"]}"') <= 1, name


def test_extra_props_build_cleanly():
    pal = Palette("#177b49")
    s = Scene(800, 500, pal)
    EXTRA_PROPS["vignette_circle"](s, 400, 250, r=180)
    EXTRA_PROPS["leaf_sprig"](s, 100, 450)
    pod = EXTRA_PROPS["podium"](s, 400, 450)
    assert {"first", "second", "third"} <= set(pod.anchors)
    EXTRA_PROPS["medal_badge"](s, 400, 100, rank=1)
    EXTRA_PROPS["confetti"](s, [("star4", 300, 80, 10, 0, pal.family["accent"]), ("dot", 500, 90, 4, 0, pal.greys[2])])
    ET.fromstring(s.to_svg("Celebration"))
