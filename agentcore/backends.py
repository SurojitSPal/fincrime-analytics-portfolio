"""How an agent thinks. Three interchangeable backends:

  NoModelBackend      fixed, tested Python logic. No AI service, no cost.
                      The default, and the fallback whenever a model fails.
  ClaudeAgentSDKBackend
                      a Claude agent (Claude Agent SDK) that may only call the
                      agent's allowlisted MCP tools and must return JSON that
                      matches the agent's pydantic schema (structured outputs).
  ScriptedBackend     returns pre-written outputs. Used in tests and evals to
                      check how the supervisor treats a bad or hostile answer.

Whatever the backend says, the supervisor validates it, checks it and only
ever submits it to the human approval queue.
"""
from __future__ import annotations

import json
from typing import Any, Callable


class BackendError(Exception):
    pass


class NoModelBackend:
    name = "no-model"
    model_id = "deterministic"

    def run(self, agent, ctx) -> dict:
        return agent.deterministic(ctx)


class ScriptedBackend:
    name = "scripted"

    def __init__(self, outputs: dict[str, Any], model_id: str = "scripted-test"):
        self.outputs = outputs          # agent name -> dict, or callable(ctx) -> dict
        self.model_id = model_id

    def run(self, agent, ctx) -> dict:
        out = self.outputs.get(agent.name)
        if out is None:
            return agent.deterministic(ctx)
        return out(ctx) if callable(out) else json.loads(json.dumps(out))


class ClaudeAgentSDKBackend:
    """Runs an agent on Claude through the Claude Agent SDK.

    Locked down on purpose:
      * no built-in tools (tools=[]): no shell, no file edits, no web;
      * only the agent's own MCP tools, and can_use_tool denies anything else;
      * setting_sources=[]: ignores any CLAUDE.md or settings on disk;
      * max_turns and max_budget_usd cap every run;
      * output_format forces JSON matching the agent's schema.
    Needs ANTHROPIC_API_KEY on the machine that runs it (owner's decision).
    `query_fn` can be swapped for a fake in tests, so no live call is made here.
    """
    name = "claude-agent-sdk"

    def __init__(self, model: str = "claude-sonnet-5-5", max_turns: int = 12, max_budget_usd: float = 0.5,
                 query_fn: Callable | None = None):
        self.model_id = model
        self.max_turns = max_turns
        self.max_budget_usd = max_budget_usd
        self._query_fn = query_fn
        self.last_cost_usd = 0.0

    def build_options(self, agent, ctx):
        from claude_agent_sdk import ClaudeAgentOptions, PermissionResultAllow, PermissionResultDeny

        from .mcp_server import build_sdk_server
        server = build_sdk_server(ctx.registry, agent.tools, agent=agent.name, run_id=ctx.run_id,
                                  budget=ctx.budget, server_name="tools", sink=ctx.evidence)
        allowed = [f"mcp__tools__{t}" for t in agent.tools]

        async def can_use_tool(tool_name, tool_input, context):
            if tool_name in allowed:
                return PermissionResultAllow()
            ctx.audit.append(agent.name, "tool_denied", {"tool": tool_name, "reason": "outside allowlist (model)"},
                             ctx.run_id)
            return PermissionResultDeny(message=f"{tool_name} is not allowed for {agent.name}.")

        return ClaudeAgentOptions(
            model=self.model_id,
            system_prompt=agent.prompt.system_prompt(),
            tools=[],
            mcp_servers={"tools": server},
            allowed_tools=allowed,
            can_use_tool=can_use_tool,
            setting_sources=[],
            max_turns=self.max_turns,
            max_budget_usd=self.max_budget_usd,
            output_format={"type": "json_schema", "schema": agent.output_model.model_json_schema()},
        )

    def run(self, agent, ctx) -> dict:
        import anyio
        options = self.build_options(agent, ctx)
        prompt = agent.task_text(ctx)
        query_fn = self._query_fn
        if query_fn is None:
            from claude_agent_sdk import query as query_fn

        async def go():
            result = None
            async for msg in query_fn(prompt=prompt, options=options):
                if type(msg).__name__ == "ResultMessage":
                    result = msg
            return result

        result = anyio.run(go)
        if result is None:
            raise BackendError("no result from model")
        self.last_cost_usd = float(getattr(result, "total_cost_usd", 0) or 0)
        ctx.budget.spend(self.last_cost_usd)
        if getattr(result, "is_error", False) or getattr(result, "subtype", "success") != "success":
            raise BackendError(f"model run ended with {getattr(result, 'subtype', 'error')}")
        out = getattr(result, "structured_output", None)
        if not isinstance(out, dict):
            raise BackendError("model gave no structured output")
        return out
