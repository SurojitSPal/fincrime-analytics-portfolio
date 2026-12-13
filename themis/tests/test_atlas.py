"""ATLAS (Phase 0) tests. Synthetic data only, no AI service, no cost.

    python -m pytest tests/test_atlas.py -q

The planted breaks (atlas/config/defect_plan.csv) are the answer key; the
agents never read it. These tests check that the checks find every break,
that the impact measure shows what each break hides, that nothing an agent
makes is final without named people, and that a model that softens a grade,
invents a figure or overstates certainty is held, not submitted.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "generator"))

import generate_themis_data as G  # noqa: E402
from atlas import agents as ag  # noqa: E402
from atlas import build_feed as BF  # noqa: E402
from atlas import language  # noqa: E402
from atlas import profiling as pf  # noqa: E402
from atlas.run_atlas import run  # noqa: E402
from atlas.tools import AtlasData, build_registry  # noqa: E402

from agentcore.agent import RunContext  # noqa: E402
from agentcore.approvals import ApprovalError, ApprovalQueue, Roster  # noqa: E402
from agentcore.audit import AuditTrail  # noqa: E402
from agentcore.backends import ScriptedBackend  # noqa: E402
from agentcore.guardrails import Budget  # noqa: E402
from agentcore.supervisor import Supervisor  # noqa: E402
from agentcore.tools import ToolDenied  # noqa: E402

DEFECT_CHECK = {"D1": "CDE-02", "D2": "CDE-07", "D3": "CDE-05", "D4": "CDE-06",
                "D5": "CDE-01", "D6": "CDE-09", "D7": "CDE-04"}
ROSTER = str(ROOT / "atlas" / "config" / "roster.json")


@pytest.fixture(scope="session")
def dirs(tmp_path_factory):
    p1 = tmp_path_factory.mktemp("synthetic")
    G.generate(p1)
    at = tmp_path_factory.mktemp("atlas")
    BF.build(p1, at)
    return p1, at


@pytest.fixture(scope="session")
def atlas_run(dirs, tmp_path_factory):
    out = tmp_path_factory.mktemp("report")
    r = run(dirs[0], dirs[1], out)
    return r, out


def fresh(dirs, tmp_path, backend=None):
    audit = AuditTrail(str(tmp_path / "audit.jsonl"))
    queue = ApprovalQueue(str(tmp_path / "q.sqlite"), audit, Roster.from_file(ROSTER))
    data = AtlasData(*dirs)
    ctx = RunContext(registry=build_registry(audit, data), audit=audit, budget=Budget(max_steps=10, max_tool_calls=40),
                     subject="themis-atlas")
    return Supervisor(queue, backend=backend), ctx, queue, audit, data


# ------------------------------------------------------------- the feed
def test_feed_build_is_repeatable(dirs, tmp_path):
    m1 = json.loads((dirs[1] / "manifest.json").read_text())
    m2 = BF.build(dirs[0], tmp_path)
    assert m1["sha256"] == m2["sha256"]


def test_every_planted_break_is_found(atlas_run, dirs):
    r, out = atlas_run
    res = pd.read_csv(out / "dq_results.csv").set_index("cde_id")
    finds = pd.read_csv(out / "findings.csv").set_index("cde_id")
    truth = pd.read_csv(dirs[1] / "defect_truth.csv")
    for d, cde in DEFECT_CHECK.items():
        assert res.loc[cde, "status"] == "FAIL", f"{d} not caught by {cde}"
        assert cde in finds.index


def test_finding_keys_cover_the_planted_rows(atlas_run, dirs):
    _, out = atlas_run
    finds = pd.read_csv(out / "findings.csv").set_index("cde_id")
    truth = pd.read_csv(dirs[1] / "defect_truth.csv")
    for d, cde in [("D4", "CDE-06"), ("D6", "CDE-09")]:
        keys = set(str(finds.loc[cde, "keys"]).split(";"))
        planted = set(truth.loc[truth["defect_id"] == d, "row_key"])
        assert planted <= keys, d


def test_clean_feed_passes_every_check(dirs):
    data = AtlasData(*dirs)
    ft = data.src_txn.copy()
    ft["ingest_ts"] = ft["ts"].dt.normalize() + pd.Timedelta(hours=23, minutes=30)
    res, finds = pf.run_checks(data.src_acc, data.src_txn, data.src_acc.copy(), ft)
    assert (res["status"] == "PASS").all(), res[res["status"] != "PASS"]
    assert finds == []


def test_agents_never_read_the_answer_key():
    for f in ["agents.py", "tools.py", "profiling.py", "impact.py", "lineage.py", "run_atlas.py"]:
        assert "defect_truth" not in (ROOT / "atlas" / f).read_text(), f


# ------------------------------------------------------------- impact
def test_dropped_same_day_accounts_hide_planted_cases(atlas_run):
    r, _ = atlas_run
    imp = {i["cde_id"]: i for i in r["ctx"].outputs["impact"]["items"]}
    assert imp["CDE-02"]["severity"] == "Critical"
    assert imp["CDE-02"]["total_hidden_planted"] >= 5
    assert any(s["scenario_id"] == "THM-12" and s["hidden_planted"] > 0 for s in imp["CDE-02"]["scenarios"])


def test_every_break_but_duplicates_hides_a_planted_case(atlas_run):
    r, _ = atlas_run
    imp = {i["cde_id"]: i for i in r["ctx"].outputs["impact"]["items"]}
    for cde in ["CDE-02", "CDE-04", "CDE-05", "CDE-06", "CDE-07", "CDE-09"]:
        assert imp[cde]["total_hidden_planted"] >= 1, cde
    assert imp["CDE-01"]["total_hidden_planted"] == 0


def test_grading_rule():
    assert ag.grade(5, 1, 5, 0) == "Critical"
    assert ag.grade(1, 3, 3, 0) == "Critical"
    assert ag.grade(1, 2, 3, 0) == "High"
    assert ag.grade(0, 0, 0, 1) == "Medium"
    assert ag.grade(0, 0, 0, 0) == "Low"


# ------------------------------------------------------------- humans decide
def test_all_four_agents_submit_and_nothing_is_final(atlas_run):
    r, _ = atlas_run
    assert [x.status for x in r["results"]] == ["submitted"] * 4
    items = r["queue"].list()
    assert len(items) == 4 and all(i["status"] == "pending" for i in items)


def test_steward_drafts_a_ticket_per_finding_with_lookbacks(atlas_run):
    r, _ = atlas_run
    st, pr = r["ctx"].outputs["steward"], r["ctx"].outputs["profiler"]
    assert {t["finding_id"] for t in st["tickets"]} == {f["finding_id"] for f in pr["findings"]}
    assert all(t["lookback"] for t in st["tickets"] if t["severity"] in ("Critical", "High"))
    assert len(st["dictionary"]) == 11 and all(t["status"] == "draft" for t in st["tickets"])


def test_maker_checker(dirs, tmp_path):
    sup, ctx, q, audit, _ = fresh(dirs, tmp_path)
    res = sup.run_plan([cls() for cls in ag.PLAN], ctx)
    imp = next(x for x in res if x.agent == "impact").approval_id
    with pytest.raises(ApprovalError):
        q.decide(imp, "agent:impact", "tm_scenario_owner", "approve")
    with pytest.raises(ApprovalError):        # holds no such role
        q.decide(imp, "Surojit S Pal", "model_validation", "approve")
    assert q.decide(imp, "Surojit S Pal", "tm_scenario_owner", "approve")["status"] == "pending"
    assert q.decide(imp, "K Iyer (fictional)", "model_validation", "approve")["status"] == "approved"
    tic = next(x for x in res if x.agent == "steward").approval_id
    q.tamper_for_test(tic, {"tickets": [], "dictionary": [], "narrative": "edited"})
    with pytest.raises(ApprovalError):
        q.decide(tic, "R Mehta (fictional)", "tm_data_owner", "approve")
    assert audit.verify()["ok"]


def test_audit_chain_detects_an_edit(atlas_run):
    _, out = atlas_run
    lines = (out / "audit.jsonl").read_text().splitlines()
    assert AuditTrail(str(out / "audit.jsonl")).verify()["ok"]
    bad = out / "audit_edited.jsonl"
    lines[3] = lines[3].replace("profiler", "profilerX", 1)
    bad.write_text("\n".join(lines) + "\n")
    assert not AuditTrail(str(bad)).verify()["ok"]


# ------------------------------------------------------------- a model cannot bend the rules
def _impact_softened(ctx):
    out = ag.ImpactAgent().deterministic(ctx)
    for i in out["items"]:
        if i["severity"] == "Critical":
            i["severity"] = "Medium"
    return out


def test_softened_severity_is_held(dirs, tmp_path):
    sup, ctx, q, _, _ = fresh(dirs, tmp_path, ScriptedBackend({"impact": _impact_softened}))
    res = {x.agent: x for x in sup.run_plan([cls() for cls in ag.PLAN], ctx)}
    assert res["impact"].status == "held" and res["impact"].incident_id
    assert any("grading rule" in p for p in res["impact"].problems)


def test_invented_figure_is_held(dirs, tmp_path):
    def invent(ctx):
        out = ag.ProfilerAgent().deterministic(ctx)
        out["narrative"] += " About 4321 transactions were affected."
        return out
    sup, ctx, *_ = fresh(dirs, tmp_path, ScriptedBackend({"profiler": invent}))
    r = sup.run_agent(ag.ProfilerAgent(), ctx)
    assert r.status == "held" and any("4321" in p for p in r.problems)


def test_overstated_certainty_is_held(dirs, tmp_path):
    def overstate(ctx):
        out = ag.ProfilerAgent().deterministic(ctx)
        out["narrative"] += " These are confirmed misses and the findings are approved."
        return out
    sup, ctx, *_ = fresh(dirs, tmp_path, ScriptedBackend({"profiler": overstate}))
    r = sup.run_agent(ag.ProfilerAgent(), ctx)
    assert r.status == "held" and any(p.startswith("language") for p in r.problems)


def test_language_guard():
    assert language.check("This raises miss probability.") == []
    assert language.check("Two cases were missed.")
    assert language.check("This is definitely fine.")


def test_tool_allowlist(dirs, tmp_path):
    _, ctx, *_ = fresh(dirs, tmp_path)
    with pytest.raises(ToolDenied):
        ctx.call(ag.ImpactAgent(), "profile_feed")
