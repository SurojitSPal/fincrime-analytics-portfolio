# ARGUS Review desk · runbook (upgrades of 15 Dec 2026)

Built 15 Dec 2026 in the cloud on synthetic data only. **Not installed on your PC, not committed, not pushed.**

## What it is
A separate app, the **Review desk**, beside the Scenario lab: `argus/scenario_lab/review_desk_app.py`, at
http://127.0.0.1:8767. Four tabs on the left:

1. **🔎 Alert review** (disposition loop). Mark each alert true positive or false positive, with a reason code and a note.
   Decisions go into a hash-chained file, so any later edit is caught. It shows precision per rule, the top false-positive
   reasons, which single threshold to raise to cut false positives, a below-the-line sample to review, and an export for THEMIS.
2. **📉 Below-the-line** testing. Lowers one threshold at a time (95% down to 70%). Counts extra alerts and real hits with the
   lab's answer key, and estimates them the way a bank would, from investigator decisions. Suggests a step only if the extra
   alerts are productive enough (default 20%, THEMIS green) and fit your workload budget.
3. **📝 STR drafter**. From a true-positive alert it drafts the narrative (subject, who, what, when, where and how, why, review,
   typology, status, limits). Sends it to AEGIS as pending: owner (Principal Officer) and reviewer sign. ARGUS never files.
   An AI rephrase hook exists but is off; no API key is needed.
4. **ℹ️ How it works**.

The ARGUS dashboard sidebar gets three direct links, one per tab, under **Open Scenario lab**. The Scenario lab itself is
unchanged.

## Files in the zip (same paths as your repo)
- New: `argus/scenario_lab/review_desk_app.py`, `dispositions.py`, `btl.py`, `str_drafter.py`, `ARGUS_Review_Desk.bat`,
  `UPGRADES_RUNBOOK.md`, `tests/test_upgrades.py`; `themis/tuning/disposition_feed.py`, `themis/tests/test_disposition_feed.py`
- Changed: `argus/scenario_lab/integrations.py` (one general "send to AEGIS" helper), `.gitignore` (decisions and drafts stay
  local), `README.md`, `tests/test_lab.py` (tests write to a temp folder); `argus/dashboard/lab_link.py` (Review desk links),
  `ARGUS_Dashboard.bat` (also starts the desk), `README.md`

## Copy to your PC (Anaconda Prompt or CMD)
1. Right-click `argus_upgrades_dec15.zip` in Downloads, **Extract All**, and choose the `Downloads` folder itself, so you get
   `Downloads\argus_upgrades_dec15\repo`.
2. Copy it over the repo (it adds and replaces only the files listed above):
   ```
   xcopy /E /Y /I "%USERPROFILE%\Downloads\argus_upgrades_dec15\repo" "%USERPROFILE%\Documents\GitHub\fincrime-analytics-portfolio"
   ```
3. Run the tests:
   ```
   conda activate base
   cd /d "%USERPROFILE%\Documents\GitHub\fincrime-analytics-portfolio\argus\scenario_lab"
   python -m pytest tests -q
   cd ..\..\themis
   python -m pytest tests\test_disposition_feed.py -q
   ```
   Expect the lab tests to pass with 2 or 3 skipped (the AEGIS queue tests run only when pointed at copies), and 4 passed for THEMIS.
4. Close any open ARGUS server windows, then double-click `argus\dashboard\ARGUS_Dashboard.bat`. It now also starts the
   Review desk. Or open the desk alone with `argus\scenario_lab\ARGUS_Review_Desk.bat`.

## Check it works (5 minutes)
1. In the dashboard sidebar, click **🔎 Alert review ↗**. The desk opens on that tab, scenario S1, 47 alerts pending (seed 7).
2. Open **Simulated investigator**, press **Fill pending alerts**. Precision (decisions) fills in, about 55%, Green on yield.
   Tick off "Count decisions made by the simulated investigator" and the figures go blank: only named decisions count then.
3. Record one real decision yourself: pick an alert, choose a decision, a reason, a short note, **Record decision**.
4. Under **Tuning from decisions**, read the suggestion (on seed 7: raise money in from 50,000 to 60,000, which removes 19 reviewed false positives and loses no true positive).
5. Press **Export decisions for THEMIS**, then from the repo folder:
   ```
   cd /d "%USERPROFILE%\Documents\GitHub\fincrime-analytics-portfolio\themis"
   python -m tuning.disposition_feed
   ```
   It prints observed yield and tier per rule (add `--real-only` to leave out simulated decisions).
6. **📉 Below-the-line** tab: read the recommendation; switch "Judge extra alerts by" to the estimate and compare.
7. **📝 STR drafter** tab: pick a true-positive alert, **Draft the narrative**, check the facts table, **Send to AEGIS for sign-off**.
8. See it waiting in AEGIS, from the repo folder:
   ```
   streamlit run aegis\approval_screen.py --server.address 127.0.0.1 -- --home aegis_data --repo .
   ```

## Tested here
- Scenario lab tests: 46 passed, 5 skipped (the 2 app-page tests need Streamlit, the 3 AEGIS tests need copies). With AEGIS,
  THEMIS and agentcore copies given, the AEGIS tests pass and the STR draft lands in the queue as pending.
- THEMIS: 4 new tests pass; the existing THEMIS suite has 1 failure here only because psycopg2 is not installed in the cloud.
- Every tab and button of the Review desk, and the dashboard links, ran under a test stand-in for Streamlit. Not seen in a
  real browser: the two app tests in `tests/test_upgrades.py` check that on your PC.

## Left for you
- Copy, test and open it (above). Installing on your PC and pushing wait for your yes.
- Suggested commit message: `Review desk: alert disposition loop, below-the-line testing, STR drafter (AEGIS sign-off)`.
  `dispositions/`, `str_drafts/` and `governance_outbox/` are git-ignored.
- Sign-off of any STR draft in AEGIS is yours (owner) and the fictional reviewer's. Nothing is ever filed from ARGUS.
- Optional AI rephrase (costs money, not needed): set `ARGUS_STR_LLM=1`, `ARGUS_STR_LLM_MODEL` and `ANTHROPIC_API_KEY`
  and `pip install anthropic`. A guard keeps the template if the rewrite adds any figure, date or account number.
