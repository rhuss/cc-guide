#!/usr/bin/env bash
# Project themes and theme packs in real builds (specs/010-theme-packs, quickstart.md):
#   own         a hand-written theme in every format: colors, fonts, logo, PDF, no
#               third-party font request, repeatable builds (US1; SC-001, SC-003, SC-007)
#   regression  guides without a theme build exactly as before the feature (US2, SC-002)
#   catalog     the built-in packs equal the looks they stand for (FR-014), and packs from a
#               test catalog are adopted, switched, and updated (US3, US4)
#   drafting    a pack without a variant is drafted, previewed, and written only on `apply` (US5)
#   packs       the pack check builds every native and mapped backend of the fixture packs and
#               the built-in packs (US6, SC-005)
#   usage: bash tests/adapters/test_themes.sh [part...]        (default: all parts)
# Env: CC_GUIDE_NODE_MODULES=<dir> reuses a prepared node_modules (see scaffold.sh);
#      BASELINE_REF=<commit> the plugin before the feature (default a18526c; needs a full clone);
#      KEEP=1 keeps the temporary guide projects for inspection.
set -uo pipefail

REPO=$(cd "$(dirname "$0")/../.." && pwd)
BASELINE_REF=${BASELINE_REF:-a18526c}
THEMES=$REPO/tests/fixtures/themes
PARTS=${*:-own regression catalog drafting packs}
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
checksum() { (cd "$1" && find . -type f ! -path './node_modules/*' ! -path '*/.git/*' | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256); }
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
# print_cases <guide dir>: print a built gfm guide again with other PDF values (FR-006). The
# fonts of a PDF have no names, so a font counts as used when the pages change without it.
print_cases() {
  local dir=$1 info=$1/build/theme/theme.json pdf role out
  pdf=$(the_pdf "$dir")
  cp "$info" "$tmp/theme.json"; cp "$pdf" "$tmp/themed.pdf"
  # reprint <python statements over d>: change theme.json and print.
  reprint() {
    python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); exec(sys.argv[3]); json.dump(d, open(sys.argv[2], "w"))' "$tmp/theme.json" "$info" "$1"
    rm -f "$pdf"
    make -C "$dir" print-pdf >"$log" 2>&1
  }
  for role in heading body code; do
    if ! reprint "d['fonts']['$role'] = None"; then
      failed "gfm: print without the $role font"; tail -10 "$log"
    else
      out=$(pdfpy "$tmp/themed.pdf" "$pdf" 2>&1)
      case $out in
        *"differs in"*|*"pages against"*) pass "gfm: the PDF uses the theme's $role font, and prints without one" ;;
        *) failed "gfm: the PDF does not use the theme's $role font ($out)" ;;
      esac
    fi
  done
  if reprint "d.update(band={'background': '#1f2a44', 'text': None, 'rule': None}, accent=None, fonts={})"; then
    color_share_over "gfm: a band background alone gives a title band" "$pdf" 1 '#1f2a44' 0.05
    out=$(pdfpy --color "$pdf" 1 '#d9a441')
    [[ $out == 0.0000 ]] && pass "gfm: no rule without band_rule" || failed "gfm: rule color on $out of the title page"
  else
    failed "gfm: print with a band background only"; tail -10 "$log"
  fi
  # FR-006: without a text color, the title is white on a dark band and black on a light one.
  for case in '#1f2a44:#ffffff' '#f4e9d8:#000000'; do
    out="no PDF"
    reprint "d.update(band={'background': '${case%%:*}', 'text': None, 'rule': None}, accent=None, fonts={})" \
      && out=$(pdfpy --band-text "$pdf" "${case%%:*}")
    [[ $out == "${case#*:}" ]] && pass "gfm: a title on ${case%%:*} without band_text is $out" || failed "gfm: title on ${case%%:*} is $out"
  done
  echo 'no font' > "$tmp/broken.woff2"
  if reprint "d['fonts']['body']['faces'][0]['file'] = '$tmp/broken.woff2'"; then
    failed "gfm: a font that does not load was printed"
  elif grep -q 'theme fonts failed to load: Karla' "$log" && [[ ! -e $pdf ]]; then
    pass "gfm: a font that does not load stops the print"
  else
    failed "gfm: print with a broken font"; tail -10 "$log"
  fi
  if reprint "d['accent'] = 'red'"; then
    failed "gfm: a bad value in theme.json was printed"
  else
    grep -q 'theme output not usable' "$log" && pass "gfm: a bad value in theme.json stops the print" || failed "gfm: bad theme.json: $(tail -3 "$log")"
  fi
  rm -f "$info"
  if make -C "$dir" print-pdf >"$log" 2>&1; then
    failed "gfm: printed without theme.json"
  else
    grep -q 'theme output missing; run make check' "$log" && pass "gfm: a missing theme.json stops the print" || failed "gfm: missing theme.json: $(tail -3 "$log")"
  fi
  cp "$tmp/theme.json" "$info"
}

# without_network <command...>: run it, with everything it starts, where the operating system
# refuses every connection. Fails with 125 when this system has no way to do that.
without_network() {
  if [[ -x /usr/bin/sandbox-exec ]]; then
    /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' "$@"
  elif unshare -rn true 2>/dev/null; then
    unshare -rn "$@"
  else
    return 125
  fi
}

# record_requests <log>: a proxy that refuses every request and writes the ones for another host
# to the log: CONNECT, or a full URL. A plain `GET /` asks this server itself, as tools do that
# look at every new local port; no program sends its proxy one. The URL goes to proxy.url.
record_requests() {
  rm -f "$tmp/proxy.url"
  python3 - "$1" >"$tmp/proxy.url" <<'PY' &
import http.server
import sys

class Refuse(http.server.BaseHTTPRequestHandler):
    def refuse(self):
        if self.command == "CONNECT" or "://" in self.path:
            with open(sys.argv[1], "a") as log:
                log.write(self.requestline + "\n")
        self.send_error(502)
    do_CONNECT = do_GET = do_HEAD = do_POST = refuse

    def log_message(self, *args):
        pass

server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Refuse)
print(f"http://127.0.0.1:{server.server_port}", flush=True)
server.serve_forever()
PY
  proxy_pid=$!
  for _ in 1 2 3 4 5 6 7 8 9 10; do [[ -s "$tmp/proxy.url" ]] && break; sleep 0.5; done
}

# offline_builds <format> <guide dir> <epoch>: SC-003, a build makes no network request for theme
# content. The caches of the tools are filled by the builds before, and uv is told not to look for
# newer packages. First with every connection refused by the system: the output must be the same.
# A request that fails unnoticed would pass that, so then again with a proxy that records.
offline_builds() {
  local fmt=$1 dir=$2 epoch=$3 log_file=$tmp/requests-$1
  without_network curl -s -m 5 -o /dev/null https://pypi.org
  case $? in
    0) failed "$fmt: the network is still there without_network" ;;
    125) echo "SKIP themes: $fmt: build without a network (needs sandbox-exec or unshare -rn)" ;;
    *)
      if make -C "$dir" clean >"$log" 2>&1 \
         && UV_OFFLINE=1 SOURCE_DATE_EPOCH=$epoch without_network make -C "$dir" site >"$log" 2>&1 \
         && UV_OFFLINE=1 SOURCE_DATE_EPOCH=$epoch without_network make -C "$dir" print-pdf >"$log" 2>&1; then
        same_site "$fmt: the same site with every connection refused (SC-003)" "$tmp/first-$fmt/site" "$dir/build/site"
        same_pdf "$fmt: the same PDF with every connection refused (SC-003)" "$tmp/first-$fmt"/*.pdf "$(the_pdf "$dir")"
      else
        failed "$fmt: build with every connection refused"; tail -20 "$log"
      fi ;;
  esac
  : >"$log_file"
  record_requests "$log_file"
  local proxy; proxy=$(cat "$tmp/proxy.url")
  curl -s -m 5 -o /dev/null --noproxy '' -x "$proxy" https://example.com
  curl -s -m 5 -o /dev/null --noproxy '' -x "$proxy" http://example.com/x
  if [[ $(cat "$log_file") != "CONNECT example.com:443 HTTP/1.1"$'\n'"GET http://example.com/x HTTP/1.1" ]]; then
    failed "$fmt: the recording proxy does not work ($(cat "$log_file"))"
  else
    : >"$log_file"
    if make -C "$dir" clean >"$log" 2>&1 \
       && env -u NO_PROXY -u no_proxy HTTP_PROXY="$proxy" HTTPS_PROXY="$proxy" ALL_PROXY="$proxy" http_proxy="$proxy" https_proxy="$proxy" \
            all_proxy="$proxy" NODE_USE_ENV_PROXY=1 UV_OFFLINE=1 make -C "$dir" site print-pdf >"$log" 2>&1 \
       && [[ ! -s $log_file ]]; then
      # Chromium, which prints the PDF, ignores these variables. For it, the comparison above
      # with every connection refused and the printer's own block of remote requests count.
      pass "$fmt: a proxy sees no request of the build tools for the site and the PDF (SC-003)"
    else
      failed "$fmt: requests during the build: $(sort -u "$log_file" | head -5)"; tail -5 "$log"
    fi
  fi
  kill "$proxy_pid" 2>/dev/null
}

own_theme() {
  local fmt=$1 dir=$tmp/own-$1 epoch got fonts others share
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
  awk -v s="$share" 'BEGIN { exit !(s < 0.01) }' && pass "$fmt: no #151515 band in the PDF" || failed "$fmt: $share of the title page is #151515"
  fonts=$(pdf_fonts_of "$(the_pdf "$dir")")
  # Helvetica: the page-number footer and the admonition labels; Times: the page counter of
  # the print-site plugin (MkDocs).
  others=$(tr ' ' '\n' <<<"${fonts#* }" | grep -Ev 'Helvetica|Times')
  if [[ ${fonts%% *} -ge 2 && -z $others ]]; then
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

  offline_builds "$fmt" "$dir" "$epoch"

  if [[ $fmt == gfm ]]; then print_cases "$dir"; fi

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

# colors_only <format>: a theme that is one file with one color, on the guide own_theme built. In
# MkDocs a dark one, whose other colors must be the ones the contrast warnings assume.
colors_only() {
  local fmt=$1 dir=$tmp/own-$1 scheme=light got
  [[ -d $dir ]] || return
  [[ $fmt == mkdocs ]] && scheme=dark
  rm -rf "$dir/theme" && mkdir "$dir/theme"
  printf 'schema: 1\nadapter: %s\ncontract: 1\nscheme: %s\ncolors: {accent: "#0a7d5c"}\n' "$fmt" "$scheme" >"$dir/theme/theme.yaml"
  if ! make -C "$dir" site >"$log" 2>&1 || ! got=$(probe "$fmt" "$dir"); then
    failed "$fmt: make site with a theme of one color"; tail -10 "$log"; return
  fi
  expect "$fmt: a theme of one color builds and shows" "$got" 'd["linkColor"] == "rgb(10, 125, 92)"'
  if [[ $fmt == mkdocs ]]; then
    expect "mkdocs: Material's dark scheme has the colors of default_dark" "$got" \
      'd["headerBackground"] == "rgb(64, 81, 181)" and d["pageBackground"] == "rgb(30, 33, 41)" and d["codeBackground"] == "rgb(39, 42, 53)" and d["textColor"] == "rgba(226, 228, 233, 0.82)"'
  fi
}

if wants own; then
  for fmt in antora mkdocs gfm; do own_theme "$fmt"; colors_only "$fmt"; done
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

# --- catalog: built-in packs, adoption, switching, updating (US3, US4) -----------------------
pack() { uv run --quiet "$REPO/guide/toolkit/themepack.py" "$@"; }
# adopt <guide dir> <pack> [stage options...]: stage and apply.
adopt() {
  local dir=$1 name=$2; shift 2
  rm -rf "$tmp/stage"
  pack stage --root "$dir" --pack "$name" --out "$tmp/stage" "$@" >"$tmp/stage.log" 2>&1 \
    && pack apply --stage "$tmp/stage" >>"$tmp/stage.log" 2>&1
}
# build_pdf <name> <guide dir>: make clean and make pdf with a fixed time.
build_pdf() {
  if ! (make -C "$2" clean && SOURCE_DATE_EPOCH=$EPOCH make -C "$2" pdf) >"$log" 2>&1; then
    failed "$1: make pdf"; tail -30 "$log"; return 1
  fi
}
# keep_build <guide dir> <dest>
keep_build() { rm -rf "$2"; mkdir -p "$2"; cp -R "$1/build/site" "$2/site"; cp "$(the_pdf "$1")" "$2/guide.pdf"; }
# same_look <name> <guide dir> <site a> <site b>: every page renders to the same image.
same_look() {
  local page n=0 out
  while read -r page; do
    n=$((n + 1))
    node "$REPO/tests/adapters/measure_theme.mjs" --shot "$2" "$3/$page" "$tmp/a.png" \
      && node "$REPO/tests/adapters/measure_theme.mjs" --shot "$2" "$4/$page" "$tmp/b.png" \
      && out=$(pdfpy --images "$tmp/a.png" "$tmp/b.png" 2>&1) || { failed "$1: $page: ${out:-no screenshot}"; return; }
  done < <(cd "$3" && find . -name '*.html' ! -path '*/_exports/*' | sort)
  if [[ $n -gt 0 ]]; then pass "$1 ($n pages)"; else failed "$1: no pages"; fi
}

if wants catalog; then
  EPOCH=$(date +%s)
  catalog=$tmp/catalog
  if pack index "$THEMES/packs" --out "$catalog" >"$log" 2>&1; then pass "index builds the test catalog"; else failed "index"; cat "$log"; fi
  export CC_GUIDE_THEME_CATALOG=$catalog

  # FR-014, Antora: base against `theme: stock`, neutral against `theme: neutral`.
  dir=$tmp/builtin-antora
  LOGO="branding:
  wordmark: Example Guide
  footer: none"
  if scaffold antora "$dir"; then
    for look in stock neutral; do
      name=$look; [[ $look == stock ]] && name=base
      set_block "$dir" theme ""; rm -rf "$dir/theme"
      set_block "$dir" branding "$LOGO
  theme: $look"
      build_pdf "antora $look" "$dir" && keep_build "$dir" "$tmp/look-$look"
      set_block "$dir" branding "$LOGO"
      if adopt "$dir" "$name" && build_pdf "antora adopted $name" "$dir"; then
        if [[ $name == base ]]; then
          same_site "antora: adopted base gives the same site as theme: stock (FR-014)" "$tmp/look-$look/site" "$dir/build/site"
        else
          same_look "antora: adopted neutral renders like theme: neutral (FR-014)" "$dir" "$tmp/look-$look/site" "$dir/build/site"
          same_site "antora: the same font files are served" "$tmp/look-$look/site/_/font" "$dir/build/site/_/theme/fonts"
        fi
        same_pdf "antora: adopted $name prints the same PDF as theme: $look" "$tmp/look-$look/guide.pdf" "$(the_pdf "$dir")"
      else
        failed "antora: adopt $name"; tail -5 "$tmp/stage.log"
      fi
    done
  fi

  # FR-014, MkDocs and gfm: base against no theme; neutral is mapped and builds.
  for fmt in mkdocs gfm; do
    dir=$tmp/builtin-$fmt
    scaffold "$fmt" "$dir" || continue
    build_pdf "$fmt without a theme" "$dir" && keep_build "$dir" "$tmp/look-$fmt"
    if adopt "$dir" base && build_pdf "$fmt adopted base" "$dir"; then
      same_site "$fmt: adopted base gives the same site as no theme (FR-014)" "$tmp/look-$fmt/site" "$dir/build/site"
      same_pdf "$fmt: adopted base prints the same PDF as no theme" "$tmp/look-$fmt/guide.pdf" "$(the_pdf "$dir")"
    else
      failed "$fmt: adopt base"; tail -5 "$tmp/stage.log"
    fi
    if adopt "$dir" neutral && build_pdf "$fmt adopted neutral" "$dir" && got=$(probe "$fmt" "$dir"); then
      expect "$fmt: adopted neutral uses the Red Hat fonts, links #0066cc, no remote request" "$got" 'd["linkColor"] == "rgb(0, 102, 204)" and d["bodyFont"].startswith("\"Red Hat Text\"") and "Red Hat Display" in d["loaded"] and d["remoteRequests"] == 0'
      grep -q 'variant: mapped' "$dir/guide.yaml" && pass "$fmt: the origin records neutral as mapped" || failed "$fmt: origin of neutral"
    else
      failed "$fmt: adopt neutral"; tail -5 "$tmp/stage.log"
    fi
  done

  # A gfm guide from before toolkit 0.10.0: the hook comes with the theme, or not at all.
  dir=$tmp/builtin-gfm
  python3 - "$dir/pandoc/render.sh" <<'PY'
import sys
text = open(sys.argv[1]).read()
open(sys.argv[1], "w").write(text[:text.index("# The project theme")] + 'echo "rendered $out"\n')
PY
  cp "$dir/pandoc/render.sh" "$tmp/render.sh"
  if adopt "$dir" base; then
    failed "gfm: a theme was written although the build ignores it"
  elif cmp -s "$dir/pandoc/render.sh" "$tmp/render.sh" && grep -q -- '--add-hook adds them' "$tmp/stage.log"; then
    pass "gfm: a guide without the hook gets neither the theme nor the hook without --add-hook"
  else
    failed "gfm: adopt without the hook"; tail -5 "$tmp/stage.log"
  fi
  if [[ $(pack diff --stage "$tmp/stage") == *"changed pandoc/render.sh"* ]] \
     && pack apply --stage "$tmp/stage" --add-hook >"$log" 2>&1 && adopt "$dir" neutral \
     && make -C "$dir" site >"$log" 2>&1 && got=$(probe gfm "$dir"); then
    expect "gfm: the hook is shown with the pack, added by apply, and applies the theme" "$got" 'd["linkColor"] == "rgb(0, 102, 204)"'
  else
    failed "gfm: apply --add-hook"; tail -5 "$log"
  fi

  # US3: a pack from the catalog, mapped for MkDocs. US4: switch, update, and refuse.
  dir=$tmp/builtin-mkdocs
  if adopt "$dir" both && build_pdf "mkdocs adopted both" "$dir" && got=$(probe mkdocs "$dir"); then
    expect "mkdocs: switched to a catalog pack without editing a file (SC-004)" "$got" 'd["headerBackground"] == "rgb(43, 29, 26)" and d["linkColor"] == "rgb(168, 58, 38)" and d["bodyFont"].startswith("Karla")'
    grep -q 'data-md-color-scheme="slate"' "$dir/build/site/index.html" && pass "mkdocs: the second scheme has a toggle" || failed "mkdocs: scheme toggle"
    if compgen -G "$dir/theme/fonts/RedHat*" >/dev/null; then failed "mkdocs: fonts of the old pack left behind"; else pass "mkdocs: the old pack's files are gone"; fi
  else
    failed "mkdocs: adopt both"; tail -5 "$tmp/stage.log"
  fi
  cp -R "$THEMES/packs" "$tmp/packs"
  sed -i.bak -e 's/^version: 1.2.0/version: 1.3.0/' "$tmp/packs/both/pack.yaml"
  sed -i.bak -e 's/#a83a26/#7a2f8f/' "$tmp/packs/both/intent.yaml"
  rm -f "$tmp/packs/both"/*.bak
  pack index "$tmp/packs" --out "$tmp/catalog2" >/dev/null
  export CC_GUIDE_THEME_CATALOG=$tmp/catalog2
  [[ $(pack status --root "$dir") == "update both 1.2.0 1.3.0" ]] && pass "status names the pack and both versions" || failed "status: $(pack status --root "$dir")"
  sed -i.bak -e 's/^  header_background: .*/  header_background: "#003344"/' "$dir/theme/theme.yaml" && rm -f "$dir/theme/theme.yaml.bak"
  if adopt "$dir" both; then
    failed "an update replaced a file the author changed without asking"
  elif grep -q 'theme.yaml: changed since it was adopted; choose --keep theme.yaml or --take theme.yaml' "$tmp/stage.log"; then
    pass "an update asks about the file the author changed (FR-030)"
  else
    failed "update without a decision"; cat "$tmp/stage.log"
  fi
  # The author keeps the file: the preview shows the merged theme, and the guide waits.
  before=$(checksum "$dir")
  if (cd "$dir" && uv run --quiet tools/guide/themepreview.py --root . --stage "$tmp/stage" --out "$tmp/merged" --keep theme.yaml) >"$log" 2>&1 \
     && awk -v s="$(pdfpy --color "$tmp/merged/start.png" 1 '#003344')" 'BEGIN { exit !(s > 0.01) }' \
     && [[ $(checksum "$dir") == "$before" ]]; then
    pass "the preview shows the header the author keeps, before anything is written"
  else
    failed "preview of a kept theme.yaml"; tail -5 "$log"
  fi
  if pack apply --stage "$tmp/stage" --take theme.yaml >"$log" 2>&1 && build_pdf "mkdocs updated both" "$dir" && got=$(probe mkdocs "$dir"); then
    expect "mkdocs: the taken update shows" "$got" 'd["linkColor"] == "rgb(122, 47, 143)" and d["headerBackground"] == "rgb(43, 29, 26)"'
  else
    failed "apply --take"; tail -5 "$log"
  fi
  # A pack whose archive no longer matches the index.
  printf 'x' >> "$tmp/packs/both/fonts/Karla-OFL.txt"
  pack index "$tmp/packs" --out "$tmp/catalog3" >/dev/null && cp "$tmp/catalog3/both-1.3.0.zip" "$tmp/catalog2/"
  before=$(git -C "$dir" status --porcelain; cat "$dir/guide.yaml")
  if adopt "$dir" both; then
    failed "a tampered pack was adopted"
  elif grep -q 'pack both does not match the catalog index' "$tmp/stage.log" && [[ $(git -C "$dir" status --porcelain; cat "$dir/guide.yaml") == "$before" ]]; then
    pass "a pack that does not match the index is refused, and the guide is unchanged (FR-026)"
  else
    failed "tampered pack"; cat "$tmp/stage.log"
  fi
  unset CC_GUIDE_THEME_CATALOG
fi

# --- drafting: gaps, preview, approval (US5, SC-006) --------------------------------------------
# preview_of <name> <root to compare> <guide dir> <pack>: stage and preview; the guide stays as it is.
preview_of() {
  local before images=$tmp/preview-$1
  before=$(checksum "$2")
  rm -rf "$tmp/draft-$1"
  if ! pack stage --root "$3" --pack "$4" --out "$tmp/draft-$1" >"$tmp/stage.log" 2>&1; then
    failed "$1: stage $4"; cat "$tmp/stage.log"; return 1
  fi
  if (cd "$3" && uv run --quiet tools/guide/themepreview.py --root . --stage "$tmp/draft-$1" --out "$images") >"$log" 2>&1 \
     && [[ $(file "$images/start.png" "$images/content.png" "$images/pdf-title.png" | grep -c 'PNG image data') == 3 ]]; then
    pass "$1: preview of $4 shows the start page, a content page, and the PDF title page"
  else
    failed "$1: preview of $4"; tail -20 "$log"; return 1
  fi
  if [[ $(checksum "$2") == "$before" ]]; then pass "$1: nothing in the guide changed before apply (SC-006)"; else failed "$1: the preview changed the guide"; fi
}

if wants drafting; then
  EPOCH=$(date +%s)
  pack index "$THEMES/packs" --out "$tmp/catalog-draft" >/dev/null
  export CC_GUIDE_THEME_CATALOG=$tmp/catalog-draft
  for pair in antora:antora-only mkdocs:mkdocs-only gfm:low-contrast; do
    fmt=${pair%%:*}
    scaffold "$fmt" "$tmp/draft-guide-$fmt" && preview_of "$fmt" "$tmp/draft-guide-$fmt" "$tmp/draft-guide-$fmt" "${pair#*:}"
  done

  # A guide fresh from the scaffold, as create has it: no baseline and no pages.
  fresh=$tmp/fresh
  bash "$REPO/guide/scripts/scaffold-project.sh" --format gfm --title "Fresh" "$fresh" >/dev/null
  printf 'schema: 1\ntitle: Fresh\nformat: gfm\npersonas:\n  - {id: a, title: A, start: a/index}\n' >"$fresh/guide.yaml"
  ln -s "$tmp/draft-guide-gfm/node_modules" "$fresh/node_modules"
  preview_of fresh "$fresh" "$fresh" low-contrast

  # An embedded guide: its front page and images live in the host repository.
  host=$tmp/host
  cp -R "$REPO/tests/fixtures/mini-host" "$host"
  bash "$REPO/guide/scripts/scaffold-project.sh" --format gfm --title "Mini Host" --embedded "$host/guide" >/dev/null
  printf 'schema: 1\ntitle: Mini Host\nformat: gfm\npersonas:\n  - {id: a, title: A, start: a/index}\nembedded:\n  front_page: ../README.md\n' >"$host/guide/guide.yaml"
  git init --quiet -b main "$host"
  git -C "$host" add -A && git -C "$host" -c commit.gpgsign=false -c core.hooksPath=/dev/null -c user.name=F -c user.email=f@example.com commit --quiet -m "Mini Host"
  ln -s "$tmp/draft-guide-gfm/node_modules" "$host/guide/node_modules"
  preview_of embedded "$host" "$host/guide" low-contrast

  # The approved draft: the gap is filled, applied, and two builds are identical.
  dir=$tmp/draft-guide-gfm
  if grep -q '^gap accent: contrast 2.2:1 on page_background' <(pack stage --root "$dir" --pack low-contrast --out "$tmp/draft-gfm") \
     && pack fill --stage "$tmp/draft-gfm" 'accent=#1f6fa8' >"$log" 2>&1 && pack apply --stage "$tmp/draft-gfm" >>"$log" 2>&1; then
    pass "gfm: the gap is named, filled, and applied"
  else
    failed "gfm: draft"; cat "$log"
  fi
  # Without the catalog: a build reads the project theme only.
  export CC_GUIDE_THEME_CATALOG=/nonexistent
  if build_pdf "gfm drafted theme" "$dir" && keep_build "$dir" "$tmp/drafted" && got=$(probe gfm "$dir") && build_pdf "gfm drafted theme again" "$dir"; then
    expect "gfm: the drafted accent shows" "$got" 'd["linkColor"] == "rgb(31, 111, 168)" and d["remoteRequests"] == 0'
    same_site "gfm: two builds of the drafted theme are identical" "$tmp/drafted/site" "$dir/build/site"
    same_pdf "gfm: two PDFs of the drafted theme are identical" "$tmp/drafted/guide.pdf" "$(the_pdf "$dir")"
  else
    failed "gfm: drafted theme: build, probe, or second build"; tail -20 "$log"
  fi
  unset CC_GUIDE_THEME_CATALOG
fi

# --- packs: the pack check with builds (US6, SC-005) --------------------------------------------
if wants packs; then
  for folder in "$REPO"/guide/themes/*/ "$THEMES"/packs/*/; do
    name=$(basename "$folder")
    if out=$(pack check "$folder" --build 2>&1); then
      pass "check --build $name ($(tr '\n' ' ' <<<"$out"))"
    else
      failed "check --build $name"; echo "$out" | tail -20
    fi
  done
  cp -R "$THEMES/packs/both" "$tmp/both"
  echo 'echo hi' > "$tmp/both/hook.sh"
  if out=$(pack check "$tmp/both" --build 2>&1); then
    failed "a pack with a script passed the check"
  elif [[ $out == "hook.sh: file type not allowed in a theme" ]]; then
    pass "the pack check names a script in a pack"
  else
    failed "pack check of a script: $out"
  fi
fi

finish
