"""ARGUS TM alerts (demo): alert engine -> mock case manager -> TM analytics dashboard -> MIS report.

Run:  streamlit run tm_app.py --server.port 8772 --server.address 127.0.0.1
or double-click ARGUS_TM_Alerts.bat. Fictional data only, built by world.py. Demo only, never for a live server.
"""
from __future__ import annotations

import os
from datetime import timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

import analytics as A
import casemgr as C
import engine as E
import mis as M
import scenarios as S
import store
import world as W

PORT = 8772
DASH_URL = "http://localhost:8765"
st.set_page_config(page_title="ARGUS | TM alerts (demo)", page_icon="📈", layout="wide", initial_sidebar_state="expanded")
st.markdown("<style>div[data-testid='stMetricValue']{font-size:1.5rem}</style>", unsafe_allow_html=True)
rs = S._rs


# =============================================================== data
def _mtime(p):
    return p.stat().st_mtime if p.exists() else 0


@st.cache_data(show_spinner="Running the alert engine on the fictional transactions (first time only)...")
def _alerts(stamp: float) -> pd.DataFrame:
    return E.load()


@st.cache_data
def _tx(stamp: float):
    return W.load()


def alerts_now() -> pd.DataFrame:
    if not (W.DATA / "alerts.csv").exists():
        if not (W.DATA / "transactions.csv").exists():
            W.build()
        E.build()
    al = _alerts(_mtime(W.DATA / "alerts.csv"))
    return C.with_status(al)


def settings() -> dict:
    if "tm_settings" not in st.session_state:
        st.session_state.tm_settings = store.settings()
    return st.session_state.tm_settings


def rebuild_engine(msg: str):
    with st.spinner(msg):
        E.build()
    st.cache_data.clear()


# =============================================================== shared bits
def banner(text: str):
    st.caption(f"🧪 {text} · **Fictional data only, demo, not a real bank system**")


def settings_sidebar(df: pd.DataFrame) -> tuple[dict, pd.DataFrame, tuple]:
    """The analyst's variable settings. Every panel recalculates when a number changes."""
    s = settings()
    sb = st.sidebar
    sb.markdown("### ⚙️ Your settings")
    sb.caption("Change any number: every panel and the MIS report follow it.")
    c1, c2 = sb.columns(2)
    s["burst_count"] = int(c1.number_input("Burst: alerts", 1, 100_000, int(s["burst_count"]), 10,
                                           help="How many alerts count as a burst"))
    s["burst_hours"] = float(c2.number_input("within hours", 0.5, 168.0, float(s["burst_hours"]), 0.5,
                                             help="Rolling window for the burst check"))
    s["value_amount"] = int(c1.number_input("High value: Rs", 1_000, 1_000_000_000, int(s["value_amount"]), 50_000,
                                            help="Cumulative amount that counts as high value"))
    s["value_hours"] = float(c2.number_input("within hours ", 0.5, 720.0, float(s["value_hours"]), 1.0,
                                             help="Rolling window for the value check"))
    with sb.expander("Above-normal rule"):
        s["normal_times"] = float(st.number_input("Times the usual rate", 1.0, 100.0, float(s["normal_times"]), 0.5))
        s["normal_min"] = int(st.number_input("At least this many alerts", 1, 10_000, int(s["normal_min"]), 1))
    sb.caption(f"Now: **{s['burst_count']}** alerts in **{s['burst_hours']:g} h** · **{rs(s['value_amount'])}** in "
               f"**{s['value_hours']:g} h**")
    b1, b2 = sb.columns(2)
    if b1.button("Save as my defaults", width="stretch"):
        store.save_settings(s)
        sb.success("Saved.")
    if b2.button("Reset", width="stretch"):
        st.session_state.tm_settings = dict(store.DEFAULT_SETTINGS)
        st.rerun()
    sb.markdown("### 🔎 Filters")
    lo, hi = df.created_on.min().date(), df.created_on.max().date()
    rng = sb.date_input("Alert dates", (lo, hi), lo, hi)
    d0, d1 = (rng if isinstance(rng, (tuple, list)) and len(rng) == 2 else (lo, hi))
    start, end = pd.Timestamp(d0), pd.Timestamp(d1) + pd.Timedelta(days=1)
    scen = sorted(df.scenario_name.unique(), key=lambda x: (len(x), x))
    pick = sb.multiselect("Scenarios (empty = all)", scen)
    et = sb.multiselect("Entity type (empty = all)", sorted(df.entity_type.astype(str).unique()))
    stt = sb.multiselect("Status (empty = all)", sorted(df.status.astype(str).unique()))
    return s, A.filtered(df, start, end, pick, stt, et), (start, end)


def source_picker() -> pd.DataFrame | None:
    """Where the dashboard's data comes from: the case manager's export, or a file the analyst uploads."""
    src = st.radio("Data source", ["Latest export from the case manager", "Upload an alert export (CSV or Excel)"],
                   horizontal=True, label_visibility="collapsed")
    if src.startswith("Upload"):
        up = st.file_uploader("Alert export", type=["csv", "xlsx", "xls"], label_visibility="collapsed")
        if up is None:
            st.info("Upload an alert list with the case manager's columns. At least: Alert Entity ID, Alert ID, "
                    "Scenario Name, Created On. Transaction Amount is needed for the high-value panel.")
            return None
        raw, name = A.read_file(up), up.name
    else:
        p = C.latest_export()
        if p is None:
            st.info("No export yet. Open the case manager and press **Export this list**, or press the button below.")
            if st.button("Export the whole alert list now", type="primary"):
                C.export(alerts_now(), who="analyst")
                st.rerun()
            return None
        raw, name = A.read_file(p), p.name
    df, missing, optional = A.normalise(raw)
    if missing:
        st.error("This file is missing: " + ", ".join(missing) + ". Nothing was loaded.")
        return None
    note = f"Reading **{name}**: {len(df):,} alerts"
    if "Transaction Amount" in optional:
        note += " · no Transaction Amount column, so the high-value panel is off"
    st.caption(note)
    return df


def show(df: pd.DataFrame, cols: dict, height: int | None = None, key: str | None = None):
    out = df[[c for c in cols if c in df.columns]].rename(columns=cols)
    st.dataframe(out, hide_index=True, height=height, key=key)
    return out


def window_chart(sub: pd.DataFrame, w0, w1, title: str, amount: bool = False):
    if amount:
        t = sub.drop_duplicates("txn_id")
        fig = px.scatter(t, x="created_on", y="txn_amount", color="scenario_name", hover_data=["alert_id", "txn_id"],
                         labels={"created_on": "Time", "txn_amount": "Amount (Rs)", "scenario_name": "Scenario"})
    else:
        h = sub.set_index("created_on").resample("15min").size().rename("alerts").reset_index()
        fig = px.bar(h, x="created_on", y="alerts", labels={"created_on": "Time (15-minute bars)", "alerts": "Alerts"})
    fig.add_vrect(x0=w0, x1=w1, fillcolor="red", opacity=0.12, line_width=0, annotation_text="busiest window",
                  annotation_position="top left")
    fig.update_layout(title=title, height=320, margin=dict(l=10, r=10, t=40, b=10), template="plotly_white")
    st.plotly_chart(fig)


# =============================================================== pages
def page_start():
    st.title("📈 ARGUS TM alerts: from transaction to MIS")
    banner("Walkthrough")
    st.markdown("A demo of how a transaction monitoring alert is born and analysed, in four linked parts. "
                "Everything below runs on a fictional bank.")
    st.graphviz_chart("""digraph{rankdir=LR;node[shape=box,style="rounded,filled",fillcolor="#eef3ff",fontname="Arial"];
      T[label="Transactions\\n(fictional bank)"];E[label="1 · Alert engine\\n200 scenarios"];
      C[label="2 · Case manager\\n(mock alert list)"];X[label="Export file\\n(CSV)",shape=note,fillcolor="#fff7e0"];
      D[label="3 · TM analytics\\ndashboard",fillcolor="#e5f7ec"];R[label="4 · MIS report",fillcolor="#f3ecff"];
      T->E[label="each transaction\\nchecked as it posts"];E->C[label="alert raised"];C->X[label="analyst exports"];
      X->D[label="loaded"];D->R[label="one click"];}""")
    c = st.columns(4)
    c[0].page_link(PAGES["engine"], label="1 · Alert engine", icon="⚙️")
    c[1].page_link(PAGES["case"], label="2 · Case manager (mock)", icon="🗂️")
    c[2].page_link(PAGES["dash"], label="3 · TM analytics dashboard", icon="📊")
    c[3].page_link(PAGES["mis"], label="4 · MIS report", icon="📝")

    st.subheader("Follow one transaction all the way")
    al = alerts_now()
    acc, tx = _tx(_mtime(W.DATA / "transactions.csv") + _mtime(W.DATA / "injected.csv"))
    stories = pd.read_csv(W.DATA / "stories.csv")
    s1 = tx[tx.story == "S1"]
    cand = al[al.txn_id.isin(s1.txn_id)].groupby("txn_id").size()
    example = cand[cand >= 5].index[0] if (cand >= 5).any() else (al.txn_id.iloc[0] if len(al) else None)
    if example is None:
        st.info("No alerts yet.")
        return
    tid = st.text_input("Transaction id (try any FTX number)", example)
    try:
        row, trace = E.explain(tid.strip())
    except KeyError:
        st.warning("No such transaction.")
        return
    st.markdown(f"**Step 1 · The transaction posts.** {row.ts:%d %b %Y %H:%M:%S} · account **{row.account_id}** · "
                f"{row.direction} by {row.channel} · **{rs(row.amount)}** · counterparty {row.counterparty}")
    fired = trace[trace.Result == "FIRED"]
    st.markdown(f"**Step 2 · The engine asks every scenario that applies.** {len(trace)} scenarios looked at it; "
                f"**{len(fired)} fired**.")
    tr = trace.copy()
    tr["Value found"] = tr["Value found"].map(lambda v: f"{v:,.0f}")
    tr["Limit"] = tr["Limit"].map(lambda v: f"{v:,.0f}")
    st.dataframe(tr.sort_values("Result"), hide_index=True, height=260)
    mine = al[al.txn_id == tid.strip()]
    st.markdown(f"**Step 3 · Alerts pop up in the case manager.** {len(mine)} alert(s): "
                + ", ".join(f"`{a}`" for a in mine.alert_id.head(8)) + (" ..." if len(mine) > 8 else ""))
    if len(mine):
        st.dataframe(C.screen(mine)[["Alert ID", "Scenario Name", "Summary", "Alert Score", "Status", "Received At"]],
                     hide_index=True)
        acct_alerts = al[al.entity_id == row.account_id]
        n, w0, w1 = A.busiest_window(A.secs(acct_alerts.created_on), settings()["burst_hours"])
        st.markdown(f"**Step 4 · The analyst exports the list and the dashboard ranks it.** This account drew "
                    f"**{int(n):,} alerts in its busiest {settings()['burst_hours']:g}-hour window** "
                    f"({pd.Timestamp(w0, unit='s'):%d %b %H:%M} to {pd.Timestamp(w1, unit='s'):%H:%M}), so it tops the "
                    f"burst panel when the burst setting is {settings()['burst_count']} alerts.")
        st.markdown("**Step 5 · One click writes the MIS report** with the scenario ranking, bursts and high-value accounts.")
    with st.expander("The stories planted in the fictional bank"):
        st.dataframe(stories, hide_index=True)


def page_engine():
    st.title("⚙️ 1 · Alert engine")
    banner("Alert engine simulator")
    acc, tx = _tx(_mtime(W.DATA / "transactions.csv") + _mtime(W.DATA / "injected.csv"))
    al = alerts_now()
    c = st.columns(5)
    c[0].metric("Accounts", f"{len(acc):,}")
    c[1].metric("Transactions", f"{len(tx):,}")
    c[2].metric("Scenarios in library", "200")
    c[3].metric("Scenarios that fired", al.scenario_name.nunique())
    c[4].metric("Alerts raised", f"{len(al):,}")
    st.caption(f"Period {W.START:%d %b} to {(W.END - pd.Timedelta(seconds=1)):%d %b %Y}. Each transaction is checked the "
               "moment it posts against every scenario that applies to its direction, channel and account type.")

    st.subheader("Make something happen")
    with st.form("inject"):
        k = st.selectbox("Event", list(W.INJECT_KINDS), format_func=W.INJECT_KINDS.get)
        a, b = st.columns(2)
        day = a.slider("Day of December", 1, 14, 13)
        hour = b.slider("Start hour", 0, 20, 10)
        go_ = st.form_submit_button("Inject and run the engine", type="primary")
    if go_:
        before = set(al.alert_id)
        info = W.inject(k, day, hour)
        rebuild_engine("Running the engine with the new transactions...")
        new_al = E.load()
        n_new = new_al[new_al.txn_id.str.startswith("FTX9")].merge(
            W.load()[1][["txn_id", "story"]], on="txn_id").query("story == @info['tag']")
        store.log("analyst", "event_injected", {**info, "alerts": len(n_new)})
        st.session_state.last_inject = {**info, "alerts": len(n_new), "first": str(n_new.received_at.min())}
        del before
        st.rerun()
    if "last_inject" in st.session_state:
        li = st.session_state.last_inject
        st.success(f"Injected {li['tag']}: {li['transactions']} transactions from {li['start'][:16]} on "
                   f"{len(li['accounts'])} account(s). The engine raised **{li['alerts']:,} alerts**. "
                   "Open the case manager and move the clock past that time to watch them arrive.")
        st.page_link(PAGES["case"], label="Open the case manager", icon="🗂️")
    with st.expander("Start again from the original fictional data"):
        if st.button("Rebuild the fictional bank and rerun the engine"):
            W.build()
            rebuild_engine("Rebuilding...")
            st.session_state.pop("last_inject", None)
            store.log("analyst", "data_rebuilt", {})
            st.rerun()

    st.subheader("Scenario library (200)")
    q = st.text_input("Find a scenario", placeholder="e.g. Scenario 57, UPI, dormant, 24 hours")
    lib = S.as_table()
    fired = al.scenario_name.value_counts()
    lib.insert(1, "Alerts", lib["Scenario Name"].map(fired).fillna(0).astype(int))
    if q:
        ql = q.lower().strip()
        lib = lib[lib.apply(lambda r: ql == r["Scenario Name"].lower() if ql.startswith("scenario ") else
                            ql in " ".join(map(str, r.values)).lower(), axis=1)]
    st.dataframe(lib, hide_index=True, height=380)
    fam = al.groupby("rule_family").size().sort_values().reset_index(name="alerts")
    fig = px.bar(fam, x="alerts", y="rule_family", orientation="h", labels={"rule_family": "", "alerts": "Alerts"})
    fig.update_layout(height=380, margin=dict(l=10, r=10, t=30, b=10), template="plotly_white", title="Alerts by rule family")
    st.plotly_chart(fig)


def page_case():
    st.title("🗂️ 2 · Case manager (mock)")
    banner("Mock case manager, a generic alert list built for this demo")
    al = alerts_now()
    lo, hi = al.received_at.min(), al.received_at.max()
    c1, c2, c3 = st.columns([2, 1, 1])
    day = c1.slider("Simulated clock: show alerts received up to", lo.floor("h").to_pydatetime(),
                    hi.ceil("h").to_pydatetime(), hi.ceil("h").to_pydatetime(), timedelta(hours=1),
                    format="DD MMM HH:mm")
    clock = pd.Timestamp(day)
    seen = al[al.received_at <= clock]
    last_hour = seen[seen.received_at > clock - pd.Timedelta(hours=1)]
    c2.metric("Alerts on screen", f"{len(seen):,}")
    c3.metric("Arrived in the last hour", f"{len(last_hour):,}")
    f1, f2, f3 = st.columns([2, 1, 1])
    q = f1.text_input("Search", placeholder="Account, alert id, Scenario 57, transaction id, analyst")
    stt = f2.multiselect("Status", C.STATUSES, default=[])
    only_new = f3.toggle("Only the last hour", value=False)
    shown = C.search(seen, q)
    if stt:
        shown = shown[shown.status.isin(stt)]
    if only_new:
        shown = shown[shown.received_at > clock - pd.Timedelta(hours=1)]
    st.dataframe(C.screen(shown).head(2000), hide_index=True, height=380)
    st.caption(f"{len(shown):,} alerts match" + (" (first 2,000 shown; the export has them all)" if len(shown) > 2000 else ""))

    e1, e2, e3 = st.columns(3)
    if e1.button("⬇️ Export this list", type="primary", width="stretch",
                 help="Saves the list as shown (search, filters, clock) for the analytics dashboard"):
        p = C.export(shown)
        st.session_state.last_export = (p.name, len(shown))
    e2.download_button("Download CSV", C.screen(shown).to_csv(index=False).encode(), "alert_list.csv", "text/csv",
                       width="stretch")
    e3.download_button("Download Excel", C.excel_bytes(shown.head(50_000)), "alert_list.xlsx", width="stretch")
    if "last_export" in st.session_state:
        n, r = st.session_state.last_export
        st.success(f"Exported {r:,} alerts to {n}. The analytics dashboard reads the latest export.")
        st.page_link(PAGES["dash"], label="Open the TM analytics dashboard", icon="📊")

    st.subheader("Open one alert")
    if shown.empty:
        return
    aid = st.selectbox("Alert", shown.alert_id.head(500), format_func=lambda a: f"{a} · " + " · ".join(
        shown.loc[shown.alert_id == a, ["entity_id", "scenario_name", "status"]].iloc[0].astype(str)))
    r = shown[shown.alert_id == aid].iloc[0]
    a, b = st.columns([3, 2])
    a.markdown(f"**{r.alert_id}** · {r.scenario_name} · score **{r.alert_score}** · {r.status} · {r.assignee}\n\n"
               f"**What fired:** {r.summary}\n\n**What the scenario checks:** {r.scenario_description}\n\n"
               f"**Transaction:** {r.txn_id} · {r.direction} by {r.channel} · {rs(r.txn_amount)} · "
               f"created {r.created_on:%d %b %H:%M:%S}, received {r.received_at:%H:%M:%S}")
    other = al[al.entity_id == r.entity_id]
    a.markdown(f"**This account:** {r.entity_id} ({r.entity_type}, {r.segment}) has {len(other):,} alerts from "
               f"{other.scenario_name.nunique()} scenarios in the period.")
    if r.remark:
        a.info(f"Remark: {r.remark}")
    with b.form("act"):
        new = st.selectbox("Your action", C.STATUSES, index=C.STATUSES.index(r.status) if r.status in C.STATUSES else 0)
        rem = st.text_area("Remark (needed to close or escalate, at least 15 characters)")
        who = st.text_input("Analyst", "Analyst 01")
        if st.form_submit_button("Save action", type="primary"):
            try:
                C.act(r.alert_id, new, rem, who)
                st.success("Saved and written to the audit trail.")
                st.rerun()
            except ValueError as ex:
                st.error(str(ex))


def page_dash():
    st.title("📊 3 · TM analytics dashboard")
    banner("Analyst's analytics on the exported alert list")
    df = source_picker()
    if df is None:
        return
    s, f, (start, end) = settings_sidebar(df)
    st.session_state.tm_view = (f, start, end)
    if f.empty:
        st.warning("No alerts for these filters.")
        return
    k = A.kpis(f)
    b_sc = A.bursts(f, "scenario", s["burst_hours"], s["burst_count"])
    b_ac = A.bursts(f, "account", s["burst_hours"], s["burst_count"])
    has_amt = f.txn_amount.notna().any()
    hv = A.high_value(f, s["value_hours"], s["value_amount"]) if has_amt else pd.DataFrame()
    rank = A.scenario_ranking(f, s["burst_hours"], s["normal_times"], s["normal_min"], start, end)
    m = st.columns(7)
    m[0].metric("Alerts", f"{k['alerts']:,}")
    m[1].metric("Scenarios fired", k["scenarios"])
    m[2].metric("Accounts", f"{k['accounts']:,}")
    m[3].metric("Open", f"{k['open']:,}")
    m[4].metric("False positive %", k["false_positive_rate"] if k["false_positive_rate"] is not None else "-")
    m[5].metric(f"Bursts ({s['burst_count']} in {s['burst_hours']:g} h)", f"{len(b_sc)} sc · {len(b_ac)} acc")
    m[6].metric(f"High value ({rs(s['value_amount'])})", len(hv) if has_amt else "-")

    t = st.tabs(["🏆 Scenario ranking", "🔥 Bursts", "💰 High value", "👤 Accounts", "🔎 Search and drill-down",
                 "⏱️ Ageing and workload"])
    with t[0]:
        st.caption(f"Ranked by alerts. **Above normal** = busiest {s['burst_hours']:g}-hour window is at least "
                   f"{s['normal_times']:g} times the scenario's usual {s['burst_hours']:g} hours, with at least "
                   f"{s['normal_min']} alerts.")
        top = rank.head(20).copy()
        top["flag"] = top.above_normal.map({True: "Above normal", False: "Normal"})
        fig = px.bar(top, x="scenario_name", y="alerts", color="flag", hover_data=["accounts", "peak_window", "times_usual"],
                     color_discrete_map={"Above normal": "#d6455d", "Normal": "#6b8bd6"},
                     labels={"scenario_name": "", "alerts": "Alerts", "flag": ""})
        fig.update_layout(height=340, margin=dict(l=10, r=10, t=10, b=10), template="plotly_white")
        st.plotly_chart(fig)
        show(rank, {"rank": "Rank", "scenario_name": "Scenario", "alerts": "Alerts", "accounts": "Accounts hit",
                    "alerts_per_account": "Alerts per account", "amount": "Amount (Rs, each txn once)",
                    "avg_score": "Avg score", "open": "Open", "peak_window": f"Busiest {s['burst_hours']:g} h",
                    "peak_start": "Busiest from", "usual_window": f"Usual {s['burst_hours']:g} h",
                    "times_usual": "x usual", "above_normal": "Above normal", "description": "What it checks"}, 420)
    with t[1]:
        by = st.radio("Burst by", ["Scenario", "Account", "Account and scenario"], horizontal=True)
        key = {"Scenario": "scenario", "Account": "account", "Account and scenario": "pair"}[by]
        b = {"scenario": b_sc, "account": b_ac}.get(key)
        if b is None:
            b = A.bursts(f, "pair", s["burst_hours"], s["burst_count"])
        st.caption(f"Every {by.lower()} with **{s['burst_count']} or more alerts inside any {s['burst_hours']:g}-hour "
                   "window** (the window slides, so a burst across a clock hour is not split).")
        if b.empty:
            st.info("Nothing crosses the burst setting. Lower the alert count or widen the hours in the sidebar.")
        else:
            show(b, {"entity_id": "Account", "scenario_name": "Scenario", "alerts_in_window": "Alerts in window",
                     "window_start": "From", "window_end": "To", "accounts": "Accounts in window",
                     "scenarios": "Scenarios in window", "open": "Open in window", "alerts_total": "Alerts in period"}, 300)
            labels = [" · ".join(str(x) for x in r) for r in b[[c for c in ("entity_id", "scenario_name") if c in b]].values]
            i = st.selectbox("See one on a timeline", range(len(b)), format_func=lambda j: labels[j])
            r = b.iloc[i]
            sub = f
            if "entity_id" in b:
                sub = sub[sub.entity_id == r.entity_id]
            if "scenario_name" in b:
                sub = sub[sub.scenario_name == r.scenario_name]
            window_chart(sub, r.window_start, r.window_end, f"{labels[i]}: {r.alerts_in_window:,} alerts in the window")
    with t[2]:
        if not has_amt:
            st.info("This export has no Transaction Amount column, so the value check cannot run.")
        else:
            dsel = st.radio("Direction", ["All", "Credits", "Debits"], horizontal=True)
            h = hv if dsel == "All" else A.high_value(f, s["value_hours"], s["value_amount"], "CR" if dsel == "Credits" else "DR")
            st.caption(f"Accounts whose alerted transactions add up to **{rs(s['value_amount'])} or more inside any "
                       f"{s['value_hours']:g}-hour window**. Each transaction counts once, even if it fired several scenarios.")
            if h.empty:
                st.info("No account crosses the amount. Lower it or widen the hours.")
            else:
                hh = h.copy()
                hh["amount_in_window"] = hh.amount_in_window.map(rs)
                show(hh, {"entity_id": "Account", "entity_type": "Entity type", "amount_in_window": "Amount in window",
                          "window_start": "From", "window_end": "To", "txns_in_window": "Transactions",
                          "alerts": "Alerts", "scenarios": "Scenarios", "top_scenario": "Top scenario", "open": "Open"}, 300)
                acct = st.selectbox("See one account's transactions", h.entity_id.head(200))
                r = h[h.entity_id == acct].iloc[0]
                window_chart(f[f.entity_id == acct], r.window_start, r.window_end,
                             f"{acct}: {rs(r.amount_in_window)} in the window", amount=True)
    with t[3]:
        ar = A.account_ranking(f)
        if has_amt:
            ar["amount"] = ar.amount.map(lambda v: rs(v) if v == v else "")
        show(ar, {"rank": "Rank", "entity_id": "Account", "entity_type": "Entity type", "alerts": "Alerts",
                  "scenarios": "Scenarios", "avg_score": "Avg score", "open": "Open", "amount": "Amount (each txn once)",
                  "first": "First alert", "last": "Last alert"}, 460)
    with t[4]:
        q = st.text_input("Search an account, alert id, transaction id or scenario (e.g. 57 or Scenario 57)")
        hit = A.search(f, q)
        if q and hit.empty:
            st.warning("Nothing found in the filtered alerts.")
        elif not hit.empty:
            c = st.columns(4)
            c[0].metric("Alerts", f"{len(hit):,}")
            c[1].metric("Accounts", hit.entity_id.nunique())
            c[2].metric("Scenarios", hit.scenario_name.nunique())
            c[3].metric("Amount (each txn once)", rs(hit.drop_duplicates("txn_id").txn_amount.sum()) if has_amt else "-")
            fig = px.scatter(hit, x="created_on", y="scenario_name", color="status",
                             size=hit.txn_amount.fillna(0).clip(lower=1) ** 0.5 if has_amt else None,
                             hover_data=["alert_id", "entity_id", "summary"],
                             labels={"created_on": "Time", "scenario_name": "", "status": "Status"})
            fig.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10), template="plotly_white")
            st.plotly_chart(fig)
            st.dataframe(C.screen(hit), hide_index=True, height=320)
    with t[5]:
        a, b = st.columns(2)
        ag = A.ageing(f)
        fig = px.bar(ag, x="age", y="open_alerts", labels={"age": "Open alerts aged", "open_alerts": "Alerts"})
        fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10), template="plotly_white",
                          title="Open alerts by age (turnaround check)")
        a.plotly_chart(fig)
        wl = f[f.is_open].groupby("assignee").size().sort_values().reset_index(name="open")
        fig = px.bar(wl, x="open", y="assignee", orientation="h", labels={"assignee": "", "open": "Open alerts"})
        fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10), template="plotly_white", title="Open alerts by analyst")
        b.plotly_chart(fig)
        stt = f.status.value_counts().reset_index()
        stt.columns = ["Status", "Alerts"]
        st.dataframe(stt, hide_index=True)
    st.page_link(PAGES["mis"], label="Make the MIS report from this view", icon="📝")


def page_mis():
    st.title("📝 4 · MIS report")
    banner("One-click MIS from the analytics view")
    if "tm_view" not in st.session_state:
        st.info("Open the TM analytics dashboard first: the report uses its data, filters and settings.")
        st.page_link(PAGES["dash"], label="Open the TM analytics dashboard", icon="📊")
        return
    f, start, end = st.session_state.tm_view
    s = settings()
    st.caption(f"{len(f):,} alerts, {start:%d %b} to {(end - pd.Timedelta(days=1)):%d %b %Y} · burst {s['burst_count']} in "
               f"{s['burst_hours']:g} h · high value {rs(s['value_amount'])} in {s['value_hours']:g} h")
    if st.button("Make the MIS report", type="primary"):
        with st.spinner("Writing the report..."):
            st.session_state.mis_out = M.make(f, dict(s), start, end)
    out = st.session_state.get("mis_out")
    if out:
        st.subheader("Summary (written offline from the numbers)")
        for p in out["summary"]:
            st.markdown("- " + p)
        if out.get("ai"):
            st.subheader("AI-written summary (Claude Code)")
            st.info(out["ai"])
        c = st.columns(3)
        c[0].download_button("Report (HTML, print to PDF)", out["html"].read_bytes(), out["html"].name, "text/html",
                             width="stretch")
        if out.get("docx"):
            c[1].download_button("Report (Word)", out["docx"].read_bytes(), out["docx"].name, width="stretch")
        else:
            c[1].caption("Word needs python-docx (optional).")
        c[2].download_button("Annex (Excel)", out["xlsx"].read_bytes(), out["xlsx"].name, width="stretch")
        st.caption(f"Also saved in tm_alerts\\reports\\ as {out['html'].name}")
    with st.expander("Optional: have Claude Code write the summary (counts and totals only)"):
        st.markdown("1. Press the button: the app saves `reports\\mis_facts_for_ai.json` with counts and totals only. "
                    "Account numbers become Account A, B, C; no alert ids.\n"
                    "2. In the `tm_alerts` folder, open a command window, type `claude`, then: "
                    "**Read CLAUDE.md and write the MIS summary.**\n"
                    "3. Come back and press **Make the MIS report** again: the AI summary is added, marked as AI-written. "
                    "All numbers in the report still come from the app.")
        if st.button("Save the facts for Claude Code"):
            p = M.save_ai_facts(M.build_facts(f, dict(s), start, end))
            st.success(f"Saved {p.name}.")


def page_how():
    st.title("ℹ️ How it works")
    p = store.HERE / "docs" / "HOW_IT_WORKS.md"
    st.markdown(p.read_text(encoding="utf-8") if p.exists() else "See README.md.")


def page_audit():
    st.title("🛡️ Audit trail")
    banner("Every engine run, injected event, analyst action, export and report")
    au = store.audit()
    v = au.verify()
    (st.success if v["ok"] else st.error)("Chain intact: no line has been changed or removed." if v["ok"] else
                                          f"Chain broken at line {v.get('broken_at')}.")
    rows = au.entries()[-200:][::-1]
    if rows:
        st.dataframe(pd.DataFrame([{"#": r["seq"], "When (UTC)": r["ts"], "Who": r["actor"], "What": r["event"],
                                    "Details": str(r["payload"])[:160], "Hash": r["hash"][:12]} for r in rows]),
                     hide_index=True, height=480)
    else:
        st.info("Nothing recorded yet.")


# =============================================================== navigation
_FIRST = os.environ.get("ARGUS_TM_PAGE", "start")   # automated tests open a chosen page first
PAGES = {
    "start": st.Page(page_start, title="Start here: walkthrough", icon="🧭", url_path="start", default=_FIRST == "start"),
    "engine": st.Page(page_engine, title="1 · Alert engine", icon="⚙️", url_path="engine", default=_FIRST == "engine"),
    "case": st.Page(page_case, title="2 · Case manager (mock)", icon="🗂️", url_path="case-manager", default=_FIRST == "case-manager"),
    "dash": st.Page(page_dash, title="3 · TM analytics dashboard", icon="📊", url_path="analytics", default=_FIRST == "analytics"),
    "mis": st.Page(page_mis, title="4 · MIS report", icon="📝", url_path="mis", default=_FIRST == "mis"),
    "how": st.Page(page_how, title="How it works", icon="ℹ️", url_path="how", default=_FIRST == "how"),
    "audit": st.Page(page_audit, title="Audit trail", icon="🛡️", url_path="audit", default=_FIRST == "audit"),
}
nav = st.navigation({"Demo flow": [PAGES[k] for k in ("start", "engine", "case", "dash", "mis")],
                     "Help and control": [PAGES["how"], PAGES["audit"]]})
sb = st.sidebar
sb.markdown("## 📈 ARGUS TM alerts")
sb.caption("Demo · fictional bank · nothing leaves this computer")
sb.link_button("🛰️ Back to ARGUS dashboard ↗", DASH_URL, width="stretch")
nav.run()
