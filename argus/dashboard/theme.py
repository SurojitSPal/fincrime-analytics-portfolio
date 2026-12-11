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
/* ---- browser-style page tabs (st.radio at the top of the page) ---- */
.block-container div[role="radiogroup"] {{ gap:4px !important; border-bottom:2px solid #2F6BFF; padding:0 6px; flex-wrap:nowrap; overflow-x:auto; }}
.block-container div[role="radiogroup"] > label {{ margin:0 !important; padding:9px 22px 8px !important; background:#101C40; border:1px solid #2A4080;
  border-bottom:none; border-radius:12px 12px 0 0; min-width:170px; justify-content:center; cursor:pointer; transition:background .15s; }}
.block-container div[role="radiogroup"] > label:hover {{ background:#1B2D5E; }}
.block-container div[role="radiogroup"] > label > div:first-child {{ display:none; }}
.block-container div[role="radiogroup"] > label p {{ font-weight:600; color:{MUTED}; font-size:.92rem; white-space:nowrap; }}
.block-container div[role="radiogroup"] > label:has(input:checked) {{ background:linear-gradient(180deg,#2F6BFF 0%,#1D3A9C 100%); border-color:#2F6BFF; }}
.block-container div[role="radiogroup"] > label:has(input:checked) p {{ color:#fff; }}
/* ---- top 10 hotspot state sketches ---- */
.hs-head {{ color:{TEXT}; font-weight:800; font-size:1.02rem; margin:2px 0 0 2px; }}
.hs-sub {{ color:{MUTED}; font-size:.76rem; margin:0 0 8px 2px; }}
.hs-card {{ background:{PANEL}; border:1px solid #2A4080; border-left:5px solid var(--c,#3A4C86); border-radius:12px; padding:8px 10px 8px; margin-bottom:10px; }}
.hs-top {{ display:flex; align-items:center; gap:8px; }}
.hs-rank {{ background:var(--c); color:#0B1530; font-weight:800; border-radius:50%; width:26px; height:26px; display:inline-flex;
  align-items:center; justify-content:center; font-size:.85rem; flex:none; }}
.hs-name {{ color:{TEXT}; font-weight:700; font-size:.95rem; }}
.hs-val {{ color:var(--c); font-weight:800; font-size:.92rem; margin-top:2px; }}
.hs-meta {{ color:{MUTED}; font-size:.74rem; }}
/* ---- Phase 10: executive panel look (navy panels, gold titles, big white numbers) ---- */
.stApp {{ background: linear-gradient(160deg, #0A1430 0%, #0E1E4A 45%, #0A1430 100%) !important; }}
[data-testid="stVerticalBlockBorderWrapper"] {{ background: linear-gradient(180deg, rgba(27,45,94,.92) 0%, rgba(17,30,66,.92) 100%);
  border: 1px solid #2E4A8F !important; border-radius: 10px !important; box-shadow: 0 4px 16px rgba(0,0,0,.28); }}
.hdr-t {{ color:#FFFFFF; font-weight:800; font-size:calc(1.9rem * var(--k,1)); letter-spacing:.6px; line-height:1.15; padding-top:4px; }}
.hdr-s {{ color:{MUTED}; font-size:.8rem; margin-top:2px; }}
.kb {{ display:flex; gap:0; background: linear-gradient(180deg,#1B2D5E 0%,#111E42 100%); border:1px solid #2E4A8F; border-radius:10px;
  padding:14px 6px 12px; margin:2px 0 8px; box-shadow:0 4px 16px rgba(0,0,0,.28); }}
.kb-i {{ flex:1; text-align:center; border-right:1px solid rgba(160,180,230,.16); padding:0 6px; }}
.kb-i:last-child {{ border-right:none; }}
.kb-l {{ color:#F5C451; font-weight:700; font-size:calc(1rem * var(--k,1)); }}
.kb-v {{ color:#FFFFFF; font-weight:800; font-size:calc(2.1rem * var(--k,1)); line-height:1.2; margin-top:4px; }}
.kb-s {{ color:{MUTED}; font-size:.76rem; margin-top:2px; }}
.pt {{ color:#F5C451; font-weight:700; font-size:.92rem; margin:2px 0 6px 2px; }}
.hero {{ background: linear-gradient(180deg,#1B2D5E 0%,#111E42 100%) !important; border:1px solid #2E4A8F; box-shadow:0 4px 16px rgba(0,0,0,.28); }}
.hero h1 {{ color:#F5C451 !important; }}
.hs-head {{ color:#F5C451 !important; }}
.hs-card {{ background: linear-gradient(180deg,#1B2D5E 0%,#111E42 100%) !important; border-color:#2E4A8F !important; }}
@media (max-width:1400px) {{ .kb-v {{ font-size:1.6rem; }} .kb-l {{ font-size:.85rem; }} .hdr-t {{ font-size:1.4rem; }} }}
</style>
"""


def band_colour(pct):
    """Intensity colour: under 40% green, 40 to 80% yellow, over 80% red."""
    if pct is None or pct != pct:
        return "#3A4C86"
    return GREEN if pct < 40 else (YELLOW if pct <= 80 else RED)
