# guide-skills

Two skills that make a plain, step-by-step HTML page from a real run. This plugin adds no hooks or panels. It adds skills: Claude reads one when your request fits it, and follows its steps and runs its scripts.

| Skill | Use it when you want | What you get |
|---|---|---|
| `role-guide` | a user guide, walkthrough or screenshot tour of a web app you can run | one page with a tab per role: what each role can do, a diagram per flow, and a screenshot for every step with numbered red rings on what to click. Systems that call the app get a tab with real requests and answers. |
| `runbook` | the steps that take someone new from nothing to a running system | one page with a tab per setup: every command with the output it really gave, a ringed screenshot of each page that opens, and how to stop each part |

Both then send fresh reviewer agents to check the text against the code, each picture against its steps, and what is missing.

## Install

```
/plugin marketplace add richardmuucyi/rmahwj
/plugin install guide-skills@rmahwj
/plugin install diagram-skills@rmahwj
/reload-plugins
```

`diagram-skills` holds `d2-diagram`, which both skills use to draw their diagrams. Then ask in your own words, for example "make a guide to this app for each role" or "write a runbook for this demo".

## What the skills need

- An app or system that runs on your machine with **sample data only**. The pictures and outputs end up in a page you share.
- Node.js 22.2 or later, and [Playwright](https://playwright.dev) where Node can find it: in the app's repo, or with `npm i -D playwright` in the guide folder. They use the installed Edge or Chrome, or Playwright's own Chromium.
- [d2](https://d2lang.com/tour/install) for the diagrams.
- `runbook` runs its commands in bash. On Windows that is Git Bash.
- Python 3 for `role-guide`'s self-test only.

## The page

The page is plain: system fonts, one blue, light and dark, and no logo. It loads nothing from another address, so it opens with no network. To use your own colours, name a CSS file as `style` in the spec (see `skills/role-guide/references/spec.md`).

## What the skills write

They write in the guide folder you agree on, and in your temp folder. `runbook` runs the commands you put in its spec, starts the servers it names and stops them again. The scripts send requests only to the addresses in your spec.

Secrets are cut short: values named with SECRET, TOKEN, PASSWORD or KEY, and signed tokens in command output. Capture stops when a full value would still show. It can't know a secret under another name, so read the page before you share it.

## Read this first

A skill can run commands with your permissions. Read a skill's `SKILL.md` and `scripts/` before you install the plugin.

Tested on macOS with Node.js 26 and Claude Code 2.1.358. An earlier version was developed on Windows 11; this one has not been tried there, or on Linux.

## Tests

Run these from a folder where Playwright can be found:

```
node <plugin folder>/skills/role-guide/scripts/selftest.cjs
node <plugin folder>/skills/runbook/scripts/selftest.cjs
```

Each shows its checks failing on a bad case and passing on a good one, and ends with `all checks behave`.
