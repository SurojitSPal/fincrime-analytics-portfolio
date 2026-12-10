"""
ARGUS Phase 7 - NCRP analysis page.

Reads the ncrp_rows table (filled by ingest/load_ncrp_dump.py) with the
read-only app role and shows five views, one per tab:
1. Fraud types   - complaints and reported amount by "Sub Category of
                   Complaint", week by week, plus a district map.
2. Money trail   - at a layer you pick: held, moved on, cashed out, sent back.
3. Response time - complaint reported -> first hold, API vs Manual.
4. Mule watchlist- accounts ranked on four signals, with the reason.
5. Branch hotspots - accounts and complaints per IFSC at a layer.

Every cut-off on this page is a box or slider you set. The numbers in the
boxes when the page opens are only starting values.

By default only APPROVED batches are read (maker-checker from Phase 2/5).
Account numbers are never shown: only the last 4 digits and a short
reference taken from the fingerprint the loader stored.

Synthetic data only in the repo. Investigative leads, never verdicts.
"""
import inspect
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from db import run_query, data_loaded_at
import district_map as dm
import ncrp_analysis as na

APP_DIR = Path(__file__).resolve().parent.parent
GEO_DIR = APP_DIR / "geo"
GROUPS_FILE = APP_DIR / "config" / "ncrp_action_groups.csv"
BLUE = "#2370cd"
CHANNEL_COLOURS = {"API": "#2370cd", "Manual": "#d9822b", "Not recorded": "#8a8a8a"}
GROUP_COLOURS = {na.HELD: "#2e8b57", na.MOVED: "#d9822b", na.CASHED: "#c0392b",
                 na.SENT_BACK: "#7f7f7f", na.OTHER: "#a8a8a8", na.NONE: "#d0d0d0"}

st.set_page_config(page_title="ARGUS NCRP analysis", layout="wide")
st.title("NCRP analysis")
st.caption("Fraud types, money trail, response time, mule watchlist and branch hotspots "
           "from NCRP dumps. Investigative leads, not verdicts.")


def show_chart(fig):
    # Grow the margins to fit the axis labels, so long names are not cut off.
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    if "width" in inspect.signature(st.plotly_chart).parameters:
        st.plotly_chart(fig, width="stretch", theme=None)
    else:
        st.plotly_chart(fig, use_container_width=True, theme=None)


def money(x):
    return f"₹{x:,.0f}"


# ---------------------------------------------------------------------------
# Which batches
# ---------------------------------------------------------------------------
try:
    batches = run_query(
        "SELECT batch_id, loaded_at, row_count, dq_score, checker_status "
        "FROM ingestion_batches WHERE source_label = 'ncrp_dump_v1' ORDER BY loaded_at DESC")
except Exception as err:
    st.error("Could not read the batch list. Run ingest/load_ncrp_dump.py once (it creates "
             f"the table and the grants), then refresh. Details: {err}")
    st.stop()

if batches.empty:
    st.info("No NCRP dump loaded yet. See PHASE7_RUNBOOK.md, step 4.")
    st.stop()

include_pending = st.sidebar.checkbox(
    "Include batches not yet approved", value=False, key="ncrp_pending",
    help="Maker-checker: normally only approved batches are analysed.")
usable = batches if include_pending else batches[batches["checker_status"] == "approved"]
usable = usable[usable["checker_status"] != "rejected"]
if usable.empty:
    st.warning(f"{len(batches)} NCRP batch(es) loaded, none approved yet. Approve one in the "
               "governance page, or tick 'Include batches not yet approved' to look anyway.")
    st.stop()
if include_pending and (usable["checker_status"] == "pending").any():
    st.warning("Showing batches that are not approved yet. Do not present these numbers.")

chosen_batches = st.sidebar.multiselect(
    "Batches", usable["batch_id"].tolist(), default=usable["batch_id"].tolist(), key="ncrp_batches")
if not chosen_batches:
    st.info("Pick at least one batch.")
    st.stop()

rows = run_query(
    "SELECT ack_no, fraud_type, transaction_date, complaint_date, reported_at, state, district, "
    "account_key, account_last4, utr_key, layer, transaction_amount, disputed_amount, action, "
    "to_account_key, to_utr_key, to_amount, action_taken_at, action_by, ifsc "
    "FROM ncrp_rows WHERE batch_id = ANY(%s)", (chosen_batches,))
if rows.empty:
    st.info("These batches hold no rows.")
    st.stop()
for col in ("transaction_amount", "disputed_amount", "to_amount"):
    rows[col] = pd.to_numeric(rows[col]).astype(float)
rows["layer"] = pd.to_numeric(rows["layer"])

groups = na.load_action_groups(GROUPS_FILE)
rows = na.add_groups(rows, groups)
complaints = na.complaints_view(rows)

# ---------------------------------------------------------------------------
# Filters that apply to every tab
# ---------------------------------------------------------------------------
dated = complaints["complaint_date"].dropna()
first_day, last_day = dated.min().date(), dated.max().date()
picked = st.sidebar.date_input("Complaint date between", (first_day, last_day),
                               min_value=first_day, max_value=last_day, key="ncrp_dates")
date_from, date_to = (picked if isinstance(picked, (tuple, list)) and len(picked) == 2
                      else (first_day, last_day))
types = st.sidebar.multiselect("Fraud types (empty = all)",
                               sorted(complaints["fraud_type"].unique()), key="ncrp_types")
states = st.sidebar.multiselect("States (empty = all)",
                                sorted(complaints["state"].dropna().unique()), key="ncrp_states")

keep = complaints[(complaints["complaint_date"].dt.date >= date_from)
                  & (complaints["complaint_date"].dt.date <= date_to)]
if types:
    keep = keep[keep["fraud_type"].isin(types)]
if states:
    keep = keep[keep["state"].isin(states)]
complaints = keep
rows = rows[rows["ack_no"].isin(set(complaints["ack_no"]))]

k1, k2, k3, k4 = st.columns(4)
k1.metric("Complaints", f"{len(complaints):,}")
k2.metric("Reported amount", money(complaints["reported_amount"].sum()))
k3.metric("Accounts in trails", f"{rows['account_key'].nunique():,}")
k4.metric("Deepest layer", f"{int(rows['layer'].max()) if rows['layer'].notna().any() else 0}")
st.caption(f"Batches: {', '.join(chosen_batches)}. Complaints with an unreadable complaint "
           f"date are left out of the date filter. Page data loaded at {data_loaded_at()}.")
if complaints.empty:
    st.info("No complaints match these filters.")
    st.stop()

tab_types, tab_trail, tab_time, tab_watch, tab_branch = st.tabs(
    ["Fraud types", "Money trail", "Response time", "Mule watchlist", "Branch hotspots"])

# ---------------------------------------------------------------------------
# 1. Fraud types
# ---------------------------------------------------------------------------
with tab_types:
    c1, c2 = st.columns(2)
    n_types = complaints["fraud_type"].nunique()
    if n_types > 1:
        top_n = c1.slider("Show the top N fraud types (the rest become 'Other types')", 1,
                          n_types, min(6, n_types), key="ncrp_topn")
    else:
        top_n = 1
        c1.caption("One fraud type in this selection.")
    measure = c2.radio("Measure", ["Complaints", "Reported amount (₹)"], horizontal=True,
                       key="ncrp_measure")
    col = "complaints" if measure == "Complaints" else "reported_amount"
    weekly = na.weekly_by_type(complaints, top_n)
    fig = go.Figure()
    for ftype, part in weekly.groupby("fraud_type"):
        part = part.sort_values("week")
        fig.add_trace(go.Scatter(x=part["week"], y=part[col], mode="lines+markers", name=ftype))
    fig.update_layout(height=420, margin=dict(l=10, r=10, t=10, b=10), hovermode="x unified",
                      xaxis_title="Week starting (Monday)", yaxis_title=measure,
                      legend=dict(orientation="h", y=-0.25))
    show_chart(fig)

    totals = (complaints.groupby("fraud_type")
              .agg(Complaints=("ack_no", "nunique"), **{"Reported amount (₹)": ("reported_amount", "sum")})
              .sort_values("Complaints", ascending=False).reset_index()
              .rename(columns={"fraud_type": "Fraud type"}))
    st.dataframe(totals, hide_index=True,
                 column_config={"Reported amount (₹)": st.column_config.NumberColumn(format="%.0f")})

    st.subheader("Where these complaints come from")
    st.caption("Same district outlines and renamed-district list as the District map page, "
               "for the fraud types picked in the sidebar.")
    places = complaints.rename(columns={
        "ack_no": "complaint_id", "complaint_date": "reported_date", "state": "victim_state",
        "district": "victim_district", "reported_amount": "total_amount_lost"})
    places = dm.clean_places(places[["complaint_id", "reported_date", "victim_state",
                                     "victim_district", "total_amount_lost"]])
    geo = dm.load_map(GEO_DIR / "india_districts_2011.geojson")
    state_alias, district_alias = dm.load_aliases(GEO_DIR / "district_name_aliases.csv")
    matches = dm.match_to_map(places[["victim_state", "victim_district"]].drop_duplicates(),
                              geo, state_alias, district_alias)
    placed = places.merge(matches, on=["victim_state", "victim_district"], how="left")
    per = (placed[placed["map_id"].notna()]
           .groupby(["map_id", "map_state", "map_district"])
           .agg(complaints=("complaint_id", "nunique"), amount=("total_amount_lost", "sum"))
           .reset_index())
    if not per.empty:
        states_in_view = set(per["map_state"])
        base_ids = [f["id"] for f in geo["features"] if f["properties"]["state"] in states_in_view]
        mfig = go.Figure()
        mfig.add_trace(go.Choropleth(geojson=geo, locations=base_ids, z=[0] * len(base_ids),
                                     featureidkey="id", colorscale=[[0, "#e3e3e3"], [1, "#e3e3e3"]],
                                     showscale=False, marker_line_color="white",
                                     marker_line_width=0.3, hoverinfo="skip"))
        mcol = "complaints" if measure == "Complaints" else "amount"
        mfig.add_trace(go.Choropleth(
            geojson=geo, locations=per["map_id"], z=per[mcol], featureidkey="id",
            colorscale=[[0, "#cce3fd"], [0.5, "#338ced"], [1, "#0e3d7e"]],
            zauto=False, zmin=0, zmax=max(float(per[mcol].max()), 1.0),
            marker_line_color="white", marker_line_width=0.6,
            text=[f"<b>{r.map_district}</b>, {r.map_state}<br>Complaints: {r.complaints:,}"
                  f"<br>Reported: ₹{r.amount:,.0f}" for r in per.itertuples()],
            hovertemplate="%{text}<extra></extra>",
            colorbar=dict(title=dict(text=measure), thickness=12, len=0.6)))
        mfig.update_geos(visible=False, fitbounds="locations", projection_type="mercator")
        mfig.update_layout(height=520, margin=dict(l=0, r=0, t=0, b=0),
                           paper_bgcolor="rgba(0,0,0,0)", geo_bgcolor="rgba(0,0,0,0)")
        show_chart(mfig)
    missing = matches[matches["match_status"].isin([dm.MATCH_NONE, dm.MATCH_BLANK])]
    if not missing.empty:
        st.warning(f"{len(missing)} place name(s) could not be placed on the map: "
                   + "; ".join(f"{r.victim_state} / {r.victim_district}" for r in missing.itertuples())
                   + ". They are still counted above.")
    st.caption("Boundaries: Census 2011 districts (DataMeet India community, CC BY 2.5 India).")

# ---------------------------------------------------------------------------
# 2. Money trail
# ---------------------------------------------------------------------------
with tab_trail:
    layers = sorted(int(x) for x in rows["layer"].dropna().unique())
    layer = st.selectbox("Layer", layers, index=0, key="ncrp_trail_layer",
                         help="Layer 1 = the first account the victim's money reached.")
    f = na.funnel(rows, layer)
    reported = complaints["reported_amount"].sum()
    labels = ["Reported by victims"] + [f"{g} (layer {layer})" for g in f["group"]]
    values = [reported] + f["amount"].tolist()
    colours = [BLUE] + [GROUP_COLOURS[g] for g in f["group"]]
    bfig = go.Figure(go.Bar(x=values, y=labels, orientation="h", marker_color=colours,
                            text=[money(v) for v in values], textposition="auto"))
    bfig.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10),
                       yaxis=dict(autorange="reversed"), xaxis_title="Amount (₹)")
    show_chart(bfig)
    st.caption("'Reported by victims' = Disputed Amount on each complaint's first layer. "
               "Each layer bar = Transaction Amount on that layer's rows, grouped by Action. "
               "Amounts at a layer can exceed what was reported if one complaint has several "
               "rows there, so read the bars as where money stood, not as a balance sheet.")
    show = f.rename(columns={"group": "What happened", "rows": "Rows", "complaints": "Complaints",
                             "amount": "Amount (₹)", "sent_onward": "Sent onward (₹)",
                             "share_of_amount": "% of layer amount"})
    st.dataframe(show, hide_index=True, column_config={
        "Amount (₹)": st.column_config.NumberColumn(format="%.0f"),
        "Sent onward (₹)": st.column_config.NumberColumn(format="%.0f")})
    with st.expander("Raw Action values at this layer and the group each one falls in"):
        st.dataframe(na.actions_detail(rows, layer), hide_index=True)
        st.caption("Groups come from config/ncrp_action_groups.csv. Edit that file to regroup.")
    unknown = na.unknown_actions(rows, groups)
    if unknown:
        st.warning("Action values not in config/ncrp_action_groups.csv (counted as "
                   f"'{na.OTHER}'): " + "; ".join(unknown))
    st.subheader("Money reaching each layer")
    st.dataframe(na.money_by_layer(rows).rename(columns={
        "layer": "Layer", "rows": "Rows", "complaints": "Complaints",
        "accounts": "Accounts", "amount": "Amount (₹)"}), hide_index=True,
        column_config={"Amount (₹)": st.column_config.NumberColumn(format="%.0f")})

# ---------------------------------------------------------------------------
# 3. Response time
# ---------------------------------------------------------------------------
with tab_time:
    times = na.response_times(rows)
    target = st.number_input("Target: first hold within this many hours", min_value=0.05,
                             value=2.0, step=0.25, key="ncrp_target")
    if times.empty:
        st.info("No held rows with an Action Taken Date in this selection.")
    else:
        summary = na.response_summary(times, target)
        st.dataframe(summary.rename(columns={
            "channel": "Who acted", "complaints": "Complaints", "median_hours": "Median hours",
            "p75_hours": "75% within (hours)", "p90_hours": "90% within (hours)",
            "within_target_pct": f"% within {target:g} h"}), hide_index=True)
        ok = times.dropna(subset=["hours"])
        log_axis = st.checkbox("Log scale (spreads out the quick holds)", value=True, key="ncrp_log")
        hfig = go.Figure()
        for channel, part in ok.groupby("channel"):
            hfig.add_trace(go.Box(x=part["hours"], name=channel, boxpoints="outliers",
                                  marker_color=CHANNEL_COLOURS.get(channel, "#8a8a8a")))
        hfig.add_vline(x=target, line_dash="dash", line_color="#444",
                       annotation_text=f"target {target:g} h")
        hfig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10),
                           xaxis_title="Hours from complaint reported to first hold",
                           xaxis_type="log" if log_axis else "linear", showlegend=False)
        show_chart(hfig)
        trend = ok.groupby(["week", "channel"])["hours"].median().reset_index()
        tfig = go.Figure()
        for channel, part in trend.groupby("channel"):
            tfig.add_trace(go.Scatter(x=part["week"], y=part["hours"], mode="lines+markers",
                                      name=channel, line_color=CHANNEL_COLOURS.get(channel)))
        tfig.add_hline(y=target, line_dash="dash", line_color="#444")
        tfig.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10),
                           yaxis_title="Median hours to first hold", xaxis_title="Week starting",
                           legend=dict(orientation="h", y=-0.3))
        show_chart(tfig)
        problems = times["problem"].value_counts()
        date_only = int(times["start_is_date_only"].sum())
        notes = [f"{n} complaint(s): {p}" for p, n in problems.items()]
        if date_only:
            notes.append(f"{date_only} complaint(s) had no reporting time, so Complaint Date "
                         "at midnight was used")
        if notes:
            st.warning("Left out or approximated: " + "; ".join(notes) + ".")
        st.caption("API = 'Action Taken by' contained the word API. Manual = any other value. "
                   "The loader keeps only these two words; staff names are never stored.")

# ---------------------------------------------------------------------------
# 4. Mule watchlist
# ---------------------------------------------------------------------------
with tab_watch:
    st.caption("Set each cut-off and how many points it is worth. Score = sum of points for "
               "the signals an account meets. Starting values are only a starting point.")
    a, b, c, d = st.columns(4)
    min_complaints = a.number_input("Complaints at least", 1, value=5, key="w_c")
    w_complaints = a.number_input("Points", 0, value=2, key="w_c_pts")
    min_depth = b.number_input("Money trail reaches layer at least", 1, value=3, key="w_d")
    w_depth = b.number_input("Points ", 0, value=1, key="w_d_pts")
    max_gap = c.number_input("Money moved on within (days, 0 = same day)", 0, value=0, key="w_s")
    w_speed = c.number_input("Points  ", 0, value=2, key="w_s_pts")
    min_linked = d.number_input("Shares victims with at least N other accounts", 1, value=3, key="w_l")
    w_linked = d.number_input("Points   ", 0, value=1, key="w_l_pts")
    max_points = int(w_complaints + w_depth + w_speed + w_linked)
    min_score = st.slider("Show accounts scoring at least", 0, max(max_points, 1),
                          min(4, max_points), key="w_min")

    signals = na.account_signals(rows)
    ranked = na.watchlist(signals, min_complaints, w_complaints, min_depth, w_depth,
                          max_gap, w_speed, min_linked, w_linked)
    listed = ranked[(ranked["score"] >= min_score) & (ranked["score"] > 0)]
    st.metric("Accounts on the watchlist", f"{len(listed):,} of {len(ranked):,}")
    table = pd.DataFrame({
        "Account": "…" + listed["account_last4"].fillna("????"),
        "Ref": listed["account_key"].str[:10],
        "IFSC": listed["ifsc"], "Score": listed["score"], "Why": listed["reasons"],
        "Complaints": listed["complaints"], "Layers seen": listed["layers"],
        "Trail reaches layer": listed["trail_depth"], "Amount in (₹)": listed["amount_in"],
        "% rows moved or cashed": listed["moved_or_cashed_pct"],
        "Traced onward moves": listed["onward_moves"], "Median days to move": listed["median_gap_days"],
        "Linked accounts": listed["linked_accounts"],
    })
    st.dataframe(table, hide_index=True, column_config={
        "Amount in (₹)": st.column_config.NumberColumn(format="%.0f"),
        "Why": st.column_config.TextColumn(width="large")})
    st.download_button("Download this watchlist (CSV)", table.to_csv(index=False).encode("utf-8"),
                       "argus_mule_watchlist.csv", "text/csv", key="w_dl")
    st.caption("Ref = first 10 characters of the account fingerprint; the same account has the "
               "same Ref across batches. To find the real account, look it up in your source "
               "dump by the last 4 digits and IFSC. A score is a reason to look, not a finding.")

# ---------------------------------------------------------------------------
# 5. Branch hotspots
# ---------------------------------------------------------------------------
with tab_branch:
    blayer = st.selectbox("Layer", layers, index=0, key="ncrp_branch_layer")
    min_accounts = st.number_input("Highlight branches with at least this many accounts", 1,
                                   value=3, key="b_min")
    flagged = listed["account_key"].tolist()
    hot = na.branch_hotspots(rows, blayer, flagged)
    hot["Hotspot"] = hot["accounts"] >= min_accounts
    top = hot.head(15)
    bar = go.Figure(go.Bar(x=top["accounts"], y=top["ifsc"], orientation="h",
                           marker_color=["#c0392b" if h else "#9dc8f7" for h in top["Hotspot"]],
                           text=top["complaints"].map(lambda n: f"{n} complaints"),
                           textposition="auto"))
    bar.update_layout(height=420, margin=dict(l=10, r=10, t=10, b=10),
                      yaxis=dict(autorange="reversed"), xaxis_title=f"Accounts at layer {blayer}")
    show_chart(bar)
    st.dataframe(hot.rename(columns={
        "ifsc": "IFSC", "accounts": "Accounts", "complaints": "Complaints",
        "amount": "Amount (₹)", "watchlist_accounts": "On the watchlist"}), hide_index=True,
        column_config={"Amount (₹)": st.column_config.NumberColumn(format="%.0f")})
    st.caption("'On the watchlist' uses the cut-offs in the Mule watchlist tab.")
    st.info("New accounts with early complaints can't be flagged yet: the NCRP dump has no "
            "account-opening date. That needs a separate file from the core banking system "
            "(account number and open date), which is an open question in the runbook.")
