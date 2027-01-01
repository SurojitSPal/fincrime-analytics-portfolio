"""Puts the data check and data management steps in front of the ARGUS dashboard (run once, after you copy
data_management in).

Makes two small additions to argus/dashboard/app.py and nothing else:
  one import line   "import data_gate_link", after the last add-on import
  one call line     "data_gate_link.run(...)", just before the dashboard starts cleaning and scoring the file
It also copies install/data_gate_link.py into argus/dashboard/.
app.py is first copied to data_management/state/dashboard-backup/ (git ignores it).
Undo takes out exactly the two added lines and removes the copied file. Running it twice changes nothing.

Run from the data_management folder:  python install\\link_dashboard.py      Undo:  python install\\link_dashboard.py --undo
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

DM = Path(__file__).resolve().parents[1]
DASH = DM.parent / "dashboard"
CARD_SRC = DM / "install" / "data_gate_link.py"
BACKUP = DM / "state" / "dashboard-backup"
MOD = "data_gate_link"
IMPORT_LINE = f"import {MOD}"
CALL = (f"hops_raw, source_label = {MOD}.run(up, mapping, DEMO_DIRS, LP, hops_raw, source_label, "
        "sheet=hs if up is not None else None, "
        "header=hr if up is not None else None)  # data check and data management first (argus/data_management)")
IMPORT_RE = re.compile(r"^import (\w+_link|addon_strip)\s*$", re.M)
BUILD_RE = re.compile(r"^mapping_json = json\.dumps\(mapping.*$", re.M)


def link(dash: Path = DASH, backup: Path = BACKUP) -> str:
    app, card = dash / "app.py", dash / f"{MOD}.py"
    if not app.exists():
        sys.exit(f"No dashboard found at {app}. Nothing changed.")
    a = app.read_text(encoding="utf-8")
    if MOD in a and card.exists():
        return "Already linked. Nothing changed."
    imps = list(IMPORT_RE.finditer(a))
    build = list(BUILD_RE.finditer(a))
    if not imps or len(build) != 1:
        sys.exit("The dashboard's app.py does not look as expected. Nothing changed. Ask Claude to check.")
    backup.mkdir(parents=True, exist_ok=True)
    shutil.copy2(app, backup / "app.py")
    shutil.copy2(CARD_SRC, card)
    if MOD not in a:
        lines = a.split("\n")
        at = a[:build[0].start()].count("\n")           # the line that starts scoring the file
        lines.insert(at, CALL)
        imp_at = a[:imps[-1].start()].count("\n")
        lines.insert(imp_at + 1, IMPORT_LINE)
        app.write_text("\n".join(lines), encoding="utf-8")
    return "Linked. Close and reopen the ARGUS dashboard: a loaded file now goes to the data check first."


def undo(dash: Path = DASH) -> str:
    app, card = dash / "app.py", dash / f"{MOD}.py"
    if not app.exists():
        return "No dashboard found. Nothing changed."
    a = app.read_text(encoding="utf-8")
    keep = [ln for ln in a.split("\n") if ln.strip() != IMPORT_LINE and f"{MOD}.run(" not in ln]
    changed = len(keep) != len(a.split("\n"))
    if changed:
        app.write_text("\n".join(keep), encoding="utf-8")
    if card.exists():
        card.unlink()
        changed = True
    return "Undone: the dashboard opens a file without the data check again." if changed else "Not linked. Nothing changed."


if __name__ == "__main__":
    print(undo() if "--undo" in sys.argv else link())
