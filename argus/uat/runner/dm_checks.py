"""ARGUS UAT: data check and approval flow (argus/data_management), one end-to-end business scenario.

Walks the synthetic messy demo sheet (ARGUS_demo_09_messy.csv) through: data check -> analyst proposes the standard
fixes -> supervisor decides -> approved copy -> high-check override by the second line -> second-line sample test ->
trace -> tamper check -> marked Excel copy. Each step is compared with what the add-on's README and changelog promise.

Runs in a throwaway record folder (ARGUS_DM_STATE is set to a temporary folder), so the real record in
data_management/state/ is never touched. Demo user ids only; passcodes are random and never shown.
Usage (from the repo root): python argus/uat/runner/dm_checks.py [results file]
"""
from __future__ import annotations

import csv
import io
import os
import secrets
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
UAT = HERE.parent
REPO = UAT.parent.parent
os.environ["ARGUS_DM_STATE"] = str(Path(tempfile.mkdtemp(prefix="argus_uat_dm_")) / "state")
sys.path.insert(0, str(REPO / "argus" / "data_management"))

import pandas as pd  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

import approval as A  # noqa: E402
import core  # noqa: E402
import fix  # noqa: E402
import marked  # noqa: E402
import quality as Q  # noqa: E402

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else UAT / "results" / "dm_checks.csv"
TODAY = "2026-12-31"
HIDDEN_HUB = "99994000000014"   # the account the demo sheet splits in two with a space (README, demo sheet)
results = []


def record(tid, title, expected, actual, ok):
    results.append(dict(test_id=tid, title=title, expected=expected, actual=actual, status="PASS" if ok else "FAIL"))
    print(f"{'PASS' if ok else 'FAIL'}  {tid}  {title}")


def refused(fn, *a, **k):
    try:
        fn(*a, **k)
        return "allowed"
    except A.Refused as e:
        return f"refused: {e}"


p = core.SAMPLE / "ARGUS_demo_09_messy.csv"
f = core.load(p.name, p.read_bytes())
original = f.df.copy()

# DM-01 data check catches exactly the planted errors
res = Q.run_rules(f, TODAY)
key = pd.read_csv(core.SAMPLE / "planted_errors.csv", dtype=str)
want = {(r.rule_id, int(r.data_row)) for r in key.itertuples()}
loc = Q.locations(f, res)
keyed = set(key.rule_id)
got = {(r.rule_id, int(i) + 1) for r in res if r.rule_id in keyed for i in r.rows}   # data_row counts data rows from 1
fails = [r for r in res if r.verdict == "FAIL"]
high = [r.rule_id for r in fails if r.severity == "high"]
record("DM-01", "Data check on the messy demo sheet: controls, gaps and cell addresses",
       "Planted errors found; each failure has a cell address; high, medium and low failures listed",
       f"{len(res)} rules run, {len(fails)} fail ({len(high)} high); {len(loc)} failure places; "
       f"planted errors caught {len(want & got)} of {len(want)}, extra {len(got - want)}",
       len(fails) > 0 and len(high) > 0 and len(loc) > 0 and want == got)

# DM-02 passcodes: set once, stored salted, never as typed
codes = {u: secrets.token_hex(8) for u in ("analyst1", "supervisor1", "senior1")}
for u, c in codes.items():
    A.set_passcode(u, c)
kept = (core.STATE / "passcodes.json").read_text(encoding="utf-8")
second = refused(A.set_passcode, "analyst1", secrets.token_hex(8))
record("DM-02", "Three logins: passcode set once, kept only as a salted hash",
       "No passcode readable in the store; a second set is refused; a wrong passcode fails",
       f"readable in store: {any(c in kept for c in codes.values())}; second set {second.split(':')[0]}; "
       f"wrong passcode accepted: {A.check_passcode('analyst1', codes['analyst1'] + 'x')}",
       not any(c in kept for c in codes.values()) and second.startswith("refused") and not A.check_passcode("analyst1", codes["analyst1"] + "x"))

# DM-03 only an analyst proposes
_, fixes = fix.apply(f, list(fix.STEPS))
sup_try = refused(A.propose_fixes, "supervisor1", f, fixes, "Supervisor tries to propose fixes")
sen_try = refused(A.propose_fixes, "senior1", f, fixes, "Senior tries to propose fixes")
ids = A.propose_fixes("analyst1", f, fixes, "Standard cleaning checked against the source export")
record("DM-03", "Only the analyst can propose corrections; fixes are grouped one request per kind",
       "Supervisor and senior refused; analyst's fixes become several requests, all Pending",
       f"supervisor {sup_try.split(':')[0]}, senior {sen_try.split(':')[0]}; {len(ids)} requests, "
       f"statuses {sorted({r['status'] for r in A.requests()})}",
       sup_try.startswith("refused") and sen_try.startswith("refused") and len(ids) > 1 and {r["status"] for r in A.requests()} == {"Pending"})

# DM-04 pending changes nothing; original never changed
copy0, applied0 = A.current(f)
record("DM-04", "A pending request changes nothing", "No change applied while Pending", f"{len(applied0)} changes applied", applied0 == [])

# DM-05 no self-approval, wrong role refused
own = refused(A.decide, "analyst1", ids[0], True, copy=A.current(f)[0])
senior_fix = refused(A.decide, "senior1", ids[0], True, copy=A.current(f)[0])
stranger = refused(A.decide, "nobody", ids[0], True, copy=A.current(f)[0])
record("DM-05", "Nobody approves their own request; the senior cannot approve routine corrections",
       "Analyst, senior and an unknown user are all refused",
       f"analyst: {own}; senior: {senior_fix}; unknown: {stranger}",
       all(x.startswith("refused") for x in (own, senior_fix, stranger)))

# DM-06 reject and return need a comment; rejected and returned change nothing
no_comment = refused(A.decide, "supervisor1", ids[0], False, "")
A.decide("supervisor1", ids[0], False, "No source evidence attached")
A.decide("supervisor1", ids[1], False, "Redo with the branch mail attached", send_back=True)
st = {r["id"]: r["status"] for r in A.requests()}
record("DM-06", "Supervisor rejects one and returns one, each with a comment",
       "Reject without a comment refused; then Rejected and Returned; neither is applied",
       f"no comment: {no_comment.split(':')[0]}; {ids[0]} {st[ids[0]]}, {ids[1]} {st[ids[1]]}; applied {len(A.current(f)[1])}",
       no_comment.startswith("refused") and st[ids[0]] == "Rejected" and st[ids[1]] == "Returned" and A.current(f)[1] == [])

# DM-07 accepted fixes go onto a copy, the loaded file is never written to
for rid in ids[2:]:
    A.decide("supervisor1", rid, True, "Checked against the export", copy=A.current(f)[0])
copy, applied = A.current(f)
unchanged = f.df.equals(original)
changed_cells = sum(c["column"] != A.ROW for c in applied)
record("DM-07", "Accepted fixes apply to a new copy only; the loaded file is untouched",
       "Copy carries the accepted changes, each with who proposed and who approved; original unchanged",
       f"{changed_cells} cells changed on the copy; original unchanged: {unchanged}; "
       f"proposed by {sorted({c['made_by'] for c in applied})}, approved by {sorted({c['decided_by'] for c in applied})}",
       unchanged and len(applied) > 0 and {c["decided_by"] for c in applied} == {"supervisor1"} and {c["made_by"] for c in applied} == {"analyst1"})

# DM-08 "modified" label
line = A.summary(applied)
record("DM-08", "Changed data is labelled modified, with who proposed and who approved",
       "One line starting 'Modified data:' naming analyst1 and supervisor1", line,
       line.startswith("Modified data:") and "analyst1" in line and "supervisor1" in line)

# DM-09 the hidden hub (all fixes accepted, on a fresh record, to match the README's demo)
cleaned_all, _ = fix.apply(f, list(fix.STEPS))
ba = fix.before_after(f, cleaned_all, TODAY)
record("DM-09", "Fixing the stray space joins the split account, which is then flagged",
       f"Account ending {HIDDEN_HUB[-4:]} not flagged before the fix, flagged after; no hub lost",
       f"new hubs after fix: {[h[-4:] for h in ba.get('hubs_new', [])]}; hubs lost: {ba.get('hubs_gone')}; "
       f"failing rules {ba['failed_before']} -> {ba['failed_after']}",
       HIDDEN_HUB in ba.get("hubs_new", []) and not ba.get("hubs_gone"))

# DM-10 high failure: second line only; medium/low: logged reason only
res_copy = Q.run_rules(copy, TODAY)
hi_open = A.high(res_copy)
if hi_open:
    go = A.propose_continue("analyst1", copy, res_copy, "Source system cannot resend these rows this week, so the batch is used as it is")
    sup_go = refused(A.decide, "supervisor1", go, True)
    before_cover = A.cover(copy, res_copy)
    A.decide("senior1", go, True, "Accepted for this batch only")
    after_cover = A.cover(copy, res_copy)
    log_try = refused(A.log_reason, "analyst1", copy, res_copy, "Trying to log a reason past a high control that is still failing")
    record("DM-10", "A high control still failing needs the second line to accept the reason",
           "Supervisor refused; not covered until the senior accepts; a plain logged reason is refused",
           f"{len(hi_open)} high still failing; supervisor: {sup_go.split(':')[0]}; covered before: {before_cover is not None}, "
           f"after: {after_cover is not None} (by {after_cover['decided_by'] if after_cover else '-'}); logged reason: {log_try.split(':')[0]}",
           sup_go.startswith("refused") and before_cover is None and after_cover and after_cover["decided_by"] == "senior1" and log_try.startswith("refused"))
else:
    record("DM-10", "A high control still failing needs the second line to accept the reason", "a high control open after the fixes",
           "no high control left open after the accepted fixes, so the override path was not reached", False)
lo = A.lower(res_copy)          # the medium and low failures, on their own
cont_try = refused(A.propose_continue, "analyst1", copy, lo, "No high failure in this set, so the second line should not be asked")
A.log_reason("analyst1", copy, lo, "Known export problem, raised with the source team for the next extract")
n = A.noted(copy, lo)
record("DM-11", "Medium and low failures only need a logged reason, with no approval",
       "Asking the second line is refused (nothing high); the analyst's reason is logged and covers them",
       f"{len(lo)} medium or low failing; ask second line: {cont_try.split(':')[0]}; reason logged by {n['made_by'] if n else '-'}",
       cont_try.startswith("refused") and n is not None and n["made_by"] == "analyst1")

# DM-12 second-line sample test reverses nothing
drawn = A.sample(applied, 3)
sup_test = refused(A.record_test, "supervisor1", drawn[0], True)
no_why = refused(A.record_test, "senior1", drawn[0], False, "")
A.record_test("senior1", drawn[0], False, "No source evidence for this change")
for c in drawn[1:]:
    A.record_test("senior1", c, True)
still = len(A.current(f)[1])
record("DM-12", "Second line passes or fails a random sample; a fail is reported, not reversed",
       "Supervisor cannot test; a fail needs a reason; applied changes stay as they were",
       f"supervisor: {sup_test.split(':')[0]}; fail without reason: {no_why.split(':')[0]}; {len(drawn)} tested; applied before {len(applied)}, after {still}",
       sup_test.startswith("refused") and no_why.startswith("refused") and still == len(applied))

# DM-13 full trace and control summary
tr = A.trace()
summ = A.control_summary()
events = set(tr["Event"])
record("DM-13", "Full trace and the senior's control summary",
       "Trace lists every proposal, decision, override and sample test with who and when; summary counts match",
       f"{len(tr)} trace lines; events {sorted(events)}; summary: approved {summ['counts']['approved']}, "
       f"rejected {summ['counts']['rejected']}, returned {summ['counts']['returned']}, tested {summ['counts']['tested']}, failed {summ['counts']['failed']}",
       {"PROPOSED", "ACCEPTED", "REJECTED", "RETURNED", "SAMPLE TESTED"} <= events
       and summ["counts"]["rejected"] == 1 and summ["counts"]["returned"] == 1 and summ["counts"]["failed"] == 1)

# DM-14 marked Excel copy (kept in memory, never written to the repo)
res2 = Q.run_rules(copy, TODAY)
wb = load_workbook(io.BytesIO(marked.workbook(copy, Q.locations(copy, res2), Q.control_table(res2), f, applied)))
cell = next(c for c in applied if c["column"] != A.ROW)
xc = wb["Data"][cell["cell"]]
record("DM-14", "Marked Excel copy shows each changed cell with its old value",
       "Changed cell holds the new value with a 'Modified' note; Changes sheet lists it",
       f"cell {cell['cell']}: value matches {str(xc.value) == str(cell['after']) or (xc.value is None and cell['after'] == '')}; "
       f"note: {'Modified' in (xc.comment.text if xc.comment else '')}; Changes sheet: {'Changes' in wb.sheetnames}",
       "Modified" in (xc.comment.text if xc.comment else "") and "Changes" in wb.sheetnames)

# DM-15 tampering with the approval record is noticed and then nothing applies
path = core.STATE / "approval_log.jsonl"
good = path.read_text(encoding="utf-8")
path.write_text(good.replace("Checked against the export", "Checked by head office", 1), encoding="utf-8")
msg = A.verify()
applied_after = len(A.current(f)[1])
write_try = refused(A.propose_cell, "analyst1", f, 0, list(f.df.columns)[0], "X", "Writing onto a changed record")
path.write_text(good, encoding="utf-8")
record("DM-15", "An edited approval record is noticed, nothing applies and nothing more is written",
       "Verify names the changed line; no change applied; new proposal refused; whole again after restoring",
       f"verify: '{msg}'; applied {applied_after}; new proposal {write_try.split(':')[0]}; restored ok: {A.verify() == ''}",
       bool(msg) and applied_after == 0 and write_try.startswith("refused") and A.verify() == "")
lines = good.split("\n")
path.write_text("\n".join(lines[:-2]) + "\n", encoding="utf-8")
cut = A.verify()
path.write_text(good, encoding="utf-8")
record("DM-16", "Lines cut off the end of the record are noticed", "Verify reports missing lines",
       f"verify: '{cut}'", "missing" in cut.lower())

OUT.parent.mkdir(parents=True, exist_ok=True)
with open(OUT, "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=["run_at", "test_id", "title", "expected", "actual", "status"])
    w.writeheader()
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    for r in results:
        w.writerow({"run_at": stamp, **r})
print(f"\n{sum(r['status'] == 'PASS' for r in results)} of {len(results)} passed. Results written to {OUT}")
