"""Scenario version history (a simple model-change log).

Every saved version keeps: the full rule settings, who saved it and why, the
test data it was tested on (settings and seed, so the test can be repeated
exactly), the results, and a fingerprint (SHA-256) of the settings so any later
edit to the file is visible. Status is one of Draft, Proposed or Retired.
Approval is not recorded here: it happens in AEGIS (owner + reviewer).

Stored in versions/versions.json beside this file.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import integrations as I

STORE = Path(__file__).resolve().parent / "versions" / "versions.json"


def _store(path=None) -> Path:
    """SCENARIO_LAB_VERSIONS (a file path) moves the store, e.g. for tests."""
    return Path(path or os.environ.get("SCENARIO_LAB_VERSIONS") or STORE)
STATUSES = ["Draft", "Proposed", "Retired"]


def _fp(setting: dict) -> str:
    core = {"params": setting["params"], "overrides": setting["overrides"], "population": sorted(setting["population"])}
    return hashlib.sha256(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()


def load(path: Path | None = None) -> list[dict]:
    path = _store(path)
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _write(items, path: Path | None = None):
    path = _store(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


def for_scenario(sid: str, path: Path | None = None) -> list[dict]:
    return [v for v in load(path) if v["scenario_id"] == sid]


def next_version(sid: str, path: Path | None = None) -> int:
    return max([v["version"] for v in for_scenario(sid, path)] + [0]) + 1


def save(sid: str, setting: dict, summary: dict, data_settings: dict, author: str, reason: str,
         status: str = "Draft", path: Path | None = None) -> dict:
    items = load(path)
    prev = [v for v in items if v["scenario_id"] == sid]
    entry = dict(scenario_id=sid, version=next_version(sid, path), saved_at=I.now_utc(), author=author, reason=reason,
                 status=status if status in STATUSES else "Draft",
                 settings={"params": setting["params"], "overrides": setting["overrides"], "population": setting["population"]},
                 fingerprint=_fp(setting), data=data_settings, results=summary,
                 changed_from=prev[-1]["version"] if prev else None,
                 changes=diff(prev[-1]["settings"], setting) if prev else [])
    items.append(entry)
    _write(items, path)
    return entry


def set_status(sid: str, version: int, status: str, path: Path | None = None) -> None:
    items = load(path)
    for v in items:
        if v["scenario_id"] == sid and v["version"] == version:
            v["status"] = status
    _write(items, path)


def diff(old: dict, new: dict) -> list[str]:
    """Plain list of what changed between two settings."""
    out = []
    op, np_ = old.get("params", {}), new.get("params", {})
    for k in sorted(set(op) | set(np_)):
        if str(op.get(k)) != str(np_.get(k)):
            out.append(f"{k}: {op.get(k)} -> {np_.get(k)}")
    oo, no = old.get("overrides", {}), new.get("overrides", {})
    for k in sorted(set(oo) | set(no)):
        for seg in sorted(set(oo.get(k, {})) | set(no.get(k, {}))):
            a, b = oo.get(k, {}).get(seg), no.get(k, {}).get(seg)
            if str(a) != str(b):
                out.append(f"{k} [{seg}]: {a} -> {b}")
    if sorted(old.get("population", [])) != sorted(new.get("population", [])):
        out.append(f"population: {';'.join(old.get('population', []))} -> {';'.join(new.get('population', []))}")
    return out


def verify(path: Path | None = None) -> list[str]:
    """Versions whose stored settings no longer match their fingerprint (edited after saving)."""
    bad = []
    for v in load(path):
        if _fp(v["settings"]) != v["fingerprint"]:
            bad.append(f"{v['scenario_id']} v{v['version']}")
    return bad
