"""THEMIS Phase 1: load the synthetic data into PostgreSQL.

    python load/load_phase1.py                      # data/synthetic, settings in load/.env
    python load/load_phase1.py --data DIR

What it does, in one transaction:
  1. refuses unless DB_NAME contains "themis" (it never touches ARGUS tables);
  2. checks every data file against manifest.json (sha256), so what is loaded
     is exactly what the generator wrote;
  3. creates the tables (sql/schema_phase1.sql, safe to re-run);
  4. empties the THEMIS tables and loads config + data with COPY;
  5. records the load in load_runs, runs the Phase 1 checks, and commits
     only if no check fails.

Synthetic data only.
"""
from __future__ import annotations

import argparse
import csv
import getpass
import hashlib
import io
import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "checks"))

TABLES_IN_ORDER = [  # (table, file, folder)
    ("segments", "segments.csv", "config"),
    ("typologies", None, "config"),
    ("typology_behaviours", "typology_taxonomy.csv", "config"),
    ("scenarios", "rulebook_v1.csv", "config"),
    ("accounts", "accounts.csv", "data"),
    ("transactions", "transactions.csv", "data"),
    ("labels", "labels.csv", "data"),
    ("label_txns", "label_txns.csv", "data"),
    ("report_periods", "report_periods.csv", "data"),
]


def read_env(path: Path = ROOT / "load" / ".env"):
    env = dict(os.environ)
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip())
    return env


def connect(env):
    import psycopg2
    name = env.get("DB_NAME", "")
    if "themis" not in name.lower():
        sys.exit(f"DB_NAME is '{name}'. Use a database whose name contains 'themis' (see PHASE1_RUNBOOK.md, step 2).")
    return psycopg2.connect(host=env.get("DB_HOST", "localhost"), port=env.get("DB_PORT", "5432"),
                            dbname=name, user=env.get("DB_USER"), password=env.get("DB_PASSWORD"))


def sha256(p: Path):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def copy_csv(cur, table, text: str):
    header = next(csv.reader(io.StringIO(text)))
    cols = ", ".join(header)
    cur.copy_expert(f"COPY {table} ({cols}) FROM STDIN WITH (FORMAT csv, HEADER true, NULL '')", io.StringIO(text))


def typologies_csv(taxonomy_text: str):
    rows = list(csv.DictReader(io.StringIO(taxonomy_text)))
    seen = {}
    for r in rows:
        seen.setdefault(r["typology_code"], r["typology_name"])
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["typology_code", "typology_name"])
    w.writerows(seen.items())
    beh = io.StringIO()
    w = csv.writer(beh, lineterminator="\n")
    w.writerow(["behaviour_code", "typology_code", "behaviour_name"])
    w.writerows((r["behaviour_code"], r["typology_code"], r["behaviour_name"]) for r in rows)
    return buf.getvalue(), beh.getvalue()


def load(data_dir: Path, conn, run_by: str):
    from check_phase1_db import print_checks, run_checks
    manifest = json.loads((data_dir / "manifest.json").read_text(encoding="utf-8"))
    for name, digest in manifest["sha256"].items():
        if sha256(data_dir / name) != digest:
            sys.exit(f"{name} does not match manifest.json. Re-run the generator; do not edit data files by hand.")
    for name, digest in manifest["config_sha256"].items():
        if sha256(ROOT / "config" / name) != digest:
            sys.exit(f"config/{name} changed after the data was generated. Re-run the generator first.")

    cur = conn.cursor()
    cur.execute((ROOT / "sql" / "schema_phase1.sql").read_text(encoding="utf-8"))
    # CASCADE: a reload also clears later-phase results built on the old data (engine runs and
    # measures from Phase 2, ATLAS tables), because they no longer describe the data in the database.
    cur.execute("TRUNCATE alerts, label_txns, labels, transactions, accounts, scenarios, "
                "typology_behaviours, typologies, segments, report_periods RESTART IDENTITY CASCADE")
    typ, beh = typologies_csv((ROOT / "config" / "typology_taxonomy.csv").read_text(encoding="utf-8"))
    for table, file, folder in TABLES_IN_ORDER:
        if table == "typologies":
            text = typ
        elif table == "typology_behaviours":
            text = beh
        else:
            base = ROOT / "config" if folder == "config" else data_dir
            text = (base / file).read_text(encoding="utf-8")
        copy_csv(cur, table, text)
        print(f"  loaded {table}")

    print("\nPhase 1 checks:")
    results = run_checks(conn, manifest)
    fails = print_checks(results)
    run_id = "LOAD_" + datetime.now().strftime("%Y%m%d%H%M%S")
    cur.execute("INSERT INTO load_runs (run_id, loaded_by, seed, files_json, rows_json, checks_json) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                (run_id, run_by, manifest["seed"], json.dumps({**manifest["sha256"], **manifest["config_sha256"]}),
                 json.dumps(manifest["rows"]), json.dumps(results)))
    if fails:
        conn.rollback()
        sys.exit("Load rolled back because a check failed. Nothing was changed.")
    conn.commit()
    print(f"\nCommitted as {run_id}, loaded by {run_by}. Synthetic data only.")
    return run_id, results


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(ROOT / "data" / "synthetic"))
    args = ap.parse_args()
    env = read_env()
    run_by = env.get("THEMIS_ANALYST_ID") or getpass.getuser()
    conn = connect(env)
    load(Path(args.data), conn, run_by)


if __name__ == "__main__":
    main()
