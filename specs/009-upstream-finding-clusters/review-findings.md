# Deep Review Findings

**Date:** 2026-11-30
**Branch:** 009-upstream-finding-clusters
**Rounds:** 1 fix round plus one follow-up of re-review Minors
**Gate Outcome:** PASS (no unresolved Critical or Important code defect; one Important finding conflicts with FR-024 as written and is deferred to a spec decision, see FINDING-14)
**Invocation:** quality-gate (ship pipeline)

## Summary

| Severity | Found | Fixed | Remaining |
|----------|-------|-------|-----------|
| Critical | 0 | 0 | 0 |
| Important | 14 | 13 | 1 (ambiguous, needs spec decision) |
| Minor | 21 | 11 | 10 |
| Notable | 4 | - | 4 |
| **Total** | **39** | **24** | **15** |

Counts are after deduplication across agents and external tools. Raw reports: Correctness 6, Architecture 9, Security 4, Production Readiness 5, Test Quality 8, CodeRabbit 3, Codex 11, re-review 4.

**Agents completed:** 5/5 internal (Goal Alignment skipped: no PR) + CodeRabbit + Codex. Copilot disabled in config.

## Findings

### FINDING-1
- **Severity:** Important
- **File:** guide/toolkit/upstream.py (`record`, `draft`)
- **Category:** correctness, architecture
- **Source:** correctness, architecture (also reported by: codex)
- **Resolution:** fixed (round 1)

**What is wrong:** the single-finding commands ignored cluster membership. `record UF-n --status approved|filed|rejected|handed-off` moved one member of an open cluster and left the cluster unchanged; `draft UF-n` drafted a clustered finding past the plan gates (FR-009a, FR-011) and without a marker.

**Why this matters:** the cluster could then neither be drafted nor recorded (FR-005, FR-017), and `handed-off` could be recorded for a document that was never sanitized (FR-024).

**How it was resolved:** `record` refuses `handed-off` entirely (only `brainstorm record` sets it) and refuses `drafted`, `approved`, `filed`, `rejected` for a cluster member, pointing to `cluster record`. `draft UF-n` refuses cluster members and reuses the shared constants and `_source_bare`. The `--document` flag of `record` was removed.

### FINDING-2
- **Severity:** Important
- **File:** guide/toolkit/upstream.py (`cluster_sync`)
- **Category:** correctness
- **Source:** correctness (also reported by: codex)
- **Resolution:** fixed (round 1)

**What is wrong:** removing an item from an approved draft left the removed finding `approved` and in no cluster; removing the only item of a one-finding cluster exited 0 and kept the old membership, so the edited draft could be filed for a finding it no longer contained.

**Why this matters:** SC-002 (no finding disappears) and FR-017/FR-017a.

**How it was resolved:** `cluster sync` refuses (exit 2) when the cluster is approved and when the edit removed every item ("that is a rejection"). SKILL.md step 7.5 says so.

### FINDING-3
- **Severity:** Important
- **File:** guide/toolkit/upstream.py (`_cluster`, `draft_cluster`, `brainstorm_*`)
- **Category:** security
- **Source:** security
- **Resolution:** fixed (round 1)

**What is wrong:** cluster ids and run ids from a hand-edited findings file or the command line became path components (`drafts/<id>.md`) and the file was written before validation; `../../README` overwrote files outside `.guide/runs/`.

**How it was resolved:** `_cluster` requires `UC-<n>`; `_check_run_id` (letters, digits, `.`, `_`, `-`, no `..`) runs before any write in `draft`, `draft_cluster`, `brainstorm render` and `brainstorm record`. `plan` edits refuse a malformed plan instead of repairing it.

### FINDING-4
- **Severity:** Important
- **File:** guide/toolkit/upstream.py (`_gh_search`, `existing`, `existing_cluster`, CLI); SKILL.md steps 3.2, 7.1
- **Category:** production-readiness
- **Source:** production readiness
- **Resolution:** fixed (round 1)

**What is wrong:** a failed issue search (rate limit, timeout, gh missing) printed `none` and exited 0, indistinguishable from "no match".

**Why this matters:** covered findings would be drafted again, the duplicates FR-019 and FR-036 exist to prevent.

**How it was resolved:** `_gh_search` returns None on failure, the CLI prints `UF-n search-failed` / `UC-n search-failed` and exits 4; the skill tells the author which findings were not searched.

### FINDING-5
- **Severity:** Important
- **File:** guide/toolkit/upstream.py (`brainstorm_record`)
- **Category:** correctness
- **Source:** codex, CodeRabbit, correctness (Notable)
- **Resolution:** fixed (round 1)

**What is wrong:** `brainstorm record` marked every member of the named clusters `handed-off` without checking that the document contained them.

**How it was resolved:** the document must hold every member's `<!-- UF-n -->` marker; otherwise nothing is recorded (FR-025). SKILL.md step 8.4 says to keep the markers.

### FINDING-6
- **Severity:** Important
- **File:** guide/toolkit/runs.py (`next_run_id`); SKILL.md step 1.3
- **Category:** correctness
- **Source:** codex
- **Resolution:** fixed (round 1)

**What is wrong:** upstream writes no `runs/<id>.md`, so two upstream runs on one day got the same id, and FR-011 then refused a legitimate path choice in the second run.

**How it was resolved:** `run-id --reserve` also skips ids whose `.guide/runs/<id>/` exists and creates it; the skill uses it. Default behavior for other commands is unchanged.

### FINDING-7
- **Severity:** Important
- **File:** guide/toolkit/upstream.py (`dedupe`)
- **Category:** correctness
- **Source:** codex
- **Resolution:** fixed (round 1)

**What is wrong:** excluded findings took part in dedupe, so an excluded finding could be merged (and not come back with `plan include`) or absorb an active one.

**How it was resolved:** dedupe skips excluded findings both as candidates and as targets (FR-009).

### FINDING-8
- **Severity:** Important
- **File:** guide/toolkit/upstream.py (`draft_cluster`)
- **Category:** correctness
- **Source:** codex
- **Resolution:** fixed (round 1)

**What is wrong:** after filing one cluster and splitting another, a source could get six issue drafts in one run (SC-001).

**How it was resolved:** `draft --cluster` refuses a sixth issue draft for a source in the same run id; re-drafting the same cluster is not counted twice.

### FINDING-9
- **Severity:** Important
- **File:** guide/skills/upstream/SKILL.md (steps 4, 8.2)
- **Category:** correctness
- **Source:** codex
- **Resolution:** fixed (round 1)

**What is wrong:** `--finding` limited only issue drafts; the brainstorm split could hand off clusters without a selected finding.

**How it was resolved:** the filter and the split of unselected members apply to both paths.

### FINDING-10
- **Severity:** Important
- **File:** guide/skills/upstream/SKILL.md (step 7.4)
- **Category:** security
- **Source:** CodeRabbit
- **Resolution:** fixed (round 1)

**What is wrong:** sanitize ran on the generated draft, then the model filled the proposal; a second check ran only after a reported error.

**How it was resolved:** sanitize runs after filling the proposal and after every edit; no approval is asked for a draft whose latest check did not pass (FR-015, SC-005).

### FINDING-11
- **Severity:** Important
- **File:** guide/toolkit/upstream.py (`brainstorm render`); SKILL.md step 8.3
- **Category:** security, production-readiness
- **Source:** codex (also: security Notable, production readiness Minor)
- **Resolution:** fixed (round 1, within FR-024 and US3-5)

**What is wrong:** the rendered document (quotes, evidence) was written to the target before any check and could stay behind when the run stopped before `brainstorm record`.

**How it was resolved:** the spec has the document written and then rewritten (US3-5), so writing first stays. `brainstorm render` now sanitizes the rendered text at once (exit 1 with the problems, `--offline` supported), and the skill deletes a rendered document whose `brainstorm record` did not pass before the run ends.

### FINDING-12
- **Severity:** Important
- **File:** eval.yaml (`clusters_capped`)
- **Category:** test-quality
- **Source:** test quality
- **Resolution:** fixed (round 1)

**What is wrong:** the judge checked only the cap, not one cluster per finding, dropped findings outside clusters, rejection with a note, or per-cluster drafts.

**How it was resolved:** the judge checks all of these and flags any per-finding draft file.

### FINDING-13
- **Severity:** Important
- **File:** tests/toolkit/test_upstream.py
- **Category:** test-quality
- **Source:** test quality (two findings)
- **Resolution:** fixed (round 1)

**What is wrong:** no test asserted the FR-014 links at the re-verified commit for multi-member drafts, the provenance commits, or that cutting quotes keeps links; resume (SC-004) was tested only for planned clusters.

**How it was resolved:** new tests: links and provenance with two re-verified commits, quotes cut to links, resume after an interrupted filing (filed plus approved clusters, reload, re-verify, file), re-draft keeps membership, `plan export` names the run of a drafted cluster.

### FINDING-14
- **Severity:** Important
- **File:** guide/toolkit/upstream.py:400-418 (`sanitize` with `allow_own_repo`), `brainstorm_record`
- **Category:** security
- **Source:** security (also reported by: CodeRabbit)
- **Resolution:** fixed (fix round 2, after the spec amendment of FR-024 in 1627fec)

**What is wrong:** with `allow_own_repo=True`, links to the guide's own repository pass even when the brainstorm document is written into another project's checkout and the guide repository is private.

**Why this matters:** a private guide repository's name and paths could end up in a public project's checkout.

**What needs to happen:** FR-024 says these links MUST be allowed in brainstorm documents, without condition. A fix (allow them only in documents inside the guide project or its own repository) was tried and reverted because it contradicts the MUST. Decide via `speckit-spex-evolve`: amend FR-024 to the location-dependent rule, then restore the check in `brainstorm_record` (`allow_own_repo` only when the resolved document is under the guide root or `_own_repo_top(root)`).

## Remaining Minor findings

| # | File | Finding | Class | Suggested fix |
|---|------|---------|-------|---------------|
| M1 | guide/toolkit/upstream.py `draft_cluster`, `_brainstorm_clusters` | `accepted: true` outlives later prune and new unassigned findings (FR-010 enforced by the skill only) | ambiguous | Gate on `unassigned(data, source)` would block drafting the rest of a run after `cluster sync`; decide whether acceptance must be renewed mid-run |
| M2 | guide/toolkit/upstreamplan.py `unassigned`; SKILL.md 7.0 | a pre-009 finding left `approved` without a cluster never appears in the plan | unambiguous | List unclustered `approved` findings in `plan export` (`pending_approval`) and add a skill step to file or reject them |
| M3 | specs/009-upstream-finding-clusters/contracts/upstream-cli.md | contract lacks `--related`, `--run-id`, `--offline` on render, `--reserve`, exit 4, the sync and accept refusals; still lists `record --document` | unambiguous | Update the contract (spec artifact, left to the spec owner) |
| M4 | guide/toolkit/guidecfg.py `load_findings` | second loader of the same file next to `load_findings_file` | unambiguous | `return load_findings_file(root)["findings"]` |
| M5 | upstream.py, upstreamplan.py | status constants and lookups duplicated (`PLACEABLE`/`DRAFTABLE`, `_find`/`find_finding`, two `_number`), cap message hard-codes "five" | unambiguous | Move status tables to guidecfg; build the message from `CLUSTER_CAP` |
| M6 | upstreamplan.py `set_plan`, `exclude` | the "reopen a changed cluster" steps are written twice | unambiguous | Extract `_reopen(cluster, findings)` |
| M7 | upstream.py | FR-011 refusal written in three places | unambiguous | One `_path_in_run` helper |
| M8 | upstream.py `existing_cluster` | title keywords can crowd out member keywords in the search query | unambiguous | Reserve keyword slots for member summaries |

Also open from test quality (Minor): no `set_plan` test with closed clusters present; older refusal tests assert only the exception type. Both unambiguous: add the test, add `match=`.

## Notable Observations

Captured to `brainstorm/idea-inbox.md`: approved-cluster-state (architecture), reverify-fetch-once-per-source (production readiness), model-only-upstream-scenarios-eval (test quality), and own-repo-links-in-foreign-checkouts (the spec question behind FINDING-14).

## Post-Fix Spec Coverage

The fix round removed code (`record --document`, the one-member sync no-op, dead helpers). Every FR-001 to FR-029 still has an implementation: handed-off is recorded by `brainstorm record` (FR-025), FR-017a by `cluster sync` (with two new refusals), FR-024 unchanged after the revert. All spec requirements verified after the fix loop.

## Test Suite Results

| Round | Test Command | Exit Code | Failures | Status |
|-------|-------------|-----------|----------|--------|
| baseline | make test | 0 | 0 | 1411 passed, 5 skipped |
| 1 | make test | 0 | 0 | 1439 passed, 5 skipped |
| follow-up | make test | 0 | 0 | 1442 passed, 5 skipped |
