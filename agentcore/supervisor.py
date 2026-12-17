"""The supervisor: plain code, not a model.

It runs a fixed plan of agents in order, so no step can be skipped or
reordered by a model. For each agent it:
  1. records agent_start (backend, model id, prompt version, tool allowlist);
  2. runs the backend; if a model fails, falls back to the no-model logic
     and says so in the audit trail;
  3. validates the output against the agent's schema;
  4. runs the agent's own checks and the grounding check;
  5. if anything failed: holds the output and opens an incident for the owner;
     otherwise: submits it to the approval queue for the named roles;
  6. records agent_end.
Nothing an agent returns is ever final without a human decision.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from .agent import Agent, RunContext
from .approvals import ApprovalQueue
from .audit import sha256_obj
from .backends import NoModelBackend
from .grounding import check_claims, check_text
from .guardrails import BudgetExceeded


@dataclass
class AgentResult:
    agent: str
    status: str                      # submitted | held | failed
    output: dict | None = None
    problems: list[str] = field(default_factory=list)
    approval_id: str | None = None
    incident_id: str | None = None
    backend: str = ""
    fell_back: bool = False
    followup_ids: list[str] = field(default_factory=list)


class Supervisor:
    def __init__(self, queue: ApprovalQueue, backend: Any = None, fallback: Any = None):
        self.queue = queue
        self.backend = backend or NoModelBackend()
        self.fallback = fallback or NoModelBackend()

    def open_incident(self, ctx: RunContext, agent_name: str, title: str, problems: list[str],
                      extra: dict | None = None) -> str:
        payload = {"agent": agent_name, "problems": problems, **(extra or {})}
        ctx.audit.append("supervisor", "incident_opened", payload, ctx.run_id)
        return self.queue.submit("incident", ctx.subject, title, payload, maker="supervisor",
                                 required_roles=["owner"], run_id=ctx.run_id)

    def run_agent(self, agent: Agent, ctx: RunContext) -> AgentResult:
        backend, fell_back = self.backend, False
        res = AgentResult(agent=agent.name, status="failed")
        try:
            ctx.budget.step(agent.name)
        except BudgetExceeded as exc:
            res.problems = [str(exc)]
            res.incident_id = self.open_incident(ctx, agent.name, f"{agent.name}: run stopped", res.problems)
            return res
        ctx.audit.append("supervisor", "agent_start", {
            "agent": agent.name, "backend": backend.name, "model_id": backend.model_id,
            "prompt": agent.prompt.name, "prompt_version": agent.prompt.version, "tools": agent.tools}, ctx.run_id)
        try:
            raw = backend.run(agent, ctx)
        except BudgetExceeded as exc:
            res.problems = [str(exc)]
            res.incident_id = self.open_incident(ctx, agent.name, f"{agent.name}: run stopped", res.problems)
            ctx.audit.append("supervisor", "agent_end", {"agent": agent.name, "status": "failed"}, ctx.run_id)
            return res
        except Exception as exc:  # model or tool failure: fall back to the tested logic
            ctx.audit.append("supervisor", "backend_error", {"agent": agent.name, "backend": backend.name,
                                                              "error": f"{type(exc).__name__}: {exc}"}, ctx.run_id)
            backend, fell_back = self.fallback, True
            raw = backend.run(agent, ctx)
        res.backend, res.fell_back = backend.name, fell_back

        problems: list[str] = []
        try:
            output = agent.output_model.model_validate(raw).model_dump(mode="json")
        except ValidationError as exc:
            output = raw if isinstance(raw, dict) else {"raw": str(raw)}
            problems.append("output does not match schema: " + "; ".join(
                f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:5]))
        if not problems:
            problems += agent.post_checks(output, ctx)
            problems += check_claims(agent.claims(output), ctx.evidence)
            ungrounded = check_text(agent.narrative(output), _evidence_numbers(ctx.evidence))
            if ungrounded:
                problems.append("figures not found in any tool result: " + ", ".join(ungrounded))
        res.output = output
        ctx.outputs[agent.name] = output

        if problems:
            res.status, res.problems = "held", problems
            res.incident_id = self.open_incident(ctx, agent.name, f"{agent.name} output held: failed checks",
                                                 problems, {"output_sha256": sha256_obj(output)})
        else:
            res.status = "submitted"
            res.approval_id = self.queue.submit(agent.kind_for(output), ctx.subject, agent.title(output, ctx), output,
                                                maker=f"agent:{agent.name}", required_roles=agent.roles_for(output),
                                                run_id=ctx.run_id, supersede=True)
            for fu in agent.followups(output, ctx):
                fid = self.queue.submit(fu["kind"], ctx.subject, fu["title"], fu["payload"], maker=f"agent:{agent.name}",
                                        required_roles=fu.get("required_roles", ["owner"]), run_id=ctx.run_id,
                                        supersede=True)
                res.followup_ids.append(fid)
            if not res.followup_ids:
                # This run found nothing to raise, so an earlier run's unsigned incident from this agent is stale.
                self.queue.supersede_older(res.approval_id, "incident", ctx.subject, f"agent:{agent.name}", ctx.run_id)
        ctx.audit.append("supervisor", "agent_end", {
            "agent": agent.name, "status": res.status, "fell_back": fell_back, "problems": problems,
            "approval_id": res.approval_id, "incident_id": res.incident_id, "followups": res.followup_ids,
            "output_sha256": sha256_obj(output)}, ctx.run_id)
        return res

    def run_plan(self, agents: list[Agent], ctx: RunContext) -> list[AgentResult]:
        ctx.audit.append("supervisor", "run_start", {"subject": ctx.subject, "plan": [a.name for a in agents],
                                                     "backend": self.backend.name}, ctx.run_id)
        results = [self.run_agent(a, ctx) for a in agents]
        ctx.audit.append("supervisor", "run_end", {
            "results": {r.agent: r.status for r in results}, "budget": ctx.budget.as_dict()}, ctx.run_id)
        return results


def _evidence_numbers(evidence: dict) -> set[str]:
    from .grounding import numbers_in
    return numbers_in(evidence)
