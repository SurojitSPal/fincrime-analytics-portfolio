"""Governance pack: one readable document per system, built from the approval
queue. It says DRAFT on every page until every core item is approved by the
named roles, and lists every open incident."""
from __future__ import annotations

import html
import os
from datetime import datetime, timezone

from .workspace import Workspace

CORE = [("register_entry", "AI register entry"), ("classification", "Risk classification"),
        ("model_card", "Model card and impact assessment"), ("monitoring_report", "Monitoring report (NEMESIS v2)"),
        ("baseline", "Approved baseline")]


def _who(item):
    if not item["decisions"]:
        return "not yet decided"
    return "; ".join(f"{d['decision']} by {d['decided_by']} as {d['role']} on {d['ts'][:10]}" for d in item["decisions"])


def build_pack(ws: Workspace, system: str) -> dict:
    prof = ws.profile(system)
    items = {k: ws.queue.latest(k, system) for k, _ in CORE}
    approved = all(i and i["status"] == "approved" for i in items.values())
    status = "APPROVED" if approved else "DRAFT: not approved"
    incidents = ws.queue.list(status="pending", kind="incident", subject=system)
    reval = ws.queue.list(status="pending", kind="revalidation_request", subject=system)
    audit = ws.audit.verify()
    kb = {r["id"]: r for r in ws.knowledge["rules"]}
    L = [f"# AEGIS governance pack: {prof['name']}", "",
         f"**Status: {status}**  ", f"Built {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}. "
         f"Owner: {prof['owner']}. Audit trail: {'unbroken' if audit['ok'] else 'BROKEN'} ({audit['entries']} entries).", "",
         "Designed by Surojit S Pal; built by Claude to his specification. Fictional data only. "
         "Study and portfolio tool, not legal advice.", ""]
    L += ["## Sign-off", "", "| Item | Status | Decisions |", "|---|---|---|"]
    for k, label in CORE:
        i = items[k]
        L.append(f"| {label} | {i['status'] if i else 'missing'} | {_who(i) if i else '-'} |")
    L.append("")
    if incidents or reval:
        L += ["## Open incidents and requests", ""]
        for i in incidents + reval:
            L.append(f"- **{i['id']}** {i['title']}")
        L.append("")
    reg = items["register_entry"]
    if reg:
        p = reg["payload"]
        L += ["## 1. AI register entry", "", f"- Purpose: {p['purpose']}", f"- Decision role: {p['decision_role']}",
              f"- Learned model: {'yes' if p['uses_learned_model'] else 'no'}; generative AI: {'yes' if p['uses_genai'] else 'no'}",
              f"- Components: {len(p['components'])}", f"- Summary: {p['summary']}", ""]
        for m in p["profile_mismatches"]:
            L.append(f"- Mismatch: {m}")
    cl = items["classification"]
    if cl:
        p = cl["payload"]
        L += ["", "## 2. Risk classification", "", f"**{p['summary']}**", "", "| Question | Answer | Source |", "|---|---|---|"]
        for f in p["findings"]:
            r = kb.get(f["ref_id"], {})
            L.append(f"| {f['question']} | {f['answer']} | {r.get('ref', f['ref_id'])} ({f['verified']}) |")
        L += ["", f"RBI FREE-AI materiality (internal rating): **{p['rbi_materiality']}**. {p['materiality_reason']}", "",
              "Obligations that apply:", ""]
        for o in p["obligations"]:
            r = kb.get(o, {})
            L.append(f"- {r.get('framework', '')} {r.get('ref', o)}: {r.get('summary', '')} [{r.get('verified', '?')}] {r.get('source_url', '')}")
        if p["inferred_points"]:
            L += ["", "Inferred, not read on the primary source: " + "; ".join(p["inferred_points"])]
    mc = items["model_card"]
    if mc:
        p = mc["payload"]
        L += ["", "## 3. Model card and impact assessment", "", f"- Model: {p['model_kind']}",
              f"- Intended use: {p['intended_use']}", f"- Not for: {'; '.join(p['not_intended_for'])}",
              f"- Validation data: {p['validation_data']}", "", "| Test | Measure | Value | Pass mark | Result |", "|---|---|---|---|---|"]
        for m in p["performance"]:
            L.append(f"| {m['test']} | {m['name']} | {m['value']}% | {m['pass_mark'] if m['pass_mark'] is not None else '-'} | {m['result']} |")
        L += ["", "Signals (weight, direction):", ""] + [f"- {s['name']}: {s['weight']} ({s['direction']})" for s in p["signals"]]
        L += ["", "Banned inputs:", ""] + [f"- {e['item']}: {e['reason']}" for e in p["excluded"]]
        L += ["", "Limitations:", ""] + [f"- {x}" for x in p["limitations"]]
        L += ["", "Human oversight:", ""] + [f"- {x}" for x in p["human_oversight"]]
        L += ["", "| Impact risk | Who | Mitigation |", "|---|---|---|"] + \
            [f"| {r['risk']} | {r['who']} | {r['mitigation']} |" for r in p["impact_risks"]]
    mo = items["monitoring_report"]
    if mo:
        p = mo["payload"]
        L += ["", "## 4. Monitoring (NEMESIS v2)", "", f"{p['summary']}", "", "| Test | Status | Detail |", "|---|---|---|"]
        L += [f"| {t['id']} {t['name']} | {t['status']} | {t['detail']} |" for t in p["tests"]]
    ba = items["baseline"]
    if ba:
        L += ["", "## 5. Change control", "", f"Baseline: {ba['payload']['files']} files fingerprinted ({ba['status']}). "
              "Any change to model code, model files, thresholds or prompts needs re-validation by owner and reviewer."]
    md = "\n".join(L) + "\n"
    out = os.path.join(ws.home, "packs")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    md_path = os.path.join(out, f"aegis_pack_{system}_{stamp}.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(md)
    html_path = md_path[:-3] + ".html"
    with open(html_path, "w", encoding="utf-8") as fh:
        fh.write(_html(md, status))
    ws.audit.append("aegis", "pack_built", {"system": system, "status": status, "md": os.path.basename(md_path)})
    return {"status": status, "markdown": md_path, "html": html_path}


def _html(md: str, status: str) -> str:
    body, in_table = [], False
    for line in md.splitlines():
        e = html.escape(line)
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if set("".join(cells)) <= set("-: "):
                continue
            tag = "th" if not in_table else "td"
            if not in_table:
                body.append("<table>")
                in_table = True
            body.append("<tr>" + "".join(f"<{tag}>{html.escape(c)}</{tag}>" for c in cells) + "</tr>")
            continue
        if in_table:
            body.append("</table>")
            in_table = False
        if line.startswith("## "):
            body.append(f"<h2>{html.escape(line[3:])}</h2>")
        elif line.startswith("# "):
            body.append(f"<h1>{html.escape(line[2:])}</h1>")
        elif line.startswith("- "):
            body.append(f"<li>{html.escape(line[2:])}</li>")
        elif line.strip():
            body.append(f"<p>{e.replace('**', '')}</p>")
    if in_table:
        body.append("</table>")
    mark = "" if status == "APPROVED" else '<div class="draft">DRAFT: NOT APPROVED</div>'
    return ("<!doctype html><html><head><meta charset='utf-8'><title>AEGIS governance pack</title><style>"
            "body{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#1f2933}"
            "table{border-collapse:collapse;width:100%;margin:1rem 0}td,th{border:1px solid #cbd2d9;padding:.35rem .5rem;"
            "font-size:.9rem;text-align:left;vertical-align:top}th{background:#f0f4f8}"
            ".draft{position:fixed;top:.5rem;right:.5rem;background:#b42318;color:#fff;padding:.3rem .7rem;font-weight:600}"
            "</style></head><body>" + mark + "\n".join(body) + "</body></html>")
