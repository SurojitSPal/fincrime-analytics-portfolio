"""ARGUS Phase 5: one-command setup, run from Anaconda Prompt.

    cd <repo>\\argus
    python phase5_apply.py

You type the postgres (superuser) password ONCE. Nothing is echoed, logged or stored.
The script then does everything in docs/PHASE5_RUNBOOK.md:

  0  backup (pg_dump)            5  create the three role passwords (random, written ONLY
  1  apply schema_phase5.sql        into gitignored .env files; never printed)
  2  apply roles_phase5.sql      6  prove role separation with real forbidden writes
  3  switch .env files to roles  7  review batches (approve data batch, reject empty reloads)
  4  verify the audit chain      8  scorer under the gate, then report + verify-report

Safe to re-run: the migrations are idempotent, a decided batch is skipped, role passwords
are regenerated and the .env files rewritten. Old .env files are copied to
~/argus_env_backup_phase5/ (outside the repo) before the first change.

Synthetic data only. Outputs are investigative leads, never verdicts.
"""

import argparse
import getpass
import glob
import os
import secrets
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import psycopg2
from psycopg2 import sql

ROOT = Path(__file__).resolve().parent
ROLES = ("argus_maker", "argus_checker", "argus_reporter")
BACKUP_DIR = Path.home() / "argus_env_backup_phase5"


def say(msg=""):
    print(msg, flush=True)


def step(n, title):
    say(f"\n=== {n}. {title} " + "=" * max(3, 60 - len(title)))


def die(msg):
    say(f"\nSTOPPED: {msg}")
    sys.exit(1)


# ---------------------------------------------------------------- .env helpers
def parse_env(path):
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip("'\"")
    return out


def update_env(path, updates):
    """Set keys, keep every other line, normalise leading spaces on the keys we touch."""
    lines = path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []
    seen = set()
    new = []
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line and not line.strip().startswith("#") else None
        if key in updates:
            new.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            new.append(line)
    for key, val in updates.items():
        if key not in seen:
            new.append(f"{key}={val}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(new) + "\n", encoding="utf-8")


def connect(host, port, dbname, user, password):
    return psycopg2.connect(host=host, port=port, dbname=dbname, user=user, password=password)


def run_py(script, cwd, args=()):
    r = subprocess.run([sys.executable, script, *args], cwd=str(cwd), capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def indent(text, n=4):
    return "\n".join(" " * n + ln for ln in text.strip().splitlines())


# ---------------------------------------------------------------- steps
def find_pg_dump():
    found = shutil.which("pg_dump")
    if found:
        return found
    for pattern in (r"C:\Program Files\PostgreSQL\*\bin\pg_dump.exe",
                    r"C:\Program Files (x86)\PostgreSQL\*\bin\pg_dump.exe"):
        hits = sorted(glob.glob(pattern), reverse=True)
        if hits:
            return hits[0]
    return None


def do_backup(host, port, dbname, pw):
    exe = find_pg_dump()
    target = Path.home() / f"argus_before_phase5_{datetime.now():%Y%m%d_%H%M%S}.dump"
    if not exe:
        say("  pg_dump not found. No backup was made.")
        if input("  Continue WITHOUT a backup? type YES to continue: ").strip() != "YES":
            die("backup required; install/locate pg_dump or re-run and type YES.")
        return
    env = dict(os.environ, PGPASSWORD=pw)
    r = subprocess.run([exe, "-h", host, "-p", str(port), "-U", "postgres", "-d", dbname,
                        "-F", "c", "-f", str(target)], env=env, capture_output=True, text=True)
    if r.returncode != 0:
        die("backup failed: " + r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "backup failed")
    say(f"  Backup written: {target}  ({target.stat().st_size:,} bytes)")


def apply_sql_file(conn, path):
    text = path.read_text(encoding="utf-8")
    if any(ln.lstrip().startswith("\\") for ln in text.splitlines()):
        die(f"{path.name} contains psql meta-commands; apply it from the SQL Shell instead.")
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(text)
    say(f"  Applied {path.name}")


def set_role_passwords(conn):
    pws = {}
    conn.autocommit = True
    with conn.cursor() as cur:
        for role in ROLES:
            pws[role] = secrets.token_urlsafe(24)
            cur.execute(sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                sql.Identifier(role), sql.Literal(pws[role])))
    say("  Passwords set for argus_maker, argus_checker, argus_reporter (random, not shown).")
    return pws


def switch_env_files(host, port, dbname, pws):
    BACKUP_DIR.mkdir(exist_ok=True)
    for sub in ("ingest", "analysis", "app"):
        src = ROOT / sub / ".env"
        dst = BACKUP_DIR / f"{sub}.env"
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)
    base = {"DB_HOST": host, "DB_PORT": str(port), "DB_NAME": dbname}
    plan = {
        "ingest": "argus_maker",
        "analysis": "argus_maker",
        "governance": "argus_checker",
        "reporting": "argus_reporter",
    }
    for sub, role in plan.items():
        update_env(ROOT / sub / ".env", {**base, "DB_USER": role, "DB_PASSWORD": pws[role]})
        say(f"  {sub}/.env -> DB_USER={role}")
    say(f"  Previous .env files copied to {BACKUP_DIR} (outside the repo; delete when done).")


def expect_refused(label, fn):
    try:
        fn()
    except psycopg2.Error as exc:
        first = str(exc).strip().splitlines()[0]
        say(f"  PASS  {label}\n          refused: {first[:90]}")
        return True
    say(f"  FAIL  {label} -- the database ALLOWED it")
    return False


def role_tests(host, port, dbname, pws, app_env):
    ok = True

    def as_role(user, password, stmt, params=None):
        conn = connect(host, port, dbname, user, password)
        try:
            with conn.cursor() as cur:
                cur.execute(stmt, params)
        finally:
            conn.rollback()
            conn.close()

    batch_sql = "UPDATE ingestion_batches SET checker_status='approved' WHERE false"
    # statements below touch no rows or are rolled back; refusals happen on privileges / policy
    ok &= expect_refused("maker cannot set checker_status (segregation of duties)",
                         lambda: as_role("argus_maker", pws["argus_maker"],
                                         "UPDATE ingestion_batches SET checker_status='approved'"))
    ok &= expect_refused("maker cannot write a batch_approved audit event",
                         lambda: as_role("argus_maker", pws["argus_maker"],
                                         "INSERT INTO audit_log (prev_hash, this_hash, event_type, hash_version) "
                                         "VALUES ('x','y','batch_approved',2)"))
    ok &= expect_refused("checker cannot write an ingest audit event",
                         lambda: as_role("argus_checker", pws["argus_checker"],
                                         "INSERT INTO audit_log (prev_hash, this_hash, event_type, hash_version) "
                                         "VALUES ('x','y','ingest',2)"))
    ok &= expect_refused("checker cannot delete audit rows",
                         lambda: as_role("argus_checker", pws["argus_checker"], "DELETE FROM audit_log"))
    ok &= expect_refused("reporter cannot approve a batch",
                         lambda: as_role("argus_reporter", pws["argus_reporter"],
                                         "UPDATE ingestion_batches SET checker_status='approved'"))
    if app_env.get("APP_DB_USER") and app_env.get("APP_DB_PASSWORD"):
        ok &= expect_refused("read-only app role cannot write the audit log",
                             lambda: as_role(app_env["APP_DB_USER"], app_env["APP_DB_PASSWORD"],
                                             "INSERT INTO audit_log (prev_hash, this_hash, event_type, hash_version) "
                                             "VALUES ('x','y','ingest',2)"))
        try:
            as_role(app_env["APP_DB_USER"], app_env["APP_DB_PASSWORD"], "SELECT count(*) FROM audit_log")
            as_role(app_env["APP_DB_USER"], app_env["APP_DB_PASSWORD"], "SELECT count(*) FROM ingestion_batches")
            say("  PASS  read-only app role can read audit_log and ingestion_batches (needed by the Governance page)")
        except psycopg2.Error as exc:
            ok = False
            say(f"  FAIL  app role cannot read governance tables: {str(exc).splitlines()[0]}")
    else:
        say("  SKIP  app role tests (no APP_DB_USER/APP_DB_PASSWORD in app/.env)")
    return ok


def grant_app_role(conn, app_user):
    """The Governance page needs SELECT on three more tables. roles_phase5.sql grants these to
    argus_app by name; if the app uses a differently named role, grant here."""
    if not app_user or app_user == "argus_app":
        return
    conn.autocommit = True
    with conn.cursor() as cur:
        for t in ("audit_log", "ingestion_batches", "run_annotations"):
            cur.execute(sql.SQL("GRANT SELECT ON {} TO {}").format(sql.Identifier(t), sql.Identifier(app_user)))
        cur.execute(sql.SQL("GRANT SELECT ON run_manifest TO {}").format(sql.Identifier(app_user)))
    say(f"  Granted SELECT on governance tables to {app_user}")


def review_batches(conn, checker):
    """Decide each batch from what is ATTACHED to it, not from the recorded row_count (early loader
    versions recorded 0). Batches carrying data are approved (a wrongly rejected one is reopened
    first); batches carrying nothing are rejected. Decided batches are never touched twice."""
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT b.batch_id, b.row_count, b.checker_status,
                   (SELECT count(*) FROM accounts a WHERE a.first_seen_batch_id = b.batch_id) +
                   (SELECT count(*) FROM complaints c WHERE c.batch_id = b.batch_id) +
                   (SELECT count(*) FROM complaint_hops h WHERE h.batch_id = b.batch_id)
              FROM ingestion_batches b ORDER BY b.loaded_at
            """
        )
        batches = cur.fetchall()
    gov = ROOT / "governance"

    def call(args):
        code, out = run_py("review_batch.py", gov, args)
        last = out.strip().splitlines()[-1] if out.strip() else ""
        say(f"  {args[0]:7} {args[1]} -> {'OK' if code == 0 else 'REFUSED'}: {last}")
        if code != 0:
            say(indent(out, 8))
        return code == 0

    for batch_id, rows, status, attached in batches:
        say(f"  {batch_id}: recorded rows {rows}, attached rows {attached}, status {status}")
        if status == "approved":
            continue
        if attached > 0 and status == "rejected":
            if not call(["reopen", batch_id, "--checker", checker, "--reason",
                         "Rejected in error: the batch carries data but the early loader recorded row_count 0"]):
                continue
            status = "pending"
        if attached > 0 and status == "pending":
            call(["approve", batch_id, "--checker", checker, "--reason",
                  f"Seed dataset ({attached} rows attached) loaded in Phase 1-2 and reconciled; "
                  "batch pre-dates DQ scoring and Phase 5 gating"])
        elif attached == 0 and status == "pending":
            call(["reject", batch_id, "--checker", checker, "--reason",
                  "Duplicate-only reload, no data attached"])
        else:
            say(f"  {batch_id}: left as {status}")


def main():
    ap = argparse.ArgumentParser(description="ARGUS Phase 5 one-command setup")
    ap.add_argument("--checker", default="surojit", help="id recorded as the reviewer (default: surojit)")
    ap.add_argument("--prepared-by", default="surojit", help="name printed on the report")
    ap.add_argument("--skip-backup", action="store_true", help="do not run pg_dump")
    ap.add_argument("--host"), ap.add_argument("--port"), ap.add_argument("--dbname")
    ap.add_argument("--password-env", default="ARGUS_PG_SUPERUSER_PASSWORD",
                    help="read the postgres password from this environment variable instead of prompting")
    args = ap.parse_args()

    for mod in ("jinja2", "networkx", "dotenv"):
        try:
            __import__(mod)
        except ImportError:
            die(f"python package '{mod}' is missing. Run: pip install {'python-dotenv' if mod == 'dotenv' else mod}")

    existing = {**parse_env(ROOT / "ingest" / ".env")}
    host = args.host or existing.get("DB_HOST", "localhost")
    port = args.port or existing.get("DB_PORT", "5432")
    dbname = args.dbname or existing.get("DB_NAME", "argus")
    app_env = parse_env(ROOT / "app" / ".env")

    say("ARGUS Phase 5 setup. Synthetic data only. Investigative leads, never verdicts.")
    say(f"Target database: {dbname} on {host}:{port}")
    pw = os.environ.get(args.password_env) or getpass.getpass("Enter the postgres superuser password (hidden): ")

    try:
        su = connect(host, port, dbname, "postgres", pw)
    except psycopg2.Error as exc:
        die("could not connect as postgres: " + str(exc).strip().splitlines()[0])
    pw_used = pw

    step(0, "Backup")
    if args.skip_backup:
        say("  skipped (--skip-backup)")
    else:
        do_backup(host, port, dbname, pw_used)

    step(1, "Migration (schema_phase5.sql)")
    apply_sql_file(su, ROOT / "sql" / "schema_phase5.sql")

    step(2, "Roles + row-level security (roles_phase5.sql)")
    apply_sql_file(su, ROOT / "sql" / "roles_phase5.sql")
    grant_app_role(su, app_env.get("APP_DB_USER"))

    step(3, "Role passwords and .env files")
    pws = set_role_passwords(su)
    switch_env_files(host, port, dbname, pws)
    say("  From now on the loader, scorer, review and report tools run as their own limited roles.")

    step(4, "Role separation: real forbidden writes")
    ok = role_tests(host, port, dbname, pws, app_env)
    if not ok:
        die("a role test failed. Do not continue; send the output above to Claude.")

    step(5, "Audit chain check (before any Phase 5 event)")
    code, out = run_py("audit_chain.py", ROOT / "governance", ["--verify"])
    say(indent(out))
    if code != 0:
        die("the existing audit chain does not verify. Do not continue; send this output to Claude.")

    step(6, "Review batches (maker-checker)")
    review_batches(su, args.checker)
    code, out = run_py("review_batch.py", ROOT / "governance", ["list"])
    say(indent(out))

    step(7, "Scoring run under the approval gate")
    code, out = run_py("score_network.py", ROOT / "analysis")
    say(indent("\n".join(out.strip().splitlines()[-25:])))
    if code != 0:
        die("scorer failed; output above.")
    with su.cursor() as cur:
        cur.execute("SELECT max(run_id) FROM run_manifest")
        run_id = cur.fetchone()[0]
        cur.execute("SELECT method_version, accounts_scored, hubs_identified FROM run_manifest WHERE run_id=%s",
                    (run_id,))
        meth, n_acc, n_hub = cur.fetchone()
    say(f"  New run id {run_id}: method {meth}, accounts {n_acc}, hubs {n_hub}")

    step(8, "Lead-pack report + integrity check")
    code, out = run_py("generate_report.py", ROOT / "reporting",
                       ["--run-id", str(run_id), "--prepared-by", args.prepared_by])
    say(indent(out))
    if code != 0:
        die("report generation failed; output above.")
    files = sorted((ROOT / "reports").glob(f"*run{run_id}_*.html"), key=lambda p: p.stat().st_mtime)
    if files:
        code, out = run_py("generate_report.py", ROOT / "reporting", ["--verify-report", str(files[-1])])
        say(indent(out))

    step(9, "Final chain verification")
    code, out = run_py("audit_chain.py", ROOT / "governance", ["--verify"])
    say(indent(out))
    su.close()

    say("\nDONE. What is left for you:")
    say("  1. cd app  then  streamlit run app.py  (open the Governance page, press 'Verify chain now')")
    say("  2. GitHub Desktop: commit and push (see docs/PHASE5_RUNBOOK.md section 11). Never commit .env or reports/.")
    say(f"  3. Report file(s): {ROOT / 'reports'}")


if __name__ == "__main__":
    main()
