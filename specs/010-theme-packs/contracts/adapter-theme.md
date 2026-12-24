# Contract: the adapter theme block

Each `adapter.yaml` gets a `theme` block. It is the whole theme contract of an adapter: the options it supports and the mapping from a design intent (FR-002, FR-027). A future adapter provides its own.

```yaml
theme:
  contract: 1            # raised when a variant written for the old one no longer fits
  alternate: false       # true when readers can switch between two schemes
  colors:
    <option>:
      from: <intent role>        # omitted: the mapping cannot set it (a gap)
      shade: 0.75                # optional: each channel times this factor, rounded half up
      contrast: <option>         # optional: below 4.5:1 against that option it is a gap (a background names the text on it)
      default: "#rrggbb"         # today's value, used for contrast warnings
      default_dark: "#rrggbb"    # optional: today's value in a dark scheme, when the backend has one (mkdocs)
      type: rule                 # only for rules; the default type is color
```

| Option | antora | mkdocs | gfm | from | contrast |
|---|---|---|---|---|---|
| `header_background` | yes | yes (Material primary) | no | `header_background` | |
| `header_text` | yes | yes | no | `header_text` | `header_background` |
| `header_rule` | yes | yes | no | `rule` | |
| `accent` | yes | yes (Material accent and links) | yes | `accent` | `page_background` |
| `accent_hover` | yes | yes | yes | `accent`, shade 0.75 (dark scheme: 1.25, capped at 255) | |
| `page_background` | yes | yes | yes | `page_background` | |
| `text` | yes | yes | yes | `text` | `page_background` |
| `sidebar_background` | yes | no | no | `surface` | `text` |
| `code_background` | no | yes | yes | `surface` | `text` |

`alternate` is true for mkdocs only. Fonts map one to one (`heading`, `body`, `code`) and are never gaps. `stylesheets` has no source in an intent and is never a gap.

PDF values map the same way for every adapter: `band_background` from `header_background`, `band_text` from `header_text`, `band_rule` from `rule`, `accent` from `accent`, and each `*_font` from its role. The PDF page is white, so `accent` is left unset when it misses 4.5:1 on white, and `band_text` when it misses 4.5:1 on `band_background`. An unset `accent` keeps today's PDF color; an unset `band_text` prints white, or black on a band that is too light for white.

A backend without `alternate` uses the intent's default scheme. An intent with one scheme gives MkDocs one scheme and no toggle.

When `text` is a gap, `sidebar_background` and `code_background` are gaps as well (reason: `text is open`), because a new text color may be readable on the page and not on them.

When a color is a gap, an option that is only a shade of the same role (`accent_hover`) is left unset with it and is no gap of its own: it then follows the color that fills the gap.

**Variant states**: *native* (the pack ships `variants/<backend>/` with the adapter's current contract), *mapped* (the mapping has no gap), *drafted* (it has at least one).

For Antora, each option also has entries in `branding/contract.yaml` under `theme_selectors` (`selector`, `property`, `value`), checked against the bundle by `branding.py contract`.
