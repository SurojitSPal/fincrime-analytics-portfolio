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


def test_live_app_runs_every_screen(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("ARGUS_CC_STATE", str(tmp_path))          # keep the first-run marker out of state/
    at = AppTest.from_file(str(HERE / "cc_app.py"), default_timeout=180).run()
    assert not at.exception
    for name, _, _ in V.SCREENS:
        at.sidebar.radio[0].set_value(name).run()
        assert not at.exception, name


# ------------------------------------------------------------------ search
def test_search_finds_ids_customers_typologies_and_states(w):
    a = w.alerts.iloc[-1]
    assert a["alert_id"] in set(D.search(w.alerts, a["alert_id"].lower())["alert_id"])
    assert (D.search(w.alerts, a["customer"])["customer"] == a["customer"]).all()
    assert len(D.search(w.alerts, "structuring")) > 0
    delhi = D.search(w.alerts, "delhi")
    assert len(delhi) and (delhi["state"] == "NCT of Delhi").all()
    two = D.search(w.alerts, "rajasthan mule")
    assert len(two) and two["state"].eq("Rajasthan").all() and two["typology"].str.contains("mule", case=False).all()


def test_search_card_shows_matches_or_says_none(w):
    ui = HtmlUI()
    V.search_panel(ui, w.alerts, "structuring", w.now, "in the last 60 days")
    html = ui.render()
    assert "Search results" in html and "<mark class='hit'>" in html
    ui = HtmlUI()
    hits = V.search_panel(ui, w.alerts, "zzz-no-such-thing", w.now, "in the last 60 days")
    assert len(hits) == 0 and "No matches" in ui.render()


# ------------------------------------------------------------------ layout checks (sizes that broke on a 1600 px screen)
def test_layout_short_labels_and_compact_tables(w):
    ui = HtmlUI()
    V.overview(ui, V.Ctx(w=w, days=7, bands=["High", "Medium", "Low"], status={}, preview=True))
    html = ui.render()
    names = re.findall(r'<span class="nm" title="([^"]+)"><span class="sw"', html)
    assert names and max(len(n) for n in names) <= 8, names            # donut legends fit on one line
    assert ">Age</th>" in html and '<td class="w">' in html             # short time column, long names cut with …
    assert 'class="ph-r"' in html                                       # card links sit in their own slot beside or under the title
    case = D.explain_cases(w, D.window(w, 7)[0])[0]
    assert len(f"{case['alert_id']} · score {case['score']}") <= 22     # AI drop-down text fits
    css = __import__("cc_theme").PANEL_CSS
    for rule in ("table.tb th, table.tb td", ".lg .row", ".rs .r {", "flex-wrap:wrap"):
        assert rule in css, rule


def test_panel_css_cannot_restyle_the_dashboard():
    import cc_theme as T
    for bad in (".stApp", "[data-testid=\"stSidebar\"]", ".block-container", 'class*="st-key-pnl', ".kpi ", ".foot "):
        assert bad not in T.PANEL_CSS, bad


# ------------------------------------------------------------------ guided tour
def test_tour_points_at_parts_that_exist(w):
    import cc_tour
    for name, _, fn in V.SCREENS:
        ui = HtmlUI()
        fn(ui, V.Ctx(w=w, days=7, bands=["High", "Medium", "Low"], status={}, preview=True))
        html = ui.render()
        steps = cc_tour.steps_for(name)
        assert len(steps) >= 4, name
        for st_ in steps:
            sel = st_["sel"]
            if sel in ("", ".st-key-screen", ".st-key-cc_addons", ".st-key-cc_tour_btn", ".st-key-period_theme"):
                continue                                               # welcome card, left menu and the period box drawn by cc_app
            assert f'st-key-{sel[len(".st-key-"):]}' in html, (name, sel)
            assert len(st_["text"]) < 520, (name, st_["title"])


def test_tour_first_run_is_remembered(tmp_path, monkeypatch):
    import cc_tour
    monkeypatch.setenv("ARGUS_CC_STATE", str(tmp_path))
    assert cc_tour.first_run()
    cc_tour.mark_seen()
    assert not cc_tour.first_run()
    js = cc_tour.script("Command Center")
    assert "http" not in js.replace("http://", "") and "<script>" in js     # no outside script needed


# ------------------------------------------------------------------ Command Center inside the dashboard, from a file
def _dashboard_objects(show_ids=False):
    dash = HERE.parent / "dashboard"
    data = HERE.parent / "data"
    if not (dash / "engine.py").exists() or not (data / "complaint_hops.csv").exists():
        pytest.skip("needs the Argus dashboard and its synthetic seed data next to this folder")
    import pandas as pd
    sys.path.insert(0, str(dash))
    import engine as En
    hops = pd.read_csv(data / "complaint_hops.csv", dtype=object)
    comp = pd.read_csv(data / "complaints.csv", dtype=object)
    ds = En.prepare(hops, En.guess_mapping(hops.columns), comp, En.guess_mapping(comp.columns, En.COMPLAINT_FIELDS))
    scores, alias = En.apply_hub_rule(En.score_accounts(ds.hops, ds.ncrp))
    v = En.build_view(ds, scores, alias, ds.complaints["complaint_id"])
    return ds, scores, alias, v


def test_file_mode_fills_from_the_dashboard_and_masks_ids():
    import cc_file
    ds, scores, alias, v = _dashboard_objects()
    fd = cc_file.build(ds, scores, alias, v, show_ids=False)
    assert len(fd["comp"]) == len(v["complaints"])
    assert set(fd["comp"]["band"]) <= {"High", "Medium", "Low"}
    assert (fd["comp"]["band"] == "High").sum() == int(v["complaints"]["hub_linked"].sum())
    ui = HtmlUI()
    cc_file.overview(ui, fd, {}, source="test file", query="Cmp0001")
    html = ui.render()
    assert "from your file" in html and "Search results" in html
    assert "How High, Medium and Low are decided" in html and "not account tiers" in html
    assert 'class="sp"' not in html.split('class="cck"', 1)[1].split("India risk heatmap")[0]      # no small lines on the cards
    real_ids = set(ds.complaints["complaint_id"].astype(str)) | set(scores["account_id"].astype(str))
    leaked = [x for x in list(real_ids)[:400] if x and f">{x}<" in html]
    assert not leaked, leaked[:5]
    for c in fd["cards"]:
        assert abs(sum(p for *_, p in c["reasons"]) - c["score"]) < 0.01      # the hub score is the sum of its three parts
