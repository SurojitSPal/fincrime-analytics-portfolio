"""Monthly scenario-performance MI for the merged scenarios.

Plain idea:
1. Build a second, separate test bank for six months (1 Jul to 31 Dec 2026).
2. Every merged scenario gets its OWN planted typology (T-M01 for M01, and so on): each month a few mule accounts
   that follow that scenario's pattern, and a few look-alikes (innocent customers who resemble it).
   Some typologies grow over the months (cyber-fraud patterns), some fade (cash patterns), so the trend means something.
3. Run the library's alert engine with the 200 original scenarios. A merged scenario raises one alert for a transaction
   if any of its originals fired on it. So we can show alerts before the merge (sum of originals) and after.
4. Mark every alert with the answer key: on a planted mule = true positive; on a look-alike or ordinary
   customer = false positive. In a real bank this comes from the analyst's closure decision, not an answer key.
5. Count, per scenario per month: alerts, true and false positives, precision, and how many of its own
   planted mules it caught (hit rate). Then the same for the whole library.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

import bank as B
import overlap as O
import scenario_library

MI_START, MI_MONTHS = "2026-07-01", 6
RISING = {"F03", "F04", "F05", "F06", "F09", "F12"}        # cyber-fraud patterns: more each month
FADING = {"F02", "F13"}                                     # cash patterns: fewer each month


def months(start: str = MI_START, n: int = MI_MONTHS) -> list[pd.Timestamp]:
    return list(pd.date_range(start, periods=n, freq="MS"))


def mule_rate(family: str, m: int) -> float:
    if family in RISING:
        return 1.2 + 0.5 * m
    if family in FADING:
        return 3.0 - 0.35 * m
    return 2.2


def build_mi_bank(finals: pd.DataFrame, out: Path, n_genuine: int = 1200, seed: int = 3112,
                  start: str = MI_START, n_months: int = MI_MONTHS, lookalike_rate: float = 2.5) -> dict:
    cat = {sc["no"]: sc for sc in scenario_library.catalogue()}
    ms = months(start, n_months)
    end = ms[-1] + pd.offsets.MonthBegin(1)
    bk = B.Bank(start, int((end - ms[0]).days), n_genuine, seed, id_base=50_000)
    r = bk.r
    for f in finals.itertuples(index=False):
        members = [cat[int(s)] for s in str(f.members).split(";")]
        by_theme: dict[tuple, list[dict]] = {}
        for m in members:
            by_theme.setdefault(B.theme_of(m), []).append(m)
        anchor = cat[int(f.anchor.split()[1])]
        for k, ms_k in enumerate(ms):
            first = int((ms_k - ms[0]).days)
            span = int(ms_k.days_in_month)
            label = ms_k.strftime("%Y-%m")
            for role, lam in (("mule", mule_rate(anchor["family"], k)), ("lookalike", lookalike_rate)):
                for _ in range(max(1, int(r.poisson(lam)))):      # at least one of each every month, so every month can be scored
                    m = members[int(r.integers(0, len(members)))]
                    th = B.theme_of(m)
                    B.plant(bk, th, B.ladder(by_theme[th]), role, f.typology_id, month_first_day=first, month_days=span)
                    bk.acc[-1]["planted_month"] = label
    return bk.finish(out)


def merged_alerts(al: pd.DataFrame, finals: pd.DataFrame) -> pd.DataFrame:
    """One row per (merged scenario, transaction): the alert the merged scenario raises."""
    mp = {int(s): f.merged_id for f in finals.itertuples(index=False) for s in str(f.members).split(";")}
    x = al[["scenario_no", "txn_id", "entity_id", "txn_time", "txn_amount"]].copy()
    x["merged_id"] = x.scenario_no.map(mp)
    x["month"] = pd.to_datetime(x.txn_time).dt.strftime("%Y-%m")
    before = x.groupby(["merged_id", "month"]).size().rename("alerts_before_merge")
    after = x.drop_duplicates(["merged_id", "txn_id"]).copy()
    after["originals_fired"] = x.groupby(["merged_id", "txn_id"]).size().reindex(
        pd.MultiIndex.from_frame(after[["merged_id", "txn_id"]])).values
    return after.drop(columns="scenario_no"), before


def monthly(al: pd.DataFrame, acc: pd.DataFrame, finals: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(per scenario per month, whole library per month)."""
    ma, before = merged_alerts(al, finals)
    key = acc.set_index("account_id")
    ma["role"] = ma.entity_id.map(key.role)
    ma["acc_typology"] = ma.entity_id.map(key.typology).fillna("")
    ma["tp"] = ma.role.eq("mule")
    mlist = sorted(set(acc.planted_month.dropna().astype(str)) - {""}) or sorted(ma.month.unique())
    rows = []
    hit_accounts = ma.groupby("merged_id").entity_id.agg(set).to_dict()
    for f in finals.itertuples(index=False):
        own = acc[acc.typology == f.typology_id]
        sub_all = ma[ma.merged_id == f.merged_id]
        hits = hit_accounts.get(f.merged_id, set())
        for mo in mlist:
            sub = sub_all[sub_all.month == mo]
            n = len(sub)
            tp = int(sub.tp.sum())
            om = own[(own.role == "mule") & (own.planted_month == mo)].account_id
            ol = own[(own.role == "lookalike") & (own.planted_month == mo)].account_id
            mules_alerted = set(sub[sub.tp].entity_id)
            rows.append({
                "month": mo, "merged_id": f.merged_id, "scenario": f.name, "typology_id": f.typology_id,
                "alerts_before_merge": int(before.get((f.merged_id, mo), 0)), "alerts": n,
                "alerted_accounts": int(sub.entity_id.nunique()), "true_positive_alerts": tp, "false_positive_alerts": n - tp,
                "precision_pct": round(100 * tp / n, 1) if n else None,
                "own_mules_planted": len(om), "own_mules_caught": int(om.isin(hits).sum()),
                "hit_rate_pct": round(100 * om.isin(hits).mean(), 1) if len(om) else None,
                "other_mules_caught": len({a for a in mules_alerted if a not in set(om)}),
                "own_lookalikes_planted": len(ol), "own_lookalikes_flagged": int(ol.isin(hits).sum()),
                "fp_from_lookalikes": int(sub.role.eq("lookalike").sum()), "fp_from_ordinary": int(sub.role.eq("genuine").sum()),
            })
    per = pd.DataFrame(rows)
    per["alerts_saved_by_merge"] = per.alerts_before_merge - per.alerts
    per["mom_alert_change_pct"] = per.groupby("merged_id").alerts.transform(
        lambda s: (100 * s.pct_change()).replace([np.inf, -np.inf], np.nan).round(1))
    lib = per.groupby("month").agg(alerts_before_merge=("alerts_before_merge", "sum"), alerts=("alerts", "sum"),
                                   true_positive_alerts=("true_positive_alerts", "sum"),
                                   false_positive_alerts=("false_positive_alerts", "sum"),
                                   own_mules_planted=("own_mules_planted", "sum"), own_mules_caught=("own_mules_caught", "sum"),
                                   scenarios_with_alerts=("alerts", lambda s: int((s > 0).sum()))).reset_index()
    lib["precision_pct"] = (100 * lib.true_positive_alerts / lib.alerts.where(lib.alerts > 0)).round(1)
    lib["hit_rate_pct"] = (100 * lib.own_mules_caught / lib.own_mules_planted.where(lib.own_mules_planted > 0)).round(1)
    lib["alerts_saved_by_merge"] = lib.alerts_before_merge - lib.alerts
    lib["saved_pct"] = (100 * lib.alerts_saved_by_merge / lib.alerts_before_merge.where(lib.alerts_before_merge > 0)).round(1)
    ma_mules = ma[ma.tp].groupby("month").entity_id.nunique()
    lib["mule_accounts_alerted"] = lib.month.map(ma_mules).fillna(0).astype(int)
    return per, lib
