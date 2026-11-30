---
name: upstream
description: Report problems found in a guide's sources back to their owners. Re-verifies every collected finding against the current default branch, merges duplicates, groups each source repository's findings into a cluster plan of at most five clusters that the author edits and accepts, then per repository either files one issue per cluster (each draft sanitized, shown in full, and filed only after approval), writes spec-kit brainstorm documents (only when speckit-spex is available), or skips; optionally prepares one change proposal from a fork per cluster of mechanical documentation fixes. Use for /guide:upstream.
argument-hint: "[--finding UF-N]... [--pr] [--dir PATH]"
user-invocable: false
allowed-tools: ["Bash", "Read", "Write", "Edit", "AskUserQuestion"]
---

# /guide:upstream

Findings live in `findings/upstream.yaml` (collected by create, evolve, and validate). This skill turns them into upstream reports. **Nothing is posted without the author's explicit approval of the exact text** (FR-033, SC-006). Run every command from the guide project root; never `cd` into `.guide/cache/`.

The findings of each source repository are grouped into a **cluster plan** before anything is drafted: at most five open clusters per repository, each with a title, a one-line rationale, and its member findings. The plan is saved in `findings/upstream.yaml`, so an interrupted or later run continues from it, and the author edits and accepts it before anything is drafted or written. Then the author picks exactly one **path per repository** for the run:

| Path | Offered when | Result |
|---|---|---|
| issues | GitHub access (`gh auth status` succeeds) | one issue draft per cluster, each approved on its own |
| brainstorm | speckit-spex is available in the session (`spex=present` in the preflight) | local spec-kit brainstorm documents, nothing posted |
| skip | always | nothing changes; the plan and statuses stay for the next run |

## Arguments

| Argument | Meaning |
|---|---|
| `--finding UF-N` | Repeatable; limit to these findings. Default: all with status `collected`, `needs-review`, `reverified`, or `drafted` |
| `--pr` | Offer change proposals (pull requests from a fork) for clusters made up entirely of mechanical documentation fixes |

## 1. Preflight

The `/guide:upstream` command runs `guide:preflight` with `upstream`. When its result is not already in this conversation (the skill was invoked directly, as it is on harnesses with no command layer), invoke `guide:preflight` with `upstream` and `--dir` now; stop when it stops. Note `spex=present|absent` from its result.

1. GitHub access (FR-012a): run `gh auth status`. Record `github=yes` when it succeeds, `github=no` otherwise. Do not stop: without GitHub access the issues path and the existing-report searches are not available, brainstorm (when `spex=present`) and skip still are. Say once that the author can run `! gh auth login` to enable the issues path.
2. Toolkit check: `uv run tools/guide/upstream.py plan --help`. When it fails, the guide project vendors a toolkit from before cluster plans, which would drop the plan. Offer the toolkit refresh `bash "$PLUGIN/scripts/scaffold-project.sh" --format <format from guide.yaml> --toolkit-only <guide project>` (it also copies the cluster and brainstorm templates), run it only when the author agrees, and stop without it.
3. Get a fresh run id with `uv run tools/guide/runs.py run-id --command upstream --reserve` (it creates `.guide/runs/<run-id>/`, so a second run on the same day gets its own id) and keep it for the whole run.

## 2. Re-verify (FR-032)

1. Mechanical: `uv run tools/guide/upstream.py reverify <ids>` (or `--all`). It fetches each source's default-branch head and searches every location's quote there, tolerating moved lines. Each line of output is `UF-n <status> <sha7>[: note]`.
2. Semantic, for every finding (not only `needs-review`): open the cited files at the reverified commit (for an ordinary source `git -C .guide/cache/<id>.git show <sha>:<path>`; for an embedded guide's `self` source the snapshot printed by `uv run tools/guide/fetch.py where self --commit <sha>`; `uv run tools/guide/fetch.py where <id>` prints where each source is read) and decide whether the problem still holds. Test behavior claims empirically where you can (a ten-line Makefile, a one-line script) instead of trusting a reading; two of four candidates in the SAW run did not hold.
   - Still holds, text unchanged: keep `reverified`.
   - Still holds, but the text moved or changed: update the finding's `locations` (`ref` and `quote`) in `findings/upstream.yaml` and run `reverify` again.
   - No longer holds (fixed, intentional, or wrong): `uv run tools/guide/upstream.py record UF-n --status dropped --note "<why, with the commit>"`.

A finding that is dropped, merged, or sent back to `needs-review` leaves its open cluster automatically; a cluster left empty disappears.

## 3. Duplicates and existing reports (FR-036, FR-019)

1. `uv run tools/guide/upstream.py dedupe` merges findings with the same source and overlapping locations.
2. With `github=yes`: `uv run tools/guide/upstream.py existing <ids>` searches the source repository's issues for each finding that is not yet in a cluster. For each match, show it to the author and ask whether it covers the finding. When it does, do not draft a duplicate: `record UF-n --status dropped --note "covered by existing report <url>"`, and link that URL from the guide's internal part (step 9). A line `UF-n search-failed` (exit 4) means the search could not run (rate limit, timeout, gh error): no match was ruled out. Tell the author which findings were not searched and ask whether to retry later or continue without the search for them.
3. With `github=no`: skip the search and say so in one line ("existing-report search skipped: no GitHub access").

## 4. Cluster plan (FR-001 to FR-006, FR-010)

For each source with findings to report, run `uv run tools/guide/upstream.py plan export --source <id>`. It prints the open clusters (`planned`, `drafted`), the `unassigned` findings (re-verified, in no cluster, not excluded), the `closed` clusters (filed, handed-off, rejected; read only), the `pending_approval` findings, and the `excluded` findings.

- **Pending approval first** (`pending_approval`: findings left `approved` without a cluster by a single-finding filing that was interrupted before cluster plans existed): they are never clustered. Resolve each before the plan review. Ask the author (and, with `github=yes`, look in the repository) whether its issue exists; if it does, run `uv run tools/guide/upstream.py record UF-n --status filed --filed <issue URL>`. If not, show its earlier draft (`.guide/runs/*/drafts/UF-n.md`) in full again and ask: approve files it with `gh issue create` (title taken from the draft file as in step 7.5, only with `github=yes`) and then `record UF-n --status filed --filed <URL>`; reject runs `record UF-n --status rejected --note "<reason>"`; without an answer it stays pending for the next run.

- **No open clusters yet**: propose clusters for the unassigned findings.
  - Group by shared root cause or area (one renamed Makefile target, one outdated install page, one configuration file), not by finding kind alone.
  - Give each cluster a short title (it becomes the issue title) and a one-line rationale that says why its findings belong together.
  - At most five open clusters per source. When there are more natural groups, combine the smallest into one catch-all cluster titled "Smaller documentation and reference fixes".
  - Every finding goes into exactly one cluster; never drop a finding to meet the cap. With one to five findings, one cluster per finding is fine; never invent groups to reach a minimum.
- **A saved plan exists** (an interrupted or earlier run): do not regroup. Keep the clusters as they are and propose each unassigned finding (new since the last run, returned by a draft edit, or brought back with `plan include`) into an open cluster or, while under the cap, a new cluster. The author confirms in step 5.
- Write the plan to `.guide/runs/<run-id>/plan-<source>.yaml` in the export shape (`sources: [{source, clusters: [{id, title, rationale, findings}]}]`, `id` only for existing clusters) and run `uv run tools/guide/upstream.py plan set .guide/runs/<run-id>/plan-<source>.yaml`. It validates the whole plan (cap, one cluster per finding, same source, eligible statuses) and writes nothing on an error; fix the plan and run it again.
- **`--finding UF-N`**: only clusters that contain a selected finding are drafted or handed off, and only with the selected findings. Before drafting or writing a brainstorm document, move the unselected members of such a cluster into a new open cluster with `plan set` (so filing, rejecting, or handing off never touches them); when that would break the cap, ask the author which existing open cluster takes them. Clusters without a selected finding stay as they are on both paths.

## 5. Plan review (FR-008, FR-009, FR-009a)

For each source, show the plan before anything is drafted: per cluster its id, title, rationale, status (on a resumed run `planned` or `drafted`, with closed clusters listed as done with their URL or document path), and its member findings with their summaries; then the unassigned and excluded findings.

The author can change the plan, within five open clusters per source:
- move a finding to another cluster, rename, merge, or split clusters: write the changed plan and run `plan set` again;
- exclude a finding (it keeps its status and is not proposed again): `uv run tools/guide/upstream.py plan exclude UF-n`;
- bring an excluded finding back: `uv run tools/guide/upstream.py plan include UF-n`, then place it with `plan set`.

A sixth open cluster is refused (`plan set` names the cap); tell the author and keep the plan as it was. Every change saved with `plan set` (and every `plan exclude`) resets the acceptance. A cluster that only shrinks, because a member was dropped, merged, or sent back to review (for example covered by an existing report in step 7.1), keeps its acceptance; findings that arrive during the run (new, or returned by a draft edit) wait for the next plan review (FR-010) and do not block drafting the accepted clusters in this run.

Then ask the author explicitly to accept the plan of this source, even when nothing changed. Only on acceptance run `uv run tools/guide/upstream.py plan accept --source <id>`. It refuses (exit 2) while the source has unassigned findings: place each with `plan set` or exclude it first. Nothing is drafted or written for a source before its plan is accepted (`draft --cluster` and `brainstorm render` refuse unaccepted clusters). Choosing skip (step 6) needs no acceptance.

## 6. Path per repository (FR-011 to FR-013)

For each source, ask the author for exactly one path for this run:
- **issues**: offered only with `github=yes`.
- **brainstorm**: offered only with `spex=present`.
- **skip**: always offered.

When the open clusters of the source hold more than 15 findings and brainstorm is offered, add one line: "This repository has <n> findings in its clusters; each issue would carry a long checklist, so the brainstorm path may fit better." Never pick a path on the author's behalf. When neither issues nor brainstorm is available, offer only skip and say why (no GitHub access and speckit-spex not available).

A source's findings never go partly to issues and partly to brainstorm documents in one run; the toolkit refuses a mix. Skip changes nothing: the plan and every status stay, and the source appears again in the next run.

## 7. Issues path (FR-014 to FR-019, FR-033 to FR-035)

Work through the open clusters of the source one at a time:

0. Resume an interrupted filing first: a `drafted` cluster whose findings are already `approved` was approved but not recorded as filed. Its draft is in the directory of the run that drafted it, `.guide/runs/<run>/drafts/UC-n.md` with `run` from `plan export`, not under this run's id; use that file wherever the steps below name the draft. Ask the author (and, with `github=yes`, look in the repository) whether its issue exists. If it does, run `uv run tools/guide/upstream.py cluster record UC-n --status filed --filed <issue URL>`; if not, show its draft again and continue with step 5 (approve files it, reject records the reason).
1. Existing reports (with `github=yes`): `uv run tools/guide/upstream.py existing --cluster UC-n` (`UC-n search-failed`, exit 4: the search could not run; say so and ask whether to retry or draft without it). Show each match and ask the author whether it covers some or all of the cluster's findings. For each covered finding run `record UF-n --status dropped --note "covered by existing report <url>"` (a finding that is already `drafted` from an earlier run goes `record UF-n --status reverified` first); the cluster shrinks, and a cluster whose findings are all covered disappears. A partly covered cluster is drafted with `--related <url>`, which names the existing report in the summary.
2. Draft: `uv run tools/guide/upstream.py draft --run-id <run-id> --cluster UC-n [--related <url>]...` writes `.guide/runs/<run-id>/drafts/UC-n.md` (first line `# <cluster title>`, then a summary, a checklist with one item per finding, its links to the cited lines on the default branch at the re-verified commit, and its evidence, the proposal, and the provenance note) and sanitizes it. A cluster of one finding reads as an ordinary single-problem issue without a checklist. Exit 2 names the reason: a cluster that is not accepted goes back to step 5; one with `approved` findings is an interrupted filing (item 0); a source that already has five issue drafts in this run waits for a later run. Exit 3: the draft is too long even with quotes cut to links; ask the author to split the cluster (step 5) and accept again.
3. Fill the proposal section with concrete suggestions where it holds the placeholder. A `naming-ux` item is a proposal for discussion, never a change request; its paragraph says so. Keep each `<!-- UF-n -->` marker: the markers are invisible on GitHub and tell the toolkit which findings are in the draft.
4. After filling the proposal, and again after every later edit, run `uv run tools/guide/upstream.py sanitize .guide/runs/<run-id>/drafts/UC-n.md` (the check in `draft` saw only the generated text). When it reports an error-level problem (a confidential term or pattern such as a ticket key, a link into the internal part, a link to a private repository, the guide's own repository), rewrite the draft without it and run it again until it passes. Never ask for approval of a draft whose latest sanitize run did not pass. Warnings (repository visibility unknown) need the author's look.
5. Show the **full** title and body exactly as they would be posted, the target repository, and whether it is public. Ask: approve, edit, or reject. Never batch approvals: each cluster draft gets its own explicit approval.
   - Edit: apply the author's changes. When the edit removed items, run `uv run tools/guide/upstream.py cluster sync UC-n .guide/runs/<run-id>/drafts/UC-n.md`; it prints `UF-n returned to the plan` for each finding whose marker is gone (proposed again at the next plan review). It refuses (exit 2) when the edit removed every item (that is a rejection: ask for the reason and reject) and when the cluster was already approved (an interrupted filing is filed or rejected as approved). Sanitize again and show the draft again.
   - Reject: `uv run tools/guide/upstream.py cluster record UC-n --status rejected --note "<author's reason>"` (every finding in the draft becomes `rejected`).
   - Approve: `uv run tools/guide/upstream.py cluster record UC-n --status approved`, then file it:

     ```bash
     gh issue create --repo <owner>/<name> --title "$(head -n 1 .guide/runs/<run-id>/drafts/UC-n.md | sed 's/^# //')" --body-file <body file without the title line>
     ```

     Take the title from the draft file as shown, never typed inline: a title with backticks or `$` inside double quotes would run as a command and change the posted text.

     and `uv run tools/guide/upstream.py cluster record UC-n --status filed --filed <issue URL>` (every finding in the draft becomes `filed` with that URL; findings outside the draft do not change).

### Change proposals (`--pr`, FR-018)

Offer a pull request only for a cluster whose findings are all `doc-drift`, `stale-reference`, or `dead-config`; `missing-doc`, `bug`, and `naming-ux` clusters are filed as issues only. One pull request per cluster. Each outward step is shown and approved on its own:
1. Fork: `gh repo fork <owner>/<name> --clone=false` (approve).
2. Clone the fork into `.guide/runs/<run-id>/pr-<UC-n>/` (local, outside the cache), create branch `docs/<short-slug>`, make the minimal change for every finding in the cluster, commit with the trailer `Assisted-By: 🤖 Claude Code`.
3. Show the full diff and the pull request title and body (the cluster draft, sanitized). On approval, push the branch to the fork and run `gh pr create --repo <owner>/<name> --head <fork-owner>:<branch> --title "$(head -n 1 <draft file> | sed 's/^# //')" --body-file <file>`.
4. Record it like an issue: `cluster record UC-n --status approved`, then `cluster record UC-n --status filed --filed <pull request URL>`.

## 8. Brainstorm path (FR-020 to FR-026)

Nothing on this path posts, pushes, forks, or creates anything outside the local file system.

1. Target: right after the author chooses brainstorm, ask where the documents go. Default: the `brainstorm/` directory of the guide's own repository (the `self` source, for example an embedded guide's host repository) when that repository holds `.specify/`, else the guide project's `findings/brainstorm/`. The author may name a local checkout of the source instead; use its `brainstorm/` only when it holds `.specify/`, otherwise use `findings/brainstorm/` and say so.
2. Split: propose how the accepted clusters map to documents (with `--finding`, only the clusters that hold a selected finding, after the step 4 split). A large or independent cluster gets its own document; small clusters share one "small fixes" document. The author changes the split before any document is written.
3. Per document: `uv run tools/guide/upstream.py brainstorm render --run-id <run-id> [--offline] --target <dir> --title "<title>" UC-a [UC-b ...]` (`--offline` with `github=no`). It writes `<dir>/NN-<slug>.md` with the next free number (never overwriting) in the spex brainstorm layout: title, date, `**Status:** active`, and a Proposals section that lists every finding, grouped by cluster, with its location links, its quote at the re-verified commit, its evidence, and its proposed change. It prints the document path and then sanitizes the rendered text: exit 1 means the evidence itself carries a confidential term, internal link, private-repository link, or secret, and the document is already on disk, so rewrite it without the flagged text before anything else. When the run stops before `brainstorm record` passes for a document (the author skips, or the toolkit refuses), delete that document and say so in the report; a rendered but unrecorded document never stays behind.
4. Replace the placeholders of Problem Framing, Key Requirements, and Open Questions with text drawn from the findings. Do not change the evidence in Proposals, and keep every finding's `<!-- UF-n -->` marker: `brainstorm record` hands off only findings whose marker is in the document.
5. `uv run tools/guide/upstream.py brainstorm record --run-id <run-id> [--offline] <document> UC-a [UC-b ...]` (`--offline` with `github=no`). It runs the full sanitize (links to the guide's own repository are allowed only in a document inside the guide project or the guide's own repository; in another checkout they are errors, FR-024) and checks that the document holds every finding's marker; only when both pass, it records each cluster and finding as `handed-off` with the document path. On sanitize errors (exit 1), rewrite the document without the flagged text and run `brainstorm record` again until it passes. Show warnings (for example, repository visibility unknown without GitHub access) to the author; they do not block.
6. Commit rules: documents inside the guide project or the guide's own repository are committed together with `findings/upstream.yaml` (step 9). Never commit in another checkout; the report names the document there for the author.

## 9. Link from the guide and commit (FR-028, FR-036)

When the guide has an internal part, add or update an internal page section listing the filed cluster issues (cluster title, issue URL, and the summaries of its member findings), each cited with a source block entry `url:<issue url>`, and the hand-offs with their document path only. Run `make check` and commit `findings/upstream.yaml`, the page, and any brainstorm documents in the guide project or the guide's own repository (`docs(guide): record upstream reports`). Without an internal part, commit `findings/upstream.yaml` and those documents.

## 10. Report (FR-027)

Per source repository, list:
- the chosen path (issues, brainstorm, skip, or skip because no path was available, with the reason);
- each cluster with its status and its issue URL or document path;
- each finding's final status: filed (URL), handed off (document), rejected, dropped (reason), excluded, returned to the plan (unassigned), or still planned or drafted (an interrupted approval).

For documents in `findings/brainstorm/`, say how to move one into a spec-kit project: copy it into that project's `brainstorm/` directory with the next free number and pick it up with `/speckit-specify`. Confirm that nothing was posted without approval.

## Rules

- Post nothing, fork nothing, push nothing without the author's explicit approval of that exact action and text.
- Public drafts and brainstorm documents never contain ticket keys, customer names, internal links, links to private repositories, or secrets.
- At most five open clusters per source; never drop a finding to meet the cap.
- One path per source per run: issues, brainstorm, or skip, never a mix.
- No em dash or en dash characters in drafts, documents, or anything you write.
