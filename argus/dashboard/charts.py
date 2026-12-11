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
        title=dict(text=title or "", x=0.01, font=dict(size=14, color=T.TEXT)))
    fig.update_xaxes(gridcolor=T.GRID, zerolinecolor=T.GRID, linecolor=T.GRID, tickfont=dict(color=T.MUTED))
    fig.update_yaxes(gridcolor=T.GRID, zerolinecolor=T.GRID, linecolor=T.GRID, tickfont=dict(color=T.MUTED))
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
    """Static map. Colour = intensity as % of the busiest state: under 40% green, 40-80% yellow, over 80% red."""
    st = v["states"].set_index("state")
    geo = {"type": "FeatureCollection", "features": [f for f in _geo()["features"] if f["properties"].get("kind") == "state"]}
    names = [f["properties"]["name"] for f in geo["features"]]
    pct = _pct_of_max(st[metric]).reindex(names)
    label = {"complaints": "complaints", "loss": "loss", "hub_linked": "hub-linked complaints"}[metric]
    G, Y, R = T.GREEN, T.YELLOW, T.RED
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
    return _base(fig, "Top states by loss (colour = % of the top state)", 270)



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
    return _base(fig, "Top probable mule hubs (colour = % of the top hub) - click a bar", 270)



def hub_bubble(v, show_ids=False):
    h = v["hubs"]
    if h.empty:
        return empty("No hubs to plot")
    lab = h["account_id"] if show_ids else h["hub_label"]
    lab_txt = [t if i < 8 else "" for i, t in enumerate(lab)]
    fig = go.Figure(go.Scatter(
        x=h["complaints"], y=h["mule_hub_score"], mode="markers+text", text=lab_txt, customdata=np.c_[lab, h["hub_label"]], textposition="top center", textfont=dict(color=T.MUTED, size=9),
        marker=dict(size=np.sqrt(h["received"].clip(lower=1)) / np.sqrt(max(h["received"].max(), 1)) * 38 + 8, color=h["fan_in_unique_count"],
                    colorscale=[[0, T.CYAN], [0.5, T.VIOLET], [1, T.PINK]], line=dict(color="#fff", width=0.7), opacity=0.85,
                    colorbar=dict(title=dict(text="Senders", font=dict(color=T.MUTED)), thickness=8, len=0.6, tickfont=dict(color=T.MUTED))),
        hovertemplate="%{customdata[0]}<br>Complaints %{x}<br>Score %{y:.1f}<br><i>Click to open hub profile</i><extra></extra>"))
    fig.update_layout(clickmode="event+select")
    fig.update_xaxes(title="Complaints touching the account")
    fig.update_yaxes(title="Hub score")
    return _base(fig, "Hub score vs complaints (size = money received) - click a bubble", 360)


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
    return _base(fig, "How concentrated is the money? (Pareto of hubs)", 340, legend=True)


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
    fig.update_xaxes(title="Layers (hops) per complaint")
    fig.update_yaxes(title="Complaints")
    return _base(fig, "How deep do the trails go?", 320)


def heatmap(v):
    h = v["heat"]
    if h is None:
        return empty("No usable timestamps")
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    if not v["heat_has_hours"]:
        s = h.sum(axis=1)
        fig = go.Figure(go.Bar(x=days, y=s.values, marker=dict(color=s.values, colorscale=T.SCALE_HEAT)))
        return _base(fig, "Transfers by weekday (the file has dates but no times)", 320)
    fig = go.Figure(go.Heatmap(z=h.values, x=[f"{i:02d}" for i in range(24)], y=days, colorscale=T.SCALE_HEAT, xgap=2, ygap=2,
                               colorbar=dict(thickness=8, tickfont=dict(color=T.MUTED)), hovertemplate="%{y} %{x}:00<br>%{z} transfers<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title="Hour of day")
    return _base(fig, "When does the money move? (weekday × hour)", 320)


def drain(v):
    d = v["drain"]
    if d["hubs"].sum() == 0:
        return empty("No hub shows a same-complaint pass-through time")
    fig = go.Figure(go.Bar(x=d["speed"], y=d["hubs"], marker=dict(color=[T.CORAL, T.ORANGE, T.GOLD, T.MINT, T.CYAN, T.BLUE]),
                           text=d["hubs"], textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT)))
    fig.update_yaxes(title="Hubs")
    return _base(fig, "How fast do hubs pass money on?", 320)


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
    return _base(fig, f"Benford check: {b['level']} (MAD {b['mad']:.4f}, n={b['n']:,})", 320, legend=True)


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
    return _base(fig, f"Where the money comes from and goes ({UNITS[unit][1]}): victim state → hub → {v.get('sankey_end', 'channel')}", 460)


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
    return _base(fig, "How far do complaints travel? (green under 40%, yellow 40-80%, red over 80%)", 340)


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
    return _base(fig, "At which layer money reaches this hub", 300)


def hub_hours(p):
    h = p["hours"]
    if h is None or h.sum() == 0:
        return empty("No usable times for this hub")
    fig = go.Figure(go.Bar(x=[f"{i:02d}" for i in h.index], y=h.values, marker_color=[T.ORANGE if i < 6 or i >= 22 else T.TEAL for i in h.index]))
    fig.update_xaxes(title="Hour of day (orange = night, 22:00-06:00)")
    return _base(fig, "When money arrives", 300)


def hub_gaps(p):
    g = p["gaps"]
    if g is None or len(g) == 0:
        return empty("No credit-then-debit pairs with times")
    edges = [0, 300, 1800, 7200, 21600, 86400, 259200, float("inf")]
    names = ["< 5 min", "5-30 min", "30 min-2 h", "2-6 h", "6-24 h", "1-3 days", "> 3 days"]
    cnt = pd.cut(g, bins=edges, labels=names, right=False).value_counts().reindex(names).fillna(0).astype(int)
    fig = go.Figure(go.Bar(x=names, y=cnt.values, marker_color=[T.RED, T.RED, T.YELLOW, T.YELLOW, T.GREEN, T.GREEN, T.GREEN],
                           text=cnt.values, textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT)))
    fig.update_xaxes(title="Time from credit to next debit (red = fastest)")
    fig.update_yaxes(title="Credits")
    return _base(fig, "How fast the money leaves", 300)


def hub_states(p, unit="lakh"):
    s = p["states"].head(10).iloc[::-1]
    if s.empty:
        return empty("No victim state for these complaints")
    pct = _pct_of_max(s["loss"])
    fig = go.Figure(go.Bar(y=s["state"], x=s["loss"] / UNITS[unit][0], orientation="h", marker_color=[T.band_colour(x) for x in pct],
                           text=s["complaints"].astype(str) + " cmp", textposition="outside", cliponaxis=False, textfont=dict(color=T.TEXT)))
    fig.update_xaxes(title=f"Victim loss ({UNITS[unit][1]})", range=[0, float(s["loss"].max() / UNITS[unit][0]) * 1.25])
    return _base(fig, "Where the victims of this hub are (colour = % of top state)", 300)


def hub_channels(p, unit="lakh"):
    d = p["channels"]
    if d.empty:
        return empty("No incoming transfers")
    fig = go.Figure(go.Pie(labels=d["channel"], values=d["money"], hole=0.55, marker=dict(colors=T.PALETTE), textinfo="label+percent",
                           textfont=dict(color="#fff")))
    return _base(fig, "Channels money arrives by", 300)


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
