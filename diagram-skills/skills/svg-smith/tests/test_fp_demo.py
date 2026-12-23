import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

import finish_check
import flat_people

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "flat_people_demo.py"
SCENES = ("at-laptop.svg", "chart-talk.svg", "megaphone.svg", "reader.svg")


def _demo():
    spec = importlib.util.spec_from_file_location("flat_people_demo", EXAMPLE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("demo")
    return out, _demo().build(out, "#177b49")


def test_demo_writes_five(built):
    out, paths = built
    assert len(paths) == 5 and all(p.exists() for p in paths)
    assert {p.name for p in paths} == set(SCENES) | {"pose-sheet.svg"}


@pytest.mark.parametrize("name", SCENES)
def test_demo_scenes_pass_gate(built, name):
    out, _ = built
    r = finish_check.check(out / name, route="people")
    assert r["fails"] == [], r


@pytest.mark.parametrize("name", SCENES)
def test_demo_scenes_small(built, name):
    out, _ = built
    assert (out / name).stat().st_size < 30_000


def test_demo_cli(tmp_out):
    r = subprocess.run([sys.executable, flat_people.__file__, "--demo", str(tmp_out), "--accent", "#6c63ff"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (tmp_out / "reader.svg").exists()


def test_demo_never_writes_next_to_itself():
    before = set(EXAMPLE.parent.iterdir())
    assert all(p.suffix != ".svg" for p in before)


@pytest.mark.parametrize("name", [n[:-4] for n in SCENES])
def test_demo_figures_fill_the_frame_and_crop_at_the_bottom(name):
    """The portal set: figures fill most of the height and are cut off by the bottom edge, not stood on a line."""
    mod = _demo()
    scene, people, *_ = mod.SCENES[name](flat_people.Palette("#177b49"))
    H = scene.height
    visible = max(min(p.bbox[3], H) - max(p.bbox[1], 0) for p in people)
    assert visible >= 0.7 * H, (name, visible, H)
    assert any(p.bbox[3] > H + 5 for p in people), name


def test_megaphone_hand_clear_of_the_face():
    mod = _demo()
    _, (me,), _, _ = mod.SCENES["megaphone"](flat_people.Palette("#177b49"))
    u = mod.STAND_TALL / 7.5
    (hx, hy), (cx, cy) = me.anchors["right_hand"], me.anchors["head"]
    assert ((hx - cx) / (0.52 * u)) ** 2 + ((hy - cy) / (0.6 * u)) ** 2 > 1.5 ** 2


def test_phone_clear_of_the_chart():
    mod = _demo()
    _, _, _, props = mod.SCENES["chart-talk"](flat_people.Palette("#177b49"))
    a, b = props["phone"].bbox, props["chart"].bbox
    assert a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1], (a, b)
