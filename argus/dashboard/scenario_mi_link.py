"""Sidebar card from the ARGUS dashboard to the Scenario MI pane (argus/scenario_merge).

The Scenario MI is its own Streamlit app on http://127.0.0.1:8779 (synthetic data only): monthly performance of
the merged TM scenarios, the merge register and the merged scenario list. The dashboard sends it no data:
the one button only starts it (if needed) and opens it in a new browser tab.
"""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

import streamlit as st

SM_DIR = Path(__file__).resolve().parents[1] / "scenario_merge"
APP_FILE, HOST, PORT = "mi_app.py", "127.0.0.1", 8779
URL = f"http://{HOST}:{PORT}"


def installed() -> bool:
    return (SM_DIR / APP_FILE).exists()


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
        subprocess.Popen(f'start "ARGUS Scenario MI server" /min cmd /c ""{sys.executable}" {args}"', shell=True, cwd=str(SM_DIR))
    else:
        subprocess.Popen([sys.executable, *args.split()], cwd=str(SM_DIR),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + wait_s
    while time.time() < end:
        if running():
            return True
        time.sleep(0.5)
    return False


def render(target) -> None:
    """One slim row with a Start or Open button. Works in the main area (under the add-on strip) or the sidebar."""
    if not installed():
        return
    box = target.container(border=True)
    left, right = box.columns([4, 1], vertical_alignment="center")
    left.markdown("📊 **Scenario MI (monthly)** · the merged TM scenario library: monthly alerts, true and false "
                  "positives, planted-mule hit rate. Synthetic data.")
    if running():
        right.link_button("Open Scenario MI ↗", URL, width="stretch", type="primary",
                          help="Opens the Scenario MI in a new tab. The dashboard sends it no data.")
    elif right.button("Start Scenario MI", width="stretch", key="sm_start", type="primary",
                      help="Starts the Scenario MI app (synthetic data only) in a minimised window."):
        with st.spinner("Starting Scenario MI..."):
            ok = start()
        if not ok:
            box.warning("It did not start. Try argus\\scenario_merge\\ARGUS_Scenario_MI.bat.")
        else:
            st.rerun()
