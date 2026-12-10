"""ARGUS hash-chained audit log: ONE place for writing and verifying.

Why one module: the hash recipe must live in exactly one place. If the loader
hashed one way and the verifier another, a perfectly honest chain would look
tampered. Every writer (loader, scorer, reviewer, reporter) calls append_event();
every checker (CLI, app, report generator) calls verify_chain().

How the chain works
-------------------
Every row stores prev_hash (the previous row's this_hash) and this_hash
(SHA-256 over prev_hash + the row's own fields). Change any old row and its
this_hash no longer recomputes; delete a middle row and the next row's prev_hash
no longer matches. This is TAMPER-EVIDENT, not tamper-proof:
  * someone with write access to every row could recompute the whole chain;
  * deleting the NEWEST rows leaves a shorter but still-valid chain.
The defence against both is an external anchor: the head hash is printed by
verification and written into every generated report, so it exists outside the
database too.

Two hash recipes (hash_version column)
--------------------------------------
v1 (Phase 2 rows): sha256(prev_hash + batch_id + event_type + row_count + isoformat(ts))
   with row_count read from ingestion_batches. Kept exactly as it was so old rows
   still verify. Never used for new rows.
v2 (Phase 5 rows): sha256 over unit-separator-joined fields, all stored in the
   audit_log row itself (self-contained), so a report or approval event, which has
   no batch row_count, can be chained too.

Synthetic data only. ASCII output only (Windows console friendly).
"""

import hashlib
import os
import sys
from datetime import datetime

GENESIS_HASH = "0" * 64
CURRENT_HASH_VERSION = 2
CHAIN_LOCK_KEY = 5150001  # arbitrary constant: all writers take the same advisory lock
SEP = "\x1f"              # ASCII unit separator: cannot appear by accident in text fields
V2_PREFIX = "ARGUS-AUDIT-v2"

EVENT_TYPES = ("ingest", "recompute", "report_generated", "batch_approved", "batch_rejected",
               "batch_reopened")


# ---------------------------------------------------------------------------
# Hash recipes
# ---------------------------------------------------------------------------
def _ts(event_timestamp):
    """Canonical timestamp text: always 6 fractional digits, so writer and
    verifier can never disagree on whether '.000000' is shown."""
    return event_timestamp.strftime("%Y-%m-%dT%H:%M:%S.%f")


def _field(value):
    if value is None:
        return ""
    text = str(value)
    if SEP in text:
        raise ValueError("audit field contains the reserved separator character")
    return text


def compute_hash_v1(prev_hash, batch_id, event_type, row_count, event_timestamp):
    # Phase 2 recipe, unchanged: plain concatenation, Python isoformat().
    hash_input = f"{prev_hash}{batch_id}{event_type}{row_count}{event_timestamp.isoformat()}"
    return hashlib.sha256(hash_input.encode()).hexdigest()


def compute_hash_v2(prev_hash, event_type, batch_id, run_id, payload_sha256,
                    payload_ref, actor, detail, row_count, event_timestamp):
    parts = [
        V2_PREFIX, prev_hash, event_type,
        _field(batch_id), _field(run_id), _field(payload_sha256), _field(payload_ref),
        _field(actor), _field(detail), _field(row_count), _ts(event_timestamp),
    ]
    return hashlib.sha256(SEP.join(parts).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------
def lock_chain(cur):
    """Serialise writers. The lock is held until the surrounding transaction ends,
    so two writers can never both read the same 'last hash' and fork the chain."""
    cur.execute("SELECT pg_advisory_xact_lock(%s)", (CHAIN_LOCK_KEY,))


def append_event(cur, event_type, *, batch_id=None, run_id=None, payload_sha256=None,
                 payload_ref=None, actor=None, detail=None, row_count=None):
    """Append one v2 row. Must be called inside the caller's transaction, so the
    event commits (or rolls back) together with the change it records."""
    if event_type not in EVENT_TYPES:
        raise ValueError(f"unknown audit event type: {event_type}")

    lock_chain(cur)
    cur.execute("SELECT this_hash FROM audit_log ORDER BY log_id DESC LIMIT 1")
    last = cur.fetchone()
    prev_hash = last[0] if last else GENESIS_HASH

    event_timestamp = datetime.now()
    this_hash = compute_hash_v2(prev_hash, event_type, batch_id, run_id, payload_sha256,
                                payload_ref, actor, detail, row_count, event_timestamp)
    cur.execute(
        """
        INSERT INTO audit_log
            (prev_hash, this_hash, event_type, batch_id, run_id, payload_sha256,
             payload_ref, actor, detail, event_row_count, event_timestamp, hash_version)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING log_id
        """,
        (prev_hash, this_hash, event_type, batch_id, run_id, payload_sha256,
         payload_ref, actor, detail, row_count, event_timestamp, CURRENT_HASH_VERSION),
    )
    log_id = cur.fetchone()[0]
    return {"log_id": log_id, "prev_hash": prev_hash, "this_hash": this_hash,
            "event_timestamp": event_timestamp}


# ---------------------------------------------------------------------------
# Verifying (read-only: safe to call from the Streamlit app role)
# ---------------------------------------------------------------------------
def verify_chain(conn):
    """Check the whole chain and return a result dict. Never raises on tampering;
    tampering is reported as 'problems'.

    Four independent checks:
      1. link      each row's prev_hash equals the previous row's this_hash
      2. hash      each row's this_hash recomputes from its own fields
      3. row count an ingest event's recorded row_count still matches its batch
      4. state     each batch's approved/rejected/pending status in
                   ingestion_batches matches what the chain recorded. This is
                   what catches a plain  UPDATE ingestion_batches SET
                   checker_status = 'approved'  that bypassed the review command.
    """
    cur = conn.cursor()
    cur.execute(
        """
        SELECT a.log_id, a.prev_hash, a.this_hash, a.event_type, a.batch_id, a.run_id,
               a.payload_sha256, a.payload_ref, a.actor, a.detail, a.event_row_count,
               a.event_timestamp, a.hash_version, b.row_count
        FROM audit_log a
        LEFT JOIN ingestion_batches b ON b.batch_id = a.batch_id
        ORDER BY a.log_id ASC
        """
    )
    rows = cur.fetchall()
    cur.execute("SELECT batch_id, checker_status FROM ingestion_batches")
    batch_status = dict(cur.fetchall())
    cur.execute("SELECT run_id, params IS NOT NULL FROM run_manifest")
    runs_with_params = {rid for rid, has in cur.fetchall() if has}
    cur.close()

    problems, warnings = [], []
    expected_prev = GENESIS_HASH
    versions = {1: 0, 2: 0}
    decisions = {}          # batch_id -> current status according to the chain
    ingested = set()
    recompute_runs = set()
    head_hash = GENESIS_HASH

    for (log_id, prev_hash, this_hash, event_type, batch_id, run_id, payload_sha256,
         payload_ref, actor, detail, event_row_count, event_timestamp, hash_version,
         batch_row_count) in rows:

        # 1. link
        if prev_hash != expected_prev:
            problems.append({"log_id": log_id, "kind": "link",
                             "message": "stored prev_hash does not match the previous row's this_hash"})

        # 2. hash (dispatch on version)
        if hash_version == 1:
            versions[1] += 1
            if batch_id is None or batch_row_count is None:
                problems.append({"log_id": log_id, "kind": "hash",
                                 "message": "v1 row refers to a batch that no longer exists"})
                recomputed = None
            else:
                recomputed = compute_hash_v1(prev_hash, batch_id, event_type, batch_row_count, event_timestamp)
        elif hash_version == 2:
            versions[2] += 1
            recomputed = compute_hash_v2(prev_hash, event_type, batch_id, run_id, payload_sha256,
                                         payload_ref, actor, detail, event_row_count, event_timestamp)
        else:
            recomputed = None
            problems.append({"log_id": log_id, "kind": "hash",
                             "message": f"unknown hash_version {hash_version}"})
        if recomputed is not None and recomputed != this_hash:
            problems.append({"log_id": log_id, "kind": "hash",
                             "message": "stored this_hash does not match a fresh recomputation"})

        # 3. row count cross-check (v2 ingest rows carry their own copy)
        if (hash_version == 2 and event_type == "ingest" and batch_row_count is not None
                and event_row_count != batch_row_count):
            problems.append({"log_id": log_id, "kind": "row_count",
                             "message": f"batch {batch_id} row_count is now {batch_row_count}, "
                                        f"but the audit trail recorded {event_row_count}"})

        # bookkeeping for the state checks
        if event_type == "ingest" and batch_id:
            ingested.add(batch_id)
        elif event_type in ("batch_approved", "batch_rejected") and batch_id:
            if decisions.get(batch_id, "pending") != "pending":
                problems.append({"log_id": log_id, "kind": "state",
                                 "message": f"batch {batch_id} decided again while '{decisions[batch_id]}' "
                                            "(a rejected batch must be reopened first; an approval is final)"})
            decisions[batch_id] = "approved" if event_type == "batch_approved" else "rejected"
        elif event_type == "batch_reopened" and batch_id:
            if decisions.get(batch_id, "pending") != "rejected":
                problems.append({"log_id": log_id, "kind": "state",
                                 "message": f"batch {batch_id} reopened while not rejected"})
            decisions[batch_id] = "pending"
        elif event_type == "recompute" and run_id is not None:
            recompute_runs.add(run_id)

        expected_prev = this_hash
        head_hash = this_hash

    # 4. state: batch status must equal what the chain says
    for batch_id, status in sorted(batch_status.items()):
        chain_status = decisions.get(batch_id, "pending")
        if status != chain_status:
            problems.append({"log_id": None, "kind": "state",
                             "message": f"batch {batch_id} is '{status}' in ingestion_batches but the "
                                        f"audit chain says '{chain_status}' (changed outside the review command?)"})
        if batch_id not in ingested:
            warnings.append(f"batch {batch_id} has no ingest event on the chain")

    for run_id in sorted(runs_with_params - recompute_runs):
        warnings.append(f"run {run_id} has recorded parameters but no recompute event on the chain")

    return {
        "ok": not problems,
        "rows": len(rows),
        "v1_rows": versions[1],
        "v2_rows": versions[2],
        "head_hash": head_hash,
        "problems": problems,
        "warnings": warnings,
    }


def print_result(result):
    """ASCII summary for the command line."""
    if result["ok"]:
        print(f"Chain verified OK: {result['rows']} audit_log row(s) "
              f"({result['v1_rows']} v1, {result['v2_rows']} v2), no tampering detected.")
    else:
        print(f"Chain verification FAILED: {len(result['problems'])} problem(s).")
        for p in result["problems"]:
            where = f"log_id={p['log_id']}" if p["log_id"] is not None else "state"
            print(f"  BROKEN [{p['kind']}] at {where}: {p['message']}")
    for w in result["warnings"]:
        print(f"  warning: {w}")
    print(f"Chain head hash: {result['head_hash']}")
    print("(Record the head hash somewhere outside the database to detect truncation.)")


def verify_and_print(conn):
    result = verify_chain(conn)
    print_result(result)
    return result["ok"]


if __name__ == "__main__":
    # python audit_chain.py --verify   (uses the .env found next to / above this file)
    from dotenv import load_dotenv
    import psycopg2

    load_dotenv()
    if "--verify" not in sys.argv:
        print("usage: python audit_chain.py --verify")
        sys.exit(1)
    connection = psycopg2.connect(
        host=os.getenv("DB_HOST"), port=os.getenv("DB_PORT"), dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"), password=os.getenv("DB_PASSWORD"),
    )
    try:
        sys.exit(0 if verify_and_print(connection) else 2)
    finally:
        connection.close()
