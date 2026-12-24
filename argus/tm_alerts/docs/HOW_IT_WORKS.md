# How it works

**Demo only, fictional bank.** Four linked parts, the same path an alert takes in a bank:

1. **Alert engine** (`engine.py`, `scenarios.py`): 2,000 fictional accounts and about 64,000 transactions over 1 to 14 Dec 2026 (`world.py`). Each transaction is checked the moment it posts against the **200 scenarios** (Scenario 1 to Scenario 200) that apply to its direction, channel and account type. Every scenario whose limit is crossed raises one alert.
2. **Case manager (mock)** (`casemgr.py`): the alert list an L1 analyst works, with fixed columns (Alert Entity ID, Alert ID, Entity Type, Assignee, Scenario Name, Summary, Alert Score, Status, Created On, Received At, Transaction Amount and more), search, a simulated clock to watch alerts arrive, an action box that needs a remark to close or escalate, and an **Export** button. It is a generic screen, not any vendor's product.
3. **TM analytics dashboard** (`analytics.py`): reads the export. Your settings are variable: burst alert count and hours, cumulative amount and hours, the above-normal rule, dates, scenarios, entity type, status. The details (columns) stay fixed.
4. **MIS report** (`mis.py`): one click writes a summary and saves HTML (print to PDF), Word and an Excel annex.

## The 200 scenarios
Thirteen rule families, each repeated with a different channel, window or limit, the way a real library holds the same idea for UPI, IMPS, cash and so on: high-value single transaction (20), just below the Rs 50,000 cash line (12), rapid pass-through (24), many different senders (24), many different beneficiaries (24), velocity (24), cumulative value (24), dormant account waking (12), new account with high credits (6), high-risk jurisdiction (6), round figures (8), large debit to a new beneficiary (8), cash not in line with profile (8). Each has a one-line description, so "Scenario 57" always says what it checks.

## Design choices (options, the call, why)
- **Where the dashboard gets its data.** Options: read the engine directly, or read the case manager's export. **Call: the export.** Why: that is how an analyst works with a real case manager (download the list, analyse it), and it means the dashboard works on any alert list with the same columns, not only this demo's engine.
- **How a burst is measured.** Options: fixed clock-hour buckets, or a sliding window. **Call: sliding window from every alert.** Why: a burst from 11:30 to 16:30 is split by fixed buckets and can be missed; the sliding window always finds the worst stretch.
- **How amounts are added.** Options: sum the alert rows, or sum distinct transactions. **Call: each transaction once.** Why: one transaction can fire several scenarios; adding alert rows would inflate the value four or five times and wrongly flag accounts.
- **What "above normal" means.** Options: a fixed alert count, or the scenario against its own usual rate. **Call: busiest window at least 3 times the scenario's usual window, with at least 10 alerts (both changeable).** Why: a busy scenario and a quiet one cannot share one fixed number, and the minimum stops 3 alerts against 0.5 from being called a spike.
- **Alert suppression.** Options: suppress repeat alerts per account and scenario, or fire on every breaching transaction. **Call: no suppression in the engine.** Why: it shows the real problem the burst panel solves; suppression is listed as a next upgrade, to be tuned with evidence.
- **Individual-only rules.** Velocity, many-counterparty and pattern rules run on individual accounts only (cumulative cash runs on all). Why: busy business accounts would flood them; banks segment rules the same way.
- **The written summary.** Options: an online AI model, or an offline writer. **Call: offline writer by default, Claude Code optional on counts and totals only.** Why: the demo must run with no internet, the same numbers always give the same words, and no account number ever goes to an AI. The numbers in the report always come from the app.
- **Human in the loop.** The case manager never closes an alert by itself. Closing or escalating needs the analyst's remark (at least 15 characters), and every action, export and report is written to a hash-chained audit trail (Audit trail page).

## What it is not
Not a live system and not connected to any bank. The data, scenarios, limits, statuses and analysts are made up. The status of older alerts is assigned by a fixed rule from their age and score, only so the dashboard has a realistic mix.
