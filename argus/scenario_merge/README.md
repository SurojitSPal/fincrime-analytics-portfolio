# ARGUS Scenario merge and monthly Scenario MI (add-on)

Takes the 200 scenarios of the Argus TM scenario library (argus/tm_alerts), measures how much they overlap on a synthetic bank, merges every group whose members all overlap above 50%, and shows the merged library's performance month by month in its own pane.
**Synthetic data only.** The library and the rest of ARGUS are not changed: this is a separate folder, `argus/scenario_merge`.

- Start: double-click `ARGUS_Scenario_MI.bat` (opens http://127.0.0.1:8779). Results come pre-built in `results/`.
- Dashboard link: `install\Link_Dashboard.bat` adds one "Scenario MI (monthly)" row with a Start/Open button under the add-on buttons at the top of the ARGUS dashboard (backup kept; `install\Unlink_Dashboard.bat` undoes it).
- Rebuild everything: `python pipeline.py` (about 3 to 5 minutes), or the Rebuild button in the app.
- Tests: `install\Run_Tests.bat` or `python -m pytest -q tests`.
- How it works and the design choices: `docs/HOW_IT_WORKS.md`.

| File | What it does, in plain words |
|---|---|
| `scenario_library.py` | Opens the library's 200 scenarios and alert engine from a frozen copy in `vendor/tm_library/` (never edited; a test checks its fingerprint) and tells you if the library has changed since |
| `bank.py` | Builds a fictional bank and plants mules and innocent look-alikes for any scenario pattern, with an answer key |
| `overlap.py` | Turns alerts into cases (one account on one day), measures overlap between every pair of scenarios, merges groups above 50%, writes the merge register |
| `mi.py` | Builds the six-month bank with one typology per merged scenario and counts the monthly MI |
| `pipeline.py` | Runs all of the above in order and saves the answers in `results/` (plus one Excel pack) |
| `mi_app.py` | The Scenario MI screens: Monthly MI, Trends, Merge register, Merged scenarios, How it works |
| `install/` | The dashboard card, the script that adds it (and undoes it), and the test launcher |

`results/` (kept in git): `merged_scenarios.csv`, `merge_register.csv`, `original_200_mapping.csv`, `overlap_pairs.csv`, `mi_monthly_by_scenario.csv`, `mi_monthly_library.csv`, `planted_typologies.csv`, `summary.json`, `Scenario_MI_pack.xlsx`.
`data/` and `state/` are made at run time and ignored by git.
