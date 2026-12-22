"""Threshold trade-off and reviewer results, worked out in pandas (shared by the app and the checks)."""
from __future__ import annotations

import pandas as pd


def label_pairs(pairs: pd.DataFrame, answer: pd.DataFrame) -> pd.DataFrame:
    """Add is_true: the pair is the customer's real list entry (only true-match customers have one)."""
    a = answer[["customer_id", "truth", "case_type", "true_list", "true_ref"]].copy()
    a["true_ref"] = a["true_ref"].astype(str)
    p = pairs.merge(a, on="customer_id", how="left")
    p["is_true"] = (p["truth"] == "match") & (p["list"] == p["true_list"]) & (p["list_ref"].astype(str) == p["true_ref"])
    return p


def at_threshold(lp: pd.DataFrame, t: int, use_dob: bool = False) -> dict:
    col = "score_with_dob" if use_dob else "score"
    alerts = lp[lp[col] >= t]
    true_cust = lp.loc[lp["is_true"], "customer_id"].nunique()
    caught = alerts.loc[alerts["is_true"], "customer_id"].nunique()
    return dict(threshold=t, alerts=len(alerts), customers_alerted=alerts["customer_id"].nunique(),
                false_positives=int((~alerts["is_true"]).sum()), true_hits=caught, missed_hits=true_cust - caught,
                true_matches=true_cust)


def curve(lp: pd.DataFrame, lo: int = 70, hi: int = 100, use_dob: bool = False) -> pd.DataFrame:
    return pd.DataFrame([at_threshold(lp, t, use_dob) for t in range(lo, hi + 1)])


def alerts_table(lp: pd.DataFrame, customers: pd.DataFrame, watch: pd.DataFrame, t: int, use_dob: bool = False) -> pd.DataFrame:
    col = "score_with_dob" if use_dob else "score"
    a = lp[lp[col] >= t].copy()
    a["alert_id"] = "SA-" + a["customer_id"].str[-5:] + "-" + a["list"] + "-" + a["list_ref"].astype(str)
    a = a.merge(customers, on="customer_id", how="left")
    prim = watch[watch["name_kind"] == "primary"].drop_duplicates(["list", "list_ref"])
    prim = prim[["list", "list_ref", "name", "party_type", "program", "dob", "nationality", "listed_on"]].rename(
        columns={"name": "list_primary_name", "party_type": "list_party_type", "dob": "list_dob",
                 "nationality": "list_nationality"})
    a = a.merge(prim, on=["list", "list_ref"], how="left")
    return a.sort_values([col, "customer_id"], ascending=[False, True]).reset_index(drop=True)


def reviewer_results(log: pd.DataFrame, lp: pd.DataFrame) -> dict:
    """Compare the reviewer's latest decision on each alert with the answer key."""
    if log.empty:
        return {}
    last = log.sort_values("decided_utc").drop_duplicates("alert_id", keep="last")
    key = lp[["customer_id", "list", "list_ref", "is_true"]].copy()
    key["list_ref"] = key["list_ref"].astype(str)
    m = last.merge(key, on=["customer_id", "list", "list_ref"], how="left")
    m["is_true"] = m["is_true"].fillna(False).astype(bool)
    esc = m["decision"] == "Escalate"
    return dict(decided=len(m), escalated=int(esc.sum()), cleared=int((~esc).sum()),
                correct_escalations=int((esc & m["is_true"]).sum()),
                wrong_escalations=int((esc & ~m["is_true"]).sum()),
                wrongly_cleared=int((~esc & m["is_true"]).sum()),
                accuracy=float(((esc & m["is_true"]) | (~esc & ~m["is_true"])).mean()),
                table=m)
