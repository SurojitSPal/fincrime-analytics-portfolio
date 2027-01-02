# ARGUS UAT sign-off

Synthetic data only. Code under test: GitHub main at commit 5f95efa (30 Dec 2026), plus the MuleHunter parallel-run pane from the project folder (not yet pushed; files as of 30 Dec, 2:24 PM IST, typology MI still being finished).

## Summary

- Test cases: 95 (71 pass, 5 fail, 3 blocked, 16 not run yet)
- Defects (updated 1 Jan 2027): D-04 High (fix built and retested, awaiting sign-off); D-01 and D-07 Medium and D-02, D-03, D-06, D-09 and D-10 Low fixed, awaiting sign-off; D-05 Medium open; D-08 Medium accepted as a known limit. Observations O-02, O-03 and O-04 accepted for the portfolio; O-05 closed, cut-off stays 70; O-06 environmental; O-01 closed.
- Recommendation prepared for the approver: **conditional go for portfolio use**, once the conditions below are met. Not for use on real data.

## Conditions

1. Data check and approval: DM-00 and DM-18 retested after the layout tidy and one-settings-box pushes, and DM-19 to DM-21 run on the laptop
2. D-01 fixed and GOV-01 retested on an empty database, or the manual step written into the Phase 5 runbook
3. D-05 resolved before the MuleHunter pane is pushed, and MH-07 retested
4. D-04: owner accepts the fix (option b, fixed scale) after it is pushed; O-05 (score cut-off not recalibrated) decided or accepted with a date
5. All laptop cases run and their actual results entered
6. ALLOW_SELF_APPROVAL set to False before any use beyond the portfolio (O-02)
7. Re-baselined expected results (CHANGE_NOTE.md) reviewed and accepted by the checker: they were written after the code change, from the written rule

## Decision

- [ ] Go   - [ ] Conditional go   - [ ] No-go

| Role | Name | Decision / comment | Date |
|---|---|---|---|
| Maker (tester) |  |  |  |
| Checker (reviewer) |  |  |  |
| Approver (business owner) |  |  |  |

Argus is a one-person project, so Surojit holds all three roles. As in Argus's own maker-checker step, a sign-off by one person is labelled "self-approved (solo simulation)". In a bank the three are different people.

## Laptop cases left out (if any)

| ID | Reason |
|---|---|
|  |  |
