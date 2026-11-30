"""The cluster plan model (specs/009-upstream-finding-clusters, T022, T027)."""
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import guidecfg
import upstream
import upstreamplan
from upstreamplan import PlanError

TOOLKIT = Path(__file__).resolve().parents[2] / "guide" / "toolkit"


def f(n: int, source: str = "mini", status: str = "reverified", kind: str = "doc-drift") -> dict:
    return {"id": f"UF-{n}", "source": source, "kind": kind,
            "locations": [{"ref": f"README.md:{n}", "quote": f"line {n}"}],
            "summary": f"Problem number {n}", "evidence": f"Evidence {n}", "status": status}


def doc(findings, clusters=(), excluded=()) -> dict:
    return {"header": guidecfg.FINDINGS_HEADER, "findings": list(findings),
            "clusters": [dict(c) for c in clusters], "excluded": list(excluded)}


def cl(cid, members, source="mini", status="planned", **extra) -> dict:
    return {"id": cid, "source": source, "title": f"Cluster {cid}", "rationale": "Shared cause.",
            "status": status, "findings": list(members), **extra}


def plan(*clusters, source="mini") -> dict:
    return {"sources": [{"source": source, "clusters": [
        {"title": t, "rationale": "Same area.", "findings": m} if isinstance(t, str) and not t.startswith("UC-")
        else {"id": t, "title": f"Renamed {t}", "rationale": "Same area.", "findings": m}
        for t, m in clusters]}]}


# --- queries ------------------------------------------------------------------------


def test_unassigned_derivation():
    data = doc([f(1), f(2), f(3, status="drafted"), f(4, status="collected"), f(5), f(6, source="other")],
               clusters=[cl("UC-1", ["UF-1"])], excluded=["UF-5"])
    assert [x["id"] for x in upstreamplan.unassigned(data, "mini")] == ["UF-2", "UF-3"]
    assert [x["id"] for x in upstreamplan.unassigned(data)] == ["UF-2", "UF-3", "UF-6"]


def test_next_cluster_id_and_lookup():
    data = doc([f(1), f(2)], clusters=[cl("UC-3", ["UF-1"]), cl("UC-7", ["UF-2"], status="filed",
                                                               filed="https://x/1")])
    assert upstreamplan.next_cluster_id(data) == "UC-8"
    assert upstreamplan.next_cluster_id(doc([])) == "UC-1"
    assert upstreamplan.cluster_of(data, "UF-2")["id"] == "UC-7"
    assert upstreamplan.cluster_of(data, "UF-9") is None
    assert [c["id"] for c in upstreamplan.open_clusters(data)] == ["UC-3"]
    assert [c["id"] for c in upstreamplan.closed_clusters(data)] == ["UC-7"]
    with pytest.raises(PlanError):
        upstreamplan.find_cluster(data, "UC-9")


def test_export_shape():
    data = doc([f(1), f(2), f(3), f(4, status="filed"), f(5)],
               clusters=[cl("UC-1", ["UF-1", "UF-2"]),
                         cl("UC-2", ["UF-4"], status="filed", filed="https://github.com/o/r/issues/1")],
               excluded=["UF-5"])
    out = upstreamplan.export(data, "mini")
    assert list(out) == ["sources"]
    (s,) = out["sources"]
    assert s["source"] == "mini" and s["cap"] == 5
    assert s["clusters"] == [{"id": "UC-1", "title": "Cluster UC-1", "rationale": "Shared cause.",
                              "status": "planned", "accepted": False, "findings": ["UF-1", "UF-2"]}]
    assert s["unassigned"] == [{"id": "UF-3", "kind": "doc-drift", "summary": "Problem number 3"}]
    assert s["closed"] == [{"id": "UC-2", "title": "Cluster UC-2", "status": "filed",
                            "filed": "https://github.com/o/r/issues/1", "findings": ["UF-4"]}]
    assert s["excluded"] == ["UF-5"]


def test_export_without_source_lists_active_sources():
    data = doc([f(1), f(2, source="other", status="filed"), f(3, source="third")],
               clusters=[cl("UC-1", ["UF-2"], source="other", status="filed", filed="https://x/1")])
    assert [s["source"] for s in upstreamplan.export(data)["sources"]] == ["mini", "third"]


# --- set ----------------------------------------------------------------------------


def test_set_assigns_ids_and_resets_acceptance():
    data = doc([f(1), f(2), f(3)], clusters=[cl("UC-4", ["UF-1"], accepted=True)])
    new = upstreamplan.set_plan(data, plan(("UC-4", ["UF-1", "UF-2"]), ("Fresh cluster", ["UF-3"])))
    clusters = {c["id"]: c for c in new["clusters"]}
    assert set(clusters) == {"UC-4", "UC-5"}
    assert clusters["UC-4"]["title"] == "Renamed UC-4"
    assert clusters["UC-4"]["findings"] == ["UF-1", "UF-2"]
    assert clusters["UC-5"] == {"id": "UC-5", "source": "mini", "title": "Fresh cluster",
                                "rationale": "Same area.", "status": "planned", "accepted": False,
                                "findings": ["UF-3"]}
    assert all(c["accepted"] is False for c in new["clusters"])
    assert data["clusters"][0]["accepted"] is True  # the input document is unchanged


def test_set_cap_of_five():
    data = doc([f(n) for n in range(1, 7)])
    six = plan(*[(f"Cluster {n}", [f"UF-{n}"]) for n in range(1, 7)])
    with pytest.raises(PlanError) as err:
        upstreamplan.set_plan(data, six)
    assert "cap of 5" in str(err.value)
    five = plan(*[(f"Cluster {n}", [f"UF-{n}"]) for n in range(1, 5)], ("Cluster 5", ["UF-5", "UF-6"]))
    assert len(upstreamplan.set_plan(data, five)["clusters"]) == 5


def test_set_rejects_foreign_source_finding():
    data = doc([f(1), f(2, source="other")])
    with pytest.raises(PlanError) as err:
        upstreamplan.set_plan(data, plan(("A", ["UF-1", "UF-2"])))
    assert "UF-2" in str(err.value)


def test_set_rejects_ineligible_status_and_closed_member():
    data = doc([f(1, status="collected"), f(2, status="filed")],
               clusters=[cl("UC-1", ["UF-2"], status="filed", filed="https://x/1")])
    with pytest.raises(PlanError) as err:
        upstreamplan.set_plan(data, plan(("A", ["UF-1"]), ("B", ["UF-2"])))
    assert "UF-1" in str(err.value) and "UC-1" in str(err.value)


def test_set_membership_change_resets_drafted_cluster():
    data = doc([f(1, status="drafted"), f(2, status="drafted"), f(3)],
               clusters=[cl("UC-1", ["UF-1", "UF-2"], status="drafted", accepted=True, run="r1")])
    new = upstreamplan.set_plan(data, plan(("UC-1", ["UF-1"]), ("Other", ["UF-2", "UF-3"])))
    c1 = upstreamplan.find_cluster(new, "UC-1")
    assert c1["status"] == "planned" and "run" not in c1
    status = {x["id"]: x["status"] for x in new["findings"]}
    assert status["UF-2"] == "reverified"


def test_set_unchanged_drafted_cluster_stays_drafted():
    data = doc([f(1, status="approved"), f(2, status="approved"), f(3)],
               clusters=[cl("UC-1", ["UF-1", "UF-2"], status="drafted", accepted=True)])
    new = upstreamplan.set_plan(data, plan(("UC-1", ["UF-2", "UF-1"]), ("Other", ["UF-3"])))
    assert upstreamplan.find_cluster(new, "UC-1")["status"] == "drafted"
    assert {x["id"]: x["status"] for x in new["findings"]}["UF-1"] == "approved"


def test_set_drops_empty_clusters_and_removed_clusters():
    data = doc([f(1), f(2)], clusters=[cl("UC-1", ["UF-1"]), cl("UC-2", ["UF-2"])])
    new = upstreamplan.set_plan(data, plan(("UC-1", ["UF-1", "UF-2"]), ("Empty", [])))
    assert [c["id"] for c in new["clusters"]] == ["UC-1"]


@pytest.mark.parametrize("bad,message", [
    ({"sources": [{"source": "mini", "clusters": [{"title": "A", "rationale": "r", "findings": ["UF-1"]},
                                                   {"title": "B", "rationale": "r", "findings": ["UF-1"]}]}]},
     "already placed"),
    ({"sources": [{"source": "mini", "clusters": []}, {"source": "mini", "clusters": []}]}, "more than once"),
    ({"sources": [{"source": "mini", "clusters": [{"id": "UC-9", "title": "A", "rationale": "r",
                                                    "findings": ["UF-1"]}]}]}, "not an open cluster"),
    (["not", "a", "mapping"], "mapping"),
    ({"sources": [{"source": "mini", "clusters": [{"title": "", "rationale": "r", "findings": ["UF-1"]}]}]},
     "title"),
])
def test_set_rejects_malformed_input(bad, message):
    data = doc([f(1)])
    with pytest.raises(PlanError, match=message):
        upstreamplan.set_plan(data, bad)
    assert data["clusters"] == []


@pytest.mark.parametrize("members", [["UF-1"], []])
def test_set_refuses_to_orphan_approved_members(members):
    """Checkpoint review: an approved member stays in its unchanged drafted cluster."""
    data = doc([f(1, status="approved"), f(2, status="approved")],
               clusters=[cl("UC-1", ["UF-1", "UF-2"], status="drafted", accepted=True)])
    with pytest.raises(PlanError) as err:
        upstreamplan.set_plan(data, plan(("UC-1", members)))
    assert "UF-2" in str(err.value) and "approved" in str(err.value)
    with pytest.raises(PlanError):
        upstreamplan.set_plan(data, {"sources": [{"source": "mini", "clusters": []}]})


@pytest.mark.parametrize("count", [6, 25, 86])
def test_cap_holds_for_any_number_of_findings(count):
    """SC-001: five clusters cover every finding; a sixth cluster is refused."""
    data = doc([f(n) for n in range(1, count + 1)])
    ids = [f"UF-{n}" for n in range(1, count + 1)]
    groups = [ids[i::5] for i in range(5)]
    new = upstreamplan.set_plan(data, plan(*[(f"Group {i}", g) for i, g in enumerate(groups)]))
    assert len(new["clusters"]) == 5
    assert sorted(m for c in new["clusters"] for m in c["findings"]) == sorted(ids)
    upstreamplan.accept(new, "mini")
    assert all(c["accepted"] for c in new["clusters"])
    six = [ids[i::6] for i in range(6)]
    with pytest.raises(PlanError):
        upstreamplan.set_plan(data, plan(*[(f"Group {i}", g) for i, g in enumerate(six)]))


# --- accept, prune ------------------------------------------------------------------------


def test_accept():
    data = doc([f(1), f(2, source="other")], clusters=[cl("UC-1", ["UF-1"]),
                                                       cl("UC-2", ["UF-2"], source="other")])
    assert upstreamplan.accept(data, "mini") == ["UC-1"]
    assert data["clusters"][0]["accepted"] is True
    assert "accepted" not in data["clusters"][1]
    with pytest.raises(PlanError):
        upstreamplan.accept(data, "third")


def test_prune_removes_dropped_members_and_empty_clusters():
    data = doc([f(1, status="dropped"), f(2), f(3, status="merged"), f(4, status="needs-review"),
                f(5, status="filed")],
               clusters=[cl("UC-1", ["UF-1", "UF-2"]), cl("UC-2", ["UF-3", "UF-4"]),
                         cl("UC-3", ["UF-5"], status="filed", filed="https://x/1")])
    assert upstreamplan.prune(data) == ["UC-2"]
    assert [(c["id"], c["findings"]) for c in data["clusters"]] == [("UC-1", ["UF-2"]), ("UC-3", ["UF-5"])]


# --- plan edits (US2, T027) -----------------------------------------------------------------


def write_doc(root: Path, data: dict) -> None:
    guidecfg.save_findings_file(root, data)


def test_edits_persist_across_reload(tmp_path):
    root = tmp_path / "g"
    write_doc(root, doc([f(n) for n in range(1, 7)]))
    data = guidecfg.load_findings_file(root)
    data = upstreamplan.set_plan(data, plan(("Ports", ["UF-1", "UF-2"]), ("Targets", ["UF-3", "UF-4"]),
                                            ("Links", ["UF-5", "UF-6"])))
    guidecfg.save_findings_file(root, data)
    upstreamplan.accept(data, "mini")
    guidecfg.save_findings_file(root, data)
    # move UF-2 to UC-2, merge UC-3 into UC-2, rename UC-1, split nothing
    data = guidecfg.load_findings_file(root)
    data = upstreamplan.set_plan(data, plan(("UC-1", ["UF-1"]), ("UC-2", ["UF-2", "UF-3", "UF-4", "UF-5", "UF-6"])))
    guidecfg.save_findings_file(root, data)
    again = guidecfg.load_findings_file(root)
    assert [(c["id"], c["title"], c["findings"], c["accepted"]) for c in again["clusters"]] == [
        ("UC-1", "Renamed UC-1", ["UF-1"], False),
        ("UC-2", "Renamed UC-2", ["UF-2", "UF-3", "UF-4", "UF-5", "UF-6"], False)]
    # split UC-2 again
    data = upstreamplan.set_plan(again, plan(("UC-1", ["UF-1"]), ("UC-2", ["UF-2", "UF-3"]),
                                             ("Split off", ["UF-4", "UF-5", "UF-6"])))
    guidecfg.save_findings_file(root, data)
    assert [c["id"] for c in guidecfg.load_findings_file(root)["clusters"]] == ["UC-1", "UC-2", "UC-3"]


def test_sixth_cluster_refused_and_nothing_written(tmp_path):
    root = tmp_path / "g"
    data = doc([f(n) for n in range(1, 7)])
    data = upstreamplan.set_plan(data, plan(*[(f"C{n}", [f"UF-{n}"]) for n in range(1, 5)],
                                            ("C5", ["UF-5", "UF-6"])))
    write_doc(root, data)
    before = (root / "findings" / "upstream.yaml").read_text()
    plan_file = tmp_path / "plan.yaml"
    plan_file.write_text(yaml.safe_dump(plan(*[(f"C{n}", [f"UF-{n}"]) for n in range(1, 7)])))
    proc = subprocess.run([sys.executable, str(TOOLKIT / "upstream.py"), "plan", "set", "--root", str(root),
                           str(plan_file)], capture_output=True, text=True)
    assert proc.returncode == 2
    assert "cap" in proc.stderr
    assert (root / "findings" / "upstream.yaml").read_text() == before


def test_exclude_and_include():
    data = doc([f(1), f(2), f(3)], clusters=[cl("UC-1", ["UF-1", "UF-2"], accepted=True), cl("UC-2", ["UF-3"])])
    assert upstreamplan.exclude(data, ["UF-3"]) == ["UC-2"]
    assert upstreamplan.exclude(data, ["UF-2"]) == []
    assert data["excluded"] == ["UF-3", "UF-2"]
    assert data["clusters"] == [dict(cl("UC-1", ["UF-1"]), accepted=False)]
    assert {x["id"]: x["status"] for x in data["findings"]}["UF-2"] == "reverified"
    assert upstreamplan.unassigned(data) == []
    assert guidecfg.check_plan(data) == []
    upstreamplan.include(data, ["UF-2"])
    assert data["excluded"] == ["UF-3"]
    assert [x["id"] for x in upstreamplan.unassigned(data)] == ["UF-2"]
    with pytest.raises(PlanError):
        upstreamplan.include(data, ["UF-1"])


def test_exclude_refuses_closed_and_unknown():
    data = doc([f(1, status="filed")], clusters=[cl("UC-1", ["UF-1"], status="filed", filed="https://x/1")])
    with pytest.raises(PlanError):
        upstreamplan.exclude(data, ["UF-1"])
    with pytest.raises(PlanError):
        upstreamplan.exclude(data, ["UF-9"])
    assert data.get("excluded") == []


def test_cli_exclude_and_include(tmp_path):
    root = tmp_path / "g"
    write_doc(root, doc([f(1), f(2)], clusters=[cl("UC-1", ["UF-1", "UF-2"])]))
    proc = subprocess.run([sys.executable, str(TOOLKIT / "upstream.py"), "plan", "exclude", "--root", str(root),
                           "UF-2"], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    data = guidecfg.load_findings_file(root)
    assert data["excluded"] == ["UF-2"] and data["clusters"][0]["findings"] == ["UF-1"]
    proc = subprocess.run([sys.executable, str(TOOLKIT / "upstream.py"), "plan", "include", "--root", str(root),
                           "UF-2"], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert "excluded" not in yaml.safe_load((root / "findings" / "upstream.yaml").read_text())


def test_accept_refuses_findings_in_no_cluster():
    """Checkpoint review: every finding is placed or excluded before acceptance (FR-003)."""
    data = doc([f(1), f(2)], clusters=[cl("UC-1", ["UF-1"])])
    with pytest.raises(PlanError) as err:
        upstreamplan.accept(data, "mini")
    assert "UF-2" in str(err.value)
    upstreamplan.exclude(data, ["UF-2"])
    assert upstreamplan.accept(data, "mini") == ["UC-1"]


def test_exclude_guards_approved_and_resets_a_drafted_cluster():
    data = doc([f(1, status="approved"), f(2, status="drafted")],
               clusters=[cl("UC-1", ["UF-1", "UF-2"], status="drafted", accepted=True)])
    with pytest.raises(PlanError) as err:
        upstreamplan.exclude(data, ["UF-2"])
    assert "approved" in str(err.value)
    data = doc([f(1, status="drafted"), f(2, status="drafted")],
               clusters=[cl("UC-1", ["UF-1", "UF-2"], status="drafted", accepted=True, run="r1")])
    upstreamplan.exclude(data, ["UF-2"])
    assert data["clusters"][0]["status"] == "planned" and "run" not in data["clusters"][0]
    assert {x["id"]: x["status"] for x in data["findings"]} == {"UF-1": "reverified", "UF-2": "drafted"}


@pytest.mark.parametrize("bad", [["UC-1"], {"id": "UC-1"}, 7])
def test_set_rejects_a_non_string_cluster_id(bad):
    """Review fix: a list or mapping as `id` is a validation error, not a TypeError."""
    data = {"findings": [{"id": "UF-1", "source": "mini", "status": "reverified"}], "clusters": []}
    new = {"sources": [{"source": "mini", "clusters": [
        {"id": bad, "title": "T", "rationale": "R.", "findings": ["UF-1"]}]}]}
    with pytest.raises(PlanError, match="cluster id"):
        upstreamplan.set_plan(data, new)


def test_set_keeps_closed_clusters_and_refuses_their_ids():
    """Review fix: closed clusters survive `plan set` unchanged, never receive findings
    (spec edge case), and do not count toward the cap of open clusters."""
    data = doc([f(1, status="filed"), f(2), f(3), f(4), f(5), f(6), f(7)],
               clusters=[cl("UC-1", ["UF-1"], status="filed", filed="https://x/issues/1"),
                         cl("UC-2", ["UF-2"])])
    closed_before = dict(data["clusters"][0])
    with pytest.raises(PlanError, match="not an open cluster"):
        upstreamplan.set_plan(data, plan(("UC-1", ["UF-1", "UF-2"])))
    with pytest.raises(PlanError, match="closed cluster UC-1"):
        upstreamplan.set_plan(data, plan(("New", ["UF-1"])))
    new = upstreamplan.set_plan(data, plan(*[(f"G{n}", [f"UF-{n}"]) for n in range(2, 7)]))
    assert upstreamplan.find_cluster(new, "UC-1") == closed_before
    assert len(upstreamplan.open_clusters(new, "mini")) == 5
    assert [c["id"] for c in new["clusters"]][0] == "UC-1"


def test_prune_keeps_acceptance_of_a_shrinking_cluster():
    """Spec clarification: a cluster that only shrinks keeps its acceptance."""
    data = doc([f(1, status="dropped"), f(2), f(3)],
               clusters=[cl("UC-1", ["UF-1", "UF-2"], accepted=True)])
    assert upstreamplan.prune(data) == []
    c1 = upstreamplan.find_cluster(data, "UC-1")
    assert c1["findings"] == ["UF-2"] and c1["accepted"] is True and c1["status"] == "planned"


def test_export_lists_findings_pending_approval():
    """Review fix: an approved finding without a cluster (pre-009 filing) is shown, not lost."""
    data = doc([f(1, status="approved"), f(2), f(3, status="approved")],
               clusters=[cl("UC-1", ["UF-3"], status="drafted", accepted=True)])
    out = upstreamplan.export(data)["sources"]
    assert [s["source"] for s in out] == ["mini"]
    assert [x["id"] for x in out[0]["pending_approval"]] == ["UF-1"]
    assert [x["id"] for x in out[0]["unassigned"]] == ["UF-2"]
    only_pending = upstreamplan.export(doc([f(1, status="approved")]))["sources"]
    assert [x["id"] for x in only_pending[0]["pending_approval"]] == ["UF-1"]


def test_exclude_reopens_a_drafted_cluster_like_set_plan():
    data = doc([f(1, status="drafted"), f(2, status="drafted"), f(3, status="drafted")],
               clusters=[cl("UC-1", ["UF-1", "UF-2", "UF-3"], status="drafted", accepted=True, run="r1")])
    upstreamplan.exclude(data, ["UF-3"])
    c1 = upstreamplan.find_cluster(data, "UC-1")
    assert c1["status"] == "planned" and c1["accepted"] is False and "run" not in c1
    status = {x["id"]: x["status"] for x in data["findings"]}
    assert status == {"UF-1": "reverified", "UF-2": "reverified", "UF-3": "drafted"}
