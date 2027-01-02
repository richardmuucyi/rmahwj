# Sources: recording where skills and tools come from

- [Find a skill's source](#find-a-skills-source)
- [Record it](#record-it)
- [Tools no package manager installed](#tools-no-package-manager-installed)
- [sources.json](#sourcesjson)
- [When a check or update fails](#when-a-check-or-update-fails)

`kc` below stands for `python3 <skill>/scripts/keep_current.py`.

## Find a skill's source

`kc trace` prints, for each skill without a source, what the skill says about itself and where the same name occurs on this computer. Then look, in this order:

1. **The user's notes and past sessions**, for a `git clone`, `cp` or `npx skills add` that installed it.
2. **A program that installs skills**: a command-line tool or an app often ships its own, such as `TOOL setup --skills`, or a `skills` folder in its install folder. Such a skill follows the program, so use its folder as the source and it will always match the installed version.
3. **GitHub**: `gh search code 'NAME filename:SKILL.md'`. This sends the skill's name to GitHub, so ask first for a skill that may be private.
4. **The user.** Ask once, with the full list of what is left.

A name proves nothing. `kc trace NAME --repo URL` compares the text with every version in the repo's history and says how much of it matches. Below 60% it does not save.

## Record it

| The skill is | Command |
|---|---|
| one of several from a repo | `kc trace --repo URL --save` records every skill there that has no source yet. Read the names first: a big repo may hold a namesake of a skill that came from elsewhere |
| from a repo | `kc trace NAME --repo URL --save`, with `--path FOLDER` when the folder has another name. URL may be the path of a clone on this computer; it is then compared with what that clone has committed |
| tied to a tool's version | add `--ref 'v{TOOL}'`: it follows the tag of the installed version, not newer text for a program the user does not have |
| from a repo that releases by tag | add `--ref latest-tag` |
| installed by a program | `kc trace NAME --folder PATH --save`; PATH may be the one file that became `SKILL.md` |
| the user's own | `kc own NAME` |
| a corrected copy that must stay | `kc hold NAME --note "why"` |

`trace` sorts the files into old text, the user's edits, and files only they have. Show the user the ones it calls edited: they know whether they made them.

A folder has no history. When the installed copy differs from it, compare the two and choose: `--as-edits` keeps the differences as the user's own, `--as-old` lets the next update replace them.

## Tools no package manager installed

This includes what winget, Scoop or Chocolatey installed on Windows: a check does not read those three.

Read `TOOL --help` for an update command and a version command. Then:

    kc add-cli TOOL --update-cmd "TOOL update" --latest github:OWNER/REPO

- `--latest` is how a check knows the newest version without updating: `github:OWNER/REPO` (its version tags), `npm:PACKAGE`, or `cmd:'COMMAND'` for a command that prints it. The first version number in the output counts, unless `--pattern` says where to look. Without `--latest`, the report says that only the tool's own updater can tell.
- `--version-cmd` when it is not `TOOL --version`.
- `--how "..."` in place of `--update-cmd` when the only way is an installer script from the web. The report shows the text, and a person or you read the script before it runs.

`update --all` runs a recorded command from then on. Record only one that the tool's own help or the user gives, and tell the user which you recorded.

## sources.json

The commands above write `~/.claude/keep-current/sources.json`. It can be edited by hand:

```json
{
  "version": 1,
  "ignore": ["secrets"],
  "skills": {
    "pdf-tools": {"repo": "https://github.com/OWNER/REPO", "path": "skills/pdf-tools", "ref": "main"},
    "tool-skill": {"folder": "~/.local/lib/tool/skills/tool-skill"},
    "my-notes": {"own": true},
    "deploy": {"hold": "my corrected copy"}
  },
  "plugins": {"notes@team": {"hold": "1.5 breaks my hooks"}},
  "clis": {
    "tool": {"version": ["tool", "--version"], "update": ["tool", "update"], "latest": {"github": "OWNER/REPO"}, "env": {"NAME": "value"}},
    "brew:node": {"hold": "the project needs this version"}
  }
}
```

- `ignore` lists file and folder names that are never opened, compared, copied or changed. Put a name there when the user's settings forbid reading it.
- `env` is for settings such as a certificate file. The file is plain text, so no tokens.
- To move to another computer, copy `sources.json` and the `pristine` folder. `pristine` holds the text each skill started from; without it, run `trace` again. `cache` can be deleted at any time.

## When a check or update fails

| Message | Cause and what to do |
|---|---|
| `Could not resolve host`, `nodename nor servname`, `no network, or the Bash sandbox blocks it` | Run the same command outside the sandbox. If it still fails there, the computer is offline or the host is blocked: say what was not checked |
| `fetch failed`, `SELF_SIGNED_CERT_IN_CHAIN`, `unable to get local issuer certificate` | The network checks HTTPS with its own certificate, which Node.js does not know. Give the tool the user's certificate bundle: `add-cli ... --env NODE_EXTRA_CA_CERTS=/path/bundle.pem` |
| `Permission denied (publickey)` or `Host key verification failed` | A private repo over ssh. Outside the sandbox the user's keys are available; otherwise the user signs in themselves |
| `has no NAME at COMMIT; the skill may have moved` | Run `trace NAME --repo URL --save` again to find the new folder |
| `Another keep-current run is changing things` | Another session is at work. Wait for it |
| `no longer starts` after an update | Install the version before it: the update's own line shows the number |
| `is behind a link, unreadable, ignored, or another name for a file that is there` | Someone put a link where the skill had a folder, or closed a file, or the source uses a name that this disk takes for another file. The tool does not write there. Remove the link or rename the user's file, then `stage` again |
| `holds both A and a, which this disk takes for one file` | The source cannot be installed whole on this disk. `hold` the skill, or tell its author |
| `changed after it was staged` | Someone edited the live skill. `check` and `stage` again |
| a plugin is `no longer listed` | Its marketplace dropped it. It keeps working; tell the user |
| `still VERSION although its updater reported success` | Often a second copy of the tool earlier on the PATH: `which -a TOOL` |
