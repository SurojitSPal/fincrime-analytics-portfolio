"""The Command Center screens. Each screen draws through a `ui` object (see ui.py), so it works live or as a preview."""
from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

import addons as A
import cc_charts as C
import cc_data as D
import cc_extra as X
import cc_theme as T

E = html.escape


@dataclass
class Ctx:
    w: D.World
    days: int
    bands: list
    status: dict
    preview: bool = False
    query: str = ""

    @property
    def period(self) -> str:
        a = (self.w.now - timedelta(days=self.days - 1)).strftime("%d %b")
        return f"{a} – {self.w.now.strftime('%d %b %Y')}"


# ------------------------------------------------------------------ small HTML pieces
def link(ctx: Ctx, key: str, label: str | None = None) -> str:
    a = A.BY_KEY[key]
    text = label or f"Open {a.name}"
    if ctx.preview or ctx.status.get(key):
        return f'<span class="ph-a"><a href="{a.url}" target="_blank" title="Opens {E(a.name)} in a new tab">{E(text)} ↗</a></span>'
    return f'<span class="ph-off" title="Start it from Add-ons in the left menu">{E(a.name)} · not running</span>'


def head(title: str, icon: str | None = None, right: str = "") -> str:
    """Panel title; the link or status sits at the right and drops under the title when the card is narrow."""
    ic = T.icon(icon, 16) if icon else ""
    return f'<div class="ph"><div class="ph-t">{ic}{E(title)}</div><div class="ph-r">{right}</div></div>'


def delta_html(d, pts=False, good_down=False, unit="vs last period") -> str:
    if d is None or (isinstance(d, float) and np.isnan(d)):
        return f'<span class="kd">{E(unit)}</span>' if unit else ""
    good = (d <= 0) if good_down else (d >= 0)
    arrow = "↑" if d >= 0 else "↓"
    val = f"{abs(d):.1f} pts" if pts else f"{abs(d):.1f}%"
    return f'<span class="{"up" if good else "dn"}">{arrow} {val}</span> {E(unit)}'


def spark_svg(vals, color, w=118, h=42) -> str:
    v = [float(x) for x in vals if x == x]
    if len(v) < 2:
        return ""
    lo, hi = min(v), max(v)
    rng = (hi - lo) or 1
    pts = [(i * w / (len(v) - 1), h - 4 - (x - lo) / rng * (h - 8)) for i, x in enumerate(v)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    gid = f"g{abs(hash((color, line))) % 10**8}"
    return (f'<svg class="sp" width="{w}" height="{h}" viewBox="0 0 {w} {h}" style="overflow:visible"><defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{color}" stop-opacity=".35"/><stop offset="1" stop-color="{color}" stop-opacity="0"/></linearGradient></defs>'
            f'<polygon points="0,{h} {line} {w},{h}" fill="url(#{gid})"/>'
            f'<polyline points="{line}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linejoin="round" style="filter:drop-shadow(0 0 3px {color})"/></svg>')


KPI_ICON = {"alerts": "shield", "high": "alert", "str": "file", "txns": "card", "score": "pulse"}


def kpi_html(k: dict, unit="vs last period", link_html: str = "") -> str:
    c = T.KPI_COLOURS[k["key"]]
    sp = spark_svg(k["spark"], c) if k.get("spark") else ""
    return (f'<div class="cck" style="--c:{c}"><div><div class="kt"><span class="ki">{T.icon(KPI_ICON[k["key"]], 17)}</span>{E(k["label"])}</div>'
            f'<div class="kv">{E(k["value"])}</div><div class="kd">{delta_html(k.get("delta"), k.get("pts", False), k.get("good_down", False), unit)}</div>'
            f'<div class="ka">{link_html}</div></div><div>{sp}</div></div>')


def kpi_row(ui, ctx: Ctx, kpis: list[dict], links: dict | None = None, unit=None):
    unit = unit if unit is not None else ("vs last 7 days" if ctx.days == 7 else "vs last 30 days")
    cols = ui.box("cc_kpis").columns([1] * len(kpis))
    for col, k in zip(cols, kpis):
        lk = link(ctx, links[k["key"]], "Details") if links and k["key"] in links else ""
        col.panel("k_" + re.sub(r"[^a-z0-9]+", "_", f"{k['key']}_{k['label']}".lower())[:40]).html(kpi_html(k, unit, lk))


def legend(items, total=None) -> str:
    total = total or sum(v for _, v, _ in items) or 1
    rows = "".join(f'<div class="row"><span class="nm" title="{E(n)}"><span class="sw" style="--c:{c}"></span>{E(n)}</span>'
                   f'<span class="n">{v:,}<span class="p">{v / total * 100:.0f}%</span></span></div>' for n, v, c in items)
    return f'<div class="lg">{rows}</div>'


def bars_html(items, maxv=None, suffix="%", level=None) -> str:
    """Rows of name, glowing bar, value (and an optional level word)."""
    maxv = maxv or max(v for _, v, *_ in items) or 1
    out = []
    for it in items:
        n, v = it[0], it[1]
        c = it[2] if len(it) > 2 else T.TEAL
        lv = it[3] if len(it) > 3 else ""
        out.append(f'<div class="ty" style="--c:{c}"><span class="nm" title="{E(n)}">{E(n)}</span><span class="bar"><i style="width:{v / maxv * 100:.0f}%"></i></span>'
                   f'<span class="sc">{v:,.0f}{suffix}</span><span class="lv">{E(lv)}</span></div>')
    return "".join(out)


def table(cols, rows, right=(), wrap=()) -> str:
    """wrap: columns that may be cut short with … (long names), so the table never runs past its card."""
    def cls(i):
        return " ".join(x for x, on in (("r", i in right), ("w", i in wrap)) if on)
    th = "".join(f'<th class="{cls(i)}">{E(c)}</th>' for i, c in enumerate(cols))
    body = "".join("<tr>" + "".join(f'<td class="{cls(i)}">{v}</td>' for i, v in enumerate(r)) + "</tr>" for r in rows)
    return f'<table class="tb"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


def pill(b: str) -> str:
    return f'<span class="pill {b}">{b}</span>'


def screen_head(ui, title: str, sub: str, right: str = ""):
    ui.html(f'<div class="ph" style="margin:2px 0 4px"><div><div class="hd-t">{E(title)}</div><div class="hd-s">{E(sub)}</div></div><div>{right}</div></div>')


FOOT = ('<div class="ccfoot">Synthetic demo data made up by Argus for {when} · no bank, customer, NCRP or vendor data · '
        'scores are leads, never verdicts · map outlines © DataMeet (CC BY 2.5 IN), not an official map</div>')


def _mark(text: str, words: list[str]) -> str:
    out = E(str(text))
    for w_ in words:
        i = out.lower().find(E(w_).lower())
        if i >= 0:
            out = out[:i] + "<mark class='hit'>" + out[i:i + len(E(w_))] + "</mark>" + out[i + len(E(w_)):]
    return out


def search_panel(ui, pool: pd.DataFrame, query: str, now: datetime, scope: str, right: str = "", n: int = 8):
    """Search results right under the header: matches across the whole history, or a clear 'no matches' line."""
    hits = D.search(pool, query)
    words = [x for x in query.lower().split() if x]
    p = ui.panel("search")
    p.html(head("Search results", "search", right) +
           f'<div class="sr-h">“{E(query.strip())}” <span>· {len(hits):,} match{"es" if len(hits) != 1 else ""} {E(scope)}'
           f'{f", newest {n} shown" if len(hits) > n else ""}</span></div>')
    if not len(hits):
        p.html('<div class="sr-none">No matches. Try part of an alert ID (ALT-88), a customer (SYN-C0), a typology '
               '(structuring, mule hub) or a state (Rajasthan).</div>')
        return hits
    rows = [(_mark(r.alert_id, words), _mark(r.type, words), _mark(r.customer, words), _mark(r.state_show, words),
             f'<span class="dotsc" style="--c:{T.BAND[r.band]}">{r.score:.0f}</span>', f'<span class="m">{D.ago(r.ts, now)}</span>')
            for r in hits.head(n).itertuples()]
    p.html(table(["Alert ID", "Type", "Customer", "State", "Risk", "Raised"], rows, right=(4, 5), wrap=(1, 3)))
    return hits


# ------------------------------------------------------------------ 1. Command Center (the main dashboard)
def overview(ui, ctx: Ctx):
    w = ctx.w
    top = ui.columns([2.3, 2.2, 1.05, 0.85])
    top[0].html('<div class="hd-t">ARGUS Command Center</div><div class="hd-s">Mule-network and transaction monitoring at a glance. '
                'Every tile opens the add-on behind it.</div>')
    ctx.query = top[1].text("Search", "cc_q", "Search alert ID, SYN-C customer, typology or state, then press Enter")
    choice = top[2].select("Period", ["Last 7 days", "Last 30 days"], "cc_period", index=0 if ctx.days == 7 else 1,
                           fmt=lambda o: f"📅  {o}")
    ctx.days = 7 if choice.startswith("Last 7") else 30
    pop = top[3].popover("⚙ Filters", key="cc_filters")
    ctx.bands = pop.multiselect("Risk levels", ["High", "Medium", "Low"], ctx.bands or ["High", "Medium", "Low"], "cc_w_bands") or ["High", "Medium", "Low"]

    cur, _ = D.window(w, ctx.days, ctx.bands)
    if ctx.query.strip():
        pool = w.alerts if not ctx.bands else w.alerts[w.alerts["band"].isin(ctx.bands)]
        search_panel(ui, pool, ctx.query, w.now, "in the last 60 days", link(ctx, "desk", "Review in Review desk"))
    kpi_row(ui, ctx, D.kpis(w, ctx.days, ctx.bands),
            links={"alerts": "tm", "high": "desk", "str": "desk", "txns": "tm", "score": "dashboard"})

    # row 2: heatmap | risk donut + alerts over time | top typologies
    r2 = ui.columns([2.05, 1.45, 1.35])
    p = r2[0].panel("map")
    metric_lbl = p.radio("Map shows", ["Alerts", "High-risk alerts", "Amount flagged"], "cc_map_metric")
    metric = {"Alerts": "alerts", "High-risk alerts": "high", "Amount flagged": "amount"}[metric_lbl]
    sd = D.by_state(cur, metric)
    p.html(head("India risk heatmap", "map", link(ctx, "dashboard", "Open district map")))
    p.chart(C.state_map(sd, metric, metric_lbl, h=430, fmt=D.fmt_inr if metric == "amount" else None), "map")
    lead = sd.iloc[0]
    p.html(f'<div class="hd-s">Brightest: <b style="color:#fff">{E(lead["show"])}</b> · glowing dots mark the top 5 states for {E(metric_lbl.lower())}.</div>')

    bc = D.band_counts(cur)
    p = r2[1].panel("donut")
    p.html(head("Alerts by risk level", None, link(ctx, "tm", "View all")))
    c1, c2 = p.columns([1, 1.1], vertical_alignment="center")
    c1.chart(C.donut(["High", "Medium", "Low"], [bc["High"], bc["Medium"], bc["Low"]], [T.BAND["High"], T.BAND["Medium"], T.BAND["Low"]],
                     f"{sum(bc.values()):,}", "Total", h=140), "donut")
    c2.html(legend([("High", bc["High"], T.BAND["High"]), ("Medium", bc["Medium"], T.BAND["Medium"]), ("Low", bc["Low"], T.BAND["Low"])]))
    p = r2[1].panel("aot")
    s = D.alerts_over_time(cur, ctx.days)
    kk = D.kpis(w, ctx.days, ctx.bands)[0]
    p.html(head("Alerts over time", None, link(ctx, "tm", "Open TM alerts")) +
           f'<div class="th"><b>{kk["value"]}</b>{delta_html(kk["delta"], unit="vs previous period")}</div>')
    p.chart(C.area(s.index, s.values, T.TEAL, h=128), "aot")

    p = r2[2].panel("typ")
    tt = D.top_typologies(cur)
    p.html(head("Top risky typologies", "list", link(ctx, "lab", "Test in Scenario lab")))
    p.html('<div class="hd-s" style="margin-bottom:4px">Average alert score per scenario, and how many of its alerts are high risk</div>')
    p.html(bars_html([(D.SHORT[r.typology], r.score, T.BAND[r.level], f"{r.level} · {r.high_share:.0f}%") for r in tt.itertuples()],
                     maxv=100, suffix=""))
    p.html(f'<div class="hd-s" style="margin-top:6px">{len(cur):,} alerts across {cur["typology"].nunique()} scenarios in {E(ctx.period)}</div>')

    # row 3: recent alerts | transaction feed | AI risk intelligence
    r3 = ui.columns([1.4, 1.5, 1.35])
    p = r3[0].panel("recent")
    rec = D.recent(cur, "", 6)
    p.html(head("Recent alerts", "alert", link(ctx, "desk", "Review in Review desk")))
    rows = [(f'<span class="tri">{T.icon("alert", 12)}</span>{E(r.alert_id)}', f'<span title="{E(r.typology)}">{E(r.type)}</span>', E(r.customer),
             f'<span class="dotsc" style="--c:{T.BAND[r.band]}">{r.score:.0f}</span>', f'<span class="m">{D.ago(r.ts, w.now).replace(" ago", "")}</span>')
            for r in rec.itertuples()]
    p.html(table(["Alert ID", "Type", "Customer", "Risk", "Age"], rows, right=(3, 4), wrap=(1,)) if rows else
           '<div class="hd-s">No alerts in this period and filter.</div>')

    def feed(fu):
        live = fu.toggle("Live updates", "cc_live", True) if fu.live else True
        st_ = _feed_state()
        if fu.live and live:
            st_["i"] += 1
            st_["rows"].insert(0, D.feed_row(st_["i"], datetime.now()))
            del st_["rows"][6:]
        now = datetime.now()
        rows = [(E(r["txn"]), E(r["customer"]), E(r["channel"]), D.fmt_inr(r["amount"]), pill(r["band"]),
                 f'<span class="m">{_secs_ago(r["at"], now)}</span>') for r in st_["rows"]]
        fu.html(head("Transaction monitoring", "card", ('<span class="live">Live feed</span>' if live else "") + link(ctx, "tm", "View all")))
        fu.html(table(["Transaction", "Customer", "Channel", "Amount", "Risk", "Time"], rows, right=(3, 5), wrap=(1,)))

    r3[1].panel("feed").fragment(feed, run_every="4s")

    p = r3[2].panel("ai")
    cases = D.explain_cases(w, cur)
    p.html(head("AI risk intelligence", "eye", link(ctx, "agent", "Open ARGUS Agent")))
    if cases:
        opt = p.select("Case", list(range(len(cases))), "cc_ai_case",
                       fmt=lambda i: f"{cases[i]['alert_id']} · score {cases[i]['score']}")
        p.html(ai_card(cases[opt], ctx))
    else:
        p.html('<div class="hd-s">No high-risk alerts in this period and filter.</div>')

    # row 4: customer risk | risk score trend | compliance | watchlist hits
    r4 = ui.columns([1.2, 1.3, 1.25, 1.05])
    p = r4[0].panel("cust")
    cb = D.band_counts(w.customers)
    p.html(head("Customer risk distribution", "user", link(ctx, "dashboard", "View all")))
    c1, c2 = p.columns([1, 1.1], vertical_alignment="center")
    c1.chart(C.donut(["High", "Medium", "Low"], [cb["High"], cb["Medium"], cb["Low"]], [T.BAND["High"], T.BAND["Medium"], T.BAND["Low"]],
                     f"{len(w.customers):,}", "Customers", h=150), "cust")
    c2.html(legend([("High", cb["High"], T.RED), ("Medium", cb["Medium"], T.AMBER), ("Low", cb["Low"], T.GREEN)]))

    p = r4[1].panel("trend")
    dd = w.daily.tail(30)
    cur_avg, prev_avg = dd["avg_score"].tail(15).mean(), dd["avg_score"].head(15).mean()
    p.html(head("Risk score trend", "pulse", link(ctx, "themis", "Tune in THEMIS")) +
           f'<div class="th">Average alert score · <b>{dd["avg_score"].iloc[-1]:.0f}</b>{delta_html(D.pct_change(cur_avg, prev_avg), unit="vs previous 15 days")}</div>')
    p.chart(C.area([d.strftime("%d %b") for d in dd["day"]], dd["avg_score"].round(1), T.TEAL, h=132, marker_last=True), "trend")

    p = r4[2].panel("comp")
    p.html(head("Compliance status", "check", link(ctx, "aegis", "Open AEGIS")))
    icons = ["user", "shield", "alert", "file"]
    p.html("".join(f'<div class="cb"><span class="ic">{T.icon(icons[i], 15)}</span><div><div class="nm">{E(n)}</div>'
                   f'<div class="bar"><i style="width:{v}%"></i></div></div><span class="v">{v:.1f}%</span><span class="d">↑ {d:.1f}</span></div>'
                   for i, (n, v, d, _) in enumerate(w.compliance)))

    p = r4[3].panel("watch")
    wd = w.daily.tail(8).head(7)
    tot, prev = int(wd["watch_hits"].sum()), int(w.daily.tail(15).head(7)["watch_hits"].sum())
    p.html(head("Watchlist hits", "shield", link(ctx, "screening", "Open screening")) +
           f'<div class="th"><b>{tot}</b>{delta_html(D.pct_change(tot, prev), unit="vs previous 7 days")}</div>')
    days = [pd.Timestamp(d).strftime("%a") for d in wd["day"]]
    p.chart(C.vbars(days, wd["watch_hits"], [T.TEAL] * 7, h=130), "watch")
    ui.html(FOOT.format(when=E(w.now.strftime("%d %b %Y, %H:%M"))))


def ai_card(c: dict, ctx: Ctx) -> str:
    pattern = {"Rapid pass-through (mule layering)": "Mule layering detected", "Many-to-one inflow (mule hub)": "Mule hub detected",
               "Structuring below reporting threshold": "Structuring detected", "AePS / ATM cash-out": "Fast cash-out detected",
               "Dormant account reactivation": "Dormant account woke up", "Round-tripping between linked accounts": "Round-tripping detected",
               "Sanctions name match": "Possible sanctions match", "PEP match": "Possible PEP"}[c["typology"]]
    reasons = "".join(f'<div class="r"><b>+{pts}</b><span>{E(name)}</span><span class="why">{E(txt)}</span></div>' for name, txt, pts in c["reasons"])
    parts = " + ".join([f"base {c['base']}"] + [str(p) for *_, p in c["reasons"]])
    return (f'<div class="ai"><div><div class="tt">{E(pattern)}</div>'
            f'<div class="tx">{E(c["customer"])} in {E(c["state"])}: {c["n_txn"]} transactions, {D.fmt_inr(c["amount"])} moved, '
            f'linked to {c["linked"]} other flagged accounts.</div>'
            f'<div class="cs"><span>Risk score</span><span style="color:#fff;font-weight:600">{c["score"]} / 100</span></div>'
            f'<div class="bar"><i style="width:{c["score"]}%"></i></div></div><div>{T.CUBE}</div></div>'
            f'<div class="rs">{reasons}<div class="sum">Why {c["score"]}: {parts} = {c["score"]}. A lead for review, not a verdict.</div></div>'
            f'<div style="margin-top:6px">{link(ctx, "desk", "Open investigation in Review desk")}</div>')


_FEED: dict = {}


def _feed_state() -> dict:
    try:
        import streamlit as st
        ss = st.session_state
        if "cc_feed" not in ss:
            now = datetime.now()
            ss["cc_feed"] = {"i": 6, "rows": [dict(D.feed_row(i, now), at=now - timedelta(seconds=8 * (6 - i))) for i in range(6, 0, -1)]}
        return ss["cc_feed"]
    except Exception:          # preview / tests outside a Streamlit run
        if not _FEED:
            now = datetime.now()
            _FEED.update({"i": 6, "rows": [dict(D.feed_row(i, now), at=now - timedelta(seconds=8 * (6 - i))) for i in range(6, 0, -1)]})
        return _FEED


def _secs_ago(t: datetime, now: datetime) -> str:
    s = (now - t).total_seconds()
    return "just now" if s < 5 else (f"{int(s)}s ago" if s < 60 else f"{int(s // 60)}m ago")


# ------------------------------------------------------------------ 2. Transaction monitoring
def tm_screen(ui, ctx: Ctx):
    d = X.tm(ctx.w, ctx.days, ctx.bands)
    screen_head(ui, "Transaction monitoring", f"Alert analytics and investigation performance · {ctx.period}",
                link(ctx, "tm") + " &nbsp; " + link(ctx, "lab"))
    kpi_row(ui, ctx, d["kpis"], links={"alerts": "tm", "str": "desk", "high": "themis"})
    r = ui.columns([1.25, 1, 1])
    p = r[0].panel("tm_scen")
    sc = d["scenarios"]
    tot = sc.sum() or 1
    p.html(head("Alerts by scenario", "list", link(ctx, "lab", "Test in Scenario lab")))
    p.html(bars_html([(D.SHORT[n], v / tot * 100, T.BLUE) for n, v in sc.items()], maxv=max(sc / tot * 100)))
    p = r[1].panel("tm_band")
    b = d["bands"]
    p.html(head("Alerts by risk level"))
    c1, c2 = p.columns([1, 1.1], vertical_alignment="center")
    c1.chart(C.donut(["High", "Medium", "Low"], [b["High"], b["Medium"], b["Low"]], [T.BAND["High"], T.BAND["Medium"], T.BAND["Low"]],
                     f"{b['High'] / max(sum(b.values()), 1) * 100:.0f}%", "High risk", h=160), "tm_band")
    c2.html(legend([("High", b["High"], T.RED), ("Medium", b["Medium"], T.AMBER), ("Low", b["Low"], T.GREEN)]))
    p = r[2].panel("tm_tat")
    tat = d["tat"].tail(ctx.days)
    p.html(head("Investigation TAT", None, link(ctx, "desk", "Open Review desk")) +
           f'<div class="th"><b>{d["tat_avg"]:.1f} hrs</b>average time to decide (target 48 hrs)</div>')
    p.chart(C.area([pd.Timestamp(x).strftime("%d %b") for x in tat.index], tat.values.round(1), T.GREEN, h=150, ysuffix=" hrs"), "tm_tat")
    r = ui.columns([1, 1.5])
    p = r[0].panel("tm_age")
    ag = d["ageing"]
    p.html(head("Open alert ageing") + '<div class="hd-s">Open alerts by days since they were raised</div>')
    p.chart(C.vbars(ag.index.astype(str), ag.values, [T.BLUE, T.BLUE, T.TEAL, T.AMBER, T.RED], h=200, text=[f"{v:,}" for v in ag.values]), "tm_age")
    p = r[1].panel("tm_eff")
    p.html(head("Scenario effectiveness", "check", link(ctx, "themis", "Tune thresholds in THEMIS")))
    rows = [(E(D.SHORT[x.typology]), f"{x.alerts:,}", f"{x.cases:,}",
             f'<span style="color:{T.RED if x.fp >= 85 else (T.AMBER if x.fp >= 70 else T.GREEN)};font-weight:600">{x.fp:.0f}%</span>')
            for x in d["eff"].itertuples()]
    p.html(table(["Scenario", "Alerts", "Cases", "False positive %"], rows, right=(1, 2, 3)))
    p.html('<div class="hd-s" style="margin-top:6px">A scenario with a high false positive rate is a candidate for tuning; '
           'test the new threshold below the line before changing it.</div>')
    ui.html(FOOT.format(when=E(ctx.w.now.strftime("%d %b %Y, %H:%M"))))


# ------------------------------------------------------------------ 3. Cyber fraud and mule accounts
def mule_screen(ui, ctx: Ctx):
    d = X.mule(ctx.w, ctx.days)
    screen_head(ui, "Cyber fraud and mule accounts", f"Complaint intelligence and mule detection · {ctx.period}",
                link(ctx, "dashboard") + " &nbsp; " + link(ctx, "agent"))
    kpi_row(ui, ctx, d["kpis"], links={"str": "dashboard", "txns": "agent"})
    r = ui.columns([1, 1.45])
    p = r[0].panel("mu_ch")
    ch = d["channels"]
    cols = [T.TEAL, T.BLUE, T.AMBER, T.VIOLET, T.ORANGE, T.GREEN]
    p.html(head("Fraud by channel", "card"))
    c1, c2 = p.columns([1, 1.1], vertical_alignment="center")
    c1.chart(C.donut([n for n, _ in ch], [v for _, v in ch], cols, f"{ch[0][1]}%", ch[0][0], h=170), "mu_ch")
    c2.html(legend([(n, v, c) for (n, v), c in zip(ch, cols)]))
    p.html(head("Top fraud types (share of complaints)", "list"))
    p.html(bars_html([(n, v, T.BLUE) for n, v in d["types"].items()]))
    p = r[1].panel("mu_map")
    dist = X.district_heat(ctx.w, C.districts())
    top = dist.sort_values("mules", ascending=False).head(5)
    p.html(head("Mule account hotspots by district", "map", link(ctx, "dashboard", "Open district map")))
    p.chart(C.district_map(dist, h=330), "mu_map")
    p.html('<div class="hd-s">Hottest districts: ' + ", ".join(f"<b style='color:#fff'>{E(x.district)}</b> ({x.mules})" for x in top.itertuples()) + "</div>")
    r = ui.columns([1.1, 1.3])
    p = r[0].panel("mu_net")
    n = d["net"]
    p.html(head("Mule network map", "eye", link(ctx, "dashboard", "Open hub profiles")))
    p.chart(C.network(n["nodes"], n["edges"], h=270), "mu_net")
    p.html('<div class="hd-s">Victims pay first-layer mules, which feed a hub; the hub cashes out. Three hubs share accounts.</div>')
    p = r[1].panel("mu_trend")
    m = [x.strftime("%b") for x in d["months"]]
    p.html(head("Fraud trend (12 months)", "pulse"))
    p.chart(C.lines(m, {"Complaints": (d["comp"], T.BLUE), "Reported loss (₹ lakh)": ((d["loss"] / 1e5).round(1), T.RED)},
                    h=280, secondary="Reported loss (₹ lakh)"), "mu_trend")
    ui.html(FOOT.format(when=E(ctx.w.now.strftime("%d %b %Y, %H:%M"))))


# ------------------------------------------------------------------ 4. Sanctions screening
def sanctions_screen(ui, ctx: Ctx):
    d = X.sanctions(ctx.w, ctx.days)
    screen_head(ui, "Sanctions screening", f"Screening coverage and alert management · {ctx.period}", link(ctx, "screening"))
    kpi_row(ui, ctx, d["kpis"], links={"alerts": "screening", "high": "screening"})
    r = ui.columns([1, 1, 1])
    p = r[0].panel("sa_list")
    p.html(head("Alerts by list", "list", link(ctx, "screening", "See the lists")))
    p.html(bars_html([(n, v, T.BLUE) for n, v in d["lists"]]))
    p.html(head("List update status", "check"))
    p.html("".join(f'<div class="cb" style="grid-template-columns:22px 1fr auto"><span style="color:{T.GREEN}">✓</span>'
                   f'<div class="nm" style="margin:0">{E(nme)}</div><span class="d" style="color:{T.MUTED}">updated {h}h ago</span></div>'
                   for nme, h in d["updated"]))
    p = r[1].panel("sa_match")
    mt = d["match"]
    cols = [T.TEAL, T.BLUE, T.AMBER, T.VIOLET]
    p.html(head("How alerts matched", None, link(ctx, "screening", "Tune the threshold")))
    c1, c2 = p.columns([1, 1.1], vertical_alignment="center")
    c1.chart(C.donut([n for n, _ in mt], [v for _, v in mt], cols, f"{mt[1][1]}%", "Fuzzy", h=170), "sa_match")
    c2.html(legend([(n, v, c) for (n, v), c in zip(mt, cols)]))
    ag = d["ageing"]
    p.html(head("Open sanctions alert ageing"))
    p.chart(C.vbars(ag.index.astype(str), ag.values, [T.TEAL, T.AMBER, T.RED], h=140, text=[str(v) for v in ag.values]), "sa_age")
    p = r[2].panel("sa_trend")
    dl = d["daily"].tail(ctx.days)
    p.html(head("Sanctions alerts trend", "pulse"))
    p.chart(C.area([pd.Timestamp(x).strftime("%d %b") for x in dl.index], dl.values, T.RED, h=230), "sa_trend")
    hi = int(ctx.w.alerts.query("typology == 'Sanctions name match' and status == 'Open' and band == 'High'").shape[0])
    p.html(f'<div class="ai" style="grid-template-columns:1fr"><div class="tt" style="color:{T.RED}">⚠ {hi} high-score matches waiting</div>'
           f'<div class="tx">Held for review in the alert review screen. Nothing is frozen or reported automatically.</div></div>')
    ui.html(FOOT.format(when=E(ctx.w.now.strftime("%d %b %Y, %H:%M"))))


# ------------------------------------------------------------------ 5. KYC / EDD
def kyc_screen(ui, ctx: Ctx):
    d = X.kyc(ctx.w)
    screen_head(ui, "KYC, EDD and customer risk", "Customer risk on the fictional bank · no live KYC system behind this screen",
                link(ctx, "screening", "Open screening customers"))
    kpi_row(ui, ctx, d["kpis"], unit="vs last quarter")
    r = ui.columns([1, 1, 1])
    p = r[0].panel("ky_dist")
    b = d["bands"]
    p.html(head("Customer risk distribution", "user"))
    c1, c2 = p.columns([1, 1.1], vertical_alignment="center")
    c1.chart(C.donut(["Low", "Medium", "High"], [b["Low"], b["Medium"], b["High"]], [T.GREEN, T.AMBER, T.RED],
                     f"{b['Low'] / max(sum(b.values()), 1) * 100:.0f}%", "Low risk", h=170), "ky_dist")
    c2.html(legend([("Low", b["Low"], T.GREEN), ("Medium", b["Medium"], T.AMBER), ("High", b["High"], T.RED)]))
    p = r[1].panel("ky_edd")
    p.html(head("EDD status (high-risk customers)", "check"))
    tot = sum(v for _, v in d["edd"]) or 1
    p.html(bars_html([(n, v / tot * 100, c) for (n, v), c in zip(d["edd"], [T.GREEN, T.AMBER, T.RED])], maxv=100))
    p.html(head("High-risk share by segment", "list"))
    p.html(bars_html([(n, v, T.ORANGE) for n, v in d["seg"].items()]))
    p = r[2].panel("ky_due")
    p.html(head("Periodic reviews falling due", "pulse"))
    p.chart(C.vbars([m.strftime("%b") for m in d["months"]], d["due"], [T.BLUE] * 6, h=190, text=[str(v) for v in d["due"]]), "ky_due")
    p.html(f'<div class="rs"><div class="r one"><b style="color:{T.RED}">!</b>{d["edd"][2][1]} high-risk customers have EDD overdue</div>'
           f'<div class="r one"><b style="color:{T.AMBER}">!</b>Pvt Ltd and Trust customers carry the highest risk share</div></div>')
    ui.html(FOOT.format(when=E(ctx.w.now.strftime("%d %b %Y, %H:%M"))))


# ------------------------------------------------------------------ 6. Investigations and cases
def cases_screen(ui, ctx: Ctx):
    d = X.cases(ctx.w, ctx.days)
    screen_head(ui, "Investigations and case management", f"Case workflow and quality · {ctx.period}",
                link(ctx, "desk") + " &nbsp; " + link(ctx, "aegis"))
    kpi_row(ui, ctx, d["kpis"], links={"txns": "desk", "str": "desk", "score": "aegis"})
    r = ui.columns([1.1, 1, 1])
    p = r[0].panel("cs_age")
    ag = d["ageing"]
    p.html(head("Open case ageing"))
    p.chart(C.vbars(ag.index.astype(str), ag.values, [T.BLUE, T.TEAL, T.AMBER, T.RED], h=200, text=[str(v) for v in ag.values]), "cs_age")
    p = r[1].panel("cs_prio")
    pr = d["prio"]
    cols = [T.RED, T.ORANGE, T.AMBER, T.TEAL]
    p.html(head("Open cases by priority"))
    c1, c2 = p.columns([1, 1.1], vertical_alignment="center")
    c1.chart(C.donut([n for n, _ in pr], [v for _, v in pr], cols, f"{pr[0][1] + pr[1][1]}%", "Critical + high", h=180), "cs_prio")
    c2.html(legend([(n, v, c) for (n, v), c in zip(pr, cols)]))
    p = r[2].panel("cs_flow")
    p.html(head("Case workflow (open cases by stage)", "check", link(ctx, "desk", "Work the queue")))
    p.html(bars_html([(n, v, T.TEAL) for n, v in d["stages"]], suffix=""))
    p.html(head("How closed cases ended"))
    p.html(bars_html([(n, v, c) for (n, v), c in zip(d["disp"], [T.GREEN, T.AMBER, T.RED, T.VIOLET])], maxv=100))
    p = ui.panel("cs_trend")
    p.html(head("Cases opened and closed per week", "pulse"))
    p.chart(C.lines([x.strftime("%d %b") for x in d["weeks"]], {"Opened": (d["opened"], T.BLUE), "Closed": (d["closed"], T.GREEN)}, h=210), "cs_trend")
    ui.html(FOOT.format(when=E(ctx.w.now.strftime("%d %b %Y, %H:%M"))))


# ------------------------------------------------------------------ 7. Geographic risk
def geo_screen(ui, ctx: Ctx):
    cur, _ = D.window(ctx.w, ctx.days, ctx.bands)
    sd = D.by_state(cur, "alerts")
    flows = X.corridors(ctx.w)
    screen_head(ui, "Geographic risk and money corridors", f"Where alerts come from and where layered money moves · {ctx.period}",
                link(ctx, "dashboard", "Open district map"))
    r = ui.columns([1.7, 1])
    p = r[0].panel("ge_map")
    p.html(head("Alert heatmap and inter-state corridors", "map"))
    p.chart(C.corridor_map(sd, flows, h=470), "ge_map")
    p.html('<div class="hd-s">Orange lines: the made-up corridors where money from complaints moves next; thicker means a bigger share.</div>')
    p = r[1].panel("ge_top")
    t = sd.head(8)
    p.html(head("Top states by average alert score", "list"))
    t2 = sd[sd["alerts"] >= 10].sort_values("score", ascending=False).head(6)
    p.html(bars_html([(x.show, x.score, T.BAND[D.band(x.score)], f"{int(x.alerts)} alerts") for x in t2.itertuples()], maxv=100, suffix=""))
    p.html(head("Inter-state corridors", "pulse"))
    p.html(bars_html([(f"{D.MAP_TO_SHOW.get(a, a)} → {D.MAP_TO_SHOW.get(b, b)}", v, T.AMBER) for a, b, v in flows[:5]]))
    p = r[1].panel("ge_reg")
    rg = X.regions(sd)
    cols = [T.TEAL, T.BLUE, T.AMBER, T.VIOLET, T.ORANGE, T.GREEN]
    p.html(head("Alerts by region"))
    c1, c2 = p.columns([1, 1.1], vertical_alignment="center")
    c1.chart(C.donut(list(rg.index), list(rg.values), cols[:len(rg)], f"{rg.iloc[0] / rg.sum() * 100:.0f}%", rg.index[0], h=170), "ge_reg")
    c2.html(legend([(n, int(v), c) for (n, v), c in zip(rg.items(), cols)]))
    ui.html(FOOT.format(when=E(ctx.w.now.strftime("%d %b %Y, %H:%M"))))


# ------------------------------------------------------------------ 8. Control testing
def controls_screen(ui, ctx: Ctx):
    d = X.controls(ctx.w)
    screen_head(ui, "Control testing and audit", "Control effectiveness and assurance · last 12 months",
                link(ctx, "aegis") + " &nbsp; " + link(ctx, "themis"))
    kpi_row(ui, ctx, d["kpis"], unit="vs last year")
    r = ui.columns([1.35, 1])
    p = r[0].panel("co_heat")
    p.html(head("Control effectiveness heatmap (% of tests passed)", "check", link(ctx, "aegis", "See sign-offs")))
    p.chart(C.heat(d["heat"], d["quarters"], d["areas"], h=270), "co_heat")
    p = r[1].panel("co_trend")
    p.html(head("Audit findings trend", "pulse"))
    p.chart(C.lines([m.strftime("%b") for m in d["months"]], {"Opened": (d["opened"], T.RED), "Closed": (d["closed"], T.GREEN)}, h=180), "co_trend")
    p.html(head("Top issues", "alert"))
    p.html('<div class="rs">' + "".join(f'<div class="r one"><b style="color:{T.RED}">●</b>{E(i)}</div>' for i in d["issues"]) + "</div>")
    ui.html(FOOT.format(when=E(ctx.w.now.strftime("%d %b %Y, %H:%M"))))


# ------------------------------------------------------------------ 9. AI risk score model
def model_screen(ui, ctx: Ctx):
    thr = 80
    d = X.model(ctx.w, thr)
    screen_head(ui, "AI risk score: how well it works", "Measured on a labelled synthetic test set of 4,000 accounts (8% are mules)",
                link(ctx, "dashboard") + " &nbsp; " + link(ctx, "themis"))
    kpi_row(ui, ctx, d["kpis"], unit="")
    r = ui.columns([1, 1, 1])
    p = r[0].panel("mo_roc")
    p.html(head("How well the score separates mules", "eye"))
    p.chart(C.roc(d["fpr"], d["tpr"], d["auc"], h=250), "mo_roc")
    p = r[1].panel("mo_hist")
    p.html(head("Score spread: mules against genuine accounts", "pulse"))
    p.chart(C.score_hist(d["score"], d["y"], thr, h=250), "mo_hist")
    p = r[2].panel("mo_thr")
    p.html(head("Precision and recall at each threshold", None, link(ctx, "themis", "Tune in THEMIS")))
    p.chart(C.lines([str(t) for t in d["ths"]], {"Precision %": (np.round(d["pr"], 1), T.TEAL), "Recall %": (np.round(d["rc"], 1), T.AMBER)}, h=250, ysuffix="%"), "mo_thr")
    r = ui.columns([1.3, 1])
    p = r[0].panel("mo_fac")
    p.html(head("What drives the score (share of points across flagged accounts)", "list"))
    p.html(bars_html([(n, v * 100, T.VIOLET) for n, v in d["factors"]]))
    p.html('<div class="hd-s" style="margin-top:6px">Every point in a score comes from one of these named reasons, '
           'so each flagged account can be explained line by line.</div>')
    p = r[1].panel("mo_warn")
    c = d["counts"]
    p.html(head(f"At threshold {thr}", "check"))
    p.html(table(["", "Flagged", "Not flagged"], [("<b>Mule</b>", f"{c['tp']:,}", f"{c['fn']:,}"),
                                                  ("<b>Genuine</b>", f"{c['fp']:,}", f"{c['tn']:,}")], right=(1, 2)))
    p.html(head("Early warning signs", "alert"))
    p.html('<div class="rs">' + "".join(f'<div class="r one"><b style="color:{T.RED}">●</b>{E(x)}</div>' for x in d["warn"]) + "</div>")
    ui.html(FOOT.format(when=E(ctx.w.now.strftime("%d %b %Y, %H:%M"))))


SCREENS = [
    ("Command Center", "eye", overview),
    ("Transaction monitoring", "pulse", tm_screen),
    ("Cyber fraud and mules", "card", mule_screen),
    ("Sanctions screening", "shield", sanctions_screen),
    ("KYC and customer risk", "user", kyc_screen),
    ("Investigations and cases", "file", cases_screen),
    ("Geographic risk", "map", geo_screen),
    ("Control testing", "check", controls_screen),
    ("AI risk score", "list", model_screen),
]
