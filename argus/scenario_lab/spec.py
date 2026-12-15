"""Scenario specification for a governance pack.

One document per tested scenario: purpose, typology and red flags, data
needed, population, logic in plain words and as a condition table, thresholds
(with segment overrides), test design, results, THEMIS tier, below-the-line
evidence, threshold sweep, known limits, version history and an empty sign-off
block. Exported as Markdown, as a printable web page (print to PDF from the
browser) and as Word when python-docx is on the PC.

Every figure comes from the synthetic test run. The document says so on the
first page, so it can never be mistaken for a production validation.
"""
from __future__ import annotations

import html
import io

import pandas as pd

import rules as R
from typologies import TYPOLOGIES

FIELDS = {
    "S1": "credits (time, amount, sender), debits by channel (card ATM, cardless UPI-ATM), customer segment",
    "S2": "credits (time, amount, sender type), digital debits with payee and first-payment date, segment",
    "S3": "full transaction history incl. last activity date, credits, debits, segment",
    "S4": "cash deposits with amount, time and branch, segment",
    "S5": "credits with sender, debits with payee category (crypto exchange / P2P seller), segment",
    "S6": "account opening date, declared monthly income, credits, debits with payee type (own account or not)",
    "S7": "credits with payer category (gaming / payment collector), digital debits to individuals, segment",
    "S8": "device ID on digital debits or logins, credits from individuals, digital debits, segment",
}
LIMITS_COMMON = [
    "Tested on synthetic data built to contain the typology; real behaviour is messier and real look-alikes differ.",
    "Answer key is exact here; in production, 'true positive' depends on investigation outcomes (alert-to-STR).",
    "Thresholds were tuned on the same synthetic population; re-test on fresh seeds (stability check) before relying on them.",
    "Time-to-detect assumes a daily batch run that sees each window once it closes.",
]
LIMITS = {
    "S1": ["Merchants need their own bar: everyday takings look like fan-in plus cash-out."],
    "S2": ["'New payee' means first paid in the last 7 days; mules re-using old payees escape it."],
    "S3": ["Accounts dormant for less than the minimum silence are invisible to this rule (see below-the-line)."],
    "S4": ["Deposits below the band (well under the reference amount) or spread over more days are not seen."],
    "S5": ["Payee category must be known; transfers routed through an intermediate personal account are missed."],
    "S6": ["Older rented accounts (above the age limit) are not seen; pair with S3 and S8."],
    "S7": ["Depends on a reliable list of gaming and payment-collector counterparties."],
    "S8": ["Device sharing is measured over the whole test period, so in production it needs the device history available at run time."],
}


def _fmt(v):
    if isinstance(v, float) and 0 < v <= 1.5:
        return f"{v:.0%}" if v <= 1 else f"{v:.2f}"
    if isinstance(v, (int, float)):
        return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:g}"
    return str(v)


def build(sid: str, setting: dict, summary: dict, data: dict, sweep: pd.DataFrame | None, btl: pd.DataFrame | None,
          segview: pd.DataFrame | None, history: list[dict], version: int | None, themis_source: str,
          aegis_status: str | None, missed: pd.DataFrame | None = None) -> list[tuple]:
    """Document as a list of blocks: ("h1"|"h2"|"p"|"bullets"|"table", content)."""
    rule = R.RULES[sid]
    B = []
    B.append(("h1", f"Scenario specification: {sid} {rule['name']}"))
    B.append(("p", f"Version {version if version else 'unsaved'} · Status: {'see version history' if version else 'Draft (not saved)'} · "
                   f"AEGIS sign-off: {aegis_status or 'not submitted'}"))
    B.append(("p", "TEST EVIDENCE ON SYNTHETIC DATA ONLY. Built in the ARGUS Scenario lab, a portfolio sandbox. "
                   "No real customer, bank or case data was used. Not a production validation."))
    B.append(("h2", "1. Purpose and typology"))
    for t in rule["targets"]:
        ty = TYPOLOGIES[t]
        B.append(("p", f"{t} {ty['name']}: {ty['story']}"))
        B.append(("bullets", [f"Red flag: {x}" for x in ty["red_flags"]] + [f"Innocent look-alike: {ty['lookalike']}",
                                                                           f"Public source: {ty['source']}"]))
    B.append(("h2", "2. Data needed"))
    B.append(("p", FIELDS[sid]))
    B.append(("h2", "3. Population"))
    B.append(("p", "Segments in scope: " + ", ".join(setting["population"])))
    B.append(("h2", "4. Logic"))
    B.append(("p", R.logic_text(sid, setting)))
    rows = [[m, "at least" if op == ">=" else "at most", words, _fmt(setting["params"][p])] for m, op, p, words, _ in rule["conditions"]]
    B.append(("table", (["Measure", "Test", "Meaning", "Threshold"], rows)))
    B.append(("p", "An account alerts when one window passes every condition. One alert per account per test period."))
    B.append(("h2", "5. Parameters"))
    prow = []
    for p, v in setting["params"].items():
        m = setting["meta"].get(p, {})
        prow.append([m.get("label", p), _fmt(v), m.get("unit", ""), m.get("kind", "")])
        for seg, sv in setting["overrides"].get(p, {}).items():
            prow.append([f"  {m.get('label', p)} [{seg}]", _fmt(sv), m.get("unit", ""), "segment override"])
    B.append(("table", (["Parameter", "Value", "Unit", "Kind"], prow)))
    B.append(("h2", "6. Test design"))
    B.append(("bullets", [f"Synthetic population: {data.get('n_genuine')} genuine customers, {data.get('lookalikes_per_typology')} look-alikes "
                          f"and {data.get('mules_per_typology')} planted mules per typology", f"Difficulty: {data.get('difficulty')} "
                          "(share of planted mules that try to stay under thresholds)", f"Seed: {data.get('seed')} (re-running with the same "
                          "settings and seed gives the same data)", f"Test period: {data.get('period_days')} days from {data.get('period_start')} (fictional)"]))
    B.append(("h2", "7. Results"))
    s = summary
    res = [["Alerts", s["n_alerts"]], ["Planted mules aimed at", s["n_aimed"]], ["Caught", s["n_caught"]], ["Missed", s["n_missed"]],
           ["Also caught (other typologies)", s["n_also"]], ["Wrongly flagged (genuine)", s["n_wrong"]],
           ["   of which look-alikes", s["n_wrong_lookalike"]], ["Precision (THEMIS yield)", f"{s['precision']:.0%}"],
           ["Recall (THEMIS capture)", f"{s['recall']:.0%}"], ["Below-the-line exposure", f"{s['btl_pct']}%" if s["btl_pct"] is not None else "n/a"],
           ["THEMIS tier", s["tier"]], ["Alerts per real mule found", f"{s['alerts_per_true_hit']:.2f}" if s["alerts_per_true_hit"] else "n/a"],
           ["Median hours from first mule activity to alert (latest)", f"{s['median_hours_to_detect']:.0f}" if s["median_hours_to_detect"] is not None else "n/a"]]
    B.append(("table", (["Measure", "Value"], [[a, str(b)] for a, b in res])))
    B.append(("p", f"Tier rules: {themis_source}."))
    if missed is not None and len(missed):
        B.append(("h2", "8. Why planted mules were missed"))
        B.append(("table", (["Account", "Typology", "Evasive", "Reason"],
                            [[r.account_id, r.typology, "yes" if r.evasive else "no", r.why_missed] for r in missed.itertuples()][:25])))
    if segview is not None:
        B.append(("h2", "9. By customer segment"))
        B.append(("table", (list(segview.columns), [[str(x) for x in r] for r in segview.itertuples(index=False)])))
    if btl is not None:
        B.append(("h2", "10. Below-the-line test"))
        B.append(("p", "Every threshold loosened step by step; the extra alerts show what the current setting leaves on the table."))
        B.append(("table", (list(btl.columns), [[str(x) for x in r] for r in btl.itertuples(index=False)])))
    if sweep is not None and len(sweep):
        B.append(("h2", "11. Threshold sweep"))
        cols = ["value", "alerts", "caught", "missed", "wrongly_flagged", "precision", "recall", "tier"]
        B.append(("table", (cols, [[_fmt(r[c]) if c in ("precision", "recall") else str(r[c]) for c in cols] for _, r in sweep.iterrows()])))
    B.append(("h2", "12. Known limits"))
    B.append(("bullets", LIMITS.get(sid, []) + LIMITS_COMMON))
    B.append(("h2", "13. Version history"))
    if history:
        B.append(("table", (["Version", "Saved", "By", "Status", "Reason", "Changes"],
                            [[str(v["version"]), v["saved_at"][:16], v["author"], v["status"], v["reason"], "; ".join(v["changes"]) or "first version"]
                             for v in history])))
    else:
        B.append(("p", "No saved versions yet."))
    B.append(("h2", "14. Sign-off"))
    B.append(("p", "To be completed through the governance process (AEGIS owner and reviewer). Left blank on purpose."))
    B.append(("table", (["Role", "Name", "Decision", "Date"], [["Scenario owner", "", "", ""], ["Independent reviewer", "", "", ""]])))
    return B


def to_markdown(blocks) -> str:
    out = []
    for kind, c in blocks:
        if kind == "h1":
            out.append(f"# {c}\n")
        elif kind == "h2":
            out.append(f"\n## {c}\n")
        elif kind == "p":
            out.append(f"{c}\n")
        elif kind == "bullets":
            out += [f"- {x}" for x in c] + [""]
        elif kind == "table":
            head, rows = c
            out.append("| " + " | ".join(map(str, head)) + " |")
            out.append("|" + "---|" * len(head))
            out += ["| " + " | ".join(str(x).replace("|", "/") for x in r) + " |" for r in rows]
            out.append("")
    return "\n".join(out)


def to_html(blocks) -> str:
    e = html.escape
    body = []
    for kind, c in blocks:
        if kind == "h1":
            body.append(f"<h1>{e(c)}</h1>")
        elif kind == "h2":
            body.append(f"<h2>{e(c)}</h2>")
        elif kind == "p":
            cls = ' class="warn"' if c.startswith("TEST EVIDENCE") else ""
            body.append(f"<p{cls}>{e(c)}</p>")
        elif kind == "bullets":
            body.append("<ul>" + "".join(f"<li>{e(x)}</li>" for x in c) + "</ul>")
        elif kind == "table":
            head, rows = c
            body.append("<table><tr>" + "".join(f"<th>{e(str(h))}</th>" for h in head) + "</tr>" +
                        "".join("<tr>" + "".join(f"<td>{e(str(x))}</td>" for x in r) + "</tr>" for r in rows) + "</table>")
    css = ("body{font-family:Segoe UI,Arial,sans-serif;max-width:900px;margin:30px auto;color:#1a2238;font-size:13px}"
           "h1{color:#1D3A9C;font-size:22px}h2{color:#1D3A9C;font-size:16px;border-bottom:2px solid #2F6BFF;padding-bottom:3px;margin-top:22px}"
           "table{border-collapse:collapse;width:100%;margin:6px 0}th,td{border:1px solid #c9d3ee;padding:4px 6px;text-align:left;vertical-align:top}"
           "th{background:#eaf0ff}.warn{background:#fff4d6;border-left:4px solid #e0a800;padding:6px 10px}"
           "@media print{body{margin:10mm}}")
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Scenario specification</title><style>{css}</style></head><body>{''.join(body)}</body></html>"


def to_docx(blocks) -> bytes | None:
    try:
        import docx  # python-docx, optional
    except ImportError:
        return None
    d = docx.Document()
    for kind, c in blocks:
        if kind == "h1":
            d.add_heading(c, 0)
        elif kind == "h2":
            d.add_heading(c, 1)
        elif kind == "p":
            d.add_paragraph(c)
        elif kind == "bullets":
            for x in c:
                d.add_paragraph(x, style="List Bullet")
        elif kind == "table":
            head, rows = c
            t = d.add_table(rows=1, cols=len(head))
            t.style = "Table Grid"
            for i, h in enumerate(head):
                t.rows[0].cells[i].text = str(h)
            for r in rows:
                cells = t.add_row().cells
                for i, x in enumerate(r):
                    cells[i].text = str(x)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def change_record(sid, setting, summary, data, version_entry, themis_source) -> dict:
    """The payload sent to AEGIS: what changed, why, and the test evidence."""
    v = version_entry or {}
    return dict(scenario_id=sid, scenario_name=R.RULES[sid]["name"], version=v.get("version"), fingerprint=v.get("fingerprint"),
                reason=v.get("reason"), author=v.get("author"), changes=v.get("changes", []),
                targets=R.RULES[sid]["targets"], logic=R.logic_text(sid, setting),
                settings={"params": setting["params"], "overrides": setting["overrides"], "population": setting["population"]},
                test_data=data, results=summary, tier_rules=themis_source,
                evidence_note="Synthetic data only. Portfolio sandbox. Not a production validation.",
                decision_needed="Owner and reviewer: accept this scenario version as tested, or reject with a reason.")
