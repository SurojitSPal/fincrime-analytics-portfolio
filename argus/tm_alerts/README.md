# ARGUS TM alerts (demo)

A demo of how a transaction monitoring alert is born and analysed, on a fictional bank:
**alert engine (200 scenarios) → mock case manager alert list → export → TM analytics dashboard → MIS report.**
Demo only: never connect it to a live server. No real bank, account, person or rule.

- Own app on http://127.0.0.1:8772, started with `ARGUS_TM_Alerts.bat`; one "TM alerts (demo)" card in the ARGUS dashboard sidebar (`install\Link_Dashboard.bat`).
- Demo login first: Employee ID **123**, password **123** (made up for the demo, not real security). The top right then says "Hello Mr. 123", with Logout.
- Pages: Start here (walkthrough), 1 Alert engine, 2 Case manager (mock), 3 TM analytics dashboard, 4 MIS report; Analyst desk: Dashboard (numbers in charts only), Alert consolidated, Alert investigation, Threshold watch; How it works, Audit trail.
- Threshold watch: press + to add a row, pick a scenario, type any of number of alerts, amount and minutes, press Start; the row tells you when one limit is reached first, and you can raise a prevention alert.
- Alerts that break the limits you entered are shaded red, with the reason, in the case manager, Alert consolidated and Alert investigation.
- Nothing is pre-filled: the analyst types the alert count, number of accounts, amount and each window in minutes.
- Same packages as the ARGUS dashboard (streamlit, plotly, pandas, numpy, openpyxl). Word report needs python-docx (optional).
- Files: `world.py` fictional bank · `scenarios.py` the 200 scenarios · `engine.py` alert engine · `casemgr.py` alert list and export · `analytics.py` dashboard sums · `mis.py` report · `store.py` records and audit trail · `tm_app.py` screens.
- Folders made at run time and ignored by git: `data/`, `state/`, `exports/`, `reports/`.

Test: `python -m pytest -q tests` (39 tests, temporary data). Design notes: `docs/HOW_IT_WORKS.md`.

For the ARGUS Hub, add this entry to `hub/parts.py` (group "report" or "investigate"):

```python
Part("tm_alerts", "TM alerts (demo)", "report",
     "Alert engine, mock case manager, TM analytics dashboard and MIS report on a fictional bank.",
     "web", "argus/tm_alerts", "tm_app.py", 8772),
```
