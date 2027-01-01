#!/usr/bin/env python3
"""Every test suite of this skill in one command, four at a time, in a copy of the skill. About a minute.

Until 2027-01-01 the suites were a list of commands in tests/README.md. Six sessions wrote a runner of their own for
them, 19 times, and the plugin's README named five of the twelve. Here the suites are found, not listed: run_harness.py
and every tests/eval_*.py, so a new one is run from the day it is added. scripts/gallery.py runs too.

    python tests/run_all.py                      # all of them
    python tests/run_all.py --only quality raster
    python tests/run_all.py --out DIR            # where the logs and contact sheets go; a new temporary folder if not given
    python tests/run_all.py --self-test          # only the check of this runner, which every run starts with

The suites work in a copy, so two runs at once do not meet and the skill's own folder gains no files. They start a
browser: in a sandbox that forbids that, run this outside it. Pillow is taken from `uv` when Python lacks it.

Then open every contact sheet that is listed: only looking proves that the labels can be read.
Exit 0 only when every suite passed.
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
LIMIT = 600  # seconds for one suite


def python_with_pillow() -> list[str]:
    if importlib.util.find_spec("PIL") or not shutil.which("uv"):
        return [sys.executable]
    return ["uv", "run", "--quiet", "--no-project", "--with", "pillow", "python"]


def suites(skill: Path, out: Path) -> dict[str, list[str]]:
    """Each suite's name and its arguments, those that start a browser first, since they take longest."""
    found = {path.stem: [str(path)] for path in [skill / "tests" / "run_harness.py", *sorted((skill / "tests").glob("eval_*.py"))]}
    found["gallery"] = [str(skill / "scripts" / "gallery.py"), "--out", str(out / "gallery")]
    browser = re.compile(r"visual_review|rasterize|gallery")
    return dict(sorted(found.items(), key=lambda item: not browser.search(Path(item[1][0]).read_text(encoding="utf-8"))))


def run(skill: Path, out: Path, only: list[str], jobs: int) -> list[str]:
    """Runs the suites in a copy of the skill, says how each ended, and returns the names of those that failed."""
    out.mkdir(parents=True, exist_ok=True)
    copy = Path(tempfile.mkdtemp(prefix="d2-diagram-tests-")) / "skill"
    shutil.copytree(skill, copy, ignore=shutil.ignore_patterns("__pycache__", "_out"))
    chosen = {name: args for name, args in suites(copy, out).items() if not only or any(word in name for word in only)}
    if not chosen:
        raise SystemExit(f"no suite has one of these in its name: {' '.join(only)}")
    python = python_with_pillow()

    def one(name: str) -> tuple[str, int, float, str]:
        start = time.monotonic()
        try:
            done = subprocess.run([*python, *chosen[name]], cwd=copy, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", timeout=LIMIT)
            code, said = done.returncode, done.stdout
        except subprocess.TimeoutExpired as late:
            code, said = 124, f"{late.stdout or ''}\nstopped after {LIMIT} s"
        (out / f"{name}.txt").write_text(said, encoding="utf-8")
        return name, code, time.monotonic() - start, said

    failed = []
    with ThreadPoolExecutor(jobs) as pool:
        for future in as_completed([pool.submit(one, name) for name in chosen]):
            name, code, took, said = future.result()
            last = next((row for row in reversed(said.split("\n")) if row.strip()), "it printed nothing")
            print(f"{'ok  ' if code == 0 else 'FAIL'}  {name:<18} {took:4.0f} s  {last.strip()[:110]}", flush=True)
            if code:
                failed.append(name)
                print("\n".join("      | " + row for row in said.rstrip().split("\n")[-25:]), flush=True)
    print(f"{len(chosen) - len(failed)} of {len(chosen)} passed; logs in {out}")
    if failed:
        print(f"Failed: {', '.join(sorted(failed))}. What they drew is in {copy / 'tests' / '_out'}")
    else:
        shutil.rmtree(copy.parent)
    return failed


def self_test() -> list[str]:
    """A made-up skill with a suite that passes, one that fails and one that crashes: what this runner gets wrong."""
    wrong = []
    with tempfile.TemporaryDirectory() as tmp:
        skill, out = Path(tmp, "skill"), Path(tmp, "out")
        for name, text in {
            "tests/run_harness.py": "print('fine')", "tests/eval_good.py": "open('tests/left-behind', 'w'); print('fine')",
            "tests/eval_bad.py": "print('a control misbehaved'); raise SystemExit(1)", "tests/eval_crash.py": "import no_such_module",
            "scripts/gallery.py": "print('fine')",
        }.items():
            (skill / name).parent.mkdir(parents=True, exist_ok=True)
            (skill / name).write_text(text, encoding="utf-8")
        before = sorted(skill.rglob("*"))
        code = subprocess.run([sys.executable, __file__, "--skill", str(skill), "--out", str(out)], capture_output=True, text=True)
        for want in ("3 of 5 passed", "Failed: eval_bad, eval_crash", "a control misbehaved", "no_such_module"):
            if want not in code.stdout:
                wrong.append(f"a failing run does not say: {want}")
        if code.returncode != 1:
            wrong.append(f"a failing run ends with {code.returncode}, not 1")
        good = subprocess.run([sys.executable, __file__, "--skill", str(skill), "--out", str(out), "--only", "good", "harness", "gallery"],
                              capture_output=True, text=True)
        if good.returncode or "3 of 3 passed" not in good.stdout:
            wrong.append(f"a passing run ends with {good.returncode}: {good.stdout[-200:]}{good.stderr[-200:]}")
        if sorted(skill.rglob("*")) != before:
            wrong.append("a suite wrote into the skill's own folder")
    return wrong


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", default=[], metavar="WORD", help="the suites with one of these words in their name")
    parser.add_argument("--out", type=Path, help="folder for the logs and contact sheets")
    parser.add_argument("--jobs", type=int, default=4, help="how many at a time (4)")
    parser.add_argument("--self-test", action="store_true", help="check this runner and stop")
    parser.add_argument("--skill", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.skill:
        return 1 if run(args.skill, args.out, args.only, args.jobs) else 0

    wrong = self_test()
    print("\n".join(f"run_all self-test: {row}" for row in wrong) or "run_all self-test: passed")
    if wrong or args.self_test:
        return 1 if wrong else 0
    out = args.out or Path(tempfile.mkdtemp(prefix="d2-diagram-results-"))
    if run(SKILL, out.resolve(), args.only, args.jobs):
        return 1
    sheets = sorted((out / "gallery").rglob("sheets/*.png"))
    if sheets:
        print("Open each contact sheet:\n" + "\n".join(f"  {sheet}" for sheet in sheets))
    stated = re.search(r"Tested with `d2` (v[\d.]+\d)", (SKILL / "SKILL.md").read_text(encoding="utf-8"))
    have = subprocess.run(["d2", "--version"], capture_output=True, text=True).stdout.strip()
    if not args.only and stated and have and have.lstrip("v") != stated[1].lstrip("v"):
        print(f"All suites pass with d2 {have}, and SKILL.md says {stated[1]}. Change it there; no other file names it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
