-- ARGUS Phase 7: one table for rows from an NCRP complaint dump.
--
-- Run once as the postgres user, after the Phase 5 schema and roles:
--     psql -U postgres -d argus -f argus/sql/schema_phase7.sql
-- (The loader runs as argus_maker, which may not create tables.)
-- Every statement is safe to run twice.
--
-- Privacy by design (same governance rule as Phase 1):
--   * Account numbers and UTR / transaction ids are NOT stored. The loader
--     keeps a keyed fingerprint (HMAC-SHA256 with ARGUS_HASH_KEY from .env)
--     so the same account links across rows and batches, plus the last 4
--     digits for display.
--   * Card numbers are dropped completely.
--   * "Action Taken by" is reduced to API / Manual. Staff names are never stored.
--   * Location stays at state / district / police-station level, as in the dump.

CREATE TABLE IF NOT EXISTS ncrp_rows (
    row_id               BIGSERIAL PRIMARY KEY,
    batch_id             VARCHAR(20) NOT NULL REFERENCES ingestion_batches(batch_id),
    row_fingerprint      CHAR(64) NOT NULL UNIQUE,   -- stops the same dump line loading twice
    source_file          VARCHAR(200),
    week_from            DATE,
    week_to              DATE,
    s_no                 INTEGER,
    ack_no               VARCHAR(40) NOT NULL,       -- NCRP acknowledgement number = one complaint
    fraud_type           VARCHAR(200),               -- "Sub Category of Complaint"
    transaction_date     DATE,
    complaint_date       DATE,
    reported_at          TIMESTAMP,                  -- "Date & time of reporting / escalation"
    state                VARCHAR(80),
    district             VARCHAR(80),
    police_station       VARCHAR(120),
    payment_mode         VARCHAR(80),
    account_key          CHAR(64),                   -- fingerprint of "Account Number"
    account_last4        VARCHAR(4),
    utr_key              CHAR(64),                   -- fingerprint of "Transaction Id / UTR Number"
    layer                INTEGER,
    transaction_amount   NUMERIC(16,2),
    disputed_amount      NUMERIC(16,2),
    action               VARCHAR(80),
    to_bank              VARCHAR(120),
    to_account_key       CHAR(64),                   -- fingerprint of "Money transfer TO Account"
    to_account_last4     VARCHAR(4),
    to_utr_key           CHAR(64),
    to_amount            NUMERIC(16,2),
    action_taken_at      TIMESTAMP,
    action_by            VARCHAR(10) CHECK (action_by IN ('API', 'Manual')),
    modus_operandi       VARCHAR(200),               -- "pmodus_operandi_name"
    ifsc                 VARCHAR(11)
);

CREATE INDEX IF NOT EXISTS ncrp_rows_batch   ON ncrp_rows (batch_id);
CREATE INDEX IF NOT EXISTS ncrp_rows_ack     ON ncrp_rows (ack_no);
CREATE INDEX IF NOT EXISTS ncrp_rows_account ON ncrp_rows (account_key);

-- The app's read-only role can read the new table, and the batch list so it
-- can show which batches are approved. Nothing else changes.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'argus_app') THEN
        GRANT SELECT ON ncrp_rows, ingestion_batches TO argus_app;
    END IF;
    -- The maker loads rows; the checker can read them before approving.
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'argus_maker') THEN
        GRANT SELECT, INSERT ON ncrp_rows TO argus_maker;
        GRANT USAGE ON SEQUENCE ncrp_rows_row_id_seq TO argus_maker;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'argus_checker') THEN
        GRANT SELECT ON ncrp_rows TO argus_checker;
    END IF;
END $$;
