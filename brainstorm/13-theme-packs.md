# Brainstorm: Project themes and theme packs

**Date:** 2026-12-12
**Status:** active

## Problem Framing

Every guide cc-guide builds looks like Red Hat. Antora guides get either the stock RHDP showroom look or the `neutral` Red Hat look from spec 003: a `#151515` header, a red `#e00` rule under the navbar, Red Hat fonts, and the gray RHDP sidebar. Only the link accent is configurable (`branding.color`, mapped through the contract's accent selectors). The header color, the red rule (`theme_css()` in `branding.py`), and the PDF title band (`print-pdf.mjs`) are hardcoded. MkDocs and gfm guides accept no branding keys at all (`branding: []` in their `adapter.yaml`), although MkDocs Material has its own `palette` and `font` settings.

The trigger is debaser (https://ro14nd.de/debaser/), an independent open source project whose Antora guide uses `wordmark: debaser`, `theme: neutral`, `footer: none` and therefore looks like a Red Hat property. It should get a look of its own, which is not designed yet.

What the author wants:

- Colors and fonts per guide, in every backend that can carry them, with each backend's own customization options rather than a lowest common denominator.
- Switching the theme of an existing guide later, not only at `/guide:create` time.
- Themes a project defines for itself, and reusable theme packs from a central repository that `/guide:create` (after the backend is chosen) and evolve can list for selection.
- Room for backends that do not exist yet (a pluggable backend is a separate topic; Zensical is the likely first candidate).

Success: debaser and any other guide can carry its own look, chosen from a pack or written by the project, and change it later with a rebuild. Existing guides build unchanged.

Anti-goals:

- Builds that depend on a model or on the network. `make site`, `make check`, and the Pages deploy stay deterministic and offline; spec 003 tests byte-identical output.
- Packs that run code during the build (scripts, Handlebars helpers, MkDocs hooks, skills). Every pack would become a security review.
- Layout changes in this iteration. The Antora layout stays the RHDP showroom UI bundle (v2.0.3, overlaid through `ui.supplemental_files`, pinned by `contract.yaml`).

## Approaches Considered

The pack format was agreed first: a backend-neutral design intent at the core, plus optional native variants per backend. The approaches differ in what a guide project holds after it selects a pack.

### A: Adopt the pack into a project theme (chosen)

Adoption writes the pack's variant for the guide's backend into the guide's own theme directory. The variant is the pack's native one, or one the adapter maps from the design intent, or one a cc-guide skill drafts and the author approves with a preview. `guide.yaml` records the pack and version as provenance. Builds only know project themes.

- Pros: one theme source for builds and adapters, which also keeps a future backend plugin simple; the author can change the adopted theme freely; switching means adopting another pack.
- Cons: a pack update needs re-adoption; evolve compares the pack version with the author's edits and shows a diff.

### B: Vendor the whole pack, project overrides on top

All backend variants of the pack are copied in unchanged, and project changes live in a separate layer.

- Pros: pack updates replace the vendored copy cleanly; switching the backend later finds the variants already there.
- Cons: builds merge two sources; the guide carries variants it never uses.

### C: Pin the pack and fetch it at build time

Like `site.yml` already pulls the RHDP UI bundle by URL.

- Pros: nothing copied into the guide repository.
- Cons: every build needs the network and the central repository, against the deterministic offline builds.

### Dropped

- **More color keys in the current `branding` block.** One flat vocabulary for every backend contradicts backend-specific options and has no place for fonts, metadata, or packs.
- **Scripts or skills inside packs, evaluated at render time** ("freeform" themes that adapt to unknown backends on every build). Builds would depend on a model and could differ between runs, and third-party code or instructions would run on every build. The adaptability survives as adoption-time drafting by a cc-guide skill (see Key Requirements).
- **Curated presets only.** The author wants projects to create their own themes, not only pick from a list.
- **An index of packs hosted in their authors' repositories.** The central repository holds the packs itself for now; the index format may allow external entries later without changing how a guide selects a pack.

## Decision

Approach A. A guide has one project theme in its backend's own options; theme packs from a central repository are adopted into it. Packs are data only. Interpretation of a pack for a backend it does not cover happens once, at adoption time, with author approval; builds stay deterministic and offline.

## Key Requirements

**Project theme**

- A guide project has one project theme, expressed in its backend's own options: Antora CSS (custom properties, overlay CSS) and font faces on top of the RHDP bundle; MkDocs Material `palette` (primary, accent, light and dark schemes) and `font`; gfm only the local pandoc view (`page.css`) and the PDF, since GitHub's rendering cannot be themed.
- Each theme supplies the shared PDF values (title band color, accent, rule, fonts) in one agreed shape, because the PDF printer is shared by every format. That is the only cross-backend contract.
- Theme fonts are vendored into the guide project with their license files, so a site makes no font CDN request (keeps the spec 003 property).
- Switching the theme is a change in the guide project plus a rebuild; validation rejects a theme written for another backend.
- The two existing looks (`stock` RHDP and `neutral` Red Hat) become packs; guides without a theme, and guides on today's `branding.theme` values, build unchanged.

**Theme packs**

- Packs live in one central repository and are reviewed through pull requests (author decision).
- A pack supports one or more backends, not necessarily all (author decision).
- A pack has a manifest that `create` can list without fetching the whole pack (proposal): name, title, one-line description, version, author, license (including font licenses), supported backends, and per backend the adapter contract it targets (for Antora the pinned UI bundle version) and a preview image. The repository's index aggregates the manifests.
- A pack's portable core is a backend-neutral design intent (proposal): color roles (header, accent, rule, text, surfaces), fonts, light and dark variants, a short prose description of the look, and a preview. Native variants per backend are optional.
- Packs are data only: no scripts, Handlebars helpers, templates, MkDocs hooks, or skills (proposal, accepted with the adoption-time decision).

**Discovery and adoption**

- `/guide:create` lists the packs that support the chosen backend after the backend question; evolve offers the same list for switching later (author decision).
- Adoption copies the pack's variant into the project theme and records pack and version in `guide.yaml` (approach A).
- Each adapter maps the design intent to its options in deterministic code; that mapping is the theme part of the adapter contract, declared in `adapter.yaml` alongside the theme options it supports, so a future pluggable backend brings its own (proposal).
- For a backend a pack has no variant for, or where the mapping leaves gaps, a cc-guide skill (owned by cc-guide, not shipped in the pack) drafts a variant from the design intent, shows a rendered preview, and saves it as the project theme after approval (author decision: adoption time is fine, builds stay deterministic).
- Evolve re-adopts on a pack update and shows a diff against the author's edits to the adopted theme.

### Out of scope

- Layout changes and leaving or forking the RHDP UI bundle.
- Pluggable backends themselves (separate brainstorm; this feature only keeps the theme contract compatible with them).
- Packs hosted outside the central repository.
- Designing the actual debaser theme.
- The repeated name in the Antora header ("debaser" wordmark next to "debaser Guide" site title): a separate fix, [#11](https://github.com/rhuss/cc-guide/issues/11).

## Open Questions

- Name, owner, and location of the central theme repository, and how `create` fetches its index (and what it does offline).
- The color-role vocabulary of the design intent, and how each role maps to Antora CSS and Material palette options.
- Where the project theme lives in the guide project and its file layout per backend.
- How the new theme setting relates to today's `branding.color` and `branding.theme`, and the migration path for guides that use them.
- How pack preview images are produced (the captured-visuals machinery of spec 008 is a candidate) and how the adoption skill renders its preview.
- Versioning of packs and of the adapter contract a variant targets, and what happens when the guide's pinned UI bundle moves.
- How validation checks a project theme (allowed keys per backend, font files and licenses, contrast of the color roles).
- Whether a pack can carry a logo or favicon, or whether those stay in the `branding` block.
