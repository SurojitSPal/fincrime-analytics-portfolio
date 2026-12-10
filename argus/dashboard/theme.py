"""Colours and shared look for the ARGUS dashboard (deep navy panels, vivid accents)."""

BG = "#0B1530"
PANEL = "#14224A"
PANEL_2 = "#1B2D5E"
GRID = "rgba(160,180,230,0.14)"
TEXT = "#EAF0FF"
MUTED = "#9FB1DD"

CYAN, CORAL, GOLD, MINT, VIOLET, ORANGE, TEAL, PINK, BLUE, LIME = (
    "#22C7FF", "#FF6B7A", "#FFC83D", "#4FE3A1", "#A98BFF", "#FF9A3C", "#2EE6D6", "#F472B6", "#5B8CFF", "#B6F23C")
GREEN, YELLOW, RED = "#2ECC71", "#FFC83D", "#FF4D4D"   # intensity bands: <40%, 40-80%, >80%
PALETTE = [CYAN, CORAL, GOLD, MINT, VIOLET, ORANGE, TEAL, PINK, BLUE, LIME]
# one colour per Kpi card, so the top row reads as a rainbow strip
KPI_COLOURS = [CYAN, CORAL, GOLD, MINT, VIOLET, ORANGE]
# continuous scales (light-to-vivid) for the map and heatmap
SCALE_MAP = [[0, "#2B4A9F"], [0.25, "#2F6BFF"], [0.5, "#22C7FF"], [0.75, "#FFC83D"], [1, "#FF4D6D"]]
SCALE_HEAT = [[0, "#14224A"], [0.2, "#2D4BA0"], [0.45, "#7C4DFF"], [0.7, "#FF6BAE"], [1, "#FFC83D"]]

FONT = "Segoe UI, Inter, Arial, sans-serif"

CSS = f"""
<style>
.stApp {{ background: radial-gradient(1200px 600px at 10% -10%, #1B2D6E 0%, {BG} 55%); }}
.block-container {{ padding-top: 2.8rem; padding-bottom: 2rem; max-width: 1500px; }}
h1,h2,h3,h4,p,span,label,div {{ font-family: {FONT}; }}
[data-testid="stSidebar"] {{ background: #0E1A3C; border-right: 1px solid #243569; }}
.hero {{ display:flex; align-items:center; justify-content:space-between; padding:calc(10px * var(--k,1)) 20px; margin-bottom:8px;
  border-radius:16px; background: linear-gradient(100deg,#1D3A9C 0%,#6D3FD8 55%,#E4488E 100%); box-shadow:0 8px 28px rgba(0,0,0,.35); }}
.hero h1 {{ margin:0; font-size:calc(1.7rem * var(--k,1)); color:#fff; letter-spacing:.5px; }}
.hero .sub {{ color:#E7ECFF; font-size:.9rem; opacity:.92; }}
.badge {{ background:rgba(255,255,255,.18); color:#fff; padding:5px 12px; border-radius:20px; font-size:.78rem; font-weight:600; }}
.kpi {{ border-radius:14px; padding:10px 14px 8px; background:{PANEL}; border:1px solid #2A4080; position:relative; overflow:hidden; min-height:calc(104px * var(--k,1)); }}
.kpi:before {{ content:""; position:absolute; left:0; top:0; bottom:0; width:6px; background:var(--c); }}
.kpi .v {{ font-size:calc(1.6rem * var(--k,1)); font-weight:800; color:var(--c); line-height:1.1; margin-top:2px; }}
.kpi .l {{ font-size:.78rem; color:{MUTED}; text-transform:uppercase; letter-spacing:.8px; font-weight:600; }}
.kpi .s {{ font-size:.74rem; color:{MUTED}; margin-top:3px; }}
.card-title {{ color:{TEXT}; font-weight:700; font-size:.98rem; margin:2px 0 -6px 4px; }}
.chip {{ display:inline-block; margin:2px 6px 2px 0; padding:3px 10px; border-radius:14px; font-size:.76rem; font-weight:600; }}
.chip.ok {{ background:rgba(79,227,161,.16); color:#4FE3A1; }}
.chip.warn {{ background:rgba(255,200,61,.16); color:#FFC83D; }}
.chip.bad {{ background:rgba(255,107,122,.16); color:#FF6B7A; }}
.note {{ background:rgba(34,199,255,.08); border-left:4px solid #22C7FF; padding:8px 12px; border-radius:6px; color:{TEXT}; font-size:.85rem; }}
@media (max-width:1400px) {{ .kpi .v {{ font-size:1.45rem; }} .kpi .l {{ font-size:.68rem; }} .hero h1 {{ font-size:1.3rem; }} .block-container {{ padding-left:1rem; padding-right:1rem; }} }}
.foot {{ color:{MUTED}; font-size:.76rem; text-align:center; margin-top:18px; }}
[data-testid="stMetric"] {{ background:{PANEL}; border-radius:12px; padding:8px 12px; }}
</style>
"""


def band_colour(pct):
    """Intensity colour: under 40% green, 40 to 80% yellow, over 80% red."""
    if pct is None or pct != pct:
        return "#3A4C86"
    return GREEN if pct < 40 else (YELLOW if pct <= 80 else RED)
