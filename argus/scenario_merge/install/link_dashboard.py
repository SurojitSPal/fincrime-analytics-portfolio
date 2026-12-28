"""Adds the Scenario MI card to the ARGUS dashboard sidebar (run once, after you copy scenario_merge in).

Makes one small addition to argus/dashboard/app.py and nothing else:
  one import line   placed after the last add-on import (a line like "import tm_alerts_link" or "import addon_strip")
  one render line   placed right under the add-on strip at the top ("addon_strip.render(st)"), so the Scenario MI
                    button sits under the other add-on buttons; on an older dashboard with sidebar cards
                    ("tm_alerts_link.render(sb)"), it goes after the last card instead
It also copies install/scenario_mi_link.py into argus/dashboard/.
app.py is first copied to scenario_merge/state/dashboard-backup/ (git ignores it), so undo puts it back.
Running it twice changes nothing the second time. If app.py does not look as expected, it changes nothing.

Run from the scenario_merge folder:   python install\\link_dashboard.py      Undo:  python install\\link_dashboard.py --undo
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

SM = Path(__file__).resolve().parents[1]
DASH = SM.parent / "dashboard"
CARD_SRC = SM / "install" / "scenario_mi_link.py"
BACKUP = SM / "state" / "dashboard-backup"
IMPORT_LINE = "import scenario_mi_link\n"
IMPORT_RE = re.compile(r"^import (\w+_link|addon_strip)\s*$", re.M)
STRIP_RE = re.compile(r"^(\s*)addon_strip\.render\((\w+)\).*$", re.M)
RENDER_RE = re.compile(r"^(\s*)\w+_link\.render\((sb)\).*$", re.M)
NOTE = "  # Scenario MI (argus/scenario_merge), on every screen"


def link(dash: Path = DASH, backup: Path = BACKUP) -> str:
    app, card = dash / "app.py", dash / "scenario_mi_link.py"
    if not app.exists():
        sys.exit(f"No dashboard found at {app}. Nothing changed.")
    a = app.read_text(encoding="utf-8")
    if "scenario_mi_link" in a and card.exists():
        return "Already linked. Nothing changed."
    imps = list(IMPORT_RE.finditer(a))
    rens = list(STRIP_RE.finditer(a)) or list(RENDER_RE.finditer(a))
    if not imps or not rens:
        sys.exit("The dashboard's app.py has no add-on strip or sidebar cards to sit beside. Nothing changed. Ask Claude to check.")
    backup.mkdir(parents=True, exist_ok=True)
    shutil.copy2(app, backup / "app.py")
    if not card.exists():
        shutil.copy2(CARD_SRC, card)
        (backup / "card_added").write_text("yes", encoding="utf-8")
    if "scenario_mi_link" not in a:
        r = rens[-1]
        a = a[:r.end()] + "\n" + r.group(1) + f"scenario_mi_link.render({r.group(2)})" + NOTE + a[r.end():]
        i = imps[-1]
        a = a[:i.end()] + "\n" + IMPORT_LINE.rstrip("\n") + a[i.end():]
        app.write_text(a, encoding="utf-8")
    return "Linked. Close and reopen the ARGUS dashboard: the Scenario MI button is under the add-on buttons at the top."


def undo(dash: Path = DASH, backup: Path = BACKUP) -> str:
    bk = backup / "app.py"
    if not bk.exists():
        return "No backup found. Nothing changed."
    shutil.copy2(bk, dash / "app.py")
    bk.unlink()
    flag = backup / "card_added"
    if flag.exists():
        (dash / "scenario_mi_link.py").unlink(missing_ok=True)
        flag.unlink()
    return "Undone: the dashboard is back as it was."


if __name__ == "__main__":
    print(undo() if "--undo" in sys.argv else link())
