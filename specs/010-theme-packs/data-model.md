# Data model: Project themes and theme packs

File formats are fixed in [contracts/](contracts/). This page names the objects the code passes around and their rules.

## Theme (`theme.py`)

| Field | Type | Rule |
|---|---|---|
| `adapter`, `contract` | str, int | must match the vendored adapter |
| `scheme` | `light` or `dark` | default `light` |
| `colors`, `alternate` | option to `#rrggbb`, rule, or none | only options the adapter declares; lowercased when loaded |
| `fonts` | role to Font | roles `heading`, `body`, `code` |
| `stylesheets` | list of paths | `.css` inside `theme/` |
| `pdf` | the seven PDF keys | font values name a role present in `fonts` |

**Font**: `family` (one line, no quotes or backslashes, at most 80 characters), `license` (path), `files` (at least one Face). **Face**: `file`, `weight` (one integer or a range), `style`.

**Rule**: `color` and `width` (1 to 8 px), or none.

A theme is *empty* when `colors`, `alternate`, `fonts`, `stylesheets`, and `pdf` are all empty. An empty theme changes no output.

## AdapterTheme (from `adapter.yaml`)

`contract`, `alternate`, and `colors`: option to `{type, from, shade, contrast, default, default_dark}`; `default_dark` is optional. An adapter without a `theme` block supports no project theme: `theme/theme.yaml: not supported by the <format> adapter`.

## Intent, Manifest, IndexEntry (`themepack.py`)

As in [contracts/pack-format.md](contracts/pack-format.md). `Intent.colors` has exactly the seven roles; `alternate` has all seven or is empty.

## Mapping result

`theme` (a Theme) and `gaps` (list of `Gap(option, reason)`, where the reason is `no source` or `contrast 2.9:1 on page_background`). A gap leaves the option unset in the theme. State: `mapped` without gaps, else `drafted`.

## Origin (`guide.yaml` `theme`)

`pack`, `version`, `source`, `variant`, `files`. A file is **changed by the author** when its current checksum differs from the recorded one, when it is missing, or when it exists without a record.

## Stage (`stage.json`)

`root`, `pack`, `version`, `source`, `variant`, `gaps` (still unset), `files` (path to checksum of the pack's variant), `guide_state` (checksum over the guide's `theme/` and `theme` block), and `branding_removed` (migration only).

## States of a guide's theme

```text
none ── adopt ──> adopted ── author edits ──> adopted, changed
  │                 │  ^                          │
  │ write by hand   │  └──── update (per file) ───┘
  v                 └──── switch ──> adopted (other pack)
hand-written ── adopt (after approval, shown as a full replacement) ──> adopted
```

After an update, the origin holds the new version and the new variant's checksums, also for files the author kept, so those stay "changed by the author".

A file the new version drops is removed when the author did not change it; otherwise the author decides. A dropped file that a kept file still names stays, without a record in the origin, so it is the author's from then on.
