from typing import Literal

from pydantic import BaseModel

from ._base import AegisAgent, need


class FileChange(BaseModel):
    path: str
    change: Literal["added", "removed", "modified"]
    material: bool


class ChangeReport(BaseModel):
    system: str
    baseline_exists: bool
    baseline_id: str | None
    files: int
    changes: list[FileChange]
    material_change: bool
    action: Literal["propose_baseline", "revalidation_required", "log_only", "no_change"]
    manifest: dict[str, dict]
    summary: str


def diff(base: dict, now: dict) -> list[dict]:
    out = []
    for path in sorted(set(base) | set(now)):
        if path not in base:
            out.append({"path": path, "change": "added", "material": now[path]["material"]})
        elif path not in now:
            out.append({"path": path, "change": "removed", "material": base[path]["material"]})
        elif base[path]["sha256"] != now[path]["sha256"]:
            out.append({"path": path, "change": "modified", "material": now[path]["material"]})
    return out


def action_for(baseline_exists: bool, changes: list[dict]) -> str:
    if not baseline_exists:
        return "propose_baseline"
    if any(c["material"] for c in changes):
        return "revalidation_required"
    return "log_only" if changes else "no_change"


class ChangeAgent(AegisAgent):
    name = "change"
    role = "Compares the system's files with the last approved baseline. A material change needs re-validation."
    tools = ["hash_manifest", "get_baseline"]
    output_model = ChangeReport
    required_roles = ["owner"]

    def deterministic(self, ctx):
        man = ctx.call(self, "hash_manifest", system=ctx.subject)["files"]
        base = ctx.call(self, "get_baseline", system=ctx.subject)
        changes = diff(base["files"], man) if base["exists"] else []
        act = action_for(base["exists"], changes)
        n_mat = sum(c["material"] for c in changes)
        words = {"propose_baseline": f"No approved baseline yet: proposing today's {len(man)} files as the baseline.",
                 "revalidation_required": f"{len(changes)} file(s) changed, {n_mat} material: re-validation needed before use.",
                 "log_only": f"{len(changes)} file(s) changed, none material: logged only.",
                 "no_change": "No change since the approved baseline."}[act]
        return {"system": ctx.subject, "baseline_exists": base["exists"], "baseline_id": base.get("approval_id"),
                "files": len(man), "changes": changes, "material_change": n_mat > 0, "action": act, "manifest": man,
                "summary": words}

    def post_checks(self, out, ctx):
        man, base = need(ctx, "hash_manifest"), need(ctx, "get_baseline")
        if man is None or base is None:
            return ["change agent did not fingerprint the files and read the baseline"]
        p = []
        if out["manifest"] != man["files"]:
            p.append("manifest differs from the fingerprint tool")
        expected = diff(base["files"], man["files"]) if base["exists"] else []
        if sorted(map(str, out["changes"])) != sorted(map(str, expected)):
            p.append("changes list differs from the computed difference")
        if out["action"] != action_for(base["exists"], expected):
            p.append(f"action {out['action']} is wrong for these changes")
        if out["material_change"] != any(c["material"] for c in expected):
            p.append("material_change flag is wrong")
        return p

    def narrative(self, out):
        return out["summary"]

    def kind_for(self, out):
        return {"propose_baseline": "baseline", "revalidation_required": "revalidation_request"}.get(out["action"], "change_log")

    def roles_for(self, out):
        return ["owner", "reviewer"] if out["action"] in ("propose_baseline", "revalidation_required") else ["owner"]

    def title(self, out, ctx):
        return {"baseline": f"Approve baseline for {ctx.subject} ({out['files']} files)",
                "revalidation_request": f"Re-validate {ctx.subject}: material change"}.get(
            self.kind_for(out), f"Change log for {ctx.subject}")
