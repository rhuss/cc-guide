# Implementation Plan: Clustered upstream reports and brainstorm hand-off

**Branch**: `009-upstream-finding-clusters` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/009-upstream-finding-clusters/spec.md`

## Summary

`/guide:upstream` gains a cluster plan between re-verification and drafting. The model proposes at most five clusters per source repository; the toolkit stores them in `findings/upstream.yaml` (new `clusters` and `excluded` keys), validates them, enforces the author's acceptance, drafts one issue per cluster with an invisible marker per finding, and records filing per cluster. A second path writes spec-kit brainstorm documents from accepted clusters (only when speckit-spex is exposed in the session), sanitizes them, and records the findings as `handed-off`. Approach A of `brainstorm/12-upstream-finding-clusters.md`.

## Technical Context

**Language/Version**: Python 3.11+ (PEP 723 scripts run with `uv run`), bash for `deps.sh` and `scaffold-project.sh`, Markdown for skills, commands, and templates.

**Primary Dependencies**: `pyyaml` (already used); `gh` and `git` at run time (already used).

**Storage**: `findings/upstream.yaml` in the guide project (extended); draft files under `.guide/runs/<run-id>/drafts/`; brainstorm documents in a `brainstorm/` directory or `findings/brainstorm/`.

**Testing**: pytest (`make test`), adapter smoke tests (`make test-adapters`), plugin eval cases (`eval.yaml`, `eval/cases/`).

**Target Platform**: macOS and Linux; Claude Code, Codex, OpenCode harnesses (spec 004).

**Project Type**: Claude Code plugin with a vendored Python toolkit and Markdown skills.

**Performance Goals**: Not performance sensitive; plan operations are file edits on files with at most a few hundred findings.

**Constraints**: No em or en dash characters; toolkit imports nothing outside `tools/guide/`; nothing posted, forked, or pushed without approval of the exact text; scripts never `cd` into `.guide/cache/`; no secrets or raw inputs in committed files.

**Scale/Scope**: Up to about 100 findings per guide across up to five sources (largest real guide: 86 findings).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

`.specify/memory/constitution.md` is the unfilled template, so it adds no gates. The repository rules in `CLAUDE.md` act as the gates:

| Rule | Status |
|---|---|
| No em or en dash characters (tests build them with `chr()`) | Pass: new templates, skill text, and tests follow it |
| `uv`, podman only | Pass: no new tooling |
| No secrets or raw inputs in fixtures or records | Pass: brainstorm documents and drafts go through the full sanitize; recorded document paths are relative or `<checkout name>/...`, never absolute |
| Outward actions shown in full and approved | Pass: issue and PR flow unchanged; brainstorm path is local only |
| Subagents without model override | Pass: no change |
| Toolkit self-contained | Pass: changes stay in `guide/toolkit/`; new templates copied by the scaffold script |
| Never `cd` into `.guide/cache/` | Pass: cluster drafting reuses `git -C` helpers |

Post-design re-check: still passes; no new dependency, no new outward action.

## Project Structure

### Documentation (this feature)

```text
specs/009-upstream-finding-clusters/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── upstream-cli.md
│   └── preflight-and-skill.md
└── tasks.md            # next stage
```

### Source Code (repository root)

```text
guide/
├── toolkit/
│   ├── guidecfg.py         # FINDING_STATUSES + handed-off, check_finding(document), check_plan,
│   │                       #   load_findings_file / save_findings_file (whole document)
│   ├── upstream.py         # whole-file load/save, plan/cluster/brainstorm subcommands,
│   │                       #   cluster draft rendering, sanitize(allow_own_repo), transitions
│   ├── upstreamplan.py     # new: pure plan model (export shape, set, exclude/include, accept,
│   │                       #   open/closed, unassigned, cap) used by upstream.py
│   └── runs.py             # findings_add keeps clusters/excluded
├── templates/
│   ├── upstream-cluster-issue.md   # new
│   └── upstream-brainstorm.md      # new
├── scripts/
│   ├── deps.sh             # --spex flag and JSON field
│   └── scaffold-project.sh # copies the two new templates
├── skills/
│   ├── preflight/SKILL.md  # spex detection and preflight line
│   └── upstream/SKILL.md   # new flow (contracts/preflight-and-skill.md)
├── commands/upstream.md    # description mentions clusters and brainstorm path
└── opencode/command/upstream.md   # same description

tests/toolkit/
├── test_upstream_plan.py   # new
├── test_upstream.py        # cluster draft, sync, record, brainstorm, sanitize option
├── test_guidecfg.py        # check_plan, round trip
├── test_runs.py            # findings_add preserves plan keys
└── test_deps.py            # spex field

eval/cases/
├── upstream-clusters/      # new
└── upstream-brainstorm/    # new
eval.yaml                   # register the two cases
```

**Structure Decision**: Keep the CLI in `upstream.py` (one entry point the skill already uses) and move the pure plan logic into a new `upstreamplan.py` so it is testable without git or gh and keeps `upstream.py` from doubling in size. Validation stays in `guidecfg.py` next to `check_finding`.

## Implementation Phases

1. **Foundation (blocking)**: whole-document load/save in `guidecfg`, used by `upstream._load/_save` and `runs.findings_add`; `handed-off` status, `document` field, new transitions; `check_plan`.
2. **US1 and US2 (P1)**: `upstreamplan.py` (export, set, exclude, include, accept); `draft --cluster` with the new template, markers, length trimming; `cluster sync`; `cluster record`; `existing --cluster`; skill sections for clustering, plan review, issues path.
3. **US3 (P2)**: `brainstorm render` and `record`, `sanitize --allow-own-repo`, the brainstorm template, `deps.sh --spex`, preflight line, skill brainstorm section.
4. **US4 (P2)**: per-source path choice, GitHub access handling, the 15-finding hint, report and internal page in the skill.
5. **Polish**: scaffold copy list, command descriptions (Claude and OpenCode), toolkit compatibility check, eval cases, docs.

## Complexity Tracking

No constitution violations to justify.
