#!/usr/bin/env python3
"""flat_people.py - Lane D toolkit: flat people and props for scenes in the unDraw register.

Import it to build a scene (see references/flat-people.md), or run it:

    python flat_people.py --pose-sheet out.svg [--accent "#177b49"]   every pose, both facings, varied people
    python flat_people.py --demo DIR [--accent "#177b49"]             the four worked scenes and the pose sheet

A pose is a set of joint angles, so a new pose is `Person(joints={...})`, never hand-typed path data.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _fp_core import Palette, Placed, Scene, bent_limb, blob_path, flat_shade, frame_rect, hsv, limb_curve, place_traced, tapered  # noqa: E402
from _fp_person import BOTTOMS, HAIR, HEADWEAR, JOINT_LIMITS, JOINTS, LEGS, POSES, TOPS, VIEWS, Person  # noqa: E402
from _fp_props import EXTRA_PROPS, PROPS, vec_numeral  # noqa: E402

__all__ = ["Palette", "Placed", "Scene", "bent_limb", "blob_path", "flat_shade", "frame_rect", "hsv", "limb_curve",
           "place_traced", "tapered", "Person", "POSES", "HAIR", "HEADWEAR", "TOPS", "BOTTOMS", "VIEWS", "LEGS",
           "JOINTS", "JOINT_LIMITS", "PROPS", "EXTRA_PROPS", "vec_numeral", "pose_sheet"]


def pose_sheet(out: Path, accent: str = "#6c63ff") -> Path:
    """Every pose in both facings, cycling skin tones, hair, the hijab, tops, bottoms and clothing colours."""
    pal = Palette(accent)
    cell_w, cell_h, h = 230, 430, 300
    cols = len(POSES)
    s = Scene(cols * cell_w, 2 * cell_h, pal)
    i = 0
    for row, facing in enumerate(("right", "left")):
        ground = (row + 1) * cell_h - 40
        s.add(f'<path id="{s.uid("blob")}" d="{blob_path(cols * cell_w / 2, ground - 150, cols * cell_w * .47, 170, seed=row + 3)}" '
              f'fill="{pal.family["pale"]}"/>', z=-2)
        s.add(f'<rect id="{s.uid("ground")}" x="20" y="{ground}" width="{cols * cell_w - 40}" height="3" '
              f'fill="{pal.greys[2]}"/>', z=-1)
        for col, pose in enumerate(POSES):
            top_colour = pal.family["accent"] if i % 3 == 0 else pal.clothes[i % len(pal.clothes)]
            p = Person(pose=pose, facing=facing, height=h, skin=i % len(pal.skins), hair=HAIR[i % len(HAIR)],
                       headwear="hijab" if i % 6 == 3 else None, top=TOPS[i % 2],
                       bottoms="skirt" if i % 4 == 1 else "trousers",
                       colours={"top": top_colour, "hair": pal.hair[i % len(pal.hair)]})
            p.draw(s, col * cell_w + cell_w / 2, ground)
            i += 1
    return s.save(out, "Lane D pose sheet", "Every pose in both facings")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pose-sheet", metavar="OUT.svg")
    ap.add_argument("--demo", metavar="DIR")
    ap.add_argument("--accent", default="#6c63ff")
    a = ap.parse_args(argv)
    if not (a.pose_sheet or a.demo):
        ap.print_help()
        return 2
    if a.pose_sheet:
        print("wrote", pose_sheet(Path(a.pose_sheet), a.accent))
    if a.demo:
        import importlib.util
        ex = Path(__file__).resolve().parent.parent / "examples" / "flat_people_demo.py"
        spec = importlib.util.spec_from_file_location("flat_people_demo", ex)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for p in mod.build(Path(a.demo), a.accent):
            print("wrote", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
