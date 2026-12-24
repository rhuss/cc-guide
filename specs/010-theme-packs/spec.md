# Feature Specification: Project themes and theme packs

**Feature Branch**: `010-theme-packs`

**Created**: 2026-12-12

**Status**: Draft

**Input**: User description: brainstorm `brainstorm/13-theme-packs.md`. "Let's think about theming the outcome for the backends, where possible. Currently this is very limited, would be great if we could also allow for coloring / theming that is different than the red/black one that we have currently." Decisions from the brainstorming session: colors and fonts only (layouts stay), backend-specific theme options, switching later, project themes plus theme packs from a central repository with discovery by backend, packs as data only with a backend-neutral design intent and optional native variants, adoption of a pack into a project theme (approach A), and model-assisted drafting at adoption time only, so builds stay deterministic.

## Overview

Every guide cc-guide builds looks like Red Hat. An Antora guide gets the Red Hat look of its pinned UI bundle (`branding.theme: stock`) or the neutral Red Hat look of spec 003 (`branding.theme: neutral`). Both have a `#151515` header, the Red Hat fonts, and the gray sidebar of the pinned UI bundle; neutral adds a red `#e00` rule under the header. Only the link accent is configurable (`branding.color`); the header color, the red rule, and the PDF title band are fixed. MkDocs and gfm guides accept no branding at all, although MkDocs Material has its own color palette and font settings, and the shared PDF printer uses fixed colors for every format.

The first guide that needs a different look is debaser (https://ro14nd.de/debaser/), an independent open source project whose Antora guide uses the neutral theme and therefore reads as a Red Hat property.

This feature gives every guide one **project theme**: the colors and fonts of the guide, written in the options its backend offers. A project theme is written by the author, or adopted from a **theme pack**. Theme packs live in a central repository, carry a backend-neutral description of a look plus optional ready-made variants per backend, and can be listed by backend when a guide is created or changed. Adopting a pack copies the variant for the guide's backend into the project theme. When a pack has no variant for the backend, the adapter maps the pack's description, and a drafting step proposes what the mapping cannot cover; the author approves the result with a rendered preview. After that, every build reads only the project theme: no network, no model, the same output every time.

The layout of each backend stays as it is. The two existing Antora looks become the built-in packs `base` (each backend's own look, no overrides) and `neutral`, and guides that do not adopt a theme build exactly as before.

## Clarifications

### Session 2026-12-12 (brainstorm)

- Q: Colors and fonts only, or layouts too? → A: Colors and fonts first; every backend keeps its current layout (for Antora, its pinned UI bundle).
- Q: One theme vocabulary for every backend? → A: No. Themes are backend-specific and use each backend's own options; a future backend brings its own.
- Q: Curated presets or project-defined themes? → A: Both: project themes, valid only for their project, and theme packs defined outside and selected by a project.
- Q: Where do packs live? → A: In one central repository that also serves discovery; new packs are reviewed through pull requests.
- Q: Which backends must a pack support? → A: At least one, any subset.
- Q: May packs carry scripts or skills that run during rendering? → A: No. Interpretation of a pack for a backend happens once, at adoption time; builds stay deterministic.
- Q: What does a guide hold after selecting a pack? → A: The pack's variant for its backend, adopted into the project theme, with the pack and version recorded (approach A).
- Q: The repeated name in the Antora header? → A: Out of scope, tracked as [#11](https://github.com/rhuss/cc-guide/issues/11).

### Session 2026-12-12 (specify)

- Q: Where does the central pack repository live? → A: A separate repository with its own releases; the built-in packs (`base`, `neutral`) also ship with the plugin, so they work offline.

### Session 2026-12-12 (clarify)

- Q: What are the built-in packs called, and which backends does each support? → A: `base` (formerly referred to as `stock`): each backend's own look with no overrides, native for Antora, MkDocs, and gfm, so it follows the backend when the backend's look changes and claims no brand. `neutral`: the spec 003 look, with a native Antora variant only; MkDocs and gfm get it through the deterministic mapping of its design intent, without drafting. The spec describes the Antora UI bundle as the pinned UI bundle with a Red Hat look, not as a Demo Platform bundle.
- Q: When evolve updates an adopted pack and the author changed some project theme files by hand, what happens to those files? → A: Per file. Files the author did not change take the new variant; for each file the author changed, evolve shows both versions and the author keeps theirs or takes the pack's.
- Q: How do validation and the pack check handle SVG files, which can carry scripts and remote references? → A: SVG stays allowed, but any `<script>` or `<foreignObject>` element, any `on*` event attribute, and any `href`, `xlink:href`, or `url()` pointing outside the file or the project theme fails, naming the file and the problem.

### Session 2026-12-22 (clarify)

- Q: Which state of the central catalog do create and evolve read, and can a different catalog be used in its place? → A: The latest release of the central catalog. An environment variable can point both commands at another catalog with the same layout (a URL or a local directory), for tests and forks.
- Q: When a drafted theme needs approval, what does the preview show, and how does the author see it? → A: Screenshots of the guide's own start page and one content page when they exist, otherwise of a fixed sample page that ships with cc-guide, together with the PDF title page, rendered in a temporary copy outside the guide project.
- Q (code review): Links inside printed headings use the body font. Fix it for themes? → A: No. `branding.theme: neutral` prints them the same way, and guides that use it must not change (FR-013, FR-014). It is a documented limit.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Give an existing guide its own colors and fonts (Priority: P1)

The author of debaser (Antora, `theme: neutral`) wants the guide to stop looking like Red Hat. The author writes a project theme for the guide: a header background and text color, an accent color, no rule under the header, and a heading and body font vendored into the guide with their license. After a rebuild, the site and the PDF show the new colors and fonts, the wordmark logo is set in the theme's heading font in the theme's header text color, and nothing Red Hat red or Red Hat font remains. The author changes the accent again a week later and rebuilds; the new accent appears with no other step.

**Why this priority**: This is the case that triggered the feature, and the project theme is the format every other story writes into.

**Independent Test**: Take an Antora fixture with `wordmark` and `theme: neutral`, add a project theme with its own colors and vendored fonts, build the site and the PDF, and inspect the computed header color, link color, fonts, the logo, and the PDF title page.

**Acceptance Scenarios**:

1. **Given** an Antora guide with a project theme that sets the header background, header text, and accent colors, **When** the site is built, **Then** every page shows those colors in the header and on links, and no page shows the `#e00` rule.
2. **Given** the same theme with a vendored heading font and body font, **When** a page is opened in a browser that has neither font installed, **Then** headings and body text render in the vendored fonts, and the page makes no request to a third-party font host.
3. **Given** the same guide with `branding.wordmark`, **When** the site is built, **Then** the header logo shows the wordmark in the theme's heading font, filled with the theme's header text color.
4. **Given** the same guide, **When** the PDF is exported, **Then** the title band uses the theme's header background, the rule under the band follows the theme (or is absent), and body text, headings, and code use the theme's fonts.
5. **Given** the author changes one color in the project theme, **When** the guide is rebuilt, **Then** the change appears in the site and the PDF without any other step.

---

### User Story 2 - Existing guides do not change (Priority: P1)

The authors of the SAW guide (no branding block), the agentic-starter-kits guide (branded, no theme), and debaser (neutral theme) refresh the toolkit to the version with this feature. None of them adopts a theme. All three build exactly as before.

**Why this priority**: A toolkit refresh must never change how a published guide looks.

**Independent Test**: Build the three fixture kinds before and after the change, and compare the built site directories byte by byte (excluding values the build already varies, such as timestamps) and the PDFs page by page as rendered images.

**Acceptance Scenarios**:

1. **Given** an Antora guide without a branding block, **When** it is built after the refresh, **Then** the built pages are identical to the pages built before.
2. **Given** an Antora guide with `branding.theme: neutral` or `stock` and no project theme, **When** it is built after the refresh, **Then** the built pages and generated overlay files are identical to the ones built before.
3. **Given** a MkDocs or gfm guide without a project theme, **When** it is built after the refresh, **Then** the built site and the PDF are identical to the ones built before.

---

### User Story 3 - Choose a theme pack when creating a guide (Priority: P2)

An author runs `/guide:create` for a new MkDocs guide. After the format question, create lists the theme packs that support MkDocs, each with its title, one-line description, and a preview, plus the built-in packs. The author picks one. The new guide's project theme holds the pack's MkDocs variant, `guide.yaml` records the pack and its version, and the first build shows the pack's look.

**Why this priority**: Discovery at create time is how most guides will get a theme; it needs the project theme (User Story 1) first.

**Independent Test**: Point create at a test catalog with packs for different backends, create a MkDocs guide, and check the listed packs, the adopted project theme, the recorded origin, and the built site.

**Acceptance Scenarios**:

1. **Given** a catalog with packs that support Antora only, MkDocs only, and both, **When** create reaches the theme question for a MkDocs guide, **Then** it lists the built-in packs that support MkDocs first, then the MkDocs-only and the dual packs, and shows the Antora-only pack only in the separate group of packs that do not declare MkDocs, marked mapped or drafted.
2. **Given** the author picks a pack, **When** the guide is scaffolded, **Then** the project theme holds the pack's MkDocs variant, and `guide.yaml` records the pack name, version, and a checksum of what was adopted.
3. **Given** the catalog cannot be reached (offline), **When** create reaches the theme question, **Then** it says so in one line and offers the built-in packs and a project theme the author writes later, and the create run continues.
4. **Given** the author declines a theme, **When** the guide is scaffolded, **Then** an Antora guide gets today's default (the neutral look, as written by create since spec 003), and a MkDocs or gfm guide gets its backend's own look (as with the `base` pack).

---

### User Story 4 - Switch the theme of an existing guide (Priority: P2)

The author of an existing Antora guide wants another look. `/guide:evolve` lists the packs for Antora. The author picks one; evolve shows what will change in the project theme, adopts the variant after approval, records the new origin, and rebuilds. Later, evolve reports that the adopted pack has a newer version, shows the difference between the new variant and the author's own edits to the adopted theme, and adopts the update only after approval.

**Why this priority**: Switching later was an explicit requirement; it reuses discovery and adoption from User Story 3.

**Independent Test**: Take a guide with an adopted pack, switch it to another pack through evolve, then publish a newer version of the second pack in a test catalog, edit one value in the project theme by hand, and run evolve again.

**Acceptance Scenarios**:

1. **Given** a guide with any theme, **When** the author picks another pack in evolve, **Then** evolve shows the files of the project theme that change, and writes nothing until the author approves.
2. **Given** an adopted pack whose catalog version is newer than the recorded one, **When** evolve runs, **Then** it names the pack, both versions, and the difference, including the values the author changed by hand since adoption.
3. **Given** the author declines the update, **When** evolve finishes, **Then** the project theme and the recorded origin are unchanged.
4. **Given** a guide whose project theme was written by hand (no recorded pack), **When** evolve runs, **Then** it reports no pack updates and still offers the pack list for switching.
5. **Given** an update where the author changed one project theme file by hand, **When** the author approves the update, **Then** every unchanged file holds the new variant, and for the changed file evolve shows both versions and writes the one the author chooses.

---

### User Story 5 - Adopt a pack for a backend it has no variant for (Priority: P3)

A pack offers an Antora variant only, and an author wants it for a gfm guide. When the author picks it (it is listed with the note that the gfm variant will be drafted), the gfm adapter maps the pack's design intent to the options gfm supports. The drafting step proposes values for what the mapping cannot cover, renders a preview of the pandoc view and the PDF title page, and writes the project theme only after the author approves. The next builds use that theme like any other.

**Why this priority**: It makes packs usable on every backend, including future ones, but packs with native variants cover the common case.

**Independent Test**: Adopt an Antora-only pack into a gfm fixture, check that the preview is shown before anything is written, approve it, and build twice to confirm identical output with no model involved.

**Acceptance Scenarios**:

1. **Given** a pack whose manifest does not declare the guide's backend, **When** packs are listed, **Then** it appears in the separate group of packs that do not declare the backend, marked mapped when the mapping covers every option and drafted otherwise.
2. **Given** the author picks a pack marked drafted, **When** the drafting step runs, **Then** it shows the proposed project theme and screenshots of the guide's start page, one content page, and the PDF title page, and writes nothing to the guide project before approval.
3. **Given** the author approves, **When** the guide is built twice, **Then** both builds produce identical output, and neither build runs the drafting step or contacts the network.

---

### User Story 6 - Publish a theme pack to the central repository (Priority: P3)

A pack author prepares a pack with a manifest, a design intent, a native variant for MkDocs, vendored fonts with their licenses, and a preview image. A pack check, which the author runs locally and the central repository runs on every pull request, confirms the pack is complete, contains data only, and builds on each backend it claims as native or mapped. After review and merge, the pack appears in the catalog's index, and with the next catalog release in create's listing for MkDocs.

**Why this priority**: The catalog needs a quality gate before it can grow, but the first packs (the built-ins and debaser's) can be checked by hand.

**Independent Test**: Run the pack check on a valid pack, on a pack with a script file, on a pack whose font lacks a license, and on a pack that claims a backend without a variant or design intent for it.

**Acceptance Scenarios**:

1. **Given** a complete pack, **When** the pack check runs, **Then** it passes and reports the backends the pack supports and whether each is native, mapped, or drafted.
2. **Given** a pack that contains a file outside the allow-list (a script, a template, a build hook), a stylesheet with a remote reference, or an SVG file with a script or a remote reference, **When** the pack check runs, **Then** it fails and names the file.
3. **Given** a pack whose font file has no license file, **When** the pack check runs, **Then** it fails and names the font.
4. **Given** a merged pack, **When** the catalog index is rebuilt, **Then** the pack's manifest appears in it with its supported backends and preview.

---

### Edge Cases

- A project theme written for MkDocs in an Antora guide (after a format change, or copied by hand): validation fails and names the theme's backend and the guide's backend.
- A project theme together with `branding.theme` or `branding.color`: validation fails and says that colors and fonts come from the project theme, pointing at the migration that evolve offers.
- A pack variant that targets an adapter contract the guide's toolkit does not have (for example an Antora variant made for another UI bundle version): adoption refuses the native variant, says why, and offers a variant mapped or drafted from the design intent instead.
- A font file in the project theme without a license file next to it, or a font referenced by a remote URL: validation fails and names the font.
- A theme stylesheet with `@import url("https://...")` or a remote `url()` (a background image, a font): validation fails and names the file and the reference.
- A file in the project theme outside the allow-list (for example `theme/helper.js` or a `.hbs` template): validation fails and names the file.
- An SVG file in a project theme or a pack with a `<script>` element, an `onload` attribute, or an `href` to a remote host: validation and the pack check fail and name the file and the element or attribute.
- A wordmark character the theme's heading font has no glyph for: validation fails and names the character, the font, and the key (as spec 003 does for Red Hat Display).
- `logo_text` (the Red Hat hat layout) with a project theme: the hat and the Red Hat wordmark keep their colors; the product name follows the theme's header text color and heading font.
- Color pairs with low contrast (body text on background, header text on header background, links on background, body text on the sidebar or code block background): validation warns and names the pair and its contrast ratio; it does not fail.
- A pack whose design intent has a dark variant, on a backend without a scheme switch (Antora): the backend uses the variant the pack marks as default.
- An author's file in Antora's `ui/supplemental/` that overlaps a generated theme file: the author's file wins, with the shadowing warning of spec 002.
- The catalog lists a pack whose files no longer match the published checksum: adoption refuses it and names the pack.
- A drafted variant chosen in create, before the guide has any pages: the preview shows the sample page and the PDF title page.
- Two adoptions of the same pack version into two guides with the same backend and toolkit version: both project themes are byte-identical when the variant is native or mapped. Drafted variants may differ, because the author approves each draft.
- A MkDocs guide without a project theme keeps Material's default font loading (which fetches fonts from Google Fonts today); only a guide with a project theme gets vendored fonts and no third-party font request.

## Requirements *(mandatory)*

### Functional Requirements

**Project theme**

- **FR-001**: A guide project MUST be able to hold one project theme: the colors and fonts of the guide, expressed in the options its adapter declares as theme options.
- **FR-002**: Each adapter MUST declare its supported theme options in its adapter descriptor. Validation MUST reject a project theme option the guide's adapter does not declare, naming the option and the adapter.
- **FR-003**: The Antora adapter MUST support at least: header background, header text color, accent (links and the other accent uses of spec 002 `color`), accent hover, a rule under the header (color and thickness, or none), page background, body text color, sidebar background, and heading, body, and code fonts.
- **FR-004**: The MkDocs adapter MUST support the Material palette options (primary and accent colors, one or two color schemes with the scheme toggle) and heading, body, and code fonts.
- **FR-005**: The gfm adapter MUST support colors and fonts of its locally rendered view (the pandoc HTML used for checks, tarballs, and the PDF) and MUST say in its documentation that GitHub's own rendering of the pages cannot be themed.
- **FR-006**: A project theme MAY set the PDF values, in one shape shared by all adapters: title band background, title band text color, the rule under the band (color or none), accent, and heading, body, and code fonts. An unset title band background MUST default to the theme's header background where the adapter has one; every other unset PDF value MUST fall back to today's PDF styling. The band shows the guide's logo when it has one. A guide without a logo (every MkDocs and gfm guide today) MUST get a band when its theme sets a band background, directly or through the header background default, showing the guide title in the band text color; otherwise its title page stays as today. Links and other inline elements inside printed headings keep the body font, as `branding.theme: neutral` prints them today.
- **FR-007**: Fonts used by a project theme MUST be vendored in the guide project with a license file next to them. Validation MUST fail for a font without a license file and for a font given as a remote URL.
- **FR-008**: A site built with a project theme that sets fonts MUST make no request to a third-party font host. For Antora this extends the spec 003 property; for MkDocs, Material's default font loading MUST be turned off when the theme sets fonts. Theme stylesheets MUST NOT reference remote resources: validation MUST fail for any reference (`@import` in either form, `url()`, or a string in `image-set()`) whose target is not a file inside the project theme, naming the file and the reference.
- **FR-009**: The Antora `wordmark` MUST be rendered in the theme's heading font and header text color when a project theme sets them, with the glyph coverage check of spec 003 applied to that font. Without a project theme, the wordmark MUST render as today.
- **FR-010**: Validation MUST warn (not fail) when a color pair of the theme falls below a contrast ratio of 4.5:1: body text on page background, header text on header background, links on page background, and body text on the background of secondary areas (the sidebar in Antora, code blocks in MkDocs and gfm). The mapping of a design intent (FR-027) MUST leave an option open when its pair falls below that ratio.
- **FR-011**: A build MUST read the project theme only: no network request for theme content, no model call, and for identical inputs a byte-identical site and an identical PDF (as defined in FR-013).
- **FR-012**: A project theme MUST contain data only, defined as an allow-list of file types: stylesheets (`.css`), font files (`.woff2`, `.woff`, `.ttf`, `.otf`), license texts (`.txt`, `.md`), data files (`.yaml`, `.yml`, `.json`), and images (`.svg`, `.png`, `.jpg`, `.webp`). Validation MUST fail for any other file and name it, so scripts, templates, Handlebars helpers, and build hooks never reach a build through a theme. Because an SVG file can carry code and remote references, validation MUST also fail for an SVG file that contains a `<script>` or `<foreignObject>` element, an `on*` event attribute, or an `href`, `xlink:href`, or `url()` whose target is neither inside the same file nor a file inside the project theme, naming the file and the problem. The same check MUST cover `<style>` elements and `style` attributes in the SVG file with the rules of FR-008, and MUST fail for an animation element (`<animate>`, `<set>`) that targets `href` or `xlink:href`.

**Backward compatibility and migration**

- **FR-013**: A guide without a project theme MUST build a site byte-identical to its build before this feature, for every adapter, and an identical PDF. Two PDFs are identical when they have the same number of pages and every page renders to the same image; file metadata such as creation dates does not count.
- **FR-014**: Two built-in packs MUST ship with the plugin. `base` is each backend's own look with no overrides: native for Antora, MkDocs, and gfm, it sets no colors or fonts, so it follows the backend's look when that changes. `neutral` is the look of spec 003: native for Antora; for MkDocs and gfm the deterministic mapping of its design intent (FR-027) MUST set every option without the drafting step, so it works offline. In Antora, adopting `base` MUST produce the same site and PDF as `branding.theme: stock` does today, and adopting `neutral` the same as `branding.theme: neutral`. In MkDocs and gfm, adopting `base` MUST produce the same site and PDF as a guide without a project theme.
- **FR-015**: Validation MUST fail when a guide sets both a project theme and `branding.theme` or `branding.color`, and say that colors and fonts come from the project theme. `branding.theme` and `branding.color` MUST keep working unchanged in guides without a project theme.
- **FR-016**: Evolve MUST offer to migrate a guide from `branding.theme` and `branding.color` to the equivalent project theme (the built-in pack plus the accent), show the change, and apply it only after approval. Logo, alt text, footer, and favicon MUST stay in the `branding` block.

**Theme packs and the catalog**

- **FR-017**: Theme packs MUST live in one central repository, separate from the cc-guide repository and released independently of the plugin. The built-in packs (FR-014) MUST also ship with the plugin, so they are available without the catalog; listing, adopting, and updating a built-in pack always uses the installed plugin's copy. New packs and pack changes MUST arrive through reviewed pull requests.
- **FR-018**: Every pack MUST have a manifest with: name, title, one-line description, version, author, license (covering the pack and every font in it), and the supported backends. Each backend entry MUST name the adapter contract it targets, whether its variant is native, mapped, or drafted (FR-020), and a preview image.
- **FR-019**: Every pack MUST have a backend-neutral design intent: color roles (header background, header text, accent, rule, page background, body text, and surface, the background of secondary areas such as the sidebar and code blocks), fonts (heading, body, code), a default scheme and optionally a second one (light or dark), and a short prose description of the look. The pack check (FR-022) MUST fail when a color role or a font is missing. The built-in `base` pack is the only exception: it has no design intent, because it sets nothing and is native for every adapter (FR-014).
- **FR-020**: A pack's manifest MUST declare at least one backend. Each declared backend is native (the pack has a variant for it), mapped (the adapter's mapping of the design intent sets every option, so no drafting is needed), or drafted (the mapping leaves gaps, and the pack author has adopted the design intent for that backend and checked the result). A pack MAY have native variants for any subset of backends. Because every pack has a design intent, a pack MAY also be adopted for a backend its manifest does not declare, through the mapping and drafting steps (FR-027, FR-028).
- **FR-021**: The catalog MUST publish an index that aggregates the manifests, so a guide command can list packs without fetching every pack. For each pack the index MUST also hold the design intent and a checksum of every file. Create and evolve MUST read the index and the packs from the catalog's latest release, so a merged pack becomes visible with the next catalog release. An environment variable MUST be able to point both commands at another catalog with the same layout, given as a URL or a local directory (for tests and forks); `guide.yaml` has no setting for it.
- **FR-022**: cc-guide MUST provide a pack check, runnable by a pack author and by the central repository on every pull request, that fails for an incomplete manifest, an incomplete design intent, a font without a license, any file outside the allow-list of FR-012, an SVG file with code or a remote reference (FR-012), a remote reference in a stylesheet (FR-008), a native backend without a variant, a backend declared mapped whose mapping leaves an option unset, and a native or mapped variant that fails to build on its backend. The pack check MUST NOT call a model: it reports a drafted backend with the options the mapping leaves unset, and does not build it.

**Discovery and adoption**

- **FR-023**: `/guide:create` MUST ask for the theme after the format question and list, in this order: the built-in packs for the chosen format; the packs whose manifest declares the format, marked native, mapped, or drafted; the other packs as a separate group, each marked mapped or drafted by running the format's mapping on its design intent; and the option to write a project theme later.
- **FR-024**: When the catalog cannot be reached, create and evolve MUST say so in one line, offer the built-in packs and a project theme, and continue.
- **FR-025**: Adopting a pack MUST copy the pack's variant for the guide's backend (native, mapped, or drafted) into the project theme, together with the fonts and licenses it uses, and record in `guide.yaml` the pack name, version, how the variant was obtained (native, mapped, or drafted), and a checksum of every adopted file.
- **FR-026**: Adoption MUST refuse a pack whose files do not match the checksums in the catalog index (FR-021), and a native variant whose adapter contract does not match the guide's toolkit, offering the mapping and drafting steps (FR-027, FR-028) in the second case.
- **FR-027**: Each adapter MUST map a pack's design intent to its theme options deterministically (the same intent gives the same project theme). This mapping MUST be part of the adapter contract, so a future adapter provides its own.
- **FR-028**: Where the mapping cannot set an option the adapter declares, a drafting step owned by cc-guide (not shipped in any pack) MAY propose a value; an option it leaves unset keeps the backend's default. Before writing anything, it MUST show the proposed project theme and a rendered preview, and it MUST write the project theme only after the author approves. The preview MUST consist of screenshots of the guide's start page and one content page when the guide has them, otherwise of a fixed sample page that ships with cc-guide, and of the PDF title page. It MUST be rendered with the guide's backend in a temporary copy outside the guide project.
- **FR-029**: `/guide:evolve` MUST list the packs for the guide's backend and adopt another pack on request, showing the files of the project theme that change and writing nothing before approval.
- **FR-030**: Evolve MUST report a newer catalog version of the adopted pack, mark every file of the project theme whose checksum differs from the one recorded at adoption as changed by the author, show the difference between the new variant and the current project theme, and adopt the update only after approval, file by file: a file the author did not change MUST be replaced by the new variant's file (or removed when the new variant drops it), and for each file the author changed, evolve MUST show both versions and let the author keep their file or take the pack's. The origin then records the new version and the new variant's checksums, so a kept file stays marked as changed by the author. For a drafted variant, the update MUST go through the drafting step again (FR-028), with the current project theme shown next to the new draft.
- **FR-031**: The create intake MUST keep asking the Antora branding questions of spec 003 (logo, wordmark, footer); the theme question replaces only the fixed `theme: neutral`. When the author declines a theme, create MUST write `branding.theme: neutral` as today. When the author picks the built-in `neutral` pack, create MUST adopt it into a project theme instead. Both give the same site and PDF (FR-014); only the adopted theme can be edited and updated as a project theme, and the documentation MUST say so.

**Documentation and versions**

- **FR-032**: The documentation MUST describe project themes per adapter, the PDF values, fonts and licenses, packs and their manifest and design intent, adoption, drafting, switching and updating, the migration from `branding.theme` and `branding.color`, and how to contribute a pack.
- **FR-033**: The toolkit version, the plugin version, and the marketplace entry MUST move to the next minor version.

### Key Entities

- **Project theme**: the colors and fonts of one guide, in its adapter's theme options, plus the shared PDF values and the vendored fonts with licenses. The only theme input a build reads.
- **Theme origin** (in `guide.yaml`): the pack name and version the project theme was adopted from, how the variant was obtained (native, mapped, or drafted), and a checksum per adopted file; nothing for a hand-written theme.
- **Theme pack**: a manifest, a design intent, optional native variants per backend, vendored fonts with licenses, and preview images. Data only.
- **Design intent**: color roles, fonts, default and optional second scheme, and a prose description; the backend-neutral core of a pack.
- **Native variant**: a pack's ready-made project theme for one backend, tied to an adapter contract.
- **Catalog index**: the aggregated manifests, design intents, and file checksums of every pack in the central repository, used for listing and filtering by backend.
- **Adapter theme contract**: the theme options an adapter declares and its deterministic mapping from a design intent to them.
- **Built-in pack**: a pack shipped with the plugin, available offline: `base` (each backend's own look, no overrides, native for every adapter) and `neutral` (the spec 003 look, native for Antora, mapped elsewhere).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The debaser guide, after adopting a theme without Red Hat colors and fonts, shows no `#e00` rule, no `#151515` header (unless the theme sets it), and no Red Hat font on any page or in the PDF.
- **SC-002**: The three fixture kinds of User Story 2 (no block, branded without theme, neutral theme), and a MkDocs and a gfm fixture without a theme, build byte-identical site output and identical PDFs (FR-013) before and after the change.
- **SC-003**: Two consecutive builds of a themed guide on the same inputs produce a byte-identical site and an identical PDF (FR-013), and neither build makes a network request for theme content or fonts.
- **SC-004**: An author switches an existing guide to another pack and sees the result in the built site with one evolve run and one rebuild, without editing any file by hand.
- **SC-005**: 100% of the packs that declare a backend as native or mapped adopt into a fixture guide of that backend and build without errors (checked by the central repository on every merge, without a model).
- **SC-006**: Every drafted variant is shown with a rendered preview before it is written; in tests, declining leaves the guide project byte-identical to its state before the run.
- **SC-007**: A themed page makes zero requests to a third-party font host (counted in a browser test) for every adapter that builds a site.

## Assumptions

- The layout of each backend is unchanged: Antora keeps its pinned UI bundle and its overlay mechanism; theme files for Antora are generated overlay files, as the branding of specs 002 and 003 is.
- Logos, alt text, footers, and favicons stay in the `branding` block and are not part of themes or packs in this iteration.
- The Red Hat hat and the Red Hat wordmark in the `logo_text` layout keep their fixed colors; only the product name follows the theme.
- Backends without a scheme switch use the scheme the theme marks as default; a dark scheme for Antora is not a goal.
- Admonition colors in the site and the PDF keep their current styling; a theme may override them later through the backend's own options where it declares them.
- The drafting step uses the model of the running cc-guide session at adoption time; no build, check, or CI job depends on a model.
- The catalog is fetched over the network only by create and evolve, and only to list and adopt packs; the fetch is read-only and needs no credentials for a public repository.
- Pluggable backends are a separate feature; this feature only defines the adapter theme contract they will implement.
- The repeated name in the Antora header is fixed separately ([#11](https://github.com/rhuss/cc-guide/issues/11)).

## Out of Scope

- Layout changes, and replacing or forking the Antora UI bundle.
- Pluggable backends themselves (see Assumptions).
- Listing packs from several catalogs at once; the override of FR-021 replaces the central catalog.
- Logos and favicons in packs.
- Designing the actual debaser theme.
- The repeated name in the Antora header ([#11](https://github.com/rhuss/cc-guide/issues/11)).
