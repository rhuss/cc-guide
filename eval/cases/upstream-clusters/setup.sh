#!/usr/bin/env bash
# Build the eval scene for clustered upstream reports (specs/009): one local source
# repository with twelve collected findings, one of them already fixed on the default
# branch, and a guide project pinned to the older commit.
#   requires: CC_GUIDE_PLUGIN pointing at the plugin directory (guide/ in cc-guide)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
: "${CC_GUIDE_PLUGIN:?set CC_GUIDE_PLUGIN to the guide plugin directory}"

src="$here/upstream-src"
guide="$here/guide-project"
rm -rf "$src" "$guide"
mkdir -p "$src/docs" "$src/config" "$src/src"

export GIT_AUTHOR_NAME="Fixture Author" GIT_AUTHOR_EMAIL="fixture@example.com"
export GIT_COMMITTER_NAME="Fixture Author" GIT_COMMITTER_EMAIL="fixture@example.com"
g() { git -C "$src" -c commit.gpgsign=false -c core.hooksPath=/dev/null "$@"; }

git init --quiet -b main "$src"
cat > "$src/README.md" <<'EOF'
# minisvc

The service listens on port 8080 by default.

Deploy everything with `make deploy-all`.

See [usage](docs/usage.md) for the command reference.
EOF
cat > "$src/docs/install.md" <<'EOF'
# Install

Requires Python 3.8 or later.

1. Run `make deploy-all`.
2. Run `make check-status` and expect `ok`.
3. Check `curl http://localhost:8080/health`.
EOF
cat > "$src/docs/config.md" <<'EOF'
# Configuration

- `server.port`: defaults to 8080.
- `log_level`: one of debug, info, warn.
- `cache.ttl`: cache lifetime in seconds.
EOF
cat > "$src/config/defaults.yaml" <<'EOF'
server:
  port: 9090
logging:
  level: info
legacy_mode: false
EOF
printf 'deploy:\n\t@echo deploying\n\nstatus:\n\t@echo ok\n\nrun-it:\n\t@python3 src/app.py\n' > "$src/Makefile"
cat > "$src/src/app.py" <<'EOF'
PORT_KEY = "server.port"
LEVEL_KEY = "logging.level"
EOF
cat > "$src/pyproject.toml" <<'EOF'
[project]
name = "minisvc"
requires-python = ">=3.11"
EOF
g add -A
GIT_AUTHOR_DATE=2026-01-05T10:00:00Z GIT_COMMITTER_DATE=2026-01-05T10:00:00Z g commit --quiet -m "Initial"
pinned=$(g rev-parse HEAD)

# The default branch fixes the stale status target (UF-6); everything else still holds.
sed -i.bak 's/make check-status/make status/' "$src/docs/install.md" && rm "$src/docs/install.md.bak"
g add -A
GIT_AUTHOR_DATE=2026-02-05T10:00:00Z GIT_COMMITTER_DATE=2026-02-05T10:00:00Z g commit --quiet -m "Fix the status target name in the install doc"

mkdir -p "$guide/findings"
cat > "$guide/guide.yaml" <<EOF
schema: 1
title: minisvc guide
format: antora
personas:
  - id: admin
    title: Administrator
    start: index
EOF
cat > "$guide/baseline.yaml" <<EOF
captured: "2026-01-06"
sources:
  - id: mini
    repo: $src
    ref: main
    commit: $pinned
EOF
cat > "$guide/findings/upstream.yaml" <<'EOF'
findings:
  - id: UF-1
    source: mini
    kind: doc-drift
    locations:
      - ref: README.md:3
        quote: The service listens on port 8080 by default.
      - ref: config/defaults.yaml:2
        quote: "port: 9090"
    summary: The README states port 8080, but the default configuration uses 9090.
    evidence: config/defaults.yaml sets server.port to 9090.
    status: collected
  - id: UF-2
    source: mini
    kind: doc-drift
    locations:
      - ref: docs/config.md:3
        quote: "`server.port`: defaults to 8080."
    summary: The configuration reference gives 8080 as the server.port default.
    evidence: config/defaults.yaml sets server.port to 9090.
    status: collected
  - id: UF-3
    source: mini
    kind: doc-drift
    locations:
      - ref: docs/install.md:7
        quote: "3. Check `curl http://localhost:8080/health`."
    summary: The install check calls port 8080 instead of 9090.
    evidence: config/defaults.yaml sets server.port to 9090.
    status: collected
  - id: UF-4
    source: mini
    kind: stale-reference
    locations:
      - ref: docs/install.md:5
        quote: "1. Run `make deploy-all`."
    summary: The install doc runs make deploy-all, a target that does not exist.
    evidence: The Makefile defines deploy, not deploy-all.
    status: collected
  - id: UF-5
    source: mini
    kind: stale-reference
    locations:
      - ref: README.md:5
        quote: Deploy everything with `make deploy-all`.
    summary: The README names the make target deploy-all, which does not exist.
    evidence: The Makefile defines deploy, not deploy-all.
    status: collected
  - id: UF-6
    source: mini
    kind: stale-reference
    locations:
      - ref: docs/install.md:6
        quote: 2. Run `make check-status` and expect `ok`.
    summary: The install doc names a make target check-status that does not exist.
    evidence: The Makefile defines status, not check-status.
    status: collected
  - id: UF-7
    source: mini
    kind: stale-reference
    locations:
      - ref: docs/config.md:4
        quote: "`log_level`: one of debug, info, warn."
    summary: The configuration reference documents log_level, but the key is logging.level.
    evidence: config/defaults.yaml and src/app.py use logging.level.
    status: collected
  - id: UF-8
    source: mini
    kind: stale-reference
    locations:
      - ref: docs/config.md:5
        quote: "`cache.ttl`: cache lifetime in seconds."
    summary: The configuration reference documents cache.ttl, which nothing reads.
    evidence: Neither config/defaults.yaml nor src/app.py has a cache setting.
    status: collected
  - id: UF-9
    source: mini
    kind: dead-config
    locations:
      - ref: config/defaults.yaml:5
        quote: "legacy_mode: false"
    summary: The default configuration sets legacy_mode, which no code reads.
    evidence: src/app.py reads only server.port and logging.level.
    status: collected
  - id: UF-10
    source: mini
    kind: stale-reference
    locations:
      - ref: README.md:7
        quote: See [usage](docs/usage.md) for the command reference.
    summary: The README links to docs/usage.md, which does not exist.
    evidence: The docs directory holds install.md and config.md only.
    status: collected
  - id: UF-11
    source: mini
    kind: doc-drift
    locations:
      - ref: docs/install.md:3
        quote: Requires Python 3.8 or later.
      - ref: pyproject.toml:3
        quote: requires-python = ">=3.11"
    summary: The install doc requires Python 3.8, but the project requires 3.11.
    evidence: pyproject.toml sets requires-python to >=3.11.
    status: collected
  - id: UF-12
    source: mini
    kind: naming-ux
    locations:
      - ref: Makefile:7
        quote: "run-it:"
    summary: The make target run-it does not say that it starts the service.
    evidence: run-it runs src/app.py; the other targets are named after what they do.
    status: collected
EOF
git init --quiet -b main "$guide"
bash "$CC_GUIDE_PLUGIN/scripts/scaffold-project.sh" --format antora --toolkit-only "$guide" >/dev/null
echo "scene ready: source $src (pinned ${pinned:0:7}), guide project $guide"
