# FinCrime Analytics Portfolio

A portfolio of financial-crime analytics projects built on real-world AML/CFT and fraud-investigation experience, aimed at transaction-monitoring and financial-crime analytics roles in India, East Asia and Europe. It draws on India's RBI and PMLA framework and is aligned to the EU AMLR and AMLA framework.

**Author:** Surojit S Pal — CAMS, NISM Series XXIV, NISM-IFSCA-01 (AML and CFT in the IFSC), CAIIB, ECBA (IIBA). ~13 years in banking, including hands-on work in fraud risk management covering mule-account detection, cyber-enabled fraud response, and transaction-monitoring investigation under India's AML/CFT and PMLA framework.

> **Status note:** this portfolio is under active, disciplined build — see each project's own README for its honest current status. Nothing here is represented as production-deployed or regulator-certified; everything is framed, as stated throughout, as **investigative leads and analyst tooling, never criminal verdicts or production systems.**

---

## Start here

- **Read the story:** [Thirty victims, one account](https://www.linkedin.com/pulse/thirty-victims-one-account-what-building-mule-network-surojit-s-pal-lk0pc/), my LinkedIn article on why I designed ARGUS and what building it taught me.
- **Watch it:** [3-minute ARGUS demo video](https://youtu.be/HYs_BQLfdA4), one mule case from detection to sign-off, on fictional data.
- **See it:** [ARGUS screenshots](./argus#screenshots), all on synthetic data.
- **Run it yourself:** [how to run ARGUS on synthetic data](./argus#how-to-run-it-on-synthetic-data).
- **Who did what:** [division of labour](./docs/PORTFOLIO-OVERVIEW.md#division-of-labour) between my design and Claude's code.
- **Data rules:** [data governance](./docs/DATA-GOVERNANCE.md). No real customer or complaint data is in this repository.

---

## Lead project: ARGUS

[![ARGUS dashboard on synthetic demo data](argus/docs/images/01_dashboard.png)](./argus)

**[ARGUS](./argus)** links cyber-fraud complaints on shared accounts to surface probable mule hubs and explain why each one was flagged. It covers the full transaction-monitoring cycle on synthetic data: ingest an NCRP-style complaint file, reconstruct the money trail, score accounts with one explainable risk model, and review the results on a dashboard. The records shown are fictional. ARGUS uses no generative AI; its one machine-learning model is an explainable risk score (Phase 8).

**Status: built (Phases 1 to 11), on synthetic data.** [See the screenshots](./argus#screenshots)

## Add-ons to ARGUS

Each add-on extends ARGUS with one part of the work a bank's financial-crime team does around detection: testing, tuning, review and governance. The Command Center, Sanctions screening, the Scenario lab, the Review desk, the Power BI MI report, TM alerts and the LEA requests desk open in their own pane, started from the add-on strip along the top of the ARGUS dashboard. THEMIS and AEGIS run as separate apps beside it.

| Add-on | What it adds to ARGUS | Status |
|---|---|---|
| [Command Center](./argus/command_center) | A front page plus 8 theme screens on synthetic data, a dashboard tab drawn from the file loaded in ARGUS (India state map fixed on India), and a guided tour | Built |
| [Sanctions screening](./argus/screening) | Screens synthetic customers against the public UN, OFAC (SDN and non-SDN) and India UAPA lists: tunable fuzzy name matching, a threshold chart of false positives against missed hits, an alert review screen with reason codes (NA where a reason does not apply) and an "Escalate to" field, and a step-by-step SOP | Built |
| [LEA requests desk](./argus/lea_desk) | Turns fictional police and cyber cell request mails into a queue of freeze, lien, unmark lien and unfreeze actions, with maker-checker, conflict checks and SLA timers. Made-up mails and accounts only; nothing is sent | Built |
| [Scenario lab](./argus/scenario_lab) | Plants known mule typologies in synthetic data, tests detection scenarios against them, and keeps every threshold version with a fingerprint | Built |
| [Review desk](./argus/scenario_lab) | Alert review with reason codes, below-the-line testing, STR narrative drafting, a one-page tuning memo per threshold change, and a four-eyes QC sample of closed alerts | Built |
| [Power BI MI report](./argus/powerbi) | Management reporting on ARGUS results for a Head of FCC: complaint trend, mule exposure, money frozen and response-time KRIs, on a star-schema model with DAX measures, built from the same engine as the dashboard | Built |
| [THEMIS](./themis) | A full scenario tuning cycle: coverage gaps and overlaps, proposed changes tested on months the proposer never saw, a change register and a release gate | Built (phases 0 to 7) |
| [ATLAS](./themis/atlas) (inside THEMIS) | Data-quality check that runs before any tuning, so changes are never made on broken data | Built |
| [AEGIS](./aegis) | AI and model governance: inventory, EU AI Act and RBI FREE-AI classification, model card, monitoring tests and two-person sign-off for every change | Built |

All add-ons share one approval queue and audit log ([`agentcore/`](./agentcore)). Nothing is approved, filed or changed without a named owner and reviewer signing it off.

## How it was built

- **My part:** problem framing, typologies, detection logic, thresholds, test design, review of every result, and sign-off. These are the calls I defend in interviews.
- **Code:** written with Claude under my direction (see [Division of labour](./docs/PORTFOLIO-OVERVIEW.md#division-of-labour)).
- **Built with:** PostgreSQL and SQL, Python (pandas, NumPy, scikit-learn, NetworkX) and Streamlit.
- **Deliberately left out:** Neo4j, FastAPI, React, Docker, XGBoost, LightGBM, SHAP, R and cloud platforms, to stay honestly scoped to what is built and defensible, not to signal a production platform this isn't.

Reference frameworks drawn on throughout: FATF, Europol, FinCEN and EBA typology guidance; EU AMLR, DORA, EU AI Act, AMLA supervisory architecture.

## Data governance — read before touching any project folder

**No real customer, complaint, or transaction data is ever committed to this repository.** Every dataset in this portfolio is synthetic or fully de-identified. See [`docs/DATA-GOVERNANCE.md`](./docs/DATA-GOVERNANCE.md) for the full policy and the `.gitignore` guard that enforces it.

## Analytical language standards

Throughout this portfolio: confirmed fact, observed pattern, statistical association, and model inference are kept strictly separate. Outputs are framed as probability-tiered investigative leads, not verdicts. Honesty about limitations — including false positives and incomplete coverage — is treated as a deliverable in its own right, not a weakness to hide.

---

*This repository is updated as each project phase is built and defended. A phase is only marked complete here once it has been built, re-run by the author on a clean copy with its tests passing, and defended in writing against its own defence sheet. No phase has been independently validated.*
