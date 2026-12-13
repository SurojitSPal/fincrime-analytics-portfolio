"""Decide ATLAS proposals (maker-checker). Only named people on the roster.

    python -m atlas.approve list
    python -m atlas.approve show  IMP-1234abcd
    python -m atlas.approve decide IMP-1234abcd --person "R Mehta (fictional)" --role tm_data_owner --decision approve --note "..."
    python -m atlas.approve verify          # check the audit chain
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import _core  # noqa: F401
from agentcore.approvals import ApprovalError, ApprovalQueue, Roster
from agentcore.audit import AuditTrail

HERE = Path(__file__).resolve().parent


def open_queue(out: Path):
    audit = AuditTrail(str(out / "audit.jsonl"))
    return ApprovalQueue(str(out / "approvals.sqlite"), audit, Roster.from_file(str(HERE / "config" / "roster.json"))), audit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["list", "show", "decide", "verify"])
    ap.add_argument("item", nargs="?")
    ap.add_argument("--out", default=str(HERE.parent / "reports" / "atlas"))
    ap.add_argument("--person")
    ap.add_argument("--role")
    ap.add_argument("--decision", choices=["approve", "reject"])
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    q, audit = open_queue(Path(a.out))
    if a.action == "list":
        for it in q.list():
            signed = ", ".join(f"{d['role']}={d['decision']}" for d in it["decisions"]) or "-"
            print(f"{it['id']:14s} {it['status']:9s} {it['title']}  needs: {', '.join(it['required_roles'])}  signed: {signed}")
    elif a.action == "show":
        print(json.dumps(q.get(a.item), indent=2))
    elif a.action == "decide":
        try:
            it = q.decide(a.item, a.person, a.role, a.decision, a.note)
            print(f"{it['id']} is now {it['status']}")
        except ApprovalError as e:
            raise SystemExit(str(e))
    else:
        print(json.dumps(audit.verify(), indent=2))


if __name__ == "__main__":
    main()
