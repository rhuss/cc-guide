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


# --- file scans (research R11, FR-007, FR-008, FR-012) -------------------------------------


@pytest.mark.parametrize("css,refs", [
    ('@import "https://x";', ["https://x"]),
    ("@import url(x);", ["x"]),
    ("@import url('https://x') screen;", ["https://x"]),
    ("@\\69mport 'https://x';", ["https://x"]),
    ("@import/**/'https://x';", ["https://x"]),
    ("a{background:\\75rl(https://x)}", ["https://x"]),
    ("a{background:URL( 'https://x' )}", ["https://x"]),
    ("a{background:u\\72 l(https://x)}", ["https://x"]),
    # both strings of research R11 hide the URL from a scan with regular expressions
    ("a{--x:\\2f\\2a ;background:url(https://x);--y:\\2a\\2f }", ["https://x"]),
    ('a{content:"/*";background:url(https://x);--y:"*/"}', ["https://x"]),
    ('@font-face{src:src("https://x")}', ["https://x"]),
    ('a{background:image-set("https://x" 1x, "y.png" 2x)}', ["https://x", "y.png"]),
    ('a{background:-webkit-image-set(url(https://x) 1x)}', ["https://x"]),
    ('a{background:image-set("x.png" type("image/png") 1x)}', ["x.png"]),
    ("a{background:url(data:image/png;base64,AA==)}", ["data:image/png;base64,AA=="]),
    ("a{background:url(ht\\74ps://x)}", ["https://x"]),
    ("/* url(https://x) */ a{color:red}", []),
    ('a{content:"url(https://x)"}', []),
    ("a{b:c}/* it's */d{background:url(x.svg)}", ["x.svg"]),
    ("a:hover>b::after{width:calc(1px + 2%);margin:-1px;color:#url}", []),
    # custom properties can carry a string into image-set() and src()
    ('a{--u:"https://x";background:image-set(var(--u) 1x)}', ["var()"]),
    ('a{--u:"https://x";background:src(var(--u))}', ["var()"]),
])
def test_css_references(css, refs):
    assert theme.css_references(css) == refs


@pytest.mark.parametrize("css", [
    "a{b:c}/* open", 'a{content:"open', "a{content:'a\nb'}", "a{background:url(https://x y)}",
    "a{background:url(a'b)}", "a{background:url(x", '@charset "shift_jis"; a{b:c}',
])
def test_unreadable_css(css):
    with pytest.raises(ValueError):
        theme.css_references(css)


def files_of(tmp_path, files: dict) -> Path:
    base = tmp_path / "scan"
    for rel, content in files.items():
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content) if isinstance(content, bytes) else path.write_text(content)
    return base


FONTS = {"fonts/x.woff2": b"wOF2", "fonts/OFL.txt": "license"}
ONLY = "only files inside theme/ are allowed"


@pytest.mark.parametrize("css,target", [
    ("a{background:url(https://x/y.png)}", "https://x/y.png"),
    ('@import "../x.css";', "../x.css"),
    ("a{background:url(none.png)}", "none.png"),
    ("a{background:url(../../x)}", "../../x"),
    ("a{background:url(data:image/png,AA)}", "data:image/png,AA"),
    ("a{background:url(%2e%2e/x.css)}", "%2e%2e/x.css"),
    ("a{background:url(/fonts/x.woff2)}", "/fonts/x.woff2"),
    ("a{background:url(//host/x.woff2)}", "//host/x.woff2"),
    ('@import "../fonts/OFL.txt";', "../fonts/OFL.txt"),
])
def test_stylesheet_reference_problems(css, target, tmp_path):
    base = files_of(tmp_path, {**FONTS, "css/x.css": css})
    assert theme.check_files(base, "theme") == [("theme/css/x.css", f"reference to {target}; {ONLY}")]


def test_unreadable_stylesheet_is_a_problem(tmp_path):
    base = files_of(tmp_path, {"x.css": "a{}/*", "y.css": b"a{content:'\xff'}"})
    out = theme.check_files(base, "theme")
    assert [loc for loc, _ in out] == ["theme/x.css", "theme/y.css"]
    assert all(msg.startswith("cannot be read as CSS (") for _, msg in out)


def test_clean_theme_files(tmp_path):
    base = files_of(tmp_path, {
        **FONTS, "theme.yaml": "schema: 1\n", "data.json": "{}", "img/a.png": b"png", "img/b.svg": CLEAN_SVG,
        "css/x.css": "@font-face{src:url(../fonts/x.woff2)} a{background:url('../img/b.svg#g')}",
        "x.css": '@import "css/x.css"; a{background:url(./img/a.png?v=1)}'})
    assert theme.check_files(base, "theme") == []


SVG = '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">%s</svg>'
CLEAN_SVG = '<?xml version="1.0" encoding="UTF-8"?>\n' + SVG % (
    '<style>.a{fill:url(#g)}</style><defs><linearGradient id="g"/></defs><use href="#a"/><use xlink:href="#a"/>'
    '<path id="a" fill="url(#g)" style="fill:url(#g)" aria-label="it\'s (new)"/>')


def test_clean_svg(tmp_path):
    base = files_of(tmp_path, {"a.svg": CLEAN_SVG, "b.svg": SVG % '<use href="a.svg#a"/>'})
    assert theme.svg_problems(base / "a.svg", base) == [] and theme.svg_problems(base / "b.svg", base) == []


@pytest.mark.parametrize("body,message", [
    ("<script>1</script>", "<script> is not allowed in an SVG file"),
    ('<x:script xmlns:x="http://www.w3.org/1999/xhtml">1</x:script>', "<script> is not allowed in an SVG file"),
    ("<SCRIPT/>", "<SCRIPT> is not allowed in an SVG file"),
    ("<foreignObject/>", "<foreignObject> is not allowed in an SVG file"),
    ('<x:img xmlns:x="http://www.w3.org/1999/xhtml" src="https://x"/>', "<img> is not allowed in an SVG file"),
    ('<g onload="x()"/>', "attribute onload is not allowed in an SVG file"),
    ('<g xml:base="https://x/"/>', "attribute base is not allowed in an SVG file"),
    ('<a href="https://x"/>', f"reference to https://x; {ONLY}"),
    ('<image xlink:href="https://x/y.png"/>', f"reference to https://x/y.png; {ONLY}"),
    ('<image href="none.png"/>', f"reference to none.png; {ONLY}"),
    ('<image href="java\tscript:x()"/>', f"reference to java script:x(); {ONLY}"),
    ('<a><animate attributeName="href" to="https://x"/></a>', "<animate> of href is not allowed in an SVG file"),
    ('<a><set attributeName="xlink:href" to="#a"/></a>', "<set> of xlink:href is not allowed in an SVG file"),
    ('<style>@import "https://x";</style>', f"reference to https://x; {ONLY}"),
    ("<style>a{}/*</style>", "cannot be read as CSS (unterminated comment)"),
    ('<g style="fill:url(https://x)"/>', f"reference to https://x; {ONLY}"),
    ('<g fill="url(https://x)"/>', f"reference to https://x; {ONLY}"),
    ('<g filter="\\75rl(https://x)"/>', f"reference to https://x; {ONLY}"),
])
def test_svg_problems(body, message, tmp_path):
    base = files_of(tmp_path, {"img/a.svg": SVG % body})
    assert theme.svg_problems(base / "img/a.svg", base) == [message]


def test_svg_documents_that_fail(tmp_path):
    base = files_of(tmp_path, {
        "a.svg": '<?xml-stylesheet href="https://x"?>' + SVG % "",
        "b.svg": '<!DOCTYPE svg [<!ENTITY a "b">]>' + SVG % "&a;",
        "c.svg": "<svg><g></svg>",
        "d.svg": "<html/>",
    })
    out = dict(theme.check_files(base, "theme"))
    assert out["theme/a.svg"] == "processing instruction xml-stylesheet is not allowed in an SVG file"
    assert out["theme/b.svg"] == "DOCTYPE is not allowed in an SVG file"
    assert out["theme/c.svg"].startswith("cannot be read as SVG (")
    assert out["theme/d.svg"] == "cannot be read as SVG (the root element is html)"


@pytest.mark.parametrize("name,message", [
    ("helper.js", "file type not allowed in a theme"),
    ("partials/head.hbs", "file type not allowed in a theme"),
    ("LICENSE", "file type not allowed in a theme"),
    ('img/a"b.png', theme.NAME_MSG),
    ("img/a)b.png", theme.NAME_MSG),
    ("img/a b.png", theme.NAME_MSG),
    ("guide-theme.css", "guide-theme.css is generated; use another name"),
])
def test_file_rules(name, message, tmp_path):
    base = files_of(tmp_path, {name: ""})
    assert theme.check_files(base, "theme") == [(f"theme/{name}", message)]


def test_links_are_refused(tmp_path):
    base = files_of(tmp_path, {"a.css": "a{b:c}"})
    (base / "b.css").symlink_to("a.css")
    (base / "dir").symlink_to(tmp_path)
    message = "links are not allowed in a theme"
    assert theme.check_files(base, "theme") == [("theme/b.css", message), ("theme/dir", message)]
    link = tmp_path / "theme"
    link.symlink_to(base)
    assert theme.check_files(link, "theme") == [("theme", message)]


def test_a_font_needs_a_license_file_next_to_it(tmp_path):
    base = files_of(tmp_path, {"fonts/x.woff2": b"x", "fonts/x.css": "", "OFL.txt": "license"})
    assert theme.check_files(base, "theme") == [("theme/fonts/x.woff2", "font x.woff2 has no license file")]


@pytest.mark.parametrize("fmt", FORMATS)
def test_plain_theme_files_pass(fmt, tmp_path):
    assert theme.check_files(plain(fmt, tmp_path / "theme"), "theme") == []
