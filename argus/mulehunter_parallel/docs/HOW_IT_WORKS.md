### What this pane is

A **simulated parallel run**: Argus's own hub score next to a **MuleHunter-style score (simulated)**, on synthetic data.
MuleHunter.AI is RBI Innovation Hub's machine-learning model for mule accounts. Banks run it in-house on their own
data, and it has **no public API**. So this pane does not call, copy or integrate MuleHunter. It shows the
**design** a bank would use to run the two side by side, and what the comparison tells an analyst.

### The two scores

| | Argus hub score | MuleHunter-style score (simulated) |
|---|---|---|
| Looks at | The network: fan-in from many victims, number of complaints, how fast money moves on | One account's behaviour: speed, pass-through, cash-out, number and bunching of credits, amounts just under round limits, fan-out; dormancy, account age, contact change and shared device when a profile file is given |
| Scale | Ranked **within the file** (0 to 100) | **Fixed** scale (0 to 100), as a deployed model's would be |
| Flag | Argus's own hub rule: score 70+ or 5+ complaints | Score 70+ |
| Explains itself | Network reasons per account | Top 3 behaviour drivers per account |

Argus's scores come from the **dashboard's own engine** (`argus/dashboard/engine.py`), called read-only. Nothing in
Argus is changed. The simulated score keeps away from complaint counts and fan-in on purpose, so the two can disagree
for real reasons. That split is a choice for the simulation, not a claim about which signals MuleHunter uses.
A fixed per-account "model noise", worked out from the account number, stands for a model trained on other data.

### The five views

1. **Side by side:** every account with both scores and both sets of reasons.
2. **Agreement matrix:** both flag, only MuleHunter-style flags, only Argus flags, neither.
3. **Disagreement queue:** the two disagreement cells, biggest score gap first, with what to check first. This is
   where the analyst's time goes, and their decisions show which method to trust for which pattern.
4. **Monthly MI:** flags by each, overlap rate (both flag out of either flags), and, where an answer key exists,
   confirmed mules caught and missed by each, false flags by each, and the champion / challenger scorecard.
5. **Typology MI:** the same catches, misses and false flags pattern by pattern (fan-in hub, rapid layering,
   quick cash-out, fan-out split, dormant or new account burst, structuring, slow collector), with a catch-rate chart.
   It shows where each method is weak, which is what a controls tester needs, not only that two catch more than one.
   Needs an answer key, so it runs on the demo sheets only.

### What the 8 demo sheets show (default cut-offs)

- 45 planted mules across the 8 sheets. Argus caught 41 with no false flags. The simulated score caught 39 with 7
  false flags. Running both ("either flags") caught 44, for 10 more reviews than Argus alone, 7 of them false alarms. Only 1 planted mule was missed by both, and it scored 69, one point under the simulated cut-off.
- Argus wins on **quick cash-out mules** (money leaves as cash, so no fast onward transfer for a behaviour score to see)
  and on accounts with many complaints but little movement.
- The simulated score wins on **layering accounts in their first few complaints** (fast pass-through, network still
  thin), which Argus ranks below its cut-off.
- By typology: the simulated score caught 2 of 5 quick cash-out mules and 0 of 1 slow collector; Argus caught 22 of 26
  rapid layering accounts against the simulated score's 24. Its 7 false flags sit under fan-out split (2), structuring (2)
  and ordinary accounts (3). Counts are small, so one account moves a rate a lot.

### Limits, said plainly

- The MuleHunter-style score is **simulated**. Its weights are set by hand in `config/simulated_mh_weights.csv`.
- The demo sheets were built to show Argus's patterns, so Argus looks very strong on them. That is a limit of the
  demo data, not proof that Argus beats a real model.
- "Not confirmed" in the answer key is not "innocent": one-off downstream accounts are simply not labelled.
- A real parallel run needs the bank's own MuleHunter output joined on account number, inside the bank, under its
  data rules. This pane shows the method, not that join.
- Leads, never verdicts. A flag opens a review; it never freezes an account.
