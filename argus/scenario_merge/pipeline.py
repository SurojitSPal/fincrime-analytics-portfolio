"""Builds everything in one go:  python pipeline.py      (about 3 to 5 minutes on a laptop)

1. Test bank A (61 days) with every pattern planted  ->  run the library's 200 scenarios  ->  measure overlap  ->  merge.
2. Test bank B (Jul to Dec 2026) with one typology per merged scenario  ->  run again  ->  monthly MI.
3. Writes the answers to results/ (small files, kept in git) and the raw test data to data/ (big, git ignores it).

Synthetic data only. Never point it at real data.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pandas as pd

import mi as MI
import overlap as O
import scenario_library

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("ARGUS_SM_DATA", HERE / "data"))
RESULTS = Path(os.environ.get("ARGUS_SM_RESULTS", HERE / "results"))


def run(n_genuine: int = 1200, mi_months: int = MI.MI_MONTHS, log=print) -> dict:
    t0 = time.time()
    cal, mid = DATA / "calibration", DATA / "mi"
    RESULTS.mkdir(parents=True, exist_ok=True)
    log("1/5 Building test bank A (61 days, every pattern planted)...")
    info_a = O.build_calibration(cal, n_genuine=n_genuine)
    log(f"    {info_a}")
    log("2/5 Running the library's 200 scenarios on it...")
    al_a = O.run_engine(cal, O.CAL_START)
    al_a.to_csv(cal / "alerts_200.csv", index=False)
    log(f"    {len(al_a):,} alerts from {al_a.scenario_no.nunique()} scenarios")
    log("3/5 Measuring overlap and merging...")
    finals, register, pairs, _ = O.merge(al_a)
    finals.to_csv(RESULTS / "merged_scenarios.csv", index=False)
    register.to_csv(RESULTS / "merge_register.csv", index=False)
    pairs.to_csv(RESULTS / "overlap_pairs.csv", index=False)
    cat = pd.DataFrame(scenario_library.catalogue())
    mp = {int(s): f.merged_id for f in finals.itertuples(index=False) for s in str(f.members).split(";")}
    cat["merged_into"] = cat.no.map(mp)
    cat[["no", "name", "family_name", "typology", "description", "merged_into"]].to_csv(RESULTS / "original_200_mapping.csv", index=False)
    log(f"    200 scenarios -> {len(finals)} merged scenarios")
    log(f"4/5 Building test bank B ({mi_months} months, one typology per merged scenario) and running it...")
    info_b = MI.build_mi_bank(finals, mid, n_genuine=n_genuine, n_months=mi_months)
    log(f"    {info_b}")
    al_b = O.run_engine(mid, MI.MI_START)
    log(f"    {len(al_b):,} alerts")
    log("5/5 Monthly MI...")
    acc_b = pd.read_csv(mid / "accounts.csv", keep_default_na=False)
    per, lib = MI.monthly(al_b, acc_b, finals)
    per.to_csv(RESULTS / "mi_monthly_by_scenario.csv", index=False)
    lib.to_csv(RESULTS / "mi_monthly_library.csv", index=False)
    planted = acc_b[acc_b.role != "genuine"].groupby(["typology", "role", "planted_month"]).size().rename("accounts").reset_index()
    planted.to_csv(RESULTS / "planted_typologies.csv", index=False)
    summary = {"built_on": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"), "original_scenarios": 200,
               "merged_scenarios": int(len(finals)), "kept_alone": int((finals.n_members == 1).sum()),
               "test_bank_a": info_a, "test_bank_b": info_b, "library_copy": scenario_library.check_drift(),
               "test_alerts_before": int(register.test_alerts_before.sum()),
               "test_alerts_after": int(register.test_alerts_after.sum()), "seconds": round(time.time() - t0)}
    (RESULTS / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    write_pack(RESULTS)
    log(f"Done in {summary['seconds']} s. Results in {RESULTS}")
    return summary


def write_pack(res: Path = RESULTS) -> Path:
    """One Excel file with every table, for the MI pack."""
    out = res / "Scenario_MI_pack.xlsx"
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        for sheet, f in (("Library by month", "mi_monthly_library.csv"), ("Scenario by month", "mi_monthly_by_scenario.csv"),
                         ("Merged scenarios", "merged_scenarios.csv"), ("Merge register", "merge_register.csv"),
                         ("200 to merged map", "original_200_mapping.csv")):
            df = pd.read_csv(res / f)
            df.to_excel(xw, sheet_name=sheet, index=False)
            ws = xw.sheets[sheet]
            ws.freeze_panes = "A2"
            for col in ws.columns:
                width = min(60, max(10, *(len(str(c.value)) for c in col[:200] if c.value is not None)))
                ws.column_dimensions[col[0].column_letter].width = width + 2
    return out


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1200
    run(n_genuine=n)
