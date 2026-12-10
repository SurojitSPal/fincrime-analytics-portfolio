-- ============================================================================
-- ARGUS Phase 5 - governance migration (additive, safe to re-run)
--
-- Run as the postgres superuser against database argus, BEFORE roles_phase5.sql:
--     psql -U postgres -d argus -f argus/sql/schema_phase5.sql
--
-- NEVER re-run schema.sql on a loaded database: it starts with DROP TABLE ... CASCADE.
-- This file only ADDS columns / tables / constraints. It never rewrites history.
-- ASCII only on purpose (psql on Windows warns about code page 437).
-- Synthetic data only.
-- ============================================================================
BEGIN;

-- ---------------------------------------------------------------------------
-- 1. ingestion_batches: store the DQ components (not just the composite) and
--    the review (maker-checker) trail.
--    Pre-Phase-5 batches keep NULL components: the composite alone cannot be
--    honestly decomposed after the fact (the duplicate rate is not recoverable).
-- ---------------------------------------------------------------------------
ALTER TABLE ingestion_batches
    ADD COLUMN IF NOT EXISTS dq_completeness_pct NUMERIC(6,2),
    ADD COLUMN IF NOT EXISTS dq_referential_pct  NUMERIC(6,2),
    ADD COLUMN IF NOT EXISTS dq_duplicate_pct    NUMERIC(6,2),
    ADD COLUMN IF NOT EXISTS reviewed_at         TIMESTAMP,
    ADD COLUMN IF NOT EXISTS review_note         TEXT;

-- ---------------------------------------------------------------------------
-- 2. run_manifest: record the exact parameters and code fingerprint of a run.
-- ---------------------------------------------------------------------------
ALTER TABLE run_manifest
    ADD COLUMN IF NOT EXISTS params JSONB;

-- ---------------------------------------------------------------------------
-- 3. audit_log: carry everything the hash covers inside the row itself.
--    hash_version 1 = original recipe (Phase 2). hash_version 2 = Phase 5 recipe.
--    Old rows keep version 1 and are verified with the old recipe, unchanged.
-- ---------------------------------------------------------------------------
ALTER TABLE audit_log
    ADD COLUMN IF NOT EXISTS run_id          BIGINT REFERENCES run_manifest(run_id),
    ADD COLUMN IF NOT EXISTS payload_sha256  VARCHAR(64),
    ADD COLUMN IF NOT EXISTS payload_ref     VARCHAR(200),
    ADD COLUMN IF NOT EXISTS actor           VARCHAR(30),
    ADD COLUMN IF NOT EXISTS detail          TEXT,
    ADD COLUMN IF NOT EXISTS event_row_count INTEGER,
    ADD COLUMN IF NOT EXISTS hash_version    INTEGER NOT NULL DEFAULT 1;

ALTER TABLE audit_log DROP CONSTRAINT IF EXISTS audit_log_hash_version_check;
ALTER TABLE audit_log ADD CONSTRAINT audit_log_hash_version_check
    CHECK (hash_version IN (1, 2));

-- Phase 2 allowed only ingest / recompute / report_generated.
-- Approvals and rejections must leave a tamper-evident trace too.
ALTER TABLE audit_log DROP CONSTRAINT IF EXISTS audit_log_event_type_check;
ALTER TABLE audit_log ADD CONSTRAINT audit_log_event_type_check
    CHECK (event_type IN ('ingest', 'recompute', 'report_generated',
                          'batch_approved', 'batch_rejected', 'batch_reopened'));

-- A linear chain means each hash has at most ONE successor. A unique index on
-- prev_hash makes the database itself refuse a forked chain (two writers racing).
-- If the existing log is already forked, say so instead of failing the migration.
DO $$
BEGIN
    CREATE UNIQUE INDEX IF NOT EXISTS audit_log_prev_hash_uq ON audit_log (prev_hash);
EXCEPTION WHEN unique_violation THEN
    RAISE NOTICE 'audit_log already has two rows with the same prev_hash (a fork). Unique index NOT created. Investigate before continuing.';
END
$$;

-- ---------------------------------------------------------------------------
-- 4. run_annotations: append-only flags about runs ("obsolete method",
--    "device clusters unreliable", ...). Replaces the lists hardcoded in the app.
--    A run's own record is never edited; we annotate it instead.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS run_annotations (
    annotation_id  BIGSERIAL PRIMARY KEY,
    run_id         BIGINT      NOT NULL REFERENCES run_manifest(run_id),
    flag           VARCHAR(30) NOT NULL
                   CHECK (flag IN ('obsolete_method', 'device_unreliable',
                                   'stale_label', 'pre_gating')),
    note           TEXT        NOT NULL,
    created_at     TIMESTAMP   NOT NULL DEFAULT now(),
    created_by     VARCHAR(30) NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_run_annotations_run ON run_annotations(run_id);

-- Seed with facts already recorded on the Build Tracker (only for runs that exist).
INSERT INTO run_annotations (run_id, flag, note, created_by)
SELECT r.run_id, v.flag, v.note, 'migration_phase5'
FROM run_manifest r
JOIN (VALUES
    (1, 'obsolete_method',   'Scored with the superseded percentile-rank method (fixed 2026-11-29). Kept as a before/after record.'),
    (2, 'obsolete_method',   'Scored with the superseded percentile-rank method (fixed 2026-11-29). Kept as a before/after record.'),
    (1, 'device_unreliable', 'Device/IP graph linked every hop through its unique IP hash; clusters over-merged.'),
    (2, 'device_unreliable', 'Device/IP graph linked every hop through its unique IP hash; clusters over-merged.'),
    (3, 'device_unreliable', 'Device/IP graph linked every hop through its unique IP hash; clusters over-merged.'),
    (4, 'stale_label',       'Correct scoring code, but method_version still read phase3_v1 (label not bumped).')
) AS v(run_id, flag, note) ON v.run_id = r.run_id
WHERE NOT EXISTS (SELECT 1 FROM run_annotations a WHERE a.run_id = r.run_id AND a.flag = v.flag);

-- Every run that exists now was scored before approval gating, so it may have
-- included pending (unreviewed) batches. Marker: params IS NULL.
INSERT INTO run_annotations (run_id, flag, note, created_by)
SELECT r.run_id, 'pre_gating',
       'Scored before approval gating existed: may include pending (unreviewed) batches.',
       'migration_phase5'
FROM run_manifest r
WHERE r.params IS NULL
  AND NOT EXISTS (SELECT 1 FROM run_annotations a WHERE a.run_id = r.run_id AND a.flag = 'pre_gating');

COMMIT;
