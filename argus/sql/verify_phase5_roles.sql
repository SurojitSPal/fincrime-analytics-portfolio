-- ============================================================================
-- ARGUS Phase 5 - prove the role separation (changes NOTHING)
--
-- Run as the postgres superuser:
--     psql -U postgres -d argus -f argus/sql/verify_phase5_roles.sql
--
-- Each test switches to one role with SET ROLE (no password needed), tries
-- something that role must NOT be able to do, and prints what happened.
-- Every test sits inside BEGIN ... ROLLBACK and uses WHERE false or negative
-- log_ids, so nothing is written even if a permission were wrong.
-- "POSITIVE CONTROL" lines must SUCCEED: they show the denials above them are
-- caused by the policy and not by some other mistake.
-- ASCII only.
-- ============================================================================
\set ON_ERROR_STOP off
\pset pager off

\echo
\echo '=== MAKER (argus_maker): loads data, runs the scorer, can NOT approve ==='
BEGIN; SET ROLE argus_maker;
\echo 'T1  maker sets checker_status = approved   EXPECT: permission denied'
UPDATE ingestion_batches SET checker_status = 'approved' WHERE false;
ROLLBACK;
BEGIN; SET ROLE argus_maker;
\echo 'T2  maker appends a forged batch_approved audit row   EXPECT: row-level security violation'
INSERT INTO audit_log (log_id, prev_hash, this_hash, event_type, hash_version)
VALUES (-1, repeat('a', 64), repeat('b', 64), 'batch_approved', 2);
ROLLBACK;
BEGIN; SET ROLE argus_maker;
\echo 'T3  POSITIVE CONTROL: maker appends an ingest audit row   EXPECT: INSERT 0 1 (then rolled back)'
INSERT INTO audit_log (log_id, prev_hash, this_hash, event_type, hash_version)
VALUES (-2, repeat('c', 64), repeat('d', 64), 'ingest', 2);
ROLLBACK;
BEGIN; SET ROLE argus_maker;
\echo 'T4  maker edits an old audit row   EXPECT: permission denied'
UPDATE audit_log SET this_hash = repeat('0', 64) WHERE false;
ROLLBACK;
BEGIN; SET ROLE argus_maker;
\echo 'T5  maker deletes audit rows   EXPECT: permission denied'
DELETE FROM audit_log WHERE false;
ROLLBACK;

\echo
\echo '=== CHECKER (argus_checker): approves / rejects, can NOT load or forge other events ==='
BEGIN; SET ROLE argus_checker;
\echo 'T6  checker loads an account   EXPECT: permission denied'
INSERT INTO accounts (account_id, bank_name, account_type, open_date, first_seen_batch_id)
SELECT 'X', 'X', 'savings', now(), 'X' WHERE false;
ROLLBACK;
BEGIN; SET ROLE argus_checker;
\echo 'T7  checker edits a batch row count   EXPECT: permission denied'
UPDATE ingestion_batches SET row_count = 0 WHERE false;
ROLLBACK;
BEGIN; SET ROLE argus_checker;
\echo 'T8  checker appends a fake ingest audit row   EXPECT: row-level security violation'
INSERT INTO audit_log (log_id, prev_hash, this_hash, event_type, hash_version)
VALUES (-3, repeat('e', 64), repeat('f', 64), 'ingest', 2);
ROLLBACK;
BEGIN; SET ROLE argus_checker;
\echo 'T9  POSITIVE CONTROL: checker appends a batch_approved row   EXPECT: INSERT 0 1 (then rolled back)'
INSERT INTO audit_log (log_id, prev_hash, this_hash, event_type, hash_version)
VALUES (-4, repeat('1', 64), repeat('2', 64), 'batch_approved', 2);
ROLLBACK;
BEGIN; SET ROLE argus_checker;
\echo 'T10 POSITIVE CONTROL: checker updates review columns   EXPECT: UPDATE 0 (allowed; WHERE false matches nothing)'
UPDATE ingestion_batches SET checker_status = 'approved', checker_id = 'x' WHERE false;
ROLLBACK;

\echo
\echo '=== REPORTER (argus_reporter): reads results, can append ONLY report_generated ==='
BEGIN; SET ROLE argus_reporter;
\echo 'T11 reporter appends a recompute audit row   EXPECT: row-level security violation'
INSERT INTO audit_log (log_id, prev_hash, this_hash, event_type, hash_version)
VALUES (-5, repeat('3', 64), repeat('4', 64), 'recompute', 2);
ROLLBACK;
BEGIN; SET ROLE argus_reporter;
\echo 'T12 POSITIVE CONTROL: reporter appends a report_generated row   EXPECT: INSERT 0 1 (then rolled back)'
INSERT INTO audit_log (log_id, prev_hash, this_hash, event_type, hash_version)
VALUES (-6, repeat('5', 64), repeat('6', 64), 'report_generated', 2);
ROLLBACK;
BEGIN; SET ROLE argus_reporter;
\echo 'T13 reporter writes a score   EXPECT: permission denied'
UPDATE account_scores SET is_hub = true WHERE false;
ROLLBACK;

\echo
\echo '=== APP (argus_app): read-only ==='
BEGIN; SET ROLE argus_app;
\echo 'T14 app reads the audit log   EXPECT: a count (SELECT works)'
SELECT count(*) AS audit_rows FROM audit_log;
ROLLBACK;
BEGIN; SET ROLE argus_app;
\echo 'T15 app writes an annotation   EXPECT: permission denied'
INSERT INTO run_annotations (run_id, flag, note, created_by) SELECT 1, 'obsolete_method', 'x', 'x' WHERE false;
ROLLBACK;
BEGIN; SET ROLE argus_app;
\echo 'T16 app approves a batch   EXPECT: permission denied'
UPDATE ingestion_batches SET checker_status = 'approved' WHERE false;
ROLLBACK;

RESET ROLE;
\echo
\echo 'Done. Every EXPECT line above should match what was printed. Nothing was changed.'
