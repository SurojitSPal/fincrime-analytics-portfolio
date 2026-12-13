-- THEMIS Phase 0 (ATLAS): data-quality results for the TM feed.
-- Synthetic data only. Same "themis" database as Phase 1; every statement
-- is IF NOT EXISTS. One row set per ATLAS run (run_id), so runs can be
-- compared over time. Approvals and the hash-chained audit trail stay in
-- reports/atlas/ (approvals.sqlite, audit.jsonl); atlas_runs keeps the
-- audit head hash so the database copy can be tied to the trail.

CREATE TABLE IF NOT EXISTS atlas_runs (
    run_id          VARCHAR(20) PRIMARY KEY,
    loaded_at       TIMESTAMP NOT NULL DEFAULT now(),
    loaded_by       VARCHAR(60) NOT NULL,
    backend         VARCHAR(30) NOT NULL,
    audit_head_hash CHAR(64) NOT NULL,
    audit_entries   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS atlas_cdes (
    cde_id          VARCHAR(8) PRIMARY KEY,
    table_name      VARCHAR(40) NOT NULL,
    field           VARCHAR(40) NOT NULL,
    dimension       VARCHAR(20) NOT NULL,
    rule            TEXT NOT NULL,
    threshold_pct   NUMERIC(6,3) NOT NULL,
    owner_role      VARCHAR(40) NOT NULL,
    why_critical    TEXT
);

CREATE TABLE IF NOT EXISTS atlas_dq_results (
    run_id          VARCHAR(20) REFERENCES atlas_runs ON DELETE CASCADE,
    cde_id          VARCHAR(8) REFERENCES atlas_cdes,
    measured_pct    NUMERIC(7,3) NOT NULL,
    worst_day_pct   NUMERIC(7,3) NOT NULL,
    worst_day       DATE,
    threshold_pct   NUMERIC(6,3) NOT NULL,
    failing         INTEGER NOT NULL,
    population      INTEGER NOT NULL,
    status          VARCHAR(4) NOT NULL CHECK (status IN ('PASS','FAIL')),
    PRIMARY KEY (run_id, cde_id)
);

CREATE TABLE IF NOT EXISTS atlas_impact (
    run_id          VARCHAR(20) REFERENCES atlas_runs ON DELETE CASCADE,
    finding_id      VARCHAR(6) NOT NULL,
    cde_id          VARCHAR(8) REFERENCES atlas_cdes,
    scenario_id     VARCHAR(10) NOT NULL,
    alerts_before   INTEGER NOT NULL,
    alerts_after    INTEGER NOT NULL,
    lost            INTEGER NOT NULL,
    gained          INTEGER NOT NULL,
    hidden_planted  INTEGER NOT NULL,
    hidden_accounts TEXT,
    PRIMARY KEY (run_id, finding_id, scenario_id)
);

CREATE TABLE IF NOT EXISTS atlas_tickets (
    run_id          VARCHAR(20) REFERENCES atlas_runs ON DELETE CASCADE,
    ticket_id       VARCHAR(8) NOT NULL,
    finding_id      VARCHAR(6) NOT NULL,
    cde_id          VARCHAR(8) REFERENCES atlas_cdes,
    severity        VARCHAR(8) NOT NULL CHECK (severity IN ('Critical','High','Medium','Low')),
    owner_role      VARCHAR(40) NOT NULL,
    title           TEXT NOT NULL,
    proposed_fix    TEXT NOT NULL,
    control         TEXT NOT NULL,
    lookback        TEXT,
    status          VARCHAR(10) NOT NULL,
    PRIMARY KEY (run_id, ticket_id)
);
