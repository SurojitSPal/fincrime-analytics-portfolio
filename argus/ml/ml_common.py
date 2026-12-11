"""
ARGUS Phase 8 - shared plumbing for the ml/ scripts (where rows come from,
the database connection, run records and the hash chain).

You never run this file. The scripts that use it are:
    train_risk_model.py   score_accounts.py   record_reviews.py
    validate_risk_model.py   verify_ai_chain.py
"""
import hashlib
import json
import os
import warnings
warnings.filterwarnings("ignore", message="pandas only supports SQLAlchemy")
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ML_DIR = Path(__file__).resolve().parent
ARGUS_DIR = ML_DIR.parent
APP_DIR = ARGUS_DIR / "app"
INGEST_DIR = ARGUS_DIR / "ingest"
MODELS_DIR = ML_DIR / "models"
REPORTS_DIR = ARGUS_DIR / "reports"
AI_TABLES = ("ai_model_runs", "ai_risk_scores", "ai_analyst_reviews", "ai_audit_chain",
             "account_profiles")
CURRENT_MODEL = MODELS_DIR / "current_model.json"
LOCAL_RUN_LOG = MODELS_DIR / "run_log.csv"
GENESIS_HASH = "0" * 64

for p in (APP_DIR, INGEST_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import ai_risk_score as ai          # noqa: E402
import ncrp_analysis as na          # noqa: E402


def env():
    from dotenv import load_dotenv
    load_dotenv(INGEST_DIR / ".env")
    return os.environ


def hash_key():
    key = env().get("ARGUS_HASH_KEY")
    if not key or len(key) < 32:
        sys.exit("ARGUS_HASH_KEY is missing or shorter than 32 characters in ingest/.env. "
                 "See PHASE7_RUNBOOK.md, step 3.")
    return key.encode("utf-8")


def connect():
    import psycopg2
    e = env()
    conn = psycopg2.connect(host=e.get("DB_HOST"), port=e.get("DB_PORT"), dbname=e.get("DB_NAME"),
                            user=e.get("DB_USER"), password=e.get("DB_PASSWORD"))
    # Creating tables is the database owner's job, not the maker's (Phase 5 roles).
    cur = conn.cursor()
    missing = []
    for table in AI_TABLES:
        cur.execute("SELECT to_regclass(%s)", (f"public.{table}",))
        if cur.fetchone()[0] is None:
            missing.append(table)
    conn.rollback()
    if missing:
        conn.close()
        sys.exit("Missing database table(s): " + ", ".join(missing) + ". Run sql/schema_phase8.sql "
                 "once as the postgres user. See PHASE8_RUNBOOK.md, step 5.")
    return conn


ROW_COLUMNS = ["ack_no", "fraud_type", "transaction_date", "complaint_date", "layer",
               "account_key", "account_last4", "utr_key", "transaction_amount",
               "disputed_amount", "action", "to_account_key", "to_utr_key", "to_amount", "ifsc"]


def rows_from_db(conn, include_pending=False):
    """Rows of NCRP batches. Approved batches only unless include_pending."""
    status = "('approved', 'pending')" if include_pending else "('approved')"
    q = (f"SELECT r.batch_id, {', '.join('r.' + c for c in ROW_COLUMNS)} FROM ncrp_rows r "
         "JOIN ingestion_batches b ON b.batch_id = r.batch_id "
         f"WHERE b.source_label = 'ncrp_dump_v1' AND b.checker_status IN {status}")
    rows = pd.read_sql(q, conn)
    for c in ("transaction_amount", "disputed_amount", "to_amount"):
        rows[c] = pd.to_numeric(rows[c], errors="coerce")
    source = ", ".join(sorted(rows["batch_id"].unique())) if len(rows) else "(none)"
    return rows, source


def rows_from_files(paths):
    """Read dump files the way the Phase 7 loader does, without storing anything."""
    import load_ncrp_dump as loader
    key = hash_key()
    recs = []
    for p in paths:
        r, _ = loader.transform(loader.read_dump(p), key)
        recs += r
    rows = pd.DataFrame(recs)
    # The same dump line loaded twice counts once, as in the database.
    rows = rows.drop_duplicates("row_fingerprint")
    return rows, ", ".join(Path(p).name for p in paths)


def get_rows(args):
    """--files given: read the files. Otherwise: the database."""
    groups = na.load_action_groups(na.DEFAULT_GROUPS_FILE)
    if args.files:
        rows, source = rows_from_files(args.files)
        conn = None
    else:
        conn = connect()
        rows, source = rows_from_db(conn, getattr(args, "include_pending", False))
    if rows.empty:
        sys.exit("No NCRP rows found. Load and approve a dump first (PHASE7_RUNBOOK.md), "
                 "or pass --files.")
    prepared = ai.prepare(rows, groups)
    dropped = int(prepared["complaint_date"].isna().sum())
    prepared = prepared[prepared["complaint_date"].notna()]
    if dropped:
        print(f"Note: {dropped} row(s) have no readable Complaint Date and are left out.")
    return prepared, source, conn


# ---------------------------------------------------------------------------
# Version 2: account profiles and analyst feedback
# ---------------------------------------------------------------------------
PROFILE_COLUMNS = ["account_key", "open_date", "mobile_change_date", "email_change_date",
                   "reactivated_date", "device_key", "phone_key", "ip_key"]


def profiles_from_db(conn, include_pending=False):
    """Approved account profile batches; for each account the latest batch wins."""
    status = "('approved', 'pending')" if include_pending else "('approved')"
    try:
        p = pd.read_sql(
            f"SELECT b.loaded_at, {', '.join('p.' + c for c in PROFILE_COLUMNS)} "
            "FROM account_profiles p JOIN ingestion_batches b ON b.batch_id = p.batch_id "
            f"WHERE b.source_label = 'account_profile_v1' AND b.checker_status IN {status}", conn)
    except Exception:
        conn.rollback()
        return None
    if p.empty:
        return None
    return p.sort_values("loaded_at").drop_duplicates("account_key", keep="last")[PROFILE_COLUMNS]


def profiles_from_file(path):
    import load_account_profile as lp
    df, _ = lp.read_profiles(path)
    recs, _ = lp.transform(df, hash_key())
    return pd.DataFrame(recs)[PROFILE_COLUMNS]


def get_profiles(args, conn):
    """--profiles file, else approved profile batches in the database, else none."""
    if getattr(args, "no_profiles", False):
        return None, "none (switched off)"
    if getattr(args, "profiles", None):
        return profiles_from_file(args.profiles), Path(args.profiles).name
    if conn is not None:
        p = profiles_from_db(conn, getattr(args, "include_pending", False))
        if p is not None:
            return p, f"{len(p)} account profiles from the database"
    return None, "none found: scoring on money behaviour only"


def feedback_from_db(conn):
    """Every analyst decision recorded so far (the latest per account)."""
    f = pd.read_sql("SELECT account_key, decision, recorded_at FROM ai_analyst_reviews "
                    "ORDER BY recorded_at", conn)
    return f.drop_duplicates("account_key", keep="last")


def feedback_from_files(paths):
    f = pd.concat([pd.read_csv(p, dtype=str) for p in paths])
    return f[["account_key", "decision"]].drop_duplicates("account_key", keep="last")


def new_run_id(kind):
    return f"{kind.upper()}_{datetime.now().strftime('%Y%m%d%H%M%S')}"


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def append_local_log(record):
    """Every run is also written to ml/models/run_log.csv, database or not."""
    MODELS_DIR.mkdir(exist_ok=True)
    row = pd.DataFrame([{k: (json.dumps(v) if isinstance(v, (dict, list)) else v)
                         for k, v in record.items()}])
    row.to_csv(LOCAL_RUN_LOG, mode="a", index=False, header=not LOCAL_RUN_LOG.exists())


def write_run(conn, record, content_sha):
    """Insert the run record and add a link to the AI hash chain."""
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO ai_model_runs (run_id, run_kind, model_version, model_file_sha256, source, "
        "data_from, data_to, settings_json, results_json, run_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (record["run_id"], record["run_kind"], record["model_version"], record["model_file_sha256"],
         record["source"][:200], record.get("data_from"), record.get("data_to"),
         json.dumps(record["settings"]), json.dumps(record.get("results")), record["run_by"]))
    chain_append(cur, record["run_kind"], record["run_id"], content_sha)


def chain_append(cur, event_type, run_id, content_sha):
    cur.execute("SELECT this_hash FROM ai_audit_chain ORDER BY log_id DESC LIMIT 1")
    last = cur.fetchone()
    prev = last[0] if last else GENESIS_HASH
    stamp = datetime.now().isoformat()
    this = hashlib.sha256(f"{prev}{event_type}{run_id}{content_sha}{stamp}".encode()).hexdigest()
    cur.execute("INSERT INTO ai_audit_chain (prev_hash, this_hash, event_type, run_id, content_sha, "
                "event_at) VALUES (%s, %s, %s, %s, %s, %s)",
                (prev, this, event_type, run_id, content_sha, stamp))
    print(f"ai_audit_chain: prev_hash={prev[:12]}...  this_hash={this[:12]}...")


def chain_verify(conn):
    """Recompute every link. Returns (ok, message)."""
    links = pd.read_sql("SELECT * FROM ai_audit_chain ORDER BY log_id", conn)
    prev = GENESIS_HASH
    for r in links.itertuples():
        expect = hashlib.sha256(f"{prev}{r.event_type}{r.run_id}{r.content_sha}{r.event_at}"
                                .encode()).hexdigest()
        if r.prev_hash != prev or r.this_hash != expect:
            return False, f"Chain broken at log_id {r.log_id} (run {r.run_id})."
        prev = r.this_hash
    return True, f"AI audit chain intact: {len(links)} link(s)."


def scores_content_sha(conn, run_id):
    """Fingerprint of what a scoring run stored, so the chain can check it later."""
    t = pd.read_sql("SELECT account_key, score, band, rule_status FROM ai_risk_scores "
                    "WHERE run_id = %(r)s ORDER BY account_key", conn, params={"r": run_id})
    return sha256_text(t.to_csv(index=False))


def reviews_content_sha(conn, run_id):
    t = pd.read_sql("SELECT account_key, analyst_id, checks_ticked, rating_pct, decision "
                    "FROM ai_analyst_reviews WHERE score_run_id = %(r)s ORDER BY account_key",
                    conn, params={"r": run_id})
    return sha256_text(t.to_csv(index=False))


def load_model(path=CURRENT_MODEL):
    path = Path(path)
    if not path.exists():
        sys.exit(f"No model file at {path}. Run train_risk_model.py first.")
    return json.loads(path.read_text(encoding="utf-8")), path
