# Standard Operating Procedure: ARGUS Sanctions Screening Portal (sandbox)

| Item | Detail |
|---|---|
| Document | SOP for the ARGUS Sanctions screening add-on |
| Owner | Surojit S Pal (design, settings and procedure) |
| Version | 1.0, December 2026 |
| Scope | Name screening of synthetic customers against the UN, OFAC and India UAPA lists, alert review, threshold tuning |
| Status | Sandbox for learning and demonstration. Not live screening. Customers are synthetic; list names are real public designations. |

## 1. Purpose

This SOP sets out, step by step, how to run the screening portal: refresh the lists, screen the customers, review each alert, escalate possible matches, check the quality of decisions and tune the threshold with evidence. It follows the same order a bank's screening team would use, so each step can be explained in an interview.

## 2. Roles

| Role | In the sandbox | In a bank (for comparison) |
|---|---|---|
| List owner | Runs `fetch_lists.py`, checks every list loaded, keeps the fingerprint | Screening operations / list management team |
| Reviewer (L1) | Clears or escalates alerts in the Alert review tab | Screening analyst |
| Checker (four eyes) | Re-checks a sample of cleared alerts; reads the Results tab | Team lead or QC analyst |
| Decision maker on escalations | Named only; nothing is sent | Principal Officer / MLRO |
| Threshold owner | Changes the threshold with a reason, logged | Model owner, approved by a governance forum |

## 3. Start the portal

1. Double-click `argus\dashboard\ARGUS_Dashboard.bat`. The dashboard opens; the screening server starts in a minimised window.
2. In the sidebar, the first box is **🛡️ Sanctions screening**. Press any of its links (or **Start Sanctions screening** if the box shows it).
3. To open the portal on its own, double-click `argus\screening\ARGUS_Screening.bat` (http://127.0.0.1:8768).

## 4. Step 1: refresh the lists

Do this when you start a screening cycle, and whenever a list is updated (the UN and OFAC lists change often; MHA adds names by notification).

1. Open Anaconda Prompt and go to `argus\screening`.
2. Run `python fetch_lists.py`. Each list prints **OK** or **FAIL**, with entries and names read.
3. Open the **📋 Lists** tab and confirm for every list: *Read OK* is yes, the entry count is in line with the last run, the list's own date is recent, and a fingerprint (SHA-256) is shown.
4. If a list shows **NO** or a count far below the last run, do not screen on it. Note the problem shown, try again later, and record the gap.
5. Keep the printout or a screenshot of the Lists tab as evidence of which list version was used.

**Control:** never screen against a list you have not seen load correctly. A silent partial download is the classic way a match is missed.

## 5. Step 2: screen the customers

1. Run `python build_screening.py`. It builds the synthetic customers (or rebuilds them on the new list) and screens every customer against every list.
2. Run `python check_screening.py`. All checks must pass; read any WARN line.
3. Refresh the portal page.

In a bank this step is the batch re-screen of the whole customer base after a list update, plus real-time screening at onboarding and on payments. The sandbox runs one batch.

## 6. Step 3: confirm the live settings

1. Open **🎚️ Threshold tuning**. The live threshold and date-of-birth setting are shown on the right card and in the sidebar.
2. Do not change them during a review cycle. Changes are a governance step (section 10).

## 7. Step 4: work the alert queue

Open **🔎 Alert review**. Work the **Open** view from the top (highest score first). For each alert:

1. **Read the match.** Customer name against the list name that matched, and whether it matched the primary name or an alias. Read the cleaned names under the score cards.
2. **Check the party type.** Person against person, company against company.
3. **Check the secondary identifiers.** Date of birth (the *Date-of-birth check* card says match, mismatch or unknown), nationality, and for companies the country and line of business where known.
4. **Read the programme.** Which list and programme (for example UN Al-Qaida, OFAC SDGT, UAPA Fourth Schedule). This decides who must be told if it is a true match.
5. **Decide**, using the table below. When in doubt, escalate.
6. **Write the note.** Say what you compared and what you found, for example: *List DOB 1961, customer 1988; nationality Pakistan vs India; only surname matches.* A note is required for every escalation and for any *Other* reason.
7. **Save decision.** The decision goes to `data/review_log.csv` with your name and the time.

### Decision table

| What you see | Decision | Reason code |
|---|---|---|
| Name matches and date of birth matches (or is within a year) | Escalate | Name and date of birth match |
| Name matches; date of birth missing on one side | Escalate | Name matches, date of birth unknown on one side |
| Customer name matches a listed alias closely | Escalate | Matches a listed alias |
| Company name matches a listed entity once legal words are ignored | Escalate | Company name matches a listed entity |
| Name similar, but date of birth clearly differs (more than a year) | Clear | Date of birth differs |
| Name similar, nationality or place clearly differs and nothing else supports a match | Clear | Nationality or place differs |
| Only one common word matches (for example the surname) | Clear | Only a common word matches |
| A person matched against a company or the other way round | Clear | Person screened against a company, or the other way round |
| Middle or father's name clearly different, other identifiers differ | Clear | Different middle or father's name |
| Not enough information either way | Escalate | Not enough to rule it out |

**Rules that always apply**

- Never clear an alert on the name alone when the score is high and the secondary identifiers are unknown.
- Never clear an alias match without a secondary identifier that rules it out.
- A namesake is common. A different birth year is the usual reason to clear; write it in the note.

## 8. Step 5: escalation

1. An escalated alert is a possible true match. In the sandbox it stays in the log; nothing is sent.
2. In a bank it goes to the Principal Officer or MLRO the same day, with the note and both records. For a confirmed match to the UN lists or a UAPA schedule, the bank follows its procedure under section 51A of UAPA (freeze without delay and inform the nodal officers named in MHA's order); for OFAC, the bank applies its own sanctions policy. The customer is not told (no tipping off).
3. The sandbox never freezes, blocks, files or reports anything.

## 9. Step 6: quality check (four eyes)

1. A second person opens **📈 Results** and reads the reasons used.
2. They pick a sample of cleared alerts (for example one in ten, and every cleared alert scoring 95 or more), open each in Alert review and agree or record a different view.
3. Sandbox only: turn on **Show the answer key comparison**. Read *Wrongly cleared* first: a true match cleared is the costly error. Then *needless escalations*, which cost reviewer and MLRO time.
4. Read **True matches that never reached the queue** at the live threshold. These are the threshold's misses, not the reviewer's.
5. Download the review log (CSV) and keep it with the Lists evidence from Step 1.

## 10. Step 7: tune the threshold (monthly, or after a big list change)

1. Open **🎚️ Threshold tuning**.
2. Slide the threshold from the floor to 100 and read the chart: false positives (gold, left) against missed true hits (coral, right). The dotted line shows the effect of the date-of-birth check.
3. Read **Which disguises get through at this threshold**. Losing exact or alias matches is never acceptable; losing heavily disguised names is a judgement to record.
4. Read the warning on blocking, if shown. Those matches are not compared at all; the fix is in the blocking rule, not the threshold.
5. Pick the value that keeps every exact, alias and swapped-order match and as many disguised ones as possible, with a workload the team can review.
6. Under **Change the live threshold**, write your name and the evidence (for example: *At 88, false positives fall by a third and no true match is lost*). Save. The change is logged in `config/threshold_log.csv` and the queue uses it at once.
7. In a bank, the change would first be approved by the model governance forum, with before-and-after evidence and a below-the-line test.

## 11. Records

| Record | Where | Kept |
|---|---|---|
| List versions screened | `data/sources.json` (address, download time, SHA-256) | In the repo with each snapshot |
| Raw list files | `data/raw/<date>/` | On the laptop only |
| Review decisions | `data/review_log.csv` | On the laptop only (download from Results) |
| Threshold changes | `config/threshold_log.csv` | In the repo |
| Settings | `config/settings.json` | In the repo |

## 12. Troubleshooting

| Problem | What to do |
|---|---|
| The portal says lists or customers are not built | Run `python fetch_lists.py`, then `python build_screening.py`, then refresh |
| A list shows FAIL | Check the internet connection and run `fetch_lists.py` again later. The MHA site changes its layout now and then; the error in `data/sources.json` says what failed |
| `check_screening.py` fails the real-data check | A file under `argus/` looks like NCRP or bank data. Remove it from the commit; never commit it |
| The sidebar box shows Start, and Start fails | Double-click `argus\screening\ARGUS_Screening.bat` |
| Port 8768 is busy | Close the minimised "ARGUS screening server" window and start again |

## 13. Glossary

- **Alert:** a customer and list entry pair scoring at or above the threshold.
- **False positive:** an alert where the customer is not the listed party.
- **Missed hit (false negative):** a true match scoring below the threshold.
- **Threshold:** the score needed for an alert (0 to 100).
- **Jaro-Winkler:** a similarity measure for short strings such as names; 1 means identical.
- **Blocking:** comparing a customer only with list names that share a sound key, to keep screening fast.
- **Weak alias:** a single-word or low-quality alias that would match too many people.
- **SHA-256 fingerprint:** a code that changes if even one character of the file changes; it proves which list version was used.
