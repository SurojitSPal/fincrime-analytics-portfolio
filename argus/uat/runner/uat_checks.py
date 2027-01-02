"""ARGUS UAT: demo-sheet checks (synthetic data only).

Runs each of the 8 synthetic demo sheets through the ARGUS dashboard engine, the same way the
dashboard's upload panel reads a file, and compares what comes out with the expected results:
  - expected/story_card_expected.csv  (the flagged-accounts table on each story card)
  - the planted answer keys            (which accounts were planted as mules)
  - figures named on the story cards   (sliders, Ask ARGUS answers, Benford)

It only reads. It changes no Argus file. Usage (from the repo root):
    python argus/uat/runner/uat_checks.py [data folder] [answer-key folder] [results file]
Defaults: argus/mulehunter_parallel/sample_data, its answer_keys folder, argus/uat/results/demo_checks.csv
"""
from __future__ import annotations

import csv
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
UAT = HERE.parent
REPO = UAT.parent.parent
sys.path.insert(0, str(REPO / "argus" / "dashboard"))
import engine as E  # noqa: E402  (read-only)
import qa_ncrp as QN  # noqa: E402

DATA = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "argus" / "mulehunter_parallel" / "sample_data"
KEYS = Path(sys.argv[2]) if len(sys.argv) > 2 else DATA / "answer_keys"
OUT = Path(sys.argv[3]) if len(sys.argv) > 3 else UAT / "results" / "demo_checks.csv"
EXPECTED = UAT / "expected" / "story_card_expected.csv"

# Planted-mule words, the same reading as the MuleHunter pane's loader
YES = ("hub", "mule", "splitter", "layering ring", "dormant account", "new account", "slow collector")
NO = ("onward", "receiver", "ordinary")

results: list[dict] = []


def record(test_id, title, expected, actual, ok):
    results.append(dict(test_id=test_id, title=title, expected=expected, actual=actual,
                        status="PASS" if ok else "FAIL"))
    print(f"{'PASS' if ok else 'FAIL'}  {test_id}  {title}")


def find(stem):
    for ext in ("xlsx", "csv"):
        p = DATA / f"{stem}.{ext}"
        if p.exists():
            return p
    raise FileNotFoundError(f"{stem} not found in {DATA}")


def read_like_dashboard(path: Path) -> pd.DataFrame:
    t = E.read_tables(path.name, path.read_bytes())
    h, _ = E.auto_sheets(t)
    return E.with_header(t[h], E.detect_header_row(t[h]))


def run(path, sc=E.DEFAULT_SCORE_CUTOFF, cc=E.DEFAULT_COMPLAINT_CUTOFF):
    df = read_like_dashboard(path)
    ds = E.prepare(df, E.guess_mapping(df.columns))
    s, alias = E.apply_hub_rule(E.score_accounts(ds.hops, ds.ncrp), sc, cc)
    return ds, s, alias


def flagged_ends(s):
    return sorted(a[-4:] for a in s[s.is_hub].account_id)


def planted(stem):
    p = KEYS / f"{stem}_roles.csv"
    if not p.exists():
        return None
    k = pd.read_csv(p, dtype=str)
    r = k.role.astype(str).str.lower()
    return set(k[r.map(lambda x: any(w in x for w in YES) and not any(w in x for w in NO))].account.astype(str))


exp = pd.read_csv(EXPECTED, dtype=str).fillna("")
SHEETS = list(dict.fromkeys(exp.sheet))
total_planted = total_caught = total_false = 0

for i, stem in enumerate(SHEETS, 1):
    path = find(stem)
    ds, s, alias = run(path)
    hubs = s[s.is_hub]
    e = exp[(exp.sheet == stem) & (exp.label != "(none)")]
    # DASH-0n: flagged table matches the story card. Both show the score to 1 decimal.
    act = [f"{alias[r.account_id]} ...{r.account_id[-4:]} {r.mule_hub_score:.1f} c{int(r.distinct_complaint_count)} s{int(r.fan_in_unique_count)}"
           for r in hubs.itertuples()]
    ok = len(hubs) == len(e)
    for r, x in zip(hubs.itertuples(), e.itertuples()):
        ok &= alias[r.account_id] == x.label and r.account_id[-4:] == x.account_ends
        ok &= abs(round(r.mule_hub_score, 1) - float(x.card_score)) < 0.05
        ok &= int(r.distinct_complaint_count) == int(x.complaints) and int(r.fan_in_unique_count) == int(x.senders)
    want = [f"{x.label} ...{x.account_ends} {x.card_score} c{x.complaints} s{x.senders}" for x in e.itertuples()] or ["no account flagged"]
    record(f"DASH-{i:02d}", f"{stem}: flagged accounts match the story card", "; ".join(want), "; ".join(act) or "no account flagged", ok)
    # determinism
    _, s2, _ = run(path)
    same = s[["account_id", "mule_hub_score"]].round(9).equals(s2[["account_id", "mule_hub_score"]].round(9))
    record(f"DET-{i:02d}", f"{stem}: same file twice gives the same scores", "identical", "identical" if same else "different", same)
    pl = planted(stem)
    if pl is not None:
        fl = set(hubs.account_id.astype(str))
        total_planted += len(pl); total_caught += len(fl & pl); total_false += len(fl - pl)

record("DASH-17", "All 8 sheets: planted mules caught, against the answer keys",
       "41 of 45 caught, 0 false flags (the 4 missed are named on cards 2 and 4 as below every cut-off)",
       f"{total_caught} of {total_planted} caught, {total_false} false flags",
       (total_caught, total_planted, total_false) == (41, 45, 0))

# Sliders (figures from the story cards)
_, s, al = run(find("ARGUS_demo_01_fan_in_hub"), sc=91, cc=50)
a = [al[x] for x in s[s.is_hub].account_id]
record("DASH-10", "Sheet 1: score cut-off 91 and complaint cut-off 50 leave only Hub01", "Hub01", ", ".join(a), a == ["Hub01"])
f2 = find("ARGUS_demo_02_rapid_layering")
c10, out = flagged_ends(run(f2, cc=10)[1]), flagged_ends(run(f2, cc=10**6)[1])
record("DASH-11", "Sheet 2: complaint cut-off 10 leaves 7; out of reach leaves only 0012",
       "7 accounts; then 0012", f"{len(c10)} accounts; then {', '.join(out)}", len(c10) == 7 and out == ["0012"])
f4 = find("ARGUS_demo_04_mixed_month")
c10, so = flagged_ends(run(f4, cc=10)[1]), flagged_ends(run(f4, cc=10**6)[1])
record("DASH-12", "Sheet 4: complaint cut-off 10 leaves 4; score only leaves the 2 fan-in hubs",
       "4 accounts; then 0001, 0002", f"{len(c10)} accounts; then {', '.join(so)}", len(c10) == 4 and so == ["0001", "0002"])


def view(stem):
    ds, s, al = run(find(stem))
    return ds, E.build_view(ds, s, al, ds.complaints.complaint_id.tolist())


ds4, v4 = view("ARGUS_demo_04_mixed_month")
q70 = QN.answer(70, QN.Ctx(v4, "lakh"))[0]
record("DASH-13", "Sheet 4 untidy rows: Ask ARGUS question 70 finds the one duplicate UTR", "1 duplicate UTR", q70, q70.startswith("Yes. 1 UTR"))
ds6, v6 = view("ARGUS_demo_06_fan_out_split")
q22 = QN.answer(22, QN.Ctx(v6, "lakh"))[0]
note = any("63 transfers had no amount" in n for n in ds6.notes)
record("DASH-14", "Sheet 6: note on 63 transfers with no amount; question 22 widest fan-out is 39",
       "note shown; 2 accounts, widest 39", f"note {'shown' if note else 'missing'}; {q22}", note and "widest sends to 39" in q22)
ds5, v5 = view("ARGUS_demo_05_quick_cash_out")
q110, q113 = QN.answer(110, QN.Ctx(v5, "lakh"))[0], QN.answer(113, QN.Ctx(v5, "lakh"))[0]
record("DASH-15", "Sheet 5: question 110 finds 31 ATM withdrawals (41%), question 113 finds 11 AePS",
       "31 ATM (about 41%); 11 AePS", f"{q110} {q113}", q110.startswith("31 records (40.8%)") and q113.startswith("11 records"))
_, v8 = view("ARGUS_demo_08_structuring")
_, v3 = view("ARGUS_demo_03_clean_low_risk")
b8, b3 = v8["benford"], v3["benford"]
ok = round(b8["mad"], 2) == 0.17 and round(b8["observed"][8]) == 59 and round(b8["observed"][3]) == 30 and round(b3["mad"], 2) == 0.02
record("DASH-16", "Benford: sheet 8 MAD 0.17, first digit 9 on 59% and 4 on 30%; clean sheet MAD 0.02",
       "0.17, 59%, 30%; clean 0.02", f"{b8['mad']:.3f}, {b8['observed'][8]:.0f}%, {b8['observed'][3]:.0f}%; clean {b3['mad']:.3f}", ok)

# DASH-22: within-file scaling (business expectation: 2 complaints is not a hub)
df = read_like_dashboard(find("ARGUS_demo_03_clean_low_risk"))
l1 = df[df["Layers"].astype(str).str.contains("1")]
a0 = l1.iloc[0]; b0 = l1[l1["Acknowledgement No."] != a0["Acknowledgement No."]].iloc[0]
df.loc[b0.name, "Account Number"] = a0["Account Number"]
ds = E.prepare(df, E.guess_mapping(df.columns))
s, _ = E.apply_hub_rule(E.score_accounts(ds.hops, ds.ncrp))
top = s.iloc[0]
record("DASH-22", "Clean sheet copy: an account in just 2 complaints should not be flagged",
       "not flagged", f"score {top.mule_hub_score:.1f}, {int(top.distinct_complaint_count)} complaints, flagged {bool(top.is_hub)}",
       not bool(top.is_hub))

OUT.parent.mkdir(parents=True, exist_ok=True)
with open(OUT, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=["run_at", "test_id", "title", "expected", "actual", "status"])
    w.writeheader()
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    for r in results:
        w.writerow({"run_at": stamp, **r})
p = sum(r["status"] == "PASS" for r in results)
print(f"\n{p} of {len(results)} passed. Results written to {OUT}")
