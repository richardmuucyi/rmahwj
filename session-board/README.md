# session-board

A strip above the prompt that shows what needs you, across every Claude Code session on the machine.

- **Other sessions** that need you or are done.
- **This session:** its task bar, the models its subagents use, and the files it touches while it works.
- **A recap** when Claude flags something for you to check, or when assumptions are waiting (see [`assumptions`](../assumptions)).
- **`/sessions`** opens a view with four tabs: Sessions, Turns, Files and Context. The Sessions tab shows this session, your last 10 prompts (LAST INPUTS) and the other sessions in this folder. Sessions in other folders are only in the strip.

Everything comes from events and `git status`. The only token cost is Claude's one-line summary of each turn.

Under an organisation's managed policy, Claude Code's security plugin can skip this mod's `prompt.compose` and `classic.Stop` hooks, so there is no turn summary or topic, and a one-shot wake-up is not shown (`claude --debug` shows `prompt.compose bypassed by cc-plugin-sec-default (tier user)`). Background jobs are still followed without `classic.Stop`: each leaves the board when its report is queued, when it is stopped with `TaskStop`, or when the subagent that started it has ended. A reload keeps the ones still running.

## Context guard

The guard watches the size of the context. It never compacts or clears by itself.

- **From 200K tokens,** an **Actions** menu sits above the prompt. The context size itself is in the [`usage-gauge`](../usage-gauge) context meter.
- **From the advise line** (default 300K), it also gives advice. It needs the context to be 150K above its size after the last compaction too.
- **The picks type, never run:** **Compact…** (a picker of what to keep), **Plain compact** (`/compact`) and **Clear** (`/clear`) put the command in the prompt box. You read it, change it if you like, and press Enter. Typing your own words closes the menu.
- **Compaction notes:** a `/compact` you press Enter on is never changed. The engine's own late compaction is told to keep paths, ids and rules.
- **Log:** from 200K, each turn end adds one line (context, grade, whether the buttons were on offer, the saving) to `~/.claude/session-board/guard/`, apart from the journal's log folder. The Context tab shows today's count from it.

A compaction costs what any compaction costs.

## Settings

Set them in `/config`, or with `claude plugin configure session-board`. The mode you pick in the Context tab of `/sessions` wins over the setting. A mode of `auto` saved by an older version is read as `advise`.

| Setting | Choices | Default |
|---|---|---|
| Context guard mode | `advise` (the chip and the picks that type the command) · `off` (nothing) | `advise` |
| Advise from (thousand tokens) | 200 · 250 · 300 · 400 | 300 |
| Journal log | on · off | off |
| Journal folder | any folder | `~/.claude/session-board/journal` |

**Journal log** is for the author's own journal workflow. It keeps a markdown page per day of Claude's turns at `<journal folder>/YYYY/MM/YYYY-MM-DD.md`, rebuilt after each turn. Your lines under `## My notes` are kept; if you edit anything else, the edited page is saved beside it as `YYYY-MM-DD.edited-HHMMSS.md`. It also keeps a JSONL log in `~/.claude/session-board/log` for a journal skill to read, and adds a 📓 button to turn cards. Leave it off unless you have such a skill.

**Journal folder:** leave it empty for the default. A leading `~`, or a relative folder, starts at your home folder.

## Install

```
/plugin marketplace add richardmuucyi/rmahwj
/plugin install session-board@rmahwj
/reload-plugins
```

## Tests

```
claude plugin test session-board
```
