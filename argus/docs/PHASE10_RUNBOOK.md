# Phase 10 · Executive dashboard restyle (reference: HR analytics dashboard)

Built 11 Dec 2026 on top of Phase 9. Fictional demo data only. Not pushed. Read `DASHBOARD_GUIDE.md` for fields, data quality, KPI formulas, chart-to-column map and how the pieces fit.

## What changed (5 files in `argus/dashboard/`)
- `app.py`: header panel with the title and the global filters (victim state, payment channel, reported date range) above the tabs. The state and date filters moved out of the sidebar. New Dashboard tab: KPI band, then panels (channel donut, loss-band bars, state × channel table, top hubs, donut row by trail length, monthly trend, weekday × hour heatmap); the Phase 9 top 10 hotspot state sketches stay on the far right. Click-to-filter on loss bands, months and table rows, with a Clear clicks button. New tab **Money flow & checks** holds the Sankey, top states by loss, pass-through speed, trail depth, Pareto and Benford (moved off the Dashboard to keep it clean). Tabs are now 6.
- `panels.py` (new): the Dashboard tab's calculations and charts.
- `theme.py`: navy panels, gold titles, KPI band style.
- `charts.py`, `engine.py`: as Phase 9 (state sketches; Template download fix).

## Copy to your PC
1. Unzip `argus_phase10.zip`. Copy `argus/dashboard/*.py` over your local `fincrime-analytics-portfolio/argus/dashboard/` (panels.py is new; the rest replace). If you skipped Phase 9, this zip includes its changes too.
2. Copy `DASHBOARD_GUIDE.md` to `argus/docs/` if you want it in the repo.
3. Double-click `ARGUS_Dashboard.bat`, press **Demo**.
4. Check: header with 3 filters; 6 KPIs (demo with no filters: 800 complaints, ₹ 1,180.8 lakh, 365 hub-linked, 47.2%, 25 hubs, 1,744 receiving accounts); click a loss-band bar and the numbers change; Clear clicks resets them.
5. Push with GitHub Desktop. Suggested commit message: `Dashboard: executive panel layout, header filters and cross-filtering`.

## Tested here
- Existing tests: 16 passed, 2 skipped.
- Streamlit app tests on demo data: all 6 tabs render; header filters and each cross-filter change the KPIs (e.g. Tamil Nadu 115 complaints; Tamil Nadu + CARD 39; Q1 2026 186); Clear clicks resets; hub profile opens and Back works; all 4 question boxes answer.
- Not seen in a real browser: no browser can be installed in the cloud workspace, so no screenshots. The panel CSS targets Streamlit's bordered containers; if a panel looks unstyled on your PC, send a screenshot and I'll adjust.
