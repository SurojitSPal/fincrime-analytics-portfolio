"""ARGUS UAT: opens one Streamlit screen headless (Streamlit's own AppTest) and says whether it loads with no error.
Usage: python smoke_screens.py <path to app .py file>.  run_all.py calls it once per screen, each in its own process."""
import os
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

app = Path(sys.argv[1]).resolve()
os.chdir(app.parent)
sys.path.insert(0, str(app.parent))
try:
    at = AppTest.from_file(str(app), default_timeout=180).run()
    errors = [str(e.value)[:200] for e in at.exception]
except Exception as exc:  # the screen could not even start
    errors = [f"{type(exc).__name__}: {str(exc)[:200]}"]
print("OPENS" if not errors else "ERROR: " + " | ".join(errors))
sys.exit(0 if not errors else 1)
