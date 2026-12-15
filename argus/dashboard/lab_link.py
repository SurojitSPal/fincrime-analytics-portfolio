"""Sidebar entry from the ARGUS dashboard to the Scenario lab (argus/scenario_lab).

The lab is its own Streamlit app on http://127.0.0.1:8766 (synthetic data only).
ARGUS_Dashboard.bat starts it next to the dashboard; if it is not running, the
sidebar offers a button that starts it the same way. The dashboard never sends
any data to the lab: the link only opens the lab in a new tab.
"""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

import streamlit as st

LAB_DIR = Path(__file__).resolve().parents[1] / "scenario_lab"
HOST, PORT = "127.0.0.1", 8766
URL = f"http://{HOST}:{PORT}"


def lab_installed() -> bool:
    return (LAB_DIR / "lab_app.py").exists()


def lab_running(timeout: float = 0.3) -> bool:
    try:
        with socket.create_connection((HOST, PORT), timeout=timeout):
            return True
    except OSError:
        return False


def start_lab(wait_s: float = 25.0) -> bool:
    """Start the lab server in a minimised 'ARGUS lab server' window (same as its own launcher)."""
    if lab_running():
        return True
    if not lab_installed():
        return False
    args = f'-m streamlit run lab_app.py --server.port {PORT} --server.address {HOST} --server.headless true'
    if sys.platform == "win32":
        subprocess.Popen(f'start "ARGUS lab server" /min cmd /c ""{sys.executable}" {args}"', shell=True, cwd=str(LAB_DIR))
    else:
        subprocess.Popen([sys.executable, *args.split()], cwd=str(LAB_DIR),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + wait_s
    while time.time() < end:
        if lab_running():
            return True
        time.sleep(0.5)
    return False


def render(sb) -> None:
    """Draw the Scenario lab entry in the dashboard sidebar."""
    if not lab_installed():
        return
    if lab_running():
        sb.link_button("🧪 Open Scenario lab ↗", URL, width="stretch")
        sb.caption("Opens in a new tab. Test scenario rules on fictional data with a known answer key.")
    else:
        if sb.button("🧪 Start Scenario lab", width="stretch", key="lab_start",
                     help="Starts the Scenario lab server (synthetic data only) in a minimised window."):
            with st.spinner("Starting the Scenario lab..."):
                ok = start_lab()
            if not ok:
                sb.warning("The Scenario lab did not start. Try argus\\scenario_lab\\ARGUS_Scenario_Lab.bat.")
            else:
                st.rerun()
        sb.caption("Scenario lab is not running. Start it here, then open it.")
