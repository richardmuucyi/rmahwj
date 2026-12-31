// The page's plain style and its last check. build.cjs writes guide.src.html with one marker, <!-- page:css -->;
// this puts assets/page.css there, then the guide's own style file when the spec names one (`style`), and refuses a
// page that would load anything from another address: a guide must open anywhere, also with no network.
const fs = require("fs");
const path = require("path");

const MARKER = "<!-- page:css -->";
const PLAIN = path.join(__dirname, "..", "assets", "page.css");

// `own` is the path of the guide's own CSS file, or undefined.
function dress(html, own) {
  const css = [PLAIN, own].filter(Boolean).map((f) => fs.readFileSync(f, "utf8")).join("\n");
  return html.replace(MARKER, () => `<style>\n${css}</style>`);
}

function check(html) {
  const problems = [];
  if (html.includes(MARKER)) problems.push(`the marker ${MARKER} is still in the page`);
  if (!/<title>\s*[^<\s][^<]*<\/title>/.test(html)) problems.push("the page has no title");
  const far = "[^\"'\\s>)]*";
  for (const m of html.matchAll(new RegExp(`<(script|link|img|iframe|source|video|audio)\\b[^>]*?\\b(?:src|href)\\s*=\\s*["']?((?:https?:)?//${far})`, "gi"))) problems.push(`the page loads a ${m[1]} from ${m[2]}`);
  for (const css of html.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/gi)) {
    for (const m of css[1].matchAll(new RegExp(`(?:@import\\s+|url\\()\\s*(?:url\\()?["']?((?:https?:)?//${far})`, "gi"))) problems.push(`the page's style loads ${m[1]}`);
  }
  return problems;
}

module.exports = { dress, check };
