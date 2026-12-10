# ARGUS Dashboard (click and upload)

Double-click `ARGUS_Dashboard.bat`. A window opens at http://localhost:8765. Load an Excel or CSV file, or press **Demo**.

Exploration mode: nothing is stored, audit-chained or approved. Leads, never verdicts. Real case data only on an approved machine; keep *Show real account IDs* off for screen-shares.

Files: `app.py` (screen), `engine.py` (cleaning and scoring), `charts.py`, `theme.py`, `reference/` (India boundary and centroids), `tests/` (run `python -m pytest tests -q` from this folder).

The scoring uses the same signals and weights as `analysis/score_network.py` (phase3_v3). A test compares the two on the synthetic seed data.
