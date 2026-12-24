"""The TM alerts analytics: all the sums behind the dashboard, in plain functions (no screen code).

Input is the alert export (one row per alert, the fixed columns of the case manager). The analyst's
settings are only numbers passed in, all typed by the analyst (there are no defaults): how many alerts
count as a burst, how many different accounts one scenario must hit, what cumulative amount counts as
high value, and the window for each. Change a number, call again.

Two rules that matter when you defend it:
  * "Any rolling window": the burst and value checks slide a window across time and keep the worst
    one, so a burst from 11:30 to 16:30 is caught; fixed clock-hour buckets would split it in two.
  * Amounts count each transaction once: one transaction can fire several scenarios, so the
    high-value panel adds up distinct transaction ids, never the alert rows.
"""
from __future__ import annotations

import io
import re
from pathlib import Path

import numpy as np
import pandas as pd

from casemgr import COLUMNS, OPEN

REQUIRED = ["entity_id", "alert_id", "scenario_name", "created_on"]
_ALIASES = {re.sub(r"[^a-z]", "", v.lower()): k for k, v in COLUMNS.items()}
_ALIASES.update({"accountno": "entity_id", "accountnumber": "entity_id", "account": "entity_id", "alertentity": "entity_id",
                 "scenario": "scenario_name", "amount": "txn_amount", "txnamount": "txn_amount", "createdat": "created_on",
                 "score": "alert_score", "status": "alert_status", "entitytype": "entity_type", "transactionid": "txn_id",
                 "channel": "channel", "transactiontime": "txn_time", "txndate": "txn_time"})


# ----------------------------------------------------------------------------- loading
def read_file(src) -> pd.DataFrame:
    """Read an export: a path, or an uploaded file object, CSV or Excel."""
    name = str(getattr(src, "name", src)).lower()
    data = src.getvalue() if hasattr(src, "getvalue") else Path(src).read_bytes()
    if name.endswith((".xlsx", ".xlsm", ".xls")):
        return pd.read_excel(io.BytesIO(data), dtype=object)
    return pd.read_csv(io.BytesIO(data), dtype=object)


def normalise(raw: pd.DataFrame) -> tuple[pd.DataFrame, list[str], list[str]]:
    """Map the file's headings to the fixed columns. Returns (data, missing required, missing optional)."""
    ren = {}
    for c in raw.columns:
        k = _ALIASES.get(re.sub(r"[^a-z]", "", str(c).lower()))
        if k and k not in ren.values():
            ren[c] = k
    df = raw.rename(columns=ren)
    missing = [COLUMNS[c] for c in REQUIRED if c not in df.columns]
    optional = [COLUMNS[c] for c in COLUMNS if c not in df.columns and c not in REQUIRED]
    if missing:
        return df, missing, optional
    df["created_on"] = parse_dates(df["created_on"])
    df["received_at"] = parse_dates(df["received_at"]) if "received_at" in df else df["created_on"]
    df["txn_time"] = parse_dates(df["txn_time"]) if "txn_time" in df else df["created_on"]
    df["txn_amount"] = pd.to_numeric(df["txn_amount"], errors="coerce") if "txn_amount" in df else np.nan
    df["alert_score"] = pd.to_numeric(df["alert_score"], errors="coerce") if "alert_score" in df else np.nan
    for c, default in (("entity_type", "Unknown"), ("assignee", ""), ("summary", ""), ("entity_name", ""),
                       ("channel", ""), ("direction", ""), ("scenario_description", "")):
        if c not in df:
            df[c] = default
    if "alert_status" not in df:
        df["alert_status"] = np.where(df["status"].isin(OPEN), "CREATED", "CLOSED") if "status" in df else "CREATED"
    df["alert_status"] = df["alert_status"].astype(str).str.strip().str.upper()
    if "status" not in df:                       # no disposition column: use the alert status itself
        df["status"] = df["alert_status"]
    if "txn_id" not in df:
        df["txn_id"] = df["alert_id"]          # no transaction id: each alert counts as its own transaction
    df = df.dropna(subset=["created_on"]).copy()
    df["scenario_no"] = pd.to_numeric(df.scenario_name.astype(str).str.extract(r"(\d+)")[0], errors="coerce")
    df["is_open"] = df.alert_status != "CLOSED"
    return df.reset_index(drop=True), [], optional


def parse_dates(s: pd.Series) -> pd.Series:
    """Dates as an alert list writes them ("9 December 2026 10:10:35.412") or any usual form."""
    out = pd.to_datetime(s, format="%d %B %Y %H:%M:%S.%f", errors="coerce")
    rest = out.isna() & s.notna()
    if rest.any():
        try:
            out[rest] = pd.to_datetime(s[rest], errors="coerce", format="mixed")
        except (TypeError, ValueError):
            out[rest] = pd.to_datetime(s[rest], errors="coerce")
    return out


def secs(s: pd.Series) -> np.ndarray:
    return ((pd.to_datetime(s) - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)).to_numpy(dtype="int64")


def filtered(df, start=None, end=None, scenarios=None, statuses=None, entity_types=None) -> pd.DataFrame:
    m = pd.Series(True, index=df.index)
    if start is not None:
        m &= df.created_on >= pd.Timestamp(start)
    if end is not None:
        m &= df.created_on < pd.Timestamp(end)
    if scenarios:
        m &= df.scenario_name.isin(scenarios)
    if statuses:
        m &= df.status.isin(statuses)
    if entity_types:
        m &= df.entity_type.isin(entity_types)
    return df[m]


# ----------------------------------------------------------------------------- the sliding window
def busiest_window(t: np.ndarray, hours: float, weights: np.ndarray | None = None) -> tuple[float, int, int]:
    """Busiest window of `hours` starting at any event. Returns (count or sum, start second, end second)."""
    if len(t) == 0:
        return 0, 0, 0
    order = np.argsort(t, kind="mergesort")
    t = t[order]
    w = np.ones(len(t)) if weights is None else np.asarray(weights, dtype=float)[order]
    cum = np.concatenate([[0.0], np.cumsum(w)])
    j = np.searchsorted(t, t + int(hours * 3600), side="left")
    tot = cum[j] - cum[np.arange(len(t))]
    i = int(np.argmax(tot))
    return float(tot[i]), int(t[i]), int(t[j[i] - 1])


def _ts(s):
    return pd.Timestamp(s, unit="s")


def bursts(df: pd.DataFrame, by: str, hours: float, min_count: int) -> pd.DataFrame:
    """Every scenario / account / account+scenario whose alerts reach min_count inside any window of `hours`.

    by: "scenario", "account" or "pair". Sorted worst first.
    """
    keys = {"scenario": ["scenario_name"], "account": ["entity_id"], "pair": ["entity_id", "scenario_name"]}[by]
    rows = []
    t_all = secs(df.created_on)
    for key, idx in df.groupby(keys, sort=False).indices.items():
        if len(idx) < min_count:
            continue
        n, s, e = busiest_window(t_all[idx], hours)
        if n >= min_count:
            g = df.iloc[idx]
            tt = t_all[idx]
            gw = g[(tt >= s) & (tt <= e)]                       # the alerts inside the busiest window
            key = key if isinstance(key, tuple) else (key,)
            r = dict(zip(keys, key))
            r.update({"alerts_in_window": int(n), "window_start": _ts(s), "window_end": _ts(e), "alerts_total": len(idx),
                      "accounts": gw.entity_id.nunique(), "scenarios": gw.scenario_name.nunique(),
                      "open": int(gw.is_open.sum())})
            rows.append(r)
    out = pd.DataFrame(rows)
    if out.empty:
        return pd.DataFrame(columns=keys + ["alerts_in_window", "window_start", "window_end", "alerts_total",
                                            "accounts", "scenarios", "open"])
    return out.sort_values(["alerts_in_window", "alerts_total"], ascending=False).reset_index(drop=True)


def account_spread(df: pd.DataFrame, hours: float, min_accounts: int) -> pd.DataFrame:
    """Every scenario that hits `min_accounts` or more DIFFERENT accounts inside any window of `hours`.

    A scenario firing on many accounts at once is the classic sign of a coordinated event (a fraud surge
    feeding a mule network), even when no single account looks busy.
    """
    rows = []
    t_all = secs(df.created_on)
    acc_all = df.entity_id.to_numpy()
    W = int(hours * 3600)
    for sc, idx in df.groupby("scenario_name", sort=False).indices.items():
        if df.iloc[idx].entity_id.nunique() < min_accounts:
            continue
        order = idx[np.argsort(t_all[idx], kind="mergesort")]
        t, a = t_all[order], acc_all[order]
        counts: dict = {}
        best, bi, bj, j = 0, 0, 0, 0
        for i in range(len(t)):                       # window [t[i], t[i] + W): grow the right edge, then drop t[i-1]
            while j < len(t) and t[j] < t[i] + W:
                counts[a[j]] = counts.get(a[j], 0) + 1
                j += 1
            if len(counts) > best:
                best, bi, bj = len(counts), i, j - 1
            counts[a[i]] -= 1
            if counts[a[i]] == 0:
                del counts[a[i]]
        if best >= min_accounts:
            g = df.loc[order[bi:bj + 1]]
            rows.append({"scenario_name": sc, "accounts_in_window": best, "window_start": _ts(t[bi]), "window_end": _ts(t[bj]),
                         "alerts_in_window": bj - bi + 1, "accounts_total": df.iloc[idx].entity_id.nunique(),
                         "alerts_total": len(idx), "open": int(g.is_open.sum()),
                         "amount_in_window": g.drop_duplicates("txn_id").txn_amount.sum(min_count=1)})
    out = pd.DataFrame(rows)
    if out.empty:
        return pd.DataFrame(columns=["scenario_name", "accounts_in_window", "window_start", "window_end", "alerts_in_window",
                                     "accounts_total", "alerts_total", "open", "amount_in_window"])
    return out.sort_values(["accounts_in_window", "alerts_in_window"], ascending=False).reset_index(drop=True)


def high_value(df: pd.DataFrame, hours: float, amount: float, direction: str | None = None) -> pd.DataFrame:
    """Accounts whose alerted transactions add up to `amount` or more inside any window of `hours`.

    Each transaction is counted once, however many scenarios it fired.
    """
    d = df.dropna(subset=["txn_amount"])
    if direction in ("CR", "DR"):
        d = d[d.direction == direction]
    tx = d.drop_duplicates("txn_id")
    rows = []
    t_all, amt_all = secs(tx.created_on), tx.txn_amount.to_numpy(dtype=float)
    for acct, idx in tx.groupby("entity_id", sort=False).indices.items():
        if amt_all[idx].sum() < amount:
            continue
        v, s, e = busiest_window(t_all[idx], hours, amt_all[idx])
        if v >= amount:
            w = (t_all[idx] >= s) & (t_all[idx] <= e)
            a = d[d.entity_id == acct]
            rows.append({"entity_id": acct, "amount_in_window": v, "window_start": _ts(s), "window_end": _ts(e),
                         "txns_in_window": int(w.sum()), "alerts": len(a), "scenarios": a.scenario_name.nunique(),
                         "top_scenario": a.scenario_name.value_counts().index[0], "open": int(a.is_open.sum()),
                         "entity_type": a.entity_type.iloc[0]})
    out = pd.DataFrame(rows)
    if out.empty:
        return pd.DataFrame(columns=["entity_id", "amount_in_window", "window_start", "window_end", "txns_in_window",
                                     "alerts", "scenarios", "top_scenario", "open", "entity_type"])
    return out.sort_values("amount_in_window", ascending=False).reset_index(drop=True)


def scenario_ranking(df: pd.DataFrame, hours: float | None = None, times: float | None = None,
                     min_alerts: int | None = None, start=None, end=None) -> pd.DataFrame:
    """Every scenario that fired, ranked by alerts, with its busiest window against its usual window.

    Usual window = the scenario's alerts spread evenly over the whole period, times the window length.
    "Above normal" = busiest window at least `times` the usual and at least `min_alerts` alerts.
    With no window entered, the window columns stay empty; with no `times`/`min_alerts`, so does the flag.
    """
    if df.empty:
        return pd.DataFrame()
    start = pd.Timestamp(start) if start is not None else df.created_on.min().floor("D")
    end = pd.Timestamp(end) if end is not None else df.created_on.max().ceil("D")
    span_h = max((end - start).total_seconds() / 3600, hours or 0, 1e-9)
    t_all = secs(df.created_on)
    tx = df.drop_duplicates(["scenario_name", "txn_id"])
    amt = tx.groupby("scenario_name").txn_amount.sum(min_count=1)
    rows = []
    for sc, idx in df.groupby("scenario_name", sort=False).indices.items():
        g = df.iloc[idx]
        if hours:
            peak, s, _ = busiest_window(t_all[idx], hours)
            usual = len(idx) / span_h * hours
        else:
            peak, s, usual = np.nan, None, np.nan
        rows.append({"scenario_name": sc, "scenario_no": g.scenario_no.iloc[0], "alerts": len(idx),
                     "accounts": g.entity_id.nunique(), "alerts_per_account": round(len(idx) / g.entity_id.nunique(), 1),
                     "amount": amt.get(sc, np.nan), "avg_score": round(g.alert_score.mean(), 1),
                     "open": int(g.is_open.sum()), "peak_window": peak, "peak_start": _ts(s) if s is not None else pd.NaT,
                     "usual_window": round(usual, 1) if hours else np.nan,
                     "times_usual": round(peak / max(usual, 1e-9), 1) if hours else np.nan,
                     "description": g.scenario_description.iloc[0]})
    out = pd.DataFrame(rows)
    if hours and times and min_alerts:
        out["above_normal"] = (out.times_usual >= times) & (out.peak_window >= min_alerts)
    else:
        out["above_normal"] = pd.NA
    out = out.sort_values(["alerts", "accounts"], ascending=False).reset_index(drop=True)
    out.insert(0, "rank", range(1, len(out) + 1))
    return out


def account_ranking(df: pd.DataFrame) -> pd.DataFrame:
    tx = df.drop_duplicates("txn_id")
    amt = tx.groupby("entity_id").txn_amount.sum(min_count=1)
    g = df.groupby("entity_id").agg(alerts=("alert_id", "size"), scenarios=("scenario_name", "nunique"),
                                    avg_score=("alert_score", "mean"), open=("is_open", "sum"),
                                    first=("created_on", "min"), last=("created_on", "max"),
                                    entity_type=("entity_type", "first"))
    g["amount"] = amt
    g["avg_score"] = g.avg_score.round(1)
    g = g.sort_values(["alerts", "scenarios"], ascending=False).reset_index()
    g.insert(0, "rank", range(1, len(g) + 1))
    return g


def search(df: pd.DataFrame, q: str) -> pd.DataFrame:
    q = (q or "").strip()
    if not q:
        return df.iloc[0:0]
    if re.fullmatch(r"(?i)(scn|scenario)?\s*\d{1,3}", q):
        return df[df.scenario_no == int(re.findall(r"\d+", q)[0])]
    ql = q.lower()
    m = np.zeros(len(df), dtype=bool)
    for c in ("entity_id", "alert_id", "txn_id", "scenario_name"):
        m |= df[c].astype(str).str.lower().str.contains(ql, regex=False).values
    return df[m]


def limit_flags(df: pd.DataFrame, s: dict) -> pd.Series:
    """For each alert, which of the analyst's entered limits its scenario or account breaks ("" = none).

    Burst: the alert sits inside a breaching burst window (its scenario's, or its account's).
    Spread: its scenario hit the entered number of accounts in the window and the alert is inside it.
    Value: its account crossed the entered amount and the alert is inside that window.
    """
    import store
    out = pd.Series("", index=df.index, dtype=object)

    def mark(mask, label):
        out.loc[mask] = np.where(out.loc[mask] == "", label, out.loc[mask] + " · " + label)

    if store.is_set(s, "burst_count", "burst_minutes"):
        h = store.hours(s, "burst_minutes")
        for by, col, lab in (("scenario", "scenario_name", "Scenario burst"), ("account", "entity_id", "Account burst")):
            for r in bursts(df, by, h, s["burst_count"]).itertuples():
                key = getattr(r, col)
                mark((df[col] == key) & (df.created_on >= r.window_start) & (df.created_on <= r.window_end), lab)
    if store.is_set(s, "spread_accounts", "spread_minutes"):
        for r in account_spread(df, store.hours(s, "spread_minutes"), s["spread_accounts"]).itertuples():
            mark((df.scenario_name == r.scenario_name) & (df.created_on >= r.window_start) & (df.created_on <= r.window_end),
                 "Account spread")
    if store.is_set(s, "value_amount", "value_minutes") and df.txn_amount.notna().any():
        for r in high_value(df, store.hours(s, "value_minutes"), s["value_amount"]).itertuples():
            mark((df.entity_id == r.entity_id) & (df.created_on >= r.window_start) & (df.created_on <= r.window_end),
                 "High value")
    return out


def hourly(df: pd.DataFrame, freq: str = "1h") -> pd.DataFrame:
    return df.set_index("created_on").resample(freq).size().rename("alerts").reset_index()


def kpis(df: pd.DataFrame) -> dict:
    tx = df.drop_duplicates("txn_id")
    closed = df[~df.is_open]
    has_disp = closed.status.str.contains("Closed - ", regex=False).any()
    fp = closed.status.str.contains("False positive|Not suspicious", regex=True).sum()
    return {"alerts": len(df), "scenarios": df.scenario_name.nunique(), "accounts": df.entity_id.nunique(),
            "open": int(df.is_open.sum()), "closed": len(closed),
            "false_positive_rate": round(100 * fp / len(closed), 1) if len(closed) and has_disp else None,
            "str_referred": int((df.status == "Closed - STR referred").sum()),
            "escalated": int((df.status == "Escalated to L2").sum()),
            "amount": float(tx.txn_amount.sum()) if tx.txn_amount.notna().any() else None,
            "from": df.created_on.min(), "to": df.created_on.max()}


def ageing(df: pd.DataFrame, now=None) -> pd.DataFrame:
    """Open alerts by age band, against the analyst's turnaround (SLA)."""
    o = df[df.is_open]
    now = pd.Timestamp(now) if now is not None else df.created_on.max()
    h = (now - o.created_on).dt.total_seconds() / 3600
    bands = pd.cut(h, [-1, 24, 48, 72, 1e9], labels=["Under 24 h", "24-48 h", "48-72 h", "Over 72 h"])
    return bands.value_counts().reindex(["Under 24 h", "24-48 h", "48-72 h", "Over 72 h"]).fillna(0).astype(int).rename_axis("age").reset_index(name="open_alerts")
