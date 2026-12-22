"""Checks for the ARGUS Power BI add-on. Run from argus/powerbi:   python check_powerbi.py
(or: python -m pytest check_powerbi.py -q)

1. Synthetic-only guard: a file that looks real is refused and nothing is written.
2. No real-looking identifiers in the CSVs: no long account / UTR numbers, no officer names.
3. The five tables join cleanly (every key on the many side exists on the one side).
4. The Power BI model's columns match the CSV headers exactly, and every visual points at a real column or measure.
5. The CSVs agree with the dashboard engine (same hub count, same total loss).
6. The model file holds only the placeholder data folder, never your laptop's path (user name).
7. Writes checks/expected_values.csv: what each report card should show with no filter, worked out here in
   pandas, so you can compare Power BI against an independent calculation.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tools"))
import build_powerbi_data as B  # noqa: E402
import make_pbip as M  # noqa: E402

DATA = HERE / "data"


def load(name):
    return pd.read_csv(DATA / f"{name}.csv", dtype=object, keep_default_na=False)


def test_guard_refuses_real_looking_file():
    df = pd.DataFrame({"Acknowledgement No.": ["31226000012345"], "IFSC Code": ["SYNB0123456"]})
    try:
        B.assert_synthetic(df)
    except B.NotSyntheticError:
        pass
    else:
        raise AssertionError("an acknowledgement number without SYN was accepted")
    df = pd.DataFrame({"Acknowledgement No.": ["SYN1"], "IFSC Code": ["ABCD0123456"]})
    try:
        B.assert_synthetic(df)
    except B.NotSyntheticError:
        pass
    else:
        raise AssertionError("a real-looking IFSC code was accepted")
    df = pd.DataFrame({"Acknowledgement No.": ["SYN1"]})
    try:
        B.assert_synthetic(df)
    except B.NotSyntheticError:
        pass
    else:
        raise AssertionError("a file with no IFSC column was accepted")


def test_no_real_looking_identifiers():
    long_number = re.compile(r"(?<![A-Za-z0-9])\d{10,}")
    for f in DATA.glob("*.csv"):
        text = f.read_text(encoding="utf-8")
        hits = long_number.findall(text)
        assert not hits, f"{f.name} has long numbers that look like account or UTR numbers: {hits[:3]}"
        assert "Test Officer" not in text and "Officer" not in text, f"{f.name} carries an officer name"
    acks = load("fact_complaints")["ComplaintID"]
    assert acks.str.startswith("SYN").all(), "a complaint ID does not start with SYN"
    ifsc = pd.concat([load("fact_trail_steps")["BranchIFSC"], load("fact_complaints")["Layer1BranchIFSC"]])
    ifsc = ifsc[ifsc != ""]
    assert ifsc.str.startswith("SYNB").all(), "an IFSC code is not the synthetic SYNB bank"
    labels = load("dim_accounts")["AccountLabel"]
    assert labels.str.match(r"^(Hub|Acct)\d+$").all(), "an account is not masked"


def test_keys_join():
    c, s, a, d, dist = (load(n) for n in ("fact_complaints", "fact_trail_steps", "dim_accounts", "dim_dates", "dim_districts"))
    assert c["ComplaintID"].is_unique and a["AccountLabel"].is_unique and d["Date"].is_unique and dist["DistrictKey"].is_unique
    assert set(s["ComplaintID"]) <= set(c["ComplaintID"]), "a trail step points at a missing complaint"
    acc = s.loc[s["AccountLabel"] != "", "AccountLabel"]
    assert set(acc) <= set(a["AccountLabel"]), "a trail step points at a missing account"
    assert set(c["DistrictKey"]) <= set(dist["DistrictKey"]), "a complaint points at a missing district"
    assert set(c["ReportedDate"]) <= set(d["Date"]), "a complaint date is missing from the calendar"
    days = pd.to_datetime(d["Date"])
    assert (days.diff().dropna() == pd.Timedelta(days=1)).all(), "the calendar has gaps (time intelligence needs every day)"


def test_model_matches_csv_and_visuals():
    for tname, spec in M.TABLES.items():
        header = list(pd.read_csv(DATA / spec["file"], nrows=0).columns)
        model_cols = [c for c, _, _ in spec["columns"]]
        assert header == model_cols, f"{tname}: CSV columns {header} differ from model columns {model_cols}"
    columns = {(t, c) for t, s in M.TABLES.items() for c, _, _ in s["columns"]}
    measures = {(t, m) for t, m, *_ in M.MEASURES}
    names = [m for _, m, *_ in M.MEASURES]
    assert len(names) == len(set(names)), "two measures share a name"
    assert not set(names) & set(M.TABLES), "a measure has the same name as a table"
    n = 0
    for f in (HERE / f"{M.NAME}.Report" / "definition" / "pages").rglob("visual.json"):
        v = json.loads(f.read_text(encoding="utf-8"))
        for role in v["visual"].get("query", {}).get("queryState", {}).values():
            for p in role["projections"]:
                kind = "Column" if "Column" in p["field"] else "Measure"
                ref = p["field"][kind]
                key = (ref["Expression"]["SourceRef"]["Entity"], ref["Property"])
                assert key in (columns if kind == "Column" else measures), f"{f.parent.name}: unknown {kind} {key}"
                n += 1
    assert n > 40, "fewer visual fields than expected"


def test_matches_engine():
    raw = pd.read_csv(B.WORK / "synthetic_year_dump.csv", dtype=object) if (B.WORK / "synthetic_year_dump.csv").exists() else None
    if raw is None:
        print("   (skipped engine comparison: run build_powerbi_data.py first)")
        return
    tables = B.build(raw, "check")
    a = load("dim_accounts")
    assert int(tables["dim_accounts"]["IsHub"].sum()) == int((a["IsHub"] == "TRUE").sum()), "hub count differs from the engine"
    c = load("fact_complaints")
    assert abs(tables["fact_complaints"]["ReportedLoss"].sum() - c["ReportedLoss"].astype(float).sum()) < 1, "total loss differs"


def test_no_local_path_in_model():
    import set_data_folder as S
    assert S.current() == S.PLACEHOLDER, (
        f"expressions.tmdl holds a local folder ({S.current()}). Run: python tools/set_data_folder.py --reset "
        "before committing, so your Windows user name never reaches GitHub.")


def expected_values() -> pd.DataFrame:
    c = pd.read_csv(DATA / "fact_complaints.csv")
    s = pd.read_csv(DATA / "fact_trail_steps.csv")
    a = pd.read_csv(DATA / "dim_accounts.csv")
    c["ym"] = c["ReportedDate"].str[:7]
    months = c.groupby("ym").size()
    latest, prev = months.iloc[-1], months.iloc[-2]
    resp = s.dropna(subset=["ResponseMinutes"])
    acted = s[s["ResponseRoute"] != "No action taken"]
    end = s[s["Stage"] != "Moved on"]
    rows = [
        ("1 Overview", "Total complaints", len(c), "{:,.0f}"),
        ("1 Overview", "Reported loss (Rs lakh)", c["ReportedLoss"].sum() / 1e5, "{:,.1f}"),
        ("1 Overview", "Latest month MoM %", (latest - prev) / prev, "{:.1%}"),
        ("1 Overview", "% complaints via hub", c["ReachedHub"].mean(), "{:.1%}"),
        ("1 Overview", "Money frozen % of loss", c["AmountHeld"].sum() / c["ReportedLoss"].sum(), "{:.1%}"),
        ("1 Overview", "Actions within 60 min %", (resp["ResponseMinutes"] <= 60).mean(), "{:.1%}"),
        ("2 Mule accounts", "Accounts scored", len(a), "{:,.0f}"),
        ("2 Mule accounts", "Hub accounts flagged", int(a["IsHub"].sum()), "{:,.0f}"),
        ("2 Mule accounts", "High-risk accounts", int((a["RiskBand"] == "High").sum()), "{:,.0f}"),
        ("2 Mule accounts", "Average mule hub score", a["MuleHubScore"].mean(), "{:.1f}"),
        ("3 Money trail", "Money frozen (Rs lakh)", c["AmountHeld"].sum() / 1e5, "{:,.1f}"),
        ("3 Money trail", "Cashed out % of loss", c["AmountCashedOut"].sum() / c["ReportedLoss"].sum(), "{:.1%}"),
        ("3 Money trail", "% complaints where money moved on", c["MoneyMovedOn"].mean(), "{:.1%}"),
        ("3 Money trail", "Money where trail ended (Rs lakh), all stages", end["Amount"].sum() / 1e5, "{:,.1f}"),
        ("4 Response time", "Median API response (min)", resp.loc[resp["ResponseRoute"] == "API (automatic)", "ResponseMinutes"].median(), "{:,.0f}"),
        ("4 Response time", "Median manual response (min)", resp.loc[resp["ResponseRoute"] == "Manual", "ResponseMinutes"].median(), "{:,.0f}"),
        ("4 Response time", "API share of actions %", (acted["ResponseRoute"] == "API (automatic)").mean(), "{:.1%}"),
        ("4 Response time", "Sent back without action", int((s["Stage"] == "Sent back (reassigned)").sum()), "{:,.0f}"),
    ]
    return pd.DataFrame([{"Page": p, "Card": n, "Expected (no filters)": f.format(v)} for p, n, v, f in rows])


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
    ev = expected_values()
    (HERE / "checks").mkdir(exist_ok=True)
    ev.to_csv(HERE / "checks" / "expected_values.csv", index=False)
    print(ev.to_string(index=False))
    print(f"\n{len(tests) - failed} of {len(tests)} checks passed.")
    sys.exit(1 if failed else 0)
