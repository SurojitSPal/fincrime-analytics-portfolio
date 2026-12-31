# ARGUS Hub

One screen to start, open and stop every Argus part, like Anaconda Navigator for Argus. It opens at
http://127.0.0.1:8760 with `ARGUS_Hub.bat`, from the "ARGUS Hub" desktop shortcut, or from the 🧭 button at the
end of the dashboard's add-on strip.

The Hub only starts a part, opens its page in a new tab, runs its command or stops it. It reads no data file and sends
nothing over the network. Every part runs on fictional data, on this computer only.

## What is on the screen

| Group | Parts | How each opens |
|---|---|---|
| 1 · Investigate | Argus dashboard, Command Center, ARGUS Agent, Sanctions screening, LEA requests desk | Start, then Open (new tab) |
| 2 · Decide and check | TM alerts, Review desk, Scenario lab | Start, then Open |
| 3 · Sign off and tune | AEGIS approvals; THEMIS approvals | Start, then Open (THEMIS needs PostgreSQL running) |
| | AEGIS self-check; THEMIS tuning cycle; ATLAS data checks | Buttons run the command and show its result |
| 4 · Report and prepare | Power BI MI report; Data cleaning workbook | Open in their own Windows program |

Top bar: Python version, free memory, free disk, whether the THEMIS database is running, and the sanctions lists'
date (marked when over a day old). Buttons: **Start my usual set** (choose it in Settings; only the dashboard by
default), **Stop all**, **Refresh**. A part that is not on this computer shows "Not installed" and stays greyed out.

Fixed addresses: Hub 8760, dashboard 8765, Scenario lab 8766, Review desk 8767, screening 8768, ARGUS Agent 8769,
THEMIS approvals 8770, AEGIS approvals 8771, TM alerts 8772, Command Center 8773, LEA desk 8774.

Stop only closes a program that is listening on that part's address and is that part's own screen. Anything else
on the address is left alone, and the Hub says so.

## New laptop

1. Install Anaconda (free) and GitHub Desktop. Clone the project into any folder.
2. Double-click `argus\hub\Setup_ARGUS.bat` once (internet needed). It installs every package the parts need into
   Anaconda "base" (the Python every Argus start file uses), checks PostgreSQL and Power BI Desktop, and puts an
   "ARGUS Hub" shortcut on the desktop.
3. Only for THEMIS and ATLAS: install PostgreSQL and follow `themis/docs/PHASE1_RUNBOOK`. Only for the MI report:
   install Power BI Desktop.
4. On the old laptop, Hub sidebar, **Move to a new laptop**, **Make move pack**. On the new laptop, restore it there.

The move pack carries only this laptop's records: AEGIS sign-off trail, THEMIS reports, Review desk decisions, QC,
STR drafts, desk states and Hub settings. Spreadsheets, the dashboard's upload copies (`excel_cache`) and any path
that looks like real or raw data are never packed, and are refused on restore. ARGUS works on synthetic data only
(see `docs/DATA-GOVERNANCE.md` at the repository root), so there is no real NCRP export to move.

## Linking into the dashboard

`install\Link_Dashboard.bat` adds the 🧭 ARGUS Hub button at the end of the dashboard's add-on strip and one line in
the Command Center's add-on list. It keeps a copy of both files first; `install\Unlink_Dashboard.bat` puts them back.
`ARGUS_Dashboard.bat` is not changed: Argus starts exactly as before.

## Files

- `hub_app.py`: the screen. `parts.py`: the list of parts (relative paths, ports, commands). `control.py`: start,
  stop, commands, health. `movepack.py`: the move pack.
- `ARGUS_Hub.bat`, `Setup_ARGUS.bat`, `requirements-all.txt`, `install/`, `tests/` (run `install\Run_Tests.bat`).
- `local/`: this laptop's settings, logs, move packs and restore backups. Git ignores it.

Designed by Surojit S Pal; software written with Claude to that design.
