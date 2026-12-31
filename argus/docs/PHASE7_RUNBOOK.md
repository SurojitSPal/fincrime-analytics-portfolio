# ARGUS Phase 7 runbook: NCRP dump analysis

Synthetic data only in the repo. Investigative leads, never verdicts.
Status 2026-12-07: built and tested by Claude in a cloud copy (Postgres 16, Streamlit 1.68, Plotly 7) on top of the Phase 1-6 code, using a synthetic NCRP-style dump. Update 2026-12-10: run end to end on synthetic data in a separate test database (PostgreSQL 18) with the Phase 5 roles and audit chain.

## What Phase 7 adds

A loader for NCRP complaint dumps and a new **NCRP analysis** page with five tabs:

1. **Fraud types:** complaints and reported amount by "Sub Category of Complaint", week by week, plus a district map for the fraud types you pick.
2. **Money trail:** at a layer you pick, how much money was held, moved on, cashed out (ATM, AePS), sent back, or had no money action. Uses the "Action" column.
3. **Response time:** hours from the complaint being reported to the first hold, split into API and Manual (from "Action Taken by"), against a target you set.
4. **Mule watchlist:** accounts ranked on four signals (complaints, how deep the money trail goes, how fast money moved on, how many other accounts share its victims), with the reason for every score.
5. **Branch hotspots:** accounts and complaints per IFSC at a layer you pick, with how many of them are on the watchlist.

Every cut-off is a box or slider on the page. The numbers in the boxes when the page opens are only starting values.

## Personal data: what is and isn't stored

The loader cleans every row **before** anything reaches the database:

| Column in the dump | What ARGUS keeps |
|---|---|
| Account Number, Money transfer TO Account | A keyed fingerprint (so the same account links across rows and weeks) and the last 4 digits. Not the number. |
| Transaction Id / UTR Number (both) | A keyed fingerprint only, used to join one layer to the next. |
| Card Number | Nothing. Dropped. |
| Action Taken by | Only the word **API** (value contains the word API, e.g. "XYZ Bank API") or **Manual** (anything else, e.g. a cyber cell or a person's name). Names are never stored. |
| Everything else | Kept as in the dump (dates parsed, amounts as numbers). |

The fingerprint is HMAC-SHA256 with a secret key that lives only in your `ingest\.env`. Without the key nobody can test a guessed account number against the database.

## The new files, in plain words

| File (inside the repo) | What it does |
|---|---|
| `argus/sql/schema_phase7.sql` | Defines the new `ncrp_rows` table and sets who may read and load it. Run once as the postgres user (step 5). |
| `argus/ingest/load_ncrp_dump.py` | Reads one dump (.xlsx or .csv), cleans it, protects personal data, saves it as a new batch with an audit-chain row. |
| `argus/ingest/check_ncrp_loader.py` | Self-check for the loader: 35 checks, no database needed. |
| `argus/generator/generate_ncrp_dump.py` | Makes a synthetic dump with the exact NCRP headers, for testing. |
| `argus/app/ncrp_analysis.py` | The counting rules for the five tabs, with no database or Streamlit code. |
| `argus/app/check_ncrp_analysis.py` | Self-check for those rules: 32 checks on 6 hand-made complaints. |
| `argus/app/config/ncrp_action_groups.csv` | Which "Action" value counts as Held, Moved on, Cashed out and so on. Edit it in Excel or Notepad to regroup. |
| `argus/app/pages/3_NCRP_analysis.py` | The page itself. |
| `argus/docs/PHASE7_RUNBOOK.md` | This file. |

Phase 7 needs Phase 6 in place (it reuses the district outlines in `argus\app\geo`). Nothing in Phases 1-6 is changed.

## Step 1. Copy the files into your repo

1. Unzip `argus_phase7.zip`.
2. Copy its `argus` folder onto `C:\Users\Administrator\Documents\GitHub\fincrime-analytics-portfolio`.
3. If Windows says a file already exists, stop and tell me which one. None of these names exist in Phases 1-6.

## Step 2. Check the Excel reader is installed

In **Anaconda Prompt**:

```
python -c "import openpyxl; print(openpyxl.__version__)"
```

If it prints a version number, go on. If it says `No module named 'openpyxl'`:

```
pip install openpyxl
```

## Step 3. Add the fingerprint key to ingest\.env

Make a random key:

```
python -c "import secrets; print(secrets.token_hex(32))"
```

It prints 64 letters and digits. Open the loader's settings file in Notepad:

```
notepad C:\Users\Administrator\Documents\GitHub\fincrime-analytics-portfolio\argus\ingest\.env
```

Add one line at the end, with your key after the `=`, then save:

```
ARGUS_HASH_KEY=paste-the-64-characters-here
```

Keep this key for good. If it changes, the same account gets a different fingerprint and stops linking to earlier weeks. `.env` is never pushed, so the key stays on your PC.

## Step 4. Run the two self-checks (no database needed)

```
cd C:\Users\Administrator\Documents\GitHub\fincrime-analytics-portfolio\argus\ingest
```

```
python check_ncrp_loader.py
```

```
cd ..\app
```

```
python check_ncrp_analysis.py
```

Both must end with `ALL CHECKS PASSED`. If any line says FAIL, paste the output to me.

## Step 5. Make and load the synthetic dump

First time only: create the table. It asks for your postgres password (nothing shows while you type).

```
"C:\Program Files\PostgreSQL\18\bin\psql" -U postgres -d argus -f ..\sql\schema_phase7.sql
```

The loader runs as `argus_maker`, which is not allowed to create tables (Phase 5 segregation of duties).

```
cd ..\generator
```

```
python generate_ncrp_dump.py --seed 7
```

It writes `argus\data\synthetic_ncrp_dump.xlsx` (and a .csv copy): 711 rows, 500 made-up complaints.

```
cd ..\ingest
```

```
python load_ncrp_dump.py ..\data\synthetic_ncrp_dump.xlsx
```

What I saw:
- `Read 711 rows`, `dq_score: 99.83`, `unreadable values in 'Complaint Date': 1`, `row_count (actually new rows this batch): 710`.
- The 1 unreadable date (31-02-2026) and the 1 duplicate line are planted on purpose, so you can see the quality checks catch them.

Load it again to prove a dump can't be counted twice. It should say `row_count ... : 0`:

```
python load_ncrp_dump.py ..\data\synthetic_ncrp_dump.xlsx
```

Check the audit chain still holds:

```
python load_batch.py --verify
```

## Step 6. Approve the batch

The planted duplicate makes the quality gate say WARN, so the approval needs `--reason`. The repeat load adds no rows, so the gate blocks it: reject that one.

The batch loads as **pending** (maker-checker). Approve it the same way you approve batches in the Phase 5 governance page. Its name starts with `NCRP_`.

If the Phase 5 page doesn't list `NCRP_` batches, tell me. Meanwhile you can still look: on the NCRP analysis page tick **Include batches not yet approved** (a yellow warning reminds you not to present those numbers).

## Step 7. Open the page

```
cd ..\app
```

```
streamlit run app.py
```

Click **NCRP analysis** in the left sidebar.

What I saw on the synthetic dump:
- 499 complaints (one has the unreadable date, so the date filter leaves it out), reported amount ₹40,058,734, 101 accounts, deepest layer 4.
- **Money trail, layer 1:** held 35.4% of the amount, moved on 29.4%, cashed out 13.1%.
- **Response time:** API median 0.32 hours, Manual median 5.40 hours. The synthetic data was built with fast API and slow manual holds on purpose. That shows the page works; it says nothing about real performance.
- **Mule watchlist:** 67 of 101 accounts with the starting values. Raise the cut-offs to narrow it.
- **Branch hotspots:** 4 branches highlighted with the starting value of 3 accounts (they hold 10 to 16 layer-1 accounts each), which is how the synthetic data was built.

Things to try:
- In the sidebar pick one fraud type, then look at each tab.
- On **Money trail**, switch to layer 2.
- On **Response time**, change the target hours and watch "% within" change.
- On **Mule watchlist**, raise "Complaints at least" and read the **Why** column. Use **Download this watchlist (CSV)**.

## Step 8. Synthetic data only

- This project runs on **synthetic NCRP-style dumps only** (made by the generator in step 5). It follows `docs/DATA-GOVERNANCE.md` at the repository root: no real customer, complaint, account or transaction data is ever loaded into, committed to or described in this repository.
- To try another layout, make a new synthetic file with the same NCRP column headers and load it the same way, with the full path in quotes:

```
python load_ncrp_dump.py "..\data\synthetic_ncrp_dump_v2.xlsx"
```

- If it says `These NCRP columns are missing from the file`, the header row differs from the list in `load_ncrp_dump.py`. Paste me the message (just the column names).
- After loading, look at the warnings on the page: unknown Action values and districts the map can't place are listed, never silently dropped.

## Step 9. Push

In GitHub Desktop tick only the nine Phase 7 files in the table above. Commit message:

```
ARGUS Phase 7: NCRP dump loader (pseudonymised), fraud types, money trail, response time, mule watchlist, branch hotspots (Claude-authored)
```

Leave unticked: `argus\data\synthetic_ncrp_dump.xlsx` and `.csv` (anyone can regenerate them), any `.env`, the four modified seed CSVs and anything in `argus\reports\`.

## If something goes wrong

- **`ARGUS_HASH_KEY is missing`.** Step 3 wasn't saved, or the line has a space before `ARGUS`.
- **`permission denied for table ncrp_rows`.** Run the create-table command in step 5 again; it re-applies the grants.
- **No "NCRP analysis" in the sidebar.** Same cause as Phase 6: your Phase 5 `app.py` may use `st.navigation`. Paste me its top 30 lines.
- **"none approved yet".** See step 6.
- **An Action value listed as "not in config/ncrp_action_groups.csv".** Add a row to that file with the value and its group, then refresh.

## How the numbers are counted

- **Complaint:** one acknowledgement number.
- **Reported amount:** Disputed Amount on the complaint's first layer (Transaction Amount where Disputed Amount is blank).
- **Money trail amounts:** Transaction Amount on the rows at that layer, grouped by Action. "Sent onward" is Money transfer TO Amount.
- **First hold:** earliest Action Taken Date among the complaint's "Transaction put on hold" rows. Start = Date & time of reporting / escalation (Complaint Date at midnight if blank). A hold recorded before the report is listed as a data problem, not timed.
- **Speed (watchlist):** a "Money transfer TO" row is joined to the next layer's row when its onward UTR equals that row's UTR. Days between their Transaction Dates; 0 = same day. Dates only, so it can't see hours.
- **Shares victims with:** other accounts appearing in at least one of the same complaints.
- **Trail reaches layer:** the deepest layer in any complaint the account appears in.

## Open questions (yours to decide)

1. **New accounts with early complaints.** The NCRP dump has no account-opening date. A small file from the core banking system (account number, open date) would let the loader fingerprint it the same way and flag "complaint within N days of opening". Add it?
2. **AePS.** Grouped as Cashed out (cash withdrawal through a correspondent). Move it to Moved on? It's one cell in `ncrp_action_groups.csv`.
3. **Starting values on the watchlist** (5 complaints, layer 3, same day, 3 linked accounts, score 4). Pick ones that suit your data after a real dump.
4. **Account numbers on screen.** Only the last 4 digits and a reference are shown. Do you want full numbers visible on your PC only? That needs a separate, never-pushed lookup and a deliberate decision.
5. **District map page.** Its complaints table still has no fraud type. The fraud-type map lives on the NCRP page instead. Fine?

## Questions to be able to answer unaided

1. Why fingerprint account numbers instead of storing them? (Linkage without exposure. The key stays on your PC, so a leaked database can't be searched by account number.)
2. Why is "Action Taken by" reduced to API / Manual? (The question is about channel speed, not people. Staff names add risk and nothing to the answer.)
3. Why are thresholds on the page and not in the code? (They depend on the data and the risk appetite. Showing the cut-off in each reason makes every score explainable.)
4. Why does the speed signal use the UTR join? (It's the only link the dump gives between one layer and the next. Without it, "fast" would be a guess.)
5. Why are unreadable dates and unknown Actions listed rather than dropped? (Silent drops understate risk and hide data-quality problems.)
6. Why does a branch hotspot not mean the branch did anything wrong? (It shows where mule accounts sit. It may reflect location, a campaign or onboarding gaps; it is a reason to review, not a finding.)
7. Why only approved batches by default? (Maker-checker from Phase 2 and 5: nothing unreviewed reaches a chart you might present.)
