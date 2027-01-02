#!/bin/bash
# Screenshot a scroll page at computer and phone size, and fail on page errors.
#
#   page_shots.sh SITE_DIR OUT_DIR [STOPS]
#   page_shots.sh --self-test       the verdicts on planted results; no browser, runs anywhere
#   page_shots.sh --browser-test    a good and a bad page through the real browser
#
# Serves SITE_DIR on a free local port, opens index.html at 1280x760 and 390x780 at
# the same time, waits for the page to remove its #state element, takes STOPS shots at
# even scroll positions (default 8) and one after a sideways drag, and writes them as
# OUT_DIR/desk.png and OUT_DIR/phone.png. Exits 1 on a script error, a failed request
# or sideways overflow. Run it outside the Bash sandbox: it starts a browser.
set -u

die() { echo "$*" >&2; exit 2; }

# Under Git Bash the browser is a Windows program: it knows C:/x, and would take /c/x for C:\c\x.
native() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s\n' "$1"; fi; }

shots() {
  local site out stops tmp port srv rc=0 a b
  site=$(cd "$1" 2>/dev/null && pwd) || die "no such folder: $1"
  [ -f "$site/index.html" ] || die "no index.html in $site"
  mkdir -p "$2" && out=$(cd "$2" && native "$(pwd)") || die "cannot write to $2"
  stops=$3
  [[ "$stops" =~ ^[0-9]+$ ]] && [ "$stops" -ge 2 ] || die "STOPS must be a number, 2 or more"
  command -v playwright-cli >/dev/null || die "playwright-cli is not installed"
  tmp=$(mktemp -d "${TMPDIR:-/tmp}/shots.XXXXXX") || die "no temporary folder"
  port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])') || die "no free port"
  python3 -m http.server "$port" --bind 127.0.0.1 -d "$site" >/dev/null 2>&1 &
  srv=$!
  disown "$srv" # so that stopping it prints no "Terminated" line
  # shellcheck disable=SC2064
  trap "kill $srv 2>/dev/null; rm -rf '$tmp'" EXIT
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    curl -s -o /dev/null "http://127.0.0.1:$port/" && break
    sleep 0.3
  done
  rm -f "$out/desk.png" "$out/phone.png"
  one desk 1280 760 2 & a=$!
  one phone 390 780 5 & b=$!
  wait "$a" || rc=1
  wait "$b" || rc=1
  return $rc
}

# one NAME WIDTH HEIGHT COLUMNS: uses site, out, stops, tmp and port from shots()
one() {
  local name=$1 s="shots-$$-$1" dir="$tmp/$1"
  mkdir -p "$dir" && cd "$dir" || return 1
  cat > run.js <<JS
async page => {
  const errs = [], shots = [];
  page.on('pageerror', e => errs.push(e.message));
  page.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  page.on('response', r => { if (r.status() >= 400) errs.push(r.status() + ' ' + r.url()); });
  page.on('requestfailed', r => errs.push('failed ' + r.url()));
  const snap = async () => shots.push((await page.screenshot({ type: 'jpeg', quality: 80 })).toString('base64'));
  await page.setViewportSize({ width: $2, height: $3 });
  await page.goto('http://127.0.0.1:$port/');
  await page.waitForFunction(() => !document.getElementById('state'), null, { timeout: 25000 })
    .catch(() => errs.push('#state was still there after 25 s: the page did not finish loading'));
  for (let i = 0; i < $stops; i++) {
    await page.evaluate(f => scrollTo(0, f * (document.documentElement.scrollHeight - innerHeight)), i / ($stops - 1));
    await page.waitForTimeout(1200);
    await snap();
  }
  await page.mouse.move($2 * 0.7, $3 * 0.4); await page.mouse.down();
  await page.mouse.move($2 * 0.7 - 110, $3 * 0.4, { steps: 4 }); await page.mouse.up();
  await page.waitForTimeout(400); await snap();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  const found = errs.slice();
  await page.goto('about:blank');
  await page.setViewportSize({ width: 1500, height: 900 });
  await page.setContent('<body style="margin:0;display:grid;gap:6px;grid-template-columns:repeat($4,1fr)">' +
    shots.map(b => '<img style="width:100%" src="data:image/jpeg;base64,' + b + '">').join(''));
  await page.waitForTimeout(300);
  await page.screenshot({ path: '$out/$name.png', fullPage: true });
  return JSON.stringify({ errs: found, overflow });
}
JS
  playwright-cli "-s=$s" open about:blank >open.log 2>&1
  playwright-cli "-s=$s" --raw run-code --filename=run.js >result.log 2>&1
  playwright-cli "-s=$s" close >/dev/null 2>&1
  playwright-cli "-s=$s" delete-data >/dev/null 2>&1
  judge "$name" "$out/$name.png"
}

# judge NAME PNG: reads result.log and open.log in the current folder, prints the verdict, exits 1 on a fault
judge() {
  python3 - "$1" "$2" <<'PY'
import json, os, sys
name, png = sys.argv[1:]
text = open("result.log").read().strip()
try:
    got = json.loads(json.loads(text.splitlines()[-1]))
except (ValueError, IndexError, TypeError):
    print(f"{name}: the browser gave no result (is the Bash sandbox off?)\n{(text or open('open.log').read())[-800:]}")
    sys.exit(1)
bad = [f"error: {e[:300]}" for e in dict.fromkeys(got["errs"])]
if got["overflow"] > 0:
    bad.append(f"the page is {got['overflow']} px too wide")
if not os.path.exists(png):
    bad.append("no picture was written")
print(f"{name}: " + ("ok" if not bad else "; ".join(bad)) + f" ({png})")
sys.exit(1 if bad else 0)
PY
}

browser_test() {
  local t good bad
  t=$(mktemp -d "${TMPDIR:-/tmp}/shots.XXXXXX") || die "no temporary folder"
  mkdir "$t/good" "$t/bad"
  echo '<!DOCTYPE html><link rel="icon" href="data:,"><body style="margin:0"><p id="state">Loading</p><div style="height:3000px">ok</div><script>setTimeout(()=>state.remove(),200)</script>' > "$t/good/index.html"
  echo '<!DOCTYPE html><link rel="icon" href="data:,"><body style="margin:0"><div style="height:3000px;width:3000px">wide</div><script>fetch("missing.json");throw new Error("planted")</script>' > "$t/bad/index.html"
  bash "$0" "$t/good" "$t/good-out" 2 > "$t/good.log" 2>&1; good=$?
  bash "$0" "$t/bad" "$t/bad-out" 2 > "$t/bad.log" 2>&1; bad=$?
  if [ $good -eq 0 ] && [ -s "$t/good-out/desk.png" ] && [ -s "$t/good-out/phone.png" ] && [ $bad -eq 1 ] &&
    [ "$(grep -c 'planted.*too wide' "$t/bad.log")" = 2 ] && [ "$(grep -c '404 .*missing.json' "$t/bad.log")" = 2 ]; then
    echo "browser test passed"; rm -rf "$t"; return 0
  fi
  echo "browser test FAILED (good page exit $good, bad page exit $bad)"; cat "$t/good.log" "$t/bad.log"; rm -rf "$t"; return 1
}

self_test() {
  local t fails=0
  t=$(mktemp -d "${TMPDIR:-/tmp}/shots.XXXXXX") || die "no temporary folder"
  check() { # NAME, RESULT, PNG, expected exit, expected text
    local got rc
    printf '%s\n' "$2" > "$t/result.log"
    got=$(cd "$t" && judge page "$3"); rc=$?
    if [ $rc -ne "$4" ] || ! grep -qF -- "$5" <<<"$got"; then
      echo "FAIL $1: exit $rc, wanted $4 and '$5', got: $got"; fails=$((fails + 1))
    fi
  }
  echo "browser said no" > "$t/open.log"; echo x > "$t/a.png"
  check clean '"{\"errs\":[],\"overflow\":0}"' "$t/a.png" 0 "page: ok"
  check script-error '"{\"errs\":[\"planted\"],\"overflow\":0}"' "$t/a.png" 1 "error: planted"
  check too-wide '"{\"errs\":[],\"overflow\":12}"' "$t/a.png" 1 "12 px too wide"
  check no-picture '"{\"errs\":[],\"overflow\":0}"' "$t/none.png" 1 "no picture was written"
  check no-browser "" "$t/a.png" 1 "browser said no"
  check garbage "Error: not open" "$t/a.png" 1 "the browser gave no result"
  rm -rf "$t"
  if [ $fails -gt 0 ]; then echo "self-test: $fails of 6 cases failed" >&2; return 1; fi
  echo "self-test passed"
}

case "${1:-}" in
  --browser-test) browser_test ;;
  --self-test) self_test ;;
  ''|-*) sed -n '2,13p' "$0"; exit 2 ;;
  *) [ $# -ge 2 ] && [ $# -le 3 ] || die "usage: page_shots.sh SITE_DIR OUT_DIR [STOPS]"; shots "$1" "$2" "${3:-8}" ;;
esac
