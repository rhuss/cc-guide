---
runbook_version: 1
feature: 009-upstream-finding-clusters
status: passed
mode: light
steps_total: 12
step_results: skipped,skipped,skipped,skipped,skipped,skipped,skipped,skipped,skipped,skipped,skipped,skipped
drafted_at: b57f855
drafted_fingerprint: 66fe2d9f43033b241e51dbd923d615454b2d6ee87dea6a930f7303ed0d35f9a4
tested_at: 62edaf5
tested_fingerprint: 5f0d135f5a76cc312668871604ff2139da0ceb814b73684a22bdd2d41f6a7e57
updated: 2026-11-30
---

# Try it: Clustered upstream reports and brainstorm hand-off

<!-- runbook-status -->
> **Status:** passed · 12 of 12 steps (12 skipped) · Mode: light · Tested at 62edaf5 · 2026-11-30
<!-- /runbook-status -->













## What you're testing

`/guide:upstream` no longer drafts one issue per finding. Findings of a source repository are grouped into at most five clusters, the plan is saved in `findings/upstream.yaml`, the author must accept it before anything is drafted, each cluster becomes one issue draft with a checklist, and a source can instead be handed to spec-kit as brainstorm documents.

The journey uses the toolkit commands the skill drives, on a throwaway scene with one local source repository and twelve findings (the same scene as the `upstream-clusters` eval case):

1. Build the scene, re-verify, and drop the finding that was already fixed upstream.
2. Look at the unassigned findings, try a plan that breaks the cap, then save a valid three-cluster plan.
3. See that drafting is refused until the plan is accepted, accept it, and draft one cluster.
4. Edit the draft to remove an item and sync it back into the plan.
5. See that the brainstorm path is refused for a source that already has issue drafts in the same run.
6. On a fresh scene, hand all clusters to spec-kit as a brainstorm document.

Every command runs from the root of this worktree. Nothing is posted: drafts use `--offline` and no `gh` command that creates anything is run.

## Test environment

No fixtures. The scene is plain files and two local git repositories under `specs/009-upstream-finding-clusters/.walkthrough/scene/` (the scratch folder ignores itself). Remove it with `rm -rf specs/009-upstream-finding-clusters/.walkthrough/scene`.

## Steps

### Step 1 of 12: Build the scene (US1)

**Why this step:** Every later step needs a guide project with re-verifiable findings and the new toolkit vendored into it.

**Needs:** `uv`, `git`, `bash`.

**Run:**

```
rm -rf specs/009-upstream-finding-clusters/.walkthrough/scene && mkdir -p specs/009-upstream-finding-clusters/.walkthrough/scene && cp eval/cases/upstream-clusters/setup.sh specs/009-upstream-finding-clusters/.walkthrough/scene/ && CC_GUIDE_PLUGIN="$PWD/guide" bash specs/009-upstream-finding-clusters/.walkthrough/scene/setup.sh
```

**What you should see:** One line `scene ready: source .../upstream-src (pinned <7 hex>), guide project .../guide-project`, and no error.

**If you see something else:** `CC_GUIDE_PLUGIN` errors mean the variable did not reach the script; a scaffold error means `guide/scripts/scaffold-project.sh` failed (run it by hand to see why).

**Result:**

### Step 2 of 12: Re-verify every finding (US1)

**Why this step:** Only re-verified findings enter clustering; one finding (UF-6) was fixed on the default branch after the pin.

**Needs:** Step 1.

**Run:**

```
(cd specs/009-upstream-finding-clusters/.walkthrough/scene/guide-project && uv run tools/guide/upstream.py reverify --all)
```

**What you should see:** Twelve lines `UF-n <status> <sha7>`. UF-6 shows `needs-review` with a note that the quoted text is gone from `docs/install.md`; the other eleven show `reverified`.

**If you see something else:** `cannot fetch mini` means the local source path in `baseline.yaml` is wrong; more than one `needs-review` means the scene changed.

**Result:**

### Step 3 of 12: Drop the fixed finding (US1)

**Why this step:** A finding that no longer holds must never enter a cluster.

**Needs:** Step 2.

**Run:**

```
(cd specs/009-upstream-finding-clusters/.walkthrough/scene/guide-project && uv run tools/guide/upstream.py record UF-6 --status dropped --note "fixed on the default branch (install doc now says make status)")
```

**What you should see:** `UF-6 dropped`.

**If you see something else:** `cannot move from ...` means step 2 did not leave UF-6 in `needs-review`.

**Result:**

### Step 4 of 12: Export the empty plan (US1)

**Why this step:** The export is what the skill reads before it proposes clusters; it should list the eleven re-verified findings as unassigned and no clusters.

**Needs:** Step 3.

**Run:**

```
(cd specs/009-upstream-finding-clusters/.walkthrough/scene/guide-project && uv run tools/guide/upstream.py plan export --source mini)
```

**What you should see:** YAML with `source: mini`, `cap: 5`, an empty `clusters` list, and an `unassigned` list of eleven entries (UF-1 to UF-12 without UF-6), each with `id`, `kind`, and `summary`.

**If you see something else:** UF-6 in the list means the drop was not saved; an empty list means re-verification did not record `reverified`.

**Result:**

### Step 5 of 12: Try a plan with six clusters (US2)

**Why this step:** The cap of five open clusters per source must hold even when the model or the author asks for more.

**Needs:** Step 4.

**Run:**

```
printf 'sources:\n  - source: mini\n    clusters:\n      - {title: A, rationale: a, findings: [UF-1, UF-2]}\n      - {title: B, rationale: b, findings: [UF-3, UF-4]}\n      - {title: C, rationale: c, findings: [UF-5, UF-7]}\n      - {title: D, rationale: d, findings: [UF-8, UF-9]}\n      - {title: E, rationale: e, findings: [UF-10]}\n      - {title: F, rationale: f, findings: [UF-11, UF-12]}\n' > specs/009-upstream-finding-clusters/.walkthrough/scene/plan6.yaml && (cd specs/009-upstream-finding-clusters/.walkthrough/scene/guide-project && uv run tools/guide/upstream.py plan set ../plan6.yaml; echo "exit=$?")
```

**What you should see:** An `error:` line naming the cap of five open clusters for `mini`, and `exit=2`. The findings file is unchanged.

**If you see something else:** `exit=0` means the cap is not enforced.

**Result:**

### Step 6 of 12: Save a three-cluster plan (US1)

**Why this step:** A valid plan covering all eleven findings is saved, but not yet accepted.

**Needs:** Step 5.

**Run:**

```
printf 'sources:\n  - source: mini\n    clusters:\n      - {title: Deploy and status targets in the docs, rationale: The docs name make targets that do not exist., findings: [UF-1, UF-2, UF-3, UF-4]}\n      - {title: Configuration keys out of date, rationale: Documented keys and defaults differ from the code., findings: [UF-5, UF-7, UF-8]}\n      - {title: Smaller documentation and reference fixes, rationale: Remaining small items., findings: [UF-9, UF-10, UF-11, UF-12]}\n' > specs/009-upstream-finding-clusters/.walkthrough/scene/plan3.yaml && (cd specs/009-upstream-finding-clusters/.walkthrough/scene/guide-project && uv run tools/guide/upstream.py plan set ../plan3.yaml)
```

**What you should see:** The saved plan in the export shape: clusters `UC-1`, `UC-2`, `UC-3` with status `planned` and `accepted: false`, and an empty `unassigned` list.

**If you see something else:** An error about a finding means the ids in the plan do not match the re-verified findings (compare with step 4).

**Result:**

### Step 7 of 12: Drafting is refused before acceptance (US2)

**Why this step:** Nothing may be drafted for a source until the author accepts its plan (FR-009a).

**Needs:** Step 6.

**Run:**

```
(cd specs/009-upstream-finding-clusters/.walkthrough/scene/guide-project && uv run tools/guide/upstream.py draft --cluster UC-1 --offline; echo "exit=$?")
```

**What you should see:** An `error:` line saying UC-1 is not accepted, and `exit=2`. No draft file is written.

**If you see something else:** A printed draft path means acceptance is not enforced.

**Result:**

### Step 8 of 12: Accept the plan and draft one cluster (US1)

**Why this step:** This is the issues path: one draft per cluster, with one checklist item and one invisible marker per finding.

**Needs:** Step 7.

**Run:**

```
(cd specs/009-upstream-finding-clusters/.walkthrough/scene/guide-project && uv run tools/guide/upstream.py plan accept --source mini && uv run tools/guide/upstream.py draft --cluster UC-1 --offline && head -12 .guide/runs/*/drafts/UC-1.md && grep -c '<!-- UF-' .guide/runs/*/drafts/UC-1.md)
```

**What you should see:** The draft path `.guide/runs/<run-id>/drafts/UC-1.md`, then its first lines: `# Deploy and status targets in the docs`, a `## Summary` with the cluster rationale, and checklist items `- [ ] <summary> <!-- UF-n -->`; the final count is `4`. No sanitize errors are printed (the markers are not mistaken for ticket keys).

**If you see something else:** A `pattern` sanitize error on `UF-n` means markers are not exempted; a count other than 4 means a member is missing from the draft.

**Result:**

### Step 9 of 12: Remove an item from the draft and sync it (US1)

**Why this step:** When the author deletes a checklist item while editing, that finding must not be recorded as filed; it goes back to the plan (FR-017a).

**Needs:** Step 8.

**Run:**

```
(cd specs/009-upstream-finding-clusters/.walkthrough/scene/guide-project && sed -i.bak '/<!-- UF-4 -->/d' .guide/runs/*/drafts/UC-1.md && rm .guide/runs/*/drafts/UC-1.md.bak && uv run tools/guide/upstream.py cluster sync UC-1 .guide/runs/*/drafts/UC-1.md && uv run tools/guide/upstream.py plan export --source mini)
```

**What you should see:** `UF-4 returned to the plan`, then an export where UC-1 holds UF-1 to UF-3 and `unassigned` lists UF-4.

**If you see something else:** UF-4 still in UC-1 means the marker comparison failed.

**Result:**

### Step 10 of 12: No brainstorm for a source with drafts in this run (US4)

**Why this step:** A source goes either to issues or to brainstorm documents in one run, never both (FR-011).

**Needs:** Step 9.

**Run:**

```
(cd specs/009-upstream-finding-clusters/.walkthrough/scene/guide-project && uv run tools/guide/upstream.py brainstorm render --target findings/brainstorm --title "Configuration keys" --run-id "$(basename "$(dirname "$(dirname .guide/runs/*/drafts/UC-1.md)")")" UC-2; echo "exit=$?")
```

**What you should see:** An `error:` line saying source `mini` already has an issue draft in this run, and `exit=2`. No file appears under `findings/brainstorm/`.

**If you see something else:** A printed document path means the one-path rule is not enforced.

**Result:**

### Step 11 of 12: Render a brainstorm document on a fresh scene (US3)

**Why this step:** The brainstorm path turns accepted clusters into a spex brainstorm document carrying the re-verified evidence.

**Needs:** Step 1 (the scene is rebuilt here).

**Run:**

```
CC_GUIDE_PLUGIN="$PWD/guide" bash specs/009-upstream-finding-clusters/.walkthrough/scene/setup.sh && (cd specs/009-upstream-finding-clusters/.walkthrough/scene/guide-project && uv run tools/guide/upstream.py reverify --all >/dev/null && uv run tools/guide/upstream.py record UF-6 --status dropped --note "fixed upstream" && uv run tools/guide/upstream.py plan set ../plan3.yaml >/dev/null && uv run tools/guide/upstream.py plan accept --source mini && uv run tools/guide/upstream.py brainstorm render --target findings/brainstorm --title "Documentation drift in minisvc" --offline UC-1 UC-2 UC-3 && head -8 findings/brainstorm/01-documentation-drift-in-minisvc.md && grep -c '<!-- UF-' findings/brainstorm/01-documentation-drift-in-minisvc.md)
```

**What you should see:** `scene ready: ...`, `UF-6 dropped`, the document path `findings/brainstorm/01-documentation-drift-in-minisvc.md`, its header (`# Brainstorm: Documentation drift in minisvc`, `**Date:**`, `**Status:** active`, `## Problem Framing`), and a marker count of `11`.

**If you see something else:** A different file name means the numbering or slug rule differs from the contract; a lower count means findings are missing.

**Result:**

### Step 12 of 12: Record the hand-off (US3)

**Why this step:** Recording sanitizes the document and marks every finding `handed-off` with the document path, so later runs never offer them again (FR-024, FR-025).

**Needs:** Step 11.

**Run:**

```
(cd specs/009-upstream-finding-clusters/.walkthrough/scene/guide-project && uv run tools/guide/upstream.py brainstorm record --offline findings/brainstorm/01-documentation-drift-in-minisvc.md UC-1 UC-2 UC-3 && uv run tools/guide/upstream.py plan export --source mini && grep -c 'status: handed-off' findings/upstream.yaml)
```

**What you should see:** No sanitize errors; the export shows no open clusters, no unassigned findings, and UC-1 to UC-3 under `closed` with `status: handed-off` and `document: findings/brainstorm/01-documentation-drift-in-minisvc.md`; the final count is `14` (eleven findings and three clusters).

**If you see something else:** A sanitize error names the text that blocked the record; a count of 11 means the clusters were not marked.

**Result:**

## Not covered here

- The skill-level flow of `/guide:upstream` (the model proposing clusters, the plan review dialogue, the per-repository path choice, the 15-finding hint, GitHub access detection, speckit-spex detection in preflight, the internal page, and the final report) needs an interactive guide session. The `upstream-clusters` eval case covers the issues path end to end; the brainstorm path is covered by pytest only, because the eval runner does not load speckit-spex.
- Filing a real issue (`gh issue create`) and `cluster record --status filed` are not run, so nothing is posted.
- Long drafts above 60,000 characters and the own-repository link rule for brainstorm targets outside the guide are covered by `make test`, not by this journey.

## Coverage

- US1 (grouped issues): steps 1 to 4, 6, 8, 9.
- US2 (editing the plan): steps 5 and 7 (cap and acceptance); moves and merges go through the same `plan set` used in step 6.
- US3 (brainstorm hand-off): steps 11 and 12.
- US4 (one path per repository): step 10 for the toolkit guard; the interactive path choice is not covered here (see above).

## Results
