-- ARGUS Phase 8: tables for the AI mule risk score.
--
-- Run once as the postgres user, after the Phase 5 and Phase 7 schemas and roles:
--     psql -U postgres -d argus -f argus/sql/schema_phase8.sql
-- (The scripts run as argus_maker, which may not create tables.)
-- Every statement is safe to run twice.
--
-- What is stored:
--   ai_model_runs        one row per training run or scoring run: model
--                        version, model file fingerprint, which batches, the
--                        settings used, and the results. Any past score can
--                        be reproduced from this row and the model file.
--   ai_risk_scores       one row per account per scoring run: score, band,
--                        reasons, and the Phase 7 watchlist (rule) score
--                        beside it.
--   ai_analyst_reviews   stage 2: the analyst's checklist, rating and decision.
--   ai_audit_chain       a hash chain over every row above, like the Phase 2
--                        audit log, so a changed or deleted run is detectable.
--                        Kept separate from audit_log on purpose: see
--                        PHASE8_RUNBOOK.md, "Open questions".
-- Account numbers are never stored: only the same fingerprint the Phase 7
-- loader made, plus the last 4 digits.

CREATE TABLE IF NOT EXISTS ai_model_runs (
    run_id            VARCHAR(30) PRIMARY KEY,         -- e.g. TRAIN_20261211193000
    run_kind          VARCHAR(10) NOT NULL CHECK (run_kind IN ('train', 'score', 'review', 'drift', 'compare', 'promote')),
    model_version     VARCHAR(40) NOT NULL,
    model_file_sha256 CHAR(64) NOT NULL,
    source            VARCHAR(200) NOT NULL,           -- batch ids, or file names
    data_from         DATE,
    data_to           DATE,
    settings_json     TEXT NOT NULL,
    results_json      TEXT,
    run_by            VARCHAR(40) NOT NULL,
    run_at            TIMESTAMP NOT NULL DEFAULT now()
);

-- Version 2: if version 1 tables already exist, allow the new run kinds.
ALTER TABLE ai_model_runs DROP CONSTRAINT IF EXISTS ai_model_runs_run_kind_check;
ALTER TABLE ai_model_runs ADD CONSTRAINT ai_model_runs_run_kind_check
    CHECK (run_kind IN ('train', 'score', 'review', 'drift', 'compare', 'promote'));

CREATE TABLE IF NOT EXISTS ai_risk_scores (
    run_id                 VARCHAR(30) NOT NULL REFERENCES ai_model_runs(run_id),
    account_key            CHAR(64) NOT NULL,
    account_last4          VARCHAR(4),
    complaints             INTEGER,
    layer1_complaints      INTEGER,
    rule_status            VARCHAR(40) NOT NULL,        -- 'Confirmed by label rule' or 'Not confirmed'
    rule_reasons           TEXT,
    score                  INTEGER,                     -- 0-100; NULL for rule-confirmed accounts
    band                   VARCHAR(30) NOT NULL,
    qa_sample              BOOLEAN NOT NULL DEFAULT FALSE,
    raised_by              TEXT,
    lowered_by             TEXT,
    watchlist_score        INTEGER,                     -- Phase 7 rule score, default cut-offs
    PRIMARY KEY (run_id, account_key)
);

CREATE TABLE IF NOT EXISTS ai_analyst_reviews (
    review_id       BIGSERIAL PRIMARY KEY,
    score_run_id    VARCHAR(30) NOT NULL REFERENCES ai_model_runs(run_id),
    account_key     CHAR(64) NOT NULL,
    analyst_id      VARCHAR(40) NOT NULL,
    checks_ticked   VARCHAR(100),                       -- e.g. 'C1,C2,C4'
    rating_pct      NUMERIC(5,1) NOT NULL,
    decision        VARCHAR(40) NOT NULL,
    note            TEXT,
    recorded_at     TIMESTAMP NOT NULL DEFAULT now(),
    UNIQUE (score_run_id, account_key)
);

CREATE TABLE IF NOT EXISTS ai_audit_chain (
    log_id      BIGSERIAL PRIMARY KEY,
    prev_hash   CHAR(64) NOT NULL,
    this_hash   CHAR(64) NOT NULL,
    event_type  VARCHAR(20) NOT NULL,
    run_id      VARCHAR(30) NOT NULL,
    content_sha CHAR(64) NOT NULL,     -- fingerprint of everything that run wrote
    event_at    VARCHAR(40) NOT NULL
);

CREATE INDEX IF NOT EXISTS ai_risk_scores_run ON ai_risk_scores (run_id);

-- Version 2: account profiles from the bank's own records, one row per account
-- per batch. Device, mobile and IP are fingerprints only: used to see which
-- accounts share them, never stored as values. No name, gender, age,
-- address or other personal trait is ever stored.
CREATE TABLE IF NOT EXISTS account_profiles (
    batch_id            VARCHAR(20) NOT NULL REFERENCES ingestion_batches(batch_id),
    account_key         CHAR(64) NOT NULL,
    account_last4       VARCHAR(4),
    open_date           DATE,
    mobile_change_date  DATE,
    email_change_date   DATE,
    reactivated_date    DATE,
    device_key          CHAR(64),
    phone_key           CHAR(64),
    ip_key              CHAR(64),
    PRIMARY KEY (batch_id, account_key)
);

-- The app's read-only role can read the new tables. The maker's scripts can read
-- and add rows, but never change or delete one. The checker can read a profile
-- batch before approving it.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'argus_app') THEN
        GRANT SELECT ON ai_model_runs, ai_risk_scores, ai_analyst_reviews, ai_audit_chain TO argus_app;
        GRANT SELECT ON account_profiles TO argus_app;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'argus_maker') THEN
        GRANT SELECT, INSERT ON ai_model_runs, ai_risk_scores, ai_analyst_reviews,
                                ai_audit_chain, account_profiles TO argus_maker;
        GRANT USAGE ON SEQUENCE ai_analyst_reviews_review_id_seq,
                                ai_audit_chain_log_id_seq TO argus_maker;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'argus_checker') THEN
        GRANT SELECT ON account_profiles TO argus_checker;
    END IF;
END $$;
