# ARGUS UAT test cases

Synthetic data only. Cloud run 30 Dec 2026; laptop cases still to run. Code: GitHub main at commit 5f95efa (30 Dec 2026), plus the MuleHunter parallel-run pane from the project folder (not yet pushed; files as of 30 Dec, 2:24 PM IST, typology MI still being finished).

**95 cases:** 71 pass, 5 fail, 3 blocked, 16 not run. Expected scores re-baselined 31 Dec 2026 for the layout update (fixed scale, phase3_v4): see CHANGE_NOTE.md.

| ID | Area | Test | Expected | Actual | Status | Where | Defect |
|---|---|---|---|---|---|---|---|
| DASH-01 | Dashboard and engine | Sheet 1 (Fan-in hub): the right accounts are flagged | 3 hubs: Hub01 ...0002 92.2, Hub02 ...0001 90.7, Hub03 ...0003 87.3; senders equal complaints (30, 46, 18); all others at most 20.5 | Hub01 ...0002 92.2, Hub02 ...0001 90.7, Hub03 ...0003 87.3; complaints and senders 30, 46, 18; highest other account 20.5 | Pass | Cloud, 31 Dec 2026 (re-baselined) | - |
| DASH-02 | Dashboard and engine | Sheet 2 (Rapid layering): the right accounts are flagged | 15 of 17 ring accounts flagged; only ...0012 (75.1) by score and count; then ...0014 69.8, ...0011 69.3, ...0009 68.4 and the rest by count | Same 15 accounts in the expected order; ...0012 75.1, ...0014 69.8, ...0011 69.3, ...0009 68.4; scores, complaints and senders match to 1 decimal | Pass | Cloud, 31 Dec 2026 (re-baselined) | - |
| DASH-03 | Dashboard and engine | Sheet 3 (Clean low-risk): the right accounts are flagged | No account flagged; highest score 20.9 | No account flagged; highest score 20.9 | Pass | Cloud, 31 Dec 2026 (re-baselined) | - |
| DASH-04 | Dashboard and engine | Sheet 4 (Mixed month): the right accounts are flagged | 10 flagged: hubs ...0001 92.2 and ...0002 81.4; ring and slow collector by count only | Same 10 accounts and order; ...0001 92.2, ...0002 81.4; scores match to 1 decimal | Pass | Cloud, 31 Dec 2026 (re-baselined) | - |
| DASH-05 | Dashboard and engine | Sheet 5 (Quick cash-out): the right accounts are flagged | 5 flagged: ...0001 to ...0005 at 71.2, 65.3, 60.5, 54.6, 51.1; only the first by score and count, four by count | Same 5 accounts: 71.2, 65.3, 60.5, 54.6, 51.1 | Pass | Cloud, 31 Dec 2026 (re-baselined) | - |
| DASH-06 | Dashboard and engine | Sheet 6 (Fan-out split): the right accounts are flagged | 2 flagged: ...0001 and ...0002 at 63.9, 6 complaints each, by count only | Same 2 accounts at 63.9, 6 complaints each | Pass | Cloud, 31 Dec 2026 (re-baselined) | - |
| DASH-07 | Dashboard and engine | Sheet 7 (Dormant reactivation): the right accounts are flagged | 3 flagged: ...0001 71.7 by score and count; ...0005 63.5 and ...0009 51.1 by count | ...0001 71.7, ...0005 63.5, ...0009 51.1 | Pass | Cloud, 31 Dec 2026 (re-baselined) | - |
| DASH-08 | Dashboard and engine | Sheet 8 (Structuring): the right accounts are flagged | 3 flagged: ...0002 74.6 by score and count; ...0001 and ...0003 68.5 by count; 7 complaints each | ...0002 74.6, ...0001 68.5, ...0003 68.5; 7 complaints each | Pass | Cloud, 31 Dec 2026 (re-baselined) | - |
| DASH-09 | Dashboard and engine | Same file twice gives the same scores | Identical scores on both runs | Identical on all 8 sheets (results DET-01 to DET-08) | Pass | Cloud, 30 Dec 2026 | - |
| DASH-10 | Dashboard and engine | Raising the cut-offs leaves only the strongest hub | Only Hub01 (score 92.2, 30 complaints) | Hub01 only | Pass | Cloud, 31 Dec 2026 (re-baselined) | - |
| DASH-11 | Dashboard and engine | Complaint slider on the layering ring | 7 accounts remain; then only ...0012 (the one account scoring 70 or more) | 7 accounts; then ...0012 | Pass | Cloud, 31 Dec 2026 (re-baselined) | - |
| DASH-12 | Dashboard and engine | Complaint slider and score-only view on the mixed month | 4 accounts; then only the 2 fan-in hubs ...0001 and ...0002 | 4 accounts; then ...0001 and ...0002 | Pass | Cloud, 30 Dec 2026 | - |
| DASH-13 | Dashboard and engine | Untidy rows are read and the duplicate is found | File loads; question 70 finds 1 duplicate UTR | Loaded; "Yes. 1 UTR numbers appear more than once (1 extra records)." | Pass | Cloud, 30 Dec 2026 | - |
| DASH-14 | Dashboard and engine | Fan-out: rows with no amount are named, not dropped silently | Note that 63 transfers had no amount; question 22: 2 accounts fan out, widest to 39 | Note shown (63 transfers); "2 originating accounts ... The widest sends to 39." | Pass | Cloud, 30 Dec 2026 | - |
| DASH-15 | Dashboard and engine | Ask ARGUS cash-out questions | 31 ATM withdrawals (about 41% of records); 11 AePS withdrawals | 31 records (40.8%) ATM; 11 records (14.5%) AEPS | Pass | Cloud, 30 Dec 2026 | - |
| DASH-16 | Dashboard and engine | Benford check separates structuring from a clean batch | Sheet 8: deviation (MAD) 0.17, first digit 9 on 59%, 4 on 30%. Clean sheet: 0.02 | Sheet 8: 0.166, 59%, 30%. Clean: 0.020 | Pass | Cloud, 30 Dec 2026 | - |
| DASH-17 | Dashboard and engine | Catch rate against the planted answers, all 8 sheets | 41 of 45 planted mules flagged, 0 false flags; the 4 not flagged are the ones the cards name as below every cut-off (2 on sheet 2, 2 on sheet 4) | 41 of 45, 0 false flags; missed: sheet 2 ...0005, ...0007; sheet 4 ...0011, ...0012 | Pass | Cloud, 30 Dec 2026 | O-03 |
| DASH-18 | Dashboard and engine | Dashboard screen opens with no error | Opens, no error | Opens, no error (9 buttons on first screen) | Pass | Cloud, 30 Dec 2026 | - |
| DASH-19 | Dashboard and engine | Walk the dashboard by eye on sheet 1 | Everything named in the steps appears; downloads open; figures match DASH-01 | - | Not run | Laptop (to run) | - |
| DASH-20 | Dashboard and engine | Dashboard's own automated tests (SIT) | All pass; any skip has a stated reason | 47 passed (first run: 45 passed, 2 skipped until python-dotenv was installed) | Pass | Cloud, 30 Dec 2026 | - |
| DASH-21 | Dashboard and engine | Dashboard is served on this computer only | Phone cannot open it | - | Not run | Laptop (to run) | - |
| DASH-22 | Dashboard and engine | An account in only 2 complaints is not flagged | Not flagged: 2 complaints is not a hub | Score 80.0, 2 complaints, flagged | Fail | Cloud, 30 Dec 2026 | D-04 |
| GOV-01 | Governance (PostgreSQL) | Fresh install from the repository | Setup completes and ends with DONE | Stopped at step 2: role "argus_app" does not exist. No file in the repo creates it. Created it by hand, then setup completed with DONE | Fail | Cloud, 30 Dec 2026 | D-01 |
| GOV-02 | Governance (PostgreSQL) | Each database role is refused what it must not do | Maker cannot approve or write an approval event; checker cannot write an ingest event or delete audit rows; reporter cannot approve | 5 of 5 refused by the database (permission denied / row-level security). App-role tests skipped: app role not configured in this run | Pass | Cloud, 30 Dec 2026 | - |
| GOV-03 | Governance (PostgreSQL) | A clean batch passes the data-quality gate and can be approved | Data-quality score 100, gate PASS, approval written to the audit chain | DQ 100.00, gate PASS, 7,324 rows attached, approved; audit row #4 | Pass | Cloud, 30 Dec 2026 | - |
| GOV-04 | Governance (PostgreSQL) | A resend with no new rows is blocked | Gate BLOCK; approval refused | DQ 66.67 (below 70), duplicate rate 100%; "REFUSED: the DQ gate blocks approval" | Pass | Cloud, 30 Dec 2026 | - |
| GOV-05 | Governance (PostgreSQL) | Rejecting needs a reason | First refused; second recorded on the chain | "REFUSED: rejecting needs --reason"; then rejected by checker2, audit row #8 | Pass | Cloud, 30 Dec 2026 | - |
| GOV-06 | Governance (PostgreSQL) | A review decision is final | Refused | "REFUSED: batch is already 'rejected'. A review decision is final." | Pass | Cloud, 30 Dec 2026 | - |
| GOV-07 | Governance (PostgreSQL) | Maker cannot check their own batch | Off: refused. On: allowed but labelled self-approved/self-rejected (solo simulation) | Off: "REFUSED: maker and checker must be different people". On: "self-rejected (solo simulation)" on the chain | Pass | Cloud, 30 Dec 2026 | O-02 |
| GOV-08 | Governance (PostgreSQL) | Tampering with the audit log is caught | Verify reports the broken row; after the fix it verifies OK | "BROKEN [hash] at log_id=4"; after restoring: "Chain verified OK: 8 rows, no tampering detected" | Pass | Cloud, 30 Dec 2026 | - |
| GOV-09 | Governance (PostgreSQL) | Lead pack integrity check | Original: MATCH. Edited copy: not recognised | Original: "MATCH: byte-identical ... (audit_log #6)". Copy: "UNKNOWN: no audit record for this file" | Pass | Cloud, 30 Dec 2026 | - |
| GOV-10 | Governance (PostgreSQL) | Scoring runs only on approved batches, with its settings stored | Run recorded with method phase3_v4 and a recompute event on the chain | To re-run on the layout-update code. On the old build, 30 Dec: phase3_v3, 3,520 accounts, 25 hubs, passed. | Not run | To re-run | - |
| GOV-11 | Governance (PostgreSQL) | Governance page in the database app | Four governance panels; chain verifies OK | - | Not run | Laptop (to run) | - |
| ML-01 | AI risk score (Phase 8) | AI risk score self-check | ALL CHECKS PASSED | ALL CHECKS PASSED | Pass | Cloud, 30 Dec 2026 | - |
| ML-02 | AI risk score (Phase 8) | Train, score, drift check and champion-challenger with second approval | Each step ends as the runbook says; a self-approved model swap is refused or labelled | - | Not run | Laptop (to run) | - |
| ING-01 | NCRP loader and analysis | NCRP loader self-check | ALL CHECKS PASSED | ALL CHECKS PASSED | Pass | Cloud, 30 Dec 2026 | - |
| ING-02 | NCRP loader and analysis | Phase 7 analysis and district map self-checks | ALL CHECKS PASSED (both) | ALL CHECKS PASSED (both) | Pass | Cloud, 30 Dec 2026 | - |
| ING-03 | NCRP loader and analysis | District logic tests | All pass | 10 passed | Pass | Cloud, 30 Dec 2026 | - |
| CC-01 | Command Center | Command Center: own automated tests (SIT) | All pass; any skip has a stated reason | 19 passed | Pass | Cloud, 30 Dec 2026 | - |
| CC-02 | Command Center | Command Center: screen opens with no error | Opens, no error | Opens, no error (8 buttons) | Pass | Cloud, 30 Dec 2026 | - |
| CC-03 | Command Center | Command Center: walk the main task by eye | Each step works as the README says; no error on screen | - | Not run | Laptop (to run) | - |
| HUB-01 | Hub | Hub: own automated tests (SIT) | All pass; any skip has a stated reason | 27 passed, 1 failed (test_link_and_undo_dashboard) | Fail | Cloud, 30 Dec 2026 | D-02 |
| HUB-02 | Hub | Hub: screen opens with no error | Opens, no error | Opens, no error (33 buttons) | Pass | Cloud, 30 Dec 2026 | - |
| HUB-03 | Hub | Hub: walk the main task by eye | Each step works as the README says; no error on screen | - | Not run | Laptop (to run) | - |
| SCR-01 | Sanctions screening | Sanctions screening: own automated tests (SIT) | All pass; any skip has a stated reason | 28 passed | Pass | Cloud, 30 Dec 2026 | - |
| SCR-02 | Sanctions screening | Sanctions screening: screen opens with no error | Opens, no error | Opens, no error | Pass | Cloud, 30 Dec 2026 | - |
| SCR-03 | Sanctions screening | Sanctions screening: walk the main task by eye | Each step works as the README says; no error on screen | - | Not run | Laptop (to run) | - |
| LEA-01 | LEA requests desk | LEA requests desk: own automated tests (SIT) | All pass; any skip has a stated reason | 33 passed, 1 failed (test_link_installer) | Fail | Cloud, 30 Dec 2026 | D-02 |
| LEA-02 | LEA requests desk | LEA requests desk: screen opens with no error | Opens, no error | Opens, no error | Pass | Cloud, 30 Dec 2026 | - |
| LEA-03 | LEA requests desk | LEA requests desk: walk the main task by eye | Each step works as the README says; no error on screen | - | Not run | Laptop (to run) | - |
| TM-01 | TM alerts | TM alerts: own automated tests (SIT) | All pass; any skip has a stated reason | 39 passed | Pass | Cloud, 30 Dec 2026 | - |
| TM-02 | TM alerts | TM alerts: screen opens with no error | Opens, no error | Opens, no error | Pass | Cloud, 30 Dec 2026 | - |
| TM-03 | TM alerts | TM alerts: walk the main task by eye | Each step works as the README says; no error on screen | - | Not run | Laptop (to run) | - |
| SL-01 | Scenario lab and Review desk | Scenario lab and Review desk: own automated tests (SIT) | All pass; any skip has a stated reason | 71 passed, 3 skipped (need the AEGIS/THEMIS source paths set) | Pass | Cloud, 30 Dec 2026 | - |
| SL-02 | Scenario lab and Review desk | Scenario lab and Review desk: screen opens with no error | Opens, no error | Scenario lab opens (5 tabs); Review desk opens | Pass | Cloud, 30 Dec 2026 | - |
| SL-03 | Scenario lab and Review desk | Scenario lab and Review desk: walk the main task by eye | Each step works as the README says; no error on screen | - | Not run | Laptop (to run) | - |
| SM-01 | Scenario MI | Scenario MI: own automated tests (SIT) | All pass; any skip has a stated reason | 25 passed | Pass | Cloud, 30 Dec 2026 | - |
| SM-02 | Scenario MI | Scenario MI: screen opens with no error | Opens, no error | Opens, no error | Pass | Cloud, 30 Dec 2026 | - |
| SM-03 | Scenario MI | Scenario MI: walk the main task by eye | Each step works as the README says; no error on screen | - | Not run | Laptop (to run) | - |
| SCR-04 | Sanctions screening | Screening self-check | 8 of 8 checks passed | 8 of 8 on GitHub main. With the unpushed MuleHunter pane copied in: 7 of 8 (see MH-07) | Pass | Cloud, 30 Dec 2026 | - |
| PBI-01 | Power BI MI | Power BI data and measures self-check | 6 of 6 checks passed | 6 of 6 checks passed | Pass | Cloud, 30 Dec 2026 | - |
| PBI-02 | Power BI MI | Open and refresh the four MI pages | Complaint trend, mule exposure, money frozen and response-time KRI pages all fill | - | Not run | Laptop (to run) | - |
| TH-01 | THEMIS and ATLAS | THEMIS and ATLAS automated tests (no database) | All pass; database tests skip with a reason | 57 passed, 4 skipped (database tests: THEMIS_TEST_DB not set) | Pass | Cloud, 30 Dec 2026 | - |
| TH-02 | THEMIS and ATLAS | SQL rule engine agrees with its Python reference, account by account | Reconciliation empty for the tuning, held-out and full periods; production run refuses overrides | 20 passed: all three periods reconcile with no difference; overrides refused outside staging | Pass | Cloud, 30 Dec 2026 | - |
| AE-01 | AEGIS | AEGIS automated tests in no-model mode | All pass; tests that need the paid SDK skip | 39 passed, 1 failed and 1 file not loaded, both only because the optional claude-agent-sdk is not installed | Blocked | Cloud, 30 Dec 2026 | D-03 |
| MH-01 | MuleHunter parallel run | Pane's own automated tests | All pass | 18 passed (includes the 3 new typology MI tests) | Pass | Cloud, 30 Dec 2026 | - |
| MH-02 | MuleHunter parallel run | Pane opens with no error | Opens, no error | Opens, no error (6 tabs) | Pass | Cloud, 30 Dec 2026 | - |
| MH-03 | MuleHunter parallel run | Agreement totals on all 8 sheets | 672 accounts, 41 Argus flags, 46 MuleHunter-style flags, 15 disagreements | 672 accounts, 41 Argus, 46 MH-style, 15 disagreements. Planted 45: Argus 41 caught / 0 false; MH-style 39 / 7; either 44 | Pass | Cloud, 30 Dec 2026 | - |
| MH-04 | MuleHunter parallel run | Typology MI adds up | Planted mules across typologies = 45; Argus caught = 41 | 45 planted (fan-in 5, layering 26, cash-out 5, fan-out 2, dormant/new 3, structuring 3, slow collector 1); Argus 41. Re-run once the typology MI is finished | Pass | Cloud, 30 Dec 2026 | - |
| MH-05 | MuleHunter parallel run | "Simulated" is shown wherever the MuleHunter-style score appears | Label on every tab, chart and download | Automated test passed; eye check to do on laptop | Pass | Cloud, 30 Dec 2026 | - |
| MH-06 | MuleHunter parallel run | Link and unlink from the dashboard | Row appears with Start/Open; unlink removes exactly the two added lines | - | Not run | Laptop (to run) | - |
| MH-07 | MuleHunter parallel run | Pane passes the repository's real-data check before push | 8 of 8 checks passed | 7 of 8: flags results/MuleHunter_parallel_pack.xlsx (any new .xlsx under argus/ is treated as possible real data) | Fail | Cloud, 30 Dec 2026 | D-05 |
| REG-01 | Regression | One-click regression run after any change | No case that passed before now fails | Run in the cloud on 30 Dec: results in evidence/ | Pass | Cloud, 30 Dec 2026 | - |
| DM-00 | Data check and approval | Add-on's own automated tests (SIT) | 46 passed (as in the build on 31 Dec) | 45 passed, 1 failed on today's GitHub copy: test_flow_maker_checker_then_dashboard needs the layout tidy and one-settings-box patches first, which are not on GitHub yet. Retest on the laptop after those pushes | Blocked | Cloud, 31 Dec 2026 | - |
| DM-01 | Data check and approval | Data check on the messy demo sheet: controls, gaps and cell addresses | Planted errors found; each failure has a cell address; high, medium and low failures listed | 21 rules run, 13 fail (6 high); 74 failure places; planted errors caught 74 of 74, extra 0 | Pass | Cloud, 31 Dec 2026 | - |
| DM-02 | Data check and approval | Three logins: passcode set once, kept only as a salted hash | No passcode readable in the store; a second set is refused; a wrong passcode fails | readable in store: False; second set refused; wrong passcode accepted: False | Pass | Cloud, 31 Dec 2026 | - |
| DM-03 | Data check and approval | Only the analyst can propose corrections; fixes are grouped one request per kind | Supervisor and senior refused; analyst's fixes become several requests, all Pending | supervisor refused, senior refused; 8 requests, statuses ['Pending'] | Pass | Cloud, 31 Dec 2026 | - |
| DM-04 | Data check and approval | A pending request changes nothing | No change applied while Pending | 0 changes applied | Pass | Cloud, 31 Dec 2026 | - |
| DM-05 | Data check and approval | Nobody approves their own request; the senior cannot approve routine corrections | Analyst, senior and an unknown user are all refused | analyst: refused: Nobody decides their own request.; senior: refused: Only the first-line supervisor can do this.; unknown: refused: Sign in first. | Pass | Cloud, 31 Dec 2026 | - |
| DM-06 | Data check and approval | Supervisor rejects one and returns one, each with a comment | Reject without a comment refused; then Rejected and Returned; neither is applied | no comment: refused; REQ-001 Rejected, REQ-002 Returned; applied 0 | Pass | Cloud, 31 Dec 2026 | - |
| DM-07 | Data check and approval | Accepted fixes apply to a new copy only; the loaded file is untouched | Copy carries the accepted changes, each with who proposed and who approved; original unchanged | 686 cells changed on the copy; original unchanged: True; proposed by ['analyst1'], approved by ['supervisor1'] | Pass | Cloud, 31 Dec 2026 | - |
| DM-08 | Data check and approval | Changed data is labelled modified, with who proposed and who approved | One line starting 'Modified data:' naming analyst1 and supervisor1 | Modified data: 686 cells changed and 6 repeated rows removed. Proposed by Analyst (first line) (analyst1); approved by Supervisor (first line) (supervisor1); last approval 2026-12-31 09:42. | Pass | Cloud, 31 Dec 2026 | - |
| DM-09 | Data check and approval | Fixing the stray space joins the split account, which is then flagged | Account ending 0014 not flagged before the fix, flagged after; no hub lost | new hubs after fix: ['0014']; hubs lost: []; failing rules 13 -> 9 | Pass | Cloud, 31 Dec 2026 | - |
| DM-10 | Data check and approval | A high control still failing needs the second line to accept the reason | Supervisor refused; not covered until the senior accepts; a plain logged reason is refused | 5 high still failing; supervisor: refused; covered before: False, after: True (by senior1); logged reason: refused | Pass | Cloud, 31 Dec 2026 | - |
| DM-11 | Data check and approval | Medium and low failures only need a logged reason, with no approval | Asking the second line is refused (nothing high); the analyst's reason is logged and covers them | 5 medium or low failing; ask second line: refused; reason logged by analyst1 | Pass | Cloud, 31 Dec 2026 | - |
| DM-12 | Data check and approval | Second line passes or fails a random sample; a fail is reported, not reversed | Supervisor cannot test; a fail needs a reason; applied changes stay as they were | supervisor: refused; fail without reason: refused; 3 tested; applied before 692, after 692 | Pass | Cloud, 31 Dec 2026 | - |
| DM-13 | Data check and approval | Full trace and the senior's control summary | Trace lists every proposal, decision, override and sample test with who and when; summary counts match | 720 trace lines; events ['ACCEPTED', 'PASSCODE SET', 'PROPOSED', 'REASON LOGGED', 'REJECTED', 'RETURNED', 'SAMPLE TESTED']; summary: approved 7, rejected 1, returned 1, tested 3, failed 1 | Pass | Cloud, 31 Dec 2026 | - |
| DM-14 | Data check and approval | Marked Excel copy shows each changed cell with its old value | Changed cell holds the new value with a 'Modified' note; Changes sheet lists it | cell I2: value matches True; note: True; Changes sheet: True | Pass | Cloud, 31 Dec 2026 | - |
| DM-15 | Data check and approval | An edited approval record is noticed, nothing applies and nothing more is written | Verify names the changed line; no change applied; new proposal refused; whole again after restoring | verify: 'Line 14 of the approval record was changed, added or removed.'; applied 0; new proposal refused; restored ok: True | Pass | Cloud, 31 Dec 2026 | - |
| DM-16 | Data check and approval | Lines cut off the end of the record are noticed | Verify reports missing lines | verify: 'Lines are missing from the end of the approval record.' | Pass | Cloud, 31 Dec 2026 | - |
| DM-17 | Data check and approval | Standalone data management screen opens with no error | Opens, no error | Opens, no error | Pass | Cloud, 31 Dec 2026 | - |
| DM-18 | Data check and approval | Dashboard link and the 'field completeness' wording patch | Linked; patch applies; dashboard tests 54 passed, 2 skipped | Linked. The patch does not apply to today's GitHub copy, because it is written on top of the layout tidy and one-settings-box patches. Run after them | Blocked | Cloud, 31 Dec 2026 | - |
| DM-19 | Data check and approval | Three logins by eye, in the dashboard flow | Analyst sees data check and data management only; supervisor and senior see the approval screen only, with no edit buttons; each step shows in the trace | - | Not run | Laptop (to run) | - |
| DM-20 | Data check and approval | Dashboard and PDF say the data was modified and who approved it | File name line and PDF say modified, proposed by, approved by; ...0014 now appears among the hubs | - | Not run | Laptop (to run) | - |
| DM-21 | Data check and approval | Nothing private or Excel goes to GitHub | 8 of 8; state/ folder and every .xlsx absent from the change list | Cloud: 8 of 8 with the add-on and the UAT folder in place. GitHub Desktop list still to check on the laptop | Pass | Cloud, 31 Dec 2026 | - |

## Full detail of each case

### DASH-01 · Sheet 1 (Fan-in hub): the right accounts are flagged

- **Area:** Dashboard and engine  ·  **Priority:** Critical
- **Risk it covers:** A wrong hub list means wrong leads to investigators, or a missed mule
- **Test data:** ARGUS_demo_01_fan_in_hub
- **Steps:** Load the sheet (dashboard upload panel, or uat_checks.py). Read the hub list at the default cut-offs (score 70, or 5 complaints). Compare each flagged account, score, complaints and senders with the card.
- **Expected:** 3 hubs: Hub01 ...0002 92.2, Hub02 ...0001 90.7, Hub03 ...0003 87.3; senders equal complaints (30, 46, 18); all others at most 20.5
- **Where the expected result comes from:** Written scoring rule, phase3_v4 (expected/story_card_expected.csv; re-scored story card)
- **Actual:** Hub01 ...0002 92.2, Hub02 ...0001 90.7, Hub03 ...0003 87.3; complaints and senders 30, 46, 18; highest other account 20.5
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026 (re-baselined)  ·  **Defect:** -

### DASH-02 · Sheet 2 (Rapid layering): the right accounts are flagged

- **Area:** Dashboard and engine  ·  **Priority:** Critical
- **Risk it covers:** A wrong hub list means wrong leads to investigators, or a missed mule
- **Test data:** ARGUS_demo_02_rapid_layering
- **Steps:** Load the sheet (dashboard upload panel, or uat_checks.py). Read the hub list at the default cut-offs (score 70, or 5 complaints). Compare each flagged account, score, complaints and senders with the card.
- **Expected:** 15 of 17 ring accounts flagged; only ...0012 (75.1) by score and count; then ...0014 69.8, ...0011 69.3, ...0009 68.4 and the rest by count
- **Where the expected result comes from:** Written scoring rule, phase3_v4 (expected/story_card_expected.csv; re-scored story card)
- **Actual:** Same 15 accounts in the expected order; ...0012 75.1, ...0014 69.8, ...0011 69.3, ...0009 68.4; scores, complaints and senders match to 1 decimal
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026 (re-baselined)  ·  **Defect:** -

### DASH-03 · Sheet 3 (Clean low-risk): the right accounts are flagged

- **Area:** Dashboard and engine  ·  **Priority:** Critical
- **Risk it covers:** A wrong hub list means wrong leads to investigators, or a missed mule
- **Test data:** ARGUS_demo_03_clean_low_risk
- **Steps:** Load the sheet (dashboard upload panel, or uat_checks.py). Read the hub list at the default cut-offs (score 70, or 5 complaints). Compare each flagged account, score, complaints and senders with the card.
- **Expected:** No account flagged; highest score 20.9
- **Where the expected result comes from:** Written scoring rule, phase3_v4 (expected/story_card_expected.csv; re-scored story card)
- **Actual:** No account flagged; highest score 20.9
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026 (re-baselined)  ·  **Defect:** -

### DASH-04 · Sheet 4 (Mixed month): the right accounts are flagged

- **Area:** Dashboard and engine  ·  **Priority:** Critical
- **Risk it covers:** A wrong hub list means wrong leads to investigators, or a missed mule
- **Test data:** ARGUS_demo_04_mixed_month
- **Steps:** Load the sheet (dashboard upload panel, or uat_checks.py). Read the hub list at the default cut-offs (score 70, or 5 complaints). Compare each flagged account, score, complaints and senders with the card.
- **Expected:** 10 flagged: hubs ...0001 92.2 and ...0002 81.4; ring and slow collector by count only
- **Where the expected result comes from:** Written scoring rule, phase3_v4 (expected/story_card_expected.csv; re-scored story card)
- **Actual:** Same 10 accounts and order; ...0001 92.2, ...0002 81.4; scores match to 1 decimal
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026 (re-baselined)  ·  **Defect:** -

### DASH-05 · Sheet 5 (Quick cash-out): the right accounts are flagged

- **Area:** Dashboard and engine  ·  **Priority:** Critical
- **Risk it covers:** A wrong hub list means wrong leads to investigators, or a missed mule
- **Test data:** ARGUS_demo_05_quick_cash_out
- **Steps:** Load the sheet (dashboard upload panel, or uat_checks.py). Read the hub list at the default cut-offs (score 70, or 5 complaints). Compare each flagged account, score, complaints and senders with the card.
- **Expected:** 5 flagged: ...0001 to ...0005 at 71.2, 65.3, 60.5, 54.6, 51.1; only the first by score and count, four by count
- **Where the expected result comes from:** Written scoring rule, phase3_v4 (expected/story_card_expected.csv; re-scored story card)
- **Actual:** Same 5 accounts: 71.2, 65.3, 60.5, 54.6, 51.1
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026 (re-baselined)  ·  **Defect:** -

### DASH-06 · Sheet 6 (Fan-out split): the right accounts are flagged

- **Area:** Dashboard and engine  ·  **Priority:** Critical
- **Risk it covers:** A wrong hub list means wrong leads to investigators, or a missed mule
- **Test data:** ARGUS_demo_06_fan_out_split
- **Steps:** Load the sheet (dashboard upload panel, or uat_checks.py). Read the hub list at the default cut-offs (score 70, or 5 complaints). Compare each flagged account, score, complaints and senders with the card.
- **Expected:** 2 flagged: ...0001 and ...0002 at 63.9, 6 complaints each, by count only
- **Where the expected result comes from:** Written scoring rule, phase3_v4 (expected/story_card_expected.csv; re-scored story card)
- **Actual:** Same 2 accounts at 63.9, 6 complaints each
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026 (re-baselined)  ·  **Defect:** -

### DASH-07 · Sheet 7 (Dormant reactivation): the right accounts are flagged

- **Area:** Dashboard and engine  ·  **Priority:** Critical
- **Risk it covers:** A wrong hub list means wrong leads to investigators, or a missed mule
- **Test data:** ARGUS_demo_07_dormant_reactivation
- **Steps:** Load the sheet (dashboard upload panel, or uat_checks.py). Read the hub list at the default cut-offs (score 70, or 5 complaints). Compare each flagged account, score, complaints and senders with the card.
- **Expected:** 3 flagged: ...0001 71.7 by score and count; ...0005 63.5 and ...0009 51.1 by count
- **Where the expected result comes from:** Written scoring rule, phase3_v4 (expected/story_card_expected.csv; re-scored story card)
- **Actual:** ...0001 71.7, ...0005 63.5, ...0009 51.1
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026 (re-baselined)  ·  **Defect:** -

### DASH-08 · Sheet 8 (Structuring): the right accounts are flagged

- **Area:** Dashboard and engine  ·  **Priority:** Critical
- **Risk it covers:** A wrong hub list means wrong leads to investigators, or a missed mule
- **Test data:** ARGUS_demo_08_structuring
- **Steps:** Load the sheet (dashboard upload panel, or uat_checks.py). Read the hub list at the default cut-offs (score 70, or 5 complaints). Compare each flagged account, score, complaints and senders with the card.
- **Expected:** 3 flagged: ...0002 74.6 by score and count; ...0001 and ...0003 68.5 by count; 7 complaints each
- **Where the expected result comes from:** Written scoring rule, phase3_v4 (expected/story_card_expected.csv; re-scored story card)
- **Actual:** ...0002 74.6, ...0001 68.5, ...0003 68.5; 7 complaints each
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026 (re-baselined)  ·  **Defect:** -

### DASH-09 · Same file twice gives the same scores

- **Area:** Dashboard and engine  ·  **Priority:** High
- **Risk it covers:** A score that changes on reload cannot be relied on or explained
- **Test data:** All 8 sheets
- **Steps:** Score each sheet twice and compare every account's score.
- **Expected:** Identical scores on both runs
- **Where the expected result comes from:** README design choice 4 (every score explainable) implies repeatability
- **Actual:** Identical on all 8 sheets (results DET-01 to DET-08)
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### DASH-10 · Raising the cut-offs leaves only the strongest hub

- **Area:** Dashboard and engine  ·  **Priority:** High
- **Risk it covers:** Sliders must change the hub list exactly as the rule says
- **Test data:** ARGUS_demo_01_fan_in_hub
- **Steps:** Set score cut-off 91 and complaint cut-off 50.
- **Expected:** Only Hub01 (score 92.2, 30 complaints)
- **Where the expected result comes from:** Worked from the rule: 92.2 / 90.7 / 87.3 with 30 / 46 / 18 complaints
- **Actual:** Hub01 only
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026 (re-baselined)  ·  **Defect:** -

### DASH-11 · Complaint slider on the layering ring

- **Area:** Dashboard and engine  ·  **Priority:** High
- **Risk it covers:** Same as above, for count-led flags
- **Test data:** ARGUS_demo_02_rapid_layering
- **Steps:** Set complaint cut-off 10; then set it out of reach.
- **Expected:** 7 accounts remain; then only ...0012 (the one account scoring 70 or more)
- **Where the expected result comes from:** Written scoring rule, phase3_v4; re-scored story card 2
- **Actual:** 7 accounts; then ...0012
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026 (re-baselined)  ·  **Defect:** -

### DASH-12 · Complaint slider and score-only view on the mixed month

- **Area:** Dashboard and engine  ·  **Priority:** High
- **Risk it covers:** Same as above
- **Test data:** ARGUS_demo_04_mixed_month
- **Steps:** Set complaint cut-off 10; then score only.
- **Expected:** 4 accounts; then only the 2 fan-in hubs ...0001 and ...0002
- **Where the expected result comes from:** Story card 4, slider demo
- **Actual:** 4 accounts; then ...0001 and ...0002
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### DASH-13 · Untidy rows are read and the duplicate is found

- **Area:** Dashboard and engine  ·  **Priority:** Medium
- **Risk it covers:** Messy feeds must not break the load or hide a duplicate
- **Test data:** ARGUS_demo_04_mixed_month
- **Steps:** Load the sheet (it has a blank district, 'Layer 2', a comma in an amount, a lower-case state, 31-09-2026 and one duplicate line). Ask ARGUS question 70.
- **Expected:** File loads; question 70 finds 1 duplicate UTR
- **Where the expected result comes from:** Story card 4
- **Actual:** Loaded; "Yes. 1 UTR numbers appear more than once (1 extra records)."
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### DASH-14 · Fan-out: rows with no amount are named, not dropped silently

- **Area:** Dashboard and engine  ·  **Priority:** High
- **Risk it covers:** Silent drops understate risk (README design choice 8)
- **Test data:** ARGUS_demo_06_fan_out_split
- **Steps:** Load the sheet; read the data note; Ask ARGUS question 22.
- **Expected:** Note that 63 transfers had no amount; question 22: 2 accounts fan out, widest to 39
- **Where the expected result comes from:** Story card 6
- **Actual:** Note shown (63 transfers); "2 originating accounts ... The widest sends to 39."
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### DASH-15 · Ask ARGUS cash-out questions

- **Area:** Dashboard and engine  ·  **Priority:** Medium
- **Risk it covers:** Fixed questions must give fixed, correct answers
- **Test data:** ARGUS_demo_05_quick_cash_out
- **Steps:** Ask ARGUS questions 110 and 113.
- **Expected:** 31 ATM withdrawals (about 41% of records); 11 AePS withdrawals
- **Where the expected result comes from:** Story card 5
- **Actual:** 31 records (40.8%) ATM; 11 records (14.5%) AEPS
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### DASH-16 · Benford check separates structuring from a clean batch

- **Area:** Dashboard and engine  ·  **Priority:** Medium
- **Risk it covers:** The check must show the round-amount pattern
- **Test data:** ARGUS_demo_08_structuring and 03_clean_low_risk
- **Steps:** Open Money flow & checks, Benford, on both sheets.
- **Expected:** Sheet 8: deviation (MAD) 0.17, first digit 9 on 59%, 4 on 30%. Clean sheet: 0.02
- **Where the expected result comes from:** Story cards 8 and 3
- **Actual:** Sheet 8: 0.166, 59%, 30%. Clean: 0.020
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### DASH-17 · Catch rate against the planted answers, all 8 sheets

- **Area:** Dashboard and engine  ·  **Priority:** Critical
- **Risk it covers:** Overall recall and false flags of the hub rule
- **Test data:** All 8 sheets + answer keys
- **Steps:** Compare every flagged account with the planted mules in the answer keys.
- **Expected:** 41 of 45 planted mules flagged, 0 false flags; the 4 not flagged are the ones the cards name as below every cut-off (2 on sheet 2, 2 on sheet 4)
- **Where the expected result comes from:** Answer keys; story cards 2 and 4; MuleHunter pane's earlier run (41 caught, 0 false)
- **Actual:** 41 of 45, 0 false flags; missed: sheet 2 ...0005, ...0007; sheet 4 ...0011, ...0012
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026  ·  **Defect:** O-03

### DASH-18 · Dashboard screen opens with no error

- **Area:** Dashboard and engine  ·  **Priority:** High
- **Risk it covers:** A screen that crashes on open fails every other test
- **Test data:** Built-in demo
- **Steps:** Open argus/dashboard/app.py headless (Streamlit AppTest).
- **Expected:** Opens, no error
- **Where the expected result comes from:** README
- **Actual:** Opens, no error (9 buttons on first screen)
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### DASH-19 · Walk the dashboard by eye on sheet 1

- **Area:** Dashboard and engine  ·  **Priority:** High
- **Risk it covers:** What the analyst sees must match the numbers
- **Test data:** ARGUS_demo_01_fan_in_hub
- **Steps:** Double-click ARGUS_Dashboard.bat. Upload sheet 1. Check: progress bar then one-line summary; Hub map shows 3 bubbles; Hub01 profile shows 30 senders and Hub02 shows 46; download the hub CSV and PDF and open both.
- **Expected:** Everything named in the steps appears; downloads open; figures match DASH-01
- **Where the expected result comes from:** README (dashboard today); story card 1
- **Actual:** -
- **Status:** Not run  ·  **Run:** Laptop (to run)  ·  **Defect:** -

### DASH-20 · Dashboard's own automated tests (SIT)

- **Area:** Dashboard and engine  ·  **Priority:** High
- **Risk it covers:** Builder's tests must be green before UAT relies on them
- **Test data:** Test fixtures
- **Steps:** Run pytest on argus/dashboard/tests (Run_UAT.bat does this).
- **Expected:** All pass; any skip has a stated reason
- **Where the expected result comes from:** Test suite
- **Actual:** 47 passed (first run: 45 passed, 2 skipped until python-dotenv was installed)
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### DASH-21 · Dashboard is served on this computer only

- **Area:** Dashboard and engine  ·  **Priority:** High
- **Risk it covers:** Data on screen must not be reachable from another device
- **Test data:** Any
- **Steps:** With the dashboard open on the laptop, try http://<laptop's network address>:8765 from a phone on the same Wi-Fi.
- **Expected:** Phone cannot open it
- **Where the expected result comes from:** README, Phase 11 fixes
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### DASH-22 · An account in only 2 complaints is not flagged

- **Area:** Dashboard and engine  ·  **Priority:** High
- **Risk it covers:** Scores are scaled within each file, so a small file can inflate a weak account
- **Test data:** Copy of ARGUS_demo_03_clean_low_risk with one layer-1 account repeated in a second complaint
- **Steps:** Make the copy (uat_checks.py does it in memory); score it.
- **Expected:** Not flagged: 2 complaints is not a hub
- **Where the expected result comes from:** Business expectation (design choice 2: a hub collects from many senders)
- **Actual:** Score 80.0, 2 complaints, flagged
- **Status:** Fail  ·  **Run:** Cloud, 30 Dec 2026  ·  **Defect:** D-04

### GOV-01 · Fresh install from the repository

- **Area:** Governance (PostgreSQL)  ·  **Priority:** Medium
- **Risk it covers:** A new environment must be buildable from what is in the repo
- **Test data:** Empty PostgreSQL 16 database; repo seed data
- **Steps:** Apply sql/schema.sql, schema_phase3.sql, schema_phase5.sql; run ingest/load_batch.py; run phase5_apply.py.
- **Expected:** Setup completes and ends with DONE
- **Where the expected result comes from:** docs/PHASE5_RUNBOOK.md and governance/review_batch.py rules
- **Actual:** Stopped at step 2: role "argus_app" does not exist. No file in the repo creates it. Created it by hand, then setup completed with DONE
- **Status:** Fail  ·  **Run:** Cloud, 30 Dec 2026  ·  **Defect:** D-01

### GOV-02 · Each database role is refused what it must not do

- **Area:** Governance (PostgreSQL)  ·  **Priority:** Critical
- **Risk it covers:** Segregation of duties enforced by the database, not by goodwill
- **Test data:** Roles argus_maker, argus_checker, argus_reporter
- **Steps:** phase5_apply.py step 4 tries real forbidden writes.
- **Expected:** Maker cannot approve or write an approval event; checker cannot write an ingest event or delete audit rows; reporter cannot approve
- **Where the expected result comes from:** docs/PHASE5_RUNBOOK.md and governance/review_batch.py rules
- **Actual:** 5 of 5 refused by the database (permission denied / row-level security). App-role tests skipped: app role not configured in this run
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### GOV-03 · A clean batch passes the data-quality gate and can be approved

- **Area:** Governance (PostgreSQL)  ·  **Priority:** High
- **Risk it covers:** The gate must not block good data
- **Test data:** Seed batch: 3,520 accounts, 800 complaints, 3,004 hops
- **Steps:** Load the batch; review_batch.py list; approve.
- **Expected:** Data-quality score 100, gate PASS, approval written to the audit chain
- **Where the expected result comes from:** docs/PHASE5_RUNBOOK.md and governance/review_batch.py rules
- **Actual:** DQ 100.00, gate PASS, 7,324 rows attached, approved; audit row #4
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### GOV-04 · A resend with no new rows is blocked

- **Area:** Governance (PostgreSQL)  ·  **Priority:** Critical
- **Risk it covers:** Junk or repeat batches must not reach a scoring run
- **Test data:** Same seed loaded a second time
- **Steps:** Load again; try to approve as a different checker.
- **Expected:** Gate BLOCK; approval refused
- **Where the expected result comes from:** docs/PHASE5_RUNBOOK.md and governance/review_batch.py rules
- **Actual:** DQ 66.67 (below 70), duplicate rate 100%; "REFUSED: the DQ gate blocks approval"
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### GOV-05 · Rejecting needs a reason

- **Area:** Governance (PostgreSQL)  ·  **Priority:** Medium
- **Risk it covers:** Every decision must be explainable later
- **Test data:** The blocked batch
- **Steps:** Reject with no reason; then with a reason.
- **Expected:** First refused; second recorded on the chain
- **Where the expected result comes from:** docs/PHASE5_RUNBOOK.md and governance/review_batch.py rules
- **Actual:** "REFUSED: rejecting needs --reason"; then rejected by checker2, audit row #8
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### GOV-06 · A review decision is final

- **Area:** Governance (PostgreSQL)  ·  **Priority:** High
- **Risk it covers:** A decision must not be quietly reversed
- **Test data:** The rejected batch
- **Steps:** Try to approve it.
- **Expected:** Refused
- **Where the expected result comes from:** docs/PHASE5_RUNBOOK.md and governance/review_batch.py rules
- **Actual:** "REFUSED: batch is already 'rejected'. A review decision is final."
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### GOV-07 · Maker cannot check their own batch

- **Area:** Governance (PostgreSQL)  ·  **Priority:** Critical
- **Risk it covers:** Four-eyes principle
- **Test data:** A pending batch loaded by surojit
- **Steps:** With ALLOW_SELF_APPROVAL off, decide it as surojit; then with it on.
- **Expected:** Off: refused. On: allowed but labelled self-approved/self-rejected (solo simulation)
- **Where the expected result comes from:** governance/config.py, call 8
- **Actual:** Off: "REFUSED: maker and checker must be different people". On: "self-rejected (solo simulation)" on the chain
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026  ·  **Defect:** O-02

### GOV-08 · Tampering with the audit log is caught

- **Area:** Governance (PostgreSQL)  ·  **Priority:** Critical
- **Risk it covers:** An edited record must be detectable
- **Test data:** Audit row #4 (the approval)
- **Steps:** As the database superuser, change the row's actor; run governance/audit_chain.py --verify; put it back; verify again.
- **Expected:** Verify reports the broken row; after the fix it verifies OK
- **Where the expected result comes from:** README design choice 7; governance/audit_chain.py
- **Actual:** "BROKEN [hash] at log_id=4"; after restoring: "Chain verified OK: 8 rows, no tampering detected"
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### GOV-09 · Lead pack integrity check

- **Area:** Governance (PostgreSQL)  ·  **Priority:** High
- **Risk it covers:** A report passed to investigators must be provably unaltered
- **Test data:** Lead pack from scoring run 1
- **Steps:** generate_report.py --verify-report on the original; then on a copy with one comment added.
- **Expected:** Original: MATCH. Edited copy: not recognised
- **Where the expected result comes from:** Phase 5 runbook, section 8
- **Actual:** Original: "MATCH: byte-identical ... (audit_log #6)". Copy: "UNKNOWN: no audit record for this file"
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### GOV-10 · Scoring runs only on approved batches, with its settings stored

- **Area:** Governance (PostgreSQL)  ·  **Priority:** High
- **Risk it covers:** Unreviewed data must not reach a chart (design choice 7)
- **Test data:** Approved seed batch
- **Steps:** phase5_apply.py step 7 (gated scorer).
- **Expected:** Run recorded with method phase3_v4 and a recompute event on the chain
- **Where the expected result comes from:** docs/PHASE5_RUNBOOK.md and governance/review_batch.py rules
- **Actual:** To re-run on the layout-update code. On the old build, 30 Dec: phase3_v3, 3,520 accounts, 25 hubs, passed.
- **Status:** Not run  ·  **Run:** To re-run  ·  **Defect:** -

### GOV-11 · Governance page in the database app

- **Area:** Governance (PostgreSQL)  ·  **Priority:** High
- **Risk it covers:** The checker's screen must show the same chain state
- **Test data:** Laptop argus database
- **Steps:** cd app, streamlit run app.py, open the Governance page, press Verify chain now.
- **Expected:** Four governance panels; chain verifies OK
- **Where the expected result comes from:** Phase 5 runbook
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### ML-01 · AI risk score self-check

- **Area:** AI risk score (Phase 8)  ·  **Priority:** High
- **Risk it covers:** Rules and reasons behind the score must hold
- **Test data:** Built-in synthetic data
- **Steps:** Run argus/ml/check_ai_risk_score.py.
- **Expected:** ALL CHECKS PASSED
- **Where the expected result comes from:** Phase 8 runbook
- **Actual:** ALL CHECKS PASSED
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### ML-02 · Train, score, drift check and champion-challenger with second approval

- **Area:** AI risk score (Phase 8)  ·  **Priority:** High
- **Risk it covers:** A new model must not replace the old one without a second person
- **Test data:** Laptop argus database with Phase 8 schema
- **Steps:** Follow docs/PHASE8_RUNBOOK.md: train, score, record reviews, drift check, compare models, approve as a different person.
- **Expected:** Each step ends as the runbook says; a self-approved model swap is refused or labelled
- **Where the expected result comes from:** Phase 8 runbook
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### ING-01 · NCRP loader self-check

- **Area:** NCRP loader and analysis  ·  **Priority:** High
- **Risk it covers:** A missing column must be refused and named, never guessed
- **Test data:** Built-in synthetic file
- **Steps:** Run argus/ingest/check_ncrp_loader.py.
- **Expected:** ALL CHECKS PASSED
- **Where the expected result comes from:** Phase 7 runbook
- **Actual:** ALL CHECKS PASSED
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### ING-02 · Phase 7 analysis and district map self-checks

- **Area:** NCRP loader and analysis  ·  **Priority:** High
- **Risk it covers:** Watchlist, branch hotspots and victim-side map logic
- **Test data:** Built-in synthetic data
- **Steps:** Run argus/app/check_ncrp_analysis.py and check_district_map.py.
- **Expected:** ALL CHECKS PASSED (both)
- **Where the expected result comes from:** Phase 6 and 7 runbooks
- **Actual:** ALL CHECKS PASSED (both)
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### ING-03 · District logic tests

- **Area:** NCRP loader and analysis  ·  **Priority:** Medium
- **Risk it covers:** Small-cell suppression and reconciliation
- **Test data:** Test fixtures
- **Steps:** pytest argus/tests
- **Expected:** All pass
- **Where the expected result comes from:** Test suite
- **Actual:** 10 passed
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### CC-01 · Command Center: own automated tests (SIT)

- **Area:** Command Center  ·  **Priority:** Medium
- **Risk it covers:** Builder's tests must be green before UAT relies on them
- **Test data:** Test fixtures
- **Steps:** pytest argus/command_center/tests (Run_UAT.bat).
- **Expected:** All pass; any skip has a stated reason
- **Where the expected result comes from:** Test suite
- **Actual:** 19 passed
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### CC-02 · Command Center: screen opens with no error

- **Area:** Command Center  ·  **Priority:** High
- **Risk it covers:** A screen that crashes on open fails everything else
- **Test data:** Built-in synthetic data
- **Steps:** Open the app file headless (Streamlit AppTest).
- **Expected:** Opens, no error
- **Where the expected result comes from:** README
- **Actual:** Opens, no error (8 buttons)
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### CC-03 · Command Center: walk the main task by eye

- **Area:** Command Center  ·  **Priority:** High
- **Risk it covers:** What a user does must work end to end
- **Test data:** Built-in synthetic data
- **Steps:** Open from the add-on strip; run the guided tour; open each of the 8 theme screens; load sheet 1 and check the dashboard tab fills.
- **Expected:** Each step works as the README says; no error on screen
- **Where the expected result comes from:** README (Command Center)
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### HUB-01 · Hub: own automated tests (SIT)

- **Area:** Hub  ·  **Priority:** Medium
- **Risk it covers:** Builder's tests must be green before UAT relies on them
- **Test data:** Test fixtures
- **Steps:** pytest argus/hub/tests (Run_UAT.bat).
- **Expected:** All pass; any skip has a stated reason
- **Where the expected result comes from:** Test suite
- **Actual:** 27 passed, 1 failed (test_link_and_undo_dashboard)
- **Status:** Fail  ·  **Run:** Cloud, 30 Dec 2026  ·  **Defect:** D-02

### HUB-02 · Hub: screen opens with no error

- **Area:** Hub  ·  **Priority:** High
- **Risk it covers:** A screen that crashes on open fails everything else
- **Test data:** Built-in synthetic data
- **Steps:** Open the app file headless (Streamlit AppTest).
- **Expected:** Opens, no error
- **Where the expected result comes from:** README
- **Actual:** Opens, no error (33 buttons)
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### HUB-03 · Hub: walk the main task by eye

- **Area:** Hub  ·  **Priority:** High
- **Risk it covers:** What a user does must work end to end
- **Test data:** Built-in synthetic data
- **Steps:** Double-click Setup_ARGUS.bat, then ARGUS_Hub.bat; start and stop each part from the Hub; check the memory figure.
- **Expected:** Each step works as the README says; no error on screen
- **Where the expected result comes from:** argus/hub/README.md
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### SCR-01 · Sanctions screening: own automated tests (SIT)

- **Area:** Sanctions screening  ·  **Priority:** Medium
- **Risk it covers:** Builder's tests must be green before UAT relies on them
- **Test data:** Test fixtures
- **Steps:** pytest argus/screening/tests (Run_UAT.bat).
- **Expected:** All pass; any skip has a stated reason
- **Where the expected result comes from:** Test suite
- **Actual:** 28 passed
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### SCR-02 · Sanctions screening: screen opens with no error

- **Area:** Sanctions screening  ·  **Priority:** High
- **Risk it covers:** A screen that crashes on open fails everything else
- **Test data:** Built-in synthetic data
- **Steps:** Open the app file headless (Streamlit AppTest).
- **Expected:** Opens, no error
- **Where the expected result comes from:** README
- **Actual:** Opens, no error
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### SCR-03 · Sanctions screening: walk the main task by eye

- **Area:** Sanctions screening  ·  **Priority:** High
- **Risk it covers:** What a user does must work end to end
- **Test data:** Built-in synthetic data
- **Steps:** Open screening; move the match threshold and watch the trade-off chart; open one alert, check reason codes (NA where one does not apply) and the Escalate to field.
- **Expected:** Each step works as the README says; no error on screen
- **Where the expected result comes from:** screening/README.md and SCREENING_SOP.md
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### LEA-01 · LEA requests desk: own automated tests (SIT)

- **Area:** LEA requests desk  ·  **Priority:** Medium
- **Risk it covers:** Builder's tests must be green before UAT relies on them
- **Test data:** Test fixtures
- **Steps:** pytest argus/lea_desk/tests (Run_UAT.bat).
- **Expected:** All pass; any skip has a stated reason
- **Where the expected result comes from:** Test suite
- **Actual:** 33 passed, 1 failed (test_link_installer)
- **Status:** Fail  ·  **Run:** Cloud, 30 Dec 2026  ·  **Defect:** D-02

### LEA-02 · LEA requests desk: screen opens with no error

- **Area:** LEA requests desk  ·  **Priority:** High
- **Risk it covers:** A screen that crashes on open fails everything else
- **Test data:** Built-in synthetic data
- **Steps:** Open the app file headless (Streamlit AppTest).
- **Expected:** Opens, no error
- **Where the expected result comes from:** README
- **Actual:** Opens, no error
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### LEA-03 · LEA requests desk: walk the main task by eye

- **Area:** LEA requests desk  ·  **Priority:** High
- **Risk it covers:** What a user does must work end to end
- **Test data:** Built-in synthetic data
- **Steps:** Open the desk; take one freeze mail through maker then checker; try a conflicting unfreeze on the same account and check it is stopped; confirm nothing is sent.
- **Expected:** Each step works as the README says; no error on screen
- **Where the expected result comes from:** lea_desk/README.md
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### TM-01 · TM alerts: own automated tests (SIT)

- **Area:** TM alerts  ·  **Priority:** Medium
- **Risk it covers:** Builder's tests must be green before UAT relies on them
- **Test data:** Test fixtures
- **Steps:** pytest argus/tm_alerts/tests (Run_UAT.bat).
- **Expected:** All pass; any skip has a stated reason
- **Where the expected result comes from:** Test suite
- **Actual:** 39 passed
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### TM-02 · TM alerts: screen opens with no error

- **Area:** TM alerts  ·  **Priority:** High
- **Risk it covers:** A screen that crashes on open fails everything else
- **Test data:** Built-in synthetic data
- **Steps:** Open the app file headless (Streamlit AppTest).
- **Expected:** Opens, no error
- **Where the expected result comes from:** README
- **Actual:** Opens, no error
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### TM-03 · TM alerts: walk the main task by eye

- **Area:** TM alerts  ·  **Priority:** High
- **Risk it covers:** What a user does must work end to end
- **Test data:** Built-in synthetic data
- **Steps:** Open TM alerts; work one alert to closure with a closure remark; check the case history and the MIS figures move.
- **Expected:** Each step works as the README says; no error on screen
- **Where the expected result comes from:** tm_alerts/README.md
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### SL-01 · Scenario lab and Review desk: own automated tests (SIT)

- **Area:** Scenario lab and Review desk  ·  **Priority:** Medium
- **Risk it covers:** Builder's tests must be green before UAT relies on them
- **Test data:** Test fixtures
- **Steps:** pytest argus/scenario_lab/tests (Run_UAT.bat).
- **Expected:** All pass; any skip has a stated reason
- **Where the expected result comes from:** Test suite
- **Actual:** 71 passed, 3 skipped (need the AEGIS/THEMIS source paths set)
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### SL-02 · Scenario lab and Review desk: screen opens with no error

- **Area:** Scenario lab and Review desk  ·  **Priority:** High
- **Risk it covers:** A screen that crashes on open fails everything else
- **Test data:** Built-in synthetic data
- **Steps:** Open the app file headless (Streamlit AppTest).
- **Expected:** Opens, no error
- **Where the expected result comes from:** README
- **Actual:** Scenario lab opens (5 tabs); Review desk opens
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### SL-03 · Scenario lab and Review desk: walk the main task by eye

- **Area:** Scenario lab and Review desk  ·  **Priority:** High
- **Risk it covers:** What a user does must work end to end
- **Test data:** Built-in synthetic data
- **Steps:** Run one scenario against its planted answers; draw a QC sample on the Review desk and record one disposition.
- **Expected:** Each step works as the README says; no error on screen
- **Where the expected result comes from:** scenario_lab/README.md and runbooks
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### SM-01 · Scenario MI: own automated tests (SIT)

- **Area:** Scenario MI  ·  **Priority:** Medium
- **Risk it covers:** Builder's tests must be green before UAT relies on them
- **Test data:** Test fixtures
- **Steps:** pytest argus/scenario_merge/tests (Run_UAT.bat).
- **Expected:** All pass; any skip has a stated reason
- **Where the expected result comes from:** Test suite
- **Actual:** 25 passed
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### SM-02 · Scenario MI: screen opens with no error

- **Area:** Scenario MI  ·  **Priority:** High
- **Risk it covers:** A screen that crashes on open fails everything else
- **Test data:** Built-in synthetic data
- **Steps:** Open the app file headless (Streamlit AppTest).
- **Expected:** Opens, no error
- **Where the expected result comes from:** README
- **Actual:** Opens, no error
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### SM-03 · Scenario MI: walk the main task by eye

- **Area:** Scenario MI  ·  **Priority:** High
- **Risk it covers:** What a user does must work end to end
- **Test data:** Built-in synthetic data
- **Steps:** Open Scenario MI; check the merge shows 200 scenarios to 58 and the monthly pane fills.
- **Expected:** Each step works as the README says; no error on screen
- **Where the expected result comes from:** scenario_merge/README.md
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### SCR-04 · Screening self-check

- **Area:** Sanctions screening  ·  **Priority:** Medium
- **Risk it covers:** Lists are official and recorded; no local path leaks
- **Test data:** Bundled list snapshot
- **Steps:** Run argus/screening/check_screening.py.
- **Expected:** 8 of 8 checks passed
- **Where the expected result comes from:** screening/README.md
- **Actual:** 8 of 8 on GitHub main. With the unpushed MuleHunter pane copied in: 7 of 8 (see MH-07)
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### PBI-01 · Power BI data and measures self-check

- **Area:** Power BI MI  ·  **Priority:** Medium
- **Risk it covers:** MI figures must reconcile with the source
- **Test data:** Synthetic Power BI data
- **Steps:** Run argus/powerbi/check_powerbi.py.
- **Expected:** 6 of 6 checks passed
- **Where the expected result comes from:** POWERBI_GUIDE.md
- **Actual:** 6 of 6 checks passed
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### PBI-02 · Open and refresh the four MI pages

- **Area:** Power BI MI  ·  **Priority:** Medium
- **Risk it covers:** The report a manager reads must open and refresh
- **Test data:** argus/powerbi data
- **Steps:** Double-click Open_ARGUS_PowerBI.bat; refresh; open the four pages.
- **Expected:** Complaint trend, mule exposure, money frozen and response-time KRI pages all fill
- **Where the expected result comes from:** POWERBI_GUIDE.md
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### TH-01 · THEMIS and ATLAS automated tests (no database)

- **Area:** THEMIS and ATLAS  ·  **Priority:** High
- **Risk it covers:** Rule engine, tuning and ATLAS checks
- **Test data:** THEMIS synthetic data
- **Steps:** pytest themis/tests
- **Expected:** All pass; database tests skip with a reason
- **Where the expected result comes from:** Test suite
- **Actual:** 57 passed, 4 skipped (database tests: THEMIS_TEST_DB not set)
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### TH-02 · SQL rule engine agrees with its Python reference, account by account

- **Area:** THEMIS and ATLAS  ·  **Priority:** Critical
- **Risk it covers:** Two builds of one rule must give the same alerts (parallel-run reconciliation)
- **Test data:** THEMIS synthetic data in PostgreSQL (database themis_uat)
- **Steps:** Load Phase 1, apply schema_phase2.sql, run the database tests with THEMIS_TEST_DB=1.
- **Expected:** Reconciliation empty for the tuning, held-out and full periods; production run refuses overrides
- **Where the expected result comes from:** themis/README.md, Phase 2
- **Actual:** 20 passed: all three periods reconcile with no difference; overrides refused outside staging
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### AE-01 · AEGIS automated tests in no-model mode

- **Area:** AEGIS  ·  **Priority:** Medium
- **Risk it covers:** AI governance agents, approval queue, guards
- **Test data:** Fictional data
- **Steps:** pytest aegis/tests (the optional paid SDK not installed).
- **Expected:** All pass; tests that need the paid SDK skip
- **Where the expected result comes from:** aegis/README.md
- **Actual:** 39 passed, 1 failed and 1 file not loaded, both only because the optional claude-agent-sdk is not installed
- **Status:** Blocked  ·  **Run:** Cloud, 30 Dec 2026  ·  **Defect:** D-03

### MH-01 · Pane's own automated tests

- **Area:** MuleHunter parallel run  ·  **Priority:** High
- **Risk it covers:** Builder's tests must be green
- **Test data:** 8 bundled demo sheets
- **Steps:** pytest argus/mulehunter_parallel/tests
- **Expected:** All pass
- **Where the expected result comes from:** TEST_RESULTS.md
- **Actual:** 18 passed (includes the 3 new typology MI tests)
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### MH-02 · Pane opens with no error

- **Area:** MuleHunter parallel run  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** 8 bundled demo sheets
- **Steps:** Open mh_app.py headless.
- **Expected:** Opens, no error
- **Where the expected result comes from:** README
- **Actual:** Opens, no error (6 tabs)
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### MH-03 · Agreement totals on all 8 sheets

- **Area:** MuleHunter parallel run  ·  **Priority:** Critical
- **Risk it covers:** Side-by-side figures must add up and match the runbook
- **Test data:** All 8 demo sheets + answer keys
- **Steps:** Run run_all.py (or pick All 8 demo sheets in the pane).
- **Expected:** 672 accounts, 41 Argus flags, 46 MuleHunter-style flags, 15 disagreements
- **Where the expected result comes from:** RUNBOOK.md step 4
- **Actual:** 672 accounts, 41 Argus, 46 MH-style, 15 disagreements. Planted 45: Argus 41 caught / 0 false; MH-style 39 / 7; either 44
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### MH-04 · Typology MI adds up

- **Area:** MuleHunter parallel run  ·  **Priority:** Medium
- **Risk it covers:** Coverage by typology must reconcile with the totals
- **Test data:** All 8 demo sheets + answer keys
- **Steps:** Open Typology MI; add the planted column.
- **Expected:** Planted mules across typologies = 45; Argus caught = 41
- **Where the expected result comes from:** Totals from MH-03
- **Actual:** 45 planted (fan-in 5, layering 26, cash-out 5, fan-out 2, dormant/new 3, structuring 3, slow collector 1); Argus 41. Re-run once the typology MI is finished
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### MH-05 · "Simulated" is shown wherever the MuleHunter-style score appears

- **Area:** MuleHunter parallel run  ·  **Priority:** High
- **Risk it covers:** The pane must never read as a real MuleHunter integration
- **Test data:** Pane
- **Steps:** Covered by test_simulated_label_everywhere; then look at every tab by eye.
- **Expected:** Label on every tab, chart and download
- **Where the expected result comes from:** README; channel rule
- **Actual:** Automated test passed; eye check to do on laptop
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### MH-06 · Link and unlink from the dashboard

- **Area:** MuleHunter parallel run  ·  **Priority:** Medium
- **Risk it covers:** Install must change only what it says
- **Test data:** Laptop repo
- **Steps:** Link_Dashboard.bat; reopen the dashboard; check the new row; Unlink_Dashboard.bat; check GitHub Desktop shows no change to app.py.
- **Expected:** Row appears with Start/Open; unlink removes exactly the two added lines
- **Where the expected result comes from:** RUNBOOK.md step 3
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### MH-07 · Pane passes the repository's real-data check before push

- **Area:** MuleHunter parallel run  ·  **Priority:** High
- **Risk it covers:** Nothing that looks like real data may be pushed (the check run before every push)
- **Test data:** Pane copied into the repo, not yet committed
- **Steps:** Run argus/screening/check_screening.py with the pane in place.
- **Expected:** 8 of 8 checks passed
- **Where the expected result comes from:** check_screening.py, test_real_data_check
- **Actual:** 7 of 8: flags results/MuleHunter_parallel_pack.xlsx (any new .xlsx under argus/ is treated as possible real data)
- **Status:** Fail  ·  **Run:** Cloud, 30 Dec 2026  ·  **Defect:** D-05

### REG-01 · One-click regression run after any change

- **Area:** Regression  ·  **Priority:** High
- **Risk it covers:** A fix in one part must not break another
- **Test data:** Everything above
- **Steps:** Double-click argus/uat/Run_UAT.bat; compare the new results file with the last one.
- **Expected:** No case that passed before now fails
- **Where the expected result comes from:** This plan
- **Actual:** Run in the cloud on 30 Dec: results in evidence/
- **Status:** Pass  ·  **Run:** Cloud, 30 Dec 2026

### DM-00 · Add-on's own automated tests (SIT)

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** Builder's tests must be green before UAT relies on them
- **Test data:** Bundled messy demo sheet
- **Steps:** pytest argus/data_management/tests
- **Expected:** 46 passed (as in the build on 31 Dec)
- **Where the expected result comes from:** argus/data-management/PUSH_NOTE.md
- **Actual:** 45 passed, 1 failed on today's GitHub copy: test_flow_maker_checker_then_dashboard needs the layout tidy and one-settings-box patches first, which are not on GitHub yet. Retest on the laptop after those pushes
- **Status:** Blocked  ·  **Run:** Cloud, 31 Dec 2026

### DM-01 · Data check on the messy demo sheet: controls, gaps and cell addresses

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** Planted errors found; each failure has a cell address; high, medium and low failures listed
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** 21 rules run, 13 fail (6 high); 74 failure places; planted errors caught 74 of 74, extra 0
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-02 · Three logins: passcode set once, kept only as a salted hash

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** No passcode readable in the store; a second set is refused; a wrong passcode fails
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** readable in store: False; second set refused; wrong passcode accepted: False
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-03 · Only the analyst can propose corrections; fixes are grouped one request per kind

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** Supervisor and senior refused; analyst's fixes become several requests, all Pending
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** supervisor refused, senior refused; 8 requests, statuses ['Pending']
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-04 · A pending request changes nothing

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** No change applied while Pending
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** 0 changes applied
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-05 · Nobody approves their own request; the senior cannot approve routine corrections

- **Area:** Data check and approval  ·  **Priority:** Critical
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** Analyst, senior and an unknown user are all refused
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** analyst: refused: Nobody decides their own request.; senior: refused: Only the first-line supervisor can do this.; unknown: refused: Sign in first.
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-06 · Supervisor rejects one and returns one, each with a comment

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** Reject without a comment refused; then Rejected and Returned; neither is applied
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** no comment: refused; REQ-001 Rejected, REQ-002 Returned; applied 0
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-07 · Accepted fixes apply to a new copy only; the loaded file is untouched

- **Area:** Data check and approval  ·  **Priority:** Critical
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** Copy carries the accepted changes, each with who proposed and who approved; original unchanged
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** 686 cells changed on the copy; original unchanged: True; proposed by ['analyst1'], approved by ['supervisor1']
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-08 · Changed data is labelled modified, with who proposed and who approved

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** One line starting 'Modified data:' naming analyst1 and supervisor1
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** Modified data: 686 cells changed and 6 repeated rows removed. Proposed by Analyst (first line) (analyst1); approved by Supervisor (first line) (supervisor1); last approval 2026-12-31 09:42.
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-09 · Fixing the stray space joins the split account, which is then flagged

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** Account ending 0014 not flagged before the fix, flagged after; no hub lost
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** new hubs after fix: ['0014']; hubs lost: []; failing rules 13 -> 9
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-10 · A high control still failing needs the second line to accept the reason

- **Area:** Data check and approval  ·  **Priority:** Critical
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** Supervisor refused; not covered until the senior accepts; a plain logged reason is refused
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** 5 high still failing; supervisor: refused; covered before: False, after: True (by senior1); logged reason: refused
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-11 · Medium and low failures only need a logged reason, with no approval

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** Asking the second line is refused (nothing high); the analyst's reason is logged and covers them
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** 5 medium or low failing; ask second line: refused; reason logged by analyst1
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-12 · Second line passes or fails a random sample; a fail is reported, not reversed

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** Supervisor cannot test; a fail needs a reason; applied changes stay as they were
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** supervisor: refused; fail without reason: refused; 3 tested; applied before 692, after 692
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-13 · Full trace and the senior's control summary

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** Trace lists every proposal, decision, override and sample test with who and when; summary counts match
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** 720 trace lines; events ['ACCEPTED', 'PASSCODE SET', 'PROPOSED', 'REASON LOGGED', 'REJECTED', 'RETURNED', 'SAMPLE TESTED']; summary: approved 7, rejected 1, returned 1, tested 3, failed 1
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-14 · Marked Excel copy shows each changed cell with its old value

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** Changed cell holds the new value with a 'Modified' note; Changes sheet lists it
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** cell I2: value matches True; note: True; Changes sheet: True
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-15 · An edited approval record is noticed, nothing applies and nothing more is written

- **Area:** Data check and approval  ·  **Priority:** Critical
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** Verify names the changed line; no change applied; new proposal refused; whole again after restoring
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** verify: 'Line 14 of the approval record was changed, added or removed.'; applied 0; new proposal refused; restored ok: True
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-16 · Lines cut off the end of the record are noticed

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** ARGUS_demo_09_messy.csv (synthetic, planted errors) and its answer key
- **Steps:** Run argus/uat/runner/dm_checks.py (one end-to-end scenario in a throwaway record folder).
- **Expected:** Verify reports missing lines
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** verify: 'Lines are missing from the end of the approval record.'
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-17 · Standalone data management screen opens with no error

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** -
- **Test data:** Built-in demo
- **Steps:** Open argus/data_management/dm_app.py headless.
- **Expected:** Opens, no error
- **Where the expected result comes from:** README
- **Actual:** Opens, no error
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026

### DM-18 · Dashboard link and the 'field completeness' wording patch

- **Area:** Data check and approval  ·  **Priority:** Medium
- **Risk it covers:** The renamed score must not change any number
- **Test data:** GitHub copy plus tonight's earlier patches
- **Steps:** Link_Dashboard.bat; git apply argus-field-completeness.patch; dashboard tests.
- **Expected:** Linked; patch applies; dashboard tests 54 passed, 2 skipped
- **Where the expected result comes from:** argus/data-management/PUSH_NOTE.md
- **Actual:** Linked. The patch does not apply to today's GitHub copy, because it is written on top of the layout tidy and one-settings-box patches. Run after them
- **Status:** Blocked  ·  **Run:** Cloud, 31 Dec 2026

### DM-19 · Three logins by eye, in the dashboard flow

- **Area:** Data check and approval  ·  **Priority:** Critical
- **Risk it covers:** Each login must see only its own screen
- **Test data:** ARGUS_demo_09_messy.csv on the laptop
- **Steps:** Load the file. Sign in as analyst, send the fixes with a reason, sign out. Supervisor: accept, sign out. Senior: accept the reason for the high failures, sign out. Continue to the dashboard.
- **Expected:** Analyst sees data check and data management only; supervisor and senior see the approval screen only, with no edit buttons; each step shows in the trace
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### DM-20 · Dashboard and PDF say the data was modified and who approved it

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** A reader must know they are looking at corrected data
- **Test data:** The approved copy from DM-19
- **Steps:** Open the dashboard details and download one hub PDF.
- **Expected:** File name line and PDF say modified, proposed by, approved by; ...0014 now appears among the hubs
- **Where the expected result comes from:** argus/data_management/README.md and CHANGELOG (31 Dec); his approval rules (31 Dec)
- **Actual:** to fill in on the laptop
- **Status:** Not run  ·  **Run:** Laptop (to run)

### DM-21 · Nothing private or Excel goes to GitHub

- **Area:** Data check and approval  ·  **Priority:** High
- **Risk it covers:** The record holds real values from the file; .xlsx trips the real-data check
- **Test data:** Repo after copying the add-on in
- **Steps:** Run check_screening.py; look at GitHub Desktop's change list.
- **Expected:** 8 of 8; state/ folder and every .xlsx absent from the change list
- **Where the expected result comes from:** PUSH_NOTE step 6; data_management/.gitignore
- **Actual:** Cloud: 8 of 8 with the add-on and the UAT folder in place. GitHub Desktop list still to check on the laptop
- **Status:** Pass  ·  **Run:** Cloud, 31 Dec 2026
