"""Threshold watch: the analyst's own live limits, one row per scenario.

Each row is typed by the analyst (nothing is pre-filled): a scenario, and any of
  alerts   stop and notify when this many alerts of the scenario have arrived ...
  amount   ... or when their transactions add up to this many rupees (each transaction once) ...
  minutes  ... or when this many minutes have passed since the watch started.
Whichever is reached first ends the watch with a notification. Reaching the alert count or the amount is a
breach (a prevention alert can be raised on it); reaching the minutes first is "time up", with the counts so far.

Rows are saved in state/watch_rows.json so they survive a restart. Prevention alerts the analyst raises go to
state/prevention_alerts.jsonl and the audit trail.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

import store

ROWS = "watch_rows.json"
PREVENTION = "prevention_alerts.jsonl"


def new_row() -> dict:
    return {"id": uuid.uuid4().hex[:8], "scenario": None, "alerts": None, "amount": None, "minutes": None, "start": None}


def load_rows(state: Path | None = None) -> list[dict]:
    p = (state or store.STATE) / ROWS
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def save_rows(rows: list[dict], state: Path | None = None) -> None:
    p = (state or store.STATE) / ROWS
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")


def ready(row: dict) -> bool:
    """A row can watch once it has a scenario and at least one limit."""
    return bool(row.get("scenario")) and any(row.get(k) not in (None, 0) for k in ("alerts", "amount", "minutes"))


def status(al: pd.DataFrame, row: dict, now) -> dict:
    """Where one watch stands at time `now` (the live clock).

    Returns state: "not ready" | "not started" | "watching" | "breach" | "time up", with alerts and amount so far,
    which limit was hit and when, and minutes run.
    """
    out = {"state": "not ready", "alerts": 0, "amount": 0.0, "hit": None, "at": None, "minutes_run": 0.0}
    if not ready(row):
        return out
    if not row.get("start"):
        out["state"] = "not started"
        return out
    start, now = pd.Timestamp(row["start"]), pd.Timestamp(now)
    end = start + pd.Timedelta(minutes=float(row["minutes"])) if row.get("minutes") else None
    stop = min(now, end) if end is not None else now
    g = al[(al.scenario_name == row["scenario"]) & (al.received_at >= start) & (al.received_at <= stop)]
    g = g.sort_values("received_at", kind="mergesort")
    n = np.arange(1, len(g) + 1)
    first_txn = ~g.txn_id.duplicated()
    amt = np.cumsum(np.where(first_txn, g.txn_amount.fillna(0).to_numpy(dtype=float), 0.0))
    hit_i, hit = None, None
    if row.get("alerts"):
        k = np.flatnonzero(n >= int(row["alerts"]))
        if len(k):
            hit_i, hit = int(k[0]), "alerts"
    if row.get("amount"):
        k = np.flatnonzero(amt >= float(row["amount"]))
        if len(k) and (hit_i is None or k[0] < hit_i):
            hit_i, hit = int(k[0]), "amount"
    if hit_i is not None:
        at = g.received_at.iloc[hit_i]
        out.update(state="breach", alerts=int(n[hit_i]), amount=float(amt[hit_i]), hit=hit, at=at,
                   minutes_run=(at - start).total_seconds() / 60)
        return out
    out.update(alerts=len(g), amount=float(amt[-1]) if len(g) else 0.0,
               minutes_run=max(0.0, (stop - start).total_seconds() / 60))
    if end is not None and now >= end:
        out.update(state="time up", hit="minutes", at=end)
    else:
        out["state"] = "watching"
    return out


def describe(row: dict, st_: dict) -> str:
    rs = __import__("scenarios")._rs
    lim = [f"{row['alerts']} alerts" if row.get("alerts") else None, rs(row["amount"]) if row.get("amount") else None,
           f"{row['minutes']:g} minutes" if row.get("minutes") else None]
    lim = " / ".join(x for x in lim if x)
    if st_["state"] == "breach":
        what = f"{st_['alerts']:,} alerts" if st_["hit"] == "alerts" else f"{rs(st_['amount'])}"
        return (f"{row['scenario']}: {what} reached at {st_['at']:%d %b %H:%M:%S}, "
                f"{st_['minutes_run']:.0f} minutes after the watch started (limit {lim})")
    if st_["state"] == "time up":
        return (f"{row['scenario']}: {row['minutes']:g} minutes passed with {st_['alerts']:,} alerts and "
                f"{rs(st_['amount'])} (limit {lim})")
    return f"{row['scenario']}: {st_['alerts']:,} alerts, {rs(st_['amount'])} so far (limit {lim})"


def raise_prevention(row: dict, st_: dict, analyst: str, note: str = "", state: Path | None = None) -> dict:
    rec = {"at": store.now(), "analyst": analyst, "scenario": row["scenario"], "trigger": st_["hit"],
           "alerts": st_["alerts"], "amount": st_["amount"], "hit_at": str(st_["at"]), "limits":
           {k: row.get(k) for k in ("alerts", "amount", "minutes")}, "watch_start": row.get("start"), "note": note}
    store.append(PREVENTION, rec, state)
    store.log(f"analyst:{analyst}", "prevention_alert", rec, state)
    return rec


def prevention_alerts(state: Path | None = None) -> list[dict]:
    return store.read(PREVENTION, state)
