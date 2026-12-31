// Unread mail counts: per account, the inbox and every other mailbox that has unread mail.
// Usage: osascript -l JavaScript mail-unread.js
// Prints counts and mailbox names only, never subjects, senders or bodies.
// Count all mailboxes, then explain: the inbox can show 0 while the sum of every mailbox
// says "1 unread", and that one is a draft. Report the inbox and each other mailbox by name, and say when unread items
// sit in Drafts, Sent, Junk or Trash, which are rarely what "unread email" means.
function run() {
  const M = Application("Mail");
  const out = [];
  let total = 0;
  for (const a of M.accounts()) {
    let inbox = 0, rest = [];
    const walk = (boxes, prefix) => {
      const names = boxes.name(), counts = boxes.unreadCount();
      names.forEach((n, i) => {
        const full = prefix + n;
        if (n.toUpperCase() === "INBOX") inbox += counts[i];
        else if (counts[i] > 0) rest.push(full + " " + counts[i]);
        total += counts[i];
        try { walk(boxes[i].mailboxes, full + "/"); } catch (e) {} // nested mailboxes
      });
    };
    walk(a.mailboxes, "");
    out.push(a.name() + ": inbox " + inbox + (rest.length ? "; elsewhere: " + rest.join(", ") : "; nothing unread elsewhere"));
  }
  out.push("Total unread, all mailboxes: " + total);
  return out.join("\n");
}
