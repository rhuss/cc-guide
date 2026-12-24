"""guide/toolkit/themepreview.py: the temporary copy and the pages it shows (specs/010-theme-packs, T029)."""
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

import guidecfg
import themepack
import themepreview
from conftest import FRONT_PAGE, commit_all, make_embedded_guide

REPO = Path(__file__).resolve().parents[2]
THEMES = REPO / "tests" / "fixtures" / "themes" / "plain"
REDIRECT = '<!doctype html><meta http-equiv="refresh" content="0; url=%s"><a href="%s">Start</a>'


@pytest.fixture
def stage(tmp_path):
    def make(fmt: str) -> Path:
        out = tmp_path / "stage"
        shutil.copytree(THEMES / "shared", out / "theme")
        shutil.copy(THEMES / fmt / "theme.yaml", out / "theme" / "theme.yaml")
        return out
    return make


def new_guide(tmp_path: Path, fmt: str, **extra) -> Path:
    """A freshly scaffolded guide as create has it before the sources are pinned."""
    root = tmp_path / "guide"
    subprocess.run(["bash", str(REPO / "guide/scripts/scaffold-project.sh"), "--format", fmt, "--title", "New", str(root)],
                   check=True, capture_output=True)
    (root / "guide.yaml").write_text(yaml.safe_dump({
        "schema": 1, "title": "New", "format": fmt,
        "personas": [{"id": "user", "title": "User", "start": "user/start"}], **extra}))
    return root


class Build:
    """Stands in for make and node: copies every page to build/site and records what it saw."""

    def __init__(self, print_status: int = 0, writes_image: bool = True, site_status: int = 0):
        self.print_status, self.writes_image, self.site_status = print_status, writes_image, site_status
        self.shots: list[str] = []
        self.guide: Path | None = None
        self.files: dict[str, str] = {}

    def __call__(self, command, cwd, env):
        if command == ["make", "site"]:
            self.guide = cwd
            self.files = {p.relative_to(cwd.parent).as_posix(): p.read_text(errors="replace")
                          for p in cwd.parent.rglob("*") if p.is_file() and ".git/" not in p.as_posix()}
            if self.site_status:
                return self.site_status, "\n".join(f"line {i}" for i in range(40))
            self._site(cwd)
        elif command == ["make", "print-pdf"]:
            if self.writes_image:
                Path(env["CC_GUIDE_TITLE_IMAGE"]).write_bytes(b"png")
            return self.print_status, "print-pdf: images failed to load: x.png"
        else:
            self.shots.append(Path(command[3]).relative_to((cwd / "build/site").resolve()).as_posix())
            Path(command[4]).write_bytes(b"png")
        return 0, ""

    def _site(self, cwd: Path) -> None:
        site = cwd / "build" / "site"
        adapter = guidecfg.load_adapter(cwd)
        for page in guidecfg.pages(cwd, adapter, "shareable"):
            if cwd / adapter.content_root in page.parents:
                target = site / themepreview.built_page(cwd, adapter, page)[0]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("<p>page</p>")
        start = {"antora": "guide/index.html", "mkdocs": None, "gfm": "README.html"}[adapter.format]
        if start:
            (site / "index.html").write_text(REDIRECT % (start, start))


def snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file() and not p.is_symlink()}


START = {"antora": "guide/index.html", "mkdocs": "index.html", "gfm": "README.html"}
PAGE_DIR = {"antora": "content/modules/ROOT/pages", "mkdocs": "docs", "gfm": "docs"}


@pytest.mark.parametrize("fmt", sorted(START))
def test_a_guide_without_pages_shows_the_sample(tmp_path, stage, fmt):
    root, build = new_guide(tmp_path, fmt), Build()
    before = snapshot(root)
    images = themepreview.preview(root, stage(fmt), tmp_path / "out", run=build)
    assert [p.name for p in images] == ["start.png", "content.png", "pdf-title.png"] and all(p.is_file() for p in images)
    sample = "guide/theme-sample.html" if fmt == "antora" else "theme-sample.html"
    assert build.shots == [START[fmt], sample]
    nav = {"antora": "guide/content/modules/ROOT/nav.adoc", "mkdocs": "guide/mkdocs.yml", "gfm": "guide/docs/SUMMARY.md"}
    assert "theme-sample" in build.files[nav[fmt]] and "guide/baseline.yaml" in build.files
    assert build.files["guide/theme/theme.yaml"] == (THEMES / fmt / "theme.yaml").read_text()
    assert snapshot(root) == before and not build.guide.exists()


@pytest.mark.parametrize("fmt", sorted(START))
def test_the_start_page_of_a_persona_is_the_content_page(tmp_path, stage, fmt):
    root, build = new_guide(tmp_path, fmt, internal={"enabled": True}), Build()
    suffix = ".adoc" if fmt == "antora" else ".md"
    for name in ("admin/a", "user/start"):
        page = root / PAGE_DIR[fmt] / f"{name}{suffix}"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text("text\n")
    themepreview.preview(root, stage(fmt), tmp_path / "out", run=build)
    prefix = "guide/" if fmt == "antora" else ""
    assert build.shots == [START[fmt], f"{prefix}user/start.html"]
    assert not any("theme-sample." in name and "tools/" not in name for name in build.files)


def test_the_first_page_without_a_persona_page_and_never_an_internal_one(tmp_path, stage):
    root, build = new_guide(tmp_path, "mkdocs", internal={"enabled": True}), Build()
    (root / "docs" / "internal").mkdir(exist_ok=True)
    (root / "docs" / "internal" / "a.md").write_text("secret\n")
    themepreview.preview(root, stage("mkdocs"), tmp_path / "out", run=build)
    assert build.shots[1] == "theme-sample.html"
    (root / "docs" / "zz.md").write_text("text\n")
    themepreview.preview(root, tmp_path / "stage", tmp_path / "out", run=build)
    assert build.shots[3] == "zz.html"


def test_an_antora_module_page(tmp_path):
    root = new_guide(tmp_path, "antora")
    adapter = guidecfg.load_adapter(root)
    page = root / "content/modules/ops/pages/x/y.adoc"
    assert themepreview.built_page(root, adapter, page) == [
        Path("guide/ops/x/y.html"), Path("guide/ops/x/y/index.html")]
    antora = root / "content" / "antora.yml"
    antora.write_text(antora.read_text().replace("version: ~", "version: '1.2'"))
    assert themepreview.built_page(root, adapter, page)[0] == Path("guide/1.2/ops/x/y.html")


def test_a_mkdocs_nav_with_tags_and_following_keys(tmp_path):
    path = tmp_path / "mkdocs.yml"
    path.write_text("site_name: !ENV [X, y]\nnav:\n    - index.md\n    - Admin:\n        - a.md\n\n# end\nstrict: true\n")
    themepreview._add_mkdocs_nav(path, "s.md")
    assert path.read_text() == ("site_name: !ENV [X, y]\nnav:\n    - index.md\n    - Admin:\n        - a.md\n"
                                "    - s.md\n\n# end\nstrict: true\n")
    path.write_text("site_name: x\n")
    themepreview._add_mkdocs_nav(path, "s.md")
    assert path.read_text() == "site_name: x\n"


def test_migrated_branding_settings_are_gone_in_the_copy(tmp_path, stage):
    root = new_guide(tmp_path, "antora", branding={"wordmark": "G", "theme": "neutral", "color": "#112233"})
    build = Build()
    themepreview.preview(root, stage("antora"), tmp_path / "out", run=build)
    assert yaml.safe_load(build.files["guide/guide.yaml"])["branding"] == {"wordmark": "G"}


def test_a_gfm_guide_without_the_hook_is_previewed_with_it(tmp_path, stage):
    root, build = new_guide(tmp_path, "gfm"), Build()
    script = root / "pandoc" / "render.sh"
    text = script.read_text()
    script.write_text(text[:text.index("# The project theme")] + 'echo "rendered $out"\n')
    before = snapshot(root)
    themepreview.preview(root, stage("gfm"), tmp_path / "out", run=build)
    assert build.files["guide/pandoc/render.sh"].endswith('theme.py apply-gfm "$out"\necho "rendered $out"\n')
    assert snapshot(root) == before


# --- a stage with decisions of the author ---------------------------------------------------------


@pytest.fixture
def updated(tmp_path):
    """A guide with the neutral pack, an edited theme.yaml, and a stage that drops its fonts."""
    root = new_guide(tmp_path, "mkdocs")
    themepack.apply(themepack.stage(root, "neutral", tmp_path / "s").dir)
    path = root / "theme" / "theme.yaml"
    path.write_text(path.read_text().replace("#0066cc", "#0a7d5c"))
    return root, themepack.stage(root, "base", tmp_path / "s").dir


def previewed(root: Path, stage: Path, tmp_path: Path, **decisions) -> dict[str, str]:
    build = Build()
    themepreview.preview(root, stage, tmp_path / "out", run=build, **decisions)
    return {name.removeprefix("guide/theme/"): text for name, text in build.files.items() if name.startswith("guide/theme/")}


def test_the_preview_shows_what_apply_writes(updated, tmp_path):
    root, stage = updated
    before = snapshot(root)
    kept = previewed(root, stage, tmp_path, keep={"theme.yaml"})
    assert "#0a7d5c" in kept["theme.yaml"] and "fonts/RedHatText-VF.woff2" in kept and snapshot(root) == before
    themepack.apply(stage, keep={"theme.yaml"})
    assert sorted(kept) == sorted(snapshot(root / "theme")) and kept["theme.yaml"] == (root / "theme/theme.yaml").read_text()


def test_the_preview_of_a_taken_file(updated, tmp_path):
    root, stage = updated
    assert list(previewed(root, stage, tmp_path, take={"theme.yaml"})) == ["theme.yaml"]


def test_the_preview_asks_for_the_decisions_first(updated, tmp_path):
    root, stage = updated
    with pytest.raises(themepreview.PreviewError, match="theme.yaml: changed since it was adopted; choose --keep"):
        themepreview.preview(root, stage, tmp_path / "out", run=Build())


def test_the_preview_refuses_the_stage_of_another_guide(updated, tmp_path):
    _, stage = updated
    other = new_guide(tmp_path / "other", "mkdocs")
    with pytest.raises(themepreview.PreviewError, match="was staged for"):
        themepreview.preview(other, stage, tmp_path / "out", run=Build(), take={"theme.yaml"})


def test_the_decisions_on_the_command_line(updated, tmp_path, monkeypatch):
    root, stage = updated
    seen = {}
    monkeypatch.setattr(themepreview, "preview", lambda *args, **kw: seen.update(kw) or [])
    assert themepreview.main(["--root", str(root), "--stage", str(stage), "--out", str(tmp_path / "o"),
                              "--keep", "theme.yaml", "--take", "a.css", "--take", "b.css"]) == 0
    assert seen == {"keep": {"theme.yaml"}, "take": {"a.css", "b.css"}}


# --- embedded guides ---------------------------------------------------------------------------


@pytest.fixture
def embedded(mini_host):
    host, commit = mini_host
    root = make_embedded_guide(host, commit, front_page=FRONT_PAGE + "\n![Logo](images/logo.png)\n")
    (host / "images").mkdir()
    (host / "images" / "logo.png").write_bytes(b"png")
    subprocess.run(["rsync", "-a", str(REPO / "guide/toolkit") + "/", str(root / "tools/guide") + "/"], check=True)
    commit_all(host, "Add the guide")
    return host, root


def test_an_embedded_guide_is_copied_with_its_host(embedded, tmp_path, stage):
    host, root = embedded
    (host / "USAGE.md").unlink()                                # deleted in the working tree
    (root / "docs" / "new.md").write_text("# New\n")            # not committed yet
    (root / "build").mkdir()
    (root / "build" / "old.html").write_text("")
    before, status = snapshot(host), subprocess.run(["git", "-C", str(host), "status", "--porcelain"],
                                                    capture_output=True, text=True).stdout
    build = Build()
    themepreview.preview(root, stage("gfm"), tmp_path / "out", run=build)
    assert build.guide.name == "guide" and build.shots[1] == "admin/install.html"
    names = {name.removeprefix("host/") for name in build.files}
    assert {"README.md", "images/logo.png", "guide/docs/new.md", "guide/theme/theme.yaml"} <= names
    assert "USAGE.md" not in names and "guide/build/old.html" not in names
    assert snapshot(host) == before and status == subprocess.run(
        ["git", "-C", str(host), "status", "--porcelain"], capture_output=True, text=True).stdout


def test_an_embedded_guide_without_a_front_page_yet(embedded, tmp_path, stage):
    host, root = embedded
    (host / "README.md").unlink()
    build = Build()
    themepreview.preview(root, stage("gfm"), tmp_path / "out", run=build)
    assert any(name.endswith("README.md") and "goes here" in text for name, text in build.files.items())
    assert not (host / "README.md").exists()


# --- failures ------------------------------------------------------------------------------------


def test_a_failed_build_shows_its_last_lines_and_leaves_no_copy(tmp_path, stage):
    root, build = new_guide(tmp_path, "mkdocs"), Build(site_status=2)
    before = snapshot(root)
    with pytest.raises(themepreview.PreviewError) as err:
        themepreview.preview(root, stage("mkdocs"), tmp_path / "out", run=build)
    lines = str(err.value).splitlines()
    assert lines[0] == "make site failed in the temporary copy:" and lines[1:] == [f"line {i}" for i in range(25, 40)]
    assert not build.guide.exists() and snapshot(root) == before


def test_a_failed_print_counts_when_the_title_page_exists(tmp_path, stage):
    root = new_guide(tmp_path, "gfm")
    assert len(themepreview.preview(root, stage("gfm"), tmp_path / "out", run=Build(print_status=1))) == 3
    build = Build(print_status=1, writes_image=False)
    with pytest.raises(themepreview.PreviewError, match=r"wrote no title page \(exit status 1\):\nprint-pdf: images failed"):
        themepreview.preview(root, tmp_path / "stage", tmp_path / "out", run=build)
    assert not build.guide.exists()


def test_git_variables_of_the_caller_do_not_reach_the_copy(tmp_path, stage, monkeypatch):
    other = tmp_path / "other"
    other.mkdir()
    subprocess.run(["git", "init", "--quiet", str(other)], check=True)
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    monkeypatch.setenv("GIT_INDEX_FILE", str(other / ".git" / "index"))
    before = snapshot(other)
    themepreview.preview(new_guide(tmp_path, "gfm"), stage("gfm"), tmp_path / "out", run=Build())
    assert snapshot(other) == before


def test_git_variables_of_the_host_repository(embedded, tmp_path, stage, monkeypatch):
    host, root = embedded
    monkeypatch.setenv("GIT_DIR", str(host / ".git"))       # as in one of its hooks
    build = Build()
    themepreview.preview(root, stage("gfm"), tmp_path / "out", run=build)
    assert build.shots and os.environ["GIT_DIR"] == str(host / ".git")


def test_a_linked_file_of_the_guide_is_not_written_through(tmp_path, stage):
    root, build = new_guide(tmp_path, "gfm"), Build()
    shared = tmp_path / "shared.yaml"
    (root / "guide.yaml").rename(shared)
    shared.write_text("# kept by the author\n" + shared.read_text())
    (root / "guide.yaml").symlink_to(shared)
    before = shared.read_bytes()
    themepreview.preview(root, stage("gfm"), tmp_path / "out", run=build)
    assert shared.read_bytes() == before and "guide/guide.yaml" in build.files


def test_a_linked_directory_the_preview_would_write_to_is_refused(tmp_path, stage):
    root = new_guide(tmp_path, "gfm")
    (root / "docs").rename(tmp_path / "docs")
    (root / "docs").symlink_to(tmp_path / "docs")
    before = snapshot(tmp_path / "docs")
    with pytest.raises(themepreview.PreviewError, match="docs is a link out of the guide"):
        themepreview.preview(root, stage("gfm"), tmp_path / "out", run=Build())
    assert snapshot(tmp_path / "docs") == before
    with pytest.raises(themepreview.PreviewError, match="docs/new is a link out of the guide"):
        themepreview._write(root, root / "docs" / "new" / "a.md", "")
    assert not (tmp_path / "docs" / "new").exists()


def test_dependencies_and_worktrees_below_the_guide_are_not_copied(tmp_path, stage):
    root, build = new_guide(tmp_path, "gfm"), Build()
    for rel in ("tools/x/node_modules/a.txt", ".venv/b.txt", ".claude/worktrees/w/c.txt"):
        (root / rel).parent.mkdir(parents=True)
        (root / rel).write_text("")
    themepreview.preview(root, stage("gfm"), tmp_path / "out", run=build)
    assert not [name for name in build.files if name.endswith(("a.txt", "b.txt", "c.txt"))]


def test_an_antora_page_with_an_indexified_url(tmp_path):
    root = new_guide(tmp_path, "antora")
    page = root / "content/modules/ROOT/pages/user/start.adoc"
    assert [p.as_posix() for p in themepreview.built_page(root, guidecfg.load_adapter(root), page)] == [
        "guide/user/start.html", "guide/user/start/index.html"]


def test_a_command_that_hangs_ends_with_its_children(tmp_path, monkeypatch):
    monkeypatch.setattr(themepreview, "COMMAND_SECONDS", 1)
    status, output = themepreview._run(["bash", "-c", "echo begin; sleep 30 & echo $! > pid; wait"], tmp_path, {})
    assert status == 124 and "begin" in output and "no result after 1 s" in output
    assert gone(int((tmp_path / "pid").read_text()))


def test_a_child_that_left_the_group_does_not_hold_the_deadline(tmp_path, monkeypatch):
    monkeypatch.setattr(themepreview, "COMMAND_SECONDS", 1)
    monkeypatch.setattr(themepreview, "DRAIN_SECONDS", 1)
    child = "import os, time; os.setsid(); time.sleep(12)"
    start = time.monotonic()
    status, output = themepreview._run(["bash", "-c", f"echo begin; {sys.executable} -c '{child}' & wait"], tmp_path, {})
    assert status == 124 and "begin" in output and time.monotonic() - start < 8


def gone(pid: int) -> bool:
    for _ in range(50):
        if subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()[:1] in ("", "Z"):
            return True
        time.sleep(0.1)
    return False


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGHUP])
def test_a_terminated_preview_leaves_no_copy_and_no_build(tmp_path, stage, number):
    root, tmp, bin_dir = new_guide(tmp_path, "gfm"), tmp_path / "tmp", tmp_path / "bin"
    tmp.mkdir(), bin_dir.mkdir()
    (bin_dir / "make").write_text(f"#!/bin/bash\necho $$ > {tmp_path}/pid\nsleep 30\n")
    (bin_dir / "make").chmod(0o755)
    proc = subprocess.Popen(
        [sys.executable, str(REPO / "guide/toolkit/themepreview.py"), "--root", str(root), "--stage", str(stage("gfm")),
         "--out", str(tmp_path / "out")], env={**os.environ, "TMPDIR": str(tmp), "PATH": f"{bin_dir}:{os.environ['PATH']}"})
    for _ in range(200):
        if (tmp_path / "pid").is_file() and (tmp_path / "pid").read_text().strip():
            break
        time.sleep(0.1)
    proc.send_signal(number)
    assert proc.wait(20) == 128 + number
    assert list(tmp.glob("guide-preview-*")) == [] and gone(int((tmp_path / "pid").read_text()))


def test_a_second_signal_does_not_stop_the_cleanup(tmp_path):
    script = ("import os, signal, sys, tempfile, theme\n"
              "theme.exit_on_signals()\n"
              "class Slow(tempfile.TemporaryDirectory):\n"
              "    def __exit__(self, *args):\n"
              "        os.kill(os.getpid(), signal.SIGTERM)\n"
              "        super().__exit__(*args)\n"
              f"with Slow(dir={str(tmp_path)!r}):\n"
              "    os.kill(os.getpid(), signal.SIGHUP)\n"
              "    signal.pause()\n")
    proc = subprocess.run([sys.executable, "-c", script], env={**os.environ, "PYTHONPATH": str(REPO / "guide/toolkit")})
    assert proc.returncode == 128 + signal.SIGHUP and list(tmp_path.iterdir()) == []


def test_a_theme_file_the_author_deleted_and_keeps_that_way(tmp_path):
    root = new_guide(tmp_path, "gfm")
    themepack.apply(themepack.stage(root, "neutral", tmp_path / "first").dir)
    (root / "theme" / "theme.yaml").unlink()
    staged = themepack.stage(root, "neutral", tmp_path / "second")
    with pytest.raises(themepreview.PreviewError, match="theme.yaml"):
        themepreview.preview(root, staged.dir, tmp_path / "out", run=Build(), keep={"theme.yaml"})


def test_a_render_script_with_other_bytes_than_utf8(tmp_path, stage):
    root, build = new_guide(tmp_path, "gfm"), Build()
    script = root / "pandoc" / "render.sh"
    script.write_bytes(b"# caf\xe9\n" + script.read_bytes().replace(b"theme.py", b"other.py"))
    themepreview.preview(root, stage("gfm"), tmp_path / "out", run=build)
    assert "theme.py apply-gfm" in build.files["guide/pandoc/render.sh"]


def test_cli_errors(tmp_path, capsys):
    root = new_guide(tmp_path, "gfm")
    assert themepreview.main(["--root", str(root), "--stage", str(tmp_path), "--out", str(tmp_path / "out")]) == 1
    assert "stage a pack first" in capsys.readouterr().err
    assert themepreview.main(["--root", str(root), "--stage", str(tmp_path), "--out", str(root / "out")]) == 1
    assert "must go outside the guide project" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["antora.adoc", "mkdocs.md", "gfm.md"])
def test_sample_pages_show_the_elements_a_theme_colors(name):
    text = (REPO / "guide" / "toolkit" / "theme-sample" / name).read_text()
    marks = {"antora.adoc": ("== ", "=== ", "xref:", "|===", "[source,", "[NOTE]"),
             "mkdocs.md": ("## ", "### ", "](", "|---|", "```", "!!! note"),
             "gfm.md": ("## ", "### ", "](", "|---|", "```", "> [!NOTE]")}
    assert all(mark in text for mark in marks[name])
