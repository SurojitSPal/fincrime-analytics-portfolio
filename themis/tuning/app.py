"""THEMIS approval screen (Streamlit). Runs on your own machine only:

    streamlit run tuning/app.py --server.address 127.0.0.1

Pick who you are and your role, read each item, then approve or reject with a
note. An approved rulebook change is applied by the TM Scenario Owner; the
version history has a one-step rollback. The queue and the register enforce
every rule; this screen cannot approve anything by itself. Synthetic data only.
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tuning import screen                    # noqa: E402
from tuning.run_themis import ROOT, open_stores   # noqa: E402

OUT = Path(st.query_params.get("out", str(ROOT / "reports" / "themis")))
st.set_page_config(page_title="THEMIS approvals", layout="wide")
st.title("THEMIS approvals (synthetic data)")
audit, queue, register = open_stores(OUT)

people = sorted(queue.roster.people)
me = st.sidebar.selectbox("I am", people)
role = st.sidebar.selectbox("Acting as", queue.roster.roles_of(me),
                            format_func=lambda r: screen.ROLE_NAMES.get(r, r))
state = register.state()
st.sidebar.markdown(f"Rulebook in force: **v{state['version']}** ({state['kind']})")
chain = audit.verify()
st.sidebar.markdown(f"Audit trail: {chain['entries']} entries, chain {'intact' if chain['ok'] else 'BROKEN'}")

tab1, tab2, tab3, tab4 = st.tabs(["Waiting for me", "Apply approved changes", "Rulebook history", "Memo and report"])

with tab1:
    items = screen.waiting_for(queue, me)
    if not items:
        st.info("Nothing waiting for you.")
    for it in items:
        with st.expander(f"{it['id']}  {it['title']}"):
            st.table({k: [v] for k, v in screen.summary(it)})
            if it["kind"] == "rulebook_change":
                st.markdown(it["payload"]["summary"])
                st.json(it["payload"]["spec"])
            else:
                st.json(it["payload"], expanded=False)
            if role not in it["open_roles"]:
                st.caption(f"This item needs {', '.join(screen.ROLE_NAMES.get(r, r) for r in it['open_roles'])} from you.")
                continue
            note = st.text_input("Note (required)", key=f"n{it['id']}")
            c1, c2 = st.columns(2)
            for col, dec in ((c1, "approve"), (c2, "reject")):
                if col.button(dec.capitalize(), key=f"{dec}{it['id']}", disabled=not note.strip()):
                    try:
                        queue.decide(it["id"], me, role, dec, note)
                        st.success(f"Recorded: {dec} by {me} as {screen.ROLE_NAMES.get(role, role)}.")
                    except Exception as exc:   # the queue's refusal is shown, never bypassed
                        st.error(str(exc))
                    st.rerun()

with tab2:
    ready = screen.ready_to_apply(queue, register)
    if not ready:
        st.info("No approved change waiting to be applied.")
    for it in ready:
        st.markdown(f"**{it['id']}** {it['title']}")
        if not it["current"]:
            st.warning(f"Drafted on v{it['payload']['base_version']}; the rulebook is now v{state['version']}. "
                       "Re-run the cycle so the change is re-validated.")
        elif st.button("Apply to the rulebook", key=f"ap{it['id']}", disabled=role != "tm_scenario_owner"):
            try:
                v = register.apply(queue, it["id"], me)
                st.success(f"Rulebook v{v} is now in force.")
            except Exception as exc:
                st.error(str(exc))
            st.rerun()

with tab3:
    st.dataframe(register.history(), width="stretch")
    reason = st.text_input("Reason for rollback")
    if st.button("Roll back the latest version", disabled=not reason.strip()):
        try:
            v = register.rollback(me, role, reason)
            st.success(f"v{v} restores the previous rulebook.")
        except Exception as exc:
            st.error(str(exc))
        st.rerun()

with tab4:
    for name in ("CHANGE_MEMO.md", "THEMIS_REPORT.md", "PERIOD_REPORT.md"):
        f = OUT / name
        if f.exists():
            with st.expander(name):
                st.markdown(f.read_text())
