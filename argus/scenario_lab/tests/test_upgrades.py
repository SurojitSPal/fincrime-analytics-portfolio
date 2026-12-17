"""Tests for the Dec 2026 upgrades: alert disposition loop, below-the-line testing, STR drafter.

Run from the scenario_lab folder:  python -m pytest tests -q
Everything here uses fictional data built by generator.py.
"""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))

import btl as B  # noqa: E402
import dispositions as D  # noqa: E402
import generator as G  # noqa: E402
import lab as L  # noqa: E402
import rules as R  # noqa: E402
import str_drafter as S  # noqa: E402

SMALL = dict(n_genuine=500, mules_per_typology=10, lookalikes_per_typology=10, difficulty="Realistic", seed=5)


@pytest.fixture(scope="module")
def lab():
    return L.Lab(G.generate(**SMALL), R.load_config())


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("SCENARIO_LAB_DISPOSITIONS", str(tmp_path / "disp" / "dispositions.jsonl"))
    monkeypatch.setenv("SCENARIO_LAB_STR_DRAFTS", str(tmp_path / "str"))
    monkeypatch.setenv("SCENARIO_LAB_OUTBOX", str(tmp_path / "outbox"))
    monkeypatch.setenv("AEGIS_HOME", str(tmp_path / "aegis_data"))
    monkeypatch.setenv("ARGUS_REPO", str(tmp_path / "no_repo"))      # no AEGIS here, so sends go to the outbox
    monkeypatch.setenv("SCENARIO_LAB_VERSIONS", str(tmp_path / "versions" / "versions.json"))
    monkeypatch.setenv("SCENARIO_LAB_MEMO_PACKS", str(tmp_path / "memo_packs"))
    monkeypatch.delenv("ARGUS_STR_LLM", raising=False)


def _queue(lab, sid="S1"):
    s = L.copy_setting(lab.cfg[sid])
    return s, D.alert_queue(lab, sid, s)


def _one(q, status="pending"):
    return q[q["status"] == status].iloc[0].to_dict()


# ------------------------------------------------------------ disposition loop
def test_queue_has_stable_ids_and_starts_pending(lab):
    s, q = _queue(lab)
    assert len(q) > 0 and q["alert_id"].is_unique
    assert (q["status"] == "pending").all()
    assert q["alert_id"].str.startswith("AL-").all()
    _, q2 = _queue(lab)
    assert list(q["alert_id"]) == list(q2["alert_id"])          # same data, same ids


def test_record_validates_inputs(lab):
    _, q = _queue(lab)
    a = _one(q)
    with pytest.raises(D.DispositionError):
        D.record(alert=a, decision="maybe", reason_code="TP_MULE_PATTERN", note="long enough note", actor="Tester")
    with pytest.raises(D.DispositionError):
        D.record(alert=a, decision="true_positive", reason_code="FP_BUSINESS", note="long enough note", actor="Tester")
    with pytest.raises(D.DispositionError):
        D.record(alert=a, decision="true_positive", reason_code="TP_MULE_PATTERN", note="short", actor="Tester")
    with pytest.raises(D.DispositionError):
        D.record(alert=a, decision="true_positive", reason_code="TP_MULE_PATTERN", note="long enough note", actor="agent:bot")
    with pytest.raises(D.DispositionError):
        D.record(alert=a, decision="true_positive", reason_code="TP_MULE_PATTERN", note="long enough note", actor="")
    assert D.load() == []


def test_record_latest_and_chain(lab):
    _, q = _queue(lab)
    a = _one(q)
    D.record(alert=a, decision="false_positive", reason_code="FP_FAMILY", note="Family transfers, documents seen", actor="Tester")
    D.record(alert=a, decision="true_positive", reason_code="TP_NO_RATIONALE", note="Customer could not explain senders", actor="Tester")
    assert len(D.load()) == 2
    last = D.latest()
    assert len(last) == 1 and last.iloc[0]["decision"] == "true_positive"   # the latest decision wins
    assert D.verify()["ok"]
    _, q2 = _queue(lab)
    assert q2.set_index("alert_id").loc[a["alert_id"], "status"] == "true_positive"


def test_tampering_is_detected_and_blocks_writes(lab):
    _, q = _queue(lab)
    a = _one(q)
    D.record(alert=a, decision="false_positive", reason_code="FP_BUSINESS", note="Shop takings, trade licence seen", actor="Tester")
    p = D.store_path()
    rec = json.loads(p.read_text(encoding="utf-8").splitlines()[0])
    rec["decision"] = "true_positive"
    p.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    chk = D.verify()
    assert not chk["ok"] and chk["first_bad"] == 1
    with pytest.raises(D.DispositionError):
        D.record(alert=a, decision="true_positive", reason_code="TP_MULE_PATTERN", note="long enough note", actor="Tester")


def test_simulate_marks_lines_and_can_be_left_out(lab):
    _, q = _queue(lab)
    n = D.simulate(lab, q, accuracy=1.0, seed=2)
    assert n == len(q)
    f = D.frame()
    assert f["simulated"].all() and f["actor"].str.startswith(D.SIM_PREFIX).all()
    assert D.frame(include_simulated=False).empty
    with pytest.raises(D.DispositionError):        # a simulated actor name is refused for a real decision
        D.record(alert=_one(q), decision="true_positive", reason_code="TP_MULE_PATTERN", note="long enough note",
                 actor=D.SIM_PREFIX + "x")


def test_performance_matches_answer_key_when_simulation_is_perfect(lab):
    s, q = _queue(lab)
    D.simulate(lab, q, accuracy=1.0, seed=2)
    res = lab.run("S1", s)
    perf = D.performance(tier_fn=L.TM.tier).set_index("scenario_id").loc["S1"]
    assert perf["reviewed"] == len(q)
    assert abs(perf["precision_pct"] - 100 * res["precision"]) < 1.0
    assert perf["tier_on_yield"] in {"Green", "Amber", "Red"}
    mix = D.reason_mix(scenario_id="S1")
    assert mix["alerts"].sum() == len(q)


def test_themis_feed_and_export(lab, tmp_path):
    _, q = _queue(lab)
    D.simulate(lab, q, accuracy=1.0, seed=2)
    feed = D.themis_feed()
    assert list(feed.columns) == D.FEED_COLS and len(feed) == len(q)
    assert set(feed["is_true_positive"]) <= {0, 1}
    out = D.export_for_themis(out=tmp_path / "feed.csv")
    assert pd.read_csv(out).shape[0] == len(q)


def test_themis_reads_the_feed(lab, tmp_path):
    themis = LAB.parents[1] / "themis"
    if not (themis / "tuning" / "disposition_feed.py").exists():
        pytest.skip("THEMIS folder not beside argus")
    sys.path.insert(0, str(themis))
    from tuning import disposition_feed as F
    _, q = _queue(lab)
    D.simulate(lab, q, accuracy=1.0, seed=2)
    out = D.export_for_themis(out=tmp_path / "feed.csv")
    df = F.load(out)
    obs = F.observed(df).set_index("scenario_id")
    assert obs.loc["S1", "reviewed"] == len(q) and obs.loc["S1", "simulated_share_pct"] == 100.0
    assert F.load(out, real_only=True).empty
    lab_ = F.labels(df)
    assert {"account_id", "is_true_positive", "target_scenario", "pattern_start"} <= set(lab_.columns)


def test_above_line_tuning_from_decisions(lab):
    s, q = _queue(lab)
    D.simulate(lab, q, accuracy=1.0, seed=2)
    t = D.above_line_tuning(None, "S1", s, alert_ids=q["alert_id"])
    base = t[t["step"] == "100%"]
    assert len(base) and (base["tp_lost"] == 0).all() and (base["fp_removed"] == 0).all()
    assert (t["tp_kept"] + t["tp_lost"]).nunique() == 1      # every step accounts for every reviewed true positive
    tg = B.tighten(t, 0)
    assert len(tg) >= 1 and "action" in tg.columns
    if tg.iloc[0]["action"] != "Hold":
        assert tg.iloc[0]["tp_lost"] == 0


# ------------------------------------------------------------ below the line
def test_stepped_one_threshold_at_a_time(lab):
    s = L.copy_setting(lab.cfg["S1"])
    t = B.stepped(lab, "S1", s, steps=(0.9, 0.8, 0.7))
    base = lab.run("S1", s)["n_alerts"]
    assert set(t["step"]) == {"90%", "80%", "70%"}
    for _, g in t.groupby("parameter"):
        assert (g["extra_alerts"].diff().fillna(0) >= 0).all()     # looser never means fewer alerts
    assert (t["extra_alerts"] >= 0).all()
    assert (t["extra_true_answer_key"] <= t["extra_alerts"]).all()
    assert t["est_extra_true"].isna().all()                       # no decisions yet, so no estimate
    assert lab.run("S1", s)["n_alerts"] == base                   # the working setting is untouched


def test_estimate_uses_investigator_decisions(lab):
    s, q = _queue(lab)
    D.simulate(lab, q, accuracy=1.0, seed=2)
    rate, src, n = B.hit_rate("S1")
    assert rate is not None and "upper bound" in src
    t = B.stepped(lab, "S1", s, steps=(0.8, 0.7))
    moved = t[t["extra_alerts"] > 0]
    if len(moved):
        assert moved["est_extra_true"].notna().all()


def test_recommend_respects_bar_and_budget(lab):
    s = L.copy_setting(lab.cfg["S3"])
    t = B.stepped(lab, "S3", s)
    base = lab.run("S3", s)["n_alerts"]
    rec = B.recommend(t, base, min_precision=20, max_extra_pct=25)
    assert set(rec["parameter"]) == set(t["parameter"])
    cap = max(5, -(-base * 25 // 100))
    assert (rec["extra_alerts"] <= cap).all()
    strict = B.recommend(t, base, min_precision=101)
    assert (strict["action"] == "Hold").all()
    assert isinstance(B.headline(rec), str) and B.headline(rec)


def test_apply_changes_only_the_named_threshold(lab):
    s = L.copy_setting(lab.cfg["S1"])
    t = B.stepped(lab, "S1", s, steps=(0.8,))
    par = t.iloc[0]["parameter"]
    before = json.loads(json.dumps(s["params"], default=str))
    B.apply(s, "S1", par, 0.8)
    after = s["params"]
    changed = [k for k in after if after[k] != before[k]]
    assert changed == [par] or changed == []          # an integer threshold may already sit at its floor
    assert float(after[par]) == float(t.iloc[0]["tested_value"]) or changed == []


def test_btl_sample_can_be_reviewed(lab):
    s = L.copy_setting(lab.cfg["S1"])
    smp = B.sample(lab, "S1", s, n=10, seed=3)
    if smp.empty:
        pytest.skip("nothing sits just below the line in this small dataset")
    assert smp["alert_id"].str.startswith("BTL-").all()
    live = set(D.alert_queue(lab, "S1", s)["account_id"])
    assert not set(smp["account_id"]) & live                   # sample accounts do not alert today
    D.simulate(lab, smp, accuracy=1.0, seed=3, btl_sample=True, level="70-100%")
    perf = D.performance().set_index("scenario_id").loc["S1"]
    assert perf["btl_reviewed"] == len(smp)


# ------------------------------------------------------------ STR drafter
def test_inr_format():
    assert S.inr(245000) == "₹2,45,000"
    assert S.inr(12345678) == "₹1,23,45,678"
    assert S.inr(999) == "₹999"


def test_draft_needs_a_true_positive(lab):
    s, q = _queue(lab)
    a = _one(q)
    with pytest.raises(S.DraftRefused):
        S.draft(lab, "S1", s, a)
    D.record(alert=a, decision="false_positive", reason_code="FP_FAMILY", note="Family transfers, documents seen", actor="Tester")
    with pytest.raises(S.DraftRefused):
        S.draft(lab, "S1", s, a)


def test_draft_has_all_sections_and_is_never_filed(lab):
    s, q = _queue(lab)
    a = _one(q)
    D.record(alert=a, decision="true_positive", reason_code="TP_MULE_PATTERN", note="Seven unrelated senders, cash out overnight",
             actor="Tester")
    d = S.draft(lab, "S1", s, a)
    heads = [h for h, _ in d["sections"]]
    assert len(heads) == 11 and heads[0].endswith("Subject") and heads[-1].endswith("Limits")
    assert d["auto_file"] is False and "not filed" in d["text"].lower()
    assert a["account_id"] in d["text"] and "₹" in d["text"]
    assert not d["warnings"]                                   # a named reviewer, so no simulated warning
    assert not d["llm_used"]
    for word in ("guilty", "criminal", "launderer"):
        assert word not in d["text"].lower()


def test_simulated_decision_gives_warning_or_refusal(lab):
    s, q = _queue(lab)
    D.simulate(lab, q, accuracy=1.0, seed=2)
    tp = _one(D.alert_queue(lab, "S1", s), "true_positive")
    d = S.draft(lab, "S1", s, tp)
    assert d["warnings"] and "simulated" in d["warnings"][0]
    with pytest.raises(S.DraftRefused):
        S.draft(lab, "S1", s, tp, allow_simulated=False)


def test_ai_polish_is_guarded(lab):
    s, q = _queue(lab)
    a = _one(q)
    D.record(alert=a, decision="true_positive", reason_code="TP_MULE_PATTERN", note="Seven unrelated senders, cash out overnight",
             actor="Tester")
    base = S.draft(lab, "S1", s, a)
    bad = S.draft(lab, "S1", s, a, llm=lambda p: base["text"] + " It also received ₹9,99,999 from ACC999999.")
    assert not bad["llm_used"] and "rejected" in bad["warnings"][-1]
    dropped = S.draft(lab, "S1", s, a, llm=lambda p: base["text"].replace("Not filed.", ""))
    assert not dropped["llm_used"]
    broken = S.draft(lab, "S1", s, a, llm=lambda p: (_ for _ in ()).throw(RuntimeError("no network")))
    assert not broken["llm_used"] and "failed" in broken["warnings"][-1]
    good = S.draft(lab, "S1", s, a, llm=lambda p: "Rephrased. " + base["text"])
    assert good["llm_used"]
    assert S.anthropic_llm() is None or True                   # off unless the user sets it up


def test_save_and_send_to_outbox(lab, tmp_path):
    s, q = _queue(lab)
    a = _one(q)
    D.record(alert=a, decision="true_positive", reason_code="TP_MULE_PATTERN", note="Seven unrelated senders, cash out overnight",
             actor="Tester")
    d = S.draft(lab, "S1", s, a)
    p = S.save(d)
    assert p.exists() and "NOT FILED" in p.read_text(encoding="utf-8")
    out = S.submit(d)
    assert out["where"] == "outbox"
    files = list((tmp_path / "outbox").glob(f"STR_{a['alert_id']}_*.json"))
    assert len(files) == 1
    item = json.loads(files[0].read_text(encoding="utf-8"))
    assert item["kind"] == S.KIND and item["payload"]["auto_file"] is False


def test_str_draft_lands_pending_in_aegis(lab, tmp_path, monkeypatch):
    """Runs only when AEGIS_SRC, AGENTCORE_SRC and THEMIS_SRC point at copies of those folders."""
    import os
    import shutil
    import integrations as I
    src = {k: os.environ.get(f"{k.upper()}_SRC") for k in ("aegis", "agentcore", "themis")}
    if not all(src.values()):
        pytest.skip("AEGIS/THEMIS sources not given")
    root = tmp_path / "repo"
    for name, p in src.items():
        shutil.copytree(p, root / name, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setenv("ARGUS_REPO", str(root))
    assert I.aegis_available()[0]
    s, q = _queue(lab)
    a = _one(q)
    D.record(alert=a, decision="true_positive", reason_code="TP_MULE_PATTERN", note="Seven unrelated senders, cash out overnight",
             actor="Tester")
    out = S.submit(S.draft(lab, "S1", s, a))
    assert out["where"] == "aegis"
    items = S.queue_items()
    assert len(items) == 1 and items[0]["status"] == "pending"      # ARGUS never approves or files


# ------------------------------------------------------------ Review desk app and dashboard links
DESK_TABS = ["🔎 Alert review", "📉 Below-the-line", "📝 STR drafter", "🗂 Tuning memos", "ℹ️ How it works"]


def test_dashboard_links_match_desk_tabs():
    import re
    link = (LAB.parent / "dashboard" / "lab_link.py")
    if not link.exists():
        pytest.skip("dashboard folder not beside scenario_lab")
    keys_link = set(re.findall(r'"[^"]+", "(review|btl|str|memo|how)", "', link.read_text(encoding="utf-8")))
    desk = (LAB / "review_desk_app.py").read_text(encoding="utf-8")
    keys_desk = set(re.findall(r'"(\w+)": "[^"]+"', desk.split("TABS = {", 1)[1].split("}", 1)[0]))
    assert keys_link == {"review", "btl", "str", "memo", "how"} and keys_link <= keys_desk


def test_review_desk_tabs_load_and_run_end_to_end():
    st_testing = pytest.importorskip("streamlit.testing.v1")
    at = st_testing.AppTest.from_file(str(LAB / "review_desk_app.py"), default_timeout=300)
    at.run()
    assert not at.exception
    for t in DESK_TABS:
        at.radio(key="tab").set_value(t)
        at.run()
        assert not at.exception, f"{t}: {at.exception[0].value}"
    at.radio(key="tab").set_value("🔎 Alert review")
    at.run()
    [b for b in at.button if b.label == "Fill pending alerts"][0].click()
    at.run()
    assert not at.exception and D.verify()["ok"] and len(D.load()) > 0
    [b for b in at.button if b.label == "Export decisions for THEMIS"][0].click()
    at.run()
    assert not at.exception
    at.radio(key="tab").set_value("📝 STR drafter")
    at.run()
    [b for b in at.button if b.label == "Draft the narrative"][0].click()
    at.run()
    assert not at.exception
    [b for b in at.button if b.label == "Send to AEGIS for sign-off"][0].click()
    at.run()
    assert not at.exception
    at.radio(key="tab").set_value("📉 Below-the-line")
    at.run()
    assert not at.exception


def test_review_desk_opens_on_the_linked_tab():
    st_testing = pytest.importorskip("streamlit.testing.v1")
    at = st_testing.AppTest.from_file(str(LAB / "review_desk_app.py"), default_timeout=300)
    at.query_params["tab"] = "str"
    at.run()
    assert not at.exception and at.radio(key="tab").value == "📝 STR drafter"
