"""Test runner for the Scenario lab: run a rule on synthetic data and score it
against the answer key.

Words used on screen (and why):
  Caught           planted mules of the typology the rule is aimed at, that alerted
  Missed           planted mules of that typology that did not alert (with the reason)
  Also caught      planted mules of OTHER typologies that alerted: real hits, but not the rule's job
  Wrongly flagged  genuine customers or look-alikes that alerted (false positives)
  Precision        of all alerts, the share that were real mules  (THEMIS calls it yield)
  Recall           of the planted mules aimed at, the share caught (THEMIS calls it capture)
  BTL exposure     share of aimed-at mules that sit in the below-the-line band:
                   not caught now, but caught if every threshold were 70% of its value
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

import generator as G
import integrations as I
import rules as R

TM, TM_SOURCE = I.themis_metrics()
BTL_LOW = float(TM.BTL_LOW)


def pct(n, d):
    return None if not d else round(100.0 * n / d, 1)


class Lab:
    def __init__(self, ds: G.Dataset, cfg: dict):
        self.ds = ds
        self.cfg = cfg
        self.P = R.prepare(ds)
        self._m = {}
        self._runs = {}
        key = ds.accounts.set_index("account_id")
        self.role = key["role"]
        self.typ = key["typology"]
        self.look = key["lookalike_of"]
        self.seg = key["segment"]
        self.start = ds.answer.set_index("account_id")["activity_start"]

    # -------------------------------------------------------------- core
    def measures(self, sid: str, setting: dict) -> pd.DataFrame:
        k = (sid, json.dumps(R.window_params(sid, setting), sort_keys=True, default=str))
        if k not in self._m:
            self._m[k] = R.RULES[sid]["measure"](self.P, setting["params"])
        return self._m[k]

    def run(self, sid: str, setting: dict, scale: float = 1.0, minutes_per_alert: float = 30) -> dict:
        k = (sid, json.dumps({x: setting[x] for x in ("params", "overrides", "population")}, sort_keys=True, default=str),
             scale, minutes_per_alert)
        if k not in self._runs:
            self._runs[k] = self._run(sid, setting, scale, minutes_per_alert)
        return self._runs[k]

    def _run(self, sid, setting, scale, minutes_per_alert):
        ev = R.evaluate(sid, self.measures(sid, setting), setting, self.P, scale)
        al = ev["alerts"].copy()
        al["role"] = al["account_id"].map(self.role)
        al["typology"] = al["account_id"].map(self.typ)
        al["lookalike_of"] = al["account_id"].map(self.look)
        al["segment"] = al["account_id"].map(self.seg)
        al["window_start"] = G.PERIOD_START + pd.to_timedelta(al["alert_t"], unit="s")
        al["alert_time"] = al["window_start"] + pd.Timedelta(hours=R.window_hours(sid, setting))
        targets = R.RULES[sid]["targets"]
        aimed = self.ds.answer[self.ds.answer["typology"].isin(targets)]
        flagged = set(al["account_id"])
        caught = aimed[aimed["account_id"].isin(flagged)]
        missed = aimed[~aimed["account_id"].isin(flagged)].copy()
        missed["segment"] = missed["account_id"].map(self.seg)
        missed["why_missed"] = [self._why(sid, setting, a) for a in missed["account_id"]]
        also = al[(al["role"] == "mule") & ~al["typology"].isin(targets)]
        wrong = al[al["role"] != "mule"]
        n_al, n_true = len(al), int((al["role"] == "mule").sum())
        # below-the-line band, THEMIS definition: not firing now, firing at 70% of every threshold
        band = set()
        if scale == 1.0:
            loose = R.evaluate(sid, self.measures(sid, setting), setting, self.P, BTL_LOW)["alerts"]
            band = set(loose["account_id"]) - flagged
        aimed_btl = int(aimed["account_id"].isin(band).sum())
        band_mules = int(sum(self.role.get(a) == "mule" for a in band))
        lag = (al.set_index("account_id")["alert_time"] - self.start).dropna().dt.total_seconds() / 3600
        lag = lag[lag.index.isin(caught["account_id"])].clip(lower=0)
        y, c, b = pct(n_true, n_al), pct(len(caught), len(aimed)), pct(aimed_btl, len(aimed))
        if n_al == 0 and len(aimed):
            y = 0.0
        rec = len(caught) / len(aimed) if len(aimed) else 0.0
        prec = n_true / n_al if n_al else 0.0
        return dict(
            sid=sid, alerts=al, caught=caught, missed=missed, also=also, wrong=wrong, band=band,
            n_alerts=n_al, n_aimed=len(aimed), n_caught=len(caught), n_missed=len(missed), n_also=len(also),
            n_wrong=len(wrong), n_wrong_lookalike=int((wrong["role"] == "look-alike").sum()),
            precision=prec, recall=rec, f1=(2 * prec * rec / (prec + rec)) if prec + rec else 0.0,
            yield_pct=y, capture_pct=c, btl_pct=b, tier=TM.tier(y, c, b),
            band_accounts=len(band), band_mules=band_mules, aimed_btl=aimed_btl,
            median_hours_to_detect=float(lag.median()) if len(lag) else None,
            alerts_per_true_hit=(n_al / n_true) if n_true else None,
            analyst_hours=n_al * minutes_per_alert / 60.0,
            hours_per_true_hit=(n_al * minutes_per_alert / 60.0 / n_true) if n_true else None,
        )

    def _why(self, sid, setting, aid):
        if self.seg.get(aid) not in setting["population"]:
            return f"outside the rule's population ({self.seg.get(aid)} not in scope)"
        cl = self.measures(sid, setting)
        cl = cl[cl["account_id"] == aid]
        if cl.empty:
            return "no activity of the kind this rule looks at"
        ev = R.evaluate(sid, cl, setting, self.P)
        row = ev["closest"].iloc[0]
        txt = R.explain(sid, row, setting, self.P, failed_only=True)
        return txt or "passes each condition in different windows, never all in one"

    # ----------------------------------------------------- summaries
    @staticmethod
    def summary(res: dict) -> dict:
        keys = ["n_alerts", "n_aimed", "n_caught", "n_missed", "n_also", "n_wrong", "n_wrong_lookalike",
                "precision", "recall", "f1", "yield_pct", "capture_pct", "btl_pct", "tier", "band_accounts",
                "band_mules", "median_hours_to_detect", "alerts_per_true_hit", "analyst_hours", "hours_per_true_hit"]
        return {k: (round(res[k], 4) if isinstance(res[k], float) else res[k]) for k in keys}

    def sweep(self, sid, setting, param, values, segment=None) -> pd.DataFrame:
        """segment=None moves the main value (segment overrides stay); a segment name moves only that segment."""
        rows = []
        for v in values:
            s = _with(setting, param, v, segment)
            r = self.run(sid, s)
            rows.append(dict(value=v, alerts=r["n_alerts"], caught=r["n_caught"], missed=r["n_missed"],
                             wrongly_flagged=r["n_wrong"], also_caught=r["n_also"], precision=r["precision"],
                             recall=r["recall"], f1=r["f1"], tier=r["tier"], btl_pct=r["btl_pct"]))
        return pd.DataFrame(rows)

    def btl_ladder(self, sid, setting, steps=(1.0, 0.9, 0.8, 0.7)) -> pd.DataFrame:
        """Loosen every threshold step by step and look at what the extra alerts are."""
        base = set(self.run(sid, setting)["alerts"]["account_id"])
        aimed = set(self.ds.answer.loc[self.ds.answer["typology"].isin(R.RULES[sid]["targets"]), "account_id"])
        rows = []
        for s in steps:
            al = set(R.evaluate(sid, self.measures(sid, setting), setting, self.P, s)["alerts"]["account_id"])
            extra = al - base
            em = sum(self.role.get(a) == "mule" for a in extra)
            rows.append(dict(level=f"{int(round(s * 100))}% of thresholds", alerts=len(al), extra_alerts=len(extra),
                             extra_real_mules=int(em), extra_genuine=len(extra) - int(em),
                             extra_aimed_mules=len(extra & aimed),
                             extra_productive_pct=pct(em, len(extra))))
        return pd.DataFrame(rows)

    def segment_view(self, res) -> pd.DataFrame:
        al = res["alerts"]
        rows = []
        for seg in R.SEGMENTS:
            a = al[al["segment"] == seg]
            n_acc = int((self.seg == seg).sum())
            rows.append(dict(segment=seg, accounts=n_acc, alerts=len(a), real_mules=int((a["role"] == "mule").sum()),
                             wrongly_flagged=int((a["role"] != "mule").sum()),
                             alert_rate_pct=pct(len(a), n_acc) or 0.0,
                             precision_pct=pct(int((a["role"] == "mule").sum()), len(a))))
        return pd.DataFrame(rows)

    def coverage(self, cfg=None) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Typology x scenario: share of each typology's planted mules each rule catches."""
        cfg = cfg or self.cfg
        ans = self.ds.answer
        mat, summ = {}, []
        flagged_any = set()
        for sid in R.RULES:
            r = self.run(sid, cfg[sid])
            f = set(r["alerts"]["account_id"])
            flagged_any |= f
            mat[sid] = {t: pct(int(g["account_id"].isin(f).sum()), len(g)) for t, g in ans.groupby("typology")}
            summ.append(dict(scenario=sid, name=R.RULES[sid]["name"], alerts=r["n_alerts"], wrongly_flagged=r["n_wrong"],
                             precision=r["precision"], recall=r["recall"], tier=r["tier"]))
        m = pd.DataFrame(mat)
        m["Any rule"] = [pct(int(g["account_id"].isin(flagged_any).sum()), len(g)) for _, g in ans.groupby("typology")]
        return m, pd.DataFrame(summ)

    def overlap(self, cfg=None) -> pd.DataFrame:
        cfg = cfg or self.cfg
        sets = {sid: set(self.run(sid, cfg[sid])["alerts"]["account_id"]) for sid in R.RULES}
        out = pd.DataFrame(index=list(sets), columns=list(sets), dtype=float)
        for a in sets:
            for b in sets:
                out.loc[a, b] = pct(len(sets[a] & sets[b]), len(sets[a])) or 0.0
        return out


def stability(sid, setting, gen_settings: dict, seeds=(11, 23, 37, 51, 73)) -> pd.DataFrame:
    """Same rule on fresh synthetic populations: does the result hold, or was it luck?"""
    rows = []
    for s in seeds:
        gs = dict(gen_settings, seed=s)
        lab = Lab(G.generate(**{k: gs[k] for k in ("n_genuine", "mules_per_typology", "lookalikes_per_typology", "difficulty", "seed")}), {})
        r = lab.run(sid, setting)
        rows.append(dict(seed=s, alerts=r["n_alerts"], caught=r["n_caught"], aimed=r["n_aimed"],
                         wrongly_flagged=r["n_wrong"], precision=r["precision"], recall=r["recall"], tier=r["tier"]))
    return pd.DataFrame(rows)


def best_balance(sw: pd.DataFrame):
    if sw.empty or sw["f1"].max() <= 0:
        return None
    return sw.loc[sw["f1"].idxmax()]


def _with(setting, param, value, segment=None):
    s = json.loads(json.dumps(setting, default=str))
    s["population"] = list(setting["population"])
    s["meta"] = setting["meta"]
    if segment:
        s["overrides"].setdefault(param, {})[segment] = value
    else:
        s["params"][param] = value
    return s


def copy_setting(setting):
    return _with(setting, next(iter(setting["params"])), next(iter(setting["params"].values())))


def sweep_values(setting, param, n=12, segment=None):
    v = float(setting["overrides"].get(param, {}).get(segment, setting["params"][param]) if segment else setting["params"][param])
    kind = setting["meta"].get(param, {}).get("unit", "")
    if kind == "ratio":
        return [round(x, 2) for x in np.linspace(max(0.05, v - 0.4), min(1.0, v + 0.25), n)]
    if kind in ("count", "days", "hours", "x"):
        lo, hi = max(1, int(v * 0.4)), int(np.ceil(v * 2.0))
        vals = sorted(set(int(round(x)) for x in np.linspace(lo, hi, n)))
        return vals
    return [round(x, -3) for x in np.linspace(v * 0.3, v * 2.0, n)]
