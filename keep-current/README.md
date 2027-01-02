# keep-current

One skill that answers "what needs updating?" for everything Claude Code runs on, and updates what you agree to:

| | Checked against | Updated with |
|---|---|---|
| **Plugins** | the newest catalogue of each marketplace you added | `claude plugin update` |
| **Loose skills** in `~/.claude/skills` | the git repository, or the program, they were copied from | a merge that keeps your own edits |
| **Command-line tools** | Homebrew, npm, uv, pipx, cargo, or a source you record for a tool that updates itself | the same package manager, or the tool's own update command |

A plugin manager never touches a skill you copied in by hand, and a plain re-copy loses what you changed in it. This skill finds the version your copy started from, so it can tell your edits from old text and carry them onto the newest version. When you and the source changed the same lines, it stops and asks.

## Install

```
/plugin marketplace add richardmuucyi/rmahwj
/plugin install keep-current@rmahwj
/reload-plugins
```

Then ask in your own words: "what needs updating?", "update everything", "where did this skill come from?", "undo that skill update". On the first run Claude helps you record where each skill came from. That takes a few minutes, once.

## What a check looks like

```
Plugins: 1 behind, 25 current
  notes@team                         1.4.0 -> 1.5.0

Skills: 4 behind, 40 current, 1 held, 6 your own
  benchmark                          +9 -0 lines; 3 lines to READ (network, secrets, steers the agent)
  changelog                          +1 -0 lines
  pdf-tools                          +0 -109 lines; MUCH SHORTER than your copy
  release-notes                      CONFLICT, needs a decision; +4 -3 lines; both changed: SKILL.md
  Current, with your edits: acme-api, deploy-notes

Command-line tools: 1 behind, 140 current
  brew:node                          26.14.0 -> 26.15.1
```

## What it is careful about

- A check changes nothing you have installed. An update acts on what the last check showed you.
- Every skill is backed up before it changes, and can be put back, with or without what you edited since. Plugins and command-line tools have no undo here.
- A new skill version is built beside the live one first, and Claude reads it before asking you. Lines that use the network, run programs, delete files, touch secrets or try to steer the agent are pointed out. That is a reading aid, not a virus scanner. Plugins and tools are updated by their own managers, without that reading.
- You can turn down one version, and the next one is offered again. Or hold a skill, plugin or tool for good.
- After an update it looks at your other tools too, and says when one went backwards, vanished or no longer starts.
- Homebrew's old versions are kept, so programs that are running do not break. `brew cleanup` removes them.
- Desktop apps are listed, and updated only when you name them.

## What it needs

- Python 3.9 or later and git. Nothing else to install.
- The network, and write access to `~/.claude`. With Claude Code's Bash sandbox on, its commands have to run outside the sandbox, and Claude asks you for that.

## What it keeps, and what it sends

Its records are in `~/.claude/keep-current/`: where each skill and tool comes from, the text each skill started from, backups, and a copy of the source repositories. Nothing of it is in this plugin's folder. Delete the folder to start again.

It contacts the sources of your plugins, skills and tools: your marketplaces, git hosts, Homebrew, npm, PyPI and crates.io. It sends them nothing but the names it asks about. The update commands in `sources.json` run with your permissions, so record only ones you trust.

## The reminder

The plugin has one hook, at session start. It is off: it tests whether one file exists and ends. Ask "remind me every week to check for updates" and it shows you one line when your last check is older than that.

## Read this first

A skill can run commands with your permissions. Read `SKILL.md` and `scripts/` before you install the plugin.

Version 0.1.0 was tested on macOS with Claude Code 2.1.358 and Python 3.9 and 3.15. The self-test of 0.1.2 passes on Windows 11 (Python 3.10, 3.12 and 3.14) and on Linux; it has not been run again on macOS. On Windows, use 0.1.2 or later: older versions can write through folder links and lose your edits. Programs from winget, Scoop and Chocolatey are not checked.

It covers skills in your personal folder only. A project's skills are in that project's git history.

## Tests

```
python3 <plugin folder>/skills/keep-current/scripts/selftest.py
```

It runs the real commands on throwaway folders, with stand-ins for `claude`, `brew` and `npm`, in under 30 seconds. It needs no network.
