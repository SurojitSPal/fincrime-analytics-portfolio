"""Load one ATLAS run's results into the THEMIS PostgreSQL database.

    python -m atlas.load_atlas                 # reports/atlas, settings in load/.env

Uses the Phase 1 connection rules (refuses a database whose name does not
contain "themis"). Checks the audit chain first and refuses a broken one.
Loads in one transaction; a re-load of the same run replaces it.
Synthetic data only.
"""
from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path

import pandas as pd

from . import _core  # noqa: F401
from agentcore.audit import AuditTrail

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "load"))
from load_phase1 import connect, read_env  # noqa: E402


def _rows(df, cols):
    df = df[cols].astype(object).where(pd.notna(df[cols]), None)
    return [tuple(r) for r in df.itertuples(index=False)]


def load(out: Path, conn, run_by: str) -> str:
    v = AuditTrail(str(out / "audit.jsonl")).verify()
    if not v["ok"]:
        raise SystemExit("Audit trail is broken; not loading: " + "; ".join(v["problems"][:3]))
    run = json.loads((out / "proposals.json").read_text())
    run_id = run["run_id"]
    backend = ",".join(sorted({p["backend"] for p in run["proposals"]}))
    cde = pd.read_csv(HERE / "config" / "critical_data_elements.csv")
    res = pd.read_csv(out / "dq_results.csv")
    imp = pd.read_csv(out / "impact.csv")
    tix = pd.read_csv(out / "tickets.csv")
    with conn, conn.cursor() as cur:
        cur.execute((ROOT / "sql" / "schema_atlas.sql").read_text())
        for r in _rows(cde, list(cde.columns)):
            cur.execute("INSERT INTO atlas_cdes VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (cde_id) DO UPDATE SET "
                        "table_name=EXCLUDED.table_name, field=EXCLUDED.field, dimension=EXCLUDED.dimension, "
                        "rule=EXCLUDED.rule, threshold_pct=EXCLUDED.threshold_pct, owner_role=EXCLUDED.owner_role, "
                        "why_critical=EXCLUDED.why_critical", r)
        cur.execute("DELETE FROM atlas_runs WHERE run_id=%s", (run_id,))
        cur.execute("INSERT INTO atlas_runs (run_id, loaded_by, backend, audit_head_hash, audit_entries) "
                    "VALUES (%s,%s,%s,%s,%s)", (run_id, run_by, backend, v["head"], v["entries"]))
        res["worst_day"] = res["worst_day"].where(res["worst_day"].notna(), None)
        cur.executemany("INSERT INTO atlas_dq_results VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        [(run_id, *r) for r in _rows(res, ["cde_id", "measured_pct", "worst_day_pct", "worst_day",
                                                         "threshold_pct", "failing", "population", "status"])])
        cur.executemany("INSERT INTO atlas_impact VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        [(run_id, *r) for r in _rows(imp, ["finding_id", "cde_id", "scenario_id", "alerts_before",
                                                         "alerts_after", "lost", "gained", "hidden_planted",
                                                         "hidden_accounts"])])
        cur.executemany("INSERT INTO atlas_tickets VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        [(run_id, *r) for r in _rows(tix, ["ticket_id", "finding_id", "cde_id", "severity", "owner_role",
                                                         "title", "proposed_fix", "control", "lookback", "status"])])
    return run_id


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "reports" / "atlas"))
    a = ap.parse_args()
    env = read_env()
    conn = connect(env)
    run_id = load(Path(a.out), conn, env.get("THEMIS_ANALYST_ID") or getpass.getuser())
    print(f"Loaded ATLAS run {run_id}.")


if __name__ == "__main__":
    main()
