"""ATLAS (THEMIS-Agent Phase 0): build a core-banking SOURCE extract and a
monitoring FEED with planted data-quality defects.

Input : the clean Phase 1 dataset (generator/generate_themis_data.py output).
Output: OUT/source/   accounts.csv, transactions.csv  (what the bank's books hold)
        OUT/feed/     accounts.csv, transactions.csv  (what reaches monitoring;
                      transactions carry ingest_ts)
        OUT/atlas_labels.csv     planted cases on the 12 extra same-day accounts
        OUT/defect_truth.csv     every row each defect touched (ground truth
                                 for the tests; agents never read it)
        OUT/manifest.json

The Phase 1 data itself is never changed. The source adds 12 new-to-bank
accounts opened and used on the same day (6 planted mule-inflow cases, 6
ordinary), because Phase 1 has none and defect D1 needs them.

Synthetic data only. Seeded, so every run gives the same files.

    python atlas/build_feed.py --phase1 data/synthetic --out data/atlas
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 20261213
EXTRA_N = 12
LATE_DAY = None          # picked from the data (busiest day for planted cases in March 2026)
NULL_CP_FROM, NULL_CP_TO = "2026-01-05", "2026-01-26"
DUP_DAY = "2026-05-04"
SHIFT_DAYS = 14          # D7 window starts where a planted cash case starts (picked from the labels)
BAD_CHANNEL_SHARE = 0.03


def _read(phase1: Path):
    acc = pd.read_csv(phase1 / "accounts.csv", parse_dates=["open_date"])
    txn = pd.read_csv(phase1 / "transactions.csv", parse_dates=["ts"])
    lab = pd.read_csv(phase1 / "labels.csv")
    ltx = pd.read_csv(phase1 / "label_txns.csv")
    return acc, txn, lab, ltx


def _extra_accounts(rng, start_id: int, txn_start_id: int):
    """12 NTB accounts opened and used the same day; first 6 are mule inflow."""
    accs, txns, labs = [], [], []
    k = txn_start_id
    open_days = pd.date_range("2026-02-03", "2026-04-10", freq="6D")[:EXTRA_N]
    for i in range(EXTRA_N):
        aid = f"ACC-{start_id + i:04d}"
        od = open_days[i]
        mule = i < 6
        accs.append((aid, "NTB", od, "medium" if mule else "low", float(rng.integers(1500, 2600))))
        rows = []
        t = od + pd.Timedelta(hours=10, minutes=int(rng.integers(0, 50)))
        if mule:
            n_in = int(rng.integers(9, 13))
            total = float(rng.uniform(11000, 16000))
            parts = rng.dirichlet(np.ones(n_in)) * total
            for j, amt in enumerate(parts):
                ts = t + pd.Timedelta(hours=int(j * rng.integers(8, 20)))
                rows.append((ts, round(float(amt), 2), "C", "instant", f"CP-9{start_id + i:03d}{j:02d}"))
            out = total * float(rng.uniform(0.80, 0.92))
            for j in range(4):
                ts = t + pd.Timedelta(days=int(5 + j * 2), hours=14)
                rows.append((ts, round(out / 4, 2), "D", "atm" if j % 2 else "cash", "ATM-NET" if j % 2 else "CASH-BR"))
        else:
            rows.append((t, round(float(rng.uniform(1500, 2500)), 2), "C", "sepa", f"CP-8{start_id + i:03d}00"))
            for j in range(int(rng.integers(6, 12))):
                ts = t + pd.Timedelta(days=int(j * 3), hours=int(rng.integers(1, 9)))
                rows.append((ts, round(float(rng.uniform(15, 140)), 2), "D", "card", f"CP-7{int(rng.integers(0, 999)):03d}"))
        for ts, amt, d, ch, cp in rows:
            txns.append((f"TXN-A{k:06d}", ts, amt, d, ch, cp, aid))
            k += 1
        labs.append((aid, "positive" if mule else "none", int(mule), "MUL" if mule else "", "MUL-B3" if mule else "",
                     "THM-12" if mule else "", "above" if mule else "none",
                     "ATLAS same-day open-and-use account" + (" with mule inflow and cash-out" if mule else "")))
    acc = pd.DataFrame(accs, columns=["account_id", "segment", "open_date", "kyc_risk", "declared_monthly_turnover"])
    txn = pd.DataFrame(txns, columns=["txn_id", "ts", "amount", "direction", "channel", "counterparty_id", "account_id"])
    lab = pd.DataFrame(labs, columns=["account_id", "engineered", "is_true_positive", "typology_code", "behaviour_code",
                                      "target_scenario", "band", "story"])
    return acc, txn, lab


def build(phase1: Path, out: Path) -> dict:
    rng = np.random.default_rng(SEED)
    acc, txn, lab, ltx = _read(phase1)
    x_acc, x_txn, x_lab = _extra_accounts(rng, len(acc) + 1, 1)
    src_acc = pd.concat([acc, x_acc], ignore_index=True)
    src_txn = pd.concat([txn, x_txn], ignore_index=True).sort_values(["ts", "txn_id"]).reset_index(drop=True)

    feed = src_txn.copy()
    feed["ingest_ts"] = (feed["ts"].dt.normalize() + pd.Timedelta(hours=23, minutes=30))
    truth = []

    def mark(defect, table, keys):
        truth.extend((defect, table, k) for k in keys)

    # D1 same-day open-and-use accounts drop out of the feed
    first = src_txn.groupby("account_id")["ts"].min().dt.normalize()
    od = src_acc.set_index("account_id")["open_date"]
    same = first[first == od.reindex(first.index)].index
    d1 = feed["account_id"].isin(same)
    mark("D1", "transactions", feed.loc[d1, "txn_id"])
    feed = feed[~d1]

    # D2 one day arrives four days late: the day in March 2026 holding most planted-case rows
    pos_ids = set(lab.loc[lab["is_true_positive"] == 1, "account_id"])
    pt = src_txn[src_txn["txn_id"].isin(ltx["txn_id"]) & src_txn["account_id"].isin(pos_ids)]
    march = pt[(pt["ts"] >= "2026-03-01") & (pt["ts"] < "2026-04-01")]
    late_day = march["ts"].dt.normalize().value_counts().idxmax()
    d2 = feed["ts"].dt.normalize() == late_day
    feed.loc[d2, "ingest_ts"] = feed.loc[d2, "ingest_ts"] + pd.Timedelta(days=4)
    mark("D2", "transactions", feed.loc[d2, "txn_id"])

    # D3 unmapped channel code on cash rows: all cash rows of two structuring cases plus a random 3%
    str_pos = lab[(lab["typology_code"] == "STR") & (lab["band"] == "above")]["account_id"].sort_values().head(2)
    cash = feed["channel"] == "cash"
    rnd = pd.Series(rng.random(len(feed)) < BAD_CHANNEL_SHARE, index=feed.index)
    d3 = cash & (feed["account_id"].isin(str_pos) | rnd)
    feed.loc[d3, "channel"] = "CSH"
    mark("D3", "transactions", feed.loc[d3, "txn_id"])

    # D4 instant credits lose counterparty for three weeks
    d4 = (feed["channel"] == "instant") & (feed["direction"] == "C") & (feed["ts"] >= NULL_CP_FROM) & (feed["ts"] < NULL_CP_TO)
    feed.loc[d4, "counterparty_id"] = np.nan
    mark("D4", "transactions", feed.loc[d4, "txn_id"])

    # D5 one day's batch loaded twice
    dup = feed[feed["ts"].dt.normalize() == pd.Timestamp(DUP_DAY)].copy()
    dup["ingest_ts"] = dup["ingest_ts"] + pd.Timedelta(minutes=45)
    mark("D5", "transactions", dup["txn_id"])
    feed = pd.concat([feed, dup], ignore_index=True)

    # D7 cash amounts in cents for two weeks
    # window starts on the pattern start of the first above-the-line THM-10 case
    # not already hit by D3, so the break visibly hides something
    c10 = lab[(lab["target_scenario"] == "THM-10") & (lab["band"] == "above") & ~lab["account_id"].isin(str_pos)]
    shift_from = pd.Timestamp(c10.sort_values("account_id")["pattern_start"].iloc[0]).normalize()
    shift_to = shift_from + pd.Timedelta(days=SHIFT_DAYS)
    d7 = (feed["channel"].isin(["cash", "CSH"])) & (feed["ts"] >= shift_from) & (feed["ts"] < shift_to)
    feed.loc[d7, "amount"] = (feed.loc[d7, "amount"] / 100).round(2)
    mark("D7", "transactions", feed.loc[d7, "txn_id"].unique())

    feed = feed.sort_values(["ingest_ts", "ts", "txn_id"]).reset_index(drop=True)

    # D6 one onboarding batch of NTB accounts loses its segment code in the feed.
    # The batch is the fortnight around the opening of the latest planted THM-12 case,
    # so the break visibly hides something.
    feed_acc = src_acc.copy()
    p12 = lab[(lab["target_scenario"] == "THM-12") & (lab["is_true_positive"] == 1)]["account_id"]
    last_open = src_acc.loc[src_acc["account_id"].isin(p12), "open_date"].max()
    missing_from = last_open - pd.Timedelta(days=7)
    missing_to = last_open + pd.Timedelta(days=7)
    d6 = (feed_acc["segment"] == "NTB") & (feed_acc["open_date"] >= missing_from) & (feed_acc["open_date"] <= missing_to)
    feed_acc.loc[d6, "segment"] = np.nan
    mark("D6", "accounts", feed_acc.loc[d6, "account_id"])

    (out / "source").mkdir(parents=True, exist_ok=True)
    (out / "feed").mkdir(parents=True, exist_ok=True)
    src_acc.to_csv(out / "source" / "accounts.csv", index=False, date_format="%Y-%m-%d")
    src_txn.to_csv(out / "source" / "transactions.csv", index=False)
    feed_acc.to_csv(out / "feed" / "accounts.csv", index=False, date_format="%Y-%m-%d")
    feed.to_csv(out / "feed" / "transactions.csv", index=False)
    x_lab.to_csv(out / "atlas_labels.csv", index=False)
    pd.DataFrame(truth, columns=["defect_id", "table_name", "row_key"]).drop_duplicates().to_csv(out / "defect_truth.csv", index=False)

    files = sorted(p for p in out.rglob("*.csv"))
    manifest = {
        "seed": SEED,
        "late_day": str(late_day.date()),
        "decimal_shift_window": [str(shift_from.date()), str(shift_to.date())],
        "missing_segment_window": [str(missing_from.date()), str(missing_to.date())],
        "rows": {"source_txn": len(src_txn), "feed_txn": len(feed), "source_acc": len(src_acc), "extra_accounts": EXTRA_N},
        "sha256": {str(p.relative_to(out)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def main():
    here = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase1", default=str(here / "data" / "synthetic"))
    ap.add_argument("--out", default=str(here / "data" / "atlas"))
    a = ap.parse_args()
    m = build(Path(a.phase1), Path(a.out))
    print(json.dumps({k: m[k] for k in ("late_day", "decimal_shift_window", "missing_segment_window", "rows")}, indent=2))


if __name__ == "__main__":
    main()
