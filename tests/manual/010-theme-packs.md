# Project themes and theme packs: validation run (specs/010-theme-packs)

Run on 2026-12-23 on macOS (Node 26.15, pandoc 3.14, podman available), branch `010-theme-packs`, against the plugin baseline `a18526c`.

## Automated

| Command | Result |
|---|---|
| `make validate` | passed |
| `make test` | 1913 passed, 5 skipped (the baseline had 1482 passed, 5 skipped) |
| `make test-adapters` | 14 scripts, 345 checks passed, 0 failed; `test_themes.sh` has 111 of them |

`make test-adapters` ran with `CC_GUIDE_NODE_MODULES` pointing at one prepared `node_modules`.

One existing test, `test_visuals.py::test_run_pty_gives_a_terminal_of_the_width`, fails now and then when the tests run in parallel under load. It passed in every serial run. The tests between tasks ran in parallel with that test on its own.

## Quickstart by hand

The steps are conversations with an author in Claude Code. The scripts behind them were run; the conversations were not.

| Step | Run | Result |
|---|---|---|
| 1. `/guide:create --format mkdocs` with a test catalog | script only | `themepack.py list --format mkdocs` prints `base` and `neutral`, then `mkdocs-only` (native) and `both` (mapped), then `antora-only` (mapped) and `low-contrast` (drafted) in the group of packs that do not name MkDocs. The adoption and the build are covered by `test_themes.sh` |
| 2. The same with `CC_GUIDE_THEME_CATALOG=/nonexistent` | script only | one line, `catalog unreachable: /nonexistent/index.json: No such file or directory`, exit 0, and the built-in packs |
| 3. `/guide:evolve --theme` with `branding.theme: neutral` and a color | script only | `migrate` and `diff` show the change, and the guide is unchanged until `apply`. Afterwards three pages render to the same images as before, and the PDF is identical (5 pages) |
| 4. `/guide:evolve --theme <pack>` for a drafted pack | script only | declined: `git status` stays clean. Approved: two identical builds (`test_themes.sh`, part `drafting`) |

**Not run:** the conversations of `/guide:create` and `/guide:evolve --theme`, with the listing, the approval questions, and a value proposed by the model. They need an author at the keyboard. To run them, follow quickstart.md with `CC_GUIDE_THEME_CATALOG` set to the output of `themepack.py index tests/fixtures/themes/packs --out <dir>`.

**Not run:** the workflows of the catalog repository. The repository does not exist (plan, Rollout), and they check out cc-guide at the tag `v0.8.0`, which has to exist first. `actionlint` reports nothing.

## Times

Median of seven `make site` runs of the fixture guide, without a theme and with the `plain` theme (goal: under 1 s more):

| Format | Without | With | Difference |
|---|---|---|---|
| antora | 0.91 s | 0.89 s | none |
| mkdocs | 0.53 s | 0.67 s | 0.14 s |
| gfm | 0.62 s | 0.86 s | 0.24 s |

`themepack.py list` against a server that accepts the connection and never answers returns after 4.6 s (goal: at most 5 s).

## Known failure outside this feature

`make pdf` fails for an embedded guide whose README shows an image of the host repository:

```text
print-pdf: images failed to load: https://github.com/example/mini-host/blob/main/images/logo.png
```

`embed.py stage` rewrites the image to a page link on GitHub, which is no image. This was so before the feature (research R15) and is reproduced here with the mini host and one image in its README. Repairing it would change the output of guides without a theme, so it stays as it is. The theme preview of such a guide works, because the title page is written before the print stops.
