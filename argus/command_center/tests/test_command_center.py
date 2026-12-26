"""Checks for the ARGUS Command Center. Run from the command_center folder:  python -m pytest -q tests"""
from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import addons as A  # noqa: E402
import cc_data as D  # noqa: E402
import cc_extra as X  # noqa: E402
import cc_views as V  # noqa: E402
from ui import HtmlUI  # noqa: E402

NOW = datetime(2026, 12, 26, 9, 30)


@pytest.fixture(scope="module")
def w():
    return D.build(now=NOW)


def test_same_day_same_numbers(w):
    w2 = D.build(now=NOW)
    assert len(w.alerts) == len(w2.alerts)
    assert w.alerts["score"].sum() == w2.alerts["score"].sum()


def test_only_synthetic_ids(w):
    assert w.alerts["customer"].str.fullmatch(r"SYN-C\d{5}").all()
    assert w.alerts["alert_id"].str.fullmatch(r"ALT-\d+").all()
    assert w.customers["customer"].str.fullmatch(r"SYN-C\d{5}").all()
    row = D.feed_row(1, NOW)
    assert re.fullmatch(r"TRX-\d+", row["txn"]) and row["customer"].startswith("SYN-C")


def test_no_future_alerts_and_bands_match_scores(w):
    assert (w.alerts["ts"] <= w.now).all()
    assert (w.alerts["band"] == w.alerts["score"].map(D.band)).all()


def test_kpis_add_up(w):
    cur, _ = D.window(w, 7)
    k = {x["key"]: x for x in D.kpis(w, 7)}
    assert k["alerts"]["value"] == f"{len(cur):,}"
    assert sum(D.band_counts(cur).values()) == len(cur)


def test_explained_score_adds_up(w):
    cur, _ = D.window(w, 30)
    for c in D.explain_cases(w, cur):
        assert c["base"] + sum(p for *_, p in c["reasons"]) == c["score"]


def test_model_metrics_are_measured(w):
    m = X.model(w, 80)
    c = m["counts"]
    assert c["tp"] + c["fp"] + c["fn"] + c["tn"] == 4000
    assert 0.5 < m["auc"] <= 1.0


def test_indian_money_format():
    assert D.fmt_inr(98765) == "₹98,765"
    assert D.fmt_inr(1234567) == "₹12.35 L"
    assert D.fmt_inr(123456789) == "₹12.35 Cr"


def test_no_laptop_tied_paths():
    for f in HERE.rglob("*.py"):
        if f.parent.name == "tests":
            continue
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"[A-Za-z]:\\\\|/home/|/mnt/|Users\\\\", text), f"fixed path in {f.name}"


def test_every_screen_draws(w):
    for name, _, fn in V.SCREENS:
        ui = HtmlUI()
        fn(ui, V.Ctx(w=w, days=7, bands=["High", "Medium", "Low"], status={a.key: False for a in A.ADDONS}, preview=True))
        html = ui.render()
        assert len(html) > 2000, name


def test_map_files_draw_inside_out_safe():
    """Outer rings must run clockwise, or Plotly floods the map; every state in the data must be on the state map."""
    import json

    def area(r):
        return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(r, r[1:])) / 2
    for name in ("india_states_light.geojson", "india_districts_light.geojson"):
        g = json.loads((HERE / "geo" / name).read_text(encoding="utf-8"))
        for f in g["features"]:
            for poly in f["geometry"]["coordinates"]:
                assert area(poly[0]) < 0, (name, f["id"])
    ids = {f["id"] for f in json.loads((HERE / "geo" / "india_states_light.geojson").read_text(encoding="utf-8"))["features"]}
    assert {s[0] for s in D.STATES} <= ids


def test_ports_do_not_clash():
    ports = [a.port for a in A.ADDONS] + [A.CC_PORT]
    assert len(ports) == len(set(ports))


def test_live_app_runs_every_screen():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(HERE / "cc_app.py"), default_timeout=180).run()
    assert not at.exception
    for name, _, _ in V.SCREENS:
        at.sidebar.radio[0].set_value(name).run()
        assert not at.exception, name
