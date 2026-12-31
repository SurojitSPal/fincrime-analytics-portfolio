"""ARGUS MuleHunter parallel run - the screens (Streamlit, http://127.0.0.1:8780).

Six tabs: Side by side, Agreement matrix, Disagreement queue, Monthly MI, Typology MI, How it works and limits.
The MuleHunter-style score is SIMULATED: MuleHunter.AI runs inside each bank and has no public API.
Synthetic data only. Leads, never verdicts. Nothing is saved or sent anywhere.
"""
from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import compare as C
import loader as L
import look as K
import simulated_mh as M

st.set_page_config(page_title="ARGUS · MuleHunter parallel run (simulated)", page_icon="🧭", layout="wide")
K.apply()
TABS = ["Side by side", "Agreement matrix", "Disagreement queue", "Monthly MI", "Typology MI", "How it works and limits"]
ALL = "All 8 demo sheets (monthly run)"
ONE = "One demo sheet"
UP = "Upload a synthetic file"


@st.cache_data(show_spinner=False)
def run_sample(path: str, score_cut: float, complaint_cut: int) -> tuple[pd.DataFrame, list, bool]:
    b = L.load_sample(Path(path), score_cut=score_cut, complaint_cut=complaint_cut)
    return M.score(b.accounts), b.notes, b.has_profile


@st.cache_data(show_spinner=False)
def run_upload(name: str, data: bytes, prof_name, prof_data, key_name, key_data, score_cut: float, complaint_cut: int):
    key = None
    if key_data:
        k = pd.read_csv(io.BytesIO(key_data), dtype=str)
        k.columns = [c.strip().lower() for c in k.columns]
        if "role" not in k and "confirmed" in k:
            k["role"] = k["confirmed"].str.strip().str.upper().map({"Y": "mule", "YES": "mule", "1": "mule",
                                                                     "TRUE": "mule"}).fillna("ordinary")
        key = k.rename(columns={"account_number": "account", "account_id": "account"})[["account", "role"]]
    b = L.load(name, data, profile=(prof_name, prof_data) if prof_data else None, key=key,
               score_cut=score_cut, complaint_cut=complaint_cut)
    return M.score(b.accounts), b.notes, b.has_profile


# ---------------------------------------------------------------- sidebar
sb = st.sidebar
sb.markdown('<div class="pt">🧭 MuleHunter parallel run</div>', unsafe_allow_html=True)
sb.caption("Argus beside a **MuleHunter-style score (simulated)**. Synthetic data only.")
source = sb.radio("Data", [ALL, ONE, UP], index=0)
samples = L.sample_files()
pick, up, prof_up, key_up = None, None, None, None
if source == ONE:
    pick = sb.selectbox("Demo sheet", samples, format_func=lambda p: p.stem.replace("ARGUS_demo_", "").replace("_", " "))
elif source == UP:
    sb.warning("Synthetic files only. This pane is a demonstration, not a place for real case data.")
    up = sb.file_uploader("NCRP-layout file (CSV or Excel)", type=["csv", "xlsx"])
    prof_up = sb.file_uploader("Account profile file (optional)", type=["csv", "xlsx"])
    key_up = sb.file_uploader("Answer key (optional): account, role  or  account, confirmed", type=["csv"])

sb.markdown("**Cut-offs** (only in this pane; Argus itself is not changed)")
score_cut = sb.slider("Argus hub score cut-off", 0, 100, 70, help="Argus's own default is 70.")
complaint_cut = sb.slider("Argus complaint cut-off", 1, 20, 5, help="Argus's own default is 5.")
mh_cut = sb.slider("MuleHunter-style (simulated) cut-off", 0, 100, int(C.MH_CUT))
show_ids = sb.toggle("Show full account numbers", value=False, help="Off: only the last 4 digits. Keep off for screen-shares.")

# ---------------------------------------------------------------- data
notes, has_profile = [], False
try:
    if source == ALL:
        parts = [run_sample(str(p), score_cut, complaint_cut) for p in samples]
        acc = pd.concat([p[0] for p in parts], ignore_index=True)
        has_profile = any(p[2] for p in parts)
    elif source == ONE:
        acc, notes, has_profile = run_sample(str(pick), score_cut, complaint_cut)
    else:
        if up is None:
            st.info("Upload a synthetic NCRP-layout file to start, or pick a demo sheet in the sidebar.")
            st.stop()
        acc, notes, has_profile = run_upload(up.name, up.getvalue(), prof_up.name if prof_up else None,
                                             prof_up.getvalue() if prof_up else None, key_up.name if key_up else None,
                                             key_up.getvalue() if key_up else None, score_cut, complaint_cut)
except ValueError as e:
    st.error(f"The file could not be read: {e}")
    st.stop()

a = C.flags(acc, mh_cut)
a["account"] = a["account_id"].astype(str) if show_ids else a["account_id"].astype(str).map(C.mask)
has_key = "confirmed_mule" in a and a["confirmed_mule"].notna().all()

either = int((a["argus_flag"] | a["mh_flag"]).sum())
both = int((a["argus_flag"] & a["mh_flag"]).sum())
src = {ALL: "8 synthetic demo sheets", ONE: (pick.stem if pick is not None else ""), UP: (up.name if up is not None else "")}[source]
K.header("ARGUS · MuleHunter parallel run (simulated)",
         f"{src} · Argus hub score beside a MuleHunter-style score (simulated). MuleHunter.AI runs inside each bank and "
         "has no public API, so this is a simulated parallel run, not an integration · synthetic data · leads, never verdicts")
K.band([("Accounts", f"{len(a):,}", "scored by both"),
        ("Argus flags", int(a["argus_flag"].sum()), f"score {score_cut}+ or {complaint_cut}+ complaints"),
        ("MH-style flags (sim.)", int(a["mh_flag"].sum()), f"simulated score {mh_cut}+"),
        ("Overlap rate", f"{100 * both / either:.0f}%" if either else "n/a", "both flag, out of either"),
        ("Disagreements", int(a["agreement"].isin([C.MH_ONLY, C.ARGUS_ONLY]).sum()), "go to the analyst queue")])
for n in notes:
    st.caption("ℹ️ " + n)
st.caption("MuleHunter-style score is simulated.")

page = st.radio("Page", TABS, horizontal=True, key="page", label_visibility="collapsed")

# ---------------------------------------------------------------- 1 side by side
if page == TABS[0]:
    st.markdown("Every account with both scores. Sort any column. The Argus score is ranked **within the file**; "
                "the simulated MuleHunter-style score is on a **fixed scale**.")
    cols = ["batch", "account", "argus_score", "argus_flag", "mh_score", "mh_flag", "agreement", "complaints", "fan_in",
            "argus_reasons", "mh_drivers"] + (["confirmed_mule"] if has_key else [])
    view = a.sort_values(["argus_score", "mh_score"], ascending=False)[cols].rename(columns={
        "argus_score": "Argus score", "argus_flag": "Argus flag", "mh_score": M.SHORT, "mh_flag": "MH-style flag",
        "argus_reasons": "Argus network reasons", "mh_drivers": "MH-style drivers (simulated)",
        "confirmed_mule": "Confirmed mule (answer key)"})
    st.dataframe(view.round(1), hide_index=True, width="stretch", height=480)
    fig = go.Figure(go.Scatter(x=a["argus_score"], y=a["mh_score"], mode="markers", text=a["account"],
                               marker=dict(size=9, color=a["agreement"].map({C.BOTH: K.BOTH_C, C.MH_ONLY: K.MH_C,
                                                                             C.ARGUS_ONLY: K.ARGUS_C, C.NEITHER: K.NEITHER_C}))))
    fig.add_vline(x=score_cut, line_dash="dot")
    fig.add_hline(y=mh_cut, line_dash="dot")
    K.style(fig, "Each dot is one account (green both, gold MH-style only, cyan Argus only, grey neither)", h=420)
    fig.update_layout(xaxis_title="Argus hub score", yaxis_title=M.LABEL)
    st.plotly_chart(fig, width="stretch")

# ---------------------------------------------------------------- 2 matrix
if page == TABS[1]:
    t = C.matrix(a)
    left, right = st.columns([1, 1])
    fig = go.Figure(go.Heatmap(z=t.values, x=list(t.columns), y=list(t.index), text=t.values, texttemplate="%{text}",
                               colorscale=K.T.SCALE_HEAT, showscale=False,
                               textfont=dict(size=22, color="#FFFFFF")))
    K.style(fig, "Agreement matrix", h=340)
    fig.update_layout(yaxis_autorange="reversed")
    left.plotly_chart(fig, width="stretch")
    right.markdown(f"""
**How to read it**
- **Both flag ({both}):** strongest leads. Two different methods agree.
- **Only MuleHunter-style flags ({int((a['agreement'] == C.MH_ONLY).sum())}):** behaviour looks mule-like, network is thin. Often a first complaint, a layer-2 account, or a false alarm.
- **Only Argus flags ({int((a['agreement'] == C.ARGUS_ONLY).sum())}):** network says hub, behaviour score rates it lower. Often cash-out mules or collectors holding funds.
- **Neither ({int((a['agreement'] == C.NEITHER).sum())}):** no action from this run.

The two disagreement cells go to the **Disagreement queue** page first.
""")
    if has_key:
        st.markdown("**Against the answer key** (synthetic demo sheets only; real data has no answer key)")
        st.dataframe(C.champion_challenger(a), hide_index=True, width="stretch")
        st.caption("The demo sheets were built to show Argus's patterns, so Argus looks very strong on them. "
                   "That is a limit of the demo data, not proof that Argus beats a real model.")

# ---------------------------------------------------------------- 3 queue
if page == TABS[2]:
    q = C.queue(a, show_ids)
    if q.empty:
        st.success("No disagreements at these cut-offs.")
    else:
        st.markdown(f"**{len(q)} accounts** where only one side flags, biggest score gap first. Each row shows "
                    "Argus's network reasons next to the simulated behaviour drivers, and what to check first.")
        st.dataframe(q.rename(columns={"agreement": "who flags", "argus_score": "Argus score", "mh_score": M.SHORT,
                                       "score_gap": "gap", "argus_reasons": "Argus network reasons",
                                       "mh_drivers": "MH-style drivers (simulated)", "check_first": "Check first",
                                       "confirmed_mule": "Confirmed mule (answer key)"}),
                     hide_index=True, width="stretch", height=520)
        st.download_button("Download the queue (CSV)", q.to_csv(index=False).encode(), "mulehunter_parallel_queue.csv",
                           "text/csv")
        st.caption("A queue entry opens a review. It never freezes an account. The analyst's decision on each "
                   "disagreement is the evidence that tells you which method to trust for which pattern.")

# ---------------------------------------------------------------- 4 MI
if page == TABS[3]:
    mi = C.monthly_mi(a)
    st.markdown("Month = month of the account's first complaint. **Overlap rate** = both flag, out of either flags.")
    st.dataframe(mi, hide_index=True, width="stretch")
    if len(mi):
        fig = go.Figure()
        for col, name, colour in (("both", "Both", K.BOTH_C), ("only_mh", "Only MH-style (sim.)", K.MH_C),
                                  ("only_argus", "Only Argus", K.ARGUS_C)):
            fig.add_bar(x=mi["month"], y=mi[col], name=name, marker_color=colour)
        K.style(fig, "Flags by month", h=360, legend=True)
        fig.update_layout(barmode="stack")
        st.plotly_chart(fig, width="stretch")
    if has_key:
        st.markdown("**Champion / challenger, whole run**")
        st.dataframe(C.champion_challenger(a), hide_index=True, width="stretch")
    else:
        st.caption("No answer key for this file, so caught and missed counts are left out.")
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        mi.to_excel(xw, sheet_name="Monthly MI", index=False)
        C.matrix(a).to_excel(xw, sheet_name="Agreement matrix")
        C.queue(a, show_ids).to_excel(xw, sheet_name="Disagreement queue", index=False)
        if has_key:
            C.champion_challenger(a).to_excel(xw, sheet_name="Champion challenger", index=False)
        tmi = C.typology_mi(a, L.TYPOLOGY_ORDER)
        if tmi is not None:
            tmi.to_excel(xw, sheet_name="Typology MI", index=False)
        pd.DataFrame({"About": ["MuleHunter-style score is SIMULATED. MuleHunter.AI has no public API.",
                                "Synthetic data only. Leads, never verdicts."]}).to_excel(xw, sheet_name="About", index=False)
    st.download_button("Download the MI pack (Excel)", buf.getvalue(), "mulehunter_parallel_MI.xlsx")

# ---------------------------------------------------------------- 5 typology MI
if page == TABS[4]:
    tmi = C.typology_mi(a, L.TYPOLOGY_ORDER)
    if tmi is None:
        st.info("Typology MI needs an answer key that names each account's role, as the 8 demo sheets have. "
                "Real data has no answer key: in a bank, confirmed outcomes and analyst decisions take its place.")
    else:
        st.markdown("Planted mules caught by **Argus**, by the **MuleHunter-style score (simulated)** and by **both "
                    "together**, pattern by pattern. This shows where each method is weak, not only that two catch more "
                    "than one. False flags are flagged accounts of that pattern the answer key does not call mules "
                    "(downstream one-off accounts, or ordinary accounts in the last row).")
        planted = tmi[tmi["planted_mules"] > 0]
        fig = go.Figure()
        for col, name, colour in (("argus_catch_pct", "Argus", K.ARGUS_C), ("mh_catch_pct", M.SHORT, K.MH_C),
                                  ("either_catch_pct", "Both together (either flags)", K.BOTH_C)):
            fig.add_bar(x=planted["typology"], y=planted[col], name=name, marker_color=colour,
                        text=planted[col].map(lambda v: f"{v:.0f}%"), textposition="outside")
        K.style(fig, "Catch rate by typology", h=400, legend=True)
        fig.update_layout(barmode="group", yaxis=dict(title="Planted mules caught (%)", range=[0, 115]))
        st.plotly_chart(fig, width="stretch")
        st.dataframe(tmi.rename(columns={"planted_mules": "planted mules", "argus_caught": "Argus caught",
                                         "mh_caught": "MH-style caught", "either_caught": "either caught",
                                         "argus_catch_pct": "Argus %", "mh_catch_pct": "MH-style %",
                                         "either_catch_pct": "either %", "missed_by_argus": "missed by Argus",
                                         "missed_by_mh": "missed by MH-style", "missed_by_both": "missed by both",
                                         "other_accounts": "other accounts", "argus_false_flags": "Argus false flags",
                                         "mh_false_flags": "MH-style false flags"}),
                     hide_index=True, width="stretch")
        st.markdown("**What it says**")
        for line in C.typology_findings(tmi):
            st.markdown(f"- {line}")
        st.caption("Small counts: some patterns have only 1 to 5 planted mules, so one account moves the rate a lot. "
                   "The demo sheets were built to show Argus's patterns. The MuleHunter-style score is simulated.")

# ---------------------------------------------------------------- 6 how it works
if page == TABS[5]:
    st.markdown(Path(__file__).with_name("docs").joinpath("HOW_IT_WORKS.md").read_text(encoding="utf-8"))
    st.markdown("**Simulated score weights** (edit `config/simulated_mh_weights.csv`)")
    st.dataframe(pd.read_csv(M.WEIGHTS_FILE), hide_index=True, width="stretch")
    if not has_profile:
        st.caption("No account profile in this run, so dormancy, account age, contact change and shared device "
                   "signals are off. Story 7 carries a profile.")

K.footer()
