"""All dashboard charts (plotly). Each function takes aggregates from engine.build_view
and returns a figure. Money is shown in the unit chosen by the user (rupee lakh or crore).
Boundary: the project's own India geometry (Survey of India depiction). No foreign basemap."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

import theme as T

REF = Path(__file__).resolve().parent / "reference"
UNITS = {"lakh": (1e5, "₹ lakh"), "crore": (1e7, "₹ crore")}


def money(x, unit="lakh", dp=2):
    div, label = UNITS[unit]
    return f"{label.split()[0]} {x / div:,.{dp}f} {label.split()[1]}"


_SCALE = [1.0]


def set_scale(x):
    """Screen fit: 0.75 compact laptop, 1.0 standard, 1.2 large display."""
    _SCALE[0] = float(x)


def _base(fig, title=None, h=330, legend=False):
    h = int(h * _SCALE[0])
    fig.update_layout(
        height=h, margin=dict(l=12, r=12, t=34 if title else 12, b=10), paper_bgcolor=T.PANEL, plot_bgcolor=T.PANEL,
        font=dict(family=T.FONT, color=T.TEXT, size=12), showlegend=legend,
        legend=dict(orientation="h", y=1.0, x=1, xanchor="right", yanchor="bottom", font=dict(color=T.MUTED)),
        hoverlabel=dict(bgcolor="#0B1530", font_color="#fff", bordercolor="#22C7FF"),
        title=dict(text=title or "", x=0.01, font=dict(size=14, color=T.GOLD_T)))
    fig.update_xaxes(gridcolor=T.GRID, zerolinecolor=T.GRID, linecolor=T.GRID, tickfont=dict(color=T.MUTED))
    fig.update_yaxes(gridcolor=T.GRID, zerolinecolor=T.GRID, linecolor=T.GRID, tickfont=dict(color=T.MUTED))
    return fig


# ---- one type scale for every chart (Phase 12): title, axis titles, ticks/legends/labels, small notes, centre numbers
FS = {"title": 14, "axis": 12, "tick": 11, "note": 11, "label": 11, "big": 15}


def _fs(n):
    """A chart font size on the screen-fit scale (kept readable on Compact, not oversized on Large)."""
    return round(n * min(max(_SCALE[0], 0.9), 1.12), 1)


def _snap(size, default):
    """Map any font size a chart set by hand onto the scale: 15+ stays a centre number, 12 to 14 is a label, under 12 small."""
    if size is None:
        return _fs(default)
    size = float(size)
    return _fs(FS["big"] if size >= 15 else (FS["axis"] if size >= 12 else FS["note"]))


def tidy(fig):
    """Last step before any chart is drawn: same fonts, title place, legend corner and margins on every pane.
    Content, data and colours are not touched."""
    lay = fig.layout
    fig.update_layout(font=dict(family=T.FONT, size=_fs(FS["tick"])), hoverlabel=dict(font_size=_fs(12)))
    if lay.title and lay.title.text:
        fig.update_layout(title=dict(x=0.01, xanchor="left", y=1, yref="container", yanchor="top", pad=dict(t=8, l=2),
                                     font=dict(size=_fs(FS["title"]), color=T.GOLD_T)))
        m = lay.margin
        legend_on_top = bool(lay.showlegend) and (lay.legend.orientation != "v")
        # title line, then (if any) the legend line under it, then the plot: they never overlap
        fig.update_layout(margin=dict(t=max(m.t or 0, int(_fs(FS["title"]) * (4.2 if legend_on_top else 2.6)))))
    if lay.legend and lay.legend.orientation != "v":   # horizontal legends: always the top-right corner
        fig.update_layout(legend=dict(x=1, xanchor="right", y=1.0, yanchor="bottom", font=dict(size=_fs(FS["label"]))))
    elif lay.legend:
        fig.update_layout(legend=dict(font=dict(size=_fs(FS["label"]))))
    fig.update_xaxes(tickfont_size=_fs(FS["tick"]), title_font_size=_fs(FS["axis"]), automargin=True)
    fig.update_yaxes(tickfont_size=_fs(FS["tick"]), title_font_size=_fs(FS["axis"]), automargin=True)
    for a in lay.annotations or ():
        a.font.size = _snap(a.font.size, FS["note"])
    if any(getattr(tr, "type", "") == "bar" and tr.orientation == "h" and tr.textposition == "outside" for tr in fig.data):
        m = fig.layout.margin   # room on the right for the value written after the longest bar
        fig.update_layout(margin=dict(r=max(m.r or 0, 44)))
    for tr in fig.data:
        tf = getattr(tr, "textfont", None)
        if tf is not None and "textfont" in tr:
            try:
                tr.textfont.size = _snap(tf.size, FS["label"])
            except (ValueError, TypeError):
                pass
        mk = getattr(tr, "marker", None)
        cb = getattr(mk, "colorbar", None) if mk is not None else None
        if cb is not None and (cb.title.text or cb.tickvals is not None):
            cb.tickfont.size = _fs(FS["tick"])
            cb.title.font.size = _fs(FS["axis"])
    return fig


def empty(msg="Not enough data in the file for this chart", h=330):
    fig = go.Figure()
    fig.add_annotation(text=msg, showarrow=False, font=dict(color=T.MUTED, size=13))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return _base(fig, h=h)


# ---------------------------------------------------------------- geography
@lru_cache(maxsize=1)
def _geo():
    return json.load(open(REF / "india_boundary.geojson", encoding="utf-8"))


def _outline_lines():
    xs, ys = [], []
    for f in _geo()["features"]:
        if f["properties"].get("kind") != "country":
            continue
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            for ring in poly:
                a = np.array(ring)
                xs += a[:, 0].tolist() + [None]
                ys += a[:, 1].tolist() + [None]
    return xs, ys


def _pct_of_max(s):
    s = s.astype(float)
    mx = s.max()
    return (s / mx * 100) if mx and mx > 0 else s * 0


def india_map(v, unit="lakh", metric="complaints", show_districts=True):
    """Static map. Colour = intensity as % of the busiest state: under 40% grey, 40-80% amber, over 80% red."""
    st = v["states"].set_index("state")
    geo = {"type": "FeatureCollection", "features": [f for f in _geo()["features"] if f["properties"].get("kind") == "state"]}
    names = [f["properties"]["name"] for f in geo["features"]]
    pct = _pct_of_max(st[metric]).reindex(names)
    label = {"complaints": "complaints", "loss": "loss", "hub_linked": "hub-linked complaints"}[metric]
    G, Y, R = T.RISK_T3, T.RISK_T2, T.RISK_T1
    fig = go.Figure()
    fig.add_trace(go.Choropleth(geojson=geo, locations=names, z=[0] * len(names), featureidkey="properties.name",
                                colorscale=[[0, "#2A3F82"], [1, "#2A3F82"]], showscale=False, marker_line_color="#C9D6FF",
                                marker_line_width=0.6, hoverinfo="skip"))
    has = pct.dropna()
    fig.add_trace(go.Choropleth(
        geojson=geo, locations=has.index, z=has.values, zmin=0, zmax=100, featureidkey="properties.name",
        colorscale=[[0, G], [0.4, G], [0.4, Y], [0.8, Y], [0.8, R], [1, R]], showscale=False,
        marker_line_color="#C9D6FF", marker_line_width=0.6,
        customdata=np.c_[st.reindex(has.index)[["complaints", "loss", "hub_linked"]].fillna(0).values, has.values],
        hovertemplate="<b>%{location}</b><br>Complaints: %{customdata[0]:,.0f}<br>Loss: ₹ %{customdata[1]:,.0f}"
                      "<br>Hub-linked: %{customdata[2]:,.0f}<br>Intensity: %{customdata[3]:.0f}% of the busiest state<extra></extra>"))
    x, y = _outline_lines()
    fig.add_trace(go.Scattergeo(lon=x, lat=y, mode="lines", line=dict(color="#FFFFFF", width=1.6), hoverinfo="skip", showlegend=False))
    d = v["districts"].dropna(subset=["lat"])
    if show_districts and len(d):
        dp = _pct_of_max(d[metric])
        size = np.sqrt(d["complaints"]) / np.sqrt(d["complaints"].max()) * 20 + 6
        fig.add_trace(go.Scattergeo(
            lon=d["lon"], lat=d["lat"], mode="markers", showlegend=False,
            marker=dict(size=size, color=[T.band_colour(p) for p in dp], line=dict(color="#0B1530", width=1.4), opacity=0.95),
            customdata=np.c_[d["district"], d["state"], d["complaints"], d["hub_linked"], d["loss"], d["level"], dp],
            hovertemplate="<b>%{customdata[0]}</b>, %{customdata[1]}<br>Complaints: %{customdata[2]}<br>"
                          "Hub-linked: %{customdata[3]}<br>Loss: ₹ %{customdata[4]:,.0f}<br>Intensity: %{customdata[6]:.0f}%<br>"
                          "Placement: %{customdata[5]}<extra></extra>"))
    fig.update_geos(visible=False, fitbounds="locations", projection_type="mercator", bgcolor=T.PANEL,
                    showcountries=False, showcoastlines=False, showland=False, showocean=False, showlakes=False, showframe=False)
    _base(fig, h=560)
    fig.update_layout(margin=dict(l=0, r=0, t=6, b=0), dragmode=False)  # static map: no pan or zoom
    for i, (col, txt) in enumerate(((G, "Under 40% of busiest"), (Y, "40 to 80%"), (R, "Over 80%"))):
        fig.add_annotation(xref="paper", yref="paper", x=0.01, y=0.20 - i * 0.055, xanchor="left", showarrow=False,
                           text=f"<span style='color:{col}'>■</span> {txt}", font=dict(size=12, color=T.TEXT))
    fig.add_annotation(xref="paper", yref="paper", x=0.01, y=0.265, xanchor="left", showarrow=False,
                       text=f"Colour: {label}, % of busiest state", font=dict(size=11, color=T.MUTED))
    return fig



def top_states(v, unit="lakh", n=10):
    s = v["states"].sort_values("loss", ascending=False).head(n).iloc[::-1]
    if s.empty:
        return empty("No state column in the file")
    div = UNITS[unit][0]
    pct = _pct_of_max(s["loss"])
    fig = go.Figure(go.Bar(y=s["state"], x=s["loss"] / div, orientation="h", marker=dict(color=[T.band_colour(p) for p in pct]),
                           text=[f"{x / div:,.1f}" for x in s["loss"]], textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT),
                           customdata=np.c_[s["complaints"], pct], hovertemplate="%{y}<br>Loss %{x:,.2f}<br>Complaints %{customdata[0]}"
                           "<br>Intensity %{customdata[1]:.0f}%<extra></extra>"))
    fig.update_xaxes(title=UNITS[unit][1], showgrid=True)
    return _base(fig, "Top states by victim loss", 320)



# ---------------------------------------------------------------- hubs
def top_hubs(v, unit="lakh", n=10, show_ids=False):
    h = v["hubs"].sort_values("received", ascending=False).head(n).iloc[::-1]
    if h.empty:
        return empty("No hub met the rule at the current cut-offs")
    div = UNITS[unit][0]
    lab = h["account_id"] if show_ids else h["hub_label"]
    pct = _pct_of_max(h["received"])
    fig = go.Figure(go.Bar(y=lab, x=h["received"] / div, orientation="h", marker=dict(color=[T.band_colour(p) for p in pct]),
                           text=[f"{x / div:,.1f}" for x in h["received"]], textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT),
                           customdata=np.c_[h["complaints"], h["mule_hub_score"], pct, h["hub_label"]],
                           hovertemplate="%{y}<br>Received %{x:,.2f}<br>Complaints %{customdata[0]}<br>Score %{customdata[1]:.1f}"
                           "<br>Intensity %{customdata[2]:.0f}%<br><i>Click to open hub profile</i><extra></extra>"))
    fig.update_xaxes(title=f"Funds received ({UNITS[unit][1]})")
    fig.update_layout(clickmode="event+select")
    return _base(fig, "Top probable mule hubs by money received · click a bar", 270)



# ---------------------------------------------------------------- hub map & details (one hub-score colour scale)
TIERS = (("Tier 1 · high priority", 75, 101, T.RISK_T1), ("Tier 2 · medium", 50, 75, T.RISK_T2), ("Tier 3 · flagged, lower score", 0, 50, T.RISK_T3))
# the one risk colour set on the bubbles, the money bars and the tier chart: under 50 grey, 50 to 74 amber, 75 and over red
SCORE_SCALE = [[0, T.RISK_T3], [0.5, T.RISK_T3], [0.5, T.RISK_T2], [0.75, T.RISK_T2], [0.75, T.RISK_T1], [1, T.RISK_T1]]
SIGNAL_PARTS = (("sig_complaints", "Complaint volume", "#E879F9", 40), ("sig_fan_in", "Unique senders", "#22D3EE", 40),
                ("sig_velocity", "Pass-through speed", "#A3E635", 20))
HL = "#FFFFFF"   # ring around the hub picked in the table or a chart


def score_colour(s: float) -> str:
    return next(c for _, lo, hi, c in TIERS if lo <= s < hi) if s < 101 else T.RISK_T1


def _hub_text(fig, h=360):
    _base(fig, None, h)
    fig.update_layout(font=dict(size=FS["axis"]), hoverlabel=dict(font_size=12))
    fig.update_xaxes(tickfont=dict(size=FS["axis"]), title_font=dict(size=FS["axis"], color=T.TEXT), automargin=True)
    fig.update_yaxes(tickfont=dict(size=FS["axis"]), title_font=dict(size=FS["axis"], color=T.TEXT), automargin=True)
    return fig


def has_outbound(h: pd.DataFrame) -> bool:
    """True when the file shows money leaving the hubs (a sending-account trail); False when every 'sent on' is 0."""
    return bool(len(h)) and float(h["sent_on"].fillna(0).sum()) > 0


def hub_bubble(v, show_ids=False, score_line=60, complaint_line=50, log_x=True, unit="lakh", highlight=None):
    """Hub map: complaints (right = more) against hub score (up = stronger pattern); bubble size = money received;
    colour = hub score on the tier scale. Dashed lines at the two chart settings; beyond both = Priority triage zone.
    Only hubs with a complaint in the current filters are plotted (a log axis cannot show zero)."""
    h = v["hubs"]
    h = h[h["complaints"] > 0] if len(h) else h
    if h.empty:
        return empty("No hubs with a complaint in the current filters", h=500)
    div, ulab = UNITS[unit]
    lab = h["account_id"] if show_ids else h["hub_label"]
    size = np.sqrt(h["received"].clip(lower=1)) / np.sqrt(max(h["received"].max(), 1)) * 40 + 7
    xmax = max(float(h["complaints"].max()), complaint_line * 1.6)
    r0, r1 = (0.8, xmax * 1.5) if log_x else (0.0, xmax * 1.08)    # data units (shapes use these on a log axis too)
    A = np.log10 if log_x else (lambda a: a)                         # axis range and annotations take log10 on a log axis
    y0, y1 = min(-4.0, float(h["mule_hub_score"].min()) - 4), 114.0  # room above 100 for the zone name
    fig = go.Figure()
    fig.add_shape(type="rect", xref="x", yref="y", layer="below", line_width=0, fillcolor="rgba(255,77,77,0.13)",
                  x0=complaint_line, x1=r1, y0=score_line, y1=y1)
    fig.add_annotation(xref="x", yref="y", x=A(r1), y=y1, xanchor="right", yanchor="top", xshift=-8, yshift=-4, showarrow=False,
                       text="<b>Priority triage zone</b>", font=dict(size=15, color="#FF8A8A"))
    dash = dict(color="#C9D6FF", width=1.4, dash="dash")
    fig.add_shape(type="line", xref="x", yref="y", x0=complaint_line, x1=complaint_line, y0=y0, y1=y1, line=dash)
    fig.add_shape(type="line", xref="x", yref="y", x0=r0, x1=r1, y0=score_line, y1=score_line, line=dash)
    fig.add_annotation(xref="x", yref="y", x=A(complaint_line), y=y0, xanchor="left", yanchor="bottom", xshift=4, yshift=2,
                       showarrow=False, text=f"{complaint_line:,} complaints", font=dict(size=13, color=T.MUTED))
    fig.add_annotation(xref="x", yref="y", x=A(r0), y=score_line, xanchor="left", yanchor="bottom", xshift=4, showarrow=False,
                       text=f"score {score_line:g}", font=dict(size=13, color=T.MUTED))
    top5 = list(h.sort_values(["mule_hub_score", "complaints"], ascending=False).index[:5])
    spots = ["middle left", "bottom center", "middle right", "top center", "bottom left"]   # spread the 5 names out
    pos = {i: spots[n] for n, i in enumerate(top5) if h.at[i, "account_id"] != highlight}   # the picked hub gets its own tag
    fig.add_trace(go.Scatter(
        x=h["complaints"], y=h["mule_hub_score"], mode="markers+text", showlegend=False,
        text=[lab[i] if i in pos else "" for i in h.index], textposition=[pos.get(i, "top center") for i in h.index],
        textfont=dict(color=T.TEXT, size=13),
        marker=dict(size=size, color=h["mule_hub_score"], cmin=0, cmax=100, colorscale=SCORE_SCALE, opacity=0.82,
                    line=dict(color="#0B1530", width=1),
                    colorbar=dict(title=dict(text="Hub score", side="top", font=dict(size=14, color=T.TEXT)),
                                  tickvals=[25, 62.5, 87.5], ticktext=["Flagged, lower<br>under 50","Medium<br>50 to 74", "High<br>75+"],
                                  tickfont=dict(size=13, color=T.TEXT), thickness=12, len=0.85, x=1.01, xpad=6)),
        customdata=np.c_[lab, h["fan_in_unique_count"], h["received"] / div, h["hub_label"]],
        hovertemplate="<b>%{customdata[0]}</b><br>Complaints: %{x:,}<br>Hub score: %{y:.1f}<br>Unique senders: %{customdata[1]:,}"
                      "<br>Money received: %{customdata[2]:,.2f} " + ulab.split()[1] + "<br><i>Click to open the hub profile</i><extra></extra>"))
    if highlight is not None and (h["account_id"] == highlight).any():
        r = h[h["account_id"] == highlight].iloc[0]
        fig.add_trace(go.Scatter(x=[r["complaints"]], y=[r["mule_hub_score"]], mode="markers+text", showlegend=False,
                                 hoverinfo="skip", text=[f"▶ {r['account_id'] if show_ids else r['hub_label']}"],
                                 textposition="bottom center", textfont=dict(size=14, color=HL),
                                 marker=dict(size=float(size[r.name]) + 12, color="rgba(0,0,0,0)", line=dict(color=HL, width=3))))
    _hub_text(fig, 500)
    fig.update_layout(clickmode="event+select", margin=dict(l=64, r=10, t=12, b=56))
    if log_x:   # plain 1, 2, 5, 10, 20, 50... ticks instead of plotly's crowded minor labels
        ticks = [m * 10 ** e for e in range(0, 7) for m in (1, 2, 5) if r0 <= m * 10 ** e <= r1]
        fig.update_xaxes(tickvals=ticks, ticktext=[f"{t:,}" for t in ticks])
    fig.update_xaxes(type="log" if log_x else "linear", range=[A(r0), A(r1)],
                     title=dict(text="Complaints pointing to the account (more →)" + (" · log scale" if log_x else ""), standoff=10))
    fig.update_yaxes(range=[y0, y1], tickvals=[0, 20, 40, 60, 80, 100], zeroline=False,
                     title=dict(text="Hub score (stronger pattern ↑)", standoff=10))
    return fig


def hub_money_bars(v, unit="lakh", show_ids=False, highlight=None, n=10):
    """Top hubs by money received, bars coloured by hub score (same scale as the bubbles); a thin 'sent on' bar beside each
    when the file has an outbound trail."""
    h = v["hubs"]
    h = h[h["received"] > 0].sort_values("received", ascending=False).head(n).iloc[::-1] if len(h) else h
    if h.empty:
        return empty("No money received by hubs in the current filters", h=380)
    div, ulab = UNITS[unit]
    lab = (h["account_id"] if show_ids else h["hub_label"]).tolist()
    lab = [f"▶ {t}" if a == highlight else t for t, a in zip(lab, h["account_id"])]
    out = has_outbound(h)
    fig = go.Figure(go.Bar(
        y=lab, x=h["received"] / div, orientation="h", name="Received", width=0.56 if out else 0.7, offset=-0.36 if out else None,
        marker=dict(color=[score_colour(s) for s in h["mule_hub_score"]],
                    line=dict(color=[HL if a == highlight else "rgba(0,0,0,0)" for a in h["account_id"]], width=2.5)),
        text=[f"{x / div:,.1f}" for x in h["received"]], textposition="outside", cliponaxis=False, textfont=dict(size=13, color=T.TEXT),
        customdata=np.c_[h["mule_hub_score"], h["complaints"], h["sent_on"] / div, h["hub_label"]],
        hovertemplate="%{y}<br>Received: %{x:,.2f}<br>Sent on: %{customdata[2]:,.2f}<br>Hub score: %{customdata[0]:.1f}"
                      "<br>Complaints: %{customdata[1]:,}<br><i>Click to open the hub profile</i><extra></extra>"))
    if out:
        fig.add_trace(go.Bar(y=lab, x=h["sent_on"] / div, orientation="h", name="Sent on", width=0.16, offset=0.22,
                             marker=dict(color="rgba(201,214,255,0.75)"), customdata=h["hub_label"],
                             hovertemplate="%{y}<br>Sent on: %{x:,.2f}<extra></extra>"))
    _hub_text(fig, 400)
    fig.update_layout(clickmode="event+select", barmode="overlay", showlegend=out, margin=dict(l=8, r=40, t=8, b=50),
                      legend=dict(orientation="h", x=0, y=1.0, yanchor="bottom", font=dict(size=13, color=T.TEXT)))
    fig.update_xaxes(title=f"Money received ({ulab})")
    return fig


def hub_score_parts(v, show_ids=False, selected=None, n=5):
    """What drove each hub score: the scorer's own three parts (complaint volume and unique senders up to 40 points each,
    pass-through speed up to 20). Top 5 hubs by score, or the selected hub and the next 4."""
    h = v["hubs"]
    if h.empty:
        return empty("No hubs to break down", h=380)
    top = h.sort_values("mule_hub_score", ascending=False)
    if selected is not None and (h["account_id"] == selected).any():
        top = pd.concat([top[top["account_id"] == selected], top[top["account_id"] != selected].head(n - 1)])
    else:
        top = top.head(n)
    top = top.iloc[::-1]
    lab = [("▶ " if a == selected else "") + (a if show_ids else l) for a, l in zip(top["account_id"], top["hub_label"])]
    fig = go.Figure()
    for col, name, colour, mx in SIGNAL_PARTS:
        fig.add_trace(go.Bar(y=lab, x=top[col], orientation="h", name=f"{name} (of {mx})", marker_color=colour,
                             customdata=top["hub_label"], text=[f"{x:.0f}" if x >= 4 else "" for x in top[col]],
                             textposition="inside", insidetextanchor="middle", textfont=dict(size=13, color="#0B1530"),
                             hovertemplate="%{y}<br>" + name + ": %{x:.1f} of " + str(mx) + " points<extra></extra>"))
    fig.add_trace(go.Scatter(y=lab, x=top["mule_hub_score"], mode="text", text=[f"{s:.0f}" for s in top["mule_hub_score"]],
                             textposition="middle right", textfont=dict(size=14, color=T.TEXT), showlegend=False, hoverinfo="skip"))
    _hub_text(fig, 400)
    fig.update_layout(barmode="stack", clickmode="event+select", margin=dict(l=8, r=30, t=8, b=50), showlegend=True,
                      legend=dict(orientation="h", x=0, y=1.0, yanchor="bottom", font=dict(size=13, color=T.TEXT)))
    fig.update_xaxes(title="Hub score points (0 to 100)", range=[0, 112])
    return fig


def hub_tiers(v):
    """All hubs in three tiers by hub score: Tier 1 75+, Tier 2 50 to 74, Tier 3 under 50."""
    s = v["hubs"]["mule_hub_score"] if len(v["hubs"]) else pd.Series(dtype=float)
    if s.empty:
        return empty("No hubs", h=380)
    names, counts, colours = [], [], []
    for name, lo, hi, c in TIERS:
        names.append(name)
        counts.append(int(((s >= lo) & (s < hi)).sum()) if hi <= 100 else int((s >= lo).sum()))
        colours.append(c)
    tot = max(sum(counts), 1)
    fig = go.Figure(go.Bar(x=names[::-1], y=counts[::-1], marker_color=colours[::-1],
                           text=[f"<b>{c:,}</b><br>{c / tot:.0%}" for c in counts[::-1]], textposition="outside", cliponaxis=False,
                           textfont=dict(size=14, color=T.TEXT),
                           hovertemplate="%{x}: %{y:,} hubs<extra></extra>"))
    _hub_text(fig, 400)
    fig.update_layout(margin=dict(l=8, r=8, t=24, b=10))
    fig.update_xaxes(tickvals=names[::-1], ticktext=["Tier 3<br>flagged, lower<br>under 50", "Tier 2<br>medium<br>50 to 74", "Tier 1<br>high<br>75+"])
    fig.update_yaxes(title="Hubs", range=[0, max(counts) * 1.3 + 1])
    return fig


def pareto(v, show_ids=False, unit="lakh"):
    p = v["pareto"].head(15)
    if p.empty:
        return empty("No hubs to plot")
    lab = p["account_id"] if show_ids else p["hub_label"]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=lab, y=p["received"] / UNITS[unit][0], marker_color=T.CYAN, name=f"Received ({UNITS[unit][1]})", yaxis="y"))
    fig.add_trace(go.Scatter(x=lab, y=p["cum_share"], mode="lines+markers", line=dict(color=T.GOLD, width=3), marker=dict(size=7, color=T.GOLD),
                             name="Cumulative %", yaxis="y2"))
    fig.update_layout(yaxis2=dict(overlaying="y", side="right", range=[0, 105], gridcolor="rgba(0,0,0,0)", ticksuffix="%", tickfont=dict(color=T.GOLD)))
    fig.update_xaxes(tickangle=-45)
    return _base(fig, "Share of hub money held by the top hubs (Pareto)", 320, legend=True)


# ---------------------------------------------------------------- time and shape
def monthly(v, unit="lakh"):
    m = v["monthly"]
    if m.empty:
        return empty("No usable dates for a trend")
    div = UNITS[unit][0]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=m["month"], y=m["complaints"], name="Complaints", marker_color=T.VIOLET, opacity=0.9))
    fig.add_trace(go.Scatter(x=m["month"], y=m["loss"] / div, name=f"Loss ({UNITS[unit][1]})", yaxis="y2", mode="lines+markers",
                             line=dict(color=T.GOLD, width=3), marker=dict(size=7, color=T.GOLD)))
    fig.update_layout(yaxis2=dict(overlaying="y", side="right", gridcolor="rgba(0,0,0,0)", tickfont=dict(color=T.GOLD)))
    return _base(fig, "Complaints and loss by month", 340, legend=True)


def channels(v, unit="lakh"):
    c = v["channels"]
    if c.empty:
        return empty()
    fig = go.Figure(go.Pie(labels=c["channel"], values=c["amount"], hole=0.58, marker=dict(colors=T.PALETTE, line=dict(color=T.PANEL, width=2)),
                           textinfo="percent+label", textfont=dict(color="#fff", size=11), sort=False,
                           hovertemplate="%{label}<br>₹ %{value:,.0f}<br>%{percent}<extra></extra>"))
    fig.add_annotation(text=f"<b>{len(c)}</b><br><span style='font-size:11px'>channels</span>", showarrow=False, font=dict(size=20, color=T.TEXT))
    return _base(fig, "Money moved by channel", 340)


def depth(v):
    d = v["depth"]
    if d.empty:
        return empty()
    fig = go.Figure(go.Bar(x=d["layers"].astype(str), y=d["complaints"], marker=dict(color=d["layers"], colorscale=[[0, T.TEAL], [1, T.PINK]]),
                           text=d["complaints"], textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT)))
    fig.update_xaxes(title="Transfers per complaint", type="category")     # whole values only, never 1.5
    fig.update_yaxes(title="Complaints", dtick=1 if d["complaints"].max() < 10 else None)
    return _base(fig, "Complaints by number of transfers", 320)


TRAFFIC = ["#2ECC71", "#F5D547", "#FF8C42", "#E5383B"]          # few to many: green, yellow, orange, red


def traffic_scale(top: float) -> list:
    """Colour scale from 0 to top: 0 stays the panel colour, 1 is green and the busiest cell is red."""
    one = 1 / top
    stops = [one + (1 - one) * f for f in (0, 0.4, 0.7, 1)]
    return [[0, T.PANEL], [one / 2, T.PANEL], [one / 2, TRAFFIC[0]]] + [[s, c] for s, c in zip(stops, TRAFFIC)]


def heatmap(v):
    h = v["heat"]
    if h is None:
        return empty("No usable timestamps")
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    if not v["heat_has_hours"]:
        s = h.sum(axis=1)
        fig = go.Figure(go.Bar(x=days, y=s.values, marker=dict(color=s.values, colorscale=TRAFFIC)))
        return _base(fig, "Transfers by weekday (file has dates, no times)", 320)
    top = max(float(h.values.max()), 2.0)
    fig = go.Figure(go.Heatmap(z=h.values, x=[f"{i:02d}" for i in range(24)], y=days, colorscale=traffic_scale(top), zmin=0, zmax=top, xgap=2, ygap=2,
                               colorbar=dict(thickness=8, tickfont=dict(color=T.MUTED)), hovertemplate="%{y} %{x}:00<br>%{z} transfers<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title="Hour of day")
    return _base(fig, "Transfers by weekday and hour", 320)


def drain(v):
    d = v["drain"]
    if d["hubs"].sum() == 0:
        return empty("No hub shows a same-complaint pass-through time")
    fig = go.Figure(go.Bar(x=d["speed"], y=d["hubs"], marker=dict(color=[T.CORAL, T.ORANGE, T.GOLD, T.MINT, T.CYAN, T.BLUE]),
                           text=d["hubs"], textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT)))
    fig.update_yaxes(title="Hubs")
    return _base(fig, "How fast hubs pass money on", 320)


def benford(v):
    b = v["benford"]
    if not b["n"]:
        return empty()
    d = list(range(1, 10))
    col = {"close": T.MINT, "acceptable": T.MINT, "marginal": T.GOLD, "nonconformity": T.CORAL}.get(b["level"], T.CYAN)
    fig = go.Figure()
    fig.add_trace(go.Bar(x=d, y=b["observed"], name="Observed", marker_color=col))
    fig.add_trace(go.Scatter(x=d, y=b["expected"], name="Expected (Benford)", mode="lines+markers", line=dict(color="#fff", width=2.5, dash="dot"),
                             marker=dict(size=7)))
    fig.update_xaxes(title="First digit of amount", dtick=1)
    fig.update_yaxes(title="% of transfers", ticksuffix="%")
    return _base(fig, f"Benford first-digit test: {b['level']} (MAD {b['mad']:.4f}, n = {b['n']:,})", 320, legend=True)


def sankey(v, unit="lakh"):
    a, b = v["sankey_a"], v["sankey_b"]
    if a.empty:
        return empty("No hub inflows to trace")
    nodes = list(dict.fromkeys(list(a["state_s"]) + list(a["hub"]) + list(b["channel"])))
    idx = {n: i for i, n in enumerate(nodes)}
    cols = {n: T.PALETTE[i % len(T.PALETTE)] for i, n in enumerate(nodes)}
    src = [idx[x] for x in a["state_s"]] + [idx[x] for x in b["hub"]]
    tgt = [idx[x] for x in a["hub"]] + [idx[x] for x in b["channel"]]
    val = list(a["amount"] / UNITS[unit][0]) + list(b["amount"] / UNITS[unit][0])
    link_col = [cols[nodes[s]].replace("#", "") for s in src]
    rgba = [f"rgba({int(c[0:2], 16)},{int(c[2:4], 16)},{int(c[4:6], 16)},0.45)" for c in link_col]
    fig = go.Figure(go.Sankey(arrangement="snap",
                              node=dict(label=nodes, color=[cols[n] for n in nodes], pad=14, thickness=16, line=dict(color="#fff", width=0.4)),
                              link=dict(source=src, target=tgt, value=val, color=rgba,
                                        hovertemplate="%{source.label} → %{target.label}<br>%{value:,.2f} " + UNITS[unit][1] + "<extra></extra>")))
    return _base(fig, f"Money trail ({UNITS[unit][1]}): victim state → hub → {v.get('sankey_end', 'channel')}", 460)


def layers_chart(v):
    d = v["layers"]
    if d.empty:
        return empty()
    cols = [T.band_colour(p) for p in d["complaints_pct"]]
    fig = go.Figure(go.Bar(x=d["layer"], y=d["complaints_pct"], marker=dict(color=cols), text=[f"{p:.0f}%" for p in d["complaints_pct"]],
                           textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT),
                           customdata=np.c_[d["complaints"], d["accounts"]],
                           hovertemplate="%{x}<br>%{customdata[0]} complaints reach this layer (%{y:.0f}%)<br>%{customdata[1]} accounts<extra></extra>"))
    fig.update_yaxes(title="% of complaints reaching the layer", range=[0, 118], ticksuffix="%")
    return _base(fig, "Share of complaints reaching each layer (grey under 40%, amber 40 to 80%, red over 80%)", 340)


# ---------------------------------------------------------------- hub profile page
def hub_signals(p, cut=70):
    names = list(p["signals"])
    cols = [T.CYAN, T.VIOLET, T.ORANGE]
    fig = go.Figure()
    for n, c in zip(names, cols):
        fig.add_trace(go.Bar(y=["Hub score"], x=[p["signals"][n]], orientation="h", name=n, marker_color=c,
                             text=[f"{p['signals'][n]:.1f}"], textposition="inside", insidetextanchor="middle",
                             hovertemplate=n + ": %{x:.1f} points<extra></extra>"))
    fig.add_vline(x=cut, line=dict(color=T.GOLD, width=2, dash="dash"), annotation_text=f"score cut-off {cut}", annotation_font_color=T.GOLD)
    fig.update_layout(barmode="stack")
    fig.update_xaxes(range=[0, 105], title="Points out of 100 (weights: fan-in 40, complaints 40, speed 20)")
    fig.update_yaxes(visible=False)
    return _base(fig, f"Why this account scored {p['score']:.1f}", 200, legend=True)


def hub_flow(p, unit="lakh"):
    f = p["flow"]
    if f.empty:
        return empty("No usable dates for this hub")
    div = UNITS[unit][0]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=f["period"], y=f["in"] / div, name="Money in", marker_color=T.CYAN))
    fig.add_trace(go.Bar(x=f["period"], y=-f["out"] / div, name="Money out", marker_color=T.CORAL))
    fig.update_layout(barmode="relative")
    fig.update_yaxes(title=f"{UNITS[unit][1]} (out shown below zero)")
    return _base(fig, f"Money in and out, by {p['flow_freq']}", 300, legend=True)


def hub_layers(p, unit="lakh"):
    d = p["layers"]
    if d.empty:
        return empty("No incoming transfers")
    fig = go.Figure(go.Bar(x=d["layer"], y=d["money"] / UNITS[unit][0], marker_color=T.VIOLET,
                           text=d["transfers"].astype(str) + " txns", textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT)))
    fig.update_yaxes(title=UNITS[unit][1])
    return _base(fig, "Layer where money arrives", 300)


def hub_hours(p):
    h = p["hours"]
    if h is None or h.sum() == 0:
        return empty("No usable times for this hub")
    fig = go.Figure(go.Bar(x=[f"{i:02d}" for i in h.index], y=h.values, marker_color=[T.ORANGE if i < 6 or i >= 22 else T.TEAL for i in h.index]))
    fig.update_xaxes(title="Hour of day (orange = night, 22:00 to 06:00)")
    return _base(fig, "Credits by hour of day", 300)


def hub_gaps(p):
    g = p["gaps"]
    if g is None or len(g) == 0:
        return empty("No credit-then-debit pairs with times")
    edges = [0, 300, 1800, 7200, 21600, 86400, 259200, float("inf")]
    names = ["< 5 min", "5-30 min", "30 min-2 h", "2-6 h", "6-24 h", "1-3 days", "> 3 days"]
    cnt = pd.cut(g, bins=edges, labels=names, right=False).value_counts().reindex(names).fillna(0).astype(int)
    fig = go.Figure(go.Bar(x=names, y=cnt.values, marker_color=[T.RISK_T1, T.RISK_T1, T.RISK_T2, T.RISK_T2, T.RISK_T3, T.RISK_T3, T.RISK_T3],
                           text=cnt.values, textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT)))
    fig.update_xaxes(title="Time from credit to next debit (red = fastest)")
    fig.update_yaxes(title="Credits")
    return _base(fig, "Time from credit to next debit", 300)


def hub_states(p, unit="lakh"):
    s = p["states"].head(10).iloc[::-1]
    if s.empty:
        return empty("No victim state for these complaints")
    pct = _pct_of_max(s["loss"])
    fig = go.Figure(go.Bar(y=s["state"], x=s["loss"] / UNITS[unit][0], orientation="h", marker_color=[T.band_colour(x) for x in pct],
                           text=s["complaints"].astype(str) + " cmp", textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT)))
    fig.update_xaxes(title=f"Victim loss ({UNITS[unit][1]})", range=[0, float(s["loss"].max() / UNITS[unit][0]) * 1.25])
    return _base(fig, "Where this hub's victims are (colour = % of the top state)", 300)


def hub_channels(p, unit="lakh"):
    d = p["channels"]
    if d.empty:
        return empty("No incoming transfers")
    fig = go.Figure(go.Pie(labels=d["channel"], values=d["money"], hole=0.55, marker=dict(colors=T.PALETTE), textinfo="label+percent",
                           textfont=dict(color="#fff")))
    return _base(fig, "Inbound channels", 300)


# ---------------------------------------------------------------- top 10 hotspot state sketches (tab 1, right column)
HOTSPOT_LABEL = {"hub_linked": "hub-linked complaints", "complaints": "complaints", "loss": "loss"}


def _state_rings(name):
    """Outer rings of one state from the boundary file (holes left out for a clean sketch)."""
    for f in _geo()["features"]:
        p = f["properties"]
        if p.get("kind") == "state" and p.get("name") == name:
            g = f["geometry"]
            polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
            return [np.asarray(poly[0], dtype=float) for poly in polys if len(poly) and len(poly[0]) > 2]
    return []


def hotspot_states(v, metric="hub_linked", n=10):
    """Top n states by the chosen measure, highest first. Victim-side geography."""
    s = v["states"]
    if s.empty or metric not in s:
        return s.head(0)
    s = s[s[metric] > 0].sort_values([metric, "complaints"], ascending=False).head(n).reset_index(drop=True)
    s["rank"] = s.index + 1
    s["pct_of_top"] = _pct_of_max(s[metric]) if len(s) else s[metric]
    return s


def state_sketch_svg(name, v, colour, show_districts=True, w=300, h=150, fill=False):
    """One state drawn on its own as an outline sketch, scaled to fit the box, with its district hotspots as dots."""
    rings = _state_rings(name)
    if not rings:
        return (f'<svg viewBox="0 0 {w} {h}" width="100%" height="{"100%" if fill else h}"><text x="{w/2}" y="{h/2}" fill="{T.MUTED}" '
                f'font-size="12" text-anchor="middle">Outline not available</text></svg>')
    allpts = np.vstack(rings)
    lat0 = np.deg2rad(allpts[:, 1].mean())
    kx = np.cos(lat0)                                  # simple equal-area-ish squeeze so shapes look right

    def proj(a):
        return np.c_[a[:, 0] * kx, -a[:, 1]]
    P = proj(allpts)
    (x0, y0), (x1, y1) = P.min(0), P.max(0)
    pad = 8
    sc = min((w - 2 * pad) / max(x1 - x0, 1e-6), (h - 2 * pad) / max(y1 - y0, 1e-6))
    ox = (w - (x1 - x0) * sc) / 2 - x0 * sc
    oy = (h - (y1 - y0) * sc) / 2 - y0 * sc

    def path(a):
        q = proj(a) * sc + [ox, oy]
        return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in q) + " Z"
    d = " ".join(path(r) for r in rings)
    parts = [f'<svg class="hs-svg" viewBox="0 0 {w} {h}" width="100%" height="{"100%" if fill else h}" preserveAspectRatio="xMidYMid meet" xmlns="http://www.w3.org/2000/svg">',
             # sketch look: soft wide under-stroke, faint fill, crisp outline, a dashed pencil echo
             f'<path d="{d}" fill="{colour}" fill-opacity="0.13" stroke="{colour}" stroke-opacity="0.22" stroke-width="6" stroke-linejoin="round"/>',
             f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="1.8" stroke-linejoin="round"/>',
             f'<path d="{d}" fill="none" stroke="#FFFFFF" stroke-opacity="0.35" stroke-width="0.7" stroke-dasharray="3 3" '
             f'transform="translate(1.2,1.2)"/>']
    if show_districts:
        alld = v["districts"].dropna(subset=["lat", "lon"])
        dd = alld[alld["state"] == name]
        if len(dd):
            mx = max(alld["complaints"].max(), 1)          # same scale in every card: % of the busiest district anywhere
            pct = dd["complaints"].astype(float) / mx * 100
            q = proj(dd[["lon", "lat"]].to_numpy(float)) * sc + [ox, oy]
            for (x, y), c, p_, dn in sorted(zip(q.tolist(), dd["complaints"], pct, dd["district"]), key=lambda t: t[1]):
                r = 2.5 + 6 * np.sqrt(c / mx)
                parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{T.band_colour(p_)}" fill-opacity="0.9" '
                             f'stroke="#0B1530" stroke-width="1"><title>{dn}: {c} complaints</title></circle>')
    parts.append("</svg>")
    return "".join(parts)


def hotspot_column_html(v, unit="lakh", metric="hub_linked", n=10, show_districts=True):
    """The far-right column of tab 1: top n states, rank 1 at the top, each as its own sketch card."""
    s = hotspot_states(v, metric, n)
    head = (f'<div class="hs-head">Top {n} mule hotspot states</div>'
            f'<div class="hs-sub">Ranked by {HOTSPOT_LABEL[metric]} · victim state</div>')
    if s.empty:
        return head + '<div class="hs-card"><div class="hs-meta">No state column in the file</div></div>'
    cards = [head]
    for _, r in s.iterrows():
        colour = T.band_colour(r["pct_of_top"])
        if metric == "loss":
            val = money(r["loss"], unit, 1)
        else:
            val = f'{int(r[metric]):,} {HOTSPOT_LABEL[metric]}'
        meta = f'{int(r["complaints"]):,} complaints · {money(r["loss"], unit, 1)}'
        cards.append(
            f'<div class="hs-card" style="--c:{colour}"><div class="hs-top"><span class="hs-rank">{int(r["rank"])}</span>'
            f'<span class="hs-name">{r["state"]}</span></div>'
            f'{state_sketch_svg(r["state"], v, colour, show_districts)}'
            f'<div class="hs-val">{val}</div><div class="hs-meta">{meta}</div></div>')
    return "".join(cards)


HOTSPOT_OPTIONS = {"hub_linked": "Hub-linked complaints (mule-affected)", "complaints": "Complaints", "loss": "Disputed / reported amount"}


def hotspot_head_html(n=10):
    return f'<div class="hs-head">Top {n} mule hotspot states</div>'


def hotspot_list_html(v, unit="lakh", metric="hub_linked", n=10, show_districts=True):
    """Phase 11 compact cards: sketch on the left, rank, name and numbers on the right. The list stretches to the
    height of the dashboard column (CSS in theme.py), so the 10th card ends where the last chart ends."""
    s = hotspot_states(v, metric, n)
    if s.empty:
        return '<div class="hs-list"><div class="hs-card"><div class="hs-meta">No state column in the file</div></div></div>'
    cards = []
    for _, r in s.iterrows():
        colour = T.band_colour(r["pct_of_top"])
        val = money(r["loss"], unit, 1) if metric == "loss" else f'{int(r[metric]):,} {"hub-linked" if metric == "hub_linked" else "complaints"}'
        meta = f'{int(r["complaints"]):,} complaints · {money(r["loss"], unit, 1)}' if metric != "complaints" else money(r["loss"], unit, 1)
        cards.append(
            f'<div class="hs-card hs-c2" style="--c:{colour}"><div class="hs-sk">{state_sketch_svg(r["state"], v, colour, show_districts, 200, 120, True)}</div>'
            f'<div class="hs-tx"><div class="hs-top"><span class="hs-rank">{int(r["rank"])}</span><span class="hs-name">{r["state"]}</span></div>'
            f'<div class="hs-val">{val}</div><div class="hs-meta">{meta}</div></div></div>')
    return '<div class="hs-list">' + "".join(cards) + "</div>"
