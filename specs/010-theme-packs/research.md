# Research: Project themes and theme packs

All unknowns of the plan are resolved here. Facts marked "measured" come from the pinned UI bundle v2.0.3, MkDocs Material 9.7.7, or a spike run on 2026-12-23.

## R1: Where a project theme lives

**Decision**: one directory `theme/` in the guide root with `theme/theme.yaml`, plus fonts, licenses, optional stylesheets, and images next to it. A guide has a project theme exactly when `theme/theme.yaml` exists. The origin (pack, version, variant, checksums) is a `theme` block in `guide.yaml`; a hand-written theme has none.

**Rationale**: the spec's edge cases already name `theme/helper.js`; a directory gives relative font and image paths, and a file-level update (FR-030) needs files.

**Alternatives**: a `theme` block with all values in `guide.yaml` (fonts still need a directory, and FR-030 works per file); one file per adapter (a guide has one adapter).

## R2: One file shape, options per adapter

**Decision**: every `theme.yaml` has the same top-level shape (`colors`, `alternate`, `fonts`, `stylesheets`, `pdf`). Which color options exist is declared per adapter in the `theme` block of `adapter.yaml`. See [contracts/theme-file.md](contracts/theme-file.md) and [contracts/adapter-theme.md](contracts/adapter-theme.md).

**Rationale**: the parser, the validator, and the diff are shared; the options stay the adapter's own (FR-002).

## R3: The mapping is declarative

**Decision**: `adapter.yaml` states for each color option which design intent role it comes from (`from`), an optional `shade` factor, and an optional `contrast` partner. `theme.py` holds one generic interpreter. An option is a **gap** when it has no `from`, or when the mapped value misses 4.5:1 against its `contrast` partner.

**Rationale**: a future adapter brings its mapping without toolkit code (FR-027), and mapping is a pure function, so it is deterministic. The contrast rule makes "cannot set" concrete: every intent has all roles (FR-019), so with the three current adapters a gap appears only when a color pair is not readable on that backend. Native variants still only warn (FR-010).

**Alternatives**: Python mapping functions per adapter (the vendored toolkit is format-neutral and an adapter directory holds no code); no gaps at all (the drafting step could never run).

## R4: Applying a theme per backend without changing existing guides' build files

A toolkit refresh replaces `tools/guide/` only. The guide's Makefile, `mkdocs.yml`, and `pandoc/` scripts stay as they are.

- **Antora**: `branding.render` already builds the overlay for each view, and `playbook.py` runs before every build. The project theme joins that overlay. A guide with a theme but no `branding` block also gets a generated playbook, without `navbar_logo`.
- **MkDocs** (measured in a spike with the pinned requirements): `define_env` in `tools/guide/mkdocs_macros.py` can set `theme.font: false`, set `theme.palette`, and insert a stylesheet at the front of `extra_css`; `on_post_build` can copy files to `site_dir`. Both views and `print_page.html` pick it up, and no page references Google Fonts. No build file changes.
- **gfm**: `pandoc/render.sh` has no toolkit hook. New guides get one line that calls `theme.py apply-gfm "$out"` when `theme/theme.yaml` exists; it appends the theme's CSS to `_assets/page.css` and copies its files to `_assets/theme/`. Existing guides get the line from evolve, shown and approved like the `visuals` Makefile targets. Validation fails for a gfm theme when `pandoc/render.sh` lacks the call, so a theme is never silently ignored.

**Alternatives**: changing every scaffold Makefile (existing guides would need edits for all three formats).

## R5: File layout in the built site

**Decision**: theme files keep their relative paths under one directory: `_/theme/` (Antora), `assets/theme/` (MkDocs), `_assets/theme/` (gfm). The generated stylesheet is `guide-theme.css` in that directory (gfm appends to `page.css` instead); the name is reserved in `theme/`. Data files (`.yaml`, `.yml`, `.json`) are not published; licenses are, because the OFL requires them to travel with the fonts.

**Rationale**: `url(fonts/x.woff2)` works unchanged in author stylesheets.

## R6: Antora selectors

**Decision**: `contract.yaml` gains `theme_selectors`: per option the selectors, the property, and the stock value in `css/site.css`. `branding.py contract` checks them like the accent selectors.

**Rationale** (measured): the bundle's stylesheet is compiled. It declares custom properties, but the rules carry literal values (`.navbar{background:#151515;color:#fff;font-family:Red Hat Display,...}`), so setting `--navbar-background` has no effect and selectors must be overridden. Derived shades (menu background, hover) are the header background mixed with 8 percent and 16 percent of the header text color.

## R7: Fonts

- Any of `.woff2`, `.woff`, `.ttf`, `.otf`, variable or static, with an explicit weight or weight range per file.
- When a theme sets at least one font, the site loads none from a third party: Antora drops the three Google Fonts links (as neutral does), and MkDocs sets `theme.font: false`. A role the theme leaves out then falls back to the body font (heading) or to a generic system stack (body, code), never to a Red Hat font.
- When a theme sets no font, font loading stays as the backend does it today, so `base` changes nothing.

## R8: Wordmark in the theme's heading font

**Decision**: `_outline` takes a font file and a weight instead of always instancing Red Hat Display. The wordmark uses the heading face that covers weight 500, else the closest one; `logo_text` uses 700. Without a heading font they use the body font (R7), and Red Hat Display only when the theme has neither. The glyph check reads the font's character map with fontTools.

fontTools is declared only in `branding.py`, `playbook.py`, and now `theme.py` (spec 003 research R4). `guidecfg.py` and `check.py` keep `pyyaml` only; when fontTools cannot be imported, `theme.glyph_problems` runs `uv run --quiet <theme.py> glyphs --root <root>` with the module's own path and reads its lines.

## R9: What "the same site" means for the built-in packs (FR-014)

**Decision**: a guide without a theme is byte-identical (FR-013). For an adopted `neutral`, "the same" means every page renders to the same image in Chromium at 1280 px, the same font files are served, and the PDF is identical as FR-013 defines it. The stylesheet is named `theme/guide-theme.css` instead of `css/theme-neutral.css`, so page bytes differ in that link. `base` sets nothing: no stylesheet is generated.

## R10: PDF

**Decision**: every build writes `build/theme/theme.json` with the resolved PDF values and font faces (absolute paths). `print-pdf.mjs` reads it when `theme/theme.yaml` exists and stops with `theme output missing; run make check` when it does not. Without a theme the current code path runs unchanged.

PDF fonts refer to the theme's font roles (`heading_font: heading`). An unset PDF value keeps today's styling, except the band background, which defaults to the theme's header background (FR-006). The mapping sets all PDF values.

Two PDFs are compared by rendering every page with `pypdfium2` (test dependency, through `uv run --with`) and comparing the pixels.

## R11: Remote references and code in theme files

**Decision**: standard library only.

- CSS: a small tokenizer after CSS Syntax Level 3 (comments, strings, escapes, url tokens, functions, at-keywords), not regular expression passes. Decoding escapes before removing comments, or removing comments before reading strings, both hide a URL: `a{--x:\2f\2a ;background:url(https://x);--y:\2a\2f }` and `a{content:"/*";background:url(https://x);--y:"*/"}`. An escape is decoded only inside the token it belongs to and never starts a comment or a string. From the tokens, collect `@import` targets (string and `url()`), every `url()` and `src()`, and every string inside `image-set()` and `-webkit-image-set()`. An unterminated comment or string, or a bad url token, is itself a problem (`cannot be read as CSS`), so the scan fails closed. A target must be a relative path, resolved from the file that holds it, to an existing file inside `theme/`. `data:` targets fail too: the rule is "a file inside the project theme".
- SVG: reject a DOCTYPE or entity declaration first (entity expansion) and every processing instruction except the XML declaration (`<?xml-stylesheet href="https://..."?>` loads a remote stylesheet, and `xml.etree` drops it silently, so an `expat` handler looks for it), then parse with `xml.etree`. Check `url()` in every attribute value, also in presentation attributes such as `fill` and `filter` (FR-012), with the same tokenizer; there only the references count, and an unterminated string is no problem, because attributes such as `aria-label` hold plain text. Fail on `script` and `foreignObject` in any namespace, `on*` attributes, `href` or `xlink:href` that is neither `#fragment` nor a file inside `theme/`, `animate` or `set` whose `attributeName` is `href` or `xlink:href`, and apply the CSS rules to `<style>` text and `style` attributes. In an SVG, `url(#fragment)` is allowed everywhere, because it stays in the same file. An SVG that does not parse fails.
- Symbolic links inside `theme/` fail.
- Every path in a theme or a pack matches `[A-Za-z0-9._/-]+`, because file names reach generated CSS (`url("...")`) and the PDF printer. The font manifest of spec 003 restricts its names in the same way.

## R12: Pack format and catalog transport

**Decision**: a pack is a directory (`pack.yaml`, `intent.yaml`, `variants/<backend>/`, `fonts/`, `previews/`). A catalog is a flat set of files: `index.json` plus one `<name>-<version>.zip` per pack. The default location is `https://github.com/rhuss/cc-guide-themes/releases/latest/download`; `CC_GUIDE_THEME_CATALOG` replaces it with a URL or a directory.

**Rationale**: GitHub serves release assets of the latest release under one fixed URL without credentials or API limits, assets cannot have subdirectories, and a directory with the same files works for tests. The index carries the design intents, so listing can mark packs mapped or drafted without fetching them (FR-021, FR-023). When a release happens between reading the index and fetching a pack, the checksums do not match and adoption refuses the pack.

**Limits**: 5 s connect timeout and 30 s total for the index, 20 MB per pack unpacked, zip entries with absolute paths, `..`, or links are refused, https only for URLs (`http://127.0.0.1` and `http://localhost` are allowed for tests).

**Open for the author**: the repository does not exist yet. Creating it is an outward action and needs approval (see plan, Rollout). Until then the catalog is unreachable and create and evolve offer the built-in packs (FR-024).

## R13: Built-in packs

**Decision**: `guide/themes/base/` and `guide/themes/neutral/`, read only from the installed plugin. `neutral` carries its own copy of the six Red Hat fonts (227 KB); a test asserts that they equal `guide/adapters/antora/branding/fonts/`.

**Alternatives**: a symbolic link (not preserved by every plugin install path); one shared directory (a pack must be self-contained, and `branding.theme: neutral` still needs the adapter's copy).

## R14: Adoption is stage, show, apply

**Decision**: `themepack.py stage` writes the proposed `theme/` and a `stage.json` into a temporary directory outside the guide; `diff` shows it; `apply` copies it into the guide. Create, switching, updating, drafting, and migration all use this path. `stage.json` records a checksum of the guide's current `theme/` and `theme` block, and `apply` refuses when they changed in between.

**Rationale**: "writes nothing before approval" (FR-028 to FR-030, SC-006) holds by construction, and the drafting step only edits the staged copy.

`guide.yaml` is edited as text (the top-level `theme:` block, and for a migration the `theme` and `color` lines inside `branding:`), so comments survive.

## R15: Drafting and preview

**Decision**: a new internal skill `guide:theme` holds the conversation (list, choose, draft, preview, approve) and is used by create and evolve. The scripts never call a model. For a gap the model proposes a value and sets it with `themepack.py fill`.

The preview (`themepreview.py`) copies the guide without `build/`, `dist/`, `.git`, and `.guide/` to a temporary directory (for an embedded guide the host repository's files from `git -C <host top level> ls-files -co --exclude-standard -z`, with the guide at its relative path, because the front page and its images live outside the guide directory), links `node_modules`, runs `git init` at the top of the copy with one commit (Antora reads content from git), places the staged theme, and runs `make site` and `make print-pdf`. It shoots the start page and one content page with `shoot.mjs`. When the guide has no content page yet, it adds the sample page `tools/guide/theme-sample/<format>`. The PDF title page comes from the environment variable `CC_GUIDE_TITLE_IMAGE=<file>`, which `print-pdf.mjs` reads and which passes through `make print-pdf`: the Makefiles of existing guides forward no extra options, and a toolkit refresh does not change them. No PDF rasterizer is needed at run time. The image is written after the wait for pending images and before the check for broken ones, and the preview counts a failed `make print-pdf` as success once the file exists: `make pdf` already fails for an embedded guide whose README shows an image of the host repository (`embed.py stage` rewrites it to a page link), and repairing that would change the output of guides without a theme (FR-013). That bug is out of scope here and recorded in the manual run (T035).

In create, a drafted variant is previewed after the scaffold and `npm install`, before the scaffold commit.

## R16: Versions

Plugin and marketplace 0.8.0 (from 0.7.0), toolkit 0.10.0 (from 0.9.0).
