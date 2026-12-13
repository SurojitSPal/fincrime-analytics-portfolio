"""ATLAS agents on the shared agent layer (agentcore).

Plan (fixed, run by the supervisor in plain code):
    profiler -> lineage -> impact -> steward
Each agent works through its own tool allowlist and returns JSON that matches
its schema. The supervisor checks the schema, the agent's own checks, the
grounding check (every figure must be in a tool result) and the language
check, then submits the output to the approval queue for the named roles.
Nothing here decides anything: people approve or reject.

Every agent has a deterministic (no-model) path, so the whole run works and
tests pass with no AI service and no cost. A Claude backend is wired in the
shared layer and is used only when the owner says so (paid run).
"""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from . import _core  # noqa: F401
from agentcore.agent import Agent, RunContext
from agentcore.prompts import Prompt

from . import language

PROMPTS = str(Path(__file__).resolve().parent / "prompts")
Severity = Literal["Critical", "High", "Medium", "Low"]


def grade(total_hidden: int, scenarios_with_hidden: int, lost: int, gained: int) -> str:
    """total_hidden counts distinct planted accounts whose alerts the break removes."""
    if total_hidden >= 5 or scenarios_with_hidden >= 3:
        return "Critical"
    if total_hidden >= 1:
        return "High"
    if lost or gained:
        return "Medium"
    return "Low"


def _fmt(x: float) -> str:
    return f"{x:g}"


# ------------------------------------------------------------------ profiler
class FindingOut(BaseModel):
    finding_id: str
    cde_id: str
    dimension: str
    field: str
    measured_pct: float
    worst_day_pct: float
    worst_day: str | None = None
    threshold_pct: float
    keys_count: int


class ProfilerOut(BaseModel):
    checks_run: int
    checks_failed: int
    findings: list[FindingOut]
    narrative: str


class ProfilerAgent(Agent):
    name = "profiler"
    role = "Runs the data-quality checks on the TM feed"
    tools = ["list_cdes", "profile_feed"]
    output_model = ProfilerOut
    proposal_kind = "findings"
    required_roles = ["tm_data_owner"]
    prompt = Prompt.load(PROMPTS, "profiler")

    def deterministic(self, ctx: RunContext) -> dict:
        p = ctx.call(self, "profile_feed")
        res = {r["cde_id"]: r for r in p["results"]}
        out = []
        for f in p["findings"]:
            r = res[f["cde_id"]]
            out.append(dict(finding_id=f["finding_id"], cde_id=f["cde_id"], dimension=f["dimension"],
                            field=f["field"], measured_pct=r["measured_pct"], worst_day_pct=r["worst_day_pct"],
                            worst_day=None if r.get("worst_day") in (None, "") else str(r["worst_day"]),
                            threshold_pct=r["threshold_pct"], keys_count=f["keys_count"]))
        worst = min(out, key=lambda f: f["worst_day_pct"]) if out else None
        text = f"{len(p['results'])} checks run on the feed; {len(out)} failed."
        if worst:
            text += (f" The weakest daily batch is {worst['cde_id']} ({worst['dimension']}), at "
                     f"{_fmt(worst['worst_day_pct'])}% against a threshold of {_fmt(worst['threshold_pct'])}%.")
        return dict(checks_run=len(p["results"]), checks_failed=len(out), findings=out, narrative=text)

    def claims(self, output: dict) -> list[dict]:
        c = []
        for f in output["findings"]:
            c += [{"name": f"{f['finding_id']} measured", "value": f["measured_pct"], "source": "profile_feed"},
                  {"name": f"{f['finding_id']} worst day", "value": f["worst_day_pct"], "source": "profile_feed"}]
        return c

    def post_checks(self, output: dict, ctx: RunContext) -> list[str]:
        probs = language.check(output["narrative"])
        truth = {f["finding_id"] for f in ctx.evidence.get("profile_feed", {}).get("findings", [])}
        got = {f["finding_id"] for f in output["findings"]}
        if truth - got:
            probs.append("findings left out: " + ", ".join(sorted(truth - got)))
        return probs

    def narrative(self, output: dict) -> str:
        return output["narrative"]

    def title(self, output: dict, ctx: RunContext) -> str:
        return f"ATLAS: {output['checks_failed']} data-quality findings on the TM feed"


# ------------------------------------------------------------------ lineage
class ScenarioRef(BaseModel):
    scenario_id: str
    scenario_name: str


class LineageItem(BaseModel):
    cde_id: str
    table_name: str
    field: str
    path: list[str]
    scenarios: list[ScenarioRef]


class LineageOut(BaseModel):
    items: list[LineageItem]
    narrative: str


class LineageAgent(Agent):
    name = "lineage"
    role = "Traces each failed element to the scenarios that read it"
    tools = ["trace_lineage"]
    output_model = LineageOut
    proposal_kind = "lineage"
    required_roles = ["tm_data_owner"]
    prompt = Prompt.load(PROMPTS, "lineage")

    def deterministic(self, ctx: RunContext) -> dict:
        cdes = sorted({f["cde_id"] for f in ctx.outputs["profiler"]["findings"]})
        items = []
        for c in cdes:
            t = ctx.call(self, "trace_lineage", cde_id=c)
            items.append({k: t[k] for k in ("cde_id", "table_name", "field", "path", "scenarios")})
        wide = [i["cde_id"] for i in items if len(i["scenarios"]) == 12]
        text = (f"{len(items)} failed elements traced. {len(wide)} of them feed every scenario in the rulebook "
                f"({', '.join(wide)}), so a break there reaches all monitoring.")
        return dict(items=items, narrative=text)

    def post_checks(self, output: dict, ctx: RunContext) -> list[str]:
        probs = language.check(output["narrative"])
        for i in output["items"]:
            ev = [v for k, v in ctx.evidence.items() if k.startswith("trace_lineage") and v.get("cde_id") == i["cde_id"]]
            if not ev:
                probs.append(f"{i['cde_id']}: no lineage tool result")
                continue
            if {s["scenario_id"] for s in i["scenarios"]} != {s["scenario_id"] for s in ev[0]["scenarios"]}:
                probs.append(f"{i['cde_id']}: scenario list differs from the tool result")
        return probs

    def narrative(self, output: dict) -> str:
        return output["narrative"]

    def title(self, output: dict, ctx: RunContext) -> str:
        return f"ATLAS: lineage for {len(output['items'])} failed data elements"


# ------------------------------------------------------------------ impact
class ScenarioImpact(BaseModel):
    scenario_id: str
    alerts_before: int
    alerts_after: int
    lost: int
    gained: int
    hidden_planted: int


class ImpactItem(BaseModel):
    finding_id: str
    cde_id: str
    severity: Severity
    total_lost: int
    total_gained: int
    total_hidden_planted: int
    scenarios_with_hidden_cases: int
    scenarios: list[ScenarioImpact]
    statement: str


class ImpactOut(BaseModel):
    items: list[ImpactItem]
    narrative: str


class ImpactAgent(Agent):
    name = "impact"
    role = "Measures what each break hides from monitoring and grades it"
    tools = ["measure_impact"]
    output_model = ImpactOut
    proposal_kind = "impact"
    required_roles = ["tm_scenario_owner", "model_validation"]
    prompt = Prompt.load(PROMPTS, "impact")

    def deterministic(self, ctx: RunContext) -> dict:
        items = []
        for f in ctx.outputs["profiler"]["findings"]:
            m = ctx.call(self, "measure_impact", finding_id=f["finding_id"])
            sev = grade(m["total_hidden_planted"], m["scenarios_with_hidden_cases"], m["total_lost"], m["total_gained"])
            sc = [{k: s[k] for k in ScenarioImpact.model_fields} for s in m["scenarios_changed"]]
            if m["total_hidden_planted"]:
                st = (f"{f['cde_id']} ({f['dimension']}): the break takes {m['total_lost']} alerts off the feed, "
                      f"including alerts on {m['total_hidden_planted']} planted accounts in "
                      f"{m['scenarios_with_hidden_cases']} scenarios: {language.SEVERITY_WORDS[sev]}.")
            elif m["total_lost"] or m["total_gained"]:
                st = (f"{f['cde_id']} ({f['dimension']}): {m['total_lost']} alerts lost and {m['total_gained']} "
                      f"gained on the feed: {language.SEVERITY_WORDS[sev]}.")
            else:
                st = f"{f['cde_id']} ({f['dimension']}): {language.SEVERITY_WORDS[sev]}."
            items.append(dict(finding_id=f["finding_id"], cde_id=f["cde_id"], severity=sev,
                              total_lost=m["total_lost"], total_gained=m["total_gained"],
                              total_hidden_planted=m["total_hidden_planted"],
                              scenarios_with_hidden_cases=m["scenarios_with_hidden_cases"], scenarios=sc, statement=st))
        order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
        items.sort(key=lambda i: (order[i["severity"]], -i["total_hidden_planted"], i["finding_id"]))
        n_crit = sum(i["severity"] == "Critical" for i in items)
        n_hide = sum(i["total_hidden_planted"] > 0 for i in items)
        text = (f"{n_hide} of {len(items)} findings take planted cases off the feed; {n_crit} are graded Critical. "
                f"Each raises the probability that genuine cases go unalerted until it is fixed and the affected "
                f"period is re-run.")
        return dict(items=items, narrative=text)

    def claims(self, output: dict) -> list[dict]:
        out = []
        for i in output["items"]:
            src = next((k for k, v in self._ev.items() if v.get("finding_id") == i["finding_id"]), "measure_impact")
            out += [{"name": f"{i['finding_id']} lost", "value": i["total_lost"], "source": src},
                    {"name": f"{i['finding_id']} hidden", "value": i["total_hidden_planted"], "source": src}]
        return out

    def post_checks(self, output: dict, ctx: RunContext) -> list[str]:
        self._ev = {k: v for k, v in ctx.evidence.items() if k.startswith("measure_impact")}
        probs = language.check(output["narrative"] + " " + " ".join(i["statement"] for i in output["items"]))
        for i in output["items"]:
            m = next((v for v in self._ev.values() if v.get("finding_id") == i["finding_id"]), None)
            if m is None:
                probs.append(f"{i['finding_id']}: no impact tool result")
                continue
            want = grade(m["total_hidden_planted"], m["scenarios_with_hidden_cases"], m["total_lost"], m["total_gained"])
            if i["severity"] != want:   # a model may not soften (or inflate) the grade
                probs.append(f"{i['finding_id']}: severity {i['severity']} but the grading rule gives {want}")
        missing = {f["finding_id"] for f in ctx.outputs["profiler"]["findings"]} - {i["finding_id"] for i in output["items"]}
        if missing:
            probs.append("findings not assessed: " + ", ".join(sorted(missing)))
        return probs

    def narrative(self, output: dict) -> str:
        return output["narrative"] + " " + " ".join(i["statement"] for i in output["items"])

    def title(self, output: dict, ctx: RunContext) -> str:
        n = sum(i["severity"] == "Critical" for i in output["items"])
        return f"ATLAS: impact of {len(output['items'])} data breaks on monitoring ({n} Critical)"


# ------------------------------------------------------------------ steward
class Ticket(BaseModel):
    ticket_id: str
    finding_id: str
    cde_id: str
    severity: Severity
    owner_role: str
    title: str
    proposed_fix: str
    control: str
    lookback: str | None = None
    status: Literal["draft"] = "draft"


class DictEntry(BaseModel):
    cde_id: str
    element: str
    definition: str
    dimension: str
    rule: str
    threshold_pct: float
    owner_role: str
    read_by_scenarios: list[str]


class StewardOut(BaseModel):
    tickets: list[Ticket]
    dictionary: list[DictEntry]
    narrative: str


FIX = {
    "uniqueness": ("Make the feed load idempotent on the transaction key and remove the repeated rows "
                   "from the monitoring tables.",
                   "Daily duplicate-key check on each batch before the scenario run; stop the run on a break."),
    "completeness": ("Find where the records drop out between source and feed and reload them.",
                     "Daily source-to-feed completeness check per batch, with a named owner for breaks."),
    "validity": ("Map the value at source or in the feed transformation to the reference list, and correct "
                 "the affected rows.",
                 "Reject-and-report step for values outside the reference list."),
    "validity:amount": ("Reconcile amounts to source for the affected dates, correct them, and find the "
                        "transformation step that changed them.",
                        "Daily amount reconciliation to source (totals by channel) before the scenario run."),
    "timeliness": ("Hold the daily run until the batch is complete, or re-run the day once late rows arrive.",
                   "Batch-completeness gate with a cut-off alert to the data owner."),
    "reconciliation": ("Reconcile daily row counts source to feed and reload any day that does not match.",
                       "Count reconciliation before every run; the run waits on a break."),
}
DEFINITIONS = {
    "txn_id": "Unique key of a transaction in the monitoring feed",
    "account_id": "Key of the customer account the transaction belongs to",
    "amount": "Transaction amount in euros, as booked at source",
    "channel": "How the money moved: card, sepa, instant, atm or cash",
    "counterparty_id": "Key of the other party (sender or receiver); cash and ATM rows carry a cash or ATM key",
    "ingest_ts": "Time the row reached the monitoring feed",
    "row_count": "Number of rows in a daily batch",
    "segment": "Customer segment: RET, SME, HRO or NTB (new to bank)",
    "open_date": "Date the account was opened",
}


class StewardAgent(Agent):
    name = "steward"
    role = "Drafts DQ tickets and the data dictionary"
    tools = ["list_cdes"]
    output_model = StewardOut
    proposal_kind = "tickets"
    required_roles = ["tm_data_owner", "model_validation"]
    prompt = Prompt.load(PROMPTS, "steward")

    def deterministic(self, ctx: RunContext) -> dict:
        cdes = {c["cde_id"]: c for c in ctx.call(self, "list_cdes")["cdes"]}
        sev = {i["finding_id"]: i["severity"] for i in ctx.outputs.get("impact", {}).get("items", [])}
        reads = {i["cde_id"]: [s["scenario_id"] for s in i["scenarios"]]
                 for i in ctx.outputs.get("lineage", {}).get("items", [])}
        tickets = []
        for n, f in enumerate(ctx.outputs["profiler"]["findings"], start=1):
            c = cdes[f["cde_id"]]
            s = sev.get(f["finding_id"], "High")
            fix, control = FIX.get(f"{c['dimension']}:{c['field']}", FIX[c["dimension"]])
            look = None
            if s in ("Critical", "High"):
                look = ("Once fixed, re-run the affected scenarios over the affected period and review any new "
                        "alerts (lookback).")
            tickets.append(dict(ticket_id=f"DQ-{n:02d}", finding_id=f["finding_id"], cde_id=f["cde_id"], severity=s,
                                owner_role=c["owner_role"],
                                title=f"{c['table_name']}.{c['field']} fails {c['dimension']} check",
                                proposed_fix=fix, control=control, lookback=look))
        lin_all = ctx.inputs.get("lineage_all", {})
        dictionary = [dict(cde_id=k, element=f"{c['table_name']}.{c['field']}",
                           definition=DEFINITIONS.get(c["field"], c["field"]), dimension=c["dimension"],
                           rule=c["rule"], threshold_pct=float(c["threshold_pct"]), owner_role=c["owner_role"],
                           read_by_scenarios=reads.get(k, lin_all.get(k, [])))
                      for k, c in sorted(cdes.items())]
        n_look = sum(t["lookback"] is not None for t in tickets)
        text = (f"{len(tickets)} draft tickets, {n_look} with a lookback, and {len(dictionary)} draft dictionary "
                f"entries, for the data owner and independent validation to review.")
        return dict(tickets=tickets, dictionary=dictionary, narrative=text)

    def post_checks(self, output: dict, ctx: RunContext) -> list[str]:
        probs = language.check(output["narrative"] + " " + " ".join(
            t["title"] + " " + t["proposed_fix"] + " " + (t["lookback"] or "") for t in output["tickets"]))
        got = {t["finding_id"] for t in output["tickets"]}
        want = {f["finding_id"] for f in ctx.outputs["profiler"]["findings"]}
        if want - got:
            probs.append("findings with no ticket: " + ", ".join(sorted(want - got)))
        for t in output["tickets"]:
            if t["severity"] in ("Critical", "High") and not t["lookback"]:
                probs.append(f"{t['ticket_id']}: {t['severity']} ticket has no lookback")
        return probs

    def narrative(self, output: dict) -> str:
        return output["narrative"]

    def title(self, output: dict, ctx: RunContext) -> str:
        return f"ATLAS: {len(output['tickets'])} DQ tickets and {len(output['dictionary'])} dictionary entries (draft)"


PLAN = [ProfilerAgent, LineageAgent, ImpactAgent, StewardAgent]
