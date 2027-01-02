-- ============================================================================
-- ARGUS Phase 5 - database roles, grants and row-level security
--
-- Run as the postgres superuser, AFTER schema_phase5.sql:
--     psql -U postgres -d argus -f argus/sql/roles_phase5.sql
--
-- No passwords in this file. Set them interactively afterwards (never typed in a
-- command that gets logged):   \password argus_maker   (and the other three)
--
-- Who can do what (segregation of duties):
--   argus_maker    loads batches, runs the scorer. CANNOT approve a batch.
--   argus_checker  approves / rejects batches, annotates runs. CANNOT load data.
--   argus_reporter generates reports. Reads results, appends report events only.
--   argus_app      Streamlit app. Read-only. Created here if this computer does not have it yet.
-- Row-level security on audit_log means each role can append ONLY its own event
-- types, so the maker cannot write a forged "batch_approved" row.
-- Nobody except the superuser can UPDATE or DELETE audit_log rows.
--
-- HONEST LIMIT: the postgres superuser bypasses all of this. In a real bank the
-- DBA role is separated from the application owners and the chain head hash is
-- anchored outside the database.
-- ASCII only on purpose.
-- ============================================================================

-- 1. Create roles (idempotent). LOGIN, no password yet.
DO $$
DECLARE r TEXT;
BEGIN
    FOREACH r IN ARRAY ARRAY['argus_maker', 'argus_checker', 'argus_reporter']
    LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format('CREATE ROLE %I LOGIN', r);
        END IF;
    END LOOP;
END
$$;

-- 2. Start the three new roles from zero, then grant exactly what each needs.
REVOKE ALL ON ALL TABLES    IN SCHEMA public FROM argus_maker, argus_checker, argus_reporter;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM argus_maker, argus_checker, argus_reporter;

-- ---------------------------------------------------------------- argus_maker
GRANT SELECT ON accounts, complaints, complaint_hops, ingestion_batches,
                run_manifest, account_scores, benford_results, audit_log
      TO argus_maker;
GRANT INSERT ON accounts, complaints, complaint_hops,
                account_scores, benford_results, audit_log
      TO argus_maker;
-- Column-level INSERT: the maker can NOT supply checker_id / checker_status /
-- reviewed_at / review_note. Those columns can only take their defaults.
GRANT INSERT (batch_id, source_label, row_count, dq_score, maker_id, notes,
              dq_completeness_pct, dq_referential_pct, dq_duplicate_pct)
      ON ingestion_batches TO argus_maker;
GRANT UPDATE (row_count, dq_score, dq_completeness_pct, dq_referential_pct, dq_duplicate_pct)
      ON ingestion_batches TO argus_maker;
GRANT INSERT (run_timestamp, batches_included, accounts_scored, hubs_identified,
              method_version, params)
      ON run_manifest TO argus_maker;
GRANT UPDATE (accounts_scored, hubs_identified) ON run_manifest TO argus_maker;
GRANT USAGE ON SEQUENCE audit_log_log_id_seq, run_manifest_run_id_seq TO argus_maker;

-- -------------------------------------------------------------- argus_checker
GRANT SELECT ON ingestion_batches, audit_log, run_manifest, run_annotations,
      accounts, complaints, complaint_hops
      TO argus_checker;
-- The checker can change ONLY the review columns of a batch.
GRANT UPDATE (checker_id, checker_status, reviewed_at, review_note)
      ON ingestion_batches TO argus_checker;
GRANT INSERT ON audit_log, run_annotations TO argus_checker;
GRANT USAGE ON SEQUENCE audit_log_log_id_seq, run_annotations_annotation_id_seq
      TO argus_checker;

-- ------------------------------------------------------------- argus_reporter
GRANT SELECT ON run_manifest, account_scores, benford_results, ingestion_batches,
                complaint_hops, audit_log, run_annotations
      TO argus_reporter;
GRANT INSERT ON audit_log TO argus_reporter;
GRANT USAGE ON SEQUENCE audit_log_log_id_seq TO argus_reporter;

-- ------------------------------------------------------------------ argus_app
-- On a new computer the role does not exist yet, so create it (idempotent, no password
-- here; set one with \password argus_app). It reads six tables for the app, and the
-- governance page needs three more. Read-only: no INSERT, UPDATE or DELETE anywhere.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'argus_app') THEN
        CREATE ROLE argus_app LOGIN;
    END IF;
END
$$;

GRANT SELECT ON accounts, complaints, complaint_hops, run_manifest,
                account_scores, benford_results TO argus_app;
GRANT SELECT ON audit_log, ingestion_batches, run_annotations TO argus_app;

-- 3. Row-level security on audit_log: each writer may append only its own events.
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS audit_select_all    ON audit_log;
DROP POLICY IF EXISTS audit_insert_maker  ON audit_log;
DROP POLICY IF EXISTS audit_insert_checker  ON audit_log;
DROP POLICY IF EXISTS audit_insert_reporter ON audit_log;

CREATE POLICY audit_select_all ON audit_log FOR SELECT USING (true);
CREATE POLICY audit_insert_maker ON audit_log FOR INSERT TO argus_maker
    WITH CHECK (event_type IN ('ingest', 'recompute'));
CREATE POLICY audit_insert_checker ON audit_log FOR INSERT TO argus_checker
    WITH CHECK (event_type IN ('batch_approved', 'batch_rejected', 'batch_reopened'));
CREATE POLICY audit_insert_reporter ON audit_log FOR INSERT TO argus_reporter
    WITH CHECK (event_type = 'report_generated');
-- The table owner / superuser bypasses RLS (not FORCEd), so the Phase 2
-- tamper test run as postgres still works exactly as before.
