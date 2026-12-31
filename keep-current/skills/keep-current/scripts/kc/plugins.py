"""Claude Code plugins: what is installed, and whether its marketplace now lists something else."""
import json
import re
from pathlib import Path

from .common import Problem, claude_dir, is_newer, read_json, run


def listed():
    r = run(["claude", "plugin", "list", "--json"], timeout=60)
    if not r.ok:
        raise Problem("claude plugin list: %s" % r.why())
    try:
        data = json.loads(r.out)
    except ValueError:
        raise Problem("claude plugin list --json did not answer with JSON; update Claude Code first")
    return data if isinstance(data, list) else data.get("installed", [])


def managed_here(p):
    """Plugins synced from claude.ai and built-in ones have no marketplace to update from."""
    return p["id"].rsplit("@", 1)[-1] not in ("synced", "builtin", "inline")


def folder_version(folder):
    return (read_json(Path(folder) / ".claude-plugin" / "plugin.json", {}) or {}).get("version")


def exact(v):
    return v if isinstance(v, str) and re.match(r"^v?\d", v) else None


def compare(p, markets, record):
    """State of one plugin against the marketplace catalogue on disk, which was refreshed just before."""
    name, market = p["id"].rsplit("@", 1)
    item = {"kind": "plugin", "id": p["id"], "have": p.get("version"), "scope": p.get("scope", "user"),
            "enabled": p.get("enabled", True)}
    where = (markets.get(market) or {}).get("installLocation")
    if not where:
        return dict(item, state="error", note="its marketplace %s is no longer added" % market)
    book = read_json(Path(where) / ".claude-plugin" / "marketplace.json", {})
    entry = next((e for e in book.get("plugins", []) if e.get("name") == name), None)
    if not entry:
        return dict(item, state="error", note="no longer listed in %s" % market)
    src, have = entry.get("source"), p.get("version")
    if isinstance(src, str):
        root = str((book.get("metadata") or {}).get("pluginRoot") or "") if not src.startswith("./") else ""
        latest = p.get("folderVersion") or folder_version(Path(where) / root / src) or exact(entry.get("version"))
        if not latest:
            head = run(["git", "-C", where, "rev-parse", "HEAD"], timeout=15).out.strip()
            if not head:
                return dict(item, state="maybe", note="has no version number")
            latest = head[:len(have or "") or 12]
            if latest != have:
                return dict(item, state="maybe", latest=latest, note="has no version number; its marketplace has moved on")
    else:
        latest, want = exact(entry.get("version")), (src or {}).get("sha")
        if want:
            if record.get("gitCommitSha") == want:
                return dict(item, state="current")
            if not latest or latest == have:
                return dict(item, state="behind", latest=want[:12])
        elif not latest:
            return dict(item, state="maybe", note="its marketplace gives no version")
    if latest == have:
        return dict(item, state="current")
    if is_newer(have, latest):
        return dict(item, state="current", note="newer than the marketplace's %s" % latest)
    return dict(item, state="behind", latest=latest)


def check():
    """(items, notes). Refreshes the marketplace catalogues; no installed plugin changes."""
    notes = []
    r = run(["claude", "plugin", "marketplace", "update"], timeout=240)
    if not r.ok:
        notes.append("marketplaces: %s. Plugins were compared with the older catalogue." % r.why())
    markets = read_json(claude_dir() / "plugins" / "known_marketplaces.json", {})
    records = read_json(claude_dir() / "plugins" / "installed_plugins.json", {}).get("plugins", {})
    items, other = [], 0
    for p in listed():
        if not managed_here(p):
            other += 1
            continue
        rec = records.get(p["id"]) or [{}]
        rec = next((x for x in rec if x.get("scope") == p.get("scope")), rec[0])
        try:
            items.append(compare(p, markets, rec))
        except Problem as e:
            items.append({"kind": "plugin", "id": p["id"], "state": "error", "note": str(e)})
    if other:
        notes.append("%d plugins are built in or synced from claude.ai; they are managed there" % other)
    return items, notes


def update(item):
    """Update one plugin. One at a time: they share one record file."""
    r = run(["claude", "plugin", "update", item["id"], "--scope", item.get("scope", "user"), "--json"], timeout=240)
    line = next((l for l in reversed(r.out.splitlines()) if l.startswith("{")), "{}")
    try:
        d = json.loads(line)
    except ValueError:
        d = {}
    if d.get("shownCommand"):
        return False, "its marketplace wants to run a command; read it, then run `claude plugin update %s` yourself" % item["id"]
    if not r.ok or d.get("outcome") not in (None, "ok"):
        return False, d.get("message") or r.why()
    if d.get("oldVersion") and d.get("oldVersion") != d.get("newVersion"):
        return True, "%s -> %s" % (d["oldVersion"], d["newVersion"])
    return True, "already the newest" if d.get("updateOutcome") == "up_to_date" else d.get("message", "done")
