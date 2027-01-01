"""Home screen visuals (visuals.py) are display only: they draw numbers the view already holds."""
from __future__ import annotations

import sys
from pathlib import Path

DASH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DASH))
sys.path.insert(0, str(DASH / "tests"))
import charts as C  # noqa: E402
import visuals as V  # noqa: E402
from test_hub_map import _view  # noqa: E402


def test_tier_counts_match_the_hub_tiers_chart():
    v = _view()
    tiers = V.tier_counts(v)
    fig = C.hub_tiers(v)
    assert list(fig.data[0].y) == tiers[::-1] and sum(tiers) == len(v["hubs"])
    assert f"{sum(tiers):,}" in V.tier_gauge(tiers)


def test_mini_charts_draw_from_the_view():
    v = _view()
    months = V.monthly_counts(v)
    assert sum(months) == v["complaints"]["reported"].notna().sum()
    assert V.spark(months, "#fff").startswith("<svg") and V.spark([1], "#fff") == ""
    assert V.bars([1, 2, 3], "#fff", labels=["a", "b", "c"]).count('class="mb-c"') == 3
    assert "UPI" in V.split_bar([("UPI", 3, "#fff"), ("IMPS", 1, "#000")])
    m = V.india_map(v)
    assert m.startswith("<svg") and m.count("<path") >= 20
    assert V.top_states_list(v).count('class="ts"') == 3
    assert "<span>State</span><span>Hub-linked complaints</span>" in V.top_states_list(v)


def test_every_home_look_and_split_style_draws(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import home
    from test_hub_map import SEED
    monkeypatch.setenv("ARGUS_TEST_FILE", str(SEED / "complaint_hops.csv"))
    at = AppTest.from_file(str(DASH / "app.py"), default_timeout=180).run()
    assert not at.exception and at.radio(key="page").value == "🏠 Home"
    assert at.session_state["home_look"] == "Split"                  # his pick: Home opens on Split
    assert at.session_state["home_split"] == "Map left"              # in the Map left style
    for look in home.LOOKS:
        at.session_state["home_look"] = look
        at.run()
        assert not at.exception, look
    for style in home.SPLIT_STYLES:
        at.session_state["home_split"] = style
        at.run()
        assert not at.exception, style
        assert len([b for b in at.button if b.key and b.key.startswith("go_")]) == 9


def test_sidebar_has_no_screen_fit_or_district_toggle_and_warns_on_real_ids(monkeypatch):
    from streamlit.testing.v1 import AppTest
    from test_hub_map import SEED
    monkeypatch.setenv("ARGUS_TEST_FILE", str(SEED / "complaint_hops.csv"))
    at = AppTest.from_file(str(DASH / "app.py"), default_timeout=180).run()
    assert not at.exception
    assert not any(r.label == "Screen fit" for r in at.radio)
    assert not any("District dots" in t.label or "district dots" in t.label for t in at.toggle)
    md = lambda: " ".join(m.value for m in at.markdown)
    assert "Account IDs are masked" in md() and "Real account IDs are visible" not in md()
    at.toggle(key="show_ids").set_value(True).run()
    assert not at.exception
    assert "Real account IDs are visible" in md() and "Real account IDs are on screen" in md()


def test_ranked_states_carry_numbered_badges_on_the_map():
    v = _view()
    for n in (3, 5, 10):
        m = V.india_map(v, top=n)
        ranked = C.hotspot_states(v, "hub_linked", n)
        assert m.count('class="rk"') == len(ranked)
        for rk, st in zip(ranked["rank"], ranked["state"]):
            assert f"<title>{int(rk)}. {st}</title>" in m


def test_trend_reads_plainly_on_a_short_file_and_grid_runs_green_to_red():
    import pandas as pd
    import charts as C
    import panels as P
    v = _view()
    c = v["complaints"].dropna(subset=["reported"]).head(40).copy()
    c["reported"] = pd.Timestamp("2026-11-02") + pd.to_timedelta([i % 10 for i in range(len(c))], unit="D")
    fig = P.month_trend({**v, "complaints": c}, "lakh")
    assert [t.type for t in fig.data] == ["bar", "bar"] and len(fig.data[0].x) == 10
    assert sum(fig.data[0].y) == len(c) and "40 complaints" in fig.layout.title.text
    assert fig.layout.yaxis.range[0] == 0 and fig.layout.yaxis2.range[0] == 0
    assert P.period_label(fig.data[0].customdata[0]) == "02 Nov 2026"
    assert P.period_label("2026-11-01|2026-11-30") == "Nov 2026"
    scale = C.traffic_scale(5)
    assert scale[0][1] == scale[1][1] and scale[-1] == [1.0, "#E5383B"] and scale[2][1] == "#2ECC71"
