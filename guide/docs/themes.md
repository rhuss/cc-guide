# Project themes and theme packs

A **project theme** is the set of colors and fonts of one guide. It lives in the guide project as `theme/theme.yaml`, with its fonts and other files next to it, and works for all three formats. You write it by hand, or adopt it from a **theme pack**. A build reads the project theme only: no network, no model, and the same output for the same inputs.

A guide without `theme/theme.yaml` builds exactly as it did before themes existed. A theme changes colors and fonts, never the layout: an Antora guide keeps its pinned UI bundle, a MkDocs guide keeps Material.

Themes need toolkit 0.10.0 or later. `/guide:evolve --theme` offers the refresh.

## Give a guide its own look

In an Antora guide, first remove `theme` and `color` from the `branding` block of `guide.yaml`. A guide cannot have them together with a project theme, and `/guide:create` writes `theme: neutral` when you choose no pack. To start from the look the guide has now, run `/guide:evolve --theme` instead; it moves both settings into a project theme (see [Moving from `branding.theme` and `branding.color`](#moving-from-brandingtheme-and-brandingcolor)).

Create `theme/theme.yaml` in the guide project. This is a complete theme for an Antora guide:

```yaml
schema: 1
adapter: antora                  # the guide's format
contract: 1                      # the adapter's theme contract
scheme: light                    # light (default) or dark: the scheme `colors` describes
colors:
  header_background: "#1f2a44"
  header_text: "#ffffff"
  header_rule: none              # none, or {color: "#rrggbb", width: 1..8} in pixels
  accent: "#b4325a"
  accent_hover: "#872643"
  page_background: "#ffffff"
  text: "#1b1f27"
  sidebar_background: "#f3f4f7"
fonts:
  heading:
    family: Space Grotesk
    license: fonts/SpaceGrotesk-OFL.txt
    files:
      - {file: fonts/SpaceGrotesk-VF.woff2, weight: [300, 700], style: normal}
  body:
    family: Karla
    license: fonts/Karla-OFL.txt
    files:
      - {file: fonts/Karla-VF.woff2, weight: [200, 800], style: normal}
stylesheets: [extra.css]         # optional, loaded after the generated rules
pdf:
  band_rule: none
  accent: "#b4325a"
  heading_font: heading
  body_font: body
```

The files it names (the fonts, their licenses, and `extra.css`) must exist in `theme/`; leave out `fonts`, `stylesheets`, and the `_font` keys when you have none. Every option is optional. An option you leave out keeps the look of the backend. Quote the colors, because an unquoted `#` starts a YAML comment. Then build the guide:

```bash
make site
```

`make preview` follows `theme/` and rebuilds when a file in it changes, also when you create the directory while the preview runs. (gfm has no rendered preview; use `make site`.)

## Color options per format

| Option | Antora | MkDocs | gfm | What it colors |
|---|---|---|---|---|
| `header_background` | yes | yes | no | the header; menus and the search field get lighter or darker shades of it |
| `header_text` | yes | yes | no | text and icons in the header, and the text of an Antora `wordmark` or `logo_text` |
| `header_rule` | yes | yes | no | a line along the bottom edge of the header |
| `accent` | yes | yes | yes | links, and the other places the backend uses its accent color |
| `accent_hover` | yes | yes | yes | links under the pointer; without it, a shade of `accent` |
| `page_background` | yes | yes | yes | the page |
| `text` | yes | yes | yes | body text and headings |
| `sidebar_background` | yes | no | no | the navigation |
| `code_background` | no | yes | yes | code blocks |

Validation rejects an option the guide's adapter does not have. The list comes from the `theme` block in the adapter's `adapter.yaml`.

**Antora.** The options override the rules of the pinned UI bundle. Tinted areas of the page, such as code blocks and admonition bodies, follow `page_background`. A guide with a theme needs no `branding` block; with one, the block still sets the logo, the footer, and the favicon. A `wordmark` is drawn in the theme's heading font, or its body font when there is no heading font, and in the color `header_text`. In the `logo_text` layout, the Red Hat hat and the Red Hat wordmark keep their colors, and only the product name follows the theme.

**MkDocs.** `header_background` is Material's primary color and `accent` its accent and link color. Only MkDocs has a second scheme: put its colors under `alternate`, with the same option names, and readers get a switch between light and dark.

```yaml
scheme: light
colors: {page_background: "#ffffff", text: "#1b1f27"}
alternate: {page_background: "#171c2b", text: "#e3e6ee"}
```

`theme.palette` in `mkdocs.yml` is replaced by a theme with colors, and `theme.font` by a theme with fonts. Validation says so in a warning. No other change to `mkdocs.yml` is needed.

**gfm.** The theme shapes the pages that `make site` renders with pandoc, the tarballs made from them, and the PDF. **GitHub's own rendering of the pages cannot be themed.** Readers who open the guide on github.com see GitHub's colors and fonts. The theme is applied by a call in `pandoc/render.sh`. Guides created before toolkit 0.10.0 lack that call; validation names the problem, and `/guide:evolve --theme` shows the lines together with the pack and adds them when you approve it.

## Fonts and licenses

Font files are part of the guide project. `.woff2`, `.woff`, `.ttf`, and `.otf` work, as variable or static fonts. `weight` is one integer, or `[first, last]` for a variable font. A static family lists one entry per file.

- Every font needs a license file next to it (in the same directory), named in `license`. The license is published with the site, as the SIL Open Font License requires.
- A font given as a URL fails validation.
- When a theme sets at least one font, the site requests no font from a third party. Antora drops its Google Fonts links, and Material's font loading is turned off. A heading font you leave out falls back to the body font; a body or code font falls back to the reader's system fonts.
- When a theme sets no font, the backend loads its fonts as it does today.

## PDF values

The `pdf` block is the same for every format.

| Key | Value | Without it |
|---|---|---|
| `band_background` | color of the band at the top of the title page | `header_background`; without that, today's title page |
| `band_text` | color of the guide title in the band | white, or black on a band that is too light for white |
| `band_rule` | `none`, or a rule under the band | no rule |
| `accent` | color of links | today's link color |
| `heading_font`, `body_font`, `code_font` | a role from `fonts`: `heading`, `body`, or `code` | today's PDF font |

The band shows the guide's logo when it has one. Otherwise it shows the guide title, which is the case for every MkDocs and gfm guide. The colors under `colors` do not reach the PDF, which stays dark text on white.

**Known limit**: in a printed heading, a link or another inline element, such as emphasized words, is set in the body font and not in the heading font, and a link has the color `accent`. The `neutral` look has always printed them this way.

## What a theme may contain

`theme/` holds data only. These file types are allowed: `.css`, `.woff2`, `.woff`, `.ttf`, `.otf`, `.txt`, `.md`, `.yaml`, `.yml`, `.json`, `.svg`, `.png`, `.jpg`, and `.webp`. File names use letters, digits, and `. _ / -`. Validation fails for everything else, and for:

- a symbolic link;
- a stylesheet that refers to anything but a file inside `theme/`, through `@import`, `url()`, `src()`, or `image-set()`; this includes `data:` URLs;
- a stylesheet that cannot be read reliably: an open comment or string, more than 100 nested blocks, or an unusual character (such as a no-break space or an arrow) outside a string;
- an SVG file with `<script>`, `<foreignObject>`, an `on...` attribute, elements inside `<style>`, or a reference that leaves the file or `theme/`;
- a file named `guide-theme.css`, the name of the generated stylesheet.

A color pair below a contrast of 4.5:1 is a warning, not an error: text on page background, header text on header background, links on page background, and text on the sidebar (Antora) or on code blocks (MkDocs and gfm). For a color you leave out, the check takes the backend's own color of the scheme.

```bash
uv run tools/guide/theme.py validate
```

`make check` runs the same checks. It also fails when a built page does not load the theme, still loads Google Fonts although the theme sets a font, or when a theme font is missing from the site.

## Theme packs

A theme pack is a ready-made look. `/guide:create` lists the packs after you choose the format. `/guide:evolve --theme` lists them for an existing guide.

Two packs ship with the plugin and work offline:

| Pack | Look |
|---|---|
| `base` | the look of the backend itself; it sets nothing, so the guide follows the backend when its look changes |
| `neutral` | a black header with a red rule, and the Red Hat fonts |

All other packs come from the latest release of the central catalog. When it cannot be reached, create and evolve say so in one line and offer the built-in packs. The list shows a preview image per pack; when the images do not arrive within 10 seconds, the rest of the packs is listed without one. `CC_GUIDE_THEME_CATALOG` points both commands at another catalog, as an https URL or a directory.

A pack supports a format in one of three ways:

- **native**: the pack has its own theme for the format.
- **mapped**: the adapter derives the theme from the pack's design intent, and every option gets a value.
- **drafted**: the mapping leaves an option open, mostly because a color would be hard to read. In MkDocs, an open `accent` keeps Material's own link color.

A pack whose author did not name your format is still listed, in a separate group, marked mapped or drafted.

### Adopting a pack

Adopting copies the pack's theme for the guide's format into `theme/`, with the fonts and licenses it uses. `guide.yaml` records where it came from:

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

From then on the theme is yours to edit. You see what would change before anything is written, and declining leaves the guide as it was. A pack whose files do not match the checksums of the catalog index is refused.

### Drafting

For a drafted pack, the running Claude Code session proposes a value for each open option. You then see the proposed theme and three images: the guide's start page, one content page, and the PDF title page. They are rendered in a temporary copy of the guide. A guide without pages shows a sample page instead. The theme is written only after you approve it, and later builds use it like any other, without a model.

### Switching and updating

`/guide:evolve --theme` switches to another pack. It also offers an update when the adopted pack has a newer version; a regular `/guide:evolve` mentions that in one line.

An update works file by file. A file you did not touch takes the new version, or goes when the new version drops it. For a file you changed, you see both versions and keep yours or take the pack's. A kept file stays marked as yours, so the next update asks again. When you keep your `theme.yaml`, the fonts, licenses, and stylesheets it names stay as well, also when the new version no longer has them; they count as yours from then on. After your choices you see a preview of the result, and nothing is written before you approve it.

The same steps are available as commands. Run them from a checkout of the plugin:

```bash
uv run guide/toolkit/themepack.py list --format mkdocs
uv run guide/toolkit/themepack.py stage --root <guide> --pack neutral --out /tmp/stage
uv run guide/toolkit/themepack.py diff --stage /tmp/stage
uv run guide/toolkit/themepack.py apply --stage /tmp/stage        # --keep PATH, --take PATH, --add-hook
uv run guide/toolkit/themepack.py status --root <guide>
```

### No theme, or the neutral pack

For a new Antora guide, declining a theme and picking `neutral` give the same pages and the same PDF. They differ in what you can do later:

- **Declined**: create writes `branding.theme: neutral`. The look comes with the toolkit, and only `branding.color` can change it.
- **Adopted `neutral`**: the look is a project theme in `theme/`. You can edit every option and update the pack.

A MkDocs or gfm guide without a theme keeps the look of its backend, as with `base`.

## Moving from `branding.theme` and `branding.color`

Colors and fonts come from one place. A guide with a project theme must not set `branding.theme` or `branding.color`; validation fails and names the key. Both settings keep working in guides without a project theme.

`/guide:evolve --theme` offers the migration:

| Before | After |
|---|---|
| `theme: neutral` | the `neutral` pack |
| `theme: stock`, or no `theme` | the `base` pack |
| `color: "#3e8635"` | `accent: "#3e8635"` in the project theme, with the same hover shade as before |

The two settings leave `guide.yaml`. Logo, alt text, footer, favicon, and your comments stay. The pages look the same afterwards. The accent counts as your own change, so an update of the pack asks before it replaces it.

## Pack format

```text
<name>/
├── pack.yaml                    # manifest
├── intent.yaml                  # design intent
├── variants/<backend>/          # native variants: theme.yaml and its own files
├── fonts/                       # shared fonts, with licenses
└── previews/<backend>.png
```

The **manifest** names the pack (`name`, `title`, `description`, `version`, `author`, `license`) and its backends. Each backend entry has the adapter's theme `contract`, the `variant` (`native`, `mapped`, or `drafted`), and a `preview` image.

The **design intent** describes the look without naming a backend. It has seven color roles (`header_background`, `header_text`, `accent`, `rule`, `page_background`, `text`, `surface`), three fonts, a scheme, an optional second scheme, and a short description. All roles and fonts are required. `surface` is the background of secondary areas, such as the sidebar and code blocks.

Each adapter states in `adapter.yaml` which role an option comes from, so the same intent always gives the same theme. An option is left open when its color misses 4.5:1 against the background it is shown on, and the sidebar or code block background when the text on it does or is left open itself.

A native variant is a project theme as described above. It refers to shared fonts as `fonts/<file>`. When an adapter's theme contract changes, variants written for the old one are no longer used; adoption then offers the mapping instead.

## Contributing a pack

New packs arrive as pull requests in the catalog repository. Its content, with the rules for authors and the workflows, is in `guide/templates/theme-catalog/`. Check a pack before you open the pull request:

```bash
uv run guide/toolkit/themepack.py check <pack directory> --build
```

The command prints how each backend is supported, or one line per problem. With `--build` it adopts the pack in a sample guide for every native and mapped backend and builds it. It never calls a model; a drafted backend is reported with its open options and not built.

To try a pack in a guide, build a catalog from a directory of packs:

```bash
uv run guide/toolkit/themepack.py index <packs directory> --out /tmp/catalog
CC_GUIDE_THEME_CATALOG=/tmp/catalog uv run guide/toolkit/themepack.py list --format antora
```
