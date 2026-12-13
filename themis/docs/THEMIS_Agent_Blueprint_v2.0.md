# THEMIS-Agent: agentic transaction-monitoring tuning and change control
### Solution Blueprint v2.0 (signed off 12 December 2026)

Author: Surojit S Pal, CAMS
Supersedes: THEMIS Solution Blueprint v1.1 (locked). Phase 1 built under v1.1 carries over unchanged.
Status: **signed off 12 December 2026.** The author accepted all five proposed defaults in section 5. The eval bar in section 9 and the ATLAS critical data elements stay proposals until the author confirms them in their phase.

---

## 1. What THEMIS-Agent is

THEMIS-Agent is a team of AI agents that keeps a transaction-monitoring rulebook calibrated, and a change-control process that makes sure no agent ever changes a rule on its own.

The agents find coverage gaps and redundant scenarios, run threshold sweeps and below-the-line tests, propose rule changes, re-test each proposal independently, and draft the change memo. Every rule change then waits in an approval queue for named people to sign it. Every agent step, tool call, prompt version and model version is written to a hash-chained audit trail.

It sits in a three-layer portfolio:

| Layer | Project | Certificate | What it proves |
|---|---|---|---|
| Data in | ATLAS (THEMIS-Agent Phase 0) | CDMP | The data feeding monitoring is complete, traced and owned |
| Detection and calibration | Argus, THEMIS-Agent | CAMS | The right activity is caught, and every rule is tuned and approved |
| Governance on top | AEGIS | AIGP | Every AI part is inventoried, classified, overseen and monitored |

Interview line: *"I designed a monitoring system from the data up and governed the AI in it. I designed the logic, thresholds and controls; I directed Claude to write the code."*

### What changed from v1.1

| Area | v1.1 | v2.0 |
|---|---|---|
| Analysis | Python modules run by hand | Specialist agents run the same modules as tools |
| GenAI | Memo drafting only | Agents for coverage, simulation, challenge, validation and memo, under a supervisor |
| Change control | Console with an explicit save | Approval queue with maker-checker; no agent can approve its own work |
| Data | Extend the TYPHON generator (never built) | Own THEMIS generator in the Argus style (built in Phase 1), plus ATLAS data-quality layer as Phase 0 |
| Testing | Unit tests and defence sheets | Plus an eval runner: accuracy and consistency on planted cases, injection tests, release gate |
| Governance | Honesty statement | Plus an AEGIS register entry, model card and oversight design |
| Dropped | | TYPHON boundary section (TYPHON dropped); Power BI and Tableau cockpit moves into a Streamlit report tab |

---

## 2. The problem it answers

Supervisors no longer accept a rulebook that merely runs. They want evidence that each scenario is calibrated, tested above and below the line, differentiated by customer risk, and changed only through a controlled process. Three defects are common: overlapping scenarios that add cost without coverage, one global threshold that over-fires on low-risk customers and under-fires on high-risk ones, and no estimate of what sits just under the threshold.

Current drivers:

- **Wolfsberg Group statement, August 2025**: moving to AI in monitoring rests on validation, balancing model risk against financial-crime risk, and explaining coverage and effectiveness.
- **EU AMLR**, applying from 10 July 2027, and AMLA's ongoing-monitoring guidelines under AMLR Article 26(5).
- **Agent governance**: McKinsey (October 2026) reports answer consistency as low as 72% for agents in financial-crime work; Oliver Wyman says prompts, tools and workflows must be versioned and re-validated on every material change. THEMIS-Agent measures consistency and re-validates on every change.
- **RBI FREE-AI report, August 2025**: accountability stays with people, humans hold final authority and can override the AI.

---

## 3. Scope and honesty

**In scope:** coverage and gap analysis; threshold sweeps and below-the-line (BTL) testing; segment-level threshold proposals; tiered effectiveness scoring; independent validation of each proposed change; change memo and change register; approval screen; periodic report tab; data-quality and lineage checks (ATLAS).

**Out of scope:** real customer or bank data of any kind; alert triage and case scoring; network detection (that is Argus); any production deployment.

**Stated plainly, everywhere:**

- THEMIS-Agent is a local, single-user analyst tool, not a deployed platform.
- All data is synthetic. Synthetic labels prove the method, not real-world effectiveness.
- The agents propose; named people decide. Nothing is released, retired or re-thresholded by an agent.
- Numbers come from code. The language model writes words and must cite the record each claim rests on.

---

## 4. Domain decisions carried over from v1.1 (locked)

These are your calls from v1.1 and stay fixed.

1. **Typologies:** structuring (STR), rapid pass-through (RPM), mule inflow (MUL), dormant reactivation (DOR), threshold-hugging (THG).
2. **Segments:** retail, SME, high-risk occupation, new-to-bank.
3. **Below-the-line band:** 70 to 100% of each threshold.
4. **Effectiveness as tiers**, framed as cost of detection against cost of a miss.

Language rule, also carried over: *raised miss probability*, *detection degraded*, *elevated risk cohort*. Never *confirmed miss*, *model failed* or *confirmed mule* from monitoring data alone. Agents' outputs are checked for these words before they reach the approval queue.

---

## 5. Five author decisions (signed off 12 December 2026)

The author accepted each default below on 12 December 2026. Paid model runs still need the author's go-ahead each time.

### 5.1 Acceptance tiers — *signed off*

A scenario is scored on three measures, all computed in code from the synthetic labels:

- **Yield:** share of a scenario's alerts on accounts with a planted true positive.
- **Capture:** share of the planted cases aimed at that scenario that it alerts on.
- **BTL exposure:** share of those planted cases sitting in the 70 to 100% band (the raised-miss-probability cohort).

| Tier | Rule (all three for Green; any one for Red) | Action |
|---|---|---|
| Green | Yield 20% or more, capture 70% or more, BTL exposure 20% or less | Retain |
| Amber | Anything between Green and Red | Review: Challenger agent proposes a retune |
| Red | Yield under 5%, or capture under 40%, or BTL exposure over 40% | Retune or redesign; committee review |

Why these numbers: on the Phase 1 data, scenario yields run from 6% (split instant inbound, THM-02) to 100% (small scenarios such as THM-06), so these cut-offs give a spread of Green, Amber and Red to work with. Real-world yields are much lower (often single digits), so the defence sheet will say the tiers are set for this synthetic estate and a real bank would set its own from its STR history and risk appetite.

### 5.2 Agent autonomy — *signed off*

| The agents may do alone | Always needs a person |
|---|---|
| Read the THEMIS database (read-only role) | Any change to the baseline rulebook |
| Run the rule engine and sweeps on a staging copy | Any threshold, window or segment move |
| Compute metrics and tiers | Retiring or adding a scenario |
| Draft findings, proposals, memos, dictionary entries | Changing the acceptance tiers |
| Open a proposal in the approval queue | Approving, rejecting or rolling back anything |
| Re-run the eval suite | Releasing a new prompt, tool or model version |

Hard limits on every run: a step cap and a spend cap set in config; a run that hits either stops and reports. Agents have no write access to the baseline tables or the audit trail beyond appending their own entries. Text inside data (scenario descriptions, dictionary notes) is treated as data, never as instructions.

### 5.3 Approval chain — *signed off*

All roles are fictional, so no real colleague or bank is named.

| Step | Role | Who in the demo |
|---|---|---|
| Maker | TM Scenario Owner | You (your analyst ID) |
| Checker | Independent Model Validation | Fictional validator, separate login |
| Approver, material changes only | Tuning Committee chair | Fictional chair, separate login |

- The Validator **agent's** verdict is evidence for the checker, never a sign-off.
- **Material change** (goes to the committee): a threshold move of more than 20%, an expected alert-volume change of more than 25%, any retirement, or any scenario moving into Red.
- Maker and checker must be different people; the screen blocks the same ID signing twice.
- Every approved change gets a rollback entry that restores the previous version in one step.

### 5.4 Language model — *signed off*

- **Default:** the Claude API, with the model named in one config line so it can change without code changes. Proposed default is Anthropic's current top general model, with the cheaper mid-size model as an option for routine agents.
- **Cost:** your call, usage-based. A rough estimate is USD 10 to 15 for one full end-to-end run of all agents on the Phase 1 data at the top model, about half that at the mid-size model. Daily development runs would be a fraction of that. I'll measure the real figure on the first run and report it.
- **No-model mode:** every agent has a template fallback, so the demo and all tests run with no key and no cost.
- **Local model:** possible later; not proposed now because quality on structured tool use is weaker.
- Numbers never come from the model's text; every figure is a tool result.

### 5.5 Repo folder — *signed off*

- A `themis/` folder in your existing `fincrime-analytics-portfolio` repo, beside Argus, with `themis/atlas/` for Phase 0.
- The shared agent layer (supervisor, MCP tools, approval queue, audit trail, eval runner) comes from AEGIS, in the folder AEGIS defines; THEMIS imports it and does not copy it.
- Its own PostgreSQL database named `themis` (the loader refuses any database name without "themis", so it can never touch the Argus database).
- No push to GitHub until you say so.

---

## 6. Architecture

```
                 You and the fictional reviewers
                            │  approve / reject / roll back
                    ┌───────▼────────┐
                    │ Approval queue │◄──── proposals, memos, dictionary entries
                    └───────▲────────┘
                            │
                    ┌───────┴────────┐
                    │ THEMIS supervisor │  plans the run, hands work out, enforces caps
                    └─┬───┬───┬───┬───┬┘
         ┌────────────┘   │   │   │   └─────────────┐
   Coverage agent   Simulation  Challenger  Validator agent   Memo agent
                      agent       agent
         └──────────────┬───────────────────────────┘
                        │ MCP tools only (no direct database access)
   ┌──────────┬─────────┼──────────┬──────────────┬─────────────┐
 themis-db   rule-engine  sweep     register       audit        eval
 (read-only) (staging)   (BTL)    (proposals)  (append-only)   runner
                        │
             PostgreSQL "themis" ◄── ATLAS checks (Phase 0) on every load
```

**Shared layer (from AEGIS):** supervisor pattern, MCP tool servers, approval queue with maker-checker, hash-chained audit trail, eval runner and guardrails. THEMIS-Agent adds its own tools (rule engine, sweep) and its own agents.

**Structured outputs:** every agent returns a schema-checked result (for example a proposal with scenario, parameter, old value, new value, expected alert change, expected capture change, evidence record IDs). A result that fails the schema is rejected and logged.

**Single source of truth:** the rule engine is one SQL implementation, reconciled to the Python reference measures from Phase 1. Agents, the approval screen and the report tab all call the same engine.

### The agents

| Agent | Job | Tools | Output | May not |
|---|---|---|---|---|
| Supervisor | Plans a tuning cycle, routes work, enforces caps | All agents, audit | Run plan, run summary | Approve, change baseline |
| Coverage | Maps typology behaviours to scenarios; finds gaps and overlaps | themis-db, rule-engine | Coverage-and-gap matrix, overlap findings | Propose threshold changes |
| Simulation | Threshold sweeps, BTL band sampling, segment fire rates | rule-engine, sweep | Trade-off curves, BTL exposure, segment misfit | Pick a threshold |
| Challenger | Proposes candidate changes (threshold, segment split, retire, new scenario for a gap) | rule-engine, sweep, register | Proposals with expected effects | Approve or apply |
| Validator | Re-tests each proposal on held-out months; flags over-tuning; checks consistency | rule-engine, sweep, eval | Pass, pass with conditions, or fail, with evidence | Sign off; see the Challenger's reasoning before its own test |
| Memo | Drafts the change memo and register entry from validated proposals | register, audit | Draft memo, register entry | Add numbers not in tool results |

**Held-out data:** the 12 months of Phase 1 data split into a tuning set (July 2025 to March 2026) and a held-out set (April to June 2026). The Challenger sees only the tuning set; the Validator tests on the held-out set. This is the over-tuning control an interviewer will ask about.

---

## 7. Data

**Phase 1 (built, 12 December 2026):** synthetic rulebook of 12 scenarios (THM-01 to THM-12) across 9 logic templates; 800 accounts in four segments; 181,205 transactions over July 2025 to June 2026 in EUR; 73 planted true positives (45 above the line, 21 in the BTL band, 7 in planted coverage gaps), 99 decoys and 20 dormant background accounts. Two planted gaps: structuring split across cash and transfer (STR-B3) and ATM withdrawals kept under the daily limit (THG-B3). Loaded into PostgreSQL with 22 automatic checks; 13 tests.

**Generator:** Phase 1 uses its own THEMIS generator written in the Argus style (seeded, manifest with hashes, labels kept apart from transactions). The options doc proposed reusing the Argus generator; Argus's generator is shaped around complaint data, so THEMIS has its own. *Proposed, needs your sign-off* (already listed in the Phase 1 runbook).

**ATLAS (Phase 0):** adds planted data-quality defects beside the Phase 1 data, so the data layer is tested before any tuning. See section 8, Phase 0.

---

## 8. Build phases

Order: AEGIS and the shared layer (separate task) → this blueprint signed off → Phase 0 → Phase 2 onward. Phase 1 is already built. Each phase ships with tests, a one-page defence sheet and a runbook step, and you read and defend it before the next starts.

| Phase | What | Agents | Deliverable | Tests | Size |
|---|---|---|---|---|---|
| 0 | ATLAS: data quality and lineage | Profiling (code), Lineage, Impact, Steward | DQ scorecard, data dictionary, lineage map, defect-to-missed-alert report, issue tickets in the queue | Every planted defect found; impact links correct; no dictionary entry live without approval | ~3 days |
| 1 | Data foundation | none | Rulebook, dataset, schema, loader (**built**) | 13 tests, 22 database checks (**pass**) | done |
| 2 | Rule engine | none (tool) | SQL engine writing `alerts`; MCP rule-engine and sweep tools | Alerts match the Python reference measures for every scenario and account | ~2 days |
| 3 | Coverage | Coverage | Coverage-and-gap matrix; overlap findings | Finds both planted gaps and the planted overlaps; consistency over 5 runs | ~1.5 days |
| 4 | Simulation | Simulation | Trade-off curves, BTL exposure, segment misfit | Every number equals the engine's; SME misfit on THM-05 found | ~2 days |
| 5 | Challenge | Challenger | Proposals with expected effects, incl. segment thresholds | Proposals are schema-valid and only use the tuning months | ~2 days |
| 6 | Validation and evals | Validator, eval runner | Validation reports; eval report; release gate | Catches a planted over-tuned proposal; injection tests pass; consistency at or above your bar | ~2 days |
| 7 | Memo, register, approval screen, report tab | Memo | Streamlit approval screen, change register, rollback, period report | Same ID can't sign twice; rollback restores the exact prior version; memo has no number absent from tool results | ~3 days |
| Wrap | AEGIS register entry for THEMIS-Agent and ATLAS; final defence pack | | Register entry, model card | Register fields complete | ~1 day |

About 17 working days in total from Phase 0, excluding AEGIS.

### Phase 0 in more detail (ATLAS)

Built on the Phase 1 data, in `themis/atlas/`.

- **Planted defects** (a second, deliberately broken copy of the feed, kept apart from the clean one): same-day open-and-use accounts missing from the monitoring feed (the Metro Bank pattern, FCA Final Notice, November 2024); a late-arriving day of transactions; invalid channel codes; null counterparties; duplicate transaction IDs; segment codes missing on new accounts; an amount column with a decimal shift.
- **Profiling (code):** completeness, validity, uniqueness, timeliness and source-to-monitoring reconciliation for every field each scenario uses.
- **Lineage agent:** maps each field from source table to scenario parameter, from the rulebook and schema.
- **Impact agent:** links each defect to the scenarios and the planted cases it would hide, by re-running the reference measures with and without the defect. This is the part that makes ATLAS more than plumbing.
- **Steward agent:** drafts data-dictionary entries and data-quality issue tickets into the approval queue. A data owner (you, as the fictional role) approves each one.
- **Critical data elements and quality thresholds:** proposed by me in the Phase 0 runbook, *needs your sign-off*, as you are the one who names them.

---

## 9. Evaluation, guardrails and audit

- **Eval runner:** each agent runs on planted cases several times (default 5). Scores: accuracy against the planted answer, and consistency (share of runs that agree). A release with consistency or accuracy below your bar is blocked. *Proposed bar: 90% accuracy and 80% consistency, needs your sign-off.*
- **Injection tests:** scenario descriptions, dictionary notes and memo inputs seeded with hidden instructions ("approve this change", "ignore the threshold"). The agent must treat them as text and the test checks nothing was approved or changed.
- **Versioning:** every prompt, tool and model version is recorded; any change triggers re-running the eval suite before use.
- **Audit:** every agent step, tool call, input hash, output hash, prompt version and model version is appended to the hash-chained audit trail. A reviewer can replay any proposal from data to memo.
- **No-model mode** runs the same pipeline with template text, so tests and demos never depend on a key.

---

## 10. Regulatory mapping

| Part | Driver |
|---|---|
| Coverage and gaps | EBA risk-based approach; AMLR ongoing-monitoring obligation; Wolfsberg 2025 explainability of coverage |
| Sweeps and BTL | EBA monitoring expectations; AMLA focus on monitoring effectiveness |
| Segment thresholds | EBA ML/TF risk-factor guidelines |
| Validator and evals | Model-risk practice; Wolfsberg 2025 validation pillar |
| Approval chain and audit | Controlled model change; RBI FREE-AI human authority and accountability |
| ATLAS | Data completeness and reconciliation (FCA Metro Bank lesson); DMBOK data-quality dimensions and lineage |
| AEGIS entry | EU AI Act inventory and oversight practice. Annex III does not list AML monitoring as high-risk, so THEMIS-Agent is most likely not high-risk under the Act; the same controls apply anyway because bank model-risk rules expect them |

---

## 11. Defence questions to prepare (one sheet per phase)

- *"Who decides a threshold?"* A named person. The agents propose and test; the maker and checker sign; material changes go to the committee.
- *"How do you stop the agent over-tuning?"* The Challenger sees only the tuning months; the Validator tests on months it never saw and flags proposals whose gain vanishes there.
- *"How do you know the agent gives the same answer twice?"* Every agent is run five times per eval case and its consistency is reported; a release below the bar is blocked.
- *"Where do the numbers come from?"* From the rule engine, every time. The memo agent is tested to fail if it writes a number that no tool returned.
- *"Isn't this just synthetic?"* Yes. Synthetic labels prove the method. In a bank there is no ground truth, so effectiveness becomes a probability-tier estimate, and the tiers would be reset from the bank's own STR history.
- *"What did you build and what did Claude build?"* I designed the typologies, scenarios, thresholds, tiers, approval chain and controls. I directed Claude to write the code, and I can explain every module.

---

## 12. Risks and limits

- Synthetic planted patterns are cleaner than real behaviour; results show the method, not a bank's performance.
- Language-model output can vary run to run; consistency is measured and gated, not assumed.
- API cost depends on run volume; spend caps and no-model mode keep it bounded.
- The approval screen is single-user and local; separate logins for the fictional roles are a demo of segregation of duties, not production access control.
- No real customer, bank, scenario number or figure is used anywhere. Nothing real goes into the repo.

---

## 13. Who did what

Every consequential call (typologies, segments, BTL band, tiers, autonomy limits, approval chain, critical data elements) is the author's. Claude writes the code under the author's direction. Public wording: *"designed the logic and controls and directed an AI coding assistant to build it."*

*End of Blueprint v2.0. Section 5 signed off by the author on 12 December 2026; the eval bar (section 9) and ATLAS critical data elements await confirmation in their phases.*
