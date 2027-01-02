#!/usr/bin/env python3
"""keep-current: see what is behind among Claude Code plugins, loose skills and command-line tools, and update it.

check, trace, stage and diff change nothing that is installed.
update, apply and rollback do, and act only on what is named, or on what the last check listed.
"""
import sys

sys.dont_write_bytecode = True
import argparse
import datetime
import json
import shlex
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kc import clis, plugins, skills
from kc.common import WINDOWS, Problem, home, load_config, lock, read_json, save_config, skills_dir, write_json
from kc.gitsrc import Repo

DAY = 86400
TODO = ("behind", "merge", "conflict")


# ---- check ------------------------------------------------------------------------------------------------------------

def check_skills(config):
    own, linked = skills.installed()
    repos = {config["skills"][n]["repo"] for n in own if (config["skills"].get(n) or {}).get("repo")
             and not config["skills"][n].get("hold")}

    def warm(url):
        try:
            Repo.get(url).refresh()
        except Problem:
            pass  # check_one reports it for each skill that needs this repo

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(warm, repos))
        items = list(pool.map(lambda n: skills.check_one(n, config), own))
    notes = []
    if linked:
        notes.append("%d skills are links that another tool manages (`npx skills check`): %s"
                     % (len(linked), ", ".join(sorted(linked))))
    gone = sorted(set(config["skills"]) - set(own) - set(linked))
    if gone:
        notes.append("in sources.json but not installed: " + ", ".join(gone))
    return items, notes


def cmd_check(a):
    config = load_config()
    want = set((a.only or "plugins,skills,clis").split(","))
    if want - {"plugins", "skills", "clis"}:
        raise Problem("--only takes plugins, skills and clis, separated by commas")
    parts = {"plugins": plugins.check, "skills": lambda: check_skills(config), "clis": lambda: clis.check(config)}
    items, notes = [], []
    with lock(), ThreadPoolExecutor(3) as pool:
        jobs = {n: pool.submit(f) for n, f in parts.items() if n in want}
        for n, j in jobs.items():
            try:
                i, s = j.result()
                items += i
                notes += s
            except Problem as e:
                items.append({"kind": n.rstrip("s"), "id": n, "state": "error", "note": str(e)})
        for i in items:
            hold = (config.get(i["kind"] + "s", {}).get(i["id"]) or {}).get("hold")
            if hold and i["state"] in ("behind", "app"):
                i.update(state="held", note=hold)
        old = read_json(home() / "last-check.json", {"items": []})
        kept = [i for i in old["items"] if i["kind"] + "s" not in want]
        times = dict(old.get("times", {}), **{n: time.time() for n in want})
        write_json(home() / "last-check.json", {"times": times, "items": kept + items})
    if a.json:
        print(json.dumps({"items": items, "notes": notes}, indent=2, ensure_ascii=False))
    else:
        print(report(items, notes, want, a.all))
    return 3 if any(i["state"] == "error" for i in items) else 0


def row(i):
    ver = "%s -> %s" % (i["have"], i["latest"]) if i.get("latest") and i.get("have") and i["state"] != "current" else i.get("have") or ""
    word = {"merge": "merges with your edits", "conflict": "CONFLICT, needs a decision"}.get(i["state"], "")
    note = i.get("note") or ""
    if i.get("by_hand"):
        note = "by hand: " + note
    return ("  %-34s " % i["id"] + "; ".join(x for x in (ver, word, note) if x)).rstrip()


def report(items, notes, want, everything=False):
    out = ["keep-current, " + datetime.datetime.now().strftime("%d %b %Y %H:%M"), ""]
    for part in ("plugins", "skills", "clis"):
        if part not in want:
            continue
        mine = [i for i in items if i["kind"] + "s" == part]
        n = {}
        for i in mine:
            n[i["state"]] = n.get(i["state"], 0) + 1
        todo = [i for i in mine if i["state"] in TODO]
        head = ["%d behind" % len(todo)]
        if n.get("current"):
            head.append("%d current" % n["current"])
        head += ["%d %s" % (n[s], w) for s, w in (("skipped", "skipped"), ("held", "held"), ("yours", "your own")) if n.get(s)]
        out.append("%s: %s" % ({"plugins": "Plugins", "skills": "Skills", "clis": "Command-line tools"}[part], ", ".join(head)))
        out += [row(i) for i in todo]
        maybe = ["%s %s" % (i["id"].split("@")[0], i.get("have") or "") for i in mine if i["state"] == "maybe"]
        if maybe:
            out.append("  Only their own updater can tell (update --all --maybe): " + ", ".join(maybe))
        edited = [i["id"] for i in mine if i["state"] == "current" and i.get("edited")]
        if edited:
            out.append("  Current, with your edits: " + ", ".join(edited))
        if everything:
            now = ["  " + row(i) for i in mine if i["state"] == "current"]
            out += ["  Current:"] + now if now else []
        out.append("")
    for state, title in (("app", "Apps with a newer version (updated only when you name them)"),
                         ("unknown", "No source recorded"), ("skipped", "Skipped until the source changes again"),
                         ("held", "Held"), ("error", "Could not be checked")):
        some = [i for i in items if i["state"] == state]
        if some:
            out += [title + ":"] + [row(i) if state != "unknown" else "  %s (%s)" % (i["id"], i["kind"]) for i in some] + [""]
    out += ["Note: " + n for n in notes]
    return "\n".join(out).rstrip()


# ---- what to act on -----------------------------------------------------------------------------------------------------

def chosen(names, everything, kinds, states=("behind",)):
    """The items to act on. --all means what the last check showed, so nothing unseen is ever changed."""
    last = read_json(home() / "last-check.json", {"items": [], "times": {}})
    fresh = [k for k in kinds if time.time() - last["times"].get(k + "s", 0) < DAY]
    if not fresh:
        raise Problem("the last check of %ss is missing or more than a day old; run check first" % "s and ".join(kinds))
    items = [i for i in last["items"] if i["kind"] in fresh]
    if everything:
        for k in kinds:
            if k not in fresh:
                print("Left out: %ss, which were not checked in the last day." % k)
        return [i for i in items if i["state"] in states and not i.get("by_hand")]
    out = []
    for n in names:
        hit = [i for i in items if i["id"] == n] or [i for i in items if n in (i["id"].split("@")[0], i["id"].split(":")[-1])]
        if len(hit) != 1:
            raise Problem("%s: %s" % (n, "matches " + ", ".join(i["id"] for i in hit) if hit else "not in the last check"))
        if hit[0]["state"] == "held":
            raise Problem("%s is held: %s" % (hit[0]["id"], hit[0].get("note", "")))
        out += hit
    if not out:
        raise Problem("name what to update, or use --all for everything the last check found behind")
    return out


def forget(done):
    """Take updated items off the last check, so that --all does not run them twice."""
    last = read_json(home() / "last-check.json", {"items": [], "times": {}})
    for i in last["items"]:
        if (i["kind"], i["id"]) in done:
            i.update(state="current", have=i.get("latest") or i.get("have"))
            i.pop("latest", None)
    write_json(home() / "last-check.json", last)


def cmd_update(a):
    config = load_config()
    with lock():
        items = chosen(a.names, a.all, ("plugin", "cli"), ("behind", "maybe") if a.maybe else ("behind",))
        if not items:
            print("Nothing to update: the last check found nothing behind that can be updated from here.")
        tools = [i for i in items if i["kind"] == "cli"]
        before = clis.snapshot(config) if tools else {}
        done, failed = set(), 0
        for i in items:
            ok, said = plugins.update(i) if i["kind"] == "plugin" else clis.update(i, config)
            broken = clis.starts(i["id"], config) if ok and i["kind"] == "cli" else None
            if broken:
                ok, said = False, "updated, but it no longer starts: " + broken
            failed += not ok
            if ok:
                done.add((i["kind"], i["id"]))
            print("%-7s %-36s %s" % ("ok" if ok else "FAILED", i["id"], said or (
                "%s -> %s" % (i["have"], i["latest"]) if i.get("latest") else "its updater ran")), flush=True)
        forget(done)
        effects = []
        if tools:
            after = clis.snapshot(config)
            effects = clis.side_effects(before, after, tools)
            for i in tools:
                was, is_now = before.get(i["id"]), after.get(i["id"])
                if ("cli", i["id"]) in done and i["state"] == "behind" and was and was == is_now:
                    print("SAME    %-36s still %s although its updater reported success" % (i["id"], was))
                    failed += 1
                elif ("cli", i["id"]) in done and i["state"] == "maybe":
                    print("        %-36s %s" % (i["id"], "%s -> %s" % (was, is_now) if was != is_now else "%s, unchanged" % is_now))
        for e in effects:
            print("SIDE EFFECT  %s%s" % (e["what"], "\n             put back with: " + e["fix"] if e.get("fix") else ""))
    if any(k == "plugin" for k, _ in done):
        print("\nPlugins load when a session starts: restart Claude Code to use the new versions.")
    return 1 if failed or effects else 0


# ---- sources ------------------------------------------------------------------------------------------------------------

def cmd_trace(a):
    config = load_config()
    own, _ = skills.installed()
    names = a.names or [n for n in own if n not in config["skills"]]
    if not names:
        print("Every loose skill has a source recorded.")
        return 0
    if a.folder:
        if len(names) != 1:
            raise Problem("name one skill for --folder")
        return trace_folder(names[0], a, config)
    if not a.repo:
        for n in names:
            found = skills.clues(n)
            print("%s\n%s" % (n, "\n".join("  " + c for c in found) or "  no clue in the skill, in your marketplaces or in the sources already recorded"))
        return 0
    if a.path is not None and len(names) != 1:
        raise Problem("name one skill for --path")
    if not a.names:
        repo = Repo.get(a.repo).refresh()
        there = repo.skill_paths(repo.resolve(skills.ref_of({"ref": a.ref}, config)))
        names = [n for n in names if n in there]
        if not names:
            print("None of the skills without a source has a namesake in that repository.")
            return 1
    weak = 0
    with ThreadPoolExecutor(6) as pool:
        traced = list(pool.map(lambda n: skills.trace_repo(n, a.repo, a.path, a.ref, config), names))
    for n, t in zip(names, traced):
        kinds = {}
        for f, h in t["how"].items():
            kinds.setdefault(h, []).append(f)
        good = t["fit"] >= 0.6
        weak += not good
        print("%s: %d%% of it comes from %s%s" % (n, t["fit"] * 100, t["entry"]["path"] or "/", "" if good else "  NOT A MATCH"))
        for h, label in (("newest", "same as the source today"), ("older", "an older version, not edited"),
                         ("edited", "edited by you"), ("only yours", "only in your copy"), ("you deleted", "deleted by you")):
            if kinds.get(h):
                print("  %-30s %d: %s" % (label, len(kinds[h]), ", ".join(sorted(kinds[h])[:6]) + (" ..." if len(kinds[h]) > 6 else "")))
        if a.save and (good or a.force):
            with lock():
                config = load_config()
                skills.save_source(n, t["entry"], t["original"], "traced", config)
                save_config(config)
            print("  saved")
        elif a.save:
            print("  not saved; add --force if you are sure of the source")
    return 1 if weak else 0


def trace_folder(name, a, config):
    entry = {"folder": a.folder}
    yours = skills.read_dir(skills.folder_of(name), set(config["ignore"]))
    source = skills.same_names(skills.folder_of(name), yours, skills.new_tree(entry, config)[0])
    _, new = skills.same_endings(yours, skills.Tree(), source)
    # Only the installed files matter here; what the source has more of is new.
    differs = [n for n in sorted(set(yours.files) & set(new.files)) if yours.files[n][0] != new.files[n][0]]
    print("%s: %d of its files differ from %s%s" % (name, len(differs), a.folder, ": " + ", ".join(differs[:8]) if differs else ""))
    if differs and not (a.as_edits or a.as_old):
        print("  A folder has no history, so it cannot show whether those differences are your edits or old text.\n"
              "  Compare them, then add --as-edits (keep them) or --as-old (replace them at the next update).")
        return 1
    if a.save:
        with lock():
            config = load_config()
            if differs and a.as_old:
                source = skills.as_source(yours, source)
            skills.save_source(name, entry, source, "traced", config)
            save_config(config)
        print("  saved")
    return 0


def part_of(name, cli, config):
    """Which part of sources.json a name belongs to."""
    if cli or ":" in name or name in config["clis"] and not (skills_dir() / name).exists():
        return "clis"
    if "@" in name:
        return "plugins"
    skills.folder_of(name)
    return "skills"


def cmd_mark(a):
    if a.kind != "own" and not a.note and not a.off:
        raise Problem("%s needs --note with the reason, for whoever reads the report later" % a.kind)
    with lock():
        config = load_config()
        for n in a.names:
            part = part_of(n, getattr(a, "cli", False), config)
            entry = config[part].setdefault(n, {})
            if a.off:
                entry.pop(a.kind, None)
                if not set(entry) - {"note"}:
                    del config[part][n]
            elif a.kind == "own":
                config[part][n] = dict({"own": True}, **({"note": a.note} if a.note else {}))
            elif a.kind == "hold":
                entry["hold"] = a.note
            elif not (entry.get("repo") or entry.get("folder")):
                raise Problem("%s has no recorded source, so there is no version to skip" % n)
            else:
                skills.skip(n, a.note, config)
            if part == "skills" and not a.off:
                shutil.rmtree(str(skills.staged_dir(n)), ignore_errors=True)
            print("%s: %s%s" % (n, "no longer " if a.off else "", {
                "own": "your own", "hold": "held", "skip": "skipped" if a.off else "this version is skipped; a later one is offered again"
            }[a.kind]))
        save_config(config)
    return 0


def words(command):
    """The words of a command line. On Windows a backslash stands between folders, so there it does not quote."""
    s = shlex.shlex(command, posix=True)
    s.whitespace_split, s.commenters = True, ""
    if WINDOWS:
        s.escape = ""
    return list(s)


def cmd_add_cli(a):
    entry = {"version": words(a.version_cmd or a.name + " --version")}
    if a.update_cmd:
        entry["update"] = words(a.update_cmd)
    if a.latest:
        kind, _, what = a.latest.partition(":")
        if kind not in ("github", "npm", "cmd") or not what:
            raise Problem("--latest takes github:OWNER/REPO, npm:PACKAGE or cmd:'COMMAND'")
        entry["latest"] = {"command": words(what)} if kind == "cmd" else {kind: what}
        if a.pattern:
            entry["latest"]["pattern"] = a.pattern
    if a.how:
        entry["how"] = a.how
    if a.env:
        entry["env"] = dict(x.split("=", 1) for x in a.env)
    if not (entry.get("update") or entry.get("how")):
        raise Problem("give --update-cmd, or --how when a person has to do it")
    got = clis.check_own(a.name, entry)
    if got["state"] == "error":
        raise Problem("%s: %s. Not saved." % (a.name, got["note"]))
    with lock():
        config = load_config()
        config["clis"][a.name] = entry
        save_config(config)
    print("saved. " + row(got).strip())
    return 0


# ---- skills: stage, decide, diff, apply, roll back ------------------------------------------------------------------------

def cmd_stage(a):
    config = load_config()
    with lock():
        names = [i["id"] for i in chosen(a.names, a.all, ("skill",), TODO)]
        if not names:
            print("Nothing to stage: the last check found no skill behind.")
        failed = 0
        for n in names:
            try:
                s = skills.stage(n, config, a.again)
            except Problem as e:
                failed += 1
                print("FAILED  %s: %s" % (n, e))
                continue
            if s["state"] == "current":
                print("%s: already current" % n)
                for x in s["soft"]:
                    print("  CHECK  " + x)
                continue
            by = {}
            for f, act in s["plan"]["actions"].items():
                by.setdefault(act, []).append(f)
            print("%s: +%d -%d lines%s%s  (%s)" % (
                n, s["lines"][0], s["lines"][1], ", MUCH SHORTER than your copy" if s["shorter"] else "",
                ", staged before: the changes made in it are kept" if s.get("kept") else "", skills.staged_dir(n) / "result"))
            for act, fs in sorted(by.items()):
                print("  %-24s %s" % (act, ", ".join(sorted(fs)[:8]) + (" and %d more" % (len(fs) - 8) if len(fs) > 8 else "")))
            for x in s["soft"]:
                print("  CHECK  " + x)
            for f, line, hits, text in s["risks"][:a.risks]:
                print("  READ   %s:%d [%s] %s" % (f, line, ", ".join(hits), text))
            if len(s["risks"]) > a.risks:
                print("  READ   %d more lines like these; see diff" % (len(s["risks"]) - a.risks))
    return 1 if failed else 0


def cmd_apply(a):
    with lock():
        stamp, done = skills.apply(a.names, load_config())
        forget({("skill", n) for n in done})
    print("installed: %s\nbackup: %s\nundo with: rollback %s" % (", ".join(done), home() / "backups" / stamp, stamp))
    return 0


def cmd_rollback(a):
    with lock():
        backup, done = skills.rollback(a.what, load_config(), "keep" if a.keep_edits else "drop" if a.force else None)
        forget({("skill", n) for n in done if done[n][0] == "back"})
    back, left = [n for n in done if done[n][0] == "back"], [n for n in done if done[n][0] in ("edited", "clash")]
    print("backup: %s" % backup)
    for n in done:
        if done[n][0] == "same":
            print("%s: already as it was" % n)
    if back:
        print("put back: " + ", ".join(back))
    for n in back:
        if done[n][1]:
            print("%s: its later edits were %s; the copy from before this is in %s" % (
                n, "kept" if a.keep_edits else "dropped", backup / n / "before-rollback"))
    for n in left:
        print("\nLEFT AS IT IS: %s was edited after that update%s:\n%s" % (
            n, ", in the same lines that the update changed" if done[n][0] == "clash" else "", done[n][1]))
    shut = [n for n in done if done[n][0] == "shut"]
    for n in shut:
        print("\nLEFT AS IT IS: %s: %s" % (n, done[n][1]))
    edited, clash = [n for n in left if done[n][0] == "edited"], [n for n in left if done[n][0] == "clash"]
    if edited:
        print("\nTo go back and keep these edits: rollback %s %s --keep-edits. To go back and drop them: --force in its place."
              % (backup.name, " ".join(edited)))
    if clash:
        print("\nThese edits cannot be carried over by themselves. Run rollback %s %s --force, then write the edits shown above "
              "into the old text by hand." % (backup.name, " ".join(clash)))
    if back:
        print("The source still has the newer version, so the next check offers it again. To stop that: skip NAME --note WHY")
    return 1 if left or shut else 0


def cmd_backups(a):
    if not skills.backups():
        print("No backups: no skill has been updated with this yet.")
    for b in skills.backups():
        size = sum(f.stat().st_size for f in b.rglob("*") if f.is_file())
        print("%s  %5.1f MB  %s" % (b.name, size / 1e6, ", ".join(sorted(p.name for p in b.iterdir()))))
    if a.keep is not None:
        old = skills.backups()[:-a.keep] if a.keep else skills.backups()
        with lock():
            for b in old:
                shutil.rmtree(str(b))
        print("deleted %d, kept %d" % (len(old), len(skills.backups())))
    return 0


def cmd_reminder(a):
    flag = home() / "reminder-on"
    if a.state == "on":
        home().mkdir(parents=True, exist_ok=True)
        flag.write_text(str(a.days))
    elif a.state == "off" and flag.exists():
        flag.unlink()
    print("The reminder is " + ("on: one line at session start when the last check is over %s days old." % flag.read_text()
                                if flag.exists() else "off."))
    return 0


def cmd_remind(a):
    """Runs at session start when the reminder is on. Reads two small files and never fails the session."""
    try:
        days = int((home() / "reminder-on").read_text())
        times = read_json(home() / "last-check.json", {}).get("times", {})
        age = (time.time() - min(times.values())) / DAY if times else None
        if age is None or age > days:
            when = "has never been run" if age is None else "was last run %d days ago" % age
            print(json.dumps({"systemMessage": "keep-current %s. Ask \"what needs updating?\" to check your plugins, "
                                               "skills and tools." % when}))
    except Exception:
        pass
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf-8", errors="replace")  # a skill can hold any script; Windows would stop at some
    p = argparse.ArgumentParser(prog="keep_current.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True, metavar="COMMAND")

    def add(name, fn, text):
        s = sub.add_parser(name, help=text, description=text)
        s.set_defaults(fn=fn)
        return s

    s = add("check", cmd_check, "report what is behind; changes nothing installed. Exit 3: something could not be checked")
    s.add_argument("--all", action="store_true", help="also list what is current, with its version")
    s.add_argument("--only", help="plugins, skills, clis (comma-separated)")
    s.add_argument("--json", action="store_true")
    s = add("update", cmd_update, "update plugins and command-line tools from the last check, then look for side effects. "
            "Exit 1: something failed or had a side effect")
    s.add_argument("names", nargs="*")
    s.add_argument("--all", action="store_true", help="everything the last check found behind")
    s.add_argument("--maybe", action="store_true", help="with --all: also those only their own updater can judge")
    s = add("trace", cmd_trace, "find where a loose skill came from: clues, or a comparison with a source")
    s.add_argument("names", nargs="*", help="default: every skill without a source")
    s.add_argument("--repo", help="git address to compare with")
    s.add_argument("--path", help="folder in the repo, or the one file that became SKILL.md; default: the folder with the same name")
    s.add_argument("--ref", help="branch, tag, latest-tag, or v{tool} for the installed version of a tool")
    s.add_argument("--folder", help="a folder or file on this computer that a program installs")
    s.add_argument("--as-edits", action="store_true", help="with --folder: the differences are the user's edits")
    s.add_argument("--as-old", action="store_true", help="with --folder: the differences are old source text")
    s.add_argument("--save", action="store_true", help="record the source")
    s.add_argument("--force", action="store_true", help="record it although little of the text matches")
    for kind, text in (("own", "mark skills as the user's own, with no source"),
                       ("hold", "never update these; the report shows the reason. Its source stays recorded"),
                       ("skip", "turn down the version of a skill that is newest today; checks leave it out until the source changes")):
        s = add(kind, cmd_mark, text)
        s.set_defaults(kind=kind, cli=False)
        s.add_argument("names", nargs="+")
        s.add_argument("--note", help="why")
        s.add_argument("--off", action="store_true", help="undo this mark")
        if kind == "hold":
            s.add_argument("--cli", action="store_true", help="the names are tools, such as brew:node")
    s = add("add-cli", cmd_add_cli, "record how to check and update a tool that no package manager installed")
    s.add_argument("name")
    s.add_argument("--version-cmd", help="default: NAME --version")
    s.add_argument("--update-cmd")
    s.add_argument("--latest", help="github:OWNER/REPO, npm:PACKAGE or cmd:'COMMAND'")
    s.add_argument("--pattern", help="with cmd: a regular expression whose first group is the version "
                   "(default: the first version number that COMMAND prints)")
    s.add_argument("--how", help="what to do by hand, when there is no safe update command")
    s.add_argument("--env", action="append", metavar="NAME=VALUE", help="never a secret: this is stored as plain text")
    s = add("stage", cmd_stage, "build the new version of skills beside the live ones, merged with the user's edits")
    s.add_argument("names", nargs="*")
    s.add_argument("--all", action="store_true")
    s.add_argument("--again", action="store_true", help="build it anew, also when the staged copy was worked on")
    s.add_argument("--risks", type=int, default=12, help="how many lines to show that deserve reading (default 12)")
    s = add("diff", lambda a: print(skills.diff(a.name)) or 0, "show what a staged skill would change")
    s.add_argument("name")
    s = add("decide", lambda a: skills.decide(a.name, a.file, a.side) or 0, "settle a conflict by taking one side of a file")
    s.add_argument("name")
    s.add_argument("file")
    s.add_argument("side", choices=("yours", "new"))
    s = add("apply", cmd_apply, "back up and install the staged skills you name")
    s.add_argument("names", nargs="+")
    s = add("rollback", cmd_rollback, "put skills back as they were before an apply")
    s.add_argument("what", nargs="*", metavar="BACKUP or NAME", help="a backup, skills, or both; nothing means every skill "
                   "in the newest backup, and a skill alone means the newest backup that holds it")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--keep-edits", action="store_true", help="go back, and carry over what was edited after the update")
    g.add_argument("--force", action="store_true", help="go back and drop what was edited after the update; a copy is kept")
    s = add("backups", cmd_backups, "list backups")
    s.add_argument("--keep", type=int, metavar="N", help="delete all but the newest N")
    s = add("reminder", cmd_reminder, "a line at session start when the last check is old")
    s.add_argument("state", nargs="?", choices=("on", "off"))
    s.add_argument("--days", type=int, default=7)
    add("remind", cmd_remind, "used by the session-start hook")
    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except Problem as e:
        print("keep-current: %s" % e, file=sys.stderr)
        return 2
    except PermissionError as e:
        print("keep-current: no permission for %s. If Claude Code's sandbox is on, run this command outside it." % e.filename,
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
