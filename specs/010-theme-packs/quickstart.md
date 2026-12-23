# Quickstart: validating project themes and theme packs

Run from the repository root. Needs `uv`, Node 20, pandoc, and Playwright Chromium.

## Automated

```bash
make test             # theme.py, themepack.py, branding, playbook, check, scaffold
make test-adapters    # includes test_themes.sh (all three formats)
make validate
```

`tests/adapters/test_themes.sh` covers:

1. **No change without a theme** (US2, SC-002): Antora without a block, branded, and neutral, plus MkDocs and gfm, built with the plugin at `BASELINE_REF` and at HEAD. Sites are byte-identical, PDFs page-identical.
2. **Own theme** (US1, SC-001, SC-003, SC-007): the fixture theme `tests/fixtures/themes/plain/` in each format. Chromium reports the header, link, and font values, zero third-party font requests, and no `#e00`; two builds are identical.
3. **Built-ins** (FR-014): adopted `neutral` and `branding.theme: neutral` render the same; `base` equals `branding.theme: stock` in Antora and no theme in MkDocs and gfm.
4. **Catalog** (US3, US4, US6): `index` builds a test catalog, `stage`, `diff`, and `apply` adopt, switch, and update; a tampered archive is refused.
5. **Drafting** (US5, SC-006): `stage` of the low-contrast pack for gfm reports the gap; the preview images exist; without `apply` the guide's checksum is unchanged; after `fill` and `apply`, two builds are identical.

## By hand

1. `CC_GUIDE_THEME_CATALOG=<test catalog> /guide:create --format mkdocs` in an empty directory: the theme question lists `base` and `neutral`, then the MkDocs packs, then the others. Pick one and check the first build.
2. The same with `CC_GUIDE_THEME_CATALOG=/nonexistent`: one line says that the catalog is unreachable, and the built-in packs are offered.
3. `/guide:evolve --theme` in a guide with `branding.theme: neutral` and a color: the migration is shown first and applied only after approval.
4. `/guide:evolve --theme <pack>` for a drafted pack: decline once (`git status` stays clean), then approve.

Record the results in `tests/manual/010-theme-packs.md`.
