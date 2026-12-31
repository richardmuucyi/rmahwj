// Command steps in a runbook: each command is run for real in bash, its real output is kept with secrets and this
// machine's paths taken out, and every server a flow started is stopped, with its whole process tree, when the flow
// ends. Used by capture.cjs, which saves each step in shots.json for build.cjs.
//
// A command step in the spec (fields: references/spec.md):
//   { id, tab, title, cmd: { run: "npm ci", cwd: "$SRC/shop/web" }, marks: ["output:added"], steps: [...] }
//   { id, tab, title, cmd: { start: "uv run ...", cwd: "...", ready: { url: "http://127.0.0.1:8001/" },
//                            ports: [8000, 8001], stop: "Press Ctrl+C in its window." }, marks, steps }
const fs = require("fs");
const os = require("os");
const net = require("net");
const http = require("http");
const https = require("https");
const path = require("path");
const { spawn, spawnSync } = require("child_process");

const SECRET_VAR = /secret|token|password|passwd|key/i;
const JWT = /\beyJ[\w-]{6,}\.[\w-]{6,}\.[\w-]{6,}/g;
const short = (v) => `${String(v).slice(0, 6)}…`;

// On Windows the `bash` first on the PATH may be WSL's, which sees other paths and other tools: use Git Bash.
function findBash() {
  if (process.env.RUNBOOK_BASH) return process.env.RUNBOOK_BASH;
  if (process.platform !== "win32") return "bash";
  const git = (spawnSync("where", ["git"], { encoding: "utf8" }).stdout || "").split(/\r?\n/).find(Boolean);
  const found = [git && path.join(path.dirname(path.dirname(git)), "bin", "bash.exe"), "C:\\Program Files\\Git\\bin\\bash.exe"]
    .find((c) => c && fs.existsSync(c));
  if (!found) throw new Error("Git Bash not found: install Git for Windows, or set RUNBOOK_BASH to its bash.exe");
  return found;
}

// The values the spec's shellVars name, read from this process's environment; RUNBOOK is always the runbook folder.
function shellEnv(spec, dir) {
  const vals = { RUNBOOK: dir };
  const missing = [];
  for (const name of Object.keys(spec.shellVars || {})) {
    if (process.env[name]) vals[name] = process.env[name];
    else missing.push(name);
  }
  if (missing.length) throw new Error(`set ${missing.join(", ")} before capture (spec.shellVars says what each is)`);
  // Forward slashes: Git Bash, Windows programs and the reader's Mac or Linux shell all take them.
  for (const k of Object.keys(vals)) vals[k] = vals[k].replace(/\\/g, "/").replace(/\/$/, "");
  return vals;
}

const clean = (text) =>
  text.replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, "").replace(/\x1b\][^\x07]*\x07/g, "").replace(/\r\n/g, "\n")
    .split("\n").map((l) => l.split("\r").filter(Boolean).pop() || "").join("\n").replace(/\n+$/, "");

// This machine's paths become the variables the reader set ($SRC, $RUNBOOK) or ~, and secrets are cut short.
const escRe = (v) => v.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
// A Windows path can be printed as C:/a/b, C:\a\b or /c/a/b, in any case.
const pathRe = (v) => {
  // As typed, with backslashes, with doubled backslashes (as a JSON string or a log quotes a Windows path), and as
  // Git Bash writes a drive.
  const forms = [v, v.replace(/\//g, "\\"), v.replace(/\//g, "\\\\"), v.replace(/^([A-Za-z]):/, (_, d) => `/${d.toLowerCase()}`)];
  return new RegExp([...new Set(forms)].map(escRe).join("|"), process.platform === "win32" ? "gi" : "g");
};
function maskText(text, shell, secrets, extra = []) {
  let t = text;
  const places = Object.entries(shell).sort((a, b) => b[1].length - a[1].length);
  for (const [k, v] of places) t = t.replace(pathRe(v), () => `$${k}`);
  t = t.replace(pathRe(os.homedir().replace(/\\/g, "/")), () => "~");
  for (const [k, v] of Object.entries(secrets)) if (SECRET_VAR.test(k) && v && String(v).length >= 6) t = t.split(String(v)).join(short(v));
  t = t.replace(JWT, (m) => short(m));
  for (const re of extra) t = t.replace(new RegExp(re.source, re.flags.includes("g") ? re.flags : re.flags + "g"), (m) => short(m));
  return t;
}

// What must never reach the page: a secret's full value, or this machine's user name.
function leaks(text, secrets) {
  const found = [];
  for (const [k, v] of Object.entries(secrets)) if (SECRET_VAR.test(k) && v && String(v).length >= 6 && text.includes(String(v))) found.push(`the value of ${k}`);
  const user = os.userInfo().username;
  if (user.length >= 3 && text.toLowerCase().includes(user.toLowerCase())) found.push(`this machine's user name (${user})`);
  return found;
}

// Long output keeps its first and last lines, with a line saying how many were left out between them. With `from`,
// it starts at the first line holding that text instead (an error if no line does, so a changed message is noticed).
function trim(text, show = {}) {
  if (show === "all") return text;
  let lines = text.split("\n"), before = [];
  if (show.from !== undefined) {
    const at = lines.findIndex((l) => l.includes(show.from));
    if (at < 0) throw new Error(`show.from: no output line holds "${show.from}"`);
    if (at > 0) before = [leftOut(at)];
    lines = lines.slice(at);
  }
  const head = show.head ?? 12, tail = show.tail ?? (show.from !== undefined ? 0 : 8);
  if (lines.length <= head + tail + 1) return [...before, ...lines].join("\n");
  return [...before, ...lines.slice(0, head), leftOut(lines.length - head - tail), ...(tail ? lines.slice(-tail) : [])].join("\n");
}
const leftOut = (n) => `… ${n} line${n === 1 ? "" : "s"} left out …`;

// The command as the reader types it: the folder first, then each line.
const typed = (c) => [c.cwd && `cd "${c.cwd}"`, ...String(c.run ?? c.start).split("\n")].filter(Boolean).join("\n");
const script = (c) => `set -eo pipefail\n${c.cwd ? `cd "${c.cwd}"\n` : ""}${c.run ?? c.start}`;

const portOpen = (port) => new Promise((resolve) => {
  const s = net.connect({ port, host: "127.0.0.1" });
  s.setTimeout(800);
  s.on("connect", () => { s.destroy(); resolve(true); });
  s.on("error", () => resolve(false));
  s.on("timeout", () => { s.destroy(); resolve(false); });
});

// An answer of any status counts: the server is up. Self-signed local certificates are accepted.
const answers = (url) => new Promise((resolve) => {
  const lib = url.startsWith("https:") ? https : http;
  const r = lib.get(url, { rejectUnauthorized: false, timeout: 2000 }, (res) => { res.resume(); resolve(res.statusCode); });
  r.on("error", () => resolve(0));
  r.on("timeout", () => { r.destroy(); resolve(0); });
});

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Windows' list of processes: id, parent, and when each started (ms since 1970).
function processTable() {
  const r = spawnSync("powershell", ["-NoProfile", "-Command",
    'Get-CimInstance Win32_Process | ForEach-Object { "$($_.ProcessId) $($_.ParentProcessId) $(([DateTimeOffset]$_.CreationDate).ToUnixTimeMilliseconds())" }'],
    { encoding: "utf8", windowsHide: true });
  return (r.stdout || "").split(/\r?\n/).map((l) => l.trim().split(/\s+/).map(Number)).filter(([pid]) => pid).map(([pid, parent, born]) => ({ pid, parent, born }));
}

// Every process below `root`, parents before children, from Windows' own parent links.
function descendants(root, table = processTable()) {
  const kids = new Map();
  for (const { pid, parent } of table) if (pid !== parent) kids.set(parent, [...(kids.get(parent) || []), pid]);
  const seen = new Set([root]);
  const out = [];
  const walk = (p) => { for (const c of kids.get(p) || []) if (!seen.has(c)) { seen.add(c); out.push(c); walk(c); } };
  walk(root);
  return out;
}

// The processes listening on a port, from netstat.
function listeners(port) {
  const r = spawnSync("netstat", ["-ano", "-p", "TCP"], { encoding: "utf8", windowsHide: true });
  const re = new RegExp(`^\\s*TCP\\s+\\S+:${port}\\s+\\S+\\s+LISTENING\\s+(\\d+)`, "i");
  return [...new Set((r.stdout || "").split(/\r?\n/).map((l) => re.exec(l)?.[1]).filter(Boolean).map(Number))];
}

const taskkill = (pids) => pids.length && spawnSync("taskkill", ["/F", ...pids.flatMap((p) => ["/PID", String(p)])], { stdio: "ignore", windowsHide: true });

// Stops a started command and everything it started. Parents go first, so none can start a replacement child.
// Windows' parent links are not enough on their own: when Git Bash runs a script (npm is one), the process that ran it
// exits and its children lose their parent: `taskkill /T` then stops the launcher and leaves the server on its port. So whatever still listens on the step's ports is stopped too, with every ancestor of it
// that started after the step did: capture refused to start while those ports were taken, so those are this step's.
function killTree(pid, ports = [], since = 0) {
  if (process.platform !== "win32") { try { process.kill(-pid, "SIGTERM"); } catch {} return; }
  let table = processTable();
  taskkill([pid, ...descendants(pid, table)]);
  const held = ports.flatMap(listeners);
  if (!held.length) return;
  table = processTable();
  const byPid = new Map(table.map((p) => [p.pid, p]));
  const chain = new Set();
  for (const l of held) {
    for (let p = byPid.get(l); p && p.born >= since && !chain.has(p.pid) && p.pid !== process.pid; p = byPid.get(p.parent)) chain.add(p.pid);
  }
  const tops = [...chain].filter((p) => !chain.has(byPid.get(p)?.parent));
  taskkill([...tops, ...[...chain].filter((p) => !tops.includes(p))]);
  for (const t of tops) taskkill(descendants(t));
}

class Runner {
  constructor(spec, dir) {
    this.dir = dir;
    this.bash = findBash();
    this.shell = shellEnv(spec, dir);
    this.env = { ...process.env, ...this.shell };
    this.logs = fs.mkdtempSync(path.join(os.tmpdir(), "runbook-logs-"));
    this.running = [];
  }

  async item(s, ctx) {
    const c = s.cmd;
    if ((c.run === undefined) === (c.start === undefined)) throw new Error("a cmd needs exactly one of run or start");
    const t0 = Date.now();
    const out = c.run !== undefined ? await this.run(s, c) : await this.start(s, c, ctx);
    // Saved first, so a secret the command prints and saves is cut short in its own output too.
    if (c.save) c.save(clean(out.text), ctx.vars);
    const secrets = { ...this.shell, ...ctx.vars };
    const output = maskText(trim(clean(out.text), c.show), this.shell, secrets, c.mask);
    const command = typed(c);
    const bad = leaks(output + "\n" + command, secrets);
    if (bad.length) throw new Error(`the output would show ${bad.join(" and ")}: mask it (cmd.mask, or a variable named with SECRET, TOKEN, PASSWORD or KEY)`);
    const seconds = Math.round((Date.now() - t0) / 1000);
    const entry = { kind: "cmd", mode: c.run !== undefined ? "run" : "start", command, output, seconds, ...(c.stop ? { stop: c.stop } : {}), ...(out.exit !== undefined ? { exit: out.exit } : {}) };
    return { entry, line: `${entry.mode} exit ${out.exit ?? "-"} ${seconds}s, ${output.split("\n").length} lines shown${out.note ? `, ${out.note}` : ""}` };
  }

  run(s, c) {
    return new Promise((resolve, reject) => {
      const ch = spawn(this.bash, ["-c", script(c)], { env: this.env, windowsHide: true });
      let text = "";
      ch.stdout.on("data", (d) => (text += d));
      ch.stderr.on("data", (d) => (text += d));
      const limit = setTimeout(() => { killTree(ch.pid); reject(new Error(`still running after ${(c.timeout ?? 600000) / 1000}s (raise cmd.timeout, or make it a start)`)); }, c.timeout ?? 600000);
      ch.on("error", (e) => { clearTimeout(limit); reject(e); });
      ch.on("close", (code) => {
        clearTimeout(limit);
        fs.writeFileSync(path.join(this.logs, `${s.id}.log`), text);
        const want = c.expect ?? 0;
        if (code !== want) reject(new Error(`exited ${code}, expected ${want}: ${clean(text).split("\n").slice(-4).join(" | ").slice(0, 300)}`));
        else resolve({ text, exit: code });
      });
    });
  }

  async start(s, c, ctx) {
    if (!c.stop) throw new Error('a start needs cmd.stop, the words that tell the reader how to stop it, such as "Press Ctrl+C in its window."');
    if (!c.ready || (!c.ready.url && !c.ready.line)) throw new Error("a start needs cmd.ready: { url } or { line }, so capture knows when it is up");
    // Something already listening would make the readiness check pass for the wrong program.
    for (const port of c.ports || []) if (await portOpen(port)) throw new Error(`port ${port} is already in use: stop what holds it first`);
    if (c.ready.url && (await answers(c.ready.url))) throw new Error(`${c.ready.url} already answers: stop what serves it first`);
    const t0 = Date.now() - 1000;
    const ch = spawn(this.bash, ["-c", script(c)], { env: this.env, windowsHide: true, detached: process.platform !== "win32" });
    const proc = { id: s.id, ch, c, text: "", exited: null, t0 };
    ch.stdout.on("data", (d) => (proc.text += d));
    ch.stderr.on("data", (d) => (proc.text += d));
    ch.on("close", (code) => (proc.exited = code ?? "signal"));
    this.running.push({ flow: ctx.flow.name, proc });
    const until = Date.now() + (c.timeout ?? 120000);
    for (;;) {
      if (proc.exited !== null) throw new Error(`stopped by itself (exit ${proc.exited}) before it was ready: ${clean(proc.text).split("\n").slice(-4).join(" | ").slice(0, 300)}`);
      const lineOk = !c.ready.line || clean(proc.text).includes(c.ready.line);
      const urlOk = !c.ready.url || (await answers(c.ready.url)) > 0;
      if (lineOk && urlOk) break;
      if (Date.now() > until) throw new Error(`not ready after ${(c.timeout ?? 120000) / 1000}s: ${clean(proc.text).split("\n").slice(-4).join(" | ").slice(0, 300)}`);
      await sleep(500);
    }
    await sleep(c.settle ?? 500);
    return { text: proc.text, note: `ready${c.ready.url ? ` at ${c.ready.url}` : ""}` };
  }

  // Stops every server the flow started, newest first, and checks that each one's ports and address are free again:
  // a child that outlives its parent would keep serving the next flow.
  async stopFlow(flowName) {
    const problems = [];
    const mine = this.running.filter((r) => r.flow === flowName).reverse();
    this.running = this.running.filter((r) => r.flow !== flowName);
    for (const { proc } of mine) {
      fs.writeFileSync(path.join(this.logs, `${proc.id}.log`), proc.text);
      killTree(proc.ch.pid, proc.c.ports, proc.t0);
      const until = Date.now() + 15000;
      for (;;) {
        const busy = [];
        for (const port of proc.c.ports || []) if (await portOpen(port)) busy.push(`port ${port}`);
        if (proc.c.ready.url && (await answers(proc.c.ready.url))) busy.push(proc.c.ready.url);
        if (!busy.length) break;
        if (Date.now() > until) { problems.push(`${proc.id}: ${busy.join(" and ")} still answering after it was stopped`); break; }
        await sleep(500);
      }
    }
    return problems;
  }

  // A flow's cleanup lines (such as `docker rm -f <name>`) run whatever happened, so a failed capture leaves nothing.
  async cleanup(flow) {
    const problems = [];
    for (const line of flow.cleanup || []) {
      const r = spawnSync(this.bash, ["-c", line], { env: this.env, encoding: "utf8", windowsHide: true, timeout: 120000 });
      if (r.status !== 0) problems.push(`cleanup "${line}" exited ${r.status}: ${(r.stderr || r.stdout || "").trim().slice(0, 200)}`);
    }
    return problems;
  }

  stopAll() {
    for (const { proc } of this.running) killTree(proc.ch.pid, proc.c.ports, proc.t0);
    this.running = [];
  }
}

module.exports = { Runner, findBash, maskText, leaks, trim, clean, typed, portOpen, answers };
