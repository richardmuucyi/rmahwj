# design-round

One skill for choosing how something looks: a button, an icon, a web page, a character, a 3D model, a picture or a film. This plugin adds no hooks or panels.

A round has five steps:

1. Start from what is already decided.
2. Draw each design at its real size, with today's design beside it.
3. Ask blind testers what they see.
4. Have a fresh agent write up what they said.
5. Wait for your pick. Code for the new look starts after that.

## Blind testers

A subagent is not a blind tester: it can see your messages and the names of your projects. `scripts/ask-tester.sh` starts a separate Claude with a short instruction, your question and a folder of pictures, and nothing else. With `--probe WORD...` it first asks a tester what it already knows, and fails if the answer holds one of your words.

The testers are AI. They find a wrong guess, a broken layout or an unclear button early. They do not replace showing the design to people.

## Install

```
/plugin marketplace add richardmuucyi/rmahwj
/plugin install design-round@rmahwj
/reload-plugins
```

Then ask in your own words, for example "show me some designs for this button to pick from".

## What it needs

- The `claude` command, signed in. Each tester is one run of `claude -p` and uses your plan or API credit. It uses the Sonnet model unless you name another.
- bash. On Windows that is Git Bash.

The pictures you test are sent to Claude, as any picture in a session is. The skill writes the answers to the file you name.

## Read this first

A skill can run commands with your permissions. Read `SKILL.md` and `scripts/` before you install the plugin.

Tested on macOS with Claude Code 2.1.358. Not tried on Windows or Linux yet.
