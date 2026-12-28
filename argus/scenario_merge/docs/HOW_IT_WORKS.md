# How the scenario merge and the monthly MI work

**Synthetic data only.** No real bank, customer, account, figure or rule. The 200 scenarios are the fictional Argus TM scenario library (argus/tm_alerts), used unchanged.

## The problem
The Argus TM scenario library holds 200 scenarios built from 13 rule ideas, each repeated for different channels, windows and limits. Many of them flag the same customer on the same day. An analyst then works the same case two, five or twelve times, and the MI counts it that many times.

## What the add-on does
1. **Test bank A (61 days, May to June 2026).** 1,200 ordinary customers plus, for each of the 50 patterns the 200 scenarios look for, 20 planted mules and 10 innocent look-alikes. How strong each planted pattern is, is drawn at random on a log scale between a little under the loosest limit and well above the strictest, so some mules only trip the loose version of a rule and some trip all of them.
2. **Run the library's own alert engine** with all 200 scenarios. Nothing in the library is changed: the add-on uses a frozen copy in `vendor/tm_library/` and a test proves its fingerprint.
3. **Cases.** Each scenario's alerts become cases: one account on one day. That is the unit an analyst works.
4. **Overlap.** For two scenarios: the share of the smaller one's cases that the other also raised. "70% of SCN 58's cases are already raised by SCN 57" means SCN 58 adds little. A scenario with fewer than 5 test cases is too thin to measure; it counts as 100% inside another only when its limits alone prove it (same pattern, looser or equal limits).
5. **Merge.** Scenarios join one group only if every pair inside the group overlaps above 50%, tightest pairs first. A group can never grow through a chain of weak links.
6. **The merged scenario** fires whenever any of its originals would fire. It catches everything they caught, but raises one alert per transaction, not one per original.
7. **Test bank B (Jul to Dec 2026).** A separate bank where every merged scenario has its **own planted typology** (T-M01 for M01 and so on): each month a few mules that follow its pattern and a few look-alikes. Cyber-fraud patterns (pass-through, many senders or beneficiaries, velocity, new account, new beneficiary) grow month by month; cash patterns fade; the rest stay level.
8. **Monthly MI.** Per scenario per month: alerts, alerts the 200 would have raised, true and false positives (from the answer key), precision, own planted mules caught (hit rate), other mules caught, look-alikes flagged, change on last month. The same for the whole library.

## Design choices (options, the call, why)
- **Overlap measure.** Options: Jaccard (shared / all cases of both) or the share of the smaller scenario covered by the other. **Call: the share of the smaller scenario.** Why: it is how TM teams state redundancy, and a strict copy of a rule sits fully inside the loose one, which Jaccard hides when the loose rule is much bigger. On Jaccard the library only shrinks to 138, because loose rules always raise many more cases than their strict copies. Jaccard is still shown in the register as a cross-check.
- **Case unit.** Options: alert rows, transactions, or account-days. **Call: account-days.** Why: an analyst works an account on a day; two scenarios on different transactions of the same burst are doing the same job.
- **Grouping.** Options: link any pair above 50% (single link) or require every pair above 50% (complete link). **Call: every pair.** Why: single link chains A to B to C even when A and C share nothing, and the merged scenario would then mix unrelated patterns.
- **What a merged scenario does.** Options: keep only the loosest original, or fire when any original would. **Call: any original.** Why: no case is lost, and where the loosest original already covers the rest by its limits, the two are the same thing (the register says so).
- **Two test banks.** Options: one bank for both jobs, or one to measure overlap and a fresh one for the MI. **Call: two.** Why: the merge must not be scored on the same data it was tuned on, and the MI bank needs one typology per merged scenario, which only exists after the merge.
- **Review flags.** Options: preset limits, or typed limits. **Call: typed only, empty by default.** Why: a preset reads as a recommendation; limits belong to the analyst and the bank's tuning.

## Limits to know
- Overlap is measured on synthetic data. The groups would shift on a real bank's alerts; rebuild on real disposition data (inside the bank, never here) before any library change.
- True and false positives come from the planted answer key. In a bank they come from the analyst's closure decision (STR filed, closed as genuine).
- The merge is a starting point for a tuning committee, not a change to a live system.
