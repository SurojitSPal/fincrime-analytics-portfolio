# Hub list back-test on synthetic data

Run 31 Dec 2026 with `analysis/backtest_hub_list.py` on the synthetic seed file in `argus/data/`
(method phase3_v4, default hub rule: hub score 70 or more, or 5 or more complaints).
**Synthetic data only.** The answer key is the generator's own: the 20 accounts it plants as mule hubs
(IDs starting `HUB`). Every other account is ordinary synthetic data. No real record is used or described.

## Result

| | Count |
|---|---:|
| Accounts scored | 1,744 |
| Planted hubs (answer key) | 20 |
| Flagged by the hub rule | 25 |
| Planted hubs found | 18 |
| False positives (flagged, not planted) | 7 |
| Planted hubs missed | 2 |
| Precision | 72% |
| Recall | 90% |

Accounts at or above the score cut-off alone: 12, of which 12 are planted hubs.
The complaint count rule catches the rest.

### False positives

| Account | Complaints | Unique senders | Hub score |
|---|---:|---:|---:|
| ACC001196 | 6 | 6 | 57.2 |
| ACC002858 | 5 | 5 | 56.3 |
| ACC001762 | 5 | 5 | 54.8 |
| ACC001603 | 6 | 4 | 51.0 |
| ACC003364 | 5 | 5 | 50.7 |
| ACC001937 | 5 | 4 | 48.8 |
| ACC003020 | 5 | 3 | 45.0 |

These are ordinary synthetic accounts that the generator happened to reuse across 5 or 6 complaints. The complaint
rule flags them, but none reaches the score cut-off.

### Missed planted hubs

| Account | Complaints | Unique senders | Hub score |
|---|---:|---:|---:|
| HUB000013 | 4 | 3 | 43.3 |
| HUB000018 | 3 | 2 | 37.7 |

The generator draws hubs with a long tail, so a few planted hubs touch only 3 or 4 complaints. Below both cut-offs,
they are not flagged.

## Do scores stay steady when the file is smaller?

Each slice is a random share of the complaints, scored on its own. With fixed-scale signals, an account with 2 or
fewer complaints stays low however small the file is (the old within-file scaling could push such an account high).

| Share of complaints | Complaints | Accounts | Highest score of an account with 2 or fewer complaints |
|---:|---:|---:|---:|
| 5% | 40 | 132 | 37.9 |
| 10% | 80 | 225 | 36.1 |
| 25% | 200 | 574 | 36.6 |
| 50% | 400 | 1,029 | 39.6 |
| 100% | 800 | 1,744 | 39.8 |

## Limits

- The answer key is the generator's design, so this shows the rule finds the pattern the generator plants. It does
  not show how the rule behaves on real cases.
- Precision and recall move with the two cut-offs; both are sliders in the dashboard.
