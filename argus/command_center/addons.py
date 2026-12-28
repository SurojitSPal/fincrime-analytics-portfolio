"""The Argus add-ons the Command Center links to: where each lives, its port, and whether it is running.

Every path is worked out from this file's own place in the repo (argus/command_center/), so the folder
works the same on any laptop. The Command Center sends no data to an add-on: a link only opens it.
"""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent          # argus/command_center
REPO = HERE.parents[1]                          # repo root (the folder that holds argus/)
HOST = "127.0.0.1"
CC_PORT = 8773


@dataclass(frozen=True)
class AddOn:
    key: str
    name: str
    emoji: str
    folder: str          # relative to the repo root
    app: str             # file inside that folder
    port: int
    desc: str
    startable: bool = True    # False: started from the Hub or its own launcher (needs extra setup)

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.port}"

    @property
    def path(self) -> Path:
        return REPO / self.folder / self.app

    def installed(self) -> bool:
        return self.path.exists()


ADDONS = [
    AddOn("dashboard", "Argus dashboard", "🛰️", "argus/dashboard", "app.py", 8765,
          "Load complaints, see the mule-hub picture, open any account's profile."),
    AddOn("tm", "TM alerts", "📈", "argus/tm_alerts", "tm_app.py", 8772,
          "Alert engine, mock case manager, TM analytics and MIS on a fictional bank."),
    AddOn("lab", "Scenario lab", "🧪", "argus/scenario_lab", "lab_app.py", 8766,
          "Tests alert rules on a fictional bank where every right answer is known."),
    AddOn("desk", "Review desk", "🗂️", "argus/scenario_lab", "review_desk_app.py", 8767,
          "Decide alerts, test below the line, draft STR narratives, second-person check."),
    AddOn("screening", "Sanctions screening", "🛡️", "argus/screening", "screening_app.py", 8768,
          "Synthetic customers screened against the public UN, OFAC and UAPA lists."),
    AddOn("agent", "ARGUS Agent (triage)", "🤖", "argus/triage_agent", "triage_app.py", 8769,
          "Reads each new complaint and proposes freeze, watch or close. You decide."),
    AddOn("lea", "LEA requests desk", "🚔", "argus/lea_desk", "lea_app.py", 8774,
          "Police and cyber cell mails into freeze, lien and unfreeze actions, maker-checker. Fictional."),
    AddOn("hub", "ARGUS Hub", "🧭", "argus/hub", "hub_app.py", 8760,
          "One screen to start, open and stop every Argus part, THEMIS and AEGIS included."),
    AddOn("themis", "THEMIS tuning", "⚖️", "themis", "tuning/app.py", 8770,
          "Threshold tuning sign-offs, rulebook history and the change memo.", startable=False),
    AddOn("aegis", "AEGIS approvals", "✅", ".", "aegis/approval_screen.py", 8771,
          "Sign-off and record layer: drafts and rule changes wait for named people.", startable=False),
]
BY_KEY = {a.key: a for a in ADDONS}


def running(port: int, timeout: float = 0.15) -> bool:
    try:
        with socket.create_connection((HOST, port), timeout=timeout):
            return True
    except OSError:
        return False


def status() -> dict[str, bool]:
    return {a.key: running(a.port) for a in ADDONS}


def start(key: str, wait_s: float = 30.0) -> bool:
    """Start one add-on in a minimised window (same way the dashboard's own sidebar cards do)."""
    a = BY_KEY[key]
    if running(a.port):
        return True
    if not a.startable or not a.installed():
        return False
    cwd = a.path.parent
    args = f"-m streamlit run {a.path.name} --server.port {a.port} --server.address {HOST} --server.headless true"
    if sys.platform == "win32":
        subprocess.Popen(f'start "ARGUS {a.name} server" /min cmd /c ""{sys.executable}" {args}"', shell=True, cwd=str(cwd))
    else:
        subprocess.Popen([sys.executable, *args.split()], cwd=str(cwd), stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + wait_s
    while time.time() < end:
        if running(a.port):
            return True
        time.sleep(0.5)
    return False
