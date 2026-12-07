"""Lane D props: crisp Modern framed flat objects that carry a scene's idea, sized for a 300-unit person at scale=1.

Every prop is `name(scene, x, y, scale=1.0, **opts) -> Placed` (except `ground(scene, x0, x1, y)`), uses only
the scene palette (plus white), and puts the full accent on at most one spot. `z` (default 0) sets the draw order.

v2 Modern visual language:
- White interiors framed by filled `frame_rect()` borders (zero outline strokes, crisp UI/card contrast).
- Sculpted two-handled championship trophy, modern bezels on laptops/screens/phones, refined botanical plants.
- Additional celebration and framing helpers (`leaf_sprig`, `podium`, `medal_badge`, `confetti`, `vignette_circle`,
  `crown`, `vec_numeral`) exported in `EXTRA_PROPS` while `PROPS` preserves the 18 canonical prop names.
"""
from __future__ import annotations

import math
import sys

from _fp_core import Placed, Scene, blob_path, f, flat_shade, frame_rect, smooth_closed, tapered

sys.dont_write_bytecode = True
WHITE = "#ffffff"


class _B:
    """Collects one prop's shapes and its extent."""

    def __init__(self, scene: Scene, name: str, z: float = 0):
        self.s, self.name, self.z = scene, name, z
        self.parts: list[str] = []
        self.xs: list[float] = []
        self.ys: list[float] = []

    def _ext(self, x0, y0, x1, y1):
        self.xs += [x0, x1]
        self.ys += [y0, y1]

    def rect(self, x, y, w, h, fill, r=0.0):
        rr = f' rx="{f(r)}"' if r else ""
        self.parts.append(f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}"{rr} fill="{fill}"/>')
        self._ext(x, y, x + w, y + h)

    def frame(self, x, y, w, h, border, fill, r=0.0):
        d = frame_rect(x, y, w, h, border, r)
        self.parts.append(f'<path d="{d}" fill="{fill}" fill-rule="evenodd"/>')
        self._ext(x, y, x + w, y + h)

    def circle(self, cx, cy, r, fill):
        self.parts.append(f'<circle cx="{f(cx)}" cy="{f(cy)}" r="{f(r)}" fill="{fill}"/>')
        self._ext(cx - r, cy - r, cx + r, cy + r)

    def poly(self, pts, fill, smooth=False):
        d = smooth_closed(pts) if smooth else "M" + "L".join(f"{f(a)} {f(b)}" for a, b in pts) + "Z"
        self.parts.append(f'<path d="{d}" fill="{fill}"/>')
        self._ext(min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))

    def path(self, d, fill, extent, evenodd=False):
        rule = ' fill-rule="evenodd"' if evenodd else ""
        self.parts.append(f'<path d="{d}" fill="{fill}"{rule}/>')
        self._ext(*extent)

    def done(self, **anchors) -> Placed:
        self.s.add(f'<g id="{self.s.uid(self.name)}">' + "".join(self.parts) + "</g>", z=self.z)
        return Placed(anchors=dict(anchors), bbox=(min(self.xs), min(self.ys), max(self.xs), max(self.ys)))


def _choose(name, val, allowed):
    if val not in allowed:
        raise ValueError(f"{name}={val!r}; choose one of {allowed}")


def _ring(cx, cy, r_out, r_in) -> str:
    def circ(r):
        return (f"M{f(cx - r)} {f(cy)}A{f(r)} {f(r)} 0 1 0 {f(cx + r)} {f(cy)}"
                f"A{f(r)} {f(r)} 0 1 0 {f(cx - r)} {f(cy)}Z")
    return circ(r_out) + circ(r_in)


def _star5_d(cx: float, cy: float, r: float) -> str:
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.44
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    return "M" + "L".join(f"{f(a)} {f(b)}" for a, b in pts) + "Z"


def _star4_d(cx: float, cy: float, r: float) -> str:
    ir = r * 0.28
    pts = [(cx, cy - r), (cx + ir, cy - ir), (cx + r, cy), (cx + ir, cy + ir),
           (cx, cy + r), (cx - ir, cy + ir), (cx - r, cy), (cx - ir, cy - ir)]
    return "M" + "L".join(f"{f(a)} {f(b)}" for a, b in pts) + "Z"


def vec_numeral(num: int, cx: float, cy: float, h: float, fill: str) -> str:
    """Clean bold geometric vector numerals 1, 2, 3 as filled paths (zero <text> font dependency)."""
    w, t = h * 0.56, h * 0.20
    x0, y0 = cx - w / 2, cy - h / 2
    if num == 1:
        sx = cx - t * 0.52
        return (f'<path d="M{f(sx - t * 0.85)} {f(y0 + t * 0.95)}L{f(sx + t * 0.15)} {f(y0)}'
                f'H{f(sx + t * 1.05)}V{f(y0 + h - t * 0.85)}H{f(cx + w * 0.48)}V{f(y0 + h)}'
                f'H{f(cx - w * 0.48)}V{f(y0 + h - t * 0.85)}H{f(sx)}V{f(y0 + t * 1.35)}'
                f'L{f(sx - t * 0.85)} {f(y0 + t * 1.75)}Z" fill="{fill}"/>')
    if num == 2:
        d = (f"M{f(x0)} {f(y0 + h)}V{f(y0 + h - t * 1.05)}L{f(x0 + w * 0.68)} {f(y0 + h * 0.44)}"
             f"C{f(x0 + w * 0.78)} {f(y0 + h * 0.34)} {f(x0 + w * 0.76)} {f(y0 + t * 0.95)} {f(cx)} {f(y0 + t * 0.95)}"
             f"C{f(x0 + w * 0.24)} {f(y0 + t * 0.95)} {f(x0 + w * 0.22)} {f(y0 + h * 0.29)} {f(x0 + w * 0.22)} {f(y0 + h * 0.34)}"
             f"H{f(x0)}C{f(x0)} {f(y0 + h * 0.10)} {f(x0 + w * 0.20)} {f(y0)} {f(cx)} {f(y0)}"
             f"C{f(x0 + w * 0.82)} {f(y0)} {f(x0 + w)} {f(y0 + h * 0.12)} {f(x0 + w)} {f(y0 + h * 0.32)}"
             f"C{f(x0 + w)} {f(y0 + h * 0.46)} {f(x0 + w * 0.90)} {f(y0 + h * 0.56)} {f(x0 + w * 0.72)} {f(y0 + h * 0.66)}"
             f"L{f(x0 + w * 0.32)} {f(y0 + h - t)}H{f(x0 + w)}V{f(y0 + h)}Z")
        return f'<path d="{d}" fill="{fill}"/>'
    d = (f"M{f(x0 + w * 0.04)} {f(y0 + h * 0.26)}"
         f"C{f(x0 + w * 0.06)} {f(y0 + h * 0.08)} {f(x0 + w * 0.24)} {f(y0)} {f(cx)} {f(y0)}"
         f"C{f(x0 + w * 0.82)} {f(y0)} {f(x0 + w * 0.98)} {f(y0 + h * 0.10)} {f(x0 + w * 0.98)} {f(y0 + h * 0.26)}"
         f"C{f(x0 + w * 0.98)} {f(y0 + h * 0.38)} {f(x0 + w * 0.88)} {f(y0 + h * 0.46)} {f(x0 + w * 0.74)} {f(y0 + h * 0.48)}"
         f"C{f(x0 + w * 0.92)} {f(y0 + h * 0.52)} {f(x0 + w)} {f(y0 + h * 0.62)} {f(x0 + w)} {f(y0 + h * 0.74)}"
         f"C{f(x0 + w)} {f(y0 + h * 0.92)} {f(x0 + w * 0.80)} {f(y0 + h)} {f(cx)} {f(y0 + h)}"
         f"C{f(x0 + w * 0.22)} {f(y0 + h)} {f(x0 + w * 0.04)} {f(y0 + h * 0.90)} {f(x0 + w * 0.02)} {f(y0 + h * 0.72)}"
         f"H{f(x0 + w * 0.24)}"
         f"C{f(x0 + w * 0.26)} {f(y0 + h * 0.80)} {f(x0 + w * 0.36)} {f(y0 + h * 0.84)} {f(cx)} {f(y0 + h * 0.84)}"
         f"C{f(x0 + w * 0.68)} {f(y0 + h * 0.84)} {f(x0 + w * 0.76)} {f(y0 + h * 0.78)} {f(x0 + w * 0.76)} {f(y0 + h * 0.71)}"
         f"C{f(x0 + w * 0.76)} {f(y0 + h * 0.62)} {f(x0 + w * 0.66)} {f(y0 + h * 0.57)} {f(x0 + w * 0.42)} {f(y0 + h * 0.57)}"
         f"V{f(y0 + h * 0.42)}"
         f"C{f(x0 + w * 0.64)} {f(y0 + h * 0.42)} {f(x0 + w * 0.74)} {f(y0 + h * 0.36)} {f(x0 + w * 0.74)} {f(y0 + h * 0.28)}"
         f"C{f(x0 + w * 0.74)} {f(y0 + h * 0.20)} {f(x0 + w * 0.66)} {f(y0 + h * 0.16)} {f(cx)} {f(y0 + h * 0.16)}"
         f"C{f(x0 + w * 0.36)} {f(y0 + h * 0.16)} {f(x0 + w * 0.28)} {f(y0 + h * 0.21)} {f(x0 + w * 0.26)} {f(y0 + h * 0.26)}Z")
    return f'<path d="{d}" fill="{fill}"/>'


def laptop(scene, x, y, scale=1.0, view="side", facing="right", z=0):
    _choose("view", view, ("side", "front"))
    _choose("facing", facing, ("right", "left"))
    p, k = scene.palette, scale
    b = _B(scene, "laptop", z)
    if view == "front":
        b.rect(x - 64 * k, y - 82 * k, 128 * k, 76 * k, WHITE, 7 * k)
        b.frame(x - 64 * k, y - 82 * k, 128 * k, 76 * k, 3.2 * k, p.neutral, 7 * k)
        b.rect(x - 52 * k, y - 70 * k, 104 * k, 52 * k, p.greys[0], 3 * k)
        b.circle(x, y - 44 * k, 5 * k, WHITE)
        b.rect(x - 82 * k, y - 7 * k, 164 * k, 7 * k, p.slate, 3.5 * k)
        return b.done(screen_centre=(x, y - 44 * k))
    sgn = 1 if facing == "right" else -1
    b.rect(x - 50 * k, y - 6 * k, 100 * k, 6 * k, p.neutral, 3 * k)
    hx = x + sgn * 48 * k
    top = (hx + sgn * 14 * k, y - 78 * k)
    b.poly([(hx, y - 4 * k), top, (top[0] - sgn * 7 * k, top[1] - 2 * k), (hx - sgn * 8 * k, y - 6 * k)], p.slate)
    return b.done(screen_centre=((hx + top[0]) / 2, (y + top[1]) / 2))


def screen(scene, x, y, scale=1.0, rows=3, z=0):
    p, k = scene.palette, scale
    w, h = 264 * k, 174 * k
    top = y - 28 * k - h
    b = _B(scene, "screen", z)
    b.rect(x - 10 * k, y - 28 * k, 20 * k, 24 * k, p.greys[2])
    b.rect(x - 40 * k, y - 6 * k, 80 * k, 6 * k, p.slate, 3 * k)
    b.rect(x - w / 2, top, w, h, WHITE, 12 * k)
    b.frame(x - w / 2, top, w, h, 4.5 * k, p.neutral, 12 * k)
    # Minimal window dots at top-left
    for i in range(3):
        b.circle(x - w / 2 + (18 + i * 10) * k, top + 16 * k, 2.8 * k, p.greys[2])
    inner_top = top + 28 * k
    avail = h - 42 * k
    for i in range(rows):
        ry = inner_top + i * avail / rows
        rh = avail / rows - 10 * k
        rx_ = x - w / 2 + 18 * k
        rw = w - 36 * k
        b.rect(rx_, ry, rw, rh, p.greys[0], 8 * k)
        b.frame(rx_, ry, rw, rh, 1.5 * k, p.greys[2], 8 * k)
        b.circle(rx_ + rh * 0.52, ry + rh / 2, rh * 0.28, p.family["accent"] if i == 0 else p.greys[2])
        b.rect(rx_ + rh + 6 * k, ry + rh * 0.36, (rw - rh - 24 * k) * (0.82 - 0.14 * i), rh * 0.26, p.slate if i == 0 else p.greys[2], rh * 0.13)
    return b.done(screen_centre=(x, top + h / 2))


def phone(scene, x, y, scale=1.0, z=0):
    p, k = scene.palette, scale
    b = _B(scene, "phone", z)
    b.rect(x - 16 * k, y - 28 * k, 32 * k, 56 * k, p.neutral, 6 * k)
    b.rect(x - 13 * k, y - 23 * k, 26 * k, 44 * k, WHITE, 3 * k)
    b.rect(x - 5 * k, y - 25.5 * k, 10 * k, 1.8 * k, p.slate, 0.9 * k)
    b.rect(x - 9 * k, y - 14 * k, 18 * k, 4 * k, p.greys[1], 2 * k)
    b.rect(x - 9 * k, y - 6 * k, 12 * k, 3.5 * k, p.greys[2], 1.75 * k)
    return b.done(screen_centre=(x, y - 1 * k))


def card(scene, x, y, scale=1.0, lines=3, tick=False, z=0):
    p, k = scene.palette, scale
    w, h = 176 * k, (44 + 22 * lines) * k
    b = _B(scene, "card", z)
    b.rect(x, y, w, h, WHITE, 12 * k)
    b.frame(x, y, w, h, 2.2 * k, p.greys[2], 12 * k)
    b.circle(x + 28 * k, y + 28 * k, 12 * k, p.greys[1])
    b.rect(x + 48 * k, y + 23 * k, 96 * k, 10 * k, p.slate, 5 * k)
    for i in range(lines - 1):
        b.rect(x + 18 * k, y + (54 + 22 * i) * k, (136 - 26 * (i % 2)) * k, 8 * k, p.greys[1], 4 * k)
    if tick:
        cx, cy = x + w - 4 * k, y + 4 * k
        b.circle(cx, cy, 17 * k, p.family["accent"])
        b.poly([(cx - 8 * k, cy), (cx - 2 * k, cy + 6 * k), (cx + 9 * k, cy - 6 * k), (cx + 6 * k, cy - 9 * k),
                (cx - 2 * k, cy + 1 * k), (cx - 5 * k, cy - 3 * k)], WHITE)
    return b.done(top_left=(x, y), centre=(x + w / 2, y + h / 2))


def chart(scene, x, y, scale=1.0, kind="bar", z=0):
    _choose("kind", kind, ("bar", "line", "pie"))
    p, k = scene.palette, scale
    w, h = 216 * k, 154 * k
    b = _B(scene, "chart", z)
    b.rect(x, y - h, w, h, WHITE, 12 * k)
    b.frame(x, y - h, w, h, 2.2 * k, p.greys[2], 12 * k)
    if kind == "bar":
        heights = (.42, .68, .54, .88)
        for i, t in enumerate(heights):
            bh = (h - 34 * k) * t
            b.rect(x + (24 + i * 46) * k, y - 16 * k - bh, 30 * k, bh,
                   p.family["accent"] if i == 3 else p.greys[1], 5 * k)
    elif kind == "line":
        pts = [(x + (22 + i * 43) * k, y - (32 + t * 90) * k) for i, t in enumerate((.2, .55, .35, .8, .95))]
        d = "".join(tapered(a, c, 6 * k, 6 * k) for a, c in zip(pts, pts[1:]))
        b.path(d, p.family["accent"], (x, y - h, x + w, y))
        for px, py in pts:
            b.circle(px, py, 5.5 * k, p.slate)
    else:
        cx, cy, r = x + w / 2, y - h / 2, 54 * k
        b.circle(cx, cy, r, p.greys[1])
        a0, a1 = -math.pi / 2, -math.pi / 2 + 2 * math.pi * .3
        d = (f"M{f(cx)} {f(cy)}L{f(cx + r * math.cos(a0))} {f(cy + r * math.sin(a0))}"
             f"A{f(r)} {f(r)} 0 0 1 {f(cx + r * math.cos(a1))} {f(cy + r * math.sin(a1))}Z")
        b.path(d, p.family["accent"], (cx - r, cy - r, cx + r, cy + r))
    b.rect(x + 16 * k, y - 16 * k, w - 32 * k, 2.5 * k, p.slate, 1.2 * k)
    return b.done(top_left=(x, y - h))


def plant(scene, x, y, scale=1.0, kind=0, z=0):
    _choose("kind", kind, (0, 1, 2))
    p, k = scene.palette, scale
    fam = p.family
    b = _B(scene, "plant", z)

    def leaf(base, tip, width, col):
        mx, my = (base[0] + tip[0]) / 2, (base[1] + tip[1]) / 2
        ang = math.atan2(tip[1] - base[1], tip[0] - base[0]) + math.pi / 2
        a = (mx + width * math.cos(ang), my + width * math.sin(ang))
        c = (mx - width * math.cos(ang), my - width * math.sin(ang))
        b.path(f"M{f(base[0])} {f(base[1])}Q{f(a[0])} {f(a[1])} {f(tip[0])} {f(tip[1])}"
               f"Q{f(c[0])} {f(c[1])} {f(base[0])} {f(base[1])}Z", col,
               (min(base[0], tip[0], a[0], c[0]), min(base[1], tip[1], a[1], c[1]),
                max(base[0], tip[0], a[0], c[0]), max(base[1], tip[1], a[1], c[1])))
    top = y - 42 * k
    if kind == 0:
        leaf((x, top), (x - 36 * k, top - 114 * k), 24 * k, fam["accent"])
        leaf((x, top), (x + 38 * k, top - 104 * k), 24 * k, fam["light"])
    elif kind == 1:
        for dx, hh, col in ((-28, 92, "dark"), (0, 126, "accent"), (30, 96, "light")):
            leaf((x, top), (x + dx * k, top - hh * k), 11 * k, fam[col])
    else:
        for dx, dy, r, col in ((-20, -38, 28, "dark"), (20, -42, 26, "light"), (0, -68, 30, "accent")):
            b.circle(x + dx * k, top + dy * k, r * k, fam[col])
    b.poly([(x - 28 * k, y - 44 * k), (x + 28 * k, y - 44 * k), (x + 20 * k, y), (x - 20 * k, y)], p.greys[1])
    b.rect(x - 31 * k, y - 48 * k, 62 * k, 7 * k, p.greys[2], 3.5 * k)
    return b.done(base=(x, y))


def chair(scene, x, y, scale=1.0, seat_y=None, facing="right", z=0):
    _choose("facing", facing, ("right", "left"))
    p, k = scene.palette, scale
    sy = seat_y if seat_y is not None else y - 112 * k
    back = -1 if facing == "right" else 1
    b = _B(scene, "chair", z)
    b.rect(x - 4.5 * k, sy, 9 * k, y - sy - 10 * k, p.neutral)
    b.rect(x - 40 * k, y - 10 * k, 80 * k, 6.5 * k, p.neutral, 3.2 * k)
    for dx in (-36, 36):
        b.circle(x + dx * k, y - 4 * k, 4 * k, p.slate)
    b.poly([(x + back * 38 * k, sy + 6 * k), (x + back * 54 * k, sy - 118 * k), (x + back * 34 * k, sy - 122 * k),
            (x + back * 22 * k, sy + 4 * k)], p.greys[2], smooth=True)
    b.rect(x - 48 * k, sy, 96 * k, 15 * k, p.greys[1], 7.5 * k)
    return b.done(seat=(x, sy))


def desk(scene, x, y, scale=1.0, top_y=None, z=0):
    p, k = scene.palette, scale
    ty = top_y if top_y is not None else y - 150 * k
    b = _B(scene, "desk", z)
    for dx in (-112, 102):
        b.rect(x + dx * k, ty + 8 * k, 9 * k, y - ty - 8 * k, p.neutral)
    b.rect(x - 132 * k, ty, 264 * k, 10 * k, p.slate, 4 * k)
    return b.done(top=(x, ty), top_left=(x - 132 * k, ty), top_right=(x + 132 * k, ty))


def megaphone(scene, x, y, scale=1.0, facing="right", z=0):
    _choose("facing", facing, ("right", "left"))
    p, k, s = scene.palette, scale, (1 if facing == "right" else -1)
    b = _B(scene, "megaphone", z)
    b.rect(x - 5 * k, y - 4 * k, 10 * k, 26 * k, p.neutral, 4 * k)
    b.poly([(x - s * 10 * k, y - 12 * k), (x + s * 68 * k, y - 34 * k), (x + s * 68 * k, y + 22 * k),
            (x - s * 10 * k, y + 4 * k)], p.greys[1])
    b.poly([(x + s * 64 * k, y - 36 * k), (x + s * 76 * k, y - 36 * k), (x + s * 76 * k, y + 24 * k),
            (x + s * 64 * k, y + 24 * k)], p.family["accent"])
    return b.done(mouth=(x + s * 76 * k, y - 6 * k))


def magnifier(scene, x, y, scale=1.0, z=0):
    p, k = scene.palette, scale
    cx, cy = x + 52 * k, y - 52 * k
    b = _B(scene, "magnifier", z)
    b.path(tapered((x, y), (cx - 22 * k, cy + 22 * k), 12 * k, 10 * k), p.neutral, (x - 6 * k, cy, cx, y + 6 * k))
    b.circle(cx, cy, 26 * k, WHITE)
    b.path(_ring(cx, cy, 33 * k, 26 * k), p.neutral, (cx - 33 * k, cy - 33 * k, cx + 33 * k, cy + 33 * k), evenodd=True)
    return b.done(lens=(cx, cy))


def envelope(scene, x, y, scale=1.0, z=0):
    p, k = scene.palette, scale
    w, h = 112 * k, 74 * k
    b = _B(scene, "envelope", z)
    b.rect(x - w / 2, y - h / 2, w, h, WHITE, 7 * k)
    b.frame(x - w / 2, y - h / 2, w, h, 2.2 * k, p.slate, 7 * k)
    b.poly([(x - w / 2 + 4 * k, y - h / 2 + 4 * k), (x, y + 8 * k), (x + w / 2 - 4 * k, y - h / 2 + 4 * k)], p.greys[1])
    b.circle(x, y + 4 * k, 8 * k, p.family["accent"])
    return b.done(centre=(x, y))


def bubble(scene, x, y, scale=1.0, dots=True, z=0):
    p, k = scene.palette, scale
    w, h = 122 * k, 62 * k
    b = _B(scene, "bubble", z)
    b.poly([(x, y), (x + 8 * k, y - 20 * k), (x + 28 * k, y - 20 * k)], p.greys[2])
    b.rect(x, y - 18 * k - h, w, h, WHITE, 18 * k)
    b.frame(x, y - 18 * k - h, w, h, 2.2 * k, p.greys[2], 18 * k)
    if dots:
        for i in range(3):
            b.circle(x + (35 + 26 * i) * k, y - 18 * k - h / 2, 6 * k, p.slate)
    return b.done(centre=(x + w / 2, y - 18 * k - h / 2))


def check_badge(scene, x, y, scale=1.0, z=0):
    p, k = scene.palette, scale
    b = _B(scene, "check", z)
    b.circle(x, y, 28 * k, p.family["accent"])
    b.poly([(x - 13 * k, y), (x - 4 * k, y + 10 * k), (x + 15 * k, y - 10 * k), (x + 10 * k, y - 15 * k),
            (x - 4 * k, y), (x - 8 * k, y - 5 * k)], WHITE)
    return b.done(centre=(x, y))


def trophy(scene, x, y, scale=1.0, z=0):
    """Sculpted two-handled championship cup with stepped plinth, rim lip, and star emblem."""
    p, k = scene.palette, scale
    fam = p.family
    b = _B(scene, "trophy", z)
    b.rect(x - 28 * k, y - 12 * k, 56 * k, 12 * k, p.neutral, 3 * k)
    b.rect(x - 20 * k, y - 22 * k, 40 * k, 11 * k, p.slate, 2 * k)
    b.poly([(x - 7 * k, y - 22 * k), (x - 5 * k, y - 48 * k), (x + 5 * k, y - 48 * k), (x + 7 * k, y - 22 * k)], fam["dark"])
    for sgn in (-1, 1):
        b.path(_ring(x + sgn * 32 * k, y - 82 * k, 16 * k, 9 * k), fam["dark"],
               (x + sgn * 32 * k - 16 * k, y - 98 * k, x + sgn * 32 * k + 16 * k, y - 66 * k), evenodd=True)
    d_cup = (f"M{f(x - 36 * k)} {f(y - 110 * k)}H{f(x + 36 * k)}"
             f"C{f(x + 36 * k)} {f(y - 68 * k)} {f(x + 20 * k)} {f(y - 48 * k)} {f(x)} {f(y - 46 * k)}"
             f"C{f(x - 20 * k)} {f(y - 48 * k)} {f(x - 36 * k)} {f(y - 68 * k)} {f(x - 36 * k)} {f(y - 110 * k)}Z")
    b.path(d_cup, fam["accent"], (x - 36 * k, y - 110 * k, x + 36 * k, y - 46 * k))
    b.rect(x - 40 * k, y - 114 * k, 80 * k, 8 * k, fam["dark"], 4 * k)
    b.path(_star5_d(x, y - 80 * k, 12 * k), WHITE, (x - 12 * k, y - 92 * k, x + 12 * k, y - 68 * k))
    return b.done(top=(x, y - 114 * k))


def blob(scene, x, y, scale=1.0, rx=200.0, ry=140.0, seed=0, colour="pale", z=-10):
    _choose("colour", colour, tuple(scene.palette.family))
    b = _B(scene, "blob", z)
    rx, ry = rx * scale, ry * scale
    b.path(blob_path(x, y, rx, ry, seed), scene.palette.family[colour], (x - rx * 1.1, y - ry * 1.1, x + rx * 1.1, y + ry * 1.1))
    return b.done(centre=(x, y))


def ground(scene, x0, x1, y, z=-5):
    b = _B(scene, "ground", z)
    b.rect(x0, y, x1 - x0, 3, scene.palette.greys[2], 1.5)
    return b.done(left=(x0, y), right=(x1, y))


def dots(scene, x, y, scale=1.0, n=6, z=-8):
    b = _B(scene, "dots", z)
    for i in range(n):
        b.circle(x + (i % 3) * 18 * scale, y + (i // 3) * 18 * scale, 4 * scale, scene.palette.greys[2])
    return b.done(top_left=(x, y))


def cloud(scene, x, y, scale=1.0, z=-8):
    p, k = scene.palette, scale
    b = _B(scene, "cloud", z)
    for dx, dy, r in ((-30, 0, 20), (0, -14, 28), (32, 0, 20)):
        b.circle(x + dx * k, y + dy * k, r * k, p.greys[0])
    b.rect(x - 30 * k, y, 62 * k, 20 * k, p.greys[0])
    return b.done(centre=(x, y))


# ---- Additional Modern framing & celebration helpers (exported in EXTRA_PROPS) -----------------

def leaf_sprig(scene, x, y, scale=1.0, flip=False, z=-4):
    """Subtle pale botanical corner sprig that softens rigid UI cards and podium edges."""
    p, k = scene.palette, scale
    sgn = -1 if flip else 1
    b = _B(scene, "leaf", z)
    for dx, dy, w, col in ((22, -62, 16, p.greys[1]), (42, -38, 12, p.greys[2])):
        tx, ty = x + sgn * dx * k, y + dy * k
        mx, my = (x + tx) / 2, (y + ty) / 2
        ang = math.atan2(ty - y, tx - x) + math.pi / 2
        a = (mx + w * k * math.cos(ang), my + w * k * math.sin(ang))
        c = (mx - w * k * math.cos(ang), my - w * k * math.sin(ang))
        d = f"M{f(x)} {f(y)}Q{f(a[0])} {f(a[1])} {f(tx)} {f(ty)}Q{f(c[0])} {f(c[1])} {f(x)} {f(y)}Z"
        b.path(d, col, (min(x, tx, a[0], c[0]), min(y, ty, a[1], c[1]), max(x, tx, a[0], c[0]), max(y, ty, a[1], c[1])))
    return b.done(base=(x, y))


def vignette_circle(scene, cx, cy, r=200.0, inner_white=True, z=-10):
    """Crisp circular pale vignette disc (pops cleanly on dark hero bands and light cards)."""
    p = scene.palette
    b = _B(scene, "vignette", z)
    b.circle(cx, cy, r, p.greys[0])
    if inner_white:
        b.circle(cx, cy, r * 0.85, WHITE)
    return b.done(centre=(cx, cy))


def podium(scene, cx, ground_y, scale=1.0, z=-1):
    """Three-tier championship podium (2nd left, 1st center accent, 3rd right) returning top-surface anchors."""
    p, k = scene.palette, scale
    b = _B(scene, "podium", z)
    w1, w2, w3 = 170 * k, 150 * k, 150 * k
    h1, h2, h3 = 114 * k, 82 * k, 58 * k
    specs = [
        (2, cx - w1 / 2 - w2, w2, h2, WHITE, p.greys[2], p.greys[2]),
        (1, cx - w1 / 2, w1, h1, p.family["accent"], p.family["dark"], p.family["light"]),
        (3, cx + w1 / 2, w3, h3, WHITE, p.greys[2], p.slate),
    ]
    for rank, px, pw, ph, body_c, rim_c, disc_c in specs:
        py = ground_y - ph
        b.rect(px, py, pw, ph, body_c, 8 * k)
        if body_c == WHITE:
            b.frame(px, py, pw, ph, 2.2 * k, p.greys[2], 8 * k)
        b.rect(px - 5 * k, py, pw + 10 * k, 11 * k, rim_c, 5.5 * k)
        dcx, dcy = px + pw / 2, py + ph * 0.56
        b.circle(dcx, dcy, 20 * k, disc_c)
        b.parts.append(vec_numeral(rank, dcx, dcy, 22 * k, WHITE))
    return b.done(
        first=(cx, ground_y - h1),
        second=(cx - w1 / 2 - w2 / 2, ground_y - h2),
        third=(cx + w1 / 2 + w3 / 2, ground_y - h3),
    )


def medal_badge(scene, cx, cy, rank=1, scale=1.0, z=4):
    """Ribboned rank medallion (1, 2 or 3) with geometric vector numeral."""
    p, r = scene.palette, 20 * scale
    disc = p.family["accent"] if rank == 1 else (p.greys[2] if rank == 2 else p.slate)
    rib = p.family["dark"] if rank == 1 else p.slate
    b = _B(scene, "medal", z)
    b.poly([(cx - r * 0.55, cy + r * 0.5), (cx - r * 0.85, cy + r * 1.85),
            (cx - r * 0.25, cy + r * 1.48), (cx, cy + r * 1.80), (cx, cy + r * 0.5)], rib)
    b.poly([(cx + r * 0.55, cy + r * 0.5), (cx + r * 0.85, cy + r * 1.85),
            (cx + r * 0.25, cy + r * 1.48), (cx, cy + r * 1.80), (cx, cy + r * 0.5)], flat_shade(rib, 0.14))
    b.circle(cx, cy, r, disc)
    b.parts.append(vec_numeral(rank, cx, cy, r * 0.92, WHITE))
    return b.done(centre=(cx, cy))


def confetti(scene, items, z=3):
    """Geometric celebration confetti: list of ('dot'|'star4'|'rect'|'ribbon', x, y, size, rot, color)."""
    b = _B(scene, "confetti", z)
    for kind, x, y, sz, rot, col in items:
        if kind == "dot":
            b.circle(x, y, sz, col)
        elif kind == "star4":
            b.path(_star4_d(x, y, sz), col, (x - sz, y - sz, x + sz, y + sz))
        elif kind == "rect":
            b.parts.append(f'<rect x="{f(x - sz)}" y="{f(y - sz * 0.42)}" width="{f(sz * 2)}" height="{f(sz * 0.84)}" '
                           f'rx="{f(sz * 0.25)}" fill="{col}" transform="rotate({f(rot)} {f(x)} {f(y)})"/>')
            b._ext(x - sz, y - sz, x + sz, y + sz)
        elif kind == "ribbon":
            d = (f"M{f(x - sz)} {f(y)}Q{f(x - sz * 0.35)} {f(y - sz * 0.7)} {f(x)} {f(y)}"
                 f"Q{f(x + sz * 0.35)} {f(y + sz * 0.7)} {f(x + sz)} {f(y)}"
                 f"L{f(x + sz * 0.92)} {f(y + sz * 0.26)}"
                 f"Q{f(x + sz * 0.32)} {f(y + sz * 0.92)} {f(x - sz * 0.05)} {f(y + sz * 0.24)}"
                 f"Q{f(x - sz * 0.38)} {f(y - sz * 0.44)} {f(x - sz * 0.95)} {f(y + sz * 0.24)}Z")
            b.parts.append(f'<path d="{d}" fill="{col}" transform="rotate({f(rot)} {f(x)} {f(y)})"/>')
            b._ext(x - sz, y - sz, x + sz, y + sz)
    return b.done()


PROPS = {fn.__name__: fn for fn in (laptop, screen, phone, card, chart, plant, chair, desk, megaphone, magnifier,
                                    envelope, bubble, check_badge, trophy, blob, ground, dots, cloud)}
EXTRA_PROPS = {fn.__name__: fn for fn in (leaf_sprig, vignette_circle, podium, medal_badge, confetti)}
