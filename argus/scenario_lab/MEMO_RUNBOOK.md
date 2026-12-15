# ARGUS tuning memo pack · runbook (15 Dec 2026)

Built 15 Dec 2026 in the cloud on synthetic data only.

## What it is
A fifth tab in the **Review desk**, **🗂 Tuning memos**, plus a command-line tool, `argus/scenario_lab/memo_pack.py`.
For every threshold change saved in the Scenario lab (version N to version N+1 of a scenario) it writes **one A4 page of
evidence**, the kind model risk and internal audit ask for:

1. **Summary**: what changed and what it did, in one sentence, plus the memo ID and the evidence status.
2. **What changed**: each parameter, before and after, tightened or loosened.
3. **Scenario lab result**: both versions re-run on the same test data (alerts, mules caught, mules missed, wrongly flagged),
   and a check that the re-run matches what was saved.
4. **Investigator decisions**: true positives kept or lost, false positives removed, coverage, who decided, top reasons.
   Simulated decisions are shown but never count as evidence.
5. **Below the line**: the changed thresholds stepped to 90%, 80% and 70%, and what that would add.
6. **AEGIS sign-off (read only)**: owner and reviewer decisions for that version, if any, and whether the fingerprint matches.
7. **Evidence checklist**: seven checks, each passed or not. All passed gives "Evidence complete"; otherwise "Evidence gaps".
8. **Limits**.

The memo is a **document only**. It never approves, files or changes anything. Approval stays the owner and reviewer
sign-off in AEGIS, which is yours. The memo ID (`TMM-S1-v1-v2-xxxxxxxx`) is a fingerprint of the evidence, so the same
evidence always gives the same ID, and a pack carries a `MANIFEST.sha256` that shows if any file was edited later.

## Files in the zip (same paths as your repo)
- New: `argus/scenario_lab/memo_pack.py`, `tests/test_memo_pack.py`, `MEMO_RUNBOOK.md`
- Changed: `argus/scenario_lab/review_desk_app.py` (the new tab), `tests/test_upgrades.py`, `README.md`, `.gitignore`
  (`memo_packs/` stays local); `argus/dashboard/lab_link.py` (a fourth direct link in the sidebar), `argus/dashboard/README.md`

No new libraries. It uses pandas and numpy, which you already have.

## Copy to your PC (Anaconda Prompt or CMD)
1. Right-click `argus_upgrades_memo.zip` in Downloads, **Extract All**, and choose the `Downloads` folder itself, so you get
   `Downloads\argus_upgrades_memo\repo`.
2. Copy it over the repo:
   ```
   xcopy /E /Y /I "%USERPROFILE%\Downloads\argus_upgrades_memo\repo" "%USERPROFILE%\Documents\GitHub\fincrime-analytics-portfolio"
   ```
3. Run the tests:
   ```
   conda activate base
   cd /d "%USERPROFILE%\Documents\GitHub\fincrime-analytics-portfolio\argus\scenario_lab"
   python -m pytest tests -q
   ```
   Expect all to pass, with 2 or 3 skipped (the AEGIS queue tests run only when pointed at copies).
4. Close any open ARGUS server windows, then double-click `argus\dashboard\ARGUS_Dashboard.bat`.

## Check it works (3 minutes)
1. In the dashboard sidebar, click **🗂 Tuning memos ↗**. The Review desk opens on that tab.
2. The table lists each saved change. On the repo's sample versions there is one: S1 version 1 to version 2 (merchant
   minimum distinct remitters 25 to 39).
3. Pick it. The page shows the memo and a status banner. With only simulated decisions and nothing sent to AEGIS it says
   **Evidence gaps**, which is correct: record at least 10 decisions yourself in **🔎 Alert review** and sign the version in
   AEGIS, and it turns to **Evidence complete**.
4. **Download HTML**, open it in your browser, press **Ctrl+P** and **Save as PDF**. It fits one A4 page.
5. **Build memo pack** makes a zip of every memo, its evidence file, an index and the manifest.

## From the command line (optional)
```
cd /d "%USERPROFILE%\Documents\GitHub\fincrime-analytics-portfolio\argus\scenario_lab"
python memo_pack.py --scenario S1
python memo_pack.py --scenario S1 --real-only
```
`--real-only` leaves simulated decisions out completely. Packs go to `argus\scenario_lab\memo_packs\` (git-ignored).

## Tested here
- Scenario lab tests: 58 passed, 7 skipped (the Streamlit page tests need Streamlit, the AEGIS tests need copies). With
  AEGIS, agentcore and THEMIS copies given: 61 passed, 4 skipped.
- On a throwaway AEGIS copy with owner and reviewer sign-off and 12 named decisions, the memo read "Evidence complete" and
  "Signed off" and rendered on one A4 page.
- The new tab and its buttons ran under a test stand-in for Streamlit. Not yet seen in a real browser: the page tests in
  `tests/` check that on your PC.

## Left for you
- Sign-off of any scenario version in AEGIS is yours (owner) and the fictional reviewer's. The memo only reads it.
- Your real NCRP data, `argus\data` and `argus\ml\models` are never part of this change.
