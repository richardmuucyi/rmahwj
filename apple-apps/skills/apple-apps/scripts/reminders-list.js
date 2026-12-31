// Open (incomplete) reminders, grouped by list, due dates in local time.
// Usage: osascript -l JavaScript reminders-list.js [list name]
function pad(n) { return (n < 10 ? "0" : "") + n; }
function local(d) {
  return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) +
    " " + pad(d.getHours()) + ":" + pad(d.getMinutes());
}
function run(argv) {
  const R = Application("Reminders");
  let lists = R.lists();
  if (argv.length) lists = lists.filter(l => l.name() === argv[0]);
  const out = [];
  for (const l of lists) {
    const open = l.reminders.whose({ completed: false });
    // Batch getters: one Apple Event per property, not one per reminder.
    const names = open.name(), dues = open.dueDate();
    if (!names.length) continue;
    out.push("## " + l.name());
    names.forEach((n, i) => out.push("- " + n + (dues[i] ? "  (due " + local(dues[i]) + ")" : "")));
  }
  return out.length ? out.join("\n") : "No open reminders.";
}
