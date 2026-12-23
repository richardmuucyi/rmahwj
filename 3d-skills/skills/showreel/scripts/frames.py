#!/usr/bin/env python3
"""Render a film's frames from a finished .blend, and render again any frame that came out broken.

  blender -b FILM.blend --python-exit-code 1 -P frames.py -- OUT FIRST LAST [--step 8] [--percent 50] [--samples 32]
  python3 frames.py --self-test

Writes OUT/0001.png and so on, at the size and samples saved in the .blend unless told otherwise. Frames already there are
skipped, so the same command carries on after a stop. Delete the frames of anything you changed first, or the old ones stay.

A render can go wrong once, with a glow or a black patch over part of the picture. So a frame that differs from the one
before by more than the film's own movement is rendered again. When two renders of it agree, the change is real (a cut,
lightning) and it is kept; otherwise up to two more decide. The first frame of a run is always rendered twice.
A fault that comes back the same every time counts as real: video.py jumps and your own eyes have to find that one.

One line per frame:  FRAME 12  53.1 s        AGAIN 12 ... means it was rendered again
Exit codes: 0 all frames are there, 1 a frame never came out the same twice, 2 wrong use. Run outside the Bash sandbox.
With shots.py, one Blender for each shot:
  shots.py PLAN.json OUT --jobs 1 -- BLENDER -b FILM.blend --python-exit-code 1 -P frames.py -- '{out}/{shot}' '{first}' '{last}'
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2]


def find_runner():
    """blender-core's runner: $BLENDER_CORE, the folder beside this skill, ~/.claude/skills, or the newest installed plugin."""
    tail, home = "scripts/run_in_blender.py", Path.home() / ".claude"
    named = os.environ.get("BLENDER_CORE")
    if named: return Path(named).expanduser() / tail
    places = [Path(__file__).resolve().parents[2] / "blender-core" / tail, home / "skills/blender-core" / tail]
    places += sorted((home / "plugins/cache").glob("*/*/*/skills/blender-core/" + tail), key=lambda p: p.stat().st_mtime, reverse=True)
    return next((p for p in places if p.is_file()), places[0])


RUNNER = find_runner()
sys.path[:0] = [str(SKILLS / "blender-scene/scripts"), str(RUNNER.parent)]
sys.dont_write_bytecode = True
TRIES = 4


def blender_render(frame, file):
    import bpy
    scene = bpy.context.scene
    scene.frame_set(frame)
    scene.render.filepath = str(file)
    bpy.ops.render.render(write_still=True)


def one_frame(frame, out, before, limit, render):
    """Render a frame until it is trusted. Returns its areas and its share of change from the frame before."""
    from same_picture import SHARE, areas, off
    tries = []
    try:
        for n in range(1, TRIES + 1):
            file = out / f"{frame:04d}.try{n}.png"
            render(frame, file)
            now = areas(file)
            change = off(before, now) if before is not None else 0.0
            tries.append((file, now))
            fits = before is not None and change <= limit
            agrees = any(off(old, now) <= SHARE for _, old in tries[:-1])
            if fits or agrees:
                os.replace(file, out / f"{frame:04d}.png")
                return now, change
            why = "first frame of this run" if before is None else f"{change:.1%} of the picture changed"
            print(f"AGAIN {frame}  {why}", flush=True)
        kept = out / f"{frame:04d}.bad.png"
        os.replace(tries[-1][0], kept)
        sys.exit(f"frame {frame} came out different {TRIES} times; the last one is {kept}")
    finally:
        for file, _ in tries:
            file.unlink(missing_ok=True)


def run(out, first, last, step=1, render=blender_render):
    from same_picture import SHARE, areas
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    before, changes = None, []
    for frame in range(first, last + 1, step):
        done = out / f"{frame:04d}.png"
        if done.exists():
            before = areas(done)
            continue
        t0 = time.time()
        usual = sorted(changes[-8:])[len(changes[-8:]) // 2] if changes else 0.0     # fast movement is not a fault
        first_one = before is None
        before, change = one_frame(frame, out, before, max(SHARE, 1.5 * usual), render)
        if not first_one:
            changes.append(change)
        print(f"FRAME {frame}  {time.time() - t0:.1f} s", flush=True)
    print(f"all {len(range(first, last + 1, step))} frames are there")


def in_blender():
    import bpy
    import _bpyx
    p = argparse.ArgumentParser(prog="frames.py")
    p.add_argument("out")
    p.add_argument("first", type=int)
    p.add_argument("last", type=int)
    p.add_argument("--step", type=int, default=1)
    p.add_argument("--percent", type=int)
    p.add_argument("--samples", type=int)
    o = p.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if o.last < o.first or o.step < 1:
        p.error("LAST must not be before FIRST, and --step must be 1 or more")
    scene = bpy.context.scene
    r = scene.render
    r.image_settings.media_type = "IMAGE"
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.use_border = False
    if o.percent:
        r.resolution_percentage = o.percent
    if r.engine != "CYCLES":
        if o.samples:
            scene.eevee.taa_render_samples = o.samples
        return run(o.out, o.first, o.last, o.step)
    if o.samples:
        scene.cycles.samples = o.samples
    r.use_persistent_data = True
    with _bpyx.cycles_device(scene, "GPU") as device:
        print("device", device, flush=True)
        run(o.out, o.first, o.last, o.step)


# ---------- self-test: a stand-in renderer paints pictures, some of them broken, then Blender renders a real scene ----------

FAKE = r'''
import sys, collections
sys.dont_write_bytecode = True
from pathlib import Path
sys.path.insert(0, HERE)
import bpy, frames, numpy as np
out, case = Path(sys.argv[-2]), sys.argv[-1]
calls = collections.Counter()
def paint(frame, file):
    calls[frame] += 1
    n = calls[frame]
    v = np.full((108, 192, 4), .3, np.float32); v[..., 3] = 1
    x = frame * (12 if case == "fast" else 1)
    v[30:78, x:x + 40, :3] = .5
    if case == "cut" and frame >= 5: v[..., :3] = .9 - v[..., :3]
    if case == "glow" and frame == 5 and n == 1: v[:, 96:, 1] = .95
    if case == "firstbad" and frame == 1 and n == 1: v[:50, :, :3] = 0
    if case == "never" and frame == 5: v[..., :3] = n * .24
    im = bpy.data.images.new("p", 192, 108); im.pixels.foreach_set(v.ravel()); im.filepath_raw = str(file); im.file_format = "PNG"; im.save()
    bpy.data.images.remove(im)
try: frames.run(out / case, 1, 10, 1, paint)
finally: print("@@CALLS", sum(calls.values()), calls[1], calls[5])
if case == "glow":
    v = frames.areas_of(out / case / "0005.png"); print("@@GREEN", round(float(v[..., 1].max()), 2))
'''
SCENE = "import bpy, sys; s = bpy.context.scene; s.render.engine = 'CYCLES'; s.render.resolution_x = 192; s.render.resolution_y = 108; s.render.resolution_percentage = 100; s.cycles.samples = 4; bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])"


def areas_of(file):
    from same_picture import areas
    return areas(file)


def self_test():
    import concurrent.futures as cf
    t0 = time.time()
    if not RUNNER.is_file():
        sys.exit("the blender-core skill was not found. Install it from https://github.com/EL4CTEO/blender-skills, or set BLENDER_CORE to its folder")
    exe = subprocess.run([sys.executable, str(RUNNER), "--which"], capture_output=True, text=True).stdout.strip().splitlines()[-1]
    me = str(Path(__file__).resolve())

    def blender(*args):
        p = subprocess.run([exe, "-b", *map(str, args)], capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    with tempfile.TemporaryDirectory(prefix="frames-test-") as d:
        d = Path(d).resolve()
        (d / "fake.py").write_text(FAKE.replace("HERE", repr(str(Path(me).parent))))
        names = [f"{k:04d}.png" for k in range(1, 11)]
        files = lambda folder: sorted(f.name for f in (d / folder).iterdir())

        def painted(case, code, words, check):
            got, text = blender("--factory-startup", "--python-exit-code", "1", "-P", d / "fake.py", "--", d, case)
            return got == code and all(w in text for w in words) and check(), text

        def real():
            blender("--python-expr", SCENE, "--", d / "film.blend")
            go = [d / "film.blend", "--python-exit-code", "1", "-P", me, "--", d / "real/s1", 3, 6]
            code, text = blender(*go)
            ok = code == 0 and files("real/s1") == names[2:6] and "all 4 frames are there" in text
            keep = (d / "real/s1/0003.png").stat().st_mtime_ns
            (d / "real/s1/0005.png").unlink()
            code, more = blender(*go)
            ok = ok and code == 0 and more.count("FRAME ") == 1 and "FRAME 5 " in more and (d / "real/s1/0003.png").stat().st_mtime_ns == keep
            (d / "plan.json").write_text('{"s1": [3, 6]}')
            p = subprocess.run([sys.executable, str(Path(me).with_name("shots.py")), str(d / "plan.json"), str(d / "real"), "--", "true", "{shot}"], capture_output=True, text=True)
            return ok and "1 already complete" in p.stdout, text + more + p.stdout + p.stderr

        def misuse():
            code, text = blender("--factory-startup", "--python-exit-code", "1", "-P", me, "--", d / "none", 6, 3)
            return code != 0 and "must not be before" in text and not (d / "none").exists(), text

        cases = {
            "a steady film renders each frame once, the first twice": lambda: painted("steady", 0, ["@@CALLS 11 2 1"], lambda: files("steady") == names),
            "a frame with a glow is rendered again, and the good one kept": lambda: painted("glow", 0, ["AGAIN 5", "@@CALLS 12 2 2", "@@GREEN 0.5"], lambda: files("glow") == names),
            "a broken first frame is found": lambda: painted("firstbad", 0, ["@@CALLS 12 3 1"], lambda: files("firstbad") == names),
            "a cut is confirmed once and kept": lambda: painted("cut", 0, ["AGAIN 5", "@@CALLS 12 2 2"], lambda: files("cut") == names),
            "fast movement is learned, not rendered twice for ever": lambda: painted("fast", 0, ["@@CALLS 12 "], lambda: files("fast") == names),
            "a frame that never settles stops the run and is not delivered": lambda: painted("never", 1, ["frame 5 came out different 4 times"], lambda: files("never") == [*names[:4], "0005.bad.png"]),
            "a real scene renders, carries on after a stop, and shots.py knows its frames": real,
            "a backwards range is refused": misuse,
        }
        with cf.ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda f: f(), cases.values()))
        fails = [n for n, (ok, _) in zip(cases, results) if not ok]
        for name, (ok, text) in zip(cases, results):
            print(f"{'ok ' if ok else 'BAD'} {name}" + ("" if ok else "\n    " + text.strip().replace("\n", "\n    ")[-1500:]))
    print(f"{'SELF-TEST FAILED: ' + '; '.join(fails) if fails else 'self-test passed'} ({time.time() - t0:.0f} s)")
    return 1 if fails else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    try:
        import bpy  # noqa: F401
    except ImportError:
        print(__doc__)
        sys.exit(2)
    in_blender()
