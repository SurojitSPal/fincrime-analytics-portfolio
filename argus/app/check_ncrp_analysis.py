"""
ARGUS Phase 7 - self-check for the NCRP analysis rules. No database needed.

Run from the argus/app folder:
    python check_ncrp_analysis.py

It builds 6 made-up complaints (12 rows, 4 made-up accounts) by hand, runs
every rule in ncrp_analysis.py on them, and compares each answer with the
answer worked out on paper (written next to each check).
Nothing here is real data.
"""
from datetime import date, datetime

import pandas as pd

import ncrp_analysis as na

failures = []


def check(what, got, expected):
    ok = got == expected
    print(f"{'PASS' if ok else 'FAIL'}  {what}" + ("" if ok else f"\n      got {got!r}, expected {expected!r}"))
    if not ok:
        failures.append(what)


T = datetime
B1, B2, B3 = "SYNB0000001", "SYNB0000002", "SYNB0000003"
cols = ["ack_no", "fraud_type", "transaction_date", "complaint_date", "reported_at", "state",
        "district", "account_key", "account_last4", "utr_key", "layer", "transaction_amount",
        "disputed_amount", "action", "to_account_key", "to_utr_key", "to_amount",
        "action_taken_at", "action_by", "ifsc"]
rows = pd.DataFrame([
    # A: held at layer 1 by API after 30 minutes
    ("A", "UPI", date(2026, 3, 2), date(2026, 3, 2), T(2026, 3, 2, 10, 0), "Tamil Nadu", "Chennai",
     "K1", "0001", "UA", 1, 10000.0, 10000.0, "Transaction put on hold", None, None, None,
     T(2026, 3, 2, 10, 30), "API", B1),
    # B: K1 passes 19,000 on to K2 the same day; K2 cashes out at an ATM
    ("B", "UPI", date(2026, 3, 4), date(2026, 3, 4), T(2026, 3, 4, 11, 0), "Karnataka", "Bengaluru Urban",
     "K1", "0001", "UB", 1, 20000.0, 20000.0, "Money transfer TO", "K2", "U2", 19000.0,
     T(2026, 3, 4, 12, 0), "Manual", B1),
    ("B", "UPI", date(2026, 3, 4), date(2026, 3, 4), T(2026, 3, 4, 11, 0), "Karnataka", "Bengaluru Urban",
     "K2", "0002", "U2", 2, 19000.0, None, "Withdrawal through ATM", None, None, None,
     T(2026, 3, 4, 13, 0), "Manual", B3),
    # C: first hold is manual after 6 hours; a later API hold must not count as "first"
    ("C", "Vishing", date(2026, 3, 10), date(2026, 3, 10), T(2026, 3, 10, 9, 0), "Delhi", "New Delhi",
     "K3", "0003", "UC", 1, 5000.0, 5000.0, "Transaction put on hold", None, None, None,
     T(2026, 3, 10, 15, 0), "Manual", B1),
    ("C", "Vishing", date(2026, 3, 10), date(2026, 3, 10), T(2026, 3, 10, 9, 0), "Delhi", "New Delhi",
     "K3", "0003", "UC2", 1, 0.0, None, "Transaction put on hold", None, None, None,
     T(2026, 3, 10, 16, 0), "API", B1),
    # D: two first-layer accounts; one sent back, one with an Action not in the CSV
    ("D", "UPI", date(2026, 3, 11), date(2026, 3, 11), T(2026, 3, 11, 9, 0), "Tamil Nadu", "Chennai",
     "K1", "0001", "UD", 1, 8000.0, 8000.0, "Reassign back to LEA", None, None, None, None, None, B1),
    ("D", "UPI", date(2026, 3, 11), date(2026, 3, 11), T(2026, 3, 11, 9, 0), "Tamil Nadu", "Chennai",
     "K3", "0003", "UD2", 1, 2000.0, 2000.0, "Something New", None, None, None, None, None, B1),
    # E: no action recorded, no disputed amount (falls back to transaction amount)
    ("E", "Card", date(2026, 3, 11), date(2026, 3, 11), None, "Kerala", "Ernakulam",
     "K4", "0004", "UE", 1, 3000.0, None, None, None, None, None, None, None, B2),
    # F: hold recorded BEFORE the complaint was reported (data problem)
    ("F", "Card", date(2026, 3, 12), date(2026, 3, 12), T(2026, 3, 12, 9, 0), "Kerala", "Ernakulam",
     "K4", "0004", "UF", 1, 4000.0, 4000.0, "Transaction put on hold", None, None, None,
     T(2026, 3, 12, 8, 0), "API", B2),
], columns=cols)

groups = na.load_action_groups(na.DEFAULT_GROUPS_FILE)
rows = na.add_groups(rows, groups)

# --- Action groups ----------------------------------------------------------
check("hold -> Held", na.action_group("Transaction put on hold", groups), na.HELD)
check("ATM -> Cashed out", na.action_group("withdrawal through atm", groups), na.CASHED)
check("blank -> No action recorded", na.action_group("", groups), na.NONE)
check("unknown Action is listed so it can be added", na.unknown_actions(rows, groups), ["Something New"])

# --- 1. Fraud types ---------------------------------------------------------
c = na.complaints_view(rows).set_index("ack_no")
check("6 complaints", len(c), 6)
check("D reported = 8,000 + 2,000 on its two first-layer rows", c.loc["D", "reported_amount"], 10000.0)
check("B reported counts layer 1 only (20,000, not +19,000)", c.loc["B", "reported_amount"], 20000.0)
check("E falls back to Transaction Amount", c.loc["E", "reported_amount"], 3000.0)
check("B's trail reaches layer 2", int(c.loc["B", "trail_depth"]), 2)
w = na.weekly_by_type(c.reset_index(), top_n=1)
w = {(str(r.week.date()), r.fraud_type): (r.complaints, r.reported_amount) for r in w.itertuples()}
check("week of 2 Mar: UPI = A + B = 2 complaints, 30,000", w[("2026-03-02", "UPI")], (2, 30000.0))
check("week of 9 Mar: UPI = D", w[("2026-03-09", "UPI")], (1, 10000.0))
check("week of 9 Mar: C + E + F grouped as Other types", w[("2026-03-09", "Other types")], (3, 12000.0))

# --- 2. Money trail ---------------------------------------------------------
f = na.funnel(rows, 1).set_index("group")
check("layer 1 held = A 10,000 + C 5,000 + C 0 + F 4,000", f.loc[na.HELD, "amount"], 19000.0)
check("layer 1 moved on = B 20,000, sent onward 19,000",
      (f.loc[na.MOVED, "amount"], f.loc[na.MOVED, "sent_onward"]), (20000.0, 19000.0))
check("layer 1 sent back = D 8,000", f.loc[na.SENT_BACK, "amount"], 8000.0)
check("unknown Action counted as Other", f.loc[na.OTHER, "amount"], 2000.0)
check("held share of layer 1 = 19,000 / 52,000", f.loc[na.HELD, "share_of_amount"], 36.5)
m = na.money_by_layer(rows).set_index("layer")
check("layer 2: one row, 19,000", (int(m.loc[2, "rows"]), m.loc[2, "amount"]), (1, 19000.0))

# --- 3. Response time -------------------------------------------------------
t = na.response_times(rows).set_index("ack_no")
check("A: 0.5 hours, API", (t.loc["A", "hours"], t.loc["A", "channel"]), (0.5, "API"))
check("C: first hold is the manual one after 6 hours", (t.loc["C", "hours"], t.loc["C", "channel"]),
      (6.0, "Manual"))
check("F: hold before report is flagged, not timed", (t.loc["F", "problem"], pd.isna(t.loc["F", "hours"])),
      ("hold before report", True))
s = na.response_summary(t.reset_index(), target_hours=1).set_index("channel")
check("within 1 hour: API 100%, Manual 0%",
      (s.loc["API", "within_target_pct"], s.loc["Manual", "within_target_pct"]), (100.0, 0.0))

# --- 4. Watchlist -----------------------------------------------------------
links = na.onward_links(rows)
check("B's onward move K1 -> K2 traced, same day",
      links[["account_key", "account_key_next", "gap_days"]].values.tolist(), [["K1", "K2", 0]])
sig = na.account_signals(rows).set_index("account_key")
check("K1: complaints A, B, D", int(sig.loc["K1", "complaints"]), 3)
check("K1 shares victims with K2 (B) and K3 (D)", int(sig.loc["K1", "linked_accounts"]), 2)
check("K3: only shares with K1", int(sig.loc["K3", "linked_accounts"]), 1)
wl = na.watchlist(sig.reset_index(), min_complaints=3, w_complaints=2, min_depth=2, w_depth=1,
                  max_gap_days=0, w_speed=2, min_linked=2, w_linked=1)
check("ranking: K1 (all four signals = 6), then K2 (depth only = 1)",
      wl[["account_key", "score"]].head(2).values.tolist(), [["K1", 6], ["K2", 1]])
check("K1's reason names its 3 complaints", "3 complaints" in wl.iloc[0]["reasons"], True)
check("raising the cut-off removes the complaint points",
      int(na.watchlist(sig.reset_index(), 4, 2, 2, 1, 0, 2, 2, 1).set_index("account_key").loc["K1", "score"]), 4)

# --- 5. Branch hotspots -----------------------------------------------------
h = na.branch_hotspots(rows, 1, flagged_keys=["K1"]).set_index("ifsc")
check("branch 1 at layer 1: accounts K1, K3; complaints A, B, C, D",
      (int(h.loc[B1, "accounts"]), int(h.loc[B1, "complaints"])), (2, 4))
check("branch 1 has 1 watchlist account", int(h.loc[B1, "watchlist_accounts"]), 1)
check("branch 3 (K2) is not at layer 1", B3 in h.index, False)

print()
print("ALL CHECKS PASSED" if not failures else f"{len(failures)} CHECK(S) FAILED")
raise SystemExit(1 if failures else 0)
