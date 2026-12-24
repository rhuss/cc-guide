# Theme packs for cc-guide

This repository is the central catalog of theme packs for [cc-guide](https://github.com/rhuss/cc-guide). A theme pack describes the colors and fonts of a guide. `/guide:create` lists the packs for the output format of a new guide, and `/guide:evolve --theme` gives an existing guide another one.

A pack is data only: a manifest, a design intent, optional ready-made themes per backend, fonts with their licenses, and preview images. It holds no scripts, templates, or build hooks. Adopting a pack copies its theme into the guide project once; after that the guide builds without this repository.

## Layout

```text
packs/<name>/
├── pack.yaml                    # manifest: title, version, license, backends
├── intent.yaml                  # color roles, fonts, and a description of the look
├── variants/<backend>/          # optional: a project theme for antora, mkdocs, or gfm
├── fonts/                       # font files, each with its license next to it
└── previews/<backend>.png
```

[CONTRIBUTING.md](CONTRIBUTING.md) describes how to write and check a pack.

## Releases

cc-guide reads the files of the **latest release**: `index.json`, which holds the manifest, the design intent, and the file checksums of every pack, one archive per pack, and the preview images as `<name>-<version>-<backend>.<ext>`. A merged pack becomes visible with the next release. To cut one, push a version tag:

```bash
git tag v1.4.0
git push origin v1.4.0
```

The release workflow checks and builds every pack, writes the index, and attaches the files to the release. An adopted pack that does not match the checksums of the index is refused.

Both workflows check out cc-guide at the tag named in their `CC_GUIDE_REF`. Raise it when cc-guide gets a new theme contract, and update the packs in the same pull request.

## Using another catalog

`CC_GUIDE_THEME_CATALOG` points cc-guide at another catalog with the same files, for example a fork or a local directory:

```bash
uv run <cc-guide>/guide/toolkit/themepack.py index packs --out /tmp/catalog
CC_GUIDE_THEME_CATALOG=/tmp/catalog claude
```
