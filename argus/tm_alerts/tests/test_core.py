import numpy as np
import pandas as pd
import pytest

import analytics as A
import casemgr as C
import engine as E
import scenarios as S
import world as W


def test_library_has_200_named_scenarios():
    cat = S.catalogue()
    assert [c["name"] for c in cat] == [f"SCN {i}: Scenario {i}" for i in range(1, 201)]
    assert all(c["code"].startswith(f"S{c['no']}_") for c in cat)
    assert len({c["description"] for c in cat}) == 200          # every scenario checks something different


def test_world_is_the_same_every_time(tmp_path):
    a = W.build(tmp_path / "a")
    b = W.build(tmp_path / "b")
    assert a == b
    assert (tmp_path / "a" / "transactions.csv").read_bytes() == (tmp_path / "b" / "transactions.csv").read_bytes()


def _story_alerts(world, story):
    ids = set(world["tx"][world["tx"].story == story].txn_id)
    return world["alerts"][world["alerts"].txn_id.isin(ids)]


def test_mule_burst_fires_more_than_100_in_5_hours(world):
    al = _story_alerts(world, "S1")
    n, _, _ = A.busiest_window(A.secs(al.created_on), 5)
    assert n > 100


def test_surge_makes_a_scenario_burst_across_many_accounts(world):
    df, _, _ = A.normalise(C.screen(C.with_status(world["alerts"])))
    b = A.bursts(df, "scenario", 5, 100)
    assert not b.empty and b.iloc[0].accounts >= 20


@pytest.mark.parametrize("story,family", [("S3", "Just below the cash reporting line"), ("S5", "Dormant account suddenly active"),
                                          ("S6", "High-risk jurisdiction transfer"), ("S8", "High transaction velocity"),
                                          ("S9", "Cash deposits not in line with profile"),
                                          ("S7", "Repeated round-figure amounts")])
def test_each_story_is_caught_by_its_rule(world, story, family):
    assert family in set(_story_alerts(world, story).rule_family)


def test_individual_only_rules_never_fire_on_business_accounts(world):
    al = world["alerts"]
    ind = {c["name"] for c in S.catalogue() if c["scope"] == "Individual"}
    assert not ((al.entity_type == "Non-individual") & al.scenario_name.isin(ind)).any()


def test_explain_shows_what_fired(world):
    tid = _story_alerts(world, "S1").txn_id.iloc[-1]
    row, trace = E.explain(tid)
    fired = set(trace[trace.Result == "FIRED"]["Scenario Name"])
    assert fired == set(world["alerts"][world["alerts"].txn_id == tid].scenario_name)


# ------------------------------------------------------------------ analytics on hand-made data
def _df(times, accts=None, scen=None, amt=None, txn=None):
    n = len(times)
    raw = pd.DataFrame({"Alert Entity Id": accts or ["A_F_100000000000001"] * n,
                        "Alert Id": [f"RDE-{i:06d}-10" for i in range(n)],
                        "Scenario Name": scen or ["SCN 1: Scenario 1"] * n, "Created On": times,
                        "Transaction Amount": amt or [1000] * n, "Transaction Id": txn or [f"T{i}" for i in range(n)],
                        "Alert Status": ["CREATED"] * n})
    return A.normalise(raw)[0]


def test_window_slides_across_clock_hours():
    t = pd.date_range("2026-12-01 11:30", periods=10, freq="25min")    # 11:30 .. 15:15, one burst over clock hours
    df = _df(t)
    b = A.bursts(df, "scenario", 4, 10)
    assert len(b) == 1 and b.iloc[0].alerts_in_window == 10


def test_window_end_is_exclusive():
    df = _df(["2026-12-01 10:00", "2026-12-01 15:00"])                 # exactly 5 hours apart
    assert A.busiest_window(A.secs(df.created_on), 5)[0] == 1


def test_high_value_counts_each_transaction_once():
    t = ["2026-12-01 10:00"] * 3 + ["2026-12-01 12:00"]
    df = _df(t, scen=["SCN 1: Scenario 1", "SCN 2: Scenario 2", "SCN 3: Scenario 3", "SCN 1: Scenario 1"], amt=[300_000] * 3 + [250_000],
             txn=["T1", "T1", "T1", "T2"])
    hv = A.high_value(df, 24, 500_000)
    assert len(hv) == 1 and hv.iloc[0].amount_in_window == 550_000
    assert A.high_value(df, 1, 500_000).empty                         # 2 hours apart: not inside 1 hour


def test_above_normal_flag():
    quiet = list(pd.date_range("2026-12-01", periods=14, freq="D"))
    burst = list(pd.date_range("2026-12-10 10:00", periods=30, freq="5min"))
    df = _df(quiet + burst, scen=["SCN 1: Scenario 1"] * 14 + ["SCN 2: Scenario 2"] * 30)
    r = A.scenario_ranking(df, 5, 3, 10).set_index("scenario_name")
    assert r.loc["SCN 2: Scenario 2", "above_normal"] and not r.loc["SCN 1: Scenario 1", "above_normal"]
    blank = A.scenario_ranking(df)                                   # nothing entered: no window, no flag
    assert blank.peak_window.isna().all() and blank.above_normal.isna().all()


def test_account_spread_counts_different_accounts():
    t = list(pd.date_range("2026-12-01 10:00", periods=6, freq="10min")) + ["2026-12-01 18:00"]
    accts = ["A1", "A2", "A3", "A3", "A4", "A5", "A6"]
    df = _df(t, accts=accts, scen=["SCN 9: Scenario 9"] * 7)
    sp = A.account_spread(df, 1, 5)                                  # 5 different accounts inside 60 minutes
    assert len(sp) == 1 and sp.iloc[0].accounts_in_window == 5 and sp.iloc[0].alerts_in_window == 6
    assert A.account_spread(df, 1, 6).empty


def test_dates_in_alert_list_style_are_read():
    df = _df(["9 December 2026 10:10:35.412", "20 December 2026 21:21:05.793"])
    assert df.created_on.iloc[0] == pd.Timestamp("2026-12-09 10:10:35.412")
    assert df.created_on.iloc[1].day == 20


def test_no_values_are_filled_in():
    import store
    assert all(v is None for v in store.empty_settings().values())
    assert store.hours({"burst_minutes": 300}, "burst_minutes") == 5


def test_missing_columns_are_reported():
    _, missing, _ = A.normalise(pd.DataFrame({"Alert ID": [1]}))
    assert "Scenario Name" in missing and "Created On" in missing


def test_other_headings_are_understood():
    raw = pd.DataFrame({"Account No": ["A_F_100000000000001"], "alert id": ["A1"], "Scenario": ["SCN 7: Scenario 7"],
                        "created_at": ["2026-12-01 10:00"], "Amount": ["5000"]})
    df, missing, _ = A.normalise(raw)
    assert not missing and df.txn_amount.iloc[0] == 5000


def test_search_scenario_number_is_exact():
    df = _df(["2026-12-01"] * 3, scen=["SCN 7: Scenario 7", "SCN 70: Scenario 70", "SCN 170: Scenario 170"])
    assert list(A.search(df, "7").scenario_name) == ["SCN 7: Scenario 7"]
    assert list(A.search(df, "SCN 70").scenario_name) == ["SCN 70: Scenario 70"]


# ------------------------------------------------------------------ case manager
def test_closing_needs_a_remark(world):
    aid = world["alerts"].alert_id.iloc[0]
    with pytest.raises(ValueError):
        C.act(aid, "Closed - False positive", "ok", "Analyst 01")
    C.act(aid, "Closed - False positive", "Salary credit from known employer, profile fits.", "Analyst 01")
    al = C.with_status(world["alerts"])
    assert al.loc[al.alert_id == aid, "status"].iloc[0] == "Closed - False positive"


def test_export_has_the_fixed_columns_in_order(world):
    p = C.export(C.with_status(world["alerts"]).head(50))
    got = pd.read_csv(p, nrows=3)
    assert list(got.columns) == list(C.COLUMNS.values())
    assert list(got.columns[:13]) == ["Alert Entity Id", "Alert Id", "Entity Name", "Assignee", "Scenario Name", "Summary",
                                      "Alert Score", "Alert Status", "Created On", "Received At", "Transaction Amount",
                                      "Txn Time", "Txn Channel"]
    assert set(got["Txn Channel"]) <= {"UPI", "IMPS", "NEFT", "RTGS", "CASH", "SWIFT"}
    assert got["Alert Entity Id"].str.match(r"^A_F_\d{15}$").all() and got["Alert Id"].str.match(r"^RDE-\d{6}-\d{2}$").all()
    assert set(got["Alert Status"]) <= {"CREATED", "CLOSED"} and (got["Entity Name"] == "ACCOUNT").all()
    assert got["Summary"].str.match(r"^S\d+_[A-Z_]+: ").all()
    assert C.latest_export() == p


def test_alert_list_with_only_the_main_columns_loads(world):
    df, missing, _ = A.normalise(C.screen(C.with_status(world["alerts"]), main_only=True))
    assert not missing and len(df) == len(world["alerts"]) and df.created_on.notna().all()


def test_audit_chain_holds_and_catches_edits(world):
    import store
    store.log("test", "check", {"x": 1})
    au = store.audit()
    assert au.verify()["ok"]
    path = store.STATE / "audit_chain.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0].replace('"event":"', '"event":"edited ', 1)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert not au.verify()["ok"]
    path.unlink()


def test_threshold_watch_whichever_first():
    import watch as WT
    t = list(pd.date_range("2026-12-01 10:00", periods=30, freq="1min"))
    df = _df(t, scen=["SCN 45: Scenario 45"] * 30, amt=[10_000] * 30)
    df["received_at"] = df.created_on
    row = {**WT.new_row(), "scenario": "SCN 45: Scenario 45", "minutes": 20}
    assert WT.status(df, row, "2026-12-01 10:30")["state"] == "not started"
    row["start"] = "2026-12-01 10:00"
    s = WT.status(df, {**row, "alerts": 5}, "2026-12-01 10:30")          # 5 alerts arrive by 10:04
    assert s["state"] == "breach" and s["hit"] == "alerts" and s["at"] == pd.Timestamp("2026-12-01 10:04")
    s = WT.status(df, {**row, "alerts": 25, "amount": 30_000}, "2026-12-01 10:30")   # Rs 30,000 by 10:02, first
    assert s["state"] == "breach" and s["hit"] == "amount" and s["alerts"] == 3
    s = WT.status(df, {**row, "alerts": 500}, "2026-12-01 10:30")        # 20 minutes pass first
    assert s["state"] == "time up" and s["alerts"] == 21
    s = WT.status(df, {**row, "alerts": 500}, "2026-12-01 10:10")
    assert s["state"] == "watching" and s["alerts"] == 11
    assert WT.status(df, {**WT.new_row(), "scenario": "SCN 45: Scenario 45"}, "2026-12-01 10:30")["state"] == "not ready"


def test_limit_flags_mark_alerts_in_breaching_windows():
    t = list(pd.date_range("2026-12-01 10:00", periods=12, freq="2min")) + ["2026-12-02 10:00"]
    df = _df(t, scen=["SCN 3: Scenario 3"] * 13)
    f = A.limit_flags(df, {"burst_count": 10, "burst_minutes": 60})
    assert (f.iloc[:12] != "").all() and f.iloc[12] == ""
    assert (A.limit_flags(df, {}) == "").all()


def test_inject_adds_new_alerts(world):
    before = len(E.load())
    info = W.inject("cash", 13, 9)
    al = E.build()
    assert len(al) > before and info["transactions"] == 5
    W.build()
    E.build()
