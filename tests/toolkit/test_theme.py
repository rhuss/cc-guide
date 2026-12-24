"""Project themes (specs/010-theme-packs): adapter blocks, parsing, file scans, output, mapping."""
import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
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
CONTRAST = {"header_text": "header_background", "accent": "page_background", "text": "page_background",
            "sidebar_background": "text", "code_background": "text"}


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
        assert ("default_dark" in option) is (fmt == "mkdocs")      # only MkDocs has a dark scheme of its own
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
    ({"body": font(files=[None])}, "fonts.body.files[0]", "must be a mapping with file and weight"),
    ({"body": font(files=[{}])}, "fonts.body.files[0]", "must be a mapping with file and weight"),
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
    # tokens a browser ends earlier than a loose scan: what follows is a raw url(), and the
    # /* in it opens no comment (each one loaded its URL in Chromium)
    ("a{x:1.url(/*)}b{background:url(https://x)}/**/", ["/*", "https://x"]),
    ("a{x:1.2.url(/*)}b{background:url(https://x)}/**/", ["/*", "https://x"]),
    ("<!--url(/*){}b{background:url(https://x)}/**/", ["/*", "https://x"]),
    ("a{x:<!--url(/*);background:url(https://x);y:/**/z}", ["/*", "https://x"]),
    # units and exponents stay part of the number
    ("a{x:1url(/*)*/;y:1.5url(/*)*/;z:1e3url(/*)*/;width:1.5em}", []),
    ("<!-- a{b:c} -->", []),
])
def test_css_references(css, refs):
    assert theme.css_references(css) == refs


@pytest.mark.parametrize("css", [
    "a{b:c}/* open", 'a{content:"open', "a{content:'a\nb'}", "a{background:url(https://x y)}",
    "a{background:url(a'b)}", "a{background:url(x", '@charset "shift_jis"; a{b:c}',
    # browsers disagree whether these characters may start a name
    "a{x:\u00a0url(/*)}b{background:url(https://x)}/**/", "\u2192url(/*){}b{background:url(https://x)}/**/",
    "a{b:" + "(" * 200 + ")" * 200 + "}",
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
    ('<a ping="https://x" href="#a"/>', "attribute ping is not allowed in an SVG file"),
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
    # a browser reads the direct text of <style> only, and each value of an animation on its own
    ('<style><g>/*</g>a{fill:url(https://x)}<g>*/</g></style>',
     "<style> with elements in it is not allowed in an SVG file"),
    ('<g><animate attributeName="mask" values="/*;url(https://x#m)"/></g>', f"reference to https://x#m; {ONLY}"),
    ('<g><animate attributeName="mask" values="\';url(https://x#m)"/></g>', f"reference to https://x#m; {ONLY}"),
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


def test_control_characters_never_reach_a_message(tmp_path, base):
    files = files_of(tmp_path, {"a\x1b[2J\nb.png": ""})
    assert theme.check_files(files, "theme") == [("theme/a\\x1b[2J\\nb.png", theme.NAME_MSG)]
    raw = {"schema": 1, "adapter": "antora", "contract": 1, "x\n::error::y": 1, "scheme": "\x1b[31m\ud800"}
    _, problems = theme.parse(raw, adapter("antora"), base)
    assert ("theme/theme.yaml:x ::error::y", "unknown key") in problems
    assert ("theme/theme.yaml:scheme", "must be light or dark (got \\x1b[31m\\ud800)") in problems


def test_a_message_never_expands_yaml_aliases(base):
    levels = ["a0: &a0 [x, x, x, x, x, x, x, x, x]"]
    levels += [f"a{i}: &a{i} [{', '.join([f'*a{i - 1}'] * 9)}]" for i in range(1, 30)]
    bomb = yaml.safe_load("\n".join(levels))["a29"]
    _, problems = theme.parse({"schema": 1, "adapter": "antora", "contract": 1, "colors": {"accent": bomb}},
                              adapter("antora"), base)
    ((loc, message),) = problems
    assert loc == "theme/theme.yaml:colors.accent" and len(message) < 200


def test_a_huge_number_and_a_deep_file_are_problems(tmp_path):
    root = make_guide(tmp_path)
    path = root / "theme" / "theme.yaml"
    path.write_text(path.read_text().replace("scheme: light", "scheme: 0x" + "f" * 6000))
    assert ("theme/theme.yaml:scheme", "must be light or dark (got a number)") in theme.check_guide(root)[0]
    key = "? 0x" + "f" * 6000 + "\n: 1\n"
    path.write_text(key)
    assert ("theme/theme.yaml:a number", "unknown key") in theme.check_guide(root)[0]
    for block in ("colors", "pdf"):
        path.write_text(f"schema: 1\nadapter: antora\ncontract: 1\n{block}:\n  ? 0x{'f' * 6000}\n  : 1\n")
        assert [loc for loc, _ in theme.check_guide(root)[0]] == [f"theme/theme.yaml:{block}.a number"]


@pytest.mark.parametrize("text", ["[" * 5000, "schema: !!timestamp abc", "schema: !!bool maybe", 'schema: !!int ""',
                                  'schema: !!float ""'])
def test_yaml_the_library_cannot_build_is_a_problem(text, tmp_path):
    root = make_guide(tmp_path)
    (root / "theme" / "theme.yaml").write_text(text)
    ((loc, message),) = theme.check_guide(root)[0]
    assert loc == "theme/theme.yaml" and message.startswith("cannot be read as YAML (")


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


@pytest.mark.parametrize("rel,text,names", [
    ("css/a.css", '@import "b.css"; a { background: url(../img/x.png?v#y) } b { c: url(https://x/y.png) }',
     {"css/b.css", "img/x.png"}),
    ("a.css", "a{background:url(../x.png)} b{background:url(/y.png)} c{d:url(data:x)} /* url(z.png) */", set()),
    ("a.css", 'a{background:url("b.png")} c{content:"open', {"b.png"}),
    ("img/a.svg", '<svg xmlns:xlink="x"><text>it\'s</text><use href="#a"/><image xlink:href="b.png"/>'
                  '<g style="fill:url(c.svg#g)"/><style>a{fill:url(d.svg#g)}</style></svg>',
     {"img/b.png", "img/c.svg", "img/d.svg"}),
    ("a.svg", '<!DOCTYPE svg [<!ENTITY a "b">]><svg><image href="b.png"/></svg>', set()),
    ("a.svg", "<svg>", set()),
    ("notes.txt", "url(a.png)", set()),
])
def test_named_files(rel, text, names):
    assert theme.named_files(rel, text.encode()) == names


def test_references_of_an_svg_are_read_as_the_check_reads_them():
    svg = '<svg xmlns="http://www.w3.org/2000/svg"><image href=" dot.png "/></svg>'
    assert theme.named_files("img/a.svg", svg.encode()) == {"img/dot.png"}
    assert theme.named_files("a.svg", b'<?xml version="1.0" encoding="foo"?><svg/>') == set()


def test_a_name_longer_than_any_path_is_no_file():
    assert theme.named_files("theme.yaml", f"stylesheets: [{'x' * 5000}.css, a.css]".encode()) == {"a.css"}


def test_named_files_of_a_theme(base):
    assert theme.named_files("theme.yaml", (base / "theme.yaml").read_bytes()) == {
        "extra.css", "fonts/Karla-OFL.txt", "fonts/Karla-VF.woff2", "fonts/SpaceGrotesk-OFL.txt",
        "fonts/SpaceGrotesk-VF.woff2"}


# --- colors ------------------------------------------------------------------------------


def test_contrast_ratios():
    assert theme.contrast("#000000", "#ffffff") == pytest.approx(21)
    assert theme.contrast("#ffffff", "#000000") == pytest.approx(21)
    assert theme.contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.005)
    assert theme.contrast("#123456", "#123456") == 1


def test_shade_and_mix():
    assert theme.shade("#0066cc", 0.75) == "#004d99"      # rounds half up
    assert theme.shade("#ff8040", 1.25) == "#ffa050"      # capped at 255
    assert theme.mix("#000000", "#ffffff", 0.5) == "#808080"
    assert theme.mix("#1f2a44", "#ffffff", 0) == "#1f2a44"


# --- check_guide ---------------------------------------------------------------------------


def make_guide(tmp_path, fmt="antora", guide: dict | None = None, **changes) -> Path:
    """A guide with the plain theme of a format; changes replace top-level theme keys."""
    root = tmp_path / "guide"
    root.mkdir()
    (root / "guide.yaml").write_text(yaml.safe_dump({"schema": 1, "title": "G", "format": fmt, **(guide or {})}))
    base = plain(fmt, root / "theme")
    if changes:
        raw = yaml.safe_load((base / "theme.yaml").read_text())
        raw.update(changes)
        (base / "theme.yaml").write_text(yaml.safe_dump(raw, sort_keys=False))
    if fmt == "gfm":
        (root / "pandoc").mkdir()
        (root / "pandoc" / "render.sh").write_text('uv run tools/guide/theme.py apply-gfm "$out"\n')
    return root


@pytest.mark.parametrize("fmt", FORMATS)
def test_check_guide_accepts_the_plain_theme(fmt, tmp_path):
    assert theme.check_guide(make_guide(tmp_path, fmt)) == ([], [])


def test_no_theme_and_no_guide_yaml(tmp_path):
    assert theme.check_guide(tmp_path) == ([], [])
    root = make_guide(tmp_path)
    shutil.rmtree(root / "theme")
    assert not theme.exists(root) and theme.check_guide(root) == ([], [])


def test_origin_without_a_theme_file(tmp_path):
    root = make_guide(tmp_path, guide={"theme": {"pack": "ember"}})
    shutil.rmtree(root / "theme")
    assert theme.check_guide(root)[0] == [("guide.yaml:theme", "theme/theme.yaml not found")]


def test_adapter_without_theme_support(tmp_path):
    root = make_guide(tmp_path)
    (root / "tools" / "guide").mkdir(parents=True)
    (root / "tools" / "guide" / "adapter.yaml").write_text("format: antora\nbranding: []\n")
    assert theme.check_guide(root)[0] == [("theme/theme.yaml", "not supported by the antora adapter")]


def test_theme_of_another_backend(tmp_path):
    root = make_guide(tmp_path)
    shutil.copy(THEMES / "plain" / "mkdocs" / "theme.yaml", root / "theme" / "theme.yaml")
    assert theme.check_guide(root)[0] == [("theme/theme.yaml:adapter", "theme is for mkdocs, the guide uses antora")]


def test_branding_colors_conflict_with_a_theme(tmp_path):
    root = make_guide(tmp_path, guide={"branding": {"wordmark": "G", "theme": "neutral", "color": "#112233"}})
    message = "colors and fonts come from theme/theme.yaml; run /guide:evolve --theme to migrate"
    assert theme.check_guide(root)[0] == [("guide.yaml:branding.theme", message), ("guide.yaml:branding.color", message)]


@pytest.mark.parametrize("script", [None, "echo done\n", '# uv run tools/guide/theme.py apply-gfm "$out"\n'])
def test_gfm_needs_the_hook(script, tmp_path):
    root = make_guide(tmp_path, "gfm")
    path = root / "pandoc" / "render.sh"
    path.unlink()
    if script is not None:
        path.write_text(script)
    assert theme.check_guide(root)[0] == [
        ("pandoc/render.sh", "does not apply the project theme; run /guide:evolve --theme")]


@pytest.mark.parametrize("text", ["", "- a\n", "colors: [\n", "a: b: c\n"])
def test_unreadable_theme_file(text, tmp_path):
    root = make_guide(tmp_path)
    (root / "theme" / "theme.yaml").write_text(text)
    out, _ = theme.check_guide(root)
    assert len(out) == 1 and out[0][0] == "theme/theme.yaml"


def test_file_problems_are_reported(tmp_path):
    root = make_guide(tmp_path)
    (root / "theme" / "helper.js").write_text("")
    assert theme.check_guide(root)[0] == [("theme/helper.js", "file type not allowed in a theme")]


def test_contrast_warnings(tmp_path):
    root = make_guide(tmp_path, colors={"text": "#777777", "accent": "#7fb2d9", "header_text": "#333333"})
    out, warnings = theme.check_guide(root)
    assert out == []
    assert warnings == [        # unset values come from the adapter's defaults
        ("theme/theme.yaml:colors.header_text", "contrast 1.4:1 of header_text on header_background is below 4.5:1"),
        ("theme/theme.yaml:colors.accent", "contrast 2.2:1 of accent on page_background is below 4.5:1"),
        ("theme/theme.yaml:colors.text", "contrast 4.4:1 of text on page_background is below 4.5:1"),
        ("theme/theme.yaml:colors.sidebar_background", "contrast 4.0:1 of text on sidebar_background is below 4.5:1")]


@pytest.mark.parametrize("fmt,option", [("antora", "sidebar_background"), ("mkdocs", "code_background"),
                                        ("gfm", "code_background")])
def test_text_must_be_readable_on_the_surface_too(fmt, option, tmp_path):
    root = make_guide(tmp_path, fmt, colors={"text": "#151515", option: "#1b1f27"})
    assert theme.check_guide(root) == ([], [
        (f"theme/theme.yaml:colors.{option}", f"contrast 1.1:1 of text on {option} is below 4.5:1")])


def test_contrast_is_checked_per_scheme(tmp_path):
    # The unset link color of the dark scheme is Material's, which can be read on this page.
    root = make_guide(tmp_path, "mkdocs", alternate={"text": "#222222", "page_background": "#111111"})
    assert contrast_warnings(root) == ["alternate.text", "alternate.code_background"]
    path = root / "theme" / "theme.yaml"
    path.write_text(path.read_text().replace("alternate:\n", "alternate:\n  accent: '#223366'\n"))
    assert contrast_warnings(root) == ["alternate.accent", "alternate.text", "alternate.code_background"]


def contrast_warnings(root: Path) -> list[str]:
    return [loc.removeprefix("theme/theme.yaml:") for loc, _ in theme.check_guide(root)[1]]


def test_unset_colors_of_a_dark_scheme_come_from_the_backends_dark_scheme(tmp_path):
    # Pale text and links read well on Material's dark page, and would not on its light one.
    root = make_guide(tmp_path, "mkdocs", scheme="dark", colors={"text": "#e3e6ee", "accent": "#f08cab"}, alternate={})
    assert contrast_warnings(root) == []
    make = lambda **kw: (root / "theme" / "theme.yaml").write_text(yaml.safe_dump(  # noqa: E731
        {**yaml.safe_load((THEMES / "plain/mkdocs/theme.yaml").read_text()), **kw}))
    make(scheme="dark", colors={"text": "#222222"}, alternate={})
    assert contrast_warnings(root) == ["colors.text", "colors.code_background"]
    # The second scheme is the other one: dark next to a light default ...
    make(scheme="light", colors={"text": "#222222"}, alternate={"text": "#e3e6ee"})
    assert contrast_warnings(root) == []
    make(scheme="light", colors={"text": "#e3e6ee"}, alternate={"text": "#222222"})
    assert contrast_warnings(root) == ["colors.text", "colors.code_background", "alternate.text", "alternate.code_background"]
    # ... and light next to a dark default.
    make(scheme="dark", colors={"text": "#e3e6ee"}, alternate={"text": "#222222"})
    assert contrast_warnings(root) == []


def test_a_backend_without_a_dark_scheme_keeps_its_page(tmp_path):
    # `scheme: dark` does not darken an Antora page the theme leaves as it is.
    root = make_guide(tmp_path, "antora", scheme="dark", colors={"text": "#e3e6ee"})
    assert contrast_warnings(root) == ["colors.text", "colors.sidebar_background"]


def test_mkdocs_palette_and_font_are_replaced(tmp_path):
    root = make_guide(tmp_path, "mkdocs")
    (root / "mkdocs.yml").write_text(
        "site_name: !ENV [NAME, x]\ntheme:\n  name: material\n  palette: {primary: red}\n  font: {text: Lato}\n"
        "markdown_extensions:\n  - x:\n      f: !!python/name:material.extensions.emoji.twemoji\n")
    message = "replaced by the project theme"
    assert theme.check_guide(root) == ([], [("mkdocs.yml:theme.palette", message), ("mkdocs.yml:theme.font", message)])
    (root / "mkdocs.yml").write_text("theme: material\n")
    assert theme.check_guide(root) == ([], [])


# --- glyphs ------------------------------------------------------------------------------


def test_glyph_problems_name_the_character_and_the_font(tmp_path):
    root = make_guide(tmp_path, guide={"branding": {"wordmark": "Zu\u0308rich \u4e2d"}})
    assert theme.glyph_problems(root) == [
        ("guide.yaml:branding.wordmark", 'no glyph for "\u0308" (U+0308) in Space Grotesk'),
        ("guide.yaml:branding.wordmark", 'no glyph for "\u4e2d" (U+4E2D) in Space Grotesk')]
    assert theme.check_guide(root)[0] == theme.glyph_problems(root)


def test_glyphs_use_the_body_font_without_a_heading_font(tmp_path):
    root = make_guide(tmp_path, guide={"branding": {"logo_text": "\u4e2d"}}, fonts={"body": font()}, pdf={})
    assert theme.glyph_problems(root) == [("guide.yaml:branding.logo_text", 'no glyph for "\u4e2d" (U+4E2D) in Karla')]


def test_a_font_file_that_is_no_font(tmp_path):
    root = make_guide(tmp_path)
    (root / "theme" / "fonts" / "SpaceGrotesk-VF.woff2").write_bytes(b"not a font")
    assert theme.check_guide(root)[0] == [("theme/fonts/SpaceGrotesk-VF.woff2", "not a readable font")]


def test_glyph_check_without_fonttools_runs_the_script(tmp_path, monkeypatch):
    root = make_guide(tmp_path, guide={"branding": {"wordmark": "\u4e2d"}})
    expected = theme.glyph_problems(root)
    calls = []
    real = theme.subprocess.run

    def run(cmd, **kwargs):
        calls.append(cmd)
        return real([sys.executable, *cmd[3:]], **kwargs)

    monkeypatch.setattr(theme, "_have_fonttools", lambda files: False)
    monkeypatch.setattr(theme.subprocess, "run", run)
    assert theme.glyph_problems(root) == expected
    assert calls == [["uv", "run", "--quiet", str(Path(theme.__file__).resolve()), "glyphs", "--root", str(root)]]


def test_fonttools_without_brotli_is_not_enough_for_woff2(tmp_path, monkeypatch):
    # A guide's own environment may have plain fontTools, which finds every WOFF2 file broken.
    from fontTools.ttLib import woff2
    root = make_guide(tmp_path)
    assert theme._have_fonttools(["fonts/a.woff2"])
    monkeypatch.setattr(woff2, "haveBrotli", False)
    assert theme._have_fonttools(["fonts/a.ttf", "fonts/b.otf", "fonts/c.woff"])      # these need no uv
    monkeypatch.setattr(theme, "_glyphs_with_uv", lambda guide: [("asked", str(guide))])
    assert theme.glyph_problems(root) == [("asked", str(root))]


def test_glyph_check_that_cannot_run_is_a_problem(tmp_path, monkeypatch):
    root = make_guide(tmp_path)

    def run(*args, **kwargs):
        raise FileNotFoundError("uv")

    monkeypatch.setattr(theme, "_have_fonttools", lambda files: False)
    monkeypatch.setattr(theme.subprocess, "run", run)
    assert theme.glyph_problems(root) == [("theme/theme.yaml", "cannot check the fonts (uv)")]


# --- CLI ----------------------------------------------------------------------------------


def test_cli_validate(tmp_path, capsys):
    root = make_guide(tmp_path)
    assert theme.main(["validate", "--root", str(root)]) == 0
    assert capsys.readouterr().out == "theme: OK\n"
    (root / "theme" / "x.js").write_text("")
    assert theme.main(["validate", "--root", str(root)]) == 1
    assert capsys.readouterr().out == "theme/x.js: file type not allowed in a theme\n"


def test_cli_validate_prints_warnings_and_passes(tmp_path, capsys):
    root = make_guide(tmp_path, colors={"text": "#777777"})
    assert theme.main(["validate", "--root", str(root)]) == 0
    assert "theme/theme.yaml:colors.text: warning: contrast 4.4:1" in capsys.readouterr().out


# --- shared output (research R5, R7, R10) ------------------------------------------------------


def themed(tmp_path, fmt="antora", **changes) -> tuple[Path, theme.Theme]:
    root = make_guide(tmp_path, fmt, **changes)
    return root, theme.load(root)


def test_font_stacks(tmp_path):
    _, both = themed(tmp_path)
    assert theme.font_stack(both, "heading").startswith('"Space Grotesk", ')
    assert theme.font_stack(both, "body").startswith('"Karla", ')
    assert theme.font_stack(both, "code").endswith("monospace")


@pytest.mark.parametrize("fonts,heading,body", [
    ({"heading": font()}, '"Karla"', "system-ui"), ({"body": font()}, '"Karla"', '"Karla"'), ({}, "system-ui", "system-ui"),
])
def test_font_stack_fallbacks(fonts, heading, body, tmp_path):
    _, t = themed(tmp_path, fonts=fonts, pdf={})
    assert theme.font_stack(t, "heading").startswith(heading) and theme.font_stack(t, "body").startswith(body)
    assert theme.font_stack(t, "code").startswith("ui-monospace")
    assert not any("Red Hat" in theme.font_stack(t, role) for role in theme.ROLES)


def test_font_faces_once_with_the_format_of_the_file(tmp_path):
    root = make_guide(tmp_path)
    fonts = root / "theme" / "fonts"
    kinds = {"a.woff2": "woff2", "b.woff": "woff", "c.ttf": "truetype", "d.OTF": "opentype"}
    for name in kinds:
        (fonts / name).write_bytes(b"x")
    files = [{"file": f"fonts/{name}", "weight": 400} for name in kinds]
    raw = data(fonts={"body": font(files=files), "code": font(files=files)}, pdf={})
    parsed, _ = theme.parse(raw, adapter("antora"), root / "theme")
    css = theme.font_face_css(parsed)
    assert css.count("@font-face") == 4
    for name, kind in kinds.items():
        assert f'url("fonts/{name}") format("{kind}"); font-weight: 400; font-style: normal' in css
    assert 'url("theme/fonts/a.woff2")' in theme.font_face_css(parsed, "theme/")


def test_copied_files(tmp_path):
    root = make_guide(tmp_path)
    (root / "theme" / "data.json").write_text("{}")
    theme.copy_files(root, tmp_path / "out")
    out = sorted(p.relative_to(tmp_path / "out").as_posix() for p in (tmp_path / "out").rglob("*") if p.is_file())
    assert out == ["extra.css", "fonts/Karla-OFL.txt", "fonts/Karla-VF.woff2", "fonts/SpaceGrotesk-OFL.txt",
                   "fonts/SpaceGrotesk-VF.woff2", "img/dots.svg"]
    assert out == theme.published_files(root / "theme")


def test_pdf_info(tmp_path):
    root, t = themed(tmp_path)
    path = theme.write_pdf_info(root, t)
    assert path == (root / "build" / "theme" / "theme.json").resolve()
    info = json.loads(path.read_text())
    assert info["band"] == {"background": "#1f2a44", "text": "#f4f6fb", "rule": {"color": "#d9a441", "width": 4}}
    assert info["accent"] == "#b4325a"
    file = str((root / "theme" / "fonts" / "Karla-VF.woff2").resolve())
    assert info["fonts"]["body"] == {"family": "Karla",
                                     "faces": [{"file": file, "weight": [200, 800], "style": "normal"}]}
    first = path.read_bytes()
    assert theme.write_pdf_info(root, t).read_bytes() == first


def test_pdf_band_defaults_to_the_header_background(tmp_path):
    root, t = themed(tmp_path, pdf={})
    assert theme.pdf_info(root, t) == {"band": {"background": "#1f2a44", "text": None, "rule": None}, "accent": None,
                                       "fonts": {"heading": None, "body": None, "code": None}}


def test_pdf_info_written_at_the_same_time_stays_complete(tmp_path):
    root, t = themed(tmp_path)
    expected = theme.write_pdf_info(root, t).read_text()
    with ThreadPoolExecutor(4) as pool:
        paths = list(pool.map(lambda _: json.loads(theme.write_pdf_info(root, t).read_text()), range(40)))
    assert all(p == json.loads(expected) for p in paths)
    assert [p.name for p in (root / "build" / "theme").iterdir()] == ["theme.json"]


# --- gfm (T013) --------------------------------------------------------------------------------

PAGE = '<head>\n  <link rel="stylesheet" href="%s_assets/page.css" />\n</head><p>x</p>\n'


def rendered(root: Path) -> Path:
    """What pandoc/render.sh leaves in its output directory."""
    out = root / "build" / "site"
    (out / "_assets").mkdir(parents=True)
    (out / "user").mkdir()
    (out / "_assets" / "page.css").write_text("body { color: red; }\n")
    (out / "index.html").write_text(PAGE % "")
    (out / "user" / "a.html").write_text(PAGE % "../")
    return out


def test_apply_gfm(tmp_path):
    root = make_guide(tmp_path, "gfm")
    out = rendered(root)
    assert theme.main(["apply-gfm", str(out), "--root", str(root)]) == 0
    css = (out / "_assets" / "page.css").read_text()
    assert css.startswith("body { color: red; }\n" + theme.GFM_MARK) and css.count(theme.GFM_MARK) == 1
    assert 'url("theme/fonts/Karla-VF.woff2")' in css
    assert "@media screen { a { color: #b4325a; } }" in css and "@media screen { pre { background: #eef0f6; } }" in css
    assert (out / "_assets" / "theme" / "fonts" / "Karla-VF.woff2").is_file()
    assert (root / "build" / "theme" / "theme.json").is_file()
    assert '<link rel="stylesheet" href="_assets/theme/extra.css" />' in (out / "index.html").read_text()
    assert '<link rel="stylesheet" href="../_assets/theme/extra.css" />' in (out / "user" / "a.html").read_text()
    before = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
    assert theme.main(["apply-gfm", str(out), "--root", str(root)]) == 0
    assert {p: p.read_bytes() for p in out.rglob("*") if p.is_file()} == before


def test_gfm_uses_each_font_role_where_it_belongs(tmp_path):
    root = make_guide(tmp_path, "gfm")
    path = root / "theme" / "theme.yaml"
    raw = yaml.safe_load(path.read_text())
    for role in theme.ROLES:
        raw["fonts"][role]["family"] = f"The {role}"
    path.write_text(yaml.safe_dump(raw))
    css = theme.gfm_css(theme.load(root))
    assert 'body { font-family: "The body",' in css and 'pre, code { font-family: "The code",' in css
    assert 'h1, h2, h3, h4, h5, h6 { font-family: "The heading",' in css


def test_apply_gfm_with_colors_only(tmp_path):
    root = make_guide(tmp_path, "gfm", colors={"accent": "#b4325a"}, fonts={}, stylesheets=[], pdf={})
    for path in (root / "theme").iterdir():
        if path.name != "theme.yaml":
            shutil.rmtree(path) if path.is_dir() else path.unlink()
    out = rendered(root)
    assert theme.main(["apply-gfm", str(out), "--root", str(root)]) == 0
    assert "#b4325a" in (out / "_assets" / "page.css").read_text()


def test_apply_gfm_with_an_empty_theme_changes_nothing(tmp_path):
    root = make_guide(tmp_path, "gfm", colors={}, fonts={}, stylesheets=[], pdf={})
    out = rendered(root)
    before = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
    assert theme.main(["apply-gfm", str(out), "--root", str(root)]) == 0
    assert {p: p.read_bytes() for p in out.rglob("*") if p.is_file()} == before


def test_apply_gfm_refuses_an_invalid_theme(tmp_path, capsys):
    root = make_guide(tmp_path, "gfm", colors={"header_background": "#112233"})
    out = rendered(root)
    assert theme.main(["apply-gfm", str(out), "--root", str(root)]) == 1
    assert "not a theme option of the gfm adapter" in capsys.readouterr().err
    assert (out / "_assets" / "page.css").read_text() == "body { color: red; }\n"


# --- mapping a design intent (T018, contracts/adapter-theme.md) ----------------------------------

PACKS = THEMES / "packs"


def intent_of(name: str, **changes) -> dict:
    raw = yaml.safe_load((PACKS / name / "intent.yaml").read_text())
    raw.update(changes)
    out, problems = theme.parse_intent(raw, PACKS / name)
    assert problems == []
    return out


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("name", ["antora-only", "mkdocs-only", "both", "low-contrast"])
def test_map_fixture_intents(name, fmt):
    mapped, gaps = theme.map_intent(intent_of(name), adapter(fmt))
    again, _ = theme.map_intent(intent_of(name), adapter(fmt))
    assert theme.dump(mapped) == theme.dump(again)
    parsed, problems = theme.parse(yaml.safe_load(theme.dump(mapped)), adapter(fmt), PACKS / name)
    assert problems == [] and parsed == mapped
    if name == "low-contrast":
        assert gaps == [theme.Gap("accent", "contrast 2.2:1 on page_background", "#7fb2d9")]
        assert set(mapped.colors) == OPTIONS[fmt] - {"accent", "accent_hover"} and "accent" not in mapped.pdf
    else:
        assert gaps == [] and set(mapped.colors) == OPTIONS[fmt] and set(mapped.pdf) == set(theme.PDF_KEYS)


def test_mapped_values():
    mapped, _ = theme.map_intent(intent_of("both"), adapter("antora"))
    assert mapped.colors["accent"] == "#a83a26" and mapped.colors["accent_hover"] == theme.shade("#a83a26", 0.75)
    assert mapped.colors["sidebar_background"] == "#f6f1ee" and mapped.colors["header_rule"] == "none"
    assert mapped.alternate == {}                                           # no scheme switch in Antora
    assert mapped.pdf["band_background"] == "#2b1d1a" and mapped.pdf["heading_font"] == "heading"
    mapped, _ = theme.map_intent(intent_of("both"), adapter("mkdocs"))
    assert mapped.alternate["accent_hover"] == theme.shade("#ff9e8a", 1.25)     # a dark scheme gets lighter
    assert mapped.alternate["code_background"] == "#2c211e"


def test_an_unreadable_band_text_is_left_out():
    raw = yaml.safe_load((PACKS / "both" / "intent.yaml").read_text())["colors"]
    mapped, gaps = theme.map_intent(intent_of("both", colors={**raw, "header_text": "#5a4038"}), adapter("gfm"))
    assert gaps == [] and "band_text" not in mapped.pdf and mapped.pdf["band_background"] == "#2b1d1a"


def test_default_scheme_is_used_without_a_scheme_switch():
    raw = yaml.safe_load((PACKS / "both" / "intent.yaml").read_text())
    dark = intent_of("both", scheme="dark", colors=raw["alternate"], alternate=raw["colors"])
    mapped, gaps = theme.map_intent(dark, adapter("gfm"))
    assert gaps == [] and mapped.scheme == "dark" and mapped.colors["page_background"] == "#201816"
    assert "accent" not in mapped.pdf                                       # too pale for a white page


def test_an_option_without_a_source_is_a_gap():
    options = adapter("gfm")
    options.colors["accent"].source = None
    mapped, gaps = theme.map_intent(intent_of("both"), options)
    assert gaps == [theme.Gap("accent", "no source")] and "accent" not in mapped.colors


def test_gaps_of_the_second_scheme():
    raw = yaml.safe_load((PACKS / "both" / "intent.yaml").read_text())
    raw["alternate"]["text"] = "#443322"
    _, gaps = theme.map_intent(intent_of("both", alternate=raw["alternate"]), adapter("mkdocs"))
    assert [(gap.option, gap.value) for gap in gaps] == [("alternate.text", "#443322"),
                                                         ("alternate.code_background", "#2c211e")]


@pytest.mark.parametrize("fmt,option", [("antora", "sidebar_background"), ("mkdocs", "code_background"),
                                        ("gfm", "code_background")])
def test_a_dark_surface_on_a_light_page_is_a_gap(fmt, option):
    raw = yaml.safe_load((PACKS / "both" / "intent.yaml").read_text())["colors"]
    mapped, gaps = theme.map_intent(intent_of("both", colors={**raw, "surface": "#1b1f27"}), adapter(fmt))
    assert gaps == [theme.Gap(option, "contrast 1.0:1 with text", "#1b1f27")]
    assert set(mapped.colors) == OPTIONS[fmt] - {option}


@pytest.mark.parametrize("surface,reason", [
    ("#f6f1ee", "contrast 1.6:1 with text"),
    ("#333333", "text is open"),            # pale text reads well on it, but no text does there and on a white page
])
def test_the_surface_is_open_together_with_the_text(surface, reason):
    # Left open, both take the backend's colors, which go together.
    raw = yaml.safe_load((PACKS / "both" / "intent.yaml").read_text())["colors"]
    changed = {**raw, "text": "#c0c0c0", "surface": surface}
    mapped, gaps = theme.map_intent(intent_of("both", colors=changed), adapter("gfm"))
    assert [gap.option for gap in gaps] == ["text", "code_background"]
    assert gaps[1] == theme.Gap("code_background", reason, surface)
    assert not {"text", "code_background"} & set(mapped.colors)


@pytest.mark.parametrize("change,problem", [
    (lambda d: d["colors"].pop("surface"), ("intent.yaml:colors.surface", "required")),
    (lambda d: d["alternate"].pop("text"), ("intent.yaml:alternate.text", "required")),
    (lambda d: d["fonts"].pop("code"), ("intent.yaml:fonts.code", "required")),
    (lambda d: d["colors"].update(link="#112233"), ("intent.yaml:colors.link", "unknown key")),
    (lambda d: d.update(description=" "), ("intent.yaml:description", "must be text")),
    (lambda d: d.pop("scheme"), ("intent.yaml:scheme", "must be light or dark (got null)")),
    (lambda d: d["colors"].update(accent="red"), ("intent.yaml:colors.accent", "must be a #rrggbb color (got red)")),
    (lambda d: d["colors"].update(rule=None), ("intent.yaml:colors.rule", "required")),
])
def test_intent_problems(change, problem):
    raw = yaml.safe_load((PACKS / "both" / "intent.yaml").read_text())
    change(raw)
    assert theme.parse_intent(raw, PACKS / "both") == (None, [problem])


# --- documentation (T033) ----------------------------------------------------------------------------


def test_documented_theme_is_valid_and_complete(base):
    docs = (REPO / "guide" / "docs" / "themes.md").read_text()
    example = yaml.safe_load(docs.split("```yaml\n")[1].split("```")[0])
    assert problems(example, base) == [] and set(example["colors"]) == OPTIONS["antora"]
    table = docs.split("## Color options per format")[1].split("Validation rejects")[0]
    for name in OPTIONS["antora"] | OPTIONS["mkdocs"] | OPTIONS["gfm"]:
        row = next(line for line in table.splitlines() if line.startswith(f"| `{name}` |"))
        cells = [cell.strip() for cell in row.split("|")[2:5]]
        assert cells == ["yes" if name in OPTIONS[fmt] else "no" for fmt in FORMATS], name
    assert all(f"`{key}`" in docs for key in theme.PDF_KEYS) and all(f"`{ext}`" in docs for ext in theme.ALLOWED)
