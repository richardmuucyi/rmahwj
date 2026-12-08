#!/usr/bin/env python3
"""finish_check.py - flag the signs that make a dense scene read as student work (Lane C, Lens 10).

    python finish_check.py scene.svg [more.svg ...] [--route flat|lines|painting|people] [--graded DIR] [--json]

It reads the SVG text only (no browser) and counts five things a tester's critics named on a real
scene. Each is a rule from references/dense-scenes.md Lens 10. The rules hold for the FLAT route
(flat planes in a few tones: the toolkit's default finish, the 1.3 isometric truck, the 1.2
geometric lion). Two other routes use on purpose what the flat route forbids: LINE ART carries form
in fine strokes (the 1.3 machine lineart: 32% hairlines), and LAYERED PAINTING stacks translucent
shadows and blur (the 1.0 and 1.3 castle screens). `--route lines` and `--route painting` check only
the three things that are wrong in any style: the toolkit's airbrush overlays, isolated blends and
clip-g.

  airbrush     faces painted with the toolkit's soft overlays (paintLight / paintAO / paintSheen).
               The flat finish has none.
  alpha-shadow dark shapes (luminance < 70) made see-through with opacity < .6 and no blend mode:
               a grey smudge where a crisp multiply shadow belongs.
  hairline     unfilled strokes thinner than 1 px (roof ribs, tile grids, facet edges, dashes), as a
               share of all drawn shapes. Lines carry the detail where planes should.
  blur         shapes that use a filter with feGaussianBlur (airbrushed clouds and mist).
  dashes       dashed strokes (stroke-dasharray): on a waterfall or a road they read as road markings;
               two critics in two scenes flagged them. Moving water is a repeating gradient.
  isolated     a mix-blend-mode shape (a multiply shadow) inside a group that has a clip-path, mask,
               filter or opacity: that group is isolated, the blend has nothing beneath it to darken,
               and the shadow paints as flat pale paint (tested in Chromium: (156,156,178) where the
               same shadow outside the group gives (137,117,67)). Clip the shape itself instead
               (Iso.cast_shadow(clip=...)), or move the shadow out of the group.
  clip-g       a <clipPath> in use whose shapes sit inside <g>: a browser clips everything away, so
               the clipped art draws nothing (tested in Chromium; Inkscape still draws it, so even
               contest files carry this defect).

PEOPLE route (Lane D, flat people scenes; `--route people`) checks a different list, because the unDraw
register is flat by definition:

  gradient     linear or radial gradients, or a fill that points at one.
  filter       any filter (blur, drop shadow).
  image        an embedded <image> (raster).
  text         a <text> element: lettering is drawn as bars, never set in a font.
  outline      shapes with a stroke, as a share of drawn shapes (limbs are filled capsules, not outlines).
  fills        distinct fill colours, counting colours within RGB distance 40 of each other as one (a far limb
               drawn a shade darker is the same colour).
  accent_hues  groups of saturated hues (HSV S >= .45, V >= .35; skin and hair browns left out), hues within
               20 degrees counted as one group. One accent family means one group.
  accent_area  share of the scene's non-white pixels painted in that group (rendered at 400 px in Chromium): the
               full accent sits on two or three spots, not everywhere.
  opacity      shapes drawn see-through, as a share of drawn shapes.
  unprefixed   ids without the scene's namespace (data-fp-ns, or the prefix most ids share), which clash when
               two scenes share a page.
  staircase    longest consecutive run of micro-step path segments (< 0.45% of viewBox max dim). Catches
               auto-traced pixel-staircase curves (measured: 0-2 on native/kit scenes, 7-76 on vtracer output).
               On a fail the run is also given per top-level group id, so where it comes from is measured,
               not guessed (a banner's 17 was put down to its small label glyphs alone; per group the labels
               gave 17 and the traced crab, scaled to 0.44, also failed with 7).

GRADED (`--graded DIR`, any route): a figure redrawn from a reference (a mascot, a character, a traced logo) is
only done when a fresh agent has graded it part by part against that reference. DIR is the folder
scripts/ref_pairs.py made. The file fails as `ungraded` unless DIR/evidence.json was made from this exact file
(sha256 of the redraw or the scene) and DIR holds a grade-N.md, the grader's reply saved verbatim, written after
the evidence, with an "Overall: PASS|PART|FAIL" line. Overall FAIL fails as `grade-fail`. A change after grading
(even a "small" lid tweak) makes the evidence stale: run ref_pairs.py and a fresh grader again.

Limits come from files measured when this was written (the table in Lens 10): on the flat route
the student scene fails, and the designer pass and a flat contest reference (the 1.3 isometric
truck) pass. A pass is not a verdict on taste:
it says the cheap tells are gone, and the critic step and the owner's eye still decide.
Exit code 1 if any file fails.
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True   # no .pyc in the skill folder
SVG = "{http://www.w3.org/2000/svg}"
DRAWN = {"path", "polygon", "polyline", "line", "rect", "circle", "ellipse"}
LIMITS = {"airbrush": 0, "alpha-shadow": .01, "hairline": .15, "blur": 2, "dashes": 0, "isolated": 0, "clip-g": 0}   # alpha-shadow, hairline: share of drawn shapes
PAINTING = ("airbrush", "isolated", "clip-g")


def lum(col: str) -> float | None:
    col = col.strip().lower()
    m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", col)
    if not m:
        return None
    h = m.group(1)
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return .2126 * r + .7152 * g + .0722 * b


def style_map(el) -> dict:
    d = dict(el.attrib)
    for part in el.attrib.get("style", "").split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            d[k.strip()] = v.strip()
    return d


def num(v, default=1.0):
    try:
        return float(str(v).replace("px", ""))
    except (TypeError, ValueError):
        return default


LIMITS_PEOPLE = {"gradient": 0, "filter": 0, "image": 0, "text": 0, "outline": .05, "fills": 12, "accent_hues": 1,
                 "accent_area": (.005, .12), "opacity": .05, "unprefixed": 0, "staircase": 4}
# Set on the four Lane D demo scenes (examples/flat_people_demo.py, accent #177b49, 2026-12-05) after two critic
# rounds: fills 6-9, accent_area .006-.033, one hue group, no outline, opacity or unprefixed ids. Both critics scored
# the accent best on small spots (a rim, a bar, a badge) and marked down a full-accent sweater, so the floor only
# insists the accent is there; the ceiling refuses the accent spread over the large shapes. The hand-written
# negative control (tests/fixtures/broken-flat-scene.svg) fails gradient, outline, accent_hues, accent_area, unprefixed.
PEOPLE_COLS = list(LIMITS_PEOPLE)


def _rgb(col: str):
    col = col.strip().lower()
    m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", col)
    if not m:
        return None
    h = m.group(1)
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _hsv(rgb):
    import colorsys
    h, s_, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    return h * 360, s_, v


def _merge(colours, dist=40.0):
    """Group colours closer than dist (RGB); returns the groups."""
    groups: list[list] = []
    for c in colours:
        for g in groups:
            if any(sum((a - b) ** 2 for a, b in zip(c, o)) ** .5 <= dist for o in g):
                g.append(c)
                break
        else:
            groups.append([c])
    return groups


def _hue_groups(hues, gap=20.0):
    """Circular clustering: hues closer than gap degrees are one group. Returns lists of hues."""
    if not hues:
        return []
    hs = sorted(hues)
    groups = [[hs[0]]]
    for h in hs[1:]:
        if h - groups[-1][-1] <= gap:
            groups[-1].append(h)
        else:
            groups.append([h])
    if len(groups) > 1 and hs[0] + 360 - hs[-1] <= gap:
        groups[0] = groups.pop() + groups[0]
    return groups


def _saturated(rgb) -> bool:
    h, s_, v = _hsv(rgb)
    skin = 10 <= h <= 45 and s_ < .65
    return s_ >= .45 and v >= .35 and not skin


def _transform_scale(tr: str | None) -> tuple[float, float]:
    """Extract (sx, sy) magnitude contributed by a single SVG transform attribute."""
    if not tr:
        return (1.0, 1.0)
    import math
    sx, sy = 1.0, 1.0
    for kind, args in re.findall(r"(scale|matrix)\(([^)]+)\)", tr):
        nums = [float(v) for v in re.split(r"[\s,]+", args.strip()) if v]
        if kind == "scale" and nums:
            sx *= abs(nums[0])
            sy *= abs(nums[1] if len(nums) > 1 else nums[0])
        elif kind == "matrix" and len(nums) == 6:
            sx *= math.hypot(nums[0], nums[1])
            sy *= math.hypot(nums[2], nums[3])
    return (sx, sy)


def _staircase_run(svg_text: str, by_group: bool = False):
    """Longest consecutive run of micro-step path segments (< 0.45% of viewBox max dim).

    Tracks each <path>'s own accumulated ancestor transform scale (never leaking a nested group's
    scale() onto unrelated top-level paths). Catches pixel-staircase cubic chains baked in by
    bitmap auto-tracers (e.g. vtracer): clean native/kit scenes score 0-4; auto-traces score 7-76.
    """
    import math
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import svg_verify as sv

    root = ET.fromstring(svg_text)
    vb_raw = root.get("viewBox") or ""
    vb_max = 1000.0
    nums = [float(v) for v in re.split(r"[\s,]+", vb_raw.strip()) if v]
    if len(nums) == 4:
        vb_max = max(nums[2], nums[3], 1.0)
    thresh = vb_max * 0.0045
    max_run = 0
    groups: dict[str, int] = {}

    def walk(el, sx: float, sy: float, key: str):
        nonlocal max_run
        tag = el.tag.replace(SVG, "")
        if tag in ("defs", "clipPath", "mask"):
            return
        dx, dy = _transform_scale(el.get("transform"))
        csx, csy = sx * dx, sy * dy
        if tag == "path":
            d = el.get("d") or ""
            for segs, _ in sv.parse_path(d):
                run = 0
                for p0, _, _, p3 in segs:
                    chord = math.hypot((p3[0] - p0[0]) * csx, (p3[1] - p0[1]) * csy)
                    if chord < thresh:
                        run += 1
                        if run > max_run:
                            max_run = run
                        if run > groups.get(key, 0):
                            groups[key] = run
                    else:
                        run = 0
        for child in el:
            walk(child, csx, csy, key if el is not root else (child.get("id") or child.tag.replace(SVG, "")))

    walk(root, 1.0, 1.0, "(root)")
    return groups if by_group else max_run


def grade_state(svg_path: Path, graded_dir: Path) -> str | None:
    """None when a current grade covers svg_path; otherwise the fail name and what to do, for --graded."""
    import hashlib
    ev = graded_dir / "evidence.json"
    if not ev.is_file():
        return f"ungraded: no {ev}; run scripts/ref_pairs.py REFERENCE.png REDRAW.svg --out {graded_dir}"
    evidence = json.loads(ev.read_text(encoding="utf-8"))
    sha = hashlib.sha256(svg_path.read_bytes()).hexdigest()
    if sha not in (evidence.get("redraw_sha256"), evidence.get("scene_sha256")):
        return (f"ungraded: {svg_path.name} changed after {ev} was made; run scripts/ref_pairs.py again and give "
                f"the new folder to a fresh grader")
    grades = [g for g in sorted(graded_dir.glob("grade-*.md")) if g.stat().st_mtime >= ev.stat().st_mtime]
    verdicts = []
    for g in grades:
        m = re.search(r"Overall\W{0,6}(PASS|PART|FAIL)", g.read_text(encoding="utf-8"), re.I)
        if m:
            verdicts.append((g, m.group(1).upper()))
    if not verdicts:
        return (f"ungraded: no grade-N.md newer than {ev.name} with an 'Overall: PASS|PART|FAIL' line; give "
                f"{graded_dir / 'brief.md'} to a fresh agent and save its reply verbatim as grade-N.md")
    g, v = verdicts[-1]
    return f"grade-fail: {g.name} says Overall FAIL" if v == "FAIL" else None


def check_people(path: Path, brand_hues: int = 1) -> dict:
    if not 1 <= brand_hues <= 2:
        raise ValueError(f"brand_hues={brand_hues}; must be 1 (default single accent) or 2 (host brand + fixed mascot)")
    text = path.read_text(encoding="utf-8")
    root = ET.fromstring(text)
    drawn, outline, opac = 0, 0, 0
    fills: list = []
    counts = {"gradient": 0, "filter": 0, "image": 0, "text": 0}
    for el in root.iter():
        tag = el.tag.replace(SVG, "")
        if tag in ("linearGradient", "radialGradient"):
            counts["gradient"] += 1
        elif tag == "filter":
            counts["filter"] += 1
        elif tag == "image":
            counts["image"] += 1
        elif tag == "text":
            counts["text"] += 1
        if tag not in DRAWN:
            continue
        drawn += 1
        a = style_map(el)
        fill = a.get("fill", "")
        if "url(" in fill and "Gradient" not in fill:
            ref = re.search(r"url\(#([^)]+)\)", fill)
            tgt = root.find(f".//*[@id='{ref.group(1)}']") if ref else None
            if tgt is not None and tgt.tag.replace(SVG, "") in ("linearGradient", "radialGradient"):
                counts["gradient"] += 1
        if a.get("filter", "none") not in ("none", ""):
            counts["filter"] += 1
        if a.get("stroke", "none") not in ("none", ""):
            outline += 1
        if num(a.get("opacity"), 1) * num(a.get("fill-opacity"), 1) < 1:
            opac += 1
        rgb = _rgb(fill)
        if rgb is not None:
            fills.append(rgb)
    distinct = sorted(set(fills))
    sat = [c for c in distinct if _saturated(c)]
    groups = _hue_groups([_hsv(c)[0] for c in sat])
    accent_hex = (root.get("data-fp-accent") or "").split(",")[0]
    acc_rgb = _rgb(accent_hex) if accent_hex else None
    if acc_rgb is not None and _saturated(acc_rgb):
        ah = _hsv(acc_rgb)[0]
        fam_hues = next((g for g in groups if min(abs(ah - h) % 360 for h in g) <= 20
                         or min(360 - abs(ah - h) % 360 for h in g) <= 20), [])
    else:                                              # no attribute: the hue group used by the most shapes
        use = {g_i: sum(1 for c in fills if _saturated(c) and _hsv(c)[0] in g) for g_i, g in enumerate(groups)}
        fam_hues = groups[max(use, key=use.get)] if use else []
    family = [c for c in sat if _hsv(c)[0] in fam_hues]

    ids = [e.get("id") for e in root.iter() if e.get("id")]
    ns = root.get("data-fp-ns")
    if not ns:
        prefixes = {}
        for i in ids:
            if "-" in i:
                pre = i.split("-")[0] + "-"
                prefixes[pre] = prefixes.get(pre, 0) + 1
        best = max(prefixes, key=prefixes.get) if prefixes else ""
        ns = best if best and prefixes[best] >= .9 * len(ids) else ""
    unprefixed = sum(1 for i in ids if not ns or not i.startswith(ns))

    res = {"file": path.name, "drawn": drawn, **counts,
           "outline": round(outline / max(drawn, 1), 3),
           "fills": len(_merge(distinct)),
           "accent_hues": len(groups),
           "accent_area": _accent_area(text, family),
           "opacity": round(opac / max(drawn, 1), 3),
           "unprefixed": unprefixed,
           "staircase": _staircase_run(text)}
    if res["staircase"] > LIMITS_PEOPLE["staircase"]:
        res["staircase_by_group"] = {k: v for k, v in sorted(_staircase_run(text, by_group=True).items(),
                                                             key=lambda kv: -kv[1]) if v > 0}
    limits = dict(LIMITS_PEOPLE)
    limits["accent_hues"] = brand_hues
    fails = []
    for k, lim in limits.items():
        v = res[k]
        if isinstance(lim, tuple):
            if not (lim[0] <= v <= lim[1]):
                fails.append(k)
        elif v > lim:
            fails.append(k)
    res["fails"] = fails
    return res


def _accent_area(svg_text: str, family) -> float:
    """Share of non-white pixels within RGB distance 24 of an accent-family colour, rendered at 400 px."""
    if not family:
        return 0.0
    import io
    import numpy as np
    from PIL import Image
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _svgkit import Harness, rasterize
    with Harness(600, 600) as h:
        png = rasterize(h, svg_text, 400, "#ffffff")
    a = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(int)
    ink = a.sum(axis=2) < 750
    hit = np.zeros(ink.shape, bool)
    for c in family:
        hit |= (((a - np.array(c)) ** 2).sum(axis=2) <= 24 ** 2)
    return round(float((hit & ink).sum()) / max(int(ink.sum()), 1), 3)


def check(path: Path, route: str = "flat", brand_hues: int = 1) -> dict:
    if route == "people":
        return check_people(path, brand_hues=brand_hues)
    text = path.read_text(encoding="utf-8")
    root = ET.fromstring(text)
    blur_ids = {f.get("id") for f in root.iter(SVG + "filter") if f.find(f".//{SVG}feGaussianBlur") is not None}
    counts = {k: 0 for k in LIMITS}
    drawn = 0
    parent = {c: p for p in root.iter() for c in p}

    def isolating(g):
        a = style_map(g)
        return (any(a.get(k, "none") not in ("none", "") for k in ("clip-path", "mask", "filter"))
                or num(a.get("opacity"), 1) < 1 or a.get("isolation") == "isolate")
    for el in root.iter():
        tag = el.tag.replace(SVG, "")
        if tag == "clipPath" and el.find(SVG + "g") is not None and f"url(#{el.get('id')})" in text:
            if not any(c.tag.replace(SVG, "") in DRAWN | {"use", "text"} for c in el):
                counts["clip-g"] += 1
        if tag not in DRAWN and tag != "g":
            continue
        a = style_map(el)
        fil = a.get("filter", "")
        m = re.search(r"url\(#([^)]+)\)", fil)
        if m and m.group(1) in blur_ids:
            counts["blur"] += 1
        if tag not in DRAWN:
            continue
        drawn += 1
        fill = a.get("fill", "")
        if re.search(r"url\(#(paintLight|paintAO|paintSheen)\)", fill):
            counts["airbrush"] += 1
        op = num(a.get("opacity"), 1) * num(a.get("fill-opacity"), 1)
        L = lum(fill)
        if L is not None and L < 70 and op < .6 and "mix-blend-mode" not in a:
            counts["alpha-shadow"] += 1
        else:                           # a see-through dark LINE (strata, cracks at opacity .5) is the same tell
            sop = num(a.get("opacity"), 1) * num(a.get("stroke-opacity"), 1)
            Ls = lum(a.get("stroke", ""))
            if Ls is not None and Ls < 70 and sop < .6 and "mix-blend-mode" not in a:
                counts["alpha-shadow"] += 1
        if a.get("mix-blend-mode", "normal") != "normal":
            q = parent.get(el)
            while q is not None and q is not root:
                if isolating(q):
                    counts["isolated"] += 1
                    break
                q = parent.get(q)
        if a.get("stroke-dasharray", "none") not in ("none", "0", ""):
            counts["dashes"] += 1
        stroke = a.get("stroke", "none")
        if stroke not in ("none", "") and (tag in ("line", "polyline") or fill == "none"):
            if num(a.get("stroke-width"), 1) < 1.0:
                counts["hairline"] += 1
    res = {"file": path.name, "drawn": drawn, **counts,
           "hairline": round(counts["hairline"] / max(drawn, 1), 3),
           "alpha-shadow": round(counts["alpha-shadow"] / max(drawn, 1), 4)}
    keys = LIMITS if route == "flat" else PAINTING      # lines, painting
    res["fails"] = [k for k in keys if res[k] > LIMITS[k]]
    return res


def main():
    argv = sys.argv[1:]
    route = "flat"
    brand_hues = 1
    if "--route" in argv:
        route = argv[argv.index("--route") + 1]
        argv = [a for i, a in enumerate(argv) if a != "--route" and (i == 0 or argv[i - 1] != "--route")]
    if "--brand-hues" in argv:
        brand_hues = int(argv[argv.index("--brand-hues") + 1])
        argv = [a for i, a in enumerate(argv) if a != "--brand-hues" and (i == 0 or argv[i - 1] != "--brand-hues")]
    graded = None
    if "--graded" in argv:
        graded = Path(argv[argv.index("--graded") + 1])
        argv = [a for i, a in enumerate(argv) if a != "--graded" and (i == 0 or argv[i - 1] != "--graded")]
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    rows = [check(Path(a), route, brand_hues=brand_hues) for a in args]
    if graded is not None:
        for a, r in zip(args, rows):
            why = grade_state(Path(a), graded)
            r["graded"] = why or "current"
            if why:
                r["fails"].append(why.split(":")[0])
    if "--json" in sys.argv:
        print(json.dumps(rows, indent=2))
    elif route == "people":
        print("route: people (Lane D, flat people scenes)")
        print(f"{'file':32s}" + "".join(f"{c:>12s}" for c in PEOPLE_COLS) + "  verdict")
        eff_limits = dict(LIMITS_PEOPLE)
        eff_limits["accent_hues"] = brand_hues
        lim = {k: (f"{v[0]}-{v[1]}" if isinstance(v, tuple) else f"<={v}") for k, v in eff_limits.items()}
        print(f"{'limit':32s}" + "".join(f"{lim[c]:>12s}" for c in PEOPLE_COLS))
        for r in rows:
            print(f"{r['file'][:32]:32s}" + "".join(f"{r[c]:>12}" for c in PEOPLE_COLS)
                  + ("  PASS" if not r["fails"] else "  FAIL: " + ", ".join(r["fails"])))
            if "staircase" in r["fails"]:
                print("  hint: staircase (>4 consecutive micro-segments) means bitmap auto-tracing baked pixel steps "
                      "into paths; rebuild geometric parts natively and fit low-node smooth Beziers "
                      "(references/flat-people.md Route 1).")
                print("  staircase by group: " + ", ".join(f"{k} {v}" for k, v in r.get("staircase_by_group", {}).items()))
            if r.get("graded", "current") != "current":
                print("  " + r["graded"])
    else:
        cols = ["drawn", "airbrush", "alpha-shadow", "hairline", "blur", "dashes", "isolated", "clip-g"]
        print(f"route: {route}" + ("" if route == "flat" else " (checks airbrush and clip-g only)"))
        print(f"{'file':40s}" + "".join(f"{c:>13s}" for c in cols) + "  verdict")
        print(f"{'limit':40s}{'':>13s}" + "".join(f"{('<=' + str(LIMITS[c])):>13s}" for c in cols[1:]))
        for r in rows:
            print(f"{r['file'][:40]:40s}" + "".join(f"{r[c]:>13}" for c in cols)
                  + ("  PASS" if not r["fails"] else "  FAIL: " + ", ".join(r["fails"])))
            if r.get("graded", "current") != "current":
                print("  " + r["graded"])
    return 1 if any(r["fails"] for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
