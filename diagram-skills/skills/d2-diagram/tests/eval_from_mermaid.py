#!/usr/bin/env python3
"""Prove from_mermaid.py writes a .d2 that compiles, draws every message, and says what it lost.

Until 2026-12-23 nothing tested that script, and it had a silent fault: it had no rule for
`alt`, so it dropped both branch names, reported "0 lost", and left a stray `}` that did not
compile. Every case here is converted, compiled with no d2 warning allowed (so the old
`shape: sequence_diagram` cannot come back), and its inventory read from the SVG:

    alt            one branched frame, both branch names drawn, messages in their branch
    nested         an alt inside an alt, an opt inside a branch, a bare `else`
    three-alts     three frames in a row: refused before, converted now
    frames         rect, opt, loop, par, box: `end` closes only what was opened
    same-words     two `opt retry` groups stay two groups
    numbers        `autonumber` leaves the numbering to d2; without it no number is drawn
    notes          the note's text is drawn (without `shape: page` d2 drops it silently)
    reserved       actors named layout, font and link still compile
    unknown        a line the script cannot convert is listed as lost, not dropped
    flowchart      refused, exit 1, nothing written (it used to write an empty diagram, "0 lost")

Two negative controls, on the `same-words` result: with a stray `}` it must fail to compile,
and with `shape: edge-group` taken off one group that group must be seen as an actor. If either
stops being caught, these checks have stopped checking.

Usage:
    python tests/eval_from_mermaid.py [--verbose]

Exit 0 only when every case and both controls behave as described.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import render  # noqa: E402
from quality import svg_labels  # noqa: E402

HEAD = "sequenceDiagram\n  participant A as App\n  participant B as Bank\n"

# name: (mermaid, messages, groups and branches, labels that must be drawn, labels that must
# not, words the WHAT WAS LOST header must hold -- None means nothing may be lost)
CASES = {
    "alt": (HEAD + "  A->>B: pay\n  alt accepted\n    B-->>A: receipt\n  else declined\n    B-->>A: reason\n  end\n"
            "  A->>B: close\n", 4, 3, ["[accepted]", "[declined]", "reason", "close"], ["1"], None),
    "nested": (HEAD + "  alt saved card\n    A->>B: charge\n    alt approved\n      B-->>A: code\n    else\n"
               "      B-->>A: refused\n    end\n    opt receipt\n      B-->>A: email\n    end\n  else new card\n"
               "    A->>B: details\n  end\n", 5, 7, ["[saved card]", "[approved]", "[else]", "[new card]",
                                                     "Optional - receipt"], [], None),
    "three-alts": (HEAD + "".join(f"  alt yes {n}\n    A->>B: y{n}\n  else no {n}\n    A->>B: n{n}\n  end\n"
                                  for n in (1, 2, 3)), 6, 9, ["[yes 1]", "[no 3]"], [], None),
    "frames": (HEAD + "  box Purple Money\n  participant C as Cards\n  end\n  rect rgb(1, 2, 3)\n    Note over A, B: Phase one\n"
               "    A->>B: a\n  end\n  rect rgba(1, 2, 3, 0.5)\n    A->>C: b\n  end\n  opt maybe\n    A->>B: c\n  end\n"
               "  loop daily\n    A->>B: d\n  end\n  par left\n    A->>B: e\n  and right\n    A->>C: f\n  end\n  A->>B: g\n",
               7, 6, ["Cards", "Phase one", "Phase 2", "Optional - maybe", "Loop - daily", "Parallel - left",
                      "Parallel - right"], [], ["box", "parallel semantics"]),
    "same-words": (HEAD + "  opt retry\n    A->>B: one\n  end\n  A->>B: two\n  opt retry\n    A->>B: three\n  end\n",
                   3, 2, ["one", "two", "three"], [], None),
    "numbers": (HEAD + "  autonumber\n  A->>B: pay\n  B-->>A: ok\n", 2, 0, ["1", "2", "pay"], ["1. pay"], None),
    "notes": (HEAD + "  A->>B: pay\n  Note over B: checks the card\n  Note over A, B: both see this\n  Note right of A: waits\n",
              1, 0, ["checks the card", "both see this", "waits"], [], ["spans two actors"]),
    "reserved": ("sequenceDiagram\n  participant layout\n  participant font as Font server\n  layout->>font: get\n"
                 "  font-->>link: found\n", 2, 0, ["layout", "Font server", "link"], [], None),
    "unknown": (HEAD + "  A->>B: pay\n  critical the charge\n    A->>B: charge\n  option timeout\n    A->>B: retry\n  end\n"
                "  A-)B: fire and forget\n", 3, 1, ["Critical - the charge"], [],
                ["option timeout", "fire and forget"]),
}


def convert(name: str, mermaid: str, out: Path) -> tuple[Path, str]:
    src = out / f"{name}.mmd"
    src.write_text(mermaid, encoding="utf-8")
    dest = out / f"{name}.d2"
    p = subprocess.run([sys.executable, str(SCRIPTS / "from_mermaid.py"), str(src), "-o", str(dest)],
                       capture_output=True, text=True)
    return dest, "" if p.returncode == 0 else f"exit {p.returncode}: {(p.stdout + p.stderr).strip()[-160:]}"


def drawn(src: Path):
    """(problem, actors, groups, messages, labels) of one .d2, read from its SVG."""
    svg = src.with_suffix(".svg")
    p = subprocess.run([render.find_d2(), str(src), str(svg)], capture_output=True, text=True)
    if p.returncode or "warn" in p.stderr:
        return next(l for l in p.stderr.splitlines() if "err" in l or "warn" in l)[-160:], [], [], [], []
    shapes, conns = render.svg_inventory(svg)
    actors = sorted({m.group(1) for c in conns if (m := re.search(r"\(([^()]+) -- \)\[\d+\]$", c))})
    messages = [c for c in conns if re.search(r" (?:->|<-|<->) ", c)]
    groups = sorted({s for s in shapes if re.search(r"(?:^|\.)(?:group|branch)_\d+$", s)})
    return "", actors, groups, messages, svg_labels(svg)


def check(name: str, out: Path) -> tuple[list[str], str]:
    mermaid, n_messages, n_groups, wanted, unwanted, lost_words = CASES[name]
    src, problem = convert(name, mermaid, out)
    if problem:
        return [problem], ""
    text = src.read_text(encoding="utf-8")
    problem, actors, groups, messages, labels = drawn(src)
    if problem:
        return [problem], text
    bad = []
    if len(messages) != n_messages:
        bad.append(f"{len(messages)} messages, wanted {n_messages}")
    if len(groups) != n_groups:
        bad.append(f"{len(groups)} groups and branches, wanted {n_groups}")
    if any(re.search(r"(?:group|branch)_", a) for a in actors):
        bad.append(f"a group became an actor: {actors}")
    bad += [f"{w!r} is not drawn" for w in wanted if w not in labels]
    bad += [f"{w!r} is drawn" for w in unwanted if w in labels]
    lost = text.split("WHAT WAS LOST", 1)[1].split("seq:", 1)[0] if "WHAT WAS LOST" in text else ""
    if lost_words is None and lost:
        bad.append(f"reports a loss: {lost.strip()[:120]}")
    bad += [f"{w!r} is not reported as lost" for w in lost_words or [] if w not in lost]
    return bad, text


def main() -> int:
    verbose = "--verbose" in sys.argv
    failed = 0
    with tempfile.TemporaryDirectory(prefix="d2mermaid-") as tmp:
        out = Path(tmp)
        for name in CASES:
            problems, text = check(name, out)
            failed += bool(problems)
            print("%-5s %-12s %s" % ("WRONG" if problems else "OK", name, "; ".join(problems)))
            if text and (problems or verbose):
                print("        " + text.replace("\n", "\n        "))

        flow = out / "flowchart.mmd"
        flow.write_text("flowchart TD\n  A[Start] --> B{Ok?}\n", encoding="utf-8")
        p = subprocess.run([sys.executable, str(SCRIPTS / "from_mermaid.py"), str(flow)], capture_output=True, text=True)
        ok = p.returncode == 1 and "REFUSED" in p.stdout and not flow.with_suffix(".d2").exists()
        failed += not ok
        print("%-5s %-12s %s" % ("OK" if ok else "WRONG", "flowchart", "" if ok else f"exit {p.returncode}: {p.stdout}"))

        good = (out / "same-words.d2").read_text(encoding="utf-8")
        for name, text, caught in (
                ("stray-brace", good.rstrip("\n") + "\n}\n", lambda r: bool(r[0])),
                ("no-edge-group", good.replace("    shape: edge-group\n", "", 1),
                 lambda r: any("group_1" in a for a in r[1]))):
            planted = out / f"{name}.d2"
            planted.write_text(text, encoding="utf-8")
            ok = text != good and caught(drawn(planted))
            failed += not ok
            print("%-5s control: %s" % ("OK" if ok else "WRONG", name))
    print()
    if failed:
        print("%d case(s) behaved unexpectedly -- the conversion cannot be trusted" % failed)
        return 1
    print("every mermaid case compiled, drew its messages and reported its losses, and both controls were caught")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
