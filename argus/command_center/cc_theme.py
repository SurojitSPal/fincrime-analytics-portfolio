"""Colours, icons and the dark glass look of the ARGUS Command Center."""
from __future__ import annotations

BG = "#060B12"
TEXT = "#E6EEF2"
MUTED = "#8396A3"
LINE = "rgba(120,200,190,.13)"
TEAL = "#1FD1A5"
TEAL_2 = "#14B8A6"
RED = "#F0484F"
AMBER = "#F5A524"
GREEN = "#22C58B"
BLUE = "#3B8CF6"
VIOLET = "#A26BFA"
ORANGE = "#F7863A"
# the ARGUS dashboard's one risk colour set (red, amber, grey), so High/Medium/Low match Tier 1 to 3 there
BAND = {"High": "#FF4D4D", "Medium": "#FFC83D", "Low": "#8C9AC0"}
KPI_COLOURS = {"alerts": GREEN, "high": ORANGE, "str": BLUE, "txns": TEAL, "score": VIOLET}
MAP_SCALE = [[0, "#173A46"], [0.2, "#145A5C"], [0.45, "#11897A"], [0.7, "#1FD1A5"], [0.86, "#F5A524"], [1, "#F0484F"]]
FONT = "Inter, 'Segoe UI', Roboto, Arial, sans-serif"

# Simple line icons drawn for this page (24x24, stroke = currentColor)
_I = '<svg viewBox="0 0 24 24" width="{s}" height="{s}" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{p}</svg>'
ICON_PATHS = {
    "shield": '<path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z"/><path d="M9 12l2 2 4-4"/>',
    "alert": '<path d="M12 4l9 16H3z"/><path d="M12 10v4"/><circle cx="12" cy="17" r=".6" fill="currentColor"/>',
    "file": '<path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4"/><path d="M9.5 12h6M9.5 15.5h6"/>',
    "card": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18M7 15h4"/>',
    "pulse": '<path d="M3 12h4l2-5 4 10 2-5h6"/>',
    "map": '<path d="M9 4l6 2 6-2v14l-6 2-6-2-6 2V6z"/><path d="M9 4v14M15 6v14"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>',
    "eye": '<path d="M2 12s3.6-6 10-6 10 6 10 6-3.6 6-10 6S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "check": '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
    "user": '<circle cx="12" cy="8" r="3.5"/><path d="M5 20c1.2-3.6 4-5 7-5s5.8 1.4 7 5"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>',
}


def icon(name: str, size: int = 18) -> str:
    return _I.format(s=size, p=ICON_PATHS[name])


LOGO = """<svg viewBox="0 0 40 40" width="34" height="34"><defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#1FD1A5"/><stop offset="1" stop-color="#3B8CF6"/></linearGradient></defs>
<path d="M20 2l16 9v18l-16 9-16-9V11z" fill="none" stroke="url(#lg)" stroke-width="2.4"/>
<path d="M9 20s4.5-7 11-7 11 7 11 7-4.5 7-11 7S9 20 9 20z" fill="none" stroke="url(#lg)" stroke-width="2"/>
<circle cx="20" cy="20" r="3.6" fill="url(#lg)"/></svg>"""

CUBE = """<svg viewBox="0 0 120 120" width="104" height="104"><defs><radialGradient id="cg" cx=".5" cy=".5" r=".5">
<stop offset="0" stop-color="#1FD1A5" stop-opacity=".35"/><stop offset="1" stop-color="#1FD1A5" stop-opacity="0"/></radialGradient></defs>
<circle cx="60" cy="60" r="58" fill="url(#cg)"/><circle cx="60" cy="60" r="46" fill="none" stroke="#1FD1A5" stroke-opacity=".35" stroke-dasharray="3 5"/>
<circle cx="60" cy="60" r="36" fill="none" stroke="#1FD1A5" stroke-opacity=".25"/>
<path d="M60 34l22 12v26L60 84 38 72V46z" fill="rgba(31,209,165,.12)" stroke="#1FD1A5" stroke-width="2"/>
<path d="M38 46l22 12 22-12M60 58v26" fill="none" stroke="#1FD1A5" stroke-width="2"/>
<path d="M49 40l22 12M71 40L49 52" stroke="#1FD1A5" stroke-opacity=".35"/></svg>"""

# Page-wide rules: only for the Command Center's own app (cc_app.py), never inside the Argus dashboard.
GLOBAL_CSS = f"""
<style>
.stApp {{ background: radial-gradient(1100px 520px at 18% -8%, rgba(20,184,166,.12) 0%, rgba(6,11,18,0) 60%),
  radial-gradient(900px 500px at 95% 110%, rgba(59,140,246,.08) 0%, rgba(6,11,18,0) 60%), {BG}; color:{TEXT}; }}
html, body, .stApp, .stApp p, .stApp span, .stApp div, .stApp label {{ font-family:{FONT}; }}
header[data-testid="stHeader"] {{ background: transparent; height: 2.2rem; }}
[data-testid="stToolbar"] {{ opacity: .35; }}
.block-container {{ max-width: 100% !important; padding: 1.6rem 1.3rem 1.2rem 1.3rem !important; }}
[data-testid="stSidebar"] {{ background: linear-gradient(180deg,#08121A 0%,#060B12 100%); border-right: 1px solid {LINE}; }}
[data-testid="stSidebarContent"] {{ padding-top: .6rem; }}
div[data-testid="stVerticalBlock"] {{ gap: .7rem; }}
.stTextInput input, .stSelectbox div[data-baseweb="select"] > div {{ background: rgba(18,31,41,.85) !important; border-color: {LINE} !important; border-radius:10px !important; }}
/* sidebar add-on list */
.sb-h {{ color:{MUTED}; font-size:12px; letter-spacing:1px; text-transform:uppercase; margin:12px 0 4px 4px; }}
.sb-i {{ display:flex; align-items:center; gap:8px; color:{TEXT}; font-size:15px; padding:6px 4px 0; }}
.sb-i .d {{ width:7px; height:7px; border-radius:50%; background:#3A4A55; flex:none; }}
.sb-i .d.on {{ background:{TEAL}; box-shadow:0 0 6px {TEAL}; }}
.sb-card {{ border:1px solid {LINE}; border-radius:12px; padding:10px 12px; margin-top:14px; background:rgba(255,255,255,.02); }}
.sb-card .t {{ color:{TEAL}; font-weight:600; font-size:14px; }} .sb-card .x {{ color:{MUTED}; font-size:13px; margin-top:4px; line-height:1.35; }}
[data-testid="stSidebar"] .stButton button, [data-testid="stSidebar"] .stLinkButton a {{ padding: 0 .45rem; min-height: 1.9rem; font-size: 13px; white-space: nowrap; }}
[data-testid="stSidebar"] .stButton button p, [data-testid="stSidebar"] .stLinkButton a p {{ font-size: 13px; white-space: nowrap; }}
.brand {{ display:flex; align-items:center; gap:10px; margin:2px 0 14px 2px; }}
.brand .bt {{ color:#fff; font-weight:700; font-size:1.3rem; letter-spacing:1.5px; }}
.brand .bs {{ color:{MUTED}; font-size:12px; letter-spacing:.3px; margin-top:-2px; }}
</style>
"""

# Panel rules: every class is Command Center's own (cc..., ph..., etc.) and panels are st.container(key="ccp_..."),
# so this can also be added inside the Argus dashboard without restyling the dashboard's own panels.
PANEL_CSS = f"""
<style>
[class*="st-key-ccp_"] {{ background: linear-gradient(180deg, rgba(18,31,41,.82) 0%, rgba(10,18,26,.84) 100%);
  border: 1px solid {LINE}; border-radius: 14px; padding: 16px 18px 14px !important; overflow: hidden;
  box-shadow: 0 10px 30px rgba(0,0,0,.35), inset 0 1px 0 rgba(255,255,255,.03); backdrop-filter: blur(10px); gap: .5rem !important; }}
[class*="st-key-ccp_"] [data-testid="stMarkdownContainer"] {{ font-size: 15px; }}
[class*="st-key-ccp_"] [data-testid="stMarkdownContainer"] p {{ margin: 0; }}
/* keep the dashboard's big page-tab style off the small switches inside these panels */
[class*="st-key-ccp_"] div[role="radiogroup"] {{ border-bottom: none !important; gap: 4px !important; flex-wrap: wrap !important; padding: 0 !important; }}
[class*="st-key-ccp_"] div[role="radiogroup"] > label {{ min-width: 0 !important; padding: 4px 12px !important; border-radius: 8px !important;
  border: 1px solid {LINE} !important; background: transparent !important; margin: 0 !important; }}
[class*="st-key-ccp_"] div[role="radiogroup"] > label p {{ font-size: 14px !important; }}
[class*="st-key-ccp_"] div[role="radiogroup"] > label:has(input:checked) {{ background: rgba(31,209,165,.14) !important; border-color: rgba(31,209,165,.5) !important; }}
.ph {{ display:flex; flex-wrap:wrap; align-items:baseline; justify-content:space-between; column-gap:10px; row-gap:1px; margin:0 0 6px 0; }}
.ph-t {{ color:{TEXT}; font-weight:600; font-size:17px !important; display:flex; align-items:center; gap:8px; white-space:nowrap; }}
.ph-t svg {{ color:{TEAL}; opacity:.9; }}
.ph-r {{ margin-left:auto; display:flex; align-items:center; gap:6px; }}
.ph-a a {{ color:{TEAL} !important; font-size:13px !important; text-decoration:none; font-weight:500; white-space:nowrap; }}
.ph-a a:hover {{ text-decoration:underline; }}
.ph-off {{ color:{MUTED}; font-size:13px !important; white-space:nowrap; opacity:.75; }}
.live {{ color:{TEAL}; font-size:13px !important; display:inline-flex; align-items:center; gap:5px; white-space:nowrap; }}
.live:before {{ content:""; width:7px; height:7px; border-radius:50%; background:{TEAL}; animation: ccpulse 1.6s infinite; }}
@keyframes ccpulse {{ 0% {{ box-shadow:0 0 0 0 rgba(31,209,165,.55); }} 70% {{ box-shadow:0 0 0 7px rgba(31,209,165,0); }} 100% {{ box-shadow:0 0 0 0 rgba(31,209,165,0); }} }}
.hd-t {{ color:#fff; font-weight:700; font-size:28px; letter-spacing:.2px; line-height:1.2; }}
.hd-s {{ color:{MUTED}; font-size:14px !important; margin-top:3px; line-height:1.45; }}
/* KPI tiles */
.cck {{ display:flex; justify-content:space-between; align-items:flex-end; gap:8px; min-height:112px; }}
.cck > div:first-child {{ min-width:0; }}
.cck .kt {{ display:flex; align-items:center; gap:8px; color:#C9D6DD; font-size:14px !important; font-weight:500; line-height:1.25; }}
.cck .ki {{ width:32px; height:32px; border-radius:8px; display:inline-flex; align-items:center; justify-content:center; flex:none;
  background:rgba(255,255,255,.04); border:1px solid {LINE}; color:var(--c); }}
.cck .kv {{ color:#fff; font-weight:700; font-size:32px !important; line-height:1.1; margin:10px 0 6px; white-space:nowrap; }}
.cck .kd {{ font-size:13px !important; color:{MUTED}; white-space:nowrap; }}
.cck .up {{ color:{GREEN}; font-weight:600; }} .cck .dn {{ color:{RED}; font-weight:600; }}
.cck .ka {{ font-size:13px !important; margin-top:4px; }}
.cck .ka a {{ color:{TEAL} !important; text-decoration:none; }}
.cck svg.sp {{ max-width:100%; }}
/* tables: fixed font and padding so the last column never runs past the card */
table.tb {{ width:100% !important; border-collapse:collapse !important; display:table !important; table-layout:auto; margin:0 !important; border:none !important; }}
table.tb th, table.tb td {{ font-size:14px !important; padding:8px 8px !important; border:none !important;
  border-bottom:1px solid rgba(120,200,190,.07) !important; white-space:nowrap; text-align:left; background:transparent !important; }}
table.tb th {{ color:{MUTED} !important; font-weight:500 !important; border-bottom:1px solid {LINE} !important; font-size:14px !important; }}
table.tb td {{ color:{TEXT}; }}
table.tb td.r, table.tb th.r {{ text-align:right; }}
table.tb td.w {{ max-width:190px; overflow:hidden; text-overflow:ellipsis; }}
table.tb .m {{ color:{MUTED}; }}
table.tb tr:hover td {{ background:rgba(31,209,165,.04) !important; }}
.tri {{ color:{RED}; margin-right:5px; vertical-align:-2px; }}
.pill {{ display:inline-block; padding:2px 9px; border-radius:6px; font-size:13px !important; font-weight:600; }}
.pill.High {{ background:rgba(240,72,79,.16); color:#FF6B71; }}
.pill.Medium {{ background:rgba(245,165,36,.16); color:#F7B548; }}
.pill.Low {{ background:rgba(34,197,139,.14); color:#3DDC9F; }}
.dotsc {{ display:inline-flex; align-items:center; gap:5px; font-weight:600; }}
.dotsc:before {{ content:""; width:9px; height:9px; border-radius:50%; background:var(--c); box-shadow:0 0 6px var(--c); }}
/* legend beside donuts: one line per item */
.lg {{ display:flex; flex-direction:column; justify-content:center; gap:12px; height:100%; min-height:150px; }}
.lg .row {{ display:grid; grid-template-columns: auto 1fr; align-items:center; column-gap:10px; color:{TEXT}; font-size:15px !important; white-space:nowrap; }}
.lg .nm {{ display:flex; align-items:center; overflow:hidden; text-overflow:ellipsis; }}
.lg .sw {{ width:12px; height:12px; border-radius:2px; display:inline-block; margin-right:6px; background:var(--c); flex:none; }}
.lg .n {{ color:{TEXT}; font-weight:600; text-align:right; }} .lg .p {{ color:{MUTED}; font-weight:400; margin-left:4px; font-size:13px !important; }}
/* name + glowing bar + value rows */
.ty {{ display:grid; grid-template-columns: minmax(0,1.5fr) minmax(0,1fr) 48px 104px; align-items:center; gap:12px; padding:9px 0; font-size:15px !important;
  border-bottom:1px solid rgba(120,200,190,.06); }}
.ty .nm {{ color:{TEXT}; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.ty .bar {{ height:7px; border-radius:4px; background:rgba(255,255,255,.06); overflow:hidden; }}
.ty .bar i {{ display:block; height:100%; border-radius:4px; background:var(--c); box-shadow:0 0 8px var(--c); }}
.ty .sc {{ color:#fff; font-weight:600; text-align:right; white-space:nowrap; }} .ty .lv {{ color:var(--c); text-align:right; font-size:13px !important; white-space:nowrap; }}
/* compliance / completeness bars */
.cb {{ display:grid; grid-template-columns: 34px minmax(0,1fr) auto auto; align-items:center; gap:12px; padding:9px 0; }}
.cb .ic {{ width:32px; height:32px; border-radius:8px; border:1px solid {LINE}; display:flex; align-items:center; justify-content:center; color:{MUTED}; }}
.cb .nm {{ color:{TEXT}; font-size:15px !important; margin-bottom:7px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.cb .bar {{ height:6px; border-radius:4px; background:rgba(255,255,255,.07); overflow:hidden; }}
.cb .bar i {{ display:block; height:100%; background:linear-gradient(90deg,{TEAL_2},{TEAL}); box-shadow:0 0 8px rgba(31,209,165,.6); }}
.cb .v {{ color:#fff; font-weight:600; font-size:15px !important; }} .cb .d {{ color:{GREEN}; font-size:13px !important; white-space:nowrap; }}
/* AI card */
.ai {{ border:1px solid rgba(31,209,165,.22); border-radius:12px; padding:14px 16px; background:linear-gradient(135deg,rgba(31,209,165,.08),rgba(31,209,165,.01));
  display:grid; grid-template-columns: minmax(0,1fr) 104px; gap:10px; align-items:center; }}
.ai svg {{ width:104px; height:104px; }}
.ai .tt {{ color:{TEAL}; font-weight:600; font-size:16px !important; }}
.ai .tx {{ color:#C9D6DD; font-size:15px !important; margin:6px 0 10px; line-height:1.45; }}
.ai .cs {{ color:{MUTED}; font-size:14px !important; display:flex; justify-content:space-between; }}
.ai .bar {{ height:7px; border-radius:4px; background:rgba(255,255,255,.07); margin-top:4px; overflow:hidden; }}
.ai .bar i {{ display:block; height:100%; background:linear-gradient(90deg,{TEAL_2},{TEAL}); box-shadow:0 0 10px rgba(31,209,165,.7); }}
.rs {{ margin:8px 0 2px; }}
.rs .r {{ display:grid; grid-template-columns: 48px max-content minmax(0,1fr); column-gap:10px; align-items:baseline; padding:5px 0; font-size:15px !important; color:#E6EEF2; }}
.rs .r b {{ color:{TEAL}; font-weight:600; text-align:right; }}
.rs .r .why {{ color:{MUTED}; line-height:1.35; }}
.rs .r.one {{ grid-template-columns: 18px minmax(0,1fr); }}
.rs .sum {{ color:{MUTED}; font-size:14px !important; margin-top:6px; border-top:1px dashed {LINE}; padding-top:6px; line-height:1.45; }}
.th {{ color:{MUTED}; font-size:14px !important; }} .th b {{ color:#fff; font-size:24px !important; font-weight:700; margin-right:8px; }}
.th .up {{ color:{GREEN}; font-weight:600; }} .th .dn {{ color:{RED}; font-weight:600; }}
/* search results under the header */
.sr-h {{ color:{TEXT}; font-size:16px !important; font-weight:600; }} .sr-h span {{ color:{MUTED}; font-weight:400; }}
.sr-none {{ color:{AMBER}; font-size:15px !important; padding:4px 0; }}
.sr-hint {{ color:{MUTED}; font-size:13px !important; margin-top:-4px; }}
mark.hit {{ background:rgba(31,209,165,.25); color:#fff; border-radius:3px; padding:0 2px; }}
.ccfoot {{ color:{MUTED}; font-size:13px !important; text-align:center; margin-top:6px; opacity:.85; }}
.file-badge {{ display:inline-block; font-size:13px !important; color:{TEAL}; border:1px solid rgba(31,209,165,.4); border-radius:12px; padding:2px 10px; margin-left:8px; vertical-align:middle; }}
</style>
"""

CSS = GLOBAL_CSS + PANEL_CSS
