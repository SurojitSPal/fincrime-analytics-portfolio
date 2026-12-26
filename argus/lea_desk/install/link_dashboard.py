"""Links the LEA requests desk into ARGUS (run once, after lea_desk is in the argus folder).

Makes small additions and nothing else:
  argus/dashboard/addon_strip.py       the desk's button in the add-on strip along the top of the dashboard (current layout);
                                       on an older dashboard without the strip: one card line in app.py's sidebar instead
  argus/dashboard/ARGUS_Dashboard.bat  starts the LEA desk server (port 8774) beside the others
  argus/command_center/addons.py       one add-on line, so the Command Center lists the desk with Start / Open
It also copies install/lea_desk_link.py into argus/dashboard/ if it is not there.
Each changed file is first copied to lea_desk/state/dashboard-backup/ (git ignores it), so undo puts it back.
Running it twice changes nothing the second time.

Run from the lea_desk folder:   python install\\link_dashboard.py      Undo:  python install\\link_dashboard.py --undo
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

LEA = Path(__file__).resolve().parents[1]
ARGUS = LEA.parent
CARD_SRC = LEA / "install" / "lea_desk_link.py"
BACKUP = LEA / "state" / "dashboard-backup"
IMPORT_AFTERS = ("import tm_alerts_link\n", "import powerbi_link\n")
IMPORT_LINE = "import lea_desk_link\n"
RENDER_ANCHORS = ("tm_alerts_link.render(sb)", "triage_link.render(sb)", "powerbi_link.render(sb)")
RENDER_LINE = "lea_desk_link.render(sb)                                   # LEA requests desk (argus/lea_desk), on every screen\n"
BAT_BEFORE = 'start "" msedge --app=http://localhost:8765'
BAT_BLOCK = ('rem Also start the LEA requests desk (argus\\lea_desk, fictional mails only) for the sidebar card\n'
             'netstat -ano | findstr ":8774 " | findstr LISTENING >nul\n'
             'if errorlevel 1 if exist "%CD%\\..\\lea_desk\\lea_app.py" (\n'
             '  start "ARGUS LEA desk server" /min /d "%CD%\\..\\lea_desk" cmd /c ""%ACT%" base && streamlit run lea_app.py '
             '--server.port 8774 --server.address 127.0.0.1 --server.headless true"\n'
             ')\n')
STRIP_IMPORT_AFTER, STRIP_IMPORT = "import tm_alerts_link as TM\n", "import lea_desk_link as LEA\n"
STRIP_ENTRY_OLD = '("TM alerts", TM.installed())'
STRIP_ENTRY_NEW = '("TM alerts", TM.installed()), ("LEA requests desk", LEA.installed())'
STRIP_TAIL = 'TM.start, "TM alerts did not start. Try argus\\\\tm_alerts\\\\ARGUS_TM_Alerts.bat.", note)'
STRIP_BLOCK = (
    "\n    if LEA.installed():\n"
    "        c = next(cols)\n"
    "        if LEA.running():\n"
    "            c.link_button(\"🚔 LEA desk ↗\", LEA.URL, width=\"stretch\",\n"
    "                          help=\"Police and cyber cell mails into freeze, lien and unfreeze actions, maker-checker. \"\n"
    "                               \"Fictional mails. The dashboard sends it no data.\")\n"
    "        else:\n"
    "            _start_button(c, \"🚔 Start LEA desk\", \"lea_start\", \"Starts the LEA requests desk (fictional mails only) in a \"\n"
    "                          \"minimised window.\", LEA.start,\n"
    "                          \"The LEA requests desk did not start. Try argus\\\\lea_desk\\\\ARGUS_LEA_Desk.bat.\", note)\n")
ADDON_BEFORE = '    AddOn("themis",'
ADDON_LINE = ('    AddOn("lea", "LEA requests desk", "🚔", "argus/lea_desk", "lea_app.py", 8774,\n'
              '          "Police and cyber cell mails into freeze, lien and unfreeze actions, maker-checker. Fictional."),\n')


def link(argus: Path = ARGUS) -> str:
    dash, cc = argus / "dashboard", argus / "command_center"
    app, strip, bat, card, addons = (dash / "app.py", dash / "addon_strip.py", dash / "ARGUS_Dashboard.bat",
                                     dash / "lea_desk_link.py", cc / "addons.py")
    target = strip if strip.exists() else app             # the current dashboard has the add-on strip; older ones the sidebar
    a = target.read_text(encoding="utf-8")
    b = bat.read_bytes().decode("utf-8")
    ad = addons.read_text(encoding="utf-8") if addons.exists() else None
    done_cc = ad is None or '"lea"' in ad
    marker = "lea_desk_link"
    if marker in a and "8774" in b and card.exists() and done_cc:
        return "Already linked. Nothing changed."
    if target is strip:
        fits = marker in a or (STRIP_IMPORT_AFTER in a and STRIP_ENTRY_OLD in a and a.rstrip().endswith(STRIP_TAIL))
    else:
        fits = marker in a or (any(x in a for x in IMPORT_AFTERS) and any(x in a for x in RENDER_ANCHORS))
    if not fits or BAT_BEFORE not in b or (ad is not None and '"lea"' not in ad and ADDON_BEFORE not in ad):
        sys.exit("The dashboard files are not the version this was written for. Nothing changed. Ask Claude to check.")
    BACKUP.mkdir(parents=True, exist_ok=True)
    for p in (target, bat) + ((addons,) if ad is not None else ()):
        if not (BACKUP / p.name).exists():
            shutil.copy2(p, BACKUP / p.name)
    if not card.exists():
        shutil.copy2(CARD_SRC, card)
        (BACKUP / "card_added").write_text("yes", encoding="utf-8")
    if marker not in a:
        if target is strip:
            a = a.replace(STRIP_IMPORT_AFTER, STRIP_IMPORT_AFTER + STRIP_IMPORT, 1).replace(STRIP_ENTRY_OLD, STRIP_ENTRY_NEW, 1)
            a = a.rstrip() + "\n" + STRIP_BLOCK
        else:
            imp = next(x for x in IMPORT_AFTERS if x in a)
            anchor = next(x for x in RENDER_ANCHORS if x in a)
            a = a.replace(imp, imp + IMPORT_LINE, 1)
            i = a.index(anchor)
            j = a.index("\n", i) + 1
            a = a[:j] + RENDER_LINE + a[j:]
        target.write_text(a, encoding="utf-8")
    if "8774" not in b:
        nl = "\r\n" if "\r\n" in b else "\n"
        b = b.replace(BAT_BEFORE, BAT_BLOCK.replace("\n", nl) + BAT_BEFORE, 1)
        bat.write_bytes(b.encode("utf-8"))
    if ad is not None and '"lea"' not in ad:
        addons.write_text(ad.replace(ADDON_BEFORE, ADDON_LINE + ADDON_BEFORE, 1), encoding="utf-8")
    where = "button is in the add-on strip along the top" if target is strip else "card is in the sidebar"
    return (f"Linked. Close and reopen the ARGUS dashboard: the LEA requests desk {where}, "
            "and the Command Center lists it under Add-ons.")


def undo(argus: Path = ARGUS) -> str:
    done = False
    places = {"app.py": argus / "dashboard", "addon_strip.py": argus / "dashboard", "ARGUS_Dashboard.bat": argus / "dashboard",
              "addons.py": argus / "command_center"}
    for name, folder in places.items():
        bk = BACKUP / name
        if bk.exists():
            shutil.copy2(bk, folder / name)
            bk.unlink()
            done = True
    flag = BACKUP / "card_added"
    if flag.exists():
        (argus / "dashboard" / "lea_desk_link.py").unlink(missing_ok=True)
        flag.unlink()
    return "Undone: dashboard and Command Center files are back as they were." if done else "No backup found. Nothing changed."


if __name__ == "__main__":
    print(undo() if "--undo" in sys.argv else link())
