"""Phase 10 panels for the Dashboard tab (executive layout, in the style of a classic BI dashboard).

Every number comes from the loaded file. Data helpers return small tables; chart helpers return plotly figures.
Inputs: ds (engine.Dataset), v (engine.build_view output for the filtered complaints), ids (filtered complaint IDs).
Money is in rupees inside the tables and shown in the user's unit (lakh or crore) on screen.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import charts as C
import theme as T

GOLD_T = "#F5C451"            # panel titles, as in the reference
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
    return {
        "complaints": (len(c), f"{len(c) / all_n * 100:.0f}% of {all_n:,} in file" if all_n else ""),
        "loss": (k["loss"], f"avg {k['loss'] / len(c):,.0f} per complaint" if len(c) else ""),
        "linked": (linked, f"{linked / len(c) * 100:.1f}% of complaints" if len(c) else ""),
        "linked_loss": (k["hub_linked_loss_share"], "of reported loss"),
        "hubs": (hubs_touched, f"of {k['hubs']:,} probable hubs in file"),
        "receivers": (k["receiving_accounts"], f"{k['avg_layers']:.1f} transfers per complaint"),
    }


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
    """Complaints grouped by trail length (transfers per complaint), split hub-linked / not."""
    h = filtered_hops(ds, ids)
    n = h.groupby("complaint_id").size()
    c = v["complaints"].assign(layers=lambda x: x["complaint_id"].map(n).fillna(0).astype(int))
    bins = [(0, 2, "1-2 transfers"), (3, 3, "3 transfers"), (4, 4, "4 transfers"), (5, 5, "5 transfers"), (6, 10 ** 6, "6+ transfers")]
    rows = []
    for lo, hi, lab in bins:
        s = c[(c["layers"] >= lo) & (c["layers"] <= hi)]
        rows.append({"group": lab, "complaints": len(s), "linked": int(s["hub_linked"].sum())})
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ KPI band (HTML)
def kpi_band_html(kp, unit):
    items = [("Complaints", f"{kp['complaints'][0]:,}", kp["complaints"][1]),
             ("Reported loss", C.money(kp["loss"][0], unit, 1), kp["loss"][1]),
             ("Hub-linked complaints", f"{kp['linked'][0]:,}", kp["linked"][1]),
             ("Loss tied to hubs", f"{kp['linked_loss'][0]:.1f}%", kp["linked_loss"][1]),
             ("Hubs in play", f"{kp['hubs'][0]:,}", kp["hubs"][1]),
             ("Receiving accounts", f"{kp['receivers'][0]:,}", kp["receivers"][1])]
    cells = "".join(f'<div class="kb-i"><div class="kb-l">{l}</div><div class="kb-v">{val}</div><div class="kb-s">{s}</div></div>'
                    for l, val, s in items)
    return f'<div class="kb">{cells}</div>'


# ------------------------------------------------------------------ charts
def channel_donut(v, unit):
    c = v["channels"]
    if c.empty:
        return C.empty("No channel column")
    div = C.UNITS[unit][0]
    cols = ["#2F6BFF", "#22C7FF", "#8E6CEF", "#FFB25B", "#4FE3A1", "#F472B6", "#FF6B7A"]
    fig = go.Figure(go.Pie(labels=c["channel"], values=c["amount"] / div, hole=0.55, sort=False, direction="clockwise",
                           marker=dict(colors=cols[:len(c)], line=dict(color=T.PANEL, width=2)),
                           texttemplate="%{value:,.1f}<br>(%{percent})", textposition="outside", textfont=dict(color=T.TEXT, size=11),
                           customdata=c["hops"], hovertemplate="%{label}<br>%{value:,.2f} " + C.UNITS[unit][1] +
                           "<br>%{customdata} transfers<br>%{percent}<extra></extra>"))
    fig.add_annotation(text=f"<b>{C.money(c['amount'].sum(), unit, 0)}</b><br><span style='font-size:11px;color:{T.MUTED}'>moved</span>",
                       showarrow=False, font=dict(size=14, color=T.TEXT))
    fig = _panel(fig, f"Channel-wise money moved ({C.UNITS[unit][1]})", 330, legend=True)
    fig.update_layout(legend=dict(orientation="v", x=0, y=0, xanchor="left", yanchor="bottom", font=dict(color=T.MUTED, size=11)))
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
    fig = go.Figure(go.Bar(y=lab, x=h["received"] / div, orientation="h", marker=dict(color="#F08080"),
                           text=[f"{x / div:,.1f}" for x in h["received"]], textposition="outside", cliponaxis=False,
                           textfont=dict(color=T.TEXT, size=11), customdata=np.c_[h["complaints"], h["mule_hub_score"], h["hub_label"]],
                           hovertemplate="%{y}<br>Received %{x:,.2f}<br>Complaints %{customdata[0]}<br>Score %{customdata[1]:.1f}"
                           "<br><i>Click to open the hub profile</i><extra></extra>"))
    fig.update_layout(clickmode="event+select")
    fig.update_xaxes(visible=False)
    return _panel(fig, f"Top {n} probable mule hubs by money received ({C.UNITS[unit][1]})", 330)


def depth_donuts(dg):
    groups = dg[dg["complaints"] > 0].reset_index(drop=True)
    if groups.empty:
        return C.empty("No transfers")
    n = len(groups)
    tot = groups["complaints"].sum()
    fig = make_subplots(rows=1, cols=n, specs=[[{"type": "domain"}] * n])
    for i, r in groups.iterrows():
        nl = r["complaints"] - r["linked"]
        fig.add_trace(go.Pie(values=[r["linked"], nl], labels=["Hub-linked", "Not hub-linked"], hole=0.62, sort=False, direction="clockwise",
                             marker=dict(colors=[LINKED, NOT_LINKED], line=dict(color=T.PANEL, width=2)), textinfo="none",
                             customdata=[[r["linked"] / tot * 100], [nl / tot * 100]],
                             hovertemplate=f"{r['group']}<br>%{{label}}: %{{value}} (%{{percent}} of the group)<extra></extra>",
                             showlegend=(i == 0)), 1, i + 1)
        x = (i + 0.5) / n
        fig.add_annotation(x=x, y=0.5, xref="paper", yref="paper", text=f"<b>{r['complaints']}</b>", showarrow=False,
                           font=dict(size=17, color=T.TEXT))
        rate = r["linked"] / r["complaints"] * 100 if r["complaints"] else 0
        fig.add_annotation(x=x, y=-0.02, xref="paper", yref="paper", showarrow=False,
                           text=f"<b style='color:{GOLD_T}'>{r['group']}</b><br><span style='color:{LINKED}'>{rate:.0f}% hub-linked</span>",
                           font=dict(size=11, color=T.TEXT))
    fig = _panel(fig, "Hub-linked rate by trail length (centre = complaints)", 330, legend=True)
    fig.update_layout(margin=dict(l=10, r=10, t=60, b=46),
                      legend=dict(orientation="h", x=1, y=1.12, xanchor="right", yanchor="bottom", font=dict(color=T.MUTED, size=11)))
    return fig


def month_trend(v, unit, selected=None):
    m = v["monthly"]
    if m.empty:
        return C.empty("No usable dates")
    div = C.UNITS[unit][0]
    lab = m["month"].dt.strftime("%b %y")
    sel = None if selected is None else pd.Timestamp(selected)
    cols = ["#22C7FF" if (sel is not None and mm == sel) else "#2F6BFF" for mm in m["month"]]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=lab, y=m["complaints"], name="Complaints", marker_color=cols, customdata=m["month"].dt.strftime("%Y-%m-01"),
                         text=m["complaints"], textposition="inside", textfont=dict(color="#fff", size=10),
                         hovertemplate="%{x}<br>%{y} complaints<br><i>Click to filter the dashboard</i><extra></extra>"))
    fig.add_trace(go.Scatter(x=lab, y=m["loss"] / div, name=f"Loss ({C.UNITS[unit][1]})", yaxis="y2", mode="lines+markers",
                             line=dict(color=GOLD_T, width=3), marker=dict(size=7, color=GOLD_T), hoverinfo="skip"))
    fig.update_layout(clickmode="event+select", yaxis2=dict(overlaying="y", side="right", gridcolor="rgba(0,0,0,0)", tickfont=dict(color=GOLD_T)))
    fig = _panel(fig, "Monthly trend: complaints (bars) and reported loss (line)", 320, legend=True)
    fig.update_layout(legend=dict(orientation="h", x=1, y=1.02, xanchor="right", yanchor="bottom"))
    return fig


def hour_heat(v):
    fig = C.heatmap(v)
    fig.update_layout(title=dict(text="When does the money move? (transfers, weekday × hour)", x=0.01, font=dict(color=GOLD_T, size=14)),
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
