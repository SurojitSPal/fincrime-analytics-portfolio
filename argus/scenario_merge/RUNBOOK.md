# RUNBOOK: ARGUS scenario merge and monthly Scenario MI

Built and tested in the cloud on 28 Dec 2026, on synthetic data only, and pushed to GitHub (fincrime-analytics-portfolio, main branch) as one new folder, `argus/scenario_merge`.
The Argus TM scenario library (argus/tm_alerts), the dashboard and the rest of ARGUS are not changed by the push.

## What you get
- **The 200 scenarios of the Argus TM scenario library merged into 58.** Every group's members all overlap above 50% on a 61-day synthetic bank (overlap = share of the smaller scenario's cases also raised by the other, as you chose). 4 scenarios stayed as they were. Reasons: `results/merge_register.csv` and the Merge register pane.
- **Each of the 58 has its own planted typology** (T-M01 to T-M58) **and its own innocent look-alike**, planted every month in a second six-month bank (Jul to Dec 2026).
- **Monthly Scenario MI** in its own pane (port 8779): alerts, alerts the 200 would have raised, true and false positives, precision, planted-mule hit rate, trend by month, review flags you type yourself, Excel and CSV downloads.
- **A direct link from the main ARGUS dashboard**: one Start/Open row under the add-on buttons at the top, added by a script that keeps a backup and can undo.

## Steps on your laptop (about 10 minutes)
1. In GitHub Desktop, open fincrime-analytics-portfolio and press **Fetch origin**, then **Pull origin**. The new folder `argus\scenario_merge` appears.
2. Double-click `argus\scenario_merge\install\Run_Tests.bat`. Expect a last line like `25 passed` (about 1 minute). If anything fails, send me the screen.
3. Double-click `argus\scenario_merge\ARGUS_Scenario_MI.bat`. The Scenario MI opens at http://127.0.0.1:8779. Results are already built, so it opens straight away.
4. Double-click `argus\scenario_merge\install\Link_Dashboard.bat`. It should say "Linked". Close and reopen the ARGUS dashboard: a **Scenario MI (monthly)** row with Start or Open sits under the add-on buttons.
   - This changes two lines in `argus\dashboard\app.py` and adds `argus\dashboard\scenario_mi_link.py`. Commit and push those in GitHub Desktop if you want the link in the repo too.
   - To take it out again: `install\Unlink_Dashboard.bat`.
5. Optional: in the app's sidebar, **Rebuild the test data > Rebuild now** (3 to 5 minutes). Same seeds give the same 58.

## Settled with you
- Overlap measure: share of the smaller scenario's cases (58 scenarios), 28 Dec.
- Review flags: empty by default; you type the precision, hit-rate and alert-jump limits.
