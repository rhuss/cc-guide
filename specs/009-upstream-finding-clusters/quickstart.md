# Quickstart: validate clustered upstream reports

## Prerequisites

- This checkout, `uv`, `git`, `jq`; `gh` only for the optional live run.
- `make test` passes before the change.

## 1. Toolkit tests

```bash
make test
```

Expected: the new tests in `tests/toolkit/test_upstream_plan.py` and the extended `test_upstream.py`, `test_guidecfg.py`, `test_runs.py`, `test_deps.py` pass, among them:

- a plan with six open clusters for one source is rejected; five pass (FR-002, FR-007)
- `runs.findings_add` keeps `clusters` and `excluded` (research R2)
- `draft --cluster` refuses an unaccepted cluster (FR-009a) and writes one draft with one `<!-- UF-n -->` marker per member (FR-014)
- `cluster sync` returns a finding whose marker was removed (FR-017a)
- `cluster record --status filed` without `approved` fails; after `approved` it marks every drafted member filed (FR-017)
- `brainstorm render` picks the next free number and never overwrites (FR-023); `brainstorm record` refuses a document with a confidential term and records `handed-off` otherwise (FR-024, FR-025)
- a draft above 60,000 characters is trimmed to links, and exit 3 when still too long (Edge Cases)

## 2. Manual walk through on a fixture guide

Use the fixture guide the toolkit tests render (`tests/toolkit/conftest.py`, `render_fixture_guide`) or any scratch guide with re-verified findings for one source:

```bash
uv run tools/guide/upstream.py plan export --source mini          # unassigned findings listed
# write plan.yaml with two clusters covering all unassigned findings
uv run tools/guide/upstream.py plan set plan.yaml                 # saved, accepted: false
uv run tools/guide/upstream.py draft --cluster UC-1               # exit 2: not accepted
uv run tools/guide/upstream.py plan accept --source mini
uv run tools/guide/upstream.py draft --cluster UC-1 --offline     # issues path: prints the draft path
```

The brainstorm path is the other choice for a source, never mixed with issues in one run (FR-011). On a fresh copy of the fixture guide, after the same `plan set` and `plan accept`:

```bash
uv run tools/guide/upstream.py brainstorm render --target findings/brainstorm --title "Install docs" UC-1 UC-2
uv run tools/guide/upstream.py brainstorm record --offline findings/brainstorm/01-install-docs.md UC-1 UC-2
uv run tools/guide/upstream.py plan export --source mini          # UC-1 and UC-2 closed as handed-off
```

## 3. Evaluation cases

```bash
claude plugin eval eval.yaml --case upstream-clusters
```

Expected: `upstream-clusters` ends with at most five clusters and every finding `rejected` or `dropped`. Nothing is posted (offline rehearsal). The brainstorm path is covered by pytest only (the eval runner does not load speckit-spex).

## 4. Adapter smoke test

```bash
make test-adapters
```

Expected: unchanged. The scaffolded templates are checked by `tests/toolkit/test_scaffold_project.py` in step 1 (`tools/guide/templates/upstream-cluster-issue.md` and `upstream-brainstorm.md`).
