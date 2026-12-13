# FinCrime Analytics Portfolio

A portfolio of financial-crime analytics projects built on real-world AML/CFT and fraud-investigation experience, aimed at transaction-monitoring and financial-crime analytics roles in Europe, aligned to the EU AMLR and AMLA framework.

**Author:** Surojit S Pal — CAMS, NISM Series XXIV, CAIIB, ECBA (IIBA), IFSCA Certified Business Analyst. ~13 years in banking, including hands-on work in fraud risk management covering mule-account detection, cyber-enabled fraud response, and transaction-monitoring investigation under India's AML/CFT and PMLA framework.

> **Status note:** this portfolio is under active, disciplined build — see each project's own README for its honest current status. Nothing here is represented as production-deployed or regulator-certified; everything is framed, as stated throughout, as **investigative leads and analyst tooling, never criminal verdicts or production systems.**

---

## Start here: ARGUS

[![ARGUS dashboard on synthetic demo data](argus/docs/images/01_dashboard.png)](./argus)

**[ARGUS](./argus)** links cyber-fraud complaints on shared accounts to surface probable mule hubs and explain why each one was flagged. The records shown are fictional. ARGUS uses no generative AI; its one machine-learning model is an explainable risk score (Phase 8).

## Why this portfolio exists

Built as the hands-on capstone work for the IIT Kanpur Professional Certificate in Data Analytics and Generative AI, and extended into a standing body of work aimed at European financial-crime roles (transaction monitoring, fraud analytics, financial-crime data science) at institutions such as banks, payment firms, and fintechs operating under EU AMLR, DORA, and the EU AI Act.

Indian banking fraud-ops experience — NCRP/I4C complaint handling, mule-network detection on production transaction-monitoring platforms, cyber-fraud response — is treated here as a differentiating asset, not a gap: the typologies, investigative discipline, and regulatory literacy transfer directly to the European AML/CFT context.

## Portfolio structure

Each project follows a mythological naming convention and is built end-to-end — problem framing, data, method, EU regulatory alignment, and deliverables — using one locked toolset, so the portfolio reads as one coherent body of work rather than disconnected exercises.

| Project | Focus | Status |
|---|---|---|
| [`argus/`](./argus) | Cyber-fraud network intelligence — mule-network reconstruction from complaint data, graph analytics, syndicate detection | **Built (Phases 1 to 11), on synthetic data.** [See the screenshots](./argus#screenshots) |
| [`themis/`](./themis) | Transaction-monitoring threshold effectiveness and tuning — calibration evidence, coverage/gap analysis, interactive tuning console | Built: phases 0 to 7 (ATLAS data-quality check, rule engine, tuning agents, change register, release gate), runs in no-model mode; Blueprint v2.0 in repo |
| [`typhon/`](./typhon) | Hybrid rules + ML + GenAI alert triage and SAR-drafting framework | Spec locked (5,000-row / 98-account synthetic dataset, PostgreSQL schema); generator code to be (re)built |
| [`nemesis/`](./nemesis) | Adversarial robustness red-teaming of TYPHON's detection logic | Unit 1 spec locked (four-tab workbook); workbook to be (re)built |

See [`docs/PORTFOLIO-OVERVIEW.md`](./docs/PORTFOLIO-OVERVIEW.md) for the full narrative, toolset rationale, and the division of labour behind how this portfolio is built.

## Locked toolset

Excel · PostgreSQL / SQL (T-SQL where project-specific) · Python (Pandas, NumPy, scikit-learn, NetworkX) · Tableau · Power BI · Streamlit (declared interaction layer) · GenAI integration

Deliberately **excluded**: Neo4j, FastAPI, React, Docker, XGBoost, LightGBM, SHAP, HDBSCAN, ARIMA/Prophet, R, Azure — kept out to stay honestly scoped to what is built and defensible, not to signal a production platform this isn't.

Reference frameworks drawn on throughout: FATF, Europol, FinCEN, EBA, Chainalysis, Elliptic, TRM Labs typology taxonomies; EU AMLR, DORA, EU AI Act, AMLA supervisory architecture.

## Data governance — read before touching any project folder

**No real customer, complaint, or transaction data is ever committed to this repository.** Every dataset in this portfolio is synthetic or fully de-identified. See [`docs/DATA-GOVERNANCE.md`](./docs/DATA-GOVERNANCE.md) for the full policy and the `.gitignore` guard that enforces it.

## Analytical language standards

Throughout this portfolio: confirmed fact, observed pattern, statistical association, and model inference are kept strictly separate. Outputs are framed as probability-tiered investigative leads, not verdicts. Honesty about limitations — including false positives and incomplete coverage — is treated as a deliverable in its own right, not a weakness to hide.

## THEMIS: agentic transaction-monitoring scenario tuning

THEMIS answers one question a TM team faces every year: are our scenarios tuned to catch what they are meant to catch, and how would we change them safely? One tuning cycle finds coverage gaps and overlaps, scores every scenario, proposes changes on the tuning months, tests them on months the proposer never saw, writes the change memo and puts every change in front of named approvers. Only an approved change reaches the rulebook, and it can be rolled back in one step. Synthetic data only.

Details, results and run steps: [`themis/README.md`](./themis/README.md).

## AEGIS: agentic AI governance for financial-crime models

Designed by Surojit S Pal; code written by Claude to his specification. Fictional data only.

Five agents (inventory, classification, model card, monitoring, change), one fixed code supervisor and one human approval queue. Built on the shared [`agentcore/`](./agentcore) layer, which THEMIS and ATLAS also use. Details: [`aegis/README.md`](./aegis/README.md).

---

*This repository is updated as each project phase is built and defended. A phase is only marked complete here once it has been built, independently re-run, and defended against its own defence sheet.*
