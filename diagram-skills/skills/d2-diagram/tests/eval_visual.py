#!/usr/bin/env python3
"""Prove the visual reviewer still sees -- and still stays quiet when nothing is wrong.

`visual_review.py` measures geometry in a real browser. Geometry checks rot silently:
a selector stops matching, a tolerance drifts, an upstream renderer changes, and the
reviewer keeps printing "no geometric defects found" forever. That is strictly worse
than having no reviewer, because it reads as a clean bill of health.

So this corpus is three fixtures with known verdicts, each verified BY EYE when it was
written:

    clipped-heading   must raise markdown-clipped   (heading visibly sliced in half)
    clipped-bare      must raise markdown-clipped   (the same, in a block without a shape)
    planted-clip      must raise markdown-clipped   (a sound block, cut short by this suite)
    icon-over-label   must raise icon-over-label    (icon visibly on top of the label)
    clean             must raise NOTHING            (guards against a trigger-happy probe)

The `clean` fixture is not padding. An earlier version of the probe treated stroke-only
connection paths as shape outlines and so reported every edge label as overflowing its
shape -- three false positives on a diagram with nothing wrong with it.

The two clipped ones rest on a d2 bug, so they go red when d2 fixes it. d2 v0.12.1 did that to an
earlier sample, and it looked like a broken reviewer. `planted-clip` needs no bug: d2 draws a sound
block, the reviewer must pass it, then the box is cut short in that same SVG (`plant` in
expect.json) and the reviewer must object. The markup is still d2's own, so a selector that stops
matching turns it red.

After the fixtures come two controls for runs that overlap. On 2027-01-01 two runs shared one
browser session, and one of them printed a clean report under its own diagram's name with the
other diagram's shapes. So two fixtures reviewed at once must each report what they report
alone, and a page that is not the one just opened must give no report at all.

Usage:
    python tests/eval_visual.py
    python tests/eval_visual.py --verbose

Exit 0 only when every fixture produced exactly its expected verdict.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
VISUAL = HERE / "visual"
WORK = HERE / "_out" / "_visual"


# A Markdown block as d2 0.9 and later draws it: a nested <svg overflow="hidden"> with the
# box size, then a background <rect> of the same size, then the text.
_MD_BOX = re.compile(
    r'(<svg [^>]*?height=")([\d.]+)("[^>]*?viewBox="0 0 [\d.]+ )([\d.]+)'
    r'("[^>]*?overflow="hidden"[^>]*><rect [^>]*?height=")([\d.]+)(")')


def plant(svg: Path, fault: dict) -> str:
    """Put `fault` into a rendered SVG. Returns what went wrong, or "" when it is in."""
    height = fault["markdown_box_height"]
    text = svg.read_text(encoding="utf-8")
    boxes = _MD_BOX.findall(text)
    if len(boxes) != 1:
        return "found %d Markdown boxes to shorten, expected 1 -- d2's markup changed" % len(boxes)
    if float(boxes[0][1]) <= height:
        return "the box is only %spx tall, so %spx cuts nothing" % (boxes[0][1], height)
    svg.write_text(_MD_BOX.sub(r"\g<1>%s\g<3>%s\g<5>%s\g<7>" % ((height,) * 3), text),
                   encoding="utf-8", newline="\n")
    return ""


def review(svg, *more):
    return subprocess.Popen([sys.executable, str(SKILL / "scripts" / "visual_review.py"), str(svg), "--json", *more],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def at_once(alone) -> list[str]:
    """Review two different fixtures at the same time; each must report what it reported alone."""
    a, b = "clean", "edge-crossing"
    if a not in alone or b not in alone:
        return ["the two fixtures have no report of their own to compare with"]
    if alone[a]["counts"] == alone[b]["counts"]:
        return ["the two fixtures draw the same counts, so a mix-up would not show"]
    bad = []
    runs = {n: review(WORK / (n + ".svg")) for n in (a, b)}
    for n, run in runs.items():
        out, err = run.communicate()
        try:
            got = json.loads(out)
        except ValueError:
            bad.append("%s gave no report: %s" % (n, err.strip()[-200:]))
            continue
        if (got["counts"], got["findings"]) != (alone[n]["counts"], alone[n]["findings"]):
            bad.append("%s reported %s, but alone it reports %s" % (n, got["counts"], alone[n]["counts"]))
    return bad


def wrong_page() -> list[str]:
    """Let the browser answer with another run's page; there must be no report and no screenshot."""
    import visual_review
    asked = []

    def pw(session, *args, **_):
        asked.append(args[0])
        page = json.dumps(json.dumps({"mark": "d2review-other", "counts": {}, "texts": [], "shapes": []}))
        return SimpleNamespace(stdout="### Result\n" + page + "\n", stderr="", returncode=0)

    real, argv = visual_review.pw, sys.argv
    visual_review.pw, sys.argv = pw, ["visual_review.py", str(WORK / "clean.svg"), "--json"]
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = visual_review.main()
    finally:
        visual_review.pw, sys.argv = real, argv
    if code != 2 or out.getvalue().strip() or "screenshot" in asked:
        return ["another run's page was reported as this diagram's (exit %s)" % code]
    return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    d2 = None
    sys.path.insert(0, str(SKILL / "scripts"))
    import render
    d2 = render.find_d2()

    expect = json.loads((VISUAL / "expect.json").read_text(encoding="utf-8"))
    WORK.mkdir(parents=True, exist_ok=True)

    ok = True
    alone = {}
    for name, spec in expect.items():
        src = VISUAL / (name + ".d2")
        if not src.is_file():
            print("FAIL  " + name + " -- fixture missing")
            ok = False
            continue

        # Render into the fixture directory: `icon: ./github-mark.svg` is resolved
        # relative to the .d2 file, and posix paths avoid d2's Windows import bug.
        out = WORK / (name + ".svg")
        rc = subprocess.run([d2, src.as_posix(), out.as_posix()],
                            capture_output=True, text=True)
        if rc.returncode != 0:
            print("FAIL  " + name + " -- fixture did not compile: "
                  + (rc.stdout + rc.stderr).strip().splitlines()[0])
            ok = False
            continue

        stdout, stderr = review(out).communicate()
        try:
            report = json.loads(stdout)
            if "plant" in spec:
                # Sound before the fault, or the finding below proves nothing about it.
                early = sorted({f["check"] for f in report["findings"]} & set(spec["must_raise"]))
                why = ("raised %s before the fault was planted" % early if early
                       else plant(out, spec["plant"]))
                if why:
                    print("FAIL  " + name + " -- " + why)
                    ok = False
                    continue
                stdout, stderr = review(out).communicate()
                report = json.loads(stdout)
            alone[name] = report
        except Exception:
            print("FAIL  " + name + " -- reviewer produced no report")
            if args.verbose:
                print("      " + (stdout or stderr)[:400])
            ok = False
            continue

        raised = sorted({f["check"] for f in report["findings"]})
        want = sorted(spec["must_raise"])
        missing = [c for c in want if c not in raised]
        # Only unexpected CRITICALs fail the clean fixture; a WARN is advisory.
        crit = sorted({f["check"] for f in report["findings"] if f["severity"] == "CRITICAL"})
        extra = [c for c in crit if c not in want]
        # A WARN named in must_not_raise counts too: the lifeline control needs it.
        extra += [c for c in spec.get("must_not_raise", []) if c in raised and c not in extra]

        if missing or extra:
            ok = False
            print("FAIL  " + name)
            if missing:
                print("      did NOT raise " + str(missing) + " -- the check has stopped firing")
            if extra:
                print("      unexpectedly raised " + str(extra) + " -- false positive")
        else:
            print("OK    " + name + "  raised=" + (str(raised) if raised else "nothing"))
        if args.verbose:
            for f in report["findings"]:
                print("        [" + f["severity"] + "] " + f["check"] + ": " + f["detail"][:100])

    for what, bad in (("two at once", at_once(alone)), ("another run's page", wrong_page())):
        ok = ok and not bad
        print(("FAIL  " if bad else "OK    ") + what + ("  each reads its own page" if not bad else ""))
        for line in bad:
            print("      " + line)

    print("")
    print("all visual controls behaved as expected" if ok
          else "a visual control misbehaved -- the reviewer is not trustworthy until fixed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
