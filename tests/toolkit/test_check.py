import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import check
import guidecfg

TOOLKIT = Path(__file__).resolve().parents[2] / "guide" / "toolkit"
EM = chr(0x2014)
EN = chr(0x2013)

ANTORA_ADAPTER = """format: antora
content_root: content
internal_root: internal
page_glob: "modules/*/pages/**/*.adoc"
comment: line
branding: [logo_text, wordmark, logo, logo_alt, footer, favicon, color, theme]
"""

MKDOCS_ADAPTER = """format: mkdocs
content_root: docs
internal_root: docs/internal
page_glob: "**/*.md"
comment: html
"""

PAGES = "content/modules/ROOT/pages"
INTERNAL = "internal/modules/internal/pages"

GOOD_ADOC = """= Install minisvc

// Sources:
// mini:Makefile:3-4
// mini:config/defaults.yaml:2-4

Administrators install minisvc once on each host.
Use a container tool, e.g. Podman, if the host has no package.
The guide describes version {mini-version} from the baseline.
It listens on 127.0.0.1 and reads config/defaults.yaml at start.

[source,bash]
----
make install. Then make status. Both run here.
----

|===
|Key |Value. Second.
|===
"""


def write(root: Path, rel: str, text: str) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


def adoc(body: str, refs: str = "// mini:Makefile:3-4") -> str:
    return f"= Page\n\n// Sources:\n{refs}\n\n{body}\n"


@pytest.fixture
def antora(render_fixture_guide):
    root = render_fixture_guide
    write(root, "tools/guide/adapter.yaml", ANTORA_ADAPTER)
    return root


@pytest.fixture
def mkdocs(render_fixture_guide):
    root = render_fixture_guide
    write(root, "tools/guide/adapter.yaml", MKDOCS_ADAPTER)
    path = root / "guide.yaml"
    data = yaml.safe_load(path.read_text())
    data["format"] = "mkdocs"
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    return root


def run(root: Path, strict: bool = False):
    return check.check_pages(root, guidecfg.load_guide(root), guidecfg.load_baseline(root), strict)


def rules(violations) -> list[str]:
    return sorted(v.rule for v in violations)


def test_clean_page_passes(antora):
    write(antora, f"{PAGES}/install.adoc", GOOD_ADOC)
    assert run(antora) == []


def test_dashes_in_pages_and_partials(antora):
    write(antora, f"{PAGES}/a.adoc", adoc(f"The service starts {EM} quickly."))
    write(antora, "content/modules/ROOT/partials/note.adoc", f"Range 1{EN}3 applies.\n")
    found = [v for v in run(antora) if v.rule == "dash"]
    assert sorted(v.path for v in found) == ["content/modules/ROOT/pages/a.adoc",
                                             "content/modules/ROOT/partials/note.adoc"]
    assert found[0].line > 0


def test_one_sentence_per_line(antora):
    body = "\n".join([
        "First sentence here. Second sentence here.",
        "Use a tool, e.g. Podman, for this.",
        "Pick one container tool, i.e. Podman.",
        "Version 1.2.3 reads config.yaml at start.",
        "// A comment. With two sentences.",
        ".Block title. With a period",
        ":attr: Value. Value.",
        "* A list item. And another sentence.",
    ])
    write(antora, f"{PAGES}/s.adoc", adoc(body))
    found = [v for v in run(antora) if v.rule == "sentence-per-line"]
    assert [v.line for v in found] == [6, 13]


def test_markdown_pages_skip_sentence_rule(mkdocs):
    write(mkdocs, "docs/index.md", "# P\n\n<!-- Sources:\nmini:Makefile\n-->\n\nOne. Two.\n")
    assert run(mkdocs) == []


def test_typed_values(antora, fixture_repo):
    first = fixture_repo[1]
    body = "\n".join([
        f"Check out {first} first.",
        f"Short form {first[:7]} also counts.",
        "This is version 1.2.3 of the service.",
        "Prefixed v1.2.3 counts too.",
        "But 1.2.30 and 11.2.3 do not.",
    ])
    write(antora, f"{PAGES}/t.adoc", adoc(body))
    found = [v for v in run(antora) if v.rule == "typed-value"]
    assert [v.line for v in found] == [6, 7, 8, 9]


def test_generated_region_values_are_not_typed(mkdocs, fixture_repo):
    """gfm generated regions hold values written by attrs.py; text outside them still counts."""
    short = fixture_repo[1][:7]
    write(mkdocs, "docs/index.md", "# P\n\n<!-- Sources:\nmini:Makefile\n-->\n\n"
          f"Commit <!-- guide:attr mini-commit-short -->{short}<!-- /guide:attr --> is pinned.\n"
          f"But a typed {short} still fails.\n")
    found = [v for v in run(mkdocs) if v.rule == "typed-value"]
    assert [v.line for v in found] == [8]


def test_typed_value_in_source_block_is_ignored(antora):
    write(antora, f"{PAGES}/t.adoc", adoc("Body text.", "// mini:docs/1.2.3/notes.md"))
    assert "typed-value" not in rules(run(antora))


def test_missing_source_block(antora):
    write(antora, f"{PAGES}/m.adoc", "= Page\n\nBody without sources.\n")
    found = run(antora)
    assert rules(found) == ["source-block"]
    assert "missing" in found[0].message


def test_no_sources_marker_passes(antora):
    write(antora, f"{PAGES}/nav.adoc", "= Navigation\n:guide-no-sources:\n\n* xref:a.adoc[A]\n")
    assert run(antora) == []


NAV = "content/modules/ROOT/nav.adoc"

# The cc-rosa guide's first navigation: no blank line before the later list titles, so
# Asciidoctor read ".User guide" as text of the item above, and each title repeats the
# link to its own section page.
GLUED_NAV = """.Overview
* xref:index.adoc[Start here]
* xref:overview/how-it-works.adoc[How it works]
.User guide
* xref:user/index.adoc[User guide]
** xref:user/install.adoc[Install]
.Reference
* xref:reference/index.adoc[Reference]
"""


def nav_run(root: Path):
    warnings: list[str] = []
    found = check.check_pages(root, guidecfg.load_guide(root), guidecfg.load_baseline(root), warnings=warnings)
    return found, warnings


def test_nav_title_without_blank_line_and_repeated_title(antora):
    write(antora, NAV, GLUED_NAV)
    found, warnings = nav_run(antora)
    assert [(v.path, v.line, v.rule) for v in found] == [(NAV, 4, "nav-format"), (NAV, 7, "nav-format")]
    assert "blank line" in found[0].message
    assert [w.split(": [")[0] for w in warnings] == [f"{NAV}:4", f"{NAV}:7"]
    assert "'User guide' repeats" in warnings[0]


def test_nav_repeated_title_after_blank_line_only_warns(antora):
    write(antora, NAV, ".Overview\n* xref:index.adoc[Start here]\n\n.Admin guide\n* xref:admin/index.adoc[Admin guide]\n")
    found, warnings = nav_run(antora)
    assert found == []
    assert len(warnings) == 1 and "[nav-format] warning" in warnings[0]


def test_nav_title_after_blank_line_passes(antora):
    write(antora, NAV, ".Overview\n* xref:index.adoc[Start here]\n\n.Admin guide\n* xref:admin/install.adoc[Install]\n")
    assert nav_run(antora) == ([], [])


def test_nav_single_list_with_text_parent_passes(antora):
    write(antora, NAV, "* Overview\n** xref:index.adoc[Start here]\n* xref:user/index.adoc[User guide]\n"
                       "** xref:user/install.adoc[Install]\n")
    assert run(antora) == []


def test_nav_internal_part_is_checked(antora):
    write(antora, "internal/modules/internal/nav.adoc", ".Internal\n* xref:a.adoc[A]\n.Notes\n* xref:b.adoc[B]\n")
    assert [(v.path, v.line, v.rule) for v in run(antora)] == [
        ("internal/modules/internal/nav.adoc", 3, "nav-format")]


def test_stub_only_fails_under_strict(antora):
    write(antora, f"{PAGES}/stub.adoc", "= Stub\n// STUB\n\n// Sources:\n// mini:Makefile\n\nLater.\n")
    assert run(antora) == []
    assert rules(run(antora, strict=True)) == ["stub"]


def test_markdown_stub(mkdocs):
    write(mkdocs, "docs/s.md", "# S\n\n<!-- Sources:\nmini:Makefile\n-->\n\n<!-- STUB -->\n")
    assert run(mkdocs) == []
    assert rules(run(mkdocs, strict=True)) == ["stub"]


def test_rule_file(antora):
    write(antora, f"{PAGES}/admin/install.adoc", adoc("\n".join([
        "Run make status.",
        "Then run make install.",
        "Never use sudo here.",
    ])))
    write(antora, "guide-rules.yaml", yaml.safe_dump({"rules": [
        {"glob": f"{PAGES}/admin/*.adoc",
         "require": ["make install", {"pattern": "^Check:", "message": "admin pages need checks"}],
         "forbid": ["\\bsudo\\b"],
         "require_order": ["make install", "make status"]},
        {"glob": f"{PAGES}/missing/*.adoc", "require": ["x"]},
    ]}))
    found = run(antora)
    by_rule = {}
    for v in found:
        by_rule.setdefault(v.rule, []).append(v)
    assert len(by_rule["rule-require"]) == 2  # missing ^Check: and an empty glob
    assert any("admin pages need checks" in v.message for v in by_rule["rule-require"])
    assert [v.line for v in by_rule["rule-forbid"]] == [8]
    assert len(by_rule["rule-order"]) == 1


def test_input_reference_on_shareable_page_fails(antora):
    write(antora, f"{PAGES}/a.adoc", adoc("Body.", "// mini:Makefile\n// input:walkthrough"))
    assert rules(run(antora)) == ["input-on-shareable"]


def test_input_reference_on_internal_page(antora):
    write(antora, f"{INTERNAL}/notes.adoc", adoc("Body.", "// input:walkthrough"))
    assert run(antora) == []
    write(antora, f"{INTERNAL}/notes.adoc", adoc("Body.", "// input:nope"))
    found = run(antora)
    assert rules(found) == ["unknown-input"]
    assert "nope" in found[0].message


def test_confidential_terms_and_patterns_on_shareable(antora):
    body = "Our first customer is acme corp.\nTracked in MINI-42 for now."
    write(antora, f"{PAGES}/c.adoc", adoc(body))
    write(antora, f"{INTERNAL}/c.adoc", adoc(body))
    found = run(antora)
    assert rules(found) == ["confidential", "confidential"]
    assert all(v.path.startswith("content/") for v in found)


def test_internal_xref_on_shareable(antora):
    write(antora, f"{INTERNAL}/notes.adoc", adoc("Notes."))
    write(antora, f"{PAGES}/a.adoc", adoc("See xref:internal:notes.adoc[the notes] for more."))
    write(antora, f"{PAGES}/b.adoc", adoc("See xref:a.adoc[page A] for more."))
    found = run(antora)
    assert rules(found) == ["internal-link"]
    assert found[0].path.endswith("a.adoc")


def test_markdown_internal_link_on_shareable(mkdocs):
    write(mkdocs, "docs/internal/notes.md", "# N\n\n<!-- Sources:\nmini:Makefile\n-->\n\nNotes.\n")
    write(mkdocs, "docs/user/start.md", "# S\n\n<!-- Sources:\nmini:Makefile\n-->\n\nStart.\n")
    write(mkdocs, "docs/index.md",
          "# I\n\n<!-- Sources:\nmini:Makefile\n-->\n\nSee [notes](internal/notes.md) and [start](user/start.md).\n")
    found = run(mkdocs)
    assert rules(found) == ["internal-link"]
    assert found[0].path == "docs/index.md"


def test_image_alt_text_with_unquoted_comma(antora):
    body = "\n".join([
        'image::arch.svg[Overview, with commas]',
        'image::arch.svg["Overview, with commas"]',
        'image::arch.svg[Overview,role=expand]',
        'image::arch.svg[Overview,300,200]',
        'An inline image:icon.png[Icon, small] here.',
    ])
    write(antora, f"{PAGES}/i.adoc", adoc(body))
    found = [v for v in run(antora) if v.rule == "image-alt"]
    assert [v.line for v in found] == [6, 10]


def test_diagram_without_role_expand(antora):
    write(antora, "diagrams/01-architecture.excalidraw", "{}")
    body = "\n".join([
        'image::01-architecture.svg["Architecture"]',
        'image::01-architecture.svg["Architecture",role=expand]',
        'image::photo.png["A photo"]',
    ])
    write(antora, f"{PAGES}/d.adoc", adoc(body))
    found = [v for v in run(antora) if v.rule == "diagram-expand"]
    assert [v.line for v in found] == [6]


def test_source_resolution_when_cache_exists(antora, fixture_repo):
    cache = antora / ".guide" / "cache"
    cache.mkdir(parents=True)
    subprocess.run(["git", "clone", "--quiet", str(fixture_repo[0]), str(cache / "mini")], check=True)
    write(antora, f"{PAGES}/a.adoc", adoc("Body.", "// mini:config/defaults.yaml:6-40"))
    found = run(antora)
    assert rules(found) == ["source-ref"]
    assert found[0].line == 4


def cli(root: Path, *args: str, env: dict | None = None):
    return subprocess.run([sys.executable, str(TOOLKIT / "check.py"), "--root", str(root), *args],
                          capture_output=True, text=True, env={**os.environ, **(env or {})})


def test_cli(antora):
    write(antora, f"{PAGES}/install.adoc", GOOD_ADOC)
    proc = cli(antora)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    write(antora, f"{PAGES}/a.adoc", adoc(f"Bad {EM} dash."))
    proc = cli(antora)
    assert proc.returncode == 1
    assert f"{PAGES}/a.adoc:6: [dash]" in proc.stdout


def test_cli_strict_env(antora):
    write(antora, f"{PAGES}/stub.adoc", "= Stub\n// STUB\n\n// Sources:\n// mini:Makefile\n")
    assert cli(antora).returncode == 0
    assert cli(antora, env={"STRICT": "1"}).returncode == 1
    assert cli(antora, "--strict").returncode == 1


def _md_project(tmp_path):
    root = tmp_path / "md"
    (root / "tools" / "guide").mkdir(parents=True)
    (root / "tools" / "guide" / "adapter.yaml").write_text(
        "format: gfm\ncontent_root: docs\ninternal_root: internal\npage_glob: '**/*.md'\ncomment: html\n")
    (root / "guide.yaml").write_text(
        "schema: 1\ntitle: T\nformat: gfm\npersonas:\n  - {id: admin, title: Admin, start: admin/install}\n"
        "sections:\n  - {id: admin, title: Admin guide, voice: technical}\n")
    (root / "baseline.yaml").write_text(
        "captured: '2026-01-01'\nsources:\n  - {id: mini, repo: x/y, commit: " + "a" * 40 + "}\n")
    (root / "docs").mkdir()
    (root / "docs" / "index.md").write_text(
        "# Index\n\n<!-- guide: no-sources -->\n\nSee [missing](nope.md) and [here](index.md).\n\n"
        "```markdown\n[example](not-checked.md)\n```\n")
    return root


def test_broken_relative_markdown_link(tmp_path):
    root = _md_project(tmp_path)
    v = check.check_pages(root, guidecfg.load_guide(root), guidecfg.load_baseline(root))
    broken = [x for x in v if x.rule == "broken-link"]
    assert [x.message for x in broken] == ["nope.md does not exist"]


def test_structure_check(tmp_path):
    root = _md_project(tmp_path)
    guide, baseline = guidecfg.load_guide(root), guidecfg.load_baseline(root)
    assert not [x for x in check.check_pages(root, guide, baseline) if x.rule == "guide-structure"]
    v = [x for x in check.check_pages(root, guide, baseline, structure=True) if x.rule == "guide-structure"]
    assert len(v) == 2  # admin/install missing, "Admin guide" not in a navigation file
    (root / "docs" / "admin").mkdir()
    (root / "docs" / "admin" / "install.md").write_text("# Install\n\n<!-- guide: no-sources -->\n")
    (root / "docs" / "SUMMARY.md").write_text("# Summary\n\n<!-- guide: no-sources -->\n\n## Admin guide\n\n- [Install](admin/install.md)\n")
    assert not [x for x in check.check_pages(root, guide, baseline, structure=True) if x.rule == "guide-structure"]


def test_links_inside_nested_fences_are_not_checked(tmp_path):
    root = _md_project(tmp_path)
    (root / "docs" / "index.md").write_text(
        "# Index\n\n<!-- guide: no-sources -->\n\n"
        "````markdown\nAn example with an opening fence only:\n```bash\n[example](inside-outer-fence.md)\n````\n\n"
        "[real](missing-after-fence.md)\n")
    v = check.check_pages(root, guidecfg.load_guide(root), guidecfg.load_baseline(root))
    assert [x.message for x in v if x.rule == "broken-link"] == ["missing-after-fence.md does not exist"]


# --- branded-site check (FR-032, T032) ----------------------------------------------


def page_html(logo: str = "../_/img/logo-guide.svg", alt: str = "Red Hat Agent Starter Kits",
              footer: str = '<footer class="footer"><p class="guide-footer">Kits</p></footer>',
              body: str = "<p>Content</p>", header: bool = True) -> str:
    img = f'<img src="{logo}" alt="{alt}" class="navbar-logo-img">' if header else ""
    return (f'<!DOCTYPE html><html><body><header class="header"><nav class="navbar">{img}'
            f'<a class="navbar-item site-title">minisvc guide</a></nav></header>'
            f'<main>{body}</main>{footer}</body></html>')


@pytest.fixture
def branded_site(antora):
    def setup(block=None, pages=None, views=("site", "site-internal")):
        path = antora / "guide.yaml"
        data = yaml.safe_load(path.read_text())
        data["branding"] = block or {"logo_text": "Agent Starter Kits"}
        path.write_text(yaml.safe_dump(data, sort_keys=False))
        for view in views:
            for rel, html in (pages or {"guide/index.html": page_html()}).items():
                write(antora, f"build/{view}/{rel}", html)
        return antora
    return setup


def site_check(root):
    return check.check_branded_site(root, guidecfg.load_guide(root))


def test_branded_site_passes(branded_site):
    root = branded_site(pages={"guide/index.html": page_html(),
                               "guide/user/start.html": page_html(logo="../../_/img/logo-guide.svg"),
                               "index.html": page_html(header=False, footer="")})
    assert site_check(root) == []


def test_stock_logo_fails(branded_site):
    root = branded_site(pages={"guide/index.html": page_html(),
                               "guide/user/start.html": page_html(logo="../../_/img/logo-demo-platform.svg")})
    (v1, v2) = site_check(root)
    assert {v1.path, v2.path} == {"build/site/guide/user/start.html", "build/site-internal/guide/user/start.html"}
    assert v1.line == 0 and v1.rule == "branding"
    assert str(v1).startswith(f"{v1.path}:0: [branding] header does not show the branded logo")
    assert "logo-demo-platform.svg" in v1.message


def test_wrong_alt_fails(branded_site):
    root = branded_site(pages={"guide/index.html": page_html(alt="Red Hat Demo Platform")}, views=("site",))
    violations = site_check(root)
    assert [v.message.split(" (")[0] for v in violations] == [
        "header does not show the branded logo", "no page shows the branded logo"]


def test_no_header_at_all_fails(branded_site):
    root = branded_site(pages={"guide/index.html": page_html(header=False)}, views=("site",))
    (v,) = site_check(root)
    assert str(v) == "build/site:0: [branding] no page shows the branded logo"


def test_exports_are_ignored(branded_site):
    root = branded_site(pages={"guide/index.html": page_html(),
                               "guide/_exports/index.html": page_html(header=False,
                                                                      footer='<footer class="footer">demo.redhat.com</footer>')})
    assert site_check(root) == []


@pytest.mark.parametrize("footer", ["none", {"text": "Kits", "url": "https://example.com"}])
def test_demo_platform_footer_fails_unless_rhdp(branded_site, footer):
    stock = '<footer class="footer"><a href="https://demo.redhat.com" class="poweredBy"><p>Powered by</p></a></footer>'
    root = branded_site(block={"logo_text": "Agent Starter Kits", "footer": footer},
                        pages={"guide/index.html": page_html(footer=stock)}, views=("site",))
    (v,) = site_check(root)
    assert str(v) == "build/site/guide/index.html:0: [branding] Red Hat Demo Platform notice still present"


def test_demo_platform_footer_passes_with_rhdp(branded_site):
    stock = '<footer class="footer"><a href="https://demo.redhat.com" class="poweredBy"><p>Powered by</p></a></footer>'
    root = branded_site(block={"logo_text": "Agent Starter Kits", "footer": "rhdp"},
                        pages={"guide/index.html": page_html(footer=stock)})
    assert site_check(root) == []


def test_demo_platform_in_content_passes(branded_site):
    root = branded_site(pages={"guide/index.html": page_html(body="<p>Labs run on the Red Hat Demo Platform.</p>")})
    assert site_check(root) == []


def test_unbranded_guide_and_missing_views_are_skipped(antora):
    write(antora, "build/site/guide/index.html", page_html(logo="../_/img/logo-demo-platform.svg"))
    assert site_check(antora) == []                 # no branding block
    path = antora / "guide.yaml"
    data = yaml.safe_load(path.read_text())
    data["branding"] = {"logo_text": "Agent Starter Kits"}
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    (antora / "build" / "site" / "guide" / "index.html").unlink()
    assert site_check(antora) == []                 # build/site has no page, build/site-internal is missing


def test_check_pages_runs_the_branded_site_check(branded_site):
    root = branded_site(pages={"guide/index.html": page_html(logo="../_/img/logo-demo-platform.svg")}, views=("site",))
    write(root, f"{PAGES}/install.adoc", GOOD_ADOC)
    assert "branding" in rules(run(root))


STOCK_FOOTER = ('<footer class="footer"><a href="https://demo.redhat.com" target="_blank" class="poweredBy">'
                '<p>Powered by</p></a></footer>')


def test_notice_only_in_the_internal_view_fails(branded_site):
    root = branded_site(pages={"guide/index.html": page_html()})
    write(root, "build/site-internal/guide/index.html", page_html(footer=STOCK_FOOTER))
    (v,) = site_check(root)
    assert str(v) == "build/site-internal/guide/index.html:0: [branding] Red Hat Demo Platform notice still present"


def test_custom_footer_may_name_the_demo_platform(branded_site):
    # FR-005 allows any footer text; only the stock notice fails (FR-032).
    footer = ('<footer class="footer"><p class="guide-footer"><a href="https://demo.redhat.com/catalog">'
              'Order this lab on Red Hat Demo Platform</a></p></footer>')
    root = branded_site(block={"logo_text": "Agent Starter Kits",
                               "footer": {"text": "Order this lab on Red Hat Demo Platform",
                                          "url": "https://demo.redhat.com/catalog"}},
                        pages={"guide/index.html": page_html(footer=footer)})
    assert site_check(root) == []


def test_foreign_footer_naming_the_demo_platform_fails(branded_site):
    # A replaced UI bundle that ignores the overlay renders its own footer.
    footer = '<footer class="footer"><p>Powered by Red Hat Demo Platform</p></footer>'
    root = branded_site(pages={"guide/index.html": page_html(footer=footer)}, views=("site",))
    (v,) = site_check(root)
    assert v.message == "Red Hat Demo Platform notice still present"


def test_own_footer_partial_may_name_the_demo_platform(branded_site):
    root = branded_site(pages={"guide/index.html": page_html(
        footer='<footer class="footer"><p>Runs on the Red Hat Demo Platform</p></footer>')})
    write(root, "ui/supplemental/partials/footer-content.hbs", '<footer class="footer"><p>mine</p></footer>\n')
    assert site_check(root) == []
    write(root, "build/site/guide/index.html", page_html(footer=STOCK_FOOTER))
    assert [v.path for v in site_check(root)] == ["build/site/guide/index.html"]


def test_own_alt_helper_checks_only_the_logo(branded_site):
    root = branded_site(pages={"guide/index.html": page_html(alt="My own alt text")})
    assert [v.message.split(" (")[0] for v in site_check(root)][:1] == ["header does not show the branded logo"]
    write(root, "ui/supplemental/helpers/navbar-logo-alt.js", "module.exports = () => 'My own alt text'\n")
    assert site_check(root) == []


def test_disabled_internal_view_is_not_checked(branded_site):
    # A build/site-internal left over from a time the internal part was enabled.
    root = branded_site(pages={"guide/index.html": page_html()}, views=("site",))
    write(root, "build/site-internal/guide/index.html",
          page_html(logo="../_/img/logo-demo-platform.svg", footer=STOCK_FOOTER))
    assert len(site_check(root)) == 3
    path = root / "guide.yaml"
    data = yaml.safe_load(path.read_text())
    data["internal"]["enabled"] = False
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    assert site_check(root) == []


def test_invalid_branding_block_is_reported_not_raised(branded_site):
    root = branded_site(block={"logo_text": "Agent Starter Kits", "color": "green"},
                        pages={"guide/index.html": page_html()})
    (v,) = site_check(root)
    assert str(v) == "guide.yaml:0: [branding] branding.color: must be a #rrggbb color (got green)"


def test_overlay_problem_names_the_overlay_entry(branded_site, tmp_path):
    root = branded_site(pages={"guide/index.html": page_html()})
    outside = tmp_path / "outside.css"
    outside.write_text("a{}\n")
    (root / "ui" / "supplemental").mkdir(parents=True)
    (root / "ui" / "supplemental" / "x.css").symlink_to(outside)
    (v,) = site_check(root)
    assert str(v) == "ui/supplemental/x.css:0: [branding] links outside the guide project"


def test_own_footer_partial_exempts_only_branded_pages(branded_site):
    # A replaced bundle that ignores the overlay: neither its header nor its footer is
    # the author's, so its footer naming the Demo Platform still fails.
    foreign = '<footer class="footer"><p>Powered by Red Hat Demo Platform</p></footer>'
    root = branded_site(pages={"guide/index.html": page_html(logo="../_/img/logo-other.svg", footer=foreign)},
                        views=("site",))
    write(root, "ui/supplemental/partials/footer-content.hbs", '<footer class="footer"><p>mine</p></footer>\n')
    assert "Red Hat Demo Platform notice still present" in [v.message for v in site_check(root)]


# --- neutral theme check (specs/003-neutral-branding FR-026, FR-027, T015) ------------------

import branding  # noqa: E402

THEME_LINK = '<link rel="stylesheet" href="{up}_/css/theme-neutral.css">'
NEUTRAL_BLOCK = {"wordmark": "OpenClaw on OpenShift", "theme": "neutral", "footer": "none"}


def neutral_page(up: str = "../", theme: bool = True, **kw) -> str:
    kw.setdefault("logo", f"{up}_/img/logo-guide.svg")
    kw.setdefault("alt", "OpenClaw on OpenShift")
    kw.setdefault("footer", '<footer class="footer"></footer>')
    html = page_html(**kw)
    head = THEME_LINK.format(up=up) if theme else ""
    return html.replace("<html>", f"<html><head>{head}</head>", 1)


def add_fonts(root, view, skip=()):
    names = [e["file"] for e in branding.load_manifest()["files"]] + ["OFL.txt"]
    for name in names:
        if name not in skip:
            write(root, f"build/{view}/_/font/{name}", "x")


def neutral_check(root):
    return check.check_neutral_theme(root, guidecfg.load_guide(root))


def test_neutral_theme_passes(branded_site):
    root = branded_site(block=NEUTRAL_BLOCK, pages={
        "guide/index.html": neutral_page(),
        "guide/user/start.html": neutral_page(up="../../"),
        "index.html": "<!DOCTYPE html><html><head><meta http-equiv=\"refresh\"></head></html>",
        "guide/_exports/print.html": "<html></html>"})
    for view in ("site", "site-internal"):
        add_fonts(root, view)
    assert neutral_check(root) == []
    assert site_check(root) == []                    # the wordmark alt satisfies FR-032 (FR-027)


def test_neutral_theme_link_missing(branded_site):
    root = branded_site(block=NEUTRAL_BLOCK, views=("site",),
                        pages={"guide/index.html": neutral_page(), "guide/other.html": neutral_page(theme=False)})
    add_fonts(root, "site")
    (v,) = neutral_check(root)
    assert str(v) == "build/site/guide/other.html:0: [branding] page does not load the neutral theme"


def test_neutral_theme_font_missing(branded_site):
    root = branded_site(block=NEUTRAL_BLOCK, views=("site",), pages={"guide/index.html": neutral_page()})
    add_fonts(root, "site", skip=("OFL.txt",))
    (v,) = neutral_check(root)
    assert str(v) == "build/site:0: [branding] neutral theme font missing: OFL.txt"


def test_neutral_theme_internal_view_only_when_enabled(branded_site):
    root = branded_site(block=NEUTRAL_BLOCK, pages={"guide/index.html": neutral_page(theme=False)})
    add_fonts(root, "site")
    add_fonts(root, "site-internal")
    assert {v.path for v in neutral_check(root)} == {"build/site/guide/index.html",
                                                    "build/site-internal/guide/index.html"}
    path = root / "guide.yaml"
    data = yaml.safe_load(path.read_text())
    data["internal"]["enabled"] = False
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    assert {v.path for v in neutral_check(root)} == {"build/site/guide/index.html"}


@pytest.mark.parametrize("block", [{"logo_text": "Agent Starter Kits"},
                                   {"logo_text": "Agent Starter Kits", "theme": "stock"},
                                   {"wordmark": "OpenClaw"}])
def test_neutral_theme_skipped_without_neutral(branded_site, block):
    root = branded_site(block=block, pages={"guide/index.html": page_html()})
    assert neutral_check(root) == []


def test_neutral_theme_google_fonts_fail(branded_site):
    google = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Red+Hat+Text">'
    page = neutral_page().replace("<head>", f"<head>{google}", 1)
    root = branded_site(block=NEUTRAL_BLOCK, views=("site",), pages={"guide/index.html": page})
    add_fonts(root, "site")
    (v,) = neutral_check(root)
    assert str(v) == "build/site/guide/index.html:0: [branding] page still loads Google Fonts"


def test_neutral_theme_view_without_header_fails_once(branded_site):
    """A UI bundle that ignores the overlay renders no header logo: the branded-site check
    reports it, the neutral check does not repeat it."""
    root = branded_site(block=NEUTRAL_BLOCK, views=("site",), pages={"guide/index.html": page_html(header=False)})
    add_fonts(root, "site")
    assert neutral_check(root) == []
    assert [str(v) for v in site_check(root)] == ["build/site:0: [branding] no page shows the branded logo"]


def test_neutral_theme_skipped_for_invalid_block(branded_site):
    root = branded_site(block=dict(NEUTRAL_BLOCK, logo_text="Both"), views=("site",),
                        pages={"guide/index.html": neutral_page(theme=False)})
    assert neutral_check(root) == []
    assert any("set exactly one of" in v.message for v in site_check(root))


# --- embedded mode: the front page, self citations, developer README (T018) ------------

import fetch  # noqa: E402
from conftest import FRONT_PAGE, OWNERSHIP, commit_all, host_git, make_embedded_guide  # noqa: E402


@pytest.fixture
def emb(mini_host, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg"))
    host, commit = mini_host
    root = make_embedded_guide(host, commit, front_page=FRONT_PAGE)
    (host / "DEVELOPMENT.md").write_text("# Development\n\nSee [CONTRIBUTING.md](CONTRIBUTING.md).\n")
    fetch.pin(root, ["self=.."])
    return root


def echeck(root: Path, structure: bool = False, warnings: list | None = None):
    return check.check_pages(root, guidecfg.load_guide(root), guidecfg.load_baseline(root),
                             structure=structure, warnings=warnings)


def set_front(root: Path, text: str) -> None:
    (root.parent / "README.md").write_text(text)


def test_embedded_guide_passes(emb):
    warnings = []
    assert echeck(emb, structure=True, warnings=warnings) == []
    assert warnings == []


def test_front_page_needs_a_source_block(emb):
    set_front(emb, OWNERSHIP + "\n# Mini Host\n\nNo sources here.\n")
    found = echeck(emb)
    assert [(v.path, v.rule) for v in found] == [("../README.md", "source-block")]


def test_front_page_broken_link(emb):
    set_front(emb, FRONT_PAGE + "\nSee [gone](guide/docs/gone.md).\n")
    found = echeck(emb)
    assert [(v.path, v.rule) for v in found] == [("../README.md", "broken-link")]


def test_front_page_dash(emb):
    set_front(emb, FRONT_PAGE + f"\nFast {chr(0x2014)} and small.\n")
    assert ("../README.md", "dash") in [(v.path, v.rule) for v in echeck(emb)]


def test_front_page_local_confidential_term(emb):
    (emb / "confidential.local.yaml").write_text("confidential_terms: [Greeting Corp]\n")
    set_front(emb, FRONT_PAGE + "\nBuilt for Greeting Corp.\n")
    assert [(v.path, v.rule) for v in echeck(emb)] == [("../README.md", "confidential")]


def test_front_page_ownership_comment_first(emb):
    set_front(emb, FRONT_PAGE.replace(OWNERSHIP + "\n", "") + "\n" + OWNERSHIP + "\n")
    rules_found = [(v.path, v.rule) for v in echeck(emb)]
    assert ("../README.md", "front-page") in rules_found


WEB = "https://github.com/acme/mini-host"


def set_web(root: Path, web: str = WEB) -> None:
    """Record the `self` web URL (pin only writes it for a GitHub origin)."""
    data = yaml.safe_load((root / "baseline.yaml").read_text())
    next(s for s in data["sources"] if s["id"] == "self")["web"] = web
    (root / "baseline.yaml").write_text(yaml.safe_dump(data, sort_keys=False))


def test_front_page_absolute_links_pass(emb):
    # absolute_links: true in the move plan writes <web>/blob/<ref>/<host path> links (FR-010)
    set_web(emb)
    set_front(emb, FRONT_PAGE.replace("(guide/docs/admin/install.md)",
                                      f"({WEB}/blob/main/guide/docs/admin/install.md#steps)")
              + f"\nBrowse [the sources]({WEB}/tree/main/src/) and the [license]({WEB}/blob/main/LICENSE).\n"
              + f"\n[ref]: {WEB}/blob/main/guide/docs/admin/install.md\n")
    assert echeck(emb) == []


def test_front_page_absolute_link_to_renamed_page_fails(emb):
    set_web(emb)
    set_front(emb, FRONT_PAGE.replace("(guide/docs/admin/install.md)",
                                      f"({WEB}/blob/main/guide/docs/admin/setup.md)")
              + f"\nSee [the old notes]({WEB}/blob/main/docs/gone.md).\n"
              + f"\n[cfg]: {WEB}/blob/main/guide/guide.yaml\n")
    found = sorted((v.path, v.rule, v.message) for v in echeck(emb))
    assert [(p, r) for p, r, _ in found] == [("../README.md", "broken-link")] * 3
    messages = " ".join(m for _, _, m in found)
    assert "guide/docs/admin/setup.md does not exist" in messages
    assert "docs/gone.md does not exist" in messages
    assert "guide/guide.yaml is not a guide page" in messages


def test_front_page_absolute_links_elsewhere_are_ignored(emb):
    set_web(emb)
    set_front(emb, FRONT_PAGE
              + "\nSee [another project](https://github.com/acme/other/blob/main/guide/docs/gone.md),"
              + " [a mirror](https://gitlab.example.com/acme/mini-host/blob/main/gone.md),"
              + f" and [an old release]({WEB}/blob/v0.1/guide/docs/gone.md).\n")
    assert echeck(emb) == []


def test_front_page_absolute_links_need_a_web_url(emb):
    # without a recorded web URL nothing maps to the host; the links are left alone
    set_front(emb, FRONT_PAGE + f"\nSee [gone]({WEB}/blob/main/guide/docs/gone.md).\n")
    assert echeck(emb) == []


def test_structure_reads_the_front_page(emb):
    assert not [v for v in echeck(emb, structure=True) if v.rule == "guide-structure"]
    # docs/SUMMARY.md lists "Admin guide", but the front page no longer does
    set_front(emb, FRONT_PAGE.replace("## Admin guide", "## Administration"))
    found = [v for v in echeck(emb, structure=True) if v.rule == "guide-structure"]
    assert len(found) == 1 and "Admin guide" in found[0].message


@pytest.mark.parametrize("cited", ["self:guide/docs/admin/install.md", "self:README.md",
                                   "self:DEVELOPMENT.md", "self:docs/install.md"])
def test_self_citation_of_guide_material_fails(emb, cited):
    data = yaml.safe_load((emb / "guide.yaml").read_text())
    data["embedded"].update(developer_readme="../DEVELOPMENT.md", stubs=["../docs/install.md"])
    (emb / "guide.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    write(emb, "docs/admin/x.md", f"# X\n\n<!-- Sources:\n{cited}\n-->\n\nBody.\n")
    found = [v for v in echeck(emb) if v.rule == "self-citation"]
    assert [v.path for v in found] == ["docs/admin/x.md"]


def test_self_citation_without_fingerprint_warns(emb):
    write(emb, "docs/admin/x.md", "# X\n\n<!-- Sources:\nself:USAGE.md\n-->\n\nBody.\n")
    warnings = []
    assert echeck(emb, warnings=warnings) == []
    assert any("USAGE.md" in w and "rebaseline" in w for w in warnings), warnings


def test_self_citations_resolve_without_cache(emb):
    assert not (emb / ".guide" / "cache").exists()
    write(emb, "docs/admin/x.md", "# X\n\n<!-- Sources:\nself:nope.py\nself:src/cli.py:1-400\n-->\n\nBody.\n")
    found = [v for v in echeck(emb) if v.rule == "source-ref"]
    assert len(found) == 2
    assert "nope.py not found" in found[0].message and "beyond the end" in found[1].message


def test_self_citations_after_squash_merge(emb):
    host = emb.parent
    host_git(host, "checkout", "--quiet", "-b", "work")
    (host / "src" / "cli.py").write_text("\n".join(f"# line {i}" for i in range(1, 20)) + "\n")
    host_git(host, "add", "src/cli.py")
    host_git(host, "commit", "--quiet", "-m", "work")
    fetch.rebaseline(emb, ["self=HEAD"])
    host_git(host, "checkout", "--quiet", "main")
    host_git(host, "branch", "-D", "work")
    host_git(host, "reflog", "expire", "--expire=now", "--all")
    host_git(host, "gc", "--quiet", "--prune=now")
    warnings = []
    # pyproject.toml and config/defaults.yaml resolve from their fingerprint blobs (still in
    # main's history); src/cli.py's blob is gone, so it resolves against main with a warning
    assert echeck(emb, warnings=warnings) == []
    assert len(warnings) == 1 and "src/cli.py" in warnings[0] and "main" in warnings[0]


def test_developer_readme_links_only(emb):
    data = yaml.safe_load((emb / "guide.yaml").read_text())
    data["embedded"]["developer_readme"] = "../DEVELOPMENT.md"
    (emb / "guide.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    dev = emb.parent / "DEVELOPMENT.md"
    dev.write_text(f"# Development\n\nNo sources block {chr(0x2014)} moved text.\n\nSee [CONTRIBUTING.md](CONTRIBUTING.md).\n")
    assert echeck(emb) == []
    dev.write_text(dev.read_text() + "And [missing](docs/missing.md).\n")
    found = echeck(emb)
    assert [(v.path, v.rule) for v in found] == [("../DEVELOPMENT.md", "broken-link")]



def test_developer_readme_reference_definitions_and_images(emb):
    # moved text keeps reference-style links and HTML images; both must resolve (FR-024)
    data = yaml.safe_load((emb / "guide.yaml").read_text())
    data["embedded"]["developer_readme"] = "../DEVELOPMENT.md"
    (emb / "guide.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    dev = emb.parent / "DEVELOPMENT.md"
    dev.write_text("# Development\n\nSee [the guide][c] and <img src=\"LICENSE\">.\n\n[c]: CONTRIBUTING.md\n")
    assert echeck(emb) == []
    dev.write_text("# Development\n\n<img src=\"img/gone.png\">\n\n[c]: docs/gone.md \"Title\"\n")
    found = sorted((v.line, v.message) for v in echeck(emb))
    assert found == [(3, "img/gone.png does not exist"), (5, "docs/gone.md does not exist")]
    # footnotes, code spans, and data-src are not links
    dev.write_text("# Development\n\nUse `<img src=\"dist/logo.png\">` here.[^1] <b data-src=\"x/y\"></b>\n\n"
                   "[^1]: See the upstream notes.\n")
    assert echeck(emb) == []


def test_standalone_guides_unaffected_by_front_page_rules(tmp_path):
    root = _md_project(tmp_path)
    (root / "docs" / "index.md").write_text("# Index\n\n<!-- guide: no-sources -->\n")
    assert check.check_pages(root, guidecfg.load_guide(root), guidecfg.load_baseline(root)) == []


# --- stubs (T039) ------------------------------------------------------------------------


def with_stub(root: Path, text: str, rel: str = "docs/install.md") -> Path:
    data = yaml.safe_load((root / "guide.yaml").read_text())
    data["embedded"]["stubs"] = [f"../{rel}"]
    (root / "guide.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    path = root.parent / rel
    path.write_text(text)
    return path


def test_stub_with_resolving_link_passes(emb):
    with_stub(emb, "<!-- guide: moved -->\n# Installation\n\nThis page moved to "
                   "[Installation](../guide/docs/admin/install.md).\n")
    assert echeck(emb) == []


@pytest.mark.parametrize("text, needle", [
    ("<!-- guide: moved -->\n# Installation\n\nThis page moved to [Installation](../guide/docs/gone.md).\n",
     "does not exist"),
    ("<!-- guide: moved -->\n# Installation\n\nSee [one](../README.md) and [two](../README.md).\n", "one link"),
    ("# Installation\n\nThis page moved to [Installation](../README.md).\n", "marker"),
])
def test_bad_stubs_fail(emb, text, needle):
    with_stub(emb, text)
    found = [v for v in echeck(emb) if v.rule == "moved-stub"]
    assert len(found) == 1 and found[0].path == "../docs/install.md" and needle in found[0].message


def test_missing_stub_fails(emb):
    path = with_stub(emb, "x")
    path.unlink()
    found = [v for v in echeck(emb) if v.rule == "moved-stub"]
    assert len(found) == 1 and "not found" in found[0].message


# --- publish target (specs/006, story 1) -------------------------------------------------


GFM_ADAPTER = """format: gfm
content_root: docs
internal_root: docs/internal
page_glob: "**/*.md"
comment: html
"""

PUBLISH_README = (
    "# Host Project\n\n"
    "Author text with a [resolving link](sample-guide/docs/intro.md).\n"
    "\n"
    "<!-- guide:region -->\n"
    "Guide-owned content with its own [page](sample-guide/docs/intro.md).\n"
    "<!-- /guide:region -->\n"
    "\n"
    "Trailing author text.\n"
)


@pytest.fixture
def gfm_publish(render_fixture_guide):
    root = render_fixture_guide
    write(root, "tools/guide/adapter.yaml", GFM_ADAPTER)
    path = root / "guide.yaml"
    data = yaml.safe_load(path.read_text())
    data["format"] = "gfm"
    data["publish"] = {"page": "docs/intro.md", "target": "../README.md"}
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    write(root, "docs/intro.md", "# Intro\n\n<!-- Sources:\nmini:Makefile\n-->\n\nBody text.\n")
    write(root, "../README.md", PUBLISH_README)
    return root


def pcheck(root):
    return [v for v in run(root) if v.path == "../README.md"]


def test_publish_target_clean_passes(gfm_publish):
    assert pcheck(gfm_publish) == []


def test_unresolvable_author_link_in_target_fails(gfm_publish):
    """FR-008: the whole-file link check covers author links into the guide."""
    front = gfm_publish.parent / "README.md"
    front.write_text(front.read_text().replace(
        "Trailing author text.", "Trailing author text with a [broken link](gone.md)."))
    found = pcheck(gfm_publish)
    assert rules(found) == ["broken-link"]
    assert "gone.md" in found[0].message and found[0].line == 9


def test_unresolvable_region_link_in_target_fails(gfm_publish):
    front = gfm_publish.parent / "README.md"
    front.write_text(front.read_text().replace(
        "its own [page](sample-guide/docs/intro.md).", "its own [page](sample-guide/docs/gone.md)."))
    found = pcheck(gfm_publish)
    assert rules(found) == ["broken-link"]


@pytest.mark.parametrize("readme, rule", [
    ("# Host\n\n<!-- guide:region -->\nNo end marker.\n", "region-unbalanced"),
    ("# Host\n\n<!-- guide:region -->\nA\n<!-- /guide:region -->\n\n<!-- guide:region -->\nB\n<!-- /guide:region -->\n",
     "region-duplicate"),
])
def test_region_validity_errors_for_target(gfm_publish, readme, rule):
    (gfm_publish.parent / "README.md").write_text(readme)
    found = pcheck(gfm_publish)
    assert rules(found) == [rule]


def test_missing_publish_target_fails(gfm_publish):
    (gfm_publish.parent / "README.md").unlink()
    found = pcheck(gfm_publish)
    assert rules(found) == ["publish-target"] and "not found" in found[0].message


# --- embedded mode: the author-owned region (specs/006, T012/T015) ----------------------

import sources  # noqa: E402

REGION_OWNERSHIP = sources.OWNERSHIP_COMMENT_REGION
BEGIN = "<!-- guide:region -->"
END = "<!-- /guide:region -->"


def region_front(author: str, region: str) -> str:
    return author + "\n" + BEGIN + "\n" + region + END + "\n"


def good_region() -> str:
    return FRONT_PAGE.replace(OWNERSHIP, REGION_OWNERSHIP)


def test_marked_front_page_author_text_is_not_checked(emb):
    """FR-003/FR-013: typed values, dashes, and confidential terms in author text
    never fail the check; the region passes as a whole."""
    short = guidecfg.load_baseline(emb).source("self").commit[:7]
    (emb / "confidential.local.yaml").write_text("confidential_terms: [Greeting Corp]\n")
    set_front(emb, region_front(f"Author pitch, typed {short}, dash {EM}, for Greeting Corp.\n",
                                good_region()))
    warnings = []
    assert echeck(emb, structure=True, warnings=warnings) == []
    assert warnings == []


def test_marked_front_page_region_rules_report_file_lines(emb):
    short = guidecfg.load_baseline(emb).source("self").commit[:7]
    region = good_region().replace("Mini Host prints a greeting.", f"Mini Host prints, typed {short}.")
    text = region_front("Author pitch.\n", region)
    set_front(emb, text)
    found = [v for v in echeck(emb) if v.rule == "typed-value"]
    assert len(found) == 1
    lines = text.splitlines()
    expected = lines.index(BEGIN) + 1 + next(
        i for i, l in enumerate(region.splitlines()) if "typed" in l) + 1
    assert found[0].line == expected


def test_marked_front_page_dash_scopes_to_the_region(emb):
    set_front(emb, region_front(f"Author pitch with a dash {EM}.\n", good_region()))
    assert all(v.rule != "dash" for v in echeck(emb))
    set_front(emb, region_front("Author pitch.\n", good_region().replace(
        "Mini Host prints a greeting.", f"Mini Host prints a greeting {EM}.")))
    found = [v for v in echeck(emb) if v.rule == "dash"]
    assert len(found) == 1 and found[0].path == "../README.md"


def test_marked_front_page_link_check_reads_the_whole_file(emb):
    """FR-008: an unresolvable author link fails; region links are checked too."""
    set_front(emb, region_front("Author pitch with a [broken link](gone.md).\n", good_region()))
    found = [v for v in echeck(emb) if v.rule == "broken-link"]
    assert len(found) == 1 and "gone.md" in found[0].message
    set_front(emb, region_front("Author pitch.\n", good_region().replace(
        "[Install](guide/docs/admin/install.md)", "[Install](guide/docs/gone.md)")))
    found = [v for v in echeck(emb) if v.rule == "broken-link"]
    assert len(found) == 1 and "gone.md" in found[0].message


def test_marked_front_page_needs_the_region_ownership_comment(emb):
    """FR-011: inside markers the comment must state the region ownership."""
    set_front(emb, region_front("Author pitch.\n", FRONT_PAGE))
    found = [v for v in echeck(emb) if v.rule == "front-page"]
    assert len(found) == 1 and sources.OWNERSHIP_COMMENT_REGION in found[0].message


def test_marked_front_page_malformed_markers_reported(emb):
    set_front(emb, "Author pitch.\n\n" + BEGIN + "\n" + good_region())
    found = [v for v in echeck(emb) if v.rule == "region-unbalanced"]
    assert len(found) == 1 and found[0].path == "../README.md"


# --- captured visuals (specs/008-captured-visuals, rule visuals) ----------------

import visualcfg  # noqa: E402

GFM_DOCS_ADAPTER = """format: gfm
content_root: docs
internal_root: internal
page_glob: "**/*.md"
comment: html
"""

VISUAL_RECIPE = """schema: 1
environments:
  shell:
    kind: cli
    image: docker.io/library/alpine:3.20
  site:
    kind: web
    image: docker.io/library/nginx:1.27-alpine
    port: 80
    source: mini
visuals:
  colors:
    kind: cli
    env: shell
    command: printf ok
  table:
    kind: web
    env: site
    variants: [light, dark]
    steps:
      - goto: /
      - crop: "role=table"
"""

LAYOUTS = {
    "antora": (ANTORA_ADAPTER, "content/modules/ROOT/images/visuals", f"{PAGES}/shots.adoc"),
    "mkdocs": (MKDOCS_ADAPTER, "docs/assets/visuals", "docs/user/shots.md"),
    "gfm": (GFM_DOCS_ADAPTER, "docs/assets/visuals", "docs/user/shots.md"),
}


def shots_page(fmt: str, refs: list[str], images: list[str]) -> str:
    if fmt == "antora":
        block = "\n".join(f"// {r}" for r in refs)
        body = "\n\n".join(f'image::visuals/{i}["Shot {i}"]' for i in images)
        return f"= Shots\n\n// Sources:\n{block}\n\nThe shots follow.\n\n{body}\n"
    block = "\n".join(refs)
    body = "\n\n".join(f"![Shot {i}](../assets/visuals/{i})" for i in images)
    return f"# Shots\n\n<!-- Sources:\n{block}\n-->\n\nThe shots follow.\n\n{body}\n"


def sidecar(root: Path, name: str, variant: str, kind: str, image: str, **extra) -> dict:
    recipe = visualcfg.load_recipe(root)
    data = {"schema": 1, "name": name.removesuffix("-dark"), "variant": variant, "kind": kind, "image": image,
            "environment": {"name": "x", "image": "y", "digest": "sha256:z", "platform": "linux/amd64"},
            "fingerprint": visualcfg.fingerprint(recipe, name.removesuffix("-dark"), root),
            "capture_env": visualcfg.capture_env_version(), "captured_at": "2026-01-01T00:00:00Z",
            "redaction": {"rules": ["home-path"], "disabled": [], "replacements": {"home-path": 0}},
            "masks": 0, "scripts": [], "highlights": [], "style": None, "text": "ok"}
    data.update(extra)
    visualcfg.dump_sidecar(visualcfg.sidecar_path(root, name), data)
    return data


def visual_guide(root: Path, fmt: str) -> tuple[Path, str, Path]:
    adapter, vdir, page = LAYOUTS[fmt]
    write(root, "tools/guide/adapter.yaml", adapter)
    path = root / "guide.yaml"
    data = yaml.safe_load(path.read_text())
    data["format"] = fmt
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    write(root, "visuals.yaml", VISUAL_RECIPE)
    write(root, f"{vdir}/colors.svg", f"<svg><text>a {EM} b</text></svg>\n")
    write(root, f"{vdir}/table.png", "png")
    commit = guidecfg.load_baseline(root).source("mini").commit
    sidecar(root, "colors", "default", "cli", f"{vdir}/colors.svg")
    sidecar(root, "table", "light", "web", f"{vdir}/table.png", variants={"dark": "skipped"},
            environment={"name": "site", "image": "y", "digest": "sha256:z", "platform": "linux/amd64",
                         "source": "mini", "source_commit": commit})
    page_path = write(root, page, shots_page(fmt, ["visual:colors", "visual:table"], ["colors.svg", "table.png"]))
    return root, vdir, page_path


def vrun(root: Path, strict: bool = False):
    warnings: list[str] = []
    found = check.check_pages(root, guidecfg.load_guide(root), guidecfg.load_baseline(root), strict,
                              warnings=warnings)
    return [v for v in found if v.rule in ("visuals", "dash")], [w for w in warnings if "[visuals]" in w]


@pytest.mark.parametrize("fmt", ["antora", "mkdocs", "gfm"])
def test_visuals_clean(render_fixture_guide, fmt):
    root, _, _ = visual_guide(render_fixture_guide, fmt)
    assert vrun(root) == ([], [])


@pytest.mark.parametrize("fmt", ["antora", "mkdocs", "gfm"])
def test_visuals_undeclared_image(render_fixture_guide, fmt):
    root, vdir, page = visual_guide(render_fixture_guide, fmt)
    write(root, f"{vdir}/handmade.png", "png")
    page.write_text(shots_page(fmt, ["visual:colors"], ["colors.svg", "handmade.png"]))
    errors, _ = vrun(root)
    assert any("handmade.png is not produced by a recipe" in v.message for v in errors), errors


@pytest.mark.parametrize("fmt", ["antora", "mkdocs", "gfm"])
def test_visuals_missing_image_reports_page_and_line(render_fixture_guide, fmt):
    root, vdir, page = visual_guide(render_fixture_guide, fmt)
    (root / vdir / "table.png").unlink()
    errors, _ = vrun(root)
    hit = [v for v in errors if "has no image" in v.message]
    assert len(hit) == 1 and hit[0].path == LAYOUTS[fmt][2] and hit[0].line > 0
    assert f"{vdir}/table.png" in hit[0].message


def test_visuals_missing_sidecar(render_fixture_guide):
    root, _, _ = visual_guide(render_fixture_guide, "gfm")
    visualcfg.sidecar_path(root, "colors").unlink()
    errors, _ = vrun(root)
    assert any("has no sidecar visuals/colors.visual.yaml" in v.message for v in errors), errors


def test_visuals_declared_not_embedded_missing(render_fixture_guide):
    root, vdir, page = visual_guide(render_fixture_guide, "gfm")
    page.write_text(shots_page("gfm", ["visual:colors"], ["colors.svg"]))
    (root / vdir / "table.png").unlink()
    errors, _ = vrun(root)
    assert [(v.path, v.message) for v in errors] == [
        ("visuals/table.visual.yaml", f"visual 'table' has no image {vdir}/table.png (run make visuals)")]


def test_visuals_unredacted(render_fixture_guide):
    root, vdir, _ = visual_guide(render_fixture_guide, "gfm")
    data = visualcfg.load_sidecar(visualcfg.sidecar_path(root, "colors"))
    del data["redaction"]
    visualcfg.dump_sidecar(visualcfg.sidecar_path(root, "colors"), data)
    errors, _ = vrun(root)
    assert any("unredacted" in v.message for v in errors)


def test_visuals_undeclared_citation_and_missing_citation(render_fixture_guide):
    root, _, page = visual_guide(render_fixture_guide, "mkdocs")
    page.write_text(shots_page("mkdocs", ["visual:nope", "visual:colors"], ["colors.svg", "table.png"]))
    errors, _ = vrun(root)
    messages = [v.message for v in errors]
    assert any("visual:nope: no visual 'nope'" in m for m in messages)
    assert any("table.png is embedded without citing visual:table" in m for m in messages)


def test_visuals_confidential_term_in_sidecar(render_fixture_guide):
    root, _, _ = visual_guide(render_fixture_guide, "gfm")
    sidecar(root, "colors", "default", "cli", "docs/assets/visuals/colors.svg", text="owner ACME Corp\nticket AB-12")
    errors, _ = vrun(root)
    messages = [v.message for v in errors]
    assert any("confidential term 'ACME Corp'" in m for m in messages)
    assert any("confidential pattern match 'AB-12'" in m for m in messages)


def test_visuals_invalid_recipe(render_fixture_guide):
    root, _, _ = visual_guide(render_fixture_guide, "gfm")
    write(root, "visuals.yaml", VISUAL_RECIPE.replace("alpine:3.20", "alpine"))
    errors, _ = vrun(root)
    assert any(v.path == "visuals.yaml" and "tag or digest" in v.message for v in errors)


@pytest.mark.parametrize("strict", [False, True])
def test_visuals_stale_is_a_warning(render_fixture_guide, strict):
    root, _, _ = visual_guide(render_fixture_guide, "gfm")
    write(root, "visuals.yaml", VISUAL_RECIPE.replace("command: printf ok", "command: printf changed"))
    errors, warnings = vrun(root, strict)
    assert errors == []
    assert any("visuals/colors.visual.yaml: [visuals] warning: visual 'colors' is stale" in w for w in warnings)


def test_visuals_behind_baseline_is_a_warning(render_fixture_guide):
    root, vdir, _ = visual_guide(render_fixture_guide, "gfm")
    sidecar(root, "table", "light", "web", f"{vdir}/table.png", variants={"dark": "skipped"},
            environment={"name": "site", "source": "mini", "source_commit": "0" * 40})
    errors, warnings = vrun(root)
    assert errors == []
    assert any("captured at mini 0000000, before the baseline pin" in w for w in warnings)


def test_visuals_dark_variant_required_unless_skipped(render_fixture_guide):
    root, vdir, _ = visual_guide(render_fixture_guide, "gfm")
    sidecar(root, "table", "light", "web", f"{vdir}/table.png", variants={"dark": "captured"})
    errors, _ = vrun(root)
    assert any("visual 'table-dark' has no sidecar" in v.message for v in errors)
    sidecar(root, "table-dark", "dark", "web", f"{vdir}/table-dark.png")
    write(root, f"{vdir}/table-dark.png", "png")
    assert vrun(root)[0] == []


def test_visuals_placeholder_is_a_warning(render_fixture_guide):
    root, vdir, _ = visual_guide(render_fixture_guide, "gfm")
    (root / vdir / "colors.svg").unlink()
    recipe = visualcfg.load_recipe(root)
    visualcfg.dump_sidecar(visualcfg.sidecar_path(root, "colors"),
                           visualcfg.placeholder_sidecar(recipe, "colors", "default", "colors"))
    errors, warnings = vrun(root)
    assert errors == []
    assert any("placeholder, not yet captured" in w for w in warnings)


@pytest.mark.parametrize("fmt", ["antora", "mkdocs", "gfm"])
def test_visuals_dark_image_needs_dark_citation(render_fixture_guide, fmt):
    root, vdir, page = visual_guide(render_fixture_guide, fmt)
    sidecar(root, "table", "light", "web", f"{vdir}/table.png", variants={"dark": "captured"})
    sidecar(root, "table-dark", "dark", "web", f"{vdir}/table-dark.png")
    write(root, f"{vdir}/table-dark.png", "png")
    page.write_text(shots_page(fmt, ["visual:colors", "visual:table"], ["colors.svg", "table.png", "table-dark.png"]))
    errors, _ = vrun(root)
    assert any("table-dark.png is embedded without citing visual:table-dark" in v.message for v in errors), errors
    page.write_text(shots_page(fmt, ["visual:colors", "visual:table", "visual:table-dark"],
                               ["colors.svg", "table.png", "table-dark.png"]))
    assert vrun(root)[0] == []


@pytest.mark.parametrize("fmt", ["antora", "mkdocs", "gfm"])
def test_visuals_embedded_placeholder_is_not_a_broken_link(render_fixture_guide, fmt):
    root, vdir, _ = visual_guide(render_fixture_guide, fmt)
    (root / vdir / "colors.svg").unlink()
    recipe = visualcfg.load_recipe(root)
    visualcfg.dump_sidecar(visualcfg.sidecar_path(root, "colors"),
                           visualcfg.placeholder_sidecar(recipe, "colors", "default", "colors"))
    found = check.check_pages(root, guidecfg.load_guide(root), guidecfg.load_baseline(root), warnings=[])
    assert not [v for v in found if "colors.svg" in v.message], found
    # a missing image of a captured visual stays a broken link and a visuals error
    (root / vdir / "table.png").unlink()
    found = check.check_pages(root, guidecfg.load_guide(root), guidecfg.load_baseline(root), warnings=[])
    assert any(v.rule == "visuals" and "table.png" in v.message for v in found)


def test_visuals_svg_dash_is_not_a_dash_violation(render_fixture_guide):
    root, vdir, _ = visual_guide(render_fixture_guide, "mkdocs")
    assert EM in (root / vdir / "colors.svg").read_text()
    errors, _ = vrun(root)
    assert not [v for v in errors if v.rule == "dash"]
    write(root, "docs/assets/other.svg", f"<svg>{EM}</svg>\n")
    assert [v.rule for v in vrun(root)[0]] == ["dash"]


def test_visuals_absent_means_no_rule(render_fixture_guide):
    write(render_fixture_guide, "tools/guide/adapter.yaml", MKDOCS_ADAPTER)
    path = render_fixture_guide / "guide.yaml"
    data = yaml.safe_load(path.read_text())
    data["format"] = "mkdocs"
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    assert vrun(render_fixture_guide) == ([], [])


def emb_visual(emb: Path) -> str:
    """A captured CLI visual in an embedded guide, cited and embedded by the front page region."""
    write(emb, "visuals.yaml", "schema: 1\nenvironments:\n  shell:\n    kind: cli\n    image: alpine:3.20\n"
                               "visuals:\n  colors:\n    kind: cli\n    env: shell\n    command: printf ok\n")
    write(emb, "docs/assets/visuals/colors.svg", "<svg/>\n")
    sidecar(emb, "colors", "default", "cli", "docs/assets/visuals/colors.svg")
    region = good_region().replace("self:pyproject.toml\n", "self:pyproject.toml\nvisual:colors\n").replace(
        "Mini Host prints a greeting.\n", "Mini Host prints a greeting.\n\n"
        "![Colored output](guide/docs/assets/visuals/colors.svg)\n")
    return region_front("Author pitch before the region.\n", region)


def test_visuals_on_a_marked_front_page_read_the_region(emb):
    """Checkpoint 2 finding: the visuals rules read only the guide region of the front page."""
    set_front(emb, emb_visual(emb))
    assert [v for v in echeck(emb) if v.rule == "visuals"] == []


def test_drift_pages_include_the_front_page(emb):
    import visuals
    set_front(emb, emb_visual(emb))
    assert visuals.citing_pages(emb)["colors"] == ["../README.md"]


# --- plain issue and PR references (issue #7) -------------------------------------


def plain_refs(root: Path) -> list[tuple[str, int, str]]:
    return [(v.path, v.line, v.message) for v in run(root) if v.rule == "plain-ref"]


def test_plain_references_in_antora_prose_fail(antora):
    body = "\n".join([
        "The fix landed in openclaw/openclaw-enterprise#6339 last week.",
        "See also #6875 for the follow-up.",
        "(openclaw/openclaw#203038) tracks the rename.",
        "Upstream o/r#12 is small but still a reference.",
    ])
    write(antora, f"{PAGES}/p.adoc", adoc(body))
    found = plain_refs(antora)
    assert [line for _, line, _ in found] == [6, 7, 8, 9]
    assert "openclaw/openclaw-enterprise#6339" in found[0][2] and "link" in found[0][2]
    assert "#6875" in found[1][2]
    assert "openclaw/openclaw#203038" in found[2][2]


def test_plain_reference_in_markdown_prose_fails(mkdocs):
    write(mkdocs, "docs/index.md", "# P\n\n<!-- Sources:\nmini:Makefile\n-->\n\nRenamed in #203038.\n")
    assert [line for _, line, _ in plain_refs(mkdocs)] == [7]


def test_linked_and_quoted_references_pass(antora):
    body = "\n".join([
        "Short numbers like #12 are not flagged on their own.",
        "Fixed in https://github.com/o/r/pull/6339[r#6339].",
        "Also link:https://github.com/o/r/issues/6875[o/r#6875] and xref:admin/x.adoc#s1[setup].",
        "Proposed in {mini-repo}/pull/6339[change request #6339].",
        "The tool prints `fixed in o/r#6339` when it is done.",
        "A fragment https://example.com/y#123 is part of a URL.",
        "",
        "[source,text]",
        "----",
        "see o/r#6339 and #6875",
        "----",
    ])
    write(antora, f"{PAGES}/q.adoc", adoc(body, "// mini:Makefile:3-4\n// url:https://github.com/o/r/pull/6339"))
    assert plain_refs(antora) == []


def test_linked_references_in_markdown_pass(mkdocs):
    body = "\n".join([
        "Fixed in [o/r#6339](https://github.com/o/r/pull/6339).",
        "> **Experimental: in review.** Proposed in [change request #6339](https://github.com/o/r/pull/6339).",
        "Reference style [o/r#6875][pr] works too, as does <https://github.com/o/r/pull/6875#x>.",
        "",
        "```text",
        "see o/r#6339 and #6875",
        "```",
        "",
        "[pr]: https://github.com/o/r/pull/6875",
    ])
    write(mkdocs, "docs/index.md", f"# P\n\n<!-- Sources:\nmini:Makefile\n-->\n\n{body}\n")
    assert plain_refs(mkdocs) == []


def test_plain_references_in_table_cells_fail(antora):
    """Table cells render as prose: the verbatim mask of the sentence rule must not hide them."""
    body = "\n".join([
        "|===",
        "|Symptom |Cause",
        "",
        "| Stops with `does not have the bootstrap of upstream o/r#6339`",
        "| The instill installs only commits that contain upstream change #6339.",
        "|===",
    ])
    write(antora, f"{PAGES}/t.adoc", adoc(body))
    assert [line for _, line, _ in plain_refs(antora)] == [10]


# --- why: citations (issue #9) -------------------------------------------------------

WHY_SPEC = """# Spec

## Why

**Problem.**
Your services fail together when one consumer is slow.

**Outcome.**
You run Relay and stop losing events.
"""


def why_entry(root: Path, slot: str) -> str:
    import sources
    return f"why:{slot}@{sources.why_fingerprint(sources.why_card(root)[slot])}"


def test_why_citation_on_start_and_overview_pages(antora):
    write(antora, "docs/guide/spec.md", WHY_SPEC)
    refs = "// mini:Makefile:3-4\n// " + why_entry(antora, "problem") + "\n// " + why_entry(antora, "outcome")
    write(antora, f"{PAGES}/index.adoc", adoc("You lose events when a consumer restarts.", refs))
    write(antora, f"{PAGES}/user/index.adoc", adoc("You keep every event.", refs))
    warnings: list[str] = []
    found = check.check_pages(antora, guidecfg.load_guide(antora), guidecfg.load_baseline(antora), warnings=warnings)
    assert [v for v in found if v.rule in ("why-citation", "source-ref", "source-block")] == []
    assert not [w for w in warnings if "why" in w]


def test_why_citation_on_a_task_page_fails(antora):
    write(antora, "docs/guide/spec.md", WHY_SPEC)
    write(antora, f"{PAGES}/admin/backup.adoc",
          adoc("Back it up.", "// mini:Makefile:3-4\n// " + why_entry(antora, "problem")))
    found = [v for v in run(antora) if v.rule == "why-citation"]
    assert len(found) == 1 and "start page and section overview pages" in found[0].message


def test_why_citation_with_a_changed_card_warns(antora):
    write(antora, "docs/guide/spec.md", WHY_SPEC)
    write(antora, f"{PAGES}/index.adoc", adoc("You lose events.", "// why:problem@00000000"))
    warnings: list[str] = []
    found = check.check_pages(antora, guidecfg.load_guide(antora), guidecfg.load_baseline(antora), warnings=warnings)
    assert not [v for v in found if v.rule in ("why-citation", "source-ref")]
    assert any("[why-citation]" in w and "cites an older Why card" in w for w in warnings)


def test_why_citation_of_a_missing_slot_fails(antora):
    write(antora, "docs/guide/spec.md", "# Spec\n\n## Why\n\n**Problem.**\nYou lose events.\n")
    write(antora, f"{PAGES}/index.adoc", adoc("You lose events.", "// why:outcome@00000000"))
    found = [v for v in run(antora) if v.rule == "source-ref"]
    assert len(found) == 1 and "no Outcome slot" in found[0].message


# --- project theme check (specs/010-theme-packs, T015) ------------------------------------------

THEMES = Path(__file__).resolve().parents[1] / "fixtures" / "themes" / "plain"
HEADS = {"antora": ('<link rel="stylesheet" href="../_/css/site.css">',
                    '<link rel="stylesheet" href="../_/theme/guide-theme.css">'),
         "mkdocs": ('<link rel="stylesheet" href="assets/stylesheets/main.ec1eaa64.min.css">',
                    '<link rel="stylesheet" href="assets/theme/guide-theme.css">'),
         "gfm": ('<link rel="stylesheet" href="_assets/page.css" />', "")}
GOOGLE = '<link rel="stylesheet" href="https://fonts.googleapis.com/css?family=Roboto">'


@pytest.fixture
def themed_site(tmp_path):
    """themed_site(fmt, drop=(), extra="", **changes): a guide with the plain theme and a built
    shareable view; drop leaves out parts, extra goes into the page's head."""
    def build(fmt: str, drop: tuple[str, ...] = (), extra: str = "", **changes) -> Path:
        root = tmp_path / "themed"
        shutil.copytree(THEMES / "shared", root / "theme")
        raw = yaml.safe_load((THEMES / fmt / "theme.yaml").read_text())
        raw.update(changes)
        write(root, "theme/theme.yaml", yaml.safe_dump(raw))
        write(root, "guide.yaml", yaml.safe_dump({"schema": 1, "title": "G", "format": fmt, "personas": [
            {"id": "a", "title": "A", "start": "a"}]}))
        head, link = HEADS[fmt]
        site = root / "build" / "site"
        write(site, "guide/index.html", f"<head>{head}{'' if 'link' in drop else link}{extra}</head>")
        write(site, "index.html", '<!doctype html><meta http-equiv="refresh" content="0; url=guide/index.html">')
        write(site, "guide/_exports/index.html", f"<head>{head}</head>")
        write(site, "_assets/page.css", "" if "mark" in drop else check.project_theme.GFM_MARK)
        if "files" not in drop:
            check.project_theme.copy_files(root, site / check.THEME_SITE_DIR[fmt])
        return root
    return build


def theme_check(root: Path) -> list[str]:
    return [str(v) for v in check.check_theme_site(root, guidecfg.load_guide(root))]


@pytest.mark.parametrize("fmt", sorted(HEADS))
def test_themed_site_passes(themed_site, fmt):
    assert theme_check(themed_site(fmt)) == []       # the redirect page and the export are skipped


@pytest.mark.parametrize("fmt", ["antora", "mkdocs"])
def test_page_without_the_theme_stylesheet(themed_site, fmt):
    assert theme_check(themed_site(fmt, drop=("link",))) == [
        "build/site/guide/index.html:0: [theme] page does not load the project theme"]


def test_gfm_stylesheet_without_the_theme(themed_site):
    assert theme_check(themed_site("gfm", drop=("mark",))) == [
        "build/site/_assets/page.css:0: [theme] does not hold the project theme"]


@pytest.mark.parametrize("fmt", sorted(HEADS))
def test_themed_page_with_google_fonts(themed_site, fmt):
    assert theme_check(themed_site(fmt, extra=GOOGLE)) == [
        "build/site/guide/index.html:0: [theme] page still loads Google Fonts"]


def test_google_fonts_are_fine_without_a_theme_font(themed_site):
    assert theme_check(themed_site("antora", extra=GOOGLE, fonts={}, pdf={})) == []


def test_missing_theme_font(themed_site):
    root = themed_site("mkdocs")
    (root / "build/site/assets/theme/fonts/Karla-VF.woff2").unlink()
    assert theme_check(root) == ["build/site:0: [theme] project theme file missing: fonts/Karla-VF.woff2"]


def test_no_theme_and_empty_theme_are_not_checked(themed_site):
    root = themed_site("antora", drop=("link", "files"), colors={}, fonts={}, stylesheets=[], pdf={})
    assert theme_check(root) == []
    shutil.rmtree(root / "theme")
    assert theme_check(root) == []


def test_theme_check_covers_the_internal_view(themed_site):
    root = themed_site("mkdocs")
    write(root, "build/site-internal/index.html", f"<head>{HEADS['mkdocs'][0]}</head>")
    assert theme_check(root) == []
    data = yaml.safe_load((root / "guide.yaml").read_text())
    data["internal"] = {"enabled": True}
    write(root, "guide.yaml", yaml.safe_dump(data))
    assert "build/site-internal/index.html:0: [theme] page does not load the project theme" in theme_check(root)
