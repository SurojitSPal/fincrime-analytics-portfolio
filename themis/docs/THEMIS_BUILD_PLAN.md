# THEMIS trimmed build plan (from blueprint v1.1)

12 Dec 2026. Synthetic data only throughout.

**Scope:** modules 1 to 4 and the Streamlit tuning console first. Module 7's periodic reporting becomes a Streamlit tab with a PDF pack instead of Power BI. Module 5 (GenAI calibration memo) stays small. Same PC setup as ARGUS: Python, local PostgreSQL (own `themis` database), Streamlit on 127.0.0.1 only.

**Version note:** a THEMIS-Agent version (blueprint v2.0) has been proposed and you haven't chosen yet. Phase 1 below is shared by both versions and is built. Phases 2 to 8 are the v1.1 plan and wait on your choice.

**Protocol (blueprint section 21):** each phase ships with its runbook, tests and a one-page defence sheet, and you read and defend it before the next starts.

| Phase | Deliverable | Defence questions | Tests | Days |
|---|---|---|---|---|
| **P1 Data foundation** (built) | Synthetic rulebook (12 scenarios), 13-behaviour taxonomy, generator (800 accounts, 12 months), PostgreSQL schema, loader with checks | Why trust synthetic data? How do you know the data has the shape you claim? Whose thresholds are these? | Rulebook complete; generator repeatable; all 165 planted cases land where planned; gaps, overlaps, band signal and segment mis-fit exist; no real-institution terms; database load and 22 checks | 1 |
| **P2 Rule engine** | One parameterised SQL query per logic template, reading `scenarios`; writes `alerts` with run id and threshold at fire | Does the engine read the rules as written? Why SQL and not Python? What happens when a parameter changes? | Alerts reconcile account by account with the Phase 1 reference measures; re-run gives identical alerts; a changed threshold changes only that scenario | 1 |
| **P3 Coverage and gaps (M1)** | Typology-by-scenario coverage matrix; fire-overlap table (% of shared accounts); redundancy findings | How do you define redundancy? Is a catch-all rule real coverage? Why behaviours, not just typologies? | Finds both planted gaps (STR-B3, THG-B3); flags THM-03/04 and THM-05/06; marks incidental catch-all coverage separately | 1 |
| **P4 Threshold sweep and below-the-line (M2)** | Per-scenario curve of alert volume against detection over a threshold range; 70-100% band sample with a raised-miss-probability tier per scenario | Why 70-100%? Isn't BTL just lowering thresholds? How do you estimate misses with no ground truth? | Curves monotonic; band counts match reference measures; planted BTL positives appear in the band; output wording never says "confirmed miss" | 1.5 |
| **P5 Segment thresholds (M3)** | KMeans on behaviour features reconciled to the 4 segments; per-segment threshold proposals with the mis-fit evidence | Why not one threshold? Doesn't segmenting by occupation discriminate? What if clusters disagree with segments? | Shows THM-05 over-firing on SME and under-firing on new-to-bank; proposals cut SME alerts without losing planted SME positives; seed-stable clusters | 1 |
| **P6 Tiered scorecard (M4)** | Per scenario and segment: false-positive rate, alert-to-case yield, productivity; Green/Amber/Red by cost-of-detection against cost-of-miss | Why tiers, not a cutoff? Is the yield proxy fair? What moves a scenario between tiers? | Tier rules applied as written; hand-checked figures for 3 scenarios; a planted noisy scenario lands Red | 1 |
| **P7 Tuning console and reporting tab (M6, M7 folded)** | Streamlit on 127.0.0.1: candidate scenario entry to a staging table, live overlap, live tier, threshold slider; reporting tab with month/quarter selector, tier movements and a PDF pack | Is this deployed? Does the UI duplicate rule logic? How do you stop a test scenario overwriting the baseline? | Console calls the same engine functions (no logic in the UI); staging never changes `scenarios` without explicit save; banner and wording checks; PDF builds in memory | 2 |
| **P8 Calibration memo (M5, small) and defence pack** | Template-filled calibration rationale and model-change memo from the P3 to P6 outputs; optional AI drafting with prompts logged and your sign-off required; final defence pack | Who wrote the memo? What if the AI drafts something wrong? Why is it regulator-facing? | Memo figures match the scorecard exactly; nothing marked final without sign-off; prompt log complete | 1 |

**Total:** about 9.5 working days at the ARGUS pace.

## Changes from blueprint v1.1, for the next blueprint revision

1. Section 7 says "extend the TYPHON generator". TYPHON isn't built, so THEMIS has its own generator in the ARGUS style.
2. Module 7 moves from Power BI or Tableau to a Streamlit tab with a PDF pack. Power BI can connect to the same tables later.
3. Module 5 is a template-filled memo first; AI drafting is optional. An AI model call has a running cost and needs a key on your PC, so that is your decision.
4. The engine is SQL (as section 10 says), checked against an independent Python reading of the rulebook.
