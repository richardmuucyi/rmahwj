// The runbook in one place: each tab's setup, its diagrams, and every command, screen and call with its marks and
// steps. Fields: references/spec.md in this skill, and the role-guide skill's references/spec.md for screens.

const site = {
  title: "<System>: run it on your machine",
  heading: "<System>: run it on your machine",
  label: "<System> runbook",
  date: "<d Mon yyyy>",
  meta: "Sample data only. Every account, key and secret is made up.",
  footer: "<System> runbook, <d Mon yyyy>.",
};

// The folders the reader names before any command; capture needs the same ones in its environment.
const shellVars = { SRC: "The folder that holds the repos." };

const diagrams = {
  "c4-context": "Who uses it, and what it uses",
  "c4-containers": "What runs on your machine",
  "<setup>": "<What talks to what when you try it>",
};
const c4 = { context: "c4-context", containers: "c4-containers" };

const tabs = [
  { id: "start", label: "Start", lead: "<What the system is, in one line.>",
    tables: [
      { title: "What to install", head: ["Tool", "Version", "What it is for"], rows: [["<tool>", "<version>", "<runs ...>"]] },
      { title: "Set these first", head: ["Variable", "What it is", "Type, with your own folder"],
        rows: [["SRC", shellVars.SRC, 'export SRC="$HOME/src"'],
               ["RUNBOOK", "This runbook's folder, unzipped.", 'export RUNBOOK="$HOME/Downloads/<runbook>"']] },
    ] },
  { id: "<setup>", label: "<Setup>", lead: "<What this setup shows, in one line.>",
    rules: ["<A hard rule, such as: start the gateway before the page.>"],
    diagrams: ["<setup>"] },
  { id: "trouble", label: "If it goes wrong", lead: "What went wrong while this page was made, and what fixed it.",
    tables: [{ title: "Problems and fixes", head: ["You see", "Why", "Do this"], rows: [["<message>", "<cause>", "<fix>"]] }] },
];

const flows = [
  { name: "start", noDiagram: "one-time setup: no parts talk to each other yet", shots: [
    { id: "tool-node", tab: "start", title: "Check Node",
      cmd: { run: "node --version" }, marks: ["output:v"], steps: ["You should see its version."] },
  ] },
  { name: "<setup>", diagram: "<setup>",
    cleanup: [/* "docker rm -f <name> >/dev/null 2>&1 || true" */],
    shots: [
      { id: "<setup>-start", tab: "<setup>", title: "Start <the part>",
        cmd: { start: "<command>", cwd: "$SRC/<repo>", ready: { url: "http://127.0.0.1:<port>/" }, ports: [0],
               stop: "Press Ctrl+C in its window." },
        marks: ["command:<text>", "output:<text>"], steps: ["<Start it in a new terminal window.>", "<Wait for this line.>"] },
      { id: "<setup>-page", tab: "<setup>", title: "<Open the page>", path: "http://127.0.0.1:<port>/",
        marks: [(p) => p.getByRole("heading").first()], steps: ["<What this shows.>"] },
    ] },
];

module.exports = { site, shellVars, diagrams, c4, tabs, flows };
