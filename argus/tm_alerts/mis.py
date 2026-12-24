"""The MIS report: one click turns the dashboard's numbers into a written report.

Two ways to write the summary:
  1. Offline writer (default, always works): plain rules turn the numbers into sentences, the same
     facts in the same order every time. No AI, no internet, nothing leaves the computer.
  2. Claude Code on the laptop (optional): the app saves a facts file with counts and totals only.
     Account numbers are replaced by "Account A", "Account B"; alert ids are left out. Claude Code
     reads that file (see CLAUDE.md) and writes a summary, which the next report includes, marked as
     AI-written. The numbers in the report always come from the app, never from the AI.

Outputs in tm_alerts/reports/: an HTML report (open it and print to PDF), a Word report when
python-docx is installed, and an Excel annex with the full tables.
"""
from __future__ import annotations

import html
import io
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

import analytics as A
import store
from scenarios import _rs

AI_FACTS = "mis_facts_for_ai.json"
AI_SUMMARY = "mis_ai_summary.md"


def build_facts(df: pd.DataFrame, s: dict, start=None, end=None, top: int = 10) -> dict:
    k = A.kpis(df)
    rank = A.scenario_ranking(df, s["burst_hours"], s["normal_times"], s["normal_min"], start, end)
    b_sc = A.bursts(df, "scenario", s["burst_hours"], s["burst_count"])
    b_ac = A.bursts(df, "account", s["burst_hours"], s["burst_count"])
    hv = A.high_value(df, s["value_hours"], s["value_amount"])
    status = df.status.value_counts().to_dict()
    return {
        "period": {"from": str(pd.Timestamp(start or k["from"]).date()), "to": str(pd.Timestamp(end or k["to"]).date())},
        "settings": dict(s), "kpis": {kk: (None if v is None else (str(v) if isinstance(v, pd.Timestamp) else v))
                                      for kk, v in k.items()},
        "status": {kk: int(v) for kk, v in status.items()},
        "ageing": A.ageing(df).set_index("age").open_alerts.to_dict(),
        "top_scenarios": rank.head(top)[["rank", "scenario_name", "alerts", "accounts", "peak_window", "times_usual",
                                         "above_normal", "description"]].to_dict("records"),
        "above_normal": rank[rank.above_normal][["scenario_name", "peak_window", "times_usual", "peak_start"]]
        .head(top).assign(peak_start=lambda x: x.peak_start.astype(str)).to_dict("records"),
        "above_normal_count": int(rank.above_normal.sum()) if not rank.empty else 0,
        "burst_scenarios": b_sc.head(top).assign(window_start=lambda x: x.window_start.astype(str),
                                                 window_end=lambda x: x.window_end.astype(str)).to_dict("records"),
        "burst_scenarios_count": len(b_sc),
        "burst_accounts": b_ac.head(top).assign(window_start=lambda x: x.window_start.astype(str),
                                                window_end=lambda x: x.window_end.astype(str)).to_dict("records"),
        "burst_accounts_count": len(b_ac),
        "high_value": hv.head(top).assign(window_start=lambda x: x.window_start.astype(str),
                                          window_end=lambda x: x.window_end.astype(str)).to_dict("records"),
        "high_value_count": len(hv),
        "made_at": datetime.now().strftime("%d %b %Y %H:%M"),
    }


def _h(n):
    return f"{n:g} hour" + ("" if n == 1 else "s")


def offline_summary(f: dict) -> list[str]:
    """Plain sentences from the facts. Same facts, same words, every time."""
    k, s = f["kpis"], f["settings"]
    out = [f"Between {f['period']['from']} and {f['period']['to']}, {k['alerts']:,} alerts were raised by "
           f"{k['scenarios']} scenarios on {k['accounts']:,} accounts. {k['open']:,} are still open and "
           f"{k['closed']:,} are closed."]
    if k.get("false_positive_rate") is not None:
        out.append(f"Of the closed alerts, {k['false_positive_rate']}% were closed as false positive or not suspicious; "
                   f"{k['str_referred']:,} were referred for STR and {k['escalated']:,} are escalated to L2.")
    if f["top_scenarios"]:
        t = f["top_scenarios"][0]
        out.append(f"{t['scenario_name']} fired the most ({t['alerts']:,} alerts on {t['accounts']:,} accounts): "
                   f"{t['description'].rstrip('.')}.")
    if f["burst_scenarios_count"]:
        b = f["burst_scenarios"][0]
        out.append(f"{f['burst_scenarios_count']} scenario(s) fired {s['burst_count']} or more alerts inside "
                   f"{_h(s['burst_hours'])}. The worst was {b['scenario_name']} with {b['alerts_in_window']:,} alerts on "
                   f"{b['accounts']:,} accounts between {b['window_start'][:16]} and {b['window_end'][11:16]}. "
                   "Many accounts hitting one scenario at once points to a coordinated event, such as a fraud surge, "
                   "and needs a quick look across those accounts together.")
    else:
        out.append(f"No scenario reached {s['burst_count']} alerts inside {_h(s['burst_hours'])}.")
    if f["burst_accounts_count"]:
        b = f["burst_accounts"][0]
        out.append(f"{f['burst_accounts_count']} account(s) drew {s['burst_count']} or more alerts inside "
                   f"{_h(s['burst_hours'])}; the top one drew {b['alerts_in_window']:,} from {b['scenarios']} scenarios. "
                   "These accounts should be reviewed first as possible mule or taken-over accounts.")
    if f["high_value_count"]:
        h = f["high_value"][0]
        out.append(f"{f['high_value_count']} account(s) moved {_rs(s['value_amount'])} or more in alerted transactions "
                   f"inside {_h(s['value_hours'])}; the highest was {_rs(h['amount_in_window'])}. Each transaction is "
                   "counted once even when it fired several scenarios.")
    if f["above_normal_count"]:
        out.append(f"{f['above_normal_count']} scenario(s) ran at least {s['normal_times']:g} times their usual rate in "
                   "their busiest window; their thresholds and the accounts behind the spike are worth checking.")
    old = f["ageing"].get("Over 72 h", 0)
    if old:
        out.append(f"{old:,} open alerts are older than 72 hours and are past a three-day turnaround.")
    return out


# ----------------------------------------------------------------------------- AI (Claude Code) hand-off
def ai_facts(f: dict) -> dict:
    """The facts with account numbers replaced by letters and no alert ids: counts and totals only."""
    names: dict[str, str] = {}

    def mask(a):
        if a not in names:
            i = len(names)
            names[a] = "Account " + (chr(65 + i) if i < 26 else f"{i + 1}")
        return names[a]

    g = json.loads(json.dumps(f, default=str))
    for key in ("burst_accounts", "high_value"):
        for r in g[key]:
            r["entity_id"] = mask(r["entity_id"])
    g["note"] = "Fictional demo data. Counts and totals only; accounts are masked as letters."
    return g


def save_ai_facts(f: dict, reports: Path | None = None) -> Path:
    reports = Path(reports or store.REPORTS)
    reports.mkdir(parents=True, exist_ok=True)
    p = reports / AI_FACTS
    p.write_text(json.dumps(ai_facts(f), indent=2, default=str), encoding="utf-8")
    (reports / AI_SUMMARY).unlink(missing_ok=True)       # an old summary must not ride on new numbers
    store.log("analyst", "mis_facts_for_ai", {"file": p.name})
    return p


def read_ai_summary(reports: Path | None = None) -> str | None:
    reports = Path(reports or store.REPORTS)
    p, fp = reports / AI_SUMMARY, reports / AI_FACTS
    if p.exists() and fp.exists() and p.stat().st_mtime >= fp.stat().st_mtime:
        return p.read_text(encoding="utf-8").strip() or None
    return None


# ----------------------------------------------------------------------------- report files
def _table_html(rows, cols):
    if not rows:
        return "<p><i>None in this period at these settings.</i></p>"
    head = "".join(f"<th>{html.escape(c)}</th>" for c, _ in cols)
    body = ""
    for r in rows:
        body += "<tr>" + "".join(f"<td>{html.escape(fmt(r.get(k)) if fmt else str(r.get(k, '')))}</td>" for _, (k, fmt) in
                                 ((c, kf) for c, kf in cols)) + "</tr>"
    return f"<table><tr>{head}</tr>{body}</table>"


def _cols(kind):
    n = lambda v: f"{int(v):,}" if v is not None and v == v else ""  # noqa: E731
    r = lambda v: _rs(v) if v is not None and v == v else ""  # noqa: E731
    t = lambda v: str(v)[:16]  # noqa: E731
    return {
        "top": [("Rank", ("rank", None)), ("Scenario", ("scenario_name", None)), ("Alerts", ("alerts", n)),
                ("Accounts", ("accounts", n)), ("Busiest window", ("peak_window", n)), ("x usual", ("times_usual", None)),
                ("What it checks", ("description", None))],
        "bsc": [("Scenario", ("scenario_name", None)), ("Alerts in window", ("alerts_in_window", n)),
                ("From", ("window_start", t)), ("To", ("window_end", t)), ("Accounts", ("accounts", n))],
        "bac": [("Account", ("entity_id", None)), ("Alerts in window", ("alerts_in_window", n)),
                ("From", ("window_start", t)), ("To", ("window_end", t)), ("Scenarios", ("scenarios", n))],
        "hv": [("Account", ("entity_id", None)), ("Amount in window", ("amount_in_window", r)),
               ("From", ("window_start", t)), ("To", ("window_end", t)), ("Transactions", ("txns_in_window", n)),
               ("Top scenario", ("top_scenario", None))],
    }[kind]


CSS = """body{font-family:Segoe UI,Arial,sans-serif;max-width:960px;margin:24px auto;color:#1d2433;font-size:14px}
h1{font-size:22px;margin-bottom:2px}h2{font-size:16px;margin-top:26px;border-bottom:1px solid #ccd;padding-bottom:4px}
.tag{color:#666;font-size:12px}table{border-collapse:collapse;width:100%;font-size:12px;margin-top:6px}
td,th{border:1px solid #ccd;padding:4px 6px;text-align:left}th{background:#eef1f7}.kpi{display:inline-block;
margin:4px 14px 4px 0}.kpi b{font-size:18px;display:block}.ai{background:#f6f3ff;border-left:4px solid #7a5cff;padding:8px 12px}
@media print{body{margin:0}}"""


def render_html(f: dict, summary: list[str], ai: str | None = None) -> str:
    k, s = f["kpis"], f["settings"]
    kp = [("Alerts", f"{k['alerts']:,}"), ("Scenarios fired", k["scenarios"]), ("Accounts", f"{k['accounts']:,}"),
          ("Open", f"{k['open']:,}"), ("False positive %", k["false_positive_rate"]), ("STR referred", k["str_referred"])]
    sett = (f"Burst: {s['burst_count']} alerts in {_h(s['burst_hours'])} &middot; High value: {_rs(s['value_amount'])} in "
            f"{_h(s['value_hours'])} &middot; Above normal: {s['normal_times']:g}x usual, at least {s['normal_min']} alerts")
    ai_block = (f"<h2>AI-written summary (Claude Code, from counts and totals only)</h2><div class='ai'>"
                f"{'<br>'.join(html.escape(x) for x in ai.splitlines())}</div>") if ai else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>TM alerts MIS {f['period']['from']} to {f['period']['to']}</title>
<style>{CSS}</style></head><body>
<h1>Transaction monitoring alerts: MIS report</h1>
<div class="tag">Period {f['period']['from']} to {f['period']['to']} &middot; made {f['made_at']} &middot; ARGUS TM alerts (demo) &middot;
<b>Fictional data, not a real bank</b></div>
<p class="tag">{sett}</p>
{''.join(f'<span class="kpi"><b>{v}</b>{n}</span>' for n, v in kp)}
<h2>Summary</h2>{''.join(f'<p>{html.escape(x)}</p>' for x in summary)}
{ai_block}
<h2>Top scenarios</h2>{_table_html(f['top_scenarios'], _cols('top'))}
<h2>Scenario bursts ({s['burst_count']}+ alerts in {_h(s['burst_hours'])})</h2>{_table_html(f['burst_scenarios'], _cols('bsc'))}
<h2>Account bursts</h2>{_table_html(f['burst_accounts'], _cols('bac'))}
<h2>High-value accounts ({_rs(s['value_amount'])}+ in {_h(s['value_hours'])})</h2>{_table_html(f['high_value'], _cols('hv'))}
<h2>Status and ageing</h2>
{_table_html([{'k': a, 'v': b} for a, b in f['status'].items()], [('Status', ('k', None)), ('Alerts', ('v', lambda v: f'{v:,}'))])}
{_table_html([{'k': a, 'v': b} for a, b in f['ageing'].items()], [('Open alerts aged', ('k', None)), ('Alerts', ('v', lambda v: f'{v:,}'))])}
<p class="tag">Numbers come from the app. Amounts count each transaction once. Draft for the analyst's review.</p>
</body></html>"""


def docx_available() -> bool:
    try:
        import docx  # noqa: F401
        return True
    except Exception:
        return False


def render_docx(f: dict, summary: list[str], ai: str | None = None) -> bytes | None:
    if not docx_available():
        return None
    from docx import Document
    from docx.shared import Pt
    d = Document()
    d.styles["Normal"].font.size = Pt(10)
    d.add_heading("Transaction monitoring alerts: MIS report", 1)
    d.add_paragraph(f"Period {f['period']['from']} to {f['period']['to']} · made {f['made_at']} · fictional data, not a real bank")
    s = f["settings"]
    d.add_paragraph(f"Settings: burst {s['burst_count']} alerts in {_h(s['burst_hours'])}; high value {_rs(s['value_amount'])} "
                    f"in {_h(s['value_hours'])}; above normal {s['normal_times']:g}x usual.")
    d.add_heading("Summary", 2)
    for x in summary:
        d.add_paragraph(x)
    if ai:
        d.add_heading("AI-written summary (Claude Code, from counts and totals only)", 2)
        for x in ai.splitlines():
            if x.strip():
                d.add_paragraph(x.strip())
    for title, key, kind in (("Top scenarios", "top_scenarios", "top"), ("Scenario bursts", "burst_scenarios", "bsc"),
                             ("Account bursts", "burst_accounts", "bac"), ("High-value accounts", "high_value", "hv")):
        d.add_heading(title, 2)
        rows, cols = f[key], _cols(kind)
        if not rows:
            d.add_paragraph("None in this period at these settings.")
            continue
        t = d.add_table(rows=1, cols=len(cols))
        t.style = "Light Grid Accent 1"
        for i, (c, _) in enumerate(cols):
            t.rows[0].cells[i].text = c
        for r in rows:
            cells = t.add_row().cells
            for i, (_, (kk, fmt)) in enumerate(cols):
                cells[i].text = fmt(r.get(kk)) if fmt else str(r.get(kk, ""))
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def excel_annex(df: pd.DataFrame, s: dict, start=None, end=None) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        A.scenario_ranking(df, s["burst_hours"], s["normal_times"], s["normal_min"], start, end).to_excel(
            xw, index=False, sheet_name="Scenario ranking")
        A.bursts(df, "scenario", s["burst_hours"], s["burst_count"]).to_excel(xw, index=False, sheet_name="Scenario bursts")
        A.bursts(df, "account", s["burst_hours"], s["burst_count"]).to_excel(xw, index=False, sheet_name="Account bursts")
        A.high_value(df, s["value_hours"], s["value_amount"]).to_excel(xw, index=False, sheet_name="High value")
        A.account_ranking(df).to_excel(xw, index=False, sheet_name="Account ranking")
    return buf.getvalue()


def make(df: pd.DataFrame, s: dict, start=None, end=None, reports: Path | None = None) -> dict:
    """Build the whole report and save it in reports/. Returns the facts, summary and file paths."""
    reports = Path(reports or store.REPORTS)
    reports.mkdir(parents=True, exist_ok=True)
    f = build_facts(df, s, start, end)
    summ = offline_summary(f)
    ai = read_ai_summary(reports)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = {"facts": f, "summary": summ, "ai": ai}
    p = reports / f"TM_alerts_MIS_{stamp}.html"
    p.write_text(render_html(f, summ, ai), encoding="utf-8")
    out["html"] = p
    dx = render_docx(f, summ, ai)
    if dx:
        q = reports / f"TM_alerts_MIS_{stamp}.docx"
        q.write_bytes(dx)
        out["docx"] = q
    x = reports / f"TM_alerts_MIS_{stamp}_annex.xlsx"
    x.write_bytes(excel_annex(df, s, start, end))
    out["xlsx"] = x
    store.log("analyst", "mis_report", {"files": [Path(v).name for k2, v in out.items() if k2 in ("html", "docx", "xlsx")],
                                        "settings": s, "ai_summary_included": bool(ai)})
    return out
