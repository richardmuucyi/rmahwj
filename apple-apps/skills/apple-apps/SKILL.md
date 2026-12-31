---
name: apple-apps
description: Read from and control the Mac's own apps with osascript (AppleScript or JXA) — Reminders, Calendar, Contacts, Notes, Mail, Messages, Music, Photos, Safari, Finder, System Events, Shortcuts, Keynote, Pages, Numbers and any other scriptable app. Use whenever the user asks about or wants to change something in a Mac app — "what's on my calendar", "list my reminders", "add a reminder", "make a note", "draft an email", "text someone", "what's playing", "which tabs are open", "run my shortcut", "quit those apps", "turn on dark mode" — even if they never say osascript or AppleScript, and before writing any osascript command. Holds tested scripts, per-app recipes, how osascript behaves in Claude Code's sandbox, and the safety rules for sending, deleting and keystrokes. Not for building macOS apps (Xcode) or for web pages in Chrome (claude-in-chrome).
---

# Apple apps with osascript

macOS apps that publish a scripting dictionary can be read and driven with `osascript`.
Use JXA (`osascript -l JavaScript`) by default: it returns arrays and strings that are
easy to format, and the bundled scripts are JXA.

## How osascript runs here

With Claude Code's Bash sandbox off, any `osascript` call works. With it on, the sandbox
blocks Apple Events, unless the user's settings list `osascript` and `osascript *` in
`sandbox.excludedCommands`. A call then runs outside the sandbox **only when the whole
Bash command is a single osascript call**. Anything else stays sandboxed and fails, so:

- One `osascript ...` per Bash call. No `cd`, pipes, `&&`, `$(...)` or heredocs;
  `2>&1` is fine.
- Run a bundled script as `osascript -l JavaScript <skill dir>/scripts/<name>.js args`,
  with the absolute path, never through a shell or Python wrapper.
- Errors that mean "sandboxed": `Connection invalid`, `-600`, `-10822`, `-1701` together
  with an XPC message. Check the command was a lone osascript call. If it was, the
  exclusion is missing: tell the user which two entries to add, and that they decide.
- `-1743` (not authorised to send Apple Events) is macOS privacy, not the sandbox: the
  user allows the terminal app under System Settings › Privacy & Security › Automation.
- Reading a dictionary with `sdef` reads a file and works inside the sandbox.

## Bundled scripts (tested 2026-12-11; exceptions noted in the row)

| Script | Does |
|---|---|
| `scripts/reminders-list.js [list]` | Open reminders by list, due dates in local time |
| `scripts/calendar-events.js [days] [calendar]` | Events from today for N days (default 1), local time, sorted |
| `scripts/mail-unread.js` | Unread mail per account: inbox, and each other mailbox with unread items by name |
| `scripts/send-imessage.applescript [--dry-run] "+COUNTRYCODE…" "Text"` | Sends one iMessage to a phone number with country code; refuses local numbers, emails and empty text. Run with `--dry-run` first and show its line to the user as the confirmation; run without it only after they approve. AppleScript, so call it as `osascript <path>` with no `-l JavaScript`. Dry run, refusals and a live send tested |
| `scripts/running-apps.js [HH:MM]` | Visible running apps with launch times; with a time, only those launched since then |
| `scripts/quit-apps.js "App" ...` | Quits the named apps normally; skips any not running |

Everything else is in `references/recipes.md`, one section per app, each recipe marked
tested or untested. Read the section for the app at hand before writing your own
command; when you fix or test a recipe, update its mark.

## Before acting

Reading is safe to do when asked. Changing things on the user's behalf is not reversible
in the same way, so sort every request into one of these:

- **Read** (list, count, search, show): go ahead. Print what was asked and no more:
  messages, mail and contacts are private, so give counts or the specific item, not a
  dump of everything.
- **Change something only the user sees** (add a reminder, create a note or calendar
  event, play music, toggle dark mode): go ahead when the request names it plainly; say
  what you did. If the target is ambiguous (two reminders match, which calendar?), ask.
- **Reaches another person or cannot be taken back** (send a message or email, delete or
  move to Trash, export to a folder the user did not name, run a shortcut for the first
  time): show the exact recipient, text or items, and ask before running it. For email,
  prefer a visible draft the user sends.
- **Check every recipient, drafts included.** Before writing anything addressed to
  someone, look at the address or number: a domain that cannot exist (`.invalid`,
  `.test`, `example.com`), a typo, or a handle not in Contacts. Say so in the reply even
  when you only made a draft, since the user may press Send without looking.
- **System Events keystrokes or UI clicks**: these drive any app as if the user typed,
  into whatever window has focus. Use only when asked and there is no dictionary route;
  name the app and the keys first.

## Side effects to clean up

Asking an app anything **launches it** if it is not running. Before a task that touches
apps the user may not have open, note the time (`date +%H:%M`, its own Bash call). After
the task, run `running-apps.js <that time>` to see what you launched, and offer to quit
those with `quit-apps.js` (quit them when the user already asked you to close what you
open). To confirm, run `running-apps.js <time>` again **after** the quit call has
returned, not alongside it: an app can take a moment to close. If something else may be
opening apps at the same time (another session, the user), the list shows what started
since that time, not what you started: say "started since 09:51" rather than claiming
them all. Leave an app open while it holds something you made for the user to finish,
such as a Mail draft window; quitting it would bring up a save prompt. Never quit an app that was running before you started: the
user may have work in it. `quit-apps.js` quits normally, so an app with unsaved changes
asks the user rather than losing them.

## Getting it right

- **Filter inside the app, read in batches.** `list.reminders.whose({completed:false}).name()`
  is one Apple Event; looping over items and calling `.name()` on each is one per item and
  can take minutes on Mail, Photos or Calendar.
- **Dates.** JXA returns JavaScript `Date`s. Format them with `getHours()` and friends
  (local time). `toISOString()` gives UTC, which is off by the time zone offset. To create a date, `new Date("2026-12-12T09:00:00")`
  without a zone is local.
- **Calendar does not expand repeating events** through scripting. Say so when the user
  asks for a week view and a repeat might be missing.
- **Messages can send but not read.** Message text is only in `chat.db`, which needs Full
  Disk Access; do not go there unless the user asks.
- **Scripting names can differ from the Dock name**: iWork may be `Keynote`, `Numbers` and
  `Pages`, or `Keynote Creator Studio` and so on, by version. If `Application("X")` fails with
  "Can't get object", look up the app's bundle name in `/Applications`.
- **No dictionary** (Maps, Home, Weather, Freeform, Focus): run a Shortcut through
  `Shortcuts Events` instead, or say it cannot be scripted.
- **AppleScript variable names can clash with the app's own words.** Inside
  `tell application "Messages"`, a variable called `handle` was read as Messages'
  `handle` property and failed with -1728 ("Can't get handle"). Name variables so no app
  would use the word (`phoneNum`, `msgText`), and test the path inside the `tell` block,
  since a dry run that returns before it will not catch this.
- A missing object raises an error that kills the whole script: wrap per-item work in
  `try { } catch (e) { }` when one failure should not stop the rest.
