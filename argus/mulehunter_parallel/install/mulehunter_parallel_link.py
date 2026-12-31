"""Dashboard row for the MuleHunter parallel run pane (argus/mulehunter_parallel).

The pane is its own Streamlit app on http://127.0.0.1:8780 (synthetic data only): Argus's hub score beside a
MuleHunter-style score (simulated), the agreement matrix, the disagreement queue and monthly MI. The dashboard sends
it no data: the one button only starts it (if needed) and opens it in a new browser tab.
"""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

import streamlit as st

MHP_DIR = Path(__file__).resolve().parents[1] / "mulehunter_parallel"
APP_FILE, HOST, PORT = "mh_app.py", "127.0.0.1", 8780
URL = f"http://{HOST}:{PORT}"


def installed() -> bool:
    return (MHP_DIR / APP_FILE).exists()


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
        subprocess.Popen(f'start "ARGUS MuleHunter parallel server" /min cmd /c ""{sys.executable}" {args}"', shell=True,
                         cwd=str(MHP_DIR))
    else:
        subprocess.Popen([sys.executable, *args.split()], cwd=str(MHP_DIR),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + wait_s
    while time.time() < end:
        if running():
            return True
        time.sleep(0.5)
    return False


def render(target) -> None:
    """One slim row with a Start or Open button, under the add-on strip at the top of the dashboard."""
    if not installed():
        return
    box = target.container(border=True)
    left, right = box.columns([4, 1], vertical_alignment="center")
    left.markdown("🧭 **MuleHunter parallel run (simulated)** · Argus beside a MuleHunter-style score: agreement "
                  "matrix, disagreement queue, monthly MI. Simulated score, synthetic data.")
    if running():
        right.link_button("Open parallel run ↗", URL, width="stretch", type="primary",
                          help="Opens the pane in a new tab. The dashboard sends it no data.")
    elif right.button("Start parallel run", width="stretch", key="mhp_start", type="primary",
                      help="Starts the MuleHunter parallel run pane (synthetic data only) in a minimised window."):
        with st.spinner("Starting the parallel run pane..."):
            ok = start()
        if not ok:
            box.warning("It did not start. Try argus\\mulehunter_parallel\\ARGUS_MuleHunter_Parallel.bat.")
        else:
            st.rerun()
