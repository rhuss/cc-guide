# Feature Specification: Clustered upstream reports and brainstorm hand-off

**Feature Branch**: `009-upstream-finding-clusters`

**Created**: 2026-11-30

**Status**: Draft

**Input**: User description: "/guide:upstream clusters each source repository's re-verified findings into at most five clusters, shows the cluster plan for author edits, and per repository the author picks exactly one path: file one issue per cluster, write one or more spec-kit brainstorm documents (only when speckit-spex is available), or skip." Authoritative input: `brainstorm/12-upstream-finding-clusters.md` (approach A: the model clusters, the clusters are saved in the findings file).

## Background

`/guide:upstream` (spec 001, FR-032 to FR-036) turns the findings that create, evolve, and validate collect in `findings/upstream.yaml` into upstream reports: it re-verifies each finding on the source's default branch, merges findings with overlapping locations, looks for existing reports, drafts one issue per finding, sanitizes the draft for public repositories, and files each draft only after the author approves its exact text.

Real guide runs collect far more findings than anyone wants to file one at a time: 86 findings in one guide (39 documentation drift, 31 bugs), 72 across four source repositories in another, 25 in a third. Merging by overlapping location barely reduces the count. The author either floods the source repository with small issues or stops filing.

This feature adds a grouping step between re-verification and drafting, and a second, local destination for findings: brainstorm documents for the spec-kit workflow, for authors who want to fix the findings themselves through specs instead of filing issues. It amends FR-034 and FR-036 of spec 001 (one issue per cluster instead of one per finding; existing reports matched per cluster as well as per finding) and leaves FR-032, FR-033, and FR-035 in force unchanged.

## Clarifications

### Session 2026-11-30

- Q: Does upstream still need a working GitHub login when the author only uses the brainstorm path? → A: No. GitHub access is needed only for the issues path and the existing-report search; without it, the issues path is not offered, the existing-report search is skipped with a note, and brainstorm and skip still work.
- Q: Are brainstorm documents written inside the guide project committed? → A: Yes, together with the findings file, after the confidentiality check passes; documents written into another repository's checkout are never committed.
- Q: Which status do generated brainstorm documents carry? → A: `active`, since the findings and proposals are concrete and ready for `/speckit-specify`.
- Q: Does a cluster plan the author does not change still need explicit acceptance before drafting? → A: Yes. Nothing is drafted or written for a repository until the author accepts its plan, changed or not.
- Q: How are the review-spec findings resolved (filter, cap, exclusion, draft edits, self commits, sanitize, search order, body size, membership)? → A: Author accepted all recommendations: unselected findings move to a new open cluster under `--finding`; the cap counts open clusters only; excluded findings are recorded in the plan; findings removed in a draft edit return to the plan; documents in the guide's own repository are committed; brainstorm documents get the full sanitize check; existing reports are searched per finding before and per cluster after clustering; long drafts trim evidence to links; membership lives only on the cluster.
- Q: May brainstorm documents in another project's checkout link to the guide's own repository, and does a shrinking cluster lose its plan acceptance? → A: Own-repository links are allowed only in documents inside the guide project or the guide's own repository; a cluster that only shrinks (a member dropped or merged) keeps its acceptance, and new findings wait for the next plan review without blocking the current run.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - File a handful of grouped issues instead of one per finding (Priority: P1)

An author runs `/guide:upstream` on a guide whose single source repository has 25 re-verified findings. Instead of 25 drafts, they see a cluster plan: at most five clusters, each with a title, its member findings, and a one-line reason for the grouping. They accept the plan, choose "issues" for the repository, and review at most five drafts, each a short summary plus a checklist of the findings with their evidence links. They approve each draft on its own; each approved draft is filed and every member finding is recorded as filed with that issue's address.

**Why this priority**: This is the reported problem. Without it, the upstream command produces more issues than a maintainer will read and more approvals than an author will give.

**Independent Test**: With a guide fixture holding 25 re-verified findings for one source, run the clustering and drafting steps and confirm at most five clusters exist, every finding belongs to exactly one cluster, at most five drafts are produced, each draft lists all of its cluster's findings, and filing one draft records all of its findings as filed with the same address.

**Acceptance Scenarios**:

1. **Given** 25 re-verified findings for one source repository, **When** the cluster plan is made, **Then** it holds at most five clusters, each finding belongs to exactly one cluster, and each cluster has a title and a one-line rationale.
2. **Given** an accepted cluster plan and the "issues" path, **When** drafts are produced, **Then** there is exactly one draft per cluster, each with a summary, a checklist of its findings with links to the cited lines on the default branch, the evidence, the proposal, and the provenance note (a cluster of one finding reads as an ordinary single-problem issue, without a checklist).
3. **Given** a cluster draft, **When** the author approves it and it is filed, **Then** every finding in that cluster is recorded as filed with the issue's address, and no other finding changes.
4. **Given** a cluster draft, **When** the author rejects it with a reason, **Then** every finding in that cluster is recorded as rejected with that reason, and the other clusters are unaffected.
5. **Given** more than five natural groupings for one repository, **When** the plan is made, **Then** the smallest groupings are combined into one catch-all cluster ("Smaller documentation and reference fixes") so the repository still has at most five clusters and no finding is left out.

---

### User Story 2 - Edit the cluster plan before anything is drafted (Priority: P1)

The proposed grouping is the model's judgment, so the author needs to correct it. Before drafting, the author can move a finding to another cluster, exclude a finding (it keeps its status and is not proposed again until the author brings it back), rename a cluster, merge two clusters, or split one, as long as the repository stays within five clusters. The edited plan is saved, so an interrupted run or a later run continues with the author's plan instead of regrouping from scratch.

**Why this priority**: A grouping the author cannot correct would push wrong or unrelated items into one public issue. Persisting the plan is the reason approach A was chosen.

**Independent Test**: Make a plan, move one finding, merge two clusters, end the run, start a new run, and confirm the new run shows the edited plan unchanged.

**Acceptance Scenarios**:

1. **Given** a cluster plan, **When** the author moves a finding from one cluster to another, **Then** the saved plan shows the finding in the new cluster only.
2. **Given** a cluster plan, **When** the author asks for a sixth cluster in one repository, **Then** the change is refused with a message naming the cap, and the plan stays as it was.
3. **Given** a saved plan from an interrupted run, **When** `/guide:upstream` runs again, **Then** it shows the saved plan and the status of each cluster (planned, drafted, filed, handed-off, rejected) instead of clustering again.
4. **Given** a cluster emptied by moves, **When** the plan is saved, **Then** the empty cluster is removed.

---

### User Story 3 - Hand a repository's findings to the spec-kit workflow as brainstorm documents (Priority: P2)

An author who uses speckit-spex would rather fix a repository's findings through specs than file issues. When speckit-spex is available in the session, the repository choice offers "brainstorm" next to "issues" and "skip". Choosing it shows a proposed split of the clusters into one or more brainstorm documents (a cluster that is large or independent enough becomes its own document; small clusters share one "small fixes" document). The author adjusts the split, then the documents are written in the spex brainstorm format, sanitized, and every finding they contain is recorded as handed off with the path of its document. Nothing is posted anywhere.

**Why this priority**: It is the second half of the request and a real alternative for repositories the author maintains, but issue filing must work first, and the path is only offered when speckit-spex is present.

**Independent Test**: With speckit-spex reported available, choose "brainstorm" for a repository with three clusters, accept a split into two documents, and confirm two documents exist in the spex brainstorm format, each lists its findings with evidence, the documents pass the confidentiality check, and every finding is recorded as handed off with its document path; with speckit-spex reported absent, confirm the option is not offered.

**Acceptance Scenarios**:

1. **Given** speckit-spex is not available in the session, **When** the author chooses a path for a repository, **Then** only "issues" and "skip" are offered.
2. **Given** speckit-spex is available, **When** the author chooses "brainstorm" for a repository, **Then** a proposed cluster-to-document split is shown and can be changed before any document is written.
3. **Given** an accepted split, **When** the documents are written, **Then** each has a title, date, status, problem framing, proposals (the findings grouped by theme, each with its evidence quote at the re-verified commit, cited location, and proposed change), key requirements, and open questions, in the section layout spex brainstorm documents use.
4. **Given** written documents, **When** the run records them, **Then** each finding they contain is recorded as handed off with its document's path and is not offered again by later runs.
5. **Given** a document that would contain a confidential term, an internal link, or a link to a private repository, **When** it is checked, **Then** the problem is reported and the document is rewritten without it before the findings are recorded as handed off.

---

### User Story 4 - Choose one path per repository in a multi-repository guide (Priority: P2)

A guide documents four source repositories. The author sees one cluster plan per repository and chooses a path for each: issues for one, brainstorm for another, skip for the rest. A repository's findings never go partly to issues and partly to brainstorm documents in the same run. The run report lists, per repository, the chosen path and every finding's final status.

**Why this priority**: Issues target one repository each, so the cap and the path choice only make sense per repository. The user explicitly asked not to mix brainstorming and issue creation.

**Independent Test**: With findings in three sources, choose a different path for each and confirm each repository's findings end up only in the chosen destination, and the skipped repository's findings keep their previous status.

**Acceptance Scenarios**:

1. **Given** findings in three source repositories, **When** the plan is shown, **Then** each repository has its own plan with at most five clusters.
2. **Given** a repository whose path is "issues", **When** the run finishes, **Then** none of its findings is recorded as handed off.
3. **Given** a repository whose path is "skip", **When** the run finishes, **Then** its findings and clusters keep their status and appear again in the next run.
4. **Given** a repository whose open clusters hold more than 15 findings, **When** the path choice is shown and speckit-spex is available, **Then** the choice notes that the brainstorm path may fit better because each issue would carry a long checklist, without choosing it for the author.

---

### Edge Cases

- A repository with one to five findings: the plan may hold one cluster per finding; clustering never invents groups to reach a minimum.
- A repository with a single finding: one cluster of one; the draft reads as an ordinary single-problem issue (no one-item checklist heading).
- A cluster containing a naming or user-experience finding: the draft states that this item is a proposal for discussion, not a change request, as single-finding drafts do today.
- An existing open upstream issue covers some findings of a cluster: those findings are dropped as covered (as today), the cluster keeps the rest, and the draft names the related existing issue; when it covers all findings, the cluster is not drafted.
- Findings dropped or merged during re-verification and dedupe never enter a cluster; a finding already in an open cluster that a later re-verification drops or merges leaves its cluster, and a cluster left empty is removed.
- A finding added to the findings file after a plan exists (a later create or evolve run): the next upstream run proposes adding it to an open cluster of its repository, or a new cluster while under the cap, and the author confirms; filed, handed-off, and rejected clusters are closed and never receive new findings.
- The `--finding UF-N` filter: only clusters that contain a selected finding are drafted, and only the selected findings appear in them; before drafting, the unselected members of such a cluster move into a new open cluster (within the cap, otherwise into an existing open cluster the author picks), so filing or rejecting the draft never touches them.
- The `--pr` option: a change proposal (one pull request per cluster) is offered only for a cluster whose findings are all mechanical documentation fixes (documentation drift, stale references, dead configuration); any other cluster is filed as an issue only.
- A findings file written before this feature (no clusters): it loads and validates unchanged; clusters are created on the first run that needs them.
- An approval is interrupted after some clusters of a repository were filed: the next run shows the filed clusters as done and continues with the rest.
- A cluster draft longer than 60,000 characters (the issue body limit is 65,536): evidence quotes are cut to their links; when the draft is still too long, the author is asked to split the cluster before it is shown for approval.
- The brainstorm target already holds a document with the chosen number: the next free number is used; no existing document is overwritten.

## Requirements *(mandatory)*

### Functional Requirements

**Clusters**

- **FR-001**: upstream MUST group the re-verified, not yet reported findings of each source repository into clusters after re-verification and dedupe and before drafting.
- **FR-002**: Each source repository MUST have at most five open clusters (status `planned` or `drafted`); filed, handed-off, and rejected clusters do not count toward the cap. When more natural groupings exist, the smallest MUST be combined into one catch-all cluster so the cap holds.
- **FR-003**: Every finding that enters clustering MUST belong to exactly one cluster, except an excluded finding and a finding returned to the plan by a draft edit (FR-017a) until the next plan review; clustering MUST NOT drop a finding to meet the cap.
- **FR-004**: Clusters MUST group findings by shared root cause or area, not by finding kind alone; each cluster MUST carry a title and a one-line rationale.
- **FR-005**: The cluster plan MUST be saved in the guide project's findings file, with each cluster's identifier, source, title, rationale, status, and member findings, so that a later or interrupted run continues from it. Membership MUST be stored only on the cluster (its list of member findings); a finding's cluster is derived from it.
- **FR-006**: Findings files without clusters MUST stay valid and load unchanged.
- **FR-007**: The validation of the findings file MUST reject a plan in which a finding belongs to more than one cluster, a cluster references an unknown finding, a cluster's findings come from a different source than the cluster, a source has more than five open clusters, a cluster identifier is malformed, a cluster status is unknown, a cluster is empty, a filed cluster has no issue address, a handed-off cluster or finding has no document path, or an excluded finding is unknown or also a cluster member.

**Plan review**

- **FR-008**: upstream MUST show the plan per repository (cluster title, rationale, member findings with their summaries) before drafting anything.
- **FR-009**: The author MUST be able to move a finding between clusters, exclude a finding, bring an excluded finding back, rename a cluster, merge clusters, and split a cluster, within the cap; changes MUST be saved to the plan. An excluded finding MUST be recorded as excluded in the plan, keep its finding status, and MUST NOT be proposed as new by later runs.
- **FR-009a**: upstream MUST NOT draft an issue or write a brainstorm document for a repository until the author has explicitly accepted its plan, whether or not it was changed. Choosing skip needs no plan acceptance.
- **FR-010**: A run that finds a saved plan MUST show it with each cluster's status and continue from it instead of regrouping; new findings MUST be proposed into open clusters or new clusters within the cap and confirmed by the author.

**Path choice**

- **FR-011**: For each repository the author MUST choose exactly one path for the run: issues, brainstorm (only when offered), or skip. A repository's findings MUST NOT be split between issues and brainstorm documents in one run.
- **FR-012**: The brainstorm path MUST be offered only when the preflight reports speckit-spex as available in the session.
- **FR-012a**: GitHub access (an authenticated GitHub command line, as `gh auth status` reports it) MUST be required only for the issues path and the existing-report search. When it is not available, upstream MUST NOT offer the issues path, MUST skip the existing-report search with a note, and MUST still offer brainstorm (when available) and skip. When neither GitHub access nor speckit-spex is available, only skip is offered and the report says why.
- **FR-013**: When a repository's open clusters hold more than 15 findings and the brainstorm path is offered, the choice MUST note that the brainstorm path may fit better; it MUST NOT pick a path on the author's behalf.

**Issues path**

- **FR-014**: The issues path MUST produce exactly one draft per cluster: a title, a short summary, a checklist of the member findings, each with links to the cited lines on the default branch at the re-verified commit and its evidence, the proposal, and the provenance note required by spec 001 (FR-035). A cluster with a single finding MUST be drafted as an ordinary single-problem issue without a checklist heading.
- **FR-015**: Every cluster draft MUST pass the same sanitize check as single-finding drafts before it is shown for approval.
- **FR-016**: Each cluster draft MUST be shown in full with its target repository and visibility and approved, edited, or rejected on its own; drafts MUST NOT be approved in batches (spec 001, FR-033).
- **FR-017**: Filing an approved cluster MUST record the issue's address on the cluster and on every finding in the filed draft; rejecting it MUST record the reason on the cluster and every finding in the rejected draft. Findings that are not in the draft MUST NOT change status.
- **FR-017a**: When the author's edit of a draft removes a finding from it, upstream MUST detect the removal, return that finding to the plan, where it is treated like a new finding under FR-010 (proposed into an open cluster at the next plan review), and record only the findings still in the draft when it is filed or rejected.
- **FR-018**: A cluster that contains a naming or user-experience finding MUST present that item as a proposal for discussion; a change proposal from a fork (`--pr`) MUST be offered only for clusters made up entirely of mechanical documentation fixes (kinds `doc-drift`, `stale-reference`, `dead-config`; `missing-doc`, `bug`, and `naming-ux` are not mechanical), as one pull request per cluster whose address is recorded like an issue's.
- **FR-019**: Existing upstream reports MUST be searched per finding before clustering (as today) and per cluster after the author accepts the plan and chooses the issues path; the author MUST confirm each match. Findings an existing report covers MUST be dropped as covered, a cluster whose findings are all covered MUST be removed from the plan, and a partly covered cluster's draft MUST name the related existing report.

**Brainstorm path**

- **FR-020**: The brainstorm path MUST propose a split of the repository's clusters into one or more brainstorm documents (a large or independent cluster gets its own document; small clusters share one), and the author MUST be able to change the split before any document is written.
- **FR-021**: Each brainstorm document MUST use the spex brainstorm layout (title, date, status `active`, problem framing, proposals, key requirements, open questions); the proposals section MUST list each of its findings, grouped by theme, with its evidence quote at the re-verified commit, the cited location, and the proposed change.
- **FR-022**: A brainstorm document MUST be written into the `brainstorm/` directory of a local checkout of the source when that checkout is the guide's own repository (the `self` source) or a local path the author names, and the checkout holds a `.specify/` directory; otherwise it MUST be written inside the guide project under `findings/brainstorm/`. The author MUST be asked for the target right after choosing the brainstorm path, with the guide's own repository (when it holds `.specify/`) or else the guide project as the default. The run report MUST say where each document is and, for documents in the guide project, how to move it into a spec-kit project.
- **FR-023**: A brainstorm document MUST take the next free number in its target directory and MUST NOT overwrite an existing document.
- **FR-024**: Every brainstorm document MUST pass the full sanitize check (no ticket keys, customer names, internal links, links to private repositories, or secrets) before its findings are recorded. Links to the guide's own repository MUST be allowed only in brainstorm documents written into the guide project or the guide's own repository; in any other checkout they MUST be reported as errors, so a private guide repository is never exposed there. Warnings (for example, repository visibility unknown without GitHub access) MUST be shown to the author and do not block.
- **FR-025**: Findings written into a brainstorm document, and their clusters, MUST be recorded with the new status `handed-off` and the document's path, and later runs MUST NOT offer them again.
- **FR-026**: The brainstorm path MUST NOT post, push, fork, or create anything outside the local file system, and MUST NOT commit in a source checkout that is not the guide's own repository. Documents written inside the guide project, or into the guide's own repository (the `self` source, for example an embedded guide's host repository), MUST be committed together with the findings file once the confidentiality check passes.

**Reporting and records**

- **FR-027**: The run report MUST list, per repository, the chosen path, each cluster with its status and issue address or document path, and each finding's final status, and MUST confirm that nothing was posted without approval.
- **FR-028**: When the guide has an internal part, its upstream reports page MUST list the filed cluster issues (title, address, member findings); hand-offs MUST be listed with the document path only.
- **FR-029**: The upstream command's help and the skill's documentation MUST describe the cluster plan, the cap, the three paths, and when the brainstorm path is offered.

### Key Entities

- **Finding**: one problem in a source repository (existing entity): identifier, source, kind, locations with quotes, summary, evidence, proposal, and status; its cluster is derived from the cluster's member list. Gains the status `handed-off`, whose record carries the brainstorm document path.
- **Cluster**: a group of findings of one source repository reported together: identifier, source, title, rationale, status (`planned`, `drafted`, `filed`, `handed-off`, `rejected`), member findings, and the issue address or document path once reported. At most five open clusters per source.
- **Cluster plan**: the set of clusters per source repository for a guide project, plus the list of excluded findings, saved in the findings file and edited by the author.
- **Brainstorm document**: a local Markdown document in the spex brainstorm layout that holds one or more clusters of one repository for later specification.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For any guide, the number of issue drafts per source repository in one run is at most five, regardless of the number of findings (checked on fixtures with 6, 25, and 86 findings).
- **SC-002**: Across clustering, plan edits, drafting, and hand-off, 100% of the findings that entered clustering end the run in exactly one of: a cluster with a final status (filed, handed off, rejected), a cluster still planned or drafted (an approval was interrupted), dropped (covered by an existing report or no longer holding), excluded by the author, or returned to the plan unassigned by a draft edit; none disappears.
- **SC-003**: For a repository with 25 findings, the author gives at most five approvals to report all of them, compared with 25 before.
- **SC-004**: An interrupted run resumed later shows the same plan, including the author's edits, with no regrouping, in 100% of resumed runs on the test fixtures.
- **SC-005**: No cluster draft or brainstorm document that fails the confidentiality check is shown for approval or recorded as handed off.
- **SC-006**: Nothing is posted, forked, or pushed in any run without the author's approval of that exact text and action (unchanged from spec 001, SC-006).

## Assumptions

- The model makes the grouping; the toolkit stores, validates, drafts, sanitizes, and records it. A deterministic grouping heuristic is out of scope (approach C was rejected in the brainstorm).
- speckit-spex availability is detected the way preflight detects other companions (exposure of its skills in the session, specifically `speckit-spex-brainstorm`) and reported as a new preflight field; no installation check of the target repository is needed to offer the path.
- "Set up for spec-kit" means the checkout holds a `.specify/` directory.
- Findings statuses keep their existing meaning; the new `handed-off` status is terminal like `filed` and `rejected`.
- The cap of five and the hint threshold of 15 findings are fixed values for v1, not configuration.
- GitHub stays the only issue target (unchanged from spec 001).
- The brainstorm documents are written for later pickup with `/speckit-specify`; running spec-kit is not part of this feature.
