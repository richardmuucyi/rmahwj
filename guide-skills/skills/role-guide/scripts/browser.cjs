// Finds Playwright and starts a browser. Playwright is looked up from the current folder, then the guide folder,
// then this skill; the browser is the installed Edge or Chrome when there is one, else Playwright's own Chromium.
const path = require("path");

function loadPlaywright(guideDir) {
  for (const from of [process.cwd(), guideDir, __dirname].filter(Boolean)) {
    try { return require(require.resolve("playwright", { paths: [from] })); } catch {}
  }
  console.error("playwright not found: run from the app's repo root, or `npm i -D playwright` in the guide folder");
  process.exit(2);
}

async function launch(pw) {
  const want = process.env.GUIDE_BROWSER;
  for (const channel of want ? [want] : ["msedge", "chrome", undefined]) {
    try { return await pw.chromium.launch(channel ? { channel } : {}); } catch {}
  }
  console.error("no browser could start: install one with `npx playwright install chromium`");
  process.exit(2);
}

module.exports = { loadPlaywright, launch, path };
