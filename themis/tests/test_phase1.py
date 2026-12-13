"""THEMIS Phase 1 tests. Synthetic data only.

    python -m pytest tests -q

The database test runs only when THEMIS_TEST_DB=1 and load/.env (or the
environment) points at a database whose name contains "themis".
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "generator"))
sys.path.insert(0, str(ROOT / "checks"))
sys.path.insert(0, str(ROOT / "load"))

import generate_themis_data as G  # noqa: E402
import reference_measures as R  # noqa: E402
from check_phase1_db import REQUIRED, EXPECTED_GAPS  # noqa: E402


@pytest.fixture(scope="session")
def data(tmp_path_factory):
    out = tmp_path_factory.mktemp("synthetic")
    manifest = G.generate(out)
    acc = pd.read_csv(out / "accounts.csv", parse_dates=["open_date"])
    txn = pd.read_csv(out / "transactions.csv", parse_dates=["ts"])
    lab = pd.read_csv(out / "labels.csv")
    rb = pd.read_csv(ROOT / "config" / "rulebook_v1.csv")
    return {"dir": out, "manifest": manifest, "acc": acc, "txn": txn, "lab": lab, "rb": rb}


@pytest.fixture(scope="session")
def meas(data):
    m = R.measures(data["rb"], data["txn"], data["acc"])
    return m.merge(data["acc"][["account_id", "segment"]], on="account_id").merge(
        data["lab"][["account_id", "engineered", "band", "target_scenario", "behaviour_code", "is_true_positive"]],
        on="account_id", suffixes=("", "_label"))


# ------------------------------------------------------------ rulebook
def test_rulebook_is_complete_and_consistent():
    rb = pd.read_csv(ROOT / "config" / "rulebook_v1.csv")
    tax = pd.read_csv(ROOT / "config" / "typology_taxonomy.csv")
    assert 10 <= len(rb) <= 15
    assert rb["scenario_id"].is_unique
    assert rb["scenario_id"].str.fullmatch(r"THM-\d{2}").all()
    assert set(rb["logic_template"]) <= set(REQUIRED)
    for r in rb.itertuples():
        for p in REQUIRED[r.logic_template]:
            assert pd.notna(getattr(r, p)), f"{r.scenario_id} missing {p}"
        assert pd.notna(getattr(r, r.primary_param)), r.scenario_id
    assert set(rb["typology_code"]) == {"STR", "RPM", "MUL", "DOR", "THG"}  # blueprint decision 1
    assert set(rb["behaviour_code"]) <= set(tax["behaviour_code"])
    assert set(tax["behaviour_code"]) - set(rb["behaviour_code"]) == EXPECTED_GAPS


def test_injection_plan_targets_real_scenarios():
    plan = pd.read_csv(ROOT / "config" / "injection_plan.csv", keep_default_na=False)
    rb = pd.read_csv(ROOT / "config" / "rulebook_v1.csv")
    targets = set(plan.loc[plan["target_scenario"] != "", "target_scenario"])
    assert targets <= set(rb["scenario_id"])
    assert set(plan.loc[plan["band"] == "gap", "behaviour_code"]) == EXPECTED_GAPS
    assert set(plan["band"]) <= {"above", "btl", "gap"}


# ------------------------------------------------------------ generator
def test_generator_is_deterministic(data, tmp_path):
    again = G.generate(tmp_path)
    assert again["sha256"] == data["manifest"]["sha256"]


def test_files_have_expected_shape(data):
    acc, txn, lab = data["acc"], data["txn"], data["lab"]
    assert 500 <= len(acc) <= 1000 and acc["account_id"].is_unique
    assert len(lab) == len(acc)
    assert txn["txn_id"].is_unique and (txn["amount"] > 0).all()
    assert set(txn["direction"]) == {"C", "D"}
    assert set(txn["channel"]) <= {"cash", "atm", "card", "sepa", "instant"}
    assert txn["ts"].min() >= pd.Timestamp("2025-07-01") and txn["ts"].max() < pd.Timestamp("2026-07-01")
    opened = txn.merge(acc, on="account_id")
    assert (opened["ts"].dt.normalize() >= opened["open_date"]).all()
    seg = pd.read_csv(ROOT / "config" / "segments.csv").set_index("segment_code")["share_pct"]
    got = acc["segment"].value_counts(normalize=True) * 100
    for s, share in seg.items():
        assert abs(got[s] - share) <= 1.0, s


def test_label_prevalence_and_typologies(data):
    lab = data["lab"]
    assert 0.05 <= lab["is_true_positive"].mean() <= 0.12
    per = lab[lab["is_true_positive"] == 1]["typology_code"].value_counts()
    assert set(per.index) == {"STR", "RPM", "MUL", "DOR", "THG"} and per.min() >= 8


# ------------------------------------------------------------ the data has the shape the design needs
def test_every_planted_case_lands_where_planned(meas):
    e = meas[meas["target_scenario"] == meas["scenario_id"]]
    ok = ((e["band"] == "above") & (e["zone"] == "fires")) | ((e["band"] == "btl") & (e["zone"] == "btl_band"))
    bad = e.loc[~ok, ["account_id", "scenario_id", "band", "ratio"]]
    assert bad.empty, bad.to_string()
    assert len(e) >= 150


def test_planted_gaps_escape_their_own_typology(meas):
    gap = meas[meas["behaviour_code"].isin(EXPECTED_GAPS)]
    rb = pd.read_csv(ROOT / "config" / "rulebook_v1.csv").set_index("scenario_id")["typology_code"]
    gap = gap.assign(sc_typ=gap["scenario_id"].map(rb))
    own = gap[(gap["sc_typ"] == gap["behaviour_code"].str[:3]) & (gap["zone"] == "fires")]
    assert own.empty, own.to_string()


def test_planted_overlaps_exist(meas):
    fires = meas[meas["zone"] == "fires"].groupby("scenario_id")["account_id"].apply(set)
    assert len(fires["THM-04"] & fires["THM-03"]) / len(fires["THM-04"]) >= 0.8   # high-value pass-through
    assert len(fires["THM-06"] & fires["THM-05"]) >= 2                              # fan-in pair


def test_below_the_line_band_has_signal(meas):
    for sc in ["THM-01", "THM-02", "THM-03", "THM-05", "THM-07", "THM-09"]:
        band = meas[(meas["scenario_id"] == sc) & (meas["zone"] == "btl_band")]
        assert len(band) >= 5, sc
        assert band["is_true_positive"].sum() >= 2, sc       # some real cases hide there
        assert (band["is_true_positive"] == 0).sum() >= 2, sc  # and some genuine customers


def test_one_global_threshold_misfits_segments(meas):
    f = meas[meas["scenario_id"] == "THM-05"]
    rate = f.groupby("segment")["zone"].apply(lambda z: (z == "fires").mean())
    assert rate["SME"] > 5 * rate["RET"]                     # over-fires on SME
    ntb_pos = f[(f["segment"] == "NTB") & (f["is_true_positive"] == 1) & (f["target_scenario"] == "THM-05")]
    assert (ntb_pos["zone"] == "btl_band").all() and len(ntb_pos) >= 5   # under-fires on new-to-bank


# ------------------------------------------------------------ privacy
FORBIDDEN = ["I" + "OB", "Indian " + "Overseas", "NC" + "RP", "Clari" + "5", "FR" + "MC", "SCN " + "3", "INR", "₹"]


def test_no_real_institution_terms_in_themis_files(data):
    me = Path(__file__).resolve()
    hits = []
    paths = [p for p in ROOT.rglob("*") if p.is_file() and p != me and "__pycache__" not in p.parts
             and p.suffix in {".py", ".csv", ".sql", ".md", ".txt", ".example", ".json"}]
    paths += [p for p in Path(data["dir"]).glob("*") if p.is_file()]
    for p in paths:
        text = p.read_text(encoding="utf-8", errors="ignore")
        for word in FORBIDDEN:
            if word in text:
                hits.append(f"{p.name}: {word}")
    assert not hits, hits


# ------------------------------------------------------------ database (optional)
@pytest.mark.skipif(os.environ.get("THEMIS_TEST_DB") != "1", reason="set THEMIS_TEST_DB=1 to load into PostgreSQL")
def test_load_into_postgres(data):
    from load_phase1 import connect, load, read_env
    conn = connect(read_env())
    run_id, results = load(Path(data["dir"]), conn, "pytest")
    assert not [r for r in results if r["result"] == "FAIL"]
    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM transactions")
    assert cur.fetchone()[0] == data["manifest"]["rows"]["transactions.csv"]
    conn.close()


def test_loader_refuses_a_non_themis_database():
    from load_phase1 import connect
    with pytest.raises(SystemExit):
        connect({"DB_NAME": "argus", "DB_USER": "x"})
