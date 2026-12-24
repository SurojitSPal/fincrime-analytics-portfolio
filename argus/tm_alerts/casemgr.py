"""The mock case manager: the alert list an L1 analyst works, built from the engine's alerts.

It is a generic alert list (not any vendor's screen): fixed columns, search, filters, a simulated
clock so alerts can be seen arriving, one alert's detail, a status change that needs a remark, and an
export button. The export is the only bridge to the analytics dashboard, the same way an analyst
would download the list from a real case manager and analyse it elsewhere.
"""
from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

import store
import world as W

# The fixed detail columns, in screen and export order (internal name -> column heading).
# The first thirteen are the alert list as an analyst sees it; the rest are extra detail the analytics need.
COLUMNS = {
    "entity_id": "Alert Entity Id", "alert_id": "Alert Id", "entity_name": "Entity Name", "assignee": "Assignee",
    "scenario_name": "Scenario Name", "summary": "Summary", "alert_score": "Alert Score", "alert_status": "Alert Status",
    "created_on": "Created On", "received_at": "Received At", "txn_amount": "Transaction Amount",
    "txn_time": "Txn Time", "channel": "Txn Channel",
    "txn_id": "Transaction Id", "direction": "Direction", "status": "Disposition",
    "entity_type": "Customer Type", "scenario_description": "Scenario Description",
}
MAIN_COLUMNS = list(COLUMNS.values())[:13]
OPEN = ["New", "Assigned", "Under review", "Escalated to L2"]
CLOSED = ["Closed - False positive", "Closed - Not suspicious", "Closed - STR referred"]
STATUSES = OPEN + CLOSED
ANALYSTS = [f"Analyst {i:02d}" for i in range(1, 9)]
MIN_REMARK = 15


def _u(ids: pd.Series, salt: int) -> np.ndarray:
    n = ids.str.replace(r"\D", "", regex=True).astype("int64").values
    return ((n * 2654435761 + salt * 97) % 10_000) / 10_000


def with_status(al: pd.DataFrame, now: pd.Timestamp = W.END, state: Path | None = None) -> pd.DataFrame:
    """Starting status and assignee for each alert (made up, by its age), then the analyst's own actions on top."""
    al = al.copy()
    age_h = (now - al.created_on).dt.total_seconds() / 3600
    u, v = _u(al.alert_id, 1), _u(al.alert_id, 2)
    hi = al.alert_score >= 80
    status = np.select(
        [age_h < 6,
         age_h < 48,
         (age_h >= 48) & hi],
        [np.where(u < 0.6, "New", "Assigned"),
         np.where(u < 0.4, "Assigned", np.where(u < 0.8, "Under review", "Closed - False positive")),
         np.where(u < 0.35, "Closed - False positive", np.where(u < 0.6, "Escalated to L2",
                  np.where(u < 0.75, "Closed - STR referred", "Under review")))],
        default=np.where(u < 0.72, "Closed - False positive", np.where(u < 0.85, "Closed - Not suspicious",
                         np.where(u < 0.92, "Under review", "Escalated to L2"))))
    al["status"] = status
    al["assignee"] = np.where(al.status == "New", "Unassigned", np.array(ANALYSTS)[(v * len(ANALYSTS)).astype(int)])
    al["remark"] = ""
    for a in store.read("actions.jsonl", state):
        m = al.alert_id == a["alert_id"]
        al.loc[m, "status"] = a["status"]
        al.loc[m, "assignee"] = a["analyst"]
        al.loc[m, "remark"] = a["remark"]
    al["alert_status"] = np.where(al.status.isin(OPEN), "CREATED", "CLOSED")
    al["entity_name"] = "ACCOUNT"
    return al


def act(alert_id: str, status: str, remark: str, analyst: str, state: Path | None = None) -> dict:
    """Record one analyst action. A closure or escalation needs a remark of at least 15 characters."""
    if status not in STATUSES:
        raise ValueError(f"Unknown status {status}")
    remark = (remark or "").strip()
    if status not in ("Assigned", "Under review") and len(remark) < MIN_REMARK:
        raise ValueError(f"Please write a remark of at least {MIN_REMARK} characters before you {status.lower()}.")
    row = {"alert_id": alert_id, "status": status, "remark": remark, "analyst": analyst, "at": store.now()}
    store.append("actions.jsonl", row, state)
    store.log(f"analyst:{analyst}", "alert_action", row, state)
    return row


def stamp(s: pd.Series) -> pd.Series:
    """Dates written the way the alert list shows them, e.g. 9 December 2026 10:10:35.412"""
    t = pd.to_datetime(s)
    return (t.dt.day.astype(str) + t.dt.strftime(" %B %Y %H:%M:%S.") +
            (t.dt.microsecond // 1000).astype(str).str.zfill(3))


def screen(al: pd.DataFrame, main_only: bool = False) -> pd.DataFrame:
    """The alert list as the analyst sees it: fixed columns and headings, newest first."""
    out = al.sort_values("received_at", ascending=False)[list(COLUMNS)].rename(columns=COLUMNS)
    for c in ("Created On", "Received At", "Txn Time"):
        out[c] = stamp(out[c])
    out["Transaction Amount"] = pd.to_numeric(out["Transaction Amount"]).round(0).astype("Int64")
    return out[MAIN_COLUMNS] if main_only else out


def search(al: pd.DataFrame, q: str) -> pd.DataFrame:
    q = (q or "").strip()
    if not q:
        return al
    import re
    if re.fullmatch(r"(?i)(scn|scenario)?\s*\d{1,3}", q):
        n = int(re.findall(r"\d+", q)[0])
        return al[al.scenario_no == n] if "scenario_no" in al else al[al.scenario_name.str.startswith(f"SCN {n}:")]
    ql = q.lower()
    hit = np.zeros(len(al), dtype=bool)
    for c in ("entity_id", "alert_id", "scenario_name", "summary", "txn_id", "assignee", "status", "alert_status"):
        hit |= al[c].astype(str).str.lower().str.contains(ql, regex=False).values
    return al[hit]


def export(al: pd.DataFrame, out_dir: Path | None = None, who: str = "analyst", state: Path | None = None) -> Path:
    """Write the shown alert list to exports/alert_export_<time>.csv (the file the analytics dashboard reads)."""
    out_dir = Path(out_dir or store.EXPORTS)
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"alert_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    screen(al).to_csv(p, index=False)
    store.log(who, "alert_export", {"file": p.name, "rows": len(al)}, state)
    return p


def excel_bytes(al: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        screen(al).to_excel(xw, index=False, sheet_name="Alerts")
    return buf.getvalue()


def latest_export(out_dir: Path | None = None) -> Path | None:
    files = sorted(Path(out_dir or store.EXPORTS).glob("alert_export_*.csv"))
    return files[-1] if files else None
