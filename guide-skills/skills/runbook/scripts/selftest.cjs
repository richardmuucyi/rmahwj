// Shows each check this skill adds failing on a bad case and passing on a good one. Run it from a folder where
// `playwright` resolves, after changing a script:   node selftest.cjs        (exit 0 when every case behaves)
// The checks it reuses from role-guide (rings, badges, API calls, C4, leftovers) are in role-guide's own self-test.
const fs = require("fs");
const os = require("os");
const net = require("net");
const path = require("path");
const { spawn, spawnSync } = require("child_process");
const C = require("./commands.cjs");

let failed = 0;
const check = (ok, name) => { console.log(`${ok ? "pass" : "FAIL"} ${name}`); if (!ok) failed++; };

function units() {
  if (process.platform === "win32") {
    const b = C.findBash();
    check(!/system32|windowsapps/i.test(b) && fs.existsSync(b), `Git Bash is used, never WSL's bash (${b})`);
  }
  const shell = { SRC: "C:/work/src", RUNBOOK: "C:/work/src/app/docs/runbook" };
  // Windows prints a drive letter in either case; elsewhere a path's case counts.
  const drive = process.platform === "win32" ? "c" : "C";
  const m = C.maskText(`a C:\\work\\src\\x b ${drive}:/work/src/app/docs/runbook/demo c /c/work/src/y`, shell, {});
  check(m === "a $SRC\\x b $RUNBOOK/demo c $SRC/y", `paths become the reader's variables in every form (${m})`);
  const quoted = C.maskText('last modified: "\\\\?\\\\C:\\\\work\\\\src\\\\x"', shell, {});
  check(!/work/.test(quoted) && quoted.includes("$SRC"), `a path quoted with doubled backslashes is masked too (${quoted})`);
  const home = C.maskText(path.join(os.homedir(), "AppData"), {}, {});
  check(home.startsWith("~") && C.leaks(home, {}).length === 0, `the home folder becomes ~ (${home})`);
  check(C.leaks(`by ${os.userInfo().username}`, {}).length === 1, "control: the user name check fires on the user name");
  const sec = C.maskText("key sk-made-up-0123456789 jwt eyJhbGciOiJIUzI1NiJ9.eyJpc3MiOiJ4eXoifQ.c2lnbmF0dXJl", {}, { SITE_KEY: "sk-made-up-0123456789" });
  check(!sec.includes("0123456789") && !sec.includes("c2lnbmF0dXJl"), `secrets and tokens are cut short (${sec})`);
  check(C.leaks("sk-made-up-0123456789", { SITE_KEY: "sk-made-up-0123456789" }).length === 1, "control: the leak check fires on a full secret");
  const t = C.trim(Array.from({ length: 30 }, (_, i) => `l${i}`).join("\n"));
  check(t.split("\n").length === 21 && t.includes("10 lines left out"), "long output keeps its head and tail");
  const long = Array.from({ length: 30 }, (_, i) => `l${i}`).join("\n");
  const f = C.trim(long, { from: "l20", head: 3 });
  check(f.split("\n")[0] === "… 20 lines left out …" && f.split("\n")[1] === "l20" && f.includes("7 lines left out") && !f.includes("l29"), "show.from starts the output at that line");
  let missing = "";
  try { C.trim(long, { from: "not there" }); } catch (e) { missing = e.message; }
  check(/no output line holds/.test(missing), "show.from refuses text no line holds");
  check(C.trim(long, { from: "l1", head: 3 }).startsWith("… 1 line left out …"), "one line left out is said in the singular");
  check(C.clean("50%\r100%\n\x1b[32mdone\x1b[0m") === "100%\ndone", "progress lines and colours are cleaned");
}

const freePort = () => new Promise((r) => { const s = net.createServer().listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => r(p)); }); });

function writeRunbook(dir, { items, firstTables, flowExtra = "" }) {
  fs.mkdirSync(path.join(dir, "diagrams"), { recursive: true });
  for (const n of ["ctx", "box"]) {
    fs.writeFileSync(path.join(dir, "diagrams", `${n}.svg`), '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"></svg>');
    fs.writeFileSync(path.join(dir, "diagrams", `${n}.d2`), "# SOURCE: test = selftest.cjs:1\na -> b\n");
  }
  fs.writeFileSync(path.join(dir, "runbook-spec.cjs"), `module.exports = {
    site: { title: "Test runbook" }, shellVars: { WORK: "A made-up folder." },
    diagrams: { ctx: "Context", box: "Containers" }, c4: { context: "ctx", containers: "box" },
    tabs: [{ id: "start", label: "Start", lead: "L", tables: ${JSON.stringify(firstTables)} }],
    flows: [{ name: "f", noDiagram: "test", ${flowExtra} shots: [${items}] }] };`);
}

const runNode = (script, args, env) => new Promise((resolve) => {
  const ch = spawn(process.execPath, [path.join(__dirname, script), ...args], { env: { ...process.env, ...env } });
  let out = "";
  ch.stdout.on("data", (d) => (out += d));
  ch.stderr.on("data", (d) => (out += d));
  ch.on("close", (status) => resolve({ status, out }));
});

async function endToEnd() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "runbook-selftest-"));
  const work = fs.mkdtempSync(path.join(os.tmpdir(), "runbook-selftest-work-"));
  const P = await freePort();
  // A server two shells deep, as `uv run` starts python which starts the app: stopping must reach the grandchild.
  fs.writeFileSync(path.join(dir, "srv.js"), `require("http").createServer((q, r) => r.end("up")).listen(+process.argv[2], "127.0.0.1", () => console.log("listening on " + process.argv[2]));`);
  const TABLES = [{ title: "Set these first", head: ["Variable", "What"], rows: [["WORK", "A made-up folder."], ["RUNBOOK", "This folder."]] }];
  const good = `
    { id: "hello", tab: "start", title: "Say hello", cmd: { run: 'echo "made-up-token-value-$((123000 + 456))"; echo "in $WORK"', cwd: "$WORK",
      save: (out, vars) => { vars.DEMO_TOKEN = out.split("\\n")[0]; } }, marks: ["output:in $WORK"], steps: ["It names the folder."] },
    { id: "again", tab: "start", title: "Again", cmd: { run: 'echo "token made-up-token-value-$((123000 + 456))"' }, marks: ["output:token"], steps: ["Cut short."] },
    { id: "serve", tab: "start", title: "Serve", cmd: { start: 'bash -c "node \\"$RUNBOOK/srv.js\\" ${P}"', ready: { url: "http://127.0.0.1:${P}/" }, ports: [${P}], stop: "Press Ctrl+C." },
      marks: ["command:srv.js", "output:listening"], steps: ["Start it.", "Wait for this."] },`;
  writeRunbook(dir, { items: good, firstTables: TABLES });
  let r = await runNode("capture.cjs", [dir], { WORK: work });
  const saved = fs.existsSync(path.join(dir, "shots.json")) ? fs.readFileSync(path.join(dir, "shots.json"), "utf8") : "";
  check(r.status === 0 && /ok {3}serve start/.test(r.out), `capture runs commands and starts a server (${r.out.trim().split("\n").filter((l) => /FAIL|STOP/.test(l)).join(" | ") || "ok"})`);
  check(saved.includes("in $WORK") && !saved.includes(work.replace(/\\/g, "/")), "the output shows $WORK, never this machine's folder");
  check(saved.includes("made-u…") && !saved.includes("made-up-token-value-123456"), "a saved token is cut short, in its own output and later ones");
  check(!(await C.portOpen(P)), "the server, two shells deep, is stopped when its flow ends");
  // Control: the port check does see a server that is up.
  const held = net.createServer().listen(P, "127.0.0.1");
  await new Promise((x) => held.on("listening", x));
  check(await C.portOpen(P), "control: the port check sees a server that is up");
  r = await runNode("capture.cjs", [dir], { WORK: work });
  check(r.status === 1 && new RegExp(`port ${P} is already in use`).test(r.out), "capture refuses to start where a port is already taken");
  held.close();

  r = await runNode("build.cjs", [dir], {});
  const page = fs.existsSync(path.join(dir, "guide.src.html")) ? fs.readFileSync(path.join(dir, "guide.src.html"), "utf8") : "";
  check(r.status === 0 && /To stop it:/.test(page) && /You should see/.test(page), `build makes command cards with output and stop words (${r.out.trim().split("\n").filter((l) => /REFUSED|failed/.test(l)).join(" | ") || "ok"})`);

  writeRunbook(dir, { items: good.replace('"output:listening"', '"output:no-such-line"'), firstTables: TABLES });
  r = await runNode("build.cjs", [dir], {});
  check(r.status === 1 && /mark "output:no-such-line" names no line/.test(r.out), "build refuses a mark that names no line");
  writeRunbook(dir, { items: good.replace('echo "in $WORK"\'', 'echo "now in $WORK"\''), firstTables: TABLES });
  r = await runNode("build.cjs", [dir], {});
  check(r.status === 1 && /command hello: changed in the spec since it was captured/.test(r.out) && !/command again: changed/.test(r.out), "build refuses a command changed since it was captured, and only that one");
  writeRunbook(dir, { items: good.replace('stop: "Press Ctrl+C."', 'stop: "Close its window."'), firstTables: TABLES });
  r = await runNode("build.cjs", [dir], {});
  check(r.status === 1 && /command serve: changed in the spec since it was captured/.test(r.out), "build refuses stop words changed since capture");
  writeRunbook(dir, { items: good, firstTables: [{ title: "Set these first", head: ["Variable"], rows: [["RUNBOOK"]] }] });
  r = await runNode("build.cjs", [dir], {});
  check(r.status === 1 && /\$WORK is not explained on the first tab/.test(r.out), "build refuses a variable the first tab never explains");
  writeRunbook(dir, { items: good.replace('in $WORK"\'', 'in $WORK $NOWHERE"; for x in a; do echo "$x"; done\''), firstTables: TABLES });
  r = await runNode("build.cjs", [dir], {});
  check(r.status === 1 && /\$NOWHERE is never set for the reader/.test(r.out), "build refuses a variable the reader is never told to set");
  check(!/\$x is never set/.test(r.out), "build takes a command's own loop variable as set");

  // A server started through a script, as `npm run` starts one: on Windows, Git Bash's run of a script cuts the
  // parent link, so a tree kill alone leaves the server up.
  const P2 = await freePort();
  fs.writeFileSync(path.join(dir, "launch.sh"), `#!/usr/bin/env bash\nnode "$(dirname "$0")/srv.js" "$1"\necho done\n`, { mode: 0o755 });
  const viaScript = (ports) => `{ id: "s", tab: "start", title: "S", cmd: { start: '"$RUNBOOK/launch.sh" ${P2}', ready: { url: "http://127.0.0.1:${P2}/" }, ${ports} stop: "Ctrl+C." }, marks: [], steps: [] },`;
  writeRunbook(dir, { items: viaScript(""), firstTables: TABLES });
  r = await runNode("capture.cjs", [dir], { WORK: work });
  const survived = /still answering after it was stopped/.test(r.out);
  check(process.platform !== "win32" || survived, `control: with no ports named, a server started through a script outlives the tree kill, and the stop check says so${survived ? "" : " (it did not survive here)"}`);
  for (const l of process.platform === "win32" ? spawnSync("netstat", ["-ano", "-p", "TCP"], { encoding: "utf8" }).stdout.split(/\r?\n/) : []) {
    const m = new RegExp(`:${P2}\\s+\\S+\\s+LISTENING\\s+(\\d+)`).exec(l);
    if (m) spawnSync("taskkill", ["/F", "/PID", m[1]], { stdio: "ignore" });
  }
  writeRunbook(dir, { items: viaScript(`ports: [${P2}],`), firstTables: TABLES });
  r = await runNode("capture.cjs", [dir], { WORK: work });
  check(r.status === 0 && !(await C.portOpen(P2)), `with its port named, a server started through a script is stopped (${r.out.trim().split("\n").filter((l) => /FAIL/.test(l)).join(" | ") || "ok"})`);

  const bad = (item) => { writeRunbook(dir, { items: item, firstTables: TABLES }); return runNode("capture.cjs", [dir], { WORK: work }); };
  r = await bad(`{ id: "x", tab: "start", title: "X", cmd: { run: "echo one; exit 3" }, marks: [], steps: [] },
                 { id: "y", tab: "start", title: "Y", cmd: { run: "echo never" }, marks: [], steps: [] },`);
  check(r.status === 1 && /exited 3, expected 0/.test(r.out) && /STOP flow f/.test(r.out) && !/ok {3}y /.test(r.out), "a wrong exit code fails, and the flow stops there");
  r = await bad(`{ id: "x", tab: "start", title: "X", cmd: { start: "sleep 30", ready: { line: "never" }, ports: [] }, marks: [], steps: [] },`);
  check(r.status === 1 && /a start needs cmd.stop/.test(r.out), "a start with no stop words is refused");
  r = await bad(`{ id: "x", tab: "start", title: "X", cmd: { start: "echo bye; exit 4", ready: { line: "never" }, stop: "Ctrl+C." }, marks: [], steps: [] },`);
  check(r.status === 1 && /stopped by itself \(exit 4\)/.test(r.out), "a server that dies before it is ready fails, with its last lines");
  r = await bad(`{ id: "x", tab: "start", title: "X", cmd: { run: "echo by-${os.userInfo().username}" }, marks: [], steps: [] },`);
  check(r.status === 1 && /user name/.test(r.out), "output that shows this machine's user name is refused");
  writeRunbook(dir, { items: good, firstTables: TABLES, flowExtra: `cleanup: ['echo cleaned > "$WORK/cleanup.txt"'],` });
  r = await runNode("capture.cjs", [dir], { WORK: work });
  check(fs.existsSync(path.join(work, "cleanup.txt")), "a flow's cleanup lines run when it ends");
  r = await runNode("capture.cjs", [dir], { WORK: "" });
  check(r.status === 2 && /set WORK before capture/.test(r.out), "capture refuses to run without the reader's variables");

  fs.rmSync(dir, { recursive: true, force: true });
  fs.rmSync(work, { recursive: true, force: true });
}

(async () => {
  units();
  await endToEnd();
  console.log(failed ? `${failed} FAILED` : "all checks behave");
  process.exit(failed ? 1 : 0);
})();
