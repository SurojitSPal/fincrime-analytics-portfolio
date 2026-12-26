"""Hub map & details tab: map zones and lines, the score breakdown, tiers, the money bars and the greyed outbound columns.
Fictional seed data only (argus/data)."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

DASH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DASH))
import charts as C  # noqa: E402
import engine  # noqa: E402

SEED = DASH.parent / "data"
if not (SEED / "complaint_hops.csv").exists():  # cloud scratch layout
    SEED = DASH.parent / "data_seed"


def _view(drop_sender=False):
    hops = pd.read_csv(SEED / "complaint_hops.csv", dtype=object)
    comps = pd.read_csv(SEED / "complaints.csv", dtype=object)
    m = engine.guess_mapping(hops.columns)
    if drop_sender:
        m["from_account"] = None
    ds = engine.prepare(hops, m, comps, engine.guess_mapping(comps.columns, engine.COMPLAINT_FIELDS))
    s, alias = engine.apply_hub_rule(engine.score_accounts(ds.hops))
    return engine.build_view(ds, s, alias, ds.complaints["complaint_id"])


def test_bubble_map_has_lines_zone_log_axis_and_score_colourbar():
    v = _view()
    fig = C.hub_bubble(v, score_line=60, complaint_line=50, log_x=True)
    L = fig.layout
    assert L.xaxis.type == "log"
    assert any("Priority triage zone" in (a.text or "") for a in L.annotations)
    dashed = [s for s in L.shapes if s.type == "line" and s.line.dash == "dash"]
    assert {s.x0 for s in dashed if s.x0 == s.x1} == {50} and {s.y0 for s in dashed if s.y0 == s.y1} == {60}
    assert fig.data[0].marker.colorbar.title.text == "Hub score"
    assert (fig.data[0].x > 0).all()                          # log axis: hubs with no complaint in view are not plotted
    lin = C.hub_bubble(v, log_x=False)
    assert lin.layout.xaxis.type == "linear"
    hl = C.hub_bubble(v, highlight=v["hubs"].iloc[0]["account_id"])
    assert len(hl.data) == 2 and hl.data[1].text[0].startswith("▶")


def test_score_breakdown_uses_the_scorers_own_parts():
    v = _view()
    h = v["hubs"]
    parts = h["sig_fan_in"] + h["sig_complaints"] + h["sig_velocity"]
    assert ((parts - h["mule_hub_score"]).abs() < 1e-9).all()
    fig = C.hub_score_parts(v)
    names = [t.name for t in fig.data if t.type == "bar"]
    assert names == ["Complaint volume (of 40)", "Unique senders (of 40)", "Pass-through speed (of 20)"]
    assert len(fig.data[0].y) == 5
    pick = h.sort_values("mule_hub_score").iloc[0]["account_id"]          # lowest hub: shown first when selected
    sel = C.hub_score_parts(v, selected=pick)
    assert sel.data[0].y[-1].startswith("▶")


def test_tiers_count_every_hub_once():
    v = _view()
    fig = C.hub_tiers(v)
    assert sum(fig.data[0].y) == len(v["hubs"])
    s = v["hubs"]["mule_hub_score"]
    assert list(fig.data[0].y) == [int((s < 50).sum()), int(((s >= 50) & (s < 75)).sum()), int((s >= 75).sum())]


def test_money_bars_add_sent_on_only_when_the_file_has_an_outbound_trail():
    v = _view()
    assert C.has_outbound(v["hubs"])
    fig = C.hub_money_bars(v)
    assert [t.name for t in fig.data] == ["Received", "Sent on"] and len(fig.data[0].y) <= 10
    vals = list(fig.data[0].x)
    assert vals == sorted(vals)                                          # largest at the top of a horizontal bar chart
    v2 = _view(drop_sender=True)
    assert not C.has_outbound(v2["hubs"])
    assert [t.name for t in C.hub_money_bars(v2).data] == ["Received"]


def test_hub_tab_renders_and_greys_outbound_columns_when_missing(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    hops = pd.read_csv(SEED / "complaint_hops.csv", dtype=object)
    sender = engine.guess_mapping(hops.columns)["from_account"]
    f = tmp_path / "synthetic_no_sender.csv"
    hops.drop(columns=[sender]).to_csv(f, index=False)
    monkeypatch.setenv("ARGUS_TEST_FILE", str(f))
    at = AppTest.from_file(str(DASH / "app.py"), default_timeout=180)
    at.run()
    at.radio(key="page").set_value("🗺️ Hub map & details").run()
    assert not at.exception
    md = " ".join(m.value for m in at.markdown)
    assert "How to read this" in md and "Outbound trail not in file" in md
    assert at.toggle(key="hub_log").value is True
    assert at.number_input(key="hub_score_line").value == 60 and at.number_input(key="hub_comp_line").value == 50
