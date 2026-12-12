# Brainstorm Overview

Last updated: 2026-12-12

Archived sessions (spec created or implemented) live in `brainstorm/attic/`.

## Sessions

| # | Date | Topic | Status | Spec | Issue |
|---|------|-------|--------|------|-------|
| 03 | 2026-10-15 | strict-claim-ledger | parked | - | - |
| 10 | 2026-11-23 | antora-embedded-guide | parked | - | - |
| 11 | 2026-12-02 | reader-facing-start-pages | resolved | - | [#9](https://github.com/rhuss/cc-guide/issues/9) |
| 13 | 2026-12-12 | theme-packs | active | - | - |

## Open Threads
- Should the ledger page appear in the internal navigation (`internal/modules/internal/nav.adoc`), or stay an unlisted page? (from #03)
- What does a guide without an internal part do with a ledger that lives in the internal root? Is the internal module built at all then? (from #03)
- What is `<AREA>` in `C-<AREA>-<nn>`: the section, the page, or a free code chosen by the plan? (from #03)
- Should pages reference claim IDs inline (for example in the `// Sources:` block), so `ledger.py` can check that every claim on a page has a row? (from #03)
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
- Name, owner, and location of the central theme repository, and how `create` fetches its index (and what it does offline). (from #13)
- The color-role vocabulary of the design intent, and how each role maps to Antora CSS and Material palette options. (from #13)
- Where the project theme lives in the guide project and its file layout per backend. (from #13)
- How the new theme setting relates to today's `branding.color` and `branding.theme`, and the migration path for guides that use them. (from #13)
- How pack preview images are produced and how the adoption skill renders its preview. (from #13)
- Versioning of packs and of the adapter contract a variant targets, and what happens when the guide's pinned UI bundle moves. (from #13)
- How validation checks a project theme (allowed keys per backend, font files and licenses, contrast of the color roles). (from #13)
- Whether a pack can carry a logo or favicon, or whether those stay in the `branding` block. (from #13)

## Parked Ideas
- Strict rigor without a claim ledger (#03)
  Reason: not decided; approach A proposed, to be implemented on its own branch
- Antora guides that document the repository they live in (#10)
  Reason: three decisions made (embedded semantics, guide-owned README region, links to the published site); approach and open questions left for a full brainstorm and spec run
