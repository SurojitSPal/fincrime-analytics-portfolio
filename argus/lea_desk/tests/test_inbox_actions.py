"""Acting from the "Inbox, as read" table: one select per row, same maker-checker steps as the full form. Fictional mails only."""
from datetime import timedelta
from pathlib import Path

import mailreader as P
import store as S

HERE = Path(__file__).resolve().parents[1]


def _by(pred):
    return next(x for x in S.queue() if pred(x))


def _row(it, choice, remark="", reviewed=False):
    return dict(key=it["id"], item_id=it["id"], mail_id=it["mail_id"], choice=choice, remark=remark, reviewed=reviewed)


def _clean(x):
    return not any(l_ == "conflict" for l_, _ in S.checks(x, S.queue()))


def test_maker_then_checker_from_the_inbox(desk):
    now = desk
    it = _by(lambda x: x["action"] == "FREEZE" and x["status"] == S.NEW and x["ours"] and _clean(x))
    out = S.inbox_apply([_row(it, "Debit freeze")], "Maker A", "Maker", now)
    assert out[it["id"]][0] and _by(lambda x: x["id"] == it["id"])["stage"] == S.AWAIT
    out = S.inbox_apply([_row(it, "Debit freeze")], "Maker A", "Checker", now)          # same person cannot approve
    assert not out[it["id"]][0] and "different person" in out[it["id"]][1]
    out = S.inbox_apply([_row(it, "Debit freeze")], "Checker B", "Checker", now + timedelta(minutes=5))
    assert out[it["id"]][0]
    done = _by(lambda x: x["id"] == it["id"])
    assert done["status"] == S.DONE and done["maker"] == "Maker A" and done["checker"] == "Checker B"
    ev = [r["event"] for r in S.audit_rows() if r["item_id"] == it["id"]]
    assert ev[-2:] == ["Proposed", "Approved"]
    assert S.verify_audit() == (True, None)


def test_changing_the_action_is_logged_and_proposed(desk):
    now = desk
    it = _by(lambda x: x["action"] == "LIEN_MARK" and x["status"] == S.NEW and x["ours"] and x.get("amount"))
    out = S.inbox_apply([_row(it, "Debit freeze", "LEA phoned: freeze, not lien")], "Maker A", "Maker", now)
    assert out[it["id"]][0]
    now_it = _by(lambda x: x["id"] == it["id"])
    assert now_it["action"] == "FREEZE" and now_it["stage"] == S.AWAIT
    n = int(it["id"].rsplit("-", 1)[1]) - 1
    assert S.mails()[it["mail_id"]]["rows"][n]["action"] == "FREEZE"
    assert any(r["event"] == "Action set in inbox" and "Mark lien -> Debit freeze" in r["remark"] for r in S.audit_rows())


def test_conflict_blocks_the_checker_row_until_reviewed(desk):
    now = desk
    it = _by(lambda x: x["action"] == "UNFREEZE" and any("also frozen under" in t for _, t in S.checks(x, S.queue())))
    assert S.inbox_apply([_row(it, "Unfreeze")], "Maker A", "Maker", now)[it["id"]][0]
    out = S.inbox_apply([_row(it, "Unfreeze")], "Checker B", "Checker", now)
    assert not out[it["id"]][0] and "open conflict" in out[it["id"]][1]
    assert _by(lambda x: x["id"] == it["id"])["stage"] == S.AWAIT                       # nothing changed
    out = S.inbox_apply([_row(it, "Unfreeze", "Release by the LEA that froze it; other case holds", True)],
                        "Checker B", "Checker", now)
    assert out[it["id"]][0]
    assert len(S.positions(S.queue())[it["account"]]["freezes"]) == 1


def test_checker_reject_clarify_and_different_action(desk):
    now = desk
    a, b, c = [x for x in S.queue() if x["status"] == S.NEW and x.get("action") and x["ours"]][:3]
    for x in (a, b, c):
        S.inbox_apply([_row(x, P.LABEL[x["action"]])], "Maker A", "Maker", now)
    other = next(lab for code, lab in P.LABEL.items() if code != c["action"])
    out = S.inbox_apply([_row(a, S.REJECT_CHOICE, "Wrong account"), _row(b, S.CLARIFY_CHOICE), _row(c, other)],
                        "Checker B", "Checker", now)
    assert all(ok for ok, _ in out.values())
    q = {x["id"]: x for x in S.queue()}
    assert q[a["id"]]["stage"] == S.RETURNED and "Wrong account" in q[a["id"]]["remark"]
    assert q[b["id"]]["status"] == S.REJ
    assert q[c["id"]]["stage"] == S.RETURNED and "Checker chose" in q[c["id"]]["remark"]


def test_no_action_goes_through_maker_checker_and_leaves_the_account(desk):
    now = desk
    it = _by(lambda x: x["action"] == "FREEZE" and x["status"] == S.NEW and x["ours"] and _clean(x))
    before = S.positions(S.queue()).get(it["account"])
    assert S.inbox_apply([_row(it, S.NOACTION_CHOICE, "Duplicate of a phone request already handled")],
                         "Maker A", "Maker", now)[it["id"]][0]
    assert S.inbox_apply([_row(it, S.NOACTION_CHOICE)], "Checker B", "Checker", now)[it["id"]][0]
    done = _by(lambda x: x["id"] == it["id"])
    assert done["status"] == S.CLOSED
    assert S.positions(S.queue()).get(it["account"]) == before
    assert S.ageing(done, now, S.meta()["sla"])[0] == "done"
    assert "no action on the account is required" in S.reply_draft(it["mail_id"])


def test_blocked_rows_say_why(desk):
    now = desk
    it = _by(lambda x: x["action"] and x["status"] == S.NEW and x["ours"])
    out = S.inbox_apply([_row(it, "Debit freeze")], "Checker B", "Checker", now)
    assert not out[it["id"]][0] and "Not proposed" in out[it["id"]][1]
    out = S.inbox_apply([_row(it, S.REJECT_CHOICE)], "Maker A", "Maker", now)
    assert not out[it["id"]][0] and "Only a checker" in out[it["id"]][1]
    info = next(d for d in S.mails().values() if not any(x["mail_id"] == d["mail_id"] for x in S.queue()))
    out = S.inbox_apply([dict(key=info["mail_id"], item_id=None, mail_id=info["mail_id"], choice="Debit freeze")],
                        "Maker A", "Maker", now)
    assert not out[info["mail_id"]][0] and "No account line" in out[info["mail_id"]][1]
    out = S.inbox_apply([dict(key=info["mail_id"], item_id=None, mail_id=info["mail_id"], choice=S.NOACTION_CHOICE)],
                        "Maker A", "Maker", now)
    assert out[info["mail_id"]][0]


def test_inbox_table_renders_for_maker_and_checker(desk, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.chdir(HERE)
    at = AppTest.from_file(str(HERE / "lea_app.py"), default_timeout=120).run()
    at.radio(key="tab").set_value("📥 Inbox").run()
    assert not at.exception
    assert at.button(key="inbox_apply").disabled                      # nothing changed yet
    assert any("Act in one select" in m.value for m in at.markdown)
    at.text_input(key="user").set_value("Checker B").run()
    at.radio(key="role").set_value("Checker").run()
    assert not at.exception
    assert any("Decide in one select" in m.value for m in at.markdown)
