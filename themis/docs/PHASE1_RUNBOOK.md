# THEMIS Phase 1 runbook: data foundation

Synthetic data only. No real bank, customer, rulebook or figures, and none may ever be added to this folder.

Status 12 Dec 2026: built and tested by Claude in a cloud copy (PostgreSQL 16, Python 3.13, pandas 2). 12 tests pass and all 22 database checks pass there. **Not yet run on your PC. Not pushed.**

## What Phase 1 gives you

| Piece | File | What it is |
|---|---|---|
| Synthetic rulebook | `config/rulebook_v1.csv` | 12 scenarios (THM-01 to THM-12) over the 5 typologies you chose. Every threshold, window and ratio is a column, so later phases sweep data, never code. |
| Typology taxonomy | `config/typology_taxonomy.csv` | 5 typologies split into 13 behaviours. Coverage is measured against these. |
| Segments | `config/segments.csv` | Retail 65%, SME 17.5%, high-risk occupation 7.5%, new-to-bank 10%. |
| Generator | `generator/generate_themis_data.py` | 800 accounts, 12 months (Jul 2025 to Jun 2026), about 181,000 transactions, in fictional euro. Same seed gives identical files. |
| Planting plan | `config/injection_plan.csv` | Which labelled cases are planted, where, and why (one line of story each). |
| Schema | `sql/schema_phase1.sql` | 11 tables, in their own database. `alerts` stays empty until Phase 2. |
| Loader | `load/load_phase1.py` | Checks file fingerprints, loads in one transaction, runs the checks, and commits only if none fail. Refuses any database whose name lacks "themis", so it can never touch ARGUS. |
| Checks | `checks/check_phase1_db.py` | 22 checks on the loaded database. |
| Reference measures | `checks/reference_measures.py` | A plain-Python reading of every scenario. Phase 1 uses it to prove the planted cases sit where planned; Phase 2's SQL engine must agree with it account by account. |
| Tests | `tests/test_phase1.py` | 13 tests (one needs the database). |

## What is planted (so later phases have something real to find)

- **73 true positives (9.1% of accounts)** across all 5 typologies: 45 above the line, 21 inside the 70-100% band, 7 in behaviours no scenario covers.
- **99 decoys**: genuine customers near a line, such as SMEs paying suppliers straight after a big customer payment, or a dormant account receiving sale proceeds.
- **20 genuine dormant accounts** that wake with small sums.
- **Two coverage gaps**: cash-plus-transfer splitting (STR-B3) and ATM withdrawals just under a daily limit (THG-B3). Phase 3 must find them.
- **Two overlaps**: THM-03/THM-04 (pass-through at two sizes) and THM-05/THM-06 (fan-in). Phase 3 must flag them as redundancy.
- **Segment mis-fit**: on the fan-in scenario THM-05, SMEs fire about 45% of the time and retail about 1%, while all 5 new-to-bank mules sit just under the line. Phase 5 must show this.

All 165 planted cases with a target scenario land exactly where planned (tested).

## Run it on your PC

From `C:\Users\Administrator\Documents\GitHub\fincrime-analytics-portfolio`. Your THEMIS blueprint already sits in `themis\docs\`; the new files go beside it.

1. **Copy the files.** Unzip `themis_phase1.zip` and copy its `themis\` folder over the repo's `themis\` folder. Keep the folder layout.
2. **Make the database.** In pgAdmin, or in a terminal:
   ```
   psql -U postgres -c "CREATE DATABASE themis"
   ```
3. **Settings.** Copy `themis\load\.env.example` to `themis\load\.env`. Fill in `DB_PASSWORD` (your postgres password) and `THEMIS_ANALYST_ID`. Leave `DB_NAME=themis`. This file is never committed.
4. **Check the libraries** (Argus already uses them):
   ```
   python -c "import pandas, numpy, psycopg2, pytest; print('ok')"
   ```
   If that fails, stop and say which one is missing before anything is installed.
5. **Make the data:**
   ```
   cd themis
   python generator\generate_themis_data.py
   ```
   Expect 800 accounts, about 181,000 transactions, 800 labels, 16 report periods.
6. **Run the tests:**
   ```
   python -m pytest tests -q
   ```
   Expect 12 passed, 1 skipped (the database test).
7. **Load the database:**
   ```
   python load\load_phase1.py
   ```
   Expect 22 checks, 0 failed, then "Committed as LOAD_...".
8. **Run the database test too:**
   ```
   set THEMIS_TEST_DB=1
   python -m pytest tests -q
   ```
   Expect 13 passed. (It reloads the same data, which is fine.)
9. **Look at it** (optional):
   ```
   psql -U postgres -d themis -c "SELECT scenario_id, scenario_name, amount_threshold, min_count FROM scenarios ORDER BY 1"
   psql -U postgres -d themis -c "SELECT engineered, band, count(*) FROM labels GROUP BY 1, 2 ORDER BY 1, 2"
   ```

## Do not push yet

Nothing goes to GitHub until you say so for THEMIS. When you do, `.gitignore` already keeps `data\` and `load\.env` out. Suggested commit message: `THEMIS Phase 1: synthetic rulebook, data generator, schema and tests`.

## Yours to decide

The four blueprint decisions are yours and are used as written. These are my proposals, built to make the later phases testable. Please accept or change them before you present Phase 1 as your design:

| Proposal | Why |
|---|---|
| The 12 scenarios and every threshold in `rulebook_v1.csv` | Realistic structure, round fictional numbers, nothing taken from any real rulebook. |
| 13 behaviours under the 5 typologies | Coverage needs a finer grid than 5 typologies, or every rulebook looks complete. |
| Two planted gaps and two planted overlaps | Phase 3 is tested on whether it finds known answers. |
| 12 months, euro, 800 accounts, 9% positives | 4 quarters for the periodic pack; euro for the EU positioning; size inside the blueprint's 500-1,000. |
| THEMIS has its own generator | The blueprint says "extend the TYPHON generator", but TYPHON is not built yet. The THEMIS generator follows the ARGUS conventions instead. The blueprint wording needs updating (section 7). |
