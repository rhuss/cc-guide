# Brainstorm: Clustered upstream reports and brainstorm hand-off

**Date:** 2026-11-30
**Status:** active

## Problem Framing

`/guide:upstream` turns every collected finding into its own issue draft, each with its own approval. That is right in spirit (nothing is posted without approval of the exact text), but real guide runs collect far more findings than anyone wants to file one by one: cc-rosa-guide holds 86 findings (39 doc-drift, 31 bug), agentic-starter-kits-guide 72 across four source repositories (starter-kits 58, claw-installer 6, openclaw 5, openshell 3), debaser 25. `upstream.py dedupe` only merges findings with overlapping locations, so it barely reduces the count. The result is either a flood of small issues on the source repository or an author who gives up on filing.

Success: per source repository, the author files at most five well-grouped issues (or none), each readable by a maintainer as one coherent problem with a checklist of concrete items. When speckit-spex is available, the author can instead hand the findings to a spec-kit workflow as local brainstorm documents, without any GitHub issue, so someone can pick them up later with `/speckit-specify`.

Anti-goals:
- Weakening the approval rule: every issue is still shown in full and approved on its own; nothing is posted in bulk.
- Losing findings: clustering never silently drops a finding to meet the cap.
- Mixing paths: a repository's findings go either to issues or to brainstorm documents in one run, never split across both.
- Pushing the brainstorm option on authors who do not use spex: it is an option, offered only when speckit-spex is detected.

## Approaches Considered

### A: Model clusters, clusters persisted in the findings file (chosen)
The model reads the re-verified findings of one repository and proposes clusters. Clusters are stored in `findings/upstream.yaml` (cluster id, title, rationale; each finding points to its cluster). Toolkit commands work on clusters: `draft` writes one issue per cluster with the finding checklist; a new command writes a brainstorm skeleton with each finding's evidence; both go through `sanitize`. The model fills the framing and proposals.
- Pros: long runs are resumable; the author's cluster edits survive re-runs; status lives in one ledger; existing sanitize, provenance, and record tooling still applies.
- Cons: most work; schema change (cluster records, a new finding status) with `guidecfg` validation, tests, and eval cases to update.

### B: Model clusters in the session, nothing persisted
The skill prompt clusters, writes drafts and brainstorm documents directly, and records per-finding status afterwards.
- Pros: small change, mostly `SKILL.md`.
- Cons: an interrupted run loses clusters and edits; issue drafts no longer come from the script, so the provenance note and sanitize become steps the model has to remember, a regression from today's guarantee.

### C: Script clusters by heuristic, model refines
`upstream.py` pre-groups by path area and kind; the model merges and renames.
- Pros: deterministic starting point.
- Cons: path proximity is a poor proxy for a shared root cause (one renamed Makefile target shows up in README, docs, and scripts); the model would redo most of the grouping.

## Decision

Approach A. The findings file is already the ledger for finding status, real runs are large enough to get interrupted, and keeping drafting and sanitizing in the toolkit preserves today's provenance and public-repository guarantees.

## Key Requirements

Flow (per run):
1. Re-verify and dedupe as today.
2. Cluster each source repository's findings into **at most five clusters per repository** (user's cap). Clusters group by shared root cause or area, not by finding kind alone (one cause often yields both doc-drift and bug findings).
3. Show the cluster plan per repository: cluster title, member findings, a one-line rationale. The author can move findings between clusters, remove findings, rename, merge, or split before anything is drafted.
4. Per repository, the author chooses exactly one path (user: brainstorming and issue creation are not mixed):
   - **Issues**: one issue per cluster, at most five. Each issue has a short summary and a checklist of findings with evidence links (default-branch lines). Full text shown, approved one issue at a time, as today.
   - **Brainstorm**: offered only when speckit-spex is available (user). Clusters become one or more brainstorm documents (user: it can be multiple documents). The author sees the proposed cluster-to-document split and can adjust it before anything is written.
   - **Skip**: findings stay collected for a later run.
5. Status: issue-filed findings get `filed` as today; findings written into a brainstorm get a new hand-off status with the document path, so later runs do not offer them again.

Brainstorm path:
- Offered for every source, including third-party repositories (user); the purpose is a document someone can pick up later (for example from a detached specs repository) and take straight into `/speckit-specify`.
- Document follows the spex brainstorm format: problem framing, findings grouped by theme, key requirements, open questions; each finding keeps its evidence (quote at the re-verified commit) and proposed change.

Proposals that are my call, not stated by the user (each with reason):
- Clustering cap overflow: when a repository has more than five natural clusters, the smallest ones fold into one catch-all cluster ("Smaller documentation and reference fixes"), so the cap holds without dropping findings.
- One approval per issue, not per finding, since the issue text is what gets posted.
- `naming-ux` findings stay proposals (never change requests); a cluster containing one says so, consistent with today's rule.
- Document split: one brainstorm document per cluster that is large or independent enough to be its own spec; small clusters combine into one "small fixes" document, to avoid a series of tiny specs.
- Detection: speckit-spex availability joins the companion capability check in `guide:preflight` (alongside superpowers, cc-prose, Excalidraw), reusing the existing detection-by-exposure mechanism.
- Location: when the source has a local checkout with `.specify/`, write into its `brainstorm/` with the next free number; otherwise write into the guide project under `findings/brainstorm/<source>-NN-<slug>.md` and report where to copy it.
- Sanitize brainstorm documents too (confidential terms, internal links), since they may land in a shared or public repository even though nothing is posted.
- Suggest (not choose) the brainstorm path in the plan when a repository has more than about 15 findings, since an issue with a 12+ item checklist is a heavy single approval. The threshold is mine.

Constraints from the project:
- Nothing posted, forked, or pushed without explicit approval of the exact action and text.
- Public drafts never contain ticket keys, customer names, internal links, or links to private repositories.
- Scripts run from the guide project root and touch `.guide/cache/` only through `git -C`.
- No em dash or en dash characters in drafts, documents, or code.

## Open Questions
- Schema shape: a top-level `clusters` list in `findings/upstream.yaml` with findings referencing a cluster id, or cluster membership stored on the cluster; how `guidecfg` validates it and how older findings files without clusters load.
- Name of the hand-off status (for example `handed-off` or `brainstormed`) and whether it carries the document path in `note` or a dedicated field.
- How `--pr` (change proposals from a fork) fits clusters: one pull request per cluster of mechanical fixes, or still per finding.
- Whether a repository's existing open issues (`upstream.py existing`) are matched per finding, per cluster, or both, and what happens when an existing issue covers part of a cluster.
- How `--finding UF-N` filtering interacts with clusters (draft only the clusters that contain the selected findings, or re-cluster the selection).
- What the guide's internal page (step 6) lists for brainstorm hand-offs: the document path, or nothing since it is local.
- Re-run behavior when new findings arrive after clusters exist: add to an existing cluster, propose new ones, or re-cluster the open findings.
- Eval cases: a fixture with many findings across several repositories that checks the cap, the per-repository path choice, and that no finding is dropped.
