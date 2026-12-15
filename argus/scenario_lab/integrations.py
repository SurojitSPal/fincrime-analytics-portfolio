"""Links from the Scenario lab to THEMIS and AEGIS, the sibling projects in the
portfolio repo.

THEMIS  The lab scores every scenario with THEMIS's own tier rules
        (themis/tuning/metrics.py: yield, capture and below-the-line exposure,
        Green / Amber / Red) and its 70-100% below-the-line band, so a scenario
        is judged the same way in both tools. If THEMIS is not in the repo, a
        copy of the same published rules is used and the screen says so.

AEGIS   A tested scenario can be sent to the AEGIS approval queue as a
        "scenario_change" item (owner + reviewer). The lab only submits: it
        cannot approve anything. Decisions are made in the AEGIS approval
        screen or command line by the named people on the AEGIS roster, and
        every step is written to the AEGIS hash-chained audit trail. If AEGIS
        is not found, the change record is saved as a JSON file in
        scenario_lab/governance_outbox/ instead.

The repo root is found by walking up from this file to the folder that holds
themis/, aegis/ or agentcore/ (override with the ARGUS_REPO setting).
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SUBJECT = "argus_scenario_lab"
MAKER = "agent:scenario_lab"


def repo_root() -> Path | None:
    if os.environ.get("ARGUS_REPO"):
        p = Path(os.environ["ARGUS_REPO"])
        return p if p.exists() else None
    for base in HERE.parents:
        if any((base / d).is_dir() for d in ("themis", "aegis", "agentcore")):
            return base
    return None


# ----------------------------------------------------------------- THEMIS
def _fallback_metrics():
    """Same rules as THEMIS blueprint 5.1 (signed off 12 Dec 2026), used only when THEMIS is absent."""
    m = types.SimpleNamespace()
    m.BTL_LOW = 0.70
    m.TIERS = {"green": {"yield_min": 20.0, "capture_min": 70.0, "btl_max": 20.0},
               "red": {"yield_below": 5.0, "capture_below": 40.0, "btl_above": 40.0}}

    def tier(y, c, b):
        if y is None and c is None:
            return "No evidence"
        if (y is not None and y < 5.0) or (c is not None and c < 40.0) or (b is not None and b > 40.0):
            return "Red"
        if (y is not None and y >= 20.0) and (c is None or c >= 70.0) and (b is None or b <= 20.0):
            return "Green"
        return "Amber"
    m.tier = tier
    return m


def themis_metrics():
    """Return (module with tier/BTL_LOW/TIERS, plain-words source)."""
    root = repo_root()
    cands = []
    if os.environ.get("THEMIS_METRICS"):
        cands.append(Path(os.environ["THEMIS_METRICS"]))
    if root:
        cands += [root / "themis" / "tuning" / "metrics.py", root / "themis" / "themis" / "tuning" / "metrics.py"]
    for p in cands:
        if p.exists():
            try:
                spec = importlib.util.spec_from_file_location("themis_tuning_metrics", p)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                if all(hasattr(mod, a) for a in ("tier", "BTL_LOW", "TIERS")):
                    return mod, f"THEMIS tier rules, read from {p.relative_to(root) if root else p}"
            except Exception:
                pass
    return _fallback_metrics(), "THEMIS not found in the repo: using a copy of the same tier rules"


# ------------------------------------------------------------------ AEGIS
def _aegis_workspace():
    root = repo_root()
    if not root or not (root / "aegis" / "workspace.py").exists() or not (root / "agentcore").is_dir():
        return None, "AEGIS not found in the repo"
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        from aegis.workspace import Workspace  # noqa: WPS433
        home = os.environ.get("AEGIS_HOME", str(root / "aegis_data"))
        return Workspace(home, str(root)), f"AEGIS queue at {Path(home).name}/"
    except Exception as exc:  # missing library such as pydantic, or a broken install
        return None, f"AEGIS found but could not start: {exc}"


def aegis_available() -> tuple[bool, str]:
    ws, msg = _aegis_workspace()
    return ws is not None, msg


def submit_item(kind: str, subject: str, title: str, payload: dict, maker: str, roles: list[str], outbox_name: str) -> dict:
    """Send any item to the AEGIS approval queue as pending. Never approves. Without AEGIS, saves it as JSON in
    governance_outbox/ so nothing is lost."""
    ws, msg = _aegis_workspace()
    if ws is None:
        out = Path(os.environ.get("SCENARIO_LAB_OUTBOX") or HERE / "governance_outbox")
        out.mkdir(parents=True, exist_ok=True)
        name = f"{outbox_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        (out / name).write_text(json.dumps(dict(kind=kind, subject=subject, title=title, required_roles=roles, payload=payload),
                                           indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        return dict(ok=True, where="outbox", id=name, message=f"{msg}. Saved it to {out.name}/{name}. Copy the repo's aegis and agentcore folders next to argus to use the queue.")
    item_id = ws.queue.submit(kind, subject, title, json.loads(json.dumps(payload, default=str)), maker=maker, required_roles=roles)
    who = " and the ".join(roles)
    return dict(ok=True, where="aegis", id=item_id,
                message=f"Sent to the AEGIS approval queue as {item_id}. It needs the {who} to sign in AEGIS.")


def submit_change(record: dict, title: str) -> dict:
    """Send a tested scenario to AEGIS for owner + reviewer sign-off. Never approves."""
    return submit_item("scenario_change", SUBJECT, title, record, MAKER, ["owner", "reviewer"],
                       outbox_name=f"{record['scenario_id']}_v{record['version']}")


def aegis_list(kind: str, subject: str) -> list[dict]:
    ws, _ = _aegis_workspace()
    if ws is None:
        return []
    return [dict(id=i["id"], title=i["title"], status=i["status"], created=i["created_at"],
                 signed=", ".join(f"{d['role']}: {d['decided_by']} ({d['decision']})" for d in i["decisions"]) or "none yet")
            for i in ws.queue.list(kind=kind, subject=subject)]


def aegis_items() -> list[dict]:
    ws, _ = _aegis_workspace()
    if ws is None:
        return []
    return [dict(id=i["id"], title=i["title"], status=i["status"], created=i["created_at"],
                 signed=", ".join(f"{d['role']}: {d['decided_by']} ({d['decision']})" for d in i["decisions"]) or "none yet",
                 version=i["payload"].get("version"), scenario=i["payload"].get("scenario_id"))
            for i in ws.queue.list(kind="scenario_change", subject=SUBJECT)]


def aegis_status_for(scenario_id: str, version) -> str | None:
    for i in reversed(aegis_items()):
        if i["scenario"] == scenario_id and str(i["version"]) == str(version):
            return i["status"]
    return None


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
