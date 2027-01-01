"""Command Center page inside the ARGUS dashboard (the first page tab once a file is loaded).

Draws argus/command_center/cc_file.py from the file the dashboard has already read and scored, with the
dashboard's filters applied. Nothing is saved or sent: it only reads the objects the dashboard built.
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

CC_DIR = Path(__file__).resolve().parents[1] / "command_center"
LABEL = "🛰️ Command Center"


def installed() -> bool:
    return (CC_DIR / "cc_file.py").exists()


def render(ds, scores, alias, view, show_ids: bool = False, source: str = "", cuts: tuple | None = None) -> None:
    if not installed():
        st.info("The Command Center add-on is not in argus/command_center.")
        return
    if str(CC_DIR) not in sys.path:
        sys.path.insert(0, str(CC_DIR))
    import addons as A
    import cc_file
    import cc_theme as T
    from ui import StUI
    st.markdown(T.PANEL_CSS, unsafe_allow_html=True)
    fd = cc_file.build(ds, scores, alias, view, show_ids=show_ids, cuts=cuts)
    cc_file.overview(StUI(st), fd, A.status(), source=source)
