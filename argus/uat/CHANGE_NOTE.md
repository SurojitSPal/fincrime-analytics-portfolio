# UAT change note: expected results re-baselined, 31 Dec 2026

**Why:** the layout update changed how the hub score is scaled. Before, each signal was stretched between the lowest and
highest value in the loaded file. Now it is on a fixed scale (phase3_v4). Weights (40 / 40 / 20) and cut-offs (70, or 5
complaints) are unchanged.

**Rule used:** 40 x ln(1+senders)/ln(21) + 40 x ln(1+complaints)/ln(21) + 20 x (1 - ln(1+seconds)/ln(604801)), each part
capped at its full points; no speed points when pass-through is not measured. Worked example, sheet 6: 6 senders,
6 complaints, 2 minutes = 25.6 + 25.6 + 12.8 = 63.9.

**How derived:** a separate calculation written from the rule and run on the raw sheets (not the ARGUS engine). It agrees
with the engine on every account of all 8 sheets, so no scoring defect was found. It reads the NCRP linking rules the
same way the engine describes them, so it is not independent evidence for the linking itself. These expected results were
written after the code change: the checker should review them.

**Unchanged:** the accounts flagged on each sheet, catch rate (41 of 45, 0 false flags), DASH-12 to DASH-18, and the
known failing cases. DASH-22 is still recorded as Fail against the old build; it passes on the new code (D-04 retest).

**Tightened:** the card comparison is now to 1 decimal (was within 0.5), so O-01 no longer applies.

## Test cases changed

| Case | Old expected | New expected |
|---|---|---|
| DASH-01 | 3 hubs: Hub01 ...0001 97, Hub02 ...0002 90, Hub03 ...0003 73; senders equal complaints (46, 30, 18); all others at most 2.2 | 3 hubs: Hub01 ...0002 92.2, Hub02 ...0001 90.7, Hub03 ...0003 87.3; senders equal complaints (30, 46, 18); all others at most 20.5 |
| DASH-02 | 15 of 17 ring accounts flagged; top three ...0012 90, ...0009 74, ...0011 72 by score and count; the rest by count | 15 of 17 ring accounts flagged; only ...0012 (75.1) by score and count; then ...0014 69.8, ...0011 69.3, ...0009 68.4 and the rest by count |
| DASH-03 | No account flagged; highest score 20 | No account flagged; highest score 20.9 |
| DASH-04 | 10 flagged: hubs ...0001 99 and ...0002 80; ring and slow collector by count only | 10 flagged: hubs ...0001 92.2 and ...0002 81.4; ring and slow collector by count only |
| DASH-05 | 5 flagged: ...0001 to ...0005 at 80, 71, 64, 55, 50; first two by score and count, other three by count | 5 flagged: ...0001 to ...0005 at 71.2, 65.3, 60.5, 54.6, 51.1; only the first by score and count, four by count |
| DASH-06 | 2 flagged: ...0001 and ...0002 at 100, 6 complaints each | 2 flagged: ...0001 and ...0002 at 63.9, 6 complaints each, by count only |
| DASH-07 | 3 flagged: ...0001 100 and ...0005 85 by score and count; ...0009 62 by count | 3 flagged: ...0001 71.7 by score and count; ...0005 63.5 and ...0009 51.1 by count |
| DASH-08 | 3 flagged: ...0002 100, ...0001 93, ...0003 93, 7 complaints each | 3 flagged: ...0002 74.6 by score and count; ...0001 and ...0003 68.5 by count; 7 complaints each |
| DASH-10 | Only Hub01 (score 97, 46 complaints) | Only Hub01 (score 92.2, 30 complaints) |
| DASH-11 | 8 accounts remain (the inner ring); then only the 3 layer-2 collectors ...0009, ...0011, ...0012 | 7 accounts remain; then only ...0012 (the one account scoring 70 or more) |
| GOV-10 | Run recorded with method phase3_v3 and a recompute event on the chain | Run recorded with method phase3_v4 and a recompute event on the chain |

DASH-10 steps: score cut-off 95 becomes 91 (the top score is now 92.2, so 95 would leave nothing and not test the slider).
DASH-19 steps: Hub01 on sheet 1 now has 30 senders, Hub02 has 46. GOV-10 moves from Pass to Not run.

## Every flagged account, old and new

| Sheet | Account | Old | New |
|---|---|---|---|
| 01 | ...0001 | Hub01 97, score and count | Hub02 90.7, score and count |
| 01 | ...0002 | Hub02 90, score and count | Hub01 92.2, score and count |
| 01 | ...0003 | Hub03 73, score and count | Hub03 87.3, score and count |
| 02 | ...0012 | Hub01 90, score and count | Hub01 75.1, score and count |
| 02 | ...0009 | Hub02 74, score and count | Hub04 68.4, count only |
| 02 | ...0011 | Hub03 72, score and count | Hub03 69.3, count only |
| 02 | ...0002 | Hub04 63, count only | Hub08 63.9, count only |
| 02 | ...0008 | Hub05 63, count only | Hub09 63.9, count only |
| 02 | ...0010 | Hub06 62, count only | Hub05 66.2, count only |
| 02 | ...0014 | Hub07 60, count only | Hub02 69.8, count only |
| 02 | ...0013 | Hub08 50, count only | Hub06 65.2, count only |
| 02 | ...0004 | Hub09 49, count only | Hub10 59.9, count only |
| 02 | ...0001 | Hub10 44, count only | Hub11 59.3, count only |
| 02 | ...0015 | Hub11 40, count only | Hub07 64.0, count only |
| 02 | ...0017 | Hub12 40, count only | Hub14 56.2, count only |
| 02 | ...0016 | Hub13 38, count only | Hub15 55.4, count only |
| 02 | ...0006 | Hub14 36, count only | Hub12 58.2, count only |
| 02 | ...0003 | Hub15 30, count only | Hub13 57.5, count only |
| 04 | ...0001 | Hub01 99, score and count | Hub01 92.2, score and count |
| 04 | ...0002 | Hub02 80, score and count | Hub02 81.4, score and count |
| 04 | ...0013 | Hub03 60, count only | Hub03 63.9, count only |
| 04 | ...0017 | Hub04 58, count only | Hub04 63.6, count only |
| 04 | ...0016 | Hub05 57, count only | Hub05 61.9, count only |
| 04 | ...0014 | Hub06 55, count only | Hub06 59.9, count only |
| 04 | ...0015 | Hub07 52, count only | Hub07 58.5, count only |
| 04 | ...0020 | Hub08 40, count only | Hub08 51.1, count only |
| 04 | ...0018 | Hub09 26, count only | Hub09 39.4, count only |
| 04 | ...0019 | Hub10 17, count only | Hub10 32.6, count only |
| 05 | ...0001 | Hub01 80, score and count | Hub01 71.2, score and count |
| 05 | ...0002 | Hub02 71, score and count | Hub02 65.3, count only |
| 05 | ...0003 | Hub03 64, count only | Hub03 60.5, count only |
| 05 | ...0004 | Hub04 55, count only | Hub04 54.6, count only |
| 05 | ...0005 | Hub05 50, count only | Hub05 51.1, count only |
| 06 | ...0001 | Hub01 100, score and count | Hub01 63.9, count only |
| 06 | ...0002 | Hub02 100, score and count | Hub02 63.9, count only |
| 07 | ...0001 | Hub01 100, score and count | Hub01 71.7, score and count |
| 07 | ...0005 | Hub02 84, score and count | Hub02 63.5, count only |
| 07 | ...0009 | Hub03 62, count only | Hub03 51.1, count only |
| 08 | ...0002 | Hub01 100, score and count | Hub01 74.6, score and count |
| 08 | ...0001 | Hub02 93, score and count | Hub02 68.5, count only |
| 08 | ...0003 | Hub03 93, score and count | Hub03 68.5, count only |

## Found while re-baselining

- **O-05:** 9 flagged accounts now pass the 70 score line, against 17 before. The count rule catches the rest. The cut-off
  was set for the old scale; calibrate it or accept it with a reason.
- **D-06:** Scenario MI test fails on a Windows line-ending checkout (also on the untouched repo).
- **D-07:** THEMIS fails on pandas 2 (also on the untouched repo). Patch ready.
- DM-00 and DM-18 passed in the combined cloud run; their recorded status (Blocked) is left for the laptop retest.
- In this run HUB-01 had a second failure (test_stop_leaves_other_programs_alone) that the 30 Dec run did not. It reads
  as this cloud machine, not the code; check it on the laptop.
