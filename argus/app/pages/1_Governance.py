"""ARGUS governance page (Phase 5): four read-only panels.

  1. Audit-chain verifier      (button; recomputes every hash, bypasses the cache)
  2. Per-batch DQ components   (and the gate verdict each batch would get)
  3. Run history               (method version, parameters recorded?, annotation flags)
  4. Batch maker-checker status

This page runs as the read-only database role (argus_app). It can SHOW approvals and
reports; it cannot create them. Approving a batch and generating a report are
command-line tools under separate database roles (governance/review_batch.py,
reporting/generate_report.py). Synthetic data only; leads, not verdicts.
"""

import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

# pages/ -> app/ -> argus/ : make the shared governance package importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from governance import audit_chain, config, dq_gate  # noqa: E402
from db import get_connection, run_query              # noqa: E402

st.title("ARGUS governance")
st.caption(
    "Read-only view (database role argus_app). Approvals, rejections and reports are "
    "made by separate command-line tools under separate database roles; this page can "
    "only show their effect. Tables refresh within 60 s; the verifier below does not use that cache. "
    "Synthetic data | investigative leads, not verdicts"
)


def clean(value):
    return None if (value is None or (not isinstance(value, str) and pd.isna(value))) else value


# If the Phase 5 migration or the role grants are missing, say so plainly instead of crashing.
try:
    run_query("SELECT 1 FROM audit_log LIMIT 1")
    run_query("SELECT 1 FROM run_annotations LIMIT 1")
    run_query("SELECT dq_completeness_pct FROM ingestion_batches LIMIT 1")
except Exception as exc:
    st.error(
        "The governance tables are not readable by this app's database role. "
        "Run sql/schema_phase5.sql and sql/roles_phase5.sql as the postgres user, then reload. "
        f"(Database said: {str(exc).strip().splitlines()[0]})"
    )
    st.stop()


# ---------------------------------------------------------------------------
# 1. Audit-chain verifier
# ---------------------------------------------------------------------------
st.subheader("1. Audit-chain verifier")
st.caption(
    "Recomputes every hash from the stored fields and checks each link, each ingest row count, "
    "and that every batch's approved/rejected/pending status matches what the chain recorded. "
    "Tamper-evident, not tamper-proof: keep the head hash somewhere outside the database."
)

if st.button("Verify chain now"):
    try:
        conn = get_connection()
        try:
            st.session_state["chain_result"] = (audit_chain.verify_chain(conn), datetime.now())
        finally:
            conn.close()
    except Exception as exc:  # migration / grants not applied, DB down
        st.session_state["chain_result"] = (None, datetime.now())
        st.session_state["chain_error"] = str(exc).strip().splitlines()[0]

stored = st.session_state.get("chain_result")
if stored is None:
    st.info("Not verified in this session. Press the button.")
else:
    result, when = stored
    if result is None:
        st.error(f"Could not run the verifier: {st.session_state.get('chain_error', 'unknown error')}. "
                 "Check that the Phase 5 migration and role grants were applied.")
    else:
        if result["ok"]:
            st.success(f"Chain verified OK at {when:%H:%M:%S}: no tampering detected.")
        else:
            st.error(f"Chain verification FAILED at {when:%H:%M:%S}: {len(result['problems'])} problem(s).")
            for p in result["problems"]:
                where = f"log_id {p['log_id']}" if p["log_id"] is not None else "batch state"
                st.write(f"- **{p['kind']}** ({where}): {p['message']}")
        for w in result["warnings"]:
            st.warning(w)
        m1, m2, m3 = st.columns(3)
        m1.metric("Audit rows", result["rows"])
        m2.metric("Phase 2 recipe (v1)", result["v1_rows"])
        m3.metric("Phase 5 recipe (v2)", result["v2_rows"])
        st.caption("Chain head hash (record this outside the database):")
        st.code(result["head_hash"], language=None)

events = run_query(
    "SELECT log_id, event_type, batch_id, run_id, actor, hash_version, "
    "left(this_hash, 12) AS hash_start, event_timestamp "
    "FROM audit_log ORDER BY log_id DESC LIMIT 25"
)
st.caption("Latest 25 audit events")
st.dataframe(
    events.rename(columns={"log_id": "#", "event_type": "Event", "batch_id": "Batch", "run_id": "Run",
                           "actor": "Actor", "hash_version": "Hash v", "hash_start": "Hash (start)",
                           "event_timestamp": "When"}),
    hide_index=True,
)

reports = run_query(
    "SELECT log_id, run_id, payload_ref, payload_sha256, actor, event_timestamp "
    "FROM audit_log WHERE event_type = 'report_generated' ORDER BY log_id DESC LIMIT 20"
)
st.caption("Reports generated (the SHA-256 is the fingerprint of the exact file; check a copy with generate_report.py --verify-report)")
if reports.empty:
    st.write("No reports generated yet.")
else:
    st.dataframe(
        reports.rename(columns={"log_id": "#", "run_id": "Run", "payload_ref": "File",
                                "payload_sha256": "SHA-256", "actor": "Prepared by",
                                "event_timestamp": "When"}),
        hide_index=True,
    )

# ---------------------------------------------------------------------------
# 2. Per-batch DQ components
# ---------------------------------------------------------------------------
st.subheader("2. Per-batch data quality")
st.caption(
    "The composite is a plain average of completeness, referential integrity and (100 - duplicate rate), "
    "so one bad component can hide inside a decent-looking composite. The gate therefore tests the "
    "components as well. Batches loaded before Phase 5 have no stored components."
)

batches = run_query(
    "SELECT batch_id, loaded_at, row_count, dq_score, dq_completeness_pct, dq_referential_pct, "
    "dq_duplicate_pct, maker_id, checker_id, checker_status, reviewed_at, review_note, "
    "(SELECT count(*) FROM accounts a WHERE a.first_seen_batch_id = b.batch_id) + "
    "(SELECT count(*) FROM complaints c WHERE c.batch_id = b.batch_id) + "
    "(SELECT count(*) FROM complaint_hops h WHERE h.batch_id = b.batch_id) AS attached_rows "
    "FROM ingestion_batches b ORDER BY loaded_at"
)

if batches.empty:
    st.write("No batches loaded.")
else:
    rows = []
    for rec in batches.to_dict("records"):
        rec = {k: clean(v) for k, v in rec.items()}
        verdict = dq_gate.evaluate(rec)
        rows.append({
            "Batch": rec["batch_id"], "New rows": rec["row_count"], "Attached rows": int(rec["attached_rows"]),
            "Composite": None if rec["dq_score"] is None else float(rec["dq_score"]),
            "Completeness %": None if rec["dq_completeness_pct"] is None else float(rec["dq_completeness_pct"]),
            "Referential %": None if rec["dq_referential_pct"] is None else float(rec["dq_referential_pct"]),
            "Duplicate %": None if rec["dq_duplicate_pct"] is None else float(rec["dq_duplicate_pct"]),
            "Gate": verdict["verdict"],
            "Why": "; ".join(verdict["blocks"] + verdict["warns"]) or "-",
        })
    dq = pd.DataFrame(rows)
    st.dataframe(dq, hide_index=True)
    st.caption(
        f"Gate rules: BLOCK (reject only) if no new rows, completeness < {config.DQ_BLOCK_MIN_COMPLETENESS:.0f}%, "
        f"referential integrity < {config.DQ_BLOCK_MIN_REFERENTIAL:.0f}% or composite < {config.DQ_BLOCK_MIN_COMPOSITE:.0f}. "
        f"WARN (approve only with a stated reason) if composite < {config.DQ_WARN_MIN_COMPOSITE:.0f}, any duplicates, "
        "or components not recorded."
    )
    recorded = dq.dropna(subset=["Completeness %"]).copy()
    if not recorded.empty:
        recorded["Batch"] = recorded["Batch"].str.replace("BATCH_", "", regex=False)
        st.bar_chart(recorded.set_index("Batch")[["Completeness %", "Referential %", "Duplicate %"]])

# ---------------------------------------------------------------------------
# 3. Run history
# ---------------------------------------------------------------------------
st.subheader("3. Run history")
history = run_query(
    "SELECT r.run_id, r.run_timestamp, r.method_version, r.accounts_scored, r.hubs_identified, "
    "cardinality(r.batches_included) AS batches, r.params IS NOT NULL AS params_recorded, "
    "COALESCE((SELECT string_agg(a.flag, ', ' ORDER BY a.flag) FROM run_annotations a WHERE a.run_id = r.run_id), '') AS flags "
    "FROM run_manifest r ORDER BY r.run_id DESC"
)
history["Reportable"] = history.apply(
    lambda r: "yes" if (r["flags"] == "" and r["params_recorded"]) else "no", axis=1
)
st.dataframe(
    history.rename(columns={"run_id": "Run", "run_timestamp": "Scored at", "method_version": "Method",
                            "accounts_scored": "Accounts", "hubs_identified": "Hubs", "batches": "Batches",
                            "params_recorded": "Parameters recorded", "flags": "Flags"}),
    hide_index=True,
)
st.caption(
    "Flags are annotations, never edits: obsolete_method, device_unreliable, stale_label, pre_gating. "
    "Only runs without flags, scored under the approval gate, can be reported."
)
notes = run_query(
    "SELECT run_id, flag, note, created_by, created_at FROM run_annotations ORDER BY run_id DESC, annotation_id"
)
if not notes.empty:
    with st.expander("Annotation notes"):
        st.dataframe(
            notes.rename(columns={"run_id": "Run", "flag": "Flag", "note": "Note",
                                  "created_by": "By", "created_at": "When"}),
            hide_index=True,
        )

# ---------------------------------------------------------------------------
# 4. Batch maker-checker status
# ---------------------------------------------------------------------------
st.subheader("4. Batch maker-checker status")
if batches.empty:
    st.write("No batches loaded.")
else:
    counts = batches["checker_status"].value_counts()
    k1, k2, k3 = st.columns(3)
    k1.metric("Pending (not scored)", int(counts.get("pending", 0)))
    k2.metric("Approved (scored)", int(counts.get("approved", 0)))
    k3.metric("Rejected", int(counts.get("rejected", 0)))

    def separation(rec):
        if rec["checker_status"] == "pending" or clean(rec["checker_id"]) is None:
            return "-"
        if rec["maker_id"] == rec["checker_id"]:
            return "same person: " + config.SELF_APPROVAL_LABEL.split("(", 1)[1].rstrip(")")
        return "independent"

    mc = batches.copy()
    mc["Separation"] = mc.apply(separation, axis=1)
    st.dataframe(
        mc[["batch_id", "maker_id", "checker_id", "checker_status", "reviewed_at", "Separation", "review_note"]]
        .rename(columns={"batch_id": "Batch", "maker_id": "Maker", "checker_id": "Checker",
                         "checker_status": "Status", "reviewed_at": "Reviewed at", "review_note": "Decision note"}),
        hide_index=True,
    )
    st.caption(
        "Only approved batches enter a scoring run. A decision is final and is written to the audit chain "
        "in the same transaction. Separation shows whether the maker and checker were different people."
    )
