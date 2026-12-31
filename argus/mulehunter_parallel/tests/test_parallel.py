"""Checks for the MuleHunter parallel run pane. Synthetic data only."""
import shutil
from pathlib import Path

import pandas as pd
import pytest

import compare as C
import loader as L
import simulated_mh as M

HERE = Path(__file__).resolve().parents[1]


def test_eight_demo_sheets_bundled():
    assert len(L.sample_files()) == 8
    for p in L.sample_files():
        assert (L.KEYS / f"{p.stem}_roles.csv").exists()


def test_argus_scores_are_argus_own(run):
    """The pane's Argus score must be exactly what the dashboard engine gives (Argus is not changed)."""
    E = L.E
    for p in L.sample_files():
        df = L._frame(p.name, p.read_bytes())
        ds = E.prepare(df, E.guess_mapping(df.columns))
        s, _ = E.apply_hub_rule(E.score_accounts(ds.hops, ds.ncrp))
        mine = L.load_sample(p).accounts.set_index("account_id")
        s = s.set_index("account_id")
        assert (mine["argus_score"] - s["mule_hub_score"].reindex(mine.index)).abs().max() < 1e-9
        assert (mine["argus_flag"] == s["is_hub"].reindex(mine.index)).all()


def test_same_input_same_scores():
    p = L.sample_files()[3]
    a1, a2 = M.score(L.load_sample(p).accounts), M.score(L.load_sample(p).accounts)
    assert a1["mh_score"].equals(a2["mh_score"])


def test_scores_in_range_and_have_drivers(run):
    a = run["accounts_scored"]
    assert a["mh_score"].between(0, 100).all() and a["argus_score"].between(0, 100.0001).all()
    assert a["mh_drivers"].str.len().gt(0).all() and a["argus_reasons"].str.len().gt(0).all()


def test_matrix_adds_up(run):
    a = run["accounts_scored"]
    m = run["agreement_matrix"].set_index("Argus")
    assert int(m.values.sum()) == len(a)
    assert set(a["agreement"]) <= set(C.CELLS)


def test_both_kinds_of_disagreement_exist(run):
    q = run["disagreement_queue"]
    assert (q["agreement"] == C.MH_ONLY).any() and (q["agreement"] == C.ARGUS_ONLY).any()
    assert q["check_first"].str.len().gt(0).all()


def test_queue_masks_account_numbers(run):
    q = run["disagreement_queue"]
    assert q["account"].str.match(r"^XXXX\d{4}$").all()


def test_monthly_mi_matches_totals(run):
    a, mi = run["accounts_scored"], run["monthly_mi"]
    assert mi["accounts"].sum() == len(a)
    assert mi["both"].sum() == (a["agreement"] == C.BOTH).sum()
    assert (mi["argus_caught"] + mi["missed_by_argus"] == mi["confirmed_mules"]).all()
    assert (mi["mh_caught"] + mi["missed_by_mh"] == mi["confirmed_mules"]).all()


def test_parallel_run_catches_at_least_each_side(run):
    cc = run["champion_challenger"].set_index("view")
    either = cc.loc["Parallel run: either flags", "confirmed_caught"]
    assert either >= cc["confirmed_caught"].iloc[0] and either >= cc["confirmed_caught"].iloc[1]


def test_noise_off_gives_plain_score():
    w = M.load_weights()
    w["model_noise"] = 0.0
    a = M.score(L.load_sample(L.sample_files()[0]).accounts, w)
    assert (a["mh_noise_points"] == 0).all()


def test_simulated_label_everywhere():
    """Every place that names the score calls it simulated."""
    assert "simulated" in M.LABEL.lower() and "sim" in M.SHORT.lower()
    for f in ["README.md", "docs/HOW_IT_WORKS.md", "mh_app.py", "install/mulehunter_parallel_link.py"]:
        t = (HERE / f).read_text(encoding="utf-8").lower()
        assert "simulated" in t, f
        assert "no public api" in t or f.startswith("install"), f


def test_link_and_undo(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("link_dashboard", HERE / "install" / "link_dashboard.py")
    ld = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ld)
    dash = tmp_path / "dashboard"
    shutil.copytree(HERE.parent / "dashboard", dash, ignore=shutil.ignore_patterns("__pycache__"))
    ld.undo(dash)                                   # the copy starts unlinked, also after Link_Dashboard has been run
    before = (dash / "app.py").read_text(encoding="utf-8")
    ld.link(dash, tmp_path / "bk")
    after = (dash / "app.py").read_text(encoding="utf-8")
    added = [ln for ln in after.split("\n") if ln not in before.split("\n")]
    assert len(added) == 2 and any("import mulehunter_parallel_link" == ln for ln in added)
    assert (dash / "mulehunter_parallel_link.py").exists()
    assert "Already linked" in ld.link(dash, tmp_path / "bk")
    compile(after, "app.py", "exec")
    ld.undo(dash)
    assert (dash / "app.py").read_text(encoding="utf-8") == before
    assert not (dash / "mulehunter_parallel_link.py").exists()


def test_link_sits_under_existing_add_on_rows(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("link_dashboard", HERE / "install" / "link_dashboard.py")
    ld = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ld)
    dash = tmp_path / "dashboard"
    dash.mkdir()
    (dash / "app.py").write_text("import addon_strip\nimport scenario_mi_link\nx = 1\naddon_strip.render(st)\n"
                                 "scenario_mi_link.render(st)  # Scenario MI\nprint('rest')\n", encoding="utf-8")
    ld.link(dash, tmp_path / "bk")
    lines = (dash / "app.py").read_text(encoding="utf-8").split("\n")
    assert lines.index("import mulehunter_parallel_link") == 2
    assert lines[lines.index("scenario_mi_link.render(st)  # Scenario MI") + 1].startswith("mulehunter_parallel_link.render(st)")


def test_same_look_as_the_dashboard():
    """The pane uses the dashboard's own theme file and Streamlit theme, not styles of its own."""
    import look
    import theme
    assert look.T is theme and str(look.T.__file__).replace("\\", "/").endswith("argus/dashboard/theme.py")
    dash = (HERE.parent / "dashboard" / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    mine = (HERE / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert dash.split("[server]")[0] == mine.split("[server]")[0]
    app = (HERE / "mh_app.py").read_text(encoding="utf-8")
    assert "K.apply()" in app and "#2bb3a3" not in app


@pytest.mark.parametrize("source", ["All 8 demo sheets (monthly run)", "One demo sheet"])
def test_app_runs_headless(source):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(HERE / "mh_app.py"), default_timeout=120)
    at.run()
    if source != "All 8 demo sheets (monthly run)":
        at.sidebar.radio[0].set_value(source).run()
    assert not at.exception, at.exception
    assert any("simulated" in c.value.lower() for c in at.caption)
    pages = at.radio(key="page")
    assert len(pages.options) == 6
    for p in pages.options:                       # every page draws without an error
        pages.set_value(p).run()
        assert not at.exception, (p, at.exception)


def test_typology_mi_adds_up(run):
    a, t = run["accounts_scored"], run["typology_mi"]
    assert t["planted_mules"].sum() == a["confirmed_mule"].sum()
    assert t["planted_mules"].sum() + t["other_accounts"].sum() == len(a)
    assert (t["argus_caught"] + t["missed_by_argus"] == t["planted_mules"]).all()
    assert (t["mh_caught"] + t["missed_by_mh"] == t["planted_mules"]).all()
    assert (t["either_caught"] >= t[["argus_caught", "mh_caught"]].max(axis=1)).all()
    cc = run["champion_challenger"].set_index("view")
    assert t["argus_false_flags"].sum() == cc.loc["Argus (champion)", "false_flags"]
    assert t["mh_false_flags"].sum() == cc.loc["MuleHunter-style, simulated (challenger)", "false_flags"]


def test_typology_mi_covers_the_planted_patterns(run):
    t = run["typology_mi"].set_index("typology")
    for name in ["Fan-in hub", "Rapid layering", "Quick cash-out", "Fan-out split", "Dormant or new account burst",
                 "Structuring"]:
        assert t.loc[name, "planted_mules"] > 0, name
    assert t.loc["Ordinary (no typology)", "planted_mules"] == 0


def test_typology_mi_needs_a_key():
    a = C.flags(M.score(L.load_sample(L.sample_files()[0]).accounts)).drop(columns=["typology"])
    assert C.typology_mi(a) is None


def test_no_workbook_in_the_folder():
    """The repository's real-data check treats any new .xlsx under argus/ as possible real data."""
    assert not [p for p in HERE.rglob("*.xls*") if "state" not in p.parts]
    assert "*.xlsx" in (HERE / ".gitignore").read_text(encoding="utf-8")
