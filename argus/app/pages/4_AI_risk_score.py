"""
ARGUS Phase 8 - AI risk score page (read-only).

Shows what ml/score_accounts.py and ml/record_reviews.py wrote:
1. Queue        - accounts by band, with the score, the reasons and the
                  Phase 7 watchlist score side by side.
2. Reviews      - analyst ratings and decisions (60%+ -> deeper investigation).
3. How it works - the model's signals in plain words, the bands and pass marks.
4. Run history  - every train, score, review, drift-check, comparison and
                  promotion run, with its fingerprint, and the latest
                  drift check and champion/challenger decision.

The page only reads. Training, scoring and recording reviews are done from
the ml/ scripts, so every change has a named person and an audit entry.
Synthetic data only in the repo. Investigative leads, never verdicts.
"""
import inspect
import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from db import run_query, data_loaded_at
import ai_risk_score as ai

BAND_COLOURS = {"Priority (same day)": "#c0392b", "Analyst review": "#d9822b",
                "Watchlist": "#e5b700", "Cleared": "#2e8b57",
                "Rule-confirmed: investigate": "#7d3c98"}

st.set_page_config(page_title="ARGUS AI risk score", layout="wide")
st.title("AI risk score")
st.caption("A learning score that flags accounts early, before your rule confirms them, "
           "with the reasons behind each score. Investigative leads, not verdicts.")


def show_chart(fig):
    if "width" in inspect.signature(st.plotly_chart).parameters:
        st.plotly_chart(fig, width="stretch", theme=None)
    else:
        st.plotly_chart(fig, use_container_width=True, theme=None)


def show_table(df):
    if "width" in inspect.signature(st.dataframe).parameters:
        st.dataframe(df, width="stretch", hide_index=True)
    else:
        st.dataframe(df, use_container_width=True, hide_index=True)


try:
    runs = run_query("SELECT run_id, run_kind, model_version, model_file_sha256, source, "
                     "data_from, data_to, settings_json, results_json, run_by, run_at "
                     "FROM ai_model_runs ORDER BY run_at DESC")
except Exception as err:
    st.error("Could not read the AI tables. Run ml/train_risk_model.py once (it creates the "
             f"tables and the grants), then refresh. Details: {err}")
    st.stop()

score_runs = runs[runs["run_kind"] == "score"]
if score_runs.empty:
    st.info("No scoring run yet. Train with ml/train_risk_model.py, then score with "
            "ml/score_accounts.py.")
    st.stop()

pick = st.selectbox("Scoring run", score_runs["run_id"].tolist(),
                    format_func=lambda r: f"{r}  (model "
                    f"{score_runs.set_index('run_id').loc[r, 'model_version']})")
run = score_runs.set_index("run_id").loc[pick]
settings = json.loads(run["settings_json"])
s = ai.load_settings()
s.update({k: v for k, v in settings.items() if k in s})

scores = run_query(
    "SELECT account_key, account_last4, complaints, layer1_complaints, rule_status, "
    "rule_reasons, score, band, qa_sample, raised_by, lowered_by, watchlist_score "
    "FROM ai_risk_scores WHERE run_id = %s", (pick,))
reviews = run_query(
    "SELECT account_key, analyst_id, checks_ticked, rating_pct, decision, note, recorded_at "
    "FROM ai_analyst_reviews WHERE score_run_id = %s", (pick,))
scores["ref"] = scores["account_key"].str[:8]

order = ["Rule-confirmed: investigate"] + ai.BAND_ORDER
counts = scores["band"].value_counts().reindex(order).fillna(0).astype(int)
cols = st.columns(len(order))
for c, b in zip(cols, order):
    c.metric(b, f"{counts[b]:,}")
st.caption(f"Scored {run['run_at']:%d %b %Y %H:%M} by {run['run_by']} on data "
           f"{run['data_from']} to {run['data_to']}. {int(scores['qa_sample'].sum())} cleared "
           f"accounts picked at random ({s['qa_sample_pct']:g}%) for a quality check. "
           f"Page data loaded at {data_loaded_at()}.")

tab_q, tab_r, tab_h, tab_runs = st.tabs(["Queue", "Analyst reviews", "How the score works",
                                         "Run history"])

with tab_q:
    left, right = st.columns([1, 2])
    with left:
        fig = go.Figure(go.Bar(x=counts.values, y=counts.index, orientation="h",
                               marker_color=[BAND_COLOURS[b] for b in counts.index],
                               text=counts.values, textposition="outside"))
        fig.update_layout(height=300, margin=dict(l=10, r=30, t=30, b=10),
                          title="Accounts by band", yaxis=dict(autorange="reversed"),
                          plot_bgcolor="white")
        show_chart(fig)
    with right:
        sc = scores.dropna(subset=["score"])
        fig = go.Figure(go.Histogram(x=sc["score"], xbins=dict(start=0, end=101, size=5),
                                     marker_color="#2370cd"))
        for v, name in ((s["band_watch_from"], "watchlist"), (s["band_analyst_from"], "analyst"),
                        (s["band_priority_from"], "priority")):
            fig.add_vline(x=v, line_dash="dash", line_color="#555",
                          annotation_text=f"{name} {v:g}", annotation_position="top")
        fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10),
                          title="Scores of accounts your rule has not confirmed yet",
                          xaxis_title="AI risk score", yaxis_title="accounts",
                          plot_bgcolor="white")
        show_chart(fig)

    bands = st.multiselect("Show bands", order, default=order[:3])
    view = scores[scores["band"].isin(bands)].copy()
    view["_o"] = view["band"].map({b: i for i, b in enumerate(order)})
    view = view.sort_values(["_o", "score"], ascending=[True, False])
    view["reasons"] = view["rule_reasons"].where(view["score"].isna(), view["raised_by"])
    show_table(view[["ref", "account_last4", "band", "score", "reasons", "lowered_by",
                     "complaints", "layer1_complaints", "watchlist_score"]]
               .rename(columns={"account_last4": "last 4", "score": "AI score",
                                "lowered_by": "lowered by",
                                "layer1_complaints": "layer-1 complaints",
                                "watchlist_score": "Phase 7 watchlist score"}))
    st.caption("Rule-confirmed accounts already meet your label rule, so they go straight to "
               "investigation and are not scored. The Phase 7 watchlist score (0-6) is shown "
               "beside the AI score for comparison.")

with tab_r:
    if reviews.empty:
        st.info("No analyst reviews recorded for this run yet. Fill the review queue in Excel, "
                "then run ml/record_reviews.py.")
    else:
        deeper = int((reviews["decision"] == "Deeper investigation").sum())
        a, b, c = st.columns(3)
        a.metric("Reviewed", len(reviews))
        b.metric(f"Rated {s['analyst_escalate_from']:g}%+ : deeper investigation", deeper)
        c.metric("Closed at analyst review", len(reviews) - deeper)
        r = reviews.merge(scores[["account_key", "ref", "account_last4", "score", "band"]],
                          on="account_key", how="left")
        show_table(r[["ref", "account_last4", "band", "score", "checks_ticked", "rating_pct",
                      "decision", "analyst_id", "note", "recorded_at"]]
                   .rename(columns={"account_last4": "last 4", "score": "AI score",
                                    "checks_ticked": "checks ticked", "rating_pct": "rating %"}))
    st.markdown("**Analyst checklist** (each check is worth its points; the rating is the total)")
    show_table(ai.load_checklist())

with tab_h:
    model = None
    for path in (Path(__file__).resolve().parents[2] / "ml" / "models" / f"{run['model_version']}.json",):
        if path.exists():
            model = json.loads(path.read_text(encoding="utf-8"))
    st.markdown(
        f"""
**What it does.** The model learns from past data which behaviour comes before your label
rule confirms an account as a mule, then scores accounts the rule has not confirmed yet.

**Label rule (what counts as a confirmed mule):** a hub with {s['label_hub_min_complaints']:g}+
complaints, or {s['label_layer1_min_complaints']:g}+ layer-1 complaints, or money links with
{s['label_min_hubs_linked']:g}+ hubs.

**Bands:** under {s['band_watch_from']:g} cleared, with {s['qa_sample_pct']:g}% checked at random;
{s['band_watch_from']:g}-{s['band_analyst_from'] - 1:g} watchlist, re-scored as new data arrives;
{s['band_analyst_from']:g}-{s['band_priority_from'] - 1:g} analyst review;
{s['band_priority_from']:g}+ priority, same day. An analyst rating of
{s['analyst_escalate_from']:g}%+ sends the account for deeper investigation.

**Pass marks:** false flags at most {s['pass_max_false_flag_pct']:g}% of genuine accounts
(target {s['target_false_flag_pct']:g}%); at least {s['pass_min_alert_precision_pct']:g}% of
alerts real mules; at least {s['pass_min_recall_pct']:g}% of known mules caught
(target {s['target_recall_pct']:g}%).

**Never used:** name, gender, age, religion, caste, language, occupation, PIN code, state,
district, police station, IFSC and bank name. The account profile loader drops any such
column before anything is stored.

**Version 2 signals:** account age at first complaint, a mobile or email change in the
30 days before, waking from dormant in the 90 days before, accounts opened the same day,
a device, mobile or IP shared with other accounts (and with confirmed mules), and the
share of organised-scam complaints (config/ai_fraud_type_groups.csv). An account with no
profile is scored as average on these, so a missing profile neither raises nor lowers it.

**Your link rule:** an account that shares a device, mobile or IP with
{s.get('link_rule_min_confirmed', 0):g} or more confirmed mules goes to analyst review
whatever its score (0 = off). Its reasons start with "LINK RULE". Its score is not changed.
""")
    if model:
        st.markdown("**The signals it learned, biggest effect first**")
        w = ai.weights_table(model)
        show_table(w[["meaning", "direction", "weight"]].round({"weight": 2}))
    else:
        st.caption("The model file for this run is not on this PC, so its weights are not shown.")

with tab_runs:
    import json as _json
    for kind, label in (("drift", "Latest drift check"), ("compare", "Latest champion / challenger")):
        last = runs[runs["run_kind"] == kind].head(1)
        if not last.empty:
            res = _json.loads(last.iloc[0]["results_json"] or "{}")
            if kind == "drift":
                st.markdown(f"**{label}** ({last.iloc[0]['run_id']}): {res.get('overall', '?')}")
            else:
                verdict = "challenger wins" if res.get("challenger_wins") else "keep current model"
                st.markdown(f"**{label}** ({last.iloc[0]['run_id']}): {verdict}: {res.get('reason', '')}")
    show = runs.copy()
    show["fingerprint"] = show["model_file_sha256"].str[:12]
    show_table(show[["run_id", "run_kind", "model_version", "fingerprint", "source", "data_from",
                     "data_to", "run_by", "run_at"]])
    try:
        chain = run_query("SELECT log_id, event_type, run_id, this_hash, event_at "
                          "FROM ai_audit_chain ORDER BY log_id DESC LIMIT 20")
        st.markdown("**Latest audit entries** (check them all with ml/verify_ai_chain.py)")
        chain["this_hash"] = chain["this_hash"].str[:16]
        show_table(chain)
    except Exception:
        pass
