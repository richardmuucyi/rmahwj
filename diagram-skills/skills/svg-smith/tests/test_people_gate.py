import re
import subprocess
import sys
from pathlib import Path

import pytest

import finish_check
from _fp_core import Palette, Scene
from _fp_person import Person
from _fp_props import PROPS

HERE = Path(__file__).resolve().parent
BROKEN = HERE / "fixtures" / "broken-flat-scene.svg"
SCRIPT = Path(finish_check.__file__)


def kit_scene(path: Path) -> Path:
    pal = Palette("#177b49")
    s = Scene(800, 500, pal)
    PROPS["blob"](s, 400, 260, rx=330, ry=200, seed=2)
    PROPS["ground"](s, 40, 760, 460)
    a = Person("sit", facing="right", skin=1, hair="bun", colours={"top": pal.clothes[1]}).draw(s, 300, 460)
    PROPS["chair"](s, a.anchors["seat"][0], 460, seat_y=a.anchors["seat"][1], z=-1)
    PROPS["desk"](s, 430, 460, top_y=a.anchors["seat"][1] - 60)
    PROPS["laptop"](s, 440, a.anchors["seat"][1] - 60, view="side")
    Person("point", facing="left", skin=3, hair="curly").draw(s, 620, 460)
    return s.save(path, "Two people at a laptop")


@pytest.fixture(scope="module")
def good(tmp_path_factory):
    return kit_scene(tmp_path_factory.mktemp("gate") / "good.svg")


def test_kit_scene_passes(good):
    r = finish_check.check(good, route="people")
    assert r["fails"] == [], r


def test_broken_fixture_fails():
    r = finish_check.check(BROKEN, route="people")
    for rule in ("gradient", "outline", "accent_hues", "unprefixed"):
        assert rule in r["fails"], (rule, r)


def test_text_fails(good, tmp_path):
    bad = tmp_path / "text.svg"
    bad.write_text(good.read_text(encoding="utf-8").replace("</svg>", '<text x="10" y="20">Hi</text></svg>'),
                   encoding="utf-8")
    assert "text" in finish_check.check(bad, route="people")["fails"]


def test_same_verdict_without_data_attrs(good, tmp_path):
    bare = tmp_path / "bare.svg"
    bare.write_text(re.sub(r' data-fp-(ns|accent)="[^"]*"', "", good.read_text(encoding="utf-8")), encoding="utf-8")
    a, b = finish_check.check(good, route="people"), finish_check.check(bare, route="people")
    assert b["fails"] == a["fails"] == []
    assert b["accent_hues"] == a["accent_hues"]


def test_result_keys(good):
    r = finish_check.check(good, route="people")
    for k in ("gradient", "filter", "image", "text", "outline", "fills", "accent_hues", "accent_area",
              "opacity", "unprefixed", "staircase", "fails"):
        assert k in r, k


def test_cli_exit_codes(good):
    bad = subprocess.run([sys.executable, str(SCRIPT), str(BROKEN), "--route", "people"], capture_output=True, text=True)
    ok = subprocess.run([sys.executable, str(SCRIPT), str(good), "--route", "people"], capture_output=True, text=True)
    assert bad.returncode == 1, bad.stdout + bad.stderr
    assert ok.returncode == 0, ok.stdout + ok.stderr


def test_flat_route_unchanged():
    r = finish_check.check(BROKEN, route="flat")
    assert "fails" in r and "accent_hues" not in r


def test_scripts_write_no_bytecode():
    # Every script in scripts/ (not a hand-synced list) must set dont_write_bytecode so __pycache__ never appears.
    for p in sorted(SCRIPT.parent.glob("*.py")):
        assert "dont_write_bytecode = True" in p.read_text(encoding="utf-8"), p.name


def test_staircase_auto_trace_rejected(good, tmp_path):
    """Real past mistake: bitmap auto-tracing baked 2px x 2px pixel-staircase cubic chains into a path
    while passing every other people-gate metric."""
    # 12 consecutive 2px staircase cubic segments on an 800x500 canvas (< 0.45% = 3.6px threshold)
    steps = "".join(f"C{100+2*i} {200+2*i} {101+2*i} {200+2*i} {102+2*i} {200+2*i}"
                    f"C{102+2*i} {201+2*i} {102+2*i} {201.5+2*i} {102+2*i} {202+2*i}"
                    for i in range(6))
    stair = f'<path id="fp-stair" d="M100 200{steps}L100 220Z" fill="#090814"/>'
    bad = tmp_path / "stair.svg"
    bad.write_text(good.read_text(encoding="utf-8").replace("</svg>", stair + "</svg>"), encoding="utf-8")
    r = finish_check.check(bad, route="people")
    assert "staircase" in r["fails"], r
    assert r["staircase"] >= 12, r


def test_nested_scale_does_not_leak_to_top_level_paths(good, tmp_path):
    """Real past bug: a nested <g transform="scale(0.4)"> caused _staircase_run() to scale EVERY
    top-level path by 0.4, falsely failing clean 8px geometric icons (arrows/checkmarks)."""
    nested = '<g id="fp-sub" transform="translate(500 200) scale(0.4 0.4)"><path d="M0 0L100 0L100 100Z" fill="#090814"/></g>'
    # Clean 6-segment 8px top-level checkmark icon (should be 8px > 3.6px, NOT falsely shrunk to 3.2px!)
    icon = '<path id="fp-icon" d="M100 100L108 100L108 108L116 108L116 116L100 116Z" fill="#177b49"/>'
    p = tmp_path / "nested_scale.svg"
    p.write_text(good.read_text(encoding="utf-8").replace("</svg>", nested + icon + "</svg>"), encoding="utf-8")
    r = finish_check.check(p, route="people")
    assert "staircase" not in r["fails"], r


def test_brand_hues_flag_allows_dual_brand_mascot_only_when_explicit(good, tmp_path):
    """Real past gap: pairing a fixed red brand mascot with a green brand palette always returned exit 1
    unless --brand-hues 2 is explicitly opted in (default stays strictly <=1)."""
    mascot = '<circle id="fp-mascot" cx="680" cy="220" r="26" fill="#ff352f"/>'
    p = tmp_path / "dual_brand.svg"
    p.write_text(good.read_text(encoding="utf-8").replace("</svg>", mascot + "</svg>"), encoding="utf-8")
    r1 = finish_check.check(p, route="people")
    assert "accent_hues" in r1["fails"], r1
    r2 = finish_check.check(p, route="people", brand_hues=2)
    assert r2["fails"] == [], r2
    cli_ok = subprocess.run([sys.executable, str(SCRIPT), str(p), "--route", "people", "--brand-hues", "2"],
                            capture_output=True, text=True)
    assert cli_ok.returncode == 0, cli_ok.stdout + cli_ok.stderr
