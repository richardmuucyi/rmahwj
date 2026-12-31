// Opens the built guide in a browser and checks every tab at 1440 and 390 px in light, and at 1440 in dark:
// console errors, sideways scroll, pictures that did not load. Serves the folder itself, so no server to start or stop.
// Saves a full-page screenshot of each view for you to look at.
//
//   node look.cjs <guide-dir> [--out <folder>]
//
// Exit 0 clean, 1 on any problem.
const fs = require("fs");
const os = require("os");
const path = require("path");
const http = require("http");
const { loadPlaywright, launch } = require("./browser.cjs");

const dir = path.resolve(process.argv[2] || "");
if (!process.argv[2] || !fs.existsSync(path.join(dir, "index.html"))) {
  console.error("usage: node look.cjs <guide-dir> [--out <folder>]  (no index.html there: run build.cjs)");
  process.exit(2);
}
const oi = process.argv.indexOf("--out");
const OUT = oi > 0 ? path.resolve(process.argv[oi + 1]) : fs.mkdtempSync(path.join(os.tmpdir(), "guide-look-"));
fs.mkdirSync(OUT, { recursive: true });
const TYPES = { ".html": "text/html", ".svg": "image/svg+xml", ".jpg": "image/jpeg", ".png": "image/png", ".css": "text/css", ".js": "text/javascript" };

const server = http.createServer((req, res) => {
  const rel = decodeURIComponent(req.url.split("?")[0]).replace(/^\/+/, "") || "index.html";
  const f = path.join(dir, rel);
  if (!f.startsWith(dir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "content-type": TYPES[path.extname(f)] || "application/octet-stream" });
  fs.createReadStream(f).pipe(res);
});

server.listen(0, "127.0.0.1", async () => {
  const url = `http://127.0.0.1:${server.address().port}/index.html`;
  const b = await launch(loadPlaywright(dir));
  let bad = 0;
  for (const [w, theme] of [[1440, "light"], [390, "light"], [1440, "dark"]]) {
    const p = await (await b.newContext({ viewport: { width: w, height: 900 } })).newPage();
    const errs = [];
    p.on("console", (m) => m.type() === "error" && errs.push(m.text()));
    p.on("pageerror", (e) => errs.push(e.message));
    await p.goto(url, { waitUntil: "networkidle" });
    if (theme === "dark") await p.evaluate(() => (document.documentElement.dataset.theme = "dark"));
    const ids = await p.evaluate(() => [...document.querySelectorAll(".tabs button")].map((x) => x.dataset.t));
    for (const id of ids) {
      await p.evaluate((id) => document.querySelector(`.tabs button[data-t="${id}"]`).click(), id);
      await p.evaluate(async () => {
        for (const i of document.querySelectorAll("section.on img")) {
          i.loading = "eager";
          if (!i.complete) await new Promise((r) => { i.onload = i.onerror = r; });
        }
      });
      const r = await p.evaluate(() => ({
        side: document.documentElement.scrollWidth > innerWidth,
        broken: [...document.querySelectorAll("section.on img")].filter((i) => !i.naturalWidth).map((i) => i.getAttribute("src")),
        imgs: document.querySelectorAll("section.on img").length,
      }));
      if (r.side || r.broken.length) bad++;
      console.log(`${w} ${theme} ${id}: ${r.imgs} pictures${r.side ? " SIDEWAYS SCROLL" : ""}${r.broken.length ? " BROKEN " + r.broken.join(" ") : ""}`);
      await p.screenshot({ path: path.join(OUT, `${w}-${theme}-${id}.png`), fullPage: true });
    }
    if (errs.length) { bad++; console.log("console errors:", errs); }
  }
  await b.close();
  server.close();
  console.log(`screenshots: ${OUT}`);
  console.log(bad ? `${bad} problems` : "clean");
  process.exit(bad ? 1 : 0);
});
