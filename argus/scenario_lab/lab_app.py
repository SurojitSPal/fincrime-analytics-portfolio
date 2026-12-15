"""ARGUS Scenario lab: plant a mule typology in synthetic data, run a scenario
rule, and see what it catches, misses and wrongly flags.

Run with ARGUS_Scenario_Lab.bat or:  streamlit run lab_app.py --server.port 8766
Synthetic data only. Nothing here reads real customer or case data.
"""
from __future__ import annotations

import io
import json
import sys
import zipfile
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import generator as G  # noqa: E402
import integrations as I  # noqa: E402
import lab as L  # noqa: E402
import rules as R  # noqa: E402
import spec as SP  # noqa: E402
import versions as V  # noqa: E402
from typologies import TYPOLOGIES, label as tlabel  # noqa: E402

# shared look with the ARGUS dashboard when it sits beside this folder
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

st.set_page_config(page_title="ARGUS | Scenario lab", page_icon="🧪", layout="wide", initial_sidebar_state="expanded")
st.markdown(T.CSS, unsafe_allow_html=True)
st.markdown("""<style>
.lab-say{background:rgba(79,227,161,.08);border-left:4px solid #4FE3A1;padding:9px 13px;border-radius:6px;color:#EAF0FF;font-size:.93rem;margin:6px 0}
.logic{background:rgba(169,139,255,.10);border-left:4px solid #A98BFF;padding:9px 13px;border-radius:6px;color:#EAF0FF;font-size:.92rem;margin:4px 0 8px}
.tier{display:inline-block;padding:4px 14px;border-radius:14px;font-weight:800;font-size:.95rem}
.tier.Green{background:rgba(46,204,113,.18);color:#2ECC71}.tier.Amber{background:rgba(255,200,61,.18);color:#FFC83D}
.tier.Red{background:rgba(255,77,77,.18);color:#FF4D4D}.tier.No{background:rgba(160,160,160,.2);color:#ccc}
.ty-card{background:#14224A;border:1px solid #2A4080;border-radius:12px;padding:10px 14px;margin-bottom:10px}
.ty-card h4{margin:0 0 4px;color:#22C7FF}.ty-card .m{color:#9FB1DD;font-size:.82rem}
</style>""", unsafe_allow_html=True)

COL = dict(caught=T.MINT, missed=T.CORAL, wrong=T.GOLD, also=T.CYAN, alerts=T.VIOLET)
PLAIN = {"displayModeBar": False}


def kpi(col, lab, val, sub, colour):
    col.markdown(f'<div class="kpi" style="--c:{colour}"><div class="l">{lab}</div><div class="v">{val}</div>'
                 f'<div class="s">{sub}</div></div>', unsafe_allow_html=True)


def say(text):
    st.markdown(f'<div class="lab-say">{text}</div>', unsafe_allow_html=True)


def fig_base(fig, h=330):
    fig.update_layout(height=h, margin=dict(l=10, r=10, t=36, b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family=T.FONT, color=T.TEXT), legend=dict(orientation="h", y=1.12, x=0))
    fig.update_xaxes(gridcolor=T.GRID)
    fig.update_yaxes(gridcolor=T.GRID)
    return fig


def tier_chip(t):
    return f'<span class="tier {str(t).split()[0]}">{t}</span>'


def pct(x):
    return "n/a" if x is None else f"{x:.0%}"


# ------------------------------------------------------------------ data
@st.cache_resource(show_spinner="Building fictional test data...", max_entries=4)
def get_lab(n_genuine, mules, looks, difficulty, seed):
    ds = G.generate(n_genuine=n_genuine, mules_per_typology=mules, lookalikes_per_typology=looks, difficulty=difficulty, seed=seed)
    return L.Lab(ds, R.load_config())


def working_cfg():
    if "cfg" not in st.session_state:
        st.session_state["cfg"] = R.load_config()
    return st.session_state["cfg"]


cfg = working_cfg()

sb = st.sidebar
sb.markdown("## 🧪 ARGUS Scenario lab")
sb.caption("Test detection logic on fictional data with a known answer key")
sb.markdown("### 1 · Test data")
n_gen = sb.slider("Genuine customers", 300, 3000, 1200, 100)
n_mule = sb.slider("Planted mules per typology", 5, 50, 20)
n_look = sb.slider("Look-alikes per typology", 0, 50, 20, help="Innocent customers who behave like the pattern. They create the false alerts.")
diff = sb.radio("How hard to catch", list(G.DIFFICULTY), index=1, horizontal=True,
                help="Easy: every mule behaves textbook. Realistic: 1 in 5 tries to stay under thresholds. Hard: 2 in 5.")
seed = int(sb.number_input("Seed (same seed = same data)", 1, 99999, 7))
lab = get_lab(n_gen, n_mule, n_look, diff, seed)
ds = lab.ds
data_settings = dict(ds.settings)
sb.caption(f"{len(ds.accounts):,} accounts · {len(ds.txns):,} transactions · {len(ds.answer)} planted mules")


@st.cache_data(show_spinner=False)
def data_zip(_key):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, df in G.export_frames(ds).items():
            z.writestr(f"{name}.csv", df.to_csv(index=False))
        z.writestr("README.txt", "Fictional test data from the ARGUS Scenario lab. answer_key.csv says which accounts are planted mules "
                                 "and which are look-alikes. Settings: " + json.dumps(data_settings, default=str))
    return buf.getvalue()


sb.download_button("Download test data + answer key", data_zip(json.dumps(data_settings, sort_keys=True, default=str)),
                   f"scenario_lab_data_seed{seed}.zip", "application/zip", width="stretch")

sb.markdown("### 2 · Scenario")
sid = sb.selectbox("Scenario rule", list(R.RULES), format_func=lambda s: f"{s} · {R.RULES[s]['name']}")
setting = cfg[sid]
sb.caption("Aimed at: " + ", ".join(tlabel(t) for t in R.RULES[sid]["targets"]))
minutes = sb.number_input("Analyst minutes per alert (assumption)", 5, 240, 30, 5,
                          help="Used only to turn alert counts into workload. Change it to your own assumption.")

sb.markdown("### Links")
aeg_ok, aeg_msg = I.aegis_available()
sb.markdown(f'<span class="chip {"ok" if "THEMIS tier rules, read" in L.TM_SOURCE else "warn"}">THEMIS: '
            f'{"linked" if "THEMIS tier rules, read" in L.TM_SOURCE else "local copy of rules"}</span>'
            f'<span class="chip {"ok" if aeg_ok else "warn"}">AEGIS: {"linked" if aeg_ok else "not found"}</span>', unsafe_allow_html=True)
sb.caption(L.TM_SOURCE + ". " + aeg_msg + ".")

# ------------------------------------------------------------------ header + pages
st.markdown('<div class="hero"><div><h1>ARGUS · Scenario lab</h1><div class="sub">Plant a typology · run the rule · measure caught, missed '
            'and wrongly flagged · tune · write the spec</div></div><span class="badge">Synthetic data only · answer key known</span></div>',
            unsafe_allow_html=True)
PAGES = ["🧪 Test a scenario", "📈 Sweep & below-the-line", "🧩 Coverage & overlap", "🛡️ Stability", "🗂️ Versions & sign-off",
         "📄 Scenario spec", "📚 Typology library", "ℹ️ How it works"]
page = st.radio("Page", PAGES, horizontal=True, key="page", label_visibility="collapsed")


def rule_editor(sid, setting):
    """Edit the working settings of one scenario. Applied on 'Run test'."""
    meta = setting["meta"]
    with st.form(f"edit_{sid}"):
        st.markdown(f"**Rule settings · {sid} {R.RULES[sid]['name']}**")
        pop = st.multiselect("Customer segments in scope", R.SEGMENTS, default=setting["population"])
        new = {}
        groups = [("window", "Windows"), ("choice", "Options"), ("threshold", "Thresholds")]
        for kind, head in groups:
            ps = [p for p in setting["params"] if meta.get(p, {}).get("kind", "threshold") == kind]
            if not ps:
                continue
            st.caption(head)
            cols = st.columns(min(3, len(ps)))
            for i, p in enumerate(ps):
                m, v, c = meta.get(p, {}), setting["params"][p], cols[i % len(cols)]
                lab_ = f"{m.get('label', p)}" + (f" ({m.get('unit')})" if m.get("unit") not in ("", None, "ratio", "count") else "")
                if p == "cashout_channels":
                    new[p] = ";".join(c.multiselect(lab_, ["ATM", "UPI_ATM"], default=[x for x in str(v).split(";") if x],
                                                    help=m.get("help")))
                elif p in ("new_payees_only", "exclude_own_transfers"):
                    new[p] = 1 if c.toggle(lab_, value=str(v) in ("1", "1.0"), help=m.get("help")) else 0
                elif m.get("unit") == "ratio":
                    new[p] = c.slider(lab_, 0.0, 1.0, float(v), 0.01, help=m.get("help"))
                elif isinstance(v, float):
                    new[p] = c.number_input(lab_, value=float(v), help=m.get("help"))
                else:
                    new[p] = int(c.number_input(lab_, value=int(v), step=1 if int(v) < 1000 else 5000, help=m.get("help")))
        st.caption("Segment-specific thresholds (leave the value empty or delete the row to use the main threshold)")
        thr_params = [p for p in setting["params"] if meta.get(p, {}).get("kind", "threshold") == "threshold"]
        ov_rows = [dict(parameter=p, segment=s, value=float(v)) for p, d in setting["overrides"].items() for s, v in d.items()]
        ov = st.data_editor(pd.DataFrame(ov_rows, columns=["parameter", "segment", "value"]), num_rows="dynamic", key=f"ov_{sid}",
                            column_config={"parameter": st.column_config.SelectboxColumn("Threshold", options=thr_params, required=True),
                                           "segment": st.column_config.SelectboxColumn("Segment", options=R.SEGMENTS, required=True),
                                           "value": st.column_config.NumberColumn("Value")})
        b1, b2, b3 = st.columns(3)
        run_it = b1.form_submit_button("▶ Run test", type="primary", width="stretch")
        reset = b2.form_submit_button("Reset to file defaults", width="stretch")
        save_def = b3.form_submit_button("Save as file defaults", width="stretch",
                                         help="Writes these settings to config/scenarios.csv on this computer.")
    if run_it or save_def:
        setting["population"] = pop or list(R.SEGMENTS)
        setting["params"].update(new)
        ovd = {}
        for r in ov.dropna(subset=["parameter", "segment", "value"]).itertuples():
            ovd.setdefault(r.parameter, {})[r.segment] = float(r.value)
        setting["overrides"] = ovd
        if save_def:
            R.save_config(st.session_state["cfg"])
            st.success("Saved to config/scenarios.csv.")
        st.rerun()
    if reset:
        st.session_state["cfg"][sid] = R.load_config()[sid]
        st.session_state.pop(f"ov_{sid}", None)
        st.rerun()


def account_view(aid, res):
    tx = ds.txns[ds.txns["account_id"] == aid].copy()
    acc = ds.accounts.set_index("account_id").loc[aid]
    al = res["alerts"].set_index("account_id")
    st.markdown(f"**{aid}** · {acc['segment']} · opened {acc['open_date'].date()} · declared income ₹{acc['declared_monthly_income']:,} · "
                f"truth: **{acc['role']}**" + (f" ({tlabel(acc['typology'])})" if isinstance(acc['typology'], str) else "")
                + (f" (look-alike of {acc['lookalike_of']})" if isinstance(acc['lookalike_of'], str) else ""))
    tx = tx[tx["timestamp"] >= G.PERIOD_START - pd.Timedelta(days=10)]
    fig = go.Figure()
    for d, c, nm in (("CR", T.MINT, "Money in"), ("DR", T.CORAL, "Money out")):
        x = tx[tx["direction"] == d]
        fig.add_scatter(x=x["timestamp"], y=x["amount"], mode="markers", name=nm, marker=dict(color=c, size=8, opacity=.85),
                        text=x["channel"] + " · " + x["counterparty_type"].fillna(""), hovertemplate="%{x}<br>₹%{y:,.0f}<br>%{text}<extra></extra>")
    if aid in al.index:
        fig.add_vrect(x0=al.loc[aid, "window_start"], x1=al.loc[aid, "alert_time"], fillcolor=T.VIOLET, opacity=.18, line_width=0,
                      annotation_text="alert window", annotation_position="top left")
    fig.update_yaxes(type="log", title="₹ (log scale)")
    st.plotly_chart(fig_base(fig, 300), config=PLAIN, key=f"acc_{aid}")
    if aid in al.index:
        say(f"Alerted: {al.loc[aid, 'reason']}")
    show = tx[["timestamp", "direction", "amount", "channel", "counterparty", "counterparty_type", "device_id", "location"]]
    st.dataframe(show.sort_values("timestamp"), hide_index=True, height=240)


# ================================================================== PAGE 1 · Test
if page == PAGES[0]:
    rule_editor(sid, setting)
    st.markdown(f'<div class="logic"><b>Logic in plain words:</b> {R.logic_text(sid, setting)}</div>', unsafe_allow_html=True)
    res = lab.run(sid, setting, minutes_per_alert=minutes)
    c = st.columns(6)
    kpi(c[0], "Planted (aimed at)", res["n_aimed"], ", ".join(R.RULES[sid]["targets"]), T.BLUE)
    kpi(c[1], "Caught", res["n_caught"], f"recall {pct(res['recall'])}", COL["caught"])
    kpi(c[2], "Missed", res["n_missed"], "see reasons below", COL["missed"])
    kpi(c[3], "Wrongly flagged", res["n_wrong"], f"{res['n_wrong_lookalike']} look-alikes", COL["wrong"])
    kpi(c[4], "Also caught", res["n_also"], "mules of other typologies", COL["also"])
    kpi(c[5], "Alerts", res["n_alerts"], f"precision {pct(res['precision'])}", COL["alerts"])
    st.markdown("&nbsp;", unsafe_allow_html=True)
    c = st.columns([1.3, 1, 1, 1, 1])
    c[0].markdown(f"**THEMIS tier** &nbsp;{tier_chip(res['tier'])}", unsafe_allow_html=True)
    c[0].caption(f"yield {res['yield_pct']}% · capture {res['capture_pct']}% · BTL exposure {res['btl_pct']}%")
    c[1].metric("Alerts per real mule", f"{res['alerts_per_true_hit']:.2f}" if res["alerts_per_true_hit"] else "n/a")
    c[2].metric("Analyst hours", f"{res['analyst_hours']:.1f}", help="Alerts x minutes per alert (sidebar assumption)")
    c[3].metric("Hours per real mule", f"{res['hours_per_true_hit']:.1f}" if res["hours_per_true_hit"] else "n/a")
    c[4].metric("Time to detect (median, h)", f"{res['median_hours_to_detect']:.0f}" if res["median_hours_to_detect"] is not None else "n/a",
                help="From the mule's first planted activity to the end of the alert window (when a daily run would see it).")
    tens = round(10 * res["precision"]) if res["n_alerts"] else 0
    say(f"Out of <b>{res['n_aimed']}</b> planted mules this rule is aimed at, it found <b>{res['n_caught']}</b> ({pct(res['recall'])}). "
        f"Of every 10 alerts, about <b>{tens}</b> were real mules"
        + (f", and {res['n_wrong']} genuine customers were flagged ({res['n_wrong_lookalike']} of them look-alikes)." if res["n_wrong"] else ", with no genuine customer flagged.")
        + (f" {res['band_accounts']} more accounts sit just below the line (would alert at 70% of every threshold); "
           f"{res['band_mules']} of them are real mules." if res["band_accounts"] else ""))
    g1, g2 = st.columns([1, 1.4])
    fig = go.Figure(go.Bar(x=["Caught", "Missed", "Also caught", "Wrongly flagged: look-alike", "Wrongly flagged: other genuine"],
                           y=[res["n_caught"], res["n_missed"], res["n_also"], res["n_wrong_lookalike"], res["n_wrong"] - res["n_wrong_lookalike"]],
                           marker_color=[COL["caught"], COL["missed"], COL["also"], COL["wrong"], T.ORANGE], text=None))
    fig.update_traces(texttemplate="%{y}", textposition="outside")
    g1.plotly_chart(fig_base(fig.update_layout(title="Outcome of the test"), 320), config=PLAIN)
    sv = lab.segment_view(res)
    fig = go.Figure()
    fig.add_bar(x=sv["segment"], y=sv["real_mules"], name="Real mules", marker_color=COL["caught"])
    fig.add_bar(x=sv["segment"], y=sv["wrongly_flagged"], name="Wrongly flagged", marker_color=COL["wrong"])
    g2.plotly_chart(fig_base(fig.update_layout(barmode="stack", title="Alerts by customer segment"), 320), config=PLAIN)
    t1, t2, t3, t4, t5 = st.tabs([f"✅ Caught ({res['n_caught']})", f"❌ Missed ({res['n_missed']})", f"⚠️ Wrongly flagged ({res['n_wrong']})",
                                  f"➕ Also caught ({res['n_also']})", "🔍 Look at one account"])
    al = res["alerts"]
    with t1:
        x = al[al["account_id"].isin(res["caught"]["account_id"])]
        st.dataframe(x[["account_id", "typology", "segment", "alert_time", "reason"]], hide_index=True)
    with t2:
        st.caption("Why each planted mule was missed: the window that came closest, and the conditions it failed.")
        st.dataframe(res["missed"][["account_id", "typology", "segment", "evasive", "why_missed"]], hide_index=True)
    with t3:
        st.dataframe(res["wrong"][["account_id", "segment", "role", "lookalike_of", "alert_time", "reason"]], hide_index=True)
    with t4:
        st.dataframe(res["also"][["account_id", "typology", "segment", "alert_time", "reason"]], hide_index=True)
    with t5:
        pool = list(dict.fromkeys(list(res["caught"]["account_id"]) + list(res["missed"]["account_id"]) + list(res["wrong"]["account_id"])))
        if pool:
            aid = st.selectbox("Account (caught, missed or wrongly flagged)", pool,
                               format_func=lambda a: f"{a} · {'caught' if a in set(res['caught']['account_id']) else 'missed' if a in set(res['missed']['account_id']) else 'wrongly flagged'}")
            account_view(aid, res)

# ================================================================== PAGE 2 · Sweep & BTL
elif page == PAGES[1]:
    meta = setting["meta"]
    plist = [p for p in setting["params"] if meta.get(p, {}).get("kind") in ("threshold", "window") and p != "cashout_channels"
             and isinstance(setting["params"][p], (int, float))]
    c1, c2, c3 = st.columns([1.4, 1, 1])
    param = c1.selectbox("Setting to sweep", plist, format_func=lambda p: meta.get(p, {}).get("label", p),
                         index=plist.index(R.RULES[sid]["conditions"][0][2]) if R.RULES[sid]["conditions"][0][2] in plist else 0)
    segs = ["(main value)"] + (R.SEGMENTS if meta.get(param, {}).get("kind") == "threshold" else [])
    seg = c2.selectbox("Apply to", segs, help="Main value: moves the threshold for everyone without a segment override. "
                                              "A segment: moves only that segment's threshold.")
    seg = None if seg == "(main value)" else seg
    vals = L.sweep_values(setting, param, 12, seg)
    txt = c3.text_input("Values to test", ", ".join(str(v) for v in vals))
    try:
        vals = [float(x) if "." in x else int(x) for x in [t.strip() for t in txt.split(",")] if x]
    except ValueError:
        st.warning("Values must be numbers separated by commas.")
    with st.spinner("Running the rule at each value..."):
        sw = lab.sweep(sid, setting, param, vals, seg)
    cur = setting["overrides"].get(param, {}).get(seg, setting["params"][param]) if seg else setting["params"][param]
    best = L.best_balance(sw)
    f1, f2 = st.columns(2)
    fig = go.Figure()
    fig.add_scatter(x=sw["value"], y=sw["caught"], name="Caught", mode="lines+markers", line=dict(color=COL["caught"], width=3))
    fig.add_scatter(x=sw["value"], y=sw["wrongly_flagged"], name="Wrongly flagged", mode="lines+markers", line=dict(color=COL["wrong"], width=3))
    fig.add_scatter(x=sw["value"], y=sw["alerts"], name="All alerts", mode="lines", line=dict(color=COL["alerts"], dash="dot"))
    fig.add_vline(x=float(cur), line_dash="dash", line_color=T.MUTED, annotation_text="now")
    f1.plotly_chart(fig_base(fig.update_layout(title="Volume against detection", xaxis_title=meta.get(param, {}).get("label", param)), 340), config=PLAIN)
    fig = go.Figure()
    fig.add_scatter(x=sw["value"], y=sw["recall"], name="Recall (capture)", mode="lines+markers", line=dict(color=COL["caught"], width=3))
    fig.add_scatter(x=sw["value"], y=sw["precision"], name="Precision (yield)", mode="lines+markers", line=dict(color=T.CYAN, width=3))
    fig.add_scatter(x=sw["value"], y=sw["f1"], name="Balance (F1)", mode="lines", line=dict(color=T.VIOLET, dash="dot"))
    if best is not None:
        fig.add_vline(x=float(best["value"]), line_color=T.VIOLET, annotation_text="best balance")
    fig.update_yaxes(tickformat=".0%", range=[0, 1.05])
    f2.plotly_chart(fig_base(fig.update_layout(title="The trade-off", xaxis_title=meta.get(param, {}).get("label", param)), 340), config=PLAIN)
    if best is not None:
        say(f"On this test data the best balance is at <b>{best['value']}</b> (now {cur}): {int(best['caught'])} caught, "
            f"{int(best['wrongly_flagged'])} wrongly flagged, THEMIS tier {best['tier']}. Check it on other seeds (Stability page) "
            "before you trust it: a value tuned on one population can be luck.")
        if st.button(f"Use {best['value']} for this setting"):
            if seg:
                setting["overrides"].setdefault(param, {})[seg] = float(best["value"])
            else:
                setting["params"][param] = best["value"]
            st.rerun()
    st.dataframe(sw.assign(precision=sw["precision"].map(pct), recall=sw["recall"].map(pct), f1=sw["f1"].round(3)), hide_index=True)

    st.markdown("#### Below-the-line test")
    st.caption("Every threshold loosened together, in steps down to THEMIS's 70% band. The extra alerts are what the current "
               "setting leaves on the table. In a bank this is a sample of alerts that analysts review even though they did not fire.")
    btl = lab.btl_ladder(sid, setting)
    b1, b2 = st.columns([1, 1.2])
    fig = go.Figure()
    fig.add_bar(x=btl["level"], y=btl["extra_real_mules"], name="Extra real mules", marker_color=COL["caught"])
    fig.add_bar(x=btl["level"], y=btl["extra_genuine"], name="Extra genuine", marker_color=COL["wrong"])
    b1.plotly_chart(fig_base(fig.update_layout(barmode="stack", title="What loosening adds"), 300), config=PLAIN)
    b2.dataframe(btl, hide_index=True)
    last = btl.iloc[-1]
    say(f"At 70% of every threshold the rule would add <b>{int(last['extra_alerts'])}</b> alerts, of which <b>{int(last['extra_real_mules'])}</b> "
        f"are real mules ({int(last['extra_aimed_mules'])} of the typology it is aimed at). "
        + ("That is a strong case to lower a threshold or add a segment rule." if (last["extra_productive_pct"] or 0) >= 50 and last["extra_alerts"]
           else "Most of the extra alerts would be genuine customers, so the current line looks reasonable." if last["extra_alerts"]
           else "Nothing new appears below the line."))

# ================================================================== PAGE 3 · Coverage
elif page == PAGES[2]:
    with st.spinner("Running all eight rules..."):
        mat, summ = lab.coverage(cfg)
        ov = lab.overlap(cfg)
    st.caption("Share of each typology's planted mules that each rule catches, with your current working settings for all rules.")
    z = mat.fillna(0).values
    fig = go.Figure(go.Heatmap(z=z, x=list(mat.columns), y=[tlabel(t) for t in mat.index], colorscale=[[0, "#14224A"], [0.5, "#2F6BFF"], [1, "#4FE3A1"]],
                               zmin=0, zmax=100, text=[[f"{v:.0f}%" if v else "" for v in r] for r in z], texttemplate="%{text}",
                               hovertemplate="%{y}<br>%{x}: %{z:.0f}%<extra></extra>", colorbar=dict(title="caught %")))
    st.plotly_chart(fig_base(fig, 430).update_layout(yaxis=dict(autorange="reversed")), config=PLAIN)
    gaps = mat[mat["Any rule"] < 70]
    if len(gaps):
        say("Coverage gaps (fewer than 70% caught by any rule): " + "; ".join(f"<b>{tlabel(t)}</b> {v:.0f}%" for t, v in gaps["Any rule"].items()))
    else:
        say("Every typology has at least 70% of its planted mules caught by some rule.")
    c1, c2 = st.columns([1.2, 1])
    s2 = summ.copy()
    s2["precision"], s2["recall"] = s2["precision"].map(pct), s2["recall"].map(pct)
    c1.markdown("**Scenario scorecard (THEMIS tiers)**")
    c1.dataframe(s2, hide_index=True)
    c2.markdown("**Alert overlap** (row rule's alerts also raised by the column rule, %)")
    fig = go.Figure(go.Heatmap(z=ov.values, x=list(ov.columns), y=list(ov.index), colorscale="Blues", zmin=0, zmax=100,
                               text=[[f"{v:.0f}" for v in r] for r in ov.values], texttemplate="%{text}"))
    c2.plotly_chart(fig_base(fig, 330).update_layout(yaxis=dict(autorange="reversed")), config=PLAIN)
    st.caption("High overlap between two rules can mean one is redundant; a typology caught only 'incidentally' by another rule is not real coverage.")

# ================================================================== PAGE 4 · Stability
elif page == PAGES[3]:
    st.markdown(f"**Does {sid} hold on fresh data?** Same settings, five new synthetic populations (different seeds).")
    if st.button("▶ Run the stability check", type="primary"):
        with st.spinner("Building five populations and testing..."):
            st.session_state[f"stab_{sid}"] = L.stability(sid, setting, data_settings)
    stab = st.session_state.get(f"stab_{sid}")
    if stab is not None:
        fig = go.Figure()
        fig.add_bar(x=stab["seed"].astype(str), y=stab["recall"], name="Recall", marker_color=COL["caught"])
        fig.add_bar(x=stab["seed"].astype(str), y=stab["precision"], name="Precision", marker_color=T.CYAN)
        fig.update_yaxes(tickformat=".0%", range=[0, 1.05])
        st.plotly_chart(fig_base(fig.update_layout(barmode="group", title="Recall and precision by seed", xaxis_title="seed"), 320), config=PLAIN)
        st.dataframe(stab.assign(precision=stab["precision"].map(pct), recall=stab["recall"].map(pct)), hide_index=True)
        spread = stab["recall"].max() - stab["recall"].min()
        say(f"Recall ranges from {pct(stab['recall'].min())} to {pct(stab['recall'].max())} and precision from {pct(stab['precision'].min())} "
            f"to {pct(stab['precision'].max())}. " + ("Stable enough to report." if spread <= 0.15 else
                                                    "The spread is wide: the settings may be tuned to one population. Say so in the spec."))

# ================================================================== PAGE 5 · Versions
elif page == PAGES[4]:
    res = lab.run(sid, setting, minutes_per_alert=minutes)
    summ = L.Lab.summary(res)
    hist = V.for_scenario(sid)
    bad = V.verify()
    if bad:
        st.error("These saved versions were edited after saving (fingerprint does not match): " + ", ".join(bad))
    c1, c2 = st.columns([1, 1.3])
    with c1.form("save_version"):
        st.markdown(f"**Save the current {sid} settings as version {V.next_version(sid)}**")
        author = st.text_input("Saved by", "Surojit S Pal")
        reason = st.text_area("Why this change (required)", placeholder="e.g. merchants over-fire; raised merchant sender threshold to 39")
        status = st.selectbox("Status", ["Draft", "Proposed"])
        ok = st.form_submit_button("Save version", type="primary")
    if ok:
        if not reason.strip():
            c1.warning("Please write why you made this change.")
        else:
            e = V.save(sid, setting, summ, data_settings, author.strip() or "unknown", reason.strip(), status)
            c1.success(f"Saved {sid} v{e['version']}.")
            st.rerun()
    c1.caption(f"The test result saved with it: tier {summ['tier']}, caught {summ['n_caught']}/{summ['n_aimed']}, wrongly flagged {summ['n_wrong']}.")
    with c2:
        st.markdown(f"**History of {sid}**")
        if hist:
            hv = pd.DataFrame([dict(version=v["version"], saved=v["saved_at"][:16].replace("T", " "), by=v["author"], status=v["status"],
                                    sign_off=I.aegis_status_for(sid, v["version"]) or "not sent", tier=v["results"]["tier"],
                                    caught=f"{v['results']['n_caught']}/{v['results']['n_aimed']}", wrongly_flagged=v["results"]["n_wrong"],
                                    reason=v["reason"], changes="; ".join(v["changes"]) or "first version") for v in hist])
            st.dataframe(hv, hide_index=True)
        else:
            st.info("No versions yet. Save one on the left.")
    if hist:
        st.markdown("#### Compare, reload or send for sign-off")
        vs = [v["version"] for v in hist]
        a, b, c = st.columns(3)
        va = a.selectbox("Version A", vs, index=max(0, len(vs) - 2))
        vb = b.selectbox("Version B", vs, index=len(vs) - 1)
        A = next(v for v in hist if v["version"] == va)
        Bv = next(v for v in hist if v["version"] == vb)
        ch = V.diff(A["settings"], Bv["settings"])
        say("Changes from A to B: " + ("; ".join(ch) if ch else "none"))
        keys = ["n_alerts", "n_caught", "n_missed", "n_wrong", "precision", "recall", "tier", "btl_pct"]
        st.dataframe(pd.DataFrame({"measure": keys, f"v{va}": [A["results"].get(k) for k in keys], f"v{vb}": [Bv["results"].get(k) for k in keys]}).astype(str),
                     hide_index=True)
        if A["data"] != Bv["data"]:
            st.caption("The two versions were tested on different test data, so compare with care.")
        d1, d2, d3 = st.columns(3)
        if d1.button(f"Load v{vb} into the editor", width="stretch"):
            s = st.session_state["cfg"][sid]
            s["params"].update(Bv["settings"]["params"])
            s["overrides"] = json.loads(json.dumps(Bv["settings"]["overrides"]))
            s["population"] = list(Bv["settings"]["population"])
            st.session_state.pop(f"ov_{sid}", None)
            st.rerun()
        newst = d2.selectbox(f"Set v{vb} status", V.STATUSES, index=V.STATUSES.index(Bv["status"]))
        if newst != Bv["status"]:
            V.set_status(sid, vb, newst)
            st.rerun()
        if d3.button(f"Send v{vb} to AEGIS for sign-off", type="primary", width="stretch"):
            rec = SP.change_record(sid, {**setting, **Bv["settings"], "meta": setting["meta"]}, Bv["results"], Bv["data"], Bv, L.TM_SOURCE)
            out = I.submit_change(rec, f"{sid} {R.RULES[sid]['name']} v{vb}: {Bv['reason'][:60]}")
            (st.success if out["ok"] else st.error)(out["message"])
    st.markdown("#### AEGIS sign-off queue for scenario changes")
    items = I.aegis_items()
    if items:
        st.dataframe(pd.DataFrame(items), hide_index=True)
    st.caption("The lab can only send a change. Approving or rejecting happens in AEGIS, by the named owner and reviewer: "
               "`streamlit run aegis\\approval_screen.py --server.address 127.0.0.1 -- --home aegis_data --repo .` "
               "from the repo folder.")

# ================================================================== PAGE 6 · Spec
elif page == PAGES[5]:
    hist = V.for_scenario(sid)
    opts = ["Current working settings (unsaved)"] + [f"v{v['version']} · {v['status']} · {v['reason'][:50]}" for v in hist]
    pick = st.selectbox("Write the spec for", opts, index=len(opts) - 1)
    if pick.startswith("Current"):
        s_use, ver = setting, None
    else:
        ver = next(v for v in hist if f"v{v['version']} ·" in pick)
        s_use = {**setting, **json.loads(json.dumps(ver["settings"])), "meta": setting["meta"]}
    res = lab.run(sid, s_use, minutes_per_alert=minutes)
    summ = L.Lab.summary(res)
    first_thr = R.RULES[sid]["conditions"][0][2]
    sw = lab.sweep(sid, s_use, first_thr, L.sweep_values(s_use, first_thr, 8))
    blocks = SP.build(sid, s_use, summ, data_settings, sw, lab.btl_ladder(sid, s_use), lab.segment_view(res), hist,
                      ver["version"] if ver else None, L.TM_SOURCE, I.aegis_status_for(sid, ver["version"]) if ver else None, res["missed"])
    if ver and ver["data"] != data_settings:
        st.warning("This version was saved on different test data from what is loaded now. The figures below are for the data "
                   "loaded now; set the sidebar to the version's data settings to reproduce the saved result exactly.")
    md, htm, dx = SP.to_markdown(blocks), SP.to_html(blocks), SP.to_docx(blocks)
    name = f"{sid}_scenario_spec{'_v' + str(ver['version']) if ver else '_draft'}"
    a, b, c = st.columns(3)
    a.download_button("Download Word", dx or b"", f"{name}.docx", disabled=dx is None, width="stretch",
                      help=None if dx else "Word needs python-docx on this PC (pip install python-docx).")
    b.download_button("Download printable page (print to PDF)", htm, f"{name}.html", "text/html", width="stretch")
    c.download_button("Download Markdown", md, f"{name}.md", "text/markdown", width="stretch")
    st.markdown("---")
    st.markdown(md)

# ================================================================== PAGE 7 · Library
elif page == PAGES[6]:
    st.caption("Nine mule typologies from public sources. Each is planted in the test data with an innocent look-alike.")
    cols = st.columns(3)
    for i, (tid, t) in enumerate(TYPOLOGIES.items()):
        rules_for = [s for s, r in R.RULES.items() if tid in r["targets"]]
        cols[i % 3].markdown(
            f'<div class="ty-card"><h4>{tid} · {t["name"]}</h4><div class="m">{t["family"]} · tested by {", ".join(rules_for)}</div>'
            f'<p>{t["story"]}</p><div class="m"><b>Red flags:</b> {"; ".join(t["red_flags"])}</div>'
            f'<div class="m"><b>Innocent look-alike:</b> {t["lookalike"]}</div><div class="m"><b>Source:</b> {t["source"]}</div></div>',
            unsafe_allow_html=True)

# ================================================================== PAGE 8 · How it works
else:
    st.markdown("""
**What the lab does.** It builds a fictional bank: genuine customers in five segments, *look-alikes* (innocent people who behave a
bit like mules) and *planted mules* for nine typologies. Because the lab planted the mules, it knows the answer. A scenario rule runs
on the data and every alert is checked against that answer key.

**The words on screen**
- **Caught**: planted mules of the typology the rule is aimed at, that alerted.
- **Missed**: planted mules of that typology that did not alert. The lab shows the window that came closest and which conditions failed.
- **Wrongly flagged**: genuine customers or look-alikes that alerted (false positives).
- **Also caught**: mules of other typologies that alerted. Real hits, but not this rule's job.
- **Precision** (THEMIS: *yield*): of all alerts, the share that were real mules.
- **Recall** (THEMIS: *capture*): of the planted mules aimed at, the share caught.
- **Below-the-line (BTL)**: accounts that would alert if every threshold were lowered to 70% of its value (THEMIS band).
  *BTL exposure* is the share of the aimed-at mules sitting there.
- **THEMIS tier**: Green (yield 20%+, capture 70%+, BTL 20% or less), Red (yield under 5%, capture under 40% or BTL over 40%), else Amber.

**How a rule works.** For every credit (the *anchor*) the lab measures what happens in the window after it: senders, money in,
cash out and so on. An account alerts when one window passes every condition. Thresholds can be set per segment, so shops can have a
higher bar than students.

**Typical workflow (the interview story)**
1. Pick a typology from public sources and plant it, with its innocent look-alikes.
2. Write the rule (windows, thresholds, population) on the Test page.
3. Run it: caught, missed with reasons, wrongly flagged.
4. Tune with the sweep and the below-the-line test; set segment thresholds where one group over-fires.
5. Check stability on fresh seeds and coverage across all typologies.
6. Save a version with the reason, export the scenario spec, and send it to AEGIS for owner and reviewer sign-off.
7. Only the idea and the spec go into official work, through the bank's own change process. No bank data goes into the lab.

**Limits.** Synthetic data contains exactly the patterns it was built to contain, so results here show that the logic works and
how it trades off, not how it will perform on a real book. Real-world performance needs the bank's own validation.
""")
    st.caption(f"{L.TM_SOURCE}. {aeg_msg}.")

st.markdown('<div class="foot">ARGUS Scenario lab · synthetic data only · leads, never verdicts</div>', unsafe_allow_html=True)
