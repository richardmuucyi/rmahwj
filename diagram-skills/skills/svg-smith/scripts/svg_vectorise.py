#!/usr/bin/env python3
"""Generated flat raster -> delivered vector, in one command, with the gates that matter.

This is the B4 route (SKILL.md) as a pipeline. Run by hand it is five steps, and it is easy
to get one of them wrong in a way that looks fine: tracing with a high speckle filter once
deleted an entire face from a logo while the fidelity score still read "close", because the
face was a fraction of a percent of the pixels.

Three gates, each aimed at a failure that a mean score cannot see:

  FLATNESS   Refuses a source that is not really two-tone. A gradient-y generation should be
             regenerated, not traced -- tracing ramps is what produces 300-path banded files.
             Measured on the real gradient logo that started this: 52% mid-tone, refused.
  BLOB COUNT Counts distinct ink shapes in the source and in the trace. This is the gate that
             catches the missing face, because discarding small blobs is literally what the
             speckle filter does. On the real failure it read 18 -> 8. A tile grid was tried
             first and did NOT catch it: the face lines are a few percent of one tile, below
             the antialiasing noise on the busier ring, so the tile score barely moved.
  WORST TILE Kept anyway as a second net, for gross regional differences the blob count misses.

    python svg_vectorise.py generated.png --out mark.svg --ink "#1A3566" --square 800
    python svg_vectorise.py generated.png --out mark.svg --ink "#006241" --pad 60 --art-height 700

PALETTE MODE (Lane D fallback / Hybrid route): --palette "#hex,#hex,..." snaps every pixel to the nearest palette
colour (or white, the background), traces in colour, rewrites every fill to its palette colour and checks the result
per colour. FLATNESS becomes the share of pixels farther than RGB distance 40 from every palette colour; BLOB COUNT is
summed over the colours; WORST TILE compares colour labels. The base is machine-made: say so on delivery.

Generated flat renders rarely land on exact brand hexes (a faint background tint can sit closer to white than to the
target brand tint). Inspect the render's own flat colours first, then snap to those colours and remap to brand hexes
in one step with `#src=#brand` entries (or `--remap`):

    python svg_vectorise.py figure.png --detect-palette
    python svg_vectorise.py figure.png --out figure.svg --palette "#14161a=#090814,#567c54=#177b49,#e8f3ea=#e6f2ea"
"""
from __future__ import annotations
import argparse, io, re, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

import numpy as np
from PIL import Image
import sys as _sys; _sys.dont_write_bytecode = True   # no .pyc in the skill folder
from _svgkit import Harness, read_svg, rasterize

GRID = 8            # tiles per side for the worst-tile check


def posterise(src: Path, thresh: int, work: Path):
    im = Image.open(src)
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        plate = Image.new("RGB", im.size, (255, 255, 255))
        plate.paste(im, mask=im.split()[-1])
        im = plate
    im = im.convert("RGB")
    a = np.asarray(im).astype(int)
    lum = a.sum(axis=2) / 3.0
    ambiguous = float(((lum > thresh - 50) & (lum < thresh + 50)).mean())
    mask = lum < thresh
    out = np.where(mask[..., None], 0, 255).astype("uint8").repeat(3, axis=2)
    flat = work / "flat.png"
    Image.fromarray(out).save(flat)
    return flat, ambiguous, float(mask.mean()), im.size


def ink_mask(im: Image.Image) -> np.ndarray:
    """True where there is ink. Compared as SHAPE, not colour -- the source is posterised to
    black while the output is whatever --ink was, so a colour comparison would be dominated
    by the recolour and tell us nothing about lost detail."""
    a = np.asarray(im.convert("RGB")).astype(int)
    return a.sum(axis=2) < 600


def components(mask: np.ndarray, min_px: int = 6) -> int:
    """Count distinct ink blobs above a minimum size.

    This is the gate that actually catches speckle loss, because removing small blobs is
    LITERALLY what the speckle filter does. A whole-image average cannot see it, and neither
    can a coarse tile grid: a face's eyes and mouth are a few percent of one tile, below the
    antialiasing noise on a busier part of the mark. Counting blobs measures the thing directly.
    """
    try:
        from scipy import ndimage
    except ImportError:
        return -1
    lab, n = ndimage.label(mask)
    if n == 0:
        return 0
    sizes = ndimage.sum(mask, lab, range(1, n + 1))
    return int((np.asarray(sizes) >= min_px).sum())


def worst_tile(a: Image.Image, b: Image.Image):
    """Percentage of disagreeing pixels per tile. Returns (overall %, worst tile %, (row, col))."""
    ma, mb = ink_mask(a), ink_mask(b)
    H, W = ma.shape
    th, tw = H // GRID, W // GRID
    diff = ma != mb
    overall = 100.0 * diff.mean()
    worst, where = 0.0, (0, 0)
    for r in range(GRID):
        for c in range(GRID):
            tile = diff[r*th:(r+1)*th, c*tw:(c+1)*tw]
            if tile.size:
                t = 100.0 * tile.mean()
                if t > worst:
                    worst, where = t, (r, c)
    return overall, worst, where


def _norm_hex(h: str) -> str:
    h = h.strip().lstrip("#").lower()
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6 or any(c not in "0123456789abcdef" for c in h):
        raise ValueError(f"invalid hex colour: {h!r}")
    return "#" + h


def _hex_rgb(h: str):
    h = _norm_hex(h)[1:]
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_hex(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, int(round(c)))):02x}" for c in rgb)


def parse_palette_spec(palette_spec: str, remap_spec: str = "") -> tuple[list[str], dict[str, str]]:
    """Parse `--palette` (`#hex` or `#src=#dst` entries) and optional `--remap` (`#src=#dst`).

    Returns `(src_palette, remap)` where `src_palette` preserves order with deduplicated source hexes
    and `remap` contains only entries whose target differs from their source.
    """
    src_palette: list[str] = []
    remap: dict[str, str] = {}
    for raw in palette_spec.split(","):
        tok = raw.strip()
        if not tok:
            continue
        if "=" in tok:
            s_raw, d_raw = tok.split("=", 1)
            src_c, dst_c = _norm_hex(s_raw), _norm_hex(d_raw)
        else:
            src_c = dst_c = _norm_hex(tok)
        if src_c not in src_palette:
            src_palette.append(src_c)
        if dst_c != src_c:
            remap[src_c] = dst_c
    if remap_spec:
        for raw in remap_spec.split(","):
            tok = raw.strip()
            if not tok:
                continue
            if "=" not in tok:
                raise ValueError(f"--remap entry must be #src=#dst, got {tok!r}")
            s_raw, d_raw = tok.split("=", 1)
            src_c, dst_c = _norm_hex(s_raw), _norm_hex(d_raw)
            if src_c not in src_palette:
                raise ValueError(f"--remap source {src_c} is not in --palette")
            if dst_c != src_c:
                remap[src_c] = dst_c
            else:
                remap.pop(src_c, None)
    return src_palette, remap


def remap_svg_fills(svg_text: str, remap: dict[str, str]) -> str:
    """Single-pass non-colliding fill remap (handles swaps like #a=#b,#b=#a cleanly)."""
    if not remap:
        return svg_text
    norm = {_norm_hex(k): _norm_hex(v) for k, v in remap.items()}

    def _sub(m):
        c = _norm_hex(m.group(1))
        return f'fill="{norm.get(c, m.group(1))}"'

    return re.sub(r'fill="(#[0-9a-fA-F]{3,6})"', _sub, svg_text)


def _flatten_rgb(src: Path) -> np.ndarray:
    im = Image.open(src)
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        plate = Image.new("RGB", im.size, (255, 255, 255))
        plate.paste(im, mask=im.split()[-1])
        im = plate
    return np.asarray(im.convert("RGB")).astype(float)


def detect_palette(src: Path, max_colors: int = 8, min_share: float = 0.0015,
                   merge_dist: float = 28.0) -> tuple[list[tuple[str, float]], float]:
    """Find the dominant non-white flat colour clusters in `src`.

    Returns `([(hex, pixel_share), ...], off_palette_share)` so the caller can inspect the render's
    actual flat colours and feed them into `--palette "#src=#brand,..."`.
    """
    a = _flatten_rgb(src)
    flat = a.reshape(-1, 3)
    total = len(flat)
    white_d2 = ((flat - 255.0) ** 2).sum(-1)
    fg = flat[white_d2 >= 16.0 ** 2]
    if len(fg) == 0:
        return [], 0.0
    q = (fg.astype(int) // 12) * 12 + 6
    vals, inv, cnts = np.unique(q, axis=0, return_inverse=True, return_counts=True)
    order = np.argsort(-cnts)
    clusters: list[tuple[np.ndarray, int]] = []
    for idx in order:
        if cnts[idx] / total < 0.0005:
            break
        mean_rgb = fg[inv == idx].mean(axis=0)
        merged = False
        for i, (c_rgb, c_cnt) in enumerate(clusters):
            if float(np.linalg.norm(mean_rgb - c_rgb)) < merge_dist:
                tot = c_cnt + int(cnts[idx])
                clusters[i] = ((c_rgb * c_cnt + mean_rgb * int(cnts[idx])) / tot, tot)
                merged = True
                break
        if not merged:
            clusters.append((mean_rgb, int(cnts[idx])))
    clusters = [c for c in clusters if c[1] / total >= min_share][:max_colors]
    if not clusters:
        return [], float(len(fg) / total)
    # Re-assign foreground pixels to nearest kept cluster for accurate shares and centroid hexes
    centers = np.array([c[0] for c in clusters] + [[255.0, 255.0, 255.0]], float)
    d2_all = ((flat[:, None, :] - centers[None, :, :]) ** 2).sum(-1)
    off = float((d2_all.min(-1) > 40.0 ** 2).mean())
    lab = d2_all.argmin(-1)
    result: list[tuple[str, float]] = []
    for k in range(len(clusters)):
        m = lab == k
        share = float(m.mean())
        if share >= min_share:
            result.append((_rgb_hex(flat[m].mean(axis=0)), share))
    result.sort(key=lambda t: -t[1])
    return result, off


def _labels(a: np.ndarray, pal: np.ndarray) -> np.ndarray:
    """Index of the nearest palette colour for every pixel."""
    return ((a[..., None, :].astype(float) - pal[None, None]) ** 2).sum(-1).argmin(-1)


def _dehalo_labels(a_rgb: np.ndarray, lab: np.ndarray, pal: np.ndarray, passes: int = 2) -> np.ndarray:
    """Remove 1-2 px anti-aliasing halo pixels where an intermediate palette colour steals an edge
    between two different adjacent regions `a` and `b`. Never touches thin lines over one colour (`a == b`)."""
    out = lab.copy()
    for _ in range(passes):
        changed = False
        for dy in (1, 0):
            if dy:
                c, p, n, rgb = out[1:-1, :], out[:-2, :], out[2:, :], a_rgb[1:-1, :]
                sl = (slice(1, -1), slice(None))
            else:
                c, p, n, rgb = out[:, 1:-1], out[:, :-2], out[:, 2:], a_rgb[:, 1:-1]
                sl = (slice(None), slice(1, -1))
            sandwiched = (p != n) & (c != p) & (c != n)
            if not np.any(sandwiched):
                continue
            ys, xs = np.where(sandwiched)
            pa, pb, px = pal[p[ys, xs]], pal[n[ys, xs]], rgb[ys, xs]
            ab = pb - pa
            ab2 = np.maximum((ab ** 2).sum(-1), 1.0)
            t = np.clip(((px - pa) * ab).sum(-1) / ab2, 0.0, 1.0)
            seg_d2 = ((px - (pa + t[:, None] * ab)) ** 2).sum(-1)
            is_blend = seg_d2 < 32.0 ** 2
            if np.any(is_blend):
                ys, xs = ys[is_blend], xs[is_blend]
                pick_p = ((px[is_blend] - pa[is_blend]) ** 2).sum(-1) <= ((px[is_blend] - pb[is_blend]) ** 2).sum(-1)
                view = out[sl]
                view[ys, xs] = np.where(pick_p, p[ys, xs], n[ys, xs])
                changed = True
        if not changed:
            break
    return out


def snap_to_palette(src: Path, palette: list, work: Path, upscale: int = 1, sigma: float = 0.9):
    """Snap a generated raster to the palette (plus white) with dehalo + gentle Gaussian contour smoothing.

    Measures off-palette share and per-colour pixel shares at native resolution, strips 1-2 px anti-aliasing
    colour-bleed halos, then applies an isotropic Gaussian filter on per-label masks before argmax.
    Default upscale=1 avoids amplifying 2x2 pixel staircases in vtracer.
    Returns `(snapped_png, off_palette_share, effective_upscale, colour_shares)`.
    """
    from scipy import ndimage
    a = _flatten_rgb(src)
    pal = np.array([_hex_rgb(c) for c in palette] + [(255, 255, 255)], float)
    d2 = ((a[..., None, :] - pal[None, None]) ** 2).sum(-1)
    off = float((d2.min(-1) > 40 ** 2).mean())
    lab = _dehalo_labels(a, d2.argmin(-1), pal, passes=2)
    shares = {c: float((lab == k).mean()) for k, c in enumerate(palette)}

    h0, w0 = lab.shape
    eff_up = upscale if (upscale > 1 and max(w0, h0) <= 2000) else 1
    w_hi, h_hi = w0 * eff_up, h0 * eff_up
    eff_sigma = sigma * eff_up if eff_up > 1 else min(sigma, 1.0)
    votes = np.empty((h_hi, w_hi, len(pal)), dtype=np.float32)
    for k in range(len(pal)):
        m = (lab == k).astype(np.float32)
        if eff_up > 1:
            m = np.asarray(Image.fromarray(m, mode="F").resize((w_hi, h_hi), Image.Resampling.BILINEAR), np.float32)
        if eff_sigma > 0:
            m = ndimage.gaussian_filter(m, sigma=eff_sigma)
        votes[..., k] = m
    out = pal[votes.argmax(-1)].astype("uint8")
    snapped = work / "snapped.png"
    Image.fromarray(out).save(snapped)
    return snapped, off, eff_up, shares


def optimise_and_place(traced: Path, work: Path, args, precision: int | None = None) -> None:
    """Steps 4 and 5, shared by both modes: optimise (refused if the render changes), then place on the canvas."""
    prec = args.precision if precision is None else precision
    mini = work / "min.svg"
    r = subprocess.run([sys.executable, str(HERE / "svg_optimize.py"), str(traced),
                        "--out", str(mini), "--precision", str(prec)],
                       capture_output=True, text=True)
    print("\n".join(l for l in r.stdout.splitlines() if l.startswith(("file", "verification"))))
    if r.returncode != 0:
        print("optimiser rejected that precision; shipping the unoptimised trace instead")
        mini = traced
    cmd = [sys.executable, str(HERE / "svg_place.py"), str(mini), "--out", args.out,
           "--art-height", str(args.art_height), "--namespace", args.namespace,
           "--prune", "--group-id", args.group_id]
    if args.square: cmd += ["--square", str(args.square)]
    else:           cmd += ["--pad", str(args.pad)]
    if args.title:  cmd += ["--title", args.title]
    if args.desc:   cmd += ["--desc", args.desc]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("place failed:\n" + r.stdout + r.stderr)
    for line in r.stdout.splitlines():
        if line.startswith(("canvas", "placed", "wrote", "!!")):
            print(line)


def palette_main(args, src: Path, work: Path) -> None:
    try:
        palette, remap = parse_palette_spec(args.palette, args.remap)
    except ValueError as e:
        sys.exit(str(e))
    if not palette:
        sys.exit("--palette requires at least one hex colour")
    pal = np.array([_hex_rgb(c) for c in palette] + [(255, 255, 255)], float)
    snapped, off, eff_up, shares = snap_to_palette(src, palette, work, upscale=args.upscale)
    size = Image.open(src).size
    print(f"source            {src.name}  {size[0]}x{size[1]}")
    print(f"flatness          {100*off:.2f}% of pixels off the {len(palette)}-colour palette")
    dropped = [c for c, sh in shares.items() if sh < 0.0005]
    if dropped:
        sys.exit(
            f"REFUSED: palette colour(s) {', '.join(dropped)} matched <0.05% of pixels (swallowed by white or another "
            "colour — e.g. a faint pale-mint backdrop sitting closer to #ffffff than to the target tint).\n"
            "  Run `python scripts/svg_vectorise.py <src> --detect-palette` first, then pass `--palette \"#src=#brand,...\"`.")
    if 100 * off > args.max_ambiguous:
        sys.exit(
            f"REFUSED: {100*off:.1f}% of pixels are far from every palette colour, so this is not flat art in this\n"
            "  palette. Regenerate it with flat colours only (no gradients, shading, texture or drop shadow, hard\n"
            "  edges), or run --detect-palette to inspect its actual flat colours and remap them with #src=#brand,\n"
            "  or raise --max-ambiguous if you accept the cost.")

    traced = work / "traced.svg"
    trace_smooth = max(args.smooth, 75) if eff_up > 1 else max(args.smooth, 65)
    trace_speckle = args.speckle * eff_up * eff_up
    trace_cmd = [
        sys.executable, str(HERE / "svg_trace.py"), str(snapped), "--out", str(traced),
        "--speckle", str(trace_speckle), "--smooth", str(trace_smooth),
        "--length-threshold", "10.0" if eff_up > 1 else "8.0",
        "--splice-threshold", "60" if eff_up > 1 else "55",
        "--path-precision", "1",
    ]
    r = subprocess.run(trace_cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("trace failed:\n" + r.stdout + r.stderr)
    t = traced.read_text(encoding="utf-8")
    hexes = [c for c in palette] + ["#ffffff"]

    def nearest(m):
        rgb = np.array(_hex_rgb(m.group(1)), float)
        return f'fill="{hexes[int(((pal - rgb) ** 2).sum(-1).argmin())]}"'
    t = re.sub(r'fill="(#[0-9a-fA-F]{3,6})"', nearest, t)
    # vtracer's stacked mode paints the background first: drop it when it is white, so the figure sits on any ground
    t = re.sub(r'<path[^>]*fill="#ffffff"[^>]*/>', "", t, count=1)
    traced.write_text(t, encoding="utf-8", newline="\n")
    optimise_and_place(traced, work, args)

    N = 512

    def label_crop(im):
        a = np.asarray(im.convert("RGB")).astype(int)
        ys, xs = np.where(a.sum(axis=2) < 750)
        if len(xs):
            im = im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
        return _labels(np.asarray(im.convert("RGB").resize((N, N), Image.NEAREST)), pal)

    ref = label_crop(Image.open(snapped))
    with Harness() as h:
        got = label_crop(Image.open(io.BytesIO(rasterize(h, read_svg(args.out), 900, "#ffffff"))))
    if remap:
        out_path = Path(args.out)
        remapped = remap_svg_fills(out_path.read_text(encoding="utf-8"), remap)
        out_path.write_text(remapped, encoding="utf-8", newline="\n")
        pairs = ", ".join(f"{k}->{v}" for k, v in remap.items())
        print(f"remapped          {pairs}")
    diff = ref != got
    th = N // GRID
    tiles = [100.0 * diff[r*th:(r+1)*th, c*th:(c+1)*th].mean() for r in range(GRID) for c in range(GRID)]
    mean, worst = 100.0 * diff.mean(), max(tiles)
    white = len(palette)
    src_blobs = sum(max(components(ref == k), 0) for k in range(white))
    out_blobs = sum(max(components(got == k), 0) for k in range(white))
    print(f"\ncolour fidelity   {mean:.2f}% of pixels change colour overall; worst tile {worst:.2f}%")
    print(f"colour blobs      source {src_blobs}  ->  traced {out_blobs}")
    import finish_check
    st_run = finish_check._staircase_run(Path(args.out).read_text(encoding="utf-8"))
    print(f"staircase run     {st_run} consecutive micro-segments (limit <= {finish_check.LIMITS_PEOPLE['staircase']})")
    if src_blobs > 0 and out_blobs < src_blobs * 0.75:
        print(f"SMALL-FEATURE LOSS: kept {out_blobs} of {src_blobs} colour shapes. Lower --speckle and rerun.")
        sys.exit(4)
    if worst > max(4 * mean, 10):
        print("REGIONAL DIFFERENCE: one tile differs far more than the rest. Render it against the source.")
        sys.exit(4)
    if st_run > finish_check.LIMITS_PEOPLE["staircase"]:
        print("STAIRCASE CURVES: bitmap auto-tracing baked pixel steps into curves. For scenes with straight tubes, "
              "circles or clean editorial arcs, rebuild with Measured Underlay + Native Geometry + Smooth Bezier Fit "
              "(references/flat-people.md Route 1).")
        sys.exit(4)
    print("machine-generated base: state this on delivery. Still look at the result before delivering.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", help="the generated raster (flat, two-colour or palette)")
    ap.add_argument("--out", default="", help="output SVG path (required unless --detect-palette)")
    ap.add_argument("--ink", default="#000000", help="colour for the traced ink")
    ap.add_argument("--square", type=int, help="force a square canvas of this size")
    ap.add_argument("--pad", type=int, default=60, help="clear space when the canvas is derived")
    ap.add_argument("--art-height", type=float, default=700.0)
    ap.add_argument("--namespace", default="mk-")
    ap.add_argument("--group-id", default="mark")
    ap.add_argument("--title", default=""); ap.add_argument("--desc", default="")
    ap.add_argument("--threshold", type=int, default=140, help="luminance split for posterising")
    ap.add_argument("--speckle", type=int, default=2,
                    help="keep this LOW. It cannot tell noise from small deliberate detail.")
    ap.add_argument("--smooth", type=int, default=45)
    ap.add_argument("--upscale", type=int, default=1,
                    help="supersample factor for palette mask smoothing (default 1; 2x can amplify pixel staircases)")
    ap.add_argument("--precision", type=int, default=1)
    ap.add_argument("--max-ambiguous", type=float, default=3.0,
                    help="refuse sources with more than this %% mid-tone pixels")
    ap.add_argument("--palette", default="",
                    help="comma-separated #hex or #src=#brand entries: snap to #src, trace, then remap to #brand")
    ap.add_argument("--remap", default="",
                    help="optional comma-separated #src=#brand fill remaps applied after palette tracing")
    ap.add_argument("--detect-palette", action="store_true",
                    help="print dominant non-white flat colours in src and exit (no tracing)")
    ap.add_argument("--max-colors", type=int, default=8,
                    help="maximum colour clusters returned by --detect-palette (default 8)")
    args = ap.parse_args()

    src = Path(args.src)
    if not src.exists():
        sys.exit(f"{src}: not found")
    if args.detect_palette:
        size = Image.open(src).size
        clusters, off = detect_palette(src, max_colors=args.max_colors)
        print(f"source            {src.name}  {size[0]}x{size[1]}")
        print(f"flatness          {100*off:.2f}% of pixels off the {len(clusters)} detected colours")
        for hx, share in clusters:
            print(f"  {hx}  {100*share:5.2f}%")
        if clusters:
            print(f'--palette "{",".join(hx for hx, _ in clusters)}"')
        return
    if not args.out:
        sys.exit("--out is required unless --detect-palette is set")
    work = Path(tempfile.mkdtemp())
    if args.palette:
        palette_main(args, src, work)
        return

    # ---- 1. flatness gate ------------------------------------------------------
    flat, ambig, ink_frac, size = posterise(src, args.threshold, work)
    print(f"source            {src.name}  {size[0]}x{size[1]}")
    print(f"flatness          {100*ambig:.2f}% ambiguous mid-tone, ink covers {100*ink_frac:.1f}%")
    if 100 * ambig > args.max_ambiguous:
        sys.exit(
            f"REFUSED: {100*ambig:.1f}% of pixels are mid-tone, so this is not flat two-colour art.\n"
            "  Tracing gradients is what produces huge banded files. Regenerate with the flatness\n"
            "  constraint stated explicitly (flat colours, exactly two, no gradients, no shading,\n"
            "  no drop shadow, hard edges), or raise --max-ambiguous if you accept the cost.")

    # ---- 2. trace --------------------------------------------------------------
    traced = work / "traced.svg"
    r = subprocess.run([sys.executable, str(HERE / "svg_trace.py"), str(flat),
                        "--out", str(traced), "--mono",
                        "--speckle", str(args.speckle), "--smooth", str(args.smooth)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("trace failed:\n" + r.stdout + r.stderr)
    for line in r.stdout.splitlines():
        if line.startswith(("traced", "fidelity")):
            print(line)

    # ---- 3. recolour -----------------------------------------------------------
    t = traced.read_text(encoding="utf-8")
    t = re.sub(r'fill="#0{3,6}"', f'class="ink" fill="{args.ink}"', t, flags=re.I)
    t = re.sub(r'fill="black"', f'class="ink" fill="{args.ink}"', t, flags=re.I)
    traced.write_text(t, encoding="utf-8", newline="\n")

    # ---- 4-5. optimise (its own render check refuses a broken file), then place ----
    optimise_and_place(traced, work, args)

    # ---- 6. the gate that matters: worst tile, not mean -------------------------
    N = 512

    def ink_crop(im):
        """Crop to the artwork's own bounding box. The placed SVG carries clear space the
        source raster does not, so comparing them un-normalised measures the margin, not
        the artwork."""
        a = np.asarray(im.convert("RGB")).astype(int)
        notwhite = a.sum(axis=2) < 700
        ys, xs = np.where(notwhite)
        if not len(xs):
            return im
        return im.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)).resize((N, N))

    ref = ink_crop(Image.open(flat))
    with Harness() as h:
        raw = Image.open(io.BytesIO(rasterize(h, read_svg(args.out), 900, "#ffffff"))).convert("RGB")
    got = ink_crop(raw)
    mean, worst, (wr, wc) = worst_tile(ref, got)
    src_blobs, out_blobs = components(ink_mask(ref)), components(ink_mask(got))
    print(f"\nshape fidelity    {mean:.2f}% of pixels differ overall; worst tile {worst:.2f}% "
          f"at row {wr+1}/{GRID}, col {wc+1}/{GRID}")

    if src_blobs >= 0:
        print(f"ink blobs         source {src_blobs}  ->  traced {out_blobs}")

    lost = src_blobs > 0 and out_blobs < src_blobs * 0.75
    if lost:
        print()
        print(f"SMALL-FEATURE LOSS: the trace kept {out_blobs} of {src_blobs} distinct ink "
              f"shapes. Discarded blobs are exactly what --speckle removes, and it cannot tell "
              f"deliberate detail from noise. Lower --speckle (currently {args.speckle}) and "
              "rerun, then zoom into the most detailed area and confirm it came back.")
        sys.exit(4)
    if worst > max(4 * mean, 10):
        print()
        print(f"REGIONAL DIFFERENCE at row {wr+1}, col {wc+1} - that tile differs far more "
              "than the rest. Render it against the source before shipping.")
        sys.exit(4)
    print("no detail loss detected. Still look at the result before delivering.")


if __name__ == "__main__":
    main()
