"""Phase 2 rule engine tests. Synthetic data only.

    python -m pytest tests/test_phase2_engine.py -q
    THEMIS_TEST_DB=1 python -m pytest tests/test_phase2_engine.py -q   # also the SQL engine (needs load/.env)

The SQL engine must give the same alerts and measures as the Python reference
for every scenario and account, in the tuning, held-out and full periods.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "generator"))

import generate_themis_data as G  # noqa: E402
from engine import rule_engine as E  # noqa: E402


@pytest.fixture(scope="session")
def ddir(tmp_path_factory):
    d = tmp_path_factory.mktemp("synthetic")
    G.generate(d)
    return d


@pytest.fixture(scope="session")
def ref(ddir):
    return E.ReferenceEngine.from_dir(ddir)


@pytest.fixture(scope="session")
def rb():
    return pd.read_csv(ROOT / "config" / "rulebook_v1.csv")


def test_periods_do_not_overlap():
    assert E.TUNING[1] == E.HELD_OUT[0] and E.FULL == (E.TUNING[0], E.HELD_OUT[1])


def test_alerts_are_anchored_in_the_period(ref, rb):
    """Each period reads history from the start of the data (lookback) but only alerts anchored in it.
    So the held-out months alert, and dormancy scenarios fire there too."""
    t, h = ref.measures(rb, E.TUNING), ref.measures(rb, E.HELD_OUT)
    for df in (t, h):
        assert set(df["zone"]) <= {"fires", "btl_band", "below"}
    assert (t["zone"] == "fires").sum() > (h["zone"] == "fires").sum() > 0
    dorm = rb.loc[rb["logic_template"].str.startswith("DORMANT"), "scenario_id"]
    assert (h[h["scenario_id"].isin(dorm)]["zone"] == "fires").any(), "lookback lets dormancy fire in held-out months"


def test_segment_threshold_moves_only_that_segment(ref, rb, ddir):
    acc = pd.read_csv(ddir / "accounts.csv")
    seg = acc.set_index("account_id")["segment"]
    rb2 = E.apply_overrides(rb, {"THM-05": {"segment_thresholds": json.dumps({"SME": 1e12})}})
    a = ref.measures(rb, E.TUNING)
    b = ref.measures(rb2, E.TUNING)
    fa = a[(a["scenario_id"] == "THM-05") & (a["zone"] == "fires")]
    fb = b[(b["scenario_id"] == "THM-05") & (b["zone"] == "fires")]
    assert (fb["account_id"].map(seg) == "SME").sum() == 0
    assert set(fa.loc[fa["account_id"].map(seg) != "SME", "account_id"]) == set(fb["account_id"])


def test_production_run_refuses_overrides():
    eng = E.SqlEngine.__new__(E.SqlEngine)
    with pytest.raises(Exception, match="staging only"):
        eng.run(rulebook=None, period=E.TUNING, overrides={"THM-01": {"amount_threshold": 1}}, mode="production")


@pytest.mark.skipif(os.environ.get("THEMIS_TEST_DB") != "1", reason="set THEMIS_TEST_DB=1 to run the SQL engine")
@pytest.mark.parametrize("period", [E.TUNING, E.HELD_OUT, E.FULL])
def test_sql_engine_matches_reference(ref, period):
    sys.path.insert(0, str(ROOT / "load"))
    from load_phase1 import connect, read_env
    sql = E.SqlEngine(connect(read_env()))
    rbk = sql.rulebook()
    _, s = sql.run(rulebook=rbk, period=period, mode="staging", run_by="pytest", note="reconcile")
    r = ref.measures(rbk, period)
    assert E.reconcile(s, r).empty
