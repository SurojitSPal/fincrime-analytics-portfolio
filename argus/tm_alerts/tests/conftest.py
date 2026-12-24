"""Every test runs on its own temporary copy of the fictional bank, never on the app's data folder."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="argus_tm_test_"))
for k, sub in (("ARGUS_TM_DATA", "data"), ("ARGUS_TM_STATE", "state"), ("ARGUS_TM_EXPORTS", "exports"),
               ("ARGUS_TM_REPORTS", "reports")):
    os.environ[k] = str(_TMP / sub)
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def world():
    import engine as E
    import world as W
    W.build()
    E.build()
    acc, tx = W.load()
    return {"acc": acc, "tx": tx, "alerts": E.load(), "tmp": _TMP}
