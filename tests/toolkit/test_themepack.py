"""guide/toolkit/themepack.py: packs, catalog, adoption, updates, migration (specs/010-theme-packs)."""
import contextlib
import http.server
import json
import os
import shutil
import socket
import threading
import time
import tracemalloc
import zipfile
from pathlib import Path

import pytest
import yaml

import guidecfg
import theme
import themepack

REPO = Path(__file__).resolve().parents[2]
PACKS = REPO / "tests" / "fixtures" / "themes" / "packs"
NAMES = ("antora-only", "both", "low-contrast", "mkdocs-only")


@pytest.fixture
def packs(tmp_path) -> Path:
    """An editable copy of the fixture packs."""
    return Path(shutil.copytree(PACKS, tmp_path / "packs"))


def edit(path: Path, change) -> None:
    data = yaml.safe_load(path.read_text())
    change(data)
    path.write_text(yaml.safe_dump(data, sort_keys=False))


# --- load_pack and the index (T019, contracts/pack-format.md) ------------------------------------


@pytest.mark.parametrize("name", NAMES)
def test_load_fixture_packs(name):
    pack = themepack.load_pack(PACKS / name)
    assert pack.manifest.name == name and set(pack.intent["colors"]) == set(theme.INTENT_ROLES)


def lines_of(path: Path) -> list[str]:
    with pytest.raises(themepack.PackError) as err:
        themepack.load_pack(path)
    assert err.value.code == 1
    return str(err.value).splitlines()


@pytest.mark.parametrize("change,line", [
    (lambda d: d.update(schema=2), "pack.yaml:schema: unsupported schema version 2 (expected 1)"),
    (lambda d: d.update(name="Both"), "pack.yaml:name: must be 2 to 40 of a-z, 0-9, and -, without a leading - (got Both)"),
    (lambda d: d.update(name="x"), "pack.yaml:name: must be 2 to 40 of a-z, 0-9, and -, without a leading - (got x)"),
    (lambda d: d.update(name="-x"), "pack.yaml:name: must be 2 to 40 of a-z, 0-9, and -, without a leading - (got -x)"),
    (lambda d: d.update(name="other"), "pack.yaml:name: must equal the directory name both (got other)"),
    (lambda d: d.pop("title"), "pack.yaml:title: must be one non-empty line of text"),
    (lambda d: d.update(description="a\nb"), "pack.yaml:description: must be one non-empty line of text"),
    (lambda d: d.update(description="x" * 121), "pack.yaml:description: must have at most 120 characters (got 121)"),
    (lambda d: d.update(version="1.2"), "pack.yaml:version: must be MAJOR.MINOR.PATCH (got 1.2)"),
    (lambda d: d.update(version=1.2), "pack.yaml:version: must be MAJOR.MINOR.PATCH (got 1.2)"),
    (lambda d: d.pop("author"), "pack.yaml:author: must be one non-empty line of text"),
    (lambda d: d.pop("license"), "pack.yaml:license: must be one non-empty line of text"),
    (lambda d: d.update(backends={}), "pack.yaml:backends: must name at least one backend"),
    (lambda d: d["backends"]["antora"].update(variant="own"),
     "pack.yaml:backends.antora.variant: must be native, mapped, or drafted (got own)"),
    (lambda d: d["backends"]["antora"].update(contract="1"),
     "pack.yaml:backends.antora.contract: must be a contract number (got 1)"),
    (lambda d: d["backends"]["antora"].pop("preview"), "pack.yaml:backends.antora.preview: required"),
    (lambda d: d["backends"]["antora"].update(preview="previews/none.png"),
     "pack.yaml:backends.antora.preview: file not found: previews/none.png"),
    (lambda d: d.update(hooks="x"), "pack.yaml:hooks: unknown key"),
])
def test_manifest_rules(change, line, packs):
    edit(packs / "both" / "pack.yaml", change)
    assert lines_of(packs / "both") == [line]


def test_intent_rules(packs):
    edit(packs / "both" / "intent.yaml", lambda d: (d["colors"].pop("text"), d["fonts"].pop("code")))
    assert lines_of(packs / "both") == ["intent.yaml:colors.text: required", "intent.yaml:fonts.code: required"]
    (packs / "both" / "intent.yaml").unlink()
    assert lines_of(packs / "both") == ["intent.yaml: missing"]


def test_missing_manifest(tmp_path):
    assert lines_of(tmp_path) == ["pack.yaml: missing"]


def test_index_is_reproducible(tmp_path):
    for out in ("a", "b"):
        themepack.build_index(PACKS, tmp_path / out)
    files = sorted(p.name for p in (tmp_path / "a").iterdir())
    assert files == ["antora-only-1.0.0-antora.png", "antora-only-1.0.0.zip", "both-1.2.0-antora.png",
                     "both-1.2.0-mkdocs.png", "both-1.2.0.zip", "index.json", "low-contrast-1.0.0-antora.png",
                     "low-contrast-1.0.0.zip", "mkdocs-only-1.0.0-mkdocs.png", "mkdocs-only-1.0.0.zip"]
    assert all((tmp_path / "a" / f).read_bytes() == (tmp_path / "b" / f).read_bytes() for f in files)
    index = json.loads((tmp_path / "a" / "index.json").read_text())
    entry = next(p for p in index["packs"] if p["manifest"]["name"] == "both")
    assert index["schema"] == 1 and entry["archive"] == "both-1.2.0.zip"
    assert entry["intent"] == yaml.safe_load((PACKS / "both" / "intent.yaml").read_text())
    assert entry["files"]["fonts/Karla-VF.woff2"] == themepack._sha((PACKS / "both/fonts/Karla-VF.woff2").read_bytes())
    assert "variants/antora/theme.yaml" in entry["files"] and "previews/antora.png" in entry["files"]
    image = PACKS / "both" / "previews" / "mkdocs.png"
    assert entry["previews"]["mkdocs"] == {"file": "both-1.2.0-mkdocs.png", "sha256": themepack._sha(image.read_bytes())}
    assert set(entry["previews"]) == {"antora", "mkdocs"}
    assert (tmp_path / "a" / "both-1.2.0-mkdocs.png").read_bytes() == image.read_bytes()


@pytest.mark.parametrize("name", themepack.BUILTIN)
def test_index_refuses_reserved_names(name, packs, tmp_path):
    (packs / "both").rename(packs / name)
    edit(packs / name / "pack.yaml", lambda d: d.update(name=name))
    with pytest.raises(themepack.PackError, match=f"{name}: the name is reserved"):
        themepack.build_index(packs, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_files_of_an_undeclared_variant_fail(packs, tmp_path):
    folder = packs / "both" / "variants" / "gfm"
    folder.mkdir()
    (folder / "x.css").write_text('@import "https://x";')
    (packs / "both" / "variants" / "y.css").write_text("")
    message = "not part of a variant pack.yaml declares native"
    assert themepack.check_pack(packs / "both")[0] == [("variants/gfm/x.css", message), ("variants/y.css", message)]


def test_index_refuses_a_broken_pack(packs, tmp_path):
    (packs / "both" / "hook.sh").write_text("")
    with pytest.raises(themepack.PackError, match="both/hook.sh: file type not allowed in a theme"):
        themepack.build_index(packs, tmp_path / "out")
    assert not (tmp_path / "out").exists()


# --- built-in packs (T020, FR-014) ---------------------------------------------------------------

BUILTIN = REPO / "guide" / "themes"
FORMATS = ("antora", "mkdocs", "gfm")


@pytest.mark.parametrize("name", themepack.BUILTIN)
def test_builtin_packs_pass_the_check(name):
    pack = themepack.load_pack(BUILTIN / name)
    assert set(pack.manifest.backends) == set(FORMATS)
    problems, states = themepack.check_pack(BUILTIN / name)
    assert problems == []
    assert states == ({fmt: "native" for fmt in FORMATS} if name == "base"
                      else {"antora": "native", "mkdocs": "mapped", "gfm": "mapped"})


def test_neutral_fonts_equal_the_adapter_copies():
    own, adapter = BUILTIN / "neutral" / "fonts", REPO / "guide" / "adapters" / "antora" / "branding" / "fonts"
    names = sorted(p.name for p in own.iterdir())
    assert len(names) == 7 and names == sorted(p.name for p in adapter.iterdir() if p.suffix in (".woff2", ".txt"))
    assert all((own / name).read_bytes() == (adapter / name).read_bytes() for name in names)


@pytest.mark.parametrize("fmt", FORMATS)
def test_base_sets_nothing(fmt):
    pack = themepack.load_pack(BUILTIN / "base")
    files = themepack._native_files(pack, fmt)
    parsed, problems = themepack._theme_problems(files, themepack.adapter_theme(fmt))
    assert pack.intent is None and list(files) == ["theme.yaml"] and problems == [] and parsed.empty


def test_neutral_variant_sets_only_the_rule_and_the_fonts():
    files = themepack._native_files(themepack.load_pack(BUILTIN / "neutral"), "antora")
    parsed, _ = themepack._theme_problems(files, themepack.adapter_theme("antora"))
    assert parsed.colors == {"header_rule": theme.Rule("#ee0000", 3)}
    assert {role: font.family for role, font in parsed.fonts.items()} == {
        "heading": "Red Hat Display", "body": "Red Hat Text", "code": "Red Hat Mono"}
    assert set(parsed.pdf) == {"band_rule", "heading_font", "body_font", "code_font"}
    assert len(files) == 8


@pytest.mark.parametrize("fmt", ["mkdocs", "gfm"])
def test_neutral_maps_without_gaps(fmt):
    files, gaps = themepack._mapped_files(themepack.load_pack(BUILTIN / "neutral"), themepack.adapter_theme(fmt))
    assert gaps == [] and themepack._theme_problems(files, themepack.adapter_theme(fmt))[1] == []


# --- the catalog and the listing (T021, FR-021, FR-023, FR-024) ---------------------------------------


@pytest.fixture
def catalog(tmp_path) -> Path:
    """A catalog directory built from the fixture packs."""
    out = tmp_path / "catalog"
    themepack.build_index(PACKS, out)
    return out


def listing(fmt: str, location) -> themepack.Listing:
    return themepack.list_packs(fmt, themepack.adapter_theme(fmt), themepack.Catalog(str(location)))


def names(entries) -> list[tuple[str, str]]:
    return [(e.name, e.state) for e in entries]


@contextlib.contextmanager
def serve(handler):
    """A local HTTP server; handler(path) returns (status, headers, body)."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):   # noqa: N802
            status, headers, body = handler(self.path)
            self.send_response(status)
            for key, value in {"Content-Length": str(len(body)), **headers}.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


def files_in(directory: Path):
    def handler(path):
        file = directory / path.lstrip("/")
        return (200, {}, file.read_bytes()) if file.is_file() else (404, {}, b"")
    return handler


def test_order_for_mkdocs(catalog):
    found = listing("mkdocs", catalog)
    assert names(found.builtin) == [("base", "native"), ("neutral", "mapped")]
    assert names(found.declared) == [("mkdocs-only", "native"), ("both", "mapped")]
    assert names(found.other) == [("antora-only", "mapped"), ("low-contrast", "drafted")]
    assert found.error == "" and found.other[1].gaps[0].option == "accent"
    assert all(Path(e.preview).is_file() for e in found.builtin)


def test_a_native_variant_for_another_contract_is_listed_as_mapped(catalog):
    adapter = themepack.adapter_theme("antora")
    adapter.contract = 2
    found = themepack.list_packs("antora", adapter, themepack.Catalog(str(catalog)))
    assert dict(names(found.declared))["both"] == "mapped"


def test_catalog_over_http(catalog):
    with serve(files_in(catalog)) as url:
        assert names(listing("mkdocs", url).declared) == names(listing("mkdocs", catalog).declared)


def test_the_environment_names_the_catalog(catalog, monkeypatch):
    monkeypatch.setenv("CC_GUIDE_THEME_CATALOG", str(catalog))
    assert themepack.Catalog().location == str(catalog)
    monkeypatch.delenv("CC_GUIDE_THEME_CATALOG")
    assert themepack.Catalog().location == "https://github.com/rhuss/cc-guide-themes/releases/latest/download"


def error_of(location) -> str:
    found = listing("gfm", location)
    assert names(found.builtin) == [("base", "native"), ("neutral", "mapped")]
    assert found.declared == [] and found.other == [] and "\n" not in found.error
    return found.error


def test_unreachable_directory(tmp_path):
    assert error_of(tmp_path / "none").endswith("No such file or directory")


def test_unreachable_server_and_missing_index(tmp_path):
    with serve(files_in(tmp_path)) as url:
        assert error_of(url) == "HTTP status 404"
    assert "refused" in error_of(url).lower()


def test_a_server_that_never_answers(monkeypatch):
    monkeypatch.setattr(themepack, "OPEN_SECONDS", 0.3)
    release = threading.Event()
    with serve(lambda path: (release.wait(5), (200, {}, b"{}"))[1]) as url:
        start = time.monotonic()
        assert error_of(url) == "no answer within 0.3 s"
        assert time.monotonic() - start < 2
        release.set()


@pytest.mark.parametrize("text,error", [
    ("<html>", "index.json is not JSON"),
    ("[]", "index.json is not a catalog index"),
    ('{"schema": 1}', "index.json is not a catalog index"),
    ("[" * 100_000, "index.json is not JSON"),
    ('{"schema": 2, "packs": []}', "index.json has schema 2, this plugin reads 1; update the plugin"),
])
def test_unusable_index(text, error, tmp_path):
    (tmp_path / "index.json").write_text(text)
    assert error_of(tmp_path) == error


def change_index(catalog: Path, change) -> None:
    path = catalog / "index.json"
    index = json.loads(path.read_text())
    change(index["packs"])
    path.write_text(json.dumps(index))


def test_reserved_and_broken_entries_are_ignored(catalog):
    def change(packs):
        packs[0]["manifest"]["name"] = "neutral"
        packs[1]["intent"] = None
        packs.append("x")
    change_index(catalog, change)
    found = listing("antora", catalog)
    assert names(found.declared) == [("low-contrast", "native")] and len(found.ignored) == 3
    assert [e.source for e in found.builtin] == ["builtin", "builtin"]


def test_the_highest_version_wins(catalog):
    def change(packs):
        both = next(p for p in packs if p["manifest"]["name"] == "both")
        for version in ("1.10.0", "1.9.0"):
            packs.append({**both, "manifest": {**both["manifest"], "version": version}, "archive": f"both-{version}.zip"})
    change_index(catalog, change)
    assert [e.version for e in listing("antora", catalog).declared if e.name == "both"] == ["1.10.0"]


@pytest.mark.parametrize("url", ["http://example.com/themes", "ftp://example.com", "file:///tmp"])
def test_only_https(url):
    assert error_of(url) == f"{url}: only https URLs and directories are supported"


def test_redirect_to_plain_http_is_refused():
    with serve(lambda path: (302, {"Location": "http://example.com/index.json"}, b"")) as url:
        assert error_of(url) == "redirect to http://example.com/index.json refused (https only)"


def test_a_download_that_stops_early_is_no_broken_pack(catalog):
    body = (catalog / "index.json").read_bytes()
    with serve(lambda path: (200, {"Content-Length": str(len(body))}, body[:1000])) as url:
        assert error_of(url) == f"download interrupted after 1000 of {len(body)} bytes"


def test_a_download_has_a_size_limit(monkeypatch):
    monkeypatch.setattr(themepack, "MAX_BYTES", 100_000)
    with serve(lambda path: (200, {}, b"x" * 200_000)) as url:
        assert error_of(url) == "larger than 0 MB"


def test_a_download_that_trickles_has_a_deadline(monkeypatch):
    monkeypatch.setattr(themepack, "READ_SECONDS", 0.6)

    def trickle(server):
        connection, _ = server.accept()
        with connection, contextlib.suppress(OSError):
            connection.recv(4096)
            connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n")
            for _ in range(50):             # never silent long enough for the socket's own timeout
                connection.sendall(b"x")
                time.sleep(0.1)
    with socket.create_server(("127.0.0.1", 0)) as server:
        threading.Thread(target=trickle, args=(server,), daemon=True).start()
        start = time.monotonic()
        assert error_of(f"http://127.0.0.1:{server.getsockname()[1]}") == "not finished after 0.6 s"
        assert time.monotonic() - start < 3


def test_an_endless_version_is_ignored(catalog):
    def change(packs):
        both = next(p for p in packs if p["manifest"]["name"] == "both")
        version = "9" * 5000 + ".0.0"
        packs.append({**both, "manifest": {**both["manifest"], "version": version}, "archive": f"both-{version}.zip"})
    change_index(catalog, change)
    found = listing("antora", catalog)
    assert dict(names(found.declared))["both"] == "native" and len(found.ignored) == 1


def with_svg_preview(packs: Path, body: str) -> None:
    folder = packs / "both"
    (folder / "previews" / "mkdocs.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg">{body}</svg>')
    edit(folder / "pack.yaml", lambda d: d["backends"]["mkdocs"].update(preview="previews/mkdocs.svg"))


@pytest.mark.parametrize("body,shown", [("<g/>", True), ("<script>1</script>", False)])
def test_a_preview_with_code_is_not_shown(packs, tmp_path, monkeypatch, body, shown):
    with_svg_preview(packs, body)
    monkeypatch.setattr(themepack, "check_pack", lambda path, build=False: ([], {}))    # a catalog nobody checked
    themepack.build_index(packs, tmp_path / "out")
    found = themepack.list_packs("mkdocs", themepack.adapter_theme("mkdocs"), themepack.Catalog(str(tmp_path / "out")),
                                 tmp_path / "previews")
    assert bool(next(p for p in found.declared if p.name == "both").preview) is shown
    assert (tmp_path / "previews" / "both.svg").exists() is shown


def test_previews_stop_when_the_host_stops_answering(catalog, tmp_path, monkeypatch):
    monkeypatch.setattr(themepack, "OPEN_SECONDS", 0.5)
    asked, release = [], threading.Event()

    def handler(path):
        asked.append(path)
        if not path.endswith(".json"):
            release.wait(5)
        return files_in(catalog)(path)
    with serve(handler) as url:
        found = themepack.list_packs("mkdocs", themepack.adapter_theme("mkdocs"), themepack.Catalog(url),
                                     tmp_path / "previews")
        release.set()
    assert len(found.declared) == 2 and found.error == "" and found.previews_error == "no answer within 0.5 s"
    assert len(asked) == 2


def test_a_missing_image_costs_only_its_preview(catalog, tmp_path):
    (catalog / "both-1.2.0-mkdocs.png").unlink()

    def previews(location) -> dict[str, bool]:
        found = themepack.list_packs("mkdocs", themepack.adapter_theme("mkdocs"), themepack.Catalog(str(location)),
                                     tmp_path / "previews")
        assert found.previews_error
        return {p.name: bool(p.preview) for p in found.declared}
    assert previews(catalog) == {"both": False, "mkdocs-only": True}
    with serve(files_in(catalog)) as url:
        assert previews(url) == {"both": False, "mkdocs-only": True}


def test_an_entry_with_unusable_file_names_is_ignored(catalog):
    change_index(catalog, lambda packs: next(p for p in packs if p["manifest"]["name"] == "both")["files"].update(
        {"\x1b[2Jevil": "0" * 64}))
    found = listing("antora", catalog)
    assert "both" not in dict(names(found.declared)) and found.ignored == ["both: archive or checksums missing"]


def shown(location, tmp_path, fmt: str = "mkdocs") -> tuple[dict[str, bool], str]:
    """Which declared packs come with a preview, and previews_error."""
    found = themepack.list_packs(fmt, themepack.adapter_theme(fmt), themepack.Catalog(str(location)),
                                 tmp_path / "previews")
    assert all(Path(p.preview).is_file() for p in found.declared if p.preview)
    return {p.name: bool(p.preview) for p in found.declared}, found.previews_error


def test_previews_never_need_an_archive(catalog, tmp_path):
    for path in catalog.glob("*.zip"):
        path.unlink()
    asked = []

    def handler(path):
        asked.append(path.lstrip("/"))
        return files_in(catalog)(path)
    with serve(handler) as url:
        assert shown(url, tmp_path) == ({"both": True, "mkdocs-only": True}, "")
    # this format only, in the order of the listing
    assert asked == ["index.json", "mkdocs-only-1.0.0-mkdocs.png", "both-1.2.0-mkdocs.png"]


def test_a_changed_image_is_not_shown(catalog, tmp_path):
    with (catalog / "both-1.2.0-mkdocs.png").open("ab") as image:
        image.write(b"x")
    assert shown(catalog, tmp_path) == ({"both": False, "mkdocs-only": True},
                                        "both-1.2.0-mkdocs.png does not match the catalog index")


def test_an_image_has_a_size_limit(catalog, tmp_path, monkeypatch):
    monkeypatch.setattr(themepack, "PREVIEW_BYTES", 208)            # the image of both has exactly 208 bytes
    found, error = shown(catalog, tmp_path)
    assert found == {"both": True, "mkdocs-only": False} and "larger than" in error
    with serve(files_in(catalog)) as url:
        assert shown(url, tmp_path)[0] == {"both": True, "mkdocs-only": False}


def both_entry(catalog: Path, change) -> None:
    change_index(catalog, lambda packs: change(next(p for p in packs if p["manifest"]["name"] == "both")))


@pytest.mark.parametrize("change", [
    lambda e: e.pop("previews"), lambda e: e["previews"].pop("mkdocs"), lambda e: e.update(previews=[]),
    lambda e: e["previews"].update(mkdocs="both-1.2.0-mkdocs.png"),
    lambda e: e["previews"]["mkdocs"].update(file="../both-1.2.0-mkdocs.png"),
    lambda e: e["previews"]["mkdocs"].update(file="both-1.2.0-antora.png"),
    lambda e: e["previews"]["mkdocs"].update(file="both-1.2.0-mkdocs.html"),
    lambda e: e["previews"]["mkdocs"].update(sha256="x")])
def test_an_entry_without_a_usable_preview_is_listed_without_one(catalog, tmp_path, change):
    both_entry(catalog, change)
    assert shown(catalog, tmp_path) == ({"both": False, "mkdocs-only": True}, "")


def test_all_previews_together_have_a_deadline(catalog, tmp_path, monkeypatch):
    monkeypatch.setattr(themepack, "PREVIEWS_SECONDS", 0.6)

    def slow(path):
        if path.endswith(".png"):
            time.sleep(0.45)                                        # each one is within its own limits
        return files_in(catalog)(path)
    with serve(slow) as url:
        start = time.monotonic()
        found, error = shown(url, tmp_path)
        assert time.monotonic() - start < 1.5
    assert found == {"mkdocs-only": True, "both": False}
    assert error == "stopped after 0.6 s; the other packs are listed without a preview"


def test_the_deadline_is_named_next_to_an_earlier_failure(catalog, tmp_path, monkeypatch):
    monkeypatch.setattr(themepack, "PREVIEWS_SECONDS", 0.3)
    (catalog / "mkdocs-only-1.0.0-mkdocs.png").write_bytes(b"changed")

    def slow(path):
        if path.endswith("both-1.2.0-mkdocs.png"):
            time.sleep(0.6)
        return files_in(catalog)(path)
    with serve(slow) as url:
        found, error = shown(url, tmp_path)
    assert found == {"mkdocs-only": False, "both": False}
    assert error == ("mkdocs-only-1.0.0-mkdocs.png does not match the catalog index; "
                     "stopped after 0.3 s; the other packs are listed without a preview")


def test_a_preview_that_is_too_large_or_not_self_contained_fails_the_check(packs, monkeypatch):
    image = packs / "both" / "previews" / "mkdocs.png"
    image.write_bytes(b"x" * 2_000_001)
    assert check(packs / "both") == ["previews/mkdocs.png: a preview must have at most 2 MB"]
    image.write_bytes(b"x" * 2_000_000)
    assert check(packs / "both") == []
    with_svg_preview(packs, '<image href="antora.png"/>')            # a file of the pack, but not of the catalog
    assert check(packs / "both") == [
        "previews/mkdocs.svg: a preview is published on its own: reference to antora.png; only files inside theme/ are allowed"]


def test_previews_of_declared_packs(catalog, tmp_path):
    found = themepack.list_packs("mkdocs", themepack.adapter_theme("mkdocs"), themepack.Catalog(str(catalog)),
                                 tmp_path / "previews")
    assert [Path(e.preview).name for e in found.declared] == ["mkdocs-only.png", "both.png"]
    assert (tmp_path / "previews" / "both.png").read_bytes() == (PACKS / "both/previews/mkdocs.png").read_bytes()


# --- stage, diff, apply (T022, FR-025, FR-026) ----------------------------------------------------------------

GUIDE = """# My guide
schema: 1
title: "My guide"     # shown in the header
format: {fmt}
personas:
  - {{id: a, title: A, start: a}}

# The theme of this guide:

# A comment at the end
"""


@pytest.fixture
def guide(tmp_path):
    """guide(fmt, extra=""): a guide project with a vendored adapter, extra appended to guide.yaml."""
    def make(fmt: str = "antora", extra: str = "") -> Path:
        root = tmp_path / "guide"
        (root / "tools" / "guide").mkdir(parents=True)
        shutil.copy(REPO / "guide" / "adapters" / fmt / "adapter.yaml", root / "tools" / "guide" / "adapter.yaml")
        (root / "guide.yaml").write_text(GUIDE.format(fmt=fmt) + extra)
        (root / "baseline.yaml").write_text("captured: 2026-01-01\nsources:\n  - {id: s, repo: o/r, commit: "
                                            + "a" * 40 + "}\n")
        (root / "inputs.yaml").write_text("inputs: []\n")
        if fmt == "gfm":
            (root / "pandoc").mkdir()
            shutil.copy(REPO / "guide/adapters/gfm/scaffold/pandoc/render.sh", root / "pandoc" / "render.sh")
        return root
    return make


def snapshot(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def put(root: Path, name: str, tmp_path: Path, location=None, **kw) -> themepack.Stage:
    return themepack.stage(root, name, tmp_path / "stage", catalog=themepack.Catalog(str(location)), **kw)


def adopt(root: Path, name: str, tmp_path: Path, location=None, keep=(), take=()) -> None:
    themepack.apply(put(root, name, tmp_path, location).dir, set(keep), set(take))


def test_adopt_a_native_variant(guide, tmp_path, catalog):
    root = guide()
    before = snapshot(root)
    staged = put(root, "both", tmp_path, catalog)
    assert (staged.pack, staged.version, staged.source, staged.variant) == ("both", "1.2.0", "catalog", "native")
    assert staged.gaps == [] and snapshot(root) == before
    assert [(c.path, c.kind, c.author_changed) for c in themepack.diff(staged.dir)] == [
        ("fonts/Karla-OFL.txt", "added", False), ("fonts/Karla-VF.woff2", "added", False), ("theme.yaml", "added", False)]
    assert snapshot(root) == before
    themepack.apply(staged.dir)
    assert (root / "theme/theme.yaml").read_bytes() == (PACKS / "both/variants/antora/theme.yaml").read_bytes()
    origin = guidecfg.load_guide(root).theme
    assert (origin.pack, origin.version, origin.source, origin.variant) == ("both", "1.2.0", "catalog", "native")
    assert origin.files == {rel: themepack._sha((root / "theme" / rel).read_bytes()) for rel in (
        "theme.yaml", "fonts/Karla-OFL.txt", "fonts/Karla-VF.woff2")}
    assert guidecfg.validate(root) == ([], [])
    assert (root / "guide.yaml").read_text().startswith(before["guide.yaml"].decode())      # comments stay
    assert sorted(p.name for p in root.iterdir()) == ["baseline.yaml", "guide.yaml", "inputs.yaml", "theme", "tools"]


def test_adopt_a_mapped_variant(guide, tmp_path, catalog):
    root = guide("mkdocs")
    adopt(root, "both", tmp_path, catalog)
    assert guidecfg.load_guide(root).theme.variant == "mapped" and guidecfg.validate(root)[0] == []
    parsed = theme.load(root)
    assert parsed.alternate["accent"] == "#ff9e8a" and parsed.fonts["body"].family == "Karla"


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize("name", themepack.BUILTIN)
def test_adopt_a_builtin_pack_without_a_catalog(guide, tmp_path, fmt, name):
    root = guide(fmt)
    adopt(root, name, tmp_path, tmp_path / "no-catalog")
    assert guidecfg.validate(root) == ([], []) and guidecfg.load_guide(root).theme.source == "builtin"
    assert theme.load(root).empty is (name == "base")


@pytest.mark.parametrize("name,fmt", [("both", "antora"), ("both", "mkdocs"), ("neutral", "gfm")])
def test_two_adoptions_are_identical(guide, tmp_path, catalog, name, fmt):
    first = snapshot(put(guide(fmt), name, tmp_path, catalog).theme_dir)
    assert snapshot(put(tmp_path / "guide", name, tmp_path, catalog).theme_dir) == first


def refused(call, code: int = 1) -> str:
    with pytest.raises(themepack.PackError) as err:
        call()
    assert err.value.code == code
    return str(err.value)


def rewrite_zip(path: Path, change) -> None:
    """Rebuild an archive with change(files) applied to its {name: bytes}."""
    with zipfile.ZipFile(path) as zf:
        files = {info.filename: zf.read(info) for info in zf.infolist()}
    change(files)
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)


@pytest.mark.parametrize("change,reason", [
    (lambda f: f.update({"intent.yaml": f["intent.yaml"] + b"\n"}), "checksum of intent.yaml"),
    (lambda f: f.update({"extra.css": b"a{}"}), "unexpected file extra.css"),
    (lambda f: f.pop("intent.yaml"), "missing file intent.yaml"),
    (lambda f: f.update({"../evil.txt": b"x"}), "unsafe entry ../evil.txt"),
    (lambda f: f.update({"/evil.txt": b"x"}), "unsafe entry /evil.txt"),
])
def test_tampered_archives_are_refused(guide, tmp_path, catalog, change, reason):
    root = guide()
    rewrite_zip(catalog / "both-1.2.0.zip", change)
    before = snapshot(root)
    assert refused(lambda: put(root, "both", tmp_path, catalog)) == \
        f"pack both does not match the catalog index: {reason}"
    assert snapshot(root) == before and not (tmp_path / "evil.txt").exists()


def corrupt(path: Path) -> None:
    """Pack the files again with compression and break the first compressed stream."""
    with zipfile.ZipFile(path) as zf:
        files = {info.filename: zf.read(info) for info in zf.infolist()}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    data = bytearray(path.read_bytes())
    start = 30 + len(next(iter(files)))
    data[start:start + 6] = b"\xff" * 6
    path.write_bytes(data)


def test_a_corrupt_archive_is_refused(guide, tmp_path, catalog):
    corrupt(catalog / "both-1.2.0.zip")
    assert "not a readable archive" in refused(lambda: put(guide(), "both", tmp_path, catalog))


@pytest.mark.parametrize("method", [zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA])
def test_compression_that_unpacks_without_a_limit_is_refused(guide, tmp_path, catalog, method):
    path = catalog / "both-1.2.0.zip"
    with zipfile.ZipFile(path) as zf:
        files = {info.filename: zf.read(info) for info in zf.infolist()}
    with zipfile.ZipFile(path, "w", method) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    assert "unsupported compression" in refused(lambda: put(guide(), "both", tmp_path, catalog))


def republish(catalog: Path, change) -> None:
    """Change the archive of `both` and give the index the matching checksums."""
    rewrite_zip(catalog / "both-1.2.0.zip", change)
    with zipfile.ZipFile(catalog / "both-1.2.0.zip") as zf:
        sums = {info.filename: themepack._sha(zf.read(info)) for info in zf.infolist()}
    change_index(catalog, lambda packs: next(p for p in packs if p["manifest"]["name"] == "both").update(files=sums))


@pytest.mark.parametrize("change,reason", [
    (lambda f: f.update({"hook.sh": b"echo hi"}), "hook.sh: file type not allowed in a theme"),
    (lambda f: f.update({"pack.yaml": f["pack.yaml"].replace(b"title: ", b"title: Not ")}),
     "pack both: pack.yaml differs from the catalog index"),
])
def test_a_catalog_that_agrees_with_itself_is_still_checked(guide, tmp_path, catalog, change, reason):
    root = guide()
    republish(catalog, change)
    assert refused(lambda: put(root, "both", tmp_path, catalog)) == reason and not (root / "theme").exists()


def test_a_file_of_the_variant_wins_over_the_shared_one(guide, tmp_path, packs):
    own = packs / "both" / "variants" / "antora" / "fonts" / "Karla-OFL.txt"
    own.parent.mkdir()
    own.write_text("the variant's own license text")
    staged = put(guide(), "both", tmp_path, next_catalog(packs, tmp_path))
    assert (staged.theme_dir / "fonts" / "Karla-OFL.txt").read_text() == "the variant's own license text"


def test_links_and_junk_in_archives_are_refused(guide, tmp_path, catalog):
    root = guide()
    path = catalog / "both-1.2.0.zip"
    info = zipfile.ZipInfo("intent.yaml")
    info.create_system, info.external_attr = 3, 0o120777 << 16
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(info, "/etc/passwd")
    assert "unsafe entry intent.yaml" in refused(lambda: put(root, "both", tmp_path, catalog))
    path.write_bytes(b"not a zip")
    assert "not a readable archive" in refused(lambda: put(root, "both", tmp_path, catalog))


def test_large_packs_are_refused(guide, tmp_path, catalog, monkeypatch):
    monkeypatch.setattr(themepack, "MAX_BYTES", 15_000)
    entry = json.loads((catalog / "index.json").read_text())["packs"][0]
    data = (catalog / entry["archive"]).read_bytes()
    with pytest.raises(themepack.PackError, match="MB unpacked"):
        themepack._unpack("x", data, entry["files"])


def test_unknown_pack(guide, tmp_path, catalog):
    assert refused(lambda: put(guide(), "nope", tmp_path, catalog)) == "no pack nope in the catalog"


def test_native_variant_for_another_contract(guide, tmp_path, catalog):
    root = guide()
    edit(root / "tools/guide/adapter.yaml", lambda d: d["theme"].update(contract=2))
    message = refused(lambda: put(root, "both", tmp_path, catalog), code=3)
    assert "made for theme contract 1, the guide's toolkit has 2; use --no-native" in message
    assert not (tmp_path / "stage").exists()
    staged = put(root, "both", tmp_path, catalog, native=False)
    assert staged.variant == "mapped" and "contract: 2" in (staged.theme_dir / "theme.yaml").read_text()


def test_a_catalog_pack_is_adopted_whatever_other_backends_it_names(guide, tmp_path, packs, monkeypatch):
    # The plugin moves on to Antora contract 2: a pack made for contract 1 is still adopted for
    # MkDocs, and for Antora from its design intent; unknown backends do not matter either.
    out = next_catalog(packs, tmp_path)
    index = json.loads((out / "index.json").read_text())
    entry = next(p for p in index["packs"] if p["manifest"]["name"] == "both")
    folder = packs / "both"
    edit(folder / "pack.yaml", lambda d: d["backends"].update(
        hugo={"contract": 1, "variant": "mapped", "preview": "previews/antora.png"}))
    data, sums = themepack._archive(folder)
    (out / entry["archive"]).write_bytes(data)
    entry.update(manifest=yaml.safe_load((folder / "pack.yaml").read_text()), files=sums)
    (out / "index.json").write_text(json.dumps(index))
    adapters = Path(shutil.copytree(REPO / "guide" / "adapters", tmp_path / "adapters"))
    edit(adapters / "antora" / "adapter.yaml", lambda d: d["theme"].update(contract=2))
    monkeypatch.setattr(themepack, "ADAPTERS_DIR", adapters)
    root = guide("mkdocs")
    assert put(root, "both", tmp_path, out).variant == "mapped"
    shutil.copy(adapters / "antora" / "adapter.yaml", root / "tools" / "guide" / "adapter.yaml")
    edit(root / "guide.yaml", lambda d: d.update(format="antora"))
    refused(lambda: put(root, "both", tmp_path, out), code=3)
    assert put(root, "both", tmp_path, out, native=False).variant == "mapped"


@pytest.mark.parametrize("name", ["123", "2026-01-01", "no"])
def test_pack_names_that_yaml_reads_as_something_else(guide, tmp_path, packs, name):
    (packs / "both").rename(packs / name)
    edit(packs / name / "pack.yaml", lambda d: d.update(name=name))
    themepack.build_index(packs, tmp_path / "out")
    root = guide()
    adopt(root, name, tmp_path, tmp_path / "out")
    assert guidecfg.validate(root)[0] == [] and guidecfg.load_guide(root).theme.pack == name


def test_a_stage_edited_by_hand_is_refused(guide, tmp_path, catalog):
    root = guide()
    staged = put(root, "both", tmp_path, catalog)
    path = staged.theme_dir / "theme.yaml"
    path.write_text(path.read_text().replace("#a83a26", "#112233"))
    before = snapshot(root)
    assert "changed by hand" in refused(lambda: themepack.apply(staged.dir))
    assert snapshot(root) == before


def test_a_toolkit_without_themes_asks_for_the_refresh(guide, tmp_path):
    root = guide()
    edit(root / "tools/guide/adapter.yaml", lambda d: d.pop("theme"))
    assert "refresh the toolkit" in refused(lambda: put(root, "base", tmp_path))


def test_the_stage_must_be_outside_the_guide(guide, tmp_path):
    root = guide()
    for out in (root, root / "build" / "stage", tmp_path):
        assert "must be outside the guide project" in refused(lambda: themepack.stage(root, "base", out))
    (tmp_path / "used").mkdir()
    (tmp_path / "used" / "x").write_text("")
    assert "not empty and not a stage" in refused(lambda: themepack.stage(root, "base", tmp_path / "used"))


@pytest.mark.parametrize("change", [
    lambda root: (root / "theme" / "theme.yaml").write_text("changed"),
    lambda root: (root / "theme" / "new.css").write_text(""),
    lambda root: (root / "guide.yaml").write_text((root / "guide.yaml").read_text().replace("variant: native", "variant: mapped")),
])
def test_a_guide_changed_after_the_stage(guide, tmp_path, change):
    root = guide()
    adopt(root, "neutral", tmp_path)
    staged = put(root, "base", tmp_path)
    change(root)
    before = snapshot(root)
    assert "changed since the stage was made" in refused(lambda: themepack.apply(staged.dir))
    assert snapshot(root) == before


def test_branding_theme_needs_the_migration(guide, tmp_path):
    root = guide(extra="branding:\n  wordmark: G\n  theme: neutral\n")
    assert "run `themepack.py migrate` first" in refused(lambda: put(root, "base", tmp_path))


def test_a_wordmark_the_fonts_cannot_draw_is_refused(guide, tmp_path, catalog):
    root = guide(extra="branding:\n  wordmark: \"\u4e2d\"\n")
    assert 'no glyph for "\u4e2d"' in refused(lambda: put(root, "both", tmp_path, catalog))


def test_a_failed_apply_leaves_the_old_theme(guide, tmp_path, monkeypatch):
    root = guide()
    adopt(root, "neutral", tmp_path)
    staged = put(root, "base", tmp_path)
    before = snapshot(root)

    def fail(*args):
        raise OSError("disk full")
    monkeypatch.setattr(themepack.os, "replace", fail)
    with pytest.raises(OSError, match="disk full"):
        themepack.apply(staged.dir)
    assert snapshot(root) == before


def test_the_theme_block_is_replaced_in_place(guide, tmp_path):
    root = guide(extra="theme:\n  pack: old\n  # inside\n  version: 1.0.0\n# after\ndrift:\n  schedule: \"off\"\n")
    adopt(root, "base", tmp_path)
    text = (root / "guide.yaml").read_text()
    assert text.count("theme:") == 1 and "# inside" not in text and "old" not in text
    assert text.endswith("# after\ndrift:\n  schedule: \"off\"\n") and '"My guide"     # shown in the header' in text


def test_windows_line_ends_stay(guide, tmp_path):
    root = guide()
    path = root / "guide.yaml"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    adopt(root, "base", tmp_path)
    assert b"\n" not in path.read_bytes().replace(b"\r\n", b"") and guidecfg.validate(root)[0] == []


def test_a_linked_theme_directory_is_refused(guide, tmp_path):
    root = guide()
    (tmp_path / "elsewhere").mkdir()
    (root / "theme").symlink_to(tmp_path / "elsewhere")
    assert "links are not allowed" in refused(lambda: put(root, "base", tmp_path))


def test_cli_adoption(guide, tmp_path, catalog, monkeypatch, capsys):
    monkeypatch.setenv("CC_GUIDE_THEME_CATALOG", str(catalog))
    root = guide("mkdocs")
    out = str(tmp_path / "stage")
    assert themepack.main(["list", "--format", "mkdocs"]) == 0
    assert "  mkdocs-only 1.0.0 [native] MkDocs Only: Plum header for MkDocs guides.\n" in capsys.readouterr().out
    assert themepack.main(["stage", "--root", str(root), "--pack", "low-contrast", "--out", out]) == 0
    assert "gap accent: contrast 2.2:1 on page_background" in capsys.readouterr().out
    assert themepack.main(["stage", "--root", str(root), "--pack", "both", "--out", out]) == 0
    assert themepack.main(["diff", "--stage", out]) == 0
    assert "added theme.yaml\n" in capsys.readouterr().out
    assert themepack.main(["apply", "--stage", out]) == 0
    assert themepack.main(["status", "--root", str(root)]) == 0
    assert capsys.readouterr().out.endswith("current\n")
    assert themepack.main(["stage", "--root", str(root), "--pack", "nope", "--out", out]) == 1
    with pytest.raises(SystemExit) as err:
        themepack.main(["list", "--format", "word"])
    assert err.value.code == 2


def test_cli_list_without_a_catalog(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CC_GUIDE_THEME_CATALOG", str(tmp_path / "none"))
    assert themepack.main(["list", "--format", "gfm", "--json"]) == 0
    out, err = capsys.readouterr()
    assert [p["name"] for p in json.loads(out)["builtin"]] == ["base", "neutral"]
    assert err.startswith("catalog unreachable: ") and err.count("\n") == 1


# --- status and per-file updates (T025, FR-030) ------------------------------------------------------------


def next_catalog(packs: Path, tmp_path: Path, name: str = "both", version: str = "1.3.0", change=None) -> Path:
    """A catalog in which one pack has a newer version; change(pack_dir) edits its files."""
    edit(packs / name / "pack.yaml", lambda d: d.update(version=version))
    if change:
        change(packs / name)
    out = tmp_path / f"catalog-{version}"
    themepack.build_index(packs, out)
    return out


def status_of(root: Path, location) -> str:
    return str(themepack.status(root, themepack.Catalog(str(location))))


def recolor(pack: Path) -> None:
    path = pack / "variants" / "antora" / "theme.yaml"
    path.write_text(path.read_text().replace("#a83a26", "#7a2f8f"))


def test_status(guide, tmp_path, catalog, packs):
    root = guide()
    assert status_of(root, catalog) == "none"
    adopt(root, "both", tmp_path, catalog)
    assert status_of(root, catalog) == "current"
    assert status_of(root, next_catalog(packs, tmp_path)) == "update both 1.2.0 1.3.0"
    assert status_of(root, next_catalog(packs, tmp_path, version="1.1.9")) == "current"
    assert status_of(root, tmp_path / "none").startswith("unknown both catalog unreachable: ")
    shutil.rmtree(packs / "both")
    themepack.build_index(packs, tmp_path / "without")
    assert status_of(root, tmp_path / "without") == "unknown both no longer in the catalog"


def test_status_of_a_hand_written_theme(guide, tmp_path):
    root = guide()
    shutil.copytree(PACKS.parent / "plain" / "shared", root / "theme")
    shutil.copy(PACKS.parent / "plain" / "antora" / "theme.yaml", root / "theme" / "theme.yaml")
    assert status_of(root, tmp_path / "none") == "hand-written"


def test_status_of_a_builtin_pack_never_reads_the_catalog(guide, tmp_path, monkeypatch):
    root = guide()
    adopt(root, "neutral", tmp_path)
    assert status_of(root, tmp_path / "none") == "current"
    newer = tmp_path / "themes"
    shutil.copytree(BUILTIN, newer)
    edit(newer / "neutral" / "pack.yaml", lambda d: d.update(version="1.1.0"))
    monkeypatch.setattr(themepack, "THEMES_DIR", newer)
    assert status_of(root, tmp_path / "none") == "update neutral 1.0.0 1.1.0"


def test_update_without_author_changes(guide, tmp_path, catalog, packs):
    root = guide()
    adopt(root, "both", tmp_path, catalog)
    newer = next_catalog(packs, tmp_path, change=recolor)
    staged = put(root, "both", tmp_path, newer)
    (change,) = themepack.diff(staged.dir)
    assert (change.path, change.kind, change.author_changed) == ("theme.yaml", "changed", False)
    assert change.text == "colors.accent: #a83a26 -> #7a2f8f"
    themepack.apply(staged.dir)
    assert theme.load(root).colors["accent"] == "#7a2f8f" and guidecfg.load_guide(root).theme.version == "1.3.0"
    assert status_of(root, newer) == "current" and guidecfg.validate(root)[0] == []


def change_header(root: Path) -> None:
    path = root / "theme" / "theme.yaml"
    path.write_text(path.read_text().replace('"#2b1d1a"', '"#003344"'))


def test_a_changed_file_needs_a_decision(guide, tmp_path, catalog, packs):
    root = guide()
    adopt(root, "both", tmp_path, catalog)
    change_header(root)
    staged = put(root, "both", tmp_path, next_catalog(packs, tmp_path, change=recolor))
    (change,) = themepack.diff(staged.dir)
    assert change.author_changed and "colors.header_background: #003344 -> #2b1d1a" in change.text
    before = snapshot(root)
    assert refused(lambda: themepack.apply(staged.dir)) == \
        "theme.yaml: changed since it was adopted; choose --keep theme.yaml or --take theme.yaml"
    assert "exclude each other" in refused(lambda: themepack.apply(staged.dir, {"theme.yaml"}, {"theme.yaml"}))
    assert "not a file you changed" in refused(lambda: themepack.apply(staged.dir, {"fonts/Karla-OFL.txt"}))
    assert snapshot(root) == before


def test_take_the_new_file(guide, tmp_path, catalog, packs):
    root = guide()
    adopt(root, "both", tmp_path, catalog)
    change_header(root)
    adopt(root, "both", tmp_path, next_catalog(packs, tmp_path, change=recolor), take={"theme.yaml"})
    assert theme.load(root).colors["header_background"] == "#2b1d1a" and theme.load(root).colors["accent"] == "#7a2f8f"


def test_a_kept_file_stays_the_authors(guide, tmp_path, catalog, packs):
    root = guide()
    adopt(root, "both", tmp_path, catalog)
    change_header(root)
    newer = next_catalog(packs, tmp_path, change=recolor)
    adopt(root, "both", tmp_path, newer, keep={"theme.yaml"})
    assert theme.load(root).colors["header_background"] == "#003344"
    assert guidecfg.load_guide(root).theme.version == "1.3.0" and status_of(root, newer) == "current"
    # The next update asks again: the origin holds the new variant's checksums.
    staged = put(root, "both", tmp_path, next_catalog(packs, tmp_path, version="1.4.0"))
    assert [(c.path, c.author_changed) for c in themepack.diff(staged.dir)] == [("theme.yaml", True)]


def add_sheet(pack: Path) -> None:
    """The variant gets a stylesheet of its own."""
    path = pack / "variants" / "antora"
    (path / "extra.css").write_text("hr { border: 0; }\n")
    (path / "theme.yaml").write_text((path / "theme.yaml").read_text() + "stylesheets: [extra.css]\n")


def add_assets(pack: Path) -> None:
    """The variant gets stylesheets with images and a font of their own, and one file nothing names."""
    path = pack / "variants" / "antora"
    for rel, text in {"css/extra.css": '@import "more.css"; hr { background: url("../img/a.svg#x"); }',
                      "css/more.css": "@font-face { font-family: X; src: url(../own/X.woff2); }",
                      "img/a.svg": '<svg xmlns="http://www.w3.org/2000/svg"><image href="b.png"/></svg>',
                      "img/b.png": "png", "own/X.woff2": "font", "own/LICENSE.txt": "license", "unused.css": "a{}"}.items():
        (path / rel).parent.mkdir(exist_ok=True)
        (path / rel).write_text(text)
    (path / "theme.yaml").write_text((path / "theme.yaml").read_text() + "stylesheets: [css/extra.css]\n")


def other_font(pack: Path) -> None:
    """The new version uses another font file."""
    (pack / "other").mkdir()
    shutil.copy(pack / "fonts" / "Karla-VF.woff2", pack / "other" / "Other.woff2")
    shutil.copy(pack / "fonts" / "Karla-OFL.txt", pack / "other" / "OFL.txt")
    path = pack / "variants" / "antora" / "theme.yaml"
    path.write_text(path.read_text().replace("fonts/Karla-VF.woff2", "other/Other.woff2").replace(
        "fonts/Karla-OFL.txt", "other/OFL.txt"))


def test_a_file_the_new_version_drops(guide, tmp_path, catalog, packs):
    root = guide()
    first = next_catalog(Path(shutil.copytree(packs, tmp_path / "with-sheet")), tmp_path, version="1.2.1", change=add_sheet)
    newer = next_catalog(packs, tmp_path)
    adopt(root, "both", tmp_path, first)
    adopt(root, "both", tmp_path, newer)
    assert not (root / "theme" / "extra.css").exists()                      # not changed: removed

    adopt(root, "both", tmp_path, first)
    (root / "theme" / "extra.css").write_text("hr { color: red; }\n")
    staged = put(root, "both", tmp_path, newer)
    assert ("extra.css", "removed", True) in [(c.path, c.kind, c.author_changed) for c in themepack.diff(staged.dir)]
    assert "extra.css: changed since" in refused(lambda: themepack.apply(staged.dir))
    themepack.apply(staged.dir, keep={"extra.css"})
    assert (root / "theme" / "extra.css").read_text() == "hr { color: red; }\n"
    adopt(root, "both", tmp_path, newer, take={"extra.css"})
    assert not (root / "theme" / "extra.css").exists()


def test_files_of_a_kept_theme_are_carried_over(guide, tmp_path, packs):
    root = guide()
    first = next_catalog(Path(shutil.copytree(packs, tmp_path / "with-sheet")), tmp_path, version="1.2.1", change=add_assets)
    adopt(root, "both", tmp_path, first)
    change_header(root)
    old = snapshot(root / "theme")
    newer = next_catalog(packs, tmp_path, change=other_font)                 # drops the sheet, its files, and the font
    staged = put(root, "both", tmp_path, newer)
    assert {c.path for c in themepack.diff(staged.dir) if c.kind == "removed"} == {
        "css/extra.css", "css/more.css", "img/a.svg", "img/b.png", "own/X.woff2", "own/LICENSE.txt", "unused.css",
        "fonts/Karla-VF.woff2", "fonts/Karla-OFL.txt"}
    themepack.apply(staged.dir, keep={"theme.yaml"})
    now = snapshot(root / "theme")
    assert "unused.css" not in now and {rel: now[rel] for rel in old if rel != "unused.css"} == {
        rel: data for rel, data in old.items() if rel != "unused.css"}
    assert guidecfg.validate(root)[0] == [] and "other/Other.woff2" in now
    # They are the author's now: not recorded as adopted, and the next update asks about them.
    origin = guidecfg.load_guide(root).theme
    assert origin.version == "1.3.0" and "css/extra.css" not in origin.files and "fonts/Karla-VF.woff2" not in origin.files
    again = put(root, "both", tmp_path, newer)
    assert {c.path for c in themepack.diff(again.dir) if c.author_changed} == {
        "theme.yaml", "css/extra.css", "css/more.css", "img/a.svg", "img/b.png", "own/X.woff2", "own/LICENSE.txt",
        "fonts/Karla-VF.woff2", "fonts/Karla-OFL.txt"}


def test_nothing_is_carried_over_for_a_taken_theme(guide, tmp_path, packs):
    root = guide()
    adopt(root, "both", tmp_path, next_catalog(Path(shutil.copytree(packs, tmp_path / "with-sheet")), tmp_path,
                                               version="1.2.1", change=add_assets))
    change_header(root)
    adopt(root, "both", tmp_path, next_catalog(packs, tmp_path), take={"theme.yaml"})
    assert sorted(snapshot(root / "theme")) == ["fonts/Karla-OFL.txt", "fonts/Karla-VF.woff2", "theme.yaml"]


def test_a_kept_stylesheet_keeps_what_it_refers_to(guide, tmp_path, packs):
    root = guide()
    adopt(root, "both", tmp_path, next_catalog(Path(shutil.copytree(packs, tmp_path / "with-sheet")), tmp_path,
                                               version="1.2.1", change=add_assets))
    sheet = root / "theme" / "css" / "extra.css"
    sheet.write_text(sheet.read_text() + "hr { color: red; }\n")
    adopt(root, "both", tmp_path, next_catalog(packs, tmp_path), keep={"css/extra.css"})
    assert (root / "theme" / "img" / "b.png").is_file() and guidecfg.validate(root)[0] == []


def test_a_file_the_author_gives_up_is_not_carried_over(guide, tmp_path, packs):
    root = guide()
    first = next_catalog(Path(shutil.copytree(packs, tmp_path / "with-sheet")), tmp_path, version="1.2.1", change=add_sheet)
    adopt(root, "both", tmp_path, first)
    change_header(root)
    (root / "theme" / "extra.css").write_text("hr { color: red; }\n")
    staged = put(root, "both", tmp_path, next_catalog(packs, tmp_path))     # drops extra.css
    before = snapshot(root)
    assert refused(lambda: themepack.apply(staged.dir, keep={"theme.yaml"}, take={"extra.css"})) == \
        "theme/theme.yaml:stylesheets[0]: file not found: extra.css"
    assert snapshot(root) == before


@pytest.mark.parametrize("text", [
    "stylesheets: [../../guide.yaml, /etc/hosts, 7, {a: b}]", "fonts: [x]", "fonts: {body: {files: x, license: [y]}}",
    "- a", "[" * 3000, "fonts: {body: {files: [{file: ../baseline.yaml}]}}"])
def test_a_kept_file_that_is_no_theme_names_nothing(guide, tmp_path, text):
    root = guide()
    adopt(root, "neutral", tmp_path)
    (root / "theme" / "theme.yaml").write_text(text)
    staged = put(root, "base", tmp_path)
    before = snapshot(root)
    refused(lambda: themepack.apply(staged.dir, keep={"theme.yaml"}))        # validation names the problem
    assert snapshot(root) == before


def test_the_diff_of_a_decision_shows_the_merged_theme(guide, tmp_path, packs, capsys):
    root = guide()
    adopt(root, "both", tmp_path, next_catalog(Path(shutil.copytree(packs, tmp_path / "with-sheet")), tmp_path,
                                               version="1.2.1", change=add_sheet))
    change_header(root)
    staged = put(root, "both", tmp_path, next_catalog(packs, tmp_path, change=recolor))
    assert [c.path for c in themepack.diff(staged.dir)] == ["extra.css", "theme.yaml"]
    assert themepack.diff(staged.dir, keep={"theme.yaml"}) == []
    assert themepack.main(["diff", "--stage", str(staged.dir), "--keep", "theme.yaml"]) == 0
    assert capsys.readouterr().out == "kept extra.css (a file you keep refers to it)\nno file of theme/ changes\n"
    assert [c.path for c in themepack.diff(staged.dir, take={"theme.yaml"})] == ["extra.css", "theme.yaml"]
    refused(lambda: themepack.diff(staged.dir, keep={"extra.css"}))


# --- the gfm hook (applied with the theme) --------------------------------------------------------------------


def old_script(root: Path, **replace) -> Path:
    """pandoc/render.sh as it was before toolkit 0.10.0."""
    path = root / "pandoc" / "render.sh"
    text = path.read_text()
    path.write_text(text[:text.index("# The project theme")] + 'echo "rendered $out"\n')
    return path


def test_a_missing_hook_is_shown_and_added_with_the_theme(guide, tmp_path, capsys):
    root = guide("gfm")
    current = (root / "pandoc" / "render.sh").read_text()
    script = old_script(root)
    script.chmod(0o755)
    before = snapshot(root)
    staged = put(root, "neutral", tmp_path)                                 # the stage passes without the hook
    assert themepack.main(["diff", "--stage", str(staged.dir)]) == 0
    out = capsys.readouterr().out
    assert "changed pandoc/render.sh (applies the theme; apply --add-hook adds these lines)\n" in out
    assert '    if [[ -f "$here/../theme/theme.yaml" ]]; then\n' in out
    assert "--add-hook" in refused(lambda: themepack.apply(staged.dir)) and snapshot(root) == before
    themepack.apply(staged.dir, add_hook=True)
    assert script.read_text() == current and script.stat().st_mode & 0o777 == 0o755
    assert guidecfg.validate(root)[0] == []
    # A guide with the hook needs no flag, and the flag changes nothing.
    staged = put(root, "base", tmp_path)
    themepack.main(["diff", "--stage", str(staged.dir)])
    assert "render.sh" not in capsys.readouterr().out
    assert themepack.main(["apply", "--stage", str(staged.dir), "--add-hook"]) == 0 and script.read_text() == current


def test_the_check_of_a_themed_guide_without_the_hook_stays(guide, tmp_path):
    root = guide("gfm")
    adopt(root, "neutral", tmp_path)
    old_script(root)
    assert guidecfg.validate(root)[0] == [
        "pandoc/render.sh: does not apply the project theme; run /guide:evolve --theme"]


@pytest.mark.parametrize("change", [
    lambda text: text.replace("here=$(", "dir=$("), lambda text: text + "exit 0\n", lambda text: ""])
def test_a_script_that_is_not_ours_is_not_changed(guide, tmp_path, change):
    root = guide("gfm")
    script = old_script(root)
    script.write_text(change(script.read_text()))
    before = snapshot(root)
    staged = put(root, "neutral", tmp_path)
    assert "add the lines by hand" in refused(lambda: themepack.apply(staged.dir, add_hook=True))
    assert snapshot(root) == before


def test_a_linked_script_is_not_changed(guide, tmp_path):
    root = guide("gfm")
    old_script(root)
    (root / "pandoc").rename(tmp_path / "pandoc")
    (root / "pandoc").symlink_to(tmp_path / "pandoc")
    before = snapshot(tmp_path / "pandoc")
    staged = put(root, "neutral", tmp_path)
    assert "add the lines by hand" in refused(lambda: themepack.apply(staged.dir, add_hook=True))
    assert snapshot(tmp_path / "pandoc") == before


def test_a_failed_apply_takes_the_hook_back(guide, tmp_path, monkeypatch):
    root = guide("gfm")
    old_script(root)
    staged = put(root, "neutral", tmp_path)
    before = snapshot(root)
    real = os.replace

    def fail(src, dest):
        if str(dest).endswith("guide.yaml"):
            raise OSError("disk full")
        real(src, dest)
    monkeypatch.setattr(themepack.os, "replace", fail)
    with pytest.raises(OSError, match="disk full"):
        themepack.apply(staged.dir, add_hook=True)
    assert snapshot(root) == before


def test_a_backup_that_fails_leaves_the_script_alone(guide, tmp_path, monkeypatch):
    root = guide("gfm")
    script = old_script(root)
    script.chmod(0o755)
    staged = put(root, "neutral", tmp_path)
    before = snapshot(root)

    def fail(src, dest, **kwargs):
        Path(dest).write_bytes(Path(src).read_bytes()[:20])
        raise OSError("disk full")
    monkeypatch.setattr(themepack.shutil, "copy2", fail)
    with pytest.raises(OSError, match="disk full"):
        themepack.apply(staged.dir, add_hook=True)
    assert snapshot(root) == before and script.stat().st_mode & 0o777 == 0o755


def test_a_script_with_other_bytes_than_utf8(guide, tmp_path):
    root = guide("gfm")
    script = old_script(root)
    script.write_bytes(b"# caf\xe9\n" + script.read_bytes())
    staged = put(root, "neutral", tmp_path)
    assert themepack.main(["apply", "--stage", str(staged.dir), "--add-hook"]) == 0
    assert script.read_bytes().startswith(b"# caf\xe9\n") and guidecfg.validate(root)[0] == []


def test_the_text_of_changes_is_made_only_to_show_it(guide, tmp_path, monkeypatch):
    root = guide()
    (root / "theme").mkdir()
    (root / "theme" / "own.css").write_text("a{}\n" * 10)
    staged = put(root, "neutral", tmp_path)
    monkeypatch.setattr(themepack, "_change_text", lambda *args: pytest.fail("not needed"))
    themepack.merge(staged.dir, take={"own.css"})
    themepack.apply(staged.dir, take={"own.css"})


def test_a_long_text_is_not_compared_line_by_line(monkeypatch):
    monkeypatch.setattr(themepack.difflib, "unified_diff", lambda *args, **kw: pytest.fail("this can take hours"))
    old, new = b"a{}\n" * 3000, b"b{}\n" * 10
    assert themepack._change_text("x.css", old, new) == \
        "too long to show line by line: 3000 lines (12000 bytes), then 10 lines (40 bytes)"
    assert themepack._change_text("x.css", b"x" * 300_000, new).startswith("too long to show line by line: 1 lines")


def test_names_that_differ_only_in_case_are_refused(guide, tmp_path, packs):
    def sheet(name):
        def change(pack):
            path = pack / "variants" / "antora"
            (path / name).write_text("hr { border: 0; }\n")
            edit(path / "theme.yaml", lambda d: d.update(stylesheets=[name]))
        return change
    root = guide()
    first = next_catalog(Path(shutil.copytree(packs, tmp_path / "first")), tmp_path, version="1.2.1", change=sheet("Extra.css"))
    adopt(root, "both", tmp_path, first)
    edit(root / "theme" / "theme.yaml", lambda d: d["colors"].update(header_background="#003344"))
    staged = put(root, "both", tmp_path, next_catalog(packs, tmp_path, change=sheet("extra.css")))
    before = snapshot(root)
    assert refused(lambda: themepack.apply(staged.dir, keep={"theme.yaml"})) == \
        "Extra.css and extra.css: file names that differ only in case; take the pack's theme.yaml, or rename yours first"
    assert snapshot(root) == before


def test_a_kept_font_keeps_its_own_license(guide, tmp_path, packs):
    def font(name):
        def change(pack):
            folder = pack / "variants" / "antora" / "own"
            folder.mkdir()
            shutil.copy(PACKS / "both/fonts/Karla-VF.woff2", folder / f"{name}.woff2")
            (folder / f"{name}-LICENSE.txt").write_text(f"the license of {name}")
            (folder.parent / "x.css").write_text(f'@font-face {{ font-family: F; src: url("own/{name}.woff2"); }}\n')
        return change
    root = guide()
    first = next_catalog(Path(shutil.copytree(packs, tmp_path / "first")), tmp_path, version="1.2.1", change=font("Old"))
    adopt(root, "both", tmp_path, first)
    sheet = root / "theme" / "x.css"
    sheet.write_text(sheet.read_text() + "/* mine */\n")
    adopt(root, "both", tmp_path, next_catalog(packs, tmp_path, change=font("New")), keep={"x.css"})
    assert sorted(p.name for p in (root / "theme" / "own").iterdir()) == [
        "New-LICENSE.txt", "New.woff2", "Old-LICENSE.txt", "Old.woff2"]


def test_a_theme_with_a_pipe_is_refused(guide, tmp_path):
    root = guide()
    (root / "theme").mkdir()
    os.mkfifo(root / "theme" / "p.css")
    opened = threading.Thread(target=lambda: (root / "theme" / "p.css").write_bytes(b""), daemon=True)
    opened.start()                                                  # so that a reader never hangs this test
    assert "p.css: not a regular file" in refused(lambda: put(root, "neutral", tmp_path))


def test_file_names_are_printed_without_control_characters(guide, tmp_path, capsys):
    root = guide()
    (root / "theme").mkdir()
    (root / "theme" / "\x1b[31m.css").write_text("")
    staged = put(root, "neutral", tmp_path)
    themepack.main(["diff", "--stage", str(staged.dir)])
    themepack.main(["apply", "--stage", str(staged.dir)])
    shown = capsys.readouterr()
    assert "\x1b" not in shown.out + shown.err and "\\x1b[31m.css" in shown.out and "\\x1b[31m.css" in shown.err


def test_a_file_the_author_deleted(guide, tmp_path, catalog):
    root = guide("mkdocs")
    adopt(root, "both", tmp_path, catalog)
    (root / "theme" / "fonts" / "Karla-OFL.txt").unlink()
    staged = put(root, "both", tmp_path, catalog)
    assert [(c.path, c.kind, c.author_changed) for c in themepack.diff(staged.dir)] == [
        ("fonts/Karla-OFL.txt", "added", True)]
    themepack.apply(staged.dir, take={"fonts/Karla-OFL.txt"})
    assert guidecfg.validate(root)[0] == []


def test_switch_to_another_pack(guide, tmp_path, catalog):
    root = guide()
    adopt(root, "neutral", tmp_path)
    adopt(root, "antora-only", tmp_path, catalog)
    assert sorted(p.name for p in (root / "theme" / "fonts").iterdir()) == ["Karla-OFL.txt", "Karla-VF.woff2"]
    assert (root / "guide.yaml").read_text().count("\ntheme:") == 1
    assert guidecfg.load_guide(root).theme.pack == "antora-only" and guidecfg.validate(root)[0] == []


def test_a_hand_written_theme_is_replaced_only_on_request(guide, tmp_path, catalog):
    root = guide()
    shutil.copytree(PACKS.parent / "plain" / "shared", root / "theme")
    shutil.copy(PACKS.parent / "plain" / "antora" / "theme.yaml", root / "theme" / "theme.yaml")
    staged = put(root, "both", tmp_path, catalog)
    mine = {c.path for c in themepack.diff(staged.dir) if c.author_changed}
    assert mine == {"theme.yaml", "extra.css", "img/dots.svg", "fonts/SpaceGrotesk-OFL.txt",
                    "fonts/SpaceGrotesk-VF.woff2"}
    refused(lambda: themepack.apply(staged.dir))
    themepack.apply(staged.dir, take=mine)
    assert guidecfg.validate(root)[0] == [] and not (root / "theme" / "extra.css").exists()


def test_declining_changes_nothing(guide, tmp_path, catalog, packs):
    root = guide()
    adopt(root, "both", tmp_path, catalog)
    before = snapshot(root)
    themepack.diff(put(root, "both", tmp_path, next_catalog(packs, tmp_path, change=recolor)).dir)
    themepack.diff(put(root, "neutral", tmp_path).dir)
    assert snapshot(root) == before


# --- migration (T026, FR-016) ------------------------------------------------------------------------------

BRANDING = """
# How the guide looks
branding:
  wordmark: Guide      # the logo text
{lines}  # the footer stays empty
  footer: none
drift:
  schedule: "off"
"""


@pytest.mark.parametrize("lines,pack,accent", [
    ("  theme: neutral\n", "neutral", None),
    ("  theme: neutral   # red rule\n  color: \"#3E8635\"  # green\n", "neutral", "#3e8635"),
    ("  theme: stock\n", "base", None),
    ("  color: \"#3e8635\"\n", "base", "#3e8635"),
])
def test_migrate(guide, tmp_path, lines, pack, accent):
    root = guide(extra=BRANDING.format(lines=lines))
    before = snapshot(root)
    staged = themepack.migrate(root, tmp_path / "stage")
    assert staged.pack == pack and snapshot(root) == before
    themepack.apply(staged.dir)
    text = (root / "guide.yaml").read_text()
    assert BRANDING.format(lines="") in text and GUIDE.format(fmt="antora") in text
    migrated = theme.load(root)
    assert migrated.colors.get("accent") == accent
    assert migrated.colors.get("accent_hover") == (theme.shade(accent, 0.75) if accent else None)
    assert bool(migrated.fonts) is (pack == "neutral") and guidecfg.validate(root) == ([], [])
    assert guidecfg.load_guide(root).branding == {"wordmark": "Guide", "footer": "none"}
    # The accent is the author's: an update of the pack asks before it goes.
    changes = themepack.diff(put(root, pack, tmp_path).dir)
    assert [(c.path, c.author_changed) for c in changes] == ([("theme.yaml", True)] if accent else [])


def test_migrate_a_guide_that_already_has_a_theme(guide, tmp_path):
    root = guide(extra=BRANDING.format(lines="  theme: neutral\n"))
    shutil.copytree(PACKS.parent / "plain" / "shared", root / "theme")
    shutil.copy(PACKS.parent / "plain" / "antora" / "theme.yaml", root / "theme" / "theme.yaml")
    before = snapshot(root / "theme")
    staged = themepack.migrate(root, tmp_path / "stage")
    assert themepack.diff(staged.dir) == []
    themepack.apply(staged.dir)
    assert snapshot(root / "theme") == before and guidecfg.validate(root)[0] == []
    assert guidecfg.load_guide(root).theme is None


def test_nothing_to_migrate(guide, tmp_path):
    root = guide(extra=BRANDING.format(lines=""))
    assert "nothing to migrate" in refused(lambda: themepack.migrate(root, tmp_path / "stage"))


def test_migrate_a_branding_block_with_nothing_else(guide, tmp_path):
    root = guide(extra="branding:\n  theme: neutral\n# after\n")
    themepack.apply(themepack.migrate(root, tmp_path / "stage").dir)
    assert "branding" not in yaml.safe_load((root / "guide.yaml").read_text()) and guidecfg.validate(root)[0] == []


def test_migrate_with_a_toolkit_of_another_contract(guide, tmp_path):
    root = guide(extra=BRANDING.format(lines='  color: "#3e8635"\n'))
    edit(root / "tools" / "guide" / "adapter.yaml", lambda d: d["theme"].update(contract=2))
    assert "written for antora theme contract 1, the toolkit has 2" in refused(
        lambda: themepack.migrate(root, tmp_path / "stage"))


def test_a_branding_block_in_flow_style_is_not_guessed_at(guide, tmp_path):
    root = guide(extra="branding: {wordmark: Guide, theme: neutral}\n")
    assert "cannot be edited as text" in refused(lambda: themepack.migrate(root, tmp_path / "stage"))


# --- drafting (T028, FR-028) ---------------------------------------------------------------------------------


@pytest.fixture
def draft(guide, tmp_path, catalog):
    root = guide("gfm")
    return root, put(root, "low-contrast", tmp_path, catalog)


def test_fill_a_gap(draft):
    root, staged = draft
    assert staged.variant == "drafted" and staged.fillable == ["accent"]
    filled = themepack.fill(staged.dir, {"accent": "#1F6FA8"})
    assert filled.gaps == [] and filled.variant == "drafted"
    themepack.fill(staged.dir, {"accent": "#1f6fa9"})                       # a new proposal for the same option
    themepack.apply(staged.dir)
    drafted = theme.load(root)
    assert drafted.colors["accent"] == "#1f6fa9" and drafted.pdf["accent"] == "#1f6fa9"
    origin = guidecfg.load_guide(root).theme
    assert origin.variant == "drafted"
    assert origin.files["theme.yaml"] == themepack._sha((root / "theme/theme.yaml").read_bytes())


def test_fill_refuses_other_options_and_bad_values(draft):
    _, staged = draft
    before = snapshot(staged.dir)
    assert refused(lambda: themepack.fill(staged.dir, {"text": "#112233"})) == \
        "text: not an option the mapping left open (open: accent)"
    assert refused(lambda: themepack.fill(staged.dir, {"accent": "blue"})) == \
        "theme/theme.yaml:colors.accent: must be a #rrggbb color (got blue)"
    assert snapshot(staged.dir) == before


def test_apply_with_an_open_gap_keeps_the_backends_default(draft):
    root, staged = draft
    themepack.apply(staged.dir)
    assert "accent" not in theme.load(root).colors and guidecfg.validate(root)[0] == []


def test_fill_the_second_scheme(guide, tmp_path, packs):
    def darken(pack):
        edit(pack / "intent.yaml", lambda d: d["alternate"].update(text="#443322"))
        edit(pack / "pack.yaml", lambda d: d["backends"]["mkdocs"].update(variant="drafted"))
    root = guide("mkdocs")
    staged = put(root, "both", tmp_path, next_catalog(packs, tmp_path, change=darken))
    assert staged.fillable == ["alternate.text", "alternate.code_background"]     # judged with the pack's text
    # With a readable text, the pack's own surface can come back.
    filled = themepack.fill(staged.dir, {"alternate.text": "#eeddcc", "alternate.code_background": "#2c211e"})
    assert themepack.stage_warnings(filled) == []
    themepack.apply(filled.dir)
    second = theme.load(root).alternate
    assert (second["text"], second["code_background"]) == ("#eeddcc", "#2c211e")


def test_a_drafted_update_shows_the_current_value_next_to_the_draft(draft, tmp_path, packs):
    root, staged = draft
    themepack.apply(themepack.fill(staged.dir, {"accent": "#1f6fa8"}).dir)
    newer = next_catalog(packs, tmp_path, "low-contrast", "1.1.0")
    again = put(root, "low-contrast", tmp_path, newer)
    assert again.variant == "drafted" and again.fillable == ["accent"]
    themepack.fill(again.dir, {"accent": "#0f5f98"})
    (change,) = themepack.diff(again.dir)
    assert not change.author_changed and "colors.accent: #1f6fa8 -> #0f5f98" in change.text
    themepack.apply(again.dir)
    assert guidecfg.load_guide(root).theme.version == "1.1.0"


def test_a_gap_names_the_color_of_the_pack(draft, tmp_path, catalog, monkeypatch, capsys):
    root, staged = draft
    assert [gap.value for gap in themepack.load_stage(staged.dir).gaps] == ["#7fb2d9"]
    monkeypatch.setenv("CC_GUIDE_THEME_CATALOG", str(catalog))
    assert themepack.main(["stage", "--root", str(root), "--pack", "low-contrast", "--out", str(tmp_path / "s")]) == 0
    assert "gap accent: contrast 2.2:1 on page_background (the pack has #7fb2d9)\n" in capsys.readouterr().out


def test_a_filled_header_text_colors_the_band(guide, tmp_path, packs):
    def pale(pack):
        edit(pack / "intent.yaml", lambda d: d["colors"].update(header_text=d["colors"]["header_background"]))
        edit(pack / "pack.yaml", lambda d: d["backends"]["mkdocs"].update(variant="drafted"))
    root = guide("mkdocs")
    staged = put(root, "both", tmp_path, next_catalog(packs, tmp_path, change=pale))
    assert staged.fillable == ["header_text"]
    themepack.apply(themepack.fill(staged.dir, {"header_text": "#fdf6e3"}).dir)
    assert theme.load(root).pdf["band_text"] == "#fdf6e3"


def test_a_filled_header_text_that_is_hard_to_read_stays_out_of_the_pdf(guide, tmp_path, packs):
    def pale(pack):
        edit(pack / "intent.yaml", lambda d: d["colors"].update(header_text=d["colors"]["header_background"]))
        edit(pack / "pack.yaml", lambda d: d["backends"]["mkdocs"].update(variant="drafted"))
    root = guide("mkdocs")
    staged = put(root, "both", tmp_path, next_catalog(packs, tmp_path, change=pale))
    assert "band_text" not in yaml.safe_load((staged.theme_dir / "theme.yaml").read_text())["pdf"]
    themepack.fill(staged.dir, {"header_text": "#fdf6e3"})
    themepack.apply(themepack.fill(staged.dir, {"header_text": "#443322"}).dir)
    applied = theme.load(root)
    assert applied.colors["header_text"] == "#443322" and "band_text" not in applied.pdf


def test_a_filled_accent_too_pale_for_paper_stays_out_of_the_pdf(draft):
    root, staged = draft
    themepack.apply(themepack.fill(staged.dir, {"accent": "#7fb2d9"}).dir)
    applied = theme.load(root)
    assert applied.colors["accent"] == "#7fb2d9" and "accent" not in applied.pdf


def test_a_changed_font_weight_is_shown(guide, tmp_path, catalog, packs):
    root = guide()
    adopt(root, "both", tmp_path, catalog)
    newer = next_catalog(packs, tmp_path, change=lambda pack: edit(
        pack / "variants/antora/theme.yaml", lambda d: d["fonts"]["body"]["files"][0].update(weight=[300, 700])))
    (change,) = themepack.diff(put(root, "both", tmp_path, newer).dir)
    assert "fonts/Karla-VF.woff2 [200, 800] normal -> fonts/Karla-VF.woff2 [300, 700] normal" in change.text


LISTS = "a0: &a0 [x, x, x, x, x, x, x, x, x]\n" + "".join(
    f"a{i}: &a{i} [{', '.join([f'*a{i - 1}'] * 9)}]\n" for i in range(1, 30))
MAPS = "a0: &a0 {k: x}\n" + "".join(
    f"a{i}: &a{i} {{{', '.join(f'k{n}: *a{i - 1}' for n in range(9))}}}\n" for i in range(1, 30))


@pytest.mark.parametrize("text", [
    LISTS + "fonts: {body: {files: [{file: x.woff2, weight: *a29}]}}", LISTS + "colors: {rule: {color: *a29, width: 1}}",
    LISTS + "stylesheets: *a29", MAPS, "a: &a {b: *a}", "a: &a [*a]", "? 0x" + "f" * 6000 + "\n: 1",
    "colors: {rule: {color: '#111111', width: 0x" + "f" * 6000 + "}}"])
def test_the_diff_of_a_hostile_theme_stays_small(guide, tmp_path, text):
    root = guide()
    (root / "theme").mkdir()
    (root / "theme" / "theme.yaml").write_text(text + "\n")
    changes = themepack.diff(put(root, "neutral", tmp_path).dir)
    assert sum(len(change.text) for change in changes) < 200_000


@pytest.mark.parametrize("old,new,shown", [
    ("stylesheets: [a.css, b.css, c.css, d.css, e.css]", "stylesheets: [a.css, b.css, c.css, d.css, other.css]", "other.css"),
    (f"stylesheets: [{'x' * 200}a.css]", f"stylesheets: [{'x' * 200}b.css]", "stylesheets: "),
    ("pdf: {accent: '#111111'}", "pdf: {accent: '#111112'}", "pdf.accent: #111111 -> #111112"),
    ("scheme: light # a", "scheme:   light", "layout and comments only")])
def test_every_changed_value_is_named(old, new, shown):
    text = themepack._change_text("theme.yaml", old.encode(), new.encode())
    assert shown in text and ("only" in text) is ("only" in shown)


def test_a_theme_too_large_to_compare_says_so():
    bomb = (MAPS + "end: 1\n").encode()
    assert "too large to compare" in themepack._change_text("theme.yaml", bomb, bomb + b"# more\n")


LONG = "a: &a " + "x" * 1_000_000 + "\n"


@pytest.mark.parametrize("text", [
    LONG + "b:\n" + "".join(f"  k{i}: [{', '.join(['*a'] * 20)}]\n" for i in range(900)),          # joined lists
    LONG + "colors:\n" + "".join(f"  k{i}: {{color: *a, width: *a}}\n" for i in range(900)),
    "b:\n  ? " + "k" * 1000 + "\n  : {" + ", ".join(f"k{i}: 1" for i in range(990)) + "}\n"])    # long prefixes
def test_long_repeated_text_is_compared_within_a_budget(text):
    start, data = time.monotonic(), text.encode()
    tracemalloc.start()
    values, complete = themepack._values(data)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert sum(len(key) + len(value) for key, value in values.items()) <= 2 * themepack.MAX_TEXT + 1000
    assert peak < 60_000_000 and time.monotonic() - start < 20
    if len(text) > themepack.MAX_TEXT:
        assert not complete
        assert "too large to compare" in themepack._change_text("theme.yaml", data, data + b"# more\n")


def test_a_theme_of_ordinary_size_is_compared_in_full():
    raw = yaml.safe_load((BUILTIN / "neutral" / "variants" / "antora" / "theme.yaml").read_text())
    raw["stylesheets"] = [f"css/{'x' * 80}{i}.css" for i in range(200)]
    values, complete = themepack._values(yaml.safe_dump(raw).encode())
    assert complete and values["stylesheets[199]"].endswith("199.css")


def test_the_diff_shows_no_control_characters(guide, tmp_path, capsys):
    root = guide()
    (root / "theme").mkdir()
    (root / "theme" / "old.css").write_text("/* \x1b[2J */\n")
    themepack.main(["diff", "--stage", str(put(root, "neutral", tmp_path).dir)])
    out = capsys.readouterr().out
    assert "\x1b" not in out and "\\x1b[2J" in out


def test_cli_fill(draft, capsys):
    _, staged = draft
    assert themepack.main(["fill", "--stage", str(staged.dir), "accent=#888888"]) == 0
    assert "theme/theme.yaml:colors.accent: warning: contrast 3.5:1" in capsys.readouterr().out
    assert themepack.main(["fill", "--stage", str(staged.dir), "accent"]) == 2


# --- the pack check (T031, FR-022) ----------------------------------------------------------------------------


def check(folder: Path, build: bool = False) -> list[str]:
    return [f"{loc}: {msg}" for loc, msg in themepack.check_pack(folder, build)[0]]


@pytest.mark.parametrize("name,states", [
    ("both", {"antora": "native", "mkdocs": "mapped"}), ("low-contrast", {"antora": "native"})])
def test_valid_packs(name, states):
    assert themepack.check_pack(PACKS / name) == ([], states)


def test_a_drafted_backend_is_reported_with_what_is_missing(packs):
    folder = packs / "low-contrast"
    edit(folder / "pack.yaml", lambda d: d["backends"].update(
        gfm={"contract": 1, "variant": "drafted", "preview": "previews/antora.png"}))
    assert themepack.check_pack(folder) == ([], {"antora": "native", "gfm": "drafted (missing: accent)"})
    edit(folder / "pack.yaml", lambda d: d["backends"]["gfm"].update(variant="mapped"))
    assert check(folder) == ["pack.yaml:backends.gfm.variant: mapped, but the mapping leaves options unset: "
                             "accent (contrast 2.2:1 on page_background)"]


def test_drafted_without_a_gap(packs):
    edit(packs / "both" / "pack.yaml", lambda d: d["backends"]["mkdocs"].update(variant="drafted"))
    assert check(packs / "both") == [
        "pack.yaml:backends.mkdocs.variant: drafted, but the mapping sets every option; declare it mapped"]


def test_a_script_and_a_template_fail(packs):
    (packs / "both" / "build.sh").write_text("")
    (packs / "both" / "variants" / "antora" / "head.hbs").write_text("")
    message = "file type not allowed in a theme"
    assert check(packs / "both") == [f"build.sh: {message}", f"variants/antora/head.hbs: {message}"]


def test_a_font_without_a_license_fails(packs):
    (packs / "both" / "fonts" / "Karla-OFL.txt").unlink()
    out = check(packs / "both")
    assert "fonts/Karla-VF.woff2: font Karla-VF.woff2 has no license file" in out
    edit(packs / "antora-only" / "intent.yaml", lambda d: d["fonts"]["body"].pop("license"))
    assert check(packs / "antora-only") == ["intent.yaml:fonts.body.license: font Karla has no license file"]


@pytest.mark.parametrize("name", ["mkdocs-only", "antora-only"])
def test_a_license_the_intent_names_elsewhere_fails(name, packs, tmp_path):
    # Adoption copies only what the intent names, so the license next to the font would be
    # missing in the guide. A native pack fails too: other formats adopt it through its intent.
    (packs / name / "LICENSES").mkdir()
    shutil.copy(packs / name / "fonts" / "Karla-OFL.txt", packs / name / "LICENSES" / "OFL.txt")
    edit(packs / name / "intent.yaml", lambda d: [f.update(license="LICENSES/OFL.txt") for f in d["fonts"].values()])
    assert check(packs / name) == [
        "intent.yaml:fonts: font Karla-VF.woff2 has no license file next to it that the intent names"]
    with pytest.raises(themepack.PackError, match="next to it that the intent names"):
        themepack.build_index(packs, tmp_path / "out")
    # The license of another font in the same directory does not count.
    edit(packs / name / "intent.yaml", lambda d: d["fonts"]["code"].update(license="fonts/Karla-OFL.txt"))
    assert len(check(packs / name)) == 1


def test_native_without_a_variant(packs):
    shutil.rmtree(packs / "both" / "variants" / "antora")
    assert check(packs / "both") == [
        "pack.yaml:backends.antora.variant: native, but variants/antora/theme.yaml is missing"]


def test_another_contract_and_an_unknown_backend(packs):
    edit(packs / "both" / "pack.yaml", lambda d: d["backends"]["mkdocs"].update(contract=2))
    edit(packs / "both" / "pack.yaml", lambda d: d["backends"].update(
        hugo={"contract": 1, "variant": "mapped", "preview": "previews/antora.png"}))
    assert check(packs / "both") == [
        "pack.yaml:backends.mkdocs.contract: the mkdocs adapter has theme contract 1 (got 2)",
        "pack.yaml:backends.hugo: no adapter for hugo in this plugin, or one without themes"]


def test_references_and_code_in_a_variant(packs):
    folder = packs / "both" / "variants" / "antora"
    (folder / "extra.css").write_text('a { background: url("https://x/y.png"); }\n')
    (folder / "ok.css").write_text("@font-face { src: url(fonts/Karla-VF.woff2); }\n")      # a shared font
    (folder / "x.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>')
    assert sorted(check(packs / "both")) == [
        "variants/antora/extra.css: reference to https://x/y.png; only files inside theme/ are allowed",
        "variants/antora/x.svg: <script> is not allowed in an SVG file"]


def test_a_variant_option_the_adapter_lacks(packs):
    path = packs / "both" / "variants" / "antora" / "theme.yaml"
    edit(path, lambda d: d["colors"].update(code_background="#eeeeee"))
    assert check(packs / "both") == [
        "variants/antora/theme.yaml:colors.code_background: not a theme option of the antora adapter"]


def test_missing_preview_wrong_name_and_no_directory(packs, tmp_path):
    (packs / "both" / "previews" / "mkdocs.png").unlink()
    assert check(packs / "both") == ["pack.yaml:backends.mkdocs.preview: file not found: previews/mkdocs.png"]
    (packs / "antora-only").rename(packs / "other")
    assert check(packs / "other") == ["pack.yaml:name: must equal the directory name other (got antora-only)"]
    assert check(tmp_path / "none")[0].endswith("none: not a directory")


def test_links_in_a_pack_fail(packs):
    (packs / "both" / "more.css").symlink_to("/etc/hosts")
    assert check(packs / "both") == ["more.css: links are not allowed in a theme"]


def test_a_linked_pack_fails(packs):
    (packs / "both").rename(packs.parent / "both")
    (packs / "both").symlink_to(packs.parent / "both")
    assert themepack.check_pack(packs / "both") == ([("both", theme.LINKS_MSG)], {})


def test_a_huge_contract_number_is_a_problem(packs):
    path = packs / "both" / "pack.yaml"
    path.write_text(path.read_text().replace("mkdocs: {contract: 1", "mkdocs: {contract: 0x" + "f" * 6000))
    assert check(packs / "both") == [
        "pack.yaml:backends.mkdocs.contract: the mkdocs adapter has theme contract 1 (got a number)"]


def test_a_file_name_never_starts_a_new_line(packs):
    folder = packs / "both" / "variants" / "gfm"
    folder.mkdir()
    (folder / "a\n::error::x.png").write_text("")
    assert not any("\n" in line for line in check(packs / "both"))


@pytest.mark.parametrize("text", ["[" * 5000, "description: !!timestamp abc", "description: 1" + ":1" * 200 + ".0"])
def test_a_file_yaml_cannot_build_is_a_problem(packs, text):
    (packs / "both" / "intent.yaml").write_text(text)
    ((loc, message),) = themepack.check_pack(packs / "both")[0]
    assert loc == "intent.yaml" and message.startswith("cannot be read as YAML (")


def test_the_copy_in_a_guide_says_where_to_run_it(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(themepack, "THEMES_DIR", tmp_path / "themes")
    assert themepack.main(["list", "--format", "gfm"]) == 1
    assert capsys.readouterr().err == "themepack.py runs from the cc-guide plugin, not from a guide project\n"


def test_check_fails_when_the_built_pages_lack_the_theme(packs, monkeypatch):
    import themepreview
    real = themepreview._run

    def run(command, cwd, env):
        if command[0] != "make":
            return real(command, cwd, env)
        page = cwd / "build" / "site" / "guide" / "index.html"
        page.parent.mkdir(parents=True)
        page.write_text('<link rel="stylesheet" href="../_/css/site.css">')
        return 0, ""
    monkeypatch.setattr(themepreview, "_run", run)
    edit(packs / "both" / "pack.yaml", lambda d: d["backends"].pop("mkdocs"))
    (line,) = check(packs / "both", build=True)
    assert line.startswith("pack.yaml:backends.antora: the built sample guide does not show the theme:")


def test_check_builds_native_and_mapped_backends_only(packs, monkeypatch):
    import themepreview
    folder, built = packs / "both", []
    edit(folder / "intent.yaml", lambda d: d["alternate"].update(text="#443322"))
    edit(folder / "pack.yaml", lambda d: d["backends"]["mkdocs"].update(variant="drafted"))
    edit(folder / "pack.yaml", lambda d: d["backends"].update(
        gfm={"contract": 1, "variant": "mapped", "preview": "previews/antora.png"}))
    real = themepreview._run

    def run(command, cwd, env):
        if command[0] != "make":
            return real(command, cwd, env)
        guide = guidecfg.load_guide(cwd)
        assert guidecfg.validate(cwd)[0] == [] and guide.theme.pack == "both"
        built.append(guide.format)
        return (2, "boom") if guide.format == "gfm" else (0, "")
    monkeypatch.setattr(themepreview, "_run", run)
    assert check(folder, build=True) == ["pack.yaml:backends.gfm: the sample guide does not build:\nboom"]
    assert built == ["antora", "gfm"]


def test_cli_check(packs, capsys):
    assert themepack.main(["check", str(packs / "both")]) == 0
    assert capsys.readouterr().out == "antora: native\nmkdocs: mapped\n"
    (packs / "both" / "x.js").write_text("")
    assert themepack.main(["check", str(packs / "both")]) == 1
    assert capsys.readouterr().err == "x.js: file type not allowed in a theme\n"
