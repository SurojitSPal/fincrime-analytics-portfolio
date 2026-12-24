"""Sidebar entry from the ARGUS dashboard to the TM alerts demo (argus/tm_alerts).

The TM alerts demo is its own Streamlit app on http://127.0.0.1:8772 (fictional bank only): alert engine,
mock case manager, TM analytics dashboard and MIS report. The dashboard sends it no data: the one button
only starts it (if needed) and opens it in a new browser tab.
"""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

import streamlit as st

TM_DIR = Path(__file__).resolve().parents[1] / "tm_alerts"
APP_FILE, HOST, PORT = "tm_app.py", "127.0.0.1", 8772
URL = f"http://{HOST}:{PORT}"


def installed() -> bool:
    return (TM_DIR / APP_FILE).exists()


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
        subprocess.Popen(f'start "ARGUS TM alerts server" /min cmd /c ""{sys.executable}" {args}"', shell=True, cwd=str(TM_DIR))
    else:
        subprocess.Popen([sys.executable, *args.split()], cwd=str(TM_DIR),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + wait_s
    while time.time() < end:
        if running():
            return True
        time.sleep(0.5)
    return False


def render(sb) -> None:
    """One card in the dashboard sidebar. The TM alerts pages live in their own app."""
    if not installed():
        return
    box = sb.container(border=True)
    box.markdown("#### 📈 TM alerts (demo)")
    box.caption("Alert engine, mock case manager, TM analytics dashboard and MIS. Fictional bank.")
    if running():
        box.link_button("Open TM alerts ↗", URL, width="stretch", type="primary",
                        help="Opens the TM alerts app in a new tab. The dashboard sends it no data.")
    elif box.button("Start TM alerts", width="stretch", key="tm_start", type="primary",
                    help="Starts the TM alerts app (fictional data only) in a minimised window."):
        with st.spinner("Starting TM alerts..."):
            ok = start()
        if not ok:
            box.warning("It did not start. Try argus\\tm_alerts\\ARGUS_TM_Alerts.bat.")
        else:
            st.rerun()
