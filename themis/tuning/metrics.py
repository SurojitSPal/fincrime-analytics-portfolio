"""Scenario metrics and tiers (blueprint 5.1, signed off 12 December 2026).

  yield         share of a scenario's alerts on accounts with a planted true positive
  capture       share of the planted cases aimed at that scenario that it alerts on
  BTL exposure  share of those planted cases sitting in the 70-100% band

Tiers: Green = yield >= 20%, capture >= 70%, BTL <= 20% (all three);
       Red   = yield < 5%, or capture < 40%, or BTL > 40% (any one);
       Amber = anything else.
A scenario with no planted cases aimed at it in a period has no capture or BTL
figure for that period ("no evidence"), and is scored on yield alone.

Thresholds can be global or per segment ({segment: threshold}); measures are
the engine's (one row per scenario and in-scope account), so a threshold move
is a filter on stored measures, never a re-run.
"""
from __future__ import annotations

import pandas as pd

BTL_LOW = 0.70
TIERS = {"green": {"yield_min": 20.0, "capture_min": 70.0, "btl_max": 20.0},
         "red": {"yield_below": 5.0, "capture_below": 40.0, "btl_above": 40.0}}


def pct(n, d):
    return None if not d else round(100.0 * n / d, 1)


TIER_RANK = {"Red": 1, "Amber": 2, "Green": 3}


def tier(y, c, b) -> str:
    if y is None and c is None:
        return "No evidence"
    if (y is not None and y < TIERS["red"]["yield_below"]) or (c is not None and c < TIERS["red"]["capture_below"]) \
            or (b is not None and b > TIERS["red"]["btl_above"]):
        return "Red"
    if (y is not None and y >= TIERS["green"]["yield_min"]) and (c is None or c >= TIERS["green"]["capture_min"]) \
            and (b is None or b <= TIERS["green"]["btl_max"]):
        return "Green"
    return "Amber"


def scoped(m: pd.DataFrame, exclude=None) -> pd.DataFrame:
    """Drop segments taken out of a scenario's scope (a candidate scope change)."""
    return m[~m["segment"].isin(exclude)] if exclude else m


def thresholds_for(m: pd.DataFrame, thr) -> pd.Series:
    """thr: a number (global) or {segment: number, '*': default}."""
    if isinstance(thr, dict):
        default = thr.get("*")
        return m["segment"].map(lambda s: thr.get(s, default)).astype(float)
    return pd.Series(float(thr), index=m.index)


def aimed_at(labels: pd.DataFrame, scenario_id: str, period=None) -> set:
    """Planted true positives aimed at the scenario whose pattern starts inside the period."""
    x = labels[(labels["is_true_positive"] == 1) & (labels["target_scenario"] == scenario_id)]
    if period is not None:
        ps = pd.to_datetime(x["pattern_start"])
        x = x[(ps >= pd.Timestamp(period[0])) & (ps < pd.Timestamp(period[1]))]
    return set(x["account_id"])


def score(m: pd.DataFrame, labels: pd.DataFrame, scenario_id: str, thr=None, period=None, exclude=None) -> dict:
    """m: measures for ONE scenario with columns account_id, measure, threshold, segment.
    period: only planted cases whose pattern starts in the period count towards capture and BTL.
    exclude: segments taken out of scope; their planted cases still count (as missed)."""
    m = scoped(m, exclude).copy()
    t = m["threshold"] if thr is None else thresholds_for(m, thr)
    m["fires"] = m["measure"] >= t
    m["btl"] = (~m["fires"]) & (m["measure"] >= BTL_LOW * t)
    tp = set(labels.loc[labels["is_true_positive"] == 1, "account_id"])
    aimed = aimed_at(labels, scenario_id, period)
    alerts = m.loc[m["fires"], "account_id"]
    a_in = m[m["account_id"].isin(aimed)]
    n_alert, n_tp = len(alerts), int(alerts.isin(tp).sum())
    n_aim = len(aimed)
    cap = int(a_in["fires"].sum())
    btl = int(a_in["btl"].sum())
    y, c, b = pct(n_tp, n_alert), pct(cap, n_aim), pct(btl, n_aim)
    if n_alert == 0 and n_aim:
        y = 0.0
    if n_aim == 0:   # nothing planted for this scenario in the period: BTL/capture not measurable
        c = b = None
    return dict(scenario_id=scenario_id, alerts=n_alert, true_positive_alerts=n_tp, planted_aimed=n_aim,
                planted_captured=cap, planted_btl=btl, yield_pct=y, capture_pct=c, btl_pct=b,
                btl_band_accounts=int(m["btl"].sum()), tier=tier(y, c, b))


def segment_view(m: pd.DataFrame, labels: pd.DataFrame, scenario_id: str, thr=None, period=None,
                 exclude=None) -> list[dict]:
    """Fire rate and yield per segment, and where the scenario's planted cases sit."""
    m = scoped(m, exclude).copy()
    t = m["threshold"] if thr is None else thresholds_for(m, thr)
    m["fires"] = m["measure"] >= t
    m["btl"] = (~m["fires"]) & (m["measure"] >= BTL_LOW * t)
    tp = set(labels.loc[labels["is_true_positive"] == 1, "account_id"])
    aimed = aimed_at(labels, scenario_id, period)
    rows = []
    for seg, g in m.groupby("segment"):
        al = g[g["fires"]]
        ai = g[g["account_id"].isin(aimed)]
        rows.append(dict(segment=seg, accounts=len(g), alerts=len(al), fire_rate_pct=pct(len(al), len(g)) or 0.0,
                         true_positive_alerts=int(al["account_id"].isin(tp).sum()),
                         yield_pct=pct(int(al["account_id"].isin(tp).sum()), len(al)),
                         planted_aimed=len(ai), planted_captured=int(ai["fires"].sum()),
                         planted_btl=int(ai["btl"].sum())))
    return rows
