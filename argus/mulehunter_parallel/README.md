# ARGUS MuleHunter parallel run (add-on, simulated)

Argus's own hub score side by side with a **MuleHunter-style score (simulated)** on synthetic data: an agreement
matrix, a disagreement queue for analysts, monthly MI (champion / challenger) and typology MI (where each method is weak).

**Read this first.** MuleHunter.AI (RBI Innovation Hub) runs inside each bank on its own data and has no public API.
This pane does not call, copy or integrate it. It shows the design of a parallel run, with a simulated score in
MuleHunter's place. Synthetic data only. Leads, never verdicts.

Argus is not changed. This is a separate folder, `argus/mulehunter_parallel`, that calls the dashboard's own engine
read-only to get Argus's scores.

- Start: double-click `ARGUS_MuleHunter_Parallel.bat` (opens http://127.0.0.1:8780).
- Dashboard link: `install\Link_Dashboard.bat` adds one "MuleHunter parallel run (simulated)" row with a Start/Open
  button under the add-on buttons at the top of the ARGUS dashboard. It adds two lines to `argus/dashboard/app.py`
  and keeps a backup; `install\Unlink_Dashboard.bat` takes exactly those two lines out again.
- Rebuild the saved results: `python run_all.py` (a few seconds).
- Tests: `install\Run_Tests.bat` or `python -m pytest -q tests`.
- How it works and its limits: `docs/HOW_IT_WORKS.md` (also the last tab of the pane).

| File | What it does, in plain words |
|---|---|
| `loader.py` | Opens a file, hands it to the Argus dashboard engine for Argus's score and hub flag, and works out plain facts per account (money in and out, cash-out, fan-out, amounts just under round limits) |
| `simulated_mh.py` | The simulated MuleHunter-style score: one account's behaviour only, weights from `config/simulated_mh_weights.csv`, top 3 drivers per account |
| `compare.py` | The agreement matrix, the disagreement queue (with Argus's network reasons and what to check first), the monthly MI and the typology MI |
| `mh_app.py` | The screens: Side by side, Agreement matrix, Disagreement queue, Monthly MI, Typology MI, How it works and limits |
| `look.py` | The Argus dashboard look: uses the dashboard's own theme file read-only (navy background, panels, gold titles, KPI band, page tabs, chart colours); `.streamlit/config.toml` is the dashboard's theme |
| `run_all.py` | Runs all 8 demo sheets and saves the answers in `results/` as CSV files. The Excel pack goes to `state/`, which git ignores, because the repository's real-data check treats any new .xlsx as possible real data |
| `sample_data/` | The 8 synthetic demo sheets, the Story 7 account profile and the answer keys (planted mule roles) |
| `install/` | The dashboard link, the script that adds it (and takes it out), and the test launcher |

Changes are listed in `argus/CHANGELOG.md`.

Designed by Surojit S Pal; software written with Claude to that design.
