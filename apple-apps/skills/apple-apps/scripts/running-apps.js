// Visible (Dock) apps that are running, with launch time in local time, oldest first.
// Usage: osascript -l JavaScript running-apps.js [since HH:MM]
// With "since", lists only apps launched at or after that local time today:
// use it to find the apps a script launched, so you quit those and no others.
ObjC.import("AppKit");
function pad(n) { return (n < 10 ? "0" : "") + n; }
function run(argv) {
  let since = null;
  if (argv.length) {
    const [h, m] = argv[0].split(":").map(Number);
    since = new Date(); since.setHours(h, m, 0, 0);
  }
  const apps = $.NSWorkspace.sharedWorkspace.runningApplications;
  const rows = [];
  for (let i = 0; i < apps.count; i++) {
    const a = apps.objectAtIndex(i);
    if (a.activationPolicy != 0) continue; // 0 = regular app with a Dock icon
    const name = ObjC.unwrap(a.localizedName);
    const ld = a.launchDate;
    const d = ld.isNil() ? null : new Date(ld.timeIntervalSince1970 * 1000);
    if (since && (!d || d < since)) continue;
    const when = d ? d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) +
      " " + pad(d.getHours()) + ":" + pad(d.getMinutes()) + ":" + pad(d.getSeconds()) : "unknown";
    rows.push([d ? d.getTime() : 0, when + "  " + name]);
  }
  rows.sort((x, y) => x[0] - y[0]);
  return rows.map(r => r[1]).join("\n") || "None.";
}
