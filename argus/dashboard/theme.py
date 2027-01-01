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
GREEN, YELLOW, RED = "#2ECC71", "#FFC83D", "#FF4D4D"
# ONE risk colour set for every chart, map and table: Tier 1 red, Tier 2 amber, Tier 3 grey.
# The intensity bands (under 40%, 40 to 80%, over 80% of the busiest) use the same three colours.
RISK_T1, RISK_T2, RISK_T3 = RED, YELLOW, "#8C9AC0"
RISK = {"Tier 1": RISK_T1, "Tier 2": RISK_T2, "Tier 3": RISK_T3}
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
:is(.block-container, [data-testid="stMainBlockContainer"]) {{ padding-top: 2.8rem; padding-bottom: 2rem; max-width: 1500px; }}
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
@media (max-width:1400px) {{ .kpi .v {{ font-size:1.45rem; }} .kpi .l {{ font-size:.68rem; }} .hero h1 {{ font-size:1.3rem; }} :is(.block-container, [data-testid="stMainBlockContainer"]) {{ padding-left:1rem; padding-right:1rem; }} }}
.foot {{ color:{MUTED}; font-size:.76rem; text-align:center; margin-top:18px; }}
[data-testid="stMetric"] {{ background:{PANEL}; border-radius:12px; padding:8px 12px; }}
/* ---- browser-style page tabs (st.radio at the top of the page) ---- */
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] {{ gap:4px !important; border-bottom:2px solid #2F6BFF; padding:0 6px; flex-wrap:nowrap; overflow-x:auto; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label {{ margin:0 !important; padding:9px 22px 8px !important; background:#101C40; border:1px solid #2A4080;
  border-bottom:none; border-radius:12px 12px 0 0; min-width:170px; justify-content:center; cursor:pointer; transition:background .15s; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label:hover {{ background:#1B2D5E; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label > div:first-child {{ display:none; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label p {{ font-weight:600; color:{MUTED}; font-size:.92rem; white-space:nowrap; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label:has(input:checked) {{ background:linear-gradient(180deg,#2F6BFF 0%,#1D3A9C 100%); border-color:#2F6BFF; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label:has(input:checked) p {{ color:#fff; }}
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
:is(.block-container, [data-testid="stMainBlockContainer"]) {{ max-width: 100% !important; padding-left: 1.1rem !important; padding-right: 1.1rem !important; padding-top: 2.6rem !important; }}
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
.st-key-pnl_r1b div[role="radiogroup"] label {{ padding: 6px 10px 5px !important; min-width: 0 !important; flex: 1 1 auto; }}
.st-key-pnl_r1b div[role="radiogroup"] label p {{ font-size: .82rem !important; }}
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
/* ---- Phase 12 (30 Dec): one type scale, one tile bar, one summary strip, tidy alignment on every page ---- */
:root {{ --fs-xs: calc(.74rem * var(--kf,1)); --fs-sm: calc(.82rem * var(--kf,1)); --fs-md: calc(.92rem * var(--kf,1));
  --fs-lg: calc(1.05rem * var(--kf,1)); --fs-xl: calc(1.45rem * var(--kf,1)); --fs-kpi: clamp(1.1rem, 1.7vw, calc(1.75rem * var(--kf,1))); }}
/* page title band (hero) on every page: same height, same title and line sizes */
.hero {{ min-height: 64px; padding: 10px 18px !important; margin: 4px 0 10px !important; gap: 12px; }}
.hero h1 {{ padding: 0 !important; font-size: var(--fs-xl) !important; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.hero .sub {{ font-size: var(--fs-sm) !important; line-height: 1.4; }}
.hero .badge {{ font-size: var(--fs-xs) !important; white-space: nowrap; flex: none; }}
.hdr-t {{ font-size: clamp(1.05rem, 1.4vw, var(--fs-xl)) !important; }}
.hdr-s, .hs-sub, .kb-s, .kpi .s, .foot {{ font-size: var(--fs-xs) !important; }}
.card-title, .pt, .sec-t {{ color: {GOLD_T}; font-weight: 700; font-size: var(--fs-md) !important; line-height: 1.3; margin: 2px 0 6px 2px !important; }}
.sec-s {{ color: {MUTED}; font-size: var(--fs-sm); line-height: 1.4; margin: -4px 0 6px 2px; }}
.card-title .sub {{ font-weight: 400; color: {MUTED}; font-size: var(--fs-sm); }}
.hs-head {{ font-size: var(--fs-md) !important; }}
.note, .howto {{ font-size: var(--fs-sm) !important; line-height: 1.5; }}
.chip {{ font-size: var(--fs-xs) !important; }}
.kb-l {{ font-size: clamp(.72rem, .9vw, var(--fs-md)) !important; }}
.kb-v {{ font-size: var(--fs-kpi) !important; }}
.pill {{ font-size: var(--fs-xs); color: #C9D6FF; background: rgba(160,180,230,.14); border: 1px solid rgba(160,180,230,.3);
  border-radius: 999px; padding: 3px 10px; white-space: nowrap; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) [data-testid="stCaptionContainer"], :is(.block-container, [data-testid="stMainBlockContainer"]) .stCaption {{ font-size: var(--fs-xs) !important; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) .stMarkdown p, :is(.block-container, [data-testid="stMainBlockContainer"]) .stMarkdown li {{ font-size: var(--fs-md); line-height: 1.55; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) .stMarkdown h5 {{ font-size: var(--fs-lg); color: {GOLD_T}; margin: 10px 0 4px; }}
[data-testid="stMain"] [data-testid="stExpander"] summary p, .main [data-testid="stExpander"] summary p {{ font-size: var(--fs-md) !important; font-weight: 700; color: {GOLD_T}; }}
/* slim tile bar: the page tabs, one row, equal width, icon + name */
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] {{ gap: 4px !important; padding: 0 2px !important; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label {{ flex: 1 1 auto !important; min-width: 0 !important; padding: 6px 10px 5px !important; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label p {{ font-size: var(--fs-sm) !important; overflow: hidden; text-overflow: ellipsis; white-space: nowrap !important; }}
/* newer Streamlit (1.6x) wraps each option in its own div: let the wrappers share the row */
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] > div {{ flex: 1 1 auto; min-width: 0; display: flex; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] > div > label {{ width: 100%; }}
/* newer Streamlit (1.6x) radio markup: hide the round dot, colour the picked tab */
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label[data-testid="stRadioOption"] > div > div:first-child:not([data-testid]) {{ display: none; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label[data-selected="true"] {{ background: linear-gradient(180deg,#2F6BFF 0%,#1D3A9C 100%); border-color: #2F6BFF; }}
:is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label[data-selected="true"] p {{ color: #fff; }}
/* summary strip: the same 4 tiles, same size and place, under the tile bar on every page */
.ss {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 8px 0 10px; }}
.ss-i {{ background: linear-gradient(180deg,#1B2D5E 0%,#111E42 100%); border: 1px solid #2E4A8F; border-left: 5px solid var(--c);
  border-radius: 10px; padding: 8px 12px; min-height: max(66px, calc(78px * var(--k,1))); display: flex; flex-direction: column;
  justify-content: center; min-width: 0; box-shadow: 0 4px 16px rgba(0,0,0,.22); }}
.ss-l {{ color: {GOLD_T}; font-weight: 700; font-size: var(--fs-sm); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.ss-v {{ color: #fff; font-weight: 800; font-size: var(--fs-kpi); line-height: 1.15; white-space: nowrap; }}
.ss-v .kb-u {{ font-size: .5em; }}
/* the card grows with its three lines: a squeezed line was cut at the top or bottom */
.ss-l, .ss-v, .ss-s {{ flex: none; line-height: 1.35; }}
.ss-v {{ line-height: 1.2; }}
.ss-s {{ color: {MUTED}; font-size: var(--fs-xs); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
/* home screen: one large tile per part */
[class*="st-key-hometile_"] {{ background: linear-gradient(180deg, rgba(27,45,94,.95) 0%, rgba(17,30,66,.95) 100%) !important;
  border: 1px solid #2E4A8F !important; border-top: 4px solid var(--tc, #2F6BFF) !important; border-radius: 12px !important;
  padding: 14px 16px 12px !important; min-height: calc(190px * var(--k,1)); justify-content: space-between; box-shadow: 0 4px 16px rgba(0,0,0,.28); }}
.tl-top {{ display: flex; align-items: center; gap: 10px; }}
.tl-ic {{ font-size: calc(1.9rem * var(--kf,1)); line-height: 1; }}
.tl-n {{ color: #fff; font-weight: 800; font-size: var(--fs-lg); }}
.tl-v {{ color: var(--tc, #fff); font-weight: 800; font-size: var(--fs-kpi); line-height: 1.15; margin-top: 10px; white-space: nowrap; }}
.tl-vl {{ color: {MUTED}; font-size: var(--fs-xs); }}
.tl-d {{ color: {TEXT}; font-size: var(--fs-sm); line-height: 1.45; margin-top: 6px; min-height: 2.9em; }}
[class*="st-key-hometile_"] button p {{ font-size: var(--fs-sm) !important; font-weight: 700; }}
/* panels on one row line up: same top, same padding */
[data-testid="stHorizontalBlock"]:has([class*="st-key-pnl"]) {{ align-items: stretch !important; }}
/* panels side by side end at the same height */
[data-testid="stHorizontalBlock"]:has([class*="st-key-pnl"]) > [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {{ height: 100%; }}
[data-testid="stHorizontalBlock"]:has([class*="st-key-pnl"]) > [data-testid="stColumn"] [data-testid="stLayoutWrapper"]:has(> [class*="st-key-pnl"]) {{
  flex: 1 1 auto; display: flex; flex-direction: column; }}
[data-testid="stHorizontalBlock"]:has([class*="st-key-pnl"]) > [data-testid="stColumn"] [class*="st-key-pnl"] {{ flex: 1 1 auto; }}
/* the Records / Complaints / Amount switch stays on one line */
.st-key-pnl_r1b div[role="radiogroup"] {{ flex-wrap: nowrap !important; }}
.st-key-pnl_r1b div[role="radiogroup"] label {{ padding: 5px 6px 4px !important; }}
.st-key-pnl_r1b div[role="radiogroup"] label p {{ font-size: var(--fs-xs) !important; }}
/* hotspot cards: a smaller sketch so the state name and numbers fit on a laptop screen */
.hs-sk {{ flex: 0 0 34% !important; }}

@media (max-width: 1600px) {{ :is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label {{ padding: 5px 7px 4px !important; }}
  :is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label p {{ font-size: var(--fs-xs) !important; }} }}
@media (max-width: 1400px) {{ :root {{ --kf: .94; }} .hero .badge {{ display: none; }} }}
.st-key-pnl_r1b.st-key-pnl_r1b div[role="radiogroup"] label {{ padding: 4px 4px 3px !important; }}
@media (max-width: 1100px) {{ .ss {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  :is(.block-container, [data-testid="stMainBlockContainer"]) div[role="radiogroup"] label p {{ font-size: var(--fs-xs) !important; }} }}
/* ---- Phase 12b: home visuals (hero band, tile mini charts), shadows and hover ---- */
.hb {{ display: grid; grid-template-columns: 1fr 1.45fr 0.9fr 1.15fr; gap: 10px; margin: 0 0 10px; }}
.hb-p, .hb-side {{ background: linear-gradient(180deg,#1B2D5E 0%,#111E42 100%); border: 1px solid #2E4A8F; border-radius: 12px;
  padding: 10px 12px; min-width: 0; display: flex; flex-direction: column; box-shadow: 0 6px 20px rgba(0,0,0,.30);
  transition: transform .15s ease, box-shadow .15s ease; }}
.hb-p:hover {{ transform: translateY(-2px); box-shadow: 0 10px 26px rgba(0,0,0,.42); }}
.hb-t {{ color: {GOLD_T}; font-weight: 700; font-size: var(--fs-sm); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-bottom: 4px; }}
.hb-g {{ height: calc(118px * var(--k,1)); }}
.hb-lg {{ display: flex; justify-content: space-between; gap: 6px; flex-wrap: wrap; }}
.hb-lg .lg {{ color: {MUTED}; font-size: var(--fs-xs); display: flex; align-items: center; gap: 4px; white-space: nowrap; }}
.hb-lg .lg span {{ width: 9px; height: 9px; border-radius: 2px; display: inline-block; }}
.hb-lg .lg b {{ color: #fff; margin-left: 2px; }}
.hb-mw {{ display: flex; gap: 8px; align-items: center; flex: 1; min-height: 0; }}
.hb-m {{ flex: 0 0 52%; height: calc(150px * var(--k,1)); }}
.hb-m-big {{ height: calc(330px * var(--k,1)); flex: none; }}
.hb-ts {{ flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 5px; }}
.hb-ts .ts {{ color: {TEXT}; font-size: var(--fs-sm); display: flex; align-items: center; gap: 6px; white-space: nowrap; overflow: hidden; }}
.hb-ts .ts b {{ margin-left: auto; color: #fff; }}
.hb-ts .ts-h {{ display: flex; justify-content: space-between; align-items: flex-end; gap: 8px; color: {GOLD_T}; font-size: var(--fs-xs);
  font-weight: 700; line-height: 1.2; border-bottom: 1px solid rgba(160,180,230,.3); padding-bottom: 3px; }}
.hb-ts .ts-h span:last-child {{ text-align: right; }}
.hb-ts .ts-r {{ color: #0B1530; font-weight: 800; border-radius: 50%; width: 20px; height: 20px; display: inline-flex; align-items: center;
  justify-content: center; font-size: var(--fs-xs); flex: none; }}
.hb-note {{ color: {MUTED}; font-size: var(--fs-xs); margin-top: 2px; }}
.hb-ring {{ display: flex; justify-content: center; align-items: center; flex: 1; }}
.hb-ring svg {{ width: calc(110px * var(--k,1)); height: calc(110px * var(--k,1)); }}
.hb-ring text {{ font-size: 22px; }}
.hb-sp {{ flex: 1; min-height: calc(96px * var(--k,1)); }}
.hb-s {{ color: {MUTED}; font-size: var(--fs-xs); text-align: center; margin-top: 4px; }}
.hb-side {{ height: 100%; }}
.tl-c {{ height: calc(48px * var(--k,1)); margin-top: 8px; }}
.tl-cl {{ color: {MUTED}; font-size: var(--fs-xs); margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.mb {{ display: flex; align-items: flex-end; gap: 4px; height: 100%; }}
.mb-c {{ flex: 1 1 0; height: 100%; display: flex; flex-direction: column; justify-content: flex-end; align-items: stretch; min-width: 0; }}
.mb-lab .mb-c {{ padding-top: 0; }}
.mb-b {{ border-radius: 3px 3px 1px 1px; min-height: 3px; max-height: calc(100% - 14px); }}
.mb:not(.mb-lab) .mb-b {{ max-height: 100%; }}
.mb-l {{ color: {TEXT}; font-size: calc(.66rem * var(--kf,1)); text-align: center; line-height: 1.1; margin-bottom: 2px; white-space: nowrap; }}
.sb {{ display: flex; flex-direction: column; justify-content: center; gap: 6px; height: 100%; }}
.sb-bar {{ display: flex; gap: 2px; height: 16px; border-radius: 4px; overflow: hidden; }}
.sb-n {{ color: {TEXT}; font-size: var(--fs-xs); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.tl-c .tl-chips, .tl-chips {{ display: flex; flex-wrap: wrap; gap: 5px; align-content: flex-start; height: 100%; overflow: hidden; }}
.tl-chips span {{ background: rgba(160,180,230,.14); border: 1px solid rgba(160,180,230,.25); color: {TEXT}; border-radius: 999px;
  padding: 1px 7px; font-size: calc(.68rem * var(--kf,1)); white-space: nowrap; line-height: 1.5; }}
.tl-c:has(.tl-chips) {{ height: calc(46px * var(--k,1)); overflow: hidden; }}
.tl-ring {{ display: flex; align-items: center; gap: 10px; height: 100%; }}
.tl-ring svg {{ width: calc(48px * var(--k,1)); height: calc(48px * var(--k,1)); flex: none; }}
.tl-ring span {{ color: {MUTED}; font-size: var(--fs-xs); line-height: 1.4; }}
.hero-ic {{ margin-right: 10px; }}
/* real account IDs: warning when on, quiet note when off */
.id-warn {{ background: rgba(255,77,77,.16); border: 1px solid #FF4D4D; border-left: 5px solid #FF4D4D; color: #FFD6D6;
  border-radius: 8px; padding: 8px 10px; font-size: var(--fs-xs); line-height: 1.45; margin: -4px 0 10px; }}
.id-warn b {{ color: #FF8A8A; }}
.id-ok {{ color: {MUTED}; font-size: var(--fs-xs); margin: -6px 0 10px 2px; }}
.id-banner {{ background: rgba(255,77,77,.14); border: 1px solid #FF4D4D; color: #FFD6D6; border-radius: 8px; padding: 6px 12px;
  font-size: var(--fs-sm); font-weight: 600; margin: 6px 0 2px; }}
/* Split variants: stacked rail, big map with the top 10, slim tile rows */
.hb-m-rail {{ height: calc(250px * var(--k,1)); flex: none; }}
.hb-row2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 8px; }}
.hb-row2 > div {{ min-width: 0; display: flex; flex-direction: column; }}
.hb-row2 .hb-ring svg {{ width: calc(96px * var(--k,1)); height: calc(96px * var(--k,1)); }}
.hb-row2 .hb-sp {{ min-height: calc(90px * var(--k,1)); }}
.hb-bw {{ display: flex; gap: 10px; align-items: stretch; }}
.hb-m-xl {{ flex: 1 1 58%; height: calc(400px * var(--k,1)); }}
.hb-ts10 {{ flex: 1 1 42%; justify-content: center; gap: 6px; }}
[class*="st-key-hometile_"]:has(.tl-rv) {{ min-height: 0 !important; padding: 8px 14px !important; margin-bottom: 0; }}
.tl-rv {{ display: flex; align-items: baseline; gap: 8px; margin-top: 2px; white-space: nowrap; overflow: hidden; }}
.tl-rv .tl-v {{ margin-top: 0; font-size: var(--fs-xl); }}
.tl-rv .tl-vl {{ overflow: hidden; text-overflow: ellipsis; }}
[class*="st-key-hometile_"]:has(.tl-rv) .tl-c {{ margin-top: 0; height: calc(40px * var(--k,1)); }}
[class*="st-key-hometile_"]:has(.tl-rv) .tl-chips {{ flex-wrap: nowrap; }}
/* home tiles on one row end at the same height, buttons on one line */
[data-testid="stHorizontalBlock"]:has([class*="st-key-hometile_"]) {{ align-items: stretch !important; }}
[data-testid="stHorizontalBlock"]:has([class*="st-key-hometile_"]) > [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {{ height: 100%; }}
[data-testid="stHorizontalBlock"]:has([class*="st-key-hometile_"]) > [data-testid="stColumn"] [data-testid="stLayoutWrapper"]:has(> [class*="st-key-hometile_"]) {{
  flex: 1 1 auto; display: flex; flex-direction: column; }}
[class*="st-key-hometile_"] {{ flex: 1 1 auto; }}
[class*="st-key-hometile_"] {{ transition: transform .15s ease, box-shadow .15s ease, border-color .15s ease; }}
[class*="st-key-hometile_"]:hover {{ transform: translateY(-3px); box-shadow: 0 12px 28px rgba(0,0,0,.45) !important; border-color: var(--tc) !important; }}
[class*="st-key-pnl"] {{ transition: box-shadow .15s ease; }}
[class*="st-key-pnl"]:hover {{ box-shadow: 0 8px 24px rgba(0,0,0,.40) !important; }}
.ss-i {{ transition: transform .15s ease; }} .ss-i:hover {{ transform: translateY(-2px); }}
@media (max-width: 1400px) {{ .hb {{ grid-template-columns: 1fr 1.4fr 0.85fr; }} .hb > .hb-p:last-child {{ display: none; }} }}
@media (max-width: 1100px) {{ .hb {{ grid-template-columns: 1fr 1fr; }} }}
/* Home look and Split style switches: compact joined buttons, not page tabs (class doubled to beat the tab rules) */
.st-key-home_look.st-key-home_look div[role="radiogroup"], .st-key-home_split.st-key-home_split div[role="radiogroup"] {{
  gap: 0 !important; padding: 0 !important; border-bottom: none !important; flex-wrap: wrap !important; overflow: visible !important; justify-content: flex-end; }}
.st-key-home_look.st-key-home_look div[role="radiogroup"] > div, .st-key-home_split.st-key-home_split div[role="radiogroup"] > div {{ flex: 0 0 auto; }}
.st-key-home_look.st-key-home_look div[role="radiogroup"] label, .st-key-home_split.st-key-home_split div[role="radiogroup"] label {{
  flex: 0 0 auto !important; min-width: 0 !important; padding: 5px 9px !important; border: 1px solid #2E4A8F; border-radius: 0; margin: 0 -1px 0 0 !important; }}
.st-key-home_look, .st-key-home_split, .st-key-home_look [data-testid="stRadio"], .st-key-home_split [data-testid="stRadio"] {{ width: 100% !important; }}
.st-key-home_look div[role="radiogroup"], .st-key-home_split div[role="radiogroup"] {{ width: 100% !important; }}
.st-key-home_look.st-key-home_look div[role="radiogroup"] label p, .st-key-home_split.st-key-home_split div[role="radiogroup"] label p {{ overflow: visible !important; text-overflow: clip !important; }}
</style>
"""


def band_colour(pct):
    """Intensity colour on the risk set: under 40% grey, 40 to 80% amber, over 80% red."""
    if pct is None or pct != pct:
        return "#3A4C86"
    return RISK_T3 if pct < 40 else (RISK_T2 if pct <= 80 else RISK_T1)
