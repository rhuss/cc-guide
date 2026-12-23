"""Project themes (specs/010-theme-packs): adapter blocks, parsing, file scans, output, mapping."""
import shutil
from pathlib import Path

import pytest
import yaml

import theme

REPO = Path(__file__).resolve().parents[2]
ADAPTERS = REPO / "guide" / "adapters"
FORMATS = ("antora", "mkdocs", "gfm")

# --- adapter blocks (contracts/adapter-theme.md) ---------------------------------------

COMMON = {"accent", "accent_hover", "page_background", "text"}
HEADER = {"header_background", "header_text", "header_rule"}
OPTIONS = {
    "antora": COMMON | HEADER | {"sidebar_background"},
    "mkdocs": COMMON | HEADER | {"code_background"},
    "gfm": COMMON | {"code_background"},
}
SOURCES = {"header_background": "header_background", "header_text": "header_text", "header_rule": "rule",
           "accent": "accent", "accent_hover": "accent", "page_background": "page_background", "text": "text",
           "sidebar_background": "surface", "code_background": "surface"}
CONTRAST = {"header_text": "header_background", "accent": "page_background", "text": "page_background"}


@pytest.mark.parametrize("fmt", FORMATS)
def test_adapter_blocks_match_contract(fmt):
    block = yaml.safe_load((ADAPTERS / fmt / "adapter.yaml").read_text())["theme"]
    assert block["contract"] == 1
    assert block["alternate"] is (fmt == "mkdocs")
    colors = block["colors"]
    assert set(colors) == OPTIONS[fmt]
    for name, option in colors.items():
        assert option["from"] == SOURCES[name]
        assert option.get("contrast") == CONTRAST.get(name)
        assert option.get("contrast") is None or option["contrast"] in colors
        assert option.get("shade") == (0.75 if name == "accent_hover" else None)
        assert option.get("type") == ("rule" if name == "header_rule" else None)
        assert option["default"] == "none" if name == "header_rule" else option["default"].startswith("#")


# --- fixtures (tests/fixtures/themes) ----------------------------------------------------

THEMES = REPO / "tests" / "fixtures" / "themes"


def plain(fmt: str, dest: Path) -> Path:
    """The `plain` theme of a format as a theme directory: theme.yaml plus the shared files."""
    shutil.copytree(THEMES / "plain" / "shared", dest)
    shutil.copy(THEMES / "plain" / fmt / "theme.yaml", dest / "theme.yaml")
    return dest


def adapter(fmt: str) -> theme.AdapterTheme:
    return theme.load_adapter_theme(ADAPTERS / fmt / "adapter.yaml")


def test_fixture_fonts_are_small_and_licensed():
    fonts = THEMES / "plain" / "shared" / "fonts"
    files = sorted(fonts.glob("*.woff2"))
    assert len(files) == 2 and sum(f.stat().st_size for f in files) < 60_000
    for path in files:
        text = (fonts / f"{path.name.split('-')[0]}-OFL.txt").read_text()
        assert "SIL Open Font License" in text and "Reserved Font Name" not in text.splitlines()[0]


@pytest.mark.parametrize("fmt", FORMATS)
def test_plain_theme_sets_every_option_without_a_red_hat_value(fmt, tmp_path):
    base = plain(fmt, tmp_path / "theme")
    text = (base / "theme.yaml").read_text()
    parsed, problems = theme.parse(yaml.safe_load(text), adapter(fmt), base)
    assert problems == []
    assert set(parsed.colors) == OPTIONS[fmt] and set(parsed.fonts) == set(theme.ROLES)
    assert set(parsed.pdf) == set(theme.PDF_KEYS)
    assert "Red Hat" not in text and "#ee0000" not in text and "#151515" not in text


# --- parsing (contracts/theme-file.md) -------------------------------------------------


@pytest.fixture
def base(tmp_path):
    return plain("antora", tmp_path / "theme")


def data(**changes) -> dict:
    """The plain Antora theme's data with top-level keys replaced."""
    raw = yaml.safe_load((THEMES / "plain" / "antora" / "theme.yaml").read_text())
    raw.update(changes)
    return raw


def problems(raw, base, fmt="antora") -> list[tuple[str, str]]:
    parsed, out = theme.parse(raw, adapter(fmt), base)
    assert (parsed is None) == bool(out)
    return out


def font(**changes) -> dict:
    raw = {"family": "Karla", "license": "fonts/Karla-OFL.txt",
           "files": [{"file": "fonts/Karla-VF.woff2", "weight": [200, 800], "style": "normal"}]}
    raw.update(changes)
    return raw


def face(**changes) -> dict:
    return font(files=[{**{"file": "fonts/Karla-VF.woff2", "weight": 400}, **changes}])


T = "theme/theme.yaml"


@pytest.mark.parametrize("raw", [None, [], ["colors"], "colors", 3])
def test_theme_file_must_be_a_mapping(raw, base):
    assert problems(raw, base) == [(T, "must be a mapping")]


@pytest.mark.parametrize("changes,loc,message", [
    ({"layout": 1}, "layout", "unknown key"),
    ({"schema": 2}, "schema", "unsupported schema version 2 (expected 1)"),
    ({"adapter": "mkdocs"}, "adapter", "theme is for mkdocs, the guide uses antora"),
    ({"contract": 2}, "contract", "written for antora theme contract 2, the toolkit has 1; "
                                  "adopt the pack again with /guide:evolve --theme"),
    ({"scheme": "blue"}, "scheme", "must be light or dark (got blue)"),
    ({"colors": {"code_background": "#ffffff"}}, "colors.code_background",
     "not a theme option of the antora adapter"),
    ({"colors": {"accent": "red"}}, "colors.accent", "must be a #rrggbb color (got red)"),
    ({"colors": {"accent": "#fff"}}, "colors.accent", "must be a #rrggbb color (got #fff)"),
    ({"colors": {"accent": 112233}}, "colors.accent", "must be a #rrggbb color (got 112233)"),
    ({"colors": yaml.safe_load("accent: #b4325a")}, "colors.accent", "must be a #rrggbb color (got null)"),
    ({"colors": {"header_rule": "#ee0000"}}, "colors.header_rule", theme.RULE_MSG),
    ({"colors": {"header_rule": {"color": "#112233", "width": 9}}}, "colors.header_rule", theme.RULE_MSG),
    ({"colors": {"header_rule": {"color": "#112233", "width": 0}}}, "colors.header_rule", theme.RULE_MSG),
    ({"colors": {"header_rule": {"color": "#112233", "width": True}}}, "colors.header_rule", theme.RULE_MSG),
    ({"colors": {"header_rule": {"color": "#112233"}}}, "colors.header_rule", theme.RULE_MSG),
    ({"colors": ["accent"]}, "colors", "must be a mapping"),
    ({"alternate": {"accent": "#112233"}}, "alternate", "the antora adapter has one color scheme"),
    ({"pdf": {"page": 1}}, "pdf.page", "unknown key"),
    ({"pdf": {"band_text": "white"}}, "pdf.band_text", "must be a #rrggbb color (got white)"),
    ({"pdf": {"band_rule": 3}}, "pdf.band_rule", theme.RULE_MSG),
    ({"fonts": {"body": font()}, "pdf": {"heading_font": "heading"}}, "pdf.heading_font",
     "no such font role: heading"),
    ({"stylesheets": ["none.css"]}, "stylesheets[0]", "file not found: none.css"),
    ({"stylesheets": ["../x.css"]}, "stylesheets[0]", "must be a path inside theme/ (got ../x.css)"),
    ({"stylesheets": ["https://x/y.css"]}, "stylesheets[0]", "must be a path inside theme/ (got https://x/y.css)"),
    ({"stylesheets": "extra.css"}, "stylesheets", "must be a list"),
])
def test_parse_problems(changes, loc, message, base):
    changes.setdefault("pdf", {})
    assert problems(data(**changes), base) == [(f"{T}:{loc}", message)]


@pytest.mark.parametrize("raw,loc,message", [
    ({"serif": font()}, "fonts.serif", "unknown key"),
    ({"body": font(url="x")}, "fonts.body.url", "unknown key"),
    ({"body": font(license=None)}, "fonts.body.license", "font Karla has no license file"),
    ({"body": font(license="fonts/none.txt")}, "fonts.body.license", "file not found: fonts/none.txt"),
    ({"body": font(files=[])}, "fonts.body.files", "must be a non-empty list"),
    ({"body": face(file="https://fonts.example/x.woff2")}, "fonts.body.files[0].file",
     "font must be a file inside theme/ (got https://fonts.example/x.woff2)"),
    ({"body": face(file="//fonts.example/x.woff2")}, "fonts.body.files[0].file",
     "font must be a file inside theme/ (got //fonts.example/x.woff2)"),
    ({"body": face(file="fonts/none.woff2")}, "fonts.body.files[0].file", "file not found: fonts/none.woff2"),
    ({"body": face(file="../x.woff2")}, "fonts.body.files[0].file", "must be a path inside theme/ (got ../x.woff2)"),
    ({"body": face(file="/etc/x.woff2")}, "fonts.body.files[0].file",
     "must be a path inside theme/ (got /etc/x.woff2)"),
    ({"body": face(file='fonts/a"b.woff2')}, "fonts.body.files[0].file", theme.NAME_MSG),
    ({"body": face(weight=0)}, "fonts.body.files[0].weight", f"{theme.WEIGHT_MSG} (got 0)"),
    ({"body": face(weight=[700, 300])}, "fonts.body.files[0].weight", f"{theme.WEIGHT_MSG} (got [700, 300])"),
    ({"body": face(weight="bold")}, "fonts.body.files[0].weight", f"{theme.WEIGHT_MSG} (got bold)"),
    ({"body": face(style="oblique")}, "fonts.body.files[0].style", "must be normal or italic (got oblique)"),
])
def test_font_problems(raw, loc, message, base):
    assert problems(data(fonts=raw, pdf={}), base) == [(f"{T}:{loc}", message)]


@pytest.mark.parametrize("family", ['Ka"rla', "Ka'rla", "Ka\\rla", "a\nb", "x" * 81, "", None, 7])
def test_font_family_rules(family, base):
    out = problems(data(fonts={"body": font(family=family)}, pdf={}), base)
    assert [loc for loc, _ in out] == [f"{T}:fonts.body.family"]


def test_a_font_given_as_a_url_string_names_the_url(base):
    out = problems(data(fonts={"body": font(files=["https://fonts.example/x.woff2"])}, pdf={}), base)
    assert out[0] == (f"{T}:fonts.body.files[0]",
                      "font must be a file inside theme/ (got https://fonts.example/x.woff2)")


def test_parse_values(base):
    parsed, out = theme.parse(data(colors={"accent": "#B4325A", "header_rule": {"color": "#AABBCC", "width": 2}}),
                              adapter("antora"), base)
    assert out == []
    assert parsed.colors == {"accent": "#b4325a", "header_rule": theme.Rule("#aabbcc", 2)}
    assert parsed.fonts["heading"].files == [theme.Face("fonts/SpaceGrotesk-VF.woff2", (300, 700), "normal")]
    assert parsed.stylesheets == ["extra.css"] and not parsed.empty


def test_empty_theme(base):
    parsed, out = theme.parse({"schema": 1, "adapter": "antora", "contract": 1, "colors": None, "fonts": {}},
                              adapter("antora"), base)
    assert out == [] and parsed.empty and parsed.scheme == "light"


@pytest.mark.parametrize("fmt", FORMATS)
def test_dump_round_trip(fmt, tmp_path):
    base = plain(fmt, tmp_path / "theme")
    parsed, _ = theme.parse(yaml.safe_load((base / "theme.yaml").read_text()), adapter(fmt), base)
    text = theme.dump(parsed)
    again, out = theme.parse(yaml.safe_load(text), adapter(fmt), base)
    assert out == [] and again == parsed and theme.dump(again) == text


def test_adapter_without_a_theme_block(tmp_path):
    path = tmp_path / "adapter.yaml"
    path.write_text("format: antora\n")
    assert theme.load_adapter_theme(path) is None
