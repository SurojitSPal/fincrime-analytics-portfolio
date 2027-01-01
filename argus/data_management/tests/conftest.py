"""Tests run on the bundled synthetic sheet. Saved notes, the approval record and issues go to a temporary folder."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="argus_dm_test_"))
os.environ["ARGUS_DM_STATE"] = str(_TMP / "state")
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import pytest  # noqa: E402

TODAY = "2026-12-31"


@pytest.fixture(scope="session")
def messy():
    import core
    p = core.SAMPLE / "ARGUS_demo_09_messy.csv"
    return core.load(p.name, p.read_bytes())


@pytest.fixture(scope="session")
def results(messy):
    import quality
    return {r.rule_id: r for r in quality.run_rules(messy, TODAY)}


@pytest.fixture(autouse=True)
def clean_state():
    import shutil

    import core
    shutil.rmtree(core.STATE, ignore_errors=True)
    yield

@pytest.fixture(autouse=True)
def quick_passcodes(monkeypatch):
    import approval
    monkeypatch.setattr(approval, "ROUNDS", 1000)
