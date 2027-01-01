"""Small inline SVG visuals for the ARGUS home screen (Phase 12b): sparklines, mini bars, a split bar, a ring,
a hub risk gauge by tier and a whole-India hotspot map.

Plain SVG strings, drawn from the same view the dashboard already built (engine.build_view), so they show
instantly, need no extra library and look the same in every browser. Nothing here changes a number or a score.
"""
from __future__ import annotations

from functools import lru_cache
from html import escape

import numpy as np
import pandas as pd

import charts as C
import theme as T

MUTED = T.MUTED


def _svg(w, h, body, cls="mini"):
    return (f'<svg class="{cls}" viewBox="0 0 {w} {h}" width="100%" height="100%" preserveAspectRatio="none" '
            f'xmlns="http://www.w3.org/2000/svg">{body}</svg>')


def spark(values, colour, w=400, h=50, fill=True):
    """A sparkline with a soft area under it and a dot on the last value."""
    v = [float(x) for x in values if x == x]
    if len(v) < 2:
        return ""
    lo, hi = min(v), max(v)
    span = (hi - lo) or 1.0
    xs = np.linspace(3, w - 5, len(v))
    ys = [h - 5 - (x - lo) / span * (h - 12) for x in v]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    gid = f"g{abs(hash((tuple(v), colour))) % 10**8}"
    area = (f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{colour}" stop-opacity=".45"/>'
            f'<stop offset="1" stop-color="{colour}" stop-opacity="0"/></linearGradient></defs>'
            f'<polygon points="{xs[0]:.1f},{h} {line} {xs[-1]:.1f},{h}" fill="url(#{gid})"/>') if fill else ""
    return _svg(w, h, area + f'<polyline points="{line}" fill="none" stroke="{colour}" stroke-width="2.2" stroke-linejoin="round" '
                f'vector-effect="non-scaling-stroke"/><circle cx="{xs[-1]:.1f}" cy="{ys[-1]:.1f}" r="3.2" fill="{colour}"/>')


def bars(values, colours, labels=None, w=None, h=None):
    """Mini column chart in plain HTML (crisp text at any tile width): one colour per bar, optional value on top."""
    v = [max(float(x), 0) for x in values]
    if not v:
        return ""
    cols = colours if isinstance(colours, (list, tuple)) else [colours] * len(v)
    mx = max(max(v), 1e-9)
    cells = "".join(
        f'<div class="mb-c" title="{escape(str(labels[i])) if labels else f"{x:,.0f}"}">'
        + (f'<span class="mb-l">{escape(str(labels[i]))}</span>' if labels else "")
        + f'<div class="mb-b" style="height:{max(4.0, x / mx * 100):.0f}%;background:{cols[i % len(cols)]}"></div></div>'
        for i, x in enumerate(v))
    return f'<div class="mb{" mb-lab" if labels else ""}">{cells}</div>'


def split_bar(parts, w=None, h=None):
    """One horizontal bar cut into coloured parts, with the three biggest parts named underneath (plain HTML)."""
    parts = [(lab, float(val), col) for lab, val, col in parts if val and val > 0]
    tot = sum(p[1] for p in parts)
    if not tot:
        return ""
    segs = "".join(f'<span style="flex:{val / tot:.4f};background:{col}" title="{escape(lab)} {val / tot:.0%}"></span>' for lab, val, col in parts)
    top = sorted(parts, key=lambda p: -p[1])[:3]
    names = " · ".join(f"{escape(lab)} {val / tot:.0%}" for lab, val, _ in top)
    return f'<div class="sb"><div class="sb-bar">{segs}</div><div class="sb-n">{names}</div></div>'


def ring(pct, colour, label="", size=64):
    """A progress ring with the number in the middle (for example the data quality score)."""
    p = max(0.0, min(float(pct), 100.0))
    r, c = size / 2 - 6, size / 2
    circ = 2 * np.pi * r
    return (f'<svg class="ring" viewBox="0 0 {size} {size}" width="{size}" height="{size}" xmlns="http://www.w3.org/2000/svg">'
            f'<circle cx="{c}" cy="{c}" r="{r:.1f}" fill="none" stroke="rgba(160,180,230,.18)" stroke-width="7"/>'
            f'<circle cx="{c}" cy="{c}" r="{r:.1f}" fill="none" stroke="{colour}" stroke-width="7" stroke-linecap="round" '
            f'stroke-dasharray="{circ * p / 100:.1f} {circ:.1f}" transform="rotate(-90 {c} {c})"/>'
            f'<text x="{c}" y="{c + 4}" text-anchor="middle" font-size="13" font-weight="800" fill="#fff">{label or f"{p:.0f}"}</text></svg>')


def tier_counts(v) -> list[int]:
    """Hubs in the file by tier, Tier 1 first, on the same cut-offs as the tier chart (75+, 50 to 74, under 50)."""
    s = v["hubs"]["mule_hub_score"] if len(v["hubs"]) else pd.Series(dtype=float)
    return [int((s >= 75).sum()), int(((s >= 50) & (s < 75)).sum()), int((s < 50).sum())]


def tier_gauge(counts, w=220, h=128):
    """Half-ring gauge: hubs by tier, red / amber / grey, total in the middle."""
    tot = sum(counts)
    cx, cy, r, sw = w / 2, h - 14, min(w / 2 - 14, h - 26), 18
    out = [f'<path d="M {cx - r:.1f} {cy:.1f} A {r:.1f} {r:.1f} 0 0 1 {cx + r:.1f} {cy:.1f}" fill="none" '
           f'stroke="rgba(160,180,230,.16)" stroke-width="{sw}"/>']
    if tot:
        a0 = np.pi
        for n, col in zip(counts, (T.RISK_T1, T.RISK_T2, T.RISK_T3)):
            if not n:
                continue
            a1 = a0 - np.pi * n / tot
            x0, y0 = cx + r * np.cos(a0), cy - r * np.sin(a0)
            x1, y1 = cx + r * np.cos(a1), cy - r * np.sin(a1)
            out.append(f'<path d="M {x0:.1f} {y0:.1f} A {r:.1f} {r:.1f} 0 0 1 {x1:.1f} {y1:.1f}" fill="none" stroke="{col}" '
                       f'stroke-width="{sw}"/>')
            a0 = a1
    out.append(f'<text x="{cx}" y="{cy - 10}" text-anchor="middle" font-size="26" font-weight="800" fill="#fff">{tot:,}</text>'
               f'<text x="{cx}" y="{cy + 8}" text-anchor="middle" font-size="11" fill="{MUTED}">probable hubs</text>')
    return (f'<svg class="gauge" viewBox="0 0 {w} {h}" width="100%" height="100%" preserveAspectRatio="xMidYMid meet" '
            f'xmlns="http://www.w3.org/2000/svg">{"".join(out)}</svg>')


def tier_legend(counts) -> str:
    names = ("Tier 1 · high", "Tier 2 · medium", "Tier 3 · lower")
    return "".join(f'<div class="lg"><span style="background:{c}"></span>{n}<b>{k:,}</b></div>'
                   for n, k, c in zip(names, counts, (T.RISK_T1, T.RISK_T2, T.RISK_T3)))


# ---------------------------------------------------------------- whole-India hotspot map (states shaded by intensity)
@lru_cache(maxsize=4)
def _india_paths(w: int, h: int):
    """State outlines projected once into a w x h box: {state name: svg path}."""
    feats = [f for f in C._geo()["features"] if f["properties"].get("kind") == "state"]
    rings = {}
    for f in feats:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        rings[f["properties"]["name"]] = [np.asarray(p[0], dtype=float) for p in polys if len(p) and len(p[0]) > 2]
    allpts = np.vstack([r for rs in rings.values() for r in rs])
    kx = np.cos(np.deg2rad(allpts[:, 1].mean()))
    P = np.c_[allpts[:, 0] * kx, -allpts[:, 1]]
    (x0, y0), (x1, y1) = P.min(0), P.max(0)
    pad = 4
    sc = min((w - 2 * pad) / (x1 - x0), (h - 2 * pad) / (y1 - y0))
    ox, oy = (w - (x1 - x0) * sc) / 2 - x0 * sc, (h - (y1 - y0) * sc) / 2 - y0 * sc
    out, centre = {}, {}
    for name, rs in rings.items():
        big = max(rs, key=len)                     # badge place: middle of the state's largest piece
        bq = np.c_[big[:, 0] * kx, -big[:, 1]] * sc + [ox, oy]
        centre[name] = (float(bq[:, 0].mean()), float(bq[:, 1].mean()))
        segs = []
        for r in rs:
            if len(r) > 160:                       # light simplification: the map is small
                r = r[:: max(1, len(r) // 160)]
            q = np.c_[r[:, 0] * kx, -r[:, 1]] * sc + [ox, oy]
            segs.append("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in q) + " Z")
        out[name] = " ".join(segs)
    return out, centre


def india_map(v, metric="hub_linked", w=300, h=330, top=3):
    """Every state shaded on the risk colour set by its share of the busiest state. The top ranked states carry a
    numbered badge that matches the numbered list beside the map, so a viewer can tell which state is which."""
    paths, centre = _india_paths(w, h)
    s = v["states"].set_index("state") if len(v["states"]) else pd.DataFrame(columns=[metric])
    vals = s[metric].astype(float) if metric in s else pd.Series(dtype=float)
    mx = float(vals.max()) if len(vals) and vals.max() > 0 else 1.0
    out = []
    for name, d in paths.items():
        val = float(vals.get(name, 0) or 0)
        if val > 0:
            pct = val / mx * 100
            col, op = T.band_colour(pct), 0.35 + 0.6 * pct / 100
        else:
            col, op = "#2A3F82", 0.55
        out.append(f'<path d="{d}" fill="{col}" fill-opacity="{op:.2f}" stroke="#C9D6FF" stroke-opacity=".55" stroke-width=".6">'
                   f'<title>{escape(name)}: {val:,.0f} {C.HOTSPOT_LABEL.get(metric, metric)}</title></path>')
    ranked = C.hotspot_states(v, metric, top) if top else None
    if ranked is not None and len(ranked):
        r = max(8.0, w / 28)
        for rk, name, p in sorted(zip(ranked["rank"], ranked["state"], ranked["pct_of_top"]), key=lambda t: -t[0]):
            if name not in centre:
                continue
            cx, cy = centre[name]
            out.append(f'<g class="rk"><title>{int(rk)}. {escape(name)}</title>'
                       f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="#FFFFFF" stroke="{T.band_colour(p)}" stroke-width="2.6"/>'
                       f'<text x="{cx:.1f}" y="{cy + r * 0.38:.1f}" text-anchor="middle" font-size="{r * 1.1:.1f}" font-weight="800" '
                       f'fill="#0B1530">{int(rk)}</text></g>')
    return (f'<svg class="india" viewBox="0 0 {w} {h}" width="100%" height="100%" preserveAspectRatio="xMidYMid meet" '
            f'xmlns="http://www.w3.org/2000/svg">{"".join(out)}</svg>')


def top_states_list(v, metric="hub_linked", n=3) -> str:
    s = C.hotspot_states(v, metric, n)
    if s.empty:
        return ""
    head = f'<div class="ts-h"><span>State</span><span>{escape(C.HOTSPOT_LABEL.get(metric, metric).capitalize())}</span></div>'
    return head + "".join(f'<div class="ts"><span class="ts-r" style="background:{T.band_colour(p)}">{int(r)}</span>{escape(st)}'
                   f'<b>{int(val):,}</b></div>' for r, st, val, p in zip(s["rank"], s["state"], s[metric], s["pct_of_top"]))


# ---------------------------------------------------------------- the data behind each home tile's mini chart
def monthly_counts(v, col=None) -> list[float]:
    c = v["complaints"].dropna(subset=["reported"])
    if c.empty:
        return []
    if col:
        c = c[c[col].astype(bool)]
    m = c["reported"].dt.to_period("M").value_counts().sort_index()
    if len(m) > 1:
        m = m.reindex(pd.period_range(m.index.min(), m.index.max(), freq="M"), fill_value=0)
    return m.astype(float).tolist()
