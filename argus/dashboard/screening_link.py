"""Sidebar entry from the ARGUS dashboard to the Sanctions screening add-on (argus/screening).

Shown at the top of the sidebar, in its own box, so it is the first thing seen. The screening app is its own
Streamlit app on http://127.0.0.1:8768 (public UN, OFAC and UAPA lists against synthetic customers only).
ARGUS_Dashboard.bat starts it next to the dashboard; if it is not running, the box offers a Start button.
The dashboard sends no data to it: each button only opens one of its tabs in a new browser tab.
"""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import streamlit as st

SCR_DIR = Path(__file__).resolve().parents[1] / "screening"
APP_FILE, HOST, PORT = "screening_app.py", "127.0.0.1", 8768
URL = f"http://{HOST}:{PORT}"
TABS = [("🔎 Alert review", "review", "Clear or escalate each alert, with a reason. The answer key stays hidden."),
        ("🎚️ Threshold tuning", "tune", "Slide the threshold: false positives against missed true hits."),
        ("📋 Lists loaded", "lists", "UN, OFAC and UAPA lists with download date and fingerprint; screen one name."),
        ("📈 Results", "results", "Your decisions against the answer key; the review log to download."),
        ("ℹ️ How it works", "how", "Plain guide: lists, synthetic customers, matching, blocking, threshold, review.")]


def installed() -> bool:
    return (SCR_DIR / APP_FILE).exists()


def running(timeout: float = 0.3) -> bool:
    try:
        with socket.create_connection((HOST, PORT), timeout=timeout):
            return True
    except OSError:
        return False


def lists_date() -> str | None:
    try:
        src = json.loads((SCR_DIR / "data" / "sources.json").read_text(encoding="utf-8"))
        ok = [s["list"] for s in src.get("sources", []) if s.get("ok") and s.get("names")]
        return f"{src['snapshot_utc'][:10]} · " + ", ".join(dict.fromkeys(x.split("-")[0] for x in ok))
    except Exception:  # not built yet
        return None


def start(wait_s: float = 25.0) -> bool:
    """Start the screening server in a minimised 'ARGUS screening server' window."""
    if running():
        return True
    if not installed():
        return False
    args = f"-m streamlit run {APP_FILE} --server.port {PORT} --server.address {HOST} --server.headless true"
    if sys.platform == "win32":
        subprocess.Popen(f'start "ARGUS screening server" /min cmd /c ""{sys.executable}" {args}"', shell=True, cwd=str(SCR_DIR))
    else:
        subprocess.Popen([sys.executable, *args.split()], cwd=str(SCR_DIR),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + wait_s
    while time.time() < end:
        if running():
            return True
        time.sleep(0.5)
    return False


def render(sb) -> None:
    """Draw the Sanctions screening box at the top of the dashboard sidebar."""
    if not installed():
        return
    box = sb.container(border=True)
    box.markdown("#### 🛡️ Sanctions screening")
    box.caption("UN · OFAC · UAPA lists screened against synthetic customers")
    if running():
        for label, key, tip in TABS:
            box.link_button(f"{label} ↗", f"{URL}/?tab={key}", width="stretch", help=tip)
    else:
        if box.button("🛡️ Start Sanctions screening", width="stretch", key="scr_start", type="primary",
                      help="Starts the screening app (public lists, synthetic customers) in a minimised window."):
            with st.spinner("Starting Sanctions screening..."):
                ok = start()
            if not ok:
                box.warning("It did not start. Try argus\\screening\\ARGUS_Screening.bat.")
            else:
                st.rerun()
    d = lists_date()
    if (SCR_DIR / "data" / ".update.lock").exists():
        box.caption("Updating the lists in the background...")
    box.caption(f"Lists: {d}. They refresh when ARGUS starts if over 24 hours old." if d
                else "Lists not downloaded yet: press Update lists now on the Lists tab.")
