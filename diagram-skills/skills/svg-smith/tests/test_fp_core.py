import colorsys
import xml.etree.ElementTree as ET

import pytest

from _fp_core import Palette, Scene, blob_path, flat_shade, frame_rect, limb_curve, place_traced, tapered

SVG = "{http://www.w3.org/2000/svg}"


def lightness(hex_):
    h = hex_.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return colorsys.rgb_to_hls(r, g, b)[1]


@pytest.mark.parametrize("accent", ["#6c63ff", "#177b49", "#ffd400", "#0b1d3a"])
def test_family_four_distinct(accent):
    fam = Palette(accent).family
    assert set(fam) == {"accent", "dark", "light", "pale"}
    assert len(set(v.lower() for v in fam.values())) == 4
    assert fam["pale"].lower() not in ("#ffffff", "#fff")
    assert lightness(fam["dark"]) < lightness(fam["accent"]) < lightness(fam["light"]) < lightness(fam["pale"])


def test_clothes_must_be_muted():
    with pytest.raises(ValueError):
        Palette(clothes=("#ff0000",))


def _scene(ns="fp-", background=None):
    pal = Palette("#177b49")
    s = Scene(400, 300, pal, ns=ns, background=background)
    s.add(f'<path id="{s.uid("blob")}" d="{blob_path(200, 150, 150, 100, seed=1)}" fill="{pal.family["pale"]}"/>', z=0)
    s.add(f'<path id="{s.uid("arm")}" d="{tapered((100, 100), (180, 200), 20, 12)}" fill="{pal.skins[0]}"/>', z=1)
    return s


def test_scene_parses_and_is_flat():
    root = ET.fromstring(_scene().to_svg("Test"))
    assert root.get("viewBox") == "0 0 400 300"
    for bad in ("linearGradient", "radialGradient", "filter", "image", "text"):
        assert root.find(f".//{SVG}{bad}") is None, bad
    assert root.find(f"{SVG}title").text == "Test"
    assert root.get("data-fp-ns") == "fp-"
    assert len(root.get("data-fp-accent").split(",")) == 4


def test_ids_namespaced_and_disjoint():
    ids = {}
    for ns in ("a-", "b-"):
        root = ET.fromstring(_scene(ns=ns).to_svg("T"))
        ids[ns] = {e.get("id") for e in root.iter() if e.get("id")}
        assert ids[ns] and all(i.startswith(ns) for i in ids[ns])
    assert not (ids["a-"] & ids["b-"])


def _full_rects(svg):
    root = ET.fromstring(svg)
    return [r for r in root.iter(SVG + "rect")
            if float(r.get("x", 0)) <= 0 and float(r.get("y", 0)) <= 0
            and r.get("width") in ("100%", "400") and r.get("height") in ("100%", "300")]


def test_no_background_by_default():
    assert _full_rects(_scene().to_svg("T")) == []
    assert len(_full_rects(_scene(background="#ffffff").to_svg("T"))) == 1


def test_uid_unique_within_scene():
    s = Scene(10, 10, Palette())
    assert s.uid("x") != s.uid("x")


def test_scene_clips_to_its_canvas():
    """A figure cropped at the bottom edge must not spill over the page when the SVG is inlined."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(Scene(100, 80, Palette("#177b49")).to_svg("t"))
    assert root.get("overflow") == "hidden"


def test_palette_modern_and_classic_styles():
    mod = Palette("#6c63ff")
    cls = Palette("#6c63ff", style="classic")
    assert mod.neutral == "#090814"
    assert cls.neutral == "#2f2e41"
    assert mod.slate in mod.all_colours()
    with pytest.raises(ValueError):
        Palette(style="retro")


def test_limb_curve_flat_and_round_cuffs():
    d_flat = limb_curve((0, 0), (0, 100), 24, 14, bulge_pos=8, bulge_neg=1, round_start=True, round_end=False)
    d_round = limb_curve((0, 0), (0, 100), 24, 14, bulge_pos=8, bulge_neg=1, round_start=True, round_end=True)
    assert d_flat.startswith("M") and d_flat.endswith("Z") and "C" in d_flat
    assert d_round.count("A") == d_flat.count("A") + 1


def test_flat_shade_and_frame_rect():
    sh = flat_shade("#e6e6e6", 0.14)
    assert lightness(sh) < lightness("#e6e6e6")
    d = frame_rect(10, 20, 120, 80, 2, r=8)
    assert d.count("M") == 2 and d.count("Z") == 2


def test_flat_shade_preserves_skin_hue_band():
    """Shading any Modern or Classic skin tone with default flat_shade must never drift out of the
    10-45 deg skin band and trigger a false accent_hues failure in finish_check (past bug: #6b4239 -> 9.8 deg)."""
    import finish_check
    for style in ("modern", "classic"):
        pal = Palette("#177b49", style=style)
        for skin in pal.skins:
            for t in (0.08, 0.15, 0.17):
                shaded = flat_shade(skin, t)
                rgb = finish_check._rgb(shaded)
                assert not finish_check._saturated(rgb), (
                    f"flat_shade({skin!r}, {t}) -> {shaded} drifted into saturated accent band!"
                )


def test_place_traced_prefixes_ids_remaps_and_passes_gate(tmp_path):
    traced = tmp_path / "traced.svg"
    traced.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300">'
        '<title>Inner</title>'
        '<g id="mark">'
        '<ellipse id="blob" cx="200" cy="180" rx="160" ry="100" fill="#e8f3ea"/>'
        '<rect id="torso" x="170" y="90" width="60" height="80" rx="12" fill="#567c54"/>'
        '<rect id="legs" x="176" y="170" width="48" height="90" rx="8" fill="#14161a"/>'
        '</g></svg>\n',
        encoding="utf-8",
    )
    pal = Palette("#177b49")
    s = Scene(640, 440, pal, ns="hyb-")
    placed = place_traced(
        s, traced, x=40, y=100, scale=1.0,
        remap={"#567c54": "#177b49", "#14161a": "#090814", "#e8f3ea": "#e6f2ea"},
        z=10,
    )
    assert placed.bbox == (40.0, 100.0, 440.0, 400.0)
    from _fp_props import PROPS
    PROPS["ground"](s, 30, 610, 400, z=15)
    PROPS["card"](s, 450, 50, scale=0.95, tick=True, z=20)
    out = s.save(tmp_path / "hybrid.svg", "Hybrid test scene")
    svg = out.read_text(encoding="utf-8")
    assert 'id="hyb-mark"' in svg and 'id="hyb-torso"' in svg
    assert "#567c54" not in svg and "#177b49" in svg
    assert svg.count("<title") == 1
    import finish_check
    res = finish_check.check(out, route="people")
    assert res["fails"] == [], res


def test_scene_add_rejects_unprefixed_ids():
    """Real past mistake: Scene.add('<g id="mascot">...') silently built an SVG that failed finish_check."""
    s = Scene(400, 300, Palette("#177b49"))
    with pytest.raises(ValueError, match="unprefixed id"):
        s.add('<g id="mascot"><circle cx="50" cy="50" r="10" fill="#177b49"/></g>')
    # Prefixed id via scene.uid() succeeds
    s.add(f'<g id="{s.uid("mascot")}"><circle cx="50" cy="50" r="10" fill="#177b49"/></g>')


def test_person_draw_z_order_and_colour_key_validation():
    """Real past mistakes: Person(colours={'headwear': ...}) silently ignored the typo, and
    Person.draw(..., z=2) raised TypeError unlike every prop."""
    from _fp_person import Person
    from _fp_props import PROPS
    with pytest.raises(ValueError, match="use 'hijab' instead of 'headwear'"):
        Person(headwear="hijab", colours={"headwear": "#177b49"})
    with pytest.raises(ValueError, match="unknown colours keys"):
        Person(colours={"shirt": "#177b49"})

    pal = Palette("#177b49")
    s = Scene(600, 400, pal)
    desk = PROPS["desk"](s, 300, 360, z=1)
    assert "top" in desk.anchors and desk.anchors["top"][1] == desk.anchors["top_left"][1]
    Person(pose="stand", headwear="hijab", colours={"hijab": pal.family["dark"]}).draw(s, 200, 360, z=2)
    svg = s.to_svg("Z order test")
    assert svg.index('id="fp-desk"') < svg.index('id="fp-person"')
