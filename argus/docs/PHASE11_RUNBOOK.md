# Phase 11 · NCRP-ready dashboard, 115 questions, layout fixes

Built 11 Dec 2026 on top of Phase 10. Tested on a **fictional** NCRP-style file. Only fictional data belongs in this repository.

## What changed

1. **Intelligence**: ranked proposal in `docs/DASHBOARD_INTELLIGENCE_PROPOSAL.md`, with the parts of the 8-page plan the data cannot support.
2. **Fit to screen**: the right-hand state column now stretches to the bottom of the dashboard; the 10 cards share the height equally. Full-width page.
3. **Ranked by** sits under "Top 10 mule hotspot states" on the right (moved out of the sidebar).
4. **Loss band chart replaced** by Layer 0, 1, 2, 3, 4+ bars, with a switch for Records, Complaints or Amount. Click a bar to filter.
5. **Ask ARGUS**: 115 questions in 8 groups, 2 boxes a row. Each answer is worked out from the file. A missing column is named, never guessed.
6. **Five donuts**: fixed grid, number centred in each, label and % under each, no overlaps.
7. **Hub data fixed**: NCRP rows are now linked layer to layer through "Money transfer TO", each victim counts as a separate sender, loss uses Disputed Amount once per complaint. Hubs now show their full complaints, amounts and senders. The Hub tab lists only hubs in the current filters (switch to see all) and shows both in-view and whole-file complaint counts. "Channel known 0%" now reads "Channel known: not in file", because NCRP has no channel column; it no longer pulls the quality score down.
8. **Victim state table replaced** by the Sub category of complaint table (falls back to modus, then state). Click a row to filter.

Also: header title no longer wraps, the subtitle no longer gets cut, header filters are now Victim state, Sub category, Modus operandi and Complaint date. The Channel donut becomes "What happened to the money" (from the Action column). Pass-through speed shows "same day" or days when the file has dates without times.

## Files (in `argus/dashboard/`)
- Changed: `app.py`, `engine.py`, `panels.py`, `charts.py`, `theme.py`, `requirements.txt`, `ARGUS_Dashboard.bat`
- New: `qa_ncrp.py` (the 115 questions), `reference/ncrp_action_groups.csv` (Action wording to group; edit it if your file uses other wording), `tests/test_ncrp.py`
- Docs (in `argus/docs/`): `DASHBOARD_GUIDE.md` (rewritten for NCRP), `DASHBOARD_INTELLIGENCE_PROPOSAL.md`, this runbook

## Run it

1. Double-click `argus/dashboard/ARGUS_Dashboard.bat`. If Streamlit is older than 1.50 it stops and asks before updating it; press a key to update, or close the window to stop.
2. Press **Demo**, or make a fictional NCRP-style file with `argus/generator/generate_ncrp_dump.py` and upload it. For that file, in the left panel, pick the sheet holding the transfers and leave the complaints sheet as "(none)".
3. Check: with the NCRP-style file, hubs show complaints and senders above 1; the right column ends level with the last chart; Ask ARGUS has 8 boxes.

Never commit a real NCRP file.

## Tested here
- 24 tests pass, 2 skipped (8 new NCRP tests: column matching, layer linking, one sender per victim, loss counted once, all 115 questions answer, missing columns named, account masking).
- Streamlit app tests on the fictional NCRP file, a copy with columns removed, and the demo data: all 6 tabs load; header filters, layer and sub category clicks, the ranked-by selector, 8 sample questions and the hub switch all run without errors.
- Not seen in a real browser: none can be installed in the cloud workspace. The layout CSS targets Streamlit 1.50+ class names.
