"""ARGUS Command Center: the front page of Argus, with one screen per theme.

Run with ARGUS_Command_Center.bat (or: streamlit run cc_app.py --server.port 8773).
Synthetic data only (cc_data.py, cc_extra.py). It reads no uploaded or real file and sends no data
to any add-on: each tile's link only opens the add-on in a new tab.
"""
from __future__ import annotations

from datetime import datetime

import streamlit as st

import addons as A
import cc_data as D
import cc_theme as T
import cc_tour
import cc_views as V
from ui import StUI

st.set_page_config(page_title="ARGUS | Command Center", page_icon="🛰️", layout="wide", initial_sidebar_state="expanded")
st.markdown(T.GLOBAL_CSS + T.PANEL_CSS, unsafe_allow_html=True)
st.markdown("""<style>
[data-testid="stSidebar"] div[role="radiogroup"] { gap: 2px; }
[data-testid="stSidebar"] div[role="radiogroup"] > label { padding: 8px 10px; border-radius: 10px; margin: 0; width: 100%;
  border: 1px solid transparent; cursor: pointer; }
[data-testid="stSidebar"] div[role="radiogroup"] > label > div:first-child { display: none; }
[data-testid="stSidebar"] div[role="radiogroup"] > label p { color: #C9D6DD; font-size: .86rem; }
[data-testid="stSidebar"] div[role="radiogroup"] > label:hover { background: rgba(255,255,255,.03); }
[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) { border-color: rgba(31,209,165,.35);
  background: linear-gradient(90deg, rgba(31,209,165,.16), rgba(31,209,165,.03)); }
[data-testid="stSidebar"] div[role="radiogroup"] > label:has(input:checked) p { color: #fff; }
</style>""", unsafe_allow_html=True)


@st.cache_resource(show_spinner="Making the synthetic data...")
def world(bucket: str) -> D.World:          # rebuilt every 10 minutes, so "today" keeps moving
    return D.build()


now = datetime.now()
w = world(now.strftime("%Y%m%d%H") + str(now.minute // 10))
status = A.status()
ss = st.session_state
ss.setdefault("cc_days", 7)
ss.setdefault("cc_bands", ["High", "Medium", "Low"])

# ------------------------------------------------------------------ left menu
sb = st.sidebar
sb.markdown(f'<div class="brand">{T.LOGO}<div><div class="bt">ARGUS</div><div class="bs">Mule-network intelligence</div></div></div>',
            unsafe_allow_html=True)
names = [n for n, _, _ in V.SCREENS]
screen = sb.radio("Screens", names, key="screen", label_visibility="collapsed",
                  format_func=lambda n: {"Command Center": "◉  Command Center"}.get(n, "•  " + n))

tour_go = sb.button("🧭  Take the tour", key="cc_tour_btn", width="stretch", help="Walks you through this screen, one part at a time")
adds = sb.container(key="cc_addons")
adds.markdown('<div class="sb-h">Add-ons</div>', unsafe_allow_html=True)
for a in A.ADDONS:
    on = status[a.key]
    c1, c2 = adds.columns([3, 1.25], vertical_alignment="center")
    c1.markdown(f'<div class="sb-i"><span class="d {"on" if on else ""}"></span>{a.emoji} {a.name}</div>', unsafe_allow_html=True)
    if on:
        c2.link_button("Open", a.url, width="stretch", help=f"Opens {a.name} in a new tab ({a.url})")
    elif not a.installed():
        c2.caption("not here")
    elif a.startable:
        if c2.button("Start", key=f"start_{a.key}", width="stretch", help=f"Starts {a.name} in a minimised window"):
            with st.spinner(f"Starting {a.name}..."):
                ok = A.start(a.key)
            if ok:
                st.rerun()
            adds.warning(f"{a.name} did not start. Try its own .bat file.")
    else:
        c2.caption("via Hub")

sb.markdown('<div class="sb-card"><div class="t">🧠 Explainable scores</div><div class="x">Every score on these screens lists the '
            'reasons that add up to it. They are leads for a person to review, never verdicts. All figures are synthetic.</div></div>',
            unsafe_allow_html=True)

# ------------------------------------------------------------------ the chosen screen
ctx = V.Ctx(w=w, days=ss["cc_days"], bands=list(ss["cc_bands"]), status=status)
fn = dict((n, f) for n, _, f in V.SCREENS)[screen]
if screen != "Command Center":
    top = st.columns([3, 1])
    choice = top[1].selectbox("Period", ["Last 7 days", "Last 30 days"], index=0 if ctx.days == 7 else 1,
                              key="period_theme", label_visibility="collapsed", format_func=lambda o: f"📅  {o}")
    ctx.days = 7 if choice.startswith("Last 7") else 30
fn(StUI(st), ctx)
ss["cc_days"], ss["cc_bands"] = ctx.days, ctx.bands

# guided tour: by itself on the very first run, then whenever "Take the tour" is pressed
if cc_tour.first_run() and not ss.get("cc_tour_auto_done"):
    ss["cc_tour_auto_done"] = True
    cc_tour.mark_seen()
    tour_go = True
if tour_go:
    ss["cc_tour_n"] = ss.get("cc_tour_n", 0) + 1
    cc_tour.start(screen, nonce=f"{screen}-{ss['cc_tour_n']}")
