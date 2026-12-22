"""Sanctions screening box at the top of the dashboard sidebar. Run from argus/dashboard:  python -m pytest tests -q"""
import sys
from pathlib import Path

DASH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DASH))
import screening_link  # noqa: E402


def test_sidebar_shows_screening_box_first():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(DASH / "app.py"), default_timeout=60).run()
    assert not at.exception
    keys = [b.key for b in at.sidebar.button]
    if not screening_link.running():
        assert keys and keys[0] == "scr_start", keys          # the first button in the sidebar
    heads = [m.value for m in at.sidebar.markdown]
    assert any("Sanctions screening" in h for h in heads), heads


def test_links_cover_every_tab():
    assert screening_link.installed()
    assert {k for _, k, _ in screening_link.TABS} == {"review", "tune", "lists", "results", "how"}
    assert screening_link.URL.endswith(":8768")
