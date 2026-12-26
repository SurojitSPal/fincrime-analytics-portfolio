"""Power BI MI report entry in the add-on strip along the top of the dashboard. Run from argus/dashboard:  python -m pytest tests -q"""
import sys
from pathlib import Path

DASH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DASH))
import powerbi_link  # noqa: E402


def test_strip_shows_power_bi_entry():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(DASH / "app.py"), default_timeout=60).run()
    assert not at.exception
    keys = [b.key for b in at.main.button]
    assert "pbi_open" in keys, keys


def test_report_files_present_and_safe_off_windows():
    assert powerbi_link.installed()
    if sys.platform != "win32":
        ok, msg = powerbi_link.open_report()
        assert not ok and "Windows" in msg
    assert powerbi_link.built_on() is None or "synthetic complaints" in powerbi_link.built_on()
