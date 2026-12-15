"""Tuning memo pack: one page of evidence per threshold change.

When a scenario's thresholds change, model risk and internal audit ask the same
questions every time: what changed, why, what did it do on the test data, what
does it do just below the line, what did investigators' decisions show, and who
signed it off. This module answers them on one page per change, from what the
Scenario lab, the Review desk and AEGIS already hold:

  Change           a saved version in the Scenario lab (versions/versions.json) that
                   differs from the version before it; one memo per such version
  Lab result       both versions re-run on the SAME synthetic test data (the newer
                   version's data settings and seed), and checked against the
                   results saved with each version (re-run check)
  Below the line   the THEMIS band before and after, and each changed threshold
                   lowered on its own in steps (btl.py), with the lab's suggestion
  Decisions        investigators' decisions (dispositions.py) on the alerts of the
                   older version: how many the change removes or keeps, true and
                   false positives, and the reasons given for the removed ones
  Sign-off         the AEGIS "scenario_change" item for the version, read only:
                   status, each signature and whether its fingerprint matches

The memo is a DOCUMENT ONLY. It reads; it never submits, approves, files or
changes anything. Sign-off stays with the named owner and reviewer in AEGIS.
Each memo carries an ID and the SHA-256 of its evidence, so the same evidence
always gives the same ID and any later edit is visible.

Output of a pack (memo_packs/ beside this file, git-ignored):
  memos/<id>.html  A4 page to print or save as PDF from the browser
  memos/<id>.md    the same in Markdown
  evidence/<id>.json   every figure on the page, machine-readable
  index.html, index.csv, MANIFEST.sha256 (a fingerprint of every file), README.txt
  and one zip of the whole folder.

Synthetic data only. Run from this folder:  python memo_pack.py  (add --help)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import btl as B
import dispositions as D
import generator as G
import integrations as I
import lab as L
import rules as R
import versions as V

HERE = Path(__file__).resolve().parent
PACKS = HERE / "memo_packs"
DOC_ONLY = ("Document only. This memo records evidence. It does not approve, file or change anything. "
            "Approval is the owner and reviewer sign-off in AEGIS, shown in section 6.")
LIMITS = ("Synthetic test data built by the Scenario lab generator: no bank, customer or NCRP data. The answer key "
          "(planted mules) exists only in the lab; a bank would rely on the decision and below-the-line evidence. "
          "Decisions marked simulated come from the lab's simulated investigator, not a person.")
KEY_MEASURES = [("n_alerts", "Alerts"), ("n_caught", "Caught (aimed-at mules)"), ("n_missed", "Missed"),
                ("n_wrong", "Wrongly flagged"), ("precision", "Precision"), ("recall", "Recall"),
                ("btl_pct", "Below-the-line exposure %"), ("tier", "THEMIS tier"), ("analyst_hours", "Analyst hours")]
RERUN_KEYS = ("n_alerts", "n_caught", "n_missed", "n_wrong")
MIN_REAL_DECISIONS = 10    # named-person decisions on affected alerts before the decision evidence counts as enough


# ------------------------------------------------------------------ small helpers
def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def show(par: str, v) -> str:
    """A setting value in plain form."""
    if v is None:
        return "not set"
    if isinstance(v, (list, tuple)):
        return "; ".join(str(x) for x in v)
    try:
        return B.fmt(par, float(v))
    except (TypeError, ValueError):
        return str(v)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _jsonable(obj):
    return json.loads(json.dumps(obj, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


_LABS: dict = {}


def default_lab(data: dict) -> L.Lab:
    """A Lab on the synthetic data a version was tested on (cached: same settings, same data)."""
    key = tuple(data.get(k) for k in ("n_genuine", "mules_per_typology", "lookalikes_per_typology", "difficulty", "seed"))
    if key not in _LABS:
        ds = G.generate(n_genuine=int(data["n_genuine"]), mules_per_typology=int(data["mules_per_typology"]),
                        lookalikes_per_typology=int(data["lookalikes_per_typology"]), difficulty=data["difficulty"],
                        seed=int(data["seed"]), typologies=data.get("typologies"))
        _LABS[key] = L.Lab(ds, R.load_config())
    return _LABS[key]


def setting_of(sid: str, version: dict) -> dict:
    """A version's stored settings with the labels (meta) from the scenario file, ready for the lab."""
    meta = R.load_config()[sid]["meta"]
    st = version["settings"]
    return {"params": dict(st["params"]), "overrides": json.loads(json.dumps(st.get("overrides", {}))),
            "population": list(st.get("population", R.SEGMENTS)), "meta": meta}


# ------------------------------------------------------------------ which changes
def changes(sid: str | None = None, versions_path=None) -> list[tuple[dict, dict]]:
    """(older, newer) pairs of saved versions whose settings differ. One memo per pair."""
    out = []
    items = V.load(versions_path)
    for s in sorted({v["scenario_id"] for v in items}):
        if sid and s != sid:
            continue
        hist = sorted([v for v in items if v["scenario_id"] == s], key=lambda v: v["version"])
        for older, newer in zip(hist, hist[1:]):
            if V.diff(older["settings"], newer["settings"]):
                out.append((older, newer))
    return out


def change_rows(sid: str, old: dict, new: dict, meta: dict) -> list[dict]:
    """What changed, one row per setting and segment, with the direction for thresholds."""
    ops = {c[2]: c[1] for c in R.RULES[sid]["conditions"]}
    rows = []

    def add(par, seg, a, b):
        m = meta.get(par, {})
        kind = "threshold" if par in ops else (m.get("kind") or "setting")
        x, y = _num(a), _num(b)
        if par in ops and x is not None and y is not None and x != y:
            stricter = (y > x) if ops[par] == ">=" else (y < x)
            direction = "tightened (fewer alerts expected)" if stricter else "loosened (more alerts expected)"
        else:
            direction = "changed"
        rows.append(dict(parameter=par, label=m.get("label", par), segment=seg, kind=kind,
                         before=show(par, a), after=show(par, b), direction=direction))

    for p in sorted(set(old["params"]) | set(new["params"])):
        if str(old["params"].get(p)) != str(new["params"].get(p)):
            add(p, "all segments", old["params"].get(p), new["params"].get(p))
    oo, no = old.get("overrides", {}), new.get("overrides", {})
    for p in sorted(set(oo) | set(no)):
        for seg in sorted(set(oo.get(p, {})) | set(no.get(p, {}))):
            a, b = oo.get(p, {}).get(seg), no.get(p, {}).get(seg)
            if str(a) != str(b):
                add(p, seg, a, b)
    if sorted(old.get("population", [])) != sorted(new.get("population", [])):
        add("population", "scope", sorted(old.get("population", [])), sorted(new.get("population", [])))
    return rows


# ------------------------------------------------------------------ evidence pieces
def _rerun_check(saved: dict, rerun: dict) -> dict:
    diffs = [f"{k} saved {saved.get(k)}, re-run {rerun.get(k)}" for k in RERUN_KEYS if saved.get(k) != rerun.get(k)]
    return dict(matches=not diffs, differences=diffs)


def _decision_evidence(lab, sid, before, after, disp_path, include_simulated) -> dict:
    dkey = D.dataset_key(lab.ds)
    qb = D.alert_queue(lab, sid, before, disp_path)
    qa = D.alert_queue(lab, sid, after, disp_path)
    ids_b, ids_a = set(qb["alert_id"]), set(qa["alert_id"])
    allrows = D.latest(disp_path, include_simulated=True)
    if len(allrows):
        allrows = allrows[(allrows["scenario_id"] == sid) & (allrows["dataset_key"] == dkey)]
    dec = allrows if include_simulated or allrows.empty else allrows[~allrows["simulated"].astype(bool)]
    live = dec[~dec["btl_sample"].astype(bool)] if len(dec) else dec
    rev = live[live["alert_id"].isin(ids_b)] if len(live) else live
    out = dict(alerts_before=len(ids_b), alerts_after=len(ids_a), removed_by_change=len(ids_b - ids_a),
               added_by_change=len(ids_a - ids_b), reviewed=0, true_positive=0, false_positive=0, precision_before_pct=None,
               tp_kept=0, tp_lost=0, fp_removed=0, fp_left=0, precision_after_pct=None, coverage_pct=0.0,
               real_decisions=0, simulated_decisions=0, reviewers=[], removed_fp_reasons=[], lost_tp_reasons=[],
               reviewed_new_alerts=0, btl_reviewed=0, btl_true_positive=0, btl_hit_rate_pct=None,
               include_simulated=bool(include_simulated))
    if len(dec):
        btl = dec[dec["btl_sample"].astype(bool)]
        out["btl_reviewed"] = len(btl)
        out["btl_true_positive"] = int((btl["decision"] == "true_positive").sum())
        out["btl_hit_rate_pct"] = round(100 * out["btl_true_positive"] / len(btl), 1) if len(btl) else None
        out["reviewed_new_alerts"] = int(live["alert_id"].isin(ids_a - ids_b).sum())
    if rev.empty:
        return out
    tp = rev["decision"] == "true_positive"
    kept = rev["alert_id"].isin(ids_a)
    n_tp, n_fp = int(tp.sum()), int((~tp).sum())
    tpk, fpl = int((tp & kept).sum()), int((~tp & kept).sum())
    sim = rev["simulated"].astype(bool)
    out.update(reviewed=len(rev), true_positive=n_tp, false_positive=n_fp,
               precision_before_pct=round(100 * n_tp / len(rev), 1),
               tp_kept=tpk, tp_lost=n_tp - tpk, fp_removed=n_fp - fpl, fp_left=fpl,
               precision_after_pct=round(100 * tpk / (tpk + fpl), 1) if tpk + fpl else None,
               coverage_pct=round(100 * len(rev) / len(ids_b), 1) if ids_b else 0.0,
               real_decisions=int((~sim).sum()), simulated_decisions=int(sim.sum()),
               reviewers=sorted(set(rev.loc[~sim, "actor"])))

    def reasons(mask):
        s = rev.loc[mask, "reason_code"].value_counts()
        return [dict(reason=D.ALL_REASONS.get(k, k), alerts=int(n)) for k, n in s.items()]
    out["removed_fp_reasons"] = reasons(~tp & ~kept)
    out["lost_tp_reasons"] = reasons(tp & ~kept)
    return out


def _btl_evidence(lab, sid, after, rows, disp_path, include_simulated, minutes) -> dict:
    thr_changed = [r["parameter"] for r in rows if r["kind"] == "threshold"]
    conds = [c[2] for c in R.RULES[sid]["conditions"]]
    params = list(dict.fromkeys(thr_changed)) or conds
    table = B.stepped(lab, sid, after, minutes_per_alert=minutes, path=disp_path, include_simulated=include_simulated)
    base_n = lab.run(sid, after)["n_alerts"]
    rec = B.recommend(table, base_n, basis="answer_key")
    steps = table[(table["parameter"].isin(params)) & (table["step"].isin(["90%", "80%", "70%"]))]
    keep = ["label", "step", "tested_value", "extra_alerts", "extra_true_answer_key", "extra_genuine_answer_key", "est_extra_true",
            "extra_analyst_hours"]
    st_rows = []
    ops = {c[2]: c[1] for c in R.RULES[sid]["conditions"]}
    for _, r in steps.iterrows():
        d = {k: r[k] for k in keep}
        par = r["parameter"]
        loose = B._loosen(after, par, ops[par], float(r["scale"]))
        segs = loose["overrides"].get(par, {})
        d["tested_value"] = show(par, loose["params"][par]) + "".join(f"; {sg} {show(par, v)}" for sg, v in sorted(segs.items()))
        st_rows.append(d)
    recs = [dict(label=r["label"], action=r["action"], why=r["why"]) for _, r in rec.iterrows() if r["parameter"] in params]
    return dict(thresholds=[after["meta"].get(p, {}).get("label", p) for p in params],
                scope="the changed thresholds" if thr_changed else "all thresholds (no threshold value changed)",
                steps=_jsonable(st_rows), suggestions=recs,
                estimate_source=str(table["estimate_source"].iloc[0]) if len(table) else "none")


def _outbox_dir() -> Path:
    return Path(os.environ.get("SCENARIO_LAB_OUTBOX") or HERE / "governance_outbox")


def aegis_signoffs(sid: str, version: int, fingerprint: str | None) -> dict:
    """Read-only look at AEGIS for this scenario version. Never decides anything."""
    ws, msg = I._aegis_workspace()
    items = []
    if ws is not None:
        for i in ws.queue.list(kind="scenario_change", subject=I.SUBJECT):
            p = i["payload"]
            if p.get("scenario_id") == sid and str(p.get("version")) == str(version):
                items.append(dict(id=i["id"], status=i["status"], created_at=i["created_at"], closed_at=i.get("closed_at"),
                                  required_roles=i["required_roles"], payload_sha256=i["payload_sha256"],
                                  fingerprint_matches=(p.get("fingerprint") == fingerprint),
                                  decisions=[dict(role=d["role"], by=d["decided_by"], decision=d["decision"], at=d["ts"],
                                                  note=d.get("note") or "") for d in i["decisions"]]))
    outbox = sorted(x.name for x in _outbox_dir().glob(f"{sid}_v{version}_*.json")) if _outbox_dir().exists() else []
    if items:
        last = items[-1]
        status = {"approved": "Signed off", "rejected": "Rejected", "pending": "Waiting for sign-off"}.get(last["status"], last["status"])
    elif outbox:
        status = "Saved to governance_outbox, not in AEGIS"
    else:
        status = "Not sent to AEGIS"
    return dict(aegis_found=ws is not None, source=msg, status=status, items=items, outbox_files=outbox)


def _checks(ev: dict) -> list[dict]:
    c = []

    def add(name, ok, detail, info=False):
        c.append(dict(check=name, result="info" if info else ("pass" if ok else "gap"), detail=detail))
    add("Version fingerprints intact", ev["integrity"]["versions_ok"],
        "Both versions match the fingerprint saved with them." if ev["integrity"]["versions_ok"]
        else "Edited after saving: " + ", ".join(ev["integrity"]["versions_bad"]))
    rr = ev["lab"]["rerun_after"]
    add("Re-run reproduces the saved result", rr["matches"],
        "Re-running the newer version gives the result saved with it." if rr["matches"] else "; ".join(rr["differences"]))
    add("Both versions tested on the same data", ev["lab"]["same_data_as_saved"],
        "The older version was saved on the same test data." if ev["lab"]["same_data_as_saved"]
        else "The older version was saved on other test data; this memo re-runs both on the newer version's data.",
        info=not ev["lab"]["same_data_as_saved"])
    d = ev["decisions"]
    enough = d["real_decisions"] >= MIN_REAL_DECISIONS
    if d["reviewed"] == 0:
        detail = "No investigator decisions on the older version's alerts in this data."
    elif enough:
        detail = f"{d['real_decisions']} decisions by named investigators on the affected alerts."
    else:
        detail = (f"{d['real_decisions']} named-person decisions (need {MIN_REAL_DECISIONS})"
                  + (f"; {d['simulated_decisions']} simulated decisions are shown but are not evidence" if d["simulated_decisions"] else "") + ".")
    add("Investigator decisions support the change", enough, detail)
    add("No reviewed true positive lost", d["tp_lost"] == 0,
        "The change keeps every reviewed true positive." if d["tp_lost"] == 0
        else f"The change drops {d['tp_lost']} reviewed true positive(s); the reason must be accepted at sign-off.")
    add("Decision file chain intact", ev["integrity"]["dispositions_ok"],
        f"Hash chain checked, {ev['integrity']['disposition_lines']} lines." if ev["integrity"]["dispositions_ok"]
        else f"Fails at line {ev['integrity']['disposition_first_bad']}.")
    a = ev["aegis"]
    signed = a["status"] == "Signed off" and all(i["fingerprint_matches"] for i in a["items"][-1:])
    add("AEGIS sign-off for this version", signed, a["status"] + (
        "" if not a["items"] else f" ({a['items'][-1]['id']}" + ("" if a["items"][-1]["fingerprint_matches"]
                                                                else ", fingerprint does NOT match the version") + ")"))
    return c


def summary_line(ev: dict) -> str:
    ch = ev["changes"]
    parts = []
    for r in ch[:3]:
        seg = "" if r["segment"] in ("all segments", "scope") else f" for {r['segment']}"
        parts.append(f"'{r['label']}'{seg} from {r['before']} to {r['after']}")
    what = "; ".join(parts) + (f"; and {len(ch) - 3} more" if len(ch) > 3 else "")
    b, a = ev["lab"]["before"], ev["lab"]["after"]

    def moved(x, y, tail=""):
        return f"stayed at {y}{tail}" if x == y else f"went from {x} to {y}{tail}"
    s = (f"Changed {what}. On the same test data, alerts {moved(b['n_alerts'], a['n_alerts'])}, caught mules "
         f"{moved(b['n_caught'], a['n_caught'], ' of ' + str(a['n_aimed']))}, "
         f"and wrongly flagged {moved(b['n_wrong'], a['n_wrong'])}.")
    d = ev["decisions"]
    if d["reviewed"]:
        s += (f" Of {d['reviewed']} reviewed alerts, the change removes {d['fp_removed']} false positives and loses "
              f"{d['tp_lost']} true positives.")
    return s


# ------------------------------------------------------------------ one memo
def gather(sid: str, older: dict, newer: dict, *, disp_path=None, include_simulated: bool = True, lab_factory=None,
           minutes_per_alert: float = 30, versions_path=None) -> dict:
    """Every figure for one memo, as a JSON-ready dict. Reads only; changes nothing."""
    lab_factory = lab_factory or default_lab
    lab = lab_factory(newer["data"])
    before, after = setting_of(sid, older), setting_of(sid, newer)
    rows = change_rows(sid, before, after, after["meta"])
    sb = L.Lab.summary(lab.run(sid, before, minutes_per_alert=minutes_per_alert))
    sa = L.Lab.summary(lab.run(sid, after, minutes_per_alert=minutes_per_alert))
    same_data = older.get("data") == newer.get("data")
    bad = V.verify(versions_path)
    bad_here = [b for b in bad if b in (f"{sid} v{older['version']}", f"{sid} v{newer['version']}")]
    chain = D.verify(disp_path)
    ev = dict(
        scenario_id=sid, scenario_name=R.RULES[sid]["name"], targets=R.RULES[sid]["targets"],
        from_version=older["version"], to_version=newer["version"],
        from_fingerprint=older.get("fingerprint"), to_fingerprint=newer.get("fingerprint"),
        author=newer.get("author"), reason=newer.get("reason"), saved_at=newer.get("saved_at"), version_status=newer.get("status"),
        logic_before=R.logic_text(sid, before), logic_after=R.logic_text(sid, after),
        changes=rows,
        test_data={k: newer["data"].get(k) for k in ("n_genuine", "mules_per_typology", "lookalikes_per_typology", "difficulty",
                                                      "seed", "period_start", "period_days")},
        dataset_key=D.dataset_key(lab.ds),
        lab=dict(before=sb, after=sa, same_data_as_saved=same_data,
                 rerun_after=_rerun_check(newer.get("results", {}), sa),
                 rerun_before=_rerun_check(older.get("results", {}), sb) if same_data else None,
                 minutes_per_alert=minutes_per_alert),
        btl=_btl_evidence(lab, sid, after, rows, disp_path, include_simulated, minutes_per_alert),
        decisions=_decision_evidence(lab, sid, before, after, disp_path, include_simulated),
        aegis=aegis_signoffs(sid, newer["version"], newer.get("fingerprint")),
        integrity=dict(versions_ok=not bad_here, versions_bad=bad_here, dispositions_ok=chain["ok"],
                       disposition_lines=chain["lines"], disposition_first_bad=chain["first_bad"]),
        tier_rules=L.TM_SOURCE,
    )
    ev = _jsonable(ev)
    ev["checks"] = _checks(ev)
    ev["summary"] = summary_line(ev)
    ev["evidence_sha256"] = sha256_text(_canonical(ev))
    ev["memo_id"] = f"TMM-{sid}-v{older['version']}-v{newer['version']}-{ev['evidence_sha256'][:8]}"
    ev["readiness"] = ("Evidence complete" if all(x["result"] != "gap" for x in ev["checks"])
                       else "Evidence gaps: " + "; ".join(x["check"] for x in ev["checks"] if x["result"] == "gap"))
    return ev


# ------------------------------------------------------------------ rendering
def _fmt_measure(k, v):
    if v is None:
        return "n/a"
    if k in ("precision", "recall"):
        return f"{float(v):.0%}"
    if k == "analyst_hours":
        return f"{float(v):.1f}"
    return str(v)


def _delta(k, b, a):
    if b is None or a is None or isinstance(b, str) or isinstance(a, str):
        return "" if b == a else "changed"
    d = float(a) - float(b)
    if abs(d) < 1e-9:
        return "no change"
    if k in ("precision", "recall"):
        return f"{d * 100:+.0f} pts"
    return f"{d:+.1f}" if k == "analyst_hours" else f"{d:+g}"


def _lab_table(ev):
    b, a = ev["lab"]["before"], ev["lab"]["after"]
    return [(lbl, _fmt_measure(k, b.get(k)), _fmt_measure(k, a.get(k)), _delta(k, b.get(k), a.get(k))) for k, lbl in KEY_MEASURES]


def _decision_table(ev):
    d = ev["decisions"]
    pb = "n/a" if d["precision_before_pct"] is None else f"{d['precision_before_pct']}%"
    pa = "n/a" if d["precision_after_pct"] is None else f"{d['precision_after_pct']}%"
    return [("Alerts of the older version", d["alerts_before"]), ("Of those, reviewed", f"{d['reviewed']} ({d['coverage_pct']}%)"),
            ("True / false positives", f"{d['true_positive']} / {d['false_positive']}"),
            ("False positives the change removes", d["fp_removed"]), ("True positives the change loses", d["tp_lost"]),
            ("Precision on reviewed alerts, before / after", f"{pb} / {pa}"),
            ("Named-person / simulated decisions", f"{d['real_decisions']} / {d['simulated_decisions']}"),
            ("New alerts the change adds (reviewed)", f"{d['added_by_change']} ({d['reviewed_new_alerts']})"),
            ("Below-the-line sample reviewed (hit rate)",
             f"{d['btl_reviewed']} ({'n/a' if d['btl_hit_rate_pct'] is None else str(d['btl_hit_rate_pct']) + '%'})")]


def render_markdown(ev: dict, generated_at: str | None = None) -> str:
    g = generated_at or now_utc()
    L_ = [f"# Tuning memo · {ev['scenario_id']} {ev['scenario_name']} · v{ev['from_version']} to v{ev['to_version']}",
          "", f"**Memo ID:** {ev['memo_id']}  ", f"**Generated:** {g}  ", f"**Readiness:** {ev['readiness']}", "",
          f"> {DOC_ONLY}", "", "## 1. Summary", ev["summary"], "",
          "## 2. What changed", f"Saved {ev['saved_at']} by {ev['author']}, version status {ev['version_status']}. "
          f"Reason given: {ev['reason']}", "", "| Setting | Segment | Before | After | Direction |", "|---|---|---|---|---|"]
    L_ += [f"| {r['label']} | {r['segment']} | {r['before']} | {r['after']} | {r['direction']} |" for r in ev["changes"]]
    td = ev["test_data"]
    L_ += ["", f"Logic after: {ev['logic_after']}", "", "## 3. Scenario lab result, same test data",
           f"Synthetic data: {td['n_genuine']} genuine customers, {td['mules_per_typology']} mules and {td['lookalikes_per_typology']} "
           f"look-alikes per typology, {td['difficulty']}, seed {td['seed']} (data key {ev['dataset_key'][:8]}).", "",
           "| Measure | Before | After | Change |", "|---|---|---|---|"]
    L_ += [f"| {a} | {b} | {c} | {d} |" for a, b, c, d in _lab_table(ev)]
    rr = ev["lab"]["rerun_after"]
    L_ += ["", "Re-run check: " + ("the newer version reproduces its saved result." if rr["matches"] else "; ".join(rr["differences"])),
           "", "## 4. Investigator decisions", "", "| Item | Value |", "|---|---|"]
    L_ += [f"| {a} | {b} |" for a, b in _decision_table(ev)]
    d = ev["decisions"]
    if d["removed_fp_reasons"]:
        L_ += ["", "Removed false positives were closed as: " + "; ".join(f"{r['reason']} ({r['alerts']})" for r in d["removed_fp_reasons"]) + "."]
    if d["lost_tp_reasons"]:
        L_ += ["", "Lost true positives were confirmed as: " + "; ".join(f"{r['reason']} ({r['alerts']})" for r in d["lost_tp_reasons"]) + "."]
    L_ += ["", "Reviewers: " + (", ".join(d["reviewers"]) if d["reviewers"] else "none named") +
           ("" if d["include_simulated"] else " (simulated decisions left out)") + ".",
           "", "## 5. Below the line", f"Band (every threshold at 70%): before {ev['lab']['before']['band_accounts']} accounts "
           f"({ev['lab']['before']['band_mules']} mules), after {ev['lab']['after']['band_accounts']} accounts "
           f"({ev['lab']['after']['band_mules']} mules). One threshold at a time, for {ev['btl']['scope']}:", "",
           "| Threshold | Step | Value | Extra alerts | Extra real (key) | Extra genuine (key) | Estimated real (decisions) | Extra hours |",
           "|---|---|---|---|---|---|---|---|"]
    for s in ev["btl"]["steps"]:
        est = "n/a" if s["est_extra_true"] is None else s["est_extra_true"]
        L_.append(f"| {s['label']} | {s['step']} | {s['tested_value']} | {s['extra_alerts']} | {s['extra_true_answer_key']} | "
                  f"{s['extra_genuine_answer_key']} | {est} | {s['extra_analyst_hours']} |")
    L_ += [""] + [f"- **{x['label']}:** {x['action']}. {x['why']}" for x in ev["btl"]["suggestions"]]
    L_ += ["", f"Estimates use: {ev['btl']['estimate_source']}.",
           "", "## 6. AEGIS sign-off (read only)", f"Status: **{ev['aegis']['status']}**. {ev['aegis']['source']}."]
    for it in ev["aegis"]["items"]:
        L_.append(f"- {it['id']}: {it['status']}, needs {', '.join(it['required_roles'])}; fingerprint "
                  f"{'matches' if it['fingerprint_matches'] else 'does NOT match'} the version.")
        L_ += [f"  - {x['role']}: {x['by']}, {x['decision']}, {x['at']}" + (f" ({x['note']})" if x["note"] else "") for x in it["decisions"]]
    L_ += ["", "## 7. Evidence checklist", "", "| Check | Result | Detail |", "|---|---|---|"]
    L_ += [f"| {c['check']} | {c['result']} | {c['detail']} |" for c in ev["checks"]]
    L_ += ["", "## 8. Limits", LIMITS, "",
           f"Evidence SHA-256: `{ev['evidence_sha256']}` · version fingerprints v{ev['from_version']} `{(ev['from_fingerprint'] or '')[:16]}` "
           f"v{ev['to_version']} `{(ev['to_fingerprint'] or '')[:16]}` · tier rules: {ev['tier_rules']}"]
    return "\n".join(L_) + "\n"


CSS = """
@page{size:A4;margin:9mm}
body{font-family:"Segoe UI",Arial,sans-serif;font-size:8pt;color:#14213d;margin:0;line-height:1.25}
.wrap{max-width:192mm;margin:0 auto;padding:3mm 0}
.top{background:#0B1530;color:#EAF0FF;padding:7px 10px;border-radius:6px;display:flex;justify-content:space-between;align-items:flex-end}
.top h1{font-size:12.5pt;margin:0}.top .id{font-size:7.6pt;color:#9FB1DD;text-align:right}
.doc{border:1px solid #c9a227;background:#fff8e1;padding:3px 8px;margin:5px 0;border-radius:4px;font-size:7.8pt}
h2{font-size:9pt;margin:5px 0 2px;color:#0B1530;border-bottom:1px solid #d5dbea;padding-bottom:1px}
table{border-collapse:collapse;width:100%;margin:2px 0}
th,td{border:1px solid #d5dbea;padding:1px 4px;text-align:left;vertical-align:top}
th{background:#eef2fb;font-weight:600}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.badge{display:inline-block;padding:1px 7px;border-radius:9px;font-weight:600;font-size:7.8pt}
.ok{background:#dff6ea;color:#11643a}.gap{background:#fde4e6;color:#8a1525}.info{background:#e7ecfb;color:#2b3f86}
.small{font-size:7.3pt;color:#55607a}
ul{margin:2px 0 2px 16px;padding:0}
@media print{.noprint{display:none}}
"""


def render_html(ev: dict, generated_at: str | None = None) -> str:
    e = html.escape
    g = generated_at or now_utc()

    def tbl(head, rows):
        h = "".join(f"<th>{e(str(x))}</th>" for x in head)
        b = "".join("<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in r) + "</tr>" for r in rows)
        return f"<table><tr>{h}</tr>{b}</table>"
    ready_cls = "ok" if ev["readiness"] == "Evidence complete" else "gap"
    ch = tbl(["Setting", "Segment", "Before", "After", "Direction"],
             [(r["label"], r["segment"], r["before"], r["after"], r["direction"]) for r in ev["changes"]])
    td = ev["test_data"]
    lab = tbl(["Measure", "Before", "After", "Change"], _lab_table(ev))
    rr = ev["lab"]["rerun_after"]
    steps = tbl(["Threshold", "Step", "Value", "Extra alerts", "Real (key)", "Genuine (key)", "Est. real", "Hours"],
                [(s["label"], s["step"], s["tested_value"], s["extra_alerts"], s["extra_true_answer_key"], s["extra_genuine_answer_key"],
                  "n/a" if s["est_extra_true"] is None else s["est_extra_true"], s["extra_analyst_hours"]) for s in ev["btl"]["steps"]])
    sugg = "".join(f"<li><b>{e(x['label'])}:</b> {e(x['action'])}. {e(x['why'])}</li>" for x in ev["btl"]["suggestions"])
    d = ev["decisions"]
    dec = tbl(["Item", "Value"], _decision_table(ev))
    reasons = ""
    if d["removed_fp_reasons"]:
        reasons += "<div>Removed false positives were closed as: " + e("; ".join(f"{r['reason']} ({r['alerts']})" for r in d["removed_fp_reasons"])) + ".</div>"
    if d["lost_tp_reasons"]:
        reasons += "<div>Lost true positives were confirmed as: " + e("; ".join(f"{r['reason']} ({r['alerts']})" for r in d["lost_tp_reasons"])) + ".</div>"
    reviewers = e(", ".join(d["reviewers"]) if d["reviewers"] else "none named") + ("" if d["include_simulated"] else " (simulated decisions left out)")
    a = ev["aegis"]
    aeg_rows = []
    for it in a["items"]:
        sig = "; ".join(f"{x['role']}: {x['by']}, {x['decision']}, {x['at']}" + (f" ({x['note']})" if x["note"] else "") for x in it["decisions"]) or "no signature yet"
        aeg_rows.append((it["id"], it["status"], ", ".join(it["required_roles"]), sig, "yes" if it["fingerprint_matches"] else "NO"))
    aeg = tbl(["AEGIS item", "Status", "Needs", "Signatures", "Fingerprint matches"], aeg_rows) if aeg_rows else ""
    checks = "".join(f"<tr><td>{e(c['check'])}</td><td><span class='badge {'ok' if c['result'] == 'pass' else c['result']}'>"
                     f"{e(c['result'])}</span></td><td>{e(c['detail'])}</td></tr>" for c in ev["checks"])
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{e(ev['memo_id'])}</title><style>{CSS}</style></head>
<body><div class="wrap">
<div class="top"><div><h1>Tuning memo · {e(ev['scenario_id'])} {e(ev['scenario_name'])} · v{ev['from_version']} to v{ev['to_version']}</h1>
<div class="small" style="color:#9FB1DD">ARGUS Scenario lab · synthetic data only</div></div>
<div class="id">{e(ev['memo_id'])}<br>generated {e(g)}</div></div>
<div class="doc">{e(DOC_ONLY)}</div>
<h2>1. Summary <span class="badge {ready_cls}">{e(ev['readiness'])}</span></h2><div>{e(ev['summary'])}</div>
<h2>2. What changed</h2><div class="small">Saved {e(str(ev['saved_at']))} by {e(str(ev['author']))} · version status {e(str(ev['version_status']))} · reason: {e(str(ev['reason']))}</div>{ch}
<div class="small">Logic after: {e(ev['logic_after'])}</div>
<div class="grid"><div>
<h2>3. Scenario lab result, same test data</h2>{lab}
<div class="small">Data: {td['n_genuine']} genuine, {td['mules_per_typology']} mules and {td['lookalikes_per_typology']} look-alikes per typology, {e(str(td['difficulty']))}, seed {td['seed']} (key {e(ev['dataset_key'][:8])}). Re-run check: {e('reproduces the saved result' if rr['matches'] else '; '.join(rr['differences']))}.</div>
</div><div>
<h2>4. Investigator decisions</h2>{dec}<div class="small">{reasons}Reviewers: {reviewers}.</div>
</div></div>
<h2>5. Below the line</h2><div class="small">Band with every threshold at 70%: before {ev['lab']['before']['band_accounts']} accounts ({ev['lab']['before']['band_mules']} mules), after {ev['lab']['after']['band_accounts']} accounts ({ev['lab']['after']['band_mules']} mules). One threshold at a time, for {e(ev['btl']['scope'])}. Estimates use {e(ev['btl']['estimate_source'])}.</div>
{steps}<ul>{sugg}</ul>
<h2>6. AEGIS sign-off (read only)</h2><div>Status: <b>{e(a['status'])}</b>. <span class="small">{e(a['source'])}.</span></div>{aeg}
<h2>7. Evidence checklist</h2><table><tr><th>Check</th><th>Result</th><th>Detail</th></tr>{checks}</table>
<h2>8. Limits</h2><div class="small">{e(LIMITS)}</div>
<div class="small" style="margin-top:5px">Evidence SHA-256 {e(ev['evidence_sha256'])} · fingerprints v{ev['from_version']} {e((ev['from_fingerprint'] or '')[:16])}, v{ev['to_version']} {e((ev['to_fingerprint'] or '')[:16])} · {e(ev['tier_rules'])}</div>
</div></body></html>"""


# ------------------------------------------------------------------ the pack
INDEX_COLS = ["memo_id", "scenario_id", "from_version", "to_version", "changes", "aegis_status", "readiness", "evidence_sha256"]


def _index_rows(evs):
    return [dict(memo_id=ev["memo_id"], scenario_id=ev["scenario_id"], from_version=ev["from_version"], to_version=ev["to_version"],
                 changes="; ".join(f"{r['label']} [{r['segment']}]: {r['before']} -> {r['after']}" for r in ev["changes"]),
                 aegis_status=ev["aegis"]["status"], readiness=ev["readiness"], evidence_sha256=ev["evidence_sha256"]) for ev in evs]


def _index_html(evs, g):
    e = html.escape
    rows = "".join(f"<tr><td><a href='memos/{e(r['memo_id'])}.html'>{e(r['memo_id'])}</a></td><td>{e(r['scenario_id'])}</td>"
                   f"<td>v{r['from_version']} to v{r['to_version']}</td><td>{e(r['changes'])}</td><td>{e(r['aegis_status'])}</td>"
                   f"<td>{e(r['readiness'])}</td></tr>" for r in _index_rows(evs))
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Tuning memo pack</title><style>{CSS}</style></head><body><div class='wrap'>"
            f"<div class='top'><div><h1>ARGUS tuning memo pack</h1><div class='small' style='color:#9FB1DD'>{len(evs)} memo(s) · generated {e(g)}</div></div></div>"
            f"<div class='doc'>{e(DOC_ONLY)}</div><table><tr><th>Memo</th><th>Scenario</th><th>Change</th><th>What changed</th>"
            f"<th>AEGIS</th><th>Readiness</th></tr>{rows}</table><h2>Limits</h2><div class='small'>{e(LIMITS)}</div>"
            "<div class='small'>MANIFEST.sha256 lists a SHA-256 fingerprint of every file in this pack.</div></div></body></html>")


README = """ARGUS tuning memo pack (synthetic data only)

One memo per saved Scenario lab version whose settings differ from the version before it.
Open index.html, then any memo. To make a PDF: open the memo in a browser, press Ctrl+P, choose Save as PDF.

Each memo is a DOCUMENT ONLY. It records evidence and does not approve, file or change anything.
Approval is the owner and reviewer sign-off in AEGIS, which the memo shows read-only.

evidence/<memo id>.json holds every figure on the page. The memo ID ends with the first 8 characters of the
evidence SHA-256, so the same evidence always gives the same ID. MANIFEST.sha256 fingerprints every file.
"""


def build_pack(sid: str | None = None, out_dir=None, *, include_simulated: bool = True, versions_path=None, disp_path=None,
               lab_factory=None, minutes_per_alert: float = 30) -> dict:
    """Write the pack folder and its zip. Returns dict(folder, zip, memos=[evidence dicts])."""
    g = now_utc()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = Path(out_dir or os.environ.get("SCENARIO_LAB_MEMO_PACKS") or PACKS)
    folder = base / f"tuning_memo_pack_{stamp}"
    n = 1
    while folder.exists():
        n += 1
        folder = base / f"tuning_memo_pack_{stamp}_{n}"
    (folder / "memos").mkdir(parents=True)
    (folder / "evidence").mkdir()
    evs = []
    for older, newer in changes(sid, versions_path):
        ev = gather(older["scenario_id"], older, newer, disp_path=disp_path, include_simulated=include_simulated,
                    lab_factory=lab_factory, minutes_per_alert=minutes_per_alert, versions_path=versions_path)
        evs.append(ev)
        (folder / "memos" / f"{ev['memo_id']}.html").write_text(render_html(ev, g), encoding="utf-8")
        (folder / "memos" / f"{ev['memo_id']}.md").write_text(render_markdown(ev, g), encoding="utf-8")
        (folder / "evidence" / f"{ev['memo_id']}.json").write_text(json.dumps(ev, indent=1, ensure_ascii=False), encoding="utf-8")
    (folder / "index.html").write_text(_index_html(evs, g), encoding="utf-8")
    with open(folder / "index.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=INDEX_COLS)
        wr.writeheader()
        wr.writerows(_index_rows(evs))
    (folder / "README.txt").write_text(README, encoding="utf-8")
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    manifest = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(folder).as_posix()}\n" for p in files)
    (folder / "MANIFEST.sha256").write_text(manifest, encoding="utf-8")
    zpath = folder.with_suffix(".zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                z.write(p, f"{folder.name}/{p.relative_to(folder).as_posix()}")
    return dict(folder=folder, zip=zpath, memos=evs, generated_at=g)


def verify_pack(folder) -> list[str]:
    """Files in a pack whose content no longer matches MANIFEST.sha256 (empty list = intact)."""
    folder = Path(folder)
    bad = []
    for line in (folder / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, rel = line.split("  ", 1)
        p = folder / rel
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            bad.append(rel)
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the ARGUS tuning memo pack (synthetic data only, document only).")
    ap.add_argument("--scenario", help="only this scenario, e.g. S1")
    ap.add_argument("--real-only", action="store_true", help="leave out decisions made by the simulated investigator")
    ap.add_argument("--out", help="folder for the pack (default: memo_packs beside this file)")
    a = ap.parse_args(argv)
    res = build_pack(a.scenario, a.out, include_simulated=not a.real_only)
    if not res["memos"]:
        print("No threshold changes found: save at least two different versions of a scenario in the Scenario lab.")
    for ev in res["memos"]:
        print(f"{ev['memo_id']}  {ev['aegis']['status']}  {ev['readiness']}")
    print(f"Pack: {res['zip']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
