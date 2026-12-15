"""ARGUS Review desk: the Dec 2026 upgrades in their own app, beside the Scenario lab.

Six tabs on the left: Alert review (disposition loop), Below-the-line testing, STR drafter, Tuning memos, QC sample
(four-eyes check of closed alerts), How it works.
Synthetic data only, built by generator.py with the same settings as the Scenario lab, so the same seed gives the same
alerts and the same decisions in both. Runs on http://127.0.0.1:8767. The ARGUS dashboard sidebar links straight to
each tab with ?tab=review, ?tab=btl, ?tab=str, ?tab=memo, ?tab=qc or ?tab=how.

Run from this folder:  streamlit run review_desk_app.py --server.port 8767
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import btl as B  # noqa: E402
import dispositions as D  # noqa: E402
import generator as G  # noqa: E402
import integrations as I  # noqa: E402
import lab as L  # noqa: E402
import memo_pack as MP  # noqa: E402
import qc_sample as QC  # noqa: E402
import rules as R  # noqa: E402
import str_drafter as STR  # noqa: E402
import versions as V_  # noqa: E402
from typologies import label as tlabel  # noqa: E402

_dash = HERE.parent / "dashboard"
try:
    if (_dash / "theme.py").exists():
        sys.path.insert(0, str(_dash))
    import theme as T  # noqa: E402
except Exception:  # pragma: no cover
    class T:  # minimal stand-in
        BG, PANEL, TEXT, MUTED = "#0B1530", "#14224A", "#EAF0FF", "#9FB1DD"
        CYAN, CORAL, GOLD, MINT, VIOLET, ORANGE, BLUE = "#22C7FF", "#FF6B7A", "#FFC83D", "#4FE3A1", "#A98BFF", "#FF9A3C", "#5B8CFF"
        GRID = "rgba(160,180,230,0.14)"
        FONT = "Segoe UI, Arial, sans-serif"
        CSS = "<style>.kpi{border-radius:12px;padding:10px 14px;background:#14224A;border-left:6px solid var(--c)}</style>"

st.set_page_config(page_title="ARGUS | Review desk", page_icon="🔎", layout="wide", initial_sidebar_state="expanded")
st.markdown(T.CSS, unsafe_allow_html=True)
st.markdown("""<style>
.lab-say{background:rgba(79,227,161,.08);border-left:4px solid #4FE3A1;padding:9px 13px;border-radius:6px;color:#EAF0FF;font-size:.93rem;margin:6px 0}
.logic{background:rgba(169,139,255,.10);border-left:4px solid #A98BFF;padding:9px 13px;border-radius:6px;color:#EAF0FF;font-size:.92rem;margin:4px 0 8px}
</style>""", unsafe_allow_html=True)

COL = dict(caught=T.MINT, missed=T.CORAL, wrong=T.GOLD, also=T.CYAN, alerts=T.VIOLET)
PLAIN = {"displayModeBar": False}
LAB_URL = "http://127.0.0.1:8766"


def kpi(col, lab_, val, sub, colour):
    col.markdown(f'<div class="kpi" style="--c:{colour}"><div class="l">{lab_}</div><div class="v">{val}</div>'
                 f'<div class="s">{sub}</div></div>', unsafe_allow_html=True)


def say(text):
    st.markdown(f'<div class="lab-say">{text}</div>', unsafe_allow_html=True)


def fig_base(fig, h=330):
    fig.update_layout(height=h, margin=dict(l=10, r=10, t=36, b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family=T.FONT, color=T.TEXT), legend=dict(orientation="h", y=1.12, x=0))
    fig.update_xaxes(gridcolor=T.GRID)
    fig.update_yaxes(gridcolor=T.GRID)
    return fig


def pct(x):
    return "n/a" if x is None else f"{x:.0%}"


# ------------------------------------------------------------------ data (same settings as the Scenario lab)
@st.cache_resource(show_spinner="Building fictional test data...", max_entries=4)
def get_lab(n_genuine, mules, looks, difficulty, seed):
    ds = G.generate(n_genuine=n_genuine, mules_per_typology=mules, lookalikes_per_typology=looks, difficulty=difficulty, seed=seed)
    return L.Lab(ds, R.load_config())


if "cfg" not in st.session_state:
    st.session_state["cfg"] = R.load_config()
cfg = st.session_state["cfg"]

TABS = {"review": "🔎 Alert review", "btl": "📉 Below-the-line", "str": "📝 STR drafter", "memo": "🗂 Tuning memos",
        "qc": "✅ QC sample", "how": "ℹ️ How it works"}
want = st.query_params.get("tab", "review")
sb = st.sidebar
sb.markdown("## 🔎 ARGUS Review desk")
sb.caption("Investigator decisions, below-the-line testing, STR drafts and four-eyes QC, on fictional data")
tab = sb.radio("Tab", list(TABS.values()), index=list(TABS).index(want) if want in TABS else 0, key="tab",
               label_visibility="collapsed")
sb.markdown("### Test data")
sb.caption("Keep these the same as in the Scenario lab so both show the same alerts.")
n_gen = sb.slider("Genuine customers", 300, 3000, 1200, 100)
n_mule = sb.slider("Planted mules per typology", 5, 50, 20)
n_look = sb.slider("Look-alikes per typology", 0, 50, 20)
diff = sb.radio("How hard to catch", list(G.DIFFICULTY), index=1, horizontal=True)
seed = int(sb.number_input("Seed (same seed = same data)", 1, 99999, 7))
lab = get_lab(n_gen, n_mule, n_look, diff, seed)
ds = lab.ds
sb.caption(f"{len(ds.accounts):,} accounts · {len(ds.txns):,} transactions · data key {D.dataset_key(ds)[:8]}")
sb.markdown("### Scenario")
sid = sb.selectbox("Scenario rule", list(R.RULES), format_func=lambda s: f"{s} · {R.RULES[s]['name']}")
setting = cfg[sid]
sb.caption("Rule settings are the saved file defaults. Change and save them in the Scenario lab.")
minutes = sb.number_input("Analyst minutes per alert (assumption)", 5, 240, 30, 5)
sb.markdown("### Links")
sb.link_button("🧪 Open Scenario lab ↗", LAB_URL, width="stretch")
aeg_ok, aeg_msg = I.aegis_available()
sb.caption(("AEGIS linked. " if aeg_ok else "AEGIS not found; drafts go to governance_outbox. ") + aeg_msg + ".")

st.markdown('<div class="hero"><div><h1>ARGUS · Review desk</h1><div class="sub">Decide alerts · test below the line · draft the STR '
            'for sign-off</div></div><span class="badge">Synthetic data only · never files</span></div>', unsafe_allow_html=True)
st.markdown(f'<div class="logic"><b>{sid} · {R.RULES[sid]["name"]}:</b> {R.logic_text(sid, setting)}</div>', unsafe_allow_html=True)


def account_view(aid, res, show_truth=False):
    tx = ds.txns[ds.txns["account_id"] == aid].copy()
    acc = ds.accounts.set_index("account_id").loc[aid]
    al = res["alerts"].set_index("account_id")
    truth = (f" · truth: **{acc['role']}**" + (f" ({tlabel(acc['typology'])})" if isinstance(acc["typology"], str) else "")) \
        if show_truth else ""
    st.markdown(f"**{aid}** · {acc['segment']} · opened {acc['open_date'].date()} · declared income "
                f"{STR.inr(acc['declared_monthly_income'])}{truth}")
    tx = tx[tx["timestamp"] >= G.PERIOD_START - pd.Timedelta(days=10)]
    fig = go.Figure()
    for d, c, nm in (("CR", T.MINT, "Money in"), ("DR", T.CORAL, "Money out")):
        x = tx[tx["direction"] == d]
        fig.add_scatter(x=x["timestamp"], y=x["amount"], mode="markers", name=nm, marker=dict(color=c, size=8, opacity=.85),
                        text=x["channel"] + " · " + x["counterparty_type"].fillna(""),
                        hovertemplate="%{x}<br>₹%{y:,.0f}<br>%{text}<extra></extra>")
    if aid in al.index:
        fig.add_vrect(x0=al.loc[aid, "window_start"], x1=al.loc[aid, "alert_time"], fillcolor=T.VIOLET, opacity=.18, line_width=0,
                      annotation_text="alert window", annotation_position="top left")
    fig.update_yaxes(type="log", title="₹ (log scale)")
    st.plotly_chart(fig_base(fig, 300), config=PLAIN, key=f"acc_{aid}")
    show = tx[["timestamp", "direction", "amount", "channel", "counterparty", "counterparty_type", "device_id", "location"]]
    st.dataframe(show.sort_values("timestamp"), hide_index=True, height=240)

# ================================================================== PAGE · Alert review (dispositions)
if tab == TABS["review"]:
    chk = D.verify()
    if not chk["ok"]:
        st.error(f"The disposition file fails its check at line {chk['first_bad']}: {chk['problem']}. New decisions are blocked until it is restored.")
    q = D.alert_queue(lab, sid, setting)
    live_last = D.latest()
    show_sim = st.checkbox("Count decisions made by the simulated investigator", value=True,
                           help="Untick to see only decisions typed by a named person.")
    perf_all = D.performance(include_simulated=show_sim, tier_fn=L.TM.tier)
    pr = perf_all[perf_all["scenario_id"] == sid]
    pr = pr.iloc[0] if len(pr) else None
    c = st.columns(6)
    kpi(c[0], "Alerts", len(q), f"{sid} with current settings", COL["alerts"])
    kpi(c[1], "Reviewed", int((q["status"] != "pending").sum()), "latest decision counts", T.BLUE)
    kpi(c[2], "Pending", int((q["status"] == "pending").sum()), "waiting for an investigator", T.ORANGE)
    kpi(c[3], "True positive", int(pr["true_positive"]) if pr is not None else 0, "still suspicious", COL["caught"])
    kpi(c[4], "False positive", int(pr["false_positive"]) if pr is not None else 0,
        (pr["top_fp_reason"] or "") if pr is not None else "", COL["wrong"])
    kpi(c[5], "Precision (decisions)", f"{pr['precision_pct']}%" if pr is not None and pr["precision_pct"] is not None else "n/a",
        f"THEMIS tier on yield: {pr['tier_on_yield']}" if pr is not None and pr["tier_on_yield"] else "no decisions yet", COL["also"])
    say("Precision from decisions is what a bank can measure. It does not show the mules a rule never alerted on; "
        "for that, review a below-the-line sample (below) and use the Below-the-line tab.")
    source = st.radio("Work on", ["Live alerts", "Below-the-line sample"], horizontal=True)
    if source == "Below-the-line sample":
        s1, s2 = st.columns([1, 3])
        n_s = s1.number_input("Sample size", 5, 100, 20, 5)
        if s1.button("Draw a BTL sample"):
            st.session_state[f"btl_sample_{sid}"] = B.sample(lab, sid, setting, n=int(n_s), seed=seed)
        work = st.session_state.get(f"btl_sample_{sid}")
        if work is not None and len(work):
            work = work.assign(status=work["alert_id"].map(live_last.set_index("alert_id")["decision"] if len(live_last) else {}).fillna("pending"))
        s2.caption("Accounts that do not alert today but would with every threshold at 70% (THEMIS band). Investigators review a random "
                   "sample on purpose; its hit rate tells the tuning team whether the line is in the right place.")
        is_btl = True
    else:
        work, is_btl = q, False
    if work is None or not len(work):
        st.info("Nothing to review here yet." if not is_btl else "Draw a sample first (it may be empty if nothing sits just below the line).")
    else:
        hide = [x for x in ("role", "typology", "lookalike_of") if x in work.columns]
        answer = st.checkbox("Show the answer key (lab only: a real investigator never sees this)", value=False)
        view = work if answer else work.drop(columns=hide)
        st.dataframe(view.drop(columns=["alert_t", "dataset_key", "setting_fp"]), hide_index=True, height=260)
        order = list(work.sort_values("status", key=lambda s: s != "pending")["alert_id"])
        a_id = st.selectbox("Alert to decide", order, format_func=lambda a: f"{a} · {work.set_index('alert_id').loc[a, 'account_id']} · "
                                                                            f"{work.set_index('alert_id').loc[a, 'status']}")
        row = work.set_index("alert_id").loc[a_id]
        st.markdown(f'<div class="logic"><b>Why it {"would alert" if is_btl else "alerted"}:</b> {row["reason"]}</div>', unsafe_allow_html=True)
        dec = st.radio("Decision", list(D.DECISIONS), format_func=D.DECISIONS.get, horizontal=True, key=f"dec_{a_id}")
        with st.form(f"disp_{a_id}"):
            rc = st.selectbox("Reason", list(D.REASONS[dec]), format_func=D.ALL_REASONS.get)
            note = st.text_area("Note (why)", placeholder="e.g. 7 unrelated senders, 90% out by ATM at 3 places overnight; customer gave no reason")
            who = st.text_input("Investigator", "Surojit S Pal")
            okd = st.form_submit_button("Record decision", type="primary")
        if okd:
            try:
                D.record(alert={**row.to_dict(), "alert_id": a_id}, decision=dec, reason_code=rc, note=note, actor=who,
                         btl_sample=is_btl, level="70-100%" if is_btl else None)
                st.success(f"Recorded {D.DECISIONS[dec].split(':')[0].lower()} for {a_id}.")
                st.rerun()
            except D.DispositionError as exc:
                st.warning(str(exc))
        with st.expander("Look at this account"):
            account_view(row["account_id"], lab.run(sid, setting), show_truth=answer)
        with st.expander("Simulated investigator (synthetic demo)"):
            st.caption("Fills the pending alerts on screen from the answer key, wrong on a share you choose. Every such line is marked "
                       "simulated and can be left out with the tick box at the top.")
            acc_ = st.slider("Accuracy of the simulated investigator", 0.5, 1.0, 0.95, 0.05)
            if st.button("Fill pending alerts"):
                n_done = D.simulate(lab, work, accuracy=acc_, seed=seed, btl_sample=is_btl, level="70-100%" if is_btl else None)
                st.success(f"Filled {n_done} alerts.")
                st.rerun()
    st.markdown("#### What the decisions say, rule by rule")
    st.dataframe(perf_all, hide_index=True)
    mix = D.reason_mix(scenario_id=sid, include_simulated=show_sim)
    if len(mix):
        fig = go.Figure(go.Bar(x=mix["alerts"], y=mix["reason"], orientation="h",
                               marker_color=[COL["caught"] if d == "true_positive" else COL["wrong"] for d in mix["decision"]]))
        st.plotly_chart(fig_base(fig.update_layout(title=f"Reasons given for {sid} decisions"), 260), config=PLAIN, key=f"mix_{sid}")
    st.markdown("#### Tuning from decisions: raise one threshold")
    tune = D.above_line_tuning(None, sid, setting, include_simulated=show_sim, alert_ids=q["alert_id"])
    if tune.empty:
        st.info("Record some decisions on live alerts first.")
    else:
        loss = st.slider("True positives you accept to lose (%)", 0, 25, 0)
        tg = B.tighten(tune, loss)
        say(tg.iloc[0]["why"] if tg.iloc[0]["action"] != "Hold" else "No single raise removes false positives without losing true positives.")
        st.dataframe(tg, hide_index=True)
        with st.expander("All steps"):
            st.dataframe(tune, hide_index=True)
    st.markdown("#### Send to THEMIS")
    e1, e2 = st.columns([1, 2])
    if e1.button("Export decisions for THEMIS", type="primary"):
        pth = D.export_for_themis()
        e2.success(f"Saved {pth.name} ({len(D.themis_feed())} reviewed alerts).")
    feed = D.themis_feed()
    e1.download_button("Download themis_feed.csv", feed.to_csv(index=False), "themis_feed.csv", "text/csv")
    e2.caption("THEMIS reads it with:  `cd themis`  then  `python -m tuning.disposition_feed`  (add `--real-only` to leave out "
               "simulated decisions).")
    with st.expander(f"Decision history (audit trail) · chain check {'OK' if chk['ok'] else 'FAILED'} · {chk['lines']} lines"):
        st.dataframe(D.frame().drop(columns=["measures"]), hide_index=True)

# ================================================================== PAGE · STR drafter
elif tab == TABS["str"]:
    st.caption("Drafts a suspicious transaction report narrative from one reviewed alert. The draft goes to AEGIS as pending and needs the "
               "named owner (Principal Officer) and reviewer to sign. ARGUS never files anything.")
    q = D.alert_queue(lab, sid, setting)
    tp = q[q["status"] == "true_positive"]
    allow_sim = st.checkbox("Allow drafts from simulated decisions (demo only)", value=True)
    if tp.empty:
        st.info(f"No {sid} alert is marked true positive yet. Review alerts on the Alert review tab first.")
    else:
        a_id = st.selectbox("Reviewed alert (true positive)", list(tp["alert_id"]),
                            format_func=lambda a: f"{a} · {tp.set_index('alert_id').loc[a, 'account_id']} · {tp.set_index('alert_id').loc[a, 'segment']}")
        if st.button("Draft the narrative", type="primary"):
            try:
                st.session_state["str_draft"] = STR.draft(lab, sid, setting, tp.set_index("alert_id").loc[a_id].to_dict() | {"alert_id": a_id},
                                                          allow_simulated=allow_sim)
            except STR.DraftRefused as exc:
                st.warning(str(exc))
                st.session_state.pop("str_draft", None)
        d = st.session_state.get("str_draft")
        if d and d["alert_id"] == a_id:
            for w in d["warnings"]:
                st.warning(w)
            st.caption(f"{d['generated_by']} · AI polish {'used' if d['llm_used'] else 'off'} · not filed")
            left, right = st.columns([1.6, 1])
            with left:
                if d["llm_used"]:
                    st.markdown(d["text"].replace("\n", "  \n"))
                else:
                    for h, t in d["sections"]:
                        st.markdown(f"**{h}**  \n{t}")
            with right:
                st.markdown("**Facts used (check each one)**")
                st.dataframe(STR.facts_table(d["facts"]), hide_index=True, height=420)
            b1, b2 = st.columns(2)
            b1.download_button("Download draft (Markdown)", STR.markdown(d), f"STR_draft_{d['account_id']}.md", "text/markdown",
                               width="stretch")
            if b2.button("Send to AEGIS for sign-off", width="stretch"):
                STR.save(d)
                out = STR.submit(d)
                (st.success if out["ok"] else st.error)(out["message"])
    st.markdown("#### AEGIS sign-off queue for STR drafts")
    items = STR.queue_items()
    if items:
        st.dataframe(pd.DataFrame(items), hide_index=True)
    else:
        st.caption("Nothing in the queue yet, or AEGIS is not found (drafts then go to governance_outbox/).")


# ================================================================== TAB · Below the line
elif tab == TABS["btl"]:
    st.markdown("#### One threshold at a time")
    st.caption("Each threshold is lowered on its own in steps (95% down to 70% of today's value) while the others stay as they are. "
               "Real hits among the extra alerts are counted two ways: with the lab's answer key (exact, lab only) and as a bank would, "
               "from investigators' decisions (Alert review tab): a reviewed below-the-line sample, or the rule's precision as an upper bound.")
    tab = B.stepped(lab, sid, setting, minutes_per_alert=minutes)
    base_n = lab.run(sid, setting)["n_alerts"]
    o1, o2, o3 = st.columns(3)
    basis = o1.radio("Judge extra alerts by", ["Answer key (lab only)", "Estimate from investigator decisions"], horizontal=False)
    min_p = o2.slider("Extra alerts must be at least this productive (%)", 5, 80, int(B.GREEN_YIELD),
                      help="Default is the THEMIS green yield (20%).")
    budget = o3.slider("Extra alerts allowed (% of today's alerts)", 5, 100, 25)
    rec = B.recommend(tab, base_n, basis="estimate" if basis.startswith("Estimate") else "answer_key",
                      min_precision=min_p, max_extra_pct=budget)
    hr, src, _ = B.hit_rate(sid)
    st.caption(f"Investigator hit rate used for the estimate: {pct(hr) if hr is not None else 'none'} ({src}).")
    say(B.headline(rec))
    st.dataframe(rec.drop(columns=["scale"]), hide_index=True)
    pick_par = st.selectbox("Show the steps for", list(dict.fromkeys(tab["parameter"])),
                            format_func=lambda p: setting["meta"].get(p, {}).get("label", p))
    g = tab[tab["parameter"] == pick_par]
    fig = go.Figure()
    fig.add_bar(x=g["step"], y=g["extra_true_answer_key"], name="Extra real (answer key)", marker_color=COL["caught"])
    fig.add_bar(x=g["step"], y=g["extra_genuine_answer_key"], name="Extra genuine (answer key)", marker_color=COL["wrong"])
    if g["est_extra_true"].notna().any():
        fig.add_scatter(x=g["step"], y=g["est_extra_true"], name="Estimated real (decisions)", mode="lines+markers",
                        line=dict(color=T.CYAN, width=3))
    st.plotly_chart(fig_base(fig.update_layout(barmode="stack", title="Extra alerts when only this threshold moves"), 300),
                    config=PLAIN, key=f"btl1_{sid}_{pick_par}")
    movable = rec[rec["action"] != "Hold"]
    if len(movable):
        mv = st.selectbox("Recommendation to try", list(movable["parameter"]),
                          format_func=lambda p: f"{movable.set_index('parameter').loc[p, 'label']}: {movable.set_index('parameter').loc[p, 'action']}")
        if st.button("Put it in the working settings", key=f"apply_btl_{sid}"):
            B.apply(setting, sid, mv, float(movable.set_index("parameter").loc[mv, "scale"]))
            st.rerun()
        st.caption("This changes the settings on this screen only. To keep it, set the same value in the Scenario lab, save a "
                   "version there and send it to AEGIS as a proposed change.")
    with st.expander("All steps (full table)"):
        st.dataframe(tab.drop(columns=["scale"]), hide_index=True)
    with st.expander("Below-the-line sample: what investigators found"):
        perf = D.performance(tier_fn=L.TM.tier, scenario_id=sid)
        if perf.empty or not int(perf.iloc[0]["btl_reviewed"]):
            st.caption("No below-the-line sample reviewed yet. Draw one on the Alert review tab.")
        else:
            r0 = perf.iloc[0]
            st.markdown(f"{int(r0['btl_reviewed'])} sampled accounts reviewed, {int(r0['btl_true_positive'])} found suspicious "
                        f"(hit rate {r0['btl_hit_rate_pct']}%). THEMIS treats a hit rate over 20% below the line as a sign the "
                        "threshold is too high.")
    with st.expander("All thresholds together (lab answer key)"):
        st.dataframe(lab.btl_ladder(sid, setting), hide_index=True)

# ================================================================== TAB · Tuning memos
elif tab == TABS["memo"]:
    st.caption("One page of evidence per threshold change: what changed and why, the Scenario lab result before and after on the "
               "same test data, investigators' decisions, the below-the-line view, and the AEGIS sign-off. Each memo uses the test "
               "data saved with the version, not the sliders on the left.")
    say(MP.DOC_ONLY)
    m1, m2 = st.columns([1, 1])
    scope = m1.radio("Changes to show", [f"Only {sid}", "All scenarios"], horizontal=True, key="memo_scope")
    memo_sim = m2.checkbox("Count decisions made by the simulated investigator", value=True, key="memo_sim",
                           help="Untick to count only decisions typed by a named person. Simulated decisions never count as evidence "
                                "in the checklist either way.")
    pairs = MP.changes(None if scope.startswith("All") else sid)
    if not pairs:
        st.info("No threshold change saved yet" + ("" if scope.startswith("All") else f" for {sid}") + ". In the Scenario lab, save two "
                "different versions of a scenario on the Versions page; each change then gets a memo here.")
    else:
        lst = pd.DataFrame([dict(scenario=n["scenario_id"], change=f"v{o['version']} to v{n['version']}",
                                 what="; ".join(V_.diff(o["settings"], n["settings"])), saved=n["saved_at"], by=n["author"],
                                 reason=n["reason"], aegis=MP.aegis_signoffs(n["scenario_id"], n["version"], n.get("fingerprint"))["status"])
                            for o, n in pairs])
        st.dataframe(lst, hide_index=True)
        pick = st.selectbox("Memo to open", list(range(len(pairs))), index=len(pairs) - 1, key="memo_pick",
                            format_func=lambda i: f"{pairs[i][1]['scenario_id']} v{pairs[i][0]['version']} to v{pairs[i][1]['version']}: "
                                                  f"{pairs[i][1]['reason'][:60]}")
        older, newer = pairs[pick]
        with st.spinner("Re-running both versions on their test data..."):
            ev = MP.gather(newer["scenario_id"], older, newer, include_simulated=memo_sim, minutes_per_alert=minutes)
        (st.success if ev["readiness"] == "Evidence complete" else st.warning)(f"{ev['memo_id']} · {ev['readiness']}")
        gen = MP.now_utc()
        d1, d2, d3 = st.columns(3)
        d1.download_button("Download memo (HTML, print to PDF)", MP.render_html(ev, gen), f"{ev['memo_id']}.html", "text/html",
                           width="stretch")
        d2.download_button("Download memo (Markdown)", MP.render_markdown(ev, gen), f"{ev['memo_id']}.md", "text/markdown",
                           width="stretch")
        d3.download_button("Download evidence (JSON)", json.dumps(ev, indent=1, ensure_ascii=False), f"{ev['memo_id']}.json",
                           "application/json", width="stretch")
        with st.container(border=True):
            st.markdown(MP.render_markdown(ev, gen))
    st.markdown("#### Memo pack")
    st.caption("Every change in scope, one memo each, with an index, the evidence files and a SHA-256 manifest, in one zip. "
               "Saved in scenario_lab/memo_packs (kept out of git).")
    if st.button("Build memo pack", type="primary", disabled=not pairs):
        with st.spinner("Building the pack..."):
            res = MP.build_pack(None if scope.startswith("All") else sid, include_simulated=memo_sim, minutes_per_alert=minutes)
        st.session_state["memo_pack"] = (res["zip"].name, res["zip"].read_bytes(), len(res["memos"]))
    mp = st.session_state.get("memo_pack")
    if mp:
        st.success(f"Built {mp[0]} with {mp[2]} memo(s).")
        st.download_button("Download memo pack (zip)", mp[1], mp[0], "application/zip")
    st.link_button("🧪 Save a new version in the Scenario lab ↗", LAB_URL)

# ================================================================== TAB · QC sample (four eyes)
elif tab == TABS["qc"]:
    st.caption("A second reviewer re-checks a random sample of closed alerts against a five-point scoring sheet. The QC reviewer "
               "must be a different person from the investigator who closed the alert. Results show pass and fail rates by "
               "investigator and by scenario, the criteria that fail most and a rework list.")
    say(QC.DOC_ONLY)
    qchk = QC.verify()
    if not qchk["ok"]:
        st.error(f"The QC file fails its check at line {qchk['first_bad']}: {qchk['problem']}. New QC entries are blocked until it is restored.")
    cfg_all = st.session_state["cfg"]

    st.markdown("#### 1 · Draw a sample of closed alerts")
    d1, d2, d3 = st.columns(3)
    qc_scope = d1.radio("Closed alerts from", [f"Only {sid}", "All scenarios"], horizontal=True, key="qc_scope")
    qc_rate = d2.slider("Share of each investigator's closed alerts (%)", 5, 50, 10, 5, key="qc_rate")
    qc_min = d3.number_input("At least this many per investigator", 1, 20, 3, key="qc_min")
    e1, e2, e3 = st.columns(3)
    qc_incl_sim = e1.checkbox("Include decisions by the simulated investigator (demo)", value=True, key="qc_incl_sim")
    qc_incl_btl = e2.checkbox("Include below-the-line sample reviews", value=False, key="qc_incl_btl")
    qc_lead = e3.text_input("QC lead drawing the sample", "", placeholder="Name", key="qc_lead")
    scope_sid = None if qc_scope.startswith("All") else sid
    pop = QC.closed_population(include_simulated=qc_incl_sim, include_btl=qc_incl_btl, scenario_id=scope_sid)
    if pop.empty:
        st.info("No closed alerts in scope. Record decisions on the Alert review tab first (or use its simulated investigator).")
    else:
        st.dataframe(QC.plan(pop, qc_rate / 100, int(qc_min)), hide_index=True)
        st.caption(f"{len(pop)} closed alerts in scope. Random within each investigator, seed {seed} (left). "
                   "Alerts whose current decision was sampled before are not drawn again.")
        if st.button("Draw QC sample", type="primary", disabled=not qchk["ok"]):
            try:
                new = QC.draw_sample(drawn_by=qc_lead, rate=qc_rate / 100, min_per_reviewer=int(qc_min), seed=seed,
                                     scenario_id=scope_sid, include_simulated=qc_incl_sim, include_btl=qc_incl_btl)
                st.session_state["qc_pick"] = new["sample_id"]
                st.success(f"Drew {new['sample_id']} with {len(new['items'])} alerts.")
                st.rerun()
            except QC.QCError as exc:
                st.warning(str(exc))

    st.markdown("#### 2 · Review the sample")
    smps = QC.samples()
    if not smps:
        st.info("No QC sample yet. Draw one above.")
    else:
        ids = [x["sample_id"] for x in reversed(smps)]
        meta = {x["sample_id"]: x for x in smps}
        cur = st.session_state.get("qc_pick")
        pick = st.selectbox("QC sample", ids, index=ids.index(cur) if cur in ids else 0, key="qc_sample_sel",
                            format_func=lambda i: f"{i} · {len(meta[i]['items'])} alerts · drawn {meta[i]['ts'][:16]} by {meta[i]['drawn_by']}")
        sh = QC.sheet(pick)
        p1, p2, p3 = st.columns(3)
        kpi(p1, "In sample", len(sh), f"{meta[pick]['method']['rate']:.0%} per investigator, min {meta[pick]['method']['min_per_reviewer']}", T.BLUE)
        kpi(p2, "QC done", int((sh["qc_status"] == "done").sum()), "latest review counts", COL["caught"])
        kpi(p3, "QC pending", int((sh["qc_status"] == "pending").sum()), "waiting for a second reviewer", T.ORANGE)
        st.dataframe(sh, hide_index=True, height=240)
        order = list(sh.sort_values("qc_status", key=lambda x: x != "pending")["alert_id"])
        q_id = st.selectbox("Alert to check", order, key="qc_alert",
                            format_func=lambda a: f"{a} · {sh.set_index('alert_id').loc[a, 'investigator']} · "
                                                  f"{sh.set_index('alert_id').loc[a, 'decision']} · {sh.set_index('alert_id').loc[a, 'qc_status']}")
        item = next(i for i in meta[pick]["items"] if i["alert_id"] == q_id)
        line = QC.latest_line(q_id) or {}
        if bool(sh.set_index("alert_id").loc[q_id, "decision_changed"]):
            st.warning("The investigator changed this decision after the sample was drawn. QC checks the decision as sampled; "
                       "the review will be marked 'changed since sample'.")
        with st.container(border=True):
            st.markdown(f"**Decision under check:** {D.DECISIONS[item['decision']]} · reason: "
                        f"{D.ALL_REASONS.get(item['reason_code'], item['reason_code'])} · by **{item['investigator']}**"
                        f"{' (simulated)' if item['simulated'] else ''}")
            st.markdown(f"**Investigator's note:** {line.get('note') or '(none)'}")
            ms = line.get("measures") or {}
            st.caption("Measures stored with the decision: " + (", ".join(f"{k} = {v}" for k, v in ms.items()) if ms else "none"))
        has_str = QC.str_on_file(q_id, aegis_items=STR.queue_items() if aeg_ok else None)
        tips = QC.suggest(item, line, has_str)
        with st.expander("Look at this account (decide on your own before reading the note)"):
            if item["account_id"] in set(ds.accounts["account_id"]) and item["scenario_id"] in cfg_all:
                account_view(item["account_id"], lab.run(item["scenario_id"], cfg_all[item["scenario_id"]]))
            else:
                st.caption("This alert was closed on other test data. Set the same test data on the left to look at the account.")
        with st.form(f"qc_form_{pick}_{q_id}"):
            got = {}
            for c in QC.CRITERIA:
                got[c["key"]] = st.radio(f"{c['label']} · weight {c['weight']}{' · critical' if c['critical'] else ''}",
                                         list(QC.SCORES), format_func=QC.SCORE_WORDS.get, horizontal=True, help=c["question"],
                                         key=f"qc_{c['key']}_{pick}_{q_id}")
                st.caption(f"{c['question']}  \n_Check:_ {tips[c['key']]}")
            q_comment = st.text_area("Comments (needed when anything is short of Met)",
                                     placeholder="e.g. Note says 'mule' but does not say what the customer was asked; STR reason not written")
            q_who = st.text_input("QC reviewer (not the investigator)", "", placeholder="Name")
            q_ok = st.form_submit_button("Record QC review", type="primary")
        if q_ok:
            try:
                r = QC.record_review(sample_id=pick, alert_id=q_id, scores=got, qc_reviewer=q_who, comments=q_comment)
                (st.success if r["outcome"] == "Pass" else st.error)(
                    f"{r['outcome']} · score {r['score_pct']}%" + (f" · {'; '.join(r['fail_reasons'])}" if r["fail_reasons"] else "")
                    + (" · added to the rework list" if r["rework"] else ""))
            except QC.QCError as exc:
                st.warning(str(exc))
        with st.expander("Simulated QC reviewer (synthetic demo)"):
            st.caption("Fills the pending QC reviews in this sample from the answer key: a wrong decision fails Correct disposition "
                       "and STR decision; the stock simulated note gets Partly met on rationale. Every such line is marked simulated.")
            if st.button("Fill pending QC reviews", key="qc_sim"):
                n_q = QC.simulate(lab, pick, seed=seed)
                st.success(f"Filled {n_q} QC reviews.")
                st.rerun()

    st.markdown("#### 3 · QC results")
    r1, r2 = st.columns(2)
    res_scope = r1.radio("Results for", ["All samples", "The sample selected above"], horizontal=True, key="qc_res_scope",
                         disabled=not smps)
    res_sim = r2.checkbox("Count simulated decisions and reviews", value=True, key="qc_res_sim",
                          help="Untick to count only alerts closed by a named investigator and checked by a named QC reviewer.")
    res_sample = pick if smps and res_scope.startswith("The sample") else None
    by_inv = QC.results("investigator", include_simulated=res_sim, sample_id=res_sample)
    by_sc = QC.results("scenario_id", include_simulated=res_sim, sample_id=res_sample)
    tot = by_inv[by_inv["investigator"] == "All"]
    tot = tot.iloc[0] if len(tot) else None
    k = st.columns(4)
    kpi(k[0], "QC reviewed", int(tot["reviewed"]) if tot is not None else 0,
        f"of {int(tot['sampled'])} sampled" if tot is not None else "nothing sampled", T.BLUE)
    kpi(k[1], "Pass rate", f"{tot['pass_rate_pct']}%" if tot is not None and tot["pass_rate_pct"] is not None else "n/a",
        f"pass mark {QC.PASS_MARK:.0f}%, no critical miss", COL["caught"])
    kpi(k[2], "Average score", f"{tot['avg_score_pct']}%" if tot is not None and tot["avg_score_pct"] is not None else "n/a",
        "weighted scoring sheet", COL["also"])
    kpi(k[3], "Rework", int(tot["rework"]) if tot is not None else 0, "QC disagrees with the decision", COL["missed"])
    shown = by_inv[(by_inv["investigator"] != "All") & by_inv["reviewed"].astype(int).gt(0)]
    if len(shown):
        fig = go.Figure()
        fig.add_bar(x=shown["investigator"], y=shown["passed"], name="Pass", marker_color=COL["caught"])
        fig.add_bar(x=shown["investigator"], y=shown["failed"], name="Fail", marker_color=COL["missed"])
        st.plotly_chart(fig_base(fig.update_layout(barmode="stack", title="QC outcome by investigator"), 280), config=PLAIN, key="qc_inv")
    st.markdown("**By investigator**")
    st.dataframe(by_inv, hide_index=True)
    st.markdown("**By scenario**")
    st.dataframe(by_sc, hide_index=True)
    st.markdown("**By criterion** (where reviews fall short)")
    st.dataframe(QC.criterion_results(include_simulated=res_sim, sample_id=res_sample), hide_index=True)
    rw = QC.rework_list(include_simulated=res_sim)
    st.markdown(f"**Rework list** · {len(rw)} alert(s)")
    if len(rw):
        st.dataframe(rw, hide_index=True)
        st.caption("Open each on the Alert review tab and record a new decision with a note. QC does not change decisions.")
    else:
        st.caption("Nothing to rework.")
    x1, x2, x3 = st.columns(3)
    x1.download_button("Download QC results (Markdown)", QC.report_markdown(include_simulated=res_sim, sample_id=res_sample),
                       "ARGUS_QC_results.md", "text/markdown", width="stretch")
    x2.download_button("Download QC reviews (CSV)", QC.reviews(include_simulated=res_sim, sample_id=res_sample)
                       .drop(columns=["scores"], errors="ignore").to_csv(index=False), "ARGUS_QC_reviews.csv", "text/csv", width="stretch")
    x3.download_button("Download blank scoring sheet", QC.scoring_sheet_markdown(), "ARGUS_QC_scoring_sheet.md", "text/markdown",
                       width="stretch")
    with st.expander(f"QC history (audit trail) · chain check {'OK' if qchk['ok'] else 'FAILED'} · {qchk['lines']} lines"):
        st.dataframe(pd.DataFrame([{k_: v for k_, v in e.items() if k_ not in ("items", "scores")} for e in QC.load()]), hide_index=True)


# ================================================================== TAB · How it works
else:
    st.markdown("""
**What this desk is for.** The Scenario lab tests a rule. This desk adds what happens after the rule fires, the way a bank works:

1. **Alert review (disposition loop).** Each alert gets a decision: true positive (still suspicious) or false positive
   (innocent explanation), with a reason code and a note. Decisions sit in a hash-chained file, so a later edit shows up.
   From the decisions the desk works out precision per rule, the most common false-positive reasons, and which single
   threshold could be raised to cut false positives without losing true positives. Export the decisions for THEMIS.
2. **Below-the-line testing.** Each threshold is lowered on its own in steps. The extra alerts are counted with the lab's
   answer key, and estimated the way a bank would, from a reviewed below-the-line sample (or, without one, the rule's
   precision as an upper bound). The desk suggests a step only if the extra alerts are productive enough and fit the
   workload budget you set.
3. **STR drafter.** For a true-positive alert it drafts a narrative (who, what, when, where, why, typology) from the alert
   window only, and sends it to AEGIS as pending. The Principal Officer (owner) and a reviewer sign in AEGIS.
   ARGUS never files a report. An optional AI rephrase is off by default; if switched on, a guard rejects any new
   figure, date or account number and keeps the template text.
4. **Tuning memos.** One page of evidence per threshold change saved in the Scenario lab: what changed and why,
   both versions re-run on the same test data (and checked against the saved result), the investigators' decisions on
   the affected alerts, the below-the-line view and the AEGIS sign-off, read only. Download one memo, or the whole pack
   as a zip with a SHA-256 manifest. The memo is a document only: it never approves, files or changes anything.
5. **QC sample (four eyes).** A random sample of closed alerts, stratified so every investigator is checked (default 10%
   of each investigator's closed alerts, at least 3). A second reviewer, never the investigator who closed the alert,
   scores each one on five points: rationale quality, evidence on file, correct disposition, STR decision and
   timeliness. Pass needs 80% and no "Not met" on the two critical points (disposition, STR decision). Results show pass
   and fail rates by investigator and by scenario, the criteria that fall short most, and a rework list. QC never
   changes a decision; samples and reviews sit in their own hash-chained file.

**Words**
- **Precision from decisions**: what a bank can measure without an answer key. It cannot show missed mules, which is why
  below-the-line samples are reviewed on purpose.
- **Simulated investigator**: fills decisions from the answer key for a demo, wrong on a share you choose. Every such line
  is marked simulated and can be left out. The QC tab has a simulated QC reviewer, marked the same way.
- **Four eyes**: a second, different person checks the work of the first before it is relied on.

Data here is fictional, built by the same generator as the Scenario lab. Keep the test data settings the same in both apps.
""")
