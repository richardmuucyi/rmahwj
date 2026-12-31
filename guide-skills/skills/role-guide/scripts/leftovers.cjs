// Files a tool leaves in a guide folder that must never reach the people the guide is shared with: browser captures
// (.playwright-cli/, .playwright-mcp/), the d2 visual review's <name>.review.png, starter templates copied in and not
// removed, and any other dot file or folder (.env, .git/). They are easy to miss and
// end up in the zip. build.cjs and pack.cjs both refuse a folder that holds one.
const fs = require("fs");
const path = require("path");

const LEFTOVER = [
  [(n) => n.startsWith("."), "a dot file or folder (tool captures, settings, secrets)"],
  [(n) => n.endsWith(".review.png"), "the d2 visual review's screenshot (pass it --out-dir <a temp folder>)"],
  [(n) => /\.template\./.test(n), "a starter template copied in and not removed"],
  [(n) => n === "node_modules", "installed packages"],
];

function leftovers(dir) {
  const found = [];
  const walk = (d) => {
    for (const e of fs.readdirSync(d, { withFileTypes: true })) {
      const p = path.join(d, e.name);
      const hit = LEFTOVER.find(([test]) => test(e.name));
      if (hit) found.push({ file: path.relative(dir, p).split(path.sep).join("/") + (e.isDirectory() ? "/" : ""), why: hit[1] });
      else if (e.isDirectory()) walk(p);
    }
  };
  walk(dir);
  return found;
}

const report = (found) =>
  found.map((f) => `REFUSED ${f.file} is ${f.why}: delete it`).join("\n");

module.exports = { leftovers, report };
