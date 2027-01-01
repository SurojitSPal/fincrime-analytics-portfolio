"""Sub-tab 5, Issue log: each failed rule becomes an issue with cause, owner, due date, status and closure evidence.

The log is a small file on this computer (state/issues.csv). It holds counts and notes, never data values.
An issue can be closed only when its rule passes on the file that is loaded now.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

import core

STATUSES = ["Open", "In progress", "Fixed at source", "Closed"]
CAUSES = ["Not yet analysed", "Capture or typing at intake", "Source system does not enforce the rule",
          "File conversion or export", "Two sources that do not agree", "Late reporting", "Genuine value, not an error"]
DUE_DAYS = {"high": 2, "medium": 7, "low": 30}
COLUMNS = ["issue_id", "file", "rule_id", "rule", "dimension", "severity", "rows_failed", "root_cause", "owner",
           "due_date", "status", "fix_note", "closure_evidence", "continue_reason", "opened", "updated"]
EDITABLE = ["root_cause", "owner", "due_date", "status", "fix_note"]


def _path():
    return core.STATE / "issues.csv"


def stem(name: str) -> str:
    s = Path(name).stem.lower()
    return s[:-len("_cleaned")] if s.endswith("_cleaned") else s


def load() -> pd.DataFrame:
    if not _path().exists():
        return pd.DataFrame(columns=COLUMNS)
    t = pd.read_csv(_path(), keep_default_na=False,
                    dtype={"owner": str, "fix_note": str, "closure_evidence": str, "continue_reason": str})
    return t.reindex(columns=COLUMNS, fill_value="")


def _save(t: pd.DataFrame) -> None:
    core.STATE.mkdir(parents=True, exist_ok=True)
    t[COLUMNS].to_csv(_path(), index=False)


def raise_from(f: core.Loaded, results, today: date | None = None) -> int:
    """Open one issue per failed rule for this file, unless one is already open. Returns how many were opened."""
    today = today or date.today()
    t = load()
    new = []
    number = 0 if t.empty else max(int(str(i).split("-")[1]) for i in t["issue_id"])
    for r in results:
        if r.verdict != "FAIL":
            continue
        open_already = (not t.empty) and ((t["file"].map(stem) == stem(f.name)) & (t["rule_id"] == r.rule_id)
                                          & (t["status"] != "Closed")).any()
        if open_already:
            continue
        number += 1
        now = datetime.now().isoformat(timespec="seconds")
        new.append({"issue_id": f"ISS-{number:03d}", "file": f.name, "rule_id": r.rule_id, "rule": r.rule,
                    "dimension": r.dimension, "severity": r.severity, "rows_failed": r.exceptions,
                    "root_cause": CAUSES[0], "owner": "",
                    "due_date": (today + timedelta(days=DUE_DAYS.get(r.severity, 30))).isoformat(),
                    "status": "Open", "fix_note": "", "closure_evidence": "", "continue_reason": "", "opened": now, "updated": now})
    if new:
        _save(pd.concat([t, pd.DataFrame(new)], ignore_index=True) if not t.empty else pd.DataFrame(new))
    return len(new)


def update(edited: pd.DataFrame, f: core.Loaded | None, results) -> list:
    """Save edits. Returns the reasons for any issue that was not allowed to close."""
    t = load().set_index("issue_id")
    verdicts = {r.rule_id: r.verdict for r in results or []}
    refused = []
    for row in edited.to_dict("records"):
        iid = row["issue_id"]
        if iid not in t.index:
            continue
        old = t.loc[iid]
        new = {c: ("" if pd.isna(row.get(c)) else str(row.get(c))) for c in EDITABLE}
        if all(new[c] == str(old[c]) for c in EDITABLE):
            continue
        if new["status"] == "Closed" and old["status"] != "Closed":
            why = ""
            if f is None or stem(f.name) != stem(str(old["file"])):
                why = f"load {old['file']} or its cleaned copy first"
            elif verdicts.get(old["rule_id"]) != "PASS":
                why = f"rule {old['rule_id']} still does not pass on the loaded file"
            elif not new["fix_note"].strip():
                why = "write what was fixed in the fix note"
            if why:
                refused.append(f"{iid}: {why}.")
                new["status"] = old["status"]
            else:
                t.loc[iid, "closure_evidence"] = (f"{old['rule_id']} passed on {f.name} (file check {f.sha[:10]}) "
                                                  f"on {datetime.now():%d %b %Y %H:%M}")
        if new["status"] != "Closed":
            t.loc[iid, "closure_evidence"] = ""
        for c in EDITABLE:
            t.loc[iid, c] = new[c]
        t.loc[iid, "updated"] = datetime.now().isoformat(timespec="seconds")
    if not t.empty:
        _save(t.reset_index())
    return refused


def record_continue(f: core.Loaded, results, reason: str, today: date | None = None) -> int:
    """Going on to the dashboard with failures open: open their issues and write the reason on each.
    Returns how many issues carry the reason."""
    serious = [r for r in results if r.verdict == "FAIL"]
    raise_from(f, serious, today)
    t = load()
    if t.empty or not serious:
        return 0
    stamp = f"{' '.join(reason.split())} ({datetime.now():%d %b %Y %H:%M}, {f.name})"
    hit = ((t["file"].map(stem) == stem(f.name)) & t["rule_id"].isin([r.rule_id for r in serious]) & (t["status"] != "Closed"))
    t.loc[hit, "continue_reason"] = stamp
    t.loc[hit, "updated"] = datetime.now().isoformat(timespec="seconds")
    _save(t)
    return int(hit.sum())


def overdue(t: pd.DataFrame, today: date | None = None) -> pd.Series:
    today = (today or date.today()).isoformat()
    return (t["status"] != "Closed") & (t["due_date"].astype(str) < today)
