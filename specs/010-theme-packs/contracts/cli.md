# Contract: scripts, commands, and configuration

## `tools/guide/theme.py` (vendored; dependencies pyyaml and fonttools)

| Call | Effect |
|---|---|
| `validate [--root DIR]` | theme problems (exit 1) and warnings |
| `glyphs [--root DIR]` | the glyph problems only (used by scripts without fontTools) |
| `apply-gfm OUT [--root DIR]` | validates, appends the CSS to `OUT/_assets/page.css`, copies the files, writes `build/theme/theme.json` |

## `toolkit/themepack.py` (run from the plugin; network only in `list`, `stage`, `status`)

| Call | Effect |
|---|---|
| `list --format F [--json] [--previews DIR]` | built-in packs, declared packs, other packs, each with its state; `--previews` fetches the preview images of the packs that declare `F` into `DIR` (at most 2 MB each, checked against the index, 10 s for all together, never an archive). Exit 0 also when the catalog is unreachable, with `catalog unreachable: <reason>` on stderr (`error` in the JSON output), and when previews are missing, with `previews not available: <reason>` (`previews_error`) |
| `stage --root GUIDE --pack NAME --out DIR [--no-native]` | writes the proposal to `DIR` (outside the guide), prints state and gaps (`gap accent: contrast 2.2:1 on page_background (the pack has #7fb2d9)`); `--no-native` skips a native variant with another contract |
| `fill --stage DIR OPTION=VALUE...` | sets gap options in the staged theme (`accent=#...`, `alternate.accent=#...`), again as often as needed; refuses options that were no gaps. `accent` and `header_text` also set `pdf.accent` and `pdf.band_text`, when they reach 4.5:1 on white and on the band |
| `diff --stage DIR [--keep PATH]... [--take PATH]...` | per file: added, changed, removed, and whether the author changed it since adoption, with a text diff; with decisions, what `apply` would change with them, and the files it carries over. For a gfm guide without the hook, also the lines `apply --add-hook` adds to `pandoc/render.sh` |
| `apply --stage DIR [--keep PATH]... [--take PATH]... [--add-hook]` | writes `theme/` and the `theme` block, and with `--add-hook` the hook of a gfm guide from before toolkit 0.10.0, all together or nothing; a gfm guide without the hook is refused otherwise. What a kept file names (fonts, licenses, and stylesheets of `theme.yaml`, and what those refer to) is carried over when the new version drops it, without a record in `files`; every author-changed file needs `--keep` or `--take PATH`, otherwise exit 1 names them; a merged theme that fails validation is refused, and so is a stage whose files were edited by hand |
| `status --root GUIDE` | `none`, `hand-written`, `current`, `update <name> <old> <new>`, or `unknown <name> <reason>` (catalog unreachable, or the pack is no longer in it) |
| `migrate --root GUIDE --out DIR` | stages `base` or `neutral` plus the accent, and the removal of `branding.theme` and `branding.color`; a guide that already has a project theme keeps it. The recorded checksums are the pack's own, so the accent counts as changed by the author. `stage` refuses a guide that still has one of the two settings |
| `check DIR [--build]` | the pack check |
| `index DIR --out DIR` | checks every pack in `DIR` and writes the catalog files |

Exit status: 0 done, 1 problem (nothing written), 2 usage. `stage` exits 1 with the reason for a checksum mismatch, and 3 when a native variant has another contract (retry with `--no-native`).

## `tools/guide/themepreview.py`

`--root GUIDE --stage DIR --out DIR [--keep PATH]... [--take PATH]...` builds a temporary copy with the theme `apply` would write for the same decisions (it asks for them in the same way) and writes `start.png`, `content.png` (a content page, or the sample page when the guide has none), and `pdf-title.png`. It never writes into the guide.

## Environment

`CC_GUIDE_TITLE_IMAGE`: an absolute path `print-pdf.mjs` writes the title page to as PNG (set by the preview only).

`CC_GUIDE_THEME_CATALOG`: an https URL or a directory that replaces the central catalog.

`CC_GUIDE_NODE_MODULES`: a prepared `node_modules` directory for the sample guides of `check --build`; without it, the Antora sample installs its packages from npm.

## `guide.yaml`

```yaml
theme:                           # written by adoption; do not edit
  pack: ember
  version: 1.2.0
  source: catalog                # catalog or builtin
  variant: native                # native, mapped, or drafted
  files:                         # as adopted, not as changed later
    theme.yaml: <sha256>
    fonts/x.woff2: <sha256>
```

## Commands

- `/guide:create`: theme question after the format question, for every format. Embedded guides (format fixed to gfm) get the same question.
- `/guide:evolve --theme [PACK]`: switch, update, migrate, or add the gfm hook; toolkit 0.10.0 or later (offers the refresh first); no drift run, no superpowers, and no subagents needed.
- `/guide:evolve` (regular run): one line when the adopted pack has a newer version, and an offer to run the theme step.
