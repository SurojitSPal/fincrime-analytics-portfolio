"""ATLAS tools, registered on the shared agent layer.

Every tool READS and MEASURES; none changes data or decides anything. The
same functions serve the no-model agents, a Claude agent (as an in-process
MCP server) and any MCP client, and every call is allowlisted, schema-checked,
counted against the run budget and written to the hash-chained audit trail.

Results are cached for the run, so two agents asking the same question get
the same numbers (and the audit shows both calls).
"""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

import pandas as pd

from . import _core  # noqa: F401  (puts agentcore on the path)
from agentcore.tools import ToolRegistry

from . import impact as im
from . import lineage as ln
from . import profiling as pf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
NO_ARGS = {"type": "object", "properties": {}, "additionalProperties": False}
ONE = lambda key, pattern: {  # noqa: E731
    "type": "object", "properties": {key: {"type": "string", "pattern": pattern}},
    "required": [key], "additionalProperties": False}


class AtlasData:
    """Loaded once per run: clean source, delivered feed, labels, config."""

    def __init__(self, phase1_dir: Path, atlas_dir: Path):
        self.phase1_dir, self.atlas_dir = Path(phase1_dir), Path(atlas_dir)
        self.src_acc, self.src_txn, self.feed_acc, self.feed_txn = pf.load_inputs(self.atlas_dir)
        self.cde, self.ref = pf.load_config()
        self.rulebook = pd.read_csv(ROOT / "config" / "rulebook_v1.csv")
        self.labels = im.load_labels(self.phase1_dir, self.atlas_dir)
        self.lineage = ln.lineage_table(self.rulebook)
        self._profile = None
        self._impact: dict[str, pd.DataFrame] = {}

    def profile(self):
        if self._profile is None:
            self._profile = pf.run_checks(self.src_acc, self.src_txn, self.feed_acc, self.feed_txn, self.cde, self.ref)
        return self._profile

    def finding(self, finding_id: str):
        for f in self.profile()[1]:
            if f.finding_id == finding_id:
                return f
        raise KeyError(finding_id)

    def impact(self, finding_id: str) -> pd.DataFrame:
        if finding_id not in self._impact:
            self._impact[finding_id] = im.impact_of(self.finding(finding_id), self.rulebook, self.labels,
                                                    self.src_acc, self.src_txn, self.feed_acc, self.feed_txn)
        return self._impact[finding_id]


def _finding_summary(f) -> dict:
    d = asdict(f)
    keys = d.pop("keys")
    d["keys_count"] = len(keys)
    d["sample_keys"] = [str(k) for k in list(keys)[:5]]
    return d


def build_registry(audit, data: AtlasData) -> ToolRegistry:
    reg = ToolRegistry(audit)

    @reg.register("list_cdes", "The critical data elements: table, field, quality dimension, rule, "
                  "threshold (%) and owning role.", NO_ARGS)
    def list_cdes():
        return {"cdes": data.cde.to_dict(orient="records")}

    @reg.register("profile_feed", "Run every data-quality check on the delivered TM feed against the "
                  "source. Each check is judged on the whole feed AND on its worst daily batch. Returns "
                  "results per element and one finding per failed check.", NO_ARGS)
    def profile_feed():
        res, finds = data.profile()
        return {"results": res.round(3).to_dict(orient="records"),
                "findings": [_finding_summary(f) for f in finds]}

    @reg.register("trace_lineage", "For one critical data element: its path from source to the rule "
                  "engine, and every monitoring scenario that reads it.", ONE("cde_id", r"^CDE-\d{2}$"))
    def trace_lineage(cde_id: str):
        row = data.cde[data.cde["cde_id"] == cde_id]
        if row.empty:
            return {"cde_id": cde_id, "error": "no such element"}
        c = row.iloc[0]
        scen = ln.scenarios_for(data.lineage, c["table_name"], c["field"])
        names = data.rulebook.set_index("scenario_id")["scenario_name"]
        return {"cde_id": cde_id, "table_name": c["table_name"], "field": c["field"],
                "path": ln.PATH, "scenarios": [{"scenario_id": s, "scenario_name": names[s]} for s in scen],
                "scenario_count": len(scen)}

    @reg.register("measure_impact", "For one finding: re-run the reference scenario measures on the "
                  "affected accounts with and without the break. Per scenario: alerts before and after, "
                  "alerts lost, alerts gained, and planted true positives among the lost (hidden). "
                  "total_hidden_planted counts distinct planted accounts.",
                  ONE("finding_id", r"^F-\d{2}$"))
    def measure_impact(finding_id: str):
        r = data.impact(finding_id)
        changed = r[(r["lost"] > 0) | (r["gained"] > 0)]
        return {"finding_id": finding_id,
                "affected_accounts": int(r["affected_accounts"].iloc[0]) if len(r) else 0,
                "scenarios_changed": changed.drop(columns=["finding_id", "cde_id", "affected_accounts"])
                .to_dict(orient="records"),
                "total_lost": int(r["lost"].sum()), "total_gained": int(r["gained"].sum()),
                "total_hidden_planted": len({a for x in r["hidden_accounts"] for a in str(x).split(";") if a}),
                "scenarios_with_hidden_cases": int((r["hidden_planted"] > 0).sum())}

    return reg
