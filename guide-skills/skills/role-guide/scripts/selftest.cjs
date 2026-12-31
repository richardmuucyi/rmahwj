// Shows each of the skill's checks failing on a bad case and passing on a good one. Run before trusting a change to
// the scripts:   node selftest.cjs        (exit 0 when every case behaves)
const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawnSync } = require("child_process");
const { loadPlaywright, launch } = require("./browser.cjs");
const { drawMarks } = require("./capture.cjs");

let failed = 0;
const check = (ok, name) => { console.log(`${ok ? "pass" : "FAIL"} ${name}`); if (!ok) failed++; };

async function badges(b) {
  const p = await b.newPage({ viewport: { width: 800, height: 400 } });
  // A label sits right where the first badge would go (left of the target): the badge must move.
  await p.setContent(`<body style="margin:0;font:16px sans-serif">
    <div style="position:absolute;left:40px;top:100px">Menu</div><button id="t" style="position:absolute;left:90px;top:96px">Home</button>
    <div id="wall" style="position:absolute;left:0;top:0;width:800px;font:28px/30px monospace;word-break:break-all"></div></body>`);
  const box = await p.locator("#t").boundingBox();
  const covered = await p.evaluate(drawMarks, [{ x: box.x, y: box.y, w: box.width, h: box.height }]);
  const badge = await p.evaluate(() => { const n = [...document.querySelectorAll(".guide-mark")].pop(); return n.getBoundingClientRect().toJSON(); });
  const label = await p.evaluate(() => document.querySelector("div").getBoundingClientRect().toJSON());
  const overlap = badge.left < label.right && badge.right > label.left && badge.top < label.bottom && badge.bottom > label.top;
  check(!overlap && covered.length === 0, "badge moves off a label beside its ring");
  // Fill the page with text: no clear place is left, so the badge must be reported.
  await p.evaluate(() => { document.querySelector("#wall").textContent = "x".repeat(4000); });
  const covered2 = await p.evaluate(drawMarks, [{ x: box.x, y: box.y, w: box.width, h: box.height }]);
  check(covered2.length === 1, "a badge with no clear place is reported");
  // Hidden text does not count.
  await p.evaluate(() => { document.querySelector("#wall").style.visibility = "hidden"; });
  const covered3 = await p.evaluate(drawMarks, [{ x: box.x, y: box.y, w: box.width, h: box.height }]);
  check(covered3.length === 0, "hidden text is ignored");
  await p.close();
}

async function dialogAndEdges(b) {
  const p = await b.newPage({ viewport: { width: 800, height: 400 } });
  await p.setContent(`<body style="margin:0;font:16px sans-serif"><button id="edge" style="position:absolute;right:0;top:150px">Edge</button>
    <div style="position:absolute;right:60px;top:146px">words words</div>
    <dialog id="d" style="padding:40px"><button id="in">Inside</button></dialog></body>`);
  await p.evaluate(`window.drawMarks = ${drawMarks.toString()}`);
  // A badge for a target at the right edge, with text to its left, must stay inside the window.
  let bb = await p.locator("#edge").boundingBox();
  await p.evaluate((a) => window.drawMarks(a), [{ x: bb.x, y: bb.y, w: bb.width, h: bb.height }]);
  const right = await p.evaluate(() => [...document.querySelectorAll(".guide-mark")].pop().getBoundingClientRect().right);
  check(right <= 800, `a badge at the window's edge stays inside it (right edge ${Math.round(right)} of 800)`);
  // A chosen side is tried first.
  await p.evaluate((a) => window.drawMarks({ boxes: a, order: ["below"] }), [{ x: 300, y: 100, w: 80, h: 30 }]);
  const top = await p.evaluate(() => [...document.querySelectorAll(".guide-mark")].pop().getBoundingClientRect().top);
  check(top > 130, 'badges: ["below"] puts the badge under its ring');
  // A bar fixed on top of the page at the highest z-index, as an embedded widget's: its ring must still show.
  await p.evaluate(() => document.body.insertAdjacentHTML("beforeend",
    '<div id="bar" style="position:fixed;left:0;right:0;top:300px;height:80px;background:#eee;z-index:2147483647"><button id="onbar" style="margin:25px 200px">On the bar</button></div>'));
  bb = await p.locator("#onbar").boundingBox();
  await p.evaluate((a) => window.drawMarks(a), [{ x: bb.x, y: bb.y, w: bb.width, h: bb.height }]);
  const onBar = await p.evaluate(({ x, y }) => {
    document.querySelectorAll(".guide-mark").forEach((m) => (m.style.pointerEvents = "auto"));
    const hit = document.elementFromPoint(x, y)?.className === "guide-mark";
    document.querySelectorAll(".guide-mark").forEach((m) => (m.style.pointerEvents = "none"));
    return hit;
  }, { x: Math.round(bb.x - 4), y: Math.round(bb.y + bb.height / 2) });
  check(onBar, "a ring round a control on a bar at the highest z-index is drawn on top");
  await p.evaluate(() => document.getElementById("bar").remove());
  // Marks for a modal dialog go inside it, so they are drawn above it; the control, on the page, is hidden by it.
  await p.evaluate(() => document.getElementById("d").showModal());
  bb = await p.locator("#in").boundingBox();
  await p.evaluate((a) => window.drawMarks(a), [{ x: bb.x, y: bb.y, w: bb.width, h: bb.height }]);
  const probe = { x: Math.round(bb.x - 4), y: Math.round(bb.y + bb.height / 2) };
  const seen = await p.evaluate(({ x, y }) => {
    document.querySelectorAll(".guide-mark").forEach((m) => (m.style.pointerEvents = "auto"));
    return document.elementFromPoint(x, y)?.className === "guide-mark";
  }, probe);
  check(seen, "a ring round a control in a modal dialog is drawn on top");
  const hidden = await p.evaluate(({ x, y }) => {
    const c = document.createElement("div");
    Object.assign(c.style, { position: "absolute", left: `${x - 10}px`, top: `${y - 10}px`, width: "20px", height: "20px", zIndex: 2147483647 });
    c.className = "control";
    document.documentElement.append(c);
    return document.elementFromPoint(x, y)?.className !== "control";
  }, probe);
  check(hidden, "control: the same mark on the page is under the dialog");
  await p.close();
}

async function dropdown(b) {
  // A menu that closes when the window resizes, as many dropdowns do. A full-page capture resizes; a clip does not.
  const p = await b.newPage({ viewport: { width: 800, height: 600 } });
  await p.setContent(`<body style="margin:0;height:2000px"><div id="m">open</div>
    <script>addEventListener("resize", () => { document.getElementById("m").textContent = "closed"; });</script></body>`);
  // A fresh page can still get a resize while it settles; capture.cjs waits too before its shots.
  await p.waitForTimeout(500);
  await p.evaluate(() => { document.getElementById("m").textContent = "open"; });
  const f = path.join(os.tmpdir(), `guide-selftest-${process.pid}.jpg`);
  await p.screenshot({ path: f, type: "jpeg", clip: { x: 0, y: 0, width: 800, height: 400 } });
  check((await p.textContent("#m")) === "open", "a clipped capture inside the window keeps a menu open");
  await p.screenshot({ path: f, type: "jpeg", fullPage: true, clip: { x: 0, y: 0, width: 800, height: 400 } });
  const after = await p.textContent("#m");
  check(after === "closed", `a full-page capture does close it (control; menu is "${after}")`);
  fs.rmSync(f, { force: true });
  await p.close();
}

function build() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "guide-selftest-"));
  fs.mkdirSync(path.join(dir, "img"));
  fs.mkdirSync(path.join(dir, "diagrams"));
  fs.writeFileSync(path.join(dir, "img", "a.jpg"), "x");
  for (const n of ["d", "ctx", "box"]) fs.writeFileSync(path.join(dir, "diagrams", `${n}.svg`), '<svg viewBox="0 0 10 10"></svg>');
  for (const n of ["ctx", "box"]) fs.writeFileSync(path.join(dir, "diagrams", `${n}.d2`), "# SOURCE: the app runs as one service = compose.yaml:3\na -> b\n");
  fs.writeFileSync(path.join(dir, "shots.json"), JSON.stringify({ a: { id: "a", file: "a.jpg", w: 10, h: 10, url: "/" } }));
  const GOOD_C4 = '{ context: "ctx", containers: "box" }';
  const write = (flow, marks, tabDia, c4 = GOOD_C4) => fs.writeFileSync(path.join(dir, "guide-spec.cjs"), `module.exports = {
    diagrams: { d: "A diagram", ctx: "Who uses it", box: "What runs" }, ${c4 ? `c4: ${c4},` : ""}
    tabs: [{ id: "t", label: "T", lead: "L", diagrams: ${JSON.stringify(tabDia)}, tables: [{ title: "Wide", head: ["A", "B", "C", "D"], rows: [["1", "2", "3", "4"]] }] }],
    flows: [{ name: "f", ${flow} shots: [{ id: "a", tab: "t", title: "A", marks: [${marks}], steps: ["One."] }] }] };`);
  const run = () => { delete require.cache[path.join(dir, "guide-spec.cjs")]; return spawnSync(process.execPath, [path.join(__dirname, "build.cjs"), dir], { encoding: "utf8" }); };
  write("", "() => 0", ["d"]);
  let r = run();
  check(r.status === 1 && /flow f: no diagram/.test(r.stdout), "build refuses a flow with no diagram");
  write('diagram: "d",', "() => 0, () => 0", ["d"]);
  r = run();
  check(r.status === 1 && /2 marks but 1 steps/.test(r.stdout), "build refuses marks that do not match the steps");
  write('diagram: "d",', "() => 0", []);
  r = run();
  check(r.status === 1 && /on none of its shots' tabs/.test(r.stdout), "build refuses a diagram no tab shows");
  write('diagram: "d",', "() => 0", ["d"]);
  r = run();
  check(fs.existsSync(path.join(dir, "guide.src.html")) && !/REFUSED/.test(r.stdout), "build accepts a good spec");
  const page = fs.readFileSync(path.join(dir, "guide.src.html"), "utf8");
  check(/How does it fit together\?[\s\S]*diagrams\/ctx\.svg[\s\S]*diagrams\/box\.svg/.test(page), "build puts the C4 context, then container, diagram on the first tab");
  // Tool leftovers: a browser capture folder and a d2 review screenshot.
  const pack = (out) => spawnSync(process.execPath, [path.join(__dirname, "pack.cjs"), dir, out], { encoding: "utf8" });
  const zip = path.join(os.tmpdir(), `guide-selftest-${process.pid}.zip`);
  fs.mkdirSync(path.join(dir, "diagrams", ".playwright-cli"));
  fs.writeFileSync(path.join(dir, "diagrams", ".playwright-cli", "console.log"), "x");
  fs.writeFileSync(path.join(dir, "diagrams", "d.review.png"), "x");
  r = run();
  check(r.status === 1 && /diagrams\/\.playwright-cli\/ is a dot/.test(r.stdout) && /d\.review\.png is the d2 visual review/.test(r.stdout), "build refuses tool leftovers in the guide folder");
  r = pack(zip);
  check(r.status === 1 && /REFUSED diagrams\/d\.review\.png/.test(r.stdout) && !fs.existsSync(zip), "pack refuses tool leftovers and writes no zip");
  fs.rmSync(path.join(dir, "diagrams", ".playwright-cli"), { recursive: true });
  fs.rmSync(path.join(dir, "diagrams", "d.review.png"));
  r = run();
  check(r.status === 0, "control: build accepts the folder once they are deleted");
  // The plain style: it goes into index.html, and a style file of the guide's own comes after it.
  const built = () => fs.readFileSync(path.join(dir, "index.html"), "utf8");
  check(fs.existsSync(path.join(dir, "index.html")) && built().includes("--accent:") && !built().includes("<!-- page:css -->"), "build puts the plain style in the page");
  check(built().includes('<td data-label="D">4</td>') && !built().includes('data-label="Where"'), "a table of four columns names each cell, so that its rows can stack on a phone");
  const styled = (css) => { fs.writeFileSync(path.join(dir, "mine.css"), css); fs.appendFileSync(path.join(dir, "guide-spec.cjs"), ' module.exports.style = "mine.css";'); return run(); };
  r = styled(":root { --accent: #123456; }");
  check(r.status === 0 && built().lastIndexOf("--accent: #123456") > built().indexOf("--accent:"), "a guide's own style file comes after the plain style");
  r = styled('@import url("https://example.invalid/font.css");');
  check(r.status === 1 && /REFUSED .*https:\/\/example\.invalid\/font\.css/.test(r.stdout), "build refuses a page that loads something from another address");
  fs.rmSync(path.join(dir, "mine.css"));
  r = run();
  check(r.status === 1 && /REFUSED .*mine\.css is missing/.test(r.stdout), "build refuses a style file that is not there");
  write('diagram: "d",', "() => 0", ["d"]);
  r = run();
  r = pack(zip);
  const listed = spawnSync(process.platform === "win32" ? "python" : "python3", ["-I", "-m", "zipfile", "-t", zip], { encoding: "utf8" });
  const top = path.basename(dir);
  check(r.status === 0 && listed.status === 0 && /packed \d+ files/.test(r.stdout), `control: pack zips the clean folder, and the zip tests sound (${r.stdout.trim() || r.stderr.trim()})`);
  const names = spawnSync(process.platform === "win32" ? "python" : "python3", ["-I", "-c", "import zipfile,sys;print('\\n'.join(zipfile.ZipFile(sys.argv[1]).namelist()))", zip], { encoding: "utf8" }).stdout;
  check(names.split(/\r?\n/).includes(`${top}/index.html`) && names.includes(`${top}/diagrams/ctx.d2`), "pack keeps the folder's name and its diagram sources");
  fs.rmSync(zip, { force: true });
  write('diagram: "d",', "() => 0", ["d"], "");
  r = run();
  check(r.status === 1 && /no C4 context diagram/.test(r.stdout), "build refuses a guide with no C4 context diagram");
  write('diagram: "d",', "() => 0", ["d"], '{ context: "ctx" }');
  r = run();
  check(r.status === 1 && /no C4 container diagram/.test(r.stdout), "build refuses C4 with neither containers nor a reason");
  write('diagram: "d",', "() => 0", ["d", "box"], '{ context: "ctx", noContainers: "one process, no store" }');
  r = run();
  check(!/REFUSED/.test(r.stdout), "control: build accepts noContainers with a reason");
  fs.writeFileSync(path.join(dir, "diagrams", "box.d2"), "a -> b\n");
  write('diagram: "d",', "() => 0", ["d"]);
  r = run();
  check(r.status === 1 && /box\.d2 declares no "# SOURCE:" line/.test(r.stdout), "build refuses a C4 source with no SOURCE line");
  fs.rmSync(dir, { recursive: true, force: true });
}

async function apiCalls() {
  const http = require("http");
  const sample = (kind) => `${kind}-sample-value-made-up-for-this-test`;
  const ID = sample("cid"), SECRET = sample("secret"), TOKEN = sample("token");
  const server = http.createServer((req, res) => {
    const ok = req.headers.authorization === `Basic ${Buffer.from(`${ID}:${SECRET}`).toString("base64")}`;
    res.setHeader("content-type", "application/json");
    if (req.url === "/oauth/token" && ok) { res.setHeader("cache-control", "no-store"); res.end(JSON.stringify({ access_token: TOKEN, token_type: "Bearer" })); }
    else if (req.url === "/oauth/token") { res.statusCode = 401; res.end(JSON.stringify({ error: "invalid_client" })); }
    else { res.setHeader("content-type", "text/html"); res.end("<p>home</p>"); }
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "guide-selftest-api-"));
  const write = (wrongExpect, pub = true) => fs.writeFileSync(path.join(dir, "guide-spec.cjs"), `module.exports = {
    signIn: async () => {}, diagrams: {}, ${pub ? 'publicBase: "https://<app_host>",' : ""} tabs: [{ id: "api", label: "API", lead: "L" }],
    flows: [{ name: "token", noDiagram: "test", vars: async () => ({ CLIENT_ID: ${JSON.stringify(ID)}, CLIENT_SECRET: ${JSON.stringify(SECRET)} }), shots: [
      { id: "good", tab: "api", title: "Fetch", call: { method: "POST", path: "/oauth/token", basic: ["{{CLIENT_ID}}", "{{CLIENT_SECRET}}"], form: { grant_type: "client_credentials" }, expect: 200 },
        marks: ["request:-u", "answer:access_token"], steps: ["Send it.", "Keep it."] },
      { id: "bad", tab: "api", title: "Wrong", call: { method: "POST", path: "/oauth/token", basic: ["{{CLIENT_ID}}", "wrong"], expect: ${wrongExpect} },
        marks: ["answer:invalid_client"], steps: ["Refused."] } ] }] };`);
  // Not spawnSync: the test server lives in this process and must keep answering while capture runs.
  const cap = () => new Promise((resolve) => {
    const ch = require("child_process").spawn(process.execPath, [path.join(__dirname, "capture.cjs"), dir], { env: { ...process.env, BASE: base } });
    let stdout = "";
    ch.stdout.on("data", (d) => (stdout += d));
    ch.stderr.on("data", (d) => (stdout += d));
    ch.on("close", (status) => resolve({ status, stdout }));
  });
  write(401);
  let r = await cap();
  const saved = fs.existsSync(path.join(dir, "shots.json")) ? fs.readFileSync(path.join(dir, "shots.json"), "utf8") : "";
  check(r.status === 0 && /good POST \/oauth\/token HTTP 200/.test(r.stdout), "capture sends a call and keeps its answer");
  check(saved && !saved.includes(SECRET) && !saved.includes(TOKEN) && saved.includes("$CLIENT_SECRET"), "no real secret or token is saved; curl shows $CLIENT_SECRET");
  check(saved.includes("https://<app_host>/oauth/token") && !saved.includes(base), "curl shows publicBase, never the demo's address");
  const lines = require("./api.cjs").curlText({ path: "/x", headers: { "X-Api-Key": "k" } }, "https://<app_host>").split("\n");
  check(lines.length === 3 && lines[1].trim().startsWith('"https://<app_host>/x"') && lines.slice(0, -1).every((l) => l.endsWith(" \\")), `the address has its own line, and every line but the last ends in a backslash (${lines.length} lines)`);
  const { leaks } = require("./api.cjs");
  check(leaks(`x ${SECRET} y`, { CLIENT_SECRET: SECRET }), "control: the leak check fires on a full secret");
  write(401, false);
  r = await cap();
  check(r.status === 1 && /set publicBase/.test(r.stdout), "capture refuses a call when the spec has no publicBase");
  write(200);
  r = await cap();
  check(r.status === 1 && /got HTTP 401, expected 200/.test(r.stdout), "capture fails a call whose status is not the one expected");
  write(401);
  await cap();
  fs.writeFileSync(path.join(dir, "guide-spec.cjs"), fs.readFileSync(path.join(dir, "guide-spec.cjs"), "utf8").replace("answer:access_token", "answer:no-such-line"));
  delete require.cache[path.join(dir, "guide-spec.cjs")];
  r = spawnSync(process.execPath, [path.join(__dirname, "build.cjs"), dir], { encoding: "utf8" });
  check(r.status === 1 && /mark "answer:no-such-line" names no line/.test(r.stdout), "build refuses a call mark that names no line");
  server.close();
  fs.rmSync(dir, { recursive: true, force: true });
}

(async () => {
  build();
  await apiCalls();
  const b = await launch(loadPlaywright());
  await badges(b);
  await dialogAndEdges(b);
  await dropdown(b);
  await b.close();
  console.log(failed ? `${failed} FAILED` : "all checks behave");
  process.exit(failed ? 1 : 0);
})();
