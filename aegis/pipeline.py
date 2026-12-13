"""One AEGIS run on one system: NEMESIS probes first, then the five agents in a
fixed order under the code supervisor. Everything lands in the approval queue."""
from __future__ import annotations

import os

from agentcore.agent import RunContext
from agentcore.backends import ClaudeAgentSDKBackend, NoModelBackend
from agentcore.guardrails import Budget
from agentcore.supervisor import Supervisor

from .agents import ALL
from .tools_aegis import build_registry
from .workspace import Workspace


def make_backend(ws: Workspace, name: str | None = None):
    name = name or ws.settings.get("backend", "no-model")
    if name == "no-model":
        return NoModelBackend()
    if name == "claude":
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise SystemExit("The claude backend needs ANTHROPIC_API_KEY set on this machine (owner's decision).")
        b = ws.settings["budget"]
        return ClaudeAgentSDKBackend(model=ws.settings.get("model", "claude-sonnet-5-5"), max_budget_usd=b["max_usd"] / 5)
    raise SystemExit(f"Unknown backend {name}")


def make_ctx(ws: Workspace, system: str, registry=None) -> RunContext:
    b = ws.settings["budget"]
    return RunContext(registry=registry or build_registry(ws), audit=ws.audit, subject=system,
                      budget=Budget(b["max_steps"], b["max_tool_calls"], b["max_usd"]))


def run_system(ws: Workspace, system: str, backend=None, probes: bool = True) -> dict:
    from .nemesis import run_probes
    backend = backend or make_backend(ws)
    ws.profile(system)  # fails early on an unknown system
    probe = run_probes(ws, system, backend) if probes else None
    ctx = make_ctx(ws, system)
    results = Supervisor(ws.queue, backend=backend).run_plan([A() for A in ALL], ctx)
    for r in results:
        if r.output is not None:
            ws.save_run_output(ctx.run_id, r.agent, r.output)
    return {"run_id": ctx.run_id, "system": system, "backend": backend.name, "probes": probe,
            "results": [{"agent": r.agent, "status": r.status, "approval_id": r.approval_id,
                         "incident_id": r.incident_id, "followups": r.followup_ids, "problems": r.problems,
                         "fell_back": r.fell_back} for r in results],
            "budget": ctx.budget.as_dict()}
