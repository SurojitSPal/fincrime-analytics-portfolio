"""Who may change what: maker and checker for every data correction, second line for high-priority overrides.

  * An analyst proposes a correction: one cell, or a group of similar standard fixes. A first-line supervisor, never
    the same person, accepts it, rejects it or returns it to be redone. They cannot edit it, and rejecting or
    returning needs a comment.
  * A correction may carry one supporting document, so the approver can open the proof behind the new value. A copy
    is kept under state/ and its name and fingerprint go into the log, so a file that was later changed or removed
    is noticed and that request cannot be accepted.
  * A pending request changes nothing. Accepted changes are applied to a COPY, in the order they were accepted.
    The loaded file is never written to.
  * Going on to the dashboard with a HIGH control failing needs the second line to accept the analyst's reason.
    With only medium or low failures, the analyst's reason is logged and no approval is needed.
  * The second line (the senior) does not approve corrections. It reads the whole record, passes or fails a sample
    of accepted changes and watches the control as a whole, so that its testing stays independent.
  * Every step goes into one log where each line carries the hash of the line before it, so an edited or deleted
    line shows up. A separate head file catches lines cut off the end.

This is a demonstration of the control, not real access control: passcodes are set on first use, and anyone who can
open this folder on the computer can delete the whole record and start again. No Streamlit here.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime

import pandas as pd

import core

ANALYST, SUPERVISOR, SECOND = "analyst", "supervisor", "second"
ROLE_NAMES = {ANALYST: "an analyst", SUPERVISOR: "the first-line supervisor", SECOND: "the second line (senior)"}
PENDING, APPROVED, REJECTED, RETURNED = "Pending", "Approved", "Rejected", "Returned"
OUTCOMES = {"ACCEPTED": APPROVED, "REJECTED": REJECTED, "RETURNED": RETURNED}
KINDS = {"cell": "Cell correction", "fix": "Standard fixes", "continue": "Go on with failures open"}
MIN_PASSCODE, MIN_REASON, MIN_COMMENT = 6, 10, 5
MIN_GO_ON = 50     # the reason for going on to the dashboard with failures open
ROUNDS = 200_000
ROW = "(whole row)"
MAX_EVIDENCE = 5 * 1024 * 1024
# Allowed types of supporting document, each with the bytes its content must start with (None: plain text).
EVIDENCE_TYPES = {"pdf": b"%PDF", "png": b"\x89PNG\r\n\x1a\n", "jpg": b"\xff\xd8\xff", "jpeg": b"\xff\xd8\xff",
                  "docx": b"PK\x03\x04", "xlsx": b"PK\x03\x04", "txt": None, "csv": None, "eml": None}
_LOCK = threading.Lock()


class Refused(Exception):
    """The rules do not allow this step. The message says why."""


# ------------------------------------------------------------------ people
def users() -> dict:
    """user_id -> {name, role}. Roles are fixed here; one user has one role."""
    t = pd.read_csv(core.CONFIG / "users.csv", dtype=str, keep_default_na=False)
    return {r["user_id"]: {"name": r["name"], "role": r["role"]} for r in t.to_dict("records")}


def _passcodes() -> dict:
    p = core.STATE / "passcodes.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _digest(passcode: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", passcode.encode("utf-8"), bytes.fromhex(salt), ROUNDS).hex()


def has_passcode(user_id: str) -> bool:
    return user_id in _passcodes()


def set_passcode(user_id: str, passcode: str) -> None:
    """First use only. Kept as a salted hash, never as typed."""
    if user_id not in users():
        raise Refused("That user is not on the list.")
    if len(passcode or "") < MIN_PASSCODE:
        raise Refused(f"Use at least {MIN_PASSCODE} characters.")
    with _locked():
        kept = _passcodes()
        if user_id in kept:
            raise Refused("A passcode is already set for this user.")
        salt = secrets.token_hex(16)
        kept[user_id] = {"salt": salt, "hash": _digest(passcode, salt)}
        core.STATE.mkdir(parents=True, exist_ok=True)
        (core.STATE / "passcodes.json").write_text(json.dumps(kept), encoding="utf-8")
        _append(user_id, "PASSCODE SET", {})


def check_passcode(user_id: str, passcode: str) -> bool:
    k = _passcodes().get(user_id)
    return bool(k) and user_id in users() and hmac.compare_digest(k["hash"], _digest(passcode or "", k["salt"]))


def _need(user_id: str | None, role: str) -> None:
    u = users().get(user_id or "")
    if not u:
        raise Refused("Sign in first.")
    if u["role"] != role:
        raise Refused(f"Only {ROLE_NAMES[role]} can do this.")


# ------------------------------------------------------------------ the log
def _log_path():
    return core.STATE / "approval_log.jsonl"


def _head_path():
    return core.STATE / "approval_head.json"


@contextmanager
def _locked():
    """One writer at a time, also across the dashboard and the pane running side by side."""
    core.STATE.mkdir(parents=True, exist_ok=True)
    path = core.STATE / "approval.lock"
    with _LOCK:
        for _ in range(100):
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                break
            except FileExistsError:
                if time.time() - path.stat().st_mtime > 30:     # left behind by a closed program
                    path.unlink(missing_ok=True)
                time.sleep(0.05)
        else:
            raise Refused("The record is busy. Try again.")
        try:
            yield
        finally:
            os.close(fd)
            path.unlink(missing_ok=True)


def _hash(prev: str, entry: dict) -> str:
    return hashlib.sha256((prev + json.dumps(entry, sort_keys=True, ensure_ascii=False)).encode("utf-8")).hexdigest()


def read_log() -> list:
    p = _log_path()
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").split("\n"):
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                out.append({"broken": line})
    return out


def verify(log: list | None = None) -> str:
    """'' when the record is whole, else what is wrong with it."""
    log = read_log() if log is None else log
    prev = ""
    for n, e in enumerate(log, 1):
        body = {k: v for k, v in e.items() if k not in ("prev", "hash")}
        if "broken" in e or e.get("seq") != n or e.get("prev") != prev or e.get("hash") != _hash(prev, body):
            return f"Line {n} of the approval record was changed, added or removed."
        prev = e["hash"]
    if _head_path().exists():
        head = json.loads(_head_path().read_text(encoding="utf-8"))
        if len(log) < head["seq"] or log[head["seq"] - 1]["hash"] != head["hash"]:
            return "Lines are missing from the end of the approval record."
    elif len(log) > 1:
        return "The approval record's head file is missing."
    return ""


def _append(user_id: str, event: str, data: dict) -> dict:
    """Call inside _locked(). Refuses to write onto a record that no longer checks out."""
    log = read_log()
    bad = verify(log)
    if bad:
        raise Refused(bad)
    u = users()[user_id]
    prev = log[-1]["hash"] if log else ""
    entry = {"seq": len(log) + 1, "when": datetime.now().isoformat(timespec="seconds"), "user": user_id,
             "role": u["role"], "event": event, "data": data}
    entry = {**entry, "prev": prev, "hash": _hash(prev, entry)}
    with _log_path().open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")
    _head_path().write_text(json.dumps({"seq": entry["seq"], "hash": entry["hash"]}), encoding="utf-8")
    return entry


def requests(log: list | None = None) -> list:
    """Every request with where it stands, oldest first."""
    log = read_log() if log is None else log
    by_id: dict = {}
    for e in log:
        d = e.get("data") or {}
        if e.get("event") == "PROPOSED":
            by_id[d["id"]] = {**d, "status": PENDING, "made_by": e["user"], "made_at": e["when"], "decided_by": "",
                              "decided_at": "", "comment": "", "order": 0}
        elif e.get("event") in OUTCOMES and d.get("id") in by_id:
            r = by_id[d["id"]]
            if r["status"] == PENDING:
                r.update(status=OUTCOMES[e["event"]], decided_by=e["user"],
                         decided_at=e["when"], comment=d.get("comment", ""), order=e["seq"])
    return list(by_id.values())


def same_file(r: dict, f: core.Loaded) -> bool:
    return (r["sha"], r["sheet"], r["header"]) == (f.sha, f.sheet, f.header_number)


# ------------------------------------------------------------------ the approved copy
def _put(df: pd.DataFrame, i: int, column: str, value: str) -> None:
    if df[column].dtype != object:
        df[column] = df[column].astype(object)
    df.iat[i, df.columns.get_loc(column)] = value if value != "" else None


def apply_changes(f: core.Loaded, changes: list) -> tuple[core.Loaded, list, list]:
    """(copy with these changes, applied, skipped). A change whose 'before' no longer matches is skipped."""
    df = f.df.copy()
    orig = list(f.orig) or list(range(len(f.df)))
    at = {o: n for n, o in enumerate(orig)}
    applied, skipped, gone = [], [], set()
    for c in changes:
        n = at.get(c["i"])
        if n is None or n in gone or (c["column"] != ROW and c["column"] not in df.columns):
            skipped.append(c)
        elif c["column"] == ROW:
            gone.add(n)
            applied.append(c)
        elif core.text(df[c["column"]].iloc[n]) != c["before"]:
            skipped.append(c)
        else:
            _put(df, n, c["column"], c["after"])
            applied.append(c)
    keep = [n for n in range(len(df)) if n not in gone]
    numbers = tuple(f.row_no(n) for n in keep)
    out = replace(f, df=df.iloc[keep].reset_index(drop=True), row_numbers=numbers, orig=tuple(orig[n] for n in keep),
                  positions=tuple(f.positions[n] for n in keep) if f.positions else ())
    return out, applied, skipped


def current(f: core.Loaded) -> tuple[core.Loaded, list]:
    """The loaded file with every accepted change on it, and the list of those changes with who and when.
    With a record that does not check out, nothing is applied."""
    log = read_log()
    if verify(log):
        return f, []
    done = sorted((r for r in requests(log) if r["status"] == APPROVED and r["kind"] != "continue" and same_file(r, f)),
                  key=lambda r: r["order"])
    if not done:
        return f, []
    changes = [{**c, "request": r["id"], "reason": r["reason"], "evidence": r.get("evidence"), "made_by": r["made_by"], "made_at": r["made_at"],
                "decided_by": r["decided_by"], "decided_at": r["decided_at"]} for r in done for c in r["changes"]]
    out, applied, _ = apply_changes(f, changes)
    return replace(out, version=",".join(r["id"] for r in done)), applied


def onto(rows: pd.DataFrame, original: core.Loaded, applied: list) -> pd.DataFrame | None:
    """The same approved changes on the dashboard's own table of rows. None if the two tables do not line up."""
    if len(rows) == original.full_rows and original.positions:
        place = dict(enumerate(original.positions))
    elif len(rows) == len(original.df):
        place = {n: n for n in range(len(rows))}
    else:
        return None
    out = rows.copy()
    gone = []
    for c in applied:
        p = place[c["i"]]
        if c["column"] == ROW:
            gone.append(p)
        elif c["column"] in out.columns:
            _put(out, p, c["column"], c["after"])
        else:
            return None
    return out.drop(index=out.index[gone]).reset_index(drop=True)


# ------------------------------------------------------------------ propose
def tidy(text: str) -> str:
    """A reason as it is stored and counted: no spaces at either end, and a run of spaces or line breaks is one space."""
    return " ".join((text or "").split())


def _reason(text: str) -> str:
    text = tidy(text)
    if len(text) < MIN_REASON:
        raise Refused(f"Write a reason of at least {MIN_REASON} characters.")
    return text


def _go_on_reason(text: str) -> str:
    text = tidy(text)
    if len(text) < MIN_GO_ON:
        raise Refused(f"Write a reason of at least {MIN_GO_ON} characters. This one has {len(text)}.")
    return text


# ------------------------------------------------------------------ supporting documents
def _document(evidence) -> tuple | None:
    """(name, bytes) as attached, checked for type and size and with the name cleaned. None when nothing is attached."""
    if evidence is None:
        return None
    name, data = evidence
    name = "".join(ch for ch in str(name).replace("\\", "/").split("/")[-1] if ch.isprintable()).strip()
    name = name.lstrip("=+-@. ")
    stem, dot, ext = name.rpartition(".")
    ext = ext.lower()
    if not dot or ext not in EVIDENCE_TYPES:
        raise Refused(f"Attach one of these types: {', '.join(EVIDENCE_TYPES)}.")
    if not data:
        raise Refused("The attached file is empty.")
    if len(data) > MAX_EVIDENCE:
        raise Refused(f"The attached file is over {MAX_EVIDENCE // (1024 * 1024)} MB.")
    start = EVIDENCE_TYPES[ext]
    if (start is None and b"\x00" in data) or (start is not None and not data.startswith(start)):
        raise Refused(f"The attached file is not really a .{ext} file.")
    return f"{stem[:80]}.{ext}", bytes(data)


def _evidence_path(request_id: str, name: str):
    return core.STATE / "evidence" / f"{request_id}.{name.rpartition('.')[2]}"


def evidence_bytes(request_id: str, evidence: dict | None) -> bytes | None:
    """The kept copy of a request's document, or None if it is missing or no longer matches its fingerprint."""
    if not evidence:
        return None
    try:
        data = _evidence_path(request_id, evidence["name"]).read_bytes()
    except OSError:
        return None
    return data if hashlib.sha256(data).hexdigest() == evidence["sha256"] else None


def evidence_state(request_id: str, evidence: dict | None) -> str:
    """What the record shows: nothing attached, the file's name, or the name with a warning."""
    if not evidence:
        return ""
    ok = evidence_bytes(request_id, evidence) is not None
    return evidence["name"] if ok else f"{evidence['name']} (MISSING OR CHANGED)"


def _propose(user_id: str, f: core.Loaded, kind: str, reason: str, extra: dict, document: tuple | None = None) -> str:
    with _locked():
        log = read_log()
        rs = requests(log)
        pending = [r for r in rs if r["status"] == PENDING and same_file(r, f)]
        if kind == "continue" and any(r["kind"] == "continue" for r in pending):
            raise Refused("A request to go on is already waiting for the second line.")
        taken = {(c["i"], c["column"]) for r in pending for c in r.get("changes", [])}
        if any((c["i"], c["column"]) in taken for c in extra.get("changes", [])):
            raise Refused("A request on one of these cells is already waiting for the supervisor.")
        rid = f"REQ-{len(rs) + 1:03d}"
        if document:
            bad = verify(log)           # keep no file for a request that cannot be recorded
            if bad:
                raise Refused(bad)
            name, data = document
            path = _evidence_path(rid, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            extra = {**extra, "evidence": {"name": name, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}}
        _append(user_id, "PROPOSED", {"id": rid, "kind": kind, "file": f.name, "sha": f.sha, "sheet": f.sheet,
                                      "header": f.header_number, "reason": reason, **extra})
    return rid


def change(f: core.Loaded, i: int, column: str, after: str, step: str = "Typed by the analyst") -> dict:
    """One change to row i of the copy f (i counts data rows from 0)."""
    n = int(i)
    orig = f.orig[n] if f.orig else n
    if column == ROW:
        return {"i": int(orig), "row": f.row_no(n), "cell": f"row {f.row_no(n)}", "column": ROW,
                "before": "repeats an earlier row", "after": "removed", "step": step}
    return {"i": int(orig), "row": f.row_no(n), "cell": f"{f.letter(column)}{f.row_no(n)}", "column": column,
            "before": core.text(f.df[column].iloc[n]), "after": after, "step": step}


def propose_cell(user_id: str, f: core.Loaded, i: int, column: str, after: str, reason: str, evidence=None) -> str:
    """f is the approved copy as it stands now. evidence is an optional (file name, bytes) supporting document."""
    _need(user_id, ANALYST)
    if column not in f.df.columns or not 0 <= i < len(f.df):
        raise Refused("That cell is not in the file.")
    c = change(f, i, column, (after or "").strip())
    if c["before"] == c["after"]:
        raise Refused("The new value is the same as the old one.")
    return _propose(user_id, f, "cell", _reason(reason), {"changes": [c]}, _document(evidence))


def propose_fixes(user_id: str, f: core.Loaded, fixes: pd.DataFrame, reason: str, evidence=None) -> list:
    """fixes is the change list from fix.apply() on the copy f. Similar fixes go together, one request per kind of
    fix, so the supervisor can accept one kind and reject another. The exact cells are frozen into each request.
    An optional supporting document is kept with each of the requests. Returns the request numbers."""
    _need(user_id, ANALYST)
    if fixes.empty:
        raise Refused("The chosen fixes change nothing.")
    done, rows = [], {}
    for r in fixes.to_dict("records"):
        n = int(r["Data row"]) - 1
        if r["Column"] == ROW:
            done.append(change(f, n, ROW, "removed", r["Step"]))
            continue
        key = (n, r["Column"])
        if key in rows:                 # two steps on one cell: one change, first 'before', last 'after'
            rows[key]["after"] = core.text(r["After"])
            rows[key]["step"] += "; " + r["Step"]
        else:
            rows[key] = change(f, n, r["Column"], core.text(r["After"]), r["Step"])
            done.append(rows[key])
    groups: dict = {}
    for c in done:
        if c["before"] != c["after"]:
            groups.setdefault(c["step"], []).append(c)
    if not groups:
        raise Refused("The chosen fixes change nothing.")
    reason = _reason(reason)
    document = _document(evidence)
    waiting = {(c["i"], c["column"]) for r in requests() if r["status"] == PENDING and same_file(r, f)
               for c in r.get("changes", [])}
    if any((c["i"], c["column"]) in waiting for g in groups.values() for c in g):
        raise Refused("A request on one of these cells is already waiting for the supervisor.")
    return [_propose(user_id, f, "fix", reason, {"label": label, "changes": g}, document) for label, g in groups.items()]


def high(results) -> list:
    return [r for r in results if r.verdict == "FAIL" and r.severity == "high"]


def lower(results) -> list:
    return [r for r in results if r.verdict == "FAIL" and r.severity != "high"]


def _open(results) -> dict:
    return {r.rule_id: int(r.exceptions) for r in results if r.verdict == "FAIL"}


def propose_continue(user_id: str, f: core.Loaded, results, reason: str) -> str:
    """Ask the second line to let the file go on with a high control failing. The reason covers all open failures."""
    _need(user_id, ANALYST)
    if not high(results):
        raise Refused("No high control is failing, so no approval is needed.")
    return _propose(user_id, f, "continue", _go_on_reason(reason), {"rules": _open(results)})


def log_reason(user_id: str, f: core.Loaded, results, reason: str) -> None:
    """Medium and low failures: the reason is recorded, nobody approves it."""
    _need(user_id, ANALYST)
    if high(results):
        raise Refused("A high control is failing: the reason has to go to the second line.")
    if not lower(results):
        raise Refused("Nothing is failing, so no reason is needed.")
    reason = _go_on_reason(reason)
    with _locked():
        _append(user_id, "REASON LOGGED", {"file": f.name, "sha": f.sha, "sheet": f.sheet, "header": f.header_number,
                                           "rules": _open(results), "reason": reason})


def _covers(rules: dict, open_) -> bool:
    return all(r.rule_id in rules and int(r.exceptions) <= rules[r.rule_id] for r in open_)


def cover(f: core.Loaded, results) -> dict | None:
    """The second line's acceptance that still covers the high controls failing now, if there is one."""
    log = read_log()
    if verify(log):
        return None
    for r in reversed(requests(log)):
        if r["status"] == APPROVED and r["kind"] == "continue" and same_file(r, f) and _covers(r["rules"], high(results)):
            return r
    return None


def noted(f: core.Loaded, results) -> dict | None:
    """The logged (or accepted) reason that covers the medium and low controls failing now, if there is one."""
    log = read_log()
    if verify(log):
        return None
    found = [{**e["data"], "made_by": e["user"], "when": e["when"]} for e in log
             if e["event"] == "REASON LOGGED" and same_file(e["data"], f)]
    found += [{**r, "when": r["decided_at"]} for r in requests(log)
              if r["status"] == APPROVED and r["kind"] == "continue" and same_file(r, f)]
    for d in sorted(found, key=lambda d: d["when"], reverse=True):
        if _covers(d["rules"], lower(results)):
            return d
    return None


# ------------------------------------------------------------------ second-line testing
def tested() -> set:
    """(request, cell) pairs the second line has already tested."""
    return {(e["data"]["id"], e["data"]["cell"]) for e in read_log() if e.get("event") == "SAMPLE TESTED"}


def sample(f_applied: list, size: int) -> list:
    """A random draw from the applied changes not tested yet."""
    done = tested()
    left = [c for c in f_applied if (c["request"], c["cell"]) not in done]
    return secrets.SystemRandom().sample(left, min(size, len(left)))


def record_test(user_id: str, change_: dict, passed: bool, comment: str = "") -> None:
    """The second line's pass or fail on one sampled change. It reports; it does not reverse anything."""
    _need(user_id, SECOND)
    comment = " ".join((comment or "").split())
    if not passed and len(comment) < MIN_COMMENT:
        raise Refused("Say why it fails.")
    with _locked():
        if (change_["request"], change_["cell"]) in tested():
            raise Refused("That change has already been tested.")
        _append(user_id, "SAMPLE TESTED", {"id": change_["request"], "cell": change_["cell"],
                                           "column": change_["column"], "passed": bool(passed), "comment": comment})


# ------------------------------------------------------------------ decide
def decider(kind: str) -> str:
    """Which role decides a request of this kind."""
    return SECOND if kind == "continue" else SUPERVISOR


def decide(user_id: str, request_id: str, accept: bool, comment: str = "", copy: core.Loaded | None = None,
           send_back: bool = False) -> None:
    """Accept or reject; the supervisor may also send a correction back (send_back, with accept False). copy is the approved copy of the request's file, when it is loaded: a correction that no longer fits it
    cannot be accepted."""
    if not users().get(user_id or ""):
        raise Refused("Sign in first.")
    comment = " ".join((comment or "").split())
    with _locked():
        r = next((x for x in requests() if x["id"] == request_id), None)
        if r is None or r["status"] != PENDING:
            raise Refused("That request is not waiting for a decision.")
        if r["made_by"] == user_id:
            raise Refused("Nobody decides their own request.")
        _need(user_id, decider(r["kind"]))
        if send_back and (accept or r["kind"] == "continue"):
            raise Refused("Only a correction can be returned.")
        if not accept and len(comment) < MIN_COMMENT:
            raise Refused("Say why you are returning it." if send_back else "Say why you are rejecting it.")
        if accept and r["kind"] != "continue":
            if copy is None or not same_file(r, copy):
                raise Refused(f"Load {r['file']} before accepting, so the old values can be checked.")
            if r.get("evidence") and evidence_bytes(request_id, r["evidence"]) is None:
                raise Refused("The supporting document is missing or has changed since it was attached. "
                              "Reject it or return it.")
            if apply_changes(copy, r["changes"])[2]:
                raise Refused("The file has moved on since this was proposed. Reject it and ask for a new request.")
        _append(user_id, "ACCEPTED" if accept else "RETURNED" if send_back else "REJECTED", {"id": request_id, "comment": comment})


# ------------------------------------------------------------------ the senior's summary
def age(since: str, now: datetime | None = None) -> str:
    minutes = max(0, int(((now or datetime.now()) - datetime.fromisoformat(since)).total_seconds() // 60))
    days, rest = divmod(minutes, 1440)
    hours, minutes = divmod(rest, 60)
    return f"{days} d {hours} h" if days else f"{hours} h {minutes} min" if hours else f"{minutes} min"


def control_summary(issue_log: pd.DataFrame | None = None, now: datetime | None = None) -> dict:
    """How the control itself is working: what is waiting and for how long, what was turned down, who overrides,
    and which checks keep failing. issue_log adds the files each check has failed on."""
    log = read_log()
    rs = requests(log)
    pending = pd.DataFrame([{"Request": r["id"], "Type": r.get("label") or KINDS[r["kind"]], "Proposed by": who(r["made_by"]),
                             "Waiting for": ROLE_NAMES[decider(r["kind"])], "Waiting": age(r["made_at"], now)}
                            for r in rs if r["status"] == PENDING])
    reasons = [e for e in log if e.get("event") == "REASON LOGGED"]
    people = sorted({r["made_by"] for r in rs} | {e["user"] for e in reasons})
    by_analyst = pd.DataFrame([{
        "Analyst": who(u),
        "Corrections asked": sum(r["made_by"] == u and r["kind"] != "continue" for r in rs),
        "Cells accepted": sum(len(r.get("changes", [])) for r in rs if r["made_by"] == u and r["status"] == APPROVED),
        "Rejected": sum(r["made_by"] == u and r["status"] == REJECTED for r in rs),
        "Returned": sum(r["made_by"] == u and r["status"] == RETURNED for r in rs),
        "High overrides asked": sum(r["made_by"] == u and r["kind"] == "continue" for r in rs),
        "High overrides approved": sum(r["made_by"] == u and r["kind"] == "continue" and r["status"] == APPROVED for r in rs),
        "Reasons logged (medium, low)": sum(e["user"] == u for e in reasons)} for u in people])
    carried: dict = {}
    for rules in [e["data"]["rules"] for e in reasons] + [r["rules"] for r in rs if r["kind"] == "continue" and r["status"] == APPROVED]:
        for k in rules:
            carried[k] = carried.get(k, 0) + 1
    files: dict = {}
    if issue_log is not None and not issue_log.empty:
        for rid, name in zip(issue_log["rule_id"], issue_log["file"]):
            files.setdefault(rid, set()).add(name)
    repeat = pd.DataFrame([{"Control": k, "Times gone past with a reason": carried.get(k, 0), "Files it failed on": len(files.get(k, ()))}
                           for k in sorted(set(carried) | set(files)) if carried.get(k, 0) > 1 or len(files.get(k, ())) > 1],
                          columns=["Control", "Times gone past with a reason", "Files it failed on"])
    tests = [e["data"] for e in log if e.get("event") == "SAMPLE TESTED"]
    counts = {"pending": len(pending), "rejected": sum(r["status"] == REJECTED for r in rs),
              "returned": sum(r["status"] == RETURNED for r in rs), "approved": sum(r["status"] == APPROVED for r in rs),
              "tested": len(tests), "failed": sum(not t["passed"] for t in tests),
              "oldest": age(min(r["made_at"] for r in rs if r["status"] == PENDING), now) if len(pending) else "none"}
    return {"counts": counts, "pending": pending, "by_analyst": by_analyst, "repeat": repeat}


# ------------------------------------------------------------------ what to show
def who(user_id: str) -> str:
    u = users().get(user_id)
    return f"{u['name']} ({user_id})" if u else user_id


def summary(applied: list) -> str:
    """One line saying the data was modified, for the dashboard and the exports."""
    if not applied:
        return ""
    cells = sum(c["column"] != ROW for c in applied)
    rows = len(applied) - cells
    by = ", ".join(sorted({who(c["made_by"]) for c in applied}))
    ok = ", ".join(sorted({who(c["decided_by"]) for c in applied}))
    when = max(c["decided_at"] for c in applied).replace("T", " ")[:16]
    parts = ([f"{cells} cell{'s' if cells != 1 else ''} changed"] if cells else []) + (
        [f"{rows} repeated row{'s' if rows != 1 else ''} removed"] if rows else [])
    return f"Modified data: {' and '.join(parts)}. Proposed by {by}; approved by {ok}; last approval {when}."


def trace() -> pd.DataFrame:
    """The whole record as a table, one line per event and per changed cell. Holds real values."""
    log = read_log()
    made = {r["id"]: r for r in requests(log)}
    out = []
    for e in log:
        d = e.get("data") or {}
        r = made.get(d.get("id"), {})
        base = {"Seq": e.get("seq"), "When": str(e.get("when", "")).replace("T", " "), "Who": who(e.get("user", "")),
                "Role": e.get("role", ""), "Event": e.get("event", "UNREADABLE LINE"), "Request": d.get("id", ""),
                "Type": KINDS.get(r.get("kind"), ""), "File": r.get("file", ""), "Cell": "", "Column name": "",
                "Old value": "", "New value": "", "Reason or comment": d.get("reason", "") or d.get("comment", ""),
                "Supporting document": ""}
        if e.get("event") == "PROPOSED" and d.get("evidence"):
            base["Supporting document"] = f"{d['evidence']['name']} (SHA-256 {d['evidence']['sha256']})"
        if e.get("event") == "SAMPLE TESTED":
            base.update({"Cell": d["cell"], "Column name": d["column"],
                         "Reason or comment": ("Pass. " if d["passed"] else "FAIL. ") + d["comment"]})
        if e.get("event") == "REASON LOGGED":
            base.update({"File": d["file"], "Type": "Reason for medium or low failures"})
        if e.get("event") == "PROPOSED" and d.get("changes"):
            out += [{**base, "Cell": c["cell"], "Column name": c["column"], "Old value": c["before"],
                     "New value": c["after"]} for c in d["changes"]]
        else:
            if e.get("event") in ("PROPOSED", "REASON LOGGED"):
                base["Cell"] = ", ".join(d.get("rules", {}))
            out.append(base)
    return pd.DataFrame(out, columns=["Seq", "When", "Who", "Role", "Event", "Request", "Type", "File", "Cell",
                                      "Column name", "Old value", "New value", "Reason or comment",
                                      "Supporting document"])
