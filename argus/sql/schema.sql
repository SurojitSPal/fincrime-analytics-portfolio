-- ARGUS — PostgreSQL schema
-- Advanced Risk & Graph Unified System: cyber-fraud mule-network reconstruction
-- from cybercrime-complaint data, hop by hop.
--
-- Persistent, accumulating store (NOT in-memory): batches append, never
-- replace; the analysis layer recomputes network intelligence across
-- everything ingested so far after every load ("recompute-on-ingest").
--
-- Synthetic data only. See ../../docs/DATA-GOVERNANCE.md.
-- Design spec: see the project's argus-phase1-design-spec.md (Section 3).

DROP TABLE IF EXISTS run_manifest CASCADE;
DROP TABLE IF EXISTS audit_log CASCADE;
DROP TABLE IF EXISTS complaint_hops CASCADE;
DROP TABLE IF EXISTS complaints CASCADE;
DROP TABLE IF EXISTS accounts CASCADE;
DROP TABLE IF EXISTS ingestion_batches CASCADE;

-- ---------------------------------------------------------------------------
-- Ingestion batches: every row elsewhere in this schema traces back to one
-- of these via batch_id. Carries the governance features committed in the
-- Overview doc (maker-checker, data-quality score).
-- ---------------------------------------------------------------------------
CREATE TABLE ingestion_batches (
    batch_id            VARCHAR(20) PRIMARY KEY,
    loaded_at             TIMESTAMP NOT NULL DEFAULT now(),
    source_label            VARCHAR(60) NOT NULL,       -- e.g. 'synthetic_generator_v1'
    row_count                INTEGER NOT NULL DEFAULT 0,
    dq_score                  NUMERIC(5,2),              -- data-quality / confidence-completeness score, 0-100
    maker_id                   VARCHAR(30),               -- maker-checker: who submitted the batch
    checker_id                  VARCHAR(30),
    checker_status                VARCHAR(10) NOT NULL DEFAULT 'pending'
                                     CHECK (checker_status IN ('pending','approved','rejected')),
    notes                          TEXT
);

-- ---------------------------------------------------------------------------
-- Accounts: the population that recurs across complaint hop-chains. An
-- account is not "owned" by one complaint — the same account_id showing up
-- across many complaints is the entire linkage mechanism ARGUS exploits.
-- ---------------------------------------------------------------------------
CREATE TABLE accounts (
    account_id              VARCHAR(16) PRIMARY KEY,
    bank_name                 VARCHAR(60) NOT NULL,        -- synthetic; not all accounts are "the" bank
    account_type               VARCHAR(10) NOT NULL CHECK (account_type IN ('savings','current')),
    open_date                     DATE NOT NULL,
    -- Both flags below are recomputed by the Python analysis layer on every
    -- ingestion run (recompute-on-ingest) — not hand-entered, not injected
    -- directly by the generator. Default state reflects "not yet scored".
    is_dormant_flag                BOOLEAN NOT NULL DEFAULT FALSE,
    risk_flags                       TEXT[] NOT NULL DEFAULT '{}',  -- e.g. {mule_hub, high_velocity, device_reuse}
    first_seen_batch_id                VARCHAR(20) NOT NULL REFERENCES ingestion_batches(batch_id)
);

CREATE INDEX idx_accounts_open_date ON accounts(open_date);

-- ---------------------------------------------------------------------------
-- Complaints: one victim's reported money trail. District-level geography
-- only, per data governance (no finer-grained location is ever stored).
-- ---------------------------------------------------------------------------
CREATE TABLE complaints (
    complaint_id          VARCHAR(16) PRIMARY KEY,
    reported_date            DATE NOT NULL,
    victim_state                VARCHAR(40),
    victim_district               VARCHAR(60),
    total_amount_lost               NUMERIC(14,2) NOT NULL CHECK (total_amount_lost >= 0),
    batch_id                           VARCHAR(20) NOT NULL REFERENCES ingestion_batches(batch_id),
    loaded_at                            TIMESTAMP NOT NULL DEFAULT now()
);

CREATE INDEX idx_complaints_reported_date ON complaints(reported_date);
CREATE INDEX idx_complaints_district ON complaints(victim_district);

-- ---------------------------------------------------------------------------
-- Complaint hops: the core table. One row per hop in a complaint's money
-- trail (sender -> mule account -> next hop -> ... -> exit). This is an
-- edge list the moment you group by account — the graph layer (NetworkX)
-- builds directly off this table, no separate graph table needed.
-- ---------------------------------------------------------------------------
CREATE TABLE complaint_hops (
    hop_id                BIGSERIAL PRIMARY KEY,
    complaint_id            VARCHAR(16) NOT NULL REFERENCES complaints(complaint_id),
    hop_sequence               INTEGER NOT NULL CHECK (hop_sequence > 0),  -- 1, 2, 3... position in the chain
    from_account_id               VARCHAR(16) REFERENCES accounts(account_id),  -- NULL: hop 1's sender may be external/victim
    to_account_id                   VARCHAR(16) NOT NULL REFERENCES accounts(account_id),
    amount                             NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    channel                              VARCHAR(20) NOT NULL,  -- upi / imps / neft / rtgs / cash / card
    txn_timestamp                          TIMESTAMP NOT NULL,
    device_fingerprint                        VARCHAR(64),      -- nullable; present only where device-reuse pattern injected
    ip_address_hash                             VARCHAR(64),    -- hashed/synthetic, never a real-looking IP
    batch_id                                      VARCHAR(20) NOT NULL REFERENCES ingestion_batches(batch_id),
    loaded_at                                       TIMESTAMP NOT NULL DEFAULT now(),
    UNIQUE (complaint_id, hop_sequence)
);

CREATE INDEX idx_hops_complaint ON complaint_hops(complaint_id);
CREATE INDEX idx_hops_from_account ON complaint_hops(from_account_id);
CREATE INDEX idx_hops_to_account ON complaint_hops(to_account_id);
CREATE INDEX idx_hops_timestamp ON complaint_hops(txn_timestamp);
CREATE INDEX idx_hops_device ON complaint_hops(device_fingerprint) WHERE device_fingerprint IS NOT NULL;

-- ---------------------------------------------------------------------------
-- Audit log: hash-chained, append-only. Each row's this_hash should be
-- computed (in the Python layer) over prev_hash + this row's own fields,
-- so any retroactive edit breaks the chain and is detectable.
-- ---------------------------------------------------------------------------
CREATE TABLE audit_log (
    log_id                BIGSERIAL PRIMARY KEY,
    prev_hash               VARCHAR(64),             -- NULL only for the very first row
    this_hash                 VARCHAR(64) NOT NULL,
    event_type                   VARCHAR(20) NOT NULL CHECK (event_type IN ('ingest','recompute','report_generated')),
    batch_id                       VARCHAR(20) REFERENCES ingestion_batches(batch_id),
    event_timestamp                  TIMESTAMP NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Run manifest: one row per full recompute-on-ingest run of the analysis
-- layer — the record of "what ARGUS knew as of this run".
-- ---------------------------------------------------------------------------
CREATE TABLE run_manifest (
    run_id                BIGSERIAL PRIMARY KEY,
    run_timestamp            TIMESTAMP NOT NULL DEFAULT now(),
    batches_included            VARCHAR(20)[] NOT NULL,
    accounts_scored                INTEGER NOT NULL,
    hubs_identified                   INTEGER NOT NULL,
    method_version                      VARCHAR(20) NOT NULL
);
