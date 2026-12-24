"""Shared look for the TM alerts screens: the same deep navy panels, gold titles and vivid accents as the ARGUS dashboard.

Self-contained on purpose (no import from the dashboard folder), so the screens keep the look wherever they run.
"""
from __future__ import annotations

import re

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

APP = "ARGUS TM alerts"
BADGE = "Demo · fictional data · leads, never verdicts"

BG, PANEL, PANEL_2 = "#0B1530", "#14224A", "#1B2D5E"
TEXT, MUTED, GOLD_T = "#EAF0FF", "#9FB1DD", "#F5C451"
GRID = "rgba(160,180,230,0.14)"
CYAN, CORAL, GOLD, MINT, VIOLET, ORANGE, TEAL, PINK, BLUE, LIME = (
    "#22C7FF", "#FF6B7A", "#FFC83D", "#4FE3A1", "#A98BFF", "#FF9A3C", "#2EE6D6", "#F472B6", "#5B8CFF", "#B6F23C")
RED = "#FF4D4D"
PALETTE = [CYAN, CORAL, GOLD, MINT, VIOLET, ORANGE, TEAL, PINK, BLUE, LIME]
FONT = "Segoe UI, Inter, Arial, sans-serif"
LIMIT_ROW = "background-color: rgba(255,77,77,.30); color: #FFFFFF; font-weight: 600"

# Streamlit theme, the same values as the ARGUS dashboard's .streamlit/config.toml (used by the launchers)
THEME_FLAGS = ["--theme.base", "dark", "--theme.primaryColor", CYAN, "--theme.backgroundColor", BG,
               "--theme.secondaryBackgroundColor", PANEL, "--theme.textColor", TEXT]

CSS = f"""
<style>
.stApp {{ background: linear-gradient(160deg, #0A1430 0%, #0E1E4A 45%, #0A1430 100%) !important; }}
.block-container {{ max-width: 100% !important; padding: 2.6rem 1.1rem 2rem !important; }}
h1,h2,h3,h4,h5,p,span,label,div {{ font-family: {FONT}; }}
h2,h3,h4,h5 {{ color: {GOLD_T} !important; }}
[data-testid="stSidebar"] {{ background: #0E1A3C; border-right: 1px solid #243569; }}
[data-testid="stSidebar"] h2 {{ color: {GOLD_T} !important; }}
.hero {{ display:flex; align-items:center; justify-content:space-between; gap:12px; padding:10px 20px; margin-bottom:10px;
  border-radius:12px; background: linear-gradient(180deg,#1B2D5E 0%,#111E42 100%); border:1px solid #2E4A8F;
  box-shadow:0 4px 16px rgba(0,0,0,.28); }}
.hero h1 {{ margin:0; padding:0; font-size:clamp(1.1rem, 1.6vw, 1.7rem); color:{GOLD_T} !important; letter-spacing:.5px; }}
.hero .sub {{ color:{MUTED}; font-size:.82rem; margin-top:2px; }}
.badge {{ background:rgba(255,255,255,.12); color:#fff; padding:5px 12px; border-radius:20px; font-size:.76rem; font-weight:600;
  white-space:nowrap; }}
.hello {{ text-align:right; padding-top:6px; color:{TEXT}; }}
.hello b {{ color:{GOLD_T}; }}
[data-testid="stMetric"] {{ background: linear-gradient(180deg,#1B2D5E 0%,#111E42 100%); border:1px solid #2E4A8F; border-radius:10px;
  padding:10px 14px; box-shadow:0 4px 16px rgba(0,0,0,.28); }}
[data-testid="stMetricLabel"] p {{ color:{GOLD_T} !important; font-weight:700; }}
[data-testid="stMetricValue"] {{ color:#FFFFFF !important; font-weight:800; font-size:clamp(1.1rem, 1.7vw, 1.6rem) !important; }}
[data-testid="stVerticalBlockBorderWrapper"] {{ background: linear-gradient(180deg, rgba(27,45,94,.92) 0%, rgba(17,30,66,.92) 100%);
  border: 1px solid #2E4A8F !important; border-radius: 10px !important; box-shadow: 0 4px 16px rgba(0,0,0,.28); }}
[data-testid="stExpander"] details {{ background:{PANEL}; border:1px solid #2A4080 !important; border-radius:10px; }}
.note {{ background:rgba(34,199,255,.08); border-left:4px solid {CYAN}; padding:8px 12px; border-radius:6px; color:{TEXT}; font-size:.85rem; }}
.foot {{ color:{MUTED}; font-size:.76rem; text-align:center; margin-top:18px; }}
/* horizontal choices read as browser-style tabs, as in the ARGUS dashboard */
.block-container div[role="radiogroup"] {{ gap:4px !important; border-bottom:2px solid #2F6BFF; padding:0 6px; flex-wrap:wrap; }}
.block-container div[role="radiogroup"] > label {{ margin:0 !important; padding:8px 18px 7px !important; background:#101C40;
  border:1px solid #2A4080; border-bottom:none; border-radius:12px 12px 0 0; justify-content:center; cursor:pointer; }}
.block-container div[role="radiogroup"] > label:hover {{ background:#1B2D5E; }}
.block-container div[role="radiogroup"] > label > div:first-child {{ display:none; }}
.block-container div[role="radiogroup"] > label p {{ font-weight:600; color:{MUTED}; font-size:.9rem; white-space:nowrap; }}
.block-container div[role="radiogroup"] > label:has(input:checked) {{ background:linear-gradient(180deg,#2F6BFF 0%,#1D3A9C 100%); border-color:#2F6BFF; }}
.block-container div[role="radiogroup"] > label:has(input:checked) p {{ color:#fff; }}
.login-card {{ max-width:460px; margin:0 auto 10px; text-align:center; }}
</style>
"""

# charts: navy panels, gold titles, the ARGUS colour order
_t = go.layout.Template(pio.templates["plotly_dark"])
_t.layout.update(paper_bgcolor=PANEL, plot_bgcolor=PANEL, colorway=PALETTE, font=dict(family=FONT, color=TEXT, size=12),
                 title=dict(font=dict(color=GOLD_T, size=15)), legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color=MUTED)),
                 xaxis=dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID), yaxis=dict(gridcolor=GRID, zerolinecolor=GRID,
                 linecolor=GRID), hoverlabel=dict(bgcolor=PANEL_2, font=dict(color=TEXT)))
pio.templates["navy"] = _t
pio.templates.default = "navy"
TEMPLATE = "navy"

_EMOJI = re.compile(r"^[^\w(]+\s*")


def apply():
    """Put the shared CSS on the page (call once, after set_page_config)."""
    st.markdown(CSS, unsafe_allow_html=True)


def hero(head: str, sub: str = "", badge: str = BADGE):
    """Page header panel with a gold title, in place of st.title. A leading emoji is dropped, as in the ARGUS dashboard."""
    head = _EMOJI.sub("", head)
    st.markdown(f'<div class="hero"><div><h1>{head}</h1>' + (f'<div class="sub">{sub}</div>' if sub else "")
                + f'</div><span class="badge">{badge}</span></div>', unsafe_allow_html=True)


def foot():
    st.markdown(f'<div class="foot">{APP} · fictional bank · demo only · leads, never verdicts</div>', unsafe_allow_html=True)
