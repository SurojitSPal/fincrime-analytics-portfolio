"""The screens for approval.py. Two screens, three logins: the analyst checks the file and proposes; the approval
screen is where the supervisor and the senior decide. Approvers never edit data."""
from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

import approval as A
import core
import fix as X
import issues as I
import look
import quality as Q

USER = "dm_user"


def user() -> str | None:
    u = st.session_state.get(USER)
    return u if u in A.users() else None


def role() -> str | None:
    return A.users()[user()]["role"] if user() else None


def _flash(msg: str) -> None:
    st.session_state["dm_flash"] = msg
    st.rerun()


def _sign_out() -> None:
    st.session_state.pop(USER, None)


def _try_sign_in(uid: str, new: bool) -> None:
    code = st.session_state.get(f"dm_code_{uid}", "")
    try:
        if new:
            A.set_passcode(uid, code)
        elif not A.check_passcode(uid, code):
            raise A.Refused("That passcode is not right.")
        st.session_state[USER] = uid
        st.session_state.pop(f"dm_code_{uid}", None)
    except A.Refused as e:
        st.session_state["dm_sign_err"] = str(e)


def sign_in() -> None:
    """A bar that says who is at the screen. One person at a time."""
    # Sign in and out are button callbacks, not st.rerun: Streamlit 1.51's test tool keeps the old widgets after a rerun.
    bad = A.verify()
    if bad:
        st.error(f"{bad} No approved change is applied and nothing new can be recorded until this is looked into.")
    if st.session_state.get("dm_flash"):
        st.success(st.session_state.pop("dm_flash"))
    if user():
        a, b = st.columns([5, 1], vertical_alignment="center")
        a.info(f"Signed in as {A.who(user())}. Sign out before another person takes over.")
        b.button("Sign out", width="stretch", key="dm_out", on_click=_sign_out)
        return
    with st.expander("🔐 Sign in: analyst, supervisor or senior", expanded=True):
        st.caption("Demo logins only: a demonstration of maker and checker, not real access control. Each user picks a passcode the "
                   "first time; only a scrambled form of it is kept on this computer. Do not use a real password.")
        a, b = st.columns([2, 3], vertical_alignment="bottom")
        uid = a.selectbox("User", list(A.users()), format_func=A.who, key="dm_uid")
        new = not A.has_passcode(uid)
        # A form, so that Enter in the passcode box does what the button does. The user list stays outside it,
        # so that the labels change as soon as another user is picked.
        with b.form(f"dm_sign_{uid}", border=False):
            c, d = st.columns([2, 1], vertical_alignment="bottom")
            c.text_input("Choose a passcode (first time)" if new else "Passcode", type="password", key=f"dm_code_{uid}")
            d.form_submit_button("Set and sign in" if new else "Sign in", width="stretch", key="dm_in",
                                 on_click=_try_sign_in, args=(uid, new))
        if st.session_state.get("dm_sign_err"):
            st.error(st.session_state.pop("dm_sign_err"))


def _hidden(f: core.Loaded) -> set:
    return {f.mapping[x] for x in core.MASKED_FIELDS if f.has(x)}


def _change_table(f: core.Loaded, changes: list, real: bool) -> pd.DataFrame:
    hide = set() if real else _hidden(f)
    return pd.DataFrame([{"Cell": c["cell"], "Column name": c["column"],
                          "Old value": core.mask(c["before"]) if c["column"] in hide else c["before"],
                          "New value": core.mask(c["after"]) if c["column"] in hide else c["after"],
                          "How": c["step"]} for c in changes])


@st.cache_data(show_spinner="Working out what accepting it would change...")
def _effect(key: str, today: str, _cur: core.Loaded, _changes: list):
    """Controls failing and hubs flagged, now and with these changes, and whether the file has moved on."""
    after, _, stale = A.apply_changes(_cur, _changes)
    failing = [sum(x.verdict == "FAIL" for x in Q.run_rules(c, today)) for c in (_cur, after)]
    scored = [core.detection(c.df, c.mapping) for c in (_cur, after)]
    hubs = [len(h) for s, h in scored] if all(s is not None for s, _ in scored) else None
    return failing, hubs, bool(stale)


def _attach(key: str):
    """The optional upload on a correction. The key changes after each send, so a file is never carried over."""
    up = st.file_uploader("Supporting document (optional)", type=list(A.EVIDENCE_TYPES),
                          key=f"{key}_{st.session_state.get('dm_sent', 0)}")
    st.caption(f"Up to {A.MAX_EVIDENCE // (1024 * 1024)} MB. Demo data only: attach a made-up document, never a real "
               "customer's. A copy stays on this computer, outside git.")
    return None if up is None else (up.name, up.getvalue())


def _open_document(request_id: str, evidence: dict | None, key: str) -> None:
    """A button to open the proof behind a request, only if it is still the file that was attached."""
    if not evidence:
        st.caption("No supporting document attached.")
        return
    data = A.evidence_bytes(request_id, evidence)
    if data is None:
        st.error(f"{request_id}: the supporting document {evidence['name']} is missing or has changed since it was attached.")
        return
    st.download_button(f"Open supporting document: {evidence['name']}", data, evidence["name"],
                       "application/octet-stream", key=key)
    if evidence["name"].rpartition(".")[2] in ("png", "jpg", "jpeg"):
        st.image(data, width=420)


def waiting_note(f0: core.Loaded) -> None:
    """On the analyst's screen: what is still waiting, and what came back."""
    rs = A.requests()
    for r in rs:
        what = f"{r['id']} · {r.get('label') or A.KINDS[r['kind']]} · {r['file']}"
        if r["status"] == A.PENDING:
            st.caption(f"{what} · waiting for {A.ROLE_NAMES[A.decider(r['kind'])]}. Nothing changes until it is accepted.")
    back = [r for r in rs if r["status"] in (A.RETURNED, A.REJECTED) and A.same_file(r, f0)]
    if back:
        with st.expander(f"Returned or rejected ({len(back)})", expanded=back[-1]["status"] == A.RETURNED):
            for r in reversed(back):
                st.text(f"{r['id']} {r['status'].lower()} by {A.who(r['decided_by'])}: {r['comment']}")


def queue(f0: core.Loaded) -> None:
    """Requests this login decides. Accept, reject or (supervisor) return: nothing can be edited."""
    cur, _ = A.current(f0)
    mine = [r for r in A.requests() if r["status"] == A.PENDING and A.decider(r["kind"]) == role()]
    look.title(f"Waiting for your decision ({len(mine)})")
    if not mine:
        st.caption("Nothing is waiting for you.")
        return
    real = st.toggle("Show real values", value=False, key="dm_q_real")
    for r in mine:
        with st.container(border=True):
            what = f"{r['label']} ({len(r['changes'])} together)" if r.get("label") else A.KINDS[r["kind"]]
            st.markdown(f"**{r['id']} · {what}** · {r['file']}")
            st.caption(f"Proposed by {A.who(r['made_by'])} on {r['made_at'].replace('T', ' ')}")
            st.text(f"Reason: {r['reason']}")
            if r["kind"] != "continue":
                _open_document(r["id"], r.get("evidence"), f"dm_doc_{r['id']}")
            here = A.same_file(r, cur)
            if r["kind"] == "continue":
                rules = Q.load_rules().set_index("rule_id")["rule"].to_dict()
                st.dataframe(pd.DataFrame([{"Control": k, "What it checks": rules.get(k, ""), "Rows failing": v}
                                           for k, v in r["rules"].items()]), hide_index=True, width="stretch")
            else:
                st.dataframe(_change_table(f0, r["changes"], real), hide_index=True, width="stretch", height=200)
                if here:
                    key = "|".join([cur.sha, cur.sheet, str(cur.header_number), repr(sorted(cur.mapping.items())), cur.version, r["id"], r["made_at"]])
                    (n0, n1), h, stale = _effect(key, date.today().isoformat(), cur, r["changes"])
                    hubs = f" Hubs flagged: {h[0]} now, {h[1]} if accepted." if h else ""
                    st.caption(f"Effect: controls failing {n0} now, {n1} if accepted.{hubs}")
                    if stale:
                        st.warning("The file has moved on since this was proposed: it can only be rejected.")
                else:
                    st.warning(f"Load {r['file']} to check the old values. Until then it can only be rejected.")
            fix_kind = r["kind"] != "continue"
            comment = st.text_input("Comment (needed to reject or return)" if fix_kind else "Comment (needed to reject)",
                                    key=f"dm_c_{r['id']}")
            cols = st.columns(3 if fix_kind else 2)
            yes = cols[0].button("Accept", type="primary", width="stretch", key=f"dm_yes_{r['id']}")
            no = cols[1].button("Reject", width="stretch", key=f"dm_no_{r['id']}")
            back = fix_kind and cols[2].button("Return to analyst", width="stretch", key=f"dm_back_{r['id']}")
            if yes or no or back:
                try:
                    A.decide(user(), r["id"], yes, comment, copy=cur if here else None, send_back=bool(back))
                    _flash(f"{r['id']} {'accepted' if yes else 'returned' if back else 'rejected'}.")
                except A.Refused as e:
                    st.error(str(e))


def _submit(fn, *args) -> None:
    try:
        rid = fn(user(), *args)
    except A.Refused as e:
        st.error(str(e))
    else:
        st.session_state["dm_sent"] = st.session_state.get("dm_sent", 0) + 1     # empties the upload boxes
        many = isinstance(rid, list)
        to = "the second line" if fn is A.propose_continue else "the supervisor"
        _flash(f"{', '.join(rid) if many else rid} sent to {to}. Nothing changes until "
               f"{'they are' if many and len(rid) > 1 else 'it is'} accepted.")


def propose(f0: core.Loaded, results) -> None:
    """Corrections, as requests. results are the control results on the approved copy."""
    cur, _ = A.current(f0)
    look.note("Every correction is a request. An analyst proposes it, a first-line supervisor accepts or rejects it, "
              "and only then is it applied to a copy. Your file is never written to.")
    if role() != A.ANALYST:
        st.info("Sign in as an analyst to propose a correction.")
        return
    look.title("Correct one cell")
    real = st.toggle("Show real values", value=False, key="dm_p_real")
    loc = Q.locations(cur, results)
    loc = loc[loc["Column name"] != A.ROW]
    cells = {f"{r['Cell']} · {r['Control']} · {r['What is wrong']}": (int(r["_i"]), r["Column name"])
             for r in loc.to_dict("records")}
    pick = st.selectbox("Failing cell", list(cells) + ["Another cell"], key="dm_pick")
    if pick == "Another cell":
        a, b = st.columns(2)
        number = a.selectbox("Row (as Excel shows it)", [cur.row_no(i) for i in range(len(cur.df))], key="dm_row")
        column = b.selectbox("Column", list(cur.df.columns), key="dm_col")
        i = [cur.row_no(n) for n in range(len(cur.df))].index(number)
    else:
        i, column = cells[pick]
    old = core.text(cur.df[column].iloc[i])
    shown = old if real or column not in _hidden(cur) or not old else core.mask(old)
    st.text(f"Cell {cur.letter(column)}{cur.row_no(i)} · {column} · value now: {shown or '(blank)'}")
    after = st.text_input("New value (empty makes the cell blank)", key=f"dm_new_{i}_{column}")
    why = st.text_input("Reason and evidence", key="dm_why")
    proof = _attach(f"dm_file_{cur.sha[:8]}_{i}_{column}")
    if st.button("Send this correction for approval", type="primary", key="dm_send_cell"):
        _submit(A.propose_cell, cur, i, column, after, why, proof)

    look.title("Or send the standard fixes, grouped by kind")
    steps = [k for k, v in X.STEPS.items() if st.checkbox(v, value=True, key=f"step_{k}")]
    _, fixes = X.apply(cur, steps)
    st.caption(f"{len(fixes):,} changes. Blanks are never filled by these fixes and nothing is guessed.")
    if not fixes.empty:
        view = fixes.copy()
        view["Data row"] = view["Data row"].map(lambda n: cur.row_no(int(n) - 1))
        view = view.rename(columns={"Data row": "Row"})
        if not real:
            hide = view["Column"].isin(_hidden(cur))
            for c in ("Before", "After"):
                view.loc[hide, c] = view.loc[hide, c].map(core.mask)
        st.dataframe(view, hide_index=True, width="stretch", height=220)
    why_all = st.text_input("Reason for these fixes", key="dm_why_fix")
    proof_all = _attach(f"dm_file_fix_{cur.sha[:8]}")
    if st.button("Send these fixes for approval", disabled=fixes.empty, key="dm_send_fix"):
        _submit(A.propose_fixes, cur, fixes, why_all, proof_all)


def testing(f0: core.Loaded, applied: list) -> None:
    """The senior passes or fails a random sample of the changes the supervisor accepted."""
    look.title("Sample test of accepted changes")
    done = [e for e in A.read_log() if e.get("event") == "SAMPLE TESTED"]
    bad = [e for e in done if not e["data"]["passed"]]
    st.caption(f"{len(done)} changes tested so far, {len(bad)} failed. A test reports; it does not reverse a change.")
    a, b = st.columns([1, 2], vertical_alignment="bottom")
    size = a.number_input("Sample size", 1, 25, 5, key="dm_size")
    if b.button("Draw a random sample", key="dm_draw", disabled=not applied):
        st.session_state["dm_sample"] = A.sample(applied, int(size))
    done_keys = A.tested()
    left = [c for c in st.session_state.get("dm_sample", []) if (c["request"], c["cell"]) not in done_keys
            and any(x["request"] == c["request"] and x["cell"] == c["cell"] for x in applied)]
    if not left:
        return
    real = st.toggle("Show real values", value=False, key="dm_s_real")
    for c in left:
        key = f"{c['request']}_{c['cell']}".replace(" ", "")
        with st.container(border=True):
            hide = not real and c["column"] in _hidden(f0)
            old, new = (core.mask(c["before"]), core.mask(c["after"])) if hide else (c["before"], c["after"])
            st.markdown(f"**{c['request']} · cell {c['cell']}** · {c['column']}")
            st.text(f"Was: {old or '(blank)'}   Now: {new or '(blank)'}")
            st.text(f"Reason: {c['reason']}")
            _open_document(c["request"], c.get("evidence"), f"dm_sdoc_{key}")
            st.caption(f"Proposed by {A.who(c['made_by'])}, accepted by {A.who(c['decided_by'])}.")
            note = st.text_input("Finding (needed to fail it)", key=f"dm_n_{key}")
            x, y = st.columns(2)
            ok = x.button("Pass", width="stretch", key=f"dm_ok_{key}")
            no = y.button("Fail", width="stretch", key=f"dm_bad_{key}")
            if ok or no:
                try:
                    A.record_test(user(), c, ok, note)
                    _flash(f"{c['cell']} recorded.")
                except A.Refused as e:
                    st.error(str(e))


def record(f0: core.Loaded) -> None:
    """The approved copy, the decisions, and (senior) the full trace."""
    cur, applied = A.current(f0)
    bad = A.verify()
    look.title("Approval record")
    if bad:
        st.error(bad)
    else:
        st.caption("Record checked: no line has been changed or removed. Each line carries the hash of the one before.")
    rs = A.requests()
    if rs:
        st.dataframe(pd.DataFrame([{
            "Request": r["id"], "Type": r.get("label") or A.KINDS[r["kind"]], "File": r["file"], "Status": r["status"],
            "Cells": len(r.get("changes", [])), "Proposed by": A.who(r["made_by"]), "Proposed on": r["made_at"].replace("T", " "),
            "Decided by": A.who(r["decided_by"]) if r["decided_by"] else "", "Decided on": r["decided_at"].replace("T", " "),
            "Reason": r["reason"], "Supporting document": A.evidence_state(r["id"], r.get("evidence")),
            "Approver comment": r["comment"]} for r in rs]), hide_index=True, width="stretch")
        with_proof = {r["id"]: r for r in rs if r.get("evidence")}
        if with_proof and user():
            rid = st.selectbox("Open the document for request", list(with_proof), key="dm_doc_pick",
                               index=len(with_proof) - 1)
            _open_document(rid, with_proof[rid]["evidence"], f"dm_rdoc_{rid}")
    else:
        st.caption("No request yet.")
    base = I.stem(f0.name)
    if role() == A.SECOND and A.read_log():
        look.title("Full trace: every step and every changed cell")
        real = st.toggle("Show real values", value=False, key="dm_t_real")
        t = A.trace()
        if not real:
            hide = t["Column name"].isin(_hidden(f0))
            for c in ("Old value", "New value"):
                t.loc[hide, c] = t.loc[hide, c].map(core.mask)
        st.dataframe(t, hide_index=True, width="stretch", height=320)
        st.download_button("Download full trace (CSV, holds real values)", X.csv_bytes(A.trace()), f"{base}_trace.csv",
                           "text/csv", key="dm_trace")
    if applied:
        st.warning(A.summary(applied))
        out = cur.df.copy()
        marks = {}
        for c in applied:
            if c["column"] != A.ROW:
                marks.setdefault(c["i"], []).append(
                    f"{c['column']} changed ({c['request']}, approved by {c['decided_by']})")
        out["argus_modification"] = ["; ".join(marks.get(o, [])) for o in (cur.orig or range(len(cur.df)))]
        st.download_button("Download approved copy (CSV, holds real values)", X.csv_bytes(out), f"{base}_cleaned.csv",
                           "text/csv", key="dm_copy")


def summary_for_senior() -> None:
    """Is the control working: ageing, rejections, overrides by analyst, checks that keep failing."""
    s = A.control_summary(I.load())
    c = s["counts"]
    look.title("Summary for the second line")
    look.band([("Waiting", c["pending"], f"oldest {c['oldest']}"), ("Accepted", c["approved"], "requests"),
               ("Rejected", c["rejected"], f"and {c['returned']} returned"),
               ("Sample failed", c["failed"], f"of {c['tested']} tested")])
    for title, table, empty in (("Waiting, with age", s["pending"], "Nothing is waiting."),
                                ("Overrides and rejections by analyst", s["by_analyst"], "Nothing asked yet."),
                                ("Checks that keep failing", s["repeat"], "No check has repeated yet.")):
        st.markdown(f"**{title}**")
        if table.empty:
            st.caption(empty)
        else:
            st.dataframe(table, hide_index=True, width="stretch")


def approval_screen(f0: core.Loaded, controls: pd.DataFrame) -> None:
    """What the supervisor and the senior see in place of the analyst's screen."""
    cur, applied = A.current(f0)
    look.title("Approval screen · " + A.who(user()))
    look.note("You judge other people's work and never edit data. "
              + ("Accept, reject or return each correction." if role() == A.SUPERVISOR else
                 "Decide requests to go on with a high check failing, test a sample of accepted changes and watch the control."))
    queue(f0)
    if role() == A.SECOND:
        summary_for_senior()
        testing(f0, applied)
    with st.expander(f"The data check on {f0.name}" + (" (with accepted changes)" if applied else "")):
        st.dataframe(controls, hide_index=True, width="stretch")
    record(f0)
