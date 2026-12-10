# ARGUS Phase 6 runbook: district view

Synthetic data only. Victim-side district names only. Leads, never verdicts.

## What it is
A new Streamlit page (`app/pages/2_District_Map.py`) that shows where the victims of hub-linked complaints sit. It reads what Phase 5 already stores. **No database migration, no new role, no password step.**

## Honest limits (say these out loud)
1. The data holds no location for mule accounts. The map shows **victim-side** geography: where hub-linked complaints were reported from. It does not show where hubs or offenders operate.
2. Small-cell suppression (default minimum 5) is a **presentation control**. The headline total on the page is shown, so someone could subtract the visible districts to infer a suppressed one. It demonstrates the discipline; it is not a disclosure-proof design.
3. **Boundary.** The map draws no third-party basemap. It draws `data/reference/india_boundary.geojson`: 36 state / union-territory shapes plus India's outer outline, as depicted by the Survey of India (Jammu and Kashmir and Ladakh include PoK, Gilgit-Baltistan and Aksai Chin). Source: the open udit-001/india-maps-data district file, merged to states and simplified (about 99 KB) for display. Display-grade, not survey-grade. Before publishing any figure outside this project, check it against the current Survey of India release.
4. Map positions are district centroids from `data/reference/district_centroids.csv` (approximate public coordinates), not boundaries.
5. A complaint counts once per district even if several hubs touched it, so district totals do not add up to the sum of per-hub counts.
6. With seed data about 46% of complaints touch a hub (365 of 800), because hubs are defined by the 5-complaint rule. A high share here is a property of the synthetic generator, not a finding.
7. **Flow-of-funds arrows are schematic.** Accounts have no location, so the hub and the "Onward accounts" circles are drawn in the sea off the coast; their position means nothing. An arrow from a district shows funds RECEIVED by the selected hub(s) from complaints reported in that district (sum of hop amounts into the hub, hub-to-hub transfers inside the selection excluded). It does not show where the money physically moved. The last arrow shows funds sent on to accounts outside the selection; its thickness is the share of received money passed on.
8. **Hub01, Hub02 ... are ranks, not IDs.** Rank by hub score in the chosen run (Hub01 = highest). They can change between runs. The "Hub labels and account IDs" expander at the bottom of the page maps each label to its account ID.

## Domain calls applied (reverse any in `app/district_logic.py`)
| Call | Applied |
|---|---|
| Map unit | Victim district, names only |
| Metrics | Hub-linked complaints, total loss, distinct hubs, share of the district's complaints. No per-capita figure |
| Scope | Only the batches in the chosen run's `batches_included` |
| Run gating | Blocks runs flagged `obsolete_method` or `pre_gating` (their hub set is unreliable). `device_unreliable` and `stale_label` do not affect geography, so they do not block. The Phase 5 report refuses ANY flag; this page is deliberately narrower |
| Geometry | Centroid bubbles, no polygons |
| Small-cell minimum | 5 (`SMALL_CELL_MIN`, also a sidebar control) |

## Run it
Anaconda Prompt, from the repo:

    cd C:\Users\Administrator\Documents\GitHub\fincrime-analytics-portfolio\argus
    python -m pytest tests -q
    cd app
    streamlit run app.py

Open "2 District Map" in the left page list. If `pytest` is missing: `pip install pytest`.

## What good looks like
Four green lines under **Reconciliation**:
- district totals equal an independent count from the hop table;
- per-hub counts equal the scorer's stored `distinct_complaint_count`;
- funds received add up across districts to an independent sum from the hop table;
- every district with links has a map position.
Any amber line means stop and investigate before trusting the map.

## Defence sheet: questions to answer unaided
1. Why is this a victim-side view and what wrong claim does the label prevent?
2. Why are suppressed districts shown as "<5" and not plotted, and why is zero not suppressed?
3. Why does the page recount complaints with a second, different query?
4. Why does it block `obsolete_method` and `pre_gating` runs but not `stale_label`?
5. Why use `COUNT(DISTINCT complaint)` and not count hop rows?
6. What can someone still infer despite suppression?
7. EU angle: data minimisation and small-number suppression in regional statistical reporting. Frame as design alignment, not a compliance claim.
