"""Ask ARGUS (Phase 11): the 115 NCRP questions in 8 groups.

Every answer is worked out from the loaded file on this computer: no AI service, nothing is sent anywhere.
Each answer is (headline, table or None, note or None). When a question needs a column the file does not
have, the answer says which column is missing instead of guessing.

Terms used (NCRP export):
- Original account   = "Account Number" (the account the row is about, at its layer).
- Beneficiary account = "Money transfer TO Account" (where money went next).
- Complaint           = one acknowledgement number.
- Disputed amount of a complaint = Disputed Amount on its first-layer rows (Transaction Amount where blank),
  counted ONCE per complaint. Layer-wise disputed totals add the column row by row, as the question asks.
Account numbers are masked (last 4 digits) unless "Show real account IDs" is on. Leads, never verdicts.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

UNITS = {"lakh": (1e5, "₹ lakh"), "crore": (1e7, "₹ crore")}

GROUPS = [
    ("📍 Places", "Geographical hotspots", range(1, 15)),
    ("🕸️ Mule hubs", "Account concentration and networks", range(15, 31)),
    ("💸 Money flow", "Fund movement and layers", range(31, 51)),
    ("🔗 Network linkages", "Connected accounts and complaints", range(51, 61)),
    ("🧪 Data checks", "Missing, duplicate and inconsistent records", range(61, 81)),
    ("🎭 Fraud typology", "Modus operandi and patterns", range(81, 93)),
    ("🕒 Time", "Reporting and transaction trends", range(93, 103)),
    ("✅ Action", "Action and disposition", range(103, 116)),
]

Q = {
    1: "Which States have the highest number of NCRP complaints?",
    2: "Which Districts have the highest number of NCRP complaints?",
    3: "Which States account for the highest aggregate disputed amount?",
    4: "Which Districts account for the highest aggregate disputed amount?",
    5: "Which States have the highest average disputed amount per complaint?",
    6: "Which Districts have the highest average disputed amount per complaint?",
    7: "Which States have the highest concentration of complaints involving Account Takeover?",
    8: "Which Districts have the highest concentration of complaints involving Account Takeover?",
    9: "Which States have the highest number of complaints involving multiple transaction layers?",
    10: "Which Districts have the highest number of complaints involving multiple transaction layers?",
    11: "Are common beneficiary account numbers appearing in complaints registered across different States?",
    12: "Are particular Districts repeatedly appearing in complaints involving the same modus operandi?",
    13: "Which States have the highest number of complaints involving onward fund transfers?",
    14: "Which Districts have the highest number of complaints involving onward fund transfers?",
    15: "Which original account numbers appear most frequently across the entire NCRP transaction database?",
    16: "Which beneficiary account numbers appear most frequently across the entire database?",
    17: "How many original account numbers are associated with more than one NCRP acknowledgement number?",
    18: "How many beneficiary account numbers are associated with more than one NCRP acknowledgement number?",
    19: "Which account numbers are associated with the highest number of distinct NCRP complaints?",
    20: "Which beneficiary account numbers are associated with the highest number of distinct originating account numbers?",
    21: "Which beneficiary account numbers receive funds from multiple originating accounts?",
    22: "Which originating account numbers transfer funds to multiple beneficiary accounts?",
    23: "Which accounts appear repeatedly across different States and Districts?",
    24: "Which accounts are appearing across different modus operandi categories?",
    25: "Which accounts are appearing at multiple transaction layers?",
    26: "Which beneficiary accounts have the highest aggregate amount received through onward fund transfers?",
    27: "Which accounts have the highest combined transaction amount and disputed amount across multiple complaints?",
    28: "Are there common beneficiary accounts connecting multiple NCRP acknowledgement numbers and multiple beneficiary banks?",
    29: "Which accounts have the highest number of associated transaction records, and what proportion of the total dataset do they represent?",
    30: "Can any common account clusters be identified based on repeated originating accounts, beneficiary accounts and transaction references?",
    31: "What is the aggregate amount of onward fund transfers recorded in the entire dataset?",
    32: "Which beneficiary banks receive the highest aggregate onward transfer amounts?",
    33: "Which beneficiary banks appear most frequently in onward fund transfer records?",
    34: "Which beneficiary accounts receive the highest number of individual fund transfers?",
    35: "Which beneficiary accounts receive funds from the highest number of distinct originating accounts?",
    36: "Which transaction layers account for the highest aggregate onward transfer amount?",
    37: "What is the aggregate transaction amount associated with each layer?",
    38: "What is the aggregate disputed amount associated with each layer?",
    39: "How many transaction records are available at each layer?",
    40: "How many distinct NCRP complaints involve transactions recorded across more than three layers?",
    41: "What is the average onward transfer amount at each transaction layer?",
    42: "Which beneficiary banks are associated with transactions appearing across multiple layers?",
    43: "How many transactions have an onward transfer amount equal to the original transaction amount?",
    44: "How many transactions have an onward transfer amount lower than the original transaction amount?",
    45: "How many transactions have an onward transfer amount higher than the original transaction amount?",
    46: "What is the difference between the original disputed amount and the recorded onward transfer amount?",
    47: "Which beneficiary accounts are associated with the highest cumulative onward transfer amount across multiple NCRP complaints?",
    48: "Are there common UTR numbers appearing in the original transaction and onward transfer records?",
    49: "Which banks are most frequently appearing as onward beneficiaries across different modus operandi categories?",
    50: "What proportion of the total disputed amount has corresponding onward transfer information available in the dataset?",
    51: "How many distinct NCRP acknowledgement numbers are linked through common originating account numbers?",
    52: "How many distinct NCRP acknowledgement numbers are linked through common beneficiary account numbers?",
    53: "Which beneficiary accounts connect the highest number of distinct originating accounts?",
    54: "Are identical transaction UTR numbers appearing against multiple NCRP acknowledgement numbers?",
    55: "Are identical beneficiary account numbers associated with different beneficiary banks in the dataset?",
    56: "Which originating accounts and beneficiary accounts are repeatedly connected through multiple transaction records?",
    57: "Are common accounts appearing across different States, Districts and modus operandi categories?",
    58: "Which accounts are connected to the largest number of distinct transaction references?",
    59: "Are there common account linkages between complaints involving different cybercrime subcategories?",
    60: "Which account clusters have the highest combined number of complaints and aggregate disputed amounts?",
    61: "How many transaction records have missing District information?",
    62: "How many transaction records have missing Account Number information?",
    63: "How many transaction records have missing original Transaction ID/UTR information?",
    64: "How many transaction records have missing Action information?",
    65: "How many transaction records have missing Modus Operandi information?",
    66: "How many transaction records have missing onward beneficiary bank details?",
    67: "How many transaction records have missing onward beneficiary account details?",
    68: "How many transaction records have missing onward Transaction ID/UTR details?",
    69: "How many transaction records have missing onward transfer amount details?",
    70: "Are there duplicate original Transaction ID/UTR numbers in the dataset?",
    71: "Are there duplicate onward Transaction ID/UTR numbers in the dataset?",
    72: "Are identical UTR numbers associated with different transaction amounts or account numbers?",
    73: "Are there instances where the same NCRP acknowledgement number and transaction reference appear more than once?",
    74: "Are there instances where the disputed amount exceeds the original transaction amount?",
    75: "Are there instances where the onward transfer amount exceeds the original transaction amount?",
    76: "Are there records where the original transaction amount is zero or negative?",
    77: "Are there records where the onward transfer amount is zero or negative?",
    78: "Are there inconsistencies between the number of transaction records and the number of distinct acknowledgement numbers?",
    79: "Are there account numbers recorded in different formats, potentially resulting in duplicate account identification?",
    80: "Are there inconsistencies in State and District naming conventions that may affect geographical aggregation?",
    81: "Which modus operandi accounts for the highest number of transaction records?",
    82: "Which modus operandi accounts for the highest aggregate disputed amount?",
    83: "Which modus operandi has the highest average disputed amount per complaint?",
    84: "Which modus operandi has the highest average number of transaction records per complaint?",
    85: "Which modus operandi is most frequently associated with higher transaction layers?",
    86: "Which modus operandi has the highest number of onward fund transfer records?",
    87: "Which beneficiary banks appear most frequently in Account Takeover-related complaints?",
    88: "Which States have the highest concentration of Investment Fraud complaints?",
    89: "Which Districts have the highest concentration of Digital Arrest complaints?",
    90: "Which modus operandi categories have the highest concentration of common beneficiary accounts?",
    91: "Which cybercrime subcategories have the highest average number of onward beneficiaries per complaint?",
    92: "Which modus operandi categories have the highest aggregate onward transfer amount?",
    93: "Which months have the highest number of NCRP complaints?",
    94: "Which months have the highest number of transaction records?",
    95: "Which months account for the highest aggregate disputed amount?",
    96: "Which days of the week have the highest number of transaction records?",
    97: "What is the average time gap between the transaction date and complaint registration date?",
    98: "How many complaints were registered within 24 hours of the disputed transaction?",
    99: "How many complaints were registered after a delay exceeding 7 days?",
    100: "What is the average time gap between complaint registration and bank reporting/escalation?",
    101: "Which months have the highest number of transactions involving onward fund transfers?",
    102: "Is there any identifiable monthly trend in the number of transaction records associated with higher layers?",
    103: "What is the distribution of transaction records across the different Action categories?",
    104: "How many transactions are recorded under 'Transaction put on hold'?",
    105: "What is the aggregate disputed amount associated with transactions marked as 'Transaction put on hold'?",
    106: "How many transactions are recorded under 'Money transfer TO'?",
    107: "What is the aggregate onward transfer amount associated with transactions marked as 'Money transfer TO'?",
    108: "How many transactions have been reassigned back to the Bank?",
    109: "How many transactions have been reassigned back to the LEA?",
    110: "How many transactions are recorded as ATM withdrawals?",
    111: "How many transactions are recorded as POS withdrawals?",
    112: "How many transactions are recorded as cheque withdrawals?",
    113: "How many transactions are recorded under AEPS withdrawals?",
    114: "What is the aggregate transaction amount associated with each withdrawal category?",
    115: "Which Action categories account for the highest number of transactions with missing onward transfer details?",
}

COLNAME = {  # how the file's columns are called in answers
    "state": "State", "district": "District", "subcategory": "Sub Category of Complaint", "modus": "Modus operandi",
    "account": "Account Number", "onward_account": "Money transfer TO Account", "onward_bank": "Money transfer TO Bank",
    "onward_utr": "Money transfer TO UTR", "onward_amount": "Money transfer TO Amount", "utr": "Transaction Id / UTR",
    "disputed": "Disputed Amount", "amount": "Transaction Amount", "layer": "Layers", "action": "Action",
    "ts": "Transaction Date", "complaint_date": "Complaint Date", "escalation_ts": "Date & time of reporting / escalation",
}
TOP = 15


class Ctx:
    """Everything an answer needs, built once per question from the filtered view."""

    def __init__(self, v, unit="lakh", show_ids=False, alias=None):
        self.R = v["rows"].copy() if v.get("rows") is not None else pd.DataFrame()
        self.C = v["complaints"].copy()
        self.unit, self.show_ids, self.alias = unit, show_ids, alias or {}
        self.div, self.ml = UNITS[unit]
        if len(self.R):
            st = self.C.set_index("complaint_id")[["state", "district", "subcategory", "modus"]]
            for c in st.columns:
                self.R["c_" + c] = self.R["complaint_id"].map(st[c])

    # ---- helpers
    def has(self, *cols):
        R = self.R
        return all(c in R.columns and R[c].notna().any() for c in cols) if len(R) else False

    def missing(self, *cols):
        need = [COLNAME.get(c, c) for c in cols if not (len(self.R) and c in self.R.columns and self.R[c].notna().any())]
        return (f"The file has no usable {', '.join(need)} column, so this cannot be answered from it. "
                f"Match the column in the left panel if it is there under another name."), None, None

    def m(self, x):
        return f"₹ {x / self.div:,.2f} {self.ml.split()[1]}"

    def acct(self, a):
        if a is None or (not isinstance(a, str) and pd.isna(a)):
            return "(blank)"
        a = str(a)
        if self.show_ids:
            return a
        if a in self.alias:
            return self.alias[a]
        d = re.sub(r"\D", "", a)
        return "XXXX" + (d[-4:] if len(d) >= 4 else a[-4:])

    def money_col(self, s):
        return (s / self.div).round(2)


def _top(series, n=TOP):
    return series.sort_values(ascending=False).head(n)


def _place(C, by):
    c = C.copy()
    if by == "district":
        c = c.dropna(subset=["district"])
        c["place"] = c["district"] + ", " + c["state"].fillna("?")
    else:
        c = c.dropna(subset=["state"])
        c["place"] = c["state"]
    return c


def _contains(s, *words):
    s = s.fillna("").astype(str).str.lower()
    out = pd.Series(False, index=s.index)
    for w in words:
        out |= s.str.contains(w, regex=False)
    return out


def _labelled(C, *words):
    """Complaints whose Sub category OR Modus operandi mentions any of the words (case ignored)."""
    return _contains(C["subcategory"], *words) | _contains(C["modus"], *words)


def _acct_long(R):
    """Every account appearance: original accounts at their layer and beneficiary accounts one layer down."""
    a = R.dropna(subset=["acct_key"]).assign(key=lambda x: x["acct_key"], shown=lambda x: x["account"], role="original", L=lambda x: x["layer"])
    b = R.dropna(subset=["onward_key"]).assign(key=lambda x: x["onward_key"], shown=lambda x: x["onward_account"], role="beneficiary",
                                               L=lambda x: x["layer"] + 1)
    cols = ["key", "shown", "role", "L", "complaint_id", "c_state", "c_district", "c_modus", "c_subcategory", "utr_key", "onward_utr_key",
            "amount", "disputed", "onward_amount"]
    return pd.concat([a[cols], b[cols]], ignore_index=True)


def _clusters(R, C):
    """Connected groups: complaints joined when they share an account (original or beneficiary) or a UTR."""
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    for col, tag in (("acct_key", "A"), ("onward_key", "A"), ("utr_key", "U"), ("onward_utr_key", "U")):
        sub = R.dropna(subset=[col])
        for cid, key in zip(sub["complaint_id"], sub[col]):
            union("C:" + str(cid), tag + ":" + str(key))
    comp = pd.Series({cid: find("C:" + str(cid)) for cid in C["complaint_id"]})
    g = C.assign(cl=C["complaint_id"].map(comp)).groupby("cl").agg(complaints=("complaint_id", "count"), disputed=("loss", "sum"),
                                                                    states=("state", "nunique"))
    accts = {}
    for col in ("acct_key", "onward_key"):
        sub = R.dropna(subset=[col])
        for cid, key in zip(sub["complaint_id"], sub[col]):
            accts.setdefault(comp.get(cid), set()).add(key)
    g["accounts"] = [len(accts.get(i, ())) for i in g.index]
    return g[g["complaints"] >= 2].sort_values(["complaints", "disputed"], ascending=False)


# =====================================================================================================
def answer(qn: int, ctx: Ctx):
    try:
        return _answer(qn, ctx)
    except Exception as e:  # never break the page on an odd file
        return f"This question could not be worked out on this file ({type(e).__name__}: {e}).", None, None


def _answer(qn, x: Ctx):  # noqa: C901  (one branch per question, kept flat so each formula is easy to read)
    R, C = x.R, x.C
    if R.empty:
        return ("These questions need an NCRP-style file (one row per account per layer). The loaded file is a transfer list, "
                "so use the Dashboard and Hub tabs instead."), None, None
    nC = len(C)

    # ------------------------------------------------------------ 1. PLACES
    if qn in (1, 2):
        by = "state" if qn == 1 else "district"
        if C[by].isna().all():
            return x.missing(by)
        c = _place(C, by)
        t = c.groupby("place").agg(Complaints=("complaint_id", "count"), Disputed=("loss", "sum")).sort_values("Complaints", ascending=False)
        t["Share"] = (t["Complaints"] / nC * 100).round(1)
        top = t.index[0]
        return (f"{top} has the most complaints: {int(t.iloc[0]['Complaints']):,} of {nC:,} ({t.iloc[0]['Share']:.0f}%).",
                _tbl(t.head(TOP), x, money=["Disputed"], pct=["Share"]), "One complaint = one acknowledgement number.")
    if qn in (3, 4):
        by = "state" if qn == 3 else "district"
        if C[by].isna().all():
            return x.missing(by)
        c = _place(C, by)
        t = c.groupby("place").agg(Disputed=("loss", "sum"), Complaints=("complaint_id", "count")).sort_values("Disputed", ascending=False)
        t["Share"] = (t["Disputed"] / C["loss"].sum() * 100).round(1)
        return (f"{t.index[0]} accounts for the highest disputed amount: {x.m(t.iloc[0]['Disputed'])} ({t.iloc[0]['Share']:.0f}% of the total).",
                _tbl(t.head(TOP), x, money=["Disputed"], pct=["Share"]), _DISP_NOTE)
    if qn in (5, 6):
        by = "state" if qn == 5 else "district"
        if C[by].isna().all():
            return x.missing(by)
        c = _place(C, by)
        t = c.groupby("place").agg(Complaints=("complaint_id", "count"), Average=("loss", "mean"), Disputed=("loss", "sum"))
        t = t[t["Complaints"] >= 3].sort_values("Average", ascending=False)
        if t.empty:
            return "No place has 3 or more complaints, so averages would not be meaningful.", None, None
        return (f"{t.index[0]} has the highest average disputed amount per complaint: {x.m(t.iloc[0]['Average'])} "
                f"over {int(t.iloc[0]['Complaints']):,} complaints.",
                _tbl(t.head(TOP), x, money=["Average", "Disputed"]), "Places with fewer than 3 complaints are left out, so one large case does not top the list.")
    if qn in (7, 8, 88, 89):
        words = {7: ("takeover", "take over"), 8: ("takeover", "take over"), 88: ("invest", "trading"), 89: ("digital arrest",)}[qn]
        label = {7: "Account Takeover", 8: "Account Takeover", 88: "Investment Fraud", 89: "Digital Arrest"}[qn]
        by = "district" if qn in (8, 89) else "state"
        if C["subcategory"].isna().all() and C["modus"].isna().all():
            return x.missing("subcategory", "modus")
        hit = _labelled(C, *words)
        if not hit.any():
            seen = pd.concat([C["subcategory"], C["modus"]]).dropna().value_counts().head(8).index
            return (f"No complaint in these filters is labelled {label} in Sub category or Modus operandi. "
                    f"Labels in the file include: {', '.join(seen)}."), None, None
        c = _place(C.assign(hit=hit), by)
        t = c.groupby("place").agg(Complaints=("complaint_id", "count"), Matching=("hit", "sum"))
        t = t[t["Matching"] > 0]
        t["Share of place"] = (t["Matching"] / t["Complaints"] * 100).round(1)
        t = t.sort_values(["Matching", "Share of place"], ascending=False)
        return (f"{int(hit.sum()):,} complaints are labelled {label}. {t.index[0]} has the most: {int(t.iloc[0]['Matching']):,} "
                f"({t.iloc[0]['Share of place']:.0f}% of its complaints).",
                _tbl(t.head(TOP), x, pct=["Share of place"]), f"Matched on the words {', '.join(repr(w) for w in words)} in Sub category or Modus operandi.")
    if qn in (9, 10):
        by = "state" if qn == 9 else "district"
        if not x.has("layer"):
            return x.missing("layer")
        c = _place(C.assign(multi=C["n_layers"] > 1), by)
        t = c.groupby("place").agg(Complaints=("complaint_id", "count"), Multi=("multi", "sum")).sort_values("Multi", ascending=False)
        t["Share"] = (t["Multi"] / t["Complaints"] * 100).round(1)
        t = t.rename(columns={"Multi": "With 2+ layers"})
        return (f"{int(C['n_layers'].gt(1).sum()):,} complaints have records at more than one layer. "
                f"{t.index[0]} has the most: {int(t.iloc[0]['With 2+ layers']):,}.", _tbl(t.head(TOP), x, pct=["Share"]), None)
    if qn == 11:
        if not x.has("onward_account"):
            return x.missing("onward_account")
        b = R.dropna(subset=["onward_key"])
        t = b.groupby("onward_key").agg(Account=("onward_account", "first"), States=("c_state", "nunique"), Complaints=("complaint_id", "nunique"),
                                         Amount=("onward_amount", "sum"))
        t = t[t["States"] >= 2].sort_values(["States", "Complaints"], ascending=False)
        if t.empty:
            return "No. No beneficiary account in these filters appears in complaints from more than one State.", None, None
        t["Account"] = t["Account"].map(x.acct)
        return (f"Yes. {len(t):,} beneficiary accounts appear in complaints from 2 or more States; the widest spans {int(t.iloc[0]['States'])} States.",
                _tbl(t.head(TOP).set_index("Account"), x, money=["Amount"]), _LEAD)
    if qn == 12:
        if C["modus"].isna().all():
            return x.missing("modus")
        c = _place(C.dropna(subset=["modus"]), "district")
        t = c.groupby(["place", "modus"]).size().rename("Complaints").reset_index()
        t = t[t["Complaints"] >= 2].sort_values("Complaints", ascending=False)
        if t.empty:
            return "No district has two or more complaints with the same modus operandi in these filters.", None, None
        top = t.iloc[0]
        return (f"Yes. {len(t):,} district and modus pairs repeat. The most repeated: {top['place']} with "
                f"'{top['modus']}' ({int(top['Complaints'])} complaints).",
                t.head(TOP).rename(columns={"place": "District", "modus": "Modus operandi"}), None)
    if qn in (13, 14):
        by = "state" if qn == 13 else "district"
        c = _place(C, by)
        t = c.groupby("place").agg(Complaints=("complaint_id", "count"), Onward=("has_onward", "sum")).sort_values("Onward", ascending=False)
        t["Share"] = (t["Onward"] / t["Complaints"] * 100).round(1)
        t = t.rename(columns={"Onward": "With onward transfer"})
        return (f"{int(C['has_onward'].sum()):,} complaints have at least one onward transfer recorded. "
                f"{t.index[0]} has the most: {int(t.iloc[0]['With onward transfer']):,}.", _tbl(t.head(TOP), x, pct=["Share"]),
                "Onward transfer = a Money transfer TO Account or Amount on any row of the complaint.")

    # ------------------------------------------------------------ 2. MULE HUBS
    if qn in (15, 16, 34):
        col, key, label = ("account", "acct_key", "original") if qn == 15 else ("onward_account", "onward_key", "beneficiary")
        if not x.has(col):
            return x.missing(col)
        sub = R.dropna(subset=[key])
        amt = "amount" if qn == 15 else "onward_amount"
        t = sub.groupby(key).agg(Account=(col, "first"), Records=("complaint_id", "size"), Complaints=("complaint_id", "nunique"),
                                 Amount=(amt, "sum")).sort_values(["Records", "Complaints"], ascending=False)
        t["Account"] = t["Account"].map(x.acct)
        r0 = t.iloc[0]
        return (f"The most frequent {label} account ({r0['Account']}) appears in {int(r0['Records']):,} records across "
                f"{int(r0['Complaints']):,} complaints.", _tbl(t.head(TOP).set_index("Account"), x, money=["Amount"]), _LEAD)
    if qn in (17, 18):
        key = "acct_key" if qn == 17 else "onward_key"
        if not x.has(key.replace("_key", "").replace("acct", "account").replace("onward", "onward_account") if False else key):
            return x.missing("account" if qn == 17 else "onward_account")
        n = R.dropna(subset=[key]).groupby(key)["complaint_id"].nunique()
        many = int((n > 1).sum())
        dist = n.clip(upper=6).value_counts().sort_index()
        tb = pd.DataFrame({"Complaints per account": [str(i) if i < 6 else "6 or more" for i in dist.index], "Accounts": dist.values})
        label = "original" if qn == 17 else "beneficiary"
        return (f"{many:,} of {len(n):,} {label} accounts ({many / len(n) * 100:.1f}%) are linked to more than one acknowledgement number.",
                tb, None)
    if qn == 19:
        L = _acct_long(R)
        if L.empty:
            return x.missing("account")
        t = L.groupby("key").agg(Account=("shown", "first"), Complaints=("complaint_id", "nunique"), Records=("complaint_id", "size"),
                                 Roles=("role", lambda s: ", ".join(sorted(set(s))))).sort_values("Complaints", ascending=False)
        t["Account"] = t["Account"].map(x.acct)
        return (f"{t.iloc[0]['Account']} is linked to the most complaints: {int(t.iloc[0]['Complaints']):,}.",
                t.head(TOP).set_index("Account"), "Counts the account whether it appears as an original or a beneficiary account.")
    if qn in (20, 21, 35, 53):
        if not x.has("onward_account", "account"):
            return x.missing("onward_account", "account")
        b = R.dropna(subset=["onward_key", "acct_key"])
        t = b.groupby("onward_key").agg(Account=("onward_account", "first"), Originators=("acct_key", "nunique"),
                                         Complaints=("complaint_id", "nunique"), Amount=("onward_amount", "sum")).sort_values(["Originators", "Amount"], ascending=False)
        t["Account"] = t["Account"].map(x.acct)
        multi = t[t["Originators"] >= 2]
        if qn == 21:
            return (f"{len(multi):,} beneficiary accounts receive funds from 2 or more originating accounts.",
                    _tbl(multi.head(TOP).set_index("Account"), x, money=["Amount"]), _LEAD)
        return (f"{t.iloc[0]['Account']} receives from the most distinct originating accounts: {int(t.iloc[0]['Originators'])}.",
                _tbl(t.head(TOP).set_index("Account"), x, money=["Amount"]), _LEAD)
    if qn == 22:
        if not x.has("onward_account", "account"):
            return x.missing("onward_account", "account")
        b = R.dropna(subset=["onward_key", "acct_key"])
        t = b.groupby("acct_key").agg(Account=("account", "first"), Beneficiaries=("onward_key", "nunique"),
                                       Complaints=("complaint_id", "nunique"), Amount=("onward_amount", "sum"))
        t = t[t["Beneficiaries"] >= 2].sort_values(["Beneficiaries", "Amount"], ascending=False)
        if t.empty:
            return "No originating account sends money to more than one beneficiary account in these filters.", None, None
        t["Account"] = t["Account"].map(x.acct)
        return (f"{len(t):,} originating accounts send money to 2 or more beneficiary accounts (fan-out). The widest sends to "
                f"{int(t.iloc[0]['Beneficiaries'])}.", _tbl(t.head(TOP).set_index("Account"), x, money=["Amount"]), _LEAD)
    if qn in (23, 24, 57):
        L = _acct_long(R)
        t = L.groupby("key").agg(Account=("shown", "first"), States=("c_state", "nunique"), Districts=("c_district", "nunique"),
                                 Modus=("c_modus", "nunique"), Complaints=("complaint_id", "nunique"))
        if qn == 23:
            t = t[(t["States"] >= 2) | (t["Districts"] >= 2)].sort_values(["States", "Districts", "Complaints"], ascending=False)
            head = f"{len(t):,} accounts appear in complaints from 2 or more States or Districts."
        elif qn == 24:
            if C["modus"].isna().all():
                return x.missing("modus")
            t = t[t["Modus"] >= 2].sort_values(["Modus", "Complaints"], ascending=False)
            head = f"{len(t):,} accounts appear under 2 or more modus operandi categories."
        else:
            if C["modus"].isna().all():
                return x.missing("modus")
            t = t[(t["States"] >= 2) & (t["Districts"] >= 2) & (t["Modus"] >= 2)].sort_values(["States", "Complaints"], ascending=False)
            head = f"{len(t):,} accounts span 2 or more States, Districts AND modus operandi categories at the same time."
        if t.empty:
            return head.replace(f"{0:,} accounts", "No account") + " None in these filters.", None, None
        t["Account"] = t["Account"].map(x.acct)
        return head, t.head(TOP).set_index("Account"), _LEAD
    if qn == 25:
        if not x.has("layer"):
            return x.missing("layer")
        L = _acct_long(R).dropna(subset=["L"])
        t = L.groupby("key").agg(Account=("shown", "first"), Layers=("L", "nunique"),
                                 Which=("L", lambda s: ", ".join(str(int(i)) for i in sorted(set(s)))), Complaints=("complaint_id", "nunique"))
        t = t[t["Layers"] >= 2].sort_values(["Layers", "Complaints"], ascending=False)
        if t.empty:
            return "No account appears at more than one layer in these filters.", None, None
        t["Account"] = t["Account"].map(x.acct)
        return (f"{len(t):,} accounts appear at 2 or more layers (for example as a first receiver in one complaint and a later hop in another).",
                t.head(TOP).set_index("Account").rename(columns={"Which": "Layers seen"}),
                "A beneficiary account is placed one layer below the row that sent to it.")
    if qn in (26, 47):
        if not x.has("onward_account", "onward_amount"):
            return x.missing("onward_account", "onward_amount")
        b = R.dropna(subset=["onward_key"])
        t = b.groupby("onward_key").agg(Account=("onward_account", "first"), Amount=("onward_amount", "sum"),
                                         Complaints=("complaint_id", "nunique"), Transfers=("complaint_id", "size"))
        if qn == 47:
            t = t[t["Complaints"] >= 2]
        t = t.sort_values("Amount", ascending=False)
        if t.empty:
            return "No beneficiary account receives onward transfers from more than one complaint in these filters.", None, None
        t["Account"] = t["Account"].map(x.acct)
        extra = " across 2 or more complaints" if qn == 47 else ""
        return (f"{t.iloc[0]['Account']} received the most through onward transfers{extra}: {x.m(t.iloc[0]['Amount'])}.",
                _tbl(t.head(TOP).set_index("Account"), x, money=["Amount"]), _LEAD)
    if qn == 27:
        a = R.dropna(subset=["acct_key"])
        t = a.groupby("acct_key").agg(Account=("account", "first"), Complaints=("complaint_id", "nunique"), Transaction=("amount", "sum"),
                                       Disputed=("disputed", "sum"))
        t = t[t["Complaints"] >= 2]
        t["Combined"] = t["Transaction"] + t["Disputed"]
        t = t.sort_values("Combined", ascending=False)
        if t.empty:
            return "No account appears in more than one complaint in these filters.", None, None
        t["Account"] = t["Account"].map(x.acct)
        return (f"{t.iloc[0]['Account']} has the highest combined amount across {int(t.iloc[0]['Complaints'])} complaints: "
                f"{x.m(t.iloc[0]['Combined'])}.", _tbl(t.head(TOP).set_index("Account"), x, money=["Transaction", "Disputed", "Combined"]),
                "Combined = Transaction Amount + Disputed Amount on the account's own rows, as the question asks. The two overlap, so read it as a ranking, not a total.")
    if qn in (28, 55):
        if not x.has("onward_account", "onward_bank"):
            return x.missing("onward_account", "onward_bank")
        b = R.dropna(subset=["onward_key"])
        t = b.groupby("onward_key").agg(Account=("onward_account", "first"), Complaints=("complaint_id", "nunique"),
                                         Banks=("onward_bank", "nunique"), Names=("onward_bank", lambda s: ", ".join(sorted(set(s.dropna())))[:80]))
        t = t[(t["Banks"] >= 2) & (t["Complaints"] >= (2 if qn == 28 else 1))].sort_values(["Banks", "Complaints"], ascending=False)
        if t.empty:
            msg = ("No. No beneficiary account links 2+ complaints AND 2+ banks in these filters." if qn == 28 else
                   "No. Every beneficiary account is recorded against one bank only.")
            return msg, None, None
        t["Account"] = t["Account"].map(x.acct)
        head = (f"Yes. {len(t):,} beneficiary accounts connect 2+ acknowledgement numbers and are recorded under 2+ banks." if qn == 28 else
                f"Yes. {len(t):,} beneficiary account numbers are recorded against more than one bank name.")
        return head, t.head(TOP).set_index("Account").rename(columns={"Names": "Banks recorded"}), \
            "Often a spelling difference in the bank name, sometimes a wrong account number: check before treating it as a link."
    if qn == 29:
        L = _acct_long(R)
        t = L.groupby("key").agg(Account=("shown", "first"), Records=("complaint_id", "size"), Complaints=("complaint_id", "nunique"))
        t["% of records"] = (t["Records"] / len(R) * 100).round(2)
        t = t.sort_values("Records", ascending=False)
        t["Account"] = t["Account"].map(x.acct)
        top10 = t["Records"].head(10).sum() / len(R) * 100
        return (f"{t.iloc[0]['Account']} has the most records ({int(t.iloc[0]['Records']):,}, {t.iloc[0]['% of records']:.2f}% of {len(R):,}). "
                f"The top 10 accounts together touch {top10:.1f}% of all records.", t.head(TOP).set_index("Account"), None)
    if qn in (30, 60):
        cl = _clusters(R, C)
        if cl.empty:
            return "No cluster: no two complaints share an account or a UTR in these filters.", None, None
        cl = cl.reset_index(drop=True)
        cl.index = [f"Cluster {i + 1}" for i in range(len(cl))]
        if qn == 60:
            cl = cl.sort_values(["complaints", "disputed"], ascending=False)
        out = pd.DataFrame({"Complaints": cl["complaints"], "Accounts": cl["accounts"], "States": cl["states"],
                            "Disputed": cl["disputed"]})
        note = "Cluster = complaints that share an original account, beneficiary account or UTR, directly or through a chain of such links."
        head = (f"Yes. {len(cl):,} {'clusters link' if len(cl) != 1 else 'cluster links'} 2 or more complaints through a shared account or UTR. The largest joins "
                f"{int(cl.iloc[0]['complaints']):,} complaints and {int(cl.iloc[0]['accounts']):,} accounts ({x.m(cl.iloc[0]['disputed'])} disputed).")
        if cl.iloc[0]["complaints"] > 0.5 * nC:
            L = _acct_long(R)
            hubs = L.groupby("key").agg(Account=("shown", "first"), Complaints=("complaint_id", "nunique")).sort_values("Complaints", ascending=False)
            hubs["Account"] = hubs["Account"].map(x.acct)
            note = ("One group holds more than half of all complaints. A few very busy accounts chain everything together, so look at the "
                    "accounts that hold the group together (below) rather than the group size. " + note)
            return head, hubs.head(TOP).set_index("Account").rename(columns={"Complaints": "Complaints it connects"}), note
        return head, _tbl(out.head(TOP), x, money=["Disputed"]), note

    # ------------------------------------------------------------ 3. MONEY FLOW
    if qn == 31:
        if not x.has("onward_amount"):
            return x.missing("onward_amount")
        s = R["onward_amount"].sum()
        n = int((R["onward_amount"] > 0).sum())
        return f"Onward transfers recorded: {x.m(s)} across {n:,} records.", None, None
    if qn in (32, 33):
        if not x.has("onward_bank"):
            return x.missing("onward_bank")
        b = R.dropna(subset=["onward_bank"])
        t = b.groupby("onward_bank").agg(Amount=("onward_amount", "sum"), Records=("complaint_id", "size"),
                                         Complaints=("complaint_id", "nunique"), Accounts=("onward_key", "nunique"))
        t = t.sort_values("Amount" if qn == 32 else "Records", ascending=False)
        r0 = t.iloc[0]
        head = (f"{t.index[0]} received the highest onward amount: {x.m(r0['Amount'])}." if qn == 32 else
                f"{t.index[0]} appears most often in onward transfer records: {int(r0['Records']):,} records.")
        t.index.name = "Beneficiary bank"
        return head, _tbl(t.head(TOP), x, money=["Amount"]), None
    if qn in (36, 37, 38, 39, 41):
        if not x.has("layer"):
            return x.missing("layer")
        if qn in (36, 41) and not x.has("onward_amount"):
            return x.missing("onward_amount")
        if qn == 38 and not x.has("disputed"):
            return x.missing("disputed")
        g = R.dropna(subset=["layer"]).groupby(R["layer"].dropna().astype(int))
        t = pd.DataFrame({"Records": g.size(), "Complaints": g["complaint_id"].nunique(), "Transaction": g["amount"].sum(),
                          "Disputed": g["disputed"].sum(), "Onward": g["onward_amount"].sum(),
                          "Avg onward": g["onward_amount"].mean()})
        t.index = [f"Layer {i}" for i in t.index]
        t.index.name = "Layer"
        col = {36: "Onward", 37: "Transaction", 38: "Disputed", 39: "Records", 41: "Avg onward"}[qn]
        top = t[col].idxmax()
        val = f"{int(t.loc[top, col]):,} records" if qn == 39 else x.m(t.loc[top, col])
        head = {36: f"{top} carries the highest onward transfer amount: {val}.",
                37: f"Transaction amount by layer; the highest is {top} ({val}).",
                38: f"Disputed amount by layer; the highest is {top} ({val}).",
                39: f"{len(R):,} records in all; {top} has the most ({val}).",
                41: f"Average onward transfer by layer; the highest average is at {top} ({val})."}[qn]
        keep = {36: ["Onward", "Records"], 37: ["Transaction", "Records"], 38: ["Disputed", "Records"], 39: ["Records", "Complaints"],
                41: ["Avg onward", "Onward", "Records"]}[qn]
        return head, _tbl(t[keep], x, money=[c for c in keep if c not in ("Records", "Complaints")]), \
            ("Row-by-row sum of the Disputed Amount column at each layer, as asked. A complaint's disputed amount can repeat on several layers, so these do not add up to the complaint total." if qn == 38 else None)
    if qn == 40:
        if not x.has("layer"):
            return x.missing("layer")
        n = int((C["n_layers"] > 3).sum())
        dist = C["n_layers"].clip(upper=6).value_counts().sort_index()
        tb = pd.DataFrame({"Distinct layers in the complaint": [str(i) if i < 6 else "6 or more" for i in dist.index], "Complaints": dist.values})
        return f"{n:,} complaints ({n / nC * 100:.1f}%) have records at more than three distinct layers.", tb, None
    if qn == 42:
        if not x.has("onward_bank", "layer"):
            return x.missing("onward_bank", "layer")
        b = R.dropna(subset=["onward_bank", "layer"])
        t = b.groupby("onward_bank").agg(Layers=("layer", "nunique"), Which=("layer", lambda s: ", ".join(str(int(i)) for i in sorted(set(s)))),
                                         Records=("complaint_id", "size"))
        t = t[t["Layers"] >= 2].sort_values(["Layers", "Records"], ascending=False)
        t.index.name = "Beneficiary bank"
        return (f"{len(t):,} beneficiary banks receive onward transfers from rows at 2 or more layers.",
                t.head(TOP).rename(columns={"Which": "Layers"}).drop(columns=["Layers"]) if False else t.head(TOP).rename(columns={"Which": "Layers seen"}), None)
    if qn in (43, 44, 45, 75):
        if not x.has("onward_amount"):
            return x.missing("onward_amount")
        b = R[(R["onward_amount"].notna()) & (R["amount"].notna())]
        d = b["onward_amount"] - b["amount"]
        eq, lo, hi = int((d.abs() < 0.5).sum()), int((d <= -0.5).sum()), int((d >= 0.5).sum())
        tb = pd.DataFrame({"Comparison": ["Equal (within ₹0.50)", "Onward lower", "Onward higher"], "Records": [eq, lo, hi]})
        n = {43: eq, 44: lo, 45: hi, 75: hi}[qn]
        word = {43: "equal to", 44: "lower than", 45: "higher than", 75: "higher than"}[qn]
        head = f"{n:,} of {len(b):,} records with both amounts have an onward amount {word} the original transaction amount."
        if qn == 75:
            head = ("Yes. " if hi else "No. ") + head
        return head, tb, "Compared on the same row: Money transfer TO Amount against Transaction Amount."
    if qn == 46:
        if not x.has("onward_amount"):
            return x.missing("onward_amount")
        disp = C["loss"].sum()
        onw = R["onward_amount"].sum()
        per = R.groupby("complaint_id")["onward_amount"].sum()
        c = C.set_index("complaint_id").assign(onward=per).fillna({"onward": 0})
        c["gap"] = c["loss"] - c["onward"]
        tb = pd.DataFrame({"Measure": ["Disputed amount (once per complaint)", "Onward transfers recorded", "Difference"],
                           x.ml: [round(disp / x.div, 2), round(onw / x.div, 2), round((disp - onw) / x.div, 2)]})
        return (f"Disputed {x.m(disp)} against onward transfers of {x.m(onw)}: a difference of {x.m(disp - onw)}.", tb,
                "Onward transfers repeat down the layers (the same money can move several times), so the onward total can exceed the disputed amount.")
    if qn == 48:
        if not x.has("utr", "onward_utr"):
            return x.missing("utr", "onward_utr")
        u1, u2 = set(R["utr_key"].dropna()), set(R["onward_utr_key"].dropna())
        both = u1 & u2
        return (f"{'Yes' if both else 'No'}. {len(both):,} UTR numbers appear both as an original transaction UTR and as an onward transfer UTR. "
                f"That is how one layer's onward transfer is matched to the next layer's row.", None,
                f"Original UTRs: {len(u1):,}; onward UTRs: {len(u2):,}.")
    if qn == 49:
        if not x.has("onward_bank") or C["modus"].isna().all():
            return x.missing("onward_bank", "modus")
        b = R.dropna(subset=["onward_bank"])
        t = b.groupby("onward_bank").agg(Modus=("c_modus", "nunique"), Records=("complaint_id", "size"),
                                         Amount=("onward_amount", "sum")).sort_values(["Modus", "Records"], ascending=False)
        t.index.name = "Beneficiary bank"
        return (f"{t.index[0]} appears as an onward beneficiary bank across the most modus operandi categories ({int(t.iloc[0]['Modus'])}).",
                _tbl(t.head(TOP), x, money=["Amount"]), None)
    if qn == 50:
        tot = C["loss"].sum()
        cov = C.loc[C["has_onward"], "loss"].sum()
        return (f"{cov / tot * 100:.1f}% of the disputed amount ({x.m(cov)} of {x.m(tot)}) belongs to complaints with onward transfer details recorded.",
                None, "Complaint level: a complaint counts as covered if any of its rows has a Money transfer TO Account or Amount.")

    # ------------------------------------------------------------ 4. NETWORK LINKAGES
    if qn in (51, 52):
        key, col = ("acct_key", "account") if qn == 51 else ("onward_key", "onward_account")
        if not x.has(col):
            return x.missing(col)
        sub = R.dropna(subset=[key])
        n = sub.groupby(key)["complaint_id"].nunique()
        shared = n[n > 1].index
        acks = sub[sub[key].isin(shared)]["complaint_id"].nunique()
        label = "originating" if qn == 51 else "beneficiary"
        return (f"{acks:,} acknowledgement numbers ({acks / nC * 100:.1f}%) are linked to at least one other through {len(shared):,} shared {label} accounts.",
                None, _LEAD)
    if qn == 54:
        if not x.has("utr"):
            return x.missing("utr")
        L = pd.concat([R[["utr_key", "utr", "complaint_id"]].rename(columns={"utr_key": "k", "utr": "u"}),
                       R[["onward_utr_key", "onward_utr", "complaint_id"]].rename(columns={"onward_utr_key": "k", "onward_utr": "u"})]).dropna(subset=["k"])
        n = L.groupby("k").agg(UTR=("u", "first"), Complaints=("complaint_id", "nunique"))
        n = n[n["Complaints"] > 1].sort_values("Complaints", ascending=False)
        if n.empty:
            return "No. Each UTR number appears under one acknowledgement number only.", None, None
        n["UTR"] = n["UTR"].map(x.acct)
        return (f"Yes. {len(n):,} UTR numbers appear under more than one acknowledgement number.", n.head(TOP).set_index("UTR"),
                "Either the same transaction reported in two complaints (duplicate reporting) or a shared reference: check each one.")
    if qn == 56:
        if not x.has("onward_account", "account"):
            return x.missing("onward_account", "account")
        b = R.dropna(subset=["onward_key", "acct_key"])
        t = b.groupby(["acct_key", "onward_key"]).agg(From=("account", "first"), To=("onward_account", "first"), Records=("complaint_id", "size"),
                                                      Complaints=("complaint_id", "nunique"), Amount=("onward_amount", "sum"))
        t = t[t["Records"] >= 2].sort_values(["Records", "Amount"], ascending=False)
        if t.empty:
            return "No pair of originating and beneficiary accounts repeats in these filters.", None, None
        t["From"], t["To"] = t["From"].map(x.acct), t["To"].map(x.acct)
        return (f"{len(t):,} originating to beneficiary pairs repeat across 2 or more records.",
                _tbl(t.head(TOP).reset_index(drop=True), x, money=["Amount"]), _LEAD)
    if qn == 58:
        L = pd.concat([R[["acct_key", "account", "utr_key"]].rename(columns={"acct_key": "k", "account": "a", "utr_key": "u"}),
                       R[["acct_key", "account", "onward_utr_key"]].rename(columns={"acct_key": "k", "account": "a", "onward_utr_key": "u"}),
                       R[["onward_key", "onward_account", "onward_utr_key"]].rename(columns={"onward_key": "k", "onward_account": "a", "onward_utr_key": "u"})])
        L = L.dropna(subset=["k", "u"])
        if L.empty:
            return x.missing("utr")
        t = L.groupby("k").agg(Account=("a", "first"), References=("u", "nunique")).sort_values("References", ascending=False)
        t["Account"] = t["Account"].map(x.acct)
        return (f"{t.iloc[0]['Account']} is connected to the most distinct transaction references: {int(t.iloc[0]['References']):,}.",
                t.head(TOP).set_index("Account"), None)
    if qn == 59:
        if C["subcategory"].isna().all():
            return x.missing("subcategory")
        L = _acct_long(R)
        t = L.groupby("key").agg(Account=("shown", "first"), Subcategories=("c_subcategory", "nunique"), Complaints=("complaint_id", "nunique"),
                                 Which=("c_subcategory", lambda s: ", ".join(sorted(set(s.dropna())))[:90]))
        t = t[t["Subcategories"] >= 2].sort_values(["Subcategories", "Complaints"], ascending=False)
        if t.empty:
            return "No. No shared account links complaints of different sub categories in these filters.", None, None
        t["Account"] = t["Account"].map(x.acct)
        return (f"Yes. {len(t):,} accounts link complaints filed under 2 or more sub categories.",
                t.head(TOP).set_index("Account").rename(columns={"Which": "Sub categories"}), _LEAD)

    # ------------------------------------------------------------ 5. DATA CHECKS
    if 61 <= qn <= 69:
        col = {61: "district_raw", 62: "account", 63: "utr", 64: "action", 65: "modus", 66: "onward_bank", 67: "onward_account",
               68: "onward_utr", 69: "onward_amount"}[qn]
        name = {61: "District", 62: "Account Number", 63: "Transaction Id / UTR", 64: "Action", 65: "Modus operandi",
                66: "Money transfer TO Bank", 67: "Money transfer TO Account", 68: "Money transfer TO UTR", 69: "Money transfer TO Amount"}[qn]
        if col not in R.columns or (R[col].isna().all() and qn not in (61, 62, 64)):
            if R[col].isna().all():
                return (f"All {len(R):,} records are blank in {name}, or the column is not in the file / not matched.", None, None)
        blank = R[col].isna() | (R[col].astype(str).str.strip() == "")
        n = int(blank.sum())
        head = f"{n:,} of {len(R):,} records ({n / len(R) * 100:.1f}%) have no {name}."
        note = None
        if qn >= 66:
            mt = _contains(R["action"], "money transfer")
            nm = int((blank & mt).sum())
            head += f" Among rows whose Action is a money transfer, {nm:,} of {int(mt.sum()):,} lack it."
            note = "Onward details are only expected when money moved on, so the money-transfer figure is the one that matters."
        return head, None, note
    if qn in (70, 71):
        col, key = ("utr", "utr_key") if qn == 70 else ("onward_utr", "onward_utr_key")
        if not x.has(col):
            return x.missing(col)
        n = R.dropna(subset=[key]).groupby(key).agg(UTR=(col, "first"), Times=("complaint_id", "size"), Complaints=("complaint_id", "nunique"))
        d = n[n["Times"] > 1].sort_values("Times", ascending=False)
        if d.empty:
            return "No duplicates: every UTR appears once.", None, None
        d["UTR"] = d["UTR"].map(x.acct)
        return (f"Yes. {len(d):,} UTR numbers appear more than once ({int(d['Times'].sum() - len(d)):,} extra records).",
                d.head(TOP).set_index("UTR"), None)
    if qn == 72:
        if not x.has("utr"):
            return x.missing("utr")
        g = R.dropna(subset=["utr_key"]).groupby("utr_key").agg(UTR=("utr", "first"), Amounts=("amount", "nunique"),
                                                                  Accounts=("acct_key", "nunique"), Records=("complaint_id", "size"))
        d = g[(g["Amounts"] > 1) | (g["Accounts"] > 1)].sort_values("Records", ascending=False)
        if d.empty:
            return "No. Each repeated UTR always carries the same amount and account.", None, None
        d["UTR"] = d["UTR"].map(x.acct)
        return f"Yes. {len(d):,} UTR numbers carry different amounts or accounts on different rows.", d.head(TOP).set_index("UTR"), None
    if qn == 73:
        if not x.has("utr"):
            return x.missing("utr")
        d = R.dropna(subset=["utr_key"]).groupby(["complaint_id", "utr_key"]).size()
        d = d[d > 1]
        return ((f"Yes. {len(d):,} acknowledgement and UTR pairs appear more than once ({int(d.sum() - len(d)):,} repeat records)."
                 if len(d) else "No. Each acknowledgement and UTR pair appears once."), None,
                "Repeats are normal when one UTR feeds several onward transfers; exact repeats of the whole row are worth removing.")
    if qn == 74:
        if not x.has("disputed"):
            return x.missing("disputed")
        b = R[(R["disputed"].notna()) & (R["amount"].notna())]
        n = int((b["disputed"] > b["amount"] + 0.5).sum())
        return (f"{'Yes' if n else 'No'}. {n:,} records have a disputed amount above the transaction amount.", None, None)
    if qn in (76, 77):
        col = "amount" if qn == 76 else "onward_amount"
        if not x.has(col):
            return x.missing(col)
        n = int((R[col] <= 0).sum())
        return (f"{'Yes' if n else 'No'}. {n:,} records have {'a transaction' if qn == 76 else 'an onward transfer'} amount of zero or below.", None, None)
    if qn == 78:
        per = C["records"]
        tb = pd.DataFrame({"Measure": ["Records", "Acknowledgement numbers", "Records per complaint (average)", "Complaints with 1 record",
                                       "Most records in one complaint"],
                           "Value": [f"{len(R):,}", f"{nC:,}", f"{len(R) / nC:.2f}", f"{int((per == 1).sum()):,}", f"{int(per.max()):,}"]})
        return (f"{len(R):,} records for {nC:,} acknowledgement numbers: {len(R) / nC:.2f} records per complaint on average. "
                f"That is expected: one complaint has a row per account per layer.", tb, None)
    if qn == 79:
        if not x.has("account"):
            return x.missing("account")
        raw = pd.concat([R["account_raw"], R["onward_account_raw"]]).dropna().astype(str)
        raw = raw[raw.str.strip() != ""]
        keys = raw.map(lambda a: re.sub(r"[^0-9A-Za-z]", "", a).upper().lstrip("0"))
        groups = pd.DataFrame({"raw": raw.str.strip(), "k": keys}).groupby("k")["raw"].nunique()
        multi = int((groups > 1).sum())
        kinds = pd.Series({"Has spaces or dashes": raw.str.contains(r"[\s\-]").sum(), "Starts with an apostrophe": raw.str.startswith("'").sum(),
                           "Leading zeros": raw.str.match(r"^0\d").sum(), "Scientific notation (e.g. 1.23E+13)": raw.str.contains(r"[eE]\+").sum(),
                           "Ends in .0 (read as a number)": raw.str.endswith(".0").sum()})
        tb = kinds[kinds > 0].rename("Values").reset_index().rename(columns={"index": "Format issue"})
        head = (f"Yes. {multi:,} account numbers are written in more than one way (they match once spaces, apostrophes and leading zeros are removed)."
                if multi else "No. Every account number is written one way only.")
        note = "ARGUS matches accounts on the cleaned form, so these are joined, not double counted."
        if kinds.get("Scientific notation (e.g. 1.23E+13)", 0):
            note += " Scientific-notation values have lost digits in Excel and cannot be recovered: re-export with the column as text."
        return head, (tb if len(tb) else None), note
    if qn == 80:
        st = R["state_raw"].dropna().astype(str).str.strip()
        variants = st.groupby(st.str.lower().str.replace(r"[^a-z]", "", regex=True)).agg(lambda s: sorted(set(s)))
        sv = variants[variants.map(len) > 1]
        di = R["district_raw"].dropna().astype(str).str.strip()
        dv = di.groupby(di.str.lower().str.replace(r"[^a-z]", "", regex=True)).agg(lambda s: sorted(set(s)))
        dv = dv[dv.map(len) > 1]
        unmatched = C["state"].isna().sum()
        rows = [("State", " / ".join(v)) for v in sv.head(10)] + [("District", " / ".join(v)) for v in dv.head(15)]
        head = (f"{len(sv):,} state names and {len(dv):,} district names are spelt more than one way; "
                f"{int(unmatched):,} complaints have a state ARGUS could not match to the map.")
        return head, (pd.DataFrame(rows, columns=["Field", "Spellings found"]) if rows else None), \
            "States are matched to the official list (spelling, case and common short forms); districts are shown as written."

    # ------------------------------------------------------------ 6. FRAUD TYPOLOGY
    if 81 <= qn <= 86 or qn == 92:
        if C["modus"].isna().all():
            return x.missing("modus")
        c = C.dropna(subset=["modus"])
        rr = R.dropna(subset=["c_modus"])
        t = c.groupby("modus").agg(Complaints=("complaint_id", "count"), Disputed=("loss", "sum"), Average=("loss", "mean"),
                                   Records=("records", "sum"), RecPer=("records", "mean"), Deepest=("max_layer", "mean"),
                                   L3=("max_layer", lambda s: (s >= 3).mean() * 100))
        t["Onward records"] = rr.groupby("c_modus")["onward_key"].count().reindex(t.index).fillna(0).astype(int)
        t["Onward amount"] = rr.groupby("c_modus")["onward_amount"].sum().reindex(t.index).fillna(0)
        col = {81: "Records", 82: "Disputed", 83: "Average", 84: "RecPer", 85: "L3", 86: "Onward records", 92: "Onward amount"}[qn]
        if qn == 83:
            t = t[t["Complaints"] >= 3]
        t = t.sort_values(col, ascending=False)
        top = t.index[0]
        val = {81: f"{int(t.iloc[0][col]):,} records", 82: x.m(t.iloc[0][col]), 83: x.m(t.iloc[0][col]) + " per complaint",
               84: f"{t.iloc[0][col]:.2f} records per complaint", 85: f"{t.iloc[0][col]:.0f}% of its complaints reach layer 3 or deeper",
               86: f"{int(t.iloc[0][col]):,} onward transfer records", 92: x.m(t.iloc[0][col])}[qn]
        keep = {81: ["Records", "Complaints"], 82: ["Disputed", "Complaints"], 83: ["Average", "Complaints"], 84: ["RecPer", "Complaints"],
                85: ["L3", "Deepest", "Complaints"], 86: ["Onward records", "Complaints"], 92: ["Onward amount", "Complaints"]}[qn]
        out = t[keep].rename(columns={"RecPer": "Records per complaint", "L3": "% reaching layer 3+", "Deepest": "Avg deepest layer"})
        out.index.name = "Modus operandi"
        return (f"{top}: {val}.", _tbl(out.head(TOP), x, money=[k for k in ("Disputed", "Average", "Onward amount") if k in out],
                                      pct=["% reaching layer 3+"]), "Modes with fewer than 3 complaints are left out of averages." if qn == 83 else None)
    if qn == 87:
        if not x.has("onward_bank"):
            return x.missing("onward_bank")
        ato = set(C.loc[_labelled(C, "takeover", "take over"), "complaint_id"])
        if not ato:
            return "No complaint in these filters is labelled Account Takeover in Sub category or Modus operandi.", None, None
        b = R[R["complaint_id"].isin(ato)].dropna(subset=["onward_bank"])
        if b.empty:
            return f"{len(ato):,} Account Takeover complaints, but none has a beneficiary bank recorded.", None, None
        t = b.groupby("onward_bank").agg(Records=("complaint_id", "size"), Complaints=("complaint_id", "nunique"),
                                         Amount=("onward_amount", "sum")).sort_values("Records", ascending=False)
        t.index.name = "Beneficiary bank"
        return (f"{t.index[0]} appears most in Account Takeover complaints ({int(t.iloc[0]['Records'])} records).",
                _tbl(t.head(TOP), x, money=["Amount"]), None)
    if qn == 90:
        if C["modus"].isna().all() or not x.has("onward_account"):
            return x.missing("modus", "onward_account")
        b = R.dropna(subset=["onward_key", "c_modus"])
        common = b.groupby("onward_key")["complaint_id"].nunique()
        common = set(common[common > 1].index)
        t = b.groupby("c_modus").agg(Beneficiaries=("onward_key", "nunique"),
                                     Common=("onward_key", lambda s: len(set(s) & common)))
        t["Share common"] = (t["Common"] / t["Beneficiaries"] * 100).round(1)
        t = t.sort_values(["Share common", "Common"], ascending=False)
        t.index.name = "Modus operandi"
        return (f"{t.index[0]} has the highest share of beneficiary accounts that recur in other complaints ({t.iloc[0]['Share common']:.0f}%).",
                _tbl(t.head(TOP).rename(columns={"Common": "Recurring beneficiaries"}), x, pct=["Share common"]),
                "Recurring = the beneficiary account appears in 2 or more complaints anywhere in the filtered data.")
    if qn == 91:
        if C["subcategory"].isna().all() or not x.has("onward_account"):
            return x.missing("subcategory", "onward_account")
        per = R.groupby("complaint_id")["onward_key"].nunique()
        c = C.dropna(subset=["subcategory"]).assign(b=lambda d: d["complaint_id"].map(per).fillna(0))
        t = c.groupby("subcategory").agg(Complaints=("complaint_id", "count"), Avg=("b", "mean")).sort_values("Avg", ascending=False)
        t.index.name = "Sub category"
        return (f"{t.index[0]}: {t.iloc[0]['Avg']:.2f} onward beneficiaries per complaint on average.",
                t.head(TOP).rename(columns={"Avg": "Avg beneficiaries per complaint"}).round(2), None)

    # ------------------------------------------------------------ 7. TIME
    if qn in (93, 95):
        c = C.dropna(subset=["reported"])
        if c.empty:
            return x.missing("complaint_date")
        t = c.groupby(c["reported"].dt.to_period("M")).agg(Complaints=("complaint_id", "count"), Disputed=("loss", "sum"))
        t.index = t.index.strftime("%b %Y")
        t.index.name = "Month (complaint date)"
        col = "Complaints" if qn == 93 else "Disputed"
        top = t[col].idxmax()
        val = f"{int(t.loc[top, col]):,} complaints" if qn == 93 else x.m(t.loc[top, col])
        return f"{top} is the highest month: {val}.", _tbl(t, x, money=["Disputed"]), None
    if qn in (94, 101):
        if not x.has("ts"):
            return x.missing("ts")
        r = R.dropna(subset=["ts"])
        if qn == 101:
            r = r[r["onward_key"].notna() | (r["onward_amount"] > 0)]
        t = r.groupby(r["ts"].dt.to_period("M")).size().rename("Records")
        t.index = t.index.strftime("%b %Y")
        t.index.name = "Month (transaction date)"
        what = "records" if qn == 94 else "onward transfer records"
        return f"{t.idxmax()} has the most {what}: {int(t.max()):,}.", t.to_frame(), None
    if qn == 96:
        if not x.has("ts"):
            return x.missing("ts")
        r = R.dropna(subset=["ts"])
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        t = r["ts"].dt.dayofweek.value_counts().reindex(range(7), fill_value=0)
        t.index = days
        return f"{t.idxmax()} has the most records ({int(t.max()):,}).", t.rename("Records").to_frame(), None
    if qn in (97, 98, 99):
        if not x.has("ts") or C["reported"].isna().all():
            return x.missing("ts", "complaint_date")
        first = R.dropna(subset=["ts"]).groupby("complaint_id")["ts"].min()
        rep = R.dropna(subset=["complaint_date"]).groupby("complaint_id")["complaint_date"].min()
        gap = (rep - first).dropna()
        clock = bool(((R["ts"].dt.hour != 0) | (R["ts"].dt.minute != 0)).any())
        days = gap.dt.total_seconds() / 86400
        if qn == 97:
            tb = pd.DataFrame({"Gap": ["Same day", "1 day", "2 to 7 days", "8 to 30 days", "Over 30 days", "Negative (complaint before transaction)"],
                               "Complaints": [int((days.round() == 0).sum()), int((days.round() == 1).sum()), int(days.round().between(2, 7).sum()),
                                              int(days.round().between(8, 30).sum()), int((days.round() > 30).sum()), int((days < -0.01).sum())]})
            return (f"On average {days[days >= 0].mean():.1f} days pass between the first transaction and the complaint "
                    f"(median {days[days >= 0].median():.0f} day{'s' if round(days[days >= 0].median()) != 1 else ''}, {len(gap):,} complaints).", tb,
                    None if clock else "The file has dates without times, so gaps are in whole days.")
        if qn == 98:
            n = int((days.between(0, 1)).sum()) if clock else int((days.round() <= 1).sum() - (days < -0.01).sum())
            note = None if clock else "Dates have no times, so 'within 24 hours' is read as the same day or the next day."
            return f"{n:,} of {len(gap):,} complaints ({n / len(gap) * 100:.1f}%) were registered within 24 hours of the first transaction.", None, note
        n = int((days > 7).sum())
        return f"{n:,} of {len(gap):,} complaints ({n / len(gap) * 100:.1f}%) were registered more than 7 days after the first transaction.", None, None
    if qn == 100:
        if not x.has("escalation_ts"):
            return x.missing("escalation_ts")
        rep = R.dropna(subset=["complaint_date"]).groupby("complaint_id")["complaint_date"].min()
        esc = R.dropna(subset=["escalation_ts"]).groupby("complaint_id")["escalation_ts"].min()
        gap = ((esc - rep).dt.total_seconds() / 3600).dropna()
        if gap.empty:
            return "No complaint has both a complaint date and a reporting / escalation date.", None, None
        return (f"On average {gap.mean():.1f} hours ({gap.mean() / 24:.1f} days) pass from complaint registration to the bank reporting / escalation "
                f"(median {gap.median():.1f} hours, {len(gap):,} complaints).", None,
                "If Complaint Date has no time, it counts from midnight, so same-day gaps look longer than they were.")
    if qn == 102:
        if not x.has("ts", "layer"):
            return x.missing("ts", "layer")
        r = R.dropna(subset=["ts", "layer"])
        g = r.groupby(r["ts"].dt.to_period("M"))
        t = pd.DataFrame({"Records": g.size(), "Layer 3+": g["layer"].apply(lambda s: int((s >= 3).sum()))})
        t["Share 3+"] = (t["Layer 3+"] / t["Records"] * 100).round(1)
        t.index = t.index.strftime("%b %Y")
        t.index.name = "Month"
        if len(t) >= 3:
            slope = np.polyfit(np.arange(len(t)), t["Share 3+"].values, 1)[0]
            trend = "rising" if slope > 0.5 else "falling" if slope < -0.5 else "flat"
            head = f"The share of records at layer 3 or deeper is {trend} over the period ({slope:+.1f} points a month on a straight-line fit)."
        else:
            head = "Too few months to judge a trend."
        return head, _tbl(t, x, pct=["Share 3+"]), None

    # ------------------------------------------------------------ 8. ACTION
    if not x.has("action"):
        return x.missing("action")
    act = R["action"].fillna("(blank)")
    if qn == 103:
        t = act.value_counts().rename("Records").to_frame()
        t["Share"] = (t["Records"] / len(R) * 100).round(1)
        t.index.name = "Action"
        return f"{len(t):,} different Action values. The most common is '{t.index[0]}' ({t.iloc[0]['Share']:.0f}% of records).", \
            _tbl(t.head(25), x, pct=["Share"]), None
    pick = {104: ("hold",), 105: ("hold",), 106: ("money transfer",), 107: ("money transfer",), 108: ("reassign",), 109: ("reassign",),
            110: ("atm",), 111: ("pos",), 112: ("cheque", "check"), 113: ("aeps", "aadhaar")}
    if qn in pick:
        m = _contains(act, *pick[qn])
        if qn == 108:
            m &= _contains(act, "bank")
        if qn == 109:
            m &= _contains(act, "lea", "police")
        if qn == 111:
            m = act.str.lower().str.contains(r"\bpos\b|point of sale", regex=True)
        vals = sorted(act[m].unique())
        n = int(m.sum())
        if qn == 105:
            return (f"{n:,} records are on hold, with a disputed amount of {x.m(R.loc[m, 'disputed'].sum())} "
                    f"(transaction amount {x.m(R.loc[m, 'amount'].sum())}).", None, "Values counted: " + "; ".join(vals) if vals else None)
        if qn == 107:
            return (f"{n:,} records are 'Money transfer TO', with onward transfers of {x.m(R.loc[m, 'onward_amount'].sum())}.", None,
                    "Values counted: " + "; ".join(vals) if vals else None)
        what = {104: "'Transaction put on hold'", 106: "'Money transfer TO'", 108: "reassigned back to the Bank", 109: "reassigned back to the LEA",
                110: "ATM withdrawals", 111: "POS withdrawals", 112: "cheque withdrawals", 113: "AEPS withdrawals"}[qn]
        return (f"{n:,} records ({n / len(R) * 100:.1f}%) are {what}.", None,
                ("Action values counted: " + "; ".join(vals)) if vals else "No Action value in the file matches this.")
    if qn == 114:
        cat = pd.Series("", index=R.index)
        for name, words in (("ATM", ("atm",)), ("AEPS", ("aeps", "aadhaar")), ("Cheque", ("cheque", "check")), ("Other withdrawal", ("withdraw",))):
            cat = cat.where(cat != "", np.where(_contains(act, *words), name, ""))
        cat = cat.where(cat != "", np.where(act.str.lower().str.contains(r"\bpos\b|point of sale", regex=True), "POS", ""))
        r = R.assign(cat=cat)[cat != ""]
        if r.empty:
            return "No Action value in the file is a withdrawal (ATM, POS, cheque, AEPS).", None, None
        t = r.groupby("cat").agg(Records=("complaint_id", "size"), Amount=("amount", "sum")).sort_values("Amount", ascending=False)
        t.index.name = "Withdrawal category"
        return f"{t.index[0]} withdrawals carry the largest transaction amount: {x.m(t.iloc[0]['Amount'])}.", _tbl(t, x, money=["Amount"]), None
    if qn == 115:
        miss = R["onward_account"].isna() & R["onward_bank"].isna() & R["onward_amount"].isna() & R["onward_utr"].isna()
        t = pd.DataFrame({"Records": act.value_counts(), "Missing onward details": act[miss].value_counts()}).fillna(0).astype(int)
        t["Share missing"] = (t["Missing onward details"] / t["Records"] * 100).round(1)
        t = t.sort_values("Missing onward details", ascending=False)
        t.index.name = "Action"
        mt = t[t.index.str.lower().str.contains("money transfer")]
        extra = (f" For 'Money transfer' actions, {int(mt['Missing onward details'].sum()):,} records have no onward details at all."
                 if len(mt) else "")
        return (f"'{t.index[0]}' has the most records with no onward details ({int(t.iloc[0]['Missing onward details']):,}).{extra}",
                _tbl(t.head(20), x, pct=["Share missing"]), "Missing onward details = all four Money transfer TO fields blank.")
    return "This question is not available.", None, None


_DISP_NOTE = "Disputed amount is counted once per complaint (its first-layer rows), so complaints with many rows are not over-counted."
_LEAD = "Investigative leads, not findings about any account holder."


def _tbl(t, x: Ctx, money=(), pct=()):
    out = t.copy()
    ren = {}
    for c in money:
        if c in out:
            out[c] = (out[c] / x.div).round(2)
            ren[c] = f"{c} ({x.ml})"
    for c in pct:
        if c in out:
            out[c] = out[c].round(1)
            ren[c] = f"{c} %"
    return out.rename(columns=ren)
