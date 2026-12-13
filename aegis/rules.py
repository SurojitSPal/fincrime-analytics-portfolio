"""Classification rules engine: plain, tested logic with a citation per step.

The classification agent may explain and cross-check, but it can never
overrule this engine: a disagreement is held for the owner to look at.
Tier order: prohibited > high_risk > transparency > minimal.
"""
from __future__ import annotations

# Use-case tags that fall in an Annex III area. Refs are at area level
# (area headings verified on the EC AI Act Service Desk, 12 Dec 2026),
# except credit scoring, where point 5(b) was read word for word.
ANNEX_III_TAGS = {
    "biometric_identification": ("Annex III, area 1 (biometrics)", "EUAI-ANNEX3"),
    "critical_infrastructure": ("Annex III, area 2 (critical infrastructure)", "EUAI-ANNEX3"),
    "education_admission": ("Annex III, area 3 (education and vocational training)", "EUAI-ANNEX3"),
    "employment_recruitment": ("Annex III, area 4 (employment and workers management)", "EUAI-ANNEX3"),
    "employment_monitoring": ("Annex III, area 4 (employment and workers management)", "EUAI-ANNEX3"),
    "credit_scoring": ("Annex III, point 5(b) (creditworthiness and credit score)", "EUAI-ANNEX3-5B"),
    "life_health_insurance_pricing": ("Annex III, area 5 (essential private and public services)", "EUAI-ANNEX3"),
    "law_enforcement": ("Annex III, area 6 (law enforcement)", "EUAI-ANNEX3"),
    "migration_border": ("Annex III, area 7 (migration, asylum and border control)", "EUAI-ANNEX3"),
    "justice_democracy": ("Annex III, area 8 (justice and democratic processes)", "EUAI-ANNEX3"),
}
TIER_ORDER = ["minimal", "transparency", "high_risk", "prohibited"]


def _f(question, answer, ref_id, effect=None):
    return {"question": question, "answer": answer, "ref_id": ref_id, "effect": effect}


def classify(profile: dict) -> dict:
    f = profile.get("facts", {})
    tags = set(f.get("use_case_tags", []))
    findings, obligations, tier = [], ["EUAI-ART4", "EUAI-ART113"], "minimal"

    def raise_tier(t):
        nonlocal tier
        if TIER_ORDER.index(t) > TIER_ORDER.index(tier):
            tier = t

    findings.append(_f("Is it an AI system?",
                       "Yes. It infers outputs (scores, flags) from input data with some autonomy." if f.get("is_ai_system", True)
                       else "No. Fixed rules written by people, no inference.", "EUAI-ART3-1"))
    if not f.get("is_ai_system", True):
        return {"tier": "out_of_scope", "findings": findings, "obligations": [], "in_annex_iii": False,
                "eu_applies_directly": False, "rbi_materiality": _materiality(profile)}

    eu = bool(f.get("eu_market"))
    findings.append(_f("Does the EU AI Act apply directly?",
                       "Yes, it is placed on the market or used in the EU." if eu else
                       "No, it is not used in the EU. Assessed as if an EU bank deployed it, as a benchmark.",
                       "EUAI-ART2-SCOPE"))

    # Prohibited practices (Article 5)
    if f.get("emotion_recognition") and f.get("workplace_or_education"):
        raise_tier("prohibited")
        findings.append(_f("Is it a prohibited practice?", "Yes. It infers emotions at work or in education.",
                           "EUAI-ART5-1F", "prohibited"))
    if f.get("solely_profiling_crime_prediction"):
        raise_tier("prohibited")
        findings.append(_f("Is it a prohibited practice?",
                           "Yes. It predicts crime risk of a person based solely on profiling.", "EUAI-ART5-1D", "prohibited"))
    elif tags & {"financial_fraud_detection", "aml_mule_detection", "law_enforcement"}:
        ok = f.get("human_review_before_action") and f.get("based_on_objective_facts")
        findings.append(_f("Is it the crime-prediction practice banned by Article 5(1)(d)?",
                           "No. It supports a human review that is based on objective facts linked to the complaints."
                           if ok else "Unclear. Human review or objective facts are missing; the owner must check.",
                           "EUAI-ART5-1D", None if ok else "needs_review"))

    # High-risk (Annex III, Article 6)
    hits = []
    for tag in sorted(tags):
        if tag not in ANNEX_III_TAGS:
            continue
        ref, rid = ANNEX_III_TAGS[tag]
        if tag == "credit_scoring" and "financial_fraud_detection" in tags:
            findings.append(_f("Is the credit use high-risk under Annex III point 5(b)?",
                               "No. Point 5(b) excludes AI used to detect financial fraud.", "EUAI-ANNEX3-5B"))
            continue
        hits.append((tag, ref, rid))
    if not hits:
        listed = "AML and fraud detection are not listed in Annex III" if tags & {"aml_mule_detection", "financial_fraud_detection"} \
            else "None of its uses is listed in Annex III"
        findings.append(_f("Is it in an Annex III high-risk area?", f"No. {listed}.", "EUAI-ANNEX3"))
    else:
        for tag, ref, rid in hits:
            findings.append(_f("Is it in an Annex III high-risk area?", f"Yes: {ref}.", rid))
        if f.get("profiles_natural_persons"):
            raise_tier("high_risk")
            findings.append(_f("Can it use the Article 6(3) exception?",
                               "No. It profiles natural persons, so it is always high-risk.", "EUAI-ART6-3", "high_risk"))
        elif f.get("art6_3_derogation"):
            findings.append(_f("Can it use the Article 6(3) exception?",
                               f"Possibly ({f['art6_3_derogation']}). The provider must document this and register it.",
                               "EUAI-ART6-3"))
            obligations.append("EUAI-ART6-4")
        else:
            raise_tier("high_risk")
            findings.append(_f("Can it use the Article 6(3) exception?", "No exception claimed, so it is high-risk.",
                               "EUAI-ART6-3", "high_risk"))
    if tier == "high_risk":
        obligations.append("EUAI-ART26")

    # Transparency (Article 50)
    if f.get("interacts_with_people") or f.get("generates_content"):
        raise_tier("transparency")
        obligations.append("EUAI-ART50")
        findings.append(_f("Does it talk to people or make content?", "Yes. People must be told it is AI.", "EUAI-ART50"))
    else:
        findings.append(_f("Does it talk to people or make content?", "No. Article 50 does not apply.", "EUAI-ART50"))

    obligations += ["RBI-FREEAI-SUTRA2", "RBI-FREEAI-SUTRA5", "RBI-FREEAI-POLICY", "NIST-GOV-1.6", "NIST-MANAGE-4.1"]
    return {"tier": tier, "findings": findings, "obligations": sorted(set(obligations)), "in_annex_iii": bool(hits),
            "eu_applies_directly": eu, "rbi_materiality": _materiality(profile)}


def _materiality(profile: dict) -> dict:
    acts = " ".join(profile.get("possible_actions_downstream", [])).lower()
    role = profile.get("decision_role", "advisory")
    if role != "advisory" or any(w in acts for w in ("freeze", "lien", "report", "decline", "close")):
        level, why = "high", "Its output can lead to a freeze, lien or report on a customer, even after human review."
    elif profile.get("affected_people"):
        level, why = "medium", "It affects people but leads to no action on their accounts."
    else:
        level, why = "low", "No customer impact."
    return {"level": level, "why": why, "ref_id": "RBI-FREEAI-MATERIALITY"}
