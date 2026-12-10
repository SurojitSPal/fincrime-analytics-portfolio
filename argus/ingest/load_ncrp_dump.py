"""
ARGUS Phase 7 - load one NCRP complaint dump (.xlsx or .csv) into Postgres.

Run from the argus/ingest folder:
    python load_ncrp_dump.py "C:\\path\\to\\dump.xlsx"

What it does, in order:
1. Reads the dump and checks every expected column header is there.
2. Cleans each row: dd-mm-yyyy dates, "dd-mm-yyyy hh:mm:ss AM/PM" times,
   amounts with commas, layer numbers like "Layer 2".
3. Protects personal data before anything is saved:
   - account numbers and UTR / transaction ids become a keyed fingerprint
     (HMAC-SHA256 with ARGUS_HASH_KEY from ingest/.env) plus the last 4 digits;
   - card numbers are dropped;
   - "Action Taken by" becomes API (value contains the word API) or Manual,
     and the raw value (which can be a staff name) is thrown away.
4. Checks the ncrp_rows table exists (sql/schema_phase7.sql, run once as postgres).
5. Opens a new batch (NCRP_YYYYMMDDHHMMSS, status pending, maker-checker as
   in Phase 2), saves the rows, skips any row already loaded earlier,
   scores data quality and writes the hash-chained audit_log row, so
   `python load_batch.py --verify` checks this batch too.

Nothing is printed that contains an account, card or UTR number.
Investigative leads, never verdicts.
"""
import hashlib
import hmac
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from governance import audit_chain  # noqa: E402  (shared Phase 5 audit writer)

SOURCE_LABEL = "ncrp_dump_v1"
MAKER_ID = "surojit"

# Column headers exactly as they appear in the NCRP dump.
HEADERS = [
    "Source file", "Week from", "Week to", "S No.", "Acknowledgement No.",
    "Sub Category of Complaint", "Transaction Date", "Complaint Date",
    "Date & time of reporting / escalation", "State", "District", "Policestation",
    "Mode of Payment", "Account Number", "Card Number", "Transaction Id / UTR Number",
    "Layers", "Transaction Amount", "Disputed Amount", "Action",
    "Money transfer TO Bank", "Money transfer TO Account",
    "Money transfer TO Transaction Id / UTR Number", "Money transfer TO Amount",
    "Action Taken Date", "Action Taken by", "pmodus_operandi_name", "IFSC Code",
]

# Fields a usable row should have. Used for the completeness part of dq_score.
REQUIRED = ["Acknowledgement No.", "Sub Category of Complaint", "Complaint Date",
            "State", "District", "Account Number", "Layers", "Action"]

DATE_FORMATS = ["%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%Y-%m-%d %H:%M:%S",
                "%d-%m-%Y %H:%M:%S", "%d-%m-%Y %I:%M:%S %p"]
TIME_FORMATS = ["%d-%m-%Y %I:%M:%S %p", "%d-%m-%Y %H:%M:%S", "%d-%m-%Y %I:%M %p",
                "%d-%m-%Y %H:%M", "%d/%m/%Y %I:%M:%S %p", "%d/%m/%Y %H:%M:%S",
                "%Y-%m-%d %H:%M:%S", "%d-%m-%Y", "%Y-%m-%d"]

# Longest text each column can hold (matches schema_phase7.sql).
MAX_LEN = {"source_file": 200, "ack_no": 40, "fraud_type": 200, "state": 80,
           "district": 80, "police_station": 120, "payment_mode": 80, "action": 80,
           "to_bank": 120, "modus_operandi": 200, "ifsc": 11}


# ---------------------------------------------------------------------------
# Small cleaning helpers (each one is checked in check_ncrp_loader.py)
# ---------------------------------------------------------------------------
def text(value):
    """Trimmed text with inner spaces squeezed, or None when blank."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    s = re.sub(r"\s+", " ", str(value)).strip()
    return s or None


def _parse(value, formats):
    s = text(value)
    if s is None:
        return None, True
    for fmt in formats:
        try:
            return datetime.strptime(s, fmt), True
        except ValueError:
            continue
    return None, False          # present but unreadable


def parse_date(value):
    """'05-03-2026' -> date(2026, 3, 5). Returns (date or None, readable?)."""
    d, ok = _parse(value, DATE_FORMATS)
    return (d.date() if d else None), ok


def parse_time(value):
    """'05-03-2026 02:15:00 PM' -> datetime. Returns (datetime or None, readable?)."""
    return _parse(value, TIME_FORMATS)


def parse_amount(value):
    """'1,25,000.50' or '₹ 500' -> 125000.5. Returns (float or None, readable?)."""
    s = text(value)
    if s is None:
        return None, True
    s = re.sub(r"[₹,\s]|Rs\.?|INR", "", s, flags=re.I)
    try:
        return float(s), True
    except ValueError:
        return None, False


def parse_layer(value):
    """'1', 'Layer 2', 'L3' -> 1, 2, 3. Returns (int or None, readable?)."""
    s = text(value)
    if s is None:
        return None, True
    m = re.search(r"\d+", s)
    return (int(m.group()), True) if m else (None, False)


def action_by_bucket(value):
    """Any value containing the word API -> 'API'; any other value -> 'Manual'."""
    s = text(value)
    if s is None:
        return None
    return "API" if re.search(r"\bAPI\b", s, flags=re.I) else "Manual"


def clean_number(value):
    """Account / UTR as text with spaces and a leading apostrophe removed."""
    s = text(value)
    if s is None:
        return None
    s = s.lstrip("'").replace(" ", "")
    if re.fullmatch(r"\d+\.0", s):         # Excel sometimes adds '.0'
        s = s[:-2]
    return s.upper() or None


def fingerprint(key, value):
    """Keyed one-way fingerprint. Same number + same key -> same fingerprint."""
    if value is None:
        return None
    return hmac.new(key, value.encode("utf-8"), hashlib.sha256).hexdigest()


def last4(value):
    return value[-4:] if value else None


def cut(field, value):
    return value[:MAX_LEN[field]] if value and field in MAX_LEN else value


# ---------------------------------------------------------------------------
# Reading and transforming the dump
# ---------------------------------------------------------------------------
def read_dump(path):
    """Read .xlsx / .xls / .csv as text. Raises ValueError if headers are missing."""
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
        df = pd.read_excel(path, dtype=str)
    elif path.suffix.lower() == ".csv":
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    else:
        raise ValueError(f"Expected an .xlsx or .csv file, got {path.name}")
    df.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in df.columns]
    missing = [h for h in HEADERS if h not in df.columns]
    if missing:
        raise ValueError("These NCRP columns are missing from the file: " + "; ".join(missing))
    df = df[HEADERS]
    # Drop rows that are completely empty (common at the end of Excel sheets).
    return df[df.apply(lambda r: any(text(v) for v in r), axis=1)].reset_index(drop=True)


def transform(df, key):
    """
    Turn raw dump rows into rows for ncrp_rows.
    Returns (records, stats). stats counts blanks and unreadable values.
    Raw account, card, UTR numbers and 'Action Taken by' never leave this function.
    """
    records = []
    stats = {"rows": len(df), "required_total": 0, "required_present": 0,
             "checked_values": 0, "unreadable_values": 0, "unreadable_by_column": {}}

    def note(column, ok):
        stats["checked_values"] += 1
        if not ok:
            stats["unreadable_values"] += 1
            stats["unreadable_by_column"][column] = stats["unreadable_by_column"].get(column, 0) + 1

    for raw in df.to_dict("records"):
        for col in REQUIRED:
            stats["required_total"] += 1
            if text(raw[col]):
                stats["required_present"] += 1

        week_from, ok = parse_date(raw["Week from"]); note("Week from", ok)
        week_to, ok = parse_date(raw["Week to"]); note("Week to", ok)
        txn_date, ok = parse_date(raw["Transaction Date"]); note("Transaction Date", ok)
        complaint_date, ok = parse_date(raw["Complaint Date"]); note("Complaint Date", ok)
        reported_at, ok = parse_time(raw["Date & time of reporting / escalation"])
        note("Date & time of reporting / escalation", ok)
        action_at, ok = parse_time(raw["Action Taken Date"]); note("Action Taken Date", ok)
        layer, ok = parse_layer(raw["Layers"]); note("Layers", ok)
        txn_amt, ok = parse_amount(raw["Transaction Amount"]); note("Transaction Amount", ok)
        disp_amt, ok = parse_amount(raw["Disputed Amount"]); note("Disputed Amount", ok)
        to_amt, ok = parse_amount(raw["Money transfer TO Amount"]); note("Money transfer TO Amount", ok)
        s_no, ok = parse_layer(raw["S No."]); note("S No.", ok)

        account = clean_number(raw["Account Number"])
        utr = clean_number(raw["Transaction Id / UTR Number"])
        to_account = clean_number(raw["Money transfer TO Account"])
        to_utr = clean_number(raw["Money transfer TO Transaction Id / UTR Number"])
        ack = text(raw["Acknowledgement No."])
        ack = ack.lstrip("'") if ack else ack

        # One fingerprint for the whole line, so loading the same dump twice
        # adds nothing. Keyed, because it is built from account numbers.
        line = "|".join(text(raw[h]) or "" for h in HEADERS if h not in ("Source file", "Week from", "Week to"))
        row_fp = fingerprint(key, line)

        records.append({
            "row_fingerprint": row_fp,
            "source_file": cut("source_file", text(raw["Source file"])),
            "week_from": week_from, "week_to": week_to, "s_no": s_no,
            "ack_no": cut("ack_no", ack) or "(missing)",
            "fraud_type": cut("fraud_type", text(raw["Sub Category of Complaint"])),
            "transaction_date": txn_date, "complaint_date": complaint_date,
            "reported_at": reported_at,
            "state": cut("state", text(raw["State"])),
            "district": cut("district", text(raw["District"])),
            "police_station": cut("police_station", text(raw["Policestation"])),
            "payment_mode": cut("payment_mode", text(raw["Mode of Payment"])),
            "account_key": fingerprint(key, account), "account_last4": last4(account),
            "utr_key": fingerprint(key, utr),
            "layer": layer, "transaction_amount": txn_amt, "disputed_amount": disp_amt,
            "action": cut("action", text(raw["Action"])),
            "to_bank": cut("to_bank", text(raw["Money transfer TO Bank"])),
            "to_account_key": fingerprint(key, to_account), "to_account_last4": last4(to_account),
            "to_utr_key": fingerprint(key, to_utr), "to_amount": to_amt,
            "action_taken_at": action_at,
            "action_by": action_by_bucket(raw["Action Taken by"]),
            "modus_operandi": cut("modus_operandi", text(raw["pmodus_operandi_name"])),
            "ifsc": cut("ifsc", (text(raw["IFSC Code"]) or "").upper() or None),
        })
    return records, stats


def dq_score(stats, inserted):
    """Same idea as Phase 2: average of completeness, readability and (100 - duplicate rate)."""
    completeness = (stats["required_present"] / stats["required_total"] * 100
                    if stats["required_total"] else 100.0)
    readability = ((stats["checked_values"] - stats["unreadable_values"])
                   / stats["checked_values"] * 100 if stats["checked_values"] else 100.0)
    duplicate_rate = ((stats["rows"] - inserted) / stats["rows"] * 100) if stats["rows"] else 0.0
    return round((completeness + readability + (100 - duplicate_rate)) / 3, 2), \
        completeness, readability, duplicate_rate


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
COLUMNS = ["row_fingerprint", "source_file", "week_from", "week_to", "s_no", "ack_no",
           "fraud_type", "transaction_date", "complaint_date", "reported_at", "state",
           "district", "police_station", "payment_mode", "account_key", "account_last4",
           "utr_key", "layer", "transaction_amount", "disputed_amount", "action",
           "to_bank", "to_account_key", "to_account_last4", "to_utr_key", "to_amount",
           "action_taken_at", "action_by", "modus_operandi", "ifsc"]


def main(path):
    from dotenv import load_dotenv
    import psycopg2
    from psycopg2.extras import execute_values

    load_dotenv(HERE / ".env")
    key = os.getenv("ARGUS_HASH_KEY")
    if not key or len(key) < 32:
        sys.exit("ARGUS_HASH_KEY is missing or shorter than 32 characters in ingest/.env. "
                 "See PHASE7_RUNBOOK.md, step 3.")

    df = read_dump(path)
    records, stats = transform(df, key.encode("utf-8"))
    print(f"Read {stats['rows']} rows from {Path(path).name}")

    conn = psycopg2.connect(host=os.getenv("DB_HOST"), port=os.getenv("DB_PORT"),
                            dbname=os.getenv("DB_NAME"), user=os.getenv("DB_USER"),
                            password=os.getenv("DB_PASSWORD"))
    cur = conn.cursor()
    # Creating tables is the database owner's job, not the maker's (Phase 5 roles).
    cur.execute("SELECT to_regclass('public.ncrp_rows')")
    if cur.fetchone()[0] is None:
        conn.close()
        sys.exit("The ncrp_rows table does not exist yet. Run sql/schema_phase7.sql once as the "
                 "postgres user. See PHASE7_RUNBOOK.md, step 5.")

    # checker_id / checker_status are deliberately not named: the maker's database
    # role may not set them, so every batch starts as 'pending'.
    batch_id = "NCRP_" + datetime.now().strftime("%Y%m%d%H%M%S")
    cur.execute(
        "INSERT INTO ingestion_batches (batch_id, source_label, row_count, dq_score, "
        "maker_id, notes) VALUES (%s, %s, 0, NULL, %s, %s)",
        (batch_id, SOURCE_LABEL, MAKER_ID, "Phase 7 NCRP dump load"),
    )
    print(f"Opened batch {batch_id}")

    rows = [tuple([batch_id] + [r[c] for c in COLUMNS]) for r in records]
    inserted = execute_values(
        cur,
        f"INSERT INTO ncrp_rows (batch_id, {', '.join(COLUMNS)}) VALUES %s "
        "ON CONFLICT (row_fingerprint) DO NOTHING RETURNING row_id",
        rows, page_size=1000, fetch=True,
    )
    inserted = len(inserted)

    score, completeness, readability, dup = dq_score(stats, inserted)
    # Phase 5 stores the DQ components too, so the approval gate can check each one.
    # "Referential" here = share of rows that carry the complaint number they belong to.
    linked = sum(1 for r in records if r["ack_no"] != "(missing)")
    referential = linked / len(records) * 100 if records else 100.0
    cur.execute(
        "UPDATE ingestion_batches SET row_count = %s, dq_score = %s, dq_completeness_pct = %s, "
        "dq_referential_pct = %s, dq_duplicate_pct = %s WHERE batch_id = %s",
        (inserted, score, round(completeness, 2), round(referential, 2), round(dup, 2), batch_id))
    print(f"dq_score: {score} (completeness {completeness:.2f}%, readable values "
          f"{readability:.2f}%, duplicate rate {dup:.2f}%)")
    for column, n in sorted(stats["unreadable_by_column"].items()):
        print(f"  unreadable values in '{column}': {n}")
    print(f"row_count (actually new rows this batch): {inserted}")

    # Audit row through the one shared Phase 5 writer: it locks the chain and commits
    # together with the batch, so the two can never disagree.
    event = audit_chain.append_event(
        cur, "ingest", batch_id=batch_id, actor=MAKER_ID,
        detail=f"source={SOURCE_LABEL}", row_count=inserted)
    print(f"audit_log: prev_hash={event['prev_hash'][:12]}...  this_hash={event['this_hash'][:12]}...")

    conn.commit()
    cur.close()
    conn.close()
    print(f"Done. Batch {batch_id} is 'pending' until it is approved (Phase 5 governance).")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit('Usage: python load_ncrp_dump.py "path\\to\\dump.xlsx"')
    try:
        main(sys.argv[1])
    except FileNotFoundError:
        sys.exit(f"Stopped: no file at {sys.argv[1]}. Check the path and the quotes.")
    except ValueError as err:
        sys.exit(f"Stopped: {err}")
