"""THEMIS reads investigator dispositions from the ARGUS Scenario lab.

The Scenario lab writes argus/scenario_lab/dispositions/themis_feed.csv: one
row per reviewed alert with is_true_positive (1 = still suspicious after
review, 0 = innocent explanation), the reason code, who decided, and whether
the alert was a below-the-line (BTL) sample.

This module turns that file into the figures THEMIS tunes with:

  observed yield     true positives / reviewed live alerts, per scenario
                     (the same "yield" as blueprint 5.1, but from decisions,
                     not from planted labels)
  BTL hit rate       true positives / reviewed BTL sample alerts
  tier on yield      THEMIS tier rules with no capture or BTL figure, the way
                     blueprint 5.1 scores a scenario with "no evidence" of
                     planted cases. Dispositions cannot show capture: nobody
                     reviews the mules a rule never alerted on. Capture still
                     needs planted cases or a BTL sample.

It also builds a labels table in THEMIS's own shape (account_id,
is_true_positive, target_scenario, pattern_start), so metrics.score() can run
on dispositions where planted labels are not available.

Run from the themis folder:
    python -m tuning.disposition_feed                       (default path)
    python -m tuning.disposition_feed path\\to\\themis_feed.csv --real-only
Synthetic data only.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

import pandas as pd

from . import metrics

THEMIS_DIR = Path(__file__).resolve().parents[1]
DEFAULT_FEED = THEMIS_DIR.parent / "argus" / "scenario_lab" / "dispositions" / "themis_feed.csv"
REQUIRED = {"scenario_id", "alert_id", "account_id", "is_true_positive", "reason_code", "simulated", "btl_sample"}


def feed_path() -> Path:
    return Path(os.environ.get("THEMIS_DISPOSITIONS") or DEFAULT_FEED)


def _bool(s: pd.Series) -> pd.Series:
    return s.astype(str).str.lower().isin(["true", "1", "yes"])


def load(path: Path | str | None = None, real_only: bool = False) -> pd.DataFrame:
    p = Path(path or feed_path())
    if not p.exists():
        raise FileNotFoundError(f"No disposition feed at {p}. Export it from the Scenario lab (Alert review page) first.")
    df = pd.read_csv(p, dtype={"account_id": str, "alert_id": str})
    missing = REQUIRED - set(df.columns)
    if missing:
        raise ValueError(f"The feed is missing columns: {', '.join(sorted(missing))}")
    df["simulated"] = _bool(df["simulated"])
    df["btl_sample"] = _bool(df["btl_sample"])
    df["is_true_positive"] = df["is_true_positive"].astype(int)
    if not set(df["is_true_positive"].unique()) <= {0, 1}:
        raise ValueError("is_true_positive must be 0 or 1")
    if df["alert_id"].duplicated().any():
        raise ValueError("Each alert should appear once (latest decision). Re-export from the Scenario lab.")
    if real_only:
        df = df[~df["simulated"]]
    return df


def observed(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for sid, g in df.groupby("scenario_id"):
        live, btl = g[~g["btl_sample"]], g[g["btl_sample"]]
        n, tp = len(live), int(live["is_true_positive"].sum())
        y = metrics.pct(tp, n)
        fp = live.loc[live["is_true_positive"] == 0, "reason_code"]
        rows.append(dict(scenario_id=sid, reviewed=n, true_positive=tp, false_positive=n - tp, observed_yield_pct=y,
                         tier_on_yield=metrics.tier(y, None, None), top_fp_reason=(fp.mode().iloc[0] if len(fp) else None),
                         btl_reviewed=len(btl), btl_true_positive=int(btl["is_true_positive"].sum()),
                         btl_hit_rate_pct=metrics.pct(int(btl["is_true_positive"].sum()), len(btl)),
                         simulated_share_pct=metrics.pct(int(g["simulated"].sum()), len(g))))
    return pd.DataFrame(rows)


def labels(df: pd.DataFrame) -> pd.DataFrame:
    """Dispositions in THEMIS's labels shape. Only reviewed accounts appear, so capture from these labels is
    capture among reviewed alerts, not true capture; report it with that caveat or not at all."""
    live = df[~df["btl_sample"]]
    out = pd.DataFrame(dict(account_id=live["account_id"], is_true_positive=live["is_true_positive"],
                            target_scenario=live["scenario_id"],
                            pattern_start=pd.to_datetime(live.get("pattern_start", live.get("alert_time")), errors="coerce")))
    return out.drop_duplicates(["account_id", "target_scenario"]).reset_index(drop=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="THEMIS: scenario yield from investigator dispositions")
    ap.add_argument("path", nargs="?", default=None)
    ap.add_argument("--real-only", action="store_true", help="leave out decisions made by the simulated investigator")
    a = ap.parse_args(argv)
    df = load(a.path, a.real_only)
    tab = observed(df)
    with pd.option_context("display.width", 160, "display.max_columns", 20):
        print(tab.to_string(index=False) if len(tab) else "No reviewed alerts in the feed.")
    if len(df) and df["simulated"].any() and not a.real_only:
        print("\nNote: some decisions come from the simulated investigator (synthetic). Use --real-only to leave them out.")
    print("Capture is not shown: dispositions only cover alerts that fired. Use planted cases or a BTL sample for it.")
    return tab


if __name__ == "__main__":
    main()
