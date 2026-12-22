"""Build the screening sandbox from the list snapshot.

Run from argus/screening (after fetch_lists.py):   python build_screening.py
Writes:
- data/customers.csv         synthetic customers (SYN-C00001 ...), checked by the synthetic-only guard
- data/answer_key.csv        which customers are true matches, and to which list entry (hidden in the app until you decide)
- data/screening_pairs.csv   every customer / list-entry pair scoring at or above the floor (default 70), plus the true
                             pair of every true-match customer even if it scored lower or blocking missed it
- data/build_log.json        when, how many, how long, and the settings used
It reads only data/watchlist.csv.gz (public lists) and its own synthetic customers. It never reads an uploaded file.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import customers as C  # noqa: E402
import matcher as M  # noqa: E402

DATA = HERE / "data"
WATCHLIST = DATA / "watchlist.csv.gz"
PAIR_COLS = ["customer_id", "list", "list_ref", "matched_name", "matched_kind", "score", "word_score", "whole_score",
             "dob_check", "score_with_dob", "found_by_blocking"]


def load_watchlist(path: Path = WATCHLIST) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def screen(customers: pd.DataFrame, answer: pd.DataFrame, watch: pd.DataFrame, settings: dict) -> pd.DataFrame:
    C.assert_synthetic(customers)
    norm = M.Normaliser(settings)
    idx = M.ListIndex.build(watch, norm, settings.get("skip_weak_aliases", True))
    entries = {k: g.to_dict("records") for k, g in watch.groupby(["list", "list_ref"])}
    truth = answer.set_index("customer_id")
    rows = []
    for c in customers.itertuples(index=False):
        hits = M.screen_one(c.full_name, c.party_type, c.dob, idx, norm, settings)
        for h in hits:
            rows.append({"customer_id": c.customer_id, **h, "found_by_blocking": True})
        t = truth.loc[c.customer_id]
        if t["truth"] == "match":
            if not any(h["list"] == t["true_list"] and h["list_ref"] == str(t["true_ref"]) for h in hits):
                ent = entries.get((t["true_list"], str(t["true_ref"])), [])
                s = M.score_against_entry(c.full_name, c.party_type, c.dob, ent, norm, settings)
                found = bool(idx.candidates(norm.tokens(c.full_name, c.party_type)) &
                             {i for i, r in enumerate(idx.rows) if r["list"] == t["true_list"]
                              and str(r["list_ref"]) == str(t["true_ref"])})
                rows.append({"customer_id": c.customer_id, "list": t["true_list"], "list_ref": str(t["true_ref"]), **s,
                             "found_by_blocking": found})
    return pd.DataFrame(rows, columns=PAIR_COLS)


def main(seed: int = 2026) -> int:
    if not WATCHLIST.exists():
        print("No list snapshot yet. Run:  python fetch_lists.py")
        return 1
    t0 = time.time()
    settings = M.load_settings()
    watch = load_watchlist()
    customers, answer = C.build(watch, seed=seed)
    pairs = screen(customers, answer, watch, settings)
    DATA.mkdir(exist_ok=True)
    customers.to_csv(DATA / "customers.csv", index=False)
    answer.to_csv(DATA / "answer_key.csv", index=False)
    pairs.to_csv(DATA / "screening_pairs.csv", index=False)
    log = {"built_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "seed": seed,
           "customers": len(customers), "true_matches": int((answer["truth"] == "match").sum()),
           "pairs_at_or_above_floor": int((pairs["score"] >= settings["floor"]).sum()),
           "list_names": len(watch), "lists": watch.groupby("list").size().to_dict(),
           "seconds": round(time.time() - t0, 1), "settings": {k: settings[k] for k in ("threshold", "floor",
                                                                                         "use_dob_check", "dob_mismatch_penalty", "skip_weak_aliases")}}
    (DATA / "build_log.json").write_text(json.dumps(log, indent=2), encoding="utf-8")
    print(json.dumps(log, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
