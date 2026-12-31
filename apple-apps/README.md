# apple-apps

One skill that lets Claude read and control your Mac's own apps through `osascript`: Reminders, Calendar, Contacts, Notes, Mail, Messages, Music, Photos, Safari, Finder, System Events, Shortcuts, iWork and other scriptable apps.

```
what's on my calendar this week, and which reminders are due?
add a reminder to pay the rent on the 29th, 9am
how many unread emails do I have? close any apps you open
```

Claude starts it on its own when your request fits.

## What it is careful about

- **Reading** is done when you ask, and it prints only what you asked for.
- **Sending, deleting and typing for you** wait for your yes. You see the exact recipient and text first. An email is left as a draft for you to send.
- **Phone numbers** need a country code, so it never guesses who to text.
- **Apps it opened** are listed at the end, and it offers to quit those and no others.

## Install

```
/plugin marketplace add richardmuucyi/rmahwj
/plugin install apple-apps@rmahwj
/reload-plugins
```

## What it needs

- macOS. Nothing to install.
- Your permission: macOS asks once for each app the first time your terminal controls it (System Settings, Privacy & Security, Automation).
- With Claude Code's Bash sandbox on, `osascript` has to run outside it. Add `"osascript"` and `"osascript *"` to `sandbox.excludedCommands` in your settings. Every `osascript` call then runs without the sandbox, so decide whether you want that.

It writes nothing of its own and uploads nothing. What Claude reads from your apps becomes part of the conversation.

## What it cannot do

- Read your messages: Messages can send through scripting but not read.
- Show every date of a repeating calendar event: scripting gives only the first one.
- Control apps without a scripting dictionary, such as Maps or Home, except through a Shortcut you made.

## Read this first

A skill can run commands with your permissions, and this one can reach your mail, messages and contacts. Read `SKILL.md` and `scripts/` before you install the plugin.

Tested on macOS with the apps in Apple's own set. `references/recipes.md` marks each recipe as tested or untested. It does nothing on Windows or Linux.

## Tests

No automated tests ship with it. `skills/apple-apps/evals/` holds four tasks with what a good answer must show, and 20 requests that should or should not start the skill, for you to run by hand.
