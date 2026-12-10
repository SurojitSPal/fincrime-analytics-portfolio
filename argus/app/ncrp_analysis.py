"""
ARGUS Phase 7 - the counting rules behind the NCRP analysis page.

No Streamlit and no database code here: plain tables in, plain tables out,
so check_ncrp_analysis.py can test every rule on made-up rows.

Every cut-off (how many complaints, which layer, how many days, target
response time, score weights) is passed in by the page, where you set it.
Nothing here decides a threshold on its own.

What is in here:
- load_action_groups(): reads config/ncrp_action_groups.csv, which says which
  "Action" value counts as Held, Moved on, Cashed out and so on.
- complaints_view(): one row per acknowledgement number (= one complaint).
- weekly_by_type(): complaints and amounts per fraud type per week.
- money_by_layer() / funnel(): what happened to the money at a layer.
- response_times(): complaint reported -> first hold, split API / Manual.
- onward_links(): joins a "Money transfer TO" row to the next layer's row
  through the UTR fingerprint, to see how fast money left an account.
- watchlist(): ranks accounts on four signals and writes the reason.
- branch_hotspots(): accounts and complaints per IFSC at a chosen layer.

Investigative leads, never verdicts.
"""
from pathlib import Path

import pandas as pd

HELD = "Held"
MOVED = "Moved on"
CASHED = "Cashed out"
SENT_BACK = "Sent back (reassigned)"
OTHER = "Other / no money action"
NONE = "No action recorded"
GROUP_ORDER = [HELD, MOVED, CASHED, SENT_BACK, OTHER, NONE]


# ---------------------------------------------------------------------------
# Action groups
# ---------------------------------------------------------------------------
def load_action_groups(path):
    """CSV with columns action, group. Returns {action text (lower case): group}."""
    table = pd.read_csv(path, keep_default_na=False)
    return {str(a).strip().lower(): g.strip() for a, g in zip(table["action"], table["group"])}


def action_group(action, groups):
    """'Transaction put on hold' -> 'Held'. Blank -> 'No action recorded'.
    A value not in the CSV -> 'Other / no money action' (and the page lists it)."""
    if action is None or (isinstance(action, float) and pd.isna(action)) or not str(action).strip():
        return NONE
    return groups.get(str(action).strip().lower(), OTHER)


def unknown_actions(rows, groups):
    """Action values that are not in the CSV, so they can be added."""
    seen = rows["action"].dropna().astype(str).str.strip()
    seen = seen[seen != ""]
    return sorted(set(seen[~seen.str.lower().isin(groups)]))


def add_groups(rows, groups):
    r = rows.copy()
    r["group"] = r["action"].map(lambda a: action_group(a, groups))
    return r


# ---------------------------------------------------------------------------
# 1. Fraud types
# ---------------------------------------------------------------------------
def complaints_view(rows):
    """
    One row per complaint (acknowledgement number):
    fraud_type, complaint_date, week (Monday), state, district, reported_amount.
    reported_amount = Disputed Amount on the complaint's first-layer rows
    (Transaction Amount where Disputed Amount is blank).
    """
    if rows.empty:
        return pd.DataFrame(columns=["ack_no", "fraud_type", "complaint_date", "week",
                                     "state", "district", "reported_amount", "trail_depth"])
    r = rows.copy()
    r["amount"] = r["disputed_amount"].fillna(r["transaction_amount"])
    first_layer = r.groupby("ack_no")["layer"].transform("min")
    top = r[r["layer"].isna() | (r["layer"] == first_layer)]
    amounts = top.groupby("ack_no")["amount"].sum(min_count=1)

    def first(s):
        s = s.dropna()
        return s.iloc[0] if len(s) else None

    out = (r.sort_values(["ack_no", "layer"])
           .groupby("ack_no")
           .agg(fraud_type=("fraud_type", first), complaint_date=("complaint_date", first),
                state=("state", first), district=("district", first),
                trail_depth=("layer", "max"))
           .reset_index())
    out["reported_amount"] = out["ack_no"].map(amounts).fillna(0.0).astype(float)
    out["fraud_type"] = out["fraud_type"].fillna("(not recorded)")
    out["complaint_date"] = pd.to_datetime(out["complaint_date"])
    out["week"] = out["complaint_date"] - pd.to_timedelta(out["complaint_date"].dt.weekday, unit="D")
    return out


def weekly_by_type(complaints, top_n):
    """Complaints and reported amount per week per fraud type. Types outside the
    top_n by complaints are added up as 'Other types'."""
    c = complaints.dropna(subset=["week"])
    if c.empty:
        return pd.DataFrame(columns=["week", "fraud_type", "complaints", "reported_amount"])
    keep = c["fraud_type"].value_counts().index[:top_n]
    c = c.assign(fraud_type=c["fraud_type"].where(c["fraud_type"].isin(keep), "Other types"))
    return (c.groupby(["week", "fraud_type"])
            .agg(complaints=("ack_no", "nunique"), reported_amount=("reported_amount", "sum"))
            .reset_index())


# ---------------------------------------------------------------------------
# 2. Money trail
# ---------------------------------------------------------------------------
def money_by_layer(rows):
    """Per layer: rows, complaints, accounts and the amount that arrived there."""
    return (rows.dropna(subset=["layer"])
            .groupby("layer")
            .agg(rows=("ack_no", "size"), complaints=("ack_no", "nunique"),
                 accounts=("account_key", "nunique"), amount=("transaction_amount", "sum"))
            .reset_index().astype({"layer": int}))


def funnel(rows, layer):
    """
    At one layer, what happened to the money in each row, by action group.
    amount = Transaction Amount on that row (what arrived in the account).
    sent_onward = Money transfer TO Amount (only on Moved on rows).
    """
    at = rows[rows["layer"] == layer]
    out = (at.groupby("group")
           .agg(rows=("ack_no", "size"), complaints=("ack_no", "nunique"),
                amount=("transaction_amount", "sum"), sent_onward=("to_amount", "sum"))
           .reindex(GROUP_ORDER).fillna(0).reset_index())
    total = out["amount"].sum()
    out["share_of_amount"] = (out["amount"] / total * 100).round(1) if total else 0.0
    return out


def actions_detail(rows, layer):
    """Raw Action values at a layer, with their group, so nothing is hidden."""
    at = rows[rows["layer"] == layer]
    return (at.assign(action=at["action"].fillna("(blank)"))
            .groupby(["group", "action"])
            .agg(rows=("ack_no", "size"), amount=("transaction_amount", "sum"))
            .reset_index().sort_values(["group", "rows"], ascending=[True, False]))


# ---------------------------------------------------------------------------
# 3. Response time
# ---------------------------------------------------------------------------
def response_times(rows):
    """
    One row per complaint that has at least one hold with a time:
    start = 'Date & time of reporting / escalation' (Complaint Date at 00:00 if blank),
    first_hold = earliest Action Taken Date among Held rows,
    channel = API / Manual on that first-hold row,
    hours = first_hold - start.
    Complaints where the hold is recorded BEFORE the start are returned with
    problem='hold before report' and no hours, so they can be counted, not hidden.
    """
    held = rows[(rows["group"] == HELD) & rows["action_taken_at"].notna()].copy()
    if held.empty:
        return pd.DataFrame(columns=["ack_no", "start", "start_is_date_only", "first_hold",
                                     "channel", "hours", "problem", "week"])
    held = held.sort_values("action_taken_at").drop_duplicates("ack_no")
    start = pd.to_datetime(held["reported_at"])
    date_only = start.isna()
    start = start.fillna(pd.to_datetime(held["complaint_date"]))
    out = pd.DataFrame({
        "ack_no": held["ack_no"].values,
        "start": start.values,
        "start_is_date_only": date_only.values,
        "first_hold": pd.to_datetime(held["action_taken_at"]).values,
        "channel": held["action_by"].fillna("Not recorded").values,
    })
    hours = (out["first_hold"] - out["start"]).dt.total_seconds() / 3600
    out["problem"] = None
    out.loc[out["start"].isna(), "problem"] = "no report time or date"
    out.loc[hours < 0, "problem"] = "hold before report"
    out["hours"] = hours.where(out["problem"].isna())
    out["week"] = out["start"] - pd.to_timedelta(out["start"].dt.weekday, unit="D")
    out["week"] = out["week"].dt.normalize()
    return out


def response_summary(times, target_hours):
    """Per channel: complaints, median / 75th / 90th percentile hours, % within target."""
    ok = times.dropna(subset=["hours"])
    if ok.empty:
        return pd.DataFrame(columns=["channel", "complaints", "median_hours", "p75_hours",
                                     "p90_hours", "within_target_pct"])
    g = ok.groupby("channel")["hours"]
    out = pd.DataFrame({
        "complaints": g.size(),
        "median_hours": g.median().round(2),
        "p75_hours": g.quantile(0.75).round(2),
        "p90_hours": g.quantile(0.90).round(2),
        "within_target_pct": g.apply(lambda h: round((h <= target_hours).mean() * 100, 1)),
    }).reset_index()
    return out


# ---------------------------------------------------------------------------
# 4. Mule risk watchlist
# ---------------------------------------------------------------------------
def onward_links(rows):
    """
    Each 'Moved on' row whose onward UTR fingerprint matches the UTR fingerprint
    of a row one layer down in the same complaint. gap_days = how many days
    after the money arrived it reached the next account (dates only, so 0 = same day).
    """
    moved = rows[(rows["group"] == MOVED) & rows["to_utr_key"].notna()]
    nxt = rows[rows["utr_key"].notna()][["ack_no", "utr_key", "transaction_date", "account_key"]]
    linked = moved.merge(nxt, left_on=["ack_no", "to_utr_key"], right_on=["ack_no", "utr_key"],
                         suffixes=("", "_next"))
    linked["gap_days"] = (pd.to_datetime(linked["transaction_date_next"])
                          - pd.to_datetime(linked["transaction_date"])).dt.days
    return linked[["ack_no", "account_key", "account_key_next", "gap_days"]]


def account_signals(rows):
    """Per account: the raw facts the watchlist scores on."""
    r = rows[rows["account_key"].notna()]
    if r.empty:
        return pd.DataFrame(columns=["account_key", "account_last4", "ifsc", "complaints",
                                     "layers", "trail_depth", "amount_in", "moved_or_cashed_pct",
                                     "onward_moves", "median_gap_days", "linked_accounts"])
    depth = rows.groupby("ack_no")["layer"].max()

    def mode(s):
        s = s.dropna()
        return s.mode().iloc[0] if len(s) else None

    base = (r.assign(trail_depth=r["ack_no"].map(depth),
                     left=r["group"].isin([MOVED, CASHED]))
            .groupby("account_key")
            .agg(account_last4=("account_last4", mode), ifsc=("ifsc", mode),
                 complaints=("ack_no", "nunique"),
                 layers=("layer", lambda s: ", ".join(str(int(x)) for x in sorted(s.dropna().unique()))),
                 trail_depth=("trail_depth", "max"), amount_in=("transaction_amount", "sum"),
                 moved_or_cashed_pct=("left", lambda s: round(s.mean() * 100, 1)))
            .reset_index())

    links = onward_links(rows)
    gaps = links.groupby("account_key")["gap_days"].agg(onward_moves="size", median_gap_days="median")
    base = base.merge(gaps, on="account_key", how="left")
    base["onward_moves"] = base["onward_moves"].fillna(0).astype(int)

    # Linked accounts: other accounts that appear in at least one of the same complaints.
    pairs = r[["ack_no", "account_key"]].drop_duplicates()
    both = pairs.merge(pairs, on="ack_no", suffixes=("", "_other"))
    both = both[both["account_key"] != both["account_key_other"]]
    linked = both.groupby("account_key")["account_key_other"].nunique()
    base["linked_accounts"] = base["account_key"].map(linked).fillna(0).astype(int)
    return base


def watchlist(signals, min_complaints, w_complaints, min_depth, w_depth,
              max_gap_days, w_speed, min_linked, w_linked):
    """
    Score = points for each signal the account meets. You choose every
    cut-off and every weight on the page. 'reasons' says which signals hit
    and with what value, so each score can be explained.
    Speed only counts for accounts with at least one traced onward move.
    """
    s = signals.copy()
    hits = {
        "complaints": s["complaints"] >= min_complaints,
        "depth": s["trail_depth"] >= min_depth,
        "speed": (s["onward_moves"] > 0) & (s["median_gap_days"] <= max_gap_days),
        "linked": s["linked_accounts"] >= min_linked,
    }
    s["score"] = (hits["complaints"] * w_complaints + hits["depth"] * w_depth
                  + hits["speed"] * w_speed + hits["linked"] * w_linked)

    def reason(i):
        out = []
        row = s.loc[i]
        if hits["complaints"][i]:
            out.append(f"{int(row.complaints)} complaints (cut-off {min_complaints})")
        if hits["depth"][i]:
            out.append(f"its complaints' money reached layer {int(row.trail_depth)} (cut-off {min_depth})")
        if hits["speed"][i]:
            out.append(f"money moved on after a median {row.median_gap_days:g} day(s) "
                       f"over {int(row.onward_moves)} traced move(s) (cut-off {max_gap_days})")
        if hits["linked"][i]:
            out.append(f"shares victims with {int(row.linked_accounts)} other account(s) (cut-off {min_linked})")
        return "; ".join(out)

    s["reasons"] = [reason(i) for i in s.index]
    return s.sort_values(["score", "complaints", "amount_in", "account_key"],
                         ascending=[False, False, False, True], ignore_index=True)


# ---------------------------------------------------------------------------
# 5. Branch hotspots
# ---------------------------------------------------------------------------
def branch_hotspots(rows, layer, flagged_keys=()):
    """Per IFSC at one layer: accounts, complaints, amount, and how many of
    its accounts are on the watchlist (flagged_keys)."""
    at = rows[(rows["layer"] == layer) & rows["account_key"].notna()]
    if at.empty:
        return pd.DataFrame(columns=["ifsc", "accounts", "complaints", "amount", "watchlist_accounts"])
    flagged = set(flagged_keys)
    out = (at.assign(ifsc=at["ifsc"].fillna("(not recorded)"),
                     flagged=at["account_key"].where(at["account_key"].isin(flagged)))
           .groupby("ifsc")
           .agg(accounts=("account_key", "nunique"), complaints=("ack_no", "nunique"),
                amount=("transaction_amount", "sum"), watchlist_accounts=("flagged", "nunique"))
           .reset_index())
    return out.sort_values(["accounts", "complaints", "amount"], ascending=False, ignore_index=True)


DEFAULT_GROUPS_FILE = Path(__file__).resolve().parent / "config" / "ncrp_action_groups.csv"
