---
name: role-guide
description: "Make a plain, step-by-step user guide for a web app, one tab per role: what each role can do and where, a real screenshot for every step with numbered red rings on what to click, one D2 flow or sequence diagram per flow, built as one plain HTML page; then independent reviewer agents check the text against the code, every screenshot against its steps, coverage (every action, every flow, every page reachable from its role's menu) and the diagrams. Use whenever someone wants a user guide, walkthrough, how-to, 'dummy guide', onboarding guide, training material or screenshot tour of an app, by role or for 'each user type', with screenshots, pointers, circles or annotations, even if they never say 'role'. Also covers the endpoints other systems call (a token or webhook endpoint a partner's backend uses): a tab per calling system with real requests and answers, when someone asks for an API part of the guide. NOT for a full API reference or OpenAPI docs, a single screenshot, a slide deck, or a guide to a third-party product you cannot run."
---

# Role guide

One HTML page that shows a new user of an app what their role can do and how: a tab per role, a short table of
actions and where they live, a diagram per flow, then one screenshot per step with numbered red rings matching the
numbered steps under it. It is a "dummy guide": the reader knows nothing, so the words are few and plain and the
pictures do the work.

When other systems call the app (a customer's backend fetching a token, a partner posting a webhook), they get a tab
too, named for the caller: what it can call, its rules, an errors table, a diagram, then each call as a real request
and the real answer, with numbered red marks on the lines that matter. The calls are sent to the sample app when the
guide is captured, so the answers shown are what the app gives, not what a doc says it gives.

The page is only as good as its truth. Every past miss came from trusting the build instead of checking it: a
guide whose text the code contradicted, four flows with no diagram, two pages the guide pointed at that no menu
reached, badges sitting on the words they pointed to, a dropdown that closed before the picture was taken. The
scripts and the reviewers below exist to catch those.

## What is where

| Path | What it does |
|---|---|
| `scripts/capture.cjs` | Takes every shot in the spec: signs in, does the steps, rings the marks, places badges off text, crops. |
| `scripts/api.cjs` | Used by capture for API calls: sends a call, masks secrets in the answer, writes the request as curl. |
| `scripts/build.cjs` | Writes the page, puts the plain style in it (`page.cjs`) and checks it. Refuses a flow with no diagram, marks that do not match steps, a missing picture or diagram, a call mark that names no line. |
| `scripts/page.cjs`, `assets/page.css` | The page's plain style, light and dark, and the check that the page loads nothing from another address. To use your own colours, see `style` in `references/spec.md`. |
| `scripts/pack.cjs` | Zips the guide folder to hand over. Refuses tool leftovers (`leftovers.cjs`: dot folders such as `.playwright-cli/`, `*.review.png`, copied templates) and an unbuilt page; `build.cjs` refuses the same leftovers. |
| `scripts/look.cjs` | Opens the built page: every tab at 1440 and 390 px, and dark. Console errors, sideways scroll, broken pictures. |
| `scripts/selftest.cjs` | Shows each check failing on a bad case. Run it after changing a script. |
| `references/spec.md` | The spec file's fields, with examples. Read before writing the spec. |
| `references/reviewers.md` | The reviewer briefs and the final trace. Read before step 7. |
| `assets/guide-spec.template.cjs` | A starter spec to copy. |
| `assets/c4/` | The two C4 diagrams' starters (context, containers), their shared classes and the actor icons. |
| `BACKLOG.md` | Checks a script could do but does not yet. |

Scripts run with Node from a folder where `playwright` resolves (the app's repo root usually has it) and use the
installed Edge or Chrome, else Playwright's Chromium. `<skill>` below means this skill's folder.

## Steps

**1. Agree the scope.** Name each reader (the roles) and quote what the request says they need. Find how to run
the app with **sample data only**: a demo or fake mode, seeded test accounts, a local stack. Never sign in with a
real person's account or against production: the pictures will be shared. If the app cannot run locally with
sample data, stop and say so. When the sample mode differs from the real one (a stand-in sign-in, one environment
only), list the screens it cannot show under "Not shown" in `coverage.md`, describe them in words in the guide
only where the code confirms them, and tell the user what a fuller demo would need. Run `git status --short` in the
app's repo now and keep the output: at the end, the same command must print the same lines.

**2. Read the roles and actions from the code, not the docs.** Routes or pages, the permission checks on each,
the menu and which roles see each item, the buttons and forms. Write `coverage.md` in the guide folder: one row per
action, with the role(s), the page, the menu path that reaches it, and the flow it belongs to. Mark any page a role
uses that its menu does not reach: that is a gap in the app, not in the guide, so report it to the user and do not
paper over it with a typed address.

Then list every route handler (API routes, form posts, webhooks) and sort each into one of two kinds, by who
authenticates to it: **internal**, called only by the app's own pages with a signed-in session, or **outside**,
called by another system or a person's script (a client credential, an API key, a webhook signature, or no
authentication at all, such as a health check). Write both lists in `coverage.md`. Internal routes are covered by the
pages that call them and get no API entry. Each outside endpoint belongs on a caller's tab (step 4); if there are
none, say so in `coverage.md` and in the reply. For each outside endpoint, record its actual caller, found where it
is called (a Dockerfile health check, a client script, the app's docs for partners), not guessed from its path or
from which tab it would fit: a health route that looks like part of a partner's API may be called only by the
platform.

**3. Pick the guide folder.** `design/guide/` or `docs/guide/` in the app's repo, unless the user names one. If the
repo's rules keep HTML, pictures or generated files out of git (read its `AGENTS.md` or `CLAUDE.md` and the user's
global instructions), add the folder to `.git/info/exclude` before writing anything, and never commit it. If the
repo cannot take the guide (another session holds uncommitted work there, or its rules forbid it), ask the user for a
folder outside it. Never leave the guide in a scratch or temp folder: a cleanup deletes it, and the user has to
notice and ask for a copy.

**4. Write the spec** (`guide-spec.cjs`, from `assets/guide-spec.template.cjs`; fields in `references/spec.md`):
tabs, one per role plus a Start tab (sign in, home, moving around) and a tab for any public side; flows of shots,
each shot with the account, the page, any actions, the marks to ring and one step per mark. Write tight: a lead of
one line per tab, actions of a few words, steps of one short sentence. No paragraph anywhere.

For outside endpoints, add one tab per kind of caller ("Partner backend", not "API"), a row for it in the roles
table, and a flow of `call` items: the call that works first, then the most common refusal, each with the status
it must get. The flow's `vars()` gets the caller's credential the way a real caller would (an admin creates it in
the app), so no secret is typed into the spec. Give the tab the caller's rules (limits, lockouts, where the token
goes), an errors table from the handler's own status codes (`tables`), and a diagram of what each answer means.
Keep each rule to one short line, and each errors-table "When" cell to the common case in one line ("The client ID
or secret is missing, wrong, expired or revoked."): the full list of cases stays in the app's own docs. An endpoint
only a machine calls (a health or readiness check) gets one line on the Start tab, not a tab of its own: no person
reads its answer. Write `publicBase` as a placeholder such as `https://<app_host>`, so the demo's address is never
shown.

**5. Capture.** Start the app, then from its repo root:

    BASE=<app url> node <skill>/scripts/capture.cjs <guide-dir> [shot-id ...]

Fix every `FAIL` (a mark that is not on the page means the spec or the app is wrong). Open every shot it reports
with a badge on text or a ring, or as `TALL`, and the first few shots of each flow, and look: is the ring on the
thing the step names, is a menu or dialog open when the step says open it? Rings inside a modal dialog or popover
are drawn in it; a menu stays open because the capture never resizes the page. A badge that has to sit on text can
be sent to another side with the shot's `badges` field.

Calls are sent with plain `fetch`, with no browser session, as a real caller sends them. Capture fails a call that
gets a status other than its `expect`, and one whose request or answer would show a full secret or token: values
named with SECRET, TOKEN, PASSWORD or KEY are cut to six characters, and curl shows `$NAME` in their place. Read
each saved call in `shots.json`, or on the built page, as you would look at a screenshot.

A shot id reruns its whole flow, and a flow that adds or changes data will not repeat on data it already changed.
Give the spec a `reset` (an API call, a reset link, a restart of the demo) or restart the sample data yourself before
a full capture, and use `setup` to hide development overlays such as a framework's dev badge.

**6. Diagrams.** One per flow, drawn with the `d2-diagram` skill of the `diagram-skills` plugin (its pipeline, its `# SOURCE:` lines and its own
reviewer), saved as `<guide-dir>/diagrams/<name>.d2` and `.svg`. Few words on each: one point per picture, role
colours from one shared class file, a flow chart for states and choices, a sequence diagram for who-asks-whom. Cite
the code for what the app does; a README or spec says what was meant, and the code is what ships. Render each
with `--pad 20`: d2's own margin of 100 px makes the words tiny on a phone. Draw top to bottom: a wide left-to-right diagram shrinks to unreadable at page width (`build.cjs` warns `WIDE`). Give every flow
`diagram:` or, rarely, `noDiagram: "<reason>"`. Then build and look:

    node <skill>/scripts/build.cjs <guide-dir>
    node <skill>/scripts/look.cjs <guide-dir>

Both must exit 0. Open a few of the screenshots `look.cjs` saves. Run the d2 visual review with
`--out-dir <a temp folder>` and from outside the guide folder: its screenshot and the browser's `.playwright-cli/` land
where it writes and runs, and `build.cjs` refuses a guide folder that holds them.

Every guide also opens with two C4 diagrams on its first tab, under "How does it fit together?", so a new reader sees
what the app is and what it talks to before any step. Copy `<skill>/assets/c4/` into `<guide-dir>/diagrams/`, then
draw them with the `d2-diagram` skill as for the flows:

- **Context** (`c4.context`): the app as one box, each role from the roles table as a person, and every system the
  app calls or is called by, named as those systems name themselves. One arrow per relationship: what it does, then
  how (`"sends feedback\n[HTTPS]"`).
- **Containers** (`c4.containers`): inside the app's boundary, each part that runs or stores data on its own (a web
  app, an API, a worker, a database, a queue), with its technology (`[Container: Python, FastAPI]`). Read them from
  the deployment files (`compose.yaml`, `Dockerfile`, Kubernetes manifests) and the code that connects them, not from
  a README. An app that is one process with no store of its own sets `c4.noContainers: "<reason>"` instead.

Labels are a name and a bracketed type, never a sentence: the guide's steps carry the detail. People are the
`person` class (an icon), never `shape: person`. Every box and arrow gets a `# SOURCE:` line citing the file it comes
from, as `<file>@<commit>:<line>` when the working tree differs from the commit (a reviewer reading the working
tree otherwise finds every line number off); `build.cjs` refuses a C4 source without one. Leave out the component level: a guide's readers use the app,
they do not change its code.

**7. Review with fresh agents.** Send the four reviewers in `references/reviewers.md` in one message, so they run
at once: text against code, shots against steps, coverage, and the diagram reviewers (one per diagram, or up to
three small ones per agent when there are many). Each gets only
what its brief lists, never your reasoning. When they report, open each flagged item and confirm it before fixing
(reviewers are wrong sometimes); fix, recapture what changed, rebuild, rerun `look.cjs`. A finding that needs the
app changed (a missing menu item, a wrong label in the app) goes to the user as a question, with the fix proposed.

**8. Trace and hand over.** Give a fresh agent the user's request word for word and the finished guide, and have
it write the trace rows (brief in `references/reviewers.md`). Stop every server you started by its process ID with
its whole process tree (`taskkill //PID <pid> //T //F` on Windows): stopping the shell that launched it can leave the
server running. Compare `git status --short` with the output from step 1. Hand the guide over as one zip made by
`node <skill>/scripts/pack.cjs <guide-dir> <out.zip>`, never zipped by hand: it refuses tool leftovers. In the reply:
the guide folder and the zip (the page links its pictures and diagrams), what each check showed, anything flagged and left, app
gaps found, and the trace. The guide is for people: say that a person, ideally
one of each role, should read it before it is shared, and that the agents cannot judge whether a new user
understands it.

## When the app changes

Rerun capture for the flows that changed, rebuild, rerun `look.cjs`, and rerun the text-against-code and coverage
reviewers on the changed tabs. A guide whose pictures are older than the app's last change is stale.
