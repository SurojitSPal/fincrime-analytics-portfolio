"""ATLAS profiling: data-quality checks on the monitoring feed, in code.

Every check belongs to a critical data element (config/critical_data_elements.csv)
and compares the feed with the source extract or with the reference codes.
No language model is involved: numbers in ATLAS come from here.

Returns one row per check (measured %, threshold %, PASS/FAIL) and, for each
failed check, a finding with the exact keys that failed (transaction IDs,
account IDs or dates), so the Impact agent can test what the break hides.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
RUN_CUTOFF = pd.Timedelta(days=1, hours=6)   # daily run at 06:00 the next day


@dataclass
class Finding:
    finding_id: str
    cde_id: str
    dimension: str
    field: str
    key_type: str                 # txn_id | account_id | date
    keys: list = field(default_factory=list)
    measured_pct: float = 100.0
    threshold_pct: float = 100.0
    note: str = ""


def load_inputs(atlas_dir: Path):
    src_acc = pd.read_csv(atlas_dir / "source" / "accounts.csv", parse_dates=["open_date"])
    src_txn = pd.read_csv(atlas_dir / "source" / "transactions.csv", parse_dates=["ts"])
    feed_acc = pd.read_csv(atlas_dir / "feed" / "accounts.csv", parse_dates=["open_date"])
    feed_txn = pd.read_csv(atlas_dir / "feed" / "transactions.csv", parse_dates=["ts", "ingest_ts"])
    return src_acc, src_txn, feed_acc, feed_txn


def load_config():
    cde = pd.read_csv(HERE / "config" / "critical_data_elements.csv")
    ref = pd.read_csv(HERE / "config" / "reference_codes.csv")
    return cde, ref


def _pct(bad: int, total: int) -> float:
    return round(100.0 * (1 - bad / total), 3) if total else 100.0


def run_checks(src_acc, src_txn, feed_acc, feed_txn, cde=None, ref=None):
    if cde is None or ref is None:
        cde, ref = load_config()
    thr = dict(zip(cde["cde_id"], cde["threshold_pct"]))
    codes = {f: set(g["code"]) for f, g in ref.groupby("field")}
    n = len(feed_txn)
    results, findings = [], []

    day = feed_txn["ts"].dt.normalize()
    per_day = day.value_counts()

    def record(cde_id, dim, fld, key_type, keys, total, note="", rows=None):
        """rows: boolean mask over feed_txn for transaction-level checks. Those are
        judged per daily batch as well as overall, because a break confined to a
        few days barely moves the overall rate (the Metro Bank lesson)."""
        keys = sorted(set(map(str, keys)))
        m = _pct(len(keys), total)
        worst, worst_day = m, ""
        if rows is not None and rows.any():
            bad = day[rows].value_counts().reindex(per_day.index, fill_value=0)
            daily = 100.0 * (1 - bad / per_day)
            worst, worst_day = round(float(daily.min()), 3), daily.idxmin().date().isoformat()
        status = "PASS" if min(m, worst) >= thr[cde_id] else "FAIL"
        results.append(dict(cde_id=cde_id, dimension=dim, field=fld, measured_pct=m, worst_day_pct=worst,
                            worst_day=worst_day, threshold_pct=thr[cde_id], failing=len(keys), population=total,
                            status=status))
        if status == "FAIL":
            findings.append(Finding(f"F-{cde_id[4:]}", cde_id, dim, fld, key_type, keys, min(m, worst), thr[cde_id], note))

    # CDE-01 uniqueness of txn_id
    mask = feed_txn["txn_id"].duplicated(keep="first")
    record("CDE-01", "uniqueness", "txn_id", "txn_id", feed_txn.loc[mask, "txn_id"], n,
           "transaction IDs loaded more than once", mask)

    # CDE-02 every source account with activity has activity in the feed
    src_active = set(src_txn["account_id"])
    missing = src_active - set(feed_txn["account_id"])
    record("CDE-02", "completeness", "account_id", "account_id", missing, len(src_active),
           "accounts with activity at source and none in the feed")

    # CDE-03 feed transactions point to known accounts
    mask = ~feed_txn["account_id"].isin(feed_acc["account_id"])
    record("CDE-03", "validity", "account_id", "txn_id", feed_txn.loc[mask, "txn_id"], n, "", mask)

    # CDE-04 amount matches source, transaction by transaction
    first = feed_txn.drop_duplicates("txn_id")[["txn_id", "amount"]]
    j = first.merge(src_txn[["txn_id", "amount"]], on="txn_id", suffixes=("_feed", "_src"))
    off = j.loc[(j["amount_feed"] - j["amount_src"]).abs() > 0.005, "txn_id"]
    record("CDE-04", "validity", "amount", "txn_id", off, len(j), "amounts differ from source",
           feed_txn["txn_id"].isin(off))

    # CDE-05 channel code in reference list
    mask = ~feed_txn["channel"].isin(codes["channel"])
    record("CDE-05", "validity", "channel", "txn_id", feed_txn.loc[mask, "txn_id"], n,
           "channel codes not in the reference list", mask)

    # CDE-06 counterparty filled
    mask = feed_txn["counterparty_id"].isna() | (feed_txn["counterparty_id"].astype(str).str.strip() == "")
    record("CDE-06", "completeness", "counterparty_id", "txn_id", feed_txn.loc[mask, "txn_id"], n, "blank counterparty", mask)

    # CDE-07 timeliness: arrives before the next morning's run
    mask = feed_txn["ingest_ts"] > feed_txn["ts"].dt.normalize() + RUN_CUTOFF
    record("CDE-07", "timeliness", "ingest_ts", "txn_id", feed_txn.loc[mask, "txn_id"], n, "rows that missed the daily run", mask)

    # CDE-08 daily row counts reconcile
    sc = src_txn["ts"].dt.normalize().value_counts()
    fc = feed_txn["ts"].dt.normalize().value_counts().reindex(sc.index, fill_value=0)
    bad_days = [d.date().isoformat() for d in sc.index[(sc != fc).values]]
    record("CDE-08", "reconciliation", "row_count", "date", bad_days, len(sc), "days whose feed row count differs from source")

    # CDE-09 / CDE-10 segment completeness and validity
    seg_null = feed_acc.loc[feed_acc["segment"].isna(), "account_id"]
    record("CDE-09", "completeness", "segment", "account_id", seg_null, len(feed_acc), "accounts with no segment")
    seg_bad = feed_acc.loc[feed_acc["segment"].notna() & ~feed_acc["segment"].isin(codes["segment"]), "account_id"]
    record("CDE-10", "validity", "segment", "account_id", seg_bad, len(feed_acc))

    # CDE-11 open date filled
    no_od = feed_acc.loc[feed_acc["open_date"].isna(), "account_id"]
    record("CDE-11", "completeness", "open_date", "account_id", no_od, len(feed_acc))

    return pd.DataFrame(results), findings
