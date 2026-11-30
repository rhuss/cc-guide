import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import guidecfg
import upstream

TOOLKIT = Path(__file__).resolve().parents[2] / "guide" / "toolkit"
PORT_QUOTE = "The service listens on port 8080 by default."


def write_findings(root: Path, findings: list[dict]) -> None:
    path = root / "findings" / "upstream.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump({"findings": findings}, sort_keys=False))


def read_findings(root: Path) -> dict[str, dict]:
    return {f["id"]: f for f in guidecfg.load_findings(root)}


def finding(fid: str, ref: str, quote: str | None = PORT_QUOTE, kind: str = "doc-drift", **extra) -> dict:
    loc = {"ref": ref}
    if quote is not None:
        loc["quote"] = quote
    return {"id": fid, "source": "mini", "kind": kind, "locations": [loc],
            "summary": "README states port 8080 while the default configuration uses 9090.",
            "evidence": "config/defaults.yaml sets server.port to 9090.", "status": "collected", **extra}


def commit_change(repo: Path, rel: str, old: str, new: str) -> str:
    path = repo / rel
    path.write_text(path.read_text().replace(old, new))
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", "commit", "-q", "-am", "change"],
                   check=True, env=env)
    return subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True,
                          text=True).stdout.strip()


# --- reverify -------------------------------------------------------------------


def test_reverify_unchanged_quote(render_fixture_guide, fixture_repo):
    root = render_fixture_guide
    write_findings(root, [finding("UF-1", "README.md:8")])
    assert upstream.reverify(root, "UF-1") == "reverified"
    f = read_findings(root)["UF-1"]
    assert f["status"] == "reverified"
    assert f["reverified_commit"] == fixture_repo[3]  # head of main is the third commit
    assert (root / ".guide" / "cache" / "mini.git").is_dir()


def test_reverify_tolerates_moved_lines_and_whitespace(render_fixture_guide, fixture_repo):
    root = render_fixture_guide
    commit_change(fixture_repo[0], "README.md", "## Running\n", "## Running\n\nNew paragraph.\n")
    write_findings(root, [finding("UF-1", "README.md:8", quote="The service   listens on\nport 8080 by default.")])
    assert upstream.reverify(root, "UF-1") == "reverified"


def test_reverify_quote_gone(render_fixture_guide, fixture_repo):
    root = render_fixture_guide
    write_findings(root, [finding("UF-1", "README.md:8")])
    head = commit_change(fixture_repo[0], "README.md", "port 8080", "port 9090")
    assert upstream.reverify(root, "UF-1") == "needs-review"
    f = read_findings(root)["UF-1"]
    assert f["status"] == "needs-review"
    assert f["reverified_commit"] == head
    assert "README.md" in f["note"]


def test_reverify_file_gone(render_fixture_guide):
    root = render_fixture_guide
    write_findings(root, [finding("UF-1", "Makefile:7", quote="curl -s http://127.0.0.1:9090/status",
                                  kind="stale-reference")])
    assert upstream.reverify(root, "UF-1") == "needs-review"
    assert "Makefile" in read_findings(root)["UF-1"]["note"]


def test_reverify_without_quote_needs_review(render_fixture_guide):
    root = render_fixture_guide
    write_findings(root, [finding("UF-1", "README.md:8", quote=None)])
    assert upstream.reverify(root, "UF-1") == "needs-review"
    assert "quote" in read_findings(root)["UF-1"]["note"]


def test_reverify_unknown_finding(render_fixture_guide):
    write_findings(render_fixture_guide, [finding("UF-1", "README.md:8")])
    with pytest.raises(upstream.UpstreamError):
        upstream.reverify(render_fixture_guide, "UF-9")


# --- draft ----------------------------------------------------------------------


def test_draft_includes_provenance_and_sets_status(render_fixture_guide, fixture_repo):
    root = render_fixture_guide
    write_findings(root, [finding("UF-1", "README.md:8")])
    upstream.reverify(root, "UF-1")
    path = upstream.draft(root, "UF-1", run_id="2026-10-01-upstream")
    assert path == root / ".guide" / "runs" / "2026-10-01-upstream" / "drafts" / "UF-1.md"
    text = path.read_text()
    assert "automated, source-verified documentation review" in text
    assert "README states port 8080" in text
    assert fixture_repo[3] in text
    assert PORT_QUOTE in text
    assert "{{" not in text
    assert read_findings(root)["UF-1"]["status"] == "drafted"


def test_draft_default_run_id(render_fixture_guide):
    root = render_fixture_guide
    write_findings(root, [finding("UF-1", "README.md:8")])
    upstream.reverify(root, "UF-1")
    path = upstream.draft(root, "UF-1")
    assert path.parent.name == "drafts"
    assert path.parent.parent.name.endswith("-upstream")


def test_draft_github_links(render_fixture_guide):
    root = render_fixture_guide
    data = yaml.safe_load((root / "baseline.yaml").read_text())
    data["sources"][0]["repo"] = "acme-oss/minisvc"
    data.pop("change_requests")
    (root / "baseline.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    sha = "a" * 40
    write_findings(root, [finding("UF-1", "README.md:7-8", status="reverified", reverified_commit=sha)])
    text = upstream.draft(root, "UF-1", run_id="r1").read_text()
    assert f"https://github.com/acme-oss/minisvc/blob/{sha}/README.md#L7-L8" in text


def test_draft_naming_ux_is_issue_with_proposal(render_fixture_guide):
    root = render_fixture_guide
    write_findings(root, [finding("UF-1", "README.md:8", kind="naming-ux",
                                  proposal="Name the setting `server.port` in the README.")])
    upstream.reverify(root, "UF-1")
    text = upstream.draft(root, "UF-1", run_id="r1").read_text()
    assert "Name the setting `server.port` in the README." in text
    assert "issue" in text.lower() and "proposal" in text.lower()
    assert "renam" in text.lower()


def test_draft_without_proposal_has_placeholder(render_fixture_guide):
    root = render_fixture_guide
    write_findings(root, [finding("UF-1", "README.md:8")])
    upstream.reverify(root, "UF-1")
    text = upstream.draft(root, "UF-1", run_id="r1").read_text()
    assert "## Proposal" in text
    assert "author" in text.lower()


def test_draft_requires_reverification(render_fixture_guide):
    root = render_fixture_guide
    write_findings(root, [finding("UF-1", "README.md:8")])
    with pytest.raises(upstream.UpstreamError):
        upstream.draft(root, "UF-1", run_id="r1")


def test_draft_line_follows_moved_quote(render_fixture_guide, fixture_repo):
    root = render_fixture_guide
    commit_change(fixture_repo[0], "README.md", "## Running\n", "## Running\n\nNew paragraph.\n\n")
    write_findings(root, [finding("UF-1", "README.md:8")])
    upstream.reverify(root, "UF-1")
    text = upstream.draft(root, "UF-1", run_id="r1").read_text()
    assert "`README.md:11`" in text  # three lines were added above the old line 8


# --- sanitize -------------------------------------------------------------------


def public_or_private(slug: str):
    return {"acme/private-repo": True, "acme-oss/minisvc": False}.get(slug)


@pytest.mark.parametrize("text,kind", [
    ("The rollout for acme corp starts soon.", "term"),
    ("Tracked in MINI-42.", "pattern"),
    ("See https://guide.example.com/guide/internal/notes.html for context.", "internal-link"),
    ("See xref:internal:notes.adoc[notes].", "internal-link"),
    ("See [notes](../internal/notes.md).", "internal-link"),
    ("Compare https://github.com/acme/private-repo/blob/main/x.yaml.", "private-repo"),
])
def test_sanitize_rejects(render_fixture_guide, text, kind):
    guide = guidecfg.load_guide(render_fixture_guide)
    problems = upstream.sanitize(text, guide, private_check=public_or_private, own_remotes=[])
    assert any(p.kind == kind and p.severity == "error" for p in problems), problems


def test_sanitize_clean_and_public_links(render_fixture_guide):
    guide = guidecfg.load_guide(render_fixture_guide)
    text = "See https://github.com/acme-oss/minisvc/blob/" + "a" * 40 + "/README.md#L8 for the port."
    assert upstream.sanitize(text, guide, private_check=public_or_private, own_remotes=[]) == []


def test_sanitize_unknown_visibility_is_warning(render_fixture_guide):
    guide = guidecfg.load_guide(render_fixture_guide)
    problems = upstream.sanitize("https://github.com/someone/unknown", guide,
                                 private_check=lambda slug: None, own_remotes=[])
    assert [p.severity for p in problems] == ["warning"]


def test_sanitize_own_remote(render_fixture_guide):
    root = render_fixture_guide
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(["git", "-C", str(root), "remote", "add", "origin",
                    "git@github.com:rhuss/minisvc-guide.git"], check=True)
    guide = guidecfg.load_guide(root)
    problems = upstream.sanitize("Background: https://github.com/rhuss/minisvc-guide/pull/3", guide,
                                 private_check=lambda slug: False)
    assert any(p.kind == "own-repo" for p in problems)


def test_drafted_text_passes_sanitize(render_fixture_guide):
    root = render_fixture_guide
    write_findings(root, [finding("UF-1", "README.md:8")])
    upstream.reverify(root, "UF-1")
    text = upstream.draft(root, "UF-1", run_id="r1").read_text()
    guide = guidecfg.load_guide(root)
    assert upstream.sanitize(text, guide, private_check=lambda s: False, own_remotes=[]) == []


# --- dedupe ---------------------------------------------------------------------


def test_dedupe_merges_overlapping(render_fixture_guide):
    root = render_fixture_guide
    write_findings(root, [
        finding("UF-1", "README.md:8"),
        finding("UF-2", "README.md:7-9", quote="by default"),
        finding("UF-3", "config/defaults.yaml:3", quote="port: 9090"),
        finding("UF-4", "docs/setup.md:2", quote="The service listens on port 8080 by default."),
    ])
    merges = upstream.dedupe(root)
    assert {(m.merged, m.kept) for m in merges} == {("UF-2", "UF-1"), ("UF-4", "UF-1")}
    f = read_findings(root)
    assert f["UF-2"]["status"] == "merged" and f["UF-2"]["merged_into"] == "UF-1"
    assert f["UF-4"]["merged_into"] == "UF-1"
    assert f["UF-3"]["status"] == "collected"
    assert upstream.dedupe(root) == []


def test_dedupe_other_source_not_merged(render_fixture_guide):
    root = render_fixture_guide
    other = dict(finding("UF-2", "README.md:8"), source="other")
    path = root / "findings" / "upstream.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(yaml.safe_dump({"findings": [finding("UF-1", "README.md:8"), other]}))
    assert upstream.dedupe(root) == []


# --- existing -------------------------------------------------------------------


def test_existing_uses_search(render_fixture_guide):
    root = render_fixture_guide
    data = yaml.safe_load((root / "baseline.yaml").read_text())
    data["sources"][0]["repo"] = "https://github.com/acme-oss/minisvc.git"
    data.pop("change_requests")
    (root / "baseline.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    calls = []

    def search(slug, query):
        calls.append((slug, query))
        return [{"url": "https://github.com/acme-oss/minisvc/issues/12", "title": "README port is wrong"}]

    urls = upstream.existing(finding("UF-1", "README.md:8"), search=search, root=root)
    assert urls == ["https://github.com/acme-oss/minisvc/issues/12"]
    assert calls[0][0] == "acme-oss/minisvc"
    assert "port" in calls[0][1]


def test_existing_non_github_source(render_fixture_guide):
    called = []
    urls = upstream.existing(finding("UF-1", "README.md:8"), search=lambda s, q: called.append(1) or [],
                             root=render_fixture_guide)
    assert urls == [] and not called


# --- CLI ------------------------------------------------------------------------


def run_cli(*args):
    return subprocess.run([sys.executable, str(TOOLKIT / "upstream.py"), *args], capture_output=True, text=True)


def test_cli_reverify_and_dedupe(render_fixture_guide):
    root = render_fixture_guide
    write_findings(root, [finding("UF-1", "README.md:8"), finding("UF-2", "README.md:8")])
    proc = run_cli("reverify", "--root", str(root), "UF-1")
    assert proc.returncode == 0, proc.stderr
    assert "UF-1 reverified" in proc.stdout
    proc = run_cli("dedupe", "--root", str(root))
    assert proc.returncode == 0
    assert "UF-2 merged into UF-1" in proc.stdout


def test_cli_sanitize_exit_code(render_fixture_guide, tmp_path):
    bad = tmp_path / "draft.md"
    bad.write_text("Customer ACME Corp asked for this.\n")
    proc = run_cli("sanitize", "--root", str(render_fixture_guide), "--offline", str(bad))
    assert proc.returncode == 1
    assert "ACME Corp" in proc.stdout
    good = tmp_path / "good.md"
    good.write_text("The README states port 8080.\n")
    assert run_cli("sanitize", "--root", str(render_fixture_guide), "--offline", str(good)).returncode == 0


def test_cli_draft_prints_path(render_fixture_guide):
    root = render_fixture_guide
    write_findings(root, [finding("UF-1", "README.md:8")])
    upstream.reverify(root, "UF-1")
    proc = run_cli("draft", "--root", str(root), "--run-id", "r1", "--offline", "UF-1")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.strip().endswith("drafts/UF-1.md")


def test_record_enforces_transitions(tmp_path):
    root = tmp_path / "g"
    (root / "findings").mkdir(parents=True)
    (root / "findings" / "upstream.yaml").write_text(yaml.safe_dump({"findings": [{
        "id": "UF-1", "source": "mini", "kind": "doc-drift",
        "locations": [{"ref": "README.md:8", "quote": "port 8080"}],
        "summary": "s", "evidence": "e", "status": "drafted"}]}))
    with pytest.raises(upstream.UpstreamError):
        upstream.record(root, "UF-1", "filed", filed="https://github.com/o/r/issues/1")
    with pytest.raises(upstream.UpstreamError):
        upstream.record(root, "UF-1", "rejected")
    upstream.record(root, "UF-1", "approved")
    with pytest.raises(upstream.UpstreamError):
        upstream.record(root, "UF-1", "filed")
    f = upstream.record(root, "UF-1", "filed", filed="https://github.com/o/r/issues/1")
    assert f["status"] == "filed" and f["filed"].endswith("/1")


def test_sanitize_flags_secrets():
    guide = guidecfg.Guide(root=Path("."), schema=1, title="t", format="antora", personas=[], sections=[])
    problems = upstream.sanitize("Evidence: Authorization: Bearer abc.def.ghi was printed",
                                 guide, private_check=lambda slug: False, own_remotes=[])
    assert any(p.kind == "secret" and p.severity == "error" for p in problems)


def test_dedupe_never_merges_drafted_findings(tmp_path):
    root = tmp_path / "g"
    (root / "findings").mkdir(parents=True)
    base = {"source": "mini", "kind": "doc-drift", "summary": "s", "evidence": "e",
            "locations": [{"ref": "README.md:8", "quote": "port 8080"}]}
    (root / "findings" / "upstream.yaml").write_text(yaml.safe_dump({"findings": [
        dict(base, id="UF-1", status="reverified"),
        dict(base, id="UF-2", status="drafted"),
        dict(base, id="UF-3", status="collected"),
    ]}))
    merges = upstream.dedupe(root)
    assert [(m.kept, m.merged) for m in merges] == [("UF-1", "UF-3")]


def test_sanitize_flags_token_after_private_key_block():
    guide = guidecfg.Guide(root=Path("."), schema=1, title="t", format="antora", personas=[], sections=[])
    text = ("-----BEGIN PRIVATE KEY-----\nMIIBVQIBADANBg\nkqhkiG9w0BAQEF\n-----END PRIVATE KEY-----\n"
            "summary line\nAuthorization: Bearer abc.def.ghi\n")
    problems = [p for p in upstream.sanitize(text, guide, private_check=lambda s: False, own_remotes=[])
                if p.kind == "secret"]
    assert any("Bearer" in p.match or "Authorization" in p.match for p in problems)
    assert not any(p.match == "summary line" for p in problems)


# --- embedded mode (specs/005-embedded-guide, T027) ----------------------------------

from conftest import commit_all, host_git, make_embedded_guide  # noqa: E402


@pytest.fixture
def emb(mini_host):
    host, commit = mini_host
    return make_embedded_guide(host, commit)


def test_own_remotes_of_an_embedded_guide(emb):
    host_git(emb.parent, "remote", "add", "origin", "https://github.com/acme/mini-host.git")
    assert upstream._own_remotes(guidecfg.load_guide(emb)) == ["https://github.com/acme/mini-host.git"]


def test_self_finding_reverified_from_the_host(emb):
    host = emb.parent
    quote = "Run `mini-host greet` to print a greeting."
    write_findings(emb, [dict(finding("UF-1", "README.md:13", quote=quote), source="self")])
    assert upstream.reverify(emb, "UF-1") == "reverified"
    f = read_findings(emb)["UF-1"]
    assert f["reverified_commit"] == host_git(host, "rev-parse", "HEAD")
    assert not (emb / ".guide" / "cache" / "self.git").exists()
    out = upstream.draft(emb, "UF-1", run_id="r1")
    assert "README.md" in out.read_text()
    (host / "README.md").write_text("# Mini Host\n\nRewritten.\n")
    host_git(host, "add", "README.md")
    host_git(host, "commit", "--quiet", "-m", "rewrite")
    write_findings(emb, [dict(finding("UF-2", "README.md:13", quote=quote), source="self")])
    assert upstream.reverify(emb, "UF-2") == "needs-review"


def test_own_remotes_of_a_separate_guide_inside_another_repository(tmp_path, render_fixture_guide):
    outer = tmp_path / "outer"
    outer.mkdir()
    subprocess.run(["git", "init", "-q", str(outer)], check=True)
    subprocess.run(["git", "-C", str(outer), "remote", "add", "origin", "https://github.com/acme/outer.git"], check=True)
    inner = outer / "guide"
    import shutil
    shutil.copytree(render_fixture_guide, inner)
    assert upstream._own_remotes(guidecfg.load_guide(inner)) == []


# --- whole-document load and save (specs/009 T010) ---------------------------------------

import upstreamplan  # noqa: E402


def write_doc(root: Path, findings: list[dict], clusters: list[dict] = (), excluded: list[str] = (),
              **extra) -> None:
    path = root / "findings" / "upstream.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"findings": findings}
    if clusters:
        data["clusters"] = list(clusters)
    if excluded:
        data["excluded"] = list(excluded)
    data.update(extra)
    path.write_text(yaml.safe_dump(data, sort_keys=False))


def read_doc(root: Path) -> dict:
    return yaml.safe_load((root / "findings" / "upstream.yaml").read_text())


def cluster(cid: str, members: list[str], status: str = "planned", **extra) -> dict:
    return {"id": cid, "source": "mini", "title": f"Title of {cid}", "rationale": "One shared cause.",
            "status": status, "findings": list(members), **extra}


def test_reverify_dedupe_record_keep_the_plan(render_fixture_guide):
    root = render_fixture_guide
    write_doc(root, [finding("UF-1", "README.md:8"), finding("UF-2", "config/defaults.yaml:3", quote="port: 9090"),
                     finding("UF-3", "docs/setup.md:2", quote="9090", status="reverified")],
              clusters=[cluster("UC-1", ["UF-3"])], excluded=["UF-2"], notes="kept as is")
    upstream.reverify(root, "UF-1")
    upstream.dedupe(root)
    upstream.record(root, "UF-1", "drafted")
    data = read_doc(root)
    assert data["clusters"] == [cluster("UC-1", ["UF-3"])]
    assert data["excluded"] == ["UF-2"]
    assert data["notes"] == "kept as is"
    assert list(data) == ["findings", "clusters", "excluded", "notes"]


def test_record_refuses_handed_off(tmp_path):
    """Review fix: handed-off is recorded only by `brainstorm record`, after sanitize (FR-024)."""
    root = tmp_path / "g"
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status="reverified")])
    before = (root / "findings" / "upstream.yaml").read_bytes()
    with pytest.raises(upstream.UpstreamError, match="brainstorm record"):
        upstream.record(root, "UF-1", "handed-off")
    assert (root / "findings" / "upstream.yaml").read_bytes() == before


@pytest.mark.parametrize("status", ["approved", "filed", "rejected"])
def test_record_refuses_cluster_only_statuses_for_members(tmp_path, status):
    """Review fix: a cluster member is approved, filed, or rejected only with its cluster (FR-017)."""
    root = tmp_path / "g"
    current = "approved" if status == "filed" else "drafted"
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status=current),
                     dict(finding("UF-2", "README.md:9"), status=current)],
              clusters=[cluster("UC-1", ["UF-1", "UF-2"], status="drafted", accepted=True)])
    with pytest.raises(upstream.UpstreamError, match="cluster record UC-1"):
        upstream.record(root, "UF-1", status, filed="https://x/1", note="n")
    assert read_doc(root)["findings"][0]["status"] == current
    if current == "drafted":  # leaving the cluster stays possible: back to reverified, then dropped
        upstream.record(root, "UF-1", "reverified")
        upstream.record(root, "UF-1", "dropped", note="covered by existing report https://x/2")
        assert read_doc(root)["clusters"][0]["findings"] == ["UF-2"]


def test_draft_single_refuses_a_cluster_member(tmp_path):
    root = tmp_path / "g"
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status="reverified")],
              clusters=[cluster("UC-1", ["UF-1"])])
    with pytest.raises(upstream.UpstreamError, match="draft --cluster UC-1"):
        upstream.draft(root, "UF-1")


def test_drafted_back_to_reverified_allowed(tmp_path):
    root = tmp_path / "g"
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status="drafted")])
    assert upstream.record(root, "UF-1", "reverified")["status"] == "reverified"


def test_cli_record_handed_off_refused(tmp_path):
    root = tmp_path / "g"
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status="reverified")])
    proc = run_cli("record", "--root", str(root), "UF-1", "--status", "handed-off")
    assert proc.returncode == 2 and "brainstorm record" in proc.stderr
    proc = run_cli("record", "--root", str(root), "UF-1", "--status", "handed-off", "--document", "b/01-x.md")
    assert proc.returncode == 2
    assert read_doc(root)["findings"][0]["status"] == "reverified"


def test_dropped_member_leaves_its_cluster(tmp_path):
    root = tmp_path / "g"
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status="reverified"),
                     dict(finding("UF-2", "docs/x.md:1", quote="x"), status="reverified"),
                     dict(finding("UF-3", "docs/y.md:1", quote="y"), status="reverified")],
              clusters=[cluster("UC-1", ["UF-1", "UF-2"]), cluster("UC-2", ["UF-3"])])
    upstream.record(root, "UF-1", "dropped", note="covered by existing report")
    assert read_doc(root)["clusters"] == [cluster("UC-1", ["UF-2"]), cluster("UC-2", ["UF-3"])]
    upstream.record(root, "UF-3", "dropped", note="fixed upstream")
    assert read_doc(root)["clusters"] == [cluster("UC-1", ["UF-2"])]


def test_dedupe_merge_removes_member_from_cluster(render_fixture_guide):
    root = render_fixture_guide
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status="reverified"),
                     dict(finding("UF-2", "README.md:7-9", quote="by default"), status="reverified")],
              clusters=[cluster("UC-1", ["UF-1"]), cluster("UC-2", ["UF-2"])])
    assert [(m.kept, m.merged) for m in upstream.dedupe(root)] == [("UF-1", "UF-2")]
    assert read_doc(root)["clusters"] == [cluster("UC-1", ["UF-1"])]


def test_save_refuses_an_invalid_plan(tmp_path):
    root = tmp_path / "g"
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status="drafted")],
              clusters=[cluster("UC-1", ["UF-1"]), cluster("UC-2", ["UF-1"])])
    before = (root / "findings" / "upstream.yaml").read_bytes()
    # a valid transition, so only the plan check can refuse it
    with pytest.raises(upstream.UpstreamError, match="already belongs to UC-1"):
        upstream.record(root, "UF-1", "reverified")
    assert (root / "findings" / "upstream.yaml").read_bytes() == before




def test_reverify_leaves_a_handed_off_finding_alone(tmp_path):
    """Checkpoint review: handed-off is terminal like filed (FR-025)."""
    root = tmp_path / "g"
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status="handed-off", document="b/01-x.md")],
              clusters=[cluster("UC-1", ["UF-1"], status="handed-off", document="b/01-x.md")])
    assert upstream.reverify(root, "UF-1") == "handed-off"
    assert read_doc(root)["findings"][0]["status"] == "handed-off"


# --- cluster drafts (T023) --------------------------------------------------------------


def three_findings(root: Path, naming: bool = False) -> None:
    write_doc(root, [
        finding("UF-1", "README.md:8", proposal="Say 9090 in the README."),
        finding("UF-2", "config/defaults.yaml:3", quote="port: 9090",
                kind="naming-ux" if naming else "doc-drift",
                summary="The setting name port is ambiguous.", proposal="Call it server.port."),
        finding("UF-3", "README.md:8", summary="Third item."),
    ])
    for fid in ("UF-1", "UF-2", "UF-3"):
        upstream.reverify(root, fid)


def plan_and_accept(root: Path, *groups: list[str], accept: bool = True) -> None:
    data = guidecfg.load_findings_file(root)
    new = {"sources": [{"source": "mini", "clusters": [
        {"title": f"Group {i + 1}", "rationale": f"Rationale {i + 1}.", "findings": g}
        for i, g in enumerate(groups)]}]}
    data = upstreamplan.set_plan(data, new)
    if accept:
        upstreamplan.accept(data, "mini")
    guidecfg.save_findings_file(root, data)


def test_draft_cluster_refuses_unaccepted(render_fixture_guide):
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1", "UF-2", "UF-3"], accept=False)
    with pytest.raises(upstream.UpstreamError) as err:
        upstream.draft_cluster(root, "UC-1", run_id="r1")
    assert "accept" in str(err.value)
    proc = run_cli("draft", "--root", str(root), "--offline", "--cluster", "UC-1")
    assert proc.returncode == 2


def test_draft_cluster_three_members(render_fixture_guide):
    root = render_fixture_guide
    three_findings(root, naming=True)
    plan_and_accept(root, ["UF-1", "UF-2", "UF-3"])
    path = upstream.draft_cluster(root, "UC-1", run_id="r1")
    assert path == root / ".guide" / "runs" / "r1" / "drafts" / "UC-1.md"
    text = path.read_text()
    assert text.startswith("# Group 1\n\n")
    for fid in ("UF-1", "UF-2", "UF-3"):
        assert f"<!-- {fid} -->" in text
    assert text.count("- [ ] ") == 3
    assert "Rationale 1." in text and PORT_QUOTE in text
    assert "renaming affects existing users" in text
    assert "**The setting name port is ambiguous.**" in text and "Call it server.port." in text
    assert "{{" not in text
    data = read_doc(root)
    assert data["clusters"][0]["status"] == "drafted" and data["clusters"][0]["run"] == "r1"
    assert {f["status"] for f in data["findings"]} == {"drafted"}
    guide = guidecfg.load_guide(root)
    assert upstream.sanitize(text, guide, private_check=lambda s: False, own_remotes=[]) == []


def test_draft_cluster_one_member_matches_single_format(render_fixture_guide):
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1"], ["UF-2", "UF-3"])
    text = upstream.draft_cluster(root, "UC-1", run_id="r1").read_text()
    assert "## Where" in text and "## Evidence" in text and "- [ ]" not in text
    assert text.rstrip().endswith("<!-- UF-1 -->")
    # the single-finding path refuses cluster members, so render it from a plan-free copy
    path = root / "findings" / "upstream.yaml"
    saved = path.read_bytes()
    doc = yaml.safe_load(saved)
    doc.pop("clusters", None)
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    single = upstream.draft(root, "UF-1", run_id="r2").read_text()
    path.write_bytes(saved)
    body = text.split("\n\n", 1)[1].rsplit("\n\n<!-- UF-1 -->", 1)[0]
    assert body.strip() == single.split("\n\n", 1)[1].strip()


def test_draft_cluster_related_line(render_fixture_guide):
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1", "UF-2"], ["UF-3"])
    url = "https://github.com/acme-oss/minisvc/issues/12"
    text = upstream.draft_cluster(root, "UC-1", run_id="r1", related=[url]).read_text()
    summary = text.split("## Summary", 1)[1].split("## Items", 1)[0]
    assert f"Related existing report: {url}" in summary
    proc = run_cli("draft", "--root", str(root), "--offline", "--run-id", "r2", "--cluster", "UC-2",
                   "--related", url)
    assert proc.returncode == 0, proc.stderr
    assert f"Related existing report: {url}" in Path(proc.stdout.strip()).read_text()


def test_draft_cluster_trims_long_quotes_and_exit_3(render_fixture_guide):
    root = render_fixture_guide
    long_quote = "x" * 25000
    write_doc(root, [dict(finding(f"UF-{n}", "README.md:8", quote=long_quote), status="reverified",
                          reverified_commit="a" * 40) for n in (1, 2, 3)])
    plan_and_accept(root, ["UF-1", "UF-2", "UF-3"])
    text = upstream.draft_cluster(root, "UC-1", run_id="r1").read_text()
    assert long_quote not in text and "README.md" in text
    # still too long: evidence alone exceeds the limit
    write_doc(root, [dict(finding(f"UF-{n}", "README.md:8"), status="reverified", evidence="e" * 25000,
                          reverified_commit="a" * 40) for n in (1, 2, 3)])
    plan_and_accept(root, ["UF-1", "UF-2", "UF-3"])
    with pytest.raises(upstream.DraftTooLong):
        upstream.draft_cluster(root, "UC-1", run_id="r9")
    assert not (root / ".guide" / "runs" / "r9" / "drafts" / "UC-1.md").exists()
    assert {f["status"] for f in read_doc(root)["findings"]} == {"reverified"}
    assert read_doc(root)["clusters"][0]["status"] == "planned"
    proc = run_cli("draft", "--root", str(root), "--offline", "--run-id", "r9", "--cluster", "UC-1")
    assert proc.returncode == 3
    assert "split" in proc.stderr


def test_cluster_sync_returns_removed_findings(render_fixture_guide):
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1", "UF-2", "UF-3"])
    path = upstream.draft_cluster(root, "UC-1", run_id="r1")
    text = path.read_text()
    edited = "\n".join(line for line in text.splitlines() if "<!-- UF-2 -->" not in line)
    path.write_text(edited)
    assert upstream.cluster_sync(root, "UC-1", path) == ["UF-2"]
    data = read_doc(root)
    assert data["clusters"][0]["findings"] == ["UF-1", "UF-3"]
    status = {f["id"]: f["status"] for f in data["findings"]}
    assert status == {"UF-1": "drafted", "UF-2": "reverified", "UF-3": "drafted"}
    assert [f["id"] for f in upstreamplan.unassigned(guidecfg.load_findings_file(root))] == ["UF-2"]
    proc = run_cli("cluster", "sync", "--root", str(root), "UC-1", str(path))
    assert proc.returncode == 0 and proc.stdout.strip() == ""


def test_cluster_sync_removing_every_item_is_refused(render_fixture_guide):
    """Review fix: removing the only (or every) item is a rejection; sync refuses so the
    edited draft is never filed under the old membership."""
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1"], ["UF-2", "UF-3"])
    path = upstream.draft_cluster(root, "UC-1", run_id="r1")
    path.write_text(path.read_text().replace("<!-- UF-1 -->", ""))
    before = read_doc(root)
    proc = run_cli("cluster", "sync", "--root", str(root), "UC-1", str(path))
    assert proc.returncode == 2
    assert "rejection" in proc.stderr and "--status rejected" in proc.stderr
    assert read_doc(root) == before


def test_cluster_sync_refuses_an_approved_cluster(render_fixture_guide):
    """Review fix: removing an item from an approved draft would orphan an approved finding."""
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1", "UF-2"], ["UF-3"])
    path = upstream.draft_cluster(root, "UC-1", run_id="r1")
    upstream.cluster_record(root, "UC-1", "approved")
    path.write_text(path.read_text().replace("<!-- UF-2 -->", ""))
    before = read_doc(root)
    with pytest.raises(upstream.UpstreamError, match="approved"):
        upstream.cluster_sync(root, "UC-1", path)
    assert read_doc(root) == before


def test_cluster_record_filed_needs_approved(render_fixture_guide):
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1", "UF-2"], ["UF-3"])
    upstream.draft_cluster(root, "UC-1", run_id="r1")
    url = "https://github.com/acme-oss/minisvc/issues/88"
    with pytest.raises(upstream.UpstreamError):
        upstream.cluster_record(root, "UC-1", "filed", filed=url)
    proc = run_cli("cluster", "record", "--root", str(root), "UC-1", "--status", "approved")
    assert proc.returncode == 0, proc.stderr
    with pytest.raises(upstream.UpstreamError):
        upstream.cluster_record(root, "UC-1", "filed")
    upstream.cluster_record(root, "UC-1", "filed", filed=url)
    data = read_doc(root)
    c1 = data["clusters"][0]
    assert c1["status"] == "filed" and c1["filed"] == url
    status = {f["id"]: (f["status"], f.get("filed")) for f in data["findings"]}
    assert status == {"UF-1": ("filed", url), "UF-2": ("filed", url), "UF-3": ("reverified", None)}


def test_cluster_record_rejected(render_fixture_guide):
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1", "UF-2"], ["UF-3"])
    upstream.draft_cluster(root, "UC-1", run_id="r1")
    with pytest.raises(upstream.UpstreamError):
        upstream.cluster_record(root, "UC-1", "rejected")
    upstream.cluster_record(root, "UC-1", "rejected", note="not now")
    data = read_doc(root)
    assert data["clusters"][0]["status"] == "rejected" and data["clusters"][0]["note"] == "not now"
    assert {f["id"]: f["status"] for f in data["findings"]} == {
        "UF-1": "rejected", "UF-2": "rejected", "UF-3": "reverified"}


def test_existing_cluster_uses_search(render_fixture_guide):
    root = render_fixture_guide
    data = yaml.safe_load((root / "baseline.yaml").read_text())
    data["sources"][0]["repo"] = "https://github.com/acme-oss/minisvc.git"
    data.pop("change_requests")
    (root / "baseline.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status="reverified")],
              clusters=[dict(cluster("UC-1", ["UF-1"]), title="Port documentation drift")])
    calls = []

    def search(slug, query):
        calls.append((slug, query))
        return [{"url": "https://github.com/acme-oss/minisvc/issues/5", "title": "port"}]

    assert upstream.existing_cluster(root, "UC-1", search=search) == ["https://github.com/acme-oss/minisvc/issues/5"]
    assert calls[0][0] == "acme-oss/minisvc"
    assert "port" in calls[0][1] and "documentation" in calls[0][1]


def test_cli_plan_round_trip(render_fixture_guide, tmp_path):
    root = render_fixture_guide
    three_findings(root)
    proc = run_cli("plan", "export", "--root", str(root), "--source", "mini")
    assert proc.returncode == 0, proc.stderr
    exported = yaml.safe_load(proc.stdout)
    assert [u["id"] for u in exported["sources"][0]["unassigned"]] == ["UF-1", "UF-2", "UF-3"]
    plan_file = tmp_path / "plan.yaml"
    plan_file.write_text(yaml.safe_dump({"sources": [{"source": "mini", "clusters": [
        {"title": "Ports", "rationale": "Same port value.", "findings": ["UF-1", "UF-3"]},
        {"title": "Names", "rationale": "Naming.", "findings": ["UF-2"]}]}]}))
    proc = run_cli("plan", "set", "--root", str(root), str(plan_file))
    assert proc.returncode == 0, proc.stderr
    saved = yaml.safe_load(proc.stdout)["sources"][0]
    assert [(c["id"], c["accepted"]) for c in saved["clusters"]] == [("UC-1", False), ("UC-2", False)]
    assert run_cli("draft", "--root", str(root), "--offline", "--cluster", "UC-1").returncode == 2
    assert run_cli("plan", "accept", "--root", str(root), "--source", "mini").returncode == 0
    proc = run_cli("draft", "--root", str(root), "--offline", "--run-id", "r1", "--cluster", "UC-1")
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip().endswith("drafts/UC-1.md")
    assert run_cli("draft", "--root", str(root)).returncode == 2


def test_cli_plan_help():
    assert run_cli("plan", "--help").returncode == 0




# --- brainstorm documents (T034) -----------------------------------------------------------


def brainstorm_ready(root: Path) -> None:
    three_findings(root)
    plan_and_accept(root, ["UF-1", "UF-3"], ["UF-2"])


def test_brainstorm_render_numbering_and_layout(render_fixture_guide):
    root = render_fixture_guide
    brainstorm_ready(root)
    target = root / "findings" / "brainstorm"
    first = upstream.brainstorm_render(root, "findings/brainstorm", "Install docs: ports & names, and more words", ["UC-1"])
    assert first == target / "01-install-docs-ports-names-and.md"
    text = first.read_text()
    assert text.startswith("# Brainstorm: Install docs")
    for heading in ("**Date:** ", "**Status:** active", "## Problem Framing", "## Proposals",
                    "## Key Requirements", "## Open Questions", "### Group 1"):
        assert heading in text
    assert PORT_QUOTE in text and "Say 9090 in the README." in text and "`README.md:8`" in text
    assert "{{" not in text
    second = upstream.brainstorm_render(root, target, "Names", ["UC-2"])
    assert second.name == "02-names.md"
    assert first.read_text() == text  # never overwritten


def test_brainstorm_render_next_free_number(render_fixture_guide, tmp_path):
    root = render_fixture_guide
    brainstorm_ready(root)
    target = tmp_path / "checkout" / "brainstorm"
    target.mkdir(parents=True)
    (target / "01-x.md").write_text("keep me\n")
    (target / "07-y.md").write_text("keep me too\n")
    out = upstream.brainstorm_render(root, target, "Ports", ["UC-1"])
    assert out.name == "08-ports.md"
    assert (target / "01-x.md").read_text() == "keep me\n"


def test_brainstorm_render_refusals(render_fixture_guide):
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1", "UF-3"], ["UF-2"], accept=False)
    with pytest.raises(upstream.UpstreamError, match="not accepted"):
        upstream.brainstorm_render(root, "findings/brainstorm", "Ports", ["UC-1"])
    data = guidecfg.load_findings_file(root)
    data["findings"].append(dict(finding("UF-4", "README.md:8"), source="other", status="reverified"))
    data["clusters"].append({"id": "UC-3", "source": "other", "title": "Other", "rationale": "r",
                             "status": "planned", "accepted": True, "findings": ["UF-4"]})
    upstreamplan.accept(data, "mini")
    guidecfg.save_findings_file(root, data)
    with pytest.raises(upstream.UpstreamError, match="clusters of one source"):
        upstream.brainstorm_render(root, "findings/brainstorm", "Mixed", ["UC-1", "UC-3"])
    upstream.draft_cluster(root, "UC-2", run_id="r1")
    with pytest.raises(upstream.UpstreamError) as err:
        upstream.brainstorm_render(root, "findings/brainstorm", "Ports", ["UC-1"], run_id="r1")
    assert "FR-011" in str(err.value)
    # a draft left over from an earlier run does not block the brainstorm path in a later run
    assert upstream.brainstorm_render(root, "findings/brainstorm", "Ports", ["UC-1"], run_id="r2").is_file()


def test_brainstorm_record_sanitizes_and_records(render_fixture_guide):
    root = render_fixture_guide
    brainstorm_ready(root)
    doc = upstream.brainstorm_render(root, "findings/brainstorm", "Ports", ["UC-1"])
    clean = doc.read_text()
    doc.write_text(clean + "\nThe rollout for ACME Corp needs this.\n")
    with pytest.raises(upstream.SanitizeFailed):
        upstream.brainstorm_record(root, doc, ["UC-1"], private_check=lambda s: False, own_remotes=[])
    doc.write_text(clean + "\nAuthorization: Bearer abc.def.ghi\n")
    with pytest.raises(upstream.SanitizeFailed):
        upstream.brainstorm_record(root, doc, ["UC-1"], private_check=lambda s: False, own_remotes=[])
    assert {f["status"] for f in read_doc(root)["findings"]} == {"reverified"}
    own = "https://github.com/rhuss/minisvc-guide"
    doc.write_text(clean + f"\nBackground: {own}/pull/3\n")
    warnings = upstream.brainstorm_record(root, doc, ["UC-1"], private_check=lambda s: False,
                                          own_remotes=["git@github.com:rhuss/minisvc-guide.git"], run_id="r1")
    assert warnings == []
    data = read_doc(root)
    c1 = data["clusters"][0]
    assert c1["status"] == "handed-off" and c1["document"] == "findings/brainstorm/01-ports.md"
    assert c1["run"] == "r1" and "accepted" not in c1
    status = {f["id"]: (f["status"], f.get("document")) for f in data["findings"]}
    assert status == {"UF-1": ("handed-off", "findings/brainstorm/01-ports.md"),
                      "UF-2": ("reverified", None),
                      "UF-3": ("handed-off", "findings/brainstorm/01-ports.md")}
    assert upstreamplan.unassigned(guidecfg.load_findings_file(root)) == []
    # the same source cannot go to issues in the same run (FR-011)
    with pytest.raises(upstream.UpstreamError):
        upstream.draft_cluster(root, "UC-2", run_id="r1")


def test_brainstorm_record_refuses_a_source_that_went_to_issues_in_the_run(render_fixture_guide):
    root = render_fixture_guide
    brainstorm_ready(root)
    doc = upstream.brainstorm_render(root, "findings/brainstorm", "Ports", ["UC-1"])
    upstream.draft_cluster(root, "UC-2", run_id="r1")
    upstream.cluster_record(root, "UC-2", "rejected", note="not now")
    with pytest.raises(upstream.UpstreamError) as err:
        upstream.brainstorm_record(root, doc, ["UC-1"], private_check=lambda s: False, own_remotes=[],
                                   run_id="r1")
    assert "FR-011" in str(err.value)
    upstream.brainstorm_record(root, doc, ["UC-1"], private_check=lambda s: False, own_remotes=[], run_id="r2")


def test_brainstorm_record_outside_checkout_path(render_fixture_guide, tmp_path):
    root = render_fixture_guide
    brainstorm_ready(root)
    checkout = tmp_path / "work" / "minisvc"
    subprocess.run(["git", "init", "-q", str(checkout)], check=True)
    (checkout / ".specify").mkdir()
    doc = upstream.brainstorm_render(root, checkout / "brainstorm", "Ports", ["UC-1"])
    upstream.brainstorm_record(root, doc, ["UC-1"], private_check=lambda s: False, own_remotes=[])
    assert read_doc(root)["clusters"][0]["document"] == "minisvc/brainstorm/01-ports.md"


def test_cli_brainstorm(render_fixture_guide):
    root = render_fixture_guide
    brainstorm_ready(root)
    proc = run_cli("brainstorm", "render", "--root", str(root), "--target", str(root / "findings" / "brainstorm"),
                   "--title", "Install docs", "UC-1", "UC-2")
    assert proc.returncode == 0, proc.stderr
    doc = Path(proc.stdout.strip())
    assert doc.name == "01-install-docs.md"
    doc.write_text(doc.read_text() + "\nTracked in MINI-42.\n")
    proc = run_cli("brainstorm", "record", "--root", str(root), "--offline", str(doc), "UC-1", "UC-2")
    assert proc.returncode == 1
    assert "MINI-42" in proc.stdout + proc.stderr
    doc.write_text(doc.read_text().replace("Tracked in MINI-42.\n", ""))
    proc = run_cli("brainstorm", "record", "--root", str(root), "--offline", "--run-id", "r1", str(doc), "UC-1", "UC-2")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert {f["status"] for f in read_doc(root)["findings"]} == {"handed-off"}


def test_sanitize_allow_own_repo(render_fixture_guide, tmp_path):
    guide = guidecfg.load_guide(render_fixture_guide)
    text = "Background: https://github.com/rhuss/minisvc-guide/pull/3"
    remotes = ["git@github.com:rhuss/minisvc-guide.git"]
    assert any(p.kind == "own-repo" for p in upstream.sanitize(text, guide, lambda s: False, remotes))
    assert upstream.sanitize(text, guide, lambda s: False, remotes, allow_own_repo=True) == []


def test_brainstorm_path_end_to_end(render_fixture_guide):
    """specs/009 T044: plan set, accept, render, a framing written by the model, record."""
    root = render_fixture_guide
    write_doc(root, [
        finding("UF-1", "README.md:8", proposal="Say 9090 in the README."),
        finding("UF-2", "config/defaults.yaml:3", quote="port: 9090", kind="naming-ux",
                summary="The setting name port is ambiguous."),
        finding("UF-3", "README.md:8", summary="Third item."),
        finding("UF-4", "README.md:8", summary="Fourth item."),
    ])
    for fid in ("UF-1", "UF-2", "UF-3", "UF-4"):
        assert upstream.reverify(root, fid) == "reverified"
    data = guidecfg.load_findings_file(root)
    data = upstreamplan.set_plan(data, {"sources": [{"source": "mini", "clusters": [
        {"title": "Port documentation", "rationale": "The README lags behind the defaults.", "findings": ["UF-1", "UF-3"]},
        {"title": "Setting names", "rationale": "Names users stumble over.", "findings": ["UF-2"]},
        {"title": "Small fixes", "rationale": "Unrelated small items.", "findings": ["UF-4"]}]}]})
    guidecfg.save_findings_file(root, data)
    assert run_cli("plan", "accept", "--root", str(root), "--source", "mini").returncode == 0
    docs = [upstream.brainstorm_render(root, "findings/brainstorm", "Port documentation", ["UC-1"]),
            upstream.brainstorm_render(root, "findings/brainstorm", "Small fixes", ["UC-2", "UC-3"])]
    assert [d.name for d in docs] == ["01-port-documentation.md", "02-small-fixes.md"]
    for doc in docs:
        text = doc.read_text()
        start = text.index("## Problem Framing")
        end = text.index("## Proposals")
        doc.write_text(text[:start] + "## Problem Framing\n\nThe documented defaults drift from the "
                       "configuration file.\n\n" + text[end:])
        assert upstream.brainstorm_record(root, doc, ["UC-1"] if "01-" in doc.name else ["UC-2", "UC-3"],
                                          private_check=lambda s: False, own_remotes=[], run_id="r1") == []
    final = read_doc(root)
    assert {c["id"]: (c["status"], c["document"]) for c in final["clusters"]} == {
        "UC-1": ("handed-off", "findings/brainstorm/01-port-documentation.md"),
        "UC-2": ("handed-off", "findings/brainstorm/02-small-fixes.md"),
        "UC-3": ("handed-off", "findings/brainstorm/02-small-fixes.md")}
    assert {f["id"]: f["status"] for f in final["findings"]} == {fid: "handed-off" for fid in
                                                                ("UF-1", "UF-2", "UF-3", "UF-4")}
    assert all(not Path(f["document"]).is_absolute() for f in final["findings"])
    assert guidecfg.check_plan(guidecfg.load_findings_file(root), sources={"mini"}) == []
    assert upstreamplan.export(guidecfg.load_findings_file(root))["sources"] == []


# --- review fixes (deep review of specs/009) ------------------------------------------


def github_source(root: Path) -> None:
    data = yaml.safe_load((root / "baseline.yaml").read_text())
    data["sources"][0]["repo"] = "https://github.com/acme-oss/minisvc.git"
    data.pop("change_requests", None)
    (root / "baseline.yaml").write_text(yaml.safe_dump(data, sort_keys=False))


def test_draft_cluster_links_each_item_at_its_reverified_commit(render_fixture_guide):
    """FR-014: every checklist item links to the cited lines at the re-verified commit, and
    the provenance note names the commits; cutting quotes keeps the links."""
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1", "UF-2", "UF-3"])
    github_source(root)
    doc = read_doc(root)
    other = "1" * 40
    doc["findings"][2]["reverified_commit"] = other
    guidecfg.save_findings_file(root, doc)
    head = doc["findings"][0]["reverified_commit"]
    text = upstream.draft_cluster(root, "UC-1", run_id="r1").read_text()
    assert f"https://github.com/acme-oss/minisvc/blob/{head}/README.md#L8" in text
    assert f"https://github.com/acme-oss/minisvc/blob/{head}/config/defaults.yaml#L3" in text
    assert f"https://github.com/acme-oss/minisvc/blob/{other}/README.md#L8" in text
    provenance = text.rsplit("---", 1)[1]
    assert f"`{head}`" in provenance and f"`{other}`" in provenance
    data = read_doc(root)
    members = [f for f in data["findings"] if f["id"] in ("UF-1", "UF-2", "UF-3")]
    cut = upstream._cluster_body(data["clusters"][0], members, guidecfg.load_baseline(root).source("mini"),
                                 None, (), quotes=False)
    assert f"https://github.com/acme-oss/minisvc/blob/{head}/README.md#L8" in cut
    assert "  > " not in cut


def test_resume_after_interrupted_filing(render_fixture_guide):
    """SC-004 and the interrupted-approval edge case: filed clusters show as done, an
    approved but unfiled cluster can still be filed after a reload."""
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1"], ["UF-2", "UF-3"])
    upstream.draft_cluster(root, "UC-1", run_id="r1")
    upstream.draft_cluster(root, "UC-2", run_id="r1")
    upstream.cluster_record(root, "UC-1", "approved")
    upstream.cluster_record(root, "UC-1", "filed", filed="https://x/issues/1")
    upstream.cluster_record(root, "UC-2", "approved")
    # a new session: reload from disk, re-verify everything, and look at the plan
    for fid in ("UF-1", "UF-2", "UF-3"):
        assert upstream.reverify(root, fid) in ("filed", "approved")
    plan = upstreamplan.export(guidecfg.load_findings_file(root), "mini")["sources"][0]
    assert [c["id"] for c in plan["closed"]] == ["UC-1"] and plan["closed"][0]["filed"] == "https://x/issues/1"
    assert [(c["id"], c["status"]) for c in plan["clusters"]] == [("UC-2", "drafted")]
    upstream.cluster_record(root, "UC-2", "filed", filed="https://x/issues/2")
    assert {f["id"]: f["status"] for f in read_doc(root)["findings"]} == {
        "UF-1": "filed", "UF-2": "filed", "UF-3": "filed"}


def test_export_names_the_run_of_a_drafted_cluster(render_fixture_guide):
    """A resumed run (new run id) finds an interrupted draft under its own run directory."""
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1"], ["UF-2", "UF-3"])
    upstream.draft_cluster(root, "UC-1", run_id="r1")
    views = upstreamplan.export(guidecfg.load_findings_file(root), "mini")["sources"][0]["clusters"]
    assert [(c["id"], c.get("run")) for c in views] == [("UC-1", "r1"), ("UC-2", None)]


def test_plan_edit_refuses_a_malformed_plan(render_fixture_guide):
    root = render_fixture_guide
    three_findings(root)
    path = root / "findings" / "upstream.yaml"
    path.write_text(path.read_text() + "clusters: [garbage]\n")
    before = path.read_bytes()
    proc = run_cli("plan", "exclude", "--root", str(root), "UF-1")
    assert proc.returncode == 2 and "must be a mapping" in proc.stderr
    assert path.read_bytes() == before


def test_redraft_keeps_membership(render_fixture_guide):
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1", "UF-2"], ["UF-3"])
    upstream.draft_cluster(root, "UC-1", run_id="r1")
    upstream.draft_cluster(root, "UC-1", run_id="r1")
    data = read_doc(root)
    assert data["clusters"][0]["findings"] == ["UF-1", "UF-2"] and data["clusters"][0]["status"] == "drafted"


@pytest.mark.parametrize("bad_id", ["../../../../ESCAPED", "UC-1/../../x", "uc-1"])
def test_draft_cluster_refuses_a_malformed_cluster_id(render_fixture_guide, bad_id):
    """Review fix: a hand-edited cluster id never becomes a path outside .guide/runs/."""
    root = render_fixture_guide
    three_findings(root)
    doc = read_doc(root)
    doc["clusters"] = [dict(cluster(bad_id, ["UF-1"]), accepted=True)]
    guidecfg.save_findings_file(root, doc)
    with pytest.raises(upstream.UpstreamError, match="invalid cluster id"):
        upstream.draft_cluster(root, bad_id, run_id="r1")
    assert not (root / "ESCAPED.md").exists() and not list(root.rglob("*ESCAPED*"))


@pytest.mark.parametrize("bad_run", ["../../x", "a/b", ".hidden", "r1/.."])
def test_run_id_is_validated(render_fixture_guide, bad_run):
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1"], ["UF-2", "UF-3"])
    with pytest.raises(upstream.UpstreamError, match="invalid run id"):
        upstream.draft_cluster(root, "UC-1", run_id=bad_run)
    with pytest.raises(upstream.UpstreamError, match="invalid run id"):
        upstream.brainstorm_render(root, "findings/brainstorm", "T", ["UC-1"], run_id=bad_run)
    assert read_doc(root)["clusters"][0]["status"] == "planned"


def test_draft_budget_per_source_and_run(render_fixture_guide):
    """Review fix (SC-001): at most five issue drafts per source in one run, even after a split."""
    root = render_fixture_guide
    write_doc(root, [finding(f"UF-{i}", "README.md:8", summary=f"Item {i}.") for i in range(1, 7)])
    for i in range(1, 7):
        upstream.reverify(root, f"UF-{i}")
    plan_and_accept(root, *[[f"UF-{i}"] for i in range(1, 6)], accept=False)
    data = guidecfg.load_findings_file(root)
    upstreamplan.exclude(data, ["UF-6"])
    upstreamplan.accept(data, "mini")
    guidecfg.save_findings_file(root, data)
    for i in range(1, 6):
        upstream.draft_cluster(root, f"UC-{i}", run_id="r1")
    upstream.cluster_record(root, "UC-1", "rejected", note="not now")
    data = guidecfg.load_findings_file(root)
    upstreamplan.include(data, ["UF-6"])
    plan = upstreamplan.export(data, "mini")["sources"][0]
    new = {"sources": [{"source": "mini", "clusters": [
        {"id": c["id"], "title": c["title"], "rationale": c["rationale"], "findings": c["findings"]}
        for c in plan["clusters"]] + [{"title": "Six", "rationale": "Later.", "findings": ["UF-6"]}]}]}
    data = upstreamplan.set_plan(data, new)
    upstreamplan.accept(data, "mini")
    guidecfg.save_findings_file(root, data)
    with pytest.raises(upstream.UpstreamError, match="SC-001"):
        upstream.draft_cluster(root, "UC-6", run_id="r1")
    upstream.draft_cluster(root, "UC-6", run_id="r2")


def test_existing_reports_a_failed_search(render_fixture_guide):
    """Review fix: a failed search is None (search-failed, exit 4), never "no match"."""
    root = render_fixture_guide
    github_source(root)
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status="reverified")],
              clusters=[cluster("UC-1", ["UF-1"])])
    assert upstream.existing(finding("UF-1", "README.md:8"), search=lambda s, q: None, root=root) is None
    assert upstream.existing_cluster(root, "UC-1", search=lambda s, q: None) is None
    assert upstream.existing_cluster(root, "UC-1", search=lambda s, q: []) == []


def test_cli_existing_search_failed(render_fixture_guide, tmp_path):
    root = render_fixture_guide
    github_source(root)
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status="reverified")])
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "gh").write_text("#!/bin/sh\necho 'API rate limit exceeded' >&2\nexit 1\n")
    (fake / "gh").chmod(0o755)
    env = dict(os.environ, PATH=f"{fake}:{os.environ['PATH']}")
    proc = subprocess.run([sys.executable, str(TOOLKIT / "upstream.py"), "existing", "--root", str(root), "UF-1"],
                          capture_output=True, text=True, env=env)
    assert proc.returncode == 4, proc.stderr
    assert proc.stdout.strip() == "UF-1 search-failed"


def test_dedupe_leaves_excluded_findings_alone(render_fixture_guide):
    """Review fix (FR-009): exclusion stays reversible, dedupe neither merges nor absorbs it."""
    root = render_fixture_guide
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status="reverified"),
                     dict(finding("UF-2", "README.md:8"), status="reverified"),
                     dict(finding("UF-3", "README.md:8"), status="reverified")], excluded=["UF-1"])
    merges = upstream.dedupe(root)
    assert [(m.kept, m.merged) for m in merges] == [("UF-2", "UF-3")]
    assert read_doc(root)["findings"][0]["status"] == "reverified"


def test_reverify_keeps_an_approved_finding(render_fixture_guide):
    root = render_fixture_guide
    three_findings(root)
    plan_and_accept(root, ["UF-1", "UF-2"], ["UF-3"])
    upstream.draft_cluster(root, "UC-1", run_id="r1")
    upstream.cluster_record(root, "UC-1", "approved")
    assert upstream.reverify(root, "UF-1") == "approved"
    assert read_doc(root)["findings"][0]["status"] == "approved"


def test_save_reports_a_malformed_plan_instead_of_crashing(tmp_path):
    root = tmp_path / "g"
    write_doc(root, [dict(finding("UF-1", "README.md:8"), status="reverified")])
    path = root / "findings" / "upstream.yaml"
    path.write_text(path.read_text() + "clusters: [UC-1]\n")
    with pytest.raises(upstream.UpstreamError, match="clusters"):
        upstream.record(root, "UF-1", "dropped", note="gone")


def test_brainstorm_record_needs_every_marker(render_fixture_guide):
    """Review fix (FR-025): only findings written into the document are handed off."""
    root = render_fixture_guide
    brainstorm_ready(root)
    doc = upstream.brainstorm_render(root, "findings/brainstorm", "Ports", ["UC-1"])
    doc.write_text(doc.read_text().replace("<!-- UF-3 -->", ""))
    with pytest.raises(upstream.UpstreamError, match="UF-3"):
        upstream.brainstorm_record(root, doc, ["UC-1"], private_check=lambda s: False, own_remotes=[])
    assert {f["status"] for f in read_doc(root)["findings"]} == {"reverified"}


def test_brainstorm_record_in_the_host_of_an_embedded_guide(emb):
    """FR-022, FR-024: the `self` source of an embedded guide hands off into the host
    repository's brainstorm/; links to the own repository are allowed there."""
    host = emb.parent
    host_git(host, "remote", "add", "origin", "https://github.com/acme/mini-host.git")
    quote = "Run `mini-host greet` to print a greeting."
    write_doc(emb, [dict(finding("UF-1", "README.md:13", quote=quote), source="self")])
    assert upstream.reverify(emb, "UF-1") == "reverified"
    data = upstreamplan.set_plan(guidecfg.load_findings_file(emb), {"sources": [{"source": "self", "clusters": [
        {"title": "Greeting docs", "rationale": "One page.", "findings": ["UF-1"]}]}]})
    upstreamplan.accept(data, "self")
    guidecfg.save_findings_file(emb, data)
    (host / ".specify").mkdir()
    doc = upstream.brainstorm_render(emb, host / "brainstorm", "Greeting", ["UC-1"], run_id="r1")
    doc.write_text(doc.read_text() + "\nBackground: https://github.com/acme/mini-host/pull/3\n")
    upstream.brainstorm_record(emb, doc, ["UC-1"], private_check=lambda s: False, run_id="r1")
    recorded = read_doc(emb)["clusters"][0]
    assert recorded["status"] == "handed-off"
    assert recorded["document"] == os.path.relpath(doc, emb) and not os.path.isabs(recorded["document"])


def test_brainstorm_record_warnings_do_not_block(render_fixture_guide):
    """FR-024: warnings are returned and do not block; a private repository link does."""
    root = render_fixture_guide
    brainstorm_ready(root)
    doc = upstream.brainstorm_render(root, "findings/brainstorm", "Ports", ["UC-1"])
    clean = doc.read_text()
    doc.write_text(clean + "\nSee https://github.com/other/secret-repo/issues/1\n")
    with pytest.raises(upstream.SanitizeFailed):
        upstream.brainstorm_record(root, doc, ["UC-1"], private_check=lambda s: True, own_remotes=[])
    assert {f["status"] for f in read_doc(root)["findings"]} == {"reverified"}
    warnings = upstream.brainstorm_record(root, doc, ["UC-1"], private_check=lambda s: None, own_remotes=[])
    assert [w.severity for w in warnings] == ["warning"]
    assert {f["id"]: f["status"] for f in read_doc(root)["findings"]}["UF-1"] == "handed-off"


def test_cli_brainstorm_render_reports_sanitize_problems(render_fixture_guide):
    """Review fix: the rendered evidence is checked at once, so a confidential quote is
    rewritten before anything else (the document is on disk already)."""
    root = render_fixture_guide
    brainstorm_ready(root)
    doc = read_doc(root)
    doc["findings"][0]["evidence"] = "Seen in MINI-42 during the rollout."
    guidecfg.save_findings_file(root, doc)
    proc = run_cli("brainstorm", "render", "--root", str(root), "--offline", "--target",
                   str(root / "findings" / "brainstorm"), "--title", "Ports", "UC-1")
    assert proc.returncode == 1
    assert Path(proc.stdout.strip()).is_file() and "MINI-42" in proc.stderr


def test_brainstorm_record_own_repo_link_in_a_foreign_checkout_is_an_error(render_fixture_guide, tmp_path):
    """FR-024 (amended): own-repository links are errors in any checkout that is neither the
    guide project nor the guide's own repository; the guide project case is covered by
    test_brainstorm_record_sanitizes_and_records, the own repository case by
    test_brainstorm_record_in_the_host_of_an_embedded_guide."""
    root = render_fixture_guide
    brainstorm_ready(root)
    checkout = tmp_path / "work" / "minisvc"
    subprocess.run(["git", "init", "-q", str(checkout)], check=True)
    doc = upstream.brainstorm_render(root, checkout / "brainstorm", "Ports", ["UC-1"])
    doc.write_text(doc.read_text() + "\nBackground: https://github.com/rhuss/minisvc-guide/pull/3\n")
    own = ["git@github.com:rhuss/minisvc-guide.git"]
    with pytest.raises(upstream.SanitizeFailed) as err:
        upstream.brainstorm_record(root, doc, ["UC-1"], private_check=lambda s: False, own_remotes=own)
    assert [p.kind for p in err.value.problems] == ["own-repo"]
    assert {f["status"] for f in read_doc(root)["findings"]} == {"reverified"}


def test_lives_with_guide(render_fixture_guide, emb, tmp_path):
    root = render_fixture_guide
    assert upstream.lives_with_guide(root, "findings/brainstorm/01-x.md")
    assert upstream.lives_with_guide(root, root / "findings" / "brainstorm" / "01-x.md")
    assert not upstream.lives_with_guide(root, tmp_path / "elsewhere" / "brainstorm" / "01-x.md")
    host = emb.parent
    assert upstream.lives_with_guide(emb, host / "brainstorm" / "01-x.md")
    assert not upstream.lives_with_guide(emb, host.parent / "other" / "brainstorm" / "01-x.md")


def test_cluster_query_balances_title_and_members():
    """Review fix: a long title never crowds out the member keywords."""
    query = upstream._cluster_query("Install documentation lags behind the Makefile rename everywhere",
                                    ["Makefile target deploy-all renamed", "Helm chart values outdated"])
    words = query.split()
    assert len(words) == 6
    assert words[:3] == ["install", "documentation", "lags"]
    assert "makefile" in words and "helm" in words
    assert upstream._cluster_query("Ports", []) == "ports"
