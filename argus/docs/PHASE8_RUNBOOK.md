# ARGUS Phase 8 runbook: AI risk score (add-on 1), version 2

Synthetic data only in the repo. Investigative leads, never verdicts.
Status 2026-12-11: version 2 built and tested by Claude in a cloud copy (Postgres 16, Python 3.13, scikit-learn 1.10, Streamlit 1.68) on top of the Phase 6 and 7 code, on fictional data only. NOT yet run on your PC, NOT pushed.

**Version 2 (your "Add all six", 11 Dec 2026)** adds: (1) account-opening and contact-change signals from a new account profile file, (2) shared device, mobile or IP links, (3) fraud type, (4) monthly retraining on the analysts' decisions, (5) a monthly drift check, (6) a champion/challenger test before any new model replaces the current one. Your exclusions, bands and pass marks are unchanged.

**Your link rule (your choice, "Add the rule", 11 Dec 2026):** an account that shares a device, mobile number or IP with **2 or more confirmed mules** goes to Analyst review whatever its score. Its reasons start with "LINK RULE" and its score is not changed. Setting `link_rule_min_confirmed` (0 switches it off). **The gain below is on fictional data that I built with mule groups sharing devices, so it needs real data to confirm.**

## What Phase 8 adds

A learning **risk score from 0 to 100** for every account your label rule has not confirmed yet, with the **reasons** behind each score, and a two-stage review:

- **Stage 1, the model.** Accounts are put in bands by their score. Accounts at **60 or above** go to an analyst, and so does any account your link rule picks out.
- **Stage 2, the analyst.** The analyst ticks a 5-point checklist in Excel. A rating of **60% or more** sends the account for **deeper investigation**. Below 60% it is closed at analyst review, with a note.

Accounts your label rule already confirms are not scored: they go straight to "Rule-confirmed: investigate". The score is an early warning for the rest.

Everything is recorded: who trained, scored, reviewed, compared, approved a new model and checked drift, on which batches, with which settings, plus a separate hash chain so any later change is detected.

## How I read your decisions

| You said | What it means in Phase 8 |
|---|---|
| Hubs with 3+ complaints, accounts with 2+ layer-1 complaints, accounts linked to 2+ hubs | Your **label rule**. It decides which accounts count as "confirmed mules" when the model learns. Settings `label_hub_min_complaints` 3, `label_layer1_min_complaints` 2, `label_min_hubs_linked` 2. |
| Use everything except name, gender, region and similar | The model uses money behaviour, account profile facts (age of account, contact changes, dormancy, shared device or phone) and fraud type. The full list of what is left out, and why, is below; you confirmed it on 11 Dec 2026. |
| Add all six (11 Dec 2026) | Version 2, as above. |
| Above 60% goes to analyst; analyst 60% goes deeper | Two stages: model score 60+ goes to an analyst; analyst rating 60%+ goes to deeper investigation. |
| Keep the figures you specified | The bands and pass marks below are my recommended figures, written into `app\config\ai_risk_settings.csv`. |

## The bands and pass marks (my recommendation, and why)

| Score | Band | What happens | Why |
|---|---|---|---|
| under 40 | Cleared | 2% picked at random for a quality check | Most accounts land here. The random check tells you whether the model is missing mules without reviewing everything. |
| 40 to 59 | Watchlist | No analyst yet; re-scored when new data arrives | Too weak to spend analyst time on, too strong to forget. Mule behaviour often shows up a week later. |
| 60 to 79 | Analyst review | Analyst checklist within the normal cycle | On test data, 84 to 98% of accounts here were real mules. |
| 80 and above | Priority (same day) | Same-day analyst review, then freeze decision | On test data every account at 80+ was a real mule. Money moves within hours, so these cannot wait. |

**Analyst stage at 60%:** 3 of the 5 checks. It means the analyst found more than one kind of evidence (for example money left fast and the account is linked to several victims). Lower than that, one odd fact could escalate a genuine customer. Higher, and you need near-certainty before an investigation even starts, which is too late for mule work.

**Pass marks:**

| Measure | Pass mark | Why |
|---|---|---|
| False flags (genuine accounts sent to an analyst) | at most 2% of genuine accounts, target 1% | Each false flag is a genuine customer whose account may be looked at or frozen, and an hour of analyst time. Your 5% would mean, at 10,000 genuine accounts, 500 wrong cases a cycle. Tuned TM systems in good banks aim for 1-2% at the account level. |
| Alerts that are real mules (precision) | at least 1 in 3 (33.3%) | Below 1 in 3, analysts stop trusting the queue and rubber-stamp it. Rule-based TM often runs at 1 in 20 or worse; a learning model should do much better. |
| Known mules caught (recall) | at least 85%, target 90% | Missing a mule means victims keep paying into it. Not 100%, because chasing the last few mules floods the queue with genuine accounts. |

## What the model is NOT allowed to use

Confirmed by you on 11 Dec 2026 ("Exclusions are fine"). Each item is in `EXCLUDED` in `app\ai_risk_score.py`.

| Column or trait | Why it is left out |
|---|---|
| Name, gender, age, religion, caste, language, occupation | Personal traits. Using them would be unfair to customers and is not a sign of mule behaviour by itself. (The NCRP dump does not carry most of them; if a KYC file is ever added, they stay out.) |
| State, District, Police station | Region. Scores would follow where victims live, not what the account does. |
| PIN code, IFSC, bank name | Stand-ins for region and branch. A model can learn "this branch is bad" and then flag every customer of that branch. |
| Account number, UTR, card number | Identifiers, not behaviour. Already fingerprinted or dropped by the Phase 7 loader. |
| Action Taken by | Who acted (API or Manual) says something about the bank, not the account. |
| Payment mode, Modus operandi | Allowed, but not used: in the NCRP dump they mostly repeat the fraud type. |
| Any other column in the account profile file (customer name, gender, date of birth, address, branch and so on) | The profile loader drops every column it does not need **before anything is stored**, and says which ones it dropped. |

Fraud type is used in version 2 only as "share of the account's complaints that are organised scams". Which types count is in `app\config\ai_fraud_type_groups.csv` (Investment/Trading and Digital Arrest are marked Y). Yours to change.

**What it uses (14 signals).**
- Money behaviour (from the NCRP dump): how much of what came in was sent straight on; share cashed out by ATM or AePS; lowest layer where the account appears; how fast money left (same day, 2+ days later); how many other accounts are in the same complaints; typical amount arriving.
- Account profile (new file, version 2): days the account had been open at its first complaint; a mobile or email change in the 30 days before; woken from dormant in the 90 days before; other complaint accounts opened the same day; other accounts sharing its device, mobile or IP; confirmed mules sharing its device, mobile or IP.
- Fraud type: share of its complaints that are organised scams.

A device, mobile or IP shared by more than 25 accounts (public Wi-Fi, an office) is ignored. An account with no profile is scored as average on the profile signals, so a missing profile neither raises nor lowers its score. The device, mobile and IP are stored only as fingerprints, like account numbers.

## Test results (fictional data, 24 weeks, 4,000 complaints)

Trained on weeks 1-12. Tested on accounts that first appear in weeks 13-18 (test 1) and 19-24 (test 2), so no tested account was seen in training. Full report: `ml\validation\validation_report.md`.

**The model stage, on the accounts your rule has not confirmed** (sent to an analyst = score 60+, or the link rule):

| | Test 1 v1 | Test 1 v2 | Test 1 v2 + link rule | Test 2 v1 | Test 2 v2 | Test 2 v2 + link rule | Pass mark |
|---|---|---|---|---|---|---|---|
| Mules caught | 49.0% | 53.1% | **79.6%** | 46.6% | 51.1% | **75.0%** | at least 85% |
| False flags | 0.6% | 0.0% | 0.0% | 2.5% | 0.9% | 0.9% | at most 2% |
| Alerts that are real mules | 96.0% | 100% | 100% | 83.7% | 93.8% | 95.7% | at least 33.3% |

**Argus as a whole** (your rule plus the model stage, all new accounts), as delivered with the link rule: mules caught **93.2%** (test 1) and **92.9%** (test 2), up from 83.1% and 84.8% in version 1.

**With one month of analyst feedback** (analysts' decisions on the test 1 queue, 1 in 10 wrong on purpose, model retrained on weeks 1-18, tested on weeks 19-24, link rule on): the model stage catches **79.5%** (72.7% without feedback), false flags 1.2%; Argus as a whole catches **94.2%**.

What this says:

1. **Argus as a whole passes 85% comfortably (about 93%), and the model stage reaches 75-80%, still short of 85% on its own.** Every result meets your false-flag cap and precision mark.
2. **The link rule did most of the lift.** It sent 26 (test 1) and 21 (test 2) extra accounts to an analyst, and every one was a real mule in the fictional data. It also caught 19 of the 29 and 13 of the 22 mules that show no money movement at all, which the score alone missed. **Caution: I built the fictional data with mule groups sharing devices, so this result is partly how I made the data. Real data will tell how strong it is.**
3. False flags fell. Test 2 was 2.5% in version 1 (over your cap); version 2 is 0.9%.
4. The score alone (without the link rule) catches 51-53%, and 59% with feedback. It learns from your label rule, which only confirms mules that moved money, so it learns mostly money patterns. Each month of analyst decisions teaches it more.
5. I also tried telling the model to treat mules and genuine accounts as equally important ("balanced"). It caught 60-71% but test 2's false flags rose to 3.1%, over your cap, so it stays off.
6. Analyst workload: in the full fictional database the queue grew from 171 to 237 accounts (67 added by the link rule). Plan analyst time for that.
7. Your label rule itself flags genuine accounts (4.4-6.9% of genuine accounts in the test data, mostly merchants and genuine sellers with several disputes). That is outside the model, and it is why "rule + model" false flags are 5-7%.
8. Champion/challenger: on both tests version 2 beats version 1 by your rule (4.1 and 4.5 points more mules caught, no pass mark lost). The feedback model beats the one without feedback by 6.8 points.
9. Drift: batches B and C are Stable against the training data (one Watch: accounts opened the same day, in test 2). The self-check proves a real shift and a new fraud type are both caught.

## The new files, in plain words

| File (inside the repo) | What it does |
|---|---|
| `argus/app/ai_risk_score.py` | The rules: label rule, signals, training, scoring, reasons, bands, analyst rating, measuring. No database code. |
| `argus/app/config/ai_risk_settings.csv` | Every setting, with its meaning. Edit in Excel or Notepad. |
| `argus/app/config/ai_analyst_checklist.csv` | The 5 analyst checks, 20 points each. |
| `argus/app/config/ai_fraud_type_groups.csv` | Version 2: which fraud types count as organised scams (Y/N, with the reason). |
| `argus/ingest/load_account_profile.py` | Version 2: loads the account profile file (opening date, contact changes, dormancy, device, mobile, IP). Drops every other column. Account number, device, mobile and IP are stored as fingerprints only. Maker-checker like the NCRP loader. |
| `argus/app/pages/4_AI_risk_score.py` | The new page (read-only): queue, analyst reviews, how the score works, run history. |
| `argus/sql/schema_phase8.sql` | Five new tables: runs, scores, reviews, AI audit chain, account profiles. Run once as the postgres user (step 5). |
| `argus/ml/ml_common.py` | Shared helpers for the scripts below. |
| `argus/ml/check_ai_risk_score.py` | Self-check: 40 checks, no database needed. |
| `argus/ml/train_risk_model.py` | Learns from approved batches (and, with `--feedback`, the analysts' decisions), saves the model as a small text file. If a current model exists, the new one is saved as the challenger. |
| `argus/ml/compare_models.py` | Version 2: champion/challenger. Tests both models on the same accounts and, with a second person's approval, replaces the current model. |
| `argus/ml/drift_check.py` | Version 2: monthly check that new data still looks like the training data. |
| `argus/ml/score_accounts.py` | Scores accounts, makes the analyst queue in Excel. |
| `argus/ml/record_reviews.py` | Reads the filled Excel queue and records the analysts' decisions. |
| `argus/ml/verify_ai_chain.py` | Checks that no model, score, review, comparison or drift check was changed afterwards. |
| `argus/ml/validate_risk_model.py` | Tests version 1 and version 2, the feedback loop and the drift check against the fictional answer key (fictional data only). |
| `argus/generator/generate_ml_data.py` | Makes 3 fictional NCRP dumps (24 weeks), the fictional account profile file and the answer key. |
| `argus/docs/PHASE8_RUNBOOK.md` | This file. |

Nothing in Phases 1-7 is changed.

## Step 1. Copy the files into your repo

1. Unzip `argus_phase8.zip`.
2. Copy its `argus` folder onto `C:\Users\Administrator\Documents\GitHub\fincrime-analytics-portfolio`.
3. If Windows says a file already exists, stop and tell me which one.

## Step 2. Check scikit-learn is installed

In **Anaconda Prompt**:

```
python -c "import sklearn, openpyxl, tabulate; print(sklearn.__version__)"
```

If it prints a version number, go on. If it says `No module named ...`:

```
pip install scikit-learn openpyxl tabulate
```

(Anaconda usually has scikit-learn already. It is the standard library for this kind of model.)

## Step 3. Run the self-check (no database needed)

```
cd C:\Users\Administrator\Documents\GitHub\fincrime-analytics-portfolio\argus\ml
python check_ai_risk_score.py
```

It must end with `ALL CHECKS PASSED` (40 checks).

## Step 4. Make the fictional data and test the model

```
cd ..\generator
python generate_ml_data.py
cd ..\ml
python validate_risk_model.py
```

The first makes `argus\data\synthetic_ml_batch_A.xlsx`, `_B`, `_C`, `synthetic_ml_accounts.xlsx` (the fictional account profiles) and `synthetic_ml_truth.csv` (the answer key; never load it into the database). The second prints the test report and saves it in `argus\ml\validation\`. Your figures should match the tables above. It saves nothing over your models.

## Step 5. Load and approve the three batches

First time only: create the Phase 8 tables (Phase 7's must already exist). It asks for your postgres password (nothing shows while you type).

```
"C:\Program Files\PostgreSQL\18\bin\psql" -U postgres -d argus -f ..\sql\schema_phase8.sql
```

The scripts run as `argus_maker`, which may not create tables or approve batches (Phase 5 segregation of duties).

```
cd ..\ingest
python load_ncrp_dump.py ..\data\synthetic_ml_batch_A.xlsx
python load_ncrp_dump.py ..\data\synthetic_ml_batch_B.xlsx
python load_ncrp_dump.py ..\data\synthetic_ml_batch_C.xlsx
python load_account_profile.py ..\data\synthetic_ml_accounts.xlsx
```

Approve all four in the Phase 5 governance page, as in Phase 7 (the profile batch is named `PROF_...`; if the page does not list it, tell me). The model only learns from and scores **approved** batches. (For a quick look before approval, add `--include-pending` to steps 6 and 7.)

## Step 6. Train

```
cd ..\ml
python train_risk_model.py
```

It prints what the model learned, in plain words, and saves `ml\models\current_model.json`. A positive weight means "the more of this, the higher the score". `pass_through` should be the biggest; `shared_links` and `days_open` should also show (a younger account scores higher).

## Step 7. Score

```
python score_accounts.py
```

It prints how many accounts are in each band and writes two files in `argus\reports\`:
- `ai_scores_SCORE_....csv`: every account, score, band and reasons.
- `ai_review_queue_SCORE_....xlsx`: the analyst queue (priority, analyst review, accounts sent by your link rule, and the 2% quality sample). The `why_in_queue` column says which.

## Step 8. Review in Excel and record

Open the queue file. For each account, put `Y` under each check that holds (C1-C5, explained on the Checklist sheet), your ID under `analyst_id`, and a note. Save and close. Then:

```
python record_reviews.py ..\reports\ai_review_queue_SCORE_....xlsx
```

(Type the real file name.) It prints how many go for deeper investigation. An account closed **without a note** is not recorded: a closure always needs a reason. Running it twice does not record anything twice.

## Step 9. Check the audit chain

```
python verify_ai_chain.py
```

It must say `AI audit chain intact` and `Content checks passed`. If anyone changes a score, a review, a comparison or a drift result in the database later, this says `PROBLEM` and names the run.

## Step 10. Open the page

```
cd ..\app
streamlit run app.py
```

Pick **AI risk score** on the left. Tabs: Queue, Analyst reviews, How the score works, Run history (with the latest drift check and champion/challenger decision at the top).

## Every month (version 2)

After the month's dumps and profile file are loaded and approved:

```
cd C:\Users\Administrator\Documents\GitHub\fincrime-analytics-portfolio\argus\ml
python drift_check.py
python train_risk_model.py --feedback --hold-back-days 84
python compare_models.py
```

1. **Drift check.** Stable: nothing to do. Watch: note it. Act: the new data has moved; the retrain and comparison below are what answers it. Keep using the current model meanwhile.
2. **Retrain with feedback.** Learns from the label rule and every analyst decision so far (an analyst's decision overrides the rule's label for that account). `--hold-back-days 84` leaves the newest 12 weeks out of training, so the comparison can test on accounts the new model has never seen. It is saved as the **challenger**; the current model is not touched.
3. **Compare.** Both models score the same accounts: those first seen in the 6 weeks after training ended, with 6 more weeks for the outcome to show. Outcome = the analyst's decision, else confirmed later by your label rule, else "no sign so far". If either model flags accounts with no outcome yet, they are set aside for both and listed in `reports\ai_compare_..._to_review.xlsx`. If that is more than 1 in 10 of the flagged accounts, there is no decision yet: analysts fill in that file like a review queue, you record it with `record_reviews.py`, and run `compare_models.py` again.
4. **Promote** only if it says "the challenger wins", and only with a second person's approval:

```
python compare_models.py --promote --approved-by <their name>
```

It refuses if the approver is the person running it, or if the challenger does not win. The old model is kept as `ml\models\retired_<version>.json`. Then score as in step 7 and run `verify_ai_chain.py`.

**The rule for replacing a model** (setting `challenger_min_gain_pts`, 1): the challenger must meet your false-flag cap and precision mark, must not fail any pass mark the current model meets, and must catch at least 1 point more mules (or as many, with at least 1 point fewer false flags).

**Read catch rates with care on any file without an answer key.** Mules nobody has found yet count as "no sign so far", not as missed, so without an answer key the catch rate looks better than it is. The 2% random quality check of cleared accounts is what finds the missed ones; record those reviews too.

## Every setting, in plain words (`app\config\ai_risk_settings.csv`)

| Setting | Value | Meaning |
|---|---|---|
| label_hub_min_complaints | 3 | An account in this many complaints counts as a confirmed mule (hub). |
| label_layer1_min_complaints | 2 | An account that is the first account the victim paid in this many complaints counts as confirmed. |
| label_min_hubs_linked | 2 | An account that sent money to or received from this many different hubs counts as confirmed. |
| band_watch_from | 40 | Score where the watchlist starts. |
| band_analyst_from | 60 | Score where an analyst looks. |
| band_priority_from | 80 | Score for same-day review. |
| qa_sample_pct | 2 | Percent of cleared accounts picked at random for a quality check. |
| analyst_escalate_from | 60 | Analyst rating (%) for deeper investigation. |
| pass_max_false_flag_pct | 2 | Most genuine accounts (%) that may reach an analyst. |
| target_false_flag_pct | 1 | What to aim for. |
| pass_min_alert_precision_pct | 33.3 | Least share of analyst alerts that must be real mules. |
| pass_min_recall_pct | 85 | Least share of known mules the system must catch. |
| target_recall_pct | 90 | What to aim for. |
| link_max_group_size | 25 | A device, mobile or IP shared by more accounts than this is ignored as a link (public Wi-Fi, an office). |
| drift_psi_watch | 0.1 | Drift: a shift this big marks a signal Watch. |
| drift_psi_act | 0.25 | Drift: a shift this big marks it Act: retrain and compare. |
| drift_new_type_pct | 5 | Drift: a fraud type the model never saw that is this percent of new complaints marks Act. |
| challenger_min_gain_pts | 1 | Points of catch rate (or of fewer false flags) a new model must gain to replace the current one. |
| feedback_months | 1 | How often to retrain with the analysts' decisions. |
| link_rule_min_confirmed | 2 | Your link rule: an account sharing a device, mobile or IP with this many confirmed mules goes to an analyst whatever its score. 0 switches it off. |

PSI (population stability index) is the usual drift measure in model risk management: under 0.1 the mix is the same, 0.1-0.25 it has moved a little, 0.25+ it has moved enough that the model may no longer fit.

If you change a setting, train and score again: the run record keeps which settings each run used.

## Data used: synthetic only

Everything in this runbook runs on the **fictional** NCRP dumps and the fictional account profile file made by `argus/generator/generate_ml_data.py`. It follows `docs/DATA-GOVERNANCE.md` at the repository root: no real customer, complaint, account or transaction data is loaded into, committed to or described in this repository. Notes:
1. The account profile file has these columns (any others are dropped): Account Number, Account Open Date, Last Mobile Change Date, Last Email Change Date, Reactivated From Dormant Date, Device ID, Mobile Number, IP Address. Only Account Number and Account Open Date are required; a blank column just leaves that signal neutral. To test a new layout, make another fictional file with the generator.
2. Step 4 (validate) needs the generator's answer key. On a fictional file made without one, use the analyst outcomes, the 2% quality sample and the monthly comparison to measure the model over time.
3. Push only code, docs and the fictional seed files listed below. Model files, reports and validation output stay on the laptop (`ml\models\`, `argus\reports\`, `ml\validation\` are not pushed).
4. Never switch models by copying files by hand: use the monthly routine, so every switch has a comparison, a second approver and an audit entry.

## Push (fictional data only)

Push these: everything in the table "The new files" above. Do not push `argus\data\`, `ml\models\`, `argus\reports\`, `ml\validation\` or `ingest\.env`. Everything pushed is synthetic, as `docs/DATA-GOVERNANCE.md` requires.

## If something goes wrong

- **"Missing database table(s)"**, **"table does not exist yet"** or **`permission denied for table ai_...`**: run the create-table command in step 5 again; it re-applies the permissions and changes no data.
- **"Only N accounts on one side"**: the training data is too small, or your label rule confirms almost none or almost all. Load more batches.
- **The page says it cannot read the AI tables**: run the create-table command in step 5; it also lets the app read them.
- **`PROBLEM` from verify_ai_chain**: stop and send me the output. Do not re-score until it is explained.
- **"No accounts to compare on"**: the challenger was trained on all the data. Train it again with `--hold-back-days 84`.
- **"This model file has no reference data"** from the drift check: the current model was trained before version 2. Train once (step 6) and the drift check works from then on.
- **"Note: no account profiles found"**: the profile file is not loaded or not approved yet. Scores still work; the profile signals count as neutral.

## Open questions (yours to decide)

1. **A richer fictional account profile file.** Version 2 can use every column listed under "Data used: synthetic only". Should the generator add more varied opening dates and mobile changes, so those signals are tested harder?
2. **Main audit log.** The account profile loader writes to the main `audit_log` through `governance/audit_chain.py`. The model runs keep their own hash chain (`verify_ai_chain.py`). Should they go into the main log too? That would need new event types in the Phase 5 rules.
3. **Link rule threshold.** The rule is on at 2 confirmed mules. The fictional data was built with mule groups sharing devices, so the next test is a fictional run with weaker device sharing; if few link-rule accounts then go for deeper investigation, raise the setting to 3.

## Questions to be able to answer unaided

1. Why a simple model and not a more complex one? (A simple, explainable model was chosen so every score comes with its reasons, and a regulator or auditor can follow it. No complex model was tested against it.)
2. Why are rule-confirmed accounts not scored? (They are already confirmed. The score is for the accounts your rule has not caught yet.)
3. Why do some mules score low? (They show no money movement in the dump, and the model learns from your rule, which only confirms mules that moved money. The link rule catches many of them; analyst feedback each month teaches the model the rest.)
4. Who decides? (Always the analyst. The score only decides the order of the queue.)
5. How do you know nobody changed a score? (The AI audit chain: `verify_ai_chain.py`.)
6. How do you stop a worse model going live? (Champion/challenger: a new model must beat the current one on the same unseen accounts by a written rule, and a second person approves the switch. Both are recorded.)
7. How do you know the model still fits? (The monthly drift check with PSI, and the 2% quality sample.)
8. Why is fraud type used but not region? (Fraud type describes the scheme the money came from; region describes where the victim lives. One is about the account's role, the other would only make scores follow geography.)
9. Why is there a link rule beside the model? (Mule groups often run many accounts from one phone or device. The rule catches mules that have not moved money yet, which the score cannot see. It only sends the account to an analyst; the analyst decides.)
