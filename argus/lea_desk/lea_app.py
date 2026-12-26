"""ARGUS LEA requests desk: police and cyber cell request mails turned into a maker-checker queue of freeze, lien,
unmark lien and unfreeze actions. Fictional data only; it reads a local folder of made-up mails and sends nothing.

Run:  streamlit run lea_app.py --server.port 8774      (or double-click ARGUS_LEA_Desk.bat)
"""
from __future__ import annotations

import io
import sys
from datetime import datetime, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))   # this folder first, wherever it is started from
import look as L  # noqa: E402
import mails as M  # noqa: E402
import mailreader as P  # noqa: E402
import store as S  # noqa: E402
import tour  # noqa: E402

st.set_page_config(page_title=L.APP, page_icon="🚔", layout="wide")
st.markdown(L.CSS, unsafe_allow_html=True)

NOW = datetime.now().replace(microsecond=0)
if not any(S.INBOX.glob("*.eml")) and not any(S.INBOX.glob("*.txt")):
    M.build()                                            # first run: the fictional inbox
fresh = S.sync(NOW)
meta = S.meta()
SLA = meta["sla"]
ss = st.session_state

TABS = ["📊 Overview", "📥 Inbox", "📋 Action queue", "🧾 Account history", "✉️ Reply drafts", "📜 Audit log", "ℹ️ How it works"]
TAB_KEYS = dict(zip(["overview", "inbox", "queue", "account", "reply", "audit", "how"], TABS))
if "tab" not in ss:
    ss["tab"] = TAB_KEYS.get(st.query_params.get("tab", ""), TABS[0])

# ------------------------------------------------------------------ sidebar
sb = st.sidebar
sb.markdown("## 🚔 LEA requests desk")
sb.caption("Fictional demo · leads for a person to act on")
who = sb.container(key="lea_who")
who.markdown("**Who is working**")
user = who.text_input("Your name", value=ss.get("user", "Maker A"), key="user")
role = who.radio("Role", ["Maker", "Checker"], horizontal=True, key="role",
                 help="Maker proposes the action after checking the mail. Checker approves it. They must be different people.")
with sb.expander("⏱ SLA settings"):
    st.caption("Used only when a mail gives no deadline of its own. Hours from when the mail came in.")
    changed = False
    for k_, lab in (("FREEZE", "Debit freeze"), ("LIEN_MARK", "Mark lien"), ("UNFREEZE", "Unfreeze"), ("LIEN_REMOVE", "Unmark lien"),
                    ("immediate", "When the mail says 'immediately'")):
        v = st.number_input(lab, min_value=1, max_value=240, value=int(SLA.get(k_, S.DEFAULT_SLA[k_])), step=1, key=f"sla_{k_}")
        if v != SLA.get(k_):
            SLA[k_], changed = v, True
    if changed:
        meta["sla"] = SLA
        S.save_meta(meta)
tour_go = False
if tour.available():
    tour_go = sb.button("🧭 Take the tour", width="stretch", key="lea_tour_btn", help="Walks you through this tab, one part at a time")
with sb.expander("♻️ Reset the demo"):
    st.caption("Builds a fresh fictional inbox and clears the queue and audit log. Nothing else is touched.")
    if st.checkbox("Yes, start the demo again", key="reset_ok") and st.button("Reset now", key="reset_btn", width="stretch"):
        M.build()
        S.sync(datetime.now())
        st.rerun()
sb.markdown('<div class="foot">Every mail, account and officer here is made up. Domains end in .example. Nothing is sent.</div>',
            unsafe_allow_html=True)

# ------------------------------------------------------------------ header
st.markdown(f'<div class="fict">⚠️ {L.BANNER}</div>', unsafe_allow_html=True)
k = S.kpis(NOW, SLA)
st.markdown(f'<div class="hero"><div><h1>🚔 LEA requests desk</h1><div class="sub">Freeze · mark lien · unmark lien · unfreeze, '
            f'from police and cyber cell mails, with maker-checker and an audit trail</div></div>'
            f'<span class="badge">{k["open"]} open · {k["overdue"]} overdue · {k["awaiting"]} with checker</span></div>',
            unsafe_allow_html=True)
new_mails = S.new_since_seen()
if fresh and ss.get("_seen_fresh") != fresh:
    ss["_seen_fresh"] = fresh
    st.toast(f"🔔 {len(fresh)} new LEA mail(s) read into the desk")
tab = st.radio("Tab", TABS, horizontal=True, key="tab", label_visibility="collapsed")


# ------------------------------------------------------------------ helpers
def sla_txt(it: dict) -> str:
    state, left = S.ageing(it, NOW, SLA)
    if state == "done":
        return "✅ Done"
    if state == "parked":
        return "⏸ Waiting for LEA"
    if left is None:
        return "⚪ No deadline"
    if state == "overdue":
        return f"🔴 Overdue {-left:.0f} h"
    return f"{'🟠' if state == 'due soon' else '🟢'} {left:.0f} h left"


def conf_txt(c: str) -> str:
    return {"High": "🟢 High", "Medium": "🟡 Medium", "Low": "🔴 Low"}.get(c, c)


def amt(x) -> str:
    return "" if x in (None, "", 0) else "Rs " + S.P_rs(x)


def fmt_t(iso: str | None) -> str:
    return datetime.fromisoformat(iso).strftime("%d %b %H:%M") if iso else ""


def queue_df(items: list[dict]) -> pd.DataFrame:
    rows = []
    for it in items:
        cks = S.checks(it, Q)
        nconf = sum(1 for lvl, _ in cks if lvl == "conflict")
        rows.append({"SLA": sla_txt(it), "Action ID": it["id"], "Action": P.LABEL.get(it["action"], "Not stated"),
                     "Account": it["account"], "Amount": amt(it["amount"]), "LEA": it["lea"], "Case": S.case_label(it),
                     "Status": it["status"], "Stage": it["stage"], "Maker": it["maker"], "Checker": it["checker"],
                     "Conflicts": f"⚠️ {nconf}" if nconf else "", "Received": fmt_t(it["received"]),
                     "Confidence": conf_txt(it["confidence"])})
    return pd.DataFrame(rows)


def show_checks(it: dict) -> list[tuple[str, str]]:
    cks = S.checks(it, Q)
    if not cks:
        st.markdown('<div class="chk ok">✅ No conflict found with the account\'s history or other requests</div>', unsafe_allow_html=True)
    for lvl, t in cks:
        st.markdown(f'<div class="chk {"c" if lvl == "conflict" else "i"}">{"⛔" if lvl == "conflict" else "ℹ️"} {t}</div>',
                    unsafe_allow_html=True)
    return cks


def act(fn, *a, ok: str = "", **kw):
    try:
        fn(*a, **kw)
        ss["_flash"] = ok
        st.rerun()
    except S.DeskError as e:
        st.error(str(e))


Q = S.queue()
MS = S.mails()
if ss.get("_flash"):
    st.success(ss.pop("_flash"))

# ------------------------------------------------------------------ Overview
if tab == TABS[0]:
    box = st.container(key="lea_kpis")
    c = box.columns(5)
    c[0].metric("Open actions", k["open"], help="New or in progress")
    c[1].metric("Overdue", k["overdue"], help="Past the mail's deadline, or the SLA setting when the mail gives none")
    c[2].metric("Due soon", k["due_soon"], help="Less than a third of the allowed time is left")
    c[3].metric("Waiting for checker", k["awaiting"])
    c[4].metric("Needs clarification", k["clarify"], help="Parked until the LEA clarifies")
    c = box.columns(5)
    c[0].metric("Done today", k["done_today"])
    c[1].metric("Accounts under freeze", k["frozen"])
    c[2].metric("Amount under lien", "Rs " + S.P_rs(k["lien_total"]))
    c[3].metric("Mails today", k["mails_today"])
    c[4].metric("Open with a conflict", k["conflicts"], help="Needs a checker's reviewed tick before approval")
    left, right = st.columns([3, 2])
    with left.container(key="lea_trend"):
        days = [NOW.date() - timedelta(days=i) for i in range(13, -1, -1)]
        fig = go.Figure()
        for code, lab in P.LABEL.items():
            ys = [sum(1 for x in Q if x["action"] == code and x["received"] and x["received"][:10] == d.isoformat()) for d in days]
            fig.add_bar(x=[d.strftime("%d %b") for d in days], y=ys, name=lab, marker_color=L.ACTION_COLOUR[lab])
        fig.update_layout(template=L.TEMPLATE, barmode="stack", title="Requests received per day, last 14 days", height=380,
                          legend=dict(orientation="h", y=-0.18))
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    with right.container(key="lea_age"):
        open_ = [x for x in Q if x["status"] in (S.NEW, S.WIP)]
        cats = ["overdue", "due soon", "on time"]
        cnt = [sum(1 for x in open_ if S.ageing(x, NOW, SLA)[0] == c_) for c_ in cats]
        fig = go.Figure(go.Bar(x=cnt, y=["Overdue", "Due soon", "On time"], orientation="h", marker_color=[L.RED, L.ORANGE, L.MINT],
                               text=cnt, textposition="auto"))
        fig.update_layout(template=L.TEMPLATE, title="Open actions by ageing", height=380, yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    with st.container(key="lea_attention"):
        st.markdown("#### Needs attention now")
        rank = {"overdue": 0, "due soon": 1, "on time": 2}
        hot = [x for x in Q if x["status"] in (S.NEW, S.WIP)]
        hot.sort(key=lambda x: (rank.get(S.ageing(x, NOW, SLA)[0], 3), -sum(1 for l_, _ in S.checks(x, Q) if l_ == "conflict"),
                                x["received"] or ""))
        df = queue_df(hot[:10])
        if df.empty:
            st.info("Nothing open. The queue is clear.")
        else:
            st.dataframe(df[["SLA", "Action ID", "Action", "Account", "Amount", "LEA", "Status", "Stage", "Conflicts"]],
                         hide_index=True, width="stretch")
            st.caption("Open the Action queue tab to work any of these.")

# ------------------------------------------------------------------ Inbox
elif tab == TABS[1]:
    with st.container(key="lea_bell"):
        if new_mails:
            lst = ", ".join(f"{d['mail_id']} ({(d.get('lea') or d.get('sender_name') or '?')[:34]})" for d in new_mails[:6])
            st.markdown(f'<div class="bell">🔔 <b>{len(new_mails)} new LEA mail(s)</b> since you last looked: {lst}'
                        f'{" ..." if len(new_mails) > 6 else ""}</div>', unsafe_allow_html=True)
            if st.button("Mark as seen", key="seen_btn"):
                S.mark_seen(NOW)
                st.rerun()
        else:
            st.markdown('<div class="bell">🔕 No new LEA mails since you last looked.</div>', unsafe_allow_html=True)
    with st.container(key="lea_sim"):
        c1, c2 = st.columns([1, 2])
        if c1.button("📨 Simulate a new LEA mail", width="stretch", key="sim_btn",
                     help="Drops one made-up request mail into the local demo inbox, timed now"):
            ids = M.add_new(1)
            S.sync(datetime.now())
            ss["_flash"] = f"New fictional mail {', '.join(ids)} arrived and was read into the queue."
            st.rerun()
        with c2.expander("✍️ Paste a made-up mail to test the reader"):
            st.caption("Fictional wording only. It stays on this laptop.")
            frm = st.text_input("From address", "sho.test@police.example", key="paste_from")
            subj = st.text_input("Subject", "Request for debit freeze", key="paste_subj")
            body = st.text_area("Mail text", height=160, key="paste_body",
                                value="Sir,\nRef: NCRP Acknowledgement No. 81234567890123\nYou are requested, u/s 106 BNSS, to mark lien "
                                      "of Rs. 35,000/- in Account No. 99991234567890.\nKindly act within 24 hours.\nInspector of "
                                      "Police, Test Cyber Police Station")
            pv = P.parse_text("PREVIEW", "pasted", "", frm.lower(), subj, NOW, body, SLA.get("immediate", 4))
            st.markdown(f"**Reader's view:** {conf_txt(pv.confidence)} · " + "; ".join(
                f"{r.account} → {P.LABEL.get(r.action, 'not stated')} {amt(r.amount)}" for r in pv.rows) or "no account found")
            for r_ in pv.reasons:
                st.markdown(f"- {r_}")
            if st.button("Add it to the demo inbox", key="paste_add"):
                n = len(list(S.INBOX.glob("*"))) + 1
                f = S.INBOX / f"P{n:03d}_{NOW:%Y%m%d_%H%M}.txt"
                f.write_text(f"From: {frm}\nSubject: {subj}\nDate: {NOW:%a, %d %b %Y %H:%M:%S} +0000\n\n{body}", encoding="utf-8")
                S.sync(datetime.now())
                ss["_flash"] = f"Added as {f.stem.split('_')[0]}."
                st.rerun()
    order = sorted(MS.values(), key=lambda d: d.get("received") or "", reverse=True)
    with st.container(key="lea_mails"):
        st.markdown("#### Inbox, as read")
        maker = role == "Maker"
        st.markdown(
            '<div style="font-size:14px;color:#C9D6FF;margin:-4px 0 6px">'
            + ("<b>Act in one select:</b> each row is one account line from a mail, pre-filled with what the reader found "
               "(left blank when its confidence is low). Change or pick the <b>Action</b> (or tick <b>✔ Act</b> if the pre-fill is "
               "already right), then press <b>Apply</b>: as Maker it proposes the action to the checker, exactly as the full form does."
               if maker else
               "<b>Decide in one select:</b> pick the same action the maker proposed to <b>approve</b> it, "
               "<i>Reject (return to maker)</i> or a different action to send it back, or <i>Ask LEA for clarification</i>. "
               "A row with a conflict needs <b>Conflict reviewed</b> ticked and a <b>Remark</b>, as in the full form.")
            + " Maker-checker, the conflict checks and the audit log all apply; a blocked row shows why in <b>Result</b>.</div>",
            unsafe_allow_html=True)
        res = ss.get("inbox_res", {})
        rows, meta_rows = [], {}
        for d in order:
            lines = [x for x in Q if x["mail_id"] == d["mail_id"]] or [None]
            for it in lines:
                key = it["id"] if it else d["mail_id"]
                case = " / ".join(x for x in (d.get("ack") and "Ack " + d["ack"], d.get("fir") and "FIR " + d["fir"]) if x)
                if it:
                    cks = S.checks(it, Q)
                    conf = [t for lvl, t in cks if lvl == "conflict"]
                    status = it["status"] + (f" · {it['stage']}" if it["stage"] else "")
                    open_for_maker = it["status"] in (S.NEW, S.WIP) and it["stage"] != S.AWAIT
                    found = P.LABEL.get(it["action"], "") if it.get("action") else ""
                    if maker:
                        pre = found if (open_for_maker and found and d.get("confidence") != "Low") else ""
                    else:
                        pre = ""
                    proposed = (S.NOACTION_CHOICE if it.get("close") else P.LABEL.get(it.get("action"), "")) \
                        if it["stage"] == S.AWAIT else ""
                    checks_txt = ("⛔ " + " | ".join(conf)) if conf else ("ℹ️ " + cks[0][1] if cks else "✅ no conflict")
                else:
                    status, proposed, found = "No account line", "", ""
                    pre = S.NOACTION_CHOICE if (maker and d.get("kind") == "info" and d.get("confidence") != "Low") else ""
                    checks_txt = "ℹ️ no account line read from this mail"
                r = res.get(key)
                rows.append({"key": key, "Mail": d["mail_id"], "Received": fmt_t(d.get("received")),
                             "From": (d.get("lea") or d.get("sender_name") or "")[:40],
                             "Account": it["account"] if it else "-", "Amount": amt(it["amount"]) if it else "",
                             "Reader found": found or ({"info": "Info only", "unclear": "Unclear"}.get(d.get("kind"), "-")),
                             "Confidence": conf_txt(d.get("confidence", "")), "Case": case, "Status": status,
                             **({} if maker else {"Maker proposed": proposed}),
                             "Checks": checks_txt, "Action": pre, "✔ Act": False, "Remark": "", "Conflict reviewed": False,
                             "Result": ("✅ " if r[0] else "⛔ ") + r[1] if r else ""})
                meta_rows[key] = dict(item_id=it["id"] if it else None, mail_id=d["mail_id"], pre=pre)
        base = pd.DataFrame(rows).set_index("key")
        ver = ss.setdefault("inbox_ver", 0)
        choices = S.MAKER_CHOICES if maker else S.CHECKER_CHOICES
        ed = st.data_editor(
            base, hide_index=True, width="stretch", height=min(560, 42 + 35 * len(base)), key=f"inbox_ed_{role}_{ver}",
            disabled=[c for c in base.columns if c not in ("Action", "✔ Act", "Remark", "Conflict reviewed")],
            column_order=["Mail", "Account", "Reader found", "Confidence", *([] if maker else ["Maker proposed"]), "Action", "✔ Act",
                          "Remark", "Conflict reviewed", "Result", "Checks", "Status", "Amount", "From", "Case", "Received"],
            column_config={
                "Action": st.column_config.SelectboxColumn("Action ✏️", options=choices, width="medium",
                                                           help="Pre-filled with what the reader found. Pick to act on this row."),
                "Remark": st.column_config.TextColumn("Remark ✏️", width="medium",
                                                      help="Needed when you approve over a conflict, ask for clarification or reject"),
                "✔ Act": st.column_config.CheckboxColumn("✔ Act", width="small",
                                                         help="Tick to act on a row whose pre-filled Action is already right. "
                                                              "Changing the Action counts by itself."),
                "Conflict reviewed": st.column_config.CheckboxColumn("Conflict reviewed ✏️", width="medium",
                                                                     help="Checker: tick when you reviewed the ⛔ conflict and the action is still right"),
                "Checks": st.column_config.TextColumn("Checks", width="large"),
                "Result": st.column_config.TextColumn("Result", width="large"),
                "Mail": st.column_config.TextColumn("Mail", width="small"),
                "Account": st.column_config.TextColumn("Account", width="medium"),
            })
        changes = [dict(key=k_, choice=row["Action"], remark=row["Remark"], reviewed=row["Conflict reviewed"], **meta_rows[k_])
                   for k_, row in ed.iterrows()
                   if row["Action"] and (row["Action"] != meta_rows[k_]["pre"] or row["✔ Act"])]
        a1, a2 = st.columns([1, 3], vertical_alignment="center")
        go_ = a1.button(f"✅ Apply {len(changes)} changed row(s)" if changes else "✅ Apply", type="primary", width="stretch",
                        key="inbox_apply", disabled=not changes)
        a2.caption("Applied: rows whose Action you changed, and rows you ticked ✔ Act. Other pre-filled rows do nothing until you act.")
        if go_ and changes:
            out = S.inbox_apply(changes, user, role)
            ss["inbox_res"] = out
            ss["inbox_ver"] = ver + 1                    # fresh table: statuses and pre-fills follow the new state
            n_ok = sum(1 for ok_, _ in out.values() if ok_)
            ss["_flash"] = f"{n_ok} of {len(out)} row(s) applied." + (" See Result for the rows a check blocked." if n_ok < len(out) else "")
            st.rerun()
    with st.container(key="lea_detail"):
        ids = [d["mail_id"] for d in order]
        pick = st.selectbox("Open a mail", ids, key="mail_pick",
                            format_func=lambda i: f"{i} · {MS[i].get('subject', '')[:80]}")
        if pick:
            d = MS[pick]
            l_, r_ = st.columns([1, 1])
            with l_:
                st.markdown(f"**From:** {d.get('sender_name', '')} &lt;{d.get('sender_addr', '')}&gt;  \n**Subject:** {d.get('subject', '')}"
                            f"  \n**Received:** {fmt_t(d.get('received'))}", unsafe_allow_html=True)
                import html as _h
                st.markdown(f'<div class="mailbox">{_h.escape(d.get("body", ""))}</div>', unsafe_allow_html=True)
            with r_:
                dl = fmt_t(d.get("deadline")) + (f" ({d.get('deadline_text')})" if d.get("deadline_text") else "") if d.get("deadline") \
                    else "not stated: SLA setting applies"
                st.markdown(
                    f'<div class="kv"><b>Confidence:</b> {conf_txt(d.get("confidence", ""))}<br><b>Kind:</b> {d.get("kind")}<br>'
                    f'<b>LEA:</b> {d.get("lea") or "-"}<br><b>Officer:</b> {d.get("officer") or "-"}<br>'
                    f'<b>Sender domain known:</b> {"yes" if d.get("domain_known") else "NO"}<br>'
                    f'<b>Ack No.:</b> {d.get("ack") or "-"} &nbsp; <b>FIR:</b> {d.get("fir") or "-"} &nbsp; '
                    f'<b>Letter:</b> {d.get("letter_ref") or "-"}<br><b>Legal provision:</b> {d.get("legal") or "-"}<br>'
                    f'<b>Court order mentioned:</b> {d.get("court") or "-"}<br><b>Deadline:</b> {dl}</div>', unsafe_allow_html=True)
                st.dataframe(pd.DataFrame([{"Account": r["account"], "Action": P.LABEL.get(r["action"], "Not stated"),
                                            "Amount": amt(r["amount"]), "Demo Bank format": "yes" if r["ours"] else "NO"}
                                           for r in d["rows"]]), hide_index=True, width="stretch")
                for rsn in d.get("reasons", []):
                    st.markdown(f"- {rsn}")
                with st.expander("✏️ Correct the reading (maker)"):
                    with st.form(f"fix_{pick}"):
                        f_lea = st.text_input("Police station / unit", d.get("lea", ""))
                        a1, a2 = st.columns(2)
                        f_ack = a1.text_input("Acknowledgement No.", d.get("ack", ""))
                        f_fir = a2.text_input("FIR No.", d.get("fir", ""))
                        f_leg = st.text_input("Legal provision", d.get("legal", ""))
                        has_dl = st.checkbox("The mail gives a deadline", value=bool(d.get("deadline")))
                        dd = datetime.fromisoformat(d["deadline"]) if d.get("deadline") else NOW + timedelta(hours=24)
                        b1, b2 = st.columns(2)
                        f_dd = b1.date_input("Deadline date", dd.date())
                        f_dt = b2.time_input("Deadline time", dd.time().replace(second=0))
                        ed = st.data_editor(pd.DataFrame([{"account": r["account"], "action": r["action"] or "",
                                                           "amount": r["amount"]} for r in d["rows"]] or
                                                         [{"account": "", "action": "", "amount": None}]),
                                            num_rows="dynamic", hide_index=True, width="stretch",
                                            column_config={"account": st.column_config.TextColumn("Account No."),
                                                           "action": st.column_config.SelectboxColumn("Action", options=["", *P.TYPES]),
                                                           "amount": st.column_config.NumberColumn("Amount (Rs)", min_value=0)})
                        if st.form_submit_button("Save correction", type="primary"):
                            fields = dict(lea=f_lea, ack=f_ack.strip(), fir=f_fir.strip(), legal=f_leg,
                                          deadline=datetime.combine(f_dd, f_dt).isoformat() if has_dl else None)
                            rows_ = [dict(account=r["account"], action=r["action"] or None,
                                          amount=None if pd.isna(r["amount"]) else r["amount"]) for r in ed.to_dict("records")]
                            act(S.correct, pick, user, fields, rows_, ok=f"{pick} corrected; its actions were rebuilt.")

# ------------------------------------------------------------------ Action queue
elif tab == TABS[2]:
    with st.container(key="lea_qfilter"):
        f1, f2, f3, f4 = st.columns([2, 2, 1.3, 1.5])
        f_st = f1.multiselect("Status", S.STATUSES, default=[S.NEW, S.WIP], key="q_status")
        f_ac = f2.multiselect("Action", list(P.LABEL.values()) + ["Not stated"], key="q_action")
        f_cf = f3.toggle("Only conflicts", key="q_conf")
        f_q = f4.text_input("Account or ID contains", key="q_text")
    items = [x for x in Q if (not f_st or x["status"] in f_st) and (not f_ac or P.LABEL.get(x["action"], "Not stated") in f_ac)
             and (not f_q or f_q.strip() in x["account"] or f_q.strip().upper() in x["id"])]
    if f_cf:
        items = [x for x in items if any(l_ == "conflict" for l_, _ in S.checks(x, Q))]
    items.sort(key=lambda x: (x["status"] == S.DONE, x["received"] or ""), reverse=False)
    with st.container(key="lea_queue"):
        df = queue_df(items)
        st.markdown(f"#### Action queue · {len(items)} shown")
        if df.empty:
            st.info("Nothing matches these filters.")
        else:
            def colour(v: str) -> str:
                return ("color:#FF8A8A;font-weight:700" if v.startswith("🔴") else "color:#FFB35C;font-weight:700"
                        if v.startswith("🟠") else "color:#7CF0BE" if v.startswith("🟢") else "")
            sty = getattr(df.style, "map", None) or df.style.applymap          # pandas 2.0 has only applymap
            sty = sty(colour, subset=["SLA"])
            st.dataframe(sty, hide_index=True, width="stretch", height=min(560, 40 + 36 * len(df)))
            buf = io.StringIO()
            queue_df(Q).to_csv(buf, index=False)
            st.download_button("⬇️ Download the whole queue (CSV)", buf.getvalue(), "lea_queue_fictional.csv", "text/csv")
    with st.container(key="lea_work"):
        st.markdown("#### Work one action")
        ids = [x["id"] for x in items] or [x["id"] for x in Q]
        pick = st.selectbox("Action ID", ids, key="work_pick",
                            format_func=lambda i: f"{i} · {next((P.LABEL.get(x['action'], 'Not stated') + ' · ' + x['account']) for x in Q if x['id'] == i)}")
        it = next((x for x in Q if x["id"] == pick), None)
        if it:
            a, b = st.columns([1, 1])
            with a:
                dl, src = S.deadline(it, SLA)
                st.markdown(
                    f'<div class="kv"><b>{P.LABEL.get(it["action"], "Action not stated")}</b> · A/c <b>{it["account"]}</b> '
                    f'{("· " + amt(it["amount"])) if it["amount"] else ""}<br><b>LEA:</b> {it["lea"]}<br><b>Case:</b> {S.case_label(it)}'
                    f'<br><b>Mail:</b> {it["mail_id"]} · received {fmt_t(it["received"])}<br><b>Deadline:</b> '
                    f'{dl.strftime("%d %b %H:%M") if dl else "-"} ({"from the mail" if src == "mail" else "SLA setting"}) · {sla_txt(it)}<br>'
                    f'<b>Status:</b> {it["status"]}{(" · " + it["stage"]) if it["stage"] else ""}<br><b>Maker:</b> {it["maker"] or "-"} · '
                    f'<b>Checker:</b> {it["checker"] or "-"}<br><b>Last remark:</b> {it["remark"] or "-"}</div>', unsafe_allow_html=True)
                if it["action"] == "FREEZE":
                    st.caption("Maker's checklist: account and name match the mail, case reference noted, balance at freeze noted.")
                elif it["action"] == "UNFREEZE":
                    st.caption("Maker's checklist: the release comes from the LEA that asked for the freeze, or a court order; "
                               "no other active freeze on the account.")
            with b:
                st.markdown("**Checks**")
                cks = show_checks(it)
            has_conf = any(l_ == "conflict" for l_, _ in cks)
            remark = st.text_input("Remark (required for clarification, return and conflict approval)", key=f"rm_{pick}")
            c1, c2, c3 = st.columns(3)
            if role == "Maker":
                if it["status"] in (S.NEW, S.WIP) and it["stage"] != S.AWAIT:
                    if c1.button("📤 Propose to checker", type="primary", width="stretch", key="b_prop"):
                        act(S.propose, pick, user, remark, ok=f"{pick} sent to the checker.")
                if it["status"] in (S.NEW, S.WIP):
                    if c2.button("❓ Needs clarification from LEA", width="stretch", key="b_clar"):
                        act(S.clarify, pick, user, "Maker", remark, ok=f"{pick} parked until the LEA clarifies.")
                if it["status"] == S.REJ:
                    if c1.button("↩️ Reopen (clarification received)", width="stretch", key="b_reopen"):
                        act(S.reopen, pick, user, remark or "Clarification received", ok=f"{pick} is back in work.")
                if it["stage"] == S.AWAIT:
                    st.info("Waiting for a checker. Switch the role to Checker (with a different name) to approve it.")
            else:
                if it["stage"] == S.AWAIT:
                    rev = st.checkbox("I have reviewed the conflict above and the action is still right", key=f"rv_{pick}") if has_conf else False
                    if c1.button("✅ Approve", type="primary", width="stretch", key="b_appr"):
                        act(S.approve, pick, user, remark, rev, ok=f"{pick} approved and done. The account history is updated.")
                    if c2.button("↩️ Return to maker", width="stretch", key="b_ret"):
                        act(S.send_back, pick, user, remark, ok=f"{pick} returned to the maker.")
                    if c3.button("❓ Needs clarification", width="stretch", key="b_clar2"):
                        act(S.clarify, pick, user, "Checker", remark, ok=f"{pick} parked until the LEA clarifies.")
                elif it["status"] != S.DONE:
                    st.info("Nothing for a checker yet: the maker has not proposed this action.")
            if it["status"] == S.DONE:
                st.success(f"Done on {fmt_t(it['done_at'])} by maker {it['maker']} and checker {it['checker']}.")

# ------------------------------------------------------------------ Account history
elif tab == TABS[3]:
    with st.container(key="lea_acct"):
        accts = sorted({x["account"] for x in Q})
        pos_all = S.positions(Q)
        default = ss.get("acct_pick") or next((x["account"] for x in Q if x["action"] == "UNFREEZE" and x["status"] != S.DONE), accts[0])
        pick = st.selectbox("Account", accts, index=accts.index(default) if default in accts else 0, key="acct_pick",
                            format_func=lambda a: a + ("  ❄️ frozen" if pos_all.get(a, {}).get("freezes") else "") +
                            ("  🔒 lien" if pos_all.get(a, {}).get("liens") else ""))
        pos = pos_all.get(pick, {"freezes": [], "liens": [], "events": []})
        c = st.columns(3)
        c[0].metric("Debit freeze", f"Yes, {len(pos['freezes'])} case(s)" if pos["freezes"] else "No")
        c[1].metric("Lien total", "Rs " + S.P_rs(sum(x["amount"] for x in pos["liens"])) if pos["liens"] else "None")
        c[2].metric("Requests received", sum(1 for x in Q if x["account"] == pick))
        l_, r_ = st.columns(2)
        with l_:
            st.markdown("**Active freezes**")
            st.dataframe(pd.DataFrame([{"Case": S.case_label(f), "LEA": f["lea"], "Since": fmt_t(f["since"]), "Action ID": f["item"]}
                                       for f in pos["freezes"]]) if pos["freezes"] else pd.DataFrame({"": ["None"]}),
                         hide_index=True, width="stretch")
        with r_:
            st.markdown("**Active liens**")
            st.dataframe(pd.DataFrame([{"Case": S.case_label(x), "Amount": amt(x["amount"]), "LEA": x["lea"], "Since": fmt_t(x["since"])}
                                       for x in pos["liens"]]) if pos["liens"] else pd.DataFrame({"": ["None"]}),
                         hide_index=True, width="stretch")
        st.markdown("**Every request for this account, oldest first**")
        hist = sorted((x for x in Q if x["account"] == pick), key=lambda x: x["received"] or "")
        st.dataframe(pd.DataFrame([{"Received": fmt_t(x["received"]), "Action ID": x["id"], "Action": P.LABEL.get(x["action"], "Not stated"),
                                    "Amount": amt(x["amount"]), "Case": S.case_label(x), "LEA": x["lea"], "Status": x["status"],
                                    "Done": fmt_t(x["done_at"]), "Maker / checker": f"{x['maker']} / {x['checker']}".strip(" /")}
                                   for x in hist]), hide_index=True, width="stretch")
        opn = [x for x in hist if x["status"] in (S.NEW, S.WIP)]
        if opn:
            st.markdown("**Checks on the open requests**")
            for x in opn:
                st.markdown(f"*{x['id']} · {P.LABEL.get(x['action'], 'Not stated')}*")
                show_checks(x)

# ------------------------------------------------------------------ Reply drafts
elif tab == TABS[4]:
    with st.container(key="lea_reply"):
        st.markdown("#### Action taken report, as a draft")
        st.caption("Built from what the desk actually did. Copy it into your official mail yourself. The desk never sends anything.")
        order = sorted(MS.values(), key=lambda d: d.get("received") or "", reverse=True)
        pick = st.selectbox("Mail", [d["mail_id"] for d in order], key="reply_pick",
                            format_func=lambda i: f"{i} · {MS[i].get('subject', '')[:80]}")
        if pick:
            txt = S.reply_draft(pick, user)
            st.text_area("Draft (editing here is not saved)", txt, height=420, key=f"draft_{pick}")
            st.download_button("⬇️ Download the draft (.txt)", txt, f"{pick}_reply_draft_fictional.txt", "text/plain")

# ------------------------------------------------------------------ Audit log
elif tab == TABS[5]:
    with st.container(key="lea_audit"):
        ok, bad = S.verify_audit()
        rows = S.audit_rows()
        if ok:
            st.success(f"Audit chain intact: all {len(rows)} lines match their hashes.")
        else:
            st.error(f"Audit chain broken at line {bad}: a line was changed or removed after it was written.")
        df = pd.DataFrame(rows[::-1])
        if not df.empty:
            st.dataframe(df[["time", "user", "role", "event", "item_id", "mail_id", "from_status", "to_status", "remark"]],
                         hide_index=True, width="stretch", height=520)
            st.download_button("⬇️ Download audit log (CSV)", (S.STATE / "audit_log.csv").read_bytes(), "lea_audit_log_fictional.csv",
                               "text/csv")
        st.caption("Kept in lea_desk/state/audit_log.csv on this laptop. Git ignores that folder, so it is never pushed.")

# ------------------------------------------------------------------ How it works
else:
    st.markdown("""
#### What the desk does
1. **Reads the inbox.** A local folder of made-up mails (`lea_desk/data/inbox`). Each mail is read by plain rules, not a model:
   request type, accounts, amounts, police station, FIR / acknowledgement number, letter date, legal provision and deadline.
2. **Flags its own doubts.** Confidence is **Low** when something critical is missing or doubtful (no action word, no account,
   lien without amount, sender domain not on the known list), **Medium** for gaps to check (no case reference, no legal provision,
   account not in Demo Bank's format, mixed actions), **High** otherwise. A maker can correct any reading by hand; the original stays
   on file and the correction goes in the audit log.
3. **Builds the queue.** One action per account per mail. Status runs **New → In progress → Done**, or **Rejected - needs
   clarification** when the LEA must clarify first.
4. **Maker-checker.** The maker checks the mail and proposes; a different person, the checker, approves, returns or parks it.
   An action with an open conflict can only be approved with a ticked review and a written reason.
5. **Checks every action against the account's history.** Unfreeze with no freeze on record, unfreeze while another case still
   holds a freeze, release of more lien than is on record, a repeat of the same request (reminder mails), an account of another
   bank, and an unknown sender domain (fake police mails are a known way to get mule accounts released).
6. **SLA colours.** The deadline is the mail's own (within 24 hours, by a date, immediately) or the SLA setting in the sidebar.
   Red = overdue, amber = less than a third of the allowed time left, green = on time.
7. **Drafts the reply.** The action taken report is drafted from what was actually done, for you to copy. Nothing is sent.
8. **Audit log.** Every step with who, when and why, hash-chained so a changed line shows up.

#### What it is not
A demonstration on fictional data. It is not connected to any mailbox, core banking system or police portal, and it
does not decide anything: every action needs two people.
""")

st.markdown('<div class="foot">ARGUS LEA requests desk · fictional demo data · leads for people to act on, never automatic actions</div>',
            unsafe_allow_html=True)

if tour_go:
    ss["lea_tour_n"] = ss.get("lea_tour_n", 0) + 1
    tour.start(tab, nonce=f"{tab}-{ss['lea_tour_n']}")
