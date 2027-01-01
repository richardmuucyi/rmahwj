#!/usr/bin/env python3
"""Look at a rendered diagram with a real browser and report what is visually wrong.

Why a browser rather than parsing the SVG: the defects that actually spoil a D2 diagram
are all GEOMETRIC, and geometry does not exist until something lays the file out.

    * a Markdown heading clipped in half
    * an icon drawn on top of its own label
    * a label wider than the node it belongs to
    * content outside the canvas
    * two labels sitting on each other

None of these are visible in the source, none raise an error, and every one of them
exits 0. `getBBox()` in a live DOM is the only thing that can measure them -- which is
what makes the browser the EYE of this skill rather than a convenience.

What this does NOT do is replace looking at the render yourself. It narrows where to
look and gives you the numbers; taste is still yours. It always writes a PNG for that
reason.

Three traps this encodes, each learned by hitting it:

    1. playwright-cli BLOCKS the file: protocol. Local files must be served, so this
       starts a throwaway HTTP server bound to 127.0.0.1 on an ephemeral port.
    2. `goto` on a bare .svg document reports `TimeoutError: Timeout 30000ms exceeded`
       even though the page loaded fine -- the load event never fires for a standalone
       SVG. The SVG is therefore inlined into a wrapper HTML page, and success is
       confirmed by probing the DOM rather than by trusting goto's exit status.
    3. Two runs in one browser session read each other's page. On 2027-01-01 two runs
       started together both used the session "d2review": one died, and the other
       printed "no geometric defects found" under one diagram's name with the shapes
       and canvas of the other. Each run now opens a session of its own, and the page
       carries a mark that must come back with the measurements, or there is no report.

Usage:
    python visual_review.py diagram.svg
    python visual_review.py diagram.svg --json
    python visual_review.py out/index.svg --out-dir review/ --session mydiagram

Exit 0 when no CRITICAL finding was raised. Exit 1 when at least one was.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import re
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

# Tolerance in CSS px before an overlap or overflow is called a defect. Anti-aliasing and
# sub-pixel text metrics routinely produce 1-2px of slop that means nothing.
SLOP = 3.0

# EVERY box below is a getBoundingClientRect, never a getBBox. getBBox reports an
# element in its OWN user space with ancestor transforms not applied, so comparing a
# child's getBBox against the root's is comparing two different coordinate systems --
# which produced a confident "the title is outside the canvas" CRITICAL on a title that
# was plainly inside it. Client rects are all in one viewport space, so containment and
# overlap tests actually mean something.

# The probe. Returns one JSON blob describing every drawn thing and where it sits.
# Kept as one evaluate() call because each playwright-cli invocation costs a process.
PROBE = r"""() => {
  const svg = document.querySelector('svg');
  const mark = document.body.dataset.review || null;
  if (!svg) return JSON.stringify({mark, error: 'no svg element in the page'});
  const box = el => { try { const r = el.getBoundingClientRect();
      if (!r || (!r.width && !r.height)) return null;
      return {x: r.left, y: r.top, w: r.width, h: r.height}; } catch (e) { return null; } };
  const root = box(svg) || {x:0, y:0, w:0, h:0};
  const vb = svg.viewBox && svg.viewBox.baseVal
      ? {x: svg.viewBox.baseVal.x, y: svg.viewBox.baseVal.y,
         w: svg.viewBox.baseVal.width, h: svg.viewBox.baseVal.height} : null;

  const texts = [...svg.querySelectorAll('text')].map(t => ({
    kind: 'text',
    content: (t.textContent || '').trim().slice(0, 60),
    size: parseFloat(getComputedStyle(t).fontSize) || null,
    box: box(t),
    owner: (() => { let p = t.parentElement;
      while (p && p !== svg) { if (p.getAttribute && p.getAttribute('class')) return p.getAttribute('class'); p = p.parentElement; }
      return null; })()
  })).filter(t => t.box && t.content);

  const images = [...svg.querySelectorAll('image')].map(i => ({kind: 'image', box: box(i)}))
      .filter(i => i.box);

  const fos = [...svg.querySelectorAll('foreignObject')].map(f => {
    const b = box(f);
    const inner = f.firstElementChild;
    const ib = inner ? inner.getBoundingClientRect() : null;
    return {kind: 'foreignObject', box: b,
            content: (f.textContent || '').trim().slice(0, 60),
            innerH: ib ? ib.height : null,
            declaredH: b ? b.h : null};
  }).filter(f => f.box);
  // d2 0.10 stopped using foreignObject: a Markdown block is <text> inside a nested
  // <svg overflow="hidden"> sized to the box, so the overflow is cut off by that svg.
  // A bounding rect ignores clipping, so the group's rect is the content's full extent.
  // The nested svg's own rect is the union of its contents too, not its viewport, so the
  // box is that svg's viewBox put on the page. The background rect d2 draws inside it has
  // the same size, but only a block with a shape has one.
  const port = g => {
    const v = g.parentElement, vb = v.viewBox && v.viewBox.baseVal, m = g.getScreenCTM();
    if (!m) return null;
    const r = vb && vb.width ? vb
        : {x: 0, y: 0, width: v.width.baseVal.value, height: v.height.baseVal.value};
    return {x: m.a * r.x + m.e, y: m.d * r.y + m.f, w: m.a * r.width, h: m.d * r.height}; };
  for (const g of svg.querySelectorAll('svg > g.md')) {
    const b = port(g), gb = box(g);
    if (!b || !gb) continue;
    fos.push({kind: 'markdown', box: b,
              content: (g.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 60),
              innerH: gb.y + gb.h - b.y, declaredH: b.h});
  }

  const shapes = [...svg.querySelectorAll('g[class]')].map(g => {
    if (g.classList.contains('md')) return null;
    // d2 0.12 draws a line's label on a background rect (`edge-label-wash`) inside the
    // line's own group. It is not a card: taken for one, it made a line crossing another
    // line's label read as a line through a card, and hid the label from edge-over-label.
    const outline = g.querySelector(':scope > rect:not(.edge-label-wash), :scope > ellipse, :scope > circle, :scope > polygon, :scope > path');
    if (!outline) return null;
    if (outline.tagName.toLowerCase() === 'path') {
      const fill = getComputedStyle(outline).fill;
      if (!fill || fill === 'none' || fill === 'rgba(0, 0, 0, 0)') return null;
    }
    return {kind: 'shape', cls: g.getAttribute('class').split(' ')[0], box: box(outline)};
  }).filter(s => s && s.box && s.box.w > 0);

  // Every connection, as points sampled along its path in the same client space as the
  // boxes above (getScreenCTM maps the path's user space to it). Used to find a line
  // drawn through a card it does not connect, or across a label that is not its own.
  const edges = [...svg.querySelectorAll('path.connection')].map(p => {
    let L = 0; try { L = p.getTotalLength(); } catch (e) { return null; }
    const m = p.getScreenCTM(); if (!L || !m) return null;
    // An invisible placement edge (`style.opacity: 0`, which d2 writes on the edge's
    // group) is drawn by nobody; layouts use it on purpose, so it crosses nothing.
    for (let el = p; el && el !== svg; el = el.parentElement)
      if (parseFloat(getComputedStyle(el).opacity) === 0) return null;
    const g = p.closest('g[class]'); const n = Math.max(2, Math.ceil(L / 6)); const pts = [];
    for (let i = 0; i <= n; i++) { const q = p.getPointAtLength(L * i / n);
      const s = svg.createSVGPoint(); s.x = q.x; s.y = q.y; const r = s.matrixTransform(m);
      pts.push([Math.round(r.x * 10) / 10, Math.round(r.y * 10) / 10]); }
    return {owner: g ? g.getAttribute('class') : null, pts};
  }).filter(Boolean);

  return JSON.stringify({mark, root, vb, texts, images, fos, shapes, edges,
                         counts: {text: texts.length, image: images.length,
                                  fo: fos.length, shape: shapes.length}});
}"""


def svg_natural_size(markup: str):
    """Read width/height off the root <svg>, falling back to its viewBox."""
    head = markup[:4000]
    w = re.search(r'<svg[^>]*\bwidth="([\d.]+)', head)
    h = re.search(r'<svg[^>]*\bheight="([\d.]+)', head)
    if w and h:
        return float(w.group(1)), float(h.group(1))
    vb = re.search(r'viewBox="[-\d.]+ [-\d.]+ ([\d.]+) ([\d.]+)"', head)
    if vb:
        return float(vb.group(1)), float(vb.group(2))
    return None


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def serve(directory: Path, port: int):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))

    class Quiet(socketserver.TCPServer):
        allow_reuse_address = True

        def handle_error(self, request, client_address):
            pass

    httpd = Quiet(("127.0.0.1", port), handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd


@functools.lru_cache(maxsize=1)
def playwright_bin() -> str:
    """Resolve playwright-cli to something Windows can actually launch.

    npm installs it as a shell script plus a `.cmd` shim. Passing the bare name to
    subprocess fails on Windows with `WinError 2`, because CreateProcess does not apply
    PATHEXT -- it looks for a literal file called `playwright-cli` and finds the bash
    script, which it cannot execute. shutil.which DOES resolve the .CMD, so the fix is
    simply to pass the resolved path rather than the name.
    """
    for name in ("playwright-cli.cmd", "playwright-cli.exe", "playwright-cli"):
        found = shutil.which(name)
        if found:
            return found
    return "playwright-cli"


def pw(session: str, *args, cwd=None, timeout: int = 120):
    # playwright-cli writes a .playwright-cli folder where it is started, so start it in
    # a folder that is deleted afterwards.
    cmd = [playwright_bin(), "-s=" + session, *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd)


def one_line(js: str) -> str:
    """Collapse a JS function to a single line before handing it to playwright-cli.

    playwright-cli wraps the expression in a SINGLE-QUOTED JavaScript string literal
    (`page.evaluate('() => {...}')`). A multi-line function therefore becomes a string
    containing raw newlines, which is a SyntaxError -- reported against the generated
    eval, not against your code, so it reads as if the probe itself is malformed.
    JS is whitespace-insensitive and the probe carries no // comments, so collapsing is
    safe. Never add a line comment to PROBE: it would swallow the rest of the function.
    """
    stripped = re.sub(r"//[^\n]*", "", js)
    return " ".join(stripped.split())


def parse_result(stdout: str):
    """Pull the value out of playwright-cli's `### Result` block.

    eval returns the value JSON-encoded, so the payload is a JSON string containing
    JSON -- it needs decoding twice. Anything else means the probe did not run.
    """
    m = re.search(r"^### Result\s*\n(.*?)(?=^###|\Z)", stdout, re.S | re.M)
    if not m:
        return None
    raw = m.group(1).strip()
    try:
        once = json.loads(raw)
    except Exception:
        return None
    if isinstance(once, str):
        try:
            return json.loads(once)
        except Exception:
            return None
    return once


def intersect(a, b, slop=SLOP):
    """Overlap area of two boxes, ignoring `slop` px of edge contact."""
    ax2, ay2 = a["x"] + a["w"], a["y"] + a["h"]
    bx2, by2 = b["x"] + b["w"], b["y"] + b["h"]
    ox = min(ax2, bx2) - max(a["x"], b["x"]) - slop
    oy = min(ay2, by2) - max(a["y"], b["y"]) - slop
    return ox * oy if ox > 0 and oy > 0 else 0.0


def contains(outer, inner, slop=SLOP):
    return (inner["x"] >= outer["x"] - slop and inner["y"] >= outer["y"] - slop
            and inner["x"] + inner["w"] <= outer["x"] + outer["w"] + slop
            and inner["y"] + inner["h"] <= outer["y"] + outer["h"] + slop)


def _is_lifeline(owner):
    """A sequence-diagram lifeline: d2 names its group, in base64, `(actor -- )[n]`,
    an edge with no target. Lifelines cross every message label by design."""
    import base64
    cls = (owner or "").split(" ")[0]
    try:
        name = base64.b64decode(cls + "=" * (-len(cls) % 4)).decode("utf-8")
    except Exception:
        return False
    return bool(re.search(r" -- \)\[\d+\]$", name))


def _inside(pt, b, inset):
    return (b["x"] + inset < pt[0] < b["x"] + b["w"] - inset
            and b["y"] + inset < pt[1] < b["y"] + b["h"] - inset)


def edge_crossings(texts, shapes, edges):
    """(check, detail) for each line through a card it does not connect, or over a label,
    and for each pair of lines that overlap (edges_overlapping) or cross (edges_crossing).

    A card is a shape that holds no other shape; a container (zone, boundary, group) is
    allowed to have lines through it. A line's own end cards are the ones within 20 px of
    its first or last point. Its own label is the text in the same classed group.
    """
    boxes = [s["box"] for s in shapes]
    cards = [b for b in boxes
             if not any(o is not b and contains(b, o) and o["w"] * o["h"] < b["w"] * b["h"]
                        for o in boxes)]

    def name(b):
        inner = [t["content"] for t in texts if contains(b, t["box"])]
        return inner[0] if inner else "a %.0fx%.0f shape" % (b["w"], b["h"])

    def near(pt, b, pad=20):
        return (b["x"] - pad <= pt[0] <= b["x"] + b["w"] + pad
                and b["y"] - pad <= pt[1] <= b["y"] + b["h"] + pad)

    loose = [t for t in texts if not any(contains(c, t["box"]) for c in cards)]
    found = []
    for e in edges:
        pts = e["pts"]
        if len(pts) < 2 or _is_lifeline(e.get("owner")):
            continue
        start, end = pts[0], pts[-1]
        label = next((t["content"] for t in texts if t.get("owner") == e.get("owner")), None)
        what = "the line %s" % ("labelled %r" % label if label else "from (%.0f, %.0f)" % tuple(start))
        for c in cards:
            if near(start, c) or near(end, c):
                continue
            if sum(_inside(pt, c, 6) for pt in pts) >= 2:
                found.append(("edge-through-card",
                              "%s runs through %r, which it does not connect -- reorder "
                              "declarations or add an invisible placement edge"
                              % (what, name(c))))
        for t in loose:
            if t.get("owner") and t.get("owner") == e.get("owner"):
                continue
            if any(_inside(pt, t["box"], 1) for pt in pts):
                found.append(("edge-over-label",
                              "%s crosses the label %r -- move the label (label.near) "
                              "or the line" % (what, t["content"])))
    found += edges_overlapping(edges, texts)
    found += edges_crossing(edges, texts)
    return found


# Two lines closer than OVERLAP_GAP px for at least OVERLAP_RUN px of one of them are drawn
# as one line. Two lines crossing at an angle are that close for only ~10 px, which is what
# the run length tells apart (tests/visual/crossing-clean.d2).
OVERLAP_GAP = 4.0
OVERLAP_RUN = 60.0


def edges_overlapping(edges, texts):
    """(check, detail) for each pair of visible lines that run on top of each other.

    Found on Merge Guardian diagram 17 (2026-12-10): an invisible spacer laid the thick
    API clients -> Telegram line over the dashed API clients -> Slack line for ~300 px,
    and every other check passed it. A reader cannot tell which line goes where.
    """
    live = _live_edges(edges)
    found = []
    for i in range(len(live)):
        for j in range(i + 1, len(live)):
            a, b = live[i], live[j]
            best = _overlap_run(a, b)
            if best >= OVERLAP_RUN:
                found.append(("edge-over-edge",
                              "the line %s and the line %s run on top of each other for "
                              "%.0f px -- a reader cannot tell them apart; move one "
                              "(declaration order, an invisible placement edge)"
                              % (_edge_name(a, texts), _edge_name(b, texts), best)))
    return found


def _live_edges(edges):
    return [e for e in edges if len(e["pts"]) >= 2 and not _is_lifeline(e.get("owner"))]


def _dist(p, q):
    import math
    return math.hypot(p[0] - q[0], p[1] - q[1])


def _overlap_run(a, b):
    """The longest stretch of `a`, in px, that stays within OVERLAP_GAP of `b`."""
    run = best = 0.0
    prev = None
    for p in a["pts"]:
        close = min(_dist(p, q) for q in b["pts"]) <= OVERLAP_GAP
        if close and prev is not None:
            run += _dist(p, prev)
            best = max(best, run)
        elif not close:
            run = 0.0
        prev = p if close else None
    return best


def _edge_name(e, texts):
    """The line's own label; failing that its d2 key, `(a -> b)[0]`, which d2 writes in
    base64 as the group's class, HTML-escaped (`-&gt;`); failing that where it starts."""
    import base64
    import html
    lab = next((t["content"] for t in texts if t.get("owner") == e.get("owner")), None)
    if lab:
        return "labelled %r" % lab
    cls = (e.get("owner") or "").split(" ")[0]
    try:
        key = html.unescape(base64.b64decode(cls + "=" * (-len(cls) % 4)).decode("utf-8"))
        if "->" in key or "<-" in key or "--" in key:
            return key
    except Exception:
        pass
    return "from (%.0f, %.0f)" % tuple(e["pts"][0])


# A crossing closer than END_CLEAR px to an end of either line is where two lines meet at
# a card they share, not a crossing a reader sees.
END_CLEAR = 8.0


def _segment_hit(a, b, c, d):
    """Where segment a-b crosses segment c-d, or None (parallel segments never do)."""
    rx, ry = b[0] - a[0], b[1] - a[1]
    sx, sy = d[0] - c[0], d[1] - c[1]
    den = rx * sy - ry * sx
    if abs(den) < 1e-9:
        return None
    t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / den
    u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / den
    if 0 <= t <= 1 and 0 <= u <= 1:
        return (a[0] + t * rx, a[1] + t * ry)
    return None


def edges_crossing(edges, texts):
    """(check, detail) for each pair of visible lines that cross each other.

    Found on a real deployment diagram (2026-12-11): the production and UAT
    lines left the ingress card on the wrong sides and crossed just below it, although
    declaring them the other way round drew them apart. Every other check passed it,
    because a crossing at an angle is not an overlap (OVERLAP_RUN). A crossing is
    sometimes the only way through (a line that has to reach a card walled in by other
    lines), so this is a WARN: fix it by declaration order, or name it at delivery.
    Pairs that already run on top of each other are left to edge-over-edge.
    """
    live = _live_edges(edges)
    found = []
    for i in range(len(live)):
        for j in range(i + 1, len(live)):
            a, b = live[i], live[j]
            ends = (a["pts"][0], a["pts"][-1], b["pts"][0], b["pts"][-1])
            hits = []
            for p, q in zip(a["pts"], a["pts"][1:]):
                for r, s in zip(b["pts"], b["pts"][1:]):
                    x = _segment_hit(p, q, r, s)
                    if x and min(_dist(x, e) for e in ends) > END_CLEAR:
                        if not hits or _dist(x, hits[-1]) > END_CLEAR:
                            hits.append(x)
            if not hits or _overlap_run(a, b) >= OVERLAP_RUN:
                continue
            found.append(("edge-crossing",
                          "the line %s crosses the line %s at (%.0f, %.0f)%s -- try "
                          "declaring one of them earlier; if every order crosses, name it "
                          "at delivery"
                          % (_edge_name(a, texts), _edge_name(b, texts), hits[0][0],
                             hits[0][1], "" if len(hits) == 1 else
                             " and %d more place(s)" % (len(hits) - 1))))
    return found


def analyse(data: dict):
    """Turn geometry into findings. CRITICAL means a reader will see it and be misled."""
    findings = []

    def add(sev, check, msg):
        findings.append({"severity": sev, "check": check, "detail": msg})

    if data.get("error"):
        add("CRITICAL", "render-loaded", data["error"])
        return findings

    counts = data.get("counts", {})
    if counts.get("text", 0) == 0 and counts.get("fo", 0) == 0:
        add("CRITICAL", "has-labels",
            "nothing textual was drawn -- the diagram rendered but says nothing")

    root = data.get("root") or {}
    texts = data.get("texts", [])
    images = data.get("images", [])
    shapes = data.get("shapes", [])
    fos = data.get("fos", [])

    # 1. Content outside the canvas -- the signature of clipping.
    if root.get("w"):
        for el in texts + images + fos:
            if not contains(root, el["box"], slop=SLOP + 2):
                label = el.get("content") or el["kind"]
                add("CRITICAL", "out-of-canvas",
                    "%s sits outside the canvas -- it will be cut off: %r"
                    % (el["kind"], label))

    # 2. A Markdown block whose laid-out content is taller than the box it was given.
    #    This is exactly the clipped-heading bug: d2 draws a heading that is the first
    #    item of the block's opening list lower than it measured it. Up to v0.12.0 a long
    #    dash, an ellipsis or a code span also made a line wrap in a box one line high.
    for f in fos:
        if f.get("innerH") and f.get("declaredH") and f["innerH"] > f["declaredH"] + SLOP:
            add("CRITICAL", "markdown-clipped",
                "Markdown block content is %.0fpx tall in a %.0fpx box -- it is clipped. "
                "Use `shape: text` for a title; in a list, make a heading in the first item "
                "bold text, or put it above the list. d2 v0.12.0 and older also clip a long dash, "
                "an ellipsis or a code span: update d2. Content: %r"
                % (f["innerH"], f["declaredH"], f["content"]))

    # 3. An icon drawn over its own label.
    for img in images:
        for t in texts:
            area = intersect(img["box"], t["box"])
            if area > 0:
                add("CRITICAL", "icon-over-label",
                    "an icon overlaps the label %r by %.0fpx^2 -- the node was sized to "
                    "its label leaving no room. Set explicit width/height; note that "
                    "`icon.near: top-left` makes this WORSE." % (t["content"], area))

    # 4. Two labels on top of each other.
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            area = intersect(texts[i]["box"], texts[j]["box"])
            if area > 4:
                add("WARN", "label-collision",
                    "labels %r and %r overlap by %.0fpx^2"
                    % (texts[i]["content"], texts[j]["content"], area))

    # 5. A label wider than the shape that owns it. Only checked when the text can be
    #    matched to a shape outline, because a title or a note legitimately has none.
    by_cls = {s["cls"]: s for s in shapes}
    for t in texts:
        owner = t.get("owner")
        if not owner:
            continue
        s = by_cls.get(owner.split(" ")[0])
        if s and not contains(s["box"], t["box"]):
            add("WARN", "label-overflows-shape",
                "label %r extends past its shape -- D2 does not wrap text, so break it "
                "with \\n" % t["content"])

    # 6. A line drawn through a card it does not connect, or across a label not its own.
    #    The geometry checks above all passed on diagrams whose lines ran through cards
    #    and across zone labels; only looking at the PNG caught them, every time.
    #    A line through a card reads as touching it, so that one is CRITICAL; a line over
    #    a label, or two lines crossing at an angle, is usually still readable, so WARN --
    #    fix it or say so at delivery.
    for check, detail in edge_crossings(texts, shapes, data.get("edges", [])):
        add("CRITICAL" if check in ("edge-through-card", "edge-over-edge") else "WARN",
            check, detail)

    # 7. Text too small to read once the diagram is scaled into a document.
    tiny = [t for t in texts if t.get("size") and t["size"] < 9]
    if tiny:
        add("WARN", "tiny-text",
            "%d label(s) render below 9px and will be unreadable when scaled down"
            % len(tiny))

    # 8. A canvas so lopsided that it will be shrunk to nothing in any document.
    if root.get("w") and root.get("h"):
        ratio = max(root["w"], root["h"]) / max(1.0, min(root["w"], root["h"]))
        if ratio > 6:
            add("WARN", "aspect-ratio",
                "canvas is %.1f:1 -- usually the wrong `direction`, or a container that "
                "wants splitting" % ratio)

    return findings


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("svg", help="the rendered .svg to look at")
    ap.add_argument("--out-dir", help="where to write the screenshot (default: beside the svg)")
    ap.add_argument("--session", help="playwright-cli session name (default: one of its own for "
                    "each run, so that several can run at once)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--keep-open", action="store_true",
                    help="leave the browser open so you can poke at it yourself")
    args = ap.parse_args()

    svg = Path(args.svg).resolve()
    if not svg.is_file():
        print("no such file: " + str(svg), file=sys.stderr)
        return 2
    if shutil.which("playwright-cli") is None:
        print("playwright-cli not found on PATH -- install it, or fall back to\n"
              "  python scripts/rasterize.py " + svg.name + " --scale 1\n"
              "and look at the PNG yourself.", file=sys.stderr)
        return 2

    out_dir = Path(args.out_dir).resolve() if args.out_dir else svg.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    png = out_dir / (svg.stem + ".review.png")

    session = args.session or "d2review-%d" % os.getpid()
    work = Path(tempfile.mkdtemp(prefix="d2review-"))
    mark = work.name
    try:
        # Inline the SVG into a wrapper page. `<img>` would render it but give no DOM
        # access, and a bare .svg document never fires its load event.
        markup = svg.read_text(encoding="utf-8", errors="replace")
        markup = re.sub(r"<\?xml[^>]*\?>", "", markup, count=1).strip()
        (work / "review.html").write_text(
            "<!doctype html><meta charset='utf-8'>"
            "<style>html,body{margin:0;padding:0;background:#fff}</style>"
            "<body data-review='" + mark + "'>" + markup + "</body>", encoding="utf-8")

        port = free_port()
        httpd = serve(work, port)
        try:
            pw(session, "open", "http://127.0.0.1:%d/review.html" % port, cwd=work)

            # Size the window to the diagram before measuring or shooting. The default
            # 1280x720 viewport silently crops a tall diagram -- a 2183px-tall pipeline
            # came back as its own top-left corner, which looks like a rendered image
            # and is not one. Capped so a pathological canvas cannot ask for a
            # 30,000px window.
            dims = svg_natural_size(markup)
            if dims:
                w, h = dims
                pw(session, "resize", str(min(int(w) + 40, 4000)),
                   str(min(int(h) + 40, 6000)), cwd=work, timeout=60)

            probe = pw(session, "eval", one_line(PROBE), cwd=work)
            data = parse_result(probe.stdout)
            if data is None:
                print("the probe did not return geometry. playwright-cli said:\n"
                      + (probe.stdout or probe.stderr)[:600], file=sys.stderr)
                return 2
            if data.get("mark") != mark:
                print("session '%s' shows another page, not %s, so nothing was measured. Another run "
                      "uses that session: leave out --session, or give each run its own."
                      % (session, svg.name), file=sys.stderr)
                return 2
            shot = pw(session, "screenshot", "--filename=" + str(png), cwd=work)
            got_png = png.is_file()
        finally:
            httpd.shutdown()
            if args.keep_open:
                print("browser left open: playwright-cli -s=%s close" % session, file=sys.stderr)
            else:
                pw(session, "close", cwd=work, timeout=60)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    findings = analyse(data)
    critical = [f for f in findings if f["severity"] == "CRITICAL"]

    if args.json:
        print(json.dumps({"svg": str(svg), "png": str(png) if got_png else None,
                          "counts": data.get("counts", {}), "findings": findings}, indent=2))
        return 1 if critical else 0

    c = data.get("counts", {})
    print("VISUAL REVIEW  " + svg.name)
    print("  drawn: %d shapes, %d labels, %d icons, %d markdown blocks"
          % (c.get("shape", 0), c.get("text", 0), c.get("image", 0), c.get("fo", 0)))
    root = data.get("root") or {}
    if root.get("w"):
        print("  canvas: %.0f x %.0f px" % (root["w"], root["h"]))
    if got_png:
        print("  screenshot: " + str(png))

    if not findings:
        print("\n  no geometric defects found.")
    else:
        print("")
        for f in findings:
            print("  [%s] %s" % (f["severity"], f["check"]))
            print("      " + f["detail"])

    print("\n  Geometry is only half of it. OPEN THE PNG -- balance, reading order and")
    print("  whether the diagram answers the question are not measurable.")
    return 1 if critical else 0


if __name__ == "__main__":
    sys.exit(main())
