CREATE TABLE account_scores (
    run_id                  BIGINT NOT NULL REFERENCES run_manifest(run_id),
    account_id              TEXT NOT NULL REFERENCES accounts(account_id),
    fan_in_unique_count     INTEGER NOT NULL,
    fan_in_total_hops       INTEGER NOT NULL,
    distinct_complaint_count INTEGER NOT NULL,
    min_drain_seconds       NUMERIC,
    mule_hub_score          NUMERIC NOT NULL,
    is_hub                  BOOLEAN NOT NULL,
    device_cluster_id       TEXT,
    device_cluster_size     INTEGER NOT NULL DEFAULT 0,
    computed_at             TIMESTAMP NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, account_id)
);

CREATE TABLE benford_results (
    run_id          BIGINT NOT NULL REFERENCES run_manifest(run_id),
    scope           TEXT NOT NULL,
    sample_size     INTEGER NOT NULL,
    chi_square_stat NUMERIC NOT NULL,
    mad_score       NUMERIC NOT NULL,
    conformity_level TEXT NOT NULL,
    flagged         BOOLEAN NOT NULL,
    PRIMARY KEY (run_id)
);