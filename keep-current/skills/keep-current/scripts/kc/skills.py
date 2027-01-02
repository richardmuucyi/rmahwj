"""Loose skills: folders in ~/.claude/skills that no plugin manager updates.

Every decision compares three versions of a file:
  original  the source text the installed copy started from (kept in <home>/pristine)
  yours     the file as installed now
  new       the file at the source today
"""
import ast
import datetime
import difflib
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from .common import (WINDOWS, Problem, claude_dir, delete, find_version, home, is_link, load_config, read_json, remove, replace,
                     run, skills_dir, write_bytes, write_json)
from .gitsrc import Repo, blob_id

SKIP = {".git", "node_modules", "__pycache__", ".venv", ".pytest_cache", ".DS_Store"}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# Signs Windows cannot hold, an end it drops, its devices, and the short form under which it also knows a longer name.
NOT_ON_WINDOWS = re.compile(r'[<>:"|?*\\\x00-\x1f]|[. ]$|^(con|prn|aux|nul|com\d|lpt\d)$|^[^.]{1,6}~\d{1,6}(\.[^.]{0,3})?$', re.I)
MARK = re.compile(rb"^(<{7} yours|\|{7} original|>{7} new)", re.M)
CHANGES = ("replace", "add", "remove", "merge", "conflict")


class Tree:
    """The files of one version of a skill. Names in `closed` were not read, and are never touched."""

    def __init__(self, files=None, closed=()):
        self.files, self.closed, self.left_out = files or {}, set(closed), []

    def covers(self, name):
        return not any(name == c or name.startswith(c + "/") for c in self.closed)

    def digest(self):
        h = hashlib.sha256()
        for n in sorted(self.files):
            data, x = self.files[n]
            # Windows has no such mark on a file: it would read back as set, and a copy would not equal what was written.
            h.update(b"%d %d %s\0" % (len(data), bool(x) and not WINDOWS, n.encode()) + data)
        return h.hexdigest()


def ignored(name, extra):
    return any(p in SKIP or p in extra for p in name.split("/"))


def unsafe(name):
    """A file name that leaves the skill's folder, or that Windows would take for another name or cannot hold."""
    parts = name.split("/")
    return ".." in parts or "" in parts or WINDOWS and any(NOT_ON_WINDOWS.search(p) for p in parts)


def read_dir(root, extra=()):
    """Read a skill folder. Links, unreadable files and ignored names are left closed."""
    root, t = Path(root), Tree()
    if root.is_file():
        return Tree({"SKILL.md": (root.read_bytes(), False)})

    def closed(p):
        t.closed.add(Path(p).relative_to(root).as_posix())

    for d, dirs, names in os.walk(str(root), onerror=lambda e: closed(e.filename)):
        for x in list(dirs):
            p = Path(d) / x
            if x in SKIP or x in extra or is_link(p):
                dirs.remove(x)
                closed(p)
        for x in names:
            p = Path(d) / x
            if x in SKIP or x in extra or is_link(p):
                closed(p)
                continue
            try:
                t.files[p.relative_to(root).as_posix()] = (p.read_bytes(), os.access(str(p), os.X_OK))
            except OSError:
                closed(p)
    return t


def write_dir(root, tree):
    """Make a folder hold exactly these files. It is built beside the old one, which stays whole if that fails."""
    root = Path(root)
    part, old = root.with_name("." + root.name + ".part"), root.with_name("." + root.name + ".old")
    remove(part)
    part.mkdir(parents=True)
    try:
        for n, (data, x) in tree.files.items():
            if os.path.lexists(str(part / n)):
                raise Problem("%s is a second name for a file that this disk has already" % n)
            write_bytes(part / n, data, x)
        if root.exists():
            remove(old)
            replace(root, old)
        replace(part, root)
    except BaseException:
        if not root.exists() and old.exists():
            replace(old, root)
        remove(part)
        raise
    remove(old)


def installed():
    """{name: folder} of loose skills; {name: target} of linked ones, which another tool manages."""
    own, linked = {}, {}
    if skills_dir().is_dir():
        for p in sorted(skills_dir().iterdir()):
            if p.name.startswith(".") or not (p / "SKILL.md").exists():
                continue
            if is_link(p):
                linked[p.name] = os.path.realpath(str(p))
            else:
                own[p.name] = p
    return own, linked


def folder_of(name):
    if not NAME.match(name or ""):
        raise Problem("%r is not a skill name" % (name,))
    p = skills_dir() / name
    if is_link(p):
        raise Problem("%s is a link to %s; update it with the tool that made the link" % (name, os.path.realpath(str(p))))
    if not (p / "SKILL.md").exists():
        raise Problem("no loose skill named %s in %s" % (name, skills_dir()))
    return p


def pristine_dir(name):
    return home() / "pristine" / name


def staged_dir(name):
    return home() / "staged" / name


# ---- where a skill comes from -------------------------------------------------------------------------------------

def ref_of(entry, config):
    """The ref to follow. `v{tool}` follows the installed version of a command-line tool listed under clis."""
    ref = entry.get("ref")
    m = re.search(r"\{([^}]+)\}", ref or "")
    if not m:
        return ref
    argv = (config["clis"].get(m.group(1)) or {}).get("version") or [m.group(1), "--version"]
    r = run(argv, timeout=30)
    v = find_version(r.out) or find_version(r.err)
    if not v:
        raise Problem("ref %s needs the version of %s, which did not answer" % (ref, m.group(1)))
    return ref.replace(m.group(0), v)


def new_tree(entry, config):
    """The source's current version of a skill, with a label that says which one it is."""
    extra = set(config["ignore"])
    if entry.get("folder"):
        p = Path(entry["folder"]).expanduser()
        if not p.exists():
            raise Problem("source folder %s is missing" % p)
        return read_dir(p, extra), "folder"
    repo = Repo.get(entry["repo"]).refresh()
    commit = repo.resolve(ref_of(entry, config))
    listed = repo.tree(commit, entry.get("path", ""))
    keep, closed, left_out = {}, set(), []
    for n, (mode, oid) in listed.items():
        # A link or submodule could point outside the skill, so it is left out.
        if mode in ("120000", "160000") or ignored(n, extra) or unsafe(n):
            closed.add(n)
            if unsafe(n):
                left_out.append(n)
        else:
            keep[n] = (mode, oid)
    data = repo.blobs(o for _, o in keep.values())
    new = Tree({n: (data[o], m == "100755") for n, (m, o) in keep.items()}, closed)
    new.left_out = left_out
    return new, commit[:12]


# ---- what is not an edit: capitals in names, and line endings -------------------------------------------------------

def same_names(folder, yours, tree):
    """The tree with the installed copy's spelling of its names, where the disk takes Notes.md and notes.md for one file."""
    other = Path(folder) / "skill.md"
    if not (other.exists() and os.path.samefile(str(other), str(Path(folder) / "SKILL.md"))):
        return tree
    spelled = {}
    for n in sorted(yours.files) + sorted(yours.closed):
        parts = n.split("/")
        for i in range(len(parts)):
            p = "/".join(parts[:i + 1])
            spelled.setdefault(p.lower(), p)
    out, seen = Tree({}, tree.closed), {}
    for n, f in tree.files.items():
        twin = seen.setdefault(n.lower(), n)
        if twin != n:
            raise Problem("its source holds both %s and %s, which this disk takes for one file" % (twin, n))
        parts, name = n.split("/"), n
        for i in range(len(parts), 0, -1):
            p = "/".join(parts[:i])
            if p.lower() in spelled:
                name = spelled[p.lower()] + n[len(p):]
                break
        out.files[name] = f
    return out


def is_crlf(data):
    """True for text whose every line ends in CRLF, as git on Windows writes what the source keeps with LF."""
    return b"\0" not in data and 0 < data.count(b"\n") == data.count(b"\r\n")


def to_lf(data):
    return data.replace(b"\r\n", b"\n")


def same_endings(yours, original, new):
    """The source's two versions with the line endings of the installed files, since other endings are not an edit.
    When the source itself had CRLF and changed to LF, that is its change, and it stays one."""
    original, new = Tree(dict(original.files), original.closed), Tree(dict(new.files), new.closed)
    for n in set(original.files) | set(new.files):
        was = original.files[n][0] if n in original.files else b""
        if n in yours.files and is_crlf(yours.files[n][0]):
            for t in (original, new):
                if n in t.files and not is_crlf(was):
                    data, x = t.files[n]
                    if b"\r" not in data and b"\0" not in data:
                        t.files[n] = (data.replace(b"\n", b"\r\n"), x)
        elif is_crlf(was) and n in yours.files and b"\r" not in yours.files[n][0] and n in new.files and not is_crlf(new.files[n][0]):
            original.files[n] = (to_lf(was), original.files[n][1])
    return original, new


def as_source(yours, source):
    """The installed files as the text they started from: with LF where the source has LF."""
    return Tree({n: (to_lf(d) if is_crlf(d) and n in source.files and not is_crlf(source.files[n][0]) else d, x)
                 for n, (d, x) in yours.files.items()})


def fit(folder, yours, original, new):
    """The source's two versions in the installed copy's spelling of names and line endings."""
    return same_endings(yours, same_names(folder, yours, original), same_names(folder, yours, new))


# ---- three-way comparison -----------------------------------------------------------------------------------------

def merge3(yours, original, new):
    """(merged bytes, number of conflicts). Not for binary files."""
    with tempfile.TemporaryDirectory() as d:
        names = []
        for n, data in (("yours", yours), ("original", original), ("new", new)):
            p = os.path.join(d, n)
            with open(p, "wb") as f:
                f.write(data)
            names.append(p)
        r = run(["git", "merge-file", "-p", "--diff3", "-L", "yours", "-L", "original", "-L", "new"] + names, binary=True)
    if r.code >= 128 or r.code == 127 and not r.out:
        raise Problem("git merge-file: %s" % r.err.strip())
    return r.out, r.code


def compare(original, yours, new):
    """{file: action} and the resulting tree. Your edits always survive, or the file is a conflict."""
    acts, result = {}, Tree({}, yours.closed)
    for n in sorted(set(original.files) | set(yours.files) | set(new.files)):
        if not yours.covers(n) or not new.covers(n):
            if n in yours.files:
                result.files[n] = yours.files[n]
            acts[n] = "closed"
            continue
        o, y, w = original.files.get(n), yours.files.get(n), new.files.get(n)
        od, yd, wd = (x and x[0] for x in (o, y, w))
        if y is None and w is None:
            continue
        if y is None:
            if o is None:
                acts[n], result.files[n] = "add", w
            else:
                acts[n] = "you deleted" if od == wd else "you deleted, source changed"
            continue
        result.files[n] = y
        if w is None:
            if o is None:
                acts[n] = "only yours"
            elif od == yd:
                acts[n] = "remove"
                del result.files[n]
            else:
                acts[n] = "yours, source dropped it"
        elif yd == wd:
            acts[n] = "same"
        elif o is not None and od == wd:
            acts[n] = "your edit"
        elif o is not None and od == yd:
            acts[n], result.files[n] = "replace", w
        elif b"\0" in yd + wd + (od or b""):
            acts[n] = "binary conflict"
        else:
            merged, clashes = merge3(yd, od or b"", wd)
            acts[n], result.files[n] = ("conflict" if clashes else "merge"), (merged, w[1])
    return acts, result


def state_of(acts):
    kinds = set(acts.values())
    if kinds & {"conflict", "binary conflict"}:
        return "conflict"
    if "merge" in kinds:
        return "merge"
    if kinds & {"replace", "add", "remove"}:
        return "behind"
    return "current"


def is_edited(acts):
    return bool(set(acts.values()) & {"your edit", "merge", "conflict", "binary conflict", "you deleted", "only yours",
                                      "you deleted, source changed", "yours, source dropped it"})


def line_change(old, new):
    """(lines added, lines removed) over all text files."""
    plus = minus = 0
    for n in set(old.files) | set(new.files):
        a, b = old.files.get(n, (b"",))[0], new.files.get(n, (b"",))[0]
        if a != b and b"\0" not in a + b:
            for l in difflib.unified_diff(a.decode("utf-8", "replace").splitlines(),
                                          b.decode("utf-8", "replace").splitlines(), n=0, lineterm=""):
                if l[:1] == "+" and l[:3] != "+++":
                    plus += 1
                elif l[:1] == "-" and l[:3] != "---":
                    minus += 1
    return plus, minus


def look(name, config):
    """Compare one skill with its source. Raises Problem when that cannot be done."""
    entry = config["skills"][name]
    yours = read_dir(folder_of(name), set(config["ignore"]))
    if not pristine_dir(name).is_dir():
        raise Problem("%s: no record of the text it started from; run trace again with --save" % name)
    source, at = new_tree(entry, config)
    original, new = fit(folder_of(name), yours, read_dir(pristine_dir(name)), source)
    acts, result = compare(original, yours, new)
    return {"name": name, "source": source, "original": original, "yours": yours, "new": new, "at": at, "acts": acts, "result": result}


def lines_of(r):
    """Lines added and removed. A conflict's result holds both versions and the marks, so there it is what the source changed."""
    return line_change(r["original"], r["new"]) if state_of(r["acts"]) == "conflict" else line_change(r["yours"], r["result"])


def much_shorter(yours, plus, minus):
    return minus - plus > max(40, 0.3 * sum(d.count(b"\n") for d, _ in yours.files.values()))


def still_good(name, r):
    """The plan of a staged copy that someone has worked on since it was built, if it still fits both sides."""
    plan = read_json(staged_dir(name) / "plan.json", None)
    if plan and plan["live"] == r["yours"].digest() and plan.get("new") == r["new"].digest() \
            and plan.get("built") != read_dir(staged_dir(name) / "result").digest():
        return plan
    return None


def check_one(name, config):
    entry = config["skills"].get(name)
    base = {"kind": "skill", "id": name}
    if entry is None:
        return dict(base, state="unknown", note="no source recorded")
    if entry.get("own"):
        return dict(base, state="yours", note=entry.get("note", ""))
    if entry.get("hold"):
        return dict(base, state="held", note=entry["hold"])
    try:
        r = look(name, config)
    except Problem as e:
        return dict(base, state="error", note=str(e))
    state, notes, skip = state_of(r["acts"]), [], entry.get("skip") or {}
    plus, minus = line_change(r["yours"], r["result"])
    if state != "current" and skip.get("version") == r["source"].digest():
        return dict(base, state="skipped", at=r["at"], note=skip.get("why", ""))
    if state != "current":
        notes.append("+%d -%d lines" % lines_of(r))
        kept = still_good(name, r)
        if state == "conflict" and kept and not kept["undecided"] and not problems_in(read_dir(staged_dir(name) / "result"))[0]:
            return dict(base, state="merge", edited=True, at=r["at"], note="conflict settled in the staged copy, ready to apply")
        clash = [n for n, a in r["acts"].items() if "conflict" in a]
        if clash:
            notes.append("both changed: " + ", ".join(clash))
        elif state == "behind" and is_edited(r["acts"]):
            notes.append("your edits stay")
        if much_shorter(r["yours"], plus, minus):
            notes.append("MUCH SHORTER than your copy")
        risks = risky_lines(r["yours"], r["result"])
        if risks:
            notes.append("%d lines to READ (%s)" % (len(risks), ", ".join(sorted({h for x in risks for h in x[2]}))))
        if skip:
            notes.append("you skipped the version before this one: " + skip.get("why", ""))
    return dict(base, state=state, edited=is_edited(r["acts"]), at=r["at"], note="; ".join(notes))


# ---- finding the source of a skill ----------------------------------------------------------------------------------

def similarity(a, b):
    return difflib.SequenceMatcher(None, a.splitlines(), b.splitlines(), autojunk=False).ratio()


def best_path(repo, commit, name, yours):
    """The skill's folder in a repo. A repo may hold several of one name, such as a copy in its tests."""
    found = repo.skill_paths(commit)
    paths = found.get(name) or (list(found.values())[0] if len(found) == 1 else [])
    if not paths:
        raise Problem("%s has no skill folder named %s%s" % (
            repo.url, name, "; it has " + ", ".join(n for n in sorted(found) if n)[:300] if found else ""))
    if len(paths) == 1:
        return paths[0]
    ids = {p: repo.tree(commit, p)["SKILL.md"][1] for p in paths}
    text, mine = repo.blobs(ids.values()), main_text(yours)[0]
    return max(paths, key=lambda p: similarity(mine, text[ids[p]]))


def trace_repo(name, url, path=None, ref=None, config=None):
    """Find which source version each installed file started from. Nothing is saved here."""
    config = config or load_config()
    yours = read_dir(folder_of(name), set(config["ignore"]))
    repo = Repo.get(url).refresh()
    commit = repo.resolve(ref_of({"ref": ref}, config))
    if path is None:
        path = best_path(repo, commit, name, yours)
    entry = {"repo": url, "path": path}
    if ref:
        entry["ref"] = ref
    new, at = new_tree(entry, config)
    past = repo.history(commit, path)
    original, how, want = Tree(), {}, {}
    for n, (data, x) in yours.files.items():
        versions = past.get(n, [])
        texts = [data, to_lf(data)] if is_crlf(data) else [data]
        old = [t for t in texts if any(blob_id(t, o) == o for o, _ in versions)]
        if n in new.files and new.files[n][0] in texts:
            original.files[n], how[n] = new.files[n], "newest"
        elif old:
            original.files[n], how[n] = (old[0], x), "older"
        elif versions:
            want[n] = [o for o, _ in versions[:60]]
        else:
            how[n] = "only yours"
    blobs = repo.blobs(o for v in want.values() for o in v)
    scores = {}
    for n, oids in want.items():
        mine = yours.files[n]
        best = max(oids, key=lambda o: similarity(mine[0], blobs[o]))
        scores[n] = similarity(mine[0], blobs[best])
        if scores[n] < 0.3:
            how[n] = "only yours"
        else:
            original.files[n], how[n] = (blobs[best], mine[1]), "edited"
    # A source file that is missing here, and is as old as the rest, was deleted by the user; a later one is new.
    ages = commit_order(repo, commit)
    started = [ages.get(c, 0) for n, v in past.items() if n in original.files
               for o, c in v if o == blob_id(original.files[n][0], o)]
    newest_used = min(started) if started else 0
    for n in new.files:
        if n not in yours.files and yours.covers(n) and past.get(n):
            if ages.get(past[n][-1][1], 0) >= newest_used and any(h != "only yours" for h in how.values()):
                original.files[n] = new.files[n]
                how[n] = "you deleted"
    # How much of the shared files' text the source explains. Files the user added say nothing about the source.
    shared = {n: len(yours.files[n][0]) for n in yours.files if past.get(n)}
    fit = sum(size * scores.get(n, 1.0) for n, size in shared.items()) / (sum(shared.values()) or 1)
    if how.get("SKILL.md") == "only yours":
        fit = 0
    return {"entry": entry, "original": original, "how": how, "fit": fit, "at": at}


def commit_order(repo, commit):
    """{commit: position}, 0 for the newest."""
    return {c: i for i, c in enumerate(repo.git("rev-list", commit, timeout=120).out.split())}


def save_source(name, entry, original, at, config):
    write_dir(pristine_dir(name), original)
    config["skills"][name] = entry
    meta = read_json(home() / "installed.json", {})
    meta[name] = {"started_from": at, "recorded": now()}
    write_json(home() / "installed.json", meta)


def clues(name):
    """What the skill says about its origin, and same-named skills already on this computer."""
    root = folder_of(name)
    text = (root / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    out = []
    head = re.match(r"---\n(.*?)\n---", text, re.S)
    for l in (head.group(1) if head else "").splitlines():
        if re.match(r"\s*(repository|homepage|source|author|version|url|upstream)\s*:\s*\S", l, re.I):
            out.append("says " + l.strip())
    count = {}
    for data, _ in read_dir(root, set(load_config()["ignore"])).files.values():
        for u in set(re.findall(rb"https://(?:github|gitlab)\.com/[\w.-]+/[\w.-]+", data)):
            u = re.sub(r"(\.git|[.,)])$", "", u.decode())
            count[u] = count.get(u, 0) + 1
    out += ["links to %s (%d files)" % (u, c) for u, c in sorted(count.items(), key=lambda x: -x[1])[:4]]
    if (root / ".git").exists():
        out.append("is its own git repository")
    for f in sorted((claude_dir() / "plugins" / "marketplaces").glob("**/%s/SKILL.md" % name))[:5]:
        s = similarity(text.encode(), f.read_bytes())
        out.append("same name in marketplace folder %s (%d%% the same)" % (f.parent, s * 100))
    for url in sorted({e["repo"] for e in load_config()["skills"].values() if e.get("repo")}):
        repo = Repo.get(url)
        if repo.dir.exists() and name in repo.skill_paths(repo.resolve()):
            out.append("same name in a source you already use: %s" % url)
    links = read_json(Path.home() / ".agents" / ".skill-lock.json", {}).get("skills", {})
    if name in links:
        out.append("`npx skills` recorded %s" % (links[name].get("sourceUrl") or links[name].get("source")))
    return out


# ---- stage, apply, roll back ----------------------------------------------------------------------------------------

RISKS = (
    ("network", r"\bcurl\b|\bwget\b|urllib|requests\.(get|post)|http\.client|\bsocket\b|fetch\(|XMLHttpRequest|Invoke-WebRequest"),
    ("runs programs", r"subprocess|os\.system|shell=True|child_process|\beval\b|\bexec\(|\bsudo\b|\|\s*(ba|z)?sh\b|Invoke-Expression"),
    ("deletes", r"\brm -[a-z]*[rf]|rmtree|unlink\(|rmSync|Remove-Item|git (push|reset --hard|clean)"),
    ("secrets", r"\.ssh\b|\.aws\b|\.env\b|api[_-]?key|\btoken\b|password|credential|keychain|id_rsa"),
    ("steers the agent", r"ignore (all|any|the|previous)|do not (tell|mention|ask)|without (asking|telling)|system prompt|<!--"),
    ("encoded text", r"base64|\\x[0-9a-f]{2}\\x|fromCharCode|[\u200b-\u200f\u202a-\u202e\u2060-\u2064]|[\U000e0000-\U000e007f]"),
)


def risky_lines(old, new):
    out = []
    for n in sorted(new.files):
        a, b = old.files.get(n, (b"",))[0], new.files[n][0]
        if a == b or b"\0" in b:
            continue
        had = set(a.decode("utf-8", "replace").splitlines())
        for i, l in enumerate(b.decode("utf-8", "replace").splitlines(), 1):
            if l not in had:
                hits = [k for k, p in RISKS if re.search(p, l, re.I)]
                if hits:
                    out.append((n, i, hits, l.strip()[:160]))
    # The gravest first, since a report shows only so many.
    return sorted(out, key=lambda x: (not {"steers the agent", "encoded text"} & set(x[2]), -len(x[2])))


def main_text(tree):
    """SKILL.md, which a disk that ignores capitals also finds as Skill.md."""
    return tree.files.get("SKILL.md") or next((f for n, f in tree.files.items() if n.lower() == "skill.md"), (b"", False))


def problems_in(tree):
    """Faults that would stop the skill from loading (hard) or a script from starting (soft)."""
    hard, soft = [], []
    head = re.match(rb"---\r?\n(.*?)\r?\n---", main_text(tree)[0], re.S)
    if not head or not re.search(rb"^name:\s*\S", head.group(1), re.M) or not re.search(rb"^description:", head.group(1), re.M):
        hard.append("SKILL.md has no name and description at the top")
    for n, (data, _) in tree.files.items():
        if MARK.search(data):
            hard.append("%s still has conflict marks" % n)
        elif n.endswith(".py"):
            try:
                ast.parse(data)
            except (SyntaxError, ValueError) as e:
                soft.append("%s does not parse as Python: %s" % (n, e))
        elif n.endswith(".json"):
            try:
                json.loads(data.decode("utf-8-sig"))
            except ValueError as e:
                soft.append("%s is not valid JSON: %s" % (n, e))
    return hard, soft


def stage(name, config, again=False):
    entry = config["skills"].get(name)
    if not entry:
        raise Problem("%s has no recorded source; run trace first" % name)
    if entry.get("own") or entry.get("hold"):
        raise Problem("%s is marked %s in sources.json" % (name, "as yours" if entry.get("own") else "held: " + entry["hold"]))
    r = look(name, config)
    odd = ["left out: %s, a name that points outside the skill or that Windows cannot hold" % n for n in r["source"].left_out]
    if state_of(r["acts"]) == "current":
        shutil.rmtree(str(staged_dir(name)), ignore_errors=True)
        return dict(r, state="current", soft=odd)
    d, kept = staged_dir(name), None if again else still_good(name, r)
    if kept:
        result = read_dir(d / "result")
        return dict(r, state=state_of(r["acts"]), plan=kept, kept=True, risks=risky_lines(r["yours"], result),
                    soft=odd + problems_in(result)[1], lines=line_change(r["yours"], result), shorter=False)
    write_dir(d / "result", r["result"])
    write_dir(d / "new", r["source"])
    plan = {"name": name, "at": r["at"], "live": r["yours"].digest(), "made": now(),
            "new": r["new"].digest(), "built": r["result"].digest(),
            "actions": {n: a for n, a in r["acts"].items() if a not in ("same", "closed")},
            "undecided": [n for n, a in r["acts"].items() if a == "binary conflict"]}
    write_json(d / "plan.json", plan)
    return dict(r, state=state_of(r["acts"]), plan=plan, risks=risky_lines(r["yours"], r["result"]),
                soft=odd + problems_in(r["result"])[1], lines=lines_of(r), shorter=much_shorter(r["yours"], *lines_of(r)))


def load_plan(name):
    plan = read_json(staged_dir(name) / "plan.json", None)
    if not plan:
        raise Problem("%s is not staged; run stage first" % name)
    return plan


def skip(name, why, config):
    """Turn down the source's version of today. A later version is offered again."""
    config["skills"][name]["skip"] = {"version": look(name, config)["source"].digest(), "why": why}


def decide(name, file, side):
    """Settle one conflict by taking a whole side."""
    folder, plan = folder_of(name), load_plan(name)
    if plan["actions"].get(file) not in ("conflict", "binary conflict", "merge"):
        raise Problem("%s has no conflict in %s" % (name, file))
    src = read_dir(folder, set(load_config()["ignore"]))
    if side == "new":
        _, src = fit(folder, src, read_dir(pristine_dir(name)), read_dir(staged_dir(name) / "new"))
    write_bytes(staged_dir(name) / "result" / file, *src.files[file])
    plan["undecided"] = [f for f in plan["undecided"] if f != file]
    write_json(staged_dir(name) / "plan.json", plan)


def ready(name, config):
    """Everything that must hold before a staged skill may replace the live one."""
    folder, plan = folder_of(name), load_plan(name)
    live = read_dir(folder, set(config["ignore"]))
    if live.digest() != plan["live"]:
        raise Problem("%s changed after it was staged; stage it again" % name)
    result = read_dir(staged_dir(name) / "result")
    shut = out_of_reach(folder, live, result)
    if shut:
        raise Problem("%s: %s %s. Nothing was changed; stage it again" % (name, ", ".join(shut), SHUT))
    if plan["undecided"]:
        raise Problem("%s: choose a side for %s (keep_current.py decide)" % (name, ", ".join(plan["undecided"])))
    hard = problems_in(result)[0]
    if hard:
        raise Problem("%s: %s" % (name, "; ".join(hard)))
    return folder, live, result, plan


SHUT = "is behind a link, unreadable, ignored, or another name for a file that is there"


def out_of_reach(folder, live, target):
    """Files that a change must not touch: closed ones, and new ones whose name already leads somewhere. The disk is
    asked, since it can know one file by several names: other capitals, accents, or the short names of Windows."""
    def taken(n):
        p = folder / n
        steps = [p] + [d for d in p.parents if folder in d.parents]
        return any(is_link(s) for s in steps) or os.path.lexists(str(p)) and not p.is_dir()
    return [n for n in sorted(set(live.files) | set(target.files)) if live.files.get(n) != target.files.get(n)
            and (not live.covers(n) or n not in live.files and taken(n))]


def put(folder, before, after):
    """Change a live skill file by file, leaving closed names alone. Old files go first: one may be a folder now."""
    for n in before.files:
        if n not in after.files:
            delete(folder / n)
            d = (folder / n).parent
            while d != folder and not any(d.iterdir()):
                d.rmdir()
                d = d.parent
    for n, (data, x) in after.files.items():
        if before.files.get(n) != (data, x):
            write_bytes(folder / n, data, x)


def apply(names, config):
    """Install staged skills: all of them pass every test first, and each is backed up before it changes."""
    todo = [(n,) + ready(n, config) for n in names]
    stamp = new_backup_name()
    done = []
    for name, folder, live, result, plan in todo:
        b = home() / "backups" / stamp / name
        write_dir(b / "files", live)
        if pristine_dir(name).is_dir():
            write_dir(b / "pristine", read_dir(pristine_dir(name)))
        meta = read_json(home() / "installed.json", {})
        write_json(b / "backup.json", {"name": name, "made": now(), "installed": meta.get(name), "to": plan["at"]})
        start = read_dir(pristine_dir(name))
        try:
            write_dir(pristine_dir(name), read_dir(staged_dir(name) / "new"))
            put(folder, live, result)
        except OSError as e:
            put(folder, read_dir(folder, set(config["ignore"])), live)
            if read_dir(pristine_dir(name)).files != start.files:
                write_dir(pristine_dir(name), start)
            raise Problem("%s: %s. It was put back as it was. Done before it: %s" % (name, e, ", ".join(done) or "none"))
        after = read_dir(folder, set(config["ignore"]))
        rec = read_json(b / "backup.json", {})
        rec["after"] = after.digest()
        write_dir(b / "after", after)
        write_json(b / "backup.json", rec)
        meta[name] = {"started_from": plan["at"], "recorded": now()}
        write_json(home() / "installed.json", meta)
        shutil.rmtree(str(staged_dir(name)), ignore_errors=True)
        done.append(name)
    return stamp, done


def backups():
    d = home() / "backups"
    return sorted((p for p in d.iterdir() if p.is_dir()), key=lambda p: p.name) if d.is_dir() else []


def choose_backup(what):
    """(backup folder, skill names) from words that may be a backup's name, skills' names, or both."""
    found = backups()
    stamps = [w for w in what if w in [p.name for p in found]]
    names = [w for w in what if w not in stamps and w != "latest"]
    if len(stamps) > 1:
        raise Problem("name one backup, not " + " and ".join(stamps))
    fit = [p for p in found if p.name in (stamps or [p.name]) and all((p / n / "backup.json").exists() for n in names)]
    if not fit:
        raise Problem("no backup%s%s in %s" % (" " + stamps[0] if stamps else "", " of " + ", ".join(names) if names else "",
                                               home() / "backups"))
    return fit[-1], names or sorted(p.name for p in fit[-1].iterdir() if (p / "backup.json").exists())


def rollback(what, config, edits=None):
    """Put skills back as they were. One that was edited after the update is left alone, unless edits says whether to
    "keep" or "drop" those edits. Returns the backup, and for each skill what happened and the later edits as a diff."""
    b, names = choose_backup(what)
    out = {}
    for n in names:
        rec, folder = read_json(b / n / "backup.json", {}), folder_of(n)
        live = read_dir(folder, set(config["ignore"]))
        old = same_names(folder, live, read_dir(b / n / "files"))
        # The files can be the same and the recorded starting text not: an update may only have kept the user's side.
        start = read_dir(b / n / "pristine") if (b / n / "pristine").is_dir() else None
        if live.files == old.files and (start is None or start.files == read_dir(pristine_dir(n)).files):
            out[n] = ("same", "")
            continue
        target, later = old, ""
        edited = live.files != old.files and live.digest() != rec.get("after")
        if edited:
            after = read_dir(b / n / "after")
            later = tree_diff(after, live, "updated/", "yours/")
            acts, merged = compare(same_names(folder, live, after), live, old)
            if edits is None or edits == "keep" and state_of(acts) == "conflict":
                out[n] = ("clash" if edits else "edited", later)
                continue
            if edits == "keep":
                target = merged
        shut = out_of_reach(folder, live, target)
        if shut:
            out[n] = ("shut", "%s %s. Nothing of %s was put back; its text from before the update is in %s" % (
                ", ".join(shut), SHUT, n, b / n / "files"))
            continue
        if edited:
            write_dir(b / n / "before-rollback", live)
        try:
            put(folder, live, target)
        except OSError as e:
            put(folder, read_dir(folder, set(config["ignore"])), live)
            raise Problem("%s: %s. It was left as it was. Done before it: %s" % (
                n, e, ", ".join(k for k in out if out[k][0] == "back") or "none"))
        meta = read_json(home() / "installed.json", {})
        if start is not None:
            write_dir(pristine_dir(n), start)
        if rec.get("installed"):
            meta[n] = rec["installed"]
        write_json(home() / "installed.json", meta)
        shutil.rmtree(str(staged_dir(n)), ignore_errors=True)
        out[n] = ("back", later)
    return b, out


def tree_diff(old, new, a_name, b_name):
    out = []
    for n in sorted(set(old.files) | set(new.files)):
        a, b = old.files.get(n, (b"",))[0], new.files.get(n, (b"",))[0]
        if a == b:
            continue
        if b"\0" in a + b:
            out.append("binary file %s differs (%d -> %d bytes)" % (n, len(a), len(b)))
            continue
        out += difflib.unified_diff(a.decode("utf-8", "replace").splitlines(), b.decode("utf-8", "replace").splitlines(),
                                    a_name + n, b_name + n, lineterm="")
    return "\n".join(out)


def diff(name):
    """What applying the staged version would change, as a unified diff."""
    load_plan(name)
    live = read_dir(folder_of(name), set(load_config()["ignore"]))
    return tree_diff(live, read_dir(staged_dir(name) / "result"), "yours/", "staged/")


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def new_backup_name():
    base = datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    name, i = base, 2
    while (home() / "backups" / name).exists():
        name, i = "%s-%d" % (base, i), i + 1
    return name
