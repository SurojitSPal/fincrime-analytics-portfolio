"""Every test runs on its own temporary fictional inbox and state folder, never on the app's own data/ and state/."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="argus_lea_test_"))
os.environ["ARGUS_LEA_DATA"] = str(_TMP / "data")
os.environ["ARGUS_LEA_STATE"] = str(_TMP / "state")
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import pytest  # noqa: E402


@pytest.fixture()
def desk():
    """A fresh fictional inbox, read into the desk, at a fixed 'now'."""
    from datetime import datetime

    import mails
    import store
    now = datetime(2026, 12, 26, 11, 0)
    mails.build(now=now)
    store.sync(now)
    return now
