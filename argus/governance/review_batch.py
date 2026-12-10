"""ARGUS maker-checker review command.

Run as the argus_checker database role (its own .env in this folder). This is the
ONLY supported way to approve or reject a batch. Approving is a deliberate second
act, separate from loading (the maker), and it is written to the audit chain in
the same transaction as the status change.

    python review_batch.py list
    python review_batch.py show   BATCH_ID
    python review_batch.py approve BATCH_ID --checker ID [--reason "text"]
    python review_batch.py reject  BATCH_ID --checker ID --reason "text"
    python review_batch.py reopen  BATCH_ID --checker ID --reason "text"   (rejected batches only)

Rules enforced here (design spec, calls 2, 3, 6, 8):
  * only a PENDING batch can be decided; a decision is final
  * approval runs the DQ gate: BLOCK refuses, WARN needs --reason
  * maker == checker is allowed only if config.ALLOW_SELF_APPROVAL, and is labelled
  * the chain is verified first; nothing is appended to a broken chain
  * status change + audit event commit together, or neither does

Synthetic data only. ASCII output only.
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psycopg2
from dotenv import load_dotenv

from governance import audit_chain, config, dq_gate

load_dotenv()


def get_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST"), port=os.getenv("DB_PORT"), dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"), password=os.getenv("DB_PASSWORD"),
    )


BATCH_COLUMNS = ("batch_id, loaded_at, source_label, row_count, dq_score, maker_id, checker_id, "
                 "checker_status, dq_completeness_pct, dq_referential_pct, dq_duplicate_pct, "
                 "reviewed_at, review_note")


ATTACHED_SQL = (
    "(SELECT count(*) FROM accounts a WHERE a.first_seen_batch_id = b.batch_id) + "
    "(SELECT count(*) FROM complaints c WHERE c.batch_id = b.batch_id) + "
    "(SELECT count(*) FROM complaint_hops h WHERE h.batch_id = b.batch_id)"
)


def fetch_batch(cur, batch_id, for_update=False):
    cols = ", ".join("b." + c.strip() for c in BATCH_COLUMNS.split(","))
    cur.execute(
        f"SELECT {cols}, ({ATTACHED_SQL}) AS attached_rows FROM ingestion_batches b WHERE b.batch_id = %s"
        + (" FOR UPDATE OF b" if for_update else ""),
        (batch_id,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    return dict(zip([c.strip() for c in BATCH_COLUMNS.split(",")] + ["attached_rows"], row))


def fmt(value, width, places=None):
    if value is None:
        text = "-"
    elif places is not None:
        text = f"{float(value):.{places}f}"
    else:
        text = str(value)
    return text[:width].ljust(width)


def cmd_list(conn):
    cur = conn.cursor()
    cols = ", ".join("b." + c.strip() for c in BATCH_COLUMNS.split(","))
    cur.execute(f"SELECT {cols}, ({ATTACHED_SQL}) AS attached_rows FROM ingestion_batches b ORDER BY b.loaded_at")
    names = [c.strip() for c in BATCH_COLUMNS.split(",")] + ["attached_rows"]
    batches = [dict(zip(names, r)) for r in cur.fetchall()]
    cur.close()
    if not batches:
        print("No batches loaded.")
        return 0
    print(f"{'batch_id':22}{'rows':>7}{'attached':>9}  {'DQ':>6} {'compl':>6} {'refer':>6} {'dup':>6}  "
          f"{'gate':6}{'status':10}{'maker':10}{'checker':10}")
    for b in batches:
        gate = dq_gate.evaluate(b)["verdict"]
        print(f"{fmt(b['batch_id'], 22)}{b['row_count']:>7}{b['attached_rows']:>9}  "
              f"{fmt(b['dq_score'], 6, 2):>6} {fmt(b['dq_completeness_pct'], 6, 2):>6} "
              f"{fmt(b['dq_referential_pct'], 6, 2):>6} {fmt(b['dq_duplicate_pct'], 6, 2):>6}  "
              f"{gate:6}{fmt(b['checker_status'], 10)}{fmt(b['maker_id'], 10)}{fmt(b['checker_id'], 10)}")
    print("\ngate: PASS = approvable | WARN = approvable with --reason | BLOCK = reject only")
    return 0


def cmd_show(conn, batch_id):
    cur = conn.cursor()
    b = fetch_batch(cur, batch_id)
    cur.close()
    if b is None:
        print(f"No such batch: {batch_id}")
        return 1
    verdict = dq_gate.evaluate(b)
    for key, value in b.items():
        print(f"  {key:22} {value}")
    print(f"  {'gate verdict':22} {verdict['verdict']}")
    for reason in verdict["blocks"]:
        print(f"     BLOCK: {reason}")
    for reason in verdict["warns"]:
        print(f"     warn : {reason}")
    return 0


def cmd_decide(conn, decision, batch_id, checker, reason):
    """decision: 'approve' or 'reject'. Returns a process exit code."""
    new_status = "approved" if decision == "approve" else "rejected"
    event_type = "batch_approved" if decision == "approve" else "batch_rejected"
    cur = conn.cursor()

    # Serialise with every other chain writer, then verify BEFORE writing anything.
    audit_chain.lock_chain(cur)
    chain = audit_chain.verify_chain(conn)
    if not chain["ok"]:
        conn.rollback()
        print("REFUSED: the audit chain does not verify, so nothing may be appended to it.")
        audit_chain.print_result(chain)
        return 2

    b = fetch_batch(cur, batch_id, for_update=True)
    if b is None:
        conn.rollback()
        print(f"No such batch: {batch_id}")
        return 1
    if b["checker_status"] != "pending":
        conn.rollback()
        print(f"REFUSED: batch is already '{b['checker_status']}'. A review decision is final.")
        return 3

    notes = []
    if decision == "approve":
        verdict = dq_gate.evaluate(b)
        for text in verdict["blocks"]:
            print(f"  BLOCK: {text}")
        for text in verdict["warns"]:
            print(f"  warn : {text}")
        if verdict["verdict"] == "BLOCK":
            conn.rollback()
            print("REFUSED: the DQ gate blocks approval. Reject the batch, or fix the data and load a new one.")
            return 3
        if verdict["verdict"] == "WARN" and not reason:
            conn.rollback()
            print("REFUSED: this batch has DQ warnings. Re-run with --reason \"why it is acceptable\".")
            return 3
        notes.append(f"gate={verdict['verdict']}")
    else:
        if not reason:
            conn.rollback()
            print("REFUSED: rejecting needs --reason.")
            return 3
        notes.append("gate=not_applicable")

    if b["maker_id"] and checker == b["maker_id"]:
        if not config.ALLOW_SELF_APPROVAL:
            conn.rollback()
            print("REFUSED: maker and checker must be different people (ALLOW_SELF_APPROVAL is off).")
            return 3
        label = config.SELF_APPROVAL_LABEL if decision == "approve" else config.SELF_REJECTION_LABEL
        notes.append(label)
        print(f"  note : {label}")

    if reason:
        notes.append(f"reason={reason}")
    detail = "; ".join(notes)

    cur.execute(
        """
        UPDATE ingestion_batches
           SET checker_id = %s, checker_status = %s, reviewed_at = %s, review_note = %s
         WHERE batch_id = %s AND checker_status = 'pending'
        """,
        (checker, new_status, datetime.now(), detail, batch_id),
    )
    if cur.rowcount != 1:
        conn.rollback()
        print("REFUSED: the batch changed while reviewing. Nothing was written.")
        return 3

    event = audit_chain.append_event(
        cur, event_type, batch_id=batch_id, actor=checker, detail=detail,
        row_count=b["row_count"],
    )
    conn.commit()
    cur.close()
    print(f"{batch_id} -> {new_status} by {checker}")
    print(f"audit_log #{event['log_id']}: prev_hash={event['prev_hash'][:12]}...  "
          f"this_hash={event['this_hash'][:12]}...")
    return 0


def cmd_reopen(conn, batch_id, checker, reason):
    """Return a REJECTED batch to pending so it can be decided again. The rejection stays on the
    chain; a batch_reopened event is appended, so the correction is visible, never a rewrite."""
    if not reason:
        print("REFUSED: reopening needs --reason (what was wrong with the rejection).")
        return 3
    cur = conn.cursor()
    audit_chain.lock_chain(cur)
    chain = audit_chain.verify_chain(conn)
    if not chain["ok"]:
        conn.rollback()
        print("REFUSED: the audit chain does not verify, so nothing may be appended to it.")
        audit_chain.print_result(chain)
        return 2
    b = fetch_batch(cur, batch_id, for_update=True)
    if b is None:
        conn.rollback()
        print(f"No such batch: {batch_id}")
        return 1
    if b["checker_status"] != "rejected":
        conn.rollback()
        print(f"REFUSED: only a rejected batch can be reopened (this one is '{b['checker_status']}'). "
              "An approval is final.")
        return 3
    detail = f"reopened after rejection ({b['review_note']}); reason={reason}"
    cur.execute(
        """
        UPDATE ingestion_batches
           SET checker_id = NULL, checker_status = 'pending', reviewed_at = NULL, review_note = %s
         WHERE batch_id = %s AND checker_status = 'rejected'
        """,
        (detail, batch_id),
    )
    if cur.rowcount != 1:
        conn.rollback()
        print("REFUSED: the batch changed while reopening. Nothing was written.")
        return 3
    event = audit_chain.append_event(
        cur, "batch_reopened", batch_id=batch_id, actor=checker, detail=detail, row_count=b["row_count"],
    )
    conn.commit()
    cur.close()
    print(f"{batch_id} -> pending (reopened by {checker})")
    print(f"audit_log #{event['log_id']}: prev_hash={event['prev_hash'][:12]}...  "
          f"this_hash={event['this_hash'][:12]}...")
    return 0


def main():
    parser = argparse.ArgumentParser(description="ARGUS maker-checker review")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    p_show = sub.add_parser("show")
    p_show.add_argument("batch_id")
    for name in ("approve", "reject"):
        p = sub.add_parser(name)
        p.add_argument("batch_id")
        p.add_argument("--checker", required=True, help="id of the person deciding")
        p.add_argument("--reason", default=None, help="required for reject, and for approve with DQ warnings")
    p_reopen = sub.add_parser("reopen")
    p_reopen.add_argument("batch_id")
    p_reopen.add_argument("--checker", required=True)
    p_reopen.add_argument("--reason", default=None)
    args = parser.parse_args()
    if args.command in ("approve", "reject", "reopen") and not args.checker.strip():
        parser.error("--checker must not be empty")

    conn = get_connection()
    try:
        if args.command == "list":
            return cmd_list(conn)
        if args.command == "show":
            return cmd_show(conn, args.batch_id)
        if args.command == "reopen":
            return cmd_reopen(conn, args.batch_id, args.checker.strip(), args.reason)
        return cmd_decide(conn, args.command, args.batch_id, args.checker.strip(), args.reason)
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
