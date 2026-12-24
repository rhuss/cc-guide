#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Show what a staged theme looks like, before it is written into the guide.

  uv run tools/guide/themepreview.py --root GUIDE --stage DIR --out DIR [--keep PATH]... [--take PATH]...

Builds a temporary copy of the guide with the theme of the stage (themepack.py stage) and
writes three images into the --out directory: start.png (the start page), content.png (one content page,
or the sample page tools/guide/theme-sample/<format> when the guide has none), and
pdf-title.png (the title page of the PDF). The guide itself is only read: the copy is a
git repository of its own, because Antora reads pages from git, and it is removed at the
end, also after a failure (specs/010-theme-packs FR-028, research R15).

An update of a pack needs a decision for every theme file the author changed. --keep and
--take are the ones `themepack.py apply` gets, and the images show the theme it would write.

An embedded guide is copied with the files of its host repository, since its front page and
images live outside the guide directory. What a guide in the middle of create still lacks
(baseline.yaml, the front page) gets a placeholder in the copy.

Exit status: 0 the images are written; 1 the build or a screenshot failed; 2 usage.
"""
from __future__ import annotations

import argparse
import contextlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, Iterator

import yaml

sys.dont_write_bytecode = True      # not even a __pycache__ in the guide's tools/guide/

import guidecfg  # noqa: E402
import theme as project_theme  # noqa: E402
import themepack  # noqa: E402

HERE = Path(__file__).resolve().parent
SAMPLES = {"antora": "theme-sample.adoc", "mkdocs": "theme-sample.md", "gfm": "theme-sample.md"}
SAMPLE_TITLE = "Theme sample"
SKIP = ("build", "dist", ".git", ".guide", ".claude", "node_modules")
SKIP_ANYWHERE = ("node_modules", ".venv")       # large, and no part of a guide
COMMAND_SECONDS = 1200          # npm install, a build, or a print that takes longer hangs
# What git sets for its hooks: with these, git -C would still work on the caller's repository.
GIT_VARIABLES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
                 "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE", "GIT_PREFIX")
DRAIN_SECONDS = 5               # for the last output of a command that was stopped
START_PAGES = ("index", "README", "SUMMARY")
REFRESH_RE = re.compile(r'<meta\b[^>]*http-equiv="refresh"[^>]*\burl=([^"\s>]+)', re.I)
TAIL = 15                       # lines of a failed command that are shown

# run(command, directory, extra environment) -> (exit status, output)
Runner = Callable[[list[str], Path, dict[str, str]], "tuple[int, str]"]


class PreviewError(Exception):
    """The preview could not be made; the message ends with the build's last lines."""


def _environment() -> dict[str, str]:
    """The environment for commands that work on the copy."""
    return {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS", *GIT_VARIABLES)}


@contextlib.contextmanager
def _without_git_variables() -> Iterator[None]:
    """The same for the git calls of guidecfg.py, which look for the host repository."""
    saved = {name: os.environ.pop(name) for name in GIT_VARIABLES if name in os.environ}
    try:
        yield
    finally:
        os.environ.update(saved)


def _run(command: list[str], cwd: Path, env: dict[str, str]) -> tuple[int, str]:
    """Run a command in a process group of its own, so that nothing it started is left when
    it takes too long or this script is stopped."""
    try:
        proc = subprocess.Popen(command, cwd=cwd, env={**_environment(), **env}, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
    except OSError as err:
        return 127, str(err)
    try:
        output, _ = proc.communicate(timeout=COMMAND_SECONDS)
    except subprocess.TimeoutExpired:
        _kill(proc)
        try:
            output, _ = proc.communicate(timeout=DRAIN_SECONDS)
        except subprocess.TimeoutExpired as err:        # a child in a group of its own holds the pipe
            output = (err.output or b"").decode(errors="replace")
        return 124, f"{output}\n{command[0]}: no result after {COMMAND_SECONDS} s"
    except BaseException:
        _kill(proc)
        proc.wait()
        raise
    return proc.returncode, output


def _kill(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass                            # already gone


def _tail(output: str) -> str:
    return "\n".join(output.strip().splitlines()[-TAIL:])


# --- the temporary copy ----------------------------------------------------------------------


def _write(top: Path, path: Path, text: str) -> None:
    """Write a file of the copy. A link in it may still lead to the author's files: a linked
    file is replaced, and a linked directory that leaves top is refused."""
    if not path.parent.resolve().is_relative_to(top.resolve()):
        raise PreviewError(f"{os.path.relpath(path.parent, top)} is a link out of the guide; the preview cannot add to it")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        path.unlink()
    path.write_text(text, errors="surrogateescape")


def _copy_file(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest, follow_symlinks=False)


def copy_guide(root: Path, dest: Path) -> tuple[Path, Path]:
    """Copy the guide into dest; returns (top of the copied tree, the guide in it)."""
    top = guidecfg.host_toplevel(root)
    if guidecfg.embedded_front_page(root) is None or top is None:
        guide = dest / "guide"
        shutil.copytree(root, guide, symlinks=True,
                        ignore=lambda folder, names: [n for n in names if n in SKIP_ANYWHERE
                                                      or Path(folder) == root and n in SKIP])
        return guide, guide
    top = top.resolve()
    prefix = root.resolve().relative_to(top)
    listed = subprocess.run(["git", "-C", str(top), "ls-files", "-co", "--exclude-standard", "-z"], check=True,
                            capture_output=True, env=_environment()).stdout
    host = dest / "host"
    for raw in filter(None, listed.split(b"\0")):
        rel = Path(os.fsdecode(raw))
        src = top / rel
        inside = rel.relative_to(prefix).parts if rel.is_relative_to(prefix) else ()
        # Deleted in the working tree, a submodule, or build output of the guide.
        if not (src.is_file() or src.is_symlink()) or (inside and inside[0] in SKIP):
            continue
        _copy_file(src, host / rel)
    return host, host / prefix


def _placeholders(guide: Path, top: Path | None = None) -> None:
    """What create has not written yet when it asks about a drafted theme. The front page of
    an embedded guide lies outside it, in the copied host repository (top)."""
    if not (guide / "baseline.yaml").is_file():
        _write(guide, guide / "baseline.yaml", yaml.safe_dump({"captured": "2026-01-01", "sources": [
            {"id": "sample", "repo": "https://example.com/sample", "commit": "0" * 40}]}))
    front = guidecfg.embedded_front_page(guide)
    if front is not None and not front.is_file():
        _write(top or guide, front, f"# {guidecfg.load_guide(guide).title}\n\nThe front page of the guide goes here.\n")


def _decided_files(root: Path, stage: Path, keep: set[str], take: set[str]) -> dict[str, bytes] | None:
    """The theme files `apply` would write with these decisions; None for a bare theme
    directory without a stage.json."""
    if not (stage / themepack.STAGE_FILE).is_file():
        return None
    try:
        merged = themepack.merge(stage, keep, take)
    except themepack.PackError as err:
        raise PreviewError(str(err)) from err
    if merged.stage.root != root:
        raise PreviewError(f"{stage} was staged for {merged.stage.root}")
    if "theme.yaml" not in merged.files:
        raise PreviewError("with these decisions the guide has no theme/theme.yaml, and apply refuses them; take the pack's")
    return merged.files


def place_theme(guide: Path, stage: Path, files: dict[str, bytes] | None = None) -> None:
    """Put the staged theme (or files, the merged one) into the copy. The settings a migration
    removes must go here too, because a theme together with branding.theme or branding.color
    fails validation."""
    staged = Path(stage) / project_theme.THEME_DIR
    if not (staged / "theme.yaml").is_file():
        raise PreviewError(f"{staged / 'theme.yaml'} not found; stage a pack first")
    if (guide / project_theme.THEME_DIR).is_symlink():
        (guide / project_theme.THEME_DIR).unlink()
    shutil.rmtree(guide / project_theme.THEME_DIR, ignore_errors=True)
    if files is None:
        shutil.copytree(staged, guide / project_theme.THEME_DIR)
    else:
        themepack._write_files(files, guide / project_theme.THEME_DIR)
    path = guide / "guide.yaml"
    data = yaml.safe_load(path.read_text()) or {}
    data.pop("theme", None)
    if isinstance(data.get("branding"), dict):
        data["branding"] = {k: v for k, v in data["branding"].items() if k not in ("theme", "color")}
    _write(guide, path, yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
    script = guide / project_theme.HOOK_FILE
    if data.get("format") == "gfm" and script.is_file() and not project_theme.HOOK_RE.search(script.read_text(errors="surrogateescape")):
        lines = script.read_text(errors="surrogateescape").rstrip("\n").split("\n")     # evolve asks the author for the real one
        lines.insert(len(lines) - 1, 'uv run --quiet tools/guide/theme.py apply-gfm "$out"')
        mode = script.stat().st_mode
        _write(guide, script, "\n".join(lines) + "\n")
        script.chmod(mode)


# --- pages ------------------------------------------------------------------------------------


def _antora_component(guide: Path) -> tuple[str, dict]:
    data = yaml.safe_load((guide / "content" / "antora.yml").read_text()) or {}
    version = data.get("version")
    return str(data.get("name")) + (f"/{version}" if version not in (None, "") else ""), data


def built_page(guide: Path, adapter: guidecfg.Adapter, page: Path) -> list[Path]:
    """Where the built page of a source page may be, relative to build/site."""
    rel = page.relative_to(guide / adapter.content_root)
    if adapter.format == "antora":                  # modules/<module>/pages/<path>.adoc
        module, inner = rel.parts[1], Path(*rel.parts[3:]).with_suffix(".html")
        base = Path(_antora_component(guide)[0])
        built = base / inner if module == "ROOT" else base / module / inner
        return [built, built.with_suffix("") / "index.html"]        # html_extension_style: indexify
    return [rel.with_suffix(".html"), rel.with_suffix("") / "index.html"]


def content_page(guide: Path, adapter: guidecfg.Adapter) -> Path | None:
    """The content page to show: the start page of the first persona that has one, else the
    first shareable page; never the start page of the guide, and never an internal page."""
    root = guide / adapter.content_root
    pages = [p for p in guidecfg.pages(guide, adapter, "shareable")
             if root in p.parents and not (p.stem in START_PAGES and p.parent in (root, root / "modules/ROOT/pages"))]
    base = root / "modules" / "ROOT" / "pages" if adapter.format == "antora" else root
    for persona in guidecfg.load_guide(guide).personas:
        for page in pages:
            if page.with_suffix("") == base / persona.start:
                return page
    return pages[0] if pages else None


def _append_nav(guide: Path, path: Path, line: str) -> None:
    _write(guide, path, path.read_text().rstrip("\n") + "\n" + line + "\n")


def add_sample(guide: Path, adapter: guidecfg.Adapter) -> Path:
    """Add the sample page of the format to the copy and to its navigation."""
    fmt, root = adapter.format, guide / adapter.content_root
    source = next(p for p in sorted((HERE / "theme-sample").iterdir()) if p.stem == fmt)
    if fmt == "antora":
        page = root / "modules" / "ROOT" / "pages" / SAMPLES[fmt]
        nav = next((root / rel for rel in _antora_component(guide)[1].get("nav") or []), None)
        if nav is not None and nav.is_file():
            _append_nav(guide, nav, f"\n* {SAMPLE_TITLE}\n** xref:ROOT:{SAMPLES[fmt]}[{SAMPLE_TITLE}]")
    else:
        page = root / SAMPLES[fmt]
        if fmt == "gfm":                            # SUMMARY.md is the order the PDF is assembled in
            _append_nav(guide, root / "SUMMARY.md", f"- [{SAMPLE_TITLE}]({SAMPLES[fmt]})")
        else:
            _add_mkdocs_nav(guide / "mkdocs.yml", SAMPLES[fmt])
    _write(guide, page, source.read_text())
    return page


def _add_mkdocs_nav(path: Path, name: str) -> None:
    """Append a page to the nav list of mkdocs.yml as text: the file may hold tags only
    MkDocs can load. Without a nav, MkDocs lists every page itself."""
    lines = path.read_text().splitlines()
    start = next((i for i, line in enumerate(lines) if re.match(r"nav:\s*(#.*)?$", line)), None)
    if start is None:
        return
    end, indent = start + 1, None
    for i in range(start + 1, len(lines)):
        if not lines[i].strip() or lines[i].startswith("#"):
            continue
        if not lines[i].startswith((" ", "-")):
            break
        item = re.match(r"( *)- ", lines[i])
        if item and indent is None:
            indent = item.group(1)
        end = i + 1
    indent = "  " if indent is None else indent
    lines.insert(end, f"{indent}- {name}")
    _write(path.parent, path, "\n".join(lines) + "\n")


def _start_page(site: Path) -> Path:
    """The page build/site/index.html leads to (Antora and gfm guides start with a redirect)."""
    page = site / "index.html"
    for _ in range(3):
        found = REFRESH_RE.search(page.read_text(errors="replace")) if page.is_file() else None
        if not found:
            break
        page = (page.parent / found.group(1).split("#")[0]).resolve()
    if not page.is_file():
        raise PreviewError(f"the build has no start page ({page})")
    return page


# --- the preview --------------------------------------------------------------------------------


def _git(top: Path, *args: str) -> None:
    """git in the copy, independent of the author's settings (identity, signing, hooks, ignores)."""
    git = ["git", "-C", str(top), "-c", "user.name=cc-guide preview", "-c", "user.email=preview@example.com",
           "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "-c", "core.excludesFile=/dev/null"]
    proc = subprocess.run([*git, *args], capture_output=True, text=True, env=_environment())
    if proc.returncode:
        raise PreviewError(f"git {args[0]} in the temporary copy failed:\n{_tail(proc.stderr)}")


def preview(root: Path, stage: Path, out: Path, run: Runner = _run, keep: set[str] = frozenset(),
            take: set[str] = frozenset()) -> list[Path]:
    """Write start.png, content.png, and pdf-title.png into out. keep and take are the
    author's decisions about changed files, as for themepack.apply. Raises PreviewError."""
    root, stage, out = Path(root).resolve(), Path(stage).resolve(), Path(out).resolve()
    if out == root or root in out.parents:
        raise PreviewError(f"{out}: the images must go outside the guide project")
    files = _decided_files(root, stage, keep, take)
    images = [out / name for name in ("start.png", "content.png", "pdf-title.png")]
    with _without_git_variables(), tempfile.TemporaryDirectory(prefix="guide-preview-") as tmp:
        top, guide = copy_guide(root, Path(tmp).resolve())
        _git(top, "init", "--quiet", "-b", "main")      # an embedded guide must be in a repository
        place_theme(guide, stage, files)
        _placeholders(guide, top)
        adapter = guidecfg.load_adapter(guide)
        page = content_page(guide, adapter) or add_sample(guide, adapter)
        if (root / "node_modules").is_dir():
            (guide / "node_modules").symlink_to((root / "node_modules").resolve())
        _git(top, "add", "-A")
        _git(top, "commit", "--quiet", "--allow-empty", "-m", "Preview")
        out.mkdir(parents=True, exist_ok=True)
        for image in images:
            image.unlink(missing_ok=True)

        status, output = run(["make", "site"], guide, {})
        if status:
            raise PreviewError(f"make site failed in the temporary copy:\n{_tail(output)}")
        site = guide / "build" / "site"
        built = next((site / rel for rel in built_page(guide, adapter, page) if (site / rel).is_file()), None)
        if built is None:
            raise PreviewError(f"the build has no page for {page.relative_to(guide)}")
        # A print that fails after the title page is fine: the image is all that is needed here.
        status, output = run(["make", "print-pdf"], guide, {"CC_GUIDE_TITLE_IMAGE": str(images[2])})
        if not images[2].is_file():
            raise PreviewError(f"make print-pdf wrote no title page (exit status {status}):\n{_tail(output)}")
        for source, image in ((_start_page(site), images[0]), (built, images[1])):
            status, output = run(["node", "tools/guide/shoot.mjs", "page", str(source), str(image)], guide, {})
            if not image.is_file():
                raise PreviewError(f"no screenshot of {source.relative_to(site)}:\n{_tail(output)}")
    return images


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Images of a guide with a staged theme")
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--keep", action="append", default=[], metavar="PATH", help="a changed theme file that stays")
    parser.add_argument("--take", action="append", default=[], metavar="PATH", help="a changed theme file the pack replaces")
    args = parser.parse_args(argv)
    project_theme.exit_on_signals()     # so that the copy goes, too
    try:
        for image in preview(args.root, args.stage, args.out, keep=set(args.keep), take=set(args.take)):
            print(image)
    except (PreviewError, guidecfg.ConfigError) as err:
        print(f"theme preview: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
