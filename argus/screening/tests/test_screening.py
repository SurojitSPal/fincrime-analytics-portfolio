"""Unit tests for the Sanctions screening add-on (no internet needed). Run from argus/screening:
    python -m pytest tests -q
The list fixtures copy the official file layouts with made-up names."""
import sys
from pathlib import Path

import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1]
FIX = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(HERE))
import analysis as A  # noqa: E402
import build_screening as B  # noqa: E402
import customers as C  # noqa: E402
import fetch_lists as F  # noqa: E402
import matcher as M  # noqa: E402

S = M.load_settings()
N = M.Normaliser(S)


def score(a, b, pt="individual"):
    return M.score_tokens(N.tokens(a, pt), N.tokens(b, pt))[0]


# ------------------------------------------------------------------ parsers
def test_parse_un():
    rows, meta = F.parse_un((FIX / "un_sample.xml").read_bytes())
    assert meta["list_date"].startswith("2026-12-01")
    prim = [r for r in rows if r["name_kind"] == "primary"]
    assert {r["name"] for r in prim} == {"TESTA KORVAN MALIK", "ZEPHYR QUILLON", "BLUE HARBOUR TEST TRADING COMPANY"}
    t = next(r for r in prim if r["list_ref"] == "QDi.901")
    assert t["dob"] == "1961-03-04" and t["nationality"] == "Testland" and t["party_type"] == "individual"
    assert next(r for r in rows if r["name"] == "Kor")["alias_quality"] == "weak"
    assert next(r for r in prim if r["list_ref"] == "KPi.902")["dob"] == "1970"
    assert next(r for r in prim if r["list_ref"] == "QDe.903")["party_type"] == "entity"


def test_parse_ofac_leaves_out_vessels_and_reads_remarks():
    rows = F.parse_ofac((FIX / "ofac_sdn_sample.csv").read_bytes(), (FIX / "ofac_alt_sample.csv").read_bytes(), "OFAC-SDN")
    names = {r["name"] for r in rows}
    assert "TEST VESSEL ONE" not in names
    v = next(r for r in rows if r["name"] == "VARNO, Ilsa Mirela")
    assert v["dob"].startswith("12 Feb 1975") and "1976" in v["dob"] and v["nationality"] == "Testonia"
    assert next(r for r in rows if r["name"] == "LA ROSA")["alias_quality"] == "weak"
    assert next(r for r in rows if r["name"] == "TESTCORP SHIPPING LTD.")["party_type"] == "entity"
    assert "TESTCORP MARINE" in names


def test_parse_mha_individuals_page():
    titles, upd = F.parse_mha_titles((FIX / "mha_individuals_sample.html").read_text(encoding="utf-8"))
    assert upd == "24.10.2026" and len(titles) == 2
    rows = F.uapa_individual_rows(titles)
    prim = [r for r in rows if r["name_kind"] == "primary"]
    assert [r["name"] for r in prim] == ["Testname Rahmat Lodhi", "Qari Testo Sheikh"]
    assert next(r for r in rows if r["name"] == "Testy")["alias_quality"] == "weak"
    assert next(r for r in rows if r["name"] == "Kari Testo Shaikh")["alias_quality"] == "good"


def test_parse_mha_organisations_text():
    names = F.parse_mha_orgs((FIX / "mha_orgs_sample.txt").read_text(encoding="utf-8"))
    assert len(names) == 3 and names[1].endswith("Regiment") and "formations" not in names[2]
    rows = F.uapa_org_rows(names)
    got = {r["name"] for r in rows}
    assert {"Testkhalsa Liberation Front", "Hizb-Ul-Testers", "Test Liberation Army", "TLA"} <= got
    assert next(r for r in rows if r["name"] == "TLA")["alias_quality"] == "weak"


def test_download_records_host_only(monkeypatch, tmp_path):
    class R:
        def __init__(self): self.body = b"x"
        def read(self): return self.body
        def geturl(self): return "https://unsolprodfiles.blob.core.windows.net/f/consolidated.xml?sv=1&sig=SECRET"
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(F.urllib.request, "urlopen", lambda *a, **k: R())
    rec = F.download(F.UN_URL, tmp_path / "un.xml")
    assert rec["final_host"] == "unsolprodfiles.blob.core.windows.net"
    assert "SECRET" not in str({k: v for k, v in rec.items() if k != "_bytes"})


def test_official_file_stores_accepted():
    assert "unsolprodfiles.blob.core.windows.net" in F.REDIRECT_OK["scsanctions.un.org"]
    assert "wc2h-sls-prod-public-published.s3.us-gov-west-1.amazonaws.com" in F.REDIRECT_OK["www.treasury.gov"]


# ------------------------------------------------------------------ matcher
@pytest.mark.parametrize("a,b,lo", [
    ("Hafiz Testa Saeed", "Saeed Hafiz Testa", 100),           # swapped order
    ("Mohd Rafiq Khan", "Muhammad Rafiq Khan", 100),           # spelling family
    ("Mohammed Hussain Lodhi", "Muhammad Hussein Lodhi", 100),
    ("Testa Korvan Malik", "Testa Korvn Malik", 90),           # one slip
    ("Testa Korvan Malik", "Testa Malik", 88),                 # dropped middle name
    ("T. Korvan Malik", "Testa Korvan Malik", 90),             # initial
    ("Abubakr Testani", "Abu Bakr Testani", 90),               # joined words
])
def test_true_variants_score_high(a, b, lo):
    assert score(a, b) >= lo, (a, b, score(a, b))


@pytest.mark.parametrize("a,b,hi", [
    ("Salma Rizvi", "Saeed Rizvi", 70),                        # only the surname
    ("Ahmed Joshi", "Ahmad Lakhvi", 70),
    ("Sunita Ali Gupta", "Ali Din Butt", 60),
    ("H. Rehman Rodriguez", "Li Rehman Rodriguez", 80),
])
def test_lookalikes_score_lower(a, b, hi):
    assert score(a, b) < hi, (a, b, score(a, b))


def test_company_legal_words_ignored():
    assert score("Blue Harbour Test Trading Pvt Ltd", "BLUE HARBOUR TEST TRADING COMPANY", "entity") == 100


def test_dob_check():
    assert M.dob_check("1961-05-01", "1961-03-04") == "match"
    assert M.dob_check("1985-05-01", "1961-03-04; 1962") == "mismatch"
    assert M.dob_check("", "1961") == "unknown"
    assert M.with_dob(95, "mismatch", 15) == 80


def test_sound_key_blocks_spelling_families():
    assert M.sound_key("QARI") == M.sound_key("KARI")
    assert M.sound_key("KHAN") == M.sound_key("KAHN")


# ------------------------------------------------------------------ guard and end-to-end
def test_guard():
    with pytest.raises(C.NotSyntheticError):
        C.assert_synthetic(pd.DataFrame({"customer_id": ["SYN-C00001"], "IFSC Code": ["SYNB0000001"]}))
    with pytest.raises(C.NotSyntheticError):
        C.assert_synthetic(pd.DataFrame({"customer_id": ["C1"]}))
    C.assert_synthetic(pd.DataFrame({"customer_id": ["SYN-C00001"], "full_name": ["Asha Rao"]}))


def _tiny_watch():
    un, _ = F.parse_un((FIX / "un_sample.xml").read_bytes())
    of = F.parse_ofac((FIX / "ofac_sdn_sample.csv").read_bytes(), (FIX / "ofac_alt_sample.csv").read_bytes(), "OFAC-SDN")
    ua = F.uapa_individual_rows(F.parse_mha_titles((FIX / "mha_individuals_sample.html").read_text(encoding="utf-8"))[0])
    org = F.uapa_org_rows(F.parse_mha_orgs((FIX / "mha_orgs_sample.txt").read_text(encoding="utf-8")))
    return pd.DataFrame(un + of + ua + org).fillna("").astype(str)


def test_end_to_end_on_fixtures():
    watch = _tiny_watch()
    mix = dict(clean_person=40, clean_company=8, namesake=3, shared_word=3, variant_person=7, exact_person=2,
               variant_company=2, exact_company=1)
    cust, ans = C.build(watch, seed=7, mix=mix)
    assert cust["customer_id"].str.startswith("SYN-C").all() and len(cust) == len(ans)
    pairs = B.screen(cust, ans, watch, S)
    lp = A.label_pairs(pairs, ans)
    assert lp.loc[lp["is_true"], "customer_id"].nunique() == (ans["truth"] == "match").sum()
    cur = A.curve(lp)
    assert cur["alerts"].is_monotonic_decreasing and cur["missed_hits"].is_monotonic_increasing
    at = A.at_threshold(lp, 85)
    assert at["true_hits"] >= 0.7 * at["true_matches"]
    tbl = A.alerts_table(lp, cust, watch, 85)
    assert tbl["alert_id"].is_unique


def test_reviewer_results():
    lp = pd.DataFrame({"customer_id": ["SYN-C00001", "SYN-C00002"], "list": ["UN", "UN"], "list_ref": ["Q1", "Q2"],
                       "is_true": [True, False]})
    log = pd.DataFrame({"alert_id": ["a1", "a2"], "customer_id": ["SYN-C00001", "SYN-C00002"], "list": ["UN", "UN"],
                        "list_ref": ["Q1", "Q2"], "decision": ["Clear", "Clear"], "decided_utc": ["1", "2"]})
    r = A.reviewer_results(log, lp)
    assert r["wrongly_cleared"] == 1 and r["accuracy"] == 0.5


def test_app_opens_on_every_tab():
    if not (HERE / "data" / "screening_pairs.csv").exists():
        pytest.skip("build_screening.py not run yet")
    from streamlit.testing.v1 import AppTest
    for tab in ("lists", "tune", "review", "results", "how"):
        at = AppTest.from_file(str(HERE / "screening_app.py"), default_timeout=120)
        at.query_params["tab"] = tab
        at.run()
        assert not at.exception, (tab, at.exception)
