#!/usr/bin/env python3
"""Turn numbered video frames into one picture a critic can judge movement from, and measure the movement.

  motion.py OUT_DIR FRAMES [FRAMES ...] [--fps 24]   writes OUT_DIR/<folder name>-motion.png for each folder of frames
  motion.py --self-test

The picture has four rows of eight frames, then a graph.
  row 1      eight moments spread over the whole clip
  rows 2-4   eight frames in a row, 1/24 s apart, from the beginning, middle and end
  graph      one bar per 1/24 s: how much of the picture changed; full height is 40% or more; lines mark the thirds
It also prints the average change in each third, and every stretch of half a second or more with almost no change.
A still stretch is a fact to look at, not a fault. Exit codes: 0 done, 1 Blender failed, 2 wrong use.
Run outside the Bash sandbox.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path



def find_runner():
    """blender-core's runner: $BLENDER_CORE, the folder beside this skill, ~/.claude/skills, or the newest installed plugin."""
    tail, home = "scripts/run_in_blender.py", Path.home() / ".claude"
    named = os.environ.get("BLENDER_CORE")
    if named: return Path(named).expanduser() / tail
    places = [Path(__file__).resolve().parents[2] / "blender-core" / tail, home / "skills/blender-core" / tail]
    places += sorted((home / "plugins/cache").glob("*/*/*/skills/blender-core/" + tail), key=lambda p: p.stat().st_mtime, reverse=True)
    return next((p for p in places if p.is_file()), places[0])


RUNNER = find_runner()
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
COLUMNS = 8
CHANGED = 0.03      # a pixel counts as changed when a colour moves by more than this, from 0 to 1
STILL = 0.002       # under this share of the picture changing, the clip looks frozen
STILL_SECONDS = 0.5


class Stop(Exception):
    def __init__(self, text, code=2):
        super().__init__(text)
        self.code = code


# ---------- this half runs inside Blender, which brings its own numpy and image reader ----------

def read(path, width, height=None):
    import bpy
    import numpy as np
    image = bpy.data.images.load(path)
    image.colorspace_settings.name = "Non-Color"
    w, h = image.size
    height = height or max(1, round(width * h / w))
    image.scale(width, height)
    pixels = np.empty(width * height * 4, np.float32)
    image.pixels.foreach_get(pixels)
    bpy.data.images.remove(image)
    return pixels.reshape(height, width, 4)[::-1, :, :3].copy()


def write(path, picture):
    import bpy
    import numpy as np
    h, w = picture.shape[:2]
    image = bpy.data.images.new("sheet", w, h)
    image.colorspace_settings.name = "Non-Color"
    full = np.concatenate([picture[::-1], np.ones((h, w, 1), np.float32)], 2)
    image.pixels.foreach_set(full.ravel().astype(np.float32))
    image.filepath_raw = path
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)


def graph(change, width, height=150):
    import numpy as np
    picture = np.full((height, width, 3), 0.12, np.float32)
    edges = np.linspace(0, len(change), width + 1).astype(int)
    for x in range(width):
        share = change[edges[x]:max(edges[x] + 1, edges[x + 1])].max()
        bar = round(min(1, share / 0.4) * (height - 4))
        if bar:
            picture[height - bar:, x] = (1, 0.78, 0.17)
    for third in (1, 2):
        picture[:, third * width // 3] = 0.6
    return picture


def sheet(files, step):
    import numpy as np
    small, change = None, []
    for f in files[::step]:
        now = read(f, 192)
        if small is not None:
            change.append(float((np.abs(now - small).max(-1) > CHANGED).mean()))
        small = now
    change = np.array(change)
    used = files[::step]
    last = len(used) - COLUMNS
    starts = [round(min(max(0, len(used) * part - COLUMNS / 2), last)) for part in (1 / 6, 1 / 2, 5 / 6)]
    rows = [[round(k * (len(used) - 1) / (COLUMNS - 1)) for k in range(COLUMNS)]]
    rows += [list(range(a, a + COLUMNS)) for a in starts]
    gap, width = 6, 1920
    cell = (width - gap * (COLUMNS - 1)) // COLUMNS
    parts = []
    for row in rows:
        thumbs = [read(used[k], cell) for k in row]
        line = np.full((thumbs[0].shape[0], width, 3), 0.5, np.float32)
        for k, thumb in enumerate(thumbs):
            line[:, k * (cell + gap):k * (cell + gap) + cell] = thumb
        parts += [line, np.full((gap * (3 if row is rows[0] else 1), width, 3), 0.5, np.float32)]
    return np.concatenate([*parts, graph(change, width)]), change


def worker(jobs):
    out = []
    for job in jobs:
        picture, change = sheet(job["files"], job["step"])
        write(job["out"], picture)
        out.append([round(float(c), 5) for c in change])
    return out


# ---------- this half runs in the shell ----------

def blender():
    if not RUNNER.is_file():
        raise Stop("the blender-core skill was not found. Install it from https://github.com/EL4CTEO/blender-skills, or set BLENDER_CORE to its folder")
    p = subprocess.run([sys.executable, str(RUNNER), "--which"], capture_output=True, text=True, env=ENV)
    exe = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""
    if p.returncode or not Path(exe).exists():
        raise Stop(f"Blender not found: {p.stdout}{p.stderr}", 1)
    return exe


def frames(folder):
    folder = Path(folder).resolve()
    if not folder.is_dir():
        raise Stop(f"no folder at {folder}")
    found = [f for f in folder.iterdir() if f.suffix.lower() in (".png", ".jpg", ".jpeg") and re.search(r"\d+$", f.stem)]
    found.sort(key=lambda f: int(re.search(r"\d+$", f.stem)[0]))
    return [str(f) for f in found]


def stretches(change, rate):
    """Runs of almost no change, as (start, end) in seconds."""
    out, start = [], None
    for k, share in enumerate([*change, 1]):
        if share < STILL:
            start = k if start is None else start
        elif start is not None:
            if (k - start) / rate >= STILL_SECONDS:
                out.append((round(start / rate, 2), round(k / rate, 2)))
            start = None
    return out


def measure(out_dir, folders, fps):
    out_dir = Path(out_dir).resolve()
    step = max(1, round(fps / 24))
    names = [Path(f).resolve().name for f in folders]
    if len(set(names)) < len(names):
        raise Stop("two frame folders have the same name, so one picture would replace the other")
    jobs = []
    for folder, name in zip(folders, names):
        files = frames(folder)
        if len(files[::step]) < COLUMNS:
            raise Stop(f"{folder} has {len(files)} numbered frames; {COLUMNS * step} or more are needed")
        jobs.append({"files": files, "step": step, "out": str(out_dir / f"{name}-motion.png")})
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="motion-") as tmp:
        todo = Path(tmp) / "jobs.json"
        todo.write_text(json.dumps(jobs))
        p = subprocess.run([blender(), "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(Path(__file__).resolve()), "--", "@@jobs", str(todo)],
                           capture_output=True, text=True, env=ENV)
    got = [line for line in p.stdout.splitlines() if line.startswith("@@RESULT ")]
    if p.returncode or not got:
        raise Stop("Blender could not read the frames:\n" + (p.stdout + p.stderr)[-1500:], 1)
    results = {}
    for name, change in zip(names, json.loads(got[-1][9:])):
        n = len(change)
        thirds = [change[k * n // 3:(k + 1) * n // 3] for k in range(3)]
        shares = [100 * sum(t) / max(1, len(t)) for t in thirds]
        still = stretches(change, fps / step)
        results[name] = still
        print(f"{name}: picture changing per 1/24 s, by third: " + ", ".join(f"{s:.1f}%" for s in shares)
              + "; " + ("still " + ", ".join(f"{a} to {b} s" for a, b in still) if still else "never still"))
    return results


MAKE = r'''
import bpy, os, sys
import numpy as np
y, x = np.mgrid[0:90, 0:160]
for name, stop in (("moving", 99), ("freezes", 30)):
    os.makedirs(f"{sys.argv[-1]}/{name}")
    for k in range(48):
        a = np.ones((90, 160, 4), np.float32)
        a[(y - 45) ** 2 + (x - 20 - 2.5 * min(k, stop)) ** 2 < 300, :3] = 0.1
        i = bpy.data.images.new("f", 160, 90)
        i.pixels.foreach_set(a.ravel())
        i.filepath_raw = f"{sys.argv[-1]}/{name}/{k:04d}.png"
        i.file_format = "PNG"
        i.save()
'''


def self_test():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.dont_write_bytecode = True
    from round import size
    with tempfile.TemporaryDirectory(prefix="motion-test-") as d:
        subprocess.run([blender(), "-b", "--factory-startup", "--python-exit-code", "1", "--python-expr", MAKE, "--", d], capture_output=True, env=ENV, check=True)
        got = measure(f"{d}/out", [f"{d}/moving", f"{d}/freezes"], 24)
        assert got["moving"] == [], got
        assert got["freezes"] == [(1.25, 1.96)], got
        sizes = {size(Path(d) / "out" / f"{n}-motion.png") for n in got}
        assert len(sizes) == 1, f"sizes differ, so round.py would refuse them: {sizes}"
        (Path(d) / "few").mkdir()
        for bad, words in (([f"{d}/few"], "or more are needed"), ([f"{d}/none"], "no folder"), ([f"{d}/moving", f"{d}/moving"], "same name")):
            try:
                measure(f"{d}/out", bad, 24)
            except Stop as e:
                assert words in str(e), e
            else:
                raise AssertionError(f"accepted: {words}")
    print("self-test passed")
    return 0


def main():
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("out_dir")
    p.add_argument("frames", nargs="+")
    p.add_argument("--fps", type=float, default=24)
    o = p.parse_args()
    try:
        measure(o.out_dir, o.frames, o.fps)
        return 0
    except Stop as e:
        print(f"motion.py: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    if "@@jobs" in sys.argv:
        print("\n@@RESULT " + json.dumps(worker(json.loads(Path(sys.argv[-1]).read_text()))), flush=True)
    else:
        sys.exit(main())
