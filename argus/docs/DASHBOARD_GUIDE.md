# ARGUS Dashboard · Phase 10 build guide

How the Dashboard tab was rebuilt in the style of the reference HR dashboard (navy panels, gold titles, one KPI band, panelled charts, a formatted table), using only the fields in the ARGUS data. Every figure below comes from the fictional demo files `argus/data/complaint_hops.csv` and `argus/data/complaints.csv`. No bank data, names or figures.

## 1. Dataset and fields

The dashboard reads one file (Excel or CSV) with a transfers sheet and an optional complaints sheet. The demo uses two CSVs.

**complaint_hops.csv** (3,004 rows, one row per money transfer)

| Column | Type | Role | Used for |
|---|---|---|---|
| hop_id | number | ID | not used |
| complaint_id | text | dimension (key) | joins transfers to complaints |
| hop_sequence | number 1-8 | dimension | layer of the transfer |
| from_account_id | text | dimension | sender (hub score, pass-through) |
| to_account_id | text | dimension | receiver (mule account) |
| amount | number (₹) | measure | money moved |
| channel | text (UPI, IMPS, NEFT, CARD, CASH) | dimension | channel donut, state × channel table, filter |
| txn_timestamp | date-time | dimension | weekday × hour heatmap, pass-through speed |
| device_fingerprint | text | dimension | not used on the dashboard |
| ip_address_hash | text | dimension | not used on the dashboard |
| batch_id | text | ID | not used |

**complaints.csv** (800 rows, one row per complaint)

| Column | Type | Role | Used for |
|---|---|---|---|
| complaint_id | text | dimension (key) | join |
| reported_date | date | dimension | date filter, monthly trend |
| victim_state | text (16 states) | dimension | state filter, table rows, hotspot sketches |
| victim_district | text (20 districts) | dimension | district dots in the sketches |
| total_amount_lost | number (₹) | measure | reported loss, loss bands |
| batch_id | text | ID | not used |

Dimensions: complaint, state, district, channel, layer, sender, receiver, date and time.
Measures: amount, total_amount_lost, and counts of complaints, transfers and accounts.

## 2. Data quality (demo files)

- No missing values in complaint_id, amount, channel, txn_timestamp, victim_state, victim_district, total_amount_lost or reported_date.
- from_account_id is blank in 856 rows: all 800 first-layer rows (the sender is the victim, so this is expected) plus 56 rows at layers 2 and 3 (a real gap).
- device_fingerprint is blank in 2,892 of 3,004 rows (96%), so it is left off the dashboard.
- ip_address_hash is different on every row, so it cannot link accounts.
- Only 20 districts across 16 states (1 to 3 per state), so the district dots are sparse.
- Complaints run Oct 2025 to Sep 2026; transfers run to 5 Oct 2026.
- All amounts are positive (smallest ₹6.15). Channel values are lower case in the file and shown in capitals.
- The app's own checks appear as chips under the KPI band (rows used, state, time and channel known, data quality score).

## 3. Calculated fields

| Field | Formula | Where |
|---|---|---|
| loss | total_amount_lost; if blank, the amount of the complaint's first transfer | engine.prepare |
| probable hub | hub score ≥ 70 or 5+ complaints touch the account (sidebar can change both) | engine.apply_hub_rule |
| hub score | 0.4 × fan-in + 0.4 × complaints + 0.2 × speed, each scaled 0-100 | engine.score_accounts |
| hub_linked | 1 if any transfer of the complaint is to or from a probable hub | engine.build_view |
| transfers per complaint | count of transfer rows for the complaint | panels.depth_groups |
| loss band | floor(loss ÷ band width) × band width | panels.loss_bands |
| month | reported date rounded down to the month | engine.build_view |

## 4. KPIs (top band, all follow the filters)

| KPI | Formula | Sub-line |
|---|---|---|
| Complaints | distinct complaint_id after filters | % of all complaints in the file |
| Reported loss | sum of loss | average per complaint |
| Hub-linked complaints | count where hub_linked = 1 | % of complaints |
| Loss tied to hubs | sum of loss where hub_linked = 1 ÷ sum of loss × 100 | |
| Hubs in play | probable hubs touched by the filtered complaints | out of all probable hubs in the file |
| Receiving accounts | distinct to_account_id in the filtered transfers | transfers per complaint (average) |

Demo, no filters: 800 complaints, ₹ 1,180.8 lakh, 365 hub-linked, 47.2%, 25 hubs, 1,744 receiving accounts.

## 5. Panels: chart to column map

| Panel (reference equivalent) | Chart | Columns |
|---|---|---|
| Channel-wise money moved (Department-wise attrition) | donut | channel, sum of amount |
| No. of complaints by loss band (Employees by age group) | vertical bars, band width control | total_amount_lost, complaint_id |
| Victim state × payment channel (Job satisfaction table) | table, blue shading by value, grand total row | victim_state, channel, complaint_id |
| Top 10 probable mule hubs by money received (Education field-wise attrition) | horizontal bars | to_account_id, amount, hub rule |
| Hub-linked rate by trail length (Attrition by gender for age groups) | row of donuts | transfers per complaint, hub_linked |
| Monthly trend | bars plus line | reported_date, complaint_id, loss |
| When does the money move? | heatmap | txn_timestamp (weekday, hour) |
| Top 10 mule hotspot states (right column, Phase 9) | state outline sketches | victim_state, victim_district, hub_linked |

The table cell counts complaints with at least one transfer on that channel. One complaint can use several channels, so a row's cells can add up to more than its Complaints column.

## 6. Interactions

- **Header filters** (all tabs): victim state, payment channel (a complaint stays if any of its transfers used the channel), reported date range.
- **Cross-filter clicks** (Dashboard tab): click a loss-band bar, a month bar or a row of the state × channel table. Every KPI and panel on every tab recalculates. The active clicks show as chips under the header; Clear clicks removes them.
- **Drill-down**: click a hub bar and the Hub map & details tab opens that hub's profile.
- **Sidebar**: file loading, money unit, real IDs on or off, hub rule cut-offs, hotspot ranking measure, district dots, screen fit.

## 7. How the Streamlit dashboard is put together

Tableau builds worksheets and drops them on a dashboard. In Streamlit:

1. **Worksheets** are functions in `dashboard/panels.py`. Each takes the filtered data and returns one chart or table (for example `channel_donut`, `loss_band_bars`, `state_channel_table`).
2. **Data source and calculated fields** live in `dashboard/engine.py` (`prepare`, `score_accounts`, `apply_hub_rule`, `build_view`).
3. **Filters** sit in the header of `dashboard/app.py`. They produce the list of complaint IDs, and `engine.build_view` recalculates everything for that list.
4. **Layout**: `st.columns` gives the grid; each panel is wrapped in `st.container(border=True)`, which `theme.py` styles as a navy panel.
5. **Actions**: `st.plotly_chart(..., on_select="rerun")` and `st.dataframe(..., on_select="rerun")` return the clicked point or row; the app stores it in `st.session_state["xf"]` and reruns.
6. **Look**: colours and panel CSS are in `dashboard/theme.py`; gold titles and donut colours are at the top of `panels.py`.

## 8. Limits

- Fictional demo data only. Hotspot states are victim states; mule accounts carry no location in this data.
- Leads, never verdicts. Nothing is stored or approved by this dashboard.
- Pie and donut slices and heatmap cells are not clickable for filtering (Streamlit only passes clicks from bars, points and table rows); use the header filters for channel.
