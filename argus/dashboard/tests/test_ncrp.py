"""Phase 11 tests: NCRP export (one row per account per layer), the 115 questions and the dashboard panels.
All data here is made up inside the test. Run from argus/dashboard:  python -m pytest tests -q
"""
import sys
from pathlib import Path

import pandas as pd

DASH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DASH))
import engine  # noqa: E402
import panels  # noqa: E402
import qa_ncrp  # noqa: E402

COLS = ["Acknowledgement No.", "Sub Category of Complaint", "Transaction Date", "Complaint Date",
        "Date & time of reporting / escalation", "State", "District", "Account Number", "Transaction Id / UTR Number", "Layers",
        "Transaction Amount", "Disputed Amount", "Action", "Money transfer TO Bank", "Money transfer TO Account",
        "Money transfer TO Transaction Id / UTR Number", "Money transfer TO Amount", "Action Taken Date", "pmodus_operandi_name"]


def _ncrp_frame():
    """Six complaints. Mule account M1 receives in all six (a hub by the complaints rule); M1 sends on to M2."""
    rows = []
    for i in range(6):
        ack = f"3110{i:06d}"
        st, dist = [("Tamil Nadu", "Chennai"), ("TAMILNADU", "Chennai"), ("Odisha", "Khordha")][i % 3]
        sub = "Online Financial Fraud" if i % 2 else "Account Takeover"
        mo = "Fake investment app" if i < 4 else None
        amt = 50000 + i * 1000
        rows.append([ack, sub, "05-03-2026", "06-03-2026", "06-03-2026 14:00:00", st, dist, f"VICT{i}", f"U0{i}", "Layer 0", amt, amt,
                     "Money transfer TO", "Synthetic Bank", "M1", f"U1{i}", amt, "06-03-2026", mo])
        rows.append([ack, sub, "05-03-2026", "06-03-2026", "06-03-2026 14:00:00", st, dist, "M1", f"U1{i}", "Layer 1", amt, amt,
                     "Money transfer TO", "Other Bank", "M2", f"U2{i}", amt - 5000, "06-03-2026", mo])
        rows.append([ack, sub, "05-03-2026", "06-03-2026", "06-03-2026 14:00:00", st, dist, "M2", f"U2{i}", "Layer 2", amt - 5000, None,
                     "Cash Withdrawal through ATM" if i % 2 else "Transaction put on hold", None, None, None, None, "07-03-2026", mo])
    return pd.DataFrame(rows, columns=COLS).astype(object)


def _view(df=None):
    df = _ncrp_frame() if df is None else df
    m = engine.guess_mapping(df.columns)
    ds = engine.prepare(df, m, None, None)
    sc = engine.score_accounts(ds.hops, ds.ncrp)
    scores, alias = engine.apply_hub_rule(sc, engine.DEFAULT_SCORE_CUTOFF, engine.DEFAULT_COMPLAINT_CUTOFF)
    return ds, scores, alias, engine.build_view(ds, scores, alias, ds.complaints["complaint_id"])


def test_all_19_ncrp_columns_are_matched():
    m = engine.guess_mapping(COLS)
    for f, col in {"complaint_id": "Acknowledgement No.", "to_account": "Account Number", "hop_sequence": "Layers",
                   "onward_account": "Money transfer TO Account", "onward_amount": "Money transfer TO Amount",
                   "disputed": "Disputed Amount", "action": "Action", "subcategory": "Sub Category of Complaint",
                   "modus": "pmodus_operandi_name"}.items():
        assert m[f] == col, (f, m[f])


def test_ncrp_edges_link_layers_and_each_victim_is_a_separate_sender():
    ds, scores, alias, v = _view()
    assert ds.ncrp
    h = ds.hops
    assert ((h["from_id"] == "M1") & (h["to_id"] == "M2")).sum() == 6      # M1 -> M2 in every complaint
    m1 = scores.set_index("account_id").loc["M1"]
    assert m1["distinct_complaint_count"] == 6
    assert m1["fan_in_unique_count"] == 6                                   # six victims, not one "external source"
    assert "M1" in alias


def test_complaint_loss_counted_once_and_layers_bucketed():
    ds, _, _, v = _view()
    assert abs(ds.complaints["loss"].sum() - sum(50000 + i * 1000 for i in range(6))) < 1
    lc = panels.layer_counts(ds, v)
    assert list(lc["layer"]) == panels.LAYER_NAMES
    assert list(lc["records"]) == [6, 6, 6, 0, 0]


def test_state_spellings_merge_and_channel_gap_is_reported_as_missing():
    ds, _, _, _ = _view()
    assert set(ds.complaints["state"]) == {"Tamil Nadu", "Odisha"}
    assert ds.health["channel_known_pct"] is None


def test_every_one_of_the_115_questions_answers():
    _, _, alias, v = _view()
    ctx = qa_ncrp.Ctx(v, "lakh", False, alias)
    assert sorted(qa_ncrp.Q) == list(range(1, 116))
    assert sum(len(r) for _, _, r in qa_ncrp.GROUPS) == 115
    for n in range(1, 116):
        head, table, note = qa_ncrp.answer(n, ctx)
        assert head and "could not be worked out" not in head, (n, head)


def test_missing_column_is_named_not_guessed():
    df = _ncrp_frame().drop(columns=["pmodus_operandi_name"])
    _, _, alias, v = _view(df)
    head, table, _ = qa_ncrp.answer(81, qa_ncrp.Ctx(v, "lakh", False, alias))
    assert "Modus operandi" in head and "cannot be answered" in head and table is None


def test_account_numbers_are_masked_unless_switched_on():
    _, _, alias, v = _view()
    head, table, _ = qa_ncrp.answer(16, qa_ncrp.Ctx(v, "lakh", False, alias))
    assert "M2" not in head and "M2" not in " ".join(map(str, table.index))
    head, table, _ = qa_ncrp.answer(16, qa_ncrp.Ctx(v, "lakh", True, alias))
    assert "M2" in " ".join(map(str, table.index))


def test_action_and_subcategory_panels():
    ds, _, _, v = _view()
    t, col = panels.subcat_table(v)
    assert col == "subcategory" and t.loc["Grand total", "Complaints"] == 6
    head, _, _ = qa_ncrp.answer(110, qa_ncrp.Ctx(v))
    assert head.startswith("3 records")
