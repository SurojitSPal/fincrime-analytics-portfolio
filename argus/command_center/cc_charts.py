"""Plotly charts for the Command Center, all on a transparent background so the glass panels show through."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

import cc_theme as T

GEO_FILE = Path(__file__).resolve().parent / "geo" / "india_districts_light.geojson"
STATE_FILE = Path(__file__).resolve().parent / "geo" / "india_states_light.geojson"
CONFIG = {"displayModeBar": False, "responsive": True}
# India maps: Plotly 6.3 geo maps cannot lock the view to a region (no min zoom or bounds), so zoom and pan are off and
# the map stays fixed on India. Hover still works, and browser zoom (Ctrl +) keeps it sharp (outlines and names are vector).
CONFIG_MAP = {**CONFIG, "scrollZoom": False, "doubleClick": False, "showTips": False}
GEO_TRACES = {"choropleth", "scattergeo"}


def config_for(fig: go.Figure) -> dict:
    """The fixed-view config for India maps, the normal one for every other chart."""
    return CONFIG_MAP if any(t.type in GEO_TRACES for t in fig.data) else CONFIG


def base(fig: go.Figure, h: int, margin=(4, 4, 4, 4), legend=False) -> go.Figure:
    l, r, t, b = margin
    fig.update_layout(height=h, margin=dict(l=l, r=r, t=t, b=b), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family=T.FONT, color=T.MUTED, size=13), showlegend=legend,
                      hoverlabel=dict(bgcolor="#0E1A24", bordercolor="#1FD1A5", font=dict(color=T.TEXT, size=14)),
                      legend=dict(orientation="h", y=1.14, x=1, xanchor="right", font=dict(size=13, color=T.MUTED), bgcolor="rgba(0,0,0,0)"))
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor="rgba(120,200,190,.12)", tickfont=dict(size=13))
    fig.update_yaxes(gridcolor="rgba(120,200,190,.07)", zeroline=False, tickfont=dict(size=13))
    return fig


def _rgba(hex_c: str, a: float) -> str:
    h = hex_c.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"


def donut(labels, values, colors, centre: str, sub: str, h: int = 150) -> go.Figure:
    fig = go.Figure(go.Pie(labels=labels, values=values, hole=.74, sort=False, direction="clockwise",
                           marker=dict(colors=colors, line=dict(color="#0A121A", width=2)), textinfo="none",
                           hovertemplate="%{label}: %{value:,} (%{percent})<extra></extra>"))
    fig.add_annotation(text=f"<b style='font-size:24px;color:#fff'>{centre}</b><br><span style='font-size:13px'>{sub}</span>",
                       showarrow=False, x=.5, y=.5, font=dict(color=T.MUTED))
    return base(fig, h)


def area(x, y, color=T.TEAL, h: int = 150, name="", ysuffix="", spline=True, marker_last=False) -> go.Figure:
    fig = go.Figure(go.Scatter(x=x, y=y, mode="lines", name=name, line=dict(color=color, width=2, shape="spline" if spline else "linear", smoothing=.6),
                               fill="tozeroy", fillcolor=_rgba(color, .12), hovertemplate=f"%{{x}}<br>%{{y:,.1f}}{ysuffix}<extra></extra>"))
    if marker_last and len(x):
        fig.add_trace(go.Scatter(x=[list(x)[-1]], y=[list(y)[-1]], mode="markers", marker=dict(color=color, size=8,
                                 line=dict(color="#fff", width=1.5)), hoverinfo="skip"))
    return base(fig, h, margin=(46, 8, 8, 32))


def lines(x, series: dict, h: int = 170, ysuffix="", secondary: str | None = None) -> go.Figure:
    fig = go.Figure()
    for name, (y, color) in series.items():
        fig.add_trace(go.Scatter(x=x, y=y, name=name, mode="lines+markers", line=dict(color=color, width=2, shape="spline", smoothing=.5),
                                 marker=dict(size=4), yaxis="y2" if name == secondary else "y",
                                 hovertemplate=f"{name}: %{{y:,.0f}}{ysuffix}<extra></extra>"))
    fig = base(fig, h, margin=(50, 50 if secondary else 8, 28, 32), legend=True)
    if secondary:
        fig.update_layout(yaxis2=dict(overlaying="y", side="right", showgrid=False, tickfont=dict(size=13)))
    return fig


def vbars(cats, vals, colors, h: int = 160, text=None, ysuffix="") -> go.Figure:
    fig = go.Figure(go.Bar(x=list(cats), y=list(vals), marker=dict(color=colors, line=dict(width=0), cornerradius=4),
                           text=text, textposition="outside", textfont=dict(color=T.TEXT, size=13), cliponaxis=False,
                           hovertemplate=f"%{{x}}: %{{y:,}}{ysuffix}<extra></extra>"))
    fig = base(fig, h, margin=(40, 8, 24, 32))
    fig.update_layout(bargap=.42)
    return fig


def heat(z, x, y, h: int = 230) -> go.Figure:
    scale = [[0, "#7F1D1D"], [0.35, "#F0484F"], [0.6, "#F5A524"], [0.8, "#84CC16"], [1, "#16A34A"]]
    fig = go.Figure(go.Heatmap(z=z, x=x, y=y, zmin=60, zmax=100, colorscale=scale, xgap=3, ygap=3, showscale=False,
                               text=[[f"{v:.0f}%" for v in row] for row in z], texttemplate="%{text}", textfont=dict(color="#0A121A", size=13),
                               hovertemplate="%{y} · %{x}: %{z:.0f}% effective<extra></extra>"))
    fig = base(fig, h, margin=(150, 8, 8, 32))
    fig.update_yaxes(autorange="reversed", gridcolor="rgba(0,0,0,0)")
    return fig


def network(nodes: pd.DataFrame, edges, h: int = 250) -> go.Figure:
    pos = nodes.set_index("id")[["x", "y"]]
    ex, ey = [], []
    for a, b in edges:
        ex += [pos.at[a, "x"], pos.at[b, "x"], None]
        ey += [pos.at[a, "y"], pos.at[b, "y"], None]
    fig = go.Figure(go.Scatter(x=ex, y=ey, mode="lines", line=dict(color="rgba(59,140,246,.45)", width=1), hoverinfo="skip"))
    style = {"Victim (complaint)": (T.BLUE, 7), "First-layer mule": (T.AMBER, 10), "Mule hub": (T.RED, 20), "Cash-out (ATM / AePS)": (T.VIOLET, 9)}
    for role, (c, s) in style.items():
        d = nodes[nodes["role"] == role]
        if role == "Mule hub":
            fig.add_trace(go.Scatter(x=d["x"], y=d["y"], mode="markers", marker=dict(size=s * 2.2, color=_rgba(c, .18)), hoverinfo="skip", showlegend=False))
        fig.add_trace(go.Scatter(x=d["x"], y=d["y"], mode="markers", name=role, marker=dict(size=s, color=c, line=dict(color="#0A121A", width=1)),
                                 hovertemplate=f"{role}<extra></extra>"))
    fig = base(fig, h, margin=(4, 4, 34, 4), legend=True)
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False, scaleanchor="x")
    fig.update_layout(legend=dict(y=1.1, x=0, xanchor="left"))
    return fig


def roc(fpr, tpr, auc: float, h: int = 220) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(color="rgba(255,255,255,.18)", dash="dot"), hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=fpr, y=tpr, mode="lines", line=dict(color=T.TEAL, width=2.5), fill="tozeroy", fillcolor=_rgba(T.TEAL, .1),
                             hovertemplate="False alarms %{x:.0%}<br>Mules caught %{y:.0%}<extra></extra>"))
    fig.add_annotation(text=f"AUC {auc:.3f}", x=.62, y=.25, showarrow=False, font=dict(color="#fff", size=16))
    fig = base(fig, h, margin=(56, 8, 8, 48))
    fig.update_xaxes(title=dict(text="share of genuine accounts flagged", font=dict(size=13)), tickformat=".0%")
    fig.update_yaxes(title=dict(text="share of mules caught", font=dict(size=13)), tickformat=".0%")
    return fig


def score_hist(score, y, threshold: int, h: int = 220) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Histogram(x=score[~y], name="Genuine", marker_color=_rgba(T.BLUE, .55), xbins=dict(size=4)))
    fig.add_trace(go.Histogram(x=score[y], name="Mule", marker_color=_rgba(T.RED, .8), xbins=dict(size=4)))
    fig.add_vline(x=threshold, line=dict(color=T.AMBER, dash="dash"), annotation_text=f"threshold {threshold}",
                  annotation_font=dict(color=T.AMBER, size=13))
    fig = base(fig, h, margin=(50, 8, 28, 32), legend=True)
    fig.update_layout(barmode="overlay")
    return fig


# ------------------------------------------------------------------ India maps
@lru_cache(maxsize=1)
def geo() -> dict:
    return json.loads(GEO_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def districts() -> list[tuple[str, str]]:
    return [(f["properties"]["state"], f["properties"]["district"]) for f in geo()["features"]]


@lru_cache(maxsize=1)
def states_geo() -> dict:
    return json.loads(STATE_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def centroids() -> dict:
    """A point inside each state (stored in the state file), for labels, hotspot dots and corridors."""
    return {f["id"]: (f["properties"]["lon"], f["properties"]["lat"]) for f in states_geo()["features"]}


def _geo_layout(fig, h):
    """Fixed on India (mainland plus the islands), filling the whole chart area. No drag-pan (config_for turns off scroll-zoom)."""
    fig.update_geos(visible=False, bgcolor="rgba(0,0,0,0)", projection_type="mercator",
                    lonaxis_range=[67.6, 97.6], lataxis_range=[6.2, 37.4], center=dict(lon=82.6, lat=22.6))
    fig = base(fig, h, margin=(0, 0, 0, 0))
    fig.update_layout(dragmode=False)
    return fig


def state_map(state_df: pd.DataFrame, metric: str, label: str, h: int = 460, glow: int = 5, fmt=None, labels: int = 6,
              label_size: int = 13) -> go.Figure:
    """One shape per state, coloured by the state's figure, with state borders, names on the top states and glowing hotspots."""
    val = dict(zip(state_df["state"], state_df[metric]))
    show = dict(zip(state_df["state"], state_df["show"]))
    ids = [f["id"] for f in states_geo()["features"]]
    z = [float(val.get(s, 0)) for s in ids]
    txt = [f"<b>{show.get(s, s)}</b><br>{label}: {fmt(v) if fmt else f'{v:,.0f}'}" for s, v in zip(ids, z)]
    fig = go.Figure(go.Choropleth(geojson=states_geo(), locations=ids, z=z, featureidkey="id", colorscale=T.MAP_SCALE, zmin=0,
                                  showscale=False, marker_line_color="rgba(170,235,225,.55)", marker_line_width=0.8,
                                  text=txt, hovertemplate="%{text}<extra></extra>"))
    c = centroids()
    top = [s for s in state_df["state"].head(glow) if s in c]
    for size, op in ((46, .10), (30, .2), (15, .45), (7, 1)):
        if top:
            fig.add_trace(go.Scattergeo(lon=[c[s][0] for s in top], lat=[c[s][1] for s in top], mode="markers", hoverinfo="skip",
                                        marker=dict(size=size, color=_rgba(T.TEAL if size > 6 else "#E8FFF8", op), line=dict(width=0))))
    named = [s for s in state_df["state"].head(labels) if s in c]
    if named:
        glowing = set(top)
        lon = [c[s][0] for s in named]
        lat = [c[s][1] - (0.9 if s in glowing else 0) for s in named]      # under the glow dot, else at the state's centre
        # one vector text label per state; a CSS text shadow (not offset copies) keeps it crisp at any zoom
        fig.add_trace(go.Scattergeo(lon=lon, lat=lat, mode="text", text=[show.get(s, s).split(" /")[0] for s in named], hoverinfo="skip",
                                    textfont=dict(color="#FFFFFF", size=label_size, family=T.FONT, weight=700,
                                                  shadow="0 0 3px rgba(2,6,10,.95), 0 0 6px rgba(2,6,10,.8)")))
    return _geo_layout(fig, h)


def district_map(dist_df: pd.DataFrame, h: int = 300) -> go.Figure:
    scale = [[0, "#0B1A2A"], [0.2, "#123B6B"], [0.45, "#2563EB"], [0.7, "#F5A524"], [1, "#F0484F"]]
    fig = go.Figure(go.Choropleth(geojson=geo(), locations=dist_df["id"], z=dist_df["mules"], featureidkey="id", colorscale=scale,
                                  zmax=float(dist_df["mules"].quantile(.98)), marker_line_color="rgba(6,11,18,.5)", marker_line_width=0.2,
                                  colorbar=dict(thickness=8, len=.7, x=.98, tickfont=dict(color=T.MUTED, size=12), outlinewidth=0, title=None),
                                  text=dist_df["district"] + ", " + dist_df["state"],
                                  hovertemplate="%{text}<br>Mule accounts flagged: %{z}<extra></extra>"))
    return _geo_layout(fig, h)


def corridor_map(state_df: pd.DataFrame, flows, h: int = 360) -> go.Figure:
    fig = state_map(state_df, "alerts", "Alerts", h=h, glow=0, labels=8, label_size=12)
    c = centroids()
    vmax = max(v for *_, v in flows)
    for a, b, v in flows:
        if a in c and b in c:
            (x0, y0), (x1, y1) = c[a], c[b]
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2 + 2.2           # bend the line a little
            xs = [(1 - t) ** 2 * x0 + 2 * (1 - t) * t * mx + t ** 2 * x1 for t in np.linspace(0, 1, 16)]
            ys = [(1 - t) ** 2 * y0 + 2 * (1 - t) * t * my + t ** 2 * y1 for t in np.linspace(0, 1, 16)]
            fig.add_trace(go.Scattergeo(lon=xs, lat=ys, mode="lines", line=dict(width=1 + 3 * v / vmax, color=_rgba(T.AMBER, .75)),
                                        hovertemplate=f"{a} → {b}: {v:.0f}% of layered money<extra></extra>"))
            fig.add_trace(go.Scattergeo(lon=[x1], lat=[y1], mode="markers", marker=dict(size=7, color=T.AMBER), hoverinfo="skip"))
    return fig
