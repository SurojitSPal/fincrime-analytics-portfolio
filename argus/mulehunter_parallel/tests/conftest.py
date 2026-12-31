"""Tests run on the bundled synthetic demo sheets. Results go to a temporary folder, never to results/."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="argus_mhp_test_"))
os.environ["ARGUS_MHP_RESULTS"] = str(_TMP / "results")
os.environ["ARGUS_MHP_STATE"] = str(_TMP / "state")
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def run():
    import run_all
    return run_all.run()
