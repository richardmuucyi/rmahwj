# caffeine

One skill that keeps your Mac awake while a long job runs.

```
caffeine on
keep my mac awake until 6pm
turn caffeine off
is caffeine on?
```

It runs macOS's own `caffeinate -dims` in a tab named **Caffeine** of the [Rex](https://www.superlogical.com/rex/docs) terminal, so you can see that it is on, and it goes on when the Claude session ends. With a time limit, the tab closes itself.

- **On** never closes a tab. If it is already on for long enough, nothing changes.
- **Off** closes only the panes that run `caffeinate`, whatever their tab is called.
- A `caffeinate` you started some other way is reported, not stopped.

## Install

```
/plugin marketplace add richardmuucyi/rmahwj
/plugin install caffeine@rmahwj
/reload-plugins
```

## What it needs

- macOS, the Rex terminal with its `rex` command, and `jq`. It does not work in other terminals.
- With Claude Code's Bash sandbox on, its script has to run outside the sandbox, because it talks to Rex.

It writes no files and uploads nothing.

## Read this first

A skill can run commands with your permissions. Read `SKILL.md` and `scripts/caffeine.sh` before you install the plugin.

A Mac that is kept awake uses more battery, and its screen stays on and unlocked. Tested on macOS only.

## Tests

No automated tests ship with it.
