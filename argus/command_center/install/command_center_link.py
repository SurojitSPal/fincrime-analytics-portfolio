"""Sidebar entry from the ARGUS dashboard to the Command Center (argus/command_center).

The Command Center is its own Streamlit app on http://127.0.0.1:8773 (synthetic data only): the front page
with KPI tiles, the India heatmap and one screen per theme. The dashboard sends it no data: the button
only starts it (if needed) and opens it in a new browser tab.
"""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

import streamlit as st

CC_DIR = Path(__file__).resolve().parents[1] / "command_center"
APP_FILE, HOST, PORT = "cc_app.py", "127.0.0.1", 8773
URL = f"http://{HOST}:{PORT}"


def installed() -> bool:
    return (CC_DIR / APP_FILE).exists()


def running(timeout: float = 0.3) -> bool:
    try:
        with socket.create_connection((HOST, PORT), timeout=timeout):
            return True
    except OSError:
        return False


def start(wait_s: float = 40.0) -> bool:
    if running():
        return True
    if not installed():
        return False
    args = f"-m streamlit run {APP_FILE} --server.port {PORT} --server.address {HOST} --server.headless true"
    if sys.platform == "win32":
        subprocess.Popen(f'start "ARGUS command center server" /min cmd /c ""{sys.executable}" {args}"', shell=True, cwd=str(CC_DIR))
    else:
        subprocess.Popen([sys.executable, *args.split()], cwd=str(CC_DIR),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + wait_s
    while time.time() < end:
        if running():
            return True
        time.sleep(0.5)
    return False


def render(sb) -> None:
    """One card at the top of the dashboard sidebar."""
    if not installed():
        return
    box = sb.container(border=True)
    box.markdown("#### 🛰️ Command Center")
    box.caption("Front page: KPI tiles, India heatmap and one screen per theme. Synthetic data.")
    if running():
        box.link_button("Open Command Center ↗", URL, width="stretch", type="primary",
                        help="Opens the Command Center in a new tab. The dashboard sends it no data.")
    elif box.button("Start Command Center", width="stretch", key="cc_start", type="primary",
                    help="Starts the Command Center (synthetic data only) in a minimised window."):
        with st.spinner("Starting the Command Center..."):
            ok = start()
        if not ok:
            box.warning("It did not start. Try argus\\command_center\\ARGUS_Command_Center.bat.")
        else:
            st.rerun()
