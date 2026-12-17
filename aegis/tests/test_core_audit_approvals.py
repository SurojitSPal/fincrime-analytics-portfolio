import json

import pytest

from agentcore.approvals import ApprovalError, ApprovalQueue, Roster
from agentcore.audit import AuditTrail

from .conftest import OWNER, REVIEWER


@pytest.fixture
def q(tmp_path):
    a = AuditTrail(str(tmp_path / "a.jsonl"))
    r = Roster([{"name": OWNER, "roles": ["owner"]}, {"name": REVIEWER, "roles": ["reviewer"]},
                {"name": "Both Roles", "roles": ["owner", "reviewer"]}])
    return ApprovalQueue(str(tmp_path / "q.db"), a, r), a


def test_chain_verifies_and_detects_edit(tmp_path):
    a = AuditTrail(str(tmp_path / "a.jsonl"))
    for i in range(5):
        a.append("x", "e", {"i": i})
    assert a.verify()["ok"]
    lines = open(a.path, encoding="utf-8").read().splitlines()
    rec = json.loads(lines[2]); rec["payload"]["i"] = 99
    lines[2] = json.dumps(rec)
    open(a.path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    assert not a.verify()["ok"]


def test_chain_detects_deleted_line(tmp_path):
    a = AuditTrail(str(tmp_path / "a.jsonl"))
    for i in range(4):
        a.append("x", "e", {"i": i})
    lines = open(a.path, encoding="utf-8").read().splitlines()
    del lines[1]
    open(a.path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    assert not a.verify()["ok"]


def test_big_payload_truncated_but_hashed(tmp_path):
    a = AuditTrail(str(tmp_path / "a.jsonl"), max_payload_chars=100)
    e = a.append("x", "e", {"big": "y" * 1000})
    assert e["payload"]["_truncated"] and a.verify()["ok"]


def test_agent_cannot_approve(q):
    queue, _ = q
    i = queue.submit("classification", "s", "t", {"a": 1}, maker="agent:classification", required_roles=["owner"])
    with pytest.raises(ApprovalError):
        queue.decide(i, "agent:classification", "owner", "approve")


def test_not_on_roster_or_wrong_role(q):
    queue, _ = q
    i = queue.submit("k", "s", "t", {}, maker="agent:x", required_roles=["owner"])
    with pytest.raises(ApprovalError):
        queue.decide(i, "Someone Else", "owner", "approve")
    with pytest.raises(ApprovalError):
        queue.decide(i, REVIEWER, "owner", "approve")


def test_maker_cannot_check_own_work(q):
    queue, _ = q
    i = queue.submit("k", "s", "t", {}, maker=OWNER, required_roles=["owner"])
    with pytest.raises(ApprovalError):
        queue.decide(i, OWNER, "owner", "approve")


def test_two_roles_need_two_people(q):
    queue, _ = q
    i = queue.submit("k", "s", "t", {}, maker="agent:x", required_roles=["owner", "reviewer"])
    assert queue.decide(i, "Both Roles", "owner", "approve")["status"] == "pending"
    with pytest.raises(ApprovalError):
        queue.decide(i, "Both Roles", "reviewer", "approve")
    assert queue.decide(i, REVIEWER, "reviewer", "approve")["status"] == "approved"


def test_changed_payload_refused(q):
    queue, _ = q
    i = queue.submit("k", "s", "t", {"tier": "high_risk"}, maker="agent:x", required_roles=["owner"])
    queue.tamper_for_test(i, {"tier": "minimal"})
    with pytest.raises(ApprovalError):
        queue.decide(i, OWNER, "owner", "approve")


def test_reject_closes_and_refusals_are_audited(q):
    queue, audit = q
    i = queue.submit("k", "s", "t", {}, maker="agent:x", required_roles=["owner", "reviewer"])
    assert queue.decide(i, OWNER, "owner", "reject", "not convinced")["status"] == "rejected"
    with pytest.raises(ApprovalError):
        queue.decide(i, REVIEWER, "reviewer", "approve")
    events = [e["event"] for e in audit.entries()]
    assert "approval_refused" in events and audit.verify()["ok"]


def test_newer_run_supersedes_unsigned_older_proposal(q):
    queue, audit = q
    old = queue.submit("baseline", "argus", "Baseline", {"n": 1}, maker="agent:change", required_roles=["owner"], run_id="R1")
    signed = queue.submit("register_entry", "argus", "Reg", {"n": 1}, maker="agent:inventory",
                          required_roles=["owner", "reviewer"], run_id="R1")
    queue.decide(signed, OWNER, "owner", "approve")
    other = queue.submit("incident", "argus", "Inc", {"n": 1}, maker="agent:monitoring", required_roles=["owner"], run_id="R1")
    new = queue.submit("baseline", "argus", "Baseline", {"n": 2}, maker="agent:change", required_roles=["owner"],
                       run_id="R2", supersede=True)
    queue.submit("register_entry", "argus", "Reg", {"n": 2}, maker="agent:inventory",
                 required_roles=["owner", "reviewer"], run_id="R2", supersede=True)
    queue.submit("incident", "argus", "Inc", {"n": 2}, maker="agent:inventory", required_roles=["owner"],
                 run_id="R2", supersede=True)
    assert queue.get(old)["status"] == "superseded" and queue.get(new)["status"] == "pending"
    assert queue.get(signed)["status"] == "pending"      # a person already signed it: never touched
    assert queue.get(other)["status"] == "pending"       # different maker: not replaced
    assert not queue.get(old)["decisions"]               # superseding is not a decision
    with pytest.raises(ApprovalError):
        queue.decide(old, OWNER, "owner", "approve")
    assert "approval_superseded" in open(audit.path, encoding="utf-8").read()
    assert audit.verify()["ok"]


def test_stale_incident_closed_when_new_run_finds_nothing(tmp_path):
    from agentcore.supervisor import Supervisor  # noqa: F401  (supervisor wiring is covered by the full-run test)
    a = AuditTrail(str(tmp_path / "a.jsonl"))
    queue = ApprovalQueue(str(tmp_path / "q.db"), a, Roster([{"name": OWNER, "roles": ["owner"]}]))
    inc = queue.submit("incident", "argus", "Inventory findings", {"n": 1}, maker="agent:inventory",
                       required_roles=["owner"], run_id="R1")
    reg = queue.submit("register_entry", "argus", "Reg", {"n": 2}, maker="agent:inventory", required_roles=["owner"],
                       run_id="R2", supersede=True)
    queue.supersede_older(reg, "incident", "argus", "agent:inventory", "R2")
    assert queue.get(inc)["status"] == "superseded"
