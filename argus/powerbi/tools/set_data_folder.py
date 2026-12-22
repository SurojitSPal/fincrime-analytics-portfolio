"""Point the Power BI model at this computer's data folder (or put the placeholder back).

    python tools/set_data_folder.py           sets DataFolder to argus/powerbi/data/ on this computer
    python tools/set_data_folder.py --reset   puts the placeholder back (do this before a git commit)

Why: Power BI reads CSV files by full path, and that path holds your Windows user name.
Open_ARGUS_PowerBI.bat and the dashboard button run the first form; check_powerbi.py fails
if a real path is left in the file, so it never reaches the public repo.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EXPR = HERE / "ARGUS_MI.SemanticModel" / "definition" / "expressions.tmdl"
PLACEHOLDER = "C:\\ARGUS\\powerbi\\data\\"
PATTERN = re.compile(r'(expression DataFolder = ")[^"]*(")')


def current() -> str | None:
    m = PATTERN.search(EXPR.read_text(encoding="utf-8"))
    return m.group(0)[len('expression DataFolder = "'):-1] if m else None


def set_folder(folder: str) -> str:
    folder = folder if folder.endswith(("\\", "/")) else folder + ("\\" if "\\" in folder else "/")
    text = EXPR.read_text(encoding="utf-8")
    new, n = PATTERN.subn(lambda m: m.group(1) + folder.replace('"', "") + m.group(2), text, count=1)
    if n != 1:
        raise RuntimeError(f"Could not find the DataFolder line in {EXPR}")
    EXPR.write_text(new, encoding="utf-8")
    return folder


def main(argv):
    if "--reset" in argv:
        print("DataFolder reset to placeholder:", set_folder(PLACEHOLDER))
    else:
        print("DataFolder set to:", set_folder(str(HERE / "data")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
