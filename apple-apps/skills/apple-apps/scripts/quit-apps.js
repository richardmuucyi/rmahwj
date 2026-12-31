// Quit the named apps normally (an app with unsaved work asks the user first).
// Usage: osascript -l JavaScript quit-apps.js "App One" "App Two" ...
// Names are the scripting names (e.g. "Keynote Creator Studio", not "Keynote").
function run(argv) {
  return argv.map(n => {
    try {
      const a = Application(n);
      if (!a.running()) return n + ": not running";
      a.quit();
      return n + ": quit";
    } catch (e) { return n + ": ERROR " + e.message; }
  }).join("\n") || "No app names given.";
}
