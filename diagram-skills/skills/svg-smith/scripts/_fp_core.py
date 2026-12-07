"""Lane D core: the palette, anatomical limb/frame/blob geometry, and the Scene that collects shapes.

Imported through flat_people.py; not a command. Every colour a kit scene uses comes from one Palette, and every
id from Scene.uid, so two scenes can share a page.
"""
from __future__ import annotations

import colorsys
import math
import random
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.dont_write_bytecode = True


def f(v: float) -> str:
    """A coordinate to 1 decimal, without a trailing .0."""
    s = f"{v:.1f}"
    return s[:-2] if s.endswith(".0") else ("0" if s == "-0" else s)


def _rgb(hex_: str) -> tuple[float, float, float]:
    h = hex_.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _hex(rgb) -> str:
    return "#" + "".join(f"{round(max(0, min(1, c)) * 255):02x}" for c in rgb)


def hsv(hex_: str) -> tuple[float, float, float]:
    """(hue in degrees, saturation 0-1, value 0-1)."""
    h, s, v = colorsys.rgb_to_hsv(*_rgb(hex_))
    return h * 360, s, v


def _with_lightness(hex_: str, light: float) -> str:
    h, _, s = colorsys.rgb_to_hls(*_rgb(hex_))
    return _hex(colorsys.hls_to_rgb(h, max(0.04, min(0.97, light)), s))


def flat_shade(hex_: str, t: float = 0.14, target: str | None = None) -> str:
    """Pre-blended flat shadow colour (zero opacity needed). Scales RGB toward black by default so
    hue stays strictly invariant (preventing deep skin tones from drifting out of finish_check's
    10-45 deg skin band). Pass an explicit `target` hex only when tinting a neutral surface."""
    r0, g0, b0 = _rgb(hex_)
    if target is None:
        return _hex((r0 * (1 - t), g0 * (1 - t), b0 * (1 - t)))
    r1, g1, b1 = _rgb(target)
    return _hex((r0 + (r1 - r0) * t, g0 + (g1 - g0) * t, b0 + (b1 - b0) * t))


_STYLE_DEFAULTS = {
    "modern": dict(
        neutral="#090814",
        slate="#3f3d56",
        greys=("#f2f2f2", "#e6e6e6", "#d6d6e3"),
        skins=("#ed9da0", "#ffb8b8", "#d39b74", "#9f616a", "#6b4239"),
        clothes=("#e6e6e6", "#3f3d56", "#7a8ca8", "#b0899a"),
        hair=("#090814", "#3b271e", "#6e4735"),
    ),
    "classic": dict(
        neutral="#2f2e41",
        slate="#3f3d56",
        greys=("#f1f0f7", "#e2e0ee", "#c7c4d9"),
        skins=("#ffb6b6", "#f4c7a5", "#d39b74", "#a0616a", "#6b4239"),
        clothes=("#3f3d56", "#7a8ca8", "#c9b79c", "#b0899a"),
        hair=("#2f2e41", "#5a3825", "#8b5a3c"),
    ),
}


class Palette:
    """The colours of one scene. Clothes must be muted (HSV saturation < 0.45) so the accent stays the only
    saturated colour; the accent family is derived from the accent in HLS, keeping its hue.

    `style` picks the neutral/grey/skin register: 'modern' (crisp near-black #090814 ink, clean greys, harmonized
    rosy/mauve skins) or 'classic' (#2f2e41 deep slate navy). Explicit colour arguments override the style defaults.
    """

    def __init__(self, accent: str = "#6c63ff", neutral: str | None = None,
                 greys=None, skins=None, clothes=None, hair=None,
                 slate: str | None = None, style: str = "modern"):
        if style not in _STYLE_DEFAULTS:
            raise ValueError(f"style={style!r}; choose one of {tuple(_STYLE_DEFAULTS)}")
        base = _STYLE_DEFAULTS[style]
        neutral = base["neutral"] if neutral is None else neutral
        slate = base["slate"] if slate is None else slate
        greys = base["greys"] if greys is None else greys
        skins = base["skins"] if skins is None else skins
        clothes = base["clothes"] if clothes is None else clothes
        for c in clothes:
            if hsv(c)[1] >= 0.45:
                raise ValueError(f"clothes colour {c} is too saturated (HSV S >= 0.45); it would compete with the accent")
        self.style = style
        self.accent = accent.lower()
        self.neutral = neutral.lower()
        self.slate = slate.lower()
        self.greys = tuple(g.lower() for g in greys)
        self.skins = tuple(s.lower() for s in skins)
        self.clothes = tuple(c.lower() for c in clothes)
        if hair is None:
            self.hair = tuple(h.lower() for h in (neutral, base["hair"][1], base["hair"][2]))
        else:
            self.hair = tuple(h.lower() for h in hair)
        self.family = self._family(self.accent)

    @staticmethod
    def _family(accent: str) -> dict:
        _, L, _ = colorsys.rgb_to_hls(*_rgb(accent))
        pale = min(0.96, max(0.90, L + 0.08))
        light = min(L + 0.18, (L + pale) / 2)
        dark = max(0.04, L - 0.15)
        if dark >= L:                     # an almost black accent: go the other way for the dark step
            dark = L / 2
        return {"accent": accent, "dark": _with_lightness(accent, dark),
                "light": _with_lightness(accent, light), "pale": _with_lightness(accent, pale)}

    def all_colours(self) -> list[str]:
        seen = []
        for c in (*self.family.values(), self.neutral, self.slate, *self.greys, *self.skins, *self.clothes, *self.hair):
            if c not in seen:
                seen.append(c)
        return seen


def tapered(p0, p1, w0: float, w1: float) -> str:
    """Path d of a limb: two round ends of widths w0 and w1 joined by their outer tangents."""
    (x0, y0), (x1, y1) = p0, p1
    r0, r1 = w0 / 2, w1 / 2
    d = math.hypot(x1 - x0, y1 - y0)
    if d <= abs(r0 - r1) + 1e-6:
        r = max(r0, r1)
        cx, cy = (x0, y0) if r0 >= r1 else (x1, y1)
        return (f"M{f(cx - r)} {f(cy)}A{f(r)} {f(r)} 0 1 0 {f(cx + r)} {f(cy)}"
                f"A{f(r)} {f(r)} 0 1 0 {f(cx - r)} {f(cy)}Z")
    tu = math.atan2(y1 - y0, x1 - x0)
    alpha = math.asin(max(-1.0, min(1.0, (r0 - r1) / d)))
    tp, tm = tu + (math.pi / 2 - alpha), tu - (math.pi / 2 - alpha)

    def on(cx, cy, r, t):
        return cx + r * math.cos(t), cy + r * math.sin(t)
    a0p, a1p = on(x0, y0, r0, tp), on(x1, y1, r1, tp)
    a1m, a0m = on(x1, y1, r1, tm), on(x0, y0, r0, tm)
    large1 = 1 if alpha < 0 else 0          # the far end's arc spans pi - 2*alpha
    large0 = 1 if alpha > 0 else 0          # the near end's arc spans pi + 2*alpha
    return (f"M{f(a0p[0])} {f(a0p[1])}L{f(a1p[0])} {f(a1p[1])}"
            f"A{f(r1)} {f(r1)} 0 {large1} 0 {f(a1m[0])} {f(a1m[1])}"
            f"L{f(a0m[0])} {f(a0m[1])}"
            f"A{f(r0)} {f(r0)} 0 {large0} 0 {f(a0p[0])} {f(a0p[1])}Z")


def limb_curve(p0, p1, w0: float, w1: float,
               bulge_pos: float = 0.0, bulge_neg: float = 0.0,
               t_bulge: float = 0.36,
               round_start: bool = True, round_end: bool = False) -> str:
    """Path d of an anatomical limb or sleeve segment with asymmetric curved edges and optional flat cuffs.

    Along the segment axis u = unit(p1 - p0):
      n_pos = (-uy, ux)  (for a downward leg facing right, this is the BACK / calf side)
      n_neg = (uy, -ux)  (for a downward leg facing right, this is the FRONT / shin side)
    Positive `bulge_pos` / `bulge_neg` swells that side outward by that distance in scene units, peaking near
    `t_bulge` along the bone. `round_end=False` gives a crisp flat cuff (trousers, sleeves, ankles).
    """
    (x0, y0), (x1, y1) = p0, p1
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    r0, r1 = w0 / 2, w1 / 2
    if L < 1e-4:
        return tapered(p0, p1, w0, w1)
    ux, uy = dx / L, dy / L
    npx, npy = -uy, ux
    nnx, nny = uy, -ux

    s0p = (x0 + r0 * npx, y0 + r0 * npy)
    s1p = (x1 + r1 * npx, y1 + r1 * npy)
    s1n = (x1 + r1 * nnx, y1 + r1 * nny)
    s0n = (x0 + r0 * nnx, y0 + r0 * nny)

    # Cubic Bezier controls positioned to peak asymmetrically near t_bulge
    t1 = max(0.15, min(0.65, t_bulge * 0.85))
    t2 = max(t1 + 0.15, min(0.88, t_bulge + 0.32))

    def side_ctrl(a, b, nx, ny, bulge):
        c1 = (a[0] + (b[0] - a[0]) * t1 + nx * bulge, a[1] + (b[1] - a[1]) * t1 + ny * bulge)
        c2 = (a[0] + (b[0] - a[0]) * t2 + nx * bulge * 0.45, a[1] + (b[1] - a[1]) * t2 + ny * bulge * 0.45)
        return c1, c2

    p_c1, p_c2 = side_ctrl(s0p, s1p, npx, npy, bulge_pos)
    n_c1, n_c2 = side_ctrl(s0n, s1n, nnx, nny, bulge_neg)

    d = f"M{f(s0p[0])} {f(s0p[1])}C{f(p_c1[0])} {f(p_c1[1])} {f(p_c2[0])} {f(p_c2[1])} {f(s1p[0])} {f(s1p[1])}"
    if round_end and r1 > 0.1:
        d += f"A{f(r1)} {f(r1)} 0 0 0 {f(s1n[0])} {f(s1n[1])}"
    else:
        d += f"L{f(s1n[0])} {f(s1n[1])}"
    d += f"C{f(n_c2[0])} {f(n_c2[1])} {f(n_c1[0])} {f(n_c1[1])} {f(s0n[0])} {f(s0n[1])}"
    if round_start and r0 > 0.1:
        d += f"A{f(r0)} {f(r0)} 0 0 0 {f(s0p[0])} {f(s0p[1])}"
    return d + "Z"


def bent_limb(p0, p1, p2, w0: float, w1: float, w2: float,
              bulge0: tuple[float, float] = (0.0, 0.0),
              bulge1: tuple[float, float] = (0.0, 0.0),
              round_start: bool = True, round_end: bool = False) -> str:
    """Continuous 2-segment anatomical ribbon (p0 -> p1 -> p2) with smooth rounded elbow/knee bend and optional flat cuff.

    Avoids disconnected two-capsule seams and sharp miter kinks. Along each bone u_i, side '+' is (-uy, ux)
    and side '-' is (uy, -ux). `bulge0` = (pos, neg) on segment p0->p1; `bulge1` = (pos, neg) on segment p1->p2.
    """
    def _seg_frame(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        if L < 1e-4:
            return (1.0, 0.0), (0.0, 1.0), 0.0
        ux, uy = dx / L, dy / L
        return (ux, uy), (-uy, ux), L

    u0, n0, L0 = _seg_frame(p0, p1)
    u1, n1, L1 = _seg_frame(p1, p2)
    if L0 < 1e-4 or L1 < 1e-4:
        return limb_curve(p0, p2, w0, w2, round_start=round_start, round_end=round_end)

    r0, r1, r2 = w0 / 2, w1 / 2, w2 / 2

    def _off(p, n, r):
        return (p[0] + n[0] * r, p[1] + n[1] * r)

    # Endpoints on '+' side and '-' side
    a0p, a0n = _off(p0, n0, r0), _off(p0, n0, -r0)
    a2p, a2n = _off(p2, n1, r2), _off(p2, n1, -r2)

    # Mid-joint points: smooth miter/bevel on both sides; outer side curves generously around elbow/knee
    cross = u0[0] * u1[1] - u0[1] * u1[0]  # >0 means bending toward +n0 (so -n side is outer); <0 means +n side is outer
    # Bisector of the two normals
    bx, by = n0[0] + n1[0], n0[1] + n1[1]
    bl = math.hypot(bx, by)
    if bl < 1e-4:
        bx, by = n0
    else:
        bx, by = bx / bl, by / bl
    cos_half = max(0.38, n0[0] * bx + n0[1] * by)
    # Clamp miter extension so acute bends stay smooth and natural (never exploding spikes)
    miter = min(1.32, 1.0 / cos_half)

    # Side '+' mid junction
    if cross < -0.05:  # '+' is the OUTER side of the bend: two tangent anchors flanking a rounded elbow/knee curve
        j0p = (p1[0] - u0[0] * r1 * 0.44 + n0[0] * r1, p1[1] - u0[1] * r1 * 0.44 + n0[1] * r1)
        j1p = (p1[0] + u1[0] * r1 * 0.44 + n1[0] * r1, p1[1] + u1[1] * r1 * 0.44 + n1[1] * r1)
        jp_ctrl = (p1[0] + bx * r1 * min(1.38, miter * 1.06), p1[1] + by * r1 * min(1.38, miter * 1.06))
        p_outer = True
    else:              # '+' is the INNER crease: small smooth fillet instead of a sharp geometric V-pinch
        j0p = (p1[0] - u0[0] * r1 * 0.34 + n0[0] * r1, p1[1] - u0[1] * r1 * 0.34 + n0[1] * r1)
        j1p = (p1[0] + u1[0] * r1 * 0.34 + n1[0] * r1, p1[1] + u1[1] * r1 * 0.34 + n1[1] * r1)
        jp_ctrl = (p1[0] + bx * r1 * min(1.02, 1.0 / max(0.70, cos_half)), p1[1] + by * r1 * min(1.02, 1.0 / max(0.70, cos_half)))
        p_outer = True

    # Side '-' mid junction
    if cross > 0.05:   # '-' is the OUTER side of the bend
        j0n = (p1[0] - u0[0] * r1 * 0.44 - n0[0] * r1, p1[1] - u0[1] * r1 * 0.44 - n0[1] * r1)
        j1n = (p1[0] + u1[0] * r1 * 0.44 - n1[0] * r1, p1[1] + u1[1] * r1 * 0.44 - n1[1] * r1)
        jn_ctrl = (p1[0] - bx * r1 * min(1.38, miter * 1.06), p1[1] - by * r1 * min(1.38, miter * 1.06))
        n_outer = True
    else:              # '-' is the INNER crease: small smooth fillet instead of a sharp V-pinch
        j0n = (p1[0] - u0[0] * r1 * 0.34 - n0[0] * r1, p1[1] - u0[1] * r1 * 0.34 - n0[1] * r1)
        j1n = (p1[0] + u1[0] * r1 * 0.34 - n1[0] * r1, p1[1] + u1[1] * r1 * 0.34 - n1[1] * r1)
        jn_ctrl = (p1[0] - bx * r1 * min(1.02, 1.0 / max(0.70, cos_half)), p1[1] - by * r1 * min(1.02, 1.0 / max(0.70, cos_half)))
        n_outer = True

    def _cubic_seg(a, b, n, bulge, t_peak=0.40):
        t1, t2 = t_peak * 0.8, min(0.86, t_peak + 0.34)
        c1 = (a[0] + (b[0] - a[0]) * t1 + n[0] * bulge, a[1] + (b[1] - a[1]) * t1 + n[1] * bulge)
        c2 = (a[0] + (b[0] - a[0]) * t2 + n[0] * bulge * 0.45, a[1] + (b[1] - a[1]) * t2 + n[1] * bulge * 0.45)
        return f"C{f(c1[0])} {f(c1[1])} {f(c2[0])} {f(c2[1])} {f(b[0])} {f(b[1])}"

    # Build '+' edge from a0p -> joint -> a2p
    d = f"M{f(a0p[0])} {f(a0p[1])}"
    if p_outer:
        d += _cubic_seg(a0p, j0p, n0, bulge0[0])
        d += f"Q{f(jp_ctrl[0])} {f(jp_ctrl[1])} {f(j1p[0])} {f(j1p[1])}"
        d += _cubic_seg(j1p, a2p, n1, bulge1[0], t_peak=0.35)
    else:
        d += _cubic_seg(a0p, jp, n0, bulge0[0])
        d += _cubic_seg(jp, a2p, n1, bulge1[0], t_peak=0.35)

    # End cap at p2
    if round_end and r2 > 0.1:
        d += f"A{f(r2)} {f(r2)} 0 0 0 {f(a2n[0])} {f(a2n[1])}"
    else:
        d += f"L{f(a2n[0])} {f(a2n[1])}"

    # Build '-' edge back from a2n -> joint -> a0n
    n0m, n1m = (-n0[0], -n0[1]), (-n1[0], -n1[1])
    if n_outer:
        d += _cubic_seg(a2n, j1n, n1m, bulge1[1], t_peak=0.65)
        d += f"Q{f(jn_ctrl[0])} {f(jn_ctrl[1])} {f(j0n[0])} {f(j0n[1])}"
        d += _cubic_seg(j0n, a0n, n0m, bulge0[1], t_peak=0.60)
    else:
        d += _cubic_seg(a2n, jn, n1m, bulge1[1], t_peak=0.65)
        d += _cubic_seg(jn, a0n, n0m, bulge0[1], t_peak=0.60)

    # Start cap at p0
    if round_start and r0 > 0.1:
        d += f"A{f(r0)} {f(r0)} 0 0 0 {f(a0p[0])} {f(a0p[1])}"
    return d + "Z"


def _rrect_subpath(x: float, y: float, w: float, h: float, r: float) -> str:
    r = max(0.0, min(r, w / 2, h / 2))
    if r <= 0.05:
        return f"M{f(x)} {f(y)}H{f(x + w)}V{f(y + h)}H{f(x)}Z"
    return (f"M{f(x + r)} {f(y)}H{f(x + w - r)}A{f(r)} {f(r)} 0 0 1 {f(x + w)} {f(y + r)}"
            f"V{f(y + h - r)}A{f(r)} {f(r)} 0 0 1 {f(x + w - r)} {f(y + h)}"
            f"H{f(x + r)}A{f(r)} {f(r)} 0 0 1 {f(x)} {f(y + h - r)}"
            f"V{f(y + r)}A{f(r)} {f(r)} 0 0 1 {f(x + r)} {f(y)}Z")


def frame_rect(x: float, y: float, w: float, h: float, border: float, r: float = 0.0) -> str:
    """Filled hollow rounded frame (use with fill-rule='evenodd'), for crisp UI borders without stroke."""
    b = max(0.5, min(border, w / 3, h / 3))
    return _rrect_subpath(x, y, w, h, r) + _rrect_subpath(x + b, y + b, w - 2 * b, h - 2 * b, max(0.0, r - b))


def smooth_closed(points) -> str:
    """Closed Catmull-Rom spline through the points, as cubic Beziers."""
    n = len(points)
    P = points
    d = f"M{f(P[0][0])} {f(P[0][1])}"
    for i in range(n):
        a, b, c, e = P[i - 1], P[i], P[(i + 1) % n], P[(i + 2) % n]
        c1 = (b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6)
        c2 = (c[0] - (e[0] - b[0]) / 6, c[1] - (e[1] - b[1]) / 6)
        d += f"C{f(c1[0])} {f(c1[1])} {f(c2[0])} {f(c2[1])} {f(c[0])} {f(c[1])}"
    return d + "Z"


def blob_path(cx: float, cy: float, rx: float, ry: float, seed: int = 0) -> str:
    """A soft, slightly irregular closed shape: 8 points on an ellipse with seeded radius wobble."""
    rng = random.Random(seed)
    pts = []
    for i in range(8):
        t = 2 * math.pi * i / 8 + rng.uniform(-0.12, 0.12)
        k = rng.uniform(0.88, 1.08)
        pts.append((cx + rx * k * math.cos(t), cy + ry * k * math.sin(t)))
    return smooth_closed(pts)


@dataclass
class Placed:
    anchors: dict = field(default_factory=dict)
    bbox: tuple = (0.0, 0.0, 0.0, 0.0)


class Scene:
    """Collects SVG fragments with a z-order and writes one namespaced, flat file."""

    def __init__(self, width: int, height: int, palette: Palette, ns: str = "fp-", background: str | None = None):
        self.width, self.height, self.palette, self.ns, self.background = width, height, palette, ns, background
        self._items: list[tuple[float, int, str]] = []
        self._n = 0
        self._ids: dict[str, int] = {}

    def uid(self, name: str) -> str:
        k = self._ids.get(name, 0)
        self._ids[name] = k + 1
        return f"{self.ns}{name}" if k == 0 else f"{self.ns}{name}-{k}"

    def add(self, svg: str, z: float = 0) -> None:
        bad = [m for m in re.findall(r'\bid="([^"]+)"', svg) if not m.startswith(self.ns)]
        if bad:
            raise ValueError(
                f"unprefixed id(s) {bad} in Scene.add(); wrap every id with scene.uid('name') "
                f"so ids start with {self.ns!r}"
            )
        self._items.append((z, self._n, svg))
        self._n += 1

    def to_svg(self, title: str, desc: str = "") -> str:
        tid = f"{self.ns}title"
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.height}" '
                f'width="{self.width}" height="{self.height}" overflow="hidden" role="img" aria-labelledby="{tid}" '
                f'data-fp-ns="{self.ns}" data-fp-accent="{",".join(self.palette.family.values())}">')
        parts = [head, f'<title id="{tid}">{_esc(title)}</title>']
        if desc:
            parts.append(f'<desc id="{self.ns}desc">{_esc(desc)}</desc>')
        if self.background:
            parts.append(f'<rect id="{self.ns}background" x="0" y="0" width="{self.width}" height="{self.height}" '
                         f'fill="{self.background}"/>')
        parts += [svg for _, _, svg in sorted(self._items, key=lambda t: (t[0], t[1]))]
        parts.append("</svg>")
        return "\n".join(parts) + "\n"

    def save(self, path, title: str, desc: str = "") -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.to_svg(title, desc), encoding="utf-8", newline="\n")
        return p


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _norm_hex(h: str) -> str:
    h = h.strip().lstrip("#").lower()
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return "#" + h


def place_traced(scene: Scene, svg_path, x: float = 0.0, y: float = 0.0,
                 scale: float = 1.0, remap: dict[str, str] | None = None,
                 z: float = 0) -> Placed:
    """Embed a vectorised flat SVG (from `svg_vectorise.py --palette`) into a Lane D Scene.

    Strips the outer `<svg>` wrapper and metadata, prefixes every inner `id` with `scene.ns` so the
    scene passes the people-gate namespace check, optionally remaps fill hexes in a single non-colliding
    pass, and returns a `Placed` with the embedded viewBox bounds.
    """
    text = Path(svg_path).read_text(encoding="utf-8")
    vb_m = re.search(r'viewBox="([^"]+)"', text)
    vw, vh = 0.0, 0.0
    if vb_m:
        nums = [float(v) for v in re.split(r"[\s,]+", vb_m.group(1).strip()) if v]
        if len(nums) == 4:
            vw, vh = nums[2], nums[3]
    inner = re.sub(r"^\s*<\?xml[^>]*\?>\s*", "", text, flags=re.S)
    inner = re.sub(r"^\s*<svg\b[^>]*>", "", inner, count=1, flags=re.S)
    inner = re.sub(r"</svg>\s*$", "", inner, count=1, flags=re.S)
    inner = re.sub(r"<title\b[^>]*>.*?</title>", "", inner, flags=re.S)
    inner = re.sub(r"<desc\b[^>]*>.*?</desc>", "", inner, flags=re.S).strip()

    # Prefix any inner ids with scene.ns so finish_check --route people sees zero unprefixed ids.
    id_map: dict[str, str] = {}

    def _prefix_id(m):
        raw_id = m.group(1)
        new_id = raw_id if raw_id.startswith(scene.ns) else f"{scene.ns}{raw_id}"
        id_map[raw_id] = new_id
        return f'id="{new_id}"'

    inner = re.sub(r'\bid="([^"]+)"', _prefix_id, inner)
    for old_id, new_id in id_map.items():
        if old_id != new_id:
            inner = inner.replace(f"url(#{old_id})", f"url(#{new_id})")
            inner = inner.replace(f'href="#{old_id}"', f'href="#{new_id}"')

    if remap:
        norm = {_norm_hex(k): _norm_hex(v) for k, v in remap.items()}

        def _remap_fill(m):
            c = _norm_hex(m.group(1))
            return f'fill="{norm.get(c, m.group(1))}"'

        inner = re.sub(r'fill="(#[0-9a-fA-F]{3,6})"', _remap_fill, inner)

    parts = []
    if x != 0.0 or y != 0.0:
        parts.append(f"translate({f(x)},{f(y)})")
    if scale != 1.0:
        parts.append(f"scale({f(scale)})")
    tf = f' transform="{" ".join(parts)}"' if parts else ""
    scene.add(f'<g id="{scene.uid("traced")}"{tf}>{inner}</g>', z=z)

    w, h = vw * scale, vh * scale
    return Placed(
        anchors={"center": (x + w / 2, y + h / 2), "bottom": (x + w / 2, y + h)},
        bbox=(x, y, x + w, y + h),
    )
