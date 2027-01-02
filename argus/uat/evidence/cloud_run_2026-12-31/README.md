# Cloud run, 31 Dec 2026: data check and approval flow

Synthetic data only (ARGUS_demo_09_messy.csv and its answer key). Code: GitHub main at 5f95efa plus the unpushed data management add-on (ARGUS_data_management.zip of 31 Dec). Throwaway record folder; demo user ids; passcodes random and never shown.

- `dm_checks.csv`: the 16 scenario checks DM-01 to DM-16, expected and actual. 16 of 16 passed.
- Add-on's own tests (DM-00): 45 passed, 1 failed. The failing test (test_flow_maker_checker_then_dashboard) drives the dashboard, which on today's GitHub copy still lacks the layout tidy and one-settings-box patches the add-on is built on. Marked Blocked; retest after those pushes (expected 46 passed).
- Link_Dashboard: "Linked". The field-completeness patch does not apply to today's GitHub copy for the same reason (DM-18, Blocked).
- dm_app.py opened headless: OPENS (DM-17).
- check_screening.py with the add-on and the UAT folder in place: 8 of 8 checks passed (DM-21).
