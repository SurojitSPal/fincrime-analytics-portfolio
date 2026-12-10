"""
ARGUS Phase 6 - self-check for the district map logic. No database needed.

Run from the argus/app folder:
    python check_district_map.py

It builds a tiny made-up dataset (9 synthetic complaints, 3 synthetic
accounts), runs the counting and name-matching code from district_map.py
on it, and compares every answer with the answer worked out by hand.
Each check prints PASS or FAIL. The last line says whether all passed.

Nothing here is real data. All names and amounts are invented.
"""
from datetime import date
from pathlib import Path

import pandas as pd

import district_map as dm

HERE = Path(__file__).resolve().parent
failures = []


def check(what, got, expected):
    ok = got == expected
    print(f"{'PASS' if ok else 'FAIL'}  {what}" + ("" if ok else f"\n      got {got!r}, expected {expected!r}"))
    if not ok:
        failures.append(what)


# --- Synthetic sample -------------------------------------------------------
complaints = pd.DataFrame([
    # id,        date,          state,          district,          amount
    ("TST0001", "2026-01-05", "Tamil Nadu",   "Chennai",          10000.00),
    ("TST0002", "2026-01-20", "Tamil Nadu",   "Chennai",          25000.00),
    ("TST0003", "2026-02-11", "Karnataka",    "Bengaluru Urban",  40000.00),
    ("TST0004", "2026-02-15", "Telangana",    "Hyderabad",         5000.00),
    ("TST0005", "2026-03-01", "Kerala",       "Pune",             12000.00),   # wrong state on purpose
    ("TST0006", "2026-03-09", "Nowhere",      "Atlantis",          8000.00),   # not a real district
    ("TST0007", "2026-03-20", "Maharashtra",  None,                3000.00),   # district missing
    ("TST0008", "2026-04-02", "Delhi",        "New Delhi",        50000.00),
    ("TST0009", "2026-04-03", "tamil nadu",   " chennai ",         1000.00),   # same place, messy spelling
], columns=["complaint_id", "reported_date", "victim_state", "victim_district",
            "total_amount_lost"])

channels = pd.DataFrame([
    ("TST0001", "upi"), ("TST0002", "upi"), ("TST0002", "imps"), ("TST0003", "neft"),
    ("TST0004", "upi"), ("TST0005", "imps"), ("TST0006", "upi"), ("TST0007", "card"),
    ("TST0008", "rtgs"), ("TST0009", "upi"),
], columns=["complaint_id", "channel"])

# Flagged accounts and the complaints whose money trail they appear in.
hub_links = pd.DataFrame([
    ("SYNHUB01", "TST0001"), ("SYNHUB01", "TST0002"), ("SYNHUB01", "TST0003"),
    ("SYNHUB01", "TST0008"),
    ("SYNHUB02", "TST0002"),
    ("SYNHUB03", "TST0004"),
], columns=["account_id", "complaint_id"])

# --- 1. Names ---------------------------------------------------------------
check("normalise squeezes spaces and case", dm.normalise("  Bengaluru   URBAN "), "bengaluru urban")
check("normalise treats & as 'and'", dm.normalise("Andaman & Nicobar"), "andaman and nicobar")
check("normalise turns a missing value into ''", dm.normalise(None), "")

# --- 2. Matching to the map -------------------------------------------------
geo = dm.load_map(HERE / "geo" / "india_districts_2011.geojson")
state_alias, district_alias = dm.load_aliases(HERE / "geo" / "district_name_aliases.csv")
check("map file has 641 districts", len(geo["features"]), 641)

clean = dm.clean_places(complaints)
places = clean[["victim_state", "victim_district"]].drop_duplicates()
m = dm.match_to_map(places, geo, state_alias, district_alias).set_index("victim_district")

check("Chennai matches directly", m.loc["Chennai", "match_status"], dm.MATCH_EXACT)
check("Bengaluru Urban matches via the renamed list",
      (m.loc["Bengaluru Urban", "match_status"], m.loc["Bengaluru Urban", "map_district"]),
      (dm.MATCH_RENAMED, "Bangalore"))
check("Hyderabad (Telangana) matches the 2011 Andhra Pradesh outline",
      m.loc["Hyderabad", "map_state"], "Andhra Pradesh")
check("Pune with the wrong state still matches on its unique name",
      m.loc["Pune", "match_status"], dm.MATCH_DISTRICT_ONLY)
check("Atlantis is reported as not on the map", m.loc["Atlantis", "match_status"], dm.MATCH_NONE)
check("missing district is kept and labelled", m.loc[dm.NOT_RECORDED, "match_status"], dm.MATCH_BLANK)
check("New Delhi (Delhi) matches via the state list", m.loc["New Delhi", "map_state"], "NCT of Delhi")

# --- 3. Counting ------------------------------------------------------------
s = dm.district_summary(clean, hub_links).set_index("victim_district")
check("Chennai: 3 complaints (messy ' chennai ' folded in)", int(s.loc["Chennai", "complaints"]), 3)
check("Chennai: amount 10,000 + 25,000 + 1,000", float(s.loc["Chennai", "reported_amount"]), 36000.0)
check("one row per place (7) after tidying spellings", len(s), 7)
check("Chennai: 2 distinct flagged accounts (SYNHUB01, SYNHUB02)",
      int(s.loc["Chennai", "flagged_accounts"]), 2)
check("Chennai: 2 of its complaints touch a flagged account",
      int(s.loc["Chennai", "complaints_linked"]), 2)
check("Atlantis: no flagged account", int(s.loc["Atlantis", "flagged_accounts"]), 0)
check("SYNHUB01 counted once in each of its 3 districts",
      int(s["flagged_accounts"].sum()), 5)   # Chennai 2 + Bengaluru 1 + Hyderabad 1 + New Delhi 1
check("total complaints unchanged by matching", int(s["complaints"].sum()), 9)

# --- 4. Filters -------------------------------------------------------------
f = dm.filter_complaints(clean, channels, date(2026, 2, 1), date(2026, 3, 31))
check("date filter Feb-Mar keeps 5 complaints", len(f), 5)
f = dm.filter_complaints(clean, channels, chosen_channels=["imps"])
check("channel filter 'imps' keeps TST0002 and TST0005",
      sorted(f["complaint_id"]), ["TST0002", "TST0005"])
f = dm.filter_complaints(clean, channels, states=["Tamil Nadu"])
check("state filter keeps the 3 Tamil Nadu complaints", len(f), 3)
f = dm.filter_complaints(clean, channels)
check("no filter keeps everything", len(f), 9)

# --- 5. Reach ---------------------------------------------------------------
r = dm.hub_reach(clean, hub_links).set_index("account_id")
check("SYNHUB01 reaches 3 districts in 3 states",
      (int(r.loc["SYNHUB01", "districts"]), int(r.loc["SYNHUB01", "states"])), (3, 3))
check("SYNHUB01 is listed first", dm.hub_reach(clean, hub_links).iloc[0]["account_id"], "SYNHUB01")

print()
print("ALL CHECKS PASSED" if not failures else f"{len(failures)} CHECK(S) FAILED")
raise SystemExit(1 if failures else 0)
