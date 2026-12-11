# ARGUS · How to make the dashboard more intelligent

A ranked proposal, limited to what the 19 NCRP fields can really support. It also flags the parts of the 8-page, 88-tile design that the data cannot back. Written 11 Dec 2026, after Phase 11.

## The short answer

The dashboard becomes more intelligent by answering four investigator questions well, not by adding tiles: **where did the money go, where was it stopped, which accounts keep coming back, and what changed this month.** Phase 11 gives the base (the rebuilt money trail and correct hub figures). The next steps, best first:

| Rank | Add | What it tells an investigator | Fields it uses | Effort |
|---|---|---|---|---|
| 1 | **Recovery funnel by layer** | At each layer, how much was held, moved on, cashed out or sent back. Shows exactly where money escapes. | Layers, Action, Transaction Amount, Money transfer TO Amount | Small |
| 2 | **Repeat-account watchlist** | Accounts seen in 2+ complaints, with first and last seen dates, states, modus and "new this month". An early warning list. | Account Number, Money transfer TO Account, dates, State, modus | Small |
| 3 | **Network page: clusters and connector accounts** | Groups of complaints joined by shared accounts or UTRs, and the few accounts that hold each group together. | Account, Money transfer TO Account, both UTRs | Medium |
| 4 | **Beneficiary bank view** | Which banks receive onward money, at which layers, and how much of it was held there. Targets for bank-to-bank follow-up. | Money transfer TO Bank, Layers, Action | Small |
| 5 | **Speed of response** | Gap from transaction to complaint, and complaint to bank reporting, against the share held. Shows the value of fast reporting. | Transaction Date, Complaint Date, Date & time of reporting, Action | Small |
| 6 | **Typology fingerprints** | For each modus: depth reached, share cashed out, number of beneficiaries per complaint. | modus, Layers, Action, onward columns | Small |
| 7 | **Month-on-month change** | What is new or rising this month: states, modus, banks, accounts. | all dates plus the above | Medium |

Ranks 1, 2 and 4 can go into Phase 12 with no new data. Rank 3 needs care in how it is shown (see below).

## Where the pasted 8-page design claims more than the data holds

1. **Sankey across layers.** It only shows real flow where the file records the onward transfer ("Money transfer TO" columns filled and matching the next layer's row). Rows without that link simply drop out. Any Sankey should state the share of money it covers. ARGUS's Sankey (Money flow tab) is built from the rebuilt links and now prints the share of the disputed amount that has onward details under the chart.
2. **Account Concentration Index.** Useful as a **ranking lead**, not a finding. It depends on clean account numbers (format clean-up is done in ARGUS) and on the hub rule. It should never label an account "mule"; "probable hub, for review" is the honest wording.
3. **Mule geography.** State and District in NCRP are the **complainant's**, not where the mule account is held. Maps can show where victims are, not where mules sit. The branch or home state of the beneficiary account is not in the export.
4. **Payment channel, device and IP tiles.** None of these are in the NCRP export. Leave those tiles out rather than show blanks.
5. **Loss totals.** Disputed Amount repeats on lower layers. Adding the column row by row overstates loss. Count it once per complaint (ARGUS does).
6. **Recovery or refund amounts.** "Transaction put on hold" says money was held, not that it was returned to the victim. Actual refunds are not in the export.
7. **Time-of-day patterns.** Only valid if the dates carry times. Many exports have dates only.
8. **Predictive or AI risk scores.** There is no confirmed-mule outcome in the data, so a trained model cannot be checked. Keep the risk score rule-based and explainable (as ARGUS does), and call it a lead.
9. **88 tiles on 8 pages.** Too many to read in a review meeting. Six tabs with about 8 panels on the main page, plus question boxes, cover the same ground.
10. **Tool stack.** Excel plus PostgreSQL plus Tableau plus Python is more than needed. ARGUS already does the cleaning, linking and charts in one Python app. PostgreSQL only earns its place when many monthly files must be kept and compared; SQL there fits your plan to learn SQL.

## What stays the same

Leads, never verdicts. Fictional data in anything public. Real files stay on your PC.
