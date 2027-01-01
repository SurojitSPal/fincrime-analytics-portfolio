"""Woken from dormant column in the hub list (dormant.py). Synthetic rows only."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

DASH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DASH))
import dormant as DM  # noqa: E402
import engine  # noqa: E402

WOKEN, NOT_WOKEN, LONG_AGO, NO_ROW, BAD_DATE, AFTER = [f"9999700000000{i}" for i in range(1, 7)]
ACCOUNTS = [WOKEN, NOT_WOKEN, LONG_AGO, NO_ROW, BAD_DATE, AFTER]
PROFILE = ("Account Number,Customer Name,Reactivated From Dormant Date\n"
           f"{WOKEN},Fictional One,20-08-2026\n{NOT_WOKEN},Fictional Two,\n{LONG_AGO},Fictional Three,01-01-2026\n"
           f"{BAD_DATE},Fictional Four,last week\n{AFTER},Fictional Five,01-09-2026\n").encode()
EXPECTED = ["Yes · 20-08-2026", "No", "No", DM.NOT_KNOWN, DM.NOT_KNOWN, "No"]


def _transfers() -> pd.DataFrame:
    rows = [{"Complaint ID": f"SYN-{a[-1]}-{n}", "Receiving Account": a, "Amount": 1000 + n,
             "Reported Date": f"{21 + n}-08-2026"} for a in ACCOUNTS for n in range(6)]
    return pd.DataFrame(rows)


def _dataset():
    t = _transfers()
    return engine.prepare(t.astype(object), engine.guess_mapping(t.columns))


def test_profile_keeps_only_account_and_date():
    p = DM.read_profile("profiles.csv", PROFILE)
    assert len(p) == 5 and all(len(v) == 2 for v in p.values())
    assert "Fictional" not in repr(p)


def test_wrong_file_is_refused():
    with pytest.raises(ValueError):
        DM.read_profile("x.csv", b"Account Number,Amount\n1,2\n")


def test_yes_no_and_not_known():
    ds = _dataset()
    first = DM.first_complaints(ds.hops, ds.complaints)
    states = DM.statuses(ACCOUNTS, DM.read_profile("p.csv", PROFILE), first)
    assert states == EXPECTED
    assert DM.statuses(ACCOUNTS, None, first) == [DM.NOT_KNOWN] * 6        # no profile file is never "No"
    line = DM.summary([f"Hub0{i}" for i in range(1, 7)], states)
    assert line.startswith("Woken from dormant: 1 of 6 hubs · Hub01 (20-08-2026) · 3 not woken · 2 not known.")


def test_window_is_the_ai_risk_scores_90_days():
    first = {WOKEN: pd.Timestamp("2026-08-21 10:00")}
    for back, want in ((0, "Yes"), (90, "Yes"), (91, "No"), (-1, "No")):
        day = pd.Timestamp("2026-08-21") - pd.Timedelta(days=back)
        got = DM.statuses([WOKEN], {WOKEN: (day, True)}, first)[0]
        assert got.startswith(want), (back, got)
    rule = (DASH.parent / "app" / "ai_risk_score.py").read_text(encoding="utf-8")
    assert f"((react >= 0) & (react <= {DM.WINDOW_DAYS}))" in rule


def test_hub_list_shows_the_column_and_scores_do_not_move(tmp_path, monkeypatch):
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    f, p = tmp_path / "synthetic_transfers.csv", tmp_path / "synthetic_profiles.csv"
    _transfers().to_csv(f, index=False)
    p.write_bytes(PROFILE)
    monkeypatch.setenv("ARGUS_TEST_FILE", str(f))

    def hub_list():
        at = AppTest.from_file(str(DASH / "app.py"), default_timeout=180).run()
        at.radio(key="page").set_value("🗺️ Hub map & details").run()
        assert not at.exception
        table = next(d.value for d in at.dataframe if DM.COLUMN in getattr(d.value, "columns", []))
        return at, table

    _, without = hub_list()
    assert set(without[DM.COLUMN]) == {DM.NOT_KNOWN}
    monkeypatch.setenv("ARGUS_TEST_PROFILE", str(p))
    at, with_file = hub_list()
    assert sorted(with_file[DM.COLUMN]) == sorted(EXPECTED)
    assert list(with_file["Hub score"]) == list(without["Hub score"]) and list(with_file["Hub"]) == list(without["Hub"])
    assert any("1 of 6 hubs" in i.value for i in at.info)
