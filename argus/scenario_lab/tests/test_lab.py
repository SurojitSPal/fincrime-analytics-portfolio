"""Tests for the ARGUS Scenario lab. Run from the scenario_lab folder:  python -m pytest tests -q

Everything here uses fictional data built by generator.py.
"""
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

import pandas as pd
import pytest

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))

import generator as G  # noqa: E402
import integrations as I  # noqa: E402
import lab as L  # noqa: E402
import rules as R  # noqa: E402
import spec as SP  # noqa: E402
import versions as V  # noqa: E402
from typologies import TYPOLOGIES  # noqa: E402

SMALL = dict(n_genuine=500, mules_per_typology=10, lookalikes_per_typology=10, difficulty="Realistic", seed=5)


@pytest.fixture(scope="module")
def lab():
    return L.Lab(G.generate(**SMALL), R.load_config())


@pytest.fixture(autouse=True)
def isolated_store(tmp_path, monkeypatch):
    monkeypatch.setenv("SCENARIO_LAB_VERSIONS", str(tmp_path / "versions.json"))
    monkeypatch.setenv("SCENARIO_LAB_OUTBOX", str(tmp_path / "outbox"))
    monkeypatch.setenv("SCENARIO_LAB_DISPOSITIONS", str(tmp_path / "dispositions" / "dispositions.jsonl"))
    monkeypatch.setenv("SCENARIO_LAB_STR_DRAFTS", str(tmp_path / "str_drafts"))
    monkeypatch.setenv("AEGIS_HOME", str(tmp_path / "aegis_data"))


# ------------------------------------------------------------------ generator
def test_same_seed_same_data():
    a, b = G.generate(**SMALL), G.generate(**SMALL)
    pd.testing.assert_frame_equal(a.txns, b.txns)
    c = G.generate(**dict(SMALL, seed=6))
    assert not a.txns["amount"].equals(c.txns["amount"])


def test_answer_key_counts(lab):
    ds = lab.ds
    assert set(ds.answer["typology"]) == set(TYPOLOGIES)
    assert (ds.answer.groupby("typology").size() == SMALL["mules_per_typology"]).all()
    assert (ds.accounts["role"] == "genuine").sum() == SMALL["n_genuine"]
    assert (ds.accounts["role"] == "look-alike").sum() > 0
    assert ds.txns["account_id"].isin(ds.accounts["account_id"]).all()


# Real names that must never appear, stored as SHA-256 of the lower-case word or
# two-word phrase so the name itself is not written in the repo.
BANNED_HASHES = {
    "e843eb6ac84eebfe9fec7e5ee3bf6db93c5d446adffb8b0f11ae0d431dd4881c",
    "a45e1cce58731e61b801db8fa8523a8c37b39b2c9946ef48835b67a6fa0f0142",
}


def _banned_hits(text):
    """Return the hashes of any banned one- or two-word phrases found in text."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    phrases = set(words) | {f"{a} {b}" for a, b in zip(words, words[1:])}
    return {h for h in (hashlib.sha256(p.encode()).hexdigest() for p in phrases) if h in BANNED_HASHES}


def test_banned_hashes_work():
    for h in BANNED_HASHES:
        assert len(h) == 64
    assert not _banned_hits("Fictional bank, rapid in and cash out")


def test_no_real_names_in_data(lab):
    blob = " ".join(lab.ds.txns["counterparty"].dropna().astype(str).unique()).lower()
    assert "ncrp" not in blob
    assert not _banned_hits(blob)
    for f in list(LAB.glob("*.py")) + list(LAB.glob("*.md")) + list(LAB.glob("docs/*.md")) + list(LAB.glob("config/*.csv")):
        assert not _banned_hits(f.read_text(encoding="utf-8")), f.name


# ------------------------------------------------------------------ rules
@pytest.mark.parametrize("sid", list(R.RULES))
def test_each_rule_catches_most_of_its_typology(lab, sid):
    res = lab.run(sid, lab.cfg[sid])
    assert res["n_aimed"] > 0
    assert res["recall"] >= 0.4, f"{sid} caught only {res['n_caught']}/{res['n_aimed']}"
    assert res["n_alerts"] == res["n_caught"] + res["n_also"] + res["n_wrong"]
    assert res["tier"] in ("Green", "Amber", "Red", "No evidence")


def test_missed_have_reasons(lab):
    res = lab.run("S1", lab.cfg["S1"])
    assert len(res["missed"]) and res["missed"]["why_missed"].str.len().min() > 5


def test_logic_text_reads_plainly(lab):
    for sid in R.RULES:
        txt = R.logic_text(sid, lab.cfg[sid])
        assert len(txt) > 40 and "{" not in txt


def test_population_scope(lab):
    s = L._with(lab.cfg["S1"], "min_cashout_ratio", lab.cfg["S1"]["params"]["min_cashout_ratio"])
    s["population"] = ["student"]
    res = lab.run("S1", s)
    assert set(res["alerts"]["segment"]) <= {"student"}
    out = res["missed"][res["missed"]["segment"] != "student"]
    assert out["why_missed"].str.contains("outside the rule's population").all()


def test_config_round_trip(tmp_path, lab):
    p = tmp_path / "s.csv"
    R.save_config(lab.cfg, p)
    back = R.load_config(p)
    for sid in R.RULES:
        assert back[sid]["params"] == lab.cfg[sid]["params"]
        assert back[sid]["overrides"] == lab.cfg[sid]["overrides"]


# ------------------------------------------------------------------ tuning
def test_sweep_moves_volume(lab):
    s = lab.cfg["S1"]
    sw = lab.sweep("S1", s, "min_distinct_remitters", [2, 5, 10, 20])
    assert sw["alerts"].is_monotonic_decreasing
    assert L.best_balance(sw) is not None


def test_segment_sweep_only_moves_that_segment(lab):
    s = lab.cfg["S1"]
    sw = lab.sweep("S1", s, "min_distinct_remitters", [25, 60], segment="merchant")
    base = lab.run("S1", s)
    hi = lab.run("S1", L._with(s, "min_distinct_remitters", 60, "merchant"))
    assert (hi["alerts"]["segment"] != "merchant").sum() == (base["alerts"]["segment"] != "merchant").sum()
    assert len(sw) == 2


def test_btl_ladder_grows(lab):
    b = lab.btl_ladder("S2", lab.cfg["S2"])
    assert list(b["alerts"]) == sorted(b["alerts"])
    assert b.iloc[0]["extra_alerts"] == 0


def test_coverage_and_overlap(lab):
    mat, summ = lab.coverage()
    assert "Any rule" in mat.columns and set(mat.index) == set(TYPOLOGIES)
    assert (mat["Any rule"] >= mat.drop(columns="Any rule").max(axis=1).fillna(0)).all()
    ov = lab.overlap()
    assert all(ov.loc[s, s] in (0.0, 100.0) for s in ov.index)


def test_stability_runs():
    st = L.stability("S5", R.load_config()["S5"], dict(SMALL), seeds=(1, 2))
    assert len(st) == 2 and (st["aimed"] == SMALL["mules_per_typology"]).all()


# ------------------------------------------------------------------ THEMIS link
def test_themis_tier_rules():
    tm = L.TM
    assert tm.tier(25, 80, 10) == "Green"
    assert tm.tier(3, 80, 10) == "Red"
    assert tm.tier(10, 60, 30) == "Amber"
    assert tm.BTL_LOW == 0.70


# ------------------------------------------------------------------ versions + spec + AEGIS
def test_versions_fingerprint_and_diff(lab):
    s = L.copy_setting(lab.cfg["S1"])
    summ = L.Lab.summary(lab.run("S1", s))
    e1 = V.save("S1", s, summ, lab.ds.settings, "Tester", "first")
    s2 = L._with(s, "min_distinct_remitters", 39, "merchant")
    e2 = V.save("S1", s2, summ, lab.ds.settings, "Tester", "merchant bar up", "Proposed")
    assert (e1["version"], e2["version"]) == (1, 2)
    assert any("merchant" in c for c in e2["changes"])
    assert V.verify() == []
    items = json.loads(Path(os.environ["SCENARIO_LAB_VERSIONS"]).read_text())
    items[0]["settings"]["params"]["min_distinct_remitters"] = 1
    Path(os.environ["SCENARIO_LAB_VERSIONS"]).write_text(json.dumps(items))
    assert V.verify() == ["S1 v1"]


def test_spec_builds_in_all_formats(lab):
    s = lab.cfg["S6"]
    res = lab.run("S6", s)
    blocks = SP.build("S6", s, L.Lab.summary(res), lab.ds.settings, lab.sweep("S6", s, "min_single_credit", [100000, 200000]),
                      lab.btl_ladder("S6", s), lab.segment_view(res), [], None, L.TM_SOURCE, None, res["missed"])
    md, htm = SP.to_markdown(blocks), SP.to_html(blocks)
    assert "SYNTHETIC DATA ONLY" in md and "Sign-off" in md and "<table" in htm
    dx = SP.to_docx(blocks)
    assert dx is None or dx[:2] == b"PK"


def test_change_goes_to_outbox_without_aegis(lab, monkeypatch):
    monkeypatch.setenv("ARGUS_REPO", str(Path(os.environ["SCENARIO_LAB_OUTBOX"]).parent / "no_repo_here"))
    s = lab.cfg["S3"]
    summ = L.Lab.summary(lab.run("S3", s))
    e = V.save("S3", s, summ, lab.ds.settings, "Tester", "why")
    out = I.submit_change(SP.change_record("S3", s, summ, lab.ds.settings, e, L.TM_SOURCE), "S3 v1")
    assert out["where"] == "outbox"
    assert list(Path(os.environ["SCENARIO_LAB_OUTBOX"]).glob("S3_v1_*.json"))


def _fake_repo(tmp_path):
    """Repo layout like his PC: argus/ + themis/ + aegis/ + agentcore/ side by side."""
    src = {"aegis": os.environ.get("AEGIS_SRC"), "agentcore": os.environ.get("AGENTCORE_SRC"), "themis": os.environ.get("THEMIS_SRC")}
    if not all(src.values()) or not all(Path(p).is_dir() for p in src.values()):
        return None
    root = tmp_path / "repo"
    for name, p in src.items():
        shutil.copytree(p, root / name, ignore=shutil.ignore_patterns("__pycache__"))
    return root


def test_aegis_queue_receives_change(tmp_path, lab, monkeypatch):
    """Runs only when AEGIS_SRC, AGENTCORE_SRC and THEMIS_SRC point at copies of those folders."""
    root = _fake_repo(tmp_path)
    if root is None:
        pytest.skip("AEGIS/THEMIS sources not given")
    monkeypatch.setenv("ARGUS_REPO", str(root))
    monkeypatch.setenv("AEGIS_HOME", str(tmp_path / "aegis_data"))
    assert I.aegis_available()[0]
    mod, src = I.themis_metrics()
    assert "read from" in src and mod.tier(25, 80, 10) == "Green"
    s = lab.cfg["S1"]
    summ = L.Lab.summary(lab.run("S1", s))
    e = V.save("S1", s, summ, lab.ds.settings, "Tester", "why", "Proposed")
    out = I.submit_change(SP.change_record("S1", s, summ, lab.ds.settings, e, src), "S1 v1")
    assert out["where"] == "aegis"
    assert I.aegis_status_for("S1", 1) == "pending"   # the lab never approves


# ------------------------------------------------------------------ the app itself
PAGES = ["🧪 Test a scenario", "📈 Sweep & below-the-line", "🧩 Coverage & overlap", "🛡️ Stability", "🗂️ Versions & sign-off",
         "📄 Scenario spec", "📚 Typology library", "ℹ️ How it works"]


def test_every_page_loads():
    st_testing = pytest.importorskip("streamlit.testing.v1")
    at = st_testing.AppTest.from_file(str(LAB / "lab_app.py"), default_timeout=300)
    at.run()
    assert not at.exception
    for p in PAGES:
        at.radio(key="page").set_value(p)
        at.run()
        assert not at.exception, f"{p}: {at.exception[0].value}"
    at.radio(key="page").set_value("🛡️ Stability")
    at.run()
    [b for b in at.button if "stability" in b.label][0].click()
    at.run()
    assert not at.exception
    at.radio(key="page").set_value("🗂️ Versions & sign-off")
    at.run()
    at.text_area[0].set_value("first version")
    [b for b in at.button if b.label == "Save version"][0].click()
    at.run()
    assert not at.exception and V.for_scenario("S1")
