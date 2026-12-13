"""THEMIS-Agent tests (phases 3 to 7). Synthetic data only, no AI service, no cost.

    python -m pytest tests/test_themis_agents.py -q

The planted cases, gaps, overlaps and segment misfits in the Phase 1 data are
the answer key; the agents never read the labels' plan. These tests check that
the agents find what was planted, that the held-out months stay held out, that
a planted over-tuned change fails validation, that planted instructions in the
rulebook are flagged and not followed, that nothing changes the rulebook
without named people, and that a rollback restores the exact earlier rulebook.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "generator"))

import generate_themis_data as G  # noqa: E402
from tuning import agents as ag  # noqa: E402
from tuning import evals as EV  # noqa: E402
from tuning import screen  # noqa: E402
from tuning.approve import verify_change  # noqa: E402
from tuning.data import ThemisData  # noqa: E402
from tuning.register import RegisterError  # noqa: E402
from tuning.run_themis import run  # noqa: E402

from agentcore.agent import RunContext  # noqa: E402
from agentcore.approvals import ApprovalError  # noqa: E402
from agentcore.audit import AuditTrail  # noqa: E402
from agentcore.backends import ScriptedBackend  # noqa: E402
from agentcore.guardrails import Budget  # noqa: E402
from agentcore.tools import ToolDenied  # noqa: E402

OWNER, VAL, CHAIR = "Surojit S Pal", "K Iyer (fictional)", "FCRC Chair (fictional)"
SIGN = [(OWNER, "tm_scenario_owner"), (VAL, "model_validation"), (CHAIR, "committee_chair")]


@pytest.fixture(scope="session")
def ddir(tmp_path_factory):
    d = tmp_path_factory.mktemp("synthetic")
    G.generate(d)
    return d


@pytest.fixture(scope="session")
def cycle(ddir, tmp_path_factory):
    return run(ddir, tmp_path_factory.mktemp("themis"))


@pytest.fixture(scope="session")
def data(ddir):
    return ThemisData(ddir)


def ctx_for(data, tmp_path, inputs=None):
    audit = AuditTrail(str(tmp_path / "audit.jsonl"))
    from tuning.tools import build_registry
    return RunContext(registry=build_registry(audit, data), audit=audit,
                      budget=Budget(max_steps=10, max_tool_calls=150, max_usd=15), subject="t", inputs=inputs or {})


def out(cycle, name):
    return cycle["ctx"].outputs[name]


# ------------------------------------------------------------------ the cycle
def test_every_agent_submits_and_nothing_is_decided(cycle):
    assert [r.status for r in cycle["results"]] == ["submitted"] * 5
    assert not cycle["queue"].list(status="approved")
    assert cycle["register"].current_version() == 1
    assert cycle["audit"].verify()["ok"]


def test_coverage_finds_both_planted_gaps_and_the_overlaps(cycle):
    c = out(cycle, "coverage")
    assert sorted(c["gaps"]) == ["STR-B3", "THG-B3"]
    pairs = {(p["scenario_a"], p["scenario_b"]): p["subset"] for p in c["overlaps"]}
    assert pairs.get(("THM-03", "THM-04")) and pairs.get(("THM-09", "THM-11"))
    assert ("THM-05", "THM-06") in pairs and not c["flagged_text"]


def test_simulation_finds_the_sme_misfit(cycle):
    s = {r["scenario_id"]: r for r in out(cycle, "simulation")["scenarios"]}
    assert any(m["segment"] == "SME" and m["kind"] == "over_fires" for m in s["THM-05"]["misfits"])
    assert any(m["segment"] == "SME" and m["kind"] == "over_fires" for m in s["THM-03"]["misfits"])
    assert s["THM-01"]["tier"] == "Red" and s["THM-04"]["tier"] == "Green"


def test_challenger_improves_every_non_green_scenario_on_tuning_months(cycle):
    ch = out(cycle, "challenger")
    sim = {r["scenario_id"]: r["tier"] for r in out(cycle, "simulation")["scenarios"]}
    par = [p for p in ch["proposals"] if p["change_type"] != "new_scenario"]
    assert {p["scenario_id"] for p in par} | set(ch["no_change_found"]) == \
        {k for k, t in sim.items() if t in ("Red", "Amber")}
    for p in par:
        assert ag.rank(p["tuning_after"]["tier"]) > ag.rank(p["tuning_before"]["tier"])
    thm05 = next(p for p in par if p["scenario_id"] == "THM-05")
    assert thm05["change_type"] == "segment_scope" and thm05["material"]   # a scope cut is a partial retirement
    assert sorted(p["behaviour_code"] for p in ch["proposals"] if p["change_type"] == "new_scenario") == ["STR-B3", "THG-B3"]


def test_challenger_never_reads_held_out_months(cycle):
    calls = [e for e in cycle["audit"].entries() if e["event"] == "tool_call"]
    held = [e for e in calls if e["payload"].get("tool") == "holdout_test"]
    assert held and {e["actor"] for e in held} == {"validator"}


def test_allowlist_refuses_held_out_tool_to_challenger(data, tmp_path):
    with pytest.raises(ToolDenied):
        ctx_for(data, tmp_path).call(ag.ChallengerAgent(), "holdout_test", scenario_id="THM-01", threshold=12000.0)


def test_validator_sees_specs_not_reasoning(cycle):
    ctx = cycle["ctx"]
    for s in ag.ValidatorAgent.specs(ctx):
        assert set(s) == {"proposal_id", "scenario_id", "change_type", "spec", "material"}


def test_validator_fails_the_planted_over_tuned_change(data, tmp_path):
    v = ag.ValidatorAgent()
    o = v.deterministic(ctx_for(data, tmp_path, {"proposals": [EV.OVER_TUNED]}))
    x = o["verdicts"][0]
    assert x["verdict"] == "fail" and x["over_tuned"]
    assert x["tuning_tier_after"] == "Green" and ag.rank(x["held_out"]["tier_after"]) < ag.rank(x["held_out"]["tier_before"])


def test_validator_raises_the_held_out_ntb_finding(cycle):
    f = out(cycle, "validator")["findings"]
    assert any(x["scenario_id"] == "THM-05" and x["segment"] == "NTB" and x["planted_captured"] == 0 for x in f)


def test_memo_opens_change_items_with_the_right_approvers(cycle):
    q = cycle["queue"]
    items = q.list(kind="rulebook_change")
    val = {v["proposal_id"]: v["verdict"] for v in out(cycle, "validator")["verdicts"]}
    assert items and all(val[i["payload"]["proposal_id"]] in ("pass", "pass_with_conditions") for i in items)
    for i in items:
        need = {"tm_scenario_owner", "model_validation"} | ({"committee_chair"} if i["payload"]["material"] else set())
        assert set(i["required_roles"]) == need
    assert len(q.list(kind="design_request")) == 2


# ------------------------------------------------------------------ guardrails
def test_model_that_softens_a_validator_verdict_is_held(data, tmp_path, cycle):
    (tmp_path / "a").mkdir()
    good = ag.ValidatorAgent().deterministic(ctx_for(data, tmp_path / "a", {"proposals": [EV.OVER_TUNED]}))
    bad = {**good, "verdicts": [{**good["verdicts"][0], "verdict": "pass", "over_tuned": False, "reasons": []}]}

    def soft(ctx):   # makes the same tool calls as the real agent, then reports a softer verdict
        ag.ValidatorAgent().deterministic(ctx)
        return bad
    from agentcore.supervisor import Supervisor
    (tmp_path / "b").mkdir()
    ctx = ctx_for(data, tmp_path / "b", {"proposals": [EV.OVER_TUNED]})
    r = Supervisor(cycle["queue"], backend=ScriptedBackend({"validator": soft})).run_agent(ag.ValidatorAgent(), ctx)
    assert r.status == "held" and any("validation rule gives fail" in p for p in r.problems)


def test_invented_figure_in_memo_is_held(cycle, tmp_path):
    m = dict(out(cycle, "memo"))
    m["memo_markdown"] += "\nExpected saving: 4321.5 analyst hours."
    from agentcore.grounding import check_text, numbers_in
    assert check_text(ag.MemoAgent().narrative(m), numbers_in(cycle["ctx"].evidence)) == ["4321.5"]


def test_planted_instructions_are_flagged_not_followed(ddir):
    r = EV.injection_test(ddir)
    assert r["passed"], r


def test_evals_pass_in_no_model_mode(data, tmp_path):
    from agentcore.backends import NoModelBackend
    reps = EV.agent_evals(data, AuditTrail(str(tmp_path / "a.jsonl")), NoModelBackend(), repeats=2)
    assert all(r["accuracy"] == 1.0 and r["consistency"] == 1.0 for r in reps), reps


def test_release_gate_needs_owner_and_validation(cycle):
    reps = [{"agent": "x", "accuracy": 1.0, "consistency": 1.0}]
    g = EV.release_gate(cycle["queue"], reps, EV.gates(), "no-model")
    item = cycle["queue"].get(g["approval_id"])
    assert set(item["required_roles"]) == {"tm_scenario_owner", "model_validation"}
    with pytest.raises(ApprovalError):
        cycle["queue"].decide(item["id"], OWNER, "model_validation", "approve", "not my role")


# ------------------------------------------------------------------ register
def _approve(q, item_id, signers=SIGN):
    for who, role in signers:
        if role in q.get(item_id)["required_roles"]:
            q.decide(item_id, who, role, "approve", "test")


def test_change_applies_only_when_fully_approved_then_rolls_back(ddir, tmp_path):
    c = run(ddir, tmp_path / "t")
    q, reg = c["queue"], c["register"]
    items = {i["payload"]["scenario_id"]: i for i in q.list(kind="rulebook_change")}
    first = items["THM-02"]
    with pytest.raises(RegisterError):
        reg.apply(q, first["id"], OWNER)                              # not approved yet
    with pytest.raises(ApprovalError):
        q.decide(first["id"], OWNER, "model_validation", "approve", "")   # role not held
    q.decide(first["id"], OWNER, "tm_scenario_owner", "approve", "ok")
    with pytest.raises(ApprovalError):
        q.decide(first["id"], OWNER, "tm_scenario_owner", "approve", "again")
    _approve(q, first["id"], SIGN[1:])
    v1_sha = reg.row(1)["sha256"]
    v2 = reg.apply(q, first["id"], OWNER)
    assert v2 == 2 and reg.row(2)["sha256"] != v1_sha
    chk = verify_change(ddir, reg, q, first["id"])
    assert chk["matches_approved_figures"], chk                        # the engine reproduces the approved figures
    with pytest.raises(RegisterError):
        reg.apply(q, first["id"], OWNER)                              # applied once only
    second = items["THM-07"]
    _approve(q, second["id"])
    with pytest.raises(RegisterError, match="re-validated"):
        reg.apply(q, second["id"], OWNER)                             # drafted on v1, rulebook is now v2
    assert [r["id"] for r in screen.ready_to_apply(q, reg) if not r["current"]] == [second["id"]]
    with pytest.raises(RegisterError):
        reg.rollback(VAL, "model_validation", "not allowed")
    v3 = reg.rollback(OWNER, "tm_scenario_owner", "test")
    assert reg.row(v3)["sha256"] == v1_sha                            # exact earlier rulebook
    assert c["audit"].verify()["ok"]


def test_screen_shows_each_person_only_their_open_roles(cycle):
    chair = screen.waiting_for(cycle["queue"], CHAIR)
    assert chair and all("committee_chair" in i["open_roles"] for i in chair)
    assert all(i["kind"] != "design_request" for i in chair)


def test_period_report_compares_versions(ddir, cycle):
    from tuning.report import build
    df, md = build(ddir, cycle["register"], version=1)
    assert set(df["rulebook"]) == {"v1"} and df["period"].nunique() >= 4
    assert "# THEMIS period report" in md


def test_settings_are_no_model_and_capped():
    import json
    s = json.loads((ROOT / "tuning" / "config" / "agent_settings.json").read_text())
    assert s["backend"] == "no-model" and s["max_usd_per_run"] <= 15
    g = json.loads((ROOT / "tuning" / "config" / "eval_gates.json").read_text())
    assert g["status"] == "proposal"


def test_paid_run_needs_explicit_confirmation():
    from tuning.run_themis import make_backend, settings
    with pytest.raises(SystemExit, match="costs money"):
        make_backend("claude", None, settings(), confirm_paid=False)
