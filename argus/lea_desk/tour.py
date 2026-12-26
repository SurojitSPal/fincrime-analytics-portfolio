"""Guided tour of the LEA requests desk: reuses the Command Center's tour script (argus/command_center/cc_tour.py).

Only the steps are written here. If the Command Center folder is not on this laptop, the tour button simply does not show.
"""
from __future__ import annotations

import importlib.util
import inspect
import json
from pathlib import Path

CC_TOUR = Path(__file__).resolve().parents[1] / "command_center" / "cc_tour.py"


def k(key: str) -> str:
    return f".st-key-{key}"


COMMON = [(k("tab"), "Tabs", "Each tab is one part of the desk: overview, inbox, action queue, account history, reply drafts, "
                              "audit log and a plain guide."),
          (k("lea_who"), "Who is working", "Type your name and pick Maker or Checker. The checker must be a different person "
                                           "from the maker, as in a real freeze desk.")]
STEPS = {
    "📊 Overview": [
        ("", "Welcome to the LEA requests desk",
         "It turns police and cyber cell request mails into a queue of freeze, lien, unmark lien and unfreeze actions. "
         "Everything here is fictional: made-up mails, made-up accounts, nothing connected and nothing sent."),
        *COMMON,
        (k("lea_kpis"), "Headline numbers", "Open actions, overdue and due-soon ones, what waits for a checker, what is parked for "
                                            "clarification, and the accounts and amounts currently held."),
        (k("lea_trend"), "Requests per day", "Requests received each day by type. A jump in freeze requests usually follows a "
                                             "fraud wave; a jump in unfreeze requests follows court orders and settlements."),
        (k("lea_attention"), "Needs attention now", "Overdue and due-soon actions, and actions with an open conflict, first."),
    ],
    "📥 Inbox": [
        (k("lea_bell"), "New mail notice", "Mails that came in since you last pressed Mark as seen."),
        (k("lea_sim"), "Try it", "Drop a new fictional mail into the inbox, or paste your own made-up wording to see how the "
                                 "reader handles it."),
        (k("lea_mails"), "Every mail as read", "Type of request, accounts, case reference and a confidence flag. Low means "
                                               "something critical is missing or doubtful."),
        (k("lea_detail"), "One mail", "The mail on the left, what the reader took from it on the right, with every doubt "
                                      "spelled out. Use the correction form when the reader got something wrong."),
    ],
    "📋 Action queue": [
        (k("lea_qfilter"), "Filters", "Narrow the queue by status or action, or show only actions with a conflict."),
        (k("lea_queue"), "The queue", "One line per account per mail. The SLA column is red when overdue, amber when less than a "
                                      "third of the time is left, green otherwise."),
        (k("lea_work"), "Work one action", "The checks first (red needs a reviewed tick from the checker), then the maker's or "
                                           "checker's buttons."),
    ],
    "🧾 Account history": [
        (k("lea_acct"), "One account", "Its live position (freezes by case, liens by amount) and every request ever received for it, "
                                       "in order. This is where a freeze, then a lien, then an unfreeze can be read as one story."),
    ],
    "✉️ Reply drafts": [
        (k("lea_reply"), "Action taken report", "A draft reply for each mail, built from what was actually done. It is shown here "
                                                "to copy; the desk never sends anything."),
    ],
    "📜 Audit log": [
        (k("lea_audit"), "Audit log", "Every step with who, when and why. Each line carries a hash of the one before, so a changed "
                                      "or deleted line shows up in the check at the top."),
    ],
}


def _cc():
    if not CC_TOUR.exists():
        return None
    spec = importlib.util.spec_from_file_location("argus_cc_tour_for_lea", CC_TOUR)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
        return mod if hasattr(mod, "JS") and hasattr(mod, "CSS") else None
    except Exception:
        return None


def available() -> bool:
    return _cc() is not None


def steps_for(tab: str) -> list[dict]:
    return [dict(sel=s, title=t, text=x) for s, t, x in STEPS.get(tab, [])]


def script(tab: str, in_iframe: bool, nonce: str) -> str:
    cc = _cc()
    body = cc.JS % {"doc": "window.parent.document" if in_iframe else "document", "steps": json.dumps(steps_for(tab)),
                    "css": json.dumps(cc.CSS)}
    return f"<script>/* lea tour {nonce} */{body}</script>"


def start(tab: str, nonce: str) -> None:
    import streamlit as st
    if not available() or not STEPS.get(tab):
        return
    if "unsafe_allow_javascript" in inspect.signature(st.html).parameters:
        st.html(script(tab, False, nonce), unsafe_allow_javascript=True)
    else:                                     # Streamlit 1.51: the same script from a 0-height frame
        import streamlit.components.v1 as components
        components.html(script(tab, True, nonce), height=0)
