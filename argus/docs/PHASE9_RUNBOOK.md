# Phase 9 · Dashboard restyle (browser-style tabs, top 10 hotspot state sketches)

Built 11 Dec 2026 against the public repo (main branch). Fictional demo data only. Not pushed.

## What changed (4 files, all in `argus/dashboard/`)
- `app.py`: the page is now browser-style tabs at the top, one full page each:
  1. **Dashboard**: data-quality chips, KPI tiles, top hubs (click a bar to open a hub), top states by loss, monthly trend, channels, money-flow Sankey, timing heatmap, pass-through speed, layers depth, Pareto, Benford. Far right column: **Top 10 mule hotspot states**, each state drawn on its own as an outline sketch, rank 1 at the top, rank 10 at the bottom, with district dots inside. The full India map is gone from this tab.
  2. **Ask ARGUS**: four question boxes (Places, Mule hubs, Money flow and timing, Data checks), each with its own dropdown and answer.
  3. **Hub map & details**: hub bubble map (click a bubble), the hub lead table (click a row) and the hub profile page, which now opens inside this tab with a "Back to hub map" button.
  4. **Layers**
  5. **About & limits**
- `charts.py`: new `hotspot_states`, `state_sketch_svg`, `hotspot_column_html` (the old `india_map` is kept but no longer used).
- `theme.py`: styling for the tab strip and the state sketch cards.
- `engine.py`: one fix so the Template download works on new pandas (`sheet_name=` keyword). Behaviour unchanged.

Sidebar: "Map colour shows" is now **Hotspot states ranked by** (default: hub-linked complaints, i.e. the victim's money reached a probable mule hub; can switch to complaints or loss). "District dots on map" is now **District dots in state sketches**.

## Copy to your PC
1. Unzip `argus_phase9.zip`. It holds `argus/dashboard/` with the 4 files.
2. Copy them over the same files in your local repo folder `fincrime-analytics-portfolio/argus/dashboard/` (replace).
3. Double-click `ARGUS_Dashboard.bat` (or `streamlit run app.py` from that folder), press **Demo**.
4. Check: 5 tabs at the top; on Dashboard the right column shows 10 state sketches; click a top-hub bar and it jumps to the Hub tab profile.
5. Push with GitHub Desktop when happy. Suggested commit message: `Dashboard: browser-style tabs and top 10 hotspot state sketches`.

## Tested here
- Existing tests: 16 passed, 2 skipped (`python -m pytest tests -q` in `dashboard/`).
- Streamlit app test on demo data: every tab renders with no error; all 4 question boxes answer; hub profile opens and Back works.
- Live screenshots of the running app could not be taken in the cloud copy (browser download is blocked there). `preview/` has a picture of the new hotspot column drawn from the same code and demo data.

## Limits
- Hotspot states are victim states. Mule accounts carry no location in this data.
- Each sketch is scaled to fit its card, so state sizes are not comparable between cards.
- Ask ARGUS answers are fixed calculations on the file; no AI service is called.
