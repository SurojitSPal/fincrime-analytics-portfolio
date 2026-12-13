"""Agent base class and run context.

An agent is a specialist with: a job (prompt), a short tool allowlist, an
output schema (pydantic) and checks its own output must pass. It never
decides: its output becomes a *proposal* that named humans approve or reject.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from .audit import AuditTrail
from .guardrails import Budget
from .prompts import Prompt
from .tools import ToolRegistry


def new_run_id() -> str:
    return "RUN-" + uuid.uuid4().hex[:10]


@dataclass
class RunContext:
    registry: ToolRegistry
    audit: AuditTrail
    budget: Budget
    subject: str                         # which system is being governed, e.g. "argus"
    run_id: str = field(default_factory=new_run_id)
    inputs: dict[str, Any] = field(default_factory=dict)     # given by the caller
    outputs: dict[str, dict] = field(default_factory=dict)   # earlier agents' outputs, by agent name
    evidence: dict[str, Any] = field(default_factory=dict)   # tool results, by tool name

    def call(self, agent: "Agent", tool: str, **args) -> Any:
        """Call a tool as this agent (allowlist, schema, budget, audit, evidence)."""
        return self.registry.call(tool, args, agent=agent.name, allowed=agent.tools, run_id=self.run_id,
                                  budget=self.budget, sink=self.evidence)


class Agent:
    name: str = "agent"
    role: str = ""
    tools: list[str] = []
    output_model: type[BaseModel] = BaseModel
    proposal_kind: str = "proposal"
    required_roles: list[str] = ["owner"]
    prompt: Prompt

    # --- to be written by each agent -------------------------------------
    def deterministic(self, ctx: RunContext) -> dict:
        raise NotImplementedError

    def task_text(self, ctx: RunContext) -> str:
        return f"Govern the system '{ctx.subject}'. Use your tools, then return the JSON your schema asks for."

    def post_checks(self, output: dict, ctx: RunContext) -> list[str]:
        """Return a list of problems. Empty list = output may go to the human queue."""
        return []

    def claims(self, output: dict) -> list[dict]:
        """Numbers the output states, as [{name, value, source}] for the grounding check."""
        return []

    def narrative(self, output: dict) -> str:
        """Free text in the output whose figures must all appear in the evidence."""
        return ""

    def title(self, output: dict, ctx: RunContext) -> str:
        return f"{self.name} proposal for {ctx.subject}"

    def kind_for(self, output: dict) -> str:
        return self.proposal_kind

    def roles_for(self, output: dict) -> list[str]:
        return list(self.required_roles)

    def followups(self, output: dict, ctx: RunContext) -> list[dict]:
        """Extra items for the human queue after a clean output, e.g. incidents or a
        revalidation request: [{kind, title, payload, required_roles}]."""
        return []

    def eval_key(self, output: dict) -> Any:
        """The part of the output an eval compares to the expected answer."""
        return output
