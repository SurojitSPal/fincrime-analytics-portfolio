"""Makes the Command Center the front page of ARGUS (run once, after you copy command_center in).

Makes small additions and nothing else:
  argus/dashboard/app.py               one import line and one render line: a Command Center card at the top of the sidebar
  argus/dashboard/ARGUS_Dashboard.bat  starts the Command Center server (port 8773) beside the others, and after the
                                       dashboard window opens, opens the Command Center window on top of it
It also copies install/command_center_link.py into argus/dashboard/ if it is not there.
Each changed file is first copied to command_center/state/dashboard-backup/ (git ignores it), so undo puts it back.
Running it twice changes nothing the second time.

Run from the command_center folder:   python install\\link_dashboard.py      Undo:  python install\\link_dashboard.py --undo
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

CC = Path(__file__).resolve().parents[1]
DASH = CC.parent / "dashboard"
CARD_SRC = CC / "install" / "command_center_link.py"
BACKUP = CC / "state" / "dashboard-backup"
IMPORT_AFTER, IMPORT_LINE = "import lab_link\n", "import command_center_link\n"
RENDER_BEFORE = "lab_link.render(sb)"
RENDER_LINE = "command_center_link.render(sb)                            # Command Center front page (argus/command_center), on every screen\n"
BAT_BEFORE = 'start "" msedge --app=http://localhost:8765'
BAT_OPEN_AFTER = 'if errorlevel 1 start "" http://localhost:8765'
# 1) start the server beside the other add-ons (before the dashboard window opens)
BAT_START = (
    'rem Also start the ARGUS Command Center (front page, synthetic data only) for the sidebar card\r\n'
    'netstat -ano | findstr ":8773 " | findstr LISTENING >nul\r\n'
    'if errorlevel 1 if exist "%CD%\\..\\command_center\\cc_app.py" (\r\n'
    '  start "ARGUS command center server" /min /d "%CD%\\..\\command_center" cmd /c ""%ACT%" base && streamlit run cc_app.py '
    '--server.port 8773 --server.address 127.0.0.1 --server.headless true"\r\n'
    ')\r\n')
# 2) after the dashboard window, open the Command Center window on top of it, so it is the first thing seen
BAT_OPEN = (
    'rem Open the Command Center last, so it sits on top as the front page (the dashboard window stays open behind it)\r\n'
    'if not exist "%CD%\\..\\command_center\\cc_app.py" goto ccdone\r\n'
    'set /a cctries=0\r\n'
    ':ccwait\r\n'
    'netstat -ano | findstr ":8773 " | findstr LISTENING >nul\r\n'
    'if %errorlevel%==0 goto ccopen\r\n'
    'set /a cctries+=1\r\n'
    'if %cctries% GEQ 40 goto ccdone\r\n'
    'ping -n 2 127.0.0.1 >nul\r\n'
    'goto ccwait\r\n'
    ':ccopen\r\n'
    'start "" msedge --app=http://127.0.0.1:8773\r\n'
    'if errorlevel 1 start "" http://127.0.0.1:8773\r\n'
    ':ccdone\r\n')


def link(dash: Path = DASH) -> str:
    app, bat, card = dash / "app.py", dash / "ARGUS_Dashboard.bat", dash / "command_center_link.py"
    a = app.read_text(encoding="utf-8")
    b = bat.read_bytes().decode("utf-8")
    if "command_center_link" in a and "8773" in b and card.exists():
        return "Already linked. Nothing changed."
    if IMPORT_AFTER not in a or RENDER_BEFORE not in a or BAT_BEFORE not in b or BAT_OPEN_AFTER not in b:
        sys.exit("The dashboard files are not the version this was written for. Nothing changed. Ask Claude to check.")
    BACKUP.mkdir(parents=True, exist_ok=True)
    for p in (app, bat):
        shutil.copy2(p, BACKUP / p.name)
    if not card.exists():
        shutil.copy2(CARD_SRC, card)
        (BACKUP / "card_added").write_text("yes", encoding="utf-8")
    if "command_center_link" not in a:
        a = a.replace(IMPORT_AFTER, IMPORT_AFTER + IMPORT_LINE, 1)
        i = a.index(RENDER_BEFORE)
        i = a.rindex("\n", 0, i) + 1
        a = a[:i] + RENDER_LINE + a[i:]
        app.write_text(a, encoding="utf-8")
    if "8773" not in b:
        nl = "\r\n" if "\r\n" in b else "\n"
        b = b.replace(BAT_BEFORE, BAT_START.replace("\r\n", nl) + BAT_BEFORE, 1)
        j = b.index(BAT_OPEN_AFTER)
        j = b.index("\n", j) + 1
        b = b[:j] + BAT_OPEN.replace("\r\n", nl) + b[j:]
        bat.write_bytes(b.encode("utf-8"))
    return "Linked. Double-click ARGUS_Dashboard.bat as usual: the Command Center opens first."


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
        (dash / "command_center_link.py").unlink(missing_ok=True)
        flag.unlink()
    return "Undone: dashboard files are back as they were." if done else "No backup found. Nothing changed."


if __name__ == "__main__":
    print(undo() if "--undo" in sys.argv else link())
