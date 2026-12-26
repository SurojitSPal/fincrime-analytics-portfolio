"""Synthetic figures for the theme screens (TM, mule, sanctions, KYC, cases, geography, controls, AI model).

Seeded and made up, like cc_data. Where a figure can come from the alert history in cc_data (scenarios,
ageing, outcomes, states) it does; the rest is generated here with the same seed. No real data.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

import cc_data as D


def _rng(w: D.World, salt: int) -> np.random.Generator:
    return np.random.default_rng(D.SEED * 1009 + salt + int(w.now.strftime("%Y%m%d")))


# ------------------------------------------------------------------ transaction monitoring
def tm(w: D.World, days: int, bands=None) -> dict:
    cur, prev = D.window(w, days, bands)
    dec, pdec = cur[cur["status"] == "Decided"], prev[prev["status"] == "Decided"]
    esc, pesc = (dec["outcome"] == "Escalated").sum(), (pdec["outcome"] == "Escalated").sum()
    fpr = (dec["outcome"] != "Escalated").mean() * 100 if len(dec) else 0
    pfpr = (pdec["outcome"] != "Escalated").mean() * 100 if len(pdec) else 0
    sla = (dec["tat_h"] <= 48).mean() * 100 if len(dec) else 0
    psla = (pdec["tat_h"] <= 48).mean() * 100 if len(pdec) else 0
    k = {x["key"]: x for x in D.kpis(w, days, bands)}
    open_ = w.alerts[w.alerts["status"] == "Open"]
    age_d = (w.now - open_["ts"]).dt.total_seconds() / 86400
    buckets = pd.cut(age_d, [-0.01, 1, 3, 7, 15, 9999], labels=["0-1d", "2-3d", "4-7d", "8-15d", "16d+"]).value_counts().sort_index()
    g = cur.groupby("typology")
    eff = pd.DataFrame({"alerts": g.size(), "decided": g["status"].apply(lambda s: (s == "Decided").sum()),
                        "cases": g["outcome"].apply(lambda s: (s == "Escalated").sum())}).reset_index()
    eff["fp"] = np.where(eff["decided"] > 0, (1 - eff["cases"] / eff["decided"].clip(lower=1)) * 100, 0)
    eff = eff.sort_values("alerts", ascending=False).reset_index(drop=True)
    tat = dec.groupby(dec["ts"].dt.date)["tat_h"].mean()
    return dict(kpis=[
        dict(key="txns", label="Transactions monitored", value=k["txns"]["value"], delta=k["txns"]["delta"]),
        dict(key="alerts", label="Total alerts", value=k["alerts"]["value"], delta=k["alerts"]["delta"]),
        dict(key="str", label="Escalated to case", value=f"{esc:,}", delta=D.pct_change(esc, pesc)),
        dict(key="high", label="False positive rate", value=f"{fpr:.1f}%", delta=fpr - pfpr, pts=True, good_down=True),
        dict(key="score", label="SLA compliance (48h)", value=f"{sla:.1f}%", delta=sla - psla, pts=True),
    ], scenarios=cur["typology"].value_counts(), ageing=buckets, eff=eff, tat=tat,
        tat_avg=float(dec["tat_h"].mean()) if len(dec) else 0.0, bands=D.band_counts(cur))


# ------------------------------------------------------------------ cyber fraud and mule accounts
CYBER_TYPES = ["UPI fraud", "Investment / trading scam", "Digital arrest scam", "Job / task scam", "Loan app extortion",
               "Account takeover"]
CHANNEL_MIX = [("UPI", 41), ("Internet banking", 19), ("Cards", 15), ("IMPS / NEFT", 14), ("AePS", 6), ("Wallets", 5)]


def mule(w: D.World, days: int) -> dict:
    r = _rng(w, 11)
    months = pd.date_range(end=pd.Timestamp(w.now.date()).replace(day=1), periods=12, freq="MS")
    comp = (np.linspace(900, 1500, 12) * r.normal(1, 0.08, 12)).round()
    loss = comp * r.normal(1.9e5, 2.0e4, 12)                     # rupees reported lost per month
    cur, prev = D.window(w, days)
    mule_types = ["Rapid pass-through (mule layering)", "Many-to-one inflow (mule hub)", "AePS / ATM cash-out"]
    mules = cur[cur["typology"].isin(mule_types) & (cur["band"] == "High")]["customer"].nunique()
    pmules = prev[prev["typology"].isin(mule_types) & (prev["band"] == "High")]["customer"].nunique()
    f = days / 30
    c_now, c_prev = comp[-1] * f, comp[-2] * f
    l_now, l_prev = loss[-1] * f, loss[-2] * f
    held = l_now * 0.27
    types = pd.Series(r.dirichlet([9, 7, 4, 5, 3, 3]) * 100, index=CYBER_TYPES).sort_values(ascending=False)
    return dict(kpis=[
        dict(key="high", label="Reported loss", value=D.fmt_inr(l_now), delta=D.pct_change(l_now, l_prev), good_down=True),
        dict(key="alerts", label="Money put on hold", value=D.fmt_inr(held), delta=8.6),
        dict(key="str", label="Mule accounts flagged", value=f"{mules:,}", delta=D.pct_change(mules, pmules)),
        dict(key="txns", label="Complaints received", value=f"{int(c_now):,}", delta=D.pct_change(c_now, c_prev), good_down=True),
        dict(key="score", label="Golden-hour actions", value="63.4%", delta=4.1, pts=True),
    ], months=months, comp=comp, loss=loss, types=types, channels=CHANNEL_MIX, net=network(w))


def network(w: D.World, hubs: int = 3) -> dict:
    """A small made-up mule network: victims -> first-layer mules -> hub -> cash-out points."""
    r = _rng(w, 23)
    nodes, edges = [], []
    centres = [(0.0, 0.0), (2.6, 0.9), (1.2, -2.2)][:hubs]
    for h, (cx, cy) in enumerate(centres):
        hub = f"H{h}"
        nodes.append((hub, cx, cy, "Mule hub"))
        n1 = int(r.integers(4, 7))
        for i in range(n1):
            a = 2 * np.pi * i / n1 + r.normal(0, .15)
            m = f"M{h}{i}"
            mx, my = cx + 0.9 * np.cos(a), cy + 0.9 * np.sin(a)
            nodes.append((m, mx, my, "First-layer mule"))
            edges.append((m, hub))
            for j in range(int(r.integers(1, 4))):
                b = a + r.normal(0, .35)
                v = f"V{h}{i}{j}"
                nodes.append((v, mx + 0.75 * np.cos(b), my + 0.75 * np.sin(b), "Victim (complaint)"))
                edges.append((v, m))
        for k in range(int(r.integers(1, 3))):
            a = r.uniform(0, 2 * np.pi)
            c = f"C{h}{k}"
            nodes.append((c, cx + 0.45 * np.cos(a), cy + 0.45 * np.sin(a), "Cash-out (ATM / AePS)"))
            edges.append((hub, c))
    edges.append(("H0", "H1"))
    edges.append(("H0", "H2"))
    return dict(nodes=pd.DataFrame(nodes, columns=["id", "x", "y", "role"]), edges=edges)


def district_heat(w: D.World, district_states: list[tuple[str, str]]) -> pd.DataFrame:
    """Mule-account count per district (map file names), weighted by the state weights in cc_data."""
    r = _rng(w, 31)
    wt = {s[0]: s[2] for s in D.STATES}
    rows = []
    for state, dist in district_states:
        base = wt.get(state, 0.2)
        rows.append((f"{state}|{dist}", state, dist, int(r.gamma(1.1, base * 2.2))))
    return pd.DataFrame(rows, columns=["id", "state", "district", "mules"])


# ------------------------------------------------------------------ sanctions screening
LISTS = [("UN Security Council", 31), ("OFAC SDN", 38), ("OFAC non-SDN", 9), ("UAPA (MHA)", 22)]


def sanctions(w: D.World, days: int) -> dict:
    r = _rng(w, 41)
    cur, prev = D.window(w, days)
    s, ps = cur[cur["typology"] == "Sanctions name match"], prev[prev["typology"] == "Sanctions name match"]
    true = int(round(len(s) * 0.06)) or 1
    dec = s[s["status"] == "Decided"]
    fp = (dec["outcome"] != "Escalated").mean() * 100 if len(dec) else 0
    held = s[s["band"] == "High"]["amount"].sum()
    daily = s.groupby(s["ts"].dt.date).size()
    open_ = w.alerts[(w.alerts["status"] == "Open") & (w.alerts["typology"] == "Sanctions name match")]
    age_d = (w.now - open_["ts"]).dt.total_seconds() / 86400
    ageing = pd.cut(age_d, [-0.01, 1, 3, 9999], labels=["0-1d", "2-3d", ">3d"]).value_counts().sort_index()
    upd = [(n, int(r.integers(2, 20))) for n, _ in LISTS]
    return dict(kpis=[
        dict(key="txns", label="Screening coverage", value="99.6%", delta=0.1, pts=True),
        dict(key="alerts", label="Sanctions alerts", value=f"{len(s):,}", delta=D.pct_change(len(s), len(ps))),
        dict(key="str", label="True matches", value=f"{true}", delta=None),
        dict(key="high", label="False positive rate", value=f"{fp:.1f}%", delta=-0.6, pts=True, good_down=True),
        dict(key="score", label="Amount held for review", value=D.fmt_inr(held), delta=D.pct_change(len(s), len(ps))),
    ], lists=LISTS, match=[("Exact", 18), ("Fuzzy spelling", 46), ("Alias", 21), ("Transliteration", 15)],
        daily=daily, ageing=ageing, updated=upd)


# ------------------------------------------------------------------ KYC / EDD
def kyc(w: D.World) -> dict:
    r = _rng(w, 51)
    c = w.customers
    bc = D.band_counts(c)
    edd_due = bc["High"]
    edd = [("Completed", int(edd_due * 0.78)), ("In progress", int(edd_due * 0.14)), ("Overdue", edd_due - int(edd_due * 0.78) - int(edd_due * 0.14))]
    seg = c.groupby("segment")["band"].apply(lambda s: (s == "High").mean() * 100).sort_values(ascending=False)
    months = pd.date_range(start=pd.Timestamp(w.now.date()).replace(day=1), periods=6, freq="MS")
    due = r.integers(140, 260, 6)
    return dict(kpis=[
        dict(key="txns", label="Customers (fictional bank)", value=f"{len(c):,}", delta=None),
        dict(key="high", label="High-risk customers", value=f"{bc['High']:,}", delta=2.4, good_down=True),
        dict(key="str", label="EDD overdue", value=f"{edd[2][1]:,}", delta=-9.0, good_down=True),
        dict(key="alerts", label="PEP customers", value=f"{int(len(c) * 0.011):,}", delta=None),
        dict(key="score", label="Periodic review on time", value="94.1%", delta=1.3, pts=True),
    ], bands=bc, edd=edd, seg=seg, months=months, due=due)


# ------------------------------------------------------------------ investigations and cases
def cases(w: D.World, days: int) -> dict:
    r = _rng(w, 61)
    esc = w.alerts[w.alerts["outcome"] == "Escalated"]
    cur = esc[esc["ts"] > w.now - timedelta(days=days)]
    n_open = int(len(cur) * 0.38)
    ages = r.gamma(1.4, 6.0, n_open)
    ageing = pd.cut(pd.Series(ages), [-0.01, 7, 15, 30, 9999], labels=["0-7d", "8-15d", "16-30d", ">30d"]).value_counts().sort_index()
    overdue = int((ages > 15).sum())
    stages = [("Triage", int(n_open * .22)), ("Investigating", int(n_open * .41)), ("Second-person check", int(n_open * .17)),
              ("Decision", int(n_open * .2))]
    prio = [("Critical", 11), ("High", 34), ("Medium", 38), ("Low", 17)]
    disp = [("No suspicion", 58), ("STR drafted", 27), ("Account freeze advised", 9), ("Referred to LEA", 6)]
    wk = pd.date_range(end=pd.Timestamp(w.now.date()), periods=12, freq="W-MON")
    opened = (np.linspace(150, 210, 12) * r.normal(1, .07, 12)).round()
    closed = (opened * r.normal(0.97, .06, 12)).round()
    strs = int(w.daily.tail(days)["str_drafts"].sum())
    return dict(kpis=[
        dict(key="txns", label="Open cases", value=f"{n_open:,}", delta=-6.0, good_down=True),
        dict(key="high", label="Overdue cases (15d+)", value=f"{overdue:,}", delta=-11.0, good_down=True),
        dict(key="alerts", label="Avg. case TAT", value=f"{ages.mean():.1f} days", delta=-8.0, good_down=True),
        dict(key="str", label="STR drafts", value=f"{strs:,}", delta=None),
        dict(key="score", label="Second-person check pass", value="95.2%", delta=0.7, pts=True),
    ], ageing=ageing, stages=stages, prio=prio, disp=disp, weeks=wk, opened=opened, closed=closed)


# ------------------------------------------------------------------ geography
REGION = {"North": ["Haryana", "Punjab", "NCT of Delhi", "Himachal Pradesh", "Jammu & Kashmir", "Uttarakhand", "Chandigarh", "Uttar Pradesh"],
          "West": ["Rajasthan", "Gujarat", "Maharashtra", "Goa"],
          "East": ["Bihar", "Jharkhand", "West Bengal", "Odisha"],
          "South": ["Karnataka", "Tamil Nadu", "Kerala", "Andhra Pradesh", "Puducherry"],
          "Central": ["Madhya Pradesh", "Chhattisgarh"],
          "North-East": ["Assam", "Tripura", "Meghalaya", "Manipur", "Nagaland", "Mizoram", "Sikkim", "Arunanchal Pradesh"]}


def corridors(w: D.World) -> list[tuple[str, str, float]]:
    """Made-up money corridors between states (where layered money moves next)."""
    r = _rng(w, 71)
    pairs = [("Maharashtra", "Rajasthan"), ("Karnataka", "Jharkhand"), ("NCT of Delhi", "Haryana"), ("Tamil Nadu", "West Bengal"),
             ("Gujarat", "Uttar Pradesh"), ("Andhra Pradesh", "Bihar"), ("Kerala", "Rajasthan")]
    vals = np.sort(r.uniform(6, 28, len(pairs)))[::-1]
    return [(a, b, float(v)) for (a, b), v in zip(pairs, vals)]


def regions(state_df: pd.DataFrame) -> pd.Series:
    m = {s: reg for reg, ss in REGION.items() for s in ss}
    return state_df.assign(region=state_df["state"].map(m)).groupby("region")["alerts"].sum().sort_values(ascending=False)


# ------------------------------------------------------------------ control testing
AREAS = ["TM scenarios", "Sanctions screening", "KYC / CDD", "Fraud monitoring", "STR reporting", "Data quality"]


def controls(w: D.World) -> dict:
    r = _rng(w, 81)
    q = ["Q1", "Q2", "Q3", "Q4"]
    heat = np.clip(r.normal(90, 6, (len(AREAS), 4)), 62, 100).round()
    heat[AREAS.index("Data quality"), 2] = 71
    months = pd.date_range(end=pd.Timestamp(w.now.date()).replace(day=1), periods=9, freq="MS")
    opened = r.integers(4, 14, 9)
    closed = np.clip(opened + r.integers(-3, 3, 9), 1, None)
    tested = 245
    failed = int(round(tested * 0.052))
    issues = ["Two TM scenarios missing a below-the-line test this quarter",
              "Name-cleaning list not reviewed since the last list update",
              "Data feed gaps in three days of AePS records", "STR narrative template missing a grounds section"]
    return dict(kpis=[
        dict(key="txns", label="Controls tested", value=f"{tested}", delta=None),
        dict(key="alerts", label="Passed", value=f"{100 - failed / tested * 100:.1f}%", delta=0.8, pts=True),
        dict(key="high", label="Failed", value=f"{failed}", delta=None),
        dict(key="str", label="Open findings", value=f"{int(opened[-3:].sum() - closed[-3:].sum() + 9)}", delta=None),
        dict(key="score", label="Corrective actions on track", value="92%", delta=3.0, pts=True),
    ], areas=AREAS, quarters=q, heat=heat, months=months, opened=opened, closed=closed, issues=issues)


# ------------------------------------------------------------------ AI risk score model (measured on a labelled synthetic set)
FACTORS = [("Pass-through speed", 0.24), ("Fan-in from unrelated senders", 0.19), ("Linked to complaint-tagged accounts", 0.17),
           ("Cash-out share", 0.13), ("Account age at first inflow", 0.11), ("Shared device / mobile", 0.09), ("Income profile gap", 0.07)]


def model(w: D.World, threshold: int = 80) -> dict:
    """Score a labelled synthetic set the way the explainable score would, then measure it honestly."""
    r = _rng(w, 91)
    n = 4000
    y = r.random(n) < 0.08                                     # 8% true mules in the made-up set
    score = np.where(y, r.normal(82, 10, n), r.normal(46, 17, n)).clip(0, 100)
    order = np.argsort(-score)
    ys = y[order]
    tpr = np.concatenate([[0], np.cumsum(ys) / ys.sum()])
    fpr = np.concatenate([[0], np.cumsum(~ys) / (~ys).sum()])
    auc = float(np.trapezoid(tpr, fpr)) if hasattr(np, "trapezoid") else float(np.trapz(tpr, fpr))
    pred = score >= threshold
    tp, fp_, fn = int((pred & y).sum()), int((pred & ~y).sum()), int((~pred & y).sum())
    prec = tp / max(tp + fp_, 1) * 100
    rec = tp / max(tp + fn, 1) * 100
    f1 = 2 * prec * rec / max(prec + rec, 1e-9)
    ths = np.arange(40, 96, 2)
    pr = [((score >= t) & y).sum() / max((score >= t).sum(), 1) * 100 for t in ths]
    rc = [((score >= t) & y).sum() / y.sum() * 100 for t in ths]
    warn = ["Mule-hub links up in two eastern states this week", "Cash-out share rising on AePS", "New typology pattern: layered UPI then IMPS"]
    return dict(kpis=[
        dict(key="score", label="AUC (synthetic test set)", value=f"{auc:.3f}", delta=None),
        dict(key="txns", label=f"Precision at {threshold}", value=f"{prec:.1f}%", delta=None),
        dict(key="alerts", label=f"Recall at {threshold}", value=f"{rec:.1f}%", delta=None),
        dict(key="str", label="F1 score", value=f"{f1:.1f}", delta=None),
        dict(key="high", label="Predicted high-risk share", value=f"{pred.mean() * 100:.1f}%", delta=None),
    ], fpr=fpr[::20], tpr=tpr[::20], auc=auc, score=score, y=y, ths=ths, pr=pr, rc=rc, factors=FACTORS, warn=warn,
        threshold=threshold, counts=dict(tp=tp, fp=fp_, fn=fn, tn=int(n - tp - fp_ - fn)))
