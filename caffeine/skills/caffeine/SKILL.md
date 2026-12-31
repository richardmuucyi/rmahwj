---
name: caffeine
description: Use when the user wants caffeine mode, that is, to keep the Mac awake or stop it sleeping (caffeinate), optionally for a set time ("for 2 hours", "until 6pm"), to turn that off, or to check whether it is on.
---

# Caffeine

Caffeine mode is `caffeinate -dims` running in a Rex tab named **Caffeine**: no idle sleep (`-i`), display on (`-d`), disk on (`-m`), and system awake while on mains power (`-s`). `scripts/caffeine.sh` in this skill's folder does all of it. Run it with the Bash sandbox off (`dangerouslyDisableSandbox`): inside the sandbox `rex` cannot reach its server and `pgrep` cannot see the caffeinate it checks for.

| Request | Command |
|---|---|
| On, no limit | `bash <skill>/scripts/caffeine.sh on` |
| On for a time | `bash <skill>/scripts/caffeine.sh on 2h` |
| Off | `bash <skill>/scripts/caffeine.sh off` |
| Is it on? | `bash <skill>/scripts/caffeine.sh status` |

- **Duration:** `45s`, `90m`, `2h`, `1h30m`, or a bare number of minutes. Turn the user's words into one of these ("two and a half hours" is `2h30m`); for an end time such as "until 6pm", work out the minutes from now with `date` first.
- **On** never closes a pane. If Caffeine is already on for at least as long as asked, it changes nothing and says so; otherwise it opens a new tab in the background in this Rex session, which closes itself when its limit runs out. The longest limit wins, so to shorten the time, ask the user before running `off` and then `on`.
- **Off** closes every caffeinate pane in every Rex session. It matches a pane by the program it runs, never by the tab's name, so other panes in a tab named Caffeine stay open. Don't close that tab yourself with `rex window close`: it ends everything in it.

The script's last lines state the result, such as `Caffeine is on until 18:30, 2h0m left`; pass that on in those words. When `off` exits 1 with `Still running outside a caffeinate pane: pid N`, that caffeinate was started another way: give the user the pid and ask before stopping it.
