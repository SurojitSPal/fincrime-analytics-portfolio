"""Runs the parallel run on all 8 bundled demo sheets and saves the answers in results/.

    python run_all.py

Writes to results/: accounts_scored.csv, agreement_matrix.csv, disagreement_queue.csv, monthly_mi.csv, champion_challenger.csv,
typology_mi.csv, per_sheet_summary.csv. The Excel pack, MuleHunter_parallel_pack.xlsx, goes to state/ instead, which git ignores:
the repository's real-data check treats any new .xlsx as possible real data, so no workbook is committed.
Same files in, same results out (no randomness).
Synthetic data only. The MuleHunter-style score is simulated.
"""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

import compare as C
import loader as L
import simulated_mh as M

RESULTS = Path(os.environ.get("ARGUS_MHP_RESULTS", Path(__file__).resolve().parent / "results"))
PACK_DIR = Path(os.environ.get("ARGUS_MHP_STATE", Path(__file__).resolve().parent / "state"))   # git ignores it


def run(mh_cut: float = C.MH_CUT) -> dict:
    accs = [M.score(L.load_sample(p).accounts) for p in L.sample_files()]
    a = C.flags(pd.concat(accs, ignore_index=True), mh_cut)
    out = {
        "accounts_scored": a.drop(columns=["first_complaint"]).assign(first_complaint=a["first_complaint"].dt.date),
        "agreement_matrix": C.matrix(a).reset_index().rename(columns={"argus_flag": "Argus"}),
        "disagreement_queue": C.queue(a),
        "monthly_mi": C.monthly_mi(a),
        "champion_challenger": C.champion_challenger(a),
        "typology_mi": C.typology_mi(a, L.TYPOLOGY_ORDER),
    }
    per = []
    for b, g in a.groupby("batch", sort=True):
        c = g["confirmed_mule"].astype(bool)
        per.append({"sheet": b, "accounts": len(g), "both": int((g["agreement"] == C.BOTH).sum()),
                    "only_mh": int((g["agreement"] == C.MH_ONLY).sum()), "only_argus": int((g["agreement"] == C.ARGUS_ONLY).sum()),
                    "neither": int((g["agreement"] == C.NEITHER).sum()), "confirmed": int(c.sum()),
                    "argus_caught": int((g["argus_flag"] & c).sum()), "mh_caught": int((g["mh_flag"] & c).sum()),
                    "either_caught": int(((g["argus_flag"] | g["mh_flag"]) & c).sum()),
                    "argus_false": int((g["argus_flag"] & ~c).sum()), "mh_false": int((g["mh_flag"] & ~c).sum())})
    out["per_sheet_summary"] = pd.DataFrame(per)
    RESULTS.mkdir(parents=True, exist_ok=True)
    for name, df in out.items():
        df.to_csv(RESULTS / f"{name}.csv", index=False)
    PACK_DIR.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(PACK_DIR / "MuleHunter_parallel_pack.xlsx", engine="openpyxl") as xw:
        pd.DataFrame({"About": ["ARGUS MuleHunter parallel run on the 8 synthetic demo sheets.",
                                "The MuleHunter-style score is SIMULATED. MuleHunter.AI runs inside each bank and has no public API.",
                                "Synthetic data only. Leads, never verdicts."]}).to_excel(xw, sheet_name="About", index=False)
        for name, df in out.items():
            df.to_excel(xw, sheet_name=name[:31], index=False)
    return out


if __name__ == "__main__":
    o = run()
    print(o["per_sheet_summary"].to_string(index=False))
    print()
    print(o["champion_challenger"].to_string(index=False))
    print()
    print(o["typology_mi"].to_string(index=False))
    print(f"\nSaved in {RESULTS} (Excel pack in {PACK_DIR}, not committed)")
