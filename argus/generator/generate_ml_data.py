"""
ARGUS Phase 8 - make SYNTHETIC NCRP-style dumps for the AI risk score.

Run from the argus/generator folder:
    python generate_ml_data.py --seed 11

It writes three dump files in argus/data/ with exactly the NCRP headers, so
ingest/load_ncrp_dump.py can load them like a real weekly dump:

    synthetic_ml_batch_A.xlsx   weeks 1-12   used to TRAIN the model
    synthetic_ml_batch_B.xlsx   weeks 13-18  held back, test 1
    synthetic_ml_batch_C.xlsx   weeks 19-24  held back, test 2

one account profile file (version 2: what the bank's own records would
show for each account, all invented):

    synthetic_ml_accounts.xlsx  account opening date, last mobile and email
                                change, reactivation from dormant, device ID,
                                mobile number and IP address used to log in

and one answer key that is NEVER loaded into the database:

    synthetic_ml_truth.csv      account number -> what the account really is

The answer key exists only because the data is made up. Real data has no
answer key: that is why the model learns from your label rule, and why this
file is used only to measure how good the model is (recall, false flags).

What is planted (all invented):
  Mules (true_mule = 1)
    hub            layer 1, collects from many victims, forwards the same day
    layer1_mule    layer 1, one to four complaints, forwards fast or cashes out
    pass_through   layer 2 or 3, forwards almost the full amount fast
    cash_out       deep layer, takes the money out at an ATM or through AePS
  Genuine accounts (true_mule = 0)
    merchant       real business at layer 2-3 that mules buy from (gold,
                   electronics). Can collect many complaints, so your label
                   rule will wrongly call some of them mules: label noise
                   on purpose, as in real life.
    innocent       ordinary customer who received money from a mule (for
                   goods, rent, a loan repayment). One or two complaints.
    genuine_seller layer 1, a real seller in a buyer-seller dispute. A few
                   get two layer-1 complaints and so meet your rule.
  Some mules behave like genuine accounts (money held before it could move)
  and some genuine accounts look busy. No model can catch every one.

  Account profiles (version 2): most mules are new accounts, or old ones
  woken up from dormant, often with a mobile or email change just before
  the money arrives; many sit in rings that log in from the same device,
  IP address or mobile number, and some rings were opened on the same day.
  Some genuine customers are new accounts too, change their mobile, or
  share a phone with family. The profile file holds no name, gender, age,
  address or any other personal trait.

Every account number, acknowledgement number and branch code is invented.
Nothing here is real data.
"""
import argparse
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

OUT_DIR = Path(__file__).resolve().parent.parent / "data"
START = datetime(2026, 1, 5)       # a Monday
WEEKS = 24
BATCHES = [("A", 1, 12), ("B", 13, 18), ("C", 19, 24)]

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
FRAUD_TYPES = [
    ("UPI Related Frauds", 30, "UPI"),
    ("Internet Banking Related Fraud", 14, "Internet Banking"),
    ("Debit/Credit Card Fraud/Sim Swap Fraud", 10, "Debit Card"),
    ("Fraud Call/Vishing", 12, "UPI"),
    ("E-Wallet Related Fraud", 6, "Wallet"),
    ("Investment Scam/Trading Scam", 12, "IMPS"),
    ("Digital Arrest Scam", 8, "RTGS"),
    ("Online Shopping / Buyer-Seller Fraud", 8, "UPI"),
]
MODUS = ["Fake investment app", "Task-based part-time job", "Customer care impersonation",
         "KYC update link", "Instant loan app", "Courier / customs threat", "OLX buyer-seller"]
PLACES = [("Tamil Nadu", "Chennai"), ("Karnataka", "Bengaluru Urban"), ("Telangana", "Hyderabad"),
          ("Maharashtra", "Pune"), ("Maharashtra", "Mumbai"), ("Delhi", "New Delhi"),
          ("Haryana", "Gurugram"), ("Uttar Pradesh", "Lucknow"), ("West Bengal", "Kolkata"),
          ("Gujarat", "Ahmedabad"), ("Rajasthan", "Jaipur"), ("Kerala", "Ernakulam"),
          ("Bihar", "Patna"), ("Jharkhand", "Jamtara"), ("Odisha", "Khordha")]
MANUAL_BY = ["Bank Cybercell", "Test Officer 1", "Test Officer 2", "Test Officer 3"]

# How many of each kind of account, and whether it is really a mule.
ROLES = {  # role: (count, true_mule)
    "hub": (14, 1), "layer1_mule": (900, 1), "pass_through": (320, 1), "cash_out": (160, 1),
    "merchant": (30, 0), "innocent": (60, 0), "genuine_seller": (40, 0),
}

# Weeks an account stays in use (first week picked at random).
SPAN = {"hub": (8, 14), "layer1_mule": (1, 4), "pass_through": (1, 5), "cash_out": (2, 6),
        "merchant": (16, 24), "innocent": (1, 2), "genuine_seller": (2, 8)}
# Chance that a genuine customer or seller in a complaint is a new account.
FRESH = {"innocent": 0.93, "genuine_seller": 0.88}


def fmt_date(d):
    return d.strftime("%d-%m-%Y")


def fmt_time(t):
    return t.strftime("%d-%m-%Y %I:%M:%S %p")


def main(seed, complaints):
    rnd = random.Random(seed)
    branches = [f"SYNB0{rnd.randint(100000, 999999)}" for _ in range(30)]
    used = set()

    def number():
        while True:
            n = "9" + "".join(rnd.choice("0123456789") for _ in range(13))
            if n not in used:
                used.add(n)
                return n

    # Each account gets a role, a branch and a window of weeks when it is used.
    accounts = {}
    for role, (count, _) in ROLES.items():
        for _ in range(count):
            span = SPAN[role]
            first = rnd.randint(1, WEEKS)
            accounts[number()] = {"role": role, "branch": rnd.choice(branches),
                                  "from": first, "to": min(WEEKS, first + rnd.randint(*span) - 1),
                                  "cautious": rnd.random() < 0.25}   # some mules wait a day or two
    by_role = {r: [a for a, v in accounts.items() if v["role"] == r] for r in ROLES}

    def pick(role, week):
        # Genuine customers and sellers are usually different people each time:
        # most complaints reach a new one, a few reach someone seen before.
        if role in FRESH and rnd.random() < FRESH[role]:
            acc = number()
            accounts[acc] = {"role": role, "branch": rnd.choice(branches), "from": week,
                             "to": week, "cautious": False}
            by_role[role].append(acc)
            return acc
        live = [a for a in by_role[role] if accounts[a]["from"] <= week <= accounts[a]["to"]]
        return rnd.choice(live or by_role[role])

    def utr():
        return "".join(rnd.choice("0123456789") for _ in range(12))

    def behaviour(acc, layer):
        """What happens to money arriving in this account: action, gap in days, share sent on."""
        role, cautious = accounts[acc]["role"], accounts[acc]["cautious"]
        if role in ("hub", "layer1_mule", "pass_through"):
            r = rnd.random()
            if r < 0.27:                       # bank froze it before it moved
                return "Transaction put on hold", None, None
            if r < 0.30:
                return rnd.choice(["Other", "Response received by Bank"]), None, None
            if layer >= 4 or (role == "layer1_mule" and r < 0.42):
                return rnd.choice(["Withdrawal through ATM"] * 3 + ["Aadhaar Enabled Payment System"]), None, None
            gap = (rnd.choice([1, 2, 3]) if cautious else
                   (0 if rnd.random() < (0.92 if role == "hub" else 0.78) else 1))
            return "Money transfer TO", gap, rnd.uniform(0.9, 1.0)
        if role == "cash_out":
            r = rnd.random()
            if r < 0.25:
                return "Transaction put on hold", None, None
            if r < 0.90:
                return rnd.choice(["Withdrawal through ATM"] * 2 + ["Aadhaar Enabled Payment System"]), None, None
            return "Money transfer TO", rnd.choice([0, 1]), rnd.uniform(0.85, 1.0)
        if role == "merchant":
            r = rnd.random()
            if r < 0.30:
                return "Transaction put on hold", None, None
            if r < 0.90:
                return rnd.choice(["Other", "Response received by Bank", "Others [ <=500]"]), None, None
            return "Money transfer TO", rnd.randint(1, 6), rnd.uniform(0.2, 0.7)   # pays a supplier
        # innocent customer or genuine seller
        r = rnd.random()
        if r < 0.45:
            return "Transaction put on hold", None, None
        if r < 0.80:
            return rnd.choice(["Other", "Response received by Bank", "Reassign back to Bank"]), None, None
        if r < 0.88:
            return "Withdrawal through ATM", None, None                          # normal cash use
        # spends part of it: same or next day for some, days later for most
        return "Money transfer TO", rnd.choice([0, 1, 2, 3, 4, 6, 9]), rnd.uniform(0.15, 0.85)

    def next_account(acc, layer, week):
        role = accounts[acc]["role"]
        if role in ("innocent", "genuine_seller", "merchant", "cash_out"):
            return pick("innocent", week)                 # spending reaches ordinary people
        weights = {"pass_through": 40, "cash_out": 26, "merchant": 14, "innocent": 20}
        if layer >= 3:
            weights["pass_through"] = 12
        role = rnd.choices(list(weights), weights=list(weights.values()))[0]
        return pick(role, week)

    rows = []
    for i in range(complaints):
        week = rnd.randint(1, WEEKS)
        complaint_day = START + timedelta(days=(week - 1) * 7 + rnd.randrange(7))
        week_from = complaint_day - timedelta(days=complaint_day.weekday())
        ftype, _, mode = rnd.choices(FRAUD_TYPES, weights=[f[1] for f in FRAUD_TYPES])[0]
        state, district = rnd.choice(PLACES)
        txn_day = complaint_day - timedelta(days=rnd.choice([0, 0, 0, 1, 1, 2, 3]))
        reported_at = complaint_day + timedelta(hours=rnd.randint(8, 21), minutes=rnd.randint(0, 59))
        ack = f"SYN{41226000000000 + i}"
        money = round(rnd.choice([rnd.uniform(800, 9000), rnd.uniform(9000, 60000),
                                  rnd.uniform(60000, 400000)]), 2)
        r = rnd.random()
        first_role = "hub" if r < 0.30 else ("genuine_seller" if r < 0.42 else "layer1_mule")
        if ftype.startswith("Online Shopping") and rnd.random() < 0.5:
            first_role = "genuine_seller"
        acc, txn, layer, day, s_no = pick(first_role, week), utr(), 1, txn_day, 0
        while True:
            s_no += 1
            action, gap, share = behaviour(acc, layer)
            if layer >= 5 and action == "Money transfer TO":
                action, gap, share = "Withdrawal through ATM", None, None
            moved = action == "Money transfer TO"
            api = rnd.random() < 0.55
            taken_at = reported_at + (timedelta(minutes=rnd.lognormvariate(3.0, 0.8)) if api
                                      else timedelta(minutes=rnd.lognormvariate(5.9, 0.9)))
            to_acc = next_account(acc, layer, week) if moved else ""
            to_utr = utr() if moved else ""
            to_amt = round(money * share, 2) if moved else None
            rows.append({
                "Source file": "", "Week from": fmt_date(week_from),
                "Week to": fmt_date(week_from + timedelta(days=6)), "S No.": str(s_no),
                "Acknowledgement No.": ack, "Sub Category of Complaint": ftype,
                "Transaction Date": fmt_date(day), "Complaint Date": fmt_date(complaint_day),
                "Date & time of reporting / escalation": fmt_time(reported_at),
                "State": state, "District": district, "Policestation": f"Sample PS {rnd.randint(1, 9)}",
                "Mode of Payment": mode, "Account Number": acc, "Card Number": "",
                "Transaction Id / UTR Number": txn, "Layers": str(layer),
                "Transaction Amount": f"{money:.2f}", "Disputed Amount": f"{money:.2f}" if layer == 1 else "",
                "Action": action, "Money transfer TO Bank": "Synthetic Bank" if moved else "",
                "Money transfer TO Account": to_acc, "Money transfer TO Transaction Id / UTR Number": to_utr,
                "Money transfer TO Amount": f"{to_amt:.2f}" if moved else "",
                "Action Taken Date": fmt_time(taken_at),
                "Action Taken by": "Bank API" if api else rnd.choice(MANUAL_BY),
                "pmodus_operandi_name": rnd.choice(MODUS), "IFSC Code": accounts[acc]["branch"],
                "_week": week,
            })
            if not moved:
                break
            day = day + timedelta(days=gap)
            acc, txn, money, layer = to_acc, to_utr, to_amt, layer + 1

    OUT_DIR.mkdir(exist_ok=True)
    df = pd.DataFrame(rows)
    for name, w_from, w_to in BATCHES:
        part = df[(df["_week"] >= w_from) & (df["_week"] <= w_to)].copy()
        fname = f"synthetic_ml_batch_{name}.xlsx"
        part["Source file"] = fname
        part = part[HEADERS]
        part.to_excel(OUT_DIR / fname, index=False)
        part.to_csv(OUT_DIR / fname.replace(".xlsx", ".csv"), index=False)
        print(f"Batch {name} (weeks {w_from}-{w_to}): {len(part)} rows, "
              f"{part['Acknowledgement No.'].nunique()} complaints -> {fname}")

    seen = set(df["Account Number"]) | set(df["Money transfer TO Account"]) - {""}
    write_profiles(seed, accounts, seen)
    with open(OUT_DIR / "synthetic_ml_truth.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["account_number", "true_role", "true_mule"])
        for acc in sorted(seen):
            w.writerow([acc, accounts[acc]["role"], ROLES[accounts[acc]["role"]][1]])
    truth = pd.read_csv(OUT_DIR / "synthetic_ml_truth.csv")
    print(f"Answer key: {len(truth)} accounts appear in the dumps, "
          f"{int(truth['true_mule'].sum())} are planted mules -> synthetic_ml_truth.csv "
          "(never load this into the database)")


# ---------------------------------------------------------------------------
# Version 2: account profile file (what the bank's own records would show)
# ---------------------------------------------------------------------------
PROFILE_HEADERS = ["Account Number", "Account Open Date", "Last Mobile Change Date",
                   "Last Email Change Date", "Reactivated From Dormant Date", "Device ID",
                   "Mobile Number", "IP Address"]
# Share of each kind of account that is: newly opened, an old account woken
# up from dormant, and that changed mobile or email in the month before use.
KYC = {  # role: (new account, woken from dormant, recent contact change)
    "hub": (0.60, 0.15, 0.35), "layer1_mule": (0.70, 0.15, 0.35),
    "pass_through": (0.65, 0.15, 0.35), "cash_out": (0.60, 0.15, 0.35),
    "merchant": (0.02, 0.02, 0.03), "innocent": (0.12, 0.04, 0.05),
    "genuine_seller": (0.25, 0.03, 0.06),
}
RING_SHARE = 0.60          # mules that belong to a ring sharing a device
FAMILY_SHARE = 0.06        # genuine accounts that share a phone with one other


def write_profiles(seed, accounts, seen):
    rnd = random.Random(seed + 1)          # separate stream: the dumps stay the same
    prof = {}
    for acc in sorted(seen):
        role = accounts[acc]["role"]
        first = START + timedelta(days=(accounts[acc]["from"] - 1) * 7)
        new_p, dormant_p, change_p = KYC[role]
        mule = ROLES[role][1] == 1
        r = rnd.random()
        opened = reactivated = None
        if r < new_p:
            opened = first - timedelta(days=rnd.randint(7, 180) if mule else rnd.randint(30, 365))
        elif r < new_p + dormant_p:
            opened = first - timedelta(days=rnd.randint(800, 4000))
            reactivated = first - timedelta(days=rnd.randint(3, 60) if mule else rnd.randint(30, 400))
        else:
            opened = first - timedelta(days=rnd.randint(400, 5000))
        mob = em = None
        if rnd.random() < change_p:
            change = first - timedelta(days=rnd.randint(1, 30))
            mob, em = (change, None) if rnd.random() < 0.6 else (None, change)
        elif rnd.random() < 0.15:                                  # an old, ordinary change
            mob = first - timedelta(days=rnd.randint(200, 1500))
        prof[acc] = {"open": opened, "mob": mob, "email": em, "react": reactivated,
                     "device": f"DEV-{rnd.randint(10**7, 10**8 - 1)}",
                     "phone": "7" + "".join(rnd.choice("0123456789") for _ in range(9)),
                     "ip": f"10.{rnd.randint(0, 255)}.{rnd.randint(0, 255)}.{rnd.randint(1, 254)}",
                     "mule": mule}
    # Mule rings: share a device, often an IP, sometimes a mobile number;
    # half of them opened their new accounts on the same day.
    mules = [a for a in prof if prof[a]["mule"]]
    rnd.shuffle(mules)
    mules = mules[:int(len(mules) * RING_SHARE)]
    i = 0
    while i < len(mules):
        ring = mules[i:i + rnd.randint(3, 10)]
        i += len(ring)
        lead = prof[ring[0]]
        same_ip, same_phone, same_day = rnd.random() < 0.7, rnd.random() < 0.3, rnd.random() < 0.5
        for a in ring[1:]:
            prof[a]["device"] = lead["device"]
            if same_ip:
                prof[a]["ip"] = lead["ip"]
            if same_phone:
                prof[a]["phone"] = lead["phone"]
        if same_day:
            young = [a for a in ring if prof[a]["react"] is None and
                     (START + timedelta(days=(accounts[a]["from"] - 1) * 7) - prof[a]["open"]).days <= 180]
            if young:
                day = min(prof[a]["open"] for a in young)
                for a in young:
                    prof[a]["open"] = day
    # Families: a genuine account sometimes shares a phone with one other.
    genuine = [a for a in prof if not prof[a]["mule"]]
    rnd.shuffle(genuine)
    pairs = genuine[:int(len(genuine) * FAMILY_SHARE)]
    for a, b in zip(pairs[0::2], pairs[1::2]):
        prof[b]["phone"] = prof[a]["phone"]
    out = []
    for acc, v in prof.items():
        out.append({"Account Number": acc, "Account Open Date": fmt_date(v["open"]),
                    "Last Mobile Change Date": fmt_date(v["mob"]) if v["mob"] else "",
                    "Last Email Change Date": fmt_date(v["email"]) if v["email"] else "",
                    "Reactivated From Dormant Date": fmt_date(v["react"]) if v["react"] else "",
                    "Device ID": v["device"], "Mobile Number": v["phone"], "IP Address": v["ip"]})
    df = pd.DataFrame(out, columns=PROFILE_HEADERS)
    df.to_excel(OUT_DIR / "synthetic_ml_accounts.xlsx", index=False)
    df.to_csv(OUT_DIR / "synthetic_ml_accounts.csv", index=False)
    print(f"Account profiles: {len(df)} accounts -> synthetic_ml_accounts.xlsx")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Make synthetic NCRP-style dumps for the AI risk score.")
    p.add_argument("--seed", type=int, default=11)
    p.add_argument("--complaints", type=int, default=4000)
    a = p.parse_args()
    main(a.seed, a.complaints)
