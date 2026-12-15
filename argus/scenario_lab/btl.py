"""Below-the-line (BTL) testing, one threshold at a time.

The Test page already shows the THEMIS band (every threshold at 70% together).
This module answers the tuning team's sharper question: for EACH threshold,
if we lowered only that one in steps (95%, 90% ... 70% of today's value) and
held the others, how many extra alerts would we get, how many of them would be
real, and what would it cost in analyst time?

Two ways to count the real ones, shown side by side and never mixed:

  Answer key   exact, because the lab planted the mules. Lab only: a bank never has this.
  Estimate     what a bank can do: extra alerts x a hit rate from investigators' decisions.
               Best source is a reviewed BTL sample (alerts just under the line, reviewed
               on purpose). If there is none yet, the rule's above-the-line precision is
               used and marked as an upper bound, because alerts below the line are usually
               less productive than those above it.

The recommendation is advice only. Applying it changes the working settings on
screen; a real change still goes through Versions and AEGIS sign-off.
Synthetic data only.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

import dispositions as D
import generator as G
import lab as L
import rules as R

STEPS = (0.95, 0.90, 0.85, 0.80, 0.75, 0.70)
MIN_SAMPLE = 10          # BTL reviews needed before the sample hit rate is trusted
GREEN_YIELD = 20.0       # THEMIS green yield; extra alerts must be at least this productive


def fmt(par: str, v) -> str:
    """A threshold value in plain form: 70% for a share, 50,000 for money, 5 for a count."""
    v = float(v)
    if "ratio" in par:
        return f"{v:.0%}"
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    return f"{v:g}" if not v.is_integer() else f"{int(v)}"


def _loosen(setting: dict, par: str, op: str, s: float) -> dict:
    """Copy of setting with one threshold loosened to step s (main value and every segment override)."""
    new = L.copy_setting(setting)
    f = (lambda v: float(v) * s) if op == ">=" else (lambda v: float(v) / s)
    v = new["params"][par]
    if isinstance(v, int):   # whole-number thresholds (counts, days): the value that really changes the rule
        new["params"][par] = int(math.ceil(f(v) - 1e-9)) if op == ">=" else int(math.floor(f(v) + 1e-9))
    else:
        new["params"][par] = round(f(v), 4)
    for seg in list(new["overrides"].get(par, {})):
        new["overrides"][par][seg] = round(f(new["overrides"][par][seg]), 4)
    return new


def apply(setting: dict, sid: str, par: str, scale: float) -> None:
    """Put a recommended step into the working settings (main value and segment overrides), in place."""
    op = next(c[1] for c in R.RULES[sid]["conditions"] if c[2] == par)
    new = _loosen(setting, par, op, scale)
    setting["params"][par] = new["params"][par]
    if par in new["overrides"]:
        setting["overrides"][par] = new["overrides"][par]


def hit_rate(sid: str, path=None, include_simulated: bool = True) -> tuple[float | None, str, int]:
    """(hit rate 0-1, source in plain words, reviews it rests on)."""
    perf = D.performance(path, include_simulated, scenario_id=sid)
    if perf.empty:
        return None, "no investigator decisions yet", 0
    r = perf.iloc[0]
    if r["btl_reviewed"] and r["btl_reviewed"] >= MIN_SAMPLE:
        return r["btl_hit_rate_pct"] / 100, f"reviewed BTL sample ({int(r['btl_reviewed'])} alerts)", int(r["btl_reviewed"])
    if r["reviewed"]:
        extra = f"; BTL sample too small ({int(r['btl_reviewed'])} of {MIN_SAMPLE})" if r["btl_reviewed"] else ""
        return r["precision_pct"] / 100, f"above-the-line precision, upper bound ({int(r['reviewed'])} alerts{extra})", int(r["reviewed"])
    return None, "no investigator decisions yet", 0


def stepped(lab, sid: str, setting: dict, steps=STEPS, minutes_per_alert: float = 30, path=None,
            include_simulated: bool = True) -> pd.DataFrame:
    """One row per threshold and step. Extra = alerts at that step that the current setting does not raise."""
    base = lab.run(sid, setting)
    base_ids = set(base["alerts"]["account_id"])
    aimed = set(lab.ds.answer.loc[lab.ds.answer["typology"].isin(R.RULES[sid]["targets"]), "account_id"])
    hr, src, _n = hit_rate(sid, path, include_simulated)
    rows = []
    for meas, op, par, _words, _fmt in R.RULES[sid]["conditions"]:
        label = setting["meta"].get(par, {}).get("label", par)
        cur = setting["params"][par]
        for s in steps:
            st_ = _loosen(setting, par, op, s)
            r = lab.run(sid, st_)
            ids = set(r["alerts"]["account_id"])
            extra = ids - base_ids
            true_x = sum(lab.role.get(a) == "mule" for a in extra)
            rows.append(dict(
                parameter=par, label=label, direction="lower" if op == ">=" else "raise",
                current=cur, tested_value=st_["params"][par], step=f"{int(round(s * 100))}%", scale=s,
                alerts=len(ids), extra_alerts=len(extra), extra_true_answer_key=int(true_x),
                extra_aimed_answer_key=len(extra & aimed), extra_genuine_answer_key=len(extra) - int(true_x),
                extra_precision_answer_key_pct=L.pct(int(true_x), len(extra)),
                est_extra_true=(round(len(extra) * hr, 1) if hr is not None else None),
                estimate_source=src, extra_analyst_hours=round(len(extra) * minutes_per_alert / 60, 1),
                recall_at_step=r["recall"]))
    return pd.DataFrame(rows)


def recommend(table: pd.DataFrame, base_alerts: int, basis: str = "answer_key", min_precision: float = GREEN_YIELD,
              max_extra_pct: float = 25.0) -> pd.DataFrame:
    """Per threshold: the deepest step whose extra alerts are productive enough and within the workload budget.

    basis "answer_key" (lab) judges productivity by the planted truth; "estimate" by the investigator hit rate.
    max_extra_pct caps extra alerts as a share of today's alerts (at least 5 alerts allowed)."""
    out = []
    cap = max(5, int(np.ceil(base_alerts * max_extra_pct / 100)))
    for par, g in table.groupby("parameter", sort=False):
        g = g.reset_index(drop=True)
        label, cur, direction = g.loc[0, "label"], g.loc[0, "current"], g.loc[0, "direction"]
        if g["extra_alerts"].max() == 0:
            out.append(dict(parameter=par, label=label, action="Hold", current=cur, suggested=cur, scale=1.0, extra_alerts=0,
                            extra_true=0, why="Nothing new appears down to 70% of this threshold."))
            continue
        best = None
        for _, r in g.iterrows():
            if r["extra_alerts"] == 0:
                continue
            if basis == "estimate":
                if r["est_extra_true"] is None:
                    continue
                prec = 100 * r["est_extra_true"] / r["extra_alerts"]
                tru = r["est_extra_true"]
            else:
                prec = r["extra_precision_answer_key_pct"] or 0.0
                tru = r["extra_true_answer_key"]
            if prec >= min_precision and r["extra_alerts"] <= cap and tru > 0:
                best = (r, prec, tru)
        if best is None:
            if basis == "estimate" and g["est_extra_true"].isna().all():
                why = "No investigator decisions yet, so no estimate. Review some alerts or a BTL sample first."
            else:
                worst = g.iloc[-1]
                p = (100 * worst["est_extra_true"] / worst["extra_alerts"]) if basis == "estimate" and worst["est_extra_true"] is not None \
                    else (worst["extra_precision_answer_key_pct"] or 0.0)
                why = (f"At {worst['step']} it adds {int(worst['extra_alerts'])} alerts at about {p:.0f}% productive; "
                       f"below the {min_precision:.0f}% bar or over the budget of {cap} extra alerts.")
            out.append(dict(parameter=par, label=label, action="Hold", current=cur, suggested=cur, scale=1.0,
                            extra_alerts=0, extra_true=0, why=why))
            continue
        r, prec, tru = best
        verb = "Lower" if direction == "lower" else "Raise"
        note = f" Estimate from {r['estimate_source']}." if basis == "estimate" else " Counted with the lab's answer key."
        out.append(dict(parameter=par, label=label, action=f"{verb} to {fmt(par, r['tested_value'])}", current=cur,
                        suggested=r["tested_value"], scale=float(r["scale"]), extra_alerts=int(r["extra_alerts"]), extra_true=tru,
                        why=(f"{verb} from {fmt(par, cur)} to {fmt(par, r['tested_value'])}: +{int(r['extra_alerts'])} alerts, "
                             f"about {tru:g} real ({prec:.0f}% productive), +{r['extra_analyst_hours']} analyst hours." + note)))
    rec = pd.DataFrame(out)
    if len(rec):
        rec["value_per_alert"] = np.where(rec["extra_alerts"] > 0, rec["extra_true"] / rec["extra_alerts"].clip(lower=1), 0)
        rec = rec.sort_values(["value_per_alert", "extra_true"], ascending=False).drop(columns="value_per_alert")
    return rec.reset_index(drop=True)


def headline(rec: pd.DataFrame) -> str:
    moves = rec[rec["action"] != "Hold"]
    if moves.empty:
        return "Hold every threshold: lowering any one of them adds mostly genuine customers or nothing at all."
    top = moves.iloc[0]
    return f"Best single move: {top['label']}. {top['why']}"


def tighten(table: pd.DataFrame, max_tp_loss_pct: float = 0.0) -> pd.DataFrame:
    """From dispositions.above_line_tuning(): per threshold, the highest raise that removes the most reviewed false
    positives while losing no more than max_tp_loss_pct of the reviewed true positives."""
    out = []
    for par, g in table.groupby("parameter", sort=False):
        g = g.reset_index(drop=True)
        tp_all = int(g.loc[0, "tp_kept"] + g.loc[0, "tp_lost"])
        ok = g[(g["fp_removed"] > 0) & (g["tp_lost"] <= tp_all * max_tp_loss_pct / 100 + 1e-9)]
        label, cur = g.loc[0, "label"], g.loc[0, "current"]
        if ok.empty:
            out.append(dict(parameter=par, label=label, action="Hold", current=cur, suggested=cur, fp_removed=0, tp_lost=0,
                            why="No raise removes a reviewed false positive within the allowed loss of true positives."))
            continue
        r = ok.sort_values(["fp_removed", "tested_value"], ascending=[False, True]).iloc[0]
        verb = "Raise" if r["tested_value"] >= cur else "Lower"
        out.append(dict(parameter=par, label=label, action=f"{verb} to {fmt(par, r['tested_value'])}", current=cur,
                        suggested=r["tested_value"], fp_removed=int(r["fp_removed"]), tp_lost=int(r["tp_lost"]),
                        why=(f"{verb} {str(label).lower()} from {fmt(par, cur)} to {fmt(par, r['tested_value'])}: removes {int(r['fp_removed'])} of the "
                             f"reviewed false positives, loses {int(r['tp_lost'])} true positives; precision on reviewed alerts "
                             f"becomes {r['precision_after_pct']}%.")))
    return pd.DataFrame(out).sort_values("fp_removed", ascending=False).reset_index(drop=True) if out else pd.DataFrame()


def sample(lab, sid: str, setting: dict, n: int = 20, seed: int = 1, low: float | None = None, path=None) -> pd.DataFrame:
    """A random sample of below-the-line alerts for investigators to review on purpose: accounts that would alert
    with every threshold at the THEMIS band floor (70%) but do not alert today. Rows fit dispositions.record()."""
    low = float(low or L.BTL_LOW)
    base = set(lab.run(sid, setting)["alerts"]["account_id"])
    ev = R.evaluate(sid, lab.measures(sid, setting), setting, lab.P, low)
    al = ev["alerts"]
    al = al[~al["account_id"].isin(base)].copy()
    if al.empty:
        return pd.DataFrame(columns=["alert_id", "scenario_id", "account_id", "segment", "alert_time", "alert_t", "status",
                                     "reason", "dataset_key", "setting_fp"])
    al = al.sample(n=min(n, len(al)), random_state=seed)
    cols = [c[0] for c in R.RULES[sid]["conditions"]]
    m = lab.measures(sid, setting)[["account_id", "anchor_t"] + cols].rename(columns={"anchor_t": "alert_t"})
    al = al.merge(m, on=["account_id", "alert_t"], how="left")
    dkey = D.dataset_key(lab.ds)
    al["alert_id"] = [D.alert_id(dkey, sid, a, t, btl=True) for a, t in zip(al["account_id"], al["alert_t"])]
    al["scenario_id"] = sid
    al["segment"] = al["account_id"].map(lab.seg)
    al["alert_time"] = G.PERIOD_START + pd.to_timedelta(al["alert_t"], unit="s") \
        + pd.Timedelta(hours=R.window_hours(sid, setting))
    al["reason"] = [R.explain(sid, r, setting, lab.P, failed_only=True) for _, r in al.iterrows()]
    al["dataset_key"] = dkey
    al["setting_fp"] = D.setting_fp(setting)
    last = D.latest(path)
    status = last.set_index("alert_id")["decision"].to_dict() if len(last) else {}
    al["status"] = al["alert_id"].map(status).fillna("pending")
    return al[["alert_id", "scenario_id", "account_id", "segment", "alert_time", "alert_t", "status", "reason",
               "dataset_key", "setting_fp"] + cols].sort_values("account_id").reset_index(drop=True)
