"""Synthetic customers for the screening sandbox, with a hidden answer key.

Every customer is made up here (ID starts SYN-). No real customer, NCRP or bank data is read, and the guard below
refuses any file that does not look synthetic.

The mix (counts in MIX, seed fixed so the same list snapshot gives the same customers):
- clean people and companies: made-up Indian names, not on any list. Any alert on them is a false positive.
- namesakes: the same name as a listed person, but a different birth year and Indian nationality. A different
  person. Tests whether the reviewer checks the date of birth before escalating.
- shared-word lookalikes: one word in common with a listed name (often a surname). Not a match.
- true matches, deliberately disguised: spelling slip, swapped order, dropped middle name, transliteration
  (Mohammed / Muhammad), an alias, an initial; plus a few exact copies. Missing one of these is a missed hit.
- listed organisations with a company suffix or spelling slip, and a few exact.
The answer key (data/answer_key.csv) says which customers are true matches and to which list entry. The app hides it
until you have made your decisions.
"""
from __future__ import annotations

import random
import re

import pandas as pd

MIX = dict(clean_person=380, clean_company=50, namesake=25, shared_word=35, variant_person=49, exact_person=8,
           variant_company=10, exact_company=4)
FIRST = ["Aarav", "Aditi", "Akash", "Ananya", "Anil", "Anjali", "Arjun", "Asha", "Deepak", "Divya", "Gaurav", "Geeta",
         "Harish", "Isha", "Karan", "Kavita", "Kiran", "Lakshmi", "Manoj", "Meena", "Nikhil", "Neha", "Pooja", "Pradeep",
         "Priya", "Rahul", "Rajesh", "Ramesh", "Ravi", "Rekha", "Rohit", "Sanjay", "Sarita", "Shreya", "Sunil", "Sunita",
         "Suresh", "Swati", "Usha", "Vijay", "Vikram", "Vinod", "Yamini", "Abdul", "Ahmed", "Ayesha", "Faisal", "Farah",
         "Imran", "Irfan", "Javed", "Mohammed", "Nasreen", "Rafiq", "Salma", "Sameer", "Shabana", "Tariq", "Zainab",
         "Zubair", "Gurpreet", "Harpreet", "Jaspreet", "Manpreet", "Simran", "Anthony", "Joseph", "Maria", "Mary",
         "Thomas", "Biju", "Lalit", "Ritu", "Tenzin", "Pema", "Arun", "Bindu", "Chitra", "Dinesh", "Esha"]
MIDDLE = ["", "", "", "", "Kumar", "Devi", "Prasad", "Lal", "Bai", "Singh", "Ali", "Rani", "Chandra", "Mohan"]
LAST = ["Sharma", "Verma", "Gupta", "Iyer", "Nair", "Menon", "Reddy", "Rao", "Patel", "Shah", "Desai", "Joshi",
        "Kulkarni", "Patil", "Banerjee", "Chatterjee", "Das", "Bose", "Ghosh", "Mukherjee", "Pillai", "Kaur", "Gill",
        "Sandhu", "Khan", "Shaikh", "Qureshi", "Ansari", "Siddiqui", "Pathan", "Fernandes", "D'Souza", "Mathew",
        "Varghese", "Thapa", "Hegde", "Naidu", "Mishra", "Tiwari", "Pandey", "Yadav", "Chauhan", "Rathore", "Mehta",
        "Agarwal", "Saxena", "Bhatt", "Dutta", "Sen", "Pal"]
CO_A = ["Kaveri", "Sundaram", "Bluewave", "Shakti", "Nilgiri", "Ganga", "Silverline", "Konark", "Sahyadri", "Trident",
        "Aravalli", "Coromandel", "Deccan", "Brahmaputra", "Malabar", "Vindhya", "Narmada", "Everest", "Lotus", "Orchid"]
CO_B = ["Agro", "Logistics", "Textiles", "Exports", "Pharma", "Infotech", "Foods", "Steel", "Traders", "Builders",
        "Motors", "Fintech Services", "Spices", "Packaging", "Ceramics"]
CO_C = ["Pvt Ltd", "Private Limited", "LLP", "Ltd", "& Co", "Enterprises"]
CITIES = ["Chennai", "Mumbai", "Delhi", "Kolkata", "Bengaluru", "Hyderabad", "Pune", "Ahmedabad", "Jaipur", "Lucknow",
          "Kochi", "Guwahati", "Bhubaneswar", "Indore", "Coimbatore", "Patna", "Srinagar", "Amritsar"]
TRANSLIT = {"MOHAMMED": "Muhammad", "MUHAMMAD": "Mohammed", "MOHAMMAD": "Mohamed", "AHMED": "Ahmad", "AHMAD": "Ahmed",
            "HUSSAIN": "Hussein", "HUSSEIN": "Husain", "YUSUF": "Yousuf", "ABDUL": "Abdel", "SAEED": "Sayeed",
            "SAYEED": "Saeed", "OSAMA": "Usama", "OMAR": "Umar", "KHALID": "Khaled", "SHEIKH": "Shaikh"}
FORBIDDEN_COLUMNS = {"acknowledgement no.", "acknowledgement no", "account no", "account number", "account no.",
                     "ifsc", "ifsc code", "utr", "utr number", "transaction id", "mobile", "mobile no", "pan", "aadhaar"}


class NotSyntheticError(ValueError):
    pass


def assert_synthetic(df: pd.DataFrame) -> None:
    """Refuse anything that does not look like this module's own synthetic customers."""
    cols = {str(c).strip().lower() for c in df.columns}
    if cols & FORBIDDEN_COLUMNS:
        raise NotSyntheticError(f"columns that belong to real complaint or account data: {sorted(cols & FORBIDDEN_COLUMNS)}")
    if "customer_id" not in df.columns:
        raise NotSyntheticError("no customer_id column")
    ids = df["customer_id"].astype(str)
    if not ids.str.match(r"^SYN-C\d{5}$").all():
        raise NotSyntheticError("a customer ID does not start with SYN-C (synthetic customers only)")
    text = df.astype(str).to_csv(index=False)
    if re.search(r"(?<![A-Za-z0-9])\d{10,}", text):
        raise NotSyntheticError("long numbers that look like account, mobile or UTR numbers")


def _dob(rng, y0=1955, y1=2002):
    return f"{rng.randint(y0, y1)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"


def _person(rng):
    mid = rng.choice(MIDDLE)
    return " ".join(x for x in (rng.choice(FIRST), mid, rng.choice(LAST)) if x)


def _typo(rng, name):
    words = name.split()
    i = max(range(len(words)), key=lambda k: len(words[k]))
    w = words[i]
    if len(w) < 4:
        return name + "h"
    k = rng.randint(1, len(w) - 2)
    op = rng.choice(["swap", "drop", "double", "vowel"])
    if op == "swap":
        w = w[:k] + w[k + 1] + w[k] + w[k + 2:]
    elif op == "drop":
        w = w[:k] + w[k + 1:]
    elif op == "double":
        w = w[:k] + w[k] + w[k:]
    else:
        vow = "aeiou"
        js = [j for j, c in enumerate(w) if c.lower() in vow and j > 0]
        if js:
            j = rng.choice(js)
            w = w[:j] + rng.choice([v for v in vow if v != w[j].lower()]) + w[j + 1:]
    words[i] = w
    return " ".join(words)


def _translit(name):
    out, changed = [], False
    for w in name.split():
        rep = TRANSLIT.get(re.sub(r"[^A-Z]", "", w.upper()))
        if rep and not changed:
            out.append(rep)
            changed = True
        else:
            out.append(w)
    return " ".join(out) if changed else None


def _title(s):
    return " ".join(w.capitalize() if w.isupper() or w.islower() else w for w in str(s).replace(",", " ").split())


def _first_year(dob):
    m = re.search(r"(19|20)\d{2}", str(dob or ""))
    return int(m.group(0)) if m else None


def build(watch: pd.DataFrame, seed: int = 2026, mix: dict | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (customers, answer_key). watch is the list snapshot (data/watchlist.csv.gz)."""
    mix = {**MIX, **(mix or {})}
    rng = random.Random(seed)
    w = watch.fillna("").astype(str)
    prim = w[w["name_kind"] == "primary"]
    listed_clean = {re.sub(r"[^A-Z]", "", n.upper()) for n in w["name"]}
    people = prim[(prim["party_type"] == "individual") & (prim["name"].str.split().str.len() >= 2)]
    orgs = prim[(prim["party_type"] == "entity") & (prim["name"].str.len() >= 6)]
    good_alias = w[(w["name_kind"] == "alias") & (w["alias_quality"] == "good") & (w["party_type"] == "individual")
                   & (w["name"].str.split().str.len() >= 2)]

    def pick(df, n, by_list=True):
        """n rows, spread across lists so UN, OFAC and UAPA all appear."""
        if df.empty or n <= 0:
            return df.head(0)
        if not by_list:
            return df.sample(n=min(n, len(df)), random_state=rng.randint(0, 10**6))
        groups = list(df.groupby("list"))
        share = {k: max(1, n // len(groups)) for k, _ in groups}
        out = [g.sample(n=min(share[k], len(g)), random_state=rng.randint(0, 10**6)) for k, g in groups]
        got = pd.concat(out)
        if len(got) < n:
            rest = df.drop(got.index)
            got = pd.concat([got, rest.sample(n=min(n - len(got), len(rest)), random_state=rng.randint(0, 10**6))])
        return got.head(n)

    cust, key = [], []

    def add(name, ptype, dob, nat, case, truth, lst="", ref=""):
        cid = f"SYN-C{len(cust) + 1:05d}"
        cust.append(dict(customer_id=cid, full_name=name, party_type=ptype, dob=dob if ptype == "individual" else "",
                         nationality=nat, city=rng.choice(CITIES),
                         segment=rng.choice(["Retail", "Retail", "Retail", "NRI", "Small business"]) if ptype == "individual"
                         else rng.choice(["MSME", "Corporate", "Trade finance"])))
        key.append(dict(customer_id=cid, truth=truth, case_type=case, true_list=lst, true_ref=ref))

    # clean people and companies
    n = 0
    while n < mix["clean_person"]:
        nm = _person(rng)
        if re.sub(r"[^A-Z]", "", nm.upper()) in listed_clean:
            continue
        add(nm, "individual", _dob(rng), "India", "clean", "no match")
        n += 1
    n = 0
    while n < mix["clean_company"]:
        nm = f"{rng.choice(CO_A)} {rng.choice(CO_B)} {rng.choice(CO_C)}"
        if re.sub(r"[^A-Z]", "", nm.upper()) in listed_clean:
            continue
        add(nm, "entity", "", "India", "clean", "no match")
        n += 1

    # namesakes: same name, different person (birth year far away, Indian)
    for _, r in pick(people, mix["namesake"]).iterrows():
        y = _first_year(r["dob"])
        yy = (y + rng.choice([-1, 1]) * rng.randint(8, 20)) if y else rng.randint(1975, 2002)
        yy = min(max(yy, 1940), 2004)
        add(_title(r["name"]), "individual", f"{yy}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}", "India",
            "namesake", "no match")
    # one shared word (usually the surname)
    for _, r in pick(people, mix["shared_word"]).iterrows():
        words = _title(r["name"]).split()
        keep = words[-1] if len(words[-1]) > 2 else words[0]
        add(f"{rng.choice(FIRST)} {keep}", "individual", _dob(rng), "India", "shared word", "no match")

    # true matches, disguised
    kinds = ["spelling", "swapped order", "dropped middle", "transliteration", "alias", "initial", "two changes"]
    for i, (_, r) in enumerate(pick(people, mix["variant_person"]).iterrows()):
        base = _title(r["name"])
        words = base.split()
        kind = kinds[i % len(kinds)]
        nm = None
        if kind == "swapped order":
            nm = " ".join(words[::-1])
        elif kind == "dropped middle" and len(words) >= 3:
            nm = " ".join([words[0], words[-1]])
        elif kind == "transliteration":
            nm = _translit(base)
        elif kind == "alias":
            al = good_alias[(good_alias["list"] == r["list"]) & (good_alias["list_ref"] == r["list_ref"])]
            nm = _title(al.iloc[0]["name"]) if len(al) else None
        elif kind == "initial" and len(words) >= 2:
            nm = " ".join([words[0][0] + "."] + words[1:])
        elif kind == "two changes":   # spelling slip in two places, then the order swapped
            nm = " ".join(_typo(rng, _typo(rng, base)).split()[::-1])
        if not nm or nm == base:
            kind, nm = "spelling", _typo(rng, base)
        y = _first_year(r["dob"])
        dob = f"{y}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}" if y else ""
        nat = (r["nationality"].split(";")[0].strip() or "Not known")[:40]
        add(nm, "individual", dob, nat, kind, "match", r["list"], r["list_ref"])
    for _, r in pick(people, mix["exact_person"]).iterrows():
        y = _first_year(r["dob"])
        dob = f"{y}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}" if y else ""
        add(_title(r["name"]), "individual", dob, (r["nationality"].split(";")[0].strip() or "Not known")[:40],
            "exact", "match", r["list"], r["list_ref"])
    for i, (_, r) in enumerate(pick(orgs, mix["variant_company"]).iterrows()):
        base = _title(r["name"])
        nm = f"{base} {rng.choice(['Pvt Ltd', 'Trading LLC', 'Ltd'])}" if i % 2 == 0 else _typo(rng, base)
        add(nm, "entity", "", "Not known", "company suffix" if i % 2 == 0 else "spelling", "match", r["list"], r["list_ref"])
    for _, r in pick(orgs, mix["exact_company"]).iterrows():
        add(_title(r["name"]), "entity", "", "Not known", "exact", "match", r["list"], r["list_ref"])

    customers = pd.DataFrame(cust)
    answer = pd.DataFrame(key)
    order = rng.sample(range(len(customers)), len(customers))   # shuffle so matches are not all at the end
    customers = customers.iloc[order].reset_index(drop=True)
    answer = answer.iloc[order].reset_index(drop=True)
    ids = {old: f"SYN-C{i + 1:05d}" for i, old in enumerate(customers["customer_id"])}
    customers["customer_id"] = customers["customer_id"].map(ids)
    answer["customer_id"] = answer["customer_id"].map(ids)
    assert_synthetic(customers)
    return customers, answer
