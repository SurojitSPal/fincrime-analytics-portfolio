import os
import sys
from pathlib import Path
from dotenv import load_dotenv
import psycopg2
import csv
from datetime import datetime

# Phase 5: the audit chain now lives in ONE shared module (argus/governance).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from governance import audit_chain

load_dotenv()

DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "port": os.getenv("DB_PORT"),
    "dbname": os.getenv("DB_NAME"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
}

CSV_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
ACCOUNTS_CSV = os.path.join(CSV_DIR, "accounts.csv")
COMPLAINTS_CSV = os.path.join(CSV_DIR, "complaints.csv")
HOPS_CSV = os.path.join(CSV_DIR, "complaint_hops.csv")

SOURCE_LABEL = "load_batch_v1"
MAKER_ID = "surojit"


def new_batch_id():
    return "BATCH_" + datetime.now().strftime("%Y%m%d%H%M%S")


def get_connection():
    return psycopg2.connect(**DB_CONFIG)


def verify_chain():
    # Phase 5: the verifier moved to governance/audit_chain.py (it now handles both
    # the Phase 2 recipe and the Phase 5 recipe). Same command, same habit:
    #     python load_batch.py --verify
    conn = get_connection()
    try:
        return audit_chain.verify_and_print(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--verify":
        sys.exit(0 if verify_chain() else 2)

    conn = get_connection()
    cur = conn.cursor()

    batch_id = new_batch_id()
    row_count = 0  # placeholder, updated after accounts/complaints/hops load
    dq_score = None  # placeholder, computed after load

    # Phase 5: checker_id / checker_status are deliberately NOT named here. The maker's
    # database role has no right to set them; they take their defaults (NULL, 'pending').
    cur.execute(
        """
        INSERT INTO ingestion_batches
            (batch_id, source_label, row_count, dq_score, maker_id, notes)
        VALUES
            (%s, %s, %s, %s, %s, %s)
        """,
        (batch_id, SOURCE_LABEL, row_count, dq_score, MAKER_ID, "Phase 2 load run"),
    )
    print(f"Opened batch {batch_id}")

    required_fields_total = 0
    required_fields_present = 0

    accounts_loaded = 0
    accounts_inserted = 0
    with open(ACCOUNTS_CSV, newline="") as f:
        reader = csv.reader(f)
        next(reader)  # skip header row
        for row in reader:
            account_id, bank_name, account_type, open_date, is_dormant_flag, risk_flags, _old_batch_id = row
            is_dormant = is_dormant_flag.strip() == "True"
            cur.execute(
                """
                INSERT INTO accounts
                    (account_id, bank_name, account_type, open_date, is_dormant_flag, risk_flags, first_seen_batch_id)
                VALUES
                    (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (account_id) DO NOTHING
                """,
                (account_id, bank_name, account_type, open_date, is_dormant, risk_flags, batch_id),
            )
            if cur.rowcount == 1:
                accounts_inserted += 1
            accounts_loaded += 1
            for value in (bank_name, account_type, open_date):
                required_fields_total += 1
                if value and str(value).strip():
                    required_fields_present += 1

    print(f"Processed {accounts_loaded} account rows")

    complaints_loaded = 0
    complaints_inserted = 0
    with open(COMPLAINTS_CSV, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cur.execute(
                """
                INSERT INTO complaints
                    (complaint_id, reported_date, victim_state, victim_district, total_amount_lost, batch_id)
                VALUES
                    (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (complaint_id) DO NOTHING
                """,
                (
                    row["complaint_id"],
                    row["reported_date"],
                    row["victim_state"],
                    row["victim_district"],
                    row["total_amount_lost"],
                    batch_id,
                ),
            )
            if cur.rowcount == 1:
                complaints_inserted += 1
            complaints_loaded += 1
            for value in (row["reported_date"], row["victim_state"], row["victim_district"], row["total_amount_lost"]):
                required_fields_total += 1
                if value and str(value).strip():
                    required_fields_present += 1

    print(f"Processed {complaints_loaded} complaint rows")

    hops_loaded = 0
    hops_inserted = 0
    with open(HOPS_CSV, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            from_account_id = row["from_account_id"] or None
            to_account_id = row["to_account_id"] or None
            device_fingerprint = row["device_fingerprint"] or None
            cur.execute(
                """
                INSERT INTO complaint_hops
                    (hop_id, complaint_id, hop_sequence, from_account_id, to_account_id, amount, channel, txn_timestamp, device_fingerprint, ip_address_hash, batch_id)
                VALUES
                    (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (hop_id) DO NOTHING
                """,
                (
                    row["hop_id"],
                    row["complaint_id"],
                    row["hop_sequence"],
                    from_account_id,
                    to_account_id,
                    row["amount"],
                    row["channel"],
                    row["txn_timestamp"],
                    device_fingerprint,
                    row["ip_address_hash"],
                    batch_id,
                ),
            )
            if cur.rowcount == 1:
                hops_inserted += 1
            hops_loaded += 1
            for value in (row["complaint_id"], row["hop_sequence"], row["amount"], row["channel"], row["txn_timestamp"]):
                required_fields_total += 1
                if value and str(value).strip():
                    required_fields_present += 1

    print(f"Processed {hops_loaded} hop rows")

    completeness_pct = (required_fields_present / required_fields_total * 100) if required_fields_total else 100

    cur.execute(
        """
        SELECT count(*) FROM complaint_hops h
        WHERE h.batch_id = %s
        AND (
            (h.from_account_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM accounts a WHERE a.account_id = h.from_account_id))
            OR (h.to_account_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM accounts a WHERE a.account_id = h.to_account_id))
            OR NOT EXISTS (SELECT 1 FROM complaints c WHERE c.complaint_id = h.complaint_id)
        )
        """,
        (batch_id,),
    )
    broken_refs = cur.fetchone()[0]
    referential_integrity_pct = ((hops_loaded - broken_refs) / hops_loaded * 100) if hops_loaded else 100

    total_attempted = accounts_loaded + complaints_loaded + hops_loaded
    total_inserted = accounts_inserted + complaints_inserted + hops_inserted
    duplicate_rate_pct = ((total_attempted - total_inserted) / total_attempted * 100) if total_attempted else 0

    dq_score = round((completeness_pct + referential_integrity_pct + (100 - duplicate_rate_pct)) / 3, 2)
    row_count = total_inserted

    # Phase 5: store the three components too, not only the composite. A composite
    # alone hides a bad component (see governance/config.py for the worked example).
    cur.execute(
        """
        UPDATE ingestion_batches
        SET row_count = %s, dq_score = %s,
            dq_completeness_pct = %s, dq_referential_pct = %s, dq_duplicate_pct = %s
        WHERE batch_id = %s
        """,
        (row_count, dq_score, round(completeness_pct, 2), round(referential_integrity_pct, 2),
         round(duplicate_rate_pct, 2), batch_id),
    )

    print(
        f"dq_score: {dq_score} "
        f"(completeness {completeness_pct:.2f}%, "
        f"referential integrity {referential_integrity_pct:.2f}%, "
        f"duplicate rate {duplicate_rate_pct:.2f}%)"
    )
    print(f"row_count (actually new rows this batch): {row_count}")

    # Phase 5: one shared writer. It takes the chain lock, reads the last hash, and
    # inserts the new row in THIS transaction, so the batch and its audit event
    # commit together (or neither does).
    event = audit_chain.append_event(
        cur, "ingest", batch_id=batch_id, actor=MAKER_ID,
        detail=f"source={SOURCE_LABEL}", row_count=row_count,
    )

    print(f"audit_log: prev_hash={event['prev_hash'][:12]}...  this_hash={event['this_hash'][:12]}...")

    conn.commit()
    cur.close()
    conn.close()

    print(f"Batch {batch_id} is PENDING. It is not scored until a checker approves it:")
    print("    python governance/review_batch.py list")