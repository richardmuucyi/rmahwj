// Writes the runbook page from runbook-spec.cjs, shots.json and the rendered diagrams, then puts the plain style in it
// and checks it, through the role-guide skill's build (screens, API calls, diagrams, C4, tool leftovers) with command
// cards added.
//
//   node build.cjs <runbook-dir>
//
// Refuses (exit 1), besides everything role-guide's build refuses, when:
//   - a command step was never run (run capture.cjs), or a mark names no line of its command or output;
//   - a command or its stop words changed in the spec since capture, so the page would show what was not run;
//   - a start step has no `stop` words, so the reader is not told how to stop it;
//   - a command uses a variable the reader is never told to set: every $NAME must be one of spec.shellVars (or
//     RUNBOOK, HOME, PWD, PATH, or set in the same command), and each one used must appear in the first tab's tables.
const fs = require("fs");
const path = require("path");
const { build, esc, markLine, numbered } = require(path.resolve(__dirname, "..", "..", "role-guide", "scripts", "build.cjs"));
const { typed } = require("./commands.cjs");

const dir = path.resolve(process.argv[2] || "");
if (!process.argv[2] || !fs.existsSync(path.join(dir, "runbook-spec.cjs"))) {
  console.error("usage: node build.cjs <runbook-dir>  (no runbook-spec.cjs there)");
  process.exit(2);
}
const spec = require(path.join(dir, "runbook-spec.cjs"));
const ALWAYS = new Set(["HOME", "PWD", "PATH"]);
const firstTabText = JSON.stringify(spec.tabs[0]?.tables || []);

function varProblems(s) {
  const c = s.cmd;
  const text = [c.cwd, c.run, c.start].filter(Boolean).join("\n");
  // Set in the command itself: an assignment (NAME=, export NAME=) or a loop variable (for NAME in).
  const setHere = new Set([
    ...[...text.matchAll(/(?:^|[\s;&|(])(?:export\s+)?([A-Za-z_]\w*)=/g)].map((m) => m[1]),
    ...[...text.matchAll(/\bfor\s+([A-Za-z_]\w*)\s+in\b/g)].map((m) => m[1]),
  ]);
  const used = new Set([...text.matchAll(/\$\{?([A-Za-z_]\w*)/g)].map((m) => m[1]));
  const out = [];
  for (const v of used) {
    if (ALWAYS.has(v) || setHere.has(v)) continue;
    if (v !== "RUNBOOK" && !(v in (spec.shellVars || {}))) out.push(`command ${s.id}: $${v} is never set for the reader: add it to spec.shellVars and the first tab, or set it in this command`);
    else if (!firstTabText.includes(v)) out.push(`command ${s.id}: $${v} is not explained on the first tab: list it in a table there ("Set these first")`);
  }
  return out;
}

const cmd = {
  noun: "commands",
  check(s, m) {
    const out = varProblems(s);
    if (!m || m.kind !== "cmd") return [...out, `command ${s.id}: not run yet (run capture.cjs)`];
    if (m.command !== typed(s.cmd) || (m.stop || "") !== (s.cmd.stop || "")) out.push(`command ${s.id}: changed in the spec since it was captured: capture ${s.id} again`);
    for (const mk of s.marks || []) {
      const L = markLine(m, mk);
      if (!L || !["command", "output"].includes(L.part)) out.push(`command ${s.id}: mark "${mk}" names no line (use command:<text> or output:<text>)`);
    }
    if (m.mode === "start" && !m.stop) out.push(`command ${s.id}: a start with no stop words: say how to stop it (cmd.stop)`);
    return out;
  },
  render(s, m, i) {
    const took = m.seconds >= 20 ? `took about ${m.seconds >= 90 ? `${Math.round(m.seconds / 60)} min` : `${m.seconds} s`}` : "";
    const note = [m.mode === "start" ? "keeps running: give it its own terminal window" : "", took].filter(Boolean).join(" · ");
    const output = m.output ? numbered(m, s, "output") : `<span class="ln"><span class="tx">(no output)</span></span>`;
    return `<div class="card shot cmd" id="${s.id}">
  <div class="cardhead"><h3><span class="num">${i}.</span> ${esc(s.title)}</h3>${note ? `<span class="caption">${esc(note)}</span>` : ""}</div>
  <p class="caption">Type</p><pre class="code">${numbered(m, s, "command")}</pre>
  <p class="caption">You should see</p><pre class="code">${output}</pre>
  ${m.mode === "start" ? `<p class="caption"><b>To stop it:</b> ${esc(m.stop)}</p>` : ""}
  <ol class="steps">${s.steps.map((t) => `<li>${esc(t)}</li>`).join("")}</ol>
</div>`;
  },
};

const stepsCaption = (items) => items.some((s) => s.cmd)
  ? "Type each command in a terminal: Git Bash on Windows, Terminal on a Mac or Linux. The red numbers on each command, its output and each screen match the numbered steps under it. Every output is real, from the run that made this page; long output is shortened and secrets are cut short."
  : undefined;

process.exit(build(dir, { specFile: "runbook-spec.cjs", kinds: { cmd }, stepsCaption, navLabel: "Sections" }));
