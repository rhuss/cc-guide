# Contract: the project theme

A guide has a project theme when `theme/theme.yaml` exists in the guide root.

```yaml
schema: 1
adapter: antora                  # must equal the guide's format
contract: 1                      # the adapter theme contract it was written for
scheme: light                    # light (default) or dark: the scheme `colors` describes
colors:                          # options the adapter declares; every one is optional
  header_background: "#1f2a44"
  header_text: "#ffffff"
  header_rule: none              # none, or {color: "#rrggbb", width: 1..8} (px)
  accent: "#b4325a"
  accent_hover: "#872643"
  page_background: "#ffffff"
  text: "#1b1f27"
  sidebar_background: "#f3f4f7"
alternate: {}                    # colors of the other scheme; only when the adapter allows it
fonts:                           # every role is optional
  heading:
    family: Space Grotesk
    license: fonts/SpaceGrotesk-OFL.txt
    files:
      - {file: fonts/SpaceGrotesk-VF.woff2, weight: [300, 700], style: normal}
  body: {...}
  code: {...}
stylesheets: [extra.css]         # optional, loaded after the generated rules, in this order
pdf:                             # every value is optional; the same keys for all adapters
  band_background: "#1f2a44"     # default: colors.header_background
  band_text: "#ffffff"           # default: white, or black where white misses 4.5:1 on the band
  band_rule: none                # none, or {color, width}
  accent: "#b4325a"
  heading_font: heading          # a role of `fonts`
  body_font: body
  code_font: code
```

Colors are quoted `#rrggbb`. `weight` is one integer or `[first, last]`, 1 to 1000; `style` is `normal` or `italic`. Paths are relative to `theme/`.

## Validation

Problems print as `<location>: <message>` and fail `guidecfg.py validate`, `make check`, and every build. The location of a value is `theme/theme.yaml:<key path>`, of a file `theme/<path>`.

| Case | Message |
|---|---|
| unknown top-level, font, or pdf key | `unknown key` |
| color option the adapter lacks | `not a theme option of the <format> adapter` |
| other adapter | `theme is for <adapter>, the guide uses <format>` |
| other contract | `written for <adapter> theme contract <n>, the toolkit has <m>; adopt the pack again with /guide:evolve --theme` |
| bad color | `must be a #rrggbb color (got <value>)` |
| bad rule | `must be none or a mapping with color and width (1 to 8)` |
| `alternate` on an adapter without a scheme switch | `the <format> adapter has one color scheme` |
| `pdf.*_font` names a role the theme lacks | `no such font role: <role>` |
| font given as a URL | `font must be a file inside theme/ (got <value>)` |
| missing license | `font <family> has no license file` |
| missing file, or one that is outside `theme/` | `file not found: <path>`, `must be a path inside theme/ (got <path>)` |
| file type outside FR-012 | `file type not allowed in a theme` |
| file name with other characters | `file name may use only letters, digits, and . _ / -` |
| CSS the scanner cannot read | `cannot be read as CSS (<reason>)` |
| symbolic link | `links are not allowed in a theme` |
| reserved name | `guide-theme.css is generated; use another name` |
| remote or missing CSS target | `reference to <target>; only files inside theme/ are allowed` |
| code or a reference in an SVG | `<script> is not allowed in an SVG file`, `attribute onload is not allowed in an SVG file`, `DOCTYPE is not allowed in an SVG file`, `processing instruction <name> is not allowed in an SVG file` |
| glyph missing (Antora wordmark or logo_text) | `guide.yaml:branding.wordmark: no glyph for "<c>" (U+XXXX) in <family>` |
| `branding.theme` or `branding.color` as well | `guide.yaml:branding.theme: colors and fonts come from theme/theme.yaml; run /guide:evolve --theme to migrate` |
| gfm without the hook | `pandoc/render.sh: does not apply the project theme; run /guide:evolve --theme` |
| `guide.yaml` `theme` block without `theme/theme.yaml` | `guide.yaml:theme: theme/theme.yaml not found` |

Values the table does not list are reported in the same form, for example `must be one integer or [first, last], 1 to 1000 (got bold)` or `cannot be read as SVG (<reason>)`.

Warnings print as `<location>: warning: <message>` and never fail:

- contrast below 4.5:1 for text on page background, header text on header background, accent on page background, and text on `sidebar_background` or `code_background`, per scheme: `contrast <r>:1 of <a> on <b> is below 4.5:1`. Unset values use the adapter's `default`, in a dark scheme `default_dark` when the adapter has it.
- MkDocs: `mkdocs.yml:theme.palette: replaced by the project theme` (also `theme.font`).
- Antora: the shadowing warning of spec 002 for files in `ui/supplemental/theme/`.

## Build output

| Adapter | Stylesheet | Files | Other |
|---|---|---|---|
| antora | `_/theme/guide-theme.css`, linked after `css/site.css`, before `css/extra.css` | `_/theme/` | `partials/head-styles.hbs` without Google Fonts when the theme sets a font; `img/logo-guide.svg` in the heading font and header text color |
| mkdocs | `assets/theme/guide-theme.css`, first in `extra_css` | `assets/theme/` | `theme.palette` with `primary: custom`, `accent: custom`, a toggle when `alternate` is set; `theme.font: false` when the theme sets a font |
| gfm | appended to `_assets/page.css` | `_assets/theme/` | none |

The files in `stylesheets` are linked after the generated rules, in their order (gfm: in every page, after `page.css`). Colors apply on screen only, so the backend's print rules and the PDF keep dark text on white. An `accent` without `accent_hover` gives links a hover shade of it (0.75, on a dark scheme 1.25).

All adapters write `build/theme/theme.json` for the PDF printer. A theme that sets nothing (the `base` pack) generates no stylesheet and changes no page.

`make check` fails when a page of a themed guide (redirect pages and `_exports/` excepted) does not link the stylesheet (gfm: when `page.css` lacks the theme block), when a page references a Google Fonts host although the theme sets a font, or when a theme font is missing from the built site.
