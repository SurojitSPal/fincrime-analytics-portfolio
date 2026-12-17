"""Sidebar entry from the ARGUS dashboard to the Scenario lab (argus/scenario_lab).

The lab is its own Streamlit app on http://127.0.0.1:8766 (synthetic data only).
ARGUS_Dashboard.bat starts it next to the dashboard; if it is not running, the
sidebar offers a button that starts it the same way. The Review desk (review_desk_app.py,
http://127.0.0.1:8767) is handled the same way, with one direct link per tab. The dashboard never sends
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


# ------------------------------------------------------------------ Review desk (Dec 2026 upgrades)
DESK_FILE, DESK_PORT = "review_desk_app.py", 8767
DESK_URL = f"http://{HOST}:{DESK_PORT}"
DESK_TABS = [("🔎 Alert review", "review", "Mark alerts true or false positive; precision and reasons per rule."),
             ("📉 Below-the-line testing", "btl", "Lower one threshold at a time; extra alerts and real hits."),
             ("📝 STR drafter", "str", "Draft the narrative from a true positive; sign-off in AEGIS, never filed."),
             ("🗂 Tuning memos", "memo", "One page of evidence per threshold change, with AEGIS sign-offs; document only."),
             ("✅ QC sample", "qc", "Four-eyes check: a second reviewer scores a random sample of closed alerts; pass rates by "
                                  "investigator and scenario."),
             ("ℹ️ How it works", "how", "Plain guide to every Review desk tab: what it does and how its numbers are worked out.")]


def desk_installed() -> bool:
    return (LAB_DIR / DESK_FILE).exists()


def desk_running(timeout: float = 0.3) -> bool:
    try:
        with socket.create_connection((HOST, DESK_PORT), timeout=timeout):
            return True
    except OSError:
        return False


def start_desk(wait_s: float = 25.0) -> bool:
    """Start the Review desk server in a minimised 'ARGUS review desk server' window."""
    if desk_running():
        return True
    if not desk_installed():
        return False
    args = f'-m streamlit run {DESK_FILE} --server.port {DESK_PORT} --server.address {HOST} --server.headless true'
    if sys.platform == "win32":
        subprocess.Popen(f'start "ARGUS review desk server" /min cmd /c ""{sys.executable}" {args}"', shell=True, cwd=str(LAB_DIR))
    else:
        subprocess.Popen([sys.executable, *args.split()], cwd=str(LAB_DIR),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + wait_s
    while time.time() < end:
        if desk_running():
            return True
        time.sleep(0.5)
    return False


def render_desk(sb) -> None:
    """Direct links to each tab of the Review desk (its own app, synthetic data only)."""
    if not desk_installed():
        return
    sb.markdown("**Review desk**")
    if desk_running():
        for label, key, tip in DESK_TABS:
            sb.link_button(f"{label} ↗", f"{DESK_URL}/?tab={key}", width="stretch", help=tip)
        sb.caption("Each opens in a new tab, on fictional data.")
    else:
        if sb.button("🔎 Start Review desk", width="stretch", key="desk_start",
                     help="Starts the Review desk server (synthetic data only) in a minimised window."):
            with st.spinner("Starting the Review desk..."):
                ok = start_desk()
            if not ok:
                sb.warning("The Review desk did not start. Try argus\\scenario_lab\\ARGUS_Review_Desk.bat.")
            else:
                st.rerun()
        sb.caption("Alert review, below-the-line testing, STR drafter, tuning memos, QC sample and a how-it-works guide. Start it here, then open a tab.")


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
    render_desk(sb)
