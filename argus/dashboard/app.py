"""ARGUS Dashboard: click, upload an Excel file, see the mule-network picture.

Run with ARGUS_Dashboard.bat (no Anaconda Prompt needed) or:  streamlit run app.py
Exploration mode: nothing is stored, audit-chained or approved. Leads, never verdicts.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd
import streamlit as st

import charts as C
import panels as P
import engine as E
import qa
import theme as T

st.set_page_config(page_title="ARGUS | Mule-Network Intelligence", page_icon="🛰️", layout="wide", initial_sidebar_state="expanded")
st.markdown(T.CSS, unsafe_allow_html=True)

HERE = Path(__file__).resolve().parent
DEMO_DIRS = [HERE.parent / "data", HERE.parent / "data_seed"]


# ------------------------------------------------------------------ helpers
def kpi(col, label, value, sub, colour):
    col.markdown(f'<div class="kpi" style="--c:{colour}"><div class="l">{label}</div><div class="v">{value}</div>'
                 f'<div class="s">{sub}</div></div>', unsafe_allow_html=True)


def title(text):
    st.markdown(f'<div class="card-title">{text}</div>', unsafe_allow_html=True)


def chip(text, level="ok"):
    return f'<span class="chip {level}">{text}</span>'


def fmt_drain(sec):
    if sec is None or pd.isna(sec):
        return "n/a"
    if sec < 60:
        return f"{sec:.0f} sec"
    if sec < 3600:
        return f"{sec / 60:.0f} min"
    if sec < 86400:
        return f"{sec / 3600:.1f} hrs"
    return f"{sec / 86400:.1f} days"


@st.cache_data(show_spinner=False)
def read_workbook(name: str, data: bytes):
    return E.read_tables(name, data)


@st.cache_data(show_spinner="Cleaning and scoring...")
def build(hops_raw: pd.DataFrame, mapping_json: str, comp_raw, comp_mapping_json: str):
    import json
    ds = E.prepare(hops_raw, json.loads(mapping_json), comp_raw, json.loads(comp_mapping_json) if comp_mapping_json else None)
    return ds, E.score_accounts(ds.hops)


def load_demo():
    for d in DEMO_DIRS:
        if (d / "complaint_hops.csv").exists():
            return pd.read_csv(d / "complaint_hops.csv", dtype=object), pd.read_csv(d / "complaints.csv", dtype=object)
    return None, None


# ------------------------------------------------------------------ sidebar
sb = st.sidebar
sb.markdown("## 🛰️ ARGUS")
sb.caption("Mule-network intelligence | exploration mode")
sb.markdown("### 1 · Load your file")
up = sb.file_uploader("Excel or CSV (.xlsx, .xls, .csv)", type=["xlsx", "xlsm", "xls", "csv"], label_visibility="collapsed")
c1, c2 = sb.columns(2)
use_demo = c1.button("Demo", use_container_width=True)
c2.download_button("Template", E.make_template_xlsx(), "ARGUS_template.xlsx", use_container_width=True,
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
if use_demo:
    st.session_state["demo"] = True
if up is not None:
    st.session_state["demo"] = False

hops_raw = comp_raw = None
source_label = ""
mapping, comp_mapping = {}, {}

if up is not None:
    try:
        tables = read_workbook(up.name, up.getvalue())
        auto_h, auto_c = E.auto_sheets(tables)
    except Exception as e:  # unreadable file
        st.error(f"Could not read this file: {e}")
        st.stop()
    names = list(tables)
    sb.markdown("### 2 · Check the matching")
    hs = sb.selectbox("Sheet with the transfers", names, index=names.index(auto_h))
    cs_opts = ["(none)"] + [n for n in names if n != hs]
    cs = sb.selectbox("Sheet with complaints (optional)", cs_opts, index=cs_opts.index(auto_c) if auto_c in cs_opts else 0)
    raw = tables[hs]
    hr = sb.number_input("Header row", 1, max(1, min(30, len(raw))), E.detect_header_row(raw) + 1, key=f"hr_{up.name}_{hs}") - 1
    hops_raw = E.with_header(raw, hr)
    guess = E.guess_mapping(hops_raw.columns)
    opts = ["(not in file)"] + list(hops_raw.columns)
    with sb.expander("Column matching (auto-guessed, change if wrong)", expanded=bool(E.missing_required(guess))):
        for f in E.HOP_FIELDS:
            label = E.FIELDS[f][0] + (" *" if E.FIELDS[f][1] else "")
            pick = st.selectbox(label, opts, index=opts.index(guess[f]) if guess[f] in opts else 0, key=f"m_{up.name}_{hs}_{f}")
            mapping[f] = None if pick == "(not in file)" else pick
    if cs != "(none)":
        craw = tables[cs]
        comp_raw = E.with_header(craw, E.detect_header_row(craw))
        cg = E.guess_mapping(comp_raw.columns, E.COMPLAINT_FIELDS)
        copts = ["(not in file)"] + list(comp_raw.columns)
        with sb.expander("Complaint sheet matching"):
            for f in E.COMPLAINT_FIELDS:
                pick = st.selectbox(E.FIELDS[f][0], copts, index=copts.index(cg[f]) if cg[f] in copts else 0, key=f"cm_{up.name}_{cs}_{f}")
                comp_mapping[f] = None if pick == "(not in file)" else pick
    source_label = up.name
elif st.session_state.get("demo"):
    hops_raw, comp_raw = load_demo()
    if hops_raw is None:
        st.error("Demo data not found. Upload a file instead.")
        st.stop()
    mapping = E.guess_mapping(hops_raw.columns)
    comp_mapping = E.guess_mapping(comp_raw.columns, E.COMPLAINT_FIELDS)
    source_label = "Synthetic demo data (fictional)"

# ------------------------------------------------------------------ welcome screen
if hops_raw is None:
    st.markdown('<div class="hero"><div><h1>ARGUS</h1><div class="sub">Cyber-fraud mule-network intelligence dashboard</div></div>'
                '<span class="badge">Investigative leads, never verdicts</span></div>', unsafe_allow_html=True)
    a, b, c = st.columns(3)
    for col, n, h, t, colr in [(a, "1", "Load", "Upload your Excel or CSV in the left panel. Not sure of the layout? Download the template.", T.CYAN),
                               (b, "2", "Check", "ARGUS guesses which column is which. Confirm the matching and read the data-quality chips.", T.GOLD),
                               (c, "3", "Read", "Maps, hubs, money flow, timing and a Benford check appear instantly. Hubs are masked as Hub01, Hub02.", T.MINT)]:
        col.markdown(f'<div class="kpi" style="--c:{colr};min-height:150px"><div class="l">Step {n}</div><div class="v" style="font-size:1.5rem">{h}</div>'
                     f'<div class="s" style="font-size:.9rem;color:{T.TEXT}">{t}</div></div>', unsafe_allow_html=True)
    st.markdown("&nbsp;")
    st.markdown('<div class="note"><b>Data handling:</b> the file is processed on this computer only and is not stored. '
                'Use real case data only on an approved machine. Click <b>Demo</b> to see the dashboard with fictional records.</div>',
                unsafe_allow_html=True)
    st.stop()

# ------------------------------------------------------------------ build
import json  # noqa: E402

miss = E.missing_required(mapping)
if miss:
    st.warning("Please match these required columns in the left panel: " + ", ".join(miss))
    st.stop()
try:
    ds, scores_all = build(hops_raw, json.dumps(mapping, sort_keys=True), comp_raw, json.dumps(comp_mapping, sort_keys=True) if comp_mapping else "")
except Exception as e:
    st.error(f"Could not prepare the data: {e}")
    st.stop()

sb.markdown("### 3 · Tune the view")
unit = "lakh" if sb.radio("Money unit", ["₹ lakh", "₹ crore"], horizontal=True) == "₹ lakh" else "crore"
show_ids = sb.toggle("Show real account IDs", value=False, help="Off: hubs appear as Hub01, Hub02... Keep it off for any screen-share or printout.")
with sb.expander("Hub rule (same as the governed scorer)"):
    s_cut = st.slider("Hub score at or above", 40, 100, E.DEFAULT_SCORE_CUTOFF)
    c_cut = st.slider("or complaints touching account at or above", 2, 20, E.DEFAULT_COMPLAINT_CUTOFF)
scores, alias = E.apply_hub_rule(scores_all, s_cut, c_cut)

metric = sb.selectbox("Hotspot states ranked by", ["hub_linked", "complaints", "loss"],
                      format_func=lambda m: {"complaints": "Complaints", "loss": "Loss", "hub_linked": "Hub-linked complaints (mule-affected)"}[m],
                      help="Orders the top 10 state sketches on the Dashboard tab. Hub-linked = the victim's money reached a probable mule hub.")
show_d = sb.toggle("District dots in state sketches", value=True)
fit = sb.radio("Screen fit", ["Compact (laptop)", "Standard", "Large display"], index=1, horizontal=False,
               help="Scales the charts and number tiles to your screen. Pick Compact for a small laptop, Large for a big monitor or projector.")
_k = {"Compact (laptop)": 0.78, "Standard": 1.0, "Large display": 1.2}[fit]
C.set_scale(_k)
st.markdown(f"<style>:root{{--k:{_k}}}</style>", unsafe_allow_html=True)

# ------------------------------------------------------------------ header: title and global filters (all tabs)
comp = ds.complaints
states = sorted(comp["state"].dropna().unique())
chans = sorted(ds.hops["channel"].dropna().unique())
rd = comp["reported"].dropna()
with st.container(border=True):
    hc = st.columns([2.3, 1.1, 1.1, 1.5])
    hc[0].markdown(f'<div class="hdr-t">ARGUS · MULE-NETWORK DASHBOARD</div><div class="hdr-s">{source_label} · '
                   f'{len(comp):,} complaints · {len(ds.hops):,} transfers · leads, never verdicts</div>', unsafe_allow_html=True)
    sel_states = hc[1].multiselect("Victim state", states, placeholder="All states", key="f_state")
    sel_chans = hc[2].multiselect("Payment channel", chans, placeholder="All channels", key="f_chan")
    if len(rd) and rd.min() != rd.max():
        dr = hc[3].date_input("Reported between", (rd.min().date(), rd.max().date()), min_value=rd.min().date(),
                              max_value=rd.max().date(), key="f_dates")
    else:
        dr = ()

# cross-filters set by clicking a chart on the Dashboard tab
xf = st.session_state.setdefault("xf", {})
ok = pd.Series(True, index=comp.index)
if sel_states:
    ok &= comp["state"].isin(sel_states)
if sel_chans:
    ok &= comp["complaint_id"].isin(ds.hops.loc[ds.hops["channel"].isin(sel_chans), "complaint_id"])
if isinstance(dr, (tuple, list)) and len(dr) == 2:
    ok &= comp["reported"].isna() | ((comp["reported"].dt.date >= dr[0]) & (comp["reported"].dt.date <= dr[1]))
if xf.get("state"):
    ok &= comp["state"] == xf["state"]
if xf.get("month"):
    ok &= comp["reported"].dt.to_period("M").dt.to_timestamp() == pd.Timestamp(xf["month"])
if xf.get("band"):
    ok &= (comp["loss"] >= xf["band"][0]) & (comp["loss"] < xf["band"][1])
ids = comp.loc[ok, "complaint_id"]

if xf:
    names = {"state": "State", "month": "Month", "band": "Loss band"}
    shown = {"state": lambda x: x, "month": lambda x: pd.Timestamp(x).strftime("%b %Y"),
             "band": lambda x: f"₹ {x[0] / 1000:,.0f}k to {x[1] / 1000:,.0f}k"}
    xc = st.columns([6, 1])
    xc[0].markdown("Cross-filter from chart clicks: " + "".join(chip(f"{names[key]}: {shown[key](val)}", "warn") for key, val in xf.items()),
                   unsafe_allow_html=True)
    if xc[1].button("Clear clicks", use_container_width=True):
        st.session_state["xf"] = {}
        st.session_state["nav_n"] = st.session_state.get("nav_n", 0) + 1
        st.rerun()

if len(ids) == 0:
    st.warning("No complaints match these filters.")
    st.stop()
v = E.build_view(ds, scores, alias, ids)
k = v["kpi"]




# ------------------------------------------------------------------ page tabs (browser style, one full page each)
PAGES = ["📊 Dashboard", "💬 Ask ARGUS", "🗺️ Hub map & details", "💸 Money flow & checks", "🧱 Layers", "ℹ️ About & limits"]
if "nav_n" not in st.session_state:
    st.session_state["nav_n"] = 0
if "goto" in st.session_state:                 # a chart click asked to jump to another tab
    st.session_state["page"] = st.session_state.pop("goto")
page = st.radio("Page", PAGES, horizontal=True, key="page", label_visibility="collapsed")
label_to_id = {lab: a for a, lab in alias.items()}
PLAIN = {"displayModeBar": False}


def open_hub(event):
    """Chart click -> remember which hub, jump to the Hub tab and show its profile."""
    try:
        pts = event.selection.points
    except Exception:
        return
    if pts:
        cd = pts[0].get("customdata")
        lab = cd[-1] if isinstance(cd, (list, tuple)) else cd
        if lab in label_to_id:
            st.session_state["hub_open"] = label_to_id[lab]
            st.session_state["goto"] = PAGES[2]
            st.rerun()


def hero(head, sub, badge="Exploration mode · leads, never verdicts"):
    st.markdown(f'<div class="hero"><div><h1>{head}</h1><div class="sub">{sub}</div></div>'
                f'<span class="badge">{badge}</span></div>', unsafe_allow_html=True)


summary = f'{source_label} &nbsp;·&nbsp; {k["complaints"]:,} complaints &nbsp;·&nbsp; {len(ds.hops):,} transfers'

# ================================================================== TAB 1 · Dashboard
def set_xf(key, val):
    st.session_state["xf"][key] = val
    st.session_state["nav_n"] += 1
    st.rerun()


def picked(event):
    try:
        pts = event.selection.points
    except Exception:
        return None
    return pts[0] if pts else None


if page == PAGES[0]:
    main, right = st.columns([3.3, 1], gap="medium")
    with main:
        kp = P.kpis(ds, v)
        st.markdown(P.kpi_band_html(kp, unit), unsafe_allow_html=True)
        hl = ds.health
        chips = [chip(f"Rows used {hl['rows_used']:,}/{hl['rows_read']:,}", "ok" if hl["rows_used"] == hl["rows_read"] else "warn"),
                 chip(f"State known {hl['state_known_pct']:.0f}%", "ok" if hl["state_known_pct"] >= 90 else "warn" if hl["state_known_pct"] > 0 else "bad"),
                 chip(f"Time known {hl['time_known_pct']:.0f}%", "ok" if hl["time_known_pct"] >= 90 else "warn" if hl["time_known_pct"] > 0 else "bad"),
                 chip(f"Channel known {hl['channel_known_pct']:.0f}%", "ok" if hl["channel_known_pct"] >= 90 else "warn"),
                 chip(f"Data quality score {hl['score']:.0f}/100", "ok" if hl["score"] >= 90 else "warn" if hl["score"] >= 70 else "bad")]
        st.markdown("".join(chips), unsafe_allow_html=True)
        for n in ds.notes:
            st.caption("ℹ️ " + n)
        nk = st.session_state["nav_n"]

        r1 = st.columns([1, 1.25, 1.35], gap="small")
        with r1[0].container(border=True):
            st.plotly_chart(P.channel_donut(v, unit), use_container_width=True, config=PLAIN)
        with r1[1].container(border=True):
            widths = {"₹ 10k": 10_000, "₹ 25k": 25_000, "₹ 50k": 50_000, "₹ 1 lakh": 100_000}
            wlab = st.select_slider("Loss band width", list(widths), value="₹ 25k", key="band_w")
            bands = P.loss_bands(v, widths[wlab])
            ev = st.plotly_chart(P.loss_band_bars(bands, widths[wlab], (xf.get("band") or [None])[0]), use_container_width=True,
                                 on_select="rerun", selection_mode="points", key=f"bands_{nk}", config=PLAIN)
            pt = picked(ev)
            if pt and pt.get("customdata"):
                set_xf("band", (float(pt["customdata"][0]), float(pt["customdata"][1])))
        with r1[2].container(border=True):
            st.markdown('<div class="pt">Victim state × payment channel (complaints) · click a row to filter</div>', unsafe_allow_html=True)
            sct = P.state_channel_table(ds, v, ids)
            if sct.empty:
                st.info("No state or channel column in the file.")
            else:
                sel = st.dataframe(P.style_state_channel(sct), use_container_width=True, height=318, on_select="rerun",
                                   selection_mode="single-row", key=f"sct_{nk}")
                if sel.selection.rows:
                    stt = sct.index[sel.selection.rows[0]]
                    if stt != "Grand total":
                        set_xf("state", stt)

        r2 = st.columns([1, 1.6], gap="small")
        with r2[0].container(border=True):
            ev = st.plotly_chart(P.top_hub_bars(v, unit, show_ids), use_container_width=True, on_select="rerun", selection_mode="points",
                                 key=f"top_hubs_{nk}", config=PLAIN)
            open_hub(ev)
        with r2[1].container(border=True):
            st.plotly_chart(P.depth_donuts(P.depth_groups(ds, v, ids)), use_container_width=True, config=PLAIN)

        r3 = st.columns([1.3, 1], gap="small")
        with r3[0].container(border=True):
            ev = st.plotly_chart(P.month_trend(v, unit, xf.get("month")), use_container_width=True, on_select="rerun",
                                 selection_mode="points", key=f"month_{nk}", config=PLAIN)
            pt = picked(ev)
            if pt and pt.get("customdata"):
                cd = pt["customdata"]
                set_xf("month", cd[0] if isinstance(cd, (list, tuple)) else cd)
        with r3[1].container(border=True):
            st.plotly_chart(P.hour_heat(v), use_container_width=True, config=PLAIN)
        st.caption("Click a loss-band bar, a month bar or a table row to filter every number on this page; click a hub bar to open its profile. "
                   "Use Clear clicks above to undo.")

    with right:
        st.markdown(C.hotspot_column_html(v, unit, metric, 10, show_d), unsafe_allow_html=True)
        st.caption("Each state is drawn on its own, scaled to fit its card, so sizes are not comparable between cards. "
                   "Dots are districts (bigger = more complaints). Victim-side geography only: mule accounts carry no location in this data. "
                   "Outlines are display-grade, per the project's Survey of India depiction.")

# ================================================================== TAB 2 · Ask ARGUS (question boxes)
elif page == PAGES[1]:
    hero("Ask ARGUS", "Pick a question in any box. Answers are worked out from the loaded file, on this computer.",
         "Nothing is sent anywhere")
    groups = [("📍 Places", ["state_loss", "state_complaints", "state_hub", "district"]),
              ("🕸️ Mule hubs", ["hub_money", "hub_complaints", "hub_fast", "hub_share", "hub_top5"]),
              ("💸 Money flow and timing", ["channel", "month", "hours", "layers"]),
              ("🧪 Data checks", ["benford", "quality"])]
    for row in (groups[:2], groups[2:]):
        cols = st.columns(2, gap="medium")
        for col, (gname, qids) in zip(cols, row):
            with col.container(border=True):
                st.markdown(f'<div class="card-title" style="margin-bottom:6px">{gname}</div>', unsafe_allow_html=True)
                qid = st.selectbox(gname, qids, index=None, format_func=lambda i: qa.QUESTIONS[i], placeholder="Choose a question...",
                                   key=f"q_{gname}", label_visibility="collapsed")
                if qid is None:
                    st.info("The answer will appear here.")
                else:
                    text, table = qa.answer(qid, v, unit, show_ids, ds.health)
                    st.success(text)
                    if table is not None:
                        st.dataframe(table, use_container_width=True, hide_index=True)
    st.caption("Investigative leads, not verdicts. Based on the filters currently set in the left panel.")

# ================================================================== TAB 3 · Hub map & details
elif page == PAGES[2]:
    if st.session_state.get("hub_open") in alias:
        p = E.hub_profile(ds, scores, alias, st.session_state["hub_open"], show_ids, s_cut, c_cut)
        kk = p["k"]
        if st.button("← Back to hub map", type="primary"):
            st.session_state["hub_open"] = None
            st.session_state["nav_n"] += 1          # new chart keys, so the old click is forgotten
            st.rerun()
        hero(f"Hub profile · {p['display']}", f"Rank {p['rank']} of {p['n_hubs']} probable hubs &nbsp;·&nbsp; score {p['score']:.1f} &nbsp;·&nbsp; "
             f"flagged because {' and '.join(p['reasons']) or 'of the current cut-offs'}", "Investigative lead, not a verdict")
        st.caption("This page uses the whole file, not the state and date filters. Other accounts are masked (Acct001, Cmp0001) unless real IDs are switched on.")
        cols = st.columns(6)
        kpi(cols[0], "Complaints touched", f"{kk['complaints']:,}", f"victim loss {C.money(p['victim_loss'], unit, 1)}", T.KPI_COLOURS[0])
        kpi(cols[1], "Money in", C.money(kk["received"], unit, 1), f"{kk['in_txns']:,} transfers · {kk['share_of_hub_money']:.0f}% of all hub money", T.KPI_COLOURS[1])
        kpi(cols[2], "Money out", C.money(kk["sent_on"], unit, 1), f"{kk['out_txns']:,} transfers · {kk['pass_through_pct']:.0f}% passed on", T.KPI_COLOURS[2])
        kpi(cols[3], "Left in account", C.money(kk["retained"], unit, 1), "in minus out, as per the file", T.KPI_COLOURS[3])
        kpi(cols[4], "Unique senders", f"{kk['unique_senders']:,}", f"{kk['unique_receivers']:,} unique receivers", T.KPI_COLOURS[4])
        kpi(cols[5], "Fastest pass-through", fmt_drain(kk["fastest_drain"]), f"typical {fmt_drain(p['median_gap'])}", T.KPI_COLOURS[5])
        st.markdown("")
        st.plotly_chart(C.hub_signals(p, s_cut), use_container_width=True, config=PLAIN)
        r1 = st.columns(2)
        r1[0].plotly_chart(C.hub_flow(p, unit), use_container_width=True, config=PLAIN)
        r1[1].plotly_chart(C.hub_states(p, unit), use_container_width=True, config=PLAIN)
        r2 = st.columns(4)
        r2[0].plotly_chart(C.hub_layers(p, unit), use_container_width=True, config=PLAIN)
        r2[1].plotly_chart(C.hub_hours(p), use_container_width=True, config=PLAIN)
        r2[2].plotly_chart(C.hub_gaps(p), use_container_width=True, config=PLAIN)
        r2[3].plotly_chart(C.hub_channels(p, unit), use_container_width=True, config=PLAIN)
        div = C.UNITS[unit][0]
        ml = C.UNITS[unit][1]
        t1, t2, t3 = st.tabs(["⬆️ Who sent money in", "⬇️ Where money went", "📒 Every transfer"])
        with t1:
            u = p["upstream"]
            st.dataframe(pd.DataFrame({"Sender": u["Sender"], "Is another hub": u["is_hub"].map({True: "Yes", False: ""}),
                                       "Transfers": u["transfers"], f"Amount ({ml})": (u["money"] / div).round(2)}), use_container_width=True, hide_index=True, height=320)
        with t2:
            d = p["downstream"]
            st.dataframe(pd.DataFrame({"Receiver": d["Receiver"], "Is another hub": d["is_hub"].map({True: "Yes", False: ""}),
                                       "Transfers": d["transfers"], f"Amount ({ml})": (d["money"] / div).round(2)}), use_container_width=True, hide_index=True, height=320)
        with t3:
            L = p["ledger"].copy()
            L["Amount"] = (L["Amount"] / div).round(3)
            L = L.rename(columns={"Amount": f"Amount ({ml})"})
            st.dataframe(L, use_container_width=True, hide_index=True, height=360)
            st.download_button("Download this hub's transfers (CSV)", L.to_csv(index=False).encode("utf-8-sig"), f"argus_{p['display']}_transfers.csv", "text/csv")
        if show_ids:
            st.warning("Real account IDs are on screen and in downloads. Handle under your organisation's data policy.")
    else:
        hero("Hub map & details", f"{k['hubs']:,} probable mule hubs · click a bubble or a table row to open a hub's profile",
             "Investigative leads, not verdicts")
        ev2 = st.plotly_chart(C.hub_bubble(v, show_ids), use_container_width=True, on_select="rerun", selection_mode="points",
                              key=f"bubble_{st.session_state['nav_n']}", config=PLAIN)
        open_hub(ev2)
        st.markdown('<div class="note">Each row is an <b>investigative lead</b>: an account whose pattern matches the mule-hub rule. '
                    'It is not a finding that the account holder committed an offence.</div>', unsafe_allow_html=True)
        h = v["hubs"].copy()
        div = C.UNITS[unit][0]
        out = pd.DataFrame({
            "Hub": h["hub_label"], "Hub score": h["mule_hub_score"].round(1), "Complaints": h["complaints"],
            "Unique senders": h["fan_in_unique_count"], f"Received ({C.UNITS[unit][1]})": (h["received"] / div).round(2),
            f"Sent on ({C.UNITS[unit][1]})": (h["sent_on"] / div).round(2), "Fastest pass-through": h["min_drain_seconds"].map(fmt_drain)})
        if show_ids:
            out.insert(1, "Account ID", h["account_id"])
        st.caption("Click a row to open that hub's profile.")
        sel = st.dataframe(out, use_container_width=True, hide_index=True, height=480, on_select="rerun", selection_mode="single-row",
                           key=f"hubtable_{st.session_state['nav_n']}")
        if sel.selection.rows:
            st.session_state["hub_open"] = h.iloc[sel.selection.rows[0]]["account_id"]
            st.rerun()
        st.download_button("Download this table (CSV)", out.to_csv(index=False).encode("utf-8-sig"), "argus_hub_leads.csv", "text/csv")
        if show_ids:
            st.warning("Real account IDs are on screen and in this download. Handle under your organisation's data policy.")

# ================================================================== TAB 4 · Money flow & checks
elif page == PAGES[3]:
    hero("Money flow & checks", "Where the money goes, how fast hubs move it, and whether the amounts look natural")
    st.plotly_chart(C.sankey(v, unit), use_container_width=True, config=PLAIN)
    r = st.columns(3)
    r[0].plotly_chart(C.top_states(v, unit), use_container_width=True, config=PLAIN)
    r[1].plotly_chart(C.drain(v), use_container_width=True, config=PLAIN)
    r[2].plotly_chart(C.depth(v), use_container_width=True, config=PLAIN)
    r = st.columns(2)
    r[0].plotly_chart(C.pareto(v, show_ids, unit), use_container_width=True, config=PLAIN)
    r[1].plotly_chart(C.benford(v), use_container_width=True, config=PLAIN)

# ================================================================== TAB 5 · Layers
elif page == PAGES[4]:
    hero("Layers", "How far the money travels from the victim, layer by layer")
    st.markdown('<div class="note">Layer 0 is the victim. Layer 1 is the first receiving (mule) account, Layers 2 and 3 are the next hops, '
                'and Other layers are hop 4 onward. Colours: green under 40%, yellow 40 to 80%, red over 80%.</div>', unsafe_allow_html=True)
    L = v["layers"]
    unit_label = C.UNITS[unit][1]
    div_ = C.UNITS[unit][0]
    show = pd.DataFrame({
        "Layer": L["layer"], "Accounts": L["accounts"], "% of accounts": L["accounts_pct"],
        "Complaints reaching": L["complaints"], "% of complaints": L["complaints_pct"],
        f"Money ({unit_label})": L["money"] / div_, "% of reported loss": L["money_pct"]})

    def _band(val):
        col = T.band_colour(val)
        return f"background-color:{col}; color:#0B1530; font-weight:700"

    sty = show.style.format({"Accounts": "{:,.0f}", "% of accounts": "{:.0f}%", "Complaints reaching": "{:,.0f}", "% of complaints": "{:.0f}%",
                             f"Money ({unit_label})": "{:,.2f}", "% of reported loss": "{:.0f}%"})
    _apply = getattr(sty, "map", None) or sty.applymap
    sty = _apply(_band, subset=["% of complaints", "% of reported loss"])
    st.dataframe(sty, use_container_width=True, hide_index=True)
    st.caption("Accounts are distinct accounts at that layer (Layer 0 counts one victim per complaint). Money is the sum of transfers at that layer. "
               "If the file's transfers cover only part of each complaint's loss, '% of reported loss' will look low.")
    st.plotly_chart(C.layers_chart(v), use_container_width=True, config=PLAIN)

# ================================================================== TAB 6 · About & limits
else:
    hero("About & limits", "What this dashboard is, and what it is not")
    st.markdown(f"""
**What this is.** A click-and-upload view of the ARGUS mule-hub method. It uses the same signals and weights as the governed Phase 3 scorer
(fan-in {E.FAN_IN_WEIGHT}, complaints {E.COMPLAINT_WEIGHT}, speed {E.VELOCITY_WEIGHT}; hub if score ≥ {E.DEFAULT_SCORE_CUTOFF} or complaints ≥ {E.DEFAULT_COMPLAINT_CUTOFF}),
checked against that scorer on synthetic data by an automated test.

**What it is not.**
- Not an approved run. Nothing is stored, audit-chained or maker-checker approved. Official results come from the governed pipeline.
- Scores are computed over the accounts in the uploaded file; a full production run includes more accounts, so scaling can differ slightly.
- Victim-side geography only. Mule accounts carry no location here, so the hotspot states are the victims' states, not where the mules sit.
- The Ask ARGUS boxes are ready-made questions answered by fixed calculations on the file. No AI service is called.
- District dots use approximate centres. Boundaries are display-grade, not survey-grade.
- Money values are as reported in the file (no reconciliation to bank ledgers).
- Output is a lead for an investigator, never a verdict on a person.

**Data handling.** Runs on this computer. The file is not saved or sent anywhere. Keep *Show real account IDs* off for any screen-share, and use real data only on an approved machine.
""")
st.markdown('<div class="foot">ARGUS · Surojit S Pal · exploration mode · leads, never verdicts</div>', unsafe_allow_html=True)
