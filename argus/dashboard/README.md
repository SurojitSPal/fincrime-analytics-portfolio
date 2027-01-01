# ARGUS Dashboard (click and upload)

Double-click `ARGUS_Dashboard.bat`. A window opens at http://localhost:8765, served on this computer only (127.0.0.1, not on the network). Load an Excel or CSV file, an NCRP-format export, or press **Demo** for fictional records.

Exploration mode: nothing is stored, audit-chained or approved. Leads, never verdicts. The uploaded file is not saved or sent anywhere, and PDF reports are built in memory. Real case data only on an approved machine; keep *Show real account IDs* off for screen-shares and printouts.

## Tabs

- **Dashboard:** header filters (victim state, sub category, modus operandi, complaint date), KPI band, layer bars, five donuts, sub-category table, top hubs, monthly trend, day and hour heatmap, and the top 10 mule hotspot states on the right. Click a bar or row to filter.
- **Ask ARGUS:** ready-made questions in boxes: 115 in 8 groups for an NCRP-format file, 15 for the demo layout. Each answer is a fixed calculation on the loaded file. A missing column is named, never guessed. No AI service is called.
- **Hub map & details:** hub bubble map, hub lead table and each hub's profile, with CSV and PDF downloads.
- **Money flow & checks:** flow-of-funds chart, top states, pass-through speed, transfers per complaint, Pareto and a Benford first-digit check.
- **Layers:** how far the money travels from the victim, layer by layer.
- **About & limits:** what the dashboard is and is not.

## Woken from dormant (optional profile file)

Under the file upload the sidebar has a second box for an account profile file (the layout `ingest/load_account_profile.py` reads). With it, the hub list on **Hub map & details** shows **Woken from dormant** for each hub: *Yes* with the date if the account was woken in the 90 days before its first complaint, *No*, or *Not known* (no profile file, no row for the account, or a date that cannot be read). Only Account Number and Reactivated From Dormant Date are read. Nothing is saved, and no score, flag or cut-off changes.

## Sanctions screening

The first thing in the sidebar is a boxed **🛡️ Sanctions screening** section with five direct links: **🔎 Alert review**, **🎚️ Threshold tuning**, **📋 Lists loaded**, **📈 Results** and **ℹ️ How it works**. Each opens that tab of the screening app (`argus/screening/screening_app.py`: public UN, OFAC and UAPA lists against synthetic customers) in a new tab at http://127.0.0.1:8768. `ARGUS_Dashboard.bat` starts it next to the dashboard; if it is not running, the box shows **Start Sanctions screening** instead. No dashboard data is sent to it, and it never files, freezes or reports anything. See [the screening README](../screening/README.md).

## Scenario lab

The sidebar has **🧪 Open Scenario lab**, on every screen. It opens the Scenario lab (`argus/scenario_lab`, synthetic data only) in a new tab at http://127.0.0.1:8766. `ARGUS_Dashboard.bat` starts the lab server next to the dashboard; if the lab is not running, the sidebar shows **Start Scenario lab** instead. No dashboard data is sent to the lab.

## Review desk

Under the lab button the sidebar has five direct links: **🔎 Alert review**, **📉 Below-the-line testing**, **📝 STR drafter**, **🗂 Tuning memos** and **✅ QC sample**. Each opens that tab of the Review desk (`argus/scenario_lab/review_desk_app.py`, synthetic data only) in a new tab at http://127.0.0.1:8767. `ARGUS_Dashboard.bat` starts it next to the dashboard; if it is not running, the sidebar shows **Start Review desk** instead. No dashboard data is sent to it, and it never files anything.

## Power BI MI report

Under the Review desk links the sidebar has **📊 Open Power BI MI report**. On Windows it opens `argus/powerbi/ARGUS_MI.pbip` in Power BI Desktop (free), a four-page management report on synthetic data: overview KPIs, mule accounts, money trail and response time. The report reads only the synthetic CSV files in `argus/powerbi/data/`; no dashboard data is sent to it. See [POWERBI_GUIDE.md](../powerbi/POWERBI_GUIDE.md).

## Files

`app.py` (screen), `engine.py` (cleaning and scoring), `panels.py` (Dashboard tab panels), `charts.py`, `theme.py`, `qa.py` (demo-layout questions), `qa_ncrp.py` (the 115 NCRP questions), `pdf_report.py` (PDF downloads), `lab_link.py` (Scenario lab and Review desk sidebar entries), `powerbi_link.py` (Power BI MI report sidebar entry), `screening_link.py` (Sanctions screening box at the top of the sidebar), `dormant.py` (Woken from dormant column), `reference/` (India boundary, centroids and NCRP action wording), `tests/` (run `python -m pytest tests -q` from this folder).

Install with `pip install -r requirements.txt`.

The scoring uses the same signals, weights and fixed scales as `analysis/score_network.py` (phase3_v4: each signal on a fixed scale, so a score does not depend on the size of the file). A test compares the two on the synthetic seed data.
