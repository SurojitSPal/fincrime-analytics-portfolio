# ARGUS UAT plan

Synthetic data only. Prepared 30 Dec 2026. Code under test: GitHub main at commit 5f95efa (30 Dec 2026), plus the MuleHunter parallel-run pane from the project folder (not yet pushed; files as of 30 Dec, 2:24 PM IST, typology MI still being finished).

## Purpose

Check, before any Argus change is called ready, that each part does what its README and story cards say it does, on synthetic data with known answers, and record the evidence so a second person could repeat every result. This is user acceptance testing (UAT): the business owner's check that the change is fit for use. It comes after the builders' own system and integration testing (SIT), which here is each add-on's automated test suite.

## In scope

- Dashboard and scoring engine (hub rule, sliders, Ask ARGUS, Benford, untidy rows), on all 8 demo sheets
- Governance on PostgreSQL: batch loading, data-quality gate, maker-checker review, database roles, audit chain, lead-pack integrity
- NCRP loader and Phase 7 analysis checks; Phase 8 AI risk score self-check
- Add-ons: Command Center, Hub, Sanctions screening, LEA requests desk, TM alerts, Scenario lab, Review desk, Scenario MI, Power BI MI
- THEMIS and ATLAS (TM effectiveness and threshold tuning), including the SQL engine against its Python reference
- AEGIS (AI governance agents) in no-model mode
- MuleHunter parallel-run pane (simulated MuleHunter-style score, not yet pushed)

## Out of scope

- Real data of any kind. Every file is synthetic; account numbers start 9999, bank SYNB
- Performance and load testing (Argus is a one-user tool on one computer)
- Security penetration testing
- Paid AI runs (the optional Claude backend of AEGIS, THEMIS-Agent and ATLAS)

## Entry criteria (before testing starts)

- The code under test is named by commit (see the Read me sheet) and does not change during the run
- The 8 demo sheets, their answer keys and the expected-results file (expected/story_card_expected.csv) are in place
- Each add-on's automated tests (SIT) have been run and their result is known
- Test environment ready: Python with the Hub's package list; PostgreSQL for the GOV and TH cases
- Test cases reviewed by the checker before execution

## Exit criteria (before sign-off)

- Every test case has a status: Pass, Fail, Blocked or Not run with a reason
- No open Critical or High defect
- Every open Medium defect has either a fix with a passed retest, or an accepted-risk decision by the approver, with a date
- All laptop cases run, or each one left out is named on the sign-off sheet
- Evidence saved for every Pass and Fail (results file, screenshot or log)
- Sign-off sheet completed by maker, checker and approver

## Roles

| Role | Does |
|---|---|
| Maker (tester) | Runs each test case, records the actual result and the evidence, raises defects |
| Checker (reviewer) | Re-performs a sample of passed cases and every failed one, checks the evidence, agrees severity |
| Approver (business owner) | Decides go, conditional go or no-go, and accepts or rejects open risks in writing |

Argus is a one-person project, so Surojit holds all three roles. As in Argus's own maker-checker step, a sign-off by one person is labelled "self-approved (solo simulation)". In a bank the three are different people.

## How expected results are set

- Expected results come from sources written before the run: each story card's flagged-accounts table and figures, the planted answer keys, the README and runbooks. Never from the run itself. When a change alters the scoring rule, expected scores are worked again from the written rule by a separate calculation and signed by the checker (CHANGE_NOTE.md).
- Automated where the result is a number (uat_checks.py compares the engine's output with the expected-results file). By hand where the result is something a person sees on a screen.
- Positive tests (the right accounts are flagged) and negative tests (a clean batch flags nothing; a forbidden write is refused; a tampered record is caught).
- Regression: Run_UAT.bat repeats every automated case after any change, so a fix in one part cannot quietly break another.

## Environments

| Where | What |
|---|---|
| Cloud, 30 Dec 2026 | Linux, Python 3.13, PostgreSQL 16 (a throwaway test database), fresh copy of the GitHub repository. Screens opened headless (no browser). |
| Laptop | Windows, Anaconda base Python, PostgreSQL 18, browser. Needed for anything a person must see, click or download. |

## Defect severity

| Severity | Meaning |
|---|---|
| Critical | A control can be bypassed, data is lost or wrong leads reach investigators. Blocks go-live; no workaround. |
| High | A main function is wrong or unusable and there is no workaround. Blocks go-live. |
| Medium | Wrong in some cases, or a workaround exists. Go-live only with a fix or a written accepted-risk decision. |
| Low | Cosmetic, documentation or test-tooling issue. Does not block go-live. |

## Test case statuses

- **Pass:** actual matches expected, evidence saved.
- **Fail:** actual differs from expected; a defect is raised.
- **Blocked:** the case could not run for a reason outside the thing under test (environment, missing tool).
- **Not run:** planned but not yet executed (here: the laptop cases).

## Results so far

95 test cases: 71 pass, 5 fail, 3 blocked, 16 not run yet. See TEST_CASES.md, DEFECT_LOG.md and SIGN_OFF.md.
