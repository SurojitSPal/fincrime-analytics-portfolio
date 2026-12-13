"""Change register and rulebook versions (Phase 7).

Version 1 is the baseline rulebook. A new version is made ONLY from a
rulebook_change item that the approval queue shows as fully approved
(maker-checker, plus the committee chair for a material change). Every
version stores the whole rulebook as canonical JSON with its SHA-256, so:
  * any version can be shown, diffed or replayed;
  * a rollback makes a new version whose rulebook is byte-for-byte the
    version before the change (same SHA-256), and records who did it and why.
Nothing in this file lets an agent change the rulebook: apply() refuses any
item that is not approved, and rollback() needs a named person with the role.
Synthetic data only.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager

import numpy as np
import pandas as pd

from . import _core  # noqa: F401
from agentcore.audit import sha256_text, utc_now

ALL_SEGMENTS = ["RET", "SME", "HRO", "NTB"]
ROLLBACK_ROLES = ("tm_scenario_owner", "committee_chair")


class RegisterError(Exception):
    pass


def _canon(rb: pd.DataFrame) -> str:
    rows = []
    for _, r in rb.sort_values("scenario_id").iterrows():
        d = {}
        for k, v in r.items():
            if isinstance(v, (np.integer,)):
                v = int(v)
            elif isinstance(v, (np.floating, float)):
                v = None if np.isnan(v) else float(v)
            d[k] = v
        rows.append(d)
    return json.dumps(rows, sort_keys=True, separators=(",", ":"))


def scope_after(old_scope: str, exclude: list[str]) -> str:
    segs = ALL_SEGMENTS if old_scope == "ALL" else old_scope.split(";")
    keep = [s for s in segs if s not in exclude]
    if not keep:
        raise RegisterError("a scope change may not remove every segment (that is a retirement)")
    return ";".join(keep)


def apply_spec(rb: pd.DataFrame, spec: dict) -> pd.DataFrame:
    """spec: scenario_id plus any of threshold, segment_thresholds, exclude_segments."""
    rb = rb.copy()
    if "segment_thresholds" not in rb.columns:
        rb["segment_thresholds"] = None
    rb["segment_thresholds"] = rb["segment_thresholds"].astype(object)
    i = rb.index[rb["scenario_id"] == spec["scenario_id"]]
    if len(i) != 1:
        raise RegisterError(f"no scenario {spec['scenario_id']}")
    i = i[0]
    if spec.get("threshold") is not None:
        rb.loc[i, rb.loc[i, "primary_param"]] = float(spec["threshold"])
    if spec.get("segment_thresholds"):
        cur = rb.loc[i, "segment_thresholds"]
        cur = json.loads(cur) if isinstance(cur, str) and cur else {}
        cur.update({k: float(v) for k, v in spec["segment_thresholds"].items()})
        rb.loc[i, "segment_thresholds"] = json.dumps(cur, sort_keys=True)
    if spec.get("exclude_segments"):
        rb.loc[i, "segment_scope"] = scope_after(str(rb.loc[i, "segment_scope"]), spec["exclude_segments"])
    return rb


class Register:
    def __init__(self, path: str, audit, roster):
        self.path, self.audit, self.roster = path, audit, roster
        with self._c() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS versions (
                version INTEGER PRIMARY KEY, parent INTEGER, created_at TEXT, created_by TEXT,
                kind TEXT, reason TEXT, approval_id TEXT, rulebook_json TEXT, sha256 TEXT);
            CREATE TABLE IF NOT EXISTS changes (
                approval_id TEXT PRIMARY KEY, version INTEGER, scenario_id TEXT, spec_json TEXT, applied_at TEXT);
            """)

    @contextmanager
    def _c(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()

    # ------------------------------------------------------------ versions
    def init_baseline(self, rb: pd.DataFrame, by: str = "system") -> int:
        with self._c() as c:
            if c.execute("SELECT count(*) FROM versions").fetchone()[0]:
                return self.current_version()
        self._add(rb, None, by, "baseline", "baseline rulebook v1", None)
        return 1

    def _add(self, rb, parent, by, kind, reason, approval_id) -> int:
        js = _canon(rb)
        with self._c() as c:
            v = (c.execute("SELECT coalesce(max(version), 0) FROM versions").fetchone()[0]) + 1
            c.execute("INSERT INTO versions VALUES (?,?,?,?,?,?,?,?,?)",
                      (v, parent, utc_now(), by, kind, reason, approval_id, js, sha256_text(js)))
        self.audit.append(by if by.startswith(("person:", "system")) else f"person:{by}", "register_version",
                          {"version": v, "parent": parent, "kind": kind, "reason": reason,
                           "approval_id": approval_id, "sha256": sha256_text(js)})
        return v

    def current_version(self) -> int:
        with self._c() as c:
            v = c.execute("SELECT max(version) FROM versions").fetchone()[0]
        if v is None:
            raise RegisterError("register is empty: run init_baseline first")
        return v

    def row(self, version: int) -> dict:
        with self._c() as c:
            r = c.execute("SELECT * FROM versions WHERE version=?", (version,)).fetchone()
        if r is None:
            raise RegisterError(f"no version {version}")
        return dict(r)

    def rulebook(self, version: int | None = None) -> pd.DataFrame:
        r = self.row(version or self.current_version())
        if sha256_text(r["rulebook_json"]) != r["sha256"]:
            raise RegisterError(f"version {r['version']} was edited after it was stored")
        return pd.DataFrame(json.loads(r["rulebook_json"]))

    def state(self) -> dict:
        v = self.current_version()
        rb, row = self.rulebook(v), self.row(v)
        sc = []
        for _, r in rb.iterrows():
            st = r.get("segment_thresholds")
            sc.append(dict(scenario_id=r["scenario_id"], primary_param=r["primary_param"],
                           threshold=float(r[r["primary_param"]]), segment_scope=r["segment_scope"],
                           segment_thresholds=json.loads(st) if isinstance(st, str) and st else {}))
        return {"version": v, "sha256": row["sha256"], "kind": row["kind"], "scenarios": sc}

    def history(self) -> list[dict]:
        with self._c() as c:
            rows = c.execute("SELECT version, parent, created_at, created_by, kind, reason, approval_id, sha256 "
                             "FROM versions ORDER BY version").fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------ changes
    def apply(self, queue, item_id: str, by: str) -> int:
        """Make the next version from a fully approved rulebook_change item."""
        item = queue.get(item_id)
        if item is None or item["kind"] != "rulebook_change":
            raise RegisterError("only a rulebook_change item can change the rulebook")
        if item["status"] != "approved":
            raise RegisterError(f"item {item_id} is {item['status']}, not approved")
        with self._c() as c:
            if c.execute("SELECT 1 FROM changes WHERE approval_id=?", (item_id,)).fetchone():
                raise RegisterError(f"item {item_id} is already applied")
        p = item["payload"]
        cur = self.current_version()
        if p["base_version"] != cur:
            raise RegisterError(f"item {item_id} was drafted on version {p['base_version']}; the rulebook is now "
                                f"version {cur}. Re-run the cycle so the change is re-validated.")
        rb = apply_spec(self.rulebook(cur), p["spec"])
        v = self._add(rb, cur, by, "change", f"{p['proposal_id']} {p['scenario_id']}: {p['summary']}", item_id)
        with self._c() as c:
            c.execute("INSERT INTO changes VALUES (?,?,?,?,?)",
                      (item_id, v, p["scenario_id"], json.dumps(p["spec"], sort_keys=True), utc_now()))
        return v

    def rollback(self, person: str, role: str, reason: str) -> int:
        """Restore the version before the latest change, as a new version (one step)."""
        if person not in self.roster.people or role not in self.roster.roles_of(person):
            raise RegisterError(f"{person} does not hold the role {role}")
        if role not in ROLLBACK_ROLES:
            raise RegisterError(f"role {role} may not roll back the rulebook")
        if not reason.strip():
            raise RegisterError("a rollback needs a reason")
        cur = self.row(self.current_version())
        if cur["parent"] is None:
            raise RegisterError("nothing to roll back: this is the baseline")
        target = self.row(cur["parent"])
        rb = pd.DataFrame(json.loads(target["rulebook_json"]))
        v = self._add(rb, cur["version"], person, "rollback",
                      f"rollback of version {cur['version']} to version {target['version']}: {reason}", None)
        if self.row(v)["sha256"] != target["sha256"]:   # pragma: no cover  (would mean _canon is not stable)
            raise RegisterError("rollback did not restore the exact prior rulebook")
        return v
