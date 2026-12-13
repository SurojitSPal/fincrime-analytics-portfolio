"""AEGIS command line.

  python -m aegis.cli run argus                 run probes + 5 agents (no-model by default)
  python -m aegis.cli run argus --backend claude   same with Claude agents (needs ANTHROPIC_API_KEY)
  python -m aegis.cli queue                     list items waiting for a decision
  python -m aegis.cli show CLA-1234abcd         show one item in full
  python -m aegis.cli approve CLA-1234abcd --as "Surojit S Pal" --role owner --note "..."
  python -m aegis.cli reject  CLA-1234abcd --as "Surojit S Pal" --role owner --note "..."
  python -m aegis.cli verify                    check the audit trail is unbroken
  python -m aegis.cli pack argus                build the governance pack (md + html)
  python -m aegis.cli eval                      classification eval: accuracy and consistency
  python -m aegis.cli serve-mcp --agent classification   serve that agent's tools over MCP (stdio)

Common options: --home (state folder, default ./aegis_data) and --repo (folder that holds argus/).
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .workspace import Workspace


def _ws(a) -> Workspace:
    return Workspace(a.home, a.repo)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="aegis", description="AEGIS agentic AI governance")
    ap.add_argument("--home", default=os.environ.get("AEGIS_HOME", "aegis_data"))
    ap.add_argument("--repo", default=os.environ.get("AEGIS_REPO", "."))
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("system"); r.add_argument("--backend", choices=["no-model", "claude"])
    r.add_argument("--no-probes", action="store_true")
    sub.add_parser("queue")
    s = sub.add_parser("show"); s.add_argument("item")
    for name in ("approve", "reject"):
        d = sub.add_parser(name); d.add_argument("item"); d.add_argument("--as", dest="person", required=True)
        d.add_argument("--role", required=True); d.add_argument("--note", default="")
    sub.add_parser("verify")
    p = sub.add_parser("pack"); p.add_argument("system")
    e = sub.add_parser("eval"); e.add_argument("--backend", choices=["no-model", "claude"]); e.add_argument("--repeats", type=int)
    e.add_argument("--propose-release", action="store_true")
    m = sub.add_parser("serve-mcp"); m.add_argument("--agent", default="classification")
    a = ap.parse_args(argv)
    ws = _ws(a)

    if a.cmd == "run":
        from .pipeline import make_backend, run_system
        res = run_system(ws, a.system, backend=make_backend(ws, a.backend), probes=not a.no_probes)
        print(f"Run {res['run_id']} on {res['system']} ({res['backend']}). Probes: {res['probes']}")
        for x in res["results"]:
            line = f"  {x['agent']:<15} {x['status']:<10} {x['approval_id'] or x['incident_id']}"
            if x["followups"]:
                line += f"  + incidents {', '.join(x['followups'])}"
            print(line)
            for pr in x["problems"]:
                print(f"      problem: {pr}")
        print("Nothing is final until a named person approves it: python -m aegis.cli queue")
    elif a.cmd == "queue":
        items = ws.queue.list(status="pending")
        if not items:
            print("Nothing waiting.")
        for i in items:
            done = {d["role"] for d in i["decisions"]}
            need = [x for x in i["required_roles"] if x not in done]
            print(f"{i['id']:<14} {i['kind']:<20} needs {','.join(need):<16} {i['title']}")
    elif a.cmd == "show":
        print(json.dumps(ws.queue.get(a.item), indent=1, ensure_ascii=False))
    elif a.cmd in ("approve", "reject"):
        from agentcore.approvals import ApprovalError
        try:
            res = ws.queue.decide(a.item, a.person, a.role, "approve" if a.cmd == "approve" else "reject", a.note)
            print(f"{a.item}: recorded. Status now {res['status']}.")
        except ApprovalError as exc:
            print(exc)
            sys.exit(2)
    elif a.cmd == "verify":
        v = ws.audit.verify()
        print("Audit trail unbroken." if v["ok"] else "AUDIT TRAIL BROKEN", f"{v['entries']} entries.")
        for pr in v["problems"][:10]:
            print("  ", pr)
        sys.exit(0 if v["ok"] else 1)
    elif a.cmd == "pack":
        from .pack import build_pack
        res = build_pack(ws, a.system)
        print(f"{res['status']}\n  {res['markdown']}\n  {res['html']}")
    elif a.cmd == "eval":
        from .evaluate import run_classification_eval
        from .pipeline import make_backend
        rep = run_classification_eval(ws, make_backend(ws, a.backend), a.repeats, propose=a.propose_release)
        print(f"Accuracy {rep['accuracy']}, consistency {rep['consistency']} on {rep['cases']} cases ({rep['backend']}).")
        for row in rep["rows"]:
            print(f"  {row['case']:<18} expected {row['expected']:<13} got {str(row['modal_answer']):<13} "
                  f"{'OK' if row['correct'] else 'WRONG'}  consistency {row['consistency']}")
        if rep.get("release"):
            print("Release:", rep["release"])
    elif a.cmd == "serve-mcp":
        import anyio

        from agentcore.mcp_server import build_mcp_server, serve_stdio

        from .agents import ALL
        from .tools_aegis import build_registry
        agent = {A.name: A for A in ALL}[a.agent]
        server = build_mcp_server(build_registry(ws), agent.tools, agent=f"mcp:{a.agent}", name=f"aegis-{a.agent}")
        anyio.run(serve_stdio, server)


if __name__ == "__main__":
    main()
