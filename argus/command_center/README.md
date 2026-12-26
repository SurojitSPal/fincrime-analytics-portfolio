# ARGUS add-on: Command Center (front page)

One dark "command center" front page for Argus, plus one screen per theme. Every tile has a link that opens the
Argus add-on behind it in a new tab. **All figures are synthetic** (made up by `cc_data.py` and `cc_extra.py` with a
fixed seed). It reads no uploaded or real file, holds no bank, customer, NCRP or vendor data, and sends nothing to
any add-on. Scores are leads for a person to review, never verdicts.

Opens at http://127.0.0.1:8773 with `ARGUS_Command_Center.bat`, or first thing when you start `ARGUS_Dashboard.bat`
once `install\Link_Dashboard.bat` has been run.

## Inside the ARGUS dashboard

After `install\Link_Dashboard.bat`, the dashboard's first page tab is **🛰️ Command Center**, drawn by `cc_file.py`
from the file loaded there (dashboard filters applied, IDs masked unless "Show real account IDs" is on). One complaint =
one alert; score = highest hub score among the accounts that received its money; High = money reached a hub.
The theme screens stay in this app on synthetic data.

## Guided tour

`cc_tour.py`: starts once by itself (remembered in `state/tour_seen.txt`, ignored by git), and from **Take the tour**.
It spotlights each part by its Streamlit key class and needs no outside script, so it works offline.

## Screens (left menu)

| Screen | What it shows | Opens |
|---|---|---|
| Command Center | 5 KPI tiles with trend lines, India risk heatmap (alerts, high-risk or amount), alerts by risk, alerts over time, top typologies, recent alerts with search, live transaction feed, AI risk card with the reasons behind the score, customer risk, risk score trend, compliance bars, watchlist hits | every add-on below |
| Transaction monitoring | transactions monitored, alerts, escalations, false positive rate, SLA; alerts by scenario, ageing of open alerts, investigation time, scenario effectiveness table | TM alerts, Scenario lab, THEMIS |
| Cyber fraud and mules | reported loss, money on hold, mule accounts, complaints; fraud by channel, fraud types, district hotspot map, mule network map, 12-month trend | Argus dashboard, ARGUS Agent |
| Sanctions screening | coverage, alerts, true matches, false positive rate; alerts by list (UN, OFAC SDN, OFAC non-SDN, UAPA), how alerts matched, list update status, ageing, trend | Sanctions screening |
| KYC and customer risk | customer risk mix, EDD status, high-risk share by segment, periodic reviews falling due | Sanctions screening customers |
| Investigations and cases | open and overdue cases, TAT, STR drafts, second-person check; ageing, priority, workflow stages, how cases ended, weekly trend | Review desk, AEGIS |
| Geographic risk | state heatmap with inter-state money corridors, top states by score, alerts by region | Argus dashboard |
| Control testing | controls tested and passed, findings; effectiveness heatmap by area and quarter, findings trend, top issues | AEGIS, THEMIS |
| AI risk score | AUC, precision, recall, F1 measured on a labelled synthetic set; ROC curve, score spread, precision and recall at each threshold, what drives the score | Argus dashboard, THEMIS |

## Design choices

1. **India map, not a world map.** Argus studies domestic NCRP-style complaints and mule layering inside India, so a
   world map would show one dot. Every district is coloured by its state's figure, so it reads as a state heatmap;
   the mule screen colours each district on its own.
2. **Explainable score card, not a chatbot.** The AI card shows each reason and its points, adding up to the score.
3. **Add-ons stay in their own panes.** The Command Center only links to them (your rule: add-ons in a separate pane
   with a direct link from the main dashboard). The left menu shows which add-ons are running and can start them.
4. **Portable.** Every path is worked out from the folder itself; nothing names a laptop, user or drive.
5. **One screen code, two outputs.** Screens draw through `ui.py`, so `tools/build_preview.py` can save a static
   HTML picture of every screen from the same code (used for previews and checks).

## Files

`cc_app.py` app and left menu · `cc_views.py` the screens · `cc_data.py`, `cc_extra.py` synthetic data ·
`cc_charts.py` Plotly charts · `cc_theme.py` colours and the glass look · `addons.py` add-on list and ports ·
`ui.py` live/preview drawing layer · `cc_file.py` the page inside the dashboard · `cc_tour.py` guided tour · `geo/` map outlines (DataMeet, CC BY 2.5 IN) · `install/` link, unlink, tests ·
`tests/` checks · `.streamlit/config.toml` dark theme.

Ports in use across Argus: 8760 Hub, 8765 dashboard, 8766 Scenario lab, 8767 Review desk, 8768 screening,
8769 ARGUS Agent, 8770 THEMIS, 8771 AEGIS, 8772 TM alerts, **8773 Command Center**.
