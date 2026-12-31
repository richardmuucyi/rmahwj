# five-steps

One skill that takes something you are building through the five-step process Elon Musk describes, in its order:

1. Question every requirement.
2. Delete parts and process.
3. Simplify and optimize.
4. Speed up.
5. Automate.

It works on a product, a spec, a plan, a codebase or a way of working. Claude reads the material and pushes back; you make every call.

```
take this spec through the five steps
which of these requirements are dumb?
pick up the five-step record for the booking page
```

## How it goes

- **One question at a time**, in a short message: what the requirement demands, who asked for it, what it costs to keep, and what Claude would do.
- **A requirement needs a person's name.** "The security team" is not one. Without a name it goes to the list of cuts.
- **Ideas for a later step are parked**, so you don't automate something you are about to delete.
- **You can stop after any item.** The record says where to pick up.

## Install

```
/plugin marketplace add richardmuucyi/rmahwj
/plugin install five-steps@rmahwj
/reload-plugins
```

## What it needs and writes

- **Needs:** nothing beyond Claude Code. It has no scripts.
- **Writes:** one Markdown record in your project, named after the date and the target. It changes your spec or code only when you say so.

## Read this first

A skill runs with your permissions. Read `SKILL.md` before you install the plugin.

Used on macOS. Not tried on Windows or Linux, though it has nothing tied to one system.

## Tests

No automated tests ship with it.
