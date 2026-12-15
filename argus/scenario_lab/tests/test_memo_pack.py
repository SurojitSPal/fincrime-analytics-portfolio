"""Tests for the tuning memo pack (memo_pack.py).

Run from the scenario_lab folder:  python -m pytest tests -q
Everything here uses fictional data built by generator.py, and temporary folders only.
"""
import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))

import dispositions as D  # noqa: E402
import generator as G  # noqa: E402
import integrations as I  # noqa: E402
import lab as L  # noqa: E402
import memo_pack as M  # noqa: E402
import rules as R  # noqa: E402
import versions as V  # noqa: E402

SMALL = dict(n_genuine=500, mules_per_typology=10, lookalikes_per_typology=10, difficulty="Realistic", seed=5)


@pytest.fixture(scope="module")
def lab():
    return L.Lab(G.generate(**SMALL), R.load_config())


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("SCENARIO_LAB_DISPOSITIONS", str(tmp_path / "disp" / "dispositions.jsonl"))
    monkeypatch.setenv("SCENARIO_LAB_OUTBOX", str(tmp_path / "outbox"))
    monkeypatch.setenv("SCENARIO_LAB_VERSIONS", str(tmp_path / "versions" / "versions.json"))
    monkeypatch.setenv("SCENARIO_LAB_MEMO_PACKS", str(tmp_path / "packs"))
    monkeypatch.setenv("AEGIS_HOME", str(tmp_path / "aegis_data"))
    monkeypatch.setenv("ARGUS_REPO", str(tmp_path / "no_repo"))      # no AEGIS here


def _save_change(lab, merchant_senders=39):
    """v1 = file defaults, v2 = merchant 'different senders' raised. Returns (setting v1, setting v2)."""
    s1 = L.copy_setting(lab.cfg["S1"])
    s2 = L.copy_setting(lab.cfg["S1"])
    s2["overrides"]["min_distinct_remitters"]["merchant"] = merchant_senders
    data = dict(lab.ds.settings)
    V.save("S1", s1, L.Lab.summary(lab.run("S1", s1)), data, "Tester", "v1: file defaults")
    V.save("S1", s2, L.Lab.summary(lab.run("S1", s2)), data, "Tester", "merchants over-fire; raise merchant senders")
    return s1, s2


def _gather(lab, **kw):
    older, newer = M.changes("S1")[-1]
    return M.gather("S1", older, newer, lab_factory=lambda d: lab, **kw)


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest() if Path(p).exists() else None


# ------------------------------------------------------------ finding changes
def test_one_memo_per_changed_version(lab):
    assert M.changes() == []
    _save_change(lab)
    pairs = M.changes()
    assert len(pairs) == 1 and (pairs[0][0]["version"], pairs[0][1]["version"]) == (1, 2)
    s = L.copy_setting(lab.cfg["S1"])
    s["overrides"]["min_distinct_remitters"]["merchant"] = 39
    V.save("S1", s, {}, dict(lab.ds.settings), "Tester", "same settings saved again")
    assert len(M.changes()) == 1                    # a re-save with no change is not a threshold change


def test_change_rows_name_the_segment_and_direction(lab):
    s1, s2 = _save_change(lab)
    rows = M.change_rows("S1", s1, s2, s1["meta"])
    assert len(rows) == 1
    r = rows[0]
    assert (r["parameter"], r["segment"], r["before"], r["after"]) == ("min_distinct_remitters", "merchant", "25", "39")
    assert r["kind"] == "threshold" and r["direction"].startswith("tightened")
    s3 = L.copy_setting(s1)
    s3["params"]["min_cashout_ratio"] = 0.6
    r = M.change_rows("S1", s1, s3, s1["meta"])[0]
    assert r["before"] == "70%" and r["after"] == "60%" and r["direction"].startswith("loosened")


# ------------------------------------------------------------ evidence
def test_gather_reruns_both_versions_on_same_data(lab):
    s1, s2 = _save_change(lab)
    ev = _gather(lab)
    assert ev["lab"]["before"]["n_alerts"] == lab.run("S1", s1)["n_alerts"]
    assert ev["lab"]["after"]["n_alerts"] == lab.run("S1", s2)["n_alerts"]
    assert ev["lab"]["rerun_after"]["matches"] and ev["lab"]["same_data_as_saved"]
    assert ev["memo_id"].startswith("TMM-S1-v1-v2-") and ev["memo_id"].endswith(ev["evidence_sha256"][:8])
    assert {c["check"] for c in ev["checks"]} >= {"Version fingerprints intact", "Re-run reproduces the saved result",
                                                   "AEGIS sign-off for this version", "Investigator decisions support the change"}


def test_gather_is_read_only(lab, tmp_path):
    _save_change(lab)
    vpath = os.environ["SCENARIO_LAB_VERSIONS"]
    before = _sha(vpath)
    _gather(lab)
    assert _sha(vpath) == before
    assert not Path(os.environ["SCENARIO_LAB_DISPOSITIONS"]).exists()       # no decision written
    assert not (tmp_path / "outbox").exists() and not (tmp_path / "aegis_data").exists()   # nothing sent anywhere


def test_same_evidence_same_id_new_evidence_new_id(lab):
    s1, _ = _save_change(lab)
    a, b = _gather(lab), _gather(lab)
    assert a["memo_id"] == b["memo_id"]
    q = D.alert_queue(lab, "S1", s1)
    D.record(alert=q.iloc[0].to_dict(), decision="false_positive", reason_code="FP_BUSINESS",
             note="Shop takings, matches the trade licence", actor="Tester")
    assert _gather(lab)["memo_id"] != a["memo_id"]


def test_decisions_on_affected_alerts(lab):
    s1, s2 = _save_change(lab)
    q = D.alert_queue(lab, "S1", s1)
    D.simulate(lab, q, accuracy=1.0)
    d = _gather(lab)["decisions"]
    assert d["reviewed"] == len(q) == d["alerts_before"]
    assert d["tp_kept"] + d["tp_lost"] == d["true_positive"]
    assert d["fp_removed"] + d["fp_left"] == d["false_positive"]
    assert d["fp_removed"] + d["tp_lost"] == d["removed_by_change"]
    assert d["simulated_decisions"] == d["reviewed"] and d["real_decisions"] == 0
    ev = _gather(lab)
    chk = {c["check"]: c["result"] for c in ev["checks"]}
    assert chk["Investigator decisions support the change"] == "gap"       # simulated decisions are not evidence
    assert _gather(lab, include_simulated=False)["decisions"]["reviewed"] == 0


def test_named_decisions_count_as_evidence(lab):
    s1, _ = _save_change(lab)
    q = D.alert_queue(lab, "S1", s1)
    for _, a in q.head(M.MIN_REAL_DECISIONS).iterrows():
        truth = lab.role.get(a["account_id"]) == "mule"
        D.record(alert=a.to_dict(), decision="true_positive" if truth else "false_positive",
                 reason_code="TP_MULE_PATTERN" if truth else "FP_BUSINESS", note="Reviewed the statement and KYC", actor="Tester")
    ev = _gather(lab)
    assert ev["decisions"]["real_decisions"] == M.MIN_REAL_DECISIONS and ev["decisions"]["reviewers"] == ["Tester"]
    assert {c["check"]: c["result"] for c in ev["checks"]}["Investigator decisions support the change"] == "pass"


def test_edited_version_is_flagged(lab):
    _save_change(lab)
    p = Path(os.environ["SCENARIO_LAB_VERSIONS"])
    items = json.loads(p.read_text(encoding="utf-8"))
    items[1]["settings"]["params"]["min_credit_total"] = 1
    p.write_text(json.dumps(items), encoding="utf-8")
    ev = _gather(lab)
    assert {c["check"]: c["result"] for c in ev["checks"]}["Version fingerprints intact"] == "gap"
    assert ev["readiness"].startswith("Evidence gaps")


def test_aegis_status_without_aegis(lab):
    _save_change(lab)
    assert _gather(lab)["aegis"]["status"] == "Not sent to AEGIS"
    older, newer = M.changes("S1")[-1]
    I.submit_change(dict(scenario_id="S1", version=newer["version"], fingerprint=newer["fingerprint"]), "test")
    assert _gather(lab)["aegis"]["status"] == "Saved to governance_outbox, not in AEGIS"


def test_aegis_signoff_is_read_not_made(lab, tmp_path, monkeypatch):
    """Runs only when AEGIS_SRC and AGENTCORE_SRC point at copies of those folders."""
    import shutil
    src = {k: os.environ.get(f"{k.upper()}_SRC") for k in ("aegis", "agentcore")}
    if not all(src.values()):
        pytest.skip("AEGIS sources not given")
    root = tmp_path / "repo"
    for name, p in src.items():
        shutil.copytree(p, root / name, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setenv("ARGUS_REPO", str(root))
    assert I.aegis_available()[0]
    _save_change(lab)
    older, newer = M.changes("S1")[-1]
    out = I.submit_change(dict(scenario_id="S1", version=newer["version"], fingerprint=newer["fingerprint"]), "S1 v2 test")
    a = _gather(lab)["aegis"]
    assert a["status"] == "Waiting for sign-off" and a["items"][0]["id"] == out["id"] and a["items"][0]["fingerprint_matches"]
    a = _gather(lab)["aegis"]
    assert a["items"][0]["status"] == "pending" and a["items"][0]["decisions"] == []   # the memo never signs


# ------------------------------------------------------------ rendering and pack
def test_render_has_every_section_and_escapes_text(lab):
    s1 = L.copy_setting(lab.cfg["S1"])
    s2 = L.copy_setting(lab.cfg["S1"])
    s2["params"]["min_credit_total"] = 60000
    data = dict(lab.ds.settings)
    V.save("S1", s1, L.Lab.summary(lab.run("S1", s1)), data, "Tester", "v1")
    V.save("S1", s2, L.Lab.summary(lab.run("S1", s2)), data, "Tester", "<script>alert(1)</script> raise money in")
    ev = _gather(lab)
    h, md = M.render_html(ev, "2026-12-15T00:00:00+00:00"), M.render_markdown(ev, "2026-12-15T00:00:00+00:00")
    for txt in (h, md):
        assert ev["memo_id"] in txt and M.DOC_ONLY in txt
        for n, sec in enumerate(["Summary", "What changed", "Scenario lab result", "Investigator decisions", "Below the line",
                                 "AEGIS sign-off", "Evidence checklist", "Limits"], 1):
            assert f"{n}. {sec}" in txt
    assert "<script>alert(1)</script>" not in h and "&lt;script&gt;" in h
    assert "Money in at least" in md and "50,000" in md and "60,000" in md


def test_build_pack_and_manifest(lab, tmp_path):
    _save_change(lab)
    res = M.build_pack(lab_factory=lambda d: lab)
    folder = res["folder"]
    assert len(res["memos"]) == 1 and res["zip"].exists()
    mid = res["memos"][0]["memo_id"]
    for rel in ("index.html", "index.csv", "README.txt", "MANIFEST.sha256", f"memos/{mid}.html", f"memos/{mid}.md",
                f"evidence/{mid}.json"):
        assert (folder / rel).exists(), rel
    assert M.verify_pack(folder) == []
    with zipfile.ZipFile(res["zip"]) as z:
        assert f"{folder.name}/memos/{mid}.html" in z.namelist()
    (folder / "memos" / f"{mid}.md").write_text("edited", encoding="utf-8")
    assert M.verify_pack(folder) == [f"memos/{mid}.md"]
    assert str(folder).startswith(str(tmp_path / "packs"))


def test_cli_runs(lab, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(M, "default_lab", lambda d: lab)
    assert M.main(["--out", str(tmp_path / "cli")]) == 0
    assert "No threshold changes found" in capsys.readouterr().out
    _save_change(lab)
    assert M.main(["--scenario", "S1", "--real-only", "--out", str(tmp_path / "cli")]) == 0
    assert "TMM-S1-v1-v2-" in capsys.readouterr().out


def test_review_desk_memo_tab_builds_a_pack(lab):
    st_testing = pytest.importorskip("streamlit.testing.v1")
    big = L.Lab(G.generate(n_genuine=300, mules_per_typology=5, lookalikes_per_typology=5, difficulty="Realistic", seed=3),
                R.load_config())
    _save_change(big)
    at = st_testing.AppTest.from_file(str(LAB / "review_desk_app.py"), default_timeout=300)
    at.query_params["tab"] = "memo"
    at.run()
    assert not at.exception and at.radio(key="tab").value == "🗂 Tuning memos"
    [b for b in at.button if b.label == "Build memo pack"][0].click()
    at.run()
    assert not at.exception
    assert list(Path(os.environ["SCENARIO_LAB_MEMO_PACKS"]).glob("tuning_memo_pack_*.zip"))
