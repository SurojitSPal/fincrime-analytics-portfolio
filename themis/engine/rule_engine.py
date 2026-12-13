"""THEMIS Phase 2: the rule engine.

Two engines read the same rulebook and must agree account by account:

  SqlEngine        PostgreSQL. The production engine: writes engine_runs,
                   scenario_measures and alerts. One query per logic template
                   (engine/sql_templates.py), parameters from the scenario row.
  ReferenceEngine  plain Python (checks/reference_measures.py). Independent
                   reading of the same rules; used to reconcile the SQL engine,
                   and by the agents' tools when no database is connected.

Production runs use the approved rulebook. Staging runs apply parameter
overrides {scenario_id: {param: value}} to a copy and never touch the
scenarios table. Synthetic data only.

    python -m engine.rule_engine                          # production run, whole period
    python -m engine.rule_engine --from 2025-07-01 --to 2026-04-01   # tuning months only
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import sys
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "checks"))
import reference_measures as rm  # noqa: E402

from . import sql_templates as T  # noqa: E402

PARAMS = ["segment_scope", "channel_filter", "direction_filter", "amount_threshold", "window_days", "window_hours",
          "ratio_pct", "dormancy_days", "min_count", "min_counterparties", "per_txn_floor", "per_txn_ceiling",
          "ref_limit", "band_low_pct", "max_account_age_days"]
TUNING = ("2025-07-01", "2026-04-01")      # blueprint: tune on Jul 2025 - Mar 2026
HELD_OUT = ("2026-04-01", "2026-07-01")    # and test on Apr - Jun 2026, never seen in tuning
FULL = ("2025-07-01", "2026-07-01")
DATA_START = FULL[0]                       # the synthetic data starts here; earlier months are lookback


def _native(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    return v


def apply_overrides(rulebook: pd.DataFrame, overrides: dict | None) -> pd.DataFrame:
    rb = rulebook.copy()
    for sid, ch in (overrides or {}).items():
        if sid not in set(rb["scenario_id"]):
            raise ValueError(f"no scenario {sid}")
        for k, v in ch.items():
            if k not in PARAMS + ["segment_thresholds"]:
                raise ValueError(f"{k} is not a tunable parameter")
            if k == "segment_thresholds":
                if "segment_thresholds" not in rb.columns:
                    rb["segment_thresholds"] = None
                rb["segment_thresholds"] = rb["segment_thresholds"].astype(object)
                v = json.dumps(v, sort_keys=True) if isinstance(v, dict) else v
            rb.loc[rb["scenario_id"] == sid, k] = v
    return rb


def params_json(rulebook: pd.DataFrame) -> str:
    keys = ["scenario_id", *PARAMS, "primary_param"] + (["segment_thresholds"] if "segment_thresholds" in rulebook else [])
    rows = [{k: _native(r[k]) for k in keys} for _, r in rulebook.iterrows()]
    return json.dumps(rows, sort_keys=True, default=str)


def seg_map(sc) -> dict:
    """Per-segment thresholds for a scenario row: {} or {"SME": 4000.0, ...}."""
    v = sc.get("segment_thresholds") if hasattr(sc, "get") else getattr(sc, "segment_thresholds", None)
    if v is None or (isinstance(v, float) and np.isnan(v)) or v == "":
        return {}
    return {k: float(x) for k, x in (json.loads(v) if isinstance(v, str) else v).items()}


def apply_segment_thresholds(df: pd.DataFrame, rulebook: pd.DataFrame, acc: pd.DataFrame) -> pd.DataFrame:
    if "segment_thresholds" not in rulebook.columns:
        return df
    seg = acc.set_index("account_id")["segment"]
    for _, sc in rulebook.iterrows():
        mp = seg_map(sc)
        if not mp:
            continue
        rows = df["scenario_id"] == sc["scenario_id"]
        s = df.loc[rows, "account_id"].map(seg)
        df.loc[rows, "threshold"] = s.map(mp).fillna(df.loc[rows, "threshold"]).values
    return zones(df.drop(columns=["ratio", "zone"]))


def zones(df: pd.DataFrame) -> pd.DataFrame:
    df["ratio"] = df["measure"] / df["threshold"]
    df["zone"] = np.select([df["ratio"] >= 1.0, df["ratio"] >= rm.BTL_LOW], ["fires", "btl_band"], "below")
    return df


class ReferenceEngine:
    """Python engine over data frames (no database)."""
    name = "reference"

    def __init__(self, accounts: pd.DataFrame, transactions: pd.DataFrame):
        self.acc, self.txn = accounts, transactions

    @classmethod
    def from_dir(cls, data_dir: Path):
        return cls(pd.read_csv(data_dir / "accounts.csv", parse_dates=["open_date"]),
                   pd.read_csv(data_dir / "transactions.csv", parse_dates=["ts"]))

    def measures(self, rulebook: pd.DataFrame, period=FULL) -> pd.DataFrame:
        """Scores windows ending inside the period; earlier data is lookback."""
        t = self.txn[(self.txn["ts"] >= DATA_START) & (self.txn["ts"] < period[1])]
        old = rm.DATA_START, rm.EVAL_FROM
        rm.DATA_START, rm.EVAL_FROM = pd.Timestamp(DATA_START), pd.Timestamp(period[0])
        try:
            df = rm.measures(rulebook, t, self.acc)
        finally:
            rm.DATA_START, rm.EVAL_FROM = old
        return apply_segment_thresholds(df, rulebook, self.acc)


class SqlEngine:
    name = "sql"

    def __init__(self, conn):
        self.conn = conn

    def rulebook(self) -> pd.DataFrame:
        with self.conn.cursor() as cur:
            cur.execute("SELECT * FROM scenarios WHERE status = 'baseline' ORDER BY scenario_id")
            cols = [d[0] for d in cur.description]
            df = pd.DataFrame(cur.fetchall(), columns=cols)
        # NUMERIC comes back as Decimal; the reference engine works in float
        for c in PARAMS:
            if c in df.columns and c not in ("segment_scope", "channel_filter", "direction_filter"):
                df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
        return df

    def _scope_table(self, cur, sc, period):
        cur.execute("DROP TABLE IF EXISTS eng_t; DROP TABLE IF EXISTS eng_c;")
        scope = str(sc["segment_scope"])
        segs = None if scope == "ALL" else scope.split(";")
        cur.execute("""CREATE TEMP TABLE eng_t AS
                       SELECT t.* FROM transactions t JOIN accounts a USING (account_id)
                       WHERE t.ts >= %s AND t.ts < %s AND (%s::text[] IS NULL OR a.segment = ANY(%s::text[]))""",
                    (DATA_START, period[1], segs, segs))
        cur.execute("CREATE INDEX ON eng_t (account_id, ts); ANALYZE eng_t;")
        if sc["logic_template"] in ("FAN_IN", "FAN_IN_CASHOUT"):
            cur.execute("""CREATE TEMP TABLE eng_c AS
                           SELECT account_id, ts, amount, counterparty_id,
                                  row_number() OVER (PARTITION BY account_id ORDER BY ts, txn_id) AS rn
                           FROM eng_t WHERE direction = 'C'""")
            cur.execute("CREATE INDEX ON eng_c (account_id, rn); ANALYZE eng_c;")
        cur.execute("""SELECT a.account_id, a.segment FROM accounts a
                       WHERE (%s::text[] IS NULL OR a.segment = ANY(%s::text[]))""", (segs, segs))
        return cur.fetchall()

    def run(self, rulebook: pd.DataFrame | None = None, period=FULL, overrides: dict | None = None,
            mode: str = "production", run_by: str | None = None, note: str = "") -> tuple[str, pd.DataFrame]:
        if mode not in ("production", "staging"):
            raise ValueError("mode is production or staging")
        if overrides and mode == "production":
            raise ValueError("Overrides run on staging only. Production parameters change through approval.")
        rb = apply_overrides(rulebook if rulebook is not None else self.rulebook(), overrides)
        pj = params_json(rb)
        run_id = f"ENG_{datetime.now():%Y%m%d%H%M%S}_{hashlib.sha256((pj + str(period) + mode).encode()).hexdigest()[:6]}"
        rows = []
        with self.conn, self.conn.cursor() as cur:
            cur.execute("""INSERT INTO engine_runs (run_id, run_by, mode, period_from, period_to, data_start,
                           params_json, params_sha256, note) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (run_id, run_by or getpass.getuser(), mode, period[0], period[1], DATA_START, pj,
                         hashlib.sha256(pj.encode()).hexdigest(), note))
            for _, sc in rb.iterrows():
                scope = self._scope_table(cur, sc, period)
                p = {k: _native(sc[k]) for k in PARAMS}
                p["data_start"], p["eval_from"] = DATA_START, period[0]
                cur.execute(T.TEMPLATES[sc["logic_template"]], p)
                got = {r[0]: (float(r[1]), r[2]) for r in cur.fetchall()}
                thr, seg_thr = float(sc[sc["primary_param"]]), seg_map(sc)
                for a, segment in scope:
                    m, at = got.get(a, (0.0, None))
                    rows.append((sc["scenario_id"], a, m, seg_thr.get(segment, thr), at))
            df = zones(pd.DataFrame(rows, columns=["scenario_id", "account_id", "measure", "threshold", "at_ts"]))
            cur.executemany("""INSERT INTO scenario_measures (run_id, scenario_id, account_id, measure, threshold,
                               ratio, zone, at_ts) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                            [(run_id, r.scenario_id, r.account_id, round(r.measure, 2), r.threshold,
                              round(r.ratio, 6), r.zone, None if pd.isna(r.at_ts) else r.at_ts)
                             for r in df.itertuples(index=False)])
            cur.execute("""INSERT INTO alerts (run_id, scenario_id, account_id, fired_at, measure_value,
                                               threshold_value_at_fire)
                           SELECT run_id, scenario_id, account_id, at_ts, measure, threshold
                           FROM scenario_measures WHERE run_id = %s AND zone = 'fires'""", (run_id,))
            cur.execute("DROP TABLE IF EXISTS eng_t; DROP TABLE IF EXISTS eng_c;")
        return run_id, df.drop(columns=["at_ts"])


def reconcile(a: pd.DataFrame, b: pd.DataFrame, tol: float = 0.01) -> pd.DataFrame:
    """Rows where two engines disagree on the measure (beyond rounding) or the zone."""
    m = a.merge(b, on=["scenario_id", "account_id"], how="outer", suffixes=("_a", "_b"), indicator=True)
    bad = (m["_merge"] != "both") | ((m["measure_a"] - m["measure_b"]).abs() > tol) | (m["zone_a"] != m["zone_b"])
    return m[bad]


def main():
    sys.path.insert(0, str(ROOT / "load"))
    from load_phase1 import connect, read_env
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="p_from", default=FULL[0])
    ap.add_argument("--to", dest="p_to", default=FULL[1])
    ap.add_argument("--reconcile", default=None, help="data folder: also run the Python reference and compare")
    a = ap.parse_args()
    env = read_env()
    eng = SqlEngine(connect(env))
    run_id, df = eng.run(period=(a.p_from, a.p_to), run_by=env.get("THEMIS_ANALYST_ID"))
    print(f"{run_id}: {int((df['zone'] == 'fires').sum())} alerts")
    print(df.groupby("scenario_id")["zone"].value_counts().unstack(fill_value=0).to_string())
    if a.reconcile:
        ref = ReferenceEngine.from_dir(Path(a.reconcile)).measures(eng.rulebook(), (a.p_from, a.p_to))
        bad = reconcile(df, ref)
        print("Reconciliation:", "every scenario and account agrees" if bad.empty else f"{len(bad)} differences")
        if not bad.empty:
            print(bad.head(20).to_string())
            sys.exit(1)


if __name__ == "__main__":
    main()
