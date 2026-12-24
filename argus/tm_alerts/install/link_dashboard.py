"""Adds the TM alerts card to the ARGUS dashboard sidebar (run once, after you copy tm_alerts in).

Makes two small additions and nothing else:
  argus/dashboard/app.py               one import line and one render line, after the Power BI entry
                                       (or after the ARGUS Agent entry, if that is installed)
  argus/dashboard/ARGUS_Dashboard.bat  starts the TM alerts server (port 8772) beside the others
It also copies dashboard/tm_alerts_link.py into argus/dashboard/ if it is not there.
Each changed file is first copied to tm_alerts/state/dashboard-backup/ (git ignores it), so undo puts it back.
Running it twice changes nothing the second time.

Run from the tm_alerts folder:   python install\\link_dashboard.py      Undo:  python install\\link_dashboard.py --undo
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

TM = Path(__file__).resolve().parents[1]
DASH = TM.parent / "dashboard"
APP, BAT, CARD = DASH / "app.py", DASH / "ARGUS_Dashboard.bat", DASH / "tm_alerts_link.py"
CARD_SRC = TM / "install" / "tm_alerts_link.py"
BACKUP = TM / "state" / "dashboard-backup"
IMPORT_AFTER, IMPORT_LINE = "import powerbi_link\n", "import tm_alerts_link\n"
RENDER_ANCHORS = ("triage_link.render(sb)", "powerbi_link.render(sb)")
RENDER_LINE = "tm_alerts_link.render(sb)                                  # TM alerts demo (argus/tm_alerts), on every screen\n"
BAT_BEFORE = 'start "" msedge --app=http://localhost:8765'
BAT_BLOCK = ('rem Also start the TM alerts demo (argus\\tm_alerts, fictional bank only) for the sidebar card\r\n'
             'netstat -ano | findstr ":8772 " | findstr LISTENING >nul\r\n'
             'if errorlevel 1 if exist "%CD%\\..\\tm_alerts\\tm_app.py" (\r\n'
             '  start "ARGUS TM alerts server" /min /d "%CD%\\..\\tm_alerts" cmd /c ""%ACT%" base && streamlit run tm_app.py '
             '--server.port 8772 --server.address 127.0.0.1 --server.headless true"\r\n'
             ')\r\n')


def link(dash: Path = DASH) -> str:
    app, bat, card = dash / "app.py", dash / "ARGUS_Dashboard.bat", dash / "tm_alerts_link.py"
    a = app.read_text(encoding="utf-8")
    b = bat.read_bytes().decode("utf-8")
    if "tm_alerts_link" in a and "8772" in b and card.exists():
        return "Already linked. Nothing changed."
    anchor = next((x for x in RENDER_ANCHORS if x in a), None)
    if IMPORT_AFTER not in a or anchor is None or BAT_BEFORE not in b:
        sys.exit("The dashboard files are not the version this was written for. Nothing changed. Ask Claude to check.")
    BACKUP.mkdir(parents=True, exist_ok=True)
    for p in (app, bat):
        shutil.copy2(p, BACKUP / p.name)
    if not card.exists():
        shutil.copy2(CARD_SRC, card)
        (BACKUP / "card_added").write_text("yes", encoding="utf-8")
    if "tm_alerts_link" not in a:
        a = a.replace(IMPORT_AFTER, IMPORT_AFTER + IMPORT_LINE, 1)
        i = a.index(anchor)
        j = a.index("\n", i) + 1
        a = a[:j] + RENDER_LINE + a[j:]
        app.write_text(a, encoding="utf-8")
    if "8772" not in b:
        nl = "\r\n" if "\r\n" in b else "\n"
        b = b.replace(BAT_BEFORE, BAT_BLOCK.replace("\r\n", nl) + BAT_BEFORE, 1)
        bat.write_bytes(b.encode("utf-8"))
    return "Linked. Close and reopen the ARGUS dashboard: the TM alerts card is in the sidebar."


def undo(dash: Path = DASH) -> str:
    done = False
    for name in ("app.py", "ARGUS_Dashboard.bat"):
        bk = BACKUP / name
        if bk.exists():
            shutil.copy2(bk, dash / name)
            bk.unlink()
            done = True
    flag = BACKUP / "card_added"
    if flag.exists():
        (dash / "tm_alerts_link.py").unlink(missing_ok=True)
        flag.unlink()
    return "Undone: dashboard files are back as they were." if done else "No backup found. Nothing changed."


if __name__ == "__main__":
    print(undo() if "--undo" in sys.argv else link())
