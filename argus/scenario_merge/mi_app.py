"""ARGUS Scenario MI: monthly performance of the merged TM scenarios (synthetic data only).

Run:  streamlit run mi_app.py --server.port 8779 --server.address 127.0.0.1
or double-click ARGUS_Scenario_MI.bat. The ARGUS dashboard links here from a Start/Open button under its add-on strip (install/link_dashboard.py).

Panes: Monthly MI, Trends, Merge register, Merged scenarios, How it works.
It only reads the files in results/ (built by pipeline.py). Nothing is sent anywhere.
"""
from __future__ import annotations

import io
import json
from pathlib import Path

import pandas as pd
import streamlit as st

import pipeline as P
import scenario_library

DASH_URL = "http://localhost:8765"
RES = P.RESULTS
PANES = ("Monthly MI", "Trends", "Merge register", "Merged scenarios", "How it works")

st.set_page_config(page_title="ARGUS | Scenario MI", page_icon="📊", layout="wide", initial_sidebar_state="expanded")


@st.cache_data(show_spinner=False)
def load(stamp: float) -> dict:
    t = {k: pd.read_csv(RES / f) for k, f in (("lib", "mi_monthly_library.csv"), ("per", "mi_monthly_by_scenario.csv"),
                                               ("fin", "merged_scenarios.csv"), ("reg", "merge_register.csv"),
                                               ("map", "original_200_mapping.csv"), ("pairs", "overlap_pairs.csv"))}
    t["summary"] = json.loads((RES / "summary.json").read_text(encoding="utf-8"))
    return t


def ready() -> bool:
    return (RES / "summary.json").exists() and (RES / "mi_monthly_library.csv").exists()


def month_name(m: str) -> str:
    return pd.Timestamp(m + "-01").strftime("%B %Y")


def pct(v) -> str:
    return "n/a" if v is None or pd.isna(v) else f"{v:.1f}%"


def num(text: str):
    """A limit the analyst typed, or None when the box is empty or not a number."""
    try:
        return float(text) if str(text).strip() else None
    except ValueError:
        return None


# ------------------------------------------------------------------ sidebar
sb = st.sidebar
sb.markdown("## 📊 ARGUS Scenario MI")
sb.caption("Merged TM scenarios, month by month. Fictional bank and synthetic data only.")
pane = sb.radio("Pane", PANES, key="pane")
sb.link_button("← Back to ARGUS dashboard", DASH_URL, width="stretch")
with sb.expander("Rebuild the test data"):
    st.caption("Rebuilds both test banks, re-measures overlap and re-merges. Takes about 3 to 5 minutes.")
    if st.button("Rebuild now", key="rebuild"):
        with st.spinner("Rebuilding (synthetic data only)..."):
            P.run(log=lambda *_: None)
        st.cache_data.clear()
        st.rerun()

if not ready():
    st.title("ARGUS Scenario MI")
    st.info("No results yet. Press **Rebuild now** in the sidebar, or run `python pipeline.py` in this folder.")
    st.stop()

T = load((RES / "summary.json").stat().st_mtime)
lib, per, fin, reg, smry = T["lib"], T["per"], T["fin"], T["reg"], T["summary"]
months = list(lib.month)

st.title("ARGUS Scenario MI")
st.caption(f"200 library scenarios merged into {smry['merged_scenarios']} · test months {month_name(months[0])} to "
           f"{month_name(months[-1])} · built {smry['built_on']} · synthetic data, true and false positives come from the "
           "planted answer key (in a bank they come from analyst closure decisions)")
if scenario_library.check_drift() == "changed":
    st.warning("The TM scenario library has changed since this merge was built. Rebuild to measure the new library.")

# ------------------------------------------------------------------ Monthly MI
if pane == "Monthly MI":
    m = st.selectbox("Month", months, index=len(months) - 1, format_func=month_name)
    row = lib[lib.month == m].iloc[0]
    prev = lib[lib.month < m].tail(1)
    delta = (lambda c: None if prev.empty else f"{row[c] - prev.iloc[0][c]:+,.0f} vs last month")
    c = st.columns(5)
    c[0].metric("Alerts (merged library)", f"{int(row.alerts):,}", delta("alerts"), delta_color="inverse")
    c[1].metric("Alerts the 200 would have raised", f"{int(row.alerts_before_merge):,}",
                f"{pct(row.saved_pct)} fewer after merge", delta_color="off")
    c[2].metric("Precision (true positive alerts)", pct(row.precision_pct))
    c[3].metric("Planted mules caught", f"{int(row.own_mules_caught)} of {int(row.own_mules_planted)}", pct(row.hit_rate_pct),
                delta_color="off")
    c[4].metric("Mule accounts alerted", f"{int(row.mule_accounts_alerted):,}")

    st.markdown("##### Review flags (optional)")
    st.caption("Type your own limits to flag scenarios for review. Empty boxes flag nothing; there are no preset values.")
    f1, f2, f3 = st.columns(3)
    p_floor = num(f1.text_input("Flag if precision is below (%)", key="p_floor"))
    h_floor = num(f2.text_input("Flag if planted-mule hit rate is below (%)", key="h_floor"))
    v_jump = num(f3.text_input("Flag if alerts rose more than (%) on last month", key="v_jump"))

    t = per[per.month == m].copy()
    why = []
    for r in t.itertuples(index=False):
        w = []
        if p_floor is not None and r.alerts and r.precision_pct < p_floor:
            w.append(f"precision {r.precision_pct:.0f}%")
        if h_floor is not None and r.own_mules_planted and r.hit_rate_pct < h_floor:
            w.append(f"hit rate {r.hit_rate_pct:.0f}%")
        if v_jump is not None and pd.notna(r.mom_alert_change_pct) and r.mom_alert_change_pct > v_jump:
            w.append(f"alerts up {r.mom_alert_change_pct:.0f}%")
        why.append("; ".join(w))
    t["review_flag"] = why
    flagged = t[t.review_flag != ""]
    if p_floor is not None or h_floor is not None or v_jump is not None:
        st.write(f"**{len(flagged)}** of {len(t)} scenarios flagged for {month_name(m)}.")
    show = t[["scenario", "alerts", "alerts_before_merge", "true_positive_alerts", "false_positive_alerts", "precision_pct",
              "own_mules_caught", "own_mules_planted", "hit_rate_pct", "other_mules_caught", "own_lookalikes_flagged",
              "mom_alert_change_pct", "review_flag"]].rename(columns={
        "scenario": "Scenario", "alerts": "Alerts", "alerts_before_merge": "Alerts before merge",
        "true_positive_alerts": "True positive", "false_positive_alerts": "False positive", "precision_pct": "Precision %",
        "own_mules_caught": "Own mules caught", "own_mules_planted": "Own mules planted", "hit_rate_pct": "Hit rate %",
        "other_mules_caught": "Other mules caught", "own_lookalikes_flagged": "Own look-alikes flagged",
        "mom_alert_change_pct": "Alerts vs last month %", "review_flag": "Review flag"})
    st.dataframe(show, hide_index=True, width="stretch", height=560)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        show.to_excel(xw, sheet_name=f"MI {m}", index=False)
        lib.to_excel(xw, sheet_name="Library by month", index=False)
    d1, d2 = st.columns(2)
    d1.download_button("Download this month (Excel)", buf.getvalue(), f"ARGUS_scenario_MI_{m}.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    d2.download_button("Download this month (CSV)", show.to_csv(index=False).encode("utf-8"), f"ARGUS_scenario_MI_{m}.csv", "text/csv")

# ------------------------------------------------------------------ Trends
elif pane == "Trends":
    st.subheader("Whole library, month by month")
    x = lib.assign(Month=lib.month.map(lambda v: pd.Timestamp(v + "-01").strftime("%b %Y"))).set_index("Month")
    a, b = st.columns(2)
    a.caption("Alerts: before the merge (200 scenarios) and after (merged library)")
    a.line_chart(x[["alerts_before_merge", "alerts"]].rename(columns={"alerts_before_merge": "Before merge", "alerts": "After merge"}))
    b.caption("True and false positive alerts")
    b.bar_chart(x[["true_positive_alerts", "false_positive_alerts"]].rename(
        columns={"true_positive_alerts": "True positive", "false_positive_alerts": "False positive"}))
    a2, b2 = st.columns(2)
    a2.caption("Precision and planted-mule hit rate (%)")
    a2.line_chart(x[["precision_pct", "hit_rate_pct"]].rename(columns={"precision_pct": "Precision %", "hit_rate_pct": "Hit rate %"}))
    b2.caption("Alerts saved by the merge (%)")
    b2.bar_chart(x[["saved_pct"]].rename(columns={"saved_pct": "Saved %"}))
    st.subheader("One scenario, month by month")
    s = st.selectbox("Scenario", list(fin.name), key="trend_scn")
    y = per[per.scenario == s].assign(Month=lambda d: d.month.map(lambda v: pd.Timestamp(v + "-01").strftime("%b %Y"))).set_index("Month")
    a3, b3 = st.columns(2)
    a3.caption("Alerts, true and false positives")
    a3.line_chart(y[["alerts", "true_positive_alerts", "false_positive_alerts"]].rename(
        columns={"alerts": "Alerts", "true_positive_alerts": "True positive", "false_positive_alerts": "False positive"}))
    b3.caption("Own planted mules: planted and caught")
    b3.bar_chart(y[["own_mules_planted", "own_mules_caught"]].rename(columns={"own_mules_planted": "Planted", "own_mules_caught": "Caught"}))
    st.dataframe(y.reset_index()[["Month", "alerts", "alerts_before_merge", "precision_pct", "hit_rate_pct", "mom_alert_change_pct"]],
                 hide_index=True, width="stretch")

# ------------------------------------------------------------------ Merge register
elif pane == "Merge register":
    st.subheader(f"Merge register: 200 scenarios into {len(fin)}")
    st.caption("Overlap = share of the smaller scenario's cases (one account on one day) that the other also raised, measured "
               "on test bank A. A group is merged only if every pair inside it overlaps above 50%. Jaccard (shared cases / "
               "all cases of both) is shown as a stricter cross-check.")
    k = st.columns(4)
    k[0].metric("Original scenarios", 200)
    k[1].metric("After merge", len(fin))
    k[2].metric("Kept as they were", int((fin.n_members == 1).sum()))
    k[3].metric("Test-bank alerts saved", pct(100 * (1 - smry["test_alerts_after"] / smry["test_alerts_before"])))
    q = st.text_input("Find an original scenario number or a word", key="reg_q")
    view = reg
    if q.strip():
        qq = q.strip().lower()
        hit = reg.originals.str.lower().str.contains(rf"\bscn {qq}\b", regex=True) if qq.isdigit() else \
            reg.apply(lambda r: qq in " ".join(map(str, r.values)).lower(), axis=1)
        view = reg[hit]
    st.dataframe(view.rename(columns={
        "merged_id": "Merged", "merged_name": "Merged scenario", "originals": "Originals in it", "n_originals": "How many",
        "min_pair_overlap_pct": "Lowest pair overlap %", "avg_pair_overlap_pct": "Average pair overlap %",
        "avg_pair_jaccard_pct": "Average Jaccard %", "thin_members": "Too few cases to measure",
        "test_alerts_before": "Test alerts before", "test_alerts_after": "Test alerts after", "test_cases_after": "Test cases",
        "closest_other_group": "Closest other group", "closest_group_weakest_pair_pct": "Its weakest pair %", "reason": "Reason"}),
        hide_index=True, width="stretch", height=520)
    st.download_button("Download the register (CSV)", reg.to_csv(index=False).encode("utf-8"), "ARGUS_merge_register.csv", "text/csv")
    st.markdown("##### Where did each of the 200 go?")
    st.dataframe(T["map"].rename(columns={"no": "SCN", "name": "Scenario Name", "family_name": "Rule family", "typology": "Typology",
                                          "description": "What it checks", "merged_into": "Merged into"}),
                 hide_index=True, width="stretch", height=360)

# ------------------------------------------------------------------ Merged scenarios
elif pane == "Merged scenarios":
    st.subheader(f"The {len(fin)} merged scenarios, each with its own planted typology and look-alike")
    s = st.selectbox("Scenario", list(fin.name), key="cat_scn")
    r = fin[fin.name == s].iloc[0]
    st.markdown(f"**What it checks.** {r.what_it_checks}")
    st.markdown(f"**Originals in it.** {', '.join('SCN ' + x for x in str(r.members).split(';'))} (lead {r.anchor})")
    st.markdown(f"**Planted typology {r.typology_id}** ({r.typology}). {r.planted_typology}")
    st.markdown(f"**Look-alike (innocent).** {r.look_alike}")
    g = reg[reg.merged_id == r.merged_id].iloc[0]
    st.caption(g.reason)
    st.dataframe(fin[["name", "n_members", "anchor", "typology_id", "typology", "planted_typology", "look_alike"]].rename(
        columns={"name": "Scenario", "n_members": "Originals", "anchor": "Lead", "typology_id": "Typology id",
                 "typology": "Typology", "planted_typology": "Planted mule pattern", "look_alike": "Look-alike"}),
        hide_index=True, width="stretch", height=480)

# ------------------------------------------------------------------ How it works
else:
    st.subheader("How it works")
    st.markdown((P.HERE / "docs" / "HOW_IT_WORKS.md").read_text(encoding="utf-8"))
