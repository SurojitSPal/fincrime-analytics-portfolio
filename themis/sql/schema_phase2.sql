-- THEMIS Phase 2: rule engine results. Synthetic data only.
-- Same "themis" database; every statement IF NOT EXISTS.
--
--   engine_runs         one row per engine run: who, when, which period,
--                       production or staging, and the exact parameters used
--                       (params_json, with its sha256) so any run can be replayed
--   scenario_measures   for every scenario and in-scope account: the primary
--                       measure, the threshold, measure / threshold and the zone
--                       (fires, btl_band = 70-100% of the line, below). Sweeps and
--                       the simulation read this, so they never re-run the engine
--                       just to move a primary threshold.
--   alerts              (Phase 1 table) one row per account that fires
--
-- Production runs read the approved rulebook (scenarios). Staging runs take
-- parameter overrides and never change the scenarios table: only a person,
-- through the approval queue, changes production parameters (Phase 7).

CREATE TABLE IF NOT EXISTS engine_runs (
    run_id          VARCHAR(30) PRIMARY KEY,
    started_at      TIMESTAMP NOT NULL DEFAULT now(),
    run_by          VARCHAR(60) NOT NULL,
    mode            VARCHAR(10) NOT NULL CHECK (mode IN ('production', 'staging')),
    period_from     DATE NOT NULL,
    period_to       DATE NOT NULL,             -- exclusive
    data_start      DATE NOT NULL,             -- data from here is lookback; windows count only if they end in the period
    params_json     TEXT NOT NULL,
    params_sha256   CHAR(64) NOT NULL,
    note            TEXT
);

CREATE TABLE IF NOT EXISTS scenario_measures (
    run_id          VARCHAR(30) NOT NULL REFERENCES engine_runs ON DELETE CASCADE,
    scenario_id     VARCHAR(10) NOT NULL REFERENCES scenarios,
    account_id      VARCHAR(12) NOT NULL REFERENCES accounts,
    measure         NUMERIC(16,2) NOT NULL,
    threshold       NUMERIC(16,2) NOT NULL,
    ratio           NUMERIC(12,6) NOT NULL,
    zone            VARCHAR(9) NOT NULL CHECK (zone IN ('fires', 'btl_band', 'below')),
    at_ts           TIMESTAMP,
    PRIMARY KEY (run_id, scenario_id, account_id)
);
CREATE INDEX IF NOT EXISTS ix_measures_zone ON scenario_measures (run_id, scenario_id, zone);
CREATE INDEX IF NOT EXISTS ix_alerts_run ON alerts (run_id, scenario_id);
