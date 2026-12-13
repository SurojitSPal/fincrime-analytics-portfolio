from typing import Literal

from pydantic import BaseModel

from ._base import AegisAgent, need


class Finding(BaseModel):
    question: str
    answer: str
    ref_id: str
    verified: Literal["primary", "inferred"]


class Classification(BaseModel):
    system: str
    tier: Literal["prohibited", "high_risk", "transparency", "minimal", "out_of_scope"]
    eu_applies_directly: bool
    in_annex_iii: bool
    findings: list[Finding]
    obligations: list[str]
    rbi_materiality: Literal["high", "medium", "low"]
    materiality_reason: str
    inferred_points: list[str]
    summary: str


TIER_WORDS = {"prohibited": "prohibited practice", "high_risk": "high-risk", "transparency": "transparency duties only",
              "minimal": "not high-risk (minimal)", "out_of_scope": "not an AI system"}


class ClassificationAgent(AegisAgent):
    name = "classification"
    role = "Proposes the risk tier under the EU AI Act and RBI FREE-AI materiality, with a citation for each step."
    tools = ["get_system_profile", "classify_rules", "lookup_obligations"]
    output_model = Classification
    proposal_kind = "classification"
    required_roles = ["owner", "reviewer"]

    def deterministic(self, ctx):
        eng = ctx.call(self, "classify_rules", system=ctx.subject)
        ids = sorted({f["ref_id"] for f in eng["findings"]} | set(eng["obligations"]) | {eng["rbi_materiality"]["ref_id"]})
        kb = {r["id"]: r for r in ctx.call(self, "lookup_obligations", ids=ids)["found"]}
        findings = [{**f, "verified": kb[f["ref_id"]]["verified"]} for f in eng["findings"]]
        findings = [{k: f[k] for k in ("question", "answer", "ref_id", "verified")} for f in findings]
        inferred = sorted({f"{kb[i]['ref']} ({i}): inferred" for i in ids if kb[i]["verified"] == "inferred"})
        return {"system": ctx.subject, "tier": eng["tier"], "eu_applies_directly": eng["eu_applies_directly"],
                "in_annex_iii": eng["in_annex_iii"], "findings": findings, "obligations": eng["obligations"],
                "rbi_materiality": eng["rbi_materiality"]["level"], "materiality_reason": eng["rbi_materiality"]["why"],
                "inferred_points": inferred,
                "summary": f"Proposed EU AI Act tier: {TIER_WORDS[eng['tier']]}. RBI FREE-AI materiality "
                           f"(internal rating): {eng['rbi_materiality']['level']}."}

    def post_checks(self, out, ctx):
        eng = need(ctx, "classify_rules")
        if eng is None:
            return ["classification did not run the rules engine"]
        kb = {r["id"]: r for r in ctx.registry.spec("lookup_obligations").func(
            ids=[f["ref_id"] for f in out["findings"]] + out["obligations"])["found"]}
        p = []
        if out["tier"] != eng["tier"]:
            p.append(f"tier {out['tier']} disagrees with the rules engine ({eng['tier']}); a human must decide")
        if out["rbi_materiality"] != eng["rbi_materiality"]["level"]:
            p.append("materiality disagrees with the rules engine")
        for f in out["findings"]:
            if f["ref_id"] not in kb:
                p.append(f"unknown citation {f['ref_id']}")
            elif kb[f["ref_id"]]["verified"] != f["verified"]:
                p.append(f"{f['ref_id']} is marked {f['verified']} but the knowledge base says {kb[f['ref_id']]['verified']}")
        unknown = [o for o in out["obligations"] if o not in kb]
        if unknown:
            p.append(f"unknown obligations {unknown}")
        if set(eng["obligations"]) - set(out["obligations"]):
            p.append("obligations from the rules engine were dropped")
        return p

    def narrative(self, out):
        return out["summary"] + " " + out["materiality_reason"]

    def title(self, out, ctx):
        return f"Risk tier for {ctx.subject}: {TIER_WORDS[out['tier']]}"

    def eval_key(self, out):
        return out["tier"]
