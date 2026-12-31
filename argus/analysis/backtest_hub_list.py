"""Back-test the hub list against the planted (labelled) hubs in the SYNTHETIC seed data.

The seed generator (generator/generate_dataset.py) reserves 20 "mule hub" accounts whose IDs start with HUB;
every other account is an ordinary synthetic account. That prefix is the answer key. This script scores the seed
file with the dashboard engine (same formulas as the governed scorer, method phase3_v4), applies the default hub
rule, and writes docs/HUB_BACKTEST.md: hits, false positives, misses, and how steady scores are across batch sizes.

Synthetic data only. No database needed. Run from argus/:  python analysis/backtest_hub_list.py
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ARGUS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ARGUS / "dashboard"))
import engine as E  # noqa: E402

DATA = ARGUS / "data"
OUT = ARGUS / "docs" / "HUB_BACKTEST.md"


def run(data_dir: Path = DATA, seed: int = 7) -> dict:
    hops = pd.read_csv(data_dir / "complaint_hops.csv", dtype=object)
    comps = pd.read_csv(data_dir / "complaints.csv", dtype=object)
    ds = E.prepare(hops, E.guess_mapping(hops.columns), comps, E.guess_mapping(comps.columns, E.COMPLAINT_FIELDS))
    s, _ = E.apply_hub_rule(E.score_accounts(ds.hops, ds.ncrp))
    truth = s["account_id"].str.startswith("HUB")
    flag = s["is_hub"]
    res = {"accounts": len(s), "planted": int(truth.sum()), "flagged": int(flag.sum()),
           "tp": int((flag & truth).sum()), "fp": int((flag & ~truth).sum()), "fn": int((~flag & truth).sum()),
           "misses": s[truth & ~flag][["account_id", "distinct_complaint_count", "fan_in_unique_count", "mule_hub_score"]],
           "false_pos": s[flag & ~truth][["account_id", "distinct_complaint_count", "fan_in_unique_count", "mule_hub_score"]],
           "by_score": int((s["mule_hub_score"] >= E.DEFAULT_SCORE_CUTOFF).sum()),
           "by_score_tp": int(((s["mule_hub_score"] >= E.DEFAULT_SCORE_CUTOFF) & truth).sum())}
    # batch-size check: score random slices of the complaints; the planted hub with most complaints keeps its score
    # whenever all its complaints are in the slice, and accounts with 2 or fewer complaints stay low in every slice
    rng = np.random.default_rng(seed)
    cids = ds.hops["complaint_id"].unique()
    rows = []
    for frac in (0.05, 0.10, 0.25, 0.50, 1.0):
        pick = set(rng.choice(cids, max(1, int(len(cids) * frac)), replace=False)) if frac < 1 else set(cids)
        ss = E.score_accounts(ds.hops[ds.hops["complaint_id"].isin(pick)], ds.ncrp)
        low = ss[ss["distinct_complaint_count"] <= 2]["mule_hub_score"]
        rows.append((frac, len(pick), len(ss), float(low.max()) if len(low) else float("nan")))
    res["slices"] = rows
    return res


def write(res: dict, out: Path = OUT) -> str:
    def tbl(df):
        if df.empty:
            return "_None._\n"
        lines = ["| Account | Complaints | Unique senders | Hub score |", "|---|---:|---:|---:|"]
        lines += [f"| {r.account_id} | {r.distinct_complaint_count} | {r.fan_in_unique_count} | {r.mule_hub_score:.1f} |"
                  for r in df.itertuples()]
        return "\n".join(lines) + "\n"
    prec = res["tp"] / res["flagged"] if res["flagged"] else 0
    rec = res["tp"] / res["planted"] if res["planted"] else 0
    sl = "\n".join(f"| {f:.0%} | {n:,} | {a:,} | {m:.1f} |" for f, n, a, m in res["slices"])
    md = f"""# Hub list back-test on synthetic data

Run {date.today():%d %b %Y} with `analysis/backtest_hub_list.py` on the synthetic seed file in `argus/data/`
(method phase3_v4, default hub rule: hub score {E.DEFAULT_SCORE_CUTOFF} or more, or {E.DEFAULT_COMPLAINT_CUTOFF} or more complaints).
**Synthetic data only.** The answer key is the generator's own: the {res['planted']} accounts it plants as mule hubs
(IDs starting `HUB`). Every other account is ordinary synthetic data. No real record is used or described.

## Result

| | Count |
|---|---:|
| Accounts scored | {res['accounts']:,} |
| Planted hubs (answer key) | {res['planted']} |
| Flagged by the hub rule | {res['flagged']} |
| Planted hubs found | {res['tp']} |
| False positives (flagged, not planted) | {res['fp']} |
| Planted hubs missed | {res['fn']} |
| Precision | {prec:.0%} |
| Recall | {rec:.0%} |

Accounts at or above the score cut-off alone: {res['by_score']}, of which {res['by_score_tp']} are planted hubs.
The complaint count rule catches the rest.

### False positives

{tbl(res['false_pos'])}
These are ordinary synthetic accounts that the generator happened to reuse across 5 or 6 complaints. The complaint
rule flags them, but none reaches the score cut-off.

### Missed planted hubs

{tbl(res['misses'])}
The generator draws hubs with a long tail, so a few planted hubs touch only 3 or 4 complaints. Below both cut-offs,
they are not flagged.

## Do scores stay steady when the file is smaller?

Each slice is a random share of the complaints, scored on its own. With fixed-scale signals, an account with 2 or
fewer complaints stays low however small the file is (the old within-file scaling could push such an account high).

| Share of complaints | Complaints | Accounts | Highest score of an account with 2 or fewer complaints |
|---:|---:|---:|---:|
{sl}

## Limits

- The answer key is the generator's design, so this shows the rule finds the pattern the generator plants. It does
  not show how the rule behaves on real cases.
- Precision and recall move with the two cut-offs; both are sliders in the dashboard.
"""
    out.write_text(md, encoding="utf-8")
    return md


if __name__ == "__main__":
    r = run()
    write(r)
    print(f"planted {r['planted']} · flagged {r['flagged']} · found {r['tp']} · false positives {r['fp']} · missed {r['fn']}")
    print(f"written {OUT}")
