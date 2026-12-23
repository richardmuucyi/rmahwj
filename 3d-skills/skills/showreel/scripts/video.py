#!/usr/bin/env python3
"""Join numbered frames and a sound into an MP4, and read a finished MP4 back to check it.

  video.py join  FRAMES OUT.mp4 --fps 60 [--sound MIX.wav] [allowances] [--replace]
  video.py check VIDEO.mp4 [--frames FRAMES] [--sound MIX.wav] [allowances]
  video.py jumps FRAMES --fps 60 [--jump-ok ...] [--sheets FOLDER]
  video.py --self-test

jumps finds the sudden jumps before anything is joined, and draws the pictures around each one that is not allowed yet.
join encodes to a hidden file, checks that file, and only then gives it the name OUT.mp4.
check reads back every frame: size, length, colour and order against FRAMES, and sudden jumps or flashes.
With a sound it also checks length, loudness, silent gaps and its offset against MIX.wav.
Allowances, in seconds, each T or A-B, for things that are meant to be there:
  --jump-ok 2.35 5.1-5.5   hard cuts, lightning        --silence-ok 0-3   parts with no sound
  --hit 20.25              a moment where the sound must start (a strike, a beat)
A --jump-ok longer than 1 second needs a reason: 2-6=lightning. One that matches no jump prints WARN: it is left over
from an older version, or at the wrong time, and could hide a new fault. Every allowed jump is printed with its time.
Exit codes: 0 done, 1 a check did not pass, 2 wrong use or refused. Run outside the Bash sandbox.
"""
import argparse, concurrent.futures as cf, json, os, re, shutil, subprocess, sys, tempfile, time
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
SLACK = 0.1         # seconds a jump may lie outside its allowance
LONG = 1.0          # an allowance longer than this needs a reason


class Stop(Exception):
    def __init__(self, text, code=2):
        super().__init__(text); self.code = code


# ---------- this half runs inside Blender ----------

def worker(job):
    import bpy
    import numpy as np
    s = bpy.context.scene; r = s.render; s.view_settings.view_transform = "Standard"; s.view_settings.look = "None"

    def strip(src, files):
        st = s.sequence_editor_create().strips
        if files:
            i = st.new_image("picture", os.path.join(src, files[0]), 1, 1)
            for f in files[1:]: i.elements.append(f)
            i.frame_final_duration = len(files); return len(files), i.elements[0].orig_width, i.elements[0].orig_height
        c = bpy.data.movieclips.load(src); st.new_movie("picture", src, 1, 1); return c.frame_duration, *c.size

    if job["do"] == "encode":
        n, w, h = strip(job["frames"], job["files"]); r.fps = job["fps"]
        if job["sound"]: s.sequence_editor.strips.new_sound("sound", job["sound"], 2, 1)
        r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100; s.frame_start, s.frame_end = 1, n
        r.image_settings.media_type = "VIDEO"; r.image_settings.file_format = "FFMPEG"; r.image_settings.color_mode = "RGB"
        f = r.ffmpeg; f.format = "MPEG4"; f.codec = "H264"; f.constant_rate_factor = "PERC_LOSSLESS"; f.ffmpeg_preset = "GOOD"; f.gopsize = max(1, job["fps"] // 2)
        if job["sound"]: f.audio_codec, f.audio_bitrate, f.audio_mixrate, f.audio_channels = "AAC", 256, 48000, "STEREO"
        else: f.audio_codec = "NONE"
        r.use_file_extension = False; r.filepath = job["out"]; bpy.ops.render.render(animation=True); return {"frames": n}

    if job["do"] == "thumbs":     # every frame, small, through the same path for a video and for its source frames
        n, w, h = strip(job["src"], job.get("files")); out = {"frames": n, "size": [w, h]}
        if not job.get("files"): out["fps"] = round(bpy.data.movieclips[0].fps, 3)
        r.resolution_x, r.resolution_y = w, h; r.resolution_percentage = max(1, min(100, round(19200 / w)))
        r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGB"; r.image_settings.compression = 0
        s.frame_start, s.frame_end = 1, n; r.filepath = job["tmp"] + "/t####.png"; bpy.ops.render.render(animation=True); a = None
        for k in range(n):
            i = bpy.data.images.load(f"{job['tmp']}/t{k + 1:04d}.png"); i.colorspace_settings.name = "Non-Color"; v = np.empty(len(i.pixels), np.float32); i.pixels.foreach_get(v)
            v = v.reshape(i.size[1], i.size[0], -1)[:, :, :3]
            if a is None: a = np.empty((n, *v.shape), np.float32)
            a[k] = v; bpy.data.images.remove(i)
        np.save(job["tmp"] + ".npy", a); return out

    if job["do"] == "sheets":     # each row holds up to three jumps, four pictures each: two before the jump, two after
        v = np.concatenate([np.load(f) for f in job["parts"]])
        n, h, w = v.shape[:3]
        across, down, gap = 3, 4, 6
        made = []
        for first in range(0, len(job["at"]), across * down):
            some = job["at"][first:first + across * down]
            rows = -(-len(some) // across)
            sheet = np.ones((rows * (h + gap), across * (4 * w + 3 * gap), 4), np.float32)
            for i, k in enumerate(some):
                for j in range(4):
                    f = min(max(k - 2 + j, 0), n - 1)
                    x = (i % across) * (4 * w + 3 * gap) + j * w
                    y = (rows - 1 - i // across) * (h + gap)
                    sheet[y:y + h, x:x + w, :3] = v[f]
            i = bpy.data.images.new("sheet", sheet.shape[1], sheet.shape[0])
            i.colorspace_settings.name = "sRGB"
            i.pixels.foreach_set(sheet.ravel())
            i.filepath_raw = f"{job['out']}/jumps-{len(made) + 1}.png"
            i.file_format = "PNG"
            i.save()
            made.append(i.filepath_raw)
        return {"sheets": made}

    if job["do"] == "compare":
        v = np.concatenate([np.load(f) for f in job["parts"]]) if job.get("parts") else np.load(job["video"]); n = len(v); out = {}
        if job["frames"]:
            f = np.load(job["frames"]); m = min(n, len(f)); e = np.abs(v[:m] - f[:m]).mean((1, 2, 3))
            out["worst"] = [[int(k), round(float(e[k]), 4)] for k in np.argsort(-e)[:3]]
            shift = {k: float(np.abs(v[max(0, k):m + min(0, k)] - f[max(0, -k):m - max(0, k)]).mean()) for k in (-2, -1, 0, 1, 2) if m > 4}
            best = min(shift, key=shift.get) if shift else 0; out["shift"] = best if best and shift[best] < .8 * shift[0] else 0
        d = np.abs(np.diff(v, axis=0)).mean((1, 2, 3)); L = v.mean((1, 2, 3)); hits = {}
        for k in range(len(d)):       # a step far bigger than the movement around it
            near = np.delete(d[max(0, k - 8):k + 9], min(k, 8))
            if d[k] > .04 and d[k] > 4 * np.median(near): hits[k + 1] = float(d[k])
        for k in range(1, n - 1):     # a short flash or flicker: brighter or darker than both sides
            a, b = L[k] - np.median(L[max(0, k - 8):k]), L[k] - np.median(L[k + 1:k + 9])
            if a * b > 0 and min(abs(a), abs(b)) > .012 and min(abs(a), abs(b)) > 2 * abs(a - b): hits[k] = max(hits.get(k, 0), float(min(abs(a), abs(b))))
        out["jumps"] = [[k, round(x, 3)] for k, x in sorted(hits.items())]; return out

    if job["do"] == "sound":
        import aud
        R = 48000
        def read(f):
            x = aud.Sound(f).resample(R, 2).data().astype(np.float64); return x if x.ndim == 2 else x[:, None]
        a = read(job["src"]); e = np.sqrt((a[:len(a) // 480 * 480].reshape(-1, 480, a.shape[1]) ** 2).mean((1, 2)) + 1e-14); db = 20 * np.log10(e)
        out = {"seconds": round(len(a) / R, 3), "peak": round(float(np.abs(a).max()), 3), "quiet": []}
        clip = (np.abs(a) >= .999).any(1); out["clipped"] = int((clip[1:] & clip[:-1]).sum()); q = np.append(db < -60, False); start = None
        for k, x in enumerate(q):
            if x and start is None: start = k
            if not x and start is not None:
                if k - start >= 50: out["quiet"].append([start / 100, k / 100])
                start = None
        if job["mix"]:
            m = read(job["mix"]); N = 1 << int(np.ceil(np.log2(len(a) + len(m)))); x, y = a.mean(1), m.mean(1)
            c = np.fft.irfft(np.fft.rfft(x, N) * np.conj(np.fft.rfft(y, N)), N); k = int(np.argmax(c)); out["offset_ms"] = round(1000 * (k - N if k > N // 2 else k) / R, 1)
            out["match"] = round(float(c.max() / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-12)), 3); out["mix_seconds"] = round(len(m) / R, 3)
        out["hits"] = []
        for t in job["hits"]:         # the steepest rise within half a second either side
            i = [k for k in range(max(5, int(t * 100) - 50), min(len(e) - 5, int(t * 100) + 50))]
            rise = [e[k:k + 5].mean() - e[k - 5:k].mean() for k in i]; k = int(np.argmax(rise)) if i else 0
            before = e[i[k] - 5:i[k]].mean() if i else 1
            out["hits"].append([t, i[k] / 100 if i and e[i[k]:i[k] + 5].mean() > 1.6 * before else None])
        return out


# ---------- this half runs in ordinary Python ----------

_exe = None
def blender():
    global _exe
    if not _exe:
        if not RUNNER.is_file(): raise Stop("the blender-core skill was not found. Install it from https://github.com/EL4CTEO/blender-skills, or set BLENDER_CORE to its folder")
        p = subprocess.run([sys.executable, str(RUNNER), "--which"], capture_output=True, text=True, env=ENV); _exe = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""
        if p.returncode or not Path(_exe).exists(): raise Stop(f"Blender not found: {p.stdout}{p.stderr}")
    return _exe


def run(job):
    p = subprocess.run([blender(), "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(Path(__file__).resolve()), "--", "@@job", json.dumps(job)], capture_output=True, text=True, env=ENV)
    got = [l for l in p.stdout.splitlines() if l.startswith("@@RESULT ")]
    if p.returncode or not got: raise Stop(f"{job['do']} failed in Blender:\n{(p.stdout + p.stderr)[-1500:]}", 1)
    return json.loads(got[-1][9:])


def frame_list(folder):
    d = Path(folder); fs = sorted(f.name for f in d.glob("*") if f.suffix.lower() in (".png", ".jpg", ".jpeg") and not f.name.startswith(".")) if d.is_dir() else []
    if len(fs) < 2: raise Stop(f"refused: {d} has no numbered frames (.png or .jpg)")
    m = [re.fullmatch(r"(.*?)(\d+)(\.\w+)", f) for f in fs]; odd = [f for f, x in zip(fs, m) if not x]
    if odd: raise Stop(f"refused: not a numbered frame: {odd[0]}")
    if len({(x[1], x[3]) for x in m}) > 1: raise Stop(f"refused: {d} mixes frames of more than one name or type: " + ", ".join(sorted({x[1] + '#' + x[3] for x in m})))
    nums = sorted(int(x[2]) for x in m); gap = [k for k in range(nums[0], nums[-1] + 1) if k not in set(nums)]
    if gap: raise Stop(f"refused: {len(gap)} frames are missing, first {gap[0]}")
    if len(set(nums)) < len(nums): raise Stop("refused: two frames share a number")
    return [f for _, f in sorted(zip((int(x[2]) for x in m), fs))]


def jump_spans(xs):
    """--jump-ok values: T, A-B, or either with =reason. Refuses a long one without a reason."""
    times = []
    for x in xs or []:
        time_, _, reason = x.partition("=")
        a, b = spans([time_])[0]
        if b < a: raise Stop(f"refused: --jump-ok {x} ends before it starts")
        if b - a > LONG + 1e-6 and not reason.strip():
            raise Stop(f"refused: --jump-ok {x} covers {b - a:g} s, which could hide a fault. Name each jump's own time, or give a reason: {x}=lightning")
        times.append((a, b))
    return times


def group_jumps(jumps, rate):
    """Joins hits up to a tenth of a second apart: [first frame, last frame, size]."""
    groups = []
    for k, x in jumps:
        if groups and k - groups[-1][1] <= max(1, round(.1 * rate)):
            groups[-1][1] = k
            groups[-1][2] = max(groups[-1][2], x)
        else:
            groups.append([k, k, x])
    return groups


def judge_jumps(groups, rate, allowed):
    """Returns the jumps that are not allowed, and the text to print about all of them."""
    at = lambda k: round(k / rate, 2)
    span = lambda g: f"{at(g[0])} s" + (f" to {at(g[1])} s" if g[1] > g[0] else "")
    inside = lambda t, a, b: a - SLACK <= t <= b + SLACK
    fits = lambda g: any(inside(at(g[0]), a, b) for a, b in allowed) and any(inside(at(g[1]), a, b) for a, b in allowed)
    odd = [g for g in groups if not fits(g)]
    good = [g for g in groups if fits(g)]
    text = f"{len(good)} expected, {len(odd)} unexpected"
    text += "".join(f"\n    {span(g)} (frame {g[0]}, size {g[2]})" for g in odd)
    if good: text += "\n    allowed: " + ", ".join(span(g) for g in good)
    unused = [(a, b) for a, b in allowed if not any(inside(at(k), a, b) for g in groups for k in g[:2])]
    if unused: text += f"\njumps    WARN  {len(unused)} allowed time(s) match no jump, so remove them: " + " ".join(f"{a:g}" if a == b else f"{a:g}-{b:g}" for a, b in unused)
    return odd, text


def jumps(frames, fps, jump_ok=(), sheets=None):
    """Finds the jumps in the frames themselves, before joining. Returns those that are not allowed."""
    folder = Path(frames).resolve()
    names = frame_list(folder)
    t0 = time.time()
    cut = -(-len(names) // 3)
    pieces = [names[k:k + cut] for k in range(0, len(names), cut)]
    with tempfile.TemporaryDirectory(prefix="video-jumps-") as tmp, cf.ThreadPoolExecutor(3) as pool:
        for k in range(len(pieces)): os.mkdir(f"{tmp}/{k}")
        list(pool.map(lambda k: run({"do": "thumbs", "src": str(folder), "files": pieces[k], "tmp": f"{tmp}/{k}"}), range(len(pieces))))
        parts = [f"{tmp}/{k}.npy" for k in range(len(pieces))]
        found = run({"do": "compare", "parts": parts, "frames": None})["jumps"]
        odd, text = judge_jumps(group_jumps(found, fps), fps, jump_ok)
        print(f"jumps    {'FAIL' if odd else 'PASS'}  {text}")
        if odd:
            out = Path(sheets).resolve() if sheets else Path(tempfile.mkdtemp(prefix="jump-sheets-"))
            out.mkdir(parents=True, exist_ok=True)
            for f in out.glob("jumps-*.png"): f.unlink()
            made = run({"do": "sheets", "parts": parts, "at": [g[0] for g in odd], "out": str(out)})["sheets"]
            print("look at each one, left to right and down, two pictures before and two after:\n    " + "\n    ".join(made))
            print("then allow only those you planned, from: --jump-ok " + " ".join(f"{g[0] / fps:.2f}" if g[1] == g[0] else f"{g[0] / fps:.2f}-{g[1] / fps:.2f}" for g in odd))
    print(f"{len(names)} frames read ({time.time() - t0:.0f} s)")
    return odd


def spans(xs):
    out = []
    for x in xs or []:
        m = re.fullmatch(r"(\d+(?:\.\d+)?|\.\d+)(?:-(\d+(?:\.\d+)?|\.\d+))?", x)
        if not m: raise Stop(f"a time is T or A-B in seconds, not {x}")
        out.append((float(m[1]), float(m[2] or m[1])))
    return out


def check(video, frames=None, sound=None, fps=None, jump_ok=(), silence_ok=(), hits=(), label=None):
    """Prints one line per check; returns the names of those that failed."""
    video = Path(video).resolve()
    if not video.is_file(): raise Stop(f"no video at {video}")
    if sound and not Path(sound).is_file(): raise Stop(f"no sound at {sound}")
    fs = frame_list(frames) if frames else None; bad = []; t0 = time.time()
    def say(name, ok, text):
        print(f"{name:8} {'PASS' if ok else 'FAIL'}  {text}")
        if not ok: bad.append(name)
    with tempfile.TemporaryDirectory(prefix="video-check-") as tmp, cf.ThreadPoolExecutor(3) as pool:
        for k in ("v", "f"): os.mkdir(f"{tmp}/{k}")
        v = pool.submit(run, {"do": "thumbs", "src": str(video), "tmp": f"{tmp}/v"})
        f = pool.submit(run, {"do": "thumbs", "src": str(Path(frames).resolve()), "files": fs, "tmp": f"{tmp}/f"}) if fs else None
        want = sound or silence_ok or hits
        a = pool.submit(run, {"do": "sound", "src": str(video), "mix": str(Path(sound).resolve()) if sound else None, "hits": [h for h, _ in hits]}) if want else None
        v = v.result(); f = f.result() if f else None
        c = run({"do": "compare", "video": f"{tmp}/v.npy", "frames": f"{tmp}/f.npy" if f else None})
        try: a = a.result() if a else None
        except Stop as e: a = None; say("sound", False, "the video has no readable sound track")
    rate = v["fps"]; secs = v["frames"] / rate; at = lambda k: round(k / rate, 2)
    print(f"{label or video.name}: {v['size'][0]}x{v['size'][1]}, {v['frames']} frames, {rate:g} fps, {secs:.2f} s")
    if fps: say("speed", abs(rate - fps) < .01, f"{rate:g} fps, wanted {fps:g}")
    if f:
        say("length", v["frames"] == f["frames"] and v["size"] == f["size"], f"{v['frames']} of {f['frames']} frames, size {v['size']} against {f['size']}")
        w = c["worst"]; say("colour", w[0][1] < .025, f"biggest difference {w[0][1]} at {at(w[0][0])} s (limit 0.025), all frames compared")
        say("order", not c["shift"], "every frame in its place" if not c["shift"] else f"the picture is {c['shift']} frame(s) out of step")
    odd, text = judge_jumps(group_jumps(c["jumps"], rate), rate, jump_ok)
    say("jumps", not odd, text)
    if a:
        say("sound", abs(a["seconds"] - secs) < .1 and a["peak"] > .001, f"{a['seconds']} s of sound for {secs:.2f} s of picture, peak {a['peak']}")
        say("loudness", a["clipped"] < 3, "not clipped" if a["clipped"] < 3 else f"{a['clipped']} clipped samples: turn it down")
        gaps = [g for g in a["quiet"] if not any(p - .1 <= g[0] and g[1] <= q + .1 for p, q in silence_ok)]; say("silence", not gaps, "no unexpected gap" if not gaps else "silent from " + ", ".join(f"{p} to {q} s" for p, q in gaps))
        if sound: say("timing", abs(a["offset_ms"]) < 25 and a["match"] > .9, f"{a['offset_ms']} ms from the mix, match {a['match']}")
        for t, got in a["hits"]: say("hit", got is not None and abs(got - t) <= .08, f"wanted {t} s, sound rises at {got} s" if got is not None else f"no clear rise in the sound near {t} s")
    print(("FAILED: " + ", ".join(bad) if bad else "all checks passed") + f" ({time.time() - t0:.0f} s)"); return bad


def join(frames, out, fps, sound=None, replace=False, **allow):
    out = Path(out).resolve(); fs = frame_list(frames)
    if out.suffix.lower() != ".mp4": raise Stop("refused: the output must end in .mp4")
    if out.exists() and not replace: raise Stop(f"refused: {out} is already there. Choose another name, or pass --replace")
    if sound and not Path(sound).is_file(): raise Stop(f"no sound at {sound}")
    out.parent.mkdir(parents=True, exist_ok=True); new = out.with_name(f".{out.stem}.new.mp4")
    try:
        run({"do": "encode", "frames": str(Path(frames).resolve()), "files": fs, "fps": fps, "sound": str(Path(sound).resolve()) if sound else None, "out": str(new)})
        if check(new, frames, sound, fps, label=out.name, **allow): kept = out.with_name(f"{out.stem}.failed.mp4"); new.replace(kept); raise Stop(f"not delivered; the failed video is {kept}", 1)
        new.replace(out); print(f"saved {out} ({out.stat().st_size // 1024} KB)")
    finally: new.unlink(missing_ok=True)


# ---------- self-test: one good video, then one fault at a time ----------

MAKE = r'''
import bpy, sys, os, wave, numpy as np
d = sys.argv[-1]; W, H, N, R = 320, 180, 90, 48000; yy, xx = np.mgrid[0:H, 0:W]
def frames(name, edit=lambda k, a: a, skip=(), w=W):
    os.makedirs(f"{d}/{name}")
    for k in range(N):
        if k in skip: continue
        a = np.ones((H, w, 4), np.float32); a[..., 0] = .75; a[..., 1] = .55; a[..., 2] = .15; x = 20 + 2.6 * k
        a[(yy[:, :w] - 90) ** 2 + (xx[:, :w] - x) ** 2 < 900, :3] = (.1, .16, .28); a = edit(k, a)
        i = bpy.data.images.new("f", w, H); i.colorspace_settings.name = "sRGB"; i.pixels.foreach_set(a.ravel()); i.filepath_raw = f"{d}/{name}/{k:04d}.png"; i.file_format = "PNG"; i.save(); bpy.data.images.remove(i)
def white(k, a):
    if k == 40: a[..., :3] = 1
    return a
def many(k, a):
    if k % 10 == 5: a[..., :3] = 1
    return a
def flicker(k, a):
    if k in (40, 41): a[..., :3] *= .95
    return a
def dark(k, a): a[..., :3] *= .8; return a
def cut(k, a):
    if k >= 30: a[..., :3] = 1 - a[..., :3]
    return a
frames("good"); frames("cut", cut); frames("white", white); frames("many", many); frames("flicker", flicker); frames("dark", dark); frames("gap", skip=(30,)); frames("late", lambda k, a: np.roll(a, -8, 1))
t = np.arange(int(1.5 * R)) / R; rng = np.random.default_rng(1); base = .1 * np.sin(2 * np.pi * (220 + 60 * t) * t) + .01 * rng.standard_normal(len(t)); hit = np.where(t > .75, .5 * np.exp(-(t - .75) * 6), 0) * rng.standard_normal(len(t)) * .5
def wav(name, x):
    v = wave.open(f"{d}/{name}.wav", "wb"); v.setnchannels(2); v.setsampwidth(2); v.setframerate(R); v.writeframes((np.repeat(np.clip(x, -1, 1)[:, None], 2, 1) * 32767).astype(np.int16).tobytes()); v.close()
g = base + hit; g *= .8 / np.abs(g).max(); wav("good", g); wav("late", np.concatenate([np.zeros(9600), g])[:len(g)]); wav("short", g[:R]); wav("loud", g * 4); h = g.copy(); h[int(.05 * R):int(.65 * R)] = 0; wav("hole", h)
'''


def self_test():
    t0 = time.time(); fails = []; me = [sys.executable, str(Path(__file__).resolve())]
    with tempfile.TemporaryDirectory(prefix="video-test-") as d:
        p = subprocess.run([blender(), "-b", "--factory-startup", "--python-exit-code", "1", "--python-expr", MAKE, "--", d], capture_output=True, text=True, env=ENV)
        if p.returncode: raise Stop("could not make the test frames:\n" + (p.stdout + p.stderr)[-1500:], 1)
        g, s = f"{d}/good", f"{d}/good.wav"; J = lambda fr, out, *x: ["join", f"{d}/{fr}", f"{d}/{out}.mp4", "--fps", "60", *x]
        def case(name, args, code, words=""):
            p = subprocess.run([*me, *args], capture_output=True, text=True, env=ENV); text = p.stdout + p.stderr
            ok = p.returncode == code and all(w in text for w in words.split("|")); print(f"{'ok ' if ok else 'BAD'} {name}", flush=True)
            if not ok: fails.append(name); print(f"    wanted exit {code} and {words!r}; got exit {p.returncode}\n    " + text.strip().replace("\n", "\n    ")[-1200:])
        case("a good video with sound passes and is saved", J("good", "a", "--sound", s, "--hit", "0.75"), 0, "all checks passed|saved")
        first = [("a video without sound passes", J("good", "b"), 0, "all checks passed"),
                 ("an existing video is not overwritten", J("good", "a"), 2, "already there"),
                 ("a missing frame is refused", J("gap", "c"), 2, "1 frames are missing, first 30"),
                 ("one white frame fails, and is not delivered", J("white", "e"), 1, "jumps    FAIL|0.67 s|not delivered"),
                 ("the same white frame passes when expected", J("white", "f", "--jump-ok", "0.67"), 0, "1 expected, 0 unexpected"),
                 ("a time may start with a point", J("white", "l", "--jump-ok", ".6-.7"), 0, "1 expected, 0 unexpected"),
                 ("every jump is listed, however many", J("many", "m"), 1, "0 expected, 9 unexpected|(frame 5,|(frame 45,|(frame 75,|(frame 85,"),
                 ("an allowed time with no jump warns", J("good", "n", "--jump-ok", "1.2"), 0, "WARN  1 allowed time(s) match no jump|1.2|all checks passed"),
                 ("a used allowance does not warn, and its jump is named", J("white", "o", "--jump-ok", "0.6-0.7"), 0, "allowed: 0.67 s"),
                 ("a long allowance without a reason is refused", J("white", "p", "--jump-ok", "0.2-1.4"), 2, "covers 1.2 s"),
                 ("a long allowance with a reason passes", J("white", "q", "--jump-ok", "0.2-1.4=lightning"), 0, "1 expected, 0 unexpected"),
                 ("an allowance that runs backwards is refused", J("white", "r", "--jump-ok", "0.7-0.6"), 2, "ends before it starts"),
                 ("jumps finds a white frame and draws it", ["jumps", f"{d}/white", "--fps", "60", "--sheets", f"{d}/sheets"], 1, "1 unexpected|frame 40,|sheets/jumps-1.png|--jump-ok 0.67"),
                 ("jumps finds a jump where its three parts meet", ["jumps", f"{d}/cut", "--fps", "60", "--sheets", f"{d}/sheets2"], 1, "1 unexpected|frame 30,"),
                 ("jumps passes a clean clip", ["jumps", f"{d}/good", "--fps", "60"], 0, "0 expected, 0 unexpected"),
                 ("jumps refuses missing frames", ["jumps", f"{d}/gap", "--fps", "60"], 2, "1 frames are missing"),
                 ("a faint two-frame flicker fails", J("flicker", "g"), 1, "jumps    FAIL|0.67 s"),
                 ("wrong colours fail", ["check", f"{d}/a.mp4", "--frames", f"{d}/dark"], 1, "colour   FAIL"),
                 ("a picture three frames out of step fails", ["check", f"{d}/a.mp4", "--frames", f"{d}/late"], 1, "order    FAIL"),
                 ("sound 0.2 s late fails", ["check", f"{d}/a.mp4", "--sound", f"{d}/late.wav"], 1, "timing   FAIL|-200"),
                 ("a hit at the wrong moment fails", ["check", f"{d}/a.mp4", "--hit", "1.0"], 1, "hit      FAIL|rises at 0.7"),
                 ("sound that stops early fails", J("good", "h", "--sound", f"{d}/short.wav"), 1, "silence  FAIL"),
                 ("clipped sound fails", J("good", "i", "--sound", f"{d}/loud.wav"), 1, "loudness FAIL"),
                 ("a silent hole fails", J("good", "j", "--sound", f"{d}/hole.wav"), 1, "silence  FAIL"),
                 ("the same hole passes when expected", J("good", "k", "--sound", f"{d}/hole.wav", "--silence-ok", "0-0.7"), 0, "all checks passed"),
                 ("asking for sound in a silent video fails", ["check", f"{d}/b.mp4", "--sound", s], 1, "sound    FAIL")]
        with cf.ThreadPoolExecutor(3) as pool: list(pool.map(lambda c: case(*c), first[:-1]))
        case(*first[-1])
        if not Path(f"{d}/sheets/jumps-1.png").is_file(): fails.append("jumps drew no sheet")
        if Path(f"{d}/e.mp4").exists(): fails.append("a failed video took the delivered name")
        if list(Path(d).glob(".*.mp4")): fails.append("a hidden file was left behind")
    print(f"{'SELF-TEST FAILED: ' + '; '.join(fails) if fails else 'self-test passed'} ({time.time() - t0:.0f} s)"); return 1 if fails else 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("--self-test", action="store_true"); s = p.add_subparsers(dest="cmd")
    a = s.add_parser("join"); a.add_argument("frames"); a.add_argument("out"); a.add_argument("--fps", type=int, required=True); a.add_argument("--replace", action="store_true")
    b = s.add_parser("check"); b.add_argument("video"); b.add_argument("--frames"); b.add_argument("--fps", type=float)
    c = s.add_parser("jumps")
    c.add_argument("frames")
    c.add_argument("--fps", type=float, required=True)
    c.add_argument("--jump-ok", nargs="+", default=[])
    c.add_argument("--sheets")
    for q in (a, b): q.add_argument("--sound"); [q.add_argument(x, nargs="+", default=[]) for x in ("--jump-ok", "--silence-ok", "--hit")]
    o = p.parse_args()
    try:
        if o.self_test: return self_test()
        if not o.cmd: p.print_help(); return 2
        if o.cmd == "jumps": return 1 if jumps(o.frames, o.fps, jump_spans(o.jump_ok), o.sheets) else 0
        allow = {"jump_ok": jump_spans(o.jump_ok), "silence_ok": spans(o.silence_ok), "hits": spans(o.hit)}
        if o.cmd == "join": join(o.frames, o.out, o.fps, o.sound, o.replace, **allow); return 0
        return 1 if check(o.video, o.frames, o.sound, o.fps, **allow) else 0
    except Stop as e:
        print(e, file=sys.stderr); return e.code


if __name__ == "__main__":
    if "@@job" in sys.argv: print("\n@@RESULT " + json.dumps(worker(json.loads(sys.argv[-1]))), flush=True)
    else: sys.exit(main())
