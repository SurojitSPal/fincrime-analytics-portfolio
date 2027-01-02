# Cloud run, 30 Dec 2026: evidence

What the UAT cloud run printed, kept as it came out. Synthetic data only. Code: GitHub main at 5f95efa plus the unpushed MuleHunter parallel-run pane.

- `demo_checks.csv`: the 25 demo-sheet checks (DASH-01 to DASH-22, DET-01 to DET-08) with expected and actual.
- `UAT_RUN_20261230_0936.txt`: the full one-click run. Two things changed in the runner after it: the labels SCR-02, ING-02b, SCR-03 and RD-01 were renamed to match TEST_CASES.md (SCR-04, ING-02, SCR-02, SL-02), and the two AEGIS tests that need the optional paid tool are now left out (defect D-03), so AEGIS shows 39 passed instead of "1 error". Its "7 of 8" for the screening check is defect D-05 (the pane's workbook was in that copy).
- `governance_db_tests.txt` and `governance_phase5_apply.log`: the PostgreSQL cases GOV-01 to GOV-10 and TH-02.
- `screens_opened_headless.txt`: each screen opened with Streamlit AppTest.
- `pytest_*.txt`: the last lines of each add-on's test run.
- `mulehunter_*.csv`: the pane's per-sheet and typology results (MH-03, MH-04).
