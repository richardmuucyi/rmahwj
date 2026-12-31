# Recipes by app

Each recipe is one `osascript -l JavaScript -e '...'` call (JXA). **Tested** means it was
run on one Mac on 2026-12-11 and worked; **untested** means it is written from the app's
dictionary and has not been run: run it once on harmless data, and if it fails, read the
dictionary (`sdef <app path>`) and fix the recipe here.

Every write recipe below needs the user's go-ahead first (see SKILL.md, "Before acting").

## Contents
- Reminders · Calendar · Contacts · Notes · Mail · Messages · Music · Photos
- Safari · Finder · System Events · Shortcuts · iWork · Other apps

## Reminders
- List open reminders: `scripts/reminders-list.js [list]` (tested).
- Add (tested): `const R=Application("Reminders");const d=new Date();d.setHours(12,30,0,0);R.lists.byName("Reminders").reminders.push(R.Reminder({name:"Call bank",dueDate:d,remindMeDate:d}))`
  `remindMeDate` sets the alert; `dueDate` alone only sets the date shown. `setHours` and
  `new Date("...T09:00:00")` with no zone are local time. Check `reminders-list.js` first:
  if an open reminder with the same name exists, say so (the user may want it moved, not
  a second copy).
- Complete (untested): `const r=Application("Reminders").reminders.whose({name:"Call bank", completed:false})(); r.forEach(x=>x.completed=true)`. Check `r.length` first: more than one match means ask which.

## Calendar
- Events from today for N days: `scripts/calendar-events.js [days] [calendar]` (tested).
- Calendar names (tested): `Application("Calendar").calendars.name()`
- Repeating events are not expanded: a series shows only on its first date. For a weekly
  view that must include repeats, say this limit or use a Shortcut ("Find Calendar Events").
- Create (untested): `const C=Application("Calendar");C.calendars.byName("Work").events.push(C.Event({summary:"Review",startDate:new Date("2026-12-12T14:00:00"),endDate:new Date("2026-12-12T15:00:00")}))`

## Contacts
- Count (tested): `Application("Contacts").people.length`
- Find by name (untested): `const p=Application("Contacts").people.whose({name:{_contains:"Smith"}}); [p.name(), p.emails.value(), p.phones.value()]`
  Return only the fields the user asked for.

## Notes
- Count (tested): `Application("Notes").notes.length`
- Titles in a folder (tested): `Application("Notes").folders.byName("Notes").notes.name()`
- Body (`.plaintext()` tested): `.notes.byName("X").body()` returns **HTML**; `.plaintext()` returns text.
- Create (untested): `const N=Application("Notes");N.folders.byName("Notes").notes.push(N.Note({body:"<h1>Title</h1><p>Text</p>"}))`
  The first line of the body becomes the title.

## Mail
- Unread mail: `scripts/mail-unread.js` (tested). Counts every mailbox per account, the
  inbox apart, and names each other mailbox holding unread items. Do not answer "how many
  unread emails" from `inbox.unreadCount()` alone: it hides mail elsewhere, and summing
  everything counts unread drafts. Say where the
  unread items are.
- Accounts (tested): `Application("Mail").accounts.name()`
- Latest inbox subjects (untested): `const m=Application("Mail").inbox.messages; m.subject().slice(0,10)`
  Large inboxes are slow: prefer `whose({readStatus:false})` or a slice.
- Draft without sending (tested): `const M=Application("Mail");const d=M.OutgoingMessage({subject:"Hi",content:"Text",visible:true});M.outgoingMessages.push(d);d.toRecipients.push(M.Recipient({address:"a@b.c"}))`
  `visible:true` opens the draft for the user to check and send. Mail soon autosaves it
  into the account's Drafts mailbox, which syncs to the user's other devices. Call
  `d.send()` only after the user approved that exact message.
- Discard a draft you made, at the user's request (tested): close its window with
  `m.close({saving:"no"})` on the matching `M.outgoingMessages()` item, then delete the
  autosaved copy, matching subject **and** recipient so no other draft is touched:
  `const t=M.accounts.byName("iCloud").mailboxes.byName("Drafts").messages.whose({subject:"Hi"})().filter(m=>m.toRecipients.address().join(",")==="a@b.c"); t.forEach(m=>M.delete(m))`
  `delete` moves it to Deleted Messages, and the Drafts list can take a few seconds to
  update. Do not read properties of a message after closing it: that errors (-1700).

## Messages
- Chat count (tested): `Application("Messages").chats.length`
- **Message text cannot be read by scripting.** It lives in `~/Library/Messages/chat.db`,
  which needs Full Disk Access for the terminal app; do not try without the user asking.
- Send (tested; always confirm recipient and text first).
  Prefer `scripts/send-imessage.applescript` (checks the number, has `--dry-run`).
  The command inside it, the AppleScript form, works even with no earlier chat:
  `osascript -e 'tell application "Messages" to send "Text" to participant "+12025550123" of (1st account whose service type = iMessage)' -e 'return "sent"'`
  The JXA form `M.send("Text",{to: acc.participants.byName("+1...")})` fails with -1700
  (Can't convert types) before anything is sent; do not use it. Write the number as
  `+`, the country code and digits, no spaces. After sending, check a chat with that handle exists
  (`M.chats()` → `c.participants.handle()`); that confirms the send was queued, not that
  it was delivered, so ask the user whether it arrived.
- Finding the user's own number: Contacts usually has no "My Card" (`myCard()` returns
  null) and Messages accounts do not expose their handle. Ask the user, or search
  Contacts by the name they give; if a card has several numbers, show them and let the
  user pick.

## Music
- Summary (tested): `const A=Application("Music");[A.playlists.length, A.libraryPlaylists[0].tracks.length, A.playerState()]`
- Now playing (tested): `const t=Application("Music").currentTrack; [t.name(), t.artist()]` (errors when nothing is loaded)
- Control (untested, harmless): `.playpause()`, `.nextTrack()`, `.soundVolume = 40`

## Photos
- Count (tested; slow on big libraries, allow 90 s): `const P=Application("Photos");[P.mediaItems.length, P.albums.length]`
- Album names (untested): `Application("Photos").albums.name()`
- Export (untested): `P.export(P.albums.byName("X").mediaItems(), {to: Path("/path/folder")})`
  The folder must be one the user named.

## Safari
- Windows and tabs (tested): `const w=Application("Safari").windows(); [w.length, w.reduce((n,x)=>{try{return n+x.tabs.length}catch(e){return n}},0)]`
- Tab titles and URLs (tested): `Application("Safari").windows[0].tabs.name()`, `.tabs.url()`
- Open a URL (untested): `Application("Safari").openLocation("https://...")`
- `doJavaScript` in a page needs Develop › Allow JavaScript from Apple Events; do not
  ask the user to turn it on unless they want page scripting.

## Finder
- Desktop items and disks (tested): `const F=Application("Finder");[F.desktop.items.length, F.disks.length]`
- Reveal a file (untested): `F.reveal(Path("/path/file")); F.activate()`
- `F.delete(...)` moves to Trash: a write, confirm first.

## System Events
- Visible apps and dark mode (tested): `const S=Application("System Events");[S.applicationProcesses.whose({backgroundOnly:false}).length, S.appearancePreferences.darkMode()]`
- Toggle dark mode (untested): `S.appearancePreferences.darkMode = true`
- `S.keystroke(...)` and clicking UI elements drive **any** app as if the user typed: the
  riskiest thing here. It also needs Accessibility permission. Use only when asked, name
  the app and keys first, and prefer the app's own dictionary.

## Shortcuts
- Count (tested): `Application("Shortcuts Events").shortcuts.length`
- Names (tested): `Application("Shortcuts Events").shortcuts.name()`
- Run (untested): `Application("Shortcuts Events").shortcuts.byName("X").run({withInput:"text"})`
  A shortcut can do anything; read what it does (ask the user) before running one for the
  first time. This is the route to apps with no dictionary: Maps, Home, Weather, Freeform, Focus.

## iWork and media apps
Scripting names on the test Mac (another version of iWork may use plain `Keynote`): `Keynote Creator Studio`, `Numbers Creator Studio`,
`Pages Creator Studio`, `GarageBand`, `iMovie`. Open documents (tested):
`Application("Keynote Creator Studio").documents.length`.
Export a Keynote file to PDF (untested): `const K=Application("Keynote Creator Studio");const d=K.open(Path("/in.key"));K.export(d,{to:Path("/out.pdf"),as:"PDF"})`

## Other apps
TV, Preview, TextEdit, QuickTime Player, Terminal, System Settings, Script Editor,
Automator, Console, System Information, App Store and Screen Sharing all answered
`Application(n).windows.length` (tested); their dictionaries are small. Third-party apps
with dictionaries: Chrome, Edge, Outlook, Word, Excel, PowerPoint, iTerm, Ghostty,
ChatGPT. To see what any app exposes: `sdef "/Applications/X.app" | grep -E "<(command|class) name"`
(this reads a file, so it runs in the sandbox).
