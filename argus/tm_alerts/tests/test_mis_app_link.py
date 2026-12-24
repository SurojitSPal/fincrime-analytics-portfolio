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


S = {"burst_count": 100, "burst_minutes": 300, "spread_accounts": 20, "spread_minutes": 300,
     "value_amount": 500_000, "value_minutes": 1440, "normal_times": 3, "normal_min": 10}


def _view(world):
    df, _, _ = A.normalise(C.screen(C.with_status(world["alerts"])))
    return df


def test_mis_report_files_and_summary(world):
    out = M.make(_view(world), dict(S))
    assert out["html"].exists() and out["xlsx"].exists()
    assert "MIS report" in out["html"].read_text(encoding="utf-8")
    assert any("100 or more alerts" in p for p in out["summary"])
    assert any("20 or more different accounts" in p for p in out["summary"])
    assert "300 minutes" in out["facts"]["settings_line"]


def test_mis_with_nothing_entered_says_not_run(world):
    out = M.make(_view(world), store.empty_settings())
    assert sum("not run" in p for p in out["summary"]) == 3
    assert "Burst: not set" in out["facts"]["settings_line"]
    if M.docx_available():
        assert out["docx"].exists()


def test_settings_change_the_numbers(world):
    df = _view(world)
    a = M.build_facts(df, {**S, "burst_count": 100})
    b = M.build_facts(df, {**S, "burst_count": 1000})
    assert a["burst_scenarios_count"] > b["burst_scenarios_count"]


def test_ai_facts_have_no_account_or_alert_ids(world):
    p = M.save_ai_facts(M.build_facts(_view(world), dict(S)))
    txt = p.read_text(encoding="utf-8")
    assert "A_F_" not in txt and "RDE-" not in txt and "Account A" in txt
    assert M.read_ai_summary() is None
    (p.parent / M.AI_SUMMARY).write_text("Test summary.", encoding="utf-8")
    assert M.read_ai_summary() == "Test summary."


def _app(page):
    from streamlit.testing.v1 import AppTest
    os.environ["ARGUS_TM_PAGE"] = page
    at = AppTest.from_file(str(HERE / "tm_app.py"), default_timeout=180)
    at.session_state["tm_user"] = "123"
    at.run()
    return at


def test_login_works_and_greets(world):
    from streamlit.testing.v1 import AppTest
    os.environ["ARGUS_TM_PAGE"] = "start"
    at = AppTest.from_file(str(HERE / "tm_app.py"), default_timeout=180)
    at.run()
    assert any("Analyst login" in m.value for m in at.markdown)
    at.text_input[0].input("123")
    at.text_input[1].input("999")
    at.button[0].click().run()
    assert any("not right" in e.value for e in at.error) and "tm_user" not in at.session_state
    at.text_input[0].input("123")
    at.text_input[1].input("123")
    at.button[0].click().run()
    assert not at.exception and at.session_state["tm_user"] == "123"
    assert any("Hello Mr. 123" in m.value for m in at.markdown)
    [b for b in at.button if b.label == "Logout"][0].click().run()
    assert "tm_user" not in at.session_state


def test_threshold_watch_page_notifies(world):
    at = _app("watch")
    [b for b in at.button if "Add row" in b.label][0].click().run()
    assert not at.exception
    sb = [s for s in at.selectbox if s.placeholder == "choose a scenario"][0]
    sb.set_value("SCN 79: Scenario 79").run()
    boxes = [t for t in at.text_input if t.placeholder == "type"]
    boxes[0].input("50").run()                                    # 50 alerts ...
    boxes = [t for t in at.text_input if t.placeholder == "type"]
    boxes[2].input("120").run()                                   # ... or 120 minutes
    at.session_state["live_clock"] = pd.Timestamp("2026-12-12 13:00")
    at.run()
    [b for b in at.button if b.label == "Start"][0].click().run()
    at.session_state["live_clock"] = pd.Timestamp("2026-12-12 15:00")
    at.run()
    assert not at.exception
    assert any("reached" in e.value for e in at.error)            # the surge hits 50 alerts inside 2 hours
    [b for b in at.button if b.label == "Raise prevention alert"][0].click().run()
    import watch as WT
    assert WT.prevention_alerts() and WT.prevention_alerts()[-1]["scenario"] == "SCN 79: Scenario 79"


def test_every_page_loads(world):
    for page in ("start", "engine", "case-manager", "analytics", "mis", "dashboard", "consolidated", "investigation",
                 "watch", "how", "audit"):
        at = _app(page)
        assert not at.exception, (page, [e.value for e in at.exception])


def test_case_manager_export_then_dashboard(world):
    at = _app("case-manager")
    [b for b in at.button if "Export this list" in b.label][0].click().run()
    assert not at.exception and any("Exported" in s.value for s in at.success)
    at = _app("analytics")
    assert not at.exception
    assert any("Enter" in i.value for i in at.info)              # nothing filled in: the panels ask for values
    assert [m.value for m in at.metric if m.label == "Bursts"] == ["not set"]
    for key, v in (("in_burst_count", 100), ("in_burst_minutes", 300), ("in_spread_accounts", 20),
                   ("in_spread_minutes", 300), ("in_value_amount", 500_000), ("in_value_minutes", 1440)):
        at.number_input(key=key).set_value(v)
    at.run()
    assert not at.exception
    vals = {m.label: m.value for m in at.metric}
    assert vals["Bursts"] != "not set" and vals["Account spread"] != "not set" and vals["High value"] != "not set"


def test_mis_page_makes_report(world):
    at = _app("mis")
    df = _view(world)
    at.session_state["tm_view"] = (df, df.created_on.min().floor("D"), df.created_on.max().ceil("D"))
    at.session_state["tm_settings"] = dict(S)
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
