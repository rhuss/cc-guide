# Data Model: Clustered upstream reports and brainstorm hand-off

Extends the findings file of spec 001 (`findings/upstream.yaml`). Everything new is optional, so a file written before this feature stays valid (FR-006).

## Findings file

```yaml
# Upstream findings collected by cc-guide runs; file them with /guide:upstream.
findings:
  - id: UF-3
    source: starter-kits
    kind: doc-drift
    locations: [{ref: "README.md:40-44", quote: "make deploy-all"}]
    summary: README names a make target that no longer exists
    evidence: The Makefile at the pinned commit defines deploy, not deploy-all.
    status: drafted            # existing statuses plus handed-off
    reverified_commit: 0123...
    document: findings/brainstorm/01-install-docs.md   # new, handed-off only
clusters:                      # new
  - id: UC-1
    source: starter-kits
    title: Install documentation lags behind the Makefile
    rationale: All three items stem from the Makefile target rename in v0.4.
    status: drafted            # planned | drafted | filed | handed-off | rejected
    accepted: true             # set by `plan accept`, reset by `plan set` and `plan exclude`
    findings: [UF-3, UF-7, UF-12]
    filed: https://github.com/org/starter-kits/issues/88       # filed only
    document: findings/brainstorm/01-install-docs.md  # handed-off only
    note: reason text           # rejected (required), optional otherwise
excluded: [UF-9]               # new: findings the author took out of clustering
```

## Entities

### Finding (extended)

| Field | Change | Rule |
|---|---|---|
| `status` | gains `handed-off` | terminal, like `filed` and `rejected` |
| `document` | new, optional | required when `status: handed-off`; path of the brainstorm document |

Transitions (existing ones unchanged; additions in bold):

- `reverified -> drafted | dropped | merged | needs-review | `**`handed-off`**
- `drafted -> approved | rejected | drafted | needs-review | `**`reverified`**` | `**`handed-off`**
- `approved -> filed | rejected`

`drafted -> reverified` is used when a finding leaves a drafted cluster (a plan edit or a draft edit that removed it, FR-017a).

### Cluster (new)

| Field | Type | Rule |
|---|---|---|
| `id` | `UC-<n>` | unique in the file; not reused while the cluster exists |
| `source` | source id | must be a source of the baseline; every member finding has the same source |
| `title` | string | non-empty; becomes the issue title or document section heading |
| `rationale` | string | non-empty, one line |
| `status` | enum | `planned`, `drafted`, `filed`, `handed-off`, `rejected` |
| `accepted` | bool | open clusters only; `draft --cluster` and `brainstorm render` need `true`. Set by `plan accept`; reset by every membership change made through `plan set` or `plan exclude`. A cluster that only shrinks (a member pruned as `dropped`, `merged`, or `needs-review`) keeps its acceptance; findings that arrive later wait for the next plan review (FR-010) and do not block the current run |
| `findings` | list of `UF-<n>` | non-empty, known ids, each id in at most one cluster across the file |
| `filed` | URL | required when `status: filed` |
| `document` | path | required when `status: handed-off` |
| `note` | string | required when `status: rejected` |
| `run` | run id | set by `draft --cluster` and `brainstorm record`; used to refuse mixing issues and brainstorm for one source in one run (FR-011) |

Open clusters are `planned` and `drafted`. At most five open clusters per source (FR-002).

Cluster transitions:

```text
planned --draft--> drafted --record approved+filed--> filed
   |                  |--record rejected-----------> rejected
   |                  |--plan set (edited)---------> planned
   |--brainstorm record-----------------------------> handed-off
drafted --brainstorm record--> handed-off
any open cluster left empty, or fully covered by existing reports --> removed
```

Recording a cluster moves its findings in the same step: `approved` moves drafted members to `approved`; `filed` (needs `approved` first) moves them to `filed` with the URL; `rejected` moves them to `rejected` with the note; `handed-off` moves them to `handed-off` with the document path.

### Excluded findings (new)

A list of finding ids. An excluded id must be a known finding and must not be a member of any cluster. Excluded findings keep their status and are not reported as unassigned. `plan include` removes an id from the list.

### Unassigned findings (derived, not stored)

Findings with status `reverified` (or `drafted` without a drafted cluster, after a crash) that are in no cluster and not excluded. `plan export` lists them per source so the next plan review places them (FR-010, FR-017a).

### Brainstorm document (new, a file, not stored in the findings file)

A Markdown file `NN-<slug>.md` in a `brainstorm/` directory (a spec-kit checkout) or in `findings/brainstorm/` of the guide project. Layout: `# Brainstorm: <title>`, `**Date:**`, `**Status:** active`, then `## Problem Framing`, `## Proposals` (one `###` per cluster, one item per finding with location, quote, evidence, proposed change), `## Key Requirements`, `## Open Questions`. Its path is recorded on its clusters and findings.

## Validation (guidecfg, FR-007)

`check_plan(data, sources)` returns problems for:

- a cluster id not matching `UC-<n>`, or a duplicate id
- an unknown status, an empty `findings` list, an unknown finding id
- a finding id in more than one cluster
- a member finding whose source differs from the cluster's source
- more than five open clusters for one source
- `filed` without `filed`, `handed-off` without `document`, `rejected` without `note`
- an excluded id that is unknown or also a cluster member
- a finding with `status: handed-off` and no `document`

`check_finding` accepts the new optional field `document`.
