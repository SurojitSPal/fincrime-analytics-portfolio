# ARGUS Dashboard · Phase 11 build guide

Phase 11 makes the dashboard read an NCRP export as it comes (the ViewTransactions sheet, one row per account per layer) and answers your 115 questions from it. Every figure in this guide comes from a **fictional** test file built by `generator/generate_ncrp_dump.py` (900 complaints, 1,430 rows). No bank data, names or figures. Your real file stays on your PC.

## 1. The NCRP export and what each column does

| NCRP column | ARGUS field | Used for |
|---|---|---|
| Acknowledgement No. | complaint_id | one complaint |
| Sub Category of Complaint | subcategory | header filter, sub category table, Q7, Q59, Q88, Q91 |
| pmodus_operandi_name | modus | header filter, fraud typology questions (Q81 to Q92) |
| Transaction Date | ts | month and weekday charts, time questions |
| Complaint Date | complaint_date | date filter, monthly trend, Q93 to Q100 |
| Date & time of reporting / escalation | escalation_ts | Q100 |
| State, District | state, district | state filter, hotspot sketches, place questions |
| Account Number | account | the account the row is about (the original account) |
| Transaction Id / UTR Number | utr | links a row to the onward transfer that fed it |
| Layers | layer | Layer 0 to 4+ bars, depth donuts, Layers tab |
| Transaction Amount | amount | money received by the account |
| Disputed Amount | disputed | complaint loss (counted once, see section 3) |
| Action | action | "What happened to the money" donut, Q103 to Q115 |
| Money transfer TO Bank / Account / UTR / Amount | onward_bank, onward_account, onward_utr, onward_amount | where the money went next (beneficiary) |
| Action Taken Date | action_date | kept for later; not on the dashboard |

Columns that NCRP does **not** have, and what that means:
- **Payment channel (UPI, IMPS...)**: not in the export. The Channel chip says "not in file" and is left out of the field completeness score. The channel donut is replaced by the Action donut.
- **Sender account on the same row**: NCRP never puts the sender on the row. ARGUS rebuilds it (section 2).
- **Time of day**: if Transaction Date has no time, the hour chart is not meaningful and pass-through speed is shown in days ("same day").

## 2. How ARGUS rebuilds the money trail

1. Each row says: account A (at layer L) received this amount, and (if the Action is a money transfer) sent money on to account B.
2. ARGUS links that row to the row at layer L+1 in the same complaint whose Account Number is B (or, failing that, whose UTR matches the onward UTR). That gives a transfer A → B.
3. If no such row exists, the transfer A → B is still kept from the "Money transfer TO" columns.
4. A Layer 1 account with no Layer 0 row is fed by the victim. Each victim counts as **its own sender**, so an account fed by 30 victims has 30 unique senders (Phase 10 counted them as one "external source", which is why every hub showed 1 sender).

Account numbers are matched after removing spaces, dashes, apostrophes and leading zeros.

## 3. Calculated fields

| Field | Formula | Where |
|---|---|---|
| complaint loss | Disputed Amount on the complaint's first-layer rows (Transaction Amount where blank), counted **once per complaint** | engine.prepare |
| layer bucket | Layers column: 0, 1, 2, 3, 4 and above | panels.layer_counts |
| deepest layer | highest layer recorded in the complaint | engine.prepare |
| has onward | any row of the complaint has a Money transfer TO account or amount | engine.prepare |
| probable hub | hub score ≥ 70 or 5+ complaints touch the account (sidebar can change both) | engine.apply_hub_rule |
| hub score | 0.4 × fan-in + 0.4 × complaints + 0.2 × speed, each on a fixed 0 to 100 log scale (full points at 20 unique senders, 20 complaints and an instant pass-through; no speed points at 7 days or when not measured), so an account scores the same whatever else is in the file (method phase3_v4) | engine.score_accounts |
| hub-linked | any transfer of the complaint is to or from a probable hub | engine.build_view |
| action group | Action text mapped to Held, Moved on, Cashed out, Sent back, Other, No action (edit `reference/ncrp_action_groups.csv`) | panels.action_group |

## 4. KPIs (top band, all follow the filters)

| KPI | Formula | Fictional test file, no filters |
|---|---|---|
| Complaints | distinct acknowledgement numbers | 900 |
| Disputed amount | sum of complaint loss | ₹ 845.2 lakh |
| Hub-linked complaints | complaints touching a probable hub | 899 |
| Amount reaching hubs | disputed amount of hub-linked complaints ÷ all disputed amount | 100.0% |
| Hubs in view | probable hubs touched by the filtered complaints | 84 |
| Receiving accounts | distinct accounts that received money (layer 1 and deeper) | 108 |

The test file reuses a small pool of mule accounts on purpose, so nearly every complaint touches a hub. Expect lower, more useful figures on real data.

## 5. Dashboard panels

| Panel | Chart | Columns |
|---|---|---|
| What happened to the money (records) | donut | Action (grouped) |
| Records / Complaints / Transaction amount by layer | bars, Layer 0, 1, 2, 3, 4+ (switch above the chart) | Layers, Transaction Amount, Acknowledgement No. |
| Sub category of complaint | table with grand total and blue shading | Sub Category (falls back to modus, then state) |
| Top 10 hubs by money received | horizontal bars | Account Number, Transaction Amount, hub rule |
| Hub-linked share by deepest layer | 5 donuts, number in the centre, label and % under each | deepest layer, hub-linked |
| Monthly complaints (bars) and disputed amount (line) | bars plus line | Complaint Date, complaint loss |
| Transfers by weekday and hour | heatmap | Transaction Date (weekday, hour) |
| Top 10 mule hotspot states (right column) | state sketches, ranked by the selector under the title | State, District, hub-linked |

## 6. Interactions

- **Header filters** (all tabs): victim state, sub category, modus operandi, complaint date range.
- **Clicks** (Dashboard tab): a layer bar (complaints with a record at that layer), a month bar, or a table row. Everything recalculates; chips show what is clicked; Clear clicks resets.
- **Hub tab**: shows only hubs touched by the current filters, with a switch to show the rest. "Complaints (in view)" follows the filters; "Complaints (whole file)" does not.

## 7. Ask ARGUS (115 questions)

`dashboard/qa_ncrp.py` holds the 115 questions in your 8 groups (Places 1 to 14, Mule hubs 15 to 30, Money flow 31 to 50, Network linkages 51 to 60, Data checks 61 to 80, Fraud typology 81 to 92, Time 93 to 102, Action 103 to 115). Each answer is a fixed calculation on the filtered rows, with a headline, a table where useful, and a note on the formula. If a question needs a column your file does not have, the answer names the missing column instead of guessing. Account numbers show as XXXX plus the last 4 digits (hubs as Hub01...) unless "Show real account IDs" is on.

Definitions used: original account = Account Number; beneficiary account = Money transfer TO Account; cluster = complaints that share an account or a UTR, directly or through a chain.

## 8. Limits

- Leads, never verdicts. Nothing is stored or approved by this dashboard.
- Hotspot states are victim states; mule accounts carry no location in NCRP data.
- A "sender" exists only where the file records the onward transfer. Gaps in Money transfer TO columns mean missing links, not missing money.
- Disputed amount repeats on lower layers in NCRP. ARGUS counts it once per complaint for KPIs; the layer table also shows the row-by-row sum, labelled as such.
- Donut and heatmap cells are not clickable for filtering (Streamlit passes clicks only from bars, points and table rows).
