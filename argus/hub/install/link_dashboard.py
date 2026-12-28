"""Links the ARGUS Hub into ARGUS (run once, after argus/hub is in the argus folder).

Makes small additions and nothing else:
  argus/dashboard/addon_strip.py   one "ARGUS Hub" button at the end of the add-on strip along the top of the dashboard
  argus/command_center/addons.py   one add-on line, so the Command Center lists the Hub with Start / Open
It also copies install/hub_link.py into argus/dashboard/ if it is not there.
The dashboard start file (ARGUS_Dashboard.bat) is NOT changed: Argus starts exactly as before.
Each changed file is first copied to hub/local/dashboard-backup/ (git ignores it), so undo puts it back.
Running it twice changes nothing the second time.

Run from the hub folder:   python install\\link_dashboard.py      Undo:  python install\\link_dashboard.py --undo
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

HUB = Path(__file__).resolve().parents[1]
ARGUS = HUB.parent
CARD_SRC = HUB / "install" / "hub_link.py"
BACKUP = HUB / "local" / "dashboard-backup"
STRIP_IMPORT_AFTER, STRIP_IMPORT = "import lea_desk_link as LEA\n", "import hub_link as HUB\n"
STRIP_ENTRY_OLD = '("LEA requests desk", LEA.installed())'
STRIP_ENTRY_NEW = '("LEA requests desk", LEA.installed()), ("ARGUS Hub", HUB.installed())'
STRIP_TAIL = '"The LEA requests desk did not start. Try argus\\\\lea_desk\\\\ARGUS_LEA_Desk.bat.", note)'
STRIP_BLOCK = (
    "\n    if HUB.installed():\n"
    "        c = next(cols)\n"
    "        if HUB.running():\n"
    "            c.link_button(\"🧭 ARGUS Hub ↗\", HUB.URL, width=\"stretch\",\n"
    "                          help=\"One screen to start, open and stop every Argus part. The dashboard sends it no data.\")\n"
    "        else:\n"
    "            _start_button(c, \"🧭 Start ARGUS Hub\", \"hub_start\", \"Starts the ARGUS Hub in a minimised window.\", HUB.start,\n"
    "                          \"The ARGUS Hub did not start. Try argus\\\\hub\\\\ARGUS_Hub.bat.\", note)\n")
ADDON_BEFORE = '    AddOn("themis",'
ADDON_LINE = ('    AddOn("hub", "ARGUS Hub", "🧭", "argus/hub", "hub_app.py", 8760,\n'
              '          "One screen to start, open and stop every Argus part, THEMIS and AEGIS included."),\n')


def link(argus: Path = ARGUS, backup: Path = BACKUP) -> str:
    dash, cc = argus / "dashboard", argus / "command_center"
    strip, card, addons = dash / "addon_strip.py", dash / "hub_link.py", cc / "addons.py"
    if not strip.exists():
        sys.exit("This dashboard has no add-on strip, so it is older than the Hub expects. Nothing changed. Ask Claude to check.")
    a = strip.read_text(encoding="utf-8")
    ad = addons.read_text(encoding="utf-8") if addons.exists() else None
    done_cc = ad is None or '"hub"' in ad
    if "hub_link" in a and card.exists() and done_cc:
        return "Already linked. Nothing changed."
    fits = "hub_link" in a or (STRIP_IMPORT_AFTER in a and STRIP_ENTRY_OLD in a and a.rstrip().endswith(STRIP_TAIL))
    if not fits or (ad is not None and '"hub"' not in ad and ADDON_BEFORE not in ad):
        sys.exit("The dashboard files are not the version this was written for. Nothing changed. Ask Claude to check.")
    backup.mkdir(parents=True, exist_ok=True)
    for p in (strip,) + ((addons,) if ad is not None else ()):
        if not (backup / p.name).exists():
            shutil.copy2(p, backup / p.name)
    if not card.exists():
        shutil.copy2(CARD_SRC, card)
        (backup / "card_added").write_text("yes", encoding="utf-8")
    if "hub_link" not in a:
        a = a.replace(STRIP_IMPORT_AFTER, STRIP_IMPORT_AFTER + STRIP_IMPORT, 1).replace(STRIP_ENTRY_OLD, STRIP_ENTRY_NEW, 1)
        strip.write_text(a.rstrip() + "\n" + STRIP_BLOCK, encoding="utf-8")
    if ad is not None and '"hub"' not in ad:
        addons.write_text(ad.replace(ADDON_BEFORE, ADDON_LINE + ADDON_BEFORE, 1), encoding="utf-8")
    return ("Linked. Close and reopen the ARGUS dashboard: the ARGUS Hub button is at the end of the add-on strip, "
            "and the Command Center lists it under Add-ons.")


def undo(argus: Path = ARGUS, backup: Path = BACKUP) -> str:
    done = False
    for name, folder in {"addon_strip.py": argus / "dashboard", "addons.py": argus / "command_center"}.items():
        bk = backup / name
        if bk.exists():
            shutil.copy2(bk, folder / name)
            bk.unlink()
            done = True
    flag = backup / "card_added"
    if flag.exists():
        (argus / "dashboard" / "hub_link.py").unlink(missing_ok=True)
        flag.unlink()
    return "Undone: dashboard and Command Center files are back as they were." if done else "No backup found. Nothing changed."


if __name__ == "__main__":
    print(undo() if "--undo" in sys.argv else link())
