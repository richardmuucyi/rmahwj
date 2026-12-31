#!/bin/bash
# Keep the Mac awake with `caffeinate -dims` in a Rex tab named Caffeine.
#
#   bash caffeine.sh on [DURATION]   start; never closes a pane, and does nothing if already on for that long
#   bash caffeine.sh off             close every caffeinate pane in every Rex session
#   bash caffeine.sh status          say whether it is on and when it stops
#
# DURATION is 45s, 90m, 2h, 1h30m or a bare number of minutes; omit it for no limit.
# Run with the Bash sandbox off: rex cannot reach its server inside it, and
# pgrep there cannot see processes an earlier command started.

set -u -o pipefail   # pipefail: a failed rex call must not read as "no panes"

TAB=Caffeine
SIG='^caffeinate -dims'   # matches what `on` starts, with or without -t

to_seconds() {
  local d=$1 total=0 n
  if [[ $d =~ ^[0-9]+$ ]]; then
    ((10#$d > 0)) || return 1
    echo $((10#$d * 60))
    return
  fi
  [[ -n $d && $d =~ ^([0-9]+h)?([0-9]+m)?([0-9]+s)?$ ]] || return 1
  while [[ $d =~ ^([0-9]+)([hms])(.*)$ ]]; do
    n=$((10#${BASH_REMATCH[1]}))
    case ${BASH_REMATCH[2]} in
      h) total=$((total + n * 3600)) ;;
      m) total=$((total + n * 60)) ;;
      s) total=$((total + n)) ;;
    esac
    d=${BASH_REMATCH[3]}
  done
  ((total > 0)) || return 1
  echo $total
}

# ps etime is [[dd-]hh:]mm:ss
etime_seconds() {
  local e=${1// /} d=0 h=0 m s a b c
  case $e in *-*) d=${e%%-*}; e=${e#*-} ;; esac
  IFS=: read -r a b c <<<"$e"
  if [ -n "$c" ]; then h=$a; m=$b; s=$c; else m=$a; s=$b; fi
  echo $((10#$d * 86400 + 10#$h * 3600 + 10#$m * 60 + 10#$s))
}

human() {
  local s=$1 h m
  h=$((s / 3600)); m=$(((s % 3600) / 60))
  if ((h > 0)); then echo "${h}h${m}m"; elif ((m > 0)); then echo "${m}m"; else echo "${s}s"; fi
}

# Panes whose own program is our caffeinate, in every Rex session. Never go by
# the tab's name: a tab named Caffeine can hold other panes, and closing it
# would end what runs in them.
caffeine_panes() {
  local sessions s blocks b pid
  sessions=$(rex ls --json | jq -r '.sessions[].session_id') || return 1
  for s in $sessions; do
    # One session at a time: `rex block ls -A` refuses --json.
    blocks=$(rex block ls -s "$s" --json | jq -r '.blocks[].block_id') || return 1
    for b in $blocks; do
      # .child is the program the pane was opened to run; in a shell pane it is
      # the login shell, so a caffeinate typed into a shell never matches.
      pid=$(rex block call -s "$s" -b "$b" process 2>/dev/null </dev/null | jq -r '.child.pid // empty' 2>/dev/null)
      [ -n "$pid" ] || continue
      [[ $(ps -o args= -p "$pid") =~ $SIG ]] && echo "$b"
    done
  done
  return 0
}

close_panes() {
  local panes b n=0
  panes=$(caffeine_panes) || { echo "Could not list the Rex panes; nothing was closed." >&2; return 1; }
  for b in $panes; do
    rex block close "$b" >/dev/null && n=$((n + 1))
  done
  # Give caffeinate a moment to exit after its pane closes.
  for _ in 1 2 3 4 5; do
    ((n == 0)) && break
    pgrep -f "$SIG" >/dev/null || break
    sleep 0.5
  done
  echo $n
}

# Seconds left on the caffeinate that runs longest, "forever" if one has no
# limit, or nothing if caffeine is off.
longest_left() {
  local p args t et best=
  for p in $(pgrep -f "$SIG"); do
    args=$(ps -o args= -p "$p") || continue
    if [[ $args =~ -t\ ([0-9]+) ]]; then
      t=${BASH_REMATCH[1]}
      et=$(etime_seconds "$(ps -o etime= -p "$p")")
      ((t - et > ${best:-0})) && best=$((t - et))
    else
      echo forever
      return
    fi
  done
  echo "$best"
}

status() {
  local pids p args et run t left
  pids=$(pgrep -f "$SIG")
  if [ -z "$pids" ]; then
    echo "Caffeine is off."
    return 1
  fi
  for p in $pids; do
    args=$(ps -o args= -p "$p") || continue
    et=$(etime_seconds "$(ps -o etime= -p "$p")")
    if [[ $args =~ -t\ ([0-9]+) ]]; then
      t=${BASH_REMATCH[1]}
      left=$((t - et)); ((left < 0)) && left=0
      echo "Caffeine is on until $(date -r $(($(date +%s) + left)) +%H:%M), $(human "$left") left (pid $p: $args)."
    else
      echo "Caffeine is on with no time limit, running for $(human "$et") (pid $p: $args)."
    fi
  done
  echo "Caffeine panes open: $(caffeine_panes | grep -c .)."
  return 0
}

on() {
  local cmd=(caffeinate -dims) secs target=()
  if [ $# -gt 0 ]; then
    secs=$(to_seconds "$1") || {
      echo "Can't read the duration '$1'. Use 45s, 90m, 2h, 1h30m or a number of minutes." >&2
      exit 2
    }
    cmd+=(-t "$secs")
  fi
  # Never close a pane here: the longest caffeinate wins, so one that is
  # already long enough is left as it is, and a shorter one runs out by itself.
  local left
  left=$(longest_left)
  if [ "$left" = forever ] || { [ -n "$left" ] && [ -n "${secs:-}" ] && ((left >= secs)); }; then
    echo "Already on for at least that long, so nothing was changed. To shorten it, turn it off first."
    status
    return
  fi
  [ -n "$left" ] && echo "Already on for a shorter time: that pane stays open and closes itself when its limit runs out."
  if [ -z "${REX_BLOCK:-}" ]; then
    local s
    s=$(rex ls --json | jq -r '.sessions[0].session_id // empty')
    [ -n "$s" ] || { echo "No Rex session found: open Rex first." >&2; exit 1; }
    target=(-s "$s")
  fi
  # ${a[@]+...}: bash 3.2 under set -u treats an empty array as unbound.
  rex window new "$TAB" ${target[@]+"${target[@]}"} --focus=false --json -- "${cmd[@]}" >/dev/null || {
    echo "rex could not open the Caffeine tab." >&2
    exit 1
  }
  sleep 1
  status || exit 1
}

off() {
  local closed left
  closed=$(close_panes) || exit 1
  if ((closed == 0)); then echo "No caffeinate pane was open."; else echo "Closed $closed caffeinate pane(s); other panes were left alone."; fi
  left=$(pgrep -f "$SIG")
  if [ -n "$left" ]; then
    for p in $left; do
      echo "Still running outside a caffeinate pane: pid $p: $(ps -o args= -p "$p")"
    done
    exit 1
  fi
  echo "Caffeine is off."
}

case ${1:-} in
  on) shift; on "$@" ;;
  off) off ;;
  status) status; exit 0 ;;
  *) echo "Usage: bash caffeine.sh on [DURATION] | off | status" >&2; exit 2 ;;
esac
