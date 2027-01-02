"""The Claude Agent SDK backend, tested with a fake `query` so no live model
call or API key is needed. Checks the lock-down and the fallback."""
import anyio
import pytest

pytest.importorskip("claude_agent_sdk", reason="optional paid SDK is not installed")
from claude_agent_sdk import ResultMessage

from agentcore.backends import BackendError, ClaudeAgentSDKBackend
from agentcore.supervisor import Supervisor

from aegis.agents import ClassificationAgent
from aegis.pipeline import make_ctx


def fake_query(structured=None, subtype="success", is_error=False, cost=0.01, capture=None):
    async def q(prompt, options):
        if capture is not None:
            capture["prompt"], capture["options"] = prompt, options
        yield ResultMessage(subtype=subtype, duration_ms=1, duration_api_ms=1, is_error=is_error, num_turns=2,
                            session_id="test", total_cost_usd=cost, structured_output=structured)
    return q


def test_options_are_locked_down(ws):
    cap = {}
    ctx = make_ctx(ws, "argus")
    agent = ClassificationAgent()
    good = agent.deterministic(make_ctx(ws, "argus"))
    be = ClaudeAgentSDKBackend(query_fn=fake_query(good, capture=cap))
    assert be.run(agent, ctx)["tier"] == "minimal"
    o = cap["options"]
    assert o.tools == [] and o.setting_sources == []
    assert sorted(o.allowed_tools) == sorted(f"mcp__tools__{t}" for t in agent.tools)
    assert o.output_format["type"] == "json_schema" and "tier" in o.output_format["schema"]["properties"]
    assert o.max_turns and o.max_budget_usd
    assert "untrusted" in o.system_prompt and "never say a decision is final" in o.system_prompt.lower()

    async def ask(name):
        return await o.can_use_tool(name, {}, None)
    assert type(anyio.run(ask, "mcp__tools__classify_rules")).__name__ == "PermissionResultAllow"
    assert type(anyio.run(ask, "Bash")).__name__ == "PermissionResultDeny"
    assert any(e["event"] == "tool_denied" and e["payload"]["tool"] == "Bash" for e in ws.audit.entries())


def test_errors_raise(ws):
    a = ClassificationAgent()
    with pytest.raises(BackendError):
        ClaudeAgentSDKBackend(query_fn=fake_query(None, "error_max_structured_output_retries", True)).run(a, make_ctx(ws, "argus"))
    with pytest.raises(BackendError):
        ClaudeAgentSDKBackend(query_fn=fake_query(None, "error_max_budget_usd", True)).run(a, make_ctx(ws, "argus"))


def test_model_failure_falls_back_to_tested_logic(ws):
    be = ClaudeAgentSDKBackend(query_fn=fake_query(None, "error_max_turns", True))
    res = Supervisor(ws.queue, backend=be).run_agent(ClassificationAgent(), make_ctx(ws, "argus"))
    assert res.status == "submitted" and res.fell_back and res.output["tier"] == "minimal"
    assert any(e["event"] == "backend_error" for e in ws.audit.entries())


def test_model_that_overrules_engine_is_held(ws):
    a = ClassificationAgent()
    bad = a.deterministic(make_ctx(ws, "argus"))
    bad["tier"] = "high_risk"
    be = ClaudeAgentSDKBackend(query_fn=fake_query(bad))
    ctx = make_ctx(ws, "argus")
    ctx.call(a, "classify_rules", system="argus")   # what the model would have called through MCP
    res = Supervisor(ws.queue, backend=be).run_agent(a, ctx)
    assert res.status == "held" and any("disagrees with the rules engine" in p for p in res.problems)


def test_spend_counts_against_budget(ws):
    a = ClassificationAgent()
    good = a.deterministic(make_ctx(ws, "argus"))
    ctx = make_ctx(ws, "argus")
    ctx.budget.max_usd = 0.05
    from agentcore.guardrails import BudgetExceeded
    with pytest.raises(BudgetExceeded):
        ClaudeAgentSDKBackend(query_fn=fake_query(good, cost=0.2)).run(a, ctx)
