"""Checks for the scenario merge and the monthly MI (synthetic data only)."""
import hashlib
import json
import os
import runpy
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import overlap as O
import scenario_library

HERE = Path(__file__).resolve().parents[1]
SHIPPED = HERE / "results"           # the results that come with the add-on (built with the full settings)


# ------------------------------------------------------------------ the library is used unchanged
def test_library_copy_is_unchanged():
    for f, sha in scenario_library.VENDOR_SHA256.items():
        assert hashlib.sha256((scenario_library.VENDOR / f).read_bytes()).hexdigest() == sha, f


def test_library_has_200_scenarios():
    assert len(scenario_library.catalogue()) == 200


# ------------------------------------------------------------------ the overlap maths
def test_overlap_measures_on_a_toy_example():
    c = {1: {("a", 1), ("b", 1), ("c", 1), ("d", 1), ("e", 1), ("f", 1)},     # loose rule: 6 cases
         2: {("a", 1), ("b", 1), ("c", 1), ("d", 1), ("e", 1)},               # strict copy: 5 cases, all inside 1
         3: {("x", 1), ("y", 1), ("z", 1), ("w", 1), ("v", 1)}}               # unrelated
    J = O.jaccard(c)
    assert J.loc[1, 2] == pytest.approx(5 / 6)
    fake = {n: {"family": "F06", "trigger_dir": "CR", "trigger_ch": "UPI", "params": {"count": n, "window": "1 hour"}} for n in c}
    M = O.overlap_matrix(c, fake)
    assert M.loc[1, 2] == 1.0 and M.loc[1, 3] == 0.0


def test_complete_linkage_never_chains_weak_links():
    # 1-2 strong, 2-3 strong, 1-3 weak: 1, 2 and 3 must not all end up together
    J = pd.DataFrame([[1, .9, .2], [.9, 1, .8], [.2, .8, 1]], index=[1, 2, 3], columns=[1, 2, 3])
    groups = O.cluster(J, 0.5)
    assert sorted(map(len, groups)) == [1, 2]
    assert [1, 2] in groups


def test_looser_limits():
    cat = {s["no"]: s for s in scenario_library.catalogue()}
    assert O._looser_or_equal(cat[3], cat[4])        # UPI credit 0.5 lakh covers UPI credit 1 lakh
    assert not O._looser_or_equal(cat[4], cat[3])
    assert not O._looser_or_equal(cat[3], cat[5])    # different channel


# ------------------------------------------------------------------ the shipped results
@pytest.mark.skipif(not (SHIPPED / "summary.json").exists(), reason="no shipped results")
def test_shipped_merge_is_50_to_60_and_every_pair_is_above_50():
    s = json.loads((SHIPPED / "summary.json").read_text())
    assert 50 <= s["merged_scenarios"] <= 60
    reg = pd.read_csv(SHIPPED / "merge_register.csv")
    multi = reg[reg.n_originals > 1]
    assert (multi.min_pair_overlap_pct > 50).all()
    m = pd.read_csv(SHIPPED / "original_200_mapping.csv")
    assert m.merged_into.notna().all() and len(m) == 200


# ------------------------------------------------------------------ a fresh small build
def test_every_original_lands_in_exactly_one_merged_scenario(small):
    members = [int(x) for f in small["fin"].members for x in str(f).split(";")]
    assert sorted(members) == list(range(1, 201))


def test_merge_never_adds_alerts_and_counts_add_up(small):
    per = small["per"]
    assert (per.alerts <= per.alerts_before_merge).all()
    assert (per.true_positive_alerts + per.false_positive_alerts == per.alerts).all()
    assert (per.fp_from_lookalikes + per.fp_from_ordinary == per.false_positive_alerts).all()
    assert (per.own_mules_caught <= per.own_mules_planted).all()


def test_every_merged_scenario_has_its_own_typology_and_lookalikes(small):
    fin, acc = small["fin"], small["acc"]
    assert fin.typology_id.is_unique
    planted = acc[acc.role != "genuine"]
    for t in fin.typology_id:
        roles = set(planted[planted.typology == t].role)
        assert {"mule", "lookalike"} <= roles, t
    assert (fin.planted_typology.str.len() > 20).all() and (fin.look_alike.str.len() > 20).all()


def test_register_explains_every_merge(small):
    reg = small["reg"]
    assert (reg.reason.str.len() > 30).all()
    multi = reg[reg.n_originals > 1]
    assert (multi.min_pair_overlap_pct.astype(float) > 50).all()


def test_library_months_match(small):
    lib, per = small["lib"], small["per"]
    assert len(lib) == 2
    assert lib.alerts.sum() == per.alerts.sum()
    assert ((lib.precision_pct.astype(float) >= 0) & (lib.precision_pct.astype(float) <= 100)).all()


def test_no_real_looking_data(small):
    acc = small["acc"]
    assert acc.account_id.str.startswith("A_M_").all()


# ------------------------------------------------------------------ dashboard link
APP = '''import streamlit as st
import powerbi_link
import tm_alerts_link

sb = st.sidebar
if True:
    powerbi_link.render(sb)
    tm_alerts_link.render(sb)
st.write("hi")
'''


def test_link_dashboard_adds_one_card_and_undo_restores(tmp_path):
    sys.path.insert(0, str(HERE / "install"))
    import link_dashboard as L
    dash, bk = tmp_path / "dashboard", tmp_path / "bk"
    dash.mkdir()
    (dash / "app.py").write_text(APP, encoding="utf-8")
    assert L.link(dash, bk).startswith("Linked")
    a = (dash / "app.py").read_text(encoding="utf-8")
    assert a.count("import scenario_mi_link") == 1 and a.count("scenario_mi_link.render(sb)") == 1
    assert a.index("import scenario_mi_link") > a.index("import tm_alerts_link")
    assert "    scenario_mi_link.render(sb)" in a                         # same indent as the card above it
    compile(a, "app.py", "exec")
    assert (dash / "scenario_mi_link.py").exists()
    assert L.link(dash, bk).startswith("Already")
    assert L.undo(dash, bk).startswith("Undone")
    assert (dash / "app.py").read_text(encoding="utf-8") == APP
    assert not (dash / "scenario_mi_link.py").exists()


STRIP_APP = '''import streamlit as st
import tm_alerts_link
import addon_strip

st.set_page_config(layout="wide")
addon_strip.render(st)
st.title("ARGUS")
'''


def test_link_dashboard_sits_under_the_addon_strip(tmp_path):
    sys.path.insert(0, str(HERE / "install"))
    import link_dashboard as L
    dash, bk = tmp_path / "dashboard", tmp_path / "bk"
    dash.mkdir()
    (dash / "app.py").write_text(STRIP_APP, encoding="utf-8")
    assert L.link(dash, bk).startswith("Linked")
    a = (dash / "app.py").read_text(encoding="utf-8")
    assert a.index("scenario_mi_link.render(st)") > a.index("addon_strip.render(st)")
    assert a.index("import scenario_mi_link") > a.index("import addon_strip")
    compile(a, "app.py", "exec")
    assert L.undo(dash, bk).startswith("Undone")
    assert (dash / "app.py").read_text(encoding="utf-8") == STRIP_APP


def test_link_dashboard_refuses_unknown_app(tmp_path):
    sys.path.insert(0, str(HERE / "install"))
    import link_dashboard as L
    dash = tmp_path / "d"
    dash.mkdir()
    (dash / "app.py").write_text("print('no cards')\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        L.link(dash, tmp_path / "bk")
    assert (dash / "app.py").read_text() == "print('no cards')\n"


# ------------------------------------------------------------------ the app's screens run (with a stand-in streamlit)
@pytest.mark.parametrize("pane", ["Monthly MI", "Trends", "Merge register", "Merged scenarios", "How it works"])
@pytest.mark.parametrize("typed", ["", "40"])
def test_app_panes_run(small, monkeypatch, pane, typed):
    sys.path.insert(0, str(Path(__file__).parent))
    import stub_streamlit
    monkeypatch.setitem(sys.modules, "streamlit", stub_streamlit.st)
    monkeypatch.setenv("STUB_PANE", pane)
    monkeypatch.setenv("STUB_TEXT", typed)
    runpy.run_path(str(HERE / "mi_app.py"), run_name="__main__")
