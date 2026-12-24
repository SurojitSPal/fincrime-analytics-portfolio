"""ARGUS TM alerts (demo): alert engine -> mock case manager -> TM analytics dashboard -> MIS report.

Run:  streamlit run tm_app.py --server.port 8772 --server.address 127.0.0.1
or double-click ARGUS_TM_Alerts.bat. Fictional data only, built by world.py. Demo only, never for a live server.
"""
from __future__ import annotations

import os
from datetime import timedelta

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

import analytics as A
import casemgr as C
import engine as E
import mis as M
import scenarios as S
import store
import watch as WT
import world as W
import look as LOOK

PORT = 8772
DASH_URL = "http://localhost:8765"
st.set_page_config(page_title="ARGUS | TM alerts (demo)", page_icon="📈", layout="wide", initial_sidebar_state="expanded")
LOOK.apply()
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
    al = C.with_status(_alerts(_mtime(W.DATA / "alerts.csv")))
    al["is_open"] = al.alert_status != "CLOSED"
    return al


DEMO_EMP_ID, DEMO_PASSWORD = "123", "123"     # demo login for a fictional app; not real security


@st.cache_data(show_spinner=False)
def _flags(stamp: float, n_actions: int, settings_json: str) -> pd.Series:
    import json
    return A.limit_flags(alerts_now(), json.loads(settings_json))


def flagged(al: pd.DataFrame) -> pd.Series:
    """Which of the analyst's entered limits each alert breaks: dashboard checks and threshold watches."""
    import json
    s = settings()
    f = _flags(_mtime(W.DATA / "alerts.csv"), len(store.read("actions.jsonl")), json.dumps(s, sort_keys=True))
    f = f.reindex(al.index).fillna("") if len(f) else pd.Series("", index=al.index)
    clock = st.session_state.get("live_clock")
    for row in st.session_state.get("watch_rows", []):
        if clock is None:
            break
        r = WT.status(al, row, clock)
        if r["state"] == "breach":
            m = (al.scenario_name == row["scenario"]) & (al.received_at >= pd.Timestamp(row["start"])) & (al.received_at <= r["at"])
            f[m] = np.where(f[m] == "", "Watch breach", f[m] + " · Watch breach")
    return f


def highlight(table: pd.DataFrame):
    """Rows breaking an entered limit shown in light red, with the reason in the Limit column."""
    if "Limit" not in table or not (table["Limit"] != "").any():
        return table
    return table.style.apply(lambda r: [LOOK.LIMIT_ROW if r["Limit"] else "" for _ in r], axis=1)


def settings() -> dict:
    if "tm_settings" not in st.session_state:
        st.session_state.tm_settings = store.empty_settings()
    return st.session_state.tm_settings


def rebuild_engine(msg: str):
    with st.spinner(msg):
        E.build()
    st.cache_data.clear()


# =============================================================== shared bits
def banner(text: str):
    st.caption(f"🧪 {text} · **Fictional data only, demo, not a real bank system**")


def _num(box, label, key, help_, step=1, money=False):
    s = settings()
    v = box.number_input(label, min_value=0, value=s[key], step=step, placeholder="type a number", help=help_,
                         key=f"in_{key}")
    s[key] = None if v in (None, 0) else (int(v) if not money and float(v).is_integer() else v)
    return s[key]


def _mins(m):
    return "" if m is None else f"= {m / 60:g} h"


def settings_sidebar(df: pd.DataFrame) -> tuple[dict, pd.DataFrame, tuple]:
    """The analyst's checks. Nothing is filled in: every number and every window (in minutes) is typed by the analyst.
    A check runs only once both of its values are entered."""
    s = settings()
    sb = st.sidebar
    sb.markdown("### ⚙️ Your checks")
    sb.caption("Nothing is pre-filled. Type the numbers and the minutes; each panel runs once both of its values are in.")
    sb.markdown("**Alert burst:** a scenario or account with this many alerts or more ...")
    c1, c2 = sb.columns(2)
    _num(c1, "Alerts", "burst_count", "How many alerts count as a burst")
    _num(c2, "within minutes", "burst_minutes", "Rolling window in minutes (60 = 1 hour)")
    sb.caption(_mins(s["burst_minutes"]))
    sb.markdown("**Account spread:** one scenario hitting this many different accounts ...")
    c1, c2 = sb.columns(2)
    _num(c1, "Accounts", "spread_accounts", "How many different accounts one scenario must hit")
    _num(c2, "within minutes ", "spread_minutes", "Rolling window in minutes")
    sb.caption(_mins(s["spread_minutes"]))
    sb.markdown("**High value:** an account whose alerted transactions add up to ...")
    c1, c2 = sb.columns(2)
    _num(c1, "Amount (Rs)", "value_amount", "Cumulative amount in rupees", step=1000)
    _num(c2, "within minutes  ", "value_minutes", "Rolling window in minutes (1440 = 24 hours)")
    sb.caption(_mins(s["value_minutes"]))
    with sb.expander("Above-normal rule (uses the burst minutes)"):
        v = st.number_input("Times the usual rate", min_value=0.0, value=s["normal_times"], step=0.5,
                            placeholder="type a number", key="in_normal_times")
        s["normal_times"] = None if v in (None, 0) else float(v)
        _num(st, "At least this many alerts", "normal_min", "So 3 alerts against 0.5 are not called a spike")
    if sb.button("Clear all values", width="stretch"):
        for k in store.SETTING_KEYS:
            st.session_state.pop(f"in_{k}", None)
        st.session_state.tm_settings = store.empty_settings()
        st.rerun()
    sb.markdown("### 🔎 Filters")
    lo, hi = df.created_on.min().date(), df.created_on.max().date()
    rng = sb.date_input("Alert dates", (lo, hi), lo, hi)
    d0, d1 = (rng if isinstance(rng, (tuple, list)) and len(rng) == 2 else (lo, hi))
    start, end = pd.Timestamp(d0), pd.Timestamp(d1) + pd.Timedelta(days=1)
    scen = sorted(df.scenario_name.unique(), key=lambda x: (len(x), x))
    pick = sb.multiselect("Scenarios (empty = all)", scen)
    et = sb.multiselect("Customer type (empty = all)", sorted(df.entity_type.astype(str).unique()))
    stt = sb.multiselect("Status (empty = all)", sorted(df.status.astype(str).unique()))
    return s, A.filtered(df, start, end, pick, stt, et), (start, end)


def need(text: str):
    st.info(f"Enter {text} in the left panel to see this.", icon="✍️")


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
    elif "Transaction Id" in optional:
        note += " · no Transaction Id column, so each alert's amount is counted as its own transaction"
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
    fig.add_vrect(x0=w0, x1=w1, fillcolor=LOOK.RED, opacity=0.18, line_width=0, annotation_text="busiest window",
                  annotation_position="top left")
    fig.update_layout(title=title, height=320, margin=dict(l=10, r=10, t=40, b=10), template=LOOK.TEMPLATE)
    st.plotly_chart(fig)


# =============================================================== pages
def page_start():
    LOOK.hero("📈 ARGUS TM alerts: from transaction to MIS")
    banner("Walkthrough")
    st.markdown("A demo of how a transaction monitoring alert is born and analysed, in four linked parts. "
                "Everything below runs on a fictional bank.")
    st.graphviz_chart("""digraph{rankdir=LR;bgcolor="transparent";node[shape=box,style="rounded,filled",fillcolor="#1B2D5E",color="#2E4A8F",fontcolor="#EAF0FF",fontname="Arial"];edge[color="#9FB1DD",fontcolor="#9FB1DD",fontname="Arial"];
      T[label="Transactions\\n(fictional bank)"];E[label="1 · Alert engine\\n200 scenarios"];
      C[label="2 · Case manager\\n(mock alert list)"];X[label="Export file\\n(CSV)",shape=note,fillcolor="#3A2F12",color="#F5C451"];
      D[label="3 · TM analytics\\ndashboard",fillcolor="#123A2C",color="#4FE3A1"];R[label="4 · MIS report",fillcolor="#2A1F55",color="#A98BFF"];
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
    tid = st.text_input("Transaction Id (try any FTX number)", example)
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
        st.dataframe(C.screen(mine, main_only=True), hide_index=True)
        acct_alerts = al[al.entity_id == row.account_id]
        st.markdown(f"**Step 4 · The analyst exports the list and the dashboard ranks it.** This account drew "
                    f"**{len(acct_alerts):,} alerts from {acct_alerts.scenario_name.nunique()} scenarios** between "
                    f"{acct_alerts.created_on.min():%d %b %H:%M} and {acct_alerts.created_on.max():%d %b %H:%M}. "
                    "Type an alert count and minutes in the dashboard (for example 100 alerts in 300 minutes) and it "
                    "tops the burst panel.")
        st.markdown("**Step 5 · One click writes the MIS report** with the scenario ranking, bursts and high-value accounts.")
    with st.expander("The stories planted in the fictional bank"):
        st.dataframe(stories, hide_index=True)


def page_engine():
    LOOK.hero("⚙️ 1 · Alert engine")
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
    q = st.text_input("Find a scenario", placeholder="e.g. 57, SCN 57, UPI, dormant, 24 hours")
    lib = S.as_table()
    fired = al.scenario_name.value_counts()
    lib.insert(1, "Alerts", lib["Scenario Name"].map(fired).fillna(0).astype(int))
    if q:
        import re
        ql = q.lower().strip()
        if re.fullmatch(r"(scn|scenario)?\s*\d{1,3}", ql):
            lib = lib[lib["Scenario Name"].str.startswith(f"SCN {int(re.findall(r'[0-9]+', ql)[0])}:")]
        else:
            lib = lib[lib.apply(lambda r: ql in " ".join(map(str, r.values)).lower(), axis=1)]
    st.dataframe(lib, hide_index=True, height=380)
    fam = al.groupby("rule_family").size().sort_values().reset_index(name="alerts")
    fig = px.bar(fam, x="alerts", y="rule_family", orientation="h", labels={"rule_family": "", "alerts": "Alerts"})
    fig.update_layout(height=380, margin=dict(l=10, r=10, t=30, b=10), template=LOOK.TEMPLATE, title="Alerts by rule family")
    st.plotly_chart(fig)


def page_case():
    LOOK.hero("🗂️ 2 · Case manager (mock)")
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
    q = f1.text_input("Search", placeholder="Alert Entity Id, Alert Id, 57 or SCN 57, Transaction Id, analyst")
    stt = f2.multiselect("Disposition", C.STATUSES, default=[])
    only_new = f3.toggle("Only the last hour", value=False)
    more = f3.toggle("Show extra columns", value=False, help="Transaction Id, channel, direction, disposition, customer type")
    shown = C.search(seen, q)
    if stt:
        shown = shown[shown.status.isin(stt)]
    if only_new:
        shown = shown[shown.received_at > clock - pd.Timedelta(hours=1)]
    view = C.screen(shown, main_only=not more).head(2000)
    view.insert(0, "Limit", flagged(al).reindex(view.index).fillna(""))
    n_lim = int((view["Limit"] != "").sum())
    if n_lim:
        st.error(f"⚠️ {n_lim:,} alerts on screen break a limit you entered (dashboard checks or threshold watch). "
                 "They are shaded red.", icon="🚨")
    st.dataframe(highlight(view), hide_index=True, height=380)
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
    LOOK.hero("📊 3 · TM analytics dashboard")
    banner("Analyst's analytics on the exported alert list")
    df = source_picker()
    if df is None:
        return
    s, f, (start, end) = settings_sidebar(df)
    st.session_state.tm_view = (f, start, end)
    if f.empty:
        st.warning("No alerts for these filters.")
        return
    ok_b = store.is_set(s, "burst_count", "burst_minutes")
    ok_s = store.is_set(s, "spread_accounts", "spread_minutes")
    ok_v = store.is_set(s, "value_amount", "value_minutes")
    bh, sh, vh = store.hours(s, "burst_minutes"), store.hours(s, "spread_minutes"), store.hours(s, "value_minutes")
    has_amt = f.txn_amount.notna().any()
    k = A.kpis(f)
    b_sc = A.bursts(f, "scenario", bh, s["burst_count"]) if ok_b else None
    b_ac = A.bursts(f, "account", bh, s["burst_count"]) if ok_b else None
    spread = A.account_spread(f, sh, s["spread_accounts"]) if ok_s else None
    hv = A.high_value(f, vh, s["value_amount"]) if ok_v and has_amt else None
    rank = A.scenario_ranking(f, bh, s["normal_times"], s["normal_min"], start, end)
    m = st.columns(7)
    m[0].metric("Alerts", f"{k['alerts']:,}")
    m[1].metric("Scenarios fired", k["scenarios"])
    m[2].metric("Accounts", f"{k['accounts']:,}")
    m[3].metric("Open (CREATED)", f"{k['open']:,}")
    m[4].metric("Bursts", f"{len(b_sc)} sc · {len(b_ac)} acc" if ok_b else "not set")
    m[5].metric("Account spread", len(spread) if ok_s else "not set")
    m[6].metric("High value", len(hv) if hv is not None else "not set")
    st.caption(M.settings_line(s))

    t = st.tabs(["🏆 Scenario ranking", "🔥 Bursts", "👥 Account spread", "💰 High value", "👤 Accounts",
                 "🔎 Search and drill-down", "⏱️ Ageing and workload"])
    with t[0]:
        st.caption("Ranked by alerts, then accounts hit. Enter the burst minutes to see each scenario's busiest window "
                   "against its usual one, and the above-normal rule to flag spikes.")
        top = rank.head(20).copy()
        top["flag"] = top.above_normal.map({True: "Above normal", False: "Normal"}).fillna("Rule not set")
        fig = px.bar(top, x="scenario_name", y="alerts", color="flag", hover_data=["accounts", "peak_window", "times_usual"],
                     color_discrete_map={"Above normal": LOOK.CORAL, "Normal": LOOK.CYAN, "Rule not set": LOOK.MUTED},
                     labels={"scenario_name": "", "alerts": "Alerts", "flag": ""})
        fig.update_layout(height=340, margin=dict(l=10, r=10, t=10, b=10), template=LOOK.TEMPLATE)
        st.plotly_chart(fig)
        cols = {"rank": "Rank", "scenario_name": "Scenario Name", "alerts": "Alerts", "accounts": "Accounts hit",
                "alerts_per_account": "Alerts per account", "amount": "Amount (Rs, each txn once)",
                "avg_score": "Avg score", "open": "Open"}
        if bh:
            cols.update({"peak_window": f"Busiest {s['burst_minutes']:g} min", "peak_start": "Busiest from",
                         "usual_window": f"Usual {s['burst_minutes']:g} min", "times_usual": "x usual"})
        if store.is_set(s, "burst_minutes", "normal_times", "normal_min"):
            cols["above_normal"] = "Above normal"
        cols["description"] = "What it checks"
        show(rank, cols, 420)
    with t[1]:
        if not ok_b:
            need("**Alert burst: Alerts** and **within minutes**")
        else:
            by = st.radio("Burst by", ["Scenario", "Account", "Account and scenario"], horizontal=True)
            key = {"Scenario": "scenario", "Account": "account", "Account and scenario": "pair"}[by]
            b = {"scenario": b_sc, "account": b_ac}.get(key)
            if b is None:
                b = A.bursts(f, "pair", bh, s["burst_count"])
            st.caption(f"Every {by.lower()} with **{s['burst_count']} or more alerts inside any {s['burst_minutes']:g}-minute "
                       "window** (the window slides, so a burst across a clock hour is not split).")
            if b.empty:
                st.info("Nothing crosses these values. Try a lower alert count or more minutes.")
            else:
                show(b, {"entity_id": "Alert Entity Id", "scenario_name": "Scenario Name", "alerts_in_window": "Alerts in window",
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
        if not ok_s:
            need("**Account spread: Accounts** and **within minutes**")
        else:
            st.caption(f"Every scenario that hit **{s['spread_accounts']} or more different accounts inside any "
                       f"{s['spread_minutes']:g}-minute window**: the sign of a coordinated event, such as a fraud surge "
                       "feeding mule accounts, even when no single account looks busy.")
            if spread.empty:
                st.info("No scenario hits that many accounts in that time. Try fewer accounts or more minutes.")
            else:
                sp = spread.copy()
                sp["amount_in_window"] = sp.amount_in_window.map(lambda v: rs(v) if v == v else "")
                show(sp, {"scenario_name": "Scenario Name", "accounts_in_window": "Accounts in window",
                          "window_start": "From", "window_end": "To", "alerts_in_window": "Alerts in window",
                          "amount_in_window": "Amount in window", "open": "Open in window",
                          "accounts_total": "Accounts in period", "alerts_total": "Alerts in period"}, 300)
                sc = st.selectbox("See one scenario's accounts", spread.scenario_name)
                r = spread[spread.scenario_name == sc].iloc[0]
                sub = f[(f.scenario_name == sc) & (f.created_on >= r.window_start) & (f.created_on <= r.window_end)]
                fig = px.scatter(sub, x="created_on", y="entity_id", color="alert_status", hover_data=["alert_id", "summary"],
                                 labels={"created_on": "Time", "entity_id": "Alert Entity Id", "alert_status": "Alert Status"})
                fig.update_layout(height=max(300, 14 * sub.entity_id.nunique()), margin=dict(l=10, r=10, t=30, b=10),
                                  template=LOOK.TEMPLATE, title=f"{sc}: {r.accounts_in_window} accounts in the window")
                st.plotly_chart(fig)
    with t[3]:
        if not has_amt:
            st.info("This export has no Transaction Amount column, so the value check cannot run.")
        elif not ok_v:
            need("**High value: Amount (Rs)** and **within minutes**")
        else:
            dsel = st.radio("Direction", ["All", "Credits", "Debits"], horizontal=True)
            h = hv if dsel == "All" else A.high_value(f, vh, s["value_amount"], "CR" if dsel == "Credits" else "DR")
            st.caption(f"Accounts whose alerted transactions add up to **{rs(s['value_amount'])} or more inside any "
                       f"{s['value_minutes']:g}-minute window**. Each transaction counts once, even if it fired several scenarios.")
            if h.empty:
                st.info("No account crosses that amount. Try a lower amount or more minutes.")
            else:
                hh = h.copy()
                hh["amount_in_window"] = hh.amount_in_window.map(rs)
                show(hh, {"entity_id": "Alert Entity Id", "entity_type": "Customer type", "amount_in_window": "Amount in window",
                          "window_start": "From", "window_end": "To", "txns_in_window": "Transactions",
                          "alerts": "Alerts", "scenarios": "Scenarios", "top_scenario": "Top scenario", "open": "Open"}, 300)
                acct = st.selectbox("See one account's transactions", h.entity_id.head(200))
                r = h[h.entity_id == acct].iloc[0]
                window_chart(f[f.entity_id == acct], r.window_start, r.window_end,
                             f"{acct}: {rs(r.amount_in_window)} in the window", amount=True)
    with t[4]:
        ar = A.account_ranking(f)
        if has_amt:
            ar["amount"] = ar.amount.map(lambda v: rs(v) if v == v else "")
        show(ar, {"rank": "Rank", "entity_id": "Alert Entity Id", "entity_type": "Customer type", "alerts": "Alerts",
                  "scenarios": "Scenarios", "avg_score": "Avg score", "open": "Open", "amount": "Amount (each txn once)",
                  "first": "First alert", "last": "Last alert"}, 460)
    with t[5]:
        q = st.text_input("Search an Alert Entity Id, Alert Id, Transaction Id or scenario (57 or SCN 57)")
        hit = A.search(f, q)
        if q and hit.empty:
            st.warning("Nothing found in the filtered alerts.")
        elif not hit.empty:
            c = st.columns(4)
            c[0].metric("Alerts", f"{len(hit):,}")
            c[1].metric("Accounts", hit.entity_id.nunique())
            c[2].metric("Scenarios", hit.scenario_name.nunique())
            c[3].metric("Amount (each txn once)", rs(hit.drop_duplicates("txn_id").txn_amount.sum()) if has_amt else "-")
            fig = px.scatter(hit, x="created_on", y="scenario_name", color="alert_status",
                             size=hit.txn_amount.fillna(0).clip(lower=1) ** 0.5 if has_amt else None,
                             hover_data=["alert_id", "entity_id", "summary"],
                             labels={"created_on": "Time", "scenario_name": "", "alert_status": "Alert Status"})
            fig.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10), template=LOOK.TEMPLATE)
            st.plotly_chart(fig)
            show(hit, {c_: h_ for c_, h_ in C.COLUMNS.items() if h_ in C.MAIN_COLUMNS}, 320)
    with t[6]:
        a, b = st.columns(2)
        ag = A.ageing(f)
        fig = px.bar(ag, x="age", y="open_alerts", labels={"age": "Open alerts aged", "open_alerts": "Alerts"})
        fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10), template=LOOK.TEMPLATE,
                          title="Open alerts by age (turnaround check)")
        a.plotly_chart(fig)
        wl = f[f.is_open].groupby("assignee").size().sort_values().reset_index(name="open")
        fig = px.bar(wl, x="open", y="assignee", orientation="h", labels={"assignee": "", "open": "Open alerts"})
        fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10), template=LOOK.TEMPLATE, title="Open alerts by analyst")
        b.plotly_chart(fig)
        stt = f.status.value_counts().reset_index()
        stt.columns = ["Status", "Alerts"]
        st.dataframe(stt, hide_index=True)
    st.page_link(PAGES["mis"], label="Make the MIS report from this view", icon="📝")


def page_mis():
    LOOK.hero("📝 4 · MIS report")
    banner("One-click MIS from the analytics view")
    if "tm_view" not in st.session_state:
        st.info("Open the TM analytics dashboard first: the report uses its data, filters and settings.")
        st.page_link(PAGES["dash"], label="Open the TM analytics dashboard", icon="📊")
        return
    f, start, end = st.session_state.tm_view
    s = settings()
    st.caption(f"{len(f):,} alerts, {start:%d %b} to {(end - pd.Timedelta(days=1)):%d %b %Y} · " + M.settings_line(s))
    if not any(M.checks(s).values()):
        st.info("No check has values yet. The report will still give totals, the scenario ranking and ageing; enter "
                "values on the dashboard to add bursts, account spread and high value.")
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
    LOOK.hero("ℹ️ How it works")
    p = store.HERE / "docs" / "HOW_IT_WORKS.md"
    st.markdown(p.read_text(encoding="utf-8") if p.exists() else "See README.md.")


def page_audit():
    LOOK.hero("🛡️ Audit trail")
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


# =============================================================== analyst desk
def page_board():
    LOOK.hero("📈 Dashboard")
    banner("Numbers only, in charts")
    al = alerts_now()
    lo, hi = al.created_on.min().date(), al.created_on.max().date()
    rng = st.date_input("Alert dates", (lo, hi), lo, hi)
    d0, d1 = (rng if isinstance(rng, (tuple, list)) and len(rng) == 2 else (lo, hi))
    f = al[(al.created_on >= pd.Timestamp(d0)) & (al.created_on < pd.Timestamp(d1) + pd.Timedelta(days=1))]
    if f.empty:
        st.info("No alerts in these dates.")
        return
    k = A.kpis(f)
    m = st.columns(6)
    m[0].metric("Alerts", f"{k['alerts']:,}")
    m[1].metric("Open (CREATED)", f"{k['open']:,}")
    m[2].metric("Closed", f"{k['closed']:,}")
    m[3].metric("Accounts", f"{k['accounts']:,}")
    m[4].metric("Scenarios fired", k["scenarios"])
    m[5].metric("Amount (each txn once)", rs(k["amount"] or 0))

    def chart(fig, h=300, title=None):
        fig.update_layout(height=h, margin=dict(l=10, r=10, t=40 if title else 10, b=10), template=LOOK.TEMPLATE,
                          title=title)
        return fig
    hr = A.hourly(f)
    st.plotly_chart(chart(px.area(hr, x="created_on", y="alerts", labels={"created_on": "", "alerts": "Alerts per hour"}),
                          280, "Alerts per hour"))
    a, b, c = st.columns(3)
    ch = f.groupby("channel").size().reset_index(name="alerts").sort_values("alerts")
    a.plotly_chart(chart(px.bar(ch, x="alerts", y="channel", orientation="h", labels={"channel": "", "alerts": "Alerts"}),
                         title="Alerts by Txn Channel"))
    stt = f.alert_status.value_counts().reset_index()
    stt.columns = ["status", "alerts"]
    b.plotly_chart(chart(px.pie(stt, names="status", values="alerts", hole=0.55), title="Alert Status"))
    ct = f.entity_type.value_counts().reset_index()
    ct.columns = ["type", "alerts"]
    c.plotly_chart(chart(px.pie(ct, names="type", values="alerts", hole=0.55), title="Customer type"))
    a, b = st.columns(2)
    top = f.scenario_name.value_counts().head(10).sort_values().reset_index()
    top.columns = ["scenario", "alerts"]
    a.plotly_chart(chart(px.bar(top, x="alerts", y="scenario", orientation="h", labels={"scenario": "", "alerts": "Alerts"}),
                         340, "Top 10 scenarios"))
    fam = f.groupby("rule_family").size().sort_values().reset_index(name="alerts") if "rule_family" in f else None
    if fam is not None:
        b.plotly_chart(chart(px.bar(fam, x="alerts", y="rule_family", orientation="h",
                                    labels={"rule_family": "", "alerts": "Alerts"}), 340, "Alerts by rule family"))
    a, b, c = st.columns(3)
    amt = f.drop_duplicates("txn_id").groupby("channel").txn_amount.sum().reset_index()
    a.plotly_chart(chart(px.bar(amt, x="channel", y="txn_amount", labels={"channel": "", "txn_amount": "Rs"}),
                         title="Alerted amount by Txn Channel (each txn once)"))
    b.plotly_chart(chart(px.histogram(f, x="alert_score", nbins=20, labels={"alert_score": "Alert Score"}),
                         title="Alert Score spread"))
    ag = A.ageing(f)
    c.plotly_chart(chart(px.bar(ag, x="age", y="open_alerts", labels={"age": "", "open_alerts": "Open alerts"}),
                         title="Open alerts by age"))


def page_consolidated():
    LOOK.hero("🗃️ Alert consolidated")
    banner("Every alert in one place")
    al = alerts_now()
    lim = flagged(al)
    c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
    q = c1.text_input("Search", placeholder="Alert Entity Id, Alert Id, 57 or SCN 57, Transaction Id, analyst",
                      key="con_q")
    chs = c2.multiselect("Txn Channel", sorted(al.channel.unique()))
    sts = c3.multiselect("Alert Status", ["CREATED", "CLOSED"])
    only = c4.toggle("Only alerts breaking my limits", value=False)
    d1, d2, d3, d4 = st.columns(4)
    lo, hi = al.created_on.min().date(), al.created_on.max().date()
    rng = d1.date_input("Alert dates", (lo, hi), lo, hi, key="con_dates")
    da, db = (rng if isinstance(rng, (tuple, list)) and len(rng) == 2 else (lo, hi))
    scen = d2.multiselect("Scenarios", sorted(al.scenario_name.unique(), key=lambda x: (len(x), x)))
    amin = d3.text_input("Amount from (Rs)", placeholder="type", key="con_amin")
    amax = d4.text_input("Amount up to (Rs)", placeholder="type", key="con_amax")
    f = C.search(al, q)
    f = f[(f.created_on >= pd.Timestamp(da)) & (f.created_on < pd.Timestamp(db) + pd.Timedelta(days=1))]
    if chs:
        f = f[f.channel.isin(chs)]
    if sts:
        f = f[f.alert_status.isin(sts)]
    if scen:
        f = f[f.scenario_name.isin(scen)]
    for txt, op in ((amin, "ge"), (amax, "le")):
        try:
            v = float(txt.replace(",", "")) if txt.strip() else None
        except ValueError:
            st.warning(f"'{txt}' is not a number, so it was left out.")
            v = None
        if v is not None:
            f = f[f.txn_amount >= v] if op == "ge" else f[f.txn_amount <= v]
    if only:
        f = f[lim.reindex(f.index).fillna("") != ""]
    k = st.columns(5)
    k[0].metric("Alerts", f"{len(f):,}")
    k[1].metric("CREATED", f"{int((f.alert_status == 'CREATED').sum()):,}")
    k[2].metric("Accounts", f"{f.entity_id.nunique():,}")
    k[3].metric("Scenarios", f.scenario_name.nunique())
    k[4].metric("Breaking my limits", f"{int((lim.reindex(f.index).fillna('') != '').sum()):,}")
    mode = st.radio("Show", ["Alert list", "By scenario", "By account"], horizontal=True)
    if mode == "Alert list":
        view = C.screen(f, main_only=True).head(3000)
        view.insert(0, "Limit", lim.reindex(view.index).fillna(""))
        st.dataframe(highlight(view), hide_index=True, height=460)
        if len(f) > 3000:
            st.caption(f"First 3,000 of {len(f):,} shown; the download has them all.")
    else:
        key = "scenario_name" if mode == "By scenario" else "entity_id"
        g = f.assign(lim=lim.reindex(f.index).fillna("") != "").groupby(key).agg(
            Alerts=("alert_id", "size"), Accounts=("entity_id", "nunique"), Scenarios=("scenario_name", "nunique"),
            CREATED=("is_open", "sum"), Breaking_limits=("lim", "sum"), Avg_score=("alert_score", "mean"),
            First=("created_on", "min"), Last=("created_on", "max")).sort_values("Alerts", ascending=False).reset_index()
        g["Avg_score"] = g.Avg_score.round(1)
        g = g.rename(columns={"scenario_name": "Scenario Name", "entity_id": "Alert Entity Id",
                              "Breaking_limits": "Breaking my limits", "Avg_score": "Avg score"})
        st.dataframe(g, hide_index=True, height=460)
    e1, e2, e3 = st.columns(3)
    e1.download_button("Download CSV", C.screen(f).to_csv(index=False).encode(), "alert_consolidated.csv", "text/csv",
                       width="stretch")
    e2.download_button("Download Excel", C.excel_bytes(f.head(50_000)), "alert_consolidated.xlsx", width="stretch")
    if len(f):
        pick = e3.selectbox("Investigate", f.alert_id.head(500), index=None, placeholder="pick an Alert Id",
                            label_visibility="collapsed")
        if pick:
            st.session_state.inv_id = pick
            st.page_link(PAGES["investigate"], label=f"Open {pick} in Alert investigation", icon="🕵️")


def page_investigate():
    LOOK.hero("🕵️ Alert investigation")
    banner("One alert and its account, with the transactions behind it")
    al = alerts_now()
    q = st.text_input("Alert Id or Alert Entity Id", st.session_state.get("inv_id", ""),
                      placeholder="e.g. an RDE- alert id or an A_F_ account")
    q = q.strip()
    if not q:
        st.info("Type an Alert Id or an Alert Entity Id, or pick one in Alert consolidated.")
        return
    hit = al[al.alert_id == q]
    acct = hit.entity_id.iloc[0] if len(hit) else (q if (al.entity_id == q).any() else None)
    if acct is None:
        st.warning("No alert or account with that id.")
        return
    acc, tx = _tx(_mtime(W.DATA / "transactions.csv") + _mtime(W.DATA / "injected.csv"))
    prof = acc[acc.account_id == acct].iloc[0]
    mine = al[al.entity_id == acct].sort_values("received_at")
    t = tx[tx.account_id == acct].sort_values("ts")
    st.subheader(f"Account {acct}")
    m = st.columns(6)
    m[0].metric("Customer type", prof.entity_type)
    m[1].metric("Segment", prof.segment)
    m[2].metric("Risk rating", prof.risk_rating)
    m[3].metric("Opened", str(prof.opened_on))
    m[4].metric("Alerts", f"{len(mine):,}")
    m[5].metric("Scenarios hit", mine.scenario_name.nunique())
    m = st.columns(4)
    m[0].metric("Money in", rs(t[t.direction == "CR"].amount.sum()))
    m[1].metric("Money out", rs(t[t.direction == "DR"].amount.sum()))
    m[2].metric("Transactions", f"{len(t):,}")
    m[3].metric("Different counterparties", f"{t.counterparty.nunique():,}")
    alert_id = q if len(hit) else st.selectbox("Alert to look at", mine.alert_id[::-1])
    r = al[al.alert_id == alert_id].iloc[0]
    a, b = st.columns([3, 2])
    a.markdown(f"**{r.alert_id}** · {r.scenario_name} · Alert Score **{r.alert_score}** · {r.alert_status} "
               f"({r.status}) · {r.assignee}\n\n**Summary:** {r.summary}\n\n**What the scenario checks:** "
               f"{r.scenario_description}\n\n**Transaction:** {r.txn_id} · Txn Time {C.stamp(pd.Series([r.txn_time])).iloc[0]} · "
               f"Txn Channel {r.channel} · {r.direction} · {rs(r.txn_amount)}")
    with a.expander("Why did it fire? Every scenario that looked at this transaction"):
        try:
            _, trace = E.explain(r.txn_id)
            st.dataframe(trace.sort_values("Result"), hide_index=True, height=240)
        except KeyError:
            st.caption("Transaction not found.")
    with b.form("inv_act"):
        new = st.selectbox("Your action", C.STATUSES, index=C.STATUSES.index(r.status) if r.status in C.STATUSES else 0)
        rem = st.text_area("Remark (needed to close or escalate, at least 15 characters)")
        who = st.text_input("Analyst", st.session_state.get("tm_user", "Analyst 01"))
        if st.form_submit_button("Save action", type="primary"):
            try:
                C.act(r.alert_id, new, rem, who)
                st.success("Saved and written to the audit trail.")
                st.rerun()
            except ValueError as ex:
                st.error(str(ex))
    fig = px.scatter(t, x="ts", y="amount", color="channel", symbol="direction", hover_data=["txn_id", "counterparty"],
                     labels={"ts": "Txn Time", "amount": "Amount (Rs)", "channel": "Txn Channel"})
    fig.add_scatter(x=mine.txn_time, y=mine.txn_amount, mode="markers", name="alerted",
                    marker=dict(symbol="circle-open", size=14, color=LOOK.RED))
    fig.update_layout(height=360, margin=dict(l=10, r=10, t=30, b=10), template=LOOK.TEMPLATE,
                      title="The account's transactions (red rings = alerted)")
    st.plotly_chart(fig)
    c1, c2 = st.columns(2)
    sc = mine.scenario_name.value_counts().head(15).sort_values().reset_index()
    sc.columns = ["scenario", "alerts"]
    f1 = px.bar(sc, x="alerts", y="scenario", orientation="h", labels={"scenario": "", "alerts": "Alerts"})
    f1.update_layout(height=320, margin=dict(l=10, r=10, t=30, b=10), template=LOOK.TEMPLATE, title="Scenarios hit")
    c1.plotly_chart(f1)
    cp = t.groupby(["counterparty", "direction"]).amount.agg(["count", "sum"]).reset_index().sort_values("sum", ascending=False)
    cp["sum"] = cp["sum"].map(rs)
    c2.markdown("**Top counterparties**")
    c2.dataframe(cp.head(15).rename(columns={"counterparty": "Counterparty", "direction": "Direction", "count": "Txns",
                                             "sum": "Amount"}), hide_index=True, height=290)
    st.markdown("**All alerts on this account**")
    view = C.screen(mine, main_only=True)
    view.insert(0, "Limit", flagged(al).reindex(view.index).fillna(""))
    st.dataframe(highlight(view), hide_index=True, height=300)


def _num_text(label, value, key, help_=None):
    """Typed-only number box: text, so there are no + and - buttons. Empty means no value."""
    txt = st.text_input(label, "" if value in (None, "") else f"{value:g}", key=key, placeholder="type", help=help_,
                        label_visibility="collapsed")
    txt = (txt or "").replace(",", "").strip()
    if not txt:
        return None
    try:
        v = float(txt)
        return v if v > 0 else None
    except ValueError:
        st.caption("⚠️ numbers only")
        return None


def _clock_controls():
    al = alerts_now()
    lo, hi = al.received_at.min().floor("min"), al.received_at.max().ceil("min")
    if "live_clock" not in st.session_state:
        st.session_state.live_clock = lo
    clk = pd.Timestamp(st.session_state.live_clock)
    st.markdown(f"### 🕒 Live clock: **{clk:%d %b %Y %H:%M}**")
    a, b, c, d, e, f = st.columns([2, 1.3, 1, 1, 1, 1])
    day = a.date_input("Set the clock to a day", clk.date(), lo.date(), hi.date(), key="lc_day")
    tm = b.time_input("and time", clk.time().replace(second=0, microsecond=0), key="lc_time", step=60)
    if a.button("Set clock", key="lc_set"):
        st.session_state.live_clock = pd.Timestamp.combine(day, tm)
        st.rerun()
    for col, mins in ((c, 1), (d, 5), (e, 15), (f, 60)):
        if col.button(f"+{mins} min", key=f"lc_{mins}", width="stretch"):
            st.session_state.live_clock = clk + pd.Timedelta(minutes=mins)
            st.rerun()
    return al, clk


def page_watch():
    LOOK.hero("🎯 Threshold watch")
    banner("Your own live limits per scenario")
    st.caption("Press **+ Add row**, pick a scenario and type any of: number of alerts, amount (Rs) and time in minutes. "
               "Press **Start** to watch from the live clock. As the clock moves, the row tells you the moment one of its "
               "limits is reached first. Nothing is pre-filled.")
    al, clk = _clock_controls()
    if "watch_rows" not in st.session_state:
        st.session_state.watch_rows = WT.load_rows()
    rows = st.session_state.watch_rows
    names = [s_["name"] for s_ in S.catalogue()]
    notified = st.session_state.setdefault("watch_notified", set())
    hdr = st.columns([3, 1.2, 1.4, 1.2, 3.2, 0.9, 0.6])
    for col, h in zip(hdr, ["Scenario", "No of alerts", "Amount (Rs)", "Minutes", "Status", "", ""]):
        col.markdown(f"**{h}**")
    changed, alarms = False, []
    for i, row in enumerate(list(rows)):
        c = st.columns([3, 1.2, 1.4, 1.2, 3.2, 0.9, 0.6])
        sc = c[0].selectbox("Scenario", names, index=names.index(row["scenario"]) if row["scenario"] in names else None,
                            placeholder="choose a scenario", key=f"w_sc_{row['id']}", label_visibility="collapsed")
        with c[1]:
            na = _num_text("No of alerts", row["alerts"], f"w_n_{row['id']}")
        with c[2]:
            am = _num_text("Amount", row["amount"], f"w_a_{row['id']}")
        with c[3]:
            mi = _num_text("Minutes", row["minutes"], f"w_m_{row['id']}")
        new = {**row, "scenario": sc, "alerts": int(na) if na else None, "amount": am, "minutes": mi}
        if any(new[k] != row[k] for k in ("scenario", "alerts", "amount", "minutes")):
            new["start"] = None                      # a changed limit starts a fresh watch
            changed = True
        rows[i] = row = new
        stt = WT.status(al, row, clk)
        text = WT.describe(row, stt) if WT.ready(row) else "Pick a scenario and type at least one limit"
        if stt["state"] == "breach":
            c[4].error("🚨 " + text)
            alarms.append((row, stt))
        elif stt["state"] == "time up":
            c[4].warning("⏱️ " + text)
            alarms.append((row, stt))
        elif stt["state"] == "watching":
            c[4].info("👀 Watching since " + f"{pd.Timestamp(row['start']):%d %b %H:%M}: " + text)
        else:
            c[4].caption(text if stt["state"] == "not ready" else "Ready. Press Start.")
        if c[5].button("Restart" if row.get("start") else "Start", key=f"w_go_{row['id']}", disabled=not WT.ready(row),
                       width="stretch"):
            row["start"] = str(clk)
            notified.discard(row["id"])
            changed = True
        if c[6].button("🗑", key=f"w_rm_{row['id']}", help="Remove this row"):
            rows.pop(i)
            WT.save_rows(rows)
            st.rerun()
    if st.button("➕ Add row", type="primary"):
        rows.append(WT.new_row())
        changed = True
    if changed:
        WT.save_rows(rows)
        st.rerun()
    if alarms:
        st.subheader("Notifications")
    for row, stt in alarms:
        tag = f"{row['id']}|{row['start']}|{stt['state']}"
        if tag not in notified:
            notified.add(tag)
            st.toast(("🚨 " if stt["state"] == "breach" else "⏱️ ") + WT.describe(row, stt))
            store.log(f"analyst:{st.session_state.get('tm_user', 'analyst')}", "watch_" + stt["state"].replace(" ", "_"),
                      {"scenario": row["scenario"], "alerts": stt["alerts"], "amount": stt["amount"], "hit": stt["hit"],
                       "at": str(stt["at"]), "limits": {k: row[k] for k in ("alerts", "amount", "minutes")}})
        box = st.container(border=True)
        box.markdown(("🚨 **Limit reached.** " if stt["state"] == "breach" else "⏱️ **Time is up.** ") + WT.describe(row, stt))
        if stt["state"] == "breach" and box.button("Raise prevention alert", key=f"w_pa_{tag}", type="primary"):
            WT.raise_prevention(row, stt, st.session_state.get("tm_user", "analyst"))
            box.success("Prevention alert raised and written to the audit trail.")
    pa = WT.prevention_alerts()
    if pa:
        st.subheader("Prevention alerts raised")
        st.dataframe(pd.DataFrame([{"Raised (UTC)": p_["at"], "Analyst": p_["analyst"], "Scenario": p_["scenario"],
                                    "Trigger": p_["trigger"], "Alerts": p_["alerts"], "Amount": rs(p_["amount"]),
                                    "Reached at": p_["hit_at"][:19]} for p_ in pa[::-1]]), hide_index=True)


# =============================================================== login and header
def login_screen():
    st.markdown("<div style='height:8vh'></div>", unsafe_allow_html=True)
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        LOOK.hero("Analyst login", "Demo login for a fictional app. It is not real security.", badge="Demo")
        with st.form("login"):
            emp = st.text_input("Employee ID")
            pwd = st.text_input("Password", type="password")
            if st.form_submit_button("Log in", type="primary", width="stretch"):
                if emp.strip() == DEMO_EMP_ID and pwd == DEMO_PASSWORD:
                    st.session_state.tm_user = emp.strip()
                    store.log(f"analyst:{emp.strip()}", "login", {})
                    st.rerun()
                else:
                    st.error("Employee ID or password is not right.")


def top_bar():
    user = st.session_state.tm_user
    _, hello, out = st.columns([8, 2, 1])
    hello.markdown(f"<div class='hello'>👋 <b>Hello Mr. {user}</b></div>",
                   unsafe_allow_html=True)
    if out.button("Logout", key="logout"):
        store.log(f"analyst:{user}", "logout", {})
        for k in ("tm_user", "watch_notified"):
            st.session_state.pop(k, None)
        st.rerun()


# =============================================================== navigation
_FIRST = os.environ.get("ARGUS_TM_PAGE", "start")   # automated tests open a chosen page first
PAGES = {
    "start": st.Page(page_start, title="Start here: walkthrough", icon="🧭", url_path="start", default=_FIRST == "start"),
    "engine": st.Page(page_engine, title="1 · Alert engine", icon="⚙️", url_path="engine", default=_FIRST == "engine"),
    "case": st.Page(page_case, title="2 · Case manager (mock)", icon="🗂️", url_path="case-manager", default=_FIRST == "case-manager"),
    "dash": st.Page(page_dash, title="3 · TM analytics dashboard", icon="📊", url_path="analytics", default=_FIRST == "analytics"),
    "mis": st.Page(page_mis, title="4 · MIS report", icon="📝", url_path="mis", default=_FIRST == "mis"),
    "board": st.Page(page_board, title="Dashboard", icon="📈", url_path="dashboard", default=_FIRST == "dashboard"),
    "consolidated": st.Page(page_consolidated, title="Alert consolidated", icon="🗃️", url_path="consolidated",
                            default=_FIRST == "consolidated"),
    "investigate": st.Page(page_investigate, title="Alert investigation", icon="🕵️", url_path="investigation",
                           default=_FIRST == "investigation"),
    "watch": st.Page(page_watch, title="Threshold watch", icon="🎯", url_path="watch", default=_FIRST == "watch"),
    "how": st.Page(page_how, title="How it works", icon="ℹ️", url_path="how", default=_FIRST == "how"),
    "audit": st.Page(page_audit, title="Audit trail", icon="🛡️", url_path="audit", default=_FIRST == "audit"),
}
if "tm_user" not in st.session_state:
    login_screen()
    st.stop()
nav = st.navigation({"Demo flow": [PAGES[k] for k in ("start", "engine", "case", "dash", "mis")],
                     "Analyst desk": [PAGES[k] for k in ("board", "consolidated", "investigate", "watch")],
                     "Help and control": [PAGES["how"], PAGES["audit"]]})
top_bar()
sb = st.sidebar
sb.markdown("## 📈 ARGUS TM alerts")
sb.caption("Demo · fictional bank · nothing leaves this computer")
sb.link_button("🛰️ Back to ARGUS dashboard ↗", DASH_URL, width="stretch")
nav.run()
LOOK.foot()
