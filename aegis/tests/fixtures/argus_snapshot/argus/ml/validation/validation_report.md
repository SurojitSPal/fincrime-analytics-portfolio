# ARGUS AI risk score: validation report

Run 2026-12-11 on SYNTHETIC data only. Trained on synthetic_ml_batch_A.xlsx: 1358 accounts, 523 confirmed by your label rule, 1358 with an account profile.

Label rule: hub with 3+ complaints, or 2+ layer-1 complaints, or money links with 2+ hubs.
Bands: under 40 cleared (2% random quality check), 40-59 watchlist, 60-79 analyst review, 80+ priority. Analyst rating 60%+ goes for deeper investigation.
"Mules caught", "false flags" and "alerts real" are for the model on the accounts your rule has not confirmed. "Rule + model" is Argus as a whole on all new accounts.

## What version 2 learned

| signal                | meaning                                                                         |   weight | direction        |
|:----------------------|:--------------------------------------------------------------------------------|---------:|:-----------------|
| pass_through          | Typical share of what came in that was sent straight on                         |     2.11 | raises the score |
| linked_per_complaint  | Other accounts in the same complaints, per complaint                            |    -0.94 | lowers the score |
| first_layer           | Lowest layer at which the account appears (1 = first account the victim paid)   |     0.76 | raises the score |
| share_cashed          | Share where money was cashed out (ATM or AePS)                                  |     0.61 | raises the score |
| shared_links          | Other accounts sharing its device, mobile number or IP address                  |     0.33 | raises the score |
| days_open             | Days the account had been open at its first complaint                           |    -0.29 | lowers the score |
| median_amount         | Typical amount arriving per trail entry (rupees)                                |     0.22 | raises the score |
| recent_contact_change | Mobile or email changed in the 30 days before its first complaint (1 = yes)     |     0.22 | raises the score |
| dormant_reactivated   | Woken up from dormant in the 90 days before its first complaint (1 = yes)       |     0.12 | raises the score |
| shared_with_confirmed | Confirmed mules sharing its device, mobile number or IP address                 |     0.06 | raises the score |
| slow_share            | Of its traced onward transfers, the share made 2 or more days later             |    -0.05 | lowers the score |
| same_day_share        | Of its traced onward transfers, the share made the same day money arrived       |    -0.04 | lowers the score |
| organised_scam_share  | Share of its complaints that are organised scams (see ai_fraud_type_groups.csv) |     0.01 | raises the score |
| opened_same_day       | Other accounts in the complaints opened on the same day                         |     0.01 | raises the score |

(Version 1, for comparison: pass_through +2.42, linked_per_complaint -0.80, share_cashed +0.66, first_layer +0.56, slow_share -0.18, median_amount +0.18, same_day_share -0.10, organised_scam_share +0.02.)

## Test 1 (batch B)

New accounts that first appear in this batch: 673. Your rule confirms 224 of them; the model scores the other 449 (296 of all 673 new accounts are really mules).

| Version | Mules caught (pass 85%) | False flags (cap 2%) | Alerts real (pass 33.3%) | Rule + model: caught | Rule + model: false flags |
|---|---|---|---|---|---|
| Version 1: no account profiles | 49.0% FAIL | 0.6% PASS | 96.0% PASS | 83.1% | 7.4% |
| Version 2: + profiles and fraud type | 53.1% FAIL | 0.0% PASS | 100.0% PASS | 84.5% | 6.9% |
| Version 2 + your link rule (as delivered) | 79.6% FAIL | 0.0% PASS | 100.0% PASS | 93.2% | 6.9% |

Your rule alone on these new accounts: catches 66.9%, false flags 6.9%.

**Champion / challenger (models only, before the link rule):** version 2 wins: the challenger catches 4.1 points more mules.

The link rule sends 26 accounts to an analyst that the score alone would not (26 of them really mules). Caution: the fictional data was built with mule rings sharing devices, so this gain needs real data to confirm.

Mules with no money movement at all (no model here sees them yet): 29; version 2 with the link rule sends 19 of them to an analyst.

### Bands, version 2 + link rule (accounts the model scored)

| band                |   genuine |   mule |
|:--------------------|----------:|-------:|
| Priority (same day) |         0 |     27 |
| Analyst review      |         0 |     51 |
| Watchlist           |        22 |      8 |
| Cleared             |       329 |     12 |

### By what the account really is, version 2 + link rule

| true_role      |   accounts |   sent_to_analyst |   median_score |
|:---------------|-----------:|------------------:|---------------:|
| cash_out       |         13 |                12 |           64   |
| genuine_seller |        132 |                 0 |            7   |
| innocent       |        216 |                 0 |            5.5 |
| layer1_mule    |         68 |                51 |           62   |
| merchant       |          3 |                 0 |            3   |
| pass_through   |         17 |                15 |           64   |

### Example explanations, version 2 + link rule

- **Mule sent to analyst** (ref 5d0c7f5d, really: cash_out): score 97. Raised by: LINK RULE: shares a device, mobile or IP with 5 confirmed mule(s); sent on a typical 86% of what came in; cashed out by ATM or AePS in 50% of its trail entries; shares a device, mobile or IP with 7 other account(s). Lowered by: no mobile or email change just before its first complaint.
- **Mule sent to analyst** (ref e039615e, really: layer1_mule): score 94. Raised by: LINK RULE: shares a device, mobile or IP with 4 confirmed mule(s); sent on a typical 98% of what came in; shares a device, mobile or IP with 6 other account(s); mobile or email changed in the 30 days before its first complaint. Lowered by: first appears at layer 1 of the money trail.
- **Mule with no money movement, now caught** (ref 09bbf15e, really: pass_through): score 14. Raised by: LINK RULE: shares a device, mobile or IP with 4 confirmed mule(s); shares a device, mobile or IP with 7 other account(s); first appears at layer 2 of the money trail; account was 200 days old at its first complaint. Lowered by: sent on a typical 0% of what came in.
- **Mule still missed** (ref 12e030a0, really: layer1_mule): score 6. Raised by: 0.0 other account(s) in the same trail per complaint; account was 181 days old at its first complaint. Lowered by: sent on a typical 0% of what came in.

## Test 2 (batch C)

New accounts that first appear in this batch: 651. Your rule confirms 237 of them; the model scores the other 414 (310 of all 651 new accounts are really mules).

| Version | Mules caught (pass 85%) | False flags (cap 2%) | Alerts real (pass 33.3%) | Rule + model: caught | Rule + model: false flags |
|---|---|---|---|---|---|
| Version 1: no account profiles | 46.6% FAIL | 2.5% FAIL | 83.7% PASS | 84.8% | 6.7% |
| Version 2: + profiles and fraud type | 51.1% FAIL | 0.9% PASS | 93.8% PASS | 86.1% | 5.3% |
| Version 2 + your link rule (as delivered) | 75.0% FAIL | 0.9% PASS | 95.7% PASS | 92.9% | 5.3% |

Your rule alone on these new accounts: catches 71.6%, false flags 4.4%.

**Champion / challenger (models only, before the link rule):** version 2 wins: the challenger catches 4.5 points more mules.

The link rule sends 21 accounts to an analyst that the score alone would not (21 of them really mules). Caution: the fictional data was built with mule rings sharing devices, so this gain needs real data to confirm.

Mules with no money movement at all (no model here sees them yet): 22; version 2 with the link rule sends 13 of them to an analyst.

### Bands, version 2 + link rule (accounts the model scored)

| band                |   genuine |   mule |
|:--------------------|----------:|-------:|
| Priority (same day) |         0 |     22 |
| Analyst review      |         3 |     44 |
| Watchlist           |        20 |     12 |
| Cleared             |       303 |     10 |

### By what the account really is, version 2 + link rule

| true_role      |   accounts |   sent_to_analyst |   median_score |
|:---------------|-----------:|------------------:|---------------:|
| cash_out       |         10 |                 5 |             41 |
| genuine_seller |        127 |                 2 |              7 |
| innocent       |        198 |                 1 |              5 |
| layer1_mule    |         65 |                51 |             61 |
| merchant       |          1 |                 0 |              6 |
| pass_through   |         13 |                10 |             63 |

### Example explanations, version 2 + link rule

- **Mule sent to analyst** (ref f8ace539, really: layer1_mule): score 94. Raised by: LINK RULE: shares a device, mobile or IP with 7 confirmed mule(s); sent on a typical 99% of what came in; shares a device, mobile or IP with 9 other account(s); mobile or email changed in the 30 days before its first complaint. Lowered by: first appears at layer 1 of the money trail.
- **Mule sent to analyst** (ref 0bf308c7, really: cash_out): score 94. Raised by: LINK RULE: shares a device, mobile or IP with 3 confirmed mule(s); sent on a typical 100% of what came in; mobile or email changed in the 30 days before its first complaint; shares a device, mobile or IP with 5 other account(s). Lowered by: 2.0 other account(s) in the same trail per complaint.
- **Mule with no money movement, now caught** (ref 045826ed, really: layer1_mule): score 15. Raised by: LINK RULE: shares a device, mobile or IP with 6 confirmed mule(s); 0.0 other account(s) in the same trail per complaint; shares a device, mobile or IP with 7 other account(s); shares a device, mobile or IP with 6 confirmed mule(s). Lowered by: sent on a typical 0% of what came in.
- **Genuine account sent to analyst (false flag)** (ref 8354eec3, really: genuine_seller): score 60. Raised by: cashed out by ATM or AePS in 100% of its trail entries; 0.0 other account(s) in the same trail per complaint; typical amount arriving is Rs 156,887. Lowered by: sent on a typical 0% of what came in.
- **Mule still missed** (ref 053c5178, really: pass_through): score 55. Raised by: sent on a typical 93% of what came in; mobile or email changed in the 30 days before its first complaint; typical amount arriving is Rs 325,824. Lowered by: 3.0 other account(s) in the same trail per complaint.

## Analyst feedback loop

Analysts reviewed the version 2 queue (score and link rule) from test 1: 85 accounts (70 sent for deeper investigation). The decisions were simulated from the answer key with 1 in 10 wrong on purpose, as real reviews are not perfect. The model was then retrained on batches A + B, once without and once with those decisions, and both were tested, with the link rule, on the accounts that first appear in batch C. Decisions used in training: 85.

| Version | Mules caught (pass 85%) | False flags (cap 2%) | Alerts real (pass 33.3%) | Rule + model: caught | Rule + model: false flags |
|---|---|---|---|---|---|
| Retrained on A + B, no feedback | 72.7% FAIL | 1.2% PASS | 94.1% PASS | 92.3% | 5.6% |
| Retrained on A + B, with analyst feedback | 79.5% FAIL | 1.2% PASS | 94.6% PASS | 94.2% | 5.6% |

**Champion / challenger:** the feedback model wins: the challenger catches 6.8 points more mules.

## Drift check (version 2 model against its training data)

Accounts your rule has not confirmed that had a complaint in the batch, compared with the same kind of accounts in the training data. PSI under 0.1 = stable; 0.1 to 0.25 = watch; 0.25 and above = act (retrain and compare). The synthetic batches come from the same patterns, so Stable is the expected answer here; the self-check tests that a real shift is caught.

### Test 1 (batch B)

| what                  |   psi | status   |
|:----------------------|------:|:---------|
| first_layer           | 0     | Stable   |
| share_cashed          | 0     | Stable   |
| same_day_share        | 0     | Stable   |
| slow_share            | 0     | Stable   |
| pass_through          | 0.012 | Stable   |
| linked_per_complaint  | 0.021 | Stable   |
| median_amount         | 0.036 | Stable   |
| days_open             | 0.041 | Stable   |
| recent_contact_change | 0     | Stable   |
| dormant_reactivated   | 0     | Stable   |
| opened_same_day       | 0.066 | Stable   |
| shared_links          | 0.008 | Stable   |
| shared_with_confirmed | 0     | Stable   |
| organised_scam_share  | 0.001 | Stable   |
| score                 | 0.043 | Stable   |

### Test 2 (batch C)

| what                  |   psi | status   |
|:----------------------|------:|:---------|
| first_layer           | 0.001 | Stable   |
| share_cashed          | 0     | Stable   |
| same_day_share        | 0     | Stable   |
| slow_share            | 0     | Stable   |
| pass_through          | 0.015 | Stable   |
| linked_per_complaint  | 0.009 | Stable   |
| median_amount         | 0.035 | Stable   |
| days_open             | 0.032 | Stable   |
| recent_contact_change | 0     | Stable   |
| dormant_reactivated   | 0     | Stable   |
| opened_same_day       | 0.139 | Watch    |
| shared_links          | 0.004 | Stable   |
| shared_with_confirmed | 0     | Stable   |
| organised_scam_share  | 0.007 | Stable   |
| score                 | 0.056 | Stable   |

## Thresholds

threshold_table.csv shows what each analyst line from 20 to 90 would give, for both versions.

Leads, not verdicts. Synthetic data: these figures show the method works, not how it would do on real data.
