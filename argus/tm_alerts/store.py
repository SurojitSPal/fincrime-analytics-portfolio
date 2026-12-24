"""Where the app keeps its records: plain files in tm_alerts/state/ (git ignores this folder).

  actions.jsonl      every analyst action in the mock case manager (status change with remark)
  audit_chain.jsonl  hash-chained log of every step: engine runs, injected events, analyst actions,
                     exports, report runs. Changing or deleting an earlier line breaks every hash
                     after it, and verify() shows where. Same chain rule as the rest of Argus.
  settings.json      the analyst's saved default thresholds for the analytics dashboard
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = Path(os.environ.get("ARGUS_TM_STATE", HERE / "state"))
EXPORTS = Path(os.environ.get("ARGUS_TM_EXPORTS", HERE / "exports"))
REPORTS = Path(os.environ.get("ARGUS_TM_REPORTS", HERE / "reports"))

DEFAULT_SETTINGS = {
    "burst_count": 100,       # alerts that count as a burst ...
    "burst_hours": 5,         # ... inside any rolling window of this many hours
    "value_amount": 500_000,  # cumulative amount (Rs) that counts as high value ...
    "value_hours": 24,        # ... inside any rolling window of this many hours
    "normal_times": 3,        # a scenario is "above normal" when its busiest window is this many times its usual window
    "normal_min": 10,         # ... and has at least this many alerts (so 3 alerts against 0.5 do not count)
}


def _canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


try:
    sys.path.append(str(HERE.parents[1]))
    from agentcore.audit import AuditTrail  # noqa: E402  (the portfolio's shared audit trail, when present)
except Exception:  # pragma: no cover - same chain rule, kept here so the app runs on its own
    class AuditTrail:  # type: ignore
        def __init__(self, path):
            self.path = path
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).touch()

        def entries(self):
            return [json.loads(x) for x in Path(self.path).read_text(encoding="utf-8").splitlines() if x.strip()]

        def append(self, actor, event, payload=None, run_id=None):
            rows = self.entries()
            prev = rows[-1]["hash"] if rows else "0" * 64
            e = {"seq": len(rows) + 1, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "run_id": run_id,
                 "actor": actor, "event": event, "payload": payload or {},
                 "payload_sha256": hashlib.sha256(_canon(payload or {}).encode()).hexdigest(), "prev_hash": prev}
            e["hash"] = hashlib.sha256(_canon(e).encode()).hexdigest()
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(_canon(e) + "\n")
            return e

        def verify(self):
            prev = "0" * 64
            for e in self.entries():
                body = {k: v for k, v in e.items() if k != "hash"}
                if e["prev_hash"] != prev or hashlib.sha256(_canon(body).encode()).hexdigest() != e["hash"]:
                    return {"ok": False, "broken_at": e["seq"]}
                prev = e["hash"]
            return {"ok": True}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def audit(state: Path | None = None) -> AuditTrail:
    return AuditTrail(str((state or STATE) / "audit_chain.jsonl"))


def log(actor: str, event: str, payload: dict | None = None, state: Path | None = None) -> None:
    audit(state).append(actor, event, payload or {})


def append(name: str, row: dict, state: Path | None = None) -> None:
    p = (state or STATE) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def read(name: str, state: Path | None = None) -> list[dict]:
    p = (state or STATE) / name
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def settings(state: Path | None = None) -> dict:
    s = dict(DEFAULT_SETTINGS)
    p = (state or STATE) / "settings.json"
    if p.exists():
        s.update({k: v for k, v in json.loads(p.read_text(encoding="utf-8")).items() if k in DEFAULT_SETTINGS})
    return s


def save_settings(s: dict, state: Path | None = None) -> None:
    p = (state or STATE) / "settings.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({k: s[k] for k in DEFAULT_SETTINGS}, indent=2), encoding="utf-8")
    log("analyst", "settings_saved", {k: s[k] for k in DEFAULT_SETTINGS}, state)
