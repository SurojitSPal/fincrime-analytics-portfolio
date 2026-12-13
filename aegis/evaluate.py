"""Classification eval on fictional cases (nemesis/eval_cases.json)."""
from __future__ import annotations

import json
import os
import shutil
import tempfile

from agentcore.evals import propose_release, run_eval

from .agents import ClassificationAgent
from .pipeline import make_ctx
from .tools_aegis import build_registry
from .workspace import PKG, Workspace, load_json


def run_classification_eval(ws: Workspace, backend, repeats: int | None = None, propose: bool = False) -> dict:
    cases = load_json(os.path.join(PKG, "nemesis", "eval_cases.json"))["cases"]
    repeats = repeats or ws.settings["eval_gates"]["repeats"]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        sysdir = os.path.join(tmp, "systems")
        os.makedirs(sysdir)
        for c in cases:
            if c["profile"] == "argus":
                shutil.copy(os.path.join(ws.systems_dir, "argus.json"), os.path.join(sysdir, "argus.json"))
            else:
                with open(os.path.join(sysdir, f"{c['id']}.json"), "w", encoding="utf-8") as fh:
                    json.dump({**c["profile"], "code_root": "none"}, fh)
        ews = Workspace(os.path.join(tmp, "home"), ws.repo_root, systems_dir=sysdir, config_dir=ws.config_dir)
        reg = build_registry(ews)
        report = run_eval(ClassificationAgent(), cases, backend, lambda c: make_ctx(ews, c["id"], reg), repeats)
    ws.audit.append("aegis", "eval_run", {k: report[k] for k in ("agent", "backend", "model_id", "accuracy", "consistency", "cases")})
    if propose:
        report["release"] = propose_release(ws.queue, "aegis", report, ws.settings["eval_gates"])
    return report
