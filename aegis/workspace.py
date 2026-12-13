"""Where AEGIS keeps its state for one installation.

  <home>/audit.jsonl      hash-chained audit trail (agentcore.audit)
  <home>/approvals.db     approval queue (agentcore.approvals)
  <home>/runs/<run>/      each agent's output as JSON
  <home>/probes/<sys>.json  NEMESIS probe results for the monitoring agent
  <home>/packs/           governance packs
System profiles live in aegis/systems/*.json; each points at code under repo_root.
"""
from __future__ import annotations

import json
import os

from agentcore.approvals import ApprovalQueue, Roster
from agentcore.audit import AuditTrail

PKG = os.path.dirname(os.path.abspath(__file__))


def load_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


class Workspace:
    def __init__(self, home: str, repo_root: str, systems_dir: str | None = None, config_dir: str | None = None):
        self.home = os.path.abspath(home)
        self.repo_root = os.path.abspath(repo_root)
        self.systems_dir = systems_dir or os.path.join(PKG, "systems")
        self.config_dir = config_dir or os.path.join(PKG, "config")
        for sub in ("runs", "probes", "packs"):
            os.makedirs(os.path.join(self.home, sub), exist_ok=True)
        self.settings = load_json(os.path.join(self.config_dir, "settings.json"))
        self.audit = AuditTrail(os.path.join(self.home, "audit.jsonl"))
        self.roster = Roster.from_file(os.path.join(self.config_dir, "people.json"))
        self.queue = ApprovalQueue(os.path.join(self.home, "approvals.db"), self.audit, self.roster)
        self.knowledge = load_json(os.path.join(PKG, "knowledge", "obligations.json"))

    def systems(self) -> list[str]:
        return sorted(f[:-5] for f in os.listdir(self.systems_dir) if f.endswith(".json"))

    def profile(self, system: str) -> dict:
        path = os.path.join(self.systems_dir, f"{system}.json")
        if not os.path.exists(path):
            raise KeyError(f"No registered system named {system}")
        return load_json(path)

    def code_root(self, system: str) -> str:
        return os.path.join(self.repo_root, self.profile(system)["code_root"])

    def probe_path(self, system: str) -> str:
        return os.path.join(self.home, "probes", f"{system}.json")

    def save_run_output(self, run_id: str, agent: str, output: dict) -> str:
        d = os.path.join(self.home, "runs", run_id)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, f"{agent}.json")
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(output, fh, indent=1, ensure_ascii=False)
        return p
