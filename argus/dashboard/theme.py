"""Colours and shared look for the ARGUS dashboard (deep navy panels, vivid accents)."""

BG = "#0B1530"
PANEL = "#14224A"
PANEL_2 = "#1B2D5E"
GRID = "rgba(160,180,230,0.14)"
TEXT = "#EAF0FF"
GOLD_T = "#F5C451"   # every chart and panel title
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
/* ---- Phase 11: fit to screen, header, KPI band, panels for Streamlit 1.40+, hotspot column ---- */
.block-container {{ max-width: 100% !important; padding-left: 1.1rem !important; padding-right: 1.1rem !important; padding-top: 2.6rem !important; }}
.hdr-t {{ font-size: clamp(1.05rem, 1.55vw, 1.6rem) !important; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 1.25 !important; }}
.hdr-s {{ font-size: .76rem !important; line-height: 1.35; white-space: normal; overflow: visible; }}
.kb {{ align-items: stretch; }}
.kb-i {{ display: flex; flex-direction: column; justify-content: flex-start; min-width: 0; }}
.kb-l {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: clamp(.72rem, .95vw, 1rem) !important; line-height: 1.3; }}
.kb-v {{ white-space: nowrap; font-size: clamp(1.15rem, 2.05vw, 2.1rem) !important; line-height: 1.2; margin-top: 6px; }}
.kb-u {{ font-size: .5em; font-weight: 700; color: {MUTED}; margin-left: 4px; }}
.kb-s {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
[class*="st-key-pnl"] {{ background: linear-gradient(180deg, rgba(27,45,94,.92) 0%, rgba(17,30,66,.92) 100%) !important;
  border: 1px solid #2E4A8F !important; border-radius: 10px !important; box-shadow: 0 4px 16px rgba(0,0,0,.28); padding: 8px 10px !important; }}
.st-key-hdr {{ background: linear-gradient(180deg, rgba(27,45,94,.92) 0%, rgba(17,30,66,.92) 100%) !important;
  border: 1px solid #2E4A8F !important; border-radius: 10px !important; padding: 8px 12px !important; }}
/* the right-hand column takes the height of the dashboard column; the 10 cards share it equally */
.stHorizontalBlock:has(.st-key-hscol), [data-testid="stHorizontalBlock"]:has(.st-key-hscol) {{ align-items: stretch !important; }}
.stColumn:has(.st-key-hscol), [data-testid="stColumn"]:has(.st-key-hscol), [data-testid="column"]:has(.st-key-hscol) {{ position: relative; align-self: stretch; }}
.st-key-hscol {{ position: absolute !important; inset: 0; display: flex !important; flex-direction: column; overflow-y: auto; overflow-x: hidden; gap: 4px !important; }}
.st-key-hscol > div:has(.hs-list) {{ flex: 1 1 0 !important; min-height: 0; }}
.st-key-hscol > div:has(.hs-list) *:has(.hs-list) {{ height: 100%; }}
.st-key-hscol .stSelectbox {{ margin-top: 2px; }}
.st-key-hscol .hs-head {{ margin-bottom: 8px !important; line-height: 1.3; }}
/* the Records / Complaints / Amount switch sits in a narrow panel: smaller tabs so all three fit */
.st-key-pnl_r1b div[role="radiogroup"] {{ flex-wrap: wrap !important; overflow-x: visible !important; }}
.st-key-pnl_r1b div[role="radiogroup"] > label {{ padding: 6px 10px 5px !important; min-width: 0 !important; flex: 1 1 auto; }}
.st-key-pnl_r1b div[role="radiogroup"] > label p {{ font-size: .82rem !important; }}
.hs-list {{ height: 100%; display: flex; flex-direction: column; gap: 6px; }}
.hs-c2 {{ flex: 1 1 0; min-height: 58px; display: flex !important; align-items: center; gap: 8px; margin-bottom: 0 !important; padding: 4px 8px !important; overflow: hidden; }}
.hs-sk {{ flex: 0 0 44%; height: 100%; display: flex; align-items: center; justify-content: center; min-height: 0; }}
.hs-sk svg {{ width: 100%; height: 100%; max-height: 100%; }}
.hs-tx {{ flex: 1 1 auto; min-width: 0; }}
.hs-c2 .hs-name {{ font-size: .86rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.hs-c2 .hs-val {{ font-size: .82rem; }}
.hs-c2 .hs-meta {{ font-size: .7rem; }}
.hs-c2 .hs-rank {{ width: 22px; height: 22px; font-size: .78rem; }}
@media (max-width: 900px) {{ .st-key-hscol {{ position: static !important; }} .hs-c2 {{ min-height: 110px; }} }}
</style>
"""


def band_colour(pct):
    """Intensity colour: under 40% green, 40 to 80% yellow, over 80% red."""
    if pct is None or pct != pct:
        return "#3A4C86"
    return GREEN if pct < 40 else (YELLOW if pct <= 80 else RED)
