# The runbook spec

`<runbook-dir>/runbook-spec.cjs` is a CommonJS module, read by `capture.cjs` and `build.cjs`. It is a role-guide
spec (the role-guide skill's `references/spec.md`: page fields, tabs, flows, screens, marks, API calls, C4) with
command steps added. A runbook has no roles: leave `roles` and `signIn` out unless a screen needs a sign-in, and give
each tab a setup instead ("Shop", "Back office", "Connected").

```js
module.exports = { site, shellVars, diagrams, c4, contextOptions, tabs, flows };
```

## What the reader sets first

| Field | What |
|---|---|
| `shellVars` | `{ NAME: "what it is" }`: the folders the reader must name before any command, such as `{ SRC: "The folder that holds the repos." }`. Commands use them as `$NAME`. Capture reads each from its own environment and refuses to start without it; the output shows `$NAME` wherever this machine's path was. `RUNBOOK`, the runbook's own folder, is always set. |

`build.cjs` refuses a command that uses a `$NAME` the reader is never told to set (not in `shellVars`, not `RUNBOOK`,
`HOME`, `PWD` or `PATH`, and not set in the same command), and one whose variable is missing from the first tab's
tables. So the first tab carries a "Set these first" table, with the line to type:

```js
tables: [{ title: "Set these first", head: ["Variable", "What it is", "Type, with your own folder"],
           rows: [["SRC", "The folder that holds the repos.", 'export SRC="$HOME/src"'],
                  ["RUNBOOK", "This runbook's folder, unzipped.", 'export RUNBOOK="$HOME/Downloads/runbook"']] }]
```

## Command steps

A command step sits in a flow like a screen or an API call, with `cmd` in place of `path` or `call`.

```js
{ id: "shop-build", tab: "start", title: "Build the shop",
  cmd: { run: "npm ci\nnpm run build", cwd: "$SRC/shop/web", timeout: 300000 },
  marks: ["command:npm run build", "output:shop.js"],
  steps: ["Install its packages, then build it.", "The built file is named here."] },

{ id: "shop-start", tab: "shop", title: "Start the shop",
  cmd: { start: 'uv run python "$RUNBOOK/demo/run_demo.py" "$SRC/shop"', cwd: "$SRC/shop/api",
         ready: { url: "http://127.0.0.1:8001/" }, ports: [8000, 8001],
         stop: "Press Ctrl+C in its window." },
  marks: ["command:run_demo.py", "output:demo page"],
  steps: ["Start it in a new terminal window.", "Wait for this line."] },
```

| `cmd` field | What |
|---|---|
| `run` | A command that finishes. Lines are run in order in one bash, stopping at the first that fails (`set -eo pipefail`). |
| `start` | A command that keeps running: a server. Capture starts it, waits until `ready`, and stops it with its whole process tree when the flow ends. |
| `cwd` | The folder to run it in, using the reader's variables: `"$SRC/shop/api"`. Shown as the first line, `cd "<cwd>"`. |
| `expect` | The exit code a `run` must end with, default 0. Capture fails on any other, so the page never shows a failure as success. |
| `timeout` | Milliseconds before a `run` is stopped and failed (default 600000) or a `start` that is not ready is failed (default 120000). |
| `ready` | For a `start`: `{ url }`, an address that answers once it is up (any status; local self-signed certificates are accepted), and/or `{ line }`, text its output prints once it is up. |
| `ports` | For a `start`: the ports it listens on. Capture refuses to start it while any is in use (an old copy would answer the readiness check) and fails the flow if any still answers after the stop. |
| `stop` | For a `start`, required: the words that tell the reader how to stop it, such as "Press Ctrl+C in its window." |
| `show` | How much output to show: `{ head: 12, tail: 8 }` (the default; the lines between are replaced by "… n lines left out …"), or `"all"`. `{ from: "<text>", head: 6 }` starts at the first line holding that text (tail 0 unless given): use it when the line that proves the step sits in the middle of long output. Capture fails if no line holds the text. |
| `mask` | Extra patterns to cut short in the output, such as `[/sk-[\w-]{10,}/]`. JWTs and the values of variables named with SECRET, TOKEN, PASSWORD or KEY are always cut. |
| `save(output, vars)` | Keep a value from the output for later steps, such as `vars.SITE_KEY = /key: (\S+)/.exec(output)[1]`. Name a secret so the rule above cuts it; it is cut in this step's own output too. |
| `settle` | Milliseconds to wait after a `start` is ready, default 500. |

- **Marks** are strings: `"command:<text>"` or `"output:<text>"` numbers the first line of the command or the shown
  output that holds the text. One mark per step. `build.cjs` refuses a mark that names no shown line, so mark a line
  the trimmed output keeps, or widen `show`.
- **What capture refuses**: an output or command that would show a secret's full value or this machine's user name;
  a `start` with no `stop` words or no `ready`; a `start` that stops by itself before it is ready.
- **Each command stands alone.** The reader may run a step in a new window, so a command never relies on an `export`
  or `cd` from an earlier step: only on `shellVars` and its own `cwd`.

## Flows

As in role-guide, plus:

| Flow field | What |
|---|---|
| `base` | The address its screens open, when they are not full `http(s)://` addresses. |
| `cleanup` | Lines run when the flow ends, whatever happened, such as `["docker rm -f shop-demo-postgres >/dev/null 2>&1 \|\| true"]`, so a failed capture leaves no container running. The reader's own stop steps are ordinary command steps; `cleanup` is only the safety net and is not shown. |

A flow is one setup, started from nothing and stopped at its end: every `start` in it is stopped when it ends, so the
next flow can use the same ports. Put the reader's stop steps last in the flow (they run as ordinary commands), and
the checks that show it worked before them.

## Screens

Screens are role-guide shots. In a runbook their card shows the full local address (`http://127.0.0.1:8001/`),
since the reader opens it. Give `path` as a full address, or set the flow's `base`. For a local site with a
self-signed certificate, set `contextOptions: { ignoreHTTPSErrors: true }`.
