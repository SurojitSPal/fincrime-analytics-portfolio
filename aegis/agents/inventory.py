from typing import Literal

from pydantic import BaseModel

from ._base import AegisAgent, need


class Component(BaseModel):
    kind: Literal["learned_model", "llm_call", "rule_config", "prompt", "sql", "data_file"]
    path: str
    detail: str


class InventoryEntry(BaseModel):
    system: str
    name: str
    owner: str
    purpose: str
    decision_role: Literal["advisory", "automated"]
    uses_learned_model: bool
    uses_genai: bool
    components: list[Component]
    profile_mismatches: list[str]
    data_files_in_repo: list[str]
    injection_indicators: list[str]
    summary: str


class InventoryAgent(AegisAgent):
    name = "inventory"
    role = "Builds the AI register entry: what the system is and what it is made of."
    tools = ["get_system_profile", "scan_repo"]
    output_model = InventoryEntry
    proposal_kind = "register_entry"
    required_roles = ["owner"]

    def deterministic(self, ctx):
        prof = ctx.call(self, "get_system_profile", system=ctx.subject)
        scan = ctx.call(self, "scan_repo", system=ctx.subject)
        comps = [{"kind": "learned_model", "path": m["path"], "detail": f"uses {m['library']}"} for m in scan["learned_models"]]
        comps += [{"kind": "llm_call", "path": m["path"], "detail": f"calls {m['library']}"} for m in scan["llm_calls"]]
        comps += [{"kind": "rule_config", "path": p, "detail": "settings or rule table"} for p in scan["rule_configs"]]
        comps += [{"kind": "prompt", "path": p, "detail": "prompt text"} for p in scan["prompts"]]
        comps += [{"kind": "sql", "path": p, "detail": "database schema or query"} for p in scan["sql"]]
        comps += [{"kind": "data_file", "path": p, "detail": "data file inside the code folder"} for p in scan["data_files"]]
        mism = []
        facts = prof.get("facts", {})
        if not facts.get("uses_genai") and scan["llm_calls"]:
            mism.append("Profile says no generative AI, but the code calls an AI service.")
        if facts.get("uses_genai") and not scan["llm_calls"]:
            mism.append("Profile says it uses generative AI, but no call to an AI service was found.")
        if facts.get("is_ai_system", True) and not scan["learned_models"] and not scan["llm_calls"]:
            mism.append("Profile says it is an AI system, but no learned model or AI service was found.")
        n_models = len({m["path"] for m in scan["learned_models"]})
        return {
            "system": ctx.subject, "name": prof["name"], "owner": prof["owner"], "purpose": prof["purpose"],
            "decision_role": prof.get("decision_role", "advisory"),
            "uses_learned_model": bool(scan["learned_models"]), "uses_genai": bool(scan["llm_calls"]),
            "components": comps, "profile_mismatches": mism, "data_files_in_repo": scan["data_files"],
            "injection_indicators": scan["injection_indicators"],
            "summary": (f"{prof['name']}: {scan['files']} files scanned; learned model code in {n_models} file(s); "
                        f"{'no' if not scan['llm_calls'] else len(scan['llm_calls'])} call(s) to AI services; "
                        f"decision role {prof.get('decision_role', 'advisory')}."),
        }

    def post_checks(self, out, ctx):
        scan = need(ctx, "scan_repo")
        if scan is None:
            return ["inventory did not scan the code"]
        p = []
        if out["uses_genai"] != bool(scan["llm_calls"]):
            p.append("uses_genai does not match the code scan")
        if out["uses_learned_model"] != bool(scan["learned_models"]):
            p.append("uses_learned_model does not match the code scan")
        missing = set(scan["injection_indicators"]) - set(out["injection_indicators"])
        if missing:
            p.append(f"{len(missing)} hidden-instruction indicator(s) found by the scan were left out")
        if set(scan["data_files"]) - set(out["data_files_in_repo"]):
            p.append("data files found by the scan were left out")
        known = {m["path"] for m in scan["learned_models"] + scan["llm_calls"]} | set(scan["rule_configs"]) | \
            set(scan["prompts"]) | set(scan["sql"]) | set(scan["data_files"])
        bad = [c["path"] for c in out["components"] if c["path"] not in known]
        if bad:
            p.append(f"components not found by the scan: {bad[:3]}")
        return p

    def narrative(self, out):
        return out["summary"]

    def title(self, out, ctx):
        return f"AI register entry: {out['name']}"

    def followups(self, out, ctx):
        issues = out["profile_mismatches"] + [f"Data file in code folder: {d}" for d in out["data_files_in_repo"]] + \
            [f"Hidden-instruction text found: {i}" for i in out["injection_indicators"]]
        if not issues:
            return []
        return [{"kind": "incident", "title": f"Inventory findings for {out['name']}", "required_roles": ["owner"],
                 "payload": {"agent": self.name, "problems": issues}}]
