"""Add-on strip button from the ARGUS dashboard to the ARGUS Hub (argus/hub).

The Hub is its own app on http://127.0.0.1:8760: one screen to start, open and stop every Argus part.
The dashboard sends it no data: the button only starts the Hub (if needed) and opens it in a new browser tab.
"""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parents[1] / "hub"
APP_FILE, HOST, PORT = "hub_app.py", "127.0.0.1", 8760
URL = f"http://{HOST}:{PORT}"


def installed() -> bool:
    return (HUB_DIR / APP_FILE).exists()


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
        subprocess.Popen(f'start "ARGUS Hub server" /min cmd /c ""{sys.executable}" {args}"', shell=True, cwd=str(HUB_DIR))
    else:
        subprocess.Popen([sys.executable, *args.split()], cwd=str(HUB_DIR),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + wait_s
    while time.time() < end:
        if running():
            return True
        time.sleep(0.5)
    return False
