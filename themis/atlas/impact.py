"""ATLAS impact: what would each data break hide from monitoring?

For every failed check (a Finding from profiling.py) it builds a monitoring
view in which ONLY that break is present: the clean source, with the rows or
accounts named in the finding replaced by what the feed actually delivered,
as the monitoring system would see it (rows that missed the daily run are
absent; a blank counterparty becomes one UNKNOWN party). It then runs the
Phase 1 reference measures on the affected accounts, with and without the
break, and counts per scenario:

    lost     alerts that fire on the source but not on the feed
    gained   alerts that fire only because of the break (noise)
    hidden   planted true positives among the lost alerts

Language: a lost alert on a planted case is reported as "raised miss
probability", never as a confirmed miss.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "checks"))
import reference_measures as rm  # noqa: E402

from .profiling import RUN_CUTOFF, Finding  # noqa: E402


def as_monitored(feed_rows: pd.DataFrame) -> pd.DataFrame:
    f = feed_rows[feed_rows["ingest_ts"] <= feed_rows["ts"].dt.normalize() + RUN_CUTOFF].copy()
    blank = f["counterparty_id"].isna() | (f["counterparty_id"].astype(str).str.strip() == "")
    f.loc[blank, "counterparty_id"] = "UNKNOWN"
    return f.drop(columns=["ingest_ts"])


def view_for(finding: Finding, src_acc, src_txn, feed_acc, feed_txn):
    """Return (accounts, transactions, affected_account_ids) with only this break."""
    acc, txn = src_acc, src_txn
    keys = set(finding.keys)
    if finding.key_type == "txn_id":
        rep = feed_txn[feed_txn["txn_id"].isin(keys)]
        txn = pd.concat([src_txn[~src_txn["txn_id"].isin(keys)], as_monitored(rep)], ignore_index=True)
        affected = set(src_txn.loc[src_txn["txn_id"].isin(keys), "account_id"]) | set(rep["account_id"])
    elif finding.key_type == "date":
        days = pd.to_datetime(sorted(keys))
        on_src = src_txn["ts"].dt.normalize().isin(days)
        rep = feed_txn[feed_txn["ts"].dt.normalize().isin(days)]
        txn = pd.concat([src_txn[~on_src], as_monitored(rep)], ignore_index=True)
        affected = set(src_txn.loc[on_src, "account_id"]) | set(rep["account_id"])
    elif finding.field == "account_id":
        txn = src_txn[~src_txn["account_id"].isin(keys)]
        affected = keys
    else:  # account attribute (segment, open_date)
        acc = src_acc.copy()
        fa = feed_acc.set_index("account_id")
        sel = acc["account_id"].isin(keys)
        acc.loc[sel, finding.field] = acc.loc[sel, "account_id"].map(fa[finding.field])
        affected = keys
    return acc, txn.sort_values("ts").reset_index(drop=True), affected


def _zones(rulebook, acc, txn, accounts):
    a = acc[acc["account_id"].isin(accounts)]
    t = txn[txn["account_id"].isin(accounts)]
    m = rm.measures(rulebook, t, a)
    return m.set_index(["scenario_id", "account_id"])["zone"]


def impact_of(finding: Finding, rulebook, labels, src_acc, src_txn, feed_acc, feed_txn) -> pd.DataFrame:
    rm.DATA_START = src_txn["ts"].min().normalize()
    acc_v, txn_v, affected = view_for(finding, src_acc, src_txn, feed_acc, feed_txn)
    before = _zones(rulebook, src_acc, src_txn, affected)
    after = _zones(rulebook, acc_v, txn_v, affected)
    z = pd.concat([before.rename("before"), after.rename("after")], axis=1).fillna("out_of_scope").reset_index()
    pos = set(labels.loc[labels["is_true_positive"] == 1, "account_id"])
    z["planted"] = z["account_id"].isin(pos)
    rows = []
    for s, g in z.groupby("scenario_id"):
        fb, fa = g["before"] == "fires", g["after"] == "fires"
        lost, gained = g[fb & ~fa], g[~fb & fa]
        rows.append(dict(finding_id=finding.finding_id, cde_id=finding.cde_id, scenario_id=s,
                         alerts_before=int(fb.sum()), alerts_after=int(fa.sum()),
                         lost=len(lost), gained=len(gained), hidden_planted=int(lost["planted"].sum()),
                         hidden_accounts=";".join(sorted(lost.loc[lost["planted"], "account_id"]))))
    out = pd.DataFrame(rows)
    out["affected_accounts"] = len(affected)
    return out


def load_labels(phase1_dir: Path, atlas_dir: Path) -> pd.DataFrame:
    a = pd.read_csv(phase1_dir / "labels.csv")[["account_id", "is_true_positive", "typology_code"]]
    b = pd.read_csv(atlas_dir / "atlas_labels.csv")[["account_id", "is_true_positive", "typology_code"]]
    return pd.concat([a, b], ignore_index=True)
