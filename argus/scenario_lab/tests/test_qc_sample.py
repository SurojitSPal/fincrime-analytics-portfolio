"""Tests for the four-eyes QC sample (qc_sample.py). Fictional data only.

Run from the scenario_lab folder:  python -m pytest tests -q
"""
import json
import sys
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))

import dispositions as D  # noqa: E402
import generator as G  # noqa: E402
import lab as L  # noqa: E402
import qc_sample as Q  # noqa: E402
import rules as R  # noqa: E402

SMALL = dict(n_genuine=500, mules_per_typology=10, lookalikes_per_typology=10, difficulty="Realistic", seed=5)
ALL_MET = {c["key"]: "met" for c in Q.CRITERIA}


@pytest.fixture(scope="module")
def lab():
    return L.Lab(G.generate(**SMALL), R.load_config())


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("SCENARIO_LAB_DISPOSITIONS", str(tmp_path / "disp" / "dispositions.jsonl"))
    monkeypatch.setenv("SCENARIO_LAB_QC", str(tmp_path / "qc" / "qc_log.jsonl"))
    monkeypatch.setenv("SCENARIO_LAB_STR_DRAFTS", str(tmp_path / "str"))
    monkeypatch.setenv("SCENARIO_LAB_OUTBOX", str(tmp_path / "outbox"))


def _close(lab, sids=("S1", "S2")):
    """Close alerts: half by a simulated investigator, half by two named investigators."""
    n = 0
    for sid in sids:
        q = D.alert_queue(lab, sid, L.copy_setting(lab.cfg[sid]))
        for i, (_, a) in enumerate(q.iterrows()):
            mule = lab.role.get(a["account_id"]) == "mule"
            who = ["Asha Rao", "Vikram Iyer"][i % 2]
            dec, rc = ("true_positive", "TP_MULE_PATTERN") if mule else ("false_positive", "FP_KNOWN_PROFILE")
            if i % 5 == 0:                                   # one in five decided wrongly, on purpose
                dec, rc = ("false_positive", "FP_FAMILY") if mule else ("true_positive", "TP_NO_RATIONALE")
            D.record(alert=a.to_dict(), decision=dec, reason_code=rc, note="Senders unrelated, money left by ATM overnight",
                     actor=who)
            n += 1
    return n


def test_score_and_pass_rule():
    assert Q.score(ALL_MET)[:2] == (100.0, "Pass")
    pct, out, why = Q.score(dict(ALL_MET, disposition="not_met"))
    assert out == "Fail" and any("critical" in w for w in why) and pct == 70.0
    pct, out, _ = Q.score(dict(ALL_MET, rationale="partly", evidence="partly", timeliness="partly"))
    assert pct == 72.5 and out == "Fail"                   # no critical miss, but below the 80% mark
    assert Q.score(dict(ALL_MET, rationale="partly", timeliness="partly"))[1] == "Pass"   # 82.5%
    with pytest.raises(Q.QCError):
        Q.score({"rationale": "met"})


def test_sample_is_stratified_and_repeatable(lab, tmp_path, monkeypatch):
    closed = _close(lab)
    s = Q.draw_sample(drawn_by="QC Lead", rate=0.10, min_per_reviewer=3, seed=4)
    inv = {i["investigator"] for i in s["items"]}
    assert inv == {"Asha Rao", "Vikram Iyer"}              # every investigator is checked
    pl = Q.plan(Q.closed_population()).set_index("investigator")
    assert len(s["items"]) == int(pl["to_sample"].sum()) <= closed
    assert len({i["alert_id"] for i in s["items"]}) == len(s["items"])
    # same seed on the same decisions in a fresh QC file gives the same sample
    monkeypatch.setenv("SCENARIO_LAB_QC", str(tmp_path / "qc2" / "qc_log.jsonl"))
    s2 = Q.draw_sample(drawn_by="QC Lead", rate=0.10, min_per_reviewer=3, seed=4)
    assert [i["alert_id"] for i in s2["items"]] == [i["alert_id"] for i in s["items"]]
    assert s2["sample_id"] == s["sample_id"]


def test_already_sampled_decisions_are_not_drawn_again(lab):
    _close(lab, sids=("S1",))
    s1 = Q.draw_sample(drawn_by="QC Lead", rate=0.5, min_per_reviewer=1, seed=1)
    s2 = Q.draw_sample(drawn_by="QC Lead", rate=1.0, min_per_reviewer=1, seed=1)
    assert not ({i["alert_id"] for i in s1["items"]} & {i["alert_id"] for i in s2["items"]})
    with pytest.raises(Q.QCError):                           # nothing left
        Q.draw_sample(drawn_by="QC Lead", rate=1.0, seed=1)


def test_draw_refuses_empty_population_and_agents(lab):
    with pytest.raises(Q.QCError):
        Q.draw_sample(drawn_by="QC Lead")
    _close(lab, sids=("S1",))
    with pytest.raises(Q.QCError):
        Q.draw_sample(drawn_by="agent:qc")
    with pytest.raises(Q.QCError):
        Q.draw_sample(drawn_by="")


def test_four_eyes_and_review_rules(lab):
    _close(lab, sids=("S1",))
    s = Q.draw_sample(drawn_by="QC Lead", rate=0.2, min_per_reviewer=2, seed=2)
    it = s["items"][0]
    with pytest.raises(Q.QCError):                           # same person as the investigator, any case
        Q.record_review(sample_id=s["sample_id"], alert_id=it["alert_id"], scores=ALL_MET,
                        qc_reviewer=it["investigator"].upper())
    with pytest.raises(Q.QCError):
        Q.record_review(sample_id=s["sample_id"], alert_id=it["alert_id"], scores=ALL_MET, qc_reviewer="agent:bot")
    with pytest.raises(Q.QCError):                           # a shortfall needs a comment
        Q.record_review(sample_id=s["sample_id"], alert_id=it["alert_id"], scores=dict(ALL_MET, rationale="partly"),
                        qc_reviewer="Meera QC")
    with pytest.raises(Q.QCError):
        Q.record_review(sample_id=s["sample_id"], alert_id="AL-notinsample", scores=ALL_MET, qc_reviewer="Meera QC")
    with pytest.raises(Q.QCError):                           # simulated name only for simulated reviews
        Q.record_review(sample_id=s["sample_id"], alert_id=it["alert_id"], scores=ALL_MET, qc_reviewer=Q.SIM_QC)
    r = Q.record_review(sample_id=s["sample_id"], alert_id=it["alert_id"], scores=dict(ALL_MET, disposition="not_met"),
                        qc_reviewer="Meera QC", comments="Account shows salary credits only; not a mule")
    assert r["outcome"] == "Fail" and r["rework"]
    assert Q.rework_list()["alert_id"].tolist() == [it["alert_id"]]
    # a re-review replaces the earlier one in the figures, both stay in the file
    Q.record_review(sample_id=s["sample_id"], alert_id=it["alert_id"], scores=ALL_MET, qc_reviewer="Meera QC")
    assert len(Q.reviews(sample_id=s["sample_id"])) == 1 and Q.rework_list().empty
    assert Q.verify()["ok"] and Q.verify()["lines"] == 3
    sh = Q.sheet(s["sample_id"])
    assert (sh["qc_status"] == "done").sum() == 1 and len(sh) == len(s["items"])


def test_decision_changed_after_sample_is_flagged(lab):
    _close(lab, sids=("S1",))
    s = Q.draw_sample(drawn_by="QC Lead", rate=0.2, min_per_reviewer=1, seed=3)
    it = s["items"][0]
    q = D.alert_queue(lab, "S1", L.copy_setting(lab.cfg["S1"])).set_index("alert_id")
    a = {**q.loc[it["alert_id"]].to_dict(), "alert_id": it["alert_id"]}
    D.record(alert=a, decision="false_positive", reason_code="FP_DATA", note="Second look: duplicate feed rows", actor=it["investigator"])
    assert bool(Q.sheet(s["sample_id"]).set_index("alert_id").loc[it["alert_id"], "decision_changed"])
    r = Q.record_review(sample_id=s["sample_id"], alert_id=it["alert_id"], scores=ALL_MET, qc_reviewer="Meera QC")
    assert r["decision_changed_since_sample"]


def test_results_by_investigator_and_scenario(lab):
    _close(lab)
    s = Q.draw_sample(drawn_by="QC Lead", rate=0.25, min_per_reviewer=3, seed=5)
    n = Q.simulate(lab, s["sample_id"], seed=5)
    assert n == len(s["items"])
    by_inv = Q.results("investigator").set_index("investigator")
    assert by_inv.loc["All", "sampled"] == len(s["items"]) == by_inv.loc["All", "reviewed"]
    assert by_inv.loc["All", "passed"] + by_inv.loc["All", "failed"] == n
    assert by_inv.drop("All")["reviewed"].sum() == n
    by_sc = Q.results("scenario_id").set_index("scenario_id")
    assert set(by_sc.index) - {"All"} <= {"S1", "S2"}
    # the simulated QC reviewer fails exactly the wrongly decided alerts on the disposition criterion
    wrong = sum((it["decision"] == "true_positive") != (lab.role.get(it["account_id"]) == "mule") for it in s["items"])
    assert by_inv.loc["All", "rework"] == wrong
    crit = Q.criterion_results().set_index("criterion")
    assert crit.loc["Correct disposition", "not_met"] == wrong
    # simulated QC lines can be left out
    assert Q.results("investigator", include_simulated=False).set_index("investigator").loc["All", "reviewed"] == 0
    md = Q.report_markdown()
    assert "By investigator" in md and "Rework list" in md and "check OK" in md


def test_tampering_blocks_writes(lab):
    _close(lab, sids=("S1",))
    s = Q.draw_sample(drawn_by="QC Lead", rate=0.2, min_per_reviewer=1, seed=1)
    p = Q.store_path()
    rec = json.loads(p.read_text(encoding="utf-8").splitlines()[0])
    rec["drawn_by"] = "Someone else"
    p.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    assert not Q.verify()["ok"]
    with pytest.raises(Q.QCError):
        Q.record_review(sample_id=s["sample_id"], alert_id=s["items"][0]["alert_id"], scores=ALL_MET, qc_reviewer="Meera QC")


def test_str_on_file_and_sheet_export(tmp_path):
    (tmp_path / "str").mkdir()
    (tmp_path / "str" / "AL-abc123_20261215_101010.md").write_text("draft", encoding="utf-8")
    assert Q.str_on_file("AL-abc123") and not Q.str_on_file("AL-zzz")
    assert Q.str_on_file("AL-zzz", aegis_items=[{"payload": {"alert_id": "AL-zzz"}}])
    md = Q.scoring_sheet_markdown()
    assert all(c["label"] in md for c in Q.CRITERIA) and "80%" in md
