"""ARGUS Sanctions screening: synthetic customers screened against the public UN, OFAC and UAPA lists.

Five tabs on the left: Lists, Threshold tuning, Alert review, Results, How it works.
Runs on http://127.0.0.1:8768. The ARGUS dashboard sidebar links straight to each tab with ?tab=lists, ?tab=tune,
?tab=review, ?tab=results or ?tab=how.
Sandbox only: the customers are synthetic (SYN-C...). Nothing is filed, frozen or reported anywhere.

Run from this folder:  streamlit run screening_app.py --server.port 8768
"""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analysis as A  # noqa: E402
import customers as C  # noqa: E402
import matcher as M  # noqa: E402
import update_lists as U  # noqa: E402

DATA = HERE / "data"
REVIEW_LOG = DATA / "review_log.csv"
THRESH_LOG = HERE / "config" / "threshold_log.csv"
LOG_COLS = ["alert_id", "customer_id", "list", "list_ref", "score", "threshold_used", "decision", "reason", "note",
            "reviewer", "decided_utc", "escalated_to"]
NA = "NA"
ESCALATE_TO = [NA, "Principal Officer / MLRO", "Sanctions screening team lead", "Head of Financial Crime Compliance"]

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

st.set_page_config(page_title="ARGUS | Sanctions screening", page_icon="🛡️", layout="wide", initial_sidebar_state="expanded")
st.markdown(T.CSS, unsafe_allow_html=True)
st.markdown("""<style>
.lab-say{background:rgba(79,227,161,.08);border-left:4px solid #4FE3A1;padding:9px 13px;border-radius:6px;color:#EAF0FF;font-size:.93rem;margin:6px 0}
.logic{background:rgba(169,139,255,.10);border-left:4px solid #A98BFF;padding:9px 13px;border-radius:6px;color:#EAF0FF;font-size:.92rem;margin:4px 0 8px}
.side{background:#14224A;border-radius:10px;padding:10px 14px;margin-bottom:6px}
.side h4{margin:0 0 6px 0;color:#F5C451}
.side td{padding:2px 8px 2px 0;vertical-align:top;color:#EAF0FF;font-size:.92rem}
.side td.k{color:#9FB1DD;white-space:nowrap}
</style>""", unsafe_allow_html=True)
PLAIN = {"displayModeBar": False}

FP_REASONS = [NA, "Date of birth differs", "Nationality or place differs", "Only a common word matches (e.g. surname)",
              "Person screened against a company, or the other way round", "Different middle or father's name",
              "Other (explain in the note)"]
ESC_REASONS = [NA, "Name and date of birth match", "Name matches, date of birth unknown on one side",
               "Matches a listed alias", "Company name matches a listed entity", "Not enough to rule it out",
               "Other (explain in the note)"]
LIST_NAMES = {"UN": "UN Security Council Consolidated List", "OFAC-SDN": "OFAC SDN list",
              "OFAC-CONS": "OFAC Consolidated (non-SDN) list", "UAPA-IND": "UAPA Fourth Schedule (individuals)",
              "UAPA-ORG": "UAPA First Schedule (organisations)"}


def kpi(col, lab_, val, sub, colour):
    col.markdown(f'<div class="kpi" style="--c:{colour}"><div class="l">{lab_}</div><div class="v">{val}</div>'
                 f'<div class="s">{sub}</div></div>', unsafe_allow_html=True)


def say(text):
    st.markdown(f'<div class="lab-say">{text}</div>', unsafe_allow_html=True)


def logic(text):
    st.markdown(f'<div class="logic">{text}</div>', unsafe_allow_html=True)


def fig_base(fig, h=360):
    fig.update_layout(height=h, margin=dict(l=10, r=10, t=36, b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family=T.FONT, color=T.TEXT), legend=dict(orientation="h", y=1.12, x=0))
    fig.update_xaxes(gridcolor=T.GRID)
    fig.update_yaxes(gridcolor=T.GRID)
    return fig


# ------------------------------------------------------------------ data
def settings() -> dict:
    return M.load_settings()


@st.cache_data(show_spinner=False)
def load_all(stamp: float):
    watch = pd.read_csv(DATA / "watchlist.csv.gz", dtype=str, keep_default_na=False)
    cust = pd.read_csv(DATA / "customers.csv", dtype=str, keep_default_na=False)
    C.assert_synthetic(cust)                    # synthetic-only guard: refuses anything else
    ans = pd.read_csv(DATA / "answer_key.csv", dtype=str, keep_default_na=False)
    pairs = pd.read_csv(DATA / "screening_pairs.csv", dtype={"list_ref": str, "customer_id": str})
    src = json.loads((DATA / "sources.json").read_text(encoding="utf-8")) if (DATA / "sources.json").exists() else {}
    return watch, cust, ans, A.label_pairs(pairs, ans), src


@st.cache_resource(show_spinner=False)
def index_for(stamp: float, settings_json: str):
    s = json.loads(settings_json)
    watch = pd.read_csv(DATA / "watchlist.csv.gz", dtype=str, keep_default_na=False)
    norm = M.Normaliser(s)
    return M.ListIndex.build(watch, norm, s.get("skip_weak_aliases", True)), norm


def read_log() -> pd.DataFrame:
    if REVIEW_LOG.exists():
        return pd.read_csv(REVIEW_LOG, dtype=str, keep_default_na=False)
    return pd.DataFrame(columns=LOG_COLS)


def append_log(row: dict) -> None:
    DATA.mkdir(exist_ok=True)
    new = not REVIEW_LOG.exists()
    if not new:
        old = pd.read_csv(REVIEW_LOG, dtype=str, keep_default_na=False)
        if list(old.columns) != LOG_COLS:          # older log: rewrite once with the current columns
            old.reindex(columns=LOG_COLS, fill_value="").to_csv(REVIEW_LOG, index=False, encoding="utf-8")
    with REVIEW_LOG.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=LOG_COLS)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k, "") for k in LOG_COLS})


def save_threshold(new: int, use_dob: bool, who: str, why: str) -> None:
    s = settings()
    old = s["threshold"], s["use_dob_check"]
    s["threshold"], s["use_dob_check"] = int(new), bool(use_dob)
    M.SETTINGS.write_text(json.dumps(s, indent=2), encoding="utf-8")
    new_file = not THRESH_LOG.exists()
    with THRESH_LOG.open("a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new_file:
            w.writerow(["changed_utc", "old_threshold", "new_threshold", "old_dob_check", "new_dob_check", "by", "reason"])
        w.writerow([datetime.now(timezone.utc).isoformat(timespec="seconds"), old[0], new, old[1], use_dob, who, why])


# ------------------------------------------------------------------ layout
TABS = {"lists": "📋 Lists", "tune": "🎚️ Threshold tuning", "review": "🔎 Alert review", "results": "📈 Results",
        "how": "ℹ️ How it works"}
want = st.query_params.get("tab", "review")
keys = list(TABS)
sb = st.sidebar
sb.markdown("## 🛡️ Sanctions screening")
sb.caption("ARGUS add-on · UN · OFAC · UAPA lists · synthetic customers")
tab = sb.radio("Go to", keys, index=keys.index(want) if want in keys else 2, format_func=TABS.get, label_visibility="collapsed")
if tab != want:
    st.query_params["tab"] = tab

ready = all((DATA / f).exists() for f in ("watchlist.csv.gz", "customers.csv", "answer_key.csv", "screening_pairs.csv"))
if not ready:
    st.title("🛡️ Sanctions screening")
    st.warning("The lists or the synthetic customers are not built yet.")
    st.markdown("Open Anaconda Prompt and run, from `argus\\screening`:\n```\npython fetch_lists.py\npython build_screening.py\n```\n"
                "`fetch_lists.py` downloads the public lists from the UN, US Treasury (OFAC) and India MHA sites. "
                "`build_screening.py` makes the synthetic customers and screens them. Then refresh this page.")
    st.stop()

stamp = max((DATA / f).stat().st_mtime for f in ("watchlist.csv.gz", "screening_pairs.csv", "customers.csv"))
watch, cust, ans, lp, src = load_all(stamp)
S = settings()
sb.markdown("---")
sb.markdown(f"**Live threshold:** {S['threshold']}  \n**Date-of-birth check:** {'on' if S['use_dob_check'] else 'off'}")
age_h = U.lists_age_hours()
if src:
    age_txt = "" if age_h is None else (f" ({age_h:.0f} h ago)" if age_h < 48 else f" ({age_h / 24:.0f} days ago)")
    sb.caption(f"Lists downloaded {src.get('snapshot_utc', '')[:16].replace('T', ' ')} UTC{age_txt} from official sites. "
               "Sandbox: synthetic customers, never filed or frozen.")
if U.running():
    sb.info("Updating the lists in the background...")
lists_here = [k for k in LIST_NAMES if k in set(watch["list"])]

# ------------------------------------------------------------------ Lists
if tab == "lists":
    st.title("📋 Lists loaded")
    say("The public lists, exactly as downloaded from the official sites, with the date and a fingerprint (SHA-256) "
        "of each file, so anyone can check which version was screened. Names are real public designations; "
        "the customers screened against them are synthetic.")
    u1, u2 = st.columns([1, 3])
    if U.running():
        u1.button("🔄 Update running...", disabled=True, width="stretch")
        u2.info("An update is running (started by ARGUS at start-up or by this button). Refresh the page in a minute.")
    elif u1.button("🔄 Update lists now", type="primary", width="stretch",
                   help="Downloads all five lists again from the official sites, then re-screens the same customers."):
        with st.spinner("Downloading the five lists and re-screening (about 1 to 2 minutes)..."):
            r = subprocess.run([sys.executable, "update_lists.py"], cwd=HERE, capture_output=True, text=True, timeout=1500)
        st.session_state["upd"] = (r.returncode, (r.stdout or "")[-5000:] + (r.stderr or "")[-1500:])
        st.cache_data.clear()
        st.cache_resource.clear()
        st.rerun()
    u2.caption("The lists update automatically each time ARGUS starts, if they are more than 24 hours old, and "
               "whenever you press this button. If a download fails or a list looks incomplete, the previous lists are "
               "kept and nothing is re-screened.")
    if "upd" in st.session_state:
        code, out = st.session_state["upd"]
        (st.success if code == 0 else st.warning)("Lists updated and customers re-screened." if code == 0 else
                                                   "The lists were not updated; the previous lists are still in use. Details below.")
        with st.expander("Update output"):
            st.code(out or "(no output)")
    att_p = DATA / "last_update_attempt.json"
    if att_p.exists():
        att = json.loads(att_p.read_text(encoding="utf-8"))
        if not att.get("replaced", True):
            st.warning(f"Last update attempt ({att.get('attempt_utc', '')[:16].replace('T', ' ')} UTC) kept the previous "
                       f"lists: {'; '.join(att.get('reasons', []))}.")
    if age_h is not None and age_h > 24 * 7:
        st.warning(f"The lists in use are {age_h / 24:.0f} days old. Press Update lists now.")
    cols = st.columns(max(len(lists_here), 1))
    colours = [T.CYAN, T.CORAL, T.GOLD, T.MINT, T.VIOLET]
    for col, L, colr in zip(cols, lists_here, colours):
        part = watch[watch["list"] == L]
        kpi(col, LIST_NAMES[L], f"{part['list_ref'].nunique():,}", f"entries · {len(part):,} names incl. aliases", colr)
    rows = []
    for s in src.get("sources", []):
        ch = s.get("changes") or {}
        rows.append({"List": s.get("source", ""), "Read OK": "yes" if s.get("ok") and s.get("names") else "NO",
                     "Entries": s.get("entries", 0), "Names": s.get("names", 0),
                     "New since last update": ch.get("entries_added", ""), "Removed": ch.get("entries_removed", ""),
                     "List's own date": s.get("list_date", ""), "Last updated (UTC)": (s.get("downloaded_utc") or "")[:16].replace("T", " "),
                     "Address": s.get("url", ""), "Served from": s.get("final_host", ""), "SHA-256 (first 16)": (s.get("sha256") or "")[:16],
                     "Problem": s.get("error", "")})
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(f"Snapshot {src.get('snapshot_utc', '')} · {src.get('names', len(watch)):,} names · "
               f"{src.get('snapshot_mb', '')} MB. Refresh: press Update lists now (or run `python update_lists.py`).")
    st.subheader("Screen one name")
    logic("Type any name to see how the matcher scores it against every list, at the floor of "
          f"{S['floor']}. Use it to test a spelling you are unsure of. Nothing is saved.")
    c1, c2, c3 = st.columns([3, 1, 1])
    q = c1.text_input("Name", placeholder="e.g. Mohd Hafeez Sayed")
    ptype = c2.selectbox("Type", ["individual", "entity"])
    qdob = c3.text_input("Birth year (optional)", max_chars=4)
    if q.strip():
        idx, norm = index_for(stamp, json.dumps(S))
        hits = M.screen_one(q, ptype, qdob, idx, norm, S)
        st.caption(f"Cleaned as: **{norm.clean(q, ptype)}**")
        if hits:
            df = pd.DataFrame(hits)
            live_col = "score_with_dob" if S["use_dob_check"] else "score"
            df["alert at live threshold"] = df[live_col] >= S["threshold"]
            st.dataframe(df.head(25), hide_index=True, width="stretch")
            st.caption("The tick in 'alert at live threshold' is read-only: it shows whether this name would raise an "
                       f"alert at the live threshold of {S['threshold']}. Entering a birth year turns on the "
                       "date-of-birth check for this test.")
        else:
            st.success(f"No list name scores {S['floor']} or more.")

# ------------------------------------------------------------------ Threshold tuning
elif tab == "tune":
    st.title("🎚️ Threshold tuning")
    say("Slide the threshold and watch the trade-off: a lower threshold raises more false positives for reviewers to "
        "clear; a higher one starts to miss disguised true matches. The answer key is known here because the "
        "customers are synthetic, which is what makes this a fair test.")
    c1, c2 = st.columns([3, 1])
    t = c1.slider("Threshold (score needed for an alert)", S["floor"], 100, int(S["threshold"]))
    use_dob = c2.toggle("Use the date-of-birth check", value=bool(S["use_dob_check"]),
                        help=f"Lowers the score by {S['dob_mismatch_penalty']} when both birth years are known and differ by more than a year.")
    cur = A.curve(lp, S["floor"], 100, use_dob)
    now = A.at_threshold(lp, t, use_dob)
    k = st.columns(5)
    kpi(k[0], "Alerts to review", f"{now['alerts']:,}", f"{now['customers_alerted']:,} customers", T.VIOLET)
    kpi(k[1], "False positives", f"{now['false_positives']:,}", "alerts that are not the listed party", T.GOLD)
    kpi(k[2], "True hits caught", f"{now['true_hits']} of {now['true_matches']}", "disguised and exact", T.MINT)
    kpi(k[3], "Missed hits", f"{now['missed_hits']}", "true matches below the threshold", T.CORAL)
    kpi(k[4], "Live setting", f"{S['threshold']}", "DOB check " + ("on" if S["use_dob_check"] else "off"), T.CYAN)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=cur["threshold"], y=cur["false_positives"], name="False positives (left)",
                             line=dict(color=T.GOLD, width=3)))
    fig.add_trace(go.Scatter(x=cur["threshold"], y=cur["missed_hits"], name="Missed true hits (right)", yaxis="y2",
                             line=dict(color=T.CORAL, width=3)))
    other = A.curve(lp, S["floor"], 100, not use_dob)
    fig.add_trace(go.Scatter(x=other["threshold"], y=other["false_positives"],
                             name=f"False positives {'without' if use_dob else 'with'} DOB check",
                             line=dict(color=T.GOLD, width=1.5, dash="dot")))
    fig.add_vline(x=t, line=dict(color=T.CYAN, dash="dash"), annotation_text=f"threshold {t}")
    fig.update_layout(yaxis=dict(title="False positives", type="log" if cur["false_positives"].max() > 2000 else "linear"),
                      yaxis2=dict(title="Missed true hits", overlaying="y", side="right", rangemode="tozero"),
                      xaxis=dict(title="Threshold"))
    st.plotly_chart(fig_base(fig, 420), width="stretch", config=PLAIN)
    miss = lp[lp["is_true"]]
    col = "score_with_dob" if use_dob else "score"
    by = miss.assign(caught=miss[col] >= t).groupby("case_type")["caught"].agg(["sum", "count"]).reset_index()
    by.columns = ["How the true match was disguised", "Caught", "Out of"]
    c3, c4 = st.columns([1, 1])
    c3.markdown("**Which disguises get through at this threshold**")
    c3.dataframe(by, hide_index=True, width="stretch")
    c4.markdown("**Every threshold**")
    c4.dataframe(cur[["threshold", "alerts", "customers_alerted", "false_positives", "missed_hits"]],
                 hide_index=True, width="stretch", height=260)
    nb = int((~miss["found_by_blocking"].astype(bool)).sum())
    if nb:
        st.warning(f"{nb} true match(es) were never compared because blocking (the sound-key shortcut) left them out. "
                   "No threshold can catch these; see How it works.")
    st.subheader("Change the live threshold")
    logic("A threshold change is a model change: write who and why. It is logged in config/threshold_log.csv "
          "and the Alert review queue uses the new setting at once.")
    with st.form("save_t"):
        who = st.text_input("Changed by", placeholder="Your name or role")
        why = st.text_area("Reason (evidence from the chart above)", placeholder="e.g. At 88, false positives fall by a third and no true match is lost.")
        if st.form_submit_button(f"Save threshold {t} and DOB check {'on' if use_dob else 'off'}"):
            if not who.strip() or len(why.strip()) < 10:
                st.error("Write who is changing it and a reason of at least a few words.")
            else:
                save_threshold(t, use_dob, who.strip(), why.strip())
                st.success("Saved. The review queue now uses this setting.")
                st.rerun()
    if THRESH_LOG.exists():
        st.caption("Change log")
        st.dataframe(pd.read_csv(THRESH_LOG, dtype=str), hide_index=True, width="stretch")

# ------------------------------------------------------------------ Alert review
elif tab == "review":
    st.title("🔎 Alert review")
    t, use_dob = int(S["threshold"]), bool(S["use_dob_check"])
    alerts = A.alerts_table(lp, cust, watch, t, use_dob)
    log = read_log()
    done = set(log.drop_duplicates("alert_id", keep="last")["alert_id"]) if not log.empty else set()
    say(f"{len(alerts):,} alerts at the live threshold of {t} (date-of-birth check {'on' if use_dob else 'off'}). "
        f"{len(done & set(alerts['alert_id'])):,} decided. Compare the customer with the list entry, then clear it as a "
        "false positive or escalate it, with a reason. The answer key stays hidden until the Results tab.")
    if alerts.empty:
        st.info("No alerts at this threshold.")
        st.stop()
    c1, c2 = st.columns([1, 3])
    c3 = st.container()
    show = c1.radio("Show", ["Open", "Decided", "All"], horizontal=True)
    lists_f = c2.multiselect("Lists", lists_here, default=lists_here)
    view = alerts[alerts["list"].isin(lists_f)]
    if show == "Open":
        view = view[~view["alert_id"].isin(done)]
    elif show == "Decided":
        view = view[view["alert_id"].isin(done)]
    if view.empty:
        st.success("Nothing in this view.")
        st.stop()
    label = lambda i: (f"{view.loc[i, 'alert_id']} · score {view.loc[i, 'score_with_dob' if use_dob else 'score']} · "
                       f"{view.loc[i, 'full_name']} vs {view.loc[i, 'matched_name']}")
    pick = c3.selectbox("Alert", list(view.index), format_func=label)
    a = view.loc[pick]
    left, right = st.columns(2)

    def side(col, title, rows):
        body = "".join(f"<tr><td class='k'>{k}</td><td>{v if str(v).strip() else '—'}</td></tr>" for k, v in rows)
        col.markdown(f"<div class='side'><h4>{title}</h4><table>{body}</table></div>", unsafe_allow_html=True)

    side(left, "Customer (synthetic)", [("ID", a["customer_id"]), ("Name", a["full_name"]), ("Type", a["party_type"]),
                                        ("Date of birth", a["dob"]), ("Nationality", a["nationality"]),
                                        ("City", a["city"]), ("Segment", a["segment"])])
    side(right, f"List entry · {LIST_NAMES.get(a['list'], a['list'])}",
         [("Reference", a["list_ref"]), ("Primary name", a["list_primary_name"]),
          ("Name that matched", f"{a['matched_name']} ({a['matched_kind']})"), ("Type", a["list_party_type"]),
          ("Programme", a["program"]), ("Date of birth", a["list_dob"]), ("Nationality", a["list_nationality"]),
          ("Listed on", a["listed_on"])])
    k = st.columns(4)
    kpi(k[0], "Score", f"{a['score']}", f"live threshold {t}", T.VIOLET)
    kpi(k[1], "Word match", f"{a['word_score']}", "closest word pairs", T.CYAN)
    kpi(k[2], "Whole name", f"{a['whole_score']}", "letters, spaces ignored", T.BLUE)
    kpi(k[3], "Date-of-birth check", a["dob_check"], f"score with DOB check {a['score_with_dob']}",
        T.MINT if a["dob_check"] == "match" else T.CORAL if a["dob_check"] == "mismatch" else T.GOLD)
    st.caption("Cleaned names: customer **" + M.Normaliser(S).clean(a["full_name"], a["party_type"]) + "** · list **"
               + M.Normaliser(S).clean(a["matched_name"], a["list_party_type"] or a["party_type"]) + "**")
    prev = log[log["alert_id"] == a["alert_id"]]
    if not prev.empty:
        p = prev.iloc[-1]
        st.info(f"Decided before: {p['decision']} · {p['reason']} · {p['reviewer']} · {p['decided_utc']}")
    with st.form(f"dec_{a['alert_id']}"):
        dec = st.radio("Decision", ["Clear as false positive", "Escalate"], horizontal=True)
        r1, r2 = st.columns(2)
        fp_r = r1.selectbox("If clearing: reason", FP_REASONS, help="Pick NA when you escalate.")
        esc_r = r2.selectbox("If escalating: reason", ESC_REASONS, help="Pick NA when you clear.")
        esc_to = r2.selectbox("Escalate to", ESCALATE_TO, help="Pick NA when you clear.")
        note = st.text_input("Note (what you compared)", placeholder="e.g. List DOB 1961, customer 1988; nationality differs.")
        who = st.text_input("Reviewer", value=st.session_state.get("reviewer", ""), placeholder="Reviewer name or ID")
        if st.form_submit_button("Save decision", type="primary"):
            escalating = dec == "Escalate"
            needs_note = escalating or fp_r.startswith("Other")
            if escalating and (esc_r == NA or esc_to == NA or fp_r != NA):
                st.error("To escalate: pick an escalation reason and who it goes to (Escalate to), and set the "
                         "clearing reason to NA.")
            elif not escalating and (fp_r == NA or esc_r != NA or esc_to != NA):
                st.error("To clear: pick a clearing reason, and set the escalation reason and Escalate to to NA.")
            elif not who.strip():
                st.error("Write the reviewer name.")
            elif needs_note and not note.strip():
                st.error("An escalation, or an 'Other' reason, needs a note.")
            else:
                st.session_state["reviewer"] = who.strip()
                append_log(dict(alert_id=a["alert_id"], customer_id=a["customer_id"], list=a["list"], list_ref=a["list_ref"],
                                score=a["score_with_dob" if use_dob else "score"], threshold_used=t,
                                decision="Escalate" if dec == "Escalate" else "Clear",
                                reason=esc_r if dec == "Escalate" else fp_r, note=note.strip(), reviewer=who.strip(),
                                decided_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                escalated_to=esc_to if escalating else ""))
                st.success("Saved to data/review_log.csv.")
                st.rerun()
    st.caption("Escalated alerts would go to the Principal Officer / MLRO. In a real bank, a confirmed match to a UN or "
               "UAPA list starts the freeze-and-report procedure under section 51A of UAPA. This sandbox files, "
               "freezes and reports nothing.")

# ------------------------------------------------------------------ Results
elif tab == "results":
    st.title("📈 Results")
    log = read_log()
    if log.empty:
        st.info("No decisions yet. Review some alerts first.")
        st.stop()
    res = A.reviewer_results(log, lp)
    k = st.columns(5)
    kpi(k[0], "Alerts decided", f"{res['decided']:,}", "latest decision per alert", T.VIOLET)
    kpi(k[1], "Escalated", f"{res['escalated']:,}", f"cleared {res['cleared']:,}", T.CYAN)
    reveal = st.toggle("Show the answer key comparison", value=False,
                       help="Keep it off while reviewing, so the answer key cannot steer your decisions.")
    if reveal:
        kpi(k[2], "Right escalations", f"{res['correct_escalations']}", "true matches escalated", T.MINT)
        kpi(k[3], "Wrongly cleared", f"{res['wrongly_cleared']}", "true matches cleared: the costly error", T.CORAL)
        kpi(k[4], "Decisions right", f"{res['accuracy']:.0%}", f"needless escalations {res['wrong_escalations']}", T.GOLD)
        tbl = res["table"].merge(ans[["customer_id", "case_type"]], on="customer_id", how="left")
        wrong = tbl[((tbl["decision"] == "Escalate") & ~tbl["is_true"]) | ((tbl["decision"] != "Escalate") & tbl["is_true"])]
        st.markdown("**Decisions that differ from the answer key**")
        st.dataframe(wrong[["alert_id", "decision", "reason", "case_type", "note", "reviewer", "decided_utc"]],
                     hide_index=True, width="stretch")
        t, use_dob = int(S["threshold"]), bool(S["use_dob_check"])
        col = "score_with_dob" if use_dob else "score"
        below = lp[lp["is_true"] & (lp[col] < t)].merge(cust[["customer_id", "full_name"]], on="customer_id")
        st.markdown(f"**True matches that never reached the queue at threshold {t}** ({len(below)})")
        st.dataframe(below[["customer_id", "full_name", "list", "list_ref", "matched_name", col, "case_type",
                            "found_by_blocking"]], hide_index=True, width="stretch")
    by = log.drop_duplicates("alert_id", keep="last").groupby(["decision", "reason"]).size().reset_index(name="alerts")
    st.markdown("**Reasons used**")
    st.dataframe(by, hide_index=True, width="stretch")
    st.download_button("Download the review log (CSV)", log.to_csv(index=False).encode("utf-8"), "argus_screening_review_log.csv",
                       "text/csv")

# ------------------------------------------------------------------ How it works
else:
    st.title("ℹ️ How it works")
    st.markdown(f"""
**What this is.** A sandbox I designed to show the full screening loop on safe data: public lists in, synthetic
customers screened, alerts reviewed, the threshold tuned with evidence. It is not live screening.

**1. Lists (official sites only).** `fetch_lists.py` downloads the UN Security Council Consolidated List (XML), the
US Treasury OFAC SDN and Consolidated (non-SDN) lists (CSV, with aliases), and India's MHA lists under UAPA: the
Fourth Schedule individual terrorists (web pages) and the First Schedule terrorist organisations (PDF). Each file is
kept with its address, download time and SHA-256 fingerprint in `data/sources.json`. Vessels and aircraft are left out.

**2. Customers (synthetic only).** `build_screening.py` makes about 560 customers (IDs SYN-C00001 ...). Most are clean.
Some are namesakes or share one word with a listed name (not matches). Some are listed parties in disguise:
spelling slips, swapped order, dropped middle name, Mohammed/Muhammad spellings, an alias, an initial, two changes at
once, a company with "Pvt Ltd" added. A guard refuses any customer file that is not synthetic.

**3. Matching (the logic I own).** Both names are cleaned the same way: accents, punctuation, titles (Mr, Shri),
particles (Al, Ul) and, for companies, legal words (Ltd, Trading) removed; spelling families turned into one form.
The **word match** pairs each word with its closest word on the other side (Jaro-Winkler); word pairs below 0.80
count as no match; extra words lower the score. A **whole-name** backstop compares the letters with spaces
removed and counts only at 90% or more. Score = the higher of the two, 0 to 100. Optional **date-of-birth check**:
minus {S['dob_mismatch_penalty']} when both birth years are known and more than a year apart.
All settings are in `config/settings.json`.

**4. Blocking.** To keep it fast, a customer is only compared with list names that share a sound key (first letter and
consonant shape). A true match whose every word is misspelt from the first letter can slip past; the build records
any such case and the Threshold tab shows it.

**5. Threshold.** An alert is raised at or above the live threshold (now {S['threshold']}). The Threshold tab shows the
trade-off between false positives and missed hits for every value, using the hidden answer key. A change needs a
name and a reason and is logged in `config/threshold_log.csv`.

**6. Review.** Each alert shows customer and list entry side by side, with the score parts. Clear as false positive
or escalate, with a reason and note; decisions go to `data/review_log.csv` (on this laptop only).

**7. Results.** Your decisions against the answer key: right escalations, true matches wrongly cleared (the costly
error), needless escalations, and the true matches that never reached the queue at this threshold.

Full steps: `argus/screening/docs/SCREENING_SOP.md`.
""")
