# Code Review: Project themes and theme packs

**Spec:** specs/010-theme-packs/spec.md
**Date:** 2026-12-23
**Reviewer:** Claude (speckit.spex-gates.review-code), in a session without the plan and the tasks
**Range:** `a18526c..291c44e`

## Compliance Summary

**Overall score: 98%** (55 of 56 checks: 33 functional requirements, 7 success criteria, 16 edge cases)

FR-006 is partial: links and spans inside printed headings use the body font. `theme: neutral` does the same, and FR-013 and FR-014 tie the two together. The author accepted it as a known limit (`guide/docs/themes.md`), and FR-006 now records the exception, so the implementation meets the spec as amended.

## Deep Review Report

**Gate: PASS** (no Critical or Important finding open)

Findings are counted as the reviewer grouped them, one per subject.

| Severity | Found | Fixed | Remaining |
|---|---|---|---|
| Critical | 2 | 2 | 0 |
| Important | 12 | 12 | 0 |
| Minor | not counted | most | 5, plus the deferred cleanups |

| Reviewer | Status |
|---|---|
| Correctness, architecture, security, production readiness, test quality | completed, with re-reviews after every fix round |
| CodeRabbit | 2 runs in the first review; the first covered `guide/` only |
| Codex | 2 runs in the first review |
| Copilot | skipped, disabled in the configuration |
| Goal alignment | skipped, no pull request |

### Critical, fixed

The CSS scan read `1.url(` and `<!--url(` differently from a browser, so a pack could pass every check and still load a remote URL (confirmed in Chromium). Fixed in `d9ccf3e`. In the last fuzz run, none of 34189 samples that passed the scan loaded anything.

### Important, fixed

| Subject | Commit |
|---|---|
| SVG scan: child elements of `<style>`, animation `values`, `ping` | `d9ccf3e`, `2538aa5` |
| SVG previews of the catalog shown without a check | `d9ccf3e` |
| Hostile archives, YAML, and JSON: crashes and unbounded memory | `d9ccf3e`, `2538aa5`, `3bbbb59` |
| MkDocs links without an `accent` took the header color | `d9ccf3e` |
| Theme preview: git variables of a hook, missing time limits, leftovers | `d9ccf3e`, `2538aa5`, `3bbbb59` |
| Live preview lost a `theme/` directory that came back | `d9ccf3e` |
| Drafting did not name the pack's color for a gap | `d9ccf3e`, `2538aa5` |
| The adoption diff could hide a change | `d9ccf3e`, `3bbbb59` |
| Adapter tests: a silent skip, a check that proved nothing, missing prints | `d9ccf3e` |
| Listing packs downloaded every declared pack for its preview (author decision: separate files) | `c3b847b` |
| A failed backup could destroy `pandoc/render.sh` on rollback | `291c44e` |
| A crafted stylesheet could hang the diff | `291c44e` |

### Author decisions

Previews are separate catalog files; `default_dark` in the MkDocs adapter; a contrast guard for the PDF band text; files that a kept file names are carried over; the gfm hook is written together with the adoption; choices per file come before the preview; links in printed headings stay as they are.

### Minor, open

| Location | Finding |
|---|---|
| `guide/toolkit/themepack.py`, `_replace` | a signal during one of three system calls can leave a half-applied theme |
| `guide/toolkit/themepack.py:1236` | directory names that differ only in case are not refused |
| `guide/toolkit/themepack.py:1129` | in a customized `render.sh` that exits early, the hook can land where it never runs |
| `guide/toolkit/theme.py:254` | very long aliased names in the guide's own `theme.yaml` are slow to check |
| `guide/adapters/mkdocs/adapter.yaml` | no test ties the dark `text` default to Material's color |

Deferred: code structure cleanups (`themepack.py` is copied into guides, message text used as error codes, duplicated constants and print CSS, names that say branding but cover themes, unpinned `pyyaml`).

## Tests at `291c44e`

- `tests/toolkit`: 2064 passed, 0 failed, 5 skipped.
- `make validate`: passed.
- Adapter scripts: `test_themes.sh` 137, `test_antora_branding.sh` 36, `test_preview_antora.sh` 14, `test_preview_mkdocs.sh` 12 checks passed, 0 failed. The other ten scripts last ran at `8a524c8` (374 checks in all 14, 0 failed).
- Guides without a theme: byte-identical sites and image-identical PDFs compared with `a18526c`.

## Not verified

The conversations of `/guide:create` and `/guide:evolve --theme`; the workflows of the catalog repository, which does not exist; a real catalog over https; Linux; WebKit; real signals during `apply`.
