"""ARGUS lead-pack generator (Phase 5).

Audience and purpose (design spec, call 1): an INVESTIGATOR / MLRO "lead pack" for
one scoring run: top hubs, device clusters, run provenance, caveats. It is not an
STR and not a board MI pack. Everything in it is an investigative lead, never a
verdict. Synthetic data only.

Run as the argus_reporter database role (its own .env in this folder):

    python generate_report.py --run-id 6 --prepared-by surojit
    python generate_report.py --verify-report reports/ARGUS_leadpack_run6_20261205_221500.html
    python generate_report.py --list-runs

What it guarantees
------------------
  * reads STORED results only (never recomputes a score), so the report and the
    app can never disagree about a run;
  * refuses a run that carries any annotation flag (obsolete method, unreliable
    device clusters, stale label, pre-gating), has no recorded parameters, or
    includes a batch that is not approved;
  * refuses to run if the audit chain does not verify;
  * SHA-256 of the exact file bytes is appended to audit_log (event report_generated,
    tied to the run_id) in the same transaction that finishes the file. A file
    cannot contain its own hash, so the hash lives in the database and on the
    console; the file carries the chain head hash from just BEFORE its own event.

Report format (call 5): single self-contained HTML. A browser print-to-PDF copy is a
convenience copy and is NOT covered by the hash.
"""

import argparse
import hashlib
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psycopg2
from dotenv import load_dotenv
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from governance import audit_chain, config

load_dotenv()

HERE = Path(__file__).resolve().parent
TEMPLATE_DIR = HERE / "templates"
TEMPLATE_NAME = "lead_pack.html.j2"
TEMPLATE_VERSION = "lead_pack_v1"
DEFAULT_OUT_DIR = HERE.parent / "reports"
CHI_SQUARE_CRITICAL_DF8_P05 = 15.507   # first-digit Benford test: 9 digits, 8 degrees of freedom


class ReportRefused(Exception):
    """A deliberate refusal. The message is shown to the person running the command."""


def get_connection():
    return psycopg2.connect(
        host=os.getenv("DB_HOST"), port=os.getenv("DB_PORT"), dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"), password=os.getenv("DB_PASSWORD"),
    )


def f(value):
    return None if value is None else float(value)


def format_duration(seconds):
    if seconds is None:
        return "n/a"
    seconds = int(round(float(seconds)))
    if seconds < 60:
        return f"{seconds} s"
    minutes, _ = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes} min"
    hours, minutes = divmod(minutes, 60)
    if hours < 48:
        return f"{hours} h {minutes:02d} min"
    days, hours = divmod(hours, 24)
    return f"{days} d {hours} h"


# ---------------------------------------------------------------------------
# Gathering (read-only SQL against STORED results)
# ---------------------------------------------------------------------------
def build_context(conn, run_id, prepared_by, chain):
    cur = conn.cursor()

    cur.execute(
        "SELECT run_id, run_timestamp, batches_included, accounts_scored, hubs_identified, "
        "method_version, params FROM run_manifest WHERE run_id = %s", (run_id,))
    row = cur.fetchone()
    if row is None:
        raise ReportRefused(f"Run {run_id} does not exist.")
    run = dict(zip(["run_id", "run_timestamp", "batches_included", "accounts_scored",
                    "hubs_identified", "method_version", "params"], row))

    cur.execute("SELECT flag, note FROM run_annotations WHERE run_id = %s ORDER BY annotation_id", (run_id,))
    flags = cur.fetchall()
    if flags:
        listing = "; ".join(f"{flag} ({note})" for flag, note in flags)
        raise ReportRefused(f"Run {run_id} is annotated and cannot be reported: {listing}. "
                            "Re-run the scorer on approved batches and report the new run.")
    if not run["params"]:
        raise ReportRefused(f"Run {run_id} has no recorded parameters (pre-Phase-5 run).")
    params = run["params"]

    cur.execute(
        "SELECT batch_id, loaded_at, source_label, row_count, dq_score, dq_completeness_pct, "
        "dq_referential_pct, dq_duplicate_pct, maker_id, checker_id, checker_status, reviewed_at, review_note "
        "FROM ingestion_batches WHERE batch_id = ANY(%s) ORDER BY loaded_at, batch_id",
        (run["batches_included"],))
    names = ["batch_id", "loaded_at", "source_label", "row_count", "dq_score", "dq_completeness_pct",
             "dq_referential_pct", "dq_duplicate_pct", "maker_id", "checker_id", "checker_status",
             "reviewed_at", "review_note"]
    batches = [dict(zip(names, r)) for r in cur.fetchall()]
    not_approved = [b["batch_id"] for b in batches if b["checker_status"] != "approved"]
    if not_approved or len(batches) != len(run["batches_included"]):
        raise ReportRefused(f"Run {run_id} includes batches that are not approved: {not_approved or 'missing batch rows'}.")
    for b in batches:
        b["dq_score"] = f(b["dq_score"])
        b["dq_completeness_pct"] = f(b["dq_completeness_pct"])
        b["dq_referential_pct"] = f(b["dq_referential_pct"])
        b["dq_duplicate_pct"] = f(b["dq_duplicate_pct"])
        b["self_reviewed"] = bool(b["maker_id"] and b["maker_id"] == b["checker_id"])
        b["components_recorded"] = b["dq_completeness_pct"] is not None
        # The solo-simulation label is shown as its own tag, so drop it from the free-text note.
        labels = (config.SELF_APPROVAL_LABEL, config.SELF_REJECTION_LABEL)
        b["review_text"] = "; ".join(p for p in (b["review_note"] or "").split("; ") if p and p not in labels)

    cur.execute(
        "SELECT account_id, mule_hub_score, fan_in_unique_count, fan_in_total_hops, "
        "distinct_complaint_count, min_drain_seconds FROM account_scores "
        "WHERE run_id = %s AND is_hub ORDER BY mule_hub_score DESC, account_id ASC", (run_id,))
    complaint_rule = params["hub_complaint_threshold"]
    score_rule = params["hub_score_threshold"]
    hubs = []
    for rank, (acc, score, senders, hops_in, complaints, drain) in enumerate(cur.fetchall(), start=1):
        by_count = complaints >= complaint_rule
        by_score = float(score) >= score_rule
        hubs.append({
            "rank": rank, "account_id": acc, "score": float(score), "senders": senders,
            "incoming_hops": hops_in, "complaints": complaints,
            "drain_text": format_duration(drain),
            "rule": "both" if (by_count and by_score) else ("complaint count" if by_count else "score"),
        })
    via_both = sum(1 for h in hubs if h["rule"] == "both")
    via_count_only = sum(1 for h in hubs if h["rule"] == "complaint count")
    via_score_only = sum(1 for h in hubs if h["rule"] == "score")

    cur.execute("SELECT count(*) FROM account_scores WHERE run_id = %s AND distinct_complaint_count > 0", (run_id,))
    active_accounts = cur.fetchone()[0]

    cur.execute(
        "SELECT device_cluster_id, device_cluster_size, array_agg(account_id ORDER BY account_id) "
        "FROM account_scores WHERE run_id = %s AND device_cluster_id IS NOT NULL "
        "GROUP BY device_cluster_id, device_cluster_size ORDER BY device_cluster_id", (run_id,))
    clusters = [{"cluster_id": c, "size": s, "accounts": a} for c, s, a in cur.fetchall()]

    cur.execute("SELECT sample_size, chi_square_stat, mad_score, conformity_level FROM benford_results WHERE run_id = %s", (run_id,))
    bf = cur.fetchone()
    benford = None
    if bf:
        chi, mad = float(bf[1]), float(bf[2])
        benford = {"n": bf[0], "chi": chi, "mad": mad, "level": bf[3],
                   "chi_critical": CHI_SQUARE_CRITICAL_DF8_P05,
                   "chi_exceeds": chi > CHI_SQUARE_CRITICAL_DF8_P05,
                   "mad_nonconforming": bf[3] in ("marginal", "nonconformity")}
        benford["disagree"] = benford["chi_exceeds"] != benford["mad_nonconforming"]

    cur.execute(
        "SELECT count(*), count(device_fingerprint), count(DISTINCT device_fingerprint) "
        "FROM complaint_hops WHERE batch_id = ANY(%s)", (run["batches_included"],))
    n_hops, n_device, n_device_distinct = cur.fetchone()
    cur.execute(
        "SELECT count(*) FROM (SELECT ip_address_hash FROM complaint_hops WHERE batch_id = ANY(%s) "
        "AND ip_address_hash IS NOT NULL GROUP BY ip_address_hash HAVING count(*) > 1) t",
        (run["batches_included"],))
    n_ip_repeated = cur.fetchone()[0]
    cur.execute(
        "SELECT count(*) FILTER (WHERE date_trunc('hour', txn_timestamp) = txn_timestamp) "
        "FROM complaint_hops WHERE batch_id = ANY(%s)", (run["batches_included"],))
    n_on_hour = cur.fetchone()[0]
    cur.close()

    hub_rate = (len(hubs) / active_accounts * 100) if active_accounts else 0.0
    return {
        "run": run, "params": params, "batches": batches, "hubs": hubs,
        "active_accounts": active_accounts, "hub_rate": hub_rate,
        "via_both": via_both, "via_count_only": via_count_only, "via_score_only": via_score_only,
        "clusters": clusters, "benford": benford,
        "device_evidence": {"hops": n_hops, "with_device": n_device, "distinct_devices": n_device_distinct,
                            "repeated_ip": n_ip_repeated},
        "on_hour_pct": (n_on_hour / n_hops * 100) if n_hops else 0.0,
        "chain": chain, "prepared_by": prepared_by,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "template_version": TEMPLATE_VERSION,
        "self_label": config.SELF_APPROVAL_LABEL,
    }


def render(context):
    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=True,
                      undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
    return env.get_template(TEMPLATE_NAME).render(**context)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
def cmd_generate(run_id, prepared_by, out_dir):
    conn = get_connection()
    out_path = None
    try:
        cur = conn.cursor()
        # Hold the chain lock from verification until commit, so the head hash printed
        # inside the report is exactly the prev_hash of this report's own audit event.
        audit_chain.lock_chain(cur)
        chain = audit_chain.verify_chain(conn)
        if not chain["ok"]:
            conn.rollback()
            print("REFUSED: the audit chain does not verify, so no report is produced.")
            audit_chain.print_result(chain)
            return 2

        context = build_context(conn, run_id, prepared_by, chain)
        data = render(context).encode("utf-8")
        sha256 = hashlib.sha256(data).hexdigest()

        out_dir.mkdir(parents=True, exist_ok=True)
        filename = f"ARGUS_leadpack_run{run_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html"
        out_path = out_dir / filename
        out_path.write_bytes(data)

        event = audit_chain.append_event(
            cur, "report_generated", run_id=run_id, payload_sha256=sha256, payload_ref=filename,
            actor=prepared_by,
            detail=f"format=html; template={TEMPLATE_VERSION}; hubs={len(context['hubs'])}; "
                   f"chain_head_before={chain['head_hash'][:16]}",
            row_count=len(context["hubs"]),
        )
        if event["prev_hash"] != chain["head_hash"]:
            raise RuntimeError("chain head moved while generating the report; nothing was recorded")
        conn.commit()
        cur.close()
    except ReportRefused as refusal:
        conn.rollback()
        print(f"REFUSED: {refusal}")
        return 3
    except Exception:
        conn.rollback()
        if out_path is not None and out_path.exists():
            out_path.unlink()          # never leave an unrecorded report file behind
        raise
    finally:
        conn.close()

    print(f"Report written: {out_path}")
    print(f"SHA-256        : {sha256}")
    print(f"audit_log #{event['log_id']}: report_generated for run {run_id}")
    print(f"Chain head before this event: {chain['head_hash']}")
    print("Verify any time with:  python generate_report.py --verify-report <file>")
    return 0


def cmd_verify_report(path):
    path = Path(path)
    if not path.is_file():
        print(f"No such file: {path}")
        return 1
    sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT log_id, run_id, payload_sha256, payload_ref, actor, event_timestamp FROM audit_log "
            "WHERE event_type = 'report_generated' AND (payload_sha256 = %s OR payload_ref = %s) "
            "ORDER BY log_id", (sha256, path.name))
        rows = cur.fetchall()
        cur.close()
        chain = audit_chain.verify_chain(conn)
    finally:
        conn.close()

    print(f"File   : {path.name}")
    print(f"SHA-256: {sha256}")
    exact = [r for r in rows if r[2] == sha256]
    if exact:
        log_id, run_id, _, ref, actor, ts = exact[0]
        print(f"MATCH: byte-identical to the report generated for run {run_id} by {actor} "
              f"at {ts:%Y-%m-%d %H:%M:%S} (audit_log #{log_id}).")
        if ref != path.name:
            print(f"  note: the file was renamed (recorded name: {ref}).")
        code = 0
    elif rows:
        log_id, run_id, recorded, ref, actor, ts = rows[0]
        print(f"NO MATCH: a report named {path.name} was generated for run {run_id} (audit_log #{log_id}),")
        print("          but this file's contents are different. It was modified after generation.")
        print(f"  recorded SHA-256: {recorded}")
        code = 4
    else:
        print("UNKNOWN: no audit record for this file. It was not produced by this system, or its record is gone.")
        code = 4
    if not chain["ok"]:
        print("WARNING: the audit chain itself does not verify, so the record above cannot be trusted.")
        audit_chain.print_result(chain)
        code = code or 2
    else:
        print(f"Audit chain verifies ({chain['rows']} rows). Head hash: {chain['head_hash']}")
    return code


def cmd_list_runs():
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT r.run_id, r.run_timestamp, r.method_version, r.hubs_identified, r.params IS NOT NULL, "
            "COALESCE((SELECT string_agg(flag, ',' ORDER BY flag) FROM run_annotations a WHERE a.run_id = r.run_id), '') "
            "FROM run_manifest r ORDER BY r.run_id")
        rows = cur.fetchall()
        cur.close()
    finally:
        conn.close()
    print(f"{'run':>4}  {'scored at':19}  {'method':10} {'hubs':>5}  reportable?")
    for run_id, ts, method, hubs, has_params, flags in rows:
        if flags:
            status = f"no - flagged: {flags}"
        elif not has_params:
            status = "no - no recorded parameters"
        else:
            status = "yes"
        print(f"{run_id:>4}  {ts:%Y-%m-%d %H:%M:%S}  {method:10} {hubs:>5}  {status}")
    return 0


def main():
    parser = argparse.ArgumentParser(description="ARGUS investigator / MLRO lead-pack generator")
    parser.add_argument("--run-id", type=int)
    parser.add_argument("--prepared-by", help="who is generating the report (recorded on the audit chain)")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    parser.add_argument("--verify-report", metavar="FILE")
    parser.add_argument("--list-runs", action="store_true")
    args = parser.parse_args()

    if args.list_runs:
        return cmd_list_runs()
    if args.verify_report:
        return cmd_verify_report(args.verify_report)
    if args.run_id is None or not args.prepared_by or not args.prepared_by.strip():
        parser.error("--run-id and --prepared-by are required to generate a report")
    return cmd_generate(args.run_id, args.prepared_by.strip(), Path(args.out_dir))


if __name__ == "__main__":
    sys.exit(main())
