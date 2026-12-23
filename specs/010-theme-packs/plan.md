# Implementation Plan: Project themes and theme packs

**Branch**: `010-theme-packs` | **Date**: 2026-12-23 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/010-theme-packs/spec.md`

## Summary

A guide can hold one project theme in `theme/`: colors, fonts, and PDF values in the options its adapter declares. A new toolkit module, `theme.py`, validates it and turns it into CSS and PDF settings; the Antora overlay, the MkDocs macros module, and one line in the gfm render script apply it. Each `adapter.yaml` declares its theme options and, as data, the mapping from a pack's backend-neutral design intent. `themepack.py` lists packs from a central catalog and adopts them in three steps (stage outside the guide, show, apply), so nothing is written before approval. A new internal skill drives choosing, drafting, and previewing for create and evolve. Guides without a theme build as before.

## Technical Context

**Language/Version**: Python 3.11+ (PEP 723 scripts run with `uv run`), Node.js 20+ (ES modules), Bash, Markdown skills

**Primary Dependencies**: PyYAML and fontTools 4.67.0 with the `woff` extra (both existing; fontTools now also in `theme.py`), Playwright Chromium, Antora 3.2 with the pinned UI bundle v2.0.3, MkDocs Material 9.7.7 with mkdocs-macros 1.5.0, pandoc 3. No new runtime dependency. Tests add `pypdfium2` through `uv run --with`.

**Storage**: Files only: `theme/` and the `theme` block of `guide.yaml` (input), `build/theme/theme.json` and `build/branding/<view>/` (output, ignored), a temporary directory for staged adoptions

**Testing**: pytest (`make test`), shell plus Playwright smoke tests (`make test-adapters`)

**Target Platform**: macOS and Linux author machines, guide builds in CI

**Project Type**: Claude Code plugin with a vendored toolkit and adapter scaffolds

**Performance Goals**: A theme adds under 1 s to a build. Listing packs waits at most 5 s for an unreachable catalog.

**Constraints**: see Global Constraints

**Scale/Scope**: three adapters, two built-in packs, a catalog of tens of packs

## Global Constraints

- A guide without `theme/theme.yaml` builds byte-identical sites and page-identical PDFs compared with `BASELINE_REF` `a18526c` (FR-013). Branch off existing code paths; do not refactor them.
- A build reads the project theme only: no network request for theme content, no model call, identical output for identical inputs (FR-011).
- Theme and pack content is untrusted data: the FR-012 file types only, no remote references, no code in SVG files, no symbolic links.
- Nothing is written into a guide before the author approves (FR-028 to FR-030).
- The toolkit imports nothing from outside its own directory. `themepack.py` reads `../themes` and `../adapters` only as data, when it runs from the plugin.
- fontTools is imported inside functions and declared only in `theme.py`, `branding.py`, and `playbook.py`.
- No em or en dash characters. `uv` instead of pip. Commits end with `Assisted-By: 🤖 Claude Code`.

## Constitution Check

`.specify/memory/constitution.md` is the unfilled template, so the rules in `CLAUDE.md` are the gates.

| Gate | Status |
|---|---|
| No em dash or en dash characters | Pass |
| `uv` instead of pip, podman instead of Docker | Pass: no containers |
| No secrets or raw inputs in guides, fixtures, run records | Pass: colors, OFL fonts, manifests |
| Outward actions only after approval | Pass: the catalog repository is a separate, approved step (Rollout) |
| Subagents without a model override | Pass: the theme skill dispatches none |
| Commit trailer | Pass |
| Scripts never `cd` into `.guide/cache/` | Pass: themes never touch the cache |
| Toolkit self-contained | Pass: see Global Constraints |

Post-design re-check: Pass.

## Project Structure

### Documentation (this feature)

```text
specs/010-theme-packs/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
└── contracts/
    ├── theme-file.md        # theme/theme.yaml, validation messages, build output
    ├── adapter-theme.md     # theme block of adapter.yaml, options, mapping
    ├── pack-format.md       # pack directory, pack check, catalog index
    └── cli.md               # scripts, environment, guide.yaml block, commands
```

### Source Code (repository root)

```text
guide/
├── adapters/
│   ├── antora/adapter.yaml               # + theme block
│   ├── antora/branding/contract.yaml     # + theme_selectors
│   ├── mkdocs/adapter.yaml               # + theme block
│   ├── gfm/adapter.yaml                  # + theme block
│   └── gfm/scaffold/pandoc/render.sh     # + the apply-gfm line
├── themes/                               # NEW: built-in packs, stay in the plugin
│   ├── base/
│   └── neutral/
├── toolkit/
│   ├── theme.py                          # NEW: load, validate, CSS and SVG scan, CSS output, mapping, theme.json
│   ├── themepack.py                      # NEW: catalog, stage, fill, diff, apply, status, migrate, check, index
│   ├── themepreview.py                   # NEW: temporary copy, build, screenshots
│   ├── theme-sample/                     # NEW: antora.adoc, mkdocs.md, gfm.md
│   ├── branding.py                       # theme in the overlay, wordmark font, contract check
│   ├── playbook.py                       # generated playbook for a theme without branding
│   ├── mkdocs_macros.py                  # palette, fonts, stylesheet, file copy
│   ├── guidecfg.py                       # theme key, theme problems in validate
│   ├── check.py                          # built-site theme check
│   ├── print-pdf.mjs                     # theme.json, band title, title page image
│   ├── preview-watch.mjs                 # watch theme/
│   └── VERSION                           # 0.10.0
├── skills/theme/SKILL.md                 # NEW: choose, draft, preview, approve
├── skills/create/SKILL.md, skills/evolve/{SKILL,help}.md, skills/preflight/SKILL.md
├── commands/evolve.md, opencode/command/evolve.md      # --theme
├── templates/guide.yaml                  # theme block comment
├── templates/theme-catalog/              # NEW: README, CONTRIBUTING, workflows of the catalog repository
└── docs/themes.md (NEW), branding.md, adapters.md, settings.md

tests/
├── toolkit/test_theme.py, test_themepack.py, test_themepreview.py      # NEW
├── toolkit/test_branding.py, test_playbook.py, test_guidecfg.py, test_check.py,
│   test_mkdocs_macros.py, test_scaffold_project.py, test_workflows.py
├── fixtures/themes/                      # NEW: plain/<format> themes, packs/ for a test catalog
├── adapters/test_themes.sh, measure_theme.mjs, pdfsame.py              # NEW
└── manual/010-theme-packs.md             # NEW
```

**Structure Decision**: `theme.py` is what every build needs and is vendored with the toolkit. `themepack.py` is vendored too (the toolkit is copied as a whole) but always runs from the plugin, because the built-in packs live there. `theme.py` imports neither `branding.py` nor `guidecfg.py` (`guidecfg.py` imports `branding.py`, which imports `theme.py`).

## Implementation Phases

1. **Foundation**: adapter theme blocks; `theme.py` loading, validation, and file scans.
2. **US1 and US2, project theme**: CSS output and `theme.json`; Antora, MkDocs, gfm, and PDF application; checks; regression comparison against the baseline.
3. **US3, choose at create**: mapping, built-in packs, catalog reading, stage, diff, apply; theme skill and create.
4. **US4, switch and update**: per-file update, status, migration; evolve.
5. **US5, drafting**: gaps, fill, preview.
6. **US6, publishing**: pack check, index, catalog template.
7. **Documentation, versions, full validation.**

US1 and US2 ship value alone (a hand-written theme for debaser), so they are the minimum release.

## Review Focus

Inputs the spec implies and tests must pin: a `theme.yaml` that is empty or not a mapping; unquoted colors that YAML reads as comments or numbers; a font file that is not a font; CSS escapes hiding `url(`; SVG with a DOCTYPE; a zip entry with `..`; an index that is not JSON or has a newer schema; a guide edited between stage and apply; `guide.yaml` with comments around the `theme` block; two builds at the same time.

## Rollout

The central repository (`rhuss/cc-guide-themes` is the working name) does not exist. This plan delivers its content as `guide/templates/theme-catalog/`. Creating the repository, pushing, and cutting its first release are outward actions: they need the author's confirmation of name and owner, and are not part of the implementation run. Until then, create and evolve report the catalog as unreachable and offer the built-in packs.

## Complexity Tracking

No gate violations.
