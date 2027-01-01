# ARGUS Data management

The data controls behind a mule score, on screen: what is wrong with a file, where exactly, which score signal it
affects, who may correct it and who approves.

## The flow in the dashboard

Load a file in ARGUS, then:

1. **Data check.** Every control with its score, pass mark, gap and rows to fix. Under it, each failure's cell as Excel
   shows it (column letter and row number). Click a line to see that row with the cell marked. Download the list, or a
   marked Excel copy whose links jump to each cell.
2. **Data management.** The five sub-tabs below.
3. **Dashboard details.** What it takes to get there depends on what is still failing:
   - a **high** control: the analyst gives a reason of at least 50 characters and the second line (senior) accepts it;
   - only **medium or low** controls: the analyst's reason (at least 50 characters) is logged, no approval;
   - nothing failing: straight on.

It can also run on its own at http://127.0.0.1:8781 (`ARGUS_Data_Management.bat`), where you load the file there.

It never changes your file and never changes the Argus score. It uses the dashboard's own column matching and scoring
(`dashboard/engine.py`), read-only.

## Who does what

Two screens, three logins (`config/users.csv`). The login decides which screen you get.

| Login | Screen | Can | Cannot |
|---|---|---|---|
| Analyst (first line) | Data check and data management | Check the file, propose corrections, give reasons | Approve anything |
| Supervisor (first line) | Approval | Accept, reject or return a correction, with a comment | Edit data; decide a high override |
| Senior (second line) | Approval | Accept or reject going on past a high failure; read the full trace; pass or fail a random sample of accepted changes; see the control summary | Edit data; approve corrections |

The second line does not approve routine corrections, so that it can still test them independently.

- A correction is one cell, or a group of similar standard fixes (one request for each kind).
- The analyst may attach one supporting document to a correction (PDF, PNG, JPG, DOCX, XLSX, TXT, CSV or EML, up to
  5 MB), so the approver can open the proof. It is optional; the reason is still required. The copy is kept in
  `state/evidence/`, which git ignores, and its name and SHA-256 fingerprint go into the log. If the file is later
  changed or removed, the screen says so and the request cannot be accepted, only rejected or returned. The type check
  is basic and nothing is scanned for viruses. Demo data only: attach made-up documents.
- A pending, rejected or returned request changes nothing. Accepted changes go onto a **copy**, which the dashboard
  uses at once, with no re-upload. The file name on screen and in PDFs then says the data was modified and who
  approved it, and the marked Excel copy colours each changed cell with its old value.
- The senior's summary shows what is waiting and for how long, rejections and returns, overrides by analyst and checks
  that keep failing.
- The record is one log in which each line carries the hash of the line before, with a separate head file, so a
  changed, removed or cut-off line is noticed and no approved change is then applied.

**This is a demonstration, not real access control.** A passcode is set the first time each user signs in and kept
only as a salted hash. Anyone who can open the folder on the computer can delete `state/` and start again, and whoever
signs a user in first sets that passcode. Do not use a real password. A bank would use its own single sign-on and a
record that the users cannot reach.

The trace covers changes made inside ARGUS. A file edited in Excel before it is loaded is a new file to ARGUS.

## Five sub-tabs

| Tab | What it does | Data effect |
|---|---|---|
| Quality | 21 rules across eight dimensions, each with tests, exceptions and a threshold; failed rows (masked); reconciliation; column profile | Looks only |
| Lineage | Column to cleaning step to score signal; failed rules ranked by what they can do to detection | Looks only |
| Dictionary | Meaning, critical data element, sensitivity, owner and steward role, rules; Excel download | Edits notes only |
| Fix and approve | Propose a cell correction or the standard fixes; see the record; download the approved copy | New copy only, after approval |
| Issue log | One issue per failed rule: root cause, owner, due date, status; closes only when the rule passes | Its own log |

Accuracy is not tested here and has no card: it needs a trusted source to compare with. The drop-down **What cannot
be tested**, under the cards, says so, and also lists any rule that could not run on the loaded file. There is no
single overall score, because an average hides a bad column.

## Kept to on purpose

- The standard fixes never fill a blank or guess a value. An analyst may type a value, with a reason, and it still
  needs the supervisor.
- Two account numbers that differ by a leading zero are not merged; a person decides.
- Rules and thresholds are in `config/rules.csv`; the dictionary is in `config/data_dictionary.csv`.
  Notes, the approval record and issues go to `state/`, which git ignores. The record holds real values from the file.

## The demo sheet

`sample_data/ARGUS_demo_09_messy.csv` is made-up data with errors planted on purpose;
`sample_data/planted_errors.csv` is the answer key, and a test checks that the rules catch exactly those rows.
It includes one mule account split in two by a space: neither half is flagged, and after the approved fix the account is.

## Run

1. `install\Run_Tests.bat`
2. `install\Link_Dashboard.bat` (once; `Unlink_Dashboard.bat` undoes it)
3. Open the ARGUS dashboard and load a file, or press Demo.

Uses the same packages as the dashboard. Synthetic data only in this repository; output is a lead, never a verdict.
The design choices are the author's; the code was written with Claude under that direction.

Terms follow DAMA-DMBOK2 Revised. This is the author's own screen, not a product such as a data catalogue or an MDM tool.
