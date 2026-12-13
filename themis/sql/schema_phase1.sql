-- THEMIS Phase 1: data foundation.
--
-- Synthetic data only. Nothing here comes from a real bank, customer or
-- rulebook. Run against its own database (e.g. "themis"), never the ARGUS
-- one: load_phase1.py refuses a database whose name does not contain
-- "themis".
--
-- Every statement is IF NOT EXISTS, so running the file twice changes nothing.
--
--   typologies, typology_behaviours   the taxonomy coverage is measured against
--   segments                          the four customer segments (blueprint 6.2)
--   scenarios                         the synthetic rulebook; parameters are
--                                     columns so sweeps and the console change
--                                     data, never code
--   accounts, transactions            the synthetic bank
--   labels, label_txns                synthetic ground truth (one row per
--                                     account); production has none
--   alerts                            empty until Phase 2 runs the rulebook
--   report_periods                    months and quarters for periodic packs
--   load_runs                         who loaded what, when, file fingerprints

CREATE TABLE IF NOT EXISTS typologies (
    typology_code   VARCHAR(5) PRIMARY KEY,
    typology_name   VARCHAR(80) NOT NULL
);

CREATE TABLE IF NOT EXISTS typology_behaviours (
    behaviour_code  VARCHAR(10) PRIMARY KEY,
    typology_code   VARCHAR(5) NOT NULL REFERENCES typologies,
    behaviour_name  VARCHAR(120) NOT NULL
);

CREATE TABLE IF NOT EXISTS segments (
    segment_code    VARCHAR(5) PRIMARY KEY,
    segment_name    VARCHAR(40) NOT NULL,
    share_pct       NUMERIC(5,2) NOT NULL,
    description     TEXT
);

CREATE TABLE IF NOT EXISTS scenarios (
    scenario_id         VARCHAR(10) PRIMARY KEY,
    rulebook_version    VARCHAR(10) NOT NULL DEFAULT 'v1',
    status              VARCHAR(10) NOT NULL DEFAULT 'baseline'
                        CHECK (status IN ('baseline', 'retired')),
    scenario_name       VARCHAR(80) NOT NULL,
    typology_code       VARCHAR(5) NOT NULL REFERENCES typologies,
    behaviour_code      VARCHAR(10) NOT NULL REFERENCES typology_behaviours,
    logic_template      VARCHAR(30) NOT NULL CHECK (logic_template IN (
                            'CUM_SUB_CEILING', 'PASS_THROUGH', 'FAN_IN', 'FAN_IN_CASHOUT',
                            'DORMANT_REACTIVATION', 'DORMANT_PASS_OUT', 'BAND_HUGGING',
                            'PROFILE_DEVIATION', 'NEW_ACCOUNT_INFLOW')),
    segment_scope       VARCHAR(30) NOT NULL,          -- ALL, or codes joined by ;
    channel_filter      VARCHAR(10) NOT NULL,          -- any, cash, instant, ...
    direction_filter    CHAR(1) NOT NULL CHECK (direction_filter IN ('C', 'D')),
    amount_threshold    NUMERIC(14,2),                 -- T
    window_days         INTEGER,                       -- N
    window_hours        INTEGER,                       -- H
    ratio_pct           NUMERIC(6,2),                  -- P
    dormancy_days       INTEGER,                       -- D
    min_count           INTEGER,
    min_counterparties  INTEGER,
    per_txn_floor       NUMERIC(14,2),
    per_txn_ceiling     NUMERIC(14,2),
    ref_limit           NUMERIC(14,2),
    band_low_pct        NUMERIC(5,2),
    max_account_age_days INTEGER,
    primary_param       VARCHAR(30) NOT NULL,          -- the parameter Phase 4 sweeps
    description         TEXT NOT NULL,
    loaded_at           TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS accounts (
    account_id                  VARCHAR(12) PRIMARY KEY,
    segment                     VARCHAR(5) NOT NULL REFERENCES segments,
    open_date                   DATE NOT NULL,
    kyc_risk                    VARCHAR(6) NOT NULL CHECK (kyc_risk IN ('low', 'medium', 'high')),
    declared_monthly_turnover   NUMERIC(14,2) NOT NULL CHECK (declared_monthly_turnover > 0)
);

CREATE TABLE IF NOT EXISTS transactions (
    txn_id          VARCHAR(12) PRIMARY KEY,
    account_id      VARCHAR(12) NOT NULL REFERENCES accounts,
    ts              TIMESTAMP NOT NULL,
    amount          NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    direction       CHAR(1) NOT NULL CHECK (direction IN ('C', 'D')),
    channel         VARCHAR(8) NOT NULL CHECK (channel IN ('cash', 'atm', 'card', 'sepa', 'instant')),
    counterparty_id VARCHAR(12) NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_txn_account_ts ON transactions (account_id, ts);
CREATE INDEX IF NOT EXISTS ix_txn_channel_dir ON transactions (channel, direction);

CREATE TABLE IF NOT EXISTS labels (
    account_id          VARCHAR(12) PRIMARY KEY REFERENCES accounts,
    engineered          VARCHAR(10) NOT NULL CHECK (engineered IN ('positive', 'decoy', 'background', 'none')),
    is_true_positive    SMALLINT NOT NULL CHECK (is_true_positive IN (0, 1)),
    typology_code       VARCHAR(5) REFERENCES typologies,
    behaviour_code      VARCHAR(12),
    target_scenario     VARCHAR(10) REFERENCES scenarios,
    band                VARCHAR(6) NOT NULL CHECK (band IN ('above', 'btl', 'gap', 'none')),
    target_ratio        NUMERIC(8,4),
    pattern_start       DATE,
    pattern_end         DATE,
    story               TEXT
);
COMMENT ON TABLE labels IS 'Synthetic ground truth. Validates the method only; production has no ground truth.';

CREATE TABLE IF NOT EXISTS label_txns (
    txn_id      VARCHAR(12) PRIMARY KEY REFERENCES transactions,
    account_id  VARCHAR(12) NOT NULL REFERENCES accounts
);

CREATE TABLE IF NOT EXISTS alerts (
    alert_id                BIGSERIAL PRIMARY KEY,
    run_id                  VARCHAR(30) NOT NULL,
    scenario_id             VARCHAR(10) NOT NULL REFERENCES scenarios,
    account_id              VARCHAR(12) NOT NULL REFERENCES accounts,
    fired_at                TIMESTAMP NOT NULL,
    measure_value           NUMERIC(14,2) NOT NULL,
    threshold_value_at_fire NUMERIC(14,2) NOT NULL
);

CREATE TABLE IF NOT EXISTS report_periods (
    period_key      VARCHAR(10) PRIMARY KEY,
    period_type     VARCHAR(7) NOT NULL CHECK (period_type IN ('month', 'quarter')),
    period_start    DATE NOT NULL,
    period_end      DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS load_runs (
    run_id      VARCHAR(30) PRIMARY KEY,           -- e.g. LOAD_20261212150000
    loaded_at   TIMESTAMP NOT NULL DEFAULT now(),
    loaded_by   VARCHAR(40) NOT NULL,
    seed        INTEGER NOT NULL,
    files_json  TEXT NOT NULL,                     -- file name -> sha256
    rows_json   TEXT NOT NULL,
    checks_json TEXT
);
