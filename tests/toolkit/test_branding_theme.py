"""guide/toolkit/branding.py: the project theme in the Antora overlay and the logo (specs/010-theme-packs)."""
import json
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

import branding
import theme

REPO = Path(__file__).resolve().parents[2]
PLAIN = REPO / "tests" / "fixtures" / "themes" / "plain"
GOLDEN = REPO / "tests" / "fixtures" / "branding"
SVG_NS = "{http://www.w3.org/2000/svg}"


def make(tmp_path: Path, block: dict | None = None, **changes) -> Path:
    """An Antora guide with the plain theme (top-level keys replaced by changes)."""
    root = tmp_path / "guide"
    shutil.copytree(PLAIN / "shared", root / "theme")
    raw = yaml.safe_load((PLAIN / "antora" / "theme.yaml").read_text())
    raw.update(changes)
    (root / "theme" / "theme.yaml").write_text(yaml.safe_dump(raw, sort_keys=False))
    guide = {"schema": 1, "title": "G", "format": "antora"}
    if block is not None:
        guide["branding"] = block
    (root / "guide.yaml").write_text(yaml.safe_dump(guide))
    return root


EMPTY = {"colors": {}, "fonts": {}, "stylesheets": [], "pdf": {}}


def files(ui: Path) -> list[str]:
    return sorted(p.relative_to(ui).as_posix() for p in ui.rglob("*") if p.is_file())


def text(root: Path, rel: str, view: str = "shareable") -> str:
    return (branding.render(root, view) / rel).read_text()


# --- the overlay (T009) --------------------------------------------------------------------

THEME_FILES = ["partials/head-meta.hbs", "partials/head-styles.hbs", "theme/extra.css", "theme/fonts/Karla-OFL.txt",
               "theme/fonts/Karla-VF.woff2", "theme/fonts/SpaceGrotesk-OFL.txt", "theme/fonts/SpaceGrotesk-VF.woff2",
               "theme/guide-theme.css", "theme/img/dots.svg"]


def test_overlay_of_a_theme_without_a_branding_block(tmp_path):
    root = make(tmp_path)
    ui = branding.render(root, "shareable")
    assert files(ui) == THEME_FILES
    assert not (ui.parent / "branding.json").exists()
    assert "googleapis" not in (ui / "partials" / "head-styles.hbs").read_text()


def test_overlay_of_a_branded_theme(tmp_path):
    root = make(tmp_path, {"wordmark": "Guide"})
    ui = branding.render(root, "internal")
    assert set(files(ui)) == {*THEME_FILES, branding.LOGO_FILE, branding.ALT_HELPER, branding.FOOTER_PARTIAL}
    assert set(json.loads((ui.parent / "branding.json").read_text())["generated"]) == set(files(ui))


def test_link_order(tmp_path):
    root = make(tmp_path)
    (root / "ui" / "supplemental" / "css").mkdir(parents=True)
    (root / "ui" / "supplemental" / "css" / "extra.css").write_text("a{}")
    hrefs = re.findall(r'href="\{\{\{uiRootPath\}\}\}/([^"]*\.css)"', text(root, "partials/head-meta.hbs"))
    assert hrefs == ["theme/guide-theme.css", "theme/extra.css", "css/extra.css"]


def test_empty_theme_equals_no_theme(tmp_path):
    block = {"wordmark": "Guide", "footer": "none"}
    root = make(tmp_path, block, **EMPTY)
    with_theme = {rel: (branding.render(root, "shareable") / rel).read_bytes()
                  for rel in files(branding.render(root, "shareable"))}
    shutil.rmtree(root / "theme")
    ui = branding.render(root, "shareable")
    assert {rel: (ui / rel).read_bytes() for rel in files(ui)} == with_theme


def test_author_file_wins_with_a_warning(tmp_path):
    root = make(tmp_path)
    own = root / "ui" / "supplemental" / "theme" / "extra.css"
    own.parent.mkdir(parents=True)
    own.write_text("/* mine */")
    assert text(root, "theme/extra.css") == "/* mine */"
    assert branding.check_guide(root) == ([], [
        "ui/supplemental/theme/extra.css: warning: shadows the file generated for theme/theme.yaml"])


def test_supplemental_files_conflict_without_a_branding_block(tmp_path):
    root = make(tmp_path)
    (root / "site.yml").write_text(yaml.safe_dump({"ui": {"supplemental_files": "./x"}}))
    assert branding.check_guide(root)[0] == [
        "site.yml:ui.supplemental_files: already set; move these files into ui/supplemental/"]


def test_render_refuses_an_invalid_theme(tmp_path):
    root = make(tmp_path)
    (root / "theme" / "x.js").write_text("")
    with pytest.raises(ValueError, match="theme/x.js: file type not allowed in a theme"):
        branding.render(root, "shareable")


def test_render_cli_prints_theme_problems(tmp_path, capsys):
    root = make(tmp_path)
    (root / "theme" / "x.js").write_text("")
    assert branding.main(["render", "--view", "shareable", "--root", str(root)]) == 1
    assert capsys.readouterr().err == "theme/x.js: file type not allowed in a theme\n"


def css_of(root: Path) -> dict[tuple[str, str], str]:
    """(selector, property) to value of the generated stylesheet, @media wrappers dropped."""
    out = {}
    for line in text(root, "theme/guide-theme.css").splitlines()[1:]:
        m = re.fullmatch(r"(?:@media [^{]+ \{ )?(.+?) \{ ([a-z-]+): (.+); \}(?: \})?", line)
        if not line.startswith("@font-face"):
            out[m.group(1), m.group(2)] = m.group(3)
    return out


def test_stylesheet_values(tmp_path):
    css = css_of(make(tmp_path))
    assert css[".navbar", "background"] == "#1f2a44" and css[".navbar", "color"] == "#f4f6fb"
    assert css[".navbar", "box-shadow"] == "inset 0 -4px 0 #d9a441"
    assert css[".navbar-dropdown", "background-color"] == theme.mix("#1f2a44", "#f4f6fb", 0.08)
    assert css["body", "background"] == "#fdfcf8" and css["body", "color"] == "#1b1f27"
    assert css[".nav", "background"] == "#eef0f6"
    assert css[".doc .listingblock .title", "color"] == theme.mix("#1b1f27", "#fdfcf8", 0.24)
    assert css[".doc a", "color"] == "#b4325a" and css[".doc a:hover", "color"] == "#872643"
    assert css[".doc a.unresolved", "color"] == "#e00"
    assert css[".toc .toc-menu a.is-active", "color"] == "#1b1f27"       # follows the text color
    assert css[".doc h1", "font-family"].startswith('"Space Grotesk"')
    assert css["body", "font-family"].startswith('"Karla"')
    assert not any("Red Hat" in value for value in css.values())


def test_unset_options_are_not_written(tmp_path):
    css = css_of(make(tmp_path, colors={"accent": "#0066cc", "header_rule": "none"}, fonts={}, pdf={}))
    assert css[".doc a:hover", "color"] == "#004d99"                     # derived as in spec 002
    assert css[".toc .toc-menu a.is-active", "color"] == "#151515"
    assert css[".navbar", "box-shadow"] == "none"
    assert {prop for _, prop in css} == {"color", "border-left-color", "outline-color", "border-color", "box-shadow"}


def test_google_fonts_stay_without_a_theme_font(tmp_path):
    assert "partials/head-styles.hbs" not in files(branding.render(make(tmp_path, fonts={}, pdf={}), "shareable"))


def test_only_one_font_replaces_all(tmp_path):
    raw = yaml.safe_load((PLAIN / "antora" / "theme.yaml").read_text())["fonts"]
    css = css_of(make(tmp_path, fonts={"heading": raw["heading"]}, pdf={}))
    assert css["body", "font-family"].startswith("system-ui") and css["code", "font-family"].startswith("ui-monospace")


# --- the logo (T010) -------------------------------------------------------------------------


def static_font(path: Path, weight: int, family: str = "Karla") -> None:
    font = instantiateVariableFont(TTFont(PLAIN / "shared" / "fonts" / "Karla-VF.woff2"), {"wght": weight})
    font.flavor = None
    font.save(path)


def logo_of(root: Path) -> str:
    svg = text(root, branding.LOGO_FILE)
    ET.fromstring(svg)
    return svg


def fills(svg: str) -> list[str]:
    return [g.get("fill") for g in ET.fromstring(svg).iter(f"{SVG_NS}g") if g.get("transform")]


def test_wordmark_in_the_heading_font_and_header_text_color(tmp_path):
    svg = logo_of(make(tmp_path, {"wordmark": "Guide"}))
    assert "rendered from the font Space Grotesk (license: theme/fonts/SpaceGrotesk-OFL.txt)" in svg
    assert "Red Hat" not in svg and fills(svg) == ["#f4f6fb"]
    assert svg == logo_of(tmp_path / "guide")                            # deterministic


def test_wordmark_in_a_static_ttf(tmp_path):
    root = make(tmp_path, {"wordmark": "Guide"})
    static_font(root / "theme" / "fonts" / "Karla-400.ttf", 400)
    static_font(root / "theme" / "fonts" / "Karla-700.ttf", 700)
    raw = yaml.safe_load((root / "theme" / "theme.yaml").read_text())
    raw["fonts"]["heading"] = {"family": "Karla", "license": "fonts/Karla-OFL.txt", "files": [
        {"file": "fonts/Karla-700.ttf", "weight": 700}, {"file": "fonts/Karla-400.ttf", "weight": 400}]}
    (root / "theme" / "theme.yaml").write_text(yaml.safe_dump(raw))
    face = branding._logo_font(root, theme.load(root), 500)
    assert face.path.name == "Karla-400.ttf" and branding._logo_font(root, theme.load(root), 700).path.name == "Karla-700.ttf"
    assert 'viewBox="0 0 ' in logo_of(root) and "the font Karla" in logo_of(root)


def test_wordmark_in_the_body_font_without_a_heading_font(tmp_path):
    raw = yaml.safe_load((PLAIN / "antora" / "theme.yaml").read_text())["fonts"]
    assert "the font Karla" in logo_of(make(tmp_path, {"wordmark": "Guide"}, fonts={"body": raw["body"]}, pdf={}))


def test_wordmark_color_without_a_theme_font(tmp_path):
    svg = logo_of(make(tmp_path, {"wordmark": "OpenClaw on OpenShift"}, fonts={}, pdf={}))
    golden = (GOLDEN / "wordmark-openclaw.svg").read_text()
    assert fills(svg) == ["#f4f6fb"] and svg.replace("#f4f6fb", "#fff") == golden


def test_a_character_only_the_theme_font_has(tmp_path):
    # Red Hat Display has no glyph for it; the theme's font gets one.
    root = make(tmp_path, {"wordmark": "A\u6f22"})
    path = root / "theme" / "fonts" / "SpaceGrotesk-VF.woff2"
    font = TTFont(path)
    for table in font["cmap"].tables:
        table.cmap[0x6F22] = "A"
    font.save(path)
    assert branding.check_guide(root) == ([], []) and theme.check_guide(root)[0] == []
    assert logo_of(root).count("<path") == 2


def test_family_name_with_dashes_keeps_the_comment_valid(tmp_path):
    raw = yaml.safe_load((PLAIN / "antora" / "theme.yaml").read_text())["fonts"]
    raw["heading"]["family"] = "A---B--"
    assert "the font A- - -B- - (license" in logo_of(make(tmp_path, {"wordmark": "Guide"}, fonts=raw))


def test_logo_text_keeps_the_hat(tmp_path):
    svg = logo_of(make(tmp_path, {"logo_text": "Kits"}))
    stock = branding.logo_svg("Kits")
    assert "<text" not in svg and "the font Space Grotesk" in svg and "Mozilla Public License" in svg
    assert fills(svg)[-1] == "#f4f6fb"
    assert re.findall(r'<path d="M316[^>]*>', svg) == re.findall(r'<path d="M316[^>]*>', stock)


def test_logo_text_without_a_theme_font_stays_text(tmp_path):
    svg = logo_of(make(tmp_path, {"logo_text": "Agent Starter Kits"}, fonts={}, pdf={}))
    golden = (GOLDEN / "stock-logo-agent-starter-kits.svg").read_text()
    text_of = branding.TEXT_ELEMENT_RE.findall
    assert text_of(svg) == [text_of(golden)[0].replace('fill="#fff"', 'fill="#f4f6fb"')]
    assert branding.TEXT_ELEMENT_RE.sub("", svg) == branding.TEXT_ELEMENT_RE.sub("", golden)


def test_own_logo_stays_as_it_is(tmp_path):
    root = make(tmp_path, {"logo": "own.svg", "logo_alt": "Own"})
    (root / "own.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    assert text(root, branding.LOGO_FILE) == (root / "own.svg").read_text()
