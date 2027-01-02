#!/usr/bin/env python3
"""Render a film's shots, each in its own fresh process, and name every shot that did not finish.

  shots.py PLAN.json OUT [--jobs 3] [--only 04,12] [--redo 28] -- COMMAND ...
  shots.py --self-test

PLAN.json lists the shots and their frame numbers, both ends included: {"04": [318, 408], "05": [409, 467]}
COMMAND runs once per shot, with {shot}, {first}, {last} and {out} filled in. It must write OUT/<shot>/<frame>.jpg
(or .png) under each frame's own number, and should skip frames already there, so a stopped run carries on.
  shots.py plan.json build/raw -- /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P film.py -- '{shot}'
Quote the {words}: zsh can drop an unquoted one that stands before a >.
--redo deletes the named shots' frames first: use it for every shot whose code changed, or the old frames stay.
Shots that already have all their frames are not run. A shot counts as done only by its frames, never by its exit code:
Blender exits 0 after a Python error. Each shot's full output is in OUT/logs/<shot>.log.
Exit codes: 0 every shot asked for is complete, 1 some are not, 2 wrong use. Run Blender outside the Bash sandbox.
"""
import argparse
import concurrent.futures as cf
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FRAME = re.compile(r"(\d+)\.(jpg|jpeg|png)")


class Stop(Exception):
    pass


def read_plan(path):
    try:
        plan = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        raise Stop(f"cannot read the plan {path}: {e}")
    if not isinstance(plan, dict) or not plan:
        raise Stop("the plan must be a list of shots by name: {\"04\": [318, 408]}")
    for name, ends in plan.items():
        if not re.fullmatch(r"[\w-]+", name):
            raise Stop(f"a shot name may hold only letters, digits, _ and -: {name!r}")
        good = isinstance(ends, list) and len(ends) == 2 and all(type(x) is int for x in ends)
        if not good or ends[0] > ends[1]:
            raise Stop(f"shot {name}: give its first and last frame number, not {ends}")
    return plan


def frames_of(folder):
    """Frame number to file, for finished, non-empty frames."""
    found = {}
    if folder.is_dir():
        for f in folder.iterdir():
            m = FRAME.fullmatch(f.name)
            if m and f.stat().st_size:
                found[int(m[1])] = f
    return found


def missing(folder, ends):
    have = frames_of(folder)
    return [k for k in range(ends[0], ends[1] + 1) if k not in have]


def reason(log):
    """The most telling line of a shot's output."""
    lines = [l.strip() for l in log.read_text(errors="replace").splitlines() if l.strip()]
    errors = [l for l in lines if re.search(r"\b\w*(Error|Exception)\b", l)]
    return (errors or lines or ["no output"])[-1][:200]


def render(name, ends, out, command):
    folder = out / name
    total = ends[1] - ends[0] + 1
    log = out / "logs" / f"{name}.log"
    t0 = time.time()
    fill = {"{shot}": name, "{first}": str(ends[0]), "{last}": str(ends[1]), "{out}": str(out)}
    args = []
    for a in command:
        for k, v in fill.items():
            a = a.replace(k, v)
        args.append(a)
    with log.open("w") as f:
        try:
            code = subprocess.run(args, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode
        except OSError as e:
            f.write(f"Error: {e}\n")
            code = "none"
    gone = missing(folder, ends)
    if gone:
        print(f"shot {name}  UNFINISHED  {total - len(gone)} of {total} frames, first missing {gone[0]}, exit {code}: {reason(log)}", flush=True)
    else:
        print(f"shot {name}  done  {total} frames ({time.time() - t0:.0f} s)", flush=True)


def run(plan_path, out, command, jobs=3, only=None, redo=None):
    plan = read_plan(plan_path)
    if not any("{shot}" in a for a in command):
        raise Stop("the command must contain {shot}, or every shot would run the same thing")
    if jobs < 1:
        raise Stop("--jobs must be 1 or more")
    pick = lambda text: [x for x in (text or "").split(",") if x]
    unknown = [x for x in pick(only) + pick(redo) if x not in plan]
    if unknown:
        raise Stop(f"not in the plan: {', '.join(unknown)}")
    out = Path(out).resolve()
    (out / "logs").mkdir(parents=True, exist_ok=True)
    for name in pick(redo):
        for f in frames_of(out / name).values():
            f.unlink()
    names = [n for n in plan if not only or n in pick(only) + pick(redo)]
    todo = [n for n in names if missing(out / n, plan[n])]
    print(f"{len(names)} shots, {len(names) - len(todo)} already complete, {len(todo)} to render, {jobs} at a time", flush=True)
    with cf.ThreadPoolExecutor(jobs) as pool:
        list(pool.map(lambda n: render(n, plan[n], out, command), todo))
    short = [n for n in names if missing(out / n, plan[n])]
    for n in names:
        extra = [k for k in frames_of(out / n) if not plan[n][0] <= k <= plan[n][1]]
        if extra:
            print(f"shot {n}  WARN  {len(extra)} frames outside {plan[n][0]}-{plan[n][1]}, first {min(extra)}")
    if short:
        print(f"UNFINISHED: {', '.join(short)}. See {out}/logs. The same command renders only what is missing.")
        return 1
    print(f"all {len(names)} shots complete")
    return 0


# ---------- self-test: a stand-in renderer that fails in the ways Blender did ----------

FAKE = r'''
import sys, os, pathlib, time
shot, first, last, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), pathlib.Path(sys.argv[4])
d = out / shot
d.mkdir(parents=True, exist_ok=True)
# A file for each run: on Windows, programs that add to one file at the same time overwrite each other's lines.
(out / "runs").mkdir(exist_ok=True)
(out / "runs" / f"{time.time_ns():020d} {shot} {os.getpid()}").touch()
fixed = (out / "fixed").exists()
for k in range(first, last + 1):
    p = d / f"{k:04d}.jpg"
    if p.exists() and p.stat().st_size: continue
    if shot == "crash" and k == first + 2 and not fixed:
        print("Traceback (most recent call last):\nIndexError: index 1 out of range, size 0\nBlender quit"); sys.exit(0)
    if shot == "empty" and k == last and not fixed: p.write_bytes(b""); continue
    p.write_bytes(b"x")
if shot == "loud": sys.exit(3)
'''


def self_test():
    fails = []
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix="shots-test-") as d:
        d = Path(d)
        (d / "fake.py").write_text(FAKE)
        (d / "plan.json").write_text(json.dumps({"a": [0, 4], "crash": [5, 9], "empty": [10, 12], "loud": [13, 14], "b": [15, 19]}))
        (d / "bad.json").write_text(json.dumps({"a": [4, 0]}))
        out = d / "out"
        fake = [sys.executable, str(d / "fake.py"), "{shot}", "{first}", "{last}", "{out}"]
        runs = lambda: [f.name.split()[1] for f in sorted((out / "runs").iterdir())]

        def case(name, args, code, words="", never="", command=fake, check=lambda: True):
            p = subprocess.run([sys.executable, str(Path(__file__).resolve()), *args, "--", *command], capture_output=True, text=True)
            text = p.stdout + p.stderr
            ok = p.returncode == code and all(w in text for w in words.split("|")) and not (never and never in text) and check()
            print(f"{'ok ' if ok else 'BAD'} {name}")
            if not ok:
                fails.append(name)
                print(f"    wanted exit {code} and {words!r}; got exit {p.returncode}\n    " + text.strip().replace("\n", "\n    ")[-1200:])

        go = [str(d / "plan.json"), str(out)]
        case("a shot that stops with exit 0 is named, with its error", go, 1, "shot crash  UNFINISHED  2 of 5 frames, first missing 7, exit 0: IndexError|UNFINISHED: crash, empty.")
        case("an empty frame does not count", [*go, "--only", "a,b"], 0, "2 already complete, 0 to render|all 2 shots complete")
        if sorted(runs()) != ["a", "b", "crash", "empty", "loud"]: fails.append("shots shared a process")
        if not (out / "loud/0014.jpg").exists(): fails.append("a shot after a failed one did not run")
        before = len(runs())
        (out / "fixed").touch()
        case("the next run renders only what is missing", go, 0, "3 already complete, 2 to render|all 5 shots complete", check=lambda: sorted(runs()[before:]) == ["crash", "empty"])
        old = (out / "a/0000.jpg").stat().st_mtime_ns
        keep = (out / "b/0015.jpg").stat().st_mtime_ns
        case("--redo renders a finished shot again, and only that one", [*go, "--redo", "a", "--only", "a"], 0, "1 to render|shot a  done  5 frames", check=lambda: (out / "a/0000.jpg").stat().st_mtime_ns != old and (out / "b/0015.jpg").stat().st_mtime_ns == keep)
        (out / "a/0099.jpg").write_bytes(b"x")
        case("a frame outside the shot is pointed out", go, 0, "shot a  WARN  1 frames outside 0-4, first 99")
        case("an unknown shot is refused", [*go, "--only", "zz"], 2, "not in the plan: zz")
        case("a command without {shot} is refused", go, 2, "must contain {shot}", command=["true"])
        case("a backwards shot is refused", [str(d / "bad.json"), str(out)], 2, "first and last frame number")
        (out / "b/0015.jpg").unlink()
        case("a program that does not exist is reported", go, 1, "UNFINISHED: b", command=["/no/such/program", "{shot}"])
    print(f"{'SELF-TEST FAILED: ' + '; '.join(fails) if fails else 'self-test passed'} ({time.time() - t0:.0f} s)")
    return 1 if fails else 0


def main():
    argv = sys.argv[1:]
    if argv == ["--self-test"]:
        return self_test()
    command = argv[argv.index("--") + 1:] if "--" in argv else []
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("plan")
    p.add_argument("out")
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--only")
    p.add_argument("--redo")
    o = p.parse_args(argv[:argv.index("--")] if "--" in argv else argv)
    try:
        if not command:
            raise Stop("put the render command after --")
        return run(o.plan, o.out, command, o.jobs, o.only, o.redo)
    except Stop as e:
        print(e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
