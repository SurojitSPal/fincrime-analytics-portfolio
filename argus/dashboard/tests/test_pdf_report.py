"""Tests for the PDF reports, on small fictional data built here (no real or seed files).
Run from argus/dashboard:  python -m pytest tests -q
"""
import builtins
import io
import re
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure

DASH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DASH))
import engine  # noqa: E402
import pdf_report as PR  # noqa: E402

GEN = datetime(2026, 1, 15, 10, 30)


def _fictional_dataset(n_complaints=60, seed=7):
    """A made-up transfer list: victims pay mules, two of which (MULE_A, MULE_B) collect from many complaints."""
    rng = np.random.default_rng(seed)
    rows = []
    states = ["Kerala", "Punjab", "Odisha", "Andaman and Nicobar Islands"]
    for i in range(n_complaints):
        cid = f"FIC{i:04d}"
        t0 = pd.Timestamp("2025-06-01") + pd.Timedelta(hours=int(rng.integers(0, 24 * 200)))
        hub = "MULE_A" if i % 2 else "MULE_B"
        amt = float(rng.integers(5_000, 400_000))
        rows.append((cid, f"VICTIM{i:04d}", hub, amt, t0, 1, "UPI", states[i % 4]))
        rows.append((cid, hub, f"CASHOUT{i % 7}", amt * 0.9, t0 + pd.Timedelta(minutes=int(rng.integers(2, 3000))), 2, "IMPS", states[i % 4]))
    df = pd.DataFrame(rows, columns=["complaint_id", "from_account", "to_account", "amount", "timestamp", "layer", "channel", "state"])
    mapping = {"complaint_id": "complaint_id", "from_account": "from_account", "to_account": "to_account", "amount": "amount",
               "timestamp": "timestamp", "hop_sequence": "layer", "channel": "channel", "victim_state": "state"}
    ds = engine.prepare(df.astype(object), mapping)
    scores, alias = engine.apply_hub_rule(engine.score_accounts(ds.hops, ds.ncrp), 40, 3)
    return ds, scores, alias


def _pages(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", pdf))


def _leads_table(n):
    return pd.DataFrame({"Hub": [f"Hub{i + 1:02d}" for i in range(n)], "Hub score": np.linspace(99, 40, n).round(1),
                         "Complaints (in view)": np.arange(n) % 9 + 1, "Complaints (whole file)": np.arange(n) % 9 + 3,
                         "Unique senders": np.arange(n) % 13 + 2, "Received (₹ lakh)": np.linspace(50, 0.5, n).round(2),
                         "Sent on (₹ lakh)": np.linspace(45, 0.1, n).round(2), "Fastest pass-through": ["4.0 min"] * n})


def test_pdf_is_a4_with_numbered_pages_and_long_tables_split():
    out = _leads_table(230)
    rep = PR.Report("Hub leads", "fictional_export.xlsx", "01 Jun 2025 to 31 Dec 2025", ["Victim state: all", "Hub rule: score 60"],
                    ["230 probable mule hubs listed"], PR.leads_charts(out, "Hub score", "Complaints (whole file)", "Received (₹ lakh)", "Hub"),
                    [PR.Table("Probable mule hubs", out)], generated=GEN)
    layout = PR._layout(rep, GEN)
    pdf = PR.build_pdf(rep)
    assert pdf.startswith(b"%PDF") and pdf.rstrip().endswith(b"%%EOF")
    assert _pages(pdf) == len(layout) >= 5
    assert b"595.44 841.68" in pdf.replace(b"595.4399", b"595.44")      # A4 in points
    # every table row lands on exactly one page, in order, with the header repeated on each part
    parts = [it[2] for page in layout for it in page if it[0] == "table"]
    assert sum(len(p_[4]) for p_ in parts) == 230
    assert [p_[7] for p_ in parts] == sorted(p_[7] for p_ in parts)
    assert parts[0][0] == "Probable mule hubs" and all(p_[0].endswith("(continued)") for p_ in parts[1:])
    # nothing runs off the bottom of a page
    for page in layout:
        for kind, y, payload in page:
            if kind == "table":
                assert y + 0.32 + payload[3] + PR.ROW_H * len(payload[4]) <= PR.PAGE_H - PR.BOTTOM + 1e-9


def test_page_footer_says_page_i_of_n(monkeypatch):
    seen = []
    orig = Figure.text

    def spy(self, x, y, s, *a, **kw):
        seen.append(s)
        return orig(self, x, y, s, *a, **kw)
    monkeypatch.setattr(Figure, "text", spy)
    rep = PR.Report("Hub leads", "fictional.csv", "all dates", [], tables=[PR.Table("T", _leads_table(120))], generated=GEN)
    n = len(PR._layout(rep, GEN))
    PR.build_pdf(rep)
    assert [s for s in seen if s.startswith("Page ")] == [f"Page {i} of {n}" for i in range(1, n + 1)]
    for must in ("fictional.csv", "all dates", "15 Jan 2026, 10:30"):
        assert any(must in s for s in seen)


def test_column_widths_fit_the_page_and_follow_content():
    df = pd.DataFrame({"Id": ["A1", "B2"], "A rather long description": ["short", "x" * 300], "Amount (₹ lakh)": [1.5, 22.25]})
    cells = [[PR._cell(x) for x in r] for r in df.itertuples(index=False, name=None)]
    w, numeric = PR.column_widths(df, cells)
    assert sum(w) == pytest.approx(PR.CONTENT_W)
    assert w[1] > w[0] and w[1] > w[2]
    assert numeric == [False, False, True]
    assert PR._fit("x" * 300, w[1]).endswith("…")


def test_cells_are_formatted_for_print():
    assert PR._cell(1234567) == "1,234,567"
    assert PR._cell(2.50) == "2.5"
    assert PR._cell(float("nan")) == "" and PR._cell(None) == "" and PR._cell(pd.NaT) == ""
    assert PR._cell(pd.Timestamp("2025-11-22 20:05")) == "22 Nov 2025 20:05"
    assert PR._cell(pd.Timestamp("2025-11-22")) == "22 Nov 2025"
    assert PR._txt("cost $5 and $6") == r"cost \$5 and \$6"


def test_float_columns_keep_one_number_of_decimals_and_units_stay_together():
    df = pd.DataFrame({"Amount (₹ lakh)": [32.2, 32.39, 1234.5, np.nan], "Score": [1.0, 2.0, 3.0, 4.0]})
    cells = PR.table_cells(df)
    assert [r[0] for r in cells] == ["32.20", "32.39", "1,234.50", ""]
    assert [r[1] for r in cells] == ["1", "2", "3", "4"]
    lines = PR._header_lines(["Amount (₹ lakh)"], [0.7])[0]      # room for "Amount (₹", not for the whole header
    assert lines == ["Amount", "(₹ lakh)"]


def test_hub_profile_pdf_with_charts_on_fictional_data():
    ds, scores, alias = _fictional_dataset()
    assert alias, "the fictional data should produce at least one hub"
    hub = next(iter(alias))
    p = engine.hub_profile(ds, scores, alias, hub)
    charts = PR.hub_charts(p, 1e5, "₹ lakh")
    assert len(charts) == 6
    for ch in charts:                      # each chart draws for real (no fallback message)
        fig = Figure()
        ax = fig.add_subplot()
        ch.draw(ax)
        assert ax.axison and (ax.patches or ax.collections or ax.lines), ch.title
    L = p["ledger"]
    rep = PR.Report(f"Hub profile · {p['display']}", "fictional.xlsx", "whole file", ["None"], ["fact"], charts,
                    [PR.Table("Every transfer", L)], generated=GEN)
    pdf = PR.build_pdf(rep)
    assert pdf.startswith(b"%PDF") and _pages(pdf) >= 3


def test_charts_cope_with_empty_data():
    empty_p = {"flow": pd.DataFrame(columns=["period", "in", "out"]), "flow_freq": "month", "hours": None, "gaps": pd.Series(dtype=float),
               "layers": pd.DataFrame(columns=["layer", "money", "transfers"]), "channels": pd.DataFrame(columns=["channel", "money"]),
               "states": pd.DataFrame(columns=["state", "loss", "complaints"]), "display": "Hub01"}
    charts = PR.hub_charts(empty_p, 1e5, "₹ lakh") + PR.leads_charts(_leads_table(0), "Hub score", "Complaints (whole file)",
                                                                       "Received (₹ lakh)", "Hub")
    rep = PR.Report("Empty", "fictional.csv", "none", [], charts=charts, tables=[PR.Table("Nothing", _leads_table(0))], generated=GEN)
    assert PR.build_pdf(rep).startswith(b"%PDF")


def test_pdf_is_built_in_memory_without_writing_files(monkeypatch, tmp_path):
    real_open = builtins.open

    def guarded(file, mode="r", *a, **kw):
        if any(c in mode for c in "wax+"):
            raise AssertionError(f"tried to write {file}")
        return real_open(file, mode, *a, **kw)
    monkeypatch.setattr(builtins, "open", guarded)
    monkeypatch.setattr(io, "open", guarded)
    monkeypatch.chdir(tmp_path)
    out = _leads_table(40)
    pdf = PR.build_pdf(PR.Report("Hub leads", "fictional.csv", "all", [], charts=PR.leads_charts(
        out, "Hub score", "Complaints (whole file)", "Received (₹ lakh)", "Hub"), tables=[PR.Table("T", out)], generated=GEN))
    assert pdf.startswith(b"%PDF")
    assert list(tmp_path.iterdir()) == []
