# ARGUS Power BI MI report

A management report on ARGUS results, the kind a Head of Financial Crime Compliance reads each month: volume and trend, mule exposure, money recovered and how fast the bank acted. **Synthetic data only.** Every complaint, account and branch here is invented by the repo's own generator. Leads, never verdicts.

ARGUS finds the mule accounts. This report shows management what ARGUS found.

## What is in it

| Page | What it shows |
|---|---|
| 1 Overview | Six KPI cards (complaints, reported loss, latest month-on-month change, % of complaints that touched a hub account, money frozen as % of loss, actions within 60 minutes), complaints by month, by victim district and loss by fraud type. Month and fraud-type slicers. |
| 2 Mule accounts | Accounts scored, hubs flagged, high-risk accounts, average score; accounts by risk band; table of the top accounts by mule hub score (masked as Hub01, Acct0001). |
| 3 Money trail | Money frozen, frozen and cashed-out % of loss, where the money ended (held, cashed out, sent back), how deep the money went, money frozen by payment mode. |
| 4 Response time | Median API and manual response in minutes, % of actions within 60 minutes, API share, steps sent back with no action, trend by month. |

Click any bar or point and the other visuals on the page filter to it (cross-filtering).

## Open it on your laptop

1. **Install Power BI Desktop** (free) from the Microsoft Store: search "Power BI Desktop". One time only.
2. **Open the report**, either way:
   - In the ARGUS dashboard sidebar, press **📊 Open Power BI MI report**, or
   - double-click `argus\powerbi\Open_ARGUS_PowerBI.bat`.
3. Power BI Desktop opens `ARGUS_MI.pbip`. The visuals start empty because no data is stored in the file. Press **Refresh** on the Home ribbon. The four pages fill in a few seconds.
4. If Power BI asks how to treat the files' privacy level, choose **Organizational** or **Public** (they are local synthetic CSV files), then Refresh again.

If Power BI Desktop says it cannot open a .pbip file, it is an older version. Update it from the Microsoft Store, or turn on these three options under File > Options and settings > Options > Preview features, then restart: *Power BI Project (.pbip) save option*, *Store semantic model using TMDL format*, *Store reports using enhanced metadata format (PBIR)*.

## Check the numbers

With no filters, the cards should show these values (worked out separately in Python by `check_powerbi.py`, saved in `checks/expected_values.csv`):

| Card | Expected |
|---|---|
| Total complaints | 1,477 |
| Reported loss (Rs lakh) | 1,406.2 |
| Latest month MoM % | -5.0% |
| % complaints via hub | 33.9% |
| Money frozen % of loss | 46.1% |
| Actions within 60 min % | 50.8% |
| Accounts scored / Hub accounts flagged / High-risk accounts | 939 / 81 / 40 |
| Median API / manual response (min) | 20 / 352 |

If a card differs, tell Claude which one.

## Refresh or rebuild the data

- **Same data again:** press Refresh in Power BI.
- **New synthetic data:** in Anaconda Prompt, from `argus\powerbi`, run `python build_powerbi_data.py` (add `--seed 11` for a different set), then Refresh in Power BI.
- The build uses the same engine as the ARGUS dashboard (`dashboard/engine.py`), so the hub scores match the dashboard on the same file.
- It refuses any file that is not the generator's: every acknowledgement number must start with SYN and every IFSC with SYNB. A real NCRP export can never reach this report.

## How the model is built (for study)

A star schema of five tables, read from `data/`:

```
 Dates ──┐                       ┌── Accounts (masked, score, risk band)
          ├─> Complaints ──> TrailSteps <─┘
 Districts┘   (1 row per       (1 row per account per layer:
               complaint)        action, amount, response minutes)
```

All relationships are one-to-many and filter one way, so a slicer on month, district or fraud type filters complaints and their trail steps. Account scores cover the whole year, as in the dashboard.

The 28 measures are in the Data pane, in folders. They go from simple to time intelligence:

| Measure | Plain meaning |
|---|---|
| Total complaints | `COUNTROWS ( Complaints )` |
| Reported loss (Rs lakh) | `DIVIDE ( SUM ( Complaints[ReportedLoss] ), 100000 )` |
| % complaints via hub | complaints that touched a flagged hub, divided by all complaints (`CALCULATE` with a filter) |
| Money frozen % of loss | money put on hold where the trail ended, divided by the reported loss |
| Complaints last month | `CALCULATE ( [Total complaints], DATEADD ( Dates[Date], -1, MONTH ) )` |
| Complaints MoM % | this month against last month (`VAR` and `RETURN`) |
| Latest month MoM % | the latest month in the selection against the month before (`EOMONTH`, `DATESBETWEEN`) |
| Median API / manual response (min) | `MEDIAN` of response minutes for one route |
| Actions within 60 min % | actions taken within an hour, divided by actions with a time |

Every measure has its description in the model: hover over it in the Data pane.

## Files

| File | What it is |
|---|---|
| `ARGUS_MI.pbip` | Double-click to open the report |
| `ARGUS_MI.SemanticModel/` | The model as text (TMDL): tables, relationships, measures |
| `ARGUS_MI.Report/` | The four pages as text (PBIR JSON) |
| `data/` | The synthetic CSV extract (five tables and a build log) |
| `build_powerbi_data.py` | Makes the CSV extract from the generator |
| `check_powerbi.py` | Checks: synthetic guard, no real-looking numbers, keys join, model matches CSVs, matches the engine |
| `Open_ARGUS_PowerBI.bat` | Points the report at this folder and opens it |
| `tools/make_pbip.py` | Writes the Power BI project files (run it only if the model or pages change) |
| `tools/set_data_folder.py` | Sets the data folder path; `--reset` puts the placeholder back |

## Before a GitHub commit

Opening the report writes your laptop's folder path (which holds your Windows user name) into `ARGUS_MI.SemanticModel/definition/expressions.tmdl`. Before committing, run:

```
python tools\set_data_folder.py --reset
python check_powerbi.py
```

`check_powerbi.py` fails if a local path is still in the file, so it cannot reach the public repo by mistake. Power BI's local cache and settings files are ignored by git.

## What this report does not do

- It is not published to the Power BI service or the web. It runs on your laptop only.
- It does not read the ARGUS PostgreSQL database yet; it reads the CSV extract.
- It never reads an uploaded or real file.
