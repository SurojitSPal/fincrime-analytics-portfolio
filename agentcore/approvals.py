"""Approval queue with maker-checker, stored in SQLite.

An agent can only *submit* a proposal. Only a person on the roster can decide
it, and only for a role they hold. Rules enforced here, not in any agent:

  * the decider must be a named human on the roster (agents are refused);
  * the decider must not be the maker;
  * each required role is signed by a different person (independence);
  * the payload is re-hashed at every decision, so an edit made after
    submission is caught and the item cannot be approved;
  * one rejection rejects the item; it is approved only when every required
    role has approved.

Every submission and decision is also written to the audit trail.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass

from .audit import AuditTrail, canonical, sha256_obj, utc_now

SCHEMA = """
CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    subject TEXT NOT NULL,
    title TEXT NOT NULL,
    payload TEXT NOT NULL,
    payload_sha256 TEXT NOT NULL,
    maker TEXT NOT NULL,
    run_id TEXT,
    required_roles TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    closed_at TEXT
);
CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    approval_id TEXT NOT NULL REFERENCES approvals(id),
    decided_by TEXT NOT NULL,
    role TEXT NOT NULL,
    decision TEXT NOT NULL,
    note TEXT,
    ts TEXT NOT NULL
);
"""


class ApprovalError(Exception):
    pass


@dataclass
class Person:
    name: str
    roles: list[str]


class Roster:
    """The people allowed to decide. Loaded from a JSON list of {name, roles}."""

    def __init__(self, people: list[dict]):
        self.people = {p["name"]: Person(p["name"], list(p["roles"])) for p in people}

    @classmethod
    def from_file(cls, path: str) -> "Roster":
        with open(path, encoding="utf-8") as fh:
            return cls(json.load(fh)["people"])

    def roles_of(self, name: str) -> list[str]:
        p = self.people.get(name)
        return p.roles if p else []


class ApprovalQueue:
    def __init__(self, db_path: str, audit: AuditTrail, roster: Roster):
        self.db_path = db_path
        self.audit = audit
        self.roster = roster
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        # Commit (or roll back) and always close: an open handle keeps the
        # file locked on Windows, so its folder could not be deleted.
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # ------------------------------------------------------------- submit
    def submit(self, kind: str, subject: str, title: str, payload: dict, maker: str,
               required_roles: list[str], run_id: str | None = None, supersede: bool = False) -> str:
        if not required_roles:
            raise ApprovalError("Every proposal needs at least one human role to approve it.")
        if len(set(required_roles)) != len(required_roles):
            raise ApprovalError("A role is listed twice.")
        item_id = f"{kind[:3].upper()}-{uuid.uuid4().hex[:8]}"
        digest = sha256_obj(payload)
        with self._conn() as c:
            c.execute(
                "INSERT INTO approvals VALUES (?,?,?,?,?,?,?,?,?,?,?,NULL)",
                (item_id, kind, subject, title, canonical(payload), digest, maker, run_id,
                 json.dumps(required_roles), "pending", utc_now()),
            )
        self.audit.append(maker, "approval_submitted",
                          {"id": item_id, "kind": kind, "subject": subject, "title": title,
                           "payload_sha256": digest, "required_roles": required_roles}, run_id)
        if supersede:
            self.supersede_older(item_id, kind, subject, maker, run_id)
        return item_id

    def supersede_older(self, new_id: str, kind: str, subject: str, maker: str, run_id: str | None) -> None:
        """Close an earlier run's unsigned proposal of the same kind, from the same maker, once a newer one
        replaces it. This is not a decision: nobody approved or rejected it, and the audit trail says so.
        A proposal that any person has already signed or rejected is never touched."""
        now = utc_now()
        with self._conn() as c:
            rows = c.execute(
                "SELECT a.id FROM approvals a WHERE a.kind=? AND a.subject=? AND a.maker=? AND a.status='pending' "
                "AND a.id<>? AND COALESCE(a.run_id,'')<>COALESCE(?,'') "
                "AND NOT EXISTS (SELECT 1 FROM decisions d WHERE d.approval_id=a.id)",
                (kind, subject, maker, new_id, run_id)).fetchall()
            old_ids = [r["id"] for r in rows]
            for oid in old_ids:
                c.execute("UPDATE approvals SET status='superseded', closed_at=? WHERE id=?", (now, oid))
        for oid in old_ids:
            self.audit.append(maker, "approval_superseded", {"id": oid, "replaced_by": new_id, "kind": kind,
                                                             "subject": subject}, run_id)

    # ------------------------------------------------------------- decide
    def decide(self, item_id: str, person: str, role: str, decision: str, note: str = "") -> dict:
        decision = decision.lower()
        if decision not in ("approve", "reject"):
            raise ApprovalError("Decision must be approve or reject.")
        if person.startswith("agent:") or person not in self.roster.people:
            self._refuse(item_id, person, role, "not a named person on the roster")
        if role not in self.roster.roles_of(person):
            self._refuse(item_id, person, role, f"{person} does not hold the role {role}")
        item = self.get(item_id)
        if item is None:
            raise ApprovalError(f"No item {item_id}.")
        if item["status"] != "pending":
            self._refuse(item_id, person, role, f"item is already {item['status']}")
        if person == item["maker"]:
            self._refuse(item_id, person, role, "the maker cannot check their own work")
        if role not in item["required_roles"]:
            self._refuse(item_id, person, role, f"role {role} is not asked to sign this item")
        if sha256_obj(item["payload"]) != item["payload_sha256"]:
            self._refuse(item_id, person, role, "payload changed after submission")
        signed = {d["role"]: d["decided_by"] for d in item["decisions"] if d["decision"] == "approve"}
        if role in signed:
            self._refuse(item_id, person, role, f"role {role} has already signed")
        if person in signed.values():
            self._refuse(item_id, person, role, "one person cannot sign for two roles")

        now = utc_now()
        with self._conn() as c:
            c.execute("INSERT INTO decisions (approval_id, decided_by, role, decision, note, ts) VALUES (?,?,?,?,?,?)",
                      (item_id, person, role, decision, note, now))
            status = "pending"
            if decision == "reject":
                status = "rejected"
            elif set(item["required_roles"]) <= set(signed) | {role}:
                status = "approved"
            if status != "pending":
                c.execute("UPDATE approvals SET status=?, closed_at=? WHERE id=?", (status, now, item_id))
        self.audit.append(f"person:{person}", "approval_decided",
                          {"id": item_id, "role": role, "decision": decision, "note": note,
                           "status_after": status, "payload_sha256": item["payload_sha256"]}, item["run_id"])
        return self.get(item_id)

    def _refuse(self, item_id, person, role, reason):
        self.audit.append(f"person:{person}" if not person.startswith("agent:") else person,
                          "approval_refused", {"id": item_id, "role": role, "reason": reason})
        raise ApprovalError(f"Refused: {reason}.")

    # --------------------------------------------------------------- read
    def get(self, item_id: str) -> dict | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM approvals WHERE id=?", (item_id,)).fetchone()
            if row is None:
                return None
            decs = c.execute("SELECT decided_by, role, decision, note, ts FROM decisions WHERE approval_id=? ORDER BY id",
                             (item_id,)).fetchall()
        item = dict(row)
        item["payload"] = json.loads(item["payload"])
        item["required_roles"] = json.loads(item["required_roles"])
        item["decisions"] = [dict(d) for d in decs]
        return item

    def list(self, status: str | None = None, kind: str | None = None, subject: str | None = None) -> list[dict]:
        q, args = "SELECT id FROM approvals WHERE 1=1", []
        for col, val in (("status", status), ("kind", kind), ("subject", subject)):
            if val:
                q += f" AND {col}=?"
                args.append(val)
        q += " ORDER BY created_at, rowid"
        with self._conn() as c:
            ids = [r["id"] for r in c.execute(q, args).fetchall()]
        return [self.get(i) for i in ids]

    def latest_approved(self, kind: str, subject: str) -> dict | None:
        items = self.list(status="approved", kind=kind, subject=subject)
        return items[-1] if items else None

    def latest(self, kind: str, subject: str) -> dict | None:
        items = self.list(kind=kind, subject=subject)
        return items[-1] if items else None

    def tamper_for_test(self, item_id: str, new_payload: dict) -> None:
        """Test helper only: overwrite a payload without updating its hash."""
        with self._conn() as c:
            c.execute("UPDATE approvals SET payload=? WHERE id=?", (canonical(new_payload), item_id))
