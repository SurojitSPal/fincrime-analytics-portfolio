"""
ARGUS Phase 7 - make a SYNTHETIC NCRP-style dump for testing.

Run from the argus/generator folder:
    python generate_ncrp_dump.py --seed 7

It writes argus/data/synthetic_ncrp_dump.xlsx (and the same rows as .csv)
with exactly the NCRP dump column headers. Every value is invented:
acknowledgement numbers start with SYN, account numbers are random, the bank
in "IFSC Code" is the made-up SYNB, and "Action Taken by" uses placeholders
such as "Test Officer 3" so you can see the loader throw names away.

On purpose, the file also contains a few messy rows (blank district,
"Layer 2" written as text, amounts with commas, an exact duplicate line,
an unreadable date) so the loader's data-quality score has something to find.

Nothing here is real data.
"""
import argparse
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

OUT_DIR = Path(__file__).resolve().parent.parent / "data"

HEADERS = [
    "Source file", "Week from", "Week to", "S No.", "Acknowledgement No.",
    "Sub Category of Complaint", "Transaction Date", "Complaint Date",
    "Date & time of reporting / escalation", "State", "District", "Policestation",
    "Mode of Payment", "Account Number", "Card Number", "Transaction Id / UTR Number",
    "Layers", "Transaction Amount", "Disputed Amount", "Action",
    "Money transfer TO Bank", "Money transfer TO Account",
    "Money transfer TO Transaction Id / UTR Number", "Money transfer TO Amount",
    "Action Taken Date", "Action Taken by", "pmodus_operandi_name", "IFSC Code",
]

FRAUD_TYPES = [  # (sub-category, weight, typical payment mode)
    ("UPI Related Frauds", 30, "UPI"),
    ("Internet Banking Related Fraud", 14, "Internet Banking"),
    ("Debit/Credit Card Fraud/Sim Swap Fraud", 10, "Debit Card"),
    ("Fraud Call/Vishing", 12, "UPI"),
    ("E-Wallet Related Fraud", 6, "Wallet"),
    ("Aadhaar Enabled Payment System (AEPS)", 5, "AEPS"),
    ("Business Email Compromise/Email Takeover", 3, "NEFT"),
    ("Investment Scam/Trading Scam", 12, "IMPS"),
    ("Digital Arrest Scam", 8, "RTGS"),
]
MODUS = ["Fake investment app", "Task-based part-time job", "Customer care impersonation",
         "KYC update link", "Instant loan app", "Courier / customs threat", "OLX buyer-seller"]
PLACES = [("Tamil Nadu", "Chennai"), ("Tamil Nadu", "Coimbatore"), ("Karnataka", "Bengaluru Urban"),
          ("Telangana", "Hyderabad"), ("Maharashtra", "Pune"), ("Maharashtra", "Mumbai"),
          ("Delhi", "New Delhi"), ("Haryana", "Gurugram"), ("Uttar Pradesh", "Lucknow"),
          ("West Bengal", "Kolkata"), ("Gujarat", "Ahmedabad"), ("Rajasthan", "Jaipur"),
          ("Odisha", "Khordha"), ("Kerala", "Ernakulam"), ("Bihar", "Patna"), ("Jharkhand", "Jamtara")]
ACTIONS = [  # (action, weight) for layers with money still in the account
    ("Transaction put on hold", 34), ("Money transfer TO", 30), ("Withdrawal through ATM", 11),
    ("Aadhaar Enabled Payment System", 4), ("Other", 4), ("Others [ <=500]", 3),
    ("Reassign back to LEA", 4), ("Reassign back to Bank", 3), ("Response received by Bank", 4),
    ("", 3),
]
ACTION_BY_MANUAL = ["Bank Cybercell", "Test Officer 1", "Test Officer 2", "Test Officer 3",
                    "Test Officer 4"]


def fmt_date(d):
    return d.strftime("%d-%m-%Y")


def fmt_time(t):
    return t.strftime("%d-%m-%Y %I:%M:%S %p")


def main(seed, complaints, weeks):
    rnd = random.Random(seed)
    start = datetime(2026, 1, 5)            # a Monday
    branches = [f"SYNB0{rnd.randint(100000, 999999)}" for _ in range(30)]
    hot_branches = branches[:4]             # a few branches hold more mule accounts

    def new_account(hot=False):
        branch = rnd.choice(hot_branches) if hot and rnd.random() < 0.7 else rnd.choice(branches)
        return "9" + "".join(rnd.choice("0123456789") for _ in range(13)), branch

    hubs = [new_account(hot=True) for _ in range(8)]      # many victims feed these
    mules = [new_account(hot=True) for _ in range(60)]    # ordinary mules
    onward = [new_account() for _ in range(40)]           # second / third layer accounts

    def utr():
        return "".join(rnd.choice("0123456789") for _ in range(12))

    rows = []

    def add(**v):
        rows.append(v)

    for i in range(complaints):
        ftype, _, mode = rnd.choices(FRAUD_TYPES, weights=[f[1] for f in FRAUD_TYPES])[0]
        state, district = rnd.choice(PLACES)
        complaint_day = start + timedelta(days=rnd.randrange(weeks * 7))
        week_from = complaint_day - timedelta(days=complaint_day.weekday())
        txn_day = complaint_day - timedelta(days=rnd.choice([0, 0, 0, 1, 1, 2, 3]))
        reported_at = complaint_day + timedelta(hours=rnd.randint(8, 21), minutes=rnd.randint(0, 59),
                                                seconds=rnd.randint(0, 59))
        ack = f"SYN{31226000000000 + i}"
        amount = round(rnd.choice([rnd.uniform(800, 9000), rnd.uniform(9000, 60000),
                                   rnd.uniform(60000, 400000)]), 2)
        layer1 = rnd.choice(hubs) if rnd.random() < 0.35 else rnd.choice(mules)
        card = ("4" + "".join(rnd.choice("0123456789") for _ in range(15))
                if "Card" in ftype else "")

        # Walk the money trail: layer 1 at our bank, then onward while it moves.
        account, branch, txn_id, layer, money, day = layer1[0], layer1[1], utr(), 1, amount, txn_day
        s_no = 0
        while True:
            s_no += 1
            action = rnd.choices([a[0] for a in ACTIONS], weights=[a[1] for a in ACTIONS])[0]
            if layer >= 4 and action == "Money transfer TO":
                action = "Withdrawal through ATM"
            is_hub = (account, branch) in hubs
            api = rnd.random() < 0.55
            if action in ("Reassign back to LEA", "Reassign back to Bank", ""):
                taken_at, taken_by = None, ""
            else:
                delay = (timedelta(minutes=rnd.lognormvariate(3.0, 0.8)) if api
                         else timedelta(minutes=rnd.lognormvariate(5.9, 0.9)))
                taken_at = reported_at + delay
                taken_by = "Bank API" if api else rnd.choice(ACTION_BY_MANUAL)
            moved = action == "Money transfer TO"
            to_account, to_branch = (rnd.choice(onward + mules) if moved else ("", ""))
            to_utr = utr() if moved else ""
            to_amount = round(money * rnd.uniform(0.85, 1.0), 2) if moved else ""
            add(**{
                "Source file": "synthetic_week_dump.xlsx", "Week from": fmt_date(week_from),
                "Week to": fmt_date(week_from + timedelta(days=6)), "S No.": str(s_no),
                "Acknowledgement No.": ack, "Sub Category of Complaint": ftype,
                "Transaction Date": fmt_date(day), "Complaint Date": fmt_date(complaint_day),
                "Date & time of reporting / escalation": fmt_time(reported_at),
                "State": state, "District": district, "Policestation": f"Sample PS {rnd.randint(1, 9)}",
                "Mode of Payment": mode, "Account Number": account, "Card Number": card if layer == 1 else "",
                "Transaction Id / UTR Number": txn_id, "Layers": str(layer),
                "Transaction Amount": f"{money:.2f}", "Disputed Amount": f"{money:.2f}" if layer == 1 else "",
                "Action": action, "Money transfer TO Bank": "Synthetic Bank" if moved else "",
                "Money transfer TO Account": to_account, "Money transfer TO Transaction Id / UTR Number": to_utr,
                "Money transfer TO Amount": f"{to_amount:.2f}" if moved else "",
                "Action Taken Date": fmt_time(taken_at) if taken_at else "", "Action Taken by": taken_by,
                "pmodus_operandi_name": rnd.choice(MODUS), "IFSC Code": branch,
            })
            if not moved:
                break
            # Hubs pass money on the same day far more often.
            day = day + timedelta(days=0 if (is_hub or rnd.random() < 0.5) else rnd.randint(1, 3))
            account, branch, txn_id, money, layer = to_account, to_branch, to_utr, to_amount, layer + 1

    # Messy rows on purpose, so the data-quality checks have something to find.
    rows[3]["District"] = ""
    rows[5]["Layers"] = "Layer " + rows[5]["Layers"]
    rows[7]["Transaction Amount"] = "{:,.2f}".format(float(rows[7]["Transaction Amount"]))
    rows[9]["Complaint Date"] = "31-02-2026"            # not a real date
    rows[11]["State"] = rows[11]["State"].lower()
    rows.append(dict(rows[12]))                         # exact duplicate line

    df = pd.DataFrame(rows, columns=HEADERS)
    OUT_DIR.mkdir(exist_ok=True)
    df.to_excel(OUT_DIR / "synthetic_ncrp_dump.xlsx", index=False)
    df.to_csv(OUT_DIR / "synthetic_ncrp_dump.csv", index=False)
    print(f"Wrote {len(df)} synthetic rows ({complaints} complaints) to "
          f"{OUT_DIR / 'synthetic_ncrp_dump.xlsx'} and .csv")
    print("Layer counts:", df["Layers"].value_counts().to_dict())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Make a synthetic NCRP-style dump.")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--complaints", type=int, default=500)
    p.add_argument("--weeks", type=int, default=12)
    a = p.parse_args()
    main(a.seed, a.complaints, a.weeks)
