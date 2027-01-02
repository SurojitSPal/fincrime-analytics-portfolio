# ARGUS UAT pack

User acceptance testing for Argus and every add-on, on synthetic data with known answers. Prepared 30 Dec 2026.

**Where it stands:** 95 test cases. 71 passed in cloud runs on 30 and 31 Dec 2026, 5 failed, 3 blocked, 16 still to run. Ten defects logged: the High one is fixed by the layout update and retested, D-01, D-02, D-03, D-06, D-07, D-09 and D-10 were fixed on 1 Jan 2027, D-08 (same-day timing on date-only files) is accepted as a known limit and D-05 is still open. Sign-off is pending. Expected scores were re-baselined on 31 Dec: see CHANGE_NOTE.md.

| File | What it is |
|---|---|
| UAT_PLAN.md | Scope, entry and exit criteria, roles (maker, checker, approver), severity, statuses |
| TEST_CASES.md | Every test case: steps, test data, expected (and where it comes from), actual, status |
| DEFECT_LOG.md | Defects and observations with impact, workaround, fix and retest |
| SIGN_OFF.md | Summary, conditions and the sign-off table |
| TEST_CASES.csv, DEFECT_LOG.csv | The same cases and defects as plain tables. The fill-in workbook (ARGUS_UAT_workbook.xlsx) is kept outside the repository, because the real-data check treats any new .xlsx under argus/ as possible real data |
| Run_UAT.bat | Double-click on the laptop: runs every automated case and saves a dated results file |
| runner/ | The checks Run_UAT.bat runs (uat_checks.py compares the engine's output with expected/) |
| expected/story_card_expected.csv | The expected flagged accounts, worked from the written scoring rule (31 Dec) and matching the re-scored story cards |
| evidence/cloud_run_2026-12-30/ | What the cloud run printed, kept as evidence |

**How to run on the laptop:** double-click `Run_UAT.bat` (10 to 15 minutes). Then do the laptop cases in TEST_CASES.md by hand and type each actual result into the workbook's Test cases sheet. The demo-sheet checks read the 8 sheets bundled with the MuleHunter parallel-run pane, so push that pane first.

Expected results always come from something written before the run (story cards, answer keys, README, runbooks), never from the run itself.
