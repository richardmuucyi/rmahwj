#!/usr/bin/env python3
"""Rasterize a D2-produced SVG to PNG using a headless Chromium browser.

Why this exists: d2's own PNG/PDF/PPTX/GIF export is broken on this machine. Those
formats work by downloading a Playwright driver, and d2 v0.7.1 pins Playwright 1.47.2
whose download hosts have been retired -- every mirror returns 404. See references/cli.md.

A headless browser is the *correct* fallback rather than a convenient one: D2 embeds
Markdown as HTML <foreignObject>, which only an HTML-capable renderer draws. A pure SVG
rasteriser (rsvg-convert, Inkscape, cairosvg) silently drops those blocks.

The SVG is wrapped in a minimal HTML page at its natural pixel size before shooting, so
the browser cannot scale-to-fit and surprise you with a soft or cropped image.

The window is opened TALLER than the SVG and the PNG is then cut back to the SVG's
height. In `--headless=new`, `--window-size` sets the outer window and the page area is
about 88 CSS px shorter, while the screenshot keeps the window's size: a window exactly
as tall as the SVG gave a PNG of the right size whose bottom ~88 px were blank. d2's
default 100 px padding hid that; with `--pad 40` it cut off a diagram's key and caption.
tests/eval_raster.py checks a bar in an SVG's bottom 10 px survives.

Chrome paints a page in tiles and has a limit on the memory for them. Past it, it leaves
tiles out, exits 0, and the PNG has the right size with parts of it blank: a 6584 x 3494
diagram at --scale 2 lost more than half, in some runs and not in others. So the limit is
raised to suit the picture (paint_memory_mb), and every PNG is then compared with its SVG,
drawn again on a canvas, where nothing is left out (blank_share). A PNG that is incomplete
or cannot be checked is a FAIL, and it never replaces the PNG that was there before.

An SVG rendered with --dark-theme (or `dark-theme-id`) carries BOTH colour sets, the
dark one behind `@media (prefers-color-scheme:dark)`, and a browser answers that query
from the operating system. On a machine in dark mode, a PNG meant for a light document
came out dark, silently. So the answer is always pinned: --color-scheme light (the
default) or dark rewrites every prefers-color-scheme query in a temporary copy to a
constant-true or constant-false width query. The SVG you keep is never touched, and the
OS setting never reaches the PNG. The flag picks between the sets an SVG carries; it
cannot invent one, so a light-only SVG stays light under --color-scheme dark.

Usage:
    python rasterize.py diagram.svg [more.svg ...] [--scale 2] [--out-dir DIR]
                                    [--background white|transparent]
                                    [--color-scheme light|dark]

--scale 2 gives a 2x pixel-density image (the usual choice for docs and slides).
Exit code is non-zero if any file failed.
"""

from __future__ import annotations

import argparse
import base64
import os
import re
import shutil
import subprocess
import sys
import struct
import tempfile
import zlib
from pathlib import Path

BROWSERS = [
    Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"),
    Path("C:/Program Files/Microsoft/Edge/Application/msedge.exe"),
    Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
    Path("C:/Program Files (x86)/Google/Chrome/Application/chrome.exe"),
    Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
]


SCHEME_QUERY = re.compile(r"\(\s*prefers-color-scheme\s*:\s*(light|dark)\s*\)")


def pin_scheme(svg_text: str, scheme: str) -> tuple[str, int]:
    """Make every prefers-color-scheme query answer as `scheme`; return (text, count).

    Only the feature is replaced, so `screen and (...)` and `not (...)` keep their logic.
    Width queries stand in because an SVG image always has a viewport wider than 0px.
    """
    always, never = "(min-width:0px)", "(max-width:0px)"
    return SCHEME_QUERY.subn(lambda m: always if m.group(1) == scheme else never, svg_text)


def find_browser() -> str:
    for name in ("chromium", "google-chrome", "chrome", "msedge", "microsoft-edge"):
        found = shutil.which(name)
        if found:
            return found
    for c in BROWSERS:
        if c.is_file():
            return str(c)
    sys.exit(
        "No Chromium-based browser found. Install Chrome or Edge, or pass one on PATH.\n"
        "A pure SVG rasteriser is NOT a substitute -- it drops D2's Markdown blocks."
    )


# Window height added below the SVG, in CSS px. Must exceed the window chrome that
# --headless=new takes off the page area (about 88 px when measured).
WINDOW_SLACK = 400


def paint_memory_mb(w: int, h: int, scale: float) -> int:
    """The memory limit to give Chrome for painted tiles: four times the picture's raw size.

    Measured on Chrome 146 with 410 MB of raw pixels: 512 MB left parts blank, 768 MB did not.
    It is a limit, not a reservation, so a small picture uses no more than before.
    """
    raw = w * scale * h * scale * 4 / 2**20
    return max(1024, round(raw * 4))


# Runs in the browser. Draws the SVG and the PNG at the same size (at most 4096 px a side) and
# counts the 16 px blocks where the SVG has something and the PNG, there and in every block
# around it, is one flat colour. The blocks around it keep a dash or a line that lands a pixel
# to the side from counting; a tile Chrome left out is at least 256 px, so it always holds some.
COMPARE_JS = """
window.onload = () => {
  let said;
  try {
    const [svg, png] = document.images, B = 16;
    if (!png.naturalWidth) throw 'the PNG cannot be read';
    if (!svg.naturalWidth) throw 'the SVG cannot be read';
    const s = Math.min(1, 4096 / Math.max(png.naturalWidth, png.naturalHeight));
    const w = Math.round(png.naturalWidth * s), h = Math.round(png.naturalHeight * s);
    const pixels = (img) => {
      const c = document.createElement('canvas'); c.width = w; c.height = h;
      const x = c.getContext('2d', {willReadFrequently: true});
      x.fillStyle = GROUND; x.fillRect(0, 0, w, h);
      x.imageSmoothingQuality = 'high'; x.drawImage(img, 0, 0, w, h);
      return x.getImageData(0, 0, w, h).data;
    };
    const want = pixels(svg), got = pixels(png);
    const nx = Math.ceil(w / B), ny = Math.ceil(h / B);
    // Colour range and mean of one block, `inset` px in from its edges.
    const block = (d, bx, by, inset) => {
      const lo = [255, 255, 255], hi = [0, 0, 0], sum = [0, 0, 0]; let n = 0;
      for (let y = by * B + inset; y < Math.min(h, by * B + B - inset); y++)
        for (let x = bx * B + inset; x < Math.min(w, bx * B + B - inset); x++) {
          n++;
          for (let c = 0; c < 3; c++) {
            const v = d[4 * (y * w + x) + c];
            lo[c] = Math.min(lo[c], v); hi[c] = Math.max(hi[c], v); sum[c] += v;
          }
        }
      return {n, range: Math.max(...hi.map((v, c) => v - lo[c])), mean: sum.map((v) => v / n)};
    };
    const flat = new Uint8Array(nx * ny), differs = new Uint8Array(nx * ny);
    for (let y = 0; y < ny; y++)
      for (let x = 0; x < nx; x++) {
        const g = block(got, x, y, 0), t = block(want, x, y, 2), i = y * nx + x;
        flat[i] = g.range <= 3;
        differs[i] = t.n > 0 && (t.range > 24 || t.mean.some((v, c) => Math.abs(v - g.mean[c]) > 12));
      }
    let blank = 0;
    for (let y = 0; y < ny; y++)
      for (let x = 0; x < nx; x++) {
        let hit = differs[y * nx + x];
        for (let j = Math.max(0, y - 1); hit && j <= Math.min(ny - 1, y + 1); j++)
          for (let i = Math.max(0, x - 1); hit && i <= Math.min(nx - 1, x + 1); i++)
            hit = flat[j * nx + i];
        if (hit) blank++;
      }
    said = 'blank ' + blank + ' of ' + nx * ny;
  } catch (e) { said = 'error ' + e; }
  document.title = 'compared: ' + said;
};
"""


def blank_share(browser: str, svg_text: str, png: Path, background: str) -> float:
    """The share of the picture, 0 to 1, that the SVG draws and the PNG has left blank.

    Raises RuntimeError when the browser gives no answer: a check that did not run is not a pass.
    """
    # On a transparent ground both are laid on a colour no diagram is likely to use, so that
    # white content still shows against it.
    ground = "#ffffff" if background == "white" else "#7f9f5f"

    def data_uri(kind: str, body: bytes) -> str:
        return f"data:image/{kind};base64,{base64.b64encode(body).decode('ascii')}"

    # The page goes in the system's temp folder. Both pictures are inside it, so the browser
    # needs no permission to read other files.
    with tempfile.TemporaryDirectory(prefix="raster_check_") as tmp:
        page = Path(tmp) / "compare.html"
        page.write_text(
            "<!doctype html><meta charset='utf-8'>"
            f"<script>const GROUND = '{ground}';{COMPARE_JS}</script>"
            f"<img src='{data_uri('svg+xml', svg_text.encode('utf-8'))}'>"
            f"<img src='{data_uri('png', png.read_bytes())}'>",
            encoding="utf-8",
        )
        try:
            proc = subprocess.run([browser, "--headless=new", "--disable-gpu", "--dump-dom", page.as_uri()],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        except subprocess.TimeoutExpired:
            raise RuntimeError("the browser gave no answer in 120 s") from None
    said = re.search(r"<title>compared: (?:blank (\d+) of (\d+)|error (.*?))</title>", proc.stdout, re.S)
    if not said:
        raise RuntimeError("the browser gave no answer")
    if said.group(3) is not None:
        raise RuntimeError(said.group(3))
    return int(said.group(1)) / int(said.group(2))


def png_size(png: Path) -> tuple[int, int]:
    """Width and height from a PNG's IHDR chunk."""
    head = png.read_bytes()[:24]
    return struct.unpack(">II", head[16:24])


def crop_png_height(png: Path, height: int) -> None:
    """Keep the top `height` rows of a non-interlaced PNG; no image library needed.

    Each scanline's filter reads only the row above it, so dropping trailing rows of
    the decompressed data leaves the kept rows valid; only IHDR and IDAT are rewritten.
    """
    data = png.read_bytes()
    pos, chunks = 8, []
    while pos < len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        chunks.append((data[pos + 4:pos + 8], data[pos + 8:pos + 8 + n]))
        pos += 12 + n
    ihdr = chunks[0][1]
    width, old_h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", ihdr)
    if height > old_h:
        raise ValueError(f"screenshot is {old_h} px tall, shorter than the {height} px wanted")
    if interlace:
        raise ValueError("interlaced PNG; cannot cut rows without decoding")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    row = 1 + (width * channels * depth + 7) // 8
    raw = zlib.decompress(b"".join(c for t, c in chunks if t == b"IDAT"))[:row * height]

    def chunk(kind: bytes, body: bytes) -> bytes:
        return (struct.pack(">I", len(body)) + kind + body
                + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF))

    out = [data[:8], chunk(b"IHDR", ihdr[:4] + struct.pack(">I", height) + ihdr[8:])]
    idat_done = False
    for kind, body in chunks[1:]:
        if kind == b"IDAT":
            if not idat_done:
                out.append(chunk(b"IDAT", zlib.compress(raw, 9)))
                idat_done = True
            continue
        out.append(chunk(kind, body))
    png.write_bytes(b"".join(out))


def svg_size(path: Path) -> tuple[int, int]:
    """Natural pixel size from the SVG root tag, falling back to the viewBox."""
    head = path.read_text(encoding="utf-8", errors="replace")[:4000]
    w = re.search(r'<svg[^>]*\bwidth="([\d.]+)', head)
    h = re.search(r'<svg[^>]*\bheight="([\d.]+)', head)
    if w and h:
        return int(float(w.group(1))), int(float(h.group(1)))
    vb = re.search(r'viewBox="[\d.\-]+ [\d.\-]+ ([\d.]+) ([\d.]+)"', head)
    if vb:
        return int(float(vb.group(1))), int(float(vb.group(2)))
    sys.exit(f"could not determine pixel size of {path}")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("svgs", nargs="+")
    p.add_argument("--scale", type=float, default=2.0,
                   help="pixel density multiplier (default 2)")
    p.add_argument("--out-dir", default=None,
                   help="where PNGs land (default: beside each SVG)")
    p.add_argument("--background", default="white", choices=["white", "transparent"])
    p.add_argument("--color-scheme", default="light", choices=["light", "dark"],
                   help="which colour set a dual-theme SVG shows "
                        "(default: light; the OS setting is never used)")
    args = p.parse_args()

    browser = find_browser()
    failures = 0

    for s in args.svgs:
        src = Path(s).resolve()
        if not src.is_file():
            print(f"FAIL  {src}  (not found)")
            failures += 1
            continue

        w, h = svg_size(src)
        out_dir = Path(args.out_dir).resolve() if args.out_dir else src.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        png = out_dir / (src.stem + ".png")
        # Shot under another name first: only a complete picture may replace the one that is there.
        new = out_dir / f".raster_{src.stem}.png"

        # Temporary files go beside the SVG so relative hrefs resolve under file://.
        shot = src
        pinned = None
        text, n = pin_scheme(src.read_bytes().decode("utf-8", errors="replace"),
                             args.color_scheme)
        if n:
            pinned = src.parent / f".raster_{src.stem}.svg"
            pinned.write_bytes(text.encode("utf-8"))
            shot = pinned
        elif args.color_scheme == "dark":
            print(f"note  {src.name} has no prefers-color-scheme query; "
                  f"--color-scheme dark changes nothing")

        bg = "#ffffff" if args.background == "white" else "transparent"
        wrapper = src.parent / f".raster_{src.stem}.html"
        wrapper.write_text(
            "<!doctype html><meta charset='utf-8'>"
            f"<style>html,body{{margin:0;padding:0;background:{bg}}}"
            f"img{{display:block;width:{w}px;height:{h}px}}</style>"
            f"<img src='{shot.name}'>",
            encoding="utf-8",
        )

        cmd = [
            browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            f"--force-device-scale-factor={args.scale}",
            f"--window-size={w},{h + WINDOW_SLACK}",
            f"--force-gpu-mem-available-mb={paint_memory_mb(w, h + WINDOW_SLACK, args.scale)}",
            f"--screenshot={new}",
            wrapper.as_uri(),
        ]
        if args.background == "transparent":
            cmd.insert(1, "--default-background-color=00000000")

        proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        wrapper.unlink(missing_ok=True)
        if pinned:
            pinned.unlink(missing_ok=True)

        # Chromium returns 0 even for some failures, so confirm the file really appeared.
        if not new.is_file() or new.stat().st_size == 0:
            new.unlink(missing_ok=True)
            print(f"FAIL  {src.name}")
            err = (proc.stderr or "").strip().splitlines()
            for line in err[-4:]:
                print(f"      {line}")
            failures += 1
            continue

        # Cut the slack rows off, then check the size the PNG really has and that all of it is painted.
        want_w, want_h = round(w * args.scale), round(h * args.scale)
        problem = None
        try:
            crop_png_height(new, want_h)
            got_w, got_h = png_size(new)
            if (got_w, got_h) != (want_w, want_h):
                problem = f"PNG is {got_w}x{got_h}, expected {want_w}x{want_h}"
            else:
                blank = blank_share(browser, text, new, args.background)
                if blank:
                    problem = (f"the picture is incomplete: at least {blank:.1%} of it is blank where the "
                               f"SVG is not; try a smaller --scale")
        except ValueError as e:
            problem = str(e)
        except RuntimeError as e:
            problem = f"could not check that the picture is complete: {e}"
        if problem:
            new.unlink(missing_ok=True)
            print(f"FAIL  {src.name}  ({problem})")
            if png.exists():
                print(f"      {png.name} is still the picture from before")
            failures += 1
            continue
        os.replace(new, png)
        print(f"OK    {png.name}  {got_w}x{got_h} px  "
              f"({png.stat().st_size:,} bytes)")

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
