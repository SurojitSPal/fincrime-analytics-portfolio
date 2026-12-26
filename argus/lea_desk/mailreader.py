"""Reads one LEA request mail (.eml or .txt) and pulls out what the desk needs, with a reason for every doubt.

Rule-based on purpose: every field comes from a pattern you can read below, so a wrong reading can be traced and
corrected by hand in the desk. Nothing here is a model and nothing leaves the laptop.

Request types: FREEZE (debit freeze), LIEN_MARK, LIEN_REMOVE (unmark / release lien), UNFREEZE (defreeze).
A mail that asks only for KYC or statements is kind "info": it gets no action rows.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

TYPES = ("FREEZE", "LIEN_MARK", "LIEN_REMOVE", "UNFREEZE")
LABEL = {"FREEZE": "Debit freeze", "LIEN_MARK": "Mark lien", "LIEN_REMOVE": "Unmark lien", "UNFREEZE": "Unfreeze"}
KNOWN_DOMAINS = ("police.example", "cybercell.example")      # the desk's list of official LEA domains (fictional)
OUR_ACCOUNT = re.compile(r"^9999\d{10}$")                             # Demo Bank's own account format (fictional)

# The longer, "undo" phrases are matched first; a FREEZE or LIEN_MARK hit inside one of them is dropped.
PAT = {
    "UNFREEZE": [r"\bun-?freez\w*", r"\bde-?freez\w*", r"\b(?:lift|remove|revoke|withdraw|release)\w*\s+(?:of\s+)?(?:the\s+)?"
                 r"(?:debit\s+)?freeze", r"\brelease\s+(?:the\s+)?account\w*\s+from\s+(?:the\s+)?freeze",
                 r"\bpermit\s+(?:normal\s+)?debits?\b(?!\s+freeze)"],
    "LIEN_REMOVE": [r"\bun-?mark\w*\s+(?:of\s+)?(?:the\s+)?lien", r"\b(?:remove|release|lift|withdraw|revoke)\w*\s+(?:of\s+)?(?:the\s+)?lien",
                    r"\blien\s+(?:to\s+be\s+)?(?:released|removed|lifted|withdrawn)"],
    "FREEZE": [r"\bdebit\s+freeze", r"\bfreeze\b", r"\bblock\s+all\s+debits?", r"\bstop\s+all\s+debit\s+transactions?"],
    "LIEN_MARK": [r"\bmark(?:ing)?\s+(?:a\s+|of\s+)?(?:the\s+)?lien", r"\bplace\s+(?:a\s+)?lien", r"\bearmark\w*",
                  r"\blien\s+marking", r"\bmarking\s+a\s+lien", r"\bmark\s+lien"],
}
INFO_PAT = re.compile(r"\b(?:KYC|statement of account|account opening form|furnish the details)\b", re.I)
ACK = re.compile(r"(?:Acknowledge?ment|Ack\.?)\s*No\.?\s*[:\-]?\s*(\d{10,16})", re.I)
FIR = re.compile(r"\b(?:FIR|Crime|Case)\s*No\.?\s*[:\-]?\s*(\d{1,5}/\d{4})", re.I)
LETTER = re.compile(r"\bLetter\s*No\.?\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]+)", re.I)
DATED = re.compile(r"\bDated?\s*[:\-]?\s*(\d{1,2})[-./](\d{1,2})[-./](\d{4})", re.I)
LEGAL = re.compile(r"\b(?:u/s|under\s+Section|Sec\.?|Section)\s*(\d+[A-Z]?)\s*(?:of\s+(?:the\s+)?)?(BNSS|CrPC|Cr\.P\.C\.?|BNS|IT\s+Act)", re.I)
COURT = re.compile(r"\bHon'?ble\s+[A-Za-z ()]*Court\b[^.]*", re.I)
AMT = re.compile(r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d{1,2})?)", re.I)
NUM = re.compile(r"(?<![\d/])(\d(?:[ \-]?\d){9,21})(?![\d/])")
PHONE = re.compile(r"(?:Mobile|Phone|Ph|Tel|Contact)\s*[:.]?\s*$", re.I)
IMMEDIATE = re.compile(r"\b(?:immediately|immediate effect|today itself|forthwith|without (?:any )?delay)\b", re.I)
WITHIN_H = re.compile(r"\bwithin\s+(\d{1,3})\s*(?:hours?|hrs?)\b", re.I)
WITHIN_D = re.compile(r"\bwithin\s+(\d{1,2})\s*(?:working\s+)?days?\b", re.I)
BY_DATE = re.compile(r"\b(?:by|before|on or before)\s+(\d{1,2})[-./](\d{1,2})[-./](\d{4})", re.I)
LEA_WORDS = re.compile(r"(Police Station|Cyber Cell|Cyber Crime|Economic Offences|Coordination Cell|Cyber PS|Police|Investigation Unit)", re.I)
OFFICER_WORDS = re.compile(r"(Inspector|Officer|Superintendent|Station House|SHO|Commissioner)", re.I)


@dataclass
class Row:
    account: str
    action: str | None             # one of TYPES, or None when the mail does not say
    amount: float | None = None
    amount_src: str = ""           # "line", "table", "mail" (taken from elsewhere in the mail: check) or ""
    ours: bool = True              # matches Demo Bank's account format


@dataclass
class Parsed:
    mail_id: str
    file: str
    sender_name: str = ""
    sender_addr: str = ""
    domain_known: bool = False
    subject: str = ""
    received: datetime | None = None
    letter_date: datetime | None = None
    lea: str = ""
    officer: str = ""
    fir: str = ""
    ack: str = ""
    letter_ref: str = ""
    legal: str = ""
    court: str = ""
    immediate: bool = False
    deadline: datetime | None = None
    deadline_text: str = ""
    kind: str = "request"          # request, info, unclear
    rows: list[Row] = field(default_factory=list)
    confidence: str = "Low"
    reasons: list[str] = field(default_factory=list)
    body: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("received", "letter_date", "deadline"):
            d[k] = d[k].isoformat() if d[k] else None
        return d

    @staticmethod
    def from_dict(d: dict) -> "Parsed":
        d = dict(d)
        for k in ("received", "letter_date", "deadline"):
            d[k] = datetime.fromisoformat(d[k]) if d.get(k) else None
        d["rows"] = [Row(**r) for r in d.get("rows", [])]
        return Parsed(**d)

    @property
    def case(self) -> str:
        return " / ".join(x for x in (f"Ack {self.ack}" if self.ack else "", f"FIR {self.fir}" if self.fir else "") if x) or "-"


# ------------------------------------------------------------------ small helpers
def money(s: str) -> float | None:
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def types_in(text: str) -> list[str]:
    """Request types named in a piece of text, in the order they appear (undo phrases win over their plain words)."""
    hits: list[tuple[int, int, str]] = []
    for t in ("UNFREEZE", "LIEN_REMOVE", "FREEZE", "LIEN_MARK"):
        for p in PAT[t]:
            for m in re.finditer(p, text, re.I):
                if any(not (m.end() <= a or m.start() >= b) for a, b, _ in hits):
                    continue
                hits.append((m.start(), m.end(), t))
    hits.sort()
    seen: list[str] = []
    for _, _, t in hits:
        if t not in seen:
            seen.append(t)
    return seen


def numbers(line: str, skip: set[str]) -> list[str]:
    out = []
    for m in NUM.finditer(line):
        d = re.sub(r"\D", "", m.group(1))
        if not 11 <= len(d) <= 18 or d in skip:
            continue
        if PHONE.search(line[:m.start()]):
            continue
        out.append(d)
    return out


def _table_rows(lines: list[str]) -> dict[int, dict]:
    """Lines that are rows of a | table under a header naming the account column. line index -> {account, amount, action}."""
    out, head = {}, None
    for i, ln in enumerate(lines):
        if "|" not in ln:
            head = None
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        low = [c.lower() for c in cells]
        if any("account" in c or "a/c" in c for c in low):
            head = low
            continue
        if head is None:
            continue
        row = {}
        for h, c in zip(head, cells):
            if "account" in h or "a/c" in h:
                row["account"] = re.sub(r"\D", "", c)
            elif "amount" in h or "rs" in h:
                row["amount"] = money(c) if re.search(r"\d", c) else None
            elif "action" in h or "request" in h:
                t = types_in(c)
                row["action"] = t[0] if t else None
        if row.get("account"):
            out[i] = row
    return out


def _from(h) -> tuple[str, str]:
    """Display name and address of a From header, also when an unquoted comma sits in the name."""
    try:
        a = h.addresses[0]
        if a.addr_spec and "@" in a.addr_spec:
            return a.display_name, a.addr_spec
    except (AttributeError, IndexError):
        pass
    s = str(h or "")
    m = re.search(r"<\s*([^<>@\s]+@[^<>\s]+)\s*>", s)
    if m:
        return s[:m.start()].strip().strip('"'), m.group(1)
    return parseaddr(s)


def read(path: Path) -> tuple[str, str, str, datetime | None, str]:
    """(sender display, sender address, subject, sent time, body) from an .eml, or from a .txt with optional header lines."""
    raw = path.read_bytes()
    if path.suffix.lower() == ".eml":
        m = BytesParser(policy=policy.default).parsebytes(raw)
        name, addr = _from(m.get("From"))
        try:
            sent = parsedate_to_datetime(m["Date"]).replace(tzinfo=None) if m.get("Date") else None
        except (TypeError, ValueError):
            sent = None
        part = m.get_body(preferencelist=("plain",)) or m
        body = part.get_content() if hasattr(part, "get_content") else str(part.get_payload())
        return name, (addr or "").lower(), str(m.get("Subject", "")), sent, body
    text = raw.decode("utf-8", errors="replace")
    hdr = {}
    lines = text.splitlines()
    while lines and re.match(r"^(From|Subject|Date|To):", lines[0], re.I):
        k, v = lines.pop(0).split(":", 1)
        hdr[k.lower()] = v.strip()
    name, addr = _from(hdr.get("from", ""))
    sent = None
    if hdr.get("date"):
        try:
            sent = parsedate_to_datetime(hdr["date"]).replace(tzinfo=None)
        except (TypeError, ValueError):
            sent = None
    sent = sent or datetime.fromtimestamp(path.stat().st_mtime).replace(microsecond=0)
    return name, addr.lower(), hdr.get("subject", ""), sent, "\n".join(lines)


# ------------------------------------------------------------------ the parser
def parse(path: Path, immediate_hours: float = 4) -> Parsed:
    name, addr, subject, sent, body = read(path)
    return parse_text(path.stem.split("_")[0], path.name, name, addr, subject, sent, body, immediate_hours)


def parse_text(mail_id: str, file: str, name: str, addr: str, subject: str, sent: datetime | None, body: str,
               immediate_hours: float = 4) -> Parsed:
    p = Parsed(mail_id=mail_id, file=file, sender_name=name, sender_addr=addr, subject=subject, received=sent, body=body)
    dom = addr.split("@")[-1] if "@" in addr else ""
    p.domain_known = dom in KNOWN_DOMAINS
    text = subject + "\n" + body
    if (m := ACK.search(text)):
        p.ack = m.group(1)
    if (m := FIR.search(text)):
        p.fir = m.group(1)
    if (m := LETTER.search(body)):
        p.letter_ref = m.group(1)
    if (m := DATED.search(body)):
        try:
            p.letter_date = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            pass
    if (m := LEGAL.search(body)):
        p.legal = re.sub(r"\s+", " ", m.group(0))
    if (m := COURT.search(body)):
        p.court = m.group(0).strip()[:160]
    # who sent it: the station line and the officer line, from the letter itself, else the From name
    for ln in (x.strip() for x in body.splitlines()):
        if not ln or len(ln) > 70 or re.search(r"requested|submitted|reference|kindly|account", ln, re.I):
            continue
        ln = re.sub(r"^(From|To)\s*:\s*", "", ln)
        if not p.officer and OFFICER_WORDS.search(ln):
            p.officer = ln
        elif not p.lea and LEA_WORDS.search(ln) and "bank" not in ln.lower():
            p.lea = ln
    if not p.lea and LEA_WORDS.search(name):
        p.lea = name
    # deadline
    base = sent or datetime.now()
    if (m := BY_DATE.search(body)):
        try:
            p.deadline = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)), 23, 59)
            p.deadline_text = m.group(0)
        except ValueError:
            pass
    elif (m := WITHIN_H.search(body)):
        p.deadline, p.deadline_text = base + timedelta(hours=int(m.group(1))), m.group(0)
    elif (m := WITHIN_D.search(body)):
        p.deadline, p.deadline_text = base + timedelta(days=int(m.group(1))), m.group(0)
    if (m := IMMEDIATE.search(body)):
        p.immediate = True
        if p.deadline is None:
            p.deadline, p.deadline_text = base + timedelta(hours=immediate_hours), m.group(0)

    # accounts, each with the request type of its own line, its table row, or the last type named above it
    skip = {p.ack} if p.ack else set()
    lines = body.splitlines()
    trows = _table_rows(lines)
    current = (types_in(subject) or [None])[0]
    found: dict[str, Row] = {}
    for i, ln in enumerate(lines):
        t_here = types_in(ln)
        if t_here:
            current = t_here[-1]
        if i in trows:
            tr = trows[i]
            acc = tr["account"]
            if not 11 <= len(acc) <= 18:
                continue
            act = tr.get("action") or current
            amt = tr.get("amount")
            found.setdefault(acc, Row(acc, act, amt, "table" if amt else ""))
            continue
        for acc in numbers(ln, skip):
            am = AMT.search(ln)
            amt = money(am.group(1)) if am else None
            found.setdefault(acc, Row(acc, t_here[-1] if t_here else current, amt, "line" if amt else ""))
    p.rows = list(found.values())
    for r in p.rows:
        r.ours = bool(OUR_ACCOUNT.match(r.account))

    all_types = types_in(text)
    if not all_types:
        p.kind = "info" if INFO_PAT.search(body) else "unclear"
        for r in p.rows:
            r.action = None
    # a lien row with no amount of its own: use the mail's only amount, if there is exactly one
    amts = {money(a) for a in AMT.findall(body)} - {None}
    for r in p.rows:
        if r.action in ("LIEN_MARK", "LIEN_REMOVE") and r.amount is None and len(amts) == 1:
            r.amount, r.amount_src = next(iter(amts)), "mail"
    score(p)
    return p


def score(p: Parsed) -> None:
    """Confidence with its reasons. Low = something critical is missing or doubtful; Medium = a gap to check; High = clean."""
    crit, minor = [], []
    if p.kind == "info":
        crit.append("Asks for KYC or statements only: not a freeze or lien request")
    if not p.rows:
        crit.append("No account number found")
    if p.kind != "info" and any(r.action is None for r in p.rows):
        crit.append("The mail does not say which action to take (freeze, lien, unfreeze or unmark)")
    if p.sender_addr and not p.domain_known:
        crit.append(f"Sender domain {p.sender_addr.split('@')[-1]} is not on the known LEA list: verify by call-back from the "
                    "official directory before acting")
    if any(r.action in ("LIEN_MARK", "LIEN_REMOVE") and r.amount is None for r in p.rows):
        crit.append("Lien amount not stated")
    if not (p.ack or p.fir):
        minor.append("No FIR or acknowledgement number")
    if not p.lea:
        minor.append("Police station or unit not found in the mail")
    if any(r.action in ("FREEZE", "LIEN_MARK") for r in p.rows) and not p.legal:
        minor.append("No legal provision quoted for the freeze or lien")
    if any(r.amount_src == "mail" for r in p.rows):
        minor.append("Lien amount taken from elsewhere in the mail: check it")
    if any(not r.ours for r in p.rows):
        minor.append("One or more accounts are not in Demo Bank's format (may belong to another bank)")
    if len({r.action for r in p.rows if r.action}) > 1:
        minor.append("Different actions for different accounts in one mail: check each row")
    p.reasons = crit + minor
    p.confidence = "Low" if crit else ("Medium" if minor else "High")
