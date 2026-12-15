# ARGUS Scenario lab · runbook

Built 15 Dec 2026. Tested in the cloud on synthetic data only. **Not committed and not pushed.**

## What it is
A new app beside the ARGUS dashboard: `argus/scenario_lab/`. It plants nine mule typologies (with innocent look-alikes) in a
fictional bank, runs eight scenario rules, and scores every alert against the answer key: caught, missed with the reason,
wrongly flagged, also caught. Then: threshold sweeps (also per segment), below-the-line test, coverage across all typologies,
stability on fresh data, version history, scenario spec export, and sign-off through AEGIS.

The ARGUS dashboard (`argus/dashboard/`) is untouched. The lab never reads NCRP or any real file.

## THEMIS and AEGIS
- **THEMIS**: the lab reads the tier rules (yield, capture, below-the-line at 70%) from `themis/tuning/metrics.py` in the repo, so the scores match THEMIS exactly. Nothing in THEMIS is changed.
- **AEGIS**: "Send to AEGIS for sign-off" puts a `scenario_change` item in the AEGIS approval queue (`aegis_data/`), made by `agent:scenario_lab`, needing owner and reviewer. Approving stays yours, in the AEGIS approval screen. Nothing in AEGIS is changed.

## Copy to your PC
1. Unzip `argus_scenario_lab.zip`. Copy the `scenario_lab` folder into `Documents\GitHub\fincrime-analytics-portfolio\argus\`, next to `dashboard`.
2. Double-click `argus\scenario_lab\ARGUS_Scenario_Lab.bat`. It opens http://127.0.0.1:8766. It uses the same packages as the dashboard and installs nothing; if one is missing it tells you to run `ARGUS_Dashboard.bat` once.
3. Check the sidebar chips read **THEMIS: linked** and **AEGIS: linked**.
4. Optional, for Word export of the spec: `pip install python-docx` (the printable page and Markdown work without it).

## Check it works (5 minutes)
1. Test a scenario, S1: about 28 of 40 caught, 19 wrongly flagged (all merchants).
2. Sweep & below-the-line: setting *Different senders*, Apply to *merchant*: the wrongly flagged line drops to 0 at about 39 while caught stays 28.
3. Versions & sign-off: save v1 with a reason, change the merchant value to 39, save v2, compare, then **Send v2 to AEGIS**.
4. Open the AEGIS approval screen from the repo folder and see the item waiting:
   `streamlit run aegis\approval_screen.py --server.address 127.0.0.1 -- --home aegis_data --repo .`
5. Tests, from `argus\scenario_lab`: `python -m pytest tests -q` (26 tests; the AEGIS queue test runs only when pointed at copies, so expect 25 passed and 1 skipped).

## Tested here
- 26 tests pass: generator repeatable, answer key, every rule catches its typology, miss reasons, population scope, config save/load, sweeps, below-the-line, coverage, stability, THEMIS tier rules, version fingerprints catch edits, spec in all formats, change record to the outbox without AEGIS and into a real AEGIS queue with AEGIS present, and all eight pages load and their buttons run.
- In a repo laid out like yours (argus + themis + aegis + agentcore), the sidebar showed THEMIS and AEGIS linked, and the AEGIS approval screen listed the scenario change as pending.
- Not seen in a real browser here.

## Left for you
- Run it on your PC (above).
- Commit and push: only after your yes. Suggested commit message: `Scenario lab: synthetic typology testing, tuning, versions and AEGIS sign-off`. `governance_outbox/` is git-ignored; `versions/versions.json` holds your saved versions and can be committed (synthetic results only).
- Sign-off of any scenario change in AEGIS is yours (owner) and the fictional reviewer's.
- Typology sources are named in general terms: check them before quoting (`docs/SOURCES.md`).
