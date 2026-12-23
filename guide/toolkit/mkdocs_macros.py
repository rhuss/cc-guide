"""Baseline values and experimental labels for the MkDocs adapter (mkdocs-macros-plugin).

mkdocs.yml loads this file as the macros module (module_name: tools/guide/mkdocs_macros).
The adapter uses non-default Jinja delimiters so that Go, Helm, Ansible, and shell
syntax in listings ({{ .Values.x }}, {% if %}, ${#array[@]}) never reaches Jinja:

  {{= attr("mini-commit-short") }}                         a baseline value
  {{= experimental("in-review", "Status history", 4) }}    an experimental label
  {{= baseline_note() }}                                   the baseline note

attr() fails the build on an unknown name, so a missing baseline value cannot slip
through (FR-018). The values come from tools/guide/attrs.py, the same code the other
adapters use. define_env also stops the build when guide.yaml has a branding block,
which the MkDocs adapter does not support (tools/guide/branding.py); every `mkdocs
build` (site, site-internal, check, preview) loads this module.

A project theme (theme/theme.yaml, tools/guide/theme.py) is applied here too, so it needs
no change in mkdocs.yml: define_env checks it, sets Material's palette and turns off its
font loading, and puts assets/theme/guide-theme.css in front of extra_css; on_post_build
writes that stylesheet and the theme's files into the built site, and
build/theme/theme.json for the PDF printer.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import attrs  # noqa: E402
import branding  # noqa: E402
import guidecfg  # noqa: E402
import theme as project_theme  # noqa: E402

TIERS = {
    "in-review": "Experimental: in review",
    "on-main": "Experimental: on main",
}


def label(tier: str, feature: str, pr: int | str, baseline: guidecfg.Baseline, captured: str) -> str:
    """Markdown for an experimental admonition (contracts/page-conventions.md, section 4)."""
    if tier not in TIERS:
        raise ValueError(f"unknown experimental tier {tier!r} (expected in-review or on-main)")
    cr = baseline.change_request(int(pr))
    ref = f"change request #{pr}"
    if cr is not None:
        src = baseline.source(cr.source)
        if src is not None and src.web_url.startswith(("http://", "https://")):
            ref = f"[change request #{pr}]({src.web_url}/pull/{pr})"
    if tier == "in-review":
        body = (f"{feature} is not part of the baseline. It is proposed in {ref} (status as of "
                f"{captured}) and may change or be dropped before it merges.")
    else:
        body = (f"{feature} is an experimental feature. It is merged on the default branch "
                f"({ref}) but not part of the pinned release, and its behavior may change.")
    return f'!!! experimental "{TIERS[tier]}"\n\n    {body}\n'


# --- project theme (specs/010-theme-packs, contracts/theme-file.md) -----------------------

THEME_SITE_DIR = "assets/theme"
SCHEMES = {"light": "default", "dark": "slate"}         # Material's color schemes
# Material's own link colors for its default palette. With `primary: custom` it takes the
# header color instead, which may be the color of the page.
LINKS = {"light": "#4051b5", "dark": "#5488e8"}
TOGGLES = {"light": {"icon": "material/weather-night", "name": "Switch to dark mode"},
           "dark": {"icon": "material/weather-sunny", "name": "Switch to light mode"}}
MATERIAL_FONTS = {"text": "Roboto", "code": "Roboto Mono"}


def _schemes(theme: project_theme.Theme) -> list[tuple[str, dict]]:
    """(scheme, colors) of a theme, the default scheme first."""
    other = "dark" if theme.scheme == "light" else "light"
    return [(theme.scheme, theme.colors)] + ([(other, theme.alternate)] if theme.alternate else [])


def palette(theme: project_theme.Theme) -> list[dict]:
    """theme.palette for Material: one entry, or two with a toggle. `custom` keeps
    Material's own values for every color the theme does not set."""
    schemes = _schemes(theme)
    return [{"scheme": SCHEMES[name], "primary": "custom", "accent": "custom",
             **({"toggle": dict(TOGGLES[name])} if len(schemes) > 1 else {})} for name, _ in schemes]


def _variables(name: str, colors: dict) -> list[str]:
    """The --md-* declarations of one scheme. Material derives lighter tones by opacity;
    the suffixes are its own steps."""
    out: list[str] = []

    def add(name: str, value: str) -> None:
        out.append(f"--md-{name}: {value};")

    if back := colors.get("header_background"):
        text = colors.get("header_text", "#ffffff")
        add("primary-fg-color", back)
        add("primary-fg-color--light", project_theme.mix(back, text, 0.16))
        add("primary-fg-color--dark", project_theme.mix(back, text, 0.08))
    if text := colors.get("header_text"):
        add("primary-bg-color", text)
        add("primary-bg-color--light", text + "b3")
    if accent := colors.get("accent"):
        add("typeset-a-color", accent)
        add("accent-fg-color", accent)
        add("accent-fg-color--transparent", accent + "1a")
    elif name == "dark" or back:
        add("typeset-a-color", LINKS[name])
    if page := colors.get("page_background"):
        add("default-bg-color", page)
        add("default-bg-color--light", page + "b3")
        add("default-bg-color--lighter", page + "4d")
        add("default-bg-color--lightest", page + "1f")
    if text := colors.get("text"):
        add("default-fg-color", text)
        add("default-fg-color--light", text + "a6")
        add("default-fg-color--lighter", text + "52")
        add("default-fg-color--lightest", text + "12")
        add("typeset-color", text)
        add("code-fg-color", text)
    if code := colors.get("code_background"):
        add("code-bg-color", code)
        add("code-bg-color--light", code + "b3")
        add("code-bg-color--lighter", code + "4d")
    return out


def _family(value: object) -> str | None:
    return value if isinstance(value, str) and value and value.replace(" ", "").isalnum() else None


def theme_css(theme: project_theme.Theme, fonts: object = None) -> str:
    """assets/theme/guide-theme.css. Colors and fonts apply on screen only, as Material's
    own dark scheme does: make pdf prints the site, and the PDF values of the theme are set
    by tools/guide/print-pdf.mjs. fonts is the theme.font setting the theme replaces; it
    stays in effect for print."""
    lines = ["/* Generated by tools/guide/mkdocs_macros.py from theme/theme.yaml; do not edit. */"]
    lines += project_theme.font_face_css(theme).splitlines()
    lines.append("@media screen {")
    for name, colors in _schemes(theme):
        scheme = f'[data-md-color-scheme="{SCHEMES[name]}"]'
        if declarations := _variables(name, colors):
            lines.append(f"{scheme} {{ {' '.join(declarations)} }}")
        accent = colors.get("accent")
        if hover := colors.get("accent_hover") or (project_theme.hover_shade(accent, name) if accent else None):
            lines.append(f"{scheme} .md-typeset a:hover, {scheme} .md-typeset a:focus {{ color: {hover}; }}")
        rule = colors.get("header_rule")
        if isinstance(rule, project_theme.Rule):    # inset, so the header keeps its height
            lines.append(f"{scheme} .md-header {{ box-shadow: inset 0 -{rule.width}px 0 {rule.color}; }}")
    if theme.fonts:
        stack = project_theme.font_stack
        lines.append(f"body {{ --md-text-font-family: {stack(theme, 'body')}; "
                     f"--md-code-font-family: {stack(theme, 'code')}; }}")
        lines.append(".md-typeset h1, .md-typeset h2, .md-typeset h3, .md-typeset h4, .md-typeset h5, .md-typeset h6, "
                     f".md-header__title {{ font-family: {stack(theme, 'heading')}; }}")
    lines.append("}")
    if theme.fonts and fonts is not False:
        own = fonts if isinstance(fonts, dict) else {}
        names = {key: _family(own.get(key)) or default for key, default in MATERIAL_FONTS.items()}
        lines.append(f'@media print {{ :root {{ --md-text-font: "{names["text"]}"; --md-code-font: "{names["code"]}"; }} }}')
    return "\n".join(lines) + "\n"


def _apply_theme(env, root: Path) -> None:
    """Check the project theme and put it into the MkDocs configuration of this build."""
    problems, warnings = project_theme.check_guide(root)
    if problems:
        raise ValueError("project theme problems:\n" + "\n".join(f"{loc}: {msg}" for loc, msg in problems))
    for loc, msg in warnings:       # not the MkDocs logger: a logged warning fails the strict build
        print(f"{loc}: warning: {msg}", file=sys.stderr)
    env.guide_theme = None
    if not project_theme.exists(root):
        return
    theme = project_theme.load(root)
    env.guide_theme = (theme, None)
    if theme.empty:
        return
    material = env.conf["theme"]
    if project_theme.sets_palette(theme):
        material["palette"] = palette(theme)
    fonts = material["font"] if "font" in material else None
    if theme.fonts:
        material["font"] = False
    env.guide_theme = (theme, theme_css(theme, fonts))
    sheets = [project_theme.GENERATED_CSS, *theme.stylesheets]
    env.conf["extra_css"][:0] = [f"{THEME_SITE_DIR}/{sheet}" for sheet in sheets]


def on_post_build(env) -> None:
    """Write the project theme's stylesheet and files into the built site."""
    theme, css = getattr(env, "guide_theme", None) or (None, None)
    if theme is None:
        return
    root = Path(env.project_dir)
    project_theme.write_pdf_info(root, theme)
    if css is not None:
        dest = Path(env.conf["site_dir"]) / THEME_SITE_DIR
        dest.mkdir(parents=True, exist_ok=True)     # a theme of colors only has no files to copy
        project_theme.copy_files(root, dest)
        (dest / project_theme.GENERATED_CSS).write_text(css, encoding="utf-8")


def define_env(env) -> None:
    root = Path(env.project_dir)
    problems, _ = branding.check_guide(root)
    if problems:
        raise ValueError("guide.yaml branding problems:\n" + "\n".join(problems))
    _apply_theme(env, root)
    baseline = guidecfg.load_baseline(root)
    values = attrs.values(baseline)

    @env.macro
    def attr(name: str) -> str:
        """A baseline value by attribute name (for example mini-commit-short)."""
        if name not in values:
            raise KeyError(f"unknown baseline attribute {name!r}; known: {', '.join(sorted(values))}")
        return values[name]

    @env.macro
    def experimental(tier: str, feature: str, pr: int | str) -> str:
        """An experimental label for an in-review or on-main change request."""
        return label(tier, feature, pr, baseline, baseline.captured)

    @env.macro
    def baseline_note() -> str:
        """The baseline note: which source revisions the guide was verified against."""
        return ('!!! note "Baseline"\n\n'
                f"    This guide was verified against {values['baseline-sources']} "
                f"(captured {values['baseline-date']}).\n")

    env.variables["baseline_values"] = values
