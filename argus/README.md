# ARGUS: mule-network intelligence from cyber-fraud complaints

**ARGUS stitches cyber-fraud complaints together on shared accounts to surface probable mule hubs, explain why each one was flagged, and show where the victims are.**

Built as my capstone for the IIT Kanpur Professional Certificate in Data Analytics and Generative AI. Every dataset in this repository is synthetic. Every output is an investigative lead, never a verdict.

> **How it was built:** the analytical design is mine. The code was written with Claude (Anthropic's AI assistant) to my specification, then run, tested and reviewed by me phase by phase. See [Built with Claude](#built-with-claude).

![ARGUS dashboard on synthetic demo data](docs/images/01_dashboard.png)

*All screenshots show fictional, computer-generated records.*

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
| 3 | Network scoring with NetworkX: fan-in, distinct complaints and pass-through speed combined into a mule-hub score; device/IP clusters. |
| 4 | Streamlit command centre: ranked hubs, account drill-down, what-if threshold sliders, Benford's Law first-digit check, and "Ask ARGUS", a question box limited to approved questions (no free-text SQL is ever run). |
| 5 | Governance: maker-checker batch approval with a data-quality gate, separate database roles, tamper-evident audit chain, run parameters stored with every run, and an investigator lead pack (HTML) whose hash is written to the audit log. |
| 6 | District view: victim-side district map with small-cell suppression and reconciliation checks, schematic flow-of-funds arrows, and a standalone click-and-upload dashboard (Excel or CSV in, charts out, nothing stored). |
| 7 | NCRP-format complaint loader that pseudonymises account numbers and UTRs before storage, plus an analysis page: fraud types by week, money trail by layer, hold response time, a mule watchlist with a reason for every score, and branch hotspots. Tested end to end on synthetic data in a test database, including batch approval and the audit chain. |


## Screenshots

**Investigator view: ranked leads, with account IDs masked**

![Investigator view](docs/images/02_investigator_view.png)

**Hub profile: why one account was flagged**

![Hub profile](docs/images/04_hub_profile.png)

**Money flow: victim state to hub to channel**

![Money flow](docs/images/03_money_flow.png)

## Architecture and tech stack

```
 Synthetic generator ──> Batch loader ──> PostgreSQL ──> Network scorer ──> Streamlit app
  (Python)              (DQ score,       (persistent,    (NetworkX,         (dashboards, map,
                         audit chain)     accumulating)   Pandas, NumPy)     Ask ARGUS, lead pack)
                                │
                     Maker-checker approval gates every scoring run
```

- **Data:** PostgreSQL (persistent, accumulates across batches)
- **Analysis:** Python, Pandas, NumPy, NetworkX
- **Interface:** Streamlit, Plotly
- **Reporting:** Jinja2 HTML lead pack
- **Tests:** pytest and self-check scripts

## How to run it on synthetic data

**Quick look (no database):** the standalone dashboard.

```
cd argus/dashboard
pip install -r requirements.txt
streamlit run app.py
```

Press **Demo** to load fictional records, or download the **Template** to see the expected file layout. On Windows with Anaconda you can double-click `ARGUS_Dashboard.bat` instead.

**Full governed pipeline (PostgreSQL):** follow [`docs/PHASE5_RUNBOOK.md`](docs/PHASE5_RUNBOOK.md) to set up the database, roles and approval step, then [`docs/PHASE6_RUNBOOK.md`](docs/PHASE6_RUNBOOK.md) for the district view. To load an NCRP-format complaint dump, see the [NCRP loader note](docs/NCRP_LOADER_NOTE.md). Tests:

```
cd argus
python -m pytest tests -q
```

## Data and privacy

- **No real data is in this repository.** No real complaint, account, transaction or customer record has been committed, and none is derived from one. The generator reproduces the shape of the problem, not any real records.
- Credentials live only in local `.env` files, which are never committed.
- Geography stops at district names; no finer location is stored.
- Account IDs are masked as Hub01, Hub02 on screen by default.
- See [`../docs/DATA-GOVERNANCE.md`](../docs/DATA-GOVERNANCE.md) for the full policy.

## Built with Claude

I am an AML practitioner, not a software developer. I designed ARGUS: the problem framing, the typologies, the scoring signals and weights, the thresholds, the governance controls and the honest limits. I asked Claude, Anthropic's AI assistant, to write the code to that design. I then ran every phase myself, tested it, sent back what broke, and reviewed the result before it went into this repository.

What I can explain unaided: why each signal and weight was chosen, why scores are leads and not verdicts, how the audit chain and maker-checker work, and what ARGUS cannot tell you.

## What ARGUS does not do

- It does not pull live data from any portal; it analyses what an analyst loads.
- It does not prove an account is a mule or identify who controls it.
- It has no KYC, device or counterparty data beyond what the complaint file holds.
- It is a portfolio and analyst tool, not a production system.

## Roadmap

1. Back-test the hub list against labelled synthetic cases and report false positives.
2. Network growth over time, once more than one batch is loaded.
3. A short demo video on synthetic data.

---

*Author: Surojit S Pal, CAMS. Part of the [FinCrime Analytics Portfolio](../README.md). MIT licence.*
