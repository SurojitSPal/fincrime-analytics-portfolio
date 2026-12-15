# ARGUS Scenario lab: guide

The Scenario lab turns ARGUS into a sandbox for testing transaction monitoring (TM) scenario logic.
It builds a fictional bank, plants mule accounts in it, runs a scenario rule, and checks every alert
against the answer key. You see what the rule **caught**, **missed** (and why) and **wrongly flagged**.

It never reads your NCRP files or any real data. Everything it shows comes from `generator.py`.

## The 60-second version

1. Pick a scenario in the sidebar (S1 to S8).
2. Change a window, a threshold or the customer segments, then press **Run test**.
3. Read the green sentence: how many planted mules it found, how many of every 10 alerts were real, and what sits just below the line.
4. Go to **Sweep & below-the-line** to see the trade-off as you move one threshold.
5. Save a version with a reason, download the scenario spec, and send it to AEGIS for sign-off.

## The pages

| Page | What it is for |
|---|---|
| 🧪 Test a scenario | Edit the rule, run it, see caught / missed (with reasons) / wrongly flagged / also caught, segment view, and one account's timeline |
| 📈 Sweep & below-the-line | Move one threshold across a range (for everyone, or one segment only) and see volume against detection; best balance; below-the-line ladder down to 70% |
| 🧩 Coverage & overlap | All eight rules against all nine typologies; coverage gaps; which rules duplicate each other |
| 🛡️ Stability | Same settings on five fresh populations, to check the result was not luck |
| 🗂️ Versions & sign-off | Save a version with a reason, compare two versions, reload one, send one to AEGIS |
| 📄 Scenario spec | The governance document for a version: Word, printable page (print to PDF) or Markdown |
| 📚 Typology library | The nine typologies, their red flags, the innocent look-alike and the public source |
| ℹ️ How it works | The words on screen, explained |

## The test data

- **Genuine customers** in five segments: salaried, student, senior, self-employed, merchant.
- **Look-alikes**: innocent customers who behave a bit like each typology (a shop that takes many UPI payments and withdraws cash, a student whose parents send money that is spent quickly). They create the realistic false alerts.
- **Planted mules**: 20 per typology by default. With difficulty *Realistic*, 1 in 5 tries to stay under typical thresholds; *Hard* makes it 2 in 5.
- Same settings and seed always give the same data, so any result can be repeated. You can download the data and the answer key as CSV.

## The rules

| Rule | Aimed at | In plain words |
|---|---|---|
| S1 Rapid in, cash out | T1, T2 | Many different senders in a short window, then most of it out through ATM or cardless UPI-ATM |
| S2 Pass-through layering | T3 | Credits sent onward to new payees within hours, account kept near zero |
| S3 Dormant reactivation | T4 | Long-silent account suddenly receives large credits that leave quickly |
| S4 Cash structuring | T5 | Repeated cash deposits just under the ₹50,000 PAN amount, at different branches |
| S5 Crypto / P2P off-ramp | T6 | Credits from several people, then most of it to crypto or P2P platforms |
| S6 New account, large credit | T7 | Young account gets one credit far above declared income, and it leaves within a day |
| S7 Betting and gaming | T8 | Many small gaming-platform credits, then onward transfers |
| S8 Shared device cluster | T9 | Several accounts on one device, each taking third-party money and passing it on |

Every setting lives in `config/scenarios.csv`. Each rule has windows (how long it looks), options and thresholds. A threshold
can have a different value for one segment (for example, merchants need 25 different senders, not 5).

## The scores (same rules as THEMIS)

- **Precision** (THEMIS *yield*): of all alerts, the share that were real mules.
- **Recall** (THEMIS *capture*): of the planted mules the rule is aimed at, the share it caught.
- **Below-the-line (BTL) exposure**: share of aimed-at mules that would be caught only if every threshold were at 70%.
- **Tier**: Green if yield 20%+, capture 70%+ and BTL 20% or less. Red if yield under 5%, capture under 40% or BTL over 40%. Amber otherwise.
- **Workload**: alerts per real mule found, and analyst hours at the minutes-per-alert you set in the sidebar.
- **Time to detect**: from the mule's first planted activity to the end of the alert window.

When the lab sits in the same repo as THEMIS, it reads these rules from `themis/tuning/metrics.py`, so the two never drift apart.
If THEMIS is missing it uses a copy of the same rules and says so in the sidebar.

## Sign-off through AEGIS

The lab can only **send** a tested version. It goes into the AEGIS approval queue as a `scenario_change` item with the logic,
the settings, what changed and why, and the test results. The owner and the reviewer sign it in the AEGIS approval screen,
under the same maker-checker rules as every other AEGIS item. If AEGIS is not found, the lab saves the change record as a JSON
file in `governance_outbox/` instead.

## Example worth showing in an interview

On the default data, S1 catches 28 of 40 planted cash-out mules, but 19 genuine merchants are wrongly flagged. The sweep on
*different senders* for the merchant segment only shows that raising the merchant bar to about 39 removes all 19 false alerts
and still catches the same 28 mules. That is a segment threshold, found by testing, written into a version with a reason, and
sent for sign-off.

## How to say it in an interview

"I built a scenario lab on synthetic data. I plant a mule typology, such as many credits in and fast ATM cash-out, together with
innocent look-alikes like merchants. I run my rule and measure what it caught, what it missed and why, and what it wrongly
flagged. I tune it with threshold sweeps and a below-the-line test, check it holds on fresh data, then write a scenario
spec and send it through a maker-checker sign-off. No bank data goes into it; only the idea and the spec would go into
official work, through the bank's own change process."

## Limits to say out loud

- Synthetic data contains exactly the patterns it was built with. The lab shows that logic works and how it trades off; it does not predict performance on a real book.
- Look-alikes are designed, not observed. A real population has more kinds of innocent behaviour.
- S8 looks at devices across the whole test period, which a daily batch rule would see only as the cluster grows.
- The typology sources are named in general terms. Check the exact document before quoting one (see `SOURCES.md`).
