"""Synthetic data for the ARGUS Command Center (front page).

Everything here is made up by a seeded random generator, so the same day always shows the same picture.
No file is read. No bank, customer, NCRP or vendor data is used. Customer IDs are SYN-C..., alert IDs
ALT-..., transaction IDs TRX-... . The page shows leads, never verdicts.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

SEED = 26
HISTORY_DAYS = 60          # enough for a 30-day view plus the 30 days before it
N_CUSTOMERS = 2431

# (name as in the map file, name to show, weight). Weights are invented for the demo, not real statistics.
STATES = [
    ("Rajasthan", "Rajasthan", 9.0), ("Uttar Pradesh", "Uttar Pradesh", 8.5), ("Jharkhand", "Jharkhand", 7.5),
    ("Haryana", "Haryana", 7.0), ("Bihar", "Bihar", 6.5), ("West Bengal", "West Bengal", 6.0),
    ("Maharashtra", "Maharashtra", 5.5), ("NCT of Delhi", "Delhi", 5.0), ("Gujarat", "Gujarat", 4.5),
    ("Andhra Pradesh", "Andhra Pradesh / Telangana", 4.5), ("Karnataka", "Karnataka", 4.0),
    ("Tamil Nadu", "Tamil Nadu", 3.5), ("Madhya Pradesh", "Madhya Pradesh", 3.5), ("Odisha", "Odisha", 3.0),
    ("Punjab", "Punjab", 2.5), ("Assam", "Assam", 2.5), ("Kerala", "Kerala", 2.0), ("Chhattisgarh", "Chhattisgarh", 2.0),
    ("Uttarakhand", "Uttarakhand", 1.5), ("Himachal Pradesh", "Himachal Pradesh", 1.0), ("Goa", "Goa", 1.0),
    ("Jammu & Kashmir", "Jammu & Kashmir", 1.0), ("Tripura", "Tripura", 0.6), ("Meghalaya", "Meghalaya", 0.5),
    ("Manipur", "Manipur", 0.4), ("Nagaland", "Nagaland", 0.3), ("Mizoram", "Mizoram", 0.3), ("Sikkim", "Sikkim", 0.2),
    ("Arunanchal Pradesh", "Arunachal Pradesh", 0.3), ("Chandigarh", "Chandigarh", 0.6), ("Puducherry", "Puducherry", 0.4),
]
MAP_TO_SHOW = {m: s for m, s, _ in STATES}

# TM typologies: (name, weight, mean score). The scenario names are generic AML/TM wording.
TYPOLOGIES = [
    ("Rapid pass-through (mule layering)", 9, 72),
    ("Many-to-one inflow (mule hub)", 8, 74),
    ("Structuring below reporting threshold", 6, 60),
    ("AePS / ATM cash-out", 5, 64),
    ("Dormant account reactivation", 4, 52),
    ("Round-tripping between linked accounts", 3, 56),
    ("Sanctions name match", 2, 68),
    ("PEP match", 1.5, 50),
]
SHORT = {
    "Rapid pass-through (mule layering)": "Rapid pass-through",
    "Many-to-one inflow (mule hub)": "Mule hub inflow",
    "Structuring below reporting threshold": "Structuring",
    "AePS / ATM cash-out": "Cash-out",
    "Dormant account reactivation": "Dormant reactivation",
    "Round-tripping between linked accounts": "Round-tripping",
    "Sanctions name match": "Sanctions match",
    "PEP match": "PEP match",
}
CHANNELS = [("UPI", 0.55), ("IMPS", 0.18), ("NEFT", 0.12), ("AePS", 0.06), ("ATM", 0.05), ("RTGS", 0.04)]
SEGMENTS = ["Individual", "Individual", "Individual", "Proprietorship", "Pvt Ltd", "Trust"]

HIGH, MEDIUM = 80, 55          # score bands: 80+ High, 55-79 Medium, below 55 Low


def band(score: float) -> str:
    return "High" if score >= HIGH else ("Medium" if score >= MEDIUM else "Low")


def fmt_inr(x: float) -> str:
    """Indian style: crore and lakh for big amounts, 12,34,567 grouping below that."""
    x = float(x)
    if x >= 1e7:
        return f"₹{x / 1e7:.2f} Cr"
    if x >= 1e5:
        return f"₹{x / 1e5:.2f} L"
    s = f"{int(round(x)):d}"
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return "₹" + s


def fmt_count(n: float) -> str:
    n = float(n)
    if n >= 1e7:
        return f"{n / 1e7:.2f} Cr"
    if n >= 1e5:
        return f"{n / 1e5:.2f} L"
    return f"{int(round(n)):,}"


@dataclass
class World:
    now: datetime
    alerts: pd.DataFrame
    daily: pd.DataFrame            # per day: monitored transactions, STR drafts, watchlist hits, average score
    customers: pd.DataFrame
    compliance: list = field(default_factory=list)


def _rng(seed: int, day: datetime) -> np.random.Generator:
    return np.random.default_rng(seed * 100003 + int(day.strftime("%Y%m%d")))


def build(now: datetime | None = None, seed: int = SEED) -> World:
    """Make 60 days of synthetic monitoring history ending now. Same day + same seed = same numbers."""
    now = (now or datetime.now()).replace(second=0, microsecond=0)
    rng = _rng(seed, now)
    start = (now - timedelta(days=HISTORY_DAYS - 1)).replace(hour=0, minute=0)

    st_names = [s[0] for s in STATES]
    st_w = np.array([s[2] for s in STATES]); st_w = st_w / st_w.sum()
    ty_names = [t[0] for t in TYPOLOGIES]
    ty_w = np.array([t[1] for t in TYPOLOGIES], dtype=float); ty_w = ty_w / ty_w.sum()
    ty_mean = {t[0]: t[2] for t in TYPOLOGIES}

    cust_ids = [f"SYN-C{n:05d}" for n in range(1, N_CUSTOMERS + 1)]
    cust_score = np.clip(rng.normal(52, 20, N_CUSTOMERS), 3, 99).round()
    customers = pd.DataFrame({"customer": cust_ids, "score": cust_score,
                              "segment": rng.choice(SEGMENTS, N_CUSTOMERS)})
    customers["band"] = customers["score"].map(band)
    risky = customers.sort_values("score", ascending=False)["customer"].tolist()[:600]   # alerts lean on riskier customers

    rows, daily = [], []
    seq = 78000
    for d in range(HISTORY_DAYS):
        day = start + timedelta(days=d)
        trend = 1 + 0.45 * d / HISTORY_DAYS                        # alerts climb slowly over the period
        weekday = [1.0, 1.05, 1.1, 1.08, 1.15, 0.8, 0.7][day.weekday()]
        lam = 150 * trend * weekday
        n = int(rng.poisson(lam))
        last = day.date() == now.date()
        if last:                                                    # today only up to the current minute
            n = int(n * (now.hour * 60 + now.minute) / 1440)
        mins = np.sort(rng.integers(0, (now.hour * 60 + now.minute + 1) if last else 1440, max(n, 0)))
        typ = rng.choice(ty_names, n, p=ty_w)
        for i in range(n):
            seq += 1
            t = typ[i]
            score = float(np.clip(rng.normal(ty_mean[t], 15), 12, 99).round())
            ts = day + timedelta(minutes=int(mins[i]))
            age_h = (now - ts).total_seconds() / 3600
            status = "Open" if ((age_h < 30 and rng.random() < 0.7) or (age_h < 96 and rng.random() < 0.15)
                                or (age_h < 480 and rng.random() < 0.025)) else "Decided"
            tat_h = float(np.clip(rng.lognormal(2.7, 0.7), 0.5, min(age_h, 240))) if status == "Decided" else np.nan
            p_esc = 0.55 / (1 + np.exp(-(score - 74) / 7))
            outcome = ("Escalated" if rng.random() < p_esc else "Closed - false positive") if status == "Decided" else "Open"
            rows.append((f"ALT-{seq}", ts, t, rng.choice(risky) if rng.random() < 0.8 else rng.choice(cust_ids),
                         score, rng.choice(st_names, p=st_w), float(np.exp(rng.normal(11.6, 1.1))), status, tat_h, outcome))
        txns = int(rng.normal(338000, 26000) * weekday * (1 + 0.12 * d / HISTORY_DAYS))
        if last:
            txns = int(txns * (now.hour * 60 + now.minute) / 1440)
        daily.append({"day": day.date(), "monitored": txns, "str_drafts": int(rng.poisson(3.2 * trend)),
                      "watch_hits": int(rng.poisson(3.0 * trend * weekday))})

    alerts = pd.DataFrame(rows, columns=["alert_id", "ts", "typology", "customer", "score", "state", "amount", "status",
                                         "tat_h", "outcome"])
    alerts["band"] = alerts["score"].map(band)
    alerts["type"] = alerts["typology"].map(SHORT)
    alerts["state_show"] = alerts["state"].map(MAP_TO_SHOW)
    daily = pd.DataFrame(daily)
    avg = alerts.groupby(alerts["ts"].dt.date)["score"].mean()
    daily["avg_score"] = daily["day"].map(avg)
    daily["avg_score"] = daily["avg_score"].interpolate().bfill().ffill()

    compliance = [   # (name, value %, change in points vs previous period, add-on that owns it)
        ("KYC refresh done on time", 97.6, 1.8, "Review desk"),
        ("Sanctions screening coverage", 99.1, 0.4, "Sanctions screening"),
        ("Alerts closed within TAT", 91.4, 2.9, "TM alerts"),
        ("STR drafts with second-person check", 95.8, 3.1, "Review desk"),
    ]
    return World(now=now, alerts=alerts, daily=daily, customers=customers, compliance=compliance)


# ------------------------------------------------------------------ views for the page
def window(w: World, days: int, bands: list[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Alerts in the last `days` days (current) and the `days` before (previous), filtered by risk band."""
    a = w.alerts if not bands else w.alerts[w.alerts["band"].isin(bands)]
    cut = w.now - timedelta(days=days)
    cut2 = w.now - timedelta(days=2 * days)
    return a[a["ts"] > cut], a[(a["ts"] <= cut) & (a["ts"] > cut2)]


def pct_change(cur: float, prev: float) -> float | None:
    if not prev:
        return None
    return (cur - prev) / prev * 100


def kpis(w: World, days: int, bands: list[str] | None = None) -> list[dict]:
    cur, prev = window(w, days, bands)
    dd = w.daily.copy()
    dd["day"] = pd.to_datetime(dd["day"])
    # daily counters use whole days (today is still running), ending yesterday
    today = pd.Timestamp(w.now.date())
    dcut, dcut2 = today - pd.Timedelta(days=days), today - pd.Timedelta(days=2 * days)
    dcur, dprev = dd[(dd["day"] >= dcut) & (dd["day"] < today)], dd[(dd["day"] < dcut) & (dd["day"] >= dcut2)]
    cut = today - pd.Timedelta(days=days - 1)
    by_day = cur.groupby(cur["ts"].dt.date)
    spark_days = pd.date_range(cut, periods=days, freq="D").date

    def series(s):
        return [float(s.get(d, 0)) for d in spark_days]

    high_c, high_p = (cur["band"] == "High").sum(), (prev["band"] == "High").sum()
    out = [
        dict(key="alerts", label="Total alerts", value=f"{len(cur):,}", delta=pct_change(len(cur), len(prev)),
             spark=series(by_day.size())),
        dict(key="high", label="High-risk alerts", value=f"{high_c:,}", delta=pct_change(high_c, high_p),
             spark=series(cur[cur["band"] == "High"].groupby(cur["ts"].dt.date).size())),
        dict(key="str", label="STR drafts", value=f"{int(dcur['str_drafts'].sum()):,}",
             delta=pct_change(dcur["str_drafts"].sum(), dprev["str_drafts"].sum()), spark=dcur["str_drafts"].tolist()),
        dict(key="txns", label="Monitored transactions", value=fmt_count(dcur["monitored"].sum()),
             delta=pct_change(dcur["monitored"].sum(), dprev["monitored"].sum()), spark=dcur["monitored"].tolist()),
        dict(key="score", label="Avg. risk score", value=f"{cur['score'].mean():.0f}" if len(cur) else "0",
             delta=pct_change(cur["score"].mean(), prev["score"].mean()) if len(prev) else None,
             spark=series(by_day["score"].mean())),
    ]
    return out


def band_counts(df: pd.DataFrame) -> dict:
    return {b: int((df["band"] == b).sum()) for b in ("High", "Medium", "Low")}


def by_state(df: pd.DataFrame, metric: str = "alerts") -> pd.DataFrame:
    g = df.groupby("state")
    t = pd.DataFrame({"alerts": g.size(), "high": g["band"].apply(lambda s: int((s == "High").sum())),
                      "amount": g["amount"].sum(), "score": g["score"].mean()}).reset_index()
    full = pd.DataFrame({"state": [s[0] for s in STATES]})
    t = full.merge(t, on="state", how="left").fillna(0)
    t["show"] = t["state"].map(MAP_TO_SHOW)
    return t.sort_values(metric, ascending=False).reset_index(drop=True)


def top_typologies(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    g = df.groupby("typology")
    t = pd.DataFrame({"alerts": g.size(), "score": g["score"].mean(),
                      "high_share": g["band"].apply(lambda s: (s == "High").mean() * 100)}).reset_index()
    t["level"] = t["high_share"].map(lambda x: "High" if x >= 30 else ("Medium" if x >= 12 else "Low"))
    return t.sort_values("score", ascending=False).head(n).reset_index(drop=True)


def alerts_over_time(df: pd.DataFrame, days: int) -> pd.Series:
    freq = "4h" if days <= 7 else "D"
    s = df.set_index("ts").resample(freq).size()
    return s


SEARCH_FIELDS = ("alert_id", "customer", "type", "typology", "state", "state_show")


def search(df: pd.DataFrame, query: str) -> pd.DataFrame:
    """Rows whose alert ID, customer, typology or state contains every word typed (any case), newest first."""
    d = df.sort_values("ts", ascending=False)
    words = [w for w in str(query or "").lower().split() if w]
    if not words:
        return d
    hay = d[[c for c in SEARCH_FIELDS if c in d.columns]].astype(str).apply(lambda r: " | ".join(r).lower(), axis=1)
    ok = pd.Series(True, index=d.index)
    for w in words:
        ok &= hay.str.contains(w, regex=False)
    return d[ok]


def recent(df: pd.DataFrame, query: str = "", n: int = 6) -> pd.DataFrame:
    return search(df, query).head(n)


def ago(ts: datetime, now: datetime) -> str:
    s = (now - ts).total_seconds()
    if s < 60:
        return "just now"
    if s < 3600:
        return f"{int(s // 60)}m ago"
    if s < 86400:
        return f"{int(s // 3600)}h ago"
    return f"{int(s // 86400)}d ago"


# ------------------------------------------------------------------ explainable score for the AI card
REASONS = {
    "Rapid pass-through (mule layering)": [
        ("Pass-through", "{p}% of money in left within {h} hours", 22),
        ("Fan-in", "credits from {k} unrelated senders in {d} days", 16),
        ("New account", "account opened {m} days before first inflow", 10),
    ],
    "Many-to-one inflow (mule hub)": [
        ("Mule hub", "linked to {k} complaint-tagged senders", 24),
        ("Shared device", "same device seen on {s} other flagged accounts", 14),
        ("Profile gap", "inflow is {x}x the declared monthly income", 12),
    ],
    "Structuring below reporting threshold": [
        ("Structuring", "{k} deposits just under the reporting threshold in {d} days", 22),
        ("Spread", "deposits made at {s} different branches or ATMs", 12),
        ("Round sums", "{p}% of deposits are round amounts", 8),
    ],
    "AePS / ATM cash-out": [
        ("Cash-out", "{p}% of inflow withdrawn as cash within {h} hours", 22),
        ("Location", "withdrawals in {s} districts far from home branch", 12),
        ("Velocity", "{k} withdrawals in a single day", 10),
    ],
    "Dormant account reactivation": [
        ("Dormant", "no activity for {m} days, then sudden high value", 20),
        ("KYC age", "KYC last refreshed {x} years ago", 10),
        ("Pass-through", "{p}% of new money moved on the same day", 12),
    ],
    "Round-tripping between linked accounts": [
        ("Circular flow", "money came back to the start after {s} hops", 22),
        ("Linked parties", "{k} accounts share mobile or address", 12),
        ("No purpose", "no business reason in the remarks", 8),
    ],
    "Sanctions name match": [
        ("Name match", "name scored {p} against a public list entry", 26),
        ("Birth year", "birth year within one year of the list entry", 12),
        ("Country", "country of residence matches the list entry", 6),
    ],
    "PEP match": [
        ("PEP", "name matches a domestic PEP record", 20),
        ("Source of funds", "large credits with no source-of-funds note", 12),
        ("Relationship", "linked to {k} accounts of family members", 6),
    ],
}


def explain_cases(w: World, df: pd.DataFrame, n: int = 5) -> list[dict]:
    """Top flagged customers with the parts of their score. Base + reasons = score; every part is shown."""
    top = (df[df["band"] == "High"].sort_values("score", ascending=False).drop_duplicates("customer").head(n))
    out = []
    for _, r in top.iterrows():
        rng = np.random.default_rng(int(r["alert_id"][4:]))
        vals = dict(p=int(rng.integers(82, 98)), h=int(rng.integers(2, 7)), k=int(rng.integers(6, 31)),
                    d=int(rng.integers(3, 15)), m=int(rng.integers(20, 400)), s=int(rng.integers(2, 6)),
                    x=int(rng.integers(3, 12)))
        reasons, total = [], 0
        for name, text, pts in REASONS[r["typology"]]:
            reasons.append((name, text.format(**vals), pts))
            total += pts
        base = max(int(r["score"]) - total, 0)
        linked = int(rng.integers(2, 6))
        out.append(dict(alert_id=r["alert_id"], customer=r["customer"], typology=r["typology"], score=int(r["score"]),
                        state=MAP_TO_SHOW.get(r["state"], r["state"]), amount=float(r["amount"]) * rng.integers(8, 40),
                        reasons=reasons, base=base, linked=linked, n_txn=int(rng.integers(18, 70))))
    return out


# ------------------------------------------------------------------ live transaction feed
def feed_row(i: int, now: datetime, seed: int = SEED) -> dict:
    """The i-th synthetic transaction of the feed. Deterministic in i, so a restart shows the same rows."""
    rng = np.random.default_rng(seed * 7919 + i)
    ch = rng.choice([c for c, _ in CHANNELS], p=[p for _, p in CHANNELS])
    amt = float(np.exp(rng.normal(10.4 if ch in ("UPI", "AePS", "ATM") else 12.2, 1.0)))
    score = float(np.clip(rng.normal(46, 22), 2, 99).round())
    return dict(txn=f"TRX-{892700 + i}", customer=f"SYN-C{int(rng.integers(1, N_CUSTOMERS + 1)):05d}",
                channel=ch, amount=amt, score=score, band=band(score), at=now)
