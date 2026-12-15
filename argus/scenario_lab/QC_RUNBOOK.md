# ARGUS Review desk · QC sample runbook (15 Dec 2026)

Fictional data only. Built and tested in the cloud on 15 Dec 2026.

## What it is
A new tab in the Review desk, **✅ QC sample**, with its own direct link in the ARGUS dashboard sidebar (under the other
Review desk links). It is the four-eyes check a bank's QA team runs on closed alerts:

1. **Draw a sample.** From the alerts that already have a decision on the Alert review tab, the desk picks a random sample
   for each investigator, so nobody is skipped. Default: 10% of each investigator's closed alerts, at least 3 each. The same
   seed gives the same sample. An alert already checked is not drawn again unless its decision changes.
2. **Review the sample.** A second reviewer scores each alert on five points, each Met, Partly met or Not met:

   | Criterion | Weight | Critical |
   |---|---|---|
   | Rationale quality | 25 | no |
   | Evidence on file | 20 | no |
   | Correct disposition | 30 | yes |
   | STR decision | 15 | yes |
   | Timeliness | 10 | no |

   **Pass** = at least 80% AND no "Not met" on a critical point. The QC reviewer must be a different person from the
   investigator (the desk refuses the same name). A comment is needed when anything is short of Met.
3. **QC results.** Pass rate, average score and rework count, by investigator and by scenario; which criteria fall short most;
   the rework list (alerts where QC says the decision was wrong). Download the results (Markdown), the reviews (CSV) or a
   blank scoring sheet.

QC never changes a decision. A rework alert goes back to the investigator, who records a new decision on Alert review.
Samples and reviews are kept in `scenario_lab/qc/qc_log.jsonl`, a hash-chained file (any later edit is caught). That folder
stays on your PC and out of git. The weights and the 80% mark are the lab's own assumptions, not a regulatory standard.

## Get it on your PC (Anaconda Prompt or CMD)
1. Close any open ARGUS server windows.
2. Pull the new code:
   ```
   cd /d "%USERPROFILE%\Documents\GitHub\fincrime-analytics-portfolio"
   git pull
   ```
3. Optional test run:
   ```
   conda activate base
   cd argus\scenario_lab
   python -m pytest tests -q
   ```
   Expect everything to pass, with 3 skipped.
4. Double-click `argus\dashboard\ARGUS_Dashboard.bat`.

## Check it works (5 minutes, seed 7)
1. Dashboard sidebar: **🔎 Alert review ↗**. Open **Simulated investigator**, press **Fill pending alerts** (this gives closed alerts).
2. Dashboard sidebar: **✅ QC sample ↗**. Type a name under **QC lead drawing the sample**, press **Draw QC sample**.
3. Pick an alert, open **Look at this account**, score the five points, type your name as QC reviewer, press
   **Record QC review**. You see Pass or Fail with the score.
4. Open **Simulated QC reviewer**, press **Fill pending QC reviews**. Section 3 fills in: pass rate, rework, the chart and
   tables. Untick **Count simulated decisions and reviews** to see only work done by named people.

## Interview line
"Argus has a four-eyes QC step: a random sample of closed alerts per investigator, a weighted five-point scoring sheet
with two critical points, and pass rates by investigator and scenario that feed coaching and tuning."
