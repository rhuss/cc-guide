# Code Review: Clustered upstream reports and brainstorm hand-off

**Spec:** specs/009-upstream-finding-clusters/spec.md
**Date:** 2026-11-30
**Reviewer:** Claude (speckit.spex-gates.review-code)
**Change:** `git diff main...HEAD` on branch `009-upstream-finding-clusters`

## Compliance Summary

**Overall Score: 100% after the fix round (44 of 44 checks); 97% before it (42.5 of 44)**

- Functional Requirements: 32/32 (FR-001 to FR-029 with FR-009a, FR-012a, FR-017a)
- Edge Cases: 12/12
- Error handling (exit codes 1/2/3/4, refusals): covered inside the FR count
- Spec-declared constants: none (the spec has no `## Constants` section)

Before the fix round: FR-025 was partial (`brainstorm record` handed off every member of the named clusters without checking the document contained them) and SC-001 had a gap (a split after filing allowed a sixth issue draft in one run). Both are fixed.

## Detailed Review

### Clusters

| Req | Implementation | Status |
|-----|----------------|--------|
| FR-001 | SKILL.md step 4; `upstreamplan.unassigned`, `plan export` | Compliant |
| FR-002 | `guidecfg.check_plan` open-cluster cap, `upstreamplan.set_plan` cap; catch-all rule in SKILL.md step 4 | Compliant |
| FR-003 | `set_plan` (one placement per finding), `accept` refuses unassigned findings | Compliant |
| FR-004 | SKILL.md step 4 grouping rule; `set_plan` requires title and rationale | Compliant |
| FR-005 | `guidecfg.load_findings_file`/`save_findings_file`, membership only on `clusters[].findings`, `upstreamplan.cluster_of` | Compliant |
| FR-006 | `load_findings_file` (missing keys default), `save_findings_file` omits empty plan keys | Compliant |
| FR-007 | `guidecfg.check_plan` (every listed rule has a rejecting test in test_guidecfg.py) | Compliant |

### Plan review

| Req | Implementation | Status |
|-----|----------------|--------|
| FR-008 | SKILL.md step 5, `plan export` | Compliant |
| FR-009 | `plan set` (move, rename, merge, split), `plan exclude`, `plan include` | Compliant |
| FR-009a | `plan accept`; `draft --cluster`, `brainstorm render`/`record` refuse unaccepted clusters | Compliant |
| FR-010 | SKILL.md step 4 "saved plan exists"; `plan export` with statuses and `run` | Compliant |

### Path choice

| Req | Implementation | Status |
|-----|----------------|--------|
| FR-011 | `draft_cluster` refuses a source handed off in the run; `_issues_in_run` refuses brainstorm after issues; `run-id --reserve` keeps runs apart | Compliant |
| FR-012 | preflight `spex` field (deps.sh, preflight SKILL.md); SKILL.md step 6 | Compliant |
| FR-012a | SKILL.md steps 1.1, 3.3, 6 | Compliant |
| FR-013 | SKILL.md step 6 hint | Compliant |

### Issues path

| Req | Implementation | Status |
|-----|----------------|--------|
| FR-014 | `_cluster_body` (checklist, links at the re-verified commit, evidence, proposal, provenance; one-member form), templates | Compliant |
| FR-015 | CLI `draft` sanitizes; SKILL.md step 7.4 re-sanitizes after every edit | Compliant |
| FR-016 | SKILL.md step 7.5 | Compliant |
| FR-017 | `cluster_record` | Compliant |
| FR-017a | `cluster_sync` (markers) | Compliant |
| FR-018 | SKILL.md `--pr` section; `NAMING_UX_NOTE` | Compliant |
| FR-019 | `existing` per finding, `existing --cluster`, `--related`; prune removes dropped members and empty clusters | Compliant |

### Brainstorm path

| Req | Implementation | Status |
|-----|----------------|--------|
| FR-020 | SKILL.md step 8.2 | Compliant |
| FR-021 | `brainstorm_render`, templates/upstream-brainstorm.md | Compliant |
| FR-022 | SKILL.md step 8.1; `document_ref` | Compliant |
| FR-023 | `_next_number`, refuse an existing file | Compliant |
| FR-024 | `brainstorm_record` sanitize, `allow_own_repo` only when `lives_with_guide` (amended FR-024, fix round 2), warnings returned | Compliant |
| FR-025 | `brainstorm_record` (marker check, `handed-off` with document) | Compliant after fix |
| FR-026 | SKILL.md steps 8, 8.6, 9 | Compliant |

### Reporting and records

| Req | Implementation | Status |
|-----|----------------|--------|
| FR-027 | SKILL.md step 10 | Compliant |
| FR-028 | SKILL.md step 9 | Compliant |
| FR-029 | commands/upstream.md, opencode command, SKILL.md description and intro | Compliant |

### Edge Cases

All twelve map to behavior: one to five findings and a single finding (one-member draft form), naming-ux in a cluster (`NAMING_UX_NOTE`), existing report covering part or all (dropped members, `--related`, prune), dropped or merged after planning (`prune`), new findings after a plan (`unassigned`, closed clusters never reopened by `set_plan`), `--finding` (SKILL.md step 4, now on both paths), `--pr` gating, pre-009 files (FR-006), interrupted approval (SKILL.md 7.0, `plan export` names the draft's run), draft over 60,000 characters (quotes cut to links, exit 3), brainstorm number taken (next free number).

### Extra Features (Not in Spec)

- `run-id --reserve` (runs.py): needed so FR-011 works for two runs on one day.
- `existing` exit 4 `search-failed`: makes a failed search visible (FR-019, FR-036).

## Recommendations

### Spec Evolution Candidates
- [x] FR-024 (amended in 1627fec, implemented in fix round 2): allow links to the guide's own repository only in brainstorm documents that live with the guide (guide project or its own repository), not in another project's checkout. Raised by the security agent and CodeRabbit; not changed in code because FR-024 currently makes the allowance unconditional.
- [x] contracts/upstream-cli.md (updated in fix round 2): add `--related`, `--run-id` and `--offline` on `brainstorm render`, `run-id --reserve`, exit 4, the `cluster sync` and `plan accept` refusals; drop `record --document`.

## Deep Review Report

**Gate: PASS** (after fix round 1 of 3). One Important finding (FINDING-14, own-repository links in foreign checkouts) is deferred to a spec decision because the fix contradicts FR-024 as written. Details per finding: `review-findings.md`.

| Agent | Found | Fixed | Remaining | Status |
|-------|-------|-------|-----------|--------|
| Correctness | 6 | 4 | 1 Minor, 1 Notable | completed |
| Architecture & Idioms | 9 | 4 | 4 Minor, 1 Notable | completed |
| Security | 4 | 2 | 1 Important (ambiguous), 1 Notable (fixed as part of FINDING-11) | completed |
| Production Readiness | 5 | 3 | 1 Minor, 1 Notable | completed |
| Test Quality | 8 | 5 | 2 Minor, 1 Notable | completed |
| Goal Alignment | 0 | 0 | 0 | skipped (no PR found) |
| CodeRabbit (external) | 3 | 2 | 1 (same as FINDING-14) | completed |
| Copilot (external) | 0 | 0 | 0 | skipped (disabled in config) |
| Codex (external) | 11 | 10 | 1 Minor | completed |
| Re-review (round 1) | 4 | 3 | 0 (1 reverted to keep FR-024) | completed |
| Test Suite (regression) | 0 | 0 | 0 | passed |

Rows count raw reports before deduplication. After merging: 0 Critical, 14 Important (13 fixed, 1 ambiguous), 21 Minor (11 fixed, 10 remaining), 4 Notable (captured to `brainstorm/idea-inbox.md`).

MVP: Codex (11 findings); among internal agents, Architecture & Idioms (9 findings).

Key fixes:
1. Single-finding `record` and `draft` respect cluster membership; `handed-off` only through `brainstorm record` (correctness, architecture, codex).
2. `cluster sync` refuses approved clusters and edits that remove every item (correctness, codex).
3. Cluster ids and run ids validated before any write; plan edits refuse a malformed plan (security, re-review).
4. Failed existing-report searches are reported (`search-failed`, exit 4) instead of reading as "no match" (production readiness).
5. `brainstorm record` hands off only findings whose marker is in the document (codex, CodeRabbit).
6. `run-id --reserve` gives every upstream run its own id; at most five issue drafts per source per run (codex).
7. Dedupe leaves excluded findings alone; re-verify leaves approved findings alone (codex, correctness).
8. Skill: sanitize after every proposal fill and edit, title taken from the draft file (no shell expansion), `--finding` on both paths, rendered brainstorm documents checked at once and never left behind unrecorded (CodeRabbit, security, codex).
9. Stronger eval judge and 31 new tests (links and provenance at the re-verified commit, resume, embedded `self` hand-off, refusals) (test quality).

Post-fix spec coverage: 32/32 functional requirements verified, none dropped.

Tests after fixes: `make test` 1442 passed, 5 skipped (baseline 1411 passed, 5 skipped).

## Fix round 2

The author answered "apply all" to the open items of round 1. FR-024 and the Clarifications were amended in 1627fec.

1. **Own-repository links (FINDING-14, fixed):** `upstream.lives_with_guide` decides `allow_own_repo` for `brainstorm record` and the check in `brainstorm render`: allowed only for a document inside the guide project or the guide's own repository (the `self` host), an `own-repo` error in any other checkout. Tests cover all three locations.
2. **Acceptance of a shrinking cluster (decided, kept):** a member pruned as `dropped`, `merged`, or `needs-review` leaves the cluster without resetting `accepted`; changes through `plan set` or `plan exclude` reset it; new findings wait for the next plan review (FR-010). Documented in data-model.md (Cluster `accepted`), SKILL.md step 5, and a comment in `upstreamplan.prune`.
3. **Minor findings (all fixed):**
   - `plan export` lists `pending_approval` (approved findings without a cluster); SKILL.md step 4 files or rejects them first.
   - contracts/upstream-cli.md matches the CLI (`--related`, render `--run-id`/`--offline`, `--reserve`, exit 4, the sync, accept, and record refusals; no `record --document`).
   - `guidecfg.load_findings` delegates to `load_findings_file`.
   - Status groups and transitions are defined once in guidecfg; `upstream._find` delegates to `upstreamplan.find_finding`; the `_number` helpers are renamed; the cap message uses `CLUSTER_CAP`.
   - `upstreamplan._reopen` is the one reopen-changed-cluster step for `set_plan` and `exclude`.
   - `_refuse_other_path` is the one FR-011 refusal (draft, render, record).
   - `existing --cluster` takes at most three title words and fills the rest from the member summaries in turn.
   - New `set_plan` test with closed clusters; message assertions on the older refusal tests (one of them, `test_save_refuses_an_invalid_plan`, had passed for the wrong reason and now exercises the plan check).

Tests: `make test` 1449 passed, 5 skipped. `make validate` passed. Compliance stays at 100% (FR-024 as amended). Nothing remains open from the deep review except the Notable observations in `brainstorm/idea-inbox.md` (the own-repo one is now resolved by the amendment).
