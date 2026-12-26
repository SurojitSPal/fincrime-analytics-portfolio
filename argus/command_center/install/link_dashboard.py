"""Makes the Command Center the front page of ARGUS (run once, after you copy command_center in).

Makes small additions and nothing else:
  argus/dashboard/app.py               a Command Center card at the top of the sidebar, and a first page tab
                                       "Command Center" that fills from the uploaded file (the other tabs stay as they were)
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
PAGE_SRC = CC / "install" / "command_center_page.py"
BACKUP = CC / "state" / "dashboard-backup"
IMPORT_AFTER, IMPORT_LINE = "import lab_link\n", "import command_center_link\n"
RENDER_BEFORE = "lab_link.render(sb)"
# Command Center as the first page tab once a file is loaded (dashboard pages are left exactly as they were)
PAGE_IMPORT = "import command_center_page\n"
RADIO_OLD = 'page = st.radio("Page", PAGES, horizontal=True, key="page", label_visibility="collapsed")'
RADIO_NEW = 'page = st.radio("Page", [command_center_page.LABEL] + PAGES, horizontal=True, key="page", label_visibility="collapsed")'
BRANCH_BEFORE = "if page == PAGES[0]:"
BRANCH = ("if page == command_center_page.LABEL:                     # Command Center filled from this file (argus/command_center)\n"
          "    command_center_page.render(ds, scores, alias, v, show_ids=show_ids, source=source_label)\n"
          "    st.stop()\n")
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
    app, bat, card, pg = dash / "app.py", dash / "ARGUS_Dashboard.bat", dash / "command_center_link.py", dash / "command_center_page.py"
    a = app.read_text(encoding="utf-8")
    b = bat.read_bytes().decode("utf-8")
    page_done = "command_center_page" in a
    if "command_center_link" in a and page_done and "8773" in b and card.exists() and pg.exists():
        if pg.read_bytes() != PAGE_SRC.read_bytes() or card.read_bytes() != CARD_SRC.read_bytes():
            shutil.copy2(PAGE_SRC, pg)
            shutil.copy2(CARD_SRC, card)
            return "Already linked. Updated the two Command Center files in argus/dashboard."
        return "Already linked. Nothing changed."
    needs_first = "command_center_link" not in a
    if (needs_first and (IMPORT_AFTER not in a or RENDER_BEFORE not in a)) or ("8773" not in b and (BAT_BEFORE not in b or BAT_OPEN_AFTER not in b)) \
            or (not page_done and (RADIO_OLD not in a or BRANCH_BEFORE not in a)):
        sys.exit("The dashboard files are not the version this was written for. Nothing changed. Ask Claude to check.")
    BACKUP.mkdir(parents=True, exist_ok=True)
    for p in (app, bat):
        if not (BACKUP / p.name).exists():           # keep the very first backup, so undo goes back to before any linking
            shutil.copy2(p, BACKUP / p.name)
    if not card.exists():
        (BACKUP / "card_added").write_text("yes", encoding="utf-8")
    shutil.copy2(CARD_SRC, card)
    if not pg.exists():
        (BACKUP / "page_added").write_text("yes", encoding="utf-8")
    shutil.copy2(PAGE_SRC, pg)
    if "command_center_link" not in a:
        a = a.replace(IMPORT_AFTER, IMPORT_AFTER + IMPORT_LINE, 1)
        i = a.index(RENDER_BEFORE)
        i = a.rindex("\n", 0, i) + 1
        a = a[:i] + RENDER_LINE + a[i:]
    if not page_done:
        a = a.replace(IMPORT_LINE, IMPORT_LINE + PAGE_IMPORT, 1)
        a = a.replace(RADIO_OLD, RADIO_NEW, 1)
        a = a.replace(BRANCH_BEFORE, BRANCH + BRANCH_BEFORE.replace("if ", "elif ", 1), 1)
    app.write_text(a, encoding="utf-8")
    if "8773" not in b:
        nl = "\r\n" if "\r\n" in b else "\n"
        b = b.replace(BAT_BEFORE, BAT_START.replace("\r\n", nl) + BAT_BEFORE, 1)
        j = b.index(BAT_OPEN_AFTER)
        j = b.index("\n", j) + 1
        b = b[:j] + BAT_OPEN.replace("\r\n", nl) + b[j:]
        bat.write_bytes(b.encode("utf-8"))
    return ("Linked. Double-click ARGUS_Dashboard.bat as usual: the Command Center opens first, and once you load a file "
            "the dashboard's first tab is the Command Center filled from that file.")


def undo(dash: Path = DASH) -> str:
    done = False
    for name in ("app.py", "ARGUS_Dashboard.bat"):
        bk = BACKUP / name
        if bk.exists():
            shutil.copy2(bk, dash / name)
            bk.unlink()
            done = True
    for flag_name, fname in (("card_added", "command_center_link.py"), ("page_added", "command_center_page.py")):
        flag = BACKUP / flag_name
        if flag.exists():
            (dash / fname).unlink(missing_ok=True)
            flag.unlink()
    return "Undone: dashboard files are back as they were." if done else "No backup found. Nothing changed."


if __name__ == "__main__":
    print(undo() if "--undo" in sys.argv else link())
