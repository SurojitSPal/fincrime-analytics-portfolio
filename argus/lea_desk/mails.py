"""Writes the fictional LEA request mails the desk reads: data/inbox/*.eml, plus data/truth.json and data/seed_done.json.

Everything here is made up: police stations are generic names, mail domains end in .example (a domain reserved for
examples, so no real address), the bank is "Demo Bank", account numbers start with 9999, and no person is real.
Dates are worked out from the time you run it, so the ageing colours in the desk stay live.

  python mails.py            build a fresh demo inbox (deletes the old one and the desk's state)
  python mails.py --new 2    drop 2 more new mails into the inbox, timed now (a "notification")
"""
from __future__ import annotations

import json
import os
import random
import shutil
import sys
from datetime import datetime, timedelta
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("ARGUS_LEA_DATA", HERE / "data"))
STATE = Path(os.environ.get("ARGUS_LEA_STATE", HERE / "state"))
INBOX = DATA / "inbox"
BANK = "Demo Bank"
TO = "frmc.desk@demobank.example"

# Generic, made-up senders. KNOWN_DOMAINS is the desk's list of official-looking domains (all .example).
KNOWN_DOMAINS = ("police.example", "cybercell.example")
LEAS = [
    ("Cyber Crime Police Station, North Zone", "Inspector of Police (Cyber), North Zone", "sho.cyber.north@police.example"),
    ("Cyber Cell, East District", "Sub-Inspector, Cyber Cell, East District", "cybercell.east@police.example"),
    ("Central Police Station", "Station House Officer, Central Police Station", "sho.central@police.example"),
    ("State Cyber Crime Wing, Investigation Unit", "Deputy Superintendent of Police, Investigation Unit",
     "investigation.cyberwing@cybercell.example"),
    ("Economic Offences Unit, West Range", "Inspector of Police, EOU West Range", "eou.west@police.example"),
    ("Cyber Fraud Coordination Cell", "Nodal Officer, Cyber Fraud Coordination Cell", "coord.desk@cybercell.example"),
    ("South Zone Cyber Police Station", "Inspector of Police, South Zone Cyber PS", "cyberps.south@police.example"),
]

FREEZE_ASK = ["mark DEBIT FREEZE on the below account(s) with immediate effect",
              "freeze the following account(s) for all debit transactions",
              "stop all debit transactions in the account(s) mentioned below and preserve the balance",
              "put a debit freeze on the account(s) given below till further orders",
              "block all debits from the below account(s) and keep the account(s) under freeze"]
LIEN_ASK = ["mark lien for the amount shown against each account below",
            "place a lien on the account(s) below for the disputed amount mentioned",
            "earmark (mark lien) the amount mentioned below in the said account(s)",
            "hold the amount noted below by marking a lien in the account(s)"]
UNFREEZE_ASK = ["lift the debit freeze on the below account(s)",
                "defreeze the below account(s) and allow normal operations",
                "remove the debit freeze earlier requested and permit debits in the account(s) below",
                "revoke the freeze placed on the account(s) below"]
UNLIEN_ASK = ["remove the lien marked earlier on the below account(s)",
              "release the lien for the amount mentioned below",
              "unmark the lien placed in the account(s) below",
              "lift the lien earlier requested for the amount noted below"]
ASK = {"FREEZE": FREEZE_ASK, "LIEN_MARK": LIEN_ASK, "UNFREEZE": UNFREEZE_ASK, "LIEN_REMOVE": UNLIEN_ASK}
SUBJ = {"FREEZE": ["Request for debit freeze", "Urgent: freeze of account(s) - cyber fraud", "Debit freeze request"],
        "LIEN_MARK": ["Request to mark lien", "Lien marking request - cyber fraud complaint", "Marking of lien on account(s)"],
        "UNFREEZE": ["Request to unfreeze account", "De-freeze of account(s)", "Lifting of debit freeze"],
        "LIEN_REMOVE": ["Request to remove lien", "Release of lien", "Unmarking of lien"]}
LEGAL = ["u/s 106 BNSS, 2023", "under Section 106 of BNSS", "u/s 106 BNSS"]
FRAUD = ["investment fraud", "fake customer care fraud", "digital arrest fraud", "OTP sharing fraud",
         "online job task fraud", "loan app fraud", "fake e-commerce fraud"]


class Gen:
    def __init__(self, seed: int, now: datetime):
        self.r = random.Random(seed)
        self.now = now
        self.used: set[str] = set()
        self.n = 0

    # ---------------------------------------------------------------- made-up identifiers
    def acct(self) -> str:
        while True:
            a = "9999" + "".join(self.r.choice("0123456789") for _ in range(10))
            if a not in self.used:
                self.used.add(a)
                return a

    def ack(self) -> str:
        return "8" + "".join(self.r.choice("0123456789") for _ in range(13))

    def fir(self) -> str:
        return f"{self.r.randint(40, 480)}/2026"

    def amount(self, lo=4_000, hi=2_50_000) -> int:
        return self.r.randrange(lo, hi, 100)

    def when(self, days_ago: float, exact: bool = False) -> datetime:
        t = self.now - timedelta(days=days_ago)
        if exact:                                   # scenario mails keep their order (a reminder comes after the first mail)
            return t.replace(second=0, microsecond=0)
        t = t.replace(hour=self.r.randint(9, 18), minute=self.r.randint(0, 59), second=0, microsecond=0)
        return min(t, self.now - timedelta(minutes=self.r.randint(5, 40)))


def _addr(name: str, addr: str) -> Address:
    user, dom = addr.split("@")
    return Address(display_name=name, username=user, domain=dom)


def rs(x: int | float) -> str:
    """Indian grouping: 125000 -> 1,25,000."""
    s = f"{int(round(x))}"
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def spaced(a: str) -> str:
    return " ".join(a[i:i + 4] for i in range(0, len(a), 4))


def table(rows: list[dict], with_action=False, with_amount=True) -> str:
    head = ["Sl", "Account No.", "Bank"] + (["Amount (Rs)"] if with_amount else []) + (["Action"] if with_action else [])
    lines = [" | ".join(head)]
    label = {"FREEZE": "Debit freeze", "LIEN_MARK": "Mark lien", "UNFREEZE": "Unfreeze", "LIEN_REMOVE": "Remove lien"}
    for i, x in enumerate(rows, 1):
        cells = [str(i), x["account"], x.get("bank", BANK)]
        if with_amount:
            cells.append(rs(x["amount"]) if x.get("amount") else "-")
        if with_action:
            cells.append(label[x["action"]])
        lines.append(" | ".join(cells))
    return "\n".join(lines)


def compose(g: Gen, *, lea: int, rows: list[dict], case: dict, days_ago: float, style: str = "plain",
            extra: str = "", deadline: str = "", subject: str = "", legal: bool = True, sender: str = "",
            court: str = "", kind: str = "request", seed_done: bool = False, action_word: str = "", exact: bool = True) -> dict:
    """One mail. rows: [{'account','action','amount'}]. case: {'ack': .., 'fir': ..}."""
    g.n += 1
    name, officer, addr = LEAS[lea]
    sent = g.when(days_ago, exact)
    action = rows[0]["action"] if rows else "FREEZE"
    refno = f"{name.split(',')[0].replace(' ', '')[:6].upper()}/{g.r.randint(100, 999)}/2026"
    subj = subject or f"{g.r.choice(SUBJ[action])} - {('Ack No. ' + case['ack']) if case.get('ack') else ('FIR No. ' + case['fir'])}"
    lines = [f"From: {officer}", f"       {name}", f"To:   The Branch Manager / Nodal Officer, {BANK}", "",
             f"Letter No. {refno}                                   Dated: {sent:%d-%m-%Y}", "",
             f"Sub: {subj}"]
    refs = []
    if case.get("fir"):
        refs.append(f"FIR No. {case['fir']}")
    if case.get("ack"):
        refs.append(f"NCRP Acknowledgement No. {case['ack']}")
    lines.append("Ref: " + "; ".join(refs))
    lines += ["", "Sir/Madam,", ""]
    fraud = g.r.choice(FRAUD)
    if action in ("FREEZE", "LIEN_MARK"):
        lines.append(f"It is submitted that a complaint of {fraud} has been received vide the above reference. The victim's money "
                     f"has been traced to the account(s) maintained with your bank as detailed below.")
    elif action == "UNFREEZE":
        lines.append("With reference to our earlier letter in the above case, investigation regarding the account(s) below is complete.")
    else:
        lines.append("With reference to the lien marked at our request in the above case, the matter has been settled with the complainant.")
    if court:
        lines.append(court)
    lines.append("")
    ask = action_word or g.r.choice(ASK.get(action, FREEZE_ASK))
    lg = f", {g.r.choice(LEGAL)}," if legal and action in ("FREEZE", "LIEN_MARK") else ""
    if style == "table":
        lines.append(f"You are requested{lg} to {ask}:")
        lines += ["", table(rows, with_amount=any(x.get("amount") for x in rows)), ""]
    elif style == "action_table":
        lines.append(f"You are requested{lg} to take the action shown against each account below:")
        lines += ["", table(rows, with_action=True), ""]
    elif style == "spaced":
        x = rows[0]
        amt = f" for Rs. {rs(x['amount'])}/-" if x.get("amount") else ""
        lines.append(f"You are requested{lg} to {ask}{amt}: A/c No. {spaced(x['account'])} ({BANK}).")
    else:                                                  # plain sentences, one account per line
        lines.append(f"You are requested{lg} to {ask}:")
        for x in rows:
            amt = f" - Rs. {rs(x['amount'])}/-" if x.get("amount") else ""
            lines.append(f"  Account No. {x['account']}{amt}")
    if extra:
        lines += ["", extra]
    if deadline:
        lines += ["", deadline]
    lines += ["", "Kindly furnish the action taken report along with the balance available, KYC and statement of account.", "",
              "Yours faithfully,", "", officer, name]
    m = EmailMessage()
    m["From"] = _addr(officer, sender or addr)
    m["To"] = TO
    m["Subject"] = subj
    m["Date"] = format_datetime(sent)
    m["Message-ID"] = make_msgid(domain="police.example")
    m.set_content("\n".join(lines))
    mid = f"M{g.n:03d}"
    return dict(mid=mid, msg=m, sent=sent, truth=dict(mail_id=mid, kind=kind, case=case, seed_done=seed_done,
                rows=[{k: x.get(k) for k in ("account", "action", "amount")} for x in rows]))


def build_scenarios(g: Gen) -> list[dict]:
    out = []
    A = {i: g.acct() for i in range(1, 18)}
    case = {i: dict(ack=g.ack()) for i in range(1, 10)}
    fir101, fir77, fir233, fir310 = (dict(fir=g.fir()) for _ in range(4))
    # ---------------------------------------------------------------- history (already worked, seeded as done)
    out.append(compose(g, lea=0, rows=[dict(account=A[1], action="FREEZE")], case=fir101, days_ago=13, seed_done=True))
    out.append(compose(g, lea=1, rows=[dict(account=A[2], action="LIEN_MARK", amount=48_500)], case=case[2], days_ago=12,
                       seed_done=True))
    out.append(compose(g, lea=2, rows=[dict(account=A[3], action="FREEZE")], case=case[3], days_ago=11, seed_done=True,
                       style="spaced"))
    out.append(compose(g, lea=3, rows=[dict(account=A[4], action="LIEN_MARK", amount=1_25_000),
                                       dict(account=A[5], action="LIEN_MARK", amount=62_300),
                                       dict(account=A[6], action="LIEN_MARK", amount=9_800)], case=case[4], days_ago=10,
                       style="table", seed_done=True))
    out.append(compose(g, lea=4, rows=[dict(account=A[3], action="FREEZE")], case=fir77, days_ago=9, seed_done=True))
    out.append(compose(g, lea=6, rows=[dict(account=A[7], action="FREEZE"), dict(account=A[8], action="FREEZE")], case=fir233,
                       days_ago=8, seed_done=True, style="table"))
    out.append(compose(g, lea=1, rows=[dict(account=A[9], action="LIEN_MARK", amount=30_000)], case=case[5], days_ago=7,
                       seed_done=True))
    # an information request: not a freeze/lien action
    out.append(info_mail(g, lea=5, account=g.acct(), case=dict(ack=g.ack()), days_ago=6))
    # ---------------------------------------------------------------- open work
    out.append(compose(g, lea=0, rows=[dict(account=A[1], action="UNFREEZE")], case=fir101, days_ago=3,
                       court="As per the order of the Hon'ble Judicial Magistrate Court (demo) dated "
                             f"{(g.now - timedelta(days=4)):%d-%m-%Y}, the amount is to be returned to the victim."))
    out.append(compose(g, lea=2, rows=[dict(account=A[3], action="UNFREEZE")], case=case[3], days_ago=2.2))
    out.append(compose(g, lea=1, rows=[dict(account=A[2], action="LIEN_REMOVE", amount=48_500)], case=case[2], days_ago=2))
    out.append(compose(g, lea=1, rows=[dict(account=A[9], action="LIEN_REMOVE", amount=80_000)], case=case[5], days_ago=1.2))
    out.append(compose(g, lea=6, rows=[dict(account=A[10], action="UNFREEZE")], case=dict(fir=g.fir()), days_ago=1.1))
    out.append(spoof_mail(g, account=A[7], days_ago=0.9))
    out.append(compose(g, lea=3, rows=[dict(account=A[11], action="FREEZE", amount=72_000),
                                       dict(account=A[12], action="FREEZE", amount=41_250),
                                       dict(account="501200" + "".join(g.r.choice("0123456789") for _ in range(6)),
                                            action="FREEZE", amount=15_000, bank="Other Bank (demo)")],
                       case=case[6], days_ago=0.8, style="table", deadline="The action may be completed within 24 hours."))
    out.append(compose(g, lea=5, rows=[dict(account=A[13], action="LIEN_MARK")], case=case[7], days_ago=0.5,
                       action_word="mark lien on the disputed amount in the below account"))
    out.append(compose(g, lea=3, rows=[dict(account=A[11], action="FREEZE")], case=case[6], days_ago=0.3,
                       subject=f"REMINDER: Request for debit freeze - Ack No. {case[6]['ack']}",
                       extra="This is a reminder to our earlier mail. No action taken report has been received so far."))
    out.append(ambiguous_mail(g, lea=4, account=A[14], days_ago=0.25))
    out.append(compose(g, lea=0, rows=[dict(account=A[15], action="FREEZE"), dict(account=A[16], action="LIEN_MARK", amount=75_000)],
                       case=fir310, days_ago=0.2, style="action_table"))
    out.append(compose(g, lea=3, rows=[dict(account=A[4], action="LIEN_REMOVE", amount=25_000)], case=case[4], days_ago=0.15,
                       extra="The remaining lien amount shall continue till further orders."))
    out.append(compose(g, lea=6, rows=[dict(account=A[17], action="FREEZE")], case=dict(ack=g.ack()), days_ago=0.1,
                       style="spaced", deadline="The above may be acted upon immediately, as the money is being withdrawn."))
    out.append(info_mail(g, lea=2, account=g.acct(), case=dict(fir=g.fir()), days_ago=2.5))
    # ---------------------------------------------------------------- background volume for the trend (older ones seeded done)
    for _ in range(18):
        d = g.r.uniform(0.2, 13.5)
        out.append(random_request(g, d, seed_done=d > 3))
    return out


def random_request(g: Gen, days_ago: float, seed_done: bool = False) -> dict:
    action = g.r.choice(["FREEZE", "FREEZE", "LIEN_MARK", "LIEN_MARK"])
    n = g.r.choice([1, 1, 1, 2, 3])
    rows = [dict(account=g.acct(), action=action, amount=g.amount() if action == "LIEN_MARK" or g.r.random() < .3 else None)
            for _ in range(n)]
    case = dict(ack=g.ack()) if g.r.random() < .7 else dict(fir=g.fir())
    style = "table" if n > 1 and g.r.random() < .6 else ("spaced" if n == 1 and g.r.random() < .3 else "plain")
    dl = g.r.choice(["", "", "Kindly act within 2 days.", "The action may be completed within 24 hours.",
                     f"Please complete the action by {(g.now - timedelta(days=days_ago) + timedelta(days=2)):%d-%m-%Y}."])
    return compose(g, lea=g.r.randrange(len(LEAS)), rows=rows, case=case, days_ago=days_ago, style=style, deadline=dl,
                   seed_done=seed_done, exact=False)


def info_mail(g: Gen, lea: int, account: str, case: dict, days_ago: float) -> dict:
    g.n += 1
    name, officer, addr = LEAS[lea]
    sent = g.when(days_ago, True)
    ref = ("Ack No. " + case["ack"]) if case.get("ack") else ("FIR No. " + case["fir"])
    body = (f"Sir/Madam,\n\nIn connection with the investigation of {ref}, kindly furnish the KYC documents, account opening form "
            f"and statement of account from 01-10-2026 till date for Account No. {account} maintained with {BANK}.\n\n"
            f"Yours faithfully,\n\n{officer}\n{name}")
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = _addr(officer, addr), TO, f"Request for KYC and statement - {ref}"
    m["Date"], m["Message-ID"] = format_datetime(sent), make_msgid(domain="police.example")
    m.set_content(body)
    mid = f"M{g.n:03d}"
    return dict(mid=mid, msg=m, sent=sent, truth=dict(mail_id=mid, kind="info", case=case, seed_done=False,
                rows=[dict(account=account, action=None, amount=None)]))


def spoof_mail(g: Gen, account: str, days_ago: float) -> dict:
    g.n += 1
    sent = g.when(days_ago, True)
    body = ("Dear Bank Team,\n\nThis is from cyber police. The account " + account + " was frozen wrongly. Please UNFREEZE the account "
            "today itself without fail, else the officer will take action. Investigation over. Reply to this mail only.\n\nCyber Police")
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = _addr("Cyber Police Officer", "cyber.police.officer@po1ice.example"), TO, "URGENT unfreeze account"
    m["Date"], m["Message-ID"] = format_datetime(sent), make_msgid(domain="po1ice.example")
    m.set_content(body)
    mid = f"M{g.n:03d}"
    return dict(mid=mid, msg=m, sent=sent, truth=dict(mail_id=mid, kind="spoof", case={}, seed_done=False,
                rows=[dict(account=account, action="UNFREEZE", amount=None)]))


def ambiguous_mail(g: Gen, lea: int, account: str, days_ago: float) -> dict:
    g.n += 1
    name, officer, addr = LEAS[lea]
    sent = g.when(days_ago, True)
    ack = g.ack()
    body = (f"Sir,\n\nRef: NCRP Acknowledgement No. {ack}\n\nThe account {account} held with your bank is involved in the above "
            f"complaint. Kindly take necessary action on the account as per rules and inform this office.\n\n{officer}\n{name}")
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = _addr(officer, addr), TO, f"Necessary action - Ack No. {ack}"
    m["Date"], m["Message-ID"] = format_datetime(sent), make_msgid(domain="police.example")
    m.set_content(body)
    mid = f"M{g.n:03d}"
    return dict(mid=mid, msg=m, sent=sent, truth=dict(mail_id=mid, kind="ambiguous", case=dict(ack=ack), seed_done=False,
                rows=[dict(account=account, action=None, amount=None)]))


def _write(mails: list[dict]) -> None:
    INBOX.mkdir(parents=True, exist_ok=True)
    for x in mails:
        (INBOX / f"{x['mid']}_{x['sent']:%Y%m%d_%H%M}.eml").write_bytes(bytes(x["msg"]))


def build(now: datetime | None = None, seed: int = 2026) -> Path:
    """A fresh demo inbox. Also clears the desk's state so the seeded history is loaded again."""
    now = now or datetime.now().replace(second=0, microsecond=0)
    if DATA.exists():
        shutil.rmtree(DATA)
    if STATE.exists():
        for p in STATE.glob("*"):
            if p.is_file() and p.name != "tour_seen.txt":
                p.unlink()
    g = Gen(seed, now)
    mails = build_scenarios(g)
    _write(mails)
    (DATA / "truth.json").write_text(json.dumps([x["truth"] for x in mails], indent=1), encoding="utf-8")
    (DATA / "seed_done.json").write_text(json.dumps([x["mid"] for x in mails if x["truth"]["seed_done"]]), encoding="utf-8")
    (DATA / "gen.json").write_text(json.dumps(dict(seed=seed, n=g.n, built=now.isoformat())), encoding="utf-8")
    return INBOX


def add_new(k: int = 1, now: datetime | None = None) -> list[str]:
    """Drop k new fictional request mails into the inbox, timed now. Returns their mail ids."""
    now = now or datetime.now().replace(microsecond=0)
    meta = json.loads((DATA / "gen.json").read_text(encoding="utf-8")) if (DATA / "gen.json").exists() else dict(seed=2026, n=0)
    g = Gen(meta["seed"] + meta["n"] * 7919, now)
    g.n = meta["n"]
    mails = []
    for _ in range(k):
        x = random_request(g, 0)
        x["sent"] = now
        x["msg"].replace_header("Date", format_datetime(now))
        mails.append(x)
    _write(mails)
    tf = DATA / "truth.json"
    truth = json.loads(tf.read_text(encoding="utf-8")) if tf.exists() else []
    tf.write_text(json.dumps(truth + [x["truth"] for x in mails], indent=1), encoding="utf-8")
    meta["n"] = g.n
    (DATA / "gen.json").write_text(json.dumps(meta), encoding="utf-8")
    return [x["mid"] for x in mails]


if __name__ == "__main__":
    if "--new" in sys.argv:
        k = int(sys.argv[sys.argv.index("--new") + 1]) if len(sys.argv) > sys.argv.index("--new") + 1 else 1
        print("New mails:", ", ".join(add_new(k)))
    else:
        p = build()
        print(f"Fictional demo inbox built: {len(list(p.glob('*.eml')))} mails in {p}")
