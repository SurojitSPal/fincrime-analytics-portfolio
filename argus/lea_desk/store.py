"""The desk's records: the parsed mails, the action queue, each account's freeze and lien position, and the audit log.

Plain files in lea_desk/state/ (git ignores this folder):
  mails.json      every mail as read, with any hand correction (the original reading is kept beside it)
  queue.json      one action per account per mail: status, maker, checker, remarks
  meta.json       when the inbox was last looked at (for the new-mail notice) and the SLA settings
  audit_log.csv   one line per step, hash-chained: changing or deleting an earlier line breaks every hash after it
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import mailreader as P

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("ARGUS_LEA_DATA", HERE / "data"))
STATE = Path(os.environ.get("ARGUS_LEA_STATE", HERE / "state"))
INBOX = DATA / "inbox"

NEW, WIP, DONE, REJ = "New", "In progress", "Done", "Rejected - needs clarification"
CLOSED = "Closed - no action"         # maker proposed and checker agreed that nothing is to be done on the account
STATUSES = (NEW, WIP, DONE, REJ, CLOSED)
AWAIT, RETURNED = "Awaiting checker", "Returned to maker"
DEFAULT_SLA = {"FREEZE": 24, "LIEN_MARK": 24, "UNFREEZE": 72, "LIEN_REMOVE": 72, "immediate": 4}
AUDIT_COLS = ["time", "user", "role", "item_id", "mail_id", "event", "from_status", "to_status", "remark", "prev_hash", "hash"]


class DeskError(Exception):
    """A step the desk refuses, with the reason in plain words."""


# ------------------------------------------------------------------ files
def _p(name: str) -> Path:
    return STATE / name


def _load(name: str, default):
    f = _p(name)
    if not f.exists():
        return default
    return json.loads(f.read_text(encoding="utf-8"))


def _save(name: str, obj) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = _p(name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(_p(name))


def mails() -> dict[str, dict]:
    return _load("mails.json", {})


def queue() -> list[dict]:
    return _load("queue.json", [])


def meta() -> dict:
    m = _load("meta.json", {})
    m.setdefault("sla", dict(DEFAULT_SLA))
    return m


def save_meta(m: dict) -> None:
    _save("meta.json", m)


# ------------------------------------------------------------------ audit log (hash chain)
def _hash(prev: str, row: dict) -> str:
    body = "|".join(str(row.get(c, "")) for c in AUDIT_COLS[:-2])
    return hashlib.sha256((prev + "|" + body).encode("utf-8")).hexdigest()


def audit(user: str, role: str, event: str, item_id: str = "", mail_id: str = "", frm: str = "", to: str = "",
          remark: str = "", when: datetime | None = None) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    f = _p("audit_log.csv")
    prev = "start"
    if f.exists():
        with f.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        if rows:
            prev = rows[-1]["hash"]
    row = dict(time=(when or datetime.now()).replace(microsecond=0).isoformat(sep=" "), user=user, role=role, item_id=item_id,
               mail_id=mail_id, event=event, from_status=frm, to_status=to, remark=remark.replace("\n", " "), prev_hash=prev)
    row["hash"] = _hash(prev, row)
    new = not f.exists()
    with f.open("a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=AUDIT_COLS)
        if new:
            w.writeheader()
        w.writerow(row)


def audit_rows() -> list[dict]:
    f = _p("audit_log.csv")
    if not f.exists():
        return []
    with f.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def verify_audit() -> tuple[bool, int | None]:
    """(True, None) when every line still matches its hash; else (False, number of the first broken line, 1 = first entry)."""
    prev = "start"
    for i, r in enumerate(audit_rows(), 1):
        if r["prev_hash"] != prev or _hash(prev, r) != r["hash"]:
            return False, i
        prev = r["hash"]
    return True, None


# ------------------------------------------------------------------ reading the inbox
def _items_for(p: P.Parsed) -> list[dict]:
    out = []
    if p.kind == "info":
        return out
    for n, r in enumerate(p.rows, 1):
        out.append(dict(id=f"{p.mail_id}-{n}", mail_id=p.mail_id, account=r.account, action=r.action, amount=r.amount,
                        amount_src=r.amount_src, ours=r.ours, lea=p.lea or p.sender_name, officer=p.officer,
                        sender_addr=p.sender_addr, domain_known=p.domain_known, ack=p.ack, fir=p.fir, legal=p.legal,
                        court=p.court, received=p.received.isoformat() if p.received else None,
                        deadline=p.deadline.isoformat() if p.deadline else None, immediate=p.immediate,
                        confidence=p.confidence, reasons=list(p.reasons), status=NEW, stage="", maker="", proposed_at=None,
                        checker="", done_at=None, remark=""))
    return out


def sync(now: datetime | None = None, immediate_hours: float | None = None) -> list[str]:
    """Read every mail in the inbox the desk has not seen yet. Returns the new mail ids. The first run also loads the seeded
    history (older requests already worked, so the account positions have something to check against)."""
    now = now or datetime.now()
    known, q, m = mails(), queue(), meta()
    first = not known and not q
    ih = immediate_hours if immediate_hours is not None else m["sla"].get("immediate", 4)
    files = sorted([*INBOX.glob("*.eml"), *INBOX.glob("*.txt")]) if INBOX.exists() else []
    new_ids = []
    for f in files:
        mid = f.stem.split("_")[0]
        if mid in known:
            continue
        p = P.parse(f, ih)
        d = p.to_dict()
        d["ingested_at"] = now.replace(microsecond=0).isoformat()
        known[mid] = d
        q.extend(_items_for(p))
        new_ids.append(mid)
    if first and new_ids:
        seed = set(json.loads((DATA / "seed_done.json").read_text(encoding="utf-8"))) if (DATA / "seed_done.json").exists() else set()
        q.sort(key=lambda x: (x["received"] or "", x["id"]))
        for it in q:
            if it["mail_id"] in seed and it["action"]:
                rec = datetime.fromisoformat(it["received"])
                t_p, t_d = min(rec + timedelta(hours=2), now), min(rec + timedelta(hours=5), now)
                it.update(status=DONE, maker="Seed maker", proposed_at=t_p.isoformat(), checker="Seed checker",
                          done_at=t_d.isoformat(), remark="Worked before this demo started (seeded history)")
                audit("Seed maker", "Maker", "Proposed", it["id"], it["mail_id"], NEW, WIP, "seeded history", when=t_p)
                audit("Seed checker", "Checker", "Approved", it["id"], it["mail_id"], WIP, DONE, "seeded history", when=t_d)
        m.setdefault("last_seen", (now - timedelta(hours=12)).isoformat())
        save_meta(m)
    if new_ids:
        _save("mails.json", known)
        _save("queue.json", q)
        if not first:
            audit("system", "Desk", "Mails read", mail_id=", ".join(new_ids), remark=f"{len(new_ids)} new mail(s)", when=now)
        else:
            audit("system", "Desk", "Inbox loaded", remark=f"{len(new_ids)} fictional mails", when=now)
    return new_ids


def new_since_seen() -> list[dict]:
    m, ms = meta(), mails()
    seen = datetime.fromisoformat(m["last_seen"]) if m.get("last_seen") else datetime.min
    return sorted((d for d in ms.values() if d.get("received") and datetime.fromisoformat(d["received"]) > seen),
                  key=lambda d: d["received"], reverse=True)


def mark_seen(now: datetime | None = None) -> None:
    m = meta()
    m["last_seen"] = (now or datetime.now()).replace(microsecond=0).isoformat()
    save_meta(m)


# ------------------------------------------------------------------ SLA and ageing
def deadline(it: dict, sla: dict) -> tuple[datetime | None, str]:
    if it.get("deadline"):
        return datetime.fromisoformat(it["deadline"]), "mail"
    if not it.get("received"):
        return None, ""
    h = sla.get(it.get("action") or "FREEZE", 24)
    return datetime.fromisoformat(it["received"]) + timedelta(hours=float(h)), "default"


def ageing(it: dict, now: datetime, sla: dict) -> tuple[str, float | None]:
    """('done' | 'overdue' | 'due soon' | 'on time', hours left). Due soon = less than a third of the allowed time is left."""
    dl, _ = deadline(it, sla)
    if it["status"] in (DONE, REJ, CLOSED):
        return ("parked" if it["status"] == REJ else "done"), None
    if dl is None:
        return "on time", None
    left = (dl - now).total_seconds() / 3600
    if left < 0:
        return "overdue", left
    allowed = (dl - datetime.fromisoformat(it["received"])).total_seconds() / 3600 if it.get("received") else 24
    return ("due soon" if left < max(allowed, 0.5) / 3 else "on time"), left


# ------------------------------------------------------------------ account positions and conflict checks
def same_case(a: dict, b: dict) -> bool:
    return bool((a.get("ack") and a.get("ack") == b.get("ack")) or (a.get("fir") and a.get("fir") == b.get("fir")))


def case_label(it: dict) -> str:
    return " / ".join(x for x in (f"Ack {it['ack']}" if it.get("ack") else "", f"FIR {it['fir']}" if it.get("fir") else "") if x) or "no case ref"


def positions(items: list[dict], exclude: str | None = None) -> dict[str, dict]:
    """Each account's live position from the Done actions, in the order they were done."""
    pos: dict[str, dict] = {}
    done = sorted((x for x in items if x["status"] == DONE and x["id"] != exclude and x.get("action")),
                  key=lambda x: (x.get("done_at") or "", x["id"]))
    for it in done:
        a = pos.setdefault(it["account"], {"freezes": [], "liens": [], "events": []})
        act, note = it["action"], ""
        if act == "FREEZE":
            if not any(same_case(f, it) for f in a["freezes"]):
                a["freezes"].append(dict(item=it["id"], lea=it["lea"], ack=it["ack"], fir=it["fir"], since=it["done_at"]))
        elif act == "UNFREEZE":
            keep = [f for f in a["freezes"] if not same_case(f, it)]
            note = "" if len(keep) < len(a["freezes"]) else "no matching freeze was on record"
            a["freezes"] = keep
        elif act == "LIEN_MARK":
            a["liens"].append(dict(item=it["id"], lea=it["lea"], ack=it["ack"], fir=it["fir"], amount=it.get("amount") or 0,
                                   since=it["done_at"]))
        elif act == "LIEN_REMOVE":
            left = it.get("amount")
            for ln in [x for x in a["liens"] if same_case(x, it)]:
                if left is None or left >= ln["amount"]:
                    left = None if left is None else left - ln["amount"]
                    a["liens"].remove(ln)
                else:
                    ln["amount"] -= left
                    left = 0
                if left == 0:
                    break
        a["events"].append(dict(item=it["id"], action=act, amount=it.get("amount"), case=case_label(it), lea=it["lea"],
                                when=it["done_at"], maker=it["maker"], checker=it["checker"], note=note))
    return pos


def checks(it: dict, items: list[dict]) -> list[tuple[str, str]]:
    """[(level, text)] for one action. level 'conflict' needs the checker to tick that it was reviewed; 'info' is a note."""
    out: list[tuple[str, str]] = []
    act, acc = it.get("action"), it["account"]
    if not act:
        out.append(("conflict", "The mail does not say which action to take: correct it or ask the LEA to clarify"))
    if not it.get("ours", True):
        out.append(("conflict", "Not a Demo Bank account number: reply that it is not maintained with us, or pass it to the right bank"))
    if not it.get("domain_known", True):
        out.append(("conflict", "Sender domain is not on the known LEA list: confirm by call-back from the official directory "
                                "before acting (fake police mails are used to unfreeze mule accounts)"))
    if act in ("LIEN_MARK", "LIEN_REMOVE") and it.get("amount") in (None, 0):
        out.append(("conflict", "Lien amount not stated"))
    others = [x for x in items if x["id"] != it["id"] and x["status"] not in (REJ, CLOSED)]
    for x in others:
        if x["account"] == acc and x.get("action") == act and act and same_case(x, it) and \
                (x.get("received") or "", x["id"]) < (it.get("received") or "", it["id"]):
            out.append(("conflict", f"Repeat of {x['id']} (same account, action and case, {x['status'].lower()}): likely a "
                                    "reminder, do not act twice"))
            break
    pos = positions(items, exclude=it["id"]).get(acc, {"freezes": [], "liens": []})
    fz, li = pos["freezes"], pos["liens"]
    mine = [f for f in fz if same_case(f, it)]
    other = [f for f in fz if not same_case(f, it)]
    oth_txt = "; ".join(f"{case_label(f)} by {f['lea']}" for f in other)
    if act == "FREEZE" and other and not mine:
        out.append(("info", f"Already under debit freeze for {oth_txt}"))
    if act == "UNFREEZE":
        if not fz:
            out.append(("conflict", "No active debit freeze on record for this account"))
        elif not mine:
            out.append(("conflict", f"No freeze on record for this case; the account is frozen under {oth_txt}"))
        elif other:
            out.append(("conflict", f"Account is also frozen under {oth_txt}: it stays debit-frozen after this release, "
                                    "say so in the reply"))
        if li:
            out.append(("info", f"Lien of Rs {P_rs(sum(x['amount'] for x in li))} stays on the account after unfreeze"))
        pend = [x for x in others if x["account"] == acc and x.get("action") == "FREEZE" and x["status"] != DONE]
        if pend:
            out.append(("info", f"A freeze request for this account is still open ({', '.join(x['id'] for x in pend)})"))
    if act == "LIEN_MARK" and fz:
        out.append(("info", "Account is already under debit freeze"))
    if act == "LIEN_REMOVE":
        lmine = [x for x in li if same_case(x, it)]
        tot = sum(x["amount"] for x in lmine)
        if not lmine:
            out.append(("conflict", "No lien on record for this case"))
        elif it.get("amount") and it["amount"] > tot:
            out.append(("conflict", f"Release of Rs {P_rs(it['amount'])} is more than the lien on record of Rs {P_rs(tot)}"))
        elif it.get("amount") and it["amount"] < tot:
            out.append(("info", f"Partial release: Rs {P_rs(tot - it['amount'])} stays under lien for this case"))
    for r in it.get("reasons", []):
        if r.startswith(("No legal provision", "No FIR", "Police station", "Lien amount taken")):
            out.append(("info", r))
    return out


def P_rs(x) -> str:
    if x is None:
        return "-"
    s = f"{int(round(float(x)))}"
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(([head] if head else []) + parts) + "," + tail


# ------------------------------------------------------------------ maker-checker steps
def _find(q: list[dict], item_id: str) -> dict:
    for x in q:
        if x["id"] == item_id:
            return x
    raise DeskError(f"No action {item_id} in the queue")


def _need(user: str) -> str:
    user = (user or "").strip()
    if not user:
        raise DeskError("Type your name in the sidebar first")
    return user


def propose(item_id: str, user: str, remark: str = "", now: datetime | None = None) -> dict:
    """Maker: I have checked the mail and the account; please approve. New / In progress -> In progress, awaiting checker."""
    user, now, q = _need(user), now or datetime.now(), queue()
    it = _find(q, item_id)
    if it["status"] not in (NEW, WIP) or it["stage"] == AWAIT:
        raise DeskError(f"{item_id} is {it['status'].lower()}{' (' + it['stage'].lower() + ')' if it['stage'] else ''}: "
                        "only new or returned actions can be proposed")
    if not it.get("action"):
        raise DeskError("Set the action first (correct the mail in the Inbox tab), or mark it as needing clarification")
    frm = it["status"]
    it.update(status=WIP, stage=AWAIT, maker=user, proposed_at=now.isoformat(), remark=remark or it["remark"], close=False)
    _save("queue.json", q)
    audit(user, "Maker", "Proposed", item_id, it["mail_id"], frm, WIP, remark, when=now)
    return it


def propose_close(item_id: str, user: str, remark: str = "", now: datetime | None = None) -> dict:
    """Maker: nothing is to be done on this account (for example the mail only asks for information). Goes to the checker
    like any other proposal; once approved it is Closed - no action, and the account's position does not change."""
    user, now, q = _need(user), now or datetime.now(), queue()
    it = _find(q, item_id)
    if it["status"] not in (NEW, WIP) or it["stage"] == AWAIT:
        raise DeskError(f"{item_id} is {it['status'].lower()}{' (' + it['stage'].lower() + ')' if it['stage'] else ''}: "
                        "only new or returned actions can be proposed")
    frm = it["status"]
    it.update(status=WIP, stage=AWAIT, maker=user, proposed_at=now.isoformat(), remark=remark or "No action needed", close=True)
    _save("queue.json", q)
    audit(user, "Maker", "Proposed: no action", item_id, it["mail_id"], frm, WIP, remark or "No action needed", when=now)
    return it


def approve(item_id: str, user: str, remark: str = "", reviewed: bool = False, now: datetime | None = None) -> dict:
    """Checker: approve the maker's proposal. Needs a different person, and a ticked review plus remark if a conflict is open."""
    user, now, q = _need(user), now or datetime.now(), queue()
    it = _find(q, item_id)
    if it["stage"] != AWAIT:
        raise DeskError(f"{item_id} is not waiting for a checker")
    if user.lower() == (it["maker"] or "").lower():
        raise DeskError("The checker must be a different person from the maker")
    if it.get("close"):                       # agreeing that nothing is done: the account does not change, so no conflict gate
        it.update(status=CLOSED, stage="", checker=user, done_at=now.isoformat(), remark=remark or it["remark"])
        _save("queue.json", q)
        audit(user, "Checker", "Approved: closed, no action", item_id, it["mail_id"], WIP, CLOSED, remark, when=now)
        return it
    conf = [t for lvl, t in checks(it, q) if lvl == "conflict"]
    if conf and not (reviewed and remark.strip()):
        raise DeskError("This action has an open conflict: tick that you reviewed it and write why it is still right")
    it.update(status=DONE, stage="", checker=user, done_at=now.isoformat(), remark=remark or it["remark"])
    _save("queue.json", q)
    audit(user, "Checker", "Approved", item_id, it["mail_id"], WIP, DONE, remark + (" [conflict reviewed]" if conf else ""), when=now)
    return it


def send_back(item_id: str, user: str, remark: str, now: datetime | None = None) -> dict:
    """Checker: return to the maker with a remark (stays In progress)."""
    user, now, q = _need(user), now or datetime.now(), queue()
    it = _find(q, item_id)
    if it["stage"] != AWAIT:
        raise DeskError(f"{item_id} is not waiting for a checker")
    if not remark.strip():
        raise DeskError("Write what the maker should fix")
    if user.lower() == (it["maker"] or "").lower():
        raise DeskError("The checker must be a different person from the maker")
    it.update(stage=RETURNED, remark=remark)
    _save("queue.json", q)
    audit(user, "Checker", "Returned to maker", item_id, it["mail_id"], WIP, WIP, remark, when=now)
    return it


def clarify(item_id: str, user: str, role: str, remark: str, now: datetime | None = None) -> dict:
    """Maker or checker: park it as Rejected - needs clarification from the LEA, with what is missing."""
    user, now, q = _need(user), now or datetime.now(), queue()
    it = _find(q, item_id)
    if it["status"] in (DONE, REJ, CLOSED):
        raise DeskError(f"{item_id} is already {it['status'].lower()}")
    if not remark.strip():
        raise DeskError("Write what the LEA must clarify")
    frm = it["status"]
    it.update(status=REJ, stage="", remark=remark)
    _save("queue.json", q)
    audit(user, role, "Needs clarification", item_id, it["mail_id"], frm, REJ, remark, when=now)
    return it


def reopen(item_id: str, user: str, remark: str, now: datetime | None = None) -> dict:
    """Maker: the clarification came; take it back into work."""
    user, now, q = _need(user), now or datetime.now(), queue()
    it = _find(q, item_id)
    if it["status"] != REJ:
        raise DeskError(f"{item_id} is not waiting for clarification")
    it.update(status=WIP, stage=RETURNED, remark=remark)
    _save("queue.json", q)
    audit(user, "Maker", "Reopened", item_id, it["mail_id"], REJ, WIP, remark, when=now)
    return it


def correct(mail_id: str, user: str, fields: dict, rows: list[dict], now: datetime | None = None) -> list[dict]:
    """Hand correction of a mail's reading. Rebuilds its actions, only while none of them has been proposed or done."""
    user, now = _need(user), now or datetime.now()
    ms, q = mails(), queue()
    if mail_id not in ms:
        raise DeskError(f"No mail {mail_id}")
    mine = [x for x in q if x["mail_id"] == mail_id]
    if any(x["status"] == DONE or x["stage"] == AWAIT for x in mine):
        raise DeskError("An action from this mail is already with the checker or done: corrections are closed for it")
    d = ms[mail_id]
    d.setdefault("original", {k: d[k] for k in ("lea", "ack", "fir", "deadline", "rows", "kind", "confidence")})
    changed = []
    for k in ("lea", "ack", "fir", "legal", "deadline"):
        if k in fields and (fields[k] or None) != (d.get(k) or None):
            changed.append(k)
            d[k] = fields[k] or ("" if k != "deadline" else None)
    new_rows = []
    for r in rows:
        acc = "".join(ch for ch in str(r.get("account", "")) if ch.isdigit())
        if not acc:
            continue
        act = r.get("action") or None
        amt = float(r["amount"]) if r.get("amount") not in (None, "", 0) else None
        new_rows.append(dict(account=acc, action=act, amount=amt, amount_src="hand" if amt else "",
                             ours=bool(P.OUR_ACCOUNT.match(acc))))
    if new_rows != d["rows"]:
        changed.append("accounts/actions")
    d["rows"] = new_rows
    if d.get("kind") != "info" and any(r["action"] for r in new_rows):
        d["kind"] = "request"
    p = P.Parsed.from_dict({k: v for k, v in d.items() if k in P.Parsed.__dataclass_fields__})
    P.score(p)
    d["confidence"], d["reasons"] = p.confidence, p.reasons + [f"Corrected by hand by {user}"]
    d["corrected_by"] = user
    ms[mail_id] = d
    p.reasons = d["reasons"]
    q = [x for x in q if x["mail_id"] != mail_id] + _items_for(p)
    _save("mails.json", ms)
    _save("queue.json", q)
    audit(user, "Maker", "Corrected reading", mail_id=mail_id, remark="changed: " + (", ".join(changed) or "nothing"), when=now)
    return [x for x in q if x["mail_id"] == mail_id]


# ------------------------------------------------------------------ acting from the inbox table (one select per row)
CLARIFY_CHOICE, NOACTION_CHOICE, REJECT_CHOICE = "Ask LEA for clarification", "Info only / no action", "Reject (return to maker)"
CODE = {lab: code for code, lab in P.LABEL.items()}
MAKER_CHOICES = [*P.LABEL.values(), CLARIFY_CHOICE, NOACTION_CHOICE]
CHECKER_CHOICES = [*P.LABEL.values(), CLARIFY_CHOICE, NOACTION_CHOICE, REJECT_CHOICE]


def set_action(item_id: str, action: str, user: str, now: datetime | None = None) -> dict:
    """Maker: change the action of one account line before proposing it (same rule as a hand correction: not once it is
    with the checker or done). The mail's reading is updated to match and the change is logged."""
    user, now, q, ms = _need(user), now or datetime.now(), queue(), mails()
    it = _find(q, item_id)
    if action not in P.TYPES:
        raise DeskError(f"Unknown action {action}")
    if it["status"] not in (NEW, WIP) or it["stage"] == AWAIT:
        raise DeskError(f"{item_id} is {it['status'].lower()}{' (' + it['stage'].lower() + ')' if it['stage'] else ''}: "
                        "its action can no longer be changed")
    old = it.get("action")
    if old == action:
        return it
    it["action"] = action
    d = ms.get(it["mail_id"])
    n = int(item_id.rsplit("-", 1)[1]) - 1
    if d and 0 <= n < len(d.get("rows", [])):
        d["rows"][n]["action"] = action
        d["corrected_by"] = d.get("corrected_by") or user
        _save("mails.json", ms)
    _save("queue.json", q)
    audit(user, "Maker", "Action set in inbox", item_id, it["mail_id"], it["status"], it["status"],
          f"{P.LABEL.get(old, 'not stated')} -> {P.LABEL[action]}", when=now)
    return it


def inbox_apply(changes: list[dict], user: str, role: str, now: datetime | None = None) -> dict[str, tuple[bool, str]]:
    """Apply the choices made in the inbox table. changes: [{key, item_id (or None for a mail with no account line), mail_id,
    choice, remark, reviewed}]. Each row goes through the same maker-checker steps as the full form (propose, approve,
    send_back, clarify), so the same person can never propose and approve, conflict checks still gate approval, and every
    step is in the audit log. Returns {key: (done, message)}: a blocked row keeps its reason."""
    user, now = _need(user), now or datetime.now()
    out: dict[str, tuple[bool, str]] = {}
    for c in changes:
        key, iid, choice = c["key"], c.get("item_id"), c["choice"]
        remark, reviewed = (c.get("remark") or "").strip(), bool(c.get("reviewed"))
        try:
            if not iid:
                if role == "Maker" and choice == NOACTION_CHOICE:
                    audit(user, "Maker", "Marked info only", mail_id=c["mail_id"], remark=remark or "No account action in this mail",
                          when=now)
                    out[key] = (True, "Noted as info only (logged)")
                else:
                    raise DeskError("No account line in this mail: open it below and correct the reading first")
                continue
            it = _find(queue(), iid)
            if role == "Maker":
                if choice == REJECT_CHOICE:
                    raise DeskError("Only a checker can reject a proposal")
                if it["status"] == REJ and choice != CLARIFY_CHOICE:
                    raise DeskError("Parked for LEA clarification: reopen it in the Action queue first")
                if choice == CLARIFY_CHOICE:
                    clarify(iid, user, "Maker", remark or "Asked the LEA to clarify the request (from the inbox)", now)
                    out[key] = (True, "Parked: clarification asked from the LEA")
                elif choice == NOACTION_CHOICE:
                    propose_close(iid, user, remark, now)
                    out[key] = (True, "Sent to the checker: close with no action")
                else:
                    set_action(iid, CODE[choice], user, now)
                    propose(iid, user, remark, now)
                    out[key] = (True, f"Sent to the checker: {choice}")
            else:
                if it["stage"] != AWAIT:
                    raise DeskError("Not proposed by a maker yet: nothing for a checker to decide")
                proposed = NOACTION_CHOICE if it.get("close") else P.LABEL.get(it.get("action"), "")
                if choice == CLARIFY_CHOICE:
                    if user.lower() == (it["maker"] or "").lower():
                        raise DeskError("The checker must be a different person from the maker")
                    clarify(iid, user, "Checker", remark or "Checker asked the LEA to clarify (from the inbox)", now)
                    out[key] = (True, "Parked: clarification asked from the LEA")
                elif choice == proposed:
                    approve(iid, user, remark, reviewed, now)
                    out[key] = (True, "Approved: closed with no action" if it.get("close") else f"Approved and done: {choice}")
                else:
                    why = "Rejected" if choice == REJECT_CHOICE else f"Checker chose {choice}; maker proposed {proposed}"
                    send_back(iid, user, why + (f". {remark}" if remark else ""), now)
                    out[key] = (True, f"Returned to the maker ({why.lower()})")
        except DeskError as e:
            out[key] = (False, str(e))
    return out


# ------------------------------------------------------------------ reply draft (shown, never sent)
def reply_draft(mail_id: str, user: str = "") -> str:
    ms, q = mails(), queue()
    d = ms[mail_id]
    items = [x for x in q if x["mail_id"] == mail_id]
    ref = " / ".join(x for x in (f"NCRP Ack No. {d['ack']}" if d.get("ack") else "", f"FIR No. {d['fir']}" if d.get("fir") else "") if x)
    dated = datetime.fromisoformat(d["letter_date"]).strftime("%d-%m-%Y") if d.get("letter_date") else (
        datetime.fromisoformat(d["received"]).strftime("%d-%m-%Y") if d.get("received") else "")
    lines = [f"To: {d.get('sender_addr') or '(sender)'}", f"Subject: Re: {d.get('subject', '')} - action taken report", "",
             f"To {d.get('officer') or 'the Investigating Officer'}" + (f", {d['lea']}" if d.get("lea") and d["lea"] not in (d.get("officer") or "") else ""), "", "Sir/Madam,", "",
             f"With reference to your letter{(' no. ' + d['letter_ref']) if d.get('letter_ref') else ''} dated {dated}"
             f"{(' in ' + ref) if ref else ''}, we submit the following in respect of the account(s) mentioned:", ""]
    if d.get("kind") == "info":
        lines.append("The documents asked for (KYC and statement of account) are being compiled and will follow separately.")
    word = {"FREEZE": "Debit freeze marked", "LIEN_MARK": "Lien marked for Rs {amt}", "UNFREEZE": "Debit freeze lifted",
            "LIEN_REMOVE": "Lien of Rs {amt} released"}
    pos = positions(q)
    for n, it in enumerate(items, 1):
        acc = it["account"]
        if not it.get("ours", True):
            lines.append(f"{n}. A/c {acc}: not maintained with Demo Bank. Kindly take up with the bank concerned.")
            continue
        if it["status"] == DONE:
            when = datetime.fromisoformat(it["done_at"]).strftime("%d-%m-%Y %H:%M")
            txt = word.get(it["action"], "Action taken").format(amt=P_rs(it.get("amount")))
            extra = ""
            if it["action"] == "FREEZE":
                extra = " Balance available at the time of freeze: Rs [to be filled from the core banking system]."
            if it["action"] == "UNFREEZE":
                still = pos.get(acc, {}).get("freezes", [])
                if still:
                    extra = " Please note the account continues under debit freeze in " + "; ".join(case_label(f) for f in still) + "."
            lines.append(f"{n}. A/c {acc}: {txt} on {when}.{extra}")
        elif it["status"] == CLOSED:
            lines.append(f"{n}. A/c {acc}: no action on the account is required on this letter; noted for record.")
        elif it["status"] == REJ:
            lines.append(f"{n}. A/c {acc}: we request you to clarify the following before we can act: {it['remark']}")
        else:
            lines.append(f"{n}. A/c {acc}: your request is under process; the action taken report will follow.")
    lines += ["", "KYC details and the statement of account will be shared separately through the official channel.", "",
              "Regards,", user or "[Name of officer]", "Fraud Risk Management, Demo Bank", "",
              "-- Draft from the ARGUS LEA requests desk (fictional demo). Not sent. --"]
    return "\n".join(lines)


# ------------------------------------------------------------------ headline numbers
def kpis(now: datetime, sla: dict) -> dict:
    q, ms = queue(), mails()
    pos = positions(q)
    open_ = [x for x in q if x["status"] in (NEW, WIP)]
    ages = [ageing(x, now, sla)[0] for x in open_]
    today = now.date().isoformat()
    return dict(mails_today=sum(1 for d in ms.values() if (d.get("received") or "")[:10] == today),
                open=len(open_), awaiting=sum(1 for x in q if x["stage"] == AWAIT),
                overdue=ages.count("overdue"), due_soon=ages.count("due soon"),
                clarify=sum(1 for x in q if x["status"] == REJ),
                done_today=sum(1 for x in q if x["status"] == DONE and (x.get("done_at") or "")[:10] == today),
                frozen=sum(1 for a in pos.values() if a["freezes"]),
                lien_total=sum(ln["amount"] for a in pos.values() for ln in a["liens"]),
                conflicts=sum(1 for x in open_ if any(lvl == "conflict" for lvl, _ in checks(x, q))))
