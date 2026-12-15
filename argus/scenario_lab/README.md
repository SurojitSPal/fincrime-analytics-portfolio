# ARGUS Scenario lab

Sandbox for testing TM scenario logic on synthetic data with a known answer key: plant a typology, run a rule,
measure caught / missed / wrongly flagged, tune, save a version, export the spec, send it to AEGIS for sign-off.

- Start: double-click `ARGUS_Scenario_Lab.bat` (opens http://127.0.0.1:8766), or `streamlit run lab_app.py --server.port 8766 --server.address 127.0.0.1`
- Guide: `docs/SCENARIO_LAB_GUIDE.md` · Sources: `docs/SOURCES.md`
- Tests: `python -m pytest tests -q`
- Synthetic data only. It never reads NCRP or any real file.
- Review desk (separate app, http://127.0.0.1:8767): double-click `ARGUS_Review_Desk.bat`, or open a tab from the ARGUS
  dashboard sidebar. Six tabs: Alert review (investigator decisions, precision per rule, THEMIS export), Below-the-line
  (one threshold at a time, estimates from decisions, recommendation), STR drafter (narrative to AEGIS as pending, never
  filed), Tuning memos (one page of evidence per threshold change with the AEGIS sign-off, document only), QC sample (four-eyes
  check of a random sample of closed alerts, pass rates by investigator and scenario), How it works.
  Runbooks: `UPGRADES_RUNBOOK.md`, `MEMO_RUNBOOK.md`, `QC_RUNBOOK.md`.

| File | What it does |
|---|---|
| `typologies.py` | The nine typologies: story, red flags, innocent look-alike, public source |
| `generator.py` | Builds the fictional bank: genuine customers, look-alikes, planted mules, answer key |
| `rules.py` | The eight scenario rules, their measures and conditions; reads `config/scenarios.csv` |
| `lab.py` | Runs a rule and scores it against the answer key; sweep, below-the-line, coverage, stability |
| `versions.py` | Version history with reason, test data and a fingerprint of the settings |
| `spec.py` | Scenario specification (Word, printable page, Markdown) and the AEGIS change record |
| `integrations.py` | Finds THEMIS (tier rules) and AEGIS (approval queue) in the repo |
| `lab_app.py` | The Scenario lab Streamlit app |
| `dispositions.py` | Investigator decisions in a hash-chained file; precision, reasons, tuning from decisions, THEMIS feed |
| `btl.py` | Below-the-line testing one threshold at a time; estimates from decisions; recommendation; BTL sample |
| `str_drafter.py` | STR narrative draft from a true-positive alert; optional guarded AI rephrase (off); sends to AEGIS |
| `memo_pack.py` | Tuning memo per threshold change (lab before/after, decisions, below the line, AEGIS sign-off read only); pack with manifest. CLI: `python memo_pack.py` |
| `qc_sample.py` | Four-eyes QC: stratified random sample of closed alerts, five-point scoring sheet, pass/fail by investigator and scenario, rework list; hash-chained |
| `review_desk_app.py` | The Review desk Streamlit app (the tools above) |
