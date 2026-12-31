// Events from today for N days (default 1), all calendars, local time.
// Usage: osascript -l JavaScript calendar-events.js [days] [calendar name]
// Calendar's scripting does not expand repeating events: a weekly meeting shows
// only on the day its series began. Say so when it matters.
function pad(n) { return (n < 10 ? "0" : "") + n; }
function local(d) {
  return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) +
    " " + pad(d.getHours()) + ":" + pad(d.getMinutes());
}
function run(argv) {
  const days = argv.length ? parseInt(argv[0], 10) : 1;
  const start = new Date(); start.setHours(0, 0, 0, 0);
  const end = new Date(start.getTime() + days * 86400000);
  const C = Application("Calendar");
  let cals = C.calendars();
  if (argv.length > 1) cals = cals.filter(c => c.name() === argv[1]);
  const rows = [];
  for (const c of cals) {
    // Filter inside Calendar; reading every event and filtering here is very slow.
    const ev = c.events.whose({ _and: [
      { startDate: { _greaterThanEquals: start } },
      { startDate: { _lessThan: end } } ] });
    const s = ev.startDate(), t = ev.summary(), a = ev.alldayEvent();
    s.forEach((d, i) => rows.push([d.getTime(),
      (a[i] ? local(d).slice(0, 10) + " all day" : local(d)) + "  " + t[i] + "  [" + c.name() + "]"]));
  }
  rows.sort((x, y) => x[0] - y[0]);
  return rows.length ? rows.map(r => r[1]).join("\n") : "No events.";
}
