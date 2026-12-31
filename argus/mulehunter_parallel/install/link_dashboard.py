"""Adds the MuleHunter parallel run row to the ARGUS dashboard (run once, after you copy mulehunter_parallel in).

Makes two small additions to argus/dashboard/app.py and nothing else:
  one import line   "import mulehunter_parallel_link", after the last add-on import (a line like "import addon_strip")
  one render line   "mulehunter_parallel_link.render(st)", under the add-on strip at the top ("addon_strip.render(st)")
                    and under any add-on rows already placed there (such as Scenario MI)
It also copies install/mulehunter_parallel_link.py into argus/dashboard/.
app.py is first copied to mulehunter_parallel/state/dashboard-backup/ (git ignores it).
Undo takes out exactly the two added lines (so other add-on links stay), and removes the copied file.
Running it twice changes nothing the second time. If app.py does not look as expected, it changes nothing.

Run from the mulehunter_parallel folder:  python install\\link_dashboard.py      Undo:  python install\\link_dashboard.py --undo
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

MHP = Path(__file__).resolve().parents[1]
DASH = MHP.parent / "dashboard"
CARD_SRC = MHP / "install" / "mulehunter_parallel_link.py"
BACKUP = MHP / "state" / "dashboard-backup"
MOD = "mulehunter_parallel_link"
IMPORT_LINE = f"import {MOD}"
NOTE = "  # MuleHunter parallel run (argus/mulehunter_parallel), simulated score"
IMPORT_RE = re.compile(r"^import (\w+_link|addon_strip)\s*$", re.M)
STRIP_RE = re.compile(r"^(\s*)addon_strip\.render\((\w+)\).*$", re.M)
ROW_RE = re.compile(r"^\s*\w+_link\.render\(\w+\).*$")


def link(dash: Path = DASH, backup: Path = BACKUP) -> str:
    app, card = dash / "app.py", dash / f"{MOD}.py"
    if not app.exists():
        sys.exit(f"No dashboard found at {app}. Nothing changed.")
    a = app.read_text(encoding="utf-8")
    if MOD in a and card.exists():
        return "Already linked. Nothing changed."
    imps = list(IMPORT_RE.finditer(a))
    strip = list(STRIP_RE.finditer(a))
    if not imps or not strip:
        sys.exit("The dashboard's app.py has no add-on strip to sit under. Nothing changed. Ask Claude to check.")
    backup.mkdir(parents=True, exist_ok=True)
    shutil.copy2(app, backup / "app.py")
    shutil.copy2(CARD_SRC, card)
    if MOD not in a:
        lines = a.split("\n")
        s = strip[-1]
        at = a[:s.start()].count("\n")                 # line number of the strip render
        while at + 1 < len(lines) and ROW_RE.match(lines[at + 1]):
            at += 1                                     # step past add-on rows already under the strip
        lines.insert(at + 1, f"{s.group(1)}{MOD}.render({s.group(2)}){NOTE}")
        imp_at = a[:imps[-1].start()].count("\n")
        lines.insert(imp_at + 1, IMPORT_LINE)
        app.write_text("\n".join(lines), encoding="utf-8")
    return "Linked. Close and reopen the ARGUS dashboard: the MuleHunter parallel run row is under the add-on buttons at the top."


def undo(dash: Path = DASH) -> str:
    app, card = dash / "app.py", dash / f"{MOD}.py"
    if not app.exists():
        return "No dashboard found. Nothing changed."
    a = app.read_text(encoding="utf-8")
    keep = [ln for ln in a.split("\n") if ln.strip() != IMPORT_LINE and not ln.strip().startswith(f"{MOD}.render(")]
    changed = len(keep) != len(a.split("\n"))
    if changed:
        app.write_text("\n".join(keep), encoding="utf-8")
    if card.exists():
        card.unlink()
        changed = True
    return "Undone: the MuleHunter parallel run row is out of the dashboard." if changed else "Not linked. Nothing changed."


if __name__ == "__main__":
    print(undo() if "--undo" in sys.argv else link())
