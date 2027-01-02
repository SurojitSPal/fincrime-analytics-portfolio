# ARGUS changelog

What was added or changed, newest first. Every part runs on synthetic or fictional data only. ARGUS output is an
investigative lead, never a verdict. Each entry matches a commit on main, so the history can be checked.

## 2 Jan 2027

### UAT pack for Argus and the add-ons

- Added `argus/uat/`: UAT plan with entry and exit criteria and maker, checker and approver roles, 95 test cases with expected and actual results, defect log, sign-off sheet, evidence, and a one-click `Run_UAT.bat` for regression. Cloud runs on synthetic data (30 and 31 Dec 2026): 71 pass, 5 fail, 3 blocked, 16 to run. Ten defects logged: the High one is fixed by the layout update, D-01, D-02, D-03, D-06, D-07, D-09 and D-10 were fixed on 1 Jan 2027, D-08 is accepted as a known limit and D-05 is still open.
- Why: so a reader can see what was tested, what failed and what was done about it.

### AEGIS MCP tests skip without the mcp package

- The two AEGIS test files that use `mcp` now load on a computer without that package: the MCP server tests skip, and the other guardrail tests in the same file still run. Tests only.
- Why: without the package both files failed to load, so none of their tests ran (found in the laptop UAT run, defect D-09).

### Known limit on About & limits: date-only files and speed points

- About & limits now says that in a file whose dates have no clock time, money forwarded on the same day reads as 0 seconds and gets the full 20 speed points, so the hub score can be higher than the real timing would give. Wording only: no score, weight, flag or cut-off changed.
- The score cut-off stays at 70 after a back-test on synthetic data.
- Why: a reader of a date-only result should know the speed part can be overstated. It is recorded as a limit instead of changing the score just before Argus is frozen.

### Scenario MI library check passes on Windows

- The fingerprint check on the frozen copy of the TM scenario library ignores Windows line endings. The library and the results are unchanged.
- Why: Git on Windows checks the files out with different line endings, so the test failed with nothing edited (defect D-06).

### AEGIS tests skip without the optional paid SDK

- The tests that need `claude_agent_sdk` (the Claude backend tests and one server-build test) now skip when it is not installed, and run as before when it is. Tests only.
- Why: the SDK is optional and paid, so on a computer without it the AEGIS tests could not pass (defect D-03).

### Two link-installer tests start from an unlinked copy

- Hub and LEA desk tests: each now takes the add-on's own additions out of the copied dashboard before it checks link and undo. Tests only; the installers and the dashboard are unchanged.
- Why: the live dashboard is already linked, so both tests failed although the installers worked (defect D-02).

### Fresh install creates the app's read-only role

- `sql/roles_phase5.sql` now creates the role `argus_app` if it is missing, without a password, and gives it read access to the six tables the app reads (the governance grants are as before). It stays read-only. The Phase 5 runbook says how to set its password. On a computer that already has the role, nothing changes.
- Why: on an empty database the setup stopped, because no file created the role (defect D-01).

## 1 Jan 2027

### README footer: defence sheets

- README footer: written defence sheets exist for THEMIS and ATLAS only. Wording only.
- Why: the footer claimed every phase had one.

### THEMIS: run on pandas 2

- THEMIS: measures run on pandas 2 as well as pandas 3.
- Why: the measures failed on a computer with pandas 2.

### Supporting document on a correction

- Data management, Fix and approve: the analyst can attach one optional supporting document to a correction (PDF, PNG, JPG, DOCX, XLSX, TXT, CSV or EML, up to 5 MB). The supervisor opens it from the approval queue; the second line can open it when testing a sample. It stays on the computer, outside git.
- Its name and SHA-256 fingerprint go into the approval record. A request whose document was later changed or removed cannot be accepted. Reasons, approval rules and the score are unchanged.
- Why: a typed reason says what the proof is, but an approver could not open it to check.

### Hub list shows dormant accounts that woke up

- Dashboard: a second, optional upload takes the account profile file beside the complaint file. The hub list on Hub map & details then has a column "Woken from dormant" (Yes with the date, No, or Not known) and a line above it with the count. It uses the AI risk score's rule: woken in the 90 days before the account's first complaint. Without a profile file, or a row for the account, it reads Not known, never No.
- Only Account Number and Reactivated From Dormant Date are read, and the file is not saved. No score, flag or cut-off changed.
- Why: dormancy is in the bank's own records, not in the complaint file, so checking it meant opening a second sheet.

### Donut legends no longer hide slices

- Dashboard: clicking or double-clicking a legend entry on the three donuts (What happened to the money, Money by channel, Hub-linked share by trail length or deepest layer) no longer hides a slice. No figure changed.
- Why: a hidden slice re-based the percentages while the centre total stayed the same, which could mislead.

### Heatmap title: day and hour

- Dashboard: the heatmap "Transfers by weekday and hour" is now "Transfers by day and hour", and "Transfers by weekday (file has dates, no times)" is now "Transfers by day (file has dates, no times)". The READMEs and the dashboard guide say "day and hour" too. Titles only, no figure changed.
- Why: the grid includes Saturday and Sunday, so weekday was misleading.

### A reason for going on needs at least 50 characters

- Data check to dashboard details: the reason for going on with failed controls must be at least 50 characters, both the one logged for medium or low failures and the one sent to the second line for high failures. Spaces at either end and repeated spaces are not counted. A count under the box shows how far it is, and a shorter reason is neither logged nor sent, so Continue stays locked.
- Reasons for corrections and approver comments keep their own minimums. Reasons already on record are unchanged.
- Why (added 1 Jan 2027): An override needs a reason a reviewer can act on.

### Money flow chart: transfers per complaint

- The chart titled "Complaints by number of layers" counts transfer rows in each complaint, not how many layers deep the money went. It is now "Complaints by number of transfers", and its axis shows whole values only.
- The Ask ARGUS layers answer now says transfers per complaint for the same average, and the two READMEs name the chart the same way. No figure or calculation changed. The Layers page, which does show layer depth, is unchanged.
- Why (added 1 Jan 2027): The title said layers but counted transfers.

### Data check: Accuracy card removed

- The Accuracy card ran no rules, so it is gone. Eight quality cards remain, four to a row.
- A drop-down under them, What cannot be tested, lists accuracy (it needs a trusted source to compare with, and none is connected) and any rule that could not run on the loaded file. The 21 rules and their results are unchanged.
- Why (added 1 Jan 2027): It ran no rules, so it could mislead.

### Enter signs in on the passcode box

- Data check and data management sign-in: pressing Enter in the passcode box now does the same as the button (Sign in, or Set and sign in the first time). The passcode rules, refusals and approval record are unchanged. Demo logins only.
- Why (added 1 Jan 2027): One less click at sign-in.

### Screen fixes: data check cards, state headings, risk levels, dashboard charts

- Data check: the quality-dimension cards grow to fit their text, so titles and rule counts are no longer clipped and NOT TESTABLE stays inside its card. The four summary tiles above every dashboard page use the same card and no longer squeeze their lines either.
- Dashboard: the state list beside the hotspot map now has column headings, State and Hub-linked complaints.
- Command Center filled from your file: a pop-up by "Complaints by risk level" states how High, Medium and Low are decided, with a line that these are complaint levels and not account tiers. The rules are unchanged.
- The same page no longer shows small trend lines on its five number cards. They had no axis, each was scaled to its own range, the Hub accounts line counted transfers into hubs, and empty periods in the score line showed as 0. "Complaints over time" stays.
- Dashboard tab: the complaints and amount chart is now two bar rows, each from zero and labelled, with the totals in words. A file covering up to 45 days is shown by day, up to 200 days by week, longer by month, so a one-month file is no longer one giant bar. Clicking a bar still filters the page.
- Dashboard tab: the weekday and hour grid runs from green (few transfers) to red (most); empty cells stay blank.
- Why (added 1 Jan 2027): Clipped or unlabelled screens lead to wrong reading.

### Data check: the controls behind each failed box

- Pointing the mouse at High failed, Medium failed or Low failed (or clicking the box) lists every control of that priority with its ID, what is checked, score, pass mark and PASS or FAIL. Each box also shows "N of M passed". No score or pass mark changed. Synthetic data only.
- Why (added 1 Jan 2027): See what failed before going on.

### Scenario MI button on the dashboard

- The main dashboard now has a Scenario MI (monthly) row with Start / Open under the add-on buttons, linking to the merged TM scenario library's monthly MI pane (`argus/scenario_merge`, http://127.0.0.1:8779). Synthetic data only.
- Why (added 1 Jan 2027): Scenario review one click away.

### Data check and data management before the dashboard details

- New add-on `argus/data_management`. A file loaded in ARGUS now goes to a data check, then data management, then the dashboard details.
- Data check: each control's score against its pass mark, the gap, rows to fix, and the exact cell of every failure (Excel column letter and row number), with a marked Excel copy whose links jump to each cell.
- Five tabs: Quality (21 rules in eight dimensions, reconciliation, profile), Lineage (column to score signal, failed rules ranked by effect on detection), Dictionary (critical data elements, owners, stewards), Fix and approve (a new copy only, after approval), Issue log.
- Maker and checker on every correction: an analyst proposes a cell or a group of similar fixes; a first-line supervisor accepts, rejects or returns it. Nothing applies until accepted, and only to a copy, which the dashboard uses without a re-upload.
- A high control failing needs the second line's approval to go on; medium and low need a logged reason.
- Second-line screen: full trace, pass or fail testing of a random sample, and a summary (pending age, rejections, overrides by analyst, repeat failures).
- Hash-chained approval record. Changed data is labelled "modified, approved by" on the dashboard and in PDFs; changed cells are marked in the Excel copy. Demo logins only, not real access control.
- A made-up demo sheet with planted errors and an answer key. In it, one account split in two by a space is not flagged until the space is fixed.
- The dashboard's "data quality" score is now called "field completeness", because it only counts filled fields. Wording only, no change to the number.
- The loaded file and the Argus score are never changed.
- Why (added 1 Jan 2027): Don't score data nobody has checked.

## 31 Dec 2026

### Typology MI in the MuleHunter parallel run pane

- New "Typology MI" tab: planted mules caught and missed by Argus, by the simulated score and by both together,
  pattern by pattern (fan-in hub, rapid layering, quick cash-out, fan-out split, dormant or new account burst,
  structuring, slow collector), with false flags per pattern and a catch-rate chart. Also in the MI Excel pack.
- On the 8 demo sheets: the simulated score is weak on quick cash-out (2 of 5) and the slow collector (0 of 1);
  Argus is weaker on rapid layering (22 of 26, against 24 of 26). Small counts, synthetic data.
- Why (added 1 Jan 2027): See which patterns each score misses.

### MuleHunter parallel run pane (simulated score)

- New add-on `argus/mulehunter_parallel` (http://127.0.0.1:8780), linked from the main dashboard by one row under the add-on buttons.
- Argus's own hub score side by side with a **MuleHunter-style score (simulated)**. MuleHunter.AI (RBI Innovation
  Hub) runs inside each bank and has no public API, so this is a simulated parallel run, not an integration: it
  shows the design a bank would use, with a simulated score in MuleHunter's place.
- Views: side by side, 2 x 2 agreement matrix, disagreement queue for analysts (Argus network reasons beside the
  simulated drivers, what to check first), monthly MI with a champion / challenger scorecard.
- Same look as the Argus dashboard: it uses the dashboard's own theme file and Streamlit theme (navy background, panels,
  gold titles, KPI band, page tabs, chart colours), so the two always match.
- Argus's scoring is not changed: the pane calls the dashboard engine read-only, and a test checks the scores match.
- Run on the 8 synthetic demo sheets: 45 planted mules; Argus caught 41, the simulated score 39, both together 44.
- Why (added 1 Jan 2027): Test a second score without claiming integration.

### One sidebar box for file and column settings

- File settings, column matching and complaint sheet matching are now one sidebar box, closed unless a required column
  is missing.
- Why (added 1 Jan 2027): Less clutter for the analyst.

### Dashboard layout tidy, visual home and steady risk scores

- New Home screen of 9 tiles with mini charts, a hub risk gauge and an India hotspot map, in three looks (Cards, Grid, Split).
- One text size scale, one tab bar, the same 4 summary tiles and one red / amber / grey risk colour set on every page.
- Risk scores now use a fixed scale instead of being stretched within each file, so an account in 2 or fewer complaints
  stays under 40 in a file of any size (method phase3_v4). Weights and cut-offs are unchanged. Scores differ from
  earlier screenshots and story cards.
- Hub list back-test on synthetic data (docs/HUB_BACKTEST.md). Runbooks now describe synthetic data only.
- Why (added 1 Jan 2027): An account shouldn't score differently by file size.

## Earlier changes (from the commit history)

### 2026-12-29

- Match hub map colour bar to the new Tier 3 wording
- Add hub tiers screenshot showing the new Tier 3 label

### 2026-12-28

- Add scenario merge (200 to 58) and monthly Scenario MI pane
- Correct README, data rules, roadmap and hub tier label
- Add ARGUS Hub: one screen to start, open and stop every Argus part

### 2026-12-27

- README: add the 3-minute ARGUS demo video to Start here

### 2026-12-26

- LEA desk: act from the inbox table with one Action select per row (maker-checker, conflict checks, audit log)
- Hub map: how-to-read guide, priority triage zone, log scale, top 10 by money, score breakdown, tiers
- README: add Command Center, LEA requests desk and today's dashboard changes
- Add ARGUS LEA requests desk: freeze, lien and unfreeze queue from fictional LEA mails, maker-checker, conflict checks
- Dashboard: file load progress bar with stages and time remaining
- Command Center: sharper India map, view locked to India
- Command Center: larger, readable text and map in the dashboard tab
- ARGUS Command Center update: tab inside the dashboard filled from the loaded file, guided tour, working search, layout fixes
- Add ARGUS Command Center front page: main dashboard plus 8 theme screens, India state heatmap, add-on links (synthetic data)
- ARGUS screening: NA reasons, Escalate to field, wider Lists filter, read-only tick note

### 2026-12-24

- TM alerts demo: match the ARGUS dashboard look (navy panels, gold titles, dark theme, chart template, tab-style choices)
- TM alerts demo: threshold watch, live limit highlight, demo analyst login, analyst desk screens, Txn Time and Txn Channel
- TM alerts demo: analyst-entered checks with no defaults, account-spread check, alert list in the familiar layout
- TM alerts demo: 200-scenario alert engine, mock case manager, TM analytics dashboard and MIS report (fictional data)

### 2026-12-22

- ARGUS screening: Update lists now button, automatic refresh at ARGUS start-up when lists are over 24 hours old, keep the old lists if a download fails
- ARGUS screening: public list snapshot (UN, OFAC, UAPA) and synthetic screening results
- ARGUS screening: accept Treasury's OFAC file store (Sanctions List Service on Amazon, US-government region)
- ARGUS screening: record only the host a list is served from (UN uses Azure file storage), never the link's access key
- ARGUS: add Sanctions screening add-on (UN, OFAC, UAPA lists vs synthetic customers; code, SOP, tests)
- ARGUS: add Power BI MI report add-on (synthetic data, star schema, 28 DAX measures, sidebar link)

### 2026-12-21

- README: add Start here block with the ARGUS article, screenshots and run guide

### 2026-12-20

- Tighten .gitignore for real-data paths

### 2026-12-17

- ARGUS dashboard: plain labels, shorter chart titles, one title style, even chart heights
- AEGIS fixes: live Argus profile declares the STR drafter, scans skip secrets and local data, newer runs supersede unsigned proposals

### 2026-12-16

- AEGIS: say fraud risk reviewers instead of FRMC reviewers

### 2026-12-15

- Review desk: four-eyes QC sample of closed alerts (scoring sheet, pass rates by investigator and scenario, rework list)
- README: target roles in India, East Asia and Europe
- README: ARGUS as lead project with add-ons; remove TYPHON and NEMESIS
- Review desk: tuning memo pack (one page of evidence per threshold change, AEGIS sign-off read only)
- Review desk: alert disposition loop, below-the-line testing, STR drafter (AEGIS sign-off)
- Argus: Scenario lab button in sidebar, launcher starts lab, tidy file settings
- Scenario lab: synthetic typology testing, tuning, versions and AEGIS sign-off

### 2026-12-13

- Correct ARGUS README and overview to match Phases 1 to 11
- Add THEMIS: agentic TM scenario tuning with ATLAS data-quality check
- Add AEGIS: agentic AI governance for financial-crime models

### 2026-12-12

- Dashboard: serve on 127.0.0.1 only (not on the network)
- Dashboard: add Download PDF beside each report download
- Fix mixed-format date reading in dashboard
- Dashboard: fix 4 layout glitches (layout only, no figure changes)
- ARGUS Phase 11: add runbook
- ARGUS Phase 11: NCRP layer linking, 115 questions, fit-to-screen dashboard

### 2026-12-11

- ARGUS Phase 8: work with the Phase 5 database roles
- ARGUS Phases 8 to 10: AI risk score, dashboard restyle, NCRP loader note

### 2026-12-10

- FinCrime Analytics Portfolio: ARGUS Phases 1 to 7 and project documentation
