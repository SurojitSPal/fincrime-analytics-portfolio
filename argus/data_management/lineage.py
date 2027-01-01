"""Sub-tab 2, Lineage: which column feeds which score signal, and what a failed rule affects. Looks only."""
from __future__ import annotations

import pandas as pd

import core
import quality as Q
from core import E

FAN, CNT, SPD = "Fan-in", "Complaint count", "Pass-through speed"

# field -> (how it is cleaned, score signals it feeds, screens and reports it feeds)
FLOW = {
    "complaint_id": ("Trimmed; rows without it are dropped", [CNT, FAN], "Complaint totals, money trail"),
    "to_account": ("Trimmed text", [FAN, CNT, SPD], "Hub list, hub map, investigator view"),
    "from_account": ("Trimmed text", [FAN, SPD], "Money flow"),
    "onward_account": ("Matched to the next layer's account", [FAN, SPD], "Money flow, transfer chain"),
    "hop_sequence": ("Number taken from the text", [FAN, SPD], "Layer chart, transfer chain"),
    "utr": ("Backup match between layers", [FAN, SPD], "Transfer chain"),
    "onward_utr": ("Backup match between layers", [FAN, SPD], "Transfer chain"),
    "timestamp": ("Read as day-first date and time", [SPD], "Trends, hour heatmap"),
    "amount": ("Commas and Rs removed; must be above zero to count", [FAN, CNT, SPD], "Money totals, Benford check"),
    "onward_amount": ("Commas and Rs removed; must be above zero to count", [FAN, SPD], "Money flow"),
    "victim_state": ("Matched to the map's state list", [], "State map, hotspot list"),
    "victim_district": ("Matched to the district list", [], "District map"),
    "reported_date": ("Read as a date", [], "Date filter"),
    "disputed": ("Commas and Rs removed", [], "Disputed money totals"),
    "channel": ("Upper case", [], "Payment mode chart"),
    "action": ("Trimmed text", [], "Action chart"),
    "subcategory": ("Trimmed text", [], "Category table and filter"),
    "modus": ("Trimmed text", [], "Category table and filter"),
    "escalation_date": ("Read as a date", [], "Response time"),
    "action_date": ("Read as a date", [], "Response time"),
}


def weights() -> dict:
    return {FAN: E.FAN_IN_WEIGHT, CNT: E.COMPLAINT_WEIGHT, SPD: E.VELOCITY_WEIGHT}


def hub_rule() -> str:
    return (f"Hub if score is {E.DEFAULT_SCORE_CUTOFF} or more, or the account has "
            f"{E.DEFAULT_COMPLAINT_CUTOFF} or more complaints")


def signals_for(columns) -> list:
    w = weights()
    fields = list(FLOW) if columns == ["all"] else columns
    hit = {s for c in fields for s in FLOW.get(c, ("", [], ""))[1]}
    return [s for s in w if s in hit]


def outputs_for(columns) -> str:
    if columns == ["all"]:
        return "Every screen and total"
    seen: list = []
    for c in columns:
        for part in FLOW.get(c, ("", [], ""))[2].split(", "):
            if part and part not in seen:
                seen.append(part)
    return ", ".join(seen)


def column_map(f: core.Loaded) -> pd.DataFrame:
    w = weights()
    rows = []
    for fld, (clean, sig, out) in FLOW.items():
        if not f.has(fld):
            continue
        rows.append({"Column in your file": f.label(fld), "Cleaning step": clean,
                     "Score signal": ", ".join(f"{s} ({w[s]:g})" for s in sig) or "None",
                     "Also feeds": out})
    return pd.DataFrame(rows)


def impact(f: core.Loaded, results, hubs: set | None = None) -> pd.DataFrame:
    """Failed rules ranked by what they can do to detection, then by rows that touch a current hub."""
    hubs = hubs or set()
    hub_keys = set(Q.keys(pd.Series(sorted(hubs), dtype=object)).dropna()) if hubs else set()
    acc = Q.keys(f.col("to_account"))
    rows = []
    for r in results:
        if r.verdict != "FAIL":
            continue
        sig = signals_for(r.columns)
        rows.append({"Rule": r.rule_id, "Check": r.rule, "Rows failed": r.exceptions,
                     "Rows on a current hub": int(sum(acc.iloc[i] in hub_keys for i in r.rows)),
                     "Score signals affected": ", ".join(sig) or "None",
                     "Also affects": outputs_for(r.columns), "_score": len(sig)})
    if not rows:
        return pd.DataFrame(columns=["Rule", "Check", "Rows failed", "Rows on a current hub", "Score signals affected", "Also affects"])
    t = pd.DataFrame(rows)
    t["_any"] = t["_score"] > 0
    t = t.sort_values(["_any", "Rows on a current hub", "Rows failed"], ascending=False)
    return t.drop(columns=["_score", "_any"]).reset_index(drop=True)
