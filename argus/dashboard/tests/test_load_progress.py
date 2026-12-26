"""Load progress bar: real stages in order, summary line, quiet reruns. Synthetic demo data only.
Run from argus/dashboard:  python -m pytest tests -q"""
import os
import sys
from pathlib import Path

import pandas as pd
import pytest

DASH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DASH))
import engine as E  # noqa: E402
import load_progress as LPm  # noqa: E402

DEMO = DASH.parent / "data"


def _demo():
    if not (DEMO / "complaint_hops.csv").exists():
        pytest.skip("synthetic demo data not built")
    return pd.read_csv(DEMO / "complaint_hops.csv", dtype=object), pd.read_csv(DEMO / "complaints.csv", dtype=object)


def test_engine_reports_its_stages_in_order_and_results_do_not_change():
    hops, comp = _demo()
    mapping = E.guess_mapping(hops.columns)
    cmap = E.guess_mapping(comp.columns, E.COMPLAINT_FIELDS)
    seen = []
    ds = E.prepare(hops, mapping, comp, cmap, progress=lambda s, f: seen.append((s, f)))
    sc = E.score_accounts(ds.hops, ds.ncrp, progress=lambda s, f: seen.append((s, f)))
    order = list(dict.fromkeys(s for s, _ in seen))
    assert order == ["clean", "trail", "complaints", "health", "score"], order
    assert all(k in LPm.NAME for k in order)
    assert seen[-1] == ("score", 1)
    # the callback is optional and changes nothing
    ds2 = E.prepare(hops, mapping, comp, cmap)
    pd.testing.assert_frame_equal(sc, E.score_accounts(ds2.hops, ds2.ncrp))


def test_time_left_wording():
    assert LPm._fmt_secs(0.2) == "about 1 s left"
    assert LPm._fmt_secs(42) == "about 42 s left"
    assert LPm._fmt_secs(135) == "about 2 min 15 s left"


def test_upload_shows_stages_then_a_summary_and_a_rerun_stays_quiet(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    hops, _ = _demo()
    f = tmp_path / "synthetic_transfers.xlsx"
    hops.to_excel(f, index=False)
    monkeypatch.setenv("ARGUS_TEST_FILE", str(f))
    at = AppTest.from_file(str(DASH / "app.py"), default_timeout=180).run()
    assert not at.exception
    done = [m.value for m in list(at.success) + list(at.warning) if str(m.value).startswith("Loaded ")]
    assert done, [m.value for m in at.success] + [m.value for m in at.warning]
    assert f"{len(hops):,} rows from synthetic_transfers.xlsx" in done[0]
    assert ("all checks passed" in done[0]) or ("data warning" in done[0])
    assert at.session_state["lp_key"].startswith("file|synthetic_transfers.xlsx|")
    at.run()                                                  # same file, same matching: no bar, no new summary
    assert not at.exception
    assert not [m for m in list(at.success) + list(at.warning) if str(m.value).startswith("Loaded ")]
    assert not at.get("progress")
