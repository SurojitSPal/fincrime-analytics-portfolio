"""Run one THEMIS-Agent tuning cycle end to end.

    python -m tuning.run_themis                                # no-model mode (default, free)
    python -m tuning.run_themis --engine sql                   # measures from the SQL engine (staging runs)
    python -m tuning.run_themis --backend claude --confirm-paid    # paid run, owner's go-ahead only

Plan: coverage -> simulation -> challenger -> validator -> memo (agentcore supervisor).
Inputs : data/synthetic (Phase 1).
Outputs: reports/themis/  coverage.json, simulation.json, proposals.json, validation.json,
         CHANGE_MEMO.md, THEMIS_REPORT.md, audit.jsonl (hash-chained),
         approvals.sqlite (maker-checker queue), register.sqlite (rulebook versions).
Nothing changes the rulebook here. A change is applied only from an approved
rulebook_change item, with tuning/approve.py or the approval screen.
Synthetic data only.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import _core  # noqa: F401
from agentcore.agent import RunContext
from agentcore.approvals import ApprovalQueue, Roster
from agentcore.audit import AuditTrail
from agentcore.guardrails import Budget
from agentcore.supervisor import Supervisor

from . import agents as ag
from .data import ThemisData
from .register import Register
from .tools import build_registry

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def settings() -> dict:
    return json.loads((HERE / "config" / "agent_settings.json").read_text())


def roster() -> Roster:
    return Roster.from_file(str(HERE / "config" / "roster.json"))


def make_backend(name: str, model: str | None, cfg: dict, confirm_paid: bool):
    if name == "no-model":
        return None
    if name == "claude":
        if not confirm_paid:
            raise SystemExit("A Claude run costs money. Re-run with --confirm-paid once the owner has agreed.")
        from agentcore.backends import ClaudeAgentSDKBackend
        kw = {"max_budget_usd": cfg["max_usd_per_agent"]}
        if model or cfg.get("model"):
            kw["model"] = model or cfg["model"]
        return ClaudeAgentSDKBackend(**kw)
    raise SystemExit(f"Unknown backend {name}")


def open_stores(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    audit = AuditTrail(str(out / "audit.jsonl"))
    r = roster()
    queue = ApprovalQueue(str(out / "approvals.sqlite"), audit, r)
    register = Register(str(out / "register.sqlite"), audit, r)
    return audit, queue, register


def make_engine(kind: str, data_dir: Path):
    if kind == "reference":
        return None
    from engine.rule_engine import SqlEngine
    from load.load_phase1 import connect, read_env
    return SqlEngine(connect(read_env()))


def run(data_dir: Path, out: Path, backend_name: str = "no-model", model: str | None = None,
        confirm_paid: bool = False, engine: str = "reference", inputs: dict | None = None,
        plan=None, data: ThemisData | None = None) -> dict:
    cfg = settings()
    audit, queue, register = open_stores(out)
    base = ThemisData(data_dir)
    register.init_baseline(base.rulebook)
    # Agents tune the rulebook version in force, not the file on disk.
    data = data or ThemisData(data_dir, rulebook=register.rulebook(), engine=make_engine(engine, data_dir))
    reg = build_registry(audit, data, register=register)
    budget = Budget(max_steps=cfg["max_steps"], max_tool_calls=cfg["max_tool_calls"], max_usd=cfg["max_usd_per_run"])
    ctx = RunContext(registry=reg, audit=audit, budget=budget, subject="themis", inputs=inputs or {})
    sup = Supervisor(queue, backend=make_backend(backend_name, model, cfg, confirm_paid))
    results = sup.run_plan([cls() for cls in (plan or ag.PLAN)], ctx)
    write_outputs(out, ctx, results, queue, audit, register)
    return {"run_id": ctx.run_id, "results": results, "ctx": ctx, "queue": queue, "audit": audit,
            "register": register, "data": data}


def write_outputs(out, ctx, results, queue, audit, register):
    for name, fn in (("coverage", "coverage.json"), ("simulation", "simulation.json"),
                     ("challenger", "proposals.json"), ("validator", "validation.json")):
        if name in ctx.outputs:
            (out / fn).write_text(json.dumps(ctx.outputs[name], indent=1))
    if "memo" in ctx.outputs:
        (out / "CHANGE_MEMO.md").write_text(ctx.outputs["memo"]["memo_markdown"])
    (out / "THEMIS_REPORT.md").write_text(report(ctx, results, queue, audit, register))


def report(ctx, results, queue, audit, register) -> str:
    v = audit.verify()
    st = register.state()
    L = ["# THEMIS-Agent run report (synthetic data)", "",
         f"Run {ctx.run_id}. Rulebook in force: v{st['version']} ({st['kind']}). Every item below waits for named "
         "people to approve or reject. Agents propose; nothing here is in force.", "",
         "## Agents", "", "| Agent | Status | Backend | Queue item | Needs | Follow-up items |", "|---|---|---|---|---|---|"]
    for r in results:
        item = queue.get(r.approval_id) if r.approval_id else None
        needs = ", ".join(item["required_roles"]) if item else "owner (incident)"
        L.append(f"| {r.agent} | {r.status} | {r.backend}{' (fell back)' if r.fell_back else ''} | "
                 f"{r.approval_id or r.incident_id} | {needs} | {len(r.followup_ids)} |")
        if r.problems:
            L.append(f"|  | problems: {'; '.join(r.problems)} | | | | |")
    sim = ctx.outputs.get("simulation")
    if sim:
        L += ["", "## Scenarios on the tuning months", "",
              "| Scenario | Threshold | Tier | Alerts | Yield % | Capture % | BTL % | Misfits |", "|---|---|---|---|---|---|---|---|"]
        for s in sim["scenarios"]:
            mis = ", ".join(f"{m['segment']} {m['kind'].replace('_', ' ')}" for m in s["misfits"])
            f = lambda x: "" if x is None else f"{x:g}"
            L.append(f"| {s['scenario_id']} | {s['current_threshold']:g} | {s['tier']} | {s['alerts']} | {f(s['yield_pct'])} | "
                     f"{f(s['capture_pct'])} | {f(s['btl_pct'])} | {mis} |")
    val = ctx.outputs.get("validator")
    ch = {p["proposal_id"]: p for p in ctx.outputs.get("challenger", {}).get("proposals", [])}
    if val:
        L += ["", "## Proposals and held-out verdicts", "",
              "| Proposal | Scenario | Change | Tuning tier | Held-out tier | Verdict | Material |", "|---|---|---|---|---|---|---|"]
        for x in val["verdicts"]:
            p = ch.get(x["proposal_id"], {})
            h = x.get("held_out") or {}
            L.append(f"| {x['proposal_id']} | {x['scenario_id']} | {p.get('change_type', '').replace('_', ' ')} | "
                     f"{x.get('tuning_tier_before') or ''} to {x.get('tuning_tier_after') or ''} | "
                     f"{h.get('tier_before', '')} to {h.get('tier_after', '')} | {x['verdict']} | "
                     f"{'yes' if p.get('material') else 'no'} |")
        if val["findings"]:
            L += ["", "Held-out findings: " + " ".join(f["note"] for f in val["findings"])]
    L += ["", "## Approval queue", "", "| Item | Kind | Status | Needs | Title |", "|---|---|---|---|---|"]
    for it in queue.list():
        L.append(f"| {it['id']} | {it['kind']} | {it['status']} | {', '.join(it['required_roles'])} | {it['title']} |")
    L += ["", "## Audit trail", "", f"{v['entries']} entries, chain {'intact' if v['ok'] else 'BROKEN'}, head {v['head'][:16]}.", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(ROOT / "data" / "synthetic"))
    ap.add_argument("--out", default=str(ROOT / "reports" / "themis"))
    ap.add_argument("--engine", default="reference", choices=["reference", "sql"])
    ap.add_argument("--backend", default=settings()["backend"], choices=["no-model", "claude"])
    ap.add_argument("--model", default=None)
    ap.add_argument("--confirm-paid", action="store_true")
    a = ap.parse_args()
    r = run(Path(a.data), Path(a.out), a.backend, a.model, a.confirm_paid, a.engine)
    for x in r["results"]:
        print(f"{x.agent:10s} {x.status:9s} {x.approval_id or x.incident_id}  {'; '.join(x.problems)}")
    print(f"Memo:   {Path(a.out) / 'CHANGE_MEMO.md'}")
    print(f"Report: {Path(a.out) / 'THEMIS_REPORT.md'}")


if __name__ == "__main__":
    main()
