"""Logic behind the THEMIS approval screen (tuning/app.py), kept apart so it is tested
without a browser. The screen only calls the queue and the register, which enforce
every rule (maker-checker, roles, one signature per role, payload hash, stale
version, rollback roles). Nothing here can approve on its own.
"""
from __future__ import annotations

ROLE_NAMES = {"tm_scenario_owner": "TM Scenario Owner", "model_validation": "Independent Model Validation",
              "committee_chair": "Committee chair", "owner": "Owner (incidents)"}


def waiting_for(queue, person: str) -> list[dict]:
    """Pending items where this person holds a required role that has not signed yet,
    and the person has not already signed the item under another role."""
    roles = set(queue.roster.roles_of(person))
    out = []
    for it in queue.list(status="pending"):
        full = queue.get(it["id"])
        signed_roles = {d["role"] for d in full["decisions"]}
        signed_people = {d["decided_by"] for d in full["decisions"]}
        open_roles = [r for r in full["required_roles"] if r in roles and r not in signed_roles]
        if open_roles and person not in signed_people:
            out.append({**full, "open_roles": open_roles})
    return out


def ready_to_apply(queue, register) -> list[dict]:
    """Approved rulebook changes not yet applied, with whether they still match the version in force."""
    cur = register.current_version()
    with register._c() as c:
        done = {r[0] for r in c.execute("SELECT approval_id FROM changes").fetchall()}
    out = []
    for it in queue.list(status="approved", kind="rulebook_change"):
        if it["id"] in done:
            continue
        full = queue.get(it["id"])
        out.append({**full, "current": full["payload"]["base_version"] == cur})
    return out


def summary(item: dict) -> list[tuple[str, str]]:
    p = item["payload"]
    rows = [("Item", item["id"]), ("Kind", item["kind"]), ("Status", item["status"]),
            ("Needs", ", ".join(ROLE_NAMES.get(r, r) for r in item["required_roles"])),
            ("Signed", "; ".join(f"{d['decided_by']} as {ROLE_NAMES.get(d['role'], d['role'])}: {d['decision']}"
                                 for d in item["decisions"]) or "nobody yet")]
    if item["kind"] == "rulebook_change":
        rows += [("Scenario", p["scenario_id"]), ("Change", p["change_type"].replace("_", " ")),
                 ("Drafted on rulebook", f"v{p['base_version']}"), ("Validator verdict", p["verdict"]),
                 ("Material", "yes: " + "; ".join(p["material_reasons"]) if p["material"] else "no")]
    return rows
