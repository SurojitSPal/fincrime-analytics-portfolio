"""Four-eyes QC sample for the Review desk.

A second reviewer re-checks a random sample of CLOSED alerts (alerts that already carry an investigator's decision in
dispositions.py) against a fixed scoring sheet. The QC reviewer must be a different person from the investigator who
closed the alert (four eyes). The desk then shows QC pass and fail rates by investigator and by scenario, which criteria
fail most, and a rework list of alerts where QC disagrees with the decision.

How the sample is drawn
  The closed population is the latest decision on each alert. The sample is random but stratified by investigator, so
  every investigator is checked: a share of each investigator's closed alerts (default 10%) with a floor per investigator
  (default 3). The same seed gives the same sample. An alert whose current decision was already sampled is not drawn again.
  Each sampled item is pinned to the hash of the decision line it checks, so if the investigator changes the decision
  after the sample is drawn, the sheet says so.

Scoring sheet (five criteria, each Met / Partly met / Not met)
  1. Rationale quality       weight 25
  2. Evidence on file        weight 20
  3. Correct disposition     weight 30   critical
  4. STR decision            weight 15   critical
  5. Timeliness              weight 10
  Score = weighted points / maximum points (Met 2, Partly 1, Not met 0). Pass = score at least 80% AND no critical
  criterion "Not met". A "Not met" on Correct disposition puts the alert on the rework list: QC never changes the
  decision itself; the investigator records a new one on the Alert review tab.
  The weights and the pass mark are this lab's assumptions for the demo, not a regulatory standard.

Store: qc/qc_log.jsonl beside this file (or the SCENARIO_LAB_QC setting): one append-only, hash-chained file holding
both the samples drawn and the QC reviews, so a later edit or a deleted line shows up when the chain is checked.
Synthetic data only. Nothing here files, approves or sends anything.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd

import dispositions as D

HERE = Path(__file__).resolve().parent
STORE = HERE / "qc" / "qc_log.jsonl"
SIM_QC = D.SIM_PREFIX + "qc_reviewer"

CRITERIA = [
    dict(key="rationale", label="Rationale quality", weight=25, critical=False,
         question="Does the note say why, in the investigator's own words, tied to the facts (who sent, how fast it left, "
                  "what the customer said)? A copied template or one word is not met."),
    dict(key="evidence", label="Evidence on file", weight=20, critical=False,
         question="Are the measures that fired the alert and the transactions looked at recorded with the decision, "
                  "so a third person could follow it?"),
    dict(key="disposition", label="Correct disposition", weight=30, critical=True,
         question="On the same facts, would you reach the same decision (true or false positive) and the same reason code? "
                  "Not met puts the alert on the rework list."),
    dict(key="str_decision", label="STR decision", weight=15, critical=True,
         question="True positive: was an STR drafted or the reason for not drafting written down? "
                  "False positive: is it right that no STR was needed?"),
    dict(key="timeliness", label="Timeliness", weight=10, critical=False,
         question="Was the alert closed inside the time limit you set (for example 30 days), and, where suspicion was "
                  "formed, would the STR go out within 7 working days of that conclusion?"),
]
CRIT = {c["key"]: c for c in CRITERIA}
SCORES = {"met": 2, "partly": 1, "not_met": 0}
SCORE_WORDS = {"met": "Met", "partly": "Partly met", "not_met": "Not met"}
PASS_MARK = 80.0
MIN_COMMENT = 10
DOC_ONLY = ("QC checks decisions; it never changes them. Where QC disagrees, the alert goes on the rework list and the "
            "investigator records a new decision on the Alert review tab. Weights and the 80% pass mark are lab assumptions.")


class QCError(ValueError):
    pass


# ----------------------------------------------------------------- store
def store_path(path=None) -> Path:
    return Path(path or os.environ.get("SCENARIO_LAB_QC") or STORE)


def load(path=None) -> list[dict]:
    p = store_path(path)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def verify(path=None) -> dict:
    """Walk the hash chain. ok=False names the first line that does not match."""
    prev = D.GENESIS
    rows = load(path)
    for i, e in enumerate(rows, 1):
        body = {k: v for k, v in e.items() if k != "hash"}
        if e.get("prev_hash") != prev:
            return dict(ok=False, lines=len(rows), first_bad=i, problem="line does not point to the line before it")
        if D._sha(prev + D._canonical(body)) != e.get("hash"):
            return dict(ok=False, lines=len(rows), first_bad=i, problem="line was changed after it was written")
        prev = e["hash"]
    return dict(ok=True, lines=len(rows), first_bad=None, problem=None, head=prev)


def _append(body: dict, path=None) -> dict:
    p = store_path(path)
    chk = verify(p)
    if not chk["ok"]:
        raise QCError(f"The QC file fails its check at line {chk['first_bad']} ({chk['problem']}). Nothing written.")
    rows = load(p)
    prev = rows[-1]["hash"] if rows else D.GENESIS
    body = dict(body, seq=len(rows) + 1, prev_hash=prev)
    body["hash"] = D._sha(prev + D._canonical(body))
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(D._canonical(body) + "\n")
    return body


def _same_person(a: str, b: str) -> bool:
    return (a or "").strip().casefold() == (b or "").strip().casefold()


# ----------------------------------------------------------------- population and sample
def closed_population(disp_path=None, include_simulated: bool = True, include_btl: bool = False,
                      scenario_id: str | None = None) -> pd.DataFrame:
    """Latest decision on each alert (the closed alerts). Below-the-line sample reviews are left out unless asked."""
    df = D.latest(disp_path, include_simulated)
    if df.empty:
        return df
    if not include_btl:
        df = df[~df["btl_sample"].astype(bool)]
    if scenario_id:
        df = df[df["scenario_id"] == scenario_id]
    return df.reset_index(drop=True)


def samples(path=None) -> list[dict]:
    return [e for e in load(path) if e.get("kind") == "sample"]


def get_sample(sample_id: str, path=None) -> dict:
    for s in samples(path):
        if s["sample_id"] == sample_id:
            return s
    raise QCError(f"No QC sample {sample_id}.")


def plan(pop: pd.DataFrame, rate: float = 0.10, min_per_reviewer: int = 3) -> pd.DataFrame:
    """How many to draw per investigator: ceil(rate x closed), at least min_per_reviewer, never more than closed."""
    if pop.empty:
        return pd.DataFrame(columns=["investigator", "closed", "to_sample"])
    g = pop.groupby("actor").size().reset_index(name="closed").rename(columns={"actor": "investigator"})
    g["to_sample"] = [min(int(c), max(int(min_per_reviewer), int(np.ceil(rate * c)))) for c in g["closed"]]
    return g


def draw_sample(*, drawn_by: str, rate: float = 0.10, min_per_reviewer: int = 3, seed: int = 1,
                scenario_id: str | None = None, include_simulated: bool = True, include_btl: bool = False,
                path=None, disp_path=None, note: str = "") -> dict:
    """Draw a stratified random sample of closed alerts and write it to the QC file."""
    drawn_by = (drawn_by or "").strip()
    if not drawn_by:
        raise QCError("Write who drew the sample.")
    if drawn_by.startswith("agent:"):
        raise QCError("An agent cannot draw a QC sample. A named QC lead must.")
    if not 0 < rate <= 1:
        raise QCError("The sampling rate must be above 0% and at most 100%.")
    pop = closed_population(disp_path, include_simulated, include_btl, scenario_id)
    hashes = {e["alert_id"]: e for e in D.load(disp_path)}      # last line per alert wins, same as latest()
    if not pop.empty:
        already = {it["disp_hash"] for s in samples(path) for it in s["items"]}
        pop = pop[~pop["alert_id"].map(lambda a: hashes[a]["hash"]).isin(already)]
    if pop.empty:
        raise QCError("No closed alerts left to sample. Record decisions on the Alert review tab first.")
    rng = np.random.default_rng(int(seed))
    items = []
    for _, row in plan(pop, rate, min_per_reviewer).iterrows():
        g = pop[pop["actor"] == row["investigator"]].sort_values("alert_id")
        pick = rng.choice(len(g), size=int(row["to_sample"]), replace=False)
        for _, a in g.iloc[sorted(pick)].iterrows():
            line = hashes[a["alert_id"]]
            items.append(dict(alert_id=a["alert_id"], scenario_id=a["scenario_id"], account_id=a["account_id"],
                              segment=a["segment"], investigator=a["actor"], decision=a["decision"],
                              reason_code=a["reason_code"], disp_seq=int(line["seq"]), disp_hash=line["hash"],
                              simulated=bool(a["simulated"]), btl_sample=bool(a["btl_sample"])))
    method = dict(rate=rate, min_per_reviewer=int(min_per_reviewer), seed=int(seed), scenario_id=scenario_id,
                  include_simulated=bool(include_simulated), include_btl=bool(include_btl),
                  closed_in_scope=int(len(pop)), stratified_by="investigator")
    sid = "QC-" + D._sha(D._canonical(dict(items=[i["disp_hash"] for i in items], method=method)))[:10]
    return _append(dict(kind="sample", ts=D.now_utc(), sample_id=sid, drawn_by=drawn_by, note=(note or "").strip(),
                        method=method, items=items), path)


# ----------------------------------------------------------------- reviews
def score(scores: dict) -> tuple[float, str, list[str]]:
    """Weighted score in %, outcome (Pass / Fail) and the reasons for a fail."""
    missing = [c["label"] for c in CRITERIA if scores.get(c["key"]) not in SCORES]
    if missing:
        raise QCError("Score every criterion: " + ", ".join(missing) + ".")
    got = sum(c["weight"] * SCORES[scores[c["key"]]] for c in CRITERIA)
    top = sum(c["weight"] * 2 for c in CRITERIA)
    pct = round(100 * got / top, 1)
    why = [f"{c['label']} not met (critical)" for c in CRITERIA if c["critical"] and scores[c["key"]] == "not_met"]
    if pct < PASS_MARK:
        why.append(f"score {pct}% is below the {PASS_MARK:.0f}% pass mark")
    return pct, ("Fail" if why else "Pass"), why


def record_review(*, sample_id: str, alert_id: str, scores: dict, qc_reviewer: str, comments: str = "",
                  path=None, disp_path=None, simulated: bool = False, ts: str | None = None) -> dict:
    """Write one QC review. Refuses the investigator who closed the alert (four eyes) and agents."""
    who = (qc_reviewer or "").strip()
    comments = (comments or "").strip()
    if not who:
        raise QCError("Write who did the QC review.")
    if who.startswith("agent:"):
        raise QCError("An agent cannot do a QC review. A named second reviewer must.")
    if simulated != who.startswith(D.SIM_PREFIX):
        raise QCError("Only the simulated QC reviewer (name starting 'sim:') may write simulated reviews.")
    smp = get_sample(sample_id, path)
    item = next((i for i in smp["items"] if i["alert_id"] == alert_id), None)
    if item is None:
        raise QCError(f"Alert {alert_id} is not in sample {sample_id}.")
    if _same_person(who, item["investigator"]):
        raise QCError("Four eyes: the QC reviewer must be a different person from the investigator who closed the alert.")
    pct, outcome, why = score(scores)
    if not simulated and any(scores[k] != "met" for k in CRIT) and len(comments) < MIN_COMMENT:
        raise QCError(f"Write a short comment on what fell short (at least {MIN_COMMENT} characters).")
    now = latest_line(alert_id, disp_path)
    changed = bool(now and now["hash"] != item["disp_hash"])
    return _append(dict(kind="review", ts=ts or D.now_utc(), sample_id=sample_id, alert_id=alert_id,
                        scenario_id=item["scenario_id"], investigator=item["investigator"], decision=item["decision"],
                        disp_hash=item["disp_hash"], decision_changed_since_sample=changed, qc_reviewer=who,
                        scores={k: scores[k] for k in CRIT}, score_pct=pct, outcome=outcome, fail_reasons=why,
                        rework=scores["disposition"] == "not_met", comments=comments, simulated=bool(simulated),
                        first_simulated=bool(item["simulated"])), path)


def latest_line(alert_id: str, disp_path=None) -> dict | None:
    hit = None
    for e in D.load(disp_path):
        if e["alert_id"] == alert_id:
            hit = e
    return hit


def reviews(path=None, include_simulated: bool = True, sample_id: str | None = None) -> pd.DataFrame:
    """Latest QC review per (sample, alert). A re-review replaces the earlier one in the figures; both stay in the file."""
    rows = [e for e in load(path) if e.get("kind") == "review"]
    cols = ["seq", "ts", "sample_id", "alert_id", "scenario_id", "investigator", "decision", "qc_reviewer", "score_pct",
            "outcome", "fail_reasons", "rework", "comments", "simulated", "first_simulated", "decision_changed_since_sample",
            "scores"]
    df = pd.DataFrame(rows, columns=cols) if rows else pd.DataFrame(columns=cols)
    if df.empty:
        return df
    df = df.sort_values("seq").groupby(["sample_id", "alert_id"], sort=False).tail(1)
    if not include_simulated:
        df = df[~df["simulated"].astype(bool) & ~df["first_simulated"].astype(bool)]
    if sample_id:
        df = df[df["sample_id"] == sample_id]
    for c in CRITERIA:
        df[c["key"]] = df["scores"].map(lambda s, k=c["key"]: (s or {}).get(k))
    return df.reset_index(drop=True)


def sheet(sample_id: str, path=None, disp_path=None) -> pd.DataFrame:
    """The sample as a worklist: each alert, its decision, and whether QC is done."""
    smp = get_sample(sample_id, path)
    done = reviews(path, sample_id=sample_id)
    done = done.set_index("alert_id") if len(done) else None
    cur = {e["alert_id"]: e["hash"] for e in D.load(disp_path)}
    out = []
    for it in smp["items"]:
        r = done.loc[it["alert_id"]] if done is not None and it["alert_id"] in done.index else None
        out.append(dict(alert_id=it["alert_id"], scenario_id=it["scenario_id"], account_id=it["account_id"],
                        investigator=it["investigator"], decision=it["decision"].replace("_", " "),
                        reason=D.ALL_REASONS.get(it["reason_code"], it["reason_code"]),
                        decision_changed=cur.get(it["alert_id"]) not in (None, it["disp_hash"]),
                        qc_status="done" if r is not None else "pending",
                        qc_outcome=r["outcome"] if r is not None else None,
                        score_pct=r["score_pct"] if r is not None else None,
                        qc_reviewer=r["qc_reviewer"] if r is not None else None))
    return pd.DataFrame(out)


# ----------------------------------------------------------------- results
RESULT_COLS = ["sampled", "reviewed", "passed", "failed", "pass_rate_pct", "avg_score_pct", "critical_fails", "rework"]


def results(by: str = "investigator", path=None, include_simulated: bool = True, sample_id: str | None = None) -> pd.DataFrame:
    """QC pass and fail rates grouped by investigator or scenario_id, with an 'All' line at the bottom."""
    if by not in ("investigator", "scenario_id"):
        raise QCError("Group by investigator or scenario_id.")
    items = [dict(it, sample_id=s["sample_id"]) for s in samples(path) for it in s["items"]
             if not sample_id or s["sample_id"] == sample_id]
    it = pd.DataFrame(items)
    if not include_simulated and len(it):
        it = it[~it["simulated"].astype(bool)]
    rv = reviews(path, include_simulated, sample_id)
    if it.empty:
        return pd.DataFrame(columns=[by] + RESULT_COLS)

    def one(key, g_it, g_rv):
        n = len(g_rv)
        p = int((g_rv["outcome"] == "Pass").sum()) if n else 0
        crit = int(sum(any(s.get(c["key"]) == "not_met" for c in CRITERIA if c["critical"]) for s in g_rv["scores"])) if n else 0
        return {by: key, "sampled": len(g_it), "reviewed": n, "passed": p, "failed": n - p,
                "pass_rate_pct": round(100 * p / n, 1) if n else None,
                "avg_score_pct": round(float(g_rv["score_pct"].mean()), 1) if n else None,
                "critical_fails": crit, "rework": int(g_rv["rework"].astype(bool).sum()) if n else 0}
    rows = [one(k, g, rv[rv[by] == k] if len(rv) else rv) for k, g in it.groupby(by)]
    rows.append(one("All", it, rv))
    return pd.DataFrame(rows, columns=[by] + RESULT_COLS)


def criterion_results(path=None, include_simulated: bool = True, sample_id: str | None = None) -> pd.DataFrame:
    """For each criterion: how many reviews scored it Met, Partly met, Not met, and the share not fully met."""
    rv = reviews(path, include_simulated, sample_id)
    out = []
    for c in CRITERIA:
        vals = rv[c["key"]] if len(rv) else pd.Series(dtype=object)
        m, p, n = int((vals == "met").sum()), int((vals == "partly").sum()), int((vals == "not_met").sum())
        tot = m + p + n
        out.append(dict(criterion=c["label"], weight=c["weight"], critical="yes" if c["critical"] else "no", met=m, partly=p,
                        not_met=n, short_of_met_pct=round(100 * (p + n) / tot, 1) if tot else None))
    return pd.DataFrame(out)


def rework_list(path=None, include_simulated: bool = True) -> pd.DataFrame:
    rv = reviews(path, include_simulated)
    cols = ["alert_id", "scenario_id", "investigator", "decision", "qc_reviewer", "comments", "sample_id"]
    if rv.empty:
        return pd.DataFrame(columns=cols)
    return rv[rv["rework"].astype(bool)][cols].reset_index(drop=True)


# ----------------------------------------------------------------- evidence helpers for the reviewer
def str_on_file(alert_id: str, folder=None, aegis_items=None) -> bool:
    """True if an STR draft for this alert was saved by the STR drafter or sent to AEGIS / the outbox."""
    folder = Path(folder or os.environ.get("SCENARIO_LAB_STR_DRAFTS") or (HERE / "str_drafts"))
    if folder.exists() and any(folder.glob(f"{alert_id}_*.md")):
        return True
    outbox = Path(os.environ.get("SCENARIO_LAB_OUTBOX") or (HERE / "governance_outbox"))
    if outbox.exists() and any(outbox.glob(f"*STR_{alert_id}*")):
        return True
    for x in aegis_items or []:
        if alert_id in json.dumps(x, default=str):
            return True
    return False


def suggest(item: dict, line: dict | None, has_str: bool) -> dict:
    """Plain checks the sheet shows beside each criterion. Suggestions only: the QC reviewer decides every score."""
    note = (line or {}).get("note") or ""
    tips = {
        "rationale": f"Note is {len(note)} characters." + (" It is the simulated investigator's stock note." if note.startswith("simulated") else ""),
        "evidence": f"{len((line or {}).get('measures') or {})} alert measure(s) stored with the decision.",
        "disposition": "Look at the account (button below) and decide independently before reading the note.",
        "str_decision": ("STR draft on file." if has_str else "No STR draft found for this alert.")
                        + (" A true positive with no draft needs a written reason." if item["decision"] == "true_positive" and not has_str else ""),
        "timeliness": "Dates here are fictional (alerts in Jan to Mar 2026), so judge this against the limit you set.",
    }
    return tips


# ----------------------------------------------------------------- simulated QC reviewer (synthetic demo)
def simulate(lab, sample_id: str, seed: int = 1, path=None, disp_path=None, limit: int | None = None) -> int:
    """Fill pending QC reviews from the answer key. Every line is marked simulated and can be left out of the figures."""
    rng = np.random.default_rng(int(seed))
    done = set(reviews(path, sample_id=sample_id)["alert_id"]) if len(reviews(path, sample_id=sample_id)) else set()
    n = 0
    for it in get_sample(sample_id, path)["items"]:
        if it["alert_id"] in done:
            continue
        if limit and n >= limit:
            break
        truth_tp = lab.role.get(it["account_id"]) == "mule"
        right = (it["decision"] == "true_positive") == truth_tp
        line = latest_line(it["alert_id"], disp_path) or {}
        note = line.get("note") or ""
        sc = dict(
            rationale="partly" if note.startswith("simulated") or len(note) < 40 else ("met" if rng.random() < .85 else "partly"),
            evidence="met" if line.get("measures") else "partly",
            disposition="met" if right else "not_met",
            str_decision="met" if right else "not_met",
            timeliness="met" if rng.random() < .9 else "partly",
        )
        record_review(sample_id=sample_id, alert_id=it["alert_id"], scores=sc, qc_reviewer=SIM_QC,
                      comments="simulated from the synthetic answer key", simulated=True, path=path, disp_path=disp_path)
        n += 1
    return n


# ----------------------------------------------------------------- exports
def scoring_sheet_markdown() -> str:
    lines = ["# ARGUS four-eyes QC scoring sheet", "", "Score each criterion Met (2), Partly met (1) or Not met (0).",
             f"Pass = weighted score at least {PASS_MARK:.0f}% and no critical criterion Not met. "
             "The QC reviewer must not be the investigator who closed the alert.", "",
             "| # | Criterion | Weight | Critical | What to check | Score |", "|---|---|---|---|---|---|"]
    for i, c in enumerate(CRITERIA, 1):
        lines.append(f"| {i} | {c['label']} | {c['weight']} | {'yes' if c['critical'] else 'no'} | {c['question']} | |")
    lines += ["", "Alert id: ______  Investigator: ______  QC reviewer: ______  Date: ______", "", "Comments:", "",
              "*Weights and pass mark are ARGUS lab assumptions (fictional data), not a regulatory standard.*"]
    return "\n".join(lines)


def report_markdown(path=None, include_simulated: bool = True, sample_id: str | None = None, generated: str | None = None) -> str:
    gen = generated or D.now_utc()
    chk = verify(path)
    lines = ["# ARGUS four-eyes QC results", "",
             f"*Generated {gen} · {'sample ' + sample_id if sample_id else 'all samples'} · "
             f"simulated reviews {'included' if include_simulated else 'left out'} · QC file check "
             f"{'OK' if chk['ok'] else 'FAILED'} ({chk['lines']} lines) · fictional data*", "", DOC_ONLY, ""]

    def table(df):
        if df.empty:
            return ["(nothing yet)", ""]
        cols = list(df.columns)
        out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        for _, r in df.iterrows():
            out.append("| " + " | ".join("" if pd.isna(v) else str(v) for v in r.values) + " |")
        return out + [""]
    lines += ["## By investigator", ""] + table(results("investigator", path, include_simulated, sample_id))
    lines += ["## By scenario", ""] + table(results("scenario_id", path, include_simulated, sample_id))
    lines += ["## By criterion", ""] + table(criterion_results(path, include_simulated, sample_id))
    lines += ["## Rework list (QC disagrees with the decision)", ""] + table(rework_list(path, include_simulated))
    return "\n".join(lines)
