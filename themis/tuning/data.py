"""Everything the THEMIS tuning tools read, loaded once per run.

Periods (blueprint section 6, held-out control):
    tuning    July 2025 to March 2026   Coverage, Simulation, Challenger
    held_out  April to June 2026         Validator only
    full      the whole year             period report
Measures come from the rule engine: the Python reference by default (no
database, used in tests), or the SQL engine on a staging run.
Synthetic data only.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from engine.rule_engine import FULL, HELD_OUT, TUNING, ReferenceEngine, apply_overrides

ROOT = Path(__file__).resolve().parent.parent
PERIODS = {"tuning": TUNING, "held_out": HELD_OUT, "full": FULL}


class ThemisData:
    def __init__(self, data_dir: Path, rulebook: pd.DataFrame | None = None, engine=None):
        self.data_dir = Path(data_dir)
        self.acc = pd.read_csv(self.data_dir / "accounts.csv", parse_dates=["open_date"])
        self.txn = pd.read_csv(self.data_dir / "transactions.csv", parse_dates=["ts"])
        self.labels = pd.read_csv(self.data_dir / "labels.csv")
        self.periods_table = pd.read_csv(self.data_dir / "report_periods.csv")
        self.taxonomy = pd.read_csv(ROOT / "config" / "typology_taxonomy.csv")
        self.rulebook = rulebook if rulebook is not None else pd.read_csv(ROOT / "config" / "rulebook_v1.csv")
        self.engine = engine or ReferenceEngine(self.acc, self.txn)
        self.segment = self.acc.set_index("account_id")["segment"]
        self._m: dict = {}

    def measures(self, period: str = "tuning", overrides: dict | None = None, span=None) -> pd.DataFrame:
        """Engine measures for every scenario and in-scope account, with segment."""
        span = span or PERIODS[period]
        key = (tuple(span), json.dumps(overrides or {}, sort_keys=True))
        if key not in self._m:
            rb = apply_overrides(self.rulebook, overrides)
            if hasattr(self.engine, "measures"):
                df = self.engine.measures(rb, span)
            else:   # SqlEngine: a staging run, logged in engine_runs
                df = self.engine.run(rulebook=rb, period=span, mode="staging", note="THEMIS tool call")[1]
            df = df.copy()
            df["segment"] = df["account_id"].map(self.segment)
            self._m[key] = df
        return self._m[key]

    def scenario(self, sid: str) -> pd.Series:
        r = self.rulebook[self.rulebook["scenario_id"] == sid]
        if r.empty:
            raise KeyError(f"no scenario {sid}")
        return r.iloc[0]

    def threshold(self, sid: str) -> float:
        sc = self.scenario(sid)
        return float(sc[sc["primary_param"]])
