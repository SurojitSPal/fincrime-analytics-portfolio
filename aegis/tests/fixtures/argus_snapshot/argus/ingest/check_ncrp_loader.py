"""
ARGUS Phase 7 - self-check for the NCRP dump loader. No database needed.

Run from the argus/ingest folder:
    python check_ncrp_loader.py

It feeds made-up values through the loader's cleaning rules and checks
each answer against one worked out by hand. Above all it checks that no
account, card, UTR number or staff name survives into what would be saved.
Prints PASS or FAIL per check, then ALL CHECKS PASSED or how many failed.
"""
import tempfile
from datetime import date, datetime
from pathlib import Path

import pandas as pd

import load_ncrp_dump as ld

failures = []


def check(what, got, expected):
    ok = got == expected
    print(f"{'PASS' if ok else 'FAIL'}  {what}" + ("" if ok else f"\n      got {got!r}, expected {expected!r}"))
    if not ok:
        failures.append(what)


# --- 1. Cleaning rules ------------------------------------------------------
check("dd-mm-yyyy date", ld.parse_date("05-03-2026"), (date(2026, 3, 5), True))
check("Excel-style date text", ld.parse_date("2026-03-05 00:00:00"), (date(2026, 3, 5), True))
check("impossible date is flagged, not guessed", ld.parse_date("31-02-2026"), (None, False))
check("blank date is blank, not an error", ld.parse_date("  "), (None, True))
check("12-hour time with PM", ld.parse_time("05-03-2026 02:15:30 PM"),
      (datetime(2026, 3, 5, 14, 15, 30), True))
check("12 AM is midnight", ld.parse_time("05-03-2026 12:05:00 AM")[0], datetime(2026, 3, 5, 0, 5, 0))
check("amount with Indian commas", ld.parse_amount("1,25,000.50"), (125000.5, True))
check("amount with rupee sign", ld.parse_amount("₹ 500"), (500.0, True))
check("text in amount is flagged", ld.parse_amount("five hundred"), (None, False))
check("layer written as 'Layer 2'", ld.parse_layer("Layer 2"), (2, True))
check("'XYZ Bank API' counts as API", ld.action_by_bucket("XYZ Bank API"), "API")
check("'api' in lower case counts as API", ld.action_by_bucket("bank api"), "API")
check("a cyber cell counts as Manual", ld.action_by_bucket("XYZ Bank Cybercell"), "Manual")
check("a person's name counts as Manual", ld.action_by_bucket("Test Officer 3"), "Manual")
check("'RAPID' is not mistaken for API", ld.action_by_bucket("Rapid Response Desk"), "Manual")
check("blank Action Taken by stays blank", ld.action_by_bucket(""), None)
check("account number from Excel loses '.0'", ld.clean_number("12345678901234.0"), "12345678901234")
check("leading apostrophe removed", ld.clean_number("'000123"), "000123")

key = b"k" * 32
check("same number, same fingerprint", ld.fingerprint(key, "123"), ld.fingerprint(key, "123"))
check("different key, different fingerprint",
      ld.fingerprint(key, "123") == ld.fingerprint(b"x" * 32, "123"), False)
check("blank number has no fingerprint", ld.fingerprint(key, None), None)

# --- 2. A whole made-up row -------------------------------------------------
row = {h: "" for h in ld.HEADERS}
row.update({
    "Source file": "synthetic.xlsx", "Week from": "02-03-2026", "Week to": "08-03-2026",
    "S No.": "1", "Acknowledgement No.": "SYN000001", "Sub Category of Complaint": "UPI Related Frauds",
    "Transaction Date": "04-03-2026", "Complaint Date": "05-03-2026",
    "Date & time of reporting / escalation": "05-03-2026 10:00:00 AM", "State": " Tamil  Nadu ",
    "District": "Chennai", "Policestation": "Sample PS", "Mode of Payment": "UPI",
    "Account Number": "99990000111122", "Card Number": "4111000011112222",
    "Transaction Id / UTR Number": "600011112222", "Layers": "1", "Transaction Amount": "10,000",
    "Disputed Amount": "10000", "Action": "Transaction put on hold",
    "Action Taken Date": "05-03-2026 10:20:00 AM", "Action Taken by": "Test Officer 9",
    "pmodus_operandi_name": "KYC update link", "IFSC Code": "synb0123456",
})
df = pd.DataFrame([row, row], columns=ld.HEADERS)
records, stats = ld.transform(df, key)
r = records[0]
saved_text = " ".join(str(v) for v in r.values())
check("account number not saved", "99990000111122" in saved_text, False)
check("card number not saved anywhere", "4111000011112222" in saved_text, False)
check("UTR not saved", "600011112222" in saved_text, False)
check("staff name not saved", "Test Officer 9" in saved_text, False)
check("last 4 digits kept for display", r["account_last4"], "1122")
check("staff name became Manual", r["action_by"], "Manual")
check("state spaces tidied", r["state"], "Tamil Nadu")
check("IFSC in capitals", r["ifsc"], "SYNB0123456")
check("reporting time read as 10:00", r["reported_at"], datetime(2026, 3, 5, 10, 0))
check("an identical line gets the same fingerprint (so it loads once)",
      records[0]["row_fingerprint"] == records[1]["row_fingerprint"], True)
check("every required field present", (stats["required_present"], stats["required_total"]), (16, 16))

score, completeness, readability, dup = ld.dq_score(stats, inserted=1)
check("one of two rows was a duplicate: dq = (100 + 100 + 50) / 3", score, 83.33)

# --- 3. A file with a missing column is refused -----------------------------
with tempfile.TemporaryDirectory() as tmp:
    bad = Path(tmp) / "bad.csv"
    df.drop(columns=["IFSC Code"]).to_csv(bad, index=False)
    try:
        ld.read_dump(bad)
        check("missing column is refused", "loaded", "refused")
    except ValueError as err:
        check("missing column is refused and named", "IFSC Code" in str(err), True)
    good = Path(tmp) / "good.csv"
    df.to_csv(good, index=False)
    check("a complete file reads back 2 rows", len(ld.read_dump(good)), 2)

print()
print("ALL CHECKS PASSED" if not failures else f"{len(failures)} CHECK(S) FAILED")
raise SystemExit(1 if failures else 0)
