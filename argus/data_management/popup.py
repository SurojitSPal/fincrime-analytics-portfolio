"""The data check's headline band with a pop-up behind each failed box.

Point the mouse at High failed, Medium failed or Low failed (or click the box) to see every control of that priority,
its score against the pass mark and PASS or FAIL. It only shows results already worked out: no score or pass mark is
changed here. No Streamlit in this file, so it can be tested on its own.
"""
from __future__ import annotations

import html

BOXES = [("high", "High", "fix, or second line"), ("medium", "Medium", "fix, or log a reason"),
         ("low", "Low", "fix, or log a reason")]

# The pop-up is placed against the whole band, not its box: it spans the band's width, so it cannot run off the side
# of the screen, and it starts where the boxes end, so the mouse can move down into it.
CSS = (
    "<style>"
    ".kb.kbp{position:relative}"
    ".kbp .fh{cursor:pointer;outline:none;border-radius:6px}"
    ".kbp .fh:hover,.kbp .fh:focus,.kbp .fh:focus-within{background:rgba(160,180,230,.10)}"
    ".kbp .fp{display:none;position:absolute;left:0;right:0;top:calc(100% - 13px);z-index:1000;max-height:min(440px,55vh);"
    "overflow-y:auto;text-align:left;cursor:default;background:#111E42;border:1px solid #F5C451;border-radius:10px;"
    "padding:8px 12px;box-shadow:0 14px 34px rgba(0,0,0,.6)}"
    ".kbp .fh:hover .fp,.kbp .fh:focus .fp,.kbp .fh:focus-within .fp{display:block}"
    ".kbp .fp-t{display:block;color:#F5C451;font-weight:700;font-size:.92rem;padding-bottom:4px}"
    ".kbp .fp-r{display:grid;grid-template-columns:3.4rem minmax(0,1fr) minmax(0,13rem) 5.6rem;gap:10px;"
    "align-items:baseline;border-top:1px solid rgba(160,180,230,.18);padding:5px 0;color:#EAF0FF;font-size:.82rem;"
    "line-height:1.35}"
    ".kbp .fp-s{color:#9FB1DD}"
    ".kbp .fp-v{font-weight:800;text-align:right}"
    "@media (max-width:700px){.kbp .fp-r{grid-template-columns:3.4rem minmax(0,1fr) 5.6rem}.kbp .fp-s{grid-column:2}}"
    "</style>")
COLOUR = {"FAIL": "#FF6B7A", "PASS": "#4FE3A1", "NOT TESTED": "#9FB1DD"}


def _of_priority(results, severity: str) -> list:
    """Every control of one priority: failed first, then passed, then not tested."""
    order = {"FAIL": 0, "PASS": 1, "NOT TESTED": 2}
    return sorted((r for r in results if r.severity == severity), key=lambda r: (order[r.verdict], r.rule_id))


def passed_line(results, severity: str) -> str:
    """'7 of 8 passed', counting only the controls that could be tested on this file."""
    rs = _of_priority(results, severity)
    tested = [r for r in rs if r.verdict != "NOT TESTED"]
    text = f"{sum(r.verdict == 'PASS' for r in tested)} of {len(tested)} passed" if tested else "none tested"
    skipped = len(rs) - len(tested)
    return f"{text}, {skipped} not tested" if skipped else text


def _score(r) -> str:
    if r.pass_pct is None:
        return "not tested on this file"
    return f"score {round(r.pass_pct, 1):g}% · pass mark {r.threshold:g}%"


def _row(r) -> str:
    # spans, not divs: short, single line, and everything read from the rules file is escaped
    e = lambda v: html.escape(" ".join(str(v).split()))
    return (f'<span class="fp-r"><span>{e(r.rule_id)}</span><span>{e(r.rule)}</span>'
            f'<span class="fp-s">{e(_score(r))}</span>'
            f'<span class="fp-v" style="color:{COLOUR[r.verdict]}">{e(r.verdict)}</span></span>')


def _cell(label: str, value, sub: str) -> str:
    return (f'<div class="kb-i"><div class="kb-l">{label}</div><div class="kb-v">{value}</div>'
            f'<div class="kb-s">{sub}</div></div>')


def band_html(results) -> str:
    """The five boxes of the data check. One line of HTML, so Markdown passes it through untouched."""
    tested = [r for r in results if r.verdict != "NOT TESTED"]
    failed = [r for r in tested if r.verdict == "FAIL"]
    cells = [_cell("Controls tested", len(tested), f"of {len(results)}"),
             _cell("Passed", len(tested) - len(failed), "at or above pass mark")]
    for severity, name, action in BOXES:
        line = passed_line(results, severity)
        rows = "".join(_row(r) for r in _of_priority(results, severity))
        cells.append(
            f'<div class="kb-i fh" tabindex="0"><div class="kb-l">{name} failed ▾</div>'
            f'<div class="kb-v">{sum(r.severity == severity for r in failed)}</div>'
            f'<div class="kb-s" style="color:#FFFFFF;font-weight:700">{line}</div><div class="kb-s">{action}</div>'
            f'<div class="fp"><span class="fp-t">{name} priority controls: {line}</span>{rows}</div></div>')
    return f'{CSS}<div class="kb kbp">{"".join(cells)}</div>'
