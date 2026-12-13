# ATLAS defence sheet (interview questions and answers)

Synthetic data only. Surojit S Pal designed the logic and directed Claude to build it.

**Why start with data quality, not tuning?**
A threshold tuned on a broken feed is tuned on the wrong data. Regulators have fined banks for exactly this: in its November 2024 Final Notice to Metro Bank, the FCA found that transactions on accounts opened and used on the same day had not reached the automated monitoring system for several years. ATLAS plants that same break (D1). ATLAS makes "is the feed complete and correct?" the first gate of THEMIS.

**Why judge each daily batch and not just the whole feed?**
Monitoring runs daily. A break that hits one day is about 0.3% of a year's rows and passes any whole-feed threshold, yet that day's alerts are gone. Three of the seven planted breaks (late batch, blank counterparties, amounts in cents) pass the whole-feed test and fail only on their worst day.

**How do you know a break matters?**
ATLAS re-runs the scenario measures on the affected accounts with and without the break and counts alerts lost and gained. On synthetic data it also knows which accounts are planted cases, so it can show that a break removed alerts on them.

**Isn't "hidden planted case" the same as "missed case"?**
No. A real bank does not know its misses. ATLAS says a break raises the probability that genuine cases go unalerted, and the language check refuses "confirmed miss" or any certainty word.

**What stops an agent from downplaying a finding?**
The grading rule is code. If a model writes Medium where the rule gives Critical, the supervisor holds the output and opens an incident. A test does exactly this.

**What stops an agent from making up numbers?**
Every figure in an agent's text must appear in a tool result from the same run, or the output is held. Tools are code; the model only reads and writes.

**Who decides?**
Named people, by role, in a maker-checker queue: the TM Data Owner for findings and lineage, the TM Scenario Owner plus Independent Model Validation for impact, the TM Data Owner plus Independent Model Validation for tickets. One person cannot sign two roles, an agent cannot sign, and an edit after submission blocks approval.

**Can you prove what happened later?**
Every step, tool call, prompt version, model version and decision is in a hash-chained audit trail. Change one line and verification fails. The database load refuses a broken chain.

**What does the AI add, if the agents also run without a model?**
In no-model mode the agents follow fixed logic, which keeps tests and demos free and repeatable. With a model, the same agents can write the findings and tickets in better prose and adapt to new elements, but every check above still applies, and a model failure falls back to the fixed logic.

**Which standards does it map to?**
BCBS 239 (accuracy, completeness, timeliness of risk data), DAMA-DMBOK data quality dimensions and stewardship (CDMP), the EU AI Act's human-oversight and logging duties for the agent layer, and NIST AI RMF MEASURE and MANAGE functions.
