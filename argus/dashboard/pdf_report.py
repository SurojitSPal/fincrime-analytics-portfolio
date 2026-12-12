"""A4 PDF versions of the dashboard's downloadable reports.

The PDF is built in memory (io.BytesIO) with matplotlib's PDF backend: nothing is written to disk and
nothing is sent anywhere. Only matplotlib's object API is used (no pyplot), so it is safe inside Streamlit.

A report is a list of blocks laid out top to bottom on A4 portrait pages:
- a header block (title, file name, date range, filters, generated time, key facts),
- chart blocks (a title and a function that draws on a matplotlib Axes),
- table blocks (a DataFrame; split across pages with the column header repeated).
Every page carries a running title and "Page i of N".
"""
from __future__ import annotations

import io
import math
import re
import textwrap
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

import numpy as np
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

# ---------------------------------------------------------------- page geometry (inches)
PAGE_W, PAGE_H = 8.27, 11.69            # A4 portrait
MARGIN_X, TOP, BOTTOM = 0.6, 0.75, 0.7  # content area: x in [MARGIN_X, PAGE_W - MARGIN_X], y from TOP to PAGE_H - BOTTOM
CONTENT_W = PAGE_W - 2 * MARGIN_X
CHART_H = 3.5
TABLE_FONT = 7.0
ROW_H = 0.19
CHAR_W = TABLE_FONT * 0.56 / 72          # average width of one character at TABLE_FONT, in inches
CELL_PAD = 0.06

INK, MUTED, RULE, STRIPE, HEAD_BG = "#1b2430", "#5b6675", "#c9d1db", "#f2f5f8", "#e3e9f0"
PALETTE = ["#1f77b4", "#d1495b", "#2a9d8f", "#e9a03b", "#6a4c93", "#8a9a5b", "#ef8354", "#4f6d7a"]
NIGHT, DAY = "#e07a2f", "#2a9d8f"


def _txt(x) -> str:
    """Plain text for matplotlib: '$' would otherwise start mathtext."""
    return str(x).replace("$", r"\$")


def table_cells(df: pd.DataFrame) -> list[list[str]]:
    """Print text for every cell. A float column shows the same number of decimals on every row (the fewest, up to 3,
    that show its values exactly)."""
    cols = []
    for c in df.columns:
        s = df[c]
        if pd.api.types.is_float_dtype(s):
            v = s.dropna()
            dec = next((d for d in range(4) if len(v) == 0 or float((v.round(d) - v).abs().max()) < 1e-9), 3)
            cols.append(["" if pd.isna(x) else f"{x:,.{dec}f}" for x in s])
        else:
            cols.append([_cell(x) for x in s])
    return [list(r) for r in zip(*cols)]


def _cell(x) -> str:
    if x is None:
        return ""
    if isinstance(x, (pd.Timestamp, datetime)):
        return "" if pd.isna(x) else (x.strftime("%d %b %Y") if (x.hour, x.minute, x.second) == (0, 0, 0) else x.strftime("%d %b %Y %H:%M"))
    if isinstance(x, (bool, np.bool_)):
        return "Yes" if x else ""
    if isinstance(x, (int, np.integer)):
        return f"{int(x):,}"
    if isinstance(x, (float, np.floating)):
        if math.isnan(x):
            return ""
        return f"{int(x):,}" if float(x).is_integer() else f"{x:,.3f}".rstrip("0").rstrip(".")
    try:
        if pd.isna(x):
            return ""
    except (TypeError, ValueError):
        pass
    return " ".join(str(x).split())


# ---------------------------------------------------------------- blocks
@dataclass
class Chart:
    title: str
    draw: Callable              # draw(ax) -> None
    height: float = CHART_H
    left: float = 0.75          # inches kept for y tick labels (wider for horizontal bars)


@dataclass
class Table:
    title: str
    df: pd.DataFrame


@dataclass
class Report:
    title: str
    file_name: str
    date_range: str
    filters: list[str]
    facts: list[str] = field(default_factory=list)
    charts: list[Chart] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    note: str = "Investigative leads, not verdicts."
    generated: datetime | None = None


def column_widths(df: pd.DataFrame, cells: list[list[str]], width: float = CONTENT_W) -> tuple[list[float], list[bool]]:
    """Width of each column (inches, summing to at most `width`) from its header and its longest values,
    and whether each column is numeric (right-aligned)."""
    nat, numeric = [], []
    for j, c in enumerate(df.columns):
        vals = [r[j] for r in cells]
        lens = sorted(len(v) for v in vals) or [0]
        body = lens[min(len(lens) - 1, int(len(lens) * 0.98))]                  # ignore the odd very long value
        head = max(len(w) for w in _glue(c).split(" "))                        # header may wrap at spaces
        nat.append(max(min(max(body, head), 42), 3) * CHAR_W + 2 * CELL_PAD)
        numeric.append(pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c]))
    tot = sum(nat)
    if tot > width:
        nat = [w * width / tot for w in nat]
    elif tot < width:                     # spread spare room so the table spans the page
        nat = [w + (width - tot) / len(nat) for w in nat]
    return nat, numeric


def _fit(s: str, w: float) -> str:
    n = max(1, int((w - 2 * CELL_PAD) / CHAR_W))
    return s if len(s) <= n else s[: max(1, n - 1)] + "…"


def _glue(c) -> str:
    """Header text with short brackets glued, so "(₹ lakh)" never splits over two lines."""
    return re.sub(r"\(([^()]{1,12})\)", lambda m: "(" + m.group(1).replace(" ", " ") + ")", str(c))


def _header_lines(cols, widths) -> list[list[str]]:
    return [[x.replace(" ", " ") for x in textwrap.wrap(_glue(c), max(1, int((w - 2 * CELL_PAD) / CHAR_W)), break_long_words=True)]
            or [""] for c, w in zip(cols, widths)]


# ---------------------------------------------------------------- layout: blocks -> pages of (kind, y, payload)
def _meta_lines(r: Report, gen: datetime) -> list[tuple[str, str]]:
    rows = [("File", r.file_name), ("Date range", r.date_range)]
    rows += [("Filters" if i == 0 else "", f) for i, f in enumerate(r.filters or ["None"])]
    rows.append(("Generated", gen.strftime("%d %b %Y, %H:%M")))
    out = []
    for k, v in rows:                      # wrap long values so they stay inside the right margin
        for i, line in enumerate(textwrap.wrap(str(v), 92) or [""]):
            out.append((k if i == 0 else "", line))
    return out


def _layout(r: Report, gen: datetime):
    pages, cur, y = [], [], TOP
    avail_bottom = PAGE_H - BOTTOM

    def new_page():
        nonlocal cur, y
        pages.append(cur)
        cur, y = [], TOP

    meta = _meta_lines(r, gen)
    facts = [w for f in r.facts for w in (textwrap.wrap(f, 100) or [""])]
    h = 0.5 + 0.2 * len(meta) + (0.15 + 0.19 * len(facts) if facts else 0) + 0.25
    cur.append(("header", y, (meta, facts)))
    y += h

    for ch in r.charts:
        need = ch.height + 0.35
        if y + need > avail_bottom:
            new_page()
        cur.append(("chart", y, ch))
        y += need

    for t in r.tables:
        cells = table_cells(t.df)
        widths, numeric = column_widths(t.df, cells)
        hdr = _header_lines(t.df.columns, widths)
        head_h = ROW_H * max(len(x) for x in hdr) + 0.06 if len(t.df.columns) else ROW_H
        i, first = 0, True
        while True:
            title_h = 0.32
            if y + title_h + head_h + ROW_H > avail_bottom:
                new_page()
            n_fit = max(1, int((avail_bottom - y - title_h - head_h) / ROW_H))
            chunk = cells[i:i + n_fit]
            label = t.title if first else f"{t.title} (continued)"
            cur.append(("table", y, (label, list(t.df.columns), hdr, head_h, chunk, widths, numeric, i, len(cells))))
            y += title_h + head_h + ROW_H * max(1, len(chunk)) + 0.25
            i += len(chunk)
            first = False
            if i >= len(cells):
                break
    pages.append(cur)
    return pages


# ---------------------------------------------------------------- drawing
def _to_fig_y(y_in: float) -> float:
    return 1 - y_in / PAGE_H


def _page(fig: Figure, r: Report, n: int, total: int, gen: datetime):
    fig.text(MARGIN_X / PAGE_W, 1 - 0.42 / PAGE_H, _txt(f"ARGUS · {r.title}"), fontsize=8, color=MUTED, ha="left", va="baseline")
    fig.text(1 - MARGIN_X / PAGE_W, 1 - 0.42 / PAGE_H, _txt(r.file_name), fontsize=8, color=MUTED, ha="right", va="baseline")
    fig.add_artist(Rectangle((MARGIN_X / PAGE_W, 1 - 0.5 / PAGE_H), CONTENT_W / PAGE_W, 0.006 / PAGE_H, transform=fig.transFigure,
                             color=RULE, lw=0))
    fig.text(MARGIN_X / PAGE_W, 0.38 / PAGE_H, _txt(f"Generated {gen.strftime('%d %b %Y, %H:%M')} · {r.note}"), fontsize=7.5,
             color=MUTED, ha="left")
    fig.text(1 - MARGIN_X / PAGE_W, 0.38 / PAGE_H, f"Page {n} of {total}", fontsize=8, color=INK, ha="right")


def _draw_header(fig, y, meta, facts, title):
    x0 = MARGIN_X / PAGE_W
    fig.text(x0, _to_fig_y(y + 0.32), _txt(title), fontsize=17, fontweight="bold", color=INK, va="baseline")
    yy = y + 0.62
    for k, v in meta:
        fig.text(x0, _to_fig_y(yy), _txt(k), fontsize=9, color=MUTED, fontweight="bold", va="baseline")
        fig.text(x0 + 1.15 / PAGE_W, _to_fig_y(yy), _txt(v), fontsize=9, color=INK, va="baseline")
        yy += 0.2
    if facts:
        yy += 0.12
        for f in facts:
            fig.text(x0, _to_fig_y(yy), _txt(f), fontsize=9, color=INK, va="baseline")
            yy += 0.19


def _draw_chart(fig, y, ch: Chart):
    x0 = MARGIN_X / PAGE_W
    fig.text(x0, _to_fig_y(y + 0.18), _txt(ch.title), fontsize=10.5, fontweight="bold", color=INK, va="baseline")
    left, right = ch.left, 0.25               # room for tick labels
    ax = fig.add_axes([(MARGIN_X + left) / PAGE_W, _to_fig_y(y + 0.3 + ch.height - 0.45),
                       (CONTENT_W - left - right) / PAGE_W, (ch.height - 0.55) / PAGE_H])
    try:
        ch.draw(ax)
    except Exception as e:                    # a chart must never stop the report
        ax.cla()
        ax.text(0.5, 0.5, _txt(f"Chart not available ({type(e).__name__})"), ha="center", va="center", color=MUTED)
        ax.set_axis_off()
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(RULE)
    ax.tick_params(colors=MUTED, labelsize=7.5)
    ax.yaxis.label.set_color(MUTED)
    ax.xaxis.label.set_color(MUTED)
    ax.yaxis.label.set_size(8)
    ax.xaxis.label.set_size(8)


def _draw_table(fig, y, payload):
    label, cols, hdr, head_h, chunk, widths, numeric, start, total = payload
    W, H = PAGE_W, PAGE_H
    x0 = MARGIN_X
    shown = f"rows {start + 1:,} to {start + len(chunk):,} of {total:,}" if total else "no rows"
    fig.text(x0 / W, _to_fig_y(y + 0.2), _txt(label), fontsize=10.5, fontweight="bold", color=INK, va="baseline")
    fig.text((x0 + sum(widths)) / W, _to_fig_y(y + 0.2), shown.strip(" ·"), fontsize=7.5, color=MUTED, ha="right", va="baseline")
    yt = y + 0.32
    fig.add_artist(Rectangle((x0 / W, _to_fig_y(yt + head_h)), sum(widths) / W, head_h / H, transform=fig.transFigure,
                             color=HEAD_BG, lw=0))
    xx = x0
    for lines, w, num in zip(hdr, widths, numeric):
        for li, line in enumerate(lines):
            fig.text((xx + (w - CELL_PAD if num else CELL_PAD)) / W, _to_fig_y(yt + 0.03 + ROW_H * (li + 0.72)), _txt(line),
                     fontsize=TABLE_FONT, fontweight="bold", color=INK, ha="right" if num else "left", va="baseline")
        xx += w
    yr = yt + head_h
    if not chunk:
        fig.text(x0 / W, _to_fig_y(yr + ROW_H * 0.72), "No rows.", fontsize=TABLE_FONT, color=MUTED, va="baseline")
    for ri, row in enumerate(chunk):
        if ri % 2:
            fig.add_artist(Rectangle((x0 / W, _to_fig_y(yr + ROW_H)), sum(widths) / W, ROW_H / H, transform=fig.transFigure,
                                     color=STRIPE, lw=0))
        xx = x0
        for v, w, num in zip(row, widths, numeric):
            fig.text((xx + (w - CELL_PAD if num else CELL_PAD)) / W, _to_fig_y(yr + ROW_H * 0.72), _txt(_fit(v, w)),
                     fontsize=TABLE_FONT, color=INK, ha="right" if num else "left", va="baseline")
            xx += w
        yr += ROW_H
    fig.add_artist(Rectangle((x0 / W, _to_fig_y(yr)), sum(widths) / W, 0.008 / H, transform=fig.transFigure, color=RULE, lw=0))


def build_pdf(r: Report) -> bytes:
    """The report as PDF bytes (A4 portrait), built in memory."""
    gen = r.generated or datetime.now()
    pages = _layout(r, gen)
    buf = io.BytesIO()
    with PdfPages(buf, metadata={"Title": f"ARGUS - {r.title}", "Creator": "ARGUS dashboard", "Subject": r.file_name}) as pdf:
        for n, items in enumerate(pages, 1):
            fig = Figure(figsize=(PAGE_W, PAGE_H))
            fig.patch.set_facecolor("white")
            _page(fig, r, n, len(pages), gen)
            for kind, y, payload in items:
                if kind == "header":
                    _draw_header(fig, y, *payload, r.title)
                elif kind == "chart":
                    _draw_chart(fig, y, payload)
                else:
                    _draw_table(fig, y, payload)
            pdf.savefig(fig)
    return buf.getvalue()


# ---------------------------------------------------------------- charts used by the dashboard's reports
def _few(ax, n, horizontal=True):
    """Keep bars a sensible thickness when there are only one to three of them."""
    if 0 < n < 4:
        pad = (4 - n) / 2
        (ax.set_ylim if horizontal else ax.set_xlim)(-0.5 - pad, n - 0.5 + pad)


def _empty(ax, msg):
    ax.set_axis_off()
    ax.text(0.5, 0.5, _txt(msg), ha="center", va="center", color=MUTED, fontsize=9, transform=ax.transAxes)


def hub_charts(p: dict, div: float, unit_label: str) -> list[Chart]:
    """The Hub profile page's charts, redrawn for print."""
    def flow(ax):
        f = p["flow"]
        if f is None or f.empty:
            return _empty(ax, "No usable dates for this hub")
        x = np.arange(len(f))
        ax.bar(x, f["in"] / div, color=PALETTE[0], label="Money in")
        ax.bar(x, -f["out"] / div, color=PALETTE[1], label="Money out")
        fmt = "%b %y" if p.get("flow_freq") == "month" else "%d %b"
        step = max(1, math.ceil(len(f) / 9))       # at most 9 labels, so they never overlap
        ax.set_xticks(x[::step], [pd.Timestamp(t).strftime(fmt) for t in f["period"]][::step], rotation=0)
        ax.axhline(0, color=RULE, lw=0.8)
        ax.set_ylabel(f"{unit_label} (out below zero)")
        ax.legend(fontsize=7.5, frameon=False, loc="upper right")

    def states(ax):
        s = p["states"].head(10).iloc[::-1]
        if s.empty:
            return _empty(ax, "No victim state for these complaints")
        ax.barh([_txt(x) for x in s["state"]], s["loss"] / div, color=PALETTE[2])
        for yv, (lv, n) in enumerate(zip(s["loss"] / div, s["complaints"])):
            ax.text(lv, yv, f"  {int(n)} cmp", va="center", fontsize=7, color=MUTED)
        _few(ax, len(s))
        ax.set_xlabel(f"Victim loss ({unit_label})")
        ax.margins(x=0.15)

    def layers(ax):
        d = p["layers"]
        if d.empty:
            return _empty(ax, "No incoming transfers")
        ax.bar(d["layer"], d["money"] / div, color=PALETTE[4])
        for xv, (m, n) in enumerate(zip(d["money"] / div, d["transfers"])):
            ax.text(xv, m, f"{int(n)} txns", ha="center", va="bottom", fontsize=7, color=MUTED)
        _few(ax, len(d), horizontal=False)
        ax.set_ylabel(unit_label)

    def hours(ax):
        h = p.get("hours")
        if h is None or h.sum() == 0:
            return _empty(ax, "No usable times for this hub")
        ax.bar([f"{i:02d}" for i in h.index], h.values, color=[NIGHT if i < 6 or i >= 22 else DAY for i in h.index])
        ax.set_xlabel("Hour of day (orange = night, 22:00 to 06:00)")
        ax.set_ylabel("Transfers in")

    def gaps(ax):
        g = p.get("gaps")
        if g is None or len(g) == 0:
            return _empty(ax, "No credit-then-debit pairs with times")
        edges = [0, 300, 1800, 7200, 21600, 86400, 259200, float("inf")]
        names = ["< 5 min", "5-30 min", "30 min-2 h", "2-6 h", "6-24 h", "1-3 days", "> 3 days"]
        cnt = pd.cut(g, bins=edges, labels=names, right=False).value_counts().reindex(names).fillna(0).astype(int)
        ax.bar(names, cnt.values, color=["#c0392b", "#c0392b", "#e9a03b", "#e9a03b", "#2a9d8f", "#2a9d8f", "#2a9d8f"])
        for xv, n in enumerate(cnt.values):
            ax.text(xv, n, str(n), ha="center", va="bottom", fontsize=7, color=MUTED)
        ax.set_xlabel("Time from credit to next debit (red = fastest)")
        ax.set_ylabel("Credits")

    def channels(ax):
        d = p["channels"]
        if d.empty:
            return _empty(ax, "No incoming transfers")
        d = d.sort_values("money")
        tot = float(d["money"].sum()) or 1.0
        ax.barh([_txt(x) for x in d["channel"]], d["money"] / div, color=PALETTE[3])
        for yv, m in enumerate(d["money"]):
            ax.text(m / div, yv, f"  {m / tot * 100:.0f}%", va="center", fontsize=7, color=MUTED)
        _few(ax, len(d))
        ax.set_xlabel(f"Money in ({unit_label})")
        ax.margins(x=0.12)

    return [Chart(f"Money in and out, by {p.get('flow_freq', 'month')}", flow), Chart("Where the victims of this hub are", states, left=1.7),
            Chart("At which layer money reaches this hub", layers, 3.0), Chart("When money arrives", hours, 3.0),
            Chart("How fast the money leaves", gaps, 3.0), Chart("Channels money arrives by", channels, 3.0, left=1.2)]


def leads_charts(out: pd.DataFrame, score_col: str, complaints_col: str, received_col: str, label_col: str) -> list[Chart]:
    """Charts for the hub leads table: score against complaints, and the top hubs by money received."""
    def scatter(ax):
        if out.empty:
            return _empty(ax, "No hubs in this view")
        r = out[received_col].astype(float).fillna(0)
        size = 20 + 280 * (r / r.max() if r.max() > 0 else 0)
        ax.scatter(out[complaints_col], out[score_col], s=size, color=PALETTE[0], alpha=0.55, edgecolors="white", linewidths=0.6)
        for _, row in out.nlargest(8, received_col).iterrows():
            ax.annotate(_txt(row[label_col]), (row[complaints_col], row[score_col]), fontsize=6.5, color=INK,
                        xytext=(4, 3), textcoords="offset points")
        ax.set_xlabel(complaints_col)
        ax.set_ylabel(score_col)

    def top(ax):
        if out.empty:
            return _empty(ax, "No hubs in this view")
        t = out.nlargest(15, received_col).iloc[::-1]
        ax.barh([_txt(x) for x in t[label_col]], t[received_col], color=PALETTE[2])
        _few(ax, len(t))
        ax.set_xlabel(received_col)

    return [Chart("Hub score against complaints (bubble size = money received)", scatter),
            Chart("Top 15 hubs by money received", top, 3.9, left=1.3)]
