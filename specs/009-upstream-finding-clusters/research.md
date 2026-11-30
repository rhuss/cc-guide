# Research: Clustered upstream reports and brainstorm hand-off

All decisions below resolve open points of the spec's Technical Context. Each lists what was chosen, why, and what else was considered.

## R1. Where the cluster plan lives in the findings file

- **Decision**: Two new top-level keys in `findings/upstream.yaml` next to `findings`: `clusters` (a list of cluster records, each with its member finding ids) and `excluded` (a list of finding ids). Membership is stored only on the cluster (spec FR-005). A file without these keys is a valid file with an empty plan (FR-006).
- **Rationale**: One ledger for finding status and plan keeps the resumability the brainstorm chose approach A for, and the file is already committed with the guide. Keeping membership on the cluster gives one source of truth that validation can check.
- **Alternatives considered**: A separate `findings/clusters.yaml` (two files to keep in sync, two commit points); a `cluster` field on each finding (membership in two places, rejected by the spec review, A8).

## R2. Every writer must preserve the new keys

- **Decision**: Add `guidecfg.load_findings_file(root) -> dict` and `guidecfg.save_findings_file(root, data)` (the header comment carried in `data["header"]`) that read and write the whole document (header comment, `findings`, `clusters`, `excluded`, and any unknown top-level key kept as is). `upstream._load`/`_save` and `runs.findings_add` use them. `guidecfg.load_findings` stays as the findings-only reader.
- **Rationale**: Today both `upstream._save` and `runs.findings_add` rewrite the file as `{"findings": ...}` only. Without this change, the next create or evolve run that collects a finding would silently delete the plan.
- **Alternatives considered**: Patching each writer separately (the next writer added would repeat the bug).

## R3. How the model proposes and the author edits the plan

- **Decision**: An export and set round trip. `upstream.py plan export --source S` prints the source's open plan plus its unassigned findings as YAML; the model (and the author's edits, applied by the model) produce the new plan YAML; `upstream.py plan set FILE` validates and saves it. Small operations get their own subcommands: `plan exclude`, `plan include`, `plan accept`.
- **Rationale**: Move, merge, split, and rename are all "here is the new open plan for this source", so one validated write covers them and keeps the validation in one place (cap, one cluster per finding, eligible statuses, same source). Individual subcommands for each edit would multiply the CLI without adding safety.
- **Alternatives considered**: One subcommand per edit (`move`, `merge`, `split`, `rename`); the model editing `findings/upstream.yaml` directly (bypasses validation, the reason approach B was rejected).

## R4. Enforcing plan acceptance (FR-009a)

- **Decision**: `plan accept --source S` sets `accepted: true` on every open cluster of the source. `plan set` saves open clusters with `accepted: false`, so any edit requires a new acceptance. `draft --cluster` and `brainstorm render` refuse clusters that are not accepted.
- **Rationale**: Acceptance becomes a checked fact rather than a skill instruction, matching how `record` already enforces "no `filed` without `approved`".
- **Alternatives considered**: Acceptance only in the skill text (not enforceable, not visible on resume).

## R5. Cluster identifiers and statuses

- **Decision**: Ids `UC-<n>`, numbered across the file (max + 1); an id is not reused while its cluster exists, and a removed cluster was never published, so its id is free. Statuses `planned`, `drafted`, `filed`, `handed-off`, `rejected`. Open means `planned` or `drafted`; the cap counts open clusters per source (FR-002). An empty open cluster is removed on save. A cluster fully covered by existing reports is removed after its findings are dropped (FR-019).
- **Rationale**: Mirrors the `UF-<n>` convention; never reusing ids keeps filed links and run reports unambiguous.
- **Alternatives considered**: Per-source numbering (ids collide across sources in reports).

## R6. Finding statuses and transitions

- **Decision**: Add `handed-off` (terminal, needs `document`) to `FINDING_STATUSES` and the transitions `reverified -> handed-off` and `drafted -> handed-off`. Add `drafted -> reverified` for a finding returned to the plan by a draft edit (FR-017a) or moved out of a drafted cluster. Cluster records move member findings through the existing transitions (`drafted -> approved -> filed`, `drafted -> rejected`). A finding gains the optional field `document` (path of its brainstorm document).
- **Rationale**: Reuses the existing state machine, keeps "nothing reaches filed without approved" for clustered findings too.
- **Alternatives considered**: Reusing `filed` with a path in `filed` (mixes posted and local outcomes, breaks the internal page and the "nothing posted" report).

## R7. Draft format and removed-item detection (FR-014, FR-017a)

- **Decision**: A new template `upstream-cluster-issue.md` renders summary, a checklist with one item per finding (summary, location links, quote, evidence), the proposal section, and the provenance note. Each checklist item carries an invisible HTML comment marker `<!-- UF-n -->`. `upstream.py cluster sync UC-n FILE` compares the markers in an edited draft with the cluster's drafted members and returns missing findings to the plan (unassigned, status `reverified`). A cluster of one finding uses the existing `upstream-issue.md` template (FR-014).
- **Rationale**: Markers survive the author's edits of surrounding text and are not visible on GitHub, so the maintainer sees a clean checklist while the toolkit can still tell which findings were posted.
- **Alternatives considered**: Visible `UF-n` ids in the issue (internal ids leak into a public issue); diffing the draft text (fragile after edits).

## R8. Long drafts (Edge Cases)

- **Decision**: `draft --cluster` measures the body; above 60,000 characters it re-renders with each quote replaced by its location link; when still above, it exits with status 3 and a message asking for a split. No draft file is left in that case.
- **Rationale**: GitHub's issue body limit is 65,536 characters; 60,000 leaves room for the author's edits.

## R9. Brainstorm documents (FR-020 to FR-026)

- **Decision**: Two steps. `upstream.py brainstorm render --target DIR --title T UC-a [UC-b ...]` writes `DIR/NN-<slug>.md` from a new template `upstream-brainstorm.md` (header with `**Date:**` and `**Status:** active`, Problem Framing and Key Requirements and Open Questions placeholders for the model, and a Proposals section rendered per cluster and finding with location, quote, evidence, proposal). `NN` is the next free two-digit number in `DIR` (no gap fill, never overwrite). `upstream.py brainstorm record DOC UC-a [UC-b ...]` runs the full sanitize with own-repository links allowed, and on success records each cluster and its findings as `handed-off` with `document` set to the path relative to the guide root (inside the guide project or the guide's own repository) or `<checkout directory name>/<path inside the checkout>` for another checkout, never an absolute path, since `mask_local` only masks registered inputs.
- **Rationale**: The skeleton carries the verified evidence deterministically; the model writes only the framing. Sanitize before recording guarantees SC-005.
- **Alternatives considered**: The model writing the whole document (evidence could drift from the re-verified quotes).

## R10. Sanitize options for brainstorm documents (FR-024)

- **Decision**: `sanitize(..., allow_own_repo=True)` skips the `own-repo` problem; everything else (terms, patterns, internal links, secrets, private repositories) stays an error, and unknown visibility stays a warning. The CLI gains `sanitize --allow-own-repo`.
- **Rationale**: A brainstorm document for the guide's own repository naturally links to it; nothing else differs from public drafts because the document may land in a shared repository.

## R11. Detecting speckit-spex and GitHub access

- **Decision**: Preflight passes `--spex true|false` to `deps.sh` (true when the `speckit-spex-brainstorm` skill is exposed in the session) and prints `spex=<present|absent>` on the preflight line. The upstream skill replaces "stop when `gh auth status` fails" with recording `github=yes|no`; without GitHub access it skips the existing-report searches with a note and offers only brainstorm (when `spex=present`) and skip.
- **Rationale**: Same detection-by-exposure mechanism as cc-prose and Excalidraw (spec 004); no new probing.

## R12. Toolkit compatibility for existing guide projects

- **Decision**: The upstream skill checks `uv run tools/guide/upstream.py plan --help`; when it fails (a guide scaffolded before this feature), it offers the toolkit refresh (`scaffold-project.sh --format <format> --toolkit-only <guide>`), which also copies the two new templates, and stops without it. `scaffold-project.sh` adds the new templates to its copy list.
- **Rationale**: Existing guides vendor an older toolkit; mixing a new skill with an old toolkit would write a plan the old writers then drop.

## R13. Tests and evaluation

- **Decision**: pytest for the plan model and validation (`tests/toolkit/test_upstream_plan.py`), extensions of `test_upstream.py` (cluster draft, long-draft trimming, sync, cluster record, brainstorm render and record, sanitize option), `test_guidecfg.py` (plan validation, round trip of unknown keys), `test_runs.py` or the existing findings_add tests (keys preserved), `test_deps.py` (`spex` field). One new eval case `upstream-clusters` (offline rehearsal, 12 findings in one source, all drafts rejected) checks the cap and that every finding ends `rejected` or `dropped`, with a prompt stating GitHub access is available. The brainstorm path is covered end to end by pytest, because the eval runner loads only the guide plugin and the skill must not accept a prompt override of the spex detection.
- **Rationale**: Mirrors how the existing upstream behavior is covered (pytest for the toolkit, eval for the skill's judgment).
