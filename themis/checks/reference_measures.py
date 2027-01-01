"""THEMIS reference measures: an independent, plain-Python reading of the rulebook.

Phase 1 uses it to prove the synthetic data has the shape the design needs:
planted cases sit above the line, inside the 70-100% band, or in a gap, as
planned. Phase 2 builds the rule engine in SQL, and its alerts must reconcile
to these measures account by account (two independent implementations of
the same rulebook agreeing is the evidence that the engine reads the rules
as written).

For every scenario and account it returns the scenario's PRIMARY MEASURE:
the largest value of the tuned parameter (an amount, or a count for the
band-hugging scenarios) seen in any window where every other condition of
the scenario holds. ratio = measure / threshold, so:
    ratio >= 1.0          the scenario fires on that account
    0.70 <= ratio < 1.0   below the line, inside the band (blueprint decision 3)

Synthetic data only.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

BTL_LOW = 0.70
# Start of the monitoring period. None = earliest transaction passed in.
# ATLAS sets it when it runs the measures on a subset of accounts, so
# "new account" keeps meaning opened inside the data period.
DATA_START = None
# Start of the evaluation period. None = the whole data period. When set, the
# data passed in still runs from DATA_START (so windows and dormancy gaps have
# their history), but a window only counts if it ENDS (its anchor transaction,
# month or account opening) on or after EVAL_FROM. THEMIS uses this to score
# the held-out months with the earlier months as lookback.
EVAL_FROM = None


def _ok(t) -> bool:
    return EVAL_FROM is None or t >= np.datetime64(pd.Timestamp(EVAL_FROM))


def in_scope(sc, acc):
    scope = str(sc.segment_scope)
    if scope == "ALL":
        return set(acc["account_id"])
    return set(acc.loc[acc["segment"].isin(scope.split(";")), "account_id"])


def _chan(df, sc):
    ch = str(sc.channel_filter)
    return df if ch == "any" else df[df["channel"] == ch]


def _per_account(df):
    for acc_id, g in df.groupby("account_id", sort=False):
        yield acc_id, g.sort_values("ts")


def m_cum_sub_ceiling(sc, txn, acc):
    f = _chan(txn, sc)
    f = f[(f["direction"] == sc.direction_filter) & (f["amount"] >= sc.per_txn_floor) & (f["amount"] < sc.per_txn_ceiling)]
    out = {}
    win = pd.Timedelta(days=int(sc.window_days)).to_timedelta64()
    for a, g in _per_account(f):
        t = g["ts"].values
        v = g["amount"].values
        best = 0.0
        lo = 0
        for hi in range(len(t)):
            while t[hi] - t[lo] >= win:
                lo += 1
            if hi - lo + 1 >= sc.min_count and _ok(t[hi]):
                best = max(best, float(v[lo:hi + 1].sum()))
        out[a] = best
    return out


def m_pass_through(sc, txn, acc):
    out = {}
    h = pd.Timedelta(hours=int(sc.window_hours)).to_timedelta64()     # numpy value: on pandas 2 a pd.Timedelta turns t + h into a Timestamp that searchsorted rejects
    need = sc.ratio_pct / 100
    for a, g in _per_account(txn):
        cr = g[g["direction"] == "C"]
        db = g[g["direction"] == "D"]
        if cr.empty or db.empty:
            continue
        dt = db["ts"].values
        cs = np.concatenate([[0.0], np.cumsum(db["amount"].values)])
        best = 0.0
        for t, v in zip(cr["ts"].values, cr["amount"].values):
            i0 = np.searchsorted(dt, t, side="right")
            i1 = np.searchsorted(dt, t + h, side="right")
            if _ok(t) and cs[i1] - cs[i0] >= need * v:
                best = max(best, float(v))
        out[a] = best
    return out


def _fan_in(sc, txn, cashout=False):
    out = {}
    win = pd.Timedelta(days=int(sc.window_days)).to_timedelta64()
    for a, g in _per_account(txn):
        cr = g[g["direction"] == "C"]
        if cr.empty:
            continue
        t = cr["ts"].values
        v = cr["amount"].values
        cp = cr["counterparty_id"].values
        if cashout:
            w = g[(g["direction"] == "D") & g["channel"].isin(["atm", "cash"])]
            wt = w["ts"].values
            ws = np.concatenate([[0.0], np.cumsum(w["amount"].values)])
        best, lo = 0.0, 0
        for hi in range(len(t)):
            while t[hi] - t[lo] >= win:
                lo += 1
            if len(set(cp[lo:hi + 1])) < sc.min_counterparties or not _ok(t[hi]):
                continue
            total = float(v[lo:hi + 1].sum())
            if cashout:
                i0 = np.searchsorted(wt, t[lo], side="left")
                i1 = np.searchsorted(wt, t[hi] + win, side="right")
                if ws[i1] - ws[i0] < sc.ratio_pct / 100 * total:
                    continue
            best = max(best, total)
        out[a] = best
    return out


def m_fan_in(sc, txn, acc):
    return _fan_in(sc, txn)


def m_fan_in_cashout(sc, txn, acc):
    return _fan_in(sc, txn, cashout=True)


def _dormant(sc, txn, pass_out=False):
    out = {}
    gap = pd.Timedelta(days=int(sc.dormancy_days)).to_timedelta64()
    win = pd.Timedelta(days=int(sc.window_days)).to_timedelta64()
    for a, g in _per_account(txn):
        t = g["ts"].values
        if len(t) < 2:
            continue
        d = np.diff(t)
        best = 0.0
        for k in np.where(d >= gap)[0] + 1:
            t0 = t[k]
            if not _ok(t0):
                continue
            w = g[(g["ts"] >= t0) & (g["ts"] < t0 + win)]
            cr = float(w.loc[w["direction"] == "C", "amount"].sum())
            if pass_out:
                dbt = float(w.loc[w["direction"] == "D", "amount"].sum())
                if dbt < sc.ratio_pct / 100 * cr:
                    continue
            best = max(best, cr)
        out[a] = best
    return out


def m_dormant_reactivation(sc, txn, acc):
    return _dormant(sc, txn)


def m_dormant_pass_out(sc, txn, acc):
    return _dormant(sc, txn, pass_out=True)


def m_band_hugging(sc, txn, acc):
    f = _chan(txn, sc)
    lo_amt = sc.ref_limit * sc.band_low_pct / 100
    f = f[(f["direction"] == sc.direction_filter) & (f["amount"] >= lo_amt) & (f["amount"] < sc.ref_limit)]
    out = {}
    win = pd.Timedelta(days=int(sc.window_days)).to_timedelta64()
    for a, g in _per_account(f):
        t = g["ts"].values
        best, lo = 0, 0
        for hi in range(len(t)):
            while t[hi] - t[lo] >= win:
                lo += 1
            if _ok(t[hi]):
                best = max(best, hi - lo + 1)
        out[a] = float(best)
    return out


def m_profile_deviation(sc, txn, acc):
    cr = txn[txn["direction"] == "C"]
    monthly = cr.groupby(["account_id", cr["ts"].dt.to_period("M")])["amount"].sum().reset_index()
    if EVAL_FROM is not None:
        monthly = monthly[monthly["ts"].dt.start_time >= pd.Timestamp(EVAL_FROM).to_period("M").start_time]
    monthly = monthly.merge(acc[["account_id", "declared_monthly_turnover"]], on="account_id")
    ok = monthly[monthly["amount"] >= sc.ratio_pct / 100 * monthly["declared_monthly_turnover"]]
    return ok.groupby("account_id")["amount"].max().astype(float).to_dict()


def m_new_account_inflow(sc, txn, acc):
    start = pd.Timestamp(DATA_START) if DATA_START is not None else txn["ts"].min().normalize()
    if EVAL_FROM is not None:
        start = max(start, pd.Timestamp(EVAL_FROM))
    new = acc[acc["open_date"] >= start].set_index("account_id")["open_date"]
    cr = txn[(txn["direction"] == "C") & txn["account_id"].isin(new.index)].copy()
    if cr.empty:
        return {}
    cr["open"] = cr["account_id"].map(new)
    cr = cr[(cr["ts"] >= cr["open"]) & (cr["ts"] < cr["open"] + pd.Timedelta(days=int(sc.window_days)))]
    return cr.groupby("account_id")["amount"].sum().astype(float).to_dict()


TEMPLATES = {
    "CUM_SUB_CEILING": m_cum_sub_ceiling,
    "PASS_THROUGH": m_pass_through,
    "FAN_IN": m_fan_in,
    "FAN_IN_CASHOUT": m_fan_in_cashout,
    "DORMANT_REACTIVATION": m_dormant_reactivation,
    "DORMANT_PASS_OUT": m_dormant_pass_out,
    "BAND_HUGGING": m_band_hugging,
    "PROFILE_DEVIATION": m_profile_deviation,
    "NEW_ACCOUNT_INFLOW": m_new_account_inflow,
}


def threshold(sc):
    return float(getattr(sc, sc.primary_param))


def measures(rulebook: pd.DataFrame, txn: pd.DataFrame, acc: pd.DataFrame) -> pd.DataFrame:
    """Long table: scenario_id, account_id, measure, threshold, ratio, zone."""
    rows = []
    for sc in rulebook.itertuples(index=False):
        scope = in_scope(sc, acc)
        res = TEMPLATES[sc.logic_template](sc, txn[txn["account_id"].isin(scope)], acc)
        thr = threshold(sc)
        for a in scope:
            m = float(res.get(a, 0.0) or 0.0)
            rows.append((sc.scenario_id, a, m, thr, m / thr))
    df = pd.DataFrame(rows, columns=["scenario_id", "account_id", "measure", "threshold", "ratio"])
    df["zone"] = np.select([df["ratio"] >= 1.0, df["ratio"] >= BTL_LOW], ["fires", "btl_band"], "below")
    return df
