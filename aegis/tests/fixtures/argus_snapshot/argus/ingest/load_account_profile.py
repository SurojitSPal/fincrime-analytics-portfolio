"""
ARGUS Phase 8 (version 2) - load an account profile file for the AI risk score.

Run from the argus/ingest folder:
    python load_account_profile.py ..\\data\\synthetic_ml_accounts.xlsx

The file has one row per account, from the bank's own records:
    Account Number, Account Open Date, Last Mobile Change Date,
    Last Email Change Date, Reactivated From Dormant Date,
    Device ID, Mobile Number, IP Address

What the loader keeps (privacy by design, as in Phase 7):
  * Account Number   -> the same keyed fingerprint the NCRP loader makes,
                        so profiles join to complaints, plus the last 4 digits
  * Device ID, Mobile Number, IP Address -> keyed fingerprints only. They are
                        used only to see which accounts share them; the values
                        themselves are never stored
  * the four dates   -> kept as dates
  * any other column (name, gender, date of birth, address, occupation...)
                     -> dropped before anything reaches the database

Like the NCRP loader it opens a new batch (PROF_YYYYMMDDHHMMSS, status
pending, maker-checker), writes the hash-chained audit_log row, and the
AI scripts use only APPROVED profile batches.

Synthetic data only in the repo.
"""
import hashlib
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

import load_ncrp_dump as ncrp

HERE = Path(__file__).resolve().parent
SCHEMA_FILE = HERE.parent / "sql" / "schema_phase8.sql"
SOURCE_LABEL = "account_profile_v1"
MAKER_ID = "surojit"

HEADERS = ["Account Number", "Account Open Date", "Last Mobile Change Date",
           "Last Email Change Date", "Reactivated From Dormant Date", "Device ID",
           "Mobile Number", "IP Address"]
REQUIRED = ["Account Number", "Account Open Date"]
COLUMNS = ["account_key", "account_last4", "open_date", "mobile_change_date",
           "email_change_date", "reactivated_date", "device_key", "phone_key", "ip_key"]


def read_profiles(path):
    path = Path(path)
    if path.suffix.lower() in (".xlsx", ".xlsm", ".xls"):
        df = pd.read_excel(path, dtype=str)
    elif path.suffix.lower() == ".csv":
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    else:
        raise ValueError(f"Expected an .xlsx or .csv file, got {path.name}")
    df.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in df.columns]
    missing = [h for h in REQUIRED if h not in df.columns]
    if missing:
        raise ValueError("These columns are missing from the file: " + "; ".join(missing))
    dropped = [c for c in df.columns if c not in HEADERS]
    for h in HEADERS:
        if h not in df.columns:
            df[h] = None
    return df[HEADERS], dropped


def tagged(key, kind, value):
    """Fingerprint of a device, phone or IP, kept apart from account fingerprints."""
    v = ncrp.text(value)
    if v is None:
        return None
    v = re.sub(r"\s+", "", v).upper()
    return ncrp.fingerprint(key, f"{kind}:{v}")


def transform(df, key):
    out, unreadable = [], 0
    for _, r in df.iterrows():
        acc = ncrp.clean_number(r["Account Number"])
        if not acc:
            unreadable += 1
            continue
        rec = {"account_key": ncrp.fingerprint(key, acc), "account_last4": ncrp.last4(acc)}
        for col, field in (("Account Open Date", "open_date"),
                           ("Last Mobile Change Date", "mobile_change_date"),
                           ("Last Email Change Date", "email_change_date"),
                           ("Reactivated From Dormant Date", "reactivated_date")):
            rec[field] = ncrp.parse_date(r[col])[0]
        rec["device_key"] = tagged(key, "device", r["Device ID"])
        rec["phone_key"] = tagged(key, "phone", ncrp.clean_number(r["Mobile Number"]))
        rec["ip_key"] = tagged(key, "ip", r["IP Address"])
        out.append(rec)
    # One row per account: the last one in the file wins.
    recs = list({r["account_key"]: r for r in out}.values())
    return recs, {"rows": len(df), "unreadable_accounts": unreadable,
                  "no_open_date": sum(1 for r in recs if r["open_date"] is None)}


def main(path):
    from dotenv import load_dotenv
    import psycopg2
    from psycopg2.extras import execute_values

    load_dotenv(HERE / ".env")
    key = os.getenv("ARGUS_HASH_KEY")
    if not key or len(key) < 32:
        sys.exit("ARGUS_HASH_KEY is missing or shorter than 32 characters in ingest/.env.")
    df, dropped = read_profiles(path)
    recs, stats = transform(df, key.encode("utf-8"))
    print(f"Read {stats['rows']} rows from {Path(path).name}: {len(recs)} accounts")
    if dropped:
        print("Columns dropped, never stored: " + ", ".join(dropped))
    if stats["unreadable_accounts"]:
        print(f"Rows without a readable account number (skipped): {stats['unreadable_accounts']}")

    conn = psycopg2.connect(host=os.getenv("DB_HOST"), port=os.getenv("DB_PORT"),
                            dbname=os.getenv("DB_NAME"), user=os.getenv("DB_USER"),
                            password=os.getenv("DB_PASSWORD"))
    cur = conn.cursor()
    cur.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
    batch_id = "PROF_" + datetime.now().strftime("%Y%m%d%H%M%S")
    score = round(100 * (1 - stats["no_open_date"] / max(len(recs), 1)), 1)
    cur.execute("INSERT INTO ingestion_batches (batch_id, source_label, row_count, dq_score, "
                "maker_id, checker_id, checker_status, notes) "
                "VALUES (%s, %s, %s, %s, %s, NULL, 'pending', %s)",
                (batch_id, SOURCE_LABEL, len(recs), score, MAKER_ID,
                 "Phase 8 account profile load"))
    execute_values(cur, f"INSERT INTO account_profiles (batch_id, {', '.join(COLUMNS)}) VALUES %s",
                   [tuple([batch_id] + [r[c] for c in COLUMNS]) for r in recs], page_size=1000)
    cur.execute("SELECT this_hash FROM audit_log ORDER BY log_id DESC LIMIT 1")
    last = cur.fetchone()
    prev_hash = last[0] if last else ncrp.GENESIS_HASH
    event_type, stamp = "ingest", datetime.now().isoformat()
    this_hash = hashlib.sha256(f"{prev_hash}{batch_id}{event_type}{len(recs)}{stamp}".encode()).hexdigest()
    cur.execute("INSERT INTO audit_log (prev_hash, this_hash, event_type, batch_id, event_timestamp) "
                "VALUES (%s, %s, %s, %s, %s)", (prev_hash, this_hash, event_type, batch_id, stamp))
    conn.commit()
    conn.close()
    print(f"dq_score: {score} (accounts with an opening date)")
    print(f"audit_log: prev_hash={prev_hash[:12]}...  this_hash={this_hash[:12]}...")
    print(f"Done. Batch {batch_id} is 'pending' until it is approved.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python load_account_profile.py <profile file .xlsx or .csv>")
    main(sys.argv[1])
