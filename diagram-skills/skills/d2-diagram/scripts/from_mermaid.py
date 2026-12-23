#!/usr/bin/env python3
"""Convert a mermaid sequenceDiagram to D2, and say honestly what was lost.

This does the MECHANICAL part of the conversion. It does not do the judgement part, and
it does not pretend to: every output carries a header listing what could not survive, so
the next person reading the D2 instead of the mermaid knows what changed.

The output uses `layout: sequence` (d2 v0.12.0 and later). `alt`/`else` becomes one group with
`branched: true`, which d2 draws like mermaid: one frame, a dashed line between the branches.
Never stack the branches as separate groups: that reads as "these happen in sequence", a
meaning change, not a cosmetic one. (The old `shape: sequence_diagram` could do no better, so
this script used to refuse a file with three or more alt/else lines.)

What is mapped:
    participant X as A<br/>B   ->  X: "A\nB"
    rect ... end               ->  a group, titled from the `Note over A, B:` inside it
    alt / else                 ->  a branched group, one branch per case
    par / and / opt / loop     ->  a group labelled with the construct
    A->>B: msg                 ->  A -> B: "msg"
    A-->>B: msg                ->  A -> B: "msg" with stroke-dash (a return)
    Note over A: t             ->  A.note_1: "t" {shape: page}
    Note over A, B: t          ->  attached to the FIRST actor (D2 notes span one actor)
    Note right/left of A: t    ->  A.note_1: "t" {shape: page}
    autonumber                 ->  D2's own numbers; without it they are turned off
    box ... end                ->  dropped, its actors stay
    %%{init: ...}%%            ->  dropped (actor-margin tuning, no equivalent)
    ->>+ / -->>-               ->  activation markers stripped

A line the script does not know is listed under WHAT WAS LOST. It is never dropped silently:
`alt` was, until 2026-12-23, and its `end` left a stray `}` that did not compile.

Usage:
    python from_mermaid.py in.mmd -o out.d2
    python from_mermaid.py in.mmd -o out.d2 --title "Overrides the mermaid title"
    python from_mermaid.py *.mmd --out-dir converted/

Exit 0 when every file was converted, 1 when one was refused: it holds no `sequenceDiagram`.
Other mermaid diagrams are converted by hand, with the table in references/from-mermaid.md.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

RESERVED = {
    "shape", "label", "icon", "style", "class", "classes", "vars", "direction", "near",
    "width", "height", "constraint", "tooltip", "link", "source-arrowhead",
    "target-arrowhead", "layers", "scenarios", "steps", "suspend", "unsuspend", "top",
    "left", "grid-rows", "grid-columns", "grid-gap", "vertical-gap", "horizontal-gap",
    "multiple", "3d", "shadow", "opacity", "fill", "stroke",
    "layout", "annotation", "font", "grid-map",         # reserved since d2 v0.12.0
}


def d2_label(text: str) -> str:
    """Turn mermaid label text into a safe, quoted D2 label."""
    t = re.sub(r"<br\s*/?>", r"\\n", text)
    t = re.sub(r"<[^>]+>", "", t)                      # strip any other html
    t = (t.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
         .replace("&quot;", "'").replace("&#39;", "'"))
    t = t.replace('"', "'").strip()
    return '"%s"' % t


def safe_key(k: str, used: set) -> str:
    """A key that cannot collide with a reserved keyword.

    Reserved words as node names fail with errors that name the keyword rather than the
    real problem -- `near`, `layers` and `multiple` all do this. Keys are identifiers and
    labels are what people read, so renaming a key costs nothing visible.
    """
    base = re.sub(r"[^A-Za-z0-9_]", "_", k) or "n"
    if base.lower() in RESERVED:
        base = base + "_"
    out, i = base, 2
    while out in used:
        out = "%s%d" % (base, i)
        i += 1
    used.add(out)
    return out


def convert(text: str, title_override: str = ""):
    lines = text.splitlines()
    lost, improved = [], []

    actors = {}          # mermaid id -> (d2 key, label)
    used_keys = set()
    title = title_override
    autonum = False
    body = []            # (indent, text)
    depth = 0
    frames = []          # what each open mermaid frame was, so `end` closes only what was opened
    group_seq = 0
    branch_seq = 0
    note_seq = 0
    pending_group_title = None

    def emit(s):
        body.append(("  " * depth, s))

    def open_block(key, label):
        """`key: "label" {`. The key is short and the words go in the label: two groups with
        the same words as their KEY were one group to d2."""
        nonlocal depth
        emit("%s: %s {" % (safe_key(key, used_keys), label))
        depth += 1

    def close_block():
        nonlocal depth
        depth -= 1
        emit("}")

    def close_frame():
        nonlocal pending_group_title
        kind = frames.pop()
        if kind == "alt":
            close_block()                    # the last branch, then the frame
        if kind != "box":                    # a box opened nothing
            close_block()
        if kind == "rect":
            pending_group_title = None       # a later note must not name this group

    i = 0
    while i < len(lines):
        raw = lines[i]
        s = raw.strip()
        i += 1
        if not s:
            continue

        if s.startswith("%%{"):
            lost.append("`%%{init: ...}%%` config block (actor margins / widths) -- no D2 equivalent")
            continue
        if s.startswith("%%"):
            continue
        if s.startswith("sequenceDiagram"):
            continue
        if s.lower().startswith("autonumber"):
            autonum = True
            if len(s.split()) > 1:
                lost.append("the start and step of `%s` -- d2 numbers from 1" % s)
            continue
        m = re.match(r"title\s+(.+)", s)
        if m and not title:
            title = m.group(1).strip()
            continue

        # participants
        m = re.match(r"(?:participant|actor)\s+(\S+)(?:\s+as\s+(.+))?$", s)
        if m:
            mid, lab = m.group(1), (m.group(2) or m.group(1))
            actors[mid] = (safe_key(mid, used_keys), d2_label(lab))
            continue

        # frames
        m = re.match(r"(rect|box)\b", s)
        if m and not re.match(r"\S+?\s*(?:-->>|->>|-->|->|--x|-x)", s):
            frames.append(m.group(1))
            if m.group(1) == "box":
                lost.append("`%s` -- the box round its actors; the actors stay" % s)
                continue
            group_seq += 1
            pending_group_title = "__RECT_%d__" % group_seq
            open_block("group_%d" % group_seq, pending_group_title)
            emit("shape: edge-group")
            improved.append("a `rect rgb(...)` colour band became a TITLED group -- the phase gets a name "
                            "instead of a background colour you had to decode")
            continue
        m = re.match(r"(alt|else)(?:\s+(.*))?$", s)
        if m and (m.group(1) == "alt" or (frames and frames[-1] == "alt")):
            if m.group(1) == "alt":
                frames.append("alt")
                group_seq += 1
                open_block("group_%d" % group_seq, '"Alternatives"')
                emit("shape: edge-group {")
                emit("  branched: true")
                emit("}")
            else:
                close_block()
            branch_seq += 1
            open_block("branch_%d" % branch_seq, d2_label(m.group(2) or m.group(1)))
            continue
        m = re.match(r"(par|and|opt|loop|critical|break)(?:\s+(.*))?$", s)
        if m and (m.group(1) != "and" or (frames and frames[-1] == "par")):
            kind, lab = m.group(1), (m.group(2) or "").strip()
            if kind == "and":
                close_block()
            else:
                frames.append(kind)
            group_seq += 1
            nice = {"par": "Parallel", "and": "Parallel", "opt": "Optional",
                    "loop": "Loop", "critical": "Critical", "break": "Break"}[kind]
            open_block("group_%d" % group_seq, d2_label("%s - %s" % (nice, lab) if lab else nice))
            emit("shape: edge-group")
            if kind in ("par", "and"):
                lost.append("`par`/`and` -- D2 has no parallel semantics; the branches are sibling groups "
                            "titled \"Parallel\", which otherwise read as sequence")
            continue
        if s == "end" and frames:
            close_frame()
            continue

        # notes
        m = re.match(r"Note\s+(over|right of|left of)\s+([^:]+):\s*(.*)$", s, re.I)
        if m:
            who, txt = m.group(2).strip(), m.group(3).strip()
            first = who.split(",")[0].strip()
            spans = "," in who
            # The house style puts the phase heading as the first `Note over A, B:` inside
            # a rect. Promote that to the group's title instead of dropping it on an actor.
            if pending_group_title and spans:
                body[:] = [(ind, line.replace(pending_group_title, d2_label(txt))) for ind, line in body]
                pending_group_title = None
                continue
            if spans:
                lost.append("`Note over A, B` spans two actors in mermaid; a D2 note attaches to one, "
                            "so it is anchored to the first")
            key = actors.get(first, (safe_key(first, used_keys), d2_label(first)))
            if first not in actors:
                actors[first] = key
            note_seq += 1                    # without `shape: page` d2 draws an empty bar and no text
            emit("%s.note_%d: %s {shape: page}" % (key[0], note_seq, d2_label(txt)))
            continue

        # messages
        m = re.match(r"(\S+?)\s*(-->>|->>|-->|->|--x|-x)\s*([+-]?)\s*(\S+?)\s*:\s*(.*)$", s)
        if m:
            a, arrow, _act, b, txt = m.groups()
            a = a.rstrip("+-")
            b = b.lstrip("+-")
            for who in (a, b):
                if who not in actors:
                    actors[who] = (safe_key(who, used_keys), d2_label(who))
            dashed = arrow.startswith("--")
            line = "%s -> %s: %s" % (actors[a][0], actors[b][0], d2_label(txt))
            if dashed:
                line += " {style.stroke-dash: 3}"
            emit(line)
            continue

        if re.match(r"(?:activate|deactivate)\s+", s):
            continue

        lost.append("line %d was not converted: `%s`" % (i, s))

    while frames:                            # a frame mermaid left open
        close_frame()

    # Any rect that never got a Note-over title falls back to a numbered phase.
    body[:] = [(ind, re.sub(r"__RECT_(\d+)__", r'"Phase \1"', line)) for ind, line in body]

    if any(re.search(r"->>\s*[+-]|^\s*(?:de)?activate\s", l) for l in lines):
        lost.append("activation markers (`->>+`, `-->>-`, `activate`) -- spans exist in D2 but are not emitted here")

    # assemble
    out = []
    out.append("# Converted from mermaid by scripts/from_mermaid.py")
    out.append("#")
    if lost:
        out.append("# WHAT WAS LOST -- read this before trusting the D2 over the mermaid:")
        for l in dict.fromkeys(lost):
            out.append("#   * " + l)
    if improved:
        out.append("#")
        out.append("# WHAT IMPROVED:")
        for l in dict.fromkeys(improved):
            out.append("#   * " + l)
    out.append("")

    if title:
        out.append("title: %s {" % d2_label(title))
        out.append("  near: top-center")
        out.append("  shape: text")
        out.append("  style: {")
        out.append("    font-size: 24")
        out.append("    bold: true")
        out.append("  }")
        out.append("}")
        out.append("")

    # The wrapper carries an EMPTY label on purpose: without it, its key renders as a
    # stray heading under the title.
    out.append('seq: "" {')
    out.append("  layout: sequence" if autonum else "  layout: sequence {numbered: false}")
    out.append("")
    out.append("  # Actors declared first: this line-up is the order of the columns.")
    for mid, (key, lab) in actors.items():
        out.append("  %s: %s" % (key, lab))
    out.append("")
    for ind, line in body:
        out.append("  " + ind + line)
    out.append("}")
    return "\n".join(out) + "\n", lost, improved


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sources", nargs="+")
    ap.add_argument("-o", "--out")
    ap.add_argument("--out-dir")
    ap.add_argument("--title", default="")
    ap.add_argument("--force", action="store_true", help=argparse.SUPPRESS)  # no-op: nothing is refused now
    args = ap.parse_args()

    refused = 0
    for raw in args.sources:
        src = Path(raw)
        text = src.read_text(encoding="utf-8", errors="replace")
        if not re.search(r"^\s*sequenceDiagram\b", text, re.M):
            print("REFUSED  %-52s no sequenceDiagram in it; convert other diagrams by hand" % src.name[:52])
            refused += 1
            continue
        result, lost, improved = convert(text, args.title)
        if args.out:
            dest = Path(args.out)
        elif args.out_dir:
            dest = Path(args.out_dir) / (src.stem + ".d2")
        else:
            dest = src.with_suffix(".d2")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(result, encoding="utf-8")
        print("OK       %-52s -> %s  (%d lost, %d improved)"
              % (src.name[:52], dest.name, len(set(lost)), len(set(improved))))
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
