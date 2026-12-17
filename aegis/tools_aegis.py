"""AEGIS tools. All read-only: they look, measure and report. Agents never
write decisions; the supervisor turns their output into proposals for humans."""
from __future__ import annotations

import fnmatch
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

from agentcore.guardrails import scan_text, wrap_untrusted
from agentcore.tools import ToolRegistry

from . import readers, rules
from .workspace import Workspace, load_json

SYS = {"type": "object", "properties": {"system": {"type": "string", "pattern": "^[a-z0-9_-]{1,40}$"}},
       "required": ["system"], "additionalProperties": False}
NONE = {"type": "object", "properties": {}, "additionalProperties": False}

LEARNED_LIBS = ("sklearn", "xgboost", "lightgbm", "catboost", "torch", "tensorflow", "keras", "statsmodels")
LLM_LIBS = ("anthropic", "openai", "langchain", "langgraph", "claude_agent_sdk", "transformers", "google.generativeai",
            "google.genai", "mistralai", "cohere", "ollama", "llama_index")
DATA_EXT = (".xlsx", ".xls", ".csv", ".parquet", ".json", ".zip")
DOC_EXT = (".md", ".txt")
_IMPORT = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))", re.MULTILINE)


# Never read or fingerprint these, whatever a system's profile says: secrets (.env), local-only real
# data (local_real), editor and test caches, logs and generated reports. They are not part of the system,
# and reading them could pull real data or passwords into the governance record.
SKIP_DIRS = frozenset({"__pycache__", ".git", "data", "local_real", ".pytest_cache", ".mypy_cache", ".ruff_cache",
                       ".vscode", ".idea", ".venv", "venv", "env", "node_modules", "reports"})
SKIP_FILES = (".env", ".env.*", "*.env", "*.log", "*.pyc", "*.pyo", ".DS_Store", "Thumbs.db")


def _skipped_file(name: str) -> bool:
    return any(fnmatch.fnmatch(name, p) for p in SKIP_FILES)


def _files(root: str, ignore: list[str]):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            if _skipped_file(fn):
                continue
            rel = os.path.relpath(os.path.join(dirpath, fn), root).replace(os.sep, "/")
            if any(fnmatch.fnmatch(rel, p) for p in ignore):
                continue
            yield rel, os.path.join(dirpath, fn)


def build_registry(ws: Workspace, audit=None) -> ToolRegistry:
    reg = ToolRegistry(audit or ws.audit)

    @reg.register("get_system_profile", "Owner-attested facts about a registered AI system: purpose, decision role, "
                  "use-case tags and the yes/no facts used for classification.", SYS)
    def get_system_profile(system):
        return ws.profile(system)

    @reg.register("scan_repo", "Scan a system's code folder and list what it is made of: learned models, rule and "
                  "settings files, prompts, calls to AI services, data sources, data files, and documents. Document text "
                  "comes back marked untrusted.", SYS, untrusted_output=True)
    def scan_repo(system):
        prof = ws.profile(system)
        root = ws.code_root(system)
        out = {"system": system, "files": 0, "learned_models": [], "llm_calls": [], "rule_configs": [], "prompts": [],
               "sql": [], "data_files": [], "model_files": [], "documents": [], "injection_indicators": []}
        material = prof.get("material_patterns", [])
        for rel, full in _files(root, prof.get("ignore_patterns", [])):
            out["files"] += 1
            low = rel.lower()
            if low.endswith(".py"):
                text = open(full, encoding="utf-8", errors="replace").read()
                mods = {(a or b) for a, b in _IMPORT.findall(text)}
                for lib in LEARNED_LIBS:
                    if any(m == lib or m.startswith(lib + ".") for m in mods):
                        out["learned_models"].append({"path": rel, "library": lib})
                for lib in LLM_LIBS:
                    if any(m == lib or m.startswith(lib + ".") for m in mods):
                        out["llm_calls"].append({"path": rel, "library": lib})
            elif "/config/" in "/" + low and low.endswith(".csv"):
                out["rule_configs"].append(rel)
            elif low.startswith("prompts/") or "/prompts/" in low:
                out["prompts"].append(rel)
            elif low.endswith(".sql"):
                out["sql"].append(rel)
            elif low.endswith(DOC_EXT):
                text = open(full, encoding="utf-8", errors="replace").read()
                w = wrap_untrusted(text, f"{system}:{rel}", max_chars=1500)
                out["documents"].append({"path": rel, "indicators": w["indicators"], "excerpt": w})
                out["injection_indicators"] += [f"{rel}: {i}" for i in w["indicators"]]
            elif low.endswith(DATA_EXT) and any(fnmatch.fnmatch(rel, p) for p in material):
                out["model_files"].append(rel)  # saved model or model settings: fingerprinted as material, not stray data
            elif low.endswith(DATA_EXT) and "/validation/" not in "/" + low:
                out["data_files"].append(rel)
        return out

    @reg.register("classify_rules", "Run the tested classification rules (EU AI Act, RBI FREE-AI materiality) on a "
                  "system's profile. Each finding carries a knowledge-base id.", SYS)
    def classify_rules(system):
        return rules.classify(ws.profile(system))

    @reg.register("lookup_obligations", "Look up rules in the AEGIS knowledge base by id. Each has a source link and "
                  "says whether it was verified on the primary source or inferred.",
                  {"type": "object", "properties": {"ids": {"type": "array", "items": {"type": "string"}, "maxItems": 40}},
                   "required": ["ids"], "additionalProperties": False})
    def lookup_obligations(ids):
        by_id = {r["id"]: r for r in ws.knowledge["rules"]}
        return {"found": [by_id[i] for i in ids if i in by_id], "unknown": [i for i in ids if i not in by_id]}

    @reg.register("read_model_spec", "Read a system's model: kind, input signals, and the columns it is banned from "
                  "using with the reason for each.", SYS)
    def read_model_spec(system):
        return readers.read_model_spec(os.path.join(ws.code_root(system), "app", "ai_risk_score.py"))

    @reg.register("read_validation_report", "Read a system's latest validation report: test results against pass marks "
                  "and the learned signal weights.", SYS)
    def read_validation_report(system):
        return readers.read_validation_report(os.path.join(ws.code_root(system), "ml", "validation", "validation_report.md"))

    @reg.register("read_settings", "Read a system's settings file: thresholds, bands and pass marks.", SYS)
    def read_settings(system):
        return readers.read_settings(os.path.join(ws.code_root(system), "app", "config", "ai_risk_settings.csv"))

    @reg.register("run_self_check", "Run the system's own self-check script on a temporary copy and report pass or "
                  "fail. Uses only the fictional data the script makes itself.", SYS)
    def run_self_check(system):
        root = ws.code_root(system)
        script = os.path.join("ml", "check_ai_risk_score.py")
        if not os.path.exists(os.path.join(root, script)):
            return {"ran": False, "passed": False, "reason": "no self-check script"}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            dst = os.path.join(tmp, "sys")
            shutil.copytree(root, dst, ignore=shutil.ignore_patterns("__pycache__", "data", "*.xlsx"))
            env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC", "PG", "DATABASE"))}
            env["PYTHONIOENCODING"] = "utf-8"
            try:
                # stdin=DEVNULL: on Windows, inheriting a console-less stdin fails (WinError 50).
                p = subprocess.run([sys.executable, script], cwd=dst, stdin=subprocess.DEVNULL,
                                   capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   timeout=600, env=env)
            except subprocess.TimeoutExpired:
                return {"ran": True, "passed": False, "reason": "timed out"}
            tail = (p.stdout + p.stderr)[-1200:]
            return {"ran": True, "passed": p.returncode == 0 and "ALL CHECKS PASSED" in p.stdout,
                    "exit_code": p.returncode, "output_tail": wrap_untrusted(tail, f"{system}:self-check")}

    @reg.register("hash_manifest", "Fingerprint (SHA-256) every file of a system and mark which are material "
                  "(model code, model files, thresholds, prompts) and which are not.", SYS)
    def hash_manifest(system):
        prof = ws.profile(system)
        files = {}
        for rel, full in _files(ws.code_root(system), prof.get("ignore_patterns", [])):
            with open(full, "rb") as fh:
                h = hashlib.sha256(fh.read()).hexdigest()
            files[rel] = {"sha256": h, "material": any(fnmatch.fnmatch(rel, p) for p in prof.get("material_patterns", []))}
        return {"system": system, "files": files}

    @reg.register("get_baseline", "Get the last approved baseline fingerprint for a system, if a human approved one.", SYS)
    def get_baseline(system):
        item = ws.queue.latest_approved("baseline", system)
        if not item:
            return {"exists": False}
        return {"exists": True, "approval_id": item["id"], "files": item["payload"]["manifest"]}

    @reg.register("read_probe_results", "Read the latest NEMESIS probe results (repeat-run consistency and "
                  "hidden-instruction tests) for a system.", SYS)
    def read_probe_results(system):
        p = ws.probe_path(system)
        return load_json(p) if os.path.exists(p) else {"exists": False}

    @reg.register("verify_audit_trail", "Check that the AEGIS audit trail is unbroken (hash chain).", NONE)
    def verify_audit_trail():
        r = ws.audit.verify()
        return {"ok": r["ok"], "entries": r["entries"], "problems": r["problems"][:10]}

    @reg.register("list_open_items", "List open approvals and incidents for a system.", SYS)
    def list_open_items(system):
        return {"open": [{"id": i["id"], "kind": i["kind"], "title": i["title"], "required_roles": i["required_roles"]}
                         for i in ws.queue.list(status="pending", subject=system)]}

    return reg


def scan_injection(text: str) -> list[str]:
    return scan_text(text)
