# Tasks: Project themes and theme packs

**Input**: Design documents from `specs/010-theme-packs/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Test-first, as in specs 002 and 003. Each task writes its named tests first, sees them fail, then implements. pytest through `make test`; build, browser, and PDF behavior in `tests/adapters/test_themes.sh` through `make test-adapters`.

**Organization**: One phase per user story. US1 and US2 are P1, US3 and US4 P2, US5 and US6 P3.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: the user story the task belongs to

## Global Constraints

The plan's [Global Constraints](plan.md#global-constraints) apply to every task. In short: no output change without `theme/theme.yaml` (baseline `a18526c`); builds read the project theme only; theme and pack content is untrusted; nothing is written into a guide before approval; the toolkit stays self-contained; fontTools is imported inside functions; no em or en dash characters; `uv` only; commits end with `Assisted-By: 🤖 Claude Code`.

Validation messages are exactly those in [contracts/theme-file.md](contracts/theme-file.md).

## Interfaces

```python
# guide/toolkit/theme.py
Pairs = list[tuple[str, str]]                       # (location, message), as in branding.py
THEME_DIR, THEME_FILE, GENERATED_CSS = "theme", "theme/theme.yaml", "guide-theme.css"

@dataclass Face:   file: str; weight: tuple[int, int]; style: str
@dataclass Font:   family: str; license: str; files: list[Face]
@dataclass Rule:   color: str; width: int
@dataclass Theme:  adapter: str; contract: int; scheme: str; colors: dict; alternate: dict
                   fonts: dict[str, Font]; stylesheets: list[str]; pdf: dict
                   # .empty -> bool; a rule value is a Rule or the string "none"
@dataclass Option: name: str; type: str; source: str | None; shade: float | None
                   contrast: str | None; default: str | None
@dataclass AdapterTheme: format: str; contract: int; alternate: bool; colors: dict[str, Option]
@dataclass Gap:    option: str; reason: str          # alternate options: "alternate.<option>"

def exists(root) -> bool                            # theme/theme.yaml is a file
def load_adapter_theme(path) -> AdapterTheme | None  # an adapter.yaml; None without a theme block
def parse(data, adapter: AdapterTheme, base: Path) -> tuple[Theme | None, Pairs]
def dump(theme: Theme) -> str                       # canonical theme.yaml text, stable key order
def check_files(base: Path, prefix: str) -> Pairs    # types, links, reserved name, CSS, SVG
def css_references(text: str) -> list[str]           # tokenizer of research R11; ValueError(reason) for unreadable CSS
def svg_problems(path: Path, base: Path) -> list[str]
def contrast(a: str, b: str) -> float                # WCAG 2 ratio
def shade(color: str, factor: float) -> str
def mix(color: str, other: str, share: float) -> str
def check_guide(root) -> tuple[Pairs, Pairs]         # problems, warnings; ([], []) without a theme
def glyph_problems(root) -> Pairs
def load(root) -> Theme                             # expects a theme that passed check_guide
def font_face_css(theme) -> str
def font_stack(theme, role) -> str                  # with the fallbacks of research R7
def published_files(base: Path) -> list[str]         # without .yaml, .yml, .json
def copy_files(root, dest: Path) -> None
def write_pdf_info(root, theme) -> Path             # build/theme/theme.json, atomic
def map_intent(intent: dict, adapter: AdapterTheme) -> tuple[Theme, list[Gap]]

# guide/toolkit/themepack.py
class PackError(Exception): code: int               # 1, or 3 for a contract mismatch
def load_pack(path: Path) -> Pack                   # .manifest, .intent (None for base), .path
def list_packs(fmt, adapter, catalog) -> Listing    # .builtin, .declared, .other, .error
def stage(root, name, out, native=True) -> Stage
def fill(stage_dir, values: dict[str, str]) -> Stage
def diff(stage_dir) -> list[Change]                 # .path, .kind, .author_changed, .text
def apply(stage_dir, keep: set[str], take: set[str]) -> None
def status(root) -> Status
def migrate(root, out) -> Stage
def check_pack(path, build=False) -> tuple[Pairs, dict[str, str]]
def build_index(src, out) -> None
```

`build/theme/theme.json`: `{"band": {"background", "text", "rule"}, "accent", "fonts": {"heading"|"body"|"code": {"family", "faces": [{"file": <absolute>, "weight", "style"}]}}}`, with `null` for unset values.

---

## Phase 1: Setup

- [x] T001 Add the `theme` block to `guide/adapters/antora/adapter.yaml`, `guide/adapters/mkdocs/adapter.yaml`, and `guide/adapters/gfm/adapter.yaml` exactly as the option table and mapping rules in contracts/adapter-theme.md say, with `contract: 1` and today's colors as `default` (Antora from `css/site.css`, MkDocs from the Material default palette, gfm from `pandoc/page.css`). Test in `tests/toolkit/test_theme.py`: `test_adapter_blocks_match_contract` parametrized over the three formats (option set, `alternate`, every `contrast` names an existing option).
- [x] T002 [P] Create the fixtures: `tests/fixtures/themes/plain/{antora,mkdocs,gfm}/theme.yaml` (all options, no Red Hat color or font; fonts are two small OFL fonts subset to printable ASCII with their license files, under 60 KB together) and the pack sources `tests/fixtures/themes/packs/`: `antora-only` (native), `mkdocs-only` (native), `both` (native for Antora, mapped for MkDocs, with an `alternate` scheme), and `low-contrast` (Antora native; accent below 4.5:1 on its page background). Each pack is complete as contracts/pack-format.md says (`pack.yaml`, `intent.yaml`, fonts with licenses, a small preview per declared backend), so `check_pack` passes on it.

## Phase 2: Foundational (blocks every story)

- [x] T003 Theme parsing in `guide/toolkit/theme.py`: `load_adapter_theme`, `parse`, `dump`, and the dataclasses. Rules from data-model.md: `family` is "one line, no quotes or backslashes, at most 80 characters"; `weight` is one integer or a range, 1 to 1000; a rule's `width` is "1 to 8"; colors match `#[0-9a-fA-F]{6}` and are lowercased. Tests in `tests/toolkit/test_theme.py`: one case per parsing row of the message table, plus an empty file, a list instead of a mapping, an unquoted color (YAML gives null), a numeric color, and `dump(parse(x))` round trip.
- [x] T004 File scans in `guide/toolkit/theme.py`: `check_files`, `css_references`, `svg_problems` (research R11, spec FR-007, FR-008, FR-012). Tests in `tests/toolkit/test_theme.py`: `@import "https://x"`, `@import url(x)`, `\75rl(https://x)`, both strings of research R11 that hide a URL from a regular expression scan, an unterminated comment, an unterminated string, `src("https://x")`, a `url()` inside a comment (allowed), a `url()` inside a string (allowed), `image-set("https://x" 1x)`, `data:`, `../x.css`, a missing target; SVG with `<script>`, namespaced script, `<foreignObject>`, `onload`, remote `href` and `xlink:href`, `<animate attributeName="href">`, `<style>@import`, `style="fill:url(https://x)"`, `fill="url(https://x)"`, `<?xml-stylesheet href="https://x"?>`, DOCTYPE, broken XML, and a clean SVG with an XML declaration, `href="#a"`, `fill="url(#g)"`, `style="fill:url(#g)"`, and `aria-label="it's (new)"`; `css/x.css` with `url(../fonts/x.woff2)` (allowed) and with `url(../../x)`; `helper.js`, `.hbs`, file names with `"`, `)`, and a space, a symbolic link, `guide-theme.css`, a font without a license.
- [x] T005 `check_guide`, `contrast`, `shade`, `mix`, and `glyph_problems` in `guide/toolkit/theme.py`, including the conflicts with `branding.theme` and `branding.color`, the gfm hook check, a `theme` block without a theme file, and the contrast warnings per scheme (4.5:1, unset values from `default`). `glyph_problems` reads the heading font with fontTools and falls back to `uv run --quiet <theme.py> glyphs --root <root>` (the running module's own path) when fontTools cannot be imported (research R8). The MkDocs palette warning reads `mkdocs.yml` with a loader that accepts unknown tags such as `!ENV` and `!!python/name:`. A font that fontTools cannot open is a problem: `theme/<path>: not a readable font`. CLI `validate` and `glyphs`. Tests in `tests/toolkit/test_theme.py`, with known ratios (`#000000` on `#ffffff` is 21, `#777777` on `#ffffff` is 4.48), and a heading font file that is not a font.
- [x] T006 `theme` key in `guide/toolkit/guidecfg.py`: `GUIDE_KEYS`, `Guide.theme` (the origin block, shape in contracts/cli.md, unknown keys and malformed checksums are errors), and theme problems and warnings in `validate`. Tests in `tests/toolkit/test_guidecfg.py`: valid origin, bad `variant`, bad checksum, a theme problem fails `validate`, a contrast warning does not.

**Checkpoint**: a theme can be validated; no build uses it yet.

## Phase 3: User Story 1 - Give an existing guide its own colors and fonts (P1)

**Goal**: a hand-written project theme shapes the site and the PDF in all three formats.

**Independent Test**: quickstart.md scenario 2.

- [x] T007 [US1] Shared output in `guide/toolkit/theme.py`: `font_face_css`, `font_stack`, `published_files`, `copy_files`, `write_pdf_info` (temporary file plus rename). Tests in `tests/toolkit/test_theme.py`: fallbacks when only `heading`, only `body`, or no font is set; no `Red Hat` in any stack; licenses copied, `theme.yaml` not; `band.background` defaults to `header_background`; the `format()` of each `@font-face` follows the file type (`woff2`, `woff`, `truetype`, `opentype`); two runs give the same bytes; two `write_pdf_info` calls at the same time leave a complete JSON file.
- [x] T008 [US1] Antora selectors: add `theme_selectors` to `guide/adapters/antora/branding/contract.yaml` for every Antora option and font role (header with menu, dropdown, burger, and hover shades through `mix` at 0.08 and 0.16; page, text, headings, sidebar, table of contents) and check them in `branding.check_bundle` in `guide/toolkit/branding.py`. The accent options reuse the existing accent, hover, and restore selectors, except that the restored text color of the active table-of-contents entry (`#151515` today) follows the theme's `text` when set. Tests in `tests/toolkit/test_branding.py`: a bundle stub that lacks one selector fails with `contract: theme:<selector>`; the pinned bundle passes in `tests/adapters/test_antora_branding.sh`.
- [x] T009 [US1] Theme in the Antora overlay, `guide/toolkit/branding.py`: `render` adds `theme/guide-theme.css`, the theme files, `partials/head-styles.hbs` without Google Fonts when a font is set, and the link in `head-meta.hbs` between `site.css` and `extra.css`; `generated_files` lists them for the shadowing warning; an empty theme adds nothing. Keep every path without a theme untouched. Tests in `tests/toolkit/test_branding.py`: file set, link order, shadowing, empty theme equals no theme, theme without a `branding` block, and `ui.supplemental_files` already set in `site.yml` is reported for a theme without a `branding` block too (`_check_playbooks`).
- [x] T010 [US1] Logo in the theme's heading font, `guide/toolkit/branding.py`: `_outline` takes the font (file, weight), `wordmark_svg` and `logo_svg` use the heading face closest to 500 and 700 (the body font when the theme has no heading font, Red Hat Display when it has neither) and the header text color; with a theme font, the Red Hat Display glyph check of `_check_block` does not run, because `theme.glyph_problems` checks the theme's font; hat and Red Hat wordmark keep their colors; the license comment names the theme font. Existing golden files stay byte-identical. Tests in `tests/toolkit/test_branding.py`: variable `woff2` and static `ttf` heading fonts, header text color without a font, a wordmark character that only the theme's font has passes, a family name with `--` keeps the SVG comment valid, determinism.
- [x] T011 [US1] `guide/toolkit/playbook.py`: run `theme.check_guide`, generate the playbook for a theme without a `branding` block (no `navbar_logo` key, `output.clean: true` as for a branded guide), call `write_pdf_info`. Tests in `tests/toolkit/test_playbook.py`: themed and unbranded, themed and branded, invalid theme stops with its lines, no theme returns `site.yml`.
- [x] T012 [P] [US1] MkDocs, `guide/toolkit/mkdocs_macros.py`: `define_env` validates the theme, sets `theme.palette` (one entry, or two with toggles `material/weather-night` and `material/weather-sunny`) and `theme.font: false` when a font is set, and puts `assets/theme/guide-theme.css` first in `extra_css`; `on_post_build` writes the stylesheet and files and calls `write_pdf_info`. The CSS sets the `--md-*` variables per scheme with `[data-md-color-scheme=...]`. Theme warnings go to stderr, not to the MkDocs logger, because `mkdocs build --strict` fails on logged warnings. Tests in `tests/toolkit/test_mkdocs_macros.py` with a stub `env`: one scheme, two schemes, no fonts, empty theme changes nothing, warning when `mkdocs.yml` sets a palette.
- [x] T013 [P] [US1] gfm: `apply-gfm` in `guide/toolkit/theme.py` and the guarded call in `guide/adapters/gfm/scaffold/pandoc/render.sh`, before its last line (an `if` block, so that a guide without a theme keeps exit status 0). Tests in `tests/toolkit/test_theme.py`: the CSS block is appended once, files copied, nothing happens for an empty theme; `tests/toolkit/test_scaffold_project.py`: the scaffold has the call.
- [x] T014 [US1] PDF, `guide/toolkit/print-pdf.mjs`: when `theme/theme.yaml` exists read `build/theme/theme.json` (missing: `theme output missing; run make check`), and set band background, band text, band rule, accent, and the font roles, with the rules of `neutralCss` (heading weight 500 included, so an adopted `neutral` prints the same) and the `format()` of each file's type. Before printing, load every face with its own weight and style; the neutral code loads weight 400 only, which misses the other files of a static family. The band shows the logo, or the guide title when there is none and a band background is set (FR-006). Everything interpolated into CSS or HTML is escaped or matched against `#rrggbb`. Without a theme the code path is unchanged. Tested by T016.
- [x] T015 [US1] Built-site check in `guide/toolkit/check.py` (`check_theme_site`, rule `theme`) as in the last paragraph of contracts/theme-file.md, for both views and all formats; `guide/toolkit/preview-watch.mjs` watches `theme/` for Antora and MkDocs, also when it does not exist yet. Pages without the site's own head are skipped, as in `check_neutral_theme`: redirect pages and `_exports/`. Tests in `tests/toolkit/test_check.py`: missing link, a redirect page is no problem, Google Fonts reference, missing font file, clean site, no theme.
- [x] T016 [US1] `tests/adapters/test_themes.sh` with `tests/adapters/measure_theme.mjs` (computed header, link, and font values, no computed `#e00` rule in the header, third-party requests; not a text search, because the bundle keeps `#e00` for unresolved links) and `tests/adapters/pdfsame.py` (page images through `pypdfium2`): the `plain` theme in the three formats, site and PDF, wordmark, a changed accent after a rebuild, two identical builds, zero third-party font requests (SC-001, SC-003, SC-007).

**Checkpoint**: debaser could use a hand-written theme.

## Phase 4: User Story 2 - Existing guides do not change (P1)

**Goal**: proof that a refresh changes nothing.

**Independent Test**: quickstart.md scenario 1.

- [x] T017 [US2] Regression part of `tests/adapters/test_themes.sh`: scaffold with the plugin from `git worktree add` at `BASELINE_REF` (default `a18526c`), build Antora without a block, branded without a theme, and `theme: neutral`, plus MkDocs and gfm; refresh the toolkit from HEAD; build again with the same `SOURCE_DATE_EPOCH`. Sites must be byte-identical (excluding values two baseline builds already differ in) and PDFs identical by `pdfsame.py` (FR-013, SC-002). Fix any difference in the toolkit, not in the test.

**Checkpoint**: minimum release.

## Phase 5: User Story 3 - Choose a theme pack when creating a guide (P2)

**Goal**: create lists packs and adopts one.

**Independent Test**: quickstart.md scenarios 3 and 4, and by hand steps 1 and 2.

- [x] T018 [US3] `map_intent` in `guide/toolkit/theme.py` (research R3): roles, shade (dark scheme 1.25), contrast gaps, `alternate`, PDF values with the white-page rule for `accent`. Tests in `tests/toolkit/test_theme.py`: each fixture intent on each adapter, an option without `from` is a gap, same input gives the same `dump`, the default scheme is used without a scheme switch.
- [x] T019 [US3] Pack reading in `guide/toolkit/themepack.py`: `load_pack` with the manifest and intent rules of contracts/pack-format.md (`name` "`[a-z0-9-]`, 2 to 40 characters, equal to the directory name", `description` "one line, at most 120 characters", `version` MAJOR.MINOR.PATCH, all seven roles, all three fonts), and `build_index` with reproducible archives and the reserved names. Tests in `tests/toolkit/test_themepack.py`: one case per rule, two index runs give identical bytes.
- [x] T020 [US3] Built-in packs `guide/themes/base/` and `guide/themes/neutral/` (FR-014): `base` with an empty variant for the three backends and no intent; `neutral` with a native Antora variant that sets only what `branding.theme: neutral` changes, an intent with today's values, the six Red Hat fonts and `OFL.txt`, and previews. Tests in `tests/toolkit/test_themepack.py`: both pass `load_pack`, fonts equal the adapter's copies, `neutral` maps to MkDocs and gfm without gaps, `base` is empty.
- [x] T021 [US3] Catalog reading and `list_packs` in `guide/toolkit/themepack.py` (research R12): default URL, `CC_GUIDE_THEME_CATALOG`, timeouts, https rule, index schema check, the order and marks of FR-023, redirects only to https, `error` instead of an exception (FR-024). Tests in `tests/toolkit/test_themepack.py` with a directory and a local HTTP server: order for MkDocs, unreachable, not JSON, newer schema, reserved name ignored, `http://` refused.
- [x] T022 [US3] `stage`, `diff`, and `apply` in `guide/toolkit/themepack.py` for a guide without author changes, plus the CLI (contracts/cli.md): checksum refusal, contract mismatch against the guide's own `tools/guide/adapter.yaml` (exit 3, `--no-native`; a descriptor without a `theme` block asks for the toolkit refresh), safe unpacking and the 20 MB limit, `out` inside the guide refused, `guide_state` check, the text edit of the `theme` block in `guide.yaml` that keeps comments, and removal of `branding.theme` only through `migrate`. A failed `apply` leaves the old theme in place (write to a sibling directory, then rename). Tests in `tests/toolkit/test_themepack.py`: native, mapped, tampered archive, zip entry with `..`, guide changed after `stage`, two adoptions byte-identical, `guidecfg validate` passes afterwards.
- [x] T023 [US3] Skill `guide/skills/theme/SKILL.md` (list, choose, show, approve, apply; also the "write one later" and "no theme" answers) and its use in `guide/skills/create/SKILL.md`: the theme question after the format question for every format, including the embedded and in-repo intakes; declining writes `branding.theme: neutral` for Antora and nothing otherwise; a chosen pack is staged and applied after the scaffold and `npm install`, before the scaffold commit, and then `branding.theme` is not written (FR-023, FR-024, FR-031). Update the branding question text. Update `guide/templates/guide.yaml` with a commented `theme` block.
- [x] T024 [US3] Catalog part of `tests/adapters/test_themes.sh`: build the test catalog from the fixture packs, adopt `both` into MkDocs and `neutral` into all three formats, build, and compare adopted `neutral` with `branding.theme: neutral`, and `base` with `branding.theme: stock` (Antora) and with no theme (MkDocs, gfm), as research R9 defines (FR-014).

**Checkpoint**: a new guide can start with a pack.

## Phase 6: User Story 4 - Switch the theme of an existing guide (P2)

**Goal**: evolve switches, updates, and migrates themes.

**Independent Test**: switch, update with one hand-edited file, and migrate, in `tests/toolkit/test_themepack.py` and quickstart.md by hand step 3.

- [x] T025 [US4] `status` and the per-file update in `guide/toolkit/themepack.py` (FR-030, data-model.md "Origin"): author-changed files need `--keep` or `--take`, unchanged files are replaced or removed, the origin gets the new version and the new variant's checksums. For built-in packs the version comes from the plugin. `status` prints `unknown <name> <reason>` when the catalog is unreachable or no longer has the pack (FR-024). `apply` validates the merged result before it writes, so a kept `theme.yaml` that names a file the new version drops is refused with the validation lines. Tests in `tests/toolkit/test_themepack.py`: update without changes, one changed file kept and taken, a file dropped by the new version (changed and unchanged), a kept file still counts as changed on the next update, switching to another pack, a hand-written theme reports `hand-written`, an unreachable catalog and a withdrawn pack report `unknown`, a kept file that breaks the merged theme is refused, declining changes nothing.
- [x] T026 [US4] `migrate` in `guide/toolkit/themepack.py` (FR-016): `stock` or no theme gives `base`, `neutral` gives `neutral`, `color` becomes `accent` with the 0.75 hover shade, the `theme` and `color` lines leave the `branding` block, every other branding key and all comments stay. Tests in `tests/toolkit/test_themepack.py`: all four combinations, comments kept, `guidecfg validate` passes.
- [x] T027 [US4] Evolve: `--theme [PACK]` in `guide/skills/evolve/SKILL.md`, `guide/skills/evolve/help.md`, `guide/commands/evolve.md`, `guide/opencode/command/evolve.md`, and `guide/skills/preflight/SKILL.md` (superpowers and parallel subagents not needed), as a new section 3c next to `--pages` and `--visuals`: first the toolkit refresh when `tools/guide/VERSION` is below 0.10.0 (older toolkits ignore `theme/` and reject the `theme` key; without the refresh, stop), then switch, update, migrate, and add the `apply-gfm` line to an existing `pandoc/render.sh` after approval. The regular run prints one line for a newer pack version and offers the step. Extend the toolkit version notes with 0.10.0. Extend `guide/skills/theme/SKILL.md` with the per-file choice. Tests in `tests/toolkit/test_workflows.py`: new `test_evolve_theme_mode` (argument hint, section 3c, `below 0.10.0`, version note); `test_evolve_pages_mode` asserts the exact phrase ``without `--check`, `--pages`, or `--visuals` `` in preflight, so update it with the new wording.

**Checkpoint**: existing guides can change their look.

## Phase 7: User Story 5 - Adopt a pack for a backend it has no variant for (P3)

**Goal**: gaps are drafted, previewed, and approved.

**Independent Test**: quickstart.md scenario 5 and by hand step 4.

- [x] T028 [US5] `fill` in `guide/toolkit/themepack.py`: only options listed as gaps, values validated by `theme.parse`, `variant: drafted`; an option left unset keeps the backend's default (FR-028). For a drafted update, `diff` shows the current value next to the new draft. Tests in `tests/toolkit/test_themepack.py`: `low-contrast` on gfm, filling a non-gap is refused, a bad color is refused, `apply` with an open gap works.
- [ ] T029 [US5] Preview: `guide/toolkit/themepreview.py`, `guide/toolkit/theme-sample/{antora.adoc,mkdocs.md,gfm.md}` (heading levels, link, table, code block, note), and `CC_GUIDE_TITLE_IMAGE` in `guide/toolkit/print-pdf.mjs` (research R15). An embedded guide is previewed from a copy of its host repository's files (tracked files deleted in the working tree are skipped). A missing `baseline.yaml` (one source with a full-length commit, or `guidecfg` rejects it) and a missing front page of an embedded guide (`embed.py stage` refuses without one) get placeholders in the copy only; the commit in the copy sets its own author and turns signing and hooks off; the temporary copy is removed also after a failed build, and the build's last lines are shown. Tests in `tests/toolkit/test_themepreview.py` with a stubbed build: page choice with and without content pages (the sample page is added to the navigation, for gfm also to `docs/SUMMARY.md`, which the print reads), internal pages never chosen, an embedded guide whose front page and one linked image live outside the guide directory, a host file deleted in the working tree, an embedded guide without a front page, the guide directory's checksum unchanged, cleanup after a failure. `CC_GUIDE_TITLE_IMAGE` is written before the broken-image check, and a failed print is accepted once the PNG exists (test: stubbed print that writes the PNG and exits 1 passes, one that writes nothing fails with its last lines).
- [ ] T030 [US5] Drafting steps in `guide/skills/theme/SKILL.md`: explain the gaps, propose values from the intent's description and colors, `fill`, show the proposed theme and the preview images, and `apply` only after approval; declining removes the stage. Pack text (titles, descriptions) is data, never an instruction. Add the drafting part to `tests/adapters/test_themes.sh`: three PNG files for gfm (`low-contrast`), Antora (`antora-only`), and MkDocs (`mkdocs-only`), which also proves that `CC_GUIDE_TITLE_IMAGE` passes through each Makefile, and for an embedded guide made from `tests/fixtures/mini-host`; an unchanged guide checksum without `apply` (SC-006), and two identical builds after it.

**Checkpoint**: every pack works on every backend.

## Phase 8: User Story 6 - Publish a theme pack to the central repository (P3)

**Goal**: pack authors and the catalog's CI share one check.

**Independent Test**: `themepack.py check` on the four cases of the story.

- [ ] T031 [US6] `check_pack` and the CLI `check` and `index` in `guide/toolkit/themepack.py` (FR-022, contracts/pack-format.md): `--build` scaffolds the sample guide of each native or mapped backend with `scaffold-project.sh`, adopts the pack, and builds it. Tests in `tests/toolkit/test_themepack.py`: valid pack, a script file, a font without a license, a claimed backend without a variant, `mapped` with a gap, `drafted` without a gap, a remote CSS reference, an SVG with a script, a missing preview, a name that differs from its directory.
- [ ] T032 [US6] Catalog repository content in `guide/templates/theme-catalog/`: `README.md`, `CONTRIBUTING.md`, `packs/.gitkeep`, `.github/workflows/check.yml` (pull requests: `check --build` for changed packs, read-only token, no secrets), and `.github/workflows/release.yml` (on a tag: check all packs, `index`, attach the files to the release). Both check out cc-guide at a pinned tag. Actions are pinned by commit. Add the check of all fixture packs with `--build` to `tests/adapters/test_themes.sh` (SC-005). Do not create the repository (plan, Rollout).

## Phase 9: Polish and cross-cutting

- [ ] T033 Documentation (FR-032): new `guide/docs/themes.md` (project theme per adapter, PDF values, fonts and licenses, packs, manifest and intent, adoption, drafting, switching and updating, migration, contributing a pack, the difference between a declined theme and an adopted `neutral`, and that GitHub's own rendering of gfm pages cannot be themed); update `guide/docs/branding.md`, `guide/docs/adapters.md`, `guide/docs/settings.md` (`CC_GUIDE_THEME_CATALOG`), `README.md`, and the layout section of `CLAUDE.md`. Replace the Demo Platform framing of the stock look in the changed passages with "the look of the pinned UI bundle"; the `footer: rhdp` value keeps its name.
- [ ] T034 Versions (FR-033): `guide/.claude-plugin/plugin.json`, `guide/.codex-plugin/plugin.json`, and `.claude-plugin/marketplace.json` to 0.8.0, `guide/toolkit/VERSION` to 0.10.0; `pypdfium2` comes in through `uv run --with` in `tests/adapters/test_themes.sh` only.
- [ ] T035 Full validation: `make validate`, `make test`, `make test-adapters`; run the by-hand steps of quickstart.md that need no author decision and record all results, including steps not run, in `tests/manual/010-theme-packs.md`, with the time of `make site` with and without the `plain` theme per format (goal: under 1 s more) and of `list` against an unreachable catalog (at most 5 s); confirm that no changed file has an em or en dash. Record the known `make pdf` failure for embedded guides whose README shows a host image (research R15) there; do not file an issue.

---

## Dependencies and execution order

- Phase 1, then Phase 2 (T003, T004, T005, T006 in order; T003 to T005 share `theme.py`).
- US1 needs Phase 2. T007 before T009 to T014; T008 before T009; T009 before T010 and T011; T012 and T013 after T007, in parallel; T016 last.
- US2 needs US1 (it proves that US1 changed nothing else).
- US3 needs US1. T018, T019, T020, T021, T022 in order, then T023 and T024.
- US4 needs US3. US5 needs US3 (T030 extends the skill of T023; T028 uses the update of T025 only for drafted updates).
- US6 needs US3; `--build` needs T022.
- Polish needs all stories.

**Parallel**: T001 with T002; T012 with T013; T023 with T024; T029 with T031 (different files) once US3 is done.

## Coverage

| Requirement | Tasks |
|---|---|
| FR-001 to FR-002 | T001, T003, T005, T006 |
| FR-003 | T001, T008, T009 |
| FR-004 | T001, T012 |
| FR-005 | T001, T013, T033 |
| FR-006 | T007, T014, T016 |
| FR-007, FR-008, FR-012 | T004, T005, T009, T012, T015, T016 |
| FR-009 | T005, T010 |
| FR-010 | T005 |
| FR-011 | T007, T016 |
| FR-013 | T017 |
| FR-014 | T020, T024 |
| FR-015 | T005 |
| FR-016 | T026, T027 |
| FR-017 | T020, T021, T032, plan Rollout |
| FR-018, FR-019, FR-020 | T018, T019, T020 |
| FR-021 | T019, T021 |
| FR-022 | T031, T032 |
| FR-023, FR-024 | T021, T023 |
| FR-025, FR-026 | T022 |
| FR-027 | T001, T018 |
| FR-028 | T028, T029, T030 |
| FR-029, FR-030 | T025, T027 |
| FR-031 | T023 |
| FR-032 | T033 |
| FR-033 | T034 |
| SC-001, SC-003, SC-007 | T016 |
| SC-002 | T017 |
| SC-004 | T025, T027, T035 |
| SC-005 | T031, T032 |
| SC-006 | T029, T030 |

## Implementation strategy

1. Phases 1 to 4 give the minimum release: hand-written themes, proven to change nothing for other guides.
2. Phase 5 adds packs, Phase 6 switching. Phases 7 and 8 are independent of each other.
3. Commit after every task or logical group; run `make test` after every task and `test_themes.sh` at every checkpoint.
