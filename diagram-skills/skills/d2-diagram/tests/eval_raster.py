#!/usr/bin/env python3
"""Prove rasterize.py pins the colour set -- light by default -- and invents nothing.

A d2 SVG rendered with a dark theme carries BOTH colour sets: the light one as the
base, the dark one behind `@media (prefers-color-scheme:dark)`. A browser picks one
from the operating system, so on a machine in dark mode a "light" PNG came out dark,
and nothing in the output said so. rasterize.py now always pins the answer, light
unless `--color-scheme dark` is passed, so the OS setting never reaches the PNG.

Four cases with known outcomes, judged by the canvas corner pixel:

    dual-theme  (no flag)             must be LIGHT  the default; this failed on a dark-mode OS
    dual-theme  --color-scheme light  must be LIGHT  explicit light matches the default
    dual-theme  --color-scheme dark   must be DARK   the flag works in both directions
    light-only  --color-scheme dark   must be LIGHT  no dark set exists, so none is faked

`light-only` is the negative control. A flag that darkened every PNG it touched would
pass the first three cases and still be wrong. The source SVG must also come out of every
run byte-identical, because the rewrite belongs on a temporary copy, never the file the
user keeps.

Known limit: on a machine whose OS is in light mode, the no-flag case passes even if
the default regresses, because the browser would pick light anyway. So one more check
does not depend on the machine: pinning the dual-theme SVG must leave no
prefers-color-scheme query for any OS to answer.

One more case checks the PNG keeps the SVG's whole height. `raster/bottom-bar.svg`
(1200 x 400) has a blue bar in its top 10 px and a red bar in its bottom 10 px. Headless
Chromium's page area is shorter than `--window-size`, so a window as tall as the SVG
gave a PNG of the right size with its bottom ~88 px blank: the red bar was gone, and on
a diagram rendered with `d2 --pad 40` so were the key and the caption. Both bars must
be in the PNG at --scale 1 and --scale 2.

The last cases check that the picture is COMPLETE. Chrome paints a page in tiles and has a
limit on the memory for them; past it, it leaves tiles out and still exits 0. A 6584 x 3494
diagram at --scale 2 came out more than half blank and was reported as OK.

    big picture              an 8100 x 4500 grid at --scale 2; every cell must hold its mark
    whole / hole             the check itself: silent on a whole PNG, and it must report one
                             with a 256 px square wiped out, on white and on transparent
    unreadable PNG           no answer from the check is an error, never a pass
    too little memory        Chrome is held to 64 MB: rasterize.py must fail, name the PNG as
                             incomplete, and leave the PNG that was there before untouched

`hole` and `too little memory` are the negative controls: with the check switched off, both
must go WRONG. The grid is judged here with Pillow, not with the check it would be testing.

Usage:
    python tests/eval_raster.py
    python tests/eval_raster.py --verbose

Exit 0 only when every case produced exactly its expected outcome.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "raster"
OUT = HERE / "_out" / "raster"
SCRIPTS = HERE.parent / "scripts"

sys.path.insert(0, str(SCRIPTS))
import rasterize  # noqa: E402
from rasterize import SCHEME_QUERY, pin_scheme  # noqa: E402

# (fixture, --color-scheme value or None for the default, expected corner)
CASES = [
    ("dual-theme", None, "LIGHT"),
    ("dual-theme", "light", "LIGHT"),
    ("dual-theme", "dark", "DARK"),
    ("light-only", "dark", "LIGHT"),
]


def render(name: str) -> Path:
    svg = OUT / (name + ".svg")
    proc = subprocess.run([sys.executable, str(SCRIPTS / "render.py"),
                           str(FIXTURES / (name + ".d2")), "-o", str(svg)],
                          capture_output=True, text=True)
    if proc.returncode != 0 or not svg.is_file():
        sys.exit("could not render %s:\n%s" % (name, (proc.stdout + proc.stderr).strip()))
    return svg


def corner(png: Path) -> str:
    """LIGHT or DARK from the luma of a canvas-corner pixel; BLANK if nothing was drawn.

    The corner alone would pass an empty white page as LIGHT, so a picture whose
    brightest and darkest pixels sit close together counts as a failed render.
    """
    img = Image.open(png).convert("RGB")
    lo, hi = img.convert("L").getextrema()
    if hi - lo < 60:
        return "BLANK"
    r, g, b = img.getpixel((2, 2))
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    return "LIGHT" if luma > 128 else "DARK"


CELL_W, CELL_H = 100, 50  # CSS px of one cell of the big grid


def big_grid(cols: int, rows: int) -> str:
    """An SVG of cols x rows cells, each with a dark mark and a label, so that no tile is one flat colour."""
    cells = "".join(
        '<path d="M%d %dh60" stroke="#104994" stroke-width="8"/><text x="%d" y="%d" font-size="16">%d.%d</text>'
        % (x * CELL_W + 20, y * CELL_H + 15, x * CELL_W + 20, y * CELL_H + 40, x, y)
        for y in range(rows) for x in range(cols))
    w, h = cols * CELL_W, rows * CELL_H
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
            '<rect width="100%%" height="100%%" fill="#E8F0FA"/>%s</svg>' % (w, h, w, h, cells))


def cells_without_mark(png: Path, cols: int, rows: int, scale: int) -> int:
    """How many cells of the big grid do not show their dark mark where it was drawn."""
    img = Image.open(png).convert("L")
    return sum(img.getpixel(((x * CELL_W + 50) * scale, (y * CELL_H + 15) * scale)) > 128
               for y in range(rows) for x in range(cols))


def check_complete(verbose: bool) -> int:
    """The cases for a picture Chrome did not finish painting. Returns how many went wrong."""
    bad = 0

    def report(ok: bool, label: str, got: str, detail: str = "") -> None:
        nonlocal bad
        bad += not ok
        print("%-5s %-34s %s" % ("OK" if ok else "WRONG", label, got))
        if detail and (verbose or not ok):
            print("        %s" % detail.strip().replace("\n", "\n        "))

    Image.MAX_IMAGE_PIXELS = None  # the big grid is a picture of our own, not a decompression bomb
    cols, rows, scale = 81, 90, 2  # 16200 x 9000 px: without the memory limit over 90% came out blank in every run;
    # at 13200 x 7000 px it was some runs only (Chrome 146)
    big = OUT / "big.svg"
    big.write_text(big_grid(cols, rows), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPTS / "rasterize.py"), str(big), "--scale", str(scale),
                           "--out-dir", str(OUT / "big")], capture_output=True, text=True)
    png = OUT / "big" / "big.png"
    missing = cells_without_mark(png, cols, rows, scale) if png.is_file() else cols * rows
    report(proc.returncode == 0 and missing == 0, "big picture is whole",
           "exit=%d cells missing=%d of %d" % (proc.returncode, missing, cols * rows), proc.stdout + proc.stderr)

    if not hasattr(rasterize, "blank_share"):
        report(False, "the check for blank parts", "rasterize.py has no blank_share()")
        return bad

    browser = rasterize.find_browser()
    small = OUT / "small.svg"
    small.write_text(big_grid(12, 16).replace('<rect width="100%" height="100%" fill="#E8F0FA"/>', ""), encoding="utf-8")
    for background in ("white", "transparent"):
        out = OUT / ("small-" + background)
        proc = subprocess.run([sys.executable, str(SCRIPTS / "rasterize.py"), str(small), "--scale", "2",
                               "--background", background, "--out-dir", str(out)], capture_output=True, text=True)
        whole = out / "small.png"
        if not whole.is_file():
            report(False, "whole, on " + background, "NO PNG", proc.stdout + proc.stderr)
            continue
        hole = out / "hole.png"
        img = Image.open(whole)
        img.paste((255, 255, 255) if img.mode == "RGB" else (0, 0, 0, 0), (512, 512, 768, 768))
        img.save(hole)
        text = small.read_text(encoding="utf-8")
        for name, path, want in (("whole", whole, False), ("hole", hole, True)):
            share = rasterize.blank_share(browser, text, path, background)
            report((share > 0) == want, "%s, on %s" % (name, background), "blank share=%.4f" % share)

    broken = OUT / "broken.png"
    broken.write_bytes(b"not a picture")
    try:
        got, ok = "blank share=%s" % rasterize.blank_share(browser, small.read_text(encoding="utf-8"), broken, "white"), False
    except RuntimeError as e:
        got, ok = "RuntimeError: %s" % e, True
    report(ok, "unreadable PNG is an error", got)

    out = OUT / "little-memory"
    out.mkdir()
    kept = out / "big.png"
    kept.write_bytes(b"the picture from before")
    said, argv, limit = io.StringIO(), sys.argv, rasterize.paint_memory_mb
    try:
        sys.argv = ["rasterize.py", str(big), "--scale", str(scale), "--out-dir", str(out)]
        rasterize.paint_memory_mb = lambda *a: 64
        with contextlib.redirect_stdout(said):
            code = rasterize.main()
    finally:
        sys.argv, rasterize.paint_memory_mb = argv, limit
    same = kept.read_bytes() == b"the picture from before"
    report(code == 1 and "incomplete" in said.getvalue() and same and [p.name for p in out.iterdir()] == ["big.png"],
           "too little memory is caught", "exit=%s old PNG kept=%s" % (code, same), said.getvalue())
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    svgs = {name: render(name) for name in {c[0] for c in CASES}}
    before = {n: hashlib.sha256(p.read_bytes()).hexdigest() for n, p in svgs.items()}

    bad = 0
    for name, scheme, want in CASES:
        label = "%s --color-scheme %s" % (name, scheme or "(default)")
        case_dir = OUT / ("%s-%s" % (name, scheme or "default"))
        cmd = [sys.executable, str(SCRIPTS / "rasterize.py"), str(svgs[name]),
               "--scale", "1", "--out-dir", str(case_dir)]
        if scheme:
            cmd += ["--color-scheme", scheme]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        png = case_dir / (name + ".png")
        got = corner(png) if proc.returncode == 0 and png.is_file() else "NO PNG"
        ok = got == want
        bad += not ok
        print("%-5s %-34s expected=%-5s got=%s" % ("OK" if ok else "WRONG", label, want, got))
        if args.verbose or not ok:
            print("        %s" % (proc.stdout + proc.stderr).strip().replace("\n", "\n        "))

    text = svgs["dual-theme"].read_text(encoding="utf-8")
    pinned, n = pin_scheme(text, "light")
    left = len(SCHEME_QUERY.findall(pinned))
    ok = n > 0 and left == 0
    bad += not ok
    print("%-5s %-34s replaced=%d left=%d" % ("OK" if ok else "WRONG",
                                             "no query left for the OS", n, left))

    # The PNG must keep the SVG's whole height: the bottom bar is the case that failed.
    for scale in (1, 2):
        case_dir = OUT / ("bottom-bar-x%d" % scale)
        proc = subprocess.run([sys.executable, str(SCRIPTS / "rasterize.py"),
                               str(FIXTURES / "bottom-bar.svg"), "--scale", str(scale),
                               "--out-dir", str(case_dir)], capture_output=True, text=True)
        png = case_dir / "bottom-bar.png"
        if proc.returncode != 0 or not png.is_file():
            got = "NO PNG"
        else:
            img = Image.open(png).convert("RGB")
            w, h = img.size
            top, bottom = img.getpixel((w // 2, 2 * scale)), img.getpixel((w // 2, h - 3 * scale))
            got = "%dx%d top=%s bottom=%s" % (w, h, top, bottom)
            ok = (w, h) == (1200 * scale, 400 * scale) and top == (0, 0, 255) and bottom == (255, 0, 0)
        ok = proc.returncode == 0 and png.is_file() and ok
        bad += not ok
        print("%-5s %-34s %s" % ("OK" if ok else "WRONG", "bottom bar kept at --scale %d" % scale, got))
        if args.verbose or not ok:
            print("        %s" % (proc.stdout + proc.stderr).strip().replace("\n", "\n        "))

    bad += check_complete(args.verbose)

    for name, svg in svgs.items():
        if hashlib.sha256(svg.read_bytes()).hexdigest() != before[name]:
            bad += 1
            print("WRONG %s.svg was modified -- the rewrite must go on a temporary copy" % name)
    leftovers = sorted(p.name for p in OUT.rglob(".raster_*"))
    if leftovers:
        bad += 1
        print("WRONG temporary files left behind: %s" % ", ".join(leftovers))

    print()
    if bad:
        print("%d check(s) behaved unexpectedly -- see the WRONG lines above" % bad)
        return 1
    print("all raster controls behaved as expected")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
