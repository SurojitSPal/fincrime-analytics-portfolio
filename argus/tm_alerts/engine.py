"""The alert engine: checks every transaction against the 200 scenarios, the moment it posts.

Like a real-time monitoring engine, it keeps a short memory for each account (the last 7 days),
and when a transaction arrives it works out the counts, totals and number of different
counterparties in each time window, then asks each scenario that applies: is your limit crossed?
Every scenario whose limit is crossed raises one alert for that transaction. There is no
suppression on purpose: a busy mule account fires the same scenario again and again, which is
exactly what the burst panel in the analytics dashboard is built to catch.

Fictional data only. Run:  python engine.py   (writes data/alerts.csv)
"""
from __future__ import annotations

import math
import os
from collections import defaultdict, deque
from pathlib import Path

import pandas as pd

import scenarios as S
import world as W

HERE = Path(__file__).resolve().parent
DATA = W.DATA
WSEC = {k: int(v * 3600) for k, v in S.WINDOW_HOURS.items()}
WEEK = WSEC["7 days"]
NEAR_LO, NEAR_HI = 45_000, 49_999
IN_CHANNELS = ("UPI", "IMPS", "NEFT", "CASH")


def _index(cat):
    idx = defaultdict(list)
    for d in ("CR", "DR"):
        for ch in W.CHANNELS:
            for et in ("Individual", "Non-individual"):
                for sc in cat:
                    if sc["trigger_dir"] not in (None, d) or sc["trigger_ch"] not in (None, "ANY", ch):
                        continue
                    if sc["scope"] not in (None, et):
                        continue
                    idx[(d, ch, et)].append(sc)
    return idx


class _Agg:
    """Counts, totals and distinct counterparties for one incoming transaction."""
    __slots__ = ("cnt_same", "cnt_any", "set_same", "set_any", "sum_same", "sum_any", "near", "rnd", "cr_in")

    def __init__(self):
        self.cnt_same, self.cnt_any = defaultdict(int), defaultdict(int)
        self.set_same, self.set_any = defaultdict(set), defaultdict(set)
        self.sum_same, self.sum_any = defaultdict(float), defaultdict(float)
        self.near, self.rnd, self.cr_in = defaultdict(int), defaultdict(int), defaultdict(float)


def _aggregate(hist, x):
    t, d, ch = x[0], x[1], x[2]
    a = _Agg()
    for e in reversed(hist):
        age = t - e[0]
        if age > WEEK:
            break
        if e[1] == d:
            same = e[2] == ch
            for w in ("1 hour", "6 hours", "24 hours"):
                if age <= WSEC[w]:
                    a.cnt_any[w] += 1
                    a.set_any[w].add(e[4])
                    if same:
                        a.cnt_same[w] += 1
                        a.set_same[w].add(e[4])
            for w in ("24 hours", "7 days"):
                if age <= WSEC[w]:
                    a.sum_any[w] += e[3]
                    if same:
                        a.sum_same[w] += e[3]
                        if e[5]:
                            a.near[w] += 1
        if e[6]:
            for w in ("24 hours", "7 days"):
                if age <= WSEC[w]:
                    for m in (50_000, 100_000):
                        if e[3] >= m:
                            a.rnd[(m, w)] += 1
        if d == "DR" and e[1] == "CR" and e[2] in IN_CHANNELS:
            for w in ("30 min", "1 hour", "3 hours"):
                if age <= WSEC[w]:
                    a.cr_in[(e[2], w)] += e[3]
    return a


def _pick(sc, a, kind, w):
    anych = sc["trigger_ch"] in ("ANY", None)
    if kind == "cnt":
        return a.cnt_any[w] if anych else a.cnt_same[w]
    if kind == "set":
        return len(a.set_any[w] if anych else a.set_same[w])
    return a.sum_any[w] if anych else a.sum_same[w]


def evaluate(sc, x, a, ctx):
    """Return (fired, value, limit, summary) for one scenario on one transaction."""
    t, d, ch, amt, cp = x[0], x[1], x[2], x[3], x[4]
    p, f = sc["params"], sc["family"]
    rs = S._rs
    if f == "F01":
        return amt >= p["min"], amt, p["min"], f"Single {ch} {S.DIR_WORD[d]} of {rs(amt)}"
    if f == "F02":
        if ch != "CASH" or not (p["lo"] <= amt <= p["hi"]):
            return False, a.near[p["window"]], p["count"], ""
        n = a.near[p["window"]]
        return n >= p["count"], n, p["count"], f"{n} cash {S.DIR_WORD[d]}s between Rs 45,000 and Rs 49,999 in {p['window']}"
    if f == "F03":
        got = a.cr_in[(p["in_ch"], p["window"])]
        ok = got >= p["min_in"] and amt >= p["share"] * got
        return ok, got, p["min_in"], f"{rs(amt)} debited after {rs(got)} {p['in_ch']} credits in the last {p['window']}"
    if f in ("F04", "F05"):
        n = _pick(sc, a, "set", p["window"])
        who = "senders" if f == "F04" else "beneficiaries"
        return n >= p["count"], n, p["count"], f"{n} different {who} in {p['window']}, latest {rs(amt)} by {ch}"
    if f == "F06":
        n = _pick(sc, a, "cnt", p["window"])
        return n >= p["count"], n, p["count"], f"{n} {S.DIR_WORD[d]}s in {p['window']}, latest {rs(amt)} by {ch}"
    if f == "F07":
        v = _pick(sc, a, "sum", p["window"])
        return v >= p["min"], v, p["min"], f"Total {S.DIR_WORD[d]}s of {rs(v)} in {p['window']}"
    if f == "F08":
        gap, woke = ctx["woke_gap"], ctx["woke_at"]
        if sc["trigger_ch"] == "CASH" and ch != "CASH":
            return False, amt, p["min"], ""
        ok = woke is not None and gap >= p["dormant_days"] and (t - woke) <= p["active_days"] * 86400 and amt >= p["min"]
        return ok, amt, p["min"], f"{rs(amt)} credit after {int(gap)} days with no activity"
    if f == "F09":
        v = a.sum_any["24 hours"]
        ok = ctx["age_days"] < p["max_age"] and v >= p["min"]
        return ok, v, p["min"], f"Account {int(ctx['age_days'])} days old, {rs(v)} credited in 24 hours"
    if f == "F10":
        ok = ch == "SWIFT" and ctx["country"] in W.HIGH_RISK and amt >= p["min"]
        return ok, amt, p["min"], f"Cross-border {S.DIR_WORD[d]} of {rs(amt)} with {ctx['country']}"
    if f == "F11":
        if not x[6] or amt < p["min"]:
            return False, 0, p["count"], ""
        n = a.rnd[(int(p["min"]), p["window"])]
        return n >= p["count"], n, p["count"], f"{n} round-figure transactions of {S.lakh(p['min'])}+ in {p['window']}"
    if f == "F12":
        ok = ctx["new_payee"] and amt >= p["min"] and ctx["entity_type"] == p["entity"]
        return ok, amt, p["min"], f"{rs(amt)} to a beneficiary never paid before"
    if f == "F13":
        v = a.sum_same["7 days"] if ch == "CASH" else 0
        ok = ctx["segment"] == p["segment"] and v >= p["min"]
        return ok, v, p["min"], f"{ctx['segment']} customer, {rs(v)} cash deposited in 7 days"
    raise ValueError(f)


def _score(sc, value, limit, risk):
    ratio = (value / limit) if limit else (value / S.LAKH if value else 1)
    s = sc["weight"] + 5 + min(30.0, 12 * math.log2(max(ratio, 1.0))) + {"Low": 0, "Medium": 5, "High": 10}.get(risk, 0)
    return int(max(5, min(99, round(s))))


def run(acc: pd.DataFrame, tx: pd.DataFrame, data_dir: Path | None = None, trace_txn: str | None = None):
    """Run every transaction through the scenarios. Returns the alerts table (or, with trace_txn, the trace rows)."""
    data_dir = Path(data_dir or DATA)
    cat = S.catalogue()
    idx = _index(cat)
    info = {r.account_id: r for r in acc.itertuples(index=False)}
    opened_s = {r.account_id: int(pd.Timestamp(r.opened_on).timestamp()) for r in acc.itertuples(index=False)}
    start_s = int(W.START.timestamp())
    seen = defaultdict(set)
    ph = data_dir / "payee_history.csv"
    if ph.exists():
        for a_, c_ in pd.read_csv(ph).itertuples(index=False):
            seen[a_].add(c_)
    hist: dict[str, deque] = defaultdict(deque)
    last_t, woke = {}, {}
    alerts, trace = [], []
    ts = W.epoch_seconds(tx.ts).tolist()
    cols = zip(tx.txn_id, tx.account_id, ts, tx.direction, tx.channel, tx.amount, tx.counterparty, tx.cp_country)
    for tid, acct, t, d, ch, amt, cp, country in cols:
        meta = info[acct]
        if acct not in last_t:
            last_t[acct] = start_s - int(meta.days_since_last_txn_at_start) * 86400
        gap_days = (t - last_t[acct]) / 86400
        if gap_days >= 180:
            woke[acct] = (t, gap_days)
        last_t[acct] = t
        near = ch == "CASH" and NEAR_LO <= amt <= NEAR_HI
        rnd = amt >= 10_000 and amt % 10_000 == 0
        x = (t, d, ch, amt, cp, near, rnd)
        h = hist[acct]
        h.append(x)
        while h and t - h[0][0] > WEEK:
            h.popleft()
        a = _aggregate(h, x)
        w = woke.get(acct)
        ctx = {"woke_at": w[0] if w else None, "woke_gap": w[1] if w else 0, "country": country,
               "age_days": (t - opened_s[acct]) / 86400, "new_payee": d == "DR" and cp not in seen[acct],
               "entity_type": meta.entity_type, "segment": meta.segment}
        if d == "DR":
            seen[acct].add(cp)
        for sc in idx[(d, ch, meta.entity_type)]:
            fired, value, limit, summ = evaluate(sc, x, a, ctx)
            if trace_txn is not None:
                if tid == trace_txn:
                    trace.append({"Scenario Name": sc["name"], "What it checks": sc["description"],
                                  "Value found": value, "Limit": limit, "Result": "FIRED" if fired else "not crossed"})
                continue
            if fired:
                alerts.append((acct, meta.entity_type, sc["no"], sc["name"], sc["family_name"], sc["typology"],
                               sc["description"], f"{sc['code']}: {summ}", _score(sc, value, limit, meta.risk_rating), t, tid, amt, ch, d,
                               meta.branch, meta.segment))
        if trace_txn is not None and tid == trace_txn:
            return pd.DataFrame(trace)
    if trace_txn is not None:
        return pd.DataFrame(trace)
    al = pd.DataFrame(alerts, columns=["entity_id", "entity_type", "scenario_no", "scenario_name", "rule_family", "typology",
                                       "scenario_description", "summary", "alert_score", "t", "txn_id", "txn_amount",
                                       "channel", "direction", "branch", "segment"])
    al = al.sort_values(["t", "scenario_no"], kind="mergesort").reset_index(drop=True)
    i = al.index.values
    al["alert_id"] = [f"RDE-{k + 1:06d}-{(k * 37 + 11) % 90 + 10:02d}" for k in i]
    al["txn_time"] = pd.to_datetime(al.t, unit="s")
    al["created_on"] = al.txn_time + pd.to_timedelta((i * 137) % 1000, unit="ms")
    al["received_at"] = al.created_on + pd.to_timedelta(5000 + (i * 37_013) % 115_000, unit="ms")
    return al.drop(columns="t")


def explain(txn_id: str, data_dir: Path | None = None) -> tuple[pd.Series, pd.DataFrame]:
    """For one transaction: the transaction itself and every scenario that looked at it, fired or not."""
    acc, tx = W.load(data_dir)
    row = tx[tx.txn_id == txn_id]
    if row.empty:
        raise KeyError(txn_id)
    acct = row.iloc[0].account_id
    sub = tx[tx.account_id == acct]
    return row.iloc[0], run(acc[acc.account_id == acct], sub, data_dir, trace_txn=txn_id)


def build(data_dir: Path | None = None) -> pd.DataFrame:
    data_dir = Path(data_dir or DATA)
    acc, tx = W.load(data_dir)
    al = run(acc, tx, data_dir)
    al.to_csv(data_dir / "alerts.csv", index=False)
    return al


def load(data_dir: Path | None = None) -> pd.DataFrame:
    data_dir = Path(data_dir or DATA)
    if not (data_dir / "alerts.csv").exists():
        return build(data_dir)
    al = pd.read_csv(data_dir / "alerts.csv", parse_dates=["created_on", "received_at"])
    if "txn_time" in al:
        al["txn_time"] = pd.to_datetime(al.txn_time)
    else:                                       # alerts built before Txn Time was added
        al["txn_time"] = al.created_on.dt.floor("s")
    return al


if __name__ == "__main__":
    import time
    t0 = time.time()
    al = build()
    print(f"{len(al)} alerts from {al.scenario_name.nunique()} scenarios, {al.entity_id.nunique()} accounts in {time.time() - t0:.1f}s")
