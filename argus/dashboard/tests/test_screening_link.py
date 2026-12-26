"""Sanctions screening entry, first in the add-on strip along the top of the dashboard. Run from argus/dashboard:  python -m pytest tests -q"""
import sys
from pathlib import Path

DASH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DASH))
import addon_strip  # noqa: E402
import screening_link  # noqa: E402


def test_strip_shows_screening_first_and_sidebar_starts_with_the_file():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(DASH / "app.py"), default_timeout=60).run()
    assert not at.exception
    assert addon_strip.entries()[0] == "Sanctions screening"
    keys = [b.key for b in at.main.button]
    if not screening_link.running():
        assert keys and keys[0] == "scr_start", keys          # the first button in the strip
    assert not [b.key for b in at.sidebar.button if b.key in ("scr_start", "cc_start", "lab_start", "desk_start", "tm_start", "pbi_open")]
    heads = [m.value for m in at.sidebar.markdown]
    assert heads and "Load your file" in next(h for h in heads if h.startswith("###")), heads


def test_links_cover_every_tab():
    assert screening_link.installed()
    assert {k for _, k, _ in screening_link.TABS} == {"review", "tune", "lists", "results", "how"}
    assert screening_link.URL.endswith(":8768")
