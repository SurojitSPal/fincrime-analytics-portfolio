# ARGUS UAT defect log

Synthetic data only. Raised in the cloud run on 30 Dec 2026.

| ID | Title | Test case | Severity | Status |
|---|---|---|---|---|
| D-01 | Fresh install stops: database role argus_app is never created | GOV-01 | Medium | Fixed, retest passed 1 Jan 2027; sign-off pending |
| D-02 | Two link-installer tests fail on today's dashboard | HUB-01, LEA-01 | Low | Fixed, retest passed 1 Jan 2027; sign-off pending |
| D-03 | AEGIS tests that need the optional paid SDK fail instead of skipping | AE-01 | Low | Fixed, retest passed 1 Jan 2027; sign-off pending |
| D-04 | Within-file scaling: an account in 2 complaints scores 80 and is flagged on a small, clean file | DASH-22 | High | Fix built, retest passed; open until pushed and signed |
| D-05 | MuleHunter pane's results workbook trips the real-data check | MH-07 | Medium | Open |
| O-04 | Data check sign-in is a demonstration, not access control | DM-02, DM-05 | Observation | Accepted for the portfolio |
| O-01 | Story card scores are rounded twice | DASH-01, 02, 04, 07 | Not a defect (test oracle) | Closed |
| O-02 | Self-approval is on by default (solo simulation) | GOV-07 | Observation | Accepted for the portfolio |
| O-03 | 4 planted mules not flagged at the default cut-offs | DASH-17 | Observation (known limit) | Accepted, documented |
| D-06 | Scenario MI library check fails on a Windows line-ending checkout | SM-01 | Low | Fixed, retest passed 1 Jan 2027; sign-off pending |
| D-07 | THEMIS tests fail on pandas 2 | TH-01 | Medium | Fixed in commit 506aec5; sign-off pending |
| O-05 | Score cut-off 70 was not recalibrated for the fixed scale | DASH-01 to DASH-08 | Observation | Closed: cut-off stays 70 |
| D-08 | Date-only files: a same-day forward reads as 0 seconds and earns full speed points | DASH-01 to DASH-08 back-test | Medium | Accepted, documented (known limit) |
| D-09 | AEGIS MCP tests fail to load when the mcp package is not installed | AE-01 | Low | Fixed, retest passed 1 Jan 2027; sign-off pending |
| D-10 | UAT data-check script used reasons shorter than the 50-character minimum | DM-10, DM-11 | Low | Fixed, retest passed 1 Jan 2027; sign-off pending |
| O-06 | Power BI local-path check fails on the laptop because of an uncommitted local file | PBI-01 | Observation | Environmental; file left as it is |

## D-01 · Fresh install stops: database role argus_app is never created

- **Found in:** GOV-01, 30 Dec 2026  ·  **Severity:** Medium  ·  **Priority:** Medium  ·  **Status:** Fixed, retest passed 1 Jan 2027; sign-off pending
- **What happened:** roles_phase5.sql grants to the role argus_app, but no file in the repository creates it (it existed on the laptop from an earlier phase). On an empty database phase5_apply.py stops at step 2.
- **Impact:** A new environment (a new laptop, a bank's test server) cannot be set up from the repository alone.
- **Workaround:** Create the role by hand (CREATE ROLE argus_app LOGIN ...) and re-run phase5_apply.py. Used in this run.
- **Fix and retest:** Add a guarded CREATE ROLE IF NOT EXISTS step to the setup, or a setup line in the Phase 5 runbook. Retest GOV-01 on an empty database.
- **Owner:** Surojit (with Claude)  ·  **Target date:** to set
- **Update 1 Jan 2027:** roles_phase5.sql now creates argus_app (read-only, no password in the file) if it is missing. Retested on an empty PostgreSQL 16 database by applying the SQL files in order: role created, its tables read, writes refused, role checks as expected. phase5_apply.py itself was not run in that retest.

## D-02 · Two link-installer tests fail on today's dashboard

- **Found in:** HUB-01, LEA-01, 30 Dec 2026  ·  **Severity:** Low  ·  **Priority:** Low  ·  **Status:** Fixed, retest passed 1 Jan 2027; sign-off pending
- **What happened:** test_link_and_undo_dashboard (Hub) and test_link_installer (LEA desk) copy the live dashboard, which is already linked, and expect an unlinked one. The installers themselves behave correctly (they report "Already linked" or refuse to touch an unexpected file).
- **Impact:** None on the product. A red test that is ignored hides the next real one.
- **Workaround:** None needed for the product.
- **Fix and retest:** Have each test start from an unlinked copy of the dashboard files. Retest HUB-01 and LEA-01.
- **Owner:** Surojit (with Claude)  ·  **Target date:** to set
- **Update 1 Jan 2027:** Both tests now take the add-on's own additions out of the copied dashboard first. Both pass in the cloud (LEA desk with a stand-in for Streamlit).

## D-03 · AEGIS tests that need the optional paid SDK fail instead of skipping

- **Found in:** AE-01, 30 Dec 2026  ·  **Severity:** Low  ·  **Priority:** Low  ·  **Status:** Fixed, retest passed 1 Jan 2027; sign-off pending
- **What happened:** test_claude_backend.py and test_sdk_server_builds import claude_agent_sdk, which is optional and deliberately not installed.
- **Impact:** The AEGIS suite cannot show green on a machine without the paid SDK, so AE-01 is Blocked rather than Pass.
- **Workaround:** Run with --ignore for those tests; the other 39 pass.
- **Fix and retest:** Skip those tests when the SDK is missing. Retest AE-01.
- **Owner:** Surojit (with Claude)  ·  **Target date:** to set
- **Update 1 Jan 2027:** The SDK tests now skip when the SDK is missing. Checked with the SDK hidden: 2 skipped.

## D-04 · Within-file scaling: an account in 2 complaints scores 80 and is flagged on a small, clean file

- **Found in:** DASH-22, 30 Dec 2026  ·  **Severity:** High  ·  **Priority:** High  ·  **Status:** Fix built, retest passed; open until pushed and signed
- **What happened:** The hub score scales each signal from lowest to highest inside the loaded file. In a clean file where nothing repeats, one account seen in just 2 complaints becomes the file's maximum and scores 80, above the 70 cut-off.
- **Impact:** False lead in small or quiet batches. On the 8 demo sheets it does not happen (0 false flags), because each has a real hub at the top. Already listed as a limit on About & limits.
- **Workaround:** Human review of every lead (design choice 10); the count door (5 complaints) is absolute and unaffected.
- **Fix and retest:** Options for the owner: (a) the score door counts only with a minimum number of complaints, e.g. 3; (b) scale against fixed reference values instead of the file; (c) accept the risk for the portfolio and keep it on About & limits. Any change goes through the scenario change register with a back-test on all 8 sheets.
- **Owner:** Surojit (approver)  ·  **Target date:** to set
- **Retest:** 31 Dec 2026 (cloud, layout-update code): option (b), fixed reference scale. Score 28.9, not flagged. 25 of 25 demo checks pass.

## D-05 · MuleHunter pane's results workbook trips the real-data check

- **Found in:** MH-07, 30 Dec 2026  ·  **Severity:** Medium  ·  **Priority:** High  ·  **Status:** Open
- **What happened:** check_screening.py treats any new or changed .xlsx under argus/ as possible real data. The pane ships results/MuleHunter_parallel_pack.xlsx, so the check fails (7 of 8) until it is handled.
- **Impact:** The pane cannot go up under the rule that a push waits for a clean real-data check.
- **Workaround:** Leave the .xlsx out of the commit (the CSV results carry the same figures), or add it to .gitignore.
- **Fix and retest:** Either drop the workbook from the pushed folder and keep the CSVs, or widen the check's allow-list to that one synthetic file with a comment saying why. Retest MH-07 and SCR-04.
- **Owner:** Surojit (with Claude)  ·  **Target date:** Before the pane's push

## O-04 · Data check sign-in is a demonstration, not access control

- **Found in:** DM-02, DM-05, 31 Dec 2026  ·  **Severity:** Observation  ·  **Priority:** -  ·  **Status:** Accepted for the portfolio
- **What happened:** Roles are enforced in the approval code, and the passcode is checked on the sign-in screen and stored as a salted hash. Anyone who can open the folder can delete state/ and start again, and whoever signs a user in first sets that passcode. The README says so.
- **Impact:** Fine for a demo; not access control.
- **Fix and retest:** Go-live condition: the bank's single sign-on and an approval record the users cannot reach.
- **Owner:** Surojit (approver)  ·  **Target date:** to set

## O-01 · Story card scores are rounded twice

- **Found in:** DASH-01, 02, 04, 07, 30 Dec 2026  ·  **Severity:** Not a defect (test oracle)  ·  **Priority:** -  ·  **Status:** Closed
- **What happened:** The dashboard shows scores to 1 decimal (89.5); the cards rounded that again to a whole number (90). Six scores differ by 1 from rounding the raw score (89.45). The engine is right; the expected values were coarse.
- **Impact:** A strict comparison would have reported 4 false failures.
- **Fix and retest:** UAT compares within 0.5 of the card. Optional: show one decimal on future cards.
- **Owner:** Surojit  ·  **Target date:** Closed 30 Dec 2026

## O-02 · Self-approval is on by default (solo simulation)

- **Found in:** GOV-07, 30 Dec 2026  ·  **Severity:** Observation  ·  **Priority:** -  ·  **Status:** Accepted for the portfolio
- **What happened:** ALLOW_SELF_APPROVAL = True in governance/config.py, so one person can be maker and checker; every such decision is labelled "self-approved (solo simulation)". phase5_apply.py also defaults the checker id to the maker's.
- **Impact:** Fine for a one-person demo; not acceptable in a bank.
- **Fix and retest:** Go-live condition: set it to False and name a second checker.
- **Owner:** Surojit (approver)  ·  **Target date:** to set

## O-03 · 4 planted mules not flagged at the default cut-offs

- **Found in:** DASH-17, 30 Dec 2026  ·  **Severity:** Observation (known limit)  ·  **Priority:** -  ·  **Status:** Accepted, documented
- **What happened:** Two layer-1 ring accounts on sheet 2 and two ring accounts on sheet 4 sit in 4 complaints each with scores below 70, so neither door opens. Both cards say so in advance.
- **Impact:** Recall 41 of 45 on the demo set.
- **Workaround:** Accounts just below the cut-offs show in the watch range.
- **Fix and retest:** Threshold tuning belongs to THEMIS with a held-out back-test, not a UAT change.
- **Owner:** Surojit  ·  **Target date:** to set

## D-06 · Scenario MI library check fails on a Windows line-ending checkout

- **Found in:** SM-01, 31 Dec 2026  ·  **Severity:** Low  ·  **Priority:** Low  ·  **Status:** Fixed, retest passed 1 Jan 2027; sign-off pending
- **What happened:** test_library_copy_is_unchanged compares a SHA-256 of the file bytes. With Git's Windows line endings (autocrlf) the bytes differ, so it fails: 1 failed, 24 passed, also on the untouched repository.
- **Impact:** None on the product. A red test that is ignored hides the next real one.
- **Workaround:** Expect this one failure on Windows.
- **Fix and retest:** Normalise line endings before hashing, or mark the file eol=lf in .gitattributes. Retest SM-01.
- **Owner:** Surojit (with Claude)  ·  **Target date:** to set
- **Update 1 Jan 2027:** The fingerprint check ignores line endings. Retested on a Windows-style checkout: 25 passed.

## D-07 · THEMIS tests fail on pandas 2

- **Found in:** TH-01, 31 Dec 2026  ·  **Severity:** Medium  ·  **Priority:** Medium  ·  **Status:** Fixed in commit 506aec5; sign-off pending
- **What happened:** With pandas 2.3.3 a pd.Timedelta added to a numpy time becomes a Timestamp that searchsorted rejects: 9 failed, 25 errors. Passes on pandas 3. Same on the untouched repository.
- **Impact:** THEMIS measures cannot run on a pandas 2 machine.
- **Workaround:** Run on pandas 3.
- **Fix and retest:** themis-pandas2.patch (own commit): 56 pass; 1 fails only because psycopg2 is not installed in that cloud run.
- **Owner:** Surojit (with Claude)  ·  **Target date:** to set
- **Update 1 Jan 2027:** Patch pushed in commit 506aec5. Cloud retest: 56 passed; 1 needs psycopg2, which that machine does not have.

## O-05 · Score cut-off 70 was not recalibrated for the fixed scale

- **Found in:** DASH-01 to DASH-08, 31 Dec 2026  ·  **Severity:** Observation  ·  **Priority:** -  ·  **Status:** Closed: cut-off stays 70
- **What happened:** On the 8 demo sheets 9 of the 43 flagged accounts now score 70 or more, against 17 before. The same accounts are still flagged, because the 5-complaint count catches the rest. A 3-minute pass-through now earns about 12 of the 20 speed points.
- **Impact:** The score door does less and the count rule carries more of the detection. A mule with fewer than 5 complaints has less chance of being flagged on score.
- **Workaround:** The count rule and human review.
- **Fix and retest:** Threshold and speed-scale calibration with a held-out back-test through the scenario change register (THEMIS).
- **Owner:** Surojit (approver)  ·  **Target date:** to set
- **Update 1 Jan 2027:** Owner's decision: keep 70. Back-test of 31 Dec (synthetic data): all 119 planted hubs in the held-out batches are caught at 70, and the held-out gain from a lower cut-off nearly goes away when same-day forwarding counts as 1 hour (D-08). On the 8 demo sheets a cut-off of 50 would catch 44 of 45 instead of 41 with no false flag; that gain is left on the table for now.

## D-08 · Date-only files: a same-day forward reads as 0 seconds and earns full speed points

- **Found in:** DASH-01 to DASH-08 back-test, 31 Dec 2026  ·  **Severity:** Medium  ·  **Priority:** Medium  ·  **Status:** Accepted, documented (known limit)
- **What happened:** When a file's dates carry no clock time, money received and sent on the same day gives a gap of 0 seconds, so the speed signal gets all 20 points.
- **Impact:** The hub score of an account in a date-only file can be higher than the real timing would give.
- **Workaround:** Read the speed part of such a score as an upper estimate; human review of every lead.
- **Fix and retest:** Not changed before the freeze. Stated on About & limits (1 Jan 2027). A later change would treat a same-day gap without clock times as not measured, with a back-test.
- **Owner:** Surojit (approver)  ·  **Target date:** to set

## D-09 · AEGIS MCP tests fail to load when the mcp package is not installed

- **Found in:** AE-01, 1 Jan 2027  ·  **Severity:** Low  ·  **Priority:** Low  ·  **Status:** Fixed, retest passed 1 Jan 2027; sign-off pending
- **What happened:** test_mcp_stdio.py and test_core_guards.py import mcp at the top, so both files fail at collection on a computer without it (laptop UAT run).
- **Impact:** None of the tests in those two files run on such a computer.
- **Workaround:** Skip those files by hand.
- **Fix and retest:** The MCP tests now skip; the other guardrail tests run. Checked in the cloud with mcp hidden.
- **Owner:** Surojit (with Claude)  ·  **Target date:** Closed 1 Jan 2027

## D-10 · UAT data-check script used reasons shorter than the 50-character minimum

- **Found in:** DM-10, DM-11, 1 Jan 2027  ·  **Severity:** Low  ·  **Priority:** Low  ·  **Status:** Fixed, retest passed 1 Jan 2027; sign-off pending
- **What happened:** dm_checks.py typed go-on reasons under 50 characters, so the add-on refused them and DM-10 to DM-16 did not run (laptop UAT run). A fault in the test script, not in Argus.
- **Impact:** Seven cases were not run.
- **Workaround:** None.
- **Fix and retest:** Reasons lengthened. Full script rerun in the cloud: 16 of 16 passed.
- **Owner:** Surojit (with Claude)  ·  **Target date:** Closed 1 Jan 2027

## O-06 · Power BI local-path check fails on the laptop because of an uncommitted local file

- **Found in:** PBI-01, 1 Jan 2027  ·  **Severity:** Observation  ·  **Priority:** -  ·  **Status:** Environmental; file left as it is
- **What happened:** expressions.tmdl on the laptop has an uncommitted local change that holds a local folder, so test_no_local_path_in_model fails there.
- **Impact:** None on the public repository, as long as that file is not committed with the folder in it.
- **Workaround:** Run set_data_folder.py --reset before any commit of that file.
- **Fix and retest:** No change.
- **Owner:** Surojit  ·  **Target date:** -
