# THEMIS Phase 1 defence sheet: data foundation

**What this phase proves, in one sentence:** the synthetic bank has a known answer for every question the later phases ask, so each module can be marked right or wrong instead of merely run.

## The three questions you are most likely to get

**1. "Synthetic data proves nothing about real monitoring. Why should I trust it?"**
It is not meant to prove anything about the real world; it proves the method. Because I planted every case, I know which accounts are true positives, which sit just under a threshold and which behaviours no rule covers. If the coverage module misses the two planted gaps, or the below-the-line test misses the 21 cases in the 70-100% band, the method is wrong. You cannot test a method like that on production data, because production has no ground truth.

**2. "How do you know the data really has the shape you claim?"**
Two ways. Every planted case carries its target scenario and band, and an independent plain-Python reading of the rulebook measures each account: all 165 targeted cases land in their planned zone, and that is a test that fails the build if it ever drifts. And the database load runs 22 checks (segment mix, prevalence, dates, rule completeness, the planted gaps) and rolls back if any fails.

**3. "Where do the thresholds come from? Are they your bank's?"**
No. They are round fictional numbers in euro, built to the structure of a real rulebook (cumulative sums under a ceiling, pass-through ratios, fan-in counts, dormancy gaps, band-hugging counts), not to any institution's conditions. Each threshold is a column, so later phases tune data, never code.

## The one weakness, stated plainly

The planted patterns are cleaner than real laundering. I removed ordinary activity around each planted case so it sits exactly where intended. Real cases are noisier, so detection figures from THEMIS will look better than a live estate would. Bounded by: THEMIS reports detection only as method validation on synthetic data, and any live figure would be a probability-tier estimate.

## Language to use

- "Planted", "synthetic ground truth", "validates the method".
- "Inside the 70-100% band", "below the line".
- Never "real cases", "our customers" or "confirmed misses".

## Who did what

The four domain decisions (typologies, segments, the 70-100% band, tiered effectiveness) are mine. The scenario set, behaviour grid and planting plan were proposed by Claude and accepted by me after review. I designed the logic and directed Claude to build it; it was tested on synthetic data and I reviewed the results.
