// Takes every screenshot a guide spec lists: signs in, does the steps, draws a numbered red ring round each marked
// element, places each number badge where it covers no text, and saves the part of the page around the rings.
//
//   BASE=http://localhost:3000 node capture.cjs <guide-dir> [shot-id ...]
//
// <guide-dir> holds guide-spec.cjs; pictures go to <guide-dir>/img/ and their sizes to <guide-dir>/shots.json.
// Shot ids pick whole flows (a flow's shots share one browser, so a later shot can depend on an earlier one).
// Run it from a folder where `playwright` resolves (usually the app's repo root). Exit 1 if any shot failed.
const path = require("path");
const fs = require("fs");
const { loadPlaywright, launch } = require("./browser.cjs");
const api = require("./api.cjs");

async function ring(p, locs, order) {
  const boxes = [];
  // A mark is one locator, or an array of locators ringed together as one box.
  await [locs[0]].flat()[0].scrollIntoViewIfNeeded();
  for (const [i, m] of locs.entries()) {
    let u;
    for (const l of [m].flat()) {
      await l.waitFor({ state: "visible", timeout: 5000 }).catch(() => {});
      const bb = await l.boundingBox();
      if (!bb) throw new Error(`mark ${i + 1}: element not found or not visible`);
      const sy = await p.evaluate(() => scrollY);
      const r = { x: bb.x, y: bb.y + sy, x2: bb.x + bb.width, y2: bb.y + sy + bb.height };
      u = u ? { x: Math.min(u.x, r.x), y: Math.min(u.y, r.y), x2: Math.max(u.x2, r.x2), y2: Math.max(u.y2, r.y2) } : r;
    }
    boxes.push({ x: u.x, y: u.y, w: u.x2 - u.x, h: u.y2 - u.y });
  }
  const covered = await p.evaluate(drawMarks, { boxes, order });
  return { boxes, covered };
}

// Runs in the page. Exported for the self-test. `order` lists the badge sides to try first (left, above, right,
// below, below-left); the rest follow in that default order.
function drawMarks(arg) {
  const { boxes, order = [] } = Array.isArray(arg) ? { boxes: arg } : arg;
  const covered = [];
  // A modal dialog or an open popover sits in the browser's top layer, above every z-index: marks drawn on the page
  // would be hidden under it, so they go inside it, fixed to the window.
  const host = [...document.querySelectorAll("dialog[open]")].find((d) => d.matches(":modal"))
    || [...document.querySelectorAll("[popover]")].filter((d) => d.matches(":popover-open")).pop();
  const put = (el) => {
    if (!host) return document.documentElement.append(el);
    el.style.position = "fixed";
    el.style.left = `${parseFloat(el.style.left) - scrollX}px`;
    el.style.top = `${parseFloat(el.style.top) - scrollY}px`;
    host.append(el);
  };
  const maxX = Math.min(innerWidth, document.documentElement.scrollWidth) - 2;
  const maxY = document.documentElement.scrollHeight - 2;
  document.querySelectorAll(".guide-mark").forEach((e) => e.remove());
  const RED = "#d50032";
  // Every piece of visible text on the page, shadow roots included, in page coordinates. Hidden copies (a phone
  // menu, a closed panel) still report a position, so they are left out.
  const text = [];
  const walk = (root) => {
    const tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let t = tw.nextNode(); t; t = tw.nextNode()) {
      if (!t.textContent.trim()) continue;
      const el = t.parentElement;
      if (!el || !el.checkVisibility({ visibilityProperty: true, opacityProperty: true })) continue;
      const rg = document.createRange();
      rg.selectNodeContents(t);
      for (const q of rg.getClientRects()) if (q.width && q.height) text.push({ x: q.left, y: q.top + scrollY, w: q.width, h: q.height });
    }
    root.querySelectorAll("*").forEach((e) => e.shadowRoot && walk(e.shadowRoot));
  };
  walk(document.body);
  const placed = [];
  const over = (x, y, o, gap) => x < o.x + o.w + gap && x + 30 > o.x - gap && y < o.y + o.h + gap && y + 30 > o.y - gap;
  boxes.forEach((b, i) => {
    const r = document.createElement("div");
    r.className = "guide-mark";
    Object.assign(r.style, { position: "absolute", left: `${b.x - 6}px`, top: `${b.y - 6}px`, width: `${b.w + 12}px`, height: `${b.h + 12}px`,
      border: `4px solid ${RED}`, borderRadius: "10px", boxShadow: "0 0 0 2px #fff", zIndex: 2147483647, pointerEvents: "none", boxSizing: "border-box" });
    const n = document.createElement("div");
    n.className = "guide-mark";
    n.textContent = String(i + 1);
    // The badge sits outside its ring, on no other ring or badge and on no text: to the left, above, to the right or
    // below, taking the first place that is clear; failing that, the first that only covers text (and say so).
    const ringOrBadge = (x, y) => x < 2 || y < 2 || x + 30 > maxX || y + 30 > maxY || boxes.some((o) => over(x, y, o, 8)) || placed.some((o) => over(x, y, o, 4));
    const onText = (x, y) => text.some((o) => over(x, y, o, 1));
    const side = { left: [b.x - 6 - 36, b.y - 6], above: [b.x - 6, b.y - 6 - 36], right: [b.x + b.w + 10, b.y - 6],
      below: [b.x - 6, b.y + b.h + 10], "below-left": [b.x - 6 - 36, b.y + b.h + 6 - 30] };
    const names = [...new Set([...order.filter((k) => side[k]), ...Object.keys(side)])];
    const spots = names.map((k) => side[k]);
    const [nx, ny] = spots.find(([x, y]) => !ringOrBadge(x, y) && !onText(x, y)) ?? spots.find(([x, y]) => !ringOrBadge(x, y)) ?? spots[0];
    if (onText(nx, ny) || ringOrBadge(nx, ny)) covered.push(i + 1);
    placed.push({ x: nx, y: ny, w: 30, h: 30 });
    Object.assign(n.style, { position: "absolute", left: `${nx}px`, top: `${ny}px`, width: "30px", height: "30px", borderRadius: "50%",
      background: RED, color: "#fff", font: "700 17px/30px Arial, sans-serif", textAlign: "center", border: "2px solid #fff",
      zIndex: 2147483647, pointerEvents: "none" });
    put(r);
    put(n);
  });
  return covered;
}

async function shoot(p, s, boxes, file, VIEW) {
  const docH = await p.evaluate(() => document.documentElement.scrollHeight);
  const pad = { top: 150, bottom: 150, ...(s.pad || {}) };
  let y0 = s.top ? 0 : Math.max(0, Math.min(...boxes.map((x) => x.y)) - pad.top);
  let y1 = Math.min(docH, Math.max(...boxes.map((x) => x.y + x.h)) + pad.bottom);
  if (y1 - y0 < 560) { y1 = Math.min(docH, y0 + 560); y0 = Math.max(0, y1 - 560); }
  // A full-page capture resizes the page, which closes an open dropdown or popover: use it only when the crop
  // leaves the window.
  const sy = await p.evaluate(() => scrollY);
  const inView = y0 >= sy && y1 <= sy + VIEW.height;
  await p.screenshot({ path: file, type: "jpeg", quality: 80, fullPage: !inView,
    clip: { x: 0, y: inView ? y0 - sy : y0, width: VIEW.width, height: y1 - y0 } });
  return Math.round(y1 - y0);
}

// Runs every flow of a spec. `ext` lets another skill reuse this loop (the runbook skill adds command steps):
//   specFile     the spec's file name in <dir>, default guide-spec.cjs
//   kinds        { key: async (item, ctx) => ({ entry, line }) }: an item holding `key` (such as `cmd`) is handled
//                by that function, which returns its shots.json entry and the line to print after "ok"
//   flowEnd      async (flow, ctx) => [problem, ...]: runs after each flow, even one that failed
//   stopOnFail   stop a flow at its first failure (later items depend on earlier ones)
//   showAddress  save a screen's full address, not only its path
// ctx is { spec, dir, flow, base, page, vars }. A flow may set `base` to its own app address.
async function capture(dir, only = [], ext = {}) {
  const specFile = ext.specFile || "guide-spec.cjs";
  const kinds = ext.kinds || {};
  const spec = require(path.join(dir, specFile));
  const B = (process.env.BASE || spec.base || "").replace(/\/$/, "");
  const kindOf = (s) => Object.keys(kinds).find((k) => s[k] !== undefined);
  // Only a call, a sign-in or a path that is not a full address needs the app's address.
  const needsBase = (s) => !kindOf(s) && (s.call || s.who || (s.path && !/^https?:/.test(s.path)));
  if (!B && spec.flows.some((f) => !f.base && f.shots.some(needsBase))) {
    console.error("set BASE or spec.base to the app's address (or `base` on each flow)");
    return { fails: 1, made: [], usage: true };
  }
  const VIEW = { width: 1280, height: 860, ...(spec.viewport || {}) };
  const OUT = path.join(dir, "img");
  only = new Set(only);
  fs.mkdirSync(OUT, { recursive: true });
  const b = await launch(loadPlaywright(dir));
  const made = [];
  // shots.json keeps earlier runs' items; this run's replace them by id, and items the spec no longer has are dropped.
  const save = () => {
    const mf = path.join(dir, "shots.json");
    const prev = fs.existsSync(mf) ? JSON.parse(fs.readFileSync(mf, "utf8")) : {};
    for (const m of made) prev[m.id] = m;
    const ids = new Set(spec.flows.flatMap((f) => f.shots.map((s) => s.id)));
    for (const k of Object.keys(prev)) if (!ids.has(k)) delete prev[k];
    fs.writeFileSync(mf, JSON.stringify(prev, null, 1));
  };
  let fails = 0, onText = 0, tall = 0;
  for (const flow of spec.flows) {
    if (only.size && !flow.shots.some((s) => only.has(s.id))) continue;
    const FB = (flow.base || B).replace(/\/$/, "");
    const bctx = await b.newContext({ viewport: VIEW, ...(spec.contextOptions || {}) });
    const p = await bctx.newPage();
    const vars = {};
    const ctx = { spec, dir, flow, base: FB, page: p, vars };
    try {
      if (spec.setup) await spec.setup(p);
      if (spec.reset) await spec.reset({ base: FB, page: p, flow: flow.name });
      try { if (flow.vars) Object.assign(vars, await flow.vars({ base: FB, page: p, signIn: (who, path = "/") => spec.signIn(p, { base: FB, who, path }) })); }
      catch (e) { fails++; console.log(`FAIL flow ${flow.name} vars(): ${e.message.split("\n")[0]}`); continue; }
      for (const s of flow.shots) {
        try {
          const kind = kindOf(s);
          if (kind) {
            const { entry, line } = await kinds[kind](s, ctx);
            made.push({ id: s.id, ...entry });
            console.log(`ok   ${s.id} ${line}`);
            continue;
          }
          if (s.call) {
            // An API call: send it for real, keep the masked answer, show the request as curl.
            const r = await api.send(FB, s.call, vars);
            const answer = api.answerText(r, s.call, vars);
            if (!spec.publicBase) throw new Error('set publicBase in the spec, such as "https://<app_host>", so the address of the app being captured is never shown');
            const request = api.curlText(s.call, spec.publicBase);
            if (api.leaks(answer + request, vars)) throw new Error("a secret value would be shown in full: mask it (save it under a name with SECRET, TOKEN, PASSWORD or KEY)");
            if (s.call.expect !== undefined && r.status !== s.call.expect) throw new Error(`got HTTP ${r.status}, expected ${s.call.expect}: ${r.text.slice(0, 160)}`);
            if (s.call.save) { let j = null; try { j = JSON.parse(r.text); } catch {} s.call.save(j, vars, r); }
            made.push({ id: s.id, kind: "call", method: s.call.method || "GET", path: s.call.path.replace(/\{\{(\w+)\}\}/g, "<$1>"), request, answer });
            console.log(`ok   ${s.id} ${s.call.method || "GET"} ${s.call.path} HTTP ${r.status}`);
            continue;
          }
          if (s.who) await spec.signIn(p, { base: FB, who: s.who, path: s.path || "/" });
          else if (s.path) await p.goto(/^https?:/.test(s.path) ? s.path : FB + s.path, { waitUntil: "networkidle" });
          await p.waitForTimeout(s.settle ?? 700);
          if (s.act) await s.act(p);
          const { boxes, covered } = await ring(p, s.marks.map((m) => m(p)), s.badges);
          await p.waitForTimeout(150);
          const file = `${s.id}.jpg`;
          const h = await shoot(p, s, boxes, path.join(OUT, file), VIEW);
          await p.evaluate(() => document.querySelectorAll(".guide-mark").forEach((e) => e.remove()));
          const url = ext.showAddress ? p.url() : p.url().replace(FB, "");
          made.push({ id: s.id, file, w: VIEW.width, h, url });
          if (covered.length) onText++;
          if (h > 1400) tall++;
          console.log(`ok   ${s.id} ${url} ${boxes.length} marks, ${h}px${covered.length ? `, BADGE ON TEXT OR RING: ${covered}` : ""}${h > 1400 ? ", TALL: ring fewer things or split the shot" : ""}`);
          if (s.after) await s.after(p);
        } catch (e) {
          fails++;
          console.log(`FAIL ${s.id} ${p.url().replace(FB, "")}: ${e.message.split("\n")[0]}`);
          if (ext.stopOnFail) { console.log(`STOP flow ${flow.name}: its later steps need this one`); break; }
        }
      }
    } finally {
      for (const problem of (ext.flowEnd ? await ext.flowEnd(flow, ctx) : []) || []) { fails++; console.log(`FAIL flow ${flow.name}: ${problem}`); }
      await bctx.close();
      save(); // after every flow, so a run stopped part-way keeps what it took
    }
  }
  await b.close();
  save();
  console.log(fails ? `${fails} FAILED` : `all ${made.length} items taken${onText ? `; ${onText} with a badge on text or a ring` : ""}${tall ? `; ${tall} taller than 1400 px` : ""}${onText || tall ? ": look at them" : ""}`);
  return { fails, made };
}

async function main() {
  const dir = path.resolve(process.argv[2] || "");
  if (!process.argv[2] || !fs.existsSync(path.join(dir, "guide-spec.cjs"))) {
    console.error("usage: BASE=<app url> node capture.cjs <guide-dir> [shot-id ...]  (no guide-spec.cjs there)");
    process.exit(2);
  }
  const { fails, usage } = await capture(dir, process.argv.slice(3));
  process.exit(usage ? 2 : fails ? 1 : 0);
}

if (require.main === module) main();
module.exports = { drawMarks, capture };
