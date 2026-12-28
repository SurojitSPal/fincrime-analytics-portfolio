"""Every test runs on its own temporary synthetic data, never on the app's data or results folders."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="argus_sm_test_"))
os.environ["ARGUS_SM_DATA"] = str(_TMP / "data")
os.environ["ARGUS_SM_RESULTS"] = str(_TMP / "results")
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def small():
    """A small, fast build: 300 ordinary customers, 2 MI months."""
    import pandas as pd
    import pipeline as P
    s = P.run(n_genuine=300, mi_months=2, log=lambda *_: None)
    r = P.RESULTS
    t = {k: pd.read_csv(r / f, keep_default_na=False) for k, f in (
        ("fin", "merged_scenarios.csv"), ("reg", "merge_register.csv"), ("per", "mi_monthly_by_scenario.csv"),
        ("lib", "mi_monthly_library.csv"), ("map", "original_200_mapping.csv"))}
    t["acc"] = pd.read_csv(P.DATA / "mi" / "accounts.csv", keep_default_na=False)
    t["summary"] = s
    return t
