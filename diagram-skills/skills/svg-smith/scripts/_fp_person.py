"""Lane D rig: one flat person built from unified silhouette-first curves driven by an anatomical skeleton.

Angles are in screen degrees for a person facing right: 0 points forward, 90 straight down, -90 straight up.
Shoulders and hips are absolute; elbows and knees are bends relative to the bone above (an elbow bends the
forearm forward and up, a knee bends the shin back). Joint names are anatomical: facing right, the right side
is the near side (drawn in front); facing left, the figure is the mirror image and the left side is near.

v4 silhouette-first rewrite (post Critic Round 2):
- Integrated deltoid-to-torso curves and inset far shoulders (zero detached sleeve bumps or seated back notches).
- Curved-spine editorial torso (no pigeon-chest bulge, no cardboard slab, no artificial vertical shirt crease).
- Rotated-hem-aware waistband tuck (impossible for trouser corners to poke behind leaned shirt hems).
- True contrapposto standing legs (no backward bird-knee kinks), soft-knee stride walk, and flexed/foreshortened shoes.
- Natural seated geometry (sloped curved lap, flush glute arc, staggered shins, draped knee-length seated skirt).
- Soft teardrop editorial hands, consistent sturdy necks, and five genuinely distinct hair silhouettes.
"""
from __future__ import annotations

import math
import sys

sys.dont_write_bytecode = True

from _fp_core import Placed, Scene, _rgb, bent_limb, f, flat_shade, limb_curve, smooth_closed

POSES = ("stand", "walk", "wave", "point", "hold", "sit", "reach", "think")
HAIR = ("short", "bun", "long", "curly", "ponytail")
HEADWEAR = (None, "hijab")
TOPS = ("tee", "long")
BOTTOMS = ("trousers", "skirt")
VIEWS = ("front", "three_quarter")
LEGS = ("apart", "crossed")
COLOUR_KEYS = ("top", "bottoms", "hair", "shoes", "hijab")
JOINTS = ("l_shoulder", "l_elbow", "r_shoulder", "r_elbow", "l_hip", "l_knee", "r_hip", "r_knee", "neck", "spine")
JOINT_LIMITS = {
    "l_shoulder": (-170.0, 170.0), "r_shoulder": (-170.0, 170.0),
    "l_elbow": (0.0, 150.0), "r_elbow": (0.0, 150.0),
    "l_hip": (-20.0, 150.0), "r_hip": (-20.0, 150.0),
    "l_knee": (0.0, 150.0), "r_knee": (0.0, 150.0),
    "neck": (-15.0, 35.0),
    "spine": (-25.0, 40.0),
}
_CROSSED_NEAR = (-10.0, 76.0)

# View offsets in head units: (near sh_x, far sh_x, near hip_x, far hip_x, torso_near_k, torso_far_k, shift)
# Far shoulder sits cleanly inside the torso envelope so it never pokes out as a nub or back V-notch.
_VIEW = {
    "front":         (0.60, -0.46, 0.27, -0.27, 1.00, 1.00, 0.00),
    "three_quarter": (0.34, -0.16, 0.20, -0.02, 0.92, 0.68, 0.05),
}
HEADS_TALL = 7.45

# Natural editorial poses — genuinely distinct stances per pose (no cloned standing legs):
# - stand: relaxed contrapposto; wave: lively wide base; point: editorial step-in stride;
# - hold: balanced base + vertically separated arms (no overlapping X);
# - reach: dynamic stretch with trailing step; think: casual relaxed front-knee pause.
_POSE = {
    "stand": {"near": (92, 14, 88, 2),    "far": (84, 16, 98, 4),    "spine": 0.0,  "neck": 0.0},
    "walk":  {"near": (62, 24, 72, 12),   "far": (118, 18, 108, 28), "spine": 5.5,  "neck": 2.0},
    "wave":  {"near": (-20, 56, 82, 4),   "far": (98, 18, 102, 4),   "spine": -3.5, "neck": -2.0},
    "point": {"near": (44, 46, 80, 7),    "far": (96, 18, 106, 6),   "spine": 4.0,  "neck": 2.0},
    "hold":  {"near": (76, 94, 86, 4),    "far": (42, 54, 96, 5),    "spine": 2.0,  "neck": 3.0},
    "sit":   {"near": (70, 68, 8, 74),    "far": (76, 58, 3, 98),    "spine": 4.0,  "neck": 5.0},
    "reach": {"near": (-50, 24, 83, 4),   "far": (104, 20, 105, 8),  "spine": -4.0, "neck": -5.0},
    "think": {"near": (74, 136, 86, 3),   "far": (88, 90, 99, 4),    "spine": 2.0,  "neck": 8.0},
}

# Anatomical proportions in head units (u)
B = dict(
    shin=1.80, thigh=1.84, ankle=0.34, torso=2.02, neck=0.28,
    head_rx=0.43, head_ry=0.51,
    upper=1.28, fore=1.18,
    w_upper=(0.45, 0.36), w_upper_bare=(0.35, 0.28),
    w_fore=(0.29, 0.20), w_fore_sleeve=(0.36, 0.27),
    w_thigh=(0.74, 0.49), w_shin=(0.48, 0.29), w_shin_bare=(0.41, 0.23),
    shoulder_x=0.60, hip_x=0.27,
)


def _lum(hex_: str) -> float:
    r, g, b = _rgb(hex_)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _rot(p, ang, c):
    a = math.radians(ang)
    dx, dy = p[0] - c[0], p[1] - c[1]
    return c[0] + dx * math.cos(a) - dy * math.sin(a), c[1] + dx * math.sin(a) + dy * math.cos(a)


def _pt(p, ang, length):
    a = math.radians(ang)
    return p[0] + length * math.cos(a), p[1] + length * math.sin(a)


def _lerp(a, b, t: float):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _hand_path(wrist, ang_deg: float, u: float, thumb_sign: float = -1.0) -> tuple[str, list]:
    """Soft editorial teardrop-palm hand: clean wrist entry, subtle thumb contour, rounded tapered tip (no pincer notch)."""
    a = math.radians(ang_deg)
    ca, sa = math.cos(a), math.sin(a)
    wx, wy = wrist

    def L(lx, ly):
        ly_ = ly * thumb_sign
        return (wx + (lx * ca - ly_ * sa) * u, wy + (lx * sa + ly_ * ca) * u)

    p0 = L(-0.02, 0.082)
    c1 = L(0.07, 0.105)
    c2 = L(0.14, 0.118)
    p_th = L(0.20, 0.098)       # gentle organic thumb swell (smooth, never a sharp claw)
    c3 = L(0.26, 0.082)
    c4 = L(0.35, 0.056)
    p_tip = L(0.35, -0.002)     # compact rounded fingertip (~0.68x head height)
    c5 = L(0.35, -0.068)
    c6 = L(0.23, -0.102)
    p_out = L(0.12, -0.094)
    c7 = L(0.05, -0.088)
    c8 = L(0.01, -0.082)
    p_end = L(-0.02, -0.080)

    d = (f"M{f(p0[0])} {f(p0[1])}"
         f"C{f(c1[0])} {f(c1[1])} {f(c2[0])} {f(c2[1])} {f(p_th[0])} {f(p_th[1])}"
         f"C{f(c3[0])} {f(c3[1])} {f(c4[0])} {f(c4[1])} {f(p_tip[0])} {f(p_tip[1])}"
         f"C{f(c5[0])} {f(c5[1])} {f(c6[0])} {f(c6[1])} {f(p_out[0])} {f(p_out[1])}"
         f"C{f(c7[0])} {f(c7[1])} {f(c8[0])} {f(c8[1])} {f(p_end[0])} {f(p_end[1])}Z")
    return d, [p0, p_th, p_tip, p_out, p_end]


def _shoe_path(ankle, sole_y: float, u: float, mode: str = "profile") -> tuple[str, str, list]:
    """Pose-aware volumetric sneaker/loafer shoe.

    mode:
      'profile'      — full side-3/4 sneaker with solid heel counter, sloped instep, rounded toe box, flat sole.
      'foreshortened'— softer 3/4-front foot (shorter horizontal span, rounder toe) so front-view feet aren't cloned flags.
      'toe_flex'     — walking trailing foot: forefoot flexes smoothly near the ground while heel lifts cleanly.
    """
    ax, ay = ankle
    if mode == "toe_flex":
        # Heel arched up while forefoot/toe flexes smoothly toward the toe-off contact point
        hb = (ax - 0.16 * u, sole_y - 0.24 * u)
        hm = (ax - 0.23 * u, sole_y - 0.36 * u)
        ht = (ax - 0.14 * u, sole_y - 0.44 * u)
        col = (ax + 0.10 * u, sole_y - 0.34 * u)
        ic1 = (ax + 0.24 * u, sole_y - 0.26 * u)
        ic2 = (ax + 0.36 * u, sole_y - 0.17 * u)
        tt = (ax + 0.48 * u, sole_y - 0.12 * u)
        tc1 = (ax + 0.58 * u, sole_y - 0.09 * u)
        tc2 = (ax + 0.58 * u, sole_y)
        tb = (ax + 0.48 * u, sole_y)
        sole_mid = (ax + 0.20 * u, sole_y - 0.06 * u)
        sh = (ax - 0.13 * u, sole_y - 0.28 * u)
        st = (ax + 0.49 * u, sole_y - 0.055 * u)
        sm_in = (ax + 0.20 * u, sole_y - 0.115 * u)
        shoe_d = (f"M{f(hb[0])} {f(hb[1])}"
                  f"Q{f(hm[0])} {f(hm[1])} {f(ht[0])} {f(ht[1])}"
                  f"L{f(col[0])} {f(col[1])}"
                  f"C{f(ic1[0])} {f(ic1[1])} {f(ic2[0])} {f(ic2[1])} {f(tt[0])} {f(tt[1])}"
                  f"C{f(tc1[0])} {f(tc1[1])} {f(tc2[0])} {f(tc2[1])} {f(tb[0])} {f(tb[1])}"
                  f"Q{f(sole_mid[0])} {f(sole_mid[1])} {f(hb[0])} {f(hb[1])}Z")
        stripe_d = (f"M{f(sh[0])} {f(sh[1])}Q{f(sm_in[0])} {f(sm_in[1])} {f(st[0])} {f(st[1])}"
                    f"L{f(tb[0])} {f(tb[1])}Q{f(sole_mid[0])} {f(sole_mid[1])} {f(hb[0])} {f(hb[1])}Z")
        return shoe_d, stripe_d, [hb, ht, tt, tb]

    k_len = 0.78 if mode == "foreshortened" else 1.0
    hb = (ax - 0.21 * u, sole_y)
    hm = (ax - 0.25 * u, sole_y - 0.16 * u)
    ht = (ax - 0.17 * u, sole_y - 0.33 * u)
    col = (ax + 0.11 * u, sole_y - 0.31 * u)
    ic1 = (ax + 0.22 * u * k_len, sole_y - 0.27 * u)
    ic2 = (ax + 0.36 * u * k_len, sole_y - 0.20 * u)
    tt = (ax + 0.48 * u * k_len, sole_y - 0.16 * u)
    tc1 = (ax + 0.60 * u * k_len, sole_y - 0.13 * u)
    tc2 = (ax + 0.61 * u * k_len, sole_y)
    tb = (ax + 0.52 * u * k_len, sole_y)
    sh = (ax - 0.20 * u, sole_y - 0.06 * u)
    st = (ax + 0.53 * u * k_len, sole_y - 0.06 * u)

    shoe_d = (f"M{f(hb[0])} {f(hb[1])}"
              f"Q{f(hm[0])} {f(hm[1])} {f(ht[0])} {f(ht[1])}"
              f"L{f(col[0])} {f(col[1])}"
              f"C{f(ic1[0])} {f(ic1[1])} {f(ic2[0])} {f(ic2[1])} {f(tt[0])} {f(tt[1])}"
              f"C{f(tc1[0])} {f(tc1[1])} {f(tc2[0])} {f(tc2[1])} {f(tb[0])} {f(tb[1])}"
              f"L{f(hb[0])} {f(hb[1])}Z")
    stripe_d = (f"M{f(sh[0])} {f(sh[1])}L{f(st[0])} {f(st[1])}"
                f"L{f(tb[0])} {f(tb[1])}L{f(hb[0])} {f(hb[1])}Z")
    return shoe_d, stripe_d, [hb, ht, tt, tb]


def _head_path(cx: float, cy: float, rx: float, ry: float) -> tuple[str, list]:
    """Directional 3/4 skull and tapered-chin profile (facing right): fuller cranium back, crisp brow-to-chin taper."""
    top = (cx - 0.12 * rx, cy - ry)
    brow_c1 = (cx + 0.62 * rx, cy - ry)
    brow_c2 = (cx + 1.02 * rx, cy - 0.42 * ry)
    cheek = (cx + 0.96 * rx, cy + 0.12 * ry)
    jaw_c1 = (cx + 0.88 * rx, cy + 0.68 * ry)
    jaw_c2 = (cx + 0.56 * rx, cy + 1.02 * ry)
    chin = (cx + 0.18 * rx, cy + 0.98 * ry)       # forward chin overhang creates crisp facing cue
    nape_c1 = (cx - 0.50 * rx, cy + 0.92 * ry)
    nape_c2 = (cx - 1.02 * rx, cy + 0.44 * ry)
    back = (cx - 1.02 * rx, cy - 0.14 * ry)
    cr_c1 = (cx - 1.00 * rx, cy - 0.72 * ry)
    cr_c2 = (cx - 0.64 * rx, cy - ry)

    d = (f"M{f(top[0])} {f(top[1])}"
         f"C{f(brow_c1[0])} {f(brow_c1[1])} {f(brow_c2[0])} {f(brow_c2[1])} {f(cheek[0])} {f(cheek[1])}"
         f"C{f(jaw_c1[0])} {f(jaw_c1[1])} {f(jaw_c2[0])} {f(jaw_c2[1])} {f(chin[0])} {f(chin[1])}"
         f"C{f(nape_c1[0])} {f(nape_c1[1])} {f(nape_c2[0])} {f(nape_c2[1])} {f(back[0])} {f(back[1])}"
         f"C{f(cr_c1[0])} {f(cr_c1[1])} {f(cr_c2[0])} {f(cr_c2[1])} {f(top[0])} {f(top[1])}Z")
    return d, [top, cheek, chin, back]


class Person:
    def __init__(self, pose: str = "stand", facing: str = "right", height: float = 300.0, skin: int = 0,
                 build: float = 1.0, view: str = "front", legs: str = "apart",
                 hair: str = "short", headwear=None, top: str = "tee", bottoms: str = "trousers",
                 colours: dict | None = None, joints: dict | None = None):
        for name, val, allowed in (("pose", pose, POSES), ("facing", facing, ("right", "left")),
                                   ("view", view, VIEWS), ("legs", legs, LEGS),
                                   ("hair", hair, HAIR), ("headwear", headwear, HEADWEAR),
                                   ("top", top, TOPS), ("bottoms", bottoms, BOTTOMS)):
            if val not in allowed:
                raise ValueError(f"{name}={val!r}; choose one of {allowed}")
        bad_colours = set(colours or {}) - set(COLOUR_KEYS)
        if bad_colours:
            hint = " (use 'hijab' instead of 'headwear')" if "headwear" in bad_colours else ""
            raise ValueError(f"unknown colours keys {sorted(bad_colours)}; allowed keys are {COLOUR_KEYS}{hint}")
        bad = set(joints or {}) - set(JOINTS)
        if bad:
            raise ValueError(f"unknown joints {sorted(bad)}; joints are {JOINTS}")
        if not 0.8 <= build <= 1.4:
            raise ValueError(f"build={build}; use 0.8 (slight) to 1.4 (broad); it widens the body, not the height")
        if legs == "crossed" and pose != "sit":
            raise ValueError(f"legs='crossed' needs pose='sit' (got {pose!r}); for other poses set the hips with joints=")
        self.pose, self.facing, self.height, self.skin, self.build = pose, facing, float(height), skin, float(build)
        self.view, self.legs = view, legs
        self.hair, self.headwear, self.top, self.bottoms = hair, headwear, top, bottoms
        self.colours = dict(colours or {})
        near, far = ("r", "l") if facing == "right" else ("l", "r")
        preset = _POSE[pose]
        base = {"neck": preset["neck"], "spine": preset["spine"]}
        for side, key in ((near, "near"), (far, "far")):
            s, e, h, k = preset[key]
            base.update({f"{side}_shoulder": s, f"{side}_elbow": e, f"{side}_hip": h, f"{side}_knee": k})
        if legs == "crossed":
            base[f"{near}_hip"], base[f"{near}_knee"] = _CROSSED_NEAR
        base.update(joints or {})
        self._angles = {j: float(min(max(base[j], JOINT_LIMITS[j][0]), JOINT_LIMITS[j][1])) for j in JOINTS}
        self._near, self._far = near, far

    def angles(self) -> dict:
        return dict(self._angles)

    # ---- geometry, computed for a person facing right with the hip centre at (0, 0) ---------------
    def _skeleton(self, u: float) -> dict:
        A, n, fr = self._angles, self._near, self._far
        wu = u * self.build
        sk = {}
        v = _VIEW[self.view]
        pivot = (0.0, -0.18 * u)
        sk["pivot"] = pivot
        for side, sh_x, hip_x in ((n, v[0], v[2]), (fr, v[1], v[3])):
            hip = (hip_x * wu, 0.0)
            knee = _pt(hip, A[f"{side}_hip"], B["thigh"] * u)
            shin_ang = A[f"{side}_hip"] + A[f"{side}_knee"]
            ankle = _pt(knee, shin_ang, B["shin"] * u)
            sh_ang = A[f"{side}_shoulder"]
            # Keep shoulder center nestled cleanly inside the sloped shoulder contour; lift gently only on overhead reach
            sh_lift = -0.05 * u if sh_ang < -15 else 0.0
            sh_y = -B["torso"] * u + (0.48 if side == fr else 0.40) * u + sh_lift
            sh = _rot((sh_x * wu + v[6] * u, sh_y), A["spine"], pivot)
            elbow = _pt(sh, sh_ang, B["upper"] * u)
            fore_ang = sh_ang - A[f"{side}_elbow"]
            wrist = _pt(elbow, fore_ang, B["fore"] * u)
            hand = _pt(wrist, fore_ang, 0.19 * u)
            sk[side] = dict(hip=hip, knee=knee, ankle=ankle, shin_ang=shin_ang,
                            sh=sh, elbow=elbow, wrist=wrist, hand=hand, fore_ang=fore_ang)
        # Attach neck slightly behind head center so the chin projects naturally forward
        neck_top = (0.05 * u + v[6] * u, -(B["torso"] + B["neck"]) * u)
        sk["head"] = (neck_top[0] + 0.11 * u, neck_top[1] - B["head_ry"] * u * 0.84)
        sk["neck_top"] = neck_top
        return sk

    def draw(self, scene: Scene, x: float, ground_y: float, z: float = 0) -> Placed:
        pal = scene.palette
        u = self.height / HEADS_TALL
        wu = u * self.build
        sk = self._skeleton(u)
        n, fr = self._near, self._far
        sole = max(sk[s]["ankle"][1] for s in (n, fr)) + B["ankle"] * u
        dy = ground_y - sole
        skin = pal.skins[self.skin % len(pal.skins)]
        c = {"top": pal.family["accent"], "bottoms": pal.neutral, "hair": pal.hair[0], "shoes": pal.neutral,
             "hijab": pal.clothes[2 % len(pal.clothes)]}
        c.update(self.colours)
        tilt, bend = self._angles["neck"], self._angles["spine"]
        _, _, _, _, kn, kf, shift = _VIEW[self.view]

        # Precompute exact rotated shirt hem endpoints so trousers NEVER poke out behind the back hem
        hem_y = 0.18 * u
        hem_r_raw = (0.62 * wu * kn + shift * u, hem_y)
        hem_l_raw = (-0.56 * wu * kf + shift * u, hem_y)
        hem_l_rot = _rot(hem_l_raw, bend, sk["pivot"])
        hem_r_rot = _rot(hem_r_raw, bend, sk["pivot"])

        def T(p):
            return (x + p[0], dy + p[1])

        parts: list[str] = []
        pts: list[tuple[float, float, float]] = []

        def add_path(d, col, sample_pts=(), pad=0.0):
            parts.append(f'<path d="{d}" fill="{col}"/>')
            for px, py in sample_pts:
                pts.append((px, py, pad))

        def curved_limb(a, b, w0, w1, col, bulge_pos=0.0, bulge_neg=0.0, t_bulge=0.36,
                        round_start=True, round_end=False):
            A_, B_ = T(a), T(b)
            d = limb_curve(A_, B_, w0, w1, bulge_pos=bulge_pos, bulge_neg=bulge_neg,
                           t_bulge=t_bulge, round_start=round_start, round_end=round_end)
            parts.append(f'<path d="{d}" fill="{col}"/>')
            pts.extend([(*A_, w0 / 2), (*B_, w1 / 2)])

        def ribbon(p0, p1, p2, w0, w1, w2, col, bulge0=(0.0, 0.0), bulge1=(0.0, 0.0),
                   round_start=True, round_end=False):
            A_, B_, C_ = T(p0), T(p1), T(p2)
            d = bent_limb(A_, B_, C_, w0, w1, w2, bulge0=bulge0, bulge1=bulge1,
                          round_start=round_start, round_end=round_end)
            parts.append(f'<path d="{d}" fill="{col}"/>')
            pts.extend([(*A_, w0 / 2), (*B_, w1 / 2), (*C_, w2 / 2)])

        def ellipse(cx, cy, rx, ry, col, rot=0.0):
            X, Y = T((cx, cy))
            tr = f' transform="rotate({f(rot)} {f(X)} {f(Y)})"' if rot else ""
            parts.append(f'<ellipse cx="{f(X)}" cy="{f(Y)}" rx="{f(rx)}" ry="{f(ry)}" fill="{col}"{tr}/>')
            pts.append((X, Y, max(rx, ry)))

        def poly(points, col, smooth=False):
            P = [T(p) for p in points]
            d = smooth_closed(P) if smooth else "M" + "L".join(f"{f(a)} {f(b)}" for a, b in P) + "Z"
            parts.append(f'<path d="{d}" fill="{col}"/>')
            pts.extend((a, b, 0) for a, b in P)

        def arm(side, shade):
            s = sk[side]
            # Reserve darker garment tone strictly for the separate far limb (0.10 in three_quarter, 0.15 in front)
            top_c = flat_shade(c["top"], 0.1 if self.view == "three_quarter" else 0.15) if shade else c["top"]
            sk_c = flat_shade(skin, 0.15) if shade else skin
            sh_ang = self._angles[f"{side}_shoulder"]

            # For near arm, bridge smoothly from collar/deltoid into sleeve so raised arms have ZERO detached puff
            if not shade:
                collar_pt = _rot((0.18 * wu * kn + shift * u, -B["torso"] * u + 0.14 * u), bend, sk["pivot"])
                rib_pt = _rot((0.40 * wu * kn + shift * u, -B["torso"] * u + 0.82 * u), bend, sk["pivot"])
                deltoid_out = _pt(s["sh"], sh_ang, 0.36 * u)
                g_pts = [T(collar_pt), T(_pt(s["sh"], sh_ang - 90, 0.19 * wu)), T(deltoid_out),
                         T(_pt(s["sh"], sh_ang + 90, 0.19 * wu)), T(rib_pt)]
                d_g = (f"M{f(g_pts[0][0])} {f(g_pts[0][1])}"
                       f"Q{f(g_pts[1][0])} {f(g_pts[1][1])} {f(g_pts[2][0])} {f(g_pts[2][1])}"
                       f"Q{f(g_pts[3][0])} {f(g_pts[3][1])} {f(g_pts[4][0])} {f(g_pts[4][1])}Z")
                parts.append(f'<path d="{d_g}" fill="{top_c}"/>')

            if self.top == "long":
                cuff = _lerp(s["elbow"], s["wrist"], 0.90)
                wrist_in = _lerp(s["elbow"], s["wrist"], 0.80)
                curved_limb(wrist_in, s["wrist"], 0.21 * wu, 0.18 * wu, sk_c,
                            round_start=False, round_end=False)
                ribbon(s["sh"], s["elbow"], cuff,
                       B["w_upper"][0] * wu, B["w_upper"][1] * wu, B["w_fore_sleeve"][1] * wu,
                       top_c, bulge0=(0.04 * wu, 0.03 * wu), bulge1=(0.03 * wu, 0.02 * wu),
                       round_start=True, round_end=False)
            else:
                ribbon(s["sh"], s["elbow"], s["wrist"],
                       B["w_upper_bare"][0] * wu, B["w_upper_bare"][1] * wu, B["w_fore"][1] * wu,
                       sk_c, bulge0=(0.02 * wu, 0.015 * wu), bulge1=(0.025 * wu, 0.015 * wu),
                       round_start=True, round_end=False)
                sleeve_end = _pt(s["sh"], sh_ang, B["upper"] * u * 0.44)
                curved_limb(s["sh"], sleeve_end, B["w_upper"][0] * wu * 1.02, B["w_upper"][1] * wu * 1.10, top_c,
                            bulge_pos=0.035 * wu, bulge_neg=0.025 * wu, t_bulge=0.50,
                            round_start=True, round_end=False)

            ang_norm = ((s["fore_ang"] + 180) % 360) - 180
            thumb_sign = 1.0 if 50 <= ang_norm <= 135 else -1.0
            W_ = T(s["wrist"])
            hd, hpts = _hand_path(W_, s["fore_ang"], u, thumb_sign=thumb_sign)
            add_path(hd, sk_c, hpts)

        def pelvis_bridge():
            """Trouser waist tucked strictly inside the rotated shirt hem — impossible for waist corners to poke out."""
            if self.bottoms != "trousers":
                return
            # Strictly inset from the actual rotated hem left/right edges
            w_l = max(hem_l_rot[0], hem_l_raw[0]) + 0.08 * wu
            w_r = min(hem_r_rot[0], hem_r_raw[0]) - 0.06 * wu
            top_y = max(hem_l_rot[1], hem_r_rot[1]) - 0.08 * u
            if self.pose == "sit":
                # Smooth rounded glute arc flush under the lower back transitioning into the sloped thigh underside
                r_seat = B["w_thigh"][0] * wu * 0.46
                kn_n = sk[n]["knee"]
                p0 = T((w_l + 0.04 * wu, top_y))
                p1 = T((w_r, top_y))
                p2 = T((kn_n[0] * 0.55, r_seat + 0.06 * u))
                p3 = T((w_l + 0.14 * wu, r_seat))
                p4 = T((w_l - 0.02 * wu, (top_y + r_seat) * 0.52))
                d = (f"M{f(p0[0])} {f(p0[1])}L{f(p1[0])} {f(p1[1])}"
                     f"L{f(p2[0])} {f(p2[1])}"
                     f"Q{f((p2[0] + p3[0]) / 2)} {f(p3[1] + 0.04 * u)} {f(p3[0])} {f(p3[1])}"
                     f"Q{f(p4[0])} {f(p4[1])} {f(p0[0])} {f(p0[1])}Z")
                add_path(d, c["bottoms"], [p0, p1, p2, p3])
                return
            mid_y = top_y + 0.24 * u
            bot_y = top_y + 0.44 * u
            p = [T((w_l, top_y)), T((w_r, top_y)),
                 T((w_r + 0.04 * wu, mid_y)),
                 T((sk[n]["hip"][0] + 0.16 * wu, bot_y)),
                 T((sk[fr]["hip"][0] - 0.14 * wu, bot_y)),
                 T((w_l - 0.02 * wu, mid_y))]
            d = (f"M{f(p[0][0])} {f(p[0][1])}L{f(p[1][0])} {f(p[1][1])}"
                 f"Q{f(p[2][0])} {f(p[2][1])} {f(p[3][0])} {f(p[3][1])}"
                 f"L{f(p[4][0])} {f(p[4][1])}"
                 f"Q{f(p[5][0])} {f(p[5][1])} {f(p[0][0])} {f(p[0][1])}Z")
            add_path(d, c["bottoms"], p)

        def leg(side, shade):
            s = sk[side]
            bc = flat_shade(c["bottoms"], 0.18) if shade else c["bottoms"]
            sc = flat_shade(skin, 0.15) if shade else skin
            sh_c = flat_shade(c["shoes"], 0.12) if shade else c["shoes"]

            if self.bottoms == "trousers":
                cuff = _lerp(s["knee"], s["ankle"], 0.85)
                ank_top = _lerp(s["knee"], s["ankle"], 0.72)
                ank_bot = _pt(s["ankle"], s["shin_ang"], 0.13 * u)
                # Keep ankle width >= 0.5x knee width (never matchsticks)
                curved_limb(ank_top, ank_bot, 0.25 * wu, 0.22 * wu, sc,
                            round_start=False, round_end=False)
                # Start thigh strictly inside the rotated shirt hem so zero upper-thigh corner pokes behind the waist
                w_th = B["w_thigh"][0] * wu * (0.86 if self.view == "three_quarter" and self.pose != "sit" else 0.96)
                if self.pose == "sit":
                    hip_in = (max(s["hip"][0] + 0.12 * wu, hem_l_rot[0] + w_th * 0.52), s["hip"][1] + 0.06 * u)
                else:
                    raw_in = _lerp(s["hip"], s["knee"], 0.11)
                    hip_in = (max(raw_in[0], hem_l_rot[0] + w_th * 0.54), max(raw_in[1], hem_y - 0.02 * u))
                ribbon(hip_in, s["knee"], cuff,
                       w_th, B["w_thigh"][1] * wu, B["w_shin"][1] * wu,
                       bc, bulge0=(0.08 * wu, 0.05 * wu), bulge1=(0.10 * wu, 0.015 * wu),
                       round_start=(self.pose == "sit"), round_end=False)
            else:
                ank_bot = _pt(s["ankle"], s["shin_ang"], 0.11 * u)
                curved_limb(s["knee"], ank_bot, B["w_shin_bare"][0] * wu, B["w_shin_bare"][1] * wu, sc,
                            bulge_pos=0.14 * wu, bulge_neg=0.025 * wu, t_bulge=0.28,
                            round_start=True, round_end=False)

            ax, ay = s["ankle"]
            sole_y = ay + B["ankle"] * u
            if shade and ((self.pose == "walk" and s["shin_ang"] > 115) or (self.pose in ("point", "reach") and s["shin_ang"] > 110)):
                shoe_mode = "toe_flex"
            elif self.view == "front" and not shade and self.pose in ("stand", "wave", "point", "hold", "reach", "think"):
                shoe_mode = "foreshortened"
            else:
                shoe_mode = "profile"
            A_s = T((ax, ay))
            sd, stripe_d, spts = _shoe_path(A_s, dy + sole_y, u, mode=shoe_mode)
            add_path(sd, sh_c, spts)
            if not shade and _lum(sh_c) < 0.30:
                parts.append(f'<path d="{stripe_d}" fill="{pal.greys[0]}"/>')

        def torso():
            """100% solid single-color editorial garment (no vertical racing-stripe shadow): sloped trapezius,
            organic waist taper, and subtly swept curved hem."""
            ty = -B["torso"] * u
            sx_r = 0.65 * wu * kn + shift * u
            sx_l = -0.60 * wu * kf + shift * u
            nk_r = 0.24 * wu * kn + shift * u
            nk_l = -0.22 * wu * kf + shift * u
            # Subtle swept editorial hem: slightly curved/flared rather than a flat horizontal ruler
            sweep = 0.07 * u if self.view == "three_quarter" else 0.04 * u
            p_nl = T((nk_l, ty + 0.01 * u))
            p_nr = T((nk_r, ty + 0.01 * u))
            p_nc = T(((nk_l + nk_r) / 2, ty + 0.15 * u))
            p_sr = T((sx_r * 0.96, ty + 0.22 * u))
            p_ch = T((sx_r * 1.02 + (0.04 * wu if self.view == "three_quarter" else 0.0), ty + 0.78 * u))
            p_wr = T((sx_r * 0.85, -0.44 * u))
            p_hr = T((hem_r_raw[0] + 0.04 * wu, hem_y - sweep * 0.35))
            p_hm = T(((hem_l_raw[0] + hem_r_raw[0]) / 2, hem_y + sweep))
            p_hl = T((sx_l * 0.98, hem_y + sweep * 0.45))
            p_wl = T((sx_l * 0.84, -0.42 * u))
            p_bk = T((sx_l * 1.05, ty + 0.70 * u))
            p_sl = T((sx_l * 0.96, ty + 0.22 * u))
            d = (f"M{f(p_nl[0])} {f(p_nl[1])}"
                 f"Q{f(p_nc[0])} {f(p_nc[1])} {f(p_nr[0])} {f(p_nr[1])}"
                 f"Q{f(p_sr[0])} {f(p_sr[1])} {f(p_ch[0])} {f(p_ch[1])}"
                 f"C{f(p_ch[0])} {f(p_ch[1] + 0.34 * u)} {f(p_wr[0])} {f(p_wr[1])} {f(p_hr[0])} {f(p_hr[1])}"
                 f"Q{f(p_hm[0])} {f(p_hm[1])} {f(p_hl[0])} {f(p_hl[1])}"
                 f"C{f(p_wl[0])} {f(p_wl[1])} {f(p_bk[0])} {f(p_bk[1] + 0.32 * u)} {f(p_bk[0])} {f(p_bk[1])}"
                 f"Q{f(p_sl[0])} {f(p_sl[1])} {f(p_nl[0])} {f(p_nl[1])}Z")
            add_path(d, c["top"], [p_nl, p_nr, p_sr, p_ch, p_hr, p_hl, p_bk, p_sl])

        def skirt():
            """Tailored A-line skirt with gentle 10-14 deg flare, stride-following hem, and soft curved seated drape."""
            if self.bottoms != "skirt":
                return
            w_l = max(hem_l_rot[0], hem_l_raw[0]) + 0.06 * wu
            w_r = min(hem_r_rot[0], hem_r_raw[0]) - 0.04 * wu
            top_y = max(hem_l_rot[1], hem_r_rot[1]) - 0.06 * u
            if self.pose == "sit":
                # Soft curved knee-length seated drape following the sloped lap (no razor-flat black bar)
                kn_n = sk[n]["knee"]
                kn_f = sk[fr]["knee"]
                knee_x = max(kn_n[0], kn_f[0]) + 0.16 * wu
                knee_top = min(kn_n[1], kn_f[1]) - 0.22 * wu
                knee_bot = max(kn_n[1], kn_f[1]) + 0.42 * wu
                seat_bot = 0.36 * wu
                p0, p1 = T((w_l + 0.04 * wu, top_y)), T((w_r, top_y))
                p2, p3 = T((knee_x, knee_top)), T((knee_x - 0.14 * wu, knee_bot))
                p4, p5 = T((w_l + 0.12 * wu, seat_bot)), T((w_l, (top_y + seat_bot) * 0.55))
                d = (f"M{f(p0[0])} {f(p0[1])}L{f(p1[0])} {f(p1[1])}"
                     f"Q{f((p1[0] + p2[0]) / 2)} {f(p2[1] - 0.06 * u)} {f(p2[0])} {f(p2[1])}"
                     f"Q{f(p2[0] + 0.04 * u)} {f((p2[1] + p3[1]) / 2)} {f(p3[0])} {f(p3[1])}"
                     f"Q{f((p3[0] + p4[0]) / 2)} {f(p4[1] + 0.06 * u)} {f(p4[0])} {f(p4[1])}"
                     f"Q{f(p5[0])} {f(p5[1])} {f(p0[0])} {f(p0[1])}Z")
                add_path(d, c["bottoms"], [p0, p1, p2, p3, p4])
                return

            wl = T((w_l, top_y))
            wr = T((w_r, top_y))
            end_n = _pt(sk[n]["hip"], self._angles[f"{n}_hip"], B["thigh"] * u * 0.98)
            end_f = _pt(sk[fr]["hip"], self._angles[f"{fr}_hip"], B["thigh"] * u * 0.98)
            hem_l_x = min(end_n[0], end_f[0]) - 0.34 * wu
            hem_r_x = max(end_n[0], end_f[0]) + 0.34 * wu
            hem_l_y = end_f[1] if end_f[0] <= end_n[0] else end_n[1]
            hem_r_y = end_n[1] if end_n[0] >= end_f[0] else end_f[1]
            hl = T((hem_l_x, hem_l_y))
            hr = T((hem_r_x, hem_r_y))
            hm = T(((hem_l_x + hem_r_x) / 2, max(hem_l_y, hem_r_y) + 0.07 * u))
            hl_c = T(((w_l + hem_l_x) / 2 - 0.02 * wu, hem_l_y * 0.48))
            hr_c = T(((w_r + hem_r_x) / 2 + 0.02 * wu, hem_r_y * 0.48))
            d = (f"M{f(wl[0])} {f(wl[1])}L{f(wr[0])} {f(wr[1])}"
                 f"Q{f(hr_c[0])} {f(hr_c[1])} {f(hr[0])} {f(hr[1])}"
                 f"Q{f(hm[0])} {f(hm[1])} {f(hl[0])} {f(hl[1])}"
                 f"Q{f(hl_c[0])} {f(hl_c[1])} {f(wl[0])} {f(wl[1])}Z")
            add_path(d, c["bottoms"], [wl, wr, hr, hl])

        def neck():
            """Offset sturdy neck (~0.42x head width) with crisp 17% diagonal jaw shadow for clean head separation."""
            nt = sk["neck_top"]
            base = (nt[0] - 0.08 * u, -B["torso"] * u + 0.24 * u)
            top_pt = (nt[0] + 0.02 * u, nt[1] - 0.08 * u)
            curved_limb(base, top_pt, 0.38 * u, 0.33 * u, skin,
                        bulge_pos=0.02 * u, round_start=True, round_end=True)
            # Crisp diagonal jaw shadow directly beneath the chin/jawline (hue-preserving _shade)
            sh_p = [T((nt[0] - 0.14 * u, nt[1] - 0.06 * u)),
                    T((nt[0] + 0.18 * u, nt[1] - 0.06 * u)),
                    T((nt[0] + 0.14 * u, nt[1] + 0.13 * u)),
                    T((nt[0] - 0.08 * u, nt[1] + 0.05 * u))]
            d_sh = (f"M{f(sh_p[0][0])} {f(sh_p[0][1])}L{f(sh_p[1][0])} {f(sh_p[1][1])}"
                    f"Q{f(sh_p[2][0])} {f(sh_p[2][1])} {f(sh_p[3][0])} {f(sh_p[3][1])}Z")
            parts.append(f'<path d="{d_sh}" fill="{flat_shade(skin, 0.17)}"/>')

        hx_, hy_ = sk["head"]
        rx, ry = B["head_rx"] * u, B["head_ry"] * u

        def hair_back():
            if self.headwear or self.hair not in ("long", "ponytail", "curly"):
                return
            col = c["hair"]
            if self.hair == "long":
                # Gravity-draped flowing waves behind neck/shoulders (leaves front neck visible!)
                p = [T((hx_ - rx * 1.04, hy_ - ry * 0.24)),
                     T((hx_ - rx * 0.05, hy_ - ry * 0.50)),
                     T((hx_ - rx * 0.12, hy_ + ry * 1.80)),
                     T((hx_ - rx * 0.58, hy_ + ry * 2.08)),
                     T((hx_ - rx * 1.12, hy_ + ry * 1.88)),
                     T((hx_ - rx * 1.10, hy_ + ry * 0.80))]
                add_path(smooth_closed(p), col, p)
            elif self.hair == "ponytail":
                p0 = (hx_ - rx * 0.88, hy_ - ry * 0.42)
                p1 = (hx_ - rx * 1.46, hy_ + ry * 1.18)
                curved_limb(p0, p1, 0.34 * u, 0.10 * u, col,
                            bulge_pos=0.14 * u, bulge_neg=-0.03 * u, t_bulge=0.35,
                            round_start=True, round_end=True)
            elif self.hair == "curly":
                # Organic asymmetric textured halo with varied lobe radii (no twin symmetric cheek puffs)
                lobes = [(-175, 0.90, 0.38), (-145, 0.96, 0.44), (-110, 1.04, 0.48),
                         (-72, 1.02, 0.46), (-36, 0.92, 0.36), (168, 0.86, 0.34)]
                for ang, dist, rad in lobes:
                    a = math.radians(ang)
                    ellipse(hx_ + rx * dist * math.cos(a), hy_ + ry * dist * math.sin(a), rx * rad, rx * rad, col)

        def head():
            H_ = T((hx_, hy_))
            hd, hpts = _head_path(H_[0], H_[1], rx, ry)
            add_path(hd, skin, hpts)
            if not self.headwear:
                ellipse(hx_ - rx * 0.84, hy_ + ry * 0.10, rx * 0.18, ry * 0.21, skin)

        def hair_front():
            """Five genuinely distinct crown/hairline silhouettes (breaks uniform diagonal swim-cap look)."""
            if self.headwear:
                return
            col = c["hair"]
            if self.hair == "short":
                # Higher lofted editorial quiff with crisp side-part wave and tapered temple
                cap = [
                    (hx_ + rx * 0.96, hy_ - ry * 0.38),
                    (hx_ + rx * 0.68, hy_ - ry * 1.12),
                    (hx_ - rx * 0.15, hy_ - ry * 1.24),
                    (hx_ - rx * 0.92, hy_ - ry * 0.90),
                    (hx_ - rx * 1.06, hy_ - ry * 0.12),
                    (hx_ - rx * 0.94, hy_ + ry * 0.16),
                    (hx_ - rx * 0.66, hy_ - ry * 0.06),
                    (hx_ - rx * 0.16, hy_ - ry * 0.36),
                    (hx_ + rx * 0.44, hy_ - ry * 0.62),
                ]
                poly(cap, col, smooth=True)
            elif self.hair == "bun":
                # Sleek pulled-back crown + sculpted top-back bun
                cap = [
                    (hx_ + rx * 0.88, hy_ - ry * 0.44),
                    (hx_ + rx * 0.38, hy_ - ry * 1.08),
                    (hx_ - rx * 0.48, hy_ - ry * 1.10),
                    (hx_ - rx * 1.04, hy_ - ry * 0.48),
                    (hx_ - rx * 0.98, hy_ + ry * 0.06),
                    (hx_ - rx * 0.56, hy_ - ry * 0.16),
                    (hx_ + rx * 0.18, hy_ - ry * 0.54),
                ]
                poly(cap, col, smooth=True)
                ellipse(hx_ - rx * 0.72, hy_ - ry * 1.04, rx * 0.46, rx * 0.42, col, rot=-20.0)
            elif self.hair == "long":
                # Soft side-parted curtain sweep framing the brow and cheek
                cap = [
                    (hx_ + rx * 0.94, hy_ - ry * 0.26),
                    (hx_ + rx * 0.58, hy_ - ry * 1.04),
                    (hx_ - rx * 0.34, hy_ - ry * 1.14),
                    (hx_ - rx * 1.08, hy_ - ry * 0.58),
                    (hx_ - rx * 1.04, hy_ + ry * 0.36),
                    (hx_ - rx * 0.66, hy_ + ry * 0.12),
                    (hx_ - rx * 0.10, hy_ - ry * 0.46),
                    (hx_ + rx * 0.50, hy_ - ry * 0.46),
                ]
                poly(cap, col, smooth=True)
            elif self.hair == "curly":
                # Soft textured crown wave (pairs with asymmetric curly back halo)
                cap = [
                    (hx_ + rx * 0.90, hy_ - ry * 0.42),
                    (hx_ + rx * 0.52, hy_ - ry * 1.12),
                    (hx_ - rx * 0.32, hy_ - ry * 1.22),
                    (hx_ - rx * 1.04, hy_ - ry * 0.72),
                    (hx_ - rx * 0.94, hy_ + ry * 0.02),
                    (hx_ - rx * 0.48, hy_ - ry * 0.24),
                    (hx_ + rx * 0.26, hy_ - ry * 0.56),
                ]
                poly(cap, col, smooth=True)
            else:  # ponytail
                cap = [
                    (hx_ + rx * 0.90, hy_ - ry * 0.40),
                    (hx_ + rx * 0.46, hy_ - ry * 1.10),
                    (hx_ - rx * 0.42, hy_ - ry * 1.12),
                    (hx_ - rx * 1.04, hy_ - ry * 0.50),
                    (hx_ - rx * 0.94, hy_ + ry * 0.10),
                    (hx_ - rx * 0.58, hy_ - ry * 0.14),
                    (hx_ + rx * 0.18, hy_ - ry * 0.50),
                ]
                poly(cap, col, smooth=True)

        def hijab():
            """Gravity-draped hijab: hugs skull (+10%), frames jaw cleanly, drapes downward over shoulders."""
            if self.headwear != "hijab":
                return
            col = c["hijab"]
            ch_r = 0.58 * wu * kn + shift * u
            ch_l = -0.54 * wu * kf + shift * u
            sh_y = -B["torso"] * u + 0.50 * u
            shape = [
                (hx_ - rx * 1.12, hy_ - ry * 0.10),
                (hx_ - rx * 0.68, hy_ - ry * 1.12),
                (hx_ + rx * 0.52, hy_ - ry * 1.14),
                (hx_ + rx * 1.08, hy_ - ry * 0.22),
                (hx_ + rx * 0.86, hy_ + ry * 0.94),
                (ch_r, sh_y),
                ((ch_r + ch_l) / 2, sh_y + 0.20 * u),
                (ch_l, sh_y - 0.04 * u),
                (hx_ - rx * 1.02, hy_ + ry * 0.86),
            ]
            poly(shape, col, smooth=True)
            drape = [
                (hx_ - rx * 0.34, hy_ + ry * 0.86),
                (hx_ + rx * 0.70, hy_ + ry * 0.78),
                (ch_r * 0.78, sh_y - 0.02 * u),
                (ch_l * 0.42, sh_y + 0.08 * u),
            ]
            poly(drape, flat_shade(col, 0.11), smooth=True)
            H_ = T((hx_ + rx * 0.22, hy_ + ry * 0.06))
            fd, fpts = _head_path(H_[0], H_[1], rx * 0.66, ry * 0.72)
            add_path(fd, skin, fpts)

        pivot, back = T(sk["neck_top"]), T(sk["pivot"])

        def rotated(fn, ang, c_):
            i, j = len(parts), len(pts)
            fn()
            if ang and len(parts) > i:
                parts[i:] = [f'<g transform="rotate({f(ang)} {f(c_[0])} {f(c_[1])})">' + "".join(parts[i:]) + "</g>"]
                pts[j:] = [(*_rot((a, b), ang, c_), r) for a, b, r in pts[j:]]

        tilted = lambda fn: rotated(fn, tilt, pivot)
        bent = lambda fn: rotated(fn, bend, back)

        arm(fr, True)
        leg(fr, True)
        pelvis_bridge()
        bent(lambda: tilted(hair_back))
        leg(n, False)
        skirt()
        if bend:
            # Sleek tucked waist-bridge (straight trapezoid inside hem) so leaning leaves zero waist gap or bulge
            poly([(0.52 * wu * kn + shift * u, -0.54 * u), (0.56 * wu * kn + shift * u, hem_y - 0.02 * u),
                  (-0.48 * wu * kf + shift * u, hem_y - 0.02 * u), (-0.46 * wu * kf + shift * u, -0.54 * u)],
                 c["top"], smooth=False)
        bent(lambda: (neck(), torso()))
        bent(lambda: tilted(lambda: (head(), hair_front(), hijab())))
        arm(n, False)

        if self.facing == "left":
            body = f'<g transform="matrix(-1 0 0 1 {f(2 * x)} 0)">' + "".join(parts) + "</g>"
            mx = lambda p: (2 * x - p[0], p[1])
            pts = [(2 * x - a, b, r) for a, b, r in pts]
        else:
            body = "".join(parts)
            mx = lambda p: p
        scene.add(f'<g id="{scene.uid("person")}">{body}</g>', z=z)

        anchors = {f"{'right' if s == 'r' else 'left'}_hand": mx(T(sk[s]["hand"])) for s in ("r", "l")}
        top = min(b - r for _, b, r in pts)
        crown = _rot(_rot(T((sk["head"][0], sk["head"][1] - B["head_ry"] * u)), tilt, pivot), bend, back)
        anchors["head_top"] = (mx(crown)[0], top)
        anchors["head"] = mx(_rot(_rot(T(sk["head"]), tilt, pivot), bend, back))
        anchors["feet"] = (mx(T(((sk["r"]["ankle"][0] + sk["l"]["ankle"][0]) / 2, 0)))[0], ground_y)
        for s_ in ("r", "l"):
            ax, ay = sk[s_]["ankle"]
            anchors[f"{'right' if s_ == 'r' else 'left'}_foot"] = mx(T((ax, ay + B["ankle"] * u)))
        if self.pose == "sit":
            anchors["seat"] = mx(T((0.0, B["w_thigh"][0] * wu / 2)))
        bbox = (min(a - r for a, _, r in pts), top, max(a + r for a, _, r in pts), max(b + r for _, b, r in pts))
        return Placed(anchors=anchors, bbox=bbox)
