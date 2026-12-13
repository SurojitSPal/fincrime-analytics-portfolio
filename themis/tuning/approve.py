"""Decide THEMIS items and keep the rulebook register (command line).

    python -m tuning.approve list [--status pending]
    python -m tuning.approve show ITEM
    python -m tuning.approve decide ITEM --person "Surojit S Pal" --role tm_scenario_owner --decision approve --note "..."
    python -m tuning.approve apply ITEM --by "Surojit S Pal"       # approved rulebook_change -> new version
    python -m tuning.approve verify ITEM                           # re-run the engine on the new version
    python -m tuning.approve rollback --person "Surojit S Pal" --role tm_scenario_owner --reason "..."
    python -m tuning.approve history
    python -m tuning.approve audit                                 # check the hash-chained audit trail

Rules the queue and the register enforce (not this script):
  * the maker (an agent) cannot approve; each required role signs once; one
    person cannot sign twice on one item; a changed payload cannot be signed;
  * a change applies only when every required role has approved, only once,
    and only on the rulebook version it was drafted on;
  * a rollback restores the exact previous rulebook (same SHA-256) as a new version.
Synthetic data only.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import _core  # noqa: F401
from . import metrics as M
from .data import PERIODS, ThemisData
from .run_themis import ROOT, open_stores


def verify_change(data_dir: Path, register, queue, item_id: str) -> dict:
    """Recompute the changed scenario on the new version with the engine and compare to the
    figures the proposal was approved on (tuning months)."""
    item = queue.get(item_id)
    p = item["payload"]
    with register._c() as c:
        row = c.execute("SELECT version FROM changes WHERE approval_id=?", (item_id,)).fetchone()
    if row is None:
        raise SystemExit(f"{item_id} has not been applied")
    v = row[0]
    d = ThemisData(data_dir, rulebook=register.rulebook(v))
    m = d.measures("tuning")
    got = M.score(m[m["scenario_id"] == p["scenario_id"]], d.labels, p["scenario_id"], period=PERIODS["tuning"])
    exp = p.get("expected_tuning_after") or {}
    diffs = {k: (exp[k], got[k]) for k in exp if got.get(k) != exp[k]}
    return {"item": item_id, "version": v, "scenario_id": p["scenario_id"], "matches_approved_figures": not diffs,
            "differences": diffs, "engine_on_new_version": got}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(ROOT / "reports" / "themis"))
    ap.add_argument("--data", default=str(ROOT / "data" / "synthetic"))
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("list"); s.add_argument("--status")
    s = sp.add_parser("show"); s.add_argument("item")
    s = sp.add_parser("decide"); s.add_argument("item"); s.add_argument("--person", dest="person", required=True)
    s.add_argument("--role", required=True); s.add_argument("--decision", choices=["approve", "reject"], required=True)
    s.add_argument("--note", default="")
    s = sp.add_parser("apply"); s.add_argument("item"); s.add_argument("--by", required=True)
    s = sp.add_parser("verify"); s.add_argument("item")
    s = sp.add_parser("rollback"); s.add_argument("--person", dest="person", required=True)
    s.add_argument("--role", required=True); s.add_argument("--reason", required=True)
    sp.add_parser("history")
    sp.add_parser("audit")
    a = ap.parse_args()
    _, queue, register = open_stores(Path(a.out))   # _ is the audit trail
    if a.cmd == "list":
        for it in queue.list(status=a.status):
            print(f"{it['id']:14s} {it['kind']:16s} {it['status']:9s} needs {','.join(it['required_roles']):55s} {it['title']}")
    elif a.cmd == "show":
        print(json.dumps(queue.get(a.item), indent=1, default=str))
    elif a.cmd == "decide":
        print(json.dumps(queue.decide(a.item, a.person, a.role, a.decision, a.note), indent=1, default=str))
    elif a.cmd == "apply":
        v = register.apply(queue, a.item, a.by)
        print(f"Rulebook v{v} is now in force (from {a.item}). Run 'verify {a.item}' to recompute it with the engine.")
    elif a.cmd == "verify":
        print(json.dumps(verify_change(Path(a.data), register, queue, a.item), indent=1))
    elif a.cmd == "rollback":
        v = register.rollback(a.person, a.role, a.reason)
        print(f"Rolled back: v{v} restores the previous rulebook (sha {register.row(v)['sha256'][:16]}).")
    elif a.cmd == "audit":
        print(json.dumps(_.verify(), indent=1))
    elif a.cmd == "history":
        for h in register.history():
            print(f"v{h['version']:<3} parent {str(h['parent']):4s} {h['kind']:8s} {h['created_by']:24s} "
                  f"{h['sha256'][:12]}  {h['reason']}")


if __name__ == "__main__":
    main()
