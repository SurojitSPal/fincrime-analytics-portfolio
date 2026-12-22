"""ARGUS Power BI extract: make the CSV files the Power BI MI report reads.

Run from the argus/powerbi folder (Anaconda Prompt or the Open_ARGUS_PowerBI.bat launcher):
    python build_powerbi_data.py

What it does, in plain words
1. Makes a SYNTHETIC NCRP-style file with the repo's own generator
   (argus/generator/generate_ncrp_dump.py). Every value is invented.
2. Runs it through the SAME engine the ARGUS dashboard uses (dashboard/engine.py):
   cleaning, the money-trail builder and the Phase 3 hub score. So the report and the
   dashboard agree on the same file.
3. Writes five small tables (a "star schema") to argus/powerbi/data/:
     fact_complaints.csv   one row per complaint (date, place, fraud type, loss, outcome)
     fact_trail_steps.csv  one row per account per layer (what the bank did, how fast)
     dim_accounts.csv      one row per account, MASKED (Hub01, Acct0001), with score and risk band
     dim_dates.csv         one row per day (month, quarter, week)
     dim_districts.csv     one row per state + district
   plus build_log.csv (what was built and when).

SYNTHETIC-ONLY GUARD
The script stops if the input does not look synthetic: every acknowledgement number must start
with SYN and every IFSC code with SYNB (the generator's made-up bank). A real NCRP export never
passes this check, so it can never reach the Power BI files or GitHub by mistake.
Real account numbers are never written out: accounts appear only as Hub01 / Acct0001 labels.
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ARGUS = HERE.parent
DATA_OUT = HERE / "data"
WORK = HERE / "_work"                      # scratch, never committed (see .gitignore here)
sys.path.insert(0, str(ARGUS / "dashboard"))
import engine as E  # noqa: E402  (dashboard engine: same cleaning and scoring as the dashboard)

ACTION_GROUPS = ARGUS / "dashboard" / "reference" / "ncrp_action_groups.csv"
STAGE_ORDER = {"Held": 1, "Moved on": 2, "Cashed out": 3, "Sent back (reassigned)": 4, "Other / no money action": 5,
               "No action recorded": 6}
BANDS = [(70, "High", 1), (40, "Medium", 2), (0, "Low", 3)]   # score >= 70 High, 40-69 Medium, under 40 Low


class NotSyntheticError(RuntimeError):
    pass


# ----------------------------------------------------------------------------- input
def make_synthetic(seed: int, complaints: int, periods: int, weeks_per_period: int = 4) -> Path:
    """Run the repo's generator once per 4-week period into _work/ (never into argus/data) and stack the results.

    Why several runs: one run re-uses the same 68 first-layer accounts for every complaint, so over a whole year
    almost every account would pass the five-complaint hub rule. A fresh run per period gives each period its own
    mule accounts (as happens when mules are frozen and replaced), so the hub KRI stays meaningful.
    Period p is moved p x 4 weeks later; acknowledgement numbers get a period prefix so they never repeat."""
    from datetime import datetime as _dt, timedelta as _td
    spec = importlib.util.spec_from_file_location("gen_dump", ARGUS / "generator" / "generate_ncrp_dump.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    WORK.mkdir(exist_ok=True)
    gen.OUT_DIR = WORK
    per = max(1, complaints // periods)
    parts = []
    for p in range(periods):
        offset = _td(weeks=weeks_per_period * p)
        gen.datetime = lambda y, m, d, _o=offset: _dt(y, m, d) + _o     # moves the generator's fixed start date
        gen.main(seed * 100 + p, per, weeks_per_period)
        part = pd.read_csv(WORK / "synthetic_ncrp_dump.csv", dtype=object)
        n = part["Acknowledgement No."].str.slice(3).astype("int64") - 31226000000000
        part["Acknowledgement No."] = "SYN" + (31226000000000 + p * 100000 + n).astype(str)
        parts.append(part)
    out = WORK / "synthetic_year_dump.csv"
    pd.concat(parts, ignore_index=True).to_csv(out, index=False)
    return out


def assert_synthetic(raw: pd.DataFrame) -> None:
    """Refuse anything that is not the generator's made-up data."""
    need = ["Acknowledgement No.", "IFSC Code"]
    miss = [c for c in need if c not in raw.columns]
    if miss:
        raise NotSyntheticError(f"Input has no {', '.join(miss)} column, so it cannot be checked as synthetic. Stopped.")
    ack = raw["Acknowledgement No."].astype(str).str.strip()
    ifsc = raw["IFSC Code"].fillna("").astype(str).str.strip()
    bad_ack = int((~ack.str.startswith("SYN")).sum())
    bad_ifsc = int(((ifsc != "") & ~ifsc.str.upper().str.startswith("SYNB")).sum())
    if bad_ack or bad_ifsc or len(raw) == 0:
        raise NotSyntheticError(
            f"Real-data check failed: {bad_ack} acknowledgement numbers do not start with SYN and {bad_ifsc} IFSC codes "
            f"do not start with SYNB. This script only accepts the synthetic generator's output. Nothing was written.")


# ----------------------------------------------------------------------------- build
def band_of(score: float):
    for cut, name, order in BANDS:
        if score >= cut:
            return name, order
    return "Low", 3


def build(raw: pd.DataFrame, source_label: str):
    assert_synthetic(raw)
    raw = raw.astype(object).reset_index(drop=True)
    # Keep whole months only, so the last month never shows a false drop (MI runs "to month end").
    cdate = E._clean_ts(raw["Complaint Date"]).groupby(E._clean_id(raw["Acknowledgement No."])).transform("min")
    end = cdate.max()
    if pd.notna(end) and (end + pd.Timedelta(days=1)).month == end.month:
        raw = raw[~(cdate >= end.to_period("M").start_time)].reset_index(drop=True)

    # 1. Dashboard engine: clean, build transfers, score every account, apply the hub rule.
    mapping = E.guess_mapping(raw.columns)
    ds = E.prepare(raw, mapping)
    scores = E.score_accounts(ds.hops, ds.ncrp)
    scores, alias = E.apply_hub_rule(scores)

    # 2. Accounts dimension, masked. Hubs keep the dashboard's Hub01.. labels; others get Acct0001..
    s = scores.copy()
    others = s[~s["is_hub"]].sort_values("account_id")["account_id"].tolist()
    width = max(4, len(str(len(others))))
    s["account_label"] = s["hub_label"]
    s.loc[~s["is_hub"], "account_label"] = s.loc[~s["is_hub"], "account_id"].map(
        {a: f"Acct{i:0{width}d}" for i, a in enumerate(others, 1)})
    s["risk_band"], s["risk_band_order"] = zip(*s["mule_hub_score"].map(band_of))

    # home branch of each account (IFSC of its rows; synthetic SYNB codes)
    acct_clean = E._clean_id(raw["Account Number"])
    branch = (pd.DataFrame({"a": acct_clean, "b": raw["IFSC Code"]}).dropna()
              .groupby("a")["b"].agg(lambda x: x.mode().iloc[0] if len(x.mode()) else None))
    s["branch_ifsc"] = s["account_id"].map(branch).fillna("Not at a SYNB branch")
    dim_accounts = pd.DataFrame({
        "AccountLabel": s["account_label"],
        "IsHub": s["is_hub"].astype(bool),
        "AccountRole": np.where(s["is_hub"], "Hub (flagged)", "Other account"),
        "MuleHubScore": s["mule_hub_score"].round(1),
        "RiskBand": s["risk_band"],
        "RiskBandOrder": s["risk_band_order"],
        "DistinctComplaints": s["distinct_complaint_count"].astype(int),
        "FanInUnique": s["fan_in_unique_count"].astype(int),
        "FastestDrainMinutes": (s["min_drain_seconds"] / 60).round(1),
        "BranchIFSC": s["branch_ifsc"],
    }).sort_values(["MuleHubScore", "AccountLabel"], ascending=[False, True])
    label_of = dict(zip(s["account_id"], s["account_label"]))
    hub_ids = set(s.loc[s["is_hub"], "account_id"])

    # 3. Trail steps: one row per file row (an account at one layer of one complaint).
    groups = pd.read_csv(ACTION_GROUPS).set_index("action")["group"].to_dict()
    action = raw["Action"].fillna("").astype(str).str.strip()
    reported_at = E._clean_ts(raw["Date & time of reporting / escalation"])
    taken_at = E._clean_ts(raw["Action Taken Date"])
    taken_by = raw.get("Action Taken by", pd.Series([""] * len(raw))).fillna("").astype(str).str.strip()
    minutes = ((taken_at - reported_at).dt.total_seconds() / 60).round(1)
    minutes = minutes.where(minutes >= 0)
    route = np.where(taken_at.isna(), "No action taken",
                     np.where(taken_by.str.upper().str.contains("API"), "API (automatic)", "Manual"))
    steps = pd.DataFrame({
        "StepID": np.arange(1, len(raw) + 1),
        "ComplaintID": E._clean_id(raw["Acknowledgement No."]),
        "Layer": E.parse_layer(raw["Layers"]).fillna(0).astype(int),
        "AccountLabel": acct_clean.map(label_of),
        "IsHubAccount": acct_clean.isin(hub_ids),
        "Action": action.replace("", "(blank)"),
        "Stage": action.map(lambda a: groups.get(a, "No action recorded") if a else "No action recorded"),
        "Amount": E._clean_amount(raw["Transaction Amount"]).round(2),
        "OnwardAmount": E._clean_amount(raw["Money transfer TO Amount"]).round(2),
        "StepDate": E._clean_ts(raw["Transaction Date"]).dt.normalize(),
        "ResponseMinutes": minutes,
        "ResponseRoute": route,
        "BranchIFSC": raw["IFSC Code"].fillna("").astype(str).str.strip().replace("", None),
    })
    steps["StageOrder"] = steps["Stage"].map(STAGE_ORDER).fillna(9).astype(int)
    steps = steps[steps["ComplaintID"].notna()]
    steps = steps.drop_duplicates(subset=[c for c in steps.columns if c != "StepID"])   # the generator's one duplicate line
    steps["Within60Min"] = steps["ResponseMinutes"] <= 60

    # 4. Complaints fact: one row per complaint, from the engine's complaint table.
    c = ds.complaints.copy()
    first = (steps.sort_values(["ComplaintID", "Layer", "StepID"]).groupby("ComplaintID").head(1).set_index("ComplaintID"))
    last = (steps.sort_values(["ComplaintID", "Layer", "StepID"]).groupby("ComplaintID").tail(1).set_index("ComplaintID"))
    reached_hub = steps.groupby("ComplaintID")["IsHubAccount"].any()
    held = steps[steps["Stage"] == "Held"].groupby("ComplaintID")["Amount"].sum()
    cashed = steps[steps["Stage"] == "Cashed out"].groupby("ComplaintID")["Amount"].sum()
    first_resp = steps.dropna(subset=["ResponseMinutes"]).sort_values(["ComplaintID", "Layer"]).groupby("ComplaintID").head(1) \
        .set_index("ComplaintID")
    mode = raw.assign(_c=E._clean_id(raw["Acknowledgement No."])).groupby("_c")["Mode of Payment"].agg(E._first_valid)
    reported = pd.to_datetime(c["reported"], errors="coerce").dt.normalize()
    c_out = pd.DataFrame({
        "ComplaintID": c["complaint_id"],
        "ReportedDate": reported,
        "DistrictKey": (c["state"].fillna("Unknown") + " | " + c["district"].fillna("Unknown")),
        "FraudType": c["subcategory"].fillna("Not given"),
        "PaymentMode": c["complaint_id"].map(mode).fillna("Not given"),
        "ModusOperandi": c["modus"].fillna("Not given"),
        "ReportedLoss": c["loss"].round(2),
        "LayersReached": c["max_layer"].fillna(0).astype(int),
        "MoneyMovedOn": c["has_onward"].astype(bool),
        "ReachedHub": c["complaint_id"].map(reached_hub).fillna(False).astype(bool),
        "FinalStage": c["complaint_id"].map(last["Stage"]).fillna("No action recorded"),
        "AmountHeld": c["complaint_id"].map(held).fillna(0.0).round(2),
        "AmountCashedOut": c["complaint_id"].map(cashed).fillna(0.0).round(2),
        "FirstResponseMinutes": c["complaint_id"].map(first_resp["ResponseMinutes"]),
        "FirstResponseRoute": c["complaint_id"].map(first_resp["ResponseRoute"]).fillna("No action taken"),
        "Layer1BranchIFSC": c["complaint_id"].map(first["BranchIFSC"]),
    })
    c_out = c_out.dropna(subset=["ReportedDate"]).sort_values(["ReportedDate", "ComplaintID"])
    steps = steps[steps["ComplaintID"].isin(set(c_out["ComplaintID"]))]

    # 5. Districts and dates.
    dk = c_out["DistrictKey"].drop_duplicates().sort_values()
    dim_districts = pd.DataFrame({"DistrictKey": dk, "State": dk.str.split(" | ", regex=False).str[0],
                                  "District": dk.str.split(" | ", regex=False).str[1]})
    lo = min(c_out["ReportedDate"].min(), steps["StepDate"].min())
    hi = max(c_out["ReportedDate"].max(), steps["StepDate"].max())
    days = pd.date_range(lo.to_period("M").start_time, hi.to_period("M").end_time.normalize(), freq="D")
    dim_dates = pd.DataFrame({
        "Date": days, "Year": days.year, "MonthNumber": days.month, "Month": days.strftime("%b"),
        "YearMonth": days.strftime("%Y-%m"), "MonthStart": days.to_period("M").start_time,
        "Quarter": "Q" + days.quarter.astype(str), "WeekStart": days - pd.to_timedelta(days.weekday, unit="D"),
        "Weekday": days.strftime("%a"), "WeekdayNumber": days.weekday + 1,
    })

    log = pd.DataFrame([{
        "BuiltAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "Source": source_label,
        "Complaints": len(c_out), "TrailSteps": len(steps), "Accounts": len(dim_accounts),
        "HubAccounts": int(dim_accounts["IsHub"].sum()), "FirstDate": lo.date(), "LastDate": hi.date(),
        "RealDataCheck": "passed: every acknowledgement starts SYN, every IFSC starts SYNB",
        "EngineNotes": " | ".join(ds.notes),
    }])
    return {"fact_complaints": c_out, "fact_trail_steps": steps, "dim_accounts": dim_accounts,
            "dim_dates": dim_dates, "dim_districts": dim_districts, "build_log": log}


def write(tables: dict, out: Path = DATA_OUT) -> None:
    out.mkdir(exist_ok=True)
    for name, df in tables.items():
        df = df.copy()
        for col in df.columns:
            if pd.api.types.is_datetime64_any_dtype(df[col]):
                df[col] = df[col].dt.strftime("%Y-%m-%d")
            elif df[col].dtype == bool:
                df[col] = df[col].map({True: "TRUE", False: "FALSE"})
        df.to_csv(out / f"{name}.csv", index=False, encoding="utf-8")


def main(argv=None):
    p = argparse.ArgumentParser(description="Build the ARGUS Power BI CSV extract from synthetic data.")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--complaints", type=int, default=1500)
    p.add_argument("--periods", type=int, default=12, help="4-week periods from 5 Jan 2026 (12 = to late Nov 2026)")
    p.add_argument("--input", help="a SYNTHETIC NCRP-style CSV made by the generator (optional; checked before use)")
    a = p.parse_args(argv)
    if a.input:
        src = Path(a.input)
        label = f"synthetic file {src.name}"
    else:
        src = make_synthetic(a.seed, a.complaints, a.periods)
        label = f"generate_ncrp_dump.py seed={a.seed} complaints={a.complaints} periods={a.periods}x4 weeks"
    raw = pd.read_csv(src, dtype=object)
    try:
        tables = build(raw, label)
    except NotSyntheticError as e:
        print("STOPPED:", e)
        return 2
    write(tables)
    lg = tables["build_log"].iloc[0]
    print(f"Real-data check passed. Wrote {lg.Complaints} complaints, {lg.TrailSteps} trail steps, "
          f"{lg.Accounts} accounts ({lg.HubAccounts} hubs), {lg.FirstDate} to {lg.LastDate}, to {DATA_OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
