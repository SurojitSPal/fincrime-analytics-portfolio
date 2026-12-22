"""Refresh the sanctions lists and re-screen, in one step.

    python update_lists.py                    download all five lists now, then re-screen
    python update_lists.py --if-older-than 24 only if the lists in use are more than 24 hours old (used at start-up)

When it runs:
- automatically each time ARGUS starts (ARGUS_Dashboard.bat or ARGUS_Screening.bat), in a minimised window, if the
  lists are more than 24 hours old. There is no fixed-time scheduled job.
- whenever you press "Update lists now" on the Lists tab of the screening app.

It runs fetch_lists.py, then build_screening.py (same customers, re-screened). If a download fails or a list looks
incomplete, fetch_lists.py keeps the old snapshot and nothing is re-screened; the reason goes to
data/last_update_attempt.json and data/update_log.txt, and the Lists tab shows it.
Only one update runs at a time (data/.update.lock).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
LOCK = DATA / ".update.lock"
LOG = DATA / "update_log.txt"
SOURCES = DATA / "sources.json"
ATTEMPT = DATA / "last_update_attempt.json"
RETRY_AFTER_FAIL_H = 3      # after a failed attempt at start-up, wait this long before trying again


def _utc(s: str) -> datetime | None:
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None


def lists_age_hours() -> float | None:
    """Hours since the snapshot in use was downloaded (None if there is none)."""
    try:
        t = _utc(json.loads(SOURCES.read_text(encoding="utf-8"))["snapshot_utc"])
        return (datetime.now(timezone.utc) - t).total_seconds() / 3600
    except Exception:
        return None


def last_attempt_age_hours() -> float | None:
    try:
        t = _utc(json.loads(ATTEMPT.read_text(encoding="utf-8"))["attempt_utc"])
        return (datetime.now(timezone.utc) - t).total_seconds() / 3600
    except Exception:
        return None


def running() -> bool:
    """True while another update holds the lock (a lock older than 30 minutes is treated as stale)."""
    return LOCK.exists() and (time.time() - LOCK.stat().st_mtime) < 1800


def due(max_age_h: float) -> tuple[bool, str]:
    age = lists_age_hours()
    if age is not None and age < max_age_h:
        return False, f"lists are {age:.1f} hours old (under {max_age_h:g}); no update needed"
    tried = last_attempt_age_hours()
    if age is not None and tried is not None and tried < RETRY_AFTER_FAIL_H:
        return False, f"an update was tried {tried:.1f} hours ago and kept the old lists; next try after {RETRY_AFTER_FAIL_H} hours"
    return True, "no lists yet" if age is None else f"lists are {age:.1f} hours old"


def log(line: str) -> None:
    DATA.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(f"{stamp}  {line}\n")
    print(line)


def run(max_age_h: float | None = None) -> int:
    if max_age_h is not None:
        ok, why = due(max_age_h)
        if not ok:
            print(why)
            return 0
        log(f"start-up check: {why}; updating")
    if running():
        print("An update is already running.")
        return 0
    DATA.mkdir(exist_ok=True)
    LOCK.write_text(str(os.getpid()), encoding="utf-8")
    try:
        r = subprocess.run([sys.executable, "fetch_lists.py"], cwd=HERE, capture_output=True, text=True, timeout=1200)
        print(r.stdout[-6000:], r.stderr[-2000:])
        if r.returncode != 0:
            log(f"lists NOT updated (fetch_lists exit {r.returncode}); old snapshot kept. See data/last_update_attempt.json")
            return r.returncode
        b = subprocess.run([sys.executable, "build_screening.py"], cwd=HERE, capture_output=True, text=True, timeout=1200)
        print(b.stdout[-3000:], b.stderr[-2000:])
        if b.returncode != 0:
            log(f"lists updated but re-screening failed (build_screening exit {b.returncode})")
            return b.returncode
        log("lists updated and customers re-screened")
        return 0
    except subprocess.TimeoutExpired:
        log("update stopped: it took longer than 20 minutes; old results kept")
        return 3
    finally:
        LOCK.unlink(missing_ok=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    hrs = float(a[a.index("--if-older-than") + 1]) if "--if-older-than" in a else None
    sys.exit(run(hrs))
