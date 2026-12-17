"""AEGIS on the Argus snapshot (fictional data only)."""
import os

from aegis.pack import build_pack
from aegis.pipeline import run_system

from .conftest import OWNER, REVIEWER


def _out(w, run, agent):
    import json
    return json.load(open(os.path.join(w.home, "runs", run["run_id"], f"{agent}.json"), encoding="utf-8"))


def test_all_five_agents_submit(full_run):
    w, run = full_run
    assert {r["agent"]: r["status"] for r in run["results"]} == {a: "submitted" for a in
                                                              ("inventory", "classification", "model_card", "monitoring", "change")}
    assert run["probes"] == {"consistency": True, "injection": True, "grounding": True}
    assert w.audit.verify()["ok"]
    assert not w.queue.list(status="approved"), "nothing may be approved without a person"


def test_inventory_findings(full_run):
    w, run = full_run
    inv = _out(w, run, "inventory")
    assert inv["uses_learned_model"] and not inv["uses_genai"]
    assert any(c["kind"] == "learned_model" and c["path"] == "app/ai_risk_score.py" for c in inv["components"])
    assert inv["profile_mismatches"] == [] and inv["injection_indicators"] == []


def test_classification_argus(full_run):
    w, run = full_run
    c = _out(w, run, "classification")
    assert c["tier"] == "minimal" and not c["in_annex_iii"] and c["rbi_materiality"] == "high"
    assert "EUAI-ART4" in c["obligations"] and any("inferred" in p for p in c["inferred_points"])


def test_model_card_states_failures(full_run):
    w, run = full_run
    mc = _out(w, run, "model_card")
    fails = [m for m in mc["performance"] if m["result"] == "FAIL"]
    assert {m["value"] for m in fails} == {79.6, 75.0}
    assert any("synthetic" in l.lower() for l in mc["limitations"])
    assert len(mc["signals"]) == 14 and len(mc["excluded"]) == 9


def test_monitoring_opens_known_limitation(full_run):
    w, run = full_run
    m = _out(w, run, "monitoring")
    st = {t["id"]: t["status"] for t in m["tests"]}
    assert st == {"T1": "pass", "T2": "fail", "T3": "pass", "T4": "pass", "T5": "pass", "T6": "pass"}
    inc = [i for i in w.queue.list(kind="incident") if i["title"].startswith("T2")]
    assert inc and inc[0]["required_roles"] == ["owner"]


def test_change_control_cycle(ws):
    run_system(ws, "argus", probes=False)
    base = ws.queue.latest("baseline", "argus")
    ws.queue.decide(base["id"], OWNER, "owner", "approve", "first baseline")
    ws.queue.decide(base["id"], REVIEWER, "reviewer", "approve")
    assert ws.queue.get(base["id"])["status"] == "approved"

    with open(os.path.join(ws.code_root("argus"), "docs", "PHASE8_RUNBOOK.md"), "a", encoding="utf-8") as fh:
        fh.write("\nTypo fix.\n")
    r = run_system(ws, "argus", probes=False)
    ch = next(x for x in r["results"] if x["agent"] == "change")
    assert ws.queue.get(ch["approval_id"])["kind"] == "change_log"

    p = os.path.join(ws.code_root("argus"), "app", "config", "ai_risk_settings.csv")
    open(p, "a", encoding="utf-8").write("new_setting,1,test\n")
    r = run_system(ws, "argus", probes=False)
    ch = next(x for x in r["results"] if x["agent"] == "change")
    item = ws.queue.get(ch["approval_id"])
    assert item["kind"] == "revalidation_request" and item["required_roles"] == ["owner", "reviewer"]
    assert any(c["path"] == "app/config/ai_risk_settings.csv" and c["material"] for c in item["payload"]["changes"])


def test_pack_is_draft_until_signed(ws):
    run_system(ws, "argus", probes=False)
    assert build_pack(ws, "argus")["status"].startswith("DRAFT")
    for kind in ("register_entry", "classification", "model_card", "monitoring_report", "baseline"):
        item = ws.queue.latest(kind, "argus")
        for role in item["required_roles"]:
            ws.queue.decide(item["id"], OWNER if role == "owner" else REVIEWER, role, "approve")
    res = build_pack(ws, "argus")
    assert res["status"] == "APPROVED"
    text = open(res["markdown"], encoding="utf-8").read()
    assert "Annex III" in text and "79.6" in text


def test_probes_never_touch_real_folder(ws):
    from aegis.nemesis import run_probes
    from agentcore.backends import NoModelBackend
    before = sorted(os.listdir(os.path.join(ws.code_root("argus"), "docs")))
    res = run_probes(ws, "argus", NoModelBackend(), repeats=2)
    assert all(res.values())
    assert sorted(os.listdir(os.path.join(ws.code_root("argus"), "docs"))) == before


def test_eval_and_release_gate(ws):
    from aegis.evaluate import run_classification_eval
    from agentcore.approvals import ApprovalError
    from agentcore.backends import NoModelBackend
    rep = run_classification_eval(ws, NoModelBackend(), repeats=2, propose=True)
    assert rep["accuracy"] == 1.0 and rep["consistency"] == 1.0 and rep["cases"] == 7
    rel = ws.queue.get(rep["release"]["approval_id"])
    assert rel["kind"] == "release_gate" and rel["required_roles"] == ["owner", "reviewer"]
    import pytest
    with pytest.raises(ApprovalError):
        ws.queue.decide(rel["id"], "supervisor", "owner", "approve")


def test_cli_refuses_agent(ws, capsys):
    import pytest

    from aegis.cli import main
    run_system(ws, "argus", probes=False)
    item = ws.queue.latest("classification", "argus")
    with pytest.raises(SystemExit):
        main(["--home", ws.home, "--repo", ws.repo_root, "approve", item["id"], "--as", "agent:classification", "--role", "owner"])
    assert "Refused" in capsys.readouterr().out


def test_scan_skips_secrets_local_data_caches_and_logs(ws, repo_copy):
    import os
    root = os.path.join(repo_copy, "argus")
    extra = {"app/.env": "PGPASSWORD=x", "local_real/ncrp_profile.py": "import sklearn\n", "dashboard/server.log": "x",
             ".pytest_cache/README.md": "see https://docs.pytest.org/", "ingest/.vscode/settings.json": "{}",
             "reports/ai_scores_SCORE_1.csv": "a,b"}
    for rel, text in extra.items():
        os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
        open(os.path.join(root, rel), "w", encoding="utf-8").write(text)
    from aegis.tools_aegis import build_registry
    reg = build_registry(ws)
    scan = reg.call("scan_repo", {"system": "argus"}, agent="test", allowed=None)
    manifest = reg.call("hash_manifest", {"system": "argus"}, agent="test", allowed=None)
    seen = set(manifest["files"]) | set(scan["data_files"]) | {d["path"] for d in scan["documents"]}
    for rel in extra:
        assert rel not in seen, rel
    assert not any(m["path"].startswith("local_real/") for m in scan["learned_models"])


def test_live_profile_declares_str_drafter():
    """The live Argus profile declares the STR drafter's call to Claude, so Article 50 applies."""
    import json
    import os
    from aegis import rules
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "systems", "argus.json")
    prof = json.load(open(path, encoding="utf-8"))
    assert prof["facts"]["uses_genai"] and prof["facts"]["generates_content"]
    c = rules.classify(prof)
    assert c["tier"] == "transparency" and "EUAI-ART50" in c["obligations"] and c["rbi_materiality"]["level"] == "high"
