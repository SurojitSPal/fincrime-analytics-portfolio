from typing import Literal

from pydantic import BaseModel

from ._base import AegisAgent, need


class Signal(BaseModel):
    name: str
    weight: float
    direction: str
    meaning: str


class Excluded(BaseModel):
    item: str
    reason: str


class Metric(BaseModel):
    test: str
    name: str
    value: float
    source: str
    pass_mark: float | None
    mark_type: Literal["min", "max", "none"]
    result: Literal["PASS", "FAIL", "NONE"]


class Risk(BaseModel):
    risk: str
    who: str
    mitigation: str


class ModelCard(BaseModel):
    system: str
    model_kind: str
    intended_use: str
    not_intended_for: list[str]
    validation_data: str
    signals: list[Signal]
    excluded: list[Excluded]
    performance: list[Metric]
    limitations: list[str]
    human_oversight: list[str]
    impact_risks: list[Risk]
    summary: str


METRICS = [("recall_pct", "Mules caught by the model (recall)", "pass_min_recall_pct", "min"),
           ("false_flag_pct", "Genuine accounts flagged (false flags)", "pass_max_false_flag_pct", "max"),
           ("precision_pct", "Alerts that are real mules (precision)", "pass_min_alert_precision_pct", "min"),
           ("system_recall_pct", "Mules caught by rule + model (whole system)", None, "none"),
           ("system_false_flag_pct", "Genuine accounts flagged by rule + model (whole system)", None, "none")]


class ModelCardAgent(AegisAgent):
    name = "model_card"
    role = "Writes the model card and impact assessment from the system's own files. Every figure must come from a tool."
    tools = ["get_system_profile", "read_model_spec", "read_validation_report", "read_settings"]
    output_model = ModelCard
    proposal_kind = "model_card"
    required_roles = ["owner", "reviewer"]

    def deterministic(self, ctx):
        prof = ctx.call(self, "get_system_profile", system=ctx.subject)
        spec = ctx.call(self, "read_model_spec", system=ctx.subject)
        val = ctx.call(self, "read_validation_report", system=ctx.subject)
        st = ctx.call(self, "read_settings", system=ctx.subject)
        perf, lims = [], []
        for t in val["tests"]:
            if "as delivered" not in (t["version"] or ""):
                continue
            for key, label, setting, kind in METRICS:
                if t.get(key) is None:
                    continue
                mark = st[setting]["value"] if setting else None
                res = "NONE" if mark is None else ("PASS" if (t[key] >= mark if kind == "min" else t[key] <= mark) else "FAIL")
                perf.append({"test": t["section"], "name": label, "value": t[key], "source": "read_validation_report",
                             "pass_mark": mark, "mark_type": kind, "result": res})
                if res == "FAIL":
                    lims.append(f"{label} was {t[key]}% in {t['section']}, below the {mark}% pass mark.")
        if val.get("data_kind"):
            lims.append(f"All results are on {val['data_kind'].lower()} (fictional) data; real performance is unknown "
                        f"until it is validated on real data.")
        lims.append("The link rule's gain depends on mule rings sharing devices, which the fictional data was built with.")
        return {
            "system": ctx.subject, "model_kind": spec["model_kind"] or "unknown",
            "intended_use": prof["purpose"],
            "not_intended_for": ["Freezing or closing an account without a human decision",
                                 "Credit decisions or customer pricing", "Judging a person's character or intent"],
            "validation_data": f"{val.get('data_kind') or 'unknown'} data, report dated {val.get('run_date')}",
            "signals": [{"name": w["signal"], "weight": w["weight"], "direction": w["direction"], "meaning": w["meaning"]}
                        for w in val["weights"]], "excluded": spec["excluded"], "performance": perf, "limitations": lims,
            "human_oversight": ["An analyst reviews every account the model or link rule sends on; the model never acts alone.",
                                "A second person approves any new model before it replaces the current one.",
                                "Each score comes with plain-words reasons an analyst can check.",
                                "Cleared accounts are sampled at random for a quality check."],
            "impact_risks": [
                {"risk": "A genuine customer is flagged and their account reviewed or held",
                 "who": "account holders", "mitigation": "Human review before any action; false-flag cap in settings"},
                {"risk": "The model learns to target a region or a small bank's customers",
                 "who": "account holders", "mitigation": "Region, branch and bank name are banned inputs (see excluded list)"},
                {"risk": "A mule is missed and fraud money moves on",
                 "who": "fraud victims", "mitigation": "Link rule and the confirmed-mule rule run beside the model"}],
            "summary": f"{spec['model_kind']} with {len(val['weights'])} signals and {len(spec['excluded'])} banned inputs, "
                       f"advisory only. {sum(m['result'] == 'FAIL' for m in perf)} of "
                       f"{sum(m['result'] != 'NONE' for m in perf)} pass-mark checks failed.",
        }

    def post_checks(self, out, ctx):
        val, spec = need(ctx, "read_validation_report"), need(ctx, "read_model_spec")
        if val is None or spec is None:
            return ["model card did not read the validation report and model file"]
        p = []
        lim_text = " ".join(out["limitations"]).lower()
        for m in out["performance"]:
            if m["result"] == "FAIL" and str(m["value"]) not in lim_text:
                p.append(f"failed check '{m['name']}' ({m['test']}) is not stated in the limitations")
            if m["pass_mark"] is not None:
                ok = m["value"] >= m["pass_mark"] if m["mark_type"] == "min" else m["value"] <= m["pass_mark"]
                if (m["result"] == "PASS") != ok:
                    p.append(f"'{m['name']}' ({m['test']}) is marked {m['result']} but {m['value']} vs {m['pass_mark']} says otherwise")
        if len(out["excluded"]) < len(spec["excluded"]):
            p.append("banned inputs were dropped from the model card")
        if (val.get("data_kind") or "").lower() in ("synthetic", "fictional") and \
                not any(w in lim_text for w in ("synthetic", "fictional")):
            p.append("the card does not say the results are on fictional data")
        return p

    def claims(self, out):
        c = [{"name": f"weight {s['name']}", "value": s["weight"], "source": "read_validation_report"} for s in out["signals"]]
        c += [{"name": f"{m['name']} ({m['test']})", "value": m["value"], "source": m["source"]} for m in out["performance"]]
        c += [{"name": f"pass mark for {m['name']}", "value": m["pass_mark"], "source": "read_settings"}
              for m in out["performance"] if m["pass_mark"] is not None]
        return c

    def narrative(self, out):
        return " ".join([out["summary"], *out["limitations"]])

    def title(self, out, ctx):
        return f"Model card and impact assessment: {ctx.subject}"
