# Contract: preflight field and the upstream skill flow

## Preflight (`guide/scripts/deps.sh`, `guide/skills/preflight/SKILL.md`)

- New argument `--spex true|false` (default `false`): `true` when the `speckit-spex-brainstorm` skill is exposed in the session.
- The JSON record gains `"spex": <bool>`.
- The preflight line gains `spex=<present|absent>` after `prose=`.
- Preflight never stops for spex (it is optional for every command).

## `/guide:upstream` skill flow (`guide/skills/upstream/SKILL.md`)

1. Preflight; `github=yes` when `gh auth status` succeeds, else `github=no` (no stop). Toolkit check: `uv run tools/guide/upstream.py plan --help`; on failure offer the toolkit refresh and stop without it.
2. Re-verify (unchanged).
3. Dedupe (unchanged); with `github=yes`, per-finding existing-report search before clustering (unchanged behavior, author confirms each match).
4. Cluster: for each source, `plan export`, propose clusters (root cause or area, at most five, catch-all for the smallest), `plan set`. With `--finding`, move unselected members of affected clusters into a new open cluster before drafting.
5. Plan review per source: show clusters (title, rationale, member summaries), apply edits through `plan set`, `plan exclude`, `plan include`; on the author's acceptance `plan accept`.
6. Path per source: offer `issues` (only with `github=yes`), `brainstorm` (only with `spex=present`), `skip`; note the brainstorm path when the open clusters hold more than 15 findings and it is offered; when neither is available only `skip`, with the reason.
7. Issues: per cluster `existing --cluster` (author confirms; covered findings `record --status dropped`, a fully covered cluster disappears), `draft --cluster`, fill the proposal, sanitize, show the full draft, approve/edit/reject; after an edit `cluster sync`; approve: `cluster record --status approved`, `gh issue create`, `cluster record --status filed --filed URL`. `--pr` only for clusters whose findings are all `doc-drift`, `stale-reference`, or `dead-config`, one pull request per cluster.
8. Brainstorm: propose the cluster-to-document split; ask for the target (default: the guide's own repository's `brainstorm/` when it holds `.specify/`, else `findings/brainstorm/`; or a local checkout path the author names that holds `.specify/`); per document `brainstorm render`, write Problem Framing, Key Requirements, Open Questions, `brainstorm record`. Commit documents in the guide project or the guide's own repository with the findings file; never commit in another checkout.
9. Internal page (unchanged mechanism): filed cluster issues with title, URL, and member findings; hand-offs with the document path.
10. Report: per source the path, each cluster with status and URL or document path, each finding's final status, and the confirmation that nothing was posted without approval.
