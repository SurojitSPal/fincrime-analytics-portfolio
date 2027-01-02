"""ARGUS Dashboard: click, upload an Excel file, see the mule-network picture.

Run with ARGUS_Dashboard.bat (no Anaconda Prompt needed) or:  streamlit run app.py
Exploration mode: nothing is stored, audit-chained or approved. Leads, never verdicts.
"""
from __future__ import annotations

import hashlib
import os
import zlib
from pathlib import Path

import pandas as pd
import streamlit as st

import charts as C
import panels as P
import engine as E
import dormant as DM
import lab_link
import command_center_link
import command_center_page
import powerbi_link
import tm_alerts_link
import screening_link
import addon_strip
import mulehunter_parallel_link
import data_gate_link
import scenario_mi_link
import load_progress
import pdf_report as PR
import home
import qa
import qa_ncrp as QN
import theme as T

st.set_page_config(page_title="ARGUS | Mule-Network Intelligence", page_icon="🛰️", layout="wide", initial_sidebar_state="expanded")
st.markdown(T.CSS, unsafe_allow_html=True)

HERE = Path(__file__).resolve().parent
DEMO_DIRS = [HERE.parent / "data", HERE.parent / "data_seed"]


# ------------------------------------------------------------------ helpers
def title(text):
    st.markdown(f'<div class="card-title">{text}</div>', unsafe_allow_html=True)


def chip(text, level="ok"):
    return f'<span class="chip {level}">{text}</span>'


CLOCK = {"known": True}       # False when the file's dates carry no time of day


def fmt_drain(sec):
    if sec is None or pd.isna(sec):
        return "n/a"
    if not CLOCK["known"]:          # dates only: a gap under a day cannot be measured, so say it in days
        return "same day" if sec < 86400 else f"{sec / 86400:.0f} days"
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


@st.cache_data(show_spinner=False, max_entries=4)
def read_profile(name: str, data: bytes):          # keeps only account number and reactivation date
    return DM.read_profile(name, data)


@st.cache_data(show_spinner="Cleaning and scoring...")
def build(hops_raw: pd.DataFrame, mapping_json: str, comp_raw, comp_mapping_json: str, _progress=None):
    # _progress: the load progress bar's callback. Streamlit leaves arguments starting with "_" out of the cache key,
    # so the cache works exactly as before (same file and matching = cache hit).
    import json
    ds = E.prepare(hops_raw, json.loads(mapping_json), comp_raw, json.loads(comp_mapping_json) if comp_mapping_json else None,
                   progress=_progress)
    return ds, E.score_accounts(ds.hops, ds.ncrp, progress=_progress)


def load_demo():
    for d in DEMO_DIRS:
        if (d / "complaint_hops.csv").exists():
            return pd.read_csv(d / "complaint_hops.csv", dtype=object), pd.read_csv(d / "complaints.csv", dtype=object)
    return None, None


# ------------------------------------------------------------------ sidebar
sb = st.sidebar
sb.markdown("## 🛰️ ARGUS")
sb.caption("Mule-network intelligence | exploration mode")
# Add-ons (Sanctions screening, Command Center, Scenario lab, Review desk, Power BI, TM alerts) sit in one strip along
# the top of the page, so the sidebar starts with loading the file and the main area keeps its full width.
# addon_strip.py reuses screening_link, command_center_link, lab_link, powerbi_link and tm_alerts_link (same Start buttons).
addon_strip.render(st)
scenario_mi_link.render(st)  # Scenario MI (argus/scenario_merge), on every screen
mulehunter_parallel_link.render(st)  # MuleHunter parallel run (argus/mulehunter_parallel), simulated score
sb.markdown("### 1 · Load your file")
up = sb.file_uploader("Excel or CSV (.xlsx, .xls, .csv)", type=["xlsx", "xlsm", "xls", "csv"], label_visibility="collapsed")
if up is None and os.environ.get("ARGUS_TEST_FILE"):      # automated tests only: AppTest cannot click an upload box
    class _F:
        name = Path(os.environ["ARGUS_TEST_FILE"]).name

        def getvalue(self):
            return Path(os.environ["ARGUS_TEST_FILE"]).read_bytes()
    up = _F()
c1, c2 = sb.columns(2)
use_demo = c1.button("Demo", width="stretch")
c2.download_button("Template", E.make_template_xlsx(), "ARGUS_template.xlsx", width="stretch",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
if use_demo:
    st.session_state["demo"] = True
if up is not None:
    st.session_state["demo"] = False
# optional account profile file: only for the "Woken from dormant" column in the hub list (dormant.py)
pf = sb.file_uploader("Account profile file (optional): dormant accounts woken up", type=["xlsx", "xlsm", "xls", "csv"],
                      key="profile_file", help="Reads Account Number and Reactivated From Dormant Date, and shows them in the "
                                               "hub list. Every other column is ignored. Scores do not change.")
if pf is None and os.environ.get("ARGUS_TEST_PROFILE"):      # automated tests only
    class _P:
        name = Path(os.environ["ARGUS_TEST_PROFILE"]).name

        def getvalue(self):
            return Path(os.environ["ARGUS_TEST_PROFILE"]).read_bytes()
    pf = _P()
profile = None
if pf is not None:
    try:
        profile = read_profile(pf.name, pf.getvalue())
    except Exception as e:  # unreadable file or wrong columns
        sb.error(f"Could not read the profile file: {e}")

hops_raw = comp_raw = None
source_label = ""
mapping, comp_mapping = {}, {}
LP = None                                       # load progress bar (load_progress.py): stage, percent, time remaining

if up is not None:
    raw_bytes = up.getvalue()
    LP = load_progress.Loader(f"file|{up.name}|{len(raw_bytes)}|{zlib.crc32(raw_bytes)}", nbytes=len(raw_bytes), kind=Path(up.name).suffix.lower())
    try:
        tables = LP.run("read", read_workbook, up.name, raw_bytes)
        LP.set_rows(sum(len(t) for t in tables.values()))
        LP.mark("sheets")
        auto_h, auto_c = E.auto_sheets(tables)
    except Exception as e:  # unreadable file
        LP.clear()
        st.error(f"Could not read this file: {e}")
        st.stop()
    names = list(tables)
    # Sheets, header row and columns are auto-detected; one box holds every correction, closed unless a required column is missing.
    auto_raw = tables[auto_h]
    auto_cols = E.with_header(auto_raw, E.detect_header_row(auto_raw)).columns
    with sb.expander("File and column settings (only if something looks wrong)",
                     expanded=bool(E.missing_required(E.guess_mapping(auto_cols)))):
        st.markdown("**Sheet and header row**")
        if len(names) > 1:
            hs = st.selectbox("Sheet with the transfers", names, index=names.index(auto_h))
            cs_opts = ["(none)"] + [n for n in names if n != hs]
            cs = st.selectbox("Sheet with complaints (optional)", cs_opts, index=cs_opts.index(auto_c) if auto_c in cs_opts else 0)
        else:
            hs = names[0]
            cs = "(none)"
            st.caption(f"One sheet in this file: {hs}")
        raw = tables[hs]
        hr = st.number_input("Header row", 1, max(1, min(30, len(raw))), E.detect_header_row(raw) + 1, key=f"hr_{up.name}_{hs}") - 1
        hops_raw = E.with_header(raw, hr)
        LP.set_rows(len(hops_raw))
        LP.mark("match")
        guess = E.guess_mapping(hops_raw.columns)
        opts = ["(not in file)"] + list(hops_raw.columns)
        st.divider()
        st.markdown("**Column matching** (auto-guessed)")
        for f in E.HOP_FIELDS:
            label = E.FIELDS[f][0] + (" *" if E.FIELDS[f][1] else "")
            pick = st.selectbox(label, opts, index=opts.index(guess[f]) if guess[f] in opts else 0, key=f"m_{up.name}_{hs}_{f}")
            mapping[f] = None if pick == "(not in file)" else pick
        if cs != "(none)":
            craw = tables[cs]
            comp_raw = E.with_header(craw, E.detect_header_row(craw))
            cg = E.guess_mapping(comp_raw.columns, E.COMPLAINT_FIELDS)
            copts = ["(not in file)"] + list(comp_raw.columns)
            st.divider()
            st.markdown("**Complaint sheet columns**")
            for f in E.COMPLAINT_FIELDS:
                pick = st.selectbox(E.FIELDS[f][0], copts, index=copts.index(cg[f]) if cg[f] in copts else 0, key=f"cm_{up.name}_{cs}_{f}")
                comp_mapping[f] = None if pick == "(not in file)" else pick
    source_label = up.name
elif st.session_state.get("demo"):
    LP = load_progress.Loader("demo", kind=".csv")
    LP.skip("sheets")
    hops_raw, comp_raw = LP.run("read", load_demo)
    if hops_raw is None:
        LP.clear()
        st.error("Demo data not found. Upload a file instead.")
        st.stop()
    LP.set_rows(len(hops_raw))
    LP.mark("match")
    mapping = E.guess_mapping(hops_raw.columns)
    comp_mapping = E.guess_mapping(comp_raw.columns, E.COMPLAINT_FIELDS)
    source_label = "Synthetic demo data (fictional)"

# ------------------------------------------------------------------ welcome screen
if hops_raw is None:
    st.markdown('<div class="hero"><div><h1>ARGUS</h1><div class="sub">Cyber-fraud mule-network intelligence dashboard</div></div>'
                '<span class="badge">Investigative leads, never verdicts</span></div>', unsafe_allow_html=True)
    a, b, c = st.columns(3)
    for col, n, h, t, colr in [(a, "1", "Load", "Upload your Excel or CSV in the left panel. Not sure of the layout? Download the template.", T.CYAN),
                               (b, "2", "Check", "ARGUS guesses which column is which. Confirm the matching and read the field completeness chips.", T.GOLD),
                               (c, "3", "Read", "Maps, hubs, money flow, timing and a Benford check appear instantly. Hubs are masked as Hub01, Hub02.", T.MINT)]:
        col.markdown(f'<div class="kpi" style="--c:{colr};min-height:150px"><div class="l">Step {n}</div><div class="v">{h}</div>'
                     f'<div class="s" style="color:{T.TEXT}">{t}</div></div>', unsafe_allow_html=True)
    st.markdown("&nbsp;")
    st.markdown('<div class="note"><b>Data handling:</b> the file is processed on this computer only and is not stored. '
                'Use real case data only on an approved machine. Click <b>Demo</b> to see the dashboard with fictional records.</div>',
                unsafe_allow_html=True)
    st.stop()

# ------------------------------------------------------------------ build
import json  # noqa: E402

miss = E.missing_required(mapping)
if miss:
    LP.clear()
    st.warning("Please match these required columns in the left panel: " + ", ".join(miss))
    st.stop()
hops_raw, source_label = data_gate_link.run(up, mapping, DEMO_DIRS, LP, hops_raw, source_label, sheet=hs if up is not None else None, header=hr if up is not None else None)  # data check and data management first (argus/data_management)
mapping_json = json.dumps(mapping, sort_keys=True)
comp_mapping_json = json.dumps(comp_mapping, sort_keys=True) if comp_mapping else ""
LP.ensure(f"{LP.file_key}#{zlib.crc32((mapping_json + comp_mapping_json).encode())}")   # new matching on the same file: show again
try:
    ds, scores_all = LP.run("clean", build, hops_raw, mapping_json, comp_raw, comp_mapping_json, _progress=LP.progress)
except Exception as e:
    st.error(f"Could not prepare the data: {e}")
    st.stop()

sb.markdown("### 2 · Adjust the view")
unit = "lakh" if sb.radio("Money unit", ["₹ lakh", "₹ crore"], horizontal=True) == "₹ lakh" else "crore"
show_ids = sb.toggle("Show real account IDs", value=False, key="show_ids",
                     help="Off: hubs appear as Hub01, Hub02... Keep it off for any screen-share or printout.")
if show_ids:      # a clear warning while real account numbers are on screen, in the sidebar and above every page
    sb.markdown('<div class="id-warn">⚠️ <b>Real account IDs are visible.</b> For authorised investigation use only. '
                'Switch this off before sharing your screen, taking screenshots or printing.</div>', unsafe_allow_html=True)
else:
    sb.markdown('<div class="id-ok">🔒 Account IDs are masked (Hub01, Acct001)</div>', unsafe_allow_html=True)
with sb.expander("Hub rule (same cut-offs as the governed scorer)"):
    s_cut = st.slider("Flag as a hub if the hub score is at least", 40, 100, E.DEFAULT_SCORE_CUTOFF,
                      help="Hub score runs from 0 to 100: fan-in 40 points, complaints 40, speed 20.")
    c_cut = st.slider("or if the account is linked to at least this many complaints", 2, 20, E.DEFAULT_COMPLAINT_CUTOFF)
LP.mark("hub")
scores, alias = E.apply_hub_rule(scores_all, s_cut, c_cut)
CLOCK["known"] = bool(ds.health.get("clock_known", True))
_h, _n = ds.health, len(ds.notes)
LP.finish(f"Loaded {_h['rows_read']:,} rows from {source_label}: {_h['rows_used']:,} used, {_h['complaints']:,} complaints, "
          f"{len(scores_all):,} accounts scored, {int(scores['is_hub'].sum()):,} hubs · field completeness {_h['score']:.0f}/100 · "
          + ("all checks passed" if not _n else f"{_n} data warning{'s' if _n > 1 else ''} (see the Dashboard tab)"),
          level="success" if not _n else "warning")

show_d = False          # state outlines only: the district dots and their toggle were removed (30 Dec)
C.set_scale(1.0)        # one fixed layout (the Screen fit option was removed, 30 Dec)

# ------------------------------------------------------------------ header: title and global filters (all tabs)
comp = ds.complaints
R_all = ds.rows if ds.ncrp else None
states = sorted(comp["state"].dropna().unique())
subcats = sorted(comp["subcategory"].dropna().unique()) if comp["subcategory"].notna().any() else []
modi = sorted(comp["modus"].dropna().unique()) if comp["modus"].notna().any() else []
chans = sorted(ds.hops["channel"].dropna().unique()) if ds.hops["channel"].ne("Unknown").any() else []
rd = comp["reported"].dropna()
with st.container(key="hdr"):
    hc = st.columns([2.5, 1.15, 1.15, 1.15, 1.45], gap="small", vertical_alignment="bottom")
    hc[0].markdown(f'<div class="hdr-t" title="ARGUS · Mule-network dashboard">ARGUS · Mule-network dashboard</div>'
                   f'<div class="hdr-s">{source_label} · {len(comp):,} complaints · '
                   f'{(len(R_all) if R_all is not None else len(ds.hops)):,} {"records" if ds.ncrp else "transfers"} · leads, never verdicts</div>',
                   unsafe_allow_html=True)
    sel_states = hc[1].multiselect("Victim state", states, placeholder="All states", key="f_state")
    if subcats:
        sel_sub = hc[2].multiselect("Sub category", subcats, placeholder="All sub categories", key="f_sub")
        sel_chans = []
    else:
        sel_sub = []
        sel_chans = hc[2].multiselect("Payment channel", chans, placeholder="All channels", key="f_chan", disabled=not chans)
    sel_mo = hc[3].multiselect("Modus operandi", modi, placeholder="All modus" if modi else "Not in file", key="f_mo", disabled=not modi)
    if len(rd) and rd.min() != rd.max():
        dr = hc[4].date_input("Complaint date between" if ds.ncrp else "Reported between", (rd.min().date(), rd.max().date()),
                              min_value=rd.min().date(), max_value=rd.max().date(), key="f_dates")
    else:
        dr = ()

# cross-filters set by clicking a chart on the Dashboard tab
xf = st.session_state.setdefault("xf", {})
xf.pop("band", None)                      # loss bands were replaced by layer bars in Phase 11
ok = pd.Series(True, index=comp.index)
if sel_states:
    ok &= comp["state"].isin(sel_states)
if sel_sub:
    ok &= comp["subcategory"].isin(sel_sub)
if sel_mo:
    ok &= comp["modus"].isin(sel_mo)
if sel_chans:
    ok &= comp["complaint_id"].isin(ds.hops.loc[ds.hops["channel"].isin(sel_chans), "complaint_id"])
if isinstance(dr, (tuple, list)) and len(dr) == 2:
    ok &= comp["reported"].isna() | ((comp["reported"].dt.date >= dr[0]) & (comp["reported"].dt.date <= dr[1]))
if xf.get("state"):
    ok &= comp["state"] == xf["state"]
if xf.get("subcat"):
    col_, val_ = xf["subcat"]
    ok &= comp[col_].fillna("(not recorded)") == val_
if xf.get("period"):
    from_, to_ = xf["period"].split("|")
    ok &= comp["reported"].dt.normalize().between(pd.Timestamp(from_), pd.Timestamp(to_))
if xf.get("layer") is not None:
    Lb = int(xf["layer"])
    if ds.ncrp:
        lay = R_all.dropna(subset=["layer"])
        hit = lay.loc[(lay["layer"] >= 4) if Lb >= 4 else (lay["layer"] == Lb), "complaint_id"]
    else:
        hit = ds.hops.loc[(ds.hops["seq"] >= 4) if Lb >= 4 else (ds.hops["seq"] == Lb), "complaint_id"]
    ok &= comp["complaint_id"].isin(hit)
ids = comp.loc[ok, "complaint_id"]

if xf:
    names = {"state": "State", "period": "Dates", "layer": "Layer", "subcat": "Category"}
    shown = {"state": lambda x: x, "period": P.period_label,
             "layer": lambda x: P.LAYER_NAMES[min(int(x), 4)], "subcat": lambda x: x[1]}
    xc = st.columns([6, 1])
    xc[0].markdown("Cross-filter from chart clicks: " + "".join(chip(f"{names[key]}: {shown[key](val)}", "warn")
                                                               for key, val in xf.items() if key in names), unsafe_allow_html=True)
    if xc[1].button("Clear clicks", width="stretch"):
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
HOME = "🏠 Home"
# the page tabs are the slim tile bar: one row, equal widths, on every page (Home opens first)
page = st.radio("Page", [HOME, command_center_page.LABEL] + PAGES, horizontal=True, key="page", label_visibility="collapsed")
KP = P.kpis(ds, v)
if show_ids:
    st.markdown('<div class="id-banner">⚠️ Real account IDs are on screen. For authorised investigation use only: '
                'switch off "Show real account IDs" in the sidebar before sharing or taking screenshots.</div>', unsafe_allow_html=True)
# the same 4 summary tiles, same size and place, at the top of every page
st.markdown(P.summary_strip_html(KP, unit, ds.ncrp), unsafe_allow_html=True)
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
            st.session_state["hub_open"] = st.session_state["hub_sel"] = label_to_id[lab]
            st.session_state["goto"] = PAGES[2]
            st.rerun()


HERO_ICON = {"Ask ARGUS": "💬", "Hub map & details": "🗺️", "Money flow & checks": "💸", "Layers": "🧱", "About & limits": "ℹ️"}


def hero(head, sub, badge="Exploration mode · leads, never verdicts"):
    icon = HERO_ICON.get(head, "🔎" if head.startswith("Hub profile") else "")
    head = f'<span class="hero-ic">{icon}</span>{head}' if icon else head
    st.markdown(f'<div class="hero"><div><h1>{head}</h1><div class="sub">{sub}</div></div>'
                f'<span class="badge">{badge}</span></div>', unsafe_allow_html=True)


summary = f'{source_label} &nbsp;·&nbsp; {k["complaints"]:,} complaints &nbsp;·&nbsp; {len(ds.hops):,} transfers'


# ------------------------------------------------------------------ PDF versions of the downloads (built in memory, never saved)
def _d(x) -> str:
    return pd.Timestamp(x).strftime("%d %b %Y")


def file_date_range() -> str:
    return f"{_d(rd.min())} to {_d(rd.max())}" if len(rd) else "No complaint dates in the file"


def view_date_range() -> str:
    if isinstance(dr, (tuple, list)) and len(dr) == 2:
        return f"{_d(dr[0])} to {_d(dr[1])} (complaint date)"
    return file_date_range()


def filters_used(whole_file: bool = False) -> list[str]:
    """The filters and settings behind a report, in words, for the PDF header."""
    out = []
    if whole_file:
        out.append("None: this report uses the whole file (state, date and click filters do not apply)")
    else:
        out.append("Victim state: " + (", ".join(sel_states) if sel_states else "all"))
        if subcats:
            out.append("Sub category: " + (", ".join(sel_sub) if sel_sub else "all"))
        elif chans:
            out.append("Payment channel: " + (", ".join(sel_chans) if sel_chans else "all"))
        if modi:
            out.append("Modus operandi: " + (", ".join(sel_mo) if sel_mo else "all"))
        for key, val in xf.items():
            if key == "state":
                out.append(f"Chart click: state {val}")
            elif key == "period":
                out.append(f"Chart click: dates {P.period_label(val)}")
            elif key == "layer" and val is not None:
                out.append(f"Chart click: layer {P.LAYER_NAMES[min(int(val), 4)]}")
            elif key == "subcat":
                out.append(f"Chart click: {val[1]}")
    out.append(f"Hub rule: score at or above {s_cut}, or {c_cut} or more complaints · money in ₹ {unit} · "
               + ("REAL account IDs shown" if show_ids else "account IDs masked"))
    return out


@st.cache_data(show_spinner="Preparing PDF...", max_entries=16)
def leads_pdf(out: pd.DataFrame, file_name: str, date_range: str, filters: tuple, facts: tuple, money: str, minute: str) -> bytes:
    label = "Account ID" if "Account ID" in out.columns else "Hub"
    rep = PR.Report("Hub leads", file_name, date_range, list(filters), list(facts),
                    PR.leads_charts(out, "Hub score", "Complaints (whole file)", f"Received ({money})", label),
                    [PR.Table("Probable mule hubs", out)], generated=pd.Timestamp(minute).to_pydatetime())
    return PR.build_pdf(rep)


@st.cache_data(show_spinner="Preparing PDF...", max_entries=16)
def hub_pdf(_p: dict, hub_key: str, tables: tuple, file_name: str, date_range: str, filters: tuple, facts: tuple,
            unit_: str, minute: str) -> bytes:
    div, money = C.UNITS[unit_]
    rep = PR.Report(f"Hub profile · {_p['display']}", file_name, date_range, list(filters), list(facts),
                    PR.hub_charts(_p, div, money), [PR.Table(t, df) for t, df in tables],
                    generated=pd.Timestamp(minute).to_pydatetime())
    return PR.build_pdf(rep)


def pdf_name(csv_name: str) -> str:
    return csv_name.rsplit(".", 1)[0] + ".pdf"


NOW_MIN = pd.Timestamp.now().floor("min").isoformat()   # PDFs are rebuilt at most once a minute for the same view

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


if page == HOME:                                           # home screen: one tile per part (home.py, visuals.py)
    import visuals as V

    def _open_top_hub():
        st.session_state["hub_open"] = st.session_state["hub_sel"] = next(iter(alias))
    top_score = float(scores.loc[scores["is_hub"], "mule_hub_score"].max()) if len(alias) else None
    n_addons = len(addon_strip.entries())
    n_q = len(QN.Q) if ds.ncrp else len(qa.QUESTIONS)
    tiers = V.tier_counts(v)
    top5 = v["hubs"].sort_values("mule_hub_score", ascending=False).head(5)
    lay = v["layers"]
    ch = v["channels"]
    chip_row = lambda items: '<div class="tl-chips">' + "".join(f"<span>{x}</span>" for x in items) + "</div>"
    ask_groups = [g[0] for g in QN.GROUPS] if ds.ncrp else ["📍 Places", "🕸️ Mule hubs", "💸 Money flow and timing", "🧪 Data checks"]
    tiles = [
        home.Tile("cc", "🛰️", "Command Center", f"{KP['linked'][0]:,}", "hub-linked complaints in view",
                  "The one-screen picture: risk levels, map, flows and hub list from this file.", T.CYAN, command_center_page.LABEL,
                  chart=V.spark(V.monthly_counts(v, "hub_linked"), T.CYAN), chart_label="hub-linked complaints by month"),
        home.Tile("ov", "📊", "Overview", f"{KP['complaints'][0]:,}", "complaints in view",
                  "Layers, categories, top hubs, month trend, hours and the 10 hotspot states.", T.GOLD, PAGES[0],
                  chart=V.bars(V.monthly_counts(v), T.GOLD), chart_label="complaints by month"),
        home.Tile("hub", "🗺️", "Hub map", f"{k['hubs']:,}", "probable mule hubs in the file",
                  "Every hub on one chart, what drove each score, tiers and the full leads list.", T.RISK_T1, PAGES[2],
                  chart=V.bars(tiers, [T.RISK_T1, T.RISK_T2, T.RISK_T3], labels=[f"{n:,}" for n in tiers]),
                  chart_label="hubs in Tier 1 · Tier 2 · Tier 3"),
        home.Tile("inv", "🔎", "Investigator view", f"{top_score:.1f}" if top_score is not None else "n/a", "score of the top-ranked hub",
                  "Opens the top hub's profile: money in and out, senders, receivers and every transfer.", T.ORANGE,
                  PAGES[2] if len(alias) else None, _open_top_hub, "Open top hub" if len(alias) else "No hubs",
                  chart=V.bars(top5["mule_hub_score"].tolist(), [C.score_colour(x) for x in top5["mule_hub_score"]],
                               labels=[f"{x:.0f}" for x in top5["mule_hub_score"]]), chart_label="hub scores of the top 5 hubs"),
        home.Tile("mf", "💸", "Money flow", f"{len(ds.hops):,}", "transfers in the file",
                  "Where the money goes, how fast hubs pass it on and the Benford check.", T.MINT, PAGES[3],
                  chart=V.split_bar(list(zip(ch["channel"].astype(str), ch["amount"], T.PALETTE))) if len(ch) else "",
                  chart_label="money by payment channel"),
        home.Tile("lay", "🧱", "Layers", f"{k['avg_layers']:.1f}", "transfers per complaint",
                  "How far the money travels from the victim, layer by layer.", T.VIOLET, PAGES[4],
                  chart=V.bars(lay["complaints_pct"].tolist(), [T.band_colour(x) for x in lay["complaints_pct"]],
                               labels=[f"{x:.0f}%" for x in lay["complaints_pct"]]) if len(lay) else "",
                  chart_label="share of complaints reaching each layer"),
        home.Tile("ask", "💬", "Ask ARGUS", f"{n_q:,}", "ready-made questions",
                  "Pick a question; the answer is worked out from the loaded file on this computer.", T.TEAL, PAGES[1],
                  chart=chip_row(ask_groups[:4]), chart_label="question groups"),
        home.Tile("add", "🧩", "Add-ons", f"{n_addons:,}", "add-ons installed here",
                  "Screening, scenario lab, review desk, Power BI, TM alerts: start them from the strip at the top.", T.PINK,
                  None, None, "Use the strip at the top", chart=chip_row(addon_strip.entries()[:4] + ([f"+{n_addons - 4} more"] if n_addons > 4 else [])),
                  chart_label="installed"),
        home.Tile("about", "ℹ️", "About & limits", f"{ds.health['score']:.0f}/100", "field completeness",
                  "What this dashboard is and is not: leads for an investigator, never verdicts.", T.BLUE, PAGES[5],
                  chart=f'<div class="tl-ring">{V.ring(ds.health["score"], T.MINT)}<span>Rows used {ds.health["rows_used"]:,} of '
                        f'{ds.health["rows_read"]:,}<br>Leads, never verdicts</span></div>', chart_label=""),
    ]
    # hero band: hub risk gauge, India hotspot map, money reaching hubs, complaint trend (all from the current view)
    gauge = (f'<div class="hb-p"><div class="hb-t">🎯 Hubs by risk tier</div><div class="hb-g">{V.tier_gauge(tiers)}</div>'
             f'<div class="hb-lg">{V.tier_legend(tiers)}</div></div>')
    india = (f'<div class="hb-p hb-map"><div class="hb-t">🗺️ Hotspot states (hub-linked complaints)</div>'
             f'<div class="hb-mw"><div class="hb-m">{V.india_map(v)}</div><div class="hb-ts">{V.top_states_list(v)}'
             f'<div class="hb-note">Victims\' states · outlines approximate</div></div></div></div>')
    share = KP["linked_loss"][0]
    money = (f'<div class="hb-p"><div class="hb-t">💰 {"Amount" if ds.ncrp else "Loss"} reaching hubs</div>'
             f'<div class="hb-ring">{V.ring(share, T.RISK_T1, f"{share:.0f}%", size=110)}</div>'
             f'<div class="hb-s">{KP["linked"][0]:,} of {KP["complaints"][0]:,} complaints touch a probable hub</div></div>')
    trend = (f'<div class="hb-p"><div class="hb-t">📈 Complaints by month</div><div class="hb-sp">{V.spark(V.monthly_counts(v), T.GOLD, 300, 110)}</div>'
             f'<div class="hb-s">{file_date_range()}</div></div>')
    hero_html = f'<div class="hb">{gauge}{india}{money}{trend}</div>'
    side_html = (f'<div class="hb-side"><div class="hb-t">🗺️ Hotspot states (hub-linked complaints)</div>'
                 f'<div class="hb-m hb-m-big">{V.india_map(v, w=300, h=340, top=5)}</div><div class="hb-ts">{V.top_states_list(v, n=5)}</div>'
                 f'<div class="hb-t" style="margin-top:10px">🎯 Hubs by risk tier</div><div class="hb-g">{V.tier_gauge(tiers)}</div>'
                 f'<div class="hb-lg">{V.tier_legend(tiers)}</div></div>')
    rail_html = (f'<div class="hb-side hb-rail"><div class="hb-t">🗺️ Hotspot states (hub-linked complaints)</div>'
                 f'<div class="hb-m hb-m-rail">{V.india_map(v, w=300, h=300)}</div><div class="hb-ts">{V.top_states_list(v, n=3)}</div>'
                 f'<div class="hb-t" style="margin-top:8px">🎯 Hubs by risk tier</div><div class="hb-g">{V.tier_gauge(tiers)}</div>'
                 f'<div class="hb-lg">{V.tier_legend(tiers)}</div>'
                 f'<div class="hb-row2"><div><div class="hb-t">💰 {"Amount" if ds.ncrp else "Loss"} reaching hubs</div>'
                 f'<div class="hb-ring">{V.ring(share, T.RISK_T1, f"{share:.0f}%", size=110)}</div></div>'
                 f'<div><div class="hb-t">📈 Complaints by month</div><div class="hb-sp">{V.spark(V.monthly_counts(v), T.GOLD, 300, 110)}</div></div></div>'
                 f'</div>')
    bigmap_html = (f'<div class="hb-side hb-big"><div class="hb-t">🗺️ Hotspot states (hub-linked complaints) · top 10</div>'
                   f'<div class="hb-bw"><div class="hb-m hb-m-xl">{V.india_map(v, w=320, h=360, top=10)}</div>'
                   f'<div class="hb-ts hb-ts10">{V.top_states_list(v, n=10)}</div></div>'
                   f'<div class="hb-row2"><div><div class="hb-t">🎯 Hubs by risk tier</div><div class="hb-g">{V.tier_gauge(tiers)}</div>'
                   f'<div class="hb-lg">{V.tier_legend(tiers)}</div></div>'
                   f'<div><div class="hb-t">💰 {"Amount" if ds.ncrp else "Loss"} reaching hubs</div>'
                   f'<div class="hb-ring">{V.ring(share, T.RISK_T1, f"{share:.0f}%", size=110)}</div></div></div>'
                   f'<div class="hb-note">Victims\' states · outlines approximate</div></div>')
    hc_ = st.columns([1.8, 1.1, 2.3], vertical_alignment="center")
    hc_[0].markdown('<div class="sec-t" style="font-size:var(--fs-lg)!important">🏠 Home · pick a part to open</div>', unsafe_allow_html=True)
    # horizontal radios, not segmented_control: Streamlit 1.51's test tool cannot re-run a screen holding a one-pick segmented control
    look = hc_[1].radio("Home look", home.LOOKS, index=home.LOOKS.index(home.DEFAULT_LOOK), horizontal=True, key="home_look",
                        label_visibility="collapsed")
    split_style = home.DEFAULT_SPLIT
    if look == "Split":
        split_style = hc_[2].radio("Split style", home.SPLIT_STYLES, index=home.SPLIT_STYLES.index(home.DEFAULT_SPLIT), horizontal=True,
                                   key="home_split", label_visibility="collapsed")
    home.render(tiles, hero_html, side_html, look, split_style, rail_html, bigmap_html)
    st.caption("Click Open on a tile, or use the tabs above to move between parts on any page. "
               "Home look changes only this screen's layout.")
elif page == command_center_page.LABEL:                   # Command Center filled from this file (argus/command_center)
    command_center_page.render(ds, scores, alias, v, show_ids=show_ids, source=source_label, cuts=(s_cut, c_cut))
    st.stop()
elif page == PAGES[0]:
    main, right = st.columns([3.3, 1], gap="medium")
    with main:
        kp = KP                      # headline numbers are in the summary strip above every page
        hl = ds.health

        def pct_chip(name, val, good=90):
            if val is None:
                return chip(f"{name}: not in file", "warn")
            return chip(f"{name} {val:.0f}%", "ok" if val >= good else "warn" if val > 0 else "bad")
        chips = [chip(f"Rows used {hl['rows_used']:,}/{hl['rows_read']:,}", "ok" if hl["rows_used"] == hl["rows_read"] else "warn"),
                 pct_chip("State known", hl["state_known_pct"]), pct_chip("Date known", hl["time_known_pct"])]
        if ds.ncrp:
            chips.append(pct_chip("Account known", hl.get("account_known_pct")))
        chips.append(pct_chip("Channel known", hl["channel_known_pct"]))
        if not hl.get("clock_known", True):
            chips.append(chip("Dates have no time of day", "warn"))
        chips.append(chip(f"Field completeness {hl['score']:.0f}/100", "ok" if hl["score"] >= 90 else "warn" if hl["score"] >= 70 else "bad"))
        st.markdown("".join(chips), unsafe_allow_html=True)
        for n in ds.notes:
            st.caption("ℹ️ " + n)
        nk = st.session_state["nav_n"]

        r1 = st.columns([1, 1.15, 1.45], gap="small")
        with r1[0].container(key="pnl_r1a"):
            if ds.ncrp:
                st.plotly_chart(C.tidy(P.action_donut(v)), width="stretch", config=PLAIN)
            else:
                st.plotly_chart(C.tidy(P.channel_donut(v, unit)), width="stretch", config=PLAIN)
        with r1[1].container(key="pnl_r1b"):
            meas = st.radio("Show", ["Records", "Complaints", "Amount"], horizontal=True, key="lay_m", label_visibility="collapsed")
            lc = P.layer_counts(ds, v)
            sel_lab = None if xf.get("layer") is None else P.LAYER_NAMES[min(int(xf["layer"]), 4)]
            ev = st.plotly_chart(C.tidy(P.layer_bars(lc, meas.lower(), unit, sel_lab)), width="stretch", on_select="rerun",
                                 selection_mode="points", key=f"layers_{nk}", config=PLAIN)
            pt = picked(ev)
            if pt and pt.get("x") in P.LAYER_NAMES:
                set_xf("layer", P.LAYER_NAMES.index(pt["x"]))
        with r1[2].container(key="pnl_r1c"):
            sct, scol = P.subcat_table(v)
            label = {"subcategory": "Sub category of complaint", "modus": "Modus operandi", "state": "Victim state"}.get(scol, "")
            st.markdown(f'<div class="pt">{label} · click a row to filter</div>', unsafe_allow_html=True)
            if sct is None or (hasattr(sct, "empty") and sct.empty):
                st.info("No sub category, modus or state column in the file.")
            else:
                sel = st.dataframe(P.style_subcat(sct, unit, ds.ncrp), width="stretch", height=P.PANEL_H - 34, on_select="rerun",
                                   selection_mode="single-row", key=f"sct_{nk}", column_config=P.SUBCAT_COLUMNS)
                if sel.selection.rows:
                    val = sct.index[sel.selection.rows[0]]
                    if val != "Grand total":
                        if scol == "state":
                            set_xf("state", val)
                        else:
                            set_xf("subcat", (scol, val))

        r2 = st.columns([1, 1.6], gap="small")
        with r2[0].container(key="pnl_r2a"):
            ev = st.plotly_chart(C.tidy(P.top_hub_bars(v, unit, show_ids)), width="stretch", on_select="rerun", selection_mode="points",
                                 key=f"top_hubs_{nk}", config=PLAIN)
            open_hub(ev)
        with r2[1].container(key="pnl_r2b"):
            st.plotly_chart(C.tidy(P.depth_donuts(P.depth_groups(ds, v, ids), ds.ncrp)), width="stretch", config=PLAIN)

        r3 = st.columns([1.3, 1], gap="small")
        with r3[0].container(key="pnl_r3a"):
            ev = st.plotly_chart(C.tidy(P.month_trend(v, unit, xf.get("period"))), width="stretch", on_select="rerun",
                                 selection_mode="points", key=f"month_{nk}", config=PLAIN)
            pt = picked(ev)
            if pt and pt.get("customdata"):
                cd = pt["customdata"]
                set_xf("period", cd[0] if isinstance(cd, (list, tuple)) else cd)
        with r3[1].container(key="pnl_r3b"):
            st.plotly_chart(C.tidy(P.hour_heat(v)), width="stretch", config=PLAIN)
        st.caption("Click a layer bar, a date bar or a table row to filter every number on this page; click a hub bar to open its profile. "
                   "Use Clear clicks above to undo.")

    with right:
        with st.container(key="hscol"):
            st.markdown(C.hotspot_head_html(10), unsafe_allow_html=True)
            metric = st.selectbox("Ranked by", list(C.HOTSPOT_OPTIONS), format_func=C.HOTSPOT_OPTIONS.get, key="hs_metric",
                                  help="Orders the 10 state sketches. Hub-linked = the victim's money reached a probable mule hub.")
            st.markdown(C.hotspot_list_html(v, unit, metric, 10, show_d), unsafe_allow_html=True)
            st.caption("Each state is scaled to fit its card, so sizes are not comparable. "
                       "These are victims' states: mule accounts carry no location in this data. Outlines are approximate, for display only.")

# ================================================================== TAB 2 · Ask ARGUS (question boxes)
elif page == PAGES[1]:
    hero("Ask ARGUS", "Pick a question in any box. Answers are worked out from the loaded file, on this computer, for the filters set above.",
         "Nothing is sent anywhere")
    if ds.ncrp:
        qctx = QN.Ctx(v, unit, show_ids, alias)
        gl = QN.GROUPS
        for i in range(0, len(gl), 2):
            cols = st.columns(2, gap="medium")
            for col, (gname, gsub, rng) in zip(cols, gl[i:i + 2]):
                with col.container(border=True, key=f"pnl_q{i}_{gname[-4:].strip()}"):
                    st.markdown(f'<div class="card-title" style="margin-bottom:2px">{gname} '
                                f'<span class="sub">· {gsub} · Q{rng.start} to Q{rng.stop - 1}</span></div>',
                                unsafe_allow_html=True)
                    qn = st.selectbox(gname, list(rng), index=None, format_func=lambda n: f"{n}. {QN.Q[n]}",
                                      placeholder="Choose a question...", key=f"qn_{rng.start}", label_visibility="collapsed")
                    if qn is None:
                        st.caption("The answer will appear here.")
                    else:
                        head, table, note = QN.answer(qn, qctx)
                        (st.warning if "cannot be answered" in head or "could not be worked out" in head else st.success)(head)
                        if table is not None and len(table):
                            st.dataframe(table, width="stretch", hide_index=False, height=min(38 + 35 * len(table), 330))
                        if note:
                            st.caption(note)
        st.caption("Investigative leads, not verdicts. Account numbers show as XXXX and the last 4 digits unless 'Show real account IDs' is on.")
    else:
        st.info("The 115 NCRP questions need an NCRP export (one row per account per layer, with 'Money transfer TO' columns). "
                "This file is a transfer list, so the shorter question set below is used.")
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
                            st.dataframe(table, width="stretch", hide_index=True)
        st.caption("Investigative leads, not verdicts. Based on the filters currently set.")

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
        st.markdown(P.band_html([
            ("Complaints touched", f"{kk['complaints']:,}", f"victim loss {C.money(p['victim_loss'], unit, 1)}"),
            ("Money in", C.money(kk["received"], unit, 1), f"{kk['in_txns']:,} transfers · {kk['share_of_hub_money']:.0f}% of all hub money"),
            ("Money out", C.money(kk["sent_on"], unit, 1), f"{kk['out_txns']:,} transfers · {kk['pass_through_pct']:.0f}% passed on"),
            ("Retained in account", C.money(kk["retained"], unit, 1), "money in minus money out, as per the file"),
            ("Unique senders", f"{kk['unique_senders']:,}", f"{kk['unique_receivers']:,} unique receivers"),
            ("Fastest pass-through", fmt_drain(kk["fastest_drain"]), f"typical {fmt_drain(p['median_gap'])}")]), unsafe_allow_html=True)
        st.markdown("")
        st.plotly_chart(C.tidy(C.hub_signals(p, s_cut)), width="stretch", config=PLAIN)
        r1 = st.columns(2)
        r1[0].plotly_chart(C.tidy(C.hub_flow(p, unit)), width="stretch", config=PLAIN)
        r1[1].plotly_chart(C.tidy(C.hub_states(p, unit)), width="stretch", config=PLAIN)
        r2 = st.columns(4)
        r2[0].plotly_chart(C.tidy(C.hub_layers(p, unit)), width="stretch", config=PLAIN)
        r2[1].plotly_chart(C.tidy(C.hub_hours(p)), width="stretch", config=PLAIN)
        r2[2].plotly_chart(C.tidy(C.hub_gaps(p)), width="stretch", config=PLAIN)
        r2[3].plotly_chart(C.tidy(C.hub_channels(p, unit)), width="stretch", config=PLAIN)
        div = C.UNITS[unit][0]
        ml = C.UNITS[unit][1]
        with st.expander("Show details · who sent money in, where it went and every transfer", expanded=False):
            t1, t2, t3 = st.tabs(["⬆️ Who sent money in", "⬇️ Where money went", "📒 Every transfer"])
            with t1:
                u = p["upstream"]
                st.dataframe(pd.DataFrame({"Sender": u["Sender"], "Is another hub": u["is_hub"].map({True: "Yes", False: ""}),
                                           "Transfers": u["transfers"], f"Amount ({ml})": (u["money"] / div).round(2)}), width="stretch", hide_index=True, height=320)
            with t2:
                d = p["downstream"]
                st.dataframe(pd.DataFrame({"Receiver": d["Receiver"], "Is another hub": d["is_hub"].map({True: "Yes", False: ""}),
                                           "Transfers": d["transfers"], f"Amount ({ml})": (d["money"] / div).round(2)}), width="stretch", hide_index=True, height=320)
            with t3:
                L = p["ledger"].copy()
                L["Amount"] = (L["Amount"] / div).round(3)
                L = L.rename(columns={"Amount": f"Amount ({ml})"})
                st.dataframe(L, width="stretch", hide_index=True, height=360)
                csv_name = f"argus_{p['display']}_transfers.csv"
                dl = st.columns([1, 1, 2])
                dl[0].download_button("Download this hub's transfers (CSV)", L.to_csv(index=False).encode("utf-8-sig"), csv_name, "text/csv")
                u_t = pd.DataFrame({"Sender": u["Sender"], "Is another hub": u["is_hub"].map({True: "Yes", False: ""}),
                                    "Transfers": u["transfers"], f"Amount ({ml})": (u["money"] / div).round(2)})
                d_t = pd.DataFrame({"Receiver": d["Receiver"], "Is another hub": d["is_hub"].map({True: "Yes", False: ""}),
                                    "Transfers": d["transfers"], f"Amount ({ml})": (d["money"] / div).round(2)})
                tspan = L["Time"].dropna()
                hub_dates = f"{file_date_range()} (whole file)" + (f"; this hub's transfers {_d(tspan.min())} to {_d(tspan.max())}" if len(tspan) else "")
                hub_facts = (f"Rank {p['rank']} of {p['n_hubs']} probable hubs · hub score {p['score']:.1f} · flagged because "
                             f"{' and '.join(p['reasons']) or 'of the current cut-offs'}",
                             f"Complaints touched {kk['complaints']:,} · victim loss {C.money(p['victim_loss'], unit, 1)}",
                             f"Money in {C.money(kk['received'], unit, 1)} ({kk['in_txns']:,} transfers) · money out "
                             f"{C.money(kk['sent_on'], unit, 1)} ({kk['out_txns']:,} transfers, {kk['pass_through_pct']:.0f}% passed on) · "
                             f"retained in account {C.money(kk['retained'], unit, 1)}",
                             f"Unique senders {kk['unique_senders']:,} · unique receivers {kk['unique_receivers']:,} · fastest pass-through "
                             f"{fmt_drain(kk['fastest_drain'])} · typical {fmt_drain(p['median_gap'])}")
                hub_key = f"{source_label}|{p['hub_id']}|{show_ids}|{unit}|{s_cut}|{c_cut}"
                dl[1].download_button("Download PDF", hub_pdf(p, hub_key, (("Who sent money in", u_t), ("Where money went", d_t),
                                                                           ("Every transfer", L)),
                                                              source_label, hub_dates, tuple(filters_used(whole_file=True)), hub_facts, unit, NOW_MIN),
                                      pdf_name(csv_name), "application/pdf", key="pdf_hub")
        if show_ids:
            st.warning("Real account IDs are on screen and in downloads. Handle under your organisation's data policy.")
    else:
        hero("Hub map & details", f"{k['hubs']:,} probable mule hubs · click a bubble, a bar or a table row to open a hub's profile",
             "Investigative leads, not verdicts")
        first_seen = DM.first_complaints(ds.hops, ds.complaints) if profile is not None else {}
        if profile is not None:
            st.info(DM.summary(v["hubs"]["hub_label"].tolist(), DM.statuses(v["hubs"]["account_id"], profile, first_seen)))
        sel_hub = st.session_state.get("hub_sel") if st.session_state.get("hub_sel") in alias else None
        st.markdown(
            '<div class="howto" style="color:#EAF0FF;background:rgba(255,255,255,.035);'
            'border:1px solid rgba(160,180,230,.18);border-radius:10px;padding:10px 14px;margin:4px 0 8px">'
            '<b style="color:#F5C451">How to read this</b><br>'
            'Each bubble is one account. <b>Further right</b> = more complaints point to it; <b>higher</b> = stronger mule-hub '
            'pattern; <b>bigger</b> = more money received.<br>'
            '<b style="color:#FF6B6B">Top-right = check first</b> (the Priority triage zone beyond the dashed lines). Colour is the '
            'hub score: red 75+, amber 50 to 74, grey under 50. These are investigative leads to check, not findings.</div>',
            unsafe_allow_html=True)
        tg = st.columns([1.5, 1.1, 1.4], vertical_alignment="center")
        log_x = tg[0].toggle("Log scale on complaints (spreads out crowded bubbles)", value=True, key="hub_log",
                             help="On a log scale each step right is a multiple (1, 2, 5, 10, 20...), so the many accounts with "
                                  "a few complaints no longer pile up in one corner.")
        with tg[1].popover("⚙️ Chart settings: dashed lines", width="stretch"):
            score_line = st.number_input("Hub score line", 0, 100, 60, 5, key="hub_score_line",
                                         help="Horizontal dashed line. Above it = stronger mule-hub pattern.")
            comp_line = st.number_input("Complaints line", 1, 100000, 50, 5, key="hub_comp_line",
                                        help="Vertical dashed line. Right of it = more complaints point to the account.")
            st.caption("These only move the chart lines and the Priority triage zone. The hub rule itself uses the sidebar cut-offs.")
        n_zero = int((v["hubs"]["complaints"] <= 0).sum()) if len(v["hubs"]) else 0
        if sel_hub:
            if tg[2].button(f"✕ Clear highlight ({sel_hub if show_ids else alias[sel_hub]})", key="hub_sel_clear"):
                st.session_state["hub_sel"] = None
                st.rerun()
        elif n_zero:
            tg[2].caption(f"{n_zero:,} hubs with no complaint in the current filters are not plotted.")
        ev2 = st.plotly_chart(C.tidy(C.hub_bubble(v, show_ids, score_line, comp_line, log_x, unit, sel_hub)), width="stretch",
                              on_select="rerun", selection_mode="points", key=f"bubble_{st.session_state['nav_n']}", config=PLAIN)
        open_hub(ev2)
        mid = st.columns([40, 35, 25], gap="medium")
        head = '<div class="sec-t">{}</div><div class="sec-s">{}</div>'
        with mid[0]:
            out_note = "thin bar = sent on" if C.has_outbound(v["hubs"]) else "outbound trail not in file"
            st.markdown(head.format(f"Top 10 hubs by money received ({C.UNITS[unit][1]})",
                                    f"Colour = hub score, as on the map · {out_note} · click a bar"), unsafe_allow_html=True)
            ev3 = st.plotly_chart(C.tidy(C.hub_money_bars(v, unit, show_ids, sel_hub)), width="stretch", on_select="rerun",
                                  selection_mode="points", key=f"hubbars_{st.session_state['nav_n']}", config=PLAIN)
            open_hub(ev3)
        with mid[1]:
            st.markdown(head.format("What drove the score",
                                    ("The selected hub and the next 4" if sel_hub else "Top 5 hubs by score")
                                    + " · the scorer's own three parts"), unsafe_allow_html=True)
            ev4 = st.plotly_chart(C.tidy(C.hub_score_parts(v, show_ids, sel_hub)), width="stretch", on_select="rerun",
                                  selection_mode="points", key=f"hubparts_{st.session_state['nav_n']}", config=PLAIN)
            open_hub(ev4)
            st.caption("Money received is not part of the hub score; it is the bubble size and the bars on the left.")
        with mid[2]:
            st.markdown(head.format("Hub tiers", f"All {len(v['hubs']):,} hubs by hub score"), unsafe_allow_html=True)
            st.plotly_chart(C.tidy(C.hub_tiers(v)), width="stretch", config=PLAIN, key=f"hubtiers_{st.session_state['nav_n']}")
        st.markdown('<div class="note">Each row is an <b>investigative lead</b>: an account whose pattern matches the mule-hub rule. '
                    'It is not a finding that the account holder committed an offence.</div>', unsafe_allow_html=True)
        with st.expander(f"Show details · hub leads table ({len(v['hubs']):,} hubs) · click a row to open a hub", expanded=profile is not None):
            h = v["hubs"].copy()
            n_out = int((~h["in_view"]).sum())
            if n_out and not st.toggle(f"Also show the {n_out:,} hubs with no complaint in the current filters", key="hub_all"):
                h = h[h["in_view"]]
            div = C.UNITS[unit][0]
            out = pd.DataFrame({
                "Hub": h["hub_label"], "Hub score": h["mule_hub_score"].round(1),
                DM.COLUMN: DM.statuses(h["account_id"], profile, first_seen), "Complaints (in view)": h["complaints"],
                "Complaints (whole file)": h["complaints_all"],
                "Unique senders": h["fan_in_unique_count"], f"Received ({C.UNITS[unit][1]})": (h["received"] / div).round(2),
                f"Sent on ({C.UNITS[unit][1]})": (h["sent_on"] / div).round(2), "Fastest pass-through": h["min_drain_seconds"].map(fmt_drain)})
            if show_ids:
                out.insert(1, "Account ID", h["account_id"])
            outbound = C.has_outbound(h) or h["min_drain_seconds"].notna().any()
            grey_cols = [f"Sent on ({C.UNITS[unit][1]})", "Fastest pass-through"]
            cap = st.columns([3, 2], vertical_alignment="center")
            cap[0].caption("Click a row to highlight that hub in the charts above and open its profile. "
                           "Search: the magnifier at the table's top right.")
            if not outbound:
                cap[1].markdown('<div style="text-align:right"><span class="pill">'
                                'Outbound trail not in file · "Sent on" and "Fastest pass-through" greyed</span></div>',
                                unsafe_allow_html=True)
            shown = out
            if not outbound:            # every 'sent on' is 0 and every pass-through is n/a: grey them so it does not look broken
                fl = [c for c in out.columns if out[c].dtype.kind == "f"]
                shown = out.style.format(precision=2, subset=fl).set_properties(subset=grey_cols, **{"color": "#6E7FA8"})
            sel = st.dataframe(shown, width="stretch", hide_index=True, height=480, on_select="rerun", selection_mode="single-row",
                               key=f"hubtable_{st.session_state['nav_n']}")
            if sel.selection.rows:
                st.session_state["hub_open"] = st.session_state["hub_sel"] = h.iloc[sel.selection.rows[0]]["account_id"]
                st.rerun()
            dl = st.columns([1, 1, 3])
            dl[0].download_button("Download this table (CSV)", out.to_csv(index=False).encode("utf-8-sig"), "argus_hub_leads.csv", "text/csv")
            left_out = len(v["hubs"]) - len(out)
            lead_facts = (f"{len(out):,} probable mule hubs listed" + (f" ({left_out:,} with no complaint in these filters left out)" if left_out else "")
                          + f" · {k['complaints']:,} complaints in view",)
            dl[1].download_button("Download PDF", leads_pdf(out, source_label, view_date_range(), tuple(filters_used()), lead_facts,
                                                            C.UNITS[unit][1], NOW_MIN),
                                  "argus_hub_leads.pdf", "application/pdf", key="pdf_leads")
            if show_ids:
                st.warning("Real account IDs are on screen and in this download. Handle under your organisation's data policy.")

# ================================================================== TAB 4 · Money flow & checks
elif page == PAGES[3]:
    hero("Money flow & checks", "Where the money goes, how fast hubs move it, and whether the amounts look natural")
    st.plotly_chart(C.tidy(C.sankey(v, unit)), width="stretch", config=PLAIN)
    if ds.ncrp:
        st.caption("Flows exist only where the file records 'Money transfer TO'. " + QN.answer(50, QN.Ctx(v, unit))[0])
    r = st.columns(3)
    r[0].plotly_chart(C.tidy(C.top_states(v, unit)), width="stretch", config=PLAIN)
    r[1].plotly_chart(C.tidy(C.drain(v)), width="stretch", config=PLAIN)
    r[2].plotly_chart(C.tidy(C.depth(v)), width="stretch", config=PLAIN)
    st.caption("Bar colours show each value as a share of the largest one in the chart.")
    r = st.columns(2)
    r[0].plotly_chart(C.tidy(C.pareto(v, show_ids, unit)), width="stretch", config=PLAIN)
    r[1].plotly_chart(C.tidy(C.benford(v)), width="stretch", config=PLAIN)

# ================================================================== TAB 5 · Layers
elif page == PAGES[4]:
    hero("Layers", "How far the money travels from the victim, layer by layer")
    st.markdown('<div class="note">Layer 0 is the victim. Layer 1 is the first receiving (mule) account, Layers 2 and 3 are the next hops, '
                'and Other layers are hop 4 onward. Colours: grey under 40%, amber 40 to 80%, red over 80%.</div>', unsafe_allow_html=True)
    st.plotly_chart(C.tidy(C.layers_chart(v)), width="stretch", config=PLAIN)
    with st.expander("Show details · layer tables", expanded=False):
        if ds.ncrp:
            lc = P.layer_counts(ds, v)
            div_ = C.UNITS[unit][0]
            ul = C.UNITS[unit][1]
            tot_r, tot_c = max(lc["records"].sum(), 1), max(len(v["complaints"]), 1)
            st.markdown('<div class="note">From the file\'s own <b>Layers</b> column. Layer 0 is the victim\'s own account, Layer 1 the first '
                        'receiving account, and so on. Disputed amount here is added row by row, so it repeats down the layers.</div>',
                        unsafe_allow_html=True)
            st.dataframe(pd.DataFrame({
                "Layer": lc["layer"], "Records": lc["records"], "% of records": (lc["records"] / tot_r * 100).round(1),
                "Complaints reaching": lc["complaints"], "% of complaints": (lc["complaints"] / tot_c * 100).round(1),
                f"Transaction amount ({ul})": (lc["amount"] / div_).round(2), f"Disputed, row sum ({ul})": (lc["disputed"] / div_).round(2),
                f"Sent onward ({ul})": (lc["onward"] / div_).round(2)}), width="stretch", hide_index=True)
            st.markdown("##### Transfer chain rebuilt from 'Money transfer TO'")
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
        st.dataframe(sty, width="stretch", hide_index=True)
        st.caption("Accounts are distinct accounts at that layer (Layer 0 counts one victim per complaint). Money is the sum of transfers at that layer. "
                   "If the file's transfers cover only part of each complaint's loss, '% of reported loss' will look low.")

# ================================================================== TAB 6 · About & limits
else:
    hero("About & limits", "What this dashboard is, and what it is not")
    st.markdown(f"""
**What this is.** A click-and-upload view of the ARGUS mule-hub method. It uses the same signals and weights as the governed Phase 3 scorer
(fan-in {E.FAN_IN_WEIGHT}, complaints {E.COMPLAINT_WEIGHT}, speed {E.VELOCITY_WEIGHT}; hub if score ≥ {E.DEFAULT_SCORE_CUTOFF} or complaints ≥ {E.DEFAULT_COMPLAINT_CUTOFF}),
checked against that scorer on synthetic data by an automated test.

**What it is not.**
- Not an approved run. Nothing is stored, audit-chained or maker-checker approved. Official results come from the governed pipeline.
- Scores are worked out only from the accounts in the uploaded file. A full governed run sees more accounts, so an account's score and rank there can be a little different.
- Victim-side geography only. Mule accounts carry no location here, so the hotspot states are the victims' states, not where the mules sit.
- The Ask ARGUS boxes are ready-made questions answered by fixed calculations on the file. No AI service is called.
  With an NCRP export, the 115 questions in 8 groups are used; if a question needs a column the file lacks, the answer says so.
- NCRP exports: each row is one account at one layer. ARGUS links a row to the row one layer up whose "Money transfer TO"
  account (or UTR) matches it, so a "sender" exists only where the file records that onward transfer. Each victim counts as its own sender.
- The disputed amount of a complaint is counted once (its first-layer rows), never added down the layers.
- If the dates carry no time of day, pass-through speed is shown in days and the hour chart is not meaningful.
- Known limit: in such a date-only file, money forwarded on the same day reads as 0 seconds and gets the full 20 speed
  points, so the hub score can be higher than the real timing would give.
- State outlines are approximate and for display only, not survey-grade.
- Money values are as reported in the file (no reconciliation to bank ledgers).
- Output is a lead for an investigator, never a verdict on a person.

**Data handling.** Runs on this computer. The file is not saved or sent anywhere. Keep *Show real account IDs* off for any screen-share, and use real data only on an approved machine.
""")
st.markdown('<div class="foot">ARGUS · Surojit S Pal · exploration mode · leads, never verdicts</div>', unsafe_allow_html=True)
