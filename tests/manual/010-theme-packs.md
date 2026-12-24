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

## After the code review

Run on 2026-12-23 at commit `8a524c8`, after the review fixes the author approved.

| Command | Result |
|---|---|
| `make validate` | passed |
| all of `tests/toolkit` | 2051 passed, 5 skipped (in parallel, `test_run_pty_gives_a_terminal_of_the_width` on its own) |
| `make test-adapters` | 14 scripts, 374 checks passed, 0 failed, 0 skipped; `test_themes.sh` has 137 of them |

What the new checks show in real builds:

| Subject | Result |
|---|---|
| No network request for theme content (SC-003) | For each format, with the tool caches filled and `UV_OFFLINE=1`: the site is byte-identical and the PDF page-identical when the system refuses every connection (`sandbox-exec`, `deny network*`), and a recording proxy sees no request for another host. A program that ignores the proxy settings is covered only by the first check, which shows that its request changes nothing, not that there is none |
| Dark scheme of MkDocs | The computed header, page, and code colors, the text color, and the link color of a dark theme with one color are those of `default_dark` |
| Title band without `band_text` | white on `#1f2a44`, black on `#f4e9d8` |
| gfm guide without the hook | `apply` writes neither the theme nor the hook; with `--add-hook` it writes both, and the page shows the theme |
| Preview of an update with a kept `theme.yaml` | shows the header color of the kept file; the guide's checksum is unchanged |

On Linux the first SC-003 check uses `unshare -rn`; that path was not run. Where neither tool works, the test prints `SKIP`.

A theme of colors only, without fonts or other files, stopped every MkDocs build (`guide-theme.css` was written before its directory existed). The checks above found it, and it is fixed.

**Still not run:** the conversations of create and evolve, now with one approval for the theme, the preview, and the hook, and the workflows of the catalog repository.
