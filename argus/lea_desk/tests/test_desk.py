"""LEA requests desk: the mail reader, conflict checks, maker-checker, audit chain, reply draft, app tabs and the installer."""
import json
import re
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import mailreader as P
import mails
import store as S

HERE = Path(__file__).resolve().parents[1]


def _truth():
    return {t["mail_id"]: t for t in json.loads((S.DATA / "truth.json").read_text(encoding="utf-8"))}


def _by(pred):
    return next(x for x in S.queue() if pred(x))


# ------------------------------------------------------------------ reader
def test_reader_matches_every_fictional_mail(desk):
    truth = _truth()
    for f in sorted(S.INBOX.glob("*.eml")):
        p = P.parse(f)
        t = truth[p.mail_id]
        assert {r.account for r in p.rows} == {r["account"] for r in t["rows"]}, p.mail_id
        if t["kind"] in ("request", "spoof"):
            assert {(r.account, r.action) for r in p.rows} == {(r["account"], r["action"]) for r in t["rows"]}, p.mail_id
            for r, e in zip(sorted(p.rows, key=lambda r: r.account), sorted(t["rows"], key=lambda r: r["account"])):
                if e["action"] in ("LIEN_MARK", "LIEN_REMOVE") and e["amount"]:
                    assert r.amount == e["amount"], p.mail_id
        assert p.ack == t["case"].get("ack", p.ack) and p.fir == t["case"].get("fir", p.fir), p.mail_id


@pytest.mark.parametrize("text,want", [
    ("Kindly lift the debit freeze on the account", ["UNFREEZE"]),
    ("Please de-freeze the account", ["UNFREEZE"]),
    ("remove the debit freeze earlier requested and permit debits", ["UNFREEZE"]),
    ("Sub: Unmarking of lien", ["LIEN_REMOVE"]),
    ("release the lien for the amount", ["LIEN_REMOVE"]),
    ("mark lien for Rs 5,000", ["LIEN_MARK"]),
    ("Sub: Lien marking request", ["LIEN_MARK"]),
    ("stop all debit transactions in the account", ["FREEZE"]),
    ("freeze account A and mark lien on account B", ["FREEZE", "LIEN_MARK"]),
    ("The account was frozen wrongly", []),
])
def test_request_words(text, want):
    assert P.types_in(text) == want


def test_confidence_flags(desk):
    ms = S.mails()
    kinds = {t["mail_id"]: t["kind"] for t in _truth().values()}
    spoof = next(m for i, m in ms.items() if kinds[i] == "spoof")
    assert spoof["confidence"] == "Low" and not spoof["domain_known"]
    assert any("not on the known LEA list" in r for r in spoof["reasons"])
    amb = next(m for i, m in ms.items() if kinds[i] == "ambiguous")
    assert amb["kind"] == "unclear" and amb["confidence"] == "Low"
    assert all(m["kind"] == "info" for i, m in ms.items() if kinds[i] == "info")
    assert any(m["confidence"] == "Low" and "Lien amount not stated" in m["reasons"] for m in ms.values())
    assert any(not r["ours"] for m in ms.values() for r in m["rows"])
    assert sum(1 for m in ms.values() if m["confidence"] == "High") >= 25


def test_every_sender_is_fictional(desk):
    for f in S.INBOX.glob("*.eml"):
        p = P.parse(f)
        assert p.sender_addr.endswith(".example"), p.sender_addr
        assert all(r.account.startswith("9999") or not r.ours for r in p.rows)
        assert "IOB" not in p.body and "Indian Overseas" not in p.body


# ------------------------------------------------------------------ seeded history and conflict checks
def test_seeded_history_and_conflicts(desk):
    q = S.queue()
    assert sum(1 for x in q if x["status"] == S.DONE) >= 15
    texts = {x["id"]: " | ".join(t for _, t in S.checks(x, q)) for x in q if x["status"] != S.DONE}
    allt = " || ".join(texts.values())
    assert "also frozen under" in allt                       # unfreeze while another case still holds a freeze
    assert "more than the lien on record" in allt            # release of more than the lien
    assert "No active debit freeze on record" in allt        # unfreeze of an account never frozen
    assert "Repeat of" in allt                               # reminder mail
    assert "Not a Demo Bank account" in allt
    assert "Partial release" in allt
    clean_unfreeze = [x for x in q if x["action"] == "UNFREEZE" and x["status"] != S.DONE and
                      not any(l == "conflict" for l, _ in S.checks(x, q))]
    assert clean_unfreeze, "the court-ordered unfreeze should pass every check"


def test_repeat_flag_points_at_the_first_mail(desk):
    q = S.queue()
    rep = [x for x in q if any(t.startswith("Repeat of") for _, t in S.checks(x, q))]
    assert len(rep) == 1
    first_id = re.search(r"Repeat of (\S+)", next(t for _, t in S.checks(rep[0], q) if t.startswith("Repeat"))).group(1)
    first = next(x for x in q if x["id"] == first_id)
    assert first["received"] < rep[0]["received"]


# ------------------------------------------------------------------ maker-checker
def test_maker_checker_rules(desk):
    now = desk
    it = _by(lambda x: x["action"] == "FREEZE" and x["status"] == S.NEW and x["ours"] and
             not any(l == "conflict" for l, _ in S.checks(x, S.queue())))
    with pytest.raises(S.DeskError):
        S.approve(it["id"], "Checker B", now=now)            # nothing proposed yet
    S.propose(it["id"], "Maker A", "checked", now=now)
    with pytest.raises(S.DeskError, match="different person"):
        S.approve(it["id"], "maker a", now=now)
    S.approve(it["id"], "Checker B", "ok", now=now + timedelta(minutes=5))
    done = _by(lambda x: x["id"] == it["id"])
    assert done["status"] == S.DONE and done["checker"] == "Checker B"
    assert S.positions(S.queue())[it["account"]]["freezes"]
    with pytest.raises(S.DeskError):
        S.propose(it["id"], "Maker A", now=now)              # done stays done


def test_conflict_needs_reviewed_tick(desk):
    now = desk
    it = _by(lambda x: x["action"] == "UNFREEZE" and any("also frozen under" in t for _, t in S.checks(x, S.queue())))
    S.propose(it["id"], "Maker A", now=now)
    with pytest.raises(S.DeskError, match="open conflict"):
        S.approve(it["id"], "Checker B", "fine", reviewed=False, now=now)
    S.approve(it["id"], "Checker B", "Release asked by the LEA that froze it; other case still holds", reviewed=True, now=now)
    pos = S.positions(S.queue())[it["account"]]
    assert len(pos["freezes"]) == 1                          # the other case's freeze stays
    draft = S.reply_draft(it["mail_id"], "Checker B")
    assert "continues under debit freeze" in draft and "Not sent" in draft
    assert any(r["event"] == "Approved" and "[conflict reviewed]" in r["remark"] for r in S.audit_rows())


def test_partial_lien_release(desk):
    now = desk
    it = _by(lambda x: x["action"] == "LIEN_REMOVE" and any("Partial release" in t for _, t in S.checks(x, S.queue())))
    before = sum(ln["amount"] for ln in S.positions(S.queue())[it["account"]]["liens"])
    S.propose(it["id"], "Maker A", now=now)
    S.approve(it["id"], "Checker B", now=now)
    after = sum(ln["amount"] for ln in S.positions(S.queue())[it["account"]]["liens"])
    assert before - after == it["amount"] and after > 0


def test_clarify_return_reopen(desk):
    now = desk
    it = _by(lambda x: x["action"] is None)
    with pytest.raises(S.DeskError, match="Set the action"):
        S.propose(it["id"], "Maker A", now=now)
    with pytest.raises(S.DeskError, match="clarify"):
        S.clarify(it["id"], "Maker A", "Maker", "", now=now)
    S.clarify(it["id"], "Maker A", "Maker", "Which action: freeze or lien?", now=now)
    assert _by(lambda x: x["id"] == it["id"])["status"] == S.REJ
    S.reopen(it["id"], "Maker A", "LEA replied: freeze", now=now)
    other = _by(lambda x: x["action"] == "LIEN_MARK" and x["status"] == S.NEW and x.get("amount"))
    S.propose(other["id"], "Maker A", now=now)
    with pytest.raises(S.DeskError, match="fix"):
        S.send_back(other["id"], "Checker B", "", now=now)
    S.send_back(other["id"], "Checker B", "Amount differs from the table", now=now)
    assert _by(lambda x: x["id"] == other["id"])["stage"] == S.RETURNED


def test_hand_correction(desk):
    now = desk
    ms = S.mails()
    mid = next(i for i, m in ms.items() if m["kind"] == "unclear")
    acc = ms[mid]["rows"][0]["account"]
    items = S.correct(mid, "Maker A", {"lea": ms[mid]["lea"], "ack": ms[mid]["ack"], "fir": "", "legal": "u/s 106 BNSS",
                                       "deadline": None}, [dict(account=acc, action="FREEZE", amount=None)], now=now)
    assert len(items) == 1 and items[0]["action"] == "FREEZE"
    assert S.mails()[mid]["original"]["kind"] == "unclear"
    S.propose(items[0]["id"], "Maker A", now=now)
    with pytest.raises(S.DeskError, match="closed"):
        S.correct(mid, "Maker A", {}, [dict(account=acc, action="LIEN_MARK", amount=100)], now=now)


# ------------------------------------------------------------------ SLA, notifications, audit
def test_sla_colours(desk):
    sla = dict(S.DEFAULT_SLA)
    it = dict(status=S.NEW, action="FREEZE", received="2026-12-26T09:00:00", deadline=None)
    assert S.ageing(it, datetime(2026, 12, 26, 10, 0), sla)[0] == "on time"
    assert S.ageing(it, datetime(2026, 12, 27, 2, 0), sla)[0] == "due soon"      # 7 h of 24 left
    assert S.ageing(it, datetime(2026, 12, 27, 10, 0), sla)[0] == "overdue"
    it2 = dict(it, deadline="2026-12-26T13:00:00")
    assert S.deadline(it2, sla)[1] == "mail"
    assert S.ageing(dict(it, status=S.DONE), datetime(2027, 1, 5), sla)[0] == "done"


def test_new_mail_notice(desk):
    now = desk
    S.mark_seen(now)
    assert S.new_since_seen() == []
    ids = mails.add_new(2, now=now + timedelta(minutes=10))
    got = S.sync(now + timedelta(minutes=10))
    assert got == ids
    assert {d["mail_id"] for d in S.new_since_seen()} == set(ids)
    assert any(r["event"] == "Mails read" for r in S.audit_rows())


def test_audit_chain_catches_a_changed_line(desk):
    assert S.verify_audit() == (True, None)
    f = S.STATE / "audit_log.csv"
    lines = f.read_text(encoding="utf-8").splitlines()
    assert "Seed checker" in lines[2]                       # entry 2 (line 0 is the header)
    lines[2] = lines[2].replace("Seed checker", "Someone else")
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok, bad = S.verify_audit()
    assert not ok and bad == 2


# ------------------------------------------------------------------ the app and the links
def test_app_runs_every_tab(desk, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.chdir(HERE)
    at = AppTest.from_file(str(HERE / "lea_app.py"), default_timeout=120).run()
    assert not at.exception
    tabs = at.radio(key="tab").options
    assert len(tabs) == 7
    for t in tabs:
        at.radio(key="tab").set_value(t).run()
        assert not at.exception, t
    assert any("FICTIONAL" in m.value for m in at.markdown)


def test_app_maker_checker_clicks(desk, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.chdir(HERE)
    target = _by(lambda x: x["action"] == "LIEN_MARK" and x["status"] == S.NEW and x["ours"] and x.get("amount")
                 and not any(l == "conflict" for l, _ in S.checks(x, S.queue())))
    at = AppTest.from_file(str(HERE / "lea_app.py"), default_timeout=120).run()
    at.radio(key="tab").set_value("📋 Action queue").run()
    at.selectbox(key="work_pick").set_value(target["id"]).run()
    at.button(key="b_prop").click().run()
    assert not at.exception
    assert _by(lambda x: x["id"] == target["id"])["stage"] == S.AWAIT
    at.text_input(key="user").set_value("Checker B").run()
    at.radio(key="role").set_value("Checker").run()
    at.selectbox(key="work_pick").set_value(target["id"]).run()
    at.button(key="b_appr").click().run()
    assert not at.exception
    assert _by(lambda x: x["id"] == target["id"])["status"] == S.DONE


def _load(name, path):
    import importlib.util
    import sys
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _without_block(code, name):
    """The add-on strip without one add-on's button block, whatever the button is labelled today."""
    start = code.find(f"\n    if {name}.installed():\n")
    if start < 0:
        return code
    end = code.find("\n    if ", start + 1)
    return (code[:start] + (code[end:] if end >= 0 else "")).rstrip() + "\n"


def _unlink_copy(mod, fake):
    """Take the installer's own additions back out of a copied dashboard (no-op on one that was never linked)."""
    strip, bat = fake / "dashboard" / "addon_strip.py", fake / "dashboard" / "ARGUS_Dashboard.bat"
    if strip.exists():
        s = strip.read_text(encoding="utf-8")
        s = s.replace(mod.STRIP_IMPORT_AFTER + mod.STRIP_IMPORT, mod.STRIP_IMPORT_AFTER).replace(mod.STRIP_ENTRY_NEW, mod.STRIP_ENTRY_OLD)
        strip.write_text(_without_block(s, "LEA"), encoding="utf-8")
    b = bat.read_bytes().decode("utf-8")
    nl = "\r\n" if "\r\n" in b else "\n"
    bat.write_bytes(b.replace(mod.BAT_BLOCK.replace("\n", nl), "").encode("utf-8"))
    ad = fake / "command_center" / "addons.py"
    ad.write_text(ad.read_text(encoding="utf-8").replace(mod.ADDON_LINE, ""), encoding="utf-8")
    (fake / "dashboard" / "lea_desk_link.py").unlink(missing_ok=True)


def _unlink_hub(argus, fake):
    """Take the ARGUS Hub's additions out of a copied dashboard: the desk's installer expects a dashboard without them."""
    path = argus / "hub" / "install" / "link_dashboard.py"
    strip, ad = fake / "dashboard" / "addon_strip.py", fake / "command_center" / "addons.py"
    if not path.exists() or not strip.exists():
        return
    hub = _load("lea_test_hub_installer", path)
    s = strip.read_text(encoding="utf-8")
    s = s.replace(hub.STRIP_IMPORT_AFTER + hub.STRIP_IMPORT, hub.STRIP_IMPORT_AFTER).replace(hub.STRIP_ENTRY_NEW, hub.STRIP_ENTRY_OLD)
    strip.write_text(_without_block(s, "HUB"), encoding="utf-8")
    ad.write_text(ad.read_text(encoding="utf-8").replace(hub.ADDON_LINE, ""), encoding="utf-8")
    (fake / "dashboard" / "hub_link.py").unlink(missing_ok=True)


def test_link_installer(tmp_path):
    argus = HERE.parent
    if not (argus / "dashboard" / "app.py").exists() or not (argus / "command_center" / "addons.py").exists():
        pytest.skip("dashboard or Command Center not beside lea_desk")
    mod = _load("lea_link_dashboard", HERE / "install" / "link_dashboard.py")
    fake = tmp_path / "argus"
    shutil.copytree(argus / "dashboard", fake / "dashboard", ignore=shutil.ignore_patterns("__pycache__", "tests"))
    (fake / "command_center").mkdir(parents=True)
    (fake / "lea_desk").mkdir()
    (fake / "lea_desk" / "lea_app.py").write_text("# stand-in\n", encoding="utf-8")
    shutil.copy2(argus / "command_center" / "addons.py", fake / "command_center" / "addons.py")
    names = [("dashboard", "app.py"), ("dashboard", "addon_strip.py"), ("dashboard", "ARGUS_Dashboard.bat"),
             ("command_center", "addons.py")]
    orig = {(s_, n): (fake / s_ / n).read_bytes() for s_, n in names if (fake / s_ / n).exists()}
    mod.BACKUP = tmp_path / "backup"
    _unlink_hub(argus, fake)             # the Hub links in after the desk, so its additions come out first
    _unlink_copy(mod, fake)              # after install the real dashboard is already linked: test on an unlinked copy
    orig = {(s_, n): (fake / s_ / n).read_bytes() for s_, n in names if (fake / s_ / n).exists()}
    assert mod.link(fake).startswith("Linked")
    strip = fake / "dashboard" / "addon_strip.py"
    code = (strip if strip.exists() else fake / "dashboard" / "app.py").read_text(encoding="utf-8")
    assert "lea_desk_link" in code
    compile(code, "patched.py", "exec")
    assert "8774" in (fake / "dashboard" / "ARGUS_Dashboard.bat").read_text(encoding="utf-8")
    ad = _load("lea_test_addons", fake / "command_center" / "addons.py")
    ports = [a.port for a in ad.ADDONS] + [ad.CC_PORT]
    assert 8774 in ports and len(ports) == len(set(ports))
    assert (fake / "dashboard" / "lea_desk_link.py").exists()
    if strip.exists():                                     # the strip imports and lists the desk
        import sys
        sys.path.insert(0, str(fake / "dashboard"))
        try:
            st_mod = _load("lea_test_strip", strip)
            assert "LEA requests desk" in st_mod.entries()
        finally:
            sys.path.remove(str(fake / "dashboard"))
            for m in ("lea_desk_link", "command_center_link", "lab_link", "powerbi_link", "screening_link", "tm_alerts_link"):
                sys.modules.pop(m, None)
    assert mod.link(fake).startswith("Already linked")
    assert mod.undo(fake).startswith("Undone")
    for (s_, n), b in orig.items():
        assert (fake / s_ / n).read_bytes() == b, n
    assert not (fake / "dashboard" / "lea_desk_link.py").exists()


def test_tour_steps_point_at_real_parts():
    import tour
    src = (HERE / "lea_app.py").read_text(encoding="utf-8")
    for tab, steps in tour.STEPS.items():
        assert tab in src
        for sel, _, _ in steps:
            if sel:
                key = sel.replace(".st-key-", "")
                assert f'key="{key}"' in src, key
