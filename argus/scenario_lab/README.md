# ARGUS Scenario lab

Sandbox for testing TM scenario logic on synthetic data with a known answer key: plant a typology, run a rule,
measure caught / missed / wrongly flagged, tune, save a version, export the spec, send it to AEGIS for sign-off.

- Start: double-click `ARGUS_Scenario_Lab.bat` (opens http://127.0.0.1:8766), or `streamlit run lab_app.py --server.port 8766 --server.address 127.0.0.1`
- Guide: `docs/SCENARIO_LAB_GUIDE.md` · Sources: `docs/SOURCES.md`
- Tests: `python -m pytest tests -q`
- Synthetic data only. It never reads NCRP or any real file.

| File | What it does |
|---|---|
| `typologies.py` | The nine typologies: story, red flags, innocent look-alike, public source |
| `generator.py` | Builds the fictional bank: genuine customers, look-alikes, planted mules, answer key |
| `rules.py` | The eight scenario rules, their measures and conditions; reads `config/scenarios.csv` |
| `lab.py` | Runs a rule and scores it against the answer key; sweep, below-the-line, coverage, stability |
| `versions.py` | Version history with reason, test data and a fingerprint of the settings |
| `spec.py` | Scenario specification (Word, printable page, Markdown) and the AEGIS change record |
| `integrations.py` | Finds THEMIS (tier rules) and AEGIS (approval queue) in the repo |
| `lab_app.py` | The Streamlit app |
