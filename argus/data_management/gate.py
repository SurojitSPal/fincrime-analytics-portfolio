"""The flow in the dashboard: load a file, then 1 Data check, 2 Data management, 3 the dashboard details.

The dashboard calls run() after it has read the file and matched the columns, before it shows any detail. run() stops
the page until the user may move on. It never changes the file or the score.

A file is never locked out for good. With a high control failing, going on needs the second line to accept the
analyst's reason. With only medium or low failing, the analyst's reason is logged. Corrections need the supervisor.
The rules are in approval.py.
"""
from __future__ import annotations

import html

import streamlit as st

import approval as A
import approval_ui as U
import core
import issues as I
import look
import pane
import popup
import quality as Q

STATE_KEY = "dg_gate"
STEPS = ["1 · Data check", "2 · Data management", "3 · Dashboard details"]


@st.cache_data(show_spinner="Reading the file for the data check...")
def _load(name: str, data: bytes, sheet, header_row, mapping: dict):
    return core.load(name, data, sheet, header_row, mapping)


def _state(key: str) -> dict:
    s = st.session_state.get(STATE_KEY)
    if not s or s["key"] != key:      # a new file, sheet, header row or matching starts again at the check
        s = {"key": key, "stage": 1}
        st.session_state[STATE_KEY] = s
    return s


def _go(s: dict, stage: int) -> None:
    # used as a button callback, not with st.rerun: Streamlit 1.51's test tool keeps the old widgets after a rerun
    s["stage"] = stage


def _stepper(stage: int) -> None:
    boxes = "".join(
        f'<div class="ss-i" style="--c:{"#22C7FF" if n == stage else "#3A4C86"};height:auto;min-height:44px">'
        f'<div class="ss-l" style="color:{"#FFFFFF" if n == stage else "#9FB1DD"}">{html.escape(t)}</div></div>'
        for n, t in enumerate(STEPS, 1))
    st.markdown(f'<div class="ss" style="grid-template-columns:repeat(3,minmax(0,1fr))">{boxes}</div>', unsafe_allow_html=True)


def _reason_box() -> str:
    """The reason for going on, with how far it is towards the minimum length."""
    reason = st.text_area("Reason for going on", key="dg_reason")
    n = len(A.tidy(reason))
    count = (f"{n} characters: the minimum of {A.MIN_GO_ON} is met." if n >= A.MIN_GO_ON
             else f"{n} of {A.MIN_GO_ON} characters: {A.MIN_GO_ON - n} more needed.")
    st.caption(f"{count} Extra spaces are not counted. The count updates when you click outside the box.")
    return reason


def run(name: str, data: bytes, sheet=None, header_row=None, mapping: dict | None = None, on_hold=None):
    """Returns (loaded file, approved copy, applied changes) once the user is at step 3. Otherwise draws step 1 or 2
    and stops the page."""
    original = _load(name, data, sheet, header_row, mapping or {})
    s = _state(pane.key_of(original))
    f, applied = A.current(original)
    results = pane.checks(f)
    failed = [r for r in results if r.verdict == "FAIL"]
    tested = [r for r in results if r.tests]
    high, low = A.high(results), A.lower(results)
    ok = A.cover(f, results) if high else None
    note = A.noted(f, results) if low else None
    allowed = (not high or ok) and (not low or note)
    if s["stage"] == 3 and not allowed:
        s["stage"] = 2

    if s["stage"] == 3:
        a, b = st.columns([5, 1], vertical_alignment="center")
        text = f"Data check: {len(tested) - len(failed)} of {len(tested)} controls passed."
        if high:
            text += (f" {len(high)} high failure{'s' if len(high) != 1 else ''} open: going on approved by "
                     f"{A.who(ok['decided_by'])}. Reason: {ok['reason']}")
        if low:
            text += f" {len(low)} medium or low open, reason logged by {A.who(note['made_by'])}: {note['reason']}"
        (a.warning if failed else a.info)(text)
        if applied:
            st.warning(A.summary(applied))
        b.button("Back to data check", width="stretch", key="dg_back", on_click=_go, args=(s, 1))
        return original, f, applied

    if on_hold:
        on_hold()
    look.apply()
    if U.role() in (A.SUPERVISOR, A.SECOND):          # the approval screen: no editing, no data entry
        U.sign_in()
        U.approval_screen(original, Q.control_table(results))
        look.footer()
        st.stop()
    _stepper(s["stage"])
    U.sign_in()
    U.waiting_note(original)
    if applied:
        st.warning(A.summary(applied))
    if s["stage"] == 1:
        st.markdown(popup.band_html(results), unsafe_allow_html=True)
        pane.controls_and_cells(f, results, "dg", original, applied)
        st.button("Continue to data management →", type="primary", width="stretch", key="dg_to_2", on_click=_go, args=(s, 2))
    else:
        pane.render(original)
        look.title("Go on to the dashboard details")
        ids = lambda rs: ", ".join(r.rule_id for r in rs)
        last = next((r for r in reversed(A.requests()) if r["kind"] == "continue" and A.same_file(r, f)), None)
        if last and last["status"] == A.REJECTED and high and not ok:
            st.error(f"{last['id']} was rejected by {A.who(last['decided_by'])}: {last['comment']}")
        if high and ok:
            st.success(f"{ok['id']}: {A.who(ok['decided_by'])} approved going on with {ids(high)} open.")
        elif high:
            st.caption(f"Open high failures: {ids(high)}. The dashboard opens once they are corrected, or the second line "
                       "accepts a reason for going on." + (f" The reason also covers {ids(low)}." if low else ""))
            if U.role() == A.ANALYST:
                reason = _reason_box()
                if st.button("Send this reason to the second line", key="dg_ask"):
                    U._submit(A.propose_continue, f, results, reason)
            else:
                st.info("Sign in as an analyst to ask for approval.")
        elif low and not note:
            st.caption(f"Open medium or low failures: {ids(low)}. No approval is needed; write why it is acceptable to go "
                       "on and it is logged under your name.")
            if U.role() == A.ANALYST:
                reason = _reason_box()
                if st.button("Log this reason", key="dg_log"):
                    try:
                        A.log_reason(U.user(), f, results, reason)
                        U._flash("Reason logged.")
                    except A.Refused as e:
                        st.error(str(e))
            else:
                st.info("Sign in as an analyst to log the reason.")
        elif low:
            st.success(f"Reason logged for {ids(low)} by {A.who(note['made_by'])}.")
        else:
            st.caption("No control is failing.")
        def finish() -> None:
            if failed:
                text = (f"{ok['reason']} [{ok['id']}: proposed by {ok['made_by']}, approved by {ok['decided_by']}]" if high
                        else f"{note['reason']} [logged by {note['made_by']}]")
                I.record_continue(f, results, text)
            _go(s, 3)

        a, b = st.columns([1, 3])
        a.button("← Back to data check", width="stretch", key="dg_to_1", on_click=_go, args=(s, 1))
        b.button("Continue to dashboard details →", type="primary", width="stretch", key="dg_to_3", disabled=not allowed,
                 on_click=finish)
    look.footer()
    st.stop()
