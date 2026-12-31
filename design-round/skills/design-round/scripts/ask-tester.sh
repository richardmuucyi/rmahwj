#!/bin/bash
# Asks one tester who knows nothing about the project. An agent from the Agent tool is handed what the owner typed while
# the session was working, and lists of skills and folders that name the project; a claude started in a repo loads its
# CLAUDE.md and memory too. This tester gets a short instruction, the question and the Read tool.
#
#   ask-tester.sh FOLDER QUESTION_FILE ANSWER_FILE [MODEL]   FOLDER holds the pictures and nothing else, outside any repo
#   ask-tester.sh --probe WORD...                            what a tester knows before the test; exit 1 if it names a WORD
#
# MODEL is sonnet unless given. Several can run at once. It needs the network and your Claude Code
# sign-in: run it outside the Bash sandbox when that is on.
set -uo pipefail

stop() { echo "ask-tester: $1" >&2; exit 2; }

ask() { # FOLDER MODEL, the question on stdin
  cd "$1" && unset CLAUDECODE CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_SESSION_ID &&
    CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 CLAUDE_CODE_DISABLE_CLAUDE_MDS=1 claude -p --restricted --model "$2" \
      --system-prompt "You take part in a short test of designs. Answer honestly from what you see in the pictures you are given." \
      --tools Read --allowed-tools Read --disable-slash-commands --strict-mcp-config --no-session-persistence --output-format text
}

if [ "${1:-}" = --probe ]; then
  shift; [ $# -gt 0 ] || stop "--probe needs the words that would give the design away, such as: checkout button"
  empty=$(mktemp -d) || exit 2; trap 'rm -rf "$empty"' EXIT
  told=$(ask "$empty" sonnet <<< "Before the test starts: list everything you have been told so far, word for word where you can: instructions, notes, reminders, names of people, projects, folders, tools, dates. Do not open any file.") || stop "the tester did not start: $told"
  printf '%s\n' "$told"
  for word in "$@"; do grep -qiF -- "$word" <<< "$told" && { echo "ask-tester: the tester already knows \"$word\"" >&2; exit 1; }; done
  exit 0
fi

[ $# -ge 3 ] || stop "usage: ask-tester.sh FOLDER QUESTION_FILE ANSWER_FILE [MODEL], or --probe WORD..."
folder=$(cd "$1" 2>/dev/null && pwd -P) || stop "no folder $1"
[ -s "$2" ] || stop "no question in $2"
git -C "$folder" rev-parse --show-toplevel >/dev/null 2>&1 && stop "$folder is inside a repo, whose files a tester could read"
other=$(find "$folder" -mindepth 1 ! -iname '*.png' ! -iname '*.jpg' ! -iname '*.jpeg' ! -iname '*.webp' | head -3)
[ -z "$other" ] || stop "$folder holds more than pictures: $other"

# The Read tool opens a file by its name and lists no folder: a tester who is not told the names guesses at them, and
# misses every picture whose name it did not guess.
pictures=$(cd "$folder" && find . -type f | sed 's|^\./||' | sort)
[ -n "$pictures" ] || stop "$folder holds no picture"
# Only the last message comes back, so an answer given before the next picture is opened would be lost.
question="$(cat "$2")

Put all your answers, the first ones too, in one last message after you have opened the last picture.

The pictures, to open by name with Read:
$pictures"
answer=$(ask "$folder" "${4:-sonnet}" <<< "$question") || stop "the tester did not answer: $answer"
[ -n "$answer" ] || stop "the tester's answer is empty"
printf '%s\n' "$answer" > "$3"
