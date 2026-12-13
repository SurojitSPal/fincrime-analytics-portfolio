"""Run ATLAS end to end.

    python -m atlas.run_atlas                      # no-model mode (default, free)
    python -m atlas.run_atlas --build              # rebuild the synthetic feed first
    python -m atlas.run_atlas --backend claude --confirm-paid   # paid run, owner's go-ahead only

Inputs : data/synthetic (Phase 1) and data/atlas (the feed with planted breaks).
Outputs: reports/atlas/  dq_results.csv, findings.csv, lineage.csv, lineage.mmd,
         impact.csv, tickets.csv, dictionary.csv, proposals.json, ATLAS_REPORT.md,
         audit.jsonl (hash-chained), approvals.sqlite (maker-checker queue).
Synthetic data only.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from . import _core  # noqa: F401
from agentcore.agent import RunContext
from agentcore.approvals import ApprovalQueue, Roster
from agentcore.audit import AuditTrail
from agentcore.guardrails import Budget
from agentcore.supervisor import Supervisor

from . import agents as ag
from . import lineage as ln
from .tools import AtlasData, build_registry

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def settings() -> dict:
    return json.loads((HERE / "config" / "agent_settings.json").read_text())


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


def run(phase1: Path, atlas: Path, out: Path, backend_name: str = "no-model", model: str | None = None,
        confirm_paid: bool = False) -> dict:
    cfg = settings()
    out.mkdir(parents=True, exist_ok=True)
    audit = AuditTrail(str(out / "audit.jsonl"))
    queue = ApprovalQueue(str(out / "approvals.sqlite"), audit, Roster.from_file(str(HERE / "config" / "roster.json")))
    data = AtlasData(phase1, atlas)
    reg = build_registry(audit, data)
    lin_all = {c.cde_id: ln.scenarios_for(data.lineage, c.table_name, c.field) for c in data.cde.itertuples()}
    budget = Budget(max_steps=cfg["max_steps"], max_tool_calls=cfg["max_tool_calls"], max_usd=cfg["max_usd_per_run"])
    ctx = RunContext(registry=reg, audit=audit, budget=budget, subject="themis-atlas",
                     inputs={"lineage_all": lin_all})
    sup = Supervisor(queue, backend=make_backend(backend_name, model, cfg, confirm_paid))
    results = sup.run_plan([cls() for cls in ag.PLAN], ctx)
    write_outputs(out, data, ctx, results, queue, audit)
    return {"run_id": ctx.run_id, "results": results, "ctx": ctx, "queue": queue, "audit": audit, "data": data}


def write_outputs(out, data, ctx, results, queue, audit):
    res, finds = data.profile()
    res.to_csv(out / "dq_results.csv", index=False)
    pd.DataFrame([dict(finding_id=f.finding_id, cde_id=f.cde_id, dimension=f.dimension, field=f.field,
                       key_type=f.key_type, keys_count=len(f.keys), measured_pct=f.measured_pct,
                       threshold_pct=f.threshold_pct, keys=";".join(map(str, f.keys)), note=f.note)
                  for f in finds]).to_csv(out / "findings.csv", index=False)
    data.lineage.to_csv(out / "lineage.csv", index=False)
    (out / "lineage.mmd").write_text(ln.mermaid(data.lineage, data.cde))
    imp = [data.impact(f.finding_id) for f in finds]
    if imp:
        pd.concat(imp, ignore_index=True).to_csv(out / "impact.csv", index=False)
    st = ctx.outputs.get("steward")
    if st:
        pd.DataFrame(st["tickets"]).to_csv(out / "tickets.csv", index=False)
        d = pd.DataFrame(st["dictionary"])
        d["read_by_scenarios"] = d["read_by_scenarios"].map(";".join)
        d.to_csv(out / "dictionary.csv", index=False)
    props = [dict(agent=r.agent, status=r.status, backend=r.backend, fell_back=r.fell_back,
                  approval_id=r.approval_id, incident_id=r.incident_id, problems=r.problems) for r in results]
    (out / "proposals.json").write_text(json.dumps({"run_id": ctx.run_id, "proposals": props}, indent=2))
    (out / "ATLAS_REPORT.md").write_text(report(ctx, results, queue, audit))


def report(ctx, results, queue, audit) -> str:
    p, i, s = ctx.outputs.get("profiler", {}), ctx.outputs.get("impact", {}), ctx.outputs.get("steward", {})
    v = audit.verify()
    L = ["# ATLAS run report (synthetic data)", "",
         f"Run {ctx.run_id}. Every item below is an agent proposal waiting for named people to approve or reject.", "",
         "## Agents", "", "| Agent | Status | Approval item | Needs |", "|---|---|---|---|"]
    for r in results:
        item = queue.get(r.approval_id) if r.approval_id else None
        needs = ", ".join(item["required_roles"]) if item else "owner (incident)"
        L.append(f"| {r.agent} | {r.status} | {r.approval_id or r.incident_id} | {needs} |")
    if p:
        L += ["", "## Findings", "", p["narrative"], "",
              "| Finding | Element | Dimension | Whole feed % | Worst day % | Worst day | Threshold % |",
              "|---|---|---|---|---|---|---|"]
        for f in p["findings"]:
            L.append(f"| {f['finding_id']} | {f['cde_id']} {f['field']} | {f['dimension']} | {f['measured_pct']:g} | "
                     f"{f['worst_day_pct']:g} | {f['worst_day'] or ''} | {f['threshold_pct']:g} |")
    if i:
        L += ["", "## Impact on monitoring", "", i["narrative"], "",
              "| Finding | Severity | Alerts lost | Alerts gained | Planted accounts among lost | Scenarios |",
              "|---|---|---|---|---|---|"]
        for it in i["items"]:
            sc = ", ".join(x["scenario_id"] for x in it["scenarios"])
            L.append(f"| {it['finding_id']} {it['cde_id']} | {it['severity']} | {it['total_lost']} | "
                     f"{it['total_gained']} | {it['total_hidden_planted']} | {sc} |")
        L += ["", "A lost alert on a planted case raises the probability that a genuine case goes unalerted. "
              "It is not a confirmed miss."]
    if s:
        L += ["", "## Draft tickets", "", "| Ticket | Severity | Owner | Title | Lookback |", "|---|---|---|---|---|"]
        for t in s["tickets"]:
            L.append(f"| {t['ticket_id']} | {t['severity']} | {t['owner_role']} | {t['title']} | "
                     f"{'yes' if t['lookback'] else 'no'} |")
    L += ["", "## Audit trail", "",
          f"{v['entries']} entries, chain {'intact' if v['ok'] else 'BROKEN'}, head {v['head'][:16]}.", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--phase1", default=str(ROOT / "data" / "synthetic"))
    ap.add_argument("--atlas", default=str(ROOT / "data" / "atlas"))
    ap.add_argument("--out", default=str(ROOT / "reports" / "atlas"))
    ap.add_argument("--build", action="store_true", help="rebuild the synthetic feed with planted breaks first")
    ap.add_argument("--backend", default=settings()["backend"], choices=["no-model", "claude"])
    ap.add_argument("--model", default=None)
    ap.add_argument("--confirm-paid", action="store_true")
    a = ap.parse_args()
    if a.build or not (Path(a.atlas) / "manifest.json").exists():
        subprocess.run([sys.executable, str(HERE / "build_feed.py"), "--phase1", a.phase1, "--out", a.atlas], check=True)
    r = run(Path(a.phase1), Path(a.atlas), Path(a.out), a.backend, a.model, a.confirm_paid)
    for x in r["results"]:
        print(f"{x.agent:9s} {x.status:9s} {x.approval_id or x.incident_id}  {'; '.join(x.problems)}")
    print(f"Report: {Path(a.out) / 'ATLAS_REPORT.md'}")


if __name__ == "__main__":
    main()
