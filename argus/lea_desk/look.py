"""The LEA requests desk look: the same deep navy panels, gold titles and bright accents as the rest of ARGUS.

Self-contained (no import from other Argus folders), so the desk keeps its look wherever it runs. Text is never smaller
than 14 px; the page scrolls rather than squeezing.
"""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

APP = "ARGUS LEA requests desk"
BANNER = ("FICTIONAL, FOR DEMONSTRATION: made-up police mails, made-up accounts at a made-up \"Demo Bank\". "
          "Not connected to any mailbox, bank system or police portal. Nothing is ever sent.")

BG, PANEL, PANEL_2 = "#0B1530", "#14224A", "#1B2D5E"
TEXT, MUTED, GOLD_T = "#EAF0FF", "#B4C3E6", "#F5C451"
GRID = "rgba(160,180,230,0.14)"
CYAN, CORAL, GOLD, MINT, VIOLET, ORANGE, TEAL, PINK, BLUE, RED = (
    "#22C7FF", "#FF6B7A", "#FFC83D", "#4FE3A1", "#A98BFF", "#FF9A3C", "#2EE6D6", "#F472B6", "#5B8CFF", "#FF4D4D")
ACTION_COLOUR = {"Debit freeze": CYAN, "Mark lien": GOLD, "Unmark lien": MINT, "Unfreeze": VIOLET, "Not stated": CORAL}
FONT = "Segoe UI, Inter, Arial, sans-serif"

CSS = f"""
<style>
html {{ font-size: 16px; }}
.stApp {{ background: linear-gradient(160deg, #0A1430 0%, #0E1E4A 45%, #0A1430 100%) !important; }}
.block-container {{ max-width: 100% !important; padding: 2.4rem 1.2rem 2rem !important; }}
h1,h2,h3,h4,h5,p,span,label,div,li {{ font-family: {FONT}; }}
h2,h3,h4,h5 {{ color: {GOLD_T} !important; }}
p, li, label, .stMarkdown {{ font-size: 1rem; }}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{ font-size: .9rem !important; color: {MUTED} !important; }}
[data-testid="stSidebar"] {{ background: #0E1A3C; border-right: 1px solid #243569; }}
[data-testid="stSidebar"] h2, [data-testid="stSidebar"] h3 {{ color: {GOLD_T} !important; }}
.fict {{ background: repeating-linear-gradient(135deg, rgba(255,200,61,.16) 0 14px, rgba(255,200,61,.07) 14px 28px);
  border: 1px solid {GOLD}; color: #FFF3CF; padding: 9px 14px; border-radius: 10px; font-weight: 600; font-size: .95rem;
  margin-bottom: 10px; }}
.hero {{ display:flex; align-items:center; justify-content:space-between; gap:12px; padding:12px 20px; margin-bottom:10px;
  border-radius:12px; background: linear-gradient(180deg,#1B2D5E 0%,#111E42 100%); border:1px solid #2E4A8F;
  box-shadow:0 4px 16px rgba(0,0,0,.28); flex-wrap: wrap; }}
.hero h1 {{ margin:0; padding:0; font-size:clamp(1.3rem, 1.8vw, 1.8rem); color:{GOLD_T} !important; letter-spacing:.4px; }}
.hero .sub {{ color:{MUTED}; font-size:.95rem; margin-top:2px; }}
.badge {{ background:rgba(255,255,255,.12); color:#fff; padding:6px 13px; border-radius:20px; font-size:.9rem; font-weight:600;
  white-space:nowrap; }}
.bell {{ background: rgba(34,199,255,.12); border:1px solid {CYAN}; border-radius:10px; padding:10px 14px; color:{TEXT};
  font-size:1rem; margin-bottom:8px; }}
.bell b {{ color:{CYAN}; }}
[data-testid="stMetric"] {{ background: linear-gradient(180deg,#1B2D5E 0%,#111E42 100%); border:1px solid #2E4A8F; border-radius:10px;
  padding:10px 14px; box-shadow:0 4px 16px rgba(0,0,0,.28); }}
[data-testid="stMetricLabel"] p {{ color:{GOLD_T} !important; font-weight:700; font-size: .95rem !important; }}
[data-testid="stMetricValue"] {{ color:#FFFFFF !important; font-weight:800; font-size:clamp(1.3rem, 1.9vw, 1.8rem) !important; }}
[data-testid="stVerticalBlockBorderWrapper"] {{ background: linear-gradient(180deg, rgba(27,45,94,.92) 0%, rgba(17,30,66,.92) 100%);
  border: 1px solid #2E4A8F !important; border-radius: 10px !important; }}
[data-testid="stExpander"] details {{ background:{PANEL}; border:1px solid #2A4080 !important; border-radius:10px; }}
.chk {{ padding:8px 12px; border-radius:8px; margin:5px 0; font-size:.95rem; color:{TEXT}; }}
.chk.c {{ background: rgba(255,77,77,.14); border-left: 4px solid {RED}; }}
.chk.i {{ background: rgba(255,200,61,.11); border-left: 4px solid {GOLD}; }}
.chk.ok {{ background: rgba(79,227,161,.11); border-left: 4px solid {MINT}; }}
.mailbox {{ background:#0A1330; border:1px solid #2A4080; border-radius:8px; padding:12px 14px; white-space:pre-wrap;
  font-family: Consolas, 'Courier New', monospace; font-size:.9rem; color:#DDE6FF; max-height: 520px; overflow-y:auto; }}
.kv {{ font-size: .98rem; line-height: 1.7; }}
.kv b {{ color:{GOLD_T}; }}
.foot {{ color:{MUTED}; font-size:.9rem; text-align:center; margin-top:18px; }}
/* the tab choice reads as browser-style tabs, as in the ARGUS dashboard */
.st-key-tab div[role="radiogroup"] {{ gap:4px !important; border-bottom:2px solid #2F6BFF; padding:0 6px; flex-wrap:wrap; }}
.st-key-tab div[role="radiogroup"] > label {{ margin:0 !important; padding:9px 18px 8px !important; background:#101C40;
  border:1px solid #2A4080; border-bottom:none; border-radius:12px 12px 0 0; justify-content:center; cursor:pointer; }}
.st-key-tab div[role="radiogroup"] > label:hover {{ background:#1B2D5E; }}
.st-key-tab div[role="radiogroup"] > label > div:first-child {{ display:none; }}
.st-key-tab div[role="radiogroup"] > label p {{ font-weight:600; color:{MUTED}; font-size:1rem; white-space:nowrap; }}
.st-key-tab div[role="radiogroup"] > label:has(input:checked) {{ background:linear-gradient(180deg,#2F6BFF 0%,#1D3A9C 100%); border-color:#2F6BFF; }}
.st-key-tab div[role="radiogroup"] > label:has(input:checked) p {{ color:#fff; }}
</style>
"""

_t = go.layout.Template(pio.templates["plotly_dark"])
_t.layout.update(paper_bgcolor=PANEL, plot_bgcolor=PANEL, font=dict(family=FONT, color=TEXT, size=14),
                 title=dict(font=dict(color=GOLD_T, size=16)), legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color=TEXT, size=14)),
                 xaxis=dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, tickfont=dict(size=14)),
                 yaxis=dict(gridcolor=GRID, zerolinecolor=GRID, linecolor=GRID, tickfont=dict(size=14)),
                 hoverlabel=dict(bgcolor=PANEL_2, font=dict(color=TEXT, size=14)), margin=dict(l=20, r=20, t=50, b=30))
pio.templates["lea_navy"] = _t
TEMPLATE = "lea_navy"
