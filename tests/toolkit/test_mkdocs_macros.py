import shutil
from pathlib import Path

import pytest
import yaml

import guidecfg
import mkdocs_macros
import theme as project_theme


class FakeEnv:
    """The parts of the mkdocs-macros environment that define_env uses."""

    def __init__(self, project_dir: Path):
        self.project_dir = str(project_dir)
        self.macros: dict = {}
        self.variables: dict = {}

    def macro(self, fn):
        self.macros[fn.__name__] = fn
        return fn


@pytest.fixture
def env(render_fixture_guide):
    e = FakeEnv(render_fixture_guide)
    mkdocs_macros.define_env(e)
    return e


def test_attr_returns_baseline_values(env, fixture_repo):
    assert env.macros["attr"]("mini-commit-short") == fixture_repo[1][:7]
    assert env.macros["attr"]("mini-version") == "1.2.3"
    assert env.variables["baseline_values"]["baseline-date"] == "2026-01-06"


def test_attr_unknown_name_fails_the_build(env):
    with pytest.raises(KeyError, match="mini-nope"):
        env.macros["attr"]("mini-nope")


def test_baseline_note(env, fixture_repo):
    note = env.macros["baseline_note"]()
    assert note.startswith('!!! note "Baseline"')
    assert f"mini {fixture_repo[1][:7]}" in note and "2026-01-06" in note


def test_experimental_tiers(env):
    review = env.macros["experimental"]("in-review", "Status history", 4)
    assert review.startswith('!!! experimental "Experimental: in review"')
    assert "Status history is not part of the baseline" in review
    assert "change request #4" in review
    merged = env.macros["experimental"]("on-main", "Admin UI", "5")
    assert merged.startswith('!!! experimental "Experimental: on main"')
    assert "merged on the default branch" in merged


def test_experimental_unknown_tier(env):
    with pytest.raises(ValueError, match="released"):
        env.macros["experimental"]("released", "X", 4)


def test_label_links_github_change_requests(tmp_guide):
    (tmp_guide / "baseline.yaml").write_text(yaml.safe_dump({
        "captured": "2026-09-30",
        "sources": [{"id": "saw", "repo": "validatedpatterns-sandbox/secure-agent-workspace",
                     "commit": "c84103d7eeb502a01930163d422051d5beb63432"}],
        "change_requests": [{"source": "saw", "number": 56, "head": "e9f78b05a4a1bf7ad2c294b03374d439b1413226",
                             "state": "open", "tier": "in-review", "anchor": "openshell-upgrade"}],
    }))
    baseline = guidecfg.load_baseline(tmp_guide)
    linked = mkdocs_macros.label("in-review", "Upgrade", 56, baseline, baseline.captured)
    assert "[change request #56](https://github.com/validatedpatterns-sandbox/secure-agent-workspace/pull/56)" in linked
    plain = mkdocs_macros.label("in-review", "Other", 99, baseline, baseline.captured)
    assert "change request #99" in plain and "](" not in plain


def test_label_does_not_link_local_repositories(render_fixture_guide):
    baseline = guidecfg.load_baseline(render_fixture_guide)
    text = mkdocs_macros.label("in-review", "Status history", 4, baseline, baseline.captured)
    assert "change request #4" in text and "](" not in text  # file:// repositories get no link


def test_branding_block_stops_the_mkdocs_build(render_fixture_guide):
    # FR-009, FR-010: MkDocs builds never call playbook.py; define_env stops them.
    root = render_fixture_guide
    tools = root / "tools" / "guide"
    tools.mkdir(parents=True)
    adapters = Path(__file__).resolve().parents[2] / "guide" / "adapters"
    (tools / "adapter.yaml").write_text((adapters / "mkdocs" / "adapter.yaml").read_text())
    data = yaml.safe_load((root / "guide.yaml").read_text())
    data.update(format="mkdocs", branding={"logo_text": "Kits"})
    (root / "guide.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    with pytest.raises(ValueError, match="guide.yaml:branding.logo_text: not supported by the mkdocs adapter"):
        mkdocs_macros.define_env(FakeEnv(root))


# --- project themes (specs/010-theme-packs) --------------------------------------------------

THEMES = Path(__file__).resolve().parents[1] / "fixtures" / "themes" / "plain"


def themed_env(root: Path, theme_config: dict | None = None, **changes) -> FakeEnv:
    """define_env on a MkDocs guide with the plain theme (top-level keys replaced by changes)."""
    guide = yaml.safe_load((root / "guide.yaml").read_text())
    guide["format"] = "mkdocs"
    (root / "guide.yaml").write_text(yaml.safe_dump(guide))
    if not (root / "theme").exists():
        shutil.copytree(THEMES / "shared", root / "theme")
    raw = yaml.safe_load((THEMES / "mkdocs" / "theme.yaml").read_text())
    raw.update(changes)
    (root / "theme" / "theme.yaml").write_text(yaml.safe_dump(raw, sort_keys=False))
    env = FakeEnv(root)
    env.conf = {"theme": theme_config or {}, "extra_css": ["assets/own.css"], "site_dir": str(root / "build" / "site")}
    mkdocs_macros.define_env(env)
    return env


def stylesheet(env: FakeEnv) -> str:
    mkdocs_macros.on_post_build(env)
    return (Path(env.conf["site_dir"]) / "assets" / "theme" / "guide-theme.css").read_text()


def test_theme_with_two_schemes(render_fixture_guide):
    env = themed_env(render_fixture_guide)
    light, dark = env.conf["theme"]["palette"]
    assert (light["scheme"], light["primary"], light["accent"]) == ("default", "custom", "custom")
    assert light["toggle"]["icon"] == "material/weather-night" and dark["toggle"]["icon"] == "material/weather-sunny"
    assert dark["scheme"] == "slate" and env.conf["theme"]["font"] is False
    assert env.conf["extra_css"] == ["assets/theme/guide-theme.css", "assets/theme/extra.css", "assets/own.css"]
    css = stylesheet(env)
    assert '[data-md-color-scheme="default"] { --md-primary-fg-color: #1f2a44;' in css
    assert '[data-md-color-scheme="slate"] { --md-primary-fg-color: #101627;' in css
    assert '--md-text-font-family: "Karla"' in css and "inset 0 -4px 0 #d9a441" in css
    site = Path(env.conf["site_dir"]) / "assets" / "theme"
    assert (site / "fonts" / "Karla-OFL.txt").is_file() and not (site / "theme.yaml").exists()
    assert (render_fixture_guide / "build" / "theme" / "theme.json").is_file()


def test_theme_with_a_dark_default_scheme(render_fixture_guide):
    env = themed_env(render_fixture_guide, scheme="dark", colors={"accent": "#f08cab", "page_background": "#111111"},
                     alternate={})
    assert env.conf["theme"]["palette"] == [{"scheme": "slate", "primary": "custom", "accent": "custom"}]
    css = stylesheet(env)
    assert '"default"' not in css
    assert "a:hover, [data-md-color-scheme=\"slate\"] .md-typeset a:focus { color: #ffafd6; }" in css   # shade 1.25


@pytest.mark.parametrize("scheme,name,link", [("light", "default", "#4051b5"), ("dark", "slate", "#5488e8")])
def test_links_keep_materials_color_without_an_accent(render_fixture_guide, scheme, name, link):
    # Material derives the link color from the header color, which may be the color of the page.
    env = themed_env(render_fixture_guide, scheme=scheme, colors={"header_background": "#ffffff"}, alternate={})
    (rule,) = [line for line in stylesheet(env).splitlines() if line.startswith(f'[data-md-color-scheme="{name}"] {{')]
    assert f"--md-typeset-a-color: {link};" in rule and "accent-fg-color" not in rule


def test_the_contrast_check_uses_the_link_colors_of_the_pages():
    accent = project_theme.load_adapter_theme(
        Path(__file__).resolve().parents[2] / "guide/adapters/mkdocs/adapter.yaml").colors["accent"]
    assert {"light": accent.default, "dark": accent.default_dark} == mkdocs_macros.LINKS


def test_theme_without_fonts_keeps_the_font_setting(render_fixture_guide):
    env = themed_env(render_fixture_guide, {"font": {"text": "Lato"}}, fonts={}, pdf={}, alternate={})
    assert env.conf["theme"]["font"] == {"text": "Lato"} and len(env.conf["theme"]["palette"]) == 1
    css = stylesheet(env)
    assert "font-family" not in css and "@media print" not in css


def test_theme_of_colors_only_has_no_files_to_copy(render_fixture_guide):
    (render_fixture_guide / "theme").mkdir()
    env = themed_env(render_fixture_guide, colors={"accent": "#b4325a"}, alternate={}, fonts={}, stylesheets=[], pdf={})
    assert "#b4325a" in stylesheet(env)


def test_theme_with_fonts_only_keeps_the_palette_and_the_print_font(render_fixture_guide):
    env = themed_env(render_fixture_guide, {"palette": {"primary": "red"}, "font": {"text": "Lato"}}, colors={},
                     alternate={}, stylesheets=[])
    assert env.conf["theme"] == {"palette": {"primary": "red"}, "font": False}
    assert '@media print { :root { --md-text-font: "Lato"; --md-code-font: "Roboto Mono"; } }' in stylesheet(env)


def test_theme_that_sets_nothing_changes_nothing(render_fixture_guide):
    env = themed_env(render_fixture_guide, colors={}, alternate={}, fonts={}, stylesheets=[], pdf={}, scheme="dark")
    assert env.conf["theme"] == {} and env.conf["extra_css"] == ["assets/own.css"]
    mkdocs_macros.on_post_build(env)
    assert not (Path(env.conf["site_dir"]) / "assets").exists()


def test_replaced_mkdocs_settings_are_a_warning_on_stderr(render_fixture_guide, capsys):
    (render_fixture_guide / "mkdocs.yml").write_text("theme: {name: material, palette: {primary: red}}\n")
    themed_env(render_fixture_guide)
    assert capsys.readouterr().err == "mkdocs.yml:theme.palette: warning: replaced by the project theme\n"


def test_invalid_theme_stops_the_build(render_fixture_guide):
    with pytest.raises(ValueError, match="theme/theme.yaml:colors.accent: must be a #rrggbb color"):
        themed_env(render_fixture_guide, colors={"accent": "red"})


def test_no_theme_needs_no_configuration(env):
    mkdocs_macros.on_post_build(env)        # the stub has no conf: nothing touches it
    assert not (Path(env.project_dir) / "build").exists()
