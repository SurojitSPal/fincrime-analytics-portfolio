"""ARGUS data management pane: five sub-tabs on a file you upload.

Quality, Lineage, Dictionary, Fix and approve, Issue log, with an approval screen for the supervisor and senior.
It never changes your file and never changes the Argus
score. Run by ARGUS_Data_Management.bat or from the dashboard row, at http://127.0.0.1:8781.
"""
from __future__ import annotations

import streamlit as st

import approval as A
import approval_ui as U
import core
import look
import pane
import quality as Q

st.set_page_config(page_title="ARGUS data management", page_icon="🗂️", layout="wide")
look.apply()
look.header("🗂️ ARGUS · Data management",
            "Quality, lineage, dictionary, fixes and issues for the file behind the mule score. Your file is never changed.")

MESSY = core.SAMPLE / "ARGUS_demo_09_messy.csv"


@st.cache_data(show_spinner="Reading the file...")
def read(name: str, data: bytes):
    return core.load(name, data)


left, right = st.columns([3, 1], vertical_alignment="bottom")
up = left.file_uploader("Load an Excel or CSV file (it stays on this computer)", type=["csv", "xlsx", "xlsm", "xls"])
if right.button("Use the messy demo sheet", width="stretch", type="primary"):
    st.session_state["demo"] = True
if up is not None:
    st.session_state["demo"] = False

f = None
try:
    if up is not None:
        f = read(up.name, up.getvalue())
    elif st.session_state.get("demo"):
        f = read(MESSY.name, MESSY.read_bytes())
except Exception as exc:  # unreadable file
    st.error(f"Could not read this file: {exc}")

if f is None:
    look.note("Load a file, or press the demo button. Real case data only on an approved machine; "
              "this repository holds made-up data only.")
    look.footer()
    st.stop()

U.sign_in()
if U.role() in (A.SUPERVISOR, A.SECOND):
    U.approval_screen(f, Q.control_table(pane.checks(A.current(f)[0])))
else:
    U.waiting_note(f)
    pane.render(f)
look.footer()
