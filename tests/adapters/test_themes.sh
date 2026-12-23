#!/usr/bin/env bash
# Project themes and theme packs in real builds (specs/010-theme-packs, quickstart.md):
#   own         a hand-written theme in every format: colors, fonts, logo, PDF, no
#               third-party font request, repeatable builds (US1; SC-001, SC-003, SC-007)
#   regression  guides without a theme build exactly as before the feature (US2, SC-002)
#   usage: bash tests/adapters/test_themes.sh [part...]        (default: all parts)
# Env: CC_GUIDE_NODE_MODULES=<dir> reuses a prepared node_modules (see scaffold.sh);
#      BASELINE_REF=<commit> the plugin before the feature (default a18526c; needs a full clone);
#      KEEP=1 keeps the temporary guide projects for inspection.
set -uo pipefail

REPO=$(cd "$(dirname "$0")/../.." && pwd)
BASELINE_REF=${BASELINE_REF:-a18526c}
THEMES=$REPO/tests/fixtures/themes
PARTS=${*:-own regression}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/cc-guide-themes.XXXXXX")
log=$tmp/make.log
fail=0

pass() { echo "PASS themes: $1"; }
failed() { echo "FAIL themes: $1"; fail=1; }
finish() {
  if [[ $fail -ne 0 || "${KEEP:-0}" == 1 ]]; then
    echo "guide projects kept in $tmp"
  else
    rm -rf "$tmp"
  fi
  exit $fail
}
wants() { [[ " $PARTS " == *" $1 "* ]]; }

# scaffold <format> <dir> [<plugin checkout>]: the fixture guide, committed.
scaffold() {
  bash "${3:-$REPO}/tests/adapters/scaffold.sh" "$1" "$2" >"$tmp/scaffold.log" 2>&1 \
    || { failed "scaffold $1"; tail -20 "$tmp/scaffold.log"; return 1; }
}
add_plain_theme() { cp -R "$THEMES/plain/shared" "$2/theme" && cp "$THEMES/plain/$1/theme.yaml" "$2/theme/theme.yaml"; }

# set_block <guide dir> <key> <yaml lines or "">: replace a top-level block of guide.yaml.
set_block() {
  uv run --quiet --no-project --with pyyaml python - "$1/guide.yaml" "$2" "$3" <<'EOF'
import sys
import yaml
path, key, block = sys.argv[1:]
out, skip = [], False
for line in open(path).read().splitlines():
    if line.startswith(f"{key}:"):
        skip = True
    elif not (skip and (line.startswith(" ") or not line.strip())):
        skip = False
        out.append(line)
text = "\n".join(out).rstrip("\n") + "\n" + (block.rstrip("\n") + "\n" if block else "")
yaml.safe_load(text)
open(path, "w").write(text)
EOF
}

# built_pages <format> <site dir>: the pages to probe (a link and a heading, then code).
built_pages() {
  case $1 in
    antora) echo "$2/guide/index.html $2/guide/admin/install.html" ;;
    *) echo "$2/index.html $2/admin/install.html" ;;
  esac
}
# shellcheck disable=SC2046
probe() { node "$REPO/tests/adapters/measure_theme.mjs" "$2" "$1" $(built_pages "$1" "$2/build/site"); }

# expect <name> <json> <python expression over d>: the expression must be true.
expect() {
  if [[ $(uv run --quiet --no-project python -c 'import json,sys; d=json.loads(sys.argv[1]); print(bool(eval(sys.argv[2])))' "$2" "$3") == True ]]; then
    pass "$1"
  else
    failed "$1: $2"
  fi
}
pdfpy() { uv run --quiet --no-project --with pypdfium2 --with pillow python "$REPO/tests/adapters/pdfsame.py" "$@"; }
the_pdf() { find "$1/dist" -maxdepth 1 -name '*.pdf' ! -name '*INTERNAL*' | head -1; }

# same_site <name> <dir a> <dir b>
same_site() {
  if diff -r "$2" "$3" >"$tmp/site.diff" 2>&1; then pass "$1"; else failed "$1"; head -20 "$tmp/site.diff"; fi
}
same_pdf() {
  local out
  if out=$(pdfpy "$2" "$3" 2>&1); then pass "$1 ($out)"; else failed "$1: $out"; fi
}
# color_share_over <name> <pdf> <page> <color> <minimum share>
color_share_over() {
  local share
  share=$(pdfpy --color "$2" "$3" "$4")
  if python3 -c 'import sys; sys.exit(not float(sys.argv[1]) >= float(sys.argv[2]))' "$share" "$5"; then
    pass "$1 ($share of page $3 is $4)"
  else
    failed "$1: only $share of page $3 is $4"
  fi
}
# pdf_fonts_of <pdf>: number of Type3 programs (Chromium embeds the vendored variable fonts
# as unnamed Type3 fonts), then the names of all other fonts.
pdf_fonts_of() {
  uv run --quiet --no-project --with pypdf python - "$1" <<'PY'
import hashlib
import sys
from pypdf import PdfReader
type3, others = set(), set()
for page in PdfReader(sys.argv[1]).pages:
    for ref in ((page.get("/Resources") or {}).get("/Font") or {}).values():
        font = ref.get_object()
        if font.get("/Subtype") == "/Type3":
            procs = font["/CharProcs"]
            type3.add(hashlib.sha256(b"".join(procs[k].get_object().get_data() for k in sorted(procs))).hexdigest())
        else:
            others.add(str(font.get("/BaseFont", "-")))
print(len(type3), *sorted(others))
PY
}

# --- own: a hand-written theme (US1) ---------------------------------------------------------
own_theme() {
  local fmt=$1 dir=$tmp/own-$1 epoch got fonts share
  epoch=$(date +%s)
  scaffold "$fmt" "$dir" || return
  add_plain_theme "$fmt" "$dir"
  [[ $fmt == antora ]] && set_block "$dir" branding "branding:
  wordmark: Example Guide
  footer: none"
  if ! SOURCE_DATE_EPOCH=$epoch make -C "$dir" pdf >"$log" 2>&1; then
    failed "$fmt: make pdf with the plain theme"; tail -30 "$log"; return
  fi
  pass "$fmt: make pdf (build, checks, PDF) with the plain theme"
  if ! got=$(probe "$fmt" "$dir"); then failed "$fmt: probe"; return; fi
  if [[ $fmt != gfm ]]; then
    expect "$fmt: header colors and rule" "$got" 'd["headerBackground"] == "rgb(31, 42, 68)" and d["headerColor"] == "rgb(244, 246, 251)" and d["headerShadow"] == "rgb(217, 164, 65) 0px -4px 0px 0px inset"'
  fi
  expect "$fmt: no #e00 in the header, no Red Hat font (SC-001)" "$got" 'not d["redHeader"] and not d["redHatFont"]'
  expect "$fmt: link, text, and page colors" "$got" 'd["linkColor"] == "rgb(180, 50, 90)" and d["textColor"] == "rgb(27, 31, 39)" and d["pageBackground"] == "rgb(253, 252, 248)"'
  expect "$fmt: headings, body text, and code in the vendored fonts" "$got" 'd["headingFont"].startswith("\"Space Grotesk\"") and d["bodyFont"].startswith("Karla") and d["codeFont"].startswith("\"Space Grotesk\"") and d["loaded"] == ["Karla", "Space Grotesk"]'
  expect "$fmt: no remote request (SC-007)" "$got" 'd["remoteRequests"] == 0'
  if [[ $fmt == antora ]]; then
    if grep -q 'rendered from the font Space Grotesk' "$dir/build/site/_/img/logo-guide.svg" && grep -q 'fill="#f4f6fb"' "$dir/build/site/_/img/logo-guide.svg"; then
      pass "antora: wordmark in the heading font and header text color (FR-009)"
    else
      failed "antora: wordmark"; head -c 400 "$dir/build/site/_/img/logo-guide.svg"
    fi
  fi
  # The PDF: title band, rule, no color of the old band, only the theme's fonts for text.
  color_share_over "$fmt: PDF title band in the theme's color" "$(the_pdf "$dir")" 1 '#1f2a44' 0.05
  color_share_over "$fmt: PDF rule under the band" "$(the_pdf "$dir")" 1 '#d9a441' 0.001
  share=$(pdfpy --color "$(the_pdf "$dir")" 1 '#151515')
  [[ $share < 0.01 ]] && pass "$fmt: no #151515 band in the PDF" || failed "$fmt: $share of the title page is #151515"
  fonts=$(pdf_fonts_of "$(the_pdf "$dir")")
  # Helvetica: the page-number footer and the admonition labels; Times: the page counter of
  # the print-site plugin (MkDocs).
  if [[ ${fonts%% *} -ge 2 ]] && ! tr ' ' '\n' <<<"$fonts" | tail -n +2 | grep -Evq 'Helvetica|Times'; then
    pass "$fmt: PDF text in the theme's fonts ($fonts)"
  else
    failed "$fmt: PDF fonts: $fonts"
  fi
  if [[ $fmt == antora || $fmt == gfm ]] && grep -q Times <<<"$fonts"; then failed "$fmt: serif text left in the PDF: $fonts"; fi

  # SC-003: the same inputs give the same site and PDF.
  mkdir -p "$tmp/first-$fmt"
  mv "$dir/build/site" "$dir/build/site-internal" "$(the_pdf "$dir")" "$tmp/first-$fmt/"
  if (make -C "$dir" clean && SOURCE_DATE_EPOCH=$epoch make -C "$dir" pdf) >"$log" 2>&1; then
    same_site "$fmt: second build of the themed site is identical (SC-003)" "$tmp/first-$fmt/site" "$dir/build/site"
    same_site "$fmt: second build of the internal view is identical" "$tmp/first-$fmt/site-internal" "$dir/build/site-internal"
    same_pdf "$fmt: second themed PDF is identical (SC-003)" "$tmp/first-$fmt"/*.pdf "$(the_pdf "$dir")"
  else
    failed "$fmt: second build"; tail -20 "$log"
  fi

  # US1 scenario 5: a changed accent appears after a rebuild, with no other step.
  sed -i.bak -e 's/#b4325a/#0a7d5c/g' "$dir/theme/theme.yaml" && rm -f "$dir/theme/theme.yaml.bak"
  if make -C "$dir" pdf >"$log" 2>&1 && got=$(probe "$fmt" "$dir"); then
    expect "$fmt: a changed accent shows after a rebuild" "$got" 'd["linkColor"] == "rgb(10, 125, 92)"'
    color_share_over "$fmt: the PDF follows the new accent" "$(the_pdf "$dir")" 2 '#0a7d5c' 0.0001
  else
    failed "$fmt: rebuild with another accent"; tail -20 "$log"
  fi

  # A build stops at an invalid theme and names the file.
  echo 'x' > "$dir/theme/helper.js"
  if make -C "$dir" site >"$log" 2>&1; then
    failed "$fmt: make site passed with theme/helper.js"
  elif grep -q 'theme/helper.js: file type not allowed in a theme' "$log"; then
    pass "$fmt: make site refuses a script in theme/"
  else
    failed "$fmt: make site failed, but not for theme/helper.js"; tail -10 "$log"
  fi
}

if wants own; then
  for fmt in antora mkdocs gfm; do own_theme "$fmt"; done
fi

# --- regression: guides without a theme do not change (US2, FR-013, SC-002) -----------------
baseline_plugin() {
  [[ -d "$tmp/baseline/guide" ]] && return 0
  if ! git -C "$REPO" cat-file -e "$BASELINE_REF^{commit}" 2>/dev/null; then
    failed "BASELINE_REF $BASELINE_REF is not a commit in $REPO (shallow clone? fetch the full history or set BASELINE_REF)"
    return 1
  fi
  mkdir -p "$tmp/baseline"
  git -C "$REPO" archive "$BASELINE_REF" guide tests | tar -x -C "$tmp/baseline"
}

# unchanged <name> <format> <branding block or "">: build with the plugin at BASELINE_REF,
# refresh the toolkit from this branch, build again, and compare.
unchanged() {
  local name=$1 fmt=$2 dir=$tmp/$1 epoch view
  epoch=$(date +%s)
  scaffold "$fmt" "$dir" "$tmp/baseline" || return
  [[ -n $3 ]] && set_block "$dir" branding "$3"
  if ! SOURCE_DATE_EPOCH=$epoch make -C "$dir" pdf >"$log" 2>&1; then
    failed "$name: make pdf with the $BASELINE_REF toolkit"; tail -30 "$log"; return
  fi
  mkdir -p "$tmp/before-$name"
  mv "$dir/build/site" "$dir/build/site-internal" "$tmp/before-$name/"
  if [[ -d "$dir/build/branding" ]]; then mv "$dir/build/branding" "$tmp/before-$name/"; fi
  mv "$(the_pdf "$dir")" "$tmp/before-$name/before.pdf"
  bash "$REPO/guide/scripts/scaffold-project.sh" --format "$fmt" --toolkit-only "$dir" >/dev/null
  if ! (make -C "$dir" clean && SOURCE_DATE_EPOCH=$epoch make -C "$dir" pdf) >"$log" 2>&1; then
    failed "$name: make pdf after the toolkit refresh"; tail -30 "$log"; return
  fi
  for view in site site-internal branding; do
    [[ -d "$tmp/before-$name/$view" ]] || continue
    same_site "$name: build/$view identical before and after the feature (SC-002)" "$tmp/before-$name/$view" "$dir/build/$view"
  done
  same_pdf "$name: PDF identical before and after the feature (SC-002)" "$tmp/before-$name/before.pdf" "$(the_pdf "$dir")"
  [[ -e "$dir/build/theme" ]] && failed "$name: build/theme exists without a theme"
}

KITS="branding:
  logo_text: Agent Starter Kits
  footer:
    text: Agent Starter Kits on GitHub
    url: https://github.com/red-hat-data-services/agentic-starter-kits"
NEUTRAL="branding:
  wordmark: Example Guide
  theme: neutral
  footer: none"
if wants regression && baseline_plugin; then
  unchanged antora-plain antora ""
  unchanged antora-branded antora "$KITS"
  unchanged antora-color antora "$KITS
  theme: stock
  color: \"#3e8635\""
  unchanged antora-neutral antora "$NEUTRAL"
  unchanged mkdocs-plain mkdocs ""
  unchanged gfm-plain gfm ""
fi

finish
