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
    assert [c["name"] for c in cat] == [f"Scenario {i}" for i in range(1, 201)]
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
    raw = pd.DataFrame({"Alert Entity ID": accts or ["FAC1"] * n, "Alert ID": [f"ALT{i}" for i in range(n)],
                        "Scenario Name": scen or ["Scenario 1"] * n, "Created On": times,
                        "Transaction Amount": amt or [1000] * n, "Transaction ID": txn or [f"T{i}" for i in range(n)],
                        "Status": ["New"] * n})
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
    df = _df(t, scen=["Scenario 1", "Scenario 2", "Scenario 3", "Scenario 1"], amt=[300_000] * 3 + [250_000],
             txn=["T1", "T1", "T1", "T2"])
    hv = A.high_value(df, 24, 500_000)
    assert len(hv) == 1 and hv.iloc[0].amount_in_window == 550_000
    assert A.high_value(df, 1, 500_000).empty                         # 2 hours apart: not inside 1 hour


def test_above_normal_flag():
    quiet = list(pd.date_range("2026-12-01", periods=14, freq="D"))
    burst = list(pd.date_range("2026-12-10 10:00", periods=30, freq="5min"))
    df = _df(quiet + burst, scen=["Scenario 1"] * 14 + ["Scenario 2"] * 30)
    r = A.scenario_ranking(df, 5, 3, 10).set_index("scenario_name")
    assert r.loc["Scenario 2", "above_normal"] and not r.loc["Scenario 1", "above_normal"]


def test_missing_columns_are_reported():
    _, missing, _ = A.normalise(pd.DataFrame({"Alert ID": [1]}))
    assert "Scenario Name" in missing and "Created On" in missing


def test_other_headings_are_understood():
    raw = pd.DataFrame({"Account No": ["FAC1"], "alert id": ["A1"], "Scenario": ["Scenario 7"],
                        "created_at": ["2026-12-01 10:00"], "Amount": ["5000"]})
    df, missing, _ = A.normalise(raw)
    assert not missing and df.txn_amount.iloc[0] == 5000


def test_search_scenario_number_is_exact():
    df = _df(["2026-12-01"] * 3, scen=["Scenario 7", "Scenario 70", "Scenario 170"])
    assert list(A.search(df, "7").scenario_name) == ["Scenario 7"]
    assert list(A.search(df, "Scenario 70").scenario_name) == ["Scenario 70"]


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
    assert list(pd.read_csv(p, nrows=1).columns) == list(C.COLUMNS.values())
    assert C.latest_export() == p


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


def test_inject_adds_new_alerts(world):
    before = len(E.load())
    info = W.inject("cash", 13, 9)
    al = E.build()
    assert len(al) > before and info["transactions"] == 5
    W.build()
    E.build()
