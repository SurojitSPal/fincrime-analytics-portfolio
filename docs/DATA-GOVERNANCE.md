# Data Governance Policy

This policy applies to every project in this repository without exception.

## The rule

**No real customer, complaint, account, or transaction data — de-identified or otherwise — is ever committed to this repository.**

Everything in this repository is synthetic. If a real NCRP/CFCFRMS export or any other production banking file is ever opened with these tools, it is opened on a local machine only, under India's DPDP Act 2023 and the employer's information-security policy. It is never committed, never uploaded to any third-party AI tool and never leaves that machine.

## What goes in the public repo instead

- Every dataset published here is **synthetically generated** — built by purpose-written generators that reproduce the *statistical shape and typology patterns* of real financial-crime data without containing a single real account, complaint, or individual.
- The schema follows the **column layout** of the NCRP export format, and the rule thresholds are the author's own design calls. No real record, figure or value derived from one appears in code or documentation.
- Geographic references in any dashboard or map view are limited to **district-level names only**; no finer-grained location data is published.

## Enforcement

- A `.gitignore` guard (see repository root) has been in place from the first commit of every project folder, excluding common raw-data paths and file patterns by default.
- Before any commit touching a `data/` folder, the real-vs-synthetic status of every file must be verified.
- If a real-data file is ever found to have been committed in error, it must be purged from the full git history (not just deleted in a new commit) before the repository is next pushed.

## Why this matters for this portfolio specifically

This isn't just a legal/compliance formality — it's part of the portfolio's own argument: a financial-crime analytics practitioner who treats data governance as an afterthought has no credibility discussing AML/CFT controls. The same discipline applied to production transaction-monitoring data governs every file published here.
