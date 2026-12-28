"""Every Argus part the ARGUS Hub can open: where it lives, how it starts and which local address it uses.

All paths are worked out from this file's own place (argus/hub/), so the folder works the same on any laptop.
Everything runs on this computer only (127.0.0.1). The Hub sends no data to any part: it only starts, opens or stops it.

Kinds
  web   a local screen (Streamlit) on a fixed port; the Hub starts it when you press Start and opens it in a new tab
  cmd   a command that runs, prints a result and stops (THEMIS cycle, ATLAS checks, AEGIS self-check)
  file  a file Windows opens in its own program (Power BI report, Excel workbook)
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent          # argus/hub
REPO = HERE.parents[1]                          # repo root (the folder that holds argus/, themis/, aegis/)
HOST = "127.0.0.1"
HUB_PORT = 8760

GROUPS = [
    ("investigate", "1 · Investigate", "Find the leads: complaints, mule hubs, screening hits, police requests."),
    ("decide", "2 · Decide and check", "Work alerts, test rules on a known answer key, second-person check."),
    ("signoff", "3 · Sign off and tune", "Named people approve; rules are tuned; the data behind them is checked."),
    ("report", "4 · Report and prepare", "Management report, and tidying a messy file before it goes in."),
]


@dataclass(frozen=True)
class Part:
    key: str
    name: str
    emoji: str
    group: str
    purpose: str
    kind: str                                    # web | cmd | file
    folder: str                                  # relative to REPO, forward slashes ("." = repo root)
    target: str                                  # web: Streamlit file; cmd: a file that proves it is installed; file: file to open
    port: int = 0
    app_args: tuple[str, ...] = ()               # web: arguments for the app itself (after "--")
    commands: tuple[tuple[str, tuple[str, ...]], ...] = ()   # cmd: (button label, arguments for "python -m")
    needs_db: bool = False                       # needs the local PostgreSQL database (THEMIS, ATLAS)
    guide: str = ""                              # the part's own guide, relative to REPO
    sop: str = ""                                # the Argus SOP section that explains it
    note: str = ""                               # shown when the part is not installed

    @property
    def cwd(self) -> Path:
        return (REPO / self.folder).resolve()

    @property
    def path(self) -> Path:
        return self.cwd / self.target

    def installed(self) -> bool:
        return self.path.exists()

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.port}" if self.port else ""


PARTS: list[Part] = [
    # 1 · Investigate
    Part("dashboard", "Argus dashboard", "🛰️", "investigate",
         "Load complaints, see the mule-hub picture, open any account's profile.",
         "web", "argus/dashboard", "app.py", 8765, guide="argus/dashboard/README.md", sop="3, 6.1"),
    Part("command_center", "Command Center", "🧭", "investigate",
         "Front page of KPI tiles, India heatmap and one screen per theme. Synthetic figures.",
         "web", "argus/command_center", "cc_app.py", 8773, guide="argus/command_center/README.md"),
    Part("agent", "ARGUS Agent (complaint triage)", "🤖", "investigate",
         "Reads each new complaint and proposes freeze, watch or close. You decide.",
         "web", "argus/triage_agent", "triage_app.py", 8769, guide="argus/triage_agent/README.md", sop="6.2",
         note="Not installed on this computer yet."),
    Part("screening", "Sanctions screening", "🛡️", "investigate",
         "Fictional customers checked against the public UN, OFAC and UAPA lists.",
         "web", "argus/screening", "screening_app.py", 8768, guide="argus/screening/README.md", sop="6.4"),
    Part("lea", "LEA requests desk", "🚔", "investigate",
         "Police and cyber cell mails into freeze, lien and unfreeze actions, maker-checker. Fictional mails.",
         "web", "argus/lea_desk", "lea_app.py", 8774, guide="argus/lea_desk/README.md"),
    # 2 · Decide and check
    Part("tm", "TM alerts", "📈", "decide",
         "Alert engine, mock case manager, TM analytics and MIS on a fictional bank.",
         "web", "argus/tm_alerts", "tm_app.py", 8772, guide="argus/tm_alerts/README.md"),
    Part("desk", "Review desk", "🗂️", "decide",
         "Decide rule alerts, test below the line, draft STR narratives, second-person check.",
         "web", "argus/scenario_lab", "review_desk_app.py", 8767, sop="6.3"),
    Part("lab", "Scenario lab", "🧪", "decide",
         "Tests alert rules on a fictional bank where every right answer is known.",
         "web", "argus/scenario_lab", "lab_app.py", 8766, sop="6.3"),
    # 3 · Sign off and tune
    Part("aegis", "AEGIS approvals", "✅", "signoff",
         "Sign-off and record layer: drafts and rule changes wait here for named people.",
         "web", ".", "aegis/approval_screen.py", 8771, app_args=("--home", "aegis_data", "--repo", "."),
         guide="aegis/README.md", sop="6.10", note="Needs the AEGIS packages: run Setup_ARGUS once."),
    Part("aegis_check", "AEGIS self-check", "🔐", "signoff",
         "AEGIS checks the Argus project and lists what is waiting for sign-off.",
         "cmd", ".", "aegis/cli.py",
         commands=(("Check Argus", ("aegis.cli", "--home", "aegis_data", "--repo", ".", "run", "argus")),
                   ("Show what is waiting", ("aegis.cli", "--home", "aegis_data", "--repo", ".", "queue"))),
         guide="aegis/README.md", sop="6.10"),
    Part("themis", "THEMIS approvals", "⚖️", "signoff",
         "Rule tuning sign-offs, rulebook history, the change memo and the period report.",
         "web", "themis", "tuning/app.py", 8770, needs_db=True, guide="themis/README.md", sop="6.8"),
    Part("themis_run", "THEMIS tuning cycle", "🔁", "signoff",
         "Runs one full tuning cycle on the fictional year (about 30 seconds, no AI service).",
         "cmd", "themis", "tuning/run_themis.py",
         commands=(("Run the tuning cycle", ("tuning.run_themis",)),), needs_db=True, guide="themis/README.md", sop="6.8"),
    Part("atlas", "ATLAS data checks", "🧱", "signoff",
         "Checks the data feeding the rules is complete and correct. Run it before THEMIS.",
         "cmd", "themis", "atlas/run_atlas.py",
         commands=(("Run the data checks", ("atlas.run_atlas",)),
                   ("List what waits for approval", ("atlas.approve", "list")),
                   ("Check the audit trail", ("atlas.approve", "verify"))),
         needs_db=True, guide="themis/README.md", sop="6.9"),
    # 4 · Report and prepare
    Part("powerbi", "Power BI MI report", "📊", "report",
         "Four-page management report on fictional data. Press Refresh once it opens.",
         "file", "argus/powerbi", "Open_ARGUS_PowerBI.bat", guide="argus/powerbi/POWERBI_GUIDE.md", sop="6.5",
         note="Needs Power BI Desktop (free, Microsoft Store)."),
    Part("workbook", "Data cleaning workbook", "🧹", "report",
         "Tidies a messy file in Excel before it goes into Argus or Power BI.",
         "file", "argus/data_cleaning", "Data_Cleaning_Workbook.xlsx", sop="6.7",
         note="Put the workbook in argus/data_cleaning to show it here."),
]

BY_KEY = {p.key: p for p in PARTS}


def ports_are_unique() -> bool:
    used = [p.port for p in PARTS if p.port] + [HUB_PORT]
    return len(used) == len(set(used))
