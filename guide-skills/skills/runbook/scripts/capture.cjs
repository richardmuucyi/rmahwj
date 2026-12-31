// Runs a runbook for real, top to bottom: every command in bash, every server started and waited for, every screen
// opened and ringed, every API call sent; then stops what each flow started. What the reader will see is what ran.
//
//   SRC=<folder> node capture.cjs <runbook-dir> [item-id ...]
//
// <runbook-dir> holds runbook-spec.cjs. Set each variable the spec's shellVars names (the reader sets the same ones).
// Item ids pick whole flows. Run it from a folder where `playwright` resolves. Exit 1 if any item failed.
// It reuses the role-guide skill's capture loop (screens, rings, API calls) and adds command steps (commands.cjs).
const fs = require("fs");
const path = require("path");
const { capture } = require(path.resolve(__dirname, "..", "..", "role-guide", "scripts", "capture.cjs"));
const { Runner } = require("./commands.cjs");

const dir = path.resolve(process.argv[2] || "");
if (!process.argv[2] || !fs.existsSync(path.join(dir, "runbook-spec.cjs"))) {
  console.error("usage: SRC=<folder> node capture.cjs <runbook-dir> [item-id ...]  (no runbook-spec.cjs there)");
  process.exit(2);
}
const spec = require(path.join(dir, "runbook-spec.cjs"));
let runner;
try { runner = new Runner(spec, dir); } catch (e) { console.error(e.message); process.exit(2); }

// Ctrl+C on capture still stops every server it started.
for (const sig of ["SIGINT", "SIGTERM"]) process.on(sig, () => { runner.stopAll(); process.exit(130); });

(async () => {
  let result;
  try {
    result = await capture(dir, process.argv.slice(3), {
      specFile: "runbook-spec.cjs",
      kinds: { cmd: (s, ctx) => runner.item(s, ctx) },
      flowEnd: async (flow) => [...(await runner.stopFlow(flow.name)), ...(await runner.cleanup(flow))],
      stopOnFail: true,
      showAddress: true,
    });
  } finally {
    runner.stopAll();
  }
  console.log(`full output of each command: ${runner.logs}`);
  process.exit(result.usage ? 2 : result.fails ? 1 : 0);
})();
