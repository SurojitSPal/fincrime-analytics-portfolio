"""Scenario rules for the Scenario lab.

A rule has two parts, kept apart on purpose (the same split THEMIS uses):

  1. Measures: for every "anchor" (usually a credit), what happened in the
     window after it: how many different senders, how much came in, how much
     left as cash, and so on. Measures depend only on the window settings.
  2. Conditions: compare each measure with a threshold. Thresholds can differ
     by customer segment. Changing a threshold is a filter on stored measures,
     so a threshold sweep is fast and never re-reads the data.

An account alerts when at least one anchor passes every condition. For
accounts that do not alert, the lab keeps the anchor that came closest, so it
can say exactly why a planted mule was missed ("4 senders, rule needs 5").

All parameters live in config/scenarios.csv and can be changed on screen
without code.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

DAY = 86400
HOUR = 3600
THIRD_PARTY = {"individual", "business"}
DIGITAL = {"UPI", "IMPS", "NEFT", "RTGS"}
CONFIG = Path(__file__).resolve().parent / "config" / "scenarios.csv"
NEW_PAYEE_DAYS = 7
SEGMENTS = ["salaried", "student", "senior", "self_employed", "merchant"]


# ===================================================================== data prep
@dataclass
class Prepared:
    """Per-account arrays, built once per dataset."""
    acc: dict                      # account_id -> dict of numpy arrays
    segment: dict
    open_t: dict                   # account open time, seconds from period start
    income: dict
    cluster: dict                  # account_id -> largest number of accounts sharing one of its devices
    accounts: pd.DataFrame = field(repr=False, default=None)


def prepare(ds) -> Prepared:
    tx = ds.txns
    acc = {}
    # a payee is "new" when the account first paid it no more than 7 days earlier (or this is the first payment)
    dr = tx[tx["direction"] == "DR"]
    first_paid = dr.groupby(["account_id", "counterparty"])["t"].transform("min")
    new_payee = pd.Series(False, index=tx.index)
    new_payee.loc[dr.index] = (dr["counterparty"].notna() & ((dr["t"] - first_paid) <= NEW_PAYEE_DAYS * DAY)).values
    tx = tx.assign(new_payee=new_payee.values)
    for aid, g in tx.groupby("account_id", sort=False):
        acc[aid] = dict(
            t=g["t"].to_numpy(np.int64), cr=(g["direction"] == "CR").to_numpy(), amt=g["amount"].to_numpy(float),
            ch=g["channel"].to_numpy(object), cp=g["counterparty"].to_numpy(object),
            cpt=g["counterparty_type"].to_numpy(object), loc=g["location"].to_numpy(object),
            new=g["new_payee"].to_numpy(bool))
    a = ds.accounts.set_index("account_id")
    start = pd.Timestamp(ds.settings.get("period_start", "2026-01-01"))
    open_t = ((a["open_date"] - start).dt.total_seconds()).to_dict()
    # shared devices: count distinct accounts per device over all digital debits
    d = tx.dropna(subset=["device_id"]).groupby("device_id")["account_id"].nunique()
    per_acc = tx.dropna(subset=["device_id"])[["account_id", "device_id"]].drop_duplicates()
    per_acc = per_acc.assign(n=per_acc["device_id"].map(d)).groupby("account_id")["n"].max().to_dict()
    return Prepared(acc, a["segment"].to_dict(), open_t, a["declared_monthly_income"].to_dict(), per_acc, ds.accounts)


def _win(t_anchor, t_ev, lo, hi):
    """Boolean matrix: event k falls in [anchor + lo, anchor + hi]."""
    d = t_ev[None, :] - t_anchor[:, None]
    return (d >= lo) & (d <= hi)


def _distinct(M, t_anchor, cps, t_ev):
    """Number of different counterparties per anchor window (first time each is seen inside it)."""
    prev = np.full(len(cps), -1e18)
    last = {}
    for k, c in enumerate(cps):
        if c in last:
            prev[k] = t_ev[last[c]]
        last[c] = k
    return (M & (prev[None, :] < t_anchor[:, None])).sum(1)


def _rows(aid, t_anchor, **cols):
    n = len(t_anchor)
    out = {"account_id": [aid] * n, "anchor_t": t_anchor}
    out.update(cols)
    return pd.DataFrame(out)


def _concat(parts, cols):
    parts = [p for p in parts if len(p)]
    if not parts:
        return pd.DataFrame(columns=["account_id", "anchor_t"] + cols)
    return pd.concat(parts, ignore_index=True)


# ===================================================================== measures
def m_rapid_cashout(P: Prepared, w: dict) -> pd.DataFrame:
    wc, wo = float(w["credit_window_hours"]) * HOUR, float(w["cashout_window_hours"]) * HOUR
    chans = set(str(w["cashout_channels"]).replace(",", ";").split(";")) - {""}
    parts = []
    for aid, a in P.acc.items():
        cm = a["cr"] & np.isin(a["cpt"], list(THIRD_PARTY))
        if not cm.any():
            continue
        tc, ac, cpc = a["t"][cm], a["amt"][cm], a["cp"][cm]
        anc = tc[tc >= 0]
        if not len(anc):
            continue
        M = _win(anc, tc, 0, wc)
        total = M @ ac
        rem = _distinct(M, anc, cpc, tc)
        om = (~a["cr"]) & np.isin(a["ch"], list(chans))
        cash = _win(anc, a["t"][om], 0, wc + wo) @ a["amt"][om] if om.any() else np.zeros(len(anc))
        parts.append(_rows(aid, anc, remitters=rem, credit_total=total,
                           cashout_ratio=np.divide(cash, total, out=np.zeros_like(total), where=total > 0)))
    return _concat(parts, ["remitters", "credit_total", "cashout_ratio"])


def m_pass_through(P, w):
    win = float(w["window_hours"]) * HOUR
    new_only = str(w.get("new_payees_only", "1")) in ("1", "1.0", "True", "true", "yes")
    parts = []
    for aid, a in P.acc.items():
        cm = a["cr"] & np.isin(a["cpt"], list(THIRD_PARTY))
        if not cm.any():
            continue
        tc, ac = a["t"][cm], a["amt"][cm]
        anc = tc[tc >= 0]
        if not len(anc):
            continue
        M = _win(anc, tc, 0, win)
        total, count = M @ ac, M.sum(1)
        om = (~a["cr"]) & np.isin(a["ch"], list(DIGITAL)) & np.isin(a["cpt"], list(THIRD_PARTY))
        if new_only:
            om &= a["new"]
        out = _win(anc, a["t"][om], 0, win) @ a["amt"][om] if om.any() else np.zeros(len(anc))
        parts.append(_rows(aid, anc, credit_total=total, credit_count=count,
                           onward_ratio=np.divide(out, total, out=np.zeros_like(total), where=total > 0)))
    return _concat(parts, ["credit_total", "credit_count", "onward_ratio"])


def m_dormant(P, w):
    rw = float(w["reactivation_window_days"]) * DAY
    parts = []
    for aid, a in P.acc.items():
        t = a["t"]
        if len(t) < 2:
            continue
        gap = np.diff(t) / DAY
        idx = np.where((gap >= 30) & (t[1:] >= 0))[0] + 1
        if not len(idx):
            continue
        anc = t[idx]
        cm = a["cr"] & np.isin(a["cpt"], list(THIRD_PARTY))
        inc = _win(anc, t[cm], 0, rw) @ a["amt"][cm]
        dm = ~a["cr"]
        out = _win(anc, t[dm], 0, rw) @ a["amt"][dm]
        parts.append(_rows(aid, anc, dormant_days=gap[idx - 1], credit_total=inc,
                           out_ratio=np.divide(out, inc, out=np.zeros_like(inc), where=inc > 0)))
    return _concat(parts, ["dormant_days", "credit_total", "out_ratio"])


def m_structuring(P, w):
    ref, band = float(w["reference_amount"]), float(w["band_pct"]) / 100
    win = float(w["window_days"]) * DAY
    parts = []
    for aid, a in P.acc.items():
        m = a["cr"] & (a["ch"] == "CASH_DEP") & (a["amt"] >= ref * (1 - band)) & (a["amt"] < ref)
        if not m.any():
            continue
        t, amt, loc = a["t"][m], a["amt"][m], a["loc"][m]
        anc = t[t >= 0]
        if not len(anc):
            continue
        M = _win(anc, t, 0, win)
        parts.append(_rows(aid, anc, deposits=M.sum(1), deposit_total=M @ amt,
                           branches=_distinct(M, anc, loc, t)))
    return _concat(parts, ["deposits", "deposit_total", "branches"])


def m_vda(P, w):
    win = float(w["window_hours"]) * HOUR
    parts = []
    for aid, a in P.acc.items():
        cm = a["cr"] & np.isin(a["cpt"], list(THIRD_PARTY))
        vm = (~a["cr"]) & (a["cpt"] == "vda")
        if not cm.any() or not vm.any():
            continue
        tc, ac, cpc = a["t"][cm], a["amt"][cm], a["cp"][cm]
        anc = tc[tc >= 0]
        if not len(anc):
            continue
        M = _win(anc, tc, 0, win)
        total = M @ ac
        vda = _win(anc, a["t"][vm], 0, win + 24 * HOUR) @ a["amt"][vm]
        parts.append(_rows(aid, anc, remitters=_distinct(M, anc, cpc, tc), credit_total=total,
                           vda_ratio=np.divide(vda, total, out=np.zeros_like(total), where=total > 0)))
    return _concat(parts, ["remitters", "credit_total", "vda_ratio"])


def m_new_account_big_credit(P, w):
    exit_w = float(w["exit_window_hours"]) * HOUR
    excl_own = str(w.get("exclude_own_transfers", "1")) in ("1", "1.0", "True", "true", "yes")
    parts = []
    for aid, a in P.acc.items():
        cm = a["cr"] & np.isin(a["cpt"], list(THIRD_PARTY)) & (a["amt"] >= 20000) & (a["t"] >= 0)
        if not cm.any():
            continue
        anc, amt = a["t"][cm], a["amt"][cm]
        dm = ~a["cr"]
        if excl_own:
            dm &= a["cpt"] != "own_account"
        out = _win(anc, a["t"][dm], 0, exit_w) @ a["amt"][dm] if dm.any() else np.zeros(len(anc))
        inc = max(float(P.income.get(aid) or 0), 1000.0)
        parts.append(_rows(aid, anc, single_credit=amt, account_age_days=(anc - P.open_t[aid]) / DAY,
                           income_multiple=amt / inc, exit_ratio=np.minimum(out / amt, 1.5)))
    return _concat(parts, ["single_credit", "account_age_days", "income_multiple", "exit_ratio"])


def m_gaming(P, w):
    win = float(w["window_days"]) * DAY
    parts = []
    for aid, a in P.acc.items():
        gm = a["cr"] & (a["cpt"] == "gaming")
        if not gm.any():
            continue
        tg, ag = a["t"][gm], a["amt"][gm]
        anc = tg[tg >= 0]
        if not len(anc):
            continue
        M = _win(anc, tg, 0, win)
        total = M @ ag
        om = (~a["cr"]) & np.isin(a["ch"], list(DIGITAL)) & (a["cpt"] == "individual")
        out = _win(anc, a["t"][om], 0, win + DAY) @ a["amt"][om] if om.any() else np.zeros(len(anc))
        parts.append(_rows(aid, anc, gaming_credits=M.sum(1), gaming_total=total,
                           onward_ratio=np.divide(out, total, out=np.zeros_like(total), where=total > 0)))
    return _concat(parts, ["gaming_credits", "gaming_total", "onward_ratio"])


def m_shared_device(P, w):
    win = float(w["window_days"]) * DAY
    parts = []
    for aid, a in P.acc.items():
        size = P.cluster.get(aid, 1)
        cm = a["cr"] & (a["cpt"] == "individual")
        if not cm.any():
            continue
        tc, ac = a["t"][cm], a["amt"][cm]
        anc = tc[tc >= 0]
        if not len(anc):
            continue
        M = _win(anc, tc, 0, win)
        total = M @ ac
        om = (~a["cr"]) & np.isin(a["ch"], list(DIGITAL)) & np.isin(a["cpt"], list(THIRD_PARTY))
        out = _win(anc, a["t"][om], 0, win + DAY) @ a["amt"][om] if om.any() else np.zeros(len(anc))
        parts.append(_rows(aid, anc, accounts_on_device=np.full(len(anc), size), third_party_credits=M.sum(1),
                           onward_ratio=np.divide(out, total, out=np.zeros_like(total), where=total > 0)))
    return _concat(parts, ["accounts_on_device", "third_party_credits", "onward_ratio"])


# ===================================================================== rule catalogue
# condition = (measure, operator, threshold parameter, plain words, number format)
RULES = {
    "S1": dict(name="Rapid in, cash out", targets=["T1", "T2"], measure=m_rapid_cashout,
               conditions=[("remitters", ">=", "min_distinct_remitters", "different senders", "{:.0f}"),
                           ("credit_total", ">=", "min_credit_total", "money in (₹)", "{:,.0f}"),
                           ("cashout_ratio", ">=", "min_cashout_ratio", "share taken out as cash", "{:.0%}")],
               logic="Within {credit_window_hours} hours of a credit, at least {min_distinct_remitters} different senders "
                     "pay in at least ₹{min_credit_total}, and at least {min_cashout_ratio} of it leaves through "
                     "{cashout_channels} within a further {cashout_window_hours} hours."),
    "S2": dict(name="Pass-through layering", targets=["T3"], measure=m_pass_through,
               conditions=[("credit_count", ">=", "min_credit_count", "credits", "{:.0f}"),
                           ("credit_total", ">=", "min_credit_total", "money in (₹)", "{:,.0f}"),
                           ("onward_ratio", ">=", "min_onward_ratio", "share sent on", "{:.0%}")],
               logic="Within {window_hours} hours of a credit, at least {min_credit_count} third-party credits totalling "
                     "at least ₹{min_credit_total} arrive, and at least {min_onward_ratio} of that value is sent on "
                     "(new payees only: {new_payees_only})."),
    "S3": dict(name="Dormant account reactivation", targets=["T4"], measure=m_dormant,
               conditions=[("dormant_days", ">=", "min_dormant_days", "days silent before", "{:.0f}"),
                           ("credit_total", ">=", "min_credit_total", "money in (₹)", "{:,.0f}"),
                           ("out_ratio", ">=", "min_out_ratio", "share moved out", "{:.0%}")],
               logic="After at least {min_dormant_days} days without activity, the account receives at least "
                     "₹{min_credit_total} from third parties within {reactivation_window_days} days, and at least "
                     "{min_out_ratio} of it leaves in the same days."),
    "S4": dict(name="Cash structuring below the PAN amount", targets=["T5"], measure=m_structuring,
               conditions=[("deposits", ">=", "min_deposits", "cash deposits in the band", "{:.0f}"),
                           ("branches", ">=", "min_branches", "different branches", "{:.0f}")],
               logic="Within {window_days} days, at least {min_deposits} cash deposits each between {band_pct}% below "
                     "₹{reference_amount} and just under it, at {min_branches} or more branches."),
    "S5": dict(name="Crypto and P2P off-ramp", targets=["T6"], measure=m_vda,
               conditions=[("remitters", ">=", "min_distinct_remitters", "different senders", "{:.0f}"),
                           ("credit_total", ">=", "min_credit_total", "money in (₹)", "{:,.0f}"),
                           ("vda_ratio", ">=", "min_vda_ratio", "share sent to crypto or P2P", "{:.0%}")],
               logic="Within {window_hours} hours, at least {min_distinct_remitters} senders pay in at least "
                     "₹{min_credit_total}, and at least {min_vda_ratio} of it goes to crypto exchanges or P2P sellers "
                     "within a further 24 hours."),
    "S6": dict(name="New account, large credit, fast exit", targets=["T7"], measure=m_new_account_big_credit,
               conditions=[("account_age_days", "<=", "max_account_age_days", "account age (days)", "{:.0f}"),
                           ("single_credit", ">=", "min_single_credit", "single credit (₹)", "{:,.0f}"),
                           ("income_multiple", ">=", "min_income_multiple", "times monthly income", "{:.1f}"),
                           ("exit_ratio", ">=", "min_exit_ratio", "share gone", "{:.0%}")],
               logic="An account no older than {max_account_age_days} days receives one credit of at least "
                     "₹{min_single_credit} and at least {min_income_multiple} times declared monthly income, and at "
                     "least {min_exit_ratio} of it leaves within {exit_window_hours} hours (own-account transfers "
                     "excluded: {exclude_own_transfers})."),
    "S7": dict(name="Betting and gaming layering", targets=["T8"], measure=m_gaming,
               conditions=[("gaming_credits", ">=", "min_gaming_credits", "gaming credits", "{:.0f}"),
                           ("gaming_total", ">=", "min_gaming_total", "gaming money in (₹)", "{:,.0f}"),
                           ("onward_ratio", ">=", "min_onward_ratio", "share sent on to people", "{:.0%}")],
               logic="Within {window_days} days, at least {min_gaming_credits} credits from gaming or payment "
                     "collectors totalling at least ₹{min_gaming_total}, with at least {min_onward_ratio} passed on "
                     "to individuals."),
    "S8": dict(name="Shared device mule cluster", targets=["T9"], measure=m_shared_device,
               conditions=[("accounts_on_device", ">=", "min_accounts_on_device", "accounts on one device", "{:.0f}"),
                           ("third_party_credits", ">=", "min_third_party_credits", "third-party credits", "{:.0f}"),
                           ("onward_ratio", ">=", "min_onward_ratio", "share sent on", "{:.0%}")],
               logic="The account shares a device with at least {min_accounts_on_device} accounts in total, receives "
                     "at least {min_third_party_credits} credits from individuals within {window_days} days, and "
                     "sends at least {min_onward_ratio} of it on."),
}


# ===================================================================== parameters
def load_config(path: Path | str = CONFIG) -> dict:
    """scenario_id -> {name, params: {p: value}, meta: {p: row}, overrides: {p: {segment: value}}, population}"""
    out = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            sid = row["scenario_id"].strip()
            s = out.setdefault(sid, dict(name=row["scenario_name"], params={}, meta={}, overrides={}, population=list(SEGMENTS)))
            p, seg = row["parameter"].strip(), (row.get("segment") or "").strip()
            val = _num(row["value"])
            if p == "population":
                s["population"] = SEGMENTS[:] if str(val).lower() in ("all", "") else [x.strip() for x in str(val).split(";") if x.strip()]
            elif seg:
                s["overrides"].setdefault(p, {})[seg] = val
            else:
                s["params"][p] = val
                s["meta"][p] = row
    return out


def save_config(cfg: dict, path: Path | str = CONFIG) -> None:
    cols = ["scenario_id", "scenario_name", "parameter", "label", "kind", "unit", "value", "segment", "help"]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=cols)
        wr.writeheader()
        for sid, s in cfg.items():
            wr.writerow(dict(scenario_id=sid, scenario_name=s["name"], parameter="population", label="Customer segments in scope",
                             kind="population", unit="", value="all" if set(s["population"]) == set(SEGMENTS) else ";".join(s["population"]),
                             segment="", help="Segments the rule runs on. Planted mules outside scope count as missed."))
            for p, v in s["params"].items():
                m = s["meta"].get(p, {})
                wr.writerow(dict(scenario_id=sid, scenario_name=s["name"], parameter=p, label=m.get("label", p), kind=m.get("kind", "threshold"),
                                 unit=m.get("unit", ""), value=v, segment="", help=m.get("help", "")))
                for seg, sv in s["overrides"].get(p, {}).items():
                    wr.writerow(dict(scenario_id=sid, scenario_name=s["name"], parameter=p, label=m.get("label", p), kind="threshold",
                                     unit=m.get("unit", ""), value=sv, segment=seg, help="Segment-specific threshold"))


def _num(v):
    try:
        f = float(v)
        return int(f) if f.is_integer() and "." not in str(v) else f
    except (TypeError, ValueError):
        return str(v).strip()


def window_params(sid: str, setting: dict) -> dict:
    return {p: v for p, v in setting["params"].items() if setting["meta"].get(p, {}).get("kind", "threshold") != "threshold"}


def logic_text(sid: str, setting: dict) -> str:
    vals = {}
    for p, v in setting["params"].items():
        if isinstance(v, float) and 0 < v < 1 and "ratio" in p:
            vals[p] = f"{v:.0%}"
        elif isinstance(v, (int, float)) and v >= 1000:
            vals[p] = f"{v:,.0f}"
        elif p in ("new_payees_only", "exclude_own_transfers"):
            vals[p] = "yes" if str(v) in ("1", "1.0") else "no"
        elif p == "cashout_channels":
            vals[p] = " or ".join({"ATM": "card ATM withdrawals", "UPI_ATM": "cardless UPI-ATM withdrawals"}.get(c, c)
                                  for c in str(v).split(";") if c)
        else:
            vals[p] = v
    try:
        return RULES[sid]["logic"].format(**vals)
    except KeyError:
        return RULES[sid]["logic"]


# ===================================================================== evaluation
def window_hours(sid: str, setting: dict) -> float:
    """Hours after the anchor by which a daily batch run would hold all the data the rule needs.
    The lab dates an alert at anchor + this, so 'time to detect' is never flattering."""
    p = {k: float(v) for k, v in setting["params"].items() if isinstance(v, (int, float))}
    f = {"S1": lambda: p["credit_window_hours"] + p["cashout_window_hours"],
         "S2": lambda: p["window_hours"],
         "S3": lambda: p["reactivation_window_days"] * 24,
         "S4": lambda: p["window_days"] * 24,
         "S5": lambda: p["window_hours"] + 24,
         "S6": lambda: p["exit_window_hours"],
         "S7": lambda: p["window_days"] * 24 + 24,
         "S8": lambda: p["window_days"] * 24 + 24}
    return float(f[sid]())


def thresholds(setting: dict, segs: pd.Series, param: str, scale: float = 1.0, op: str = ">=") -> np.ndarray:
    base = float(setting["params"][param])
    ov = setting["overrides"].get(param, {})
    thr = segs.map(lambda s: float(ov.get(s, base))).to_numpy(float)
    if scale != 1.0:
        thr = thr * scale if op == ">=" else thr / scale
    return thr


def evaluate(sid: str, measures: pd.DataFrame, setting: dict, P: Prepared, scale: float = 1.0) -> dict:
    """Apply the rule's conditions. Returns alerts (one row per alerting account) and per-account closest miss.

    scale < 1 loosens every threshold (used for the below-the-line band: 0.7 = 70% of each threshold)."""
    rule = RULES[sid]
    if measures.empty:
        return dict(alerts=pd.DataFrame(columns=["account_id", "alert_t", "reason"]), closest=pd.DataFrame(), measures=measures)
    m = measures
    segs = m["account_id"].map(P.segment)
    passes = []
    for meas, op, par, _, _ in rule["conditions"]:
        thr = thresholds(setting, segs, par, scale, op)
        v = m[meas].to_numpy(float)
        passes.append(v >= thr - 1e-9 if op == ">=" else v <= thr + 1e-9)
    ok = np.vstack(passes)
    in_scope = segs.isin(setting["population"]).to_numpy()
    fire = ok.all(0) & in_scope
    m = m.assign(_fire=fire, _n=ok.sum(0), _scope=in_scope)
    fired = m[m["_fire"]].sort_values("anchor_t").groupby("account_id", sort=False).head(1)
    alerts = fired[["account_id", "anchor_t"]].rename(columns={"anchor_t": "alert_t"}).copy()
    alerts["reason"] = [explain(sid, r, setting, P) for _, r in fired.iterrows()]
    # closest anchor per account (most conditions passed, then the strongest first measure)
    first = rule["conditions"][0][0]
    closest = (m.sort_values(["_n", first], ascending=[False, False]).groupby("account_id", sort=False).head(1))
    return dict(alerts=alerts.reset_index(drop=True), closest=closest.set_index("account_id"), measures=m)


def explain(sid, row, setting, P, failed_only=False) -> str:
    """Plain words for one anchor: each condition with its value and what the rule needs."""
    parts = []
    seg = P.segment.get(row["account_id"]) if "account_id" in row else None
    if seg is None:
        seg = P.segment.get(row.name)
    for meas, op, par, words, fmt in RULES[sid]["conditions"]:
        thr = float(setting["overrides"].get(par, {}).get(seg, setting["params"][par]))
        v = float(row[meas])
        ok = v >= thr - 1e-9 if op == ">=" else v <= thr + 1e-9
        if failed_only and ok:
            continue
        need = ("at least " if op == ">=" else "at most ") + fmt.format(thr)
        parts.append(f"{words} {fmt.format(v)} ({'ok' if ok else 'needs ' + need})" if failed_only or not ok
                     else f"{words} {fmt.format(v)}")
    return "; ".join(parts)
