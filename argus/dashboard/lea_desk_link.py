"""Sidebar entry from the ARGUS dashboard to the LEA requests desk (argus/lea_desk).

The desk is its own Streamlit app on http://127.0.0.1:8774 (fictional mails only): police and cyber cell request mails turned
into a maker-checker queue of freeze, lien, unmark lien and unfreeze actions. The dashboard sends it no data: the one button
only starts it (if needed) and opens it in a new browser tab.
"""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

import streamlit as st

LEA_DIR = Path(__file__).resolve().parents[1] / "lea_desk"
APP_FILE, HOST, PORT = "lea_app.py", "127.0.0.1", 8774
URL = f"http://{HOST}:{PORT}"


def installed() -> bool:
    return (LEA_DIR / APP_FILE).exists()


def running(timeout: float = 0.3) -> bool:
    try:
        with socket.create_connection((HOST, PORT), timeout=timeout):
            return True
    except OSError:
        return False


def start(wait_s: float = 30.0) -> bool:
    if running():
        return True
    if not installed():
        return False
    args = f"-m streamlit run {APP_FILE} --server.port {PORT} --server.address {HOST} --server.headless true"
    if sys.platform == "win32":
        subprocess.Popen(f'start "ARGUS LEA desk server" /min cmd /c ""{sys.executable}" {args}"', shell=True, cwd=str(LEA_DIR))
    else:
        subprocess.Popen([sys.executable, *args.split()], cwd=str(LEA_DIR),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + wait_s
    while time.time() < end:
        if running():
            return True
        time.sleep(0.5)
    return False


def render(sb) -> None:
    """One card in the dashboard sidebar. The desk lives in its own app."""
    if not installed():
        return
    box = sb.container(border=True)
    box.markdown("#### 🚔 LEA requests desk (demo)")
    box.caption("Police and cyber cell mails into freeze, lien, unmark lien and unfreeze actions, maker-checker. Fictional mails.")
    if running():
        box.link_button("Open LEA desk ↗", URL, width="stretch", type="primary",
                        help="Opens the LEA requests desk in a new tab. The dashboard sends it no data.")
    elif box.button("Start LEA desk", width="stretch", key="lea_start", type="primary",
                    help="Starts the LEA requests desk (fictional mails only) in a minimised window."):
        with st.spinner("Starting the LEA requests desk..."):
            ok = start()
        if not ok:
            box.warning("It did not start. Try argus\\lea_desk\\ARGUS_LEA_Desk.bat.")
        else:
            st.rerun()
