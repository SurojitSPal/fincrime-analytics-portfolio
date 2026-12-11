# Note: the NCRP loader

Synthetic data only in this repository. Investigative leads, never verdicts.

ARGUS reads complaint data in two separate ways:

| | Dashboard (`dashboard/ARGUS_Dashboard.bat`) | NCRP loader (`ingest/load_ncrp_dump.py`) |
|---|---|---|
| Use it for | A quick look at a file | The governed pipeline |
| Database | None | PostgreSQL |
| Stored | Nothing | Cleaned rows, as a new batch |
| Review | None | Pending until a second person approves the batch |
| Feeds | The dashboard tabs | The NCRP analysis page (Phase 7) and the AI risk score (Phase 8) |

## Running it

Set up once as in [`PHASE7_RUNBOOK.md`](PHASE7_RUNBOOK.md), steps 3 and 5. Then, from `argus/ingest`:

```
python check_ncrp_loader.py
python load_ncrp_dump.py "C:\path\to\dump.xlsx"
```

The check needs no database and must end with `ALL CHECKS PASSED`.

## What it protects

- Account numbers become a keyed fingerprint plus the last 4 digits. Transaction ids / UTRs become a fingerprint only.
- Card numbers are dropped. "Action Taken by" is kept only as API or Manual.
- The key, `ARGUS_HASH_KEY`, lives only in `ingest/.env`. Keep it: a new key breaks the link to rows already loaded.
- A row already loaded is skipped, so a dump cannot be counted twice.

Keep real dumps outside the repo folder, and never commit them.

## Known issue: Phase 8 database steps

Phase 8 has not yet been run against the Phase 5 roles. From reading the code, `ingest/load_account_profile.py` and the `ml/` scripts that use the database are expected to fail when run as `argus_maker`: they create or alter tables, and the profile loader also sets the approval columns, which the maker role may not do. The profile loader also writes its audit row with the old Phase 2 recipe instead of `governance/audit_chain.py`. Fix these before Phase 8 steps 5 to 10. `load_ncrp_dump.py` is not affected.
