"""Tests for the dashboard engine.

The key test scores the synthetic seed data with BOTH the engine and the governed
Phase 3 scorer (analysis/score_network.py) and demands the same numbers.
Run from argus/dashboard:  python -m pytest tests -q
"""
import io
import sys
import types
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

DASH = Path(__file__).resolve().parents[1]
ARGUS = DASH.parent
sys.path.insert(0, str(DASH))
import engine  # noqa: E402

SEED = ARGUS / "data"
if not (SEED / "complaint_hops.csv").exists():  # cloud scratch layout
    SEED = ARGUS / "data_seed"


def _seed_dataset():
    hops = pd.read_csv(SEED / "complaint_hops.csv", dtype=object)
    comps = pd.read_csv(SEED / "complaints.csv", dtype=object)
    m = engine.guess_mapping(hops.columns)
    cm = engine.guess_mapping(comps.columns, engine.COMPLAINT_FIELDS)
    return engine.prepare(hops, m, comps, cm), hops


def _load_reference():
    """Import score_network without needing a database: stub the governance module."""
    path = ARGUS / "analysis" / "score_network.py"
    if not path.exists():
        pytest.skip("score_network.py not found")
    sys.modules.setdefault("governance", types.ModuleType("governance"))
    sys.modules["governance"].audit_chain = types.SimpleNamespace()
    import importlib.util
    spec = importlib.util.spec_from_file_location("score_network_ref", path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except ModuleNotFoundError as e:
        pytest.skip(f"reference scorer needs {e.name}")
    return mod


def test_mapping_guesses_the_seed_headers():
    hops = pd.read_csv(SEED / "complaint_hops.csv", nrows=3)
    m = engine.guess_mapping(hops.columns)
    assert m["complaint_id"] == "complaint_id" and m["to_account"] == "to_account_id"
    assert m["from_account"] == "from_account_id" and m["timestamp"] == "txn_timestamp"
    assert m["amount"] == "amount" and m["hop_sequence"] == "hop_sequence"
    assert engine.missing_required(m) == []


def test_mapping_handles_ncrp_style_headers_and_never_reuses_a_column():
    cols = ["Acknowledgement No.", "Beneficiary Account", "Disputed Amount", "Transaction Date", "State", "District"]
    m = engine.guess_mapping(cols)
    assert m["complaint_id"] == "Acknowledgement No." and m["to_account"] == "Beneficiary Account"
    assert m["amount"] == "Disputed Amount" and m["victim_state"] == "State"
    assert len({v for v in m.values() if v}) == len([v for v in m.values() if v])


def test_missing_required_is_reported():
    assert "Receiving (mule) account" in engine.missing_required(engine.guess_mapping(["complaint_id", "amount"]))


def test_cleaning_of_messy_values():
    raw = pd.DataFrame({
        "cid": ["C1", "C1", "C2", None, "C3"],
        "to": [1234567890.0, "ACC9", "ACC9", "ACC9", "ACC8"],
        "amt": ["Rs. 1,50,000", "₹25,000.50", "bad", "100", 0],
        "when": ["05/01/2026 10:00", "06/01/2026 11:30", "xx", "07/01/2026", "08/01/2026"],
    })
    ds = engine.prepare(raw, {"complaint_id": "cid", "to_account": "to", "amount": "amt", "timestamp": "when"})
    assert len(ds.hops) == 2                       # blank id, bad amount, zero amount dropped
    assert ds.hops["to_id"].iloc[0] == "1234567890"  # float id not shown as 1234567890.0
    assert ds.hops["amount"].iloc[0] == 150000.0
    assert ds.hops["ts"].iloc[0].month == 1        # dd/mm/yyyy read as 5 January
    assert any("ignored" in n for n in ds.notes)


def test_state_names_are_normalised():
    s, bad = engine.normalise_state(pd.Series(["Jammu & Kashmir", "NCT of Delhi", "orissa", "Tamilnadu", "Atlantis", None]))
    assert s.tolist()[:3] == ["Jammu and Kashmir", "Delhi", "Odisha"]
    assert s.iloc[3] == "Tamil Nadu"
    assert bad == ["Atlantis"]


def test_districts_are_placed_exactly_fuzzily_or_at_state_centre():
    pairs = pd.DataFrame({"state": ["Karnataka", "Karnataka", "Karnataka", "Maharashtra"],
                          "district": ["Bengaluru Urban", "Bengalore Urban", "Nowhere", "Mumbai Suburban"]})
    r = engine.place_districts(pairs)
    assert r["level"].iloc[0] in ("exact", "fuzzy") and r["lat"].notna().all()
    assert r["level"].iloc[2] == "state"
    assert r["lat"].between(6, 38).all() and r["lon"].between(68, 98).all()


def test_dayfirst_never_flips_iso_dates():
    raw = pd.DataFrame({"c": ["A"], "t": ["ACC1"], "a": [10], "d": ["2025-11-22 20:00:00"]})
    ds = engine.prepare(raw, {"complaint_id": "c", "to_account": "t", "amount": "a", "timestamp": "d"})
    assert ds.hops["ts"].iloc[0].month == 11 and ds.hops["ts"].iloc[0].day == 22


def test_dates_in_mixed_formats_are_all_read():
    from datetime import datetime
    s = pd.Series(["01/04/2025 10:15:00", "25/11/2026", "02/12/2026 09:00", datetime(2026, 12, 1), 46000,
                   "2026-11-22", None, "NA"], dtype=object)
    out = engine._clean_ts(s)
    assert out.notna().sum() == 6
    assert out.max() == pd.Timestamp("2026-12-02 09:00")
    assert out.iloc[1] == pd.Timestamp("2026-11-25")


def test_engine_matches_the_governed_scorer_on_seed_data():
    ref = _load_reference()
    ds, _ = _seed_dataset()
    mine = engine.score_accounts(ds.hops)

    # build the reference input exactly as the governed scorer sees it, on the same account set
    hops = [(i, r.complaint_id, r.from_id, r.to_id, r.amount, r.channel, r.ts, None, None)
            for i, r in enumerate(ds.hops.itertuples(index=False))]
    hops = [(a, b, (c if isinstance(c, str) else None), d, e, f, g.to_pydatetime(), h, i)
            for a, b, c, d, e, f, g, h, i in hops]
    ids = mine["account_id"].tolist()
    G = ref.build_money_graph(ids, hops)
    _, fan, cnt = ref.compute_fan_in_metrics(ids, hops, G)
    drain = ref.compute_velocity_metrics(ids, hops)
    want = ref.compute_scores(ids, fan, cnt, drain).set_index("account_id")
    got = mine.set_index("account_id")

    assert (got["fan_in_unique_count"] == want["fan_in_unique_count"]).all()
    assert (got["distinct_complaint_count"] == want["distinct_complaint_count"]).all()
    a, b = got["min_drain_seconds"], want["min_drain_seconds"].astype(float)
    assert ((a.isna() & b.isna()) | (a - b).abs().lt(1e-6)).all()
    assert np.allclose(got["mule_hub_score"], want["mule_hub_score"], atol=1e-9)

    flagged, _ = engine.apply_hub_rule(mine)
    assert set(flagged.loc[flagged["is_hub"], "account_id"]) == set(want.index[want["is_hub"]])


def test_benford_matches_the_governed_check():
    ref = _load_reference()
    ds, _ = _seed_dataset()
    hops = [(0, "c", None, "a", float(x), None, None, None, None) for x in ds.hops["amount"]]
    want = ref.benford_check(hops)
    got = engine.benford(ds.hops["amount"])
    assert got["n"] == want["sample_size"]
    assert abs(got["mad"] - want["mad_score"]) < 1e-9 and got["level"] == want["conformity_level"]


def test_hub_labels_are_ranked_and_contiguous():
    ds, _ = _seed_dataset()
    s, alias = engine.apply_hub_rule(engine.score_accounts(ds.hops))
    hubs = s[s["is_hub"]]
    assert list(hubs["hub_label"]) == [f"Hub{i:02d}" for i in range(1, len(hubs) + 1)] or len(hubs) > 99
    assert hubs["mule_hub_score"].is_monotonic_decreasing


def test_view_reconciles_and_filters_do_not_change_hubs():
    ds, _ = _seed_dataset()
    s, alias = engine.apply_hub_rule(engine.score_accounts(ds.hops))
    all_ids = ds.complaints["complaint_id"]
    v = engine.build_view(ds, s, alias, all_ids)
    assert v["kpi"]["complaints"] == len(ds.complaints)
    assert abs(v["states"]["loss"].sum() - ds.complaints.dropna(subset=["state"])["loss"].sum()) < 1e-6
    assert v["channels"]["hops"].sum() == len(ds.hops)
    assert v["districts"]["complaints"].sum() == ds.complaints["state"].notna().sum()
    sub = engine.build_view(ds, s, alias, all_ids.head(100))
    assert sub["kpi"]["hubs"] == v["kpi"]["hubs"]          # hubs judged on the full file
    assert sub["kpi"]["complaints"] == 100


def test_template_workbook_round_trips_through_the_engine():
    data = engine.make_template_xlsx()
    tables = engine.read_tables("template.xlsx", data)
    hops_sheet, comp_sheet = engine.auto_sheets(tables)
    assert hops_sheet == "hops" and comp_sheet == "complaints"
    hdf = engine.with_header(tables[hops_sheet], engine.detect_header_row(tables[hops_sheet]))
    cdf = engine.with_header(tables[comp_sheet], engine.detect_header_row(tables[comp_sheet]))
    ds = engine.prepare(hdf, engine.guess_mapping(hdf.columns), cdf, engine.guess_mapping(cdf.columns, engine.COMPLAINT_FIELDS))
    assert len(ds.hops) == 5 and ds.complaints["state"].notna().all()


def test_state_only_in_hops_sheet_and_no_loss_column():
    raw = pd.DataFrame({"Ack": ["A", "A", "B"], "Acct": ["X", "Y", "X"], "Amt": [100, 90, 50],
                        "State": ["Kerala", "Kerala", "Goa"]})
    ds = engine.prepare(raw, engine.guess_mapping(raw.columns))
    assert set(ds.complaints["state"]) == {"Kerala", "Goa"}
    assert ds.complaints.set_index("complaint_id").loc["A", "loss"] == 100   # first hop
    assert any("FIRST hop" in n for n in ds.notes)


def test_sender_acct_style_headers_are_matched():
    m = engine.guess_mapping(["Acknowledgement No.", "Beneficiary Account", "Sender Acct", "Disputed Amount"])
    assert m["from_account"] == "Sender Acct" and m["to_account"] == "Beneficiary Account"


def _view():
    ds, _ = _seed_dataset()
    s, alias = engine.apply_hub_rule(engine.score_accounts(ds.hops))
    return ds, engine.build_view(ds, s, alias, ds.complaints["complaint_id"])


def test_layer_table_layer0_is_victim_and_layers_are_ordered():
    ds, v = _view()
    d = v["layers"]
    assert list(d["layer"])[:2] == ["Layer 0 (victim)", "Layer 1 (first mule)"] or d.iloc[0]["accounts"] == len(ds.complaints)
    assert len(d) == 5
    assert d.iloc[0]["complaints_pct"] == 100
    assert d.iloc[0]["money_pct"] == pytest.approx(100)
    assert d["complaints"].max() <= len(ds.complaints)


def test_every_question_answers_without_error():
    import qa
    ds, v = _view()
    for qid in qa.QUESTIONS:
        head, tbl = qa.answer(qid, v, "lakh", False, ds.health)
        assert isinstance(head, str) and head
        assert tbl is None or len(tbl) >= 1


def test_masked_hub_names_in_answers_by_default():
    import qa
    ds, v = _view()
    head, tbl = qa.answer("hub_money", v, "lakh", False, ds.health)
    assert head.startswith("Hub")


def test_hub_profile_reconciles_and_masks():
    ds, v = _view()
    s, alias = engine.apply_hub_rule(engine.score_accounts(ds.hops))
    hid = next(iter(alias))
    p = engine.hub_profile(ds, s, alias, hid)
    h = ds.hops
    assert p["k"]["received"] == pytest.approx(h.loc[h["to_id"] == hid, "amount"].sum())
    assert p["k"]["sent_on"] == pytest.approx(h.loc[h["from_id"] == hid, "amount"].sum())
    assert p["upstream"]["transfers"].sum() == p["k"]["in_txns"] == len(h[h["to_id"] == hid])
    assert sum(p["signals"].values()) == pytest.approx(p["score"])
    assert p["display"] == "Hub01"
    shown = set(p["ledger"]["Counterparty"]) | set(p["upstream"]["Sender"])
    assert not any(str(x).startswith(("ACC", "HUB")) for x in shown)      # no real IDs when masked
    assert p["ledger"]["Complaint"].str.startswith("Cmp").all()
    real = engine.hub_profile(ds, s, alias, hid, show_ids=True)
    assert real["display"] == hid


# ---- phase3_v4: fixed-scale scores (30 Dec 2026) -------------------------------------------
def _hops(rows):
    """Tiny synthetic transfer list in the engine's cleaned shape: (complaint, from, to, timestamp)."""
    df = pd.DataFrame(rows, columns=["complaint_id", "from_id", "to_id", "ts"])
    df["ts"] = pd.to_datetime(df["ts"])
    return df


def test_an_account_scores_the_same_whatever_else_is_in_the_batch():
    ds, _ = _seed_dataset()
    full = engine.score_accounts(ds.hops, ds.ncrp).set_index("account_id")
    hub = full["distinct_complaint_count"].idxmax()
    own = ds.hops[ds.hops["complaint_id"].isin(ds.hops.loc[ds.hops["to_id"] == hub, "complaint_id"])]
    alone = engine.score_accounts(own, ds.ncrp).set_index("account_id")
    assert len(alone) < len(full) / 3                               # a much smaller batch
    assert alone.loc[hub, "mule_hub_score"] == pytest.approx(full.loc[hub, "mule_hub_score"])


def test_a_two_complaint_account_cannot_score_high_in_a_small_batch():
    # two victims pay the same account, which passes the money on within a minute: the busiest account in this file
    h = _hops([("C1", None, "M1", "2026-01-01 10:00:00"), ("C1", "M1", "X1", "2026-01-01 10:01:00"),
               ("C2", None, "M1", "2026-01-02 11:00:00"), ("C2", "M1", "X2", "2026-01-02 11:00:30")])
    s = engine.score_accounts(h, ncrp=True).set_index("account_id")
    assert s.loc["M1", "mule_hub_score"] < 50                       # min-max scaling used to give it about 80
    assert s["mule_hub_score"].max() == s.loc["M1", "mule_hub_score"]


def test_full_points_only_at_the_caps():
    rows = []
    for i in range(engine.COMPLAINT_CAP):
        rows += [(f"C{i}", None, "HUBX", f"2026-01-01 10:{i:02d}:00"), (f"C{i}", "HUBX", f"OUT{i}", f"2026-01-01 10:{i:02d}:00")]
    s = engine.score_accounts(_hops(rows), ncrp=True).set_index("account_id")
    assert s.loc["HUBX", "sig_fan_in"] == pytest.approx(40) and s.loc["HUBX", "sig_complaints"] == pytest.approx(40)
    assert s.loc["HUBX", "sig_velocity"] == pytest.approx(20)       # 0 seconds = instant pass-through
    assert s["mule_hub_score"].between(0, 100).all()
    # no measured pass-through earns no speed points
    assert s.loc["OUT0", "sig_velocity"] == pytest.approx(0)


def test_hub_backtest_report_runs_on_the_synthetic_seed(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("backtest_hub_list", ARGUS / "analysis" / "backtest_hub_list.py")
    bt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bt)
    res = bt.run(SEED)
    assert res["tp"] + res["fn"] == res["planted"] and res["tp"] + res["fp"] == res["flagged"]
    assert res["tp"] >= 0.8 * res["planted"]                         # the rule finds most planted hubs
    assert all(m < 50 for *_, m in res["slices"])                    # 2-complaint accounts stay low in every slice
    md = bt.write(res, tmp_path / "HUB_BACKTEST.md")
    assert "Synthetic data only" in md and "False positives" in md
