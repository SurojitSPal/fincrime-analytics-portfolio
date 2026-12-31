"""ARGUS MuleHunter parallel run - step 3: put the two side by side.

Plain words:
- flags():        who each side flags. Argus: its own hub rule (score 70+ or 5+ complaints, the dashboard's default).
                  MuleHunter-style (simulated): score 70+. Both cut-offs can be moved on screen.
- matrix():       the 2 x 2 agreement matrix: both flag, only MuleHunter-style flags, only Argus flags, neither.
- queue():        the disagreement queue for analysts: every account only one side flags, with Argus's network
                  reasons and the MuleHunter-style drivers next to each other, and what to check first.
- typology_mi():  pattern by pattern (needs an answer key): planted mules caught and missed by Argus, by the
                  simulated score and by both together, and false flags on the downstream or ordinary accounts of
                  that pattern. It shows where each method is weak, not just that two catch more than one.
- monthly_mi():   month by month: accounts, flags by each, overlap rate, and, where an answer key exists,
                  confirmed mules caught and missed by each (the champion / challenger view).

Nothing here decides anything. A flag opens a review; it never freezes an account.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

BOTH, MH_ONLY, ARGUS_ONLY, NEITHER = "Both flag", "Only MuleHunter-style flags", "Only Argus flags", "Neither flags"
CELLS = [BOTH, MH_ONLY, ARGUS_ONLY, NEITHER]
MH_CUT = 70.0


def flags(acc: pd.DataFrame, mh_cut: float = MH_CUT) -> pd.DataFrame:
    a = acc.copy()
    a["mh_flag"] = a["mh_score"] >= mh_cut
    a["argus_flag"] = a["argus_flag"].astype(bool)
    a["agreement"] = np.select(
        [a["argus_flag"] & a["mh_flag"], ~a["argus_flag"] & a["mh_flag"], a["argus_flag"] & ~a["mh_flag"]],
        [BOTH, MH_ONLY, ARGUS_ONLY], default=NEITHER)
    a["argus_reasons"] = a.apply(argus_reasons, axis=1)
    return a


def argus_reasons(r: pd.Series) -> str:
    """Argus's network reasons for one account, in plain words.
    The first three are Argus's own score signals (fan-in, complaints, speed). The rest are network context
    worked out in this pane from the same file (fan-out, cash-out, shared beneficiaries, layer)."""
    out = []
    if r["fan_in"] >= 2:
        out.append(f"fan-in from {int(r['fan_in'])} senders or victims")
    if r["complaints"] >= 2:
        out.append(f"in {int(r['complaints'])} complaints")
    m = r["minutes_to_move"]
    if pd.notna(m) and m <= 60:
        out.append(f"moved money on within {m:.0f} min")
    if r["fan_out"] >= 3:
        out.append(f"paid out to {int(r['fan_out'])} accounts")
    if r["cash_out_share"] >= 0.5:
        out.append(f"quick cash-out in {100 * r['cash_out_share']:.0f}% of its rows")
    if r["shared_beneficiary_with"] >= 1:
        out.append(f"shares a beneficiary with {int(r['shared_beneficiary_with'])} other account(s)")
    if pd.notna(r["first_layer"]) and r["first_layer"] >= 2:
        out.append(f"sits at layer {int(r['first_layer'])} of the trail")
    return "; ".join(out) or "no network signal (single complaint, nothing onward)"


def matrix(a: pd.DataFrame) -> pd.DataFrame:
    """2 x 2 counts: rows = Argus, columns = MuleHunter-style (simulated)."""
    t = pd.crosstab(a["argus_flag"].map({True: "Argus flags", False: "Argus does not flag"}),
                    a["mh_flag"].map({True: "MH-style flags", False: "MH-style does not flag"}))
    t = t.reindex(index=["Argus flags", "Argus does not flag"], columns=["MH-style flags", "MH-style does not flag"],
                  fill_value=0)
    return t


def check_first(r: pd.Series) -> str:
    """What an analyst looks at first, for a disagreement. Plain prompts, not decisions."""
    if r["agreement"] == MH_ONLY:
        if r["complaints"] <= 1:
            return ("Behaviour looks mule-like but the network is thin. Look for its next complaint or a link to a "
                    "flagged hub before acting; watchlist if nothing joins up.")
        return "Behaviour flag with some network support. Trace its sender and receiver; check the account profile."
    if r["agreement"] == ARGUS_ONLY:
        if r["cash_out_share"] >= 0.5:
            return ("Network flag, money cashed out rather than moved on. Check ATM/AePS locations and timings; "
                    "the behaviour score may not see cash-outs that leave no onward trail.")
        if pd.isna(r["minutes_to_move"]) or r["minutes_to_move"] > 24 * 60:
            return ("Many complaints but money sits still. Could be a collector holding funds, or a genuine "
                    "merchant with disputes. Read the complaint narratives first.")
        return "Network flag the behaviour score rates lower. Compare its trail with the flagged accounts it touches."
    return ""


def queue(a: pd.DataFrame, show_ids: bool = False) -> pd.DataFrame:
    """The disagreement queue: accounts only one side flags, the bigger gap between the two scores first."""
    q = a[a["agreement"].isin([MH_ONLY, ARGUS_ONLY])].copy()
    if q.empty:
        return q
    q["score_gap"] = (q["mh_score"] - q["argus_score"]).abs().round(1)
    q["check_first"] = q.apply(check_first, axis=1)
    q["account"] = q["account_id"].astype(str) if show_ids else q["account_id"].astype(str).map(mask)
    cols = ["batch", "account", "agreement", "argus_score", "mh_score", "score_gap", "argus_reasons", "mh_drivers",
            "check_first"]
    if "confirmed_mule" in q and q["confirmed_mule"].notna().any():
        cols.append("confirmed_mule")
    return q.sort_values(["score_gap", "account"], ascending=[False, True])[cols].reset_index(drop=True)


def mask(account_id: str) -> str:
    s = str(account_id)
    return "XXXX" + s[-4:] if len(s) > 4 else s


def _month(a: pd.DataFrame) -> pd.Series:
    d = pd.to_datetime(a["first_complaint"], errors="coerce")
    return d.dt.strftime("%Y-%m").fillna("No date")


def monthly_mi(a: pd.DataFrame) -> pd.DataFrame:
    """One row per month of first complaint. Overlap rate = both flag / either flags."""
    a = a.copy()
    a["month"] = _month(a)
    has_key = "confirmed_mule" in a and a["confirmed_mule"].notna().all()
    rows = []
    for m, g in a.groupby("month", sort=True):
        either = int((g["argus_flag"] | g["mh_flag"]).sum())
        both = int((g["argus_flag"] & g["mh_flag"]).sum())
        r = {"month": m, "accounts": len(g), "argus_flags": int(g["argus_flag"].sum()), "mh_flags": int(g["mh_flag"].sum()),
             "both": both, "only_mh": int((~g["argus_flag"] & g["mh_flag"]).sum()),
             "only_argus": int((g["argus_flag"] & ~g["mh_flag"]).sum()),
             "overlap_rate_pct": round(100 * both / either, 1) if either else None}
        if has_key:
            c = g["confirmed_mule"].astype(bool)
            r.update({"confirmed_mules": int(c.sum()),
                      "argus_caught": int((g["argus_flag"] & c).sum()), "mh_caught": int((g["mh_flag"] & c).sum()),
                      "missed_by_argus": int((~g["argus_flag"] & c).sum()), "missed_by_mh": int((~g["mh_flag"] & c).sum()),
                      "missed_by_both": int((~g["argus_flag"] & ~g["mh_flag"] & c).sum()),
                      "argus_false_flags": int((g["argus_flag"] & ~c).sum()), "mh_false_flags": int((g["mh_flag"] & ~c).sum())})
        rows.append(r)
    return pd.DataFrame(rows)


def champion_challenger(a: pd.DataFrame) -> pd.DataFrame | None:
    """Whole-run scorecard for each side and for 'either flags' (the parallel run). Needs an answer key."""
    if "confirmed_mule" not in a or a["confirmed_mule"].isna().any():
        return None
    c = a["confirmed_mule"].astype(bool)
    out = []
    for name, f in (("Argus (champion)", a["argus_flag"]), ("MuleHunter-style, simulated (challenger)", a["mh_flag"]),
                    ("Parallel run: either flags", a["argus_flag"] | a["mh_flag"]),
                    ("Both must agree", a["argus_flag"] & a["mh_flag"])):
        tp, fp = int((f & c).sum()), int((f & ~c).sum())
        out.append({"view": name, "flags": int(f.sum()), "confirmed_caught": tp, "confirmed_missed": int(c.sum()) - tp,
                    "false_flags": fp, "catch_rate_pct": round(100 * tp / c.sum(), 1) if c.sum() else None,
                    "precision_pct": round(100 * tp / f.sum(), 1) if f.sum() else None})
    return pd.DataFrame(out)


def typology_mi(a: pd.DataFrame, order: list | None = None) -> pd.DataFrame | None:
    """One row per typology. Needs the answer key's typology column; None without one.
    Catch rates count planted (confirmed) mules only. False flags count flagged accounts of that typology that
    the key does not confirm (downstream one-off accounts, or ordinary accounts in the last row)."""
    if "typology" not in a or a["typology"].isna().any():
        return None
    rows = []
    for t, g in a.groupby("typology", sort=False):
        c = g["confirmed_mule"].astype(bool)
        n = int(c.sum())
        ar, mh = g["argus_flag"], g["mh_flag"]
        either = ar | mh

        def rate(f):
            return round(100 * int((f & c).sum()) / n, 1) if n else None
        rows.append({"typology": t, "planted_mules": n, "argus_caught": int((ar & c).sum()),
                     "mh_caught": int((mh & c).sum()), "either_caught": int((either & c).sum()),
                     "argus_catch_pct": rate(ar), "mh_catch_pct": rate(mh), "either_catch_pct": rate(either),
                     "missed_by_argus": int((~ar & c).sum()), "missed_by_mh": int((~mh & c).sum()),
                     "missed_by_both": int((~either & c).sum()),
                     "other_accounts": int((~c).sum()), "argus_false_flags": int((ar & ~c).sum()),
                     "mh_false_flags": int((mh & ~c).sum())})
    t = pd.DataFrame(rows)
    if order:
        t["_o"] = t["typology"].map({k: i for i, k in enumerate(order)}).fillna(len(order))
        t = t.sort_values("_o").drop(columns="_o")
    return t.reset_index(drop=True)


def typology_findings(t: pd.DataFrame) -> list[str]:
    """Plain-words lines: where each side is weaker than the other (planted typologies only)."""
    out = []
    for _, r in t[t["planted_mules"] > 0].iterrows():
        if r["argus_caught"] > r["mh_caught"]:
            out.append(f"{r['typology']}: Argus caught {r['argus_caught']} of {r['planted_mules']}, the simulated score "
                       f"{r['mh_caught']}. Weak spot for the behaviour score.")
        elif r["mh_caught"] > r["argus_caught"]:
            out.append(f"{r['typology']}: the simulated score caught {r['mh_caught']} of {r['planted_mules']}, Argus "
                       f"{r['argus_caught']}. Weak spot for Argus.")
        else:
            out.append(f"{r['typology']}: both caught {r['argus_caught']} of {r['planted_mules']}.")
    for _, r in t[t["mh_false_flags"] + t["argus_false_flags"] > 0].iterrows():
        out.append(f"{r['typology']}: false flags, Argus {r['argus_false_flags']}, simulated score {r['mh_false_flags']} "
                   f"(accounts the answer key does not call mules).")
    return out
