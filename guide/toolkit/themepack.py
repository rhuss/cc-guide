#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Theme packs: list them, adopt one into a guide's project theme, check and publish them.

A theme pack is a directory with a manifest (pack.yaml), a backend-neutral design intent
(intent.yaml), optional ready-made variants per backend, fonts with licenses, and previews
(specs/010-theme-packs, contracts/pack-format.md). The built-in packs `base` and `neutral`
ship with the plugin in ../themes/; all others come from the latest release of the central
catalog, or from the catalog CC_GUIDE_THEME_CATALOG names (an https URL or a directory).

Run this script from the plugin, not from a guide project: the built-in packs live there.
Adoption is stage, show, apply: `stage` writes the proposal into a directory outside the
guide, `diff` shows what would change, and only `apply` writes into the guide. A pack is
untrusted data; its files must match the checksums of the catalog index and pass the same
checks as a hand-written theme.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

import theme as project_theme
from theme import AdapterTheme, Gap, Pairs, Theme

HERE = Path(__file__).resolve().parent
THEMES_DIR = HERE.parent / "themes"             # the built-in packs
ADAPTERS_DIR = HERE.parent / "adapters"
BUILTIN = ("base", "neutral")                   # reserved names, listed in this order
FORMATS = ("antora", "mkdocs", "gfm")

MANIFEST, INTENT, INDEX = "pack.yaml", "intent.yaml", "index.json"
MANIFEST_KEYS = ("schema", "name", "title", "description", "version", "author", "license", "backends")
BACKEND_KEYS = ("contract", "variant", "preview")
VARIANTS = ("native", "mapped", "drafted")
NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{1,39}")
VERSION_RE = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
DESCRIPTION_MAX = 120
MAX_BYTES = 20_000_000                          # a pack, packed and unpacked
CATALOG_ENV = "CC_GUIDE_THEME_CATALOG"
CATALOG_URL = "https://github.com/rhuss/cc-guide-themes/releases/latest/download"
PREVIEW_BYTES = 2_000_000                       # one preview image
PREVIEWS_SECONDS = 10                           # for all previews of a listing together
OPEN_SECONDS, READ_SECONDS = 4.5, 30            # until a catalog answers (5 s with the start of uv), and in total


class PackError(Exception):
    """A pack, a catalog, or a guide that cannot be used; code is the exit status (1, or 3
    when a native variant was made for another adapter contract)."""

    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


def _lines(problems: Pairs) -> str:
    return "\n".join(f"{loc}: {msg}" for loc, msg in problems)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --- packs -------------------------------------------------------------------------


@dataclass
class Backend:
    contract: int
    variant: str                    # native, mapped, or drafted
    preview: str


@dataclass
class Manifest:
    name: str
    title: str
    description: str
    version: str
    author: str
    license: str
    backends: dict[str, Backend]


@dataclass
class Pack:
    path: Path
    manifest: Manifest
    intent: dict | None             # theme.parse_intent; None for the built-in base
    raw: dict = field(default_factory=dict)     # {"manifest": ..., "intent": ...} as in the index


def parse_manifest(data: Any, base: Path | None) -> tuple[Manifest | None, Pairs]:
    """pack.yaml's content and its problems. base is the pack directory; None (an index
    entry) skips the directory name and the preview files."""
    if not isinstance(data, dict):
        return None, [(MANIFEST, "must be a mapping")]
    p = project_theme._Parser(base, MANIFEST)
    p.mapping(data, "", MANIFEST_KEYS)
    if data.get("schema") != 1 or isinstance(data.get("schema"), bool):
        p.add("schema", f"unsupported schema version {project_theme._got(data.get('schema'))} (expected 1)")
    name = data.get("name")
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        p.add("name", f"must be 2 to 40 of a-z, 0-9, and -, without a leading - (got {project_theme._got(name)})")
    elif base is not None and base.name != name:
        p.add("name", f"must equal the directory name {base.name} (got {name})")
    for key in ("title", "description", "author", "license"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip() or not value.isprintable():
            p.add(key, "must be one non-empty line of text")
        elif key == "description" and len(value) > DESCRIPTION_MAX:
            p.add(key, f"must have at most {DESCRIPTION_MAX} characters (got {len(value)})")
    version = data.get("version")
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
        p.add("version", f"must be MAJOR.MINOR.PATCH (got {project_theme._got(version)})")
    backends: dict[str, Backend] = {}
    raw = p.mapping(data.get("backends"), "backends")
    if not raw:
        p.add("backends", "must name at least one backend")
    for backend, entry in raw.items():
        key = f"backends.{project_theme._got(backend)}"
        if not isinstance(backend, str) or not NAME_RE.fullmatch(backend):
            p.add(key, "not a backend name")
            continue
        entry = p.mapping(entry, key, BACKEND_KEYS)
        contract, variant = entry.get("contract"), entry.get("variant")
        if not project_theme._is_int(contract) or contract < 1:
            p.add(f"{key}.contract", f"must be a contract number (got {project_theme._got(contract)})")
        if variant not in VARIANTS:
            p.add(f"{key}.variant", f"must be native, mapped, or drafted (got {project_theme._got(variant)})")
        if entry.get("preview") is None:
            p.add(f"{key}.preview", "required")
            preview = None
        else:
            preview = p.path(entry["preview"], f"{key}.preview", project_theme.IMAGES)
        backends[backend] = Backend(contract, variant, preview or "")
    if p.problems:
        return None, p.problems
    return Manifest(name=name, title=data["title"], description=data["description"], version=version,
                    author=data["author"], license=data["license"], backends=backends), []


def _read_yaml(path: Path, name: str) -> tuple[Any, Pairs]:
    try:
        return project_theme.load_yaml(path.read_text(encoding="utf-8")), []
    except FileNotFoundError:
        return None, [(name, "missing")]
    except (OSError, ValueError, yaml.YAMLError) as err:
        return None, [(name, f"cannot be read as YAML ({project_theme._got(err)})")]


def _read_pack(path: Path) -> tuple[Pack | None, Pairs]:
    """A pack directory's manifest and intent, and their problems."""
    path = Path(path).resolve()
    data, problems = _read_yaml(path / MANIFEST, MANIFEST)
    if problems:
        return None, problems
    manifest, problems = parse_manifest(data, path)
    raw, intent = {"manifest": data}, None
    # Only the built-in base has no intent: it sets nothing and is native for every adapter.
    if path != THEMES_DIR.resolve() / "base":
        intent_data, more = _read_yaml(path / INTENT, INTENT)
        if not more:
            intent, more = project_theme.parse_intent(intent_data, path, INTENT)
        problems = problems + more
        raw["intent"] = intent_data
    if problems:
        return None, problems
    return Pack(path, manifest, intent, raw), []


def load_pack(path: Path) -> Pack:
    """A pack directory as a Pack. Raises PackError with one line per problem."""
    pack, problems = _read_pack(path)
    if pack is None:
        raise PackError(_lines(problems))
    return pack


def adapter_theme(fmt: str) -> AdapterTheme | None:
    """The theme contract of one of the plugin's adapters."""
    path = ADAPTERS_DIR / fmt / "adapter.yaml"
    return project_theme.load_adapter_theme(path) if path.is_file() else None


# --- variants ------------------------------------------------------------------------------


def _native_files(pack: Pack, fmt: str) -> dict[str, bytes]:
    """The files of a pack's native variant: the shared fonts and licenses its theme.yaml
    names, then everything in variants/<fmt>/, which wins for the same path."""
    folder = pack.path / "variants" / fmt
    data, problems = _read_yaml(folder / "theme.yaml", f"variants/{fmt}/theme.yaml")
    if problems:
        raise PackError(_lines(problems))
    files: dict[str, bytes] = {}
    fonts = data.get("fonts") if isinstance(data, dict) else None
    for font in fonts.values() if isinstance(fonts, dict) else []:
        faces = font.get("files") if isinstance(font, dict) else None
        named = [f.get("file") for f in faces if isinstance(f, dict)] if isinstance(faces, list) else []
        for rel in [font.get("license") if isinstance(font, dict) else None, *named]:
            if isinstance(rel, str) and project_theme.PATH_RE.fullmatch(rel) and ".." not in PurePosixPath(rel).parts \
                    and not rel.startswith("/") and (pack.path / rel).is_file():
                files[PurePosixPath(rel).as_posix()] = (pack.path / rel).read_bytes()
    for rel in project_theme._walk(folder)[0]:
        files[rel] = (folder / rel).read_bytes()
    return files


def _intent_font_files(pack: Pack) -> dict[str, bytes]:
    """The fonts and licenses the pack's design intent names."""
    return {rel: (pack.path / rel).read_bytes() for font in pack.intent["fonts"].values()
            for rel in (font.license, *(face.file for face in font.files))}


def _mapped_files(pack: Pack, adapter: AdapterTheme) -> tuple[dict[str, bytes], list[Gap]]:
    """The project theme an adapter maps the pack's intent to, with its fonts and licenses."""
    if pack.intent is None:
        raise PackError(f"{pack.manifest.name}: no variant and no design intent for {adapter.format}")
    mapped, gaps = project_theme.map_intent(pack.intent, adapter)
    return {"theme.yaml": project_theme.dump(mapped).encode(), **_intent_font_files(pack)}, gaps


def _write_files(files: dict[str, bytes], dest: Path) -> None:
    for rel, data in files.items():
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def _theme_problems(files: dict[str, bytes], adapter: AdapterTheme) -> tuple[Theme | None, Pairs]:
    """Check a set of theme files the way a guide's theme/ is checked."""
    with tempfile.TemporaryDirectory(prefix="guide-theme-") as tmp:
        base = Path(tmp) / project_theme.THEME_DIR
        base.mkdir()
        _write_files(files, base)
        problems = project_theme.check_files(base, project_theme.THEME_DIR)
        theme, more = project_theme._load(Path(tmp), adapter)
        return theme, problems + more


# --- the pack check (FR-022) ------------------------------------------------------------------


def _in_variant(loc: str) -> bool:
    return loc.startswith("variants/")


def _variant_problems(pack: Pack, fmt: str, backend: Backend, states: dict[str, str]) -> Pairs:
    """Problems of one declared backend; its state goes into states."""
    adapter = adapter_theme(fmt)
    key = f"{MANIFEST}:backends.{fmt}"
    if adapter is None:
        return [(key, f"no adapter for {fmt} in this plugin, or one without themes")]
    if backend.contract != adapter.contract:
        return [(f"{key}.contract", f"the {fmt} adapter has theme contract {adapter.contract} "
                 f"(got {project_theme._got(backend.contract)})")]
    if backend.variant == "native":
        states[fmt] = "native"
        if not (pack.path / "variants" / fmt / "theme.yaml").is_file():
            return [(f"{key}.variant", f"native, but variants/{fmt}/theme.yaml is missing")]
        found = _theme_problems(_native_files(pack, fmt), adapter)[1]
        return [(f"variants/{fmt}/{loc.removeprefix('theme/')}", msg) for loc, msg in found]
    if pack.intent is None:
        return [(f"{key}.variant", f"{backend.variant} needs a design intent")]
    _, gaps = project_theme.map_intent(pack.intent, adapter)
    missing = ", ".join(gap.option for gap in gaps)
    states[fmt] = f"drafted (missing: {missing})" if gaps else "mapped"
    if backend.variant == "mapped" and gaps:
        return [(f"{key}.variant", "mapped, but the mapping leaves options unset: "
                 + ", ".join(f"{gap.option} ({gap.reason})" for gap in gaps))]
    if backend.variant == "drafted" and not gaps:
        return [(f"{key}.variant", "drafted, but the mapping sets every option; declare it mapped")]
    return []


def _intent_problems(pack: Pack) -> Pairs:
    """Fonts that would lose their license: adopting a pack through its intent copies only the
    files the intent names. This concerns every pack, because a format it has no variant for
    adopts it this way, declared or not."""
    fonts = pack.intent["fonts"].values() if pack.intent else []
    alone = {face.file for font in fonts for face in font.files
             if PurePosixPath(face.file).parent != PurePosixPath(font.license).parent}
    return [("intent.yaml:fonts", f"font {PurePosixPath(file).name} has no license file next to it that the intent names")
            for file in sorted(alone)]


def _file_problems(path: Path) -> Pairs:
    """Problems of a pack's files. A variant may refer to shared fonts, so its references and
    licenses are left out here: they are checked on the files adoption would copy."""
    return [(loc, msg) for loc, msg in project_theme.check_files(path, "")
            if not (_in_variant(loc) and (msg.startswith("reference to ") or msg.endswith("has no license file")))]


def check_pack(path: Path, build: bool = False) -> tuple[Pairs, dict[str, str]]:
    """The problems of a pack, and per declared backend how it is supported. With build,
    every native and mapped backend also adopts the pack in a sample guide and builds it;
    a drafted one is only reported, because no check may depend on a model."""
    if Path(path).is_symlink():
        return [(Path(path).name, project_theme.LINKS_MSG)], {}
    path = Path(path).resolve()
    if not path.is_dir():
        return [(str(path), "not a directory")], {}
    problems = _file_problems(path)
    if any(msg == project_theme.LINKS_MSG for _, msg in problems):
        return problems, {}
    pack, more = _read_pack(path)
    problems += more
    states: dict[str, str] = {}
    if pack is not None:
        native = {fmt for fmt, backend in pack.manifest.backends.items() if backend.variant == "native"}
        for rel in project_theme._walk(path / "variants")[0]:
            if PurePosixPath(rel).parts[0] not in native or len(PurePosixPath(rel).parts) == 1:
                problems.append((f"variants/{project_theme.printable(rel)}", f"not part of a variant {MANIFEST} declares native"))
        if not problems:                # else the fonts themselves may be the problem
            problems += _intent_problems(pack)
        for fmt, backend in pack.manifest.backends.items():
            image = path / backend.preview
            if message := _preview_problem(image.read_bytes(), image.suffix.lower()):
                problems.append((backend.preview, message))
            problems += [p for p in _variant_problems(pack, fmt, backend, states) if p not in problems]
        if build and not problems:
            for fmt, state in states.items():
                if state in ("native", "mapped") and (message := _build_problem(pack, fmt)):
                    problems.append((f"{MANIFEST}:backends.{fmt}", message))
    return problems, states


def _preview_problem(data: bytes, suffix: str) -> str | None:
    """Why a preview image cannot be shown. The catalog publishes it as a file of its own, so
    an SVG file may not refer to anything, not even to another file of its pack."""
    if len(data) > PREVIEW_BYTES:
        return f"a preview must have at most {PREVIEW_BYTES // 1_000_000} MB"
    if suffix == ".svg":
        with tempfile.TemporaryDirectory(prefix="guide-preview-") as tmp:
            image = Path(tmp) / "preview.svg"
            image.write_bytes(data)
            if found := project_theme.svg_problems(image, Path(tmp)):
                return f"a preview is published on its own: {found[0]}"
    return None


def _build_problem(pack: Pack, fmt: str) -> str | None:
    """Adopt a pack in the sample guide of a backend and build its site; the reason when that
    fails. CC_GUIDE_NODE_MODULES names a prepared node_modules, else Antora's `make site`
    installs its packages from npm."""
    import check                # here, because only this check builds anything
    import guidecfg
    import themepreview
    with tempfile.TemporaryDirectory(prefix="guide-pack-check-") as tmp:
        root = Path(tmp).resolve() / "guide"
        script = HERE.parent / "scripts" / "scaffold-project.sh"
        status, output = themepreview._run(["bash", str(script), "--format", fmt, "--title", "Theme check", str(root)],
                                           Path(tmp), {})
        if status:
            return f"the sample guide cannot be scaffolded:\n{themepreview._tail(output)}"
        guide = {"schema": 1, "title": "Theme check", "format": fmt,
                 "personas": [{"id": "reader", "title": "Reader", "start": "index"}]}
        if fmt == "antora":
            guide["branding"] = {"wordmark": "Theme check", "footer": "none"}
        (root / "guide.yaml").write_text(yaml.safe_dump(guide, sort_keys=False))
        themepreview._placeholders(root)
        try:
            apply(_stage_pack(root, pack, "catalog", Path(tmp) / "stage", native=True).dir)
            themepreview.add_sample(root, guidecfg.load_adapter(root))
            if modules := os.environ.get("CC_GUIDE_NODE_MODULES"):
                (root / "node_modules").symlink_to(modules)
            themepreview._git(root, "init", "--quiet", "-b", "main")
            themepreview._git(root, "add", "-A")
            themepreview._git(root, "commit", "--quiet", "-m", "Sample guide")
        except (PackError, themepreview.PreviewError) as err:
            return f"the sample guide cannot adopt the pack:\n{err}"
        status, output = themepreview._run(["make", "site"], root, {})
        if status:
            return f"the sample guide does not build:\n{themepreview._tail(output)}"
        if found := check.check_theme_site(root, guidecfg.load_guide(root)):
            return "the built sample guide does not show the theme:\n" + "\n".join(str(v) for v in found)
    return None


# --- the catalog index (FR-021) -----------------------------------------------------------------


def _archive(path: Path) -> tuple[bytes, dict[str, str]]:
    """A pack as a zip archive and the checksums of its files. Entries are sorted, stored
    without compression, and carry a fixed time, so the same pack gives the same bytes."""
    out, sums = io.BytesIO(), {}
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as zf:
        for rel in project_theme._walk(path)[0]:
            data = (path / rel).read_bytes()
            sums[rel] = _sha(data)
            info = zipfile.ZipInfo(rel, (1980, 1, 1, 0, 0, 0))
            info.create_system, info.external_attr = 3, 0o644 << 16
            zf.writestr(info, data)
    return out.getvalue(), sums


def _preview_name(manifest: Manifest, backend: str, suffix: str) -> str:
    return f"{manifest.name}-{manifest.version}-{backend}{suffix}"


def build_index(src: Path, out: Path) -> None:
    """Check every pack directory below src and write the catalog: index.json, one archive
    per pack, and its preview images, so that a listing needs no archive. Nothing is written when a pack has a problem."""
    src, out = Path(src).resolve(), Path(out).resolve()
    folders = sorted(p for p in src.iterdir() if p.is_dir() and not p.name.startswith(".")) if src.is_dir() else []
    problems: list[str] = []
    packs, archives = [], {}
    for folder in folders:
        if folder.name in BUILTIN:
            problems.append(f"{folder.name}: the name is reserved for a built-in pack")
            continue
        found, _ = check_pack(folder)
        if found:
            problems += [f"{folder.name}/{loc}: {msg}" for loc, msg in found]
            continue
        pack = load_pack(folder)
        data, sums = _archive(folder)
        if len(data) > MAX_BYTES:
            problems.append(f"{folder.name}: larger than {MAX_BYTES // 1_000_000} MB")
            continue
        name = f"{pack.manifest.name}-{pack.manifest.version}.zip"
        archives[name] = data
        previews = {}
        for fmt, backend in pack.manifest.backends.items():
            image = (folder / backend.preview).read_bytes()
            file = _preview_name(pack.manifest, fmt, PurePosixPath(backend.preview).suffix.lower())
            archives[file] = image
            previews[fmt] = {"file": file, "sha256": _sha(image)}
        packs.append({"manifest": pack.raw["manifest"], "intent": pack.raw["intent"], "archive": name, "files": sums,
                      "previews": previews})
    if not folders:
        problems.append(f"{src}: no packs")
    if problems:
        raise PackError("\n".join(problems))
    out.mkdir(parents=True, exist_ok=True)
    for name, data in archives.items():
        (out / name).write_bytes(data)
    (out / INDEX).write_text(json.dumps({"schema": 1, "packs": packs}, indent=2, sort_keys=True, ensure_ascii=False)
                             + "\n", encoding="utf-8")


# --- reading a catalog (research R12) --------------------------------------------------------------


class CatalogError(PackError):
    """The catalog cannot be reached or read; the message is one line."""


class HostError(CatalogError):
    """The host of the catalog does not answer: asking it for more only costs more time."""


def _allowed_url(url: str) -> bool:
    """https, or plain http to this machine (tests)."""
    parts = urllib.parse.urlsplit(url)
    return parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost"))


class _Redirects(urllib.request.HTTPRedirectHandler):
    """GitHub redirects release assets to another host; never to anything but https."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, D102
        if urllib.parse.urlsplit(newurl).scheme != "https" and not (
                _allowed_url(newurl) and urllib.parse.urlsplit(req.full_url).scheme == "http"):
            raise CatalogError(f"redirect to {project_theme._got(newurl)} refused (https only)")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch(url: str, limit: int, seconds: float) -> bytes:
    """The body of url, of at most limit bytes and within seconds. A thread does the work, because neither a name lookup nor a list of
    dead addresses obeys a socket timeout; the caller never waits longer than the limits."""
    result: dict[str, Any] = {}
    opened, done = threading.Event(), threading.Event()
    deadline = time.monotonic() + seconds

    def work() -> None:
        try:
            opener = urllib.request.build_opener(_Redirects)
            request = urllib.request.Request(url, headers={"User-Agent": "cc-guide-themepack"})
            with opener.open(request, timeout=READ_SECONDS) as response:
                opened.set()
                chunks, size = [], 0
                while chunk := response.read(65536):
                    size += len(chunk)
                    if size > limit:
                        raise CatalogError(f"larger than {limit // 1_000_000} MB")
                    if time.monotonic() > deadline:
                        raise HostError(f"not finished after {seconds:g} s")
                    chunks.append(chunk)
                expected = response.headers.get("Content-Length", "")
                if expected.isdigit() and size < int(expected):     # read() reports no early end
                    raise CatalogError(f"download interrupted after {size} of {expected} bytes")
            result["data"] = b"".join(chunks)
        except Exception as err:    # noqa: BLE001 - handed to the caller below
            result["error"] = err
        finally:
            opened.set()
            done.set()

    threading.Thread(target=work, daemon=True).start()
    if not opened.wait(min(OPEN_SECONDS, seconds)):
        raise HostError(f"no answer within {OPEN_SECONDS} s")
    if not done.wait(max(0.0, deadline - time.monotonic())):
        raise HostError(f"not finished after {seconds:g} s")
    if (err := result.get("error")) is None:
        return result["data"]
    if isinstance(err, CatalogError):
        raise err
    if isinstance(err, urllib.error.HTTPError):
        raise CatalogError(f"HTTP status {err.code}") from err
    raise HostError(project_theme._got(getattr(err, "reason", None) or err or type(err).__name__)) from err


@dataclass
class IndexEntry:
    manifest: Manifest
    intent: dict
    archive: str
    files: dict[str, str]
    previews: dict[str, tuple[str, str]] = field(default_factory=dict)      # backend: (file, checksum)


class Catalog:
    """A catalog: a URL or a directory with index.json and one archive per pack."""

    def __init__(self, location: str | None = None):
        self.location = location or os.environ.get(CATALOG_ENV) or CATALOG_URL
        self._entries: dict[str, IndexEntry] | None = None
        self.ignored: list[str] = []            # entries of the index that cannot be used

    def read(self, name: str, limit: int | None = None, seconds: float | None = None) -> bytes:
        """A file of the catalog, of at most limit bytes (MAX_BYTES) and within seconds."""
        limit = MAX_BYTES if limit is None else limit
        if project_theme.SCHEME_RE.match(self.location):
            url = f"{self.location.rstrip('/')}/{name}"
            if not _allowed_url(url):
                raise CatalogError(f"{project_theme._got(self.location)}: only https URLs and directories are supported")
            return _fetch(url, limit, READ_SECONDS if seconds is None else seconds)
        path = Path(self.location).expanduser() / name
        try:
            if path.stat().st_size > limit:
                raise CatalogError(f"{path}: larger than {limit // 1_000_000} MB")
            return path.read_bytes()
        except OSError as err:
            raise CatalogError(f"{path}: {err.strerror or err}") from err

    def entries(self) -> dict[str, IndexEntry]:
        """The usable packs of the index by name. Raises CatalogError."""
        if self._entries is not None:
            return self._entries
        try:
            data = json.loads(self.read(INDEX).decode("utf-8"))
        except (ValueError, RecursionError) as err:
            raise CatalogError(f"{INDEX} is not JSON") from err
        schema = data.get("schema") if isinstance(data, dict) else None
        if not project_theme._is_int(schema) or not isinstance(data.get("packs"), list):
            raise CatalogError(f"{INDEX} is not a catalog index")
        if schema != 1:
            raise CatalogError(f"{INDEX} has schema {schema}, this plugin reads 1; update the plugin")
        found: dict[str, IndexEntry] = {}
        for raw in data["packs"]:
            entry, problem = _index_entry(raw)
            if entry is None:
                self.ignored.append(problem)
                continue
            name, other = entry.manifest.name, found.get(entry.manifest.name)
            if other is None or _version(entry.manifest.version) > _version(other.manifest.version):
                found[name] = entry
        self._entries = found
        return found

    def fetch(self, name: str, dest: Path) -> Pack:
        """Unpack a pack of the catalog into dest/<name> and check it against the index and
        for unsafe files. Whether it fits an adapter is not checked here: a pack may name
        backends or contracts this plugin does not have and still be adopted for another."""
        entry = self.entries().get(name)
        if entry is None:
            raise PackError(f"no pack {project_theme._got(name)} in the catalog")
        files = _unpack(name, self.read(entry.archive), entry.files)
        folder = Path(dest) / name
        _write_files(files, folder)
        if problems := _file_problems(folder):
            raise PackError(_lines(problems))
        pack = load_pack(folder)
        if pack.manifest != entry.manifest:
            raise PackError(f"pack {name}: {MANIFEST} differs from the catalog index")
        return pack


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def _index_entry(raw: Any) -> tuple[IndexEntry | None, str]:
    """One pack of an index, or why it is ignored."""
    if not isinstance(raw, dict):
        return None, "an entry that is not a mapping"
    manifest, problems = parse_manifest(raw.get("manifest"), None)
    if manifest is None:
        return None, _lines(problems[:1])
    if manifest.name in BUILTIN:
        return None, f"{manifest.name}: the name is reserved for a built-in pack"
    intent, problems = project_theme.parse_intent(raw.get("intent"), None)
    if intent is None:
        return None, f"{manifest.name}: {_lines(problems[:1])}"
    files = raw.get("files")
    if raw.get("archive") != f"{manifest.name}-{manifest.version}.zip" or not isinstance(files, dict) or not all(
            isinstance(sha, str) and SHA256_RE.fullmatch(sha) and project_theme.PATH_RE.fullmatch(rel)
            for rel, sha in files.items()):
        return None, f"{manifest.name}: archive or checksums missing"
    # A preview that is not described as `index` writes it is left out: the pack is still usable.
    previews = {}
    for fmt, image in (raw["previews"] if isinstance(raw.get("previews"), dict) else {}).items():
        file, sha = (image.get("file"), image.get("sha256")) if isinstance(image, dict) else (None, None)
        if (fmt in manifest.backends and isinstance(sha, str) and SHA256_RE.fullmatch(sha)
                and file in [_preview_name(manifest, fmt, suffix) for suffix in project_theme.IMAGES]):
            previews[fmt] = (file, sha)
    return IndexEntry(manifest, intent, raw["archive"], files, previews), ""


def _unpack(name: str, data: bytes, sums: dict[str, str]) -> dict[str, bytes]:
    """The files of a pack archive. Refuses unsafe names, links, more than MAX_BYTES, and
    every difference from the checksums of the index."""
    def refuse(reason: str) -> PackError:
        return PackError(f"pack {name} does not match the catalog index: {reason}")

    files: dict[str, bytes] = {}
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            for info in zf.infolist():
                rel = info.filename
                mode = info.external_attr >> 16
                if (not project_theme.PATH_RE.fullmatch(rel) or rel.startswith("/") or rel.endswith("/")
                        or ".." in PurePosixPath(rel).parts or PurePosixPath(rel).as_posix() != rel
                        or (mode and not stat.S_ISREG(mode) and stat.S_IFMT(mode))):
                    raise refuse(f"unsafe entry {project_theme._got(rel)}")
                if rel in files or rel not in sums:
                    raise refuse(f"unexpected file {rel}")
                # The others unpack a whole block at once, whatever size read() asks for.
                if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise refuse(f"unsupported compression of {rel}")
                with zf.open(info) as source:
                    content = source.read(MAX_BYTES - total + 1)
                total += len(content)
                if total > MAX_BYTES:
                    raise refuse(f"larger than {MAX_BYTES // 1_000_000} MB unpacked")
                if _sha(content) != sums[rel]:
                    raise refuse(f"checksum of {rel}")
                files[rel] = content
    except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, EOFError, OSError, ValueError) as err:
        raise refuse(f"not a readable archive ({project_theme._got(err)})") from err
    if missing := sorted(set(sums) - set(files)):
        raise refuse(f"missing file {missing[0]}")
    return files


def _fetch_previews(catalog: Catalog, fmt: str, declared: list[Listed], dest: Path) -> str:
    """Fetch the preview images of listed packs for a format into dest, never an archive.
    Returns why some are missing: the first image that failed, or the time limit for all of
    them. A host that does not answer ends the rest, so it costs one timeout."""
    deadline, error = time.monotonic() + PREVIEWS_SECONDS, ""
    stopped = f"stopped after {PREVIEWS_SECONDS} s; the other packs are listed without a preview"
    for listed in declared:
        if fmt not in (previews := catalog.entries()[listed.name].previews):
            continue
        file, sha = previews[fmt]
        left = deadline - time.monotonic()
        if left <= 0:
            return "; ".join(filter(None, (error, stopped)))
        try:
            data = catalog.read(file, PREVIEW_BYTES, min(left, READ_SECONDS))
        except HostError as err:
            return "; ".join(filter(None, (error, stopped if time.monotonic() >= deadline else str(err))))
        except CatalogError as err:
            error = error or str(err)
            continue
        suffix = PurePosixPath(file).suffix
        if _sha(data) != sha:
            error = error or f"{file} does not match the catalog index"
        elif message := _preview_problem(data, suffix):     # nobody has checked this pack yet
            error = error or f"{file}: {message}"
        else:
            dest.mkdir(parents=True, exist_ok=True)
            (dest / f"{listed.name}{suffix}").write_bytes(data)
            listed.preview = str(dest / f"{listed.name}{suffix}")
    return error


# --- listing (FR-023, FR-024) ------------------------------------------------------------------------


@dataclass
class Listed:
    """One pack in a listing, as it would be adopted for the asked format."""
    name: str
    title: str
    description: str
    version: str
    source: str                     # builtin or catalog
    state: str                      # native, mapped, or drafted
    gaps: list[Gap] = field(default_factory=list)
    preview: str = ""               # an image file on this machine, when there is one


@dataclass
class Listing:
    builtin: list[Listed]
    declared: list[Listed]          # packs whose manifest names the format
    other: list[Listed]             # packs that can be mapped or drafted for it
    error: str = ""                 # why the catalog could not be read
    previews_error: str = ""        # why previews are missing: the first failure, or the time limit
    ignored: list[str] = field(default_factory=list)


def _state(manifest: Manifest, intent: dict | None, adapter: AdapterTheme) -> tuple[str, list[Gap]]:
    """How a pack is adopted for an adapter: its own variant when it fits the contract, else
    the mapping of its intent."""
    backend = manifest.backends.get(adapter.format)
    if backend and backend.variant == "native" and backend.contract == adapter.contract:
        return "native", []
    if intent is None:
        raise PackError(f"{manifest.name}: no variant and no design intent for {adapter.format}")
    gaps = project_theme.map_intent(intent, adapter)[1]
    return ("drafted" if gaps else "mapped"), gaps


def _listed(manifest: Manifest, intent: dict | None, adapter: AdapterTheme, source: str) -> Listed:
    state, gaps = _state(manifest, intent, adapter)
    return Listed(manifest.name, manifest.title, manifest.description, manifest.version, source, state, gaps)


def list_packs(fmt: str, adapter: AdapterTheme, catalog: Catalog | None = None,
               previews: Path | None = None) -> Listing:
    """The packs for a format in the order of FR-023: the built-in ones, the ones that
    declare the format (native, mapped, drafted), the others. A catalog that cannot be read
    leaves error set. previews is a directory for the preview images of the declared packs."""
    builtin = []
    for name in BUILTIN:
        pack = load_pack(THEMES_DIR / name)
        try:
            entry = _listed(pack.manifest, pack.intent, adapter, "builtin")
        except PackError:
            continue            # base for an adapter contract the plugin does not have
        backend = pack.manifest.backends.get(fmt)
        entry.preview = str(pack.path / backend.preview) if backend else ""
        builtin.append(entry)
    catalog = catalog or Catalog()
    try:
        entries = catalog.entries()
    except CatalogError as err:
        return Listing(builtin, [], [], str(err))
    listing = Listing(builtin, [], [], ignored=catalog.ignored)
    for name in sorted(entries):
        found = entries[name]
        listed = _listed(found.manifest, found.intent, adapter, "catalog")
        if fmt not in found.manifest.backends:
            listing.other.append(listed)
            continue
        listing.declared.append(listed)
    listing.declared.sort(key=lambda p: (VARIANTS.index(p.state), p.name))
    listing.other.sort(key=lambda p: (VARIANTS.index(p.state), p.name))
    if previews is not None:
        listing.previews_error = _fetch_previews(catalog, fmt, listing.declared, Path(previews))
    return listing


# --- staging an adoption (FR-025, FR-026, research R14) --------------------------------------------------

STAGE_FILE = "stage.json"
TEXT_SUFFIXES = (*project_theme.SHEETS, *project_theme.LICENSES, *project_theme.DATA, ".svg")
ORIGIN_KEYS = ("pack", "version", "source", "variant")


@dataclass
class Stage:
    """A proposed project theme in <dir>/theme/, not yet in the guide (stage.json)."""
    dir: Path
    root: Path
    pack: str | None                # None: only the branding settings move (migrate)
    version: str = ""
    source: str = ""                # catalog or builtin
    variant: str = ""               # native, mapped, or drafted
    gaps: list[Gap] = field(default_factory=list)           # options still unset
    fillable: list[str] = field(default_factory=list)       # options `fill` may set
    files: dict[str, str] = field(default_factory=dict)     # checksums of the pack's variant
    staged: dict[str, str] = field(default_factory=dict)    # checksums of <dir>/theme/ as written
    guide_state: str = ""
    branding_removed: list[str] = field(default_factory=list)

    @property
    def theme_dir(self) -> Path:
        return self.dir / project_theme.THEME_DIR

    def write(self, files: dict[str, bytes]) -> None:
        """Write the proposed files and stage.json."""
        _write_files(files, self.theme_dir)
        self.staged = {rel: _sha(data) for rel, data in sorted(files.items())}
        self.save()

    def save(self) -> None:
        data = {"root": str(self.root), "pack": self.pack, "version": self.version, "source": self.source,
                "variant": self.variant, "gaps": [[g.option, g.reason, g.value] for g in self.gaps], "fillable": self.fillable,
                "files": self.files, "staged": self.staged, "guide_state": self.guide_state, "branding_removed": self.branding_removed}
        (self.dir / STAGE_FILE).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def load_stage(stage_dir: Path) -> Stage:
    path = Path(stage_dir) / STAGE_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        data["gaps"] = [Gap(*gap) for gap in data["gaps"]]
        return Stage(**{**data, "dir": Path(stage_dir).resolve(), "root": Path(data["root"])})
    except (OSError, ValueError, KeyError, TypeError) as err:
        raise PackError(f"{path}: not a staged theme ({project_theme._got(err)})") from err


def _guide_file(root: Path) -> tuple[str, dict]:
    """guide.yaml as text (line ends kept) and as data."""
    path = Path(root) / "guide.yaml"
    try:
        text = path.read_bytes().decode("utf-8")
        data = yaml.safe_load(text)
    except (OSError, ValueError, yaml.YAMLError) as err:
        raise PackError(f"{path}: cannot be read ({project_theme._got(err)})") from err
    if not isinstance(data, dict):
        raise PackError(f"{path}: not a guide configuration")
    return text, data


def _guide_adapter(root: Path) -> AdapterTheme:
    """The theme contract of the guide's own toolkit."""
    path = Path(root) / "tools" / "guide" / "adapter.yaml"
    adapter = project_theme.load_adapter_theme(path) if path.is_file() else None
    if adapter is None:
        raise PackError(f"{path}: the guide's toolkit has no project themes; refresh the toolkit "
                        "(scaffold-project.sh --toolkit-only) first")
    return adapter


def _theme_files(base: Path) -> dict[str, bytes]:
    """Every file of a theme directory ({} without one). A linked one is refused, so that
    nothing is ever read or written through a link."""
    if base.is_symlink() or (base.is_dir() and project_theme._walk(base)[1]):
        raise PackError(f"{base}: {project_theme.LINKS_MSG}")
    files = project_theme._walk(base)[0] if base.is_dir() else []
    for rel in files:
        if not (base / rel).is_file():          # a pipe would block the read
            raise PackError(f"{base}/{project_theme.printable(rel)}: not a regular file")
    return {rel: (base / rel).read_bytes() for rel in files}


def _block_span(lines: list[str], key: str) -> tuple[int, int] | None:
    """The lines of a top-level block of guide.yaml: its key line up to the last indented
    line before the next key (blank and comment lines after it belong to what follows)."""
    start = next((i for i, line in enumerate(lines) if re.match(rf"""(["']?){key}\1\s*:""", line)), None)
    if start is None:
        return None
    end = start + 1
    for i in range(start + 1, len(lines)):
        if lines[i][:1] in (" ", "\t") and lines[i].strip():
            end = i + 1
        elif lines[i].strip() and not lines[i].startswith("#"):
            break
    return start, end


def _guide_state(root: Path) -> str:
    """A checksum over what an adoption replaces: theme/ and the theme and branding blocks."""
    lines = _guide_file(root)[0].splitlines()
    parts = [f"{rel} {_sha(data)}" for rel, data in sorted(_theme_files(Path(root) / "theme").items())]
    for key in ("theme", "branding"):
        span = _block_span(lines, key)
        parts += [key, *(lines[slice(*span)] if span else [])]
    return _sha("\n".join(parts).encode())


def _open_stage(root: Path, out: Path) -> tuple[Path, Path]:
    """Resolved guide root and an empty stage directory outside the guide."""
    root, out = Path(root).resolve(), Path(out).resolve()
    if not (root / "guide.yaml").is_file():
        raise PackError(f"{root}: no guide project (guide.yaml not found)")
    if out == root or root in out.parents or out in root.parents:
        raise PackError(f"{out}: the stage must be outside the guide project")
    if out.is_dir() and any(out.iterdir()):
        if not (out / STAGE_FILE).is_file():
            raise PackError(f"{out}: not empty and not a stage")
        shutil.rmtree(out)
    out.mkdir(parents=True, exist_ok=True)
    return root, out


def _merged_problems(root: Path, files: dict[str, bytes], guide_text: str, script: str | None = None) -> Pairs:
    """The problems the guide's validation would report for these theme files. script is the
    text of pandoc/render.sh; without it, a missing gfm hook is left out, because apply adds
    the hook together with the theme and then checks it."""
    with tempfile.TemporaryDirectory(prefix="guide-theme-") as tmp:
        copy = Path(tmp)
        (copy / "guide.yaml").write_bytes(guide_text.encode("utf-8"))
        (copy / "tools" / "guide").mkdir(parents=True)
        shutil.copyfile(Path(root) / "tools" / "guide" / "adapter.yaml", copy / "tools" / "guide" / "adapter.yaml")
        (copy / project_theme.HOOK_FILE).parent.mkdir()
        (copy / project_theme.HOOK_FILE).write_bytes(
            ("theme.py apply-gfm\n" if script is None else script).encode("utf-8", "surrogateescape"))
        _write_files(files, copy / project_theme.THEME_DIR)
        return project_theme.check_guide(copy)[0]


def _branding_conflict(root: Path) -> None:
    branding = _guide_file(root)[1].get("branding")
    for key in ("theme", "color"):
        if isinstance(branding, dict) and branding.get(key) is not None:
            raise PackError(f"guide.yaml:branding.{key}: colors and fonts would come from two places; "
                            "run `themepack.py migrate` first")


def stage(root: Path, name: str, out: Path, native: bool = True, catalog: Catalog | None = None) -> Stage:
    """Write the project theme a pack gives this guide into out, and nothing into the guide.

    The pack's own variant is used when it has one for the guide's adapter contract. For
    another contract PackError has the code 3, and native=False takes the mapping of the
    design intent instead; options the mapping cannot set are the stage's gaps.
    """
    root = Path(root).resolve()
    _guide_adapter(root)                # before anything is fetched for a guide that cannot use it
    _branding_conflict(root)
    if name in BUILTIN:
        return _stage_pack(root, load_pack(THEMES_DIR / name), "builtin", out, native)
    with tempfile.TemporaryDirectory(prefix="guide-pack-") as tmp:
        return _stage_pack(root, (catalog or Catalog()).fetch(name, Path(tmp)), "catalog", out, native)


def _stage_pack(root: Path, pack: Pack, source: str, out: Path, native: bool) -> Stage:
    adapter = _guide_adapter(root)
    backend, gaps = pack.manifest.backends.get(adapter.format), []
    if backend and backend.variant == "native" and backend.contract != adapter.contract and native:
        raise PackError(f"the {adapter.format} variant of {pack.manifest.name} is made for theme contract "
                        f"{project_theme._got(backend.contract)}, the guide's toolkit has {adapter.contract}; use --no-native for a "
                        "variant made from the design intent", code=3)
    if backend and backend.variant == "native" and backend.contract == adapter.contract:
        files, variant = _native_files(pack, adapter.format), "native"
    else:
        files, gaps = _mapped_files(pack, adapter)
        variant = "drafted" if gaps else "mapped"
    if problems := _merged_problems(root, files, _guide_file(root)[0]):
        raise PackError(_lines(problems))
    root, out = _open_stage(root, out)
    staged = Stage(out, root, pack.manifest.name, pack.manifest.version, source, variant, gaps,
                   [gap.option for gap in gaps], {rel: _sha(data) for rel, data in sorted(files.items())},
                   guide_state=_guide_state(root))
    staged.write(files)
    return staged


# --- showing it ---------------------------------------------------------------------------------------


@dataclass
class Change:
    path: str
    kind: str                       # added, changed, or removed
    author_changed: bool            # differs from what was adopted: the author decides
    text: str


def _origin(root: Path) -> dict | None:
    """The `theme` block of guide.yaml (None without one)."""
    block = _guide_file(root)[1].get("theme")
    return block if isinstance(block, dict) else None


def _author_changed(rel: str, current: dict[str, bytes], origin: dict | None) -> bool:
    """data-model.md, Origin: the checksum differs from the recorded one, the file is gone,
    or it has no record (every file of a hand-written theme)."""
    recorded = (origin or {}).get("files") or {}
    if rel in current:
        return recorded.get(rel) != _sha(current[rel])
    return rel in recorded


MAX_SHOWN, MAX_DEPTH = 1000, 8          # settings of a theme.yaml that are compared one by one
MAX_TEXT = 200_000                      # characters of their names and values together
MAX_LINES = 2000                        # of a text file; a comparison takes time by their square and more


def _values(data: bytes | None) -> tuple[dict[str, str], bool]:
    """The settings of a theme.yaml as key path to value, for a readable comparison, and
    whether that is all of them. The guide's current file may be anything: aliases in it can
    stand for more than fits into memory, for a long text many times, or for themselves."""
    try:
        parsed = project_theme.load_yaml(data.decode("utf-8")) if data else {}
    except (ValueError, yaml.YAMLError):
        return {}, False
    out: dict[str, str] = {}
    left, budget, complete = MAX_SHOWN, MAX_TEXT, True

    def scalar(value: Any) -> bool:
        return not isinstance(value, (dict, list, tuple, set))

    def text(value: Any) -> str:
        nonlocal budget, complete
        try:
            shown = str(value)
        except ValueError:                      # an integer of thousands of digits
            complete = False
            return "a number"
        if len(shown) > budget:                 # aliases repeat it at no cost for the file
            complete = False
            shown = shown[:max(budget, 0)]
        budget -= len(shown)
        return shown

    def face(value: Any) -> bool:
        """True for an entry of a font's `files` in the usual form."""
        weight = value.get("weight") if isinstance(value, dict) else {}
        return (scalar(weight) or isinstance(weight, list) and len(weight) == 2 and all(map(scalar, weight))) \
            and scalar(value.get("file")) and scalar(value.get("style"))

    def walk(value: Any, key: str, depth: int) -> None:
        nonlocal left, budget, complete
        left -= 1
        budget -= len(key)
        if left < 0 or budget < 0 or depth > MAX_DEPTH:
            complete = False
        elif scalar(value):
            out[key] = text(value)
        elif isinstance(value, dict) and set(value) == {"color", "width"} and all(map(scalar, value.values())):
            out[key] = f"{text(value['color'])}, {text(value['width'])} px"
        elif isinstance(value, dict):
            for name, item in value.items():
                walk(item, f"{key}.{text(name)}" if key else text(name), depth + 1)
                if left < 0 or budget < 0:
                    break
        elif len(value) <= 20 and all(map(scalar, value)):
            out[key] = f"[{', '.join(map(text, value))}]"
        elif key.endswith(".files") and len(value) <= 20 and all(map(face, value)):
            out[key] = ", ".join(f"{text(f.get('file'))} {text(f.get('weight'))} {text(f.get('style', 'normal'))}" for f in value)
        else:
            for i, item in enumerate(value):
                walk(item, f"{key}[{i}]", depth + 1)
                if left < 0 or budget < 0:
                    break
    walk(parsed, "", 0)
    return out, complete


def _change_text(rel: str, old: bytes | None, new: bytes | None) -> str:
    suffix = PurePosixPath(rel).suffix.lower()
    if suffix not in TEXT_SUFFIXES or (suffix in project_theme.LICENSES and None in (old, new)):
        return f"{len(old or b'')} bytes, then {len(new or b'')} bytes"
    lines = []
    if rel == "theme.yaml":
        (before, all_old), (after, all_new) = _values(old), _values(new)
        for key in [*after, *(k for k in before if k not in after)]:
            if before.get(key) != after.get(key):
                pair = [project_theme._got(values.get(key, "not set")) for values in (before, after)]
                lines.append(f"{project_theme._got(key)}: " + (" -> ".join(pair) if pair[0] != pair[1] else
                                                               f"{pair[0]} changed after what is shown here"))
        if None not in (old, new) and not (all_old and all_new):
            lines.append("the file cannot be read or is too large to compare every setting")
        return "\n".join(lines) or "layout and comments only"
    text = [(data or b"").decode("utf-8", errors="replace").splitlines() for data in (old, new)]
    if any(len(lines) > MAX_LINES for lines in text) or max(len(old or b""), len(new or b"")) > MAX_TEXT:
        sizes = (f"{len(lines)} lines ({len(data or b'')} bytes)" for lines, data in zip(text, (old, new)))
        return "too long to show line by line: " + ", then ".join(sizes)
    return "\n".join(difflib.unified_diff(*text, f"current {rel}", f"proposed {rel}", lineterm="", n=2))


def _staged_changes(staged: Stage, merged: dict[str, bytes] | None = None, text: bool = True) -> list[Change]:
    """The changes of a stage, or of the merged files. text: with the comparison to show."""
    current = _theme_files(staged.root / "theme")
    proposed = _theme_files(staged.theme_dir) if merged is None else merged
    origin = _origin(staged.root)
    out = []
    for rel in sorted({*current, *proposed}):
        old, new = current.get(rel), proposed.get(rel)
        if old == new:
            continue
        kind = "added" if old is None else "removed" if new is None else "changed"
        out.append(Change(rel, kind, _author_changed(rel, current, origin), _change_text(rel, old, new) if text else ""))
    return out


def diff(stage_dir: Path, keep: set[str] = frozenset(), take: set[str] = frozenset()) -> list[Change]:
    """What applying the stage would change in the guide's theme/, file by file: before the
    author's decisions, or with them, as apply takes them."""
    if not (keep or take):
        return _staged_changes(load_stage(stage_dir))
    merged = merge(stage_dir, keep, take)
    return _staged_changes(merged.stage, merged.files)


# --- the hook of a gfm guide (contracts/theme-file.md) -----------------------------------------------------


def _script(root: Path) -> str:
    path = Path(root) / project_theme.HOOK_FILE
    return path.read_bytes().decode("utf-8", "surrogateescape") if path.is_file() else ""


def hook_lines(root: Path) -> str:
    """The lines a gfm guide's pandoc/render.sh lacks to apply a theme ("" when it has them,
    and for the other formats). They come from the scaffold of a new guide."""
    if _guide_adapter(root).format != "gfm" or project_theme.HOOK_RE.search(_script(root)):
        return ""
    text = (ADAPTERS_DIR / "gfm" / "scaffold" / project_theme.HOOK_FILE).read_text(encoding="utf-8")
    return text[text.index("# The project theme"):text.rindex("echo ")]


def _with_hook(root: Path) -> str:
    """pandoc/render.sh with the hook before its last line. Only the script of the scaffold is
    changed: the lines use its variables, and the last line must be its closing message."""
    text, lines = _script(root), hook_lines(root)
    if not lines:
        return text
    body, last = re.fullmatch(r"(.*?)([^\n]*\n?)", text.rstrip("\n") + "\n" if text else "", re.S).groups()
    path = Path(root).resolve() / project_theme.HOOK_FILE
    if path.resolve() != path or not last.startswith("echo ") \
            or not all(re.search(rf"^{name}=", text, re.M) for name in ("here", "out")):
        raise PackError(f"{project_theme.HOOK_FILE}: not the script of the scaffold; add the lines by hand, where the "
                        f"pages are rendered:\n{lines}")
    return body + lines + last


# --- applying it (FR-025, FR-030) ------------------------------------------------------------------------


def _theme_block(staged: Stage, newline: str) -> str:
    lines = ["theme:                           # written by adoption; do not edit"]
    for key in ORIGIN_KEYS:
        value = getattr(staged, key)            # a name such as 123 or no needs quotes in YAML
        lines.append(f"  {key}: {value if yaml.safe_load(value) == value else json.dumps(value)}")
    lines += ["  files:                         # as adopted, not as changed later"]
    lines += [f"    {rel if rel[0].isalpha() else json.dumps(rel)}: {sha}" for rel, sha in sorted(staged.files.items())]
    return newline.join(lines) + newline


def _edit_guide(staged: Stage) -> str:
    """guide.yaml with the new origin and without the migrated branding settings; edited as
    text, so comments stay, and compared as data, so nothing else changes."""
    text, data = _guide_file(staged.root)
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    want = {key: value for key, value in data.items() if key != "theme"} if staged.pack else dict(data)
    if staged.branding_removed:
        want["branding"] = {k: v for k, v in data["branding"].items() if k not in staged.branding_removed}
        start, end = _block_span(lines, "branding")
        body = lines[start + 1:end]
        indent = next((line[:len(line) - len(line.lstrip())] for line in body
                       if line.strip() and not line.lstrip().startswith("#")), "")
        drop = re.compile(rf"""{re.escape(indent)}(["']?)({'|'.join(staged.branding_removed)})\1\s*:""")
        lines[start + 1:end] = [line for line in body if not (indent and drop.match(line))]
        if not want["branding"]:                # nothing else was set: the block goes as well
            del want["branding"]
            lines[slice(*_block_span(lines, "branding"))] = []
    if staged.pack:
        block = _theme_block(staged, newline)
        want["theme"] = yaml.safe_load(block)["theme"]
        span = _block_span(lines, "theme")
        if span:
            lines[slice(*span)] = [block]
        else:
            if lines and not lines[-1].endswith("\n"):
                lines[-1] += newline
            lines += [newline, block]
    result = "".join(lines)
    try:
        same = yaml.safe_load(result) == want
    except yaml.YAMLError:
        same = False
    if not same:
        raise PackError("guide.yaml: cannot be edited as text without changing something else; write its blocks "
                        "in the plain indented form of the template")
    return result


@dataclass
class Merged:
    """The theme an approved stage gives the guide."""
    stage: Stage
    files: dict[str, bytes]
    carried: list[str]              # files the new version drops and a kept file still needs


def merge(stage_dir: Path, keep: set[str] = frozenset(), take: set[str] = frozenset()) -> Merged:
    """The staged theme with the author's decisions; writes nothing. apply, diff, and the
    preview all show or write this.

    A file the author changed since the last adoption needs a decision: keep leaves it, take
    replaces it with the pack's. What a kept file names (the fonts, licenses, and stylesheets
    of theme.yaml, and what those refer to) stays as well when the new version drops it.
    Raises PackError when a decision is missing, or when the guide or the stage changed.
    """
    staged = load_stage(stage_dir)
    root, keep, take = staged.root, set(keep), set(take)
    if _guide_state(root) != staged.guide_state:
        raise PackError("the guide's theme changed since the stage was made; stage the pack again")
    if {rel: _sha(data) for rel, data in _theme_files(staged.theme_dir).items()} != staged.staged:
        raise PackError("the staged files were changed by hand; stage the pack again and use fill")
    asked = {change.path for change in _staged_changes(staged, text=False) if change.author_changed}
    if both := sorted(keep & take):
        raise PackError(f"{project_theme.printable(both[0])}: --keep and --take exclude each other")
    if unknown := sorted((keep | take) - asked):
        raise PackError("\n".join(f"{project_theme.printable(rel)}: not a file you changed; no choice needed" for rel in unknown))
    if undecided := sorted(asked - keep - take):
        raise PackError("\n".join(f"{rel}: changed since it was adopted; choose --keep {rel} or --take {rel}"
                                  for rel in map(project_theme.printable, undecided)))
    current, merged = _theme_files(root / "theme"), _theme_files(staged.theme_dir)
    for rel in keep:
        merged.pop(rel, None)
        if rel in current:
            merged[rel] = current[rel]
    carried: list[str] = []
    todo = [rel for rel in keep if rel in current]
    while todo:
        needed = project_theme.named_files(rel := todo.pop(), current[rel])
        if PurePosixPath(rel).suffix.lower() in project_theme.FONT_FORMATS:
            needed = _licenses_next_to(rel, current)
        for name in sorted(needed):
            if name in current and name not in merged and name not in take:
                merged[name] = current[name]
                carried.append(name)
                todo.append(name)
    seen: dict[str, str] = {}
    for rel in sorted(merged):                  # one file on many systems, two on others
        if (other := seen.setdefault(rel.casefold(), rel)) != rel:
            raise PackError(f"{project_theme.printable(other)} and {project_theme.printable(rel)}: file names that differ "
                            "only in case; take the pack's theme.yaml, or rename yours first")
    return Merged(staged, merged, sorted(carried))


def _licenses_next_to(rel: str, files: dict[str, bytes]) -> set[str]:
    """A stylesheet can use a font theme.yaml does not list; its license has to stay with it."""
    folder = PurePosixPath(rel).parent
    return {name for name in files if PurePosixPath(name).parent == folder
            and PurePosixPath(name).suffix.lower() in project_theme.LICENSES}


def apply(stage_dir: Path, keep: set[str] = frozenset(), take: set[str] = frozenset(), add_hook: bool = False) -> None:
    """Write a staged theme with the author's decisions (merge) into the guide: theme/, the
    `theme` block of guide.yaml, and with add_hook the lines a gfm guide from before toolkit
    0.10.0 lacks in pandoc/render.sh. Raises PackError, and changes nothing, when the result
    does not pass the guide's validation, which includes that hook.
    """
    merged = merge(stage_dir, keep, take)
    root = merged.stage.root
    old_script = _script(root)
    script = _with_hook(root) if add_hook else old_script
    if hook_lines(root) and not add_hook:
        raise PackError(f"{project_theme.HOOK_FILE}: does not apply the project theme; `diff` shows the missing lines, and "
                        "--add-hook adds them")
    text = _edit_guide(merged.stage)
    if problems := _merged_problems(root, merged.files, text, script):
        raise PackError(_lines(problems))
    _replace(root, merged.files, text, script if script != old_script else None)


def _replace(root: Path, files: dict[str, bytes], guide_text: str, script_text: str | None = None) -> None:
    """Swap theme/, guide.yaml, and, when given, pandoc/render.sh. Everything is written next
    to its place first and renamed then; a failure puts the old files back."""
    target, guide = root / project_theme.THEME_DIR, root / "guide.yaml"
    fresh, old = root / f".theme.new-{os.getpid()}", root / f".theme.old-{os.getpid()}"
    guide_tmp = root / f".guide.yaml.new-{os.getpid()}"
    script = root / project_theme.HOOK_FILE
    script_tmp, old_script = (script.with_name(f".render.sh.{name}-{os.getpid()}") for name in ("new", "old"))
    moved = placed = saved = False
    try:
        shutil.rmtree(fresh, ignore_errors=True)
        _write_files(files, fresh)
        guide_tmp.write_bytes(guide_text.encode("utf-8"))
        shutil.copymode(guide, guide_tmp)
        if script_text is not None:
            script_tmp.write_bytes(script_text.encode("utf-8", "surrogateescape"))
            shutil.copymode(script, script_tmp)
            shutil.copy2(script, old_script)
            saved = True                        # only now: a backup that failed must never go back
            os.replace(script_tmp, script)
        if target.exists():
            target.rename(old)
            moved = True
        fresh.rename(target)
        placed = True
        os.replace(guide_tmp, guide)
    except BaseException:
        try:
            if saved:
                old_script.rename(script)
        finally:
            if placed:
                shutil.rmtree(target, ignore_errors=True)
            if moved:
                old.rename(target)
        raise
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
        for path in (guide_tmp, script_tmp, old_script):
            path.unlink(missing_ok=True)
    shutil.rmtree(old, ignore_errors=True)


# --- drafting (FR-028) ---------------------------------------------------------------------------------


def fill(stage_dir: Path, values: dict[str, str]) -> Stage:
    """Set options the mapping left open in a staged theme. Only those options can be set,
    and again as long as the stage is not applied. A header text color or accent also goes
    to the PDF, when it can be read there: on the title band, or on the white page."""
    staged = load_stage(stage_dir)
    if refused := sorted(set(values) - set(staged.fillable)):
        raise PackError("\n".join(f"{name}: not an option the mapping left open"
                                  + (f" (open: {', '.join(staged.fillable)})" if staged.fillable else "")
                                  for name in refused))
    adapter = _guide_adapter(staged.root)
    path = staged.theme_dir / "theme.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for name, value in values.items():
        key, _, option = name.rpartition(".")
        is_rule = adapter.colors[option].type == "rule"
        data.setdefault(key or "colors", {})[option] = yaml.safe_load(value) if is_rule else value
    parsed, problems = project_theme.parse(data, adapter, staged.theme_dir)
    if parsed is None:
        raise PackError(_lines(problems))
    band = parsed.pdf.get("band_background") or parsed.colors.get("header_background") or "#ffffff"
    for name, key, back in (("header_text", "band_text", band), ("accent", "accent", "#ffffff")):
        if name in values:
            parsed.pdf.pop(key, None)
            if project_theme.contrast(parsed.colors[name], back) >= project_theme.MIN_CONTRAST:
                parsed.pdf[key] = parsed.colors[name]
    text = project_theme.dump(parsed)
    path.write_bytes(text.encode())
    staged.gaps = [gap for gap in staged.gaps if gap.option not in values]
    staged.files["theme.yaml"] = staged.staged["theme.yaml"] = _sha(text.encode())  # the draft is what gets adopted
    staged.save()
    return staged


def stage_warnings(staged: Stage) -> list[str]:
    """Contrast warnings of a staged theme."""
    adapter = _guide_adapter(staged.root)
    parsed, _ = project_theme._load(staged.dir, adapter)
    return [f"{loc}: warning: {msg}" for loc, msg in project_theme._warnings(staged.root, parsed, adapter)
            if loc.startswith(project_theme.THEME_FILE)] if parsed else []


# --- status and migration (FR-016, FR-030) -------------------------------------------------------------------


@dataclass
class Status:
    state: str                      # none, hand-written, current, update, or unknown
    name: str = ""
    old: str = ""
    new: str = ""
    reason: str = ""

    def __str__(self) -> str:
        return " ".join(part for part in (self.state, self.name, self.old, self.new, self.reason) if part)


def status(root: Path, catalog: Catalog | None = None) -> Status:
    """Where the guide's theme comes from and whether its pack has a newer version. The
    version of a built-in pack is the installed plugin's."""
    if not project_theme.exists(root):
        return Status("none")
    origin = _origin(root)
    if origin is None:
        return Status("hand-written")
    name, old = str(origin.get("pack")), str(origin.get("version"))
    try:
        if origin.get("source") == "builtin":
            if name not in BUILTIN:
                return Status("unknown", name, reason="not a built-in pack of this plugin")
            new = load_pack(THEMES_DIR / name).manifest.version
        else:
            entry = (catalog or Catalog()).entries().get(name)
            if entry is None:
                return Status("unknown", name, reason="no longer in the catalog")
            new = entry.manifest.version
    except CatalogError as err:
        return Status("unknown", name, reason=f"catalog unreachable: {err}")
    if VERSION_RE.fullmatch(old) and _version(new) > _version(old):
        return Status("update", name, old, new)
    return Status("current")


def migrate(root: Path, out: Path) -> Stage:
    """Stage the project theme that equals the guide's `branding.theme` and `branding.color`:
    the built-in pack of that look plus the accent, and the removal of the two settings.

    The recorded checksums are the pack's own, so the accent counts as the author's change
    and a later update of the pack asks before it touches it. A guide that already has a
    project theme keeps it, and only the two settings go.
    """
    root = Path(root).resolve()
    adapter = _guide_adapter(root)
    branding = _guide_file(root)[1].get("branding")
    removed = [key for key in ("theme", "color") if isinstance(branding, dict) and key in branding]
    if not removed:
        raise PackError("guide.yaml has no branding.theme or branding.color; nothing to migrate")
    if project_theme.exists(root):
        files, origin = _theme_files(root / "theme"), (None, "", "", "")
        sums: dict[str, str] = {}
    else:
        name = "neutral" if branding.get("theme") == "neutral" else "base"
        pack = load_pack(THEMES_DIR / name)
        files, origin = _native_files(pack, adapter.format), (name, pack.manifest.version, "builtin", "native")
        sums = {rel: _sha(data) for rel, data in sorted(files.items())}
        color = branding.get("color")
        if color is not None:
            if not isinstance(color, str) or not project_theme.COLOR_RE.fullmatch(color):
                raise PackError(f"guide.yaml:branding.color: must be a #rrggbb color (got {project_theme._got(color)})")
            parsed, problems = _theme_problems(files, adapter)
            if parsed is None:
                raise PackError(_lines(problems))
            parsed.colors.update(accent=color.lower(), accent_hover=project_theme.shade(color, 0.75))
            files["theme.yaml"] = project_theme.dump(parsed).encode()
    root, out = _open_stage(root, out)
    staged = Stage(out, root, *origin, files=sums, guide_state=_guide_state(root), branding_removed=removed)
    if problems := _merged_problems(root, files, _edit_guide(staged)):
        raise PackError(_lines(problems))
    staged.write(files)
    return staged


# --- CLI -----------------------------------------------------------------------------------------------


def _print_listing(listing: Listing, fmt: str) -> None:
    groups = (("Built-in packs", listing.builtin), (f"Packs for {fmt}", listing.declared),
              (f"Other packs (their authors do not name {fmt})", listing.other))
    for title, packs in groups:
        if packs:
            print(f"{title}:")
        for pack in packs:
            print(f"  {pack.name} {pack.version} [{pack.state}] {pack.title}: {pack.description}")
            if pack.preview:
                print(f"    preview: {pack.preview}")


def _print_stage(staged: Stage) -> None:
    what = f"{staged.pack} {staged.version} ({staged.source}, {staged.variant})" if staged.pack else "the current theme"
    print(f"staged {what} in {staged.dir}")
    for gap in staged.gaps:
        print(f"gap {gap.option}: {gap.reason}" + (f" (the pack has {gap.value})" if gap.value else ""))
    if staged.branding_removed:
        print("removes from guide.yaml: " + ", ".join(f"branding.{key}" for key in staged.branding_removed))
    for line in stage_warnings(staged):
        print(line)


def _pairs(items: list[str]) -> dict[str, str]:
    out = {}
    for item in items:
        name, sep, value = item.partition("=")
        if not sep or not name:
            raise PackError(f"{item}: use OPTION=VALUE", code=2)
        out[name] = value
    return out


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Theme packs for guide projects")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list", help="the packs for a format")
    p.add_argument("--format", required=True, choices=FORMATS)
    p.add_argument("--json", action="store_true")
    p.add_argument("--previews", type=Path, help="write the preview images of the packs for the format here")
    p = sub.add_parser("stage", help="write the theme a pack gives the guide into a directory outside it")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--pack", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--no-native", action="store_true", help="skip a native variant made for another contract")
    p = sub.add_parser("fill", help="set options the mapping left open")
    p.add_argument("--stage", type=Path, required=True)
    p.add_argument("values", nargs="+", metavar="OPTION=VALUE")
    show = sub.add_parser("diff", help="what applying a stage would change")
    p = sub.add_parser("apply", help="write a staged theme into the guide")
    p.add_argument("--add-hook", action="store_true",
                   help="also add the lines pandoc/render.sh lacks (gfm guides from before toolkit 0.10.0)")
    for command in (show, p):
        command.add_argument("--stage", type=Path, required=True)
        command.add_argument("--keep", action="append", default=[], metavar="PATH", help="leave a file you changed as it is")
        command.add_argument("--take", action="append", default=[], metavar="PATH", help="replace a file you changed")
    p = sub.add_parser("status", help="the origin of the guide's theme and a newer version of its pack")
    p.add_argument("--root", type=Path, required=True)
    p = sub.add_parser("migrate", help="stage a theme that replaces branding.theme and branding.color")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("check", help="check a pack")
    p.add_argument("dir", type=Path)
    p.add_argument("--build", action="store_true", help="also build a sample guide for every native and mapped backend")
    p = sub.add_parser("index", help="check all packs below a directory and write the catalog")
    p.add_argument("dir", type=Path)
    p.add_argument("--out", type=Path, required=True)
    return parser


def _run(args: argparse.Namespace) -> int:
    if args.cmd == "list":
        listing = list_packs(args.format, adapter_theme(args.format), previews=args.previews)
        if args.json:
            print(json.dumps(asdict(listing), indent=2, ensure_ascii=False))
        else:
            _print_listing(listing, args.format)
        if listing.error:
            print(f"catalog unreachable: {listing.error}", file=sys.stderr)
        if listing.previews_error:
            print(f"previews not available: {listing.previews_error}", file=sys.stderr)
        for line in listing.ignored:
            print(f"catalog entry ignored: {line}", file=sys.stderr)
    elif args.cmd == "stage":
        _print_stage(stage(args.root, args.pack, args.out, native=not args.no_native))
    elif args.cmd == "fill":
        _print_stage(fill(args.stage, _pairs(args.values)))
    elif args.cmd == "diff":
        keep, take = set(args.keep), set(args.take)
        merged = merge(args.stage, keep, take) if keep or take else None
        changes = _staged_changes(merged.stage, merged.files) if merged else diff(args.stage)
        for rel in merged.carried if merged else []:
            print(f"kept {project_theme.printable(rel)} (a file you keep refers to it)")
        for change in changes:
            print(f"{change.kind} {project_theme.printable(change.path)}" + (" (you changed it since it was adopted)" if change.author_changed
                                                    else ""))
            print("".join(f"    {project_theme.printable(line)}\n" for line in change.text.splitlines()), end="")
        if not changes:
            print("no file of theme/ changes")
        if lines := hook_lines(load_stage(args.stage).root):
            print(f"changed {project_theme.HOOK_FILE} (applies the theme; apply --add-hook adds these lines)")
            print("".join(f"    {line}\n" for line in lines.splitlines()), end="")
    elif args.cmd == "apply":
        apply(args.stage, set(args.keep), set(args.take), args.add_hook)
        print(f"applied to {load_stage(args.stage).root}")
    elif args.cmd == "status":
        print(status(args.root))
    elif args.cmd == "migrate":
        _print_stage(migrate(args.root, args.out))
    elif args.cmd == "check":
        problems, states = check_pack(args.dir, args.build)
        if problems:
            raise PackError(_lines(problems))
        for fmt, state in states.items():
            print(f"{fmt}: {state}")
    elif args.cmd == "index":
        build_index(args.dir, args.out)
        print(f"wrote {args.out / INDEX}")
    return 0


def main(argv: list[str] | None = None) -> int:
    if not THEMES_DIR.is_dir():         # the toolkit is copied into guides as a whole
        print("themepack.py runs from the cc-guide plugin, not from a guide project", file=sys.stderr)
        return 1
    project_theme.exit_on_signals()     # so that temporary directories go
    try:
        return _run(_parser().parse_args(argv))
    except PackError as err:
        print(f"catalog unreachable: {err}" if isinstance(err, CatalogError) else err, file=sys.stderr)
        return err.code


if __name__ == "__main__":
    sys.exit(main())
