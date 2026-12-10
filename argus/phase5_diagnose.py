"""Read-only diagnosis: which batch carries the data rows? Prints counts only (no secrets)."""
import os
from pathlib import Path
import psycopg2
from dotenv import dotenv_values

env = dotenv_values(Path(__file__).resolve().parent / "reporting" / ".env")
conn = psycopg2.connect(host=env["DB_HOST"], port=env["DB_PORT"], dbname=env["DB_NAME"],
                        user=env["DB_USER"], password=env["DB_PASSWORD"])
cur = conn.cursor()

def show(title, sql):
    cur.execute(sql)
    cols = [c[0] for c in cur.description]
    print(f"\n-- {title}")
    print(" | ".join(cols))
    for r in cur.fetchall():
        print(" | ".join("" if v is None else str(v) for v in r))

show("batches", "SELECT batch_id, loaded_at::timestamp(0), row_count, dq_score, checker_status FROM ingestion_batches ORDER BY loaded_at")
show("hops per batch", "SELECT batch_id, count(*) AS hops FROM complaint_hops GROUP BY 1 ORDER BY 1")
show("complaints per batch", "SELECT batch_id, count(*) AS complaints FROM complaints GROUP BY 1 ORDER BY 1")
show("accounts first seen per batch", "SELECT first_seen_batch_id AS batch_id, count(*) AS accounts FROM accounts GROUP BY 1 ORDER BY 1")
show("runs", "SELECT run_id, method_version, accounts_scored, hubs_identified, batches_included FROM run_manifest ORDER BY run_id")
show("audit_log", "SELECT log_id, event_type, batch_id, hash_version, event_timestamp::timestamp(0) FROM audit_log ORDER BY log_id")
conn.close()
