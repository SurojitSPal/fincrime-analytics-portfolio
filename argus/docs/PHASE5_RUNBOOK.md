# ARGUS Phase 5 runbook (governance + reporting)

Synthetic data only. All outputs are investigative leads, never verdicts.
Run these steps in order. Each step says what you should see. If something differs, stop and tell Claude what you saw.

Paths below assume your repo is `C:\Users\Administrator\Documents\GitHub\fincrime-analytics-portfolio`.
"SQL Shell" = the psql launcher you already use (Server/Database/Port/Username prompts: type `argus` at Database).
"Anaconda Prompt" = where you run Python.

---------------------------------------------------------------------------
## QUICK PATH (recommended): one command does sections 1 to 9

Anaconda Prompt:
```
cd C:\Users\Administrator\Documents\GitHub\fincrime-analytics-portfolio\argus
python phase5_apply.py
```
Type the postgres password once (hidden). The script backs up the database, applies the migration and roles, generates random passwords for the three new roles and writes them only into gitignored `.env` files, proves the role separation with real forbidden writes, approves the seed batch, rejects the empty reloads, runs the gated scorer, generates the report and verifies it. It stops with `STOPPED:` on the first problem; send that text to Claude. Safe to re-run. Old `.env` files are copied to `%USERPROFILE%\argus_env_backup_phase5`.
On a new computer, also give `argus_app` a password (note under section 2). Then only: `cd app` then `streamlit run app.py`, and commit/push (section 11). The detailed steps below explain what the script does, for study.

---------------------------------------------------------------------------
## 0. What Phase 5 added

| New / changed | What it does |
|---|---|
| `sql/schema_phase5.sql` | Additive migration: DQ component columns, review columns, hash-recipe version, `run_annotations`, run `params`, fork guard |
| `sql/roles_phase5.sql` | Three new database roles + row-level security on `audit_log` |
| `sql/verify_phase5_roles.sql` | Proves each role is refused what it must be refused (changes nothing) |
| `governance/audit_chain.py` | The ONE place that writes and verifies the hash chain (old v1 rows + new v2 rows) |
| `governance/review_batch.py` | Approve / reject a batch (the maker-checker second act), with the DQ gate |
| `governance/dq_gate.py`, `config.py` | Gate rules and thresholds (domain calls live in `config.py`) |
| `ingest/load_batch.py` (changed) | Stores DQ components, writes audit via the shared module, cannot set checker columns |
| `analysis/score_network.py` (changed) | Scores only APPROVED batches; method `phase3_v3`; same-complaint drain; logs a `recompute` event; stores run parameters |
| `reporting/generate_report.py` + `templates/lead_pack.html.j2` | Investigator / MLRO lead pack (HTML), SHA-256 written to `audit_log` |
| `app/pages/1_Governance.py` (new), `app/app.py` (changed) | Four governance panels; run flags read from the database; hop queries limited to the run's batches |

---------------------------------------------------------------------------
## 1. Before you start

1. Back up the database (Command Prompt; adjust the path if PostgreSQL is elsewhere):
   ```
   "C:\Program Files\PostgreSQL\18\bin\pg_dump.exe" -U postgres -d argus -F c -f "%USERPROFILE%\argus_before_phase5.dump"
   ```
   Keep that file OUTSIDE the repo. To undo everything later: drop the database and `pg_restore` it.
2. Anaconda Prompt: `python -c "import jinja2, streamlit, psycopg2, networkx; print('ok')"` should print `ok`.
3. NEVER run `sql/schema.sql` again on this database. It starts with `DROP TABLE ... CASCADE` and wipes everything.

---------------------------------------------------------------------------
## 2. Apply the migration and the roles (SQL Shell, as postgres)

At the `argus=#` prompt (forward slashes, quotes as shown):

```
\i 'C:/Users/Administrator/Documents/GitHub/fincrime-analytics-portfolio/argus/sql/schema_phase5.sql'
\i 'C:/Users/Administrator/Documents/GitHub/fincrime-analytics-portfolio/argus/sql/roles_phase5.sql'
```

Expect a few NOTICE lines ("does not exist, skipping") and no ERROR. Both files are safe to run twice.
If the migration prints a NOTICE about a fork in `audit_log`, stop and tell Claude.

Set the three new passwords. psql prompts you twice and does not echo or log them:

```
\password argus_maker
\password argus_checker
\password argus_reporter
```

Use three different passwords and keep them for step 3.

On a new computer only: `roles_phase5.sql` also creates the app's read-only role `argus_app` if it is missing. Give it
its own password with `\password argus_app`, then put `APP_DB_USER=argus_app` and `APP_DB_PASSWORD=<that password>`
in `argus/app/.env`.

---------------------------------------------------------------------------
## 3. Point each folder at the right role (edit the `.env` files yourself)

`.env` files are gitignored. Never paste passwords into chat or commit them. Four folders, four roles:

| File | DB_USER | Purpose |
|---|---|---|
| `argus/ingest/.env` | `argus_maker` | loader |
| `argus/analysis/.env` | `argus_maker` | scorer |
| `argus/governance/.env` (NEW file) | `argus_checker` | review command |
| `argus/reporting/.env` (NEW file) | `argus_reporter` | report generator |
| `argus/app/.env` | unchanged (`APP_DB_USER=argus_app`) | read-only app |

Each of the four needs these lines (the app keeps its own existing ones):

```
DB_HOST=localhost
DB_PORT=5432
DB_NAME=argus
DB_USER=<role from the table>
DB_PASSWORD=<the password you set in step 2>
```

Why this matters: while the loader still runs as `postgres` (a superuser) the maker can approve its own batch at SQL level and rewrite the audit log. The separation is only real once the `.env` files use the new roles.

---------------------------------------------------------------------------
## 4. Prove the role separation (SQL Shell, as postgres; changes nothing)

```
\i 'C:/Users/Administrator/Documents/GitHub/fincrime-analytics-portfolio/argus/sql/verify_phase5_roles.sql'
```

Read each `EXPECT:` line against what printed. Expected: T1, T2, T4-T8, T11, T13, T15, T16 print an ERROR (permission denied or row-level security). T3, T9, T10, T12 are POSITIVE CONTROLS and must succeed. T14 prints a number. Nothing is written.

---------------------------------------------------------------------------
## 5. Check the old chain still verifies under the new verifier (Anaconda Prompt)

```
cd C:\Users\Administrator\Documents\GitHub\fincrime-analytics-portfolio\argus\governance
python audit_chain.py --verify
```

Expect: `Chain verified OK: N audit_log row(s) (N v1, 0 v2)`. All your Phase 2 rows are "v1". Write down the head hash it prints (it also goes into every report).

---------------------------------------------------------------------------
## 6. Review the batches (the maker-checker second act)

```
python review_batch.py list
```

Columns: rows, composite DQ, components, gate (PASS / WARN / BLOCK), status. Your earlier batches have no stored components, so the one with real rows shows `WARN` (approvable with a reason). Zero-row duplicate reloads show `BLOCK`.

Approve the batch(es) that carry the data (largest `rows`; the zero-row duplicates carry none):

```
python review_batch.py approve <BATCH_ID> --checker surojit --reason "Seed dataset, loaded and reconciled in Phase 2; DQ components pre-date Phase 5"
```

Reject each zero-row duplicate (rejecting needs a reason):

```
python review_batch.py reject <BATCH_ID> --checker surojit --reason "Duplicate-only reload, nothing new"
```

Notes: you are both maker and checker, so each decision is labelled `self-approved (solo simulation)` on purpose. A decision is final. Then re-verify: `python audit_chain.py --verify` (rows go up by one per decision).

---------------------------------------------------------------------------
## 7. Recompute under the gate (Anaconda Prompt)

```
cd ..\analysis
python score_network.py
```

Expect (seed batch only approved; your numbers should match if you approved exactly the batch that carries the data):
- `Approved batches in this run: 1`
- `Fastest-drain accounts changed by the same-complaint rule: 3 ['ACC001853', 'HUB000002', 'HUB000004']` (three; ACC001853 is an ordinary account)
- `accounts_scored: 3520, hubs_identified: 25`
- `Benford: acceptable (MAD=0.00690, n=3004)`
- top of the list: HUB000001 ~97.2, HUB000002 ~85.9, HUB000003 ~66.4, HUB000004 ~66.0, HUB000006 ~62.8

What changed versus run 5: the hub SET is the same (25) but the ORDER is not. Under the old method HUB000002 narrowly beat HUB000001 (89.18 vs 89.07) on a 0-second "drain" that was two different complaints sharing an hourly timestamp. With the same-complaint rule HUB000001 clearly leads.

If it says `No approved batches`, step 6 is not finished.

---------------------------------------------------------------------------
## 8. Generate and verify the report

```
cd ..\reporting
python generate_report.py --list-runs
python generate_report.py --run-id <new run id> --prepared-by surojit
```

Runs 1-5 show `no - flagged: ...` and cannot be reported (by design). The new run shows `yes`. The command prints the file path, its SHA-256 and the chain head. Open the HTML file in a browser.

```
python generate_report.py --verify-report reports\<file name>.html
```

Expect `MATCH`. Study exercise: open the file in Notepad, change one digit, save, run verify again. Expect `NO MATCH ... modified after generation`. Then regenerate; do not edit the original again.

Reports are written to `argus/reports/` which is gitignored. Do not commit them (they carry account ids).

---------------------------------------------------------------------------
## 9. See the governance page (Anaconda Prompt)

```
cd ..\app
streamlit run app.py
```

Click "Governance" in the sidebar. Press "Verify chain now": expect green. Check the four panels. Then in the main page pick Run 1: it should show the obsolete and pre-gating banners, now read from the database, not a hardcoded list.

---------------------------------------------------------------------------
## 10. Optional tamper demos for study (SQL Shell as postgres; always restore)

Direct approval bypass (what the chain's state check catches):
```
UPDATE ingestion_batches SET checker_status = 'approved' WHERE batch_id = '<a rejected BATCH_ID>';
```
Press "Verify chain now" (or `python audit_chain.py --verify`): FAILED, state mismatch. Restore:
```
UPDATE ingestion_batches SET checker_status = 'rejected' WHERE batch_id = '<same BATCH_ID>';
```
Edited event text:
```
UPDATE audit_log SET detail = 'edited' WHERE log_id = <an approval row id>;
```
Verify fails on that row. Restore by running the same UPDATE with the original text (see it first with `SELECT log_id, detail FROM audit_log;` BEFORE you edit).

---------------------------------------------------------------------------
## 11. What to commit with GitHub Desktop

Commit (new or changed): everything under `argus/sql/`, `argus/governance/`, `argus/reporting/` (not `reports/`), `argus/ingest/load_batch.py`, `argus/analysis/score_network.py`, `argus/app/app.py`, `argus/app/pages/`, `argus/docs/PHASE5_RUNBOOK.md`, `argus/phase5_apply.py`, `.gitignore`.
Do NOT commit: any `.env`, `argus/reports/`, the four modified seed CSVs (left uncommitted on purpose), or any dump file.
Suggested split: commit 1 = governance plumbing (sql, governance, loader, scorer); commit 2 = reporting + app.

---------------------------------------------------------------------------
## 12. If something goes wrong

- A step errors: copy the exact error text to Claude. Do not retry the same step repeatedly.
- Full undo: in SQL Shell as postgres `DROP DATABASE argus;` `CREATE DATABASE argus;` then restore the step 1 dump with `pg_restore`. The code files are in git and can be discarded in GitHub Desktop.
- Forgot a role password: SQL Shell as postgres `\password argus_maker` again.

---------------------------------------------------------------------------
## 13. When all of the above passes

Tell Claude: the run id you generated, the report verify result, and that you pushed. Claude then updates the Build Tracker and the "Report" stage on the architecture page from planned to built. Those two updates are deliberately held until you confirm the run and the push.
