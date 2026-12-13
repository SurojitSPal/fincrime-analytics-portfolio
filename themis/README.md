# THEMIS: agentic transaction-monitoring scenario tuning

Synthetic data only. No real bank, customer, rulebook or figures are in this folder, and none may ever be added. Surojit S Pal designed the logic and directed Claude to build it.

THEMIS answers one question a TM team faces every year: are our scenarios tuned to catch what they are meant to catch, and how would we change them safely? One tuning cycle finds coverage gaps and overlaps, scores every scenario, proposes changes on the tuning months, tests them on months the proposer never saw, writes the change memo and puts every change in front of named approvers. Only an approved change reaches the rulebook, and it can be rolled back in one step.

## What is in here

| Part | What it does | Folder |
|---|---|---|
| Phase 1 | Synthetic year of data (800 accounts, 12 scenarios, planted typologies, decoys, gaps) and a loader with 22 checks | `generator/`, `load/`, `checks/`, `sql/schema_phase1.sql`, `config/` |
| ATLAS (Phase 0) | Agentic data-quality and lineage check on the TM feed: 7 planted breaks, impact on alerts, maker-checker fixes | `atlas/` |
| Phase 2 | Rule engine in SQL with a Python reference that must agree account by account | `engine/`, `sql/schema_phase2.sql` |
| Phases 3 to 7 | Coverage, Simulation, Challenger, Validator and Memo agents; change register with rollback; approval screen; period report; evals and release gate | `tuning/` |
| Docs | Blueprint v2.0, runbooks, defence sheets | `docs/` |

## How it stays safe

- The proposer never sees the held-out months. Only the Validator can run the held-out test, and the tool registry refuses it to any other agent.
- A change that looks better on the tuning months but worse on held-out months fails as over-tuned. The evals plant one such change to prove it.
- Material changes (threshold moved more than 20%, alerts changed more than 25%, a segment cut from scope, or a move into Red) need the committee chair as well as the scenario owner and independent validation. One person cannot sign two roles.
- Every step goes to a hash-chained audit trail. Every applied change is checked after it lands and can be rolled back.
- No-model mode runs everything without an AI service and at no cost. A paid Claude run needs `--backend claude --confirm-paid`.

## Shared agent layer

THEMIS and ATLAS use `agentcore/`, the shared agent layer that ships with AEGIS at the repo root. The code finds it through the `THEMIS_AGENTCORE` environment variable (the folder that contains `agentcore/`), or by looking in parent folders.

## Quick start (Windows, PostgreSQL)

```
cd themis
pip install -r requirements.txt
python generator\generate_themis_data.py
psql -U postgres -c "CREATE DATABASE themis"
python -m pytest tests -q
```

Then follow `docs/PHASE1_RUNBOOK.md`, `docs/ATLAS_RUNBOOK.md` and `docs/THEMIS_AGENT_RUNBOOK.md` in that order. Database settings go in `load/.env`, which git ignores. Generated data (`data/`) and run outputs (`reports/`, audit trails, approval queues) are ignored too.

## Results on the synthetic year

- Tuning months: 6 scenarios Green, 2 Amber, 4 Red. Coverage gaps found for the two planted gaps.
- Six proposed changes, all material, all passed with conditions and waiting for approvers.
- Held-out finding raised separately: new-to-bank mule cases on one scenario sit below threshold.
- 57 tests pass, including the database tests. The cloud build and a run on a Windows PC with PostgreSQL 18 gave the same figures.

## Earlier design notes

These notes come from the Solution Blueprint v1.1 README, written before the build. Blueprint v2.0 in `docs/` replaces v1.1, which stays in the repo for reference: [`docs/THEMIS_Solution_Blueprint_v1.1.md`](./docs/THEMIS_Solution_Blueprint_v1.1.md).

### Scope

THEMIS is an analytics toolkit for tuning the rule layer and evidencing that its thresholds work. It is not a triage engine (that is [TYPHON](../typhon)'s job) and not a deployed platform. It may refer to an ML score, but what it delivers is calibration evidence, written for regulators from the start.

### Core question

For a given rule threshold: what does it catch, what does it miss, and what would changing it cost? The answer is framed as alerts-to-yield and cost-of-miss, not a single pass/fail cutoff.

### Modules planned in v1.1

| Module | What it does |
|---|---|
| Rule execution engine | SQL-based, runs the synthetic rulebook against the dataset |
| Tuning / effectiveness scripts | Python: threshold trade-off curves, below-the-line (BTL) miss estimation |
| Coverage-and-gap matrix | Segment-based view of where a global threshold over- or under-fires |
| Module 6: Interactive Tuning Console | Streamlit: enter scenario parameters and get overlap and effectiveness recomputed live against the rule engine. A decision-support tool for analysts, not a production platform |
| Module 7: Periodic Reporting / Effectiveness Cockpit | Tableau / Power BI: monthly and quarterly scenario-analysis reporting |
| GenAI layer | Drafts the calibration rationale and the model-change memo for regulators |

### Domain calls locked in v1.1

- **Typology coverage**: structuring, rapid movement/pass-through, mule inflow, dormant reactivation, threshold-hugging
- **Segments**: retail / SME / high-risk occupation / new-to-bank
- **BTL sampling margin**: within 30% below threshold (the 70–100% band)
- **Effectiveness thresholds**: tiered rather than a single cutoff, framed as cost-of-detection against cost-of-miss

### Dataset strategy

THEMIS does not reuse the TYPHON dataset file. It extends the same generator architecture TYPHON was built on, scaled to about 500–1,000 accounts across the segments above. It adds typology injection and deliberately dense values near each threshold, so that sensitivity curves and BTL estimates are statistically meaningful rather than decorative. The portfolio gets one coherent synthetic data lineage (TYPHON → THEMIS → NEMESIS) without three projects standing on one identical file.

### EU regulatory framing

EBA guidelines on AML/CFT policies and the compliance-officer role; EBA ML/TF risk-factor guidelines (risk-based calibration); the AMLR ongoing-monitoring obligation; AMLA's supervisory direction on TM effectiveness and model governance; EU AI Act model-risk documentation where scoring touches ML. THEMIS's output is designed to be the evidence pack those regimes ask for.

### Placeholder folders

`src/`, `streamlit_app/`, `sql/` and `data/` were laid out in v1.1 and are kept. The built code lives in the folders listed under "What is in here".
