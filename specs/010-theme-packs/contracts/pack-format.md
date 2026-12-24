# Contract: theme packs and the catalog

## Pack directory

```text
<name>/
├── pack.yaml
├── intent.yaml                  # not in the built-in `base`
├── variants/<backend>/          # native variants: a project theme without fonts it shares
│   └── theme.yaml
├── fonts/                       # shared by the intent and the variants, with licenses
└── previews/<backend>.png       # .png, .jpg, .webp, or .svg
```

A variant refers to shared fonts as `fonts/<file>`; adoption copies `variants/<backend>/` over the fonts and licenses its `theme.yaml` names. A file with the same path in the variant wins.

```yaml
# pack.yaml
schema: 1
name: ember                      # [a-z0-9-], not starting with -, 2 to 40 characters, equal to the directory name
title: Ember
description: Warm dark header with a coral accent.   # one line, at most 120 characters
version: 1.2.0                   # MAJOR.MINOR.PATCH
author: Jane Doe
license: Apache-2.0 AND OFL-1.1  # covers the pack and every font
backends:
  antora: {contract: 1, variant: native, preview: previews/antora.png}
  mkdocs: {contract: 1, variant: mapped, preview: previews/mkdocs.png}
```

```yaml
# intent.yaml
schema: 1
description: >                   # prose, at least one sentence
  A warm, quiet look ...
scheme: light                    # the default scheme
colors:                          # all seven roles are required
  header_background: "#2b1d1a"
  header_text: "#ffffff"
  accent: "#b3402a"
  rule: none                     # none, or {color, width}
  page_background: "#ffffff"
  text: "#1f1a18"
  surface: "#f6f1ee"
alternate: {}                    # optional second scheme: all seven roles or empty
fonts: {heading: ..., body: ..., code: ...}   # all three required, shape of theme-file.md
```

## Pack check (`themepack.py check`)

Exit 0 and one line per backend (`<backend>: native|mapped|drafted (missing: ...)`), or exit 1 and one `<file>: <message>` line per problem. It fails for:

- a missing or malformed manifest or intent field, or a name that differs from the directory;
- a missing preview image, one of more than 2 MB, and an SVG preview that refers to another file (the catalog publishes a preview on its own);
- everything the theme validation rejects (file types, links, licenses, CSS and SVG references), applied to the whole pack;
- a font whose license file, as the intent names it, is not in the font's directory, because adoption copies only the files the intent names;
- a file below `variants/` that belongs to no backend declared native;
- `variant: native` without `variants/<backend>/theme.yaml`, `variant: mapped` with a gap, and `variant: drafted` without a gap;
- a `contract` that differs from the adapter's;
- with `--build`: a native or mapped variant that does not build in the sample guide of its backend.

It never calls a model. Drafted backends are reported, not built.

## Catalog

`index.json`, one `<name>-<version>.zip` per pack, and one image `<name>-<version>-<backend>.<ext>` per pack and backend that declares a preview, in one flat directory or release.

```json
{"schema": 1, "packs": [{
  "manifest": {"...": "pack.yaml"},
  "intent": {"...": "intent.yaml"},
  "archive": "ember-1.2.0.zip",
  "files": {"pack.yaml": "<sha256>", "fonts/x.woff2": "<sha256>"},
  "previews": {"antora": {"file": "ember-1.2.0-antora.png", "sha256": "<sha256>"}}
}]}
```

`previews` names the image files, so that a listing never downloads an archive; the archive holds the images as well. An entry without a usable `previews` value for a format is listed without a preview. `files` lists every file of the archive; a missing, extra, or different file makes adoption refuse the pack. Adoption does not run the whole pack check: a pack may name backends or contracts the plugin does not have. Archives are written with sorted entries and fixed timestamps, so the same pack gives the same bytes. The names `base` and `neutral` are reserved: `index` refuses them, and a catalog entry with such a name is ignored.
