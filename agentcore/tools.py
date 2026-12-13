"""Tool registry: tools are defined once and served three ways.

  * called directly by deterministic (no-model) agents,
  * exposed to Claude Agent SDK agents as an in-process MCP server,
  * exposed to any MCP client (Claude Code, Claude Desktop) over stdio.

Every call, whichever way it arrives, goes through ToolRegistry.call(), which
checks the caller's allowlist, validates arguments against the tool's JSON
Schema, counts it against the run budget and writes it to the audit trail.
No tool in AEGIS writes a final decision: tools read, measure or *propose*.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import jsonschema

from .audit import AuditTrail, sha256_obj
from .guardrails import Budget


class ToolDenied(Exception):
    pass


@dataclass
class ToolSpec:
    name: str
    description: str
    input_schema: dict
    func: Callable[..., Any]
    effect: str = "read"        # "read" (looks only) or "propose" (submits to the approval queue)
    untrusted_output: bool = False   # True when the result carries outside text


class ToolRegistry:
    def __init__(self, audit: AuditTrail):
        self.audit = audit
        self._tools: dict[str, ToolSpec] = {}

    def register(self, name: str, description: str, input_schema: dict, effect: str = "read",
                 untrusted_output: bool = False):
        if effect not in ("read", "propose"):
            raise ValueError("effect must be read or propose")

        def deco(fn):
            if name in self._tools:
                raise ValueError(f"tool {name} registered twice")
            self._tools[name] = ToolSpec(name, description, input_schema, fn, effect, untrusted_output)
            return fn
        return deco

    def spec(self, name: str) -> ToolSpec:
        return self._tools[name]

    def names(self) -> list[str]:
        return sorted(self._tools)       # deterministic order (MCP 2026-07-28 asks for this)

    def call(self, name: str, args: dict, *, agent: str, allowed: list[str] | None,
             run_id: str | None = None, budget: Budget | None = None, sink: dict | None = None) -> Any:
        """Run one tool for one agent. Raises ToolDenied if the agent may not use it."""
        args = dict(args or {})
        if name not in self._tools:
            self.audit.append(agent, "tool_denied", {"tool": name, "reason": "no such tool"}, run_id)
            raise ToolDenied(f"No tool named {name}.")
        if allowed is not None and name not in allowed:
            self.audit.append(agent, "tool_denied", {"tool": name, "reason": "not on this agent's allowlist"}, run_id)
            raise ToolDenied(f"{agent} may not use {name}.")
        spec = self._tools[name]
        try:
            jsonschema.validate(args, spec.input_schema)
        except jsonschema.ValidationError as exc:
            self.audit.append(agent, "tool_denied", {"tool": name, "reason": f"bad arguments: {exc.message}"}, run_id)
            raise ToolDenied(f"Bad arguments for {name}: {exc.message}") from exc
        if budget is not None:
            budget.tool(name)
        result = spec.func(**args)
        self.audit.append(agent, "tool_call", {"tool": name, "effect": spec.effect, "args": args,
                                               "result_sha256": sha256_obj(result)}, run_id)
        if sink is not None:            # evidence for the grounding check
            key, n = name, 2
            while key in sink:
                key, n = f"{name}#{n}", n + 1
            sink[key] = result
        return result
