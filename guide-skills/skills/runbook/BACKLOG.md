# Backlog

Checks a script could do, which the skill now leaves to the agent.

## A second shell

Commands are captured in one shell on one system (Git Bash on Windows when the skill was written). A reader on a Mac
or Linux meets other paths, other quoting and other tools (`sed -i`, `open`). Today the reply asks a person on
another system to run it once.

Done when: `capture.cjs --shell <bash>` runs the same spec in a second shell (WSL, a Linux container), and the
self-test shows a step that works in one and fails in the other.

## A cold run from a fresh clone

Capture runs against the repos as they are on disk, with their installed packages and built files. A step the reader
needs (an `npm ci`, a build) can be missing while capture still passes, because an earlier session left the result
behind. Reviewer 3 reads for this; nothing runs it.

Done when: `capture.cjs --fresh` clones each repo named in the spec into a scratch folder at the spec's branch, points
the reader's variables at it, and runs the whole spec there.
