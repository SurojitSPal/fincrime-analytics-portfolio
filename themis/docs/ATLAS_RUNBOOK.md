# ATLAS runbook (THEMIS-Agent Phase 0): TM feed data quality, lineage and impact

Synthetic data only. No real bank, customer, rulebook or figures, and none may ever be added to this folder.

Status 12 Dec 2026: built and tested by Claude in a cloud copy (Python 3.13, PostgreSQL 16). 17 ATLAS tests pass, the 12 Phase 1 tests still pass, and the database load works. Runs in no-model mode (no AI service, no cost). **Not yet run on your PC. Not pushed.**

## What ATLAS answers

"Can we trust the data our monitoring runs on, and if not, what is it hiding?" Most TM tuning work assumes the feed is complete and correct. ATLAS checks that first, because a tuned scenario on a broken feed still misses cases. It is Phase 0 of THEMIS-Agent: every later phase assumes the feed has passed ATLAS.

## How it works

1. `atlas/build_feed.py` takes the clean Phase 1 data and makes two copies: the **source** (what the core banking system holds) and the **feed** (what reaches monitoring), with 7 planted breaks taken from real failure types (`atlas/config/defect_plan.csv`). It also adds 12 new-to-bank accounts opened and used on the same day, 6 of them planted mule-inflow cases.
2. Four agents on the shared agent layer (`agentcore`, built with AEGIS) run in a fixed order under a plain-code supervisor:

| Agent | Tools it may use | What it proposes | Who must approve |
|---|---|---|---|
| Profiler | list_cdes, profile_feed | Data-quality findings: 11 critical data elements, each judged on the whole feed and on its worst daily batch | TM Data Owner |
| Lineage | trace_lineage | Which scenarios read each failed element | TM Data Owner |
| Impact | measure_impact | What each break does to alerts, graded Critical, High, Medium or Low | TM Scenario Owner and Independent Model Validation |
| Steward | list_cdes | Draft DQ tickets (fix, control, lookback) and a draft data dictionary | TM Data Owner and Independent Model Validation |

3. Every output is checked before a person sees it: schema, the agent's own checks, the grounding check (every figure must come from a tool result), the grading rule (a model cannot soften a grade) and the language rule (no "confirmed miss", no certainty words, no claim that anything is approved). An output that fails is held and an incident is opened instead.
4. Nothing is final until named people approve it in the maker-checker queue. The same person cannot sign two roles, an agent cannot sign at all, and an edit after submission blocks approval.
5. Every step, tool call and decision goes to a hash-chained audit trail. Any later edit breaks the chain.

## Still your call

The 11 critical data elements and their thresholds (`atlas/config/critical_data_elements.csv`) are my proposals. They need your sign-off, because naming the critical elements is the data owner's job.

## Run it on your PC

From the repo's `themis\` folder, after Phase 1 is in place. ATLAS needs the shared agent layer: the `agentcore\` folder from AEGIS must sit at the top of the repo (beside `argus\` and `themis\`), or set `THEMIS_AGENTCORE` to the folder that contains it.

1. **Check the libraries:**
   ```
   python -c "import pandas, pydantic, jsonschema; print('ok')"
   ```
   If that fails, stop and say which one is missing before anything is installed.
2. **Run ATLAS** (builds the feed the first time, about a minute):
   ```
   python -m atlas.run_atlas
   ```
   You should see four lines ending `submitted`, and `reports\atlas\ATLAS_REPORT.md`.
3. **Look at the queue:**
   ```
   python -m atlas.approve list
   ```
4. **Decide, as the people on the roster** (`atlas\config\roster.json`; everyone but you is fictional). Example for the impact proposal:
   ```
   python -m atlas.approve decide IMP-xxxxxxxx --person "Surojit S Pal" --role tm_scenario_owner --decision approve --note "Reviewed"
   python -m atlas.approve decide IMP-xxxxxxxx --person "K Iyer (fictional)" --role model_validation --decision approve --note "Validated"
   ```
5. **Check the audit trail:** `python -m atlas.approve verify` should say `"ok": true`.
6. **Optional, load into the themis database** (same `load\.env` as Phase 1):
   ```
   python -m atlas.load_atlas
   ```
7. **Tests:** `python -m pytest tests -q` (about 3 minutes).

`data\` and `reports\` are in `.gitignore`: generated files are never committed.

## A paid model run

`python -m atlas.run_atlas --backend claude --confirm-paid` runs the same four agents on Claude through the Claude Agent SDK, locked to their own tools. It needs `ANTHROPIC_API_KEY`, the `claude-agent-sdk` library and your go-ahead, because it costs money (capped at USD 3 a run in `atlas\config\agent_settings.json`). Every check above still applies, and if the model fails, the run falls back to the no-model logic and says so in the audit trail.

## Results from the cloud run (synthetic)

8 of 11 checks fail, all 7 planted breaks are caught, and 7 of the 8 findings take planted cases off the feed:

| Finding | Break | Severity | Alerts lost | Planted accounts among lost |
|---|---|---|---|---|
| F-02 | Same-day-opened accounts missing from the feed | Critical | 25 | 6 |
| F-08 | Daily row counts do not reconcile | Critical | 25 | 6 |
| F-09 | Onboarding batch with no segment code | High | 6 | 4 |
| F-05 | Unknown cash channel code | High | 2 | 2 |
| F-06 | Blank counterparty on instant credits | High | 3 | 2 |
| F-04 | Cash amounts arriving in cents | High | 3 | 1 |
| F-07 | One day's batch arriving after the run | High | 2 | 1 |
| F-01 | One day loaded twice | Medium | 0 (1 extra alert) | 0 |

Three of these breaks pass a whole-feed check and fail only on their worst day, which is why ATLAS judges every daily batch.
