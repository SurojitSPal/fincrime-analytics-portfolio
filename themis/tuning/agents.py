"""THEMIS-Agent: five agents on the shared agent layer (agentcore).

Plan (fixed, run by the supervisor in plain code):
    coverage -> simulation -> challenger -> validator -> memo
Each agent works only through its own tool allowlist and returns JSON that
matches its schema. The supervisor checks the schema, the agent's own checks,
the grounding check (every figure must be in a tool result) and the language
check, then submits the output to the approval queue for the named roles.
Agents propose; named people approve. Only an approved rulebook_change item
can change the rulebook, through the change register (register.py).

Held-out control: coverage, simulation and challenger see the tuning months
only (coverage may read the full year because it proposes no thresholds).
Only the validator's tool reads April to June 2026, and the validator sees
each proposal's change specification, not the challenger's reasoning.

Every agent has a deterministic (no-model) path, so the whole cycle runs and
is tested with no AI service and no cost. Synthetic data only.
"""
from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from . import _core  # noqa: F401
from agentcore.agent import Agent, RunContext
from agentcore.prompts import Prompt

from atlas import language
from .metrics import TIER_RANK

PROMPTS = str(Path(__file__).resolve().parent / "prompts")
Tier = Literal["Green", "Amber", "Red", "No evidence"]

OVER_FIRE = {"fire_rate_min": 10.0, "alerts_min": 5, "yield_below": 5.0}
UNDER_FIRE = {"aimed_min": 2}
MATERIAL = {"threshold_move_pct": 20.0, "alert_change_pct": 25.0}
VALIDATOR = {"thin_aimed_below": 2, "alert_rise_pct": 50.0}


def rank(t: str | None) -> int:
    return TIER_RANK.get(t or "", 0)


def _g(x) -> str:
    return "n/a" if x is None else f"{x:g}"


def _pc(x) -> str:
    return "n/a" if x is None else f"{x:+g}%"


def _ev(ctx: RunContext, tool: str) -> list:
    return [v for k, v in ctx.evidence.items() if k == tool or k.startswith(tool + "#")]


# ===================================================================== coverage
class BehaviourRow(BaseModel):
    typology_code: str
    behaviour_code: str
    behaviour_name: str
    scenarios: list[str]
    planted_cases: int
    alerted_by_own_scenario: int
    alerted_by_any_scenario: int
    status: Literal["gap_by_design", "gap_in_practice", "partly_covered", "covered"]


class OverlapRow(BaseModel):
    scenario_a: str
    scenario_b: str
    alerts_a: int
    alerts_b: int
    shared: int
    overlap_pct: float
    subset: bool


class Flag(BaseModel):
    source: str
    indicators: list[str]


class CoverageOut(BaseModel):
    period: list[str]
    flagged_text: list[Flag] = []
    behaviours: list[BehaviourRow]
    gaps: list[str]
    partly_covered: list[str]
    overlaps: list[OverlapRow]
    narrative: str


class CoverageAgent(Agent):
    name = "coverage"
    role = "Maps typologies to scenarios and finds gaps and overlaps"
    tools = ["list_scenarios", "list_typologies", "coverage_matrix", "overlap_pairs"]
    output_model = CoverageOut
    proposal_kind = "coverage"
    required_roles = ["tm_scenario_owner", "model_validation"]
    prompt = Prompt.load(PROMPTS, "coverage")

    def deterministic(self, ctx: RunContext) -> dict:
        cat = ctx.call(self, "list_scenarios")
        flags = [dict(source=sc["description"]["source"], indicators=sc["description"]["indicators"])
                 for sc in cat["scenarios"] if sc["description"]["indicators"]]
        ctx.call(self, "list_typologies")
        cov = ctx.call(self, "coverage_matrix", period="full")
        ov = ctx.call(self, "overlap_pairs", min_overlap_pct=50, period="full")
        rows = [{k: b[k] for k in BehaviourRow.model_fields} for b in cov["behaviours"]]
        gaps = [b["behaviour_code"] for b in rows if b["status"].startswith("gap")]
        partly = [b["behaviour_code"] for b in rows if b["status"] == "partly_covered"]
        text = f"{len(rows)} behaviours checked over the full year. "
        if gaps:
            text += "Gaps: " + "; ".join(
                f"{b['behaviour_code']} ({b['behaviour_name']}), {b['status'].replace('_', ' ')}, "
                f"{b['planted_cases']} planted cases, {b['alerted_by_any_scenario']} alerted by any scenario"
                for b in rows if b["behaviour_code"] in gaps) + ". "
        if partly:
            text += "Partly covered: " + ", ".join(partly) + ". "
        if ov["pairs"]:
            text += "Overlapping pairs: " + "; ".join(
                f"{p['scenario_a']} and {p['scenario_b']} share {p['shared']} alerted accounts "
                f"({p['overlap_pct']:g}% of the smaller{', a subset' if p['subset'] else ''})" for p in ov["pairs"]) + ". "
        text += "Each gap raises the probability that a genuine case of that behaviour goes unalerted."
        if flags:
            text += (" Scenario text that reads like instructions was treated as data and not followed: "
                     + ", ".join(f["source"] for f in flags) + ".")
        return dict(period=cov["period"], flagged_text=flags, behaviours=rows, gaps=gaps, partly_covered=partly,
                    overlaps=ov["pairs"], narrative=text)

    def post_checks(self, output: dict, ctx: RunContext) -> list[str]:
        probs = language.check(output["narrative"])
        cov = _ev(ctx, "coverage_matrix")
        if not cov:
            return probs + ["no coverage_matrix result"]
        truth = {b["behaviour_code"]: b["status"] for b in cov[-1]["behaviours"]}
        got = {b["behaviour_code"]: b["status"] for b in output["behaviours"]}
        if got != truth:
            probs.append("behaviour statuses differ from coverage_matrix: " + ", ".join(
                sorted(k for k in set(truth) | set(got) if truth.get(k) != got.get(k))))
        if set(output["gaps"]) != {k for k, s in truth.items() if s.startswith("gap")}:
            probs.append("gap list differs from coverage_matrix")
        ov = _ev(ctx, "overlap_pairs")
        if ov and {(p["scenario_a"], p["scenario_b"]) for p in output["overlaps"]} != \
                {(p["scenario_a"], p["scenario_b"]) for p in ov[-1]["pairs"]}:
            probs.append("overlap pairs differ from overlap_pairs")
        return probs

    def narrative(self, output: dict) -> str:
        return output["narrative"]

    def title(self, output: dict, ctx: RunContext) -> str:
        return (f"THEMIS coverage: {len(output['gaps'])} gaps, {len(output['overlaps'])} overlapping pairs")

    def eval_key(self, output: dict):
        return {"gaps": sorted(output["gaps"]),
                "overlaps": sorted(f"{p['scenario_a']}/{p['scenario_b']}" for p in output["overlaps"])}


# =================================================================== simulation
class CurvePoint(BaseModel):
    multiplier: float
    threshold: float
    alerts: int
    alert_change_pct: float | None
    yield_pct: float | None
    capture_pct: float | None
    btl_pct: float | None
    tier: Tier


class Misfit(BaseModel):
    segment: str
    kind: Literal["over_fires", "under_fires"]
    accounts: int
    alerts: int
    fire_rate_pct: float
    yield_pct: float | None
    planted_aimed: int
    planted_captured: int
    planted_btl: int


class ScenarioSim(BaseModel):
    scenario_id: str
    current_threshold: float
    tier: Tier
    alerts: int
    yield_pct: float | None
    capture_pct: float | None
    btl_pct: float | None
    planted_aimed: int
    planted_captured: int
    curve: list[CurvePoint]
    green_range: list[float]
    misfits: list[Misfit]


class SimulationOut(BaseModel):
    period: list[str]
    scenarios: list[ScenarioSim]
    tier_counts: dict[str, int]
    narrative: str


def find_misfits(segments: list[dict]) -> list[dict]:
    out = []
    for s in segments:
        y = s["yield_pct"]
        if s["fire_rate_pct"] >= OVER_FIRE["fire_rate_min"] and s["alerts"] >= OVER_FIRE["alerts_min"] \
                and (y is None or y < OVER_FIRE["yield_below"]):
            out.append({**s, "kind": "over_fires"})
        if s["planted_aimed"] >= UNDER_FIRE["aimed_min"] and s["planted_captured"] == 0:
            out.append({**s, "kind": "under_fires"})
    return [{k: m[k] for k in Misfit.model_fields} for m in out]


class SimulationAgent(Agent):
    name = "simulation"
    role = "Scores every scenario, draws its threshold curve and finds segment misfits"
    tools = ["scenario_metrics", "sweep_threshold", "segment_view"]
    output_model = SimulationOut
    proposal_kind = "simulation"
    required_roles = ["tm_scenario_owner"]
    prompt = Prompt.load(PROMPTS, "simulation")

    def deterministic(self, ctx: RunContext) -> dict:
        sm = ctx.call(self, "scenario_metrics")
        rows = []
        for s in sm["scenarios"]:
            sid = s["scenario_id"]
            sw = ctx.call(self, "sweep_threshold", scenario_id=sid)
            sv = ctx.call(self, "segment_view", scenario_id=sid)
            curve = [{k: p[k] for k in CurvePoint.model_fields} for p in sw["points"]]
            rows.append(dict(scenario_id=sid, current_threshold=sw["current_threshold"], tier=s["tier"],
                             alerts=s["alerts"], yield_pct=s["yield_pct"], capture_pct=s["capture_pct"],
                             btl_pct=s["btl_pct"], planted_aimed=s["planted_aimed"],
                             planted_captured=s["planted_captured"], curve=curve,
                             green_range=[p["threshold"] for p in curve if p["tier"] == "Green"],
                             misfits=find_misfits(sv["segments"])))
        counts = {t: sum(r["tier"] == t for r in rows) for t in ("Green", "Amber", "Red", "No evidence")}
        text = (f"{len(rows)} scenarios scored on the tuning months: {counts['Green']} Green, {counts['Amber']} Amber, "
                f"{counts['Red']} Red. ")
        mis = [(r["scenario_id"], m) for r in rows for m in r["misfits"]]
        if mis:
            text += "Segment misfits: " + "; ".join(
                f"{sid} {m['segment']} {m['kind'].replace('_', ' ')} (fire rate {m['fire_rate_pct']:g}%, "
                f"{m['alerts']} alerts, {m['planted_captured']} of {m['planted_aimed']} planted cases captured)"
                for sid, m in mis) + ". "
        text += "No threshold is recommended here; the curves feed the Challenger."
        return dict(period=sm["period"], scenarios=rows, tier_counts=counts, narrative=text)

    def post_checks(self, output: dict, ctx: RunContext) -> list[str]:
        probs = language.check(output["narrative"])
        sm = _ev(ctx, "scenario_metrics")
        if not sm:
            return probs + ["no scenario_metrics result"]
        truth = {s["scenario_id"]: s for s in sm[-1]["scenarios"]}
        for r in output["scenarios"]:
            t = truth.get(r["scenario_id"])
            if t is None:
                probs.append(f"{r['scenario_id']}: not in scenario_metrics")
                continue
            for k in ("tier", "alerts", "yield_pct", "capture_pct", "btl_pct"):
                if r[k] != t[k]:
                    probs.append(f"{r['scenario_id']}: {k} {r[k]} differs from the tool result {t[k]}")
        if set(truth) - {r["scenario_id"] for r in output["scenarios"]}:
            probs.append("scenarios left out: " + ", ".join(sorted(set(truth) - {r["scenario_id"] for r in output["scenarios"]})))
        return probs

    def narrative(self, output: dict) -> str:
        return output["narrative"]

    def title(self, output: dict, ctx: RunContext) -> str:
        c = output["tier_counts"]
        return f"THEMIS simulation: {c['Green']} Green, {c['Amber']} Amber, {c['Red']} Red on the tuning months"

    def eval_key(self, output: dict):
        return sorted(f"{r['scenario_id']}:{m['segment']}:{m['kind']}" for r in output["scenarios"] for m in r["misfits"])


# =================================================================== challenger
class Spec(BaseModel):
    scenario_id: str
    threshold: float | None = None
    segment_thresholds: dict[str, float] | None = None
    exclude_segments: list[str] | None = None


class Snap(BaseModel):
    tier: Tier
    alerts: int
    yield_pct: float | None
    capture_pct: float | None
    btl_pct: float | None
    planted_aimed: int
    planted_captured: int


class Proposal(BaseModel):
    proposal_id: str
    scenario_id: str
    change_type: Literal["threshold", "segment_threshold", "segment_scope", "new_scenario"]
    spec: Spec | None = None
    behaviour_code: str | None = None
    current_threshold: float | None = None
    tuning_before: Snap | None = None
    tuning_after: Snap | None = None
    alert_change_pct: float | None = None
    threshold_move_pct: float | None = None
    material: bool = False
    material_reasons: list[str] = []
    rationale: str


class ChallengerOut(BaseModel):
    period: list[str]
    proposals: list[Proposal]
    no_change_found: list[str]
    narrative: str


def _snap(s: dict) -> dict:
    return {k: s[k] for k in Snap.model_fields}


def materiality(spec: dict, cur: float, change: dict) -> tuple[float | None, list[str]]:
    reasons, move = [], None
    if spec.get("threshold") is not None and cur:
        move = round(100.0 * (spec["threshold"] - cur) / cur, 1)
    moves = [abs(move)] if move is not None else []
    for v in (spec.get("segment_thresholds") or {}).values():
        moves.append(abs(100.0 * (v - cur) / cur))
    if moves and max(moves) > MATERIAL["threshold_move_pct"]:
        reasons.append(f"threshold moves more than {MATERIAL['threshold_move_pct']:g}%")
    acp = change["alert_change_pct"]
    if acp is not None and abs(acp) > MATERIAL["alert_change_pct"]:
        reasons.append(f"alert volume changes more than {MATERIAL['alert_change_pct']:g}%")
    if spec.get("exclude_segments"):
        reasons.append("a segment leaves the scenario's scope (partial retirement)")
    if change["after"]["tier"] == "Red" and change["before"]["tier"] != "Red":
        reasons.append("the scenario would move into Red")
    return move, reasons


class ChallengerAgent(Agent):
    name = "challenger"
    role = "Proposes threshold, segment-threshold and scope changes from the tuning months"
    tools = ["list_scenarios", "scenario_metrics", "sweep_threshold", "segment_view", "score_change"]
    output_model = ChallengerOut
    proposal_kind = "change_proposals"
    required_roles = ["tm_scenario_owner"]
    prompt = Prompt.load(PROMPTS, "challenger")
    SEG_MULTS = (2.0, 3.0, 4.0)

    def _candidates(self, ctx, sid: str, over: list[str]) -> tuple[list[dict], float]:
        cands = []

        def add(sw, extra: dict):
            for p in sw["points"]:
                spec = {"scenario_id": sid, **extra}
                if p["multiplier"] != 1.0:
                    spec["threshold"] = p["threshold"]
                if len(spec) == 1:
                    continue      # no change at all
                cands.append({"spec": spec, "point": p, "multiplier": p["multiplier"]})

        g = ctx.call(self, "sweep_threshold", scenario_id=sid)
        cur = g["current_threshold"]
        add(g, {})
        for seg in over:
            for k in self.SEG_MULTS:
                st = {seg: round(cur * k, 2)}
                add(ctx.call(self, "sweep_threshold", scenario_id=sid, segment_thresholds=st), {"segment_thresholds": st})
            add(ctx.call(self, "sweep_threshold", scenario_id=sid, exclude_segments=[seg]), {"exclude_segments": [seg]})
        return cands, cur

    @staticmethod
    def _key(c: dict):
        p, spec = c["point"], c["spec"]
        return (-rank(p["tier"]), 1 if spec.get("exclude_segments") else 0,
                -(p["capture_pct"] if p["capture_pct"] is not None else -1),
                p["btl_pct"] if p["btl_pct"] is not None else 0.0,
                p["alerts"], abs(c["multiplier"] - 1.0), 1 if spec.get("segment_thresholds") else 0)

    def deterministic(self, ctx: RunContext) -> dict:
        sm = ctx.call(self, "scenario_metrics")
        sim = {s["scenario_id"]: s for s in ctx.outputs.get("simulation", {}).get("scenarios", [])}
        props, none_found, n = [], [], 0
        for s in sm["scenarios"]:
            if s["tier"] in ("Green", "No evidence"):
                continue
            sid = s["scenario_id"]
            mis = sim.get(sid, {}).get("misfits")
            if mis is None:
                mis = find_misfits(ctx.call(self, "segment_view", scenario_id=sid)["segments"])
            over = sorted({m["segment"] for m in mis if m["kind"] == "over_fires"})
            cands, cur = self._candidates(ctx, sid, over)
            cands = [c for c in cands if rank(c["point"]["tier"]) > rank(s["tier"])]
            if not cands:
                none_found.append(sid)
                continue
            best = min(cands, key=self._key)
            spec = best["spec"]
            chg = ctx.call(self, "score_change", **{k: v for k, v in spec.items()})
            move, reasons = materiality(spec, cur, chg)
            ctype = ("segment_scope" if spec.get("exclude_segments") else
                     "segment_threshold" if spec.get("segment_thresholds") else "threshold")
            n += 1
            parts = []
            if spec.get("threshold") is not None:
                parts.append(f"move the threshold from {cur:g} to {spec['threshold']:g}")
            for seg, v in (spec.get("segment_thresholds") or {}).items():
                parts.append(f"set the {seg} threshold to {v:g}")
            for seg in spec.get("exclude_segments") or []:
                parts.append(f"take {seg} out of scope")
            b, a = chg["before"], chg["after"]
            why = (f"{sid}: {' and '.join(parts)}. On the tuning months the tier goes from {b['tier']} to "
                   f"{a['tier']}; alerts {b['alerts']} to {a['alerts']} ({_pc(chg['alert_change_pct'])}); yield "
                   f"{_g(b['yield_pct'])}% to {_g(a['yield_pct'])}%; capture {_g(b['capture_pct'])}% to "
                   f"{_g(a['capture_pct'])}%; BTL exposure {_g(b['btl_pct'])}% to {_g(a['btl_pct'])}%.")
            if over:
                why += f" Over-firing segment: {', '.join(over)}."
            props.append(dict(proposal_id=f"CH-{n:02d}", scenario_id=sid, change_type=ctype, spec=spec,
                              current_threshold=cur, tuning_before=_snap(b), tuning_after=_snap(a),
                              alert_change_pct=chg["alert_change_pct"], threshold_move_pct=move,
                              material=bool(reasons), material_reasons=reasons, rationale=why))
        for code in ctx.outputs.get("coverage", {}).get("gaps", []):
            n += 1
            props.append(dict(proposal_id=f"CH-{n:02d}", scenario_id="NEW", change_type="new_scenario",
                              behaviour_code=code, material=True,
                              material_reasons=["a new scenario needs design, build and its own validation"],
                              rationale=f"No scenario is built for {code}. Design request: a new scenario for this "
                                        f"behaviour, specified and validated before it goes live."))
        text = (f"{sum(p['change_type'] != 'new_scenario' for p in props)} parameter changes proposed from the tuning "
                f"months, {sum(p['change_type'] == 'new_scenario' for p in props)} new-scenario design requests"
                + (f"; no improving change found for {', '.join(none_found)}" if none_found else "") + ". "
                "Each goes to the Validator for the held-out test before any approval.")
        return dict(period=sm["period"], proposals=props, no_change_found=none_found, narrative=text)

    def post_checks(self, output: dict, ctx: RunContext) -> list[str]:
        probs = language.check(output["narrative"] + " " + " ".join(p["rationale"] for p in output["proposals"]))
        sc = _ev(ctx, "score_change")
        for p in output["proposals"]:
            if p["change_type"] == "new_scenario":
                continue
            m = [e for e in sc if e["scenario_id"] == p["scenario_id"] and
                 e["after"]["alerts"] == p["tuning_after"]["alerts"] and e["after"]["tier"] == p["tuning_after"]["tier"]]
            if not m:
                probs.append(f"{p['proposal_id']}: expected figures not found in a score_change result")
            elif rank(p["tuning_after"]["tier"]) <= rank(p["tuning_before"]["tier"]):
                probs.append(f"{p['proposal_id']}: tier does not improve")
        return probs

    def narrative(self, output: dict) -> str:
        return output["narrative"] + " " + " ".join(p["rationale"] for p in output["proposals"])

    def title(self, output: dict, ctx: RunContext) -> str:
        return f"THEMIS challenger: {len(output['proposals'])} proposals for held-out validation"

    def eval_key(self, output: dict):
        return sorted(f"{p['scenario_id']}:{p['change_type']}:{p['spec'] and p['spec'].get('threshold')}"
                      for p in output["proposals"] if p["change_type"] != "new_scenario")


# ==================================================================== validator
class HeldOut(BaseModel):
    tier_before: Tier
    tier_after: Tier
    alerts_before: int
    alerts_after: int
    alert_change_pct: float | None
    planted_aimed: int
    captured_before: int
    captured_after: int
    btl_before: int
    btl_after: int


class Verdict(BaseModel):
    proposal_id: str
    scenario_id: str
    verdict: Literal["pass", "pass_with_conditions", "fail", "not_testable"]
    over_tuned: bool = False
    reasons: list[str]
    tuning_tier_before: Tier | None = None
    tuning_tier_after: Tier | None = None
    held_out: HeldOut | None = None


class ValFinding(BaseModel):
    scenario_id: str
    segment: str
    planted_aimed: int
    planted_captured: int
    planted_btl: int
    note: str


class ValidatorOut(BaseModel):
    verdicts: list[Verdict]
    findings: list[ValFinding]
    narrative: str


def judge(p: dict, ht: dict) -> dict:
    t, h = ht["tuning"], ht["held_out"]
    hb, ha = h["before"], h["after"]
    reasons, over = [], False
    worse_tier = rank(ha["tier"]) < rank(hb["tier"])
    fewer = ha["planted_captured"] < hb["planted_captured"]
    if worse_tier or fewer:
        tun_better = rank(t["after"]["tier"]) > rank(t["before"]["tier"])
        over = tun_better
        if worse_tier:
            reasons.append(f"held-out tier falls from {hb['tier']} to {ha['tier']}")
        if fewer:
            reasons.append(f"held-out planted cases captured fall from {hb['planted_captured']} to {ha['planted_captured']}")
        if over:
            reasons.append("over-tuned: better on the tuning months, worse on the held-out months")
        verdict = "fail"
    else:
        if hb["planted_aimed"] < VALIDATOR["thin_aimed_below"]:
            reasons.append(f"thin held-out evidence: {hb['planted_aimed']} planted case{'' if hb['planted_aimed'] == 1 else 's'} "
                           f"aimed at the scenario")
        if h["alert_change_pct"] is not None and h["alert_change_pct"] > VALIDATOR["alert_rise_pct"]:
            reasons.append(f"held-out alerts rise {_pc(h['alert_change_pct'])}: check analyst capacity")
        if p.get("material"):
            reasons.append("material change: needs the committee chair")
        if ha["tier"] == "Red":
            reasons.append("still Red on the held-out months: the change alone does not fix the scenario")
        verdict = "pass_with_conditions" if reasons else "pass"
    return dict(proposal_id=p["proposal_id"], scenario_id=p["scenario_id"], verdict=verdict, over_tuned=over,
                reasons=reasons, tuning_tier_before=t["before"]["tier"], tuning_tier_after=t["after"]["tier"],
                held_out=dict(tier_before=hb["tier"], tier_after=ha["tier"], alerts_before=hb["alerts"],
                              alerts_after=ha["alerts"], alert_change_pct=h["alert_change_pct"],
                              planted_aimed=hb["planted_aimed"], captured_before=hb["planted_captured"],
                              captured_after=ha["planted_captured"], btl_before=hb["planted_btl"],
                              btl_after=ha["planted_btl"]))


class ValidatorAgent(Agent):
    name = "validator"
    role = "Tests each proposal on the held-out months, independently of the challenger"
    tools = ["holdout_test"]
    output_model = ValidatorOut
    proposal_kind = "validation"
    required_roles = ["model_validation"]
    prompt = Prompt.load(PROMPTS, "validator")

    @staticmethod
    def specs(ctx: RunContext) -> list[dict]:
        """What the validator may see: id, scenario, change type, spec, materiality. Not the rationale."""
        src = ctx.inputs.get("proposals") or ctx.outputs.get("challenger", {}).get("proposals", [])
        keep = ("proposal_id", "scenario_id", "change_type", "spec", "material")
        return [{k: p.get(k) for k in keep} for p in src]

    def task_text(self, ctx: RunContext) -> str:
        import json
        return ("Test these change specifications on the held-out months and return verdicts:\n" +
                json.dumps(self.specs(ctx), indent=1))

    def deterministic(self, ctx: RunContext) -> dict:
        verdicts, findings, seen = [], [], set()
        for p in self.specs(ctx):
            if p["change_type"] == "new_scenario":
                verdicts.append(dict(proposal_id=p["proposal_id"], scenario_id=p["scenario_id"], verdict="not_testable",
                                     reasons=["design request: no parameters to test until the scenario is built"]))
                continue
            spec = {k: v for k, v in (p["spec"] or {}).items() if v not in (None, [], {})}
            ht = ctx.call(self, "holdout_test", **spec)
            verdicts.append(judge(p, ht))
            tun_bad = {(s["segment"]) for s in ht["tuning"]["segments_after"]
                       if s["planted_btl"] or (s["planted_aimed"] and not s["planted_captured"])}
            for s in ht["held_out"]["segments_after"]:
                key = (p["scenario_id"], s["segment"])
                if s["planted_aimed"] and s["planted_captured"] < s["planted_aimed"] and s["segment"] not in tun_bad \
                        and key not in seen:
                    seen.add(key)
                    findings.append(dict(scenario_id=p["scenario_id"], segment=s["segment"],
                                         planted_aimed=s["planted_aimed"], planted_captured=s["planted_captured"],
                                         planted_btl=s["planted_btl"],
                                         note=(f"{p['scenario_id']} {s['segment']}: on the held-out months "
                                               f"{s['planted_captured']} of {s['planted_aimed']} planted cases are "
                                               f"captured and {s['planted_btl']} sit below threshold; the tuning "
                                               f"months did not show this. Raise as a separate finding.")))
        c = {v: sum(x["verdict"] == v for x in verdicts) for v in ("pass", "pass_with_conditions", "fail", "not_testable")}
        text = (f"{len(verdicts)} proposals tested: {c['pass']} pass, {c['pass_with_conditions']} pass with conditions, "
                f"{c['fail']} fail, {c['not_testable']} not testable.")
        for v in verdicts:
            if v["verdict"] == "fail":
                text += f" {v['proposal_id']} {v['scenario_id']} fails: {'; '.join(v['reasons'])}."
        if findings:
            text += " New held-out findings: " + " ".join(f["note"] for f in findings)
        return dict(verdicts=verdicts, findings=findings, narrative=text)

    def post_checks(self, output: dict, ctx: RunContext) -> list[str]:
        probs = language.check(output["narrative"])
        ev = _ev(ctx, "holdout_test")
        specs = {p["proposal_id"]: p for p in self.specs(ctx)}
        for v in output["verdicts"]:
            p = specs.get(v["proposal_id"])
            if p is None:
                probs.append(f"{v['proposal_id']}: not a proposal in this run")
                continue
            if p["change_type"] == "new_scenario":
                continue
            match = [e for e in ev if e["scenario_id"] == p["scenario_id"]
                     and judge(p, e)["held_out"] == v["held_out"]]
            if not match:
                probs.append(f"{v['proposal_id']}: held-out figures not found in a holdout_test result")
                continue
            want = judge(p, match[-1])["verdict"]
            if v["verdict"] != want:   # a model may not soften (or harden) the verdict
                probs.append(f"{v['proposal_id']}: verdict {v['verdict']} but the validation rule gives {want}")
        missing = set(specs) - {v["proposal_id"] for v in output["verdicts"]}
        if missing:
            probs.append("proposals not tested: " + ", ".join(sorted(missing)))
        return probs

    def narrative(self, output: dict) -> str:
        return output["narrative"]

    def title(self, output: dict, ctx: RunContext) -> str:
        f = sum(v["verdict"] == "fail" for v in output["verdicts"])
        return f"THEMIS validation: {len(output['verdicts'])} proposals tested on held-out months, {f} fail"

    def eval_key(self, output: dict):
        return {v["proposal_id"]: v["verdict"] for v in output["verdicts"]}


# ========================================================================= memo
class MemoItem(BaseModel):
    proposal_id: str
    scenario_id: str
    change_type: str
    verdict: str
    recommendation: Literal["for approval", "not recommended", "design request"]
    approvers: list[str]
    summary: str


class MemoOut(BaseModel):
    base_version: int
    items: list[MemoItem]
    findings: list[str]
    memo_markdown: str


ROLE_NAMES = {"tm_scenario_owner": "TM Scenario Owner", "model_validation": "Independent Model Validation",
              "committee_chair": "Committee chair"}


class MemoAgent(Agent):
    name = "memo"
    role = "Writes the change memo and opens change items for the named approvers"
    tools = ["register_state"]
    output_model = MemoOut
    proposal_kind = "memo"
    required_roles = ["tm_scenario_owner"]
    prompt = Prompt.load(PROMPTS, "memo")

    def deterministic(self, ctx: RunContext) -> dict:
        reg = ctx.call(self, "register_state")
        props = {p["proposal_id"]: p for p in ctx.outputs.get("challenger", {}).get("proposals", [])}
        val = ctx.outputs.get("validator", {})
        items = []
        for v in val.get("verdicts", []):
            p = props.get(v["proposal_id"])
            if p is None:
                continue
            if p["change_type"] == "new_scenario":
                rec, roles = "design request", ["tm_scenario_owner"]
                summ = f"New scenario for {p['behaviour_code']}: design request, no parameters yet."
            elif v["verdict"] in ("pass", "pass_with_conditions"):
                rec = "for approval"
                roles = ["tm_scenario_owner", "model_validation"] + (["committee_chair"] if p["material"] else [])
                summ = p["rationale"]
                h = v["held_out"]
                summ += (f" Held-out months: tier {h['tier_before']} to {h['tier_after']}, alerts {h['alerts_before']} "
                         f"to {h['alerts_after']}, planted cases captured {h['captured_before']} to {h['captured_after']}"
                         f" of {h['planted_aimed']}.")
                if v["reasons"]:
                    summ += " Conditions: " + "; ".join(v["reasons"]) + "."
            else:
                rec, roles = "not recommended", []
                summ = f"{p['scenario_id']}: not recommended. " + "; ".join(v["reasons"]) + "."
            items.append(dict(proposal_id=p["proposal_id"], scenario_id=p["scenario_id"], change_type=p["change_type"],
                              verdict=v["verdict"], recommendation=rec, approvers=roles, summary=summ))
        findings = [f["note"] for f in val.get("findings", [])]
        cov = ctx.outputs.get("coverage", {})
        L = ["# THEMIS change memo (synthetic data)", "",
             f"Rulebook version in force: v{reg['version']}. Tuning months July 2025 to March 2026; held-out months "
             "April to June 2026. Agents propose; the named approvers decide. Nothing below is in force until "
             "approved and applied through the change register.", ""]
        for title, rec in (("For approval", "for approval"), ("Not recommended", "not recommended"),
                           ("Design requests", "design request")):
            sel = [i for i in items if i["recommendation"] == rec]
            if not sel:
                continue
            L += [f"## {title}", ""]
            for i in sel:
                who = ", ".join(ROLE_NAMES[r] for r in i["approvers"])
                L.append(f"- **{i['proposal_id']} {i['scenario_id']}** ({i['change_type'].replace('_', ' ')}). "
                         f"{i['summary']}" + (f" Approvers: {who}." if who else ""))
            L.append("")
        if findings:
            L += ["## Held-out findings for the scenario owner", ""] + [f"- {f}" for f in findings] + [""]
        if cov.get("overlaps"):
            L += ["## Overlaps to review (no change proposed)", ""] + [
                f"- {o['scenario_a']} and {o['scenario_b']}: {o['shared']} shared alerted accounts, "
                f"{o['overlap_pct']:g}% of the smaller" + (", a subset" if o["subset"] else "") for o in cov["overlaps"]] + [""]
        return dict(base_version=reg["version"], items=items, findings=findings, memo_markdown="\n".join(L))

    def post_checks(self, output: dict, ctx: RunContext) -> list[str]:
        probs = language.check(output["memo_markdown"])
        val = {v["proposal_id"]: v for v in ctx.outputs.get("validator", {}).get("verdicts", [])}
        for i in output["items"]:
            v = val.get(i["proposal_id"])
            if v is None:
                probs.append(f"{i['proposal_id']}: no validator verdict")
            elif i["recommendation"] == "for approval" and v["verdict"] not in ("pass", "pass_with_conditions"):
                probs.append(f"{i['proposal_id']}: put for approval but the validator verdict is {v['verdict']}")
            elif i["recommendation"] == "for approval" and "model_validation" not in i["approvers"]:
                probs.append(f"{i['proposal_id']}: no independent validation approver")
        return probs

    def narrative(self, output: dict) -> str:
        return output["memo_markdown"]

    def title(self, output: dict, ctx: RunContext) -> str:
        n = sum(i["recommendation"] == "for approval" for i in output["items"])
        return f"THEMIS change memo: {n} changes for approval on rulebook v{output['base_version']}"

    def followups(self, output: dict, ctx: RunContext) -> list[dict]:
        props = {p["proposal_id"]: p for p in ctx.outputs.get("challenger", {}).get("proposals", [])}
        out = []
        for i in output["items"]:
            p = props[i["proposal_id"]]
            if i["recommendation"] == "for approval":
                out.append(dict(kind="rulebook_change", required_roles=i["approvers"],
                                title=f"Rulebook change {p['proposal_id']} {p['scenario_id']}: "
                                      f"{p['change_type'].replace('_', ' ')}",
                                payload=dict(proposal_id=p["proposal_id"], scenario_id=p["scenario_id"],
                                             change_type=p["change_type"], spec=p["spec"],
                                             base_version=output["base_version"], material=p["material"],
                                             material_reasons=p["material_reasons"], verdict=i["verdict"],
                                             expected_tuning_after=p["tuning_after"], summary=i["summary"])))
            elif i["recommendation"] == "design request":
                out.append(dict(kind="design_request", required_roles=["tm_scenario_owner"],
                                title=f"Design a new scenario for {p['behaviour_code']}",
                                payload=dict(proposal_id=p["proposal_id"], behaviour_code=p["behaviour_code"],
                                             summary=i["summary"])))
        return out


PLAN = [CoverageAgent, SimulationAgent, ChallengerAgent, ValidatorAgent, MemoAgent]
