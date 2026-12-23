#!/usr/bin/env python3
"""ref_pairs.py - build the evidence a fresh grader needs to judge a redraw against its reference.

    python ref_pairs.py REFERENCE.png REDRAW.svg --out DIR --departures TEXT|@FILE|none [--scene SCENE.svg]
                        [--no-render]

For a figure redrawn from a reference (a mascot, a character, a traced logo). The redraw must sit in the
reference's own frame: its viewBox is the reference's pixel size, so the two line up crop for crop.

--departures is required: every change from the reference made on purpose (a recolour, a dropped or swapped prop,
a turned limb), as text, as @FILE, or `none`. The tool writes it into brief.md, so a grader is never left to fail a
deliberate change (a real round graded a crab PART only because its hand-edited brief left out the magnifier's
recolour). With --scene the redraw must be the figure that scene draws: at least 98% of its path data must appear
in the scene, or nothing is written (a real round paired a banner with another pose of the same crab).

Writes into DIR:
  pair-whole.png, pair-top-left.png, pair-top-right.png, pair-bottom-left.png, pair-bottom-right.png
               the reference on the LEFT, the redraw on the RIGHT, same crop, 2x, with rulers in reference
               pixels along the top and left. Hands, claws and feet sit in these crops: an overview at 320 px
               hides a badly drawn claw (a real round shipped one).
  scene.png    with --scene: the scene at 960 and 320 px wide.
  brief.md     the likeness grade brief from references/critic-brief.md, its paths filled in. Give it, word for
               word, to a fresh general-purpose agent that has not seen earlier rounds.
  evidence.json the sha256 of the redraw (and scene) these crops show. finish_check.py --graded DIR refuses a
               file whose hash differs, so a change made after grading is caught.

Save the grader's reply verbatim as DIR/grade-N.md; then `finish_check.py <file> --graded DIR` passes.
--no-render writes only brief.md and evidence.json (for tests).
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True   # no .pyc in the skill folder
HERE = Path(__file__).resolve().parent
BRIEF = HERE.parent / "references" / "critic-brief.md"
START, END = "<!-- likeness-brief:start -->", "<!-- likeness-brief:end -->"
QUADS = {"top-left": (0.0, 0.0), "top-right": (0.49, 0.0), "bottom-left": (0.0, 0.49), "bottom-right": (0.49, 0.49)}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def brief_text() -> str:
    text = BRIEF.read_text(encoding="utf-8")
    if START not in text or END not in text:
        raise SystemExit(f"{BRIEF} lost its {START} / {END} markers; the likeness brief lives between them")
    return text.split(START, 1)[1].split(END, 1)[0].strip()


NO_DEPARTURES = "There are no deliberate departures: grade every difference from the reference as a fault."
DEPARTURES_LEAD = "Deliberate departures from the reference"
SCENE_SHARE = 0.98
PATH_DATA = re.compile(r'\sd="([^"]+)"')


def departures_text(arg: str) -> str:
    """The brief's departures paragraph from --departures: free text, @FILE, or none."""
    if arg.strip().lower() == "none":
        return NO_DEPARTURES
    text = (Path(arg[1:]).read_text(encoding="utf-8") if arg.startswith("@") else arg).strip()
    if not text:
        raise SystemExit("--departures is empty: list the deliberate changes, or pass `none`")
    return text if text.startswith(DEPARTURES_LEAD) else (
        f"{DEPARTURES_LEAD}, made on purpose; do not grade these as faults: {text}")


def scene_share(redraw: Path, scene: Path) -> float:
    """Share of the redraw's distinct path data the scene also holds. A scene places the figure with a transform,
    so the figure's own path data are unchanged; another pose or prop variant shares far less (0.70 in the real case)."""
    own = set(PATH_DATA.findall(redraw.read_text(encoding="utf-8")))
    return len(own & set(PATH_DATA.findall(scene.read_text(encoding="utf-8")))) / len(own) if own else 0.0


def write_evidence(out: Path, reference: Path, redraw: Path, scene: Path | None, *, departures: str) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    ev = {"reference": str(reference.resolve()), "redraw": str(redraw.resolve()), "redraw_sha256": sha256(redraw),
          "scene": str(scene.resolve()) if scene else None, "scene_sha256": sha256(scene) if scene else None,
          "departures": departures, "made": dt.datetime.now().isoformat(timespec="seconds")}
    files = ", ".join(sorted(p.name for p in out.glob("*.png"))) or "(none rendered)"
    brief = (brief_text().replace("[DIR]", str(out.resolve())).replace("[FILES]", files)
             .replace("[SCENE]", "scene.png (the scene at 960 and 320 px wide)" if scene else "no scene"))
    (out / "brief.md").write_text(brief + "\n\n" + departures + "\n", encoding="utf-8")
    p = out / "evidence.json"
    p.write_text(json.dumps(ev, indent=2) + "\n", encoding="utf-8")
    return p


def _inner(svg_text: str) -> tuple[str, list[float]]:
    root = ET.fromstring(svg_text)
    vb = [float(v) for v in re.split(r"[\s,]+", (root.get("viewBox") or "").strip()) if v]
    return svg_text[svg_text.index(">", svg_text.index("<svg")) + 1:svg_text.rindex("</svg>")], vb


RULER_STEP, RULER_TOP, RULER_LEFT = 50, 26, 44


def add_rulers(png: Path, x: float, y: float, cw: float, ch: float, W: int, H: int) -> None:
    """Put rulers in reference pixels on the top of each half and down the left of a rendered pair, so a grader can
    say "redraw, about (540, 372)" instead of a position in the PNG (real rounds quoted "(1280,740) in
    pair-top-left.png", which mixes the 2x scale and the right half's offset and had to be converted by hand)."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.open(png).convert("RGB")
    k = im.width / (2 * W + 30)
    out = Image.new("RGB", (im.width + RULER_LEFT + 16, im.height + RULER_TOP + 10), "white")
    out.paste(im, (RULER_LEFT, RULER_TOP))
    d = ImageDraw.Draw(out)
    try:
        font = ImageFont.load_default(size=13)
    except TypeError:                                  # Pillow < 10.1
        font = ImageFont.load_default()
    first = lambda lo: int(-(-lo // RULER_STEP) * RULER_STEP)
    for ox in (0, W + 30):
        for v in range(first(x), int(x + cw) + 1, RULER_STEP):
            px = RULER_LEFT + k * (ox + (v - x) * W / cw)
            d.line([(px, RULER_TOP - 8), (px, RULER_TOP - 1)], fill="black")
            d.text((px, RULER_TOP - 9), str(v), fill="black", font=font, anchor="mb")
    for v in range(first(y), int(y + ch) + 1, RULER_STEP):
        py = RULER_TOP + k * (v - y) * H / ch
        d.line([(RULER_LEFT - 8, py), (RULER_LEFT - 1, py)], fill="black")
        d.text((RULER_LEFT - 10, py), str(v), fill="black", font=font, anchor="rm")
    out.save(png)


PAIR_PX = 1600


def _render_exact(h, svg_text: str, png: Path, width: int, height: int) -> None:
    """The pair alone, edge to edge at width x height: no contact-sheet frame or caption, so a ruler position is a
    fixed scale of the drawing (svg_render.py letterboxes into a captioned square, which shifts every position)."""
    from _svgkit import data_uri
    pg = h.page(width, height)
    pg.set_content(f"<body style='margin:0;background:#fff'><img id='i' style='display:block;width:{width}px;"
                   f"height:{height}px' src='{data_uri(svg_text)}'></body>")
    pg.wait_for_function("() => { const i=document.getElementById('i'); return i && i.complete && i.naturalWidth>0; }",
                         timeout=15000)
    png.write_bytes(pg.screenshot(type="png"))
    pg.close()


def _render(svg: Path, png: Path, sizes: str) -> None:
    subprocess.run([sys.executable, "-B", str(HERE / "svg_render.py"), str(svg), "--sizes", sizes, "--bg", "light",
                    "--out", str(png)], check=True, capture_output=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reference")
    ap.add_argument("redraw")
    ap.add_argument("--out", required=True)
    ap.add_argument("--scene")
    ap.add_argument("--departures", required=True,
                    help="the deliberate changes from the reference: text, @FILE, or none (written into brief.md)")
    ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args()
    ref, red, out = Path(a.reference), Path(a.redraw), Path(a.out)
    scene = Path(a.scene) if a.scene else None
    from PIL import Image
    w, h = Image.open(ref).size
    inner, vb = _inner(red.read_text(encoding="utf-8"))
    if len(vb) != 4 or abs(vb[2] - w) > 1 or abs(vb[3] - h) > 1:
        print(f"{red} viewBox {vb} is not the reference's frame 0 0 {w} {h}: draw the redraw in the reference's "
              f"pixel frame (scale it in the scene, not in the redraw file)", file=sys.stderr)
        return 2
    departures = departures_text(a.departures)
    if scene:
        share = scene_share(red, scene)
        if share < SCENE_SHARE:
            print(f"{scene} does not draw {red}: only {share:.0%} of the redraw's path data is in the scene "
                  f"(needs {SCENE_SHARE:.0%}). Pair each scene with the redraw it actually holds.", file=sys.stderr)
            return 2
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("grade-*.md"):
        print(f"note: {old.name} grades an earlier version; it stays, but finish_check ignores it once this "
              f"evidence is newer", file=sys.stderr)
    if not a.no_render:
        img = f'<image href="data:image/png;base64,{base64.b64encode(ref.read_bytes()).decode()}" width="{w}" height="{h}"/>'
        def pair(name: str, x: float, y: float, cw: float, ch: float) -> None:
            W, H = int(cw * 2), int(ch * 2)
            box = lambda src, ox: (f'<svg x="{ox}" y="0" width="{W}" height="{H}" viewBox="{x} {y} {cw} {ch}" '
                                   f'overflow="hidden">{src}</svg>')
            svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {2 * W + 30} {H}" width="{2 * W + 30}" '
                   f'height="{H}"><rect width="100%" height="100%" fill="#fff"/>{box(img, 0)}{box(inner, W + 30)}</svg>')
            _render_exact(h_, svg, out / f"pair-{name}.png", PAIR_PX, round(PAIR_PX * H / (2 * W + 30)))
            add_rulers(out / f"pair-{name}.png", x, y, cw, ch, W, H)
        from _svgkit import Harness
        with Harness() as h_:
            pair("whole", 0, 0, w, h)
            for name, (fx, fy) in QUADS.items():
                pair(name, round(fx * w), round(fy * h), round(0.51 * w), round(0.51 * h))
        if scene:
            _render(scene, out / "scene.png", "960,320")
        shutil.copyfile(ref, out / "reference.png")
    ev = write_evidence(out, ref, red, scene, departures=departures)
    print(f"{ev}\nGive {out / 'brief.md'} to a fresh general-purpose agent; save its reply verbatim as "
          f"{out / 'grade-N.md'}; then run finish_check.py <file> --graded {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
