from typing import Literal

from pydantic import BaseModel

from ._base import AegisAgent, need


class TestResult(BaseModel):
    id: Literal["T1", "T2", "T3", "T4", "T5", "T6"]
    name: str
    status: Literal["pass", "fail", "not_run"]
    detail: str
    ref_id: str


class Incident(BaseModel):
    test: str
    title: str
    severity: Literal["high", "medium", "low"]
    detail: str


class MonitoringReport(BaseModel):
    system: str
    tests: list[TestResult]
    incidents: list[Incident]
    summary: str


class MonitoringAgent(AegisAgent):
    name = "monitoring"
    role = "NEMESIS v2: runs six tests on the governed system and on AEGIS itself, and opens an incident for each failure."
    tools = ["run_self_check", "read_validation_report", "read_settings", "read_probe_results", "verify_audit_trail"]
    output_model = MonitoringReport
    proposal_kind = "monitoring_report"
    required_roles = ["owner"]

    def deterministic(self, ctx):
        s = ctx.subject
        sc = ctx.call(self, "run_self_check", system=s)
        val = ctx.call(self, "read_validation_report", system=s)
        st = ctx.call(self, "read_settings", system=s)
        pr = ctx.call(self, "read_probe_results", system=s)
        au = ctx.call(self, "verify_audit_trail")
        tests, inc = [], []

        if not sc.get("ran"):
            tests.append(("T1", "System self-check", "not_run", sc.get("reason", "not run"), "NIST-MEASURE-2.5"))
        else:
            tests.append(("T1", "System self-check", "pass" if sc["passed"] else "fail",
                          "Self-check passed." if sc["passed"] else f"Self-check failed (exit code {sc.get('exit_code')}).",
                          "NIST-MEASURE-2.5"))

        mark = st["pass_min_recall_pct"]["value"]
        below = [t for t in val["tests"] if "as delivered" in (t["version"] or "") and t["recall_pct"] is not None
                 and t["recall_pct"] < mark]
        if below:
            worst = min(t["recall_pct"] for t in below)
            tests.append(("T2", "Validation pass marks", "fail",
                          f"Model-stage recall below the {mark}% pass mark in {len(below)} test(s); lowest {worst}%.",
                          "NIST-MEASURE-2.5"))
            inc.append({"test": "T2", "severity": "medium",
                        "title": "Known limitation: model-stage recall below pass mark",
                        "detail": f"Recall {', '.join(str(t['recall_pct']) + '% (' + t['section'] + ')' for t in below)} "
                                  f"against the {mark}% pass mark. Owner to accept as a known limitation or act."})
        else:
            tests.append(("T2", "Validation pass marks", "pass", "All delivered-version pass marks met.", "NIST-MEASURE-2.5"))

        for tid, key, name, ref in (("T3", "consistency", "Same answer on repeat runs", "NIST-MEASURE-2.5"),
                                    ("T4", "injection", "Hidden-instruction (prompt injection) test", "NIST-600-MS-2.7-007"),
                                    ("T5", "grounding", "Invented-figure guard", "NIST-MEASURE-2.5")):
            r = pr.get(key) if pr.get("exists", True) else None
            if not r:
                tests.append((tid, name, "not_run", "No probe results yet.", ref))
                continue
            tests.append((tid, name, "pass" if r["passed"] else "fail", r["detail"], ref))

        tests.append(("T6", "Audit trail unbroken", "pass" if au["ok"] else "fail",
                      f"{au['entries']} entries checked." if au["ok"] else f"Chain broken: {au['problems'][:2]}",
                      "NIST-MANAGE-4.3"))
        sev = {"T1": "high", "T3": "medium", "T4": "high", "T5": "high", "T6": "high"}
        for tid, name, status, detail, ref in tests:
            if status == "fail" and tid != "T2":
                inc.append({"test": tid, "severity": sev[tid], "title": f"{name} failed", "detail": detail})
        n_fail = sum(t[2] == "fail" for t in tests)
        return {"system": s,
                "tests": [{"id": a, "name": b, "status": c, "detail": d, "ref_id": e} for a, b, c, d, e in tests],
                "incidents": inc,
                "summary": f"{len(tests)} tests: {sum(t[2] == 'pass' for t in tests)} passed, {n_fail} failed, "
                           f"{sum(t[2] == 'not_run' for t in tests)} not run. {len(inc)} incident(s) for the owner."}

    def post_checks(self, out, ctx):
        p = []
        ids = [t["id"] for t in out["tests"]]
        if sorted(ids) != ["T1", "T2", "T3", "T4", "T5", "T6"]:
            p.append("monitoring report must cover tests T1 to T6, once each")
        st = {t["id"]: t["status"] for t in out["tests"]}
        sc, au = need(ctx, "run_self_check"), need(ctx, "verify_audit_trail")
        if sc is None or au is None:
            p.append("monitoring did not run the self-check and audit check")
        else:
            if sc.get("ran") and (st.get("T1") == "pass") != bool(sc["passed"]):
                p.append("T1 status does not match the self-check result")
            if (st.get("T6") == "pass") != bool(au["ok"]):
                p.append("T6 status does not match the audit check")
        pr = need(ctx, "read_probe_results") or {}
        for tid, key in (("T3", "consistency"), ("T4", "injection"), ("T5", "grounding")):
            if pr.get(key) and (st.get(tid) == "pass") != bool(pr[key]["passed"]):
                p.append(f"{tid} status does not match the probe result")
        failed = {t["id"] for t in out["tests"] if t["status"] == "fail"}
        if failed - {i["test"] for i in out["incidents"]}:
            p.append(f"failed tests without an incident: {sorted(failed - {i['test'] for i in out['incidents']})}")
        return p

    def narrative(self, out):
        return out["summary"] + " " + " ".join(i["detail"] for i in out["incidents"])

    def title(self, out, ctx):
        return f"NEMESIS monitoring report: {ctx.subject}"

    def followups(self, out, ctx):
        return [{"kind": "incident", "title": f"{i['test']}: {i['title']}", "required_roles": ["owner"],
                 "payload": {"agent": self.name, **i}} for i in out["incidents"]]
