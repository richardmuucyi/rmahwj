#!/usr/bin/env python3
"""Build, check and render a Blender still from a scene recipe.

  scene.py init  DIR --script build.py --name NAME   write a starter DIR/scene.json
  scene.py check DIR/scene.json                      build, finish, frame, mesh check, preview, full-size crops, sheet
  scene.py final DIR/scene.json --looked museum="..." --looked bridge="..."
                                                     final render; needs a check of this exact version and one note per crop.
                                                     A final that does not match the checked preview is rendered once more, then refused
  scene.py links FILE.blend [MORE.blend ...]         any .blend: fails on linked files that are missing or in a temporary folder
  scene.py --self-test                               run the script on a tiny scene, one fault at a time (about a minute)

The scene script is run as: blender -b --factory-startup -P SCRIPT -- OUT.blend
It must save OUT.blend and set the scene camera. The check covers the recipe and the scripts in its folder that the build
loaded, so other scripts there can be edited at any time. Run outside the Bash sandbox: Blender needs the GPU.
Exit codes: 0 done, 1 a step failed or a check did not pass, 2 wrong use or the final was refused.
"""
import argparse, concurrent.futures as cf, contextlib, hashlib, io, json, os, shutil, subprocess, sys, tempfile, time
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
SAME = Path(__file__).resolve().with_name("same_picture.py")
SHARE = 0.005       # as in same_picture.py, which only Blender can import
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
STARTER = {
    "script": "build.py", "name": "scene", "out": "..", "res": [3840, 2160],
    "samples": {"check": 48, "final": 200},
    "finish": {"exposure": 0.0, "saturation": 1.12, "bloom": 0.1, "threshold": 1.2},
    "frame": {"objects": [], "safe": [0.02, 0.02, 0.98, 0.98]},
    "mesh": {"objects": []},
    "crops": {},
    "accept": {},
}


class Stop(Exception):
    def __init__(self, text, code=1):
        super().__init__(text); self.code = code


def load(path):
    path = Path(path).resolve()
    if not path.is_file():
        raise Stop(f"no recipe at {path}; make one with: scene.py init", 2)
    try:
        r = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise Stop(f"{path}: not valid JSON: {e}", 2)
    missing = [k for k in ("script", "name", "res", "finish") if not r.get(k)]
    if not r.get("frame", {}).get("objects"): missing.append("frame.objects (the landmarks that must stay in shot)")
    if not r.get("mesh", {}).get("objects"): missing.append("mesh.objects (the main objects you modelled)")
    if len(r.get("crops", {})) < 3: missing.append("crops (3 or more full-size close-ups: NAME: [left, bottom, right, top], 0 to 1)")
    unknown = set(r.get("accept", {})) - {"frame", "mesh", "white", "final"}
    if unknown: missing.append(f"accept takes only frame, mesh, white and final, not {sorted(unknown)}")
    limit = r.get("mesh", {}).get("max_tris", 1)
    if type(limit) is not int or limit < 1: missing.append(f"mesh.max_tris must be a whole number of triangles, not {limit!r}")
    if missing: raise Stop("fix the recipe first:\n  - " + "\n  - ".join(missing), 2)
    if not (path.parent / r["script"]).is_file(): raise Stop(f"no scene script {path.parent / r['script']}", 2)
    return path, r


# Runs in Blender before the scene script, and writes down each Python file the build opens, imports or starts.
WATCH = r'''
import importlib.util, os, re, sys
fd = os.open(os.environ["SCENE_LOADED"], os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
def watch(event, args):
    try:
        if event == "open" and not set(str(args[1] or "r")) & set("wax+"): names = [args[0]]
        elif event == "subprocess.Popen": names = re.findall(r"[^\s'\"]+\.py\b", args[1]) if isinstance(args[1], str) else list(args[1])
        else: return
        for n in names:
            n = os.fsdecode(n) if isinstance(n, (str, bytes, os.PathLike)) else ""
            if n.endswith(".pyc"): n = importlib.util.source_from_cache(n)
            if n.endswith(".py"): os.write(fd, (os.path.abspath(n) + "\n").encode())
    except Exception: pass
sys.addaudithook(watch)
'''


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()[:16] if f.is_file() else "gone"


def changed(folder, files):
    """The names whose content is no longer what was written down."""
    return [n for n, d in files.items() if digest(folder / n) != d]


def blender():
    if not RUNNER.is_file():
        raise Stop("the blender-core skill was not found. Install it from https://github.com/EL4CTEO/blender-skills, or set BLENDER_CORE to its folder", 2)
    p = subprocess.run([sys.executable, str(RUNNER), "--which"], capture_output=True, text=True, env=ENV)
    exe = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""
    if p.returncode or not Path(exe).exists(): raise Stop(f"Blender not found: {p.stdout}{p.stderr}")
    return exe


def tool(blend, name, *args):
    p = subprocess.run([sys.executable, str(RUNNER), "--blend", str(blend), "--tool", name, "--", *map(str, args)],
                       capture_output=True, text=True, env=ENV)
    for line in reversed(p.stdout.splitlines()):
        try: d = json.loads(line)
        except json.JSONDecodeError: continue
        if isinstance(d, dict):
            if not d.get("ok"): raise Stop(f"{name} failed: {d.get('error', line)[:600]}")
            return d
    raise Stop(f"{name} gave no result:\n{(p.stdout + p.stderr)[-1500:]}")


def build(path, r, out):
    """Build the scene. Returns {file name: digest} for the recipe and every script in its folder that the build loaded."""
    out.unlink(missing_ok=True); here = path.parent; seen = out.with_name("loaded.txt")
    before = {f.relative_to(here).as_posix(): digest(f) for f in [path, *here.rglob("*.py")]}
    p = subprocess.run([blender(), "-b", "--factory-startup", "--python-exit-code", "1", "--python-expr", WATCH, "-P", str(here / r["script"]),
                        "--", str(out)], capture_output=True, text=True, env={**ENV, "SCENE_LOADED": str(seen)}, cwd=here)
    if p.returncode or not out.is_file():
        raise Stop(f"the scene script failed (exit {p.returncode}):\n{(p.stdout + p.stderr)[-2500:]}")
    if not seen.is_file(): raise Stop("could not see which scripts the build loaded")
    loaded = {Path(l).resolve() for l in seen.read_text().splitlines()}; seen.unlink()
    names = {path.name, (here / r["script"]).resolve().relative_to(here).as_posix()} | {f.relative_to(here).as_posix() for f in loaded if here in f.parents and f.is_file()}
    files = {n: before.get(n) or digest(here / n) for n in sorted(names)}      # a script the build itself made has no "before"
    if changed(here, files): raise Stop(f"changed while the scene was being built: {', '.join(changed(here, files))}. Run it again")
    return files


def render(blend, r, out, samples, percent=100, region=None):
    extra = ["--region", *region] if region else []
    d = tool(blend, "render_batch", "--engine", "CYCLES", "--samples", samples, "--res", *r["res"], "--percent", percent,
             "--frames", 1, *extra, "--out", out)
    if not Path(out).is_file(): raise Stop(f"render wrote no file at {out}")
    return d.get("sec_per_image")


SHEET = r'''
import bpy, json, sys
import numpy as np
a = json.loads(sys.argv[sys.argv.index("--") + 1]); W, pad = 1920, 8
def px(f):
    i = bpy.data.images.load(f); i.colorspace_settings.name = "Non-Color"; w, h = i.size
    v = np.empty(w * h * 4, np.float32); i.pixels.foreach_get(v); return v.reshape(h, w, 4)[::-1, :, :3]
def fit(v, w, hmax=10**6):
    k = max(1.0, v.shape[1] / w, v.shape[0] / hmax); h2, w2 = max(1, int(v.shape[0] / k)), max(1, int(v.shape[1] / k)); n = max(1, int(np.ceil(k)))
    ys = ((np.arange(h2 * n) + .5) * v.shape[0] / (h2 * n)).astype(int); xs = ((np.arange(w2 * n) + .5) * v.shape[1] / (w2 * n)).astype(int)
    return v[ys][:, xs].reshape(h2, n, w2, n, 3).mean((1, 3))
full = px(a["preview"]); white = float((full.min(2) > .985).mean()); rows = [fit(full, W)]; half = (W - pad) // 2
c = [fit(px(f), half, 640) for f in a["crops"]]
for i in range(0, len(c), 2):
    p = c[i:i + 2]; row = np.zeros((max(q.shape[0] for q in p), W, 3), np.float32); x = 0
    for q in p: row[:q.shape[0], x:x + q.shape[1]] = q; x += half + pad
    rows.append(row)
out = []
for q in rows:
    b = np.zeros((q.shape[0], W, 3), np.float32); b[:, :q.shape[1]] = q; out += [b, np.zeros((pad, W, 3), np.float32)]
v = np.concatenate(out)[::-1]; im = bpy.data.images.new("sheet", W, v.shape[0]); im.colorspace_settings.name = "Non-Color"
im.pixels.foreach_set(np.concatenate([v, np.ones((*v.shape[:2], 1), np.float32)], 2).ravel().astype(np.float32))
im.filepath_raw = a["out"]; im.file_format = "PNG"; im.save(); print("@@WHITE", white)
'''


FILES = r'''
import bpy, glob, json, os, re, sys
a = sys.argv[sys.argv.index("--") + 1:]
def paths():
    # Blender also lists the .blend a copied (appended) object came from; only a library still in use matters
    libs = {os.path.realpath(bpy.path.abspath(l.filepath)) for l in bpy.data.libraries}
    found = {p for p in bpy.utils.blend_paths(absolute=True, packed=False) if p and not p.startswith("<")}
    return {p for p in found if not p.endswith(".blend") or os.path.realpath(p) in libs}
def missing():
    ps = paths()
    return sorted(p for p in ps if not (glob.glob(re.sub("<[A-Z]+>", "*", glob.escape(p))) if "<" in p else os.path.exists(p)))
if a:
    bpy.ops.wm.save_as_mainfile(filepath=a[0], copy=True, relative_remap=True); bpy.ops.wm.open_mainfile(filepath=a[0])
print("@@MISSING " + json.dumps(missing()))
print("@@LINKED " + json.dumps(sorted(paths())))
'''


def linked_files(blend, save_to=None):
    """The files a .blend links to: those it cannot find, then all of them. With save_to, first save a copy there with its links rewritten for that folder."""
    p = subprocess.run([blender(), "-b", "--factory-startup", str(blend), "--python-exit-code", "1", "--python-expr", FILES, "--",
                        *([str(save_to)] if save_to else [])], capture_output=True, text=True, env=ENV)
    got = [l for l in p.stdout.splitlines() if l.startswith("@@MISSING ")]
    if p.returncode or not got: raise Stop("the linked-files check failed:\n" + (p.stdout + p.stderr)[-1500:])
    every = [l for l in p.stdout.splitlines() if l.startswith("@@LINKED ")]
    return json.loads(got[-1][10:]), json.loads(every[-1][9:])


def missing_files(blend, save_to=None):
    return linked_files(blend, save_to)[0]


def links(blends):
    """Check finished .blend files, whoever made them. Returns 1 if any would break once temporary files are cleared."""
    temps = {Path(t).resolve() for t in ("/tmp", "/var/tmp", "/var/folders", tempfile.gettempdir())}
    broken, blends = 0, [Path(b).resolve() for b in blends]
    for blend in blends:
        if not blend.is_file():
            raise Stop(f"no .blend at {blend}", 2)
    with cf.ThreadPoolExecutor(4) as pool:      # opening a file uses little of the computer, so four at a time
        found = list(pool.map(linked_files, blends))
    for blend, (lost, every) in zip(blends, found):
        away = [l for l in every if l not in lost and blend.parent not in Path(l).resolve().parents]
        temp = [l for l in away if temps & set(Path(l).resolve().parents)]
        print(f"{'FAIL' if lost or temp else 'PASS'}  {blend.name}: {len(lost)} missing, {len(temp)} in a temporary folder, {len(away) - len(temp)} elsewhere outside its folder")
        for word, files in (("missing", lost), ("temporary", temp), ("elsewhere", [l for l in away if l not in temp])):
            for f in files:
                print(f"    {word}: {f}")
        broken += bool(lost or temp)
    if broken:
        print("Copy the files beside the .blend and relink them, or pack them in with bpy.ops.file.pack_all() before saving.")
    return 1 if broken else 0


def sheet(preview, crops, out, tmp):
    s = tmp / "_sheet.py"; s.write_text(SHEET)
    p = subprocess.run([blender(), "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(s), "--",
                        json.dumps({"preview": str(preview), "crops": [str(c) for c in crops], "out": str(out)})],
                       capture_output=True, text=True, env=ENV)
    s.unlink()
    got = [l.split()[1] for l in p.stdout.splitlines() if l.startswith("@@WHITE")]
    if p.returncode or not got: raise Stop("sheet failed:\n" + (p.stdout + p.stderr)[-1500:])
    return float(got[0])


def off(a, b):
    """Share of the picture where two renders show different things."""
    p = subprocess.run([blender(), "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(SAME), "--", str(a), str(b)], capture_output=True, text=True, env=ENV)
    got = [l.split()[1] for l in p.stdout.splitlines() if l.startswith("@@OFF")]
    if p.returncode or not got: raise Stop("comparing the pictures failed:\n" + (p.stdout + p.stderr)[-1500:])
    return float(got[0])


def check(path, r):
    work = path.parent / "check"; work.mkdir(exist_ok=True)
    for old in [*work.glob("*.png"), *work.glob("*.blend*"), work / "check.json"]: old.unlink(missing_ok=True)
    raw, blend = work / "raw.blend", work / "scene.blend"; t = time.time()
    say = lambda x: print(f"[{time.time() - t:5.1f}s] {x}", flush=True)
    files = build(path, r, raw); say(f"built from {', '.join(files)}")
    tool(raw, "composite", "--apply", "--name", "Finish", *[x for k, y in r["finish"].items() for x in (f"--{k}", y)], "--save", blend)
    raw.unlink(); say("finish applied")
    lost = missing_files(blend)
    if lost: raise Stop(f"{len(lost)} linked files are missing, so they would render purple. Fix their paths in the scene script:\n  - " + "\n  - ".join(lost[:10]))
    n = r.get("samples", {}).get("check", 48); results = {}
    # the two geometry checks use the CPU, so they run beside the renders; renders go one at a time on the GPU
    with cf.ThreadPoolExecutor(2) as pool:
        f = pool.submit(tool, blend, "camera_frame", "--objects", *r["frame"]["objects"], "--vertices", "--safe", *r["frame"].get("safe", STARTER["frame"]["safe"]))
        q = pool.submit(tool, blend, "qa_check", "--objects", *r["mesh"]["objects"], "--profile", "render", *(["--max-tris", r["mesh"]["max_tris"]] if "max_tris" in r["mesh"] else []))
        preview = work / "preview.png"; render(blend, r, preview, n, percent=min(100, max(1, round(192000 / r["res"][0])))); say("preview")
        crops = []
        for name, box in r["crops"].items():
            c = work / f"crop-{name}.png"; render(blend, r, c, n, region=box); crops.append(c)
        say(f"{len(crops)} full-size crops")
        f, q = f.result(), q.result()
    white = sheet(preview, crops, work / "sheet.png", work)
    results["frame"] = {"pass": bool(f.get("pass")), "bounds": f.get("bounds"), "failures": f.get("failures")}
    results["mesh"] = {"pass": bool(q.get("pass")) and not q.get("skipped"), "errors": q.get("errors"), "skipped": q.get("skipped"), "warnings": q.get("warnings")}
    results["white"] = {"pass": white < .02, "share_of_picture_blown_to_white": round(white, 4)}
    (work / "check.json").write_text(json.dumps({"files": files, "results": results, "crops": [c.name for c in crops]}, indent=1))
    bad = report(r, results)
    if results["mesh"]["skipped"]: print("mesh: tests were skipped because the objects have too many triangles. The warning gives their number: set mesh.max_tris in the recipe above it, and check again")
    if changed(path.parent, files): print(f"NOTE: {', '.join(changed(path.parent, files))} changed after the build. These results are for the version before that, and final will ask for a new check")
    print(f"sheet: {work / 'sheet.png'}  (preview, then crops: {', '.join(r['crops'])})")
    print("Now open every crop file at full size, one by one, and write down what you see in each:")
    for c in crops: print(f"  {c}")
    return 1 if bad else 0


def report(r, results):
    bad = []
    for k, d in results.items():
        why = r.get("accept", {}).get(k); state = "PASS" if d["pass"] else f"ACCEPTED ({why})" if why else "FAIL"
        if state == "FAIL": bad.append(k)
        print(f"{k:6} {state}  " + json.dumps({a: b for a, b in d.items() if a != "pass" and b})[:700])
    return bad


def notes(r, looked):
    """One note per crop, each its own words. Raises Stop when one is missing, empty, shared or for no crop."""
    got = {}
    for x in looked:
        k, eq, v = x.partition("="); k = k.strip(); v = " ".join(v.split())
        if not eq: raise Stop(f'refused: write each note as --looked CROP="what you saw", not {x[:60]!r}', 2)
        if k not in r["crops"]: raise Stop(f"refused: no crop is called {k!r}; the crops are {', '.join(r['crops'])}", 2)
        if k in got: raise Stop(f"refused: two notes for {k}", 2)
        got[k] = v
    unseen = [c for c in r["crops"] if c not in got]
    if unseen: raise Stop("refused: open these crop files at full size and give each its own --looked note: " + ", ".join(f"crop-{c}.png" for c in unseen), 2)
    thin = [k for k, v in got.items() if len(v.split()) < 4]
    if thin: raise Stop(f"refused: say what is in the picture, in four words or more: {', '.join(thin)}", 2)
    said = [v.lower() for v in got.values()]; same = [k for k, v in got.items() if said.count(v.lower()) > 1]
    if same: raise Stop(f"refused: the same note was given for {', '.join(same)}", 2)
    return got


def final(path, r, looked, replace):
    work = path.parent / "check"; rec = work / "check.json"
    if not rec.is_file(): raise Stop("refused: this scene has no finished check. Run: scene.py check", 2)
    d = json.loads(rec.read_text())
    if "files" not in d: raise Stop("refused: this check was made by an older scene.py. Run: scene.py check", 2)
    if changed(path.parent, d["files"]): raise Stop(f"refused: {', '.join(changed(path.parent, d['files']))} changed after the check. Run: scene.py check", 2)
    bad = report(r, d["results"])
    if bad: raise Stop(f"refused: {', '.join(bad)} did not pass. Fix it, or give a reason under \"accept\" in the recipe and check again", 2)
    looked = notes(r, looked)
    out = (path.parent / r.get("out", "..")).resolve(); png, blend = out / f"{r['name']}.png", out / f"{r['name']}.blend"
    have = [str(p) for p in (png, blend) if p.exists()]
    if have and not replace: raise Stop("refused: already there: " + ", ".join(have) + ". Change \"name\" in the recipe, or pass --replace", 2)
    out.mkdir(parents=True, exist_ok=True); tmp = work / "final.png"
    # a plain file copy would break relative links to skies and textures, so Blender saves the delivered file
    new = out / f".{r['name']}.new.blend"; lost = missing_files(work / "scene.blend", new)
    if lost: new.unlink(missing_ok=True); raise Stop(f"refused: the delivered .blend cannot find {len(lost)} linked files, such as {lost[0]}", 1)
    for go in (1, 2):
        sec = render(work / "scene.blend", r, tmp, r.get("samples", {}).get("final", 200)); share = off(work / "preview.png", tmp)
        if share <= SHARE: break
        shutil.copy(tmp, work / f"final-bad-{go}.png"); print(f"render {go} does not match the checked preview: {share:.1%} of the picture differs. Kept as {work / f'final-bad-{go}.png'}", flush=True)
        if r.get("accept", {}).get("final"): print(f"final  ACCEPTED ({r['accept']['final']})"); break
    else:
        new.unlink(missing_ok=True); tmp.unlink()
        raise Stop("refused: the final render came out different from the checked preview twice, so nothing was delivered. Open both pictures. If the final is the right one, say why under \"accept\": {\"final\": ...} and check again", 1)
    shutil.move(tmp, png); new.replace(blend)
    d["looked"] = looked; rec.write_text(json.dumps(d, indent=1)); print(f"final: {png} ({sec} s)\nscene: {blend}"); return 0


TEST_BUILD = """
import bpy, sys, os
out = sys.argv[-1]; here = os.path.dirname(os.path.abspath(__file__)); s = bpy.context.scene
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(); bpy.ops.mesh.primitive_cube_add(size=2); o = bpy.context.object; o.name = 'Box'
m = bpy.data.materials.new('Paint'); m.use_nodes = True; n = m.node_tree.nodes.new('ShaderNodeTexImage'); n.image = bpy.data.images.load(os.path.join(here, 'paint.png')); m.node_tree.links.new(n.outputs[0], m.node_tree.nodes['Principled BSDF'].inputs[0]); o.data.materials.append(m)
bpy.ops.object.light_add(type='SUN', rotation=(.6, .3, 0)); bpy.context.object.data.energy = 2
bpy.ops.object.camera_add(location=(0, -9, 0), rotation=(1.5707963, 0, 0)); s.camera = bpy.context.object
bpy.ops.wm.save_as_mainfile(filepath=out); bpy.ops.file.make_paths_relative(); bpy.ops.wm.save_mainfile()
"""
TEST_TAKE = """
import bpy, sys
library, out = sys.argv[-2:]
with bpy.data.libraries.load(library, link=LINK) as (have, take):
    take.objects = ['Box']
bpy.context.scene.collection.objects.link(bpy.data.objects['Box'])
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=out)
"""
TEST_PAINT = "import bpy, sys; i = bpy.data.images.new('p', 16, 16); i.pixels[:] = [.2, .5, .3, 1] * 256; i.filepath_raw = sys.argv[-1]; i.file_format = 'PNG'; i.save()"


def self_test():
    """The parts share nothing, so they run side by side."""
    t0 = time.time()
    with cf.ThreadPoolExecutor(3) as pool:
        done = list(pool.map(lambda k: subprocess.run([sys.executable, str(Path(__file__).resolve()), "--self-test", k], capture_output=True, text=True, env=ENV), PARTS))
    for k, p in zip(PARTS, done): print(f"-- {k}\n{p.stdout}{p.stderr}", end="")
    bad = [k for k, p in zip(PARTS, done) if p.returncode or "part passed" not in p.stdout]
    print(f"{'SELF-TEST FAILED in: ' + ', '.join(bad) if bad else 'self-test passed'} ({time.time() - t0:.0f} s)"); return 1 if bad else 0


PARTS = ("final", "files", "links")


def self_test_part(part):
    global render
    fails = []
    with tempfile.TemporaryDirectory(prefix="scene-test-") as d:
        d = Path(d).resolve(); src = d / "src"; src.mkdir(); recipe, paint, work = src / "scene.json", src / "paint.png", src / "check"
        png, blend = d / "box.png", d / "box.blend"; (src / "build.py").write_text(TEST_BUILD)
        subprocess.run([blender(), "-b", "--factory-startup", "--python-expr", TEST_PAINT, "--", str(paint)], capture_output=True, env=ENV)
        good = {**STARTER, "script": "build.py", "name": "box", "res": [640, 360], "samples": {"check": 4, "final": 4}, "frame": {"objects": ["Box"]}, "mesh": {"objects": ["Box"]},
                "crops": {"left": [0, .2, .5, .8], "mid": [.3, .3, .7, .7], "right": [.5, .2, 1, .8]}}
        save = lambda x: recipe.write_text(json.dumps(x)); save(good)
        said = {"left": "green box edge on grey", "mid": "flat green face, no marks", "right": "soft shadow side, clean edge"}
        look = lambda n: [x for k, v in n.items() for x in ("--looked", f"{k}={v}")]
        def case(name, args, code, words="", also=lambda: True):
            p = subprocess.run([sys.executable, str(Path(__file__).resolve()), args[0], str(recipe), *args[1:]], capture_output=True, text=True, env=ENV); text = p.stdout + p.stderr
            ok = p.returncode == code and words in text and also(); print(f"{'ok ' if ok else 'BAD'} {name}", flush=True)
            if not ok: fails.append(name); print(f"    wanted exit {code} and {words!r}; got exit {p.returncode}\n    " + text.strip().replace("\n", "\n    ")[-1200:])
        gone = lambda: not png.exists() and not blend.exists(); f = lambda n, *x: ["final", *look(n), *x]
        rec = work / "check.json"
        if part == "final":
            case("a final render before any check is refused", f(said), 2, "no finished check", gone)
            paint.rename(d / "kept.png"); (src / "build.py").write_text(TEST_BUILD.replace("bpy.data.images.load(os.path.join(here, 'paint.png'))", "bpy.data.images.new('p', 8, 8); n.image.source = 'FILE'; n.image.filepath = os.path.join(here, 'paint.png')"))
            case("a missing linked file stops the check", ["check"], 1, "linked files are missing"); (d / "kept.png").rename(paint); (src / "build.py").write_text(TEST_BUILD)
            case("a good scene passes the check", ["check"], 0, "crop-mid.png", lambda: (work / "sheet.png").is_file())
            if not (work / "check.json").is_file(): print("SELF-TEST FAILED: the good scene gave no check, so the rest cannot run"); return 1
            case("a crop without a note is refused", f({k: v for k, v in said.items() if k != "mid"}), 2, "crop-mid.png", gone)
            case("one note naming every crop is refused", ["final", "--looked", "left, mid and right all look fine"], 2, "write each note as", gone)
            case("the same note for two crops is refused", f({**said, "mid": said["left"]}), 2, "the same note", gone)
            case("an empty note is refused", f({**said, "mid": "ok"}), 2, "four words or more: mid", gone)
            case("a note for an unknown crop is refused", f({**said, "roof": "tiles look straight and even"}), 2, "no crop is called 'roof'", gone)
            kept = rec.read_text(); x = json.loads(kept); x["results"]["white"]["pass"] = False; rec.write_text(json.dumps(x))
            case("a failed check result is refused", f(said), 2, "white did not pass", gone); rec.write_text(kept)
            (src / "build.py").write_text(TEST_BUILD + "\n"); case("a script changed after the check is refused", f(said), 2, "build.py changed after the check", gone); (src / "build.py").write_text(TEST_BUILD)
            recipe.write_text(json.dumps(good, indent=1)); case("a recipe changed after the check is refused", f(said), 2, "scene.json changed after the check", gone); save(good)
            rec.write_text(json.dumps({**json.loads(kept), "files": None} | {"version": "x"}).replace('"files": null, ', "")); case("a check from an older scene.py is refused", f(said), 2, "older scene.py", gone); rec.write_text(kept)
            # the same scene with a glaring sun stands in for a corrupt render
            scene, plain, glare = work / "scene.blend", d / "plain.blend", d / "glare.blend"; shutil.copy(scene, plain)
            subprocess.run([blender(), "-b", str(scene), "--python-expr", "import bpy; bpy.data.objects['Sun'].data.energy = 60; bpy.ops.wm.save_mainfile()"], capture_output=True, env=ENV); shutil.move(scene, glare)
            shutil.copy(glare, scene); case("a final that differs from the preview twice is refused, and nothing is delivered", f(said), 1, "nothing was delivered", lambda: gone() and not list(d.glob(".*.blend")) and (work / "final-bad-2.png").is_file())
            shutil.copy(plain, scene)
            case("a good final is saved", f(said), 0, "final:", lambda: png.is_file() and blend.is_file() and json.loads(rec.read_text())["looked"] == said)
            lost = missing_files(blend) if blend.is_file() else ["no file"]; print(f"{'BAD' if lost else 'ok '} the delivered .blend finds its linked files")
            if lost: fails.append("the delivered .blend lost its links")
            old = (png.read_bytes(), blend.read_bytes()) if not lost else None; same = lambda: old and (png.read_bytes(), blend.read_bytes()) == old
            case("an existing final is not overwritten", f(said), 2, "already there", same)
            paint.rename(d / "kept.png"); case("a file lost after the check is refused, and the old final kept", f(said, "--replace"), 1, "cannot find 1 linked files", same); (d / "kept.png").rename(paint)
            case("--replace writes a new final", f(said, "--replace"), 0, "final:", lambda: png.is_file() and not missing_files(blend))
            real, runs, said_out = render, [], io.StringIO()
            def once(blend, *x, **k): runs.append(1); return real(glare if len(runs) == 1 else blend, *x, **k)
            try:
                render = once
                with contextlib.redirect_stdout(said_out): code = final(*load(recipe), look(said)[1::2], True)
            finally: render = real
            ok = code == 0 and len(runs) == 2 and "render 1 does not match" in said_out.getvalue() and off(work / "preview.png", png) <= SHARE
            print(f"{'ok ' if ok else 'BAD'} a final that is wrong once is rendered again, and the good one delivered", flush=True)
            if not ok: fails.append("a final wrong once"); print("    " + said_out.getvalue())
            if list(d.glob(".*.blend")): fails.append("a hidden file was left behind")
        if part == "links":
            def link_case(name, kind, code, words):
                away = d / kind
                away.mkdir()
                shutil.copy(paint, away / "paint.png")
                build = TEST_BUILD
                if kind == "packed":
                    build = build.replace("bpy.ops.file.make_paths_relative()", "bpy.ops.file.pack_all()")
                (away / "build.py").write_text(build)
                one = d / f"{kind}-out" / "one.blend"
                one.parent.mkdir()
                library = kind in ("linked", "copied")
                made = away / "library.blend" if library else one
                subprocess.run([blender(), "-b", "--factory-startup", "-P", str(away / "build.py"), "--", str(made)], capture_output=True, env=ENV)
                if library:
                    take = TEST_TAKE.replace("LINK", str(kind == "linked"))
                    subprocess.run([blender(), "-b", "--factory-startup", "--python-expr", take, "--", str(made), str(one)], capture_output=True, env=ENV)
                    made.unlink()
                if kind == "gone":
                    (away / "paint.png").unlink()
                p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "links", str(one)], capture_output=True, text=True, env=ENV)
                ok = p.returncode == code and words in p.stdout
                print(f"{'ok ' if ok else 'BAD'} {name}", flush=True)
                if not ok:
                    fails.append(name)
                    print("    " + (p.stdout + p.stderr)[-1200:])
            cases = [("links: a picture in a temporary folder fails", "tempy", 1, "1 in a temporary folder"),
                     ("links: a missing picture fails", "gone", 1, "1 missing"),
                     ("links: a packed picture passes", "packed", 0, "PASS"),
                     ("links: a missing library fails", "linked", 1, "library.blend"),
                     ("links: an object copied from a library now gone passes", "copied", 0, "PASS")]
            with cf.ThreadPoolExecutor(5) as pool:
                list(pool.map(lambda c: link_case(*c), cases))
        if part == "files":
            # which files count: build.py imports helper.py from its compiled copy, so the source itself is never opened
            helper = src / "helper.py"; helper.write_text("SIZE = 2\n")
            uses = "import os, sys, py_compile\nh = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, h); py_compile.compile(os.path.join(h, 'helper.py')); import helper\n"
            (src / "build.py").write_text(uses + "open(os.path.join(h, 'other.py'), 'w').write('# saved while the check runs')\n" + TEST_BUILD)
            case("a script the scene does not load may change during the check", ["check"], 0, "built from build.py, helper.py, scene.json"); (src / "other.py").write_text("# and after it")
            case("... and after it", f(said, "--replace"), 0, "final:")
            helper.write_text("SIZE = 3\n"); case("a script the scene imports may not", f(said, "--replace"), 2, "helper.py changed after the check"); helper.write_text("SIZE = 2\n")
            (src / "build.py").write_text(uses + "open(os.path.join(h, 'helper.py'), 'a').write('# more\\n')\n" + TEST_BUILD)
            case("a loaded script changed during the build stops the check", ["check"], 1, "changed while the scene was being built: helper.py"); (src / "build.py").write_text(TEST_BUILD)
            save({**good, "mesh": {"objects": ["Box"], "max_tris": "many"}}); case("a max_tris that is no number is refused", ["check"], 2, "whole number of triangles")
            save({**good, "mesh": {"objects": ["Box"], "max_tris": 5}}); case("a mesh over max_tris fails, and says what to set", ["check"], 1, "set mesh.max_tris", lambda: json.loads(rec.read_text())["results"]["mesh"]["skipped"])
            save({**good, "mesh": {"objects": ["Box"], "max_tris": 12}}); case("the same mesh within max_tris passes", ["check"], 0, "mesh   PASS")
            save({**good, "finish": {**good["finish"], "exposure": 9.0}, "frame": {"objects": ["Box"], "safe": [.45, .45, .55, .55]}})
            case("a blown-out, badly framed scene fails the check", ["check"], 1, "white  FAIL", lambda: json.loads(rec.read_text())["results"]["frame"]["pass"] is False)
    print("PART FAILED: " + "; ".join(fails) if fails else "part passed"); return 1 if fails else 0


def main():
    if sys.argv[1:2] == ["--self-test"]:
        try: return self_test_part(sys.argv[2]) if sys.argv[2:] in [[k] for k in PARTS] else self_test()
        except Stop as e: print(e, file=sys.stderr); return e.code
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = p.add_subparsers(dest="cmd", required=True)
    a = s.add_parser("init"); a.add_argument("dir"); a.add_argument("--script", required=True); a.add_argument("--name", required=True)
    a = s.add_parser("check"); a.add_argument("recipe")
    a = s.add_parser("final"); a.add_argument("recipe"); a.add_argument("--looked", required=True, action="append", metavar="CROP=NOTE", help="what you saw in one crop; give it once for each crop"); a.add_argument("--replace", action="store_true")
    a = s.add_parser("links"); a.add_argument("blend", nargs="+")
    o = p.parse_args()
    try:
        if o.cmd == "links":
            return links(o.blend)
        if o.cmd == "init":
            f = Path(o.dir).resolve() / "scene.json"
            if f.exists(): raise Stop(f"{f} already exists", 2)
            f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps({**STARTER, "script": o.script, "name": o.name}, indent=2) + "\n"); print(f); return 0
        path, r = load(o.recipe)
        return check(path, r) if o.cmd == "check" else final(path, r, o.looked, o.replace)
    except Stop as e:
        print(e, file=sys.stderr); return e.code


if __name__ == "__main__":
    sys.exit(main())
