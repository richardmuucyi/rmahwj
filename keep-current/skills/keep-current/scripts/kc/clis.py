"""Command-line tools: the ones a package manager installed, and the ones listed under clis in sources.json."""
import json
import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .common import Problem, can_run, claude_dir, fetch_json, find_version, is_newer, read_json, run, version_key

BREW = {"HOMEBREW_NO_AUTO_UPDATE": "1", "HOMEBREW_NO_INSTALL_CLEANUP": "1", "HOMEBREW_NO_ENV_HINTS": "1"}


def item(kind, name, have, latest, **more):
    return dict({"kind": "cli", "id": "%s:%s" % (kind, name) if kind else name, "have": have, "latest": latest,
                 "state": "behind" if latest and latest != have else "current"}, **more)


def current(kind, have, stale):
    """What a manager installed and did not call outdated."""
    seen = {i["id"] for i in stale}
    return [item(kind, n, v, v) for n, v in have.items() if "%s:%s" % (kind, n) not in seen]


def as_json(r, what):
    try:
        return json.loads(r.out or "{}")
    except ValueError:
        raise Problem("%s: %s" % (what, r.why()))


# ---- package managers: installed versions, and what is behind --------------------------------------------------------

def brew_have():
    out = {}
    for l in run(["brew", "list", "--formula", "--versions"], env=BREW).out.splitlines():
        p = l.split()
        if len(p) > 1:
            out[p[0]] = max(p[1:], key=lambda v: version_key(v) or ((0,), 0, (), 0))
    return out


def brew_check():
    r = run(["brew", "update", "--quiet"], timeout=180)
    stale = [] if r.ok else ["brew update: %s. Compared with the older index." % r.why()]
    r = run(["brew", "outdated", "--json=v2", "--greedy"], env=BREW, timeout=90)
    if not r.ok and not r.out.strip():
        raise Problem("brew outdated: %s" % r.why())
    d, out = as_json(r, "brew outdated"), []
    for f in d.get("formulae", []):
        x = item("brew", f["name"], f["installed_versions"][-1], f["current_version"])
        out.append(dict(x, state="held", note="pinned in Homebrew") if f.get("pinned") else x)
    out += current("brew", brew_have(), out)
    for c in d.get("casks", []):
        have = c["installed_versions"]
        out.append(item("cask", c["name"], have[-1] if isinstance(have, list) else have, c["current_version"], state="app"))
    return out, stale


def npm_have():
    d = as_json(run(["npm", "ls", "-g", "--depth=0", "--json"]), "npm ls")
    return {n: v.get("version") for n, v in d.get("dependencies", {}).items()}


def npm_check():
    # npm outdated exits 1 when something is outdated, so its answer decides, not its exit code.
    d = as_json(run(["npm", "outdated", "-g", "--json"], timeout=90), "npm outdated")
    if "error" in d:
        raise Problem("npm outdated: %s" % (d["error"].get("summary") or d["error"]))
    out = [item("npm", n, v.get("current"), v.get("latest")) for n, v in d.items() if v.get("current")]
    return out + current("npm", npm_have(), out), []


def uv_have():
    return dict(re.findall(r"^(\S+) v(\S+)", run(["uv", "tool", "list"]).out, re.M))


def pipx_have():
    d = as_json(run(["pipx", "list", "--json"]), "pipx list")
    return {n: v["metadata"]["main_package"]["package_version"] for n, v in d.get("venvs", {}).items()}


def pypi_check(kind, have):
    out = []
    for n, v in have.items():
        latest = fetch_json("https://pypi.org/pypi/%s/json" % n)["info"]["version"]
        out.append(item(kind, n, v, latest if is_newer(latest, v) else v))
    return out, []


def cargo_have():
    f = Path(os.environ.get("CARGO_HOME") or Path.home() / ".cargo") / ".crates.toml"
    text = f.read_text(encoding="utf-8") if f.exists() else ""
    return dict(re.findall(r'^"(\S+) (\S+) \(registry\+', text, re.M))


def cargo_check():
    out = []
    for n, v in cargo_have().items():
        latest = fetch_json("https://crates.io/api/v1/crates/" + n)["crate"].get("max_stable_version")
        out.append(item("cargo", n, v, latest if is_newer(latest, v) else v))
    return out, []


MANAGERS = {
    "brew": (brew_have, brew_check, lambda n: ["brew", "upgrade", "--formula", n], lambda n, v: None),
    "npm": (npm_have, npm_check, lambda n: ["npm", "install", "-g", n + "@latest"],
            lambda n, v: "npm install -g %s@%s" % (n, v)),
    "uv": (uv_have, lambda: pypi_check("uv", uv_have()), lambda n: ["uv", "tool", "upgrade", n],
           lambda n, v: "uv tool install %s==%s" % (n, v)),
    "pipx": (pipx_have, lambda: pypi_check("pipx", pipx_have()), lambda n: ["pipx", "upgrade", n],
             lambda n, v: "pipx install --force %s==%s" % (n, v)),
    "cargo": (cargo_have, cargo_check, lambda n: ["cargo", "install", n],
              lambda n, v: "cargo install %s --version %s" % (n, v)),
}


# ---- tools listed in sources.json, and Claude Code itself ------------------------------------------------------------

def claude_entry():
    channel = (read_json(claude_dir() / "settings.json", {}) or {}).get("autoUpdatesChannel") or "latest"
    return {"version": ["claude", "--version"], "update": ["claude", "update"],
            "latest": {"npm": "@anthropic-ai/claude-code", "tag": channel}}


def listed(config):
    return dict({"claude": claude_entry()} if shutil.which("claude") else {}, **config["clis"])


def argv_of(entry, key):
    v = entry.get(key)
    if v is not None and not (isinstance(v, list) and v and all(isinstance(x, str) for x in v)):
        raise Problem("%s must be a list of words, such as [\"tool\", \"--version\"]" % key)
    return v


def own_version(name, entry):
    r = run(argv_of(entry, "version") or [name, "--version"], timeout=30, env=entry.get("env"))
    return find_version(r.out) or find_version(r.err), r


def newest(entry):
    """The newest published version, or None when the entry does not say where to look."""
    src = entry.get("latest") or {}
    if src.get("github"):
        r = run(["git", "ls-remote", "--tags", "--refs", "https://github.com/%s" % src["github"]], timeout=40,
                env={"GIT_TERMINAL_PROMPT": "0"})
        if not r.ok:
            raise Problem(r.why())
        tags = [t for t in re.findall(r"refs/tags/(\S+)", r.out) if re.match(r"^\D{0,20}\d+(\.\d+)+$", t)]
        return find_version(max(tags, key=version_key)) if tags else None
    if src.get("npm"):
        d = fetch_json("https://registry.npmjs.org/-/package/%s/dist-tags" % src["npm"].replace("/", "%2f"))
        return d.get(src.get("tag") or "latest")
    if src.get("command"):
        r = run(argv_of(src, "command"), timeout=60, env=entry.get("env"))
        if not r.ok:
            raise Problem(r.why())
        m = re.search(src["pattern"], r.out + r.err) if src.get("pattern") else None
        return (m.group(1) if m.groups() else m.group(0)) if m else None if src.get("pattern") else find_version(r.out)
    return None


def check_own(name, entry):
    base = {"kind": "cli", "id": name}
    try:
        have, r = own_version(name, entry)
        if entry.get("hold"):
            return dict(base, have=have, state="held", note=entry["hold"])
        if not have:
            return dict(base, state="error", note="does not say its version: " + r.why())
        base["have"], latest = have, newest(entry)
        how = entry.get("how")
        if latest is None:
            return dict(base, state="maybe", note=how or "only its own updater knows (%s)" % " ".join(entry.get("update") or ["none"]))
        if is_newer(latest, have):
            return dict(base, latest=latest, state="behind", by_hand=not entry.get("update"), note=how or "")
        return dict(base, state="current")
    except Problem as e:
        return dict(base, state="error", note=str(e))


# ---- everything together --------------------------------------------------------------------------------------------

def strays(config):
    """Programs in the usual personal folders that nothing above accounts for."""
    known = set(listed(config)) | set(cargo_have()) | {"uv", "uvx", "env"}
    ours = [str(Path.home() / p) for p in (".local/share/uv", ".local/share/pipx", ".local/pipx")]
    out = []
    for d in (Path.home() / ".local" / "bin", Path.home() / "bin", Path.home() / ".cargo" / "bin"):
        for p in sorted(d.iterdir()) if d.is_dir() else []:
            real = os.path.realpath(str(p))
            if (p.stem in known or p.name in known or p.is_dir() or not can_run(p) or p.name.startswith(".")
                    or re.search(r"\.(previous|old|bak|orig)$|^python\d", p.name) or any(real.startswith(o) for o in ours)):
                continue
            known.add(p.name)
            out.append(p.name)
    return out


def check(config):
    items, notes, jobs = [], [], {}
    with ThreadPoolExecutor(8) as pool:
        for m, (_, look, _, _) in MANAGERS.items():
            if m == "cargo" or shutil.which(m):
                jobs[m] = pool.submit(look)
        own = [pool.submit(check_own, n, e) for n, e in listed(config).items() if ":" not in n]
        for m, j in jobs.items():
            try:
                found, said = j.result()
                items += found
                notes += said
            except (Problem, KeyError, TypeError) as e:
                items.append({"kind": "cli", "id": m, "state": "error", "note": str(e) or type(e).__name__})
        items += [j.result() for j in own]
    items += [{"kind": "cli", "id": n, "state": "unknown", "note": "no package manager or source recorded"}
              for n in strays(config)]
    return items, notes


def snapshot(config):
    """{id: version} of every tool, to see what an update did to the others."""
    out = {}
    with ThreadPoolExecutor(8) as pool:
        jobs = {m: pool.submit(have) for m, (have, _, _, _) in MANAGERS.items() if m == "cargo" or shutil.which(m)}
        own = {n: pool.submit(own_version, n, e) for n, e in listed(config).items() if ":" not in n}
        for m, j in jobs.items():
            try:
                out.update({"%s:%s" % (m, n): v for n, v in j.result().items()})
            except Problem:
                out[m] = None
        out.update({n: j.result()[0] for n, j in own.items()})
    return out


def side_effects(before, after, asked):
    """Tools that went backwards, vanished or stopped answering while others were updated."""
    out = []
    for i, v in sorted(before.items()):
        w = after.get(i)
        if not v or v == w:
            continue
        kind, _, name = i.partition(":")
        if w is None:
            out.append({"id": i, "what": "%s is gone or no longer answers (it was %s)" % (i, v)})
        elif is_newer(v, w):
            out.append({"id": i, "what": "%s went back from %s to %s" % (i, v, w)})
        else:
            continue
        fix = MANAGERS[kind][3](name, v) if name and kind in MANAGERS else None
        if fix:
            out[-1]["fix"] = fix
    return out


def starts(ident, config):
    """None when the updated tool starts, or the reason why not."""
    kind, _, name = ident.partition(":")
    if not name:
        entry = listed(config).get(kind, {})
        argv, env = argv_of(entry, "version") or [kind, "--version"], entry.get("env")
    elif shutil.which(name):
        argv, env = [name, "--version"], None
    else:
        return None
    r = run(argv, timeout=30, env=env)
    # Many tools have no --version and exit 1 or 2. Not being able to start at all looks different; on Windows a crash
    # or a missing DLL is 0xC0000000 or more, and 9009 a command that was not found. An exit code of -1 is 0xFFFFFFFF there.
    return r.why() if r.code < 0 or r.code in (126, 127, 134, 137, 139, 9009) or 0xC0000000 <= r.code < 0xF0000000 else None


def update(x, config):
    kind, _, name = x["id"].partition(":")
    if kind == "cask" and name:
        r = run(["brew", "upgrade", "--cask", "--greedy", name], env=BREW, timeout=900)
    elif name:
        r = run(MANAGERS[kind][2](name), env=BREW if kind == "brew" else None, timeout=900)
    else:
        entry = listed(config).get(kind, {})
        argv = argv_of(entry, "update")
        if not argv:
            return False, "by hand: " + (entry.get("how") or "no update command is recorded")
        r = run(argv, env=entry.get("env"), timeout=600)
    return r.ok, "" if r.ok else r.why()
