"""Checks for the ARGUS Sanctions screening add-on. Run from argus/screening:   python check_screening.py

1. Synthetic-only guard: a file that looks like real complaint or account data is refused.
2. The customers are synthetic (SYN-C IDs, no long numbers) and no bank name appears in this folder.
3. The lists came from the official sites, each with download time and SHA-256 fingerprint; UN and OFAC SDN loaded.
   (UAPA lists: a warning if missing, since the MHA site changes its layout now and then.)
4. The list snapshot is light enough for a public repo (8 MB or less) and holds no laptop folder path.
5. The screening results join up: every pair points at a real customer and a real list entry, scores 0 to 100,
   and every true-match customer has its true pair.
6. The matcher still works: at the live threshold it catches at least 70% of the disguised true matches.
7. No download access key is recorded in sources.json.
8. Real-data check (inside the git repo): nothing about to be committed under argus/ looks like an NCRP or bank file.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analysis as A  # noqa: E402
import customers as C  # noqa: E402
import matcher as M  # noqa: E402

DATA = HERE / "data"
import fetch_lists as F  # noqa: E402

OFFICIAL = F.OFFICIAL_HOSTS
warnings: list[str] = []


def test_guard_refuses_real_looking_file():
    for df, why in ((pd.DataFrame({"customer_id": ["SYN-C00001"], "Acknowledgement No.": ["SYN1"]}), "NCRP column"),
                    (pd.DataFrame({"customer_id": ["CUST0001"], "full_name": ["A B"]}), "non-SYN ID"),
                    (pd.DataFrame({"customer_id": ["SYN-C00001"], "full_name": ["1111111111"]}), "long number")):
        try:
            C.assert_synthetic(df)
        except C.NotSyntheticError:
            continue
        raise AssertionError(f"a file with a {why} was accepted")


def test_customers_synthetic_and_no_bank_name():
    cust = pd.read_csv(DATA / "customers.csv", dtype=str, keep_default_na=False)
    C.assert_synthetic(cust)
    bad = re.compile(r"\bI" + r"OB\b|Indian " + "Overseas", re.I)   # split so this file does not match itself
    for f in HERE.rglob("*"):
        if f.is_file() and "raw" not in f.parts and f.suffix in (".py", ".md", ".csv", ".json", ".bat", ".txt"):
            assert not bad.search(f.read_text(encoding="utf-8", errors="ignore")), f"{f.name} mentions a bank name"


def test_sources_official_and_recorded():
    src = json.loads((DATA / "sources.json").read_text(encoding="utf-8"))
    ok = {s["list"] for s in src["sources"] if s.get("ok") and s.get("names")}
    for s in src["sources"]:
        if s.get("ok") and s.get("names"):
            url = s.get("url", "")
            host = __import__("urllib.parse").parse.urlsplit(url).hostname or ""
            assert any(host == d or host.endswith("." + d) for d in OFFICIAL), f"{s['source']} was asked from {url}, not an official site"
            final = s.get("final_host", host)
            ok_final = any(final == d or final.endswith("." + d) for d in OFFICIAL) or final in F.REDIRECT_OK.get(host, ())
            assert ok_final, f"{s['source']} was redirected to {final}, which is not on the official list"
            assert len(s.get("sha256", "")) == 64 and s.get("downloaded_utc"), f"{s['source']} has no fingerprint or date"
    for need in ("UN", "OFAC-SDN"):
        assert need in ok, f"{need} list not loaded: run fetch_lists.py again"
    for want in ("OFAC-CONS", "UAPA-IND", "UAPA-ORG"):
        if want not in ok:
            warnings.append(f"{want} not loaded this time (see data/sources.json for the reason)")


def test_no_access_keys_recorded():
    text = (DATA / "sources.json").read_text(encoding="utf-8")
    assert not re.search(r"[?&](sig|se|sv|sp|token|key)=", text, re.I), "sources.json holds an access key from a download link"


def test_snapshot_size_and_no_local_path():
    mb = (DATA / "watchlist.csv.gz").stat().st_size / 1e6
    assert mb <= 8.0, f"watchlist.csv.gz is {mb:.1f} MB, too heavy for the public repo"
    for f in ("sources.json", "build_log.json"):
        p = DATA / f
        if p.exists():
            assert not re.search(r"[A-Za-z]:\\\\?Users|/home/|/Users/", p.read_text(encoding="utf-8")), f"{f} holds a local folder path"


def test_pairs_join_up():
    cust = pd.read_csv(DATA / "customers.csv", dtype=str, keep_default_na=False)
    ans = pd.read_csv(DATA / "answer_key.csv", dtype=str, keep_default_na=False)
    pairs = pd.read_csv(DATA / "screening_pairs.csv", dtype={"list_ref": str})
    watch = pd.read_csv(DATA / "watchlist.csv.gz", dtype=str, keep_default_na=False)
    assert set(pairs["customer_id"]) <= set(cust["customer_id"]), "a pair points at a missing customer"
    refs = set(zip(watch["list"], watch["list_ref"]))
    assert set(zip(pairs["list"], pairs["list_ref"])) <= refs, "a pair points at a missing list entry"
    assert pairs["score"].between(0, 100).all(), "a score is outside 0-100"
    assert set(ans["customer_id"]) == set(cust["customer_id"]), "answer key and customers differ"
    lp = A.label_pairs(pairs, ans)
    assert lp.loc[lp["is_true"], "customer_id"].nunique() == (ans["truth"] == "match").sum(), "a true match has no pair"


def test_matcher_catches_most_true_matches():
    s = M.load_settings()
    pairs = pd.read_csv(DATA / "screening_pairs.csv", dtype={"list_ref": str})
    ans = pd.read_csv(DATA / "answer_key.csv", dtype=str, keep_default_na=False)
    r = A.at_threshold(A.label_pairs(pairs, ans), int(s["threshold"]), bool(s["use_dob_check"]))
    share = r["true_hits"] / max(r["true_matches"], 1)
    assert share >= 0.70, f"only {share:.0%} of true matches caught at threshold {s['threshold']}"
    print(f"   at threshold {s['threshold']}: {r['alerts']} alerts, {r['false_positives']} false positives, "
          f"{r['true_hits']} of {r['true_matches']} true matches caught")


def test_real_data_check():
    try:
        root = Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=HERE, capture_output=True, text=True,
                                   check=True).stdout.strip())
    except Exception:
        print("   (skipped: not inside a git repo)")
        return
    out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all", "--", "argus"], cwd=root,
                         capture_output=True, text=True).stdout
    paths = [ln[3:].strip().strip('"') for ln in out.splitlines() if ln.strip()]
    pat = re.compile(r"ncrp|cfcfrms|\.xlsx$|\.xls$|\.xlsm$|/raw/|_real|real_", re.I)
    allowed_data = re.compile(r"^argus/(screening/|dashboard/|README)|^README")
    risky = [p for p in paths if pat.search(p) and not p.startswith("argus/screening/tests/fixtures/")]
    assert not risky, f"files that look like real data are changed or new under argus/: {risky}"
    stray = [p for p in paths if not allowed_data.search(p)]
    if stray:
        warnings.append(f"other changed files under argus/ (leave them out of this commit): {stray[:8]}")


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {t.__name__}: {e}")
        except (KeyError, ValueError) as e:
            failed += 1
            print(f"FAIL {t.__name__}: unexpected file content ({e})")
        except FileNotFoundError as e:
            failed += 1
            print(f"FAIL {t.__name__}: missing {Path(e.filename).name}. Run fetch_lists.py and build_screening.py first.")
    for w in warnings:
        print(f"WARN {w}")
    print(f"\n{len(tests) - failed} of {len(tests)} checks passed.")
    sys.exit(1 if failed else 0)
