"""--graded and the per-group staircase: each test replays a real mistake from the Hermit banner (2026-12-07)."""
import os
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

import finish_check
import ref_pairs

SCRIPT = Path(finish_check.__file__)


def redraw(tmp: Path, body: str = '<circle cx="20" cy="15" r="9" fill="#ee5a43"/>') -> tuple[Path, Path]:
    ref = tmp / "mascot.png"
    Image.new("RGBA", (40, 30), (238, 90, 67, 255)).save(ref)
    svg = tmp / "crab.svg"
    svg.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 30">{body}</svg>', encoding="utf-8")
    return ref, svg


def grade(folder: Path, n: int, overall: str) -> Path:
    time.sleep(0.05)                              # strictly newer than evidence.json
    g = folder / f"grade-{n}.md"
    g.write_text(f"1. Raised claw: PASS.\n\n**Overall: {overall}** (close to PASS)\n", encoding="utf-8")
    later = os.stat(folder / "evidence.json").st_mtime + 1
    os.utime(g, (later, later))
    return g


def test_author_never_grades_ungraded_redraw_fails(tmp_path):
    """Real past mistake: the author judged the crab's claws by eye and shipped; the owner found them badly drawn."""
    ref, svg = redraw(tmp_path)
    ev = tmp_path / "ev"
    ref_pairs.write_evidence(ev, ref, svg, None, departures=ref_pairs.NO_DEPARTURES)
    why = finish_check.grade_state(svg, ev)
    assert why and why.startswith("ungraded") and "grade-N.md" in why, why


def test_current_grade_passes(tmp_path):
    ref, svg = redraw(tmp_path)
    ev = tmp_path / "ev"
    ref_pairs.write_evidence(ev, ref, svg, None, departures=ref_pairs.NO_DEPARTURES)
    grade(ev, 1, "PART")
    assert finish_check.grade_state(svg, ev) is None


def test_change_after_grading_is_stale(tmp_path):
    """Real past mistake: after round 6 the lids and stalks were changed, and that version was nearly sent ungraded."""
    ref, svg = redraw(tmp_path)
    ev = tmp_path / "ev"
    ref_pairs.write_evidence(ev, ref, svg, None, departures=ref_pairs.NO_DEPARTURES)
    grade(ev, 6, "PART")
    svg.write_text(svg.read_text(encoding="utf-8").replace('r="9"', 'r="8"'), encoding="utf-8")
    why = finish_check.grade_state(svg, ev)
    assert why and "changed after" in why, why


def test_fail_grade_fails(tmp_path):
    ref, svg = redraw(tmp_path)
    ev = tmp_path / "ev"
    ref_pairs.write_evidence(ev, ref, svg, None, departures=ref_pairs.NO_DEPARTURES)
    grade(ev, 1, "FAIL")
    assert finish_check.grade_state(svg, ev).startswith("grade-fail")


def test_gate_cli_reports_ungraded(tmp_path):
    ref, svg = redraw(tmp_path)
    ev = tmp_path / "ev"
    ref_pairs.write_evidence(ev, ref, svg, None, departures=ref_pairs.NO_DEPARTURES)
    out = subprocess.run([sys.executable, str(SCRIPT), str(svg), "--graded", str(ev)], capture_output=True, text=True)
    assert out.returncode == 1 and "ungraded" in out.stdout, out.stdout


def test_brief_is_filled_from_the_reference_file(tmp_path):
    ref, svg = redraw(tmp_path)
    ev = tmp_path / "ev"
    ref_pairs.write_evidence(ev, ref, svg, None, departures=ref_pairs.NO_DEPARTURES)
    brief = (ev / "brief.md").read_text(encoding="utf-8")
    assert str(ev.resolve()) in brief and "Overall: PASS" in brief and "[DIR]" not in brief


def test_redraw_outside_reference_frame_refused(tmp_path):
    ref, svg = redraw(tmp_path)
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 420"></svg>', encoding="utf-8")
    out = subprocess.run([sys.executable, str(Path(ref_pairs.__file__)), str(ref), str(svg), "--out",
                          str(tmp_path / "ev"), "--departures", "none", "--no-render"], capture_output=True, text=True)
    assert out.returncode == 2 and "reference's frame" in out.stderr


def run_pairs(ref: Path, svg: Path, out: Path, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(Path(ref_pairs.__file__)), str(ref), str(svg), "--out", str(out),
                           "--no-render", *extra], capture_output=True, text=True)


def test_departures_must_be_stated(tmp_path):
    """Real past mistake: the reading banner's grader gave PART only because the magnifier's recolour was a
    deliberate change nobody had written into its brief (grade-polish-read, 2026-12-08)."""
    ref, svg = redraw(tmp_path)
    out = run_pairs(ref, svg, tmp_path / "ev")
    assert out.returncode == 2 and "--departures" in out.stderr, out.stderr
    assert not (tmp_path / "ev" / "brief.md").exists()


def test_departures_end_the_brief(tmp_path):
    ref, svg = redraw(tmp_path)
    assert run_pairs(ref, svg, tmp_path / "a", "--departures", "magnifier recoloured navy").returncode == 0
    brief = (tmp_path / "a" / "brief.md").read_text(encoding="utf-8").rstrip()
    assert brief.endswith("magnifier recoloured navy") and ref_pairs.DEPARTURES_LEAD in brief
    assert run_pairs(ref, svg, tmp_path / "b", "--departures", "none").returncode == 0
    assert (tmp_path / "b" / "brief.md").read_text(encoding="utf-8").rstrip().endswith(ref_pairs.NO_DEPARTURES)
    assert run_pairs(ref, svg, tmp_path / "c", "--departures", "  ").returncode != 0


def test_scene_that_does_not_draw_the_redraw_refused(tmp_path):
    """Real past mistake: the waving crab was paired with the sorting banner, whose crab holds a page; only 70% of
    the redraw's path data was in that scene, and the grader judged a figure the scene does not show (2026-12-08)."""
    ref, svg = redraw(tmp_path, '<path d="M1 1L9 9Z" fill="#000"/><path d="M5 5L20 20Z" fill="#111"/>'
                                '<path d="M2 2L3 3Z" fill="#222"/>')
    wrong = tmp_path / "scene-wrong.svg"
    wrong.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 320"><g transform="scale(2)">'
                     '<path d="M1 1L9 9Z"/><path d="M5 5L20 21Z"/><path d="M2 2L3 3Z"/></g></svg>', encoding="utf-8")
    out = run_pairs(ref, svg, tmp_path / "ev", "--departures", "none", "--scene", str(wrong))
    assert out.returncode == 2 and "does not draw" in out.stderr and "67%" in out.stderr, out.stderr
    right = tmp_path / "scene-right.svg"
    right.write_text(wrong.read_text(encoding="utf-8").replace("L20 21Z", "L20 20Z"), encoding="utf-8")
    assert run_pairs(ref, svg, tmp_path / "ev2", "--departures", "none", "--scene", str(right)).returncode == 0


def test_staircase_is_attributed_per_group():
    """Real past mistake: a banner's staircase of 17 was put down to its label glyphs alone without a check; per
    group the labels gave 17 and the traced crab also failed with 7."""
    steps = "".join(f" L{10 + i * 2} {10 + (i % 2) * 2}" for i in range(8))
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 500">'
           f'<g id="s-tabs"><path d="M10 10{steps}"/></g>'
           f'<g id="s-crab"><g transform="scale(0.44)"><path d="M10 10 L200 10 L200 200 Z"/></g></g></svg>')
    groups = finish_check._staircase_run(svg, by_group=True)
    assert groups.get("s-tabs", 0) >= 8 and groups.get("s-crab", 0) == 0, groups
    assert finish_check._staircase_run(svg) == groups["s-tabs"]


def test_rulers_read_in_reference_pixels(tmp_path):
    """Real past mistake: graders placed faults as "(1280,740) in pair-top-left.png", a position in the 2x PNG with
    the right half's offset folded in, so every fix needed a hand conversion back to the drawing (2026-12-08).
    The ruler tick for x=300 must sit over the redraw's own x=300, and a label must be there to read."""
    ref = tmp_path / "ref.png"
    Image.new("RGB", (400, 300), "white").save(ref)
    svg = tmp_path / "fig.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300">'
                   '<rect x="299" y="0" width="2" height="300" fill="#000"/></svg>', encoding="utf-8")
    out = subprocess.run([sys.executable, str(Path(ref_pairs.__file__)), str(ref), str(svg), "--out",
                          str(tmp_path / "ev"), "--departures", "none"], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    im = Image.open(tmp_path / "ev" / "pair-whole.png").convert("L")
    top, half = ref_pairs.RULER_TOP, im.width // 2
    body = [c for c in range(half, im.width) if im.getpixel((c, top + 40)) < 100]
    ticks = [c for c in range(half, im.width) if im.getpixel((c, top - 3)) < 100]
    assert body and ticks, (body, ticks)
    line = sum(body) / len(body)
    assert min(abs(t - line) for t in ticks) <= 2, (line, ticks)
    labels = [c for c in range(im.width) if any(im.getpixel((c, r)) < 100 for r in range(2, top - 10))]
    assert labels, "no ruler labels drawn"
