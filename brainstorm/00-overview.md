# Brainstorm Overview

Last updated: 2026-11-30

## Sessions

| # | Date | Topic | Status | Spec | Issue |
|---|------|-------|--------|------|-------|
| 01 | 2026-10-01 | cc-guide-plugin | active | - | - |
| 02 | 2026-10-07 | antora-branding | active | - | - |
| 03 | 2026-10-15 | strict-claim-ledger | parked | - | - |
| 04 | 2026-11-06 | multi-harness-support | active | - | - |
| 05 | 2026-11-07 | embedded-guide | active | - | - |
| 06 | 2026-11-09 | author-owned-front-page-region | active | - | - |
| 07 | 2026-11-19 | nested-guide-discovery | active | - | [#4](https://github.com/rhuss/cc-guide/issues/4) |
| 08 | 2026-11-21 | pages-deploy | active | - | - |
| 09 | 2026-11-22 | captured-visuals | active | - | - |
| 10 | 2026-11-23 | antora-embedded-guide | parked | - | - |
| 11 | 2026-11-23 | in-repo-guide | active | - | - |
| 12 | 2026-11-30 | upstream-finding-clusters | active | - | - |

## Open Threads
- How does cc-guide detect superpowers version drift (renamed skills or scripts), and what is the fallback? (from #01)
- How are the three adapters' admonition and experimental-label partials expressed in Markdown without Antora's attribute and partial features? (from #01)
- Where does the guide repository's `.superpowers` workspace live, and what survives after a run? (from #01)
- How does `validate` map a `Check:` command to an expected result, and how are cluster credentials passed safely to subagents? (from #01)
- Should `upstream` support GitLab and Jira targets in v1, or GitHub only? (from #01)
- How are effort and model recommendations applied: documented only, or checked at command start? (from #01)
- What does the eval suite for the plugin look like? (from #01)
- Precedence between author files in `ui/supplemental/` and generated branding files (from #02)
- Footer default when a `branding` block sets no `footer` (from #02)
- Sizing the `logo_text` SVG for long text without font metrics (from #02)
- Default `logo_alt` when omitted (from #02)
- How docs state that the `logo_text` template is meant for Red Hat-owned guides (from #02)
- Which bundle CSS properties the accent `color` overrides, and whether it reaches the PDF title page (from #02)
- Who creates and fills the claim ledger under strict rigor (from #03)
- OpenCode command parity: minimal shim to keep `/guide:*` working without duplicating skill logic (from #04)
- superpowers detection without a Claude plugin registry, and the per-harness "install superpowers" message (from #04)
- How much of `compat.yaml` version/contract logic survives detection-by-skill-exposure, and what feeds create/evolve once `installPath` is gone (from #04)
- Codex permission/config model for preflight (for example `~/.codex/config.toml`) in place of `.claude/settings*.json` reads (from #04)
- Per-harness adapter smoke test dimension alongside `make test-adapters` (from #04)
- `AGENTS.md` content for cc-guide and whether the scaffold `.gitignore` needs Codex/OpenCode workspace entries (from #04)
- OpenCode depth in v1, given it is the secondary harness (from #04)
- Name of the guide.yaml front-page setting and the default subdirectory (from #05)
- Fetch the `self` source from the local repository or the remote (from #05)
- Stub file format, and whether stubs expire (from #05)
- Developer README name and location (from #05)
- CI drift check: fail the pull request or comment only (from #05)
- How a pull request updating code and guide together moves the `self` pin forward (from #05)
- How create detects an existing repository and switches to embedded mode (from #05)
- Link handling between the root README and `guide/` (from #05)
- Exact marker spelling and the plain-guide ownership comment (from #06)
- Config shape of the publish declaration: guide.yaml key, source page, target path, defaults (from #06)
- How `--check` and drift report a missing, unbalanced, or duplicated region (from #06)
- gfm-only in v1 or a general adapter "publish" capability (from #06)
- Whether checks warn about relative links in the author region when a registry publishes the README (from #06)
- Which renderer turns ANSI output into SVG or HTML, and how are Unicode block characters, emoji, and underlined links rendered faithfully? (from #09)
- How does the recipe declare the tool environment: an image reference plus ports, a compose-like file, or a kind cluster with the guide's own install steps? (from #09)
- How do the three adapters (Antora, MkDocs, gfm) embed SVG or HTML CLI renders, and what does the PDF export do with them? (from #09)
- Thresholds for visual drift: which perceptual difference and which sidecar change count as a finding, and how are timestamps and other volatile values masked? (from #09)
- Where do the capture container image definition and its version pins live, and is the image built per guide or shared by the plugin? (from #09)
- How does a CI job without podman-in-podman (for example GitHub Actions runners) run the capture container and kind? (from #09)
- How do redaction rules get configured per guide, and what is the default pattern set (hostnames, paths, tokens, user names)? (from #09)
- What does the review of an annotated screenshot check: that the highlighted selector exists in the sidecar and that the callout label matches the page text? (from #09)
- Which approach (A recommended, see above). (from #10)
- Page set: does the README region join the Antora page list (then source block style per file in `sources.py`, `check.py`, `fetch.py`), or is it a separate artifact with its own checks? (from #10)
- Navigation: `index.adoc` and `nav.adoc` stay the navigation; how does `check.py --structure` cover the README region (persona links, ownership marker)? (from #10)
- Region placement: where the region goes in an existing README (author picks, or after the title and badges), and what happens with a README that has no natural place. (from #10)
- Site URL source: `pages.url` when Pages is used, a new key otherwise; required before the first page task, since stubs and the region link to it. (from #10)
- Consolidation: which host documentation is absorbed into `.adoc` pages (converted by page tasks from Markdown, reStructuredText, AsciiDoc inputs) versus kept; stub format for removed non-Markdown docs. (from #10)
- Existing documentation site in the host (MkDocs, Sphinx, Antora): replace, keep, or refuse. (from #10)
- GitHub Pages: optional or default; interaction with an existing project site (`/guide:evolve --pages` refuses embedded guides today). (from #10)
- Exports: does the PDF include the README region (specs/006 FR-015 prints the gfm front page first)? (from #10)
- Scaffold: an Antora embedded overlay (no `internal` module, no `site-internal.yml`, branding asked). (from #10)
- Evolve: hand edits of the region, impact set naming the README, retargeting to site URLs. (from #10)
- Spec work: amend `specs/005-embedded-guide` (FR-004, FR-005, FR-008a, FR-009, FR-010, FR-029) or write a new spec that extends it. (from #10)
- Schema shape: a top-level `clusters` list in `findings/upstream.yaml` with findings referencing a cluster id, or cluster membership stored on the cluster; how `guidecfg` validates it and how older findings files without clusters load. (from #12)
- Name of the hand-off status (for example `handed-off` or `brainstormed`) and whether it carries the document path in `note` or a dedicated field. (from #12)
- How `--pr` (change proposals from a fork) fits clusters: one pull request per cluster of mechanical fixes, or still per finding. (from #12)
- Whether a repository's existing open issues (`upstream.py existing`) are matched per finding, per cluster, or both, and what happens when an existing issue covers part of a cluster. (from #12)
- How `--finding UF-N` filtering interacts with clusters (draft only the clusters that contain the selected findings, or re-cluster the selection). (from #12)
- What the guide's internal page (step 6) lists for brainstorm hand-offs: the document path, or nothing since it is local. (from #12)
- Re-run behavior when new findings arrive after clusters exist: add to an existing cluster, propose new ones, or re-cluster the open findings. (from #12)
- Eval cases: a fixture with many findings across several repositories that checks the cap, the per-repository path choice, and that no finding is dropped. (from #12)

## Parked Ideas
- Antora guides that document the repository they live in (#10)
  Reason: three decisions made (embedded semantics, guide-owned README region, links to the published site); approach and open questions left for a full brainstorm and spec run
- Strict rigor without a claim ledger (#03)
  Reason: not decided; approach A proposed, to be implemented on its own branch
- Pluggable capture providers for platform-only UIs (#09)
  Reason: v1 covers standalone tools only
- Animations: UI filmstrips and terminal playback (#09)
  Reason: deferred to a later version
