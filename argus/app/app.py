import re
import pandas as pd
import streamlit as st
from db import run_query, data_loaded_at

# Phase 5: run flags now live in the database (table run_annotations), not in this
# file. Runs are annotated, never edited. The two lists below are the Phase 4 values,
# used ONLY if the Phase 5 migration has not been applied yet.
LEGACY_OBSOLETE_RUNS = [1, 2]
LEGACY_DEVICE_UNRELIABLE_RUNS = [1, 2, 3]


def load_run_flags():
    try:
        ann = run_query("SELECT run_id, flag FROM run_annotations")
    except Exception:
        return None
    flags = {}
    for rid, flag in zip(ann["run_id"], ann["flag"]):
        flags.setdefault(int(rid), set()).add(flag)
    return flags


RUN_FLAGS = load_run_flags()
if RUN_FLAGS is None:
    st.sidebar.warning(
        "Governance tables not readable (Phase 5 migration or grants not applied). "
        "Using the Phase 4 fixed run lists."
    )
    OBSOLETE_RUNS = LEGACY_OBSOLETE_RUNS
    DEVICE_UNRELIABLE_RUNS = LEGACY_DEVICE_UNRELIABLE_RUNS
    RUN_FLAGS = {}
else:
    OBSOLETE_RUNS = sorted(r for r, fl in RUN_FLAGS.items() if "obsolete_method" in fl)
    DEVICE_UNRELIABLE_RUNS = sorted(r for r, fl in RUN_FLAGS.items() if "device_unreliable" in fl)

st.title("ARGUS command centre")

runs = run_query(
    "SELECT run_id, run_timestamp, accounts_scored, hubs_identified, method_version, batches_included "
    "FROM run_manifest ORDER BY run_id DESC"
)


def label(run_id):
    if run_id in OBSOLETE_RUNS:
        return f"Run {run_id} (obsolete method)"
    if "pre_gating" in RUN_FLAGS.get(run_id, set()):
        return f"Run {run_id} (pre-gating)"
    return f"Run {run_id}"


selected_run_id = st.sidebar.selectbox(
    "Analysis run", runs["run_id"].tolist(), format_func=label
)
run = runs[runs["run_id"] == selected_run_id].iloc[0]
# Phase 5: only the batches this run actually included may feed its drill-downs.
run_batches = list(run["batches_included"])

if selected_run_id in OBSOLETE_RUNS:
    st.warning(
        "This run used the superseded percentile-rank scoring method and "
        "over-counts hubs. Shown for audit comparison only."
    )
if "pre_gating" in RUN_FLAGS.get(int(selected_run_id), set()):
    st.info(
        "This run was scored before approval gating existed, so it may include "
        "batches that were never reviewed. Reports are not available for it."
    )
if "stale_label" in RUN_FLAGS.get(int(selected_run_id), set()):
    st.info("This run's method_version label was not updated when the method changed (kept as an honest record).")

active = int(
    run_query(
        "SELECT count(*) AS n FROM account_scores "
        "WHERE run_id = %s AND distinct_complaint_count > 0",
        (int(selected_run_id),),
    ).iloc[0]["n"]
)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Run", int(run["run_id"]))
c2.metric("Accounts scored", int(run["accounts_scored"]))
c3.metric("Active in complaints", active)
c4.metric("Probable mule hubs", int(run["hubs_identified"]))

st.caption(
    f"Hub rate: {int(run['hubs_identified'])} of {active} active accounts "
    f"({int(run['hubs_identified']) / active * 100:.1f}%). "
    "Accounts in no complaint are scored but cannot be hubs."
)

run_time = pd.Timestamp(run["run_timestamp"]).strftime("%Y-%m-%d %H:%M")
st.caption(
    f"Run scored: {run_time} | method: {run['method_version']} | "
    f"page data loaded at {data_loaded_at()} (refreshes within 60 s) | "
    "synthetic data | investigative leads, not verdicts"
)

st.subheader("Hub leaderboard")
top_n = st.sidebar.slider("Rows shown", 5, 50, 10)
hubs_only = st.sidebar.checkbox("Probable hubs only", value=False)

scores = run_query(
    "SELECT account_id, mule_hub_score, is_hub, fan_in_unique_count, "
    "fan_in_total_hops, distinct_complaint_count, min_drain_seconds "
    "FROM account_scores WHERE run_id = %s AND (%s = FALSE OR is_hub) "
    "ORDER BY mule_hub_score DESC, account_id ASC LIMIT %s",
    (int(selected_run_id), hubs_only, top_n),
)

scores["is_hub"] = scores["is_hub"].map({True: "Probable hub (lead)", False: "-"})
scores = scores.rename(
    columns={
        "account_id": "Account",
        "mule_hub_score": "Hub score",
        "is_hub": "Classification",
        "fan_in_unique_count": "Distinct senders",
        "fan_in_total_hops": "Incoming hops",
        "distinct_complaint_count": "Complaints",
        "min_drain_seconds": "Fastest drain (s)",
    }
)
st.dataframe(scores, hide_index=True)
st.caption(f"{len(scores)} rows shown")

st.subheader("What-if: hub thresholds")
st.caption("Simulation on stored scores. It does not change the stored classification.")

all_scores = run_query(
    "SELECT account_id, mule_hub_score, distinct_complaint_count, is_hub "
    "FROM account_scores WHERE run_id = %s",
    (int(selected_run_id),),
)
all_scores["mule_hub_score"] = all_scores["mule_hub_score"].astype(float)

score_cutoff = st.slider("Hub score cutoff", 10, 100, 70)
min_complaints = st.slider("Minimum distinct complaints", 1, 20, 5)

by_score = all_scores["mule_hub_score"] >= score_cutoff
by_count = all_scores["distinct_complaint_count"] >= min_complaints
simulated = by_score | by_count

stored_hubs = int(all_scores["is_hub"].sum())
sim_hubs = int(simulated.sum())

w1, w2 = st.columns(2)
w1.metric("Stored hubs", stored_hubs)
w2.metric("Simulated hubs", sim_hubs, delta=sim_hubs - stored_hubs)

st.caption(
    f"Via score only: {int((by_score & ~by_count).sum())} | "
    f"via complaint count only: {int((by_count & ~by_score).sum())} | "
    f"via both: {int((by_score & by_count).sum())}"
)

st.subheader("Account drill-down")

ordered = all_scores.sort_values(["mule_hub_score", "account_id"], ascending=[False, True])
account_id = st.selectbox("Account", ordered["account_id"].tolist())

detail = run_query(
    "SELECT * FROM account_scores WHERE run_id = %s AND account_id = %s",
    (int(selected_run_id), account_id),
).iloc[0]

st.markdown("**Money-flow signals**")
d1, d2, d3, d4 = st.columns(4)
d1.metric("Hub score", round(float(detail["mule_hub_score"]), 1))
d2.metric("Distinct senders", int(detail["fan_in_unique_count"]))
d3.metric("Complaints", int(detail["distinct_complaint_count"]))
drain = detail["min_drain_seconds"]
d4.metric("Fastest drain (s)", "n/a" if pd.isna(drain) else int(drain))

st.markdown("**Device / IP linkage (separate, weaker evidence)**")
cluster_id = detail["device_cluster_id"]

if selected_run_id in DEVICE_UNRELIABLE_RUNS:
    st.warning(
        "Device/IP cluster fields for this run are unreliable: the clustering "
        "over-merged accounts (known issue, corrected in a later run). "
        "Do not use for investigation."
    )
    st.write("Cluster details withheld for this run.")
elif pd.isna(cluster_id):
    st.write("Not in a shared device/IP cluster.")
else:
    st.write(
        f"Cluster {cluster_id}: {int(detail['device_cluster_size'])} accounts share "
        "devices or IPs. This is circumstantial: it does not show money moved "
        "between these accounts."
    )

hops = run_query(
    "SELECT h.complaint_id, c.victim_district, h.hop_sequence, h.from_account_id, "
    "h.to_account_id, h.amount, h.channel, h.txn_timestamp "
    "FROM complaint_hops h JOIN complaints c ON c.complaint_id = h.complaint_id "
    "WHERE (h.from_account_id = %s OR h.to_account_id = %s) AND h.batch_id = ANY(%s) "
    "ORDER BY h.txn_timestamp, h.hop_id LIMIT 200",
    (account_id, account_id, run_batches),
)
st.caption(f"{len(hops)} hops involving this account in this run's batches (maximum 200 shown)")
st.dataframe(hops, hide_index=True)

st.subheader("Benford's Law check (first digit, all hop amounts)")

bf = run_query(
    "SELECT sample_size, chi_square_stat, mad_score, conformity_level "
    "FROM benford_results WHERE run_id = %s",
    (int(selected_run_id),),
)

if bf.empty:
    st.write("No Benford result stored for this run.")
else:
    b = bf.iloc[0]
    b1, b2, b3, b4 = st.columns([1, 1, 1, 1.6])
    b1.metric("Amounts tested", int(b["sample_size"]))
    b2.metric("Chi-square", round(float(b["chi_square_stat"]), 2))
    b3.metric("MAD", f"{float(b['mad_score']):.5f}")
    b4.metric("Conformity", str(b["conformity_level"]).capitalize())
    st.caption(
        "Investigative signal, not a verdict. Tested once across all hop amounts "
        "(too few transactions per account for a valid per-account test)."
    )

st.subheader("Ask ARGUS (Level 1: approved questions only)")
st.caption("Pick an approved question. No free-text SQL is ever run.")

TEMPLATES = {
    "Top N hubs by score": {
        "sql": "SELECT account_id, mule_hub_score, distinct_complaint_count, "
               "fan_in_unique_count FROM account_scores WHERE run_id = %s "
               "ORDER BY mule_hub_score DESC, account_id ASC LIMIT %s",
        "params": ["run", "n"],
    },
    "Look up one account": {
        "sql": "SELECT account_id, mule_hub_score, is_hub, fan_in_unique_count, "
               "fan_in_total_hops, distinct_complaint_count, min_drain_seconds "
               "FROM account_scores WHERE run_id = %s AND account_id = %s",
        "params": ["run", "account"],
    },
    "Hubs with the fastest drain": {
        "sql": "SELECT account_id, min_drain_seconds, mule_hub_score "
               "FROM account_scores WHERE run_id = %s AND is_hub "
               "AND min_drain_seconds IS NOT NULL "
               "ORDER BY min_drain_seconds ASC, account_id ASC LIMIT %s",
        "params": ["run", "n"],
    },
    "Accounts with at least N distinct complaints": {
        "sql": "SELECT account_id, distinct_complaint_count, mule_hub_score "
               "FROM account_scores WHERE run_id = %s AND distinct_complaint_count >= %s "
               "ORDER BY distinct_complaint_count DESC, account_id ASC LIMIT 200",
        "params": ["run", "min_c"],
    },
    "Accounts in a shared device/IP cluster": {
        "sql": "SELECT account_id, device_cluster_id, device_cluster_size "
               "FROM account_scores WHERE run_id = %s AND device_cluster_id IS NOT NULL "
               "ORDER BY device_cluster_id, account_id",
        "params": ["run"],
        "device": True,
    },
    "Districts behind one account's complaints": {
        "sql": "SELECT c.victim_district, count(DISTINCT c.complaint_id) AS complaints "
               "FROM complaint_hops h JOIN complaints c ON c.complaint_id = h.complaint_id "
               "WHERE (h.from_account_id = %s OR h.to_account_id = %s) AND h.batch_id = ANY(%s) "
               "GROUP BY 1 ORDER BY 2 DESC LIMIT 50",
        "params": ["account", "account", "batches"],
    },
    "Benford result for this run": {
        "sql": "SELECT sample_size, chi_square_stat, mad_score, conformity_level "
               "FROM benford_results WHERE run_id = %s",
        "params": ["run"],
    },
    "All runs and their hub counts": {
        "sql": "SELECT run_id, run_timestamp, accounts_scored, hubs_identified, "
               "method_version FROM run_manifest ORDER BY run_id DESC",
        "params": [],
    },
}

KEYWORDS = {
    "Top N hubs by score": ["top", "highest", "hubs", "score", "rank"],
    "Look up one account": ["lookup", "look up", "find", "details", "account"],
    "Hubs with the fastest drain": ["fastest", "drain", "quick", "rapid", "pass-through"],
    "Accounts with at least N distinct complaints": ["complaints", "at least", "minimum", "distinct"],
    "Accounts in a shared device/IP cluster": ["device", "ip", "cluster", "shared"],
    "Districts behind one account's complaints": ["district", "districts", "where", "location"],
    "Benford result for this run": ["benford", "digit", "conformity"],
    "All runs and their hub counts": ["runs", "history", "versions"],
}


def match_question(text):
    text = text.lower()
    words = set(re.findall(r"[a-z0-9\-]+", text))
    best, best_score = None, 0
    for question, keys in KEYWORDS.items():
        score = sum(1 for k in keys if (k in text if " " in k else k in words))
        if score > best_score:
            best, best_score = question, score
    return best


choice = st.selectbox("Approved question", list(TEMPLATES.keys()), key="q_choice")
typed = st.text_input("Or type a question (matched to the approved list)", key="q_text")
if typed.strip():
    matched = match_question(typed)
    if matched:
        choice = matched
        st.info(f"Matched to approved question: {matched}")
    else:
        st.info("No approved question matches that. Use the dropdown.")
t = TEMPLATES[choice]

inputs = {"run": int(selected_run_id), "batches": run_batches}
if "n" in t["params"]:
    inputs["n"] = int(st.number_input("How many rows (N)", 1, 50, 10, key="q_n"))
if "min_c" in t["params"]:
    inputs["min_c"] = int(st.number_input("Minimum distinct complaints", 1, 150, 5, key="q_minc"))
if "account" in t["params"]:
    inputs["account"] = st.selectbox("Account", ordered["account_id"].tolist(), key="q_account")

values = tuple(inputs[p] for p in t["params"])

if t.get("device") and selected_run_id in DEVICE_UNRELIABLE_RUNS:
    st.warning("Device/IP cluster fields for this run are unreliable. Choose Run 4 or later.")
else:
    result = run_query(t["sql"], values if values else None)
    st.dataframe(result, hide_index=True)
    st.caption(f"{len(result)} rows | approved question: {choice}")