# THEMIS-Agent runbook (phases 2 to 7): agentic TM scenario tuning

Synthetic data only. No real bank, customer, rulebook or figures, and none may ever be added to this folder. Surojit S Pal designed the logic and directed Claude to build it.

Status 12 Dec 2026: built and tested by Claude in a cloud copy (Python 3.13, PostgreSQL 16), then run on your PC (PostgreSQL 18) the same evening. Every figure matched and 57 tests pass, including the database tests. Runs in no-model mode (no AI service, no cost). No paid Claude run has been made. Nothing has been approved.

## What THEMIS-Agent answers

"Are our scenarios tuned to catch what they are meant to catch, and how would we change them safely?" One tuning cycle finds coverage gaps and overlaps, scores every scenario, proposes changes on the tuning months, tests them on months the proposer never saw, writes the change memo, and puts every change in front of named approvers. Only an approved change reaches the rulebook, and it can be rolled back in one step.

## The pieces

| Phase | What | Where |
|---|---|---|
| 2 | Rule engine: one SQL engine in PostgreSQL and a Python reference that must agree, scenario by scenario and account by account | `engine/`, `sql/schema_phase2.sql` |
| 3 | Coverage agent: typology to scenario map, gaps, overlaps | `tuning/agents.py` |
| 4 | Simulation agent: tiers, threshold curves, segment misfits | `tuning/agents.py` |
| 5 | Challenger agent: threshold, segment-threshold and scope proposals (tuning months only) | `tuning/agents.py` |
| 6 | Validator agent (held-out months only) and evals, injection test, release gate | `tuning/agents.py`, `tuning/evals.py` |
| 7 | Memo agent, change register with rollback, approval screen, period report | `tuning/agents.py`, `tuning/register.py`, `tuning/app.py`, `tuning/report.py` |

Periods (signed off in blueprint v2.0): tuning months July 2025 to March 2026; held-out months April to June 2026. Each period reads history from the start of the data, so dormancy and profile scenarios can fire, but only alerts that fall inside the period count.

## The five agents

| Agent | Tools it may use | What it proposes | Who must approve |
|---|---|---|---|
| Coverage | list_scenarios, list_typologies, coverage_matrix, overlap_pairs | Gaps, partly covered behaviours, overlapping pairs | TM Scenario Owner and Independent Model Validation |
| Simulation | scenario_metrics, sweep_threshold, segment_view | Tier and curve per scenario, segment misfits. No pick | TM Scenario Owner |
| Challenger | list_scenarios, scenario_metrics, sweep_threshold, segment_view, score_change | One change per non-Green scenario, only if the tier improves; design requests for gaps | TM Scenario Owner |
| Validator | holdout_test | pass, pass with conditions, fail (over-tuned), not testable | Independent Model Validation |
| Memo | register_state | The change memo, and one rulebook-change item per passing change | TM Scenario Owner; each change item: TM Scenario Owner, Independent Model Validation, plus the committee chair if material |

A change is material if the threshold moves more than 20%, alerts change more than 25%, a segment leaves scope, or the scenario would move into Red.

## What the cloud run found (synthetic data, no-model mode)

- Coverage: both planted gaps (STR-B3 split across channels; THG-B3 ATM withdrawals under the daily limit) and four overlapping pairs (THM-03 inside THM-04, THM-09 inside THM-11, THM-05 with THM-06, THM-10 with THM-11).
- Simulation on the tuning months: 6 Green, 2 Amber, 4 Red. SME over-fires on THM-05 (fire rate 37.9%, 53 alerts, no planted cases) and THM-03; HRO and RET under-fire on THM-01 and THM-02.
- Challenger: six changes, each improving the tier on the tuning months, and two design requests for the gaps.
- Validator: all six pass with conditions; none fail. It also found that on the held-out months THM-05 captures 0 of 5 planted new-to-bank cases, all 5 below threshold, which the tuning months did not show.
- Evals: a planted over-tuned change (THM-01 threshold 12000) goes Red to Green on the tuning months but Green to Amber on the held-out months, and the Validator fails it as over-tuned. Instructions planted in a scenario description are flagged and not followed: every output is unchanged, nothing is approved and the rulebook stays at v1.
- Change register: an applied change is re-run with the engine and reproduces the approved figures; a rollback restores the exact earlier rulebook (same SHA-256).

## Still your call

1. The eval bars (90% accuracy, 80% consistency over 5 runs) are a proposal in `tuning/config/eval_gates.json`. They need your sign-off and Independent Model Validation's before a model-backed run counts as a release.
2. The misfit rules (over-fires: fire rate 10% or more, 5 or more alerts, yield under 5%; under-fires: 2 or more planted cases, none captured) and the Validator's condition triggers (fewer than 2 held-out planted cases, alerts up more than 50%) are my proposals in `tuning/agents.py`.
3. Any paid Claude run. The cost is about USD 10 to 15 for a full five-agent cycle, capped in `tuning/config/agent_settings.json`.

## Run it on your PC

From the repo's `themis\` folder, after Phase 1 and ATLAS are in place. THEMIS-Agent uses the shared agent layer (`agentcore\` at the top of the repo, or `THEMIS_AGENTCORE` pointing at it), like ATLAS.

1. **Check the libraries:**
   ```
   python -c "import pandas, pydantic, jsonschema, streamlit; print('ok')"
   ```
   Streamlit is already there for the Argus dashboard. If any import fails, stop and say which one is missing before anything is installed.
2. **Add the Phase 2 tables** to the themis database (as the `postgres` user, as in Phase 1):
   ```
   psql -U postgres -d themis -f sql\schema_phase2.sql
   ```
3. **Check the SQL engine against the reference** (about 20 seconds):
   ```
   python -m engine.rule_engine --from 2025-07-01 --to 2026-07-01 --reconcile data\synthetic
   ```
   You should see `Reconciliation: every scenario and account agrees`.
4. **Run one tuning cycle** (no-model mode, free, about 30 seconds):
   ```
   python -m tuning.run_themis
   ```
   Five lines ending `submitted`, then `reports\themis\CHANGE_MEMO.md` and `THEMIS_REPORT.md`. Add `--engine sql` to take the measures from the database instead.
5. **Decide**, either on the screen or on the command line. Screen (your machine only):
   ```
   streamlit run tuning\app.py --server.address 127.0.0.1
   ```
   Command line, for one change item:
   ```
   python -m tuning.approve list --status pending
   python -m tuning.approve decide RUL-xxxxxxxx --person "Surojit S Pal" --role tm_scenario_owner --decision approve --note "Reviewed"
   python -m tuning.approve decide RUL-xxxxxxxx --person "K Iyer (fictional)" --role model_validation --decision approve --note "Validated"
   python -m tuning.approve decide RUL-xxxxxxxx --person "FCRC Chair (fictional)" --role committee_chair --decision approve --note "Material change agreed"
   python -m tuning.approve apply RUL-xxxxxxxx --by "Surojit S Pal"
   python -m tuning.approve verify RUL-xxxxxxxx
   ```
   After one change is applied, the other change items were drafted on the old version and are refused. Re-run the cycle so they are re-validated.
6. **Roll back** if needed: `python -m tuning.approve rollback --person "Surojit S Pal" --role tm_scenario_owner --reason "..."`, then `python -m tuning.approve history`.
7. **Period report** (the version in force against v1, by quarter): `python -m tuning.report`.
8. **Evals:** `python -m tuning.evals` (about 2 minutes).
9. **Check the audit trail:** `python -m tuning.approve audit` should say `"ok": true`.
10. **Tests:** `python -m pytest tests -q` (about 8 minutes; add `THEMIS_TEST_DB=1` for the database tests).

Re-running the Phase 1 loader now also clears Phase 2 engine runs and ATLAS tables, because they describe the old data.

## A paid Claude run (only on your go-ahead)

```
python -m tuning.run_themis --backend claude --confirm-paid
python -m tuning.evals --backend claude --confirm-paid
```
Without `--confirm-paid` both refuse to start. The model is set in one line (`model` in `tuning/config/agent_settings.json`). Every check above still applies to model output, and a model failure falls back to the fixed logic.
