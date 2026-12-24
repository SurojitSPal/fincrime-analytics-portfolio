import json
import os
import shutil
from pathlib import Path

import pandas as pd

import analytics as A
import casemgr as C
import mis as M
import store

HERE = Path(__file__).resolve().parents[1]


def _view(world):
    df, _, _ = A.normalise(C.screen(C.with_status(world["alerts"])))
    return df


def test_mis_report_files_and_summary(world):
    out = M.make(_view(world), store.settings())
    assert out["html"].exists() and out["xlsx"].exists()
    assert "MIS report" in out["html"].read_text(encoding="utf-8")
    assert any("100 or more alerts" in p for p in out["summary"])
    if M.docx_available():
        assert out["docx"].exists()


def test_settings_change_the_numbers(world):
    df = _view(world)
    a = M.build_facts(df, {**store.settings(), "burst_count": 100})
    b = M.build_facts(df, {**store.settings(), "burst_count": 1000})
    assert a["burst_scenarios_count"] > b["burst_scenarios_count"]


def test_ai_facts_have_no_account_or_alert_ids(world):
    p = M.save_ai_facts(M.build_facts(_view(world), store.settings()))
    txt = p.read_text(encoding="utf-8")
    assert "FAC" not in txt and "ALT" not in txt and "Account A" in txt
    assert M.read_ai_summary() is None
    (p.parent / M.AI_SUMMARY).write_text("Test summary.", encoding="utf-8")
    assert M.read_ai_summary() == "Test summary."


def _app(page):
    from streamlit.testing.v1 import AppTest
    os.environ["ARGUS_TM_PAGE"] = page
    at = AppTest.from_file(str(HERE / "tm_app.py"), default_timeout=180)
    at.run()
    return at


def test_every_page_loads(world):
    for page in ("start", "engine", "case-manager", "analytics", "mis", "how", "audit"):
        at = _app(page)
        assert not at.exception, (page, [e.value for e in at.exception])


def test_case_manager_export_then_dashboard(world):
    at = _app("case-manager")
    [b for b in at.button if "Export this list" in b.label][0].click().run()
    assert not at.exception and any("Exported" in s.value for s in at.success)
    at = _app("analytics")
    assert not at.exception
    labels = [m.label for m in at.metric]
    assert "Alerts" in labels and any(lb.startswith("Bursts") for lb in labels)
    at.number_input[0].set_value(1000).run()                    # analyst raises the burst count
    assert not at.exception


def test_mis_page_makes_report(world):
    at = _app("mis")
    df = _view(world)
    at.session_state["tm_view"] = (df, df.created_on.min().floor("D"), df.created_on.max().ceil("D"))
    at.run()
    [b for b in at.button if "Make the MIS report" in b.label][0].click().run()
    assert not at.exception


def _fake_dashboard(tmp_path, with_triage=False):
    dash = tmp_path / "argus" / "dashboard"
    tm = tmp_path / "argus" / "tm_alerts"
    dash.mkdir(parents=True)
    shutil.copytree(HERE / "install", tm / "install")
    app = "import lab_link\nimport powerbi_link\n\nsb = st.sidebar\npowerbi_link.render(sb)  # x\n"
    if with_triage:
        app = app.replace("import powerbi_link\n", "import powerbi_link\nimport triage_link\n") + "triage_link.render(sb)  # t\n"
    (dash / "app.py").write_text(app, encoding="utf-8")
    (dash / "ARGUS_Dashboard.bat").write_bytes(b'@echo off\r\nstart "" msedge --app=http://localhost:8765\r\n')
    return dash, tm


def test_link_and_undo(tmp_path, monkeypatch):
    import importlib.util
    for triage in (False, True):
        d = tmp_path / str(triage)
        dash, tm = _fake_dashboard(d, triage)
        spec = importlib.util.spec_from_file_location("ld", tm / "install" / "link_dashboard.py")
        ld = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ld)
        before = (dash / "app.py").read_text()
        assert ld.link(dash).startswith("Linked")
        a = (dash / "app.py").read_text()
        assert "import tm_alerts_link" in a and "tm_alerts_link.render(sb)" in a
        assert a.index("tm_alerts_link.render") > a.index("triage_link.render" if triage else "powerbi_link.render")
        assert b"8772" in (dash / "ARGUS_Dashboard.bat").read_bytes() and b"\r\n" in (dash / "ARGUS_Dashboard.bat").read_bytes()
        assert (dash / "tm_alerts_link.py").exists()
        assert ld.link(dash).startswith("Already")
        assert ld.undo(dash).startswith("Undone")
        assert (dash / "app.py").read_text() == before and not (dash / "tm_alerts_link.py").exists()
