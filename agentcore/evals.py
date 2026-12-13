"""Evals: does an agent give the right answer, and the same answer every time?

run_eval() runs each case N times on the chosen backend and reports
  accuracy    = share of cases whose most common answer matches the expected one
  consistency = average share of runs that gave that most common answer
A release needs both above the gates set by the owner. propose_release()
puts the result in the approval queue for owner AND reviewer; it can never
approve itself.
"""
from __future__ import annotations

import json
from collections import Counter
from typing import Any, Callable

from .agent import RunContext
from .approvals import ApprovalQueue


def _key(v: Any) -> str:
    return json.dumps(v, sort_keys=True, default=str)


def run_eval(agent, cases: list[dict], backend, make_ctx: Callable[[dict], RunContext], repeats: int = 5) -> dict:
    rows = []
    for case in cases:
        answers = []
        for _ in range(repeats):
            ctx = make_ctx(case)
            try:
                out = backend.run(agent, ctx)
                answers.append(_key(agent.eval_key(agent.output_model.model_validate(out).model_dump(mode="json"))))
            except Exception as exc:
                answers.append(f"ERROR: {type(exc).__name__}")
        top, count = Counter(answers).most_common(1)[0]
        rows.append({"case": case["id"], "expected": case["expected"], "modal_answer": json.loads(top)
                     if not top.startswith("ERROR") else top, "correct": top == _key(case["expected"]),
                     "consistency": round(count / repeats, 3), "answers_seen": len(set(answers))})
    n = len(rows) or 1
    return {"agent": agent.name, "backend": backend.name, "model_id": backend.model_id, "repeats": repeats,
            "cases": len(rows), "accuracy": round(sum(r["correct"] for r in rows) / n, 3),
            "consistency": round(sum(r["consistency"] for r in rows) / n, 3), "rows": rows}


def propose_release(queue: ApprovalQueue, subject: str, report: dict, gates: dict, run_id: str | None = None) -> dict:
    passed = report["accuracy"] >= gates.get("accuracy_min", 1.0) and \
        report["consistency"] >= gates.get("consistency_min", 0.9)
    payload = {"report": report, "gates": gates, "gates_passed": passed}
    if not passed:
        iid = queue.submit("incident", subject, f"Eval below gate for {report['agent']}", payload,
                           maker="supervisor", required_roles=["owner"], run_id=run_id)
        return {"gates_passed": False, "incident_id": iid}
    aid = queue.submit("release_gate", subject, f"Release {report['agent']} on {report['backend']}", payload,
                       maker="supervisor", required_roles=["owner", "reviewer"], run_id=run_id)
    return {"gates_passed": True, "approval_id": aid}
