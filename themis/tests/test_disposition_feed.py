"""THEMIS reads investigator decisions exported by the ARGUS Scenario lab (fictional data only).

Run from the themis folder:  python -m pytest tests/test_disposition_feed.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tuning import disposition_feed as F  # noqa: E402


def _feed(tmp_path, rows):
    cols = ["scenario_id", "alert_id", "account_id", "segment", "alert_time", "is_true_positive", "reason_code",
            "btl_sample", "simulated", "actor", "decided_at", "target_scenario", "pattern_start"]
    df = pd.DataFrame(rows)
    for c in cols:
        if c not in df:
            df[c] = None
    p = tmp_path / "themis_feed.csv"
    df[cols].to_csv(p, index=False)
    return p


def _row(i, sid="S1", tp=1, btl=False, sim=False):
    return dict(scenario_id=sid, alert_id=f"AL-{i:04d}", account_id=f"ACC{i:06d}", segment="salaried",
                alert_time="2026-01-05 10:00", is_true_positive=tp, reason_code="TP_MULE_PATTERN" if tp else "FP_FAMILY",
                btl_sample=btl, simulated=sim, actor="sim:investigator" if sim else "Tester", decided_at="2026-12-15",
                target_scenario=sid, pattern_start="2026-01-05 10:00")


def test_observed_yield_and_tier(tmp_path):
    rows = [_row(i, tp=1) for i in range(3)] + [_row(10 + i, tp=0) for i in range(7)]
    obs = F.observed(F.load(_feed(tmp_path, rows))).set_index("scenario_id")
    assert obs.loc["S1", "reviewed"] == 10
    assert obs.loc["S1", "observed_yield_pct"] == 30.0
    assert obs.loc["S1", "tier_on_yield"] == "Green"


def test_btl_rows_kept_apart_and_real_only(tmp_path):
    rows = [_row(1, tp=1), _row(2, tp=0, sim=True), _row(3, tp=1, btl=True)]
    df = F.load(_feed(tmp_path, rows))
    obs = F.observed(df).set_index("scenario_id")
    assert obs.loc["S1", "reviewed"] == 2            # BTL sample is not part of the alert yield
    assert obs.loc["S1", "btl_reviewed"] == 1
    assert len(F.load(_feed(tmp_path, rows), real_only=True)) == 2


def test_labels_shape(tmp_path):
    lab = F.labels(F.load(_feed(tmp_path, [_row(1), _row(2, tp=0)])))
    assert {"account_id", "is_true_positive", "target_scenario", "pattern_start"} <= set(lab.columns)


def test_bad_feed_is_refused(tmp_path):
    p = tmp_path / "bad.csv"
    pd.DataFrame({"x": [1]}).to_csv(p, index=False)
    with pytest.raises(ValueError):
        F.load(p)
