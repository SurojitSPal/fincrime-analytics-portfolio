# ARGUS: mule-network intelligence from cyber-fraud complaints

**ARGUS stitches cyber-fraud complaints together on shared accounts to surface probable mule hubs, explain why each one was flagged, and show where the victims are.**

Built as my capstone for the IIT Kanpur Professional Certificate in Data Analytics and Generative AI. Every dataset in this repository is synthetic. Every output is an investigative lead, never a verdict.

> **How it was built:** the analytical design is mine. I designed the logic and directed Claude (Anthropic's AI assistant) to build it. Each phase was tested on synthetic data, and I reviewed the results before they went into this repository. See [Built with Claude](#built-with-claude).

![ARGUS dashboard on synthetic demo data](docs/images/01_dashboard.png)

*All screenshots show fictional, computer-generated records. They were taken before the Phase 9 to 11 restyle, so the tabs on screen now differ from these pictures.*

## The problem

In cyber-enabled fraud, a victim's money is moved through several layers of mule accounts, often within hours, before it is cashed out. Each complaint shows only one victim's trail. The same mule accounts, however, recur across many unrelated complaints. An account that receives money from thirty separate victims is not thirty coincidences; it is a hub.

Case-by-case handling cannot see that pattern. ARGUS links complaints on their shared accounts so the network becomes visible.

## My logic: the design choices

These are the AML and transaction-monitoring calls behind ARGUS. They are what I would defend in an interview.

1. **Trace layer by layer.** Every complaint is stored hop by hop (victim, layer 1 account, layer 2, and on to cash-out), so money can be followed through the chain rather than seen as one transfer.
2. **Hubs are found by fan-in, not by size.** A hub is an account that collects from many different senders across many different complaints, and passes money on quickly. Three signals: distinct senders (40%), distinct complaints (40%) and speed of pass-through (20%).
3. **Speed is measured inside one complaint.** Pass-through time pairs a credit with a debit in the same complaint, so a busy account is not falsely marked as "instant" by unrelated transactions.
4. **Every score gives its reasons.** No black box. Weights and thresholds are visible, and each flagged account shows which signals pushed it over.
5. **Thresholds belong to the user.** The hub score cut-off and the minimum complaint count are sliders, not hard-coded truths. Starting values (score 70, or 5 distinct complaints) are working calls, open to tuning.
6. **Shared devices are weaker evidence.** Accounts linked by the same device or IP are grouped as clusters, but only when the link repeats across complaints, and they are shown separately from hubs.
7. **Nothing unreviewed reaches a chart.** Data loads in batches, each batch gets a data-quality score, and only batches approved by a second person (maker-checker) enter a scoring run.
8. **Data quality problems are listed, never silently dropped.** Silent drops understate risk.
9. **Victim-side geography only.** The data holds no location for mule accounts, so the map shows where victims reported from, at district level, with small numbers suppressed.
10. **Leads, not verdicts.** A pattern match is a reason to investigate. Legitimate collection accounts can look like hubs, so human review is always required.

## What is built

All features below run on synthetic data in this repository.

| Phase | What it adds |
|---|---|
| 1 | PostgreSQL schema for complaints, accounts and hop-by-hop money trails. Synthetic generator with five mule typologies: fan-in hub, rapid pass-through, dormant reactivation, structuring and device/IP reuse. Seed dataset of 800 made-up complaints. |
| 2 | Repeatable batch ingestion that appends rather than replaces, with a data-quality score per batch and a hash-chained audit log. |
| 3 | Network scoring with NetworkX: fan-in, distinct complaints and pass-through speed combined into a mule-hub score, each signal on a fixed scale so a score does not depend on the size of the file; device/IP clusters. |
| 4 | Streamlit command centre: ranked hubs, account drill-down, what-if threshold sliders, Benford's Law first-digit check, and "Ask ARGUS", a question box limited to approved questions (no free-text SQL is ever run). |
| 5 | Governance: maker-checker batch approval with a data-quality gate, separate database roles, tamper-evident audit chain, run parameters stored with every run, and an investigator lead pack (HTML) whose hash is written to the audit log. |
| 6 | District view: victim-side district map with small-cell suppression and reconciliation checks, schematic flow-of-funds arrows, and a standalone click-and-upload dashboard (Excel or CSV in, charts out, nothing stored). |
| 7 | NCRP-format complaint loader that pseudonymises account numbers and UTRs before storage, plus an analysis page: fraud types by week, money trail by layer, hold response time, a mule watchlist with a reason for every score, and branch hotspots. Tested end to end on synthetic data in a test database, including batch approval and the audit chain. |
| 8 | AI risk score: one simple, explainable model (logistic regression, scikit-learn) gives each account not yet confirmed by the rules a score from 0 to 100 with the reasons behind it. Accounts at 60 or above, or linked by device, mobile or IP to 2 or more confirmed mules, go to an analyst checklist. Monthly retraining on analyst decisions, a drift check, and a champion/challenger test with a second person's approval before a new model replaces the old one. Works with the Phase 5 database roles. Tested on fictional data only; not yet checked on real data. |
| 9 | Dashboard restyle: browser-style tabs, and the top 10 mule hotspot states drawn as state sketches with district dots. |
| 10 | Executive layout: header filters, a KPI band and panels that filter each other when clicked. |
| 11 | NCRP-format files in the dashboard: rows linked layer to layer through "Money transfer TO", each victim counted as a separate sender, the disputed amount counted once per complaint. Ask ARGUS grows to 115 ready-made questions in 8 groups. Later fixes: mixed date formats read correctly, a PDF download beside each report download, and the dashboard served on this computer only. |

**The dashboard today** (`argus/dashboard`, opens at http://localhost:8765 on your own computer only) has an add-on strip along the top (Start or Open buttons for each add-on below) and seven tabs. Loading a file shows a progress bar with the current step, percent done and time remaining, then a one-line summary (rows loaded, checks passed or data warnings); reloading the same file is instant.

- **Command Center:** the Command Center's dashboard view, filled from the loaded file.
- **Dashboard:** filters for victim state, sub category, modus operandi and complaint date; KPI band; layer bars; five donuts; sub-category table; top hubs; monthly trend; weekday and hour heatmap; top 10 hotspot states on the right.
- **Ask ARGUS:** ready-made questions in boxes (115 for an NCRP-format file, 15 for the demo layout). Each is answered by a fixed calculation on the loaded file; a missing column is named, never guessed. No AI service is called.
- **Hub map & details:** hub bubble map, hub lead table and each hub's profile (who sent money in, where it went, every transfer), with CSV and PDF downloads.
- **Money flow & checks:** flow-of-funds chart, top states, pass-through speed, transfers per complaint, Pareto and a Benford first-digit check.
- **Layers:** how far the money travels from the victim, layer by layer.
- **About & limits:** what the dashboard is and is not.

The add-on strip opens:

- **🛰️ Command Center** (`argus/command_center`): a front page and 8 theme screens on synthetic data, a dashboard tab built from the loaded file, and a guided tour.
- **🛡️ Sanctions screening** (`argus/screening`): synthetic customers screened against the public UN, OFAC and India UAPA lists, with tunable fuzzy matching, a threshold trade-off chart and an alert review screen (reason codes with NA where one does not apply, and an "Escalate to" field). See [the screening README](./screening/README.md) and [SOP](./screening/docs/SCREENING_SOP.md).
- **Power BI MI report** (`argus/powerbi`), a four-page management view of the same results on synthetic data: complaint trend, mule exposure, money frozen and response-time KRIs. See [POWERBI_GUIDE.md](./powerbi/POWERBI_GUIDE.md).
- **🚔 LEA requests desk** (`argus/lea_desk`): fictional police and cyber cell mails turned into a maker-checker queue of freeze, lien, unmark lien and unfreeze actions, with conflict checks. Made-up mails and accounts at a made-up "Demo Bank"; nothing is sent. See [the desk README](./lea_desk/README.md).
- The Scenario lab, Review desk and TM alerts.


## Screenshots

**Investigator view: ranked leads, with account IDs masked**

![Investigator view](docs/images/02_investigator_view.png)

**Hub profile: why one account was flagged**

![Hub profile](docs/images/04_hub_profile.png)

**Money flow: victim state to hub to channel**

![Money flow](docs/images/03_money_flow.png)

**Hub map & details: hubs by money received, what drove the score, and hub tiers (Tier 3 = flagged, lower score)**

![Hub tiers](docs/images/05_hub_tiers.png)

## Architecture and tech stack

```
 Synthetic generator ──> Batch loader ──> PostgreSQL ──> Network scorer ──> Streamlit app
  (Python)              (DQ score,       (persistent,    (NetworkX,         (dashboards, map,
                         audit chain)     accumulating)   Pandas, NumPy)     Ask ARGUS, lead pack)
                                │
                     Maker-checker approval gates every scoring run
                                │
                     Phase 8: AI risk score (scikit-learn) ──> analyst queue in Excel
```

- **Data:** PostgreSQL (persistent, accumulates across batches)
- **Analysis:** Python, Pandas, NumPy, NetworkX
- **AI risk score (Phase 8):** scikit-learn logistic regression, with reasons from its weights. No generative AI or language model anywhere in ARGUS.
- **Interface:** Streamlit, Plotly
- **Reporting:** Jinja2 HTML lead pack; CSV and PDF downloads in the dashboard (PDFs built with matplotlib, in memory)
- **Management information:** Power BI Desktop report (`argus/powerbi`): star-schema model with DAX measures and four MI pages, saved as text (PBIP, TMDL, PBIR) so every change shows in git
- **Sanctions screening:** pure-Python fuzzy matching (Jaro-Winkler word match, edit-distance backstop, sound-key blocking) on the public UN, OFAC and UAPA lists, in its own Streamlit app (`argus/screening`)
- **Tests:** pytest and self-check scripts

## How to run it on synthetic data

**Quick look (no database):** the standalone dashboard.

```
cd argus/dashboard
pip install -r requirements.txt
streamlit run app.py
```

Press **Demo** to load fictional records, or download the **Template** to see the expected file layout. On Windows with Anaconda you can double-click `ARGUS_Dashboard.bat` instead.

**Full governed pipeline (PostgreSQL):** follow [`docs/PHASE5_RUNBOOK.md`](docs/PHASE5_RUNBOOK.md) to set up the database, roles and approval step, then [`docs/PHASE6_RUNBOOK.md`](docs/PHASE6_RUNBOOK.md) for the district view. To load an NCRP-format complaint dump, see the [NCRP loader note](docs/NCRP_LOADER_NOTE.md). For the AI risk score, follow [`docs/PHASE8_RUNBOOK.md`](docs/PHASE8_RUNBOOK.md) (needs scikit-learn). Tests:

```
cd argus
python -m pytest tests -q
```

## Data and privacy

- **No real data is in this repository.** No real complaint, account, transaction or customer record has been committed, and none is derived from one. The generator reproduces the shape of the problem, not any real records.
- Credentials live only in local `.env` files, which are never committed.
- Geography stops at district names; no finer location is stored.
- Account IDs are masked as Hub01, Hub02 on screen by default.
- The dashboard runs on your own computer only (127.0.0.1). An uploaded file is not saved or sent anywhere, and PDF reports are built in memory.
- The AI risk score stores account numbers, devices, mobile numbers and IPs as fingerprints only.
- See [`../docs/DATA-GOVERNANCE.md`](../docs/DATA-GOVERNANCE.md) for the full policy.

## Built with Claude

I am an AML practitioner, not a software developer. I designed ARGUS: the problem framing, the typologies, the scoring signals and weights, the thresholds, the governance controls and the honest limits. I designed the logic and directed Claude, Anthropic's AI assistant, to build it. Each phase was tested on synthetic data with its own self-checks and tests, and I reviewed the results and sent back what needed changing before it went into this repository.

What I can explain unaided: why each signal and weight was chosen, why scores are leads and not verdicts, how the audit chain and maker-checker work, how the AI risk score reaches a score and why an analyst still decides, and what ARGUS cannot tell you.

## What ARGUS does not do

- It does not pull live data from any portal; it analyses what an analyst loads.
- It does not prove an account is a mule or identify who controls it.
- It has no full KYC or counterparty data. The Phase 8 risk score can read a limited account profile file (opening date, contact changes, dormancy, device, mobile, IP).
- The AI risk score is an early warning for an analyst, never a decision on its own.
- It is a portfolio and analyst tool, not a production system.

## Roadmap

1. Network growth over time, once more than one batch is loaded.
2. Check the AI risk score and its link rule on real data inside an approved environment before relying on its catch rates.

Done since this roadmap was first written: the [3-minute demo video](https://youtu.be/HYs_BQLfdA4) on synthetic data, and the
[hub list back-test](docs/HUB_BACKTEST.md) against the generator's planted hubs, with false positives and misses listed
(synthetic data only; `analysis/backtest_hub_list.py` makes it again).

---

*Author: Surojit S Pal, CAMS. Part of the [FinCrime Analytics Portfolio](../README.md). MIT licence.*
