#!/usr/bin/env python3
"""Blind two rounds of stills for a critic, then check what the critic said.

  round.py prepare ROUND [--base ROUND] --blind EMPTY_DIR [--name N] [--again]
                         [--changed [--fill ROUND]]
  round.py gate ROUND [--name N]
  round.py final FRESH ROUND [ROUND ...]
  round.py --self-test

prepare writes ROUND/key[-N].json, with a fingerprint of every picture shown.
--changed shows only the pictures that differ from the base; shots missing from
ROUND are first copied from --fill (the base if not given).
--name reference compares with a reference: other sizes and shot names are fine.

gate reads the key with ROUND/scores[-N]-1.json (and -2). It exits 0 on PASS,
BASELINE or REFERENCE, 1 when a category dropped or a shot got worse, 2 on bad
input. A worse shot passes only with a reason in ROUND/accepted[-N].json, as
{"<shot>": "<reason>"}.

final checks FRESH, pictures of the finished work, against the listed rounds and
their bases. It exits 1 and names each picture no critic saw in a passing round.
"""
import argparse, hashlib, json, operator, random, shutil, struct, subprocess, sys, tempfile, zlib
from pathlib import Path

EXT = {".png", ".jpg", ".jpeg"}


REFERENCE = "reference"


class Bad(Exception):
    pass


def size(path):
    b = path.read_bytes()
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", b[16:24])
    if b[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(b):
            if b[i] != 0xFF:
                i += 1
                continue
            m = b[i + 1]
            if m == 0xFF:
                i += 1
            elif 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", b[i + 5:i + 9])
                return w, h
            elif m == 1 or 0xD0 <= m <= 0xD8:
                i += 2
            else:
                i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    raise Bad(f"{path}: not a readable PNG or JPEG")


def load(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        raise Bad(f"missing {path}")
    except ValueError as e:
        raise Bad(f"{path}: not valid JSON ({e})")


def stills(folder):
    spec = load(folder / "shots.json")
    want = [s["name"] for s in spec["shots"]]
    if len(set(want)) != len(want):
        raise Bad(f"{folder}/shots.json repeats a shot name")
    have = {}
    for p in folder.iterdir():
        if p.suffix.lower() in EXT:
            if p.stem in have:
                raise Bad(f"{folder}: two images for shot {p.stem}")
            have[p.stem] = p
    if set(want) != set(have):
        raise Bad(f"{folder}: missing {sorted(set(want) - set(have))}, not in shots.json {sorted(set(have) - set(want))}")
    return spec, have


def prints(files):
    return {n: hashlib.sha256(p.read_bytes()).hexdigest() for n, p in files.items()}


def pixels(path):
    if not shutil.which("ffmpeg"):
        return None
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    return r.stdout if r.returncode == 0 and r.stdout else None


def alike(p, q):
    """The same picture. A browser redraws a blur with a few values off by up to 8; a real change is larger or wider.
    Without ffmpeg only identical files count."""
    if p.read_bytes() == q.read_bytes():
        return True
    if size(p) != size(q):
        return False
    a, b = pixels(p), pixels(q)
    if not a or not b or len(a) != len(b):
        return False
    off = [d for d in map(abs, map(operator.sub, a, b)) if d]
    return not off or (max(off) <= 16 and len(off) <= len(a) / 1000)


def tag(name):
    return f"-{name}" if name else ""


def carry(new, source):
    """Copy into the round each shot it lacks, and its shots.json, from an earlier round."""
    spec, files = stills(source)
    if not (new / "shots.json").exists():
        shutil.copyfile(source / "shots.json", new / "shots.json")
    have = {p.stem for p in new.iterdir() if p.suffix.lower() in EXT}
    if not have:
        raise Bad(f"{new} holds no new picture")
    taken = [n for n in files if n not in have]
    for n in taken:
        shutil.copyfile(files[n], new / files[n].name)
    if taken:
        print(f"{len(taken)} carried from {source}: " + ", ".join(taken))


def prepare(new, base, blind, name="", again=False, rng=random, changed=False, fill=None):
    ref = name == REFERENCE
    key_file = new / f"key{tag(name)}.json"
    if blind.exists() and any(blind.iterdir()):
        raise Bad(f"{blind} is not empty")
    if blind.resolve() == new.resolve() or new.resolve().parent in blind.resolve().parents:
        raise Bad("put the blind folder outside the rounds folder, or the critic can find the key")
    keys = load(key_file)["critics"] if key_file.exists() else []
    if keys and not again:
        raise Bad(f"{key_file} exists; use --again for a second critic")
    if again and len(keys) != 1:
        raise Bad("--again needs exactly one earlier critic")
    if again and keys[0]["base"] != (str(base.resolve()) if base else None):
        raise Bad("--again must use the same --base as the first critic")
    if (changed or ref) and not base:
        raise Bad("--changed and --name reference need --base")
    if fill and not changed:
        raise Bad("--fill goes with --changed")
    if changed and ref:
        raise Bad("score every shot beside the reference, not only the changed ones")
    if changed:
        carry(new, fill or base)
    spec, shots = stills(new)
    sets, same = [("new", shots)], []
    if base:
        old_spec, old = stills(base)
        if ref and old_spec["categories"] != spec["categories"]:
            raise Bad("the reference needs the same categories")
        if not ref and old_spec != spec:
            raise Bad("shots.json differs between the rounds; re-capture the base with the new list")
        for n in () if ref else shots:
            a, b = size(shots[n]), size(old[n])
            if a != b:
                raise Bad(f"{n}: {b[0]}x{b[1]} in the base, {a[0]}x{a[1]} now; sizes reveal which is which")
            if shots[n].suffix.lower() != old[n].suffix.lower():
                raise Bad(f"{n}: file types differ; types reveal which is which")
        if changed:
            same = sorted(n for n in shots if alike(shots[n], old[n]))
            if len(same) == len(shots):
                raise Bad("no picture differs from the base, so there is nothing to grade")
            shots, old = ({n: p for n, p in d.items() if n not in same} for d in (shots, old))
            sets = [("new", shots)]
        sets.append(("base", old))
        if again:  # the second critic sees the opposite order
            sets.sort(key=lambda s: s[0] != keys[0]["B"])
        else:
            rng.shuffle(sets)
    else:
        for p in shots.values():
            size(p)
    blind.mkdir(parents=True, exist_ok=True)
    key = {"base": str(base.resolve()) if base else None, "pictures": prints(shots)}
    for letter, (which, files) in zip("AB", sets):
        key[letter] = which
        for n, p in files.items():  # new files, so dates give nothing away
            (blind / f"{letter}-{n}{p.suffix.lower()}").write_bytes(p.read_bytes())
    key_file.write_text(json.dumps({"critics": keys + [key]}, indent=2))
    print(f"{len(sets)} set(s) of {len(shots)} shots in {blind}")
    if same:
        print(f"{len(same)} unchanged, left out: " + ", ".join(same))
    print("Categories: " + ", ".join(spec["categories"]))


def worse_shots(f, key, scores):
    """Shots the critic found worse in the new set than in the base."""
    told = scores.get("worse")
    if not isinstance(told, dict) or set(told) != {"A", "B"} or not all(isinstance(v, dict) for v in told.values()):
        raise Bad(f'{f}: needs "worse": {{"A": {{"<shot>": "<what>"}}, "B": {{}}}}, empty where nothing is worse')
    for letter, shots in told.items():
        for n, what in shots.items():
            if n not in key["pictures"]:
                raise Bad(f"{f}: worse {letter} names {n!r}, which was not shown")
            if not isinstance(what, str) or not what.strip():
                raise Bad(f"{f}: worse {letter} {n} does not say what is worse")
    return told["A" if key["A"] == "new" else "B"]


def judge(new, name=""):
    """(verdict, means, dropped, worse, reasons) of a graded round; worse is {shot: [what each critic said]}."""
    cats = load(new / "shots.json")["categories"]
    keys = load(new / f"key{tag(name)}.json")["critics"]
    total = {"new": dict.fromkeys(cats, 0.0), "base": dict.fromkeys(cats, 0.0)}
    worse = {}
    for i, key in enumerate(keys, 1):
        if "pictures" not in key:
            raise Bad(f"{new}: its key is from an older round.py; run prepare again")
        f = new / f"scores{tag(name)}-{i}.json"
        scores = load(f)
        for letter in "AB":
            if letter not in key:
                continue
            got = scores.get(letter)
            if not isinstance(got, dict) or set(got) != set(cats):
                raise Bad(f"{f}: set {letter} must score exactly {cats}")
            for c, v in got.items():
                if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 10:
                    raise Bad(f"{f}: {letter} {c} is {v!r}, not 0-10")
                total[key[letter]][c] += v / len(keys)
        if key["base"] is not None and name != REFERENCE:
            for n, what in worse_shots(f, key, scores).items():
                worse.setdefault(n, []).append(what)
    reasons = {}
    if keys[0]["base"] is None:
        return "BASELINE", total, [], {}, {}
    if name == REFERENCE:
        return "REFERENCE", total, [], {}, {}
    f = new / f"accepted{tag(name)}.json"
    if f.exists():
        reasons = load(f)
        if not isinstance(reasons, dict):
            raise Bad(f'{f}: write {{"<shot>": "<reason>"}}')
        for n, why in reasons.items():
            if n not in worse:
                raise Bad(f"{f}: no critic called {n!r} worse; remove it")
            if not isinstance(why, str) or not why.strip():
                raise Bad(f"{f}: {n} needs a reason")
    dropped = [c for c in cats if total["new"][c] < total["base"][c] - 1e-9]
    return "FAIL" if dropped or set(worse) - set(reasons) else "PASS", total, dropped, worse, reasons


def gate(new, name=""):
    verdict, total, dropped, worse, reasons = judge(new, name)
    cats = list(total["new"])
    w = max(map(len, cats + ["category"]))
    if verdict == "BASELINE":
        for c in cats:
            print(f"{c:<{w}}  {total['new'][c]:4.2g}")
        print("BASELINE: first round, nothing to compare with yet")
        return 0
    before, after = ("reference", "ours") if verdict == "REFERENCE" else ("before", "after")
    print(f"{'category':<{w}}  {before:>9}  {after:>5}  change")
    for c in cats:
        a, b = total["base"][c], total["new"][c]
        print(f"{c:<{w}}  {a:9.2f}  {b:5.2f}  {b - a:+6.2f}")
    print(f"{len(load(new / f'key{tag(name)}.json')['critics'])} critic(s)")
    if verdict == "REFERENCE":
        print("REFERENCE: the gaps are the work list, widest first")
        return 0
    for n, what in worse.items():
        print(f"{'accepted' if n in reasons else 'WORSE'}  {n}: " + " / ".join(what) + (f"  [{reasons[n]}]" if n in reasons else ""))
    if verdict == "PASS":
        print("PASS: no category dropped, and no shot is worse without a reason")
        return 0
    print("DROPPED: " + ", ".join(dropped) if dropped else "FAIL: fix each WORSE shot, or give its reason in " + f"accepted{tag(name)}.json")
    return 1


def names_in(folder):
    return sorted(p.name[4:-5] for p in folder.glob("key-*.json")) + ([""] if (folder / "key.json").exists() else [])


def final(fresh, rounds):
    """Name each picture of the finished work that no critic saw in a passing round."""
    files = {p.stem: p for p in sorted(fresh.iterdir()) if p.suffix.lower() in EXT}
    if not files:
        raise Bad(f"{fresh} holds no pictures")
    seen, beside, todo, done, failed = {}, {}, [r.resolve() for r in rounds], set(), []
    while todo:
        r = todo.pop()
        if r in done:
            continue
        done.add(r)
        for name in names_in(r):
            keys = load(r / f"key{tag(name)}.json")["critics"]
            if name != REFERENCE and keys[0]["base"]:
                todo.append(Path(keys[0]["base"]))
            try:
                verdict = judge(r, name)[0]
            except Bad as e:
                failed.append(str(e))
                continue
            if verdict == "FAIL":
                failed.append(f"{r.name}{tag(name)} did not pass, so its pictures do not count")
                continue
            kept = {p.stem: p for p in r.iterdir() if p.suffix.lower() in EXT}
            for n, h in keys[0]["pictures"].items():
                (beside if verdict == "REFERENCE" else seen).setdefault(n, {})[h] = kept.get(n)
    now = prints(files)

    def known(n, graded):
        if now[n] in graded.get(n, {}):
            return True
        return any(p and prints({n: p})[n] == h and alike(files[n], p) for h, p in graded.get(n, {}).items())

    ungraded = [n for n in now if not known(n, seen)]
    unmatched = [n for n in now if not known(n, beside)] if beside else []
    for line in failed:
        print("note: " + line)
    if ungraded:
        print("UNGRADED: " + ", ".join(ungraded))
    if unmatched:
        print("NOT SCORED BESIDE THE REFERENCE: " + ", ".join(unmatched))
    if ungraded or unmatched:
        return 1
    print(f"FINAL: a critic has seen all {len(now)} pictures as they are now" + (", and beside the reference" if beside else ""))
    return 0


def self_test():
    def png(w, h, extra=b""):
        return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", w, h) + extra

    def bad(text, f, *a, **k):
        try:
            f(*a, **k)
        except Bad as e:
            assert text in str(e), e
        else:
            raise AssertionError(f"accepted: {text}")

    with tempfile.TemporaryDirectory() as t:
        t = Path(t).resolve()
        spec = {"categories": ["light", "overall"], "shots": [{"name": "hero"}, {"name": "shore"}]}

        def make(n, extra, w=100, s=spec):
            d = t / "critique" / n
            d.mkdir(parents=True)
            (d / "shots.json").write_text(json.dumps(s))
            for shot in ("hero", "shore"):
                (d / f"{shot}.png").write_bytes(png(w, 50, extra))
            return d

        def score(d, stem, new, base, worse=None):
            i = int(stem[-1]) - 1
            k = load(d / f"key{stem[6:-2]}.json")["critics"][i]
            val = {"new": new, "base": base}
            told = {x: (worse or {}) if k.get(x) == "new" else {} for x in "AB"}
            (d / f"{stem}.json").write_text(json.dumps({**{x: dict(zip(spec["categories"], val[k[x]])) for x in "AB" if x in k}, "worse": told}))

        one, two = make("round-01", b"old"), make("round-02", b"new")
        prepare(one, None, t / "b0")
        score(one, "scores-1", (3, 3), None)
        assert gate(one) == 0
        prepare(two, one, t / "b1")
        k = load(two / "key.json")["critics"][0]
        assert {k["A"], k["B"]} == {"new", "base"}
        for x in "AB":
            assert (t / "b1" / f"{x}-hero.png").read_bytes().endswith(b"new" if k[x] == "new" else b"old")
        score(two, "scores-1", (5, 4), (4, 4))
        assert gate(two) == 0, "equal is not a drop"
        score(two, "scores-1", (5, 3.5), (4, 4))
        assert gate(two) == 1
        bad("use --again", prepare, two, one, t / "b2")
        prepare(two, one, t / "b2", again=True)
        k2 = load(two / "key.json")["critics"][1]
        assert k2["A"] == k["B"], "second critic sees the opposite order"
        score(two, "scores-2", (5, 5), (4, 4))
        assert gate(two) == 0, "mean of 3.5 and 5 beats 4"
        bad("exactly one", prepare, two, one, t / "b3", again=True)
        prepare(two, one, t / "b4", name="final")
        score(two, "scores-final-1", (6, 6), (3, 3))
        assert gate(two, "final") == 0
        # a shot that got worse stops the round until it is accepted with a reason
        score(two, "scores-final-1", (6, 6), (3, 3), {"hero": "hand cut off"})
        assert gate(two, "final") == 1, "a worse shot must stop the round"
        ok = two / "accepted-final.json"
        ok.write_text('{"hero": " "}')
        bad("needs a reason", judge, two, "final")
        ok.write_text('{"shore": "why"}')
        bad("no critic called", judge, two, "final")
        ok.write_text('{"hero": "the user asked for this crop"}')
        assert gate(two, "final") == 0
        ok.unlink()
        k = load(two / "key-final.json")["critics"][0]
        far = dict(load(two / "scores-final-1.json"))
        far["worse"] = {x: {"hero": "flat"} if k[x] == "base" else {} for x in "AB"}
        (two / "scores-final-1.json").write_text(json.dumps(far))
        assert gate(two, "final") == 0, "worse in the old set is not our fault"
        far["worse"] = {"A": {"heron": "x"}, "B": {}}
        (two / "scores-final-1.json").write_text(json.dumps(far))
        bad("not shown", judge, two, "final")
        del far["worse"]
        (two / "scores-final-1.json").write_text(json.dumps(far))
        bad('needs "worse"', judge, two, "final")
        score(two, "scores-final-1", (6, 6), (3, 3))

        # only the changed picture is shown, and the rest is carried forward
        def fresh(n, **shots):
            d = t / n
            d.mkdir()
            for shot, extra in shots.items():
                (d / f"{shot}.png").write_bytes(png(100, 50, extra))
            return d

        six = t / "critique" / "round-06"
        six.mkdir()
        bad("no new picture", prepare, six, two, t / "c0", changed=True)
        (six / "hero.png").write_bytes(png(100, 50, b"newer"))
        prepare(six, two, t / "c1", changed=True)
        assert sorted(p.name for p in (t / "c1").iterdir()) == ["A-hero.png", "B-hero.png"]
        assert (six / "shore.png").read_bytes().endswith(b"new")
        assert list(load(six / "key.json")["critics"][0]["pictures"]) == ["hero"]
        score(six, "scores-1", (6, 6), (5, 5))
        assert gate(six) == 0
        same = t / "critique" / "round-07"
        shutil.copytree(two, same, ignore=shutil.ignore_patterns("key*", "scores*"))
        bad("nothing to grade", prepare, same, two, t / "c2", changed=True)
        bad("goes with --changed", prepare, same, two, t / "c2", fill=two)

        # the finished work must be what was graded, following the bases back
        done = fresh("done", hero=b"newer", shore=b"new")
        assert final(done, [six]) == 0
        assert final(fresh("late", hero=b"newer", shore=b"edited"), [six]) == 1
        score(six, "scores-1", (6, 6), (5, 5), {"hero": "cropped"})
        assert final(done, [six]) == 1, "a round that failed proves nothing"
        score(six, "scores-1", (6, 6), (5, 5))

        # a reference may have other shots and sizes, never blocks, and must cover the finished work
        ref = t / "critique" / "reference"
        ref.mkdir()
        (ref / "shots.json").write_text(json.dumps({"categories": spec["categories"], "shots": [{"name": "theirs"}]}))
        (ref / "theirs.png").write_bytes(png(70, 90))
        prepare(two, ref, t / "r1", name="reference")
        score(two, "scores-reference-1", (4, 4), (8, 8))
        assert gate(two, "reference") == 0
        assert final(done, [six]) == 1, "the reference never saw the newer hero"
        prepare(six, ref, t / "r2", name="reference")
        score(six, "scores-reference-1", (4, 4), (8, 8))
        assert final(done, [six]) == 0

        # redrawing noise is the same picture; a small patch or a faint overall change is not
        if shutil.which("ffmpeg"):
            def grey(n, change):
                v = bytearray([100] * 30000)
                change(v)
                rows = b"".join(b"\0" + bytes(v[i:i + 300]) for i in range(0, 30000, 300))
                out = b"\x89PNG\r\n\x1a\n"
                for kind, data in ((b"IHDR", struct.pack(">IIBBBBB", 100, 100, 8, 2, 0, 0, 0)), (b"IDAT", zlib.compress(rows)), (b"IEND", b"")):
                    out += struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
                (t / n).write_bytes(out)
                return t / n

            def paint(count, to):
                return lambda v: v.__setitem__(slice(count), bytes([to] * count))

            plain = grey("plain.png", paint(0, 0))
            assert alike(plain, grey("noise.png", paint(20, 108)))
            assert not alike(plain, grey("patch.png", paint(12, 180)))
            assert not alike(plain, grey("faint.png", paint(30000, 104)))
        else:
            print("ffmpeg is missing, so the noise test was skipped")

        (two / "scores-final-1.json").write_text('{"A": {"light": 5}, "B": {}}')
        try:
            gate(two, "final")
            raise AssertionError("accepted missing category")
        except Bad:
            pass
        bad("sizes reveal", prepare, make("round-03", b"", 60), one, t / "b5")
        bad("shots.json differs", prepare, make("round-04", b"", s={**spec, "goal": "x"}), one, t / "b6")
        bad("outside the rounds", prepare, make("round-05", b""), one, t / "critique" / "blind")
        bad("not empty", prepare, t / "critique" / "round-05", one, t / "b1")
        (t / "critique" / "round-05" / "shore.png").unlink()
        bad("missing ['shore']", prepare, t / "critique" / "round-05", one, t / "b7")
    print("self-test passed")


def main():
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("round", type=Path)
    p.add_argument("--base", type=Path)
    p.add_argument("--blind", type=Path, required=True)
    p.add_argument("--name", default="")
    p.add_argument("--again", action="store_true")
    p.add_argument("--changed", action="store_true")
    p.add_argument("--fill", type=Path)
    f = sub.add_parser("final")
    f.add_argument("fresh", type=Path)
    f.add_argument("rounds", type=Path, nargs="+")
    g = sub.add_parser("gate")
    g.add_argument("round", type=Path)
    g.add_argument("--name", default="")
    a = ap.parse_args()
    try:
        if a.cmd == "gate":
            return gate(a.round, a.name)
        if a.cmd == "final":
            return final(a.fresh, a.rounds)
        return prepare(a.round, a.base, a.blind, a.name, a.again, changed=a.changed, fill=a.fill)
    except Bad as e:
        print(f"round.py: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
