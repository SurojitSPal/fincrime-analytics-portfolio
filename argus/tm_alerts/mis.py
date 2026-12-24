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


def _ts_cols(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    for c in ("window_start", "window_end", "peak_start"):
        if c in d:
            d[c] = d[c].astype(str)
    return d


def checks(s: dict) -> dict:
    """Which checks the analyst has set up (both values typed in)."""
    return {"burst": store.is_set(s, "burst_count", "burst_minutes"),
            "spread": store.is_set(s, "spread_accounts", "spread_minutes"),
            "value": store.is_set(s, "value_amount", "value_minutes"),
            "normal": store.is_set(s, "burst_minutes", "normal_times", "normal_min")}


def settings_line(s: dict) -> str:
    """The values the analyst entered, in words. A check with a value missing says 'not set'."""
    def mins(m):
        return f"{m:g} minutes ({m / 60:g} h)"
    c = checks(s)
    parts = [f"Burst: {s['burst_count']} alerts in {mins(s['burst_minutes'])}" if c["burst"] else "Burst: not set",
             f"Account spread: {s['spread_accounts']} accounts in {mins(s['spread_minutes'])}" if c["spread"] else "Account spread: not set",
             f"High value: {_rs(s['value_amount'])} in {mins(s['value_minutes'])}" if c["value"] else "High value: not set",
             f"Above normal: {s['normal_times']:g}x usual, at least {s['normal_min']} alerts" if c["normal"] else "Above normal: not set"]
    return " · ".join(parts)


def build_facts(df: pd.DataFrame, s: dict, start=None, end=None, top: int = 10) -> dict:
    k = A.kpis(df)
    c = checks(s)
    bh, sh, vh = store.hours(s, "burst_minutes"), store.hours(s, "spread_minutes"), store.hours(s, "value_minutes")
    rank = A.scenario_ranking(df, bh, s.get("normal_times"), s.get("normal_min"), start, end)
    empty = pd.DataFrame()
    b_sc = A.bursts(df, "scenario", bh, s["burst_count"]) if c["burst"] else empty
    b_ac = A.bursts(df, "account", bh, s["burst_count"]) if c["burst"] else empty
    sp = A.account_spread(df, sh, s["spread_accounts"]) if c["spread"] else empty
    hv = A.high_value(df, vh, s["value_amount"]) if c["value"] else empty
    an = rank[rank.above_normal == True] if c["normal"] else empty  # noqa: E712
    cols = ["rank", "scenario_name", "alerts", "accounts", "description"] + (["peak_window", "times_usual"] if bh else [])
    return {
        "period": {"from": str(pd.Timestamp(start or k["from"]).date()),
                   "to": str((pd.Timestamp(end) - pd.Timedelta(days=1)).date()) if end is not None else str(pd.Timestamp(k["to"]).date())},
        "settings": dict(s), "checks": c, "settings_line": settings_line(s),
        "kpis": {kk: (None if v is None else (str(v) if isinstance(v, pd.Timestamp) else v)) for kk, v in k.items()},
        "status": {kk: int(v) for kk, v in df.status.value_counts().items()},
        "ageing": A.ageing(df).set_index("age").open_alerts.to_dict(),
        "top_scenarios": rank.head(top)[cols].to_dict("records"),
        "above_normal": _ts_cols(an.head(top)[["scenario_name", "peak_window", "times_usual", "peak_start"]]).to_dict("records") if c["normal"] else [],
        "above_normal_count": len(an),
        "burst_scenarios": _ts_cols(b_sc.head(top)).to_dict("records"), "burst_scenarios_count": len(b_sc),
        "burst_accounts": _ts_cols(b_ac.head(top)).to_dict("records"), "burst_accounts_count": len(b_ac),
        "spread": _ts_cols(sp.head(top)).to_dict("records"), "spread_count": len(sp),
        "high_value": _ts_cols(hv.head(top)).to_dict("records"), "high_value_count": len(hv),
        "made_at": datetime.now().strftime("%d %b %Y %H:%M"),
    }


def _m(minutes):
    return f"{minutes:g} minutes"


def offline_summary(f: dict) -> list[str]:
    """Plain sentences from the facts. Same facts, same words, every time."""
    k, s, c = f["kpis"], f["settings"], f["checks"]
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
    if not c["burst"]:
        out.append("Burst check not run: no alert count and minutes were entered.")
    elif f["burst_scenarios_count"]:
        b = f["burst_scenarios"][0]
        out.append(f"{f['burst_scenarios_count']} scenario(s) fired {s['burst_count']} or more alerts inside "
                   f"{_m(s['burst_minutes'])}. The worst was {b['scenario_name']} with {b['alerts_in_window']:,} alerts on "
                   f"{b['accounts']:,} accounts between {b['window_start'][:16]} and {b['window_end'][11:16]}.")
    else:
        out.append(f"No scenario reached {s['burst_count']} alerts inside {_m(s['burst_minutes'])}.")
    if c["burst"] and f["burst_accounts_count"]:
        b = f["burst_accounts"][0]
        out.append(f"{f['burst_accounts_count']} account(s) drew {s['burst_count']} or more alerts inside "
                   f"{_m(s['burst_minutes'])}; the top one drew {b['alerts_in_window']:,} from {b['scenarios']} scenarios. "
                   "These accounts should be reviewed first as possible mule or taken-over accounts.")
    if not c["spread"]:
        out.append("Account-spread check not run: no number of accounts and minutes were entered.")
    elif f["spread_count"]:
        p = f["spread"][0]
        out.append(f"{f['spread_count']} scenario(s) hit {s['spread_accounts']} or more different accounts inside "
                   f"{_m(s['spread_minutes'])}. The widest was {p['scenario_name']}, on {p['accounts_in_window']:,} accounts "
                   f"between {p['window_start'][:16]} and {p['window_end'][11:16]}. Many accounts hitting one scenario at once "
                   "points to a coordinated event, such as a fraud surge feeding mule accounts, and those accounts need a "
                   "look together.")
    else:
        out.append(f"No scenario hit {s['spread_accounts']} different accounts inside {_m(s['spread_minutes'])}.")
    if not c["value"]:
        out.append("High-value check not run: no amount and minutes were entered.")
    elif f["high_value_count"]:
        h = f["high_value"][0]
        out.append(f"{f['high_value_count']} account(s) moved {_rs(s['value_amount'])} or more in alerted transactions "
                   f"inside {_m(s['value_minutes'])}; the highest was {_rs(h['amount_in_window'])}. Each transaction is "
                   "counted once even when it fired several scenarios.")
    else:
        out.append(f"No account reached {_rs(s['value_amount'])} inside {_m(s['value_minutes'])}.")
    if c["normal"] and f["above_normal_count"]:
        out.append(f"{f['above_normal_count']} scenario(s) ran at least {s['normal_times']:g} times their usual rate in "
                   "their busiest burst window; their thresholds and the accounts behind the spike are worth checking.")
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
        "sp": [("Scenario", ("scenario_name", None)), ("Accounts in window", ("accounts_in_window", n)),
               ("From", ("window_start", t)), ("To", ("window_end", t)), ("Alerts in window", ("alerts_in_window", n))],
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


def _section(f, check, key, kind):
    if not f["checks"][check]:
        return "<p><i>Not run: no value entered for this check.</i></p>"
    return _table_html(f[key], _cols(kind))


def render_html(f: dict, summary: list[str], ai: str | None = None) -> str:
    k, s = f["kpis"], f["settings"]
    kp = [("Alerts", f"{k['alerts']:,}"), ("Scenarios fired", k["scenarios"]), ("Accounts", f"{k['accounts']:,}"),
          ("Open", f"{k['open']:,}"), ("False positive %", k["false_positive_rate"]), ("STR referred", k["str_referred"])]
    sett = html.escape(f["settings_line"]).replace(" · ", " &middot; ")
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
<h2>Scenario bursts</h2>{_section(f, 'burst', 'burst_scenarios', 'bsc')}
<h2>Account bursts</h2>{_section(f, 'burst', 'burst_accounts', 'bac')}
<h2>Account spread (one scenario on many accounts)</h2>{_section(f, 'spread', 'spread', 'sp')}
<h2>High-value accounts</h2>{_section(f, 'value', 'high_value', 'hv')}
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
    d.add_paragraph("Values entered: " + f["settings_line"])
    d.add_heading("Summary", 2)
    for x in summary:
        d.add_paragraph(x)
    if ai:
        d.add_heading("AI-written summary (Claude Code, from counts and totals only)", 2)
        for x in ai.splitlines():
            if x.strip():
                d.add_paragraph(x.strip())
    for title, key, kind, chk in (("Top scenarios", "top_scenarios", "top", None), ("Scenario bursts", "burst_scenarios", "bsc", "burst"),
                                  ("Account bursts", "burst_accounts", "bac", "burst"),
                                  ("Account spread", "spread", "sp", "spread"), ("High-value accounts", "high_value", "hv", "value")):
        d.add_heading(title, 2)
        rows, cols = f[key], _cols(kind)
        if chk and not f["checks"][chk]:
            d.add_paragraph("Not run: no value entered for this check.")
            continue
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
    c = checks(s)
    bh, sh, vh = store.hours(s, "burst_minutes"), store.hours(s, "spread_minutes"), store.hours(s, "value_minutes")
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame({"Values entered": settings_line(s).split(" · ")}).to_excel(xw, index=False, sheet_name="Values entered")
        A.scenario_ranking(df, bh, s.get("normal_times"), s.get("normal_min"), start, end).to_excel(
            xw, index=False, sheet_name="Scenario ranking")
        if c["burst"]:
            A.bursts(df, "scenario", bh, s["burst_count"]).to_excel(xw, index=False, sheet_name="Scenario bursts")
            A.bursts(df, "account", bh, s["burst_count"]).to_excel(xw, index=False, sheet_name="Account bursts")
        if c["spread"]:
            A.account_spread(df, sh, s["spread_accounts"]).to_excel(xw, index=False, sheet_name="Account spread")
        if c["value"]:
            A.high_value(df, vh, s["value_amount"]).to_excel(xw, index=False, sheet_name="High value")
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
