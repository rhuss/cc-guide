#!/usr/bin/env bash
# Preview smoke test for the MkDocs adapter (FR-030): the watcher serves the site,
# rebuilds on a change, keeps the last good site when a build breaks, and recovers.
#   usage: bash tests/adapters/test_preview_mkdocs.sh
# Env: CC_GUIDE_NODE_MODULES=<dir> reuses a prepared node_modules (see scaffold.sh);
#      KEEP=1 keeps the temporary guide project.
set -uo pipefail

REPO=$(cd "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/cc-guide-preview.XXXXXX")
guide=$tmp/guide
log=$tmp/watch.log
fail=0
pid=""

pass() { echo "PASS mkdocs preview: $1"; }
failed() { echo "FAIL mkdocs preview: $1"; fail=1; }
finish() {
  if [[ -n "$pid" ]]; then kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; fi
  if [[ $fail -ne 0 ]]; then echo "--- watcher log"; tail -40 "$log"; fi
  if [[ $fail -ne 0 || "${KEEP:-0}" == 1 ]]; then echo "guide project kept in $guide"; else rm -rf "$tmp"; fi
  exit $fail
}
trap finish INT TERM

wait_for() { # wait_for <seconds> <command...>: poll until the command succeeds
  local deadline=$(( $(date +%s) + $1 )); shift
  until "$@" >/dev/null 2>&1; do
    [[ $(date +%s) -ge $deadline ]] && return 1
    sleep 1
  done
}
served_has() { curl -fsS "http://127.0.0.1:$port/user/start.html" | grep -q "$1"; }
log_count() { grep -c "$1" "$log" 2>/dev/null || true; }
count_at_least() { [[ $(log_count "$1") -ge $2 ]]; }

if ! bash "$REPO/tests/adapters/scaffold.sh" mkdocs "$guide" > "$tmp/scaffold.log" 2>&1; then
  failed "scaffold"; tail -20 "$tmp/scaffold.log"; finish
fi
port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1]); s.close()')

node "$guide/tools/guide/preview-watch.mjs" --root "$guide" --no-open --port "$port" > "$log" 2>&1 &
pid=$!

if wait_for 120 curl -fsS "http://127.0.0.1:$port/index.html"; then
  pass "serves the site on port $port"
else
  failed "site not served within 120 s"; finish
fi
if curl -fsS -H 'Accept: text/html' "http://127.0.0.1:$port/index.html" | grep -q 'browser-sync'; then
  pass "browser-sync client injected (pages served as text/html)"
else
  failed "browser-sync client missing from the served page"
fi

page=$guide/docs/user/start.md
cp "$page" "$tmp/start.md"
printf '\nPreview marker one.\n' >> "$page"
if wait_for 60 served_has 'Preview marker one'; then pass "rebuilds after a change"; else failed "change not served within 60 s"; fi

ok_before=$(log_count 'build ok')
printf '\nVersion {{= attr("does-not-exist") }}.\n' >> "$page"
if wait_for 60 count_at_least 'build FAILED' 1; then
  pass "a broken page fails the build"
  if served_has 'Preview marker one'; then pass "last good site still served"; else failed "last good site not served after a failed build"; fi
  [[ $(log_count 'build ok') -eq $ok_before ]] && pass "failed build did not swap the site" || failed "a failed build was swapped in"
else
  failed "broken page did not fail the build"
fi

cp "$tmp/start.md" "$page"
printf '\nPreview marker two.\n' >> "$page"
if wait_for 60 served_has 'Preview marker two'; then pass "recovers after the fix"; else failed "fix not served within 60 s"; fi

# A project theme that appears while the preview runs (specs/010-theme-packs) is picked up.
served_theme() { curl -fsS "http://127.0.0.1:$port/index.html" | grep -q 'assets/theme/guide-theme.css'; }
served_accent() { curl -fsS "http://127.0.0.1:$port/assets/theme/guide-theme.css" | grep -q "$1"; }
cp -R "$REPO/tests/fixtures/themes/plain/shared" "$tmp/theme"
cp "$REPO/tests/fixtures/themes/plain/mkdocs/theme.yaml" "$tmp/theme/theme.yaml"
mv "$tmp/theme" "$guide/theme"
if wait_for 60 served_theme; then pass "a new theme/ is applied"; else failed "new theme/ not served within 60 s"; fi
sed -i.bak -e 's/#b4325a/#0a7d5c/' "$guide/theme/theme.yaml" && rm -f "$guide/theme/theme.yaml.bak"
if wait_for 60 served_accent '#0a7d5c'; then pass "a changed theme is applied"; else failed "changed theme not served within 60 s"; fi
# The same after theme/ was away for a while (another branch, another pack).
mv "$guide/theme" "$tmp/theme"
unthemed() { curl -fsS "http://127.0.0.1:$port/index.html" > "$tmp/index.html" && ! grep -q 'assets/theme/guide-theme.css' "$tmp/index.html"; }
if wait_for 60 unthemed; then pass "a removed theme is gone"; else failed "removed theme still served after 60 s"; fi
sleep 2     # let the watcher forget the directory
mv "$tmp/theme" "$guide/theme"
if wait_for 60 served_theme; then pass "a theme that comes back is applied"; else failed "theme that came back not served within 60 s"; fi
sleep 2
sed -i.bak -e 's/#0a7d5c/#7a2f8f/' "$guide/theme/theme.yaml" && rm -f "$guide/theme/theme.yaml.bak"
if wait_for 60 served_accent '#7a2f8f'; then pass "and its changes are followed"; else failed "change of the returned theme not served within 60 s"; fi

finish
