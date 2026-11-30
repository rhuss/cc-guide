# Contract: `tools/guide/upstream.py` additions

All commands take `--root DIR` (default `.`), run from the guide project root, and never change the working directory. Exit codes: `0` success, `1` sanitize errors (as today), `2` usage or validation error (`error: ...` on stderr; also an unreadable or unwritable file), `3` a cluster draft is too long even after trimming, `4` an existing-report search could not run.

Cluster ids must look like `UC-<n>` and run ids may hold only letters, digits, `.`, `_`, and `-` (no `..`); anything else is refused (exit `2`) before a file is written.

## Run id

### `runs.py run-id --command upstream --reserve`

Prints the next `<YYYY-MM-DD>-upstream[-<n>]`. With `--reserve` it also skips ids whose `.guide/runs/<id>/` exists and creates that directory, so two upstream runs on one day get different ids (FR-011 is checked per run id). Without `--reserve` the behavior of other commands is unchanged.

## Plan

### `plan export [--source S]`

Prints YAML to stdout:

```yaml
sources:
  - source: starter-kits
    cap: 5
    clusters:            # open clusters only (planned, drafted)
      - {id: UC-1, title: ..., rationale: ..., status: drafted, accepted: true, findings: [UF-3, UF-7], run: 2026-11-30-upstream}
    unassigned:          # derived: reverified or drafted, in no cluster, not excluded
      - {id: UF-14, kind: bug, summary: ...}
    closed:              # filed, handed-off, rejected (read only)
      - {id: UC-0, title: ..., status: filed, filed: https://..., findings: [UF-1]}
    pending_approval:    # approved before cluster plans existed, in no cluster
      - {id: UF-2, kind: doc-drift, summary: ...}
    excluded: [UF-9]
```

`run` appears on an open cluster that was drafted: its draft is `.guide/runs/<run>/drafts/<id>.md`. Without `--source`, every source with open clusters, unassigned findings, or findings pending approval is listed.

### `plan set FILE`

`FILE` holds `sources: [{source, clusters: [...]}]` in the export shape (only `source` and `clusters` are read). For each listed source, the open clusters are replaced by the given ones:

- a cluster without `id` gets the next `UC-<n>`; an `id` must be a string naming an existing open cluster of that source
- every listed finding must be unassigned or a member of an open cluster of that source, with status `reverified` or `drafted` (`approved` only in an unchanged drafted cluster)
- at most five clusters per source; empty clusters are dropped
- every saved open cluster gets `accepted: false`; a cluster whose membership changed returns to `planned`, and the findings of a changed drafted cluster go back to `reverified`
- the whole file is validated (`guidecfg.check_plan`) before it is written; on any problem nothing is written

Prints the saved plan in the export shape.

### `plan exclude ID...` / `plan include ID...`

Exclude removes the findings from their open cluster (reopening it as `plan set` does, and deleting a cluster left empty) and adds them to `excluded`; the excluded findings keep their status. Include removes them from `excluded`. Findings in closed clusters, and members of a cluster with approved findings, cannot be excluded.

### `plan accept --source S`

Sets `accepted: true` on every open cluster of `S`. Fails when `S` has no open clusters, and while `S` has unassigned findings (place them with `plan set` or exclude them first, FR-003).

Every plan edit (`set`, `exclude`, `include`, `accept`) refuses a findings file whose plan does not validate; it never repairs it silently.

Acceptance survives shrinking: a member pruned as `dropped`, `merged`, or `needs-review` leaves its open cluster without resetting `accepted`. New findings wait for the next plan review (FR-010).

## Drafting

### `draft --cluster UC-n [--run-id ID] [--offline] [--related URL]...`

Requires an accepted open cluster whose members are `reverified` or `drafted`. Refused when the source went to brainstorm documents in the same run (FR-011) and when the source already has five issue drafts in this run (SC-001; re-drafting the same cluster does not count twice). Writes `.guide/runs/<run-id>/drafts/UC-n.md` (first line `# <title>`) from `upstream-cluster-issue.md`, or from `upstream-issue.md` when the cluster has one finding; each checklist item carries `<!-- UF-n -->`. Each `--related` URL is named in the summary as a related existing report. Above 60,000 characters the body is re-rendered with quotes replaced by links; still too long: exit `3`, no file. Sets the cluster and its findings to `drafted` and the cluster's `run`, runs sanitize, prints the path, exits `1` on sanitize errors.

`draft ID...` drafts a single finding that is in no cluster; a cluster member is refused (use `draft --cluster`).

### `cluster sync UC-n FILE`

Reads the `<!-- UF-n -->` markers in an edited draft. Members whose marker is gone leave the cluster and return to `reverified` (unassigned); prints `UF-n returned to the plan` per finding. Refused (exit `2`, nothing changed) when the edit removed every item (a rejection: use `cluster record --status rejected`) and when the cluster's findings are already `approved` (file or reject it as approved).

### `cluster record UC-n --status approved|filed|rejected [--filed URL] [--note TEXT]`

Moves the cluster and every member through the finding transitions (`filed` needs `approved` first and `--filed`; `rejected` needs `--note`). Validates before writing.

### `existing --cluster UC-n` / `existing ID...`

Searches the source repository. For a cluster, the keywords take at most three words from the title and fill the rest in turn from the member summaries. Prints `<id> <url> ...`, `<id> none`, or `<id> search-failed` when the search could not run (gh missing, timeout, rate limit, unreadable output); any `search-failed` line makes the exit code `4`.

## Brainstorm

### `brainstorm render [--run-id ID] [--offline] --target DIR --title TEXT UC-a [UC-b ...]`

All clusters must be accepted, open, and of one source; refused when the source went to issues in the same run (FR-011). Writes `DIR/NN-<slug>.md` with `NN` the next free two-digit number among `DIR/[0-9][0-9]-*.md` (01 when none) and `<slug>` from the title (lowercase, hyphens, at most five words). Creates `DIR` when missing. Never overwrites. Prints the path, then sanitizes the rendered text (same own-repository rule as `record`): exit `1` with the problems on stderr when the evidence itself must be rewritten (the document is already written).

### `brainstorm record [--run-id ID] [--offline] DOC UC-a [UC-b ...]`

Runs the full sanitize on `DOC`. Links to the guide's own repository are allowed only when `DOC` is inside the guide project or the guide's own repository; in any other checkout they are errors (FR-024). Errors: exit `1`, nothing recorded. The document must hold the `<!-- UF-n -->` marker of every member of the named clusters, otherwise exit `2` and nothing is recorded (FR-025). Refused when the source went to issues in the same run (FR-011). Otherwise records each cluster and its findings as `handed-off` with `document` (relative to the guide root when inside the guide project or the guide's own repository, otherwise `<checkout directory name>/<path inside the checkout>`; never an absolute path) and `run` (from `--run-id`).

## Record

### `record ID --status S [--filed URL] [--note TEXT]`

Moves one finding through the transitions of data-model.md. `handed-off` is refused (only `brainstorm record` sets it, after sanitize), and so are `drafted`, `approved`, `filed`, and `rejected` for a member of a cluster (use `cluster record`). There is no `--document` option.

## Sanitize

### `sanitize [--offline] FILE...`

Unchanged and strict: a link to the guide's own repository is always an error here, because this command checks public issue drafts. Only `brainstorm render` and `brainstorm record` allow such links, and only for documents inside the guide project or the guide's own repository (FR-024).
