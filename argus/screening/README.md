# ARGUS add-on: Sanctions screening

Synthetic customers screened against the public **UN Security Council Consolidated List**, the US Treasury **OFAC SDN and Consolidated (non-SDN) lists**, and India's **UAPA** lists published by the Ministry of Home Affairs (Fourth Schedule individual terrorists and First Schedule terrorist organisations), with tunable fuzzy name matching, a threshold trade-off chart and an alert review screen.

**This is a sandbox I designed, not live screening.** The list names are real public designations, downloaded from the official sites. Every customer is synthetic (IDs `SYN-C00001` onward), so the right answer for every alert is known and the matching can be tested fairly. Nothing is filed, frozen or reported anywhere. No bank, customer or NCRP data is used.

## What it shows

| Tab | What you do there |
|---|---|
| 📋 Lists | See each list loaded: entries, names with aliases, the list's own date, download time, official address and SHA-256 fingerprint. Screen any single name. |
| 🎚️ Threshold tuning | Slide the threshold and watch false positives fall as missed true hits rise. Turn the date-of-birth check on and off. See which disguises get through. Save a new threshold with your name and reason (logged). |
| 🔎 Alert review | For each alert, compare customer and list entry side by side, with the score parts. Clear as false positive or escalate, with a reason code and note. |
| 📈 Results | Your decisions against the hidden answer key: right escalations, true matches wrongly cleared, needless escalations, and true matches that never reached the queue. Download the review log. |
| ℹ️ How it works | The logic in plain words. |

It opens from the boxed **🛡️ Sanctions screening** section at the top of the ARGUS dashboard sidebar, or on its own with `ARGUS_Screening.bat` (http://127.0.0.1:8768).

## My design choices (the logic I own)

1. **Official sources only, with a fingerprint.** Each list file is kept with its address, download time and SHA-256, so the screened version can always be proved. Vessels and aircraft are left out: this is customer screening.
2. **Clean names the same way on both sides.** Accents, punctuation, titles (Mr, Dr, Shri), particles (Al, Ul) and company legal words (Pvt, Ltd, Trading) are removed. Spelling families (Mohammed, Muhammad, Mohd) become one form. The lists are in `config/settings.json`, so every rule is visible and changeable.
3. **Word-by-word matching.** Each word is paired with its closest word on the other side (Jaro-Winkler). Word pairs below 0.80 count as different words, so a shared surname alone does not make an alert. Extra words lower the score. This catches swapped order and dropped middle names. A whole-name check with spaces removed backs it up for joined or split words.
4. **Weak aliases left out by default.** Single-word or low-quality aliases (as the UN itself marks them) would flood the queue; the setting can turn them back on.
5. **Date of birth as a second identifier.** Optional: minus 15 points when both birth years are known and differ by more than a year. The chart shows the false positives it removes.
6. **Blocking, with its cost shown.** For speed, a customer is compared only with list names sharing a sound key. Any true match that blocking left out is recorded and shown, because no threshold can catch it.
7. **A threshold change is a model change.** It needs a name and a reason, and goes in `config/threshold_log.csv`.
8. **The answer key stays hidden during review**, so it cannot steer the decisions.

## The synthetic customers

About 560 customers: clean people and companies (made-up Indian names), **namesakes** (same name as a listed person, different birth year: not a match), **shared-word lookalikes** (not a match), and listed parties in disguise: spelling slips, swapped order, dropped middle name, transliteration, an alias, an initial, two changes at once, a company with "Pvt Ltd" added, plus a few exact copies. A guard refuses any customer file whose IDs are not `SYN-C…`, that carries NCRP or account columns, or that holds long numbers.

## When the lists update

- **Automatically when ARGUS starts:** `ARGUS_Dashboard.bat` (and `ARGUS_Screening.bat`) checks the age of the lists in use. If they are more than 24 hours old, it downloads all five again in a minimised window and re-screens the same customers, while the dashboard opens as usual. There is no fixed-time scheduled job.
- **On demand:** press **🔄 Update lists now** on the Lists tab, or run `python update_lists.py`.
- **Safety rule:** the new lists replace the old ones only if every list that loaded last time loads again (UN and OFAC SDN always), and no list shrinks by more than 20%. Otherwise the previous lists stay in use, nothing is re-screened, and the Lists tab shows why. After a failed try, the start-up check waits 3 hours before trying again.
- **What changed:** the Lists tab shows each list's last-updated time and the entries added and removed since the previous update. The customers stay the same across updates; a true match whose entry is delisted becomes "no match".
- An update changes the snapshot files in `data/`, so GitHub Desktop shows them as changed. They are public lists and can be committed with your next Argus change.

## Run it

From Anaconda Prompt, in `argus\screening`:

```
python update_lists.py       # downloads the five public lists (needs internet) and screens the customers
                             # (the same as: python fetch_lists.py, then python build_screening.py)
python check_screening.py    # 8 checks, including the real-data check
python -m pytest tests -q    # unit tests (no internet needed)
```

Then double-click `ARGUS_Screening.bat`, or start the ARGUS dashboard and use the box at the top of the sidebar.

## Files

| File | What it is |
|---|---|
| `fetch_lists.py` | Downloads and reads the UN XML, OFAC CSVs and MHA pages and PDF; writes `data/watchlist.csv.gz` and `data/sources.json` |
| `customers.py` | Synthetic customers, answer key and the synthetic-only guard |
| `matcher.py` | Name cleaning, scoring, date-of-birth check, blocking |
| `update_lists.py` | Download and re-screen in one step; used at ARGUS start-up (if lists are over 24 hours old) and by the Update lists now button |
| `build_screening.py` | Screens every customer; writes `data/customers.csv`, `answer_key.csv`, `screening_pairs.csv`, `build_log.json` |
| `analysis.py` | Threshold trade-off and reviewer results |
| `screening_app.py` | The five-tab app |
| `check_screening.py` | Checks before any commit |
| `config/settings.json` | Every matching rule and the live threshold |
| `docs/SCREENING_SOP.md` | Step-by-step operating procedure (also as Word) |

Raw downloads (`data/raw/`) and your review log (`data/review_log.csv`) stay on your laptop and are never committed.

## Sources

- UN Security Council Consolidated List: https://scsanctions.un.org/resources/xml/en/consolidated.xml
- OFAC SDN and Consolidated lists: https://www.treasury.gov/ofac/downloads/ (sdn.csv, alt.csv; consolidated/cons_prim.csv, cons_alt.csv)
- MHA, individuals in the Fourth Schedule of UAPA: https://www.mha.gov.in/individuals-terrorists-fourth-schedule-unlawful-activities-prevention-act
- MHA, organisations in the First Schedule of UAPA: linked from https://www.mha.gov.in/counter-terrorism-counter-radicalization-division

The exact download date and fingerprint of the snapshot in this repo are in `data/sources.json`. The UN site hands the XML to its own Azure file store, and Treasury serves the OFAC files from its Sanctions List Service store on Amazon (US-government region); only those host names are recorded, never the time-limited links.

## What it does not do

- It does not screen real customers or payments, and it is not a replacement for a licensed screening system.
- It does not decide: an alert is a lead for a reviewer. Escalated alerts would go to the Principal Officer or MLRO.
- It does not freeze, block, file or report anything.
- Name screening falls unevenly on common names. That is why the date-of-birth check, reason codes and the false-positive chart are part of the design, not extras.

---

*Built by Surojit S Pal, CAMS, as an add-on to [ARGUS](../README.md). Logic, thresholds and controls are mine; the code was written with Claude. MIT licence.*
