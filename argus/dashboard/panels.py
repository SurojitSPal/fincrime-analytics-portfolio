"""Phase 10 panels for the Dashboard tab (executive layout, in the style of a classic BI dashboard).

Every number comes from the loaded file. Data helpers return small tables; chart helpers return plotly figures.
Inputs: ds (engine.Dataset), v (engine.build_view output for the filtered complaints), ids (filtered complaint IDs).
Money is in rupees inside the tables and shown in the user's unit (lakh or crore) on screen.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import charts as C
import theme as T

GOLD_T = T.GOLD_T              # panel titles, as in the reference
PANEL_H = 300                 # every chart panel on the Dashboard tab is this tall, so rows line up
LINKED, NOT_LINKED = "#FFB25B", "#8E6CEF"   # hub-linked vs not hub-linked, used in every panel the same way


def _panel(fig, title, h=300, legend=False):
    fig = C._base(fig, None, h, legend)
    fig.update_layout(title=dict(text=title, x=0.01, y=0.97, font=dict(color=GOLD_T, size=14)), margin=dict(l=10, r=10, t=40, b=10),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    return fig


# ------------------------------------------------------------------ calculated tables
def filtered_hops(ds, ids):
    return ds.hops[ds.hops["complaint_id"].isin(set(ids))]


def kpis(ds, v):
    """Six headline numbers. See DASHBOARD_GUIDE.md section 4 for the formulas."""
    c = v["complaints"]
    k = v["kpi"]
    all_n = len(ds.complaints)
    linked = int(c["hub_linked"].sum())
    hubs_touched = int((v["hubs"]["complaints"] > 0).sum())
    out = {
        "complaints": (len(c), f"{len(c) / all_n * 100:.0f}% of {all_n:,} in file" if all_n else ""),
        "loss": (k["loss"], f"avg ₹ {k['loss'] / len(c):,.0f} per complaint" if len(c) else ""),
        "linked": (linked, f"{linked / len(c) * 100:.1f}% of complaints" if len(c) else ""),
        "linked_loss": (k["hub_linked_loss_share"], "of the disputed amount" if v.get("ncrp") else "of reported loss"),
        "hubs": (hubs_touched, f"of {k['hubs']:,} probable hubs in file"),
        "receivers": (k["receiving_accounts"], f"{k['avg_layers']:.1f} transfers per complaint"),
    }
    if v.get("ncrp"):
        out["receivers"] = (k["receiving_accounts"], f"{k.get('records', 0) / max(len(c), 1):.1f} records per complaint")
    return out


def loss_bands(v, width):
    """Complaints per loss band. width in rupees. Returns band start, end, label, complaints, hub-linked."""
    c = v["complaints"].dropna(subset=["loss"])
    if c.empty:
        return pd.DataFrame(columns=["lo", "hi", "label", "complaints", "linked"])
    b = (c["loss"] // width).astype(int)
    g = c.assign(b=b).groupby("b").agg(complaints=("complaint_id", "count"), linked=("hub_linked", "sum")).reset_index()
    full = pd.DataFrame({"b": range(int(b.min()), int(b.max()) + 1)}).merge(g, on="b", how="left").fillna(0)
    full["lo"] = full["b"] * width
    full["hi"] = full["lo"] + width
    full["label"] = [f"{lo / 1000:,.0f}k" for lo in full["lo"]]
    return full[["lo", "hi", "label", "complaints", "linked"]]


def state_channel_table(ds, v, ids):
    """Rows = victim state, columns = payment channel, cell = complaints with at least one transfer on that channel."""
    h = filtered_hops(ds, ids)[["complaint_id", "channel"]].drop_duplicates()
    c = v["complaints"][["complaint_id", "state"]].dropna(subset=["state"])
    m = h.merge(c, on="complaint_id")
    if m.empty:
        return pd.DataFrame()
    t = m.pivot_table(index="state", columns="channel", values="complaint_id", aggfunc="nunique", fill_value=0)
    order = m.groupby("channel")["complaint_id"].nunique().sort_values(ascending=False).index
    t = t[order]
    t["Complaints"] = c.groupby("state")["complaint_id"].nunique().reindex(t.index).fillna(0).astype(int)
    t = t.sort_values("Complaints", ascending=False)
    tot = pd.DataFrame([[m[m["channel"] == ch]["complaint_id"].nunique() for ch in order] + [c["complaint_id"].nunique()]],
                       columns=list(order) + ["Complaints"], index=["Grand total"])
    out = pd.concat([t, tot])
    out.index.name = "Victim state"
    return out


def depth_groups(ds, v, ids):
    """Complaints grouped by how deep the trail goes, split hub-linked / not.
    NCRP file: by the deepest layer recorded. Transfer list: by the number of transfers."""
    c = v["complaints"]
    if v.get("ncrp"):
        d = c["max_layer"].fillna(0)
        bins = [(-99, 1, "Up to layer 1"), (2, 2, "Layer 2"), (3, 3, "Layer 3"), (4, 4, "Layer 4"), (5, 10 ** 6, "Layer 5+")]
    else:
        h = filtered_hops(ds, ids)
        d = c["complaint_id"].map(h.groupby("complaint_id").size()).fillna(0)
        bins = [(0, 2, "1-2 transfers"), (3, 3, "3 transfers"), (4, 4, "4 transfers"), (5, 5, "5 transfers"), (6, 10 ** 6, "6+ transfers")]
    rows = []
    for lo, hi, lab in bins:
        s_ = c[(d >= lo) & (d <= hi)]
        rows.append({"group": lab, "complaints": len(s_), "linked": int(s_["hub_linked"].sum())})
    return pd.DataFrame(rows)


LAYER_NAMES = ["Layer 0", "Layer 1", "Layer 2", "Layer 3", "Layer 4+"]


def layer_counts(ds, v):
    """Records, complaints and money per layer bucket (0, 1, 2, 3, 4+). NCRP file: the file's own Layers column.
    Transfer list: the hop number (Layer 0 is the victim's side, which a transfer list has no row for)."""
    if v.get("ncrp") and v.get("rows") is not None:
        r = v["rows"].dropna(subset=["layer"])
        lay, amt, disp, cid = r["layer"].astype(int), r["amount"], r["disputed"], r["complaint_id"]
        onward = r["onward_amount"]
    else:
        h = filtered_hops(ds, v["complaints"]["complaint_id"])
        lay, amt, disp, cid, onward = h["seq"].astype(int), h["amount"], pd.Series(np.nan, index=h.index), h["complaint_id"], \
            pd.Series(np.nan, index=h.index)
    b = lay.clip(lower=0).where(lay < 4, 4)
    df = pd.DataFrame({"b": b, "amount": amt, "disputed": disp, "cid": cid, "onward": onward})
    g = df.groupby("b").agg(records=("cid", "size"), complaints=("cid", "nunique"), amount=("amount", "sum"),
                            disputed=("disputed", "sum"), onward=("onward", "sum"))
    g = g.reindex(range(5), fill_value=0).reset_index().rename(columns={"index": "b"})
    g["layer"] = LAYER_NAMES
    return g


ACTION_GROUP_ORDER = ["Held", "Moved on", "Cashed out", "Sent back (reassigned)", "Other / no money action", "No action recorded"]
_ACTION_MAP = None


def action_group(a):
    """'Transaction put on hold' -> 'Held', using reference/ncrp_action_groups.csv (edit that file to change groups)."""
    global _ACTION_MAP
    if _ACTION_MAP is None:
        t = pd.read_csv(C.Path(__file__).resolve().parent / "reference" / "ncrp_action_groups.csv", keep_default_na=False)
        _ACTION_MAP = {str(x).strip().lower(): g.strip() for x, g in zip(t["action"], t["group"])}
    if a is None or (not isinstance(a, str) and pd.isna(a)) or not str(a).strip():
        return "No action recorded"
    k = str(a).strip().lower()
    if k in _ACTION_MAP:
        return _ACTION_MAP[k]
    if "hold" in k or "freez" in k or "lien" in k:
        return "Held"
    if "money transfer" in k:
        return "Moved on"
    if any(w in k for w in ("atm", "withdraw", "aeps", "aadhaar", "pos", "cheque", "cash")):
        return "Cashed out"
    if "reassign" in k:
        return "Sent back (reassigned)"
    return "Other / no money action"


def subcat_table(v):
    """One row per sub category of complaint (or modus operandi, or state when the file has neither)."""
    c = v["complaints"]
    for col, name in (("subcategory", "Sub category of complaint"), ("modus", "Modus operandi"), ("state", "Victim state")):
        if col in c and c[col].notna().any():
            break
    else:
        return pd.DataFrame(), None
    d = c.assign(_k=c[col].fillna("(not recorded)"))
    t = d.groupby("_k").agg(Complaints=("complaint_id", "count"), Records=("records", "sum"), Loss=("loss", "sum"),
                            HubLinked=("hub_linked", "sum"), Deepest=("max_layer", "mean"))
    t = t.sort_values("Complaints", ascending=False)
    tot = pd.DataFrame({"Complaints": [len(d)], "Records": [d["records"].sum()], "Loss": [d["loss"].sum()],
                        "HubLinked": [d["hub_linked"].sum()], "Deepest": [d["max_layer"].mean()]}, index=["Grand total"])
    t = pd.concat([t, tot])
    t["Hub-linked %"] = np.where(t["Complaints"] > 0, t["HubLinked"] / t["Complaints"] * 100, 0.0)
    t.index.name = name
    return t, col


# ------------------------------------------------------------------ KPI band (HTML)
def band_html(items):
    """One row of headline cells from (label, value, small line) tuples. Values may hold HTML (for the unit tag)."""
    cells = "".join(f'<div class="kb-i"><div class="kb-l" title="{l}">{l}</div><div class="kb-v">{val}</div><div class="kb-s">{s}</div></div>'
                    for l, val, s in items)
    return f'<div class="kb">{cells}</div>'


def kpi_band_html(kp, unit, ncrp=False):
    def money_html(x):
        num, lab = C.UNITS[unit][0], C.UNITS[unit][1].split()[1]
        return f'₹{x / num:,.1f}<span class="kb-u">{lab}</span>'
    items = [("Complaints", f"{kp['complaints'][0]:,}", kp["complaints"][1]),
             ("Disputed amount" if ncrp else "Reported loss", money_html(kp["loss"][0]), kp["loss"][1]),
             ("Hub-linked complaints", f"{kp['linked'][0]:,}", kp["linked"][1]),
             ("Amount reaching hubs" if ncrp else "Loss reaching hubs", f"{kp['linked_loss'][0]:.1f}%", kp["linked_loss"][1]),
             ("Hubs in view", f"{kp['hubs'][0]:,}", kp["hubs"][1]),
             ("Receiving accounts", f"{kp['receivers'][0]:,}", kp["receivers"][1])]
    return band_html(items)


# ------------------------------------------------------------------ charts
def channel_donut(v, unit):
    c = v["channels"]
    if c.empty:
        return C.empty("No channel column")
    div = C.UNITS[unit][0]
    cols = ["#2F6BFF", "#22C7FF", "#8E6CEF", "#FFB25B", "#4FE3A1", "#F472B6", "#FF6B7A"]
    # Layout: the donut on the left, values in the legend on the right, so no label can overlap or be cut off.
    vals = c["amount"] / div
    names = [f"{ch} · {val:,.1f} ({val / vals.sum() * 100:.1f}%)" for ch, val in zip(c["channel"], vals)]
    fig = go.Figure(go.Pie(labels=names, values=vals, hole=0.58, sort=False, direction="clockwise",
                           marker=dict(colors=cols[:len(c)], line=dict(color=T.PANEL, width=2)),
                           texttemplate="%{percent:.0%}", textposition="inside", textfont=dict(color="#0B1530", size=11),
                           customdata=c["hops"], hovertemplate="%{label}<br>%{value:,.2f} " + C.UNITS[unit][1] +
                           "<br>%{customdata} transfers<extra></extra>", domain=dict(x=[0, 1], y=[0.42, 1])))
    fig.add_annotation(x=0.5, y=0.71, xref="paper", yref="paper", xanchor="center", yanchor="middle", showarrow=False,
                       text=f"<b>{C.money(c['amount'].sum(), unit, 0)}</b><br><span style='font-size:11px;color:{T.MUTED}'>moved</span>",
                       font=dict(size=13, color=T.TEXT))
    fig = _panel(fig, f"Money by channel ({C.UNITS[unit][1]})", PANEL_H, legend=True)
    fig.update_layout(legend=dict(orientation="v", x=0.02, y=0.38, xanchor="left", yanchor="top", font=dict(color=T.TEXT, size=11),
                                  itemclick=False, itemdoubleclick=False))
    return fig


def loss_band_bars(bands, width, selected=None):
    if bands.empty:
        return C.empty("No loss column")
    cols = ["#E3B5E8" if (selected is not None and lo == selected) else None for lo in bands["lo"]]
    shade = np.interp(bands["complaints"], [0, max(bands["complaints"].max(), 1)], [0.35, 1.0])
    base = [f"rgba(196,120,200,{s:.2f})" for s in shade]
    fig = go.Figure(go.Bar(x=bands["label"], y=bands["complaints"], marker=dict(color=[c or b for c, b in zip(cols, base)],
                                                                               line=dict(color="#F0D6F3", width=[2 if c else 0 for c in cols])),
                           text=bands["complaints"].astype(int), textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT, size=11),
                           customdata=np.c_[bands["lo"], bands["hi"], bands["linked"]],
                           hovertemplate="Loss ₹ %{customdata[0]:,.0f} to ₹ %{customdata[1]:,.0f}<br>%{y} complaints<br>"
                           "%{customdata[2]} hub-linked<br><i>Click to filter the dashboard</i><extra></extra>"))
    fig.update_layout(clickmode="event+select", bargap=0.12)
    fig.update_xaxes(title=f"Reported loss per complaint (₹, bands of {width / 1000:,.0f}k)", tickangle=0)
    fig.update_yaxes(visible=False)
    return _panel(fig, "No. of complaints by loss band", 330)


def top_hub_bars(v, unit, show_ids, n=10):
    h = v["hubs"][v["hubs"]["received"] > 0].sort_values("received", ascending=False).head(n).iloc[::-1]
    if h.empty:
        return C.empty("No hub received money from these complaints")
    div = C.UNITS[unit][0]
    lab = h["account_id"] if show_ids else h["hub_label"]
    fig = go.Figure(go.Bar(y=lab, x=h["received"] / div, orientation="h", marker=dict(color=[C.score_colour(x) for x in h["mule_hub_score"]]),   # the risk colour set
                           text=[f"{x / div:,.1f}" for x in h["received"]], textposition="outside", cliponaxis=False,
                           textfont=dict(color=T.TEXT, size=11), customdata=np.c_[h["complaints"], h["mule_hub_score"], h["hub_label"]],
                           hovertemplate="%{y}<br>Received %{x:,.2f}<br>Complaints %{customdata[0]}<br>Score %{customdata[1]:.1f}"
                           "<br><i>Click to open the hub profile</i><extra></extra>"))
    fig.update_layout(clickmode="event+select")
    fig.update_xaxes(visible=False)
    return _panel(fig, f"Top {n} hubs by money received ({C.UNITS[unit][1]})", PANEL_H)


def depth_donuts(dg, ncrp=False):
    """Five donuts on one exact grid: equal widths, equal gaps, number in the centre, two-line label under each."""
    groups = dg.reset_index(drop=True)
    if groups["complaints"].sum() == 0:
        return C.empty("No transfers")
    n = len(groups)
    gap = 0.035
    w = (1 - gap * (n - 1)) / n
    fig = go.Figure()
    for i, r in groups.iterrows():
        x0 = i * (w + gap)
        cx = x0 + w / 2
        nl = r["complaints"] - r["linked"]
        vals = [r["linked"], nl] if r["complaints"] else [0, 1]
        fig.add_trace(go.Pie(values=vals, labels=["Hub-linked", "Not hub-linked"], hole=0.64, sort=False, direction="clockwise",
                             domain=dict(x=[x0, x0 + w], y=[0.30, 1.0]), rotation=0,
                             marker=dict(colors=[LINKED, NOT_LINKED] if r["complaints"] else ["#2A3B6E", "#2A3B6E"],
                                         line=dict(color=T.PANEL, width=2)), textinfo="none",
                             hovertemplate=f"{r['group']}<br>%{{label}}: %{{value}} (%{{percent}} of the group)<extra></extra>",
                             showlegend=(i == 0)))
        fig.add_annotation(x=cx, y=0.65, xref="paper", yref="paper", xanchor="center", yanchor="middle", showarrow=False,
                           text=f"<b>{int(r['complaints']):,}</b>", font=dict(size=16, color=T.TEXT))
        rate = r["linked"] / r["complaints"] * 100 if r["complaints"] else 0
        fig.add_annotation(x=cx, y=0.22, xref="paper", yref="paper", xanchor="center", yanchor="top", showarrow=False, align="center",
                           text=f"<b style='color:{GOLD_T}'>{r['group']}</b><br><span style='color:{LINKED}'>{rate:.0f}% linked</span>",
                           font=dict(size=11, color=T.TEXT))
    title = "Hub-linked share by deepest layer (centre = complaints)" if ncrp else "Hub-linked share by trail length (centre = complaints)"
    fig = _panel(fig, title, PANEL_H, legend=True)
    fig.update_layout(margin=dict(l=6, r=6, t=56, b=6),
                      legend=dict(orientation="h", x=1, y=1.0, xanchor="right", yanchor="bottom", font=dict(color=T.MUTED, size=11),
                                  itemclick=False, itemdoubleclick=False))
    return fig


def action_donut(v):
    """What happened to the money at each record (NCRP Action), grouped."""
    r = v.get("rows")
    if r is None or r["action"].isna().all():
        return C.empty("No Action column in the file")
    g = r["action"].map(action_group).value_counts().reindex(ACTION_GROUP_ORDER).dropna()
    g = g[g > 0]
    cols = {"Held": "#4FE3A1", "Moved on": "#FFB25B", "Cashed out": "#FF6B7A", "Sent back (reassigned)": "#8E6CEF",
            "Other / no money action": "#5B8CFF", "No action recorded": "#5C6B93"}
    fig = go.Figure(go.Pie(labels=g.index, values=g.values, hole=0.58, sort=False, direction="clockwise",
                           marker=dict(colors=[cols[x] for x in g.index], line=dict(color=T.PANEL, width=2)),
                           texttemplate="%{percent:.0%}", textposition="inside", textfont=dict(color="#0B1530", size=11),
                           hovertemplate="%{label}<br>%{value:,} records (%{percent})<extra></extra>",
                           domain=dict(x=[0, 1], y=[0.42, 1])))
    fig.add_annotation(x=0.5, y=0.71, xref="paper", yref="paper", showarrow=False, xanchor="center", yanchor="middle",
                       text=f"<b>{int(g.sum()):,}</b><br><span style='font-size:11px;color:{T.MUTED}'>records</span>",
                       font=dict(size=15, color=T.TEXT))
    fig = _panel(fig, "What happened to the money (records)", PANEL_H, legend=True)
    fig.update_layout(legend=dict(orientation="v", x=0.02, y=0.38, xanchor="left", yanchor="top", font=dict(color=T.TEXT, size=11),
                                  itemclick=False, itemdoubleclick=False))
    return fig


def layer_bars(lc, measure, unit, selected=None):
    """Layer 0, 1, 2, 3, 4+ as bars. measure: records | complaints | amount. Click a bar to filter."""
    div = C.UNITS[unit][0]
    if measure == "amount":
        y = lc["amount"] / div
        txt = [f"{x:,.1f}" for x in y]
        ytitle = f"Transaction amount ({C.UNITS[unit][1]})"
    else:
        y = lc[measure]
        txt = [f"{int(x):,}" for x in y]
        ytitle = "Records" if measure == "records" else "Complaints"
    cols = ["#22C7FF" if (selected is not None and lab == selected) else c
            for lab, c in zip(lc["layer"], ["#5C6B93", "#2F6BFF", "#7C4DFF", "#C04DFF", "#FF4D8D"])]
    fig = go.Figure(go.Bar(x=lc["layer"], y=y, marker=dict(color=cols, line=dict(color="#F0D6F3", width=[2 if c == "#22C7FF" else 0 for c in cols])),
                           text=txt, textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT, size=11),
                           customdata=np.c_[lc["records"], lc["complaints"], lc["amount"] / div, lc["disputed"] / div, lc["onward"] / div],
                           hovertemplate="%{x}<br>%{customdata[0]:,} records · %{customdata[1]:,} complaints<br>"
                           "Transaction amount %{customdata[2]:,.2f}<br>Disputed %{customdata[3]:,.2f}<br>Sent onward %{customdata[4]:,.2f}"
                           "<br><i>Click to filter the dashboard</i><extra></extra>"))
    fig.update_layout(clickmode="event+select", bargap=0.28)
    fig.update_yaxes(visible=False, range=[0, max(float(np.max(y)) if len(y) else 1, 1) * 1.18])
    fig.update_xaxes(tickfont=dict(color=T.TEXT, size=12))
    return _panel(fig, f"{ytitle} by layer", PANEL_H - 44)


def trend_grain(reported) -> str:
    """How the trend chart groups dates: a short file by day or week, so it never shows as one giant bar."""
    days = (reported.max() - reported.min()).days
    return "day" if days <= 45 else ("week" if days <= 200 else "month")


def period_label(key: str) -> str:
    """A clicked bar's "start|end" dates in words."""
    a, b = (pd.Timestamp(x) for x in key.split("|"))
    if a == b:
        return f"{a:%d %b %Y}"
    if a.day == 1 and b == a + pd.offsets.MonthEnd(0):
        return f"{a:%b %Y}"
    return f"{a:%d %b} to {b:%d %b %Y}"


def month_trend(v, unit, selected=None):
    """Complaints and the disputed (or lost) amount over time: two bar rows on the same dates, each from zero."""
    c = v["complaints"].dropna(subset=["reported"])
    if c.empty:
        return C.empty("No usable dates")
    grain = trend_grain(c["reported"])
    per = c["reported"].dt.to_period({"day": "D", "week": "W-SUN", "month": "M"}[grain])
    g = c.groupby(per).agg(complaints=("complaint_id", "count"), loss=("loss", "sum"))
    g = g.reindex(pd.period_range(g.index.min(), g.index.max(), freq=g.index.freq), fill_value=0)
    start = [p.start_time for p in g.index]
    keys = [f"{p.start_time:%Y-%m-%d}|{p.end_time:%Y-%m-%d}" for p in g.index]
    lab = [f"{d:%b %y}" if grain == "month" else f"{d:%d %b}" for d in start]
    div = C.UNITS[unit][0]
    money = g["loss"] / div
    word = "disputed" if v.get("ncrp") else "reported lost"
    dec = 1 if float(money.max()) >= 1 else 2
    few = len(g) <= 20                       # values written on the bars only while they have room
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.2,
                        subplot_titles=("Number of complaints", f"Amount {word}, ₹ {unit}"))
    for row, vals, colour, text, what in ((1, g["complaints"], "#2F6BFF", [f"{x:,.0f}" for x in g["complaints"]], "%{y:,.0f} complaints"),
                                          (2, money, GOLD_T, [f"{x:.{dec}f}" for x in money], "₹ %{y:,.2f} " + unit + " " + word)):
        fig.add_trace(go.Bar(x=lab, y=vals, customdata=keys, marker_color=["#22C7FF" if k == selected else colour for k in keys],
                             text=text if few else None, textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT, size=10),
                             hovertemplate="%{x}<br>" + what + "<br><i>Click to filter the dashboard</i><extra></extra>"), row=row, col=1)
        fig.update_yaxes(range=[0, max(float(vals.max()), 0.01) * 1.3], nticks=3, row=row, col=1)
    first, last = c["reported"].min(), c["reported"].max()
    total = (f"{len(c):,} complaints, ₹ {c['loss'].sum() / div:,.{1 if c['loss'].sum() / div >= 1 else 2}f} {unit} {word}, "
             + (f"on {first:%d %b %Y}" if first.date() == last.date() else f"{first:%d %b %Y} to {last:%d %b %Y}"))
    fig = _panel(fig, f"Complaints by {grain}: how many and how much<br><span style='font-size:12px;color:{T.TEXT}'>{total}</span>",
                 PANEL_H)
    fig.update_layout(clickmode="event+select", bargap=0.25, margin=dict(t=82))
    fig.update_annotations(x=0, xanchor="left", font=dict(color=T.MUTED, size=12))
    fig.update_xaxes(type="category")
    return fig


def hour_heat(v):
    fig = C.heatmap(v)
    t = "Transfers by day and hour" if v.get("heat_has_hours") else "Transfers by day (file has dates, no times)"
    fig.update_layout(height=PANEL_H, title=dict(text=t, x=0.01, font=dict(color=GOLD_T, size=14)),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(l=10, r=10, t=40, b=10))
    return fig


# ------------------------------------------------------------------ conditional formatting for the state x channel table
def _blue(x, mx):
    """Light-to-deep blue by value, like the reference's table."""
    if mx <= 0:
        return ""
    t = min(max(x / mx, 0), 1)
    lo, hi = np.array([0x1B, 0x2D, 0x5E]), np.array([0x4F, 0x9B, 0xF0])
    r, g, b = (lo + (hi - lo) * t).astype(int)
    return f"background-color: rgb({r},{g},{b}); color: #FFFFFF"


def style_state_channel(t):
    body = t.drop(index="Grand total", errors="ignore")
    chans = [c for c in t.columns if c != "Complaints"]
    mx = body[chans].to_numpy().max() if len(body) else 0

    def f(row):
        if row.name == "Grand total":
            return ["font-weight: 700; background-color: #0E1A3C; color: #F5C451"] * len(row)
        return [_blue(val, mx) if col in chans else "font-weight: 700; color: #F5C451" for col, val in row.items()]
    return t.style.apply(f, axis=1).format("{:,.0f}")


# Narrow numeric columns so all six fit the panel without a horizontal scroll (headers wrap to the short names below).
SUBCAT_COLUMNS = {"_index": st.column_config.Column(width=86),
                  "Complaints": st.column_config.Column("Compl.", width=54), "Records": st.column_config.Column("Records", width=54),
                  "Disputed (₹ lakh)": st.column_config.Column(width=70), "Disputed (₹ crore)": st.column_config.Column(width=70),
                  "Reported loss (₹ lakh)": st.column_config.Column("Loss (₹ lakh)", width=70),
                  "Reported loss (₹ crore)": st.column_config.Column("Loss (₹ crore)", width=70),
                  "Hub-linked": st.column_config.Column("Hub-linked", width=60), "Hub-linked %": st.column_config.Column("Hub %", width=50),
                  "Avg deepest layer": st.column_config.Column("Avg layer", width=58)}


def style_subcat(t, unit, ncrp=True):
    div, lab = C.UNITS[unit][0], C.UNITS[unit][1]
    mcol = f"Disputed ({lab})" if ncrp else f"Reported loss ({lab})"
    show = pd.DataFrame({"Complaints": t["Complaints"], "Records": t["Records"], mcol: t["Loss"] / div,
                         "Hub-linked": t["HubLinked"], "Hub-linked %": t["Hub-linked %"], "Avg deepest layer": t["Deepest"]}, index=t.index)
    body = show.drop(index="Grand total", errors="ignore")
    mx = body["Complaints"].max() if len(body) else 0
    mxl = body[mcol].max() if len(body) else 0

    def f(row):
        if row.name == "Grand total":
            return ["font-weight: 700; background-color: #0E1A3C; color: #F5C451"] * len(row)
        out = []
        for col, val in row.items():
            if col == "Complaints":
                out.append(_blue(val, mx))
            elif col == mcol:
                out.append(_blue(val, mxl))
            elif col == "Hub-linked %":
                out.append(f"color: {T.band_colour(val)}; font-weight: 700")
            else:
                out.append("")
        return out
    return show.style.apply(f, axis=1).format({"Complaints": "{:,.0f}", "Records": "{:,.0f}", mcol: "{:,.2f}",
                                                "Hub-linked": "{:,.0f}", "Hub-linked %": "{:.0f}%", "Avg deepest layer": "{:.1f}"}, na_rep="")


# ------------------------------------------------------------------ summary strip (Phase 12): the same 4 tiles on every page
def summary_strip_html(kp, unit, ncrp=False):
    """The 4 headline tiles shown under the tile bar on every page, same size and place.
    The two numbers the old 6-cell band also showed (loss reaching hubs, receiving accounts) sit in the small lines."""
    num, lab = C.UNITS[unit][0], C.UNITS[unit][1].split()[1]
    items = [
        ("Complaints in view", f"{kp['complaints'][0]:,}", kp["complaints"][1], T.CYAN),
        ("Disputed amount" if ncrp else "Reported loss", f'₹{kp["loss"][0] / num:,.1f}<span class="kb-u">{lab}</span>', kp["loss"][1], T.GOLD),
        ("Probable hubs in view", f"{kp['hubs'][0]:,}", f"{kp['hubs'][1]} · {kp['receivers'][0]:,} receiving accounts", T.RISK_T1),
        ("Hub-linked complaints", f"{kp['linked'][0]:,}",
         f"{kp['linked'][1]} · {kp['linked_loss'][0]:.1f}% of the {'amount' if ncrp else 'loss'} reaches hubs", T.VIOLET),
    ]
    cells = "".join(f'<div class="ss-i" style="--c:{c}"><div class="ss-l" title="{l}">{l}</div><div class="ss-v">{val}</div>'
                    f'<div class="ss-s" title="{s}">{s}</div></div>' for l, val, s, c in items)
    return f'<div class="ss">{cells}</div>'
