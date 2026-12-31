// Writes the guide page from guide-spec.cjs, shots.json and the rendered diagrams, then puts the plain style in it and
// checks it (page.cjs).
//
//   node build.cjs <guide-dir>
//
// Writes <guide-dir>/guide.src.html and <guide-dir>/index.html. Refuses (exit 1), and says why, when:
//   - a flow has neither `diagram` (shown on one of its shots' tabs) nor `noDiagram: "<reason>"`;
//   - a tab names a diagram the spec does not caption, or whose diagrams/<name>.svg is missing;
//   - a captioned diagram is used by no tab;
//   - a shot has no picture yet (run capture.cjs), or its number of marks differs from its number of steps;
//   - the spec has no C4 context diagram (`c4.context`), or neither `c4.containers` nor `c4.noContainers: "<reason>"`;
//   - a C4 diagram has no diagrams/<name>.d2 beside its .svg, or that source declares no `# SOURCE:` line;
//   - the spec's `style` file is missing, or the page would load something from another address.
//
// Another skill reuses it as build(dir, ext) (the runbook skill adds command cards). `ext` holds:
//   specFile      the spec's file name in <dir>, default guide-spec.cjs
//   kinds         { key: { check(item, entry) => [problem], render(item, entry, n) => html, noun } }: an item
//                 holding `key` (such as `cmd`) is checked and drawn by these instead of as a screen
//   stepsCaption  (items) => the line under "Step by step", or undefined for the default
//   css, navLabel extra CSS for the page; the tab bar's label (default "Roles")
// It returns 0 when the page was built and checked, 1 when refused, 2 on a usage error.
const fs = require("fs");
const path = require("path");
const page = require("./page.cjs");

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
// A text card's marks name a line to number: "<part>:<text on that line>", such as "request:-u" or "answer:token".
const markLine = (m, mark) => {
  const [, part, needle] = /^(\w+):(.+)$/.exec(mark) || [];
  if (!part || typeof m[part] !== "string") return null;
  const i = m[part].split("\n").findIndex((l) => l.includes(needle));
  return i < 0 ? null : { part, i };
};
// One part of a text card, each line its own row: a gutter for the red numbers keeps every line at the same indent, in
// all the parts of a card that has marks.
function numbered(m, s, part) {
  const at = new Map();
  (s.marks || []).forEach((mk, n) => { const L = markLine(m, mk); if (L && L.part === part) at.set(L.i, [...(at.get(L.i) || []), n + 1]); });
  const gut = (s.marks || []).length > 0;
  return m[part].split("\n").map((l, i) => `<span class="ln">${gut ? `<span class="gut">${(at.get(i) || []).map((n) => `<span class="mk">${n}</span>`).join("")}</span>` : ""}<span class="tx">${esc(l) || " "}</span></span>`).join("");
}

function build(dir, ext = {}) {
const specFile = ext.specFile || "guide-spec.cjs";
if (!fs.existsSync(path.join(dir, specFile))) {
  console.error(`usage: node build.cjs <guide-dir>  (no ${specFile} there)`);
  return 2;
}
const KINDS = ext.kinds || {};
const kindOf = (s) => Object.keys(KINDS).find((k) => s[k] !== undefined);
const spec = require(path.join(dir, specFile));
const { tabs, flows, site = {}, roles = [], diagrams: CAPTION = {} } = spec;
const shotsFile = path.join(dir, "shots.json");
const shots = fs.existsSync(shotsFile) ? JSON.parse(fs.readFileSync(shotsFile, "utf8")) : {};
const allShots = flows.flatMap((f) => f.shots);
const tabIds = new Set(tabs.map((t) => t.id));

const problems = [];
// The folder is what is handed over, so it holds nothing a tool left behind.
const { leftovers } = require("./leftovers.cjs");
for (const f of leftovers(dir)) problems.push(`${f.file} is ${f.why}: delete it`);
// The C4 diagrams (context, then containers) sit on the first tab, above the flows: how the app fits together.
const c4 = spec.c4 || {};
const C4 = [c4.context, c4.containers].filter(Boolean);
if (!c4.context) problems.push('no C4 context diagram: set c4: { context: "<name>", containers: "<name>" } (references/spec.md, C4)');
if (!c4.containers && !c4.noContainers) problems.push('no C4 container diagram: set c4.containers: "<name>", or c4.noContainers: "<reason>" when the app is one running part with no store of its own');
for (const n of C4) {
  if (!CAPTION[n]) problems.push(`C4 diagram "${n}" has no caption in spec.diagrams`);
  if (!fs.existsSync(path.join(dir, "diagrams", `${n}.svg`))) problems.push(`C4 diagrams/${n}.svg is missing (render it)`);
  const d2 = path.join(dir, "diagrams", `${n}.d2`);
  if (!fs.existsSync(d2)) problems.push(`C4 diagrams/${n}.d2 is missing: keep the source beside the render`);
  else if (!/^#\s*SOURCE:/m.test(fs.readFileSync(d2, "utf8"))) problems.push(`C4 diagrams/${n}.d2 declares no "# SOURCE:" line: cite the deployment files and code each box and arrow comes from`);
}
const used = new Set([...tabs.flatMap((t) => t.diagrams || []), ...C4]);
for (const t of tabs) {
  for (const n of t.diagrams || []) {
    if (!CAPTION[n]) problems.push(`tab ${t.id}: diagram "${n}" has no caption in spec.diagrams`);
    if (!fs.existsSync(path.join(dir, "diagrams", `${n}.svg`))) problems.push(`tab ${t.id}: diagrams/${n}.svg is missing (render it)`);
  }
}
for (const n of Object.keys(CAPTION)) if (!used.has(n)) problems.push(`diagram "${n}" is captioned but no tab shows it`);
for (const f of flows) {
  const shownOn = new Set(f.shots.flatMap((s) => tabs.find((t) => t.id === s.tab)?.diagrams || []));
  if (f.noDiagram) continue;
  if (!f.diagram) problems.push(`flow ${f.name}: no diagram (set diagram: "<name>", or noDiagram: "<reason>")`);
  else if (!shownOn.has(f.diagram)) problems.push(`flow ${f.name}: diagram "${f.diagram}" is on none of its shots' tabs`);
}
for (const s of allShots) {
  if (!tabIds.has(s.tab)) problems.push(`shot ${s.id}: no tab "${s.tab}"`);
  const m = shots[s.id];
  const marks = s.marks || [];
  if (marks.length !== s.steps.length) problems.push(`shot ${s.id}: ${marks.length} marks but ${s.steps.length} steps`);
  const kind = kindOf(s);
  if (kind) problems.push(...KINDS[kind].check(s, m));
  else if (s.call) {
    if (!m || m.kind !== "call") { problems.push(`call ${s.id}: not sent yet (run capture.cjs)`); continue; }
    for (const mk of marks) if (!markLine(m, mk)) problems.push(`call ${s.id}: mark "${mk}" names no line (use request:<text> or answer:<text>)`);
  } else if (!m || !m.file || !fs.existsSync(path.join(dir, "img", m.file))) problems.push(`shot ${s.id}: no picture (run capture.cjs)`);
}
const own = spec.style && path.resolve(dir, spec.style);
if (own && !fs.existsSync(own)) problems.push(`style: ${spec.style} is missing from the guide folder`);
if (problems.length) {
  console.log(problems.map((p) => `REFUSED ${p}`).join("\n"));
  return 1;
}

const svgSize = (n) => {
  const s = fs.readFileSync(path.join(dir, "diagrams", `${n}.svg`), "utf8");
  const m = s.match(/viewBox="[-\d.]+ [-\d.]+ ([\d.]+) ([\d.]+)"/);
  return m ? [Math.round(+m[1]), Math.round(+m[2])] : [800, 600];
};
function diagram(n) {
  const [w, h] = svgSize(n);
  return `<figure class="dia"><a href="diagrams/${n}.svg"><img src="diagrams/${n}.svg" width="${w}" height="${h}" alt="${esc(CAPTION[n])}" loading="lazy"></a><figcaption class="caption">${esc(CAPTION[n])}</figcaption></figure>`;
}
function call(s, i) {
  const m = shots[s.id];
  return `<div class="card shot call" id="${s.id}">
  <div class="cardhead"><h3><span class="num">${i}.</span> ${esc(s.title)}</h3><span class="caption"><code>${esc(m.method)} ${esc(m.path)}</code></span></div>
  <p class="caption">Request</p><pre class="code">${numbered(m, s, "request")}</pre>
  <p class="caption">Answer</p><pre class="code">${numbered(m, s, "answer")}</pre>
  <ol class="steps">${s.steps.map((t) => `<li>${esc(t)}</li>`).join("")}</ol>
</div>`;
}
function shot(s, i) {
  const kind = kindOf(s);
  if (kind) return KINDS[kind].render(s, shots[s.id], i);
  if (s.call) return call(s, i);
  const m = shots[s.id];
  return `<div class="card shot" id="${s.id}">
  <div class="cardhead"><h3><span class="num">${i}.</span> ${esc(s.title)}</h3><span class="caption"><code>${esc(m.url.split("?")[0])}</code></span></div>
  <a href="img/${m.file}"><img src="img/${m.file}" width="${m.w}" height="${m.h}" alt="${esc(s.title)}: ${esc(s.steps.join(" "))}" loading="lazy"></a>
  <ol class="steps">${s.steps.map((t) => `<li>${esc(t)}</li>`).join("")}</ol>
</div>`;
}
// Four columns or more do not fit on a phone: there each row stacks, and each cell shows its column's name.
const table = (head, rows) => `<div class="scroll"><table${head.length > 3 ? ' class="wide"' : ""}><thead><tr>${head.map((x) => `<th>${esc(x)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c, i) => `<td${head.length > 3 ? ` data-label="${esc(head[i])}"` : ""}>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
function section(t, first) {
  const mine = allShots.filter((s) => s.tab === t.id);
  const who = t.who ? `<p class="caption">Sample account: <b>${esc(t.who)}</b>.${site.signInNote ? " " + esc(site.signInNote) : ""}</p>` : "";
  const roleTable = first && roles.length
    ? `<div class="card"><h3>Who does what?</h3>${table(["Role", "Sample account", "Does"], roles)}${spec.rolesNote ? `<p class="caption">${esc(spec.rolesNote)}</p>` : ""}</div>` : "";
  const fits = first && C4.length
    ? `<div class="card"><h3>How does it fit together?</h3><div class="dias">${C4.map(diagram).join("")}</div>${spec.c4Note ? `<p class="caption">${esc(spec.c4Note)}</p>` : ""}</div>` : "";
  const tables = (t.tables || []).map((x) => `<div class="card"><h3>${esc(x.title)}</h3>${table(x.head, x.rows)}</div>`).join("");
  const rules = t.rules?.length ? `<div class="banner" role="note"><span class="ic">!</span><div>${t.rules.map(esc).join(" ")}</div></div>` : "";
  const dias = t.diagrams?.length ? `<div class="card"><h3>How does it flow?</h3><div class="dias">${t.diagrams.map(diagram).join("")}</div></div>` : "";
  const steps = mine.length ? `<h2>Step by step</h2>
<p class="caption">${ext.stepsCaption?.(mine) ?? (mine.every((s) => s.call) ? "The red numbers on each request and answer match the numbered steps under it. Every answer is real, shown with its main headers; secrets and tokens are cut short." : mine.some((s) => s.call) ? "The red rings and numbers on each screen, request and answer match the numbered steps under it. Click a picture to open it full size." : "The red rings and numbers on each screen match the numbered steps under it. Click a picture to open it full size.")}</p>
${mine.map((s, i) => shot(s, i + 1)).join("\n")}` : "";
  return `<section data-tab="${t.id}">
<p class="answer">${esc(t.lead)}</p>
${who}
${roleTable}
${fits}
${t.can?.length ? `<div class="card"><h3>What can you do?</h3>${table(["Action", "Where"], t.can)}</div>` : ""}
${rules}
${tables}
${dias}
${steps}
</section>`;
}

const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(site.title || "User guide")}</title>
<link rel="icon" href="data:,">
<!-- page:css -->
<style>
.shot img, .dia img { display: block; max-width: 100%; height: auto; border: 1px solid var(--line); border-radius: var(--radius-sm); background: var(--surface-100); }
.shot > a { display: block; margin: var(--space-3) 0 var(--space-4); }
.shot .cardhead { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: var(--space-2); }
.dias { display: flex; flex-wrap: wrap; gap: var(--space-6); align-items: flex-start; }
.dia { margin: 0; flex: 1 1 100%; max-width: 100%; }
.dia img { margin: 0 auto; }
.dia figcaption { text-align: center; margin-top: var(--space-2); }
main h2 { margin-top: var(--space-8); }
pre.code { font-family: var(--font-mono); font-size: 13px; line-height: 1.6; background: var(--surface-200); border: 1px solid var(--line); border-radius: var(--radius-sm); padding: var(--space-3); white-space: normal; margin: var(--space-1) 0 var(--space-3); }
pre.code .ln { display: flex; }
pre.code .gut { flex: 0 0 auto; min-width: 2.2em; }
/* the rest of a line that wraps is set in, so that it does not read as a new line */
pre.code .tx { white-space: pre-wrap; overflow-wrap: anywhere; min-width: 0; padding-left: 2ch; text-indent: -2ch; }
${ext.css || ""}
.mk { display: inline-block; min-width: 1.6em; margin-right: 0.3em; border-radius: var(--radius-pill); background: var(--mark); color: var(--on-mark); font-weight: 700; text-align: center; }
</style>
</head>
<body>
<header class="top">
  <div class="wrap">
    <div class="label">${esc(site.label || "")}${site.date ? ` · ${esc(site.date)}` : ""}</div>
    <h1>${esc(site.heading || site.title || "User guide")}</h1>
    ${site.meta ? `<div class="caption">${esc(site.meta)}</div>` : ""}
    <nav class="tabs" aria-label="${esc(ext.navLabel || "Roles")}">
${tabs.map((t) => `      <button data-t="${t.id}">${esc(t.label)}</button>`).join("\n")}
    </nav>
  </div>
</header>
<main>
<div class="wrap">
${tabs.map((t, i) => section(t, i === 0)).join("\n")}
</div>
</main>
${site.footer ? `<footer class="foot"><div class="wrap caption">${esc(site.footer)}</div></footer>` : ""}
<script>
const tabs = [...document.querySelectorAll(".tabs button")];
const known = t => tabs.some(b => b.dataset.t === t);
function show(t) {
  tabs.forEach(b => b.setAttribute("aria-current", b.dataset.t === t ? "page" : "false"));
  document.querySelectorAll("section[data-tab]").forEach(s => s.classList.toggle("on", s.dataset.tab === t));
  if (location.hash.slice(1) !== t) history.replaceState(null, "", "#" + t);
}
tabs.forEach(b => b.addEventListener("click", () => { show(b.dataset.t); scrollTo(0, 0); }));
addEventListener("hashchange", () => { const h = location.hash.slice(1); if (known(h)) show(h); });
const start = location.hash.slice(1);
show(known(start) ? start : tabs[0].dataset.t);
</script>
</body>
</html>
`;
const src = path.join(dir, "guide.src.html");
fs.writeFileSync(src, html);
const extra = Object.entries(KINDS).map(([k, v]) => [v.noun || k, allShots.filter((s) => kindOf(s) === k).length]).filter(([, n]) => n);
console.log(`guide.src.html: ${tabs.length} tabs, ${allShots.filter((s) => !s.call && !kindOf(s)).length} screens${allShots.some((s) => s.call) ? `, ${allShots.filter((s) => s.call).length} API calls` : ""}${extra.map(([k, n]) => `, ${n} ${k}`).join("")}, ${used.size} diagrams`);
for (const n of used) {
  const [w, h] = svgSize(n);
  if (w > 1600 && w > 1.6 * h) console.log(`WIDE diagrams/${n}.svg is ${w} x ${h}: at page width its words are too small; draw it top to bottom (direction: down)`);
}

const out = page.dress(html, own);
const wrong = page.check(out);
if (wrong.length) {
  console.log(wrong.map((p) => `REFUSED ${p}`).join("\n"));
  return 1;
}
fs.writeFileSync(path.join(dir, "index.html"), out);
console.log(`built index.html (${Math.round(Buffer.byteLength(out) / 1024)} KB)`);
return 0;
}

if (require.main === module) process.exit(build(path.resolve(process.argv[2] || "")));
module.exports = { build, esc, markLine, numbered };
