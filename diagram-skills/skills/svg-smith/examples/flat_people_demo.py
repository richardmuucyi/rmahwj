#!/usr/bin/env python3
"""Worked example for svg-smith Lane D: four flat people scenes and the pose sheet.

Each scene follows the Lane D rule: one action for the person, one large prop that carries the idea, a pale blob
behind, and room to breathe. They use the CROPPED framing: the figures fill the frame and the bottom edge cuts them
off (the floor sits below the canvas), as in a portal's banner pictures. Copy the STRUCTURE, not the subjects:

  at-laptop    a person leaning in to type at a laptop       sit, three_quarter, spine=14, desk + front-view laptop
  chart-talk   two people at a big bar chart, one pointing   point + hold, both three_quarter, the chart 1.5x
  megaphone    a person calling out, with speech bubbles     joints= puts the hand on the handle below the chin
  reader       a reader lounging with a paper, legs crossed  sit, legs="crossed", spine=-12, neck=24

    python flat_people_demo.py --out <somewhere outside the skill> [--accent "#177b49"]

It imports the toolkit from ../scripts and never writes next to itself. SCENES maps each name to a function
pal -> (Scene, [Placed people], title, {prop name: Placed}), so a test can check how the people fill the frame
and that props do not sit on top of each other or on a face.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from flat_people import PROPS, Palette, Person, Scene, pose_sheet  # noqa: E402

W, H = 640, 440
STAND_FLOOR, STAND_TALL = H + 120, 520         # standing figures: cut off mid-shin by the bottom edge
SIT_FLOOR, SIT_TALL = H + 50, 520              # seated figures: cut off at the feet


def _frame(pal: Palette, ns: str, seed: int, cx=330, rx=290, ry=230) -> Scene:
    s = Scene(W, H, pal, ns=ns)
    PROPS["blob"](s, cx, H - ry * .55, rx=rx, ry=ry, seed=seed)      # the blob runs off the bottom edge too
    return s


def at_laptop(pal: Palette):
    s = _frame(pal, "fp-laptop-", 4)
    me = Person("sit", facing="left", height=SIT_TALL, skin=1, hair="bun", view="three_quarter",
                colours={"top": pal.clothes[1]},
                joints={"spine": 14, "neck": 10, "l_shoulder": 52, "l_elbow": 40}).draw(s, 470, SIT_FLOOR)
    PROPS["chair"](s, me.anchors["seat"][0], SIT_FLOOR, seat_y=me.anchors["seat"][1], facing="left", z=-1)
    hx, hy = me.anchors["left_hand"]
    top = hy + 12
    props = {"desk": PROPS["desk"](s, hx - 70, SIT_FLOOR, top_y=top, scale=1.4, z=-1),
             "laptop": PROPS["laptop"](s, hx - 56, top, scale=1.4, view="front", z=-0.5),   # hand on its keyboard
             "plant": PROPS["plant"](s, 70, H + 10, scale=1.5, kind=0, z=-1)}
    return s, [me], "A person working at a laptop", props


def chart_talk(pal: Palette):
    s = _frame(pal, "fp-chart-", 7)
    chart = PROPS["chart"](s, 278, 300, scale=1.2, kind="bar", z=-1)             # y is its bottom edge; ends at x=530
    him = Person("point", facing="left", height=STAND_TALL, skin=3, hair="curly", top="long", view="three_quarter",
                 colours={"top": pal.clothes[0]}, joints={"spine": -2, "l_shoulder": 36, "l_elbow": 44}).draw(s, 600, STAND_FLOOR)  # natural gravity-dropped gesture toward the bar
    her = Person("hold", facing="right", height=STAND_TALL * .94, skin=0, hair="short", headwear="hijab", build=1.1,
                 view="three_quarter", colours={"top": pal.clothes[2], "hijab": pal.clothes[1]}, bottoms="skirt",
                 joints={"spine": 6, "l_shoulder": 88, "l_elbow": 10, "r_shoulder": 70, "r_elbow": 92}
                 ).draw(s, 76, STAND_FLOOR)                                        # the phone held close, below the chart's edge
    hx, hy = her.anchors["right_hand"]
    phone = PROPS["phone"](s, hx + 2, hy - 18, scale=1.4, z=-0.5)                  # the hand grips its lower edge
    return s, [him, her], "Two people talking about a chart", {"chart": chart, "phone": phone}


def megaphone(pal: Palette):
    s = _frame(pal, "fp-call-", 11, cx=300)
    me = Person("stand", facing="right", height=STAND_TALL, skin=4, hair="short", build=1.3, view="three_quarter",
                colours={"top": pal.clothes[3]},
                joints={"spine": -8, "r_shoulder": 20, "r_elbow": 150}).draw(s, 190, STAND_FLOOR)
    hx, hy = me.anchors["right_hand"]                                              # below and in front of his chin
    k = 1.6
    props = {"megaphone": PROPS["megaphone"](s, hx, hy - 10 * k, scale=k, facing="right", z=1),  # hand on the handle
             "bubble": PROPS["bubble"](s, 430, 90, scale=1.3),
             "bubble2": PROPS["bubble"](s, 510, 225, scale=1.0),
             "dots": PROPS["dots"](s, 585, 40)}
    return s, [me], "A person calling for volunteers", props


def reader(pal: Palette):
    s = _frame(pal, "fp-read-", 2)
    me = Person("sit", facing="right", height=SIT_TALL, skin=2, hair="long", view="three_quarter", legs="crossed",
                colours={"top": pal.clothes[2]},
                joints={"spine": -12, "neck": 24, "r_shoulder": 58, "r_elbow": 70, "l_shoulder": 52,
                        "l_elbow": 64}).draw(s, 250, SIT_FLOOR)
    PROPS["chair"](s, me.anchors["seat"][0], SIT_FLOOR, seat_y=me.anchors["seat"][1], facing="right", z=-1)
    (rx, ry), (lx, ly) = me.anchors["right_hand"], me.anchors["left_hand"]
    k = .8                                                                        # a paper held in both hands
    props = {"card": PROPS["card"](s, (rx + lx) / 2 - 85 * k, min(ry, ly) - 62 * k, scale=k, lines=3, tick=True, z=-0.5),
             "plant": PROPS["plant"](s, 575, H + 10, scale=1.4, kind=1, z=-1),
             "cloud": PROPS["cloud"](s, 500, 70)}
    return s, [me], "A volunteer checking a document", props


SCENES = {"at-laptop": at_laptop, "chart-talk": chart_talk, "megaphone": megaphone, "reader": reader}


def build(out_dir: Path, accent: str = "#6c63ff") -> list[Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pal = Palette(accent)
    paths = []
    for name, fn in SCENES.items():
        scene, _, title, _ = fn(pal)
        paths.append(scene.save(out / f"{name}.svg", title))
    paths.append(pose_sheet(out / "pose-sheet.svg", accent))
    return paths


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--accent", default="#6c63ff")
    a = ap.parse_args()
    for p in build(Path(a.out), a.accent):
        print("wrote", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
